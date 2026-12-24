"""Per-address limits for things Flask-Limiter cannot see (Socket.IO events).

Flask-Limiter only counts HTTP requests. Opening a room, or guessing at room
codes, happens over a socket, so it is counted here instead: a sliding window
per address, held in memory like the rooms themselves.
"""

import threading
import time
from collections import deque

#: Addresses remembered at once. Past this the quietest are forgotten, so a
#: flood from many addresses cannot grow the table without end.
MAX_KEYS = 20_000


class SlidingWindow:
    """At most ``limit`` hits per ``seconds`` for each key."""

    def __init__(self, limit: int, seconds: float) -> None:
        self.limit = limit
        self.seconds = seconds
        self._hits: dict[str, deque] = {}
        self._lock = threading.Lock()

    def _recent(self, key: str, now: float) -> deque:
        hits = self._hits.get(key) or deque()
        while hits and now - hits[0] >= self.seconds:
            hits.popleft()
        return hits

    def hit(self, key: str, now: float | None = None) -> bool:
        """Count one use. False (and not counted) when the key is over its limit."""
        now = time.time() if now is None else now
        with self._lock:
            hits = self._recent(key, now)
            if len(hits) >= self.limit:
                self._hits[key] = hits
                return False
            hits.append(now)
            self._hits[key] = hits
            if len(self._hits) > MAX_KEYS:
                self._prune(now)
            return True

    def blocked(self, key: str, now: float | None = None) -> bool:
        """True when the key has used up its limit. Counts nothing."""
        now = time.time() if now is None else now
        with self._lock:
            return len(self._recent(key, now)) >= self.limit

    def _prune(self, now: float) -> None:
        for key in [k for k, h in self._hits.items() if not h or now - h[-1] >= self.seconds]:
            del self._hits[key]
        for key in sorted(self._hits, key=lambda k: self._hits[k][-1])[:max(0, len(self._hits) - MAX_KEYS)]:
            del self._hits[key]

    def forget(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._hits.clear()


#: Rooms one address may open. A TV opens one per game picked; a household
#: (one shared address) never comes near this.
room_opens = SlidingWindow(60, 600)
#: Quizzes one address may have written for it over the socket (a paid model).
quiz_requests = SlidingWindow(60, 3600)
#: Different wrong room codes one address may try, so codes cannot be found by
#: guessing. ``tried_codes`` ("address code") is what makes a repeat not count.
bad_codes = SlidingWindow(60, 60)
tried_codes = SlidingWindow(1, 60)
