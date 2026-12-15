"""Draw the Rumpus app icons and TV top-shelf images.

Run from the repo root:  python tools/make_brand_art.py
Writes every PNG the iPhone and Apple TV asset catalogs expect, so the
art can be redrawn after a colour or wording change instead of edited by hand.
"""
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent / "ios"
PHONE_ICON = ROOT / "GameLabController/Assets.xcassets/AppIcon.appiconset/icon-1024.png"
TV = ROOT / "GameLabTV/Assets.xcassets/App Icon & Top Shelf Image.brandassets"

FONT = "/usr/share/fonts/opentype/inter/InterDisplay-Black.otf"
DEEP = (24, 10, 52)
PURPLE = (124, 77, 255)
PINK = (255, 61, 127)
YELLOW = (255, 197, 49)
CYAN = (34, 211, 238)
GREEN = (52, 211, 153)
CONFETTI = [PINK, YELLOW, CYAN, GREEN, (255, 255, 255)]


def gradient(size):
    """Diagonal deep-purple to magenta wash."""
    w, h = size
    img = Image.new("RGB", size)
    px = img.load()
    a, b, c = DEEP, (70, 22, 140), (150, 30, 120)
    for y in range(h):
        for x in range(w):
            t = (x / w * 0.45 + y / h * 0.55)
            if t < 0.6:
                k = t / 0.6
                col = tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))
            else:
                k = (t - 0.6) / 0.4
                col = tuple(int(b[i] + (c[i] - b[i]) * k) for i in range(3))
            px[x, y] = col
    return img.convert("RGBA")


def confetti(size, seed, count, scale, keep_clear=None):
    """Bright dots, dashes and squiggles; keep_clear is a box left empty."""
    rnd = random.Random(seed)
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    w, h = size
    for _ in range(count):
        x, y = rnd.uniform(0, w), rnd.uniform(0, h)
        if keep_clear and keep_clear[0] < x < keep_clear[2] and keep_clear[1] < y < keep_clear[3]:
            continue
        col = rnd.choice(CONFETTI) + (235,)
        r = rnd.uniform(0.6, 1.4) * scale
        kind = rnd.random()
        if kind < 0.45:
            d.ellipse([x - r, y - r, x + r, y + r], fill=col)
        elif kind < 0.8:
            ang = rnd.uniform(0, math.pi)
            dx, dy = math.cos(ang) * r * 2.2, math.sin(ang) * r * 2.2
            d.line([x - dx, y - dy, x + dx, y + dy], fill=col, width=max(2, int(r * 0.9)))
        else:
            pts = [(x + i * r * 0.9, y + math.sin(i * 1.4) * r * 0.9) for i in range(-3, 4)]
            d.line(pts, fill=col, width=max(2, int(r * 0.6)), joint="curve")
    return layer


def glow(size, center, radius, color, alpha=170):
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    cx, cy = center
    d.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill=color + (alpha,))
    return layer.filter(ImageFilter.GaussianBlur(radius * 0.45))


def letter(size, text, height, center, tilt=-6):
    """White heavy letters with a pink and yellow drop, tilted a little."""
    w, h = size
    font = ImageFont.truetype(FONT, int(height))
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    l, t, r, b = probe.textbbox((0, 0), text, font=font)
    tw, th = r - l, b - t
    pad = int(height * 0.4)
    canvas = Image.new("RGBA", (tw + pad * 2, th + pad * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(canvas)
    off = max(4, int(height * 0.06))
    origin = (pad - l, pad - t)
    d.text((origin[0] + off * 2, origin[1] + off * 2), text, font=font, fill=YELLOW + (255,))
    d.text((origin[0] + off, origin[1] + off), text, font=font, fill=PINK + (255,))
    d.text(origin, text, font=font, fill=(255, 255, 255, 255))
    canvas = canvas.rotate(tilt, resample=Image.BICUBIC, expand=True)
    shadow = canvas.split()[3].point(lambda a: int(a * 0.45))
    shade = Image.new("RGBA", canvas.size, (10, 0, 30, 0))
    shade.putalpha(shadow)
    shade = shade.filter(ImageFilter.GaussianBlur(height * 0.05))
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    x = int(center[0] - canvas.width / 2)
    y = int(center[1] - canvas.height / 2)
    out.alpha_composite(shade, (x + off, y + off * 2))
    out.alpha_composite(canvas, (x, y))
    return out


def phone_icon():
    s = (1024, 1024)
    img = gradient(s)
    img.alpha_composite(glow(s, (520, 470), 330, PURPLE, 150))
    img.alpha_composite(confetti(s, 7, 70, 18, keep_clear=(250, 200, 780, 820)))
    img.alpha_composite(letter(s, "R", 640, (500, 500)))
    img.convert("RGB").save(PHONE_ICON, optimize=True)


def tv_layers(name, size):
    w, h = size
    back = gradient(size)
    back.alpha_composite(confetti(size, 11, int(90 * w / 1280), w / 70))
    middle = glow(size, (w // 2, h // 2), int(h * 0.36), PURPLE, 190)
    middle.alpha_composite(glow(size, (int(w * 0.58), int(h * 0.42)), int(h * 0.2), PINK, 120))
    front = letter(size, "R", h * 0.62, (w // 2, h // 2))
    base = TV / f"App Icon - {name}.imagestack"
    for layer, im in (("Back", back.convert("RGB")), ("Middle", middle), ("Front", front)):
        folder = base / f"{layer}.imagestacklayer/Content.imageset"
        for scale in (1, 2):
            path = folder / f"AppIcon-{name}-{layer}-{scale}x.png"
            out = im if scale == 2 else im.resize((w // 2, h // 2), Image.LANCZOS)
            out.save(path, optimize=True)


def top_shelf(stem, size):
    w, h = size
    img = gradient(size)
    img.alpha_composite(confetti(size, 23, int(160 * w / 3840), h / 60,
                                 keep_clear=(w * 0.08, h * 0.15, w * 0.62, h * 0.85)))
    img.alpha_composite(glow(size, (int(w * 0.33), h // 2), int(h * 0.42), PURPLE, 150))
    img.alpha_composite(letter(size, "RUMPUS", h * 0.36, (int(w * 0.34), int(h * 0.42)), tilt=-3))
    font = ImageFont.truetype(FONT, int(h * 0.075))
    d = ImageDraw.Draw(img)
    tag = "TV PARTY GAMES"
    tl, _, tr, _ = d.textbbox((0, 0), tag, font=font)
    d.text((int(w * 0.34 - (tr - tl) / 2), int(h * 0.72)), tag, font=font, fill=(255, 255, 255, 220))
    folder = TV / f"{stem}.imageset"
    file_stem = stem.replace(" ", "")
    img2 = img.convert("RGB")
    img2.save(folder / f"{file_stem}-2x.png", optimize=True)
    img2.resize((w // 2, h // 2), Image.LANCZOS).save(folder / f"{file_stem}-1x.png", optimize=True)


if __name__ == "__main__":
    phone_icon()
    tv_layers("Small", (800, 480))
    tv_layers("Large", (2560, 1536))
    top_shelf("Top Shelf Image", (3840, 1440))
    top_shelf("Top Shelf Image Wide", (4640, 1440))
    print("done")
