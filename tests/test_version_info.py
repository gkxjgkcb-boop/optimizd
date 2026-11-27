import importlib.util
from pathlib import Path

from sifo_game_hub.config import APP_VERSION

ROOT = Path(__file__).resolve().parent.parent


def _load_generator():
    spec = importlib.util.spec_from_file_location("make_version_info", ROOT / "tools" / "make_version_info.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_version_info_is_valid_pyinstaller_syntax():
    captured = {}

    def record(name):
        def factory(*args, **kwargs):
            captured.setdefault(name, []).append((args, kwargs))
            return (name, args, kwargs)
        return factory

    names = ("VSVersionInfo", "FixedFileInfo", "StringFileInfo", "StringTable", "StringStruct",
             "VarFileInfo", "VarStruct")
    text = _load_generator().render("2.2.0")
    eval(text.split("\n", 1)[1], {name: record(name) for name in names})   # same eval PyInstaller performs
    assert captured["FixedFileInfo"][0][1]["filevers"] == (2, 2, 0, 0)
    strings = dict(args for args, _ in captured["StringStruct"])
    assert strings["FileVersion"] == "2.2.0.0" and strings["ProductName"] == "SIFO GAME HUB"
    assert _load_generator().render("3.1")[:1] == "#"
    assert "(3, 1, 0, 0)" in _load_generator().render("3.1")


def test_committed_version_file_matches_app_version():
    generated = _load_generator().render(APP_VERSION)
    committed = (ROOT / "version_info.txt").read_text(encoding="utf-8")
    assert committed == generated, "run: python tools/make_version_info.py"


def test_installer_script_uses_current_icon_and_files():
    script = (ROOT / "installer" / "SIFO-GAME-HUB.iss").read_text(encoding="utf-8")
    assert "SIFO GAME HUB.exe" in script and r"..\assets\icon.ico" in script
    assert (ROOT / "assets" / "icon.ico").is_file()
