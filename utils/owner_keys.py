"""Only the phone that owns a device id may change what is saved under it.

Profiles, Daily Challenge scores and NeuroPulse ratings are keyed on a device
id, and device ids are not secret: every phone in a room sees the others'.
So each phone also keeps a private key and sends it in the ``X-Device-Key``
header when it saves anything. The first key seen for a device id is kept
(as a hash); after that, a save for that id must carry the same key.

A save with no key is still accepted for an id that has never sent one, so
app versions from before this change keep working. Once an id has a key, a
save without it is refused.
"""

import hashlib
import hmac
import json
import os
import re
import threading
from pathlib import Path

from flask import request

HEADER = "X-Device-Key"
_KEY_RE = re.compile(r"^[A-Za-z0-9-]{16,128}$")
_lock = threading.Lock()


def _path() -> Path:
    override = os.environ.get("OWNER_KEYS_PATH")
    if override:
        return Path(override)
    return Path(__file__).resolve().parents[1] / "data" / "owner_keys.json"


def _load() -> dict:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save(data: dict) -> None:
    try:
        path = _path()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data), encoding="utf-8")
        tmp.replace(path)
    except OSError:
        pass


def _digest(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def allowed(device: str, key: str | None) -> bool:
    """True when a save for `device` carrying `key` may go ahead."""
    key = (key or "").strip()
    if key and not _KEY_RE.match(key):
        return False
    with _lock:
        data = _load()
        known = data.get(device)
        if known is None:
            if key:
                data[device] = _digest(key)
                _save(data)
            return True
        if not key:
            return False
        return hmac.compare_digest(known, _digest(key))


def request_allowed(device: str) -> bool:
    """`allowed` for the key on the current request."""
    return allowed(device, request.headers.get(HEADER))
