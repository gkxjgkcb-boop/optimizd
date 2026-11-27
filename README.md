# SIFO GAME HUB

A premium, offline-first Windows game launcher and PC companion built with Python, CustomTkinter and SQLite.

**Current release: 2.3.0** — see [CHANGELOG.md](CHANGELOG.md).

## Features

- **Library**: add Windows executables with one form (name, executable, launch arguments, cover image). Grid or list view, search, sorting (recently added, name, last played, most played) and a favorites filter. Removing an entry never deletes game files.
- **Import games automatically**: scan any folder, or import what is already installed through **Steam** (all library folders), **Epic Games Launcher** and **GOG Galaxy**. Installers, redistributables, crash handlers and anti-cheat helpers are filtered out; games already in your library are skipped. Everything is read-only.
- **Optimizer** (new):
  - **Clean** — scans temporary files, Windows temp, thumbnail cache, crash dumps, graphics shader caches, browser caches and the Recycle Bin, shows what can be reclaimed, and deletes only what you tick and confirm. Recently used files are skipped, symlinks/junctions are never followed, and nothing outside the scanned folders can be touched. Shader/browser caches and the Recycle Bin are off by default.
  - **Startup** — lists programs that start with Windows (registry Run keys and Startup folders) and turns them on or off with the same reversible switch as Task Manager. Nothing is deleted; machine-wide entries need administrator rights.
  - **Game Boost** — when a game starts from the hub: switches to a High performance power plan, raises the game's CPU priority and gracefully closes only the background apps *you* picked. Everything is restored when the game ends (power plan, and optionally reopening the closed apps).
  - Deliberately **not** included: registry "cleaners", RAM "boosters" and one-click "fix everything" buttons. They add risk and no measurable benefit.
- **Languages**: English, Français and العربية (right-to-left layout). Chosen automatically from Windows, changeable in Settings without restarting.
- **Play tracking**: last played, launch count and total playtime per game, "Continue playing" on Home, a live "● PLAYING" badge. Playtime of games still running is saved when you close the hub.
- **Safety nets**: games whose file disappeared are flagged; duplicates are rejected inline; a safety copy of your database is made before any schema upgrade.
- **Performance**: live CPU, memory and system-disk cards, a 3-minute history chart, processor name/cores and OS details. FPS and GPU temperature are not measured.
- **Backup**: export the whole library to JSON and merge it back in (existing games are never overwritten).
- **Discover** (store shortcuts) and **Tools** (temp folder, installed apps, startup folder — no silent cleanup).
- **Themes**: dark, light or follow-system. **Quality of life**: toast notifications, `Ctrl+N` add, `Ctrl+I` import, `Ctrl+F` search, single-instance lock, rotating log, crash-safe error reporting.

## Requirements

- Windows 10/11 64-bit
- Python 3.11 or newer (3.11 recommended for the supplied build scripts)
- 4 GB RAM minimum; 8 GB recommended

## Run from source

```bat
py -3.11 -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python -m sifo_game_hub
```

Data lives in `%APPDATA%\SIFOGameHub\` (database, log, cover-thumbnail cache). Upgrading from 2.0.x / 2.1.x is automatic and keeps your library.

## Build the app and the installer

- `build_windows.bat` — installs dependencies, runs the tests, generates the Windows version metadata and builds `dist\SIFO GAME HUB\SIFO GAME HUB.exe` (windowed, with icon).
- `build_installer.bat` — does the above, then packages `installer\Output\SIFO-GAME-HUB-Setup-<version>.exe` with [Inno Setup 6](https://jrsoftware.org/isdl.php) (per-user install by default, optional desktop shortcut, English/French wizard). Uninstalling keeps your library in `%APPDATA%\SIFOGameHub`.
- The GitHub Actions workflow builds both and uploads them as artifacts.

Build on Windows; a Linux build is not a Windows executable.

## Tests

```bat
python -m pytest -q
```

An optional end-to-end UI smoke test needs a display and is off by default:

```bat
set SIFO_UI_TESTS=1
python -m pytest -q tests/test_ui_smoke.py
```

Regenerate the icon with `python tools/make_icon.py` and the version metadata with `python tools/make_version_info.py` (the version comes from `sifo_game_hub/config.py`).

## Notes and limitations

- Game launching is designed for Windows executables; the launcher never uses a shell and refuses unsupported formats.
- Games imported from Steam/Epic/GOG are launched through their own `.exe`. A few titles insist on the store launcher running first; for those, start the store client or edit the game's launch arguments.
- Playtime is measured while the launched process runs. Games started through a separate launcher, or elevated via a UAC prompt, cannot be tracked reliably. Sessions shorter than 5 seconds are ignored.
- Arabic uses a mirrored layout (sidebar, alignment, button order). Grids of cards keep their order, and a few spacing details may differ from the English layout.
- Installed-app management only opens Windows Settings; the hub never uninstalls software.
- The Optimizer only changes things you select and confirm. Cleaning Windows' own temp folder and changing machine-wide startup entries need administrator rights; those items are skipped with a message otherwise.
- Game Boost cannot tell when a game started through a separate launcher (or elevated by UAC) has ended, so it is only applied to games the hub can track. Closing an app loses its unsaved work: pick carefully.
