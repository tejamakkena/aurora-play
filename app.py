import os
import re
import secrets
from flask import Flask, g, render_template, redirect, url_for, session, request, jsonify
from flask.sessions import SecureCookieSessionInterface
from flask_socketio import SocketIO
from flask_limiter import Limiter
from utils.client_ip import client_ip
from config import config
from functools import wraps
from google.auth.exceptions import GoogleAuthError
from google.oauth2 import id_token
from google.auth.transport import requests
from utils.legacy_socket import GuardedSocketIO, clean_name



def is_https() -> bool:
    """Whether the player's browser is on https (Render's proxy ends TLS)."""
    forwarded = request.headers.get("X-Forwarded-Proto", "")
    return request.is_secure or forwarded.split(",")[0].strip().lower() == "https"


class _SessionInterface(SecureCookieSessionInterface):
    """Marks the web session cookie Secure whenever the page came over https.
    A fixed setting would break sign-in on a laptop's plain http server."""

    def get_cookie_secure(self, app) -> bool:
        return is_https()


def csp_nonce() -> str:
    """This response's one-time tag for its own inline scripts."""
    if "csp_nonce" not in g:
        g.csp_nonce = secrets.token_urlsafe(16)
    return g.csp_nonce


def content_security_policy() -> str:
    """What the web pages may load and run.

    Scripts come from this server, Google's sign-in button, or an inline
    block carrying this response's nonce. Markup a player manages to inject
    has none of those, so it cannot run. Inline styles stay allowed: the
    games position things with style attributes.
    """
    host = request.host if re.fullmatch(r"[A-Za-z0-9.\[\]:-]+", request.host) else ""
    sockets = f" ws://{host} wss://{host}" if host else ""      # older Safari: not in 'self'
    return "; ".join((
        "default-src 'self'",
        f"script-src 'self' 'nonce-{csp_nonce()}' https://accounts.google.com/gsi/client",
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://accounts.google.com/gsi/style",
        "font-src 'self' https://fonts.gstatic.com",
        "img-src 'self' data: https://*.googleusercontent.com",
        f"connect-src 'self'{sockets} https://accounts.google.com/gsi/",
        "frame-src https://accounts.google.com/gsi/",
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'self'",
        "frame-ancestors 'self'",
    ))


def make_origin_checker(raw_origins):
    """Build engine.io's origin check: same host as the request, or allowlisted.

    An empty list must never reach engine.io: it treats ``[]`` as "allow no
    origin at all" and rejects every request carrying an Origin header --
    the browser games' WebSocket upgrades and POSTs, and the iOS socket
    library's WebSocket upgrade. Same-host is compared on hostname only, so
    a proxy that rewrites the scheme (Render terminates TLS) or a client
    that spells out the default port still matches.
    """
    from urllib.parse import urlsplit

    allowlist = {o.strip().rstrip("/") for o in raw_origins.split(",") if o.strip()}

    def _host(value):
        value = (value or "").split(",")[0].strip()
        if "//" not in value:
            value = "//" + value
        return (urlsplit(value).hostname or "").lower()

    def check(origin, environ=None):
        if not origin:
            return True
        if origin.rstrip("/") in allowlist:
            return True
        environ = environ or {}
        origin_host = _host(origin)
        request_hosts = {_host(environ.get("HTTP_HOST")),
                         _host(environ.get("HTTP_X_FORWARDED_HOST"))}
        return bool(origin_host) and origin_host in request_hosts

    return check


def create_app(config_name='default'):
    app = Flask(__name__)
    app.config.from_object(config[config_name])
    app.session_interface = _SessionInterface()
    app.jinja_env.globals["csp_nonce"] = csp_nonce

    # Initialize Socket.IO. Same-host origins are always accepted; extra
    # origins come from SOCKETIO_CORS_ORIGINS (comma-separated). "*" restores
    # the previous wide-open behavior.
    raw_origins = app.config.get("SOCKETIO_CORS_ORIGINS", "")
    if raw_origins == "*":
        app.logger.warning(
            "Socket.IO CORS is wide open (*); set SOCKETIO_CORS_ORIGINS "
            "to a comma-separated allowlist to restrict browser origins.")
        cors_origins = "*"
    else:
        cors_origins = make_origin_checker(raw_origins)
    # Threading for tests and `python app.py` on a laptop; the hosted server
    # runs under gunicorn's gevent worker (wsgi.py) and sets this to gevent,
    # after patching the standard library, so one process can hold hundreds
    # of phone connections without an OS thread for each.
    async_mode = os.environ.get('SOCKETIO_ASYNC_MODE', 'threading').strip() or 'threading'
    socketio = SocketIO(app, cors_allowed_origins=cors_origins,
                        async_mode=async_mode)

    # Initialize Rate Limiter
    # Default limits: 200 requests/day, 50 requests/hour per IP
    # Critical endpoints (login) have stricter limits (5/minute)
    # Game endpoints limited to 100 requests/hour to prevent abuse
    # Configurable via RATE_LIMIT environment variable
    limiter = Limiter(
        app=app,
        key_func=client_ip,           # the player's address, not Render's proxy
        default_limits=["200 per day", "50 per hour"],
        storage_uri=app.config.get('RATELIMIT_STORAGE_URL', 'memory://'),
        headers_enabled=app.config.get('RATELIMIT_HEADERS_ENABLED', True)
    )

    # Debug: Print Google Client ID (first 20 chars only for security)
    # client_id = app.config.get('GOOGLE_CLIENT_ID', 'NOT SET')
    # print(f"Google Client ID configured: {client_id[:20] if client_id else 'NOT SET'}...")

    # Register blueprints
    from games.tictactoe.routes import tictactoe_bp
    from games.trivia.routes import trivia_bp
    from games.snake_ladder.routes import snake_ladder_bp
    from games.roulette.routes import roulette_bp
    from games.poker.routes import poker_bp
    from games.canvas_battle.routes import canvas_battle_bp
    from games.connect4.routes import connect4_bp
    from games.digit_guess.routes import digit_guess_bp
    from games.raja_mantri.routes import raja_mantri_bp
    from games.memory.routes import memory_bp
    from games.pictionary.routes import pictionary_bp
    from games.mafia.routes import mafia_bp
    from games.tambola.routes import tambola_bp
    from games.hangman.routes import hangman_bp
    from games.pong.routes import pong_bp
    from games.stickfight.routes import stickfight_bp
    from games.roadfighter.routes import roadfighter_bp

    app.register_blueprint(tictactoe_bp, url_prefix='/tictactoe')
    app.register_blueprint(trivia_bp, url_prefix='/trivia')
    app.register_blueprint(snake_ladder_bp, url_prefix='/snake')
    app.register_blueprint(roulette_bp, url_prefix='/roulette')
    app.register_blueprint(poker_bp, url_prefix='/poker')
    app.register_blueprint(canvas_battle_bp, url_prefix='/canvas-battle')
    app.register_blueprint(connect4_bp, url_prefix='/connect4')
    app.register_blueprint(digit_guess_bp, url_prefix='/digit-guess')
    app.register_blueprint(raja_mantri_bp, url_prefix='/raja-mantri')
    app.register_blueprint(memory_bp, url_prefix='/memory')
    app.register_blueprint(pictionary_bp, url_prefix='/pictionary')
    app.register_blueprint(mafia_bp, url_prefix='/mafia')
    app.register_blueprint(tambola_bp, url_prefix='/tambola')
    app.register_blueprint(hangman_bp, url_prefix='/hangman')
    app.register_blueprint(pong_bp, url_prefix='/pong')
    app.register_blueprint(stickfight_bp, url_prefix='/stickfight')
    app.register_blueprint(roadfighter_bp, url_prefix='/roadfighter')

    # Travel Mode: live topic-based question generation for the iOS client.
    from games.topic_gen import topic_bp
    app.register_blueprint(topic_bp, url_prefix='/api/travel')
    # Travel Mode quizmaster: fresh riddles / fun-fact questions, deduped
    # by answer per device (games/travel_items.py).
    from games.travel_items import travel_items_bp
    app.register_blueprint(travel_items_bp, url_prefix='/api/travel')

    # Voice quizmaster: cloud TTS proxy + answer grading. API keys stay
    # server-side; the apps never see them. See games/voice.py and the
    # PR description for the OPENAI_API_KEY setup.
    from games.voice import voice_bp
    app.register_blueprint(voice_bp, url_prefix='/api/voice')

    # Brain puzzles (Travel Mode Brain Teasers; Brain Battle uses the module).
    from games.brain_puzzles import brain_bp
    app.register_blueprint(brain_bp, url_prefix='/api/brain')

    # One-stop features: profiles, Game Night picker, Daily Brain Challenge
    # scores, and AI-made decks / quizzes.
    from games.profiles import profiles_bp
    from games.game_night import game_night_bp
    from games.daily import daily_bp
    from games.ai_decks import decks_bp
    # NeuroPulse: the daily ten-step brain workout and its ELO ratings.
    from games.neuropulse import neuro_bp
    from games.feedback import feedback_bp
    for bp in (profiles_bp, game_night_bp, daily_bp, decks_bp, neuro_bp, feedback_bp):
        app.register_blueprint(bp, url_prefix='/api')

    # Game Center sign-in, checked against Apple's signature (games/gc_auth.py).
    # Saved scores and profiles need the token it hands back.
    from games.gc_auth import gc_auth_bp
    app.register_blueprint(gc_auth_bp, url_prefix='/api/auth')

    # The app's own calls get limits sized for a game night rather than the
    # 50-an-hour default: a TV speaks hundreds of host lines a night, and
    # everyone on the same home Wi-Fi shares one address. The AI addresses
    # cost money per call, so they get a lower ceiling of their own.
    limiter.limit(app.config.get('VOICE_RATE_LIMIT', '600 per hour;3000 per day'))(voice_bp)
    ai_rate_limit = app.config.get('AI_RATE_LIMIT', '60 per hour;300 per day')
    limiter.limit(ai_rate_limit)(topic_bp)
    limiter.limit(ai_rate_limit)(travel_items_bp)
    limiter.limit(ai_rate_limit)(decks_bp)
    limiter.limit(app.config.get('AUTH_RATE_LIMIT', '30 per hour'))(gc_auth_bp)
    # A phone posts one Daily score a day; a few extra cover a shared Wi-Fi.
    app.view_functions['daily.daily_score'] = limiter.limit(
        app.config.get('DAILY_SCORE_RATE_LIMIT', '20 per day'))(
        app.view_functions['daily.daily_score'])

    # Writes its questions with the same paid model.
    app.view_functions['trivia.generate_questions'] = limiter.limit(ai_rate_limit)(
        app.view_functions['trivia.generate_questions'])

    # Apply rate limiting to all game blueprints (configurable via RATE_LIMIT env var, default: 100/hour)
    game_rate_limit = app.config.get('RATELIMIT_DEFAULT', '100 per hour')
    limiter.limit(game_rate_limit)(tictactoe_bp)
    limiter.limit(game_rate_limit)(trivia_bp)
    limiter.limit(game_rate_limit)(snake_ladder_bp)
    limiter.limit(game_rate_limit)(roulette_bp)
    limiter.limit(game_rate_limit)(poker_bp)
    limiter.limit(game_rate_limit)(canvas_battle_bp)
    limiter.limit(game_rate_limit)(connect4_bp)
    limiter.limit(game_rate_limit)(digit_guess_bp)
    limiter.limit(game_rate_limit)(raja_mantri_bp)
    limiter.limit(game_rate_limit)(memory_bp)
    limiter.limit(game_rate_limit)(pictionary_bp)
    limiter.limit(game_rate_limit)(mafia_bp)
    limiter.limit(game_rate_limit)(tambola_bp)
    limiter.limit(game_rate_limit)(hangman_bp)
    limiter.limit(game_rate_limit)(pong_bp)
    limiter.limit(game_rate_limit)(stickfight_bp)
    limiter.limit(game_rate_limit)(roadfighter_bp)

    # Import Socket.IO event handlers
    from games.trivia.socket_events import register_trivia_events
    from games.snake_ladder.socket_events import register_snake_events
    from games.roulette.socket_events import register_roulette_events
    from games.poker.socket_events import register_poker_events
    from games.canvas_battle.socket_events import register_canvas_battle_events
    from games.connect4.socket_events import register_connect4_events
    from games.digit_guess.socket_events import register_digit_guess_events
    from games.pictionary.socket_events import register_pictionary_events
    from games.mafia.routes import register_mafia_handlers
    from games.tambola.socket_events import register_tambola_events
    from games.raja_mantri.socket_events import register_raja_mantri_events
    from games.hangman.socket_events import register_hangman_events
    from games.pong.socket_events import register_pong_events
    from games.stickfight.socket_events import register_stickfight_events
    from games.roadfighter.socket_events import register_roadfighter_events

    # Native iOS/tvOS hub -- isolated on the '/native' namespace so it cannot
    # collide with the browser games' default-namespace room events.
    from games.native_hub.socket_events import register_native_events
    from games.native_hub.qr import qr_bp

    # The browser games get a guarded SocketIO: every payload is cleaned and
    # rate limited before a handler sees it (utils/legacy_socket.py).
    browser_games = GuardedSocketIO(socketio)
    register_poker_events(browser_games)
    register_trivia_events(browser_games)
    register_snake_events(browser_games)
    register_roulette_events(browser_games)
    register_canvas_battle_events(browser_games)
    register_connect4_events(browser_games)
    register_digit_guess_events(browser_games)
    register_pictionary_events(browser_games)
    register_mafia_handlers(browser_games)
    register_tambola_events(browser_games)
    register_raja_mantri_events(browser_games)
    register_hangman_events(browser_games)
    register_pong_events(browser_games)
    register_stickfight_events(browser_games)
    register_roadfighter_events(browser_games)
    register_native_events(socketio)
    app.register_blueprint(qr_bp)
    # Join, QR and the browser controller are hit once per phone, and a whole
    # party shares one Wi-Fi IP: the 50-per-hour default would lock guests out.
    limiter.exempt(qr_bp)


    # Login required decorator
    def login_required(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if 'user' not in session:
                return redirect(url_for('login'))
            return f(*args, **kwargs)
        return decorated_function

    # Main routes
    @app.route("/")
    @limiter.limit(lambda: app.config.get('RATELIMIT_DEFAULT', '100 per hour'))
    def home():
        games_list = [
            # ── ACTION ──────────────────────────────────────────
            {
                'name': 'Pong',
                'url': '/pong',
                'icon': '🏓',
                'players': '2',
                'description': 'Classic paddle battle! First to 7 points wins!',
                'category': 'action',
                'category_label': '⚔️ Action',
                'preview': 'pong'
            },
            {
                'name': 'Stick Fight',
                'url': '/stickfight',
                'icon': '🥊',
                'players': '2-4',
                'description': 'Arena brawler! Punch and kick your way to victory!',
                'category': 'action',
                'category_label': '⚔️ Action',
                'preview': 'stickfight'
            },
            {
                'name': 'Road Fighter',
                'url': '/roadfighter',
                'icon': '🚗',
                'players': '1-4',
                'description': 'Race through traffic! Dodge cars and survive the longest!',
                'category': 'action',
                'category_label': '⚔️ Action',
                'preview': 'roadfighter'
            },
            {
                'name': 'Canvas Battle',
                'url': '/canvas-battle',
                'icon': '🎨🖼️',
                'players': '2-6',
                'description': 'Draw on a theme and vote for the best art!',
                'category': 'action',
                'category_label': '⚔️ Action',
                'preview': 'canvas_battle'
            },
            {
                'name': 'Snake & Ladder',
                'url': '/snake',
                'icon': '🐍🪜',
                'players': '2-4',
                'description': 'Roll the dice and climb to victory!',
                'category': 'action',
                'category_label': '⚔️ Action',
                'preview': 'snake'
            },
            # ── STRATEGY ────────────────────────────────────────
            {
                'name': 'Tic Tac Toe',
                'url': '/tictactoe',
                'icon': '❌⭕',
                'players': '2',
                'description': 'Classic 2-player strategy game. Test your tactical skills!',
                'category': 'strategy',
                'category_label': '🧠 Strategy',
                'preview': 'tictactoe'
            },
            {
                'name': 'Four in a Row',
                'url': '/connect4',
                'icon': '🔴🟡',
                'players': '2',
                'description': 'Strategic dropping game. Connect four to win!',
                'category': 'strategy',
                'category_label': '🧠 Strategy',
                'preview': 'connect4'
            },
            {
                'name': 'Digit Guess',
                'url': '/digit-guess',
                'icon': '🔢🎯',
                'players': '2',
                'description': 'Crack your opponent\'s 4-digit code! Like Mastermind!',
                'category': 'strategy',
                'category_label': '🧠 Strategy',
                'preview': 'digit_guess'
            },
            {
                'name': 'Memory Game',
                'url': '/memory',
                'icon': '🧠💭',
                'players': '1-4',
                'description': 'Test your memory with matching cards!',
                'category': 'strategy',
                'category_label': '🧠 Strategy',
                'preview': 'memory'
            },
            {
                'name': 'Hangman',
                'url': '/hangman',
                'icon': '🪢🔤',
                'players': '2+',
                'description': 'Host sets a secret word — guessers reveal it letter by letter!',
                'category': 'strategy',
                'category_label': '🧠 Strategy',
                'preview': 'hangman'
            },
            # ── CASINO ──────────────────────────────────────────
            {
                'name': 'Roulette Casino',
                'url': '/roulette',
                'icon': '🎰',
                'players': '1+',
                'description': 'Place your bets and spin the wheel!',
                'category': 'casino',
                'category_label': '🎰 Casino',
                'preview': 'roulette'
            },
            {
                'name': 'Texas Hold\'em Poker',
                'url': '/poker',
                'icon': '🃏♠️',
                'players': '2-6',
                'description': 'High stakes poker showdown!',
                'category': 'casino',
                'category_label': '🎰 Casino',
                'preview': 'poker'
            },
            # ── PARTY ───────────────────────────────────────────
            {
                'name': 'Pictionary',
                'url': '/pictionary',
                'icon': '🎨✏️',
                'players': '2+',
                'description': 'Draw and guess! Creative multiplayer fun!',
                'category': 'party',
                'category_label': '🎉 Party',
                'preview': 'pictionary'
            },
            {
                'name': 'Trivia',
                'url': '/trivia',
                'icon': '❓🏆',
                'players': '1+',
                'description': 'Challenge your knowledge across categories!',
                'category': 'party',
                'category_label': '🎉 Party',
                'preview': 'trivia'
            },
            {
                'name': 'Mafia',
                'url': '/mafia',
                'icon': '🕵️🔪',
                'players': '4+',
                'description': 'Social deduction game. Find the mafia members!',
                'category': 'party',
                'category_label': '🎉 Party',
                'preview': 'mafia'
            },
            {
                'name': 'Tambola',
                'url': '/tambola',
                'icon': '🎲🎟️',
                'players': '2+',
                'description': 'Indian bingo game. Mark your numbers and win!',
                'category': 'party',
                'category_label': '🎉 Party',
                'preview': 'tambola'
            },
            {
                'name': 'Raja Mantri',
                'url': '/raja-mantri',
                'icon': '👑🗡️',
                'players': '4',
                'description': 'Classic 4-player guessing game!',
                'category': 'party',
                'category_label': '🎉 Party',
                'preview': 'raja_mantri'
            },
            {
                'name': 'Hangman',
                'url': '/hangman',
                'icon': '🪢🔤',
                'players': '2+',
                'description': 'Host sets a secret word — guessers reveal it letter by letter!'
            },
            {
                'name': 'Pong',
                'url': '/pong',
                'icon': '🏓',
                'players': '2',
                'description': 'Classic paddle battle! First to 7 points wins!'
            },
            {
                'name': 'Stick Fight',
                'url': '/stickfight',
                'icon': '🥊',
                'players': '2-4',
                'description': 'Arena brawler! Punch and kick your way to victory!'
            },
            {
                'name': 'Road Fighter',
                'url': '/roadfighter',
                'icon': '🚗',
                'players': '1-4',
                'description': 'Race through traffic! Dodge cars and survive the longest!'
            }
        ]

        user = session.get('user')
        return render_template(
            "home.html",
            games=games_list,
            user=user,
            google_client_id=app.config.get('GOOGLE_CLIENT_ID'))

    @app.route("/login", methods=['POST'])
    @limiter.limit("5 per minute")
    def login():
        """Google OAuth login"""
        # With no client id the library skips the check that the token was
        # made for this app, and would accept one issued to any other site.
        if not app.config.get('GOOGLE_CLIENT_ID'):
            return jsonify({'success': False, 'error': 'Google sign-in is not set up'}), 503
        data = request.get_json(silent=True)
        token = data.get('credential') if isinstance(data, dict) else None
        if not isinstance(token, str) or not token:
            return jsonify({'success': False, 'error': 'Invalid login credentials'}), 400

        try:
            idinfo = id_token.verify_oauth2_token(
                token,
                requests.Request(),
                app.config['GOOGLE_CLIENT_ID']
            )

            session['user'] = {
                'email': idinfo.get('email'),
                'first_name': idinfo.get('given_name', ''),
                'last_name': idinfo.get('family_name', ''),
                'picture': idinfo.get('picture', ''),
                'name': idinfo.get('name', ''),
                'login_type': 'google'
            }

            print("✅ Google login successful")
            return jsonify({'success': True, 'user': session['user']})
        except (ValueError, GoogleAuthError) as e:
            print(f"❌ Google login error: {type(e).__name__}")
            return jsonify({'success': False, 'error': 'Invalid login credentials'}), 400

    @app.route("/login/manual", methods=['POST'])
    @limiter.limit("5 per minute")
    def manual_login():
        """Manual name-based login"""
        data = request.get_json(silent=True)
        player_name = clean_name(data.get('player_name') if isinstance(data, dict) else None, '')

        if len(player_name) < 2:
            return jsonify(
                {'success': False, 'error': 'Name must be at least 2 characters'}), 400

        session['user'] = {
            'name': player_name,
            'first_name': player_name.split()[0] if ' ' in player_name else player_name,
            'last_name': player_name.split()[-1] if ' ' in player_name else '',
            'email': None,
            'picture': None,
            'login_type': 'manual'
        }

        return jsonify({'success': True, 'user': session['user']})

    @app.route("/logout")
    def logout():
        session.pop('user', None)
        return redirect(url_for('home'))

    @app.route("/about")
    def about():
        return render_template("about.html")

    # The App Store needs a public privacy policy and a support page. Both are
    # plain pages with no scripts (templates/privacy.html, support.html). The
    # contact address comes from SUPPORT_EMAIL so no personal address is baked
    # into the repository.
    @app.route("/privacy")
    def privacy():
        return render_template("privacy.html", contact=os.environ.get("SUPPORT_EMAIL", ""))

    @app.route("/support")
    def support():
        return render_template("support.html", contact=os.environ.get("SUPPORT_EMAIL", ""))

    # For Render's health check (and an uptime monitor): cheap, no template,
    # no rate limit, so a busy party on one Wi-Fi can never fail it.
    @app.route("/healthz")
    @limiter.exempt
    def healthz():
        return {"ok": True}

    @app.after_request
    def security_headers(response):
        """Browser hardening for the web pages. The native apps ignore these."""
        if response.mimetype == "text/html":
            response.headers.setdefault("Content-Security-Policy", content_security_policy())
        elif response.mimetype == "application/json":
            response.headers.setdefault("Content-Security-Policy",
                                        "default-src 'none'; frame-ancestors 'none'")
        # Popups stay reachable: Google's sign-in opens one.
        response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin-allow-popups")
        response.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy",
                                    "camera=(), microphone=(), geolocation=(), payment=()")
        if is_https():
            response.headers.setdefault("Strict-Transport-Security", "max-age=15552000")
        return response

    # Error handlers
    @app.errorhandler(404)
    def not_found(error):
        try:
            return render_template('404.html'), 404
        except Exception:
            return '<h1>404 - Page Not Found</h1><a href="/">Go Home</a>', 404

    @app.errorhandler(500)
    def internal_error(error):
        try:
            return render_template('500.html'), 500
        except Exception as e:
            print(f"500 error handler exception: {e}")
            return '<h1>500 - Internal Server Error</h1><p>An unexpected error occurred.</p><a href="/">Go Home</a>', 500

    return app, socketio


if __name__ == "__main__":
    # The hosted server runs this file directly (Dockerfile). Debug mode is
    # for a developer's laptop only: its file-watching reloader re-scans every
    # loaded module once a second and its debugger serves a code console on
    # errors -- real CPU on a small host, and not something to expose.
    # FLASK_DEBUG=1 turns it back on locally.
    debug = os.environ.get("FLASK_DEBUG", "").strip().lower() in ("1", "true", "yes")
    app, socketio = create_app('development' if debug else 'production')
    print("\n🚀 Starting Futuristic Games Hub...")
    print("📍 Server running at: http://localhost:5000")
    print("🎮 Games loaded:")
    print("   ✅ Tic-Tac-Toe")
    print("   ✅ Snake & Ladder")
    print("   ✅ Roulette Casino")
    print("   ✅ Texas Hold'em Poker")
    print("   ✅ Trivia")
    print("   ✅ Canvas Battle")
    print("   ✅ Four in a Row")
    print()
    socketio.run(app, debug=debug, use_reloader=debug, host='0.0.0.0', port=5000,  # a container listens on all interfaces  # nosec B104
                 allow_unsafe_werkzeug=True)
