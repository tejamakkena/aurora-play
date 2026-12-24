"""Where questions, puzzles and voices come from: what is refused, what is kept
and what happens when the outside world (an AI, a quiz site, the disk) fails."""

import base64
import importlib.util
import io
import json
import os
import random
import runpy
import sys
import threading
import urllib.request
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
from flask import Flask

from games import content_service as cs
from games import llm_json, neuropulse, profiles, topic_gen, travel_items, voice
from utils.room_manager import RoomRegistry

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("render_voice_pack_edges", ROOT / "tools" / "render_voice_pack.py")
pack = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pack)


class Reply(io.BytesIO):
    """What ``urlopen`` hands back."""

    def __init__(self, body, status=200):
        super().__init__(body if isinstance(body, bytes) else json.dumps(body).encode())
        self.status = status

    def __enter__(self):
        return self


def web(monkeypatch, *answers):
    """The internet: each request gets the next answer (the last one repeats)."""
    asked = []

    def urlopen(req, timeout=None):
        asked.append(req.full_url)
        answer = answers[min(len(asked), len(answers)) - 1]
        if isinstance(answer, Exception):
            raise answer
        return Reply(*answer) if isinstance(answer, tuple) else Reply(answer)
    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    return asked


def gemini(monkeypatch, answer):
    def ask(prompt):
        if isinstance(answer, Exception):
            raise answer
        return SimpleNamespace(text=answer)
    monkeypatch.setattr(topic_gen, "_genai_model", lambda **k: SimpleNamespace(generate_content=ask))


@pytest.fixture(autouse=True)
def alone(monkeypatch, tmp_path):
    """No keys, and nothing written outside this test's own folder."""
    for key in ("OPENAI_API_KEY", "GEMINI_API_KEY", "ELEVENLABS_API_KEY", "TTS_PROVIDER", "TTS_PREWARM", "TTS_MODEL"):
        monkeypatch.delenv(key, raising=False)
    for key, name in (("TOPIC_CACHE_PATH", "topics.json"), ("TOPIC_SERVED_PATH", "topics_served.json"),
                      ("OPENTDB_TOKEN_PATH", "token.txt"), ("TRAVEL_ITEMS_POOL_PATH", "travel.json"),
                      ("TRAVEL_ITEMS_SERVED_PATH", "travel_served.json"), ("TTS_CACHE_PATH", "voice")):
        monkeypatch.setenv(key, str(tmp_path / name))
    monkeypatch.setenv("TTS_DAILY_CHAR_CAP", "1000000")
    monkeypatch.setattr(topic_gen, "_opentdb_token_value", None)
    topic_gen._CACHE.clear()
    yield
    topic_gen._CACHE.clear()


@pytest.fixture
def full_disk(tmp_path):
    """A path nothing can be written below."""
    (tmp_path / "file").write_text("in the way")
    return str(tmp_path / "file" / "below.json")


# --- the question library ----------------------------------------------------

JUNK = [None, 5, True, "", "   ", [], ["a"], ["same", "same"], [1, 2], [1, 2, 3], ["a", "b", "c", "d"], {}, {"x": 1},
        {"fact": "No blank", "answer": "a"}, {"fact": "A ____ thing", "answer": ""}, {"lot": "Gold", "value": 11},
        {"lot": "Gold", "value": True}, {"question": "Q?", "options": ["a"], "correct_answer": 0},
        {"a": "Bird", "b": "", "c": "Bee", "answer": "Hive"}, {"words": ["a", "b"], "answer": "a", "why": "w"},
        {"words": ["Ant", "Bee", "Cat", "Dog"], "answer": "Eel", "why": "It swims."},
        {"true": "Same.", "false": "Same.", "why": "w"}, {"word": "Rain", "songs": []}]


@pytest.mark.parametrize("kind", sorted(cs.KINDS))
def test_every_item_survives_being_saved_and_junk_does_not(kind):
    """A generated item is written to disk with ``dump`` and read back with
    ``parse``, so the two have to agree for every kind of question."""
    spec, items = cs.KINDS[kind], cs.all_items(kind)
    for item in items:
        again = spec.parse(json.loads(json.dumps(spec.dump(item))))
        assert again is not None and spec.key(again) == spec.key(item), item
    for raw in JUNK:
        got = spec.parse(raw)
        assert got is None or spec.key(got), (kind, raw)     # refused, or something usable


@pytest.mark.parametrize("parse,raw,item", [
    (cs._parse_bluff, ["The ____ is big", "whale"], ("The ____ is big", "whale")),
    (cs._parse_pair, {"left": "Hot", "right": "Cold"}, ("Hot", "Cold")),
    (cs._parse_pair, ["Hot", "hot"], None), (cs._parse_wyr, ["Fly", "fly"], None),
    (cs._parse_host_fact, ["A.", "B.", "Why."], ("A.", "B.", "Why.")),
    (cs._parse_song_word, {"word": "Rain", "hindi": "Baarish", "songs": ["One", "Two"]},
     {"word": "Rain", "hint": "Baarish", "songs": ["One", "Two"]}),
    (cs._parse_song_word, {"word": "Rain", "songs": ["1", "2", "3", "4"]}, None)])
def test_other_shapes_an_ai_may_answer_in(parse, raw, item):
    assert parse(raw) == item


def room_of(*ids):
    room = RoomRegistry().create("herd")
    for pid in ids:
        room.add_player(pid, pid.upper(), f"s-{pid}")
    return room


def test_history_is_not_needed_to_ask_a_question(monkeypatch):
    class Frozen:
        __slots__ = ("players",)
    frozen = Frozen()
    frozen.players = []
    assert cs._room_history(frozen, "herd") == []
    room = room_of("a")
    cs.record(room, "herd", ["", None])
    assert cs.recency(room, "herd") == {}
    monkeypatch.setitem(cs.KINDS, "nothing", cs._plain_kind("nothing", lambda: [], cs._parse_any_text))
    assert cs.pick(room, "nothing") == [] and cs.pick_one(room, "nothing") is None
    assert cs.generate("nothing") == []


def test_what_the_tv_has_seen_stays_when_sets_are_joined():
    joined = cs.SeenSet({"a"}, {"a"}) | cs.SeenSet({"b"}, {"b"})
    assert joined == {"a", "b"} and joined.tv == {"a", "b"}


@pytest.mark.parametrize("value,seconds", [("5", 5.0), ("-1", 0.0), ("often", 30.0)])
def test_how_often_history_is_saved(monkeypatch, value, seconds):
    monkeypatch.setenv("CONTENT_HEARD_FLUSH_SECONDS", value)
    assert cs._heard_flush_seconds() == seconds


def test_a_pool_that_cannot_be_saved(monkeypatch, full_disk):
    monkeypatch.setenv("CONTENT_POOL_PATH", full_disk)
    assert cs.add_runtime("herd", ["Name something you would find on the moon"]) == 1


@pytest.mark.parametrize("fails", [False, True])
def test_a_refill_runs_once_in_the_background(monkeypatch, fails):
    monkeypatch.setenv("CONTENT_AUTO_REFILL", "1")
    assert not cs._auto_refill_enabled()                     # never from a test by accident
    monkeypatch.setattr(cs, "_auto_refill_enabled", lambda: True)
    go, done = threading.Event(), []

    def refill(kind):
        assert go.wait(5)
        done.append(kind)
        if fails:
            raise RuntimeError("the AI is down")
    monkeypatch.setattr(cs, "refill", refill)
    assert cs.request_refill("herd") and not cs.request_refill("herd")
    worker = next(t for t in threading.enumerate() if t.name == "content-refill-herd")
    go.set()
    worker.join(5)
    assert done == ["herd"] and "herd" not in cs._refilling
    assert not cs.request_refill("herd")                     # not again so soon


def test_new_items_when_nobody_answers(monkeypatch):
    def down(prompt):
        raise llm_json.LLMError("no credit left")
    monkeypatch.setattr(llm_json, "json_items", down)
    monkeypatch.setattr(topic_gen, "_opentdb_batch", lambda *a: 1 / 0)
    assert cs.generate("herd") == [] and cs.last_llm_error == "no credit left"
    assert cs.generate("mc") == []


def test_new_items_skip_what_is_already_there(monkeypatch):
    old = cs.all_items("herd")[0]
    monkeypatch.setattr(llm_json, "json_items", lambda prompt: ([old, 5, "Name a thing on Mars", "Name a thing on Mars"], "x"))
    assert cs.generate("herd") == ["Name a thing on Mars"]


# --- questions about any topic -----------------------------------------------

@pytest.mark.parametrize("check,item", [
    (topic_gen._tts_clean, " padded"), (topic_gen.validate_question, "text"),
    (topic_gen.validate_question, {"question": "Q" * 301}),
    (topic_gen.validate_question, {"question": "Q?", "options": ["a" * 121, "b", "c", "d"], "correct_answer": 0}),
    (topic_gen.validate_secret, 5), (topic_gen.validate_hot_take, 5), (topic_gen.validate_hot_take, "Is it? " * 40 + "?")])
def test_generated_items_that_are_refused(check, item):
    assert check(item)[0] is False


@pytest.fixture
def google(monkeypatch):
    made = []
    fake = ModuleType("google.generativeai")
    fake.configure = lambda api_key: made.append(api_key)
    fake.GenerativeModel = lambda *a, **k: made.append((a, k)) or "model"
    fake.GenerationConfig = dict
    parent = ModuleType("google")
    parent.generativeai = fake
    monkeypatch.setitem(sys.modules, "google", parent)
    monkeypatch.setitem(sys.modules, "google.generativeai", fake)
    return made


def test_the_gemini_model(monkeypatch, google):
    with pytest.raises(topic_gen._GenError, match="not set"):
        topic_gen._genai_model()
    monkeypatch.setenv("GEMINI_API_KEY", "g-test")
    assert topic_gen._genai_model() == topic_gen._genai_model(temperature=0.5) == "model"
    assert google[0] == "g-test" and google[1][1] == {} and "0.5" in str(google[3][1]), google
    monkeypatch.setitem(sys.modules, "google.generativeai", None)
    with pytest.raises(topic_gen._GenError, match="not installed"):
        topic_gen._genai_model()


@pytest.mark.parametrize("get,raw,kept", [
    (topic_gen.get_secrets, [" Mango ", 5], ["Mango"]),
    (topic_gen.get_hot_takes, ["Is mango the best fruit?", "No question"], ["Is mango the best fruit?"]),
    (topic_gen.get_questions, [{"question": "Which is yellow?", "options": list("abcd"), "correct_answer": 1}, "x"],
     [{"question": "Which is yellow?", "options": list("abcd"), "correct_answer": 1}])])
def test_items_about_a_topic_are_remembered_for_the_phone(monkeypatch, get, raw, kept):
    monkeypatch.setattr(llm_json, "json_items", lambda prompt: (raw, "x"))
    assert get("zzyzx mangoes", 1, device="phone-1") == kept
    assert get("zzyzx mangoes", 1, device="phone-2") == kept       # saved for the next phone
    monkeypatch.setattr(llm_json, "json_items", lambda prompt: ([], "x"))
    assert get("zzyzx mangoes", 1, device="phone-1") != kept       # but never twice to one


def test_an_unknown_kind_of_item():
    with pytest.raises(topic_gen._GenError, match="unknown kind"):
        topic_gen._llm_batch("riddles", "cats", 3)


def test_a_topic_inside_a_longer_word():
    assert topic_gen.topic_to_opentdb_category("cricketers") == topic_gen.topic_to_opentdb_category("cricket")


ONE = {"response_code": 0, "results": ["junk", {
    "category": "Sports", "question": "Who bowls?", "correct_answer": "A bowler",
    "incorrect_answers": ["A singer", "A baker", "A pilot"]}]}


def test_a_quiz_site_token_is_kept_and_reused(monkeypatch):
    asked = web(monkeypatch, {"response_code": 0, "token": "t1"}, ONE)
    assert len(topic_gen._opentdb_batch("cricket", 21, 1)) == 1
    assert topic_gen._opentdb_token_path().read_text() == "t1" and "token=t1" in asked[1]
    assert topic_gen._opentdb_token() == "t1"                       # from memory
    monkeypatch.setattr(topic_gen, "_opentdb_token_value", None)
    assert topic_gen._opentdb_token() == "t1" and len(asked) == 2   # from the file


def test_a_quiz_site_token_that_expired(monkeypatch):
    topic_gen._opentdb_token_path().write_text("old")
    asked = web(monkeypatch, {"response_code": 3}, {"response_code": 0, "token": "new"}, ONE)
    assert len(topic_gen._opentdb_batch("cricket", 21, 1)) == 1
    assert "token=old" in asked[0] and "token=new" in asked[2]


@pytest.mark.parametrize("reset", [{"response_code": 0}, TimeoutError()])
def test_a_quiz_site_that_ran_out_of_questions(monkeypatch, reset):
    topic_gen._opentdb_token_path().write_text("t")
    asked = web(monkeypatch, {"response_code": 4}, reset, ONE)
    assert len(topic_gen._opentdb_batch("cricket", 21, 1)) == 1 and "command=reset" in asked[1]


def test_a_quiz_site_token_that_cannot_be_saved(monkeypatch, full_disk):
    monkeypatch.setenv("OPENTDB_TOKEN_PATH", full_disk)
    web(monkeypatch, {"response_code": 0, "token": "t1"})
    assert topic_gen._opentdb_token() == "t1"
    topic_gen._opentdb_drop_token()
    assert topic_gen._opentdb_token_value is None


@pytest.mark.parametrize("answer", [["not", "an", "object"], {"response_code": 0, "results": "none"}, {"response_code": 5}])
def test_a_quiz_site_that_answers_nonsense(monkeypatch, answer):
    monkeypatch.setattr(topic_gen, "_opentdb_token", lambda: None)
    web(monkeypatch, answer)
    with pytest.raises(topic_gen._GenError):
        topic_gen._opentdb_batch("cricket", 21, 1)


def test_the_topic_cache(monkeypatch, tmp_path, full_disk):
    path = topic_gen._cache_path()
    path.write_text("[1]")
    topic_gen._cache_load()
    assert topic_gen._CACHE == {}
    path.write_text(json.dumps({"cats": {"secrets": ["Tiger"]}, "dogs": "junk"}))
    topic_gen._cache_load()
    assert topic_gen._cache_get("cats", "secrets") == ["Tiger"] and "dogs" not in topic_gen._CACHE
    monkeypatch.setattr(topic_gen, "_CACHE_MAX_TOPICS", 1)
    topic_gen._cache_add("birds", "secrets", [])
    topic_gen._cache_add("fish", "secrets", ["Tuna"])
    assert list(topic_gen._CACHE) == ["fish"]
    monkeypatch.setenv("TOPIC_CACHE_PATH", full_disk)
    topic_gen._cache_save()


def test_what_a_phone_was_served(monkeypatch, full_disk):
    path = topic_gen._served_path()
    path.write_text("[1]")
    assert topic_gen._served_get("phone") == set()
    topic_gen._served_add("phone", ["One", "one", ""])
    assert topic_gen._served_get("phone") == {"one"}
    path.write_text(json.dumps({"phone": "junk"}))
    topic_gen._served_add("phone", ["Two"])
    assert topic_gen._served_get("phone") == {"two"}
    monkeypatch.setenv("TOPIC_SERVED_PATH", full_disk)
    topic_gen._served_add("phone", ["Three"])
    monkeypatch.delenv("TOPIC_SERVED_PATH")
    assert topic_gen._served_path() == ROOT / "data" / "topic_served.json"


@pytest.mark.parametrize("raw,texts", [('"text"', []), ("{", []), ('["a"]', ["a"]), (None, [])])
def test_what_a_phone_says_it_has_seen(raw, texts):
    assert topic_gen._parse_exclude(raw) == texts


# --- Travel Mode -------------------------------------------------------------

def travel(answer, **change):
    return {"prompt": f"Which thing is number {len(answer)}?", "answer": answer, "accepts": [], "hint": "Think.",
            "fact": "A fact.", **change}


@pytest.mark.parametrize("item", ["text", travel("Comb", accepts=[""]), travel("Comb", accepts=["x" * 41]), travel("!!")])
def test_travel_items_that_are_refused(item):
    assert not travel_items.validate_item(item)[0]


def test_travel_answers_from_an_ai(monkeypatch):
    assert travel_items._coerce("text") is None
    assert travel_items._coerce(travel("Comb", accepts="a comb"))["accepts"] == ["a comb"]
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    web(monkeypatch, {"choices": [{"message": {"content": "```json\n[1]\n```"}}]}, TimeoutError("slow"))
    assert travel_items._openai_batch("?") == [1]
    with pytest.raises(travel_items.GenError, match="slow"):
        travel_items._openai_batch("?")
    for text in ("not json", '{"items": 5}'):
        with pytest.raises(travel_items.GenError):
            travel_items._parse_items(text)
    gemini(monkeypatch, "[2]")
    assert travel_items._gemini_batch("?") == [2]
    gemini(monkeypatch, RuntimeError("quota"))
    with pytest.raises(travel_items.GenError, match="quota"):
        travel_items._gemini_batch("?")


def test_travel_items_stop_at_what_was_asked_for(monkeypatch, full_disk):
    monkeypatch.setenv("TRAVEL_ITEMS_POOL_PATH", full_disk)
    monkeypatch.setattr(travel_items, "_openai_batch", lambda prompt: ["junk", travel("Comb"), travel("Moon"), travel("River")])
    items, source = travel_items.get_items("riddle", 1, "phone")
    assert len(items) == 1 and source == "openai"
    monkeypatch.delenv("TRAVEL_ITEMS_POOL_PATH")
    assert travel_items._pool_path().parent == ROOT / "data"


# --- the cloud voice ---------------------------------------------------------

class Socket:
    def __init__(self, *replies):
        self.replies = list(replies)

    def send(self, data):
        pass

    def recv(self):
        return self.replies.pop(0)

    def close(self):
        raise OSError("already gone")


SOUND = json.dumps({"type": "response.output_audio.delta", "delta": base64.b64encode(b"\x01\x00" * 9).decode()})
DONE = json.dumps({"type": "response.done", "response": {"status": "completed"}})


@pytest.mark.parametrize("replies,why", [
    ([""], "closed early"), ([json.dumps({"type": "response.done", "response": {"status": "failed"}})], "failed"),
    (["{"], "request failed")])
def test_a_live_voice_that_breaks_off(monkeypatch, replies, why):
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    monkeypatch.setattr(voice, "_realtime_connect", lambda *a: Socket(*replies))
    with pytest.raises(voice.VoiceError, match=why):
        voice.synthesize_speech("Hello")


@pytest.mark.parametrize("problem, why", [(OSError("no route"), "request failed: no route"),
                                          (voice.VoiceError("not installed"), "^not installed")])
def test_a_live_voice_that_cannot_be_reached(monkeypatch, problem, why):
    monkeypatch.setenv("OPENAI_API_KEY", "k")

    def refuse(*a):
        raise problem
    monkeypatch.setattr(voice, "_realtime_connect", refuse)
    with pytest.raises(voice.VoiceError, match=why):
        voice.synthesize_speech("Hello")


def test_a_live_voice_that_never_finishes(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    monkeypatch.setattr(voice, "_realtime_connect", lambda *a: Socket(SOUND))
    clock = iter([0.0, 1e9])
    monkeypatch.setattr(voice.time, "monotonic", lambda: next(clock))
    with pytest.raises(voice.VoiceError, match="timed out"):
        voice.synthesize_speech("Hello")


def test_the_live_voice_library(monkeypatch):
    fake = ModuleType("websocket")
    fake.create_connection = lambda url, header, timeout: (url, header, timeout)
    monkeypatch.setitem(sys.modules, "websocket", fake)
    assert voice._realtime_connect("wss://x", ["h"], 3) == ("wss://x", ["h"], 3)
    monkeypatch.setitem(sys.modules, "websocket", None)
    with pytest.raises(voice.VoiceError, match="not installed"):
        voice._realtime_connect("wss://x", [], 3)


def eleven(monkeypatch):
    monkeypatch.setenv("TTS_PROVIDER", "elevenlabs")
    monkeypatch.setenv("ELEVENLABS_API_KEY", "k")
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "v")


def mp3(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    monkeypatch.setenv("TTS_MODEL", "tts-1")


@pytest.mark.parametrize("provider", [eleven, mp3])
@pytest.mark.parametrize("answer", [(b"sound", 500), b"", TimeoutError("slow")])
def test_a_voice_that_does_not_answer(monkeypatch, provider, answer):
    provider(monkeypatch)
    web(monkeypatch, answer)
    with pytest.raises(voice.VoiceError):
        voice.synthesize_speech("Hello")


@pytest.mark.parametrize("provider", [eleven, mp3])
def test_a_line_is_only_paid_for_once(monkeypatch, provider):
    provider(monkeypatch)
    asked = web(monkeypatch, b"sound")
    assert voice.synthesize_speech("Hello")[0] == voice.synthesize_speech("Hello")[0] == b"sound"
    assert len(asked) == 1


@pytest.mark.parametrize("provider", [eleven, mp3, lambda m: m.setenv("OPENAI_API_KEY", "k")], ids=["eleven", "mp3", "live"])
def test_a_voice_with_nowhere_to_save(monkeypatch, provider, full_disk):
    provider(monkeypatch)
    monkeypatch.setattr(voice, "_realtime_connect", lambda *a: Socket(SOUND, DONE))
    web(monkeypatch, b"sound")
    monkeypatch.setenv("TTS_CACHE_PATH", full_disk)

    def unreadable(self):
        raise OSError("disk error")
    monkeypatch.setattr(Path, "is_file", unreadable)
    assert voice.synthesize_speech("Hello")[0]


def test_a_voice_without_a_key(monkeypatch):
    monkeypatch.setenv("TTS_MODEL", "tts-1")
    with pytest.raises(voice.VoiceError, match="not set"):
        voice.synthesize_speech("Hello")


def test_the_daily_voice_budget(monkeypatch):
    monkeypatch.setenv("TTS_DAILY_CHAR_CAP", "lots")
    assert voice._daily_cap() == 500000
    monkeypatch.setenv("TTS_DAILY_CHAR_CAP", "3")
    monkeypatch.setattr(voice, "_cap_day", None)
    voice._check_cap(3)
    with pytest.raises(voice.VoiceError, match="daily TTS cap"):
        voice._check_cap(1)


def test_locks_for_old_lines_are_dropped(monkeypatch):
    busy = threading.Lock()
    monkeypatch.setattr(voice, "_locks", {"busy": busy, **{str(i): threading.Lock() for i in range(2001)}})
    with busy:
        voice._key_lock("new")
    assert set(voice._locks) == {"busy", "new"}


def test_getting_lines_ready_early(monkeypatch, caplog):
    assert not voice._voice_ready()
    eleven(monkeypatch)
    assert voice._voice_ready()
    monkeypatch.setattr(voice, "synthesize_speech", lambda *a: 1 / 0)
    voice._prewarm_one("Hello", None)                        # logged, never raised
    assert "prewarm failed" in caplog.text


@pytest.fixture
def phone():
    app = Flask(__name__)
    app.register_blueprint(voice.voice_bp, url_prefix="/voice")
    return app.test_client()


def test_a_line_too_long_for_an_address(phone):
    assert phone.get("/voice/tts?text=" + "a" * 2001).status_code == 413


OPTIONS = ["Delhi", "Mumbai", "Chennai", "Kolkata"]


@pytest.mark.parametrize("said,ai,correct,method", [
    ("option b", None, True, "letter"), ("the third one", None, False, "letter"), ("mumbai", None, True, "fuzzy"),
    ("Chennai", None, False, "fuzzy"), ("the city of dreams", "Yes.", True, "llm"), ("somewhere nice", "no", False, "llm"),
    ("somewhere nice", "maybe", None, "none"), ("somewhere nice", RuntimeError(), None, "none"),
    ("somewhere nice", None, None, "none")])
def test_marking_a_spoken_answer(monkeypatch, phone, said, ai, correct, method):
    if ai is not None:
        gemini(monkeypatch, ai)
    got = phone.post("/voice/grade", json={"question": "Largest city?", "options": OPTIONS, "correct_answer": 1,
                                           "transcript": said}).get_json()
    assert (got["correct"], got["method"]) == (correct, method)


# --- the mind gym ------------------------------------------------------------

def test_where_the_mind_gym_is_saved(monkeypatch, full_disk):
    neuropulse._path().write_text('{"devices": []}')
    assert neuropulse._load() == {"devices": {}}
    monkeypatch.setenv("NEURO_PATH", full_disk)
    neuropulse._save({"devices": {}})
    monkeypatch.delenv("NEURO_PATH")
    assert neuropulse._path() == ROOT / "data" / "neuropulse.json"


@pytest.mark.parametrize("last,rest,streak", [
    ("2026-05-10", "", 4), ("2026-05-11", "", 4), ("2026-02-31", "", 1), ("never", "", 1), ("2026-05-09", "", 5),
    ("2026-05-08", "2026-02-31", 5), ("2026-05-08", "", 5), ("2026-05-08", "2026-05-01", 5), ("2026-05-08", "2026-05-06", 1),
    ("2026-05-07", "", 1)])
def test_a_streak_forgives_one_day_a_week(last, rest, streak):
    assert neuropulse._advance_streak({"lastDate": last, "restUsedOn": rest, "streak": 4}, "2026-05-10") == streak


def test_only_the_latest_days_are_kept():
    days = {f"2020-{m:02d}-{d:02d}": 1 for m in range(1, 4) for d in range(1, 29)}
    entry = {"days": dict(days), "arcadeDays": dict(days)}
    neuropulse._prune(entry)
    assert list(entry["days"]) == list(entry["arcadeDays"]) == sorted(days)[-neuropulse._KEEP_DAYS:]


def test_the_board_without_friends(monkeypatch):
    neuropulse._save({"devices": {"phone-1": {"gc": "x", "name": "Ann", "days": {"2026-05-10": {"pulse": 9}}}}})
    monkeypatch.setattr(profiles, "friends_of", lambda device: 1 / 0)
    board = neuropulse.leaderboard("2026-05-10", "phone-1")
    assert [r["name"] for r in board["friends"]] == ["Ann"]


@pytest.mark.parametrize("level", [1, 5, 10])
def test_a_line_up_with_no_lucky_deal(monkeypatch, level):
    """When no random line-up has one answer, the fixed one is dealt; it must
    have exactly one too."""
    solve, solved = neuropulse.solve_culprits, []

    def unlucky(statements, suspects, liars):
        if len({(s["target"]) for s in statements}) > 1 or {s["type"] for s in statements} - {"was", "wasnt"}:
            return []
        solved.append(solve(statements, suspects, liars))
        return solved[-1] if [s["type"] for s in statements].count("wasnt") == liars else []
    monkeypatch.setattr(neuropulse, "solve_culprits", unlucky)
    step = neuropulse._liars_row(level, random.Random(3))
    assert solved[-1] == [step["answer"]]


@pytest.mark.parametrize("level", range(1, 11))
def test_a_walk_never_ends_where_it_began(level):
    for seed in range(40):
        step = neuropulse._dead_reckoning(level, random.Random(seed))
        side, at = step["visual"]["rows"], step["visual"]["start"]
        row, col = divmod(at, side)
        for move in step["visual"]["moves"]:
            name, steps = move.rsplit(" ", 1)
            dr, dc = neuropulse._COMPASS[name]
            row, col = row + dr * int(steps), col + dc * int(steps)
            assert 0 <= row < side and 0 <= col < side
        assert str(row * side + col) == step["answer"] != str(at)


# --- the tools that make the packs -------------------------------------------

@pytest.fixture
def studio(monkeypatch, tmp_path):
    """Ffmpeg and piper that only note what they were asked."""
    ran = []

    def run(cmd, **k):
        ran.append(cmd)
        if cmd[0] == "ffmpeg":
            Path(cmd[-1]).write_bytes(b"clip")
    monkeypatch.setattr(pack.subprocess, "run", run)
    monkeypatch.setattr(pack.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(pack, "PACK_DIR", tmp_path / "pack")
    monkeypatch.setattr(pack, "SAY_AS", {})
    monkeypatch.setenv("TTS_PROVIDER", "openai")             # so that it is put back afterwards
    return ran


def make_pack(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["render_voice_pack.py", *args])
    return pack.main()


def test_making_a_pack(monkeypatch, studio, tmp_path, capsys):
    args = ["--engine", "tone", "--sources", "wyr", "--no-swift", "--out", str(tmp_path / "out")]
    assert make_pack(monkeypatch, *args, "--dry-run") == 0 and not studio
    assert make_pack(monkeypatch, *args, "--limit", "50") == 0 and len(studio) == 50
    index = json.loads((tmp_path / "out" / "voicepack.json").read_text())
    assert index["engine"] == "tone" and len(index["clips"]) == 50
    assert make_pack(monkeypatch, *args, "--max-mb", "0.0001") == 0 and len(studio) == 50
    assert "reached" in capsys.readouterr().out


def test_a_pack_goes_into_the_app_unless_told_otherwise(monkeypatch, studio):
    assert make_pack(monkeypatch, "--engine", "tone", "--sources", "wyr", "--no-swift", "--limit", "1") == 0
    assert len(list(pack.PACK_DIR.glob("*.m4a"))) == 1


def test_names_and_how_they_are_said(monkeypatch, studio, tmp_path, capsys):
    said = []
    monkeypatch.setattr(pack, "render_tone", lambda text, dest, style: said.append(text) or 1 / 0)
    assert make_pack(monkeypatch, "--engine", "tone", "--sources", "", "--names", "Venkat = Ven kut, Asha,=",
                     "--out", str(tmp_path / "out")) == 0
    assert any("Ven kut" in line for line in said) and not any("Venkat" in line for line in said)
    assert "skipped" in capsys.readouterr().out


def test_a_pack_needs_its_tools(monkeypatch, studio, tmp_path):
    args = ["--sources", "wyr", "--no-swift", "--limit", "1", "--out", str(tmp_path / "out")]
    for bad in (["--sources", "nonsense"], [*args, "--engine", "piper"]):
        with pytest.raises(SystemExit):
            make_pack(monkeypatch, *bad)
    monkeypatch.setattr(pack.shutil, "which", lambda name: None)
    for bad in (args, ["--audition", str(tmp_path / "try")]):
        with pytest.raises(SystemExit, match="ffmpeg"):
            make_pack(monkeypatch, *bad)
    with pytest.raises(SystemExit, match="piper"):
        pack.make_piper_renderer("voice.onnx")


@pytest.mark.parametrize("engine,audio,suffix", [("openai", b"RIFF1234", ".wav"), ("openai", b"ID3", ".mp3"),
                                                 ("elevenlabs", b"ID3", ".mp3"), ("piper", None, ".wav")])
def test_each_voice_ends_up_as_a_clip(monkeypatch, studio, tmp_path, engine, audio, suffix):
    monkeypatch.setattr(voice, "synthesize_speech", lambda text, style=None: (audio, engine))
    assert make_pack(monkeypatch, "--engine", engine, "--piper-model", "voice.onnx", "--sources", "wyr", "--no-swift",
                     "--limit", "1", "--out", str(tmp_path / "out")) == 0
    source = studio[-1][studio[-1].index("-i") + 1]
    assert source.endswith(suffix) and not os.path.exists(source)        # nothing left behind
    assert len(list((tmp_path / "out").glob("*.m4a"))) == 1


@pytest.mark.parametrize("engine", ["openai", "elevenlabs"])
def test_hearing_a_few_lines_first(monkeypatch, studio, tmp_path, engine):
    monkeypatch.setattr(voice, "synthesize_speech", lambda text, style=None: (b"ID3", engine))
    assert make_pack(monkeypatch, "--engine", engine, "--audition", str(tmp_path / "try")) == 0
    assert len(list((tmp_path / "try").glob("*.m4a"))) == len(pack.AUDITION)


def test_a_pack_without_its_extra_files(monkeypatch, tmp_path):
    monkeypatch.setattr(pack, "__file__", str(tmp_path / "tool.py"))
    assert pack.extra_lines() == pack.party_name_specs() == [] and pack.scan_swift(["no/such/File.swift"]) == []
    monkeypatch.setitem(pack.SOURCES, "odd", lambda: ["Hi. 12. !!! Hello there."])
    assert set(pack.collect(["odd"], swift=False).values()) == {"Hi.", "Hello there."}


@pytest.mark.parametrize("tool", ["gen_song_deck_swift.py", "render_voice_pack.py"])
def test_the_tools_run_as_commands(monkeypatch, tool, capsys):
    written = []
    monkeypatch.setattr(Path, "write_text", lambda self, text, **k: written.append((self, text)))
    monkeypatch.setattr(sys, "argv", [tool, "--help"])
    try:
        runpy.run_path(str(ROOT / "tools" / tool), run_name="__main__")
    except SystemExit as stop:
        assert stop.code == 0
    assert "usage" in capsys.readouterr().out or written[0][0].suffix == ".swift"
