"""The services behind the games when a disk is full, a file is damaged, an AI
is down or somebody sends nonsense. None of that may stop a game."""

import datetime as dt
import io
import json
import random
import runpy
import sys
import types
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import pytest

import games
from app import create_app
from games import (ai_decks, brain_puzzles, content_service, daily, feedback, game_night, gc_auth, llm_json,
                   night_party, profiles, show_host, teams, topic_gen, twenty_ai, voice)
from utils.room_manager import RoomRegistry

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def app():
    app, _ = create_app("development")
    app.config["TESTING"] = True
    for limiter in app.extensions["limiter"]:
        limiter.enabled = False
    return app


@pytest.fixture
def client(app):
    return app.test_client()


class Rigged(random.Random):
    """Every chance comes up (or none does); choices stay random."""

    def __init__(self, value):
        super().__init__(1)
        self.value = value

    def random(self):
        return self.value


# --- the small files on disk -------------------------------------------------

STORES = [(daily, "_path", "_save", "DAILY_SCORES_PATH", "daily_scores.json"),
          (feedback, "_path", "_save", "GAME_FEEDBACK_PATH", "game_feedback.json"),
          (profiles, "_path", "_save", "PROFILES_PATH", "profiles.json"),
          (gc_auth, "_owners_path", "_owners_save", "GC_OWNERS_PATH", "gc_owners.json"),
          (ai_decks, "_cache_path", None, "DECKS_CACHE_PATH", "decks_cache.json")]


@pytest.mark.parametrize("module,where,save,variable,name", STORES, ids=[s[4] for s in STORES])
def test_where_each_file_lives(monkeypatch, tmp_path, module, where, save, variable, name):
    monkeypatch.setenv(variable, str(tmp_path / "elsewhere.json"))
    assert getattr(module, where)() == tmp_path / "elsewhere.json"
    monkeypatch.delenv(variable)
    assert getattr(module, where)() == ROOT / "data" / name


@pytest.mark.parametrize("module,where,save,variable,name", [s for s in STORES if s[2]],
                         ids=[s[4] for s in STORES if s[2]])
def test_a_disk_that_cannot_be_written(monkeypatch, tmp_path, module, where, save, variable, name):
    (tmp_path / "file").write_text("in the way")
    monkeypatch.setenv(variable, str(tmp_path / "file" / "below.json"))
    getattr(module, save)({"a": 1})                  # lost, and nobody is told off for it


# --- daily scores ------------------------------------------------------------

PHONE = "device-0123456789"


@pytest.mark.parametrize("change", [dict(date="2026-02-31"), dict(date="1999-01-01"), dict(score=6), dict(score=True),
                                    dict(score="5"), dict(seconds="fast"), dict(seconds=None), dict(seconds=[]),
                                    dict(seconds=1), dict(seconds=float("inf")), dict(device="?")])
def test_scores_that_are_refused(change):
    good = dict(device=PHONE, name="Ann", date=dt.date.today().isoformat(), score=5, seconds=30, player="p" * 16)
    assert not daily.submit(**{**good, **change})
    assert daily.submit(**good) and not daily.submit(**good)


def test_old_days_are_dropped():
    old = {f"2020-01-{d:02d}": {} for d in range(1, daily._KEEP_DAYS + 3)}
    daily._save(old)
    assert daily.submit(PHONE, "Ann", dt.date.today().isoformat(), 5, 30, player="p" * 16)
    assert len(daily._load()) == daily._KEEP_DAYS and "2020-01-01" not in daily._load()


def test_the_daily_board_over_http(client):
    assert client.get("/api/daily/leaderboard?date=yesterday").status_code == 400
    assert client.get("/api/daily/leaderboard?device=?").get_json()["friends"] == []


# --- profiles ----------------------------------------------------------------

def test_a_profile_needs_a_real_device_id(client):
    assert client.put("/api/profile/!!", json={}).status_code == 400
    assert client.get("/api/profile/!!/friends").status_code == 400


def test_bots_and_strangers_are_not_recorded():
    bot, ann = SimpleNamespace(id="b" * 16, name="Bot", is_bot=True), SimpleNamespace(id="a" * 16, name="Ann", is_bot=False)
    profiles.record_results("trivia", [], [bot])
    profiles.record_results("trivia", "not a list", [ann])
    profiles.record_night([{"name": "nobody"}, {"playerID": bot.id, "isBot": True}])
    assert profiles._load() == {}
    profiles.record_night([{"playerID": ann.id}])
    assert list(profiles._load()) == [ann.id]


# --- teams -------------------------------------------------------------------

def party_room(players=4, game="trivia"):
    room = RoomRegistry().create(game)
    for i in range(players):
        room.add_player(f"p{i}", f"P{i}", f"sid{i}")
    return room


def test_teams_without_teams():
    room = party_room()
    assert teams.team_of(room, "p0") is None and teams.to_json(room) is None
    teams.sync_members(room), teams.record_game(room, [])
    assert room.teams is None


def test_team_points_ignore_rows_that_make_no_sense():
    room = party_room()
    teams.set_teams(room, 2, [["p0", "p1"], ["p2", "p3"]])
    assert teams.team_of(room, "stranger") is None
    teams.record_game(room, ["junk", {"playerID": "stranger", "rank": 1}, {"playerID": "p1", "rank": "first"},
                             {"playerID": "p2", "rank": 1}, {"playerID": "p0", "rank": 2}])
    assert room.teams["last"]["t2"] > room.teams["last"]["t1"]


# --- Game Night and its host -------------------------------------------------

def test_a_game_the_night_does_not_know(monkeypatch):
    assert game_night._limits("no such game") == (0, 0)
    monkeypatch.setitem(game_night.CATALOG, "no such game", dict(game_night.CATALOG["trivia"]))
    assert "no such game" not in [g["id"] for g in game_night.all_games()]


def test_a_night_that_is_over_goes_nowhere():
    room = party_room()
    assert game_night.advance(room) is None
    game_night.start(room, ["trivia"])
    assert game_night.advance(room) is None and room.night["finished"]
    assert game_night.advance(room) is None and not game_night.replay(room)


def test_result_rows_without_a_player_score_nothing():
    room = party_room()
    game_night.start(room, ["trivia", "atlas"])
    game_night.record_game(room, ["junk", {"rank": 1}, {"playerID": "p0", "name": "P0", "rank": 1, "score": 5}])
    assert list(room.night["totals"]) == ["p0"]


def test_the_picker_with_odd_numbers(client):
    got = client.get("/api/picker?players=lots&minutes=ages").get_json()
    assert got["success"] and got["players"] == 4


def spoken(room):
    return [line["moment"] for line in room.host_queue]


def test_the_host_is_silent_without_a_night():
    room = party_room()
    show_host.night_opened(room), show_host.game_up_next(room), show_host.night_closed(room)
    assert show_host.say(room, "game_won") is None and show_host.shout(room) is None
    game_night.start(room, ["trivia"])
    assert show_host.say(room, "a moment with no lines") is None


@pytest.mark.parametrize("answered,right,players,moment", [
    ("", "", 4, "answers_silence"), ("ab", "", 4, "answers_none"), ("abcd", "abcd", 4, "answers_all"),
    ("abc", "a", 4, "answers_one"), ("abcde", "ab", 5, "answers_most_wrong"), ("abcd", "abc", 4, None),
    ("a", "a", 0, None)])
def test_what_the_host_says_about_an_answer(answered, right, players, moment):
    room = party_room()
    game_night.start(room, ["trivia"])
    room.host_queue = []
    line = show_host.answers_revealed(room, list(answered), list(right), players, rng=Rigged(0.0))
    assert (line is not None) is (moment is not None) and spoken(room) == ([moment] if moment else [])
    if moment not in (None, "answers_silence", "answers_none"):
        assert show_host.answers_revealed(room, list(answered), list(right), players, rng=Rigged(0.99)) is None


@pytest.mark.parametrize("points,before,played,winners,said", [
    ((5, 5), None, 1, 2, ["game_tied", "close_race"]),
    ((5, 1), "p1", 1, 1, ["game_won", "lead_change"]),
    ((90, 1), "p0", 2, 1, ["game_won", "runaway"]),
    ((6, 5), "p0", 2, 1, ["game_won", "close_race"]),
    ((9, 5, 1), "p0", 2, 1, ["game_won", "last_place"]),
    ((9, 5), "p0", 2, 1, ["game_won", "lead_kept"]),
    ((9, 5), "p0", 1, 1, ["game_won"]),
    ((9,), None, 2, 1, ["game_won"]),
])
def test_what_the_host_says_after_a_game(monkeypatch, points, before, played, winners, said):
    room = party_room()
    game_night.start(room, ["trivia"])
    monkeypatch.setattr(show_host, "RUNAWAY_POINTS", 50)
    room.host_queue = []
    room.night["totals"] = {f"p{i}": p for i, p in enumerate(points)}
    room.night["history"] = [{}] * played
    show_host.game_finished(room, [{"playerID": f"p{i}", "name": f"P{i}", "rank": 1} for i in range(winners)],
                            [{"playerID": before, "points": 1}] if before else [], rng=Rigged(0.0))
    assert spoken(room) == said


def test_a_game_nobody_wins():
    room = party_room(game="truth_or_dare")
    game_night.start(room, ["truth_or_dare"])
    room.host_queue = []
    show_host.game_finished(room, [{"playerID": "p0", "name": "P0", "rank": 1}], [])
    assert "game_won" not in spoken(room)


def test_a_party_script_with_no_cheers(monkeypatch):
    script = {"shouts": [], "shouts_noname": []}
    monkeypatch.setattr(night_party, "_script", lambda party: script)
    assert night_party.shout_script({}) == [("Everybody, make some noise!", "cheer")]


def test_lines_for_the_voice_pack_skip_what_is_not_there():
    plain = night_party.pack_lines()
    assert night_party.pack_lines(names=["", "  "]) == plain
    named = night_party.pack_lines(names=["Venkat"], occasions=("birthday", "no such occasion"))
    assert len(named) > len(plain) and any("Venkat" in text for text, _ in named)


# --- asking an AI ------------------------------------------------------------

class Reply(io.BytesIO):
    """What ``urlopen`` hands back."""

    def __enter__(self):
        return self


def openai_says(monkeypatch, content):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    asked = []

    def urlopen(req, timeout=None):
        asked.append(json.loads(req.data))
        if isinstance(content, Exception):
            raise content
        return Reply(json.dumps({"choices": [{"message": {"content": content}}]}).encode())
    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    return asked


def gemini_says(monkeypatch, content):
    def ask(prompt):
        if isinstance(content, Exception):
            raise content
        return SimpleNamespace(text=content)
    monkeypatch.setattr(topic_gen, "_genai_model", lambda **k: SimpleNamespace(generate_content=ask))


@pytest.fixture(autouse=True)
def no_ai(monkeypatch):
    for key in ("OPENAI_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.delenv(key, raising=False)


def http_error(body):
    return urllib.error.HTTPError("https://api.openai.com", 401, "Unauthorized", {}, io.BytesIO(body))


def test_items_from_either_ai(monkeypatch):
    openai_says(monkeypatch, '```json\n{"items": ["a"]}\n```')
    assert llm_json.json_items("?")[0] == ["a"]
    monkeypatch.delenv("OPENAI_API_KEY")
    gemini_says(monkeypatch, '["b"]')
    assert llm_json.json_items("?")[0] == ["b"]


@pytest.mark.parametrize("answer,why", [
    ('{"items": "none"}', "did not return a list"), ("not json", "could not parse"),
    (http_error(b'{"error": {"message": "bad key"}}'), "bad key"), (http_error(b"<html>"), "Unauthorized"),
    (TimeoutError("slow"), "slow")])
def test_an_openai_answer_that_is_no_use(monkeypatch, answer, why):
    openai_says(monkeypatch, answer)
    with pytest.raises(llm_json.LLMError, match=why):
        llm_json._openai("?", "system")


def test_a_gemini_answer_that_is_no_use(monkeypatch):
    gemini_says(monkeypatch, RuntimeError("quota"))
    with pytest.raises(llm_json.LLMError, match="quota"):
        llm_json._gemini("?", "system")


def test_the_twenty_questions_answerer(monkeypatch):
    monkeypatch.setattr(twenty_ai, "_cache", {})
    monkeypatch.setattr(twenty_ai, "_fails", 2)
    assert not twenty_ai.configured()
    assert twenty_ai.answer_or_none("Mango", "food", "Is it a fruit?") is None and twenty_ai._fails == 3
    asked = openai_says(monkeypatch, "Yes.")
    assert twenty_ai.configured() and not twenty_ai.healthy()
    assert twenty_ai.answer("Mango", "food", "Is it a fruit?") == "yes"
    assert twenty_ai.healthy()                       # one good answer and it is back
    assert twenty_ai.answer("mango", "food", "is it a FRUIT") == "yes" and len(asked) == 1
    monkeypatch.delenv("OPENAI_API_KEY")
    gemini_says(monkeypatch, "It depends")
    twenty_ai._cache.update({(str(i), ""): "no" for i in range(5001)})
    assert twenty_ai.answer("Mango", "food", "Is it green?") == "sometimes"
    assert len(twenty_ai._cache) == 1                # the memory does not grow for ever


@pytest.mark.parametrize("kind,item", [
    ("quiz", "not a question"), ("quiz", {"question": "Q", "options": ["a"], "correct_answer": 0}),
    ("wyr", 5), ("wyr", "Tea or coffee?"), ("headsup", "x" * 41), ("headsup", "y")])
def test_deck_items_that_are_refused(kind, item):
    assert ai_decks.validate(kind, item) is None


def test_the_deck_cache(monkeypatch, tmp_path):
    path = tmp_path / "decks.json"
    monkeypatch.setenv("DECKS_CACHE_PATH", str(path))
    path.write_text("[1, 2]")
    ai_decks._cache_put("k", ["a"])
    assert ai_decks._cache_get("k") == ["a"]
    path.write_text(json.dumps({str(i): [] for i in range(300)}))
    ai_decks._cache_put("k", ["b"])
    kept = json.loads(path.read_text())
    assert len(kept) == 300 and "0" not in kept and kept["k"] == ["b"]
    monkeypatch.setenv("DECKS_CACHE_PATH", str(path / "below.json"))
    ai_decks._cache_put("k", ["c"])


# --- brain puzzles -----------------------------------------------------------

@pytest.mark.parametrize("make", [brain_puzzles._analogy, brain_puzzles._odd_word])
def test_a_word_puzzle_with_no_words_left(monkeypatch, make):
    monkeypatch.setattr(content_service, "pick_one", lambda room, kind: None)
    puzzle = make(3, random.Random(1), room=party_room())
    assert puzzle["answer"] in puzzle["options"]


def test_puzzles_over_http(client):
    got = client.get("/api/brain/puzzles?level=hard&count=some&device=phone-1").get_json()
    assert got["level"] == 3 and len(got["puzzles"]) == 10


# --- Game Center sign-in -----------------------------------------------------

def certificate(key, encoding):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.x509.oid import NameOID
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "test")])
    now = dt.datetime.now(dt.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(1).not_valid_before(now - dt.timedelta(days=1)).not_valid_after(now + dt.timedelta(days=1))
            .sign(key, hashes.SHA256()))
    return cert.public_bytes(encoding)


def signed_in(**change):
    import time
    return {"playerID": "G:1", "bundleID": gc_auth._bundle_ids()[0] if isinstance(gc_auth._bundle_ids(), (list, tuple))
            else sorted(gc_auth._bundle_ids())[0], "signature": "AAAA", "salt": "AAAA",
            "timestamp": int(time.time() * 1000),
            "publicKeyURL": "https://static.gc.apple.com/public-key/gc-prod-10.cer", **change}


@pytest.mark.parametrize("body,why", [
    ("not an object", "no body"), (signed_in(playerID=""), "missing player id"), (signed_in(bundleID="x"), "not this app"),
    (signed_in(timestamp="now"), "bad timestamp"), (signed_in(timestamp=float("inf")), "bad timestamp"),
    (signed_in(timestamp=1), "stale")])
def test_sign_ins_that_are_refused(body, why):
    with pytest.raises(gc_auth.AuthError, match=why):
        gc_auth.verify(body)


def test_certificates_that_are_refused(app, monkeypatch):
    from cryptography.hazmat.primitives.asymmetric import ec, rsa
    from cryptography.hazmat.primitives.serialization import Encoding
    rsa_key = rsa.generate_private_key(65537, 2048)
    assert gc_auth._load_certificate(certificate(rsa_key, Encoding.PEM))
    with pytest.raises(gc_auth.AuthError, match="unreadable"):
        gc_auth._load_certificate(b"not a certificate")
    monkeypatch.setattr(gc_auth, "_cert_cache", {str(i): (0, b"") for i in range(17)})
    with app.app_context():
        monkeypatch.setattr(gc_auth, "_download", lambda url: b"x" * (gc_auth._CERT_MAX_BYTES + 1))
        with pytest.raises(gc_auth.AuthError, match="too large"):
            gc_auth.verify(signed_in())
        monkeypatch.setattr(gc_auth, "_download",
                            lambda url: certificate(ec.generate_private_key(ec.SECP256R1()), Encoding.DER))
        with pytest.raises(gc_auth.AuthError, match="unexpected key type"):
            gc_auth.verify(signed_in())
    assert len(gc_auth._cert_cache) == 1


def test_a_certificate_is_never_read_past_its_limit(monkeypatch):
    asked = []

    class Opener:
        def open(self, req, timeout):
            asked.append(req.full_url)
            return Reply(b"x" * (gc_auth._CERT_MAX_BYTES * 2))
    monkeypatch.setattr(gc_auth, "_opener", Opener())
    assert len(gc_auth._download("https://static.gc.apple.com/a.cer")) == gc_auth._CERT_MAX_BYTES + 1
    assert asked == ["https://static.gc.apple.com/a.cer"]


# --- starting the server -----------------------------------------------------

def test_a_google_sign_in_without_a_token(app, client, monkeypatch):
    monkeypatch.setitem(app.config, "GOOGLE_CLIENT_ID", "test-client")
    for body in ({}, {"credential": ""}, {"credential": 5}, ["x"]):
        assert client.post("/login", json=body).status_code == 400


def test_open_to_every_origin_only_when_asked(monkeypatch):
    from app import config                  # the one it reads: another test reloads the module
    monkeypatch.setattr(config["development"], "SOCKETIO_CORS_ORIGINS", "*")
    _, socketio = create_app("development")
    assert socketio.server.eio.cors_allowed_origins == "*"


@pytest.mark.parametrize("cap,kept", [("1200", 1200), ("-5", 0), ("lots", 500000)])
def test_the_voice_budget(monkeypatch, cap, kept):
    monkeypatch.setenv("TTS_DAILY_CHAR_CAP", cap)
    assert runpy.run_path(str(ROOT / "config.py"))["Config"].TTS_DAILY_CHAR_CAP == kept


@pytest.mark.parametrize("flag,debug", [("", False), ("1", True), ("no", False)])
def test_running_it_on_a_laptop(monkeypatch, flag, debug):
    from flask_socketio import SocketIO
    ran = []
    monkeypatch.setenv("FLASK_DEBUG", flag)
    monkeypatch.setattr(SocketIO, "run", lambda self, app, **k: ran.append((app, k)))
    runpy.run_path(str(ROOT / "app.py"), run_name="__main__")
    (started, options), = ran
    assert options["debug"] is options["use_reloader"] is debug and started.config["DEBUG"] is debug


@pytest.mark.parametrize("grpc_works", [True, False])
def test_the_hosted_server_patches_first_and_never_debugs(monkeypatch, grpc_works):
    from gevent import monkey
    done = []
    monkeypatch.setattr(monkey, "patch_all", lambda: done.append("patched"))
    fake = types.ModuleType("grpc.experimental.gevent")
    if grpc_works:
        fake.init_gevent = lambda: done.append("grpc")
    parent = types.ModuleType("grpc.experimental")
    parent.gevent = fake
    top = types.ModuleType("grpc")
    top.experimental = parent
    for name, module in (("grpc", top), ("grpc.experimental", parent), ("grpc.experimental.gevent", fake)):
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.setenv("SOCKETIO_ASYNC_MODE", "threading")
    monkeypatch.delenv("FLASK_DEBUG", raising=False)
    started = runpy.run_path(str(ROOT / "wsgi.py"))
    assert done == (["patched", "grpc"] if grpc_works else ["patched"])
    assert started["app"].config["DEBUG"] is False and started["socketio"]
