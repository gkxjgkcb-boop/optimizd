import struct
from pathlib import Path

import pytest

from sifo_game_hub.optimizer import startup
from sifo_game_hub.optimizer.startup import executable_from_command, list_entries, set_enabled


class FakeRegistry:
    def __init__(self, run=None, approved=None, deny_hklm=False):
        self.run = run or {}
        self.approved = approved or {}
        self.deny_hklm = deny_hklm

    def list_values(self, hive, key):
        return dict(self.run.get((hive, key), {}))

    def get_value(self, hive, key, name):
        return self.approved.get((hive, key, name))

    def set_binary(self, hive, key, name, data):
        if self.deny_hklm and hive == "HKLM":
            raise PermissionError("access denied")
        self.approved[(hive, key, name)] = data


def test_executable_from_command():
    assert executable_from_command(r'"C:\Program Files\App\app.exe" --silent') == r"C:\Program Files\App\app.exe"
    assert executable_from_command(r"C:\Tools\tool.exe /min") == r"C:\Tools\tool.exe"
    assert executable_from_command(r"C:\Program Files\X\x.EXE -a") == r"C:\Program Files\X\x.EXE"
    assert executable_from_command("notepad") == "notepad"
    assert executable_from_command("") is None and executable_from_command('"unterminated') is None


def test_list_entries_flags_and_ordering(tmp_path: Path):
    real = tmp_path / "real.exe"
    real.write_bytes(b"x")
    reg = FakeRegistry(
        run={("HKCU", startup.RUN): {"Zed": f'"{real}" -x', "Ghost": str(tmp_path / "gone.exe"), "Off": f'"{real}"'},
             ("HKLM", startup.RUN): {"Antivirus": f'"{real}"'},
             ("HKLM", startup.RUN32): {"Old32": f'"{real}"'}},
        approved={("HKCU", startup.APPROVED + "\\Run", "Off"): struct.pack("<I", 3) + b"\x00" * 8,
                  ("HKCU", startup.APPROVED + "\\Run", "Zed"): struct.pack("<I", 6) + b"\x00" * 8})
    entries = {e.name: e for e in list_entries(reg, env={})}
    assert set(entries) == {"Zed", "Ghost", "Off", "Antivirus", "Old32"}
    assert entries["Zed"].enabled and not entries["Off"].enabled          # 06 = enabled, 03 = disabled
    assert entries["Ghost"].enabled and entries["Ghost"].broken and not entries["Zed"].broken
    assert entries["Antivirus"].all_users and not entries["Zed"].all_users
    assert entries["Old32"].approved_key == "Run32"
    ordered = [e.name for e in list_entries(reg, env={})]
    assert ordered[-1] == "Off"                                            # disabled entries sorted last


def test_startup_folders_listed_without_desktop_ini(tmp_path: Path):
    folder = tmp_path / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    folder.mkdir(parents=True)
    (folder / "OneDrive.lnk").write_text("x")
    (folder / "desktop.ini").write_text("x")
    (folder / "subdir").mkdir()
    reg = FakeRegistry(approved={("HKCU", startup.APPROVED + "\\StartupFolder", "OneDrive.lnk"): b"\x03" + b"\x00" * 11})
    entries = list_entries(reg, env={"APPDATA": str(tmp_path)})
    assert [(e.name, e.enabled, e.source) for e in entries] == [("OneDrive.lnk", False, "user_folder")]


def test_set_enabled_writes_task_manager_compatible_values_and_roundtrips():
    reg = FakeRegistry(run={("HKCU", startup.RUN): {"App": "app.exe"}})
    entry = list_entries(reg, env={})[0]
    assert entry.enabled
    set_enabled(entry, False, reg)
    value = reg.approved[("HKCU", startup.APPROVED + "\\Run", "App")]
    assert len(value) == 12 and struct.unpack("<I", value[:4])[0] == 3 and not entry.enabled
    assert struct.unpack("<Q", value[4:])[0] > 116444736000000000            # a real FILETIME
    assert not list_entries(reg, env={})[0].enabled
    set_enabled(entry, True, reg)
    assert reg.approved[("HKCU", startup.APPROVED + "\\Run", "App")] == struct.pack("<I", 2) + b"\x00" * 8
    assert list_entries(reg, env={})[0].enabled and entry.enabled


def test_permission_error_leaves_entry_unchanged():
    reg = FakeRegistry(run={("HKLM", startup.RUN): {"Svc": "svc.exe"}}, deny_hklm=True)
    entry = list_entries(reg, env={})[0]
    with pytest.raises(PermissionError):
        set_enabled(entry, False, reg)
    assert entry.enabled


def test_nothing_is_ever_deleted_from_the_registry():
    reg = FakeRegistry(run={("HKCU", startup.RUN): {"App": "app.exe"}})
    entry = list_entries(reg, env={})[0]
    set_enabled(entry, False, reg)
    assert reg.run[("HKCU", startup.RUN)] == {"App": "app.exe"}              # original Run value untouched
