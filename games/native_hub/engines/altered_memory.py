"""Altered Memory: one person's memory is wrong, and not even they know it.

Every phone shows the same shelf of coloured things for a few seconds, except
one: two details on it were changed. Nobody is told whose it was. The table
then answers four questions about the shelf, sees who said what, argues, and
votes on whose copy was altered. Voting for yourself is allowed, and pays most.

Two of the four questions are about the changed details, so the altered player
answers them differently in good faith. The other two are not, and people
forget things, so an odd answer proves nothing by itself. In a simulation where
people remember 50 to 80% of what they saw, picking whoever stood out most
found the altered player in 45 to 78% of rounds with four at the table.

No AI, no network and no content to run out of: every shelf is made up here.
The iPhone makes its own for one-phone play (MemoryShelf.swift).
"""

from __future__ import annotations

import random

from games.native_hub import options
from games.native_hub.engine import ROOM_CAP
from games.native_hub.engines._bases import RoundBasedEngine

#: Everything that can stand on the shelf, with the word for more than one.
#: Drawn by tools/build_memory_art.py; the names match its table.
THINGS = {
    "ball": "Balls", "kite": "Kites", "umbrella": "Umbrellas", "hat": "Hats",
    "cup": "Cups", "cake": "Cakes", "fish": "Fish", "drum": "Drums",
    "sock": "Socks", "key": "Keys", "book": "Books", "lamp": "Lamps",
    "car": "Cars", "mango": "Mangoes", "bell": "Bells", "leaf": "Leaves",
}
COLOURS = ("red", "yellow", "blue", "green", "pink", "white")
MAX_COUNT = 4

#: What the host's Difficulty pick changes.
LEVELS = {
    "easy": {"rows": 2, "cols": 2, "look": 10},
    "normal": {"rows": 2, "cols": 3, "look": 8},
    "hard": {"rows": 2, "cols": 4, "look": 8},
}
KINDS = ("thing", "colour", "count", "place")
CHANGES = 2
QUESTIONS = 4


def place_name(slot: int, cols: int) -> str:
    """"top left", "bottom middle"; on a wider shelf, "top, 2nd from the left"."""
    row, col = divmod(slot, cols)
    side = "top" if row == 0 else "bottom"
    if col == 0:
        return f"{side} left"
    if col == cols - 1:
        return f"{side} right"
    return f"{side} middle" if cols == 3 else f"{side}, {'2nd' if col == 1 else '3rd'} from the left"


def make_shelf(rng, size: int) -> list[dict]:
    """``size`` different things, each with a colour and how many there are."""
    return [{"thing": thing, "colour": rng.choice(COLOURS), "count": rng.randint(1, MAX_COUNT)}
            for thing in rng.sample(list(THINGS), size)]


def alter(rng, shelf: list[dict]) -> tuple[list[dict], list[dict]]:
    """A copy of the shelf with CHANGES details changed, each on its own things,
    and the list of what was changed: ``{"kind", "slots"}``."""
    copy = [dict(item) for item in shelf]
    free = rng.sample(range(len(shelf)), len(shelf))
    changes = []
    for kind in rng.sample(KINDS, CHANGES):
        slot = free.pop()
        item = copy[slot]
        slots = [slot]
        if kind == "thing":
            on_shelf = {i["thing"] for i in shelf} | {i["thing"] for i in copy}
            item["thing"] = rng.choice([t for t in THINGS if t not in on_shelf])
        elif kind == "colour":
            item["colour"] = rng.choice([c for c in COLOURS if c != item["colour"]])
        elif kind == "count":
            item["count"] = rng.choice([n for n in range(1, MAX_COUNT + 1) if n != item["count"]])
        else:
            other = free.pop()
            slots.append(other)
            copy[slot], copy[other] = copy[other], copy[slot]
        changes.append({"kind": kind, "slots": slots})
    return copy, changes


def _option(kind: str, value) -> dict:
    if kind == "colour":
        return {"id": value, "label": value.capitalize(), "colour": value}
    if kind == "count":
        return {"id": str(value), "label": str(value)}
    return {"id": value, "label": THINGS[value], "thing": value}


def ask(rng, kind: str, slot: int, shelf: list[dict], copy: list[dict], cols: int) -> dict:
    """One question with four options. ``truth`` is the answer on the real
    shelf and ``copy`` the answer on the altered one; both are options, and no
    other option was on either shelf in a way that could also be right."""
    real, odd = shelf[slot], copy[slot]
    if kind == "colour":
        text, truth, twist = f"{THINGS[real['thing']]}: what colour?", real["colour"], odd["colour"]
        others = [c for c in COLOURS if c not in (truth, twist)]
    elif kind == "count":
        text, truth, twist = f"{THINGS[real['thing']]}: how many?", real["count"], odd["count"]
        others = [n for n in range(1, MAX_COUNT + 1) if n not in (truth, twist)]
    else:
        truth, twist = real["thing"], odd["thing"]
        seen = {i["thing"] for i in shelf} | {i["thing"] for i in copy}
        if kind == "place":
            text = f"What was at the {place_name(slot, cols)}?"
            others = [t for t in seen if t not in (truth, twist)]
        else:
            text = "Which of these was on the shelf?"
            others = [t for t in THINGS if t not in seen]
    # sorted first: a set has no fixed order, and a seeded game must repeat.
    others = rng.sample(sorted(others), min(len(others), 4 - len({truth, twist})))
    values = [*dict.fromkeys((truth, twist)), *others]
    values = sorted(values) if kind == "count" else rng.sample(values, len(values))
    return {
        "kind": kind, "text": text,
        "thing": real["thing"] if kind in ("colour", "count") else None,
        "options": [_option("thing" if kind == "place" else kind, v) for v in values],
        "truth": str(truth), "copy": str(twist),
    }


def make_questions(rng, shelf, copy, changes, cols) -> list[dict]:
    """One question on each change, and the rest on details nobody touched."""
    questions = [ask(rng, c["kind"], c["slots"][0], shelf, copy, cols) for c in changes]
    touched = {slot for c in changes for slot in c["slots"]}
    calm = [s for s in range(len(shelf)) if s not in touched] or [
        s for s in range(len(shelf)) if shelf[s] == copy[s]]
    # Different kinds first, so a round is not four colours in a row.
    plan = [(kind, slot) for slot in calm for kind in KINDS]
    rng.shuffle(plan)
    used = {q["kind"] for q in questions}
    plan.sort(key=lambda p: p[0] in used)
    for kind, slot in plan:
        if len(questions) == QUESTIONS:
            break
        fresh = ask(rng, kind, slot, shelf, copy, cols)
        if any(q["text"] == fresh["text"] for q in questions):
            continue
        questions.append(fresh)
    rng.shuffle(questions)
    return questions


def describe(change: dict, shelf: list[dict], copy: list[dict], cols: int) -> str:
    """What was altered, in words, for the reveal."""
    slot = change["slots"][0]
    real, odd = shelf[slot], copy[slot]
    if change["kind"] == "colour":
        return f"{THINGS[real['thing']]}: {real['colour']} became {odd['colour']}"
    if change["kind"] == "count":
        return f"{THINGS[real['thing']]}: {real['count']} became {odd['count']}"
    if change["kind"] == "thing":
        return f"{THINGS[real['thing']]} became {THINGS[odd['thing']].lower()}"
    other = shelf[change["slots"][1]]
    return f"{THINGS[real['thing']]} and {THINGS[other['thing']].lower()} swapped places"


class AlteredMemoryEngine(RoundBasedEngine):
    """ready -> look -> (ask -> compare) x 4 -> vote -> reveal."""

    game_id = "altered_memory"
    min_players = 3
    max_players = ROOM_CAP
    total_rounds = 3
    first_phase = "ready"
    phase_seconds = {"ready": 4, "ask": 14, "compare": 7, "vote": 45, "reveal": 16}
    early_phases = ("ask", "vote")
    late_join = True

    #: Answering as your own copy showed it. The altered player is judged by
    #: theirs: they are remembering well, only something else.
    TRUE_POINTS = 50
    SPOT_POINTS = 200
    #: Working out that it was you is the hardest call in the game.
    OWN_UP_POINTS = 300

    def __init__(self, room, broadcaster):
        super().__init__(room, broadcaster)
        self.level = LEVELS[options.get(room, "level") or "normal"]
        self.phase_seconds = {**self.phase_seconds, "look": self.level["look"]}
        self.rng = random.Random()
        self.shelf: list[dict] = []
        self.copy: list[dict] = []
        self.changes: list[dict] = []
        self.questions: list[dict] = []
        self.question_index = 0
        self.altered: str | None = None
        #: Everyone who saw this round's shelf, by name (a leaver keeps theirs).
        self.lookers: dict[str, str] = {}
        self.answers: list[dict[str, str]] = []
        self.votes: dict[str, str] = {}
        self.remembered: dict[str, int] = {}
        self.caught: dict[str, int] = {}
        self.round_points: dict[str, int] = {}

    # ---- the round ---------------------------------------------------------

    @property
    def bot_step(self):
        return self.question_index

    def start_round(self):
        cols = self.level["cols"]
        self.shelf = make_shelf(self.rng, self.level["rows"] * cols)
        self.copy, self.changes = alter(self.rng, self.shelf)
        self.questions = make_questions(self.rng, self.shelf, self.copy, self.changes, cols)
        self.question_index = 0
        self.answers = []
        self.votes = {}
        self.round_points = {}
        self.altered = None
        self.lookers = {}
        super().start_round()

    def begin_phase(self, phase):
        self.submissions = {}
        if phase == "look":
            self._deal()
        elif phase == "ask":
            self.answers.append({})

    def _deal(self):
        """Who sees which copy, settled as the shelf goes up. Anyone can be the
        altered one, even twice running: a rule against it would tell the table
        who it cannot be. Only a person, never a bot, while there is one."""
        seated = self.active_players()
        self.lookers = {p.id: p.name for p in seated}
        people = [p.id for p in seated if not p.is_bot] or list(self.lookers)
        if people:
            self.altered = self.rng.choice(people)

    def question(self) -> dict | None:
        if self.phase in ("ask", "compare"):
            return self.questions[self.question_index]
        return None

    def everyone_submitted(self):
        """Everyone here who saw the shelf; a latecomer has nothing to answer."""
        waiting = [p for p in self.active_players() if p.id in self.lookers]
        return bool(waiting) and all(p.id in self.submissions for p in waiting)

    def handle_action(self, player_id, action, data):
        if self._finished or player_id not in self.lookers:
            return
        if action == "answer" and self.phase == "ask":
            choice = data.get("option")
            if player_id in self.submissions or choice not in [o["id"] for o in self.question()["options"]]:
                return
            self.submissions[player_id] = choice
            self.answers[-1][player_id] = choice
        elif action == "vote" and self.phase == "vote":
            target = data.get("targetID")
            if isinstance(target, str) and target in self.lookers:
                self.votes[player_id] = target
                self.submissions[player_id] = target

    def on_player_leave(self, player_id):
        super().on_player_leave(player_id)
        if self.phase == "vote" and self.has_left(player_id):
            self.votes.pop(player_id, None)

    def resolve_phase(self, phase):
        if phase == "ready":
            return "look"
        if phase == "look":
            return "ask"
        if phase == "ask":
            return "compare"
        if phase == "compare":
            if self.question_index + 1 < len(self.questions):
                self.question_index += 1
                return "ask"
            return "vote"
        if phase == "vote":
            self._score()
            return "reveal"
        return None

    def _score(self):
        for question, given in zip(self.questions, self.answers):
            for pid, choice in given.items():
                if choice == question["copy" if pid == self.altered else "truth"]:
                    self.remembered[pid] = self.remembered.get(pid, 0) + 1
                    self._give(pid, self.TRUE_POINTS)
        for pid, target in self.votes.items():
            if target == self.altered:
                self.caught[pid] = self.caught.get(pid, 0) + 1
                self._give(pid, self.OWN_UP_POINTS if pid == self.altered else self.SPOT_POINTS)

    def _give(self, player_id, points):
        self.round_points[player_id] = self.round_points.get(player_id, 0) + points
        self.award(player_id, points)

    # ---- what the screens see ----------------------------------------------

    def _round_view(self) -> dict:
        """The part that is the same on every screen. It says whose copy was
        altered, and what the right answers were, only at the reveal."""
        question = self.question()
        view = {
            "cols": self.level["cols"],
            "questionNumber": self.question_index + 1,
            "questionCount": len(self.questions),
            "question": question and {k: question[k] for k in ("text", "kind", "thing", "options")},
            "said": None,
            "reveal": None,
        }
        if self.phase == "compare":
            given = self.answers[-1]
            view["said"] = {
                option["id"]: [name for pid, name in self.lookers.items() if given.get(pid) == option["id"]]
                for option in question["options"]}
        if self.phase == "reveal" and self.altered:
            cols = self.level["cols"]
            view["reveal"] = {
                "alteredID": self.altered,
                "alteredName": self.lookers[self.altered],
                "shelf": self.shelf,
                "copy": self.copy,
                "changedSlots": sorted({slot for c in self.changes for slot in c["slots"]}),
                "changes": [describe(c, self.shelf, self.copy, cols) for c in self.changes],
                "ownedUp": self.votes.get(self.altered) == self.altered,
                "spottedBy": [name for pid, name in self.lookers.items()
                              if pid != self.altered and self.votes.get(pid) == self.altered],
                "votes": self._tally(),
            }
        return view

    def _tally(self) -> list[dict]:
        counts: dict[str, int] = {}
        for target in self.votes.values():
            counts[target] = counts.get(target, 0) + 1
        return [{"id": pid, "name": self.lookers[pid], "votes": n}
                for pid, n in sorted(counts.items(), key=lambda kv: -kv[1])]

    def public_state(self):
        state = self.base_public()
        state.update(self._round_view())
        return state

    def private_state(self, player_id):
        state = self.base_private(player_id)
        state.update(self._round_view())
        playing = player_id in self.lookers
        answers = self.answers[-1] if self.answers and self.phase in ("ask", "compare") else {}
        state.update({
            "totalRounds": self.total_rounds,
            # Only while the shelf is up, and nothing on the phone says whose
            # copy is which: the altered player finds out with everybody else.
            "shelf": ((self.copy if player_id == self.altered else self.shelf)
                      if self.phase == "look" and playing else None),
            "isPlaying": playing or self.phase == "ready",
            "myAnswer": answers.get(player_id),
            "myVote": self.votes.get(player_id),
            "wasMine": self.phase == "reveal" and player_id == self.altered,
            "myPoints": self.round_points.get(player_id, 0),
            "suspects": ([{"id": pid, "name": name, "isMe": pid == player_id}
                          for pid, name in self.lookers.items()] if self.phase == "vote" else []),
        })
        return state

    def results(self):
        rows = super().results()
        for row in rows:
            pid = row["playerID"]
            row["detail"] = f"{self.remembered.get(pid, 0)} remembered, {self.caught.get(pid, 0)} caught"
        return rows


ENGINES = {"altered_memory": AlteredMemoryEngine}
