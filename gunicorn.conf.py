"""gunicorn settings for the hosted server. See wsgi.py for why gevent and one worker."""

import os

# Render passes PORT; 5000 everywhere else (and what the Dockerfile exposes).
bind = f"0.0.0.0:{os.environ.get('PORT', '5000')}"  # a container listens on all interfaces

# One process only: rooms live in memory (see wsgi.py).
workers = 1
worker_class = "gevent"
# Most sockets (phones, TVs, page loads) the one worker holds open at once.
worker_connections = int(os.environ.get("GUNICORN_WORKER_CONNECTIONS", "1000"))

# WebSockets stay open for a whole game. gevent workers heartbeat on their
# own, so this only catches a worker that is truly stuck.
timeout = 120
# On a redeploy, give open requests a moment; games in progress end anyway
# (the TV brings its room back afterwards, games/room_resume.py).
graceful_timeout = 20
keepalive = 5

# No periodic worker recycling (max_requests): a restart ends every room.
max_requests = 0

# Errors to stderr so Render's log shows them; no per-request access log.
accesslog = None
errorlog = "-"
loglevel = os.environ.get("GUNICORN_LOG_LEVEL", "info")
