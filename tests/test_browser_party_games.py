"""The browser games played over the shared connection, through their real
socket events: Poker, Pictionary, Canvas Battle, Raja Mantri, Hangman,
Roulette, Snake and Ladder, Tambola and Trivia."""

import random

import pytest

from games.canvas_battle.socket_events import canvas_rooms
from games.hangman.socket_events import hangman_rooms
from games.pictionary.socket_events import WORD_CATEGORIES, get_random_word, pictionary_rooms
from games.poker.socket_events import create_deck, hand_strength, poker_rooms
from games.raja_mantri.socket_events import raja_rooms
from games.roulette.socket_events import PAYOUTS, bet_wins, number_color, roulette_rooms
from games.snake_ladder import socket_events as snake
from games.tambola.routes import active_games as tambola_games
from games.trivia.socket_events import trivia_rooms
from tests.browser_table import seat, sit_down, web  # noqa: F401 (fixtures)


def codes_repeat_once(monkeypatch, module, taken):
    """Make the code generator offer ``taken`` first, then a fresh code."""
    fresh = "Z" * len(taken)
    offers = iter([list(taken), list(fresh)])
    monkeypatch.setattr(module.random, "choices", lambda *a, **k: next(offers))
    return fresh


@pytest.mark.parametrize("name", [
    "poker", "pictionary", "canvas_battle", "raja_mantri", "hangman", "roulette",
    "trivia", "pong", "connect4", "digit_guess", "roadfighter", "stickfight"])
def test_a_room_code_in_use_is_never_given_out_again(name, monkeypatch):
    import importlib
    module = importlib.import_module(f"games.{name}.socket_events")
    table = next(v for k, v in vars(module).items() if k.endswith("_rooms"))
    make = getattr(module, "generate_room_code", None) or module._generate_room_code
    monkeypatch.setitem(table, "TAKEN1", {})
    fresh = codes_repeat_once(monkeypatch, module, "TAKEN1")
    assert make() == fresh
    table.pop("TAKEN1", None)


# --- Poker -----------------------------------------------------------------

def card(text):
    return {"value": text[:-1], "suit": text[-1]}


def stack(monkeypatch, *cards):
    """Deal these cards next, in this order, from a full 52-card deck."""
    from games.poker import socket_events
    wanted = [card(c) for c in cards]
    rest = [c for c in create_deck() if c not in wanted]
    monkeypatch.setattr(socket_events, "create_deck", lambda: rest + wanted[::-1])


class TestPoker:
    def table(self, seat, *names, chips=1000):
        return sit_down(seat, names, "create_poker_room", "join_poker_room",
                        "poker_room_created", "poker_room_joined", starting_chips=chips)

    def room(self, s):
        return poker_rooms[s.code]

    def play(self, table, action, **more):
        """Whoever's turn it is does ``action``."""
        who = table[self.room(table[0])["current_turn"]]
        who.send("poker_action", action=action, **more)
        return who

    def chips(self, table):
        return [p["chips"] for p in self.room(table[0])["players"]]

    def error(self, s):
        return s.last("poker_error")["message"]

    def test_everyone_sees_a_newcomer(self, seat):
        host, _ = self.table(seat, "Ann", "Bo")
        third = seat()
        third.send("join_poker_room", room_code=host.code.lower() + " ", player_name="Cy")
        assert [p["name"] for p in host.last("poker_player_joined")["players"]] == ["Ann", "Bo", "Cy"]

    def test_joining_can_fail_for_three_reasons(self, seat):
        host, guest = self.table(seat, "Ann", "Bo")
        late = seat()
        late.send("join_poker_room", room_code="NOPE")
        assert self.error(late) == "Room not found!"
        host.send("start_poker_game")
        late.send("join_poker_room", room_code=host.code)
        assert self.error(late) == "Game already in progress!"
        full = self.table(seat, *"abcdef")
        late.send("join_poker_room", room_code=full[0].code)
        assert self.error(late) == "Room is full! (Max 6 players)"

    def test_starting_needs_the_host_and_two_players(self, seat):
        host, = self.table(seat, "Ann")
        host.send("start_poker_game")
        assert self.error(host) == "Need at least 2 players to start!"
        host.send("start_poker_game", room_code="NOPE")
        guest = seat()
        guest.send("join_poker_room", room_code=host.code)
        guest.send("start_poker_game", room_code=host.code)
        assert self.error(guest) == "Only host can start the game!"
        assert self.room(host)["status"] == "waiting"

    def test_the_deal_gives_each_player_only_their_own_cards(self, seat):
        table = self.table(seat, "Ann", "Bo", "Cy")
        table[0].send("start_poker_game")
        hands = [s.last("hand_dealt") for s in table]
        assert all(len(h["hand"]) == 2 for h in hands)
        assert all("hand" not in p for h in hands for p in h["players"])
        assert [h["your_position"] for h in hands] == [0, 1, 2]
        assert hands[0]["pot"] == 30 and hands[0]["current_turn"] == 0
        assert self.chips(table) == [1000, 990, 980]

    def test_a_hand_played_to_showdown_goes_to_the_best_cards(self, seat, monkeypatch):
        # Dealt one at a time to Ann, Bo: Ann 2-7, Bo a pair of aces.
        stack(monkeypatch, "2♠", "A♠", "7♥", "A♥", "K♦", "9♣", "4♠", "J♣", "3♦")
        table = ann, bo = self.table(seat, "Ann", "Bo")
        ann.send("start_poker_game")
        self.play(table, "call")
        self.play(table, "check")
        assert ann.last("next_phase")["phase"] == "flop"
        for phase, cards in (("turn", 4), ("river", 5)):
            self.play(table, "check")
            self.play(table, "check")
            assert ann.last("next_phase")["phase"] == phase
            assert len(ann.last("next_phase")["community_cards"]) == cards
        self.play(table, "check")
        self.play(table, "check")
        end = ann.last("showdown")
        assert end["winner"] == "Bo" and end["pot"] == 40
        assert self.chips(table) == [980, 1020]

    def test_equal_hands_share_the_pot(self, seat, monkeypatch):
        # A royal flush on the table: nobody can beat it, so it is a draw.
        stack(monkeypatch, "2♣", "2♦", "3♣", "3♦", "10♠", "J♠", "Q♠", "K♠", "A♠")
        table = ann, bo = self.table(seat, "Ann", "Bo")
        ann.send("start_poker_game")
        self.room(ann)["pot"] += 1                     # an odd chip to hand out
        self.play(table, "call")
        for _ in range(7):
            self.play(table, "check")
        assert ann.last("showdown")["winner"] == "Ann & Bo"
        assert self.chips(table) == [1001, 1000]

    def test_strength_uses_the_best_five_of_seven(self):
        board = [card(c) for c in ("10♠", "J♠", "Q♠", "2♦", "2♥")]
        flush = {"hand": [card("K♠"), card("A♠")]}
        full_house = {"hand": [card("Q♦"), card("Q♥")]}
        assert hand_strength(flush, board) > hand_strength(full_house, board)

    def test_folding_leaves_the_pot_to_the_last_player(self, seat):
        table = ann, bo = self.table(seat, "Ann", "Bo")
        ann.send("start_poker_game")
        loser = self.play(table, "fold")
        won = ann.last("hand_complete")
        assert won["pot"] == 30 and won["winner"] == ("Bo" if loser is ann else "Ann")
        assert sum(self.chips(table)) == 2000

    def test_a_pot_cannot_be_won_twice(self, seat):
        table = ann, bo = self.table(seat, "Ann", "Bo")
        ann.send("start_poker_game")
        self.play(table, "fold")
        before = self.chips(table)
        for action in ("fold", "check", "allin"):
            assert self.error(self.play(table, action)) == "Wait for the next hand"
        assert self.chips(table) == before

    def test_a_raise_has_to_be_answered(self, seat):
        table = self.table(seat, "Ann", "Bo", "Cy")
        table[0].send("start_poker_game")
        self.play(table, "raise", raise_amount=100)
        assert self.room(table[0])["current_bet"] == 100
        bo = self.play(table, "check")
        assert self.error(bo) == "Cannot check, you must call or raise"
        self.play(table, "call")
        self.play(table, "raise")                      # no amount: twice the bet
        assert self.room(table[0])["current_bet"] == 200
        self.play(table, "call")
        assert "next_phase" not in table[0].heard()    # Bo still owes 100
        self.play(table, "call")
        assert table[0].last("next_phase")["phase"] == "flop"
        assert self.room(table[0])["pot"] == 600

    @pytest.mark.parametrize("amount", [-5000, 0, 20])
    def test_a_raise_cannot_be_used_to_take_chips(self, seat, amount):
        table = self.table(seat, "Ann", "Bo")
        table[0].send("start_poker_game")
        before = self.chips(table)
        who = self.play(table, "raise", raise_amount=amount)
        assert self.error(who) == "A raise must be more than the current bet"
        assert self.chips(table) == before

    def test_a_raise_needs_the_chips(self, seat):
        table = self.table(seat, "Ann", "Bo")
        table[0].send("start_poker_game")
        assert self.error(self.play(table, "raise", raise_amount=5000)) == "Not enough chips"

    def test_an_unknown_move_does_not_skip_the_turn(self, seat):
        table = self.table(seat, "Ann", "Bo")
        table[0].send("start_poker_game")
        turn = self.room(table[0])["current_turn"]
        assert self.error(self.play(table, "teleport")) == "Unknown action"
        assert self.room(table[0])["current_turn"] == turn

    def test_moves_out_of_turn_or_from_outside_are_refused(self, seat):
        table = self.table(seat, "Ann", "Bo")
        table[0].send("start_poker_game")
        waiting = table[1 - self.room(table[0])["current_turn"]]
        waiting.send("poker_action", action="fold")
        assert self.error(waiting) == "Not your turn!"
        stranger = seat()
        stranger.send("poker_action", room_code=table[0].code, action="fold")
        assert self.error(stranger) == "Player not found"
        stranger.send("poker_action", room_code="NOPE", action="fold")
        assert self.error(stranger) == "Room not found"

    def test_all_in_and_a_short_call(self, seat):
        table = ann, bo = self.table(seat, "Ann", "Bo")
        ann.send("start_poker_game")
        self.room(ann)["players"][1 - self.room(ann)["current_turn"]]["chips"] = 50
        self.play(table, "allin")
        self.play(table, "call")                       # only has 50 left
        room = self.room(ann)
        assert [p["chips"] for p in room["players"]] == [0, 0]
        assert room["phase"] == "flop"                 # nobody left to act

    def test_going_all_in_for_less_does_not_lower_the_bet(self, seat):
        table = self.table(seat, "Ann", "Bo")
        table[0].send("start_poker_game")
        room = self.room(table[0])
        self.play(table, "raise", raise_amount=400)
        room["players"][room["current_turn"]]["chips"] = 30
        self.play(table, "allin")
        assert room["current_bet"] == 0 and room["phase"] == "flop"
        assert room["pot"] == 400 + 30 + 20 or room["pot"] == 400 + 30 + 10

    def test_blinds_never_take_more_than_a_player_has(self, seat):
        table = self.table(seat, "Ann", "Bo", chips=20)
        table[0].send("start_poker_game")
        self.play(table, "fold")
        for p in self.room(table[0])["players"]:
            p["chips"] = 5
        table[0].send("deal_new_hand")
        assert self.chips(table) == [0, 0] and self.room(table[0])["pot"] == 10

    def test_starting_chips_from_a_broken_page_are_a_sane_number(self, seat):
        for sent, given in (("lots", 1000), (-5, 20), (10 ** 8, 1_000_000)):
            host, = self.table(seat, "Ann", chips=sent)
            assert self.chips([host]) == [given]

    def test_the_next_hand(self, seat):
        table = ann, bo = self.table(seat, "Ann", "Bo")
        ann.send("start_poker_game")
        ann.send("deal_new_hand")
        assert self.error(ann) == "Hand already in progress!"
        self.play(table, "fold")
        bo.send("deal_new_hand")
        assert self.error(bo) == "Only the host can deal a new hand"
        ann.send("deal_new_hand", room_code="NOPE")
        ann.forget()
        ann.send("deal_new_hand")
        assert ann.last("hand_dealt")["dealer"] == 1

    def test_leaving_the_lobby_closes_the_gap(self, seat):
        ann, bo, cy = self.table(seat, "Ann", "Bo", "Cy")
        ann.send("leave_poker_room")
        room = self.room(bo)
        assert [(p["name"], p["position"], p["is_host"]) for p in room["players"]] == [
            ("Bo", 0, True), ("Cy", 1, False)]
        assert room["host"] == bo.id
        assert len(cy.last("poker_player_left")["players"]) == 2
        bo.send("leave_poker_room")
        cy.send("leave_poker_room")
        assert cy.code not in poker_rooms
        cy.send("leave_poker_room")                    # already gone: nothing happens
        stranger = seat()
        other, = self.table(seat, "Di")
        stranger.send("leave_poker_room", room_code=other.code)
        assert len(self.room(other)["players"]) == 1

    def test_leaving_on_your_turn_passes_it_on(self, seat):
        table = self.table(seat, "Ann", "Bo", "Cy")
        table[0].send("start_poker_game")              # Ann is first to act
        table[0].send("leave_poker_room")
        room = self.room(table[1])
        assert room["current_turn"] == 1 and room["host"] == table[1].id

    def test_leaving_out_of_turn_waits_for_the_one_on_turn(self, seat):
        table = self.table(seat, "Ann", "Bo", "Cy")
        table[0].send("start_poker_game")
        table[2].send("leave_poker_room")
        assert self.room(table[0])["current_turn"] == 0
        self.play(table, "call")
        assert self.room(table[0])["current_turn"] == 1
        self.play(table, "call")
        assert table[0].last("next_phase")["phase"] == "flop"

    def test_the_flop_starts_with_the_first_player_still_in(self, seat):
        table = self.table(seat, "Ann", "Bo", "Cy")    # dealer Ann, so Bo opens
        table[0].send("start_poker_game")
        self.play(table, "call")
        self.play(table, "fold")                       # Bo is out
        self.play(table, "check")
        assert table[0].last("next_phase")["current_turn"] == 2

    def test_the_last_one_at_the_table_wins_at_once(self, seat):
        table = self.table(seat, "Ann", "Bo")
        table[0].send("start_poker_game")
        turn = self.room(table[0])["current_turn"]
        staying, leaving = table[turn], table[1 - turn]
        leaving.send("leave_poker_room")
        assert staying.last("hand_complete")["pot"] == 30
        staying.send("deal_new_hand")
        self_error = staying.last("poker_error")["message"]
        assert self_error in ("Need at least 2 players to deal!",)
        assert len(self.room(staying)["players"]) == 1
        staying.send("leave_poker_room")
        assert staying.code not in poker_rooms


# --- Pictionary ------------------------------------------------------------

class TestPictionary:
    def table(self, seat, *names, **options):
        return sit_down(seat, names, "create_pictionary_room", "join_pictionary_room",
                        "pictionary_room_created", "pictionary_room_joined", **options)

    def room(self, s):
        return pictionary_rooms[s.code]

    def error(self, s):
        return s.last("pictionary_error")["message"]

    def test_words_fit_the_difficulty(self):
        assert get_random_word("easy") in WORD_CATEGORIES["easy"]
        assert get_random_word("impossible") in WORD_CATEGORIES["medium"]

    def test_joining_can_fail_for_three_reasons(self, seat):
        host, _ = self.table(seat, "Ann", "Bo")
        late = seat()
        late.send("join_pictionary_room", room_code="NOPE")
        assert self.error(late) == "Room not found!"
        host.send("start_pictionary_game")
        late.send("join_pictionary_room", room_code=host.code)
        assert self.error(late) == "Game already in progress!"
        full = self.table(seat, *"abcdefgh")
        late.send("join_pictionary_room", room_code=full[0].code)
        assert self.error(late) == "Room is full! (Max 8 players)"

    def test_ready_and_starting(self, seat):
        host, = self.table(seat, "Ann")
        host.send("start_pictionary_game")
        assert self.error(host) == "Need at least 2 players to start!"
        host.send("start_pictionary_game", room_code="NOPE")
        host.send("pictionary_player_ready", room_code="NOPE")
        guest = seat()
        guest.send("join_pictionary_room", room_code=host.code, player_name="Bo")
        assert host.last("pictionary_player_joined")["player_name"] == "Bo"
        guest.send("start_pictionary_game", room_code=host.code)
        assert self.error(guest) == "Only host can start the game!"
        guest.send("pictionary_player_ready", room_code=host.code)
        assert [p["ready"] for p in host.last("pictionary_ready_update")["players"]] == [False, True]
        seat().send("pictionary_player_ready", room_code=host.code)      # a stranger changes nothing
        assert [p["ready"] for p in host.last("pictionary_ready_update")["players"]] == [False, True]

    def test_only_the_drawer_is_told_the_word(self, seat):
        ann, bo = self.table(seat, "Ann", "Bo", difficulty="easy")
        ann.send("start_pictionary_game")
        word = ann.last("turn_start_drawer")["word"]
        assert word in WORD_CATEGORIES["easy"]
        hint = bo.last("turn_start_guesser")
        assert hint["word_hint"] == "_" * len(word) and "word" not in hint
        assert "turn_start_guesser" not in ann.heard() and "turn_start_drawer" not in bo.heard()

    def test_drawing_reaches_the_others_only_from_the_drawer(self, seat):
        ann, bo = self.table(seat, "Ann", "Bo")
        ann.send("start_pictionary_game")
        bo.send("draw_action", action={"type": "clear"})
        ann.send("draw_action", action={"type": "clear"}, room_code="NOPE")
        assert "drawing_update" not in ann.heard() + bo.heard()
        ann.send("draw_action", action={"type": "draw", "x": 1})
        assert bo.last("drawing_update") == {"action": {"type": "draw", "x": 1}}
        assert "drawing_update" not in ann.heard()

    def test_a_wrong_guess_is_shown_and_the_right_one_is_not(self, seat):
        ann, bo, cy = self.table(seat, "Ann", "Bo", "Cy")
        ann.send("start_pictionary_game")
        word = self.room(ann)["current_word"]
        bo.send("submit_guess", guess="  Wrong ")
        assert cy.last("player_guessed") == {"player_name": "Bo", "guess": "wrong"}
        cy.forget()
        bo.send("submit_guess", guess=word.upper())
        assert cy.last("correct_guess")["player_name"] == "Bo"
        assert "player_guessed" not in cy.heard()      # or Cy could copy the answer
        assert word not in str(cy.last("correct_guess"))

    def test_scores_and_the_end_of_a_turn(self, seat):
        ann, bo, cy = self.table(seat, "Ann", "Bo", "Cy")
        ann.send("start_pictionary_game")
        word = self.room(ann)["current_word"]
        bo.send("submit_guess", guess=word)
        bo.send("submit_guess", guess=word)            # once is enough
        cy.send("submit_guess", guess=word)
        scores = {p["name"]: p["score"] for p in ann.last("turn_end")["players"]}
        assert scores["Bo"] > scores["Cy"] > scores["Ann"] == 10
        assert ann.last("turn_end")["word"] == word
        cy.forget()
        cy.send("submit_guess", guess=word)            # the turn is over
        assert cy.heard() == []

    def test_who_cannot_guess(self, seat):
        ann, bo = self.table(seat, "Ann", "Bo")
        bo.send("submit_guess", guess="early")         # no turn yet
        ann.send("start_pictionary_game")
        word = self.room(ann)["current_word"]
        ann.send("submit_guess", guess=word)           # the drawer
        stranger = seat()
        stranger.send("submit_guess", room_code=ann.code, guess=word)
        stranger.send("submit_guess", room_code="NOPE", guess=word)
        assert "turn_end" not in ann.heard() and "correct_guess" not in ann.heard()

    def test_the_clock_belongs_to_the_drawer(self, seat):
        ann, bo = self.table(seat, "Ann", "Bo")
        ann.send("start_pictionary_game")
        bo.send("time_up")
        ann.send("time_up", room_code="NOPE")
        assert "turn_end" not in ann.heard()
        ann.send("time_up")
        assert ann.last("turn_end")["guessed_count"] == 0

    def test_turns_go_round_until_the_game_is_over(self, seat):
        ann, bo = self.table(seat, "Ann", "Bo", max_rounds=1)
        ann.send("start_pictionary_game")
        ann.send("time_up")
        bo.send("next_turn")                           # not the host
        ann.send("next_turn", room_code="NOPE")
        assert self.room(ann)["round"] == 1
        ann.send("next_turn")
        assert bo.last("turn_start_drawer")["drawer_name"] == "Bo"
        ann.send("submit_guess", guess=self.room(ann)["current_word"])
        results = bo.last("game_over")["final_results"]
        assert [(r["rank"], r["name"]) for r in results] == [(1, "Ann"), (2, "Bo")]
        ann.send("next_turn")
        assert self.error(ann) == "Game is over"

    def test_the_next_turn_survives_players_leaving(self, seat):
        ann, bo, cy = self.table(seat, "Ann", "Bo", "Cy")
        ann.send("start_pictionary_game")
        ann.send("time_up")
        ann.send("next_turn")                          # Bo draws, Cy is next in line
        bo.send("time_up")
        cy.send("leave_pictionary_room")
        ann.forget()
        ann.send("next_turn")
        assert ann.last("turn_start_drawer")["drawer_name"] == "Ann"

    def test_leaving(self, seat):
        ann, bo, cy = self.table(seat, "Ann", "Bo", "Cy")
        ann.send("leave_pictionary_room", room_code="NOPE")
        ann.send("start_pictionary_game")
        cy.send("leave_pictionary_room")
        assert len(ann.last("pictionary_player_left")["players"]) == 2
        ann.send("leave_pictionary_room")              # host and drawer
        assert "turn_end" in bo.heard()
        assert self.room(bo)["host"] == bo.id and self.room(bo)["players"][0]["is_host"]
        bo.send("leave_pictionary_room")
        assert bo.code not in pictionary_rooms


# --- Canvas Battle ---------------------------------------------------------

PICTURE = "data:image/png;base64,iVBORw0KGgo="


class TestCanvasBattle:
    def table(self, seat, *names):
        return sit_down(seat, names, "create_canvas_room", "join_canvas_room",
                        "canvas_room_created", "canvas_room_joined")

    def room(self, s):
        return canvas_rooms[s.code]

    def error(self, s):
        return s.last("canvas_error")["message"]

    def draw_all(self, table):
        for s in table:
            s.send("submit_canvas", canvas_data=PICTURE)

    def test_joining_can_fail_for_three_reasons(self, seat):
        host, _ = self.table(seat, "Ann", "Bo")
        late = seat()
        late.send("join_canvas_room", room_code="NOPE")
        assert self.error(late) == "Room not found!"
        host.send("start_canvas_battle")
        late.send("join_canvas_room", room_code=host.code)
        assert self.error(late) == "Game already in progress!"
        full = self.table(seat, *"abcdef")
        late.send("join_canvas_room", room_code=full[0].code)
        assert self.error(late) == "Room is full! (Max 6 players)"

    def test_starting_needs_the_host_and_two_players(self, seat):
        host, = self.table(seat, "Ann")
        host.send("start_canvas_battle")
        assert self.error(host) == "Need at least 2 players to start!"
        host.send("start_canvas_battle", room_code="NOPE")
        guest = seat()
        guest.send("join_canvas_room", room_code=host.code)
        guest.send("start_canvas_battle", room_code=host.code)
        assert self.error(guest) == "Only host can start the game!"

    def test_the_round_starts_when_everyone_is_ready(self, seat):
        ann, bo = self.table(seat, "Ann", "Bo")
        ann.send("canvas_player_ready", room_code="NOPE")
        ann.send("canvas_player_ready")
        assert "drawing_round_start" not in ann.heard()
        seat().send("canvas_player_ready", room_code=ann.code)
        assert "drawing_round_start" not in ann.heard()
        bo.send("canvas_player_ready")
        assert ann.last("drawing_round_start")["round"] == 1

    def test_one_player_being_ready_is_not_a_game(self, seat):
        ann, = self.table(seat, "Ann")
        ann.send("canvas_player_ready")
        assert self.room(ann)["status"] == "waiting"

    def test_a_whole_game(self, seat):
        table = ann, bo, cy = self.table(seat, "Ann", "Bo", "Cy")
        ann.send("start_canvas_battle")
        for round_number in (1, 2, 3):
            self.draw_all(table)
            assert len(bo.last("voting_round_start")["submissions"]) == 3
            ann.send("submit_vote", voted_for_id=bo.id)
            cy.send("submit_vote", voted_for_id=bo.id)
            bo.send("submit_vote", voted_for_id=cy.id)
            results = ann.last("round_results")
            assert results["round"] == round_number
            assert [r["name"] for r in results["results"]] == ["Bo", "Cy", "Ann"]
            if round_number < 3:
                bo.send("next_round")                  # not the host
                ann.send("next_round", room_code="NOPE")
                assert self.room(ann)["round"] == round_number
                ann.send("next_round")
        assert [(r["name"], r["score"]) for r in ann.last("game_over")["final_results"]] == [
            ("Bo", 6), ("Cy", 3), ("Ann", 0)]
        ann.send("next_round")
        assert self.error(ann) == "Game is already finished"

    def test_pictures_that_do_not_count(self, seat):
        ann, bo = self.table(seat, "Ann", "Bo")
        ann.send("submit_canvas", canvas_data=PICTURE)     # before the round
        assert self.room(ann)["players"][0]["canvas_data"] is None
        ann.send("start_canvas_battle")
        ann.send("submit_canvas", canvas_data="javascript:alert(1)")
        assert self.error(ann) == "No drawing data received"
        ann.send("submit_canvas", canvas_data=PICTURE, room_code="NOPE")
        seat().send("submit_canvas", canvas_data=PICTURE, room_code=ann.code)
        assert "canvas_submission_update" not in ann.heard()
        self.draw_all([ann, bo])
        ann.forget()
        ann.send("submit_canvas", canvas_data=PICTURE)     # the vote is open
        assert ann.heard() == []

    def test_votes_that_do_not_count(self, seat):
        table = ann, bo, cy = self.table(seat, "Ann", "Bo", "Cy")
        ann.send("start_canvas_battle")
        ann.send("submit_vote", voted_for_id=bo.id)
        assert self.error(ann) == "Voting is not open right now"
        self.draw_all(table)
        ann.send("submit_vote", voted_for_id=ann.id)
        assert self.error(ann) == "Cannot vote for yourself!"
        ann.send("submit_vote", voted_for_id="nobody")
        assert self.error(ann) == "Invalid vote target"
        ann.send("submit_vote", voted_for_id=bo.id)
        ann.send("submit_vote", voted_for_id=bo.id)
        assert self.error(ann) == "You already voted!"
        stranger = seat()
        stranger.send("submit_vote", room_code=ann.code, voted_for_id=bo.id)
        assert self.error(stranger) == "You are not in this game"
        stranger.send("submit_vote", room_code="NOPE", voted_for_id=bo.id)
        assert self.room(ann)["players"][1]["votes"] == 1

    def test_the_host_can_close_the_vote_early(self, seat):
        table = ann, bo = self.table(seat, "Ann", "Bo")
        ann.send("end_voting")                         # nothing to close: ignored
        ann.send("start_canvas_battle")
        self.draw_all(table)
        bo.send("end_voting")
        assert self.error(bo) == "Only the host can end voting"
        ann.send("end_voting", room_code="NOPE")
        assert "round_results" not in ann.heard()
        ann.send("end_voting")
        assert self.room(ann)["status"] == "waiting" and "round_results" in bo.heard()

    def test_nobody_waits_for_a_player_who_left(self, seat):
        ann, bo, cy = self.table(seat, "Ann", "Bo", "Cy")
        ann.send("start_canvas_battle")
        self.draw_all([bo, cy])
        ann.send("leave_canvas_room")                  # the only drawing missing
        assert self.room(bo)["status"] == "voting" and self.room(bo)["host"] == bo.id
        bo.send("submit_vote", voted_for_id=cy.id)
        cy.send("leave_canvas_room")                   # the only vote missing
        assert "round_results" in bo.heard()
        bo.send("leave_canvas_room", room_code="NOPE")
        bo.send("leave_canvas_room")
        assert bo.code not in canvas_rooms

    def test_leaving_the_lobby(self, seat):
        ann, bo = self.table(seat, "Ann", "Bo")
        bo.send("leave_canvas_room")
        assert [p["name"] for p in ann.last("canvas_player_left")["players"]] == ["Ann"]
        assert self.room(ann)["host"] == ann.id


# --- Raja Mantri Chor Sipahi -----------------------------------------------

class TestRajaMantri:
    def table(self, seat, *names):
        return sit_down(seat, names, "create_raja_room", "join_raja_room",
                        "raja_room_created", "raja_room_joined")

    def started(self, seat):
        table = self.table(seat, "Ann", "Bo", "Cy", "Di")
        table[0].send("start_raja_game")
        return table, {s.last("raja_game_started")["your_role"]: s for s in table}

    def error(self, s):
        return s.last("raja_error")["message"]

    def test_joining_can_fail_for_three_reasons(self, seat):
        full = self.table(seat, *"abcd")
        late = seat()
        late.send("join_raja_room", room_code="NOPE")
        assert self.error(late) == "Room not found"
        late.send("join_raja_room", room_code=full[0].code)
        assert self.error(late) == "Room is full (max 4 players)"
        full[0].send("start_raja_game")
        late.send("join_raja_room", room_code=full[0].code)
        assert self.error(late) == "Game already started"

    def test_starting_needs_the_host_and_exactly_four(self, seat):
        ann, bo = self.table(seat, "Ann", "Bo")
        ann.send("start_raja_game")
        assert self.error(ann) == "Need exactly 4 players to start"
        bo.send("start_raja_game")
        assert self.error(bo) == "Only the host can start the game"
        bo.send("start_raja_game", room_code="NOPE")
        assert self.error(bo) == "Room not found"

    def test_each_player_is_told_only_their_own_role(self, seat):
        table, roles = self.started(seat)
        assert sorted(roles) == ["Chor", "Mantri", "Raja", "Sipahi"]
        for s in table:
            told = s.got("raja_game_started")
            assert len(told) == 1 and "roles" not in told[0]
        table[0].send("start_raja_game")               # would deal new roles
        assert self.error(table[0]) == "Game already started"

    def test_the_mantri_is_shown_once_all_four_have_looked(self, seat):
        table, roles = self.started(seat)
        stranger = seat()
        for _ in range(4):
            stranger.send("raja_reveal_done", room_code=table[0].code)
        stranger.send("raja_reveal_done", room_code="NOPE")
        for s in table[:3]:
            s.send("raja_reveal_done")
        assert "raja_show_mantri" not in table[0].heard()
        table[3].send("raja_reveal_done")
        assert table[0].last("raja_show_mantri")["mantri_id"] == roles["Mantri"].id

    def test_looking_before_the_game_starts_does_nothing(self, seat):
        table = self.table(seat, "Ann", "Bo", "Cy", "Di")
        for s in table:
            s.send("raja_reveal_done")
        assert "raja_show_mantri" not in table[0].heard()

    @pytest.mark.parametrize("target,right,sipahi,chor", [
        ("Chor", True, 500, -500), ("Raja", False, 0, 0), (None, False, 0, 0)])
    def test_the_guess_decides_the_scores(self, seat, target, right, sipahi, chor):
        table, roles = self.started(seat)
        guessed = roles[target].id if target else "nobody"
        roles["Raja"].send("raja_sipahi_guess", guessed_id=guessed)
        assert self.error(roles["Raja"]) == "Only Sipahi can guess"
        roles["Sipahi"].send("raja_sipahi_guess", guessed_id=guessed, room_code="NOPE")
        roles["Sipahi"].send("raja_sipahi_guess", guessed_id=guessed)
        result = table[0].last("raja_game_result")
        assert result["is_correct"] is right
        assert (result["guessed_name"] == "Unknown") is (target is None)
        assert {role: result["scores"][s.id] for role, s in roles.items()} == {
            "Raja": 1000, "Mantri": 800, "Sipahi": sipahi, "Chor": chor}
        roles["Sipahi"].send("raja_sipahi_guess", guessed_id=roles["Chor"].id)
        assert len(table[0].got("raja_game_result")) == 1      # one guess only

    def test_leaving_mid_game_ends_it_but_only_for_a_player(self, seat):
        table, _ = self.started(seat)
        seat().send("leave_raja_room", room_code=table[0].code)
        assert table[0].code in raja_rooms
        table[2].send("leave_raja_room")
        assert "raja_game_abort" in table[0].heard() and table[0].code not in raja_rooms
        table[2].send("leave_raja_room")

    def test_leaving_the_lobby(self, seat):
        ann, bo, cy = self.table(seat, "Ann", "Bo", "Cy")
        cy.send("leave_raja_room")
        assert raja_rooms[bo.code]["host"] == ann.id
        ann.send("leave_raja_room")
        assert raja_rooms[bo.code]["host"] == bo.id
        assert [p["name"] for p in bo.last("raja_player_left")["players"]] == ["Bo"]
        bo.send("leave_raja_room")
        assert bo.code not in raja_rooms


# --- Hangman ---------------------------------------------------------------

class TestHangman:
    def table(self, seat, *names):
        return sit_down(seat, names, "hangman_create_room", "hangman_join_room",
                        "hangman_room_created", "hangman_room_joined")

    def playing(self, seat, word, hint=""):
        host, guest = self.table(seat, "Ann", "Bo")
        host.send("hangman_start_game")
        host.send("hangman_set_word", word=word, hint=hint)
        return host, guest

    def error(self, s):
        return s.last("hangman_error")["message"]

    def test_a_room_that_does_not_exist(self, seat):
        s = seat()
        for event in ("join_room", "start_game", "set_word", "guess", "play_again"):
            s.forget()
            s.send(f"hangman_{event}", room_code="NOPE")
            assert self.error(s) == "Room not found!"
        s.forget()
        s.send("hangman_leave_room", room_code="NOPE")
        assert s.heard() == []

    def test_only_the_host_runs_the_game(self, seat):
        host, guest = self.table(seat, "Ann", "Bo")
        guest.send("hangman_start_game")
        assert self.error(guest) == "Only the host can start the game!"
        guest.send("hangman_set_word", word="cat")
        assert self.error(guest) == "Only the host sets the word!"
        guest.send("hangman_play_again")
        assert self.error(guest) == "Only the host can start a new round!"

    def test_each_step_has_its_time(self, seat):
        host, = self.table(seat, "Ann")
        host.send("hangman_start_game")
        assert self.error(host) == "Need at least 2 players to start!"
        guest = seat()
        guest.code = host.code
        guest.send("hangman_join_room", player_name="Bo")
        assert len(host.last("hangman_player_joined")["players"]) == 2
        host.send("hangman_set_word", word="cat")
        assert self.error(host) == "Not waiting for a word right now!"
        guest.send("hangman_guess", letter="a")
        assert self.error(guest) == "Game is not in progress!"
        host.send("hangman_start_game")
        assert "hangman_enter_word" in host.heard() and "hangman_waiting_for_word" in guest.heard()
        host.send("hangman_start_game")
        assert self.error(host) == "Game already started!"
        late = seat()
        late.send("hangman_join_room", room_code=host.code)
        assert self.error(late) == "Game already in progress!"

    @pytest.mark.parametrize("word,message", [
        ("", "Word must contain at least one letter!"),
        ("123-4", "Word must contain at least one letter!"),
        ("a" * 31, "Word must be 30 characters or fewer!")])
    def test_words_that_cannot_be_played(self, seat, word, message):
        host, _ = self.table(seat, "Ann", "Bo")
        host.send("hangman_start_game")
        host.send("hangman_set_word", word=word)
        assert self.error(host) == message

    def test_guessing_the_word(self, seat):
        host, guest = self.playing(seat, "Noon", hint="lunch")
        start = guest.last("hangman_game_started")
        assert start["display_word"] == ["_"] * 4 and start["secret_word"] is None
        assert start["hint"] == "lunch"
        guest.send("hangman_guess", letter="n")
        assert host.last("hangman_letter_guessed")["display_word"] == ["N", "_", "_", "N"]
        guest.send("hangman_guess", letter="N")
        assert self.error(guest) == '"N" was already guessed!'
        for bad in ("", "ab", "7"):
            guest.send("hangman_guess", letter=bad)
            assert self.error(guest) == "Invalid letter!"
        guest.send("hangman_guess", letter="o")
        end = host.last("hangman_game_over")
        assert (end["outcome"], end["winner"], end["guesser_name"]) == ("win", "guessers", "Bo")
        assert end["secret_word"] == "NOON"

    def test_six_misses_lose(self, seat):
        host, guest = self.playing(seat, "cat")
        for letter in "bdefg":
            guest.send("hangman_guess", letter=letter)
        assert host.last("hangman_letter_guessed")["wrong_count"] == 5
        guest.send("hangman_guess", letter="h")
        assert host.last("hangman_game_over")["winner"] == "host"

    def test_what_cannot_be_guessed_is_shown(self, seat):
        """A hidden hyphen could never be filled in, so nobody could win."""
        _, guest = self.playing(seat, "R2-D2 go")
        assert guest.last("hangman_game_started")["display_word"] == ["_", "2", "-", "_", "2", " ", "_", "_"]
        for letter in "rdgo":
            guest.send("hangman_guess", letter=letter)
        assert guest.last("hangman_game_over")["outcome"] == "win"

    def test_who_cannot_guess(self, seat):
        host, _ = self.playing(seat, "cat")
        host.send("hangman_guess", letter="c")
        assert self.error(host) == "The host cannot guess!"
        stranger = seat()
        stranger.send("hangman_guess", room_code=host.code, letter="c")
        assert self.error(stranger) == "You are not in this game!"

    def test_another_round_starts_clean(self, seat):
        host, guest = self.playing(seat, "cat", hint="pet")
        guest.send("hangman_guess", letter="z")
        host.send("hangman_play_again")
        game = hangman_rooms[host.code]
        assert game.state == "SETTING_WORD" and game.get_display_word() == []
        assert not game.guessed_letters and not game.wrong_guesses and game.hint == ""

    def test_the_host_leaving_mid_game_goes_back_to_the_lobby(self, seat):
        host, guest = self.playing(seat, "cat")
        host.send("hangman_leave_room")
        left = guest.last("hangman_player_left")
        assert left["host_id"] == guest.id and left["state"] == "WAITING"
        assert left["players"][0]["is_host"]
        guest.close()                                  # closing the tab leaves too
        assert host.code not in hangman_rooms

    def test_leaving_the_lobby(self, seat):
        host, guest, third = self.table(seat, "Ann", "Bo", "Cy")
        third.send("hangman_leave_room")
        assert host.last("hangman_player_left")["host_id"] == host.id
        host.send("hangman_leave_room")                # nothing was being played
        assert guest.last("hangman_player_left")["host_id"] == guest.id


# --- Roulette --------------------------------------------------------------

class TestRoulette:
    def table(self, seat, *names):
        return sit_down(seat, names, "create_roulette_room", "join_roulette_room",
                        "roulette_room_created", "roulette_room_joined")

    def error(self, s):
        return s.last("roulette_error")["message"]

    @pytest.mark.parametrize("bet,wins,loses", [
        ("red", 1, 2), ("black", 2, 1), ("zero", 0, 5), ("even", 4, 0), ("odd", 5, 4),
        ("low", 18, 19), ("high", 19, 18), ("first12", 12, 13), ("second12", 13, 25),
        ("third12", 36, 24), ("low", 1, 0)])
    def test_what_each_bet_covers(self, bet, wins, loses):
        assert bet_wins(bet, wins, number_color(wins))
        assert not bet_wins(bet, loses, number_color(loses))

    def test_zero_is_green_and_no_even_chance_bet_wins_on_it(self):
        assert number_color(0) == "green"
        assert [b for b in PAYOUTS if bet_wins(b, 0, "green")] == ["zero"]
        assert not bet_wins("anything", 7, "red")

    def test_joining(self, seat):
        ann, bo = self.table(seat, "Ann", "Bo")
        bo.send("join_roulette_room")
        assert self.error(bo) == "Already in this room"
        bo.send("join_roulette_room", room_code="NOPE")
        assert self.error(bo) == "Room not found!"
        bo.send("get_roulette_rooms")
        assert {"code": ann.code, "player_count": 2, "status": "betting"} in bo.last("roulette_rooms_list")["rooms"]

    def test_bets_that_are_refused(self, seat):
        ann, = self.table(seat, "Ann")
        for amount in ("much", None, 0, -5, 1001):
            ann.forget()
            ann.send("place_bet", bet_type="red", bet_amount=amount)
            assert self.error(ann) == "Invalid bet amount"
        ann.send("place_bet", bet_type="banana", bet_amount=5)
        assert self.error(ann) == "Invalid bet type"
        ann.send("place_bet", bet_type="red", bet_amount=5, room_code="NOPE")
        seat().send("place_bet", bet_type="red", bet_amount=5, room_code=ann.code)
        room = roulette_rooms[ann.code]
        assert room["current_bets"] == {} and room["players"][0]["chips"] == 1000
        room["status"] = "spinning"
        ann.send("place_bet", bet_type="red", bet_amount=5)
        assert self.error(ann) == "Betting phase is closed"
        ann.send("spin_wheel")
        assert self.error(ann) == "Not in betting phase"

    def test_a_spin_pays_the_winners(self, seat, monkeypatch):
        from games.roulette import socket_events
        ann, bo = self.table(seat, "Ann", "Bo")
        ann.send("place_bet", bet_type="red", bet_amount=100)
        ann.send("place_bet", bet_type="zero", bet_amount=50)
        assert bo.last("bet_placed")["remaining_chips"] == 850
        bo.send("spin_wheel")
        assert self.error(bo) == "Only the host can spin the wheel"
        ann.send("spin_wheel", room_code="NOPE")
        monkeypatch.setattr(socket_events.random, "randint", lambda a, b: 7)
        ann.send("spin_wheel")
        result = bo.last("wheel_result")
        assert (result["result"], result["color"]) == (7, "red")
        assert result["player_results"] == {ann.id: {"won": 200, "chips": 1050},
                                            bo.id: {"won": 0, "chips": 1000}}
        assert roulette_rooms[ann.code]["current_bets"] == {}

    def test_leaving(self, seat):
        ann, bo = self.table(seat, "Ann", "Bo")
        ann.send("leave_roulette_room", room_code="NOPE")
        ann.send("leave_roulette_room")
        assert bo.last("roulette_player_left")["players"][0]["is_host"]
        assert roulette_rooms[bo.code]["host"] == bo.id
        bo.send("leave_roulette_room")
        assert bo.code not in roulette_rooms


# --- Snake and Ladder ------------------------------------------------------

class TestSnakeAndLadder:
    def table(self, seat, *names):
        return sit_down(seat, names, "create_snake_room", "join_snake_room",
                        "snake_room_created", "snake_room_joined")

    def error(self, s):
        return s.last("snake_error")["message"]

    def test_joining(self, seat):
        ann, bo = self.table(seat, "Ann", "Bo")
        bo.send("join_snake_room")                     # twice is harmless
        assert len(bo.last("snake_room_joined")["players"]) == 2
        late = seat()
        late.send("join_snake_room", room_code="NOPE")
        assert self.error(late) == "Room NOPE not found!"
        ann.send("get_snake_rooms")
        assert ann.code in [r["code"] for r in ann.last("snake_rooms_list")["rooms"]]
        ann.send("start_snake_game")
        late.send("join_snake_room", room_code=ann.code)
        assert self.error(late) == "Game already in progress!"
        full = self.table(seat, *"abcdef")
        late.send("join_snake_room", room_code=full[0].code)
        assert self.error(late) == "Room is full!"

    def test_starting_needs_the_host_and_two_players(self, seat):
        ann, = self.table(seat, "Ann")
        ann.send("start_snake_game", room_code="NOPE")
        assert self.error(ann) == "Room not found!"
        ann.send("start_snake_game")
        assert self.error(ann) == "Need at least 2 players to start!"
        bo = seat()
        bo.send("join_snake_room", room_code=ann.code)
        bo.send("start_snake_game", room_code=ann.code)
        assert self.error(bo) == "Only host can start the game!"

    def test_rolls_that_do_not_count(self, seat):
        ann, bo = self.table(seat, "Ann", "Bo")
        ann.send("snake_roll_dice", roll=6)            # the game has not started
        assert self.error(ann) == "Game is not in a playable state"
        assert snake.snake_rooms[ann.code]["players"][0]["position"] == 0
        ann.send("start_snake_game")
        for roll in (0, 7, "6", True, None):
            ann.forget()
            ann.send("snake_roll_dice", roll=roll)
            assert self.error(ann) == "Invalid dice roll"
        bo.send("snake_roll_dice", roll=3)
        assert self.error(bo) == "Not your turn!"
        bo.send("snake_roll_dice", roll=3, room_code="NOPE")
        assert snake.snake_rooms[ann.code]["current_player"] == 0

    @pytest.mark.parametrize("start,roll,lands,kind", [
        (0, 4, 56, "ladder"), (93, 6, 5, "snake"), (0, 3, 3, None), (97, 5, 97, None)])
    def test_moving(self, seat, start, roll, lands, kind):
        ann, bo = self.table(seat, "Ann", "Bo")
        ann.send("start_snake_game")
        snake.snake_rooms[ann.code]["players"][0]["position"] = start
        ann.send("snake_roll_dice", roll=roll)
        move = bo.last("snake_player_moved")
        assert (move["old_position"], move["new_position"]) == (start, lands)
        assert (move["snake_or_ladder"] or {}).get("type") == kind
        assert bo.last("snake_turn_changed")["current_player"] == bo.id

    def test_reaching_100_wins_and_the_room_is_cleared_later(self, seat, monkeypatch):
        waited = []
        monkeypatch.setattr("time.sleep", waited.append)

        class Now:
            def __init__(self, target, args): self.run = lambda: target(*args)
            def start(self): self.run()
        monkeypatch.setattr(snake.threading, "Thread", Now)
        ann, bo = self.table(seat, "Ann", "Bo")
        ann.send("start_snake_game")
        snake.snake_rooms[ann.code]["players"][0]["position"] = 98
        ann.send("snake_roll_dice", roll=2)
        assert bo.last("snake_game_ended")["winner_name"] == "Ann"
        assert 30 in waited and ann.code not in snake.snake_rooms
        snake.cleanup_room(None, ann.code)             # already gone: no error

    def test_a_code_in_use_is_not_reused(self, monkeypatch):
        monkeypatch.setitem(snake.snake_rooms, "TAKEN1", {})
        assert snake.generate_room_code() != "TAKEN1"

    def test_leaving(self, seat):
        ann, bo, cy = self.table(seat, "Ann", "Bo", "Cy")
        ann.send("start_snake_game")
        ann.send("snake_roll_dice", roll=1)            # Bo is on turn
        ann.send("leave_snake_room")
        room = snake.snake_rooms[bo.code]
        assert room["host"] == bo.id and room["players"][room["current_player"]]["id"] == bo.id
        assert cy.last("snake_player_left")["player_name"] == "Ann"
        seat().send("leave_snake_room", room_code=bo.code)     # a stranger
        assert len(room["players"]) == 2
        bo.close()                                     # closed tab, on their turn
        assert cy.last("snake_turn_changed")["current_player"] == cy.id
        cy.send("leave_snake_room")
        assert cy.code not in snake.snake_rooms
        cy.send("leave_snake_room")


# --- Tambola ---------------------------------------------------------------

class TestTambola:
    @pytest.fixture
    def game(self, web, seat):  # noqa: F811
        """Two players who joined over the web address, each on a socket."""
        client = web[0].test_client()
        made = client.post("/tambola/create", json={"player_name": "Ann"}).get_json()
        host, guest = seat(), seat()
        host.code = guest.code = made["game_id"]
        host.id = made["player_id"]
        guest.id = client.post(f"/tambola/join/{made['game_id']}", json={"player_name": "Bo"}).get_json()["player_id"]
        for s in (host, guest):
            self.send(s, "tambola_join")
        return host, guest

    def send(self, s, event, **data):
        s.send(event, **{"game_id": s.code, "player_id": s.id, **data})

    def error(self, s):
        return s.last("tambola_error")["message"]

    def model(self, s):
        return tambola_games[s.code]

    def test_the_web_addresses(self, web, monkeypatch):  # noqa: F811
        client = web[0].test_client()
        assert client.get("/tambola/").status_code == 200
        assert client.post("/tambola/join/NOPE").status_code == 404
        made = client.post("/tambola/create", json=[1]).get_json()
        code = made["game_id"]
        assert sum(n is not None for row in made["ticket"]["grid"] for n in row) == 15
        claim = {"game_id": code, "player_id": made["player_id"]}
        assert client.post("/tambola/claim", json={**claim, "game_id": "NOPE"}).status_code == 404
        assert client.post("/tambola/claim", json={**claim, "win_type": "x"}).status_code == 400
        assert client.post("/tambola/claim", json={**claim, "win_type": "early_5"}).get_json()["verified"] is False
        monkeypatch.setattr("games.tambola.routes.MAX_PLAYERS", 1)
        assert client.post(f"/tambola/join/{code}").get_json()["message"] == "Game is full"
        tambola_games[code].status = "active"
        assert client.post(f"/tambola/join/{code}").get_json()["message"] == "Game already started"

    def test_joining_the_room(self, game, seat):  # noqa: F811
        host, guest = game
        assert host.last("tambola_player_count") == {"player_count": 2}
        self.send(host, "tambola_join", game_id="NOPE")
        assert self.error(host) == "Game not found"
        self.send(host, "tambola_join", player_id="made-up")
        assert self.error(host) == "Join the game first"

    def test_only_the_host_runs_the_game(self, game):
        host, guest = game
        self.send(guest, "tambola_start")
        assert self.error(guest) == "Only the host can start the game"
        self.send(guest, "tambola_call_number")
        assert self.error(guest) == "Only the host can call numbers"
        self.send(host, "tambola_call_number")
        assert self.error(host) == "Game is not active"
        for event in ("tambola_start", "tambola_call_number", "tambola_claim_win"):
            host.forget()
            self.send(host, event, game_id="NOPE")
            assert self.error(host) == "Game not found"
        self.send(guest, "tambola_leave")
        self.send(host, "tambola_start")
        assert self.error(host) == "Need at least 2 players to start"

    def test_calling_all_ninety_numbers(self, game):
        host, guest = game
        self.send(host, "tambola_start")
        for _ in range(90):
            self.send(host, "tambola_call_number")
        called = guest.last("tambola_number_called")
        assert called["remaining"] == 0 and sorted(called["called_numbers"]) == list(range(1, 91))
        self.send(host, "tambola_call_number")
        assert "All 90" in guest.last("tambola_game_over")["message"]
        assert self.model(host).status == "finished"

    def test_only_called_numbers_can_be_marked(self, game):
        host, _ = game
        game_model = self.model(host)
        ticket = game_model.players[host.id]
        mine = next(n for row in ticket.grid for n in row if n)
        self.send(host, "tambola_mark_number", number=mine)
        assert not ticket.marked                       # or the whole ticket could be filled in
        game_model.called_numbers.append(mine)
        for bad in ("5", True, None):
            self.send(host, "tambola_mark_number", number=bad)
        self.send(host, "tambola_mark_number", number=mine, game_id="NOPE")
        self.send(host, "tambola_mark_number", number=mine, player_id="made-up")
        assert not ticket.marked
        self.send(host, "tambola_mark_number", number=mine)
        assert host.last("tambola_mark_confirmed") == {"number": mine}

    def test_prizes(self, game):
        host, guest = game
        self.send(host, "tambola_claim_win", win_type="jackpot")
        assert self.error(host) == "Invalid win type"
        self.send(host, "tambola_claim_win", win_type="top_line")
        assert host.last("tambola_win_rejected")["win_type"] == "top_line"
        ticket = self.model(host).players[host.id]
        ticket.marked = {n for row in ticket.grid for n in row if n}
        for prize in ("early_5", "top_line", "middle_line", "bottom_line"):
            self.send(host, "tambola_claim_win", win_type=prize)
            assert guest.last("tambola_win_announced") == {
                "player_name": "Ann", "win_type": prize, "verified": True}
        self.send(guest, "tambola_claim_win", win_type="top_line")
        assert self.error(guest) == "This prize has already been claimed!"
        assert "tambola_game_over" not in guest.heard()
        self.send(host, "tambola_claim_win", win_type="full_house")
        wins = guest.last("tambola_game_over")["wins"]
        assert set(wins.values()) == {"Ann"} and len(wins) == 5

    def test_leaving(self, game):
        host, guest = game
        self.send(host, "tambola_leave", game_id="NOPE")
        self.send(host, "tambola_leave", player_id="made-up")
        assert len(self.model(host).players) == 2
        self.send(host, "tambola_leave")
        self.send(guest, "tambola_leave")
        assert host.code not in tambola_games

    def test_a_claim_nobody_can_make(self):
        from games.tambola.game_logic import call_next_number, generate_ticket, verify_win
        from games.tambola.models import TambolaGame, WinType
        ticket = generate_ticket("t", "p")
        model = TambolaGame("G", "p", players={"p": ticket})
        assert verify_win(model, "stranger", WinType.EARLY_5) is False
        assert verify_win(model, "p", "four_corners") is False
        assert ticket.mark_number(91) is False
        assert model.name_of("p") == "A player"
        model.available_numbers = set()
        assert call_next_number(model) is None

    def test_tickets_are_always_valid(self):
        from games.tambola.game_logic import generate_ticket
        for seed in range(200):
            random.seed(seed)
            grid = generate_ticket("t", "p").grid
            assert [sum(n is not None for n in row) for row in grid] == [5, 5, 5]
            for col in range(9):
                column = [row[col] for row in grid if row[col]]
                assert column == sorted(set(column))
                assert all(min(n // 10, 8) == col for n in column)


# --- Trivia ----------------------------------------------------------------

QUESTION = {"question": "Largest planet?", "options": ["Mars", "Jupiter", "Venus", "Earth"],
            "correct_answer": 1, "explanation": "By far."}


class TestTrivia:
    @pytest.fixture(autouse=True)
    def writer(self, monkeypatch):
        """Stands in for the paid question writer; ``self.answers`` is what it says."""
        from games import llm_json
        self.answers = [QUESTION]

        def write(prompt):
            if isinstance(self.answers, Exception):
                raise self.answers
            return self.answers, "test"
        monkeypatch.setattr(llm_json, "json_items", write)

    def table(self, seat, *names):
        host = seat()
        host.send("create_trivia_room", player_name=names[0])
        host.code = host.last("room_created")["room_code"]
        table = [host]
        for name in names[1:]:
            guest = seat()
            guest.code = host.code
            guest.send("join_trivia_room", player_name=name)
            guest.last("room_joined")
            table.append(guest)
        for s in table:
            s.forget()
        return table

    def error(self, s):
        return s.last("error")["message"]

    def test_joining(self, seat):
        ann, bo = self.table(seat, "Ann", "Bo")
        bo.send("join_trivia_room")
        assert self.error(bo) == "You are already in this room!"
        sam = seat()
        sam.send("join_trivia_room", room_code="NOPE")
        assert self.error(sam) == "Room not found!"
        sam.send("join_trivia_room", room_code=ann.code, player_name="Ann")
        joined = sam.last("room_joined")
        assert joined["player_name"] == "Ann 2"
        assert all("sid" not in p for p in joined["players"])
        assert len(ann.last("player_joined")["players"]) == 3
        self.table(seat, "x")
        fourth, fifth = seat(), seat()
        fourth.send("join_trivia_room", room_code=ann.code)
        fifth.send("join_trivia_room", room_code=ann.code)
        assert self.error(fifth) == "Room is full!"

    def test_the_list_shows_rooms_that_can_be_joined(self, seat):
        ann, = self.table(seat, "Ann")
        ann.send_nothing("get_trivia_rooms")
        assert ann.code in [r["code"] for r in ann.last("rooms_list")["rooms"]]

    def test_a_whole_game(self, seat):
        ann, bo = self.table(seat, "Ann", "Bo")
        bo.send("start_trivia_game")
        assert self.error(bo) == "Only the host can start the game!"
        ann.send("start_trivia_game", room_code="NOPE")
        assert self.error(ann) == "Room not found!"
        ann.send("start_trivia_game", topic="Space", difficulty="hard", question_count=3)
        start = bo.last("game_starting")
        assert (start["topic"], start["difficulty"], start["question_count"]) == ("Space", "hard", 1)
        ann.forget()
        ann.send("start_trivia_game")                  # already running: ignored
        assert ann.heard() == []
        late = seat()
        late.send("join_trivia_room", room_code=ann.code)
        assert self.error(late) == "Game already started!"
        bo.send("answer_submitted", score=30)
        for bad in ("50", True, None):
            bo.send("answer_submitted", score=bad)
        bo.send("answer_submitted", score=99, room_code="NOPE")
        late.send("answer_submitted", score=99, room_code=ann.code)
        assert ann.last("score_update")["scores"] == {"Ann": 0, "Bo": 30}
        late.send("game_finished", room_code=ann.code)
        bo.send("game_finished", room_code="NOPE")
        assert "game_ended" not in ann.heard()
        bo.send("game_finished")
        assert ann.last("game_ended")["final_scores"] == {"Ann": 0, "Bo": 30}

    def test_when_no_questions_can_be_written_the_room_can_try_again(self, seat):
        ann, = self.table(seat, "Ann")
        self.answers = RuntimeError("out of credit")
        ann.send("start_trivia_game")
        assert self.error(ann) == "Failed to generate questions. Please try again."
        assert trivia_rooms[ann.code]["status"] == "waiting"

    def test_one_address_cannot_order_quizzes_without_end(self, seat, monkeypatch):
        from games.trivia import socket_events
        ann, = self.table(seat, "Ann")
        monkeypatch.setattr(socket_events.quiz_requests, "hit", lambda key: False)
        ann.send("start_trivia_game")
        assert self.error(ann).startswith("Too many quizzes")

    @pytest.mark.parametrize("how", ["leave", "close"])
    def test_leaving(self, seat, how):
        ann, bo, cy = self.table(seat, "Ann", "Bo", "Cy")

        def go(s):
            s.close() if how == "close" else s.send("leave_trivia_room")
        ann.send("leave_trivia_room", room_code="NOPE")
        seat().send("leave_trivia_room", room_code=ann.code)
        go(ann)
        room = trivia_rooms[bo.code]
        assert room["host"] == "Bo" and room["players"]["Bo"]["is_host"]
        assert len(cy.last("player_left")["players"]) == 2
        go(cy)
        assert room["host"] == "Bo"
        go(bo)
        assert bo.code not in trivia_rooms

    def test_the_web_address(self, web):  # noqa: F811
        client = web[0].test_client()
        assert client.get("/trivia/").status_code == 200
        broken = [{"question": "?"}, "text", {**QUESTION, "correct_answer": 9}, {**QUESTION, "options": ["a"]}]
        self.answers = broken + [QUESTION] * 3
        body = client.post("/trivia/generate", json={"topic": "x", "count": 2}).get_json()
        assert body == {"success": True, "questions": [QUESTION] * 2}
        self.answers = broken
        assert client.post("/trivia/generate", json=["not", "a", "dict"]).status_code == 502

    def test_settings_are_cut_to_size(self):
        from games.trivia.routes import quiz_settings
        assert quiz_settings("  a \n b ", "HARD", "7") == ("a b", "hard", 7)
        assert quiz_settings(None, "extreme", float("inf")) == ("general knowledge", "medium", 5)
        assert quiz_settings("x" * 200, None, 500) == ("x" * 80, "medium", 20)
