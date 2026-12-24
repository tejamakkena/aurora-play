"""The everyone-at-once games, the solo games and the car games at their edges:
the blank answer, the full board, the singer whose rivals went home."""

import random
import time

import pytest

from games import content_service as cs
from games.native_hub.engines import party, solo, spoken
from tests.test_engine_edges_duels import drop, expire, leave
from tests.test_native_engines import make


# ---- Bluff It --------------------------------------------------------------

@pytest.mark.parametrize("a, b, close", [
    ("idli", "idli", True), ("idli", "idly", True), ("idlis", "idli", True), ("cat", "cats", True),
    ("abcd", "abxy", False), ("abc", "abcde", False), ("dosa", "vada", False)])
def test_one_slip_of_the_thumb_is_forgiven(a, b, close):
    assert party._within_one_edit(a, b) is close


def bluff(lies):
    engine, _ = make("bluff_it", players=len(lies))
    for i, lie in enumerate(lies):
        engine.handle_action(f"p{i}", "submit_lie", {"text": lie})
    expire(engine)
    assert engine.phase == "pick"
    return engine


def option(engine, text):
    return next(i for i, o in enumerate(engine.options) if o["text"] == text)


def test_a_shared_lie_is_one_answer_and_pays_both_authors():
    engine = bluff(["Blue whale", "  ", "blue  WHALE", "Zebra", "Yak", "Ox"])
    assert len(engine.options) == 5 and not any(o["ownerID"] == engine.HOUSE for o in engine.options)
    lie = option(engine, "Blue whale")
    engine.handle_action("p0", "pick", {"index": lie})           # not your own
    engine.handle_action("p1", "pick", {"index": 99})
    engine.handle_action("p1", "pick", {"index": lie})
    engine.handle_action("p3", "pick", {"index": option(engine, engine.truth)})
    expire(engine)
    assert engine.scores == {"p0": 500, "p1": 0, "p2": 500, "p3": 1000, "p4": 0, "p5": 0}
    owners = {o["ownerName"] for o in engine.public_state()["optionOwners"]}
    assert {"P0 and P2", "TRUTH", "P3"} <= owners


def test_the_house_fills_in_when_nobody_lies_well():
    engine = bluff(["", "", ""])
    assert len(engine.options) == engine.MIN_OPTIONS
    expire(engine)
    assert "The house" in {o["ownerName"] for o in engine.public_state()["optionOwners"]}


# ---- Herd ------------------------------------------------------------------

def test_a_herd_needs_at_least_two():
    engine, _ = make("herd")
    expire(engine)                                              # nobody answered
    assert engine.phase == "reveal" and engine.clusters == []
    expire(engine)
    for pid, text in zip(("p0", "p1", "p2"), ("Idli", "idly", "Dosa")):
        engine.handle_action(pid, "answer", {"text": text})
    engine.handle_action("p3", "answer", {"text": "   "})
    expire(engine)
    assert engine.scores == {"p0": 250, "p1": 250, "p2": 0, "p3": 0}


# ---- Emoji Movie -----------------------------------------------------------

def test_a_good_clue_pays_the_guesser_and_the_author():
    engine, _ = make("emoji_movie", players=3)
    engine.assignments = {"p0": "Titanic", "p1": "Frozen", "p2": "Jaws"}
    for pid in ("p0", "p1"):
        engine.handle_action(pid, "submit_emoji", {"emoji": "ship"})
    engine.handle_action("p2", "submit_emoji", {"emoji": " "})
    expire(engine)
    mine = next(i for i, e in enumerate(engine.entries) if e["ownerID"] == "p0")
    engine.handle_action("p0", "guess", {"index": mine, "text": "Titanic"})
    engine.handle_action("p1", "guess", {"index": 7, "text": "Titanic"})
    engine.handle_action("p1", "guess", {"index": mine, "text": "titanic"})
    engine.handle_action("p2", "guess", {"index": mine, "text": "Jaws"})
    expire(engine)
    assert engine.scores == {"p0": 200, "p1": 300, "p2": 0}


# ---- Most Likely To --------------------------------------------------------

def test_a_vote_for_someone_not_in_this_game_counts_for_nobody():
    engine, _ = make("most_likely_to", players=3)
    engine.room.add_player("late", "Late", "s9")                # in the room, not in the game yet
    engine.handle_action("ghost", "vote", {"targetID": "p0"})
    engine.handle_action("p0", "vote", {"targetID": "p0"})
    engine.handle_action("p0", "vote", {"targetID": "ghost"})
    engine.handle_action("p1", "vote", {"targetID": "late"})
    assert engine.votes == {"p1": "late"}
    expire(engine)
    assert engine.round_results == [] and set(engine.scores.values()) == {0}


# ---- Never Have I Ever -----------------------------------------------------

@pytest.mark.parametrize("have, says", [
    (0, "Nobody"), (1, "P0 stands alone"), (2, "2 brave souls"), (3, "Most of you"), (5, "Everyone has")])
def test_the_verdict_fits_the_number_of_confessions(have, says):
    engine, _ = make("never_have_i_ever", players=5)
    engine.enter_phase("answer")
    for i in range(5):
        engine.handle_action(f"p{i}", "answer", {"choice": "maybe"})
        engine.handle_action(f"p{i}", "answer", {"choice": "have" if i < have else "never"})
        engine.handle_action(f"p{i}", "answer", {"choice": "never"})
    engine.tick(0.1)
    state = engine.public_state()
    assert state["verdict"].startswith(says) and state["haveCount"] == have and state["neverCount"] == 5 - have


# ---- Neon Snake ------------------------------------------------------------

def snake(players=1):
    engine, _ = make("neon_snake", players=players)
    return engine


def test_a_snake_ignores_nonsense_and_grows_on_food():
    engine = snake()
    me = engine.snakes["p0"]
    for direction in ("left", "sideways", None):                # left is straight back into its neck
        engine.handle_action("p0", "turn", {"direction": direction})
    engine.handle_action("p0", "jump", {"direction": "up"})
    engine.handle_action("nobody", "turn", {"direction": "up"})
    assert me["pending"] == (1, 0)
    engine.food = (4, 10)
    engine.tick(0.1)
    assert me["score"] == 10 and len(me["body"]) == 2 and engine.food not in me["body"]
    engine.handle_action("p0", "turn", {"direction": "up"})
    for _ in range(20):
        engine.tick(0.1)
    assert engine.is_over() and engine.room.player("p0").score == 10
    ticks = engine.ticks
    engine.tick(0.1)
    assert engine.ticks == ticks


def test_a_snake_that_fills_the_board_still_has_somewhere_for_food():
    engine = snake()
    engine.snakes["p0"]["body"] = [(x, y) for x in range(engine.W) for y in range(engine.H)]
    engine._place_food()
    assert engine.food == (0, 0)


# ---- 2048 ------------------------------------------------------------------

FULL = [2, 4, 2, 4, 4, 2, 4, 2, 2, 4, 2, 4, 4, 2, 4, 2]


def test_2048_ends_when_nothing_can_move():
    engine, _ = make("twenty48", players=1)
    engine.handle_action("p0", "swipe", {"direction": "diagonal"})
    engine.handle_action("nobody", "swipe", {"direction": "left"})
    engine.boards["p0"][:] = [0, 2, 4, 2] + FULL[4:]             # one gap: the new tile fills it
    engine.tile_ids["p0"][:] = [0] + list(range(1, 16))
    random.seed(1)
    engine.handle_action("p0", "swipe", {"direction": "left"})
    board = engine.boards["p0"]
    assert board[:3] == [2, 4, 2] and 0 not in board
    engine.boards["p0"][:] = list(FULL)
    engine.handle_action("p0", "swipe", {"direction": "up"})
    assert engine.boards["p0"] == FULL and engine._has_move(FULL) is False


def nearly_stuck(engine, pid):
    engine.boards[pid][:] = [0, 8, 16, 32] + [64, 128, 256, 512] + [8, 16, 32, 64] + [128, 256, 512, 1024]
    engine.tile_ids[pid][:] = [0] + list(range(1, 16))
    engine.handle_action(pid, "swipe", {"direction": "left"})
    assert pid in engine.done


def test_a_player_who_left_does_not_hold_2048_open():
    engine, _ = make("twenty48", players=2)
    nearly_stuck(engine, "p0")
    engine.handle_action("p0", "swipe", {"direction": "left"})
    assert not engine.is_over()
    leave(engine, "p1")
    assert engine.is_over()
    alone, _ = make("twenty48", players=1)
    drop(alone, "p0")
    assert not alone.is_over()


@pytest.mark.parametrize("board, moves", [
    ([2, 4, 8, 16] * 3 + [4, 8, 16, 16], True), ([2, 4, 8, 16, 2, 8, 4, 2, 16, 2, 8, 4, 4, 8, 2, 16], True), (FULL, False)])
def test_a_full_board_may_still_have_a_move(board, moves):
    engine, _ = make("twenty48", players=1)
    assert engine._has_move(board) is moves


# ---- Brick Breaker ---------------------------------------------------------

def bricks():
    engine, _ = make("brick_breaker", players=1)
    engine.serving = False
    return engine


def shoot(engine, x, y, vx, vy):
    engine.bx, engine.by, engine.vx, engine.vy = x, y, vx, vy
    engine.tick(0.05)


def test_the_ball_bounces_off_every_wall():
    engine = bricks()
    engine.bricks = [dict(engine.bricks[0], alive=True, y=-50)]
    shoot(engine, 1.2, 40, -30, 0)
    assert engine.vx == 30
    shoot(engine, 98.8, 40, 30, 0)
    assert engine.vx == -30
    shoot(engine, 50, 1.2, 0, -30)
    assert engine.vy == 30
    engine.handle_action("p0", "paddle", {"x": "left"})
    engine.handle_action("p0", "paddle", {"x": True})
    assert engine.paddle == 50
    engine.handle_action("p0", "paddle", {"x": -500})
    assert engine.paddle == engine.PADDLE_W / 2


def test_a_brick_hit_on_its_side_sends_the_ball_sideways():
    engine = bricks()
    brick = engine.bricks[0]
    engine.bricks[1]["alive"] = False                           # its neighbour would be next
    shoot(engine, brick["x"] + brick["w"] + 1.5, brick["y"] + 1.5, -30, 0)
    assert not brick["alive"] and engine.vx > 0 and engine.score == 50


def test_three_lost_balls_end_it():
    engine = bricks()
    for lives in (2, 1, 0):
        engine.serving = False
        shoot(engine, 90, 70, 0, 30)
        assert engine.lives == lives and engine.serving is (lives > 0)
    assert engine.is_over() and not engine.won
    engine.tick(0.1)


def test_the_last_brick_wins():
    engine = bricks()
    for brick in engine.bricks[1:]:
        brick["alive"] = False
    shoot(engine, engine.bricks[0]["x"] + 3, 11, 0, 30)
    assert engine.won and engine.is_over() and engine.score == 250


# ---- Simon Says ------------------------------------------------------------

def simon(players=2):
    engine, _ = make("simon_says", players=players)
    return engine


def repeat(engine, pid):
    engine.handle_action(pid, "pad", {"pad": engine.sequence[0]})
    engine.phase_until = time.time() - 1
    engine.tick(0.1)
    assert engine.phase == "input"
    for pad in list(engine.sequence):
        engine.handle_action(pid, "pad", {"pad": pad})


def test_simon_passes_the_remote_until_someone_slips():
    engine = simon()
    repeat(engine, "p0")
    assert engine.round == 2 and engine.current_player() == "p1" and engine.room.player("p0").score == 10
    engine.phase = "input"
    engine.handle_action("p0", "pad", {"pad": "up"})
    engine.handle_action("p1", "wave", {})
    engine.handle_action("p1", "pad", {"pad": "middle"})
    wrong = next(p for p in engine.PADS if p != engine.sequence[0])
    engine.handle_action("p1", "pad", {"pad": wrong})
    assert engine.last_wrong == "p1" and engine.order == ["p0"] and engine.round == 1
    repeat(engine, "p0")
    engine.phase = "input"
    engine.handle_action("p0", "pad", {"pad": next(p for p in engine.PADS if p != engine.sequence[0])})
    assert engine.is_over()
    assert [(r["playerID"], r.get("detail")) for r in engine.results()] == [("p0", "Longest sequence 1"), ("p1", None)]
    engine.tick(0.1)


# ---- Atlas -----------------------------------------------------------------

def atlas(players=3):
    engine, _ = make("atlas", players=players)
    return engine


def test_a_letter_or_a_place_has_to_be_text():
    assert spoken._letter(5) is None and spoken._letter("ab") is None and spoken._letter(" d ") == "D"
    assert spoken._clean_place(7) == "" and spoken._clean_place("  New   Delhi ") == "New Delhi"


def test_a_table_with_nobody_at_it_is_over_at_once():
    engine = atlas()
    engine.start([])
    assert engine.is_over() and engine.winner is None and engine._next_speaker() is None
    engine._finished = False
    engine._next_turn()
    assert engine.is_over()


def test_a_dropped_phone_keeps_its_seat_but_a_leaver_does_not_win():
    engine = atlas()
    speaker, other, gone = engine.speaker, engine.order[1], engine.order[2]
    drop(engine, gone)
    engine.on_player_leave(gone)
    assert not engine.is_over()
    leave(engine, gone)
    engine.lives[speaker] = 1
    engine._strike("out")                                       # the speaker is knocked out
    expire(engine)
    assert engine.is_over() and engine.winner == other


def test_the_last_one_in_the_room_wins_whoever_was_speaking():
    engine = atlas()
    for pid in engine.order[1:]:
        engine.room.player(pid).left = True                     # gone before anyone told the game
    engine.tick(0.1)
    assert engine.is_over() and engine.winner == engine.order[0]
    engine.on_player_leave(engine.order[0])
    engine.handle_action(engine.order[0], "said", {})
    engine.tick(0.1)


def test_a_speaker_with_no_judges_can_still_pass_the_turn():
    engine = atlas(players=2)
    speaker, other = engine.order
    drop(engine, other)
    assert engine.votes_needed() == 0
    engine._check_votes()
    engine.handle_action(speaker, "judge", {"verdict": "valid"})
    assert engine.phase == "say"
    engine.handle_action(speaker, "said", None)
    assert engine.phase == "letter"
    engine.handle_action(speaker, "pick_letter", {"letter": "??"})
    engine.handle_action(speaker, "pick_letter", {"letter": "Q"})
    assert engine.skipped["from"] == "Q" and engine.speaker == speaker


def test_the_screen_knows_how_long_each_part_lasts():
    engine = atlas()
    lasts = {}
    for phase in ("say", "letter", "verdict", "over"):
        engine.phase = phase
        lasts[phase] = engine.phase_seconds()
        assert engine.private_state(engine.speaker)["role"] == {"say": "speak", "letter": "pick"}.get(phase, "wait")
    assert lasts == {"say": engine.turn_seconds, "letter": 12, "verdict": 3, "over": 0}


# ---- Antakshari ------------------------------------------------------------

def sing(players=4):
    engine, _ = make("antakshari", players=players)
    expire(engine)
    assert engine.phase == "sing"
    return engine


def test_the_judges_call_it_and_the_singers_pick_the_letter():
    engine = sing()
    singer, judge = engine._members(0)[0], engine._members(1)[0]
    late = engine.room.add_player("late", "Late", "s9")
    engine.handle_action(late.id, "judge", {"verdict": "sang"})
    engine.handle_action(singer, "judge", {"verdict": "sang"})
    engine.handle_action(judge, "judge", {"verdict": "lovely"})
    engine.handle_action(judge, "hint", {})
    assert engine.phase == "sing" and engine.scores == [0, 0]
    engine.handle_action(judge, "judge", {"verdict": "sang"})
    assert engine.phase == "letter" and engine.scores == [2, 0]
    engine.handle_action(judge, "pick_letter", {"letter": "A"})
    engine.handle_action(singer, "pick_letter", {"letter": "7"})
    assert engine.private_state(singer)["role"] == "pick" and engine.private_state(late.id)["role"] == "wait"
    engine.handle_action(singer, "pick_letter", {"letter": "A"})
    assert engine.letter == "A" and engine.singing == 1


def test_antakshari_stops_at_the_target():
    engine = sing()
    engine.scores = [14, 0]
    engine.handle_action(engine._members(1)[0], "judge", {"verdict": "sang"})
    expire(engine)
    assert engine.is_over() and engine.winner_team == 0
    engine.handle_action("p0", "judge", {"verdict": "sang"})
    engine.tick(0.1)
    assert engine.scores == [16, 0]


def test_a_letter_nobody_picks_is_replaced():
    engine = sing()
    engine.handle_action(engine._members(1)[0], "judge", {"verdict": "sang"})
    expire(engine)
    assert engine.skipped["reason"] == "timeout" and engine.phase == "beat"


# ---- Story Chain -----------------------------------------------------------

def story(players=2):
    engine, _ = make("story_chain", players=players)
    return engine


def add(engine, pid, text="Once upon a time."):
    engine.handle_action(pid, "add_sentence", {"sentence": text})


def test_a_story_is_told_in_turn_and_voted_on():
    engine = story()
    add(engine, "p1")
    add(engine, "p0", "  ")
    add(engine, "p0", "x" * 301)
    engine.handle_action("p0", "vote", {"targetID": "p1"})
    engine.handle_action("p0", "reveal", {})
    assert engine.story == [] and engine.votes == {} and engine.phase == "adding"
    for pid in ("p0", "p1", "p0", "p1"):
        add(engine, pid)
    assert engine.phase == "vote" and engine.seconds_left() == 0
    add(engine, "p0")
    engine.tick(0.1)
    for voter, target in (("ghost", "p0"), ("p0", "p0"), ("p0", "ghost"), ("p0", "p1"), ("p1", "p0")):
        engine.handle_action(voter, "vote", {"targetID": target})
    assert engine.votes == {"p0": "p1", "p1": "p0"} and len(engine.story) == 4
    engine.handle_action("p1", "reveal", {})                    # everyone has voted: anyone may reveal
    assert engine.is_over() and engine.scores == {"p0": 450, "p1": 450}
    add(engine, "p0")


def test_a_story_waits_for_someone_to_come_back():
    engine = story(players=3)
    drop(engine, "p0", "p1", "p2")
    assert engine.current_player_id() is None and not engine.is_my_turn("p0")
    engine._advance_turn()
    assert engine.phase == "adding"


def test_a_lone_traveller_plays_until_their_lives_run_out():
    engine, roster = make("atlas")
    engine.start(roster[:1])
    assert engine._next_speaker() == "p0" and not engine._should_end()
    leave(engine, "p0")
    assert engine._should_end()
