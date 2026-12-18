"""Failure-path tests: the two 500 handlers and malformed JSON bodies.

These pin the assignment's privacy promise at the transport edge: a
server-side fault must return a generic envelope with no file paths, no
stack traces and no ``{"detail": ...}`` leakage, whatever goes wrong
underneath.
"""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from app.main import app
from app.repositories import dataset

GENERIC_DATA_ERROR = {
    "ok": False,
    "error": {
        "code": "invalid_request",
        "message": "The service could not read its data. Please try again.",
    },
}

GENERIC_UNHANDLED = {
    "ok": False,
    "error": {
        "code": "invalid_request",
        "message": "An unexpected error occurred. Please try again.",
    },
}


def test_data_error_returns_generic_500(client: TestClient, data_copy) -> None:
    (data_copy / "faqs.json").unlink()
    response = client.post(
        "/tools/search_faqs",
        json={
            "caller_id": "ST001",
            "role": "teen",
            "args": {"query": "reschedule"},
        },
    )
    assert response.status_code == 500
    assert response.json() == GENERIC_DATA_ERROR
    body = response.text
    assert "faqs.json" not in body
    assert "alcovia" not in body
    assert "Traceback" not in body


def test_unhandled_exception_returns_generic_500(
    client: TestClient, monkeypatch
) -> None:
    def boom():
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr(dataset, "students", boom)
    # raise_server_exceptions=False lets the app's Exception handler
    # produce the response instead of TestClient re-raising.
    strict_client = TestClient(app, raise_server_exceptions=False)
    response = strict_client.post(
        "/tools/list_students",
        json={"caller_id": "P001", "role": "parent", "args": {}},
    )
    assert response.status_code == 500
    assert response.json() == GENERIC_UNHANDLED
    body = response.text
    assert "secret internal detail" not in body
    assert "RuntimeError" not in body
    assert "Traceback" not in body


def test_malformed_json_body_returns_invalid_request_envelope(
    client: TestClient,
) -> None:
    response = client.post(
        "/tools/list_students",
        content=b'{"caller_id": "P001", "role":',
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is False
    assert body["error"]["code"] == "invalid_request"
    assert "detail" not in body
    assert isinstance(body["error"]["message"], str)


def test_json_array_body_returns_invalid_request_envelope(
    client: TestClient,
) -> None:
    response = client.post(
        "/tools/list_students",
        content=json.dumps([{"caller_id": "P001"}]),
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is False
    assert body["error"]["code"] == "invalid_request"
    assert "detail" not in body


def test_data_error_in_session_list_returns_generic_500(
    client: TestClient, data_copy
) -> None:
    runtime = data_copy / "runtime"
    runtime.mkdir(exist_ok=True)
    (runtime / "sessions.json").write_text("{ broken", encoding="utf-8")
    response = client.post(
        "/tools/list_sessions",
        json={
            "caller_id": "ST001",
            "role": "teen",
            "args": {"student_id": "ST001"},
        },
    )
    assert response.status_code == 500
    assert response.json() == GENERIC_DATA_ERROR
    assert "Traceback" not in response.text
