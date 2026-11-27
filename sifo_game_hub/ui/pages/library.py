from __future__ import annotations

import customtkinter as ctk

from ...i18n import side, t
from .. import theme as T
from ..cards import game_row, game_tile
from ..widgets import font, heading, primary_button, scroll, secondary_button

SORT_KEYS = ("added", "name", "last_played", "playtime")
MIN_TILE_WIDTH = 205
MAX_COLUMNS = 6


def show(app) -> None:
    app.clear()
    heading(app.body, t("lib.title"), t("lib.subtitle"))
    page = scroll(app.body)
    sort_labels = {t(f"sort.{key}"): key for key in SORT_KEYS}
    state = {"cols": 3, "view": app.settings.get("view_mode", "grid"),
             "sort": app.settings.get("sort", "added"), "resize_id": None}
    if state["view"] not in ("grid", "list"):
        state["view"] = "grid"
    if state["sort"] not in SORT_KEYS:
        state["sort"] = "added"

    toolbar = ctk.CTkFrame(page, fg_color="transparent")
    toolbar.pack(fill="x", pady=(0, 6))
    primary_button(toolbar, t("lib.add"), app.open_add_game, height=38).pack(side=side("right"))
    secondary_button(toolbar, t("lib.import"), app.open_import, height=38).pack(side=side("right"), padx=8)
    search = ctk.CTkEntry(toolbar, placeholder_text=t("lib.search"), height=38, fg_color=T.SURFACE,
                          border_color=T.BORDER, text_color=T.TEXT, corner_radius=9)
    search.pack(side=side("left"), fill="x", expand=True, padx=(0, 10))

    options = ctk.CTkFrame(page, fg_color="transparent")
    options.pack(fill="x", pady=(0, 8))
    sort_menu = ctk.CTkOptionMenu(options, values=list(sort_labels), width=160, height=30, fg_color=T.SURFACE_2,
                                  button_color=T.ACCENT, button_hover_color=T.ACCENT_HOVER, text_color=T.TEXT,
                                  dropdown_fg_color=T.SURFACE_2, dropdown_text_color=T.TEXT,
                                  command=lambda label: on_sort(label))
    sort_menu.set(t(f"sort.{state['sort']}"))
    sort_menu.pack(side=side("left"))
    favs = ctk.CTkSwitch(options, text=t("lib.favorites"), text_color=T.MUTED, progress_color=T.ACCENT,
                         font=font(11), command=lambda: render())
    favs.pack(side=side("left"), padx=16)
    view_toggle = ctk.CTkSegmentedButton(options, values=[t("lib.grid"), t("lib.list")], width=140, height=30,
                                         fg_color=T.SURFACE_2, selected_color=T.ACCENT,
                                         selected_hover_color=T.ACCENT_HOVER, unselected_color=T.SURFACE_2,
                                         unselected_hover_color=T.SURFACE_3, text_color=T.TEXT,
                                         command=lambda value: on_view(value))
    view_toggle.set(t("lib.grid") if state["view"] == "grid" else t("lib.list"))
    view_toggle.pack(side=side("right"))
    count = ctk.CTkLabel(options, text="", text_color=T.MUTED, font=font(11))
    count.pack(side=side("right"), padx=14)

    listing = ctk.CTkFrame(page, fg_color="transparent")
    listing.pack(fill="both", expand=True)
    holder = {"frame": None}

    def render(*_):
        if holder["frame"] is not None:
            holder["frame"].destroy()
        frame = ctk.CTkFrame(listing, fg_color="transparent")
        frame.pack(fill="x")
        holder["frame"] = frame
        query = search.get().strip()
        games = app.db.list_games(query, favorites_only=bool(favs.get()), sort=state["sort"])
        count.configure(text=t("lib.count", n=len(games)))
        if not games:
            filtered = bool(query) or bool(favs.get())
            ctk.CTkLabel(frame, text=t("lib.no_match") if filtered else t("lib.empty"), text_color=T.MUTED).pack(pady=45)
            return
        if state["view"] == "list":
            for game in games:
                game_row(app, frame, game).pack(fill="x", pady=5)
            return
        cols = state["cols"]
        for column in range(cols):
            frame.grid_columnconfigure(column, weight=1, uniform="tile")
        for index, game in enumerate(games):
            game_tile(app, frame, game).grid(row=index // cols, column=index % cols, sticky="nsew",
                                             padx=(0, 9), pady=5)

    def on_sort(label):
        state["sort"] = sort_labels[label]
        app.set_setting("sort", state["sort"])
        render()

    def on_view(value):
        state["view"] = "grid" if value == t("lib.grid") else "list"
        app.set_setting("view_mode", state["view"])
        render()

    def apply_width(width):
        state["resize_id"] = None
        cols = max(1, min(MAX_COLUMNS, width // MIN_TILE_WIDTH))
        if state["view"] == "grid" and cols != state["cols"]:
            state["cols"] = cols
            render()
        else:
            state["cols"] = cols

    def on_configure(event):
        if state["resize_id"] is not None:
            app.cancel_page_after(state["resize_id"])
        state["resize_id"] = app.after_page(150, lambda w=event.width: apply_width(w))

    listing.bind("<Configure>", on_configure, add="+")
    search.bind("<KeyRelease>", render)
    app.on_data_changed = render
    app.search_entry = search
    render()
