# Security

## Reporting a vulnerability

Please report security issues privately, not in a public issue: use GitHub's
"Report a vulnerability" button on the Security tab of this repository, or email
the support address on the app's App Store page. Include what you found, how to
reproduce it and the version or commit. You will get a reply within a few days.

## What is checked automatically

| Check | Where | When |
| --- | --- | --- |
| Static analysis of the backend (Bandit, medium and up) | `.github/workflows/security.yml` | every PR, push to main, weekly |
| Dependency audit of `requirements.txt` (pip-audit) | `security.yml` | same |
| Secret scan of the whole git history (gitleaks) | `security.yml` | same |
| Code scanning (CodeQL: Python, JavaScript, Actions) | GitHub default setup | every PR, push |
| Dynamic scan of the running server (OWASP ZAP baseline) | `.github/workflows/dast.yml` | weekly and on demand |
| Backend tests on Python 3.10 and 3.13 | `.github/workflows/ci.yml` | every PR, push |
| Dependency update PRs (pip, Actions, Swift packages) | `.github/dependabot.yml` | weekly |

A finding is either fixed or carries a `# nosec <id>` marker on its line, with the
reason written just before it.

## What the server does and does not hold

- No accounts or passwords. Players are a random device id and a display name.
- Game Center sign-in sends only a one-way hash of the player id.
- API keys (OpenAI, ElevenLabs, Gemini) live in server environment variables and
  are never sent to the apps.
- Browser pages get `nosniff`, frame, referrer and permissions headers, and HSTS
  behind https. The Content-Security-Policy runs only this server's scripts,
  Google's sign-in button and inline blocks carrying that response's nonce
  (`content_security_policy` in `app.py`). Inline styles are still allowed.
- Production never signs web sessions with a known key: without `SECRET_KEY` it
  mints a random one at start.

## Rules the code relies on

- **Who may control a TV room.** Only the TV that opened it, proved by its private
  `hostID` or the key inside its resume data. Anything else that says it is a TV
  may watch. A phone acts only for its own player, and gets a dropped seat back
  only by sending the same private `seatKey` it joined with.
- **Browser games.** Register socket handlers through `GuardedSocketIO`
  (`utils/legacy_socket.py`), which cleans every payload, and keep rooms in a
  `RoomTable`, which has a size limit.
- **Request bodies.** Read them with `utils/client_input.py`, so a list, a string
  or `1e999` is refused rather than crashing the handler.
- **HTML.** Wrap anything a player typed in `escapeHtml()` before `innerHTML`. Use
  `data-click="functionName"` for buttons: the browser policy blocks `onclick`.
- **Workflows.** Pin actions to a commit, and pass inputs through `env:`, never
  straight into a script.

`tests/test_security_hardening.py` fails when one of these is broken.
