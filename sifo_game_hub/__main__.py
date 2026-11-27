from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler

from .config import APP_DIR, APP_NAME, LOG_PATH, SINGLE_INSTANCE_PORT
from .instance import SingleInstance


def _setup_logging() -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(LOG_PATH, maxBytes=512 * 1024, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)

    def _log_uncaught(exc_type, exc, tb):
        logging.critical("Uncaught exception", exc_info=(exc_type, exc, tb))
        sys.__excepthook__(exc_type, exc, tb)

    sys.excepthook = _log_uncaught


def _notify(message: str) -> None:
    """Show a message even before the main window exists."""
    try:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        messagebox.showinfo(APP_NAME, message)
        root.destroy()
    except Exception:  # no display available
        print(message, file=sys.stderr)


def main() -> None:
    _setup_logging()
    instance = SingleInstance(SINGLE_INSTANCE_PORT)
    if not instance.acquire():
        _notify(f"{APP_NAME} is already running.")
        return
    try:
        from .ui.app import HubApp
        app = HubApp()
        app.mainloop()
    except ModuleNotFoundError as exc:
        logging.exception("A required application dependency is missing")
        if exc.name == "customtkinter":
            raise SystemExit("CustomTkinter is not installed. Run: python -m pip install -r requirements.txt") from exc
        raise
    except Exception:
        logging.exception("Application startup failed")
        raise
    finally:
        instance.release()


if __name__ == "__main__":
    main()
