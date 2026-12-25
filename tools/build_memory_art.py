#!/usr/bin/env python3
"""The things on the shelf in Altered Memory, drawn once for every screen.

The game shows the same picture on the iPhone, the Apple TV and the web page,
and one wrong shade or shape between them would look like a changed detail. So
each thing is described here once, as simple shapes on a 100 by 100 square, and
this script writes the Swift and the JavaScript tables from it:

    python3 tools/build_memory_art.py          write both files
    python3 tools/build_memory_art.py --check  fail if either is out of date

A shape is (paint, path). Paints: ``main`` is the thing's own colour with the
ink line round it, ``ink`` a dark fill, ``line`` an ink line with no fill,
``shade`` and ``light`` darken or lighten what is under them. Paths use only
M, L, C, Q and Z with absolute numbers, which both sides can read.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SWIFT = ROOT / "ios" / "Shared" / "Views" / "MemoryArtData.swift"
JS = ROOT / "static" / "play" / "js" / "memory_art.js"

INK = "24123F"
#: Picked to stay apart for colour-blind players too: they differ in lightness
#: as well as hue. The names are said out loud, so there are only six.
COLOURS = {
    "red": "E5402B", "yellow": "FFD21F", "blue": "3C8DF2",
    "green": "12A36D", "pink": "FF9FD0", "white": "FBF7FF",
}


def oval(cx, cy, rx, ry=None):
    ry = rx if ry is None else ry
    k = 0.5523
    a, b = rx * k, ry * k
    return (f"M{cx - rx:g} {cy:g} C{cx - rx:g} {cy - b:g} {cx - a:g} {cy - ry:g} {cx:g} {cy - ry:g} "
            f"C{cx + a:g} {cy - ry:g} {cx + rx:g} {cy - b:g} {cx + rx:g} {cy:g} "
            f"C{cx + rx:g} {cy + b:g} {cx + a:g} {cy + ry:g} {cx:g} {cy + ry:g} "
            f"C{cx - a:g} {cy + ry:g} {cx - rx:g} {cy + b:g} {cx - rx:g} {cy:g} Z")


def box(x, y, w, h, r=0):
    if not r:
        return f"M{x} {y} L{x + w} {y} L{x + w} {y + h} L{x} {y + h} Z"
    return (f"M{x + r} {y} L{x + w - r} {y} Q{x + w} {y} {x + w} {y + r} L{x + w} {y + h - r} "
            f"Q{x + w} {y + h} {x + w - r} {y + h} L{x + r} {y + h} Q{x} {y + h} {x} {y + h - r} "
            f"L{x} {y + r} Q{x} {y} {x + r} {y} Z")


THINGS: dict[str, list[tuple[str, str]]] = {
    "ball": [
        ("main", oval(50, 52, 38)),
        ("line", "M14 42 C34 54 66 54 86 42"),
        ("line", "M50 14 C36 34 36 70 50 90"),
        ("light", oval(35, 30, 8, 5)),
    ],
    "kite": [
        ("line", "M50 74 C40 82 62 88 50 97"),
        ("main", "M50 5 L82 38 L50 76 L18 38 Z"),
        ("shade", "M50 5 L82 38 L50 76 Z"),
        ("line", "M50 5 L50 76 M18 38 L82 38"),
    ],
    "umbrella": [
        ("line", "M50 48 L50 84 C50 95 34 95 34 84"),
        ("main", "M8 52 C8 26 28 10 50 10 C72 10 92 26 92 52 Q82 42 71 52 Q61 42 50 52 Q39 42 29 52 Q18 42 8 52 Z"),
        ("line", "M50 10 C38 22 30 36 29 52 M50 10 C62 22 70 36 71 52"),
    ],
    "hat": [
        ("main", oval(50, 74, 43, 13)),
        ("main", "M25 72 C25 40 30 22 50 22 C70 22 75 40 75 72 C62 79 38 79 25 72 Z"),
        ("ink", "M25 58 C38 66 62 66 75 58 L75 70 C62 78 38 78 25 70 Z"),
    ],
    "cup": [
        ("line", "M70 42 C94 38 94 70 68 68"),
        ("main", "M20 34 L74 34 L68 80 Q67 88 59 88 L35 88 Q27 88 26 80 Z"),
        ("shade", "M20 34 L74 34 L73 44 L21 44 Z"),
        ("line", "M36 24 C30 18 42 14 36 7 M54 24 C48 18 60 14 54 7"),
    ],
    "cake": [
        ("line", "M50 30 L50 16"),
        ("ink", "M50 5 C57 11 55 17 50 17 C45 17 43 11 50 5 Z"),
        ("main", box(14, 50, 72, 38, 6)),
        ("main", box(26, 30, 48, 22, 5)),
        ("light", "M14 58 Q23 70 32 58 Q41 70 50 58 Q59 70 68 58 Q77 70 86 58 L86 54 Q86 51 82 51 L18 51 Q14 51 14 54 Z"),
        ("line", "M14 58 Q23 70 32 58 Q41 70 50 58 Q59 70 68 58 Q77 70 86 58"),
    ],
    "fish": [
        ("main", "M66 50 L94 28 L90 50 L94 74 Z"),
        ("main", "M6 51 C18 24 52 18 74 50 C52 84 18 78 6 51 Z"),
        ("line", "M36 32 C46 42 46 60 36 70"),
        ("ink", oval(24, 45, 4.5)),
        ("light", oval(52, 38, 9, 4)),
    ],
    "drum": [
        ("line", "M10 6 L40 26 M90 6 L60 26"),
        ("main", "M14 36 L14 76 C24 92 76 92 86 76 L86 36 Z"),
        ("line", "M16 44 L32 84 L50 50 L68 84 L84 44"),
        ("main", oval(50, 34, 36, 12)),
        ("light", oval(50, 34, 36, 12)),
    ],
    "sock": [
        ("main", "M34 8 L66 8 L66 52 C66 60 88 64 90 78 C91 90 80 93 68 91 C52 88 34 76 34 58 Z"),
        ("light", "M34 8 L66 8 L66 24 L34 24 Z"),
        ("line", "M34 24 L66 24 M40 72 C48 70 52 64 52 56"),
    ],
    "key": [
        ("main", "M46 42 L92 42 L92 66 L80 66 L80 56 L72 56 L72 66 L60 66 L60 56 L46 56 Z"),
        ("main", oval(30, 49, 24)),
        ("ink", oval(26, 49, 9)),
    ],
    "book": [
        ("main", "M50 26 C36 14 18 14 8 18 L8 80 C20 76 38 76 50 88 C62 76 80 76 92 80 L92 18 C82 14 64 14 50 26 Z"),
        ("shade", "M50 26 C62 14 80 14 92 18 L92 80 C80 76 62 76 50 88 Z"),
        ("line", "M50 26 L50 88 M18 36 C26 34 34 36 40 40 M18 50 C26 48 34 50 40 54 M60 40 C66 36 74 34 82 36 M60 54 C66 50 74 48 82 50"),
    ],
    "lamp": [
        ("ink", box(46, 52, 8, 32)),
        ("ink", box(28, 82, 44, 10, 5)),
        ("main", "M34 10 L66 10 L86 56 L14 56 Z"),
        ("light", "M38 16 L47 16 L41 50 L24 50 Z"),
    ],
    "car": [
        ("main", "M6 68 L6 52 Q6 46 14 44 L24 42 L34 26 Q37 22 43 22 L62 22 Q67 22 71 26 L83 42 Q94 44 94 54 L94 68 Q94 72 90 72 L10 72 Q6 72 6 68 Z"),
        ("light", "M32 42 L40 29 L50 29 L50 42 Z M56 29 L63 29 L74 42 L56 42 Z"),
        ("ink", oval(28, 72, 12)),
        ("ink", oval(72, 72, 12)),
        ("light", oval(28, 72, 5)),
        ("light", oval(72, 72, 5)),
    ],
    "mango": [
        ("line", "M58 20 C60 12 64 8 70 6"),
        ("main", "M58 18 C82 18 94 38 88 60 C82 84 56 94 34 88 C10 82 6 60 22 48 C36 38 38 18 58 18 Z"),
        ("ink", "M60 18 C46 18 36 12 32 4 C46 0 58 6 60 18 Z"),
        ("light", "M66 28 C78 30 84 42 80 54 C76 44 72 36 66 28 Z"),
    ],
    "bell": [
        ("ink", oval(50, 84, 10)),
        ("main", "M50 10 C30 10 26 28 26 46 C26 62 20 68 14 76 L86 76 C80 68 74 62 74 46 C74 28 70 10 50 10 Z"),
        ("ink", oval(50, 9, 6)),
        ("shade", "M18 70 L82 70 L86 76 L14 76 Z"),
        ("light", "M38 24 C34 32 34 42 34 52 L40 52 C40 42 40 32 44 24 Z"),
    ],
    "leaf": [
        ("main", "M14 86 C4 40 40 8 90 10 C94 60 62 96 14 86 Z"),
        ("line", "M6 94 L74 28 M34 66 L36 42 M34 66 L60 66 M52 50 L54 30 M52 50 L74 50"),
    ],
}


def swift() -> str:
    lines = [
        "// Written by tools/build_memory_art.py. Change the drawings there, not here.",
        "",
        "/// The things on the shelf in Altered Memory (see MemoryThingView).",
        "enum MemoryArtData {",
        f'    static let ink = "{INK}"',
        "    static let colours: [String: String] = [",
        *[f'        "{name}": "{value}",' for name, value in COLOURS.items()],
        "    ]",
        "    /// Thing -> its shapes, back to front, as (paint, path).",
        "    static let things: [String: [(String, String)]] = [",
    ]
    for name, shapes in THINGS.items():
        lines.append(f'        "{name}": [')
        lines += [f'            ("{paint}", "{path}"),' for paint, path in shapes]
        lines.append("        ],")
    return "\n".join(lines + ["    ]", "}", ""])


def javascript() -> str:
    table = {"ink": INK, "colours": COLOURS, "things": {k: [list(s) for s in v] for k, v in THINGS.items()}}
    return ("/* Written by tools/build_memory_art.py. Change the drawings there, not here. */\n"
            "(function () {\n  'use strict';\n  var AP = window.AP = window.AP || {};\n"
            f"  AP.memoryArt = {json.dumps(table, indent=1)};\n}})();\n")


def main(argv: list[str]) -> int:
    stale = []
    for path, text in ((SWIFT, swift()), (JS, javascript())):
        if "--check" in argv:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                stale.append(str(path.relative_to(ROOT)))
        else:
            path.write_text(text, encoding="utf-8")
    if stale:
        print("Out of date, run tools/build_memory_art.py:", ", ".join(stale))
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
