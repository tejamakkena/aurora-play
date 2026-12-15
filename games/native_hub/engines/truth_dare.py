"""Truth or Dare for the TV: one phone runs the table, the TV reads it out.

Nobody else needs the app. The host scans the QR code once, types everyone's
name into the setup screen (phones that did join are added automatically), picks
a tone and taps Start. After that the TV is the show:

    choose   the TV asks "Priya, truth or dare?"; the host (or Priya's own
             phone) taps one
    prompt   the TV reads the card aloud; Priya answers or performs it; the
             host judges: Done / Skip, or "Caught lying" on a Truth
    punish   caught lying: a bigger forfeit dare, read out the same way

The deck never repeats: cards come from the content service, which remembers
what this table and these devices have already heard, and the engine also
keeps its own used list for the night. Turns are a shuffled bag, so everyone
goes once before anyone goes twice, and nobody gets two turns in a row.

The host can end the game at any time from the setup or play screen.
"""

import random

from games.native_hub.engine import NativeGameEngine, ROOM_CAP
from games.native_hub.engines import _truthdare as D
from games import content_service as cs

MAX_NAME_LEN = 20
MAX_PARTICIPANTS = 12
MIN_PARTICIPANTS = 2

#: Points. Lying costs a point on top of the forfeit; skipping a forfeit costs
#: two, so "just take the punishment" is always the better move.
TRUTH_POINTS = 1
DARE_POINTS = 2
CAUGHT_PENALTY = 1
SKIP_PENALTY = 1
SKIP_PUNISH_PENALTY = 2
#: Every other phone rates the answer or the dare, 1 to 3 stars. A turn the
#: room rates this high on average earns a bonus point.
RATING_BONUS_AT = 2.5
RATING_BONUS = 1
#: Secret dares: a player writes a dare for someone else; it is used the next
#: time that person picks dare, without saying who wrote it.
SECRET_DARE_LEN = 140
SECRET_DARES_PER_TARGET = 3


def _clean_name(raw) -> str:
    if not isinstance(raw, str):
        return ""
    return " ".join(raw.split())[:MAX_NAME_LEN]


def _payload(data) -> dict:
    return data if isinstance(data, dict) else {}


class TruthOrDareEngine(NativeGameEngine):
    game_id = "truth_or_dare"
    min_players = 1           # one phone can run the whole table
    max_players = ROOM_CAP

    def __init__(self, room, broadcaster):
        super().__init__(room, broadcaster)
        self.phase = "setup"                 # setup | choose | prompt | punish | over
        self.level = "family"
        self.participants: list[dict] = []   # {"id", "name", "score", "guest"}
        self.bag: list[str] = []             # ids still to go this lap
        self.current: str | None = None
        self.last_id: str | None = None
        self.kind: str | None = None         # truth | dare | punish
        self.prompt = ""
        self.switched = False                # one swap per turn
        self.turns = 0
        self.laps = 0
        self.used: set[str] = set()
        self.last_result: dict | None = None
        self.say_seq = 0
        self.say_text = ""
        self._guest_seq = 0
        self._ended = False
        self.ratings: dict[str, int] = {}               # rater -> 1..3, this turn
        self.secret_dares: dict[str, list[tuple[str, str]]] = {}   # target -> [(author, text)]
        self.from_friend = False                        # this dare came from a player

    # ---- lifecycle ----------------------------------------------------------

    def start(self, players):
        self.participants = []
        for p in players:
            if not p.is_bot:
                self._add_participant(p.id, p.name, guest=False)
        if len(self.participants) >= MIN_PARTICIPANTS:
            self.say("Add everyone's name, pick a level and press start.")
        else:
            self.say("Add everyone's name on the host phone, pick a level and press start.")

    def on_player_join(self, player):
        if self.phase in ("over",) or player.is_bot:
            return
        if not any(p["id"] == player.id for p in self.participants):
            self._add_participant(player.id, player.name, guest=False)

    def on_player_leave(self, player_id):
        # A phone that drops (often just an app switch) keeps its name and
        # points: it only sits out turns until it is back. Taking the seat
        # away lost the score and, since nothing re-adds a returning phone,
        # the player too.
        if self.current == player_id and self.phase in ("choose", "prompt", "punish"):
            self._next_turn("")

    def _present(self, pid: str) -> bool:
        """Guests (names typed on the host phone) are always here; a phone
        player only while connected."""
        entry = next((p for p in self.participants if p["id"] == pid), None)
        if entry is None:
            return False
        if entry.get("guest"):
            return True
        player = self.room.player(pid)
        return player is not None and (player.connected or player.is_bot)

    def is_over(self):
        return self._ended

    def results(self):
        rows = sorted(self.participants, key=lambda p: -p["score"])
        out, rank, prev = [], 0, None
        for i, p in enumerate(rows, start=1):
            if p["score"] != prev:
                rank, prev = i, p["score"]
            out.append({"playerID": p["id"], "name": p["name"],
                        "score": p["score"], "rank": rank})
        return out

    # ---- participants --------------------------------------------------------

    def _name_taken(self, name: str) -> bool:
        key = name.casefold()
        return any(p["name"].casefold() == key for p in self.participants)

    def _add_participant(self, pid: str, name: str, guest: bool) -> bool:
        name = _clean_name(name)
        if not name or self._name_taken(name) or len(self.participants) >= MAX_PARTICIPANTS:
            return False
        self.participants.append({"id": pid, "name": name, "score": 0, "guest": guest})
        if self.phase in ("choose", "prompt", "punish") and pid not in self.bag:
            self.bag.append(pid)             # joins this lap, not the current turn
        return True

    def _remove_participant(self, pid: str) -> None:
        if not any(p["id"] == pid for p in self.participants):
            return
        self.participants = [p for p in self.participants if p["id"] != pid]
        if pid in self.bag:
            self.bag.remove(pid)
        if self.last_id == pid:
            self.last_id = None
        if self.current == pid and self.phase in ("choose", "prompt", "punish"):
            self.current = None
            self.kind, self.prompt = None, ""
            if len(self.participants) < MIN_PARTICIPANTS:
                self.phase = "setup"
                self.say("Not enough players. Add a name to carry on.")
            else:
                self._next_turn("")

    def _name(self, pid) -> str:
        for p in self.participants:
            if p["id"] == pid:
                return p["name"]
        return "Player"

    def _score(self, pid, delta: int) -> None:
        for p in self.participants:
            if p["id"] == pid:
                p["score"] = max(0, p["score"] + delta)

    # ---- speech --------------------------------------------------------------

    def say(self, text: str) -> None:
        """What the TV reads aloud. The sequence number lets it speak each
        line exactly once, even if the same text repeats."""
        self.say_seq += 1
        self.say_text = text

    # ---- deck ----------------------------------------------------------------

    def _draw(self, kind: str) -> str:
        """A card of ``kind`` (truth | dare | punish) at or below the level."""
        levels = D.LEVELS[: D.LEVELS.index(self.level) + 1]
        kinds = [f"td_{kind}_{lvl}" for lvl in levels]
        weights = [max(1, len(cs.all_items(k))) for k in kinds]
        order = random.choices(kinds, weights=weights, k=len(kinds) * 2)
        seen: set[str] = set()
        for k in order + kinds:
            if k in seen:
                continue
            seen.add(k)
            card = cs.pick_one(self.room, k, avoid=self.used)
            if card and cs.norm_key(card) not in self.used:
                self.used.add(cs.norm_key(card))
                return card
        # Everything at this level has been used this night: start over
        # rather than run dry, but still prefer what the table has not heard.
        self.used.clear()
        card = cs.pick_one(self.room, kinds[0]) or "Make everyone laugh in ten seconds."
        self.used.add(cs.norm_key(card))
        return card

    # ---- turns ---------------------------------------------------------------

    def _next_turn(self, lead_in: str) -> None:
        live = [p["id"] for p in self.participants if self._present(p["id"])]
        if len(live) < MIN_PARTICIPANTS:
            self.phase = "setup"
            self.current = None
            self.say("Not enough players. Add a name to carry on.")
            return
        self.bag = [pid for pid in self.bag if pid in live]
        if not self.bag:
            self.laps += 1
            self.bag = live[:]
            random.shuffle(self.bag)
            # No back-to-back turns across a lap boundary.
            if len(self.bag) > 1 and self.bag[0] == self.last_id:
                self.bag.append(self.bag.pop(0))
        self.current = self.bag.pop(0)
        self.last_id = self.current
        self.phase = "choose"
        self.kind, self.prompt = None, ""
        self.switched = False
        self.ratings = {}
        self.from_friend = False
        self.turns += 1
        self.say((lead_in + " " if lead_in else "") +
                 f"{self._name(self.current)}, truth or dare?")

    def _rating_avg(self) -> float | None:
        if not self.ratings:
            return None
        return sum(self.ratings.values()) / len(self.ratings)

    def _finish_turn(self, outcome: str, lead_in: str) -> None:
        avg = self._rating_avg()
        bonus = 0
        if avg is not None and avg >= RATING_BONUS_AT and outcome in ("truth", "dare", "punished"):
            bonus = RATING_BONUS
            self._score(self.current, bonus)
            lead_in = (lead_in + " The room loved it, bonus point!").strip()
        self.last_result = {"playerID": self.current, "name": self._name(self.current),
                            "outcome": outcome,
                            "rating": round(avg, 1) if avg is not None else None,
                            "ratingCount": len(self.ratings), "bonus": bonus}
        self._next_turn(lead_in)

    def _card(self, kind: str) -> str:
        """A secret dare a friend wrote for this player, else the deck."""
        self.from_friend = False
        if kind == "dare":
            queue = self.secret_dares.get(self.current or "") or []
            if queue:
                _, text = queue.pop(0)
                self.from_friend = True
                return text
        return self._draw(kind)

    # ---- actions -------------------------------------------------------------

    def _is_host(self, player_id) -> bool:
        player = self.room.player(player_id)
        return bool(player and player.is_host)

    def handle_action(self, player_id, action, data):
        data = _payload(data)
        if self._ended:
            return
        if action == "end":
            if self._is_host(player_id):
                self._end()
            return
        if action == "secret_dare":
            # Any time, from any phone: a dare for someone else, kept secret.
            self._secret_dare(player_id, data)
            return
        if self.phase == "setup":
            self._setup_action(player_id, action, data)
            return
        if self.phase == "choose":
            if action == "choose" and self._may_act_for_current(player_id):
                self._choose(data.get("kind"))
            return
        if self.phase in ("prompt", "punish"):
            if action == "switch" and self._may_act_for_current(player_id):
                self._switch()
            elif action in ("done", "skip", "caught") and self._is_host(player_id):
                self._judge(action)
            elif action == "rate":
                self._rate(player_id, data.get("stars"))

    def _rate(self, player_id, stars) -> None:
        if player_id == self.current or self.room.player(player_id) is None:
            return
        if isinstance(stars, int) and not isinstance(stars, bool) and 1 <= stars <= 3:
            self.ratings[player_id] = stars

    def _secret_dare(self, player_id, data) -> None:
        """Any phone writes a dare for another player, at any point."""
        if self.room.player(player_id) is None:
            return
        target = data.get("targetID")
        text = " ".join(str(data.get("text", "")).split())[:SECRET_DARE_LEN]
        if not text or target == player_id or not any(p["id"] == target for p in self.participants):
            return
        queue = self.secret_dares.setdefault(target, [])
        mine = [i for i, (author, _) in enumerate(queue) if author == player_id]
        if mine:
            queue[mine[0]] = (player_id, text)          # one waiting dare per author
        elif len(queue) < SECRET_DARES_PER_TARGET:
            queue.append((player_id, text))

    def _may_act_for_current(self, player_id) -> bool:
        return self._is_host(player_id) or player_id == self.current

    def _setup_action(self, player_id, action, data):
        if not self._is_host(player_id):
            return
        if action == "add_names":
            raw = data.get("names", data.get("name"))
            names = raw if isinstance(raw, list) else [raw]
            for item in names:
                if not isinstance(item, str):
                    continue
                for part in item.replace("\n", ",").split(","):
                    self._guest_seq += 1
                    self._add_participant(f"g{self._guest_seq}", part, guest=True)
        elif action == "remove_name":
            self._remove_participant(str(data.get("id", "")))
        elif action == "set_level":
            level = data.get("level")
            if level in D.LEVELS:
                self.level = level
        elif action == "start_play":
            if len(self.participants) >= MIN_PARTICIPANTS:
                self._next_turn("Let's play truth or dare.")

    def _choose(self, kind):
        if kind not in ("truth", "dare"):
            return
        self.kind = kind
        self.prompt = self._card(kind)
        self.phase = "prompt"
        friend = " A friend wrote this one." if self.from_friend else ""
        self.say(f"{self._name(self.current)} chose {kind}.{friend} {self.prompt}")

    def _switch(self):
        if self.switched or self.kind not in ("truth", "dare"):
            return
        self.switched = True
        self.kind = "dare" if self.kind == "truth" else "truth"
        self.prompt = self._card(self.kind)
        self.say(f"Switching to {self.kind}. {self.prompt}")

    def _judge(self, action):
        pid = self.current
        if pid is None:
            return
        name = self._name(pid)
        if self.phase == "punish":
            if action == "done":
                self._finish_turn("punished", f"{name} took the punishment.")
            elif action == "skip":
                self._score(pid, -SKIP_PUNISH_PENALTY)
                self._finish_turn("refused", f"{name} chickened out of the punishment.")
            return
        if self.kind == "truth":
            if action == "done":
                self._score(pid, TRUTH_POINTS)
                self._finish_turn("truth", f"Thank you {name}.")
            elif action == "caught":
                self._score(pid, -CAUGHT_PENALTY)
                self.kind = "punish"
                self.phase = "punish"
                self.prompt = self._draw("punish")
                self.say(f"Caught lying! {name}, your punishment. {self.prompt}")
            elif action == "skip":
                self._score(pid, -SKIP_PENALTY)
                self._finish_turn("skipped", f"{name} passed.")
        elif self.kind == "dare":
            if action == "done":
                self._score(pid, DARE_POINTS)
                self._finish_turn("dare", f"Well done {name}.")
            elif action == "skip":
                self._score(pid, -SKIP_PENALTY)
                self._finish_turn("skipped", f"{name} chickened out.")

    def _end(self):
        self.phase = "over"
        self._ended = True
        top = self.results()
        if top and top[0]["score"] > 0:
            winners = [r["name"] for r in top if r["rank"] == 1]
            self.say("Game over. " + " and ".join(winners) +
                     (" wins!" if len(winners) == 1 else " win!"))
        else:
            self.say("Game over. Thanks for playing!")

    # ---- state ---------------------------------------------------------------

    def _roster(self) -> list[dict]:
        return [{"id": p["id"], "name": p["name"], "score": p["score"], "guest": p["guest"]}
                for p in self.participants]

    def public_state(self):
        return {
            "phase": self.phase,
            "level": self.level,
            "levels": list(D.LEVELS),
            "participants": self._roster(),
            "minPlayers": MIN_PARTICIPANTS,
            "maxPlayers": MAX_PARTICIPANTS,
            "currentID": self.current,
            "currentName": self._name(self.current) if self.current else "",
            "kind": self.kind,
            "prompt": self.prompt,
            "canSwitch": self.phase == "prompt" and not self.switched
                         and self.kind in ("truth", "dare"),
            "turn": self.turns,
            "laps": self.laps,
            "lastResult": self.last_result,
            "say": {"seq": self.say_seq, "text": self.say_text},
            "fromFriend": self.from_friend and self.phase == "prompt",
            "ratingCount": len(self.ratings),
            "ratingAvg": round(self._rating_avg(), 1) if self.ratings else None,
        }

    def private_state(self, player_id):
        state = self.public_state()
        state.update({
            "isHost": self._is_host(player_id),
            "isMyTurn": self.current == player_id and self.phase in ("choose", "prompt", "punish"),
            "myPlayerID": player_id,
            "canRate": self.phase in ("prompt", "punish") and player_id != self.current,
            "myRating": self.ratings.get(player_id, 0),
            # Who this phone can write a secret dare for, and how many it has waiting.
            "dareTargets": [{"id": p["id"], "name": p["name"]} for p in self.participants
                            if p["id"] != player_id],
            "myDaresWaiting": sum(1 for q in self.secret_dares.values()
                                  for author, _ in q if author == player_id),
        })
        return state


ENGINES = {
    "truth_or_dare": TruthOrDareEngine,
}
