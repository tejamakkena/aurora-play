"""Mafia (over its socket) and the two browser games played over plain web
requests, Memory and Tic Tac Toe."""

from datetime import datetime

import pytest

from games.mafia.game_logic import MafiaGame, Phase, Role
from games.mafia.routes import mafia_games
from games.memory.game_logic import MemoryGame
from games.memory.routes import active_games as memory_games
from games.tictactoe import models
from games.tictactoe.game_logic import (TicTacToeGame, check_draw, check_winner,
                                        get_ai_move)
from games.tictactoe.routes import active_games as ttt_games
from tests.browser_table import seat, web  # noqa: F401 (fixtures)


# --- Mafia -----------------------------------------------------------------

ROLES = {"mafia": Role.MAFIA, "doctor": Role.DOCTOR, "detective": Role.DETECTIVE,
         "villager": Role.VILLAGER, "villager2": Role.VILLAGER}


class TestMafia:
    @pytest.fixture
    def town(self, seat):  # noqa: F811
        """A started game; ``town["doctor"]`` is the browser of the doctor."""
        players = {}
        for name in ROLES:
            s = seat()
            s.code = "TOWN"
            s.send("mafia_join", player_name=name)
            players[name] = s
        players["mafia"].send("mafia_start")
        game = mafia_games["TOWN"]
        ids = {p["name"]: pid for pid, p in game.players.items()}
        for name, s in players.items():
            s.id = ids[name]
            game.players[s.id]["role"] = ROLES[name]   # dealt at random; fixed here
            s.forget()
        yield players
        mafia_games.pop("TOWN", None)

    def game(self):
        return mafia_games["TOWN"]

    def error(self, s):
        return s.last("mafia_error")["error"]

    def night(self, town, kill=None, save=None, look=None):
        for who, action, target in (("mafia", "kill", kill), ("doctor", "save", save),
                                    ("detective", "investigate", look)):
            if self.game().players.get(town[who].id, {}).get("alive"):
                town[who].send("mafia_night_action", action=action,
                               target=town[target].id if target else None)

    def vote(self, town, target, voters=None):
        town["doctor"].send("mafia_start_voting")
        for name in voters or list(town):
            if self.game().players.get(town[name].id, {}).get("alive"):
                town[name].send("mafia_vote", target=town[target].id)

    def test_joining_and_starting(self, seat):  # noqa: F811
        s = seat()
        s.send("mafia_join", room_code="", player_name="Ann")
        assert self.error(s) == "Missing room code or name"
        for event in ("mafia_start", "mafia_night_action", "mafia_start_voting", "mafia_vote"):
            s.forget()
            s.send(event, room_code="NOPE")
            assert self.error(s) == "Game not found"
        s.code = "LOBBY"
        s.send("mafia_join", player_name="Ann")
        assert s.last("mafia_joined") == {"room_code": "LOBBY"}
        assert s.last("mafia_state")["phase"] == "lobby"
        s.send("mafia_join", player_name="Ann")
        assert self.error(s) == "Already joined"
        s.send("mafia_start")
        assert self.error(s) == "Need at least 4 players"
        s.send("mafia_leave")
        assert "LOBBY" not in mafia_games
        s.send("mafia_leave")

    def test_roles_are_private(self, town):
        self.night(town)
        for name, s in town.items():
            state = s.last("mafia_state")
            assert [p["name"] for p in state["players"] if "role" in p] == [name]

    @pytest.mark.parametrize("players,mafia", [(4, 1), (7, 1), (8, 2), (12, 3)])
    def test_how_many_of_each_role(self, players, mafia):
        game = MafiaGame("x")
        for i in range(players):
            game.add_player(i, f"P{i}")
        assert game.start_game() == {"success": True}
        dealt = [p["role"] for p in game.players.values()]
        assert dealt.count(Role.MAFIA) == mafia
        assert dealt.count(Role.DOCTOR) == dealt.count(Role.DETECTIVE) == 1
        assert game.start_game()["error"] == "Game already started"
        assert game.add_player("late", "Late")["error"] == "Game already started"

    def test_outsiders_cannot_act(self, town, seat):  # noqa: F811
        s = seat()
        s.code = "TOWN"
        for event in ("mafia_start", "mafia_start_voting", "mafia_night_action"):
            s.send(event)
            assert self.error(s) == "You are not in this game"
        self.night(town)
        town["mafia"].send("mafia_start_voting")
        s.send("mafia_vote", target=town["doctor"].id)
        assert self.error(s) == "You are not in this game"
        s.send("mafia_leave")
        assert len(self.game().players) == 5

    def test_each_role_has_one_night_action(self, town):
        for who, action, message in (("mafia", "save", "Mafia can only kill"),
                                     ("doctor", "kill", "Doctor can only save"),
                                     ("detective", "kill", "Detective can only investigate"),
                                     ("villager", "kill", "Villagers have no night action")):
            town[who].send("mafia_night_action", action=action, target=town["doctor"].id)
            assert self.error(town[who]) == message
        town["mafia"].send("mafia_night_action", action="kill", target="nobody")
        assert self.error(town["mafia"]) == "Invalid target"

    def test_a_kill_is_known_in_the_morning(self, town):
        self.night(town, kill="villager", save="doctor", look="mafia")
        state = town["doctor"].last("mafia_state")
        assert state["phase"] == "day"
        assert "villager was killed by the Mafia!" in state["log"]
        assert "investigation_result" not in state

    def test_the_detective_hears_the_answer_in_time_for_the_day(self, town):
        self.night(town, look="mafia")
        assert town["detective"].last("mafia_state")["investigation_result"] == {
            "target": "mafia", "is_mafia": True}
        self.vote(town, "villager2", voters=["mafia", "doctor", "detective", "villager", "villager2"])
        self.night(town, look="doctor")
        assert town["detective"].last("mafia_state")["investigation_result"]["is_mafia"] is False

    def test_saved_and_quiet_nights_are_told_apart(self, town):
        self.night(town, kill="villager", save="villager")
        assert "The Doctor saved someone tonight!" in self.game().game_log
        assert self.game().players[town["villager"].id]["alive"]
        self.vote(town, "villager2")
        self.game().game_log.clear()
        self.night(town)
        assert "Nobody died tonight." in self.game().game_log
        assert "The Doctor saved someone tonight!" not in self.game().game_log

    def test_the_dead_take_no_part(self, town):
        self.night(town, kill="doctor", save="villager")
        dead = town["doctor"]
        town["mafia"].send("mafia_start_voting")
        dead.send("mafia_vote", target=town["mafia"].id)
        assert self.error(dead) == "You are dead"
        town["mafia"].send("mafia_vote", target=dead.id)
        assert self.error(town["mafia"]) == "Invalid target"
        for name in ("mafia", "detective", "villager", "villager2"):
            town[name].send("mafia_vote", target=town["villager"].id)
        dead.send("mafia_night_action", action="save", target=town["mafia"].id)
        assert self.error(dead) == "You are dead"

    def test_actions_at_the_wrong_time(self, town):
        town["mafia"].send("mafia_start_voting")
        assert self.error(town["mafia"]) == "Not day phase"
        town["mafia"].send("mafia_vote", target=town["doctor"].id)
        assert self.error(town["mafia"]) == "Not voting phase"
        self.night(town)
        town["mafia"].send("mafia_night_action", action="kill", target=town["doctor"].id)
        assert self.error(town["mafia"]) == "Not night phase"

    def test_voting_out_the_mafia_wins(self, town):
        self.night(town)
        self.vote(town, "mafia")
        assert town["villager"].last("mafia_game_over") == {"winner": "villagers"}
        assert town["villager"].last("mafia_state")["phase"] == "finished"
        assert "mafia was eliminated! They were a mafia." in self.game().game_log

    def test_winning_at_night_is_announced_too(self, town):
        self.night(town, kill="villager")
        self.vote(town, "villager2")                   # left: mafia, doctor, detective
        assert town["mafia"].last("mafia_state")["phase"] == "night"
        self.night(town, kill="doctor", save="detective")
        for s in town.values():
            assert s.last("mafia_game_over") == {"winner": "mafia"}

    def test_the_vote_count_is_shown_while_voting(self, town):
        self.night(town)
        town["mafia"].send("mafia_start_voting")
        town["mafia"].send("mafia_vote", target=town["doctor"].id)
        assert town["mafia"].last("mafia_vote_confirmed") == {}
        state = self.game().get_game_state(town["doctor"].id)
        assert (state["votes_cast"], state["alive_count"]) == (1, 5)

    # Each of these used to leave the others waiting for good.
    def test_the_night_goes_on_when_the_last_to_act_leaves(self, town):
        town["mafia"].send("mafia_night_action", action="kill", target=town["villager"].id)
        town["doctor"].send("mafia_night_action", action="save", target=town["doctor"].id)
        town["detective"].send("mafia_leave")
        assert town["doctor"].last("mafia_state")["phase"] == "day"

    def test_the_night_survives_its_target_leaving(self, town):
        town["mafia"].send("mafia_night_action", action="kill", target=town["villager"].id)
        town["detective"].send("mafia_night_action", action="investigate", target=town["villager"].id)
        town["villager"].close()
        town["doctor"].send("mafia_night_action", action="save", target=town["doctor"].id)
        state = town["doctor"].last("mafia_state")
        assert state["phase"] == "day" and "Nobody died tonight." in state["log"]
        assert "villager disconnected" in state["log"]

    def test_someone_investigated_can_leave_the_next_day(self, town):
        self.night(town, look="villager")
        town["villager"].send("mafia_leave")
        assert "investigation_result" not in town["detective"].last("mafia_state")

    def test_the_vote_goes_on_when_the_last_voter_leaves(self, town):
        self.night(town)
        self.vote(town, "villager2", voters=["mafia", "doctor", "detective", "villager2"])
        assert town["doctor"].last("mafia_state")["phase"] == "voting"
        town["villager"].send("mafia_leave")
        assert town["doctor"].last("mafia_state")["phase"] == "night"

    def test_votes_for_someone_who_left_do_not_count(self, town):
        self.night(town)
        self.vote(town, "villager", voters=["mafia", "doctor"])
        town["villager"].send("mafia_leave")
        assert self.game().day_votes == {}

    def test_the_mafia_leaving_ends_the_game(self, town):
        self.night(town)
        town["mafia"].send("mafia_leave")
        assert town["doctor"].last("mafia_game_over") == {"winner": "villagers"}
        town["doctor"].send("mafia_leave")             # nothing more to decide
        assert self.game().phase == Phase.FINISHED

    def test_rules_that_no_event_can_reach(self):
        game = MafiaGame("x")
        assert game.resolve_night()["error"] == "Not night phase"
        assert game.resolve_voting()["error"] == "Not voting phase"
        for name, role in ROLES.items():
            game.add_player(name, name)
            game.players[name]["role"] = role
        game.phase = Phase.VOTING
        assert game.resolve_voting() == {"success": True}
        assert "No votes cast. Nobody eliminated." in game.game_log


# --- Memory ----------------------------------------------------------------

def pairs(game):
    """Card positions by symbol."""
    found = {}
    for i, c in enumerate(game.cards):
        found.setdefault(c["symbol"], []).append(i)
    return list(found.values())


class TestMemory:
    @pytest.fixture
    def tab(self, web):  # noqa: F811
        return web[0].test_client                       # each call is another browser

    def create(self, tab, **body):
        client = tab()
        made = client.post("/memory/create", json=body).get_json()
        return client, made["room_code"], made["player_id"]

    def flip(self, client, code, card):
        return client.post(f"/memory/flip/{code}", json={"card_index": card})

    def test_a_room_that_does_not_exist(self, tab):
        c = tab()
        assert c.get("/memory/").status_code == 200
        for path in ("join", "flip", "reset-flipped", "leave"):
            assert c.post(f"/memory/{path}/NOPE").status_code == 404
        assert c.get("/memory/state/NOPE").status_code == 404

    @pytest.mark.parametrize("size", [0, 7, 34, "16", True, None])
    def test_boards_that_cannot_be_made(self, tab, size):
        assert tab().post("/memory/create", json={"grid_size": size}).status_code == 400

    def test_joining(self, tab):
        host, code, host_id = self.create(tab)
        again = host.post(f"/memory/join/{code}").get_json()
        assert again["player_id"] == host_id and len(again["game_state"]["players"]) == 1
        for n in (2, 3, 4):
            assert tab().post(f"/memory/join/{code}").get_json()["player_info"]["name"] == f"Player {n}"
        assert tab().post(f"/memory/join/{code}").status_code == 400
        rooms = host.get("/memory/rooms").get_json()["rooms"]
        assert next(r for r in rooms if r["room_code"] == code)["is_full"]

    def test_strangers_cannot_touch_the_game(self, tab):
        _, code, _ = self.create(tab)
        assert self.flip(tab(), code, 0).status_code == 400
        assert tab().post(f"/memory/leave/{code}").status_code == 400
        assert tab().post(f"/memory/reset-flipped/{code}").status_code == 400

    def test_flips_that_are_refused(self, tab):
        host, code, _ = self.create(tab)
        guest = tab()
        guest.post(f"/memory/join/{code}")
        game = memory_games[code]
        (a, b), (c, d), *_ = pairs(game)
        assert self.flip(host, code, 99).status_code == 400
        assert host.post(f"/memory/flip/{code}", json=[1]).status_code == 400
        assert self.flip(guest, code, a).get_json()["error"] == "Not your turn"
        assert self.flip(host, code, a).get_json()["success"]
        assert self.flip(host, code, a).get_json()["error"] == "Card already flipped"
        self.flip(host, code, c)
        assert "Two cards already flipped" in self.flip(host, code, d).get_json()["error"]
        assert game.flip_card(game.get_current_player_id(), -1)["error"] == "Invalid card index"

    def test_a_miss_passes_the_turn_and_a_match_keeps_it(self, tab):
        host, code, host_id = self.create(tab)
        guest = tab()
        guest_id = guest.post(f"/memory/join/{code}").get_json()["player_id"]
        (a, b), (c, _), *_ = pairs(memory_games[code])
        self.flip(host, code, a)
        assert self.flip(host, code, c).get_json()["match_result"]["matched"] is False
        host.post(f"/memory/reset-flipped/{code}")
        assert host.get(f"/memory/state/{code}").get_json()["game_state"]["current_player"] == guest_id
        self.flip(guest, code, a)
        hit = self.flip(guest, code, b).get_json()["match_result"]
        assert hit["matched"] and hit["score"] == 1
        guest.post(f"/memory/reset-flipped/{code}")    # nothing to turn back over
        state = guest.get(f"/memory/state/{code}").get_json()["game_state"]
        assert state["current_player"] == guest_id and state["cards"][a]["matched"]
        assert self.flip(guest, code, a).get_json()["error"] == "Card already matched"

    def test_the_last_pair_ends_the_game(self, tab):
        host, code, host_id = self.create(tab, grid_size=2)
        self.flip(host, code, 0)
        state = self.flip(host, code, 1).get_json()["game_state"]
        assert state["state"] == "FINISHED" and state["winner"] == host_id

    def test_leaving(self, tab):
        host, code, _ = self.create(tab)
        guest = tab()
        guest.post(f"/memory/join/{code}")
        host.post(f"/memory/leave/{code}")
        assert len(memory_games[code].players) == 1
        guest.post(f"/memory/leave/{code}")
        assert code not in memory_games

    def test_the_turn_after_someone_leaves(self):
        game = MemoryGame("x")
        for name in "abc":
            game.add_player(name)
        assert game.add_player("a")["name"] == "Player 1"      # already in
        game.next_turn()                               # b's turn
        game.flipped_cards = [0]
        assert game.remove_player("a") and game.get_current_player_id() == "b"
        assert game.flipped_cards == [0]
        game.remove_player("b")
        assert game.get_current_player_id() == "c" and game.flipped_cards == []
        assert not game.remove_player("nobody")
        game.remove_player("c")
        assert game.get_current_player_id() is None
        game.next_turn()                               # nobody to move on to
        assert game.current_player_idx == 0

    def test_a_tie_and_an_empty_table(self):
        game = MemoryGame("x")
        game.determine_winner()
        assert game.winner is None
        for i in range(5):
            game.add_player(i)
        assert len(game.players) == 4
        game.determine_winner()
        assert game.winner == "TIE"

    def test_a_check_with_nothing_to_check(self):
        game = MemoryGame("x")
        assert game.check_match()["error"] == "Need 2 cards to check match"
        game.flipped_cards = pairs(game)[0]
        assert game.check_match()["error"] == "Current player left the game"


# --- Tic Tac Toe -----------------------------------------------------------

O, X = "⭕", "❌"


class TestTicTacToe:
    @pytest.fixture
    def table(self, web):  # noqa: F811
        host, guest = web[0].test_client(), web[0].test_client()
        code = host.post("/tictactoe/create").get_json()["room_code"]
        assert guest.post(f"/tictactoe/join/{code}").get_json()["symbol"] == X
        return host, guest, code

    def move(self, client, code, position):
        return client.post(f"/tictactoe/move/{code}", json={"position": position}).get_json()

    def test_a_room_that_does_not_exist(self, web):  # noqa: F811
        c = web[0].test_client()
        assert c.get("/tictactoe/").status_code == 200
        assert c.post("/tictactoe/join/NOPE").status_code == 404
        assert c.post("/tictactoe/move/NOPE").status_code == 404
        assert c.get("/tictactoe/state/NOPE").status_code == 404

    def test_two_players_and_no_more(self, table, web):  # noqa: F811
        host, _, code = table
        assert host.post(f"/tictactoe/join/{code}").get_json()["symbol"] == O
        stranger = web[0].test_client()
        assert stranger.post(f"/tictactoe/move/{code}", json={"position": 0}).status_code == 400
        assert stranger.post(f"/tictactoe/join/{code}").status_code == 400
        rooms = host.get("/tictactoe/rooms").get_json()["rooms"]
        assert next(r for r in rooms if r["room_code"] == code)["is_full"]

    def test_a_game_won(self, table):
        host, guest, code = table
        assert self.move(guest, code, 0)["error"] == "Not your turn"
        for bad in (9, -1, "0", True, None):
            assert self.move(host, code, bad)["error"] == "Invalid position"
        assert host.post(f"/tictactoe/move/{code}", json=[0]).get_json()["error"] == "Invalid position"
        self.move(host, code, 0)
        assert self.move(guest, code, 0)["error"] == "Position already taken"
        for client, position in ((guest, 3), (host, 1), (guest, 4), (host, 2)):
            self.move(client, code, position)
        state = guest.get(f"/tictactoe/state/{code}").get_json()["game_state"]
        assert state["winner"] == O and state["state"] == "FINISHED"
        assert self.move(guest, code, 5)["error"] == "Game over"

    def test_a_draw_and_a_fresh_start(self):
        game = TicTacToeGame("x")
        game.add_player("a"), game.add_player("b")
        assert game.add_player("c") is None
        for i, position in enumerate((0, 1, 2, 4, 3, 5, 7, 6, 8)):
            game.make_move("ab"[i % 2], position)
        assert game.is_draw and game.winner is None and game.state == "FINISHED"
        game.initialize_game()
        assert game.board == [""] * 9 and game.state == "WAITING" and not game.is_draw

    def test_the_helpers(self):
        assert check_winner(["X", "X", "X"] + [""] * 6) == "X"
        assert check_winner([None] * 9) is None
        assert check_draw(list("XOXXOOOXX")) and not check_draw(["X"] + [""] * 8)
        assert get_ai_move(["O", "O", "", "X", "X", "", "", "", ""], "O") == 2     # wins
        assert get_ai_move(["X", "X", "", "O", "", "", "", "", ""], "O") == 2      # blocks
        assert get_ai_move([""] * 9, "X") in range(9)
        with pytest.raises(ValueError):
            get_ai_move(list("XOXXOOOXX"), "X")

    def test_the_records(self):
        now = datetime(2026, 1, 2)
        player = models.Player("p", "Ann", "X", wins=1)
        move = models.GameMove("p", 4, "X", now)
        session = models.GameSession("R", {"p": player}, [move], created_at=now)
        assert session.to_dict() == {
            "room_code": "R", "winner": None, "is_draw": False, "finished_at": None,
            "created_at": "2026-01-02T00:00:00",
            "players": {"p": {"id": "p", "username": "Ann", "symbol": "X", "wins": 1, "losses": 0, "draws": 0}},
            "moves": [{"player_id": "p", "position": 4, "symbol": "X", "timestamp": "2026-01-02T00:00:00"}]}
        assert models.GameSession("R", {}, [], finished_at=now).to_dict()["finished_at"] == "2026-01-02T00:00:00"
        for count, status, joinable in ((1, "WAITING", True), (2, "WAITING", False), (1, "PLAYING", False)):
            info = models.RoomInfo("R", count, 2, status, now)
            assert info.is_joinable is joinable and info.to_dict()["is_full"] is (count == 2)


# --- Snake and Ladder's web addresses --------------------------------------

def test_snake_and_ladder_web_addresses(web):  # noqa: F811
    client = web[0].test_client()
    made = client.post("/snake/create").get_json()
    assert made["success"] and len(made["room_code"]) == 6
    joined = client.post("/snake/join/ABC").get_json()
    assert joined["room_code"] == "ABC" and joined["player_id"] != made["player_id"]
    assert client.post("/snake/roll/ABC").status_code == 400
