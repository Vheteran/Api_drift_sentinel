from app.schema_extractor import extract_schema


def test_extract_flat_json():
    schema = extract_schema({"id": 1, "name": "Karabo", "active": True})
    assert schema["id"]["type"] == "integer"
    assert schema["name"]["type"] == "string"
    assert schema["active"]["type"] == "boolean"
    assert schema["id"]["nullable"] is False


def test_extract_nested_json():
    payload = {
        "id": 1,
        "name": "Leanne Graham",
        "username": "Bret",
        "email": "sincere@april.biz",
        "address": {
            "city": "Gwenborough",
            "geo": {"lat": "-37.3159"},
        },
        "company": {"name": "Romaguera-Crona"},
    }
    schema = extract_schema(payload)
    assert "id" in schema
    assert "name" in schema
    assert "username" in schema
    assert "email" in schema
    assert schema["address.city"]["type"] == "string"
    assert schema["address.geo.lat"]["type"] == "string"
    assert schema["company.name"]["type"] == "string"


def test_extract_array():
    schema = extract_schema({"tags": ["red", "blue"], "count": 2})
    assert schema["tags"]["type"] == "array"
    assert schema["tags[0]"]["type"] == "string"
    assert schema["count"]["type"] == "integer"


def test_extract_null_is_nullable():
    schema = extract_schema({"email": None})
    assert schema["email"]["nullable"] is True
    assert schema["email"]["type"] == "string"
