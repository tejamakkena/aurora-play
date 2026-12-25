#!/usr/bin/env python3
"""Made-up game states for CI's pictures of screens that need a full table.

Plays one seeded round of Altered Memory on the real engine and saves what the
TV and one phone are sent at each step:

    python3 tools/demo_states.py                       write ios/demo-states/altered_memory.json
    python3 tools/demo_states.py reveal public         print one screen's state

The iOS workflow hands these to debug builds (ios/Shared/DemoState.swift).
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILE = ROOT / "ios" / "demo-states" / "altered_memory.json"
NAMES = ("Asha", "Ben", "Chloe", "Dev", "Ella")


class _Quiet:
    def state(self): pass
    def room_update(self): pass
    def error(self, *args, **kwargs): pass


def build() -> dict:
    sys.path.insert(0, str(ROOT))
    from games.native_hub.engines.altered_memory import AlteredMemoryEngine
    from utils.room_manager import RoomRegistry, RoomState

    room = RoomRegistry().create("altered_memory")
    for i, name in enumerate(NAMES):
        room.add_player(f"p{i}", name, f"s{i}")
    engine = room.engine = AlteredMemoryEngine(room, _Quiet())
    engine.rng = random.Random(12)
    people = random.Random(3)
    room.state = RoomState.PLAYING
    engine.start(list(room.players))
    out = {}

    def save(screen):
        out[screen] = {"public": engine.public_state(), "private": engine.private_state("p0")}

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


def main(argv: list[str]) -> int:
    if len(argv) == 2:
        print(json.dumps(json.loads(FILE.read_text(encoding="utf-8"))[argv[0]][argv[1]]))
    else:
        FILE.parent.mkdir(parents=True, exist_ok=True)
        FILE.write_text(json.dumps(build(), indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
