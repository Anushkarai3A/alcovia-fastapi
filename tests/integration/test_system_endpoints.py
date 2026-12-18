"""Integration tests for GET /tools (catalog) and POST /reset."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from app.repositories import dataset

TOOL_ORDER = [
    "list_students",
    "get_roadmap",
    "list_sessions",
    "get_progress",
    "search_faqs",
    "reschedule_session",
    "escalate_to_coach",
    "log_feedback",
]


def walk(value: Any):
    yield value
    if isinstance(value, dict):
        for item in value.values():
            yield from walk(item)
    elif isinstance(value, list):
        for item in value:
            yield from walk(item)


def catalog_of(client: TestClient) -> dict[str, Any]:
    response = client.get("/tools")
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    return body


# ---------------------------------------------------------------------------
# GET /tools
# ---------------------------------------------------------------------------


def test_catalog_envelope_and_double_shape(client: TestClient) -> None:
    body = catalog_of(client)
    tools = body["data"]["tools"]
    assert isinstance(tools, list)
    assert body["tools"] == tools  # hedge: both shapes, same content


def test_catalog_lists_all_eight_in_order(client: TestClient) -> None:
    tools = catalog_of(client)["data"]["tools"]
    assert [entry["name"] for entry in tools] == TOOL_ORDER


def test_catalog_entries_have_required_keys(client: TestClient) -> None:
    for entry in catalog_of(client)["data"]["tools"]:
        assert set(entry) == {"name", "description", "parameters", "arguments"}
        assert entry["parameters"] == entry["arguments"]
        assert len(entry["description"]) > 200


def test_catalog_schemas_are_clean_json_schema(client: TestClient) -> None:
    for entry in catalog_of(client)["data"]["tools"]:
        schema = entry["parameters"]
        assert schema["type"] == "object"
        assert schema["additionalProperties"] is False
        for node in walk(schema):
            if isinstance(node, dict):
                assert "title" not in node
                assert "$defs" not in node
                assert "$ref" not in node


def test_catalog_required_fields_match_implementations(client: TestClient) -> None:
    schemas = {
        entry["name"]: entry["parameters"]
        for entry in catalog_of(client)["data"]["tools"]
    }
    assert schemas["list_students"].get("required", []) == []
    assert schemas["get_roadmap"]["required"] == ["student_id"]
    assert schemas["list_sessions"]["required"] == ["student_id"]
    assert schemas["get_progress"]["required"] == ["student_id"]
    assert schemas["search_faqs"]["required"] == ["query"]
    assert schemas["reschedule_session"]["required"] == [
        "session_id",
        "new_datetime",
    ]
    assert schemas["escalate_to_coach"]["required"] == [
        "student_id",
        "reason",
        "summary",
    ]
    assert schemas["log_feedback"]["required"] == ["student_id", "text"]


def test_catalog_schema_properties_and_types(client: TestClient) -> None:
    schemas = {
        entry["name"]: entry["parameters"]
        for entry in catalog_of(client)["data"]["tools"]
    }
    sessions = schemas["list_sessions"]["properties"]
    assert sessions["status"]["anyOf"][0]["enum"] == ["upcoming", "past"]
    progress = schemas["get_progress"]["properties"]
    assert set(progress) == {"student_id", "from", "to"}
    assert set(schemas["list_students"]["properties"]) == {"name"}


def test_catalog_descriptions_explain_errors(client: TestClient) -> None:
    descriptions = {
        entry["name"]: entry["description"]
        for entry in catalog_of(client)["data"]["tools"]
    }
    reschedule = descriptions["reschedule_session"]
    for code in ("forbidden", "not_found", "invalid_request", "needs_clarification"):
        assert code in reschedule
    assert "internal" in descriptions["search_faqs"]
    assert (
        "empty" in descriptions["list_students"]
        or "empty" in descriptions["search_faqs"]
    )


# ---------------------------------------------------------------------------
# POST /reset
# ---------------------------------------------------------------------------


def test_health_endpoint_reports_ok(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def _mutate(client: TestClient) -> None:
    client.post(
        "/tools/reschedule_session",
        json={
            "caller_id": "P014",
            "role": "parent",
            "args": {
                "session_id": "S005",
                "new_datetime": "2026-12-28T17:30:00+05:30",
            },
        },
    )
    client.post(
        "/tools/log_feedback",
        json={
            "caller_id": "ST001",
            "role": "teen",
            "args": {"student_id": "ST001", "text": "Note."},
        },
    )
    client.post(
        "/tools/escalate_to_coach",
        json={
            "caller_id": "P001",
            "role": "parent",
            "args": {
                "student_id": "ST001",
                "reason": "other",
                "summary": "Sum.",
            },
        },
    )


def test_reset_restores_sessions_and_clears_action_log(
    client: TestClient, data_copy: Path
) -> None:
    pristine_bytes = (data_copy / "sessions.json").read_bytes()
    _mutate(client)

    working = data_copy / "runtime" / "sessions.json"
    assert working.exists()
    assert dataset.action_count("log_feedback") == 1
    moved = client.post(
        "/tools/list_sessions",
        json={"caller_id": "ST014", "role": "teen", "args": {"student_id": "ST014"}},
    ).json()
    s005 = next(s for s in moved["data"]["sessions"] if s["session_id"] == "S005")
    assert s005["start"] == "2026-12-28T17:30:00+05:30"

    response = client.post("/reset")
    assert response.status_code == 200
    assert response.json() == {"ok": True, "data": {"status": "reset"}}

    assert not working.exists()
    assert dataset.action_entries() == []
    assert (data_copy / "sessions.json").read_bytes() == pristine_bytes

    restored = client.post(
        "/tools/list_sessions",
        json={"caller_id": "ST014", "role": "teen", "args": {"student_id": "ST014"}},
    ).json()
    s005 = next(s for s in restored["data"]["sessions"] if s["session_id"] == "S005")
    assert s005["start"] == "2026-12-29T16:30:00+05:30"


def test_reset_is_idempotent(client: TestClient) -> None:
    first = client.post("/reset")
    second = client.post("/reset")
    assert first.status_code == second.status_code == 200
    assert (
        first.json()
        == second.json()
        == {
            "ok": True,
            "data": {"status": "reset"},
        }
    )
