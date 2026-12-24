from flask_socketio import emit, join_room, leave_room
from flask import request
import random
import string
from utils.client_ip import client_ip
from utils.flood import quiz_requests
from utils.legacy_socket import RoomTable

# Store active trivia rooms
trivia_rooms = RoomTable()


def generate_room_code():
    """Generate a unique 4-letter room code"""
    while True:
        code = ''.join(random.choices(string.ascii_uppercase, k=4))
        if code not in trivia_rooms:
            return code


def _free_name(room, wanted):
    """``wanted``, or "wanted 2" when someone in the room already has it.

    Players are stored by name, so a second "Sam" used to replace the first,
    and take the host's place if that is who Sam was.
    """
    name, n = wanted, 2
    while name in room['players']:
        name, n = f"{wanted} {n}", n + 1
    return name


def _in_room(room, sid):
    return any(p.get('sid') == sid for p in room['players'].values())


def _public(room):
    """The players as the page may see them: no connection ids."""
    return [{k: v for k, v in p.items() if k != 'sid'} for p in room['players'].values()]


def register_trivia_events(socketio):
    """Register all trivia-related Socket.IO events"""

    @socketio.on('create_trivia_room')
    def handle_create_room(data):
        """Create a new trivia room"""
        room_code = generate_room_code()
        player_name = data.get('player_name', 'Player')

        trivia_rooms[room_code] = {
            'code': room_code,
            'host': player_name,
            'host_sid': request.sid,
            'players': {
                player_name: {
                    'name': player_name,
                    'score': 0,
                    'is_host': True,
                    'ready': False,
                    'sid': request.sid
                }
            },
            'status': 'waiting',
            'settings': {
                'topic': 'Science',
                'difficulty': 'medium',
                'question_count': 5
            },
            'questions': [],
            'current_question': 0
        }

        join_room(room_code)

        emit('room_created', {
            'room_code': room_code,
            'player_name': player_name,
            'players': _public(trivia_rooms[room_code])
        })

        print(f"✅ Room {room_code} created by {player_name}")

    @socketio.on('join_trivia_room')
    def handle_join_room(data):
        """Join an existing trivia room"""
        room_code = data.get('room_code', '').upper()
        player_name = data.get('player_name', 'Player')

        if room_code not in trivia_rooms:
            emit('error', {'message': 'Room not found!'})
            return

        room = trivia_rooms[room_code]

        if len(room['players']) >= 4:
            emit('error', {'message': 'Room is full!'})
            return

        if room['status'] != 'waiting':
            emit('error', {'message': 'Game already started!'})
            return

        if _in_room(room, request.sid):
            emit('error', {'message': 'You are already in this room!'})
            return

        # Add player to room
        player_name = _free_name(room, player_name)
        room['players'][player_name] = {
            'name': player_name,
            'score': 0,
            'is_host': False,
            'ready': False,
            'sid': request.sid
        }

        join_room(room_code)

        # Notify the player who joined
        emit('room_joined', {
            'room_code': room_code,
            'player_name': player_name,
            'players': _public(room)
        })

        # Notify all other players in the room
        emit('player_joined', {
            'players': _public(room)
        }, room=room_code, skip_sid=request.sid)

        print(f"✅ {player_name} joined room {room_code}")

    @socketio.on('leave_trivia_room')
    def handle_leave_room(data):
        """Leave a trivia room"""
        room_code = data.get('room_code', '').upper()

        if room_code not in trivia_rooms:
            return

        room = trivia_rooms[room_code]

        # Find and remove the player
        player_to_remove = None
        for player_name, player_data in room['players'].items():
            if player_data.get('sid') == request.sid:
                player_to_remove = player_name
                break

        if player_to_remove:
            was_host = room['players'][player_to_remove]['is_host']
            del room['players'][player_to_remove]

            # If host left and there are still players, assign new host
            if was_host and room['players']:
                new_host = list(room['players'].keys())[0]
                room['players'][new_host]['is_host'] = True
                room['host'] = new_host
                room['host_sid'] = room['players'][new_host].get('sid')

            leave_room(room_code)

            # If room is empty, delete it
            if not room['players']:
                del trivia_rooms[room_code]
                print(f"🗑️ Room {room_code} deleted (empty)")
            else:
                # Notify remaining players
                emit('player_left', {
                    'players': _public(room)
                }, room=room_code)

                print(f"👋 {player_to_remove} left room {room_code}")

    @socketio.on('start_trivia_game')
    def handle_start_game(data):
        """Start the trivia game (host only)"""
        room_code = data.get('room_code', '').upper()

        if room_code not in trivia_rooms:
            emit('error', {'message': 'Room not found!'})
            return

        room = trivia_rooms[room_code]

        # Only the host can start the game
        if request.sid != room.get('host_sid'):
            emit('error', {'message': 'Only the host can start the game!'})
            return

        if room['status'] == 'playing':
            return
        if not quiz_requests.hit(client_ip()):
            emit('error', {'message': 'Too many quizzes from here. Try again in a while.'})
            return

        # Update game settings
        from games.trivia.routes import generate_questions_sync, quiz_settings
        topic, difficulty, count = quiz_settings(
            data.get('topic', 'Science'), data.get('difficulty'), data.get('question_count'))
        room['settings'] = {'topic': topic, 'difficulty': difficulty, 'question_count': count}

        room['status'] = 'playing'

        try:
            questions = generate_questions_sync(
                room['settings']['topic'],
                room['settings']['difficulty'],
                room['settings']['question_count']
            )
            room['questions'] = questions

            # Start the game for all players
            emit('game_starting', {
                'topic': room['settings']['topic'],
                'difficulty': room['settings']['difficulty'],
                'question_count': len(questions),
                'questions': questions
            }, room=room_code)

            print(f"🎮 Game started in room {room_code}")

        except Exception as e:
            print(f"Error generating questions in room {room_code}: {e}")
            emit(
                'error', {
                    'message': 'Failed to generate questions. Please try again.'}, room=room_code)
            room['status'] = 'waiting'

    @socketio.on('answer_submitted')
    def handle_answer(data):
        """Handle player answer submission"""
        room_code = data.get('room_code', '').upper()
        score = data.get('score', 0)
        if not isinstance(score, int) or isinstance(score, bool):
            return

        if room_code not in trivia_rooms:
            return

        room = trivia_rooms[room_code]
        if not _in_room(room, request.sid):
            return

        # Update player score
        for player_name, player_data in room['players'].items():
            if player_data.get('sid') == request.sid:
                room['players'][player_name]['score'] = score
                break

        # Send updated scores to all players
        scores = {name: player['score']
                  for name, player in room['players'].items()}
        emit('score_update', {'scores': scores}, room=room_code)

    @socketio.on('game_finished')
    def handle_game_finished(data):
        """Handle game completion"""
        room_code = data.get('room_code', '').upper()

        if room_code not in trivia_rooms:
            return

        room = trivia_rooms[room_code]
        if not _in_room(room, request.sid):
            return
        room['status'] = 'finished'

        # Send final scores
        final_scores = {name: player['score']
                        for name, player in room['players'].items()}
        emit('game_ended', {'final_scores': final_scores}, room=room_code)

        print(f"🏁 Game finished in room {room_code}")

    @socketio.on('get_trivia_rooms')
    def handle_get_rooms():
        """Get list of active trivia rooms"""
        rooms_list = [
            {
                'code': code,
                'player_count': len(room['players']),
                'status': room['status'],
                'topic': room['settings']['topic']
            }
            for code, room in trivia_rooms.items()
            if room['status'] == 'waiting'
        ]

        emit('rooms_list', {'rooms': rooms_list})

    @socketio.on('disconnect')
    def handle_disconnect():
        """Handle player disconnect"""
        # Find and remove player from any room they're in
        for room_code, room in list(trivia_rooms.items()):
            for player_name, player_data in list(room['players'].items()):
                if player_data.get('sid') == request.sid:
                    was_host = player_data['is_host']
                    del room['players'][player_name]

                    if was_host and room['players']:
                        new_host = list(room['players'].keys())[0]
                        room['players'][new_host]['is_host'] = True
                        room['host'] = new_host
                        room['host_sid'] = room['players'][new_host].get('sid')

                    if not room['players']:
                        del trivia_rooms[room_code]
                    else:
                        emit('player_left', {
                            'players': _public(room)
                        }, room=room_code)

                    break
