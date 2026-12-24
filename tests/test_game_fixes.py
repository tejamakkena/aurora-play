"""The six game fixes from the Rumpus game review."""

import random
import time

import pytest

from utils.room_manager import RoomRegistry, RoomState


class _NullBroadcaster:
    def state(self): pass
    def room_update(self): pass
    def error(self, *args, **kwargs): pass


def make(engine_cls, game_id, players=4, seed=3):
    random.seed(seed)
    room = RoomRegistry().create(game_id)
    roster = [room.add_player(f"p{i}", f"P{i}", f"s{i}") for i in range(players)]
    engine = engine_cls(room, _NullBroadcaster())
    room.engine = engine
    room.state = RoomState.PLAYING
    engine.start(roster)
    return engine, roster


def expire(engine):
    engine.deadline = time.time() - 1
    engine.tick(0.1)


# ---- Would You Rather: the smaller side defends ------------------------------

class TestWouldRatherDefend:
    def _vote(self, e, sides):
        for i, side in enumerate(sides):
            e.handle_action(f"p{i}", "vote", {"side": side})

    def test_uneven_split_goes_to_defend_after_reveal(self):
        from games.native_hub.engines.would_rather import WouldRatherEngine
        e, _ = make(WouldRatherEngine, "would_rather")
        self._vote(e, ["a", "a", "a", "b"])
        e.tick(0.1)                      # everyone voted -> reveal
        assert e.phase == "reveal"
        expire(e)
        assert e.phase == "defend"
        pub = e.public_state()["defend"]
        assert pub["side"] == "b" and pub["names"] == ["P3"] and pub["listeners"] == 3
        assert e.private_state("p3")["amDefender"] is True
        assert e.private_state("p0")["canConvince"] is True

    def test_convinced_taps_score_every_defender_once(self):
        from games.native_hub.engines.would_rather import (WouldRatherEngine, CONVINCED_POINTS,
                                                           LONE_WOLF_POINTS)
        e, _ = make(WouldRatherEngine, "would_rather")
        self._vote(e, ["a", "a", "a", "b"])
        e.tick(0.1); expire(e)
        before = e.scores["p3"]
        e.handle_action("p0", "convinced", {})
        e.handle_action("p0", "convinced", {})       # second tap ignored
        e.handle_action("p3", "convinced", {})       # a defender can't convince itself
        assert e.scores["p3"] == before + CONVINCED_POINTS
        assert before == LONE_WOLF_POINTS
        assert e.public_state()["defend"]["convinced"] == 1
        expire(e)
        assert e.phase == "vote" and e.round == 2

    def test_even_split_or_unanimous_skips_defend(self):
        from games.native_hub.engines.would_rather import WouldRatherEngine
        for sides in (["a", "a", "b", "b"], ["a", "a", "a", "a"]):
            e, _ = make(WouldRatherEngine, "would_rather")
            self._vote(e, sides)
            e.tick(0.1); expire(e)
            assert e.phase == "vote" and e.round == 2

    def test_convinced_outside_defend_does_nothing(self):
        from games.native_hub.engines.would_rather import WouldRatherEngine
        e, _ = make(WouldRatherEngine, "would_rather")
        e.handle_action("p0", "convinced", {})
        assert all(v == 0 for v in e.scores.values())


# ---- Two Truths and a Lie (replaces The Host Is Lying) ------------------------

def _two_truths(players=4):
    from games.native_hub.engines.two_truths import TwoTruthsEngine
    return make(TwoTruthsEngine, "host_lies", players=players)


def _write_all(e, n):
    for i in range(n):
        e.handle_action(f"p{i}", "submit",
                        {"facts": [f"P{i} fact A", f"P{i} fact B", f"P{i} fact C"], "lie": i % 3})


class TestTwoTruths:
    def test_registered_under_the_old_id(self):
        from games.native_hub.registry import ENGINES
        from games.native_hub.engines.two_truths import TwoTruthsEngine
        assert ENGINES["host_lies"] is TwoTruthsEngine

    def test_bad_submissions_are_ignored(self):
        e, _ = _two_truths()
        for bad in ({"facts": ["a", "b"], "lie": 0}, {"facts": ["a", "", "c"], "lie": 0},
                    {"facts": ["a", "b", "c"], "lie": 3}, {"facts": ["a", "b", "c"], "lie": True}):
            e.handle_action("p0", "submit", bad)
        assert e.entries == {}

    def test_everyone_takes_the_hot_seat_once(self):
        e, _ = _two_truths()
        _write_all(e, 4)
        e.tick(0.1)                       # all written -> first hot seat
        assert e.phase == "grill" and e.total_rounds == 4
        seen = []
        for _ in range(4):
            assert e.phase == "grill"
            seen.append(e.subject)
            shown = e.public_state()["statements"]
            assert sorted(shown) == sorted(e.entries[e.subject]["facts"])
            lie_text = e.entries[e.subject]["facts"][e.entries[e.subject]["lie"]]
            assert shown[e.lie_index] == lie_text
            expire(e)                     # grill -> vote
            assert e.phase == "vote"
            expire(e)                     # vote -> reveal
            expire(e)                     # reveal -> next seat or final
        assert sorted(seen) == ["p0", "p1", "p2", "p3"]
        assert e.is_over()

    def test_scoring_spotters_and_the_liar(self):
        from games.native_hub.engines.two_truths import SPOT_THE_LIE, FOOLED_EACH
        e, _ = _two_truths()
        _write_all(e, 4)
        e.tick(0.1)
        expire(e)                         # -> vote
        subject, lie = e.subject, e.lie_index
        others = [f"p{i}" for i in range(4) if f"p{i}" != subject]
        e.handle_action(subject, "vote", {"index": lie})     # can't vote on yourself
        e.handle_action(others[0], "vote", {"index": lie})
        e.handle_action(others[1], "vote", {"index": (lie + 1) % 3})
        e.handle_action(others[2], "vote", {"index": (lie + 2) % 3})
        e.tick(0.1)                       # everyone else voted -> reveal early
        assert e.phase == "reveal"
        assert e.scores[others[0]] == SPOT_THE_LIE
        assert e.scores[subject] == 2 * FOOLED_EACH
        assert e.private_state(others[0])["reveal"]["spotted"] is True
        assert e.private_state(others[1])["reveal"]["spotted"] is False
        assert len(e.public_state()["reveal"]["fooled"]) == 2

    def test_only_writers_get_a_seat_and_nobody_writing_ends_the_game(self):
        e, _ = _two_truths()
        _write_all(e, 2)
        expire(e)
        assert e.total_rounds == 2 and e.subject in ("p0", "p1")
        e2, _ = _two_truths()
        expire(e2)
        assert e2.is_over()


# ---- Winner stays on: Four in a Row and Sea Battle ----------------------------

def _tournament(game_id, players, mode=None):
    from games.native_hub.registry import ENGINES
    random.seed(5)
    room = RoomRegistry().create(game_id)
    roster = [room.add_player(f"p{i}", f"P{i}", f"s{i}") for i in range(players)]
    if mode:
        room.options = {"mode": mode}
    e = ENGINES[game_id](room, _NullBroadcaster())
    room.engine = e
    room.state = RoomState.PLAYING
    e.start(roster)
    return e, roster


def _win_connect4(e):
    """Play the current match: the first mover drops in column 0 until four."""
    inner = e.inner
    first = inner.current_player_id()
    for _ in range(4):
        e.handle_action(first, "drop", {"column": 0})
        if e.phase != "match":
            return first
        other = inner.current_player_id()
        e.handle_action(other, "drop", {"column": 1})
    return first


class TestTournament:
    def test_small_groups_play_as_before(self):
        from games.native_hub.engines.legacy_boards import Connect4Engine
        e, _ = _tournament("connect4", 3)
        assert e.mode == "direct" and isinstance(e.inner, Connect4Engine)
        assert "tournament" not in e.public_state()
        assert len(e.public_state()["colors"]) == 3
        e2, _ = _tournament("battleship", 2)
        assert e2.mode == "direct"

    def test_more_players_than_seats_makes_a_tournament(self):
        e, _ = _tournament("battleship", 3)
        assert e.mode == "tournament" and e.phase == "predict"
        e5, _ = _tournament("connect4", 5)
        assert e5.mode == "tournament"
        e3, _ = _tournament("connect4", 3, mode="tournament")
        assert e3.mode == "tournament"

    def test_spectators_pick_and_score_for_a_right_call(self):
        from games.native_hub.engines.tournament import MATCH_WIN, GOOD_CALL
        e, _ = _tournament("connect4", 4, mode="tournament")
        champ, chal = e.champion, e.challenger
        spectators = [p for p in ("p0", "p1", "p2", "p3") if p not in (champ, chal)]
        assert e.private_state(spectators[0])["tournament"]["canPick"] is True
        assert e.private_state(champ)["tournament"]["role"] == "player"
        e.handle_action(champ, "pick", {"playerID": champ})        # players can't bet
        e.handle_action(spectators[0], "pick", {"playerID": chal})
        e.handle_action(spectators[1], "pick", {"playerID": champ})
        e.tick(0.1)                                                 # all picked -> match
        assert e.phase == "match"
        assert "grid" in e.public_state() and "tournament" in e.public_state()
        assert "isMyTurn" in e.private_state(chal)
        assert "isMyTurn" not in e.private_state(spectators[0])
        winner = _win_connect4(e)
        assert winner == chal                                       # challenger moves first
        assert e.phase == "result"
        assert e.scores[chal] == MATCH_WIN
        assert e.scores[spectators[0]] == GOOD_CALL and e.scores[spectators[1]] == 0
        assert e.champion == chal and champ in e.queue
        assert e.public_state()["tournament"]["last"]["winner"] == e.player_name(chal)

    def test_everyone_plays_and_the_tournament_ends(self):
        e, _ = _tournament("connect4", 4, mode="tournament")
        played = set()
        for _ in range(e.total_matches):
            expire(e)                    # predict -> match
            assert e.phase == "match"
            played.update({e.champion, e.challenger})
            _win_connect4(e)
            expire(e)                    # result -> next
        assert e.is_over()
        assert played == {"p0", "p1", "p2", "p3"}
        assert [r["playerID"] for r in e.results()][0]


# ---- Deep-scan fixes ------------------------------------------------------------

class TestScanFixes:
    def test_cipher_grid_turn_passes_when_the_clock_runs_out(self):
        from games.native_hub.engines.midgroup import CipherGridEngine
        e, _ = make(CipherGridEngine, "cipher_grid", players=4)
        first = e.turn
        expire(e)
        assert e.turn != first and e.public_state()["secondsLeft"] > 0

    def test_bad_payloads_are_ignored_not_crashes(self):
        from games.native_hub.engines.legacy_cards import TambolaEngine
        from games.native_hub.engines.legacy_social import MafiaEngine
        t, _ = make(TambolaEngine, "tambola")
        for bad in ([1], {"a": 1}):
            t.handle_action("p0", "unmark", {"number": bad})
        m, _ = make(MafiaEngine, "mafia", players=5)
        for bad in ([1], {"a": 1}):
            m.handle_action("p0", "vote", {"targetID": bad})
            m.handle_action("p0", "eliminate", {"targetID": bad})

    def test_teen_patti_keeps_a_dropped_phones_hand(self):
        from games.native_hub.engines.duel import TeenPattiEngine
        e, roster = make(TeenPattiEngine, "teen_patti", players=2)
        roster[0].connected = False            # the screen locked; still in the room
        e.on_player_leave("p0")
        assert not e.is_over() and "p0" not in e.folded
        # Away on their own turn for longer than the table waits: the hand is packed.
        e.turn_index = e.order.index("p0")
        roster[0].disconnected_at = time.time() - 60
        e.tick(0.1)
        assert "p0" in e.folded and e.last_hand["winnerIDs"] == ["p1"]


# ---- Sealed Auction: power lots and a lowest-first reveal --------------------

class TestSealedAuction:
    def _engine(self):
        from games.native_hub.engines.midgroup import SealedAuctionEngine
        return make(SealedAuctionEngine, "sealed_auction", players=3)

    def _bid(self, e, amounts):
        for i, amt in enumerate(amounts):
            e.handle_action(f"p{i}", "bid", {"amount": amt})
        expire(e)

    def test_bids_revealed_lowest_first(self):
        e, _ = self._engine()
        self._bid(e, [30, 10, 20])
        r = e.public_state()["result"]
        assert [b["amount"] for b in r["bids"]] == [10, 20, 30]
        assert r["order"] == "ascending"
        assert r["winnerID"] == "p0"

    def test_every_third_lot_is_a_power_lot(self):
        e, _ = self._engine()
        powers = []
        for _ in range(6):
            powers.append(e.power)
            self._bid(e, [1, 0, 0])
            expire(e)  # reveal -> next bid
        assert powers[2] is not None and powers[5] is not None
        assert powers[0] is None and powers[1] is None

    def test_steal_takes_from_richest_rival(self):
        e, _ = self._engine()
        e.power = "steal"; e.lot = ("Pickpocket", 2)
        e.budgets = {"p0": 50, "p1": 90, "p2": 40}
        self._bid(e, [10, 0, 0])
        assert e.budgets == {"p0": 55, "p1": 75, "p2": 40}
        assert "steals 15" in e.last_result["effect"]

    def test_double_down_doubles_next_normal_lot(self):
        e, _ = self._engine()
        e.power = "double"; e.lot = ("Double Down", 2)
        self._bid(e, [5, 0, 0])
        assert "p0" in e.doubled
        expire(e)
        e.power = None; e.lot = ("A pet dragon", 9)
        before = e.room.player("p0").score
        self._bid(e, [5, 0, 0])
        assert e.room.player("p0").score - before == 180
        assert e.last_result["doubled"] is True and "p0" not in e.doubled

    def test_bool_bid_ignored(self):
        e, _ = self._engine()
        e.handle_action("p0", "bid", {"amount": True})
        assert "p0" not in e.submissions


# ---- After-game "Loved it" / "Skip next time" ---------------------------------

class TestGameFeedback:
    def _room(self, tmp_path, monkeypatch):
        monkeypatch.setenv("GAME_FEEDBACK_PATH", str(tmp_path / "fb.json"))
        room = RoomRegistry().create("trivia")
        room.add_player("p0", "P0", "s0"); room.add_player("p1", "P1", "s1")
        room.state = RoomState.RESULTS
        return room

    def test_counts_and_change_of_mind(self, tmp_path, monkeypatch):
        from games import feedback
        room = self._room(tmp_path, monkeypatch)
        assert feedback.record(room, "p0", "love")
        assert feedback.record(room, "p1", "skip")
        assert not feedback.record(room, "p1", "skip")      # same tap twice
        assert feedback.record(room, "p1", "love")          # changed mind
        assert feedback.tally(room) == {"love": 2, "skip": 0}
        assert feedback.summary()["trivia"] == {"love": 2, "skip": 0}
        assert room.to_json()["feedback"] == {"love": 2, "skip": 0}

    def test_bad_verdict_ignored(self, tmp_path, monkeypatch):
        from games import feedback
        room = self._room(tmp_path, monkeypatch)
        assert not feedback.record(room, "p0", "meh")
        assert feedback.summary() == {}

    def test_no_feedback_outside_results(self, tmp_path, monkeypatch):
        room = self._room(tmp_path, monkeypatch)
        room.state = RoomState.LOBBY
        assert room.to_json()["feedback"] is None


def test_game_feedback_socket_end_to_end(tmp_path, monkeypatch):
    """A seated phone's tap on results reaches the room; a stranger's doesn't."""
    from app import create_app
    from utils.room_manager import rooms
    from games import feedback
    monkeypatch.setenv("GAME_FEEDBACK_PATH", str(tmp_path / "fb.json"))
    rooms.clear()
    app, socketio = create_app("default")
    ns = "/native"
    tv = socketio.test_client(app, namespace=ns)
    tv.emit("create_room", {"gameID": "trivia", "hostName": "TV", "hostID": "tv-1"}, namespace=ns)
    code = [e for e in tv.get_received(ns) if e["name"] == "room_updated"][-1]["args"][0]["code"]
    phone = socketio.test_client(app, namespace=ns)
    phone.emit("join_room", {"roomCode": code, "playerName": "Ana", "playerID": "ana-1",
                             "isTV": False}, namespace=ns)
    room = rooms.get(code)
    # Before results, a tap does nothing.
    phone.emit("game_feedback", {"roomCode": code, "playerID": "ana-1", "verdict": "love"}, namespace=ns)
    assert room.feedback == {}
    room.state = RoomState.RESULTS
    phone.emit("game_feedback", {"roomCode": code, "playerID": "ana-1", "verdict": "love"}, namespace=ns)
    assert room.feedback == {"ana-1": "love"}
    stranger = socketio.test_client(app, namespace=ns)
    stranger.emit("game_feedback", {"roomCode": code, "playerID": "ana-1", "verdict": "skip"}, namespace=ns)
    assert room.feedback == {"ana-1": "love"}
    assert feedback.summary()["trivia"]["love"] == 1
    client = app.test_client()
    assert client.get("/api/feedback").get_json()["games"]["trivia"]["love"] == 1


def test_direct_mode_forwards_the_start_clock_to_the_real_game():
    from games.native_hub.engines.tournament import Connect4Tournament
    e, _ = make(Connect4Tournament, "connect4", players=2)
    assert e.mode == "direct"
    e.began_at = 123.0
    assert e.inner.began_at == 123.0
    e.scores = {"p0": 4}
    assert e.inner.scores == {"p0": 4}


# ==== Second PR: the TV-and-phones audit fixes =================================

class TestSnakeLadderBets:
    def _engine(self):
        from games.native_hub.engines.legacy_boards import SnakeLadderEngine, LADDERS
        e, roster = make(SnakeLadderEngine, "snake_ladder", players=3)
        return e, LADDERS

    def test_waiting_players_bet_and_a_right_call_pays(self):
        e, ladders = self._engine()
        roller = e.current_player_id()
        others = [p for p in e.order if p != roller]
        bottom = sorted(ladders)[0]
        e.positions[roller] = bottom - 2
        e.handle_action(roller, "bet", {"call": "ladder"})          # roller can't bet
        e.handle_action(others[0], "bet", {"call": "ladder"})
        e.handle_action(others[1], "bet", {"call": "snake"})
        assert e.public_state()["bets"] == {"snake": 1, "ladder": 1, "safe": 0}
        e._throw = lambda: 2
        e.handle_action(roller, "roll", {})
        assert e.call_points[others[0]] == 3 and e.call_points[others[1]] == 0
        last = e.public_state()["lastBets"]
        assert last["outcome"] == "ladder" and last["right"] == [e.player_name(others[0])]
        assert e.bets == {}

    def test_bad_call_ignored_and_ranking_unchanged(self):
        e, _ = self._engine()
        other = [p for p in e.order if p != e.current_player_id()][0]
        e.handle_action(other, "bet", {"call": "rocket"})
        assert e.bets == {}
        assert e.private_state(other)["canBet"] is True


class TestLudoDefaultTime:
    def test_ludo_starts_with_twenty_minutes(self):
        from games.native_hub import options
        room = RoomRegistry().create("ludo")
        assert options.time_limit_seconds(room) == 20 * 60
        room.options = {"minutes": "0"}
        assert options.time_limit_seconds(room) == 0


class TestSpectrumCalls:
    def _to_call(self):
        from games.native_hub.engines.midgroup import WavelengthEngine
        e, _ = make(WavelengthEngine, "wavelength", players=4)
        e.handle_action(e.psychic, "give_clue", {"clue": "warm"})
        guessers = [p for p in e.order if p != e.psychic]
        e.handle_action(guessers[0], "set_dial", {"value": 40})
        expire(e)
        assert e.phase == "call"
        return e, guessers

    def test_right_call_scores_for_that_player(self):
        e, g = self._to_call()
        e.target = 70
        e.handle_action(g[0], "call", {"side": "right"})
        e.handle_action(g[1], "call", {"side": "left"})
        e.handle_action(e.psychic, "call", {"side": "right"})      # the psychic knows; ignored
        before = {p: e.room.player(p).score for p in g}
        expire(e)
        assert e.phase == "reveal"
        r = e.public_state()["callResult"]
        assert r["side"] == "right" and r["right"] == [e.player_name(g[0])]
        gain = {p: e.room.player(p).score - before[p] for p in g}
        assert gain[g[0]] - gain[g[1]] == 100

    def test_call_phase_ends_when_everyone_called(self):
        e, g = self._to_call()
        for p in g:
            e.handle_action(p, "call", {"side": "left"})
        e.tick(0.1)
        assert e.phase == "reveal"


class TestHotTakesReactions:
    def test_listeners_react_live_and_debaters_cannot(self):
        from games.native_hub.engines.talk import HotTakesEngine
        e, _ = make(HotTakesEngine, "hot_takes", players=4)
        expire(e)                                   # intro -> for
        assert e.phase == "for"
        listener = next(p for p in e.order if p not in (e.for_id, e.against_id))
        e.handle_action(listener, "react", {"kind": "fire"})
        e.handle_action(listener, "react", {"kind": "fire"})   # too soon: ignored
        e.handle_action(e.for_id, "react", {"kind": "laugh"})   # a debater: ignored
        e.handle_action(listener, "react", {"kind": "kiss"})    # unknown: ignored
        assert e.public_state()["liveReactions"] == {"fire": 1, "laugh": 0, "boo": 0}
        assert e.private_state(listener)["canReact"] is True
        assert e.private_state(e.for_id)["canReact"] is False


class TestGuessTheSongGuesserHint:
    def _engine(self):
        from games.native_hub.engines.guess_the_song import GuessTheSongEngine
        e, _ = make(GuessTheSongEngine, "guess_the_song", players=4)
        e.entry = {"word": "Baarish", "hint": "Rain", "songs": ["x"]}
        guesser = next(p for p in e.team_members[e.active_team] if p != e.judge_id)
        return e, guesser

    def test_guessers_can_ask_after_twenty_seconds_for_half_points(self):
        from games.native_hub.engines.guess_the_song import HINT_POINTS, GUESS_POINTS
        e, g = self._engine()
        e.handle_action(g, "hint", {})
        assert not e.hint_used                       # too early
        e.deadline = time.time() + 30                # 30 s into a 60 s round
        assert e.private_state(g)["canAskHint"] is True
        e.handle_action(g, "hint", {})
        assert e.hint_used
        assert HINT_POINTS * 2 == GUESS_POINTS

    def test_the_other_team_cannot_ask(self):
        e, _ = self._engine()
        e.deadline = time.time() + 30
        other = next(p for p in e.team_of if e.team_of[p] != e.active_team and p != e.judge_id)
        e.handle_action(other, "hint", {})
        assert not e.hint_used


class TestMafiaGhosts:
    def _engine(self):
        from games.native_hub.engines.legacy_social import MafiaEngine
        e, _ = make(MafiaEngine, "mafia", players=6)
        ids = list(e.roles)
        ghost = next(p for p in ids if e.roles[p] == "villager")
        e.alive[ghost] = False
        e.phase = "day"
        return e, ghost

    def test_a_ghost_bets_on_the_vote_and_scores_a_call(self):
        e, ghost = self._engine()
        alive = [p for p, ok in e.alive.items() if ok]
        out = alive[0]
        e.handle_action(ghost, "ghost_bet", {"targetID": out})
        e.handle_action(ghost, "vote", {"targetID": out})          # ghosts can't vote
        assert ghost not in e.day_votes
        assert e.public_state()["ghostBets"] == 1
        e.day_votes = {p: out for p in alive if p != out}
        e._resolve_day()
        assert e.ghost_points[ghost] == 1
        assert e.public_state()["ghostLast"]["right"] == [e.player_name(ghost)]
        assert e.ghost_bets == {}

    def test_living_players_cannot_ghost_and_reactions_are_counted(self):
        e, ghost = self._engine()
        living = next(p for p, ok in e.alive.items() if ok)
        e.handle_action(living, "ghost_react", {"kind": "sus"})
        e.handle_action(ghost, "ghost_react", {"kind": "sus"})
        e.handle_action(ghost, "ghost_react", {"kind": "sus"})     # too soon
        assert e.public_state()["ghostReactions"] == {"spooky": 0, "sus": 1, "laugh": 0}
        assert e.private_state(ghost)["isGhost"] is True
        # The TV never learns who a ghost bet on.
        e.handle_action(ghost, "ghost_bet", {"targetID": living})
        assert living not in str(e.public_state()["ghostBets"])


class TestTruthOrDareRatingsAndSecretDares:
    def _engine(self):
        from games.native_hub.engines.truth_dare import TruthOrDareEngine
        e, roster = make(TruthOrDareEngine, "truth_or_dare", players=4)
        e.handle_action("p0", "start_play", {})      # p0 is the host
        return e

    def test_a_highly_rated_turn_earns_a_bonus(self):
        e = self._engine()
        cur = e.current
        e.handle_action(cur, "choose", {"kind": "truth"})
        raters = [p for p in ("p0", "p1", "p2", "p3") if p != cur]
        for r in raters:
            e.handle_action(r, "rate", {"stars": 3})
        e.handle_action(cur, "rate", {"stars": 1})      # nobody rates themselves
        assert e.public_state()["ratingCount"] == len(raters)
        e.handle_action("p0", "done", {})
        assert e.last_result["bonus"] == 1
        assert next(p for p in e.participants if p["id"] == cur)["score"] == 2

    def test_secret_dare_is_used_when_the_target_picks_dare(self):
        e = self._engine()
        target = e.current
        author = next(p for p in ("p0", "p1", "p2", "p3") if p != target)
        e.handle_action(author, "secret_dare", {"targetID": target, "text": "Sing the national anthem as an opera"})
        e.handle_action(target, "secret_dare", {"targetID": target, "text": "self"})   # not for yourself
        e.handle_action(target, "choose", {"kind": "dare"})
        assert e.prompt == "Sing the national anthem as an opera"
        assert e.public_state()["fromFriend"] is True
        # The author stays secret: only "a friend" reaches the TV.
        assert e.player_name(author) not in e.public_state()["say"]["text"]
        assert not any("author" in k.lower() or "secret" in k.lower() for k in e.public_state())
        assert e.secret_dares[target] == []


class TestTwentyQuestionsRace:
    def _engine(self, monkeypatch, answers=None):
        from games import twenty_ai
        from games.native_hub.engines.talk import TwentyQuestionsEngine
        from games.native_hub.engines.twenty_race import TwentyRaceEngine
        monkeypatch.setattr(twenty_ai, "configured", lambda: True)
        random.seed(3)
        room = RoomRegistry().create("twenty_questions")
        room.options = {"mode": "race"}
        roster = [room.add_player(f"p{i}", f"P{i}", f"s{i}") for i in range(3)]
        e = TwentyQuestionsEngine(room, _NullBroadcaster())
        assert isinstance(e, TwentyRaceEngine)
        e.background = False
        e.answerer = lambda secret, cat, q: (answers or {}).get(q, "no")
        room.engine = e
        room.state = RoomState.PLAYING
        e.start(roster)
        expire(e)                                  # intro -> race
        assert e.phase == "race"
        return e

    def test_everyone_asks_at_once_and_the_ai_answers(self, monkeypatch):
        e = self._engine(monkeypatch, {"Does it fly?": "yes"})
        e.handle_action("p0", "ask", {"text": "Does it fly?"})
        e.handle_action("p1", "ask", {"text": "Is it big?"})
        e.handle_action("p0", "ask", {"text": "Too fast?"})      # 2 s gap per phone
        feed = e.public_state()["feed"]
        assert [(a["name"], a["answer"]) for a in feed] == [("P0", "yes"), ("P1", "no")]
        assert e.private_state("p0")["questionsLeft"] == 9

    def test_first_right_guess_wins_and_ends_the_round(self, monkeypatch):
        e = self._engine(monkeypatch)
        e.handle_action("p1", "guess", {"text": "definitely wrong"})
        assert e.private_state("p1")["guessLockedFor"] > 0
        e.handle_action("p2", "guess", {"text": e.secret.lower()})
        assert e.phase == "reveal" and e.solver == "p2"
        assert e.room.player("p2").score == 300 + 20 * 10
        assert e.public_state()["secret"] == e.secret

    def test_the_secret_stays_off_screens_until_the_reveal(self, monkeypatch):
        e = self._engine(monkeypatch)
        assert e.public_state()["secret"] is None
        assert e.private_state("p0")["secret"] is None

    def test_classic_without_an_ai_key(self, monkeypatch):
        from games import twenty_ai
        from games.native_hub.engines.talk import TwentyQuestionsEngine
        monkeypatch.setattr(twenty_ai, "configured", lambda: False)
        room = RoomRegistry().create("twenty_questions")
        room.options = {"mode": "race"}
        assert type(TwentyQuestionsEngine(room, _NullBroadcaster())) is TwentyQuestionsEngine


def test_twenty_ai_parses_and_never_raises(monkeypatch):
    from games import twenty_ai
    assert twenty_ai._parse("Yes.") == "yes" and twenty_ai._parse("Maybe") == "sometimes"
    assert twenty_ai._parse("I cannot say") == "unsure"
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert twenty_ai.answer("Frog", "Animal", "Is it green?") == "unsure"


class TestBrowserSnakeAndLadder:
    """The old web game at /snake/ (games/snake_ladder), not the TV one."""

    def _game(self, players):
        from app import create_app
        app, socketio = create_app()
        clients = [socketio.test_client(app) for _ in range(players)]
        clients[0].emit("create_snake_room", {"player_name": "P0"})
        code = self._last(clients[0], "snake_room_created")["room_code"]
        for i, c in enumerate(clients[1:], 1):
            c.emit("join_snake_room", {"room_code": code, "player_name": f"P{i}"})
        clients[0].emit("start_snake_game", {"room_code": code})
        return code, clients

    @staticmethod
    def _last(client, name):
        return [e["args"][0] for e in client.get_received() if e["name"] == name][-1]

    def test_the_turn_is_a_player_id(self):
        _code, clients = self._game(2)
        started = self._last(clients[1], "snake_game_started")
        # The page looks the player up by this id, not by position in the list.
        assert started["current_player"] in [p["id"] for p in started["players"]]

    def test_the_next_player_is_told_when_the_one_on_turn_leaves(self):
        from games.snake_ladder.socket_events import snake_rooms
        code, clients = self._game(3)
        for c in clients:
            c.get_received()
        clients[0].emit("leave_snake_room", {"room_code": code})
        turn = self._last(clients[1], "snake_turn_changed")
        assert turn["current_player_name"] == "P1"
        clients[1].emit("snake_roll_dice", {"room_code": code, "roll": 1})
        assert snake_rooms[code]["players"][0]["position"] == 1

    def test_someone_else_leaving_does_not_move_the_turn(self):
        code, clients = self._game(3)
        for c in clients:
            c.get_received()
        clients[2].disconnect()
        names = [e["name"] for e in clients[0].get_received()]
        assert "snake_player_left" in names and "snake_turn_changed" not in names
