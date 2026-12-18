"""Unit tests for the low-level JSON file operations."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.core.errors import DataError
from app.repositories import json_store


def test_load_json_reads_valid_file(tmp_path: Path) -> None:
    path = tmp_path / "sample.json"
    path.write_text(json.dumps([{"id": 1}]), encoding="utf-8")
    assert json_store.load_json(path) == [{"id": 1}]


def test_load_json_missing_file_raises_data_error(tmp_path: Path) -> None:
    with pytest.raises(DataError, match="not found"):
        json_store.load_json(tmp_path / "absent.json")


def test_load_json_malformed_file_raises_data_error(tmp_path: Path) -> None:
    path = tmp_path / "broken.json"
    path.write_text("{ not valid json", encoding="utf-8")
    with pytest.raises(DataError, match="Malformed JSON"):
        json_store.load_json(path)


def test_load_json_unreadable_path_raises_data_error(tmp_path: Path) -> None:
    target = tmp_path / "blocked.json"
    target.mkdir()
    with pytest.raises(DataError, match="Cannot read"):
        json_store.load_json(target)


def test_save_json_atomic_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "out.json"
    payload = {"students": [{"name": "Zoya"}]}
    json_store.save_json_atomic(path, payload)
    assert json_store.load_json(path) == payload


def test_save_json_atomic_leaves_no_temp_files(tmp_path: Path) -> None:
    path = tmp_path / "out.json"
    json_store.save_json_atomic(path, [1, 2, 3])
    leftovers = [p for p in tmp_path.iterdir() if p.suffix == ".tmp"]
    assert leftovers == []


def test_save_json_atomic_overwrites_existing_content(tmp_path: Path) -> None:
    path = tmp_path / "out.json"
    json_store.save_json_atomic(path, ["old"])
    json_store.save_json_atomic(path, ["new"])
    assert json_store.load_json(path) == ["new"]


def test_save_json_atomic_creates_parent_directories(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "deeper" / "out.json"
    json_store.save_json_atomic(path, {"ok": True})
    assert path.exists()


def test_append_json_line_and_read_back(tmp_path: Path) -> None:
    path = tmp_path / "log.jsonl"
    json_store.append_json_line(path, {"tool": "a"})
    json_store.append_json_line(path, {"tool": "b"})
    assert json_store.read_json_lines(path) == [{"tool": "a"}, {"tool": "b"}]


def test_read_json_lines_missing_file_is_empty(tmp_path: Path) -> None:
    assert json_store.read_json_lines(tmp_path / "absent.jsonl") == []


def test_read_json_lines_skips_blank_lines(tmp_path: Path) -> None:
    path = tmp_path / "log.jsonl"
    path.write_text('{"a": 1}\n\n{"b": 2}\n', encoding="utf-8")
    assert json_store.read_json_lines(path) == [{"a": 1}, {"b": 2}]


def test_read_json_lines_malformed_line_raises(tmp_path: Path) -> None:
    path = tmp_path / "log.jsonl"
    path.write_text('{"a": 1}\nbroken\n', encoding="utf-8")
    with pytest.raises(DataError, match="line 2"):
        json_store.read_json_lines(path)


def test_truncate_empties_file_and_creates_missing_one(tmp_path: Path) -> None:
    path = tmp_path / "log.jsonl"
    json_store.append_json_line(path, {"x": 1})
    json_store.truncate(path)
    assert path.exists()
    assert json_store.read_json_lines(path) == []
    json_store.truncate(tmp_path / "new.jsonl")
    assert (tmp_path / "new.jsonl").read_text(encoding="utf-8") == ""
