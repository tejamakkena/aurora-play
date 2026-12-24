"""A safety layer in front of the browser games' Socket.IO handlers.

The seventeen browser games were written trusting what a browser sends: that
the payload is a dict, that ``room_code`` is text, that a name is a name. A
socket can send anything, and each game would need the same checks in every
handler, so they are done once here. ``app.py`` hands the games this object
instead of the real ``SocketIO``; it looks the same to them.

For every event it
  * makes the payload a dict and cleans it (``clean``), so a handler never
    meets a list where it expects text, a million-character name, markup in
    something the page will display, or NaN;
  * limits how fast one connection can send, and how many rooms one address
    can open.

It also lets several games listen for ``disconnect`` on the shared namespace.
Socket.IO keeps only the last handler registered for an event, so before this
only Hangman ever cleaned up after a player who closed the tab.

The native apps' ``/native`` namespace does its own checks and does not come
through here.
"""

import logging
import math
import re
import time

from flask import request
from flask_socketio import emit

from utils.client_ip import client_ip
from utils.flood import SlidingWindow

logger = logging.getLogger(__name__)

MAX_TEXT = 300            # any ordinary string: a guess, a word, a hint
MAX_NAME = 40             # room for a full Google name
MAX_CODE = 24
MAX_IMAGE = 900_000       # a Canvas Battle drawing (a PNG data URL)
MAX_ITEMS = 500           # list entries / dict keys kept
MAX_DEPTH = 6
MAX_NUMBER = 1_000_000_000

#: Events one connection may send per second. Pong and friends send one or two
#: per animation frame, up to 240 a second on a fast display.
EVENTS_PER_SECOND = 300
#: Rooms one address may open or join, over ten minutes.
room_entries = SlidingWindow(120, 600)

_CODE_JUNK = re.compile(r"[^A-Za-z0-9 _-]")
_IMAGE = re.compile(r"data:image/(?:png|jpeg|webp);base64,[A-Za-z0-9+/=]+")
_CODE_KEYS = frozenset({"room_code", "game_id"})
_ENTRY_EVENT = re.compile(r"(?:^|_)(?:create|join)(?:_|$)")


def clean_text(value: str, limit: int = MAX_TEXT) -> str:
    """Printable text only, no angle brackets, at most ``limit`` characters.

    The pages escape what they display; dropping ``<`` and ``>`` as well means
    a page that forgets to, or an old copy in a browser's cache, still cannot
    be made to run someone else's markup.
    """
    kept = "".join(ch for ch in value[:limit * 2] if ch not in "<>" and (ch.isprintable() or ch == "\n"))
    return kept[:limit]


def clean_name(value, fallback: str = "Player") -> str:
    if not isinstance(value, str):
        return fallback
    return " ".join(clean_text(value, MAX_NAME).split()) or fallback


def clean_code(value) -> str:
    return _CODE_JUNK.sub("", value[:MAX_CODE * 2])[:MAX_CODE].strip() if isinstance(value, str) else ""


def clean_image(value) -> str:
    """A drawing, or "" for anything that is not an inline picture."""
    if not isinstance(value, str) or len(value) > MAX_IMAGE or not _IMAGE.fullmatch(value):
        return ""
    return value


def clean(value, depth: int = 0):
    """A payload value cut down to sane sizes and types."""
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, str):
        return clean_text(value)
    if isinstance(value, int):
        return max(-MAX_NUMBER, min(MAX_NUMBER, value))
    if isinstance(value, float):
        return max(-MAX_NUMBER, min(MAX_NUMBER, value)) if math.isfinite(value) else 0
    if depth >= MAX_DEPTH:
        return None
    if isinstance(value, dict):
        return {clean_text(str(k), 64): clean(v, depth + 1) for k, v in list(value.items())[:MAX_ITEMS]}
    if isinstance(value, (list, tuple)):
        return [clean(v, depth + 1) for v in value[:MAX_ITEMS]]
    return None                                        # bytes and anything else


def clean_payload(data) -> dict:
    """What a handler gets: always a dict, with the shared keys normalised."""
    if not isinstance(data, dict):
        return {}
    out = {}
    for key, value in list(data.items())[:MAX_ITEMS]:
        if key in _CODE_KEYS:
            out[key] = clean_code(value)
        elif key == "player_name":
            out[key] = clean_name(value)
        elif key == "canvas_data":
            out[key] = clean_image(value)
        else:
            out[clean_text(str(key), 64)] = clean(value)
    return out


class RoomTable(dict):
    """Rooms by code, never more than ``limit``: the oldest makes way.

    A browser game's room is dropped when its players leave, but a closed tab
    does not always say goodbye, so without a ceiling the tables only grow.
    """

    def __init__(self, limit: int = 500) -> None:
        super().__init__()
        self.limit = limit

    def __setitem__(self, code, room) -> None:
        if code not in self:
            while len(self) >= self.limit:
                super().__delitem__(next(iter(self)))
        super().__setitem__(code, room)


class _EventBudget:
    """At most ``EVENTS_PER_SECOND`` events per connection; the rest are dropped."""

    def __init__(self) -> None:
        self._seen: dict[str, list] = {}

    def allow(self, sid: str) -> bool:
        second = int(time.monotonic())
        entry = self._seen.get(sid)
        if entry is None or entry[0] != second:
            if len(self._seen) > 5000:
                self._seen = {k: v for k, v in self._seen.items() if v[0] == second}
            self._seen[sid] = [second, 1]
            return True
        entry[1] += 1
        return entry[1] <= EVENTS_PER_SECOND


class GuardedSocketIO:
    """``SocketIO`` for the browser games, with every payload cleaned first."""

    def __init__(self, socketio) -> None:
        self._socketio = socketio
        self._budget = _EventBudget()
        self._on_disconnect: dict[str, list] = {}

    def __getattr__(self, name):
        return getattr(self._socketio, name)

    def emit(self, event: str, *args, **kwargs) -> None:
        """Answer on the connection the event came in on.

        ``SocketIO.emit`` uses the shared one unless told otherwise. Connect 4,
        Digit Guess, Pong, Road Fighter and Stick Fight have their own, so
        their "game started" went where nobody was listening.
        """
        kwargs.setdefault("namespace", request.namespace)
        self._socketio.emit(event, *args, **kwargs)

    def on(self, event: str, namespace: str | None = None):
        def register(handler):
            if event == "disconnect":
                self._add_disconnect(handler, namespace)
            else:
                self._socketio.on(event, namespace=namespace)(self._guard(event, handler))
            return handler
        return register

    def _add_disconnect(self, handler, namespace) -> None:
        key = namespace or "/"
        if key in self._on_disconnect:
            self._on_disconnect[key].append(handler)
            return
        handlers = self._on_disconnect[key] = [handler]

        def everyone(*_reason):
            for each in list(handlers):
                try:
                    each()
                except Exception:         # one game's mistake must not stop the others
                    logger.exception("disconnect clean-up failed")
        self._socketio.on("disconnect", namespace=namespace)(everyone)

    def _guard(self, event: str, handler):
        takes_payload = handler.__code__.co_argcount > 0
        enters_room = bool(_ENTRY_EVENT.search(event))

        def guarded(*args):
            if not self._budget.allow(request.sid):
                return None
            if enters_room and not room_entries.hit(client_ip()):
                emit("error", {"message": "Too many rooms from here. Try again in a few minutes."})
                return None
            if not takes_payload:
                return handler()
            return handler(clean_payload(args[0] if args else None))
        return guarded
