from __future__ import annotations

import queue
import threading
import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk

from ...formatting import format_size, shorten
from ...i18n import anchor, justify, side, t
from ...optimizer import cleaner, startup
from ...optimizer.boost import PowerPlan
from .. import theme as T
from ..widgets import font, heading, panel, primary_button, scroll, secondary_button

TABS = ("clean", "startup", "boost")
DESCRIBED = {"windows_temp", "shader_cache", "browser_cache", "recycle_bin"}


def show(app) -> None:
    app.clear()
    heading(app.body, t("opt.title"), t("opt.subtitle"))
    page = scroll(app.body)
    labels = {t(f"opt.tab.{key}"): key for key in TABS}
    content = ctk.CTkFrame(page, fg_color="transparent")
    builders = {"clean": _clean_tab, "startup": _startup_tab, "boost": _boost_tab}

    def switch(label: str) -> None:
        app.optimizer_tab = labels[label]
        for child in content.winfo_children():
            child.destroy()
        builders[app.optimizer_tab](app, content)

    tabs = ctk.CTkSegmentedButton(page, values=list(labels), height=34, fg_color=T.SURFACE_2,
                                  selected_color=T.ACCENT, selected_hover_color=T.ACCENT_HOVER,
                                  unselected_color=T.SURFACE_2, unselected_hover_color=T.SURFACE_3,
                                  text_color=T.TEXT, command=switch)
    current = t(f"opt.tab.{app.optimizer_tab}")
    tabs.set(current)
    tabs.pack(anchor=anchor(), pady=(0, 12))
    content.pack(fill="x")
    switch(current)


def _intro(parent, text: str) -> None:
    ctk.CTkLabel(parent, text=text, text_color=T.MUTED, wraplength=780, justify=justify()).pack(
        anchor=anchor(), pady=(0, 10))


# ---------------------------------------------------------------- clean
def _clean_tab(app, content) -> None:
    state = {"vars": {}, "scans": [], "busy": False}
    results: queue.Queue = queue.Queue()
    _intro(content, t("opt.clean_intro"))
    bar = ctk.CTkFrame(content, fg_color="transparent")
    bar.pack(fill="x")
    scan_button = primary_button(bar, t("opt.scan"), lambda: start_scan(), height=36)
    scan_button.pack(side=side("left"))
    status = ctk.CTkLabel(bar, text="", text_color=T.MUTED)
    status.pack(side=side("left"), padx=14)
    listing = ctk.CTkFrame(content, fg_color="transparent")
    listing.pack(fill="x", pady=(10, 0))
    footer = ctk.CTkFrame(content, fg_color="transparent")
    footer.pack(fill="x", pady=(8, 0))
    selected_label = ctk.CTkLabel(footer, text="", text_color=T.TEXT, font=font(13, True))
    selected_label.pack(side=side("left"))
    clean_button = primary_button(footer, t("opt.clean_btn"), lambda: confirm_clean(), height=36, state="disabled")
    clean_button.pack(side=side("right"))

    def start_scan() -> None:
        if state["busy"]:
            return
        state["busy"] = True
        scan_button.configure(state="disabled")
        clean_button.configure(state="disabled")
        status.configure(text=t("opt.scanning"), text_color=T.MUTED)

        def work() -> None:
            try:
                results.put(("scan", cleaner.scan_all(cleaner.default_targets())))
            except Exception as exc:                      # report instead of dying silently
                results.put(("error", str(exc)))

        threading.Thread(target=work, daemon=True).start()
        app.after_page(150, poll)

    def poll() -> None:
        if not listing.winfo_exists():                     # the user left this tab
            return
        try:
            kind, payload = results.get_nowait()
        except queue.Empty:
            app.after_page(150, poll)
            return
        state["busy"] = False
        scan_button.configure(state="normal", text=t("opt.rescan"))
        if kind == "error":
            status.configure(text=t("opt.clean_error", error=payload), text_color=T.RED)
        elif kind == "scan":
            state["scans"] = payload
            render(payload)
        else:                                              # "clean"
            size = format_size(payload.freed)
            key = "opt.cleaned_skipped" if payload.skipped else "opt.cleaned"
            app.toasts.show(t(key, size=size, n=payload.deleted, skipped=payload.skipped), "success", 5000)
            start_scan()

    def render(scans) -> None:
        for child in listing.winfo_children():
            child.destroy()
        state["vars"] = {}
        total = sum(scan.total_bytes for scan in scans)
        if total == 0:
            status.configure(text=t("opt.nothing"), text_color=T.GREEN)
            refresh_selection()
            return
        status.configure(text=t("opt.total", size=format_size(total)), text_color=T.GREEN)
        for scan in scans:
            row = panel(listing)
            row.pack(fill="x", pady=4)
            var = tk.BooleanVar(master=row, value=scan.default_selected and scan.total_bytes > 0)
            state["vars"][scan.target_id] = var
            ctk.CTkCheckBox(row, text=f"{t(f'opt.t.{scan.target_id}')}   —   {format_size(scan.total_bytes)}",
                            variable=var, command=refresh_selection, fg_color=T.ACCENT, hover_color=T.ACCENT_HOVER,
                            text_color=T.TEXT, font=font(12, True),
                            state="normal" if scan.total_bytes else "disabled").pack(anchor=anchor(), padx=14, pady=(11, 2))
            if scan.target_id in DESCRIBED:
                ctk.CTkLabel(row, text=t(f"opt.d.{scan.target_id}"), text_color=T.MUTED, font=font(10),
                             wraplength=700, justify=justify()).pack(anchor=anchor(), padx=44, pady=(0, 10))
            else:
                ctk.CTkFrame(row, height=6, fg_color="transparent").pack()
        refresh_selection()

    def selected_ids() -> set[str]:
        return {target_id for target_id, var in state["vars"].items() if var.get()}

    def selected_bytes() -> int:
        ids = selected_ids()
        return sum(scan.total_bytes for scan in state["scans"] if scan.target_id in ids)

    def refresh_selection() -> None:
        size = selected_bytes()
        selected_label.configure(text=t("opt.selected", size=format_size(size)) if state["scans"] else "")
        clean_button.configure(state="normal" if size > 0 and not state["busy"] else "disabled")

    def confirm_clean() -> None:
        ids = selected_ids()
        if not ids or state["busy"]:
            return
        if not messagebox.askyesno(t("opt.confirm_title"), t("opt.confirm_body", size=format_size(selected_bytes())),
                                   parent=app):
            return
        state["busy"] = True
        scan_button.configure(state="disabled")
        clean_button.configure(state="disabled")
        status.configure(text=t("opt.clean_btn") + "…", text_color=T.MUTED)
        scans = state["scans"]

        def work() -> None:
            try:
                results.put(("clean", cleaner.clean(scans, ids)))
            except Exception as exc:
                results.put(("error", str(exc)))

        threading.Thread(target=work, daemon=True).start()
        app.after_page(150, poll)


# ---------------------------------------------------------------- startup
def _startup_tab(app, content) -> None:
    if not startup.is_supported():
        _intro(content, t("opt.startup_unavailable"))
        return
    entries = startup.list_entries()
    _intro(content, t("opt.startup_intro"))
    count = ctk.CTkLabel(content, text="", text_color=T.TEXT, font=font(13, True))
    count.pack(anchor=anchor(), pady=(0, 6))

    def refresh_count() -> None:
        count.configure(text=t("opt.startup_count", enabled=sum(1 for e in entries if e.enabled), total=len(entries)))

    if not entries:
        ctk.CTkLabel(content, text=t("opt.startup_none"), text_color=T.MUTED).pack(pady=30)
        return
    for entry in entries:
        row = panel(content)
        row.pack(fill="x", pady=4)
        switch = ctk.CTkSwitch(row, text="", width=46, progress_color=T.ACCENT)
        switch.pack(side=side("right"), padx=14)
        info = ctk.CTkFrame(row, fg_color="transparent")
        info.pack(side=side("left"), fill="x", expand=True, padx=14, pady=10)
        ctk.CTkLabel(info, text=shorten(entry.name, 48), text_color=T.TEXT, font=font(13, True)).pack(anchor=anchor())
        ctk.CTkLabel(info, text=shorten(entry.command, 90), text_color=T.MUTED, font=font(10)).pack(anchor=anchor())
        badges = [t("opt.badge_all")] if entry.all_users else []
        badges += [t("opt.badge_missing")] if entry.broken else []
        if badges:
            ctk.CTkLabel(info, text="   ".join(badges), text_color=T.RED if entry.broken else T.FAINT,
                         font=font(9, True)).pack(anchor=anchor())
        (switch.select if entry.enabled else switch.deselect)()
        switch.configure(command=lambda e=entry, s=switch: toggle(e, s))

    def toggle(entry, switch) -> None:
        wanted = bool(switch.get())
        try:
            startup.set_enabled(entry, wanted)
        except PermissionError:
            (switch.deselect if wanted else switch.select)()
            app.toasts.show(t("opt.startup_admin"), "error", 5000)
        except OSError as exc:
            (switch.deselect if wanted else switch.select)()
            app.toasts.show(t("opt.startup_failed", error=exc), "error", 5000)
        refresh_count()

    refresh_count()


# ---------------------------------------------------------------- game boost
def _boost_tab(app, content) -> None:
    _intro(content, t("opt.boost_desc"))
    enable = ctk.CTkSwitch(content, text=t("opt.boost_enable"), text_color=T.TEXT, progress_color=T.ACCENT,
                           font=font(13, True),
                           command=lambda: app.set_setting("game_boost", "1" if enable.get() else "0"))
    (enable.select if app.settings.get("game_boost") == "1" else enable.deselect)()
    enable.pack(anchor=anchor(), pady=(0, 8))
    restore = ctk.CTkSwitch(content, text=t("opt.boost_restore"), text_color=T.MUTED, progress_color=T.ACCENT,
                            command=lambda: app.set_setting("boost_restore_apps", "1" if restore.get() else "0"))
    (restore.select if app.settings.get("boost_restore_apps", "1") == "1" else restore.deselect)()
    restore.pack(anchor=anchor(), pady=(0, 8))
    try:
        plan = PowerPlan().active()
    except Exception:
        plan = None
    ctk.CTkLabel(content, text=t("opt.boost_plan", plan=(plan[1] or plan[0]) if plan else t("opt.boost_plan_unknown")),
                 text_color=T.MUTED, font=font(11)).pack(anchor=anchor(), pady=(0, 10))

    ctk.CTkLabel(content, text=t("opt.boost_apps"), text_color=T.TEXT, font=font(14, True)).pack(
        anchor=anchor(), pady=(10, 6))
    box = ctk.CTkFrame(content, fg_color="transparent")
    box.pack(fill="x")

    def render_apps() -> None:
        for child in box.winfo_children():
            child.destroy()
        names = app.boost_apps()
        if not names:
            ctk.CTkLabel(box, text=t("opt.boost_apps_empty"), text_color=T.MUTED, wraplength=760,
                         justify=justify()).pack(anchor=anchor(), pady=6)
        for name in names:
            row = panel(box)
            row.pack(fill="x", pady=3)
            ctk.CTkLabel(row, text=name, text_color=T.TEXT, font=font(12, True)).pack(side=side("left"), padx=14, pady=10)
            secondary_button(row, t("opt.boost_remove"), lambda n=name: remove(n), width=34, height=28).pack(
                side=side("right"), padx=10)

    def remove(name: str) -> None:
        app.set_boost_apps([n for n in app.boost_apps() if n != name])
        render_apps()

    secondary_button(content, t("opt.boost_choose"), lambda: app.open_app_picker(render_apps), height=36).pack(
        anchor=anchor(), pady=(8, 0))
    render_apps()
