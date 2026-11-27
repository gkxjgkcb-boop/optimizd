from __future__ import annotations

import customtkinter as ctk

from ...formatting import format_bytes
from ...i18n import anchor, side, t
from .. import theme as T
from ..widgets import Sparkline, font, heading, panel, pct, scroll, section_title

METRICS = (("cpu_percent", "perf.cpu"), ("ram_percent", "perf.ram"), ("disk_percent", "perf.disk"))
DETAILS = (("cpu_name", "perf.processor"), ("ram_total", "perf.ram_total"), ("ram_available", "perf.ram_free"),
           ("disk_free", "perf.disk_free"), ("windows_version", "perf.os"))
MEMORY_KEYS = {"ram_total", "ram_available", "disk_free"}


def show(app) -> None:
    app.clear()
    heading(app.body, t("perf.title"), t("perf.subtitle"))
    page = scroll(app.body)
    metric_widgets: dict[str, tuple[ctk.CTkLabel, ctk.CTkProgressBar]] = {}
    detail_widgets: dict[str, ctk.CTkLabel] = {}

    grid = ctk.CTkFrame(page, fg_color="transparent")
    grid.pack(fill="x")
    for column, (key, label_key) in enumerate(METRICS):
        grid.grid_columnconfigure(column, weight=1, uniform="metric")
        card = panel(grid)
        card.grid(row=0, column=column, sticky="nsew", padx=(0, 9))
        ctk.CTkLabel(card, text=t(label_key), text_color=T.MUTED, font=font(9, True)).pack(anchor=anchor(), padx=15, pady=(14, 3))
        value = ctk.CTkLabel(card, text="—", text_color=T.TEXT, font=font(26, True))
        value.pack(anchor=anchor(), padx=15)
        bar = ctk.CTkProgressBar(card, height=7, progress_color=T.ACCENT, fg_color=T.SURFACE_3)
        bar.pack(fill="x", padx=15, pady=(9, 15))
        bar.set(0)
        metric_widgets[key] = (value, bar)

    section_title(page, t("perf.history"))
    charts = ctk.CTkFrame(page, fg_color="transparent")
    charts.pack(fill="x")
    sparks: dict[str, Sparkline] = {}
    for column, (key, title_key) in enumerate((("cpu", "perf.cpu_chart"), ("ram", "perf.ram_chart"))):
        charts.grid_columnconfigure(column, weight=1, uniform="chart")
        card = panel(charts)
        card.grid(row=0, column=column, sticky="nsew", padx=(0, 9))
        ctk.CTkLabel(card, text=t(title_key), text_color=T.MUTED, font=font(9, True)).pack(anchor=anchor(), padx=15, pady=(12, 6))
        spark = Sparkline(card)
        spark.pack(fill="x", padx=12, pady=(0, 12))
        sparks[key] = spark

    section_title(page, t("perf.hardware"))
    for key, label_key in DETAILS:
        row = panel(page)
        row.pack(fill="x", pady=4)
        ctk.CTkLabel(row, text=t(label_key), text_color=T.MUTED).pack(side=side("left"), padx=15, pady=12)
        value = ctk.CTkLabel(row, text="—", text_color=T.TEXT, font=font(11, True))
        value.pack(side=side("right"), padx=15)
        detail_widgets[key] = value
    ctk.CTkLabel(page, text=t("perf.note"), text_color=T.MUTED, font=font(10)).pack(anchor=anchor(), pady=12)

    def refresh():
        data = app.latest
        for key, (label, bar) in metric_widgets.items():
            value = data.get(key)
            label.configure(text=pct(value))
            bar.set(max(0.0, min(1.0, value / 100)) if isinstance(value, (int, float)) else 0)
        for key, label in detail_widgets.items():
            value = data.get(key)
            text = (format_bytes(value, t("perf.unavailable")) if key in MEMORY_KEYS
                    else str(value or t("perf.unavailable")))
            label.configure(text=text)
        sparks["cpu"].set_values(app.cpu_history)
        sparks["ram"].set_values(app.ram_history)

    app.on_sample = refresh
    refresh()
