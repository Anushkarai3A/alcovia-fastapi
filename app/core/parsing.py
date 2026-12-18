"""Parsing helpers for dates, datetimes and search tokens.

Failures are deliberately split by who caused them:

- bad *arguments* raise ``AppError`` with an assignment error code, so
  the model is told what to fix;
- bad *dataset values* raise ``DataError``, because that is a server-side
  fault the caller cannot repair.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

from .errors import AppError, DataError, ErrorCode

_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SLASH_DATE_RE = re.compile(r"^\d{2}/\d{2}/\d{4}$")
_WORD_RE = re.compile(r"[a-z0-9]+")

_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "the",
        "and",
        "or",
        "but",
        "if",
        "then",
        "else",
        "of",
        "in",
        "on",
        "at",
        "to",
        "for",
        "with",
        "from",
        "by",
        "as",
        "is",
        "are",
        "am",
        "was",
        "were",
        "be",
        "been",
        "being",
        "do",
        "does",
        "did",
        "can",
        "could",
        "will",
        "would",
        "shall",
        "should",
        "may",
        "might",
        "must",
        "have",
        "has",
        "had",
        "i",
        "me",
        "my",
        "we",
        "our",
        "us",
        "you",
        "your",
        "he",
        "him",
        "his",
        "she",
        "her",
        "it",
        "its",
        "they",
        "them",
        "their",
        "this",
        "that",
        "these",
        "those",
        "what",
        "which",
        "who",
        "whom",
        "whose",
        "when",
        "where",
        "why",
        "how",
        "not",
        "no",
        "nor",
        "so",
        "than",
        "too",
        "very",
        "just",
        "about",
        "into",
        "onto",
        "over",
        "under",
        "up",
        "out",
        "off",
        "again",
        "there",
        "here",
    }
)


def _parse_date_value(value: Any) -> date | None:
    """Accept ``YYYY-MM-DD`` or ``DD/MM/YYYY`` (the dataset contains both;
    slash dates are proven day-first by neighbouring records)."""
    if not isinstance(value, str):
        return None
    text = value.strip()
    if _ISO_DATE_RE.match(text):
        try:
            return date.fromisoformat(text)
        except ValueError:
            return None
    if _SLASH_DATE_RE.match(text):
        day_text, month_text, year_text = text.split("/")
        try:
            return date(int(year_text), int(month_text), int(day_text))
        except ValueError:
            return None
    return None


def _parse_datetime_value(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def parse_date_arg(value: Any, label: str) -> date:
    """Parse a caller-supplied date argument."""
    parsed = _parse_date_value(value)
    if parsed is None:
        raise AppError(
            ErrorCode.INVALID_REQUEST,
            f"{label} must be a valid date such as 2026-11-01.",
        )
    return parsed


def parse_data_date(value: Any) -> date:
    """Parse a date found in the dataset."""
    parsed = _parse_date_value(value)
    if parsed is None:
        raise DataError(f"Unrecognised date in dataset: {value!r}")
    return parsed


def parse_datetime_arg(value: Any, label: str) -> datetime:
    """Parse a caller-supplied ISO 8601 datetime that must carry an
    offset; a missing offset is genuinely ambiguous, so it asks the model
    to clarify rather than guessing."""
    parsed = _parse_datetime_value(value)
    if parsed is None:
        raise AppError(
            ErrorCode.INVALID_REQUEST,
            f"{label} must be an ISO 8601 datetime such as 2026-12-28T17:30:00+05:30.",
        )
    if parsed.tzinfo is None:
        raise AppError(
            ErrorCode.NEEDS_CLARIFICATION,
            f"{label} has no timezone offset. Add one (for example "
            "+05:30 or Z) so the time is unambiguous.",
        )
    return parsed


def parse_data_datetime(value: Any) -> datetime:
    """Parse a datetime found in the dataset (always offset-bearing)."""
    parsed = _parse_datetime_value(value)
    if parsed is None:
        raise DataError(f"Unrecognised datetime in dataset: {value!r}")
    if parsed.tzinfo is None:
        raise DataError(f"Dataset datetime has no timezone: {value!r}")
    return parsed


def tokens(text: str) -> set[str]:
    """Lowercased, punctuation-free content words for FAQ matching.

    Single characters and function words are dropped so that queries like
    "how long is a mentor session" rank on *meaning*, not grammar.
    """
    return {
        word
        for word in _WORD_RE.findall(text.casefold())
        if len(word) >= 2 and word not in _STOPWORDS
    }
