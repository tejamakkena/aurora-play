"""Knot Alone: knots that come free, ropes that wait their turn, and hands on every phone."""

import json
import random
import re
import shutil
import subprocess
from itertools import combinations
from pathlib import Path

import pytest

from games.native_hub import bots
from games.native_hub.engines import _rope_boards as boards, knot_alone as ka
from games.native_hub.engines.knot_alone import Knot, KnotAloneEngine as Engine, read_board
from tests.test_native_engines import _NullBroadcaster
from tools import demo_states, make_rope_levels as ladder
from utils.room_manager import RoomRegistry, RoomState

ROOT = Path(__file__).resolve().parents[1]
ROPES = ROOT / "ios" / "GameLabController" / "Views" / "PhonePlay" / "Ropes"
JS = ROOT / "static" / "play" / "js" / "games" / "ropes.js"
VIEW = ROOT / "ios" / "Shared" / "Views" / "RopeView.swift"
EVERY_BOARD = boards.LEVELS + [board for size in boards.ROOMS.values() for board in size]


def table(players=4, seed=1, bot_seats=0, teams=None, **picked):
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
    return engine


def dragging(engine):
    while engine.phase != "free":
        engine.advance()
    return engine


def drag(engine, move, side=0):
    rope, end, hole = move
    side = engine.sides[side]
    engine.handle_action(engine.owner(side, rope), "move", {"rope": rope, "end": end, "hole": hole})


def free(engine, side=0):
    dragging(engine)
    for move in engine.sides[side].knot.board.answer:
        drag(engine, move, side)


def least(knot):
    """The fewest ropes that have to move: every crossing needs one of its two."""
    pairs = [(i, j) for i, j in combinations(range(len(knot.ends)), 2) if knot.crosses(i, j)]
    return next(n for n in range(len(knot.ends) + 1)
                if any(all(i in some or j in some for i, j in pairs) for some in combinations(range(len(knot.ends)), n)))


def can_free(knot, moves):
    """Whether it comes free in this many moves."""
    if knot.free():
        return True
    if least(knot) > moves:
        return False
    for rope in list(knot.order):
        for end, hole in [(end, hole) for end in (0, 1) for hole in knot.empty()]:
            if knot.can(rope, end, hole):
                then = Knot(knot.board)
                then.ends, then.order = [list(pair) for pair in knot.ends], list(knot.order)
                then.move(rope, end, hole)
                if can_free(then, moves - 1):
                    return True
    return False


# ---- the boards ---------------------------------------------------------------

@pytest.mark.parametrize("text", EVERY_BOARD)
def test_every_board_is_tangled_and_its_answer_frees_it(text):
    board = read_board(text)
    knot = Knot(board)
    used = [hole for pair in board.ropes for hole in pair]
    assert len(used) == len(set(used)) and max(used) < len(board.holes)
    assert not any(all(pair) for pair in board.nailed), "a rope nailed at both ends can never move"
    assert not knot.free() and len(board.answer) == board.best
    for at, move in enumerate(board.answer):
        assert not knot.free(), "free before its last move"
        assert knot.can(*move), (at, move)
        knot.move(*move)
    assert knot.free() and len(knot.lit()) == len(board.ropes)


@pytest.mark.parametrize("text", [b for b in EVERY_BOARD if b.startswith(("1 ", "2 ", "3 "))][:30])
def test_no_board_can_be_done_in_fewer_moves_than_it_says(text):
    board = read_board(text)
    assert not can_free(Knot(board), board.best - 1)


@pytest.mark.parametrize("text", EVERY_BOARD)
def test_holes_are_easy_to_tell_apart_and_on_the_board(text):
    holes = read_board(text).holes
    assert all(5 <= v <= 95 for hole in holes for v in hole)
    assert min((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 for a, b in combinations(holes, 2)) > 8.4 ** 2           # a peg is 8.4 across


def test_no_two_boards_are_the_same():
    assert len(set(boards.LEVELS)) == 100
    assert all(len(set(size)) == len(size) >= 14 for size in boards.ROOMS.values())


def test_the_levels_build_up():
    assert [last for _, _, last in boards.SETS] == [10, 30, 55, 80, 100]
    ropes = [ladder.ropes(level) for level in boards.LEVELS]
    best = [int(level.split()[0]) for level in boards.LEVELS]
    assert ropes[0] == 2 and best[0] == 1
    assert max(ropes) == 9 and max(ropes[80:]) == 9
    for _, first, last in boards.SETS:
        assert best[first - 1:last] == sorted(best[first - 1:last])
    # An end is nailed down only once the set that explains it has begun.
    assert not any("!" in level for level in boards.LEVELS[:55])
    assert all("!" in level for level in boards.LEVELS[55:80])


@pytest.mark.parametrize("way", range(8))
def test_a_board_turned_round_has_the_same_answer(way):
    board = ka.turned(read_board(boards.ROOMS[6][0]), way)
    knot = Knot(board)
    assert not knot.free()
    for move in board.answer:
        assert knot.can(*move)
        knot.move(*move)
    assert knot.free()


# ---- one knot for the room -------------------------------------------------------

def test_freeing_more_than_half_wins_it_for_everybody():
    engine = table(4)
    while not engine.is_over():
        if engine.round <= engine.target:
            free(engine)
            assert engine.phase == "done" and engine.private_state("p0")["won"]
        else:
            dragging(engine)
            engine._skip()
        engine.advance()
    assert engine.sides[0].wins == engine.target
    assert {row["rank"] for row in engine.results()} == {1}
    assert all(row["score"] > 0 for row in engine.results())


def test_too_few_loses_it_for_everybody():
    engine = table(3)
    free(engine)
    while not engine.is_over():
        if engine.phase == "free":
            engine._skip()
        engine.advance()
    assert all(row["score"] == 0 and row["rank"] == 1 for row in engine.results())


def test_a_rope_waits_until_nothing_lies_on_it():
    engine = dragging(table(4))
    side = engine.sides[0]
    knot = side.knot
    buried = next(i for i in knot.order if knot.over(i))
    before = [list(pair) for pair in knot.ends]
    drag(engine, (buried, 0, knot.empty()[0]))
    assert knot.ends == before and side.last is None
    move = knot.board.answer[0]
    step = engine.bot_step
    drag(engine, move)
    assert engine.bot_step != step                                # every move is a fresh decision for a bot
    assert knot.ends[move[0]][move[1]] == move[2] and knot.order[-1] == move[0]
    assert side.last["rope"] == move[0] and side.last["id"] == 1


def test_moves_that_do_not_count():
    engine = table(4)
    side = engine.sides[0]
    rope, end, hole = side.knot.board.answer[0]
    drag(engine, (rope, end, hole))                               # still looking
    assert side.knot.moves == 0
    dragging(engine)
    owner = engine.owner(side, rope)
    other = next(p.id for p in engine.room.players if p.id != owner)
    engine.handle_action(other, "move", {"rope": rope, "end": end, "hole": hole})
    engine.handle_action("nobody", "move", {"rope": rope, "end": end, "hole": hole})
    for bad in ({}, {"rope": "0", "end": end, "hole": hole}, {"rope": 99, "end": end, "hole": hole},
                {"rope": rope, "end": 2, "hole": hole}, {"rope": rope, "end": end, "hole": 99},
                {"rope": True, "end": end, "hole": hole}, {"rope": rope, "end": end, "hole": side.knot.ends[0][0]}):
        engine.handle_action(owner, "move", bad)
    engine.handle_action(owner, "ask", {"for": "money"})
    engine.handle_action(owner, "dance", {})
    assert side.knot.moves == 0 and side.asks == {}


def test_a_nailed_end_stays():
    knot = Knot(read_board(boards.LEVELS[60]))
    rope, pair = next((i, pair) for i, pair in enumerate(knot.board.nailed) if any(pair))
    knot.order = [i for i in knot.order if i != rope] + [rope]        # nothing on it
    end = pair.index(True)
    assert not knot.can(rope, end, knot.empty()[0])
    assert knot.can(rope, 1 - end, knot.empty()[0])


@pytest.mark.parametrize("players", range(2, 9))
@pytest.mark.parametrize("level", ["easy", "normal", "hard"])
def test_everybody_holds_a_rope_on_every_knot(players, level):
    engine = table(players, level=level)
    while not engine.is_over():
        for p in engine.room.players:
            assert engine.private_state(p.id)["mine"], (engine.round, p.id)
        held = {engine.owner(engine.sides[0], move[0]) for move in engine.sides[0].knot.board.answer}
        assert len(held) >= min(players, len({m[0] for m in engine.sides[0].knot.board.answer}))
        dragging(engine)
        engine._skip()
        engine.advance()


def test_ropes_are_lent_while_somebody_is_away():
    engine = dragging(table(3))
    side = engine.sides[0]
    gone = engine.room.player("p1")
    theirs = [i for i in range(len(side.knot.ends)) if engine.owner(side, i) == "p1"]
    assert theirs
    gone.connected = False
    assert all(engine.owner(side, i) in ("p0", "p2") for i in theirs)
    gone.connected = True
    assert [i for i in range(len(side.knot.ends)) if engine.owner(side, i) == "p1"] == theirs


def test_a_latecomer_holds_a_rope_on_the_next_knot():
    engine = dragging(table(2))
    late = engine.room.add_player("p9", "Late", "s9")
    engine.on_player_join(late)
    engine.on_player_join(late)                                   # and back again
    assert engine.private_state("p9")["mine"] == []
    engine._skip()
    engine.advance()
    assert engine.private_state("p9")["mine"]


# ---- stuck -------------------------------------------------------------------------

def test_more_than_half_start_the_knot_again():
    engine = dragging(table(4))
    side = engine.sides[0]
    drag(engine, side.knot.board.answer[0])
    for pid in ("p0", "p1"):
        engine.handle_action(pid, "ask", {"for": "again"})
    assert side.knot.moves == 1
    assert engine.private_state("p0")["asks"]["again"] == {"asked": 2, "need": 3}
    assert engine.private_state("p0")["asking"] == "again"
    engine.handle_action("p1", "ask", {"for": "again"})           # changed their mind
    assert engine.private_state("p2")["asks"]["again"]["asked"] == 1
    for pid in ("p1", "p2"):
        engine.handle_action(pid, "ask", {"for": "again"})
    assert side.knot.moves == 0 and side.asks == {} and engine.phase == "free"
    assert side.knot.ends == [list(pair) for pair in side.knot.board.ropes]


def test_a_move_drops_the_votes_and_so_does_leaving():
    engine = dragging(table(4))
    side = engine.sides[0]
    engine.handle_action("p0", "ask", {"for": "skip"})
    engine.on_player_leave("p0")
    assert side.asks == {}
    engine.on_player_leave("nobody")
    engine.handle_action("p1", "ask", {"for": "skip"})
    drag(engine, side.knot.board.answer[0])
    assert side.asks == {}


def test_skipping_shows_how_it_comes_free_and_counts_for_nobody():
    engine = dragging(table(3))
    for pid in ("p0", "p1"):
        engine.handle_action(pid, "ask", {"for": "skip"})
    assert engine.phase == "done" and engine.public_state()["skipped"]
    assert engine.sides[0].knot.free() and engine.sides[0].wins == 0
    assert not engine.private_state("p0")["won"]


def test_there_is_no_clock_but_an_empty_room_moves_on():
    engine = dragging(table(2))
    assert engine.public_state()["secondsLeft"] == 0
    for _ in range(50):
        engine.tick(1)
    assert engine.phase == "free"
    engine.touched -= ka.IDLE_SECONDS + 1
    engine.tick(1)
    assert engine.phase == "done" and engine.skipped


# ---- two teams -----------------------------------------------------------------------

def test_a_race_gives_both_teams_the_same_knot_and_the_first_takes_it():
    engine = dragging(table(5, mode="race"))
    red, blue = engine.sides
    assert red.knot.board is blue.knot.board and red.knot is not blue.knot
    assert abs(len(red.members) - len(blue.members)) == 1
    drag(engine, blue.knot.board.answer[0], side=1)
    assert red.knot.moves == 0 and blue.knot.moves == 1
    free_blue = blue.knot.board.answer[1:]
    for move in free_blue:
        drag(engine, move, side=1)
    assert engine.phase == "done" and engine.winner == 1 and blue.wins == 1
    assert engine.private_state(blue.members[0])["won"]
    lost = engine.private_state(red.members[0])
    assert not lost["won"] and lost["rivals"] == [{"team": blue.name, "lit": len(blue.dealt), "wins": 1}]


def test_a_race_stops_once_it_is_decided_and_the_team_wins_it():
    engine = table(4, mode="race")
    knots = 0
    while not engine.is_over():
        free(engine, side=0)
        knots += 1
        engine.advance()
    assert knots == 3 and engine.sides[0].wins == 3
    winners = {row["playerID"] for row in engine.results() if row["rank"] == 1}
    assert winners == set(engine.sides[0].members)


def test_a_tied_race_gets_one_more_knot():
    engine = table(4, mode="race")
    rounds = engine.total_rounds
    for side in (0, 1, 0, 1):
        free(engine, side)
        engine.advance()
    dragging(engine)
    engine._skip()                                                # the last one goes to nobody
    engine.advance()
    assert engine.is_over() and engine.total_rounds == rounds
    assert {row["score"] for row in engine.results()} == {0}

    engine = table(4, mode="race")
    engine.total_rounds = 2
    engine.sides[0].wins = 0
    for side in (0, 1):
        free(engine, side)
        engine.sides[side].wins = 1
        engine.advance()
    assert not engine.is_over() and engine.total_rounds == 3


def test_a_race_uses_the_rooms_own_teams():
    teams = [{"name": "Cooks", "color": "red", "members": ["p0", "p3", "gone"]},
             {"name": "Kids", "color": "blue", "members": ["p1", "p2"]}]
    engine = table(4, mode="race", teams=teams)
    assert [side.name for side in engine.sides] == ["Cooks", "Kids"]
    assert engine.sides[0].members == ["p0", "p3"]


def test_only_a_team_starts_its_own_knot_again():
    engine = dragging(table(4, mode="race"))
    red, blue = engine.sides
    drag(engine, red.knot.board.answer[0], side=0)
    drag(engine, blue.knot.board.answer[0], side=1)
    for pid in red.members:
        engine.handle_action(pid, "ask", {"for": "again"})
    assert red.knot.moves == 0 and blue.knot.moves == 1
    for pid in red.members:
        engine.handle_action(pid, "ask", {"for": "skip"})
    assert engine.phase == "free", "one team can't skip a race's knot"
    engine.handle_action(blue.members[0], "ask", {"for": "skip"})
    assert engine.phase == "done" and engine.skipped


# ---- bots -----------------------------------------------------------------------------

@pytest.mark.parametrize("mode", ["together", "race"])
def test_bots_free_knots_by_themselves(mode, monkeypatch):
    random.seed(3)
    engine = dragging(table(2, bot_seats=4, mode=mode))
    for p in engine.room.players:
        p.is_bot = True
    policy = bots._policy_knot_alone
    for _ in range(600):
        for p in list(engine.room.players):
            choice = policy(engine, p.id)
            if choice:
                engine.handle_action(p.id, *choice)
        if engine.phase == "done":
            break
    assert engine.phase == "done" and engine.winner is not None
    assert policy(engine, "p0") is None


def test_a_bot_off_the_shortest_way_still_clears_crossings(monkeypatch):
    engine = dragging(table(2, level="easy"))
    monkeypatch.setattr(random, "random", lambda: 0.9)
    side = engine.sides[0]
    side.knot.move(side.knot.order[-1], 0, side.knot.empty()[0])        # not by the answer
    for _ in range(30):
        before = side.knot.crossings()
        moved = [bots._policy_knot_alone(engine, p) for p in ("p0", "p1")]
        for pid, choice in zip(("p0", "p1"), moved):
            if choice and engine.phase == "free":
                engine.handle_action(pid, *choice)
                break
        else:
            break
        assert side.knot.crossings() <= before


# ---- the screens ------------------------------------------------------------------------

def test_the_pictures_ci_takes_use_todays_fields():
    saved = json.loads((ROOT / "ios" / "demo-states" / "knot_alone.json").read_text(encoding="utf-8"))
    assert saved == demo_states.build("knot_alone")


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_the_browser_follows_the_same_rules():
    """What lies on what, what is lit and where a move lands, along every room board."""
    asked, wanted = [], []
    for text in EVERY_BOARD[::7]:
        board = read_board(text)
        knot = Knot(board)
        for move in board.answer:
            asked.append([{"holes": board.holes, "ends": [list(p) for p in knot.ends], "order": list(knot.order)}, list(move)])
            seen = [[knot.over(i) for i in range(len(knot.ends))], [i in knot.lit() for i in range(len(knot.ends))]]
            knot.move(*move)
            wanted.append([*seen, [list(p) for p in knot.ends], list(knot.order)])
    script = ("global.window = {AP: {controllers: {}}};"
              f"require({json.dumps(str(JS))}); const R = window.AP.ropes;"
              f"process.stdout.write(JSON.stringify({json.dumps(asked)}.map(([k, m]) => {{"
              " const all = k.ends.map((_, i) => i), then = R.moved(k, ...m);"
              " return [all.map((i) => R.over(k, i)), all.map((i) => R.lit(k, i)), then.ends, then.order]; })));")
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    assert json.loads(out.stdout) == wanted


def test_the_phone_and_the_browser_draw_the_same_ropes():
    swift, js = VIEW.read_text(encoding="utf-8"), JS.read_text(encoding="utf-8")
    width, peg = re.search(r"var W = ([\d.]+), PEG = ([\d.]+)", js).groups()
    assert re.search(r"static let width: CGFloat = ([\d.]+)", swift).group(1) == width
    assert re.search(r"static let peg: CGFloat = ([\d.]+)", swift).group(1) == peg
    listed = re.findall(r"\['(\w+)', '#(\w{6})'\]", js.partition("var INK =")[2].partition(";")[0])
    people = swift.partition("static let people:")[2].partition("static let solo")[0]
    assert re.findall(r'\("(\w+)", RopeInk\(0x(\w{6})\)\)', people) == listed and len(listed) == ka.MOST


# ---- the levels for one -------------------------------------------------------------------

def test_the_app_has_the_servers_levels_and_sets():
    text = (ROPES / "RopeLevels.swift").read_text(encoding="utf-8")
    assert re.findall(r'^        "(\d [\d,;]+ [\d,!-]+ [\dab,]+)",$', text, re.M) == boards.LEVELS
    sets = re.findall(r'RopeSet\(title: "(\w+)", levels: (\d+)\.\.\.(\d+)', text)
    assert [(name, int(first), int(last)) for name, first, last in sets] == boards.SETS


def test_the_tool_writes_what_it_was_given(tmp_path, monkeypatch):
    printed = tmp_path / "printed.txt"
    lines = [f"{name} {board}" for name, first, last in boards.SETS for board in boards.LEVELS[first - 1:last]]
    lines += [f"Room {board}" for size in boards.ROOMS.values() for board in size]
    printed.write_text("\n".join(lines) + "\n", encoding="utf-8")
    copies = {"BOARDS": ladder.BOARDS.read_text(encoding="utf-8"), "SWIFT": ladder.SWIFT.read_text(encoding="utf-8")}
    for name, text in copies.items():
        copy = tmp_path / f"{name}.copy"
        copy.write_text(re.sub(r'(?m)^        "\d \d.*\n', "", text) if name == "SWIFT" else "", encoding="utf-8")
        monkeypatch.setattr(ladder, name, copy)
    ladder.main([printed])
    assert ladder.BOARDS.read_text(encoding="utf-8") == copies["BOARDS"]
    assert ladder.SWIFT.read_text(encoding="utf-8") == copies["SWIFT"]
