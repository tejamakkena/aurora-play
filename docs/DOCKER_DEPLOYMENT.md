# Running the Rumpus server with Docker

The server is one container. There is no database: rooms live in memory, and
scores, profiles and caches are files under `data/`.

## On your own machine

```bash
docker compose up --build
```

Then open <http://localhost:5000>. Phones and the TV on the same Wi-Fi reach it
at your machine's address, for example `http://192.168.1.20:5000`. Stop it with
`docker compose down`; add `-v` to delete the saved scores as well.

Without Compose:

```bash
docker build -t rumpus-server .
docker run --rm -p 5000:5000 --env-file .env rumpus-server
```

## Settings

Put these in a `.env` file next to `docker-compose.yml`. It is ignored by Git
and never copied into the image.

| Setting | What it does |
| --- | --- |
| `SECRET_KEY` | Signs sign-in tokens and web sessions. Make one with `python -c "import secrets; print(secrets.token_hex(32))"`. Without it the server makes a new one at every start, and everyone signs in again. |
| `OPENAI_API_KEY`, `GEMINI_API_KEY` | Optional. The cloud voice and freshly written questions. |
| `SUPPORT_EMAIL` | Shown on the privacy and support pages. |
| `SOCKETIO_CORS_ORIGINS` | Extra websites allowed to connect. Leave it out normally. |
| `TRUSTED_PROXY_HOPS` | How many proxies you run in front of the server (0 by default, 1 on Render). |

## On a public host

Render builds this same `Dockerfile`. Anywhere else:

- Put an HTTPS proxy (Caddy, nginx, a load balancer) in front, forward
  WebSocket upgrades and `X-Forwarded-Proto`, and set `TRUSTED_PROXY_HOPS=1`
  so rate limits count players rather than the proxy.
- Keep it to one container. Rooms are in memory, so a second copy would not
  know about the first one's rooms.
- `/healthz` answers when the server is up; the image checks it itself.

## What the image does for safety

- Runs as an ordinary user that can write only to `/app/data`.
- Contains no compiler, no tests, no Git history and no `.env`.
- Under Compose it also drops every Linux capability and cannot gain new ones.

## If something is wrong

- **It will not start:** `docker compose logs web`.
- **Port 5000 is taken** (AirPlay uses it on a Mac): change the left-hand number
  in `docker-compose.yml`, for example `"8080:5000"`.
- **"Permission denied" writing to `data/`:** an old volume made when the
  server ran as root. `docker compose down -v` recreates it.
