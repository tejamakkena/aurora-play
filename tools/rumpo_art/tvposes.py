"""Rumpo in the TV app's games. Same body and joints as rumpo.py, new things to hold.

Each pose returns {layer: objects} for what he holds, wears or stands by. A layer
named armL or armR rides on that arm; the others get their own joint in JOINTS.
"""
import math

import bpy
from mathutils import Matrix, Vector

import rumpo
from kit import ball, mat, rbox, smooth, tube
from rumpo import UPR

V = Vector
GOLD, CYAN, PINK, INK, WHITE, GREEN = "#ffc433", "#24c4e4", "#ff3d7f", "#22103f", "#ffffff", "#36d399"

# Arms: up beside him, out in front low, and held out to the side.
HOLD_L = dict(pts=[(-.86, -.05, 1.2), (-1.25, -.3, .95), (-1.30, -.75, 1.0), (-1.10, -1.05, 1.22)], hand=(-1.05, -1.12, 1.30))
HOLD_R = dict(pts=[(.86, -.05, 1.2), (1.25, -.3, .95), (1.30, -.75, 1.0), (1.10, -1.05, 1.22)], hand=(1.05, -1.12, 1.30))
TRAY_R = dict(pts=[(.86, -.05, 1.20), (1.22, -.2, 1.05), (1.48, -.35, 1.25), (1.52, -.42, 1.48)], hand=(1.53, -.45, 1.56),
              f=[(-.17, -.02, .10), (.17, -.02, .10), (0, -.15, .08)])
PRESS_L = dict(pts=[(-.86, -.05, 1.25), (-1.2, -.45, 1.05), (-1.05, -1.0, .85), (-.78, -1.32, .72)], hand=(-.70, -1.38, .68),
               f=[(-.10, -.12, -.02), (.04, -.15, -.02), (.14, -.08, -.02)])

JOINTS = {}


def made(make):
    before = set(bpy.data.objects)
    make()
    return [o for o in bpy.data.objects if o not in before]


def torus(at, major, minor, m, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_torus_add(major_radius=major, minor_radius=minor, major_segments=72, location=at, rotation=rot)
    o = bpy.context.object
    o.data.materials.append(m)
    return smooth(o)


def cylinder(at, r, depth, m, rot=(0, 0, 0), bev=.03):
    bpy.ops.mesh.primitive_cylinder_add(vertices=72, radius=r, depth=depth, location=at, rotation=rot)
    o = bpy.context.object
    b = o.modifiers.new("b", "BEVEL")
    b.width, b.segments = bev, 4
    o.data.materials.append(m)
    return smooth(o)


def flat(at, outline, thick, m, rot=(0, 0, 0)):
    """A cut-out shape facing the camera, `thick` deep."""
    n = len(outline)
    me = bpy.data.meshes.new("flat")
    me.from_pydata([(x, 0, z) for x, z in outline], [], [tuple(range(n))])
    o = bpy.data.objects.new("flat", me)
    bpy.context.collection.objects.link(o)
    o.location, o.rotation_euler = at, rot
    s = o.modifiers.new("s", "SOLIDIFY")
    s.thickness, s.offset = thick, 0
    b = o.modifiers.new("b", "BEVEL")
    b.width, b.segments = thick * .3, 3
    me.materials.append(m)
    return o


def spade(s):
    return [(0, s), (.45 * s, .42 * s), (.8 * s, .05 * s), (.74 * s, -.32 * s), (.42 * s, -.44 * s), (.12 * s, -.28 * s), (.26 * s, -.85 * s),
            (-.26 * s, -.85 * s), (-.12 * s, -.28 * s), (-.42 * s, -.44 * s), (-.74 * s, -.32 * s), (-.8 * s, .05 * s), (-.45 * s, .42 * s)]


def heart(s):
    pts = []
    for i in range(40):
        a = 2 * math.pi * i / 40
        pts.append((s * .062 * 16 * math.sin(a) ** 3 * .9,
                    s * .062 * (13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a))))
    return pts


def P_quiz():
    rumpo.base(look=(.25, -.9, .55), brow="up", L=PRESS_L, R=UPR)
    out = {}
    def buzzer():
        cylinder((-.62, -1.45, .20), .50, .34, mat("bz", "#7a3cf0", .3, coat=.7), bev=.08)
        ball("dome", (-.62, -1.45, .38), (.36, .36, .22), mat("dm", PINK, .2, coat=1, emit=.15))
    def bulb():
        c = V((.95, -.6, 2.95))
        ball("glass", c, (.30, .30, .33), mat("gl", "#ffe27a", .15, coat=1, emit=1.1))
        cylinder(c + V((0, 0, -.36)), .15, .20, mat("sc", "#cfd6ff", .3, metal=.4))
        for k in range(5):
            a = math.radians(-20 + k * 55)
            d = V((math.cos(a), 0, math.sin(a)))
            tube("ray", [c + d * .46, c + d * .54, c + d * .64], [.035, .035, .03], mat("ry", GOLD, .3, emit=.8))
    out["buzzer"], out["bulb"] = made(buzzer), made(bulb)
    JOINTS["quiz"] = {"buzzer": (-.62, -1.45, .04), "bulb": (.95, -.6, 2.6)}
    return out


def P_cards():
    rumpo.base(look=(-.45, -1, -.12), brow="mean", mouth="smirk", L=HOLD_L)
    def fan():
        c = V((-1.02, -1.25, 1.42))
        white = mat("card", "#ffffff", .35, coat=.3)
        for i, (turn, col, kind) in enumerate(((-26, PINK, heart), (0, INK, spade), (26, PINK, heart))):
            a = math.radians(turn)
            up = V((math.sin(a), 0, math.cos(a)))
            at = c + up * .42 + V((0, -.05 * i, 0))
            rbox("crd", at, (.52, .035, .76), white, rot=(0, a, 0), bev=.45)
            flat(at + V((0, -.035, 0)), kind(.17), .02, mat("pip", col, .4), rot=(0, a, 0))
    return {"armL": made(fan)}


def P_dice():
    rumpo.base(look=(.55, -1, .30), brow="up", mouth="o", R=TRAY_R)
    def die():
        c, m = V((1.55, -.47, 2.02)), mat("die", GOLD, .22, coat=.8)
        o = rbox("die", c, (.62, .62, .62), m, rot=(.35, .1, .55), bev=.28)
        bpy.context.view_layer.update()
        k = mat("dot", INK, .4)
        faces = {"front": [(-.15, -.32, .15), (.15, -.32, -.15), (0, -.32, 0)],
                 "side": [(-.32, -.14, -.14), (-.32, .14, .14)], "top": [(0, 0, .32)]}
        for dots in faces.values():
            for p in dots:
                s = ball("dt", (0, 0, 0), .062, k)
                thin = Matrix.Diagonal([.3 if abs(v) > .3 else 1 for v in p] + [1])
                s.matrix_world = o.matrix_world.normalized() @ Matrix.Translation(p) @ thin @ Matrix.Scale(.062, 4)
    out = {"die": made(die)}
    JOINTS["dice"] = {"die": (1.55, -.47, 2.02)}
    return out


def P_crown():
    rumpo.base(look=(.1, -1, .1), brow="up", hat=None, L=None, R=None)
    def crown():
        g, o = mat("gd", GOLD, .22, metal=.45, coat=.8), V((.02, -.08, 2.48))
        torus(o, .50, .085, g)
        for k in range(7):
            a = 2 * math.pi * k / 7 - math.pi / 2
            p = o + V((.50 * math.cos(a), .50 * math.sin(a), 0))
            tube("pt", [p, p + V((.04 * math.cos(a), .04 * math.sin(a), .24)), p + V((.09 * math.cos(a), .09 * math.sin(a), .46))],
                 [.17, .10, .03], g)
            ball("gem", p + V((.09 * math.cos(a), .09 * math.sin(a), .50)), .075, mat("gm" + str(k), (PINK, CYAN)[k % 2], .12, coat=1))
        ball("jw", o + V((0, -.58, .06)), (.10, .06, .10), mat("jw", PINK, .1, coat=1))
    return {"hat": made(crown)}


def P_loot():
    rumpo.base(hat="fedora", mask=True, mouth="grin", look=(-.5, -1, .1), brow="mean", horns=False, L=HOLD_L)
    def sack():
        c, m = V((-1.12, -1.22, .72)), mat("sack", "#c98d4a", .8, sheen=.4)
        ball("bag", c, (.50, .42, .52), m)
        tube("nk", [c + V((0, 0, .38)), c + V((0, 0, .54)), c + V((.02, 0, .70))], [.26, .12, .20], m)
        torus(c + V((0, 0, .55)), .13, .04, mat("rope", GOLD, .5))
        ball("coin", c + V((.0, -.40, .02)), (.22, .06, .22), mat("cn", GOLD, .2, metal=.5, coat=.8))
        ball("coin2", c + V((.0, -.45, .02)), (.13, .04, .13), mat("cn2", "#ffe08a", .2, metal=.4, coat=.8))
    return {"armL": made(sack)}


def P_paint():
    rumpo.base(look=(-.5, -1, .3), brow="up", L=HOLD_L, R=TRAY_R)
    def brush():
        h, d = V((-1.05, -1.18, 1.32)), V((.12, -.02, 1)).normalized()
        tube("stick", [h - d * .35, h, h + d * .62], [.045, .055, .05], mat("st", GOLD, .35, coat=.4))
        tube("band", [h + d * .60, h + d * .68, h + d * .76], [.075, .08, .085], mat("bn", "#cfd6ff", .3, metal=.5))
        tube("tipp", [h + d * .74, h + d * .90, h + d * 1.02, h + d * 1.16], [.085, .12, .09, .01], mat("tp", PINK, .3, coat=.6))
    def palette():
        c = V((1.55, -.50, 1.86))
        o = ball("pal", c, (.52, .10, .36), mat("wd", "#e0a862", .5, coat=.3), rot=(.35, .1, 0))
        for (x, z), col in zip(((-.28, .06), (-.06, .17), (.20, .13), (.30, -.08), (-.14, -.13)), (PINK, GOLD, CYAN, GREEN, WHITE)):
            ball("blob", c + V((x, -.12 + z * .2, z)), (.085, .05, .075), mat("bl" + col, col, .2, coat=1))
    return {"armL": made(brush), "armR": made(palette)}


def P_chips():
    rumpo.base(look=(.5, -1, .2), brow="up", R=TRAY_R)
    def chip(at, col, rot):
        m, w = mat("ch" + col, col, .3, coat=.6), mat("cw", WHITE, .35, coat=.4)
        o = cylinder(at, .34, .10, m, rot, bev=.025)
        bpy.context.view_layer.update()
        for k in range(6):
            a = k * math.pi / 3
            b = rbox("edge", (0, 0, 0), (.10, .14, .112), w, bev=.2)
            b.matrix_world = o.matrix_world @ Matrix.Translation((.285 * math.cos(a), .285 * math.sin(a), 0)) @ Matrix.Rotation(a, 4, "Z")
        i = cylinder((0, 0, 0), .20, .112, w, bev=.01)
        i.matrix_world = o.matrix_world.copy()
        j = cylinder((0, 0, 0), .16, .118, m, bev=.01)
        j.matrix_world = o.matrix_world.copy()
    a = made(lambda: chip((1.55, -.50, 2.02), PINK, (math.radians(72), .15, 0)))
    b = made(lambda: chip((1.20, -.55, 2.62), CYAN, (math.radians(64), -.3, 0)))
    c = made(lambda: chip((1.92, -.55, 2.66), GOLD, (math.radians(60), .4, 0)))
    JOINTS["chips"] = {"chipA": (1.55, -.5, 2.02), "chipB": (1.20, -.55, 2.62), "chipC": (1.92, -.55, 2.66)}
    return {"chipA": a, "chipB": b, "chipC": c}


def P_gavel():
    rumpo.base(look=(-.3, -1, -.1), brow="mean", L=HOLD_L, R=UPR)
    def hammer():
        w, g = mat("wd", "#b5652a", .4, coat=.5), mat("gd", GOLD, .25, metal=.4, coat=.6)
        h, d = V((-1.05, -1.18, 1.32)), V((.18, -.04, 1)).normalized()
        tube("hn", [h - d * .30, h + d * .1, h + d * .62], [.06, .055, .055], w)
        c, side = h + d * .74, V((1, 0, -.18)).normalized()
        tube("hd", [c - side * .36, c, c + side * .36], [.20, .19, .20], w)
        for s in (-1, 1):
            tube("rg", [c + side * s * .22, c + side * s * .26, c + side * s * .30], [.215] * 3, g)
    return {"armL": made(hammer)}


def P_bomb():
    rumpo.base(look=(0, -1, -.45), brow="worry", mouth="o", eyes=1.08,
         L=dict(pts=[(-.86, -.05, 1.15), (-1.2, -.4, .85), (-1.0, -.95, .45), (-.62, -1.25, .40)], hand=(-.52, -1.32, .40),
                f=[(.05, -.05, .17), (-.02, -.12, .1), (.1, -.12, -.05)]),
         R=dict(pts=[(.86, -.05, 1.15), (1.2, -.4, .85), (1.0, -.95, .45), (.62, -1.25, .40)], hand=(.52, -1.32, .40),
                f=[(-.05, -.05, .17), (.02, -.12, .1), (-.1, -.12, -.05)]))
    def body():
        k = mat("bm", "#2b1a55", .18, coat=1)
        ball("bmb", (0, -1.45, .48), .43, k)
        cylinder((.10, -1.45, .90), .13, .14, k, rot=(0, .25, 0))
        tube("fuse", [(.11, -1.45, .94), (.18, -1.45, 1.08), (.32, -1.45, 1.12), (.40, -1.45, 1.22)], [.028] * 4, mat("fs", "#ffe9c2", .7))
        tube("shine", [(-.24, -1.80, .66), (-.17, -1.80, .74), (-.08, -1.80, .78)], [.02, .035, .02], mat("sh", WHITE, .2, emit=.8))
    def spark():
        c = V((.42, -1.47, 1.25))
        for k in range(8):
            a = k * math.pi / 4
            r = .19 if k % 2 else .28
            tube("ry", [c, c + V((r * .5 * math.cos(a), 0, r * .5 * math.sin(a))), c + V((r * math.cos(a), 0, r * math.sin(a)))],
                 [.06, .045, .006], mat("sp" + str(k % 2), (GOLD, "#ff7a2f")[k % 2], .4, emit=1.8))
        ball("core", c, .085, mat("cr", "#fff3b8", .3, emit=3))
    out = {"bomb": made(body), "spark": made(spark)}
    JOINTS["bomb"] = {"bomb": (0, -1.45, .10), "spark": (.42, -1.47, 1.25)}
    return out


def P_boat():
    rumpo.base(feet=False, look=(.4, -1, .15), R=UPR,
         L=dict(pts=[(-.86, -.05, 1.2), (-1.2, -.45, 1.15), (-1.15, -.95, 1.35), (-.95, -1.10, 1.62)], hand=(-.88, -1.14, 1.72)))
    def scope():
        g, k = mat("br", GOLD, .22, metal=.4, coat=.8), mat("bk", "#7a3cf0", .3, coat=.6)
        a, d = V((-.55, -1.12, 1.74)), V((-1, -.10, .16)).normalized()
        tube("s1", [a, a + d * .25, a + d * .5], [.13, .13, .13], k)
        tube("s2", [a + d * .48, a + d * .7, a + d * .92], [.15, .15, .16], g)
        tube("s3", [a + d * .90, a + d * .94, a + d * .97], [.19, .19, .18], k)
    def boat():
        r, w = mat("hl", PINK, .28, coat=.7), mat("wh", WHITE, .35, coat=.5)
        rbox("hull", (0, -.35, .05), (3.5, 1.9, .95), r, bev=.48, seg=12)
        rbox("rim", (0, -.35, .44), (3.4, 1.7, .12), w, bev=.48, seg=6)
        for x in (-1.0, 0, 1.0):
            torus((x, -1.31, .06), .17, .05, w, rot=(math.radians(90), 0, 0))
            ball("pane", (x, -1.31, .06), (.15, .03, .15), mat("pn", CYAN, .1, coat=1))
    def waves(y, z, col, shift):
        def go():
            pts, m = [], mat("wv" + col, col, .25, coat=.8)
            for i in range(25):
                x = -2.3 + 4.6 * i / 24
                pts.append((x, y, z + .10 * math.sin(x * 4.2 + shift)))
            tube("wave", pts, [.06] + [.22] * 23 + [.06], m)
        return go
    out = {"armL": made(scope), "boat": made(boat), "waveB": made(waves(-1.45, -.28, "#1fa6d6", 0)),
           "waveA": made(waves(-1.70, -.48, CYAN, 1.7))}
    JOINTS["boat"] = {"boat": (0, -.35, -.4), "waveA": (0, -1.7, -.48), "waveB": (0, -1.45, -.28)}
    return out


def P_balls():
    rumpo.base(look=(-.1, -1, .5), brow="up", L=dict(pts=[(-.86, -.05, 1.20), (-1.22, -.2, 1.05), (-1.48, -.35, 1.25), (-1.52, -.42, 1.48)],
                                              hand=(-1.53, -.45, 1.56), f=[(-.17, -.02, .10), (.17, -.02, .10), (0, -.15, .08)]), R=TRAY_R)
    font = bpy.data.fonts.load("/usr/share/fonts/opentype/inter/Inter-ExtraBold.otf")
    def numbered(at, col, text):
        c = V(at)
        ball("bl", c, .36, mat("bb" + col, col, .18, coat=1))
        ball("spot", c + V((0, -.19, .02)), (.23, .19, .23), mat("spt", WHITE, .3, coat=.6))
        cu = bpy.data.curves.new("num", "FONT")
        cu.body, cu.font, cu.size, cu.align_x, cu.align_y, cu.extrude = text, font, .27, "CENTER", "CENTER", .012
        cu.materials.append(mat("ink", INK, .4))
        o = bpy.data.objects.new("num", cu)
        bpy.context.collection.objects.link(o)
        o.location, o.rotation_euler = c + V((0, -.40, .02)), (math.radians(90), 0, 0)
    out = {"ballA": made(lambda: numbered((-1.55, -.47, 2.02), CYAN, "7")), "ballB": made(lambda: numbered((1.55, -.47, 2.02), GOLD, "21")),
           "ballC": made(lambda: numbered((.55, -.6, 3.25), PINK, "9"))}
    JOINTS["balls"] = {"ballA": (-1.55, -.47, 2.02), "ballB": (1.55, -.47, 2.02), "ballC": (.55, -.6, 3.25)}
    return out


POSES = {k[2:]: v for k, v in list(globals().items()) if k.startswith("P_")}
# Arms that reach in front of him; the others go behind.
FRONT = {"quiz": ("armL",), "cards": ("armL", "armR"), "dice": (), "crown": ("armR",), "loot": ("armL", "armR"),
         "paint": ("armL",), "chips": (), "gavel": ("armL",), "bomb": ("armL", "armR"), "boat": ("armL",), "balls": ()}
CAMS = {"boat": ((-.4, -9.4, 1.8), (0, -.2, 1.12), 58), "chips": ((0, -9.2, 1.9), (.12, -.1, 1.62), 60),
        "balls": ((0, -9.2, 1.9), (0, -.1, 1.75), 58), "quiz": ((0, -9.2, 1.9), (0, -.1, 1.62), 60)}
