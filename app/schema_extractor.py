from __future__ import annotations
from typing import Any, Dict, List, Tuple


def _python_type_to_sql(val: Any) -> str:
    if isinstance(val, bool):
        return "boolean"
    if isinstance(val, int):
        return "integer"
    if isinstance(val, float):
        return "number"
    if isinstance(val, str):
        return "string"
    if isinstance(val, list):
        return "array"
    if isinstance(val, dict):
        return "object"
    return "string"


def _walk(obj: Any, prefix: str = "") -> List[Tuple[str, str, bool]]:
    results: List[Tuple[str, str, bool]] = []
    if obj is None:
        results.append((prefix or "root", "string", True))
        return results
    if isinstance(obj, dict):
        for key, value in obj.items():
            new_path = f"{prefix}.{key}" if prefix else key
            results.extend(_walk(value, new_path))
        return results
    if isinstance(obj, list):
        results.append((prefix, "array", False))
        if obj:
            results.extend(_walk(obj[0], f"{prefix}[0]"))
        return results
    results.append((prefix, _python_type_to_sql(obj), False))
    return results


def extract_schema(json_obj: Any) -> Dict[str, dict]:
    if json_obj is None:
        return {}
    flat_triples = _walk(json_obj)
    schema: Dict[str, dict] = {}
    for path, sql_type, is_nullable in flat_triples:
        schema[path] = {"type": sql_type, "nullable": is_nullable}
    return schema
