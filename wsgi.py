"""Production entry point: gunicorn with one gevent worker.

    gunicorn -c gunicorn.conf.py wsgi:app

Why gevent, and why one worker:

*   Every phone and TV keeps a WebSocket open for the whole game. Under
    Flask's development server (``python app.py``) each of those holds an OS
    thread, and switching between hundreds of threads costs more CPU than the
    games do. gevent runs them as lightweight greenlets in one thread.
*   Rooms, players and game clocks live in this process's memory
    (utils/room_manager.py). A second worker would hold a different set of
    rooms, and a phone routed to it could not find its room. Scaling past one
    process needs a shared message queue and sticky sessions first.

The standard library has to be patched before anything else imports
``socket``, ``threading`` or ``time``, so this module must stay the first
import in the process (gunicorn.conf.py does nothing before it).
"""

from gevent import monkey

monkey.patch_all()

import os  # noqa: E402

os.environ.setdefault("SOCKETIO_ASYNC_MODE", "gevent")

try:  # noqa: SIM105 - only needed if the Gemini (gRPC) client is ever used
    import grpc.experimental.gevent as _grpc_gevent  # noqa: E402

    _grpc_gevent.init_gevent()
except Exception:  # pragma: no cover - grpc missing or too old: nothing to do
    pass

from app import create_app  # noqa: E402

debug = os.environ.get("FLASK_DEBUG", "").strip().lower() in ("1", "true", "yes")
app, socketio = create_app("development" if debug else "production")
