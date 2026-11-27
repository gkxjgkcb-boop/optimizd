"""Application paths and defaults."""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "SIFO GAME HUB"
APP_VERSION = "2.3.0"
APP_DIR = Path(os.environ.get("APPDATA", Path.home())) / "SIFOGameHub"
DB_PATH = APP_DIR / "sifo_game_hub.db"
LOG_PATH = APP_DIR / "sifo_game_hub.log"
COVER_CACHE_DIR = APP_DIR / "cache" / "covers"

SINGLE_INSTANCE_PORT = 47653      # local-only socket used to prevent a second copy
MIN_SESSION_SECONDS = 5           # shorter sessions are ignored (launcher stubs, crashes)

DEFAULT_SETTINGS = {
    "theme": "dark",
    "refresh_seconds": "3",
    "view_mode": "grid",
    "sort": "added",
    "game_boost": "0",
    "boost_restore_apps": "1",
    "boost_close_apps": "[]",
}


def resource_path(*parts: str) -> Path:
    """Locate bundled files both from source and from a PyInstaller build."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base.joinpath(*parts)
