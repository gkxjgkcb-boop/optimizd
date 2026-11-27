import json
from pathlib import Path

import pytest

from sifo_game_hub.backup import export_to_file, import_from_file
from sifo_game_hub.database import Database


def test_file_roundtrip(tmp_path: Path):
    src = Database(tmp_path / "a.db")
    src.add_game("Æther ✓", "C:/games/ae.exe")
    out = tmp_path / "lib.json"
    assert export_to_file(src, out) == 1
    assert json.loads(out.read_text(encoding="utf-8"))["games"][0]["name"] == "Æther ✓"
    dst = Database(tmp_path / "b.db")
    assert import_from_file(dst, out) == (1, 0)


def test_invalid_json_file(tmp_path: Path):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError):
        import_from_file(Database(tmp_path / "a.db"), bad)
