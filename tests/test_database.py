import sqlite3
from pathlib import Path

import pytest

from sifo_game_hub.database import SCHEMA_VERSION, Database


def test_game_crud_and_search(tmp_path: Path):
    db = Database(tmp_path / "hub.db")
    gid = db.add_game("Portal 2", "/games/portal2.exe")
    assert db.get_game(gid)["name"] == "Portal 2"
    assert len(db.list_games("port")) == 1
    db.update_game(gid, "Portal 2 Updated", "/games/p2.exe", "cover.png", "-windowed")
    game = db.get_game(gid)
    assert game["cover_path"] == "cover.png" and game["launch_args"] == "-windowed"
    db.remove_game(gid)
    assert db.get_game(gid) is None


def test_duplicate_path_rejected(tmp_path: Path):
    db = Database(tmp_path / "hub.db")
    db.add_game("One", "/same.exe")
    with pytest.raises(sqlite3.IntegrityError):
        db.add_game("Two", "/same.exe")


def test_settings_upsert(tmp_path: Path):
    db = Database(tmp_path / "hub.db")
    db.set_setting("theme", "dark")
    db.set_setting("theme", "light")
    assert db.get_settings()["theme"] == "light"


def test_validation(tmp_path: Path):
    db = Database(tmp_path / "hub.db")
    with pytest.raises(ValueError):
        db.add_game("", "/x.exe")
    with pytest.raises(LookupError):
        db.update_game(999, "x", "/x.exe")


def test_search_escapes_wildcards(tmp_path: Path):
    db = Database(tmp_path / "hub.db")
    db.add_game("100% Orange Juice", "/a.exe")
    db.add_game("Other", "/b.exe")
    assert [g["name"] for g in db.list_games("%")] == ["100% Orange Juice"]
    assert db.list_games("_") == []


def test_favorites_and_filter(tmp_path: Path):
    db = Database(tmp_path / "hub.db")
    a = db.add_game("A", "/a.exe")
    db.add_game("B", "/b.exe")
    db.set_favorite(a, True)
    assert [g["name"] for g in db.list_games(favorites_only=True)] == ["A"]
    db.set_favorite(a, False)
    assert db.list_games(favorites_only=True) == []


def test_playtime_and_launch_tracking(tmp_path: Path):
    db = Database(tmp_path / "hub.db")
    gid = db.add_game("A", "/a.exe")
    assert db.get_game(gid)["last_played"] is None
    db.mark_launched(gid)
    db.add_playtime(gid, 90)
    db.add_playtime(gid, 30)
    db.add_playtime(gid, -5)   # ignored
    game = db.get_game(gid)
    assert game["play_seconds"] == 120 and game["launch_count"] == 1 and game["last_played"]
    assert db.stats() == {"games": 1, "play_seconds": 120, "favorites": 0}
    assert [g["id"] for g in db.recent_played()] == [gid]


def test_sorting(tmp_path: Path):
    db = Database(tmp_path / "hub.db")
    b = db.add_game("banana", "/b.exe")
    a = db.add_game("Apple", "/a.exe")
    c = db.add_game("cherry", "/c.exe")
    db.add_playtime(b, 500)
    db.add_playtime(c, 100)
    with db.connect() as conn:
        conn.execute("UPDATE games SET last_played='2026-01-02T00:00:00+00:00' WHERE id=?", (c,))
        conn.execute("UPDATE games SET last_played='2026-01-01T00:00:00+00:00' WHERE id=?", (b,))
    names = lambda sort: [g["name"] for g in db.list_games(sort=sort)]  # noqa: E731
    assert names("name") == ["Apple", "banana", "cherry"]
    assert names("playtime") == ["banana", "cherry", "Apple"]
    assert names("last_played") == ["cherry", "banana", "Apple"]   # never-played goes last
    assert names("added") == ["cherry", "Apple", "banana"]
    assert names("nonsense; DROP TABLE games") == names("added")   # unknown sort falls back safely
    assert a


def test_migration_from_v2_0_0_database_keeps_data(tmp_path: Path):
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as conn:    # exact 2.0.0 schema, no user_version
        conn.executescript("""
            CREATE TABLE games (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
                executable_path TEXT NOT NULL UNIQUE, cover_path TEXT NOT NULL DEFAULT '',
                added_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            INSERT INTO games(name, executable_path) VALUES ('Old Game', 'C:/old.exe');
            INSERT INTO settings VALUES ('theme', 'light');
        """)
    conn.close()
    db = Database(path)
    assert db.schema_version() == SCHEMA_VERSION
    game = db.list_games()[0]
    assert game["name"] == "Old Game" and game["favorite"] == 0 and game["play_seconds"] == 0
    assert db.get_settings()["theme"] == "light"
    assert (tmp_path / "old.db.bak-v0").exists()          # safety copy made before migrating
    Database(path)                                         # re-opening is a no-op
    assert len(db.list_games()) == 1


def test_export_import_roundtrip(tmp_path: Path):
    src = Database(tmp_path / "a.db")
    gid = src.add_game("Doom", "C:/doom.exe", "c.png", "-skill 3")
    src.set_favorite(gid, True)
    src.mark_launched(gid)
    src.add_playtime(gid, 600)
    data = src.export_library()
    dst = Database(tmp_path / "b.db")
    assert dst.import_library(data) == (1, 0)
    assert dst.import_library(data) == (0, 1)              # duplicates are skipped, not overwritten
    game = dst.list_games()[0]
    assert (game["name"], game["favorite"], game["play_seconds"], game["launch_args"]) == ("Doom", 1, 600, "-skill 3")


def test_import_rejects_garbage_and_sanitises(tmp_path: Path):
    db = Database(tmp_path / "hub.db")
    with pytest.raises(ValueError):
        db.import_library({"nope": 1})
    with pytest.raises(ValueError):
        db.import_library([1, 2])
    added, skipped = db.import_library({"games": [
        "text", {"name": "", "executable_path": "x"},
        {"name": "Ok", "executable_path": "ok.exe", "play_seconds": "abc", "last_played": "not a date"}]})
    assert (added, skipped) == (1, 2)
    game = db.list_games()[0]
    assert game["play_seconds"] == 0 and game["last_played"] is None
