"""Shared helpers for the HTTP-level (API) test files."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient


def call(
    client: TestClient,
    tool: str,
    caller_id: str,
    role: str,
    args: dict[str, Any] | None = None,
):
    return client.post(
        f"/tools/{tool}",
        json={"caller_id": caller_id, "role": role, "args": args or {}},
    )


def error_of(response: Any) -> dict[str, str]:
    body = response.json()
    assert body["ok"] is False, body
    return body["error"]
