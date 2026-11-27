"""Safe junk cleaner.

Design rules (enforced by tests):
* scanning never modifies anything; deleting is a separate, explicit step;
* only regular files are deleted - symlinks and junctions are never followed;
* every deleted file must live inside one of the target's root folders;
* recently modified files are skipped (they may be in use);
* drive roots, the home folder and very short paths are never accepted as a root.
"""
from __future__ import annotations

import fnmatch
import logging
import os
import stat
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping

log = logging.getLogger(__name__)
REPARSE_POINT = 0x400          # Windows junctions / mount points / symlinks


@dataclass(frozen=True)
class CleanTarget:
    id: str
    roots: tuple[Path, ...] = ()
    patterns: tuple[str, ...] = ("*",)
    recursive: bool = True
    min_age_hours: float = 24.0
    default_selected: bool = True
    special: str | None = None            # "recycle_bin" is handled through the Windows shell API


@dataclass
class TargetScan:
    target_id: str
    files: list[tuple[str, int]]
    total_bytes: int
    roots: tuple[str, ...] = ()
    recursive: bool = True
    min_age_hours: float = 24.0
    default_selected: bool = True
    special: str | None = None
    skipped_recent: int = 0


@dataclass
class CleanReport:
    deleted: int = 0
    freed: int = 0
    skipped: int = 0
    removed_dirs: int = 0


class WinRecycleBin:
    """Recycle Bin size / emptying through the Windows shell. No-op on other systems."""

    def query(self) -> tuple[int, int]:
        if os.name != "nt":
            return (0, 0)
        import ctypes
        from ctypes import wintypes

        class SHQUERYRBINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("i64Size", ctypes.c_longlong),
                        ("i64NumItems", ctypes.c_longlong)]

        info = SHQUERYRBINFO()
        info.cbSize = ctypes.sizeof(info)
        if ctypes.windll.shell32.SHQueryRecycleBinW(None, ctypes.byref(info)) != 0:  # type: ignore[attr-defined]
            return (0, 0)
        return int(info.i64Size), int(info.i64NumItems)

    def empty(self) -> bool:
        if os.name != "nt":
            return False
        import ctypes
        flags = 0x1 | 0x2 | 0x4        # no confirmation, no progress UI, no sound
        return ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, flags) == 0  # type: ignore[attr-defined]


def default_targets(env: Mapping[str, str] | None = None) -> list[CleanTarget]:
    env = os.environ if env is None else env
    temp = env.get("TEMP") or env.get("TMP")
    system_root = env.get("SystemRoot") or env.get("windir")
    local = env.get("LOCALAPPDATA")
    targets: list[CleanTarget] = []
    if temp:
        targets.append(CleanTarget("user_temp", (Path(temp),)))
    if system_root:
        targets.append(CleanTarget("windows_temp", (Path(system_root) / "Temp",)))
    if local:
        base = Path(local)
        wer = base / "Microsoft" / "Windows" / "WER"
        targets += [
            CleanTarget("thumbnails", (base / "Microsoft" / "Windows" / "Explorer",),
                        ("thumbcache_*.db", "iconcache_*.db"), recursive=False, min_age_hours=0),
            CleanTarget("crash_dumps", (base / "CrashDumps", wer / "ReportArchive", wer / "ReportQueue")),
            CleanTarget("shader_cache", (base / "D3DSCache", base / "NVIDIA" / "DXCache",
                                         base / "NVIDIA" / "GLCache", base / "AMD" / "DxCache"),
                        default_selected=False),
            CleanTarget("browser_cache", tuple(
                base / vendor / "User Data" / "Default" / folder
                for vendor in (Path("Google") / "Chrome", Path("Microsoft") / "Edge",
                               Path("BraveSoftware") / "Brave-Browser")
                for folder in ("Cache", "Code Cache")), default_selected=False),
        ]
    targets.append(CleanTarget("recycle_bin", special="recycle_bin", default_selected=False))
    return targets


# ---------------- helpers ----------------
def _is_reparse(st: os.stat_result) -> bool:
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & REPARSE_POINT)


def _acceptable_root(root: Path) -> bool:
    try:
        if len(root.parts) < 3 or root == Path.home() or not root.is_dir():
            return False
        return not _is_reparse(os.lstat(root))
    except OSError:
        return False


def _inside(path: str, roots: tuple[str, ...]) -> bool:
    target = os.path.normcase(os.path.abspath(path))
    for root in roots:
        base = os.path.normcase(os.path.abspath(root))
        if target.startswith(base + os.sep):
            return True
    return False


def _walk(root: Path, recursive: bool):
    stack = [root]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    try:
                        st = entry.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if _is_reparse(st):
                        continue
                    if stat.S_ISDIR(st.st_mode):
                        if recursive:
                            stack.append(Path(entry.path))
                    elif stat.S_ISREG(st.st_mode):
                        yield entry.path, entry.name, st
        except OSError:
            continue


# ---------------- scan ----------------
def scan_target(target: CleanTarget, now: float | None = None,
                recycle: WinRecycleBin | None = None) -> TargetScan:
    now = time.time() if now is None else now
    base = dict(target_id=target.id, recursive=target.recursive, min_age_hours=target.min_age_hours,
                default_selected=target.default_selected, special=target.special)
    if target.special == "recycle_bin":
        size, _ = (recycle or WinRecycleBin()).query()
        return TargetScan(files=[], total_bytes=size, **base)
    cutoff = now - target.min_age_hours * 3600
    files: list[tuple[str, int]] = []
    roots: list[str] = []
    skipped_recent = 0
    for root in target.roots:
        if not _acceptable_root(root):
            continue
        roots.append(str(root))
        for path, name, st in _walk(root, target.recursive):
            if not any(fnmatch.fnmatch(name.lower(), pattern.lower()) for pattern in target.patterns):
                continue
            if st.st_mtime > cutoff:
                skipped_recent += 1
                continue
            files.append((path, st.st_size))
    return TargetScan(files=files, total_bytes=sum(size for _, size in files), roots=tuple(roots),
                      skipped_recent=skipped_recent, **base)


def scan_all(targets: list[CleanTarget], now: float | None = None,
             recycle: WinRecycleBin | None = None) -> list[TargetScan]:
    return [scan_target(target, now, recycle) for target in targets]


# ---------------- clean ----------------
def _remove_file(path: str) -> bool:
    try:
        os.remove(path)
        return True
    except PermissionError:
        try:
            os.chmod(path, stat.S_IWRITE)      # read-only temp files
            os.remove(path)
            return True
        except OSError:
            return False
    except OSError:
        return False


def _prune_empty_dirs(path: Path, cutoff: float) -> int:
    removed = 0
    try:
        entries = list(os.scandir(path))
    except OSError:
        return 0
    for entry in entries:
        try:
            st = entry.stat(follow_symlinks=False)
        except OSError:
            continue
        if _is_reparse(st) or not stat.S_ISDIR(st.st_mode):
            continue
        removed += _prune_empty_dirs(Path(entry.path), cutoff)
        if st.st_mtime <= cutoff:
            try:
                os.rmdir(entry.path)           # fails (and is ignored) unless the folder is empty
                removed += 1
            except OSError:
                pass
    return removed


def _remove_emptied_dirs(dirs: set[str], roots: tuple[str, ...]) -> int:
    """Remove folders we just emptied (and their empty parents) - never a root. rmdir fails if not empty."""
    removed = 0
    for directory in sorted(dirs, key=len, reverse=True):
        current = directory
        while _inside(os.path.join(current, "x"), roots) and os.path.normcase(current) not in \
                {os.path.normcase(os.path.abspath(r)) for r in roots}:
            try:
                os.rmdir(current)
            except OSError:
                break
            removed += 1
            current = os.path.dirname(current)
    return removed


def clean(scans: list[TargetScan], selected: set[str], now: float | None = None,
          recycle: WinRecycleBin | None = None,
          cancel: Callable[[], bool] | None = None) -> CleanReport:
    """Delete the files found by ``scan_all`` for the selected target ids."""
    now = time.time() if now is None else now
    report = CleanReport()
    for scan in scans:
        if scan.target_id not in selected:
            continue
        if scan.special == "recycle_bin":
            if (recycle or WinRecycleBin()).empty():
                report.freed += scan.total_bytes
            else:
                report.skipped += 1
            continue
        cutoff = now - scan.min_age_hours * 3600
        emptied: set[str] = set()
        for path, _size in scan.files:
            if cancel is not None and cancel():
                return report
            try:
                st = os.lstat(path)            # re-check right before deleting
            except OSError:
                report.skipped += 1
                continue
            if _is_reparse(st) or not stat.S_ISREG(st.st_mode) or st.st_mtime > cutoff \
                    or not _inside(path, scan.roots):
                report.skipped += 1
                continue
            if _remove_file(path):
                report.deleted += 1
                report.freed += st.st_size
                emptied.add(os.path.dirname(path))
            else:
                report.skipped += 1
        if scan.recursive:
            report.removed_dirs += _remove_emptied_dirs(emptied, scan.roots)
            for root in scan.roots:
                report.removed_dirs += _prune_empty_dirs(Path(root), cutoff)
    log.info("Cleaner finished: %s", report)
    return report
