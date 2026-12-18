"""Unit tests for the application clock (meta.json, never the system clock)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.core import clock
from app.core.errors import DataError


def test_now_matches_meta_json(isolated_env: Path) -> None:
    expected = datetime(
        2026, 12, 21, 10, 0, 0, tzinfo=timezone(timedelta(hours=5, minutes=30))
    )
    assert clock.now() == expected


def test_now_is_timezone_aware(isolated_env: Path) -> None:
    assert clock.now().tzinfo is not None


def test_now_ignores_system_clock(isolated_env: Path) -> None:
    assert clock.now().year == 2026


def test_missing_meta_raises_data_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ALCOVIA_DATA_DIR", str(tmp_path))
    with pytest.raises(DataError, match="not found"):
        clock.now()


def test_meta_without_now_raises_data_error(
    isolated_env: Path, data_copy: Path
) -> None:
    (data_copy / "meta.json").write_text(
        '{"timezone": "Asia/Kolkata"}', encoding="utf-8"
    )
    with pytest.raises(DataError, match="'now'"):
        clock.now()


def test_meta_with_naive_datetime_raises(isolated_env: Path, data_copy: Path) -> None:
    (data_copy / "meta.json").write_text(
        '{"now": "2026-12-21T10:00:00"}', encoding="utf-8"
    )
    with pytest.raises(DataError, match="timezone"):
        clock.now()


def test_meta_with_unparseable_now_raises(isolated_env: Path, data_copy: Path) -> None:
    (data_copy / "meta.json").write_text(
        '{"now": "tomorrow at noon"}', encoding="utf-8"
    )
    with pytest.raises(DataError, match="not a valid datetime"):
        clock.now()
