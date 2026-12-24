"""Tambola game HTTP routes."""

from flask import render_template, jsonify, request
from . import tambola_bp
from .game_logic import generate_ticket, verify_win
from .models import TambolaGame, WinType
import uuid
from utils.legacy_socket import RoomTable, clean_code, clean_name

MAX_PLAYERS = 100

# In-memory game storage shared with socket_events
active_games = RoomTable()


def _body():
    """The JSON body as a dict; {} for anything else."""
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def _seat(game, name):
    """Add a player with a fresh ticket. Their id is a secret: it is the only
    thing that says a later request is theirs, so it must not be guessable."""
    player_id = uuid.uuid4().hex
    ticket = generate_ticket(ticket_id=uuid.uuid4().hex[:8], player_id=player_id)
    game.players[player_id] = ticket
    game.names[player_id] = name
    return player_id, ticket


@tambola_bp.route('/')
def index():
    """Render the Tambola game page."""
    return render_template('tambola/game.html')


@tambola_bp.route('/create', methods=['POST'])
def create_game():
    """Create a new Tambola game."""
    player_name = clean_name(_body().get('player_name'), 'Host')

    game_id = uuid.uuid4().hex[:6].upper()
    game = TambolaGame(game_id=game_id, host_id='')
    player_id, ticket = _seat(game, player_name)
    game.host_id = player_id
    active_games[game_id] = game

    return jsonify({
        'status': 'ok',
        'game_id': game_id,
        'player_id': player_id,
        'ticket': {'grid': ticket.grid},
        'is_host': True
    })


@tambola_bp.route('/join/<game_id>', methods=['POST'])
def join_game(game_id):
    """Join an existing Tambola game."""
    player_name = clean_name(_body().get('player_name'))
    game_id = clean_code(game_id).upper()

    if game_id not in active_games:
        return jsonify({'status': 'error', 'message': 'Game not found'}), 404

    game = active_games[game_id]

    if game.status != 'waiting':
        return jsonify({'status': 'error', 'message': 'Game already started'}), 400

    if len(game.players) >= MAX_PLAYERS:
        return jsonify({'status': 'error', 'message': 'Game is full'}), 400

    player_id, ticket = _seat(game, player_name)

    return jsonify({
        'status': 'ok',
        'game_id': game_id,
        'player_id': player_id,
        'ticket': {'grid': ticket.grid},
        'is_host': False
    })


@tambola_bp.route('/claim', methods=['POST'])
def claim_win():
    """Claim a win (Early 5, Line, Full House)."""
    data = _body()
    game_id = clean_code(data.get('game_id')).upper()
    player_id = str(data.get('player_id') or '')
    win_type_str = str(data.get('win_type') or '')

    if game_id not in active_games:
        return jsonify({'status': 'error', 'message': 'Game not found'}), 404

    game = active_games[game_id]

    try:
        win_type = WinType(win_type_str)
    except ValueError:
        return jsonify({'status': 'error', 'message': 'Invalid win type'}), 400

    verified = verify_win(game, player_id, win_type)
    return jsonify({'status': 'ok', 'verified': verified, 'win_type': win_type_str})
