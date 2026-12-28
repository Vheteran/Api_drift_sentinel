from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy import desc
from sqlalchemy.orm import Session

from .drift_engine import classify_risk, detect_drift, has_drift
from .models import (
    ApiResponse,
    DriftEvent,
    ExtractedSchema,
    MonitoredEndpoint,
    Report,
)
from .report_generator import generate_markdown_report, markdown_to_html
from .schema_extractor import extract_schema
from .utils import decrypt_credential

logger = logging.getLogger(__name__)


def _preview(body: Any) -> Any:
    if isinstance(body, dict):
        return dict(body)
    if isinstance(body, list):
        return body[:5]
    return body


def latest_schema_for_endpoint(
    db: Session, endpoint_id: Any
) -> ExtractedSchema | None:
    return (
        db.query(ExtractedSchema)
        .join(ApiResponse, ExtractedSchema.response_id == ApiResponse.id)
        .filter(ApiResponse.endpoint_id == endpoint_id)
        .order_by(desc(ExtractedSchema.version), desc(ExtractedSchema.generated_at))
        .first()
    )


def _build_headers(endpoint: MonitoredEndpoint) -> dict[str, str]:
    headers: dict[str, str] = {}
    if endpoint.auth_credential:
        cred = decrypt_credential(endpoint.auth_credential)
        if cred:
            headers["Authorization"] = f"Bearer {cred}"
    headers.update(endpoint.headers_json or {})
    return headers


def fetch_endpoint(
    endpoint: MonitoredEndpoint,
    *,
    client: httpx.Client | None = None,
) -> tuple[int, Any, int, bool, str | None]:
    """Return status_code, body, duration_ms, is_json, error."""
    timeout = float(os.getenv("HTTP_TIMEOUT_SECONDS", "10"))
    headers = _build_headers(endpoint)
    owns_client = client is None
    if client is None:
        client = httpx.Client(timeout=timeout)
    try:
        response = client.request(
            endpoint.method.upper(), endpoint.url, headers=headers
        )
        duration_ms = int(response.elapsed.total_seconds() * 1000)
        try:
            body: Any = response.json()
            is_json = True
        except Exception:
            body = {"raw_text": response.text}
            is_json = False
        return response.status_code, body, duration_ms, is_json, None
    except httpx.HTTPError as exc:
        logger.warning("HTTP check failed for %s: %s", endpoint.url, exc)
        return 0, {"error": str(exc)}, 0, False, str(exc)
    finally:
        if owns_client:
            client.close()


def persist_check_result(
    db: Session,
    endpoint: MonitoredEndpoint,
    *,
    status_code: int,
    body: Any,
    duration_ms: int,
    is_json: bool,
    error: str | None,
) -> dict[str, Any]:
    """Save the response, extract/compare schemas, and persist drift when needed.

    Schema versioning is per monitored endpoint, not per response row.
    Unchanged contracts reuse the previous version number but still store a
    snapshot row linked to the current response. Drift events are written only
    when detect_drift reports a change.
    """
    now = datetime.now(timezone.utc)
    endpoint.last_checked_at = now

    api_resp = ApiResponse(
        endpoint_id=endpoint.id,
        status_code=status_code,
        response_json=body,
        schema_version=0,
        request_duration_ms=duration_ms,
    )
    db.add(api_resp)
    db.flush()

    result: dict[str, Any] = {
        "status": "failed" if error else "ok",
        "endpoint_id": str(endpoint.id),
        "checked_at": (
            api_resp.checked_at.isoformat() if api_resp.checked_at else now.isoformat()
        ),
        "status_code": status_code,
        "response_preview": _preview(body),
        "schema_version": None,
        "schema_changed": False,
        "drift": None,
    }
    if error:
        result["detail"] = f"HTTP request error: {error}"

    if error or not is_json:
        db.commit()
        db.refresh(api_resp)
        result["checked_at"] = (
            api_resp.checked_at.isoformat() if api_resp.checked_at else result["checked_at"]
        )
        return result

    new_schema = extract_schema(body)
    previous = latest_schema_for_endpoint(db, endpoint.id)

    if previous is None:
        version = 1
        schema_changed = True
        drift = None
        risk = "none"
    else:
        drift = detect_drift(previous.fields_json or {}, new_schema)
        schema_changed = has_drift(drift)
        version = previous.version + 1 if schema_changed else previous.version
        risk = classify_risk(drift, new_schema) if schema_changed else "none"

    schema_row = ExtractedSchema(
        response_id=api_resp.id,
        version=version,
        fields_json=new_schema,
    )
    db.add(schema_row)
    api_resp.schema_version = version
    db.flush()

    result["schema_version"] = version
    result["schema_changed"] = schema_changed

    if schema_changed and previous is not None and drift is not None:
        event = DriftEvent(
            endpoint_id=endpoint.id,
            old_schema_id=previous.id,
            new_schema_id=schema_row.id,
            added_fields=drift["added_fields"],
            removed_fields=drift["removed_fields"],
            renamed_fields=drift["renamed_fields"],
            type_changes=drift["type_changes"],
            nullable_changes=drift["nullable_changes"],
            risk_level=risk,
            summary_md=drift["summary"],
        )
        db.add(event)
        db.flush()

        markdown = generate_markdown_report(
            endpoint, drift, risk, previous.version, version
        )
        db.add(
            Report(
                drift_event_id=event.id,
                markdown_content=markdown,
                html_content=markdown_to_html(markdown),
            )
        )
        result["drift"] = {
            "event_id": str(event.id),
            "risk_level": risk,
            "added_fields": drift["added_fields"],
            "removed_fields": drift["removed_fields"],
            "renamed_fields": drift["renamed_fields"],
            "type_changes": drift["type_changes"],
            "nullable_changes": drift["nullable_changes"],
            "summary": drift["summary"],
            "old_schema_id": str(previous.id),
            "new_schema_id": str(schema_row.id),
        }
        logger.info(
            "Drift detected for %s (%s): %s",
            endpoint.name,
            risk,
            drift["summary"],
        )

    db.commit()
    db.refresh(api_resp)
    result["checked_at"] = (
        api_resp.checked_at.isoformat() if api_resp.checked_at else result["checked_at"]
    )
    return result


def process_endpoint_check(
    db: Session,
    endpoint: MonitoredEndpoint,
    *,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    try:
        status_code, body, duration_ms, is_json, error = fetch_endpoint(
            endpoint, client=client
        )
        return persist_check_result(
            db,
            endpoint,
            status_code=status_code,
            body=body,
            duration_ms=duration_ms,
            is_json=is_json,
            error=error,
        )
    except Exception:
        db.rollback()
        logger.exception("Check pipeline failed for endpoint %s", endpoint.id)
        raise
