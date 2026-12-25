"""Shared Kolam: one pattern, many hands, and not enough turns.

A kolam is the looped drawing made around a grid of dots at a South Indian
doorstep. Here its threads are tangled into several loops. Some knots glow and
carry a letter; turning one changes how the threads pass it, and so does its
mirror twin on the other side. The room wins a board when every thread has
joined into one.

Everybody sees the whole pattern but each phone can turn only its own letters,
and the knots of the shortest answer are dealt to different phones first. About
one setting in five is right, so a room that just taps would stumble on it. The
shared limit on turns is what makes it a puzzle: run out and the threads spring
back, and time is lost.

The boards are levels that build up, and the first one is where a new table
learns the game: a small board, longer to look at it, and taps to spare. After
every tap the room is told what it did: joined threads, split one, or neither.

No AI, no network, nothing to run out of: every board is made up here. The
iPhone makes its own for the daily one (KolamBoard.swift, same rules), and has
a ladder of levels for one, picked by tools/make_kolam_levels.py.

How a board is written down. Dots are numbered row by row. A knot sits between
each pair of neighbouring dots, in the order ``sides`` gives them, and is one
character: ``X`` threads cross, ``O`` each thread turns back round its own dot,
``=`` the threads run straight on from dot to dot. Each dot has four corner
arcs (0 north-east, 1 south-east, 2 south-west, 3 north-west), arc number
``dot * 4 + corner``; a pattern's threads are the closed loops those arcs make.
"""

from __future__ import annotations

import random
from collections import Counter

from games.native_hub import options
from games.native_hub.engines._bases import RoundBasedEngine

LETTERS = "ABCDEFGH"
#: Turning a glowing knot swaps these two; a crossing never moves.
TURNED = {"O": "=", "=": "O"}

#: What the host's Difficulty pick changes. ``boards`` is (dots a side, letters,
#: turns in the shortest answer, traps) for each board; later ones repeat the
#: last. A trap is a turn that joins threads and still leads away from the
#: answer, so "turn wherever two colours meet" stops being enough.
LEVELS = {
    "easy": {"seconds": 100, "spare": 3,
             "boards": ((3, 4, 2, 0), (3, 5, 2, 0), (4, 5, 2, 0), (4, 6, 3, 0), (4, 6, 3, 0))},
    "normal": {"seconds": 90, "spare": 2,
               "boards": ((3, 4, 2, 0), (4, 6, 3, 0), (4, 6, 3, 1), (5, 7, 3, 1), (5, 8, 4, 1))},
    "hard": {"seconds": 90, "spare": 1,
             "boards": ((4, 6, 3, 0), (4, 7, 3, 1), (5, 8, 4, 1), (5, 8, 4, 1), (5, 8, 4, 1))},
}
#: Seconds lost each time the turns run out.
SPRING_COST = 10
#: The first board: seconds to look and read how it works, and taps on top of
#: the level's own.
FIRST_LOOK = 14
FIRST_SPARE = 3


# ---- the pattern -------------------------------------------------------------

def sides(n: int) -> list[tuple[int, int]]:
    """Every pair of neighbouring dots, in knot order: right, then down."""
    out = []
    for dot in range(n * n):
        if dot % n < n - 1:
            out.append((dot, dot + 1))
        if dot < n * (n - 1):
            out.append((dot, dot + n))
    return out


def twins(n: int) -> list[list[int]]:
    """Knots grouped with their mirror image, left to right."""
    place = {pair: i for i, pair in enumerate(sides(n))}
    groups = []
    for (a, b), i in place.items():
        flipped = sorted(dot // n * n + n - 1 - dot % n for dot in (a, b))
        twin = place[(flipped[0], flipped[1])]
        if i <= twin:
            groups.append(sorted({i, twin}))
    return groups


def _ends(dot: int, side: int) -> tuple[int, int]:
    """The two arc ends that meet at one side of a dot: arriving and leaving,
    going clockwise. Arc ``a`` starts at end ``2a`` and stops at ``2a + 1``."""
    return (dot * 4 + (side + 3) % 4) * 2 + 1, (dot * 4 + side) * 2


def _tie(other: list[int], a: int, b: int, knot: str) -> None:
    """Join the four ends that meet at the knot between dots a and b."""
    out = 1 if b == a + 1 else 2                         # b is east or south of a
    in_a, out_a = _ends(a, out)
    in_b, out_b = _ends(b, (out + 2) % 4)
    pairs = {"X": ((in_a, in_b), (out_a, out_b)),
             "O": ((in_a, out_a), (in_b, out_b)),
             "=": ((in_a, out_b), (out_a, in_b))}[knot]
    for x, y in pairs:
        other[x], other[y] = y, x


def _ties(n: int, knots) -> list[int]:
    """Which end each arc end is joined to."""
    other = [0] * (n * n * 8)
    for dot in range(n * n):                             # the rim turns back on itself
        for side in range(4):
            x, y = _ends(dot, side)
            other[x], other[y] = y, x
    for (a, b), knot in zip(sides(n), knots):
        _tie(other, a, b, knot)
    return other


def trace(n: int, knots) -> list[list[int]]:
    """The closed threads, each as the arcs it runs through."""
    other = _ties(n, knots)
    threads, seen = [], set()
    for arc in range(n * n * 4):
        if arc in seen:
            continue
        end, thread = arc * 2, []
        while end // 2 not in seen:
            seen.add(end // 2)
            thread.append(end // 2)
            end = other[end ^ 1]
        threads.append(thread)
    return threads


def _counts(n: int, knots: str, groups) -> list[int]:
    """How many threads there are for every way the letters can stand: entry
    ``m`` has letter ``j`` turned when bit ``j`` of ``m`` is set."""
    pairs, other = sides(n), _ties(n, knots)
    out = [0] * (1 << len(groups))
    state = list(knots)
    for step in range(len(out)):
        if step:                                         # turn one letter at a time
            for i in groups[(step & -step).bit_length() - 1]:
                state[i] = TURNED[state[i]]
                _tie(other, *pairs[i], state[i])
        seen, count = bytearray(len(other)), 0
        for start in range(0, len(other), 2):
            if not seen[start]:
                count += 1
                end = start
                while not seen[end]:
                    seen[end] = seen[end ^ 1] = 1
                    end = other[end ^ 1]
        out[step ^ step >> 1] = count
    return out


def turn(knots: str, group) -> str:
    """The pattern after turning a letter: its knot and the mirror twin."""
    return "".join(TURNED[k] if i in group else k for i, k in enumerate(knots))


def paint(threads: list[list[int]], before: list[int] | None = None) -> list[int]:
    """A colour number for each arc. A thread keeps the colour most of it had,
    so a turn looks like threads joining or splitting, not a new picture."""
    order = sorted(threads, key=lambda t: (-len(t), t[0]))
    chosen: dict[int, int] = {}                          # colour -> which thread
    for i, thread in enumerate(order):                   # keep what is still free
        if before:
            chosen.setdefault(Counter(before[arc] for arc in thread).most_common(1)[0][0], i)
    for i in set(range(len(order))) - set(chosen.values()):
        chosen[next(c for c in range(len(order) + len(chosen)) if c not in chosen)] = i
    colours = [0] * sum(len(t) for t in threads)
    for colour, i in chosen.items():
        for arc in order[i]:
            colours[arc] = colour
    return colours


def make_board(rng, n: int, letters: int, par: int, traps: int = 0) -> dict:
    """A tangled board whose shortest answer is exactly ``par`` letters, with
    at least this many traps on the first turn."""
    groups = twins(n)
    while True:
        glow = sorted(rng.sample(groups, letters))
        knots = ["X"] * len(sides(n))
        for group in glow:
            knot = rng.choice("O=")
            for i in group:
                knots[i] = knot
        plain = "".join(knots)
        counts = _counts(n, plain, glow)
        right = [i for i, count in enumerate(counts) if count == 1]
        if not right:
            continue
        away = [min((i ^ r).bit_count() for r in right) for i in range(len(counts))]
        starts = [i for i, far in enumerate(away) if far == par and traps <= sum(
            counts[i ^ 1 << j] < counts[i] and away[i ^ 1 << j] > far for j in range(letters))]
        if starts:
            start = rng.choice(starts)
            best = rng.choice([r for r in right if (start ^ r).bit_count() == par])
            for j, group in enumerate(glow):
                if start >> j & 1:
                    plain = turn(plain, group)
            return {"n": n, "knots": plain, "groups": glow,
                    "answer": [j for j in range(letters) if (start ^ best) >> j & 1]}


# ---- the game ------------------------------------------------------------------

class SharedKolamEngine(RoundBasedEngine):
    game_id = "shared_kolam"
    min_players = 2
    max_players = len(LETTERS)
    late_join = True
    first_phase = "look"
    phase_seconds = {"look": 8, "turn": 90, "done": 8}

    def __init__(self, room, broadcaster):
        super().__init__(room, broadcaster)
        self.level = LEVELS[options.get(room, "level") or "normal"]
        self.look_seconds = self.phase_seconds["look"]
        self.rng = random.Random()
        self.board: dict = {}
        self.knots = ""
        self.colours: list[int] = []
        self.dealt: list[str] = []
        self.turns_left = 0
        self.springs = 0
        self.last: dict | None = None
        self.joined = False
        self.wins = 0

    @property
    def bot_step(self) -> str:
        return f"{self.springs}:{self.turns_left}"

    @property
    def target(self) -> int:
        """Boards the room must join to win: more than half."""
        return self.total_rounds // 2 + 1

    def start_round(self):
        steps = self.level["boards"]
        n, letters, par, traps = steps[min(self.round, len(steps)) - 1]
        seats = [p.id for p in self.room.present_players()] or [p.id for p in self.room.players]
        letters = max(letters, min(len(seats), len(LETTERS)))     # a letter for everybody
        if letters > 6:
            n = max(n, 4)                                         # three dots a side is too small
        self.board = make_board(self.rng, n, letters, par, traps)
        # The answer's letters go round the table first, so they land on
        # different phones, then the rest.
        self.rng.shuffle(seats)
        rest = [j for j in range(letters) if j not in self.board["answer"]]
        self.rng.shuffle(rest)
        self.dealt = [""] * letters
        for seat, j in enumerate([*self.board["answer"], *rest]):
            self.dealt[j] = seats[seat % len(seats)]
        self.springs = 0
        self.joined = False
        self.phase_seconds = {**self.phase_seconds, "turn": self.level["seconds"],
                              "look": FIRST_LOOK if self.round == 1 else self.look_seconds}
        self._lay_out()
        super().start_round()

    def _lay_out(self):
        """The board as it was dealt, with every turn back in hand."""
        self.knots = self.board["knots"]
        self.colours = paint(trace(self.board["n"], self.knots))
        self.turns_left = (len(self.board["answer"]) + self.level["spare"]
                           + (FIRST_SPARE if self.round == 1 else 0))
        self.last = None

    def owner(self, letter: int) -> str:
        """Who turns this letter now. Somebody who has gone lends theirs to
        the others, and has it back the moment they return."""
        here = [p.id for p in self.room.present_players()]
        seat = self.dealt[letter]
        return seat if seat in here or not here else here[letter % len(here)]

    def everyone_submitted(self):
        return False                       # a board ends when it is joined, or on time

    def handle_action(self, player_id, action, data):
        if action != "turn" or self.phase != "turn":
            return
        letter = data.get("letter")
        if letter not in list(LETTERS[:len(self.dealt)]):
            return
        j = LETTERS.index(letter)
        if self.owner(j) != player_id:
            return
        before = len(set(self.colours))
        self._turn(j)
        self.turns_left -= 1
        after = len(set(self.colours))
        self.last = {"letter": letter, "by": self.room.player(player_id).name,
                     "did": "joined" if after < before else "split" if after > before else "same"}
        if after == 1:
            self.joined = True
            self.wins += 1
            self.enter_phase("done")
        elif self.turns_left == 0:
            self._lay_out()
            self.springs += 1
            self.deadline -= SPRING_COST

    def _turn(self, j: int):
        self.knots = turn(self.knots, self.board["groups"][j])
        self.colours = paint(trace(self.board["n"], self.knots), self.colours)

    def resolve_phase(self, phase):
        if phase == "look":
            return "turn"
        if phase == "turn":                # out of time: show how it goes
            self._lay_out()
            for j in self.board["answer"]:
                self._turn(j)
            return "done"
        return None

    # ---- what each screen is told ------------------------------------------------

    def _view(self) -> dict:
        names = {p.id: p.name for p in self.room.players}
        letters = []
        for j, group in enumerate(self.board["groups"]):
            who = self.owner(j)
            letters.append({"letter": LETTERS[j], "at": group, "owner": who, "name": names.get(who, "")})
        view = {
            "n": self.board["n"], "knots": self.knots, "colours": self.colours,
            "threads": len(set(self.colours)), "letters": letters,
            "turnsLeft": self.turns_left, "springs": self.springs, "springCost": SPRING_COST,
            "last": self.last, "wins": self.wins, "target": self.target, "joined": self.joined,
        }
        if self.phase in ("done", "final"):
            view["answer"] = [LETTERS[j] for j in self.board["answer"]]
        return view

    def public_state(self):
        return {**self.base_public(), **self._view()}

    def private_state(self, player_id):
        # The whole pattern goes to the phones too, so a room without a TV can
        # still play. What a phone may turn is all that differs.
        view = self._view()
        return {**self.base_private(player_id), **view, "totalRounds": self.total_rounds,
                "mine": [x["letter"] for x in view["letters"] if x["owner"] == player_id]}

    def results(self):
        score = self.wins if self.wins >= self.target else 0
        return self.ranked_results({p.id: score for p in self.room.players})


ENGINES = {"shared_kolam": SharedKolamEngine}
