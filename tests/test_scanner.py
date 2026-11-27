import json
from pathlib import Path

from sifo_game_hub.scanner import (Candidate, epic_games, filter_new, find_game_executable, gog_games,
                                   normalize_path, parse_vdf, scan_folder, steam_games)


def make(path: Path, size: int = 10) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)
    return path


def test_find_game_executable_skips_helpers(tmp_path: Path):
    make(tmp_path / "unins000.exe", 9000)
    make(tmp_path / "vc_redist.x64.exe", 9000)
    make(tmp_path / "_CommonRedist" / "dxsetup.exe", 9000)
    make(tmp_path / "Game.exe", 500)
    make(tmp_path / "bin" / "GameBig.exe", 5000)           # deeper: shallowest wins over larger
    assert find_game_executable(tmp_path).name == "Game.exe"
    assert find_game_executable(tmp_path / "bin").name == "GameBig.exe"


def test_find_prefers_largest_at_same_depth_and_respects_max_depth(tmp_path: Path):
    make(tmp_path / "launcher.exe", 100)
    make(tmp_path / "game.exe", 900)
    assert find_game_executable(tmp_path).name == "game.exe"
    make(tmp_path / "a" / "b" / "c" / "d" / "deep.exe", 1)
    assert find_game_executable(tmp_path / "a", max_depth=2) is None
    assert find_game_executable(tmp_path / "a", max_depth=5).name == "deep.exe"
    assert find_game_executable(tmp_path / "does-not-exist") is None


def test_scan_folder_one_game_per_subfolder(tmp_path: Path):
    make(tmp_path / "Doom" / "doom.exe", 100)
    make(tmp_path / "Doom" / "unins000.exe", 999)
    make(tmp_path / "Quake" / "bin" / "quake.exe", 100)
    make(tmp_path / "Empty" / "readme.txt")
    make(tmp_path / "Redist" / "setup.exe")
    names = [c.name for c in scan_folder(tmp_path)]
    assert names == ["Doom", "Quake"]


def test_scan_folder_falls_back_to_root_itself(tmp_path: Path):
    game = tmp_path / "SingleGame"
    make(game / "single.exe", 50)
    result = scan_folder(game)
    assert [c.name for c in result] == ["SingleGame"] and result[0].path.endswith("single.exe")
    assert scan_folder(tmp_path / "missing") == []


def test_parse_vdf_nested_and_escapes():
    data = parse_vdf('"libraryfolders"\n{\n\t"0"\n\t{\n\t\t"path"\t\t"D:\\\\SteamLibrary"\n'
                     '\t\t"apps" { "570" "123" }\n\t}\n}\n')
    assert data["libraryfolders"]["0"]["path"] == "D:\\SteamLibrary"
    assert data["libraryfolders"]["0"]["apps"]["570"] == "123"
    assert parse_vdf("garbage } } {") is not None


def test_steam_games_across_libraries(tmp_path: Path):
    steam, extra = tmp_path / "Steam", tmp_path / "Lib2"
    (steam / "steamapps").mkdir(parents=True)
    vdf = '"libraryfolders" { "0" { "path" "%s" } "1" { "path" "%s" } }' % (
        str(steam).replace("\\", "\\\\"), str(extra).replace("\\", "\\\\"))
    (steam / "steamapps" / "libraryfolders.vdf").write_text(vdf)
    (steam / "steamapps" / "appmanifest_1.acf").write_text('"AppState" { "name" "Portal" "installdir" "Portal" }')
    make(steam / "steamapps" / "common" / "Portal" / "portal.exe", 100)
    (extra / "steamapps").mkdir(parents=True)
    (extra / "steamapps" / "appmanifest_2.acf").write_text('"AppState" { "name" "Hades" "installdir" "Hades" }')
    make(extra / "steamapps" / "common" / "Hades" / "Hades.exe", 100)
    (extra / "steamapps" / "appmanifest_3.acf").write_text(
        '"AppState" { "name" "Steamworks Common Redistributables" "installdir" "Redist" }')
    make(extra / "steamapps" / "common" / "Redist" / "redist.exe", 100)
    (extra / "steamapps" / "appmanifest_4.acf").write_text('"AppState" { "name" "Ghost" "installdir" "Gone" }')
    games = steam_games(steam)
    assert sorted(c.name for c in games) == ["Hades", "Portal"]
    assert {c.source for c in games} == {"steam"}
    assert steam_games(tmp_path / "nothing") == []


def test_epic_games(tmp_path: Path):
    install = tmp_path / "Fortnite"
    make(install / "FortniteLauncher.exe", 10)
    other = tmp_path / "Rocket"
    make(other / "bin" / "rocket.exe", 10)
    manifests = tmp_path / "Manifests"
    manifests.mkdir()
    (manifests / "a.item").write_text(json.dumps({"DisplayName": "Fortnite", "InstallLocation": str(install),
                                                   "LaunchExecutable": "FortniteLauncher.exe"}))
    (manifests / "b.item").write_text(json.dumps({"DisplayName": "Rocket", "InstallLocation": str(other),
                                                   "LaunchExecutable": "missing.exe"}))   # falls back to scan
    (manifests / "c.item").write_text("{broken")
    (manifests / "d.item").write_text(json.dumps(["not", "a", "dict"]))
    (manifests / "e.item").write_text(json.dumps({"InstallLocation": str(other)}))        # no name
    assert sorted(c.name for c in epic_games(manifests)) == ["Fortnite", "Rocket"]
    assert epic_games(tmp_path / "nope") == []


def test_gog_games_with_injected_registry(tmp_path: Path):
    exe = make(tmp_path / "Witcher" / "witcher.exe", 10)
    folder = tmp_path / "Cyber"
    make(folder / "cyber.exe", 10)
    reader = lambda: [{"gameName": "Witcher", "exe": str(exe)},                    # noqa: E731
                      {"gameName": "Cyber", "exe": str(tmp_path / "gone.exe"), "path": str(folder)},
                      {"gameName": "Broken"}, {"exe": "x"}]
    assert sorted(c.name for c in gog_games(reader)) == ["Cyber", "Witcher"]
    assert gog_games(lambda: []) == []


def test_filter_new_dedups_against_library_and_itself(tmp_path: Path):
    a, b = Candidate("A", str(tmp_path / "a.exe"), "folder"), Candidate("B", str(tmp_path / "b.exe"), "steam")
    dup = Candidate("A again", str(tmp_path / "a.exe"), "epic")
    assert [c.name for c in filter_new([a, b, dup], [])] == ["A", "B"]
    assert [c.name for c in filter_new([a, b], [str(tmp_path / "a.exe")])] == ["B"]
    assert normalize_path("x/../y") == normalize_path("y")
