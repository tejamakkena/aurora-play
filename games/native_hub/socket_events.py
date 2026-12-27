"""The seven Socket.IO handlers the native apps talk to.

All of them live on the ``/native`` namespace. python-socketio keys handlers by
``(namespace, event)``, so these cannot collide with the five browser games that
each register ``create_room``/``join_room``/``start_game``/``leave_room`` on the
default namespace.

``flask_socketio.join_room`` is imported under an alias because this module
defines a handler function named ``join_room``; without the alias the handler
would shadow the helper it needs to call.
"""

import logging
import threading
import time

from flask import request
from flask_socketio import join_room as socket_join_room
from flask_socketio import leave_room as socket_leave_room

from games.native_hub import NAMESPACE
from games.native_hub.bots import POLICIES as BOT_POLICIES
from games.native_hub.broadcast import (
    Broadcaster, broadcast_state, coalesces_actions, finish_game, push_error, push_frames,
    push_private, push_room, start_pump, start_reaper,
)
from games.native_hub.registry import engine_for
from games.native_hub.rules import rules_for
from utils import flood
from utils import validators as v
from utils.client_input import whole
from utils.client_ip import client_ip
from utils.player_manager import sanitize_name
from utils.room_manager import RECONNECT_GRACE_SECONDS, RoomState, ServerFull, rooms

logger = logging.getLogger(__name__)

# Flask-Limiter does not see Socket.IO events, so game_action is throttled here.
ACTION_BURST = 30
ACTION_WINDOW_SECONDS = 2.0

_action_buckets: dict[str, list[float]] = {}
_bucket_lock = threading.Lock()


def _rate_limited(sid: str) -> bool:
    now = time.time()
    with _bucket_lock:
        hits = [t for t in _action_buckets.get(sid, []) if now - t < ACTION_WINDOW_SECONDS]
        if len(hits) >= ACTION_BURST:
            _action_buckets[sid] = hits
            return True
        hits.append(now)
        _action_buckets[sid] = hits
    return False


#: Opening rooms is far rarer than playing: a TV flicking through the game list
#: makes a handful a minute, a script trying to fill the server's memory makes
#: thousands.
ROOM_BURST = 12
ROOM_WINDOW_SECONDS = 60.0
_room_buckets: dict[str, list[float]] = {}


def _too_many_rooms(sid: str) -> bool:
    """Counts one more room for this socket, and for its address: a script can
    open a new socket for every room."""
    now = time.time()
    with _bucket_lock:
        hits = [t for t in _room_buckets.get(sid, []) if now - t < ROOM_WINDOW_SECONDS]
        if len(hits) >= ROOM_BURST:
            _room_buckets[sid] = hits
            return True
        hits.append(now)
        _room_buckets[sid] = hits
    return not flood.room_opens.hit(client_ip())


def _confidence(raw) -> float:
    try:
        value = float(raw or 0)
    except (TypeError, ValueError, OverflowError):
        return 0.0
    return min(1.0, max(0.0, value)) if value == value else 0.0


def _seat_key(data) -> str | None:
    """The phone's own secret (utils.room_manager.Player.seat_key), or None."""
    raw = data.get("seatKey")
    return raw[:64] if isinstance(raw, str) and len(raw) >= 16 else None


def _owns_seat(player, sid: str, key: str | None) -> bool:
    """May this socket speak for this seat? Its own socket always may. A
    phone on a new socket (it was just reconnecting) proves itself with the
    key it joined with; a seat from an older app has none, and then only a
    seat nobody is holding can be claimed."""
    if player.sid == sid:
        return True
    if player.seat_key:
        return key == player.seat_key
    return not player.connected


# A phone's player id is a UUID kept in UserDefaults, and UserDefaults rides
# along in an iCloud/iTunes backup. Two phones set up from the same backup
# therefore send the *same* player id, and the old join path read that as
# "this device is reclaiming its seat": both phones ended up driving one
# seat, with one colour, one turn and one score. Four in a Row showed it most
# plainly -- every disc came out the same colour however many people were
# playing -- but it broke every turn-based game the same way.
#
# So a seat is only handed back when nobody is holding it. ``_seat_for``
# returns the seat id this socket should own: the shared id itself when it
# is free or already this socket's, otherwise a seat of its own.
MAX_SEATS_PER_DEVICE = 8


def _seat_for(room, player_id: str, sid: str, client_id: str | None = None,
              key: str | None = None) -> str | None:
    """The seat id this socket owns. None when the id is exhausted.

    The first phone keeps the plain device id, so a normal reconnect (and
    every room, game and profile record keyed on that id) is untouched. A
    second live phone sharing the id gets ``<id>-2``, a third ``<id>-3``.
    The suffixed seat is just as reclaimable as the plain one: the same
    phone reconnecting lands back on the first seat that is free, which is
    its own, because the other phone still holds the one in front of it.

    A phone that was backgrounded (or a tab that was frozen) comes back on a
    new socket while the server still believes the old one is alive -- it only
    notices after the ping timeout. That is the SAME phone, not a second one,
    and giving it ``<id>-2`` would leave a ghost on the old seat and a
    stranger on the new one (or "game already in progress" mid-game). The
    client's launch id tells the two apart: same launch id, same phone.

    A seat taken with a ``seatKey`` only ever goes back to a phone that sends
    the same one, dropped or not: player ids are public, keys are not.
    """
    for index in range(1, MAX_SEATS_PER_DEVICE + 1):
        seat = player_id if index == 1 else f"{player_id}-{index}"
        held = room.player(seat)
        if held is None or held.sid == sid:
            return seat
        if held.seat_key and held.seat_key != key:
            continue
        if not held.connected:
            return seat
        if client_id and held.client_id == client_id:
            return seat
        if key and held.seat_key == key and not seat.startswith("web-"):
            # The app was killed and reopened before the server noticed the
            # old connection die. (Two tabs of one browser do share a key, so
            # a browser goes by its per-tab client id alone.)
            return seat
    return None


def _valid_pack(raw) -> str:
    """Sanitize the client-supplied content-pack id. Unknown -> 'en'."""
    pack = str(raw or "en").strip().lower()[:8]
    try:
        from games.native_hub.engines.content_packs import PACKS
        allowed = set(PACKS)
    except Exception:
        allowed = {"en", "te", "hi"}
    return pack if pack in allowed else "en"


def _valid_seed_questions(raw) -> list:
    """Sanitize client-supplied seed questions from create_room.

    The iOS client fetches questions itself (GET /api/travel/questions,
    falling back to legacy POST /trivia/generate) and injects them here.
    Every item must pass the same validation as live generations
    (exactly 4 options, one correct answer, TTS-clean, no emoji);
    invalid items are dropped, and the list is capped.
    """
    from games import topic_gen
    if not isinstance(raw, list):
        return []
    valid = []
    for item in raw[:50]:
        if not isinstance(item, dict):
            continue
        correct = item.get("correct_answer")
        if correct is None:
            correct = item.get("correctAnswer")  # legacy camelCase tolerated
        q = {
            "question": str(item.get("question", "")).strip(),
            "options": [str(o).strip() for o in (item.get("options") or [])],
            "correct_answer": correct,
        }
        ok, _ = topic_gen.validate_question(q)
        if ok:
            valid.append(q)
    return valid


def _engine_leave(room, player) -> None:
    """Tell a running engine that this player is gone, once (lock held)."""
    if (player is None or player.engine_gone or room.engine is None
            or room.state is not RoomState.PLAYING or room.phase != "play"):
        return
    player.engine_gone = True
    try:
        room.engine.on_player_leave(player.id)
    except Exception:
        logger.exception("on_player_leave failed room=%s", room.code)


def _engine_join(room, player) -> None:
    """Tell a running engine that this player is (back) at the table."""
    if (room.engine is None or room.state is not RoomState.PLAYING
            or room.phase != "play"):
        return
    player.engine_gone = False
    try:
        room.engine.on_player_join(player)
    except Exception:
        logger.exception("on_player_join failed room=%s", room.code)


def _leave_other_room(socketio, sid: str, code: str | None = None) -> None:
    """One socket sits in one room. Opening or joining another one gives up the
    first: it used to keep a board or a player that was never coming back,
    and so was never cleaned up."""
    room = rooms.get_by_sid(sid)
    if room is None or room.code == code:
        return
    with room.lock:
        player = room.player_by_sid(sid)
        if player is not None:
            room.leave_player(player.id)
            _engine_leave(room, player)
        was_tv = sid in room.tv_sids         # a guest looking in may not close it
        room.detach_sid(sid)
        unused = was_tv and room.is_empty() and not any(not p.is_bot for p in room.players)
    socket_leave_room(room.code, namespace=NAMESPACE)
    rooms.unbind_sid(sid)
    if unused:
        rooms.remove(room.code)          # nobody ever joined it: nothing to come back to
    else:
        push_room(socketio, room)


def register_native_events(socketio):
    """Attach every ``/native`` handler and start the room reaper."""

    def _find_room(sid, code):
        """The room for a code someone typed, or None after telling them. An
        address that keeps getting codes wrong is told to wait."""
        ip = client_ip()
        if flood.bad_codes.blocked(ip):
            push_error(socketio, sid, "Too many wrong room codes", "TOO_MANY_TRIES")
            return None
        room = rooms.get(code)
        if room is None:
            # Only a new code is a guess. After a restart every phone in the
            # house keeps asking for the same room until the TV brings it back.
            if flood.tried_codes.hit(f"{ip} {code}"):
                flood.bad_codes.hit(ip)
            push_error(socketio, sid, "Room not found", "ROOM_NOT_FOUND")
        return room

    # ---- create_room ---------------------------------------------------
    # Sent only by the TV. Note it replies with room_updated, not room_joined:
    # room_updated is the TV's only listener and drives all its screen changes.
    @socketio.on("create_room", namespace=NAMESPACE)
    def handle_create_room(data):
        data = v.as_dict(data)
        sid = request.sid
        if _rate_limited(sid):
            return

        gid = v.game_id(data.get("gameID"))
        if gid is None:
            push_error(socketio, sid, "Unknown game", "INVALID_GAME")
            return
        if _too_many_rooms(sid):
            push_error(socketio, sid, "Too many rooms at once", "SLOW_DOWN")
            return

        solo = bool(data.get("solo"))
        try:
            room = rooms.create(gid, solo=solo)
        except ServerFull:
            logger.warning("room limit reached")
            push_error(socketio, sid, "Too many rooms at once", "SLOW_DOWN")
            return
        room.content_pack = _valid_pack(data.get("contentPack"))
        # Travel Mode: the client may send a free-text topic and/or
        # pre-fetched questions; both are honored, both are sanitized.
        room.topic = str(data.get("topic", "") or "").strip()[:80]
        room.seed_questions = _valid_seed_questions(data.get("seedQuestions"))
        _leave_other_room(socketio, sid, room.code)
        socket_join_room(room.code, namespace=NAMESPACE)
        rooms.bind_sid(sid, room.code)

        with room.lock:
            room.attach_tv(sid)
            host_id = v.player_id(data.get("hostID"))
            room.tv_id = host_id
            if solo and host_id:
                # Not added to room.players yet -- reported directly that
                # solo games (e.g. Atlas, which needs phones to play) had no
                # way to bring in a phone at all, because this player used to
                # be created immediately and the room auto-started before a
                # phone could ever join it. Held here instead, and only
                # materialized in handle_start_game -- and only if nobody
                # real has joined by then -- so the lobby (with its real
                # room code) stays genuinely open for a phone to join
                # normally in the meantime.
                room.pending_host_id = host_id
                room.pending_host_name = sanitize_name(data.get("hostName"), "Player 1")

        socketio.emit("room_joined",
                      {"room": room.to_json(), "playerID": host_id or ""},
                      to=sid, namespace=NAMESPACE)
        push_room(socketio, room)
        logger.info("room %s created game=%s solo=%s", room.code, gid, solo)

    # ---- restore_room --------------------------------------------------
    # The TV's way back after the server restarted (games/room_resume.py):
    # if the room still exists this is an ordinary TV rejoin; if it is gone,
    # it is made again under the same code from the blob the TV kept.
    @socketio.on("restore_room", namespace=NAMESPACE)
    def handle_restore_room(data):
        from games import room_resume
        data = v.as_dict(data)
        sid = request.sid
        if _rate_limited(sid):
            return
        code = v.room_code(data.get("roomCode"))
        if code is None:
            push_error(socketio, sid, "Invalid room code", "INVALID_CODE")
            return
        room = rooms.get(code)
        saved = room_resume.parse(data.get("resume"))
        gid = v.game_id((saved or {}).get("game"))
        restored = False
        knows_room = gid is not None if room is None else room.is_own_tv(key=room_resume.tv_key(saved))
        if not knows_room and _find_room(sid, code) is None:
            return                                 # just a code: counted like one typed in
        if room is None:
            if _too_many_rooms(sid):
                push_error(socketio, sid, "Too many rooms at once", "SLOW_DOWN")
                return
            try:
                room = rooms.create_with_code(code, gid)
            except ServerFull:
                logger.warning("room limit reached")
                push_error(socketio, sid, "Too many rooms at once", "SLOW_DOWN")
                return
            if room is None:                       # someone took the code meanwhile
                room = rooms.get(code)
            else:
                with room.lock:
                    try:
                        room_resume.restore(room, saved)
                    except Exception:
                        logger.exception("room restore failed code=%s", code)
                restored = True
        if room is None:
            push_error(socketio, sid, "Room not found", "ROOM_NOT_FOUND")
            return
        _leave_other_room(socketio, sid, code)
        socket_join_room(code, namespace=NAMESPACE)
        rooms.bind_sid(sid, code)
        with room.lock:
            # Whoever makes the room again is its TV. A room that is still
            # here belongs to the TV that can show its key.
            own_tv = restored or room.is_own_tv(key=room_resume.tv_key(saved))
            if own_tv:
                room.attach_tv(sid)
            else:
                room.attach_board(sid)
        socketio.emit("room_joined", {"room": room.to_json() if own_tv else room.public_json(),
                                      "playerID": "", "restored": restored},
                      to=sid, namespace=NAMESPACE)
        push_room(socketio, room)
        if restored:
            logger.info("room %s restored after a restart game=%s", code, room.game_id)

    # ---- join_room -----------------------------------------------------
    @socketio.on("join_room", namespace=NAMESPACE)
    def handle_join_room(data):
        data = v.as_dict(data)
        sid = request.sid
        if _rate_limited(sid):
            return

        code = v.room_code(data.get("roomCode"))
        if code is None:
            push_error(socketio, sid, "Invalid room code", "INVALID_CODE")
            return

        room = _find_room(sid, code)
        if room is None:
            return

        # The room's TV coming back, or an extra screen. Only the TV that
        # opened the room may control it; saying "isTV" is not enough, since
        # every guest has the code. Anyone else just gets to watch.
        if bool(data.get("isTV")):
            _leave_other_room(socketio, sid, code)
            socket_join_room(code, namespace=NAMESPACE)
            rooms.bind_sid(sid, code)
            with room.lock:
                own_tv = sid in room.tv_sids or room.is_own_tv(v.player_id(data.get("playerID")))
                if own_tv:
                    room.attach_tv(sid)
                else:
                    room.attach_board(sid)
            socketio.emit("room_joined",
                          {"room": room.to_json() if own_tv else room.public_json(), "playerID": ""},
                          to=sid, namespace=NAMESPACE)
            push_room(socketio, room)
            if room.state is RoomState.PLAYING and room.phase == "rules":
                # A board rejoining mid-rules missed game_started; re-arm
                # its interstitial the same way a late phone gets it below.
                socketio.emit("game_started",
                              {"roomCode": code, "gameID": room.game_id,
                               "rules": rules_for(room.game_id)},
                              to=sid, namespace=NAMESPACE)
            return

        pid = v.player_id(data.get("playerID"))
        if pid is None:
            push_error(socketio, sid, "Invalid player", "INVALID_PLAYER")
            return

        engine_cls = engine_for(room.game_id)
        resumed = False
        # A Game Center id is only kept when the phone's sign-in token proves
        # it (games/gc_auth.py): otherwise anyone could join as someone
        # else's player and play into their house leaderboard record.
        gc_id = v.gc_id(data.get("gcID"))
        if gc_id:
            from games import gc_auth
            token_player = gc_auth.player_from_token(str(data.get("gcToken") or "")[:1024] or None)
            if token_player != gc_id:
                gc_id = None

        with room.lock:
            # One seat per phone, even when two phones share a player id
            # (see _seat_for). The seat id replaces `pid` from here on: it
            # is what the room, the engine and this phone all key on, and
            # it is echoed back in room_joined so the phone adopts it.
            client_id = str(data.get("clientID") or "")[:64] or None
            key = _seat_key(data)
            seat = _seat_for(room, pid, sid, client_id, key)
            if seat is None:
                push_error(socketio, sid, "Too many phones on this device id",
                           "DEVICE_SEATS_EXHAUSTED")
                return
            pid = seat
            existing = room.player(pid)
            if existing is not None:
                # Same phone reclaiming its seat after a drop.
                existing.sid = sid
                existing.connected = True
                existing.disconnected_at = None
                existing.left = False
                if client_id:
                    existing.client_id = client_id
                if key:
                    existing.seat_key = key
                if gc_id:
                    existing.gc_id = gc_id
                room.reassign_host()
                room.touch()
                _engine_join(room, existing)
                resumed = True
            else:
                playing = room.state is RoomState.PLAYING
                walk_in = (playing and room.phase == "play" and room.engine is not None
                           and room.engine.late_join)
                if room.state is not RoomState.LOBBY and not (
                        playing and room.phase == "rules") and not walk_in:
                    # The rules gate is still open: a late joiner lands on
                    # the rules interstitial rather than the lobby, and is
                    # seated in time for the engine start the host's Begin
                    # triggers. Past the gate only the games that can take a
                    # friend who turns up late (engine.late_join) stay open.
                    push_error(socketio, sid, "Game already in progress",
                               "GAME_IN_PROGRESS")
                    return
                # TVLobbyView does ForEach(players.count..<maxPlayers), which
                # traps if the server ever reports more players than the cap.
                if len(room.players) >= engine_cls.max_players:
                    push_error(socketio, sid, "Room is full", "ROOM_FULL")
                    return
                added = room.add_player(pid, sanitize_name(data.get("playerName")), sid)
                added.client_id = client_id
                added.seat_key = key
                added.gc_id = gc_id
                if walk_in:
                    _engine_join(room, added)
                    resumed = True

        _leave_other_room(socketio, sid, code)
        socket_join_room(code, namespace=NAMESPACE)
        rooms.bind_sid(sid, code)

        socketio.emit("room_joined", {"room": room.public_json(), "playerID": pid},
                      to=sid, namespace=NAMESPACE)
        push_room(socketio, room)

        if room.state is RoomState.PLAYING and room.phase == "rules":
            # The joiner missed the start-of-game broadcast, so re-send the
            # rules payload to this socket only: it arms the interstitial on
            # the TV and on the phone (a second board rejoining mid-rules
            # gets it here too).
            socketio.emit("game_started",
                          {"roomCode": code, "gameID": room.game_id,
                           "rules": rules_for(room.game_id)},
                          to=sid, namespace=NAMESPACE)

        if (resumed and room.state is RoomState.PLAYING
                and room.phase == "play" and room.engine is not None):
            # Get this phone back onto the game screen immediately rather than
            # making it wait up to a second for the next pump cycle.
            with room.lock:
                payload = {"roomCode": code, "playerID": pid,
                           "privateData": room.engine.private_state(pid)}
            socketio.emit("private_state", payload, to=sid, namespace=NAMESPACE)

    # ---- add_bot / remove_bot --------------------------------------------
    # The host (or the TV) can fill empty seats with bots while still in the
    # lobby, so a group of three can play an eight-player party game.
    @socketio.on("add_bot", namespace=NAMESPACE)
    def handle_add_bot(data):
        data = v.as_dict(data)
        sid = request.sid
        if _rate_limited(sid):
            return
        code = v.room_code(data.get("roomCode"))
        room = rooms.get(code) if code else None
        if room is None:
            return
        with room.lock:
            if sid not in room.tv_sids:
                actor = room.player_by_sid(sid)
                if actor is None or not actor.is_host:
                    push_error(socketio, sid, "Only the host can add bots",
                               "NOT_HOST")
                    return
            if room.state is not RoomState.LOBBY:
                push_error(socketio, sid, "Bots can only join the lobby",
                           "GAME_IN_PROGRESS")
                return
            if room.game_id not in BOT_POLICIES:
                # A bot with no policy never acts: it would stall a turn-based
                # game on its turn and make every round wait out the clock.
                push_error(socketio, sid, "Bots can't play this game yet",
                           "BOTS_UNSUPPORTED")
                return
            if len(room.players) >= engine_for(room.game_id).max_players:
                push_error(socketio, sid, "Room is full", "ROOM_FULL")
                return
            bot = room.add_bot()
        push_room(socketio, room)
        logger.info("room %s bot %s added", code, bot.id)

    @socketio.on("remove_bot", namespace=NAMESPACE)
    def handle_remove_bot(data):
        data = v.as_dict(data)
        sid = request.sid
        if _rate_limited(sid):
            return
        code = v.room_code(data.get("roomCode"))
        bot_id = v.player_id(data.get("botID"))
        room = rooms.get(code) if code else None
        if room is None or bot_id is None:
            return
        with room.lock:
            if sid not in room.tv_sids:
                actor = room.player_by_sid(sid)
                if actor is None or not actor.is_host:
                    push_error(socketio, sid, "Only the host can remove bots",
                               "NOT_HOST")
                    return
            if room.state is RoomState.PLAYING:
                # The bot's seat holds its score and the engine's references:
                # deleting it mid-game drops it from the results.
                push_error(socketio, sid, "Bots can only be removed between games",
                           "GAME_IN_PROGRESS")
                return
            if room.remove_bot(bot_id) is None:
                return
        push_room(socketio, room)
        logger.info("room %s bot %s removed", code, bot_id)

    # ---- set_content_pack ----------------------------------------------
    # The TV (or the host's phone) picks the question language in the lobby.
    @socketio.on("set_content_pack", namespace=NAMESPACE)
    def handle_set_content_pack(data):
        data = v.as_dict(data)
        sid = request.sid
        if _rate_limited(sid):
            return
        code = v.room_code(data.get("roomCode"))
        room = rooms.get(code) if code else None
        if room is None:
            return
        with room.lock:
            if sid not in room.tv_sids:
                actor = room.player_by_sid(sid)
                if actor is None or not actor.is_host:
                    push_error(socketio, sid, "Only the host can change the language",
                               "NOT_HOST")
                    return
            if room.state is RoomState.PLAYING:
                return
            room.content_pack = _valid_pack(data.get("contentPack"))
            room.touch()
        push_room(socketio, room)

    # ---- set_topic ----------------------------------------------------
    # Travel Mode: the passenger types a free-text topic in the lobby and the
    # server generates fresh questions on it (see games/topic_gen.py).
    @socketio.on("set_topic", namespace=NAMESPACE)
    def handle_set_topic(data):
        data = v.as_dict(data)
        sid = request.sid
        if _rate_limited(sid):
            return
        code = v.room_code(data.get("roomCode"))
        room = rooms.get(code) if code else None
        if room is None:
            return
        with room.lock:
            if sid not in room.tv_sids:
                actor = room.player_by_sid(sid)
                if actor is None or not actor.is_host:
                    push_error(socketio, sid, "Only the host can set the topic",
                               "NOT_HOST")
                    return
            if room.state is RoomState.PLAYING:
                return
            topic = str(data.get("topic", "")).strip()[:80]
            room.topic = topic
            room.touch()
        push_room(socketio, room)

    # ---- set_option -----------------------------------------------------
    # Per-game lobby picks (Poker: hands, chips, re-buys). TV or host phone.
    @socketio.on("set_option", namespace=NAMESPACE)
    def handle_set_option(data):
        data = v.as_dict(data)
        sid = request.sid
        if _rate_limited(sid):
            return
        code = v.room_code(data.get("roomCode"))
        room = rooms.get(code) if code else None
        if room is None:
            return
        from games.native_hub import options
        key, value = data.get("key"), data.get("value")
        with room.lock:
            if not _lobby_controller(room, sid, "change the game options"):
                return
            if room.state is RoomState.PLAYING:
                return
            if not options.valid(room.game_id, key, value):
                push_error(socketio, sid, "That option is not available", "INVALID_OPTION")
                return
            room.options[key] = value
            room.touch()
        push_room(socketio, room)

    def _lobby_controller(room, sid, what: str) -> bool:
        """TV board or host phone may change lobby settings (callers hold
        room.lock). Pushes a NOT_HOST error otherwise."""
        if sid in room.tv_sids:
            return True
        actor = room.player_by_sid(sid)
        if actor is None or not actor.is_host:
            push_error(socketio, sid, f"Only the host can {what}", "NOT_HOST")
            return False
        return True

    # ---- set_custom_questions -------------------------------------------
    # "Make your own quiz": the host phone sends questions it wrote or had
    # the AI write (POST /api/decks/generate kind=quiz); Trivia then plays
    # them first (room.seed_questions, the same path create_room's
    # seedQuestions uses). An empty list clears them.
    @socketio.on("set_custom_questions", namespace=NAMESPACE)
    def handle_set_custom_questions(data):
        data = v.as_dict(data)
        sid = request.sid
        if _rate_limited(sid):
            return
        code = v.room_code(data.get("roomCode"))
        room = rooms.get(code) if code else None
        if room is None:
            return
        with room.lock:
            if not _lobby_controller(room, sid, "set the questions"):
                return
            if room.state is RoomState.PLAYING:
                return
            room.seed_questions = _valid_seed_questions(data.get("questions"))
            room.touch()
        push_room(socketio, room)

    # ---- Game Night ------------------------------------------------------
    # start_night: a playlist (given, or built by the smart picker for the
    # players in the room) with one running scoreboard (games/game_night.py).
    # next_game: after a game's results, move the room to the next game's
    # lobby. end_night: stop early. The night rides along in room_updated.
    @socketio.on("start_night", namespace=NAMESPACE)
    def handle_start_night(data):
        from games import game_night
        from games.native_hub.registry import ENGINES
        data = v.as_dict(data)
        sid = request.sid
        if _rate_limited(sid):
            return
        code = v.room_code(data.get("roomCode"))
        room = rooms.get(code) if code else None
        if room is None:
            return
        with room.lock:
            if not _lobby_controller(room, sid, "start a Game Night"):
                return
            if room.state is RoomState.PLAYING:
                return
            raw = data.get("playlist")
            playlist = [g for g in raw if isinstance(g, str) and g in ENGINES][:10] \
                if isinstance(raw, list) else []
            party = data.get("party")
            if not playlist:
                playlist = game_night.build_playlist(
                    max(1, len(room.connected_players())), bool(data.get("kids")),
                    whole(data.get("minutes") or 45, 45, 10, 180), party=isinstance(party, dict))
            if not playlist:
                push_error(socketio, sid, "No games fit this group", "NO_GAMES")
                return
            game_night.start(room, playlist, kids=bool(data.get("kids")),
                             party=party if isinstance(party, dict) else None,
                             settings=data.get("settings"), points=data.get("points"))
            room.state = RoomState.LOBBY
            room.engine = None
            room.phase = "play"
            room.touch()
        push_room(socketio, room)

    @socketio.on("next_game", namespace=NAMESPACE)
    def handle_next_game(data):
        from games import game_night, profiles
        data = v.as_dict(data)
        sid = request.sid
        if _rate_limited(sid):
            return
        code = v.room_code(data.get("roomCode"))
        room = rooms.get(code) if code else None
        if room is None:
            return
        finished = None
        with room.lock:
            if not _lobby_controller(room, sid, "move to the next game"):
                return
            if room.state is RoomState.PLAYING or not getattr(room, "night", None):
                return
            # "Play it again": the same game once more, as the next one.
            if data.get("replay") and not game_night.replay(room):
                push_error(socketio, sid, "This night is full", "NIGHT_FULL")
                return
            if game_night.advance(room) is None:
                finished = game_night.standings(room)
            else:
                room.state = RoomState.LOBBY
                room.engine = None
                room.phase = "play"
                for p in room.players:
                    p.is_ready = False
            room.touch()
        if finished is not None:
            try:
                profiles.record_night(finished)
            except Exception:
                logger.exception("night profile record failed room=%s", code)
        push_room(socketio, room)

    @socketio.on("begin_party", namespace=NAMESPACE)
    def handle_begin_party(data):
        from games import game_night
        data = v.as_dict(data)
        sid = request.sid
        if _rate_limited(sid):
            return
        code = v.room_code(data.get("roomCode"))
        room = rooms.get(code) if code else None
        if room is None:
            return
        with room.lock:
            if not _lobby_controller(room, sid, "begin the party"):
                return
            if not game_night.begin_party(room):
                return
            room.touch()
        push_room(socketio, room)

    @socketio.on("restore_seen", namespace=NAMESPACE)
    def handle_restore_seen(data):
        """The TV gives back what its family has already seen ({kind: [hash]}),
        so a free server whose disk was wiped does not repeat itself."""
        from games import content_service
        data = v.as_dict(data)
        sid = request.sid
        if _rate_limited(sid):
            return
        code = v.room_code(data.get("roomCode"))
        room = rooms.get(code) if code else None
        if room is None:
            return
        with room.lock:
            if sid not in room.tv_sids:
                return
            content_service.restore_seen(room, data.get("seen"))

    @socketio.on("cheer", namespace=NAMESPACE)
    def handle_cheer(data):
        """The host (or the TV) asks the TV to cheer for the guest of honour."""
        from games import show_host
        data = v.as_dict(data)
        sid = request.sid
        if _rate_limited(sid):
            return
        code = v.room_code(data.get("roomCode"))
        room = rooms.get(code) if code else None
        if room is None:
            return
        with room.lock:
            if not _lobby_controller(room, sid, "start a cheer"):
                return
            if not show_host.shout(room):
                return
            room.touch()
        push_room(socketio, room)

    @socketio.on("game_feedback", namespace=NAMESPACE)
    def handle_game_feedback(data):
        """A phone taps "Loved it" or "Skip next time" on the results screen."""
        from games import feedback
        data = v.as_dict(data)
        sid = request.sid
        if _rate_limited(sid):
            return
        code = v.room_code(data.get("roomCode"))
        pid = v.player_id(data.get("playerID"))
        verdict = data.get("verdict")
        room = rooms.get(code) if code else None
        if room is None or pid is None or not isinstance(verdict, str):
            return
        with room.lock:
            if room.state is not RoomState.RESULTS:
                return
            actor = room.player(pid)
            if actor is None or actor.sid != sid:
                return
            if not feedback.record(room, pid, verdict):
                return
            room.touch()
        push_room(socketio, room)

    @socketio.on("end_night", namespace=NAMESPACE)
    def handle_end_night(data):
        data = v.as_dict(data)
        sid = request.sid
        if _rate_limited(sid):
            return
        code = v.room_code(data.get("roomCode"))
        room = rooms.get(code) if code else None
        if room is None:
            return
        with room.lock:
            if not _lobby_controller(room, sid, "end the Game Night"):
                return
            night = room.night or {}
            if night.get("kidsTopic") and room.topic == night.get("kidsTopic"):
                room.topic = ""        # drop the Kids mode learning topic
            room.night = None
            room.touch()
        push_room(socketio, room)

    # ---- Teams mode ------------------------------------------------------
    # set_teams {roomCode, count?, teams?: [[playerID]], names?: [str]}:
    # auto-split into 2-4 teams (or use the lists given). move_to_team
    # {roomCode, playerID, teamID}: the host/TV moves anyone; a phone may
    # move itself. clear_teams: back to everyone-for-themselves.
    # Team points are awarded in broadcast.finish_game (games/teams.py).
    @socketio.on("set_teams", namespace=NAMESPACE)
    def handle_set_teams(data):
        from games import teams
        data = v.as_dict(data)
        sid = request.sid
        if _rate_limited(sid):
            return
        code = v.room_code(data.get("roomCode"))
        room = rooms.get(code) if code else None
        if room is None:
            return
        with room.lock:
            if not _lobby_controller(room, sid, "set up teams"):
                return
            if room.state is RoomState.PLAYING:
                return
            teams.set_teams(room, whole(data.get("count") or 2, 2), data.get("teams"), data.get("names"))
            room.touch()
        push_room(socketio, room)

    @socketio.on("move_to_team", namespace=NAMESPACE)
    def handle_move_to_team(data):
        from games import teams
        data = v.as_dict(data)
        sid = request.sid
        if _rate_limited(sid):
            return
        code = v.room_code(data.get("roomCode"))
        room = rooms.get(code) if code else None
        pid = v.player_id(data.get("playerID"))
        team_id = data.get("teamID")
        if room is None or pid is None or not isinstance(team_id, str):
            return
        with room.lock:
            if room.state is RoomState.PLAYING:
                return
            actor = room.player_by_sid(sid)
            self_move = actor is not None and actor.id == pid
            if not self_move and not _lobby_controller(room, sid, "move players"):
                return
            if not teams.move(room, pid, team_id):
                return
            room.touch()
        push_room(socketio, room)

    @socketio.on("clear_teams", namespace=NAMESPACE)
    def handle_clear_teams(data):
        from games import teams
        data = v.as_dict(data)
        sid = request.sid
        if _rate_limited(sid):
            return
        code = v.room_code(data.get("roomCode"))
        room = rooms.get(code) if code else None
        if room is None:
            return
        with room.lock:
            if not _lobby_controller(room, sid, "clear the teams"):
                return
            if room.state is RoomState.PLAYING:
                return
            teams.clear(room)
            room.touch()
        push_room(socketio, room)

    # ---- player_ready --------------------------------------------------
    @socketio.on("player_ready", namespace=NAMESPACE)
    def handle_player_ready(data):
        data = v.as_dict(data)
        sid = request.sid
        if _rate_limited(sid):
            return
        code = v.room_code(data.get("roomCode"))
        pid = v.player_id(data.get("playerID"))
        room = rooms.get(code) if code else None
        if room is None or pid is None:
            return
        with room.lock:
            player = room.player(pid)
            if player is None or player.sid != sid:
                return                                  # only your own ready tick
            room.set_ready(pid, bool(data.get("ready", True)))
        push_room(socketio, room)

    # ---- start_game ----------------------------------------------------
    # The TV sends only roomCode (no playerID), so authorization is by socket:
    # either a board socket for this room, or the host's phone.
    @socketio.on("start_game", namespace=NAMESPACE)
    def handle_start_game(data):
        data = v.as_dict(data)
        sid = request.sid
        if _rate_limited(sid):
            return
        code = v.room_code(data.get("roomCode"))
        room = rooms.get(code) if code else None
        if room is None:
            push_error(socketio, sid, "Room not found", "ROOM_NOT_FOUND")
            return

        with room.lock:
            if room.state is RoomState.PLAYING:
                return                                  # idempotent
            is_tv = sid in room.tv_sids
            actor = room.player_by_sid(sid)
            if not is_tv and (actor is None or not actor.is_host):
                push_error(socketio, sid, "Only the host can start", "NOT_HOST")
                return

            # The solo placeholder is only materialized here, at the moment
            # the game is actually starting -- and only if nobody real
            # joined the lobby in the meantime (see handle_create_room). A
            # phone that did join takes its place entirely; the placeholder
            # is never created in that case. start_game for a solo room is
            # only ever sent by the TV itself (TVRootViewModel; the phone's
            # own lobby screen has no start action), so `sid` here is
            # reliably the TV's own -- exactly what the placeholder needs so
            # the TV can act on its behalf via game_action's tv_sids bypass.
            if room.solo and not room.players and room.pending_host_id:
                room.add_player(room.pending_host_id, room.pending_host_name, sid)
                room.pending_host_id = None

            engine_cls = engine_for(room.game_id)
            minimum = 1 if room.solo else engine_cls.min_players
            players = room.connected_players()
            if len(players) < minimum:
                push_error(socketio, sid,
                           f"Need at least {minimum} players", "NOT_ENOUGH_PLAYERS")
                return

            # This same handler is what "Play Again" now calls on a room
            # sitting in RESULTS (see TVRootViewModel.playAgain) -- the room
            # and its player list never actually go away when a round ends
            # (finish_game only changes room.state), so starting again here
            # reuses the same Player objects a fresh LOBBY start would have
            # used for the first time. Resetting score before every start,
            # not just a detected rematch, keeps this one code path correct
            # for both: a brand-new game's players are already at zero, so
            # this is a no-op there, and a rematch's players actually get
            # the clean slate "Play Again" implies instead of carrying last
            # round's total into the new one.
            for p in room.players:
                p.score = 0
                p.engine_gone = False

            room.engine = engine_cls(room, Broadcaster(socketio, room))
            room.state = RoomState.PLAYING
            # The host-gated rules phase: the engine exists but is NOT
            # started here, so no clocks run and nothing is dealt while the
            # rules interstitial is up. begin_game (below) performs the
            # actual engine.start() once the host taps Begin.
            room.phase = "rules"
            room.generation += 1
            room.touch()

        # The rules interstitial (TV + phone) is driven by this one event: the
        # backend is the single source of truth for how-to-play text, so it
        # rides along on the broadcast both clients already receive. The
        # engine itself stays gated until begin_game lifts it.
        socketio.emit("game_started",
                      {"roomCode": code, "gameID": room.game_id,
                       "rules": rules_for(room.game_id)},
                      to=code, namespace=NAMESPACE)
        push_room(socketio, room)
        logger.info("room %s started game=%s (awaiting begin)", code, room.game_id)

    # ---- begin_game ----------------------------------------------------
    # Lifts the rules gate: the host (or the TV board) taps Begin and the
    # engine actually starts -- deadlines stamp, questions deal, the pump
    # starts pushing state. Authorization mirrors start_game: a board socket
    # for this room, or the host's phone.
    @socketio.on("begin_game", namespace=NAMESPACE)
    def handle_begin_game(data):
        data = v.as_dict(data)
        sid = request.sid
        if _rate_limited(sid):
            return
        code = v.room_code(data.get("roomCode"))
        room = rooms.get(code) if code else None
        if room is None:
            push_error(socketio, sid, "Room not found", "ROOM_NOT_FOUND")
            return

        with room.lock:
            if room.state is not RoomState.PLAYING or room.phase != "rules":
                return                                  # idempotent
            is_tv = sid in room.tv_sids
            actor = room.player_by_sid(sid)
            if not is_tv and (actor is None or not actor.is_host):
                push_error(socketio, sid, "Only the host can begin", "NOT_HOST")
                return

            engine_cls = engine_for(room.game_id)
            minimum = 1 if room.solo else engine_cls.min_players
            players = room.connected_players()
            if len(players) < minimum:
                # Everyone left while the rules were up -- stay gated rather
                # than starting a game nobody can play.
                push_error(socketio, sid,
                           f"Need at least {minimum} players", "NOT_ENOUGH_PLAYERS")
                return

            # A phone that went to sleep while the rules were being read out is
            # still playing: deal it in, and it picks its seat up on waking.
            now = time.time()
            dozing = [p for p in room.players
                      if not p.connected and not p.left and p.disconnected_at
                      and now - p.disconnected_at < RECONNECT_GRACE_SECONDS]
            if dozing:
                dealt = {p.id for p in players + dozing}
                players = [p for p in room.players if p.id in dealt]

            room.phase = "play"
            room.touch()
            try:
                room.engine.start(players)
                room.engine.began_at = time.time()      # the host's time limit counts from here
            except Exception:
                logger.exception("engine begin failed room=%s", code)
                room.engine = None
                room.state = RoomState.LOBBY
                room.phase = "play"
                push_error(socketio, sid, "Could not start game", "ENGINE_ERROR")
                return

        # Both clients drop the rules interstitial on this; the pump's first
        # private_state/game_state (a beat later) then builds the real board.
        socketio.emit("game_begun",
                      {"roomCode": code, "gameID": room.game_id},
                      to=code, namespace=NAMESPACE)
        push_room(socketio, room)
        start_pump(socketio, room)
        logger.info("room %s began game=%s", code, room.game_id)

    # ---- game_action ---------------------------------------------------
    @socketio.on("game_action", namespace=NAMESPACE)
    def handle_game_action(data):
        data = v.as_dict(data)
        sid = request.sid
        if _rate_limited(sid):
            return

        code = v.room_code(data.get("roomCode"))
        pid = v.player_id(data.get("playerID"))
        verb = v.action(data.get("action"))
        payload = v.action_data(data.get("data"))

        room = rooms.get(code) if code else None
        if code and room is None:
            # The room is gone (reaped, or the server restarted): say so
            # instead of leaving the phone on a controller that does nothing.
            push_error(socketio, sid, "This room has closed", "ROOM_CLOSED")
            return
        if room is None or pid is None or verb is None:
            return
        if (room.state is not RoomState.PLAYING or room.engine is None
                or room.phase != "play"):
            # The rules gate is still up: the engine isn't started, so there
            # is nothing valid to act on yet.
            return

        with room.lock:
            actor = room.player(pid)
            # playerID is a client-supplied device UUID. Without this check any
            # phone could submit actions as any other player.
            if actor is None or actor.sid != sid:
                # A board may press buttons of its own (it sends its own id),
                # and in a solo room the remote is the player. It may never
                # play for a phone.
                if sid not in room.tv_sids or (actor is not None and not room.solo):
                    push_error(socketio, sid, "Not in this room", "NOT_IN_ROOM")
                    return
            phase = getattr(room.engine, "phase", None)
            try:
                room.engine.handle_action(pid, verb, payload)
            except Exception:
                logger.exception("action failed room=%s action=%s", code, verb)
                return
            room.touch()
            over = room.engine.is_over()
            light = (verb in room.engine.light_actions and not over
                     and getattr(room.engine, "phase", None) == phase)

        if light:
            push_frames(socketio, room)      # a finger is moving: only what moved goes round
        elif over or not coalesces_actions(room.game_id):
            broadcast_state(socketio, room)
        else:
            # A fast game: the pump sends the board within one tick, so only
            # the phone that acted hears back now (broadcast.COALESCE_MIN_HZ).
            push_private(socketio, room, pid)
        if over:
            finish_game(socketio, room)

    # ---- leave_room ----------------------------------------------------
    @socketio.on("leave_room", namespace=NAMESPACE)
    def handle_leave_room(data):
        data = v.as_dict(data)
        sid = request.sid
        code = v.room_code(data.get("roomCode"))
        pid = v.player_id(data.get("playerID"))
        room = rooms.get(code) if code else None
        if room is None:
            return

        with room.lock:
            # Player ids are public, so the id alone proves nothing: without
            # this check anyone with the room code could throw players out.
            player = room.player_by_sid(sid)
            if player is None and pid:
                claimed = room.player(pid)
                if claimed is not None and _owns_seat(claimed, sid, _seat_key(data)):
                    player = claimed
            if player is not None:
                room.leave_player(player.id)
                _engine_leave(room, player)
            # leave_player/detach_sid already reassign the host (oldest
            # remaining connected player) when the host leaves mid-rules, so
            # the gate survives a host departure with no special-casing here.
            room.detach_sid(sid)

        socket_leave_room(code, namespace=NAMESPACE)
        rooms.unbind_sid(sid)
        push_room(socketio, room)

    # ---- voice quizmaster (TV speaks, one phone listens) -----------------
    # The cross-device voice loop from the quizmaster spec: the TV is the
    # mouth (it fetches TTS audio over HTTP and plays it through the TV
    # speakers -- tvOS gives third-party apps no mic access, so the TV can
    # never be the ear) and exactly one phone is the ear. The server only
    # relays and validates; the state machine itself is driven by the TV
    # and the mic phone, which keeps this working for every game without
    # per-engine voice support.

    def _voice_sender(room, sid):
        """(player_id, is_tv) for this sid, or (None, False) if unknown."""
        if sid in room.tv_sids:
            return None, True
        player = room.player_by_sid(sid)
        return (player.id if player else None), False

    @socketio.on("claim_mic", namespace=NAMESPACE)
    def handle_claim_mic(data):
        data = v.as_dict(data)
        sid = request.sid
        if _rate_limited(sid):
            return
        code = v.room_code(data.get("roomCode"))
        pid = v.player_id(data.get("playerID"))
        room = rooms.get(code) if code else None
        if room is None or pid is None:
            return
        with room.lock:
            actor = room.player(pid)
            if actor is None or actor.sid != sid:
                return  # only a seated player can claim the mic, as themselves
            room.mic_player_id = pid
            name = actor.name
        socketio.emit("mic_reassigned",
                      {"roomCode": code, "playerID": pid, "playerName": name},
                      room=code, namespace=NAMESPACE)

    @socketio.on("voice_state", namespace=NAMESPACE)
    def handle_voice_state(data):
        data = v.as_dict(data)
        sid = request.sid
        if _rate_limited(sid):
            return
        code = v.room_code(data.get("roomCode"))
        state = str(data.get("state") or "")
        room = rooms.get(code) if code else None
        if room is None or state not in ("ask", "listen", "lock", "grade"):
            return
        pid, is_tv = _voice_sender(room, sid)
        if not is_tv and pid != room.mic_player_id:
            return  # only the TV or the mic phone drives the loop
        socketio.emit("voice_state",
                      {"roomCode": code, "state": state,
                       "questionID": str(data.get("questionID") or "")[:64]},
                      room=code, namespace=NAMESPACE)

    @socketio.on("voice_transcript", namespace=NAMESPACE)
    def handle_voice_transcript(data):
        data = v.as_dict(data)
        sid = request.sid
        if _rate_limited(sid):
            return
        code = v.room_code(data.get("roomCode"))
        room = rooms.get(code) if code else None
        if room is None:
            return
        pid, _ = _voice_sender(room, sid)
        if pid is None or pid != room.mic_player_id:
            return  # only the designated mic phone transcribes
        socketio.emit("voice_transcript",
                      {"roomCode": code, "playerID": pid,
                       "text": str(data.get("text") or "")[:500],
                       "isFinal": bool(data.get("isFinal")),
                       "confidence": _confidence(data.get("confidence"))},
                      room=code, namespace=NAMESPACE)

    @socketio.on("voice_verdict", namespace=NAMESPACE)
    def handle_voice_verdict(data):
        data = v.as_dict(data)
        sid = request.sid
        if _rate_limited(sid):
            return
        code = v.room_code(data.get("roomCode"))
        room = rooms.get(code) if code else None
        if room is None:
            return
        pid, is_tv = _voice_sender(room, sid)
        if not is_tv and pid != room.mic_player_id:
            return
        socketio.emit("voice_verdict",
                      {"roomCode": code,
                       # true/false/null
                       "correct": data.get("correct") if isinstance(data.get("correct"), bool) else None,
                       "text": str(data.get("text") or "")[:500]},
                      room=code, namespace=NAMESPACE)

    # ---- disconnect ----------------------------------------------------
    @socketio.on("disconnect", namespace=NAMESPACE)
    def handle_disconnect():
        sid = request.sid
        with _bucket_lock:
            _action_buckets.pop(sid, None)
            _room_buckets.pop(sid, None)

        room = rooms.get_by_sid(sid)
        rooms.unbind_sid(sid)
        if room is None:
            return

        with room.lock:
            # The engine is not told yet: most drops are a locked screen or a
            # Wi-Fi blip that is over in seconds. The pump tells it once the
            # grace has run out (broadcast.settle_absences).
            room.detach_sid(sid)

        push_room(socketio, room)

    start_reaper(socketio)
    print("Native hub events registered on /native")
