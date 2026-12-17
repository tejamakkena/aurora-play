"""Variety for every party game: one place that hands out prompts,
questions and words, and remembers who has already seen them.

Before this, each game drew from a small fixed list (7 Mind Meld
categories, 10 drawing prompts, 15 Spectrum spectra, 23 Bluff facts...)
and only avoided repeats inside one game -- Play Again, or the next game
night, started from scratch.

Where content comes from (all merged, deduped by a per-kind key):
  1. the lists in the engines (games/native_hub/engines/_content.py ...);
  2. the content library: games/content_library/<kind>.json, committed
     and grown offline with scripts/grow_content.py;
  3. a runtime pool the server grows in the background while it runs:
     the LLM (OpenAI, then Gemini; games/llm_json.py) for prompts, and
     Open Trivia DB (free, no key) for trivia questions.

What "already seen" means -- checked in this order, relaxed only when
nothing fresh is left:
  1. this ROOM, across Play Again (room.content_history);
  2. every player DEVICE at the table, across rooms and nights
     (players' ids are stable device UUIDs; saved to data/, best-effort);
  3. the current game's own picks (``avoid``).

Engines call ``pick(room, kind)``; nothing here ever blocks a game on the
network -- generation only runs in a background thread when the fresh
supply for a kind runs low.
"""

from __future__ import annotations

import atexit
import hashlib
import importlib
import json
import os
import random
import re
import threading
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

ROOM_HISTORY_CAP = 400
DEVICE_HISTORY_CAP = 800
#: Devices whose heard-history is kept; the least recently heard drop off.
#: Every device ever seen used to be kept, and the whole store is one JSON file.
MAX_HEARD_DEVICES = 5000
RUNTIME_POOL_CAP = 1500
LOW_WATER = 40                 # refill when fewer fresh items than this remain
REFILL_BATCH = 30
REFILL_MIN_INTERVAL = 90.0     # seconds between refills of one kind

_lock = threading.RLock()


# ---------------------------------------------------------------------------
# validation helpers
# ---------------------------------------------------------------------------

def _clean(text, limit: int) -> str | None:
    """A trimmed single line that reads fine on a TV and aloud, or None."""
    if not isinstance(text, str):
        return None
    from games.topic_gen import _tts_clean
    text = " ".join(text.split())
    ok, _ = _tts_clean(text)
    if not ok or len(text) > limit:
        return None
    return text


def norm_key(text) -> str:
    """A comparison key: lower-case letters, digits and combining marks only.

    Keeps non-Latin scripts (Telugu, Hindi) intact -- stripping to a-z0-9
    turned every Telugu question into the same empty key, so those packs
    could never remember what a table had seen.
    """
    text = str(text or "").lower()
    if text.isascii():
        return re.sub(r"[^a-z0-9]+", "", text)
    return "".join(c for c in text if unicodedata.category(c)[0] in "LNM")


# ---------------------------------------------------------------------------
# kinds
# ---------------------------------------------------------------------------

@dataclass
class Kind:
    name: str
    #: Built-in items, already in the engine's native shape.
    bundled: Callable[[], list]
    #: JSON / model item -> native item, or None when invalid.
    parse: Callable[[Any], Any]
    #: Native item -> JSON-able form (library files, runtime pool).
    dump: Callable[[Any], Any]
    #: Native item -> dedupe key.
    key: Callable[[Any], str]
    #: What to ask the model for; None = no LLM generation for this kind.
    ask: str | None = None
    #: The shape of one item, shown to the model.
    example: str = '"..."'


def _text_kind(name, bundled, limit, ask, example, check=None) -> Kind:
    def parse(raw):
        text = _clean(raw, limit)
        if text is None or (check and not check(text)):
            return None
        return text
    return Kind(name, bundled, parse, lambda i: i, norm_key, ask, example)


def _bundled(module: str, attr: str) -> Callable[[], list]:
    def load():
        import importlib
        return list(getattr(importlib.import_module(module), attr))
    return load


_C = "games.native_hub.engines._content"


def _parse_bluff(raw):
    if isinstance(raw, (list, tuple)) and len(raw) == 2:
        raw = {"fact": raw[0], "answer": raw[1]}
    if not isinstance(raw, dict):
        return None
    fact = raw.get("fact")
    if not isinstance(fact, str) or fact.count("____") != 1:
        return None
    # The blank itself trips the "no markdown underscores" speech check.
    fact = _clean(fact.replace("____", "BLANKMARK"), 200)
    answer = _clean(raw.get("answer"), 30)
    if not fact or not answer:
        return None
    return (fact.replace("BLANKMARK", "____"), answer)


def _parse_pair(raw):
    if isinstance(raw, dict):
        raw = (raw.get("left"), raw.get("right"))
    if not isinstance(raw, (list, tuple)) or len(raw) != 2:
        return None
    left, right = _clean(raw[0], 22), _clean(raw[1], 22)
    if not left or not right or norm_key(left) == norm_key(right):
        return None
    return (left, right)


def _parse_wyr(raw):
    if isinstance(raw, dict):
        raw = (raw.get("left"), raw.get("right"))
    if not isinstance(raw, (list, tuple)) or len(raw) != 2:
        return None
    a, b = _clean(raw[0], 70), _clean(raw[1], 70)
    if not a or not b or norm_key(a) == norm_key(b):
        return None
    return (a, b)


def _parse_host_fact(raw):
    """A true statement, its false twin and a one-line why."""
    if isinstance(raw, dict):
        raw = (raw.get("true"), raw.get("false"), raw.get("why"))
    if not isinstance(raw, (list, tuple)) or len(raw) != 3:
        return None
    true, false, why = _clean(raw[0], 140), _clean(raw[1], 140), _clean(raw[2], 160)
    if not true or not false or not why or norm_key(true) == norm_key(false):
        return None
    return (true, false, why)


def _parse_lot(raw):
    if isinstance(raw, dict):
        raw = (raw.get("lot"), raw.get("value"))
    if not isinstance(raw, (list, tuple)) or len(raw) != 2:
        return None
    lot, value = _clean(raw[0], 60), raw[1]
    if not lot or not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 10:
        return None
    return (lot, value)


def _parse_word(raw):
    if not isinstance(raw, str):
        return None
    word = raw.strip().upper()
    return word if re.fullmatch(r"[A-Z]{3,10}", word) else None


def _parse_mc(raw):
    """Multiple-choice trivia: {"question", "options"[4], "correct_answer"}."""
    from games.topic_gen import validate_question
    if not isinstance(raw, dict):
        return None
    q = {"question": raw.get("question"), "options": raw.get("options"),
         "correct_answer": raw.get("correct_answer")}
    if not validate_question(q)[0]:
        return None
    category = _clean(raw.get("category"), 24)
    if category:
        q["category"] = category
    return q


def _parse_analogy(raw):
    """"a is to b as c is to answer": {"a", "b", "c", "answer", "accepts"}."""
    if not isinstance(raw, dict):
        return None
    parts = {k: _clean(raw.get(k), 30) for k in ("a", "b", "c", "answer")}
    if not all(parts.values()):
        return None
    accepts = [a for a in (_clean(x, 30) for x in raw.get("accepts") or []) if a][:5]
    return {**parts, "accepts": accepts}


def _parse_odd_word(raw):
    """Four words, one doesn't belong: {"words"[4], "answer", "why"}."""
    if not isinstance(raw, dict):
        return None
    words = [_clean(w, 24) for w in raw.get("words") or []]
    answer, why = _clean(raw.get("answer"), 24), _clean(raw.get("why"), 120)
    if len(words) != 4 or not all(words) or not answer or not why:
        return None
    if len({norm_key(w) for w in words}) != 4 or norm_key(answer) not in {norm_key(w) for w in words}:
        return None
    return {"words": words, "answer": answer, "why": why}


KINDS: dict[str, Kind] = {k.name: k for k in [
    _text_kind("herd", _bundled(_C, "HERD_PROMPTS"), 90,
               'short "Name a ..." prompts where everyone tries to give the SAME answer '
               "as the rest of the group (common, everyday categories)",
               '"Name a breakfast food."'),
    _text_kind("most_likely", _bundled(_C, "MOST_LIKELY_PROMPTS"), 120,
               'funny, kind "Most likely to ..." prompts for friends and family to vote on '
               "(never mean, rude or about appearance)",
               '"Most likely to fall asleep during a family movie night."',
               check=lambda t: t.lower().startswith("most likely to")),
    Kind("bluff", _bundled(_C, "BLUFF_FACTS"), _parse_bluff,
         lambda i: {"fact": i[0], "answer": i[1]}, lambda i: norm_key(i[0]),
         "TRUE but surprising facts with exactly one key word replaced by ____ , so players "
         "can invent fake answers to fool each other. The answer is 1-3 words. Only use "
         "facts you are certain are true",
         '{"fact": "The world\'s largest ____ weighs over 900 kilograms.", "answer": "pumpkin"}'),
    _text_kind("spy_location", _bundled(_C, "SPY_LOCATIONS"), 40,
               "everyday places for a Spyfall-style game, where everyone except the spy "
               "knows the place (e.g. a dentist's clinic, a cricket stadium)",
               '"Railway station"'),
    Kind("wavelength", _bundled(_C, "WAVELENGTH_SPECTRA"), _parse_pair,
         lambda i: {"left": i[0], "right": i[1]}, lambda i: norm_key(i[0] + "|" + i[1]),
         "opposite ends of a spectrum for the game Spectrum, where a clue-giver names "
         "something that sits somewhere between them (fun, debatable spectra)",
         '{"left": "Overrated", "right": "Underrated"}'),
    Kind("would_rather", _bundled("games.native_hub.engines._wyr", "DILEMMAS"), _parse_wyr,
         lambda i: {"left": i[0], "right": i[1]}, lambda i: norm_key(i[0] + "|" + i[1]),
         '"Would you rather" dilemmas for a family party: two funny, harmless choices, '
         'each a short phrase that completes "Would you rather ..." (never mean, scary or rude)',
         '{"left": "be able to fly", "right": "be able to turn invisible"}'),
    Kind("host_fact", _bundled("games.native_hub.engines._hostlies", "FACTS"), _parse_host_fact,
         lambda i: {"true": i[0], "false": i[1], "why": i[2]}, lambda i: norm_key(i[0]),
         "pairs for a game where the host sometimes lies: a TRUE statement, a FALSE twin that "
         "changes exactly one detail so it reads just as plausibly, and a one-line reason the true "
         "one is true. Only settled, family friendly facts you are certain of; the false twin must "
         "be definitely false",
         '{"true": "Octopuses have three hearts.", "false": "Octopuses have five hearts.", '
         '"why": "Two pump blood to the gills and one to the body."}'),
    Kind("auction", _bundled(_C, "AUCTION_LOTS"), _parse_lot,
         lambda i: {"lot": i[0], "value": i[1]}, lambda i: norm_key(i[0]),
         "funny or dreamy things to bid on in a party auction game, each with a value "
         "from 1 (silly) to 10 (priceless)",
         '{"lot": "A lifetime of free chai", "value": 6}'),
    _text_kind("charades", _bundled(_C, "CHARADES_TITLES"), 50,
               "famous, widely known Indian movie titles (Hindi, Telugu, Tamil) that "
               "are fun to act out in dumb charades. Real titles only",
               '"Sholay"'),
    _text_kind("emoji_movie", _bundled(_C, "EMOJI_TITLES"), 50,
               "very famous movie titles from anywhere in the world that people could "
               "describe using only emoji. Real titles only",
               '"Titanic"'),
    _text_kind("meld_category", _bundled("games.native_hub.engines.legacy_new",
                                         "MELD_CATEGORIES"), 30,
               "simple categories where a group tries to think of the same word "
               "(e.g. Pizza toppings, Things in a fridge)",
               '"Things at a beach"'),
    _text_kind("draw_prompt", _bundled("games.native_hub.engines.legacy_new",
                                       "DRAW_PROMPTS"), 30,
               "simple, fun things to draw on a phone in under a minute "
               "(objects, animals, simple scenes)",
               '"A snowman"'),
    _text_kind("hot_take", _bundled("games.native_hub.engines.talk", "HOT_TAKES"), 160,
               'fun, family-friendly debate questions in the style of "Is a hot dog a '
               'sandwich?" (silly, never political or religious)',
               '"Is cereal a soup?"',
               check=lambda t: t.endswith("?")),
    Kind("cipher_word", _bundled(_C, "CIPHER_WORDS"), _parse_word, lambda i: i, norm_key,
         "single common English nouns, 3 to 10 letters, for a Codenames-style word grid",
         '"TIGER"'),
    Kind("mc", lambda: [], _parse_mc, lambda i: dict(i), lambda i: norm_key(i["question"]),
         "fun, family-friendly multiple-choice quiz questions for a game night in India: "
         "a mix of science, nature, geography, cricket and other sport, Indian and world "
         "movies and music, food, inventions, history and recent events. Exactly 4 "
         "options, one correct; correct_answer is its 0-based index; category is one word "
         "such as Science, Geography, Sports, Movies, Music, History, Food, India or General",
         '{"question": "Which planet has the most moons?", '
         '"options": ["Earth", "Saturn", "Mars", "Venus"], "correct_answer": 1, '
         '"category": "Space"}'),
    Kind("analogy", lambda: [], _parse_analogy, lambda i: dict(i),
         lambda i: norm_key(f"{i['a']}|{i['b']}|{i['c']}"),
         "word analogies for a family brain game (\"Bird is to nest as bee is to ...\"), "
         "each with one clear, short answer and a few other accepted spoken forms",
         '{"a": "Bird", "b": "Nest", "c": "Bee", "answer": "Hive", "accepts": ["beehive"]}'),
    Kind("odd_word", lambda: [], _parse_odd_word, lambda i: dict(i),
         lambda i: norm_key("|".join(sorted(i["words"]))),
         "odd-one-out puzzles: four everyday words where exactly one does not belong, "
         "with a short explanation. The answer must be one of the four words",
         '{"words": ["Apple", "Banana", "Carrot", "Mango"], "answer": "Carrot", '
         '"why": "It is a vegetable, the others are fruits."}'),
]}


def _plain_kind(name, bundled, parse) -> Kind:
    """A bundled-only kind (no model generation, no library file)."""
    return Kind(name, bundled, parse, lambda i: i, norm_key, None)


def _parse_twenty(raw):
    if isinstance(raw, dict):
        raw = (raw.get("category"), raw.get("item"))
    if isinstance(raw, (list, tuple)) and len(raw) == 2 and all(isinstance(x, str) and x for x in raw):
        return (raw[0], raw[1])
    return None


def _atlas_seeds() -> list:
    from games.native_hub.engines import _content as C
    names = list(C.ATLAS_SEEDS) + [p.title() for p in sorted(C.ATLAS_PLACES)]
    out, seen = [], set()
    for n in names:
        # Seeds hand the next speaker the seed's last letter: never a hard one.
        if n[-1].lower() not in "qxz" and norm_key(n) not in seen:
            seen.add(norm_key(n))
            out.append(n)
    return out


def _letters(attr: str) -> Callable[[], list]:
    return lambda: list(getattr(importlib.import_module(_C), attr))


def _parse_letter(raw):
    return raw.upper() if isinstance(raw, str) and len(raw) == 1 and raw.isalpha() else None


def _parse_any_text(raw):
    return " ".join(raw.split()) if isinstance(raw, str) and raw.strip() else None


for _k in (
        _plain_kind("atlas_seed", _atlas_seeds, _parse_any_text),
        _plain_kind("npat_letter", _letters("NPAT_LETTERS"), _parse_letter),
        _plain_kind("antakshari_letter", _letters("ANTAKSHARI_LETTERS"), _parse_letter),
        _plain_kind("atlas_letter", _letters("ATLAS_EASY_LETTERS"), _parse_letter),
        _plain_kind("antakshari_hint", _bundled(_C, "ANTAKSHARI_HINTS"), _parse_any_text),
        Kind("twenty_thing",
             lambda: [(c, i) for c, items in importlib.import_module("games.native_hub.engines.talk").TWENTY_THINGS.items() for i in items],
             _parse_twenty, lambda i: {"category": i[0], "item": i[1]},
             lambda i: norm_key(i[1]), None),
):
    KINDS[_k.name] = _k


# Truth or Dare decks: one kind per (card type, tone level) so the TV game
# can deal cumulative levels and still never repeat for a table.
_TD = "games.native_hub.engines._truthdare"
_TD_ASK = {
    "family": "all ages, for kids and grandparents together",
    "teens": "cheeky, for teenagers (school, phones, friends), never mean",
    "adults": "lively grown-up house party, embarrassing and funny but never explicit, "
              "sexual, dangerous or cruel",
}
for _type, _attr, _what, _eg in (
        ("truth", "TRUTHS", "personal Truth questions to answer out loud", '"What is the silliest thing you were scared of as a kid?"'),
        ("dare", "DARES", "harmless, quick Dare challenges to perform in a living room", '"Sing the chorus of a song in a robot voice."'),
        ("punish", "PUNISHMENTS", "bigger forfeit dares for a player caught lying on a Truth, funny not painful", '"Wear your socks on your hands for two rounds."')):
    for _level, _tone in _TD_ASK.items():
        _name = f"td_{_type}_{_level}"
        KINDS[_name] = _text_kind(
            _name, (lambda a=_attr, l=_level: list(getattr(importlib.import_module(_TD), a)[l])), 140,
            f"{_what}; tone: {_tone}", _eg)


# Never Have I Ever: one kind per pack, so a table never hears a statement twice
# (the "mix" draws from the non-adult packs). Only the family-safe packs let the
# model grow them; the two adult packs stay hand-written.
_NHIE = "games.native_hub.engines._nhie_packs"
_NHIE_ASK = {
    "classic": "everyday, harmless things most people have done once",
    "funny": "funny, awkward everyday moments that make people laugh at themselves",
    "desi": "relatable Indian family and culture moments (weddings, WhatsApp groups, "
            "festivals, aunties, cricket, chai), never mocking any community",
    "work": "office, school and college moments (meetings, exams, deadlines)",
    "foodtravel": "cooking disasters, food habits and travel mishaps",
}
for _pack in ("classic", "funny", "desi", "work", "foodtravel", "party", "afterdark"):
    _name = f"nhie_{_pack}"
    KINDS[_name] = _text_kind(
        _name, (lambda p=_pack: importlib.import_module(_NHIE).statements_for(p)), 110,
        (f'statements that finish the sentence "Never have I ever ...": {_NHIE_ASK[_pack]}; '
         "lower case, no full stop, never mean, explicit or dangerous")
        if _pack in _NHIE_ASK else None,
        '"eaten a whole pizza by myself"')


def _parse_song_word(raw):
    """A Guess the Song word: {"word", "hint", "songs"[1-3]}. The hint is the
    word in the deck's language, empty for a deck without hints (English);
    "hindi" is the older name for it."""
    if not isinstance(raw, dict):
        return None
    word = _clean(raw.get("word"), 24)
    hint = _clean(raw.get("hint") if "hint" in raw else raw.get("hindi"), 40)
    songs = [s for s in (_clean(x, 90) for x in raw.get("songs") or []) if s]
    if not word or not 1 <= len(songs) <= 3:
        return None
    return {"word": word, "hint": hint, "songs": songs}


def song_kind(deck: str) -> str:
    """The content kind for one Guess the Song deck ("song_word" is Bollywood,
    the original deck, so a table's no-repeat history carries over)."""
    return "song_word" if deck == "bollywood" else f"song_word_{deck}"


_SONGS = "games.native_hub.engines._song_words"
for _deck in importlib.import_module(_SONGS).DECKS:
    KINDS[song_kind(_deck)] = Kind(
        song_kind(_deck),
        (lambda d=_deck: list(importlib.import_module(_SONGS).DECKS[d]["words"])),
        _parse_song_word, lambda i: dict(i), lambda i: norm_key(i["word"]), None)


# ---------------------------------------------------------------------------
# library + runtime pool
# ---------------------------------------------------------------------------

_LIBRARY_DIR = Path(__file__).resolve().parent / "content_library"
_items_cache: dict[str, list] = {}

# Why the last generate() call got nothing from the model, if it failed.
# The daily grow script prints it so a broken key shows up in the log.
last_llm_error: str | None = None
_runtime: dict[str, list] = {}
_runtime_loaded = False


def library_path(kind: str) -> Path:
    return _LIBRARY_DIR / f"{kind}.json"


def _load_library(kind: str) -> list:
    try:
        raw = json.loads(library_path(kind).read_text(encoding="utf-8"))
    except Exception:
        return []
    spec = KINDS[kind]
    return [i for i in (spec.parse(r) for r in raw if r is not None) if i is not None] \
        if isinstance(raw, list) else []


def _data_path(env: str, name: str) -> Path:
    override = os.environ.get(env)
    if override:
        return Path(override)
    return Path(__file__).resolve().parents[1] / "data" / name


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_json(path: Path, data: dict) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
    except OSError:
        pass   # best-effort: the hosted disk may be read-only or wiped


def _ensure_runtime() -> None:
    global _runtime_loaded
    if _runtime_loaded:
        return
    _runtime_loaded = True
    data = _read_json(_data_path("CONTENT_POOL_PATH", "content_pool.json"))
    for kind, raw in data.items():
        if kind in KINDS and isinstance(raw, list):
            spec = KINDS[kind]
            _runtime[kind] = [i for i in (spec.parse(r) for r in raw) if i is not None]


def all_items(kind: str) -> list:
    """Every known item of a kind, deduped by key (bundled first)."""
    with _lock:
        _ensure_runtime()
        if kind not in _items_cache:
            spec = KINDS[kind]
            out, seen = [], set()
            for item in spec.bundled() + _load_library(kind):
                k = spec.key(item)
                if k and k not in seen:
                    seen.add(k)
                    out.append(item)
            _items_cache[kind] = out
        base = _items_cache[kind]
        keys = {KINDS[kind].key(i) for i in base}
        extra = [i for i in _runtime.get(kind, []) if KINDS[kind].key(i) not in keys]
        return base + extra


def add_runtime(kind: str, items: list) -> int:
    """Add generated items to the runtime pool; returns how many were new."""
    spec = KINDS[kind]
    with _lock:
        _ensure_runtime()
        have = {spec.key(i) for i in all_items(kind)}
        new = []
        for item in items:
            k = spec.key(item)
            if k and k not in have:
                have.add(k)
                new.append(item)
        if new:
            _runtime[kind] = (_runtime.get(kind, []) + new)[-RUNTIME_POOL_CAP:]
            _write_json(_data_path("CONTENT_POOL_PATH", "content_pool.json"),
                        {k: [KINDS[k].dump(i) for i in v] for k, v in _runtime.items()})
        return len(new)


# ---------------------------------------------------------------------------
# who has seen what
# ---------------------------------------------------------------------------

_heard: dict[str, dict[str, list[str]]] | None = None
_heard_dirty = False
_heard_written_at = 0.0


def _heard_flush_seconds() -> float:
    """How long new heard-history may wait in memory before it is written.

    It used to be written on every question, in every room: the whole store,
    re-serialized and rewritten while holding the lock every room's picks
    share. In a load test (40 rooms) that file reached 650 KB within minutes,
    so each question cost a 650 KB JSON dump. Losing the last few seconds of
    "who heard what" on a crash only risks a repeated question.
    """
    try:
        return max(0.0, float(os.environ.get("CONTENT_HEARD_FLUSH_SECONDS", "30")))
    except ValueError:
        return 30.0


def _flush_heard_locked(force: bool = False) -> None:
    global _heard_dirty, _heard_written_at
    if not _heard_dirty or _heard is None:
        return
    now = time.time()
    if not force and now - _heard_written_at < _heard_flush_seconds():
        return
    _write_json(_data_path("CONTENT_HEARD_PATH", "content_heard.json"), _heard)
    _heard_dirty = False
    _heard_written_at = now


def flush_heard(force: bool = True) -> None:
    """Write pending heard-history now (the room reaper and process exit call this)."""
    with _lock:
        _flush_heard_locked(force=force)


atexit.register(flush_heard)


def _heard_store() -> dict:
    global _heard
    if _heard is None:
        raw = _read_json(_data_path("CONTENT_HEARD_PATH", "content_heard.json"))
        _heard = {d: {k: list(v) for k, v in kinds.items() if isinstance(v, list)}
                  for d, kinds in raw.items() if isinstance(kinds, dict)}
    return _heard


def _devices(room) -> list[str]:
    return [p.id for p in getattr(room, "players", [])
            if not getattr(p, "is_bot", False) and getattr(p, "id", None)]


def _room_history(room, kind: str) -> list:
    hist = getattr(room, "content_history", None)
    if hist is None:
        hist = {}
        try:
            room.content_history = hist
        except Exception:
            return []
    return hist.setdefault(kind, [])


# The TV remembers what its family has seen, not the server. A free host's disk
# is wiped whenever the server sleeps or is redeployed, which used to make the
# same questions come round again; the TV keeps its own list (as short hashes)
# and gives it back to the server when a room opens (``restore_seen``), and the
# server hands the TV the new ones when a game ends (``seen_state``).

TV_SYNC_CAP = 600          # hashes kept per kind


def key_hash(key: str) -> str:
    """A short, stable stand-in for a content key (10 hex characters)."""
    return hashlib.blake2s(str(key).encode("utf-8"), digest_size=5).hexdigest()


class SeenSet(set):
    """Raw content keys, plus a set of hashes the TV remembered. ``key in seen``
    is true for either, so every ``not in device_seen`` check in the engines
    honours what the TV has seen without knowing about it."""

    def __init__(self, keys=(), tv: frozenset | set = frozenset()):
        super().__init__(keys)
        self.tv = frozenset(tv)

    def __contains__(self, key) -> bool:
        return set.__contains__(self, key) or (bool(self.tv) and isinstance(key, str)
                                               and key_hash(key) in self.tv)

    def __or__(self, other):
        merged = SeenSet(set(self) | set(other), self.tv)
        if isinstance(other, SeenSet):
            merged.tv = self.tv | other.tv
        return merged

    __ror__ = __or__


def restore_seen(room, raw) -> int:
    """Take the TV's remembered hashes for this room. ``raw`` is
    ``{kind: [hash, ...]}`` from an untrusted client: anything else is dropped."""
    if not isinstance(raw, dict):
        return 0
    cleaned: dict[str, set] = {}
    for kind, hashes in list(raw.items())[:40]:
        if not isinstance(kind, str) or len(kind) > 40 or not isinstance(hashes, list):
            continue
        ok = {h for h in hashes[:TV_SYNC_CAP * 2]
              if isinstance(h, str) and len(h) == 10 and all(c in "0123456789abcdef" for c in h)}
        if ok:
            cleaned[kind] = ok
    with _lock:
        tv = getattr(room, "tv_seen", None)
        if tv is None:
            tv = room.tv_seen = {}
        for kind, ok in cleaned.items():
            tv.setdefault(kind, set()).update(ok)
    return sum(len(v) for v in cleaned.values())


def snapshot_for_tv(room) -> dict[str, list[str]]:
    """What this room has used, as ``{kind: [hash, ...]}`` (most recent last),
    for the TV to remember."""
    out: dict[str, list[str]] = {}
    with _lock:
        for kind, keys in (getattr(room, "content_history", None) or {}).items():
            hashes = [key_hash(k) for k in keys][-TV_SYNC_CAP:]
            if hashes:
                out[kind] = hashes
    return out


def seen_keys(room, kind: str) -> tuple[set, set]:
    """(seen in this room, seen by any player's device or by the TV)."""
    with _lock:
        store = _heard_store()
        devices = set()
        for d in _devices(room):
            devices.update(store.get(d, {}).get(kind, []))
        tv = (getattr(room, "tv_seen", None) or {}).get(kind, set())
        return set(_room_history(room, kind)), SeenSet(devices, tv)


def record(room, kind: str, keys: list[str]) -> None:
    global _heard_dirty
    keys = [k for k in keys if k]
    if not keys:
        return
    with _lock:
        hist = _room_history(room, kind)
        for k in keys:
            if k in hist:
                hist.remove(k)
            hist.append(k)
        del hist[:-ROOM_HISTORY_CAP]
        store = _heard_store()
        for d in _devices(room):
            kinds = store.pop(d, None) or {}
            store[d] = kinds                    # re-inserted: most recently heard last
            dev = kinds.setdefault(kind, [])
            for k in keys:
                if k in dev:
                    dev.remove(k)
                dev.append(k)
            del dev[:-DEVICE_HISTORY_CAP]
        while len(store) > MAX_HEARD_DEVICES:
            del store[next(iter(store))]        # least recently heard device
        _heard_dirty = True
        _flush_heard_locked()


# ---------------------------------------------------------------------------
# picking
# ---------------------------------------------------------------------------

def pick(room, kind: str, count: int = 1, avoid=()) -> list:
    """``count`` items nobody at the table has seen, if possible.

    Relaxes in order: fresh for room + devices -> fresh for this room ->
    not in ``avoid`` (this game's own picks) -> anything. Records the
    picks and, when the fresh supply runs low, starts a background refill.
    """
    spec = KINDS[kind]
    items = all_items(kind)
    if not items:
        return []
    avoid_keys = {a if isinstance(a, str) else spec.key(a) for a in avoid}
    room_seen, device_seen = seen_keys(room, kind)
    tiers = (room_seen | device_seen | avoid_keys, room_seen | avoid_keys, avoid_keys, set())
    fresh_left = 0
    chosen: list = []
    for i, excluded in enumerate(tiers):
        candidates = [it for it in items if spec.key(it) not in excluded]
        if i == 0:
            fresh_left = len(candidates)
        if len(candidates) >= count or i == len(tiers) - 1:
            if i >= 2:
                # Everything has been seen: recycle the OLDEST first rather
                # than a random one, so a small pool cycles through all of
                # its items before any repeats.
                chosen = _oldest_first(room, kind, spec, candidates, count)
            else:
                chosen = random.sample(candidates, min(count, len(candidates)))
            break
    record(room, kind, [spec.key(c) for c in chosen])
    if fresh_left - len(chosen) < LOW_WATER:
        request_refill(kind)
    return chosen


def recency(room, kind: str) -> dict[str, int]:
    """key -> how recently this table saw it (bigger = more recent; unseen
    keys are absent). Room history outranks other players' device history."""
    with _lock:
        ranks: dict[str, int] = {}
        store = _heard_store()
        for d in _devices(room):
            for n, k in enumerate(store.get(d, {}).get(kind, [])):
                ranks[k] = max(ranks.get(k, -1), n)
        base = DEVICE_HISTORY_CAP + 1
        for n, k in enumerate(_room_history(room, kind)):
            ranks[k] = base + n
        return ranks


def _oldest_first(room, kind: str, spec, candidates: list, count: int) -> list:
    """The ``count`` candidates seen longest ago (never seen first); ties random."""
    ranks = recency(room, kind)
    shuffled = random.sample(candidates, len(candidates))
    shuffled.sort(key=lambda item: ranks.get(spec.key(item), -1))
    return shuffled[:count]


def pick_one(room, kind: str, avoid=()):
    got = pick(room, kind, 1, avoid)
    return got[0] if got else None


# ---------------------------------------------------------------------------
# background refill
# ---------------------------------------------------------------------------

_refilling: set[str] = set()
_last_refill: dict[str, float] = {}

#: Open Trivia DB categories for the general trivia pool (kid-friendly mix).
_OPENTDB_CATEGORIES = (9, 9, 17, 22, 27, 11, 12, 21, 23, 10, 15, 18)

#: OpenTDB category id -> the category name the bundled trivia library uses.
#: Every stored question needs one (the TV shows it, and
#: test_bundled_trivia_library_is_large_valid_and_categorised checks it).
_OPENTDB_CATEGORY_NAMES = {
    9: "General", 10: "Literature", 11: "Movies", 12: "Music", 15: "Games",
    17: "Science", 18: "Technology", 21: "Sports", 22: "Geography",
    23: "History", 27: "Nature",
}


def _auto_refill_enabled() -> bool:
    if os.environ.get("CONTENT_AUTO_REFILL", "1") == "0":
        return False
    return "PYTEST_CURRENT_TEST" not in os.environ


def request_refill(kind: str) -> bool:
    """Start one background refill for ``kind`` unless one ran recently."""
    if not _auto_refill_enabled():
        return False
    with _lock:
        if kind in _refilling or time.time() - _last_refill.get(kind, 0) < REFILL_MIN_INTERVAL:
            return False
        _refilling.add(kind)
        _last_refill[kind] = time.time()
    threading.Thread(target=_refill_worker, args=(kind,), daemon=True,
                     name=f"content-refill-{kind}").start()
    return True


def _refill_worker(kind: str) -> None:
    try:
        refill(kind)
    except Exception:
        pass
    finally:
        with _lock:
            _refilling.discard(kind)


def generation_prompt(kind: str, count: int, exclude: list[str]) -> str:
    spec = KINDS[kind]
    avoid = ""
    if exclude:
        avoid = ("\nThese already exist -- do not repeat them or anything basically the "
                 "same:\n" + "; ".join(exclude[:150]) + "\n")
    return (
        f"Write {count} {spec.ask}.\n"
        f'Return ONLY a JSON object: {{"items": [ ... ]}} where each item looks like {spec.example}\n'
        "Rules: family-friendly, plain words only (no emojis, no markdown, no symbols), "
        "every item different from the others."
        f"{avoid}"
    )


def generate(kind: str, count: int = REFILL_BATCH) -> list:
    """One validated batch of new items (not yet added anywhere)."""
    global last_llm_error
    last_llm_error = None
    spec = KINDS[kind]
    existing = all_items(kind)
    keys = {spec.key(i) for i in existing}
    if kind == "mc":
        # Trivia grows from two sources: the LLM (newest, Indian-flavoured,
        # current events) when a key is set, and Open Trivia DB (free, no
        # key) otherwise or when the LLM call fails.
        from games import llm_json, topic_gen
        raw = []
        fallback_category = "General"
        if llm_json.configured() and random.random() < 0.6:
            sample = [i["question"] for i in random.sample(existing, min(150, len(existing)))]
            try:
                raw, _ = llm_json.json_items(generation_prompt(kind, count, sample))
            except llm_json.LLMError as exc:
                last_llm_error = str(exc)
                raw = []
        if not raw:
            try:
                category_id = random.choice(_OPENTDB_CATEGORIES)
                raw = topic_gen._opentdb_batch("", category_id, count)
            except Exception:
                return []
            fallback_category = _OPENTDB_CATEGORY_NAMES.get(category_id, "General")
        # OpenTDB items, and LLM items that left it out, carry no category.
        raw = [dict(r, category=r.get("category") or fallback_category)
               if isinstance(r, dict) else r for r in raw]
    else:
        if spec.ask is None:
            return []
        from games import llm_json
        sample = [json.dumps(spec.dump(i), ensure_ascii=False).strip('"')
                  for i in random.sample(existing, min(150, len(existing)))]
        try:
            raw, _ = llm_json.json_items(generation_prompt(kind, count, sample))
        except llm_json.LLMError as exc:
            last_llm_error = str(exc)
            return []
    out = []
    for r in raw:
        item = spec.parse(r)
        if item is not None and spec.key(item) not in keys:
            keys.add(spec.key(item))
            out.append(item)
    return out


def refill(kind: str) -> int:
    return add_runtime(kind, generate(kind))


# ---------------------------------------------------------------------------
# trivia / KBC (multiple choice) helpers
# ---------------------------------------------------------------------------

def mc_extra(kind: str) -> list:
    """Live trivia questions in the engine's tuple shape: trivia tuples are
    (category, question, options, answer); KBC tuples (question, options,
    answer)."""
    out = []
    for q in all_items("mc"):
        if kind == "trivia":
            out.append((q.get("category") or "General", q["question"],
                        list(q["options"]), q["correct_answer"]))
        else:
            out.append((q["question"], list(q["options"]), q["correct_answer"]))
    return out


def reset_for_tests() -> None:
    """Drop all in-memory state (tests point the data paths at tmp files)."""
    global _heard, _runtime_loaded, _heard_dirty, _heard_written_at
    with _lock:
        _flush_heard_locked(force=True)
        _heard = None
        _heard_dirty = False
        _heard_written_at = 0.0
        _runtime_loaded = False
        _runtime.clear()
        _items_cache.clear()
        _refilling.clear()
        _last_refill.clear()
