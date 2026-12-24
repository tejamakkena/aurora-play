"""Render the party room that Rumpo stands in, without him.

    python scene.py OUT_DIR [SAMPLES]

Writes the tall room for the phone, the wide room for the TV, four balloons, a few
pieces of confetti, and where the light bulbs hang, so motion.py can move and
light them.
"""
import json
import math
import os
import sys

import bpy

from kit import backdrop, ball, camera, mat, render, reset, tube
from layers import new_objects, project, shoot
from rumpo import confetti, lights

BALLOONS = ((-2.15, 3.0, "#ffc433"), (-2.65, 2.2, "#24c4e4"), (2.25, 3.1, "#24c4e4"), (2.75, 2.2, "#ffc433"))
PAPER = ("#ffc433", "#ff3d7f", "#24c4e4", "#36d399", "#ffffff")


def string_lights(half, low, sag, n):
    glow, wire = mat("blb", "#ffe08a", .3, emit=6), mat("wr", "#2a1a4a", .6)
    at = [(-half + 2 * half * i / (n - 1), 1.0, low + sag - sag * math.sin(math.pi * i / (n - 1))) for i in range(n)]
    for p in at:
        ball("bulb", p, .085, glow)
    tube("wire", [(x, y, z + .1) for x, y, z in at], [.015] * n, wire)
    return at


def room(out, wide, samples):
    reset()
    lights()
    backdrop("#5a24c4")
    if wide:
        camera((0, -10.5, 1.9), (0, 0, 1.95), 40)
        res = (1920, 1080)
        bulbs = string_lights(5.6, 3.35, .75, 23)
        confetti(60, ((-4.6, 4.6), (-2.4, .6), (.01, .02)), seed=11)
    else:
        camera((0, -10.5, 1.9), (0, 0, 1.95), 58)
        res = (1200, 1344)
        bulbs = string_lights(4, 3.21, .72, 17)
        confetti(24, ((-2.6, 2.6), (-2.4, .5), (.01, .02)), seed=11)
    s = bpy.context.scene
    s.render.resolution_x, s.render.resolution_y = res
    bpy.context.view_layer.update()
    render(os.path.join(out, "roomWide.png" if wide else "room.png"), res, samples)
    points = {"bulbs": [project(p) for p in bulbs], "foot": project((0, -.3, .1)), "head": project((0, 0, 2.53))}
    if not wide:
        for i, (x, z, c) in enumerate(BALLOONS):
            made = new_objects(lambda: (
                ball("bal", (x, 1.6, z), (.46, .46, .56), mat("bal", c, .18, coat=1, sss=.2)),
                tube("str", [(x, 1.6, z - .55), (x + .1, 1.6, z - 1.2), (x - .05, 1.6, z - 2.0)], [.012] * 3,
                     mat("s", "#ffffff", .5))))
            points[f"balloon{i + 1}"] = project((x, 1.6, z - 2.0))
            shoot(os.path.join(out, f"balloon{i + 1}.png"), made, [], res, samples)
    return points


def paper(out):
    """Five pieces of confetti, seen flat. They tumble in motion.py."""
    from kit import rbox
    for i, c in enumerate(PAPER):
        reset()
        lights()
        o = rbox("cf", (0, 0, 1.3), (.9 if i % 2 else 1.5, .12, .8), mat("cf", c, .4, coat=.3), bev=.4, seg=4)
        camera((0, -9, 1.3), (0, 0, 1.3), 180)
        shoot(os.path.join(out, f"paper{i + 1}.png"), [o], [], (96, 96), 16)


if __name__ == "__main__":
    out = sys.argv[1]
    samples = int(sys.argv[2]) if len(sys.argv) > 2 else 48
    os.makedirs(out, exist_ok=True)
    paper(out)
    json.dump({"room": room(out, False, samples), "roomWide": room(out, True, samples)},
              open(os.path.join(out, "points.json"), "w"), indent=1)
