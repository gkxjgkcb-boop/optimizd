from __future__ import annotations

import customtkinter as ctk

from ...i18n import anchor, justify, side, t
from ...services import GameTools
from .. import theme as T
from ..widgets import font, heading, panel, primary_button, scroll


def _tool_card(app, parent, title, description, command) -> None:
    card = panel(parent)
    card.pack(fill="x", pady=6)
    ctk.CTkLabel(card, text=title, text_color=T.TEXT, font=font(14, True)).pack(anchor=anchor(), padx=16, pady=(13, 3))
    ctk.CTkLabel(card, text=description, text_color=T.MUTED, wraplength=720, justify=justify()).pack(
        anchor=anchor(), padx=16, pady=(0, 9))
    primary_button(card, t("tools.open"), lambda: app.safe_tool(command), width=90, height=30).pack(
        anchor="w" if side("right") == "left" else "e", padx=14, pady=(0, 12))


def show(app) -> None:
    app.clear()
    heading(app.body, t("tools.title"), t("tools.subtitle"))
    page = scroll(app.body)
    _tool_card(app, page, t("tools.temp"), t("tools.temp_desc"), GameTools.open_temp_folder)
    _tool_card(app, page, t("tools.apps"), t("tools.apps_desc"), GameTools.open_installed_apps)
    _tool_card(app, page, t("tools.startup"), t("tools.startup_desc"), GameTools.open_startup_folder)
    safety = panel(page)
    safety.pack(fill="x", pady=12)
    ctk.CTkLabel(safety, text=t("tools.safety"), text_color=T.ACCENT, font=font(10, True)).pack(
        anchor=anchor(), padx=16, pady=(13, 4))
    ctk.CTkLabel(safety, text=t("tools.safety_body"), text_color=T.MUTED, wraplength=760, justify=justify()).pack(
        anchor=anchor(), padx=16, pady=(0, 13))
