"""Game Boost: High-performance power plan, game CPU priority and closing apps the user chose.

Safety rules: only apps the user explicitly selected are ever closed, protected system processes
can never be closed, closing is graceful (terminate, never kill), and everything is restored when the
last boosted game ends.
"""
from __future__ import annotations

import logging
import os
import re
import subprocess
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable

log = logging.getLogger(__name__)

HIGH_PERFORMANCE_GUID = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
OWN_PLAN_NAME = "SIFO Game Boost"
GUID_RE = re.compile(r"([0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12})")
PLAN_LINE_RE = re.compile(r"([0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12})\s*(?:\((.*?)\))?\s*(\*)?")

PROTECTED = frozenset(name.lower() for name in (
    "system", "registry", "smss.exe", "csrss.exe", "wininit.exe", "winlogon.exe", "services.exe",
    "lsass.exe", "svchost.exe", "dwm.exe", "explorer.exe", "fontdrvhost.exe", "sihost.exe",
    "taskhostw.exe", "ctfmon.exe", "runtimebroker.exe", "searchhost.exe", "searchindexer.exe",
    "startmenuexperiencehost.exe", "shellexperiencehost.exe", "textinputhost.exe", "audiodg.exe",
    "conhost.exe", "msmpeng.exe", "nissrv.exe", "securityhealthservice.exe", "securityhealthsystray.exe",
    "wudfhost.exe", "spoolsv.exe", "dllhost.exe", "taskmgr.exe", "sifo game hub.exe",
    "python.exe", "pythonw.exe",
))


def _run_powercfg(args: list[str]) -> str:
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    result = subprocess.run(["powercfg", *args], capture_output=True, text=True, errors="replace",
                            timeout=15, creationflags=flags, check=False)
    if result.returncode != 0:
        raise OSError(result.stderr.strip() or f"powercfg {' '.join(args)} failed")
    return result.stdout


def _spawn_detached(exe: str) -> None:
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen([exe], cwd=str(Path(exe).parent), close_fds=True, creationflags=flags)


class PowerPlan:
    def __init__(self, runner: Callable[[list[str]], str] | None = None):
        self._run = runner or _run_powercfg

    def list_plans(self) -> list[tuple[str, str, bool]]:
        plans = []
        for line in self._run(["/list"]).splitlines():
            match = PLAN_LINE_RE.search(line)
            if match:
                plans.append((match.group(1).lower(), (match.group(2) or "").strip(), bool(match.group(3))))
        return plans

    def active(self) -> tuple[str, str] | None:
        try:
            output = self._run(["/getactivescheme"])
        except OSError:
            return None
        match = PLAN_LINE_RE.search(output)
        return (match.group(1).lower(), (match.group(2) or "").strip()) if match else None

    def set_active(self, guid: str) -> bool:
        try:
            self._run(["/setactive", guid])
            return True
        except OSError:
            return False

    def ensure_high_performance(self) -> bool:
        """Switch to a high-performance plan. Returns True when the active plan was changed."""
        try:
            current = self.active()
            if current and current[0] == HIGH_PERFORMANCE_GUID:
                return False
            plans = self.list_plans()
            target = next((g for g, _n, _a in plans if g == HIGH_PERFORMANCE_GUID), None)
            target = target or next((g for g, n, _a in plans if n.lower() == OWN_PLAN_NAME.lower()), None)
            if target is None:                                  # create our own copy once and reuse it
                match = GUID_RE.search(self._run(["/duplicatescheme", HIGH_PERFORMANCE_GUID]))
                if not match:
                    return False
                target = match.group(1).lower()
                self._run(["/changename", target, OWN_PLAN_NAME])
            if current and current[0] == target:
                return False
            return self.set_active(target)
        except OSError:
            return False


@dataclass
class BoostReport:
    plan_changed: bool = False
    priority_set: bool = False
    closed: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    restored: bool = False
    relaunched: list[str] = field(default_factory=list)


def list_user_apps(ps=None, system_root: str | None = None) -> list[dict]:
    """Running apps of the current user that may be offered for closing (never system processes)."""
    if ps is None:
        import psutil as ps
    root = (system_root if system_root is not None else os.environ.get("SystemRoot", "")).lower()
    own = {os.getpid(), os.getppid()}
    try:
        me = ps.Process().username()
    except (ps.Error, OSError):
        me = None
    apps: dict[str, dict] = {}
    for proc in ps.process_iter(["pid", "name", "exe", "username", "memory_info"]):
        try:
            info = proc.info
            name = (info.get("name") or "")
            exe = info.get("exe") or ""
            if not name or name.lower() in PROTECTED or info.get("pid") in own:
                continue
            if me and info.get("username") and info["username"] != me:
                continue
            if root and exe.lower().startswith(root):
                continue
            memory = getattr(info.get("memory_info"), "rss", 0) or 0
            entry = apps.setdefault(name.lower(), {"name": name, "memory": 0, "exe": exe, "count": 0})
            entry["memory"] += memory
            entry["count"] += 1
        except (ps.Error, OSError):
            continue
    return sorted(apps.values(), key=lambda a: a["memory"], reverse=True)


class GameBoost:
    def __init__(self, power: PowerPlan | None = None, psutil_mod=None,
                 spawn: Callable[[str], None] | None = None, windows: bool | None = None):
        self.power = power or PowerPlan()
        self._ps = psutil_mod
        self._spawn = spawn or _spawn_detached
        self._windows = (os.name == "nt") if windows is None else windows
        self._lock = threading.Lock()
        self._games: set[int] = set()
        self._engaged = False
        self._previous_plan: str | None = None
        self._closed_exes: list[str] = []
        self._restore_apps = False

    @property
    def active(self) -> bool:
        return self._engaged

    def _psutil(self):
        if self._ps is None:
            import psutil
            self._ps = psutil
        return self._ps

    # ---- start ----
    def apply(self, game_id: int, pid: int | None, close_apps: Iterable[str] = (),
              restore_apps: bool = True) -> BoostReport:
        report = BoostReport()
        with self._lock:
            first = not self._engaged
            self._games.add(game_id)
            self._engaged = True
        if first:
            self._restore_apps = restore_apps
            before = self.power.active()
            report.plan_changed = self.power.ensure_high_performance()
            self._previous_plan = before[0] if (report.plan_changed and before) else None
            report.closed, report.failed = self._close_apps(close_apps, pid)
        if pid:
            report.priority_set = self._raise_priority(pid)
        return report

    def _close_apps(self, names: Iterable[str], game_pid: int | None) -> tuple[list[str], list[str]]:
        wanted = {n.lower() for n in names if n} - PROTECTED
        if not wanted:
            return [], []
        ps = self._psutil()
        skip = {os.getpid(), game_pid}
        victims, failed = [], set()
        for proc in ps.process_iter(["pid", "name", "exe"]):
            name = ""
            try:
                info = proc.info
                name = (info.get("name") or "").lower()
                if name in wanted and info.get("pid") not in skip:
                    exe = info.get("exe")
                    proc.terminate()                           # graceful: never kill
                    victims.append((proc, name, exe))
            except (ps.Error, OSError):
                failed.add(name or "?")
        closed: set[str] = set()
        if victims:
            gone, alive = ps.wait_procs([v[0] for v in victims], timeout=3)
            gone_ids = {id(p) for p in gone}
            for proc, name, exe in victims:
                if id(proc) in gone_ids:
                    closed.add(name)
                    if exe and Path(exe).is_file() and exe not in self._closed_exes:
                        self._closed_exes.append(exe)
                else:
                    failed.add(name)
        return sorted(closed), sorted(failed - closed)

    def _raise_priority(self, pid: int) -> bool:
        if not self._windows:
            return False
        ps = self._psutil()
        try:
            ps.Process(pid).nice(ps.HIGH_PRIORITY_CLASS)
            return True
        except (ps.Error, AttributeError, OSError):
            return False

    # ---- end ----
    def release(self, game_id: int) -> BoostReport | None:
        with self._lock:
            self._games.discard(game_id)
            if self._games or not self._engaged:
                return None
        return self._restore()

    def restore_all(self) -> BoostReport | None:
        with self._lock:
            self._games.clear()
            if not self._engaged:
                return None
        return self._restore()

    def _restore(self) -> BoostReport:
        report = BoostReport(restored=True)
        if self._previous_plan:
            self.power.set_active(self._previous_plan)
        if self._restore_apps:
            for exe in self._closed_exes:
                try:
                    self._spawn(exe)
                    report.relaunched.append(Path(exe).name)
                except OSError:
                    log.warning("Could not reopen %s", exe)
        with self._lock:
            self._engaged = False
            self._previous_plan = None
            self._closed_exes = []
        return report
