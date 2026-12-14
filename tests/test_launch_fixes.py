"""The launch fixes: real client address behind Render, per-area rate limits,
owner keys on saved data, no device ids on public boards, topic length caps."""

import datetime as dt

import pytest

from app import create_app


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.delenv("TRUSTED_PROXY_HOPS", raising=False)
    app, _ = create_app("development")
    app.config["TESTING"] = True
    return app.test_client()


@pytest.fixture
def render_client(monkeypatch):
    monkeypatch.setenv("RENDER", "true")
    monkeypatch.delenv("TRUSTED_PROXY_HOPS", raising=False)
    app, _ = create_app("development")
    app.config["TESTING"] = True
    return app.test_client()


KEY_A = "11111111-aaaa-4aaa-8aaa-111111111111"
KEY_B = "22222222-bbbb-4bbb-8bbb-222222222222"
DEVICE = "device-owner-0001"


# ---- client address ---------------------------------------------------------

def _ip_seen(app_client, headers):
    from flask import request
    from utils.client_ip import client_ip
    app = app_client.application
    with app.test_request_context("/", headers=headers, environ_base={"REMOTE_ADDR": "10.0.0.9"}):
        return client_ip()


def test_without_a_proxy_forwarded_headers_are_ignored(client):
    seen = _ip_seen(client, {"X-Forwarded-For": "1.2.3.4", "CF-Connecting-IP": "5.6.7.8"})
    assert seen == "10.0.0.9"


def test_on_render_the_players_address_is_used(render_client):
    assert _ip_seen(render_client, {"CF-Connecting-IP": "5.6.7.8"}) == "5.6.7.8"
    assert _ip_seen(render_client, {"X-Forwarded-For": "9.9.9.9, 1.2.3.4"}) == "1.2.3.4"
    assert _ip_seen(render_client, {}) == "10.0.0.9"


def test_trusted_hops_can_be_set(monkeypatch):
    from utils.client_ip import trusted_hops
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "2")
    assert trusted_hops() == 2
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "nonsense")
    assert trusted_hops() == 0


def test_two_households_on_render_do_not_share_a_limit(render_client):
    # The default 50-an-hour limit used to be shared by everyone behind
    # Render's proxy. Two addresses now each get their own allowance.
    for _ in range(50):
        assert render_client.get("/api/profile/abcd1234",
                                 headers={"CF-Connecting-IP": "1.1.1.1"}).status_code == 200
    assert render_client.get("/api/profile/abcd1234",
                             headers={"CF-Connecting-IP": "1.1.1.1"}).status_code == 429
    assert render_client.get("/api/profile/abcd1234",
                             headers={"CF-Connecting-IP": "2.2.2.2"}).status_code == 200


def test_the_voice_has_room_for_a_game_night(client):
    # 120 host lines in a row from one TV: far past the old 50-an-hour cap.
    codes = {client.get("/api/voice/warm").status_code for _ in range(120)}
    assert codes == {200}


def test_ai_addresses_have_their_own_ceiling(client, monkeypatch):
    from games import topic_gen
    monkeypatch.setattr(topic_gen, "_fetch", lambda *a, **k: ([], "bundled"))
    codes = [client.get("/api/travel/questions?topic=space").status_code for _ in range(61)]
    assert codes[:60] == [200] * 60
    assert codes[60] == 429


# ---- owner keys -------------------------------------------------------------

def test_first_key_claims_and_others_are_refused(client):
    r = client.put(f"/api/profile/{DEVICE}", json={"name": "Asha"}, headers={"X-Device-Key": KEY_A})
    assert r.status_code == 200
    r = client.put(f"/api/profile/{DEVICE}", json={"name": "Hijacked"}, headers={"X-Device-Key": KEY_B})
    assert r.status_code == 403
    r = client.put(f"/api/profile/{DEVICE}", json={"name": "Hijacked"})
    assert r.status_code == 403
    assert client.get(f"/api/profile/{DEVICE}").get_json()["profile"]["name"] == "Asha"
    r = client.put(f"/api/profile/{DEVICE}", json={"name": "Asha K"}, headers={"X-Device-Key": KEY_A})
    assert r.status_code == 200


def test_older_apps_without_a_key_still_save_until_a_key_is_seen(client):
    assert client.put("/api/profile/olderphone01", json={"name": "Old"}).status_code == 200
    assert client.put("/api/profile/olderphone01", json={"name": "Old 2"}).status_code == 200


def test_a_malformed_key_is_refused(client):
    r = client.put(f"/api/profile/{DEVICE}x", json={"name": "x"}, headers={"X-Device-Key": "short"})
    assert r.status_code == 403


def _score(client, device, key, seconds=42.0, score=4):
    headers = {"X-Device-Key": key} if key else {}
    return client.post("/api/daily/score", json={
        "device": device, "name": "P", "date": dt.date.today().isoformat(),
        "score": score, "seconds": seconds}, headers=headers)


def test_daily_scores_belong_to_their_device(client):
    client.put(f"/api/profile/{DEVICE}", json={"name": "Asha"}, headers={"X-Device-Key": KEY_A})
    assert _score(client, DEVICE, KEY_B).status_code == 403
    assert _score(client, DEVICE, None).status_code == 403
    assert _score(client, DEVICE, KEY_A).status_code == 200


def test_impossibly_fast_daily_scores_are_refused(client):
    assert _score(client, "speedy-device-01", KEY_A, seconds=0.01, score=5).status_code == 400
    assert _score(client, "speedy-device-02", KEY_B, seconds=31.5, score=5).status_code == 200


def test_daily_board_shows_no_device_ids(client):
    _score(client, "board-device-01", KEY_A)
    board = client.get("/api/daily/leaderboard").get_json()
    assert board["everyone"] and all("device" not in row for row in board["everyone"])


def test_one_address_can_only_post_a_few_daily_scores(client):
    codes = [_score(client, f"flood-device-{i:03d}", None).status_code for i in range(21)]
    assert codes[:20] == [200] * 20
    assert codes[20] == 429


def test_neuropulse_saves_need_the_owners_key(client):
    body = {"device": "neuro-device-01", "answers": [], "seconds": 60}
    assert client.post("/api/neuro/result", json=body, headers={"X-Device-Key": KEY_A}).status_code == 200
    assert client.post("/api/neuro/result", json=body, headers={"X-Device-Key": KEY_B}).status_code == 403
    arcade = {"device": "neuro-device-01", "game": "x", "level": 1, "score": 1, "seconds": 10}
    assert client.post("/api/neuro/arcade", json=arcade).status_code == 403


def test_neuropulse_board_marks_me_instead_of_listing_ids():
    from games import neuropulse
    neuropulse.reset_for_tests()
    neuropulse.record_session("neuro-me-0001", [], name="Me", seconds=60)
    neuropulse.record_session("neuro-other-01", [], name="Other", seconds=60)
    board = neuropulse.leaderboard(device="neuro-me-0001")
    assert all("device" not in row for row in board["everyone"] + board["friends"])
    mine = [row for row in board["everyone"] if row["me"]]
    assert len(mine) == 1 and mine[0]["name"] == "Me"


# ---- topic caps -------------------------------------------------------------

def test_quiz_topics_are_capped(monkeypatch):
    from games import llm_json, topic_gen
    seen = {}

    def fake(prompt, *a, **k):
        seen["prompt"] = prompt
        raise llm_json.LLMError("offline")

    monkeypatch.setattr(llm_json, "json_items", fake)
    topic_gen._fetch("questions", "space " + "x" * 20000, 10, session_history=(), device=None)
    assert len(seen.get("prompt", "")) < 2000


def test_old_trivia_address_caps_input_and_survives_an_empty_body(client, monkeypatch):
    from games.trivia import routes
    calls = {}

    def fake(topic, difficulty, count):
        calls.update(topic=topic, count=count)
        return []

    monkeypatch.setattr(routes, "generate_questions_sync", fake)
    r = client.post("/trivia/generate", json={"topic": "y" * 5000, "count": 999})
    assert r.status_code == 200
    assert len(calls["topic"]) == 80 and calls["count"] == 20
    assert client.post("/trivia/generate").status_code == 200
