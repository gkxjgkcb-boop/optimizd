from __future__ import annotations

import getpass
from datetime import datetime

import customtkinter as ctk

from ... import i18n
from ...formatting import shorten
from ...i18n import anchor, side, t
from .. import theme as T
from ..cards import game_tile
from ..widgets import font, heading, panel, pct, primary_button, scroll, secondary_button, section_title


def _user_name() -> str:
    try:
        return shorten(getpass.getuser(), 18) or "Player"
    except Exception:
        return "Player"


def _tile_row(app, page, games) -> None:
    row = ctk.CTkFrame(page, fg_color="transparent")
    row.pack(fill="x")
    for column in range(4):
        row.grid_columnconfigure(column, weight=1, uniform="tile")
    for column, game in enumerate(games[:4]):
        game_tile(app, row, game).grid(row=0, column=column, sticky="nsew", padx=(0, 9), pady=2)


def show(app) -> None:
    app.clear()
    app.on_data_changed = lambda: show(app)
    heading(app.body, f"{i18n.greeting(datetime.now().hour)}, {_user_name()}.", t("home.subtitle"))
    page = scroll(app.body)
    stats = app.db.stats()
    recent = app.db.recent_played(4)
    newest = app.db.list_games(sort="added")

    hero = ctk.CTkFrame(page, fg_color=T.HERO_BG, corner_radius=18, border_width=1,
                        border_color=T.HERO_BORDER, height=196)
    hero.pack(fill="x")
    hero.pack_propagate(False)
    ctk.CTkLabel(hero, text="SIFO GAME HUB  /  PLAYER ONE", text_color=T.HERO_KICKER,
                 font=font(10, True)).pack(anchor=anchor(), padx=25, pady=(23, 6))
    ctk.CTkLabel(hero, text=t("home.hero"), text_color=T.TEXT, font=font(25, True),
                 justify=i18n.justify()).pack(anchor=anchor(), padx=25)
    ctk.CTkLabel(hero, text=t("home.hero_sub"), text_color=T.HERO_SUB, font=font(11)).pack(
        anchor=anchor(), padx=26, pady=(5, 8))
    buttons = ctk.CTkFrame(hero, fg_color="transparent")
    buttons.pack(anchor=anchor(), padx=25)
    if recent:
        primary_button(buttons, t("home.continue", name=shorten(recent[0]["name"], 22).upper()),
                       lambda: app.launch_game(recent[0]), height=34).pack(side=side("left"), padx=(0, 8))
    primary_button(buttons, t("home.add") if newest else t("home.add_first"), app.open_add_game,
                   height=34).pack(side=side("left"), padx=(0, 8))
    secondary_button(buttons, t("home.import"), app.open_import, height=34).pack(side=side("left"))

    snap = app.latest
    cards = ctk.CTkFrame(page, fg_color="transparent")
    cards.pack(fill="x", pady=(14, 2))
    live: dict[str, ctk.CTkLabel] = {}
    for column, (key, title, value, glyph) in enumerate([
            ("games", t("stat.games"), str(stats["games"]), "▣"),
            ("play", t("stat.playtime"), i18n.playtime(stats["play_seconds"]), "◷"),
            ("cpu_percent", t("stat.cpu"), pct(snap.get("cpu_percent")), "◉"),
            ("ram_percent", t("stat.memory"), pct(snap.get("ram_percent")), "▤")]):
        cards.grid_columnconfigure(column, weight=1, uniform="stat")
        card = panel(cards)
        card.grid(row=0, column=column, sticky="nsew", padx=(0, 9))
        ctk.CTkLabel(card, text=glyph, text_color=T.ACCENT, font=font(18)).pack(anchor=anchor(), padx=15, pady=(12, 1))
        label = ctk.CTkLabel(card, text=value, text_color=T.TEXT, font=font(24, True))
        label.pack(anchor=anchor(), padx=15)
        ctk.CTkLabel(card, text=title, text_color=T.MUTED, font=font(9, True)).pack(anchor=anchor(), padx=15, pady=(0, 13))
        live[key] = label

    def on_sample():
        data = app.latest
        live["cpu_percent"].configure(text=pct(data.get("cpu_percent")))
        live["ram_percent"].configure(text=pct(data.get("ram_percent")))
    app.on_sample = on_sample

    if recent:
        section_title(page, t("home.continue_section"), t("common.view_library"), lambda: app.navigate("My Games"))
        _tile_row(app, page, recent)
    section_title(page, t("home.recent"), None if recent else t("common.view_library"),
                  None if recent else (lambda: app.navigate("My Games")))
    if not newest:
        empty = panel(page)
        empty.pack(fill="x")
        ctk.CTkLabel(empty, text=t("home.empty_title"), text_color=T.TEXT, font=font(16, True)).pack(pady=(20, 4))
        ctk.CTkLabel(empty, text=t("home.empty_body"), text_color=T.MUTED).pack(pady=(0, 20))
    else:
        _tile_row(app, page, newest)
