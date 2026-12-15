"""
The Voice way's made voice (Dec 5 2026, Kasra's order).

The walk's speaking turns can be made by a speech model behind the
app's own OpenRouter key instead of borrowed from the device. The
contract pinned here: one call per turn to the speech endpoint with
the configured model, the turn's audio handed back whole, and every
failure surfacing as an error the route turns into a 502 — because
the client's standing answer to a failed turn is the device voice,
and a silent success-shaped failure would strand the walk.

The provider is faked throughout: these tests are about the
request/response contract, not about any speech model.
"""
import asyncio
import sys
from pathlib import Path

import pytest
from fastapi import HTTPException

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import ai_service
from routers import voice_speech

AUDIO_BYTES = b"\xff\xfb" + b"\x00" * 256


def _run(coro):
    return asyncio.run(coro)


class _FakeResponse:
    def __init__(self, status_code=200, content=AUDIO_BYTES, headers=None, json_body=None):
        self.status_code = status_code
        self.content = content
        self.headers = headers or {"content-type": "audio/mpeg"}
        self._json_body = json_body

    def json(self):
        if self._json_body is None:
            raise ValueError("no json body")
        return self._json_body


def _fake_client(calls, response):
    class Client:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def post(self, url, headers=None, json=None):
            calls.append({"url": url, "headers": headers, "json": json})
            return response

    return Client


def test_synthesize_speech_posts_one_turn_to_the_speech_endpoint(monkeypatch):
    calls = []
    monkeypatch.setattr(ai_service.httpx, "AsyncClient", _fake_client(calls, _FakeResponse()))
    audio, media_type = _run(ai_service.synthesize_speech("  Which   angle should lead? "))
    assert audio == AUDIO_BYTES
    assert media_type == "audio/mpeg"
    assert len(calls) == 1
    assert calls[0]["url"] == f"{ai_service.OPENROUTER_BASE}/audio/speech"
    assert calls[0]["json"]["model"] == ai_service.VOICE_SPEECH_MODEL
    assert calls[0]["json"]["input"] == "Which angle should lead?"
    assert calls[0]["json"]["response_format"] == "mp3"
    # Dec 14 2026: the voice is named on every call now — the
    # guard this replaces asserted its absence while the default
    # stood empty, which is the state that let the model choose.
    assert calls[0]["json"]["voice"] == ai_service.VOICE_SPEECH_VOICE


def test_the_made_voice_is_pinned_to_one_named_female_voice():
    # Dec 14 2026 (Kasra's order): the guide speaks in a woman's
    # voice on every turn. The default names one voice from the
    # speech model's public library — Sheila, English (US),
    # female — instead of leaving the choice to the model, whose
    # per-call default spoke in more than one voice.
    assert ai_service.VOICE_SPEECH_DEFAULT_VOICE == "f3a2b90078d54a65af4b95f63bc7798e"
    assert ai_service.VOICE_SPEECH_VOICE


def test_synthesize_speech_unwraps_a_json_audio_envelope(monkeypatch):
    import base64

    calls = []
    response = _FakeResponse(
        content=b"{}",
        headers={"content-type": "application/json"},
        json_body={"audio": base64.b64encode(AUDIO_BYTES).decode("ascii")},
    )
    monkeypatch.setattr(ai_service.httpx, "AsyncClient", _fake_client(calls, response))
    audio, media_type = _run(ai_service.synthesize_speech("Make it, or change it?"))
    assert audio == AUDIO_BYTES
    assert media_type == "audio/mpeg"


def test_synthesize_speech_raises_on_a_refusal(monkeypatch):
    calls = []
    response = _FakeResponse(status_code=503, content=b"", headers={"content-type": "text/plain"})
    monkeypatch.setattr(ai_service.httpx, "AsyncClient", _fake_client(calls, response))
    with pytest.raises(RuntimeError):
        _run(ai_service.synthesize_speech("Which angle should lead?"))


def test_synthesize_speech_refuses_an_empty_turn():
    with pytest.raises(ValueError):
        _run(ai_service.synthesize_speech("   "))


def test_route_hands_back_the_audio(monkeypatch):
    async def fake_synthesize(text):
        assert text == "Which angle should lead?"
        return AUDIO_BYTES, "audio/mpeg"

    monkeypatch.setattr(ai_service, "synthesize_speech", fake_synthesize)
    response = _run(
        voice_speech.voice_way_speech(
            voice_speech.VoiceSpeechRequest(text="Which angle should lead?"),
            user_id="anonymous",
        )
    )
    assert response.body == AUDIO_BYTES
    assert response.media_type == "audio/mpeg"
    assert response.status_code == 200


def test_route_answers_502_when_the_service_fails(monkeypatch):
    async def failing_synthesize(text):
        raise RuntimeError("speech service answered 503")

    monkeypatch.setattr(ai_service, "synthesize_speech", failing_synthesize)
    with pytest.raises(HTTPException) as excinfo:
        _run(
            voice_speech.voice_way_speech(
                voice_speech.VoiceSpeechRequest(text="Which angle should lead?"),
                user_id="anonymous",
            )
        )
    assert excinfo.value.status_code == 502


def test_route_answers_400_for_an_empty_turn():
    with pytest.raises(HTTPException) as excinfo:
        _run(
            voice_speech.voice_way_speech(
                voice_speech.VoiceSpeechRequest(text="   "),
                user_id="anonymous",
            )
        )
    assert excinfo.value.status_code == 400
