"""Reusable themed widgets and small UI helpers."""
from __future__ import annotations

import tkinter as tk
from typing import Callable

import customtkinter as ctk

from .. import i18n
from . import theme as T


def font(size: int = 12, bold: bool = False) -> ctk.CTkFont:
    return ctk.CTkFont(size=size, weight="bold" if bold else "normal")


def resolve(color) -> str:
    """Pick the active colour of a (light, dark) pair for raw Tk widgets such as Canvas."""
    if isinstance(color, (tuple, list)):
        return color[1] if ctk.get_appearance_mode() == "Dark" else color[0]
    return color


def pct(value) -> str:
    return f"{value:.0f}%" if isinstance(value, (int, float)) else "—"


# ---------- containers ----------
def panel(parent, *, color=T.SURFACE, radius: int = 14, **kw) -> ctk.CTkFrame:
    return ctk.CTkFrame(parent, fg_color=color, corner_radius=radius, border_width=1,
                        border_color=kw.pop("border_color", T.BORDER), **kw)


def scroll(parent) -> ctk.CTkScrollableFrame:
    frame = ctk.CTkScrollableFrame(parent, fg_color="transparent", corner_radius=0)
    frame.pack(fill="both", expand=True, padx=28, pady=(8, 22))
    return frame


def heading(parent, title: str, subtitle: str) -> None:
    ctk.CTkLabel(parent, text=title, text_color=T.TEXT, font=font(27, True)).pack(anchor=i18n.anchor(), padx=30, pady=(18, 2))
    ctk.CTkLabel(parent, text=subtitle, text_color=T.MUTED, font=font(12)).pack(anchor=i18n.anchor(), padx=31, pady=(0, 12))


def section_title(parent, title: str, action: str | None = None, command: Callable | None = None) -> None:
    row = ctk.CTkFrame(parent, fg_color="transparent")
    row.pack(fill="x", pady=(17, 9))
    ctk.CTkLabel(row, text=title, text_color=T.TEXT, font=font(15, True)).pack(side=i18n.side("left"))
    if action:
        ghost_button(row, action, command, width=90, height=28).pack(side=i18n.side("right"))


# ---------- buttons ----------
def _button(parent, text, command, base: dict, kw: dict) -> ctk.CTkButton:
    opts = {"corner_radius": 9, "font": font(11, True), **base, **kw}
    return ctk.CTkButton(parent, text=text, command=command, **opts)


def primary_button(parent, text, command=None, **kw):
    return _button(parent, text, command, dict(fg_color=T.ACCENT, hover_color=T.ACCENT_HOVER,
                                               text_color=T.ON_ACCENT), kw)


def secondary_button(parent, text, command=None, **kw):
    return _button(parent, text, command, dict(fg_color=T.SURFACE_2, hover_color=T.SURFACE_3,
                                               text_color=T.TEXT), kw)


def ghost_button(parent, text, command=None, **kw):
    return _button(parent, text, command, dict(fg_color="transparent", hover_color=T.SURFACE_2,
                                               text_color=T.ACCENT), kw)


def danger_button(parent, text, command=None, **kw):
    return _button(parent, text, command, dict(fg_color=T.DANGER, hover_color=T.DANGER_HOVER,
                                               text_color=T.RED), kw)


# ---------- toast notifications ----------
class ToastHost:
    """Non-blocking notifications shown in the bottom-right corner of the window."""

    COLORS = {"info": T.ACCENT, "success": T.GREEN, "error": T.RED}

    def __init__(self, root):
        self.root = root
        self._frame = None
        self._after = None

    def show(self, message: str, kind: str = "info", ms: int = 3500) -> None:
        self.dismiss()
        frame = ctk.CTkFrame(self.root, fg_color=T.SURFACE_2, corner_radius=12, border_width=1,
                             border_color=self.COLORS.get(kind, T.ACCENT))
        label = ctk.CTkLabel(frame, text=message, text_color=T.TEXT, wraplength=340, justify="left",
                             font=font(12))
        label.pack(padx=16, pady=12)
        for widget in (frame, label):
            widget.bind("<Button-1>", lambda _e: self.dismiss())
        frame.place(relx=1.0, rely=1.0, anchor="se", x=-24, y=-24)
        frame.lift()
        self._frame = frame
        self._after = self.root.after(ms, self.dismiss)

    def dismiss(self) -> None:
        if self._after is not None:
            try:
                self.root.after_cancel(self._after)
            except tk.TclError:
                pass
            self._after = None
        if self._frame is not None:
            try:
                self._frame.destroy()
            except tk.TclError:
                pass
            self._frame = None


# ---------- sparkline ----------
class Sparkline(tk.Canvas):
    """Tiny live line chart for percentages (0-100)."""

    def __init__(self, parent, height: int = 78):
        super().__init__(parent, height=height, highlightthickness=0, bd=0)
        self._values: list[float] = []
        self.bind("<Configure>", lambda _e: self._draw())

    def set_values(self, values) -> None:
        self._values = list(values)
        self._draw()

    def _draw(self) -> None:
        self.delete("all")
        width, height = max(self.winfo_width(), 2), max(self.winfo_height(), 2)
        self.configure(bg=resolve(T.SURFACE))
        for fraction in (0.25, 0.5, 0.75):
            y = height * fraction
            self.create_line(0, y, width, y, fill=resolve(T.BORDER))
        if len(self._values) < 2:
            return
        step = width / (len(self._values) - 1)
        points = [(i * step, height - 3 - (max(0.0, min(100.0, v)) / 100.0) * (height - 6))
                  for i, v in enumerate(self._values)]
        flat = [c for point in points for c in point]
        self.create_polygon([0, height, *flat, width, height], fill=resolve(T.ACCENT_SOFT), outline="")
        self.create_line(flat, fill=resolve(T.ACCENT), width=2)
