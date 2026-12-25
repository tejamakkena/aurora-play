"""
Mafia game routes and Socket.IO handlers
"""

from flask import Blueprint, render_template, request
from flask_socketio import emit, join_room, leave_room
from .game_logic import MafiaGame
from utils.legacy_socket import RoomTable

# Game instances
mafia_games = RoomTable()

# Blueprint
mafia_bp = Blueprint('mafia', __name__)


def _channel(room_code):
    """The Socket.IO room for a game.

    Players choose the room code here, and Socket.IO gives every connection a
    private room named after its id. Joining the bare code would let someone
    enter another player's id as the "code" and receive their secret role.
    """
    return f'mafia_{room_code}'


@mafia_bp.route('/mafia')
def mafia_game():
    """Render the Mafia game page"""
    return render_template('games/mafia.html')


def register_mafia_handlers(socketio):
    """Register Socket.IO event handlers for Mafia game"""

    def carry_on(room_code, game, someone_left=False):
        """Let the game move on if it can, and tell everyone when it has."""
        before = game.phase
        winner = game.carry_on()
        if winner:
            socketio.emit('mafia_game_over', {'winner': winner}, room=_channel(room_code))
        if someone_left or game.phase != before:
            for pid in game.players:
                socketio.emit('mafia_state', game.get_game_state(pid), room=pid)

    def remove(room_code, game, player_id):
        """Take a player out of a game, and the game away with the last one."""
        game.remove_player_actions(player_id)
        del game.players[player_id]
        if game.players:
            carry_on(room_code, game, someone_left=True)
        else:
            del mafia_games[room_code]

    @socketio.on('mafia_join')
    def handle_join(data):
        """Join a Mafia game room"""
        room_code = data.get('room_code')
        player_name = data.get('player_name')
        player_id = request.sid

        if not room_code or not player_name:
            emit('mafia_error', {'error': 'Missing room code or name'})
            return

        # Create game if doesn't exist
        if room_code not in mafia_games:
            mafia_games[room_code] = MafiaGame(room_code)

        game = mafia_games[room_code]
        result = game.add_player(player_id, player_name)

        if not result['success']:
            emit('mafia_error', {'error': result['error']})
            return

        join_room(_channel(room_code))

        # Send state to everyone
        emit('mafia_state', game.get_game_state(), room=_channel(room_code))
        emit('mafia_joined', {'room_code': room_code})

    @socketio.on('mafia_start')
    def handle_start(data):
        """Start the game and assign roles"""
        room_code = data.get('room_code')
        player_id = request.sid

        if room_code not in mafia_games:
            emit('mafia_error', {'error': 'Game not found'})
            return

        game = mafia_games[room_code]
        if player_id not in game.players:
            emit('mafia_error', {'error': 'You are not in this game'})
            return
        result = game.start_game()

        if not result['success']:
            emit('mafia_error', {'error': result['error']})
            return

        # Send role to each player privately
        for pid in game.players:
            player_state = game.get_game_state(pid)
            socketio.emit('mafia_state', player_state, room=pid)

        # Notify all that game started
        emit('mafia_started', {}, room=_channel(room_code))

    @socketio.on('mafia_night_action')
    def handle_night_action(data):
        """Handle night actions (kill, save, investigate)"""
        room_code = data.get('room_code')
        action_type = data.get('action')
        target_id = data.get('target')
        player_id = request.sid

        if room_code not in mafia_games:
            emit('mafia_error', {'error': 'Game not found'})
            return

        game = mafia_games[room_code]
        result = game.submit_night_action(player_id, action_type, target_id)

        if not result['success']:
            emit('mafia_error', {'error': result['error']})
            return

        # Confirm action to player
        emit('mafia_action_confirmed', {'action': action_type})

        carry_on(room_code, game)

    @socketio.on('mafia_start_voting')
    def handle_start_voting(data):
        """Start the voting phase"""
        room_code = data.get('room_code')
        player_id = request.sid

        if room_code not in mafia_games:
            emit('mafia_error', {'error': 'Game not found'})
            return

        game = mafia_games[room_code]
        if player_id not in game.players:
            emit('mafia_error', {'error': 'You are not in this game'})
            return
        result = game.start_voting()

        if not result['success']:
            emit('mafia_error', {'error': result['error']})
            return

        # Update state
        emit('mafia_state', game.get_game_state(), room=_channel(room_code))

    @socketio.on('mafia_vote')
    def handle_vote(data):
        """Submit a vote to eliminate"""
        room_code = data.get('room_code')
        target_id = data.get('target')
        player_id = request.sid

        if room_code not in mafia_games:
            emit('mafia_error', {'error': 'Game not found'})
            return

        game = mafia_games[room_code]
        result = game.submit_vote(player_id, target_id)

        if not result['success']:
            emit('mafia_error', {'error': result['error']})
            return

        emit('mafia_vote_confirmed', {})

        carry_on(room_code, game)

    @socketio.on('mafia_leave')
    def handle_leave(data):
        """Leave the game"""
        room_code = data.get('room_code')

        if room_code in mafia_games:
            leave_room(_channel(room_code))
            if request.sid in mafia_games[room_code].players:
                remove(room_code, mafia_games[room_code], request.sid)

    @socketio.on('disconnect')
    def handle_disconnect():
        """A closed tab is a player leaving"""
        for room_code, game in list(mafia_games.items()):
            if request.sid in game.players:
                game.log_event(f"{game.players[request.sid]['name']} disconnected")
                remove(room_code, game, request.sid)
