"""The browser games with a connection of their own, through their real socket
events: Pong, Road Fighter, Stick Fight, Connect 4 and Digit Guess."""

import pytest

from games.connect4.socket_events import check_winner, connect4_rooms
from games.digit_guess.socket_events import digit_guess_rooms
from games.pong.socket_events import pong_rooms
from games.roadfighter.socket_events import roadfighter_rooms
from games.stickfight.socket_events import stickfight_rooms
from tests.browser_table import seat, sit_down, web  # noqa: F401 (fixtures)


def table(seat, game, *names):
    return sit_down(seat, names, "create_room", "join_room", "room_created", "room_joined",
                    namespace=f"/{game}", game_type=game)


def error(s):
    return s.last("error")["message"]


# --- the three real-time games, which share a lobby ------------------------

ROOMS = {"pong": pong_rooms, "roadfighter": roadfighter_rooms, "stickfight": stickfight_rooms}
SEATS = {"pong": 2, "roadfighter": 4, "stickfight": 4}


@pytest.mark.parametrize("game", ROOMS)
class TestLobby:
    def test_events_meant_for_another_game_are_ignored(self, seat, game):
        host, = table(seat, game, "Ann")
        stranger = seat(f"/{game}")
        before = len(ROOMS[game])
        for event in ("create_room", "join_room", "start_game", "leave_room"):
            stranger.send(event, room_code=host.code, game_type="chess")
        assert stranger.heard() == [] and len(ROOMS[game]) == before
        assert len(ROOMS[game][host.code]["players"]) == 1

    def test_joining(self, seat, game):
        everyone = table(seat, game, *"abcd"[:SEATS[game]])
        late = seat(f"/{game}")
        late.send("join_room", game_type=game, room_code="NOPE")
        assert error(late) == "Room not found!"
        late.send("join_room", game_type=game, room_code=everyone[0].code)
        assert error(late) == "Room is full!"
        if game != "pong":                             # which needs both its seats taken to start
            everyone[-1].send("leave_room", game_type=game)
        everyone[0].send("start_game", game_type=game)
        late.send("join_room", game_type=game, room_code=everyone[0].code)
        assert "already" in error(late)

    def test_starting(self, seat, game):
        host, guest = table(seat, game, "Ann", "Bo")
        guest.send("start_game", game_type=game)
        assert error(guest) == "Only host can start!"
        guest.send("start_game", game_type=game, room_code="NOPE")
        assert error(guest) == "Room not found"
        host.send("start_game", game_type=game)
        assert [p["name"] for p in guest.last("game_started")["players"]] == ["Ann", "Bo"]
        assert ROOMS[game][host.code]["status"] == "playing"

    def test_playing_alone(self, seat, game):
        host, = table(seat, game, "Ann")
        host.send("start_game", game_type=game)
        if game == "roadfighter":                      # a race against the clock
            assert "game_started" in host.heard()
        else:
            assert error(host).startswith("Need")

    def test_leaving(self, seat, game):
        host, guest = table(seat, game, "Ann", "Bo")
        host.send("leave_room", game_type=game, room_code="NOPE")
        host.send("leave_room", game_type=game)
        assert [p["name"] for p in guest.last("player_left")["players"]] == ["Bo"]
        guest.send("leave_room", game_type=game)
        assert host.code not in ROOMS[game]


@pytest.mark.parametrize("game", ["roadfighter", "stickfight"])
def test_a_place_that_was_left_is_filled_first(seat, game):  # noqa: F811
    """Counting heads gave the newcomer the same colour as the last player."""
    _, bo, *_ = table(seat, game, "Ann", "Bo", "Cy")
    bo.send("leave_room", game_type=game)
    late = seat(f"/{game}")
    late.send("join_room", game_type=game, room_code=bo.code)
    assert late.last("room_joined")["your_index"] == 1
    players = ROOMS[game][bo.code]["players"]
    assert len({p["index"] for p in players}) == len({p["color"] for p in players}) == 3


# What each game passes on: who may send it, what goes in, and who hears it.
FROM_ANYONE = [
    ("pong", "pong_paddle_update", {"side": "left", "y": 5}),
    ("roadfighter", "rf_player_update",
     {"x": 1, "lane": 2, "health": 3, "score": 4, "alive": True}),
    ("stickfight", "sf_player_state",
     {"x": 1, "y": 2, "vx": 3, "vy": 4, "facing": 1, "state": "run", "health": 90, "attacking": False}),
]
FROM_THE_HOST = [
    ("pong", "pong_ball_update", {"ball": {"x": 1}, "score": {"left": 1, "right": 0}, "paddles": {"left": 2}}, None),
    ("pong", "pong_game_over", {"winner": "left", "score": {"left": 5, "right": 2}}, "finished"),
    ("roadfighter", "rf_obstacles", {"obstacles": [{"x": 1}], "scroll_y": 7}, None),
    ("roadfighter", "rf_game_over", {"results": [{"name": "Ann"}]}, "finished"),
    ("stickfight", "sf_attack_hit",
     {"attacker_id": "a", "victim_id": "b", "damage": 5, "victim_health": 95}, None),
    ("stickfight", "sf_game_over",
     {"winner_id": "a", "winner_name": "Ann", "scores": {"a": 3}}, "finished"),
]


@pytest.mark.parametrize("game,event,payload", FROM_ANYONE)
def test_a_player_s_moves_reach_the_others(seat, game, event, payload):  # noqa: F811
    host, guest = table(seat, game, "Ann", "Bo")
    stranger = seat(f"/{game}")
    stranger.send(event, room_code=host.code, **payload)
    guest.send(event, room_code="NOPE", **payload)
    assert host.heard() == []
    guest.send(event, **payload)
    heard = host.last(event)
    assert {k: heard[k] for k in payload} == payload
    assert heard.get("player_id", guest.id) == guest.id


@pytest.mark.parametrize("game,event,payload,status", FROM_THE_HOST)
def test_only_the_host_decides_what_happened(seat, game, event, payload, status):  # noqa: F811
    host, guest = table(seat, game, "Ann", "Bo")
    guest.send(event, **payload)
    host.send(event, room_code="NOPE", **payload)
    assert guest.heard() == [] and ROOMS[game][host.code]["status"] == "waiting"
    host.send(event, **payload)
    assert guest.last(event) == payload
    assert ROOMS[game][host.code]["status"] == (status or "waiting")


# --- Connect 4 -------------------------------------------------------------

def board(*rows):
    """A board drawn as text, the last row at the bottom."""
    empty = ["." * 7] * (6 - len(rows))
    names = {"r": "red", "y": "yellow", ".": None}
    return [[names[c] for c in row] for row in empty + list(rows)]


class TestConnect4:
    def started(self, seat):
        host, guest = table(seat, "connect4", "Ann", "Bo")
        host.send("start_game")
        return host, guest

    def drop(self, s, column):
        s.send("make_move", column=column)

    @pytest.mark.parametrize("rows,cells", [
        (["rrrr..."], [(5, 0), (5, 1), (5, 2), (5, 3)]),
        (["...yyyy"], [(5, 3), (5, 4), (5, 5), (5, 6)]),
        (["r......"] * 4, [(2, 0), (3, 0), (4, 0), (5, 0)]),
        (["r......", "yr.....", "yyr....", "yyyr..."], [(2, 0), (3, 1), (4, 2), (5, 3)]),
        (["......r", ".....ry", "....ryy", "...ryyy"], [(2, 6), (3, 5), (4, 4), (5, 3)])])
    def test_four_in_a_row_any_way(self, rows, cells):
        assert check_winner(board(*rows))[1] == cells

    def test_three_is_not_four(self):
        assert check_winner(board("rrryrrr")) == (None, [])

    def test_events_that_are_refused(self, seat):
        host, guest = table(seat, "connect4", "Ann", "Bo")
        seat("/connect4").send("create_room", game_type="chess")
        late = seat("/connect4")
        for event in ("join_room", "start_game", "make_move"):
            late.send(event, room_code="NOPE", column=1)
            assert error(late).startswith("Room not found")
        late.send("join_room", room_code=host.code)
        assert error(late) == "Room is full!"
        guest.send("start_game")
        assert error(guest) == "Only host can start the game!"
        self.drop(host, 0)
        assert error(host) == "The game is not running"
        host.send("start_game")
        host.send("start_game")
        assert error(host) == "Game already in progress!"
        late.send("join_room", room_code=host.code)
        assert error(late) == "Game already in progress!"
        for bad in (-1, 7, "3", True, None):
            host.forget()
            self.drop(host, bad)
            assert error(host) == "Invalid column!"
        late.send("make_move", room_code=host.code, column=1)
        assert error(late) == "Player not found"
        self.drop(guest, 1)
        assert error(guest) == "Not your turn!"

    def test_starting_alone(self, seat):
        host, = table(seat, "connect4", "Ann")
        host.send("start_game")
        assert error(host) == "Need 2 players to start!"

    def test_a_game_won_and_played_again(self, seat):
        host, guest = self.started(seat)
        for _ in range(3):
            self.drop(host, 0)
            self.drop(guest, 1)
        assert guest.last("move_made")["current_turn"] == "red"
        self.drop(host, 0)
        end = guest.last("game_over")
        assert end["winner"] == "red" and end["reason"] == "connect4" and len(end["winning_cells"]) == 4
        guest.forget()
        self.drop(host, 0)                             # it is over
        assert guest.heard() == []
        host.send("start_game")
        assert guest.last("game_started")["board"] == board()

    def test_a_full_column_and_a_draw(self, seat):
        host, _ = self.started(seat)
        room = connect4_rooms[host.code]
        room["board"] = board(".ryryry", "yryryry", "ryryryr", "ryryryr", "yryryry", "yryryry")
        self.drop(host, 1)
        assert error(host) == "Column is full!"
        self.drop(host, 0)
        assert host.last("game_over") == {"winner": "draw", "winning_cells": [], "reason": "board_full"}

    def test_leaving(self, seat):
        host, guest = table(seat, "connect4", "Ann", "Bo")
        host.send("leave_room", room_code="NOPE")
        host.send("leave_room")
        assert [p["name"] for p in guest.last("player_left")["players"]] == ["Bo"]
        guest.send("leave_room")
        assert host.code not in connect4_rooms


# --- Digit Guess -----------------------------------------------------------

class TestDigitGuess:
    def playing(self, seat, first="1234", second="5678"):
        host, guest = table(seat, "digit_guess", "Ann", "Bo")
        host.send("start_game")
        host.send("set_secret_number", secret_number=first)
        guest.send("set_secret_number", secret_number=second)
        return host, guest

    def test_the_lobby(self, seat):
        host, = table(seat, "digit_guess", "Ann")
        host.send("start_game")
        assert error(host) == "Need 2 players to start!"
        guest = seat("/digit_guess")
        guest.send("create_room", game_type="chess")
        assert guest.heard() == []
        for event in ("join_room", "start_game", "set_secret_number", "make_guess"):
            guest.send(event, room_code="NOPE")
            assert error(guest).startswith("Room not found")
        guest.code = host.code
        guest.send("join_room", player_name="Bo")
        guest.send("start_game")
        assert error(guest) == "Only host can start the game!"
        late = seat("/digit_guess")
        late.send("join_room", room_code=host.code)
        assert error(late) == "Room is full!"
        host.send("start_game")
        late.send("join_room", room_code=host.code)
        assert error(late) == "Game already in progress!"

    def test_the_secret_is_never_sent_to_the_other_player(self, seat):
        host, guest = self.playing(seat)
        for s in (host, guest):
            started = s.last("guessing_phase_started")
            assert started["players"] and all("secret_number" not in p for p in started["players"])
        assert host.last("number_set") == {"success": True, "all_ready": False}
        host.send("make_guess", guess="5555")
        assert "5678" not in str([guest.heard(), host.last("guess_made")])

    def test_choosing_a_number(self, seat):
        host, _ = table(seat, "digit_guess", "Ann", "Bo")
        host.send("set_secret_number", secret_number="1234")
        assert error(host) == "Numbers are not being set right now"
        host.send("start_game")
        for bad in ("123", "12a4", None):
            host.forget()
            host.send("set_secret_number", secret_number=bad)
            assert error(host).startswith("Number must")
        host.send("set_secret_number", secret_number=4321)      # a number is as good as text
        assert host.last("number_set")["success"]
        stranger = seat("/digit_guess")
        stranger.send("set_secret_number", room_code=host.code, secret_number="1234")
        assert error(stranger) == "Player not found"

    def test_guessing(self, seat):
        host, guest = self.playing(seat)
        guest.send("make_guess", guess="1234")
        assert error(guest) == "Not your turn!"
        host.send("make_guess", guess="x")
        assert error(host).startswith("Number must")
        host.send("make_guess", guess="5876")
        made = guest.last("guess_made")
        assert made["feedback"] == {"correct_digits": 4, "correct_positions": 2}
        assert made["current_turn"] == guest.id
        guest.send("make_guess", guess="1234")
        end = host.last("game_over")
        assert end["winner_name"] == "Bo"
        assert end["secret_numbers"] == {host.id: "1234", guest.id: "5678"}
        host.send("make_guess", guess="5678")
        assert error(host) == "Game is not in the guessing phase"

    def test_a_second_game_does_not_keep_the_old_numbers(self, seat):
        host, guest = self.playing(seat)
        host.send("make_guess", guess="5678")
        guest.forget()
        host.send("start_game")
        host.send("set_secret_number", secret_number="1111")
        assert host.last("number_set")["all_ready"] is False
        assert "guessing_phase_started" not in guest.heard()
        assert digit_guess_rooms[host.code]["guesses"] == {host.id: [], guest.id: []}

    def test_leaving(self, seat):
        host, guest = self.playing(seat)
        guest.send("leave_room", room_code="NOPE")
        guest.send("leave_room")
        assert [p["name"] for p in host.last("player_left")["players"]] == ["Ann"]
        host.send("make_guess", guess="5678")
        assert error(host) == "Opponent not found"
        host.send("leave_room")
        assert host.code not in digit_guess_rooms
