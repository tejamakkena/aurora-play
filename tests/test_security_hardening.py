"""Attacks that used to work against the server, kept as tests.

Each was carried out against a local copy before it was fixed: see the pull
request that added this file. If one of these fails, a hole is open again.
"""

import json
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

from app import create_app
from utils.flood import SlidingWindow
from utils.legacy_socket import RoomTable, clean_payload
from utils.room_manager import RoomState

ROOT = Path(__file__).resolve().parents[1]
NS = "/native"
MARKUP = "<img src=x onerror=alert(1)>"


@pytest.fixture(scope="module")
def built():
    app, socketio = create_app("development")
    app.config["TESTING"] = True
    for limiter in app.extensions["limiter"]:
        limiter.enabled = False
    return app, socketio


@pytest.fixture
def client(built):
    app, _ = built
    return app.test_client()


@pytest.fixture
def connect(built):
    app, socketio = built
    opened = []

    def make(namespace="/"):
        c = socketio.test_client(app, namespace=namespace)
        opened.append((c, namespace))
        return c
    yield make
    for c, namespace in opened:
        if c.is_connected(namespace):
            c.disconnect(namespace=namespace)


def events(c, name, namespace="/"):
    return [e["args"][0] if e["args"] else None
            for e in c.get_received(namespace) if e["name"] == name]


# --- the live TV room -------------------------------------------------------

def native_room(connect, game="connect4", phones=2):
    tv = connect(NS)
    tv.emit("create_room", {"gameID": game, "hostName": "TV", "hostID": "tv-secret-id"}, namespace=NS)
    code = events(tv, "room_joined", NS)[-1]["room"]["code"]
    joined = []
    for i in range(phones):
        p = connect(NS)
        p.emit("join_room", {"roomCode": code, "playerName": f"P{i}", "playerID": f"dev-{i}-{code}",
                             "isTV": False, "clientID": f"launch-{i}", "seatKey": f"{i}" * 32}, namespace=NS)
        joined.append((p, events(p, "room_joined", NS)[-1]))
    tv.get_received(NS)
    return tv, code, joined


def live(code):
    from utils.room_manager import rooms
    return rooms.get(code)


def test_a_phone_cannot_remove_or_ready_another_player(connect):
    _tv, code, phones = native_room(connect)
    other = f"dev-0-{code}"
    phones[1][0].emit("leave_room", {"roomCode": code, "playerID": other}, namespace=NS)
    phones[1][0].emit("player_ready", {"roomCode": code, "playerID": other, "ready": True}, namespace=NS)
    assert live(code).player(other) is not None
    assert not live(code).player(other).is_ready


def test_a_guest_who_says_it_is_a_tv_only_gets_to_watch(connect):
    _tv, code, _phones = native_room(connect)
    guest = connect(NS)
    guest.emit("join_room", {"roomCode": code, "playerName": "", "playerID": "", "isTV": True}, namespace=NS)
    assert events(guest, "room_joined", NS)                      # it may look
    guest.emit("start_game", {"roomCode": code}, namespace=NS)
    assert live(code).state == RoomState.LOBBY                   # but not touch


def test_a_dropped_seat_needs_its_key(connect):
    _tv, code, phones = native_room(connect)
    seat = f"dev-0-{code}"
    phones[0][0].disconnect(namespace=NS)

    def rejoin(name, key, launch):
        c = connect(NS)
        c.emit("join_room", {"roomCode": code, "playerName": name, "playerID": seat, "isTV": False,
                             "clientID": launch, "seatKey": key}, namespace=NS)
        got = events(c, "room_joined", NS)
        return got[-1]["playerID"] if got else None

    assert rejoin("Thief", None, "launch-x") != seat
    assert rejoin("Thief", "a-guess-that-is-long-enough", "launch-y") != seat
    assert rejoin("Owner", "0" * 32, "launch-after-restart") == seat


def test_only_the_tv_gets_the_resume_secret(connect):
    tv, code, phones = native_room(connect)
    phones[0][0].emit("player_ready", {"roomCode": code, "playerID": f"dev-0-{code}", "ready": True}, namespace=NS)
    assert any(r.get("resume") for r in events(tv, "room_updated", NS))
    for phone, _ in phones:
        got = phone.get_received(NS)
        assert not any(e["args"] and isinstance(e["args"][0], dict)
                       and (e["args"][0].get("resume") or (e["args"][0].get("room") or {}).get("resume"))
                       for e in got)


def test_one_address_cannot_open_rooms_without_end(connect, monkeypatch):
    from utils import flood
    monkeypatch.setattr(flood, "room_opens", SlidingWindow(3, 600))
    codes = set()
    for _ in range(6):
        c = connect(NS)
        c.emit("create_room", {"gameID": "trivia"}, namespace=NS)
        codes |= {r["room"]["code"] for r in events(c, "room_joined", NS)}
    assert len(codes) == 3


def test_a_full_server_says_so(connect, monkeypatch):
    from utils import room_manager
    monkeypatch.setattr(room_manager, "MAX_LIVE_ROOMS", 0)
    c = connect(NS)
    c.emit("create_room", {"gameID": "trivia"}, namespace=NS)
    c.emit("restore_room", {"roomCode": "ABC234", "resume": '{"v":1,"game":"trivia"}'}, namespace=NS)
    assert [e["code"] for e in events(c, "error", NS)] == ["SLOW_DOWN", "SLOW_DOWN"]


def test_guessing_room_codes_is_stopped_but_knocking_again_is_not(connect, monkeypatch):
    from utils import flood
    monkeypatch.setattr(flood, "bad_codes", SlidingWindow(3, 60))
    monkeypatch.setattr(flood, "tried_codes", SlidingWindow(1, 60))
    _tv, real, _phones = native_room(connect)
    c = connect(NS)

    def ask(code, event="join_room"):
        c.emit(event, {"roomCode": code, "playerName": "x", "playerID": "x", "isTV": False}, namespace=NS)
        return [e["code"] for e in events(c, "error", NS)]

    # A house full of phones asking for one room the server lost in a restart.
    assert all(ask("ZZZ222") == ["ROOM_NOT_FOUND"] for _ in range(8))
    # The TV's way back in counts too, or it would be the way round the limit.
    assert ask("ZZZ333") == ask("ZZZ444", "restore_room") == ["ROOM_NOT_FOUND"]
    assert ask(real) == ask(real, "restore_room") == ["TOO_MANY_TRIES"]


def test_sliding_window_forgets_after_its_time():
    w = SlidingWindow(2, 10)
    assert w.hit("a", 0) and w.hit("a", 1) and not w.hit("a", 2)
    assert w.blocked("a", 2) and not w.blocked("b", 2)
    assert w.hit("a", 10.5)


# --- the browser games' sockets ---------------------------------------------

def test_payloads_are_cleaned_before_a_game_sees_them():
    out = clean_payload({
        "room_code": ["not", "text"], "game_id": "ab\x00<c>d1", "player_name": MARKUP,
        "word": "x" * 10_000, "n": float("nan"), "big": 10 ** 40, "canvas_data": "javascript:alert(1)",
        "list": list(range(10_000)), "raw": b"bytes",
    })
    assert out["room_code"] == "" and out["game_id"] == "abcd1"
    assert "<" not in out["player_name"] and ">" not in out["player_name"]
    assert len(out["word"]) <= 300 and out["n"] == 0 and out["big"] <= 10 ** 9
    assert out["canvas_data"] == "" and len(out["list"]) <= 500 and out["raw"] is None
    picture = "data:image/png;base64,iVBORw0KGgo="
    assert clean_payload({"canvas_data": picture})["canvas_data"] == picture
    for junk in (None, [], "text", 5):
        assert clean_payload(junk) == {}


@pytest.mark.parametrize("namespace, event", [
    ("/", "create_trivia_room"), ("/", "mafia_join"), ("/", "tambola_join"), ("/", "poker_action"),
    ("/", "place_bet"), ("/", "submit_canvas"), ("/", "snake_roll_dice"), ("/", "hangman_guess"),
    ("/pong", "create_room"), ("/stickfight", "sf_player_state"), ("/connect4", "make_move"),
    ("/digit_guess", "make_guess"), ("/roadfighter", "rf_player_update"),
])
def test_malformed_events_do_not_crash_a_handler(connect, namespace, event):
    c = connect(namespace)
    for payload in ([1], "text", 7, {"room_code": 5}, {"room_code": {"a": 1}, "player_name": []}):
        c.emit(event, payload, namespace=namespace)          # the test client re-raises
    assert c.is_connected(namespace)


def test_a_name_cannot_carry_markup_to_the_room(connect):
    c = connect()
    c.emit("create_trivia_room", {"player_name": MARKUP})
    assert "<" not in json.dumps(events(c, "room_created"))


def test_the_oldest_room_makes_way():
    table = RoomTable(limit=2)
    table["a"], table["b"], table["c"] = 1, 2, 3
    assert list(table) == ["b", "c"]
    table["b"] = 9                                            # an update evicts nobody
    assert list(table) == ["b", "c"]


def test_every_game_tidies_up_after_a_closed_tab(connect):
    from games.mafia.routes import mafia_games
    from games.trivia.socket_events import trivia_rooms
    c = connect()
    c.emit("create_trivia_room", {"player_name": "Ann"})
    code = events(c, "room_created")[-1]["room_code"]
    c.emit("mafia_join", {"room_code": "TIDY", "player_name": "Ann"})
    assert code in trivia_rooms and "TIDY" in mafia_games
    c.disconnect()
    assert code not in trivia_rooms and "TIDY" not in mafia_games


def test_mafia_roles_stay_secret_and_outsiders_cannot_start(connect):
    from games.mafia.routes import mafia_games
    players = [connect() for _ in range(4)]
    for i, p in enumerate(players):
        p.emit("mafia_join", {"room_code": "SECRET", "player_name": f"M{i}"})
    victim_sid = next(iter(mafia_games["SECRET"].players))
    spy = connect()
    spy.emit("mafia_join", {"room_code": victim_sid, "player_name": "Spy"})
    spy.emit("mafia_start", {"room_code": "SECRET"})
    assert mafia_games["SECRET"].phase.value == "lobby"
    spy.get_received()
    players[0].emit("mafia_start", {"room_code": "SECRET"})
    assert events(players[0], "mafia_started") == [{}]
    assert not events(spy, "mafia_state")


def test_tambola_never_sends_a_players_id_to_others(client, connect):
    from games.tambola.models import WinType
    from games.tambola.routes import active_games
    host = client.post("/tambola/create", json={"player_name": "Asha"}).get_json()
    guest = client.post(f"/tambola/join/{host['game_id']}", json=[1]).get_json()
    assert len(host["player_id"]) == 32
    h, g, outsider = connect(), connect(), connect()
    for c, pid in ((h, host["player_id"]), (g, guest["player_id"]), (outsider, "nobody")):
        c.emit("tambola_join", {"game_id": host["game_id"], "player_id": pid})
    game = active_games[host["game_id"]]
    game.status = "active"
    ticket = game.players[host["player_id"]]
    numbers = [n for row in ticket.grid for n in row if n]
    game.called_numbers.extend(numbers)
    ticket.marked.update(numbers)
    for prize in WinType:
        h.emit("tambola_claim_win", {"game_id": host["game_id"], "player_id": host["player_id"],
                                     "win_type": prize.value})
    heard = g.get_received()
    assert "Asha" in json.dumps(heard) and host["player_id"] not in json.dumps(heard)
    assert {e["name"] for e in outsider.get_received()} == {"tambola_error"}


def test_two_trivia_players_with_one_name_both_keep_their_seat(connect):
    a, b = connect(), connect()
    a.emit("create_trivia_room", {"player_name": "Sam"})
    code = events(a, "room_created")[-1]["room_code"]
    b.emit("join_trivia_room", {"room_code": code, "player_name": "Sam"})
    joined = events(b, "room_joined")[-1]
    assert joined["player_name"] == "Sam 2" and [p["is_host"] for p in joined["players"]] == [True, False]
    assert "sid" not in json.dumps(joined)


# --- the web API --------------------------------------------------------------

@pytest.mark.parametrize("path", [
    "/login", "/login/manual", "/memory/create", "/memory/flip/NOPE", "/tictactoe/move/NOPE",
    "/tambola/create", "/tambola/claim", "/snake/roll/ABCDEF", "/api/daily/score", "/api/decks/generate",
    "/api/travel/items", "/api/voice/grade", "/api/voice/tts", "/api/neuro/result", "/api/neuro/arcade",
    "/api/auth/gamecenter", "/api/profile/device-1234",
])
@pytest.mark.parametrize("body", ["[1]", '"text"', "5", "null", "{", '{"player_name": 5, "grid_size": "x"}',
                                  '{"grid_size": 1000000000, "count": 1e999, "game_id": 7, "text": {}}'])
def test_malformed_bodies_are_refused_not_crashed(client, monkeypatch, path, body):
    from games import gc_auth
    monkeypatch.setattr(gc_auth, "require_player", lambda device: ("p" * 16, None))
    client.application.config["PROPAGATE_EXCEPTIONS"] = False
    # 502 is the voice address saying "no cloud voice", not a crash.
    assert client.post(path, data=body, content_type="application/json").status_code != 500


@pytest.mark.parametrize("body", [
    '{"device": "dev-12345", "answers": [1, null, "x"], "seconds": "x", "mood": 1e999, "date": 5}',
    '{"device": "dev-12345", "answers": [], "zenSeconds": [], "seconds": -1e999}',
    '{"device": "dev-12345", "game": "none", "level": 1e999, "seconds": 1e999, "score": 1, "date": 3}',
    '{"device": "dev-12345", "date": "2026-01-01", "score": 5, "seconds": 1e999}',
])
@pytest.mark.parametrize("path", ["/api/neuro/result", "/api/neuro/arcade", "/api/daily/score"])
def test_odd_numbers_from_a_signed_in_player_do_not_crash(client, monkeypatch, path, body):
    from games import gc_auth
    monkeypatch.setattr(gc_auth, "require_player", lambda device: ("p" * 16, None))
    assert client.post(path, data=body, content_type="application/json").status_code in (200, 400)


def test_huge_bodies_are_refused(client):
    res = client.post("/api/voice/grade", json={"transcript": "x" * 400_000})
    assert res.status_code == 413


def test_google_login_is_off_without_a_client_id(client, monkeypatch):
    import app as app_module
    monkeypatch.setitem(client.application.config, "GOOGLE_CLIENT_ID", None)
    monkeypatch.setattr(app_module.id_token, "verify_oauth2_token",
                        lambda *a, **k: pytest.fail("verified a token without knowing who it is for"))
    assert client.post("/login", json={"credential": "someone.elses.token"}).status_code == 503


def test_manual_names_are_cleaned(client):
    res = client.post("/login/manual", json={"player_name": MARKUP + "A" * 100_000})
    name = res.get_json()["user"]["name"]
    assert "<" not in name and len(name) <= 40


def test_voice_errors_say_nothing_about_the_server(client, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("TTS_PROVIDER", raising=False)
    res = client.post("/api/voice/tts", json={"text": "hi"})
    assert res.status_code == 502 and res.get_json()["error"] == "voice unavailable"


def test_profiles_do_not_list_friends_device_ids(client):
    from games import profiles
    with profiles._lock:
        profiles._save({"dev-aaaa": {**profiles._blank("dev-aaaa"), "friends": ["dev-bbbb"]},
                        "dev-bbbb": {**profiles._blank("dev-bbbb"), "name": "Bo"}})
    assert b"dev-bbbb" not in client.get("/api/profile/dev-aaaa").data
    friends = client.get("/api/profile/dev-aaaa/friends")
    assert b"Bo" in friends.data and b"dev-bbbb" not in friends.data


# --- what the browser is told --------------------------------------------------

PAGES = ["/", "/about", "/privacy", "/support", "/play", "/join/ABC234", "/nowhere", "/tictactoe/", "/trivia/",
         "/snake/", "/roulette/", "/poker/", "/canvas-battle/", "/connect4/", "/digit-guess/", "/raja-mantri/",
         "/memory/", "/pictionary/", "/mafia/mafia", "/tambola/", "/hangman/", "/pong/", "/stickfight/",
         "/roadfighter/"]


class Tags(HTMLParser):
    """Every tag of a page with its attributes, names in lower case."""

    def __init__(self, html):
        super().__init__()
        self.found = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.found.append((tag, dict(attrs)))


@pytest.mark.parametrize("path", PAGES)
def test_pages_only_run_their_own_scripts(client, path):
    client.post("/login/manual", json={"player_name": "Ann"})     # some games need it
    res = client.get(path)
    assert res.status_code == (404 if path == "/nowhere" else 200)
    policy = res.headers["Content-Security-Policy"]
    scripts = next(p for p in policy.split("; ") if p.startswith("script-src"))
    assert "unsafe" not in scripts and "object-src 'none'" in policy and "base-uri 'none'" in policy
    nonce = re.search(r"'nonce-([\w-]+)'", scripts).group(1)
    tags = Tags(res.get_data(as_text=True)).found
    for attrs in (a for name, a in tags if name == "script"):
        source = attrs.get("src")
        if source is None:
            assert attrs.get("nonce") == nonce, attrs
        else:
            assert source.startswith("/static/") or source == "https://accounts.google.com/gsi/client", source
    handlers = [(name, key) for name, attrs in tags for key in attrs if key.startswith("on")]
    assert not handlers, "inline handlers cannot run under the policy"
    assert client.get(path).headers["Content-Security-Policy"] != policy        # a fresh nonce each time


def test_the_session_cookie_is_locked_down(client):
    cookie = client.post("/login/manual", json={"player_name": "Ann"}).headers["Set-Cookie"]
    assert "HttpOnly" in cookie and "SameSite=Lax" in cookie and "Secure" not in cookie
    cookie = client.post("/login/manual", json={"player_name": "Ann"},
                         headers={"X-Forwarded-Proto": "https"}).headers["Set-Cookie"]
    assert "Secure" in cookie


# --- the pages' own code -----------------------------------------------------------



def test_player_text_is_escaped_before_innerhtml():
    """Every ${...name...}, guess or score that lands in HTML goes through escapeHtml."""
    risky = re.compile(r"\$\{(?![^}]*escapeHtml)(?!i === 0)[^}]*\b(name|playerName|guess|winner|guessed_name|chor_name|canvas_data)\b[^}]*\}")
    found = []
    for path in sorted((ROOT / "static/js/games").glob("*.js")):
        text = path.read_text(encoding="utf-8")
        for block in re.finditer(r"innerHTML\s*\+?=(.*?);\n", text, re.S):
            for hit in risky.finditer(block.group(1)):
                found.append(f"{path.name}: {hit.group(0)}")
    assert not found, found


def test_escape_html_covers_every_dangerous_character():
    text = (ROOT / "static/js/utils.js").read_text(encoding="utf-8")
    table = re.search(r"const HTML_ESCAPES = \{(.*?)\};", text).group(1)
    for entity in ("&amp;", "&lt;", "&gt;", "&quot;", "&#39;"):
        assert entity in table


def test_workflows_pin_actions_and_never_paste_inputs_into_scripts():
    for path in (ROOT / ".github/workflows").glob("*.yml"):
        text = path.read_text(encoding="utf-8")
        assert re.search(r"^permissions:", text, re.M), path.name
        for used in re.findall(r"uses:\s*(\S+)", text):
            assert re.search(r"@[0-9a-f]{40}$", used), (path.name, used)
        # Script text: everything indented under a "run: |", and one-line runs.
        for block in re.findall(r"^( *)(?:- )?run: \|\n((?:\1 +.*\n|\n)+)", text, re.M):
            assert "${{ inputs." not in block[1], (path.name, block[1][:80])
        assert not re.search(r"run: [^|\n].*\$\{\{ inputs\.", text), path.name
