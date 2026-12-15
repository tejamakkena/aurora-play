"""The address a request really came from, for rate limiting.

On Render every request reaches the app through Render's own proxy, so
``request.remote_addr`` is the proxy's address and every player in the world
would share one rate-limit bucket. Behind a proxy the player's address is in
the headers the proxy adds instead.

TRUSTED_PROXY_HOPS says how many proxies sit in front of the app. It defaults
to 1 on Render (which sets RENDER=true) and 0 everywhere else, so a laptop or a
test run keys on the socket address as before. With no trusted proxy, client
headers are ignored: anyone can send them.
"""

import os

from flask import request

_FORWARDED_HEADERS = ("CF-Connecting-IP", "True-Client-IP")
_MAX_LEN = 64


def trusted_hops() -> int:
    raw = os.environ.get("TRUSTED_PROXY_HOPS")
    if raw is not None:
        try:
            return max(0, int(raw))
        except ValueError:
            return 0
    return 1 if os.environ.get("RENDER") else 0


def client_ip() -> str:
    """The player's address: the proxy-supplied one behind a proxy, else the socket's."""
    hops = trusted_hops()
    if hops:
        # Render's edge is Cloudflare, which overwrites these with the
        # address it actually saw, so a client cannot choose them.
        for name in _FORWARDED_HEADERS:
            value = (request.headers.get(name) or "").strip()
            if value:
                return value[:_MAX_LEN]
        chain = [part.strip() for part in
                 (request.headers.get("X-Forwarded-For") or "").split(",") if part.strip()]
        if len(chain) >= hops:
            # Each trusted proxy appends the address it saw, so the entry
            # `hops` from the end is the one the outermost trusted proxy saw.
            return chain[-hops][:_MAX_LEN]
    return request.remote_addr or "unknown"
