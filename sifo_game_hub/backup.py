"""Library export / import to JSON files."""
from __future__ import annotations

import json
from pathlib import Path

from .database import Database

MAX_IMPORT_BYTES = 5 * 1024 * 1024


def export_to_file(db: Database, path: Path | str) -> int:
    data = db.export_library()
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return len(data["games"])


def import_from_file(db: Database, path: Path | str) -> tuple[int, int]:
    path = Path(path)
    if path.stat().st_size > MAX_IMPORT_BYTES:
        raise ValueError("The selected file is too large to be a library export.")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("The selected file is not valid JSON.") from exc
    return db.import_library(data)
