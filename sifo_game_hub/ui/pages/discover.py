from __future__ import annotations

import webbrowser

import customtkinter as ctk

from ...i18n import anchor, justify, side, t
from .. import theme as T
from ..widgets import font, heading, panel, primary_button, scroll

SOURCES = [
    ("STEAM", "disc.steam", "https://store.steampowered.com/"),
    ("EPIC GAMES STORE", "disc.epic", "https://store.epicgames.com/"),
    ("GOG", "disc.gog", "https://www.gog.com/"),
    ("ITCH.IO", "disc.itch", "https://itch.io/games"),
]


def show(app) -> None:
    app.clear()
    heading(app.body, t("disc.title"), t("disc.subtitle"))
    page = scroll(app.body)
    for name, description_key, url in SOURCES:
        card = panel(page)
        card.pack(fill="x", pady=6)
        ctk.CTkLabel(card, text=name, text_color=T.TEXT, font=font(15, True)).pack(anchor=anchor(), padx=17, pady=(14, 3))
        ctk.CTkLabel(card, text=t(description_key), text_color=T.MUTED).pack(anchor=anchor(), padx=17, pady=(0, 10))
        primary_button(card, t("disc.open"), lambda link=url: webbrowser.open(link),
                       width=150, height=31).pack(anchor="w" if side("right") == "left" else "e", padx=14, pady=(0, 13))
    note = panel(page)
    note.pack(fill="x", pady=(13, 4))
    ctk.CTkLabel(note, text=t("disc.note"), text_color=T.MUTED, wraplength=760, justify=justify()).pack(
        anchor=anchor(), padx=16, pady=14)
