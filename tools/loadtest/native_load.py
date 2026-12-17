"""Load test for the Rumpus game server's /native Socket.IO namespace.

Simulates what the iOS/tvOS apps do: a TV opens a room, phones join it, the
TV starts and begins a game, the phones play it, then everyone leaves. Rooms
arrive in waves so the number playing at once climbs to ``--rooms``.

Point it at a LOCAL copy of the server, never the live one: real players use
that, and the free Render plan would fall over for everyone.

    pip install "python-socketio[asyncio_client]" aiohttp psutil
    (results and how to copy the free plan's CPU limit: docs/LOAD_TEST.md)
    python tools/loadtest/native_load.py --url http://127.0.0.1:5000 \
        --rooms 40 --play-seconds 60 --server-pid <pid>

Games played (half the rooms each):
* ``trivia``        -- 8 phones, 1 frame a second, phones answer each question
* ``last_tap``      -- 6 phones, 10 frames a second, phones tap 5x a second
  (the busiest live game: every tap is sent straight back to the room)

Prints one JSON summary on stdout: connection and join times, how late the
TV's frames arrive (``frame_gap_ms`` against 1000 ms / 100 ms nominal), how
long an action takes to come back as state (``echo_ms``), HTTP probe times,
errors, and the server's CPU and memory if ``--server-pid`` is given.
"""

import argparse
import asyncio
import collections
import json
import random
import statistics
import time
import uuid

import aiohttp
import socketio

NS = "/native"
GAMES = {
    "trivia": {"phones": 8, "nominal_gap_ms": 1000},
    "last_tap": {"phones": 6, "nominal_gap_ms": 100},
}


class Stats:
    def __init__(self):
        self.lat = collections.defaultdict(list)    # name -> [ms]
        self.errors = collections.Counter()
        self.rooms_done = 0
        self.rooms_failed = 0
        self.max_live_sockets = 0
        self.live_sockets = 0

    def add(self, name, ms):
        self.lat[name].append(ms)

    def sock(self, delta):
        self.live_sockets += delta
        self.max_live_sockets = max(self.max_live_sockets, self.live_sockets)


def pct(values, q):
    if not values:
        return None
    values = sorted(values)
    idx = min(len(values) - 1, int(round(q * (len(values) - 1))))
    return round(values[idx], 1)


def summarize(values):
    if not values:
        return {"n": 0}
    return {"n": len(values), "p50": pct(values, 0.5), "p95": pct(values, 0.95),
            "p99": pct(values, 0.99), "max": round(max(values), 1)}


async def connect(url, stats, name):
    client = socketio.AsyncClient(reconnection=False, request_timeout=15)
    t0 = time.perf_counter()
    try:
        await asyncio.wait_for(
            client.connect(url, namespaces=[NS], transports=["websocket"],
                           wait_timeout=15), 20)
    except Exception as exc:                      # noqa: BLE001 - counted, not raised
        stats.errors[f"connect_failed:{type(exc).__name__}"] += 1
        return None
    stats.add("connect_ms", (time.perf_counter() - t0) * 1000)
    stats.sock(+1)

    @client.on("disconnect", namespace=NS)
    async def _gone(*_):
        if not getattr(client, "_leaving", False):
            stats.errors[f"dropped:{name}"] += 1

    @client.on("error", namespace=NS)
    async def _err(data):
        code = (data or {}).get("code") if isinstance(data, dict) else None
        stats.errors[f"server_error:{code}"] += 1

    return client


async def close(client, stats):
    if client is None:
        return
    client._leaving = True
    try:
        await client.disconnect()
    except Exception:                              # noqa: BLE001
        pass
    stats.sock(-1)


class Phone:
    def __init__(self, url, game, stats):
        self.url, self.game, self.stats = url, game, stats
        self.pid = str(uuid.uuid4())
        self.client = None
        self.code = None
        self.joined = asyncio.Event()
        self.sent_at = None
        self.answered = set()
        self.playing = False

    async def join(self, code):
        self.code = code
        self.client = await connect(self.url, self.stats, "phone")
        if self.client is None:
            return False
        c = self.client

        @c.on("room_joined", namespace=NS)
        async def _joined(data):
            self.pid = (data or {}).get("playerID") or self.pid
            self.joined.set()

        @c.on("private_state", namespace=NS)
        async def _private(_data):
            if self.sent_at is not None:
                self.stats.add(f"echo_ms:{self.game}", (time.perf_counter() - self.sent_at) * 1000)
                self.sent_at = None

        @c.on("game_state", namespace=NS)
        async def _public(data):
            if self.game == "trivia" and self.playing:
                await self._trivia(data.get("boardState") or {})

        t0 = time.perf_counter()
        await c.emit("join_room", {"roomCode": code, "playerID": self.pid,
                                   "playerName": f"P{random.randint(1, 999)}",
                                   "clientID": self.pid}, namespace=NS)
        try:
            await asyncio.wait_for(self.joined.wait(), 15)
        except asyncio.TimeoutError:
            self.stats.errors["join_timeout"] += 1
            return False
        self.stats.add("join_ms", (time.perf_counter() - t0) * 1000)
        return True

    async def act(self, verb, data):
        self.sent_at = time.perf_counter()
        try:
            await self.client.emit("game_action", {"roomCode": self.code, "playerID": self.pid,
                                                   "action": verb, "data": data}, namespace=NS)
        except Exception:                          # noqa: BLE001
            self.stats.errors["emit_failed"] += 1

    async def _trivia(self, board):
        phase = board.get("phase")
        if phase == "category_vote" and ("vote", board.get("round")) not in self.answered:
            self.answered.add(("vote", board.get("round")))
            n = len(board.get("categories") or []) or 1
            await self.act("vote_category", {"index": random.randrange(n)})
        qid, choices = board.get("questionID"), board.get("choices") or []
        if phase in ("question", "finale_question") and qid and choices and qid not in self.answered:
            self.answered.add(qid)
            await asyncio.sleep(random.uniform(0.5, 3.0))
            await self.act("answer", {"questionID": qid, "choiceIndex": random.randrange(len(choices))})

    async def tap_loop(self, until):
        while time.time() < until and self.playing:
            await self.act("tap", {"tile": random.randrange(9)})
            await asyncio.sleep(0.2)

    async def leave(self):
        if self.client is not None and self.client.connected:
            try:
                await self.client.emit("leave_room", {"roomCode": self.code, "playerID": self.pid},
                                       namespace=NS)
            except Exception:                      # noqa: BLE001
                pass
        await close(self.client, self.stats)


async def run_room(url, game, play_seconds, stats):
    tv = await connect(url, stats, "tv")
    if tv is None:
        stats.rooms_failed += 1
        return
    joined, started, begun = asyncio.Event(), asyncio.Event(), asyncio.Event()
    box = {}
    last_frame = [None]

    @tv.on("room_joined", namespace=NS)
    async def _joined(data):
        box["code"] = ((data or {}).get("room") or {}).get("code") or (data or {}).get("room", {}).get("roomCode")
        joined.set()

    @tv.on("game_started", namespace=NS)
    async def _started(_):
        started.set()

    @tv.on("game_begun", namespace=NS)
    async def _begun(_):
        begun.set()

    @tv.on("game_state", namespace=NS)
    async def _frame(_):
        now = time.perf_counter()
        if last_frame[0] is not None and begun.is_set():
            stats.add(f"frame_gap_ms:{game}", (now - last_frame[0]) * 1000)
        last_frame[0] = now

    phones = []
    try:
        t0 = time.perf_counter()
        await tv.emit("create_room", {"gameID": game}, namespace=NS)
        await asyncio.wait_for(joined.wait(), 15)
        stats.add("create_room_ms", (time.perf_counter() - t0) * 1000)
        code = box.get("code")
        if not code:
            raise RuntimeError("no room code")

        phones = [Phone(url, game, stats) for _ in range(GAMES[game]["phones"])]
        results = await asyncio.gather(*(p.join(code) for p in phones))
        if sum(results) < 2:
            raise RuntimeError("too few phones joined")

        t0 = time.perf_counter()
        await tv.emit("start_game", {"roomCode": code}, namespace=NS)
        await asyncio.wait_for(started.wait(), 15)
        await tv.emit("begin_game", {"roomCode": code}, namespace=NS)
        await asyncio.wait_for(begun.wait(), 15)
        stats.add("start_to_begun_ms", (time.perf_counter() - t0) * 1000)

        until = time.time() + play_seconds
        for p in phones:
            p.playing = True
        if game == "last_tap":
            await asyncio.gather(*(p.tap_loop(until) for p in phones if p.client))
        else:
            await asyncio.sleep(max(0.0, until - time.time()))
        stats.rooms_done += 1
    except Exception as exc:                       # noqa: BLE001
        stats.rooms_failed += 1
        stats.errors[f"room_failed:{type(exc).__name__}:{exc}"[:80]] += 1
    finally:
        for p in phones:
            p.playing = False
        await asyncio.gather(*(p.leave() for p in phones), return_exceptions=True)
        await close(tv, stats)


async def http_probe(url, path, stop, stats):
    async with aiohttp.ClientSession() as session:
        while not stop.is_set():
            t0 = time.perf_counter()
            try:
                async with session.get(url + path, timeout=aiohttp.ClientTimeout(total=15)) as r:
                    await r.read()
                    stats.add("http_ms", (time.perf_counter() - t0) * 1000)
                    if r.status >= 400:
                        stats.errors[f"http_{r.status}"] += 1
            except Exception as exc:               # noqa: BLE001
                stats.errors[f"http_fail:{type(exc).__name__}"] += 1
            await asyncio.sleep(0.5)


async def watch_server(pid, stop, samples):
    try:
        import psutil
        proc = psutil.Process(pid)
    except Exception:                              # noqa: BLE001
        return
    procs = lambda: [proc] + proc.children(recursive=True)  # noqa: E731
    last = sum(p.cpu_times().user + p.cpu_times().system for p in procs())
    last_t = time.time()
    while not stop.is_set():
        await asyncio.sleep(2)
        try:
            ps = procs()
            cpu = sum(p.cpu_times().user + p.cpu_times().system for p in ps)
            rss = sum(p.memory_info().rss for p in ps) / 2**20
            threads = sum(p.num_threads() for p in ps)
        except Exception:                          # noqa: BLE001
            return
        now = time.time()
        samples.append({"cpu_cores": (cpu - last) / (now - last_t), "rss_mb": rss, "threads": threads})
        last, last_t = cpu, now


async def main(args):
    stats = Stats()
    stop = asyncio.Event()
    samples = []
    side = [asyncio.create_task(http_probe(args.url, args.probe_path, stop, stats)),
            asyncio.create_task(watch_server(args.server_pid, stop, samples))]
    t_start = time.time()
    tasks = []
    games = list(GAMES)
    for i in range(args.rooms):
        tasks.append(asyncio.create_task(run_room(args.url, games[i % 2], args.play_seconds, stats)))
        await asyncio.sleep(args.ramp_seconds / max(1, args.rooms))
    await asyncio.gather(*tasks)
    stop.set()
    await asyncio.gather(*side, return_exceptions=True)
    busy = samples[len(samples) // 4: max(len(samples) // 4 + 1, 3 * len(samples) // 4)] or samples
    report = {
        "rooms": args.rooms, "play_seconds": args.play_seconds,
        "rooms_done": stats.rooms_done, "rooms_failed": stats.rooms_failed,
        "peak_sockets": stats.max_live_sockets,
        "wall_seconds": round(time.time() - t_start, 1),
        "latency": {k: summarize(v) for k, v in sorted(stats.lat.items())},
        "errors": dict(stats.errors.most_common(15)),
        "server": {
            "cpu_cores_avg_mid": round(statistics.mean(s["cpu_cores"] for s in busy), 3) if busy else None,
            "cpu_cores_max": round(max(s["cpu_cores"] for s in samples), 3) if samples else None,
            "rss_mb_max": round(max(s["rss_mb"] for s in samples), 1) if samples else None,
            "threads_max": max(s["threads"] for s in samples) if samples else None,
        },
    }
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--url", default="http://127.0.0.1:5000")
    ap.add_argument("--rooms", type=int, default=20, help="rooms in total (half trivia, half last_tap)")
    ap.add_argument("--play-seconds", type=float, default=45)
    ap.add_argument("--ramp-seconds", type=float, default=20, help="spread room starts over this long")
    ap.add_argument("--probe-path", default="/play")
    ap.add_argument("--server-pid", type=int, default=0)
    asyncio.run(main(ap.parse_args()))
