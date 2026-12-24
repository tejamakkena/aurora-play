"""Sockets for the browser games' tests.

``seat()`` is one browser tab. It remembers everything the server sent it, so a
test reads like the game: send an event, then ask what a player was told.
"""

import pytest


class Seat:
    def __init__(self, app, socketio, namespace):
        self.namespace = namespace
        self._client = socketio.test_client(app, namespace=namespace)
        self._inbox = []
        self.code = None

    def send(self, event, **data):
        data.setdefault("room_code", self.code)
        self._client.emit(event, data, namespace=self.namespace)
        return self

    def send_nothing(self, event):
        self._client.emit(event, namespace=self.namespace)

    def _read(self):
        self._inbox += [(e["name"], e["args"][0] if e["args"] else None)
                        for e in self._client.get_received(self.namespace)]

    def got(self, event):
        """Every payload of ``event`` since the last ``forget``, oldest first."""
        self._read()
        return [data for name, data in self._inbox if name == event]

    def last(self, event):
        found = self.got(event)
        assert found, f"never got {event}; got {[name for name, _ in self._inbox]}"
        return found[-1]

    def heard(self):
        """The names of the events since the last ``forget``."""
        self._read()
        return [name for name, _ in self._inbox]

    def forget(self):
        self._read()
        self._inbox = []

    def close(self):
        if self._client.is_connected(self.namespace):
            self._client.disconnect(namespace=self.namespace)


@pytest.fixture(scope="module")
def web():
    from app import create_app
    app, socketio = create_app("development")
    app.config["TESTING"] = True
    for limiter in app.extensions["limiter"]:
        limiter.enabled = False
    return app, socketio


@pytest.fixture
def seat(web):
    app, socketio = web
    opened = []

    def make(namespace="/"):
        s = Seat(app, socketio, namespace)
        opened.append(s)
        return s
    yield make
    for s in opened:
        s.close()


def sit_down(seat, names, create, join, created, joined, namespace="/", **options):
    """A room with one player per name, the first of them the host."""
    host = seat(namespace)
    host.send(create, player_name=names[0], **options)
    host.id = host.last(created)["player_id"]
    host.code = host.last(created)["room_code"]
    table = [host]
    for name in names[1:]:
        guest = seat(namespace)
        guest.code = host.code
        guest.send(join, player_name=name, **options)
        guest.id = guest.last(joined)["player_id"]
        table.append(guest)
    for s in table:
        s.forget()
    return table
