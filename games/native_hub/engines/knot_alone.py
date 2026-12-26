"""Knot Alone: one knot of loose ropes, and everybody holds a piece of it.

The ropes lie in a tray, over and under each other like real ones. Each has a
screw at one end and can be held anywhere along it and dragged anywhere. A rope
that nothing crosses winds back into its screw, and the knot is free when they
have all gone.

Each phone pulls only its own ropes, all at the same time. The host picks how
to win:

  together  one knot for the room. Free more than half of them and everybody wins.
  race      two teams get the same knot side by side; the first to free it takes
            the round, and the first team to more than half the rounds wins.

There is no clock while people untangle. A table that is stuck votes to start
the knot again or to skip it, and more than half have to agree.

How a rope bends and catches is worked out on a phone (static/play/js/ropes/sim.js),
sixty times a second, which is far more than this server could do for every
room. So one phone round each knot is its keeper:

  * whoever takes hold of a rope while nobody is keeping becomes the keeper;
  * everybody else sends where their finger is, and the server passes it on;
  * the keeper sends how the ropes lie, and the server passes that on;
  * when the last hand has let go and the ropes lie still, nobody keeps it;
  * a keeper that goes quiet is replaced by somebody else with a hand on a rope.

The server decides who may hold which rope, and that a rope is really clear
before it goes. The boards are in static/play/js/ropes/boards.json, found and
solved by tools/ropes.
"""

from __future__ import annotations

import base64
import json
import math
import random
import struct
import time
from dataclasses import dataclass, field
from pathlib import Path

from games import teams as room_teams
from games.native_hub import options
from games.native_hub.engines._bases import RoundBasedEngine

FILE = Path(__file__).resolve().parents[3] / "static" / "play" / "js" / "ropes" / "boards.json"

#: Ropes on each knot, from the first; later ones repeat the last. A big table
#: gets more, so that everybody holds one.
LEVELS = {"easy": (4, 4, 5, 5, 6), "normal": (4, 5, 6, 7, 8), "hard": (6, 7, 8, 8, 8)}
MOST = 8
VOTES = ("again", "skip")
#: Nobody has touched the ropes for this long, so the table has gone: move on.
IDLE_SECONDS = 240
#: A keeper sends ten times a second. After this long without a word, somebody
#: else keeps the knot.
QUIET_SECONDS = 1.5
#: The tray, in the units of sim.js, and the highest a rope is ever lifted.
WIDE, HIGH, UP = 100, 126, 40


# ---- a board -------------------------------------------------------------------

def unpack(text) -> list | None:
    """A rope as it travels: base64 of x, y and z for each point, in hundredths.
    None when it isn't one."""
    try:
        raw = base64.b64decode(text, validate=True)
        values = struct.unpack(f"<{len(raw) // 2}h", raw)
    except (TypeError, ValueError, struct.error):
        return None
    if not values or len(values) % 3:
        return None
    return [(values[i] / 100, values[i + 1] / 100, values[i + 2] / 100) for i in range(0, len(values), 3)]


def pack(points) -> str:
    values = [round(v * 100) for point in points for v in point]
    return base64.b64encode(struct.pack(f"<{len(values)}h", *values)).decode()


@dataclass(frozen=True)
class Board:
    ropes: list            # each rope's points, (x, y, z)
    screws: list           # (first end, last end): the ends that never move
    best: int              # the pulls that are known to be enough
    answer: list           # (rope, point, x, y)


def read_board(saved: dict) -> Board:
    return Board([unpack(rope["p"]) for rope in saved["r"]],
                 [tuple(end == "1" for end in rope["s"]) for rope in saved["r"]],
                 saved["b"], [tuple(move) for move in saved["m"]])


def _load() -> dict[int, list]:
    return {int(size): kept for size, kept in json.loads(FILE.read_text(encoding="utf-8"))["rooms"].items()}


ROOMS = _load()


def turned(board: Board, way: int) -> Board:
    """The same board seen another way round: one of four."""
    def place(x, y):
        return (WIDE - x if way & 1 else x), (HIGH - y if way & 2 else y)
    return Board([[(*place(x, y), z) for x, y, z in rope] for rope in board.ropes], board.screws, board.best,
                 [(rope, point, *place(x, y)) for rope, point, x, y in board.answer])


def _cross(a, b, c, d) -> bool:
    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0


def crossings(one: list, other: list) -> int:
    """How often two ropes cross, seen from above."""
    count = 0
    for a, b in zip(one, one[1:]):
        for c, d in zip(other, other[1:]):
            # Pieces are three long, so most pairs are nowhere near each other.
            if abs(a[0] - c[0]) < 9 and abs(a[1] - c[1]) < 9 and _cross(a, b, c, d):
                count += 1
    return count


@dataclass
class Hand:
    """A finger on a rope: which point of it, and where it is being taken."""

    rope: int
    point: int
    x: float
    y: float
    auto: bool = False     # a bot's: the keeper's phone moves it there and lets go


@dataclass
class Knot:
    """How a board lies now."""

    board: Board
    ropes: list = field(default_factory=list)
    gone: list = field(default_factory=list)
    pulls: int = 0
    followed: int = 0      # how much of the known answer it has had, or -1 once it goes another way
    resets: int = -1       # how often the table started it again

    def __post_init__(self):
        self.reset()

    def reset(self):
        self.ropes = [list(rope) for rope in self.board.ropes]
        self.gone = [False] * len(self.ropes)
        self.pulls = self.followed = 0
        self.resets += 1

    def left(self) -> int:
        return self.gone.count(False)

    def free(self) -> bool:
        return all(self.gone)

    def clear(self, rope: int) -> bool:
        """Nothing that is still in the tray crosses it."""
        return not any(crossings(self.ropes[rope], self.ropes[other])
                       for other, gone in enumerate(self.gone) if other != rope and not gone)

    def lay(self, rope: int, points) -> bool:
        """Takes a rope as the keeper sent it, if it can be that rope: the same
        points, inside the tray, with its screws where they were."""
        was = self.board.ropes[rope]
        if points is None or len(points) != len(was):
            return False
        if not all(-1 <= x <= WIDE + 1 and -1 <= y <= HIGH + 1 and 0 <= z <= UP for x, y, z in points):
            return False
        for at, screwed in zip((0, -1), self.board.screws[rope]):
            if screwed and math.dist(points[at][:2], was[at][:2]) > 0.5:
                return False
        self.ropes[rope] = points
        return True


# ---- the game --------------------------------------------------------------------

@dataclass
class Side:
    """The people round one knot: the whole room, or a team in a race."""

    name: str
    colour: str
    members: list
    knot: Knot | None = None
    dealt: list = field(default_factory=list)       # rope -> who holds it
    hands: dict = field(default_factory=dict)       # player -> Hand
    keeper: str = ""
    heard: float = 0.0                              # when the keeper last sent anything
    last: dict | None = None
    asks: dict = field(default_factory=dict)        # player -> "again" or "skip"
    wins: int = 0

    def let_go(self):
        self.hands, self.keeper = {}, ""


def _number(value, low, high) -> float | None:
    if type(value) not in (int, float) or not low <= value <= high:       # NaN is never in between
        return None
    return float(value)


class KnotAloneEngine(RoundBasedEngine):
    game_id = "knot_alone"
    min_players = 2
    max_players = MOST
    late_join = True
    first_phase = "look"
    phase_seconds = {"look": 5, "free": 0, "done": 7}
    first_look = 10                                  # the first knot is where a table learns it
    #: These go round as small frames, many times a second, and not as the
    #: whole board (broadcast.push_frames).
    light_actions = frozenset({"hold", "drag", "drop", "lay"})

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
        self.frames: list = []

    @property
    def target(self) -> int:
        """Knots to free, or rounds to take: more than half."""
        return self.total_rounds // 2 + 1

    @property
    def bot_step(self) -> str:
        # A team of bots alone has nobody else to set it going again.
        return ":".join(f"{side.knot.pulls}-{bool(side.hands)}-{0 if self._someone(side) else int(time.time() / 4)}"
                        for side in self.sides)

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
            ids.sort(key=self._is_bot)               # people first, so that each team has a phone
            sides = [Side(name, colour, ids[i::2]) for i, (name, colour) in enumerate(room_teams.TEAM_STYLES[:2])]
        return sides

    def _is_bot(self, player_id: str) -> bool:
        return self.room.player(player_id).is_bot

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
        board = turned(read_board(ROOMS[count][pick]), self.rng.randrange(4))
        needed = list(dict.fromkeys(move[0] for move in board.answer))
        rest = [i for i in range(count) if i not in needed]
        for side in self.sides:
            side.knot = Knot(board)
            side.last, side.asks = None, {}
            side.let_go()
            # The ropes of the known answer go round the table first, so that
            # they land in different hands.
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
        return False                                 # a knot ends when it is free, not when all have pulled

    def tick(self, dt):
        for side in self.sides:
            self._replace_keeper(side)
        if self.phase == "free" and time.time() - self.touched > IDLE_SECONDS:
            self._skip()
        else:
            super().tick(dt)

    def owner(self, side: Side, rope: int) -> str:
        """Who pulls this rope now. Somebody who has gone lends theirs to the
        others round the knot, and has them back on returning."""
        here = self.present(side)
        holder = side.dealt[rope]
        return holder if holder in here or not here else here[rope % len(here)]

    # ---- hands and the keeper

    def handle_action(self, player_id, action, data):
        side = self.side_of(player_id)
        if self.phase != "free" or side is None:
            return
        if action in self.light_actions:
            getattr(self, "_" + action)(side, player_id, data)
        elif action == "ask" and data.get("for") in VOTES:
            wish = data["for"]
            if side.asks.get(player_id) == wish:     # a second tap takes it back
                del side.asks[player_id]
            else:
                side.asks[player_id] = wish
            self._count(side, wish)

    def _hold(self, side, player_id, data):
        rope, point = data.get("rope"), data.get("point")
        x, y = _number(data.get("x"), -50, 200), _number(data.get("y"), -50, 200)
        knot = side.knot
        if (type(rope) is not int or type(point) is not int or x is None or y is None
                or not 0 <= rope < len(knot.ropes) or not 0 <= point < len(knot.ropes[rope])
                or knot.gone[rope] or self.owner(side, rope) != player_id or player_id in side.hands):
            return
        auto = self._is_bot(player_id)
        step = knot.followed
        knot.followed = step + 1 if 0 <= step < len(knot.board.answer) and knot.board.answer[step] == (rope, point, x, y) else -1
        if auto and not self._someone(side):
            self._bots_alone(side, rope)
            return
        side.hands[player_id] = Hand(rope, point, x, y, auto)
        side.asks = {}                               # somebody is on it, so nobody is stuck
        side.last = {"rope": rope, "by": self.room.player(player_id).name, "id": (side.last or {}).get("id", 0) + 1}
        knot.pulls += 1
        self.touched = time.time()
        if not side.keeper:
            self._keep(side, self._someone(side) if auto else player_id)
        self._tell(side, hands=True)

    def _bots_alone(self, side, rope):
        """A team of bots has no phone to work its ropes out: every second pull
        frees one."""
        knot = side.knot
        knot.pulls += 1
        knot.gone[rope] = knot.pulls % 2 == 0
        self.touched = time.time()
        self._freed(side)

    def _freed(self, side) -> bool:
        if side.knot.free():
            self.winner = self.sides.index(side)
            side.wins += 1
            self.enter_phase("done")
        return side.knot.free()

    def _drag(self, side, player_id, data):
        hand = side.hands.get(player_id)
        x, y = _number(data.get("x"), -50, 200), _number(data.get("y"), -50, 200)
        if hand is None or x is None or y is None:
            return
        hand.x, hand.y = x, y
        if side.keeper != player_id:                 # only the keeper needs to know, and it knows its own
            self.frames.append(([side.keeper], self._frame(side, hands=True)))

    def _drop(self, side, player_id, data):
        if side.hands.pop(player_id, None) is not None:
            self._tell(side, hands=True)

    def _lay(self, side, player_id, data):
        """The keeper says how the ropes lie."""
        ropes, gone = data.get("ropes"), data.get("gone")
        if player_id != side.keeper or not isinstance(ropes, dict):
            return
        knot, moved = side.knot, []
        side.heard = self.touched = time.time()
        for key, text in ropes.items():
            rope = int(key) if isinstance(key, str) and key.isdigit() and len(key) < 3 else -1
            if 0 <= rope < len(knot.ropes) and not knot.gone[rope] and knot.lay(rope, unpack(text)):
                moved.append(rope)
        for rope in gone if isinstance(gone, list) else []:
            if type(rope) is int and 0 <= rope < len(knot.ropes) and not knot.gone[rope] and knot.clear(rope):
                knot.gone[rope] = True
                side.hands = {pid: hand for pid, hand in side.hands.items() if hand.rope != rope}
        for bot in data.get("done") if isinstance(data.get("done"), list) else []:
            if isinstance(bot, str) and bot in side.hands and side.hands[bot].auto:
                del side.hands[bot]                  # its pull has been made
        if data.get("rest") is True and not side.hands:
            side.keeper = ""
        if not self._freed(side):
            self._tell(side, ropes=moved)

    def _someone(self, side: Side, but: str = "") -> str:
        """Somebody with a phone: with a hand on a rope if there is one."""
        people = [pid for pid in self.present(side) if pid != but and not self._is_bot(pid)]
        return next((pid for pid in people if pid in side.hands), people[0] if people else "")

    def _keep(self, side: Side, player_id: str):
        side.keeper, side.heard = player_id, time.time()

    def _replace_keeper(self, side: Side):
        if side.keeper and time.time() - side.heard > QUIET_SECONDS:
            side.hands.pop(side.keeper, None)
            following = self._someone(side, but=side.keeper) if side.hands else ""
            if following:
                self._keep(side, following)
            else:
                side.let_go()

    # ---- frames: what changes many times a second

    def _frame(self, side: Side, ropes=(), hands=False) -> dict:
        knot = side.knot
        frame = {"side": self.sides.index(side), "deal": self._deal(side), "keeper": side.keeper,
                 "gone": list(knot.gone), "ropes": {str(rope): pack(knot.ropes[rope]) for rope in ropes}}
        if hands:
            frame["hands"] = self._hands_view(side)
        return frame

    def _deal(self, side: Side) -> str:
        """Changes when the ropes are laid out anew."""
        return f"{self.round}-{side.knot.resets}"

    def _tell(self, side: Side, ropes=(), hands=False):
        """To everybody round the knot, and the TV (None). The keeper knows how
        the ropes lie: it said so itself."""
        who = [pid for pid in self.present(side) if hands or pid != side.keeper]
        self.frames.append(([*who, None], self._frame(side, ropes, hands)))

    def take_frames(self) -> list:
        frames, self.frames = self.frames, []
        return frames

    # ---- voting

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
            side.let_go()
            side.last, side.asks = None, {}
            self.touched = time.time()

    def _skip(self):
        """Nobody takes this one: the ropes wind in by themselves."""
        self.skipped = True
        for side in self.sides:
            side.knot.gone = [True] * len(side.knot.gone)
            side.let_go()
            side.last = None
        self.enter_phase("done")

    def on_player_leave(self, player_id):
        super().on_player_leave(player_id)
        side = self.side_of(player_id)
        if side is not None:
            side.asks.pop(player_id, None)
            side.hands.pop(player_id, None)
            if side.keeper == player_id:
                side.heard = 0.0                     # the next tick finds somebody else
                self._replace_keeper(side)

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

    def _hands_view(self, side: Side) -> list:
        return [{"id": pid, "rope": hand.rope, "point": hand.point, "x": hand.x, "y": hand.y, "auto": hand.auto}
                for pid, hand in side.hands.items()]

    def _side_view(self, side: Side) -> dict:
        names = {p.id: p.name for p in self.room.players}
        knot, ropes = side.knot, []
        for i, points in enumerate(knot.ropes):
            who = self.owner(side, i)
            ropes.append({"points": pack(points), "gone": knot.gone[i], "screws": list(knot.board.screws[i]),
                          "owner": who, "name": names.get(who, ""), "colour": self._colour(who)})
        return {"team": side.name, "teamColour": side.colour, "wins": side.wins, "ropes": ropes, "left": knot.left(),
                "pulls": knot.pulls, "last": side.last, "deal": self._deal(side), "keeper": side.keeper,
                "hands": self._hands_view(side)}

    def _asks_view(self, side: Side) -> dict:
        out = {}
        for wish in VOTES:
            asked, need = self._asking(wish, [side] if wish == "again" else self.sides)
            out[wish] = {"asked": asked, "need": need}
        return out

    def _view(self) -> dict:
        return {"race": self.race, "best": self.sides[0].knot.board.best, "target": self.target,
                "winner": self.winner, "skipped": self.skipped}

    def public_state(self):
        return {**self.base_public(), **self._view(), "sides": [self._side_view(side) for side in self.sides]}

    def private_state(self, player_id):
        # The whole knot goes to the phones, so a room without a TV can play.
        # What a phone may pull is all that differs.
        side = self.side_of(player_id) or self.sides[0]
        view = self._side_view(side)
        rivals = [{"team": other.name, "left": other.knot.left(), "wins": other.wins}
                  for other in self.sides if other is not side]
        return {**self.base_private(player_id), **self._view(), "totalRounds": self.total_rounds, "side": view,
                "me": player_id, "sideIndex": self.sides.index(side),
                "won": self.winner is not None and self.sides[self.winner] is side, "rivals": rivals,
                "mine": [i for i, rope in enumerate(view["ropes"]) if rope["owner"] == player_id and not rope["gone"]],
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
