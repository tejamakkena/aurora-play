"""The other way out of each decision: nothing was picked, nobody was there, it
was not time yet. Each of these is a moment the game has to do nothing, or do
the quiet thing, and used to go unchecked."""

import importlib.util
import json
import random
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from games import (ai_decks, brain_puzzles, content_service as cs, game_night, llm_json, neuropulse,
                   night_party, profiles, room_resume, show_host, topic_gen, travel_items, voice)
from games.native_hub import broadcast, qr, registry
from games.native_hub.engines import brain_battle, last_tap, trivia_show
from games.native_hub.engines._placeholder import PlaceholderEngine
from games.native_hub.engines.host_lies import HostLiesEngine
from games.native_hub.engines.party import _within_one_edit
from tests.test_engine_edges_duels import drop, expire, leave
from tests.test_native_engines import make
from tests.test_native_room_edges import built, pump, table         # noqa: F401  (two are fixtures)
from utils.room_manager import RoomRegistry, RoomState


def game(game_id, players=4):
    return make(game_id, players=players)[0]


def fresh(game_id):
    """The same room, but a game that has not started yet."""
    engine, roster = make(game_id)
    return type(engine)(engine.room, engine.bc), roster


def test_a_score_for_a_player_who_is_gone_goes_nowhere():
    engine = game("bluff_it")
    engine.show_score("ghost", 10)
    engine.add_score("ghost", 10)
    engine.add_score("p0", 10)
    engine.add_score("p0", 5)
    assert engine.room.player("p0").score == 15


# ---- team and party games --------------------------------------------------

def test_one_player_is_only_one_team():
    engine, roster = fresh("cipher_grid")
    engine.start(roster[:1])
    assert set(engine.spymasters) == {engine.RED}


def test_a_key_with_nobody_to_take_it_stays_put():
    engine, roster = fresh("cipher_grid")
    engine.start(roster[:2])
    red = engine.spymasters[engine.RED]
    leave(engine, red)
    assert engine.spymasters[engine.RED] == red


def test_a_vote_nobody_casts_lets_the_spy_off():
    engine = game("odd_one_out")
    expire(engine)
    assert engine.phase == "vote"
    expire(engine)
    assert engine.phase == "reveal" and engine.scores[engine.spy] > 0


@pytest.mark.parametrize("game_id", ["wavelength", "bollywood_charades", "kbc"])
def test_a_game_with_nobody_in_it_just_runs_down(game_id):
    engine, _ = make(game_id)
    engine.start([])
    for _ in range(80):
        expire(engine)
    assert engine.is_over()


def test_the_last_clue_giver_standing_keeps_their_clue():
    engine = game("wavelength")
    psychic, target = engine.psychic, engine.target
    drop(engine, *[p for p in ("p0", "p1", "p2", "p3") if p != psychic])
    order, engine.order = engine.order, [psychic]
    engine.on_player_leave(psychic)
    assert engine.psychic == psychic and engine.target == target and order


def test_the_heist_reveal_waits_for_its_clock():
    engine = game("heist")
    engine._enter_phase("thieves_move")
    engine._resolve_round()
    assert engine.phase == "reveal"
    engine.tick(0.1)
    assert engine.phase == "reveal"


def test_a_blank_word_is_not_an_answer():
    engine = game("mind_meld")
    engine.handle_action("p0", "word", {"word": "   "})
    assert engine.submissions == {}


def test_the_sculptor_result_stays_up_a_moment():
    engine = game("speed_sculptor")
    expire(engine)
    expire(engine)
    assert engine.showing_result
    engine.tick(0.1)
    assert engine.showing_result and engine.round == 1


def night(players=6):
    engine = game("mafia", players=players)
    return engine, {role: next(p for p, r in engine.roles.items() if r == role) for role in set(engine.roles.values())}


def test_a_doctor_saves_the_victim():
    engine, who = night()
    victim = who["villager"]
    engine.handle_action(who["mafia"], "eliminate", {"targetID": victim})
    engine.handle_action(who["doctor"], "save", {"targetID": victim})
    engine.night_actions.setdefault(who["mafia"], {"action": "eliminate", "target": victim})
    engine._resolve_night()
    assert engine.alive[victim] and engine.last_eliminated is None


def test_a_night_the_mafia_sleep_through_harms_nobody():
    engine, _ = night()
    expire(engine)
    assert engine.phase == "day" and all(engine.alive.values())


def test_the_night_does_not_wait_for_a_phone_that_has_gone():
    engine, who = night()
    drop(engine, *[p for p, role in engine.roles.items() if role in ("doctor", "sheriff")])
    others = [p for p, role in engine.roles.items() if role == "mafia"]
    for pid in others:
        engine.handle_action(pid, "eliminate", {"targetID": who["villager"]})
    assert engine.phase == "day" and not engine.alive[who["villager"]]


def test_a_ghost_bets_on_the_living_by_day():
    engine, who = night()
    ghost, living = who["villager"], who["doctor"]
    engine.alive[ghost] = False
    engine.handle_action(ghost, "ghost_bet", {"targetID": living})              # still night
    engine.phase = "day"
    engine.handle_action(ghost, "ghost_bet", {"targetID": ghost})
    assert engine.ghost_bets == {}
    engine.handle_action(ghost, "ghost_bet", {"targetID": living})
    assert engine.ghost_bets == {ghost: living}


def test_a_room_team_with_a_stranger_in_it():
    engine, roster = make("antakshari")
    engine.room.teams = {"teams": [{"id": "a", "members": ["p0", "ghost", "p0"]}, {"id": "b", "members": ["p1"]}]}
    engine.start(roster)
    members = [set(t["members"]) for t in engine.teams]
    assert "p0" in members[0] and "p1" in members[1] and set().union(*members) == {"p0", "p1", "p2", "p3"}


def test_a_bot_never_has_to_tell_the_truth():
    engine, roster = make("truth_or_dare")
    roster[1].is_bot = True
    engine.start(roster)
    assert [p["id"] for p in engine.participants] == ["p0", "p2", "p3"]


def test_a_story_waits_for_every_vote_unless_the_host_says_so():
    engine = game("story_chain")
    engine.phase = "vote"
    engine.handle_action("p1", "reveal", {})
    assert not engine.is_over()


def test_an_outnumbered_pair_is_not_a_lone_wolf():
    engine = game("would_rather", players=5)
    for i, side in enumerate("aaabb"):
        engine.handle_action(f"p{i}", "vote", {"side": side})
    expire(engine)
    assert [engine.scores[f"p{i}"] for i in range(5)] == [100, 100, 100, 0, 0]


def test_a_vote_for_a_fourth_statement():
    engine = game("host_lies")
    engine.phase, engine.subject = "vote", "p0"
    engine.handle_action("p1", "vote", {"index": 3})
    engine.handle_action("p1", "vote", {"index": True})
    assert engine.votes == {}


def test_nobody_to_debate():
    engine = game("hot_takes")
    drop(engine, "p0", "p1", "p2", "p3")
    engine._new_round()
    assert engine.hints == {} and engine.public_state()["forName"] == ""


def test_a_whole_team_away_leaves_the_judging_to_whoever_is_here():
    engine = game("guess_the_song", players=6)
    assert len(engine.team_members) == 2
    away = engine.team_members[1 - engine.active_team]
    drop(engine, *away)
    assert engine._pick_judge() in engine.team_members[engine.active_team]


@pytest.mark.parametrize("a, b, close", [("cat", "bat", True), ("cat", "cats", True), ("cat", "dog", False),
                                         ("cat", "chat", True), ("cat", "cat", True)])
def test_one_letter_out(a, b, close):
    assert _within_one_edit(a, b) is close


def test_a_host_who_cannot_mix_it_up_carries_on():
    host = HostLiesEngine(game("chess", 2).room, None)
    host.rng = SimpleNamespace(shuffle=lambda cards: None)
    host.schedule = [True] * 5
    host._shuffle_schedule()
    assert host.schedule == [True] * 5


# ---- cards and boards ------------------------------------------------------

def poker(*chips):
    engine = game("poker", players=len(chips))
    engine.pot, engine.next_hand_at = 0, time.time() + 60
    engine.chips = {f"p{i}": n for i, n in enumerate(chips)}
    return engine


def test_the_next_hand_waits_while_anyone_is_still_broke():
    engine = poker(0, 0, 0, 500)
    engine.rebuys = True
    later = engine.next_hand_at
    engine.handle_action("p0", "rebuy", {})
    engine.handle_action("p1", "sit_out", {})
    assert engine.next_hand_at == later                         # p2 has not decided
    engine.handle_action("p2", "sit_out", {})
    assert engine.next_hand_at < later


def test_a_bet_of_exactly_the_call_is_a_call():
    engine = game("poker", players=3)
    pid = engine.current_player_id()
    bet, raises = engine.current_bet, engine.raises
    engine.handle_action(pid, "bet", {"amount": bet})
    assert engine.contrib[pid] == bet and engine.raises == raises


def test_an_all_in_too_small_to_be_a_raise_does_not_set_the_next_one():
    engine = game("poker", players=3)
    pid = engine.current_player_id()
    engine.chips[pid] = engine.current_bet - engine.contrib[pid] + 1
    minimum, bet = engine.last_raise, engine.current_bet
    engine.handle_action(pid, "bet", {"amount": 10_000})
    assert engine.current_bet == bet + 1 and engine.last_raise == minimum and pid in engine.all_in


def test_a_player_with_nothing_left_sits_the_spin_out():
    engine = game("roulette", players=2)
    engine.chips["p0"] = 0
    assert engine._still_in() == ["p1"]


def test_a_hand_with_only_absent_players_left_in_it():
    engine = game("teen_patti", players=3)
    here = engine.current_player_id()
    drop(engine, *[p for p in engine.order if p != here])
    engine.folded = {here}
    engine.next_turn()
    assert not engine.is_over() and engine.folded == {here}


def test_the_turn_comes_round_when_nobody_is_there_to_take_it():
    engine = game("chess", players=2)
    drop(engine, "p0", "p1")
    before = engine.turn_index
    engine.next_turn()
    assert engine.turn_index == before


def test_a_wall_two_players_both_know_is_not_told_twice():
    engine = game("heist_escape", players=2)
    wall = engine.fragments["p0"][0]
    if wall not in engine.fragments["p1"]:
        engine.fragments["p1"].append(wall)
    leave(engine, "p0")
    assert engine.fragments["p1"].count(wall) == 1


def knockout(players=3):
    engine = game("battleship", players=players)
    assert engine.mode == "tournament"
    return engine


def test_a_match_goes_on_until_it_is_won():
    engine = knockout()
    looker = engine._spectators()[0]
    engine.handle_action(looker, "pick", {"playerID": looker})
    engine.handle_action(looker, "pick", "p0")
    assert engine.picks == {}
    expire(engine)
    engine.tick(0.1)
    assert engine.phase == "match"
    engine.challenger = None                                    # their record went mid-match
    waiting = len(engine.queue)
    engine._finish_match(engine.champion)
    assert engine.phase == "result" and len(engine.queue) == waiting
    engine.tick(0.1)
    assert engine.phase == "result"


# ---- reflexes, arcade and quizzes ------------------------------------------

def test_a_pattern_is_not_finished_until_its_last_pad():
    engine = game("simon_says", players=1)
    engine.phase, engine.progress = "input", 0
    engine.sequence = [engine.PADS[0], engine.PADS[1]]
    me = engine.current_player()
    engine.handle_action(me, "pad", {"pad": engine.PADS[0]})
    assert engine.progress == 1 and engine.best.get(me, 0) == 0


def test_a_tap_after_the_reaction_round_is_over():
    engine = game("last_tap")
    engine.kind, engine.phase = "reaction", "reveal"
    engine.score_value = {}
    engine.handle_action("p0", "tap", {})
    assert engine.score_value == {}
    engine.phase, engine.go_shown_at = "go", time.time()
    engine.tick(0.1)
    assert engine.phase == "go"                                 # still waiting for taps


def blast(players=2):
    engine = game("blast_runners", players=players)
    engine.enemies, engine.projectiles, engine.gems = {}, [], {(1, 1)}
    return engine


def test_nothing_happens_on_an_empty_square():
    engine = blast()
    lives, me = engine.lives_current, engine.players["p0"]
    me["invuln_until"] = 0
    engine._collect_gem_if_present(2, 1)
    engine._apply_hit_if_colliding("p0")
    assert engine.gems == {(1, 1)} and engine.lives_current == lives


def test_a_cleared_level_is_shown_before_the_next():
    engine = blast()
    for phase in ("levelFailed", "levelComplete"):
        engine.phase, engine.phase_until = phase, time.time() + 60
        engine.tick(0.1)
        assert engine.phase == phase and engine.level == 1


def test_guards_with_nowhere_to_go_stand_still(monkeypatch):
    engine = blast()
    boxed = {"type": "patroller", "col": 1, "row": 1, "dir": (1, 0)}
    turret = {"type": "turret", "col": 1, "row": 1, "next_fire_at": 0.0}
    engine.enemies = {"a": boxed, "b": turret}
    monkeypatch.setattr(engine, "_enemy_can_enter", lambda col, row: False)
    monkeypatch.setattr(engine, "_is_floor", lambda col, row: False)
    engine._step_enemies_once()
    engine._fire_turrets(time.time())
    assert (boxed["col"], boxed["row"]) == (1, 1) and engine.projectiles == []


def test_a_chaser_goes_for_the_nearest():
    engine = blast()
    engine.players["p0"].update(col=2, row=1, alive=True)
    engine.players["p1"].update(col=9, row=9, alive=True)
    assert engine._nearest_player(1, 1) == (2, 1)


def test_four_answers_even_when_the_near_misses_all_match():
    class Stuck(random.Random):
        def randrange(self, *a): return 0
        def choice(self, seq): return seq[0]
        def randint(self, low, high): return low + int(self.random() * (high - low + 1))
    rng = Stuck(1)
    answer, options = brain_battle.memory_options(rng, [5, 5, 5], backwards=False)
    assert answer in options and len(set(options)) == 4


def test_a_score_that_beats_nothing_is_not_saved(monkeypatch):
    engine = game("brain_battle", players=2)
    saved = []
    monkeypatch.setattr(brain_battle, "save_brain_scores", saved.append)
    engine._finalize()
    assert saved == [] and len(engine.final) == 2
    engine.phase = "final"
    engine.room.add_player("late", "Late", "s9")
    assert "brainTitle" not in engine.private_state("late")


def test_the_same_question_twice_in_the_pack_is_asked_once(monkeypatch):
    twice = [("Art", "Who?", list("abcd"), 0)] * 2 + [("Art", "When?", list("abcd"), 0)]
    monkeypatch.setattr(trivia_show, "fresh_questions", lambda *a: twice)
    monkeypatch.setattr(trivia_show, "brain_questions", lambda: [])
    assert sorted(q[1] for q in game("trivia").pool) == ["When?", "Who?"]


def test_an_anagram_that_will_not_scramble():
    class Still(random.Random):
        def shuffle(self, x): pass
    puzzle = brain_puzzles._anagram(1, Still(1))
    assert puzzle["answer"].upper() in puzzle["prompt"].replace(" ", "").upper()


def test_no_time_target_no_speed_bonus():
    assert neuropulse.step_points(True, 5, 100, 0) < neuropulse.step_points(True, 5, 100, 1000)


def test_a_right_guess_with_nobody_acting():
    engine = game("bollywood_charades")
    engine.actor = None
    engine.handle_action("p1", "guess", {"text": engine.title})
    assert engine.correct_ids == ["p1"] and engine.scores["p1"] > 0


def test_a_race_ignores_what_it_does_not_know():
    from games.native_hub.engines.twenty_race import TwentyRaceEngine
    engine, roster = make("twenty_questions")
    race = TwentyRaceEngine(engine.room, engine.bc)
    race.start(roster)
    race.phase = "race"
    race.handle_action("p0", "dance", {"text": "frog"})
    assert race.asks == []


# ---- the room around the game ----------------------------------------------

def test_giving_up_when_nobody_left():
    room = RoomRegistry().create("chess")
    for pid in ("a", "b"):
        room.add_player(pid, pid, pid)
    rows = broadcast.final_results(room, [{"playerID": "a", "name": "a", "score": 1, "rank": 1},
                                          {"playerID": "ghost", "name": "g", "score": 0, "rank": 2}], forfeit=False)
    assert [r["playerID"] for r in rows] == ["a", "ghost", "b"]
    rows = broadcast.final_results(room, [{"playerID": p, "name": p, "score": 0, "rank": 1} for p in "ab"], forfeit=True)
    assert [r["rank"] for r in rows] == [1, 1]


def test_a_bot_with_nothing_to_do(table, monkeypatch):               # noqa: F811
    room = table.open("trivia").room
    room.add_bot("Rumpo")
    engine = PlaceholderEngine(room, None)
    room.engine, room.state, moves = engine, RoomState.PLAYING, []
    engine.handle_action = lambda *a: moves.append(a)
    monkeypatch.setattr(broadcast.bots, "maybe_bot_action", lambda engine, bot: None)
    pump(room, None)
    assert moves == []


def test_the_lobby_opens_even_if_no_game_loads(monkeypatch):
    """A second copy of the module, so the real list of games is untouched."""
    monkeypatch.setitem(sys.modules, "games.native_hub.engines", None)
    spec = importlib.util.spec_from_file_location("registry_copy", registry.__file__)
    copy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(copy)
    assert copy.ENGINES == {} and registry.ENGINES


def test_no_join_picture_without_the_library(built, monkeypatch):    # noqa: F811
    monkeypatch.setitem(sys.modules, "qrcode", None)
    assert built[0].test_client().get("/native/qr/K7Q2MX").status_code == 501


def test_finishing_a_room_with_no_game_in_it(table):                 # noqa: F811
    table.open()
    table.room.engine = None
    broadcast.finish_game(table.io, table.room)
    assert [r["score"] for r in table.room.results] == [0, 0]


def test_ending_a_night_keeps_a_topic_the_host_typed(table):         # noqa: F811
    table.open()
    table.room.night, table.room.topic = {"kidsTopic": "Animals"}, "Cricket"
    table.send(table.tv, "end_night")
    assert table.room.night is None and table.room.topic == "Cricket"


def test_a_page_without_the_optional_scripts(built, tmp_path, monkeypatch):      # noqa: F811
    app, _ = built
    monkeypatch.setattr(app, "static_folder", str(tmp_path))
    with app.app_context():
        scripts = qr._play_scripts()
    assert scripts[-1] == "play/js/main.js" and not [s for s in scripts if "onestop" in s or "/games/" in s]


def test_a_bot_with_its_own_name_and_a_room_that_is_not_there():
    rooms = RoomRegistry()
    room = rooms.create("chess")
    assert room.add_bot("Rumpo").name == "Rumpo"
    rooms.remove("NOPE")
    assert rooms.get(room.code) is room


def test_a_saved_room_with_junk_in_it():
    room = SimpleNamespace(game_id="chess", options={}, night=None, topic="", content_pack="en")
    room_resume.restore(room, {"options": "all", "night": "tonight"})
    assert room.options == {} and room.night is None


def test_a_night_with_nobody_first(monkeypatch):
    said = []
    room = SimpleNamespace(game_id="chess", players=[], night={"totals": {}, "history": []})
    monkeypatch.setattr(show_host, "say", lambda *a, **k: said.append(a))
    monkeypatch.setattr(show_host, "_night", lambda r: r.night)
    monkeypatch.setattr(game_night, "standings", lambda r: [])
    show_host.game_finished(room, [{"playerID": "a", "rank": 2}], [])
    assert said == []


def test_a_party_without_a_shout(monkeypatch):
    script = night_party._script
    monkeypatch.setattr(night_party, "_script", lambda party: {**script(party), "shouts": [], "shouts_noname": []})
    lines = night_party.welcome_script({"occasion": "birthday", "honoree": "Asha"})
    assert lines and not [cue for _, cue in lines if "cheer" in str(cue)]
    monkeypatch.setitem(next(iter(night_party.STYLES.values())), "banter", "  ")
    assert all(text for text, _ in night_party.pack_lines())


def test_a_profile_outside_the_medals_and_a_friend_who_is_gone():
    players = [SimpleNamespace(id="me", name="Me", is_bot=False)]
    profiles.record_results("chess", [{"playerID": "me", "rank": 4, "score": 1}], players)
    data = profiles._load()
    assert data["me"]["stats"]["played"] == 1 and not data["me"]["stats"].get("podiums")
    data["me"]["friends"] = ["ghost"]
    profiles._save(data)
    assert profiles.friends_of("me") == []


# ---- content ---------------------------------------------------------------

def test_the_question_pool_takes_only_what_is_new(tmp_path, monkeypatch):
    plain = {"question": "What colour is a ripe banana?", "options": ["Yellow", "Blue", "Black", "White"], "correct_answer": 0}
    assert "category" not in cs._parse_mc(plain)
    path = tmp_path / "pool.json"
    path.write_text(json.dumps({"nonsense": [], "bluff": "text"}))
    monkeypatch.setenv("CONTENT_POOL_PATH", str(path))
    cs.reset_for_tests()
    have = cs.all_items("hot_take")[0]
    assert cs.add_runtime("hot_take", [have]) == 0 and "nonsense" in json.loads(path.read_text())
    assert cs.snapshot_for_tv(SimpleNamespace(content_history={"hot_take": []})) == {}
    assert "already exist" not in cs.generation_prompt("hot_take", 3, [])


def test_a_model_that_forgets_to_say_json():
    for parse in (llm_json.parse_items, travel_items._parse_items):
        assert parse('```\n[{"a": 1}]\n```') == parse('```json\n[{"a": 1}]\n```') == [{"a": 1}]


def test_where_things_are_kept_by_default(monkeypatch):
    for name in ("TTS_CACHE_PATH", "OPENTDB_TOKEN_PATH"):
        monkeypatch.delenv(name)
    data = Path(topic_gen.__file__).resolve().parents[1] / "data"
    assert voice._cache_dir().parent == topic_gen._opentdb_token_path().parent == data


def test_no_saved_topics_yet(monkeypatch, tmp_path):
    monkeypatch.setenv("TOPIC_CACHE_PATH", str(tmp_path / "none.json"))
    before = dict(topic_gen._CACHE)
    topic_gen._cache_load()
    assert topic_gen._CACHE == before


def test_a_topic_question_is_kept_once():
    item = {"question": "Who won?", "options": ["a", "b", "c", "d"], "correct_answer": 0}
    topic_gen._CACHE.pop("other-way", None)
    topic_gen._cache_add("other-way", "questions", [item, dict(item)])
    assert len(topic_gen._CACHE.pop("other-way")["questions"]) == 1


def test_a_deck_the_model_got_all_wrong(monkeypatch):
    monkeypatch.setattr(llm_json, "json_items", lambda prompt: ([{"nonsense": 1}], "ai"))
    kind = next(iter(ai_decks.KINDS)) if hasattr(ai_decks, "KINDS") else "trivia"
    assert ai_decks.generate(kind, "a topic nobody asked for") == ([], "ai")


CAPITAL = {"prompt": "What is the capital of France?", "answer": "Paris", "hint": "It has a tall iron tower.",
           "accepts": []}


def test_a_road_trip_item_needs_no_fact_and_is_never_told_twice(monkeypatch, tmp_path):
    assert travel_items.validate_item(CAPITAL)[0]
    monkeypatch.setattr(travel_items, "_pool_path", lambda: tmp_path / "pool.json")
    monkeypatch.setattr(travel_items, "_served_path", lambda: tmp_path / "served.json")
    travel_items._record_served("car", "quiz", [CAPITAL, CAPITAL])
    assert len(travel_items._served_answers("car", "quiz")) == 1
    travel_items._save(travel_items._pool_path(), {"quiz": [CAPITAL]})
    monkeypatch.setattr(travel_items, "generate", lambda *a: ([CAPITAL], "ai"))
    assert travel_items.get_items("quiz", 2, "van") == ([CAPITAL], "ai")          # it had only that one

    def broken(*a): raise travel_items.GenError("down")
    monkeypatch.setattr(travel_items, "generate", broken)
    assert travel_items.get_items("quiz", 2, "bus") == ([CAPITAL], "pool")


# ---- the browser games -----------------------------------------------------

def test_a_browser_that_already_has_an_id_keeps_it(built):           # noqa: F811
    browser = built[0].test_client()
    for path in ("/memory/create", "/tictactoe/create"):
        first = browser.post(path, json={}).get_json()["player_id"]
        assert browser.post(path, json={}).get_json()["player_id"] == first


def test_memory_with_a_player_missing_from_the_turn_order():
    from games.memory.game_logic import MemoryGame
    match = MemoryGame("ABCDEF")
    for pid in "abc":
        match.add_player(pid, pid)
    match.flipped_cards = [0, 1]
    match.matched_cards.update([0, 1]) if isinstance(match.matched_cards, set) else match.matched_cards.extend([0, 1])
    match.reset_flipped_cards()
    assert match.get_current_player_id() == "a"                 # a match keeps the turn
    match.player_order.remove("c")
    assert match.remove_player("c") and match.get_current_player_id() == "a"


def test_a_code_already_in_use_is_not_handed_out_twice(monkeypatch):
    from games.snake_ladder import socket_events as snakes
    codes = iter(["AAAAAA", "BBBBBB"])
    monkeypatch.setattr(snakes.random, "choices", lambda *a, **k: list(next(codes)))
    monkeypatch.setitem(snakes.snake_rooms, "AAAAAA", {})
    assert snakes.generate_room_code() == "BBBBBB"
