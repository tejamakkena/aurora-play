"""The OpenAI models Rumpus calls, kept in one place.

OpenAI shuts down gpt-4o-mini (and gpt-4o, gpt-4.1, gpt-4.1-mini) on
Jan 14, 2027, and the old speech models (tts-1, tts-1-hd, gpt-4o-mini-tts) on
Jan 6, 2027. Its deprecations page names the replacements used here:

    text    gpt-6-luna             (Chat Completions)
    speech  gpt-realtime-2.1-mini  (Realtime API only; games/voice.py)

Every default can be changed without a code change:

    OPENAI_TEXT_MODEL        every text call (content, 20 Questions, travel)
    CONTENT_TEXT_MODEL       content + 20 Questions only (wins over the above)
    TRAVEL_TEXT_MODEL        travel mode only (wins over the above)
    OPENAI_REASONING_EFFORT  for gpt-5/gpt-6/o-series models; default "none"
    TTS_MODEL                the cloud voice (games/voice.py)
"""

import os

TEXT_MODEL = "gpt-6-luna"
TTS_MODEL = "gpt-realtime-2.1-mini"

_REASONING_PREFIXES = ("gpt-5", "gpt-6", "o1", "o3", "o4")


def text_model(env_var: str | None = None) -> str:
    """The text model: ``env_var`` if set, then OPENAI_TEXT_MODEL, then the default."""
    for name in (env_var, "OPENAI_TEXT_MODEL"):
        value = (os.environ.get(name) or "").strip() if name else ""
        if value:
            return value
    return TEXT_MODEL


def is_reasoning(model: str) -> bool:
    return str(model).startswith(_REASONING_PREFIXES)


def chat_body(model: str, messages: list, *, temperature: float | None = None,
              max_tokens: int | None = None, json_object: bool = False) -> dict:
    """A Chat Completions request body that the given model accepts.

    Reasoning models (gpt-5, gpt-6, o-series) reject ``temperature`` unless
    ``reasoning_effort`` is "none", and count their thinking against the token
    limit. Rumpus sends "none" by default, which is the closest match to how
    gpt-4o-mini behaved: fast, cheap, and the same sampling controls.
    ``max_tokens`` is sent as ``max_completion_tokens``, which every current
    model accepts (``max_tokens`` is deprecated and refused by reasoning models).
    """
    body: dict = {"model": model, "messages": messages}
    thinking = False
    if is_reasoning(model):
        effort = (os.environ.get("OPENAI_REASONING_EFFORT") or "none").strip()
        body["reasoning_effort"] = effort
        thinking = effort != "none"
    if temperature is not None and not thinking:
        body["temperature"] = temperature
    if max_tokens is not None and not thinking:
        # With thinking on, a tight cap would be spent on reasoning and leave
        # an empty answer, so no cap is sent then.
        body["max_completion_tokens"] = max_tokens
    if json_object:
        body["response_format"] = {"type": "json_object"}
    return body
