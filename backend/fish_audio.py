"""Fish Audio, direct: the character voice clone's one client.

The clone lives here and nowhere else. Clone-making cannot ride
OpenRouter — OpenRouter's speech route speaks the public voice
library under the OpenRouter key, and Fish's own docs state a
created voice is used "with an API key from the account that owns
it": a clone made under this app's Fish account is owned by that
account, so the OpenRouter route can never speak it. Clone-making
and clone speech therefore both go direct to Fish with the one
server-side key, `FISH_AUDIO_API_KEY`, in the app's standing env
pattern (a sibling of OPENROUTER_API_KEY in ai_service). The key
never leaves the server and never reaches the browser.

When the key is absent the feature is off, honestly: the voice
seat says so in its own face, no sample is accepted, and no clone
is pretended into existence. `voice_cloning_enabled` is the one
read of that fact.

Every call raises on failure. The callers decide what a failure
means: the sample endpoint refuses the sample, the render's save
fails the generation rather than deliver the model's own voice
under a "My voice" pick.
"""

import os
from pathlib import Path

import httpx

FISH_AUDIO_API_KEY = os.environ.get("FISH_AUDIO_API_KEY", "")
FISH_API_BASE = "https://api.fish.audio"
# The speech engine is chosen by the `model` HEADER on the speech
# call, not a body field. s3-pro is Fish's current recommended
# engine (read off Fish's own docs, Dec 21 2026); s1 is deprecated
# and retires Dec 31 2026, so it is never named here.
FISH_TTS_MODEL = "s3-pro"

_SAMPLE_CONTENT_TYPES = {
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".wav": "audio/wav",
    ".webm": "audio/webm",
    ".ogg": "audio/ogg",
}


def voice_cloning_enabled() -> bool:
    """Is the clone feature switched on — is the server's Fish key set?"""
    return bool(FISH_AUDIO_API_KEY)


def _headers() -> dict:
    return {"Authorization": f"Bearer {FISH_AUDIO_API_KEY}"}


async def create_voice_clone(sample_path, title: str, transcript: str = "") -> str:
    """Make a private voice clone from one sample file. Returns its id.

    The fast train mode makes the model usable as soon as the call
    answers, and the model is private to this account — it is one
    founder's own voice, never a library voice. The transcript is
    sent when the caller has it (the sample's own words, beginning
    with the agreement line); Fish performs its own transcription
    when none is given.
    """
    path = Path(sample_path)
    content_type = _SAMPLE_CONTENT_TYPES.get(path.suffix.lower(), "audio/mpeg")
    data = {
        "type": "tts",
        "title": (title or "My voice")[:200],
        "train_mode": "fast",
        "visibility": "private",
    }
    if transcript:
        data["texts"] = transcript
    files = {"voices": (path.name, path.read_bytes(), content_type)}
    async with httpx.AsyncClient(timeout=120) as client:
        resp = await client.post(
            f"{FISH_API_BASE}/model", headers=_headers(), data=data, files=files
        )
    if resp.status_code not in (200, 201):
        raise RuntimeError(f"voice service answered {resp.status_code}")
    try:
        body = resp.json()
    except Exception:
        body = None
    voice_id = ""
    if isinstance(body, dict):
        voice_id = str(body.get("_id") or body.get("id") or "")
    if not voice_id:
        raise RuntimeError("voice service returned no voice id")
    return voice_id


async def synthesize_with_voice(voice_id: str, text: str) -> tuple[bytes, str]:
    """Speak `text` in the cloned voice `voice_id`. Returns (audio, media type).

    Raises on any failure — an unknown voice, a refusal, an empty
    body — because the render path's answer to a failure is to fail
    the generation honestly, never to fall back to another voice.
    """
    clean = " ".join(str(text or "").split())
    if not clean:
        raise ValueError("nothing to say")
    if not voice_id:
        raise ValueError("no cloned voice to speak with")
    headers = {**_headers(), "model": FISH_TTS_MODEL}
    payload = {"text": clean, "reference_id": voice_id, "format": "mp3"}
    async with httpx.AsyncClient(timeout=120) as client:
        resp = await client.post(
            f"{FISH_API_BASE}/v1/tts", headers=headers, json=payload
        )
    if resp.status_code != 200:
        raise RuntimeError(f"voice service answered {resp.status_code}")
    audio = resp.content or b""
    if len(audio) < 64:
        raise RuntimeError("voice service returned no audio")
    return audio, "audio/mpeg"


async def delete_voice_clone(voice_id: str) -> None:
    """Delete the clone at Fish. Raises on failure; callers that are
    themselves deleting (the founder removing their voice) treat a
    failure here as best-effort and log it — the app's own record is
    what the founder's delete promises to clear."""
    if not voice_id:
        return
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.delete(
            f"{FISH_API_BASE}/model/{voice_id}", headers=_headers()
        )
    if resp.status_code not in (200, 204, 404):
        raise RuntimeError(f"voice service answered {resp.status_code}")
