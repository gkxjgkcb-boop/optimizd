"""Regenerate assets/icon.ico and assets/icon.png (requires Pillow)."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent.parent / "assets"
FONT_CANDIDATES = ["arialbd.ttf", "segoeuib.ttf", "DejaVuSans-Bold.ttf",
                   "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]


def load_font(size: int):
    for name in FONT_CANDIDATES:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def render(size: int = 512) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    top, bottom = (139, 92, 246), (86, 48, 190)
    gradient = Image.new("RGBA", (size, size))
    draw = ImageDraw.Draw(gradient)
    for y in range(size):
        t = y / (size - 1)
        draw.line([(0, y), (size, y)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)) + (255,))
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size - 1, size - 1], radius=int(size * 0.24), fill=255)
    img.paste(gradient, (0, 0), mask)
    d = ImageDraw.Draw(img)
    f = load_font(int(size * 0.66))
    box = d.textbbox((0, 0), "S", font=f)
    d.text(((size - (box[2] - box[0])) / 2 - box[0], (size - (box[3] - box[1])) / 2 - box[1] - size * 0.01),
           "S", font=f, fill=(255, 255, 255, 255))
    return img


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    base = render()
    base.save(OUT / "icon.png")
    base.save(OUT / "icon.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
    print("written", OUT)
