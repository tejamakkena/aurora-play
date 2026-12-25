FROM python:3.13-slim-bookworm

WORKDIR /app

# Dependencies first, so a code change does not reinstall them. Only the
# runtime ones: pylint/pytest/bandit (dev-requirements.txt) are for local
# development. Everything installs from ready-made wheels, so the image needs
# no compiler or other system packages.
COPY requirements.txt /app/
RUN pip install --no-cache-dir -r requirements.txt

COPY . /app

# Run as an ordinary user: a bug in the app should not hand anyone root. The
# server only writes under data/ (caches, scores, profiles).
RUN useradd --system --no-create-home --shell /usr/sbin/nologin app \
    && mkdir -p /app/data && chown -R app:app /app/data
USER app

# Production mode unless FLASK_DEBUG=1 (see app.py's __main__).
ENV FLASK_APP=app.py FLASK_DEBUG=0 PYTHONDONTWRITEBYTECODE=1

EXPOSE 5000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s CMD \
    ["python", "-c", "import os, urllib.request as u; u.urlopen('http://127.0.0.1:' + os.environ.get('PORT', '5000') + '/healthz', timeout=4)"]

# Run the application under gunicorn with one gevent worker (see wsgi.py:
# one worker because rooms live in memory; gevent so hundreds of phone
# WebSockets don't each need an OS thread). `python app.py` still works for a
# laptop but is Flask's development server, not meant for real players.
# "flask run" would serve the WSGI app without Socket.IO -- don't use it.
CMD ["gunicorn", "-c", "gunicorn.conf.py", "wsgi:app"]
