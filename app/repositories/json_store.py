"""Low-level JSON file access.

Every file operation in the application goes through this module so that
loading failures, malformed data and write errors are handled in exactly
one place. Writes are atomic (temp file + ``os.replace``) so a crash can
never leave a half-written JSON file behind.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from ..core.errors import DataError


def load_json(path: Path) -> Any:
    """Read and parse a JSON file.

    Raises ``DataError`` when the file is missing, unreadable or not
    valid JSON; these are server-side faults, not caller mistakes.
    """
    try:
        with path.open(encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        raise DataError(f"Data file not found: {path.name}") from None
    except json.JSONDecodeError as exc:
        raise DataError(f"Malformed JSON in {path.name}: {exc.msg}") from exc
    except OSError as exc:
        raise DataError(f"Cannot read {path.name}: {exc}") from exc


def save_json_atomic(path: Path, data: Any) -> None:
    """Write JSON to ``path`` atomically, replacing any previous content."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        handle_fd, tmp_name = tempfile.mkstemp(
            dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
        )
        tmp_path = Path(tmp_name)
        with os.fdopen(handle_fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(tmp_path, path)
        tmp_path = None
    except OSError as exc:
        raise DataError(f"Cannot write {path.name}: {exc}") from exc
    finally:
        if tmp_path is not None:
            try:
                tmp_path.unlink()
            except OSError:
                pass


def append_json_line(path: Path, entry: Any) -> None:
    """Append one JSON object as a single line (JSONL)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError as exc:
        raise DataError(f"Cannot append to {path.name}: {exc}") from exc


def read_json_lines(path: Path) -> list[Any]:
    """Read a JSONL file; a missing file counts as empty."""
    if not path.exists():
        return []
    entries: list[Any] = []
    try:
        with path.open(encoding="utf-8") as handle:
            for number, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                try:
                    entries.append(json.loads(line))
                except json.JSONDecodeError as exc:
                    raise DataError(
                        f"Malformed JSON on line {number} of {path.name}"
                    ) from exc
    except OSError as exc:
        raise DataError(f"Cannot read {path.name}: {exc}") from exc
    return entries


def truncate(path: Path) -> None:
    """Empty a file, creating it if it does not exist yet."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        path.write_text("", encoding="utf-8")
    except OSError as exc:
        raise DataError(f"Cannot truncate {path.name}: {exc}") from exc
