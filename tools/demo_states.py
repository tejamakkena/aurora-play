#!/usr/bin/env python3
"""Made-up game states for CI's pictures of screens that need a full table.

Plays one seeded round of a game on the real engine and saves what the TV and
one phone are sent at each step:

    python3 tools/demo_states.py                            write ios/demo-states/*.json
    python3 tools/demo_states.py altered_memory reveal public    print one screen's state

The iOS workflow hands these to debug builds (ios/Shared/DemoState.swift).
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "ios" / "demo-states"
NAMES = ("Asha", "Ben", "Chloe", "Dev", "Ella")


class _Quiet:
    def state(self): pass
    def room_update(self): pass
    def error(self, *args, **kwargs): pass


def _seat(game: str, engine_class, seed: int):
    """A table of five on the real engine, and a way to save a screen."""
    from utils.room_manager import RoomRegistry, RoomState

    room = RoomRegistry().create(game)
    for i, name in enumerate(NAMES):
        room.add_player(f"p{i}", name, f"s{i}")
    engine = room.engine = engine_class(room, _Quiet())
    engine.rng = random.Random(seed)
    room.state = RoomState.PLAYING
    engine.start(list(room.players))
    out = {}

    def save(screen):
        out[screen] = json.loads(json.dumps(
            {"public": engine.public_state(), "private": engine.private_state("p0")}))
    return engine, save, out


def altered_memory() -> dict:
    from games.native_hub.engines.altered_memory import AlteredMemoryEngine

    engine, save, out = _seat("altered_memory", AlteredMemoryEngine, 12)
    people = random.Random(3)
    engine.advance()
    engine.altered = "p1"
    save("look")
    while engine.phase != "vote":
        engine.advance()
        question = engine.question()
        if engine.phase == "ask":
            save(f"ask{engine.question_index + 1}")
            for pid in engine.lookers:
                own = question["copy" if pid == engine.altered else "truth"]
                other = people.choice(question["options"])["id"]
                engine.handle_action(pid, "answer", {"option": own if people.random() < 0.75 else other})
        elif engine.phase == "compare":
            save(f"compare{engine.question_index + 1}")
    for pid, target in zip(engine.lookers, ("p1", "p1", "p3", "p1", "p3")):
        engine.handle_action(pid, "vote", {"targetID": target})
    save("vote")
    engine.advance()
    save("reveal")
    return out


def shared_kolam() -> dict:
    from games.native_hub.engines.shared_kolam import LETTERS, SharedKolamEngine

    engine, save, out = _seat("shared_kolam", SharedKolamEngine, 7)
    save("first")                                     # the board that teaches it
    engine.round = 4                                  # a five by five board
    engine.wins = 2
    engine.start_round()
    save("look")
    engine.advance()
    for j in engine.board["answer"]:
        engine.handle_action(engine.owner(j), "turn", {"letter": LETTERS[j]})
        if engine.phase == "turn":
            save("turn")
    save("done")
    return out


def knot_alone() -> dict:
    from games.native_hub.engines.knot_alone import KnotAloneEngine

    engine, save, out = _seat("knot_alone", KnotAloneEngine, 5)

    def play(side, moves):
        for rope, end, hole in moves:
            engine.handle_action(engine.owner(side, rope), "move", {"rope": rope, "end": end, "hole": hole})

    save("first")                                     # the knot that teaches it
    engine.round = 4                                  # seven ropes
    engine.sides[0].wins = 2
    engine.start_round()
    engine.advance()
    knot = engine.sides[0].knot
    play(engine.sides[0], knot.board.answer[:2])
    save("free")
    play(engine.sides[0], knot.board.answer[2:])
    save("done")

    engine.race = True                                # the same table as two teams
    engine.round = 3
    engine.sides = engine._teams([p.id for p in engine.room.players])
    engine.start_round()
    engine.advance()
    for side, done in zip(engine.sides, (3, 1)):
        play(side, side.knot.board.answer[:done])
    save("race")
    return out


GAMES = {"altered_memory": altered_memory, "shared_kolam": shared_kolam, "knot_alone": knot_alone}


def build(game: str) -> dict:
    sys.path.insert(0, str(ROOT))
    return GAMES[game]()


def main(argv: list[str]) -> int:
    if len(argv) == 3:
        saved = json.loads((FOLDER / f"{argv[0]}.json").read_text(encoding="utf-8"))
        print(json.dumps(saved[argv[1]][argv[2]]))
    else:
        FOLDER.mkdir(parents=True, exist_ok=True)
        for game in GAMES:
            (FOLDER / f"{game}.json").write_text(json.dumps(build(game), indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
