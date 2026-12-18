"""Filesystem locations for the application.

The pristine dataset in ``data/`` is never modified. Mutable state lives
in ``data/runtime/`` (the sessions working copy) and in the action log at
the project root. Tests redirect both locations through environment
variables so they never touch the real data.
"""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def data_dir() -> Path:
    """Directory holding the original JSON datasets."""
    return Path(os.environ.get("ALCOVIA_DATA_DIR") or PROJECT_ROOT / "data")


def runtime_dir() -> Path:
    """Directory holding mutable working copies of the dataset."""
    return data_dir() / "runtime"


def sessions_working_copy() -> Path:
    """Path of the mutable sessions file."""
    return runtime_dir() / "sessions.json"


def actions_log_path() -> Path:
    """Path of the append-only action log."""
    return Path(
        os.environ.get("ALCOVIA_ACTIONS_LOG") or PROJECT_ROOT / "actions_log.jsonl"
    )
