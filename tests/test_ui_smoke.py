"""Opt-in end-to-end UI smoke test. Needs a display: run with SIFO_UI_TESTS=1 (e.g. on Windows)."""
import os
from pathlib import Path

import pytest


def test_every_page_and_game_lifecycle(tmp_path: Path):
    if os.environ.get("SIFO_UI_TESTS") != "1":
        pytest.skip("set SIFO_UI_TESTS=1 to run the UI smoke test")
    import tkinter as tk

    from sifo_game_hub.database import Database
    from sifo_game_hub.images import CoverCache
    from sifo_game_hub.ui.app import HubApp

    try:
        app = HubApp(db=Database(tmp_path / "hub.db"), covers=CoverCache(tmp_path / "cache"))
    except tk.TclError:
        pytest.skip("no display available")
    try:
        exe = tmp_path / "game.exe"
        exe.write_bytes(b"MZ")
        for page in ("Home", "My Games", "Discover", "Performance", "Tools", "Settings", "About"):
            app.navigate(page)
            app.update()
        assert app._save_game(None, {"name": "Smoke", "executable_path": str(exe),
                                     "launch_args": "", "cover_path": ""}) is None
        assert "already" in app._save_game(None, {"name": "Again", "executable_path": str(exe),
                                                  "launch_args": "", "cover_path": ""})
        game = app.db.list_games()[0]
        app.show_game_details(game["id"])
        app.toggle_favorite(game)
        app.navigate("Home")
        app.update()
        assert app.db.get_game(game["id"])["favorite"] == 1
    finally:
        app.destroy()
