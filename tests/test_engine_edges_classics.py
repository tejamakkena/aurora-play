"""The classic board, card and party games at their edges: the last tile, the
broke player, the thief who got away and went home."""

import time

import pytest

from games.native_hub import options
from games.native_hub.engines import legacy_cards, legacy_new
from games.native_hub.engines.legacy_boards import BLACK_PIECES, WHITE_PIECES
from tests.test_engine_edges_duels import drop, expire, leave
from tests.test_native_engines import make


# ---- Connect 4 -------------------------------------------------------------

def test_four_in_a_row_is_found_anywhere_on_the_board():
    engine = make("connect4", players=2)[0].inner
    assert engine._line_through(0, 0) == [] and engine._check_winner() == (None, [])
    for col in range(1, 5):
        engine.grid[5][col] = "red"
    assert engine._check_winner() == ("red", [(5, 1), (5, 2), (5, 3), (5, 4)])


def test_a_seat_that_vanished_is_hopped_over():
    engine = make("connect4", players=3)[0].inner
    drop(engine, "p0", "p1")
    assert engine.current_player_id() == "p2"
    drop(engine, "p2")
    assert engine.current_player_id() is None


# ---- Memory ----------------------------------------------------------------

def pairs(engine):
    where = {}
    for i, symbol in enumerate(engine.cards):
        where.setdefault(symbol, []).append(i)
    return list(where.values())


def flip(engine, pid, *cards):
    for card in cards:
        engine.handle_action(pid, "flip", {"index": card})


def test_only_a_hidden_card_can_be_flipped():
    engine, _ = make("memory", players=2)
    first, second = pairs(engine)[:2]
    flip(engine, "p0", None, -1, 99, first[0], first[0])
    assert engine.flipped == [first[0]]
    flip(engine, "p0", first[1], first[0])
    assert engine.matched == set(first) and engine.flipped == [] and engine.is_my_turn("p0")
    engine.flipped = list(second)                      # two up, not yet turned back
    flip(engine, "p0", next(i for i in range(16) if i not in first + second))
    assert engine.flipped == second


def test_finding_the_last_pair_ends_memory():
    engine, _ = make("memory", players=2)
    for pair in pairs(engine):
        flip(engine, "p0", *pair)
    assert engine.is_over() and engine.results()[0] == {"playerID": "p0", "name": "P0", "score": 8, "rank": 1}


def test_an_idle_player_loses_their_open_card():
    engine, _ = make("memory", players=2)
    flip(engine, "p0", 0)
    expire(engine)
    assert engine.flipped == [] and engine.is_my_turn("p1")


def test_running_out_of_time_on_a_mismatch_does_not_skip_the_next_player():
    engine, _ = make("memory", players=2)
    first, second = pairs(engine)[:2]
    flip(engine, "p0", first[0], second[0])
    expire(engine)                                     # the turn clock ends while the pair is showing
    assert engine.flipped == [first[0], second[0]]
    engine.hide_at = time.time() - 1
    engine.tick(0.1)
    assert engine.is_my_turn("p1") and not engine.flipped
    flip(engine, "p1", first[0])
    assert engine.flipped == [first[0]]


def test_leaving_on_a_mismatch_clears_the_table():
    engine, _ = make("memory", players=3)
    first, second = pairs(engine)[:2]
    flip(engine, "p0", first[0], second[0])
    engine.on_player_leave("p0")
    assert engine.flipped == [] and not engine.hide_at and engine.is_my_turn("p1")


# ---- Chess -----------------------------------------------------------------

def empty_board(engine, **pieces):
    """``a1="K"``-style placement is overkill here: keys are ``r<row>c<col>``."""
    engine.board = [["" for _ in range(8)] for _ in range(8)]
    for square, (colour, kind) in pieces.items():
        table = WHITE_PIECES if colour == "white" else BLACK_PIECES
        engine.board[int(square[1])][int(square[3])] = table[kind]


def test_a_square_has_to_exist_and_be_yours():
    engine, _ = make("chess", players=2)
    engine.handle_action("p0", "select", {"row": 9, "col": 0})
    engine.handle_action("p0", "select", {"row": 4, "col": 4})
    assert engine.selected == {}
    for frm, to in (([6, "a"], [5, 0]), ([6, 0], [9, 0]), ([4, 4], [3, 4]), ([6, 0], [3, 0])):
        engine.handle_action("p0", "move", {"from": frm, "to": to})
    assert engine.is_my_turn("p0") and engine._valid_moves(4, 4) == []


def test_a_pawn_takes_diagonally_and_a_threatened_king_is_in_check():
    engine, _ = make("chess", players=2)
    empty_board(engine, r3c3=("white", "P"), r2c4=("black", "K"), r7c0=("white", "K"))
    assert (2, 4) in engine._valid_moves(3, 3) and engine._king_attacked("black")
    assert not engine._king_attacked("white")
    engine.handle_action("p0", "move", {"from": [3, 3], "to": [2, 4]})
    assert engine.is_over() and engine.winner == "p0" and not engine._king_attacked("black")
    assert [r["detail"] for r in engine.results()] == ["Won with white", "Black"]


def test_a_player_with_nothing_to_move_is_a_draw():
    engine, _ = make("chess", players=2)
    empty_board(engine, r5c0=("white", "P"), r3c0=("black", "P"))
    engine.handle_action("p0", "move", {"from": [5, 0], "to": [4, 0]})
    assert engine.draw and engine.is_over() and engine.winner is None
    assert {(r["rank"], r["detail"]) for r in engine.results()} == {(1, "Stalemate (white)"), (1, "Stalemate (black)")}


def test_an_onlooker_has_no_colour_in_the_results():
    engine, _ = make("chess", players=2)
    engine.piece_color.pop("p1")
    assert "detail" not in next(r for r in engine.results() if r["playerID"] == "p1")


# ---- Pong ------------------------------------------------------------------

def ball(engine, x, y, vx, vy):
    engine.serve_at, engine.bx, engine.by, engine.vx, engine.vy = 0.0, x, y, vx, vy


def test_pong_bounces_off_walls_and_paddles():
    engine, _ = make("pong")
    engine.handle_action("p0", "paddle", {"position": "up"})
    assert engine.paddles["p0"] == 0.5
    ball(engine, 0.5, 0.01, 0.1, -0.5)
    engine.tick(0.05)
    assert engine.by == 0.0 and engine.vy > 0
    ball(engine, 0.5, 0.99, 0.1, 0.5)
    engine.tick(0.05)
    assert engine.by == 1.0 and engine.vy < 0
    ball(engine, 0.06, 0.5, -0.3, 0)
    engine.tick(0.05)
    assert engine.vx > 0.3
    ball(engine, 0.94, 0.5, 0.3, 0)
    engine.tick(0.05)
    assert engine.vx < -0.3


def test_pong_is_first_to_seven():
    engine, _ = make("pong")
    ball(engine, 0.05, 0.1, -0.1, 0)                   # past the paddle but not out yet
    engine.tick(0.05)
    assert engine.scores == {"p0": 0, "p1": 0}
    ball(engine, 0.95, 0.1, 0.1, 0)
    engine.tick(0.05)
    assert engine.scores == {"p0": 0, "p1": 0}
    ball(engine, 0.0, 0.1, -0.3, 0)
    engine.tick(0.05)
    assert engine.scores["p1"] == 1 and engine.room.player("p1").score == 1
    engine.room.remove_player("p0")
    for _ in range(7):
        ball(engine, 1.0, 0.1, 0.3, 0)
        engine.tick(0.05)
    assert engine.is_over() and engine.results()[0]["score"] == 7
    engine.tick(0.05)


# ---- Poker -----------------------------------------------------------------

def test_every_poker_hand_has_its_rank_and_name():
    def score(text):
        return legacy_cards._best_hand([c.replace("s", "♠").replace("h", "♥").replace("d", "♦").replace("c", "♣")
                                        for c in text.split()])
    hands = ["As Ks Qs Js 10s", "9h 9s 9d 9c 2s", "Kh Kd Kc 7s 7h", "Ah 9h 7h 4h 2h", "5s 4h 3d 2c As",
             "3s 3h 3d Kc 9s", "Js Jh 4d 4c 9s", "8s 8h Kd 4c 2s", "As Kh 9d 4c 2s"]
    scores = [score(h) for h in hands]
    assert [s[0] for s in scores] == [8, 7, 6, 5, 4, 3, 2, 1, 0]
    assert [legacy_cards._hand_name(s) for s in scores] == [
        "Royal flush", "Four of a kind, 9s", "Full house, Kings over 7s", "Flush, Ace high",
        "Straight, Five high", "Three of a kind, 3s", "Two pair, Jacks and 4s", "Pair of 8s", "Ace high"]
    assert legacy_cards._hand_name(()) == ""
    five = ["A♠", "K♥", "9♦", "4♣", "2♠"]
    assert legacy_cards._best_five(five) == five


def poker(monkeypatch=None, players=2, **chips):
    engine, _ = make("poker", players=players)
    if chips:
        engine.chips.update(chips)
        engine.hand_number = engine.pot = 0
        engine._start_hand()
    return engine


def test_a_setting_that_makes_no_sense_plays_the_standard_game(monkeypatch):
    monkeypatch.setattr(options, "get", lambda room, key: "lots")
    engine = poker()
    assert (engine.max_hands, engine.stack) == (engine.MAX_HANDS, engine.STARTING_CHIPS)


def test_a_table_with_one_stack_left_is_over():
    engine = poker(p0=0, p1=500)
    assert engine.is_over() and engine.winner == "p1"


def test_blinds_that_put_everyone_in_run_the_board_out():
    engine = poker(p0=5, p1=500)
    assert len(engine.community) == 5 and engine.next_hand_at and engine.showdown
    assert engine._status("p0") == "all-in" and sum(engine.chips.values()) == 505


def test_nobody_can_sit_out_or_time_out_at_the_wrong_moment():
    engine = poker()
    engine._sit_out("p0")
    assert engine.sitting_out == set()
    drop(engine, "p0", "p1")
    before = engine.turn_index
    engine.on_turn_timeout()
    assert engine.turn_index == before and not engine.folded


def test_only_a_real_raise_goes_in():
    engine = poker(players=3)
    pid = engine.current_player_id()
    for amount in (None, "50", True):
        engine.handle_action(pid, "bet", {"amount": amount})
    engine.handle_action(pid, "dance", {})
    assert engine.contrib[pid] == 0 and engine.is_my_turn(pid)
    engine.current_bet = engine.contrib[pid] = 40      # already in for the capped bet
    engine.raises = engine.MAX_RAISES
    engine.handle_action(pid, "bet", {"amount": 40})
    assert engine.contrib[pid] == 40 and engine.is_my_turn(pid)


def test_one_player_left_to_act_ends_the_betting():
    engine = poker(players=2)
    a, b = engine.order
    engine.all_in, engine.contrib, engine.current_bet = {a}, {a: 20, b: 40}, 40
    assert engine._round_complete() and engine._bets_settled()
    engine.all_in = {a, b}
    turn = engine.turn_index
    engine.next_turn()                                  # nobody can act: the turn stays put
    assert engine.turn_index == turn and engine._round_complete()


# ---- Tambola ---------------------------------------------------------------

def test_a_marked_number_can_be_unmarked():
    engine, _ = make("tambola")
    number = min(engine._ticket_numbers("p0"))
    engine.called.append(number)
    engine.handle_action("p0", "mark", {"number": number})
    engine.handle_action("p0", "unmark", {"number": True})
    assert engine.marked["p0"] == {number}
    engine.handle_action("p0", "unmark", {"number": number})
    assert engine.marked["p0"] == set() and not engine._qualifies("p0", "corners")


def test_tambola_ends_once_every_number_is_out():
    engine, _ = make("tambola")
    engine.available, engine.next_call_at = set(), time.time() - 1
    engine.tick(0.1)
    assert engine.is_over()
    engine.tick(0.1)
    assert engine.called == []


# ---- Roulette --------------------------------------------------------------

@pytest.mark.parametrize("bet, wins, loses", [
    ("red", 3, 2), ("black", 2, 3), ("even", 4, 0), ("odd", 5, 4), ("low", 18, 19), ("high", 19, 0),
    ("1-12", 12, 13), ("13-24", 13, 25), ("25-36", 36, 24), ("17", 17, 18)])
def test_every_roulette_bet_pays_when_it_should(bet, wins, loses):
    colour = legacy_cards._number_color
    assert legacy_cards._bet_wins(bet, wins, colour(wins)) and not legacy_cards._bet_wins(bet, loses, colour(loses))
    assert legacy_cards._payout_multiplier(bet) in (2, 3, 36)


def test_a_bet_that_does_not_exist_never_pays():
    assert legacy_cards._number_color(0) == "green"
    assert legacy_cards._payout_multiplier("corner") is None and legacy_cards._bet_wins("corner", 1, "red") is False


def bet(engine, pid, target, amount):
    engine.handle_action(pid, "place_bet", {"target": target, "amount": amount})


def test_bets_come_back_when_cleared_and_cannot_exceed_the_chips():
    engine, _ = make("roulette", players=2)
    bet(engine, "p0", "red", 5000)
    engine.handle_action("p0", "spin", {})
    assert engine.chips["p0"] == 1000 and not engine.ready
    bet(engine, "p0", "red", 300)
    bet(engine, "p1", "7", 10)
    engine.handle_action("p0", "clear_bets", {})
    assert engine.chips["p0"] == 1000 and engine.bets["p0"] == {} and engine.bet_deadline


def test_clearing_the_table_stops_the_betting_clock():
    engine, _ = make("roulette", players=2)
    bet(engine, "p0", "red", 10)
    engine.handle_action("p0", "clear_bets", {})
    assert not engine.bet_deadline
    bet(engine, "p1", "red", 10)
    engine.tick(0.1)
    assert not engine.is_spinning and engine.bet_deadline > time.time() + 20


def spin(engine, result):
    engine._start_spin()
    engine.pending_result, engine.spin_deadline = result, time.time() - 1
    engine.tick(0.1)


def test_roulette_ends_after_its_last_round_or_when_everyone_is_broke():
    engine, _ = make("roulette", players=2)
    engine.round = engine.max_rounds - 1
    spin(engine, 0)
    assert engine.is_over()
    engine.tick(0.1)
    broke, _ = make("roulette", players=2)
    broke.loans = {"p0": broke.HOUSE_LOANS, "p1": broke.HOUSE_LOANS}
    bet(broke, "p0", "red", 1000)
    bet(broke, "p1", "red", 1000)
    spin(broke, 0)
    assert broke.is_over()


# ---- Digit Guess -----------------------------------------------------------

def test_a_guess_may_come_as_digits_and_must_be_four_of_them():
    engine, _ = make("digit_guess", players=2)
    engine.secret = "1234"
    for data in ({}, {"code": "12"}, {"code": "12a4"}, {"digits": [1, 2]}):
        engine.handle_action("p0", "guess", data)
    assert engine.guesses["p0"] == []
    engine.handle_action("p0", "guess", {"digits": [1, 2, 4, 3]})
    assert engine.guesses["p0"][0]["bulls"] == 2 and engine.guesses["p0"][0]["cows"] == 2


def use_up(engine, pid):
    for _ in range(engine.MAX_GUESSES + 1):
        engine.handle_action(pid, "guess", {"code": "9999"})


def test_nobody_gets_a_sixteenth_guess():
    engine, _ = make("digit_guess", players=2)
    engine.secret = "1234"
    use_up(engine, "p0")
    engine.tick(0.1)
    assert len(engine.guesses["p0"]) == 15 and not engine.is_over()
    use_up(engine, "p1")
    assert engine.is_over() and engine.winner is None


@pytest.mark.parametrize("leaves_first", [True, False])
def test_someone_who_left_does_not_keep_the_code_open_forever(leaves_first):
    engine, _ = make("digit_guess", players=2)
    engine.secret = "1234"
    if leaves_first:
        leave(engine, "p1")
        use_up(engine, "p0")
    else:
        use_up(engine, "p0")
        leave(engine, "p1")
        engine.tick(0.1)
    assert engine.is_over()


def test_an_empty_table_leaves_the_code_unsolved():
    engine, _ = make("digit_guess", players=2)
    drop(engine, "p0", "p1")
    engine.tick(0.1)
    assert not engine.is_over()


# ---- Heist -----------------------------------------------------------------

def heist(players=4, phase="thieves_move"):
    engine, _ = make("heist", players=players)
    engine._enter_phase(phase)
    engine.camera_arc_tiles = set()
    return engine


def walk(engine, thief, *steps):
    for step in steps:
        engine.moved_this_round.discard(thief)
        engine.handle_action(thief, "move", {"direction": step})


def test_the_tiles_of_the_bank():
    kinds = {legacy_new._tile_type(p) for p in ((0, 0), (0, 3), (2, 1), (1, 1), (3, 3), (3, 1))}
    assert kinds == {"wall", "exit", "camera", "vault", "empty"}


def test_a_crew_that_gets_half_out_wins():
    engine = heist(players=3)                          # two thieves: one is enough
    thief, other = engine.thieves
    engine.caught[other] = True
    engine.positions[thief] = (2, 4)
    walk(engine, thief, 7, "sideways", "up")           # nonsense, then a wall
    assert engine.positions[thief] == (2, 4)
    engine.positions[thief] = (3, 4)
    engine.moved_this_round = set()
    engine.handle_action(thief, "move", {"direction": "up"})
    assert engine.reached_vault[thief] and engine.phase == "reveal"
    engine._enter_phase("thieves_move")
    engine.positions[thief] = (1, 3)
    engine.handle_action(thief, "move", {"direction": "left"})
    assert engine.is_over() and engine.winner == "thieves"      # at once, not when the clock runs out
    details = {r["playerID"]: r["detail"] for r in engine.results()}
    assert details == {engine.guard_id: "Guard", thief: "Thief, escaped", other: "Thief, caught"}
    engine.handle_action(thief, "move", {"direction": "right"})
    engine.tick(0.1)


def test_a_camera_catches_whoever_stands_in_view():
    engine = heist(players=3)
    engine.camera_arc_tiles = {engine.positions[t] for t in engine.thieves}
    engine._resolve_round()
    assert engine.is_over() and engine.winner == "guard"
    assert engine.room.player(engine.guard_id).score == 1000


def test_a_thief_who_got_away_may_leave_without_costing_the_crew():
    engine = heist(players=4)                          # three thieves: two must get out
    first, second, third = engine.thieves
    engine.escaped[first] = True
    leave(engine, first)
    engine.caught[second] = True
    assert not engine._settled()
    engine.escaped[third] = True
    assert engine._settled() and engine.winner == "thieves"


def test_a_thief_who_walks_out_is_caught():
    engine = heist(players=3)
    leave(engine, engine.thieves[0])
    assert not engine.is_over()
    leave(engine, engine.thieves[1])
    assert engine.is_over() and engine.winner == "guard"


def test_the_guard_wins_when_the_rounds_run_out():
    engine = heist(phase="guard_sets")
    engine.handle_action(engine.guard_id, "set_cameras", {"cameras": "all"})
    assert engine.phase == "guard_sets"
    engine.round, engine.phase = legacy_new.MAX_ROUNDS, "reveal"
    engine.room.remove_player(engine.thieves[0])
    expire(engine)
    assert engine.is_over() and engine.winner == "guard"


# ---- Stock Panic -----------------------------------------------------------

def test_shares_are_bought_and_sold_at_the_going_price():
    engine, _ = make("stock_panic", players=2)
    def trade(stock, side): engine.handle_action("p0", "trade", {"stock": stock, "action": side})
    trade("ACME", "buy")
    trade("AAPL", "sell")
    assert engine.cash["p0"] == 1000
    trade("AAPL", "buy")
    engine.prices["AAPL"] = 150
    trade("AAPL", "sell")
    assert engine.cash["p0"] == 1050 and engine.room.player("p0").score == 1050


@pytest.mark.parametrize("swing, news", [(0.15, True), (0.01, False)])
def test_the_market_moves_and_big_moves_make_the_news(monkeypatch, swing, news):
    engine, _ = make("stock_panic", players=2)
    monkeypatch.setattr(legacy_new.random, "uniform", lambda a, b: swing)
    engine.next_tick_at = time.time() - 1
    engine.tick(0.1)
    moved = [s for s, change in engine.changes.items() if change]
    assert len(moved) == 1 and engine.prices[moved[0]] == round(100 * (1 + swing))
    assert bool(engine.latest_news) is news
    expire(engine)
    assert engine.is_over()
    engine.tick(0.1)


# ---- Mind Meld -------------------------------------------------------------

def test_mind_meld_plays_its_rounds_and_stops():
    engine, _ = make("mind_meld")
    for round_no in range(1, engine.TOTAL_ROUNDS + 1):
        assert engine.round == round_no and not engine.is_over()
        for pid in ("p0", "p1", "p2", "p3"):
            engine.handle_action(pid, "word", {"word": "blue"})
        engine.tick(0.1)
        assert engine.show_reveal
        expire(engine)
    assert engine.is_over() and engine.scores["p0"] == 500
    engine.tick(0.1)


# ---- Hot Grid --------------------------------------------------------------

def test_the_last_tile_ends_hot_grid():
    engine, _ = make("hot_grid", players=2)
    engine.revealed = set(range(24))
    engine.handle_action(engine.current_player_id(), "pick_tile", {"index": 24})
    assert engine.is_over()


# ---- Speed Sculptor --------------------------------------------------------

def sculptor():
    engine, _ = make("speed_sculptor", players=3)
    return engine


@pytest.mark.parametrize("lines, width, height, kept", [
    ("scribble", 10, 10, []),
    (["scribble", [[5, 5], 7, ["a", 1], {"x": 10, "y": 20}]], 10, 10, [[[0.5, 0.5], [1.0, 1.0]]]),
    ([[[0.2, 0.3]], []], "wide", None, [[[0.2, 0.3]]])])
def test_a_drawing_keeps_only_real_points(lines, width, height, kept):
    assert sculptor()._normalise_lines(lines, width, height) == kept


def test_a_drawing_has_a_limit():
    lines = sculptor()._normalise_lines([[[0, 0]] * 1500, [[1, 1]]], None, None)
    assert len(lines) == 1 and len(lines[0]) == 1500


def test_sculptor_shows_the_votes_and_stops_after_its_last_round():
    engine = sculptor()
    for round_no in range(1, engine.TOTAL_ROUNDS + 1):
        for pid in ("p0", "p1", "p2"):
            engine.handle_action(pid, "drawing", {"lines": [[[0.1, 0.1]]]})
        engine.tick(0.1)
        assert engine.voting_phase
        engine.handle_action("p0", "vote", {"targetID": "p0"})          # not for yourself
        engine.handle_action("p0", "vote", {"targetID": "p1"})
        assert next(d for d in engine.public_state()["drawings"] if d["id"] == "p1")["voteCount"] == 0
        engine.handle_action("p1", "vote", {"targetID": "p2"})
        engine.handle_action("p2", "vote", {"targetID": "p1"})
        engine.tick(0.1)
        assert next(d for d in engine.public_state()["drawings"] if d["id"] == "p1")["voteCount"] == 2
        expire(engine)
    assert engine.is_over() and engine.scores == {"p0": 0, "p1": 300, "p2": 150}
    engine.tick(0.1)
    engine.handle_action("p0", "drawing", {"lines": []})


# ---- Mafia -----------------------------------------------------------------

def town(players=5, **roles):
    engine, _ = make("mafia", players=players)
    engine.roles = {f"p{i}": "villager" for i in range(players)} | roles
    return engine


def day(engine):
    engine.phase, engine.day_votes = "day", {}
    engine.deadline = time.time() + 60


def vote(engine, **votes):
    for pid, target in votes.items():
        engine.handle_action(pid, "vote", {"targetID": target})


def test_the_day_ends_when_the_last_vote_is_in():
    engine = town(p0="mafia")
    day(engine)
    vote(engine, p0="p1", p1="p2", p2="p1", p3="p1", p4="p1")
    assert engine.phase == "night" and engine.round == 2 and not engine.alive["p1"]
    assert engine.last_eliminated == "P1" and engine.night_actions == {}


def test_voting_out_the_mafia_or_too_many_neighbours_ends_the_story():
    caught = town(p0="mafia")
    day(caught)
    vote(caught, p0="p1", p1="p0", p2="p0", p3="p0", p4="p0")
    assert caught.is_over() and caught.winner == "villagers"
    caught.handle_action("p1", "vote", {"targetID": "p2"})
    caught.tick(0.1)
    lost = town(p0="mafia", p1="mafia")
    lost.alive["p4"] = False
    lost.phase, lost.night_actions = "night", {"p0": {"action": "eliminate", "target": "p3"}}
    expire(lost)
    assert lost.is_over() and lost.winner == "mafia" and lost.room.player("p0").score == 1000


def test_a_day_with_no_votes_spares_everyone():
    engine = town(p0="mafia")
    day(engine)
    engine.ghost_bets = {"p4": "p1"}
    expire(engine)
    assert engine.phase == "night" and engine.last_eliminated is None and engine.ghost_last["right"] == []


def test_the_day_moves_on_when_the_last_undecided_voter_leaves():
    engine = town(players=6, p0="mafia")
    day(engine)
    vote(engine, p0="p1", p1="p2", p2="p1", p3="p1", p4="p1")
    assert engine.phase == "day"
    drop(engine, "p5")
    engine.tick(0.1)
    assert engine.phase == "night" and not engine.alive["p1"]


@pytest.mark.parametrize("count", [1, 2, 3, 5, 9, 20])
def test_everyone_in_town_has_a_role(count):
    from games.native_hub.engines.legacy_social import MafiaEngine
    from tests.test_native_engines import _NullBroadcaster
    from utils.room_manager import RoomRegistry
    room = RoomRegistry().create("mafia")
    engine = MafiaEngine(room, _NullBroadcaster())
    engine.start([room.add_player(f"p{i}", f"P{i}", f"s{i}") for i in range(count)])
    assert len(engine.roles) == count and "mafia" in engine.roles.values() or count < 3


# ---- Raja Mantri -----------------------------------------------------------

def test_raja_mantri_plays_four_rounds():
    engine, _ = make("raja_mantri")
    for round_no in range(1, 5):
        assert engine.round == round_no
        engine.handle_action(engine.sipahi_id, "accuse", {"targetID": 3})
        assert engine.phase == "guess"
        engine.handle_action(engine.sipahi_id, "accuse", {"targetID": engine.chor_id})
        assert engine.phase == "reveal"
        engine.reveal_until = time.time() - 1
        engine.tick(0.1)
    assert engine.is_over() and sum(p.score for p in engine.room.players) == 4 * 2300
    engine.tick(0.1)


