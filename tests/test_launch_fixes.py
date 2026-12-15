"""The launch fixes: real client address behind Render, per-area rate limits,
Game Center sign-in for saved scores and profiles, no device ids on public
boards, topic length caps."""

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


# ---- Game Center sign-in ----------------------------------------------------

import base64
import struct
import time

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.x509.oid import NameOID

CERT_URL = "https://static.gc.apple.com/public-key/gc-prod-10.cer"
BUNDLE = "com.gamelab.controller"


def _make_cert(days_valid=365, offset_days=0):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Test Game Center signing"),
                      x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Apple Inc.")])
    start = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=offset_days - 1)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(start).not_valid_after(start + dt.timedelta(days=days_valid))
            .sign(key, hashes.SHA256()))
    return key, cert.public_bytes(serialization.Encoding.DER)


@pytest.fixture
def apple(monkeypatch):
    """A stand-in for Apple: a signing key whose certificate is 'served' at
    Apple's address."""
    from games import gc_auth
    key, der = _make_cert()
    fetched = []

    def fake_download(url):
        fetched.append(url)
        return der

    monkeypatch.setattr(gc_auth, "_download", fake_download)
    gc_auth._cert_cache.clear()
    return {"key": key, "fetched": fetched}


def _signed(key, player="T:_abc123", bundle=BUNDLE, ts=None, salt=b"salty-bytes", url=CERT_URL):
    ts = int(time.time() * 1000) if ts is None else ts
    payload = player.encode() + bundle.encode() + struct.pack(">Q", ts) + salt
    sig = key.sign(payload, padding.PKCS1v15(), hashes.SHA256())
    return {"playerID": player, "bundleID": bundle, "publicKeyURL": url, "timestamp": ts,
            "signature": base64.b64encode(sig).decode(), "salt": base64.b64encode(salt).decode()}


def _sign_in(client, apple, player="T:_abc123"):
    r = client.post("/api/auth/gamecenter", json=_signed(apple["key"], player=player))
    assert r.status_code == 200, r.get_json()
    return {"Authorization": "Bearer " + r.get_json()["token"]}


def test_a_real_signature_signs_the_player_in(client, apple):
    r = client.post("/api/auth/gamecenter", json=_signed(apple["key"]))
    body = r.get_json()
    assert r.status_code == 200 and body["success"]
    from games import gc_auth
    assert body["gcID"] == gc_auth.player_hash("T:_abc123")
    assert apple["fetched"] == [CERT_URL]


@pytest.mark.parametrize("change, reason", [
    ({"bundleID": "com.someone.else"}, "not this app"),
    ({"playerID": "T:_someone_else"}, "signature does not match"),
    ({"publicKeyURL": "https://evil.example.com/key.cer"}, "not on an Apple address"),
    ({"publicKeyURL": "http://static.gc.apple.com/public-key/gc-prod-10.cer"}, "not on an Apple address"),
    ({"publicKeyURL": "https://static.gc.apple.com.evil.com/k.cer"}, "not on an Apple address"),
    ({"signature": "%%%not-base64%%%"}, "not base64"),
    ({"timestamp": "yesterday"}, "bad timestamp"),
])
def test_a_tampered_sign_in_is_refused(client, apple, change, reason):
    body = _signed(apple["key"])
    if "bundleID" in change:
        body = _signed(apple["key"], bundle=change["bundleID"])
    else:
        body.update(change)
    r = client.post("/api/auth/gamecenter", json=body)
    assert r.status_code == 401
    assert reason in r.get_json()["error"]


def test_an_old_or_future_signature_is_refused(client, apple):
    old = int(time.time() * 1000) - 11 * 60 * 1000
    future = int(time.time() * 1000) + 5 * 60 * 1000
    for ts in (old, future):
        r = client.post("/api/auth/gamecenter", json=_signed(apple["key"], ts=ts))
        assert r.status_code == 401 and "stale" in r.get_json()["error"]


def test_a_signature_from_another_key_is_refused(client, apple):
    impostor, _ = _make_cert()
    r = client.post("/api/auth/gamecenter", json=_signed(impostor))
    assert r.status_code == 401 and "does not match" in r.get_json()["error"]


def test_an_expired_certificate_is_refused(client, monkeypatch):
    from games import gc_auth
    key, der = _make_cert(days_valid=1, offset_days=-30)
    monkeypatch.setattr(gc_auth, "_download", lambda url: der)
    gc_auth._cert_cache.clear()
    r = client.post("/api/auth/gamecenter", json=_signed(key))
    assert r.status_code == 401 and "expired" in r.get_json()["error"]


def test_a_forged_token_is_refused(client, apple):
    r = client.put(f"/api/profile/{DEVICE}", json={"name": "x"},
                   headers={"Authorization": "Bearer made.up.token"})
    assert r.status_code == 401


def test_saves_need_a_sign_in(client):
    assert client.put(f"/api/profile/{DEVICE}", json={"name": "Guest"}).status_code == 401
    assert _score(client, DEVICE, None).status_code == 401
    body = {"device": DEVICE, "answers": [], "seconds": 60}
    assert client.post("/api/neuro/result", json=body).status_code == 401
    arcade = {"device": DEVICE, "game": "x", "level": 1, "score": 1, "seconds": 10}
    assert client.post("/api/neuro/arcade", json=arcade).status_code == 401


def test_a_phone_belongs_to_the_first_player_who_saves_on_it(client, apple):
    asha = _sign_in(client, apple, "T:_asha")
    ravi = _sign_in(client, apple, "T:_ravi")
    assert client.put(f"/api/profile/{DEVICE}", json={"name": "Asha"}, headers=asha).status_code == 200
    assert client.put(f"/api/profile/{DEVICE}", json={"name": "Hijacked"}, headers=ravi).status_code == 403
    assert _score(client, DEVICE, ravi).status_code == 403
    assert client.get(f"/api/profile/{DEVICE}").get_json()["profile"]["name"] == "Asha"


def _score(client, device, headers, seconds=42.0, score=4):
    return client.post("/api/daily/score", json={
        "device": device, "name": "P", "date": dt.date.today().isoformat(),
        "score": score, "seconds": seconds}, headers=headers or {})


def test_one_daily_score_per_player_even_across_phones(client, apple):
    asha = _sign_in(client, apple, "T:_asha")
    assert _score(client, "asha-phone-0001", asha).status_code == 200
    assert _score(client, "asha-ipad-00001", asha).status_code == 400


def test_impossibly_fast_daily_scores_are_refused(client, apple):
    asha = _sign_in(client, apple, "T:_asha")
    assert _score(client, "speedy-device-01", asha, seconds=0.01, score=5).status_code == 400
    assert _score(client, "speedy-device-01", asha, seconds=31.5, score=5).status_code == 200


def test_made_up_scores_are_never_kept_or_shown(client, apple):
    from games import daily
    today = dt.date.today().isoformat()
    # A score saved before sign-in was required, written straight to the file.
    data = {today: {"old-device-0001": {"name": "Fake", "score": 5, "seconds": 1.0}}}
    daily._save(data)
    assert all(r["name"] != "Fake" for r in daily.leaderboard(today)["everyone"])
    assert not daily.submit("free-device-001", "Fake", today, 5, 30)   # no player: refused
    asha = _sign_in(client, apple, "T:_asha")
    assert _score(client, "asha-phone-0001", asha).status_code == 200
    assert "old-device-0001" not in daily._load()[today]
    board = client.get("/api/daily/leaderboard").get_json()["everyone"]
    assert [r["name"] for r in board] == ["P"] and all("device" not in r for r in board)


def test_one_address_can_only_post_a_few_daily_scores(client, apple):
    codes = []
    for i in range(21):
        h = _sign_in(client, apple, f"T:_player{i}")
        codes.append(_score(client, f"flood-device-{i:03d}", h).status_code)
    assert codes[:20] == [200] * 20
    assert codes[20] == 429


def test_neuropulse_ranks_only_signed_in_players(client, apple):
    from games import neuropulse
    neuropulse.reset_for_tests()
    neuropulse.record_session("guest-device-01", [], name="Guest", seconds=60)
    asha = _sign_in(client, apple, "T:_asha")
    body = {"device": "neuro-me-0001", "answers": [], "seconds": 60, "name": "Asha"}
    assert client.post("/api/neuro/result", json=body, headers=asha).status_code == 200
    board = neuropulse.leaderboard(device="neuro-me-0001")
    assert [r["name"] for r in board["everyone"]] == ["Asha"]
    assert board["everyone"][0]["me"] and "device" not in board["everyone"][0]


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


def test_certificate_address_is_rebuilt_from_fixed_parts():
    from games import gc_auth
    assert gc_auth._check_cert_url(CERT_URL) == CERT_URL
    for bad in ("https://www.apple.com/public-key/gc-prod-10.cer",
                "https://static.gc.apple.com/other/gc-prod-10.cer",
                "https://static.gc.apple.com/public-key/gc-prod-10.cer?x=1",
                "https://static.gc.apple.com/public-key/../gc-prod-10.cer"):
        with pytest.raises(gc_auth.AuthError):
            gc_auth._check_cert_url(bad)
