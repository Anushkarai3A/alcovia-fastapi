"""Unit tests for the parsing helpers (dates, datetimes, search tokens).

Parsing decides between a caller-fixable ``invalid_request``, an honest
``needs_clarification`` and a server-side ``DataError``, so every branch
is exercised directly rather than only through HTTP.
"""

from __future__ import annotations

from datetime import date

import pytest

from app.core import parsing
from app.core.errors import AppError, DataError, ErrorCode

# ---------------------------------------------------------------------------
# parse_date_arg (caller-supplied)
# ---------------------------------------------------------------------------


def test_parse_date_arg_accepts_iso() -> None:
    assert parsing.parse_date_arg("2026-12-17", "from") == date(2026, 12, 17)


def test_parse_date_arg_accepts_day_first_slash() -> None:
    assert parsing.parse_date_arg("17/12/2026", "from") == date(2026, 12, 17)


def test_parse_date_arg_strips_surrounding_whitespace() -> None:
    assert parsing.parse_date_arg("  2026-12-17  ", "from") == date(2026, 12, 17)


def test_parse_date_arg_accepts_leap_day() -> None:
    assert parsing.parse_date_arg("2024-02-29", "from") == date(2024, 2, 29)


def test_parse_date_arg_rejects_non_leap_february() -> None:
    with pytest.raises(AppError) as exc:
        parsing.parse_date_arg("2025-02-29", "from")
    assert exc.value.code is ErrorCode.INVALID_REQUEST


def test_parse_date_arg_rejects_impossible_month_day() -> None:
    for bad in ("31/02/2026", "2026-13-01", "2026-00-10", "2026-12-32"):
        with pytest.raises(AppError) as exc:
            parsing.parse_date_arg(bad, "from")
        assert exc.value.code is ErrorCode.INVALID_REQUEST


def test_parse_date_arg_rejects_wrong_order_slash() -> None:
    # 12/17/2026 is not a valid DD/MM/YYYY date (month 17).
    with pytest.raises(AppError) as exc:
        parsing.parse_date_arg("12/17/2026", "from")
    assert exc.value.code is ErrorCode.INVALID_REQUEST


def test_parse_date_arg_rejects_other_formats() -> None:
    for bad in ("17-12-2026", "2026/12/17", "17 December 2026", ""):
        with pytest.raises(AppError) as exc:
            parsing.parse_date_arg(bad, "from")
        assert exc.value.code is ErrorCode.INVALID_REQUEST


def test_parse_date_arg_rejects_non_strings() -> None:
    for bad in (12, None, 20261217, ["2026-12-17"]):
        with pytest.raises(AppError) as exc:
            parsing.parse_date_arg(bad, "from")
        assert exc.value.code is ErrorCode.INVALID_REQUEST


def test_parse_date_arg_message_names_the_field() -> None:
    with pytest.raises(AppError) as exc:
        parsing.parse_date_arg("nope", "to")
    assert "to" in exc.value.message


# ---------------------------------------------------------------------------
# parse_datetime_arg (caller-supplied, offset required)
# ---------------------------------------------------------------------------


def test_parse_datetime_arg_accepts_offset() -> None:
    parsed = parsing.parse_datetime_arg("2026-12-28T17:30:00+05:30", "new_datetime")
    assert parsed.year == 2026 and parsed.hour == 17
    assert parsed.utcoffset() is not None
    assert parsed.utcoffset().total_seconds() == 5.5 * 3600


def test_parse_datetime_arg_accepts_uppercase_z() -> None:
    parsed = parsing.parse_datetime_arg("2026-12-28T17:30:00Z", "new_datetime")
    assert parsed.utcoffset() is not None
    assert parsed.utcoffset().total_seconds() == 0


def test_parse_datetime_arg_accepts_lowercase_z() -> None:
    parsed = parsing.parse_datetime_arg("2026-12-28T17:30:00z", "new_datetime")
    assert parsed.utcoffset().total_seconds() == 0


def test_parse_datetime_arg_naive_needs_clarification() -> None:
    with pytest.raises(AppError) as exc:
        parsing.parse_datetime_arg("2026-12-28T17:30:00", "new_datetime")
    assert exc.value.code is ErrorCode.NEEDS_CLARIFICATION
    assert "timezone" in exc.value.message


def test_parse_datetime_arg_malformed_is_invalid_request() -> None:
    for bad in ("next Tuesday", "2026-13-45T99:99:99+05:30", "28/12/2026", ""):
        with pytest.raises(AppError) as exc:
            parsing.parse_datetime_arg(bad, "new_datetime")
        assert exc.value.code is ErrorCode.INVALID_REQUEST


def test_parse_datetime_arg_rejects_non_strings() -> None:
    for bad in (1730, None, ["2026-12-28T17:30:00+05:30"]):
        with pytest.raises(AppError) as exc:
            parsing.parse_datetime_arg(bad, "new_datetime")
        assert exc.value.code is ErrorCode.INVALID_REQUEST


# ---------------------------------------------------------------------------
# parse_data_date / parse_data_datetime (dataset values -> DataError)
# ---------------------------------------------------------------------------


def test_parse_data_date_accepts_dataset_formats() -> None:
    assert parsing.parse_data_date("2026-12-17") == date(2026, 12, 17)
    assert parsing.parse_data_date("17/12/2026") == date(2026, 12, 17)


def test_parse_data_date_bad_value_is_data_error() -> None:
    for bad in ("soon", "2026-02-30", None, 17):
        with pytest.raises(DataError):
            parsing.parse_data_date(bad)


def test_parse_data_datetime_accepts_offset_and_z() -> None:
    aware = parsing.parse_data_datetime("2026-12-21T10:00:00+05:30")
    assert aware.tzinfo is not None
    utc = parsing.parse_data_datetime("2026-12-21T04:30:00Z")
    assert utc.utcoffset().total_seconds() == 0


def test_parse_data_datetime_naive_is_data_error() -> None:
    with pytest.raises(DataError, match="timezone"):
        parsing.parse_data_datetime("2026-12-21T10:00:00")


def test_parse_data_datetime_malformed_is_data_error() -> None:
    with pytest.raises(DataError):
        parsing.parse_data_datetime("yesterday")


# ---------------------------------------------------------------------------
# tokens (FAQ search)
# ---------------------------------------------------------------------------


def test_tokens_lowercases_and_splits() -> None:
    assert parsing.tokens("How do I Reschedule?") == {"reschedule"}


def test_tokens_drops_stopwords() -> None:
    assert parsing.tokens("how do i reschedule a session") == {"reschedule", "session"}


def test_tokens_drops_single_characters() -> None:
    assert parsing.tokens("a mentor session") == {"mentor", "session"}


def test_tokens_splits_on_hyphens_and_keeps_digits() -> None:
    assert parsing.tokens("faq-2026 policy") == {"faq", "2026", "policy"}


def test_tokens_handles_newlines_and_punctuation() -> None:
    assert parsing.tokens("session\nbooking, please!") == {
        "session",
        "booking",
        "please",
    }


def test_tokens_empty_and_stopword_only_inputs() -> None:
    assert parsing.tokens("") == set()
    assert parsing.tokens("the of and to") == set()


def test_tokens_is_deterministic() -> None:
    text = "mentor session roadmap progress"
    assert parsing.tokens(text) == parsing.tokens(text)
