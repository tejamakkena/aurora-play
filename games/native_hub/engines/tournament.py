"""Winner stays on: head-to-head games for the whole room.

Four in a Row and Sea Battle are real rivalries, but they seat two players
(Four in a Row up to four) while everyone else watches. With more players
than the board seats, or when the host picks "Winner stays on", the game
becomes a tournament:

``predict``  the next two players are announced; everyone else taps who they
             think will win (ends early once they all have).
``match``    the two play a normal game, with the usual board on the TV and
             the usual controls on their phones.
``result``   the winner stays on, the loser joins the back of the queue, and
             everyone who called it right scores.

Every player gets at least one match. A match win is worth 100, a right call
50. With few enough players the game plays exactly as before: this wrapper
just passes everything through to the real engine.
"""

from __future__ import annotations

import random
import time

from games.native_hub import options
from games.native_hub.engine import NativeGameEngine
from games.native_hub.engines.duel import BattleshipEngine
from games.native_hub.engines.legacy_boards import Connect4Engine

MATCH_WIN = 100
GOOD_CALL = 50
PREDICT_SECONDS = 12
RESULT_SECONDS = 8
MAX_TOURNAMENT_PLAYERS = 12


class _MatchRoom:
    """The real room, seen by the inner engine as if only two players were in it."""

    def __init__(self, room, ids):
        self._room = room
        self._ids = list(ids)

    def __getattr__(self, name):
        return getattr(self._room, name)

    @property
    def players(self):
        return [p for p in self._room.players if p.id in self._ids]

    def player(self, player_id):
        return self._room.player(player_id) if player_id in self._ids else None

    def connected_players(self):
        return [p for p in self._room.connected_players() if p.id in self._ids]

    def present_players(self):
        return [p for p in self._room.present_players() if p.id in self._ids]


class TournamentEngine(NativeGameEngine):
    inner_cls: type = Connect4Engine
    min_players = 2
    max_players = MAX_TOURNAMENT_PLAYERS

    def __init__(self, room, broadcaster):
        super().__init__(room, broadcaster)
        self.inner = None
        self.mode = "direct"
        self.rng = random.Random()
        self.phase = "predict"
        self.deadline = 0.0
        self.queue: list[str] = []
        self.champion: str | None = None
        self.challenger: str | None = None
        self.streak = 0
        self.match_no = 0
        self.total_matches = 0
        self.picks: dict[str, str] = {}
        self.scores: dict[str, int] = {}
        self.last: dict | None = None
        self._finished = False

    # ---- set-up ------------------------------------------------------------

    def wants_tournament(self, count: int) -> bool:
        if count > self.inner_cls.max_players:
            return True
        return count >= 3 and options.get(self.room, "mode") == "tournament"

    def start(self, players):
        if not self.wants_tournament(len(players)):
            self.mode = "direct"
            self.inner = self.inner_cls(self.room, self.bc)
            self.inner.began_at = self.began_at
            self.inner.time_limit = self.time_limit
            self.inner.start(players)
            # Reads and writes of the game's own fields (scores, order...) go
            # to the real game from here on.
            for name in ("scores", "phase", "deadline", "began_at", "time_limit"):
                self.__dict__.pop(name, None)
            return
        self.mode = "tournament"
        ids = [p.id for p in players]
        self.rng.shuffle(ids)
        self.scores = {pid: 0 for pid in ids}
        self.champion = ids[0]
        self.queue = ids[1:]
        self.total_matches = max(1, len(ids) - 1)
        self._next_challenger()

    def __setattr__(self, name, value):
        d = self.__dict__
        inner = d.get("inner")
        if (d.get("mode") == "direct" and inner is not None and name not in d
                and hasattr(inner, name)):
            setattr(inner, name, value)
        else:
            object.__setattr__(self, name, value)

    def __getattr__(self, name):
        # Direct mode: anything this wrapper doesn't define belongs to the real
        # game (bots and tests read engine fields such as ``order``).
        inner = self.__dict__.get("inner")
        if inner is not None:
            return getattr(inner, name)
        raise AttributeError(name)

    # ---- tournament flow -----------------------------------------------------

    def _present(self, pid) -> bool:
        # The room keeps the record of a player who left mid-game, so asking
        # only whether there is one drew people who had gone into the next match.
        return bool(pid) and not self.has_left(pid)

    def _next_challenger(self):
        while self.queue and not self._present(self.queue[0]):
            self.queue.pop(0)
        if not self._present(self.champion):
            self.champion = self.queue.pop(0) if self.queue else None
            self.streak = 0
        while self.queue and not self._present(self.queue[0]):
            self.queue.pop(0)
        if self.champion is None or not self.queue:
            self._end()
            return
        self.challenger = self.queue.pop(0)
        self.match_no += 1
        self.picks = {}
        self.inner = None
        self._enter("predict", PREDICT_SECONDS)

    def _enter(self, phase, seconds=0):
        self.phase = phase
        self.deadline = time.time() + seconds if seconds else 0.0

    def _spectators(self):
        return [p.id for p in self.room.present_players()
                if p.id not in (self.champion, self.challenger)]

    def _start_match(self):
        duel = [self.challenger, self.champion]          # the challenger moves first
        self.inner = self.inner_cls(_MatchRoom(self.room, duel), self.bc)
        self.inner.time_limit = 0                        # the limit is the whole tournament's
        quick = getattr(self.inner, "quick_match", None)
        if quick is not None:
            quick()                                      # a room is waiting for its turn
        self.inner.start([self.room.player(pid) for pid in duel])
        self._enter("match")

    def _finish_match(self, winner: str | None):
        right = []
        if winner:
            self._add(winner, MATCH_WIN)
            for pid, pick in self.picks.items():
                if pick == winner:
                    self._add(pid, GOOD_CALL)
                    right.append(pid)
        if winner and winner == self.challenger:
            loser, self.champion, self.streak = self.champion, self.challenger, 1
        else:
            loser = self.challenger
            self.streak += 1 if winner else 0
        if loser:
            self.queue.append(loser)
        self.last = {
            "winner": self.player_name(winner) if winner else "",
            "winnerID": winner or "",
            "draw": winner is None,
            "goodCalls": [self.player_name(p) for p in right],
            "champion": self.player_name(self.champion) if self.champion else "",
            "streak": self.streak,
        }
        self._enter("result", RESULT_SECONDS)

    def _add(self, pid, points):
        self.scores[pid] = self.scores.get(pid, 0) + points
        player = self.room.player(pid)
        if player is not None:
            player.score = self.scores[pid]

    def _end(self):
        self._finished = True
        self.phase = "final"
        self.deadline = 0.0

    # ---- engine contract -------------------------------------------------------

    def tick(self, dt):
        if self.mode == "direct":
            if self.inner is not None:
                self.inner.tick(dt)
            return
        if self._finished:
            return
        now = time.time()
        if self.phase == "predict":
            spectators = self._spectators()
            all_in = spectators and all(s in self.picks for s in spectators)
            if all_in or (self.deadline and now >= self.deadline):
                self._start_match()
        elif self.phase == "match":
            self.inner.tick(dt)
            if self.inner.is_over():
                self._finish_match(getattr(self.inner, "winner", None))
        elif self.phase == "result" and self.deadline and now >= self.deadline:
            if self.match_no >= self.total_matches:
                self._end()
            else:
                self._next_challenger()

    def handle_action(self, player_id, action, data):
        if self.mode == "direct":
            if self.inner is not None:
                self.inner.handle_action(player_id, action, data)
            return
        if action == "pick":
            if (self.phase == "predict" and player_id not in (self.champion, self.challenger)
                    and self.room.player(player_id) is not None):
                choice = (data or {}).get("playerID") if isinstance(data, dict) else None
                if choice in (self.champion, self.challenger):
                    self.picks[player_id] = choice
            return
        if self.phase == "match" and player_id in (self.champion, self.challenger):
            self.inner.handle_action(player_id, action, data)
            if self.inner.is_over():
                self._finish_match(getattr(self.inner, "winner", None))

    def _scoreboard(self):
        return [{"id": p.id, "name": p.name, "score": self.scores.get(p.id, 0),
                 "isHost": p.is_host} for p in self.room.players]

    def _tournament(self) -> dict:
        champ, chal = self.champion, self.challenger
        return {
            "phase": self.phase,
            "secondsLeft": max(0, int(round(self.deadline - time.time()))) if self.deadline else 0,
            "match": self.match_no,
            "totalMatches": self.total_matches,
            "championID": champ or "",
            "champion": self.player_name(champ) if champ else "",
            "challengerID": chal or "",
            "challenger": self.player_name(chal) if chal else "",
            "streak": self.streak,
            "picksForChampion": sum(1 for v in self.picks.values() if v == champ),
            "picksForChallenger": sum(1 for v in self.picks.values() if v == chal),
            "spectators": len(self._spectators()),
            "upNext": [self.player_name(p) for p in self.queue[:3]],
            "last": dict(self.last) if self.last and self.phase in ("result", "final") else None,
        }

    def public_state(self):
        if self.mode == "direct":
            return self.inner.public_state() if self.inner is not None else {}
        state = self.inner.public_state() if self.inner is not None and self.phase != "predict" else {}
        state["players"] = self._scoreboard()
        state["tournament"] = self._tournament()
        state["timeLeft"] = self.time_left()
        return state

    def private_state(self, player_id):
        if self.mode == "direct":
            return self.inner.private_state(player_id) if self.inner is not None else {}
        playing = player_id in (self.champion, self.challenger)
        state = (self.inner.private_state(player_id)
                 if playing and self.inner is not None and self.phase == "match" else {})
        t = self._tournament()
        t.update({
            "role": "player" if playing else "spectator",
            "canPick": self.phase == "predict" and not playing,
            "myPick": self.picks.get(player_id, ""),
            "score": self.scores.get(player_id, 0),
        })
        state["tournament"] = t
        return state

    def is_over(self):
        if self.mode == "direct":
            return self.inner is not None and self.inner.is_over()
        return self._finished

    def results(self):
        if self.mode == "direct":
            return self.inner.results() if self.inner is not None else []
        return self.ranked_results(self.scores)

    def time_left(self):
        if self.mode == "direct" and self.inner is not None:
            return self.inner.time_left()
        return super().time_left()

    def time_expired(self):
        if self.mode == "direct" and self.inner is not None:
            return self.inner.time_expired()
        return super().time_expired()

    def time_up(self):
        if self.mode == "direct" and self.inner is not None:
            self.inner.time_up()
            return
        self._end()

    def on_player_join(self, player):
        if self.mode == "direct" and self.inner is not None:
            self.inner.on_player_join(player)
        elif self.mode == "tournament":
            self.scores.setdefault(player.id, 0)
            if player.id not in (self.champion, self.challenger, *self.queue):
                self.queue.append(player.id)         # new here, or back after leaving

    def on_player_leave(self, player_id):
        if self.mode == "direct":
            if self.inner is not None:
                self.inner.on_player_leave(player_id)
            return
        self.picks.pop(player_id, None)
        if self.phase == "match" and player_id in (self.champion, self.challenger) \
                and self.has_left(player_id):
            other = self.challenger if player_id == self.champion else self.champion
            self._finish_match(other)          # walking out forfeits the match
        elif self.phase == "predict" and player_id in (self.champion, self.challenger) \
                and self.has_left(player_id):
            if player_id == self.champion:
                self.queue.insert(0, self.challenger)      # next in line for the empty seat
            self.challenger = None
            self.match_no -= 1
            self._next_challenger()

    def stop(self):
        if self.inner is not None:
            self.inner.stop()


class Connect4Tournament(TournamentEngine):
    game_id = "connect4"
    inner_cls = Connect4Engine


class BattleshipTournament(TournamentEngine):
    game_id = "battleship"
    inner_cls = BattleshipEngine
    timed_adjustable = True


ENGINES = {
    "connect4": Connect4Tournament,
    "battleship": BattleshipTournament,
}
