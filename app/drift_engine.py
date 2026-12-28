from __future__ import annotations

from typing import Any, Dict, List, Set, Tuple

Schema = Dict[str, dict]
FieldInfo = Dict[str, Tuple[str, bool]]


def _normalize(schema: Schema) -> Tuple[Set[str], FieldInfo]:
    paths: Set[str] = set()
    info: FieldInfo = {}
    for path, definition in schema.items():
        paths.add(path)
        info[path] = (definition["type"], bool(definition.get("nullable", False)))
    return paths, info


def _parent_path(path: str) -> str:
    if "." in path:
        return path.rsplit(".", 1)[0]
    return ""


def detect_renames(
    removed: Set[str],
    added: Set[str],
    old_info: FieldInfo,
    new_info: FieldInfo,
) -> Tuple[List[Dict[str, str]], Set[str], Set[str]]:
    """Pair removed/added fields only when the mapping is uniquely determined.

    A rename is confirmed only when exactly one removed field and exactly one
    added field share the same parent path and the same type. Ambiguous N:M
    matches are left as independent add/remove changes.
    """
    remaining_removed = set(removed)
    remaining_added = set(added)
    renamed: List[Dict[str, str]] = []

    for old_path in sorted(removed):
        if old_path not in remaining_removed:
            continue
        old_type = old_info[old_path][0]
        parent = _parent_path(old_path)
        candidates = [
            new_path
            for new_path in remaining_added
            if new_info[new_path][0] == old_type and _parent_path(new_path) == parent
        ]
        reverse = [
            other
            for other in remaining_removed
            if old_info[other][0] == old_type and _parent_path(other) == parent
        ]
        if len(candidates) == 1 and len(reverse) == 1:
            new_path = candidates[0]
            renamed.append({"from": old_path, "to": new_path})
            remaining_removed.remove(old_path)
            remaining_added.remove(new_path)

    return renamed, remaining_removed, remaining_added


def detect_drift(old_schema: Schema, new_schema: Schema) -> dict[str, Any]:
    old_paths, old_info = _normalize(old_schema)
    new_paths, new_info = _normalize(new_schema)

    added = new_paths - old_paths
    removed = old_paths - new_paths
    common = old_paths & new_paths

    type_changes: List[dict[str, str]] = []
    nullable_changes: List[dict[str, Any]] = []

    for path in sorted(common):
        old_type, old_nullable = old_info[path]
        new_type, new_nullable = new_info[path]
        if old_type != new_type:
            type_changes.append({"path": path, "from": old_type, "to": new_type})
        if old_nullable != new_nullable:
            nullable_changes.append(
                {"path": path, "from": old_nullable, "to": new_nullable}
            )

    renamed, removed, added = detect_renames(removed, added, old_info, new_info)

    summary_parts: List[str] = []
    if added:
        summary_parts.append(
            f"added {len(added)} field{'s' if len(added) != 1 else ''}"
        )
    if removed:
        summary_parts.append(
            f"removed {len(removed)} field{'s' if len(removed) != 1 else ''}"
        )
    if type_changes:
        summary_parts.append(
            f"changed type on {len(type_changes)} field{'s' if len(type_changes) != 1 else ''}"
        )
    if nullable_changes:
        summary_parts.append(
            f"changed nullability on {len(nullable_changes)} field{'s' if len(nullable_changes) != 1 else ''}"
        )
    if renamed:
        summary_parts.append(
            f"renamed {len(renamed)} field{'s' if len(renamed) != 1 else ''}"
        )
    summary = "; ".join(summary_parts) if summary_parts else "no detectable changes"

    return {
        "added_fields": sorted(added),
        "removed_fields": sorted(removed),
        "renamed_fields": renamed,
        "type_changes": type_changes,
        "nullable_changes": nullable_changes,
        "summary": summary,
    }


def has_drift(drift: dict[str, Any]) -> bool:
    return bool(
        drift.get("added_fields")
        or drift.get("removed_fields")
        or drift.get("renamed_fields")
        or drift.get("type_changes")
        or drift.get("nullable_changes")
    )


def classify_risk(drift: dict[str, Any], new_schema: Schema | None = None) -> str:
    """Return the highest applicable risk for the combined set of changes."""
    if not has_drift(drift):
        return "none"

    added: Set[str] = set(drift.get("added_fields") or [])
    removed: Set[str] = set(drift.get("removed_fields") or [])
    renamed = drift.get("renamed_fields") or []
    type_changes = drift.get("type_changes") or []
    nullable_changes = drift.get("nullable_changes") or []

    # Removed fields that were not confirmed as renames break consumers.
    if removed:
        return "critical"

    tightened_nullability = any(
        change.get("from") is True and change.get("to") is False
        for change in nullable_changes
        if isinstance(change, dict)
    )
    if tightened_nullability or type_changes:
        return "high"

    required_additions = False
    optional_additions = False
    for path in added:
        nullable = False
        if new_schema and path in new_schema:
            nullable = bool(new_schema[path].get("nullable", False))
        if nullable:
            optional_additions = True
        else:
            required_additions = True

    if renamed or required_additions:
        return "medium"

    if optional_additions or nullable_changes:
        return "low"

    return "medium"
