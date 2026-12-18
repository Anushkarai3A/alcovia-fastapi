"""Failure-injection tests for writes: atomicity and error conversion.

A crash mid-write must never corrupt the previous content, and every I/O
failure must surface as ``DataError`` (-> generic HTTP 500), never as a
raw OSError leaking filesystem details.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.core.errors import DataError
from app.repositories import dataset, json_store


def test_save_json_atomic_failure_preserves_original_content(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "sessions.json"
    json_store.save_json_atomic(path, [{"id": 1}])

    def boom(src, dst):
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr(json_store.os, "replace", boom)
        with pytest.raises(DataError, match="Cannot write"):
            json_store.save_json_atomic(path, [{"id": 2}])

    assert json_store.load_json(path) == [{"id": 1}]
    leftovers = [p for p in tmp_path.iterdir() if p.suffix == ".tmp"]
    assert leftovers == []


def test_append_into_a_directory_raises_data_error(tmp_path: Path) -> None:
    target = tmp_path / "blocked.jsonl"
    target.mkdir()
    with pytest.raises(DataError, match="Cannot append"):
        json_store.append_json_line(target, {"a": 1})


def test_truncate_on_a_directory_raises_data_error(tmp_path: Path) -> None:
    target = tmp_path / "blocked"
    target.mkdir()
    with pytest.raises(DataError, match="Cannot truncate"):
        json_store.truncate(target)


def test_failing_temp_cleanup_does_not_mask_the_write_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "out.json"
    json_store.save_json_atomic(path, ["old"])

    def fail_replace(src, dst):
        raise OSError("disk full")

    def fail_unlink(self, *args, **kwargs):
        raise OSError("file busy")

    with monkeypatch.context() as patch:
        patch.setattr(json_store.os, "replace", fail_replace)
        patch.setattr(Path, "unlink", fail_unlink)
        with pytest.raises(DataError, match="Cannot write"):
            json_store.save_json_atomic(path, ["new"])

    assert json_store.load_json(path) == ["old"]


def test_read_json_lines_unreadable_file_raises_data_error(
    tmp_path: Path,
) -> None:
    target = tmp_path / "blocked.jsonl"
    target.mkdir()
    with pytest.raises(DataError, match="Cannot read"):
        json_store.read_json_lines(target)


def test_dataset_save_failure_leaves_working_copy_untouched(
    isolated_env: Path, data_copy: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    records = dataset.sessions()
    records[0]["start"] = "2099-01-01T00:00:00+05:30"
    dataset.save_sessions(records)
    working = data_copy / "runtime" / "sessions.json"
    before = working.read_bytes()

    def boom(src, dst):
        raise OSError("read-only filesystem")

    with monkeypatch.context() as patch:
        patch.setattr(json_store.os, "replace", boom)
        mutated = dataset.sessions()
        mutated[1]["start"] = "2098-06-01T09:00:00+05:30"
        with pytest.raises(DataError, match="Cannot write"):
            dataset.save_sessions(mutated)

    assert working.read_bytes() == before
    stored = dataset.sessions()
    assert stored[1]["start"] != "2098-06-01T09:00:00+05:30"
