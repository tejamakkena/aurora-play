"""Brain Battle folded into Trivia as the Brain Teasers category door."""

import random

from games import game_night
from games.native_hub.engines.trivia_show import (
    BRAIN_CATEGORY, TriviaEngine, brain_questions,
)
from utils.room_manager import RoomRegistry, RoomState


class _Null:
    def state(self): pass
    def room_update(self): pass
    def error(self, *a, **k): pass


def test_brain_questions_look_like_trivia_questions():
    qs = brain_questions(rng=random.Random(5))
    assert len(qs) >= 10
    for category, text, choices, answer in qs:
        assert category == BRAIN_CATEGORY and text
        assert len(choices) == 4 and 0 <= answer < 4


def test_an_english_trivia_game_offers_the_brain_teasers_door():
    random.seed(4)
    room = RoomRegistry().create("trivia")
    roster = [room.add_player(f"p{i}", f"P{i}", f"s{i}") for i in range(3)]
    e = TriviaEngine(room, _Null())
    room.engine, room.state = e, RoomState.PLAYING
    e.start(roster)
    assert any(q[0] == BRAIN_CATEGORY for q in e.pool)
    assert BRAIN_CATEGORY in e._offer_categories()


def test_brain_battle_is_off_the_game_night_list():
    assert "brain_battle" not in game_night.CATALOG
