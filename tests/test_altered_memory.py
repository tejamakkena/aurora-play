"""Altered Memory: a fair shelf, a secret nobody is told, and honest scoring."""

import json
import random
import re
import subprocess
import sys
from pathlib import Path

import pytest

from games.native_hub import bots
from games.native_hub.engines import altered_memory as am
from games.native_hub.engines.altered_memory import AlteredMemoryEngine as Engine
from tests.test_native_engines import _NullBroadcaster
from utils.room_manager import RoomRegistry, RoomState

ROOT = Path(__file__).resolve().parents[1]


def table(players=4, seed=1, bot_seats=0, **picked):
    room = RoomRegistry().create("altered_memory")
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


def to(engine, phase):
    """Let the clock run out until this phase."""
    for _ in range(20):
        if engine.phase == phase:
            return engine
        engine.advance()
    raise AssertionError(f"never reached {phase}")


def shelves(count=400):
    """Shelves at every level, made exactly as a game makes them."""
    for seed in range(count):
        rng = random.Random(seed)
        level = am.LEVELS[list(am.LEVELS)[seed % 3]]
        shelf = am.make_shelf(rng, level["rows"] * level["cols"])
        copy, changes = am.alter(rng, shelf)
        yield level["cols"], shelf, copy, changes, am.make_questions(rng, shelf, copy, changes, level["cols"])


# ---- the shelf ---------------------------------------------------------------

def test_exactly_two_details_are_changed():
    for _, shelf, copy, changes, _ in shelves():
        assert len({i["thing"] for i in shelf}) == len(shelf) == len({i["thing"] for i in copy})
        touched = {slot for c in changes for slot in c["slots"]}
        assert len(changes) == am.CHANGES and len({c["kind"] for c in changes}) == am.CHANGES
        assert {i for i, (a, b) in enumerate(zip(shelf, copy)) if a != b} == touched
        for change in changes:
            before, after = shelf[change["slots"][0]], copy[change["slots"][0]]
            if change["kind"] != "place":
                assert [k for k in before if before[k] != after[k]] == [change["kind"]]


def test_two_questions_catch_the_change_and_two_do_not():
    for _, shelf, copy, changes, questions in shelves():
        assert len(questions) == am.QUESTIONS == len({q["text"] for q in questions})
        assert sum(q["truth"] != q["copy"] for q in questions) == am.CHANGES
        for q in questions:
            ids = [o["id"] for o in q["options"]]
            assert len(ids) == len(set(ids)) == 4 and {q["truth"], q["copy"]} <= set(ids)


def test_only_one_answer_is_right_for_each_copy():
    for _, shelf, copy, _, questions in shelves():
        real, odd = ({i["thing"] for i in s} for s in (shelf, copy))
        for q in questions:
            ids = {o["id"] for o in q["options"]}
            if q["kind"] == "thing":
                assert ids & real == {q["truth"]} and ids & odd == {q["copy"]}


@pytest.mark.parametrize("cols, names", [
    (2, ["top left", "top right", "bottom left", "bottom right"]),
    (3, ["top left", "top middle", "top right", "bottom left", "bottom middle", "bottom right"]),
    (4, ["top left", "top, 2nd from the left", "top, 3rd from the left", "top right"]),
])
def test_every_place_has_its_own_name(cols, names):
    assert [am.place_name(i, cols) for i in range(len(names))] == names


def test_the_reveal_says_what_was_changed():
    shelf = [{"thing": t, "colour": "red", "count": 1} for t in ("ball", "kite", "cup", "leaf")]
    copy = [{"thing": "ball", "colour": "blue", "count": 1}, {"thing": "cup", "colour": "red", "count": 1},
            {"thing": "kite", "colour": "red", "count": 1}, {"thing": "hat", "colour": "red", "count": 3}]

    def said(kind, *slots):
        return am.describe({"kind": kind, "slots": list(slots)}, shelf, copy, 2)
    assert said("colour", 0) == "Balls: red became blue"
    assert said("place", 1, 2) == "Kites and cups swapped places"
    assert said("thing", 3) == "Leaves became hats"
    assert said("count", 3) == "Leaves: 1 became 3"


# ---- the secret ----------------------------------------------------------------

def test_one_phone_gets_the_altered_copy_and_nothing_says_so():
    engine = to(table(5), "look")
    seen = {f"p{i}": engine.private_state(f"p{i}") for i in range(5)}
    odd = [pid for pid, s in seen.items() if s["shelf"] != engine.shelf]
    assert odd == [engine.altered] and seen[engine.altered]["shelf"] == engine.copy
    assert len({frozenset(s) for s in seen.values()}) == 1          # the same fields on every phone
    assert engine.public_state().get("shelf") is None               # the TV never shows it early


def test_nothing_leaks_before_the_reveal():
    engine = to(table(), "ready")
    while engine.phase != "reveal":
        for state in [engine.public_state()] + [engine.private_state(f"p{i}") for i in range(4)]:
            text = json.dumps(state)
            assert state["reveal"] is None
            assert not re.search(r'"(truth|copy|altered\w*|changes)"', text)
            if engine.phase != "look":
                assert state.get("shelf") is None
        engine.advance()
    assert engine.public_state()["reveal"]["alteredID"] == engine.altered


# ---- a round ---------------------------------------------------------------------

def play_round(engine, votes):
    """Everybody remembers their own copy perfectly, then votes."""
    to(engine, "ask")
    for _ in engine.questions:
        question = engine.question()
        for pid in engine.lookers:
            engine.handle_action(pid, "answer",
                                 {"option": question["copy" if pid == engine.altered else "truth"]})
        engine.tick(0.1)                    # all in: no waiting for the clock
        assert engine.phase == "compare"
        said = engine.public_state()["said"]
        assert sorted(n for names in said.values() for n in names) == sorted(engine.lookers.values())
        engine.advance()
    assert engine.phase == "vote"
    for pid, target in votes(engine).items():
        engine.handle_action(pid, "vote", {"targetID": target})


def test_remembering_spotting_and_owning_up_all_score():
    engine = table()

    def votes(e):
        others = [p for p in e.lookers if p != e.altered]
        return {e.altered: e.altered, others[0]: e.altered, others[1]: others[0], others[2]: others[0]}
    play_round(engine, votes)
    altered = engine.altered
    engine.tick(0.1)
    assert engine.phase == "reveal"
    reveal = engine.public_state()["reveal"]
    assert reveal["ownedUp"] and len(reveal["spottedBy"]) == 1 and len(reveal["changes"]) == 2
    assert {v["votes"] for v in reveal["votes"]} == {2}
    assert engine.scores[altered] == 4 * Engine.TRUE_POINTS + Engine.OWN_UP_POINTS
    assert sorted(engine.scores.values()) == [200, 200, 400, 500]
    assert engine.private_state(altered)["myPoints"] == 500
    row = next(r for r in engine.results() if r["playerID"] == altered)
    assert row["detail"] == "4 remembered, 1 caught"


def test_a_game_is_as_many_rounds_as_the_host_picked():
    engine = table(rounds="2", level="hard")
    to(engine, "look")
    assert len(engine.shelf) == 8 and engine.phase_seconds["look"] == am.LEVELS["hard"]["look"]
    for _ in range(40):
        if engine.is_over():
            break
        engine.advance()
    assert engine.is_over() and engine.round == 2


def test_taps_that_do_not_count():
    engine = to(table(), "ask")
    choice = engine.question()["options"][0]["id"]
    engine.handle_action("p0", "answer", {"option": "nonsense"})
    engine.handle_action("p0", "vote", {"targetID": "p1"})
    engine.handle_action("stranger", "answer", {"option": choice})
    assert engine.submissions == {}
    engine.handle_action("p0", "answer", {"option": choice})
    engine.handle_action("p0", "answer", {"option": engine.question()["options"][1]["id"]})
    assert engine.answers[-1] == {"p0": choice}                 # the first answer stands
    to(engine, "vote")
    engine.handle_action("p0", "vote", {"targetID": "stranger"})
    engine.handle_action("p0", "vote", {"targetID": ["p1"]})
    engine.handle_action("p0", "answer", {"option": choice})
    assert engine.votes == {}
    engine.handle_action("p0", "vote", {"targetID": "p1"})
    engine.handle_action("p0", "vote", {"targetID": "p2"})      # a mind can change until time is up
    assert engine.votes == {"p0": "p2"}


# ---- people coming and going --------------------------------------------------------

def test_a_latecomer_waits_for_the_next_shelf():
    engine = to(table(), "ask")
    late = engine.room.add_player("late", "Late", "s-late")
    engine.on_player_join(late)
    engine.handle_action("late", "answer", {"option": engine.question()["options"][0]["id"]})
    assert "late" not in engine.answers[-1] and not engine.private_state("late")["isPlaying"]
    for i in range(4):
        engine.handle_action(f"p{i}", "answer", {"option": engine.question()["options"][0]["id"]})
    assert engine.everyone_submitted()                          # nobody waits for them either
    to(engine, "ready")
    to(engine, "look")
    assert "late" in engine.lookers and engine.private_state("late")["shelf"]


def test_someone_who_leaves_takes_their_vote_but_not_their_name():
    engine = to(table(), "vote")
    engine.handle_action("p0", "vote", {"targetID": "p1"})
    engine.room.leave_player("p0")
    engine.on_player_leave("p0")
    assert engine.votes == {} and engine.lookers["p0"] == "P0"
    engine.handle_action("p1", "vote", {"targetID": "p0"})
    engine.advance()
    assert engine.public_state()["reveal"]["votes"] == [{"id": "p0", "name": "P0", "votes": 1}]


def test_an_empty_table_still_reaches_the_end():
    engine = table()
    for i in range(4):
        engine.room.leave_player(f"p{i}")
    to(engine, "vote")
    assert engine.altered is None and not engine.everyone_submitted()
    engine.advance()
    assert engine.public_state()["reveal"] is None


# ---- bots ---------------------------------------------------------------------------

def test_a_bot_never_holds_the_altered_copy_and_plays_along():
    engine = to(table(2, bot_seats=2), "look")
    bot = next(p.id for p in engine.room.players if p.is_bot)
    for seed in range(30):
        engine.rng = random.Random(seed)
        engine._deal()
        assert engine.altered in ("p0", "p1")
    assert bots._policy_altered_memory(engine, bot) is None     # nothing to do while looking
    to(engine, "ask")
    random.seed(4)
    picks = {bots._policy_altered_memory(engine, bot)[1]["option"] for _ in range(80)}
    assert engine.question()["truth"] in picks and len(picks) == 4
    truth = engine.question()["truth"]
    wrong = next(o["id"] for o in engine.question()["options"] if o["id"] != truth)
    for pid in engine.lookers:
        engine.handle_action(pid, "answer", {"option": wrong if pid == "p1" else truth})
    step = engine.bot_step
    to(engine, "compare")
    engine.advance()
    assert engine.bot_step == step + 1                          # each question is a fresh decision
    to(engine, "vote")
    assert bots._policy_altered_memory(engine, bot) == ("vote", {"targetID": "p1"})


# ---- the drawings ---------------------------------------------------------------------

def test_the_drawings_are_up_to_date_and_cover_every_thing():
    script = ROOT / "tools" / "build_memory_art.py"
    done = subprocess.run([sys.executable, str(script), "--check"], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout
    source = (ROOT / "static" / "play" / "js" / "memory_art.js").read_text(encoding="utf-8")
    table = json.loads(source[source.index("AP.memoryArt = ") + 15:source.rindex(";\n})")])
    assert set(table["things"]) == set(am.THINGS) and set(table["colours"]) == set(am.COLOURS)


def test_the_phone_makes_the_same_kind_of_shelf():
    """One-phone play has its own copy of the lists (MemoryShelf.swift)."""
    swift = (ROOT / "ios" / "Shared" / "Models" / "MemoryShelf.swift").read_text(encoding="utf-8")
    assert dict(re.findall(r'\("(\w+)", "(\w+)"\)', swift)) == am.THINGS
    colours = re.search(r"static let colours = \[(.*?)\]", swift).group(1)
    assert tuple(re.findall(r'"(\w+)"', colours)) == am.COLOURS


def test_the_pictures_ci_takes_use_todays_fields():
    """ios/demo-states is what CI's screenshots show (tools/demo_states.py)."""
    saved = json.loads((ROOT / "ios" / "demo-states" / "altered_memory.json").read_text(encoding="utf-8"))
    engine = to(table(5), "ready")
    for screen, state in saved.items():
        to(engine, screen.rstrip("1234"))
        assert set(state["public"]) == set(engine.public_state()), screen
        assert set(state["private"]) == set(engine.private_state("p0")), screen
