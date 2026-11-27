from __future__ import annotations

from pathlib import Path

import customtkinter as ctk

from ... import i18n
from ...formatting import format_date
from ...i18n import anchor, side, t
from ...services import GameTools
from .. import theme as T
from ..cards import is_missing, star_button
from ..widgets import danger_button, font, ghost_button, heading, panel, primary_button, scroll, secondary_button


def _stat(parent, column: int, title: str, value: str) -> None:
    parent.grid_columnconfigure(column, weight=1, uniform="stat")
    card = panel(parent, color=T.SURFACE_2)
    card.grid(row=0, column=column, sticky="nsew", padx=(0, 9))
    ctk.CTkLabel(card, text=value, text_color=T.TEXT, font=font(18, True)).pack(anchor=anchor(), padx=14, pady=(11, 0))
    ctk.CTkLabel(card, text=title, text_color=T.MUTED, font=font(9, True)).pack(anchor=anchor(), padx=14, pady=(0, 11))


def show(app, game_id: int) -> None:
    game = app.db.get_game(game_id)
    if game is None:
        app.navigate("My Games")
        return
    app.clear()
    app.on_data_changed = lambda: show(app, game_id)
    heading(app.body, game["name"], t("details.sub"))
    page = scroll(app.body)
    card = panel(page)
    card.pack(fill="x", pady=5)

    header = ctk.CTkFrame(card, fg_color="transparent")
    header.pack(fill="x", padx=20, pady=(20, 6))
    image = app.covers.get(game.get("cover_path") or "", (220, 124))
    if image is not None:
        ctk.CTkLabel(header, text="", image=image).pack(side=side("left"), padx=(0, 18))
    titles = ctk.CTkFrame(header, fg_color="transparent")
    titles.pack(side=side("left"), fill="x", expand=True)
    ctk.CTkLabel(titles, text=game["name"], text_color=T.TEXT, font=font(22, True), anchor=anchor(),
                 wraplength=420, justify=i18n.justify()).pack(anchor=anchor())
    if app.is_running(game_id):
        ctk.CTkLabel(titles, text=t("details.playing_now"), text_color=T.GREEN, font=font(11, True)).pack(
            anchor=anchor(), pady=(4, 0))
    elif is_missing(game):
        ctk.CTkLabel(titles, text=t("details.missing_banner"), text_color=T.RED, font=font(11, True),
                     wraplength=420, justify=i18n.justify()).pack(anchor=anchor(), pady=(4, 0))
    star_button(header, app, game).pack(side=side("right"), anchor="n")

    stats = ctk.CTkFrame(card, fg_color="transparent")
    stats.pack(fill="x", padx=20, pady=10)
    _stat(stats, 0, t("details.playtime"), i18n.playtime(game["play_seconds"]))
    _stat(stats, 1, t("details.last_played"), i18n.ago(game["last_played"]))
    _stat(stats, 2, t("details.launches"), str(game["launch_count"]))
    _stat(stats, 3, t("details.added"), format_date(game.get("added_at")))

    ctk.CTkLabel(card, text=t("details.exe", path=game["executable_path"]), text_color=T.MUTED,
                 wraplength=780, justify=i18n.justify()).pack(anchor=anchor(), padx=20, pady=(4, 2))
    if game.get("launch_args"):
        ctk.CTkLabel(card, text=t("details.args", args=game["launch_args"]), text_color=T.MUTED,
                     wraplength=780, justify=i18n.justify()).pack(anchor=anchor(), padx=20)

    actions = ctk.CTkFrame(card, fg_color="transparent")
    actions.pack(anchor=anchor(), padx=16, pady=(14, 18))
    primary_button(actions, t("details.play_now"), lambda: app.launch_game(game),
                   state="disabled" if is_missing(game) else "normal").pack(side=side("left"), padx=4)
    secondary_button(actions, t("details.edit"), lambda: app.open_edit_game(game)).pack(side=side("left"), padx=4)
    secondary_button(actions, t("details.show_file"),
                     lambda: app.safe_tool(lambda: GameTools.reveal_file(Path(game["executable_path"])))
                     ).pack(side=side("left"), padx=4)
    danger_button(actions, t("details.remove"), lambda: app.remove_game(game)).pack(side=side("left"), padx=4)
    ghost_button(page, t("details.back"), lambda: app.navigate("My Games"), anchor=anchor()).pack(anchor=anchor(), pady=12)
