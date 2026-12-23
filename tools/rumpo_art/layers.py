"""Render one pose of Rumpo as separate see-through layers, ready to be moved.

    python layers.py POSE OUT_DIR [SIZE] [SAMPLES]

A flat picture can't move. Here every part that moves gets a picture of its own
(body, eyes, eyelids, brows, hat, each arm with what it holds), all from the same
camera, so stacking them gives the pose back and each one can turn on its joint.
Parts that a layer passes behind are cut out of it, and parts in front are left
out, so there is always something underneath when a layer moves.

Writes OUT_DIR/POSE/<layer>.png and OUT_DIR/POSE/points.json, the joints in
picture coordinates. motion.py says how the parts move.
"""
import json
import math
import os
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector

import rumpo
import tvposes
from kit import camera, mat, render, reset, smooth

V = Vector
FACE = {"iris", "pup", "hl"}
SPECS = {"lens", "frame", "temple", "br", "bridge", "strap"}


def kind(o):
    return o.name.split(".")[0]


def order(o):
    return int(o.name.split(".")[1]) if "." in o.name else 0


def new_objects(make):
    before = set(bpy.data.objects)
    make()
    return [o for o in bpy.data.objects if o not in before]


class Parts:
    """Everything the pose built, sorted into named groups."""

    def __init__(self, pose):
        seen = {}
        original = rumpo.base

        def base(**kw):
            seen["objects"] = new_objects(lambda: seen.update(out=original(**kw)))
            seen["kw"] = kw
            return seen["out"]

        rumpo.base = base
        try:
            make = tvposes.POSES.get(pose) or getattr(rumpo, "P_" + pose)
            everything = new_objects(lambda: seen.update(held=make()))
        finally:
            rumpo.base = original
        body = seen.get("objects", [])
        self.held = seen["held"] if isinstance(seen.get("held"), dict) else {}
        self.props = [o for o in everything if o not in body]
        self.groups = g = {k: [] for k in ("body", "face", "brows", "specs", "hat", "armL", "armR", "feet")}
        if not body:
            return
        left = seen["kw"].get("L")
        n = len(left.get("f", rumpo.FIST)) if left else 4
        arm_parts = {k: sorted((o for o in body if kind(o) == k), key=order) for k in ("arm", "hand", "f", "ft")}
        for k, found in arm_parts.items():
            cut = 1 if k in ("arm", "hand") else n
            g["armL"] += found[:cut]
            g["armR"] += found[cut:]
        arms = set(g["armL"] + g["armR"])
        for o in body:
            k = kind(o)
            high = o.matrix_world.translation.z > 2.3
            if o in arms:
                continue
            if k in FACE:
                g["face"].append(o)
            elif k == "brow":
                g["brows"].append(o)
            elif k in ("foot", "toe"):
                g["feet"].append(o)
            elif k in ("Cone", "pom", "brim", "crown") or (k == "Torus" and high):
                g["hat"].append(o)
            elif k in SPECS or k == "Torus":
                g["specs"].append(o)
            else:
                g["body"].append(o)
        self.eyes = [o for o in g["body"] if kind(o) == "eye"]

    def __getitem__(self, name):
        return self.groups[name]

    def take(self, *kinds, where=lambda o: True):
        return [o for o in self.props if kind(o) in kinds and where(o)]


def lids(eyes, closed):
    """Upper eyelids at a given angle: 1 is shut, .5 is half way."""
    out = []
    import bmesh
    for eye in eyes:
        r = eye.dimensions.x / 2
        bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=40, radius=1, location=eye.location)
        o = bpy.context.object
        o.name = "lid"
        b = bmesh.new()
        b.from_mesh(o.data)
        bmesh.ops.delete(b, geom=[v for v in b.verts if v.co.z < -.03], context="VERTS")
        b.to_mesh(o.data)
        b.free()
        o.data.materials.append(mat("lid", "#ee3a78", .6, sss=.1))
        smooth(o)
        o.scale = (r * 1.07, r * 1.0, r * 1.12)
        o.rotation_euler.x = math.radians(-78 * (1 - closed) + 66 * closed)
        out.append(o)
    return out


def project(p):
    s = bpy.context.scene
    q = world_to_camera_view(s, s.camera, V(p))
    return [round(q.x, 4), round(1 - q.y, 4)]


def shoot(path, show, cut, size, samples, opaque=False):
    if os.path.exists(path):
        return
    """Picture `show` alone, with whatever `cut` covers left out."""
    show, cut = set(show), set(cut)
    for o in bpy.data.objects:
        if o.type in ("LIGHT", "CAMERA"):
            continue
        o.hide_render = o not in show and o not in cut
        o.is_holdout = o in cut
        # What only cuts must not darken the layer: it moves away from there.
        o.visible_shadow = o.visible_diffuse = o.visible_glossy = o not in cut
        for m in o.modifiers:
            if m.type == "PARTICLE_SYSTEM":
                m.show_render = o in show      # bald is enough to cut with, and far quicker
    render(path, size, samples, transparent=not opaque)


def rumpo_layers(p, arms):
    """The layers every pose shares, back to front. `arms` says which go behind him."""
    solid = p["body"]
    out = []
    for side in ("armL", "armR"):
        if side in arms:
            out.append((side, p[side], []))
    out += [("body", p["body"], []), ("feet", p["feet"], solid)]
    out += [("face", p["face"], [o for o in solid]), ("brows", p["brows"], [])]
    out += [("specs", p["specs"], []), ("hat", p["hat"], [])]
    return [layer for layer in out if layer[1]]


JOINTS = {"foot": (0, -.3, .1), "shoulderL": (-.84, -.05, 1.22), "shoulderR": (.84, -.05, 1.22),
          "neck": (0, -.1, 2.45), "eyes": (0, -.8, 1.72)}


def build(pose):
    """Returns (layers, joints, camera key). A layer is (name, shown, cut out)."""
    p = Parts(pose)
    j = dict(JOINTS)
    solid = p.groups["body"]
    front = lambda side, extra=(): (side, p[side] + list(extra), solid)
    if pose in tvposes.POSES:
        held, ahead = p.held, tvposes.FRONT[pose]
        for name in ("armL", "armR", "hat"):
            p.groups[name] = p.groups[name] + held.get(name, [])
        alone = [(n, o, []) for n, o in held.items() if n not in p.groups]
        L = rumpo_layers(p, [a for a in ("armL", "armR") if a not in ahead])
        arms = [front(a) for a in ahead]
        if pose == "bomb":
            both = p["armL"] + p["armR"]
            L += arms + [("bomb", held["bomb"], both), ("spark", held["spark"], [])]
        elif pose == "boat":
            L += [n for n in alone if n[0] == "boat"] + arms + [n for n in alone if n[0] != "boat"]
        else:
            L += alone + arms
        j.update(tvposes.JOINTS.get(pose, {}))
    elif pose == "hero":
        L = rumpo_layers(p, ("armL", "armR"))
    elif pose == "headsUp":
        L = rumpo_layers(p, ())
        L += [front("armR"), front("armL", p.props)]
        j["phone"] = (.06, -1.0, 2.42)
    elif pose == "guessSong":
        L = rumpo_layers(p, ()) + [front("armR"), front("armL", p.take("mic", "ring", "mh"))]
        notes = [o for o in p.props if kind(o) in ("n", "st", "fl")]
        for i in range(3):
            L.append((f"note{i + 1}", sorted(notes, key=lambda o: (kind(o), order(o)))[i::3], []))
        j.update(note1=(1.25, -.6, 2.3), note2=(-1.35, -.5, 2.2), note3=(1.62, -.5, 1.7))
    elif pose == "truthOrDare":
        L = rumpo_layers(p, ("armL",)) + [front("armR"), ("bottle", p.take("bot", "cap", "lab"), [])]
        j["bottle"] = (0, -1.35, .16)
    elif pose == "wouldYouRather":
        L = rumpo_layers(p, ("armL", "armR"))
        L = [(n, s + (p.take("blue") if n == "armL" else p.take("yel") if n == "armR" else []), c) for n, s, c in L]
    elif pose == "spy":
        L = rumpo_layers(p, ()) + [front("armR"), front("armL", p.props)]
        j["glass"] = (-1.12, -1.22, 1.92)
    elif pose == "mafia":
        L = rumpo_layers(p, ("armL",)) + [("scarf", p.take("scarf", "tail"), []), front("armR")]
    elif pose == "hotPotato":
        L = rumpo_layers(p, ())
        L += [("flames", p.take("fl"), []), ("armL", p["armL"], solid), ("armR", p["armR"], solid),
              ("potato", p.take("pot", "eye2"), p["armL"] + p["armR"])]
        drops = p.take("sw", "swb")
        for i, near in enumerate((-1.18, 1.15, -1.35)):
            L.append((f"drop{i + 1}", [o for o in drops if abs(centre(o).x - near) < .06], []))
        j.update(potato=(0, -1.42, .42), flames=(0, -1.42, .6))
    elif pose == "pointAt":
        L = rumpo_layers(p, ("armL",)) + [front("armR")]
    elif pose == "roadTrip":
        wheel = set(p.take("Torus"))
        car = [o for o in p.props if o not in wheel]
        L = rumpo_layers(p, ("armR",)) + [("car", car, []), ("armL", p["armL"] + list(wheel), solid)]
        j["car"] = (0, -.35, -.4)
    elif pose == "tv":
        ant = p.take("ant", "at")
        eyes, conf = p.take("e", "p", "h"), p.take("cf")
        left = lambda o: centre(o).x < 0
        L = [("antL", [o for o in ant if left(o)], []), ("antR", [o for o in ant if not left(o)], []),
             ("body", [o for o in p.props if o not in ant + eyes + conf], []), ("eyes", eyes, []),
             ("confettiA", conf[::2], []), ("confettiB", conf[1::2], [])]
        j = {"foot": (0, 0, .02), "antL": (-.05, 0, 2.2), "antR": (.05, 0, 2.2), "eyes": (-.22, -.62, 1.46)}
    elif pose == "lights":
        L = [("body", p.props, [])]
        j = {"foot": (0, 0, 0)}
    elif pose == "rush":
        hand = p.take("hand")
        lines = p.take("sp")
        L = [("lines", lines, []), ("body", [o for o in p.props if o not in hand + lines + p.take("pin")], []),
             ("hand", hand, []), ("pin", p.take("pin"), [])]
        j = {"foot": (0, 0, 0), "pin": (0, -.41, 1.25)}
    elif pose == "twenty48":
        tiles = [o for o in p.props if kind(o) in ("t", "tx")]
        near = lambda z: [o for o in tiles if abs(o.matrix_world.translation.z - z) < .3]
        low = near(.55)
        L = [("right", [o for o in low if o.matrix_world.translation.x > 0], []),
             ("left", [o for o in low if o.matrix_world.translation.x < 0], []), ("top", near(1.72), [])]
        j = {"foot": (0, 0, 0), "left": (-.55, 0, .02), "right": (.62, 0, .02), "top": (.02, 0, 1.18)}
    return p, L, j


def centre(o):
    c = sum((o.matrix_world @ V(b) for b in o.bound_box), V()) / 8
    return c


def main(pose, out, size=800, samples=28):
    out = os.path.join(out, pose)
    os.makedirs(out, exist_ok=True)
    reset()
    p, layers, joints = build(pose)
    rumpo.lights()
    if pose == "hero":
        camera((0, -10.5, 1.9), (0, 0, 1.95), 58)
        res = (size, int(size * 1.12))
    else:
        camera(*{**rumpo.CAMS, **tvposes.CAMS}.get(pose, rumpo.CAMS["default"]))
        res = (size, size if pose != "roadTrip" else int(size * .8))
    bpy.context.scene.render.resolution_x, bpy.context.scene.render.resolution_y = res
    bpy.context.view_layer.update()
    points = {k: project(v) for k, v in joints.items()}
    json.dump({"size": res, "points": points, "layers": [n for n, _, _ in layers]},
              open(os.path.join(out, "points.json"), "w"), indent=1)
    for name, show, cut in layers:
        shoot(os.path.join(out, name + ".png"), show, cut, res, samples)
    if p["face"]:
        for name, amount in (("lidHalf", .55), ("lidShut", 1)):
            made = lids(p.eyes, amount)
            shoot(os.path.join(out, name + ".png"), made, [o for o in p["body"] if o not in p.eyes], res, samples)
            for o in made:
                bpy.data.objects.remove(o)
    if pose == "lights":
        buttons = sorted(p.take("bt"), key=order)
        for i, o in enumerate(buttons):
            shader = next(n for n in o.data.materials[0].node_tree.nodes if n.type == "BSDF_PRINCIPLED")
            shader.inputs["Emission Strength"].default_value = 1.7
            shoot(os.path.join(out, f"lit{i + 1}.png"), [o], [], res, samples)
            shader.inputs["Emission Strength"].default_value = .1
    if pose == "truthOrDare":
        spin = p.take("bot", "cap", "lab")
        rest = {o: o.matrix_world.copy() for o in spin}
        at = Matrix.Translation(V(JOINTS_BOTTLE))
        for i in range(24):
            turn = at @ Matrix.Rotation(-2 * math.pi * i / 24, 4, "Z") @ at.inverted()
            for o in spin:
                o.matrix_world = turn @ rest[o]
            shoot(os.path.join(out, f"spin{i:02d}.png"), spin, [], (size // 2, size // 2), samples)


JOINTS_BOTTLE = (0, -1.35, .16)

if __name__ == "__main__":
    a = sys.argv
    main(a[1], a[2], *(int(x) for x in a[3:5]))
