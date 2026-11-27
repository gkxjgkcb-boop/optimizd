"""Modal dialogs: add/edit a game, and import games found on this PC."""
from __future__ import annotations

import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog
from typing import Callable

import customtkinter as ctk

from .. import i18n
from ..config import resource_path
from ..formatting import format_size, shorten
from ..i18n import t
from ..optimizer.boost import list_user_apps
from ..scanner import Candidate, epic_games, filter_new, gog_games, scan_folder, steam_games
from . import theme as T
from .widgets import font, primary_button, secondary_button


def _prepare_window(dialog, master) -> None:
    dialog.resizable(False, False)
    dialog.configure(fg_color=T.BG)
    dialog.transient(master)
    dialog.update_idletasks()
    try:
        width, height = dialog.winfo_reqwidth(), dialog.winfo_reqheight()
        x = master.winfo_rootx() + (master.winfo_width() - width) // 2
        y = master.winfo_rooty() + (master.winfo_height() - height) // 3
        dialog.geometry(f"+{max(0, x)}+{max(0, y)}")
    except tk.TclError:
        pass
    dialog.after(120, lambda: _take_focus(dialog))
    dialog.after(260, lambda: _set_icon(dialog))   # CustomTkinter resets the icon shortly after creation


def _take_focus(dialog) -> None:
    try:
        dialog.grab_set()
        dialog.focus_force()
    except tk.TclError:
        pass


def _set_icon(dialog) -> None:
    icon = resource_path("assets", "icon.ico")
    if icon.is_file():
        try:
            dialog.iconbitmap(str(icon))
        except tk.TclError:
            pass


class GameDialog(ctk.CTkToplevel):
    """One form for adding and editing a game.

    ``on_save(values)`` returns None on success or an error message to keep the dialog open.
    """

    def __init__(self, master, *, title: str, on_save: Callable[[dict], str | None],
                 initial: dict | None = None, covers=None):
        super().__init__(master)
        initial = initial or {}
        self._on_save, self._covers = on_save, covers
        self.title(title)
        self.name_var = tk.StringVar(master=self, value=initial.get("name", ""))
        self.exe_var = tk.StringVar(master=self, value=initial.get("executable_path", ""))
        self.args_var = tk.StringVar(master=self, value=initial.get("launch_args", ""))
        self.cover_var = tk.StringVar(master=self, value=initial.get("cover_path", ""))

        body = ctk.CTkFrame(self, fg_color=T.SURFACE, corner_radius=14, border_width=1, border_color=T.BORDER)
        body.pack(fill="both", expand=True, padx=18, pady=18)
        body.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(body, text=title.upper(), text_color=T.TEXT, font=font(15, True)).grid(
            row=0, column=0, columnspan=3, sticky=i18n.anchor(), padx=20, pady=(18, 10))
        self.name_entry = self._field(body, 1, t("dlg.name"), self.name_var)
        self._field(body, 2, t("dlg.exe"), self.exe_var, self._browse_exe)
        self._field(body, 3, t("dlg.args"), self.args_var)
        self._field(body, 4, t("dlg.cover"), self.cover_var, self._browse_cover)

        self._preview_holder = ctk.CTkFrame(body, fg_color="transparent")
        self._preview_holder.grid(row=5, column=1, sticky=i18n.anchor(), pady=(2, 4))
        self._preview = None
        self._update_preview()
        self.cover_var.trace_add("write", lambda *_: self._update_preview())

        self.error = ctk.CTkLabel(body, text="", text_color=T.RED, wraplength=440, justify=i18n.justify(), font=font(11))
        self.error.grid(row=6, column=0, columnspan=3, sticky=i18n.anchor(), padx=20, pady=(4, 0))
        buttons = ctk.CTkFrame(body, fg_color="transparent")
        buttons.grid(row=7, column=0, columnspan=3, sticky="w" if i18n.is_rtl() else "e", padx=20, pady=(8, 18))
        secondary_button(buttons, t("dlg.cancel"), self.destroy, width=90, height=36).pack(side=i18n.side("left"), padx=(0, 8))
        primary_button(buttons, t("dlg.save"), self._save, width=120, height=36).pack(side=i18n.side("left"))
        self.bind("<Return>", lambda _e: self._save())
        self.bind("<Escape>", lambda _e: self.destroy())
        _prepare_window(self, master)

    def _field(self, parent, row, label, var, browse=None):
        ctk.CTkLabel(parent, text=label, text_color=T.MUTED, font=font(11, True)).grid(
            row=row, column=0, sticky=i18n.anchor(), padx=(20, 12), pady=7)
        entry = ctk.CTkEntry(parent, textvariable=var, height=36, width=330, fg_color=T.SURFACE_2,
                             border_color=T.BORDER, text_color=T.TEXT)
        entry.grid(row=row, column=1, sticky="ew", pady=7, padx=(0, 0 if browse else 20), columnspan=1 if browse else 2)
        if browse:
            secondary_button(parent, t("dlg.browse"), browse, width=88, height=36).grid(row=row, column=2, padx=(8, 20))
        return entry

    def _browse_exe(self) -> None:
        current = self.exe_var.get().strip()
        initial = str(Path(current).parent) if current and Path(current).parent.is_dir() else None
        path = filedialog.askopenfilename(parent=self, title=t("dlg.choose_exe"), initialdir=initial,
                                          filetypes=[(t("dlg.ft_exe"), "*.exe"), (t("dlg.ft_all"), "*.*")])
        if path:
            self.exe_var.set(path)
            if not self.name_var.get().strip():
                self.name_var.set(Path(path).stem)

    def _browse_cover(self) -> None:
        path = filedialog.askopenfilename(parent=self, title=t("dlg.choose_cover"),
                                          filetypes=[(t("dlg.ft_images"), "*.png *.jpg *.jpeg *.webp *.bmp")])
        if path:
            self.cover_var.set(path)

    def _update_preview(self) -> None:
        if self._preview is not None:
            self._preview.destroy()
        image = None
        path = self.cover_var.get().strip()
        if self._covers is not None and path:
            image = self._covers.get(path, (128, 72))
        if image is not None:
            self._preview = ctk.CTkLabel(self._preview_holder, text="", image=image)
        else:
            self._preview = ctk.CTkLabel(self._preview_holder, text=t("dlg.no_cover") if not path else t("dlg.bad_cover"),
                                         width=128, height=72, fg_color=T.SURFACE_2, text_color=T.MUTED,
                                         corner_radius=8, font=font(10))
        self._preview.pack()

    def _save(self) -> None:
        values = {"name": self.name_var.get().strip(), "executable_path": self.exe_var.get().strip(),
                  "launch_args": self.args_var.get().strip(), "cover_path": self.cover_var.get().strip()}
        problem = self._on_save(values)
        if problem:
            self.error.configure(text=problem)
        else:
            self.destroy()


class ImportDialog(ctk.CTkToplevel):
    """Scan a folder / Steam / Epic / GOG in the background and let the user pick games to add."""

    POLL_MS = 150

    def __init__(self, master, *, existing_paths: Callable[[], list[str]],
                 on_add: Callable[[list[Candidate]], int]):
        super().__init__(master)
        self._existing_paths, self._on_add = existing_paths, on_add
        self._items: list[tuple[Candidate, tk.BooleanVar]] = []
        self._results: queue.Queue = queue.Queue()
        self._poll_id = None
        self._busy = False
        self.title(t("imp.title"))

        body = ctk.CTkFrame(self, fg_color=T.SURFACE, corner_radius=14, border_width=1, border_color=T.BORDER)
        body.pack(fill="both", expand=True, padx=18, pady=18)
        ctk.CTkLabel(body, text=t("imp.title").upper(), text_color=T.TEXT, font=font(15, True)).pack(
            anchor=i18n.anchor(), padx=20, pady=(18, 2))
        ctk.CTkLabel(body, text=t("imp.intro"), text_color=T.MUTED, wraplength=560, justify=i18n.justify()).pack(
            anchor=i18n.anchor(), padx=20, pady=(0, 10))
        sources = ctk.CTkFrame(body, fg_color="transparent")
        sources.pack(fill="x", padx=16)
        self.source_buttons = [
            secondary_button(sources, t("imp.folder"), self._pick_folder, height=34),
            secondary_button(sources, "Steam", lambda: self._start(steam_games), height=34, width=80),
            secondary_button(sources, "Epic Games", lambda: self._start(epic_games), height=34, width=100),
            secondary_button(sources, "GOG", lambda: self._start(gog_games), height=34, width=70),
        ]
        for button in self.source_buttons:
            button.pack(side=i18n.side("left"), padx=4)
        self.status = ctk.CTkLabel(body, text="", text_color=T.MUTED, font=font(11))
        self.status.pack(anchor=i18n.anchor(), padx=22, pady=(10, 4))
        self.listing = ctk.CTkScrollableFrame(body, fg_color=T.SURFACE_2, corner_radius=10, width=560, height=250)
        self.listing.pack(fill="both", expand=True, padx=18, pady=(0, 8))
        footer = ctk.CTkFrame(body, fg_color="transparent")
        footer.pack(fill="x", padx=16, pady=(0, 16))
        secondary_button(footer, t("imp.select_all"), lambda: self._set_all(True), height=32).pack(side=i18n.side("left"), padx=4)
        secondary_button(footer, t("imp.select_none"), lambda: self._set_all(False), height=32).pack(side=i18n.side("left"), padx=4)
        secondary_button(footer, t("imp.close"), self.destroy, height=32, width=80).pack(side=i18n.side("right"), padx=4)
        self.add_button = primary_button(footer, t("imp.add_selected", n=0), self._add, height=32, state="disabled")
        self.add_button.pack(side=i18n.side("right"), padx=4)
        self.bind("<Escape>", lambda _e: self.destroy())
        _prepare_window(self, master)

    # ----- scanning (background thread, polled from the UI thread) -----
    def _pick_folder(self) -> None:
        folder = filedialog.askdirectory(parent=self, title=t("imp.choose_folder"))
        if folder:
            self._start(lambda: scan_folder(folder))

    def _start(self, work: Callable[[], list[Candidate]]) -> None:
        if self._busy:
            return
        self._busy = True
        self.status.configure(text=t("imp.scanning"), text_color=T.MUTED)

        def target() -> None:
            try:
                self._results.put(("ok", work()))
            except Exception as exc:  # report any scanner failure instead of dying silently
                self._results.put(("error", str(exc)))

        threading.Thread(target=target, daemon=True).start()
        self._poll_id = self.after(self.POLL_MS, self._poll)

    def _poll(self) -> None:
        try:
            kind, payload = self._results.get_nowait()
        except queue.Empty:
            try:
                self._poll_id = self.after(self.POLL_MS, self._poll)
            except tk.TclError:
                pass
            return
        self._busy = False
        if kind == "error":
            self.status.configure(text=t("imp.error", error=payload), text_color=T.RED)
            return
        known = [candidate.path for candidate, _ in self._items]
        fresh = filter_new(payload, [*self._existing_paths(), *known])
        for candidate in fresh:
            self._items.append((candidate, tk.BooleanVar(master=self, value=True)))
        self.status.configure(text=t("imp.found", n=len(fresh)) if fresh else t("imp.none"),
                              text_color=T.GREEN if fresh else T.MUTED)
        self._render()

    # ----- list -----
    def _render(self) -> None:
        for child in self.listing.winfo_children():
            child.destroy()
        for candidate, var in self._items:
            label = f"{shorten(candidate.name, 34)}   —   {shorten(candidate.path, 58)}"
            ctk.CTkCheckBox(self.listing, text=label, variable=var, command=self._refresh_count,
                            fg_color=T.ACCENT, hover_color=T.ACCENT_HOVER, text_color=T.TEXT,
                            font=font(11)).pack(anchor=i18n.anchor(), padx=10, pady=5)
        self._refresh_count()

    def _selected(self) -> list[Candidate]:
        return [candidate for candidate, var in self._items if var.get()]

    def _refresh_count(self) -> None:
        count = len(self._selected())
        self.add_button.configure(text=t("imp.add_selected", n=count), state="normal" if count else "disabled")

    def _set_all(self, value: bool) -> None:
        for _, var in self._items:
            var.set(value)
        self._refresh_count()

    def _add(self) -> None:
        chosen = self._selected()
        if chosen and self._on_add(chosen) > 0:
            self.destroy()

    def destroy(self) -> None:
        if self._poll_id is not None:
            try:
                self.after_cancel(self._poll_id)
            except tk.TclError:
                pass
            self._poll_id = None
        super().destroy()




class AppPickerDialog(ctk.CTkToplevel):
    """Choose the background apps Game Boost may close. System processes are never offered."""

    def __init__(self, master, *, selected: list[str], on_save: Callable[[list[str]], None], apps=None):
        super().__init__(master)
        self._on_save = on_save
        self.title(t("opt.picker_title"))
        if apps is None:
            try:
                apps = list_user_apps()
            except Exception:
                apps = []
        running = {app["name"].lower() for app in apps}
        rows = [(app["name"], format_size(app["memory"])) for app in apps]
        rows += [(name, t("opt.picker_not_running")) for name in selected if name.lower() not in running]
        chosen = {name.lower() for name in selected}
        self._items: list[tuple[str, tk.BooleanVar]] = []

        body = ctk.CTkFrame(self, fg_color=T.SURFACE, corner_radius=14, border_width=1, border_color=T.BORDER)
        body.pack(fill="both", expand=True, padx=18, pady=18)
        ctk.CTkLabel(body, text=t("opt.picker_title").upper(), text_color=T.TEXT, font=font(15, True)).pack(
            anchor=i18n.anchor(), padx=20, pady=(18, 2))
        ctk.CTkLabel(body, text=t("opt.picker_intro"), text_color=T.MUTED, wraplength=520,
                     justify=i18n.justify()).pack(anchor=i18n.anchor(), padx=20, pady=(0, 10))
        listing = ctk.CTkScrollableFrame(body, fg_color=T.SURFACE_2, corner_radius=10, width=520, height=300)
        listing.pack(fill="both", expand=True, padx=18, pady=(0, 8))
        if not rows:
            ctk.CTkLabel(listing, text=t("opt.picker_none"), text_color=T.MUTED).pack(pady=30)
        for name, note in rows:
            var = tk.BooleanVar(master=self, value=name.lower() in chosen)
            self._items.append((name, var))
            ctk.CTkCheckBox(listing, text=f"{shorten(name, 34)}   —   {note}", variable=var, fg_color=T.ACCENT,
                            hover_color=T.ACCENT_HOVER, text_color=T.TEXT, font=font(11)).pack(
                anchor=i18n.anchor(), padx=10, pady=5)
        footer = ctk.CTkFrame(body, fg_color="transparent")
        footer.pack(fill="x", padx=16, pady=(0, 16))
        primary_button(footer, t("opt.picker_save"), self._save, height=34, width=110).pack(side=i18n.side("right"), padx=4)
        secondary_button(footer, t("dlg.cancel"), self.destroy, height=34, width=90).pack(side=i18n.side("right"), padx=4)
        self.bind("<Escape>", lambda _e: self.destroy())
        _prepare_window(self, master)

    def _save(self) -> None:
        self._on_save([name for name, var in self._items if var.get()])
        self.destroy()
