"""Game Center sign-in: what a refused phone is told, and which addresses the
server will fetch a certificate from."""

import re
import urllib.error
from pathlib import Path

import pytest

from app import create_app
from games import gc_auth

GOOD = "https://static.gc.apple.com/public-key/gc-prod-10.cer"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv("RENDER", raising=False)
    app, _ = create_app("development")
    app.config["TESTING"] = True
    return app.test_client()


def test_every_refusal_message_is_on_the_public_list():
    source = Path(gc_auth.__file__).read_text(encoding="utf-8")
    raised = set(re.findall(r'AuthError\(\s*"([^"{}]+)"\s*\)', source))
    raised |= {f"{what} is not base64" for what in ("signature", "salt")}
    assert raised, "found no AuthError messages to check"
    assert raised <= set(gc_auth.PUBLIC_REASONS), raised - set(gc_auth.PUBLIC_REASONS)


def test_an_unlisted_message_is_never_passed_on():
    assert gc_auth.public_reason(gc_auth.AuthError("Traceback: /srv/app/secret.py")) == \
        "could not verify the Game Center sign-in"
    assert gc_auth.public_reason(gc_auth.AuthError("not this app")) == "not this app"


def test_the_certificate_address_is_rebuilt_from_fixed_parts():
    assert gc_auth._check_cert_url(GOOD) == GOOD
    assert gc_auth._check_cert_url(GOOD.replace("static", "sandbox")) == \
        GOOD.replace("static", "sandbox")
    # Upper-case host is accepted but the address fetched is the fixed spelling.
    assert gc_auth._check_cert_url("https://STATIC.gc.apple.com/public-key/a.cer") == \
        "https://static.gc.apple.com/public-key/a.cer"


@pytest.mark.parametrize("url", [
    "",
    "http://static.gc.apple.com/public-key/a.cer",
    "https://apple.com/public-key/a.cer",
    "https://evil.apple.com/public-key/a.cer",
    "https://static.gc.apple.com.evil.com/public-key/a.cer",
    "https://static.gc.apple.com@evil.com/public-key/a.cer",
    "https://user:pw@static.gc.apple.com/public-key/a.cer",
    "https://static.gc.apple.com:8443/public-key/a.cer",
    "https://static.gc.apple.com:notaport/public-key/a.cer",
    "https://static.gc.apple.com/public-key/a.cer?next=http://evil.example",
    "https://static.gc.apple.com/public-key/a.cer#x",
    "https://static.gc.apple.com/other/a.cer",
    "https://static.gc.apple.com/public-key/../a.cer",
    "https://static.gc.apple.com/public-key/a.txt",
    "https://169.254.169.254/public-key/a.cer",
])
def test_other_addresses_are_refused(url):
    with pytest.raises(gc_auth.AuthError):
        gc_auth._check_cert_url(url)


def test_a_redirect_from_apple_is_not_followed():
    handler = gc_auth._NoRedirect()
    assert handler.redirect_request(None, None, 302, "Found", {}, "http://127.0.0.1/") is None


def test_a_failed_fetch_tells_the_phone_nothing_about_the_server(client, monkeypatch):
    def boom(url):
        raise urllib.error.URLError("[Errno 111] connection refused 10.0.0.5")
    monkeypatch.setattr(gc_auth, "_download", boom)
    gc_auth._cert_cache.clear()
    body = {"playerID": "T:_abc", "bundleID": "com.gamelab.controller", "publicKeyURL": GOOD,
            "timestamp": int(__import__("time").time() * 1000), "signature": "AAAA", "salt": "AAAA"}
    r = client.post("/api/auth/gamecenter", json=body)
    assert r.status_code == 401
    assert r.get_json()["error"] == "could not fetch Apple's certificate"
    assert "10.0.0.5" not in r.get_data(as_text=True)
