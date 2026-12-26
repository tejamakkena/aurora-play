"""Rules that were missing from games people already play: a Raja for everyone,
a Doctor who cannot sit on one patient, shorter and harder versions of long or
flat games, and a daily board that keeps the scores phones really send."""

import datetime as dt
import time

import pytest

from games import daily
from games.native_hub import options
from games.native_hub.engines.duel import DefuseEngine, HeistEscapeEngine
from games.native_hub.registry import ENGINES
from tests.test_native_engines import _NullBroadcaster
from utils.room_manager import RoomRegistry, RoomState


def table(game, players, **picked):
    """A game under way, with the host's lobby picks."""
    room = RoomRegistry().create(game)
    room.options.update(picked)
    roster = [room.add_player(f"p{i}", f"P{i}", f"s{i}") for i in range(players)]
    engine = room.engine = ENGINES[game](room, _NullBroadcaster())
    room.state = RoomState.PLAYING
    engine.start(roster)
    return engine


# ---- Quick 5: the daily board ------------------------------------------------

@pytest.mark.parametrize("sent, seconds, right", [
    (4, 50, 4), (0, 300, 0),                    # the number of right answers
    (470, 50, 4), (520, 100, 5), (500, 300, 5),     # points, with and without a bonus
    (100, 120, 1),
])
def test_a_score_from_any_phone_counts_as_right_answers(sent, seconds, right):
    assert daily.right_answers(sent, seconds) == right


@pytest.mark.parametrize("sent, seconds", [
    (471, 50), (6, 300), (600, 300), (-1, 60), (70, 50), (True, 60), ("4", 60), (4.0, 60), (None, 60),
])
def test_a_score_nobody_can_get_is_refused(sent, seconds):
    assert daily.right_answers(sent, seconds) is None


def test_old_and_new_phones_share_one_board():
    today = dt.date.today().isoformat()
    assert daily.submit("phone-old", "Old", today, 470, 50, player="a" * 16)
    assert daily.submit("phone-new", "New", today, 5, 80, player="b" * 16)
    assert not daily.submit("phone-odd", "Odd", today, 999, 50, player="c" * 16)
    board = daily.leaderboard(today)["everyone"]
    assert [(r["name"], r["score"]) for r in board] == [("New", 5), ("Old", 4)]


# ---- Raja Mantri: everyone gets a turn as the Raja -----------------------------

@pytest.mark.parametrize("picked, turns", [({}, 1), ({"rounds": "8"}, 2)])
def test_everyone_is_the_raja_equally_often(picked, turns):
    engine = table("raja_mantri", 4, **picked)
    rajas = []
    while not engine.is_over():
        assert sorted(engine.roles.values()) == ["Chor", "Mantri", "Raja", "Sipahi"]
        rajas += [pid for pid, role in engine.roles.items() if role == "Raja"]
        engine.handle_action(engine.sipahi_id, "accuse", {"targetID": engine.chor_id})
        engine.reveal_until = 0
        engine.tick(1.0)
    assert len(rajas) == engine.public_state()["totalRounds"] == 4 * turns
    assert all(rajas.count(f"p{i}") == turns for i in range(4))


# ---- Mafia: the Doctor has to choose -------------------------------------------

def test_the_doctor_cannot_save_the_same_person_two_nights_running():
    engine = table("mafia", 6)
    engine.roles = {"p0": "mafia", "p1": "doctor", "p2": "sheriff",
                    "p3": "villager", "p4": "villager", "p5": "villager"}

    def listed(pid):
        return [p["id"] for p in engine.private_state(pid)["players"]]

    def night(save):
        engine.phase, engine.night_actions = "night", {}
        engine.handle_action("p1", "save", {"targetID": save})
        engine.handle_action("p0", "eliminate", {"targetID": "p3"})
        if engine.phase == "night":
            engine._resolve_phase()         # the Sheriff slept in

    night("p3")
    assert engine.alive["p3"] and engine.last_eliminated is None
    assert "p3" in listed("p1")             # by day they can be voted for as usual
    engine.phase = "night"
    assert "p3" not in listed("p1") and "p3" in listed("p0")
    night("p3")
    assert not engine.alive["p3"]           # refused, so nobody was saved
    engine.phase = "night"
    assert "p3" in listed("p1")             # one night off is enough


# ---- Ludo: a shorter race --------------------------------------------------------

@pytest.mark.parametrize("finish, home", [("1", 1), ("2", 2), ("4", 4)])
def test_ludo_ends_when_enough_tokens_are_home(finish, home):
    engine = table("ludo", 2, finish=finish)
    done = 100 + engine.HOME_RUN - 1
    engine.tokens["p0"] = [done] * (home - 1) + [done - 1] + [-1] * (4 - home)
    engine.current, engine.die, engine.rolled = 0, 1, True
    assert not engine._has_won("p0")
    engine._move(engine.order[0] if engine.order[0] == "p0" else "p0", home - 1)
    assert engine.is_over() and engine.winner == "p0"
    assert engine.results()[0]["detail"] == f"{home}/{home} home"


# ---- Defuse and Heist Escape: easy, normal, hard ------------------------------------

@pytest.mark.parametrize("level", ["easy", "normal", "hard"])
def test_defuse_levels(level):
    engine, want = table("defuse", 3, level=level), DefuseEngine.LEVELS[level]
    state = engine.public_state()
    assert state["moduleCount"] == want["modules"] and state["maxStrikes"] == want["strikes"]
    assert want["seconds"] - 2 <= state["secondsLeft"] <= want["seconds"]
    assert engine.private_state("p0")["maxStrikes"] == want["strikes"]
    for strike in range(want["strikes"]):
        assert not engine.is_over()
        module = engine.current_module()
        verb, key, wrong = {"wires": ("cut", "index", -1), "symbols": ("symbol", "index", -1),
                            "button": ("button", "press", "neither")}[module["type"]]
        engine.handle_action(engine.defuser, verb, {key: wrong})
    assert engine.is_over() and not engine.won


@pytest.mark.parametrize("level", ["easy", "normal", "hard"])
def test_heist_escape_levels(level):
    engine, want = table("heist_escape", 2, level=level), HeistEscapeEngine.LEVELS[level]
    assert want["seconds"] - 2 <= engine.seconds_left() <= want["seconds"]
    engine.walls = {(0, 1)}
    before = engine.deadline
    engine.handle_action("p0", "move", {"direction": "right"})
    assert before - engine.deadline == pytest.approx(want["bump"]) and engine.pos == 0
    engine._build_maze()                    # the way out is never walled off
    assert not any((min(a, b), max(a, b)) in engine.walls
                   for a, b in zip(engine.path, engine.path[1:]))


def test_harder_means_harder():
    easy, normal, hard = (HeistEscapeEngine.LEVELS[k] for k in ("easy", "normal", "hard"))
    assert easy["seconds"] > normal["seconds"] > hard["seconds"]
    assert easy["walls"] < normal["walls"] < hard["walls"]


# ---- Roulette: the host picks how long -------------------------------------------------

def test_roulette_stops_after_the_spins_the_host_picked():
    engine = table("roulette", 2, spins="8")
    for spin in range(1, 9):
        assert not engine.is_over()
        engine.is_spinning, engine.pending_result, engine.spin_deadline = True, 7, time.time() - 1
        engine.tick(0.25)
        assert engine.round == spin
    assert engine.is_over() and engine.public_state()["maxRounds"] == 8


@pytest.mark.parametrize("game, key, default", [
    ("ludo", "finish", "4"), ("defuse", "level", "normal"), ("heist_escape", "level", "normal"),
    ("roulette", "spins", "15"), ("raja_mantri", "rounds", "4"),
])
def test_the_lobby_offers_the_pick_and_leaves_the_game_as_it_was(game, key, default):
    assert options.default(game, key) == default
    room = RoomRegistry().create(game)
    room.options[key] = "nonsense"
    assert options.get(room, key) == default
