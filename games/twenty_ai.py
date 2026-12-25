"""The AI answerer for the 20 Questions race.

Every phone asks yes or no questions at once, so no person can answer them:
a small, cheap model answers each one with YES, NO, SOMETIMES or "can't say".

OpenAI first (OPENAI_API_KEY; CONTENT_TEXT_MODEL picks the model, the same
setting the content service uses; games/openai_models.py), then Gemini (GEMINI_API_KEY). One short
call per question: about 150 tokens in and 2 out. Answers are cached per
secret and question, so the same question asked twice costs once.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.request

from games import llm_json, openai_models

ANSWERS = ("yes", "no", "sometimes", "unsure")
_OPENAI_CHAT = "https://api.openai.com/v1/chat/completions"
_TIMEOUT = 12
_cache: dict[tuple[str, str], str] = {}
_lock = threading.Lock()

_SYSTEM = (
    "You are the answerer in a family game of 20 Questions. The players are "
    "trying to guess a secret. Answer the player's question about the secret "
    "with exactly one word: yes, no, sometimes, or unsure. Use sometimes when "
    "it depends, and unsure when the question is not a yes or no question or "
    "cannot be answered fairly. Never reveal or hint at the secret."
)


def configured() -> bool:
    return llm_json.configured()


def _key(secret: str, question: str) -> tuple[str, str]:
    norm = re.sub(r"[^a-z0-9 ]", "", question.lower())
    return secret.lower(), " ".join(norm.split())


def _parse(text: str) -> str:
    word = re.sub(r"[^a-z]", " ", (text or "").lower()).split()
    for w in word:
        if w in ANSWERS:
            return w
        if w in ("maybe", "partly", "depends"):
            return "sometimes"
    return "unsure"


def _openai(prompt: str) -> str:
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise llm_json.LLMError("OPENAI_API_KEY is not set")
    body = json.dumps(openai_models.chat_body(
        openai_models.text_model("CONTENT_TEXT_MODEL"),
        [{"role": "system", "content": _SYSTEM},
         {"role": "user", "content": prompt}],
        temperature=0, max_tokens=3,
    )).encode("utf-8")
    req = urllib.request.Request(_OPENAI_CHAT, data=body, headers={
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "User-Agent": "AuroraPlay/1.0 (twenty)",
    })
    with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:  # fixed https URL  # nosec B310
        data = json.loads(resp.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"]


def _gemini(prompt: str) -> str:
    from games import topic_gen
    model = topic_gen._genai_model(temperature=0)
    return model.generate_content(f"{_SYSTEM}\n\n{prompt}").text


#: After this many failures in a row the answerer counts as down for a while
#: (an expired key, no network), and new games are not offered the race.
_FAILS_DOWN = 3
_DOWN_SECONDS = 600
_fails = 0
_failed_at = 0.0


def healthy() -> bool:
    """Set up, and not failing every call it gets."""
    down = _fails >= _FAILS_DOWN and time.time() - _failed_at < _DOWN_SECONDS
    return configured() and not down


def answer(secret: str, category: str, question: str) -> str:
    """yes / no / sometimes / unsure. Never raises: a failure is "unsure"."""
    return answer_or_none(secret, category, question) or "unsure"


def answer_or_none(secret: str, category: str, question: str) -> str | None:
    """Like ``answer``, but None when nobody could be asked."""
    global _fails, _failed_at
    key = _key(secret, question)
    with _lock:
        if key in _cache:
            return _cache[key]
    prompt = f"The secret is: {secret} (category: {category}).\nQuestion: {question}"
    result, ok = "unsure", False
    for call in (_openai, _gemini):
        try:
            result, ok = _parse(call(prompt)), True
            break
        except Exception:
            continue
    if not ok:
        with _lock:
            _fails, _failed_at = _fails + 1, time.time()
        return None                     # a failed call is not remembered
    with _lock:
        _fails = 0
        if len(_cache) > 5000:
            _cache.clear()
        _cache[key] = result
    return result
