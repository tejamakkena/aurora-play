"""Game Center sign-in, checked on the server.

The iPhone asks Game Center for an identity-verification signature
(GKLocalPlayer.fetchItems(forIdentityVerificationSignature:)) and posts it
here. Apple signs ``teamPlayerID + bundleID + timestamp + salt`` with a key
whose certificate it publishes on an apple.com address, so a valid signature
proves the phone is signed in to that Game Center account, for this app,
just now. Only then do we hand back a token.

Saved scores and profiles then need that token (``require_player``), so a
score can only come from a real Game Center player and only on the phone
that player is signed in on. Nothing here ever sees a password.

Settings:
  GC_BUNDLE_IDS   the app's bundle ids, comma separated
                  (default com.gamelab.controller,com.gamelab.tv)
  SECRET_KEY      signs the tokens; set it on Render so tokens survive a
                  restart (without it players are asked to sign in again)
"""

import base64
import hashlib
import json
import os
import re
import struct
import threading
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from flask import Blueprint, current_app, jsonify, request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from utils.client_input import json_object

TOKEN_MAX_AGE = 30 * 24 * 3600        # a month; the phone refreshes on launch
MAX_CLOCK_SKEW_MS = 10 * 60 * 1000    # a signature older than 10 minutes is stale
FUTURE_SKEW_MS = 2 * 60 * 1000
_CERT_TIMEOUT = 10
_CERT_MAX_BYTES = 64 * 1024

gc_auth_bp = Blueprint("gc_auth", __name__)


class AuthError(Exception):
    """The signature could not be accepted; the message says why."""


# Everything a phone may be told about a refused sign-in. The reply is picked
# from this list, never taken from the exception itself, so nothing about the
# server can leak through an error (test_gc_auth_reasons keeps it in sync).
PUBLIC_REASONS = (
    "no body",
    "missing player id",
    "not this app",
    "signature is not base64",
    "salt is not base64",
    "bad timestamp",
    "signature is stale",
    "certificate is not on an Apple address",
    "certificate address is not plain https",
    "certificate address is not a certificate",
    "could not fetch Apple's certificate",
    "certificate too large",
    "certificate unreadable",
    "certificate expired",
    "unexpected key type",
    "signature does not match",
)
_FALLBACK_REASON = "could not verify the Game Center sign-in"


def public_reason(exc: Exception) -> str:
    text = str(exc)
    return next((r for r in PUBLIC_REASONS if r == text), _FALLBACK_REASON)


# ---------------------------------------------------------------------------
# Who the player is
# ---------------------------------------------------------------------------

def player_hash(team_player_id: str) -> str:
    """The same short id the app already uses for the house leaderboard
    (GameCenterManager.hash): Apple's id itself is never stored."""
    digest = hashlib.sha256(("aurora-play|" + team_player_id).encode("utf-8")).digest()
    return digest[:8].hex()


def _bundle_ids() -> set[str]:
    raw = os.environ.get("GC_BUNDLE_IDS", "com.gamelab.controller,com.gamelab.tv")
    return {b.strip() for b in raw.split(",") if b.strip()}


# ---------------------------------------------------------------------------
# Apple's certificate
# ---------------------------------------------------------------------------

_cert_cache: dict[str, tuple[float, bytes]] = {}
_cert_lock = threading.Lock()


# Apple publishes its signing certificates on these two addresses only
# (production and the sandbox used by development builds).
_CERT_HOSTS = ("static.gc.apple.com", "sandbox.gc.apple.com")
_CERT_PATH = re.compile(r"/public-key/[A-Za-z0-9._-]{1,64}\.cer")


def _check_cert_url(url: str) -> str:
    """Return the address to fetch, built from fixed parts, or raise.

    The phone chooses ``publicKeyURL``, so it is never fetched as given: the
    host must be one of Apple's two, over plain https, and the path a plain
    certificate file name. The address returned is rebuilt from the fixed host
    and the checked path."""
    parts = urlsplit(url or "")
    try:
        port = parts.port
    except ValueError:
        raise AuthError("certificate address is not plain https")
    host = next((h for h in _CERT_HOSTS if h == (parts.hostname or "").lower()), None)
    if parts.scheme != "https" or host is None:
        raise AuthError("certificate is not on an Apple address")
    if parts.username or parts.password or port not in (None, 443) or parts.query or parts.fragment:
        raise AuthError("certificate address is not plain https")
    if not _CERT_PATH.fullmatch(parts.path):
        raise AuthError("certificate address is not a certificate")
    return "https://" + host + parts.path


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """An Apple address that redirects somewhere else is refused, not followed."""

    def redirect_request(self, *args, **kwargs):
        return None


_opener = urllib.request.build_opener(_NoRedirect)


def _download(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "rumpus-server"})
    with _opener.open(req, timeout=_CERT_TIMEOUT) as resp:  # address checked by _check_cert_url
        return resp.read(_CERT_MAX_BYTES + 1)


def _certificate_bytes(url: str) -> bytes:
    url = _check_cert_url(url)
    now = time.time()
    with _cert_lock:
        hit = _cert_cache.get(url)
        if hit and now - hit[0] < 24 * 3600:
            return hit[1]
    try:
        data = _download(url)
    except Exception as exc:
        current_app.logger.info("Game Center certificate fetch failed: %s", type(exc).__name__)
        raise AuthError("could not fetch Apple's certificate")
    if len(data) > _CERT_MAX_BYTES:
        raise AuthError("certificate too large")
    with _cert_lock:
        if len(_cert_cache) > 16:
            _cert_cache.clear()
        _cert_cache[url] = (now, data)
    return data


def _load_certificate(data: bytes):
    from cryptography import x509
    try:
        return x509.load_der_x509_certificate(data)
    except ValueError:
        try:
            return x509.load_pem_x509_certificate(data)
        except ValueError:
            raise AuthError("certificate unreadable")


# ---------------------------------------------------------------------------
# The check
# ---------------------------------------------------------------------------

def _b64(value, what: str) -> bytes:
    try:
        return base64.b64decode(str(value or ""), validate=True)
    except Exception:
        raise AuthError(f"{what} is not base64")


def verify(body: dict, now_ms: int | None = None) -> str:
    """Return the player's short id, or raise AuthError."""
    if not isinstance(body, dict):
        raise AuthError("no body")
    player_id = str(body.get("playerID") or "")
    bundle_id = str(body.get("bundleID") or "")
    if not player_id or len(player_id) > 128:
        raise AuthError("missing player id")
    if bundle_id not in _bundle_ids():
        raise AuthError("not this app")
    signature = _b64(body.get("signature"), "signature")
    salt = _b64(body.get("salt"), "salt")
    try:
        timestamp = int(body.get("timestamp"))
    except (TypeError, ValueError, OverflowError):      # OverflowError: int(inf)
        raise AuthError("bad timestamp")
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    if timestamp < now_ms - MAX_CLOCK_SKEW_MS or timestamp > now_ms + FUTURE_SKEW_MS:
        raise AuthError("signature is stale")

    cert = _load_certificate(_certificate_bytes(str(body.get("publicKeyURL") or "")))
    now_s = now_ms / 1000
    if not (cert.not_valid_before_utc.timestamp() <= now_s <= cert.not_valid_after_utc.timestamp()):
        raise AuthError("certificate expired")

    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding, rsa
    key = cert.public_key()
    if not isinstance(key, rsa.RSAPublicKey):
        raise AuthError("unexpected key type")
    payload = (player_id.encode("utf-8") + bundle_id.encode("utf-8")
               + struct.pack(">Q", timestamp) + salt)
    try:
        key.verify(signature, payload, padding.PKCS1v15(), hashes.SHA256())
    except InvalidSignature:
        raise AuthError("signature does not match")
    return player_hash(player_id)


# ---------------------------------------------------------------------------
# Tokens
# ---------------------------------------------------------------------------

def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="rumpus-gc-auth")


def issue_token(player: str) -> str:
    return _serializer().dumps({"p": player})


def player_from_token(token: str | None) -> str | None:
    if not token:
        return None
    try:
        data = _serializer().loads(token, max_age=TOKEN_MAX_AGE)
    except (BadSignature, SignatureExpired):
        return None
    player = data.get("p") if isinstance(data, dict) else None
    return player if isinstance(player, str) and len(player) == 16 else None


def request_player() -> str | None:
    """The signed-in player on the current request, or None."""
    header = request.headers.get("Authorization") or ""
    if not header.startswith("Bearer "):
        return None
    return player_from_token(header[7:].strip())


# ---------------------------------------------------------------------------
# Which phone belongs to which player
# ---------------------------------------------------------------------------
# Scores and profiles are keyed on the phone's device id. The first signed-in
# player to save under a device id owns it; after that only they may.

_owner_lock = threading.Lock()


def _owners_path() -> Path:
    override = os.environ.get("GC_OWNERS_PATH")
    if override:
        return Path(override)
    return Path(__file__).resolve().parents[1] / "data" / "gc_owners.json"


def _owners_load() -> dict:
    try:
        data = json.loads(_owners_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _owners_save(data: dict) -> None:
    try:
        path = _owners_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data), encoding="utf-8")
        tmp.replace(path)
    except OSError:
        pass


def owns(device: str, player: str) -> bool:
    with _owner_lock:
        data = _owners_load()
        owner = data.get(device)
        if owner is None:
            data[device] = player
            _owners_save(data)
            return True
        return owner == player


def require_player(device: str):
    """(player, None) when the request is from the signed-in owner of
    `device`, else (None, error response)."""
    player = request_player()
    if player is None:
        return None, (jsonify({"success": False, "error": "sign in to Game Center",
                               "code": "SIGN_IN_REQUIRED"}), 401)
    if not owns(device, player):
        return None, (jsonify({"success": False, "error": "not this player's device",
                               "code": "NOT_OWNER"}), 403)
    return player, None


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------

@gc_auth_bp.route("/gamecenter", methods=["POST"])
def gamecenter_sign_in():
    body = json_object()
    try:
        player = verify(body)
    except AuthError as exc:
        return jsonify({"success": False, "error": public_reason(exc)}), 401
    return jsonify({"success": True, "token": issue_token(player), "gcID": player,
                    "expiresIn": TOKEN_MAX_AGE})
