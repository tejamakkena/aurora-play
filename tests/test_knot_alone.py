"""Knot Alone: loose ropes, one phone that works them out, and hands on all the others."""

import json
import math
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from games.native_hub import bots
from games.native_hub.engines import knot_alone as ka
from games.native_hub.engines.knot_alone import Knot, KnotAloneEngine as Engine, crossings, pack, read_board, turned, unpack
from tests.test_native_engines import _NullBroadcaster
from tools import demo_states
from utils.room_manager import RoomRegistry, RoomState

ROOT = Path(__file__).resolve().parents[1]
ROPES = ROOT / "static" / "play" / "js" / "ropes"
SAVED = json.loads((ROPES / "boards.json").read_text(encoding="utf-8"))
ALL = SAVED["levels"] + [board for size in SAVED["rooms"].values() for board in size]


class Clock:
    """Time that only passes when a test says so."""

    def __init__(self, monkeypatch):
        self.now = 1000.0
        monkeypatch.setattr(ka.time, "time", lambda: self.now)


@pytest.fixture
def clock(monkeypatch):
    return Clock(monkeypatch)


def table(players=4, seed=1, bot_seats=0, teams=None, free=True, **picked):
    room = RoomRegistry().create("knot_alone")
    room.options.update(picked)
    for i in range(players):
        room.add_player(f"p{i}", f"P{i}", f"s{i}")
    for _ in range(bot_seats):
        room.add_bot()
    if teams:
        room.teams = {"teams": teams}
    engine = room.engine = Engine(room, _NullBroadcaster())
    engine.rng = random.Random(seed)
    room.state = RoomState.PLAYING
    engine.start(list(room.players))
    while free and engine.phase != "free":
        engine.advance()
    return engine


def mine(engine, pid, side=0):
    """A rope this person holds."""
    side = engine.sides[side]
    return next(i for i, gone in enumerate(side.knot.gone) if not gone and engine.owner(side, i) == pid)


def hold(engine, pid, side=0, rope=None, **other):
    rope = mine(engine, pid, side) if rope is None else rope
    engine.handle_action(pid, "hold", {"rope": rope, "point": 5, "x": 50, "y": 60.5, **other})
    return rope


def lay(engine, pid, ropes=None, **other):
    engine.handle_action(pid, "lay", {"ropes": ropes or {}, "gone": [], "done": [], "rest": False, **other})


def apart(knot, rope):
    """That rope in a heap on its own screw, out of everybody's way."""
    points = [list(p) for p in knot.board.ropes[rope]]
    x, y = points[0 if knot.board.screws[rope][0] else -1][:2]
    return pack([(x, y, 2.1)] * len(points))


def clear(engine, side=0):
    """The keeper finds every rope clear."""
    it = engine.sides[side]
    pid = next(p for p in it.members if not engine._is_bot(p))
    hold(engine, pid, side)
    count = range(len(it.knot.ropes))
    lay(engine, it.keeper, {str(i): apart(it.knot, i) for i in count}, gone=list(count))


# ---- the boards ---------------------------------------------------------------------

def test_there_are_a_hundred_levels_and_eight_boards_for_every_size_of_room():
    assert len(SAVED["levels"]) == 100 == SAVED["sets"][-1]["last"]
    assert [part["title"] for part in SAVED["sets"]] == ["Learn", "Woven", "Crowded", "Knotted", "Expert"]
    assert {size: len(kept) for size, kept in SAVED["rooms"].items()} == dict.fromkeys("45678", 8)
    assert len({json.dumps(board["r"]) for board in ALL}) == len(ALL)
    assert all(board["g"] - board["b"] in (0, 1) for board in ALL)
    sizes = [len(board["r"]) for board in SAVED["levels"]]
    assert sizes == sorted(sizes), "the levels get more ropes and never fewer"


def test_every_rope_lies_in_the_tray_and_is_in_the_knot():
    for size, kept in SAVED["rooms"].items():
        for board in map(read_board, kept):
            assert len(board.ropes) == int(size) and board.best == len(board.answer) >= 2
            assert all(sorted(screws) == [False, True] for screws in board.screws), "each has an end to pull"
            knot = Knot(board)
            for rope, points in enumerate(board.ropes):
                assert knot.lay(rope, points) and not knot.clear(rope)


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
@pytest.mark.parametrize("part", range(4))
def test_the_known_answer_clears_every_board(part):
    """Replayed by the same steps the phones take, and the last pull is needed."""
    script = """
const { Sim, Hand } = require(process.argv[1]), all = JSON.parse(require('fs').readFileSync(0));
const read = (b) => new Sim(b.r.map((r) => { const raw = Buffer.from(r.p, 'base64'), pts = [];
  for (let i = 0; i < raw.length; i += 6) pts.push([raw.readInt16LE(i) / 100, raw.readInt16LE(i + 2) / 100, raw.readInt16LE(i + 4) / 100]);
  return { screws: [...r.s].map((s) => s === '1'), pts }; }));
const run = (b, moves) => { const sim = read(b), h = new Hand(sim, moves); while (h.step()) sim.wind(); return sim.clear(); };
process.stdout.write(JSON.stringify(all.map((b) => [run(b, b.m), run(b, b.m.slice(0, -1))])));"""
    boards = ALL[part::4]
    out = subprocess.run(["node", "-e", script, str(ROPES / "sim.js")], input=json.dumps(boards),
                         capture_output=True, text=True, check=True)
    assert json.loads(out.stdout) == [[True, False]] * len(boards)


def test_a_rope_travels_as_it_is():
    points = [(1.25, 99.5, 2.1), (-0.5, 0, 9.99)]
    assert unpack(pack(points)) == points
    for wrong in (None, 7, "", "!", "AAA=", pack(points)[:-4]):
        assert unpack(wrong) is None


def test_a_board_turned_round_is_the_same_knot():
    board = read_board(SAVED["rooms"]["5"][0])
    for way in range(4):
        other = turned(board, way)
        assert [crossings(a, b) for a in other.ropes for b in other.ropes] == [crossings(a, b) for a in board.ropes for b in board.ropes]
        assert turned(other, way).answer == [pytest.approx(move) for move in board.answer]


# ---- dealing ------------------------------------------------------------------------

@pytest.mark.parametrize("players", range(2, 9))
def test_everybody_holds_a_rope(players):
    engine = table(players, level="easy")
    owners = {rope["owner"] for rope in engine.public_state()["sides"][0]["ropes"]}
    assert owners == {f"p{i}" for i in range(players)}
    assert all(engine.private_state(f"p{i}")["mine"] for i in range(players))


def test_knots_grow_and_do_not_come_back():
    engine = table(2, level="hard")
    sizes, seen = [], []
    while not engine.is_over():
        sizes.append(len(engine.sides[0].knot.ropes))
        seen.append(json.dumps(engine.sides[0].knot.board.best) + str(sizes[-1]) + str(len(engine.seen)))
        clear(engine)
        engine.advance()
        if not engine.is_over():
            engine.advance()
    assert sizes == [6, 7, 8, 8, 8] and len(engine.seen) == 5
    engine.seen = {(8, i) for i in range(8)}
    engine.round = 5
    engine.start_round()                                 # all of them played: any of them again
    assert len(engine.sides[0].knot.ropes) == 8


# ---- hands and the keeper -----------------------------------------------------------

def test_whoever_pulls_first_keeps_the_knot(clock):
    engine = table()
    side = engine.sides[0]
    engine.take_frames()
    rope = hold(engine, "p1")
    assert side.keeper == "p1" and side.knot.pulls == 1 and side.last["by"] == "P1"
    (who, frame), = engine.take_frames()
    assert set(who) == {"p0", "p1", "p2", "p3", None}
    assert frame["keeper"] == "p1" and frame["hands"] == [{"id": "p1", "rope": rope, "point": 5, "x": 50, "y": 60.5, "auto": False}]

    hold(engine, "p2")
    assert side.keeper == "p1" and set(side.hands) == {"p1", "p2"}
    engine.take_frames()
    engine.handle_action("p2", "drag", {"x": 10, "y": 20})
    (who, frame), = engine.take_frames()
    assert who == ["p1"], "only the keeper needs to know where a finger is"
    assert frame["hands"][1]["x"] == 10
    engine.handle_action("p1", "drag", {"x": 1, "y": 2})
    assert engine.take_frames() == [], "and it knows its own"
    engine.handle_action("p1", "drop", {})
    engine.handle_action("p1", "drop", {})
    assert set(side.hands) == {"p2"} and side.keeper == "p1"
    engine.handle_action("p3", "drag", {"x": 1, "y": 2})      # nothing in that hand
    assert "p3" not in side.hands


def test_only_your_own_rope_and_only_one_at_a_time():
    engine = table()
    side = engine.sides[0]
    theirs = mine(engine, "p1")
    hold(engine, "p0", rope=theirs)
    own = mine(engine, "p0")
    for wrong in ({"rope": 99}, {"rope": "1"}, {"rope": True}, {"point": -1}, {"point": 999}, {"x": None}, {"y": "4"},
                  {"x": 1e9}, {"x": float("nan")}):
        hold(engine, "p0", **{"rope": own, **wrong})
    assert not side.hands and not side.keeper
    hold(engine, "p0")
    hold(engine, "p0")
    engine.handle_action("p0", "drag", {"x": "left", "y": 1})
    assert side.knot.pulls == 1 and side.hands["p0"].x == 50
    engine.handle_action("nobody", "hold", {"rope": own, "point": 1, "x": 1, "y": 1})
    assert set(side.hands) == {"p0"}


def test_the_keeper_says_how_the_ropes_lie():
    engine = table()
    side = engine.sides[0]
    rope = hold(engine, "p0")
    engine.take_frames()
    lay(engine, "p1", {str(rope): apart(side.knot, rope)})
    assert side.knot.ropes[rope] == side.knot.board.ropes[rope], "nobody else may"

    lay(engine, "p0", {str(rope): apart(side.knot, rope)})
    (who, frame), = engine.take_frames()
    assert who == ["p1", "p2", "p3", None] and list(frame["ropes"]) == [str(rope)]
    assert unpack(frame["ropes"][str(rope)]) == side.knot.ropes[rope] != side.knot.board.ropes[rope]
    shown = engine.public_state()["sides"][0]["ropes"][rope]["points"]
    assert shown == frame["ropes"][str(rope)]


def test_a_rope_can_only_lie_where_a_rope_can():
    engine = table()
    knot = engine.sides[0].knot
    rope = hold(engine, "p0")
    good = [list(p) for p in knot.ropes[rope]]
    screwed = 0 if knot.board.screws[rope][0] else -1
    outside = [list(p) for p in good]
    outside[5][0] = 130
    moved = [list(p) for p in good]
    moved[screwed][0] += 3 if moved[screwed][0] < 50 else -3
    for wrong in (pack(good[:-1]), pack(outside), pack(moved), "rubbish", None, 4):
        lay(engine, "p0", {str(rope): wrong, "x": wrong, "77": wrong})
        assert knot.ropes[rope] == knot.board.ropes[rope]
    engine.handle_action("p0", "lay", {"ropes": [1]})
    lay(engine, "p0", gone="all", done="all")
    assert engine.phase == "free" and knot.left() == len(knot.ropes)


def test_a_rope_goes_only_when_nothing_crosses_it():
    engine = table()
    side = engine.sides[0]
    rope = hold(engine, "p0")
    lay(engine, "p0", gone=[rope, 99, "1"])
    assert not any(side.knot.gone), "it is still in the knot"
    lay(engine, "p0", {str(rope): apart(side.knot, rope)}, gone=[rope])
    assert side.knot.gone[rope] and "p0" not in side.hands
    assert rope not in engine.private_state("p0")["mine"]
    hold(engine, "p0", rope=rope)
    assert not side.hands, "nothing to hold any more"


def test_nobody_keeps_a_knot_that_lies_still():
    engine = table()
    side = engine.sides[0]
    hold(engine, "p0")
    lay(engine, "p0", rest=True)
    assert side.keeper == "p0", "there is a hand on it"
    engine.handle_action("p0", "drop", {})
    lay(engine, "p0", rest=True)
    assert side.keeper == ""
    hold(engine, "p2")
    assert side.keeper == "p2"


def test_a_keeper_that_goes_quiet_is_replaced(clock):
    engine = table()
    side = engine.sides[0]
    hold(engine, "p0")
    hold(engine, "p1")
    clock.now += 1
    engine.tick(1)
    assert side.keeper == "p0"
    clock.now += 1
    engine.tick(1)
    assert side.keeper == "p1" and set(side.hands) == {"p1"}
    clock.now += 2
    engine.tick(1)
    assert side.keeper == "" and not side.hands, "and with nobody left it just lies there"

    hold(engine, "p0")
    hold(engine, "p1")
    engine.room.player("p0").left = True
    engine.room.player("p0").connected = False
    engine.on_player_leave("p0")
    assert side.keeper == "p1"
    engine.on_player_leave("p2")                          # not holding anything
    engine.on_player_leave("stranger")
    assert side.keeper == "p1"


def test_everybody_gone_from_the_table_moves_it_on(clock):
    engine = table()
    clock.now += ka.IDLE_SECONDS + 1
    engine.tick(1)
    assert engine.phase == "done" and engine.skipped


def test_ropes_of_somebody_who_left_are_lent_out():
    engine = table(3)
    side = engine.sides[0]
    theirs = [i for i, pid in enumerate(side.dealt) if pid == "p1"]
    engine.room.player("p1").left = True
    engine.room.player("p1").connected = False
    assert all(engine.owner(side, i) in ("p0", "p2") for i in theirs)


def test_a_latecomer_gets_a_rope_on_the_next_knot():
    engine = table(3)
    engine.room.add_player("late", "Late", "s9")
    engine.on_player_join(engine.room.player("late"))
    engine.on_player_join(engine.room.player("late"))
    assert engine.private_state("late")["mine"] == [] and engine.sides[0].members.count("late") == 1
    clear(engine)
    engine.advance()
    assert engine.private_state("late")["mine"]


# ---- how it ends --------------------------------------------------------------------

def test_a_free_table_wins_together():
    engine = table()
    for _ in range(3):
        clear(engine)
        assert engine.phase == "done" and engine.winner == 0
        assert engine.private_state("p0")["won"]
        engine.advance()
        if not engine.is_over():
            engine.advance()
    engine._skip()
    engine.advance()
    engine.advance()
    engine._skip()
    engine.advance()
    assert engine.is_over() and {row["rank"] for row in engine.results()} == {1}


def test_a_table_that_skips_too_many_loses():
    engine = table()
    while not engine.is_over():
        engine._skip()
        engine.advance()
        engine.advance()
    assert {row["score"] for row in engine.results()} == {0}


def test_more_than_half_start_it_again():
    engine = table()
    side = engine.sides[0]
    rope = hold(engine, "p0")
    lay(engine, "p0", {str(rope): apart(side.knot, rope)}, gone=[rope])
    before = engine.private_state("p1")["side"]["deal"]
    for pid in ("p1", "p2", "p2", "p2"):                   # a second tap takes it back
        engine.handle_action(pid, "ask", {"for": "again"})
    assert engine.private_state("p1")["asks"]["again"] == {"asked": 2, "need": 3} and side.knot.gone[rope]
    engine.handle_action("p3", "ask", {"for": "again"})
    assert not any(side.knot.gone) and side.knot.pulls == 0 and side.knot.ropes == side.knot.board.ropes
    assert engine.private_state("p1")["side"]["deal"] != before
    engine.handle_action("p1", "ask", {"for": "again"})
    hold(engine, "p0")
    assert side.asks == {}, "somebody is on it"
    engine.handle_action("p1", "ask", {"for": "pizza"})
    engine.handle_action("p1", "sing", {})
    assert side.asks == {}
    engine.handle_action("p1", "ask", {"for": "skip"})
    engine.on_player_leave("p1")
    assert side.asks == {}


def test_nothing_moves_before_the_look_is_over():
    engine = table(free=False)
    assert engine.phase == "look" and engine.seconds_left() == 10
    hold(engine, "p0")
    assert not engine.sides[0].hands


# ---- two teams ----------------------------------------------------------------------

def test_two_teams_race_on_the_same_knot():
    engine = table(5, mode="race")
    red, blue = engine.sides
    assert red.knot.board is blue.knot.board and sorted(red.members + blue.members) == [f"p{i}" for i in range(5)]
    hold(engine, blue.members[0], side=1)
    (who, frame), = engine.take_frames()
    assert frame["side"] == 1 and set(who) == {*blue.members, None}, "the other team hears nothing of it"
    clear(engine, 1) if not blue.hands else None
    lay(engine, blue.keeper, {str(i): apart(blue.knot, i) for i in range(len(blue.knot.ropes))}, gone=list(range(len(blue.knot.ropes))))
    assert engine.winner == 1 and engine.phase == "done"
    loser = engine.private_state(red.members[0])
    assert not loser["won"] and loser["rivals"] == [{"team": blue.name, "left": 0, "wins": 1}]
    for _ in range(2):
        engine.advance()
        engine.advance()
        clear(engine, 1)
    engine.advance()
    assert engine.is_over() and engine.round == 3, "it was decided"
    assert {row["playerID"] for row in engine.results() if row["rank"] == 1} == set(blue.members)


def test_a_tied_race_gets_one_more_knot():
    engine = table(4, mode="race")
    engine.total_rounds = 2
    for side in (0, 1):
        clear(engine, side)
        engine.sides[side].wins = 1
        engine.advance()
        if side == 0:
            engine.advance()
    assert not engine.is_over() and engine.total_rounds == 3

    engine.advance()
    engine._skip()                                         # the last one goes to nobody
    engine.advance()
    assert engine.is_over() and {row["score"] for row in engine.results()} == {0}


def test_a_race_uses_the_rooms_own_teams():
    teams = [{"name": "Cooks", "color": "red", "members": ["p0", "p3", "gone"]},
             {"name": "Kids", "color": "blue", "members": ["p1", "p2"]}]
    engine = table(4, mode="race", teams=teams)
    assert [side.name for side in engine.sides] == ["Cooks", "Kids"]
    assert engine.sides[0].members == ["p0", "p3"]


def test_only_a_team_starts_its_own_knot_again():
    engine = table(4, mode="race")
    red, blue = engine.sides
    hold(engine, red.members[0], 0)
    hold(engine, blue.members[0], 1)
    for pid in red.members:
        engine.handle_action(pid, "ask", {"for": "again"})
    assert red.knot.pulls == 0 and blue.knot.pulls == 1
    for pid in red.members:
        engine.handle_action(pid, "ask", {"for": "skip"})
    assert engine.phase == "free", "one team can't skip a race's knot"
    engine.handle_action(blue.members[0], "ask", {"for": "skip"})
    assert engine.phase == "done" and engine.skipped


# ---- bots ---------------------------------------------------------------------------

def test_a_bots_hand_is_moved_by_somebodys_phone(monkeypatch):
    monkeypatch.setattr(random, "random", lambda: 0.9)
    engine = table(1, bot_seats=1)
    side, bot = engine.sides[0], next(p.id for p in engine.room.players if p.is_bot)
    first = side.knot.board.answer[0]
    side.dealt[first[0]] = bot
    action, data = bots._policy_knot_alone(engine, bot)
    assert (action, tuple(data.values())) == ("hold", first), "it knows the way while the table is on it"
    engine.handle_action(bot, action, data)
    assert side.keeper == "p0" and side.hands[bot].auto and side.knot.followed == 1
    assert bots._policy_knot_alone(engine, bot) is None, "one hand at a time"
    lay(engine, "p0", done=[bot, "p0", 4])
    assert not side.hands

    hold(engine, "p0", rope=mine(engine, "p0"))
    lay(engine, "p0")
    assert side.knot.followed == -1
    data = bots._policy_knot_alone(engine, bot)[1]
    knot = side.knot
    assert data["point"] in (0, len(knot.ropes[data["rope"]]) - 1) and not knot.board.screws[data["rope"]][data["point"] != 0]
    assert 0 < data["x"] < ka.WIDE and 0 < data["y"] < ka.HIGH
    monkeypatch.setattr(random, "random", lambda: 0.1)
    assert bots._policy_knot_alone(engine, bot) is None, "it leaves some of it to people"
    monkeypatch.setattr(random, "random", lambda: 0.9)
    knot.gone = [True] * len(knot.gone)
    assert bots._policy_knot_alone(engine, bot) is None


def test_a_team_of_bots_gets_there_without_a_phone(monkeypatch, clock):
    random.seed(3)
    engine = table(1, bot_seats=1, mode="race")
    side = next(at for at, side in enumerate(engine.sides) if engine._is_bot(side.members[0]))
    bot, step = engine.sides[side].members[0], engine.bot_step
    clock.now += 5
    assert engine.bot_step != step, "nobody else would set it going again"
    for _ in range(200):
        choice = bots._policy_knot_alone(engine, bot)
        if choice:
            engine.handle_action(bot, *choice)
    assert engine.winner == side and engine.sides[side].knot.pulls == 2 * len(engine.sides[side].knot.ropes)


# ---- the screens --------------------------------------------------------------------

def test_the_pictures_ci_takes_use_todays_fields():
    saved = json.loads((ROOT / "ios" / "demo-states" / "knot_alone.json").read_text(encoding="utf-8"))
    assert saved == demo_states.build("knot_alone")


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_a_phone_and_the_server_agree_on_what_crosses_what():
    boards = ALL[::6]
    script = """
const S = require(process.argv[1]), all = JSON.parse(require('fs').readFileSync(0));
process.stdout.write(JSON.stringify(all.map((ropes) => { const sim = new S.Sim(ropes.map((pts) => ({ pts, screws: [1, 0] })));
  return ropes.map((_, i) => sim.cross.filter((c) => c.a !== c.b && (c.a === i || c.b === i)).length); })));"""
    ropes = [read_board(board).ropes for board in boards]
    out = subprocess.run(["node", "-e", script, str(ROPES / "sim.js")], input=json.dumps(ropes), capture_output=True, text=True, check=True)
    assert json.loads(out.stdout) == [[sum(crossings(one, other) for other in board if other is not one) for one in board]
                                      for board in ropes]


def test_the_tray_is_as_big_on_every_side():
    sim = (ROPES / "sim.js").read_text(encoding="utf-8")
    assert f"var W = {ka.WIDE}, H = {ka.HIGH}," in sim
    swift = (ROOT / "ios" / "Shared" / "Views" / "RopeView.swift").read_text(encoding="utf-8")
    assert f"static let size = CGSize(width: {ka.WIDE}, height: {ka.HIGH})" in swift


def test_everybody_has_the_same_colour_on_every_screen():
    import re
    js = (ROOT / "static" / "play" / "js" / "games" / "ropes.js").read_text(encoding="utf-8")
    swift = (ROOT / "ios" / "Shared" / "Views" / "RopeView.swift").read_text(encoding="utf-8")
    listed = re.findall(r"\['(\w+)', '#(\w{6})'\]", js)
    assert re.findall(r'\("(\w+)", RopeInk\(0x(\w{6})\)\)', swift) == listed and len(listed) == ka.MOST


def test_the_app_carries_the_whole_tray():
    page = (ROPES / "native.html").read_text(encoding="utf-8")
    for name in ("sim.js", "view.js", "three.js", "tray.js"):
        assert f'src="{name}"' in page and (ROPES / name).exists()
    assert "- path: ../static/play/js/ropes" in (ROOT / "ios" / "project.yml").read_text(encoding="utf-8")


def test_a_screw_is_where_it_was():
    board = read_board(SAVED["rooms"]["4"][0])
    knot = Knot(board)
    rope = [list(p) for p in board.ropes[0]]
    end = 0 if board.screws[0][0] else -1
    rope[end][0] += 0.3
    assert knot.lay(0, rope) and math.dist(rope[end], board.ropes[0][end]) < 0.5
