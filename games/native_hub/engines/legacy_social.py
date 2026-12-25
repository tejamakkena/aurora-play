"""Social-deduction and trivia engines ported from the browser catalog.

Mafia ports role assignment and win-condition checking from
games/mafia/game_logic.py:MafiaGame, collapsed from its five phases
(lobby/night/day/voting/finished) to the two phases MafiaBoardState/
MafiaControllerView actually know about (day/night) -- discussion and
voting both happen inside the "day" phase on the TV, so there's no
separate voting phase to preserve in the native contract. Raja Mantri
ports role assignment and scoring straight from
games/raja_mantri/socket_events.py. Trivia's question bank lives here;
the game-show engine that plays it is in trivia_show.py (re-exported below),
built to TVTriviaBoardView/TriviaControllerView's contract.
"""

import random
import time

from games.native_hub import options
from games.native_hub.engine import NativeGameEngine, ROOM_CAP

# ---------------------------------------------------------------------------
# Mafia -- verified against MafiaBoardState/MafiaControllerView. Role names
# follow the Swift side (`"mafia"`, `"sheriff"`, `"doctor"`, default/"town"),
# not the browser's Role enum (which used "detective").
# ---------------------------------------------------------------------------


class MafiaEngine(NativeGameEngine):
    game_id = "mafia"
    min_players = 5
    max_players = ROOM_CAP

    #: The day is for arguing, so a bigger table gets a longer one: this much
    #: for five, and a little more for each extra living player.
    DAY_SECONDS = 60
    DAY_SECONDS_EACH = 10
    DAY_SECONDS_MAX = 180
    NIGHT_SECONDS = 30
    #: Ghosts (eliminated players) keep playing: during the day they bet on
    #: who gets voted out, and they can send reactions to the TV.
    GHOST_REACTIONS = ("spooky", "sus", "laugh")
    GHOST_REACT_GAP = 0.6

    def __init__(self, room, broadcaster):
        super().__init__(room, broadcaster)
        self.roles: dict[str, str] = {}
        self.alive: dict[str, bool] = {}
        self.phase = "night"
        self.round = 1
        self.deadline = 0.0
        self.night_actions: dict[str, dict] = {}
        self.day_votes: dict[str, str] = {}
        self.investigate_results: dict[str, str] = {}
        self.investigate_is_mafia: dict[str, bool] = {}
        self.last_eliminated: str | None = None
        #: Who the Doctor saved last night. They cannot be saved again tonight,
        #: or one patient (often the Doctor) could never be killed.
        self.last_saved: str | None = None
        self.last_day_tie = False
        self.winner: str | None = None
        self._finished = False
        self.ghost_bets: dict[str, str] = {}        # ghost -> who they think goes today
        self.ghost_points: dict[str, int] = {}
        self.ghost_last: dict | None = None
        self.ghost_reactions: dict[str, int] = {k: 0 for k in self.GHOST_REACTIONS}
        self.ghost_react_seq = 0
        self._ghost_react_at: dict[str, float] = {}

    def start(self, players):
        ids = [p.id for p in players]
        random.shuffle(ids)
        n = len(ids)
        num_mafia = max(1, n // 4)
        roles = ["mafia"] * num_mafia + ["doctor", "sheriff"] + ["villager"] * (n - num_mafia - 2)
        for pid, role in zip(ids, roles):
            self.roles[pid] = role
            self.alive[pid] = True
        self.deadline = time.time() + self.NIGHT_SECONDS

    def seconds_left(self):
        return max(0, int(round(self.deadline - time.time()))) if self.deadline else 0

    def _alive_ids(self):
        return [pid for pid, ok in self.alive.items() if ok]

    def _ghost_action(self, player_id, action, data):
        """Eliminated players: a day bet, or a reaction on the TV."""
        if player_id not in self.alive or self.alive[player_id]:
            return
        if action == "ghost_bet" and self.phase == "day":
            target = data.get("targetID")
            if isinstance(target, str) and self.alive.get(target):
                self.ghost_bets[player_id] = target
        elif action == "ghost_react":     # not a bet cast at night
            kind = data.get("kind")
            now = time.time()
            if kind in self.GHOST_REACTIONS and now - self._ghost_react_at.get(player_id, 0.0) >= self.GHOST_REACT_GAP:
                self._ghost_react_at[player_id] = now
                self.ghost_reactions[kind] += 1
                self.ghost_react_seq += 1

    def handle_action(self, player_id, action, data):
        if self._finished:
            return
        if action in ("ghost_bet", "ghost_react"):
            self._ghost_action(player_id, action, data)
            return
        if not self.alive.get(player_id):
            return
        role = self.roles.get(player_id)
        target = data.get("targetID")
        if not isinstance(target, str):
            target = None

        if self.phase == "night":
            if action == "eliminate" and role == "mafia" and target in self.alive and self.alive[target]:
                self.night_actions[player_id] = {"action": "eliminate", "target": target}
            elif (action == "save" and role == "doctor" and target in self.alive
                    and self.alive[target] and target != self.last_saved):
                self.night_actions[player_id] = {"action": "save", "target": target}
            elif action == "investigate" and role == "sheriff" and target in self.alive and self.alive[target]:
                if player_id in self.night_actions:
                    return                      # one investigation per night
                self.night_actions[player_id] = {"action": "investigate", "target": target}
                is_mafia = self.roles.get(target) == "mafia"
                name = self.player_name(target)
                self.investigate_results[player_id] = (
                    f"{name} is Mafia!" if is_mafia else f"{name} is not Mafia.")
                self.investigate_is_mafia[player_id] = is_mafia
            if self._night_done():
                self._resolve_phase()
        else:                             # "day"
            if action == "vote" and target in self.alive and self.alive[target]:
                self.day_votes[player_id] = target
                if self._everyone_voted():
                    self._resolve_phase()

    def _everyone_voted(self):
        """Every living player at the table has voted (never on a phone
        that has been gone too long to wait for)."""
        here = [pid for pid in self._alive_ids()
                if (p := self.room.player(pid)) is not None and p.present]
        return bool(here) and all(pid in self.day_votes for pid in here)

    def _day_seconds(self):
        extra = max(0, len(self._alive_ids()) - 5) * self.DAY_SECONDS_EACH
        return min(self.DAY_SECONDS + extra, self.DAY_SECONDS_MAX)

    def on_player_leave(self, player_id):
        """Someone who walks out is out of the story. Left standing, a missing
        Mafia member could neither be waited for nor easily found."""
        if self._finished or not self.has_left(player_id) or not self.alive.get(player_id):
            return
        self.alive[player_id] = False
        self.night_actions.pop(player_id, None)
        self.day_votes = {v: t for v, t in self.day_votes.items() if player_id not in (v, t)}
        self._check_winner()

    def _night_done(self):
        """Every living special role has acted -- no need to wait the clock out."""
        for pid in self._alive_ids():
            if self.roles[pid] in ("mafia", "doctor", "sheriff") and pid not in self.night_actions:
                player = self.room.player(pid)
                if player is not None and player.present and not player.is_bot:
                    return False
        return True

    def tick(self, dt):
        if self._finished:
            return
        if self.deadline and time.time() >= self.deadline:
            self._resolve_phase()
        elif self.phase == "day" and self.day_votes and self._everyone_voted():
            self._resolve_phase()       # the last person we waited for has gone

    def _resolve_phase(self):
        if self.phase == "night":
            self._resolve_night()
            if self._check_winner():
                return
            self.phase = "day"
            self.day_votes = {}
            self.deadline = time.time() + self._day_seconds()
        else:
            self._resolve_day()
            if self._check_winner():
                return
            self.phase = "night"
            self.round += 1
            self.night_actions = {}
            self.deadline = time.time() + self.NIGHT_SECONDS

    def _resolve_night(self):
        kills: dict[str, int] = {}
        saved = None
        for pid, act in self.night_actions.items():
            if act["action"] == "eliminate":
                kills[act["target"]] = kills.get(act["target"], 0) + 1
            elif act["action"] == "save":
                saved = act["target"]
        self.last_saved = saved
        self.last_eliminated = None
        if kills:
            victim = max(kills, key=kills.get)
            if victim != saved:
                self.alive[victim] = False
                self.last_eliminated = self.player_name(victim)

    def _resolve_day(self):
        self.last_eliminated = None
        self.last_day_tie = False
        if self.day_votes:
            counts: dict[str, int] = {}
            for target in self.day_votes.values():
                counts[target] = counts.get(target, 0) + 1
            top = max(counts.values())
            leaders = [t for t, c in counts.items() if c == top]
            if len(leaders) > 1:
                self.last_day_tie = True        # a tied vote spares everyone
                self._settle_ghost_bets(None)
                return
            eliminated = leaders[0]
            self.alive[eliminated] = False
            self.last_eliminated = self.player_name(eliminated)
            self._settle_ghost_bets(eliminated)
            return
        self._settle_ghost_bets(None)

    def _settle_ghost_bets(self, out_id):
        right = [g for g, t in self.ghost_bets.items() if out_id and t == out_id]
        for g in right:
            self.ghost_points[g] = self.ghost_points.get(g, 0) + 1
        if self.ghost_bets:
            self.ghost_last = {"day": self.round, "count": len(self.ghost_bets),
                               "right": [self.player_name(g) for g in right]}
        self.ghost_bets = {}

    def _check_winner(self):
        alive_mafia = [pid for pid in self._alive_ids() if self.roles[pid] == "mafia"]
        alive_others = [pid for pid in self._alive_ids() if self.roles[pid] != "mafia"]
        if not alive_mafia:
            self.winner = "villagers"
        elif len(alive_mafia) >= len(alive_others):
            self.winner = "mafia"
        else:
            return False
        self._finished = True
        for pid in self.roles:
            on_winning_team = (self.roles[pid] == "mafia") == (self.winner == "mafia")
            self.show_score(pid, 1000 if on_winning_team else 0)
        return True

    def _vote_tally_by_name(self):
        counts: dict[str, int] = {}
        for target in self.day_votes.values():
            name = self.player_name(target)
            counts[name] = counts.get(name, 0) + 1
        return counts

    def public_state(self):
        return {
            "phase": self.phase,
            "round": self.round,
            "secondsLeft": self.seconds_left(),
            "lastEliminated": self.last_eliminated,
            "lastDayTie": self.last_day_tie,
            "votes": self._vote_tally_by_name(),
            "players": [
                {"id": p.id, "name": p.name, "isAlive": self.alive.get(p.id, True),
                 # The dead show their card; at the end everybody does.
                 "revealedRole": (self.roles.get(p.id)
                                  if self._finished or not self.alive.get(p.id, True) else None)}
                for p in self.room.players
            ],
            "winner": self.winner,
            # Ghosts: counts only, so a dead sheriff can't point at anyone.
            "ghostBets": len(self.ghost_bets),
            "ghostLast": dict(self.ghost_last) if self.ghost_last else None,
            "ghostReactions": dict(self.ghost_reactions),
            "ghostReactSeq": self.ghost_react_seq,
        }

    def _cannot_pick(self, player_id):
        """Left off this phone's list tonight: the Doctor's last patient."""
        if self.phase == "night" and self.roles.get(player_id) == "doctor":
            return self.last_saved
        return None

    def private_state(self, player_id):
        return {
            "myID": player_id,
            "role": self.roles.get(player_id, "villager"),
            "phase": self.phase,
            "isAlive": self.alive.get(player_id, True),
            "secondsLeft": self.seconds_left(),
            "players": [
                {"id": p.id, "name": p.name, "isAlive": self.alive.get(p.id, True)}
                for p in self.room.players if p.id != self._cannot_pick(player_id)
            ],
            "myVote": self.day_votes.get(player_id),
            "myNightTarget": (self.night_actions.get(player_id) or {}).get("target"),
            "investigateResult": self.investigate_results.get(player_id),
            "investigateIsMafia": self.investigate_is_mafia.get(player_id),
            # Mafia members know each other; nobody else sees this.
            "mafiaTeam": ([self.player_name(pid) for pid, r in self.roles.items()
                           if r == "mafia" and pid != player_id]
                          if self.roles.get(player_id) == "mafia" else []),
            "isGhost": player_id in self.alive and not self.alive[player_id],
            "ghostBet": self.ghost_bets.get(player_id),
            "ghostPoints": self.ghost_points.get(player_id, 0),
        }

    def is_over(self):
        return self._finished

    def results(self):
        return self.ranked_results({p.id: p.score for p in self.room.players})


# ---------------------------------------------------------------------------
# Raja Mantri -- verified against RajaMantriState/RajaMantriControllerView.
# Scoring ported from games/raja_mantri/socket_events.py:handle_guess.
# ---------------------------------------------------------------------------


class RajaMantriEngine(NativeGameEngine):
    game_id = "raja_mantri"
    min_players = 4
    max_players = 4

    REVEAL_SECONDS = 6
    GUESS_SECONDS = 45          # an idle Sipahi lets the Chor escape

    def __init__(self, room, broadcaster):
        super().__init__(room, broadcaster)
        self.order: list[str] = []
        self.total_rounds = options.explicit_rounds(room) or 4
        self.rajas: list[str] = []          # who is still to be the Raja
        self.round = 0
        self.phase = "guess"
        self.roles: dict[str, str] = {}
        self.chor_id: str | None = None
        self.sipahi_id: str | None = None
        self.accused_id: str | None = None
        self.round_result: str | None = None
        self.reveal_until = 0.0
        self._finished = False

    def start(self, players):
        self.order = [p.id for p in players]
        self.round = 0
        self._deal_round()

    def _deal_round(self):
        self.round += 1
        # The Raja's 1000 comes with the card, so everyone gets it equally
        # often. The Raja is the one role the table can see, so taking turns
        # at it gives nothing away; the hidden three stay a blind deal.
        if not self.rajas:
            self.rajas = random.sample(self.order, len(self.order))
        raja = self.rajas.pop()
        hidden = random.sample(["Mantri", "Chor", "Sipahi"], 3)
        self.roles = {pid: "Raja" if pid == raja else hidden.pop() for pid in self.order}
        self.chor_id = next(pid for pid, r in self.roles.items() if r == "Chor")
        self.sipahi_id = next(pid for pid, r in self.roles.items() if r == "Sipahi")
        self.accused_id = None
        self.round_result = None
        self.phase = "guess"
        self.guess_deadline = time.time() + self.GUESS_SECONDS

    def handle_action(self, player_id, action, data):
        if self._finished or action != "accuse" or self.phase != "guess":
            return
        if player_id != self.sipahi_id:
            return
        target = data.get("targetID")
        if not isinstance(target, str):
            target = None
        if target not in self.roles or target == player_id or self.roles[target] == "Raja":
            return                      # the Raja is known; it is never them
        self._resolve_accusation(target)

    def _resolve_accusation(self, target):
        self.accused_id = target
        is_correct = target == self.chor_id
        awards = {
            self.sipahi_id: 500 if is_correct else 0,
            self.chor_id: 0 if is_correct else 500,
        }
        for pid, role in self.roles.items():
            if role == "Raja":
                awards[pid] = 1000
            elif role == "Mantri":
                awards[pid] = 800
        for pid, amount in awards.items():
            self.add_score(pid, amount)

        chor_name = self.player_name(self.chor_id)
        sipahi_name = self.player_name(self.sipahi_id)
        if target is None:
            self.round_result = f"{sipahi_name} ran out of time! {chor_name} got away!"
        else:
            self.round_result = (
                f"{sipahi_name} correctly caught {chor_name}!" if is_correct
                else f"{sipahi_name} guessed wrong! {chor_name} got away!")
        self.phase = "reveal"
        self.reveal_until = time.time() + self.REVEAL_SECONDS

    def tick(self, dt):
        if self._finished:
            return
        if self.phase == "guess":
            if (time.time() >= getattr(self, "guess_deadline", float("inf"))
                    or self.has_left(self.sipahi_id)):
                self._resolve_accusation(None)      # time up: nobody caught
            return
        if self.phase != "reveal" or time.time() < self.reveal_until:
            return
        if self.round >= self.total_rounds:
            self._finished = True
        else:
            self._deal_round()

    def public_state(self):
        revealed = self.phase == "reveal"
        return {
            "round": self.round,
            "phase": self.phase,
            "roundResult": self.round_result,
            "totalRounds": self.total_rounds,
            "secondsLeft": (max(0, int(round(self.guess_deadline - time.time())))
                            if self.phase == "guess" else 0),
            "sipahiName": self.player_name(self.sipahi_id) if self.sipahi_id else "",
            "players": [
                {"id": pid, "name": self.player_name(pid),
                 # As at the table: the Raja declares, the rest keep quiet. It
                 # leaves the Sipahi two faces to read instead of a blind
                 # guess between three.
                 "role": (self.roles.get(pid)
                          if revealed or self.roles.get(pid) == "Raja" else None),
                 "isAccused": pid == self.accused_id}
                for pid in self.order
            ],
        }

    def private_state(self, player_id):
        player = self.room.player(player_id)
        return {
            "role": self.roles.get(player_id, ""),
            "phase": self.phase,
            # Who can be accused: not the Raja, who has declared, or yourself.
            "players": [{"id": pid, "name": self.player_name(pid)} for pid in self.order
                        if pid != player_id and self.roles.get(pid) != "Raja"],
            "score": player.score if player else 0,
            "hasGuessed": self.accused_id is not None,
            "round": self.round,
            "totalRounds": self.total_rounds,
            "secondsLeft": (max(0, int(round(self.guess_deadline - time.time())))
                            if self.phase == "guess" else 0),
            "sipahiName": self.player_name(self.sipahi_id) if self.sipahi_id else "",
        }

    def is_over(self):
        return self._finished

    def results(self):
        return self.ranked_results({p.id: p.score for p in self.room.players})


# ---------------------------------------------------------------------------
# Trivia -- no reusable server logic in games/trivia (it calls a Gemini API
# for questions); question bank and round loop are original, built to
# TVTriviaBoardView/TriviaControllerView's contract.
# ---------------------------------------------------------------------------

TRIVIA_QUESTIONS = [
    ("Science", "What planet is known as the Red Planet?",
     ["Mars", "Venus", "Jupiter", "Saturn"], 0),
    ("Science", "What gas do plants absorb from the atmosphere?",
     ["Oxygen", "Carbon Dioxide", "Nitrogen", "Hydrogen"], 1),
    ("Geography", "What is the longest river in the world?",
     ["Amazon", "Nile", "Yangtze", "Mississippi"], 1),
    ("Geography", "Which country has the most population?",
     ["USA", "Indonesia", "India", "Brazil"], 2),
    ("History", "In what year did World War II end?",
     ["1943", "1945", "1947", "1950"], 1),
    ("History", "Who was the first President of the United States?",
     ["Lincoln", "Jefferson", "Washington", "Adams"], 2),
    ("Sports", "How many players are on a football (soccer) team on the field?",
     ["9", "10", "11", "12"], 2),
    ("Sports", "In which sport would you perform a slam dunk?",
     ["Tennis", "Basketball", "Golf", "Cricket"], 1),
    ("Movies", "Which movie features a character named Jack Dawson?",
     ["Titanic", "Avatar", "Inception", "Gladiator"], 0),
    ("Music", "How many strings does a standard guitar have?",
     ["4", "5", "6", "7"], 2),
    ("General", "What is the capital of Japan?",
     ["Seoul", "Beijing", "Tokyo", "Bangkok"], 2),
    ("General", "How many continents are there on Earth?",
     ["5", "6", "7", "8"], 2),
    ("Science", "What is the chemical symbol for gold?",
     ["Au", "Ag", "Gd", "Go"], 0),
    ("Science", "What force pulls objects toward the Earth?",
     ["Magnetism", "Gravity", "Friction", "Tension"], 1),
    ("Geography", "Mount Everest is located in which mountain range?",
     ["Andes", "Alps", "Himalayas", "Rockies"], 2),
    # --- Science -----------------------------------------------------------
    ("Science", "What is the chemical symbol for silver?",
     ["Au", "Ag", "Si", "Pt"], 1),
    ("Science", "What is H2O commonly known as?",
     ["Hydrogen", "Water", "Salt", "Oxygen"], 1),
    ("Science", "Which organelle is known as the powerhouse of the cell?",
     ["Nucleus", "Ribosome", "Mitochondria", "Chloroplast"], 2),
    ("Science", "What is the boiling point of water at sea level?",
     ["90C", "100C", "110C", "120C"], 1),
    ("Science", "Which planet is the largest in our solar system?",
     ["Earth", "Saturn", "Jupiter", "Neptune"], 2),
    ("Science", "Which blood cells carry oxygen around the body?",
     ["White blood cells", "Red blood cells", "Platelets", "Plasma cells"], 1),
    ("Science", "What is the hardest natural substance on Earth?",
     ["Quartz", "Diamond", "Titanium", "Obsidian"], 1),
    ("Science", "Photosynthesis happens in which part of a plant cell?",
     ["Nucleus", "Chloroplast", "Cell wall", "Vacuole"], 1),
    ("Science", "How many bones are in the adult human body?",
     ["186", "206", "226", "256"], 1),
    ("Science", "What gas makes up most of the Earth's atmosphere?",
     ["Oxygen", "Carbon dioxide", "Nitrogen", "Helium"], 2),
    ("Science", "Which vitamin is produced when skin is exposed to sunlight?",
     ["Vitamin A", "Vitamin C", "Vitamin D", "Vitamin K"], 2),
    ("Science", "What is the center of an atom called?",
     ["Electron", "Nucleus", "Proton shell", "Neutron cloud"], 1),
    ("Science", "Which metal is liquid at room temperature?",
     ["Iron", "Mercury", "Lead", "Aluminium"], 1),
    ("Science", "About how long does light take to travel from the Sun to the Earth?",
     ["8 seconds", "8 minutes", "8 hours", "8 days"], 1),
    ("Science", "Which scientist developed the theory of relativity?",
     ["Isaac Newton", "Galileo Galilei", "Albert Einstein", "Charles Darwin"], 2),
    ("Science", "What is the pH of pure water?",
     ["0", "7", "14", "5"], 1),
    ("Science", "Which part of the human brain is mainly responsible for balance?",
     ["Cerebrum", "Cerebellum", "Brain stem", "Hippocampus"], 1),
    ("Science", "What type of energy is stored in a battery?",
     ["Kinetic", "Thermal", "Chemical", "Nuclear"], 2),
    ("Science", "Which element has the chemical symbol 'O'?",
     ["Gold", "Oxygen", "Osmium", "Silver"], 1),
    ("Science", "How many legs does a spider have?",
     ["6", "8", "10", "12"], 1),
    ("Science", "What is the study of earthquakes called?",
     ["Geology", "Seismology", "Meteorology", "Volcanology"], 1),
    ("Science", "Which planet has the most confirmed moons?",
     ["Jupiter", "Saturn", "Uranus", "Neptune"], 1),
    ("Science", "What is the approximate speed of sound in air?",
     ["123 km/h", "343 m/s", "1500 m/s", "300,000 km/s"], 1),
    ("Science", "Which subatomic particle has a negative charge?",
     ["Proton", "Neutron", "Electron", "Photon"], 2),
    ("Science", "What mainly causes ocean tides on Earth?",
     ["Wind", "The Moon's gravity", "The Sun's heat", "Earthquakes"], 1),
    ("Science", "Which instrument measures atmospheric pressure?",
     ["Thermometer", "Barometer", "Hygrometer", "Anemometer"], 1),
    ("Science", "How many chromosomes do humans normally have in each cell?",
     ["23", "44", "46", "48"], 2),
    ("Science", "What is the freezing point of water in Fahrenheit?",
     ["0F", "28F", "32F", "212F"], 2),
    ("Science", "DNA carries which kind of information in living things?",
     ["Genetic", "Dietary", "Weather", "Electrical"], 0),
    ("Science", "Which force keeps the Moon orbiting the Earth?",
     ["Magnetism", "Gravity", "Friction", "Inertia"], 1),
    # --- Geography ---------------------------------------------------------
    ("Geography", "Which is the largest desert in the world?",
     ["Sahara", "Gobi", "Antarctic", "Kalahari"], 2),
    ("Geography", "Which country is both a continent and a country?",
     ["Australia", "Greenland", "Madagascar", "Iceland"], 0),
    ("Geography", "The Great Barrier Reef lies off the coast of which country?",
     ["Brazil", "Australia", "Mexico", "Thailand"], 1),
    ("Geography", "What is the capital of Canada?",
     ["Toronto", "Vancouver", "Ottawa", "Montreal"], 2),
    ("Geography", "The Amazon rainforest is mostly located in which country?",
     ["Peru", "Colombia", "Brazil", "Venezuela"], 2),
    ("Geography", "Which river flows through Egypt?",
     ["Tigris", "Nile", "Euphrates", "Jordan"], 1),
    ("Geography", "Which European country has the largest population?",
     ["Germany", "France", "Spain", "Italy"], 0),
    ("Geography", "Mount Fuji is in which country?",
     ["China", "South Korea", "Japan", "Taiwan"], 2),
    ("Geography", "The Grand Canyon is in which US state?",
     ["Nevada", "Utah", "Arizona", "Colorado"], 2),
    ("Geography", "What is the smallest country in the world?",
     ["Monaco", "Vatican City", "San Marino", "Liechtenstein"], 1),
    ("Geography", "Which strait separates Spain and Morocco?",
     ["Bosporus", "Gibraltar", "Malacca", "Bering"], 1),
    ("Geography", "The Sahara Desert is primarily on which continent?",
     ["Asia", "Africa", "Australia", "South America"], 1),
    ("Geography", "Which country is known as the Land of the Rising Sun?",
     ["China", "Japan", "Thailand", "South Korea"], 1),
    ("Geography", "What is the capital of Brazil?",
     ["Rio de Janeiro", "Sao Paulo", "Brasilia", "Salvador"], 2),
    ("Geography", "Which ocean lies between Africa and Australia?",
     ["Pacific", "Atlantic", "Indian", "Arctic"], 2),
    ("Geography", "The Eiffel Tower is in which city?",
     ["London", "Paris", "Rome", "Berlin"], 1),
    ("Geography", "Which is the deepest ocean trench on Earth?",
     ["Puerto Rico Trench", "Mariana Trench", "Tonga Trench", "Java Trench"], 1),
    ("Geography", "Which country has the most islands?",
     ["Indonesia", "Philippines", "Sweden", "Canada"], 2),
    ("Geography", "What is the capital of Egypt?",
     ["Cairo", "Alexandria", "Giza", "Luxor"], 0),
    ("Geography", "Which two countries share the longest international border?",
     ["USA and Canada", "Russia and China", "India and China", "Argentina and Chile"], 0),
    ("Geography", "Lake Baikal, the world's deepest lake, is in which country?",
     ["Canada", "Russia", "Finland", "Mongolia"], 1),
    ("Geography", "Which African country was formerly known as Abyssinia?",
     ["Somalia", "Ethiopia", "Sudan", "Kenya"], 1),
    ("Geography", "The Great Wall is in which country?",
     ["India", "China", "Mongolia", "Japan"], 1),
    ("Geography", "Which city is known as the Big Apple?",
     ["Los Angeles", "Chicago", "New York", "Boston"], 2),
    ("Geography", "What is the capital of New Zealand?",
     ["Auckland", "Wellington", "Christchurch", "Queenstown"], 1),
    ("Geography", "Which continent is the least populated?",
     ["Oceania", "Africa", "Antarctica", "South America"], 2),
    ("Geography", "The Danube River flows into which sea?",
     ["Mediterranean Sea", "Black Sea", "Baltic Sea", "Red Sea"], 1),
    ("Geography", "Which country invented paper?",
     ["Egypt", "Greece", "China", "India"], 2),
    ("Geography", "What is the currency of Japan?",
     ["Won", "Yuan", "Yen", "Ringgit"], 2),
    ("Geography", "Which US state has the most active volcanoes?",
     ["California", "Hawaii", "Alaska", "Washington"], 2),
    # --- History -----------------------------------------------------------
    ("History", "Who was the first person to walk on the Moon?",
     ["Buzz Aldrin", "Neil Armstrong", "Michael Collins", "Yuri Gagarin"], 1),
    ("History", "The Titanic sank in which year?",
     ["1905", "1912", "1918", "1923"], 1),
    ("History", "Who was the first woman to win a Nobel Prize?",
     ["Marie Curie", "Rosalind Franklin", "Florence Nightingale", "Ada Lovelace"], 0),
    ("History", "The Berlin Wall fell in which year?",
     ["1979", "1985", "1989", "1991"], 2),
    ("History", "Which ancient civilization built the pyramids of Giza?",
     ["Romans", "Greeks", "Egyptians", "Mayans"], 2),
    ("History", "Who was the British Prime Minister for most of World War II?",
     ["Neville Chamberlain", "Winston Churchill", "Clement Attlee", "Anthony Eden"], 1),
    ("History", "In which year did India gain independence?",
     ["1945", "1947", "1950", "1952"], 1),
    ("History", "Who was the first emperor to unify China?",
     ["Kublai Khan", "Qin Shi Huang", "Han Wudi", "Sun Tzu"], 1),
    ("History", "The Renaissance began in which country?",
     ["France", "Italy", "England", "Spain"], 1),
    ("History", "Who reached the Americas in 1492?",
     ["Vasco da Gama", "Christopher Columbus", "Ferdinand Magellan", "John Cabot"], 1),
    ("History", "Which empire built the Colosseum?",
     ["Greek", "Roman", "Ottoman", "Persian"], 1),
    ("History", "Who was assassinated on 15 March 44 BC?",
     ["Augustus", "Julius Caesar", "Nero", "Caligula"], 1),
    ("History", "Who invented the movable-type printing press?",
     ["Leonardo da Vinci", "Johannes Gutenberg", "Isaac Newton", "Galileo Galilei"], 1),
    ("History", "Which country was the first to grant women the right to vote?",
     ["USA", "UK", "New Zealand", "France"], 2),
    ("History", "World War I began in which year?",
     ["1912", "1914", "1916", "1918"], 1),
    ("History", "Who was the first President of India?",
     ["Jawaharlal Nehru", "Dr. Rajendra Prasad", "Sardar Patel", "Dr. Radhakrishnan"], 1),
    ("History", "The Great Fire of London happened in which year?",
     ["1566", "1666", "1766", "1866"], 1),
    ("History", "Whose nearly intact tomb was discovered in 1922?",
     ["Ramses II", "Tutankhamun", "Cleopatra", "Akhenaten"], 1),
    ("History", "Who led the Salt March in India in 1930?",
     ["Jawaharlal Nehru", "Subhas Chandra Bose", "Mahatma Gandhi", "Bhagat Singh"], 2),
    ("History", "The ancient Olympic Games were held in which country?",
     ["Italy", "Greece", "Egypt", "Turkey"], 1),
    # --- Sports ------------------------------------------------------------
    ("Sports", "How often are the Summer Olympic Games held?",
     ["Every 2 years", "Every 3 years", "Every 4 years", "Every 5 years"], 2),
    ("Sports", "In tennis, what is a score of zero called?",
     ["Nil", "Love", "Duck", "Blank"], 1),
    ("Sports", "Which country won the first FIFA World Cup in 1930?",
     ["Brazil", "Italy", "Uruguay", "Argentina"], 2),
    ("Sports", "How many holes are played in a standard round of golf?",
     ["9", "12", "18", "24"], 2),
    ("Sports", "In cricket, how many legal balls are in one over?",
     ["5", "6", "8", "10"], 1),
    ("Sports", "Which sport uses a puck?",
     ["Field hockey", "Ice hockey", "Lacrosse", "Polo"], 1),
    ("Sports", "Usain Bolt is famous for which sport?",
     ["Swimming", "Boxing", "Athletics", "Cycling"], 2),
    ("Sports", "How many rings are on the Olympic flag?",
     ["4", "5", "6", "7"], 1),
    ("Sports", "In which sport would you hit a shuttlecock?",
     ["Tennis", "Squash", "Badminton", "Table tennis"], 2),
    ("Sports", "Which chess piece moves in an L-shape?",
     ["Bishop", "Rook", "Knight", "Queen"], 2),
    ("Sports", "A marathon is approximately how long?",
     ["26 miles", "13 miles", "10 km", "50 km"], 0),
    ("Sports", "Table tennis originated in which country?",
     ["China", "Japan", "England", "Germany"], 2),
    ("Sports", "In baseball, how many strikes make an out?",
     ["2", "3", "4", "5"], 1),
    ("Sports", "Which Indian cricketer is known as the 'God of Cricket'?",
     ["Virat Kohli", "Sachin Tendulkar", "MS Dhoni", "Rahul Dravid"], 1),
    ("Sports", "How many players from one basketball team are on the court?",
     ["4", "5", "6", "7"], 1),
    ("Sports", "Which Grand Slam tennis tournament is played on clay?",
     ["Wimbledon", "US Open", "French Open", "Australian Open"], 2),
    ("Sports", "In which sport is the term 'home run' used?",
     ["Cricket", "Baseball", "Rugby", "Golf"], 1),
    ("Sports", "What is the maximum possible break in snooker?",
     ["135", "147", "155", "180"], 1),
    ("Sports", "Which country hosts the Tour de France?",
     ["Italy", "Spain", "France", "Belgium"], 2),
    ("Sports", "How many minutes are in a standard football (soccer) match?",
     ["80", "90", "100", "120"], 1),
    # --- Movies ------------------------------------------------------------
    ("Movies", "Who directed the movie 'Inception'?",
     ["Steven Spielberg", "Christopher Nolan", "James Cameron", "Quentin Tarantino"], 1),
    ("Movies", "Which 1997 film won 11 Academy Awards including Best Picture?",
     ["Avatar", "Titanic", "The English Patient", "Braveheart"], 1),
    ("Movies", "Who played the Joker in 'The Dark Knight'?",
     ["Jared Leto", "Joaquin Phoenix", "Heath Ledger", "Jack Nicholson"], 2),
    ("Movies", "Which animated film features a snowman named Olaf?",
     ["Moana", "Frozen", "Tangled", "Brave"], 1),
    ("Movies", "Who directed 'Jurassic Park'?",
     ["George Lucas", "Steven Spielberg", "Ridley Scott", "Peter Jackson"], 1),
    ("Movies", "In 'The Lion King', what kind of animal is Timon?",
     ["Warthog", "Meerkat", "Mandrill", "Hyena"], 1),
    ("Movies", "Who played Iron Man in the Marvel films?",
     ["Chris Evans", "Robert Downey Jr.", "Chris Hemsworth", "Mark Ruffalo"], 1),
    ("Movies", "Which film series features the quote 'May the Force be with you'?",
     ["Star Trek", "Star Wars", "Avatar", "Dune"], 1),
    ("Movies", "Who directed 'Pulp Fiction'?",
     ["Martin Scorsese", "Quentin Tarantino", "David Fincher", "Coen Brothers"], 1),
    ("Movies", "Which film won Best Picture at the 2020 Oscars?",
     ["1917", "Joker", "Parasite", "Once Upon a Time in Hollywood"], 2),
    ("Movies", "In 'Toy Story', what is the cowboy doll's name?",
     ["Buzz", "Woody", "Rex", "Hamm"], 1),
    ("Movies", "Which actress played Hermione Granger?",
     ["Emma Watson", "Emma Stone", "Natalie Portman", "Keira Knightley"], 0),
    ("Movies", "What is the highest-grossing film of all time?",
     ["Avengers: Endgame", "Avatar", "Titanic", "Jurassic World"], 1),
    ("Movies", "Who voiced Darth Vader in the original Star Wars trilogy?",
     ["James Earl Jones", "Harrison Ford", "Mark Hamill", "Alec Guinness"], 0),
    ("Movies", "Which film is set in the fictional country of Wakanda?",
     ["Black Panther", "Thor", "Aquaman", "Wonder Woman"], 0),
    ("Movies", "Who directed 'The Godfather'?",
     ["Francis Ford Coppola", "Martin Scorsese", "Stanley Kubrick", "Brian De Palma"], 0),
    ("Movies", "In 'Finding Nemo', what kind of fish is Nemo?",
     ["Blue tang", "Clownfish", "Angelfish", "Pufferfish"], 1),
    ("Movies", "Which film features a DeLorean time machine?",
     ["Back to the Future", "Ghostbusters", "Terminator", "Men in Black"], 0),
    ("Movies", "Who played the lead role in 'Forrest Gump'?",
     ["Tom Cruise", "Tom Hanks", "Brad Pitt", "Leonardo DiCaprio"], 1),
    ("Movies", "Which film won the first Academy Award for Best Picture?",
     ["Wings", "Sunrise", "The Jazz Singer", "Metropolis"], 0),
    # --- Music -------------------------------------------------------------
    ("Music", "Which band released the album 'Abbey Road'?",
     ["The Rolling Stones", "The Beatles", "Pink Floyd", "Led Zeppelin"], 1),
    ("Music", "Who is known as the 'King of Pop'?",
     ["Elvis Presley", "Michael Jackson", "Prince", "Freddie Mercury"], 1),
    ("Music", "Which instrument has 88 keys?",
     ["Guitar", "Violin", "Piano", "Harp"], 2),
    ("Music", "Who composed the 'Moonlight Sonata'?",
     ["Mozart", "Bach", "Beethoven", "Chopin"], 2),
    ("Music", "Which singer is famous for the song 'Shape of You'?",
     ["Ed Sheeran", "Justin Bieber", "Shawn Mendes", "Bruno Mars"], 0),
    ("Music", "How many musicians play in a string quartet?",
     ["3", "4", "5", "6"], 1),
    ("Music", "Freddie Mercury was the lead singer of which band?",
     ["Queen", "ABBA", "The Who", "Genesis"], 0),
    ("Music", "What does singing 'a cappella' mean?",
     ["With piano", "Without instruments", "Very fast", "Very loud"], 1),
    ("Music", "Which artist released 'Thriller', the best-selling album ever?",
     ["Prince", "Michael Jackson", "Madonna", "Whitney Houston"], 1),
    ("Music", "The sitar is a traditional instrument of which country?",
     ["China", "India", "Japan", "Egypt"], 1),
    # --- Technology --------------------------------------------------------
    ("Technology", "Who co-founded Apple with Steve Jobs?",
     ["Bill Gates", "Steve Wozniak", "Larry Page", "Jeff Bezos"], 1),
    ("Technology", "What does 'WWW' stand for?",
     ["World Wide Web", "World Web Window", "Wide World Web", "Web World Wide"], 0),
    ("Technology", "Which company created the PlayStation?",
     ["Nintendo", "Microsoft", "Sony", "Sega"], 2),
    ("Technology", "In which year was the first iPhone released?",
     ["2005", "2007", "2009", "2010"], 1),
    ("Technology", "The Python language is named after which comedy group?",
     ["Monty Python", "The Pythons band", "Python Films", "A pet snake"], 0),
    ("Technology", "What does 'CPU' stand for?",
     ["Central Processing Unit", "Computer Personal Unit", "Central Program Utility", "Core Processing Unit"], 0),
    ("Technology", "Who founded Microsoft?",
     ["Steve Jobs", "Bill Gates", "Larry Ellison", "Michael Dell"], 1),
    ("Technology", "Which social media platform was founded by Mark Zuckerberg?",
     ["Twitter", "Instagram", "Facebook", "LinkedIn"], 2),
    ("Technology", "What does 'AI' stand for in computing?",
     ["Automated Input", "Artificial Intelligence", "Advanced Interface", "Analog Integration"], 1),
    ("Technology", "Which company makes the Galaxy series of phones?",
     ["Apple", "Samsung", "Huawei", "Xiaomi"], 1),
    ("Technology", "The first fully programmable computer was built in which decade?",
     ["1920s", "1930s", "1940s", "1950s"], 2),
    ("Technology", "What is the name of the virtual assistant on iPhones?",
     ["Alexa", "Siri", "Cortana", "Bixby"], 1),
    # --- Nature ------------------------------------------------------------
    ("Nature", "What is the largest mammal on Earth?",
     ["African elephant", "Blue whale", "Giraffe", "Hippopotamus"], 1),
    ("Nature", "Which bird cannot fly but is an excellent swimmer?",
     ["Ostrich", "Penguin", "Emu", "Kiwi"], 1),
    ("Nature", "How many legs does a lobster have, counting its claws?",
     ["6", "8", "10", "12"], 2),
    ("Nature", "Which animal is known as the 'ship of the desert'?",
     ["Horse", "Camel", "Donkey", "Elephant"], 1),
    ("Nature", "What is a baby frog called after hatching?",
     ["Tadpole", "Newt", "Toadlet", "Pup"], 0),
    ("Nature", "Which tree produces acorns?",
     ["Pine", "Oak", "Maple", "Birch"], 1),
    ("Nature", "What is the fastest land animal?",
     ["Lion", "Cheetah", "Greyhound", "Pronghorn"], 1),
    ("Nature", "Which flower is the national flower of India?",
     ["Rose", "Lotus", "Jasmine", "Marigold"], 1),
    ("Nature", "How many hearts does an octopus have?",
     ["1", "2", "3", "4"], 2),
    ("Nature", "Which is the only mammal capable of true flight?",
     ["Flying squirrel", "Bat", "Sugar glider", "Colugo"], 1),
    # --- General -----------------------------------------------------------
    ("General", "How many days are in a leap year?",
     ["365", "366", "364", "367"], 1),
    ("General", "What is the most spoken native language in the world?",
     ["English", "Spanish", "Mandarin Chinese", "Hindi"], 2),
    ("General", "Which planet is closest to the Sun?",
     ["Venus", "Mercury", "Mars", "Earth"], 1),
    ("General", "How many sides does a hexagon have?",
     ["5", "6", "7", "8"], 1),
    ("General", "What is the capital of France?",
     ["London", "Paris", "Madrid", "Rome"], 1),
    ("General", "Which month has the fewest days?",
     ["April", "June", "February", "November"], 2),
    ("General", "How many colors are in a rainbow?",
     ["5", "6", "7", "8"], 2),
    ("General", "What do you call a baby dog?",
     ["Kitten", "Puppy", "Cub", "Calf"], 1),
    ("General", "Which date is the longest day of the year in the Northern Hemisphere?",
     ["March 21", "June 21", "September 21", "December 21"], 1),
    ("General", "What is 12 multiplied by 12?",
     ["124", "132", "144", "156"], 2),
    ("General", "In which direction does the Sun rise?",
     ["North", "South", "East", "West"], 2),
    ("General", "How many minutes are in one hour?",
     ["30", "60", "90", "100"], 1),
    ("General", "Which word is the opposite of 'ancient'?",
     ["Old", "Modern", "Historic", "Antique"], 1),
    # --- India -------------------------------------------------------------
    ("India", "What is the national animal of India?",
     ["Lion", "Tiger", "Elephant", "Leopard"], 1),
    ("India", "Which city is known as the 'Pink City' of India?",
     ["Udaipur", "Jaipur", "Jodhpur", "Agra"], 1),
    ("India", "The Gateway of India is in which city?",
     ["Delhi", "Mumbai", "Chennai", "Kolkata"], 1),
    ("India", "Which Indian state is famous for its backwaters?",
     ["Goa", "Kerala", "Tamil Nadu", "Odisha"], 1),
    ("India", "Who is known as the 'Father of the Nation' in India?",
     ["Jawaharlal Nehru", "Mahatma Gandhi", "Sardar Patel", "Dr. Ambedkar"], 1),
    ("India", "Diwali is also known as the festival of what?",
     ["Colors", "Lights", "Music", "Harvest"], 1),
    ("India", "Which Mughal emperor built the Taj Mahal?",
     ["Akbar", "Shah Jahan", "Aurangzeb", "Babur"], 1),
    ("India", "What is the currency of India?",
     ["Rupee", "Taka", "Rupiah", "Dinar"], 0),
    ("India", "Which Indian city is known as the 'Silicon Valley of India'?",
     ["Hyderabad", "Chennai", "Bengaluru", "Pune"], 2),
    ("India", "Which sport is India most famous for internationally?",
     ["Hockey", "Cricket", "Football", "Kabaddi"], 1),
    # --- Food --------------------------------------------------------------
    ("Food", "Pizza originated in which country?",
     ["France", "Italy", "Greece", "Spain"], 1),
    ("Food", "Sushi is a traditional dish of which country?",
     ["China", "Thailand", "Japan", "Korea"], 2),
    ("Food", "What is the main ingredient of guacamole?",
     ["Tomato", "Avocado", "Pepper", "Onion"], 1),
    ("Food", "Which spice is known as 'red gold'?",
     ["Turmeric", "Saffron", "Paprika", "Cinnamon"], 1),
    ("Food", "What is tofu made from?",
     ["Wheat", "Soybeans", "Rice", "Corn"], 1),
    # --- Literature --------------------------------------------------------
    ("Literature", "Who wrote 'Romeo and Juliet'?",
     ["Charles Dickens", "William Shakespeare", "Jane Austen", "Oscar Wilde"], 1),
    ("Literature", "Who wrote 'The Jungle Book'?",
     ["Rudyard Kipling", "Mark Twain", "Lewis Carroll", "Enid Blyton"], 0),
    ("Literature", "Which novel begins with the line 'Call me Ishmael'?",
     ["Moby-Dick", "Treasure Island", "Robinson Crusoe", "20,000 Leagues Under the Sea"], 0),
    ("Literature", "Who wrote 'Pride and Prejudice'?",
     ["Charlotte Bronte", "Jane Austen", "Emily Bronte", "Mary Shelley"], 1),
    ("Literature", "Which author created Sherlock Holmes?",
     ["Agatha Christie", "Arthur Conan Doyle", "Edgar Allan Poe", "G.K. Chesterton"], 1),
    ("Literature", "Who wrote the epic poem 'Paradise Lost'?",
     ["John Milton", "Geoffrey Chaucer", "John Donne", "William Blake"], 0),
    # --- Space -------------------------------------------------------------
    ("Space", "What was the first artificial satellite launched into space?",
     ["Explorer 1", "Sputnik 1", "Vostok 1", "Telstar"], 1),
    ("Space", "What is the name of our galaxy?",
     ["Andromeda", "Milky Way", "Triangulum", "Sombrero"], 1),
    ("Space", "Which planet is famous for its prominent ring system?",
     ["Jupiter", "Saturn", "Mars", "Venus"], 1),
    ("Space", "Who was the first human in space?",
     ["Neil Armstrong", "Yuri Gagarin", "Alan Shepard", "Valentina Tereshkova"], 1),
    ("Space", "What is a supernova?",
     ["A new planet", "An exploding star", "A black hole", "A comet"], 1),
]


# The Trivia game show itself lives in trivia_show.py; it is re-exported here
# so existing imports (and the ENGINES table below) keep working.
from games.native_hub.engines.trivia_show import TriviaEngine  # noqa: E402


ENGINES = {
    "mafia": MafiaEngine,
    "raja_mantri": RajaMantriEngine,
    "trivia": TriviaEngine,
}
