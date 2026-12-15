"""After-game feedback: a "Loved it" or "Skip next time" tap on every phone.

Counts only, per game, so the owner can see which games land at real
parties. Nothing about who tapped is kept.

    socket  game_feedback {roomCode, playerID, verdict: "love" | "skip"}
    GET     /api/feedback   -> {"games": {game_id: {"love": n, "skip": n}}}
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path

from flask import Blueprint, jsonify

VERDICTS = ("love", "skip")
_lock = threading.Lock()


def _path() -> Path:
    override = os.environ.get("GAME_FEEDBACK_PATH")
    if override:
        return Path(override)
    return Path(__file__).resolve().parents[1] / "data" / "game_feedback.json"


def _load() -> dict:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save(data: dict) -> None:
    try:
        path = _path()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data), encoding="utf-8")
        tmp.replace(path)
    except OSError:
        pass


def _bump(data: dict, game_id: str, verdict: str, by: int) -> None:
    row = data.setdefault(game_id, {"love": 0, "skip": 0})
    row[verdict] = max(0, int(row.get(verdict, 0)) + by)


def record(room, player_id: str, verdict: str) -> bool:
    """One vote per phone per finished game; a phone may change its mind.

    The caller holds ``room.lock`` and has checked the room is on results.
    """
    if verdict not in VERDICTS:
        return False
    votes = room.feedback
    old = votes.get(player_id)
    if old == verdict:
        return False
    votes[player_id] = verdict
    with _lock:
        data = _load()
        if old in VERDICTS:
            _bump(data, room.game_id, old, -1)
        _bump(data, room.game_id, verdict, +1)
        _save(data)
    return True


def tally(room) -> dict:
    votes = list(room.feedback.values())
    return {"love": votes.count("love"), "skip": votes.count("skip")}


def summary() -> dict:
    with _lock:
        return _load()


feedback_bp = Blueprint("feedback", __name__)


@feedback_bp.route("/feedback", methods=["GET"])
def feedback_summary():
    return jsonify({"games": summary()})
