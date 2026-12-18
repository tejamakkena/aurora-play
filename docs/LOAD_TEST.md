# Server load test

`tools/loadtest/native_load.py` plays the `/native` protocol the way the apps
do: a TV opens a room, phones join, the TV starts and begins the game, the
phones play, everyone leaves. Half the rooms play Trivia (8 phones, 1 update a
second, phones answer each question); half play Last Tap (6 phones, 10 updates
a second, every phone tapping 5 times a second, the busiest live game).

Run it against a local copy, never the live server:

```
pip install -r requirements.txt "python-socketio[asyncio_client]" aiohttp psutil
gunicorn -c gunicorn.conf.py wsgi:app &            # or: python app.py
python tools/loadtest/native_load.py --rooms 20 --play-seconds 45 --server-pid <pid>
```

To copy Render's free plan (0.1 CPU) on Linux, put the server in a cgroup with
`cpu.cfs_quota_us=10000` and `cpu.cfs_period_us=100000`.

## Results, December 17, 2026

Server pinned to one CPU core (a "1 core" row) or capped at 0.1 CPU like
Render's free plan. "Frames late" is the worst gap between two TV updates.
Each free-plan run started on a fresh server. Trivia updates once a second, so a 1.0 s gap is on time.

| Setup | Rooms (sockets) | CPU used | Tap reply, typical | Worst TV frame gap | Failures |
|---|---|---|---|---|---|
| Before, 1 core | 20 (160) | 0.54 cores | 46 ms | 0.2 s | none |
| Before, 1 core | 40 (320) | 0.99 (full) | 53 ms | 5.3 s | none |
| Before, 1 core | 80 | full | | 10.5 s | 36 rooms failed, 187 connections timed out |
| After, 1 core | 20 (160) | 0.32 cores | 9 ms | 0.2 s | none |
| After, 1 core | 40 (320) | 0.66 cores | 11 ms | 1.2 s | none |
| After, 1 core | 80 (640) | full | 36 ms | 1.8 s | none |
| After, 1 core | 120 (960) | full | 25 ms | 6.5 s | 17 TVs dropped |
| Before, free plan | 2 (16) | 0.056 | 45 ms | 1.0 s | none |
| Before, free plan | 4 (32) | full | 45 ms | 1.5 s | none, but page loads took 0.2 s |
| Before, free plan | 8 (64) | full | 82 ms | 3.1 s | 5 phones dropped |
| After, free plan | 2 (16) | 0.038 | 4 ms | 1.0 s | none |
| After, free plan | 4 (32) | 0.063 | 6 ms | 1.4 s | none |
| After, free plan | 8 (64) | full | 44 ms | 1.4 s | none, but laggy |

What changed (see tests/test_production_server.py):

1. gunicorn with one gevent worker instead of Flask's development server
   (wsgi.py, gunicorn.conf.py, Dockerfile). One worker because rooms live in
   memory.
2. Fast games (pump at 8 Hz or more, so Last Tap among live games) no longer
   send the whole room after every action; the phone that acted hears back at
   once and the rest arrive on the next pump tick (at most 100 ms).
3. Heard-question history is written at most every 30 seconds instead of on
   every question in every room, and keeps the 5,000 most recent devices.
4. `/healthz` for Render's health check and uptime monitors.
