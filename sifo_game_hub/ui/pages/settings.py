from __future__ import annotations

from datetime import datetime
from tkinter import filedialog

import customtkinter as ctk

from ... import i18n
from ...backup import export_to_file, import_from_file
from ...config import APP_DIR, APP_VERSION, DB_PATH
from ...i18n import LANGUAGES, anchor, justify, side, t
from ...services import GameTools
from .. import theme as T
from ..widgets import font, heading, panel, scroll, secondary_button

REFRESH_CHOICES = ["2", "3", "5", "10"]
THEMES = ("dark", "light", "system")


def _menu(parent, values, command, current):
    menu = ctk.CTkOptionMenu(parent, values=values, command=command, width=170, fg_color=T.SURFACE_2,
                             button_color=T.ACCENT, button_hover_color=T.ACCENT_HOVER, text_color=T.TEXT,
                             dropdown_fg_color=T.SURFACE_2, dropdown_text_color=T.TEXT)
    menu.set(current)
    return menu


def _card(page, title):
    card = panel(page)
    card.pack(fill="x", pady=6)
    ctk.CTkLabel(card, text=title, text_color=T.TEXT, font=font(14, True)).pack(anchor=anchor(), padx=17, pady=(15, 6))
    return card


def show(app) -> None:
    app.clear()
    heading(app.body, t("set.title"), t("set.subtitle"))
    page = scroll(app.body)

    card = _card(page, t("set.appearance"))
    theme_labels = {t(f"set.theme.{name}"): name for name in THEMES}
    _menu(card, list(theme_labels), lambda label: app.set_theme(theme_labels[label]),
          t(f"set.theme.{app.settings.get('theme', 'dark')}")).pack(anchor=anchor(), padx=17, pady=(0, 16))

    card = _card(page, t("set.language"))
    language_codes = {name: code for code, name in LANGUAGES.items()}
    _menu(card, list(language_codes), lambda name: app.set_language(language_codes[name]),
          LANGUAGES[i18n.get_language()]).pack(anchor=anchor(), padx=17, pady=(0, 16))

    card = _card(page, t("set.monitor"))
    ctk.CTkLabel(card, text=t("set.refresh"), text_color=T.MUTED).pack(anchor=anchor(), padx=17)
    _menu(card, REFRESH_CHOICES, app.set_refresh_seconds, str(app.refresh_ms // 1000)).pack(
        anchor=anchor(), padx=17, pady=(6, 16))

    card = _card(page, t("set.backup"))
    ctk.CTkLabel(card, text=t("set.backup_desc"), text_color=T.MUTED, justify=justify()).pack(anchor=anchor(), padx=17)
    row = ctk.CTkFrame(card, fg_color="transparent")
    row.pack(anchor=anchor(), padx=13, pady=(10, 16))

    def do_export():
        path = filedialog.asksaveasfilename(parent=app, title=t("set.export_title"), defaultextension=".json",
                                            initialfile=f"sifo-library-{datetime.now():%Y-%m-%d}.json",
                                            filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            total = export_to_file(app.db, path)
            app.toasts.show(t("set.exported", n=total), "success")
        except OSError as exc:
            app.toasts.show(t("set.export_failed", error=exc), "error")

    def do_import():
        path = filedialog.askopenfilename(parent=app, title=t("set.import_title"), filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            added, skipped = import_from_file(app.db, path)
        except (OSError, ValueError) as exc:
            app.toasts.show(t("set.import_failed", error=exc), "error")
            return
        app.toasts.show(t("set.imported", added=added, skipped=skipped), "success")

    secondary_button(row, t("set.export"), do_export, height=34).pack(side=side("left"), padx=4)
    secondary_button(row, t("set.import"), do_import, height=34).pack(side=side("left"), padx=4)
    secondary_button(row, t("set.open_data"), lambda: app.safe_tool(lambda: GameTools.open_folder(APP_DIR)),
                     height=34).pack(side=side("left"), padx=4)

    card = _card(page, t("set.app"))
    ctk.CTkLabel(card, text=t("set.app_info", v=APP_VERSION, db=DB_PATH, schema=app.db.schema_version()),
                 text_color=T.MUTED, justify=justify()).pack(anchor=anchor(), padx=17, pady=(0, 16))
