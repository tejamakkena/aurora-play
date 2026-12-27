"""The live TV room when things go wrong: the wrong person asks, the moment has
passed, the message is junk, a game crashes, everybody walks away."""

import time
from types import SimpleNamespace

import pytest

from app import create_app
from games import content_service, feedback, game_night, profiles, room_resume, show_host, teams, voice
from games.native_hub import bots, broadcast, socket_events
from games.native_hub.engines._placeholder import PlaceholderEngine
from games.native_hub.engines import content_packs
from utils import client_input, flood, legacy_socket
from utils.room_manager import Player, Room, RoomState, ServerFull, rooms

NS = "/native"


@pytest.fixture(scope="module")
def built():
    app, socketio = create_app("development")
    app.config["TESTING"] = True
    return app, socketio


class Table:
    """A TV, its room, and the phones that joined."""

    def __init__(self, built):
        self.app, self.io = built
        self.opened = []
        self.tv = self.connect()
        self.phones = []

    def connect(self):
        c = self.io.test_client(self.app, namespace=NS)
        self.opened.append(c)
        return c

    def open(self, game="connect4", phones=2):
        self.send(self.tv, "create_room", roomCode=None, gameID=game, hostName="TV", hostID="tv-id")
        self.code = self.last(self.tv, "room_joined")["room"]["code"]
        for i in range(phones):
            self.phones.append(self.join(f"dev-{i}", f"P{i}", seatKey=f"{i}" * 32))
        self.quiet()
        return self

    def join(self, pid, name="Guest", **extra):
        c = self.connect()
        self.send(c, "join_room", playerName=name, playerID=pid, isTV=False, **extra)
        return c

    def send(self, client, event, **data):
        if data.get("roomCode", "") is None:
            del data["roomCode"]
        else:
            data.setdefault("roomCode", getattr(self, "code", None))
        client.emit(event, data, namespace=NS)

    def events(self, client, name=None):
        return [e["args"][0] for e in client.get_received(NS) if name is None or e["name"] == name]

    def last(self, client, name):
        found = self.events(client, name)
        assert found, f"expected {name}"
        return found[-1]

    def quiet(self):
        for c in self.opened:
            if c.is_connected(NS):
                c.get_received(NS)

    @property
    def room(self) -> Room:
        return rooms.get(self.code)

    def begin(self):
        self.send(self.tv, "start_game")
        self.send(self.tv, "begin_game")
        self.quiet()
        return self


@pytest.fixture
def table(built, monkeypatch):
    rooms.clear()
    monkeypatch.setattr(socket_events, "start_pump", lambda *a: None)     # no clock running behind a test
    t = Table(built)
    yield t
    for c in t.opened:
        if c.is_connected(NS):
            c.disconnect(namespace=NS)
    rooms.clear()


# --- every event, sent by the wrong person or at the wrong time --------------

ALL_EVENTS = ["create_room", "restore_room", "join_room", "add_bot", "remove_bot", "set_content_pack",
              "set_topic", "set_option", "set_custom_questions", "start_night", "next_game", "begin_party",
              "restore_seen", "cheer", "game_feedback", "end_night", "set_teams", "move_to_team",
              "clear_teams", "player_ready", "start_game", "begin_game", "game_action", "claim_mic",
              "voice_state", "voice_transcript", "voice_verdict"]


@pytest.mark.parametrize("event", ALL_EVENTS)
def test_a_flood_from_one_phone_is_ignored(table, monkeypatch, event):
    table.open()
    monkeypatch.setattr(socket_events, "ACTION_BURST", 0)
    before = table.room.to_json()
    table.send(table.tv, event, gameID="connect4", botID="b", playerID="dev-0", isTV=True)
    assert table.events(table.tv) == []
    assert table.room.to_json()["players"] == before["players"]


#: What a phone or TV hears when it names a room that is not there.
NO_ROOM = {"start_game": "ROOM_NOT_FOUND", "begin_game": "ROOM_NOT_FOUND", "game_action": "ROOM_CLOSED",
           "join_room": "ROOM_NOT_FOUND", "restore_room": "ROOM_NOT_FOUND"}


@pytest.mark.parametrize("event", [e for e in ALL_EVENTS if e != "create_room"] + ["leave_room"])
def test_a_room_that_is_not_there(table, event):
    table.send(table.tv, event, roomCode="ABCDEF", playerID="dev-0", botID="b")
    errors = [e.get("code") for e in table.events(table.tv)]
    assert errors == ([NO_ROOM[event]] if event in NO_ROOM else [])


@pytest.mark.parametrize("event", ["join_room", "restore_room"])
def test_a_code_that_is_not_a_code(table, event):
    table.send(table.tv, event, roomCode="?")
    assert table.last(table.tv, "error")["code"] == "INVALID_CODE"


HOST_ONLY = ["add_bot", "remove_bot", "set_content_pack", "set_topic", "set_option", "set_custom_questions",
             "start_night", "next_game", "begin_party", "cheer", "end_night", "set_teams", "clear_teams",
             "start_game"]


@pytest.mark.parametrize("event", HOST_ONLY)
def test_a_guest_cannot_do_what_the_host_does(table, event):
    table.open()
    guest = table.phones[1]
    table.send(guest, event, botID="bot-1")
    assert table.last(guest, "error")["code"] == "NOT_HOST"


@pytest.mark.parametrize("event", ["set_content_pack", "set_topic", "set_option", "set_custom_questions",
                                   "start_night", "next_game", "set_teams", "clear_teams", "move_to_team",
                                   "start_game", "game_feedback", "begin_party", "cheer"])
def test_too_late_once_the_game_is_on(table, event):
    table.open().begin()
    before = table.room.to_json()
    table.send(table.tv, event, contentPack="te", topic="Space", key="rounds", value="3", questions=[],
               playlist=["trivia"], count=3, playerID="dev-0", teamID="t1", verdict="up")
    after = table.room.to_json()
    for changing in ("resume",):
        before.pop(changing, None), after.pop(changing, None)
    assert after == before


def test_the_hosts_own_phone_may_run_the_lobby(table):
    table.open("trivia")
    host = table.phones[0]
    table.send(host, "set_topic", topic="  Space  ")
    assert table.room.topic == "Space"
    table.send(host, "set_content_pack", contentPack="te")
    assert table.room.content_pack == "te"
    table.send(host, "add_bot")
    bot = next(p for p in table.room.players if p.is_bot)
    table.send(host, "remove_bot", botID="nobody")
    assert bot in table.room.players
    table.send(host, "remove_bot", botID=bot.id)
    assert bot not in table.room.players


# --- opening, restoring, joining ---------------------------------------------

def test_a_language_list_that_cannot_be_read(monkeypatch):
    assert socket_events._valid_pack(" TE ") == "te" and socket_events._valid_pack("xx") == "en"
    monkeypatch.delattr(content_packs, "PACKS")
    assert socket_events._valid_pack("hi") == "hi" and socket_events._valid_pack("xx") == "en"


def saved_room(table):
    """The blob the TV keeps, for a room the server has since forgotten."""
    table.open()
    blob = table.room.to_json()["resume"]
    rooms.clear()
    table.quiet()
    return blob


def test_restoring_too_many_rooms(table, monkeypatch):
    blob = saved_room(table)
    monkeypatch.setattr(socket_events, "ROOM_BURST", 0)
    table.send(table.tv, "restore_room", resume=blob)
    assert table.last(table.tv, "error")["code"] == "SLOW_DOWN"


def test_restoring_on_a_full_server(table, monkeypatch):
    blob = saved_room(table)
    monkeypatch.setattr(rooms, "create_with_code", lambda *a: (_ for _ in ()).throw(ServerFull()))
    table.send(table.tv, "restore_room", resume=blob)
    assert table.last(table.tv, "error")["code"] == "SLOW_DOWN"


def test_restoring_a_room_somebody_else_just_restored(table, monkeypatch):
    blob = saved_room(table)
    made = rooms.create_with_code

    def beaten(code, gid):
        made(code, gid)
        return None
    monkeypatch.setattr(rooms, "create_with_code", beaten)
    table.send(table.tv, "restore_room", resume=blob)
    assert table.last(table.tv, "room_joined")["restored"] is False
    assert not table.room.tv_sids                    # it can watch; the room has another TV


def test_restoring_a_room_that_opened_and_closed_meanwhile(table, monkeypatch):
    blob = saved_room(table)
    monkeypatch.setattr(rooms, "create_with_code", lambda *a: None)
    table.send(table.tv, "restore_room", resume=blob)
    assert table.last(table.tv, "error")["code"] == "ROOM_NOT_FOUND"


def test_a_blob_that_cannot_be_used_still_gives_the_room_back(table, monkeypatch):
    blob = saved_room(table)
    monkeypatch.setattr(room_resume, "restore", lambda *a: 1 / 0)
    table.send(table.tv, "restore_room", resume=blob)
    assert table.last(table.tv, "room_joined")["room"]["code"] == table.code


def test_a_night_with_no_known_games_is_not_restored(table):
    room = table.open().room
    room_resume._restore_night(room, {"playlist": ["no_such_game", 3]})
    assert room.night is None


def test_a_room_whose_blob_cannot_be_made_is_still_sent(table, monkeypatch):
    room = table.open().room
    monkeypatch.setattr(room_resume, "blob", lambda room: 1 / 0)
    assert room.to_json()["resume"] is None


def test_the_tv_comes_back_while_the_rules_are_up(table):
    table.open()
    table.send(table.tv, "start_game")
    table.tv.disconnect(namespace=NS)
    table.tv = table.connect()
    table.send(table.tv, "join_room", isTV=True, playerID="tv-id")
    assert table.last(table.tv, "game_started")["rules"]
    assert table.room.tv_sids


def test_a_phone_without_an_id(table):
    c = table.open(phones=0).join("")
    assert table.last(c, "error")["code"] == "INVALID_PLAYER"


def test_more_phones_on_one_id_than_there_are_seats(table, monkeypatch):
    monkeypatch.setattr(socket_events, "MAX_SEATS_PER_DEVICE", 1)
    table.open()
    c = table.join("dev-0", seatKey="x" * 32)
    assert table.last(c, "error")["code"] == "DEVICE_SEATS_EXHAUSTED"


def test_who_owns_a_seat():
    seat = Player("p", "P", sid="s1", seat_key="k" * 16)
    assert socket_events._owns_seat(seat, "s1", None)
    assert socket_events._owns_seat(seat, "s2", "k" * 16) and not socket_events._owns_seat(seat, "s2", None)
    seat.seat_key = None                             # joined with an older app
    assert not socket_events._owns_seat(seat, "s2", None)
    seat.connected = False
    assert socket_events._owns_seat(seat, "s2", None)


def test_a_phone_on_a_new_connection_can_still_leave(table):
    table.open()
    table.phones[1].disconnect(namespace=NS)
    again = table.connect()
    table.send(again, "leave_room", playerID="dev-1")
    assert table.room.player("dev-1") is not None     # anyone could say that
    table.send(again, "leave_room", playerID="dev-1", seatKey="1" * 32)
    assert table.room.player("dev-1") is None


# --- bots, teams and Game Night ----------------------------------------------

def test_adding_and_removing_bots(table):
    table.open("trivia", phones=1)
    table.send(table.tv, "add_bot")
    bot = next(p for p in table.room.players if p.is_bot)
    table.send(table.tv, "start_game")
    table.quiet()
    for event, code in (("add_bot", "GAME_IN_PROGRESS"), ("remove_bot", "GAME_IN_PROGRESS")):
        table.send(table.tv, event, botID=bot.id)
        assert table.last(table.tv, "error")["code"] == code
    assert bot in table.room.players


def test_no_bot_in_a_full_room(table, monkeypatch):
    table.open("trivia", phones=1)
    from games.native_hub.registry import engine_for
    monkeypatch.setattr(engine_for("trivia"), "max_players", 1)
    table.send(table.tv, "add_bot")
    assert table.last(table.tv, "error")["code"] == "ROOM_FULL"


@pytest.mark.parametrize("minutes", [30, "30", "soon", None, float("inf"), [1]])
def test_a_night_picked_for_you(table, minutes):
    table.open("trivia")
    table.send(table.tv, "start_night", minutes=minutes, playlist="not a list")
    assert table.room.night["playlist"]


def test_a_night_nobody_can_play(table, monkeypatch):
    table.open("trivia")
    monkeypatch.setattr(game_night, "build_playlist", lambda *a, **k: [])
    table.send(table.tv, "start_night")
    assert table.last(table.tv, "error")["code"] == "NO_GAMES"


def test_play_it_again_on_a_full_night(table, monkeypatch):
    table.open("trivia")
    table.send(table.tv, "start_night", playlist=["trivia", "atlas"])
    monkeypatch.setattr(game_night, "MAX_NIGHT_GAMES", 2)
    table.quiet()
    table.send(table.tv, "next_game", replay=True)
    assert table.last(table.tv, "error")["code"] == "NIGHT_FULL"
    assert table.room.night["index"] == 0


def test_the_last_game_ends_the_night_even_if_it_cannot_be_recorded(table, monkeypatch):
    table.open("trivia")
    table.send(table.tv, "start_night", playlist=["trivia"])
    monkeypatch.setattr(profiles, "record_night", lambda s: 1 / 0)
    table.send(table.tv, "next_game")
    assert table.room.night["finished"]


def test_the_party_begins_once_and_can_cheer(table):
    table.open("trivia")
    table.send(table.tv, "cheer")
    assert table.events(table.tv) == []               # no party, nothing to cheer
    table.send(table.tv, "start_night", playlist=["trivia"],
               party={"occasion": "birthday", "honoree": "Venkat"})
    table.quiet()
    table.send(table.tv, "begin_party")
    assert table.room.night["party"]["welcomed"] and table.last(table.tv, "room_updated")
    table.send(table.tv, "begin_party")
    assert table.events(table.tv) == []
    table.send(table.phones[0], "cheer")
    assert "Venkat" in table.last(table.tv, "host_line")["text"]


@pytest.mark.parametrize("count,made", [(3, 3), ("3", 3), ("lots", 2), (float("inf"), 2), (None, 2)])
def test_splitting_into_teams(table, count, made):
    table.open("trivia")
    table.send(table.tv, "set_teams", count=count)
    assert len(table.room.teams["teams"]) == made


def test_moving_between_teams(table):
    table.open("trivia")
    table.send(table.tv, "set_teams", teams=[["dev-0"], "junk"])
    first = table.room.teams["teams"][0]["id"]
    assert teams.team_of(table.room, "dev-1")["id"] != first
    table.quiet()
    table.send(table.phones[1], "move_to_team", playerID="dev-1", teamID="no such team")
    assert table.events(table.tv) == []
    table.send(table.phones[1], "move_to_team", playerID="dev-1", teamID=first)
    assert teams.team_of(table.room, "dev-1")["id"] == first
    table.send(table.phones[1], "move_to_team", playerID="dev-0", teamID="t2")
    assert table.last(table.phones[1], "error")["code"] == "NOT_HOST"


def test_ending_a_kids_night_drops_its_topic(table):
    table.open("trivia")
    table.send(table.tv, "start_night", playlist=["trivia"], kids=True)
    table.room.night["kidsTopic"] = table.room.topic = "Animals"
    table.send(table.tv, "end_night")
    assert table.room.night is None and table.room.topic == ""


def test_only_the_tv_says_what_the_family_has_seen(table, monkeypatch):
    table.open("trivia")
    given = []
    monkeypatch.setattr(content_service, "restore_seen", lambda room, seen: given.append(seen))
    table.send(table.phones[0], "restore_seen", seen={"trivia": ["x"]})
    assert given == []
    table.send(table.tv, "restore_seen", seen={"trivia": ["x"]})
    assert given == [{"trivia": ["x"]}]


def test_feedback_that_cannot_be_kept(table, monkeypatch):
    table.open("trivia")
    table.room.state = RoomState.RESULTS
    monkeypatch.setattr(feedback, "record", lambda *a: False)
    table.send(table.phones[0], "game_feedback", playerID="dev-0", verdict="up")
    assert table.events(table.tv) == []


# --- playing -----------------------------------------------------------------

def test_a_game_that_cannot_start_goes_back_to_the_lobby(table):
    table.open()
    table.send(table.tv, "start_game")
    table.room.engine.start = lambda players: 1 / 0
    table.quiet()
    table.send(table.tv, "begin_game")
    assert table.last(table.tv, "error")["code"] == "ENGINE_ERROR"
    assert table.room.state is RoomState.LOBBY and table.room.engine is None


def test_a_crash_in_one_move_does_not_end_the_game(table):
    table.open().begin()
    table.room.engine.handle_action = lambda *a: 1 / 0
    table.send(table.phones[0], "game_action", playerID="dev-0", action="drop", data={"column": 0})
    assert table.room.state is RoomState.PLAYING and table.events(table.tv) == []


def test_the_move_that_ends_a_game_shows_the_results(table):
    table.open().begin()
    engine = table.room.engine
    engine.handle_action = lambda *a: None
    engine.is_over = lambda: True
    table.send(table.phones[0], "game_action", playerID="dev-0", action="drop", data={})
    assert table.room.state is RoomState.RESULTS and table.last(table.tv, "game_ended")
    table.send(table.phones[0], "game_action", playerID="dev-0")       # no action named
    table.send(table.phones[0], "game_action", playerID="dev-0", action="drop")
    assert table.events(table.tv) == []


def test_an_engine_that_trips_over_someone_leaving(table):
    table.open().begin()
    table.room.engine.on_player_leave = lambda pid: 1 / 0
    table.room.engine.on_player_join = lambda player: 1 / 0
    table.send(table.phones[1], "leave_room", playerID="dev-1")
    assert table.room.player("dev-1").engine_gone
    back = table.join("dev-1", seatKey="1" * 32)
    assert table.last(back, "room_joined")["playerID"] == "dev-1"
    assert not table.room.player("dev-1").engine_gone


# --- the voice loop ----------------------------------------------------------

def test_only_the_tv_and_the_mic_phone_drive_the_voice(table):
    table.open("trivia")
    mic, other = table.phones
    table.send(other, "claim_mic", playerID="dev-0")
    assert table.room.mic_player_id != "dev-0" and table.events(table.tv) == []
    table.send(mic, "claim_mic", playerID="dev-0")
    assert table.last(table.tv, "mic_reassigned")["playerName"] == "P0"

    table.send(other, "voice_state", state="ask")
    table.send(other, "voice_verdict", correct=True)
    table.send(other, "voice_transcript", text="hi")
    table.send(table.tv, "voice_state", state="dance")
    table.send(table.tv, "voice_transcript", text="a TV has no ear")
    assert table.events(table.tv) == []

    table.send(table.tv, "voice_state", state="ask", questionID="q1")
    assert table.last(table.phones[1], "voice_state") == {"roomCode": table.code, "state": "ask", "questionID": "q1"}
    table.send(mic, "voice_transcript", text="Paris", isFinal=1, confidence=float("nan"))
    heard = table.last(table.tv, "voice_transcript")
    assert (heard["text"], heard["isFinal"], heard["confidence"]) == ("Paris", True, 0.0)
    for sent, told in ((True, True), (False, False), ("yes", None)):
        table.send(mic, "voice_verdict", correct=sent, text="ok")
        assert table.last(table.tv, "voice_verdict")["correct"] is told


@pytest.mark.parametrize("raw,value", [(None, 0.0), ("x", 0.0), ([], 0.0), (0.4, 0.4), ("0.4", 0.4),
                                       (7, 1.0), (-7, 0.0), (float("inf"), 1.0)])
def test_confidence_is_always_between_0_and_1(raw, value):
    assert socket_events._confidence(raw) == value


# --- what the server sends on its own ----------------------------------------

class Done(BaseException):
    """Ends a loop that is meant to run for as long as the server does."""


class FakeIO:
    """Stands in for Socket.IO; each ``sleep`` runs the next step of a script."""

    def __init__(self, *steps):
        self.sent, self.steps = [], list(steps)

    def emit(self, event, data=None, **where):
        self.sent.append((event, data))

    def sleep(self, _seconds):
        if not self.steps:
            raise Done
        step = self.steps.pop(0)
        if step:
            step()

    def names(self):
        return [e for e, _ in self.sent]


class Engine:
    """The smallest game there is."""

    tick_hz, min_players, late_join, heavy_state = 0.0, 2, False, False
    light_actions = frozenset()

    def __init__(self):
        self.over = self.late = False
        self.actions, self.ticks = [], 0

    def tick(self, dt):
        self.ticks += 1

    def time_expired(self):
        return self.late

    def time_up(self):
        self.over = True

    def is_over(self):
        return self.over

    def handle_action(self, pid, verb, data):
        self.actions.append((pid, verb))

    def public_state(self):
        return {}

    def private_state(self, pid):
        return {}

    def results(self):
        return [{"playerID": "a", "name": "A", "score": 2, "rank": 1}, {"playerID": "b", "name": "B", "score": 1, "rank": 2}]

    def stop(self):
        pass

    def take_frames(self):
        return []

    def on_player_leave(self, pid):
        raise RuntimeError("an engine that cannot cope")


@pytest.fixture
def playing():
    rooms.clear()
    room = rooms.create("trivia")
    for pid in "ab":
        room.add_player(pid, pid.upper(), f"sid-{pid}")
    room.engine, room.state, room.phase = Engine(), RoomState.PLAYING, "play"
    yield room
    rooms.clear()


def pump(room, *steps):
    io = FakeIO(*steps)
    try:
        broadcast._pump(io, room.code, room.generation, 0)
    except Done:
        pass
    return io


def test_the_pump_ticks_until_the_game_is_over(playing):
    engine = playing.engine
    io = pump(playing, None, None, lambda: setattr(engine, "over", True))
    assert engine.ticks == 3 and "game_state" in io.names()
    assert playing.state is RoomState.RESULTS and "game_ended" in io.names()


def test_the_pump_stops_for_a_room_that_moved_on(playing):
    engine = playing.engine
    broadcast._pump(FakeIO(None), playing.code, playing.generation + 1, 0)
    broadcast._pump(FakeIO(None), "NONE", 1, 0)
    assert engine.ticks == 0


def test_the_hosts_time_limit_ends_the_game(playing):
    playing.engine.late = True
    pump(playing, None)
    assert playing.state is RoomState.RESULTS


def test_a_game_without_an_engine_sends_nothing(playing):
    playing.engine = None
    assert pump(playing, None).names() == []
    broadcast.push_private(FakeIO(), playing, "a")
    assert playing.state is RoomState.PLAYING


def test_one_player_left_alone_is_not_kept_waiting(playing, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(broadcast.time, "time", lambda: now[0])
    playing.last_activity = 1000.0
    playing.player("b").connected = False

    def later(seconds):
        def step():
            now[0] += seconds
            playing.last_activity = now[0]
        return step
    pump(playing, None, later(1))
    assert playing.state is RoomState.PLAYING
    playing.player("b").connected = True             # back in time: the wait starts over
    pump(playing, None)
    playing.player("b").connected = False
    io = pump(playing, None, later(broadcast.UNDERSTAFFED_END_SECONDS + 1))
    assert playing.state is RoomState.RESULTS and "game_ended" in io.names()


def test_a_table_everyone_walked_away_from(playing):
    playing.last_activity = time.time() - broadcast.IDLE_END_SECONDS - 1
    pump(playing, None)
    assert playing.state is RoomState.RESULTS


def test_the_pump_outlives_a_crash(playing):
    engine = playing.engine
    engine.tick = lambda dt: 1 / 0
    pump(playing, None, lambda: setattr(engine, "tick", lambda dt: setattr(engine, "over", True)), None)
    assert playing.state is RoomState.RESULTS


def test_bots_play_through_the_pump(playing, monkeypatch):
    bot = playing.add_bot()
    monkeypatch.setattr(bots, "maybe_bot_action", lambda engine, player: ("wave", {}))
    pump(playing, None)
    assert playing.engine.actions == [(bot.id, "wave")]
    playing.engine.handle_action = lambda *a: 1 / 0
    pump(playing, None)
    assert playing.state is RoomState.PLAYING


def test_an_engine_that_cannot_cope_with_an_absence(playing):
    gone = playing.player("b")
    gone.connected, gone.disconnected_at = False, 1.0
    broadcast.settle_absences(playing)
    assert gone.engine_gone


def test_results_come_out_whatever_breaks(playing, monkeypatch):
    def broken(*a, **k):
        raise RuntimeError
    playing.engine.results = playing.engine.stop = broken
    playing.night = {"playlist": ["trivia"], "index": 0, "totals": {}, "names": {}, "history": [], "finished": False}
    for module, name in ((game_night, "record_game"), (teams, "record_game"), (profiles, "record_results"),
                         (show_host, "pending")):
        monkeypatch.setattr(module, name, broken)
    io = FakeIO()
    broadcast.finish_game(io, playing)
    assert playing.state is RoomState.RESULTS and "game_ended" in io.names()
    io.sent.clear()
    broadcast.finish_game(io, playing)                # a second finish changes nothing
    assert io.sent == []


def test_odd_result_rows_are_put_right(playing):
    rows = broadcast.final_results(playing, ["junk", {"playerID": "a", "score": "lots", "rank": 1},
                                             {"playerID": "b", "score": 3, "rank": 2}])
    assert {r["playerID"]: r["score"] for r in rows} == {"a": 0, "b": 3}


def test_private_state_goes_only_to_a_phone_that_is_there(playing):
    io = FakeIO()
    broadcast.push_private(io, playing, "nobody")
    playing.player("b").connected = False
    broadcast.push_private(io, playing, "b")
    assert io.sent == []
    broadcast.push_private(io, playing, "a")
    assert io.names() == ["private_state"]
    playing.engine.private_state = lambda pid: 1 / 0
    broadcast.push_private(io, playing, "a")
    assert io.names() == ["private_state"]


def test_frames_go_only_to_whom_they_are_for(playing):
    io, engine = FakeIO(), playing.engine
    playing.tv_sids.add("tv")
    queued = [(["a", "gone", None], {"n": 1}), (["b"], {"n": 2})]
    engine.take_frames = lambda: [queued.pop(0) for _ in range(len(queued))]
    broadcast.push_frames(io, playing)
    assert io.names() == ["game_frame"] * 3
    broadcast.push_frames(io, playing)
    assert io.names() == ["game_frame"] * 3, "each only once"
    engine.take_frames = lambda: 1 / 0
    broadcast.push_frames(io, playing)
    playing.engine = None
    broadcast.push_frames(io, playing)
    assert io.names() == ["game_frame"] * 3


def test_the_broadcaster_an_engine_holds(playing):
    io = FakeIO()
    b = broadcast.Broadcaster(io, playing)
    b.state(), b.room_update(), b.error("No", "sid-a", "NOT_HOST")
    assert {"game_state", "private_state", "room_updated", "error"} <= set(io.names())


def test_a_game_nobody_knows_does_not_wait_for_the_pump(monkeypatch):
    assert broadcast.coalesces_actions("no such game") is False
    monkeypatch.setattr(broadcast, "engine_for", lambda gid: 1 / 0)
    assert broadcast.coalesces_actions("trivia") is False


def test_seen_questions_that_cannot_be_read(playing, monkeypatch):
    monkeypatch.setattr(content_service, "snapshot_for_tv", lambda room: 1 / 0)
    playing.tv_sids.add("tv")
    io = FakeIO()
    broadcast.send_seen_state(io, playing)
    assert io.names() == []


def reap(*steps):
    io = FakeIO(*steps)
    with pytest.raises(Done):
        broadcast._reaper(io)
    return io


def test_the_reaper_clears_what_was_left_behind(monkeypatch):
    rooms.clear()
    room = rooms.create("trivia")
    room.add_player("a", "A", "sid-a")
    gone = room.add_player("b", "B", "sid-b")
    gone.connected, gone.disconnected_at = False, 1.0
    monkeypatch.setattr(content_service, "flush_heard", lambda force: 1 / 0)
    io = reap(None)
    assert [p.id for p in room.players] == ["a"] and "room_updated" in io.names()
    room.empty_since = 1.0
    io = reap(None)
    assert rooms.get(room.code) is None and "room_closed" in io.names()
    monkeypatch.setattr(rooms, "all_rooms", lambda: 1 / 0)
    reap(None, None)                                 # and it keeps going


# --- bots' choices -----------------------------------------------------------

def engine_like(**state):
    state.setdefault("round", 1)
    state.setdefault("room", SimpleNamespace(players=[]))
    return SimpleNamespace(**state)


@pytest.mark.parametrize("game,state", [
    ("trivia", dict(phase="category_vote", categories=[])),
    ("trivia", dict(phase="question", question=None)),
    ("trivia", dict(phase="question", question=("en", "Q", [], 0))),
    ("kbc", dict(phase="answer", choices=[])),
    ("kbc", dict(phase="answer", choices=["a", "b"], hot_seat="someone else")),
    ("bluff_it", dict(phase="pick", options=[], lies={})),
    ("bluff_it", dict(phase="pick", options=[{"ownerID": "bot"}], lies={})),
    ("bluff_it", dict(phase="reveal", lies={})),
    ("antakshari", dict(phase="sing", team_of={})),
    ("most_likely_to", dict(phase="reveal")),
    ("most_likely_to", dict(phase="vote")),
    ("would_rather", dict(phase="reveal")),
    ("host_lies", dict(phase="reveal", entries={}, votes={}, subject="x")),
    ("brain_battle", dict(phase="reveal")),
    ("twenty_questions", dict(phase="pick")),
    ("twenty_questions", dict(phase="ask", answerer_id="someone else")),
    ("twenty_questions", dict(phase="ask", answerer_id="bot", bot_step="1wait")),
])
def test_a_bot_with_nothing_to_do(game, state):
    assert bots.POLICIES[game](engine_like(**state), "bot") is None


def test_what_bots_choose(monkeypatch):
    kbc = engine_like(phase="poll", choices=["a", "b", "c"], hot_seat="bot", hidden=[0, 2])
    assert bots._policy_kbc(kbc, "bot")[0] == "poll_vote"
    kbc.phase = "answer"
    assert bots._policy_kbc(kbc, "bot") == ("answer", {"index": 1})          # never a crossed-out one
    assert bots._policy_would_rather(engine_like(phase="vote"), "bot")[1]["side"] in ("a", "b")
    lies = engine_like(phase="write", entries={}, votes={}, subject="x")
    assert len(bots._policy_host_lies(lies, "bot")[1]["facts"]) == 3
    lies.phase = "vote"
    assert bots._policy_host_lies(lies, "bot")[0] == "vote"
    lies.subject = "bot"
    assert bots._policy_host_lies(lies, "bot") is None
    puzzle = engine_like(phase="play", puzzle={"options": ["1", "2"], "answer": "1"}, answers={}, answered={}, locked={})
    puzzle.phase = next(p for p in ("play", "question", "puzzle", "answer")
                        if bots._policy_brain_battle(engine_like(phase=p, puzzle=puzzle.puzzle, answers={}, answered={}), "bot"))
    monkeypatch.setattr(bots.random, "random", lambda: 0.0)
    assert bots._policy_brain_battle(puzzle, "bot") == ("answer", {"choice": "1"})
    monkeypatch.setattr(bots.random, "random", lambda: 0.99)
    assert bots._policy_brain_battle(puzzle, "bot")[1]["choice"] in ("1", "2")
    puzzle.puzzle = {}
    assert bots._policy_brain_battle(puzzle, "bot") is None


def test_a_bot_that_breaks_stays_quiet(monkeypatch):
    monkeypatch.setitem(bots.POLICIES, "trivia", lambda engine, pid: 1 / 0)
    bot = Player("bot", "Bot", is_bot=True)
    engine = engine_like(game_id="trivia", phase="question")
    assert bots.maybe_bot_action(engine, bot) is None    # thinking
    bot.bot_act_at = 0
    assert bots.maybe_bot_action(engine, bot) is None    # broke


# --- a game the app knows and the server does not ----------------------------

def test_a_game_that_is_coming_soon():
    room = Room("ABCD", "future_game")
    player = room.add_player("a", "A", "s")
    engine = PlaceholderEngine(room, None)
    engine.start([player])
    engine.handle_action("a", "tap", {})
    assert engine.public_state()["status"] == engine.private_state("a")["status"] == "coming_soon"
    assert not engine.is_over() and engine.results()[0]["playerID"] == "a"
    engine.time_up()                                 # it has no end to jump to
    assert not hasattr(engine, "_finished")
    engine._finished = False
    engine.time_up()                                 # and one that has
    assert engine._finished


# --- small parts -------------------------------------------------------------

def test_rooms_forget_people_who_are_not_there():
    rooms.clear()
    room = rooms.create("trivia")
    assert room.remove_player("x") is None and room.leave_player("x") is None and not room.set_ready("x")
    a, b = room.add_player("a", "A", "sid-a"), room.add_player("b", "B", "sid-b")
    room.preferred_host_id = None
    room.reassign_host()
    assert a.is_host and not b.is_host
    rooms.bind_sid("sid-a", room.code)
    rooms.remove(room.code)
    assert rooms.get_by_sid("sid-a") is None


def test_tables_keyed_by_device_stay_small(monkeypatch):
    data = {str(i): i for i in range(5)}
    client_input.keep_newest(data, 2)
    assert list(data) == ["3", "4"]

    monkeypatch.setattr(flood, "MAX_KEYS", 2)
    window = flood.SlidingWindow(1, 10)
    window.hit("old", 0), window.hit("a", 100), window.hit("b", 101)
    assert set(window._hits) == {"a", "b"}           # the expired one goes first
    window.hit("c", 102)
    assert set(window._hits) == {"b", "c"}           # then the quietest


def test_the_event_budget_forgets_old_seconds(monkeypatch):
    budget = legacy_socket._EventBudget()
    budget._seen = {str(i): [0, 1] for i in range(5001)}
    assert budget.allow("me") and set(budget._seen) == {"me"}
    now = budget._seen["me"][0]
    monkeypatch.setattr(legacy_socket.time, "monotonic", lambda: float(now))
    while budget.allow("me"):
        pass
    assert budget.allow("somebody else")


def test_a_browser_game_that_is_flooded(built, monkeypatch):
    app, io = built
    c = io.test_client(app)
    monkeypatch.setattr(legacy_socket.room_entries, "limit", 0)
    c.emit("mafia_join", {"room_code": "R", "player_name": "A"})
    assert ["Too many rooms" in str(e) for e in c.get_received()] == [True]
    monkeypatch.setattr(legacy_socket._EventBudget, "allow", lambda self, sid: False)
    c.emit("mafia_start", {"room_code": "NOPE"})
    assert c.get_received() == []
    c.disconnect()


def test_one_games_clean_up_cannot_stop_the_others():
    handlers, ran = {}, []

    class IO:
        extra = "passed through"

        def on(self, event, namespace=None):
            return lambda f: handlers.setdefault(event, f)
    guarded = legacy_socket.GuardedSocketIO(IO())
    guarded.on("disconnect")(lambda: 1 / 0)
    guarded.on("disconnect")(lambda: ran.append("second"))
    handlers["disconnect"]("transport close")
    assert ran == ["second"] and guarded.extra == "passed through"


def test_payloads_nested_too_deep_are_cut():
    deep = "x"
    for _ in range(legacy_socket.MAX_DEPTH + 3):
        deep = [deep]
    out = legacy_socket.clean(deep)
    while isinstance(out, list) and out:
        out = out[0]
    assert out is None or out == []


def test_a_game_code_in_a_qr_address(built):
    client = built[0].test_client()
    assert client.get("/native/qr/!!").status_code == 404
    assert client.get("/native/qr/ABCDEF").status_code == 200


def test_voices_that_cannot_be_made_ahead(table, monkeypatch):
    """The host's lines are only spoken text; losing the audio loses nothing else."""
    monkeypatch.setattr(voice, "prewarm", lambda lines: 1 / 0)
    table.open("trivia")
    table.send(table.tv, "start_night", playlist=["trivia"], party={"occasion": "birthday", "honoree": "Venkat"})
    assert table.room.night["party"]
    del table.room.host_queue
    assert "Venkat" in show_host.shout(table.room)
    del table.room.host_queue
    assert show_host.say(table.room, "game_won", "A wins!")
