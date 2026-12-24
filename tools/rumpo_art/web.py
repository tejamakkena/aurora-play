"""Make the browser controller's Rumpos from the app's own sheets.

    python web.py            (needs Pillow and numpy)

The apps move Rumpo piece by piece. A browser gets the same movement already
drawn: one small looping picture per pose, plus the moment he holds when a
player has Reduce Motion on. Reads ios/Shared/Rumpo, writes static/play/rumpo.
Run it again after motion.py.
"""
import json
import math
import pathlib
import sys

import numpy as np
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parents[2]
RIGS = ROOT / "ios/Shared/Rumpo/rumpo-rigs.json"
SHEETS = ROOT / "ios/Shared/Rumpo/Rumpo.xcassets"
OUT = ROOT / "static/play/rumpo"

POSES = ["quiz", "cards", "dice", "crown", "loot", "paint", "chips", "gavel", "bomb", "boat",
         "balls", "mafia", "spy", "headsUp", "wouldYouRather", "pointAt", "hotPotato",
         "guessSong", "truthOrDare", "roadTrip", "tv"]
WIDTH = 220          # drawn at up to 120 points
SAMPLES = 30         # movement samples a second in the rigs
FPS = 10


def sheet(name):
    folder = SHEETS / f"rumpo-{name}.imageset"
    return Image.open(next(folder.glob("rumpo-*.*"))).convert("RGBA")


def pick(values, i, rest):
    return values[min(i, len(values) - 1)] if values else rest


def matrix(node, i, w, h):
    """The node's own move: scale, turn, shift, all about its joint."""
    t = node["tracks"]
    jx, jy = node["joint"][0] * w, node["joint"][1] * h
    a = math.radians(pick(t.get("r"), i, 0))
    sx, sy = pick(t.get("sx"), i, 1), pick(t.get("sy"), i, 1)
    dx, dy = pick(t.get("x"), i, 0) * w, pick(t.get("y"), i, 0) * w
    turn = np.array([[math.cos(a) * sx, -math.sin(a) * sy, 0], [math.sin(a) * sx, math.cos(a) * sy, 0], [0, 0, 1]])
    to = np.array([[1, 0, jx + dx], [0, 1, jy + dy], [0, 0, 1]], float)
    back = np.array([[1, 0, -jx], [0, 1, -jy], [0, 0, 1]], float)
    return to @ turn @ back


def crop(picture, place):
    if not place:
        return picture
    x, y, w, h = place
    return picture.crop((round(x * picture.width), round(y * picture.height),
                         round((x + w) * picture.width), round((y + h) * picture.height)))


def draw(rig, pictures, name, i, width):
    w, h = width, round(width / rig["aspect"])
    frame = Image.new("RGBA", (w, h))
    held, faded = [], []
    for node in rig["nodes"]:
        parent = node.get("parent")
        m = matrix(node, i, w, h)
        alpha = pick(node["tracks"].get("a"), i, 1)
        if parent is not None:
            m, alpha = held[parent] @ m, alpha * faded[parent]
        held.append(m)
        faded.append(alpha)
        rect = node.get("rect")
        if not rect or alpha <= 0.01:
            continue
        place = node.get("uv")
        if node.get("frames"):
            place = node["frames"][pick(node["tracks"].get("f"), i, 0)]
        piece = crop(pictures[node.get("image") or "rumpo-" + name], place)
        # Picture pixels to canvas, then the node's move.
        fit = np.array([[rect[2] * w / piece.width, 0, rect[0] * w],
                        [0, rect[3] * h / piece.height, rect[1] * h], [0, 0, 1]], float)
        back = np.linalg.inv(m @ fit)
        layer = piece.convert("RGBa").transform(
            (w, h), Image.AFFINE, tuple(back[:2].flatten()), Image.BICUBIC).convert("RGBA")
        if alpha < 0.99:
            layer.putalpha(layer.getchannel("A").point(lambda v: int(v * alpha)))
        frame.alpha_composite(layer)
    return frame


def make(name, rig):
    names = {n.get("image") or "rumpo-" + name for n in rig["nodes"]}
    pictures = {n: sheet(n.removeprefix("rumpo-")) for n in names}
    count = round(rig["loop"] * FPS)
    # Drawn at double size and shrunk, for clean edges.
    shots = []
    for k in range(count):
        i = round(k * SAMPLES / FPS)
        shot = draw(rig, pictures, name, i, WIDTH * 2)
        shots.append(shot.resize((WIDTH, round(WIDTH / rig["aspect"])), Image.LANCZOS))
    still = draw(rig, pictures, name, rig["still"], WIDTH * 2).resize(shots[0].size, Image.LANCZOS)
    still.save(OUT / f"{name}-still.webp", quality=82, method=6)
    shots[0].save(OUT / f"{name}.webp", save_all=True, append_images=shots[1:], loop=0,
                  duration=round(1000 / FPS), quality=50, method=4, minimize_size=False)
    print(name, count, (OUT / f"{name}.webp").stat().st_size // 1024, "KB")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    rigs = json.loads(RIGS.read_text())
    for pose in sys.argv[1:] or POSES:
        make(pose, rigs[pose])
