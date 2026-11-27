"""Cover-image thumbnails with a disk + memory cache."""
from __future__ import annotations

import hashlib
from pathlib import Path

from PIL import Image, ImageOps


def build_thumbnail(source: Path | str, size: tuple[int, int], cache_dir: Path) -> Path | None:
    """Return a cached, cover-cropped PNG (2x resolution) for ``source`` or None if unreadable."""
    src = Path(source)
    try:
        stat = src.stat()
        key = hashlib.sha1(
            f"{src.resolve()}|{stat.st_mtime_ns}|{stat.st_size}|{size[0]}x{size[1]}".encode()
        ).hexdigest()[:24]
    except OSError:
        return None
    out = cache_dir / f"{key}.png"
    if out.is_file():
        return out
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
        with Image.open(src) as image:
            image = ImageOps.exif_transpose(image).convert("RGB")
            thumb = ImageOps.fit(image, (size[0] * 2, size[1] * 2), Image.Resampling.LANCZOS)
        tmp = out.with_suffix(".tmp")
        thumb.save(tmp, "PNG")
        tmp.replace(out)
        return out
    except (OSError, ValueError, Image.DecompressionBombError):
        return None


class CoverCache:
    """Creates CTkImage objects from thumbnails and keeps them alive."""

    def __init__(self, cache_dir: Path):
        self.cache_dir = Path(cache_dir)
        self._memory: dict[tuple[str, tuple[int, int]], object] = {}

    def get(self, source: str, size: tuple[int, int]):
        if not source:
            return None
        thumb = build_thumbnail(source, size, self.cache_dir)
        if thumb is None:
            return None
        key = (str(thumb), size)
        if key not in self._memory:
            import customtkinter as ctk  # imported lazily so the module is testable headless
            try:
                with Image.open(thumb) as image:
                    pil = image.copy()
            except (OSError, ValueError):
                return None
            self._memory[key] = ctk.CTkImage(light_image=pil, dark_image=pil, size=size)
        return self._memory[key]

    def clear(self) -> None:
        self._memory.clear()
