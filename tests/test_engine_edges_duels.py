"""Duels, co-op games and the shared engine code, at the moments a normal game
rarely reaches: the last coin, the empty table, the player who just left."""

import math
import random
import time

import pytest

from games.native_hub.engines import _bases, brain_battle, content_packs, host_lies
from games.native_hub.engines._matching import guess_matches
from games.native_hub.registry import ENGINES
from tests.test_native_engines import _NullBroadcaster, make
from utils.room_manager import RoomRegistry


def expire(engine):
    """Run the current clock out, then let the engine notice."""
    engine.deadline = time.time() - 1
    engine.tick(0.1)


def drop(engine, *pids):
    """Phones that vanished long enough ago that nobody waits for them."""
    for pid in pids:
        player = engine.room.player(pid)
        player.connected, player.disconnected_at = False, time.time() - 600


def leave(engine, pid):
    """They tapped Leave."""
    player = engine.room.player(pid)
    player.connected, player.left, player.disconnected_at = False, True, time.time()
    engine.on_player_leave(pid)


# ---- shared bases ----------------------------------------------------------

def test_a_game_with_no_clock_has_no_seconds_left():
    engine, _ = make("chess", players=2)
    engine.deadline = 0.0
    assert engine.seconds_left() == 0
    rounds, _ = make("bluff_it")
    rounds.deadline = 0.0
    assert rounds.seconds_left() == 0


def test_a_finished_round_game_ignores_its_clock():
    engine, _ = make("bluff_it")
    engine._finished, before = True, engine.phase
    expire(engine)
    assert engine.phase == before


def test_the_turn_wraps_when_the_table_shrank():
    engine, _ = make("chess", players=2)
    engine.turn_index = 9
    assert engine.current_player_id() == engine.order[0]


def test_passing_the_turn_at_an_empty_table_is_harmless():
    engine, _ = make("chess", players=2)
    engine.order = []
    engine.next_turn()
    assert engine.current_player_id() is None


def test_a_turn_nobody_takes_is_passed_on():
    engine, _ = make("carrom", players=2)
    first = engine.current_player_id()
    expire(engine)
    assert engine.current_player_id() != first


def test_time_running_out_before_anyone_scored_has_no_winner():
    engine, _ = make("ludo", players=2)
    engine.scores = {}
    engine.time_up()
    assert engine.is_over() and engine.winner is None


@pytest.mark.parametrize("scores, winner", [({"p0": 2, "p1": 1}, "p0"), ({"p0": 2, "p1": 2}, None),
                                            ({"p0": 0, "p1": 0}, None)])
def test_time_running_out_goes_to_whoever_is_alone_in_front(scores, winner):
    engine, _ = make("battleship", players=2)
    engine.scores = scores
    engine.time_up()
    assert engine.is_over() and engine.winner == winner


@pytest.mark.parametrize("guess, answer, right", [
    ("", "Sholay", False), ("???", "Sholay", False), ("Sholay", "", False),
    ("bahubali", "Baahubali", True), ("the lion king", "Lion King", True),
    ("ddlj", "Dilwale Dulhania Le Jayenge", True), ("up", "Us", False)])
def test_typed_guesses_are_forgiven_only_small_slips(guess, answer, right):
    assert guess_matches(guess, answer) is right


# ---- Defuse ----------------------------------------------------------------

ANSWER_VERBS = {"wires": ("cut", "index"), "button": ("button", "press"), "symbols": ("symbol", "index")}


def solve(engine):
    module = engine.current_module()
    verb, key = ANSWER_VERBS[module["type"]]
    engine.handle_action(engine.defuser, verb, {key: module["answer"]})


def test_solving_every_module_defuses_the_bomb():
    engine, roster = make("defuse", players=3)
    holders = []
    while not engine.is_over():
        holders.append(engine.defuser)
        solve(engine)
    assert engine.won and len(holders) == 6 and set(holders) == {p.id for p in roster}
    assert engine.current_module() is None
    assert engine.public_state()["module"] == {} and engine.private_state("p0")["manual"] == []
    assert {row["score"] for row in engine.results()} == {1000}
    engine.handle_action(engine.defuser, "cut", {"index": 0})
    assert engine.strikes == 0


def test_the_bomb_ignores_everyone_but_the_defuser_and_the_wrong_tool():
    engine, roster = make("defuse", players=3)
    module, reader = engine.current_module(), next(p.id for p in roster if p.id != engine.defuser)
    engine.handle_action(reader, "cut", {"index": module["answer"]})
    engine.handle_action(engine.defuser, "symbol", {"index": 0})      # it is a wires module
    assert engine.module_index == 0 and engine.strikes == 0
    engine.module_index = len(engine.modules)                          # all done, not yet announced
    engine.handle_action(engine.defuser, "cut", {"index": 0})
    assert engine.strikes == 0


def test_three_strikes_or_a_burnt_fuse_lose():
    engine, _ = make("defuse", players=2)
    for _ in range(3):
        engine.handle_action(engine.defuser, "cut", {"index": 99})
    assert engine.is_over() and not engine.won
    slow, _ = make("defuse", players=2)
    expire(slow)
    assert slow.is_over() and not slow.won
    assert {row["score"] for row in slow.results()} == {0}


def test_the_bomb_stays_put_when_the_room_is_empty():
    engine, _ = make("defuse", players=2)
    holder = engine.defuser
    drop(engine, "p0", "p1")
    engine.on_player_leave(holder)
    assert engine.defuser == holder


def test_a_defuser_who_leaves_hands_the_bomb_on():
    engine, _ = make("defuse", players=2)
    holder = engine.defuser
    leave(engine, holder)
    assert engine.defuser != holder


# ---- the knockout around the duels -----------------------------------------

def knockout(game="connect4", players=4):
    room = RoomRegistry().create(game)
    room.options = {"mode": "tournament"}
    roster = [room.add_player(f"p{i}", f"P{i}", f"s{i}") for i in range(players)]
    engine = ENGINES[game](room, _NullBroadcaster())
    engine.start(roster)
    return engine


@pytest.mark.parametrize("who", ["champion", "challenger"])
@pytest.mark.parametrize("phase", ["predict", "match", "result"])
def test_someone_who_left_a_knockout_is_never_drawn_again(who, phase):
    engine = knockout()
    if phase != "predict":
        expire(engine)
    if phase == "result":
        engine._finish_match(engine.challenger)
    gone = getattr(engine, who)
    leave(engine, gone)
    if phase == "match":
        assert engine.last["winnerID"] and engine.last["winnerID"] != gone     # walking out forfeits
    if phase != "predict":
        expire(engine)
    for _ in range(12):
        if engine.is_over():
            break
        assert gone not in (engine.champion, engine.challenger) or engine.phase == "result"
        if engine.phase == "match":
            engine._finish_match(engine.challenger)
        expire(engine)
    assert engine.is_over() and {r["playerID"] for r in engine.results()} == {"p0", "p1", "p2", "p3"}


def test_a_sleeping_phone_keeps_its_place_in_the_knockout():
    engine = knockout()
    champion = engine.champion
    drop(engine, champion)
    engine.on_player_leave(champion)
    assert engine.champion == champion and engine.phase == "predict"


def test_people_who_join_or_come_back_wait_for_a_match():
    engine = knockout(players=4)
    waiting = engine.queue[-1]
    engine.on_player_join(engine.room.player(waiting))                         # a reconnect: still one place
    assert engine.queue.count(waiting) == 1
    late = engine.room.add_player("late", "Late", "s9")
    engine.on_player_join(late)
    assert engine.queue[-1] == "late" and engine.scores["late"] == 0
    gone = engine.challenger
    leave(engine, gone)
    assert gone not in engine.queue
    engine.room.player(gone).left = False
    engine.on_player_join(engine.room.player(gone))
    assert engine.queue[-1] == gone


def test_a_drawn_match_keeps_the_champion_on():
    engine = knockout()
    champion, challenger = engine.champion, engine.challenger
    expire(engine)
    engine._finish_match(None)
    assert engine.champion == champion and engine.streak == 0 and engine.queue[-1] == challenger
    assert engine.last["draw"] and engine.last["winner"] == ""
    engine._finish_match(champion)
    assert engine.streak == 1


def test_nobody_is_drawn_against_themselves():
    engine = knockout(players=4)
    champion, challenger, waiting = engine.champion, engine.challenger, list(engine.queue)
    leave(engine, challenger)
    assert (engine.champion, engine.challenger) == (champion, waiting[0]) and engine.queue == waiting[1:]
    leave(engine, champion)
    assert (engine.champion, engine.challenger) == (waiting[0], waiting[1]) and engine.match_no == 1


@pytest.mark.parametrize("role", ["champion", "challenger"])
def test_the_knockout_ends_when_only_one_is_left(role):
    engine = knockout(players=3)
    leave(engine, engine.queue[0])
    leave(engine, getattr(engine, role))
    assert engine.is_over() and not engine.queue
    engine.tick(0.1)
    leave(engine, engine.champion)
    engine._next_challenger()
    assert engine.champion is None


def test_the_knockout_ends_when_time_is_up():
    timed = knockout()
    assert timed.time_left() is None and not timed.time_expired()
    timed.time_up()
    assert timed.is_over() and timed.public_state()["tournament"]["phase"] == "final"


def test_a_match_that_ends_on_its_clock_moves_the_knockout_on():
    engine = knockout()
    expire(engine)
    assert engine.phase == "match"
    engine.inner.finish(engine.challenger)
    engine.tick(0.1)
    assert engine.phase == "result" and engine.last["winnerID"]


def test_a_two_player_duel_uses_the_games_own_clock():
    engine, _ = make("battleship", players=2)
    engine.inner.time_limit, engine.inner.began_at = 60, time.time()
    assert engine.time_left() == 60 and not engine.time_expired()
    engine.time_up()
    assert engine.is_over()


def test_a_duel_not_yet_started_has_no_fields_of_its_own():
    engine = ENGINES["connect4"](RoomRegistry().create("connect4"), _NullBroadcaster())
    with pytest.raises(AttributeError):
        engine.order
    assert engine.public_state() == {} and engine.private_state("p0") == {} and engine.results() == []
    engine.tick(0.1)
    engine.handle_action("p0", "drop", {"column": 0})
    engine.on_player_leave("p0")
    engine.stop()
    assert not engine.is_over()


def test_a_match_only_sees_its_own_two_players():
    engine = knockout()
    expire(engine)
    room = engine.inner.room
    assert {p.id for p in room.players} == {engine.champion, engine.challenger}
    assert len(room.connected_players()) == len(room.present_players()) == 2
    assert room.player(engine.queue[0]) is None and room.code == engine.room.code


# ---- Battleship ------------------------------------------------------------

def test_a_knockout_battleship_is_smaller():
    engine = knockout("battleship")
    expire(engine)
    assert engine.public_state()["size"] == 6 and engine.public_state()["fleetSizes"] == [3, 2, 2]
    assert all(0 <= c < 36 for fleet in engine.inner.fleets.values() for ship in fleet for c in ship)


def test_a_shot_must_be_a_new_square_on_the_board():
    engine, _ = make("battleship", players=2)
    sea = next(c for c in range(64) if not any(c in ship for ship in engine.fleets["p1"]))
    for cell in (None, "3", -1, 64):
        engine.handle_action("p0", "fire", {"cell": cell})
    assert engine.shots["p0"] == {} and engine.is_my_turn("p0")
    engine.handle_action("p0", "fire", {"cell": sea})
    assert engine.shots["p0"] == {sea: "miss"} and engine.is_my_turn("p1")
    engine.turn_index = 0
    engine.handle_action("p0", "fire", {"cell": sea})                  # already fired there
    assert engine.is_my_turn("p0")


def test_sinking_the_whole_fleet_wins():
    engine, _ = make("battleship", players=2)
    for ship in engine.fleets["p1"]:
        for cell in ship:
            engine.handle_action("p0", "fire", {"cell": cell})
    assert engine.is_over() and engine.winner == "p0"
    assert [r["detail"] for r in engine.results()] == ["4/4 ships sunk", "0/4 ships sunk"]


def test_there_is_nobody_to_fire_at_alone():
    engine, _ = make("battleship", players=2)
    engine.order = ["p0"]
    engine.handle_action("p0", "fire", {"cell": 1})
    assert engine.shots["p0"] == {}
    assert engine.public_state()["boards"][0]["sunk"] == 0 and engine.private_state("p0")["incoming"] == []


# ---- Air Hockey ------------------------------------------------------------

def puck(engine, x, y, vx, vy):
    engine.serve_at, engine.px, engine.py, engine.vx, engine.vy = 0.0, x, y, vx, vy


def test_the_puck_waits_for_the_serve():
    engine, _ = make("air_hockey")
    before = (engine.px, engine.py)
    engine.tick(0.05)
    assert (engine.px, engine.py) == before


def test_the_puck_bounces_off_the_sides_and_the_paddles():
    engine, _ = make("air_hockey")
    puck(engine, 3.5, 80, -60, 0)
    engine.tick(0.05)
    assert engine.vx > 0 and engine.px == engine.PUCK_R
    puck(engine, 96.5, 80, 60, 0)
    engine.tick(0.05)
    assert engine.vx < 0 and engine.px == engine.W - engine.PUCK_R
    puck(engine, 50, 9.5, 0, -40)                    # the top paddle is in the middle
    engine.tick(0.05)
    assert engine.vy > 0
    puck(engine, 50, 150.5, 0, 40)
    engine.tick(0.05)
    assert engine.vy < 0
    assert math.hypot(engine.vx, engine.vy) <= engine.MAX_SPEED


def test_a_missed_puck_scores_and_seven_wins():
    engine, _ = make("air_hockey")
    engine.handle_action("p0", "paddle", {"x": 0})
    engine.handle_action("p1", "paddle", {"x": "left"})
    puck(engine, 90, 5, 0, -40)                      # past the paddle, not yet over the line
    engine.tick(0.05)
    assert engine.scores == {"p0": 0, "p1": 0}
    puck(engine, 90, 1, 0, -40)
    engine.tick(0.05)
    assert engine.scores == {"p0": 0, "p1": 1} and engine.serve_at > time.time()
    engine.handle_action("p1", "paddle", {"x": 0})
    puck(engine, 90, 155, 0, 40)
    engine.tick(0.05)
    assert engine.scores["p0"] == 0
    engine.room.remove_player("p0")                  # a goal still counts for a seat that has gone
    for _ in range(7):
        puck(engine, 90, 159, 0, 40)
        engine.tick(0.05)
    assert engine.is_over() and engine.scores["p0"] == 7
    engine.tick(0.05)
    assert engine.results()[0]["playerID"] == "p0"


def test_one_paddle_alone_has_no_goals():
    engine, _ = make("air_hockey")
    del engine.paddles["p1"]
    puck(engine, 90, -1, 0, -40)
    engine.tick(0.05)
    assert engine.scores == {"p0": 0, "p1": 0}


# ---- Heist Escape ----------------------------------------------------------

def test_the_team_can_walk_back_and_out():
    engine, _ = make("heist_escape")
    engine.walls = set()
    for step in ("up", "left", "sideways"):          # out of the maze: nothing happens
        engine.handle_action("p0", "move", {"direction": step})
    assert engine.pos == 0
    for step in ("right", "down", "left", "up"):
        engine.handle_action("p1", "move", {"direction": step})
    assert engine.trail == [0, 1, 8, 7, 0]
    for step in ("right",) * 6 + ("down",) * 6:
        engine.handle_action("p0", "move", {"direction": step})
    assert engine.won and engine.is_over() and engine.results()[0]["score"] > 200
    engine.handle_action("p0", "move", {"direction": "left"})
    assert engine.pos == engine.exit_cell


def test_a_wall_costs_ten_seconds_and_the_clock_ends_it():
    engine, _ = make("heist_escape")
    engine.walls, before = {(0, 1)}, engine.deadline
    engine.handle_action("p0", "move", {"direction": "right"})
    assert engine.pos == 0 and engine.deadline == before - 10
    expire(engine)
    assert engine.is_over() and not engine.won and {r["score"] for r in engine.results()} == {0}


# ---- Ludo ------------------------------------------------------------------

def test_the_last_token_home_wins():
    engine, _ = make("ludo", players=2)
    engine.tokens["p0"] = [105, 105, 105, 103]
    engine.rolled, engine.die = True, 2
    assert engine.private_state("p0")["legalDests"] == [{"token": 3, "dest": 105, "destAbs": None}]
    engine.handle_action("p0", "move", {"token": 0})                  # already home
    engine.handle_action("p0", "move", {"token": "3"})
    assert not engine.is_over()
    engine.handle_action("p0", "move", {"token": 3})
    assert engine.is_over() and engine.winner == "p0" and engine.results()[0]["detail"] == "4/4 home"


def test_a_token_rolls_off_the_track_into_its_home_run():
    engine, _ = make("ludo", players=2)
    engine.tokens["p0"] = [50, -1, -1, -1]
    engine.rolled, engine.die = True, 4
    assert engine._legal_destinations("p0") == [(0, 102)]
    engine.handle_action("p0", "move", {"token": 0})
    assert engine.tokens["p0"][0] == 102 and engine.is_my_turn("p1")


def test_an_idle_ludo_player_loses_the_die_they_rolled():
    engine, _ = make("ludo", players=2)
    engine.rolled, engine.die = True, 6
    expire(engine)
    assert engine.die == 0 and not engine.rolled and engine.is_my_turn("p1")


# ---- Carrom ----------------------------------------------------------------

def test_a_flick_needs_an_angle_and_a_power():
    engine, _ = make("carrom", players=2)
    for shot in ({}, {"angle": "left", "power": 1}, {"angle": 0.1, "power": None}):
        engine.handle_action("p0", "flick", shot)
    engine.handle_action("p0", "position", {"x": "middle"})
    engine.handle_action("p0", "blow", {})
    assert engine.shots_taken == 0 and engine.striker_x == 50.0


def test_pocketing_the_striker_costs_a_point_and_the_turn():
    engine, _ = make("carrom", players=2)
    engine.scores["p0"], engine.striker_x = 3, 85.0
    engine.handle_action("p0", "flick", {"angle": math.pi * 3 / 4, "power": 1.0})   # straight at the corner
    assert engine.last_shot["foul"] and engine.scores["p0"] == 2 and engine.is_my_turn("p1")


def test_reaching_the_target_wins_at_carrom():
    engine, _ = make("carrom", players=2)
    engine.scores["p0"] = 5
    engine.coins = [{"id": 1, "x": 10.0, "y": 10.0, "kind": "white", "potted": False}]
    engine.striker_x = 85.0
    engine.room.remove_player("p2")
    engine.coins[0].update(x=93.0, y=80.0)
    engine._travel = lambda *a: a[-1].append(engine.coins[0]) or False
    engine.handle_action("p0", "flick", {"angle": 0.1, "power": 0.5})
    assert engine.is_over() and engine.winner == "p0"


# ---- Teen Patti ------------------------------------------------------------

def cards(*pairs):
    return [{"rank": r, "suit": s} for r, s in pairs]


def test_teen_patti_ranks_every_kind_of_hand():
    engine, _ = make("teen_patti", players=2)
    hands = [cards((9, "a"), (9, "b"), (9, "c")), cards((14, "a"), (2, "a"), (3, "a")),
             cards((14, "a"), (2, "b"), (3, "c")), cards((14, "a"), (9, "a"), (3, "a")),
             cards((5, "a"), (5, "b"), (3, "a")), cards((14, "a"), (9, "b"), (3, "a"))]
    ranks = [engine._hand_rank(h) for h in hands]
    assert [r[0] for r in ranks] == [6, 5, 4, 3, 2, 1] and ranks == sorted(ranks, reverse=True)
    assert ranks[4] == (2, [5, 3])


def test_a_show_settles_the_hand_between_the_last_two():
    engine, _ = make("teen_patti", players=3)
    engine.turn_index = 0
    engine.handle_action("p0", "show", {})
    assert not engine.showdown                         # three are still in
    engine.handle_action("p0", "fold", {})
    engine.hands["p1"], engine.hands["p2"] = (cards((9, "a"), (9, "b"), (9, "c")),
                                              cards((14, "a"), (9, "b"), (3, "a")))
    engine.handle_action("p1", "show", {})
    assert engine.winner == "p1" and len(engine.showdown) == 2 and engine.pot == 0


def test_a_player_who_walks_out_folds_but_a_sleeping_phone_does_not():
    engine, _ = make("teen_patti", players=3)
    engine.on_player_leave("p2")
    assert "p2" not in engine.folded
    leave(engine, "p2")
    assert "p2" in engine.folded
    engine.on_player_leave("p2")                       # told twice
    leave(engine, "p1")
    assert engine.next_hand_at and engine.last_hand["winnerIDs"] == ["p0"]
    engine.next_hand_at = time.time() - 1
    engine.tick(0.1)                                   # one player left: nothing to deal
    assert engine.is_over() and engine.winner == "p0"
    engine.tick(0.1)


def test_nobody_is_dealt_in_when_the_table_is_empty():
    engine, _ = make("teen_patti", players=2)
    engine.chips = {"p0": 0, "p1": 40}
    engine._deal_hand()
    assert engine.is_over() and engine.winner == "p1"
    engine.chips = {"p0": 0, "p1": 0}
    engine._deal_hand()
    assert engine.winner is None


def test_a_hand_is_not_opened_by_someone_who_is_away():
    engine, _ = make("teen_patti", players=3)
    engine.hand_number = 0
    drop(engine, "p0")
    engine._deal_hand()
    assert engine.current_player_id() == "p1"


def test_a_folded_player_left_on_turn_can_only_pass():
    engine, _ = make("teen_patti", players=3)
    engine.turn_index, engine.folded = 0, {"p0"}
    engine.handle_action("p0", "call", {})
    assert engine.stakes["p0"] == engine.ANTE and engine.is_my_turn("p0")
    expire(engine)
    assert engine.is_my_turn("p1")


def test_an_idle_teen_patti_player_folds():
    engine, _ = make("teen_patti", players=3)
    engine.turn_index = 0
    expire(engine)
    assert "p0" in engine.folded and engine.is_my_turn("p1")


def test_a_showdown_with_nobody_left_goes_to_the_chip_leader():
    engine, _ = make("teen_patti", players=2)
    engine.folded, engine.chips = {"p0", "p1"}, {"p0": 300, "p1": 700}
    engine._showdown()
    assert engine.is_over() and engine.winner == "p1"


# ---- Blast Runners ---------------------------------------------------------

OPEN_ROOM = ["#######", "#.....#", "#.....#", "#.....#", "#######"]


def blast_room(players=2, tiles=OPEN_ROOM):
    engine, roster = make("blast_runners", players=players)
    engine.tiles = [list(r) for r in tiles]
    engine.height, engine.width = len(tiles), len(tiles[0])
    engine.enemies, engine.projectiles, engine.gems = {}, [], set()
    engine.spawn_pos, engine.exit_pos = (1, 1), (5, 3)
    for state in engine.players.values():
        state.update(col=1, row=1, invuln_until=0.0)
    return engine, roster


def test_a_late_runner_spawns_once():
    engine, _ = blast_room()
    late = engine.room.add_player("late", "Late", "s9")
    engine.on_player_join(late)
    engine.players["late"]["col"] = 3
    engine.on_player_join(late)
    assert engine.players["late"]["col"] == 3


def test_a_blast_off_the_edge_or_between_levels_does_nothing():
    engine, _ = blast_room(tiles=["...", "...", "..."])
    engine.players["p0"].update(col=0, row=0, facing="left")
    engine.handle_action("p0", "blast", {})
    assert engine.last_blast_fx is None
    engine.phase = "levelComplete"
    engine.handle_action("p0", "move", {"direction": "down"})
    assert engine.players["p0"]["row"] == 0
    engine._finished, engine.phase = True, "playing"
    engine.tick(5)
    assert engine._enemy_accum == 0


def test_a_hit_is_only_taken_by_a_live_runner_in_play():
    engine, _ = blast_room()
    engine.enemies = {"e": {"type": "turret", "col": 1, "row": 1, "next_fire_at": time.time() + 99}}
    engine._apply_hit_if_colliding("nobody")
    lives = engine.lives_current
    engine._apply_hit_if_colliding("p0")
    engine._apply_hit_if_colliding("p0")               # already down
    assert engine.lives_current == lives - 1
    engine._fire_turrets(time.time())
    assert engine.projectiles == []                    # not due yet


def test_a_level_is_not_won_by_an_empty_room():
    engine, _ = blast_room()
    engine.exit_unlocked = True
    drop(engine, "p0", "p1")
    engine._check_win()
    assert engine.phase == "playing"


def test_a_chaser_takes_the_longer_way_first_and_slides_along_walls():
    engine, _ = blast_room(players=1)
    runner, chaser = engine.players["p0"], {"type": "chaser", "col": 5, "row": 1}

    def step(player, enemy):
        runner.update(col=player[0], row=player[1])
        chaser.update(col=enemy[0], row=enemy[1])
        engine._step_chaser(chaser)
        return chaser["col"], chaser["row"]

    assert step((1, 1), (5, 2)) == (4, 2)              # further across: goes left
    assert step((5, 3), (4, 1)) == (4, 2)              # further down: goes down
    engine.tiles[2][4] = "#"
    assert step((1, 1), (5, 2)) == (5, 1)              # left is blocked: goes up
    assert step((5, 3), (4, 1)) == (5, 1)              # down is blocked: goes right
    assert step((3, 1), (3, 1)) == (3, 1)              # on top of the runner: stays
    runner["alive"] = False
    assert step((1, 1), (5, 1)) == (5, 1)              # nobody to chase


def test_a_chaser_picks_the_nearest_runner():
    engine, _ = blast_room(players=2)
    engine.players["p0"].update(col=1, row=1)
    engine.players["p1"].update(col=4, row=1)
    assert engine._nearest_player(5, 1) == (4, 1)


# ---- Brain Battle ----------------------------------------------------------

def test_brain_scores_live_in_the_data_folder_unless_told_otherwise(monkeypatch):
    monkeypatch.delenv("BRAIN_SCORES_PATH", raising=False)
    assert brain_battle._scores_path().parts[-2:] == ("data", "brain_scores.json")


def test_a_memory_chain_always_has_four_options():
    class Rigged(random.Random):
        """Draws the same near miss every time."""
        def randrange(self, *a): return 0 if len(a) == 1 else super().randrange(*a)
        def choice(self, seq): return seq[0]

    answer, options = brain_battle.memory_options(Rigged(3), [1, 1, 1, 1], False)
    assert answer == "1 1 1 1" and answer in options and len(set(options)) == 4


@pytest.mark.parametrize("broken", ["raises", "answer missing"])
def test_a_broken_puzzle_is_replaced(monkeypatch, broken):
    engine, _ = make("brain_battle")
    real = brain_battle.bp.make

    def maker(kind, level, rng, room=None):
        puzzle = real("sequence", level, rng, None)
        if room is None:
            return puzzle
        if broken == "raises":
            raise RuntimeError("no such puzzle")
        return {**puzzle, "answer": "not on the list"}

    monkeypatch.setattr(brain_battle.bp, "make", maker)
    engine.start_round()
    assert engine.puzzle["kind"] == "sequence" and str(engine.puzzle["answer"]) in engine.puzzle["options"]


def test_personal_bests_are_written_once_and_never_for_bots(monkeypatch, tmp_path):
    monkeypatch.setenv("BRAIN_SCORES_PATH", str(tmp_path / "scores.json"))
    engine, _ = make("brain_battle", players=3)
    engine.level_points = {"p0": [4, 4], "p1": [4, 4], "gone": [4, 4]}
    engine.scores["gone"] = 10
    engine.room.player("p1").is_bot = True
    engine._finalize()
    first = engine.final
    engine._finalize()
    assert engine.final is first and list(brain_battle.load_brain_scores()) == ["p0"]


# ---- small ones ------------------------------------------------------------

def test_questions_are_remembered_in_a_room_that_had_no_history():
    room = RoomRegistry().create("trivia")
    room.question_history = None
    content_packs.record_questions(room, "classic", "trivia", [("Science", "Why?", ["a", "b", "c", "d"], 0)])
    assert list(room.question_history) == [("classic", "trivia")]


def host_lies_game():
    room = RoomRegistry().create("trivia")
    roster = [room.add_player(f"p{i}", f"P{i}", f"s{i}") for i in range(3)]
    engine = host_lies.HostLiesEngine(room, _NullBroadcaster())
    engine.start(roster)
    return engine


def test_the_lying_host_says_nothing_with_nothing_to_reveal():
    engine = host_lies_game()
    said = engine.speech["seq"]
    engine._reveal_speech()
    assert engine.speech["seq"] == said


def test_a_vote_leaves_with_its_player():
    engine = host_lies_game()
    engine.enter_phase("vote")
    engine.handle_action("p1", "vote", {"side": "liar"})
    leave(engine, "p1")
    assert engine.votes == {}


# ---- Last Tap --------------------------------------------------------------

def last_tap(kind, players=3):
    engine, _ = make("last_tap", players=players)
    engine.kind = kind
    engine._go(time.time())
    return engine


def test_a_second_tap_after_scoring_changes_nothing():
    engine = last_tap("reaction")
    engine.handle_action("p0", "tap", {})
    first = engine.score_value["p0"]
    engine.handle_action("p0", "tap", {})
    assert engine.score_value["p0"] == first


def test_a_number_already_cleared_is_not_a_mistake():
    engine = last_tap("numbers")
    one = next(i for i, t in enumerate(engine.tiles["p0"]) if t["n"] == 1)
    engine.handle_action("p0", "tap", {"tile": one})
    engine.handle_action("p0", "tap", {"tile": one})
    assert engine.mistakes["p0"] == 0 and engine.next_number["p0"] == 2


@pytest.mark.parametrize("kind, label", [("reaction", "no tap"), ("colour", "no tap"),
                                         ("grey", "8 colours left"), ("numbers", "stuck on 1")])
def test_running_out_of_time_says_what_was_left(kind, label):
    engine = last_tap(kind)
    engine.go_shown_at = time.time() - 60
    engine.tick(0.1)
    assert engine.phase == "reveal" and set(engine.detail.values()) == {label}


def test_the_last_one_standing_is_crowned_even_if_they_have_gone():
    engine = last_tap("reaction", players=2)
    engine.alive = []
    engine._crown_winner()
    engine.alive = ["ghost"]
    engine._crown_winner()
    assert all(p.score == 0 for p in engine.room.players)
    engine._finished = True
    engine.tick(0.1)
    late = engine.room.add_player("late", "Late", "s9")          # walked in, never played
    rows = {r["playerID"]: r for r in engine.results()}
    assert "detail" not in rows[late.id]


def test_seats_that_have_gone_score_no_round_points():
    engine = last_tap("pump")
    engine.taps = {"p0": 9, "p1": 5, "p2": 0}
    engine.room.remove_player("p0")
    engine._resolve()
    assert engine.lost_life_this_round == ["p2"] and engine.room.player("p1").score == 1


def test_the_bases_are_still_abstract():
    with pytest.raises(TypeError):
        _bases.RoundBasedEngine(None, None)
