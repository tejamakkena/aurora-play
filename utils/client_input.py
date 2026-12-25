"""Reading what a client sent over HTTP, without trusting its shape.

``request.get_json()`` returns whatever JSON the client chose: a list, a
string, ``Infinity``. Code that goes on to call ``.get`` or ``int()`` on that
answers with a server error, so every address reads its input through here.
"""

from flask import request


def json_object() -> dict:
    """The request's JSON body when it is an object, else {}."""
    data = request.get_json(force=True, silent=True)
    return data if isinstance(data, dict) else {}


def whole(value, default: int = 0, low: int = -1_000_000_000, high: int = 1_000_000_000) -> int:
    """``value`` as an int between ``low`` and ``high``; ``default`` if it is not a number."""
    try:
        number = int(value)
    except (TypeError, ValueError, OverflowError):      # OverflowError: int(inf)
        return default
    return max(low, min(high, number))


def keep_newest(data: dict, limit: int) -> None:
    """Drop the oldest entries of an on-disk table keyed by device.

    Device ids are free to make up, so any table keyed by them needs a
    ceiling. Dicts (and the JSON they are saved as) keep insertion order.
    """
    for key in list(data)[:max(0, len(data) - limit)]:
        del data[key]
