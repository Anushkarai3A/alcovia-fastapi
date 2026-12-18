"""The application clock.

The assignment fixes "now" in ``meta.json``; the system clock must never
be used for time comparisons, sorting or logged timestamps.
"""

from __future__ import annotations

from datetime import datetime

from ..core.config import data_dir
from ..core.errors import DataError
from ..repositories import json_store


def now() -> datetime:
    """Return the application's current time as a timezone-aware datetime."""
    meta = json_store.load_json(data_dir() / "meta.json")
    raw = meta.get("now") if isinstance(meta, dict) else None
    if not isinstance(raw, str) or not raw:
        raise DataError("meta.json does not contain a 'now' value")
    try:
        normalised = raw[:-1] + "+00:00" if raw.endswith("Z") else raw
        value = datetime.fromisoformat(normalised)
    except ValueError as exc:
        raise DataError(f"meta.json 'now' is not a valid datetime: {raw!r}") from exc
    if value.tzinfo is None:
        raise DataError("meta.json 'now' must include a timezone offset")
    return value
