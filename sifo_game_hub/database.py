"""SQLite persistence layer with versioned migrations."""
from __future__ import annotations

import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .formatting import parse_timestamp

SCHEMA_VERSION = 2

SORT_ORDERS = {
    "added": "added_at DESC, id DESC",
    "name": "name COLLATE NOCASE ASC, id ASC",
    "last_played": "last_played IS NULL, last_played DESC, id DESC",
    "playtime": "play_seconds DESC, id DESC",
}

# Columns introduced after the original 2.0.0 schema.
_V2_COLUMNS = (
    ("launch_args", "TEXT NOT NULL DEFAULT ''"),
    ("favorite", "INTEGER NOT NULL DEFAULT 0"),
    ("play_seconds", "INTEGER NOT NULL DEFAULT 0"),
    ("launch_count", "INTEGER NOT NULL DEFAULT 0"),
    ("last_played", "TEXT"),
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _as_int(value: Any) -> int:
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return 0


class Database:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def connect(self):
        """Yield a connection that is committed AND closed (releases the file lock on Windows)."""
        with closing(sqlite3.connect(self.path, timeout=10)) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            with conn:
                yield conn

    # ---------- schema ----------
    def initialize(self) -> None:
        with closing(sqlite3.connect(self.path, timeout=10)) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode = WAL")
            self._migrate(conn)

    def schema_version(self) -> int:
        with self.connect() as conn:
            return int(conn.execute("PRAGMA user_version").fetchone()[0])

    def _migrate(self, conn: sqlite3.Connection) -> None:
        version = int(conn.execute("PRAGMA user_version").fetchone()[0])
        if version >= SCHEMA_VERSION:
            return
        has_games = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='games'").fetchone()
        if has_games:
            self._backup_before_migration(conn, version)
        conn.execute("BEGIN")
        try:
            if version < 1:
                conn.execute("""CREATE TABLE IF NOT EXISTS games (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    executable_path TEXT NOT NULL UNIQUE,
                    cover_path TEXT NOT NULL DEFAULT '',
                    added_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
                conn.execute("""CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL)""")
            if version < 2:
                existing = {row["name"] for row in conn.execute("PRAGMA table_info(games)")}
                for column, ddl in _V2_COLUMNS:
                    if column not in existing:
                        conn.execute(f"ALTER TABLE games ADD COLUMN {column} {ddl}")
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            conn.commit()
        except Exception:
            conn.rollback()
            raise

    def _backup_before_migration(self, conn: sqlite3.Connection, version: int) -> None:
        backup = self.path.with_name(f"{self.path.name}.bak-v{version}")
        if backup.exists():
            return
        with closing(sqlite3.connect(backup)) as dest:
            conn.backup(dest)

    # ---------- games ----------
    def add_game(self, name: str, executable_path: str, cover_path: str = "",
                 launch_args: str = "") -> int:
        name = name.strip()
        if not name or not executable_path.strip():
            raise ValueError("Game name and executable path are required.")
        with self.connect() as conn:
            cur = conn.execute(
                "INSERT INTO games(name, executable_path, cover_path, launch_args) VALUES (?, ?, ?, ?)",
                (name, executable_path, cover_path, launch_args.strip()))
            return int(cur.lastrowid)

    def update_game(self, game_id: int, name: str, executable_path: str, cover_path: str = "",
                    launch_args: str = "") -> None:
        if not name.strip() or not executable_path.strip():
            raise ValueError("Game name and executable path are required.")
        with self.connect() as conn:
            cur = conn.execute(
                "UPDATE games SET name=?, executable_path=?, cover_path=?, launch_args=? WHERE id=?",
                (name.strip(), executable_path, cover_path, launch_args.strip(), game_id))
            if cur.rowcount == 0:
                raise LookupError("Game was not found.")

    def remove_game(self, game_id: int) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM games WHERE id=?", (game_id,))

    def get_game(self, game_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM games WHERE id=?", (game_id,)).fetchone()
            return dict(row) if row else None

    def list_games(self, search: str = "", *, favorites_only: bool = False,
                   sort: str = "added") -> list[dict[str, Any]]:
        escaped = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        order = SORT_ORDERS.get(sort, SORT_ORDERS["added"])  # whitelist: never interpolate user input
        where = "name LIKE ? ESCAPE '\\'" + (" AND favorite = 1" if favorites_only else "")
        with self.connect() as conn:
            rows = conn.execute(f"SELECT * FROM games WHERE {where} ORDER BY {order}",
                                (f"%{escaped}%",)).fetchall()
            return [dict(row) for row in rows]

    def recent_played(self, limit: int = 4) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM games WHERE last_played IS NOT NULL "
                                "ORDER BY last_played DESC, id DESC LIMIT ?", (limit,)).fetchall()
            return [dict(row) for row in rows]

    def set_favorite(self, game_id: int, favorite: bool) -> None:
        with self.connect() as conn:
            conn.execute("UPDATE games SET favorite=? WHERE id=?", (1 if favorite else 0, game_id))

    def mark_launched(self, game_id: int) -> None:
        with self.connect() as conn:
            conn.execute("UPDATE games SET last_played=?, launch_count=launch_count+1 WHERE id=?",
                         (_utc_now(), game_id))

    def add_playtime(self, game_id: int, seconds: int) -> None:
        seconds = int(seconds)
        if seconds <= 0:
            return
        with self.connect() as conn:
            conn.execute("UPDATE games SET play_seconds=play_seconds+? WHERE id=?", (seconds, game_id))

    def stats(self) -> dict[str, int]:
        with self.connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS games, COALESCE(SUM(play_seconds),0) AS play_seconds, "
                               "COALESCE(SUM(favorite),0) AS favorites FROM games").fetchone()
            return {"games": int(row["games"]), "play_seconds": int(row["play_seconds"]),
                    "favorites": int(row["favorites"])}

    # ---------- settings ----------
    def set_setting(self, key: str, value: str) -> None:
        with self.connect() as conn:
            conn.execute("INSERT INTO settings(key,value) VALUES(?,?) "
                         "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))

    def get_settings(self) -> dict[str, str]:
        with self.connect() as conn:
            return {row["key"]: row["value"] for row in conn.execute("SELECT key,value FROM settings")}

    # ---------- backup / restore ----------
    def export_library(self) -> dict[str, Any]:
        games = self.list_games(sort="added")
        fields = ("name", "executable_path", "cover_path", "launch_args", "favorite",
                  "play_seconds", "launch_count", "last_played", "added_at")
        return {"format": "sifo-game-hub-library", "version": 1, "exported_at": _utc_now(),
                "games": [{key: game.get(key) for key in fields} for game in games]}

    def import_library(self, data: Any) -> tuple[int, int]:
        """Merge a library export. Returns (added, skipped). Existing games are never overwritten."""
        if not isinstance(data, dict) or not isinstance(data.get("games"), list):
            raise ValueError("This file is not a SIFO GAME HUB library export.")
        added = skipped = 0
        now_sql = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        with self.connect() as conn:
            for item in data["games"]:
                if not isinstance(item, dict):
                    skipped += 1
                    continue
                name = str(item.get("name") or "").strip()
                path = str(item.get("executable_path") or "").strip()
                if not name or not path:
                    skipped += 1
                    continue
                last_played = item.get("last_played")
                last_played = str(last_played) if parse_timestamp(last_played) else None
                cur = conn.execute(
                    "INSERT OR IGNORE INTO games(name, executable_path, cover_path, launch_args, favorite, "
                    "play_seconds, launch_count, last_played, added_at) VALUES (?,?,?,?,?,?,?,?,?)",
                    (name, path, str(item.get("cover_path") or ""), str(item.get("launch_args") or ""),
                     1 if item.get("favorite") else 0, _as_int(item.get("play_seconds")),
                     _as_int(item.get("launch_count")), last_played,
                     str(item.get("added_at") or now_sql)))
                if cur.rowcount:
                    added += 1
                else:
                    skipped += 1
        return added, skipped
