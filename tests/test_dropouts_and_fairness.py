"""Phones that drop, come back or walk out, and people who try it on.

The rule these pin: a dropped phone (a locked screen, an app switch, a Wi-Fi
blip) costs its player nothing for DROP_GRACE_SECONDS, an answer already given
always counts, and only someone who taps Leave is gone at once. And: knowing a
player's id, which every board shows, lets nobody act for them.
"""

import time

import pytest

from app import create_app
from games.native_hub import broadcast
from games.native_hub.registry import ENGINES
from utils.room_manager import DROP_GRACE_SECONDS, Room, RoomState, rooms

NS = "/native"
KEY_A, KEY_B = "a" * 32, "b" * 32


@pytest.fixture
def server():
    rooms.clear()
    yield create_app("default")
    rooms.clear()


def events(client, name):
    return [e["args"][0] for e in client.get_received(NS) if e["name"] == name]


def client(server):
    app, socketio = server
    return socketio.test_client(app, namespace=NS)


def join(server, code, pid, key=None, launch=None):
    phone = client(server)
    phone.emit("join_room", {"roomCode": code, "playerName": pid, "playerID": pid, "isTV": False,
                             "seatKey": key, "clientID": launch or pid}, namespace=NS)
    return phone


def table(server, game, players=3, start=True, keys=True):
    tv = client(server)
    tv.emit("create_room", {"gameID": game, "hostName": "TV", "hostID": "tv-1"}, namespace=NS)
    code = events(tv, "room_updated")[-1]["code"]
    phones = [join(server, code, f"dev-{i}", key=f"{i}" * 32 if keys else None)
              for i in range(players)]
    if start:
        tv.emit("start_game", {"roomCode": code}, namespace=NS)
        tv.emit("begin_game", {"roomCode": code}, namespace=NS)
        assert rooms.get(code).phase == "play"
    return tv, code, phones


def act(phone, code, pid, verb, **data):
    phone.emit("game_action", {"roomCode": code, "playerID": pid, "action": verb, "data": data},
               namespace=NS)


def age(room, pid, seconds):
    room.player(pid).disconnected_at = time.time() - seconds


# ---- nobody acts for anybody else --------------------------------------------

class TestSeatsBelongToTheirPhones:
    def test_a_stranger_cannot_throw_a_player_out(self, server):
        _, code, _ = table(server, "trivia", start=False)
        client(server).emit("leave_room", {"roomCode": code, "playerID": "dev-1"}, namespace=NS)
        assert rooms.get(code).player("dev-1").connected

    def test_another_player_cannot_throw_a_player_out(self, server):
        _, code, phones = table(server, "trivia", start=False)
        phones[0].emit("leave_room", {"roomCode": code, "playerID": "dev-1"}, namespace=NS)
        room = rooms.get(code)
        assert room.player("dev-1").connected
        assert room.player("dev-0") is None              # it was their own Leave

    def test_only_your_own_ready_tick(self, server):
        _, code, phones = table(server, "trivia", start=False)
        phones[0].emit("player_ready", {"roomCode": code, "playerID": "dev-1"}, namespace=NS)
        assert not rooms.get(code).player("dev-1").is_ready
        phones[1].emit("player_ready", {"roomCode": code, "playerID": "dev-1"}, namespace=NS)
        assert rooms.get(code).player("dev-1").is_ready

    def test_a_dropped_hand_cannot_be_taken_over(self, server):
        _, code, phones = table(server, "poker")
        phones[1].disconnect(namespace=NS)
        for key in (None, KEY_B):
            thief = join(server, code, "dev-1", key=key)
            assert events(thief, "error")[-1]["code"] == "GAME_IN_PROGRESS"
        assert not rooms.get(code).player("dev-1").connected

    def test_the_owner_gets_it_back_even_after_a_crash(self, server):
        _, code, phones = table(server, "poker")
        phones[1].disconnect(namespace=NS)
        back = join(server, code, "dev-1", key="1" * 32, launch="a-new-launch")
        got = back.get_received(NS)
        assert rooms.get(code).player("dev-1").connected
        hand = [e for e in got if e["name"] == "private_state"][-1]["args"][0]["privateData"]["hand"]
        assert len(hand) == 2

    def test_a_crash_the_server_has_not_noticed_yet(self, server):
        # The app was killed and reopened at once: the old socket still looks alive.
        _, code, _ = table(server, "poker")
        back = join(server, code, "dev-1", key="1" * 32, launch="a-new-launch")
        assert events(back, "room_joined")[-1]["playerID"] == "dev-1"
        assert len(rooms.get(code).players) == 3

    def test_an_older_app_without_a_key_still_comes_back(self, server):
        _, code, phones = table(server, "poker", keys=False)
        phones[1].disconnect(namespace=NS)
        back = join(server, code, "dev-1")
        assert events(back, "room_joined")[-1]["playerID"] == "dev-1"

    def test_the_key_is_never_sent_out(self, server):
        tv, code, _ = table(server, "trivia", start=False)
        assert "0" * 32 not in str(rooms.get(code).to_json())
        assert "0" * 32 not in str(tv.get_received(NS))

    def test_a_board_cannot_play_for_a_phone(self, server):
        _, code, _ = table(server, "connect4", players=2)
        fake = client(server)
        fake.emit("join_room", {"roomCode": code, "playerName": "x", "playerID": "x", "isTV": True},
                  namespace=NS)
        inner = rooms.get(code).engine.inner
        act(fake, code, inner.current_player_id(), "drop", column=0)
        assert all(cell == "" for row in inner.grid for cell in row)
        assert events(fake, "error")[-1]["code"] == "NOT_IN_ROOM"

    def test_the_remote_still_plays_a_solo_game_after_a_reconnect(self, server):
        tv = client(server)
        tv.emit("create_room", {"gameID": "roulette", "hostName": "TV", "hostID": "tv-1",
                                "solo": True}, namespace=NS)
        code = events(tv, "room_updated")[-1]["code"]
        tv.emit("start_game", {"roomCode": code}, namespace=NS)
        tv.emit("begin_game", {"roomCode": code}, namespace=NS)
        tv.disconnect(namespace=NS)
        tv = client(server)
        tv.emit("join_room", {"roomCode": code, "playerName": "TV", "playerID": "tv-1",
                              "isTV": True}, namespace=NS)
        act(tv, code, "tv-1", "place_bet", target="red", amount=10)
        assert rooms.get(code).engine.bets["tv-1"] == {"red": 10}


class TestRoomsDoNotPileUp:
    def test_opening_another_room_gives_up_the_first(self, server):
        tv = client(server)
        for _ in range(5):
            tv.emit("create_room", {"gameID": "trivia", "hostName": "TV", "hostID": "t"}, namespace=NS)
        assert len(rooms) == 1

    def test_a_script_is_slowed_down(self, server):
        tv = client(server)
        for _ in range(20):
            tv.emit("create_room", {"gameID": "trivia", "hostName": "TV", "hostID": "t"}, namespace=NS)
        assert events(tv, "error")[-1]["code"] == "SLOW_DOWN"

    def test_joining_another_room_leaves_no_ghost(self, server):
        _, first, phones = table(server, "trivia", start=False)
        _, second, _ = table(server, "trivia", players=1, start=False)
        phones[1].emit("join_room", {"roomCode": second, "playerName": "x", "playerID": "dev-1",
                                     "seatKey": "1" * 32, "isTV": False}, namespace=NS)
        assert rooms.get(first).player("dev-1") is None
        assert rooms.get(second).player("dev-1").connected

    def test_a_bad_confidence_does_not_break_the_mic(self, server):
        _, code, phones = table(server, "trivia", start=False)
        phones[0].emit("claim_mic", {"roomCode": code, "playerID": "dev-0"}, namespace=NS)
        phones[0].emit("voice_transcript", {"roomCode": code, "text": "hi", "confidence": "loud"},
                       namespace=NS)
        assert events(phones[1], "voice_transcript")[-1]["confidence"] == 0.0


# ---- a dropped phone loses nothing --------------------------------------------

ANSWERS = [
    ("herd", "answer", {"text": "pizza"}, "submissions"),
    ("bluff_it", "submit_lie", {"text": "a goat"}, "submissions"),
    ("npat", "submit", {"name": "x"}, "submissions"),
    ("sealed_auction", "bid", {"amount": 5}, "submissions"),
    ("most_likely_to", "vote", {"targetID": "dev-1"}, "votes"),
    ("would_rather", "vote", {"side": "a"}, "votes"),
]


@pytest.mark.parametrize("game,verb,data,where", ANSWERS)
@pytest.mark.parametrize("gone_for", [3, 60])
def test_an_answer_given_is_kept(server, game, verb, data, where, gone_for):
    _, code, phones = table(server, game)
    room = rooms.get(code)
    act(phones[0], code, "dev-0", verb, **data)
    phones[0].disconnect(namespace=NS)
    age(room, "dev-0", gone_for)
    broadcast.settle_absences(room)
    assert "dev-0" in getattr(room.engine, where)


@pytest.mark.parametrize("game,players", [
    ("connect4", 2), ("battleship", 2), ("snake_ladder", 3), ("ludo", 3), ("poker", 3), ("teen_patti", 3)])
def test_a_blip_keeps_your_turn_and_a_long_absence_passes_it(server, game, players):
    _, code, phones = table(server, game, players=players)
    room = rooms.get(code)
    engine = getattr(room.engine, "inner", None) or room.engine
    pid = engine.current_player_id()
    phones[int(pid[-1])].disconnect(namespace=NS)
    broadcast.settle_absences(room)
    room.engine.tick(0.1)
    assert engine.current_player_id() == pid
    assert pid not in getattr(engine, "folded", ())
    age(room, pid, DROP_GRACE_SECONDS + 1)
    broadcast.settle_absences(room)
    room.engine.tick(0.1)
    assert engine.current_player_id() != pid


def test_the_engine_hears_about_a_long_absence_once_and_about_the_return(server):
    _, code, phones = table(server, "herd")
    room = rooms.get(code)
    calls = []
    room.engine.on_player_leave = lambda pid: calls.append(("gone", pid))
    room.engine.on_player_join = lambda p: calls.append(("back", p.id))
    phones[1].disconnect(namespace=NS)
    broadcast.settle_absences(room)
    assert calls == []
    age(room, "dev-1", DROP_GRACE_SECONDS + 1)
    broadcast.settle_absences(room)
    broadcast.settle_absences(room)
    assert calls == [("gone", "dev-1")]
    join(server, code, "dev-1", key="1" * 32)
    assert calls == [("gone", "dev-1"), ("back", "dev-1")]


def test_leaving_on_purpose_is_at_once(server):
    _, code, phones = table(server, "herd")
    room = rooms.get(code)
    act(phones[0], code, "dev-0", "answer", text="pizza")
    phones[0].emit("leave_room", {"roomCode": code, "playerID": "dev-0"}, namespace=NS)
    assert not room.player("dev-0").present
    assert "dev-0" not in room.engine.submissions


def test_a_phone_asleep_through_the_rules_is_still_dealt_in(server):
    tv, code, phones = table(server, "poker", players=4, start=False)
    tv.emit("start_game", {"roomCode": code}, namespace=NS)
    phones[2].disconnect(namespace=NS)
    tv.emit("begin_game", {"roomCode": code}, namespace=NS)
    assert rooms.get(code).engine.order == [f"dev-{i}" for i in range(4)]


# ---- turning up late -----------------------------------------------------------

LATE = sorted(g for g, cls in ENGINES.items() if cls.late_join)


def test_the_party_games_take_latecomers():
    assert {"trivia", "herd", "bluff_it", "would_rather", "truth_or_dare"} <= set(LATE)
    assert not {"poker", "mafia", "connect4", "odd_one_out", "ludo"} & set(LATE)


@pytest.mark.parametrize("game", LATE)
def test_a_late_friend_can_play(server, game):
    _, code, _ = table(server, game, players=4)
    late = join(server, code, "dev-late", key=KEY_A)
    got = late.get_received(NS)
    assert [e for e in got if e["name"] == "private_state"]
    engine = rooms.get(code).engine
    for _ in range(3):
        engine.tick(0.1)
    engine.public_state()
    assert any(r["playerID"] == "dev-late" for r in broadcast.final_results(rooms.get(code), engine.results()))


# ---- fairer single games --------------------------------------------------------

def seated(game, n):
    room = Room(code="ABCDEF", game_id=game)
    for i in range(n):
        room.add_player(f"p{i}", f"P{i}", f"s{i}")
    room.state = RoomState.PLAYING
    engine = ENGINES[game](room, None)
    engine.start(list(room.players))
    return room, engine


def test_the_phone_cannot_choose_its_dice():
    _, e = seated("snake_ladder", 2)
    e._throw = lambda: 2
    e.handle_action("p0", "roll", {"value": 6})
    assert e.last_roll["p0"] == 2


def test_a_leaver_does_not_pass_on_their_die():
    room, e = seated("ludo", 3)
    e.die, e.rolled = 6, True
    room.leave_player("p0")
    e.on_player_leave("p0")
    assert e.current_player_id() == "p1" and not e.rolled


class TestPokerSidePots:
    def pay(self, invested, scores, folded=()):
        _, e = seated("poker", len(invested))
        e.chips = {pid: 0 for pid in e.order}
        e.invested = {f"p{i}": n for i, n in enumerate(invested)}
        e.pot = sum(invested)
        e._pay_pots({f"p{i}": s for i, s in enumerate(scores) if i not in folded})
        assert sum(e.chips.values()) == sum(invested)      # no chip made or lost
        return [e.chips[f"p{i}"] for i in range(len(invested))]

    def test_a_short_all_in_wins_only_what_it_covered(self):
        assert self.pay([100, 500, 500], [9, 5, 3]) == [300, 800, 0]

    def test_an_uncalled_bet_comes_back(self):
        assert self.pay([100, 500], [9, 1]) == [200, 400]

    def test_three_levels(self):
        assert self.pay([50, 200, 600, 600], [9, 8, 7, 1]) == [200, 450, 800, 0]

    def test_a_tie_splits_only_the_shared_part(self):
        assert self.pay([100, 100, 300], [5, 5, 1]) == [150, 150, 200]

    def test_folded_chips_stay_in(self):
        assert self.pay([400, 100, 200], [0, 9, 5], folded=(0,)) == [0, 300, 400]


class TestHeist:
    def test_the_thieves_have_enough_rounds(self):
        from collections import deque

        from games.native_hub.engines import legacy_new as L
        steps, queue = {L.VAULT: 0}, deque([L.VAULT])
        while queue:
            col, row = queue.popleft()
            for nxt in ((col + 1, row), (col - 1, row), (col, row + 1), (col, row - 1)):
                if nxt not in steps and L._in_bounds(nxt) and L._tile_type(nxt) != "wall":
                    steps[nxt] = steps[(col, row)] + 1
                    queue.append(nxt)
        assert 2 * min(steps[e] for e in L.EXITS) < L.MAX_ROUNDS

    def test_a_camera_rests_a_round_and_stays_secret_until_the_reveal(self):
        _, e = seated("heist", 3)
        e.handle_action(e.guard_id, "set_cameras", {"cameras": ["cam_tl", "cam_br", "cam_tr"]})
        assert e.active_ids == ["cam_tl", "cam_br"]
        assert e.public_state()["cameraPositions"] == []
        e.deadline = 0
        e.tick(1)
        assert e.phase == "reveal" and len(e.public_state()["cameraPositions"]) == 2
        e.deadline = 0
        e.tick(1)
        assert e.private_state(e.guard_id)["rechargingCameras"] == ["cam_br", "cam_tl"]
        e.handle_action(e.guard_id, "set_cameras", {"cameras": ["cam_tl", "cam_bl"]})
        assert e.active_ids == ["cam_bl"]

    def test_junk_from_a_phone_is_ignored(self):
        _, e = seated("heist", 3)
        e.handle_action(e.guard_id, "set_cameras", {"cameras": [["x"], None, "cam_tl"]})
        assert e.active_ids == ["cam_tl"]


def test_teen_patti_plays_several_hands_and_keeps_every_chip():
    _, e = seated("teen_patti", 3)
    for _ in range(400):
        if e.is_over():
            break
        pid = e.current_player_id()
        e.handle_action(pid, "call", {})
        assert sum(e.chips.values()) + e.pot == 1500
        if e.next_hand_at:
            assert e.public_state()["showdown"]
            e.next_hand_at = 1.0
        e.tick(0.1)
    assert e.is_over() and e.hand_number == e.MAX_HANDS


def test_an_all_in_player_is_never_folded_for_having_no_chips():
    _, e = seated("teen_patti", 2)
    e.chips["p0"] = 5
    e.handle_action("p0", "bet", {})
    assert e.next_hand_at and "p0" not in e.folded


class TestDefuse:
    def test_no_symbol_is_listed_twice(self):
        from games.native_hub.engines.duel import SYMBOLS
        assert len(set(SYMBOLS)) == len(SYMBOLS)

    def test_the_manual_always_leads_to_the_answer(self):
        _, e = seated("defuse", 3)
        for _ in range(300):
            m = e._wires()
            rule, otherwise = m["manual"]
            colour = rule.split("exactly one ")[1].split(" ")[0].lower()
            place = otherwise.split("cut the ")[1].split(" ")[0]
            if m["wires"].count(colour) == 1:
                want = m["wires"].index(colour)
            else:
                want = {"FIRST": 0, "SECOND": 1, "LAST": len(m["wires"]) - 1}[place]
            assert m["answer"] == want
            b = e._button()
            said = f"{b['colour'].upper()} and says {b['label']},"
            assert (b["answer"] == "hold") == any(said in line for line in b["manual"])
            s = e._symbols()
            listed = s["manual"][1].split(" ")
            assert s["symbols"][s["answer"]] == min(s["symbols"], key=listed.index)

    def test_the_bomb_moves_on(self):
        room, e = seated("defuse", 3)
        first = e.defuser
        m = e.current_module()
        e.handle_action(first, "cut", {"index": m["answer"]})
        assert e.module_index == 1 and e.defuser != first
        second = e.defuser
        room.leave_player(second)
        e.on_player_leave(second)
        assert e.defuser not in (None, second)


class TestCipherGrid:
    def test_the_turn_cannot_be_thrown_away_before_the_clue(self):
        _, e = seated("cipher_grid", 4)
        mate = next(p for p, t in e.teams.items() if t == e.turn and p not in e.spymasters.values())
        e.handle_action(mate, "end_turn", {})
        assert e.turn == e.RED
        e.handle_action(e.spymasters[e.RED], "give_clue", {"word": "zzz", "count": 1})
        e.handle_action(mate, "end_turn", {})
        assert e.turn == e.BLUE

    def test_a_word_on_the_board_is_no_clue(self):
        _, e = seated("cipher_grid", 4)
        boss = e.spymasters[e.RED]
        e.handle_action(boss, "give_clue", {"word": e.words[0].upper(), "count": 1})
        assert not e.guesses_left and "on the board" in e.private_state(boss)["clueProblem"]


def test_odd_one_out_needs_most_of_the_table_to_call_the_vote():
    _, e = seated("odd_one_out", 5)
    e.handle_action("p0", "call_vote", {})
    e.handle_action("p0", "call_vote", {})          # changed their mind
    e.handle_action("p1", "call_vote", {})
    e.handle_action("p2", "call_vote", {})
    assert e.phase == "question"
    e.handle_action("p3", "call_vote", {})
    assert e.phase == "vote"


class TestBluffIt:
    def test_the_truth_never_stands_alone(self):
        _, e = seated("bluff_it", 3)
        e.advance()
        assert len(e.options) == e.MIN_OPTIONS
        assert sum(o["ownerID"] is None for o in e.options) == 1

    def test_typing_the_truth_is_answered(self):
        _, e = seated("bluff_it", 3)
        e.handle_action("p0", "submit_lie", {"text": e.truth})
        assert e.private_state("p0")["toldTruth"] and "p0" not in e.submissions
        e.handle_action("p0", "submit_lie", {"text": "a goat"})
        assert not e.private_state("p0")["toldTruth"]

    def test_the_same_lie_is_shared(self):
        _, e = seated("bluff_it", 4)
        e.handle_action("p0", "submit_lie", {"text": "A goat"})
        e.handle_action("p1", "submit_lie", {"text": "a goat"})
        e.advance()
        shared = next(i for i, o in enumerate(e.options) if o["ownerID"] == "p0")
        e.handle_action("p1", "pick", {"index": shared})
        assert "p1" not in e.picks
        e.handle_action("p2", "pick", {"index": shared})
        e.advance()
        assert e.scores["p0"] == e.scores["p1"] == e.POINTS_PER_FOOL


def test_the_first_full_sheet_starts_the_count():
    _, e = seated("npat", 3)
    a = e.letter
    e.handle_action("p0", "submit", {"name": a + "nn", "place": "", "animal": "", "thing": ""})
    assert e.seconds_left() > e.HURRY_SECONDS
    from games.native_hub.engines import _content as C
    e.handle_action("p1", "submit", {f: a + "nn" for f in C.NPAT_FIELDS})
    assert e.seconds_left() <= e.HURRY_SECONDS
    assert e.private_state("p0")["hurryName"] == "P1" and not e.private_state("p1")["hurryName"]


def test_mind_meld_forgives_spelling_and_caps_length():
    _, e = seated("mind_meld", 3)
    for pid, word in (("p0", "Idli"), ("p1", "idly"), ("p2", "x" * 9000)):
        e.handle_action(pid, "word", {"word": word})
    e.tick(0.1)
    assert e.scores == {"p0": 100, "p1": 100, "p2": 0}
    assert len(e.submissions["p2"]) == e.MAX_WORD


def test_an_actor_may_swap_a_title_twice():
    _, e = seated("bollywood_charades", 4)
    seen = {e.title}
    for _ in range(3):
        e.handle_action(e.actor, "pass", {})
        seen.add(e.title)
    assert len(seen) == 3 and e.private_state(e.actor)["passesLeft"] == 0


class TestMafia:
    def test_the_day_grows_with_the_table(self):
        _, small = seated("mafia", 5)
        _, big = seated("mafia", 12)
        assert small._day_seconds() == 60 and big._day_seconds() == 130

    def test_a_leaver_is_out_of_the_story(self):
        room, e = seated("mafia", 6)
        gone = next(p for p, r in e.roles.items() if r == "mafia")
        room.leave_player(gone)
        e.on_player_leave(gone)
        assert e.is_over() and e.winner == "villagers"
        assert all(p["revealedRole"] for p in e.public_state()["players"])


def test_going_broke_at_roulette_is_not_the_end():
    _, e = seated("roulette", 2)
    e.chips["p0"] = 10
    e.handle_action("p0", "place_bet", {"target": "7", "amount": 10})
    e.is_spinning, e.spin_deadline, e.pending_result = True, 0.0, 8
    e.tick(0.1)
    assert e.chips["p0"] == e.LOAN_CHIPS


def test_a_failed_answerer_costs_no_question(monkeypatch):
    from games.native_hub.engines.twenty_race import TwentyRaceEngine
    room = Room(code="ABCDEF", game_id="twenty_questions")
    for i in range(2):
        room.add_player(f"p{i}", f"P{i}", f"s{i}")
    monkeypatch.setattr(TwentyRaceEngine, "background", False)
    e = TwentyRaceEngine(room, None)
    e.start(list(room.players))
    e.enter_phase("race")
    e.answerer = lambda *_: None
    e.handle_action("p0", "ask", {"text": "Is it alive?"})
    assert e.asked["p0"] == 0 and e.asks[-1]["answer"] == "unsure"
