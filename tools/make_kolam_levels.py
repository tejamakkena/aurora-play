"""Picks the levels of the solo kolam and writes them into the iPhone app.

    python tools/make_kolam_levels.py

The levels are the same for everybody and never change under a player, so they
are chosen here once, by the server's own rules (engines/shared_kolam.py), and
saved in KolamLevels.swift. tests/test_shared_kolam.py plays every one of them.

The lessons are made by hand: each has one new idea and nothing else. The rest
are searched for. What makes a level hard is how well "tap whatever joins two
threads right now" works on it:

  Easy    it nearly always works
  Medium  it works if you pick the right knots
  Hard    it never works: some tap on the way has to join nothing, or split
  Expert  the same, on bigger patterns that take more taps
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from games.native_hub.engines import shared_kolam as sk  # noqa: E402

SWIFT = ROOT / "ios" / "GameLabController" / "Views" / "PhonePlay" / "Kolam" / "KolamLevels.swift"

#: (knots, glowing groups) on two dots a side, then three. A knot that is not a
#: crossing and does not glow is simply part of the drawing.
LESSONS = [
    (2, "OXXO", [[0]]),                      # two loops, one knot
    (2, "OOOX", [[1, 2]]),                   # a knot and its twin
    (2, "=OOX", [[0], [1, 2]]),              # one joins, the other splits
    (2, "OOOO", [[0], [1, 2]]),              # two taps
]

#: One line per level: dots a side, knots, taps in the shortest answer, and the
#: chance, least and most, that tapping whatever joins gets there that fast.
STEPS = [
    (3, 3, 2, 1, 1),                                                             # the last lesson
    *[(3, 3, 2, 1, 1)] * 2, *[(3, 4, 2, .6, 1)] * 4, *[(3, 5, 2, .5, .8)] * 4,   # Easy, 6 to 15
    *[(4, 5, 2, .3, .6)] * 3, *[(4, 5, 3, .2, .6)] * 3, *[(4, 6, 3, .1, .5)] * 4,   # Medium, 16 to 25
    *[(3, 5, 3, 0, 0)] * 3, *[(4, 5, 3, 0, 0)] * 3, *[(4, 6, 3, 0, 0)] * 4,   # Hard, 26 to 35
    *[(5, 7, 3, 0, 0)] * 2, *[(5, 7, 4, 0, 0)] * 2, (5, 8, 5, 0, 0),             # Expert, 36 to 40
]


def chance(counts: list[int], letters: int, par: int) -> float:
    """How likely "tap anything that joins" is to finish in ``par`` taps."""
    def go(state: int, left: int) -> float:
        if counts[state] == 1:
            return 1.0
        joins = [state ^ 1 << j for j in range(letters) if counts[state ^ 1 << j] < counts[state]]
        return sum(go(s, left - 1) for s in joins) / len(joins) if left and joins else 0.0
    return go(0, par)


def pick(rng, step, seen: set) -> tuple[int, str, list[list[int]]]:
    n, letters, par, least, most = step
    for _ in range(20_000):
        glow = sorted(rng.sample(sk.twins(n), letters))
        knots = ["X"] * len(sk.sides(n))
        for group in glow:
            knot = rng.choice("O=")
            for i in group:
                knots[i] = knot
        counts = sk._counts(n, "".join(knots), glow)
        right = [i for i, count in enumerate(counts) if count == 1]
        starts = []
        for start, count in enumerate(counts):
            # Three threads or more, so that it looks like a tangle.
            if count > 2 and right and min((start ^ r).bit_count() for r in right) == par:
                around = [counts[start ^ m] for m in range(len(counts))]
                if least <= chance(around, letters, par) <= most:
                    starts.append(start)
        if not starts:
            continue
        start, plain = rng.choice(starts), "".join(knots)
        for j, group in enumerate(glow):
            if start >> j & 1:
                plain = sk.turn(plain, group)
        if plain not in seen:
            seen.add(plain)
            return n, plain, glow
    raise ValueError(f"no level like {step}")


def levels() -> list[tuple[int, str, list[list[int]]]]:
    rng, seen = random.Random("shared kolam levels"), set()
    return LESSONS + [pick(rng, step, seen) for step in STEPS]


def written(level) -> str:
    n, knots, groups = level
    return f"{n} {knots} " + "/".join(",".join(map(str, g)) for g in groups)


def main() -> None:
    lines = "\n".join(f'        "{written(level)}",' for level in levels())
    before, _, rest = SWIFT.read_text(encoding="utf-8").partition("        // levels: begin\n")
    _, _, after = rest.partition("        // levels: end\n")
    SWIFT.write_text(f"{before}        // levels: begin\n{lines}\n        // levels: end\n{after}", encoding="utf-8")


if __name__ == "__main__":
    main()
