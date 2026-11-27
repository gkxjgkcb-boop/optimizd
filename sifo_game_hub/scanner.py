"""Find games already installed on this PC (folder scan, Steam, Epic Games, GOG).

Everything here is read-only: it never modifies or deletes anything.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

# Executables whose stem contains one of these are helpers, installers or anti-cheat, never the game.
EXCLUDED_NAME_TOKENS = (
    "unins", "uninst", "uninstall", "setup", "install", "vcredist", "vc_redist", "dxsetup", "dxwebsetup",
    "dotnet", "ndp", "oalinst", "physx", "crashhandler", "crashreport", "crashpad", "crashsender",
    "unitycrash", "redist", "updater", "easyanticheat", "easy_anti_cheat", "beclient", "battleye",
    "cefprocess", "webhelper", "notification_helper", "7z", "launcherhelper",
)
EXCLUDED_DIR_NAMES = {"redist", "_commonredist", "commonredist", "directx", "dotnet", "vcredist",
                      "installer", "prerequisites", "__support", "support", "easyanticheat", "battleye"}
NON_GAME_STEAM_APPS = ("steamworks common redistributables", "steam linux runtime", "proton", "steam controller")
MAX_FOLDERS = 500


@dataclass(frozen=True)
class Candidate:
    name: str
    path: str
    source: str            # "folder" | "steam" | "epic" | "gog"


def normalize_path(path: str | Path) -> str:
    return os.path.normcase(os.path.normpath(str(path)))


def _is_excluded_exe(name: str) -> bool:
    stem = Path(name).stem.lower()
    return any(token in stem for token in EXCLUDED_NAME_TOKENS)


def find_game_executable(folder: Path | str, max_depth: int = 3) -> Path | None:
    """Best guess of the main executable in ``folder``: shallowest first, then largest."""
    root = Path(folder)
    best: tuple[int, int, Path] | None = None
    base_depth = len(root.parts)
    try:
        for current, dirs, files in os.walk(root):
            depth = len(Path(current).parts) - base_depth
            dirs[:] = [d for d in dirs if d.lower() not in EXCLUDED_DIR_NAMES] if depth < max_depth else []
            for name in files:
                if not name.lower().endswith(".exe") or _is_excluded_exe(name):
                    continue
                full = Path(current) / name
                try:
                    size = full.stat().st_size
                except OSError:
                    continue
                rank = (depth, -size, full)
                if best is None or rank < best:
                    best = rank
    except OSError:
        return None
    return best[2] if best else None


def scan_folder(root: Path | str, max_depth: int = 3) -> list[Candidate]:
    """Treat each sub-folder of ``root`` as one game; fall back to ``root`` itself."""
    root = Path(root)
    found: list[Candidate] = []
    try:
        children = sorted((p for p in root.iterdir() if p.is_dir()), key=lambda p: p.name.lower())[:MAX_FOLDERS]
    except OSError:
        return []
    for child in children:
        if child.name.lower() in EXCLUDED_DIR_NAMES:
            continue
        exe = find_game_executable(child, max_depth)
        if exe:
            found.append(Candidate(child.name, str(exe), "folder"))
    if not found:
        exe = find_game_executable(root, max_depth)
        if exe:
            found.append(Candidate(root.name or exe.stem, str(exe), "folder"))
    return found


# ---------------- Steam ----------------
def parse_vdf(text: str) -> dict:
    """Parse Valve's KeyValues text format (libraryfolders.vdf, appmanifest_*.acf)."""
    stack: list[dict] = [{}]
    key: str | None = None
    for quoted, brace in re.findall(r'"((?:\\.|[^"\\])*)"|([{}])', text):
        if brace == "{":
            node: dict = {}
            stack[-1][key or ""] = node
            stack.append(node)
            key = None
        elif brace == "}":
            if len(stack) > 1:
                stack.pop()
            key = None
        else:
            value = re.sub(r"\\(.)", r"\1", quoted)
            if key is None:
                key = value
            else:
                stack[-1][key] = value
                key = None
    return stack[0]


def default_steam_root() -> Path | None:
    if os.name == "nt":
        try:
            import winreg  # type: ignore[import-not-found]
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
                path = Path(str(winreg.QueryValueEx(key, "SteamPath")[0]))
                if path.is_dir():
                    return path
        except (ImportError, OSError):
            pass
        fallback = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Steam"
        return fallback if fallback.is_dir() else None
    for candidate in (Path.home() / ".steam" / "steam", Path.home() / ".local" / "share" / "Steam"):
        if candidate.is_dir():
            return candidate
    return None


def steam_games(steam_root: Path | str | None = None) -> list[Candidate]:
    root = Path(steam_root) if steam_root else default_steam_root()
    if root is None:
        return []
    libraries = [root]
    vdf = root / "steamapps" / "libraryfolders.vdf"
    try:
        data = parse_vdf(vdf.read_text(encoding="utf-8", errors="replace"))
        for entry in data.get("libraryfolders", {}).values():
            if isinstance(entry, dict) and entry.get("path"):
                libraries.append(Path(entry["path"]))
    except OSError:
        pass
    found: list[Candidate] = []
    seen: set[str] = set()
    for library in libraries:
        steamapps = library / "steamapps"
        if normalize_path(steamapps) in seen or not steamapps.is_dir():
            continue
        seen.add(normalize_path(steamapps))
        for manifest in sorted(steamapps.glob("appmanifest_*.acf")):
            try:
                state = parse_vdf(manifest.read_text(encoding="utf-8", errors="replace")).get("AppState", {})
            except OSError:
                continue
            name, installdir = state.get("name", ""), state.get("installdir", "")
            if not name or not installdir or name.lower().startswith(NON_GAME_STEAM_APPS):
                continue
            exe = find_game_executable(steamapps / "common" / installdir)
            if exe:
                found.append(Candidate(name, str(exe), "steam"))
    return found


# ---------------- Epic Games ----------------
def default_epic_manifests() -> Path:
    return Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Epic" / "EpicGamesLauncher" / "Data" / "Manifests"


def epic_games(manifests_dir: Path | str | None = None) -> list[Candidate]:
    folder = Path(manifests_dir) if manifests_dir else default_epic_manifests()
    found: list[Candidate] = []
    try:
        items = sorted(folder.glob("*.item"))
    except OSError:
        return []
    for item in items:
        try:
            data = json.loads(item.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict):
            continue
        name, location = data.get("DisplayName"), data.get("InstallLocation")
        launch = data.get("LaunchExecutable")
        if not name or not location:
            continue
        exe = Path(location) / launch if launch else None
        if exe is None or not exe.is_file():
            exe = find_game_executable(location)
        if exe:
            found.append(Candidate(str(name), str(exe), "epic"))
    return found


# ---------------- GOG Galaxy ----------------
def _read_gog_registry() -> Iterable[dict]:
    if os.name != "nt":
        return []
    try:
        import winreg  # type: ignore[import-not-found]
    except ImportError:
        return []
    games: list[dict] = []
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\GOG.com\Games") as root:
            for index in range(winreg.QueryInfoKey(root)[0]):
                with winreg.OpenKey(root, winreg.EnumKey(root, index)) as sub:
                    entry = {}
                    for field in ("gameName", "exe", "path"):
                        try:
                            entry[field] = str(winreg.QueryValueEx(sub, field)[0])
                        except OSError:
                            pass
                    games.append(entry)
    except OSError:
        pass
    return games


def gog_games(reader: Callable[[], Iterable[dict]] = _read_gog_registry) -> list[Candidate]:
    found: list[Candidate] = []
    for entry in reader():
        name, exe = entry.get("gameName"), entry.get("exe")
        if name and exe and Path(exe).is_file():
            found.append(Candidate(name, exe, "gog"))
        elif name and entry.get("path"):
            guess = find_game_executable(entry["path"])
            if guess:
                found.append(Candidate(name, str(guess), "gog"))
    return found


def filter_new(candidates: Iterable[Candidate], existing_paths: Iterable[str]) -> list[Candidate]:
    """Drop games already in the library (and duplicates within the scan)."""
    known = {normalize_path(p) for p in existing_paths}
    result: list[Candidate] = []
    for candidate in candidates:
        key = normalize_path(candidate.path)
        if key not in known:
            known.add(key)
            result.append(candidate)
    return result
