"""Two Truths and a Lie: the players are the content.

This replaces The Host Is Lying under the same game id (``host_lies``), so
saved Game Night lineups and older apps keep working. In the old game the
app's voice told the lies, so nobody in the room was ever caught out. Here
each player writes two true things about themselves and one lie, and the room
works out which is which, one player at a time. The laugh is learning
something about a friend.

Flow:

``write``   everyone types three statements on their phone and marks the lie.
            Ends early once everyone has written.
then, for each player who wrote (one per round):
``grill``   the TV shows that player's three statements; the room can quiz
            them out loud.
``vote``    everyone else picks the lie on their phone (ends early).
``reveal``  the lie, who spotted it and who was fooled.

Scoring: spotting the lie is worth 100; the player in the hot seat earns 50
for every player they fooled.
"""

import random

from games.native_hub.engine import ROOM_CAP
from games.native_hub.engines._bases import RoundBasedEngine

SPOT_THE_LIE = 100
FOOLED_EACH = 50
MAX_STATEMENT = 120
MAX_SEATS = 10           # hot seats per game, so a big room stays short


class TwoTruthsEngine(RoundBasedEngine):
    game_id = "host_lies"
    late_join = True
    min_players = 3
    max_players = ROOM_CAP
    total_rounds = 1               # set once everyone has written
    rounds_adjustable = False
    first_phase = "write"
    phase_seconds = {"write": 120, "grill": 25, "vote": 15, "reveal": 10}
    early_phases = ("vote",)

    def __init__(self, room, broadcaster):
        super().__init__(room, broadcaster)
        self.rng = random.Random()
        self.entries: dict[str, dict] = {}   # pid -> {"facts": [3], "lie": i}
        self.order: list[str] = []           # hot-seat order
        self.subject: str | None = None
        self.shown: list[str] = []           # this seat's statements, shuffled
        self.lie_index = 0                   # index of the lie in ``shown``
        self.votes: dict[str, int] = {}
        self.reveal: dict | None = None
        self.written = False

    # ---- lifecycle ---------------------------------------------------------

    def start_round(self):
        self.submissions = {}
        if not self.written:
            self.enter_phase("write")
            return
        self.enter_phase("grill")

    def begin_phase(self, phase):
        if phase == "grill":
            self._seat(self.order[self.round - 1])

    def _seat(self, pid: str):
        self.subject = pid
        entry = self.entries[pid]
        idx = [0, 1, 2]
        self.rng.shuffle(idx)
        self.shown = [entry["facts"][i] for i in idx]
        self.lie_index = idx.index(entry["lie"])
        self.votes = {}
        self.reveal = None
        # The subject can't vote on their own statements; count them as done
        # so the vote can end early once everyone else has picked.
        self.submissions = {pid: "subject"}

    def handle_action(self, player_id, action, data):
        if self.room.player(player_id) is None:
            return
        data = data if isinstance(data, dict) else {}
        if action == "submit" and self.phase == "write":
            facts = data.get("facts")
            lie = data.get("lie")
            if not isinstance(facts, list) or len(facts) != 3:
                return
            facts = [str(f).strip()[:MAX_STATEMENT] if isinstance(f, str) else "" for f in facts]
            if any(not f for f in facts) or lie not in (0, 1, 2) or isinstance(lie, bool):
                return
            self.entries[player_id] = {"facts": facts, "lie": lie}
            self.submissions[player_id] = True
        elif action == "vote" and self.phase == "vote":
            if player_id == self.subject:
                return
            pick = data.get("index")
            if pick in (0, 1, 2) and not isinstance(pick, bool):
                self.votes[player_id] = pick
                self.submissions[player_id] = pick

    def resolve_phase(self, phase):
        if phase == "write":
            present = {p.id for p in self.room.players}
            self.order = [pid for pid in self.entries if pid in present]
            self.rng.shuffle(self.order)
            self.order = self.order[:MAX_SEATS]
            self.written = True
            if not self.order:
                self._finished = True
                self.phase = "final"
                self.deadline = 0.0
                return "final"
            self.total_rounds = len(self.order)
            return "grill"
        if phase == "grill":
            return "vote"
        if phase == "vote":
            self._score()
            return "reveal"
        return None

    def enter_phase(self, phase):
        if phase == "final":
            return                   # finished during resolve
        super().enter_phase(phase)

    def end_round(self):
        # Skip hot seats whose player has left.
        while self.round < self.total_rounds:
            nxt = self.order[self.round]
            if self.room.player(nxt) is not None:
                break
            self.round += 1
        super().end_round()

    def _score(self):
        spotted, fooled = [], []
        counts = [0, 0, 0]
        for pid, pick in self.votes.items():
            counts[pick] += 1
            if pick == self.lie_index:
                spotted.append(pid)
                self.award(pid, SPOT_THE_LIE)
            else:
                fooled.append(pid)
        if fooled and self.subject:
            self.award(self.subject, FOOLED_EACH * len(fooled))
        self.reveal = {
            "lieIndex": self.lie_index,
            "counts": counts,
            "spotted": [self.player_name(p) for p in spotted],
            "fooled": [self.player_name(p) for p in fooled],
        }

    # ---- state ---------------------------------------------------------------

    def _subject_name(self) -> str:
        return self.player_name(self.subject) if self.subject else ""

    def public_state(self):
        state = self.base_public()
        seated = self.phase in ("grill", "vote", "reveal")
        state.update({
            "written": len(self.entries) if self.phase == "write" else len(self.order),
            "subject": self._subject_name() if seated else "",
            "statements": list(self.shown) if seated else [],
            "votesSoFar": len(self.votes),
            "voters": max(0, len(self.room.present_players()) - 1),
            "reveal": self.reveal if self.phase == "reveal" else None,
        })
        return state

    def private_state(self, player_id):
        state = self.base_private(player_id)
        seated = self.phase in ("grill", "vote", "reveal")
        mine = self.entries.get(player_id)
        state.update({
            "hasWritten": mine is not None,
            "subject": self._subject_name() if seated else "",
            "amSubject": seated and player_id == self.subject,
            "statements": list(self.shown) if seated else [],
            "canVote": self.phase == "vote" and player_id != self.subject,
            "myVote": self.votes.get(player_id),
            "reveal": None,
        })
        if self.phase == "reveal" and self.reveal is not None:
            right = self.votes.get(player_id) == self.lie_index
            state["reveal"] = {"lieIndex": self.lie_index,
                               "spotted": right if player_id in self.votes else None}
        return state

    def on_player_leave(self, player_id):
        super().on_player_leave(player_id)
        if self.has_left(player_id):
            self.votes.pop(player_id, None)


ENGINES = {
    "host_lies": TwoTruthsEngine,
}
