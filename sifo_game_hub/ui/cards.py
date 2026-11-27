"""Game tiles and rows shared by the Home and Library pages."""
from __future__ import annotations

from pathlib import Path

import customtkinter as ctk

from .. import i18n
from ..formatting import shorten
from ..i18n import side, t
from . import theme as T
from .widgets import font, panel, primary_button, secondary_button

TILE_COVER = (176, 99)
ROW_COVER = (92, 62)


def meta_text(game: dict) -> str:
    if not game.get("launch_count") and not game.get("play_seconds"):
        return t("card.never")
    return f"{i18n.playtime(game.get('play_seconds'))}  •  {i18n.ago(game.get('last_played'))}"


def is_missing(game: dict) -> bool:
    return not Path(game["executable_path"]).is_file()


def status_badge(app, game: dict) -> tuple[str, object] | None:
    if app.is_running(game["id"]):
        return t("card.playing"), T.GREEN
    if is_missing(game):
        return t("card.file_missing"), T.RED
    return None


def cover_label(parent, app, game: dict, size: tuple[int, int], glyph_size: int = 26):
    image = app.covers.get(game.get("cover_path") or "", size)
    if image is not None:
        return ctk.CTkLabel(parent, text="", image=image)
    return ctk.CTkLabel(parent, text="▶", width=size[0], height=size[1], fg_color=T.SURFACE_2,
                        text_color=T.ACCENT, corner_radius=8, font=font(glyph_size))


def star_button(parent, app, game: dict):
    fav = bool(game.get("favorite"))
    return ctk.CTkButton(parent, text="★" if fav else "☆", width=30, height=28, corner_radius=8,
                         fg_color="transparent", hover_color=T.SURFACE_2,
                         text_color=T.ACCENT if fav else T.MUTED, font=font(16),
                         command=lambda: app.toggle_favorite(game))


def play_button(parent, app, game: dict, **kw):
    missing = is_missing(game)
    return primary_button(parent, t("card.missing") if missing else t("card.play"),
                          lambda: app.launch_game(game), state="disabled" if missing else "normal", **kw)


def game_tile(app, parent, game: dict) -> ctk.CTkFrame:
    card = panel(parent)
    cover_label(card, app, game, TILE_COVER).pack(padx=9, pady=(9, 5))
    top = ctk.CTkFrame(card, fg_color="transparent")
    top.pack(fill="x", padx=(11, 6))
    ctk.CTkLabel(top, text=shorten(game["name"], 20), text_color=T.TEXT, font=font(12, True),
                 anchor=i18n.anchor()).pack(side=side("left"), fill="x", expand=True)
    star_button(top, app, game).pack(side=side("right"))
    badge = status_badge(app, game)
    ctk.CTkLabel(card, text=badge[0] if badge else meta_text(game),
                 text_color=badge[1] if badge else T.MUTED, font=font(10, bool(badge)),
                 anchor=i18n.anchor()).pack(fill="x", padx=11, pady=(0, 8))
    bottom = ctk.CTkFrame(card, fg_color="transparent")
    bottom.pack(fill="x", padx=9, pady=(0, 10))
    play_button(bottom, app, game, height=29).pack(side=side("left"), fill="x", expand=True)
    secondary_button(bottom, "⋯", lambda: app.show_game_details(game["id"]), width=34, height=29).pack(
        side=side("left"), padx=(6, 0))
    return card


def game_row(app, parent, game: dict) -> ctk.CTkFrame:
    card = panel(parent)
    cover_label(card, app, game, ROW_COVER, 22).pack(side=side("left"), padx=12, pady=10)
    info = ctk.CTkFrame(card, fg_color="transparent")
    info.pack(side=side("left"), fill="both", expand=True, padx=8, pady=10)
    ctk.CTkLabel(info, text=game["name"], text_color=T.TEXT, font=font(14, True)).pack(anchor=i18n.anchor())
    sub = f"{Path(game['executable_path']).name}  •  {meta_text(game)}"
    ctk.CTkLabel(info, text=sub, text_color=T.MUTED, font=font(10)).pack(anchor=i18n.anchor(), pady=(3, 0))
    badge = status_badge(app, game)
    if badge:
        ctk.CTkLabel(info, text=badge[0], text_color=badge[1], font=font(10, True)).pack(anchor=i18n.anchor())
    play_button(card, app, game, width=92, height=32).pack(side=side("right"), padx=(5, 12))
    secondary_button(card, t("card.details"), lambda: app.show_game_details(game["id"]), width=78, height=32).pack(
        side=side("right"), padx=5)
    star_button(card, app, game).pack(side=side("right"), padx=2)
    return card
