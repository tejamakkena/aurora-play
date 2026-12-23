"""How every picture of Rumpo moves, and the packer that turns layers into app files.

    python motion.py LAYERS_DIR SCENE_DIR          writes the app's pictures and rigs

A rig is a stack of nodes. A node has a picture, a joint to turn on, a parent it
rides on, and tracks. A track is a list of [time, value] keys over one loop, eased
between keys, and the last key always meets the first. The app hands the finished
tracks to Core Animation, so nothing runs on the main thread while he moves.

Tracks: r (degrees, clockwise), sx, sy (scale), x, y (share of the canvas width,
y down), a (opacity), f (frame of a strip, held between keys).
"""
import copy
import json
import math
import pathlib
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = pathlib.Path(__file__).resolve().parents[2]
ART = ROOT / "ios/Shared/Rumpo"
CELL = 480   # canvas width of a card rig, in pixels


# --- Tracks ---------------------------------------------------------------

def sway(amount, base=0.0, beats=1, phase=0.0):
    """Side to side and back, `beats` times a loop."""
    keys = []
    n = beats * 2
    for i in range(n + 1):
        keys.append([i / n, base + (amount if i % 2 else -amount)])
    return shift(keys, phase)


def shift(keys, phase):
    """Start the same loop `phase` of the way through."""
    if not phase:
        return keys
    ts = sorted({round((t - phase) % 1.0, 4) for t, _ in keys} | {0.0, 1.0})
    return [[t, round(value(keys, (t + phase) % 1.0), 5)] for t in ts]


def value(keys, t, linear=False):
    for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
        if t0 <= t <= t1:
            k = 0 if t1 == t0 else (t - t0) / (t1 - t0)
            if not linear:
                k = .5 - .5 * math.cos(math.pi * k)
            return v0 + (v1 - v0) * k
    return keys[-1][1]


def blinks(at, length=.045):
    """Opacity keys for (half, shut) lids. Steps, not fades."""
    half, shut = [[0, 0]], [[0, 0]]
    e = .0005
    for t in at:
        a, b, c, d = t, t + length * .3, t + length * .75, t + length
        half += [[a, 0], [a + e, 1], [b, 1], [b + e, 0], [c, 0], [c + e, 1], [d, 1], [d + e, 0]]
        shut += [[b, 0], [b + e, 1], [c, 1], [c + e, 0]]
    return half + [[1, 0]], shut + [[1, 0]]


def breathe(amount=.018, beats=2):
    return {"sy": sway(amount, 1, beats), "sx": sway(-amount * .7, 1, beats)}


# --- Rigs ----------------------------------------------------------------

def character(loop, *, body=None, face=None, brows=None, hat=None, arms=None, arm_l=None, arm_r=None,
              blink=(.42,), back=(), front=(), under=(), over=(), hop=None, feet=True, specs=None):
    """A full Rumpo. `back` arms go behind him, `front` arms before him."""
    half, shut = blinks(blink)
    ride = lambda name, joint, tracks: {"n": name, "j": joint, "p": "him", "t": tracks or {}}
    arm = {"armL": ride("armL", "shoulderL", arm_l), "armR": ride("armR", "shoulderR", arm_r)}
    nodes = [{"n": "all", "j": "foot", "t": hop or {}}, {"n": "him", "j": "foot", "p": "all", "t": body or breathe()}]
    nodes += list(under)
    nodes += [arm[k] for k in back]
    nodes += [ride("body", "foot", {})]
    if feet:
        nodes += [{"n": "feet", "j": "foot", "p": "all", "t": {}}]
    nodes += [ride("face", "eyes", face), ride("lidHalf", "eyes", {"a": half}), ride("lidShut", "eyes", {"a": shut}),
              ride("brows", "eyes", brows), ride("specs", "eyes", specs), ride("hat", "neck", hat)]
    nodes += list(over)
    nodes += [arm[k] for k in front]
    return {"loop": loop, "nodes": nodes}


def rigs():
    r = {}
    look = lambda x, y, at=(.3, .4, .62, .7): {
        "x": [[0, 0], [at[0], 0], [at[1], x], [at[2], x], [at[3], 0], [1, 0]],
        "y": [[0, 0], [at[0], 0], [at[1], y], [at[2], y], [at[3], 0], [1, 0]]}
    lift = lambda up, a=.3, b=.4, c=.62, d=.72: {"y": [[0, 0], [a, 0], [b, -up], [c, -up], [d, 0], [1, 0]]}

    # The party: he bounces twice, throws his arms up, looks round, blinks.
    r["hero"] = character(
        4.8, blink=(.10, .56, .60, .90), back=("armL", "armR"),
        hop={"y": [[0, 0], [.02, 0], [.07, -.05], [.12, 0], [.14, 0], [.19, -.034], [.24, 0], [1, 0]]},
        body={"sy": [[0, .955], [.045, 1.05], [.07, 1.02], [.12, .94], [.16, 1.045], [.19, 1.015], [.24, .95],
                     [.30, 1.015], [.40, .99], [.52, 1.012], [.64, .99], [.76, 1.012], [.88, .992], [1, .955]],
              "sx": [[0, 1.035], [.045, .965], [.07, .99], [.12, 1.045], [.16, .97], [.19, .99], [.24, 1.035],
                     [.30, .99], [.40, 1.006], [.52, .992], [.64, 1.006], [.76, .992], [.88, 1.004], [1, 1.035]],
              "r": [[0, 0], [.30, 0], [.42, -2.6], [.56, 2.8], [.70, -2.2], [.84, 1.4], [1, 0]]},
        face=look(.012, -.004, (.34, .40, .56, .62)), brows=lift(.012, .32, .38, .58, .66),
        hat={"r": [[0, 0], [.07, -5], [.12, 6], [.19, -4], [.24, 5], [.32, -3], [.42, 3], [.56, -3.5], [.70, 3], [.84, -1.5], [1, 0]]},
        arm_l={"r": [[0, -6], [.07, 15], [.12, -4], [.19, 12], [.26, -2], [.36, 9], [.44, -3], [.52, 9], [.60, -3], [.68, 9], [.80, 0], [1, -6]]},
        arm_r={"r": [[0, 6], [.07, -15], [.12, 4], [.19, -12], [.26, 2], [.40, -4], [.60, 4], [.80, -3], [1, 6]]})

    r["headsUp"] = character(
        3.2, blink=(.08, .72), front=("armR", "armL"),
        body={**breathe(.022, 2), "r": sway(3.4)}, face={"x": sway(.010, 0, 2)},
        brows=lift(.012, .2, .28, .5, .6),
        arm_l={"r": [[0, 0], [.2, -4], [.32, 3.6], [.44, -3.6], [.56, 3.2], [.7, 0], [1, 0]],
               "y": [[0, 0], [.35, -.022], [.7, 0], [1, 0]]}, arm_r={"r": sway(3, 0, 2)})

    note = lambda name, drift, phase: {"n": name, "j": name, "p": "all", "t": {
        "y": [[0, .05], [1, -.09]],
        "x": sway(drift, 0, 2), "r": sway(9, 0, 2), "a": [[0, 0], [.18, 1], [.72, 1], [1, 0]]},
        "phase": phase, "linear": ["y"]}
    r["guessSong"] = character(
        2.4, blink=(.3,), front=("armR", "armL"),
        body={"sy": sway(.034, 1, 4), "sx": sway(-.024, 1, 4), "r": sway(5, 0, 2)},
        hat={"r": sway(6, 0, 2, .1)}, face={"x": sway(.006, 0, 1)},
        arm_l={"r": sway(3.2, 0, 2, .12)}, arm_r={"r": sway(6, 0, 4)},
        over=[note("note1", .014, 0), note("note2", -.014, .38), note("note3", .012, .7)])

    r["truthOrDare"] = character(
        3.6, blink=(.05, .86), back=("armL",), front=("armR",),
        body={**breathe(.014, 2), "r": [[0, -1.5], [.5, 2], [1, -1.5]]},
        face={"x": [[0, -.004], [.12, .010], [.24, -.010], [.36, .010], [.5, -.008], [.7, .006], [1, -.004]],
              "y": [[0, .004], [.7, .005], [.8, -.003], [1, .004]]},
        brows={"y": [[0, 0], [.66, 0], [.72, -.014], [.78, 0], [.84, -.014], [.9, 0], [1, 0]]},
        hat={"r": sway(2.5)}, arm_l={"r": [[0, 0], [.06, 12], [.2, -2], [.6, 2], [1, 0]]}, arm_r={"r": sway(3, 0, 2)})
    r["truthOrDare"]["nodes"].append({"n": "spin", "j": "bottle", "p": "all", "strip": 24, "t": {
        "f": [[0, 0], [.70, 72], [1, 72]]}, "ease_out": ["f"]})

    r["wouldYouRather"] = character(
        3.2, blink=(.22, .72), back=("armL", "armR"),
        body={**breathe(.02, 2), "r": sway(5)},
        face={"x": [[0, -.004], [.1, -.004], [.35, .036], [.6, .036], [.85, -.004], [1, -.004]]},
        brows=lift(.010, .3, .4, .55, .7), hat={"r": sway(7, 0, 1, .08)},
        arm_l={"r": [[0, 14], [.5, -14], [1, 14]]}, arm_r={"r": [[0, 14], [.5, -14], [1, 14]]})

    r["spy"] = character(
        3.6, blink=(), front=("armR", "armL"),
        body={**breathe(.012, 2), "r": [[0, -4], [.35, 5], [.65, 5], [1, -4]]},
        specs={"y": [[0, 0], [.42, 0], [.5, .016], [.62, .016], [.7, 0], [1, 0]]},
        brows={"y": [[0, 0], [.42, 0], [.5, -.014], [.62, -.014], [.7, 0], [1, 0]]},
        hat={"r": [[0, 0], [.42, 0], [.5, -4], [.62, -4], [.7, 0], [1, 0]]},
        arm_l={"r": [[0, -5], [.35, 7], [.65, 5], [1, -5]], "x": [[0, -.015], [.4, .05], [.65, .05], [1, -.015]],
               "y": [[0, 0], [.4, -.02], [.65, -.015], [1, 0]]}, arm_r={"r": sway(3, 0, 2)})

    r["mafia"] = character(
        3.8, blink=(.50,), back=("armL",), front=("armR",),
        body={**breathe(.018, 2), "r": sway(3)},
        face={"x": [[0, 0], [.14, 0], [.18, -.040], [.40, -.040], [.44, 0], [1, 0]]},
        hat={"r": [[0, 0], [.6, 0], [.68, 5], [.8, 5], [.88, 0], [1, 0]]},
        arm_l={"r": [[0, 0], [.08, 16], [.16, -6], [.24, 16], [.32, -6], [.40, 14], [.5, 0], [1, 0]]},
        arm_r={"r": [[0, 0], [.55, 0], [.62, -7], [.7, 3], [.78, -7], [.86, 0], [1, 0]]},
        over=[{"n": "scarf", "j": "foot", "p": "him", "t": {"sx": sway(.008, 1, 2)}}])

    drop = lambda n, phase: {"n": n, "j": "eyes", "p": "all", "phase": phase, "linear": ["y"], "t": {
        "y": [[0, -.03], [1, .11]], "a": [[0, 0], [.2, 1], [.7, 1], [1, 0]]}}
    toss = [[0, 0], [.10, .012], [.24, -.085], [.38, .010], [.44, 0], [.54, .010], [.67, -.06], [.80, .008], [.88, 0], [1, 0]]
    r["hotPotato"] = character(
        2.4, blink=(.92,), front=(),
        body={"sy": sway(.02, 1, 4), "sx": sway(-.014, 1, 4), "r": [[0, -1.6], [.25, 1.6], [.5, -1.6], [.75, 1.6], [1, -1.6]]},
        face={"y": [[0, 0], [.10, .003], [.24, -.03], [.38, .003], [.54, .003], [.67, -.02], [.80, .003], [1, 0]]},
        brows={"y": sway(.006, 0, 2)}, hat={"r": sway(5, 0, 2)},
        over=[{"n": "potato", "j": "potato", "p": "all", "t": {"y": toss, "r": [[0, 0], [.10, 0], [.38, 16], [.54, 16], [.80, 0], [1, 0]]}},
              {"n": "flames", "j": "flames", "p": "potato", "t": {"sy": sway(.18, 1.05, 6), "sx": sway(.06, 1, 4), "r": sway(3, 0, 5)}},
              {"n": "armL", "j": "shoulderL", "p": "him", "t": {"r": [[0, 0], [.10, -1.5], [.2, 4], [.38, -1.5], [.54, -1.5], [.64, 3], [.8, -1.5], [1, 0]]}},
              {"n": "armR", "j": "shoulderR", "p": "him", "t": {"r": [[0, 0], [.10, 1.5], [.2, -4], [.38, 1.5], [.54, 1.5], [.64, -3], [.8, 1.5], [1, 0]]}},
              drop("drop1", 0), drop("drop2", .35), drop("drop3", .65)])

    r["pointAt"] = character(
        2.8, blink=(.62,), back=("armL",), front=("armR",),
        body={**breathe(.014, 2), "r": [[0, 0], [.06, 1.5], [.14, -4], [.24, -1], [.32, -4], [.44, 0], [1, 0]]},
        face={"x": [[0, 0], [.52, 0], [.58, .034], [.72, .034], [.78, 0], [1, 0]]}, brows=lift(.012, .08, .14, .36, .46),
        hat={"r": [[0, 0], [.14, 6], [.24, -2], [.32, 5], [.5, 0], [1, 0]]},
        arm_l={"x": [[0, .01], [.06, .035], [.14, -.03], [.24, .012], [.32, -.03], [.46, 0], [1, .01]],
               "r": [[0, 0], [.14, 3], [.24, -2], [.32, 3], [.46, 0], [.75, -3], [1, 0]]}, arm_r={"r": sway(3, 0, 2)})

    bumps = {"y": [[0, 0], [.06, -.012], [.12, .003], [.3, 0], [.36, -.018], [.43, .004], [.6, 0], [.66, -.010], [.72, 0], [1, 0]],
             "r": sway(1.1, 0, 2)}
    r["roadTrip"] = character(
        2.8, blink=(.2, .8), back=("armR",), feet=False, hop=bumps,
        body={**breathe(.022, 3), "r": sway(3.2, 0, 1)}, face={"x": sway(.012, 0, 1)}, hat={"r": sway(7, 0, 2)},
        arm_r={"r": sway(11, -2, 3)},
        over=[{"n": "car", "j": "car", "p": "all", "t": {}},
              {"n": "armL", "j": "shoulderL", "p": "him", "t": {"r": sway(3, 0, 2)}}])

    half = [[0, 1], [.44, 1], [.46, .08], [.485, .08], [.505, 1], [.90, 1], [.92, .08], [.945, .08], [.965, 1], [1, 1]]
    fall = lambda n, phase: {"n": n, "j": "eyes", "p": None, "phase": phase, "linear": ["y"], "t": {
        "y": [[0, -.10], [1, .20]], "x": sway(.012, 0, 2), "a": [[0, 0], [.15, 1], [.7, 1], [1, 0]]}}
    r["tv"] = {"loop": 3.2, "nodes": [
        {"n": "all", "j": "foot", "t": {"r": sway(2.2, 0, 2), "sy": sway(.02, 1, 4), "sx": sway(-.014, 1, 4)}},
        {"n": "antL", "j": "antL", "p": "all", "t": {"r": sway(7, 0, 4)}},
        {"n": "antR", "j": "antR", "p": "all", "t": {"r": sway(-7, 0, 4)}},
        {"n": "body", "j": "foot", "p": "all", "t": {}},
        {"n": "eyes", "j": "eyes", "p": "all", "t": {"sy": half, "x": [[0, 0], [.15, 0], [.2, .012], [.36, .012], [.4, 0], [.6, 0], [.65, -.012], [.82, -.012], [.87, 0], [1, 0]]}},
        fall("confettiA", 0), fall("confettiB", .5)]}

    lit = lambda i, on: {"n": f"lit{i}", "j": "foot", "p": "all", "t": {"a": flash(on)}}
    r["lights"] = {"loop": 3.2, "nodes": [
        {"n": "all", "j": "foot", "t": {"r": sway(1.6), "sy": sway(.012, 1, 4)}}, {"n": "body", "j": "foot", "p": "all", "t": {}},
        lit(1, (.0, .5)), lit(2, (.375, .75)), lit(3, (.25, .875)), lit(4, (.125, .625))]}

    r["rush"] = {"loop": 2.4, "nodes": [
        {"n": "lines", "j": "pin", "t": {"x": sway(.03, -.01, 3), "a": [[0, .2], [.17, 1], [.33, .2], [.5, 1], [.67, .2], [.83, 1], [1, .2]]}},
        {"n": "all", "j": "foot", "t": {"r": [[0, 0], [.72, 0], [.76, -5], [.80, 5], [.84, -4], [.88, 4], [.93, 0], [1, 0]], "sy": sway(.012, 1, 4)}},
        {"n": "body", "j": "foot", "p": "all", "t": {}},
        {"n": "hand", "j": "pin", "p": "all", "t": {"r": [[0, 0], [1, 360]]}, "linear": ["r"]},
        {"n": "pin", "j": "pin", "p": "all", "t": {}}]}

    squash = lambda at: ({"sy": [[0, 1], [at, 1], [at + .05, .88], [at + .13, 1.05], [at + .2, 1], [1, 1]],
                          "sx": [[0, 1], [at, 1], [at + .05, 1.07], [at + .13, .97], [at + .2, 1], [1, 1]]})
    r["twenty48"] = {"loop": 2.6, "nodes": [
        {"n": "all", "j": "foot", "t": {"r": sway(1.2)}},
        {"n": "left", "j": "left", "p": "all", "t": squash(.40)}, {"n": "right", "j": "right", "p": "all", "t": squash(.42)},
        {"n": "top", "j": "top", "p": "all", "t": {
            "y": [[0, 0], [.10, .012], [.25, -.12], [.40, .018], [.5, -.012], [.58, 0], [1, 0]],
            "r": [[0, 0], [.10, 0], [.25, -14], [.40, 0], [1, 0]],
            "sy": [[0, 1], [.10, .92], [.18, 1.06], [.38, 1.02], [.43, .88], [.52, 1.05], [.6, 1], [1, 1]],
            "sx": [[0, 1], [.10, 1.05], [.18, .96], [.38, .99], [.43, 1.07], [.52, .97], [.6, 1], [1, 1]]}}]}
    # --- On the TV ---
    still = lambda n, joint, tracks, parent="all": {"n": n, "j": joint, "p": parent, "t": tracks}
    hold = lambda name, joint, tracks=None: {"n": name, "j": joint, "p": "him", "t": tracks or {}}

    r["quiz"] = character(
        2.8, blink=(.55,), back=("armR",), front=("armL",),
        body={"sy": [[0, 1], [.08, 1.03], [.16, .95], [.24, 1.02], [.34, 1], [.6, 1.015], [1, 1]],
              "sx": [[0, 1], [.08, .98], [.16, 1.035], [.24, .985], [.34, 1], [.6, .99], [1, 1]],
              "r": [[0, 0], [.08, 2], [.16, -4], [.34, 0], [.6, 3], [1, 0]]},
        face={"y": [[0, 0], [.2, 0], [.3, -.008], [.8, -.008], [1, 0]]}, brows=lift(.014, .18, .26, .6, .74), hat={"r": sway(5, 0, 2)},
        arm_l={"y": [[0, 0], [.08, -.03], [.16, .010], [.26, 0], [1, 0]], "r": [[0, 0], [.08, 4], [.16, 0], [1, 0]]},
        arm_r={"r": [[0, 0], [.16, 0], [.26, -14], [.36, 6], [.46, -12], [.58, 4], [.72, 0], [1, 0]]},
        over=[still("buzzer", "buzzer", {"sy": [[0, 1], [.13, 1], [.16, .88], [.24, 1.03], [.32, 1], [1, 1]]}),
              still("bulb", "bulb", {"a": [[0, .0], [.17, .0], [.20, 1], [.84, 1], [.94, 0], [1, 0]],
                                     "sx": [[0, .6], [.17, .6], [.25, 1.16], [.32, 1], [1, 1]],
                                     "sy": [[0, .6], [.17, .6], [.25, 1.16], [.32, 1], [1, 1]], "r": sway(5, 0, 3)})])

    r["cards"] = character(
        3.4, blink=(.48,), front=("armR", "armL"),
        body={**breathe(.016, 2), "r": [[0, -2], [.4, 4], [.7, 3], [1, -2]]},
        face={"x": [[0, 0], [.22, 0], [.28, .034], [.44, .034], [.55, 0], [1, 0]]},
        brows={"y": [[0, 0], [.24, 0], [.30, -.013], [.36, 0], [.42, -.013], [.48, 0], [1, 0]]}, hat={"r": sway(4)},
        arm_l={"r": [[0, 0], [.2, -5], [.45, 5], [.7, -2], [1, 0]], "y": [[0, 0], [.45, -.016], [1, 0]]}, arm_r={"r": sway(4, 0, 2)})

    r["dice"] = character(
        2.6, blink=(.8,), back=("armL", "armR"),
        body={**breathe(.022, 2), "r": [[0, 0], [.08, 2], [.2, -3], [.5, 2], [1, 0]]},
        face={"y": [[0, 0], [.08, .004], [.30, -.018], [.5, .004], [.65, 0], [1, 0]], "x": [[0, 0], [.3, .008], [.65, 0], [1, 0]]},
        brows=lift(.014, .08, .2, .4, .52), hat={"r": sway(5, 0, 1, .1)},
        arm_r={"r": [[0, 0], [.08, 7], [.18, -11], [.44, -3], [.52, 6], [.64, 0], [1, 0]]},
        over=[still("die", "die", {"y": [[0, 0], [.08, .020], [.30, -.20], [.52, .020], [.62, -.02], [.7, 0], [1, 0]],
                                   "r": [[0, 0], [.10, 0], [.50, 360], [1, 360]]})])

    r["crown"] = character(
        3.6, blink=(.18, .7), back=("armL",), front=("armR",),
        body={"sy": [[0, 1], [.25, 1.035], [.5, 1.02], [.75, .985], [1, 1]], "sx": [[0, 1], [.25, .98], [.5, .985], [.75, 1.01], [1, 1]], "r": sway(3)},
        face=look(.016, -.006), brows=lift(.012, .25, .35, .6, .7),
        hat={"r": [[0, 0], [.2, -6], [.4, 5], [.6, -5], [.8, 3], [1, 0]], "y": [[0, 0], [.42, 0], [.48, -.03], [.55, .003], [.6, 0], [1, 0]]},
        arm_l={"r": [[0, 0], [.12, 12], [.26, -5], [.40, 12], [.54, -5], [.68, 10], [.84, 0], [1, 0]]}, arm_r={"r": sway(3, 0, 2)})

    r["loot"] = character(
        3.0, blink=(.62,), front=("armR", "armL"),
        body={**breathe(.018, 3), "r": sway(4)}, face={"x": [[0, 0], [.2, 0], [.25, .036], [.45, .036], [.5, 0], [1, 0]]},
        hat={"r": sway(4, 0, 1, .1)}, brows=lift(.010, .2, .26, .44, .52),
        arm_l={"y": [[0, 0], [.12, -.03], [.24, .006], [.36, -.03], [.48, .006], [.56, 0], [1, 0]], "r": sway(5, 0, 2)}, arm_r={"r": sway(4, 0, 2)})

    r["paint"] = character(
        3.2, blink=(.44,), back=("armR",), front=("armL",),
        body={**breathe(.018, 2), "r": sway(4)}, face={"x": sway(.012, 0, 2), "y": sway(.006, 0, 4)}, hat={"r": sway(5, 0, 2)}, brows=lift(.012),
        arm_l={"x": [[0, 0], [.12, .05], [.25, .0], [.38, .05], [.5, .0], [.7, 0], [1, 0]], "y": [[0, 0], [.12, -.03], [.25, -.05], [.38, -.02], [.5, 0], [1, 0]],
               "r": [[0, 0], [.12, 12], [.25, -8], [.38, 12], [.5, -4], [.7, 0], [1, 0]]}, arm_r={"r": sway(5, 0, 1)})

    chip = lambda n, phase: {"n": n, "j": n, "p": "all", "phase": phase, "t": {
        "y": [[0, .03], [.4, -.10], [.8, .03], [1, .03]], "r": [[0, -10], [.4, 14], [.8, -10], [1, -10]], "sy": [[0, 1], [.2, .35], [.4, 1], [.6, .35], [.8, 1], [1, 1]]}}
    r["chips"] = character(
        2.4, blink=(.7,), back=("armL", "armR"),
        body={**breathe(.02, 2), "r": sway(4)}, face={"y": sway(.010, 0, 2), "x": sway(.006, 0, 1)}, hat={"r": sway(5, 0, 2)}, brows=lift(.012),
        arm_l={"r": sway(8, 0, 2)}, arm_r={"r": sway(6, 0, 2)}, over=[chip("chipA", 0), chip("chipB", .33), chip("chipC", .66)])

    r["gavel"] = character(
        2.6, blink=(.78,), back=("armR",), front=("armL",),
        body={"sy": [[0, 1], [.14, 1.03], [.22, .95], [.32, 1], [.40, 1.02], [.48, .96], [.6, 1], [1, 1]], "r": [[0, 0], [.14, 3], [.22, -5], [.32, 0], [.40, 2], [.48, -4], [.6, 0], [1, 0]]},
        hat={"r": [[0, 0], [.14, -4], [.24, 7], [.4, -3], [.5, 6], [.7, 0], [1, 0]]}, brows=lift(-.008, .14, .2, .5, .6),
        arm_l={"r": [[0, 0], [.14, 14], [.22, -16], [.32, -4], [.40, 10], [.48, -16], [.62, 0], [1, 0]], "y": [[0, 0], [.14, -.03], [.22, .03], [.40, -.02], [.48, .03], [.62, 0], [1, 0]]},
        arm_r={"r": sway(6, 0, 2)})

    r["bomb"] = character(
        2.0, blink=(.9,), front=(),
        body={"sy": sway(.016, 1, 5), "sx": sway(-.012, 1, 5), "r": sway(1.6, 0, 5)}, face={"y": sway(.006, 0, 1), "x": sway(.010, 0, 2)},
        brows={"y": sway(.007, 0, 3)}, hat={"r": sway(6, 0, 3)},
        over=[hold("armL", "shoulderL", {"r": sway(1.6, 0, 5)}), hold("armR", "shoulderR", {"r": sway(1.6, 0, 5)}),
              still("bomb", "bomb", {"r": sway(3, 0, 5), "sx": sway(.03, 1.01, 2), "sy": sway(.03, 1.01, 2)}),
              still("spark", "spark", {"r": [[0, 0], [1, 180]], "sx": sway(.28, 1, 7), "sy": sway(.28, 1, 7)}, "bomb")])
    r["bomb"]["nodes"][-1]["linear"] = ["r"]

    r["boat"] = character(
        3.6, blink=(.3, .8), back=("armR",), feet=False,
        hop={"y": sway(.016, 0, 1), "r": sway(3.4, 0, 1, .25)}, body={**breathe(.016, 2), "r": sway(3, 0, 1)}, hat={"r": sway(5, 0, 2)},
        face={"x": sway(.010, 0, 1)}, arm_r={"r": sway(10, 0, 3)},
        over=[still("boat", "boat", {}), hold("armL", "shoulderL", {"r": sway(4, 0, 1)})])
    r["boat"]["nodes"] += [{"n": "waveB", "j": "waveB", "t": {"x": sway(.035, 0, 1), "y": sway(.008, 0, 2)}},
                           {"n": "waveA", "j": "waveA", "t": {"x": sway(-.045, 0, 1), "y": sway(.010, 0, 2, .2)}}]

    ball = lambda n, up, phase: {"n": n, "j": n, "p": "all", "phase": phase, "t": {
        "y": [[0, 0], [.08, .016], [.30, -up], [.52, .016], [.6, 0], [1, 0]], "r": [[0, 0], [.08, 0], [.52, 20], [.6, 0], [1, 0]]}}
    r["balls"] = character(
        2.6, blink=(.66,), back=("armL", "armR"),
        body={**breathe(.022, 2), "r": sway(4)}, face={"x": sway(.012, 0, 1), "y": sway(.004, 0, 2)}, hat={"r": sway(5, 0, 2)}, brows=lift(.010),
        arm_l={"r": [[0, 0], [.08, -7], [.18, 9], [.5, -5], [.6, 0], [1, 0]]}, arm_r={"r": [[0, 0], [.42, 0], [.5, 7], [.6, -9], [.92, 5], [1, 0]]},
        over=[ball("ballA", .14, 0), ball("ballB", .14, .58), {"n": "ballC", "j": "ballC", "p": "all", "t": {"y": sway(.03, 0, 1), "r": sway(12, 0, 1)}}])
    return r


def flash(on, up=.02, hold=.10):
    keys = [[0, 0]]
    for t in on:
        if t == 0:
            keys = [[0, 1], [hold, 1], [hold + .04, 0]]
        else:
            keys += [[t, 0], [t + up, 1], [t + hold, 1], [t + hold + .04, 0]]
    if keys[0][1] == 1:
        return keys + [[.98, 0], [1, 1]]
    return keys + [[1, 0]]


# --- The party room -------------------------------------------------------

def lights_and_paper(canvas, room, count, paper_size, fall):
    import random
    r = random.Random(7)
    nodes = [{"n": "room", "j": None, "image": room, "t": {}}]
    for i in range(3):
        nodes.append({"n": f"glow{i}", "j": None, "t": {"a": shift([[0, .25], [.17, 1], [.34, .25], [.5, 1], [.67, .25], [.84, 1], [1, .25]], i / 9)}})
    for i in range(4):
        nodes.append({"n": f"balloon{i + 1}", "j": f"balloon{i + 1}", "t": {
            "y": shift(sway(.008, 0, 1), i * .23), "r": shift(sway(2.2, 0, 1), i * .31)}})
    paper = []
    for i in range(count):
        size = r.uniform(.016, .030) * paper_size
        paper.append({"n": f"paper{i % 5 + 1}", "at": [(i + r.uniform(.1, .9)) / count, 0], "size": size, "phase": round(r.random(), 3),
                      "linear": ["y"], "t": {
                          "y": [[0, -.06 * fall], [1, 1.02 * fall]],
                          # Clear at both ends, so the jump back to the top never shows.
                          "a": [[0, 0], [.05, 1], [.92, 1], [1, 0]],
                          "x": sway(r.uniform(.010, .026), 0, 2), "r": sway(r.uniform(15, 50), r.uniform(-40, 40), 2),
                          "sy": sway(1, 0, r.choice((3, 4, 5)))}})
    return nodes, paper


def party(hero):
    """The phone's opening scene: the room, lights, balloons, falling paper and Rumpo."""
    nodes, paper = lights_and_paper((1200, 1344), "rumpo-room", 18, 1, 1344 / 1200)
    nodes += paper[:12]
    nodes.append({"n": "shadow", "j": "foot", "t": {
        "sx": [[0, 1.04], [.07, .80], [.12, 1.05], [.19, .86], [.24, 1.03], [.32, 1], [1, 1.04]],
        "a": [[0, .9], [.07, .5], [.12, .9], [.19, .6], [.24, .9], [1, .9]]}})
    nodes += [dict(n, p=n.get("p")) for n in hero["nodes"]]
    nodes += paper[12:]
    return {"loop": hero["loop"], "nodes": nodes}


STAGE = (0, 160, 1920, 820)      # the part of the wide room behind the TV's game list


def stage():
    """The same party without him, for the TV: the focused game brings its own Rumpo."""
    nodes, paper = lights_and_paper((1920, 660), "rumpo-room-wide", 20, .55, 660 / 1920)
    return {"loop": 6.0, "nodes": nodes + paper}


def garland(sheet, rig, lift=70):
    """Only the room and its party lights, higher up, for behind the TV's game
    boards: nothing drifts across the board while people are reading it."""
    tall = STAGE[3] - STAGE[1]
    nodes = copy.deepcopy(rig["nodes"][:4])      # the room, then three strips of bulbs
    glows = nodes[1:]
    cuts = []
    for n in glows:
        x, y, w, h = n["uv"]
        cuts.append(sheet.crop((round(x * sheet.width), round(y * sheet.height),
                                round((x + w) * sheet.width), round((y + h) * sheet.height))))
    small = Image.new("RGBA", (max(c.width for c in cuts), sum(c.height + 2 for c in cuts)))
    y = 0
    for n, cut in zip(glows, cuts):
        small.paste(cut, (0, y))
        n["uv"] = [round(v, 5) for v in (0, y / small.height, cut.width / small.width, cut.height / small.height)]
        y += cut.height + 2
    for n in nodes:
        n["rect"][1] = round(n["rect"][1] - lift / tall, 5)
        n["joint"][1] = round(n["joint"][1] - lift / tall, 4)
    return small, dict(rig, nodes=nodes)


# --- Packing --------------------------------------------------------------

LINEAR = lambda k: k
EASE_OUT = lambda k: 1 - (1 - k) ** 3


def at_time(node, prop, t, rest):
    keys = node["t"].get(prop)
    if not keys:
        return rest
    t = (t + node.get("phase", 0)) % 1.0 if node.get("phase") else t
    if prop in node.get("ease_out", ()):
        for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
            if t0 <= t <= t1:
                return v0 + (v1 - v0) * EASE_OUT((t - t0) / (t1 - t0))
    return value(keys, t, linear=prop in node.get("linear", ()))


REST = {"r": 0, "sx": 1, "sy": 1, "x": 0, "y": 0, "a": 1, "f": 0}


def sampled(node, loop, zoom):
    """The node's tracks, thirty times a second."""
    n = max(2, round(loop * 30))
    out = {}
    for prop in node["t"]:
        vs = [at_time(node, prop, i / n, REST[prop]) for i in range(n + 1)]
        if prop in ("x", "y"):
            vs = [v * zoom for v in vs]
        if prop == "f":
            out[prop] = [int(v) % node["strip"] for v in vs]
        elif max(vs) - min(vs) > 1e-4 or abs(vs[0] - REST[prop]) > 1e-4:
            out[prop] = [round(v, 4) for v in vs]
    return out


def bounds(image):
    return image.getchannel("A").point(lambda a: 255 if a > 6 else 0).getbbox()


def shelf(pictures, width):
    """Pack (key, picture) pairs in rows. Returns the sheet and where each went."""
    spots, x, y, row = {}, 0, 0, 0
    for key, im in sorted(pictures, key=lambda p: -p[1].height):
        if x + im.width + 2 > width:
            x, y, row = 0, y + row + 2, 0
        spots[key] = (x, y, im.width, im.height)
        x, row = x + im.width + 2, max(row, im.height)
    sheet = Image.new("RGBA", (width, y + row))
    for key, im in pictures:
        sheet.paste(im, spots[key][:2])
    return sheet, spots


def soft_shadow(w):
    h = max(8, w // 6)
    im = Image.new("L", (w, h * 2), 0)
    ImageDraw.Draw(im).ellipse([w * .14, h * .55, w * .86, h * 1.45], fill=150)
    im = im.filter(ImageFilter.GaussianBlur(w * .035))
    return Image.merge("RGBA", [Image.new("L", im.size, v) for v in (30, 8, 84)] + [im])


def glow_strip(size, bulbs):
    im = Image.new("L", size, 0)
    for bx, by in bulbs:
        dot = Image.new("L", size, 0)
        x, y, d = bx * size[0], by * size[1], size[1] * .022
        ImageDraw.Draw(dot).ellipse([x - d, y - d, x + d, y + d], fill=210)
        im = ImageChops.lighter(im, dot)
    im = im.filter(ImageFilter.GaussianBlur(size[1] * .012))
    return Image.merge("RGBA", [Image.new("L", size, v) for v in (255, 214, 120)] + [im])


def pack(name, rig, folder, target, scene=None, wide=False):
    """One rig: its sheet, and its nodes in canvas shares."""
    info = json.loads((folder / "points.json").read_text())
    W, H = info["size"]
    load = lambda n: Image.open(folder / f"{n}.png").convert("RGBA")
    names = [n["n"] for n in rig["nodes"]]
    pics = {n: load(n) for n in names if (folder / f"{n}.png").exists()}
    if "spin" in names:
        strip = [Image.open(folder / f"spin{i:02d}.png").convert("RGBA").resize((W, H), Image.LANCZOS) for i in range(24)]
    points = {k: (x * W, y * H) for k, (x, y) in info["points"].items()}
    move = (0, 0)
    if scene:
        places = json.loads((scene / "points.json").read_text())
        room = places["roomWide" if wide else "room"]
        CW, CH = (1920, 1080) if wide else (1200, 1344)
        k = 1200 / W                          # the room is rendered 1200 across, Rumpo at W
        foot = points["foot"]
        move = (room["foot"][0] * CW - foot[0] * k, room["foot"][1] * CH - foot[1] * k)
        pics = {n: im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS) for n, im in pics.items()}
        points = {n: (x * k + move[0], y * k + move[1]) for n, (x, y) in points.items()}
        offset = {n: move for n in pics}
        for i in range(1, 5):
            b = f"balloon{i}"
            pics[b] = Image.open(scene / f"{b}.png").convert("RGBA")
            x, y = places["room"][b][0] * 1200, places["room"][b][1] * 1344
            offset[b] = ((1235 if x < 600 else 735), -110) if wide else (0, 0)
            points[b] = (x + offset[b][0], y + offset[b][1])
        for i in range(3):
            pics[f"glow{i}"] = glow_strip((CW, CH), room["bulbs"][i::3])
            offset[f"glow{i}"] = (0, 0)
        if not wide:
            pics["shadow"] = soft_shadow(620)
            offset["shadow"] = (points["foot"][0] - 310, points["foot"][1] - pics["shadow"].height / 2)
        box = STAGE if wide else (0, 0, CW, CH)
    else:
        offset = {n: (0, 0) for n in pics}
        boxes = [bounds(im) for im in pics.values()] + [bounds(im) for im in (strip if "spin" in names else ())]
        pad = W * .03
        box = (min(b[0] for b in boxes) - pad, min(b[1] for b in boxes) - pad,
               max(b[2] for b in boxes) + pad, max(b[3] for b in boxes) + pad)
        if name in ("twenty48", "dice"):
            box = (box[0], box[1] - W * .07, box[2], box[3])      # room to hop
        if name not in ("tv", "roadTrip", "boat"):
            side = max(box[2] - box[0], box[3] - box[1])
            cx = (box[0] + box[2]) / 2
            box = (cx - side / 2, box[3] - side, cx + side / 2, box[3])
    cw, ch = box[2] - box[0], box[3] - box[1]
    scale = target / max(cw, ch)
    pictures, rects = [], {}
    for n, im in pics.items():
        b = bounds(im)
        cut = im.crop(b)
        ox, oy = offset[n]
        size = (max(1, round(cut.width * scale)), max(1, round(cut.height * scale)))
        if n.startswith("glow"):
            size = (max(1, size[0] // 3), max(1, size[1] // 3))
        pictures.append((n, cut.resize(size, Image.LANCZOS)))
        rects[n] = [(b[0] + ox - box[0]) / cw, (b[1] + oy - box[1]) / ch, cut.width / cw, cut.height / ch]
    if "spin" in names:
        bs = [bounds(s) for s in strip]
        b = (min(x[0] for x in bs), min(x[1] for x in bs), max(x[2] for x in bs), max(x[3] for x in bs))
        for i, s in enumerate(strip):
            c = s.crop(b)
            pictures.append((f"spin{i}", c.resize((round(c.width * scale), round(c.height * scale)), Image.LANCZOS)))
        rects["spin"] = [(b[0] - box[0]) / cw, (b[1] - box[1]) / ch, (b[2] - b[0]) / cw, (b[3] - b[1]) / ch]
    if scene:
        for i in range(1, 6):
            pictures.append((f"paper{i}", Image.open(scene / f"paper{i}.png").convert("RGBA").crop(
                bounds(Image.open(scene / f"paper{i}.png").convert("RGBA"))).resize((44, 26), Image.LANCZOS)))
    width = min(2048, max([im.width for _, im in pictures] + [round(math.sqrt(sum(i.width * i.height for _, i in pictures)) * 1.12)]) + 2)
    sheet, spots = shelf(pictures, width)
    uv = lambda key: [round(v, 5) for v in (spots[key][0] / sheet.width, spots[key][1] / sheet.height,
                                             spots[key][2] / sheet.width, spots[key][3] / sheet.height)]
    nodes, index = [], {}
    zoom = (1 if scene else W / cw)
    for node in rig["nodes"]:
        n = node["n"]
        if n not in rects and n not in ("all", "him", "room") and "at" not in node:
            continue
        out = {}
        joint = node.get("j")
        if "at" in node:
            s = node["size"]
            out["joint"] = [round(node["at"][0], 4), 0]
            out["rect"] = [round(node["at"][0] - s / 2, 5), round(-s * .3 * cw / ch, 5), round(s, 5), round(s * .6 * cw / ch, 5)]
            out["uv"] = uv(n)
        else:
            x, y = points[joint] if joint else (box[0] + cw / 2, box[1] + ch / 2)
            out["joint"] = [round((x - box[0]) / cw, 4), round((y - box[1]) / ch, 4)]
            if n == "room":
                out["rect"], out["image"] = [0, 0, 1, 1], node["image"]
            elif n == "spin":
                out["rect"], out["frames"] = [round(v, 5) for v in rects[n]], [uv(f"spin{i}") for i in range(24)]
            elif n in rects:
                out["rect"], out["uv"] = [round(v, 5) for v in rects[n]], uv(n)
        if node.get("p"):
            out["parent"] = index[node["p"]]
        if n == "all":
            out["cheers"] = True
        out["tracks"] = sampled(node, rig["loop"], zoom)
        index[n] = len(nodes)
        nodes.append(out)
    shut = [nodes[index[k]]["tracks"].get("a") for k in ("lidHalf", "lidShut") if k in index]
    last = round(rig["loop"] * 30)
    still = next(i for i in (round(last * t) for t in (.3, .36, .48, 0)) if all(a[i] == 0 for a in shut if a))
    return sheet, {"loop": rig["loop"], "aspect": round(cw / ch, 4), "still": still, "nodes": nodes}


# --- Preview --------------------------------------------------------------

def compose(name, rig, sheets, t, width):
    """Draw one moment the way Core Animation will."""
    height = round(width / rig["aspect"])
    base = Image.new("RGBa", (width, height), (0, 0, 0, 0))
    world, alpha = [], []
    n = len(next(iter([v for nd in rig["nodes"] for v in nd["tracks"].values()])))
    i = min(n - 1, round(t * (n - 1)))
    for node in rig["nodes"]:
        tr = {k: node["tracks"][k][i] if k in node["tracks"] else REST[k] for k in REST}
        jx, jy = node["joint"][0] * width, node["joint"][1] * height
        c, s = math.cos(math.radians(tr["r"])), math.sin(math.radians(tr["r"]))
        a, b, d, e = c * tr["sx"], -s * tr["sy"], s * tr["sx"], c * tr["sy"]
        m = (a, b, jx + tr["x"] * width - a * jx - b * jy, d, e, jy + tr["y"] * width - d * jx - e * jy)
        o = tr["a"]
        if "parent" in node:
            p = world[node["parent"]]
            m = (p[0] * m[0] + p[1] * m[3], p[0] * m[1] + p[1] * m[4], p[0] * m[2] + p[1] * m[5] + p[2],
                 p[3] * m[0] + p[4] * m[3], p[3] * m[1] + p[4] * m[4], p[3] * m[2] + p[4] * m[5] + p[5])
            o *= alpha[node["parent"]]
        world.append(m)
        alpha.append(o)
        if "rect" not in node or o < .004:
            continue
        im = sheets[node.get("image", name)]
        uv = node["frames"][tr["f"]] if "frames" in node else node.get("uv", [0, 0, 1, 1])
        u = (uv[0] * im.width, uv[1] * im.height, uv[2] * im.width, uv[3] * im.height)
        x, y, w, h = node["rect"][0] * width, node["rect"][1] * height, node["rect"][2] * width, node["rect"][3] * height
        det = m[0] * m[4] - m[1] * m[3]
        if abs(det) < 1e-3:
            continue
        ia, ib, id_, ie = m[4] / det, -m[1] / det, -m[3] / det, m[0] / det
        ic, if_ = -(ia * m[2] + ib * m[5]), -(id_ * m[2] + ie * m[5])
        kx, ky = u[2] / w, u[3] / h
        part = sheets.setdefault((node.get("image", name), tuple(uv)),
                                 im.crop([round(v) for v in (u[0], u[1], u[0] + u[2], u[1] + u[3])]).convert("RGBa"))
        layer = part.transform((width, height), Image.AFFINE,
                               (ia * kx, ib * kx, (ic - x) * kx, id_ * ky, ie * ky, (if_ - y) * ky), Image.BICUBIC)
        if o < .996:
            layer = Image.merge("RGBa", [ch.point(lambda v, o=o: int(v * o)) for ch in layer.split()])
        keep = layer.split()[3].point(lambda v: 255 - v)
        base = Image.merge("RGBa", [ImageChops.add(l, ImageChops.multiply(b, keep)) for l, b in zip(layer.split(), base.split())])
    return base.convert("RGBA")


def write_catalog(sheets):
    INFO = {"author": "xcode", "version": 1}
    cat = ART / "Rumpo.xcassets"
    cat.mkdir(parents=True, exist_ok=True)
    (cat / "Contents.json").write_text(json.dumps({"info": INFO}, indent=2) + "\n")
    for name, im in sheets.items():
        folder = cat / f"{name}.imageset"
        folder.mkdir(exist_ok=True)
        file = f"{name}.jpg" if name.startswith("rumpo-room") else f"{name}.png"
        if file.endswith("jpg"):
            im.convert("RGB").save(folder / file, quality=88, optimize=True)
        else:
            im.save(folder / file, optimize=True)
        (folder / "Contents.json").write_text(json.dumps(
            {"images": [{"filename": file, "idiom": "universal"}], "info": INFO,
             "properties": {"compression-type": "lossy"}}, indent=2) + "\n")


def everything(layers, scene, only=None):
    out, sheets = {}, {}
    for name, rig in rigs().items():
        if only and name not in only:
            continue
        if not (layers / name / "points.json").exists():
            continue
        if name == "hero":
            sheets["rumpo-party"], out["party"] = pack(name, party(rig), layers / name, 1344, scene)
            sheets["rumpo-stage"], out["stage"] = pack(name, stage(), layers / name, 1920, scene, wide=True)
            sheets["rumpo-garland"], out["garland"] = garland(sheets["rumpo-stage"], out["stage"])
            sheets["rumpo-room"] = Image.open(scene / "room.png").convert("RGBA")
            sheets["rumpo-room-wide"] = Image.open(scene / "roomWide.png").convert("RGBA").crop(STAGE)
        else:
            sheets[f"rumpo-{name}"], out[name] = pack(name, rig, layers / name, CELL)
    return out, sheets


if __name__ == "__main__":
    layers, scene = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
    out, sheets = everything(layers, scene)
    write_catalog(sheets)
    (ART / "rumpo-rigs.json").write_text(json.dumps(out, separators=(",", ":")) + "\n")
    print({k: im.size for k, im in sheets.items()})
