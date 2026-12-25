"""Shared Kolam: boards that can be solved, turns that count, hands on every phone."""

import json
import random
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from games.native_hub import bots, scoring
from games.native_hub.engines import shared_kolam as sk
from games.native_hub.engines.shared_kolam import LETTERS, SharedKolamEngine as Engine
from tests.test_native_engines import _NullBroadcaster
from tools import demo_states, make_kolam_levels as ladder
from utils.room_manager import RoomRegistry, RoomState

ROOT = Path(__file__).resolve().parents[1]
EVERY_BOARD = sorted({step for level in sk.LEVELS.values() for step in level["boards"]})


def table(players=4, seed=1, bot_seats=0, **picked):
    room = RoomRegistry().create("shared_kolam")
    room.options.update(picked)
    for i in range(players):
        room.add_player(f"p{i}", f"P{i}", f"s{i}")
    for _ in range(bot_seats):
        room.add_bot()
    engine = room.engine = Engine(room, _NullBroadcaster())
    engine.rng = random.Random(seed)
    room.state = RoomState.PLAYING
    engine.start(list(room.players))
    return engine


def turning(engine):
    while engine.phase != "turn":
        engine.advance()
    return engine


def tap(engine, j):
    engine.handle_action(engine.owner(j), "turn", {"letter": LETTERS[j]})


def solve(engine):
    turning(engine)
    for j in engine.board["answer"]:
        tap(engine, j)


# ---- the pattern --------------------------------------------------------------

@pytest.mark.parametrize("n", [3, 4, 5])
def test_a_plain_weave_has_one_thread_for_every_row(n):
    threads = sk.trace(n, "X" * len(sk.sides(n)))
    assert len(threads) == n
    assert sorted(arc for t in threads for arc in t) == list(range(n * n * 4))


@pytest.mark.parametrize("n", [3, 4, 5])
def test_all_turned_back_is_a_ring_round_every_dot(n):
    assert len(sk.trace(n, "O" * len(sk.sides(n)))) == n * n


def test_knots_come_with_their_mirror_twin():
    for n in (3, 4, 5):
        pairs = sk.sides(n)
        assert sorted(i for g in sk.twins(n) for i in g) == list(range(len(pairs)))
        for group in sk.twins(n):
            flipped = {tuple(sorted(d // n * n + n - 1 - d % n for d in pairs[i])) for i in group}
            assert flipped == {pairs[i] for i in group}


@pytest.mark.parametrize("step", EVERY_BOARD)
def test_every_board_is_tangled_and_solved_by_exactly_its_shortest_answer(step):
    n, letters, par, traps = step
    for seed in range(12):
        board = sk.make_board(random.Random(seed), *step)
        assert len(board["groups"]) == letters and len(board["answer"]) == par
        assert len(sk.trace(n, board["knots"])) > 1
        counts = {}
        for m in range(1 << letters):
            knots = board["knots"]
            for j in range(letters):
                if m >> j & 1:
                    knots = sk.turn(knots, board["groups"][j])
            counts[m] = len(sk.trace(n, knots))
        assert counts[sum(1 << j for j in board["answer"])] == 1
        assert min(m.bit_count() for m, c in counts.items() if c == 1) == par
        glowing = {i for g in board["groups"] for i in g}
        assert all((k != "X") == (i in glowing) for i, k in enumerate(board["knots"]))
        # A trap joins threads and still moves away from every answer.
        away = {j: min((m ^ 1 << j).bit_count() for m, c in counts.items() if c == 1) for j in range(letters)}
        assert sum(counts[1 << j] < counts[0] and away[j] > par for j in range(letters)) >= traps


def test_a_thread_keeps_its_colour_when_another_joins_it():
    before = [0, 0, 0, 1, 1, 2]
    assert sk.paint([[0, 1, 2, 5], [3, 4]], before) == [0, 0, 0, 1, 1, 0]
    split = sk.paint([[0, 1], [2], [3, 4], [5]], before)
    assert split[:2] == [0, 0] and split[3:5] == [1, 1] and split[5] == 2
    assert split[2] == 3                                    # a new thread, a new colour


# ---- a game ---------------------------------------------------------------------

def test_joining_the_boards_wins_it_for_everybody():
    engine = table(4)
    assert engine.target == 3
    while not engine.is_over():
        solve(engine)
        assert engine.joined and engine.phase == "done"
        assert engine.public_state()["threads"] == 1
        engine.advance()
    assert engine.wins == 5 and engine.phase == "final"
    rows = engine.results()
    assert {r["rank"] for r in rows} == {1} and {r["score"] for r in rows} == {5}
    assert scoring.label("shared_kolam", 5) == "Won" and scoring.is_coop("shared_kolam")


def test_too_few_boards_loses_it_for_everybody():
    engine = table(3)
    solve(engine)
    engine.advance()
    while not engine.is_over():
        engine.advance()
    assert engine.wins == 1 and {r["score"] for r in engine.results()} == {0}


def test_running_out_of_time_shows_the_answer():
    engine = turning(table(4))
    assert "answer" not in engine.public_state()
    tap(engine, 0)
    engine.advance()
    state = engine.public_state()
    assert engine.phase == "done" and not state["joined"] and state["threads"] == 1
    assert state["answer"] == [LETTERS[j] for j in engine.board["answer"]]


def test_the_turns_are_shared_and_running_out_springs_back():
    engine = table(4)
    solve(engine)
    engine.advance()                                        # the first board has taps to spare
    turning(engine)
    spare = next(j for j in range(len(engine.dealt)) if j not in engine.board["answer"])
    deadline, turns = engine.deadline, engine.turns_left
    assert turns == len(engine.board["answer"]) + sk.LEVELS["normal"]["spare"]
    # There and back again never solves it.
    for i in range(turns - 1):
        tap(engine, spare)
        assert engine.turns_left == turns - 1 - i and engine.last["letter"] == LETTERS[spare]
    tap(engine, spare)
    assert engine.springs == 1 and engine.turns_left == turns and engine.last is None
    assert engine.knots == engine.board["knots"]
    assert engine.deadline == pytest.approx(deadline - sk.SPRING_COST)


def test_the_first_board_gives_a_new_table_time_and_taps():
    engine = table(4)
    level = sk.LEVELS["normal"]
    assert engine.seconds_left() == sk.FIRST_LOOK
    assert engine.turns_left == len(engine.board["answer"]) + level["spare"] + sk.FIRST_SPARE
    turning(engine)
    assert engine.seconds_left() == level["seconds"]
    solve(engine)
    engine.advance()
    assert engine.round == 2 and engine.seconds_left() == Engine.phase_seconds["look"]
    assert engine.turns_left == len(engine.board["answer"]) + level["spare"]


def test_the_room_is_told_what_each_tap_did():
    seen = set()
    for seed in range(12):
        engine = turning(table(4, seed=seed))
        for j in range(len(engine.dealt)):
            before = engine.public_state()["threads"]
            tap(engine, j)
            if engine.phase != "turn":
                break
            after = engine.public_state()["threads"]
            did = engine.last["did"]
            assert did == ("joined" if after < before else "split" if after > before else "same")
            assert engine.last["by"] == engine.room.player(engine.owner(j)).name
            seen.add(did)
    assert seen == {"joined", "split", "same"}


def test_taps_that_do_not_count():
    engine = table(4)
    tap(engine, 0)                                          # still looking
    turning(engine)
    before = engine.knots
    other = next(p.id for p in engine.room.players if p.id != engine.owner(0))
    engine.handle_action(other, "turn", {"letter": "A"})    # not theirs
    for junk in (None, "", "AB", "Z", 3, ["A"]):
        engine.handle_action(engine.owner(0), "turn", {"letter": junk})
    engine.handle_action(engine.owner(0), "pull", {"letter": "A"})
    assert engine.knots == before and engine.last is None


@pytest.mark.parametrize("players", range(2, 9))
@pytest.mark.parametrize("level", list(sk.LEVELS))
def test_everybody_has_a_letter_and_nobody_has_the_whole_answer(players, level):
    engine = table(players, seed=players, level=level)
    while not engine.is_over():
        hands = [engine.private_state(p.id)["mine"] for p in engine.room.players]
        assert all(hands) and sum(map(len, hands)) == len(engine.dealt) <= len(LETTERS)
        need = {LETTERS[j] for j in engine.board["answer"]}
        assert not any(need <= set(hand) for hand in hands)
        while engine.phase != "done":
            engine.advance()
        engine.advance()


def test_letters_are_lent_while_somebody_is_away():
    engine = turning(table(3))
    mine = [j for j, pid in enumerate(engine.dealt) if pid == "p0"]
    engine.room.leave_player("p0")
    engine.on_player_leave("p0")
    assert all(engine.owner(j) in ("p1", "p2") for j in mine)
    assert engine.private_state("p0")["mine"] == []
    for pid in ("p1", "p2"):
        engine.room.leave_player(pid)
    assert engine.owner(mine[0]) == "p0"                    # nobody left to lend it to
    engine.advance()
    engine.advance()                                        # and the next board is still dealt
    assert engine.round == 2 and set(engine.dealt) == {"p0", "p1", "p2"}


def test_a_latecomer_gets_letters_on_the_next_board():
    engine = turning(table(3))
    late = engine.room.add_player("late", "Late", "s9")
    engine.on_player_join(late)
    assert engine.private_state("late")["mine"] == []
    solve(engine)
    engine.advance()
    assert engine.private_state("late")["mine"]


def test_a_board_does_not_end_because_everybody_tapped():
    engine = turning(table(2))
    engine.tick(1)
    assert engine.phase == "turn"
    assert engine.everyone_submitted() is False


# ---- bots -------------------------------------------------------------------------

def test_a_bot_turns_only_letters_the_answer_still_needs():
    engine = table(1, bot_seats=1)
    bot = next(p.id for p in engine.room.players if p.is_bot)
    assert bots._policy_shared_kolam(engine, bot) is None    # still looking
    turning(engine)
    need = {LETTERS[j] for j in engine.board["answer"] if engine.owner(j) == bot}
    moves = [bots._policy_shared_kolam(engine, bot) for _ in range(60)]
    assert None in moves
    move = next(m for m in moves if m)
    assert move[1]["letter"] in need
    step = engine.bot_step
    for _ in range(len(need)):
        move = next(m for m in (bots._policy_shared_kolam(engine, bot) for _ in range(200)) if m)
        engine.handle_action(bot, *move)
    assert engine.bot_step != step                           # each turn is a fresh decision
    assert not any(bots._policy_shared_kolam(engine, bot) for _ in range(60))


# ---- the screens ---------------------------------------------------------------------

def test_the_pictures_ci_takes_use_todays_fields():
    saved = json.loads((ROOT / "ios" / "demo-states" / "shared_kolam.json").read_text(encoding="utf-8"))
    assert saved == demo_states.build("shared_kolam")


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_the_browser_draws_threads_that_meet():
    """Where one arc's curve stops, the next one in its thread starts."""
    board = sk.make_board(random.Random(4), 4, 6, 3)
    js = ROOT / "static" / "play" / "js" / "games" / "kolam.js"
    script = ("global.window = {AP: {controllers: {}}};"
              f"require({json.dumps(str(js))});"
              f"process.stdout.write(JSON.stringify(window.AP.kolam.curves(4, {json.dumps(board['knots'])})));")
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    ends = [frozenset((c[:2], c[-2:])) for c in
            (tuple(float(x) for x in re.findall(r"-?[\d.]+", path)) for path in json.loads(out.stdout))]
    for thread in sk.trace(4, board["knots"]):
        for a, b in zip(thread, thread[1:] + thread[:1]):
            assert ends[a] & ends[b], (a, b)


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_a_knot_shows_the_threads_beside_it():
    """Two colours on a knot with no twin always join, and one colour never
    does: what the first lessons and the first board teach."""
    cases = []
    for seed in range(8):
        board = sk.make_board(random.Random(seed), 4, 7, 3)
        cases.append((board, sk.paint(sk.trace(4, board["knots"]))))
    js = ROOT / "static" / "play" / "js" / "games" / "kolam.js"
    asked = [[b["knots"], colours, sorted(i for g in b["groups"] for i in g)] for b, colours in cases]
    script = ("global.window = {AP: {controllers: {}}};"
              f"require({json.dumps(str(js))});"
              f"process.stdout.write(JSON.stringify({json.dumps(asked)}.map(([knots, colours, at]) =>"
              " at.map((i) => window.AP.kolam.beside(4, i, knots, colours)))));")
    out = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)
    looked = 0
    for (board, _), (knots, colours, at), sees in zip(cases, asked, out):
        before = len(set(colours))
        for i, (first, second, degrees) in zip(at, sees):
            after = len(sk.trace(4, sk.turn(knots, [i])))
            assert after < before if first != second else after >= before
            # The halves lie the way the threads do: end to end when they turn
            # back, side by side when they run on.
            a, b = sk.sides(4)[i]
            assert (degrees % 180 == 0) == ((b == a + 1) == (knots[i] == "O"))
            looked += 1
    assert looked > 60


def test_the_phone_draws_and_deals_by_the_same_rules():
    """The daily pattern is made in Swift, which can't run here: check its
    numbers against the browser's drawing, and that every day has a board."""
    swift = (ROOT / "ios" / "Shared" / "Views" / "KolamView.swift").read_text(encoding="utf-8")
    js = (ROOT / "static" / "play" / "js" / "games" / "kolam.js").read_text(encoding="utf-8")
    for name in ("step", "rim", "near", "off", "bend"):
        ours = re.search(rf"static let {name}: CGFloat = (\d+)", swift).group(1)
        assert ours == re.search(rf"\b{name.upper()} = (\d+)", js).group(1), name
    daily = (ROOT / "ios" / "GameLabController" / "Views" / "PhonePlay" / "Kolam"
             / "KolamSoloViewModel.swift").read_text(encoding="utf-8")
    week = [tuple(map(int, d)) for d in
            re.findall(r"KolamStep\(n: (\d), letters: (\d), par: (\d), traps: (\d)\)", daily)]
    assert len(week) == 7
    for step in week:
        assert len(sk.make_board(random.Random(1), *step)["answer"]) == step[2]


# ---- the levels for one ----------------------------------------------------------------

KOLAM = ROOT / "ios" / "GameLabController" / "Views" / "PhonePlay" / "Kolam"


def saved_levels():
    text = (KOLAM / "KolamLevels.swift").read_text(encoding="utf-8")
    levels = re.findall(r'^        "(\d) ([XO=]+) ([\d,/]+)",$', text, re.M)
    return text, [(int(n), knots, [[int(i) for i in g.split(",")] for g in groups.split("/")])
                  for n, knots, groups in levels]


def measured(level):
    """Threads at the start, the fewest taps, and how often "tap whatever
    joins" finds them."""
    n, knots, groups = level
    counts = sk._counts(n, knots, groups)
    best = min(m.bit_count() for m, count in enumerate(counts) if count == 1)
    return counts[0], best, ladder.chance(counts, len(groups), best)


def test_the_app_has_the_levels_the_tool_picks():
    _, saved = saved_levels()
    assert saved == [tuple(level) for level in ladder.levels()] and len(saved) == 40
    assert len({knots for _, knots, _ in saved[4:]}) == 36


def test_every_level_can_be_joined_and_asks_for_at_least_one_tap():
    for n, knots, groups in saved_levels()[1]:
        assert len(knots) == len(sk.sides(n)) and len(groups) <= len(LETTERS)
        assert all(knots[i] in "O=" for g in groups for i in g)
        assert all(sorted(g) in sk.twins(n) for g in groups)
        threads, best, _ = measured((n, knots, groups))
        assert threads == len(sk.trace(n, knots)) > 1 and best >= 1


def test_the_levels_build_up():
    text, saved = saved_levels()
    sets = [(title, int(a), int(b)) for title, a, b in
            re.findall(r'KolamSet\(title: "(\w+)", levels: (\d+)\.\.\.(\d+)', text)]
    assert [s[0] for s in sets] == ["Learn", "Easy", "Medium", "Hard", "Expert"]
    assert sets[0][1] == 1 and sets[-1][2] == len(saved)
    assert all(b + 1 == a for (_, _, b), (_, a, _) in zip(sets, sets[1:]))
    chances = {title: [measured(level)[2] for level in saved[a - 1:b]] for title, a, b in sets}
    assert min(chances["Learn"]) == 1 and min(chances["Easy"]) >= 0.5
    assert 0 < min(chances["Medium"]) and max(chances["Medium"]) <= 0.6
    assert set(chances["Hard"]) == set(chances["Expert"]) == {0}     # joining alone never gets there
    taps = {title: max(measured(level)[1] for level in saved[a - 1:b]) for title, a, b in sets}
    assert taps == {"Learn": 2, "Easy": 2, "Medium": 3, "Hard": 3, "Expert": 5}


def test_each_lesson_is_what_its_words_say():
    first, twin, colours, four, stars = saved_levels()[1][:5]
    assert first[2] == [[0]] and measured(first)[:2] == (2, 1)       # "two threads, tap the knot"
    assert len(twin[2]) == 1 and len(twin[2][0]) == 2                # "some knots have a twin"
    assert measured(twin)[:2] == (3, 1)                              # "one tap, three threads"
    after = [len(sk.trace(2, sk.turn(colours[1], g))) for g in colours[2]]
    assert sorted(after) == [1, 3] and measured(colours)[0] == 2     # one joins, one splits
    assert measured(four)[:2] == (4, 2)                              # "four threads now"
    assert measured(stars)[1] == 2                                   # "this one can be done in 2"


def test_the_tool_writes_what_it_picked(tmp_path, monkeypatch):
    copy = tmp_path / "KolamLevels.swift"
    text = (KOLAM / "KolamLevels.swift").read_text(encoding="utf-8")
    copy.write_text(re.sub(r'(?m)^        "\d [XO=]+ .*\n', "", text), encoding="utf-8")
    monkeypatch.setattr(ladder, "SWIFT", copy)
    ladder.main()
    assert copy.read_text(encoding="utf-8") == text
    with pytest.raises(ValueError):
        ladder.pick(random.Random(1), (3, 4, 2, 0, 0), set())
