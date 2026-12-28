from __future__ import annotations

from typing import Any

from .models import MonitoredEndpoint


def _bullet_list(items: list[Any]) -> str:
    if not items:
        return "- None"
    lines = []
    for item in items:
        if isinstance(item, dict):
            if "from" in item and "to" in item and "path" not in item:
                lines.append(f"- `{item['from']}` → `{item['to']}`")
            elif "path" in item:
                extra = ""
                if "from" in item and "to" in item:
                    extra = f" (`{item['from']}` → `{item['to']}`)"
                lines.append(f"- `{item['path']}`{extra}")
            else:
                lines.append(f"- `{item}`")
        else:
            lines.append(f"- `{item}`")
    return "\n".join(lines)


def generate_markdown_report(
    endpoint: MonitoredEndpoint,
    drift: dict[str, Any],
    risk_level: str,
    old_version: int | None,
    new_version: int,
) -> str:
    old_label = f"v{old_version}" if old_version is not None else "none"
    return f"""# API Drift Report

**Endpoint:** {endpoint.name}
**URL:** {endpoint.url}
**Method:** {endpoint.method}
**Risk:** {risk_level}
**Schema:** {old_label} → v{new_version}

## Summary

{drift.get("summary") or "no detectable changes"}

## Added fields

{_bullet_list(drift.get("added_fields") or [])}

## Removed fields

{_bullet_list(drift.get("removed_fields") or [])}

## Renamed fields

{_bullet_list(drift.get("renamed_fields") or [])}

## Type changes

{_bullet_list(drift.get("type_changes") or [])}

## Nullability changes

{_bullet_list(drift.get("nullable_changes") or [])}
"""


def markdown_to_html(markdown: str) -> str:
    escaped = (
        markdown.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
    return f"<pre>{escaped}</pre>"
