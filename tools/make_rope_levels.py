"""Puts Knot Alone's boards where the server and the iPhone app read them.

    python tools/make_rope_levels.py printed/*.txt    boards that rope_levels.cpp printed
    python tools/make_rope_levels.py                  only the app's copy, from the server's

The server keeps every board in engines/_rope_boards.py. The hundred levels for
one player are also written into RopeLevels.swift, so that they work with no
signal. tests/test_knot_alone.py plays every one of them.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

BOARDS = ROOT / "games" / "native_hub" / "engines" / "_rope_boards.py"
SWIFT = ROOT / "ios" / "GameLabController" / "Views" / "PhonePlay" / "Ropes" / "RopeLevels.swift"
SETS = ("Learn", "Buried", "Tight", "Nailed", "Expert")

HEAD = '''"""Knot Alone's boards. Written by tools/make_rope_levels.py; don't edit by hand.

One board on a line: the fewest moves, the holes ("x,y" in tenths of a hundredth
of the board), the ropes from the lowest to the highest (the holes of their two
ends, "!" after an end that is nailed down), and one shortest answer (rope, end
a or b, the hole it goes to).
"""
'''


def ropes(line: str) -> int:
    return line.split()[2].count(",") + 1


def read(files) -> dict[str, list[str]]:
    """What rope_levels.cpp printed, each kind from easy to hard."""
    kinds: dict[str, list[str]] = {}
    for file in files:
        for line in Path(file).read_text(encoding="utf-8").splitlines():
            kind, board = line.split(" ", 1)
            kinds.setdefault(kind, []).append(board)
    for boards in kinds.values():
        boards.sort(key=lambda board: (int(board.split()[0]), ropes(board)))
    return kinds


def write_boards(kinds: dict[str, list[str]]) -> None:
    sets, levels, first = [], [], 1
    for name in SETS:
        sets.append((name, first, first + len(kinds[name]) - 1))
        first += len(kinds[name])
        levels += kinds[name]
    text = [HEAD, "#: The levels for one: a name, its first level and its last.", f"SETS = {sets!r}", "", "LEVELS = ["]
    text += [f'    "{board}",' for board in levels]
    text += ["]", "", "#: For a room, by how many ropes.", "ROOMS = {"]
    for count in sorted({ropes(board) for board in kinds["Room"]}):
        text += [f"    {count}: [", *(f'        "{board}",' for board in kinds["Room"] if ropes(board) == count), "    ],"]
    BOARDS.write_text("\n".join([*text, "}", ""]), encoding="utf-8")


def write_swift() -> None:
    from games.native_hub.engines._rope_boards import LEVELS
    before, _, rest = SWIFT.read_text(encoding="utf-8").partition("        // levels: begin\n")
    _, _, after = rest.partition("        // levels: end\n")
    lines = "\n".join(f'        "{board}",' for board in LEVELS)
    SWIFT.write_text(f"{before}        // levels: begin\n{lines}\n        // levels: end\n{after}", encoding="utf-8")


def main(files) -> None:
    if files:
        write_boards(read(files))
    write_swift()


if __name__ == "__main__":
    main(sys.argv[1:])
