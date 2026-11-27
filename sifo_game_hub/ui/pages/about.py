from __future__ import annotations

import customtkinter as ctk

from ...config import APP_VERSION
from ...i18n import anchor, justify, t
from .. import theme as T
from ..widgets import font, heading, panel, scroll


def show(app) -> None:
    app.clear()
    heading(app.body, t("about.title"), t("about.subtitle"))
    page = scroll(app.body)
    card = panel(page)
    card.pack(fill="x", pady=8)
    ctk.CTkLabel(card, text="SIFO", text_color=T.ACCENT, font=font(34, True)).pack(anchor=anchor(), padx=20, pady=(20, 2))
    ctk.CTkLabel(card, text=t("about.version", v=APP_VERSION), text_color=T.TEXT, font=font(13, True)).pack(
        anchor=anchor(), padx=20)
    ctk.CTkLabel(card, text=t("about.body"), text_color=T.MUTED, justify=justify(), wraplength=760).pack(
        anchor=anchor(), padx=20, pady=(12, 20))
