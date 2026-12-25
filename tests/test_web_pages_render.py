"""Every browser game page renders for a logged-in player.

A template syntax error (e.g. stray backslash-escaped quotes inside a Jinja
expression) only surfaces when the page is requested, as a 500.
"""

import re

import pytest

from app import create_app

PAGES = [
    "/hangman/", "/mafia/mafia", "/pictionary/", "/raja-mantri/", "/poker/",
    "/tambola/", "/trivia/", "/connect4/", "/memory/", "/roulette/", "/snake/",
    "/digit-guess/", "/canvas-battle/", "/pong/", "/stickfight/", "/roadfighter/",
    "/tictactoe/", "/", "/about", "/join/ABC234",
]


@pytest.fixture(scope="module")
def client():
    app, _ = create_app()
    c = app.test_client()
    c.post("/login/manual", json={"player_name": "Tester"})
    return c


@pytest.mark.parametrize("path", PAGES)
def test_page_renders(client, path):
    assert client.get(path).status_code == 200


@pytest.mark.parametrize("path", PAGES)
def test_every_file_a_page_asks_for_exists(client, path):
    html = client.get(path).get_data(as_text=True)
    for url in set(re.findall(r'(?:src|href)="(/static/[^"]+)"', html)):
        assert client.get(url, follow_redirects=True).status_code == 200, url


def test_signed_out_visitors_are_sent_to_a_page_that_opens():
    app, _ = create_app()
    visitor = app.test_client()
    for path in PAGES:
        assert visitor.get(path, follow_redirects=True).status_code == 200, path
