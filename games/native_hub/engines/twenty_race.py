"""20 Questions, race mode: the TV holds the secret, every phone asks at once.

Picked with the "Race" mode in the 20 Questions lobby. Nobody has to sit out
as the Answerer: an AI answers every yes or no question (games/twenty_ai.py),
every question and answer scrolls up the TV, and the first phone to type the
right guess wins the round.

Round flow:
  intro  -- the TV shows the category.
  race   -- each phone may ask up to ``QUESTIONS_PER_PLAYER`` questions; the
            AI answers within a second or two. Anyone can guess at any time;
            a wrong guess locks that phone out of guessing for a few seconds.
  reveal -- the TV shows the secret and who got it.
"""

from __future__ import annotations

import re
import threading
import time

from games import content_service as cs
from games import twenty_ai
from games.native_hub.engine import ROOM_CAP
from games.native_hub.engines._bases import RoundBasedEngine
from games.native_hub.engines.talk import TWENTY_CATEGORY_LABELS, twenty_guess_matches

QUESTIONS_PER_PLAYER = 10
QUESTION_MAX_LEN = 80
ASK_GAP_SECONDS = 2.0
WRONG_GUESS_LOCK_SECONDS = 5.0
MAX_WRONG_GUESSES = 3
WIN_POINTS = 300
#: The winner also scores this much for each question they did NOT need.
POINTS_PER_SPARE_QUESTION = 20
FEED_SIZE = 8


class TwentyRaceEngine(RoundBasedEngine):
    game_id = "twenty_questions"
    min_players = 2
    max_players = ROOM_CAP
    total_rounds = 3
    rounds_adjustable = False
    first_phase = "intro"
    phase_seconds = {"intro": 6, "race": 150, "reveal": 10}

    #: Set False in tests to answer on the calling thread.
    background = True

    def __init__(self, room, broadcaster):
        super().__init__(room, broadcaster)
        self.category = ""
        self.secret = ""
        self.used: set[str] = set()
        self.asks: list[dict] = []
        self.asked: dict[str, int] = {}
        self.last_ask: dict[str, float] = {}
        self.wrong: dict[str, int] = {}
        self.locked_until: dict[str, float] = {}
        self.solver: str | None = None
        self.round_token = 0
        self.answerer = twenty_ai.answer_or_none

    # ---- rounds --------------------------------------------------------------

    def begin_phase(self, phase):
        if phase == "intro":
            got = cs.pick_one(self.room, "twenty_thing", avoid=self.used)
            self.category, self.secret = got if got else ("animals", "Elephant")
            self.used.add(cs.norm_key(self.secret))
            self.asks, self.asked, self.last_ask = [], {}, {}
            self.wrong, self.locked_until = {}, {}
            self.solver = None
            self.round_token += 1

    def resolve_phase(self, phase):
        if phase == "intro":
            return "race"
        if phase == "race":
            return "reveal"
        return None

    # ---- actions -------------------------------------------------------------

    def handle_action(self, player_id, action, data):
        if self._finished or self.phase != "race" or self.room.player(player_id) is None:
            return
        data = data if isinstance(data, dict) else {}
        if action == "ask":
            self._ask(player_id, data.get("text"))
        elif action == "guess":
            self._guess(player_id, data.get("text"))

    def _ask(self, player_id, text):
        if not isinstance(text, str):
            return
        text = " ".join(text.split())[:QUESTION_MAX_LEN]
        now = time.time()
        if (len(text) < 3 or self.asked.get(player_id, 0) >= QUESTIONS_PER_PLAYER
                or now - self.last_ask.get(player_id, 0.0) < ASK_GAP_SECONDS):
            return
        named = re.sub(r"^is it\s+", "", text.rstrip("? "), flags=re.IGNORECASE)
        if twenty_guess_matches(named, self.secret):
            # "Is it a frog?" counts as a guess. Guess the thing, not the
            # sentence: that never matched, so being right cost a guess.
            self._guess(player_id, named)
            return
        self.asked[player_id] = self.asked.get(player_id, 0) + 1
        self.last_ask[player_id] = now
        entry = {"id": len(self.asks) + 1, "playerID": player_id,
                 "name": self.player_name(player_id), "question": text, "answer": None}
        self.asks.append(entry)
        token, secret, category = self.round_token, self.secret, self.category_label

        def work():
            answer = self.answerer(secret, category, text)
            with self.room.lock:
                if self.round_token != token:
                    return
                if answer is None:
                    # The answerer could not be reached: that is not the
                    # player's fault, so the question is not used up.
                    entry["answer"], entry["failed"] = "unsure", True
                    self.asked[player_id] = max(0, self.asked.get(player_id, 0) - 1)
                else:
                    entry["answer"] = answer

        if self.background:
            threading.Thread(target=work, daemon=True, name="twenty-ai").start()
        else:
            work()

    def _guess(self, player_id, text):
        if not isinstance(text, str) or self.solver:
            return
        now = time.time()
        if now < self.locked_until.get(player_id, 0.0) or self.wrong.get(player_id, 0) >= MAX_WRONG_GUESSES:
            return
        if twenty_guess_matches(text, self.secret):
            self.solver = player_id
            spare = QUESTIONS_PER_PLAYER - self.asked.get(player_id, 0)
            self.award(player_id, WIN_POINTS + POINTS_PER_SPARE_QUESTION * spare)
            self.enter_phase("reveal")
        else:
            self.wrong[player_id] = self.wrong.get(player_id, 0) + 1
            self.locked_until[player_id] = now + WRONG_GUESS_LOCK_SECONDS

    # ---- state ---------------------------------------------------------------

    @property
    def category_label(self) -> str:
        return TWENTY_CATEGORY_LABELS.get(self.category, self.category.title())

    def public_state(self):
        state = self.base_public()
        state.update({
            "mode": "race",
            "category": self.category_label,
            "feed": [dict(a) for a in self.asks[-FEED_SIZE:]],
            "questionsAsked": len(self.asks),
            "secret": self.secret if self.phase == "reveal" else None,
            "solverName": self.player_name(self.solver) if self.solver else None,
        })
        return state

    def private_state(self, player_id):
        state = self.base_private(player_id)
        now = time.time()
        state.update({
            "mode": "race",
            "category": self.category_label,
            "questionsLeft": max(0, QUESTIONS_PER_PLAYER - self.asked.get(player_id, 0)),
            "canAsk": self.phase == "race" and self.asked.get(player_id, 0) < QUESTIONS_PER_PLAYER,
            "canGuess": (self.phase == "race" and not self.solver
                         and self.wrong.get(player_id, 0) < MAX_WRONG_GUESSES),
            "guessLockedFor": max(0, int(round(self.locked_until.get(player_id, 0.0) - now))),
            "guessesLeft": max(0, MAX_WRONG_GUESSES - self.wrong.get(player_id, 0)),
            "myAsks": [dict(a) for a in self.asks if a["playerID"] == player_id][-5:],
            "feed": [dict(a) for a in self.asks[-FEED_SIZE:]],
            "secret": self.secret if self.phase == "reveal" else None,
            "solverName": self.player_name(self.solver) if self.solver else None,
            "iSolved": self.solver == player_id,
        })
        return state


ENGINES: dict = {}       # reached through TwentyQuestionsEngine's "Race" mode
