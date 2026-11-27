import os
import time
from pathlib import Path

from sifo_game_hub.formatting import format_size
from sifo_game_hub.optimizer import cleaner
from sifo_game_hub.optimizer.cleaner import CleanTarget, clean, default_targets, scan_all, scan_target

OLD = time.time() - 72 * 3600


def make(path: Path, size: int = 100, mtime: float | None = OLD) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)
    if mtime is not None:
        os.utime(path, (mtime, mtime))
    return path


def target(tmp_path: Path, **kw) -> CleanTarget:
    return CleanTarget("t", (tmp_path / "work" / "temp",), **kw)


def test_scan_never_deletes_and_applies_age_filter(tmp_path: Path):
    root = tmp_path / "work" / "temp"
    old = make(root / "old.tmp", 100)
    make(root / "sub" / "old2.tmp", 50)
    new = make(root / "new.tmp", 999, mtime=None)             # modified just now
    scan = scan_target(target(tmp_path))
    assert sorted(Path(p).name for p, _ in scan.files) == ["old.tmp", "old2.tmp"]
    assert scan.total_bytes == 150 and scan.skipped_recent == 1
    assert old.exists() and new.exists()                       # scanning is read-only


def test_patterns_and_non_recursive(tmp_path: Path):
    root = tmp_path / "work" / "temp"
    make(root / "thumbcache_32.db")
    make(root / "other.db")
    make(root / "deep" / "thumbcache_256.db")
    scan = scan_target(target(tmp_path, patterns=("thumbcache_*.db",), recursive=False, min_age_hours=0))
    assert [Path(p).name for p, _ in scan.files] == ["thumbcache_32.db"]


def test_clean_deletes_only_selected_old_files_and_prunes_empty_dirs(tmp_path: Path):
    root = tmp_path / "work" / "temp"
    a = make(root / "a.tmp", 100)
    b = make(root / "nested" / "deep" / "b.tmp", 200)
    fresh = make(root / "fresh" / "c.tmp", 300, mtime=None)
    keep_target = CleanTarget("other", (tmp_path / "work" / "other",))
    other = make(tmp_path / "work" / "other" / "keep.tmp", 10)
    scans = scan_all([target(tmp_path), keep_target])
    report = clean(scans, {"t"})
    assert (report.deleted, report.freed) == (2, 300)
    assert not a.exists() and not b.exists()
    assert fresh.exists() and other.exists()                    # fresh file + unselected target untouched
    assert not (root / "nested").exists()                       # emptied folders pruned
    assert root.exists() and (root / "fresh").exists()          # root and non-empty folders stay


def test_file_modified_after_scan_is_not_deleted(tmp_path: Path):
    f = make(tmp_path / "work" / "temp" / "busy.tmp")
    scans = scan_all([target(tmp_path)])
    os.utime(f, None)                                           # the app touched it after the scan
    report = clean(scans, {"t"})
    assert f.exists() and report.deleted == 0 and report.skipped == 1


def test_symlinks_are_never_followed_or_deleted(tmp_path: Path):
    outside = tmp_path / "precious"
    keep = make(outside / "photo.jpg")
    root = tmp_path / "work" / "temp"
    root.mkdir(parents=True)
    try:
        (root / "link_dir").symlink_to(outside, target_is_directory=True)
        (root / "link_file.tmp").symlink_to(keep)
    except (OSError, NotImplementedError):
        return                                                  # symlinks not permitted on this system
    make(root / "real.tmp")
    scan = scan_all([target(tmp_path)])
    assert [Path(p).name for p, _ in scan[0].files] == ["real.tmp"]
    clean(scan, {"t"})
    assert keep.exists() and (outside / "photo.jpg").exists()


def test_path_outside_root_is_refused(tmp_path: Path):
    root = tmp_path / "work" / "temp"
    make(root / "a.tmp")
    victim = make(tmp_path / "important.doc")
    scans = scan_all([target(tmp_path)])
    scans[0].files.append((str(victim), 100))                   # tampered scan result
    report = clean(scans, {"t"})
    assert victim.exists() and report.skipped == 1 and report.deleted == 1


def test_dangerous_roots_are_rejected(tmp_path: Path):
    make(tmp_path / "x.tmp")
    for root in (Path("/"), Path("/tmp"), Path.home(), Path(tmp_path.anchor)):
        scan = scan_target(CleanTarget("bad", (root,), min_age_hours=0))
        assert scan.files == [] and scan.roots == (), root
    assert scan_target(CleanTarget("none", (tmp_path / "missing" / "dir",))).files == []


def test_locked_files_are_counted_as_skipped(tmp_path: Path, monkeypatch=None):
    make(tmp_path / "work" / "temp" / "locked.tmp")
    scans = scan_all([target(tmp_path)])
    original = cleaner._remove_file
    cleaner._remove_file = lambda path: False
    try:
        report = clean(scans, {"t"})
    finally:
        cleaner._remove_file = original
    assert report.deleted == 0 and report.skipped == 1


def test_cancel_stops_cleaning(tmp_path: Path):
    for i in range(5):
        make(tmp_path / "work" / "temp" / f"{i}.tmp")
    report = clean(scan_all([target(tmp_path)]), {"t"}, cancel=lambda: True)
    assert report.deleted == 0
    assert len(list((tmp_path / "work" / "temp").iterdir())) == 5


class FakeRecycle:
    def __init__(self):
        self.emptied = False

    def query(self):
        return 5000, 3

    def empty(self):
        self.emptied = True
        return True


def test_recycle_bin_is_special_and_opt_in(tmp_path: Path):
    recycle = FakeRecycle()
    scans = scan_all([CleanTarget("recycle_bin", special="recycle_bin", default_selected=False)], recycle=recycle)
    assert scans[0].total_bytes == 5000 and scans[0].default_selected is False
    assert not recycle.emptied                                   # scanning never empties it
    assert clean(scans, set(), recycle=recycle).freed == 0 and not recycle.emptied
    assert clean(scans, {"recycle_bin"}, recycle=recycle).freed == 5000 and recycle.emptied


def test_default_targets_from_environment():
    env = {"TEMP": r"C:\Users\me\AppData\Local\Temp", "SystemRoot": r"C:\Windows",
           "LOCALAPPDATA": r"C:\Users\me\AppData\Local"}
    targets = {t.id: t for t in default_targets(env)}
    assert set(targets) == {"user_temp", "windows_temp", "thumbnails", "crash_dumps", "shader_cache",
                            "browser_cache", "recycle_bin"}
    assert targets["user_temp"].default_selected and targets["crash_dumps"].default_selected
    assert not targets["shader_cache"].default_selected and not targets["browser_cache"].default_selected
    assert not targets["recycle_bin"].default_selected
    assert targets["thumbnails"].recursive is False
    assert [t.id for t in default_targets({})] == ["recycle_bin"]


def test_format_size():
    assert [format_size(v) for v in (0, None, 512, 2048, 5 * 1024 ** 2, 3 * 1024 ** 3)] == \
        ["0 B", "0 B", "512 B", "2 KB", "5.0 MB", "3.0 GB"]
    assert format_size(4880) == "5 KB" and format_size(2930) == "3 KB"      # rounds, never truncates
