from pathlib import Path

from PIL import Image

from sifo_game_hub.images import build_thumbnail


def test_thumbnail_is_cover_cropped_and_cached(tmp_path: Path):
    src = tmp_path / "cover.jpg"
    Image.new("RGB", (1000, 400), "red").save(src)
    cache = tmp_path / "cache"
    first = build_thumbnail(src, (176, 99), cache)
    assert first is not None and first.is_file()
    with Image.open(first) as img:
        assert img.size == (352, 198)
    assert build_thumbnail(src, (176, 99), cache) == first            # cache hit, same file
    assert build_thumbnail(src, (92, 62), cache) != first             # other size, other thumb


def test_thumbnail_invalid_inputs(tmp_path: Path):
    bad = tmp_path / "broken.png"
    bad.write_bytes(b"not an image")
    assert build_thumbnail(bad, (100, 60), tmp_path / "c") is None
    assert build_thumbnail(tmp_path / "missing.png", (100, 60), tmp_path / "c") is None
