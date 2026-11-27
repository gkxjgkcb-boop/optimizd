"""Operating-system services used by the UI."""
from __future__ import annotations

import functools
import os
import platform
import shlex
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable

ALLOWED_SUFFIXES = {".exe", ".com", ".sh"}


def validate_executable(executable_path: str, *, windows: bool | None = None) -> str | None:
    """Return a problem code ('empty', 'not_found', 'unsupported') or None when launchable."""
    windows = (os.name == "nt") if windows is None else windows
    text = (executable_path or "").strip()
    if not text:
        return "empty"
    path = Path(text).expanduser()
    if not path.is_file():
        return "not_found"
    suffix = path.suffix.lower()
    if suffix not in ALLOWED_SUFFIXES or (windows and suffix == ".sh"):
        return "unsupported"
    return None


class GameLauncher:
    @staticmethod
    def build_command(path: Path, args: str = "", *, windows: bool) -> str | list[str]:
        """Build the command without ever involving a shell."""
        args = (args or "").strip()
        if windows:
            command = subprocess.list2cmdline([str(path)])
            return f"{command} {args}" if args else command
        return [str(path), *shlex.split(args)]

    @staticmethod
    def launch(executable_path: str, args: str = "") -> subprocess.Popen[Any] | None:
        """Start a game. Returns the process, or None when Windows had to elevate (UAC)."""
        path = Path(executable_path).expanduser()
        if not path.exists() or not path.is_file():
            raise FileNotFoundError(f"Game executable not found: {path}")
        suffix = path.suffix.lower()
        if suffix not in ALLOWED_SUFFIXES:
            raise ValueError("Unsupported executable file type.")
        if os.name == "nt":
            if suffix == ".sh":
                raise ValueError("Shell scripts cannot be launched on Windows.")
            try:
                return subprocess.Popen(GameLauncher.build_command(path, args, windows=True),
                                        cwd=str(path.parent))
            except OSError as exc:
                if getattr(exc, "winerror", None) == 740:  # game requires administrator rights
                    kwargs: dict[str, Any] = {"cwd": str(path.parent)}
                    if args.strip():
                        kwargs["arguments"] = args.strip()
                    os.startfile(str(path), **kwargs)  # type: ignore[attr-defined]  # shows the UAC prompt
                    return None
                raise
        if suffix == ".sh":
            return subprocess.Popen(GameLauncher.build_command(path, args, windows=False),
                                    cwd=str(path.parent))
        raise OSError("Launching Windows games is supported on Windows only.")


class SessionTracker:
    """Watches launched game processes and reports how long each one ran."""

    def __init__(self, on_finish: Callable[[int, int], None]):
        self._on_finish = on_finish          # called from a worker thread: (game_id, seconds)
        self._lock = threading.Lock()
        self._running: dict[int, float] = {}

    def track(self, game_id: int, process: subprocess.Popen[Any]) -> None:
        with self._lock:
            self._running[game_id] = time.monotonic()
        threading.Thread(target=self._watch, args=(game_id, process), daemon=True).start()

    def _watch(self, game_id: int, process: subprocess.Popen[Any]) -> None:
        try:
            process.wait()
        finally:
            with self._lock:
                started = self._running.pop(game_id, None)
            if started is not None:
                self._on_finish(game_id, int(time.monotonic() - started))

    def is_running(self, game_id: int) -> bool:
        with self._lock:
            return game_id in self._running

    def running_elapsed(self) -> dict[int, int]:
        now = time.monotonic()
        with self._lock:
            return {gid: int(now - started) for gid, started in self._running.items()}


@functools.lru_cache(maxsize=1)
def _cpu_name() -> str:
    name = ""
    if os.name == "nt":
        try:
            import winreg  # type: ignore[import-not-found]
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                name = str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
        except (ImportError, OSError):
            name = ""
    name = " ".join(name.split()) or platform.processor() or "Unavailable"
    try:
        import psutil
        physical, logical = psutil.cpu_count(logical=False), psutil.cpu_count(logical=True)
        if physical and logical:
            name = f"{name}  •  {physical}C / {logical}T"
    except ImportError:
        pass
    return name


def _os_name() -> str:
    if os.name == "nt":
        build = getattr(sys, "getwindowsversion", lambda: None)()
        label = "Windows 11" if build is not None and build.build >= 22000 else "Windows 10"
        return f"{label} ({platform.version()}, {platform.machine()})"
    return platform.platform()


def system_disk_path() -> str:
    return (os.environ.get("SystemDrive", "C:") + "\\") if os.name == "nt" else "/"


class SystemMonitor:
    @staticmethod
    def snapshot() -> dict[str, Any]:
        data: dict[str, Any] = {"cpu_percent": None, "ram_percent": None, "ram_total": None,
                                "ram_available": None, "cpu_name": _cpu_name(),
                                "windows_version": _os_name(), "disk_percent": None,
                                "disk_total": None, "disk_free": None}
        try:
            import psutil
            vm = psutil.virtual_memory()
            data.update(cpu_percent=psutil.cpu_percent(interval=None), ram_percent=vm.percent,
                        ram_total=vm.total, ram_available=vm.available)
            disk = psutil.disk_usage(system_disk_path())
            data.update(disk_percent=disk.percent, disk_total=disk.total, disk_free=disk.free)
        except (ImportError, OSError, PermissionError):
            pass
        return data


class GameTools:
    @staticmethod
    def open_folder(path: Path | str) -> None:
        target = Path(path)
        if os.name == "nt":
            os.startfile(str(target))  # type: ignore[attr-defined]
        elif platform.system() == "Darwin":
            subprocess.Popen(["open", str(target)])
        else:
            subprocess.Popen(["xdg-open", str(target)])

    @staticmethod
    def reveal_file(path: Path | str) -> None:
        target = Path(path)
        if os.name == "nt":
            subprocess.Popen(["explorer.exe", f"/select,{target}"])
        else:
            GameTools.open_folder(target.parent)

    @staticmethod
    def open_temp_folder() -> None:
        GameTools.open_folder(tempfile.gettempdir())

    @staticmethod
    def open_startup_folder() -> None:
        if os.name != "nt":
            raise OSError("Startup folder shortcut is available on Windows only.")
        subprocess.Popen(["explorer.exe", "shell:startup"])

    @staticmethod
    def open_installed_apps() -> None:
        if os.name != "nt":
            raise OSError("Installed apps settings are available on Windows only.")
        os.startfile("ms-settings:appsfeatures")  # type: ignore[attr-defined]

    @staticmethod
    def installed_apps_guidance() -> str:
        return ("Windows: open Settings → Apps → Installed apps to review or uninstall software. "
                "SIFO GAME HUB does not uninstall apps.")
