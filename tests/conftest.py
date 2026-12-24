"""Shared test setup."""

import urllib.error
import urllib.request
from urllib.parse import urlsplit

import pytest


@pytest.fixture(autouse=True)
def no_internet(monkeypatch):
    """Nothing outside this machine, so no result depends on another website."""
    real = urllib.request.urlopen

    def urlopen(request, *args, **kwargs):
        url = getattr(request, "full_url", request)
        if urlsplit(url).hostname not in ("127.0.0.1", "localhost"):
            raise urllib.error.URLError(f"tests may not reach {url}")
        return real(request, *args, **kwargs)
    monkeypatch.setattr(urllib.request, "urlopen", urlopen)


@pytest.fixture(autouse=True)
def isolated_content_service(tmp_path, monkeypatch):
    """Keep games/content_service.py's histories and pool out of the repo's
    data/ directory and fresh for every test (it is module-level state)."""
    from games import content_service
    from utils import flood, legacy_socket
    for window in (flood.room_opens, flood.bad_codes, flood.tried_codes, flood.quiz_requests,
                   legacy_socket.room_entries):
        window.clear()              # every test shares one address
    monkeypatch.setenv("CONTENT_HEARD_PATH", str(tmp_path / "content_heard.json"))
    monkeypatch.setenv("CONTENT_POOL_PATH", str(tmp_path / "content_pool.json"))
    monkeypatch.setenv("CONTENT_AUTO_REFILL", "0")
    # Brain Battle personal bests (games/native_hub/engines/brain_battle.py).
    monkeypatch.setenv("BRAIN_SCORES_PATH", str(tmp_path / "brain_scores.json"))
    for var, name in (("PROFILES_PATH", "profiles.json"),
                      ("DAILY_SCORES_PATH", "daily_scores.json"),
                      ("DECKS_CACHE_PATH", "decks_cache.json"),
                      ("NEURO_PATH", "neuropulse.json"),
                      ("GC_OWNERS_PATH", "gc_owners.json"),
                      ("GAME_FEEDBACK_PATH", "game_feedback.json"),
                      ("OPENTDB_TOKEN_PATH", "opentdb_token.json"),
                      ("TOPIC_CACHE_PATH", "topic_cache.json"),
                      ("TOPIC_SERVED_PATH", "topic_served.json"),
                      ("TRAVEL_ITEMS_POOL_PATH", "travel_items_pool.json"),
                      ("TRAVEL_ITEMS_SERVED_PATH", "travel_items_served.json"),
                      ("TTS_CACHE_PATH", "tts_cache")):
        monkeypatch.setenv(var, str(tmp_path / name))
    content_service.reset_for_tests()
    yield
    content_service.reset_for_tests()
