"""Generate the generic mystery-product images (app/assets/mystery/{booster,box}_{1,2,3}.jpg).

Deterministic Pillow art: a dark gradient, a big question mark and a few sparkles; one palette per image. Not a real
product picture. Replace the files with your own JPEGs any time (same names). Run: python scripts/make_mystery_images.py"""
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent.parent / "app" / "assets" / "mystery"
SIZE = (1000, 1000)
PALETTES = [((24, 20, 64), (120, 60, 200)), ((10, 50, 70), (30, 170, 160)), ((70, 20, 40), (230, 120, 60))]
FONTS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"]


def font(size: int):
    for f in FONTS:
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def gradient(a, b) -> Image.Image:
    im = Image.new("RGB", SIZE)
    px = ImageDraw.Draw(im)
    for y in range(SIZE[1]):
        t = y / (SIZE[1] - 1)
        px.line([(0, y), (SIZE[0], y)], fill=tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3)))
    return im


def sparkle(d: ImageDraw.ImageDraw, x: int, y: int, r: int) -> None:
    d.polygon([(x, y - r), (x + r // 4, y - r // 4), (x + r, y), (x + r // 4, y + r // 4), (x, y + r), (x - r // 4, y + r // 4), (x - r, y), (x - r // 4, y - r // 4)], fill=(255, 245, 200))


def make(kind: str, n: int) -> Image.Image:
    rng = random.Random(f"{kind}{n}")
    im = gradient(*PALETTES[n - 1])
    d = ImageDraw.Draw(im)
    if kind == "booster":
        d.rounded_rectangle((280, 120, 720, 880), 28, fill=(245, 245, 250), outline=(255, 255, 255), width=6)
        for y in (120, 880):
            d.polygon([(280, y), (720, y), (700, y + (30 if y == 120 else -30)), (300, y + (30 if y == 120 else -30))], fill=(200, 200, 215))
    else:
        d.rounded_rectangle((170, 260, 830, 800), 34, fill=(245, 245, 250), outline=(255, 255, 255), width=6)
        d.rectangle((170, 260, 830, 340), fill=(215, 215, 228))
    q = font(520 if kind == "booster" else 420)
    d.text((500, 500 if kind == "booster" else 560), "?", font=q, fill=PALETTES[n - 1][0], anchor="mm")
    t = font(64)
    d.text((500, 930), f"MYSTERY {kind.upper()}", font=t, fill=(255, 255, 255), anchor="mm")
    for _ in range(14):
        sparkle(d, rng.randrange(60, 940), rng.randrange(40, 900), rng.randrange(14, 40))
    return im


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for kind in ("booster", "box"):
        for n in (1, 2, 3):
            make(kind, n).save(OUT / f"{kind}_{n}.jpg", "JPEG", quality=85, optimize=True)
    print("wrote", len(list(OUT.glob("*.jpg"))), "images to", OUT)
