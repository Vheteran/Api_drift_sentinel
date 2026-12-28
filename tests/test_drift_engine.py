from app.drift_engine import classify_risk, detect_drift, has_drift
from app.schema_extractor import extract_schema


def test_added_field_detection():
    old = extract_schema({"id": 1, "name": "A"})
    new = extract_schema({"id": 1, "name": "A", "email": "a@b.com"})
    drift = detect_drift(old, new)
    assert drift["added_fields"] == ["email"]
    assert drift["removed_fields"] == []


def test_removed_field_detection():
    old = extract_schema({"id": 1, "name": "A", "email": "a@b.com"})
    new = extract_schema({"id": 1, "name": "A"})
    drift = detect_drift(old, new)
    assert drift["removed_fields"] == ["email"]


def test_type_change_detection():
    old = extract_schema({"id": 1})
    new = extract_schema({"id": "1"})
    drift = detect_drift(old, new)
    assert drift["type_changes"] == [{"path": "id", "from": "integer", "to": "string"}]


def test_nullability_change_detection():
    old = extract_schema({"email": None})
    new = extract_schema({"email": "karabo@example.com"})
    drift = detect_drift(old, new)
    assert drift["nullable_changes"] == [
        {"path": "email", "from": True, "to": False}
    ]


def test_confirmed_rename_detection():
    old = extract_schema({"id": 1, "name": "Karabo"})
    new = extract_schema({"id": 1, "full_name": "Karabo"})
    drift = detect_drift(old, new)
    assert drift["renamed_fields"] == [{"from": "name", "to": "full_name"}]
    assert drift["added_fields"] == []
    assert drift["removed_fields"] == []


def test_ambiguous_rename_is_not_claimed():
    old = extract_schema({"id": 1, "name": "Karabo", "email": "karabo@example.com"})
    new = extract_schema({"id": 1, "full_name": "Karabo"})
    drift = detect_drift(old, new)
    assert drift["renamed_fields"] == []
    assert "name" in drift["removed_fields"]
    assert "email" in drift["removed_fields"]
    assert drift["added_fields"] == ["full_name"]


def test_unchanged_schemas():
    schema = extract_schema({"id": 1, "name": "Karabo"})
    drift = detect_drift(schema, schema)
    assert has_drift(drift) is False
    assert drift["summary"] == "no detectable changes"
    assert classify_risk(drift, schema) == "none"


def test_risk_removed_field_is_critical():
    drift = detect_drift(
        extract_schema({"id": 1, "name": "A"}),
        extract_schema({"id": 1}),
    )
    assert classify_risk(drift) == "critical"


def test_risk_type_change_is_high():
    drift = detect_drift(extract_schema({"id": 1}), extract_schema({"id": "1"}))
    assert classify_risk(drift) == "high"


def test_risk_nullable_to_non_nullable_is_high():
    old = extract_schema({"email": None})
    new = extract_schema({"email": "a@b.com"})
    drift = detect_drift(old, new)
    assert classify_risk(drift, new) == "high"


def test_risk_confirmed_rename_is_medium():
    old = extract_schema({"id": 1, "name": "A"})
    new = extract_schema({"id": 1, "full_name": "A"})
    drift = detect_drift(old, new)
    assert classify_risk(drift, new) == "medium"


def test_risk_new_required_field_is_medium():
    old = extract_schema({"id": 1})
    new = extract_schema({"id": 1, "email": "a@b.com"})
    drift = detect_drift(old, new)
    assert classify_risk(drift, new) == "medium"


def test_risk_new_optional_field_is_low():
    old = extract_schema({"id": 1})
    new = extract_schema({"id": 1, "email": None})
    drift = detect_drift(old, new)
    assert classify_risk(drift, new) == "low"


def test_risk_combination_prefers_critical():
    old = extract_schema({"id": 1, "name": "A"})
    new = extract_schema({"id": "1", "email": "a@b.com"})
    drift = detect_drift(old, new)
    assert classify_risk(drift, new) == "critical"
