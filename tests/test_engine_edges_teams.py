"""The bigger party games at their edges: the spymaster who fell asleep, the
hot seat nobody is sitting in, the lot nobody wanted."""

import time

import pytest

from games.native_hub.engines import midgroup
from tests.test_engine_edges_duels import drop, expire, leave
from tests.test_native_engines import make


# ---- Cipher Grid -----------------------------------------------------------

def cipher(players=4):
    engine, _ = make("cipher_grid", players=players)
    engine.words = [f"word{i}" for i in range(25)]
    return engine


def guesser(engine, team):
    return next(pid for pid, t in engine.teams.items() if t == team and pid != engine.spymasters[team])


def clue(engine, count=2, word="sky"):
    engine.handle_action(engine.spymasters[engine.turn], "give_clue", {"word": word, "count": count})


def cards(engine, colour):
    return [i for i, c in enumerate(engine.key) if c == colour]


def test_a_clue_has_to_be_a_word_and_a_number():
    engine = cipher()
    boss = engine.spymasters["red"]
    for data in ({"word": "", "count": 1}, {"word": "sky"}, {"word": "sky", "count": 10}, {"word": "sky", "count": 0}):
        engine.handle_action(boss, "give_clue", data)
    engine.handle_action(guesser(engine, "red"), "give_clue", {"word": "sky", "count": 1})
    engine.handle_action(engine.spymasters["blue"], "give_clue", {"word": "sky", "count": 1})
    assert engine.guesses_left == 0
    clue(engine, word="word3")
    assert "on the board" in engine.clue_problem and engine.guesses_left == 0
    clue(engine)
    assert engine.guesses_left == 3 and engine.clue_problem == ""


def test_only_a_hidden_card_on_the_grid_can_be_guessed():
    engine = cipher()
    clue(engine)
    me, red = guesser(engine, "red"), cards(engine, "red")
    for index in ("2", 25, -1):
        engine.handle_action(me, "guess", {"index": index})
    engine.handle_action(engine.spymasters["red"], "guess", {"index": red[0]})
    engine.handle_action(me, "guess", {"index": red[0]})
    engine.handle_action(me, "guess", {"index": red[0]})
    assert engine.guesses_left == 2 and sum(engine.revealed) == 1


def test_a_team_that_uses_its_guesses_passes_the_turn():
    engine = cipher()
    clue(engine, count=1)
    me, red = guesser(engine, "red"), cards(engine, "red")
    engine.handle_action(me, "guess", {"index": red[0]})
    engine.handle_action(me, "guess", {"index": red[1]})
    assert engine.turn == "blue" and engine.guesses_left == 0
    expire(engine)
    assert engine.turn == "red"


@pytest.mark.parametrize("colour, winner", [("red", "red"), ("blue", "blue"), ("assassin", "blue")])
def test_the_last_word_ends_the_game(colour, winner):
    engine = cipher()
    clue(engine)
    for i in cards(engine, colour)[1:]:
        engine.revealed[i] = True
    engine.handle_action(guesser(engine, "red"), "guess", {"index": cards(engine, colour)[0]})
    assert engine.is_over() and engine.winner == winner
    rows = engine.results()
    assert engine.teams[rows[0]["playerID"]] == winner and rows[0]["rank"] == rows[1]["rank"] == 1
    assert rows[2]["rank"] == 3 and rows[0]["detail"].endswith("won")
    clue(engine)
    engine.tick(0.1)


def test_a_drop_in_goes_to_the_smaller_team_once():
    engine = cipher(players=5)
    late = engine.room.add_player("late", "Late", "s9")
    engine.on_player_join(late)
    assert engine.teams["late"] == "blue"
    engine.on_player_join(late)
    assert len(engine.teams) == 6


# ---- Odd One Out -----------------------------------------------------------

def spies(players=4):
    engine, _ = make("odd_one_out", players=players)
    return engine


def others(engine):
    return [p.id for p in engine.room.players if p.id != engine.spy]


@pytest.mark.parametrize("right", [True, False])
def test_the_spy_may_name_the_place(right):
    engine = spies()
    engine.handle_action(engine.spy, "spy_guess", {"location": engine.location if right else "the moon"})
    assert engine.phase == "reveal" and engine.winner == ("spy" if right else "players")
    assert engine.scores[engine.spy] == (2 if right else 0)
    engine.handle_action(engine.spy, "spy_guess", {"location": engine.location})     # too late
    assert engine.scores[engine.spy] == (2 if right else 0)


def test_the_vote_opens_and_closes_on_the_clock():
    engine = spies()
    expire(engine)
    assert engine.phase == "vote"
    a, b, _ = others(engine)
    engine.handle_action(a, "vote", {"targetID": a})
    engine.handle_action(a, "vote", {"targetID": "nobody"})
    assert engine.votes == {}
    engine.handle_action(a, "vote", {"targetID": engine.spy})
    engine.handle_action(b, "vote", {"targetID": a})
    expire(engine)                                          # one vote each: nobody is accused
    assert engine.winner == "spy" and engine.scores[engine.spy] == 2


def test_the_vote_ends_when_the_last_undecided_player_goes():
    engine = spies()
    expire(engine)
    people = others(engine)
    for pid in people:
        engine.handle_action(pid, "vote", {"targetID": engine.spy})
    drop(engine, engine.spy)
    engine.tick(0.1)
    assert engine.phase == "reveal" and engine.winner == "players"


def test_three_rounds_with_three_different_spies():
    engine = spies()
    for _ in range(3):
        engine.handle_action(engine.spy, "spy_guess", {"location": "?"})
        expire(engine)
    assert engine.is_over() and len(set(engine.past_spies)) == 3
    engine.tick(0.1)


# ---- Sealed Auction --------------------------------------------------------

def bids(engine, **amounts):
    for pid, amount in amounts.items():
        engine.handle_action(pid, "bid", {"amount": amount})


def test_a_lot_nobody_bids_on_goes_unsold():
    engine, _ = make("sealed_auction")
    bids(engine, p0=-1, p1=500, p2=True, p3="10")
    expire(engine)
    assert engine.phase == "reveal" and engine.last_result == {} and set(engine.budgets.values()) == {100}
    bids(engine, p0=5)
    assert engine.submissions == {}


def power(effect, players=2):
    engine, _ = make("sealed_auction", players=players)
    engine.lot, engine.power = ("Power", 2), effect
    return engine


def test_the_gloves_take_from_the_richest_or_from_nobody():
    engine = power("steal", players=3)
    engine.budgets = {"p0": 50, "p1": 9, "p2": 4}
    bids(engine, p0=10, p1=1, p2=0)
    engine.tick(0.1)
    assert engine.budgets == {"p0": 49, "p1": 0, "p2": 4}
    alone = power("steal")
    alone.budgets = {"p0": 50, "p1": 0}
    bids(alone, p0=10, p1=0)
    alone.tick(0.1)
    assert alone.last_result["effect"] == "Nobody had coins to steal" and alone.budgets["p0"] == 40


def test_a_refill_pays_out_and_a_double_counts_on_the_next_normal_lot():
    engine = power("refill")
    bids(engine, p0=10, p1=0)
    engine.tick(0.1)
    assert engine.budgets["p0"] == 120
    engine = power("double")
    bids(engine, p0=10, p1=0)
    engine.tick(0.1)
    assert engine.doubled == {"p0"} and engine.scores["p0"] == 20
    expire(engine)
    engine.lot, engine.power = ("Lamp", 3), None
    bids(engine, p0=1, p1=0)
    engine.tick(0.1)
    assert engine.scores["p0"] == 80 and engine.doubled == set() and engine.last_result["doubled"]


# ---- Wavelength ------------------------------------------------------------

def dial(engine, target, value, **calls):
    psychic = engine.psychic
    guessers = [p.id for p in engine.room.players if p.id != psychic]
    engine.target = target
    engine.handle_action(psychic, "give_clue", {"clue": "  "})
    assert engine.phase == "clue"
    engine.handle_action(psychic, "give_clue", {"clue": "warm"})
    for bad in ("5", True, 101):
        engine.handle_action(guessers[0], "set_dial", {"value": bad})
    engine.handle_action(guessers[0], "set_dial", {"value": value})
    expire(engine)
    assert engine.phase == "call" and engine.dial == value
    engine.handle_action(guessers[0], "call", {"side": "up"})
    for pid, side in zip(guessers, calls.values()):
        engine.handle_action(pid, "call", {"side": side})
    return psychic, guessers


@pytest.mark.parametrize("target, points", [(50, 400), (57, 300), (64, 200), (30, 100), (90, 0)])
def test_the_closer_the_dial_the_more_it_scores(target, points):
    engine, _ = make("wavelength", players=3)
    psychic, guessers = dial(engine, target, 50, a="left", b="right")
    engine.tick(0.1)
    assert engine.phase == "reveal" and engine.last_points == points and engine.scores[psychic] == points
    side = engine.call_result["side"]
    assert side == (None if target == 50 else "left" if target < 50 else "right")
    assert sorted(engine.scores[g] - points for g in guessers) == ([0, 0] if side is None else [0, 100])


def test_a_new_psychic_reads_a_new_target_when_the_old_one_goes():
    engine, _ = make("wavelength", players=3)
    first = engine.psychic
    engine.on_player_join(engine.room.player(first))
    assert len(engine.order) == 3
    leave(engine, first)
    assert engine.psychic != first and engine.phase == "clue"
    drop(engine, *[p.id for p in engine.room.players])
    alone = engine.psychic
    engine.on_player_leave(alone)                           # nobody left to take over
    assert engine.psychic in engine.order


def test_a_round_without_a_clue_still_moves_on():
    engine, _ = make("wavelength", players=3)
    expire(engine)
    assert engine.phase == "dial" and engine.clue == ""


# ---- KBC -------------------------------------------------------------------

def kbc(players=3):
    engine, _ = make("kbc", players=players)
    return engine


def right(engine):
    engine.handle_action(engine.hot_seat, "answer", {"index": engine.correct})


def test_climbing_the_whole_ladder_wins():
    engine = kbc()
    for rung, prize in enumerate(midgroup.C.KBC_LADDER):
        assert engine.rung == rung and engine.public_state()["prize"] == prize
        engine.handle_action(engine.hot_seat, "answer", {"index": 9})
        right(engine)
        assert engine.phase == "reveal" and engine.banked == prize
        if engine.outcome != "won":
            expire(engine)
    assert engine.outcome == "won" and engine.seat_over
    expire(engine)
    assert engine.hot_seat == "p1" and engine.rung == 0 and engine.banked_by["p0"] == prize


@pytest.mark.parametrize("rung, kept", [(0, 0), (4, 0), (5, midgroup.C.KBC_LADDER[4])])
def test_running_out_of_time_falls_back_to_the_milestone(rung, kept):
    engine = kbc()
    engine.rung = rung
    expire(engine)
    assert engine.outcome == "wrong" and engine.banked == kept


def test_the_room_is_polled_and_the_seat_answers_after():
    engine = kbc()
    engine.handle_action("p1", "lifeline_poll", {})
    assert engine.phase == "answer"
    engine.handle_action("p0", "lifeline_poll", {})
    engine.handle_action("p0", "lifeline_poll", {})
    engine.handle_action("p1", "poll_vote", {"index": 2})
    engine.handle_action("p2", "poll_vote", {"index": 44})
    state = engine.public_state()
    assert state["phase"] == "poll" and state["pollTally"][2] == 100 and state["pollCount"] == 1
    engine.tick(0.1)
    expire(engine)
    assert engine.phase == "answer" and not engine.lifelines["poll"]


def test_fifty_and_skip_work_once():
    engine = kbc()
    engine.handle_action("p0", "lifeline_fifty", {})
    hidden = list(engine.hidden)
    assert len(hidden) == 2 and engine.correct not in hidden
    engine.handle_action("p0", "answer", {"index": hidden[0]})
    assert engine.phase == "answer"
    engine.handle_action("p0", "lifeline_skip", {})
    assert engine.hidden == [] and engine.rung == 0 and engine.lifelines == {"fifty": False, "poll": True, "skip": False}


def test_a_pool_that_runs_dry_starts_over():
    engine = kbc()
    engine.pool = engine.pool[:1]
    engine.used = {engine.pool[0][0]}
    engine._load_question()
    assert engine.question[0] == engine.pool[0][0]


@pytest.mark.parametrize("when", ["answer", "reveal"])
def test_the_hot_seat_keeps_what_it_banked_when_it_leaves(when):
    engine = kbc()
    right(engine)
    if when == "answer":
        expire(engine)
        leave(engine, "p0")
    else:
        leave(engine, "p0")
        expire(engine)
    assert engine.outcome == "walked" and engine.banked_by["p0"] == midgroup.C.KBC_LADDER[0]
    expire(engine)
    assert engine.hot_seat == "p1"


def test_an_empty_hot_seat_is_skipped():
    engine = kbc()
    leave(engine, "p1")
    engine.handle_action("p0", "walk_away", {})
    expire(engine)
    assert engine.hot_seat == "p2"
    leave(engine, "p2")
    expire(engine)
    assert engine.is_over() and engine.phase == "final"
    engine.handle_action("p2", "walk_away", {})
    engine.tick(0.1)


# ---- Bollywood Charades ----------------------------------------------------

def charades(players=3):
    engine, _ = make("bollywood_charades", players=players)
    engine.title = "Sholay"
    return engine


def test_the_right_film_scores_once_for_guesser_and_actor():
    engine = charades()
    actor = engine.actor
    guess = next(p.id for p in engine.room.players if p.id != actor)
    engine.handle_action(actor, "guess", {"text": "Sholay"})
    engine.handle_action(guess, "guess", {"text": "Lagaan"})
    engine.handle_action(guess, "guess", {"text": "sholay"})
    engine.handle_action(guess, "guess", {"text": "sholay"})
    assert engine.scores[guess] >= 499 and engine.scores[actor] == 100
    engine.handle_action(actor, "pass", {})
    assert engine.title == "Sholay"                          # guessed already: no swapping it now


def test_a_film_can_be_swapped_twice():
    engine = charades()
    seen = {engine.title}
    for _ in range(3):
        engine.handle_action(engine.actor, "pass", {})
        seen.add(engine.title)
    assert len(seen) == 3 and engine.passes_left == 0


def test_the_show_goes_on_when_the_actor_leaves():
    engine = charades()
    engine.on_player_join(engine.room.player("p0"))
    assert len(engine.order) == 3
    first = engine.actor
    leave(engine, first)
    assert engine.phase == "reveal" and engine.public_state()["title"] == "Sholay"
    expire(engine)
    assert engine.actor != first and engine.phase == "act"
    expire(engine)
    assert engine.phase == "reveal"
    drop(engine, *[p.id for p in engine.room.players])
    expire(engine)
    assert engine.actor in engine.order
    engine.order = []
    assert engine._next_actor() is None
