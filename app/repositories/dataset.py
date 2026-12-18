"""Domain-level access to the Alcovia datasets.

This layer knows the shape of the data (file names, the sessions working
copy, duplicate ids) but nothing about HTTP or permissions. Services ask
it for records; only this module decides which file a record comes from.

Rules enforced here:
- pristine files in ``data/`` are only ever read, never written;
- sessions are served from ``data/runtime/sessions.json`` when it exists
  (created on first mutation) and from the pristine file otherwise;
- duplicate ``session_id`` records are collapsed on load;
- id lookups are case-insensitive because the data contains at least one
  lowercase id (``st003`` in ``progress_logs.json``).
"""

from __future__ import annotations

from typing import Any

from ..core.config import (
    actions_log_path,
    data_dir,
    runtime_dir,
    sessions_working_copy,
)
from ..core.errors import DataError
from . import json_store


def _load_records(name: str) -> list[dict[str, Any]]:
    data = json_store.load_json(data_dir() / f"{name}.json")
    if not isinstance(data, list):
        raise DataError(f"{name}.json must contain a JSON array")
    if not all(isinstance(item, dict) for item in data):
        raise DataError(f"{name}.json must contain only JSON objects")
    return data


def students() -> list[dict[str, Any]]:
    return _load_records("students")


def parents() -> list[dict[str, Any]]:
    return _load_records("parents")


def coaches() -> list[dict[str, Any]]:
    return _load_records("coaches")


def roadmaps() -> list[dict[str, Any]]:
    return _load_records("roadmaps")


def progress_logs() -> list[dict[str, Any]]:
    return _load_records("progress_logs")


def faqs() -> list[dict[str, Any]]:
    return _load_records("faqs")


def sessions() -> list[dict[str, Any]]:
    """All sessions, deduplicated by ``session_id``, from the working copy
    when present and from the pristine file otherwise."""
    working = sessions_working_copy()
    if working.exists():
        records = json_store.load_json(working)
        if not isinstance(records, list):
            raise DataError("runtime sessions copy must contain a JSON array")
    else:
        records = _load_records("sessions")
    seen: set[str] = set()
    unique: list[dict[str, Any]] = []
    for record in records:
        session_id = record.get("session_id")
        if isinstance(session_id, str) and session_id in seen:
            continue
        if isinstance(session_id, str):
            seen.add(session_id)
        unique.append(record)
    return unique


def save_sessions(records: list[dict[str, Any]]) -> None:
    """Persist sessions to the runtime working copy (pristine file untouched)."""
    json_store.save_json_atomic(sessions_working_copy(), records)


def meta() -> dict[str, Any]:
    data = json_store.load_json(data_dir() / "meta.json")
    if not isinstance(data, dict):
        raise DataError("meta.json must contain a JSON object")
    return data


def _find(records: list[dict[str, Any]], key: str, value: str) -> dict[str, Any] | None:
    wanted = value.casefold()
    for record in records:
        candidate = record.get(key)
        if isinstance(candidate, str) and candidate.casefold() == wanted:
            return record
    return None


def student_by_id(student_id: str) -> dict[str, Any] | None:
    return _find(students(), "student_id", student_id)


def parent_by_id(parent_id: str) -> dict[str, Any] | None:
    return _find(parents(), "parent_id", parent_id)


def coach_by_id(coach_id: str) -> dict[str, Any] | None:
    return _find(coaches(), "coach_id", coach_id)


def session_by_id(session_id: str) -> dict[str, Any] | None:
    return _find(sessions(), "session_id", session_id)


def roadmap_by_student(student_id: str) -> dict[str, Any] | None:
    return _find(roadmaps(), "student_id", student_id)


def append_action(entry: dict[str, Any]) -> None:
    """Append one successful action call to ``actions_log.jsonl``."""
    json_store.append_json_line(actions_log_path(), entry)


def action_entries() -> list[dict[str, Any]]:
    return json_store.read_json_lines(actions_log_path())


def action_count(tool_name: str) -> int:
    """Number of logged actions for a tool; drives T-0001/FB-0001 ids."""
    return sum(1 for entry in action_entries() if entry.get("tool") == tool_name)


def reset() -> None:
    """Restore the dataset: drop the sessions working copy and clear the
    action log. The pristine files in ``data/`` are never touched."""
    working = sessions_working_copy()
    try:
        working.unlink(missing_ok=True)
    except OSError as exc:
        raise DataError(f"Cannot remove {working.name}: {exc}") from exc
    try:
        runtime_dir().rmdir()
    except OSError:
        pass
    json_store.truncate(actions_log_path())
