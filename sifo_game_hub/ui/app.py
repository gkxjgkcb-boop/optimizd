"""SIFO GAME HUB main window: shell, navigation and application services."""
from __future__ import annotations

import json
import logging
import queue
import sqlite3
import threading
import tkinter as tk
from collections import deque
from pathlib import Path
from tkinter import messagebox

import customtkinter as ctk

from .. import i18n
from ..config import (APP_NAME, APP_VERSION, COVER_CACHE_DIR, DB_PATH, DEFAULT_SETTINGS,
                      MIN_SESSION_SECONDS, resource_path)
from ..database import Database
from ..i18n import t
from ..images import CoverCache
from ..optimizer.boost import GameBoost
from ..scanner import Candidate
from ..services import GameLauncher, SessionTracker, SystemMonitor, validate_executable
from . import theme as T
from .dialogs import AppPickerDialog, GameDialog, ImportDialog
from .pages import about, details, discover, home, library, optimizer, performance, settings, tools
from .widgets import ToastHost, font, panel, primary_button

ctk.set_default_color_theme("dark-blue")

NAV = (("Home", "⌂"), ("My Games", "▣"), ("Discover", "✦"), ("Performance", "◉"), ("Optimizer", "⚡"), ("Tools", "⌘"))
NAV_PREFS = (("Settings", "⚙"), ("About", "ⓘ"))
PAGES = {"Home": home.show, "My Games": library.show, "Discover": discover.show,
         "Performance": performance.show, "Optimizer": optimizer.show, "Tools": tools.show, "Settings": settings.show, "About": about.show}
HISTORY_POINTS = 60


class HubApp(ctk.CTk):
    def __init__(self, db: Database | None = None, covers: CoverCache | None = None):
        super().__init__()
        self.title(f"{APP_NAME}  •  v{APP_VERSION}")
        self.geometry("1240x790")
        self.minsize(980, 650)
        self.configure(fg_color=T.BG)
        self._set_window_icon()

        self.db = db or Database(DB_PATH)
        self.covers = covers or CoverCache(COVER_CACHE_DIR)
        self.settings: dict[str, str] = DEFAULT_SETTINGS | self.db.get_settings()
        i18n.set_language(self.settings.get("language") or i18n.detect_language())
        ctk.set_appearance_mode(self.settings.get("theme", "dark"))
        self.refresh_ms = self._refresh_ms_from(self.settings.get("refresh_seconds"))

        self.toasts = ToastHost(self)
        self.active_page = "Home"
        self.on_data_changed = None
        self.on_sample = None
        self.search_entry = None
        self._page_afters: list[str] = []
        self._finished: queue.Queue[tuple[int, int]] = queue.Queue()
        self.sessions = SessionTracker(lambda gid, secs: self._finished.put((gid, secs)))
        self.boost = GameBoost()
        self._boost_reports: queue.Queue[tuple[str, object]] = queue.Queue()
        self.optimizer_tab = "clean"

        SystemMonitor.snapshot()                       # prime CPU sampling
        self.latest = SystemMonitor.snapshot()
        self.cpu_history: deque[float] = deque(maxlen=HISTORY_POINTS)
        self.ram_history: deque[float] = deque(maxlen=HISTORY_POINTS)

        self._build_shell()
        self.bind("<Control-n>", lambda _e: self.open_add_game())
        self.bind("<Control-i>", lambda _e: self.open_import())
        self.bind("<Control-f>", lambda _e: self._focus_search())
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.navigate("Home")
        self._sample_id = self.after(1000, self._sample)
        self._poll_id = self.after(1500, self._poll_sessions)

    # ---------- shell ----------
    def _set_window_icon(self) -> None:
        icon = resource_path("assets", "icon.ico")
        if icon.is_file():
            try:
                self.iconbitmap(str(icon))
            except tk.TclError:
                pass                                   # non-Windows platforms cannot load .ico

    @staticmethod
    def _refresh_ms_from(value) -> int:
        try:
            return max(2, int(value)) * 1000
        except (TypeError, ValueError):
            return 3000

    def _build_shell(self) -> None:
        """(Re)build sidebar, top bar and content area. Right-to-left languages put the sidebar on the right."""
        rtl = i18n.is_rtl()
        sidebar_col, main_col = (1, 0) if rtl else (0, 1)
        self.grid_columnconfigure(sidebar_col, weight=0)
        self.grid_columnconfigure(main_col, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._build_sidebar(sidebar_col)
        self.main = ctk.CTkFrame(self, fg_color=T.BG, corner_radius=0)
        self.main.grid(row=0, column=main_col, sticky="nsew")
        self.main.grid_rowconfigure(1, weight=1)
        self.main.grid_columnconfigure(0, weight=1)
        self._build_topbar()
        self.body = ctk.CTkFrame(self.main, fg_color=T.BG, corner_radius=0)
        self.body.grid(row=1, column=0, sticky="nsew")

    def _rebuild_shell(self) -> None:
        self._cancel_page_afters()
        self.on_data_changed = self.on_sample = self.search_entry = None
        for child in self.winfo_children():
            child.destroy()
        self.toasts = ToastHost(self)
        self._build_shell()

    def _build_sidebar(self, column: int) -> None:
        rtl = i18n.is_rtl()
        self.sidebar = ctk.CTkFrame(self, width=224, fg_color=T.SIDEBAR, corner_radius=0, border_width=0)
        self.sidebar.grid(row=0, column=column, sticky="nsw")
        self.sidebar.grid_propagate(False)
        brand = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        brand.pack(fill="x", padx=21, pady=(27, 30))
        mark = ctk.CTkFrame(brand, width=40, height=40, corner_radius=12, fg_color=T.ACCENT)
        mark.pack(side=i18n.side("left"))
        mark.pack_propagate(False)
        ctk.CTkLabel(mark, text="S", font=font(23, True), text_color=T.ON_ACCENT).place(relx=.5, rely=.48, anchor="center")
        brand_text = ctk.CTkFrame(brand, fg_color="transparent")
        brand_text.pack(side=i18n.side("left"), padx=11)
        ctk.CTkLabel(brand_text, text="SIFO", font=font(19, True), text_color=T.TEXT).pack(anchor=i18n.anchor())
        ctk.CTkLabel(brand_text, text="GAME HUB", font=font(9, True), text_color=T.ACCENT).pack(anchor=i18n.anchor())
        ctk.CTkLabel(self.sidebar, text=t("side.workspace"), text_color=T.FAINT, font=font(10, True)).pack(
            anchor=i18n.anchor(), padx=22, pady=(0, 9))
        self.nav_buttons: dict[str, ctk.CTkButton] = {}
        for name, glyph in NAV:
            self._nav_button(name, glyph)
        ctk.CTkLabel(self.sidebar, text=t("side.preferences"), text_color=T.FAINT, font=font(10, True)).pack(
            anchor=i18n.anchor(), padx=22, pady=(28, 9))
        for name, glyph in NAV_PREFS:
            self._nav_button(name, glyph)
        ctk.CTkFrame(self.sidebar, fg_color="transparent").pack(fill="both", expand=True)
        status = panel(self.sidebar, color=T.SURFACE, radius=12)
        status.pack(fill="x", padx=14, pady=(0, 12))
        ctk.CTkLabel(status, text=t("side.space"), text_color=T.MUTED, font=font(9, True)).pack(
            anchor=i18n.anchor(), padx=12, pady=(11, 3))
        ctk.CTkLabel(status, text=t("side.ready"), text_color=T.GREEN, font=font(10, True)).pack(
            anchor=i18n.anchor(), padx=12, pady=(0, 11))
        ctk.CTkLabel(self.sidebar, text=t("side.version", v=APP_VERSION), text_color=T.FAINT, font=font(9)).pack(
            anchor=i18n.anchor(), padx=20, pady=(0, 18))

    def _nav_button(self, name: str, glyph: str) -> None:
        label = t(f"nav.{name}")
        text = f"{label}     {glyph}  " if i18n.is_rtl() else f"  {glyph}     {label}"
        button = ctk.CTkButton(self.sidebar, text=text, anchor=i18n.anchor(), height=43, corner_radius=10,
                               fg_color="transparent", hover_color=T.SURFACE_2, text_color=T.MUTED, font=font(13),
                               command=lambda n=name: self.navigate(n))
        button.pack(fill="x", padx=12, pady=3)
        self.nav_buttons[name] = button

    def _build_topbar(self) -> None:
        top = ctk.CTkFrame(self.main, height=66, fg_color=T.BG, corner_radius=0)
        top.grid(row=0, column=0, sticky="ew", padx=28)
        top.grid_propagate(False)
        ctk.CTkLabel(top, text=t("top.tagline"), text_color=T.MUTED, font=font(10, True)).pack(
            side=i18n.side("left"), pady=23)
        primary_button(top, t("top.add"), self.open_add_game, width=140, height=36).pack(side=i18n.side("right"), pady=14)

    # ---------- navigation and page lifecycle ----------
    def _highlight(self, page: str) -> None:
        self.active_page = page
        for name, button in self.nav_buttons.items():
            button.configure(fg_color=T.ACCENT_SOFT if name == page else "transparent",
                             text_color=T.TEXT if name == page else T.MUTED)

    def navigate(self, page: str) -> None:
        self._highlight(page)
        PAGES[page](self)

    def show_game_details(self, game_id: int) -> None:
        self._highlight("My Games")
        details.show(self, game_id)

    def _cancel_page_afters(self) -> None:
        for after_id in self._page_afters:
            try:
                self.after_cancel(after_id)
            except tk.TclError:
                pass
        self._page_afters = []

    def clear(self) -> None:
        """Called by every page before it builds itself."""
        self._cancel_page_afters()
        self.on_data_changed = None
        self.on_sample = None
        self.search_entry = None
        for widget in self.body.winfo_children():
            widget.destroy()

    def after_page(self, ms: int, callback) -> str:
        """Schedule ``callback`` and cancel it automatically when the page changes."""
        after_id = self.after(ms, callback)
        self._page_afters.append(after_id)
        return after_id

    def cancel_page_after(self, after_id: str) -> None:
        try:
            self.after_cancel(after_id)
        except tk.TclError:
            pass
        if after_id in self._page_afters:
            self._page_afters.remove(after_id)

    def notify_data_changed(self) -> None:
        if self.on_data_changed is not None:
            try:
                self.on_data_changed()
            except tk.TclError:
                logging.exception("Page refresh failed")

    def _focus_search(self) -> None:
        if self.search_entry is None:
            self.navigate("My Games")
        if self.search_entry is not None:
            self.search_entry.focus_set()

    # ---------- background loops ----------
    def _sample(self) -> None:
        self.latest = SystemMonitor.snapshot()
        self.cpu_history.append(float(self.latest.get("cpu_percent") or 0.0))
        self.ram_history.append(float(self.latest.get("ram_percent") or 0.0))
        if self.on_sample is not None:
            try:
                self.on_sample()
            except tk.TclError:
                self.on_sample = None
        self._sample_id = self.after(self.refresh_ms, self._sample)

    def _poll_sessions(self) -> None:
        changed = False
        while True:
            try:
                game_id, seconds = self._finished.get_nowait()
            except queue.Empty:
                break
            changed = True
            self._boost_stop(game_id)
            if seconds >= MIN_SESSION_SECONDS:
                self.db.add_playtime(game_id, seconds)
                game = self.db.get_game(game_id)
                if game:
                    self.toasts.show(t("toast.played", name=game["name"], time=i18n.playtime(seconds)), "success")
        self._show_boost_reports()
        if changed:
            self.notify_data_changed()
        self._poll_id = self.after(1500, self._poll_sessions)

    # ---------- game actions ----------
    def is_running(self, game_id: int) -> bool:
        return self.sessions.is_running(game_id)

    def launch_game(self, game: dict) -> None:
        game_id = game["id"]
        if self.is_running(game_id):
            self.toasts.show(t("toast.running", name=game["name"]))
            return
        try:
            process = GameLauncher.launch(game["executable_path"], game.get("launch_args", ""))
        except Exception as exc:
            logging.exception("Game launch failed")
            messagebox.showerror(t("msg.launch_failed"), str(exc), parent=self)
            return
        self.db.mark_launched(game_id)
        if process is not None:
            self.sessions.track(game_id, process)
            self.toasts.show(t("toast.launched", name=game["name"]), "success")
            if self.settings.get("game_boost") == "1":
                self._boost_start(game_id, process.pid)
        else:
            self.toasts.show(t("toast.launched_admin", name=game["name"]))
        self.notify_data_changed()

    def toggle_favorite(self, game: dict) -> None:
        self.db.set_favorite(game["id"], not game.get("favorite"))
        self.notify_data_changed()

    def open_add_game(self) -> None:
        GameDialog(self, title=t("dlg.add_title"), covers=self.covers,
                   on_save=lambda values: self._save_game(None, values))

    def open_edit_game(self, game: dict) -> None:
        GameDialog(self, title=t("dlg.edit_title"), covers=self.covers, initial=game,
                   on_save=lambda values: self._save_game(game["id"], values))

    def open_import(self) -> None:
        ImportDialog(self, existing_paths=lambda: [g["executable_path"] for g in self.db.list_games()],
                     on_add=self.import_candidates)

    def import_candidates(self, candidates: list[Candidate]) -> int:
        added = 0
        for candidate in candidates:
            try:
                self.db.add_game(candidate.name, str(Path(candidate.path)))
                added += 1
            except (sqlite3.IntegrityError, ValueError):
                continue                                # already in the library / invalid entry
        if added:
            self.toasts.show(t("toast.imported", n=added), "success")
            self.navigate("My Games")
        return added

    def _save_game(self, game_id: int | None, values: dict) -> str | None:
        """Validate and store a game. Returns an error message for the dialog, or None on success."""
        if not values["name"]:
            return t("err.name")
        problem = validate_executable(values["executable_path"])
        if problem:
            return t(f"validate.{problem}")
        if values["cover_path"] and not Path(values["cover_path"]).is_file():
            return t("err.cover")
        executable = str(Path(values["executable_path"]))
        try:
            if game_id is None:
                self.db.add_game(values["name"], executable, values["cover_path"], values["launch_args"])
                self.toasts.show(t("toast.added", name=values["name"]), "success")
                self.navigate("My Games")
            else:
                self.db.update_game(game_id, values["name"], executable, values["cover_path"], values["launch_args"])
                self.toasts.show(t("toast.updated"), "success")
                self.show_game_details(game_id)
        except sqlite3.IntegrityError:
            return t("err.duplicate")
        except (ValueError, LookupError) as exc:
            return str(exc)
        return None

    def remove_game(self, game: dict) -> None:
        if messagebox.askyesno(t("msg.remove_title"), t("msg.remove_body", name=game["name"]), parent=self):
            self.db.remove_game(game["id"])
            self.toasts.show(t("toast.removed", name=game["name"]))
            self.navigate("My Games")

    # ---------- Game Boost ----------
    def boost_apps(self) -> list[str]:
        try:
            data = json.loads(self.settings.get("boost_close_apps", "[]"))
        except ValueError:
            return []
        return [name for name in data if isinstance(name, str)] if isinstance(data, list) else []

    def set_boost_apps(self, names: list[str]) -> None:
        unique: dict[str, str] = {}
        for name in names:
            unique.setdefault(name.lower(), name)               # keep the first spelling
        self.set_setting("boost_close_apps", json.dumps(sorted(unique.values(), key=str.lower)))

    def open_app_picker(self, on_done) -> None:
        AppPickerDialog(self, selected=self.boost_apps(),
                        on_save=lambda names: (self.set_boost_apps(names), on_done()))

    def _boost_start(self, game_id: int, pid: int) -> None:
        apps = self.boost_apps()
        restore = self.settings.get("boost_restore_apps", "1") == "1"

        def work() -> None:
            try:
                self._boost_reports.put(("on", self.boost.apply(game_id, pid, apps, restore)))
            except Exception:
                logging.exception("Game Boost failed to start")

        threading.Thread(target=work, daemon=True).start()

    def _boost_stop(self, game_id: int) -> None:
        def work() -> None:
            try:
                report = self.boost.release(game_id)
                if report is not None:
                    self._boost_reports.put(("off", report))
            except Exception:
                logging.exception("Game Boost failed to restore")

        threading.Thread(target=work, daemon=True).start()

    def _show_boost_reports(self) -> None:
        while True:
            try:
                kind, report = self._boost_reports.get_nowait()
            except queue.Empty:
                return
            if kind == "off":
                self.toasts.show(t("opt.boost_off"))
                continue
            parts = []
            if report.plan_changed:
                parts.append(t("opt.boost_plan_detail"))
            if report.priority_set:
                parts.append(t("opt.boost_priority_detail"))
            if report.closed:
                parts.append(t("opt.boost_closed_detail", n=len(report.closed)))
            if parts:
                self.toasts.show(t("opt.boost_on", details=", ".join(parts)), "success", 4500)

    # ---------- settings / tools ----------
    def set_setting(self, key: str, value: str) -> None:
        self.db.set_setting(key, value)
        self.settings[key] = value

    def set_theme(self, value: str) -> None:
        self.set_setting("theme", value)
        ctk.set_appearance_mode(value)

    def set_language(self, code: str) -> None:
        code = i18n.set_language(code)
        self.set_setting("language", code)
        self._rebuild_shell()
        self.navigate("Settings")

    def set_refresh_seconds(self, value: str) -> None:
        self.set_setting("refresh_seconds", value)
        self.refresh_ms = self._refresh_ms_from(value)

    def safe_tool(self, command) -> None:
        try:
            command()
        except Exception as exc:
            logging.exception("Tool failed")
            self.toasts.show(t("toast.unavailable", error=exc), "error", 5000)

    # ---------- errors and shutdown ----------
    def report_callback_exception(self, exc, val, tb) -> None:
        logging.error("Unhandled UI error", exc_info=(exc, val, tb))
        try:
            self.toasts.show(t("toast.error"), "error", 6000)
        except Exception:
            pass

    def _on_close(self) -> None:
        for after_id in (getattr(self, "_sample_id", None), getattr(self, "_poll_id", None), *self._page_afters):
            if after_id is not None:
                try:
                    self.after_cancel(after_id)
                except tk.TclError:
                    pass
        try:
            self.boost.restore_all()                   # never leave the PC on a boosted power plan
        except Exception:
            logging.exception("Game Boost restore on exit failed")
        try:                                           # keep playtime of games still running
            counted: set[int] = set()
            for game_id, seconds in self.sessions.running_elapsed().items():
                counted.add(game_id)
                if seconds >= MIN_SESSION_SECONDS:
                    self.db.add_playtime(game_id, seconds)
            while not self._finished.empty():
                game_id, seconds = self._finished.get_nowait()
                if game_id not in counted and seconds >= MIN_SESSION_SECONDS:
                    self.db.add_playtime(game_id, seconds)
        except Exception:
            logging.exception("Could not save playtime on exit")
        self.destroy()
