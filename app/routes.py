from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import select

from .db import SessionLocal
from .models import ApiResponse, DriftEvent, ExtractedSchema, MonitoredEndpoint, Report
from .pipeline import process_endpoint_check
from .schemas import EndpointRegister, EndpointRead
from .utils import encrypt_credential

router = APIRouter(tags=["monitored-endpoints"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _to_endpoint_read(row: MonitoredEndpoint) -> EndpointRead:
    return EndpointRead(
        id=str(row.id),
        name=row.name,
        url=row.url,
        method=row.method,
        is_active=row.is_active,
        has_credential=bool(row.auth_credential),
    )


@router.post(
    "/monitored-endpoints",
    response_model=EndpointRead,
    status_code=status.HTTP_201_CREATED,
)
def register_endpoint(
    payload: EndpointRegister,
    db: Session = Depends(get_db),
):
    enc_cred = encrypt_credential(payload.auth_credential)

    new_ep = MonitoredEndpoint(
        name=payload.name,
        url=str(payload.url),
        method=payload.method,
        headers_json=payload.headers or {},
        auth_credential=enc_cred,
        is_active=True,
    )

    try:
        db.add(new_ep)
        db.commit()
        db.refresh(new_ep)
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))

    return _to_endpoint_read(new_ep)


@router.get("/monitored-endpoints", response_model=list[EndpointRead])
def list_endpoints(db: Session = Depends(get_db)):
    rows = db.execute(select(MonitoredEndpoint)).scalars().all()
    return [_to_endpoint_read(row) for row in rows]


@router.post(
    "/monitored-endpoints/{endpoint_id}/check",
    response_model=dict,
    summary="Trigger an immediate check of the registered endpoint",
)
def check_endpoint(endpoint_id: UUID, db: Session = Depends(get_db)):
    stmt = select(MonitoredEndpoint).where(MonitoredEndpoint.id == endpoint_id)
    row = db.execute(stmt).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Endpoint not found")
    return process_endpoint_check(db, row)


@router.get("/monitored-endpoints/{endpoint_id}/schemas")
def list_schemas(endpoint_id: UUID, db: Session = Depends(get_db)):
    endpoint = db.execute(
        select(MonitoredEndpoint).where(MonitoredEndpoint.id == endpoint_id)
    ).scalar_one_or_none()
    if not endpoint:
        raise HTTPException(status_code=404, detail="Endpoint not found")

    rows = (
        db.query(ExtractedSchema)
        .join(ApiResponse, ExtractedSchema.response_id == ApiResponse.id)
        .filter(ApiResponse.endpoint_id == endpoint_id)
        .order_by(ExtractedSchema.version.asc(), ExtractedSchema.generated_at.asc())
        .all()
    )
    return [
        {
            "id": str(row.id),
            "response_id": str(row.response_id),
            "version": row.version,
            "fields_json": row.fields_json,
            "generated_at": row.generated_at.isoformat() if row.generated_at else None,
        }
        for row in rows
    ]


@router.get("/monitored-endpoints/{endpoint_id}/drift-events")
def list_drift_events(endpoint_id: UUID, db: Session = Depends(get_db)):
    endpoint = db.execute(
        select(MonitoredEndpoint).where(MonitoredEndpoint.id == endpoint_id)
    ).scalar_one_or_none()
    if not endpoint:
        raise HTTPException(status_code=404, detail="Endpoint not found")

    events = (
        db.query(DriftEvent)
        .filter(DriftEvent.endpoint_id == endpoint_id)
        .order_by(DriftEvent.checked_at.desc())
        .all()
    )
    result = []
    for event in events:
        report = (
            db.query(Report)
            .filter(Report.drift_event_id == event.id)
            .order_by(Report.generated_at.desc())
            .first()
        )
        result.append(
            {
                "id": str(event.id),
                "risk_level": event.risk_level,
                "summary_md": event.summary_md,
                "added_fields": event.added_fields,
                "removed_fields": event.removed_fields,
                "renamed_fields": event.renamed_fields,
                "type_changes": event.type_changes,
                "nullable_changes": event.nullable_changes,
                "old_schema_id": str(event.old_schema_id) if event.old_schema_id else None,
                "new_schema_id": str(event.new_schema_id) if event.new_schema_id else None,
                "checked_at": event.checked_at.isoformat() if event.checked_at else None,
                "report_markdown": report.markdown_content if report else None,
            }
        )
    return result
