"""The move off the OpenAI models that shut down in January 2027.

gpt-4o-mini (text) shuts down Jan 14, 2027 and gpt-4o-mini-tts (voice) on
Jan 6, 2027. These tests pin the replacement defaults, the request bodies the
new models accept, and the Realtime voice path, without any network call.
"""

import base64
import json
import wave
import io

import pytest

from games import openai_models, voice


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch, tmp_path):
    for name in ("OPENAI_TEXT_MODEL", "CONTENT_TEXT_MODEL", "TRAVEL_TEXT_MODEL",
                 "OPENAI_REASONING_EFFORT", "TTS_MODEL", "TTS_PROVIDER", "TTS_VOICE",
                 "TTS_STYLES"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("TTS_CACHE_PATH", str(tmp_path / "tts"))


# --- text -------------------------------------------------------------------

def test_defaults_are_the_named_replacements():
    assert openai_models.text_model() == "gpt-6-luna"
    assert openai_models.text_model("CONTENT_TEXT_MODEL") == "gpt-6-luna"
    assert voice._config()["model"] == "gpt-realtime-2.1-mini"


def test_specific_setting_wins_over_the_shared_one(monkeypatch):
    monkeypatch.setenv("OPENAI_TEXT_MODEL", "gpt-6-sol")
    monkeypatch.setenv("TRAVEL_TEXT_MODEL", "gpt-6-luna-mini")
    assert openai_models.text_model("CONTENT_TEXT_MODEL") == "gpt-6-sol"
    assert openai_models.text_model("TRAVEL_TEXT_MODEL") == "gpt-6-luna-mini"


def test_reasoning_model_body_turns_thinking_off_and_keeps_sampling():
    body = openai_models.chat_body("gpt-6-luna", [{"role": "user", "content": "hi"}],
                                   temperature=0, max_tokens=3, json_object=True)
    assert body["reasoning_effort"] == "none"
    assert body["temperature"] == 0
    assert body["max_completion_tokens"] == 3
    assert "max_tokens" not in body
    assert body["response_format"] == {"type": "json_object"}


def test_thinking_on_drops_parameters_reasoning_models_refuse(monkeypatch):
    monkeypatch.setenv("OPENAI_REASONING_EFFORT", "low")
    body = openai_models.chat_body("gpt-6-luna", [], temperature=1.0, max_tokens=3)
    assert body["reasoning_effort"] == "low"
    assert "temperature" not in body and "max_completion_tokens" not in body


def test_older_model_gets_no_reasoning_field():
    body = openai_models.chat_body("gpt-4o-mini", [], temperature=1.0)
    assert "reasoning_effort" not in body and body["temperature"] == 1.0


def test_content_request_uses_the_new_model(monkeypatch):
    from games import llm_json
    sent = {}

    class Resp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self):
            return json.dumps({"choices": [{"message": {"content": '{"items": ["a"]}'}}]}).encode()

    def fake_urlopen(req, timeout=None):
        sent["body"] = json.loads(req.data.decode())
        return Resp()

    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setattr(llm_json.urllib.request, "urlopen", fake_urlopen)
    assert llm_json._openai("make items", "system") == ["a"]
    assert sent["body"]["model"] == "gpt-6-luna"
    assert sent["body"]["reasoning_effort"] == "none"


def test_twenty_questions_request_uses_the_new_model(monkeypatch):
    from games import twenty_ai
    sent = {}

    class Resp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self):
            return json.dumps({"choices": [{"message": {"content": "YES"}}]}).encode()

    def fake_urlopen(req, timeout=None):
        sent["body"] = json.loads(req.data.decode())
        return Resp()

    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setattr(twenty_ai.urllib.request, "urlopen", fake_urlopen)
    assert twenty_ai._openai("Is it alive?") == "YES"
    assert sent["body"]["model"] == "gpt-6-luna"
    assert sent["body"]["max_completion_tokens"] == 3


# --- voice ------------------------------------------------------------------

class FakeWS:
    def __init__(self, replies):
        self.sent = []
        self.replies = list(replies)
        self.closed = False

    def send(self, data):
        self.sent.append(json.loads(data))

    def recv(self):
        return json.dumps(self.replies.pop(0))

    def close(self):
        self.closed = True


def _audio_replies(pcm=b"\x01\x00" * 480):
    half = len(pcm) // 2
    return [
        {"type": "session.updated"},
        {"type": "response.output_audio.delta", "delta": base64.b64encode(pcm[:half]).decode()},
        {"type": "response.output_audio.delta", "delta": base64.b64encode(pcm[half:]).decode()},
        {"type": "response.done", "response": {"status": "completed"}},
    ]


def test_realtime_voice_speaks_the_line_and_returns_wav(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    ws = FakeWS(_audio_replies())
    seen = {}

    def connect(url, headers, timeout):
        seen["url"], seen["headers"] = url, headers
        return ws

    monkeypatch.setattr(voice, "_realtime_connect", connect)
    audio, source = voice.synthesize_speech("Welcome, Priya!", style="welcome")
    assert source == "openai"
    assert voice.audio_mimetype(audio) == "audio/wav"
    with wave.open(io.BytesIO(audio)) as wav:
        assert wav.getframerate() == 24000 and wav.getnchannels() == 1
        assert wav.getnframes() == 480
    assert seen["url"].endswith("/v1/realtime?model=gpt-realtime-2.1-mini")
    assert "Authorization: Bearer sk-test" in seen["headers"]
    session = ws.sent[0]["session"]
    assert ws.sent[0]["type"] == "session.update"
    assert session["output_modalities"] == ["audio"]
    assert session["audio"]["output"]["voice"] == "marin"
    assert "exactly as written" in session["instructions"]
    assert "How to say it" in session["instructions"]          # the style rides along
    assert ws.sent[1]["item"]["content"][0]["text"] == "Welcome, Priya!"
    assert ws.sent[2] == {"type": "response.create"}
    assert ws.closed

    # Second ask is served from the cache, no new connection.
    monkeypatch.setattr(voice, "_realtime_connect", lambda *a: pytest.fail("paid twice"))
    again, source = voice.synthesize_speech("Welcome, Priya!", style="welcome")
    assert source == "cache" and again == audio


def test_realtime_error_event_becomes_voice_error(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    ws = FakeWS([{"type": "error", "error": {"code": "invalid_api_key",
                                              "message": "Incorrect API key"}}])
    monkeypatch.setattr(voice, "_realtime_connect", lambda *a: ws)
    with pytest.raises(voice.VoiceError, match="invalid_api_key"):
        voice.synthesize_speech("Hello there")
    assert ws.closed


def test_realtime_without_audio_is_an_error(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    ws = FakeWS([{"type": "response.done", "response": {"status": "completed"}}])
    monkeypatch.setattr(voice, "_realtime_connect", lambda *a: ws)
    with pytest.raises(voice.VoiceError, match="no audio"):
        voice.synthesize_speech("Hello again")


def test_old_speech_model_still_uses_the_speech_endpoint(monkeypatch):
    """Until Jan 6, 2027 TTS_MODEL=gpt-4o-mini-tts keeps the old path (MP3)."""
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("TTS_MODEL", "gpt-4o-mini-tts")
    monkeypatch.setattr(voice, "_realtime_connect", lambda *a: pytest.fail("realtime used"))
    sent = {}

    class Resp:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b"ID3fake-mp3"

    def fake_urlopen(req, timeout=None):
        sent["url"] = req.full_url
        return Resp()

    monkeypatch.setattr(voice.urllib.request, "urlopen", fake_urlopen)
    audio, _ = voice.synthesize_speech("Old voice")
    assert sent["url"].endswith("/v1/audio/speech")
    assert voice.audio_mimetype(audio) == "audio/mpeg"


def test_tts_endpoint_serves_wav_with_the_right_type(monkeypatch):
    from flask import Flask
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setattr(voice, "_realtime_connect", lambda *a: FakeWS(_audio_replies()))
    app = Flask(__name__)
    app.register_blueprint(voice.voice_bp, url_prefix="/api/voice")
    resp = app.test_client().get("/api/voice/tts?text=Ready%3F")
    assert resp.status_code == 200
    assert resp.mimetype == "audio/wav"
    assert resp.data[:4] == b"RIFF"
