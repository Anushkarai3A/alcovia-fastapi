"""Shared pytest fixtures.

Every test runs against a temporary copy of the pristine dataset: the
environment variables below redirect the application's data directory and
action log, so tests can write freely without ever modifying the original
files in ``data/``.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PRISTINE_DATA_DIR = PROJECT_ROOT / "data"


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the app at a fresh copy of the dataset inside ``tmp_path``."""
    data_copy = tmp_path / "data"
    data_copy.mkdir()
    for source in PRISTINE_DATA_DIR.glob("*.json"):
        shutil.copy2(source, data_copy / source.name)
    monkeypatch.setenv("ALCOVIA_DATA_DIR", str(data_copy))
    monkeypatch.setenv("ALCOVIA_ACTIONS_LOG", str(tmp_path / "actions_log.jsonl"))
    return tmp_path


@pytest.fixture()
def data_copy(isolated_env: Path) -> Path:
    """The temporary dataset directory created by ``isolated_env``."""
    return isolated_env / "data"


@pytest.fixture()
def client(isolated_env: Path) -> TestClient:
    """An HTTP client for the app, backed by the isolated dataset."""
    from app.main import app

    return TestClient(app)


@pytest.fixture()
def sample_calls() -> list[dict[str, Any]]:
    """The assignment's expected tool calls (the response contract)."""
    path = PRISTINE_DATA_DIR / "sample_calls.json"
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture()
def sample_for(sample_calls: list[dict[str, Any]]):
    """Return a callable that fetches one tool's sample call."""

    def _sample(tool_name: str) -> dict[str, Any]:
        for entry in sample_calls:
            if entry["tool"] == tool_name:
                return entry
        raise KeyError(f"no sample call for tool {tool_name!r}")

    return _sample
