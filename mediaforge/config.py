"""Shared runtime configuration."""
from __future__ import annotations

import os
from pathlib import Path


def get_database_path() -> str:
    explicit = os.environ.get("MEDIAFORGE_DB", "").strip()
    if explicit:
        return explicit
    data_dir = Path(os.environ.get("MEDIAFORGE_DATA_DIR", str(Path.home() / ".dsh-mediaforge")))
    return str(data_dir / "mediaforge.sqlite3")
