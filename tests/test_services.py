import subprocess
import sys
import threading
from pathlib import Path

import pytest

from sifo_game_hub.services import (GameLauncher, GameTools, SessionTracker, SystemMonitor,
                                    validate_executable)


def test_launcher_missing_file():
    with pytest.raises(FileNotFoundError):
        GameLauncher.launch("/definitely/not/a/game.exe")


def test_launcher_rejects_unsupported_file(tmp_path: Path):
    file = tmp_path / "game.txt"
    file.write_text("x")
    with pytest.raises(ValueError):
        GameLauncher.launch(str(file))


def test_monitor_returns_expected_keys():
    data = SystemMonitor.snapshot()
    assert {"cpu_percent", "ram_percent", "ram_total", "windows_version", "disk_percent", "cpu_name"} <= data.keys()


def test_installed_apps_guidance():
    assert "Settings" in GameTools.installed_apps_guidance()


def test_validate_executable(tmp_path: Path):
    exe = tmp_path / "g.exe"
    exe.write_text("x")
    sh = tmp_path / "g.sh"
    sh.write_text("x")
    txt = tmp_path / "g.txt"
    txt.write_text("x")
    assert validate_executable("") is not None
    assert validate_executable(str(tmp_path / "missing.exe")) is not None
    assert validate_executable(str(exe), windows=True) is None
    assert validate_executable(str(txt), windows=True) is not None
    assert validate_executable(str(sh), windows=True) is not None
    assert validate_executable(str(sh), windows=False) is None


def test_build_command_never_uses_a_shell_string_on_posix():
    cmd = GameLauncher.build_command(Path("/g/my game"), '-w "a b" -x', windows=False)
    assert cmd == [str(Path("/g/my game")), "-w", "a b", "-x"]


def test_build_command_windows_quotes_path_with_spaces():
    cmd = GameLauncher.build_command(Path("C:/Games/My Game/game.exe"), "-windowed", windows=True)
    assert cmd.startswith('"') and cmd.endswith('" -windowed')
    assert GameLauncher.build_command(Path("C:/g.exe"), "", windows=True) == str(Path("C:/g.exe"))


def test_session_tracker_reports_finished_process():
    done, result = threading.Event(), {}

    def finished(game_id, seconds):
        result.update(game_id=game_id, seconds=seconds)
        done.set()

    tracker = SessionTracker(finished)
    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(0.3)"])
    tracker.track(7, proc)
    assert tracker.is_running(7)
    assert 7 in tracker.running_elapsed()
    assert done.wait(10)
    assert result["game_id"] == 7 and result["seconds"] >= 0
    assert not tracker.is_running(7)
