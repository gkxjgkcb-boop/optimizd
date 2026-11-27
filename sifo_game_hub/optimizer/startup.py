"""Startup program manager (Windows).

Uses the same reversible mechanism as Task Manager -> Startup apps (the ``StartupApproved``
registry values). Nothing is ever deleted.
"""
from __future__ import annotations

import os
import re
import struct
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Protocol

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN32 = r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Run"
APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved"
REGISTRY_SOURCES = (("hkcu_run", "HKCU", RUN, "Run"),
                    ("hklm_run", "HKLM", RUN, "Run"),
                    ("hklm_run32", "HKLM", RUN32, "Run32"))
FILETIME_EPOCH_OFFSET = 116444736000000000      # 100 ns ticks between 1601-01-01 and 1970-01-01


class RegistryBackend(Protocol):
    def list_values(self, hive: str, key: str) -> dict[str, str]: ...
    def get_value(self, hive: str, key: str, name: str) -> bytes | str | None: ...
    def set_binary(self, hive: str, key: str, name: str, data: bytes) -> None: ...


class WinRegistry:
    """RegistryBackend implemented with winreg (Windows only)."""

    @staticmethod
    def _hive(name: str):
        import winreg  # type: ignore[import-not-found]
        return winreg.HKEY_CURRENT_USER if name == "HKCU" else winreg.HKEY_LOCAL_MACHINE

    def list_values(self, hive: str, key: str) -> dict[str, str]:
        import winreg  # type: ignore[import-not-found]
        values: dict[str, str] = {}
        try:
            with winreg.OpenKey(self._hive(hive), key) as handle:
                index = 0
                while True:
                    try:
                        name, value, _kind = winreg.EnumValue(handle, index)
                    except OSError:
                        break
                    values[name] = str(value)
                    index += 1
        except OSError:
            pass
        return values

    def get_value(self, hive: str, key: str, name: str):
        import winreg  # type: ignore[import-not-found]
        try:
            with winreg.OpenKey(self._hive(hive), key) as handle:
                return winreg.QueryValueEx(handle, name)[0]
        except OSError:
            return None

    def set_binary(self, hive: str, key: str, name: str, data: bytes) -> None:
        import winreg  # type: ignore[import-not-found]
        with winreg.CreateKeyEx(self._hive(hive), key, 0, winreg.KEY_SET_VALUE) as handle:
            winreg.SetValueEx(handle, name, 0, winreg.REG_BINARY, data)   # PermissionError if not admin


@dataclass
class StartupEntry:
    name: str
    command: str
    source: str                    # hkcu_run | hklm_run | hklm_run32 | user_folder | common_folder
    hive: str                      # where the StartupApproved flag lives
    approved_key: str              # "Run", "Run32" or "StartupFolder"
    enabled: bool
    broken: bool = False

    @property
    def all_users(self) -> bool:
        return self.hive == "HKLM"

    @property
    def id(self) -> str:
        return f"{self.source}:{self.name}"


def is_supported() -> bool:
    return os.name == "nt"


def executable_from_command(command: str) -> str | None:
    """Extract the program path from a Run-key command line."""
    text = os.path.expandvars((command or "").strip())
    if not text:
        return None
    if text.startswith('"'):
        end = text.find('"', 1)
        return text[1:end] if end > 1 else None
    match = re.match(r"^(.*?\.(?:exe|bat|cmd|com|lnk))(?:\s|$)", text, re.IGNORECASE)
    return match.group(1) if match else text.split()[0]


def _is_enabled(data) -> bool:
    if isinstance(data, (bytes, bytearray)) and data:
        return data[0] % 2 == 0                # 02 / 06 = enabled, 03 / 07 = disabled
    return True                                # no flag: Windows treats it as enabled


def startup_folders(env: Mapping[str, str] | None = None) -> list[tuple[str, str, Path]]:
    env = os.environ if env is None else env
    tail = Path("Microsoft") / "Windows" / "Start Menu" / "Programs"
    folders = []
    if env.get("APPDATA"):
        folders.append(("user_folder", "HKCU", Path(env["APPDATA"]) / tail / "Startup"))
    if env.get("ProgramData"):
        folders.append(("common_folder", "HKLM", Path(env["ProgramData"]) / tail / "StartUp"))
    return folders


def list_entries(backend: RegistryBackend | None = None,
                 env: Mapping[str, str] | None = None) -> list[StartupEntry]:
    backend = backend or WinRegistry()
    entries: list[StartupEntry] = []
    for source, hive, key, approved in REGISTRY_SOURCES:
        for name, command in backend.list_values(hive, key).items():
            exe = executable_from_command(command)
            data = backend.get_value(hive, f"{APPROVED}\\{approved}", name)
            entries.append(StartupEntry(name, command, source, hive, approved, _is_enabled(data),
                                        broken=bool(exe) and not Path(exe).exists()))
    for source, hive, folder in startup_folders(env):
        try:
            files = sorted(p for p in folder.iterdir() if p.is_file() and p.name.lower() != "desktop.ini")
        except OSError:
            continue
        for item in files:
            data = backend.get_value(hive, f"{APPROVED}\\StartupFolder", item.name)
            entries.append(StartupEntry(item.name, str(item), source, hive, "StartupFolder", _is_enabled(data)))
    return sorted(entries, key=lambda e: (not e.enabled, e.name.lower()))


def set_enabled(entry: StartupEntry, enabled: bool, backend: RegistryBackend | None = None) -> None:
    """Enable or disable an entry. Raises PermissionError when administrator rights are required."""
    backend = backend or WinRegistry()
    if enabled:
        data = struct.pack("<I", 2) + b"\x00" * 8
    else:
        filetime = int(time.time() * 10_000_000) + FILETIME_EPOCH_OFFSET
        data = struct.pack("<IQ", 3, filetime)
    backend.set_binary(entry.hive, f"{APPROVED}\\{entry.approved_key}", entry.name, data)
    entry.enabled = enabled
