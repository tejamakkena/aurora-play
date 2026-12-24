"""The talking games and the quiz show at their edges: the debater who walked
off, the secret nobody can hold, the question bank that ran out."""

import random
import threading
import time

import pytest

from games import brain_puzzles, content_service as cs, topic_gen
from games.native_hub.engines import talk, trivia_show, truth_dare
from games.native_hub.engines.twenty_race import TwentyRaceEngine
from tests.test_engine_edges_duels import drop, expire, leave
from tests.test_native_engines import _NullBroadcaster, make
from utils.room_manager import RoomRegistry


# ---- Hot Takes -------------------------------------------------------------

def debate(players=4):
    engine, _ = make("hot_takes", players=players)
    return engine


def skip_to(engine, phase):
    for _ in range(8):
        if engine.phase == phase:
            return
        expire(engine)
    raise AssertionError(engine.phase)


def test_a_debate_runs_out_of_prompts_gracefully(monkeypatch):
    engine = debate()
    monkeypatch.setattr(talk.cs, "pick_one", lambda *a, **k: None)
    engine.used = {cs.norm_key(p) for p in talk.HOT_TAKES[1:]}
    assert engine._pick_prompt() == talk.HOT_TAKES[0]
    engine.used.add(cs.norm_key(talk.HOT_TAKES[0]))
    assert engine._pick_prompt() in talk.HOT_TAKES


def test_a_vote_may_name_the_debater_instead_of_the_side():
    engine = debate()
    voters = engine.voters()
    engine.handle_action(voters[0], "vote", {"side": "for"})
    skip_to(engine, "vote")
    engine.handle_action(voters[0], "vote", {"targetID": "nobody"})
    engine.handle_action(engine.for_id, "vote", {"side": "for"})
    assert engine.votes == {}
    engine.handle_action(voters[0], "vote", {"targetID": engine.for_id})
    engine.handle_action(voters[1], "vote", {"targetID": engine.against_id})
    assert engine.votes == {voters[0]: "for", voters[1]: "against"}
    engine.tick(0.1)
    assert engine.phase == "reveal" and engine.round_result["tie"]


@pytest.mark.parametrize("side", ["for", "against"])
def test_a_debater_who_leaves_gives_up_their_time(side):
    engine = debate()
    skip_to(engine, side)
    leave(engine, engine.for_id if side == "for" else engine.against_id)
    engine.tick(0.1)
    assert engine.phase == ("switch" if side == "for" else "vote")


def test_a_debate_needs_two_people():
    engine = debate(players=3)
    drop(engine, "p0", "p1")
    assert engine._pick_debaters() == ("p2", None)
    drop(engine, "p2")
    assert engine._pick_debaters() == (None, None) and engine._is_live(None) is False


def test_the_debates_end_with_the_final_scores():
    engine = debate(players=3)
    for _ in range(40):
        expire(engine)
    assert engine.is_over() and "final scores" in engine.public_state()["hostPrompt"]
    engine.handle_action("p0", "vote", {"side": "for"})
    engine.tick(0.1)


# ---- Twenty Questions ------------------------------------------------------

def twenty(players=3):
    engine, _ = make("twenty_questions", players=players)
    expire(engine)
    assert engine.phase == "ask"
    return engine


def askers(engine):
    return [p.id for p in engine.room.players if p.id != engine.answerer_id]


def test_an_empty_table_has_nobody_to_think_of_something():
    engine = twenty()
    drop(engine, "p0", "p1", "p2")
    assert engine._pick_answerer() is None and engine._is_live(None) is False
    engine.tick(0.1)
    assert engine.phase == "reveal" and not engine.round_result["solved"]


def test_a_secret_from_a_used_up_pool_still_avoids_this_games_own(monkeypatch):
    engine = twenty()
    seen = []

    def pick_one(room, kind, avoid=()):
        seen.append(set(avoid))
        return ("animals", "Frog") if len(seen) == 1 else ("foods", "Mango")
    monkeypatch.setattr(talk.cs, "pick_one", pick_one)
    engine.used, engine._last_category = {("animals", "Frog")}, "animals"
    assert engine._pick_secret() == ("foods", "Mango") and seen[1] == {cs.norm_key("Frog")}


def test_only_a_player_with_something_to_say_may_guess():
    engine = twenty()
    late = engine.room.add_player("late", "Late", "s9")
    engine.handle_action(late.id, "guess", {"text": engine.secret})
    engine.handle_action(askers(engine)[0], "guess", {"text": "  "})
    engine.handle_action(engine.answerer_id, "guess", {"text": engine.secret})
    assert engine.phase == "ask" and engine.log == []


def test_i_know_it_fades_if_they_type_nothing():
    engine = twenty()
    me = askers(engine)[0]
    engine.handle_action(me, "buzz", {})
    engine.tick(0.1)
    assert engine.public_state()["typingIDs"] == [me]
    engine.typing[me] -= 31
    engine.tick(0.1)
    assert engine.typing == {}


def test_twenty_questions_ends_with_the_final_scores():
    engine = twenty()
    for _ in range(12):
        expire(engine)
    assert engine.is_over() and "last round" in engine.public_state()["hostPrompt"]
    engine.tick(0.1)


# ---- Twenty Questions, the race --------------------------------------------

@pytest.fixture
def race(monkeypatch):
    room = RoomRegistry().create("twenty_questions")
    engine = TwentyRaceEngine(room, _NullBroadcaster())
    monkeypatch.setattr(engine, "background", False)
    engine.answerer = lambda secret, category, text: "yes"
    engine.start([room.add_player(f"p{i}", f"P{i}", f"s{i}") for i in range(3)])
    engine.secret = "Frog"
    expire(engine)
    assert engine.phase == "race"
    return engine


def ask(engine, text, pid="p0"):
    engine.last_ask.clear()
    engine.handle_action(pid, "ask", {"text": text})


@pytest.mark.parametrize("question", ["Is it a frog?", "is it frog", "IS IT A FROG?", "Frog?"])
def test_asking_for_the_answer_is_a_right_guess(race, question):
    ask(race, question)
    assert race.solver == "p0" and race.phase == "reveal" and race.scores["p0"] == 500 and race.wrong == {}


def test_a_question_has_to_be_words(race):
    for text in (None, 7, "", "ab"):
        ask(race, text)
    race.handle_action("ghost", "ask", {"text": "Is it green?"})
    race.handle_action("p0", "guess", {"text": 9})
    assert race.asks == [] and race.wrong == {}
    ask(race, "Is it green?")
    race.handle_action("p0", "ask", {"text": "Is it small?"})          # too soon after the last
    assert [a["answer"] for a in race.asks] == ["yes"]


def test_a_wrong_guess_locks_the_phone_for_a_moment(race):
    for text in ("Toad", "Newt"):
        race.handle_action("p0", "guess", {"text": text})
    assert race.wrong["p0"] == 1
    race.locked_until["p0"] = 0
    race.wrong["p0"] = 3
    race.handle_action("p0", "guess", {"text": "Frog"})
    assert race.solver is None


def test_an_answer_from_the_last_round_is_ignored(race):
    def slow(secret, category, text):
        race.round_token += 1                                   # the round moved on while it thought
        return "no"
    race.answerer = slow
    ask(race, "Is it green?")
    assert race.asks[0]["answer"] is None


def test_the_answer_comes_back_on_its_own_thread(race):
    done = threading.Event()
    race.background = True
    race.answerer = lambda *a: done.set() or "no"
    ask(race, "Is it green?")
    assert done.wait(5)
    for _ in range(100):
        if race.asks[0]["answer"]:
            break
        time.sleep(0.01)
    assert race.asks[0]["answer"] == "no"


def test_a_race_nobody_wins_reveals_and_moves_on(race):
    expire(race)
    assert race.phase == "reveal" and race.public_state()["secret"] == "Frog"
    expire(race)
    assert race.phase == "intro" and race.round == 2


# ---- Two Truths ------------------------------------------------------------

def truths(players=4):
    engine, _ = make("host_lies", players=players)
    for i in range(players):
        engine.handle_action(f"p{i}", "submit", {"facts": ["a", "b", "c"], "lie": 0})
    return engine


def test_a_player_who_left_loses_their_hot_seat():
    engine = truths()
    engine.tick(0.1)
    assert engine.phase == "grill" and engine.total_rounds == 4
    first, second, third, fourth = engine.order
    leave(engine, second)
    skip_to(engine, "reveal")
    expire(engine)
    assert engine.subject == third
    leave(engine, fourth)
    skip_to(engine, "reveal")
    expire(engine)
    assert engine.is_over()


def test_a_writer_who_left_never_gets_a_seat():
    engine = truths()
    leave(engine, "p0")
    engine.tick(0.1)
    assert "p0" not in engine.order and len(engine.order) == 3


def test_a_leavers_vote_goes_with_them():
    engine = truths()
    skip_to(engine, "vote")
    voter = next(p for p in engine.order if p != engine.subject)
    engine.handle_action(voter, "vote", {"index": 1})
    drop(engine, voter)
    engine.on_player_leave(voter)
    assert voter in engine.votes                                # only a dropped phone: the vote stands
    leave(engine, voter)
    assert engine.votes == {}


# ---- Would You Rather ------------------------------------------------------

def test_a_leaver_takes_their_side_with_them():
    engine, _ = make("would_rather", players=3)
    for pid, side in (("p0", "a"), ("p1", "b"), ("p2", "c")):
        engine.handle_action(pid, "vote", {"side": side})
    assert engine.votes == {"p0": "a", "p1": "b"}
    engine.convinced = {"p1"}
    leave(engine, "p1")
    assert engine.votes == {"p0": "a"} and engine.convinced == set()


# ---- Truth or Dare ---------------------------------------------------------

def dares(players=3, playing=True):
    engine, roster = make("truth_or_dare", players=players)
    roster[0].is_host = True
    if playing:
        engine.handle_action("p0", "start_play", {})
        assert engine.phase == "choose"
    return engine


def test_names_are_tidied_and_never_doubled():
    engine = dares(playing=False)
    engine.handle_action("p1", "add_names", {"names": ["Zed"]})
    engine.handle_action("p0", "add_names", {"names": [7, "  Asha ", "asha", "Ben, Cara\nDev", ""]})
    assert [p["name"] for p in engine.participants] == ["P0", "P1", "P2", "Asha", "Ben", "Cara", "Dev"]
    assert truth_dare._clean_name(None) == ""
    engine.handle_action("p0", "add_names", {"name": ",".join(f"G{i}" for i in range(20))})
    assert len(engine.participants) == truth_dare.MAX_PARTICIPANTS
    engine.handle_action("p0", "set_level", {"level": "nightmare"})
    engine.handle_action("p0", "set_level", {"level": "teens"})
    assert engine.level == "teens"


def test_a_removed_name_is_gone_from_the_bag_too():
    engine = dares(playing=False)
    engine.bag, engine.last_id = ["p1", "p2"], "p1"
    engine.handle_action("p0", "remove_name", {"id": "nobody"})
    engine.handle_action("p0", "remove_name", {"id": "p1"})
    engine.handle_action("p0", "remove_name", {"id": "p0"})
    assert engine.bag == ["p2"] and engine.last_id is None and engine._name("p1") == "Player"
    engine.handle_action("p0", "start_play", {})
    assert engine.phase == "setup"                              # one name is not a game


def test_a_late_phone_joins_this_lap_but_a_bot_or_a_finished_game_does_not():
    engine = dares()
    late = engine.room.add_player("late", "Late", "s9")
    engine.on_player_join(late)
    engine.on_player_join(late)
    assert engine.bag.count("late") == 1 and engine._present("late") and not engine._present("nobody")
    engine._add_participant("g1", "Guest", guest=True)
    assert engine._present("g1")
    robot = engine.room.add_player("bot", "Bot", "s8")
    robot.is_bot = True
    engine.on_player_join(robot)
    engine.handle_action("p1", "end", {})
    assert not engine.is_over()
    engine.handle_action("p0", "end", {})
    engine.on_player_join(engine.room.add_player("later", "Later", "s7"))
    engine.handle_action("p0", "start_play", {})
    assert engine.is_over() and not {"bot", "later"} & {p["id"] for p in engine.participants}


def test_the_turn_moves_on_when_the_player_goes():
    engine = dares()
    gone = engine.current
    drop(engine, gone)
    engine.on_player_leave(gone)
    assert engine.current not in (gone, None) and engine.phase == "choose"
    drop(engine, *[p.id for p in engine.room.players])
    engine.on_player_leave(engine.current)
    assert engine.phase == "setup" and engine.current is None


def test_a_deck_that_runs_out_is_reshuffled(monkeypatch):
    engine = dares()
    monkeypatch.setattr(truth_dare.cs, "pick_one", lambda room, kind, avoid=(): "Sing a song.")
    engine.level = "adults"
    assert engine._draw("dare") == "Sing a song."
    engine.used.add("another")
    assert engine._draw("dare") == "Sing a song." and engine.used == {cs.norm_key("Sing a song.")}
    monkeypatch.setattr(truth_dare.cs, "pick_one", lambda room, kind, avoid=(): None)
    assert "laugh" in engine._draw("dare")


def test_a_secret_dare_waits_for_the_right_person():
    engine = dares()
    target = engine.current
    friend = next(p for p in ("p0", "p1", "p2") if p != target)
    def write(author, text, to=target): engine.handle_action(author, "secret_dare", {"targetID": to, "text": text})
    write("ghost", "Hop")
    write(friend, "  ")
    write(friend, "Hop", to=friend)
    write(friend, "Hop", to="nobody")
    assert not any(engine.secret_dares.values())
    write(friend, "Hop")
    write(friend, "Skip  twice")
    engine.secret_dares[target] += [("x", "1"), ("y", "2")]
    write(next(p for p in ("p0", "p1", "p2") if p not in (target, friend)), "One too many")
    assert [t for _, t in engine.secret_dares[target]] == ["Skip twice", "1", "2"]
    engine.handle_action(target, "choose", {"kind": "sing"})
    engine.handle_action(target, "choose", {"kind": "dare"})
    assert engine.prompt == "Skip twice" and engine.from_friend


@pytest.mark.parametrize("kind, call, change, outcome", [
    ("truth", "done", 1, "truth"), ("truth", "skip", -1, "skipped"),
    ("dare", "done", 2, "dare"), ("dare", "skip", -1, "skipped")])
def test_the_host_judges_the_turn(kind, call, change, outcome):
    engine = dares()
    player = engine.current
    engine._score(player, 5)
    engine.handle_action("p0", "choose", {"kind": kind})
    if kind == "dare":
        engine.handle_action("p0", "caught", {})                # you cannot lie on a dare
    engine.handle_action("p0", call, {})
    assert engine.last_result["outcome"] == outcome and engine.last_result["playerID"] == player
    assert next(p["score"] for p in engine.participants if p["id"] == player) == 5 + change


@pytest.mark.parametrize("call, change, outcome", [("done", -1, "punished"), ("skip", -3, "refused")])
def test_a_liar_is_punished(call, change, outcome):
    engine = dares()
    player = engine.current
    engine._score(player, 5)
    engine.handle_action(player, "choose", {"kind": "truth"})
    engine.handle_action(player, "switch", {})
    engine.handle_action(player, "switch", {})                  # one swap a turn
    assert engine.kind == "dare"
    engine.kind = "truth"
    engine.handle_action("p0", "caught", {})
    engine.switched = False
    engine.handle_action(player, "switch", {})
    engine.handle_action("p0", "caught", {})
    assert engine.phase == "punish" and engine.kind == "punish"
    engine.handle_action("p0", call, {})
    assert engine.last_result["outcome"] == outcome
    assert next(p["score"] for p in engine.participants if p["id"] == player) == 5 + change


def test_a_performance_the_room_loves_earns_a_bonus():
    engine = dares()
    player = engine.current
    engine.handle_action("p0", "choose", {"kind": "dare"})
    engine.handle_action(player, "rate", {"stars": 3})
    engine.handle_action("ghost", "rate", {"stars": 3})
    for pid in ("p0", "p1", "p2"):
        engine.handle_action(pid, "rate", {"stars": 9})
        engine.handle_action(pid, "rate", {"stars": 3})
    engine.handle_action("p0", "done", {})
    assert engine.last_result["bonus"] == 1 and engine.last_result["ratingCount"] == 2
    engine.handle_action("p0", "end", {})
    assert engine.say_text.endswith("wins!")


# ---- Trivia ----------------------------------------------------------------

def quiz(players=2, pool=None):
    engine, _ = make("trivia", players=players)
    if pool is not None:
        engine.pool, engine._used = pool, set()
        engine.total_rounds = min(9, len(pool))
    return engine


def bank(**counts):
    return [(name, f"{name} {i}?", ["a", "b", "c", "d"], 0) for name, n in counts.items() for i in range(n)]


def test_a_puzzle_without_four_answers_is_left_out(monkeypatch):
    monkeypatch.setattr(brain_puzzles, "mix", lambda n, level, **k: [{"kind": "math"}] * n)
    puzzles = iter([{"options": ["1", "2"], "answer": "1", "prompt": "?"}, {"options": list("abcd"), "answer": "z", "prompt": "?"},
                    {"options": list("abcd"), "answer": "c", "prompt": "Third?"}])
    monkeypatch.setattr(brain_puzzles, "make", lambda *a: next(puzzles))
    assert trivia_show.brain_questions(3) == [(trivia_show.BRAIN_CATEGORY, "Third?", list("abcd"), 2)]


GOOD = {"question": "Who?", "options": ["a", "b", "c", "d"], "correct_answer": 1}


def test_questions_that_make_no_sense_fall_back_to_the_pack(monkeypatch):
    engine = quiz()
    engine.room.seed_questions = [{"nonsense": True}]
    assert engine._start_from_seeds() is False
    monkeypatch.setattr(topic_gen, "_fetch", lambda *a, **k: ([], "ai"))
    assert engine._start_from_topic("Space") is False
    monkeypatch.setattr(topic_gen, "_fetch", lambda *a, **k: ([{"nonsense": True}], "ai"))
    assert engine._start_from_topic("Space") is False and not engine.custom


def test_a_custom_quiz_saves_its_spare_questions_for_the_finale():
    engine = quiz()
    engine._setup_custom([("Mine", f"Q{i}?", list("abcd"), 0) for i in range(11)], "Mine")
    assert engine.total_rounds == 9 and engine._finale_available() == 2
    engine.question_no = 9
    engine._begin_finale()
    assert engine.finale_total == 2
    engine._next_finale_question()
    assert engine.question[1] == "Q9?"
    engine.finale_no = 2
    engine._next_finale_question()                              # nothing left to ask
    assert engine.phase == "summary"
    engine.question_no = 10
    assert engine._take_main_question() is None


def test_thin_categories_and_a_surprise_fill_the_doors():
    engine = quiz(pool=bank(History=3, Science=3, Art=1, Food=2))
    offer = engine._offer_categories()
    assert set(offer[:2]) == {"History", "Science"} and set(offer[2:4]) == {"Art", "Food"}
    assert offer[4] == trivia_show.MIXED_CATEGORY and len(offer) == 5
    engine._deal_round("Food")
    assert [q[0] for q in engine.round_questions[:2]] == ["Food", "Food"] and len(engine.round_questions) == 3


def test_a_bank_that_runs_dry_repeats_before_it_stops():
    engine = quiz(pool=bank(History=1))
    engine.round_questions = []
    only = engine.pool[0]
    assert engine._take_main_question() == only and engine._take_finale_question() == only
    engine._mark_asked(only)
    assert engine._take_main_question() == only and engine._take_finale_question() == only
    engine.pool = []
    assert engine._take_finale_question() is None
    engine._next_question()                                     # nothing to ask: on to the finale, then the scores
    assert engine.phase == "summary" and engine.total_rounds == 0


def test_a_pack_with_no_questions_ends_politely(monkeypatch):
    monkeypatch.setattr(trivia_show, "fresh_questions", lambda *a: [])
    monkeypatch.setattr(trivia_show, "brain_questions", lambda: [])
    engine = quiz()
    expire(engine)
    assert engine.phase == "summary" and engine.winner_id is None
    expire(engine)
    assert engine.is_over()
    engine.tick(0.1)
    engine.handle_action("p0", "answer", {})


def open_question(engine):
    engine._next_question()
    engine.choices_at = time.time() - 1


def test_only_a_real_answer_to_this_question_counts():
    engine = quiz(pool=bank(History=9))
    open_question(engine)
    qid = engine.question_id
    for data in ({"questionID": "q0", "choiceIndex": 0}, {"questionID": qid, "choiceIndex": "0"},
                 {"questionID": qid, "choiceIndex": True}, {"questionID": qid, "choiceIndex": 4}):
        engine.handle_action("p0", "answer", data)
    engine.handle_action("ghost", "answer", {"questionID": qid, "choiceIndex": 0})
    engine.handle_action("p0", "answer", "0")
    assert engine.answered == {}
    engine.handle_action("p0", "answer", {"questionID": qid, "choiceIndex": 0})
    engine.handle_action("p0", "answer", {"questionID": qid, "choiceIndex": 1})
    assert engine.answered == {"p0": 0}


def test_a_power_needs_a_rival():
    engine = quiz(players=3)
    engine.phase, engine.power_picks = "power_pick", {}
    for data in ({"power": "laser"}, {"power": "fog"}, {"power": "fog", "targetID": "p0"}, {"power": "fog", "targetID": "x"}):
        engine.handle_action("p0", "pick_power", data)
    assert engine.power_picks == {}
    engine.handle_action("p0", "pick_power", {"power": "fog", "targetID": "p1"})
    engine.handle_action("p0", "pick_power", {"power": "shield"})
    engine.handle_action("p1", "pick_power", {"power": "shield"})
    engine.handle_action("p2", "pick_power", {"power": "fog", "targetID": "p1"})
    engine._resolve_powers()
    assert engine.shield_blocks == {"p1": ["P0"]} and [h["fromID"] for h in engine.hits["p1"]] == ["p2"]


def test_a_vote_has_to_be_for_a_door_on_offer():
    engine = quiz()
    expire(engine)
    assert engine.phase == "category_vote"
    for index in ("0", True, 9):
        engine.handle_action("p0", "vote_category", {"index": index})
    assert engine.votes == {}
    drop(engine, "p0", "p1")
    engine.tick(0.1)
    assert engine.phase == "category_vote"                      # nobody here: only the clock moves it
    expire(engine)
    assert engine.phase == "category_reveal" and engine.chosen_category in engine.categories
