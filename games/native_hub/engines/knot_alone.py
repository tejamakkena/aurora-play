"""Knot Alone: one knot of ropes, and everybody holds a piece of it.

Ropes lie across each other on a board of holes. A rope can move only while no
other lies over it: one of its ends goes to an empty hole, and the rope lands on
top of everything. The knot is free when no two ropes cross.

Each phone moves only its own ropes, all at the same time, so a rope is often
stuck under somebody else's and people have to talk. The host picks how to win:

  together  one knot for the room. Free more than half of them and everybody wins.
  race      two teams get the same knot side by side; the first to free it takes
            the round, and the first team to more than half the rounds wins.

There is no clock while people untangle. A table that is stuck votes to start
the knot again or to skip it, and more than half have to agree.

The boards are found beforehand by tools/rope_levels.cpp, because finding a
shortest answer is slow. How one is written down is in _rope_boards.py. The
phone's hundred levels for one follow the same rules (RopeBoard.swift).
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass, field

from games import teams as room_teams
from games.native_hub import options
from games.native_hub.engines._bases import RoundBasedEngine
from games.native_hub.engines._rope_boards import ROOMS

#: Ropes on each knot, from the first; later ones repeat the last. A big table
#: gets more, so that everybody holds one.
LEVELS = {"easy": (4, 4, 5, 5, 6), "normal": (4, 5, 6, 7, 8), "hard": (6, 7, 8, 8, 8)}
MOST = max(ROOMS)
VOTES = ("again", "skip")
#: Nobody has touched the ropes for this long, so the table has gone: move on.
IDLE_SECONDS = 240


# ---- a board -------------------------------------------------------------------

@dataclass(frozen=True)
class Board:
    holes: list            # [x, y], 0 to 100
    ropes: list            # (hole of end a, hole of end b), lowest first
    nailed: list           # (a, b): ends that never move
    best: int              # the fewest moves
    answer: list           # (rope, end, hole)


def read_board(text: str) -> Board:
    best, holes, ropes, answer = text.split()
    pairs = [rope.split("-") for rope in ropes.split(",")]
    moves = []
    for move in answer.split(","):
        end = "a" if "a" in move else "b"
        rope, hole = move.split(end)
        moves.append((int(rope), "ab".index(end), int(hole)))
    return Board([[int(v) / 10 for v in hole.split(",")] for hole in holes.split(";")],
                 [tuple(int(end.rstrip("!")) for end in pair) for pair in pairs],
                 [tuple(end.endswith("!") for end in pair) for pair in pairs], int(best), moves)


def turned(board: Board, way: int) -> Board:
    """The same board seen another way round: one of eight."""
    def place(x, y):
        x, y = (100 - x if way & 1 else x), (100 - y if way & 2 else y)
        return [round(v, 1) for v in ((y, x) if way & 4 else (x, y))]
    return Board([place(*hole) for hole in board.holes], board.ropes, board.nailed, board.best, board.answer)


def _cross(a, b, c, d) -> bool:
    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0


@dataclass
class Knot:
    """How a board stands now. ``order`` is the ropes from the lowest up."""

    board: Board
    ends: list = field(default_factory=list)
    order: list = field(default_factory=list)
    moves: int = 0

    def __post_init__(self):
        self.reset()

    def reset(self):
        self.ends = [list(pair) for pair in self.board.ropes]
        self.order = list(range(len(self.ends)))
        self.moves = 0

    def crosses(self, i: int, j: int) -> bool:
        holes = self.board.holes
        return _cross(*(holes[h] for h in (*self.ends[i], *self.ends[j])))

    def over(self, rope: int) -> list[int]:
        """The ropes lying on this one, the lowest first."""
        return [j for j in self.order[self.order.index(rope) + 1:] if self.crosses(rope, j)]

    def lit(self) -> list[int]:
        """The ropes that nothing crosses."""
        return [i for i in range(len(self.ends)) if not any(j != i and self.crosses(i, j) for j in self.order)]

    def crossings(self) -> int:
        return sum(self.crosses(i, j) for i in self.order for j in range(i))

    def free(self) -> bool:
        return not self.crossings()

    def empty(self) -> list[int]:
        used = {hole for pair in self.ends for hole in pair}
        return [i for i in range(len(self.board.holes)) if i not in used]

    def can(self, rope, end, hole) -> bool:
        """Checks what a phone sent, whatever it is."""
        if any(type(v) is not int for v in (rope, end, hole)) or not 0 <= rope < len(self.ends) or end not in (0, 1):
            return False
        return not self.board.nailed[rope][end] and hole in self.empty() and not self.over(rope)

    def move(self, rope: int, end: int, hole: int):
        self.ends[rope][end] = hole
        self.order.remove(rope)
        self.order.append(rope)
        self.moves += 1

    def solve(self):
        """The shortest answer, from how it was dealt."""
        self.reset()
        for move in self.board.answer:
            self.move(*move)


# ---- the game --------------------------------------------------------------------

@dataclass
class Side:
    """The people round one knot: the whole room, or a team in a race."""

    name: str
    colour: str
    members: list
    knot: Knot | None = None
    dealt: list = field(default_factory=list)       # rope -> who holds it
    last: dict | None = None
    asks: dict = field(default_factory=dict)        # player -> "again" or "skip"
    wins: int = 0


class KnotAloneEngine(RoundBasedEngine):
    game_id = "knot_alone"
    min_players = 2
    max_players = MOST
    late_join = True
    first_phase = "look"
    phase_seconds = {"look": 5, "free": 0, "done": 7}
    first_look = 10                                  # the first knot is where a table learns it

    def __init__(self, room, broadcaster):
        super().__init__(room, broadcaster)
        self.race = options.get(room, "mode") == "race"
        self.ropes = LEVELS[options.get(room, "level") or "normal"]
        self.rng = random.Random()
        self.sides: list[Side] = []
        self.seen: set = set()                       # boards already played tonight
        self.colours: dict[str, int] = {}
        self.winner: int | None = None               # which side freed this knot
        self.skipped = False
        self.touched = 0.0

    @property
    def target(self) -> int:
        """Knots to free, or rounds to take: more than half."""
        return self.total_rounds // 2 + 1

    @property
    def bot_step(self) -> str:
        return ":".join(str(side.knot.moves) for side in self.sides)

    def start(self, players):
        ids = [p.id for p in players]
        if self.race:
            self.sides = self._teams(ids)
        else:
            self.sides = [Side("", "", ids)]
        super().start(players)

    def _teams(self, ids: list[str]) -> list[Side]:
        """The room's own two teams when it has them, else a fair split."""
        made = (getattr(self.room, "teams", None) or {}).get("teams", [])
        if len(made) == 2 and all(any(pid in ids for pid in team["members"]) for team in made):
            sides = [Side(team["name"], team["color"], [pid for pid in team["members"] if pid in ids]) for team in made]
        else:
            self.rng.shuffle(ids)
            sides = [Side(name, colour, ids[i::2]) for i, (name, colour) in enumerate(room_teams.TEAM_STYLES[:2])]
        return sides

    def side_of(self, player_id: str) -> Side | None:
        return next((side for side in self.sides if player_id in side.members), None)

    def on_player_join(self, player):
        super().on_player_join(player)
        if self.side_of(player.id) is None:          # a latecomer holds a rope from the next knot
            min(self.sides, key=lambda side: len(side.members)).members.append(player.id)

    def present(self, side: Side) -> list[str]:
        here = {p.id for p in self.room.present_players()}
        return [pid for pid in side.members if pid in here]

    # ---- a round

    def start_round(self):
        biggest = max(len(self.present(side) or side.members) for side in self.sides)
        count = min(MOST, max(self.ropes[min(self.round, len(self.ropes)) - 1], biggest))
        fresh = [i for i in range(len(ROOMS[count])) if (count, i) not in self.seen] or list(range(len(ROOMS[count])))
        pick = self.rng.choice(fresh)
        self.seen.add((count, pick))
        board = turned(read_board(ROOMS[count][pick]), self.rng.randrange(8))
        needed = list(dict.fromkeys(rope for rope, _, _ in board.answer))
        rest = [i for i in range(count) if i not in needed]
        for side in self.sides:
            side.knot = Knot(board)
            side.last, side.asks = None, {}
            # The ropes of the shortest answer go round the table first, so
            # that they land in different hands.
            seats = self.present(side) or list(side.members)
            self.rng.shuffle(seats)
            self.rng.shuffle(rest)
            side.dealt = [""] * count
            for turn, rope in enumerate([*needed, *rest]):
                side.dealt[rope] = seats[turn % len(seats)] if seats else ""
        self.winner, self.skipped = None, False
        self.phase_seconds = {**type(self).phase_seconds,
                              "look": self.first_look if self.round == 1 else type(self).phase_seconds["look"]}
        super().start_round()

    def begin_phase(self, phase):
        self.touched = time.time()

    def everyone_submitted(self):
        return False                                 # a knot ends when it is free, not when all have moved

    def tick(self, dt):
        if self.phase == "free" and time.time() - self.touched > IDLE_SECONDS:
            self._skip()
        else:
            super().tick(dt)

    def owner(self, side: Side, rope: int) -> str:
        """Who moves this rope now. Somebody who has gone lends theirs to the
        others round the knot, and has them back on returning."""
        here = self.present(side)
        holder = side.dealt[rope]
        return holder if holder in here or not here else here[rope % len(here)]

    def handle_action(self, player_id, action, data):
        side = self.side_of(player_id)
        if self.phase != "free" or side is None:
            return
        if action == "move":
            rope, end, hole = (data.get(k) for k in ("rope", "end", "hole"))
            if side.knot.can(rope, end, hole) and self.owner(side, rope) == player_id:
                side.knot.move(rope, end, hole)
                side.last = {"rope": rope, "by": self.room.player(player_id).name, "id": side.knot.moves}
                side.asks = {}                       # it moved, so nobody is stuck
                self.touched = time.time()
                if side.knot.free():
                    self.winner = self.sides.index(side)
                    side.wins += 1
                    self.enter_phase("done")
        elif action == "ask" and data.get("for") in VOTES:
            wish = data["for"]
            if side.asks.get(player_id) == wish:     # a second tap takes it back
                del side.asks[player_id]
            else:
                side.asks[player_id] = wish
            self._count(side, wish)

    def _asking(self, wish: str, sides) -> tuple[int, int]:
        """How many ask for it, and how many it takes."""
        here = [pid for side in sides for pid in self.present(side)]
        return sum(side.asks.get(pid) == wish for side in sides for pid in self.present(side)), len(here) // 2 + 1

    def _count(self, side: Side, wish: str):
        # A team starts its own knot again; only everybody can skip a race's.
        asked, need = self._asking(wish, [side] if wish == "again" else self.sides)
        if asked < need:
            return
        if wish == "skip":
            self._skip()
        else:
            side.knot.reset()
            side.last, side.asks = None, {}
            self.touched = time.time()

    def _skip(self):
        """Nobody takes this one: show how it goes."""
        self.skipped = True
        for side in self.sides:
            side.knot.solve()
            side.last = None
        self.enter_phase("done")

    def on_player_leave(self, player_id):
        super().on_player_leave(player_id)
        side = self.side_of(player_id)
        if side is not None:
            side.asks.pop(player_id, None)

    def resolve_phase(self, phase):
        return "free" if phase == "look" else None

    def end_round(self):
        if self.race:
            top, other = sorted((side.wins for side in self.sides), reverse=True)
            if top >= self.target:                   # it is decided
                self.total_rounds = self.round
            elif self.round >= self.total_rounds and top == other and not self.skipped:
                self.total_rounds += 1               # one more settles a tie
        super().end_round()

    # ---- what each screen is told

    def _colour(self, player_id: str) -> int:
        """A colour for each person, the same all game."""
        return self.colours.setdefault(player_id, len(self.colours))

    def _side_view(self, side: Side) -> dict:
        names = {p.id: p.name for p in self.room.players}
        knot, ropes = side.knot, []
        for i, (a, b) in enumerate(knot.ends):
            who = self.owner(side, i)
            ropes.append({"ends": [a, b], "nailed": list(knot.board.nailed[i]), "owner": who,
                          "name": names.get(who, ""), "colour": self._colour(who)})
        return {"team": side.name, "teamColour": side.colour, "wins": side.wins, "ropes": ropes,
                "order": knot.order, "lit": len(knot.lit()), "moves": knot.moves, "last": side.last}

    def _asks_view(self, side: Side) -> dict:
        out = {}
        for wish in VOTES:
            asked, need = self._asking(wish, [side] if wish == "again" else self.sides)
            out[wish] = {"asked": asked, "need": need}
        return out

    def _view(self) -> dict:
        board = self.sides[0].knot.board
        return {"race": self.race, "holes": board.holes, "best": board.best, "target": self.target,
                "winner": self.winner, "skipped": self.skipped}

    def public_state(self):
        return {**self.base_public(), **self._view(), "sides": [self._side_view(side) for side in self.sides]}

    def private_state(self, player_id):
        # The whole knot goes to the phones, so a room without a TV can play.
        # What a phone may move is all that differs.
        side = self.side_of(player_id) or self.sides[0]
        view = self._side_view(side)
        rivals = [{"team": other.name, "lit": len(other.knot.lit()), "wins": other.wins}
                  for other in self.sides if other is not side]
        return {**self.base_private(player_id), **self._view(), "totalRounds": self.total_rounds, "side": view,
                "won": self.winner is not None and self.sides[self.winner] is side, "rivals": rivals,
                "mine": [i for i, rope in enumerate(view["ropes"]) if rope["owner"] == player_id],
                "asks": self._asks_view(side), "asking": side.asks.get(player_id, "")}

    def results(self):
        if self.race:
            top = max(side.wins for side in self.sides)
            won = [side for side in self.sides if side.wins == top]
            score = {pid: top for pid in won[0].members} if len(won) == 1 else {}
        else:
            wins = self.sides[0].wins
            score = {p.id: wins for p in self.room.players} if wins >= self.target else {}
        return self.ranked_results({p.id: score.get(p.id, 0) for p in self.room.players})


ENGINES = {"knot_alone": KnotAloneEngine}
