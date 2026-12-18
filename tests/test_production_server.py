"""Production-readiness fixes found by the load test (tools/loadtest/native_load.py).

* The hosted server runs under gunicorn with one gevent worker, not Flask's
  development server.
* Fast games (pump at 8 Hz or more) no longer re-send the whole room after
  every action: only the phone that acted hears back at once.
* Heard-question history is written at most every 30 s, not on every
  question, and keeps a bounded number of devices.
* /healthz exists for Render's health check and is never rate limited.
"""

import json
import os
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from app import create_app
from games import content_service
from games.native_hub import broadcast, socket_events
from utils.room_manager import rooms

NS = "/native"
ROOT = Path(__file__).resolve().parents[1]


# --- deploy config ----------------------------------------------------------

def test_docker_runs_gunicorn_not_the_development_server():
    dockerfile = (ROOT / "Dockerfile").read_text()
    cmd = [line for line in dockerfile.splitlines() if line.startswith("CMD")]
    assert cmd == ['CMD ["gunicorn", "-c", "gunicorn.conf.py", "wsgi:app"]']


def test_gunicorn_uses_one_gevent_worker():
    conf: dict = {}
    exec((ROOT / "gunicorn.conf.py").read_text(), conf)  # noqa: S102 - our own config file
    # One process: rooms live in memory, a second worker would not see them.
    assert conf["workers"] == 1
    assert conf["worker_class"] == "gevent"
    assert conf["max_requests"] == 0          # recycling the worker would end every game
    assert conf["bind"].endswith(":" + os.environ.get("PORT", "5000"))


def test_server_packages_are_pinned():
    reqs = (ROOT / "requirements.txt").read_text()
    assert re.search(r"^gunicorn==\S+$", reqs, re.M)
    assert re.search(r"^gevent==\S+$", reqs, re.M)


def test_wsgi_patches_before_importing_the_app():
    src = (ROOT / "wsgi.py").read_text()
    assert src.index("monkey.patch_all()") < src.index("from app import create_app")


def test_async_mode_defaults_to_threading(monkeypatch):
    monkeypatch.delenv("SOCKETIO_ASYNC_MODE", raising=False)
    _, socketio = create_app("default")
    assert socketio.async_mode == "threading"


# --- /healthz ---------------------------------------------------------------

def test_healthz_is_cheap_and_never_rate_limited():
    app, _ = create_app("default")
    client = app.test_client()
    for _ in range(80):                        # more than the 50/hour default limit
        resp = client.get("/healthz")
        assert resp.status_code == 200
    assert resp.get_json() == {"ok": True}


# --- coalesced broadcasts ---------------------------------------------------

def test_only_fast_games_coalesce():
    assert broadcast.coalesces_actions("last_tap")       # 10 Hz pump
    assert not broadcast.coalesces_actions("trivia")     # 1 Hz: every answer goes out at once
    assert not broadcast.coalesces_actions("no_such_game")


def _playing_room(game_id, players):
    rooms.clear()
    app, socketio = create_app("default")
    tv = socketio.test_client(app, namespace=NS)
    tv.emit("create_room", {"gameID": game_id}, namespace=NS)
    code = [e for e in tv.get_received(NS) if e["name"] == "room_updated"][-1]["args"][0]["code"]
    phones = []
    for i in range(players):
        phone = socketio.test_client(app, namespace=NS)
        phone.emit("join_room", {"roomCode": code, "playerName": f"P{i}",
                                 "playerID": f"dev-{i}"}, namespace=NS)
        phones.append(phone)
    tv.emit("start_game", {"roomCode": code}, namespace=NS)
    tv.emit("begin_game", {"roomCode": code}, namespace=NS)
    return code, tv, phones


@pytest.fixture
def recorded(monkeypatch):
    calls = {"broadcast": 0, "private": []}
    # No pump thread: it would broadcast on its own and race the assertions.
    monkeypatch.setattr(socket_events, "start_pump", lambda *a, **k: None)
    monkeypatch.setattr(socket_events, "broadcast_state",
                        lambda sio, room: calls.__setitem__("broadcast", calls["broadcast"] + 1))
    monkeypatch.setattr(socket_events, "push_private",
                        lambda sio, room, pid: calls["private"].append(pid))
    return calls


def test_fast_game_action_answers_only_the_actor(recorded):
    code, _, phones = _playing_room("last_tap", 3)
    phones[0].emit("game_action", {"roomCode": code, "playerID": "dev-0",
                                   "action": "tap", "data": {"tile": 0}}, namespace=NS)
    assert recorded["private"] == ["dev-0"]
    assert recorded["broadcast"] == 0       # the pump carries it to the room


def test_slow_game_action_still_goes_to_the_whole_room(recorded):
    code, _, phones = _playing_room("trivia", 2)
    phones[0].emit("game_action", {"roomCode": code, "playerID": "dev-0",
                                   "action": "vote_category", "data": {"index": 0}}, namespace=NS)
    assert recorded["broadcast"] == 1
    assert recorded["private"] == []


def test_push_private_reaches_only_that_phone():
    rooms.clear()
    code, tv, phones = _playing_room("last_tap", 2)
    for c in [tv, *phones]:
        c.get_received(NS)
    room = rooms.get(code)
    broadcast.push_private(phones[0].socketio, room, "dev-0")
    got = [e for e in phones[0].get_received(NS) if e["name"] == "private_state"]
    assert got and got[-1]["args"][0]["playerID"] == "dev-0"
    assert not [e for e in phones[1].get_received(NS) if e["name"] == "private_state"]
    assert not [e for e in tv.get_received(NS) if e["name"] in ("private_state", "game_state")]


# --- heard-history writes ---------------------------------------------------

def _room(*device_ids):
    return SimpleNamespace(players=[SimpleNamespace(id=d, is_bot=False) for d in device_ids])


def _on_disk():
    path = Path(os.environ["CONTENT_HEARD_PATH"])
    return json.loads(path.read_text()) if path.exists() else {}


def test_heard_history_is_written_at_most_every_interval(monkeypatch):
    monkeypatch.setenv("CONTENT_HEARD_FLUSH_SECONDS", "30")
    room = _room("dev-a")
    content_service.record(room, "trivia", ["q1"])
    assert _on_disk()["dev-a"]["trivia"] == ["q1"]          # first write goes out
    content_service.record(room, "trivia", ["q2"])
    assert _on_disk()["dev-a"]["trivia"] == ["q1"]          # held in memory
    seen_room, seen_devices = content_service.seen_keys(room, "trivia")
    assert {"q1", "q2"} <= set(seen_devices)                # but already used for picks
    content_service.flush_heard()
    assert _on_disk()["dev-a"]["trivia"] == ["q1", "q2"]


def test_zero_interval_writes_every_time(monkeypatch):
    monkeypatch.setenv("CONTENT_HEARD_FLUSH_SECONDS", "0")
    room = _room("dev-a")
    content_service.record(room, "trivia", ["q1"])
    content_service.record(room, "trivia", ["q2"])
    assert _on_disk()["dev-a"]["trivia"] == ["q1", "q2"]


def test_heard_history_keeps_the_most_recent_devices(monkeypatch):
    monkeypatch.setattr(content_service, "MAX_HEARD_DEVICES", 3)
    for d in ["d1", "d2", "d3", "d4"]:
        content_service.record(_room(d), "trivia", [f"q-{d}"])
    content_service.record(_room("d2"), "trivia", ["again"])   # d2 heard most recently
    content_service.record(_room("d5"), "trivia", ["q-d5"])
    content_service.flush_heard()
    assert list(_on_disk()) == ["d4", "d2", "d5"]
