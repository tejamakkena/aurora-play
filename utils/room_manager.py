"""Shared room + player state for the native iOS/tvOS hub.

Every one of the 17 browser games re-implements this from scratch with its own
module-level ``<game>_rooms = {}`` dict and its own ``generate_room_code()``.
This is the single implementation the native hub uses instead.

Two design points worth stating up front:

1.  **The TV is never in ``players``.** It lives in ``tv_sids`` and is joined to
    the Socket.IO room, so it receives every broadcast without appearing in the
    lobby roster or counting toward the minimum-player gate.

2.  **``to_json()`` emits Swift key names exactly.** The client decodes with a
    default ``JSONDecoder`` (no snake_case conversion), so ``isReady`` and
    ``gameID`` are spelled that way here. A mismatch does not raise -- it makes
    the whole payload decode to nil and the screen silently never updates.
"""

import hmac
import random
import secrets
import threading
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable

# O/0 and I/1 are omitted: the TV renders this code at 96pt across a living room
# and a misread character means the phone simply cannot join.
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 6

EMPTY_GRACE_SECONDS = 600       # room with nobody in it survives this long (switching apps, a Wi-Fi blip)
ROOM_TTL_SECONDS = 6 * 3600     # hard ceiling regardless of activity (a long Game Night)
#: Rooms held at once. Each keeps its engine and history in memory, so without
#: a ceiling a script opening rooms could use up the whole server.
MAX_LIVE_ROOMS = 2000
#: A lobby seat survives a dropped connection this long (a phone switching
#: apps or tabs). Mid-game seats are never evicted: the seat holds the
#: player's name, score and cards, and the player may come back at any time.
RECONNECT_GRACE_SECONDS = 60
#: Mid-game, a phone that drops (screen lock, app switch, Wi-Fi blip) is still
#: treated as sitting at the table for this long: it keeps its turn, its cards
#: and its answer, and the round waits for it. Only after this does the game
#: move on without it. Someone who taps Leave is gone at once.
DROP_GRACE_SECONDS = 10.0


class RoomState(str, Enum):
    LOBBY = "lobby"
    PLAYING = "playing"
    RESULTS = "results"


def generate_room_code(exists: Callable[[str], bool]) -> str:
    """Generate a code that passes ``exists``. Exposed as a free function so the
    legacy games can adopt it later without importing the registry."""
    for _ in range(12):
        code = "".join(random.choices(CODE_ALPHABET, k=CODE_LENGTH))
        if not exists(code):
            return code
    raise RuntimeError("room code space exhausted")


class ServerFull(RuntimeError):
    """MAX_LIVE_ROOMS reached: no new room until some close."""


def _same(a: str | None, b: str | None) -> bool:
    """Compare two secrets without leaking, by timing, how much of them matched."""
    return bool(a) and bool(b) and hmac.compare_digest(
        a.encode("utf-8", "surrogatepass"), b.encode("utf-8", "surrogatepass"))


@dataclass
class Player:
    """One phone. ``id`` is the stable device UUID, ``sid`` the current socket.

    A bot (``is_bot=True``) is a seat filler with no socket: it never appears
    in ``player_by_sid``, can never hold the host flag, and does not keep a
    room alive on its own (see ``Room.is_empty``).
    """

    id: str
    name: str
    is_ready: bool = False
    score: int = 0
    is_host: bool = False
    sid: str | None = None
    connected: bool = True
    disconnected_at: float | None = None
    is_bot: bool = False
    # Bot bookkeeping, maintained by games.native_hub.bots: the phase key the
    # bot last scheduled for, and the timestamp after which it may act.
    bot_phase_key: str = ""
    bot_act_at: float = 0.0
    #: One random id per app launch / browser tab (sent by the client in
    #: join_room). Lets a returning phone reclaim its own seat while its old
    #: socket is still half-open. Never sent to other clients.
    client_id: str | None = None
    #: The phone's Game Center player, hashed by the phone (utils.validators.
    #: gc_id). The TV's house leaderboard keys on it. None for a guest.
    gc_id: str | None = None
    #: A secret only this phone knows (sent in join_room, kept on the device,
    #: never sent to anyone else). Player ids are public -- every board names
    #: them -- so without it anyone in the room could take over the seat, and
    #: see the hand, of a player whose phone had dropped. None: an older app.
    seat_key: str | None = None
    #: They tapped Leave (as opposed to a phone that dropped and may be back).
    left: bool = False
    #: The engine has been told this player is gone (on_player_leave); it is
    #: told again (on_player_join) if they come back.
    engine_gone: bool = False

    @property
    def present(self) -> bool:
        """At the table as far as the game is concerned: connected, or dropped
        so recently that they are probably on their way back."""
        if self.connected or self.is_bot:
            return True
        if self.left or self.disconnected_at is None:
            return False
        return time.time() - self.disconnected_at < DROP_GRACE_SECONDS

    def to_json(self) -> dict:
        """The Swift ``Player`` struct. ``isBot`` is additive -- Swift's
        ``JSONDecoder`` ignores unknown keys, so old clients keep working."""
        out = self._base_json()
        if self.gc_id:
            out["gcID"] = self.gc_id        # additive: only for Game Center players
        return out

    def _base_json(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "isReady": self.is_ready,
            "score": self.score,
            "isHost": self.is_host,
            "isBot": self.is_bot,
            # Additive: a phone that dropped and may still come back.
            "isAway": (not self.connected) and not self.is_bot,
        }


def _teams_json(room):
    from games import teams
    return teams.to_json(room)


def _options_json(room):
    from games.native_hub import options
    return options.to_json(room)


def _resume_blob(room):
    try:
        from games import room_resume
        return room_resume.blob(room)
    except Exception:
        return None


def _feedback_json(room):
    if room.state is not RoomState.RESULTS:
        return None
    votes = list(room.feedback.values())
    return {"love": votes.count("love"), "skip": votes.count("skip")}


def _time_ends_at(room):
    engine = room.engine
    if (engine is None or room.state is not RoomState.PLAYING or room.phase != "play"
            or not getattr(engine, "time_limit", 0)):
        return None
    return round(engine.began_at + engine.time_limit, 1)


def _night_json(room):
    from games import game_night
    return game_night.to_json(room)


@dataclass
class Room:
    code: str
    game_id: str
    state: RoomState = RoomState.LOBBY
    #: Sub-phase within PLAYING. "rules" while the room waits for the host to
    #: tap Begin after Start Game -- the engine is constructed but not
    #: started, so no clocks run and nothing is dealt. "play" once the host
    #: begins (or for any room that never passed through the gate).
    phase: str = "play"
    players: list[Player] = field(default_factory=list)   # phones only
    tv_sids: set[str] = field(default_factory=set)        # the room's own TV: may act as host
    #: Extra screens that only watch. They get every broadcast through the
    #: Socket.IO room, and nothing they send is obeyed.
    board_sids: set[str] = field(default_factory=set)
    #: The device id of the TV that opened the room, and a random key the TV
    #: gets inside its resume blob. Either one proves a rejoining socket is
    #: that TV; the room code alone, which every guest has, does not.
    tv_id: str | None = None
    tv_key: str = field(default_factory=lambda: secrets.token_urlsafe(16), repr=False)
    solo: bool = False
    #: Content-pack id ("en", "te", "hi", ...) chosen at room creation.
    #: Engines read it via ``getattr(room, "content_pack", "en")``.
    content_pack: str = "en"
    #: Free-text Travel Mode topic ("Tollywood movies", "cricket", ...),
    #: set by the host/passenger in the lobby. Quiz engines read it via
    #: ``getattr(room, "topic", "")``; when non-empty they generate fresh
    #: questions from games/topic_gen.py instead of the fixed packs.
    topic: str = ""
    #: Per-game lobby picks (games/native_hub/options.py), {key: value}.
    options: dict = field(default_factory=dict)
    #: Externally fetched questions injected at room creation: the iOS
    #: client calls GET /api/travel/questions (or legacy POST
    #: /trivia/generate) and passes the result as "seedQuestions" in
    #: create_room. TriviaEngine prefers these over topic generation and
    #: the content packs. Each item is {"question", "options"[4],
    #: "correct_answer" 0-3}, validated on the way in.
    seed_questions: list = field(default_factory=list)
    #: The player currently holding the microphone for the cross-device
    #: voice loop (TV speaks, this phone listens). Set via the claim_mic
    #: socket event; None means no phone has claimed it yet.
    mic_player_id: str | None = None
    # The solo placeholder's identity, held here rather than added to
    # `players` immediately at create_room time -- deferred until start_game
    # actually fires, and only materialized then if nobody real has joined by
    # that point. Lets a solo room's lobby (with its real room code) sit open
    # long enough for a phone to join it normally, in which case the real
    # phone player is used instead and this placeholder is never created at
    # all. See games/native_hub/socket_events.py's handle_start_game.
    pending_host_id: str | None = None
    pending_host_name: str = "Player 1"
    #: The first phone in the room. If it drops (a tab switch) another phone
    #: is promoted meanwhile, and it takes the host flag back when it returns.
    preferred_host_id: str | None = None
    engine: Any = None
    # Rolling per-(pack, question-kind) history of recently asked question
    # texts, maintained by content_packs.record_questions(). Quiz engines
    # skip these when sampling a new session's pool so back-to-back games
    # in the same room don't replay the same questions. Additive only --
    # safe for any engine that never heard of it.
    question_history: dict = field(default_factory=dict)
    #: Game Night (games/game_night.py): the playlist, which game is up,
    #: and the running night scoreboard. None outside a Game Night.
    night: dict | None = None
    #: Teams mode (games/teams.py): 2-4 named teams scoring together.
    #: None when everyone plays for themselves.
    teams: dict | None = None
    #: The last finished game's ranking (broadcast.final_results): what every
    #: results screen shows, in order. Sent only while state is RESULTS.
    results: list = field(default_factory=list)
    #: After-game taps on the results screen, {playerID: "love" | "skip"}
    #: (games/feedback.py). Cleared each time a game finishes.
    feedback: dict = field(default_factory=dict)
    #: The Game Night show host's lines (games/show_host.py): queued here,
    #: sent once each as a ``host_line`` event (broadcast.flush_host_lines).
    host_queue: list = field(default_factory=list)
    host_seq: int = 0
    host_sent: int = 0
    # Bumped on start and on finish. A background pump captures the value it was
    # spawned with and exits as soon as it no longer matches, so a pump from a
    # previous round can never double-broadcast into the next one.
    generation: int = 0
    created_at: float = field(default_factory=time.time)
    last_activity: float = field(default_factory=time.time)
    empty_since: float | None = None
    lock: threading.RLock = field(default_factory=threading.RLock, repr=False)

    # ---- queries -----------------------------------------------------------

    def player(self, player_id: str) -> Player | None:
        return next((p for p in self.players if p.id == player_id), None)

    def player_by_sid(self, sid: str) -> Player | None:
        return next((p for p in self.players if p.sid == sid), None)

    def connected_players(self) -> list[Player]:
        return [p for p in self.players if p.connected]

    def present_players(self) -> list[Player]:
        """Who a running game should wait for (see ``Player.present``)."""
        return [p for p in self.players if p.present]

    def host(self) -> Player | None:
        return next((p for p in self.players if p.is_host), None)

    def is_empty(self) -> bool:
        # Bots do not count: a room with only bots and no TV is dead weight
        # and should be reaped like any other empty room.
        return not self.tv_sids and not any(
            p.connected and not p.is_bot for p in self.players)

    def to_json(self) -> dict:
        """Exactly the Swift ``Room`` struct. ``contentPack``/``botsAllowed``/
        ``usesContentPack``/``phase`` are additive optionals on the Swift side."""
        from games.native_hub.bots import POLICIES
        from games.native_hub.engines.content_packs import PACK_GAMES
        return {
            "code": self.code,
            "gameID": self.game_id,
            "players": [p.to_json() for p in self.players],
            "state": self.state.value,
            "phase": self.phase,
            "contentPack": self.content_pack,
            "topic": self.topic,
            "options": _options_json(self),
            "tvConnected": bool(self.tv_sids),
            "micPlayerID": self.mic_player_id,
            "botsAllowed": self.game_id in POLICIES,
            "usesContentPack": self.game_id in PACK_GAMES,
            "night": _night_json(self),
            "teams": _teams_json(self),
            # Additive: the host's time limit while a timed game is on (epoch
            # seconds), so every screen can show the same countdown.
            "timeEndsAt": _time_ends_at(self),
            # Additive: what the TV hands back to rebuild this room after the
            # server restarts (games/room_resume.py). Opaque to the apps.
            "resume": _resume_blob(self),
            # Additive: the final ranking, best first, while on results.
            "results": list(self.results) if self.state is RoomState.RESULTS else None,
            # Additive: the after-game "Loved it" / "Skip next time" count.
            "feedback": _feedback_json(self),
        }

    def public_json(self) -> dict:
        """``to_json`` for phones and watching screens: without the resume
        blob, which carries the key that proves a socket is the room's TV."""
        out = self.to_json()
        out["resume"] = None
        return out

    def is_own_tv(self, device_id: str | None = None, key: str | None = None) -> bool:
        """Whether a socket offering this device id or key is the room's TV."""
        if _same(key, self.tv_key):
            return True
        # A solo game seats the TV itself as the player, which shows its id to
        # anyone watching, so from then on only the key counts.
        return _same(device_id, self.tv_id) and self.player(device_id) is None

    # ---- mutations (callers hold self.lock) --------------------------------

    def touch(self) -> None:
        self.last_activity = time.time()
        self.empty_since = None
        if self.teams:
            from games import teams
            teams.sync_members(self)

    def add_player(self, player_id: str, name: str, sid: str) -> Player:
        """Add a phone. The first phone to arrive becomes host."""
        player = Player(
            id=player_id,
            name=name,
            sid=sid,
            is_host=not any(p.is_host for p in self.players),
        )
        if player.is_host and self.preferred_host_id is None:
            self.preferred_host_id = player_id
        self.players.append(player)
        self.touch()
        return player

    def add_bot(self, name: str | None = None) -> Player:
        """Add a bot seat filler. Bots never become host and have no socket."""
        from games.native_hub.bots import BOT_NAMES
        if name is None:
            taken = {p.name for p in self.players}
            name = next((n for n in BOT_NAMES if n not in taken),
                        f"Bot {len(self.players) + 1}")
        player = Player(
            id=f"bot-{uuid.uuid4().hex[:8]}",
            name=name,
            is_host=False,
            is_bot=True,
        )
        self.players.append(player)
        self.touch()
        return player

    def remove_bot(self, player_id: str) -> Player | None:
        """Remove a bot. Refuses to remove human players."""
        player = self.player(player_id)
        if player is None or not player.is_bot:
            return None
        self.players.remove(player)
        self.touch()
        return player

    def remove_player(self, player_id: str) -> Player | None:
        player = self.player(player_id)
        if player is None:
            return None
        self.players.remove(player)
        self.reassign_host()
        self.mark_empty_if_needed()
        if self.teams:
            from games import teams
            teams.sync_members(self)
        return player

    def leave_player(self, player_id: str) -> Player | None:
        """A phone chose to leave. In the lobby the seat goes; once a game is
        on it stays (marked away) so the engine's references, the scores and
        the results still carry the player's name."""
        player = self.player(player_id)
        if player is None:
            return None
        if self.state is RoomState.LOBBY:
            return self.remove_player(player_id)
        player.connected = False
        player.sid = None
        player.disconnected_at = time.time()
        player.left = True
        self.reassign_host()
        self.mark_empty_if_needed()
        return player

    def attach_tv(self, sid: str) -> None:
        self.board_sids.discard(sid)
        self.tv_sids.add(sid)
        self.touch()

    def attach_board(self, sid: str) -> None:
        """A screen that watches but may not control anything. It does not
        keep the room alive, either."""
        self.board_sids.add(sid)

    def detach_sid(self, sid: str) -> str | None:
        """Detach whatever this socket was. Returns a player id (including a
        solo room's synthetic player, whose sid doubles as its own TV's --
        see below), '__tv__' (a TV/spectator board with no matching player),
        or None.

        A solo room's one synthetic player is created with the TV's own sid
        (``handle_create_room``), so that single sid is in *both* ``tv_sids``
        and ``players`` at once. Checking ``tv_sids`` first and returning
        immediately -- the original shape of this method -- meant a solo
        room's TV could never actually detach its player half: the seat, and
        its now-dead sid, stayed in ``players`` forever, ``connected`` still
        ``True``, so ``is_empty()`` (and therefore the reaper's empty-grace
        cleanup) could never see the room as empty. Checking for a matching
        player unconditionally, before deciding what to return, detaches
        both halves of a solo room's combined sid in one call.
        """
        self.board_sids.discard(sid)
        was_tv = sid in self.tv_sids
        if was_tv:
            self.tv_sids.discard(sid)

        player = self.player_by_sid(sid)
        if player is None:
            if was_tv:
                self.mark_empty_if_needed()
                return "__tv__"
            return None

        if self.state is RoomState.LOBBY and was_tv:
            # A solo room's synthetic player has no phone to come back.
            self.players.remove(player)
            self.reassign_host()
        else:
            # Keep the seat so the same device can reclaim it: a phone that
            # switches apps or tabs drops its socket, and coming back must
            # not cost the player their place, name, ready tick or cards.
            player.connected = False
            player.sid = None
            player.disconnected_at = time.time()
            self.reassign_host()

        self.mark_empty_if_needed()
        return player.id

    def set_ready(self, player_id: str, ready: bool = True) -> bool:
        player = self.player(player_id)
        if player is None:
            return False
        player.is_ready = ready
        self.touch()
        return True

    def reassign_host(self) -> None:
        """Ensure exactly one connected human player holds the host flag."""
        pref = self.player(self.preferred_host_id) if self.preferred_host_id else None
        if pref is not None and pref.connected and not pref.is_bot:
            if not pref.is_host:
                for p in self.players:
                    p.is_host = False
                pref.is_host = True
            return
        if any(p.is_host and p.connected and not p.is_bot for p in self.players):
            return
        for p in self.players:
            p.is_host = False
        nxt = next((p for p in self.players if p.connected and not p.is_bot),
                   None)
        if nxt is not None:
            nxt.is_host = True

    def mark_empty_if_needed(self) -> None:
        if self.is_empty():
            if self.empty_since is None:
                self.empty_since = time.time()
        else:
            self.empty_since = None

    def evict_stale_players(self, now: float | None = None) -> list[str]:
        """Drop lobby players whose reconnect grace has expired.

        Only the lobby evicts. Once a game has started every seat stays for
        the life of the room: the engine still refers to the player by id, so
        removing the seat turned their name into "Player", folded their hand
        and shut them out of coming back ("Game already in progress").
        Returns the evicted ids.
        """
        if self.state is not RoomState.LOBBY:
            return []
        now = now or time.time()
        evicted = []
        for p in list(self.players):
            if (not p.connected and p.disconnected_at is not None
                    and now - p.disconnected_at > RECONNECT_GRACE_SECONDS):
                self.players.remove(p)
                evicted.append(p.id)
        if evicted:
            self.reassign_host()
            self.mark_empty_if_needed()
        return evicted


class RoomRegistry:
    """Process-wide room store. Thread-safe."""

    def __init__(self) -> None:
        self._rooms: dict[str, Room] = {}
        self._sid_index: dict[str, str] = {}   # sid -> room code
        self._lock = threading.RLock()

    def new_code(self) -> str:
        with self._lock:
            return generate_room_code(lambda c: c in self._rooms)

    def create(self, game_id: str, *, solo: bool = False) -> Room:
        with self._lock:
            if len(self._rooms) >= MAX_LIVE_ROOMS:
                raise ServerFull
            room = Room(code=self.new_code(), game_id=game_id, solo=solo)
            self._rooms[room.code] = room
            return room

    def create_with_code(self, code: str, game_id: str) -> Room | None:
        """A room under a code chosen by the caller (a TV bringing its room
        back after a server restart), or None when that code is taken."""
        with self._lock:
            if code in self._rooms:
                return None
            if len(self._rooms) >= MAX_LIVE_ROOMS:
                raise ServerFull
            room = Room(code=code, game_id=game_id)
            self._rooms[code] = room
            return room

    def get(self, code: str) -> Room | None:
        with self._lock:
            return self._rooms.get(code)

    def get_by_sid(self, sid: str) -> Room | None:
        with self._lock:
            code = self._sid_index.get(sid)
            return self._rooms.get(code) if code else None

    def bind_sid(self, sid: str, code: str) -> None:
        with self._lock:
            self._sid_index[sid] = code

    def unbind_sid(self, sid: str) -> str | None:
        with self._lock:
            return self._sid_index.pop(sid, None)

    def remove(self, code: str) -> None:
        with self._lock:
            room = self._rooms.pop(code, None)
            if room is not None:
                room.generation += 1   # kill any pump still running for it
            for sid in [s for s, c in self._sid_index.items() if c == code]:
                del self._sid_index[sid]

    def all_rooms(self) -> list[Room]:
        with self._lock:
            return list(self._rooms.values())

    def reapable(self, now: float | None = None) -> list[Room]:
        """Rooms that have been empty past the grace period or exceeded the TTL."""
        now = now or time.time()
        with self._lock:
            return [
                r for r in self._rooms.values()
                if (r.empty_since is not None
                    and now - r.empty_since > EMPTY_GRACE_SECONDS)
                or now - r.created_at > ROOM_TTL_SECONDS
            ]

    def clear(self) -> None:
        """Test helper."""
        with self._lock:
            self._rooms.clear()
            self._sid_index.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._rooms)


# Module-level singleton used by the hub.
rooms = RoomRegistry()

