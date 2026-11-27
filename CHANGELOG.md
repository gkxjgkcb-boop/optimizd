# Changelog

## 2.3.0
### Added
- **Optimizer** page with three tools:
  - **Clean**: scan-then-confirm cleaner for temp files, Windows temp, thumbnails, crash dumps, shader caches, browser caches and the Recycle Bin (shows sizes per category; safe defaults; skips recent files; never follows symlinks/junctions; refuses drive roots and the home folder).
  - **Startup manager**: enable/disable startup programs through the reversible `StartupApproved` mechanism used by Task Manager; flags entries whose file no longer exists.
  - **Game Boost**: High-performance power plan (created once as "SIFO Game Boost" when missing), game CPU priority, and graceful closing of user-chosen apps with automatic restore afterwards. Protected system processes can never be closed.
- App picker dialog (running apps with memory use; system processes never listed).
- Everything is translated (EN/FR/AR).

### Fixed
- Sizes are rounded instead of truncated (4.9 KB showed as "4 KB").
- The Tools page text now matches the new, explicit-confirmation cleaning feature.
- 40 new automated tests for the cleaner, startup manager and Game Boost (including safety properties) and the extended UI checks.

## 2.2.0
### Added
- **Import games**: scan a folder, or import from Steam (every library folder), Epic Games Launcher and GOG Galaxy. Helpers/installers/anti-cheat executables are filtered out, duplicates are skipped, scanning runs in the background.
- **Languages**: English, French and Arabic with a mirrored right-to-left layout; auto-detected from Windows, switchable live in Settings.
- **Installer**: Inno Setup script + `build_installer.bat`; the CI workflow builds portable and installer artifacts.
- **Windows file metadata** (company, version, product name) generated from `APP_VERSION`.
- Home and Library "Import" buttons, `Ctrl+I` shortcut.

### Changed
- Dates are shown as `YYYY-MM-DD` in every language; playtime and "time ago" texts are localized.
- Executable validation now returns codes that the UI translates.
- Tests: 40+ logic tests (scanner, i18n consistency, version metadata) in addition to the existing suite.

## 2.1.0
### Fixed
- Light and System themes now work (every colour is a light/dark pair; previously only dark was usable).
- Cover images are resized once and cached on disk instead of being decoded at full size on every render.
- "Installed applications" tool now opens Windows Settings reliably.
- The system-disk card measures the Windows system drive instead of the home drive.
- Build script message now matches the documented Python 3.11+ requirement.

### Added
- Single "Add / Edit game" form with inline validation, cover preview and launch arguments (replaces three chained dialogs).
- Playtime, last played and launch count; "Continue playing" on Home; live PLAYING badge.
- Favorites, sorting, Grid/List view (remembered between sessions).
- "FILE MISSING" detection, "Show file" action on the game page.
- Toast notifications instead of blocking pop-ups.
- CPU/memory history charts and a friendlier processor name.
- Library export / import (JSON) and "Open data folder".
- Refresh-interval setting, keyboard shortcuts (Ctrl+N, Ctrl+F).
- App icon, single-instance lock, rotating log, crash-safe UI error reporting.
- Versioned database migrations with an automatic safety copy before upgrading.

### Changed
- UI split into `ui/pages/*`, shared widgets, dialogs and cards (was one 27 KB file).
- Test suite grew from 8 to 30+ tests (migration, import/export, tracking, sorting, thumbnails, locking).
