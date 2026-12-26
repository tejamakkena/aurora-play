"""Daily Brain Challenge: scores and leaderboards.

The phone generates the day's five puzzles itself (seeded by the date,
so everyone gets the same set, offline). The server only keeps scores:

    POST /api/daily/score {"device", "name", "date": "YYYY-MM-DD", "score", "seconds"}
         score is the number of right answers, 0 to 5
    GET  /api/daily/leaderboard?date=YYYY-MM-DD[&device=ID]
         -> {"everyone": [...top 20], "friends": [...the device's friends + itself]}

One score per device per day: the first submission counts (no
replaying for a better score). The last 14 days are kept.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import threading
from pathlib import Path

from flask import Blueprint, jsonify, request
from utils.client_input import json_object

_lock = threading.RLock()
_KEEP_DAYS = 14
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DEVICE_RE = re.compile(r"^[A-Za-z0-9._-]{4,64}$")


def _path() -> Path:
    override = os.environ.get("DAILY_SCORES_PATH")
    if override:
        return Path(override)
    return Path(__file__).resolve().parents[1] / "data" / "daily_scores.json"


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
        path.write_text(json.dumps(data), encoding="utf-8")
    except OSError:
        pass


def _valid_date(date: str) -> bool:
    if not _DATE_RE.match(date or ""):
        return False
    try:
        day = dt.date.fromisoformat(date)
    except ValueError:
        return False
    today = dt.date.today()
    # Time zones: allow a day either side of the server's today.
    return abs((day - today).days) <= 1


#: Five questions cannot honestly be read and answered faster than this, so a
#: faster time is a made-up score rather than a quick player.
MIN_SECONDS = 5.0

QUESTIONS = 5
#: The points older phones show their player, and post as the score: 100 a
#: right answer, plus a second's bonus for every second under two minutes.
_POINTS_EACH = 100
_BONUS_SECONDS = 120


def right_answers(score, seconds: float) -> int | None:
    """How many of the five were right, or None for a score nobody can get.

    The board ranks by right answers, then by time. Older phones
    post their points instead ("483"), which this board
    used to refuse, so no score was ever kept. The points say exactly how
    many were right once the speed bonus is taken off."""
    if not isinstance(score, int) or isinstance(score, bool):
        return None
    if 0 <= score <= QUESTIONS:
        return score
    right, left_over = divmod(score - max(0, _BONUS_SECONDS - int(seconds)), _POINTS_EACH)
    return right if left_over == 0 and 1 <= right <= QUESTIONS else None


def submit(device: str, name: str, date: str, score: int, seconds: float,
           player: str | None = None) -> bool:
    """Record a score; False if invalid or already submitted today.

    `player` is the verified Game Center player (games/gc_auth.py). Only
    scores that carry one are ever shown: a score nobody signed in for is
    a made-up score."""
    if not isinstance(player, str) or len(player) != 16:
        return False
    if not _DEVICE_RE.match(device or "") or not _valid_date(date):
        return False
    try:
        seconds = float(seconds)
    except (TypeError, ValueError, OverflowError):
        return False
    if not MIN_SECONDS <= seconds < 24 * 3600:
        return False
    right = right_answers(score, seconds)
    if right is None:
        return False
    with _lock:
        data = _load()
        day = data.setdefault(date, {})
        # Drop anything saved before scores needed a Game Center sign-in.
        for key in [k for k, row in day.items() if not row.get("gc")]:
            del day[key]
        if device in day or any(row.get("gc") == player for row in day.values()):
            return False                    # one try a day, per phone and per player
        day[device] = {"name": " ".join(str(name or "Player").split())[:24] or "Player",
                       "score": right, "seconds": round(seconds, 1), "gc": player}
        for old in sorted(data)[:-_KEEP_DAYS]:
            data.pop(old, None)
        _save(data)
        return True


def _ranked(rows: dict) -> list[dict]:
    rows = {d: r for d, r in rows.items() if r.get("gc")}      # verified players only
    ordered = sorted(rows.items(), key=lambda kv: (-kv[1]["score"], kv[1]["seconds"]))
    # Device ids stay off the public board: they are what a phone saves
    # under, so they are kept to the phone that owns them.
    return [{"name": r["name"], "score": r["score"], "seconds": r["seconds"],
             "rank": i + 1} for i, (d, r) in enumerate(ordered)]


def leaderboard(date: str, device: str | None = None) -> dict:
    with _lock:
        day = _load().get(date, {})
    everyone = _ranked(day)
    friends = []
    if device:
        from games import profiles
        circle = {device} | {f["id"] for f in profiles.friends_of(device)}
        friends = _ranked({d: r for d, r in day.items() if d in circle})
    return {"everyone": everyone[:20], "friends": friends}


daily_bp = Blueprint("daily", __name__)


@daily_bp.route("/daily/score", methods=["POST"])
def daily_score():
    body = json_object()
    from games import gc_auth
    device = str(body.get("device") or "")
    if not _DEVICE_RE.match(device):
        return jsonify({"success": False, "error": "bad device"}), 400
    player, refused = gc_auth.require_player(device)
    if refused:
        return refused
    ok = submit(device, str(body.get("name") or ""),
                str(body.get("date") or ""), body.get("score"), body.get("seconds"),
                player=player)
    return jsonify({"success": ok}), (200 if ok else 400)


@daily_bp.route("/daily/leaderboard", methods=["GET"])
def daily_leaderboard():
    date = request.args.get("date") or dt.date.today().isoformat()
    if not _DATE_RE.match(date):
        return jsonify({"success": False, "error": "bad date"}), 400
    device = request.args.get("device") or None
    if device and not _DEVICE_RE.match(device):
        device = None
    return jsonify({"success": True, "date": date, **leaderboard(date, device)})
