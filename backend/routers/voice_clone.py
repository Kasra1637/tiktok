"""The character's own voice: sample, clone, keep or delete.

One founder, one character, one voice (Kasra's order, Dec 21
2026). The seat stands in the character setup, beside the
character's photo, because the voice is a property of the
character exactly the way the photo is: given once, then standing
behind every video until it is replaced or removed.

The consent shape is the feature's spine. The sample must BEGIN
with the founder reading the agreement line aloud — proof, inside
the very recording being cloned, that a live person agreed — and
the founder also affirms it on screen and types the sample's
words, which must start with that same line. The clone is made
from that sample by the voice service (fish_audio, direct: a
clone is owned by the account whose key made it, so the
OpenRouter speech route can never speak it), the founder hears
the clone speak one line back, and only an explicit keep writes
the voice onto the profile. The sample itself is filed as a
library asset in the audio kind, marked rights-confirmed, private
to the account; the profile holds the clone's id, the sample's
moment, and the sample asset's id.

Deleting the voice — here, or by deleting the sample asset in the
library (routers.assets carries the same hook) — deletes the
clone at the service and the sample in the app in one action. A
clone never appears on another account: every read and write here
is scoped to the caller's own profile row.

When the server carries no Fish key the feature is off, and says
so in its own face: the state read reports it, and the sample
endpoint refuses before it accepts a single byte. Nothing here
pretends a clone exists that was never made.

server.py stays thin composition: it includes this router and
hands it the composition root, and the DB helpers and the asset
filing helpers are resolved at call time through it, because
every test redirects `server.DB_PATH` and monkeypatches
`server.<name>`. No import of server here.
"""

import base64
import logging
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

import fish_audio
import overlays
from auth import get_current_user_id
from models import now_iso
from routers.assets import ASSET_ALLOWED_EXT, _asset_dir, _delete_one_asset, _store_asset_file

logger = logging.getLogger(__name__)

router = APIRouter()

_server = None


def configure_voice_clone(server_module):
    """Give the router its composition root. Called once at include time."""
    global _server
    _server = server_module


def _cfg(name):
    if _server is None:
        raise RuntimeError("voice clone router used before configure_voice_clone ran")
    return getattr(_server, name)


# The agreement, read aloud at the head of the sample (the
# strategy's section 6 words, settled Dec 21 2026). It is served to
# the seat by the state read below, so the words the founder reads
# and the words this endpoint checks are one string, never two
# copies that can drift.
AGREEMENT_LINE = (
    "This is my own voice, and I give this app permission to copy it "
    "and use it to make videos for my account."
)

# The line the clone speaks back before the founder keeps it: it
# says what it is, in the voice itself, so keeping or re-recording
# is judged on the copy the founder actually hears.
PREVIEW_LINE = "This is your voice, saved for your videos. If it sounds like you, keep it."

# The service's floor is 10 seconds of one clear speaker (Fish's
# own docs: 10–30 seconds works best). The seat asks for about 30;
# this endpoint enforces the floor.
MIN_SAMPLE_SECONDS = 10.0
VOICE_SAMPLE_MAX_BYTES = 50 * 1024 * 1024  # 50 MB ceiling


class VoiceKeepRequest(BaseModel):
    voice_id: str
    asset_id: str


def _normalize_words(text: str) -> str:
    """Words only, lowered and single-spaced: the shape two
    renderings of the same spoken line are compared in, so a
    capital or a comma never fails an honest reading."""
    lowered = "".join(ch if ch.isalnum() or ch.isspace() else " " for ch in (text or "").lower())
    return " ".join(lowered.split())


async def _profile_or_404(profile_id: str, user_id: str) -> dict:
    profile = await _cfg("_fetch_one")(
        "SELECT * FROM brand_profiles WHERE id = ? AND user_id = ?",
        (profile_id, user_id),
    )
    if not profile:
        raise HTTPException(status_code=404, detail="App Profile not found")
    return profile


def _voice_state(profile: dict) -> dict:
    """The seat's whole read: whether the feature is on, the
    agreement the sample must begin with, and the voice standing
    on the character (or none)."""
    voice = None
    if profile.get("voice_id"):
        voice = {
            "voice_id": profile["voice_id"],
            "sampled_at": profile.get("voice_sampled_at") or "",
            "asset_id": profile.get("voice_asset_id") or "",
        }
    return {
        "enabled": fish_audio.voice_cloning_enabled(),
        "agreement_line": AGREEMENT_LINE,
        "voice": voice,
    }


@router.get("/app-profiles/{profile_id}/voice")
async def get_profile_voice(
    profile_id: str, user_id: str = Depends(get_current_user_id)
):
    profile = await _profile_or_404(profile_id, user_id)
    return _voice_state(profile)


@router.post("/app-profiles/{profile_id}/voice/sample")
async def sample_profile_voice(
    profile_id: str,
    file: UploadFile = File(...),
    agreed: bool = Form(False),
    transcript: str = Form(""),
    user_id: str = Depends(get_current_user_id),
):
    """Take one sample, make its clone, and hand the clone back
    speaking — staged, not saved. Nothing lands on the profile
    until the keep call: the founder hears the copy first, and a
    rejected copy is discarded whole (clone and sample together)
    by the discard call. A sample whose preview cannot be spoken
    is refused and cleaned up the same way, so a staged voice
    never lingers half-made."""
    profile = await _profile_or_404(profile_id, user_id)
    if not fish_audio.voice_cloning_enabled():
        raise HTTPException(
            status_code=503,
            detail="Voice cloning is not switched on yet.",
        )
    if not agreed:
        raise HTTPException(
            status_code=400,
            detail=(
                "Tick the box to say the voice is yours and the "
                "agreement was read aloud at the start of the sample."
            ),
        )
    if not _normalize_words(transcript).startswith(_normalize_words(AGREEMENT_LINE)):
        raise HTTPException(
            status_code=400,
            detail=(
                "Your sample must start with the agreement line, read "
                "aloud. Type what you said, starting with that line."
            ),
        )
    ext = Path(file.filename or "").suffix.lower()
    allowed = ASSET_ALLOWED_EXT["audio"]
    if ext not in allowed:
        raise HTTPException(
            status_code=400,
            detail=f"A voice sample must be one of: {', '.join(sorted(allowed))}",
        )
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="The recording is empty.")
    if len(raw) > VOICE_SAMPLE_MAX_BYTES:
        raise HTTPException(
            status_code=400,
            detail=f"A voice sample is larger than {VOICE_SAMPLE_MAX_BYTES // (1024 * 1024)} MB.",
        )

    asset_id = str(uuid.uuid4())
    target = _asset_dir(profile_id) / f"{asset_id}{ext}"
    _cfg("_write_durable_upload_cache")(target, raw)
    duration = 0.0
    try:
        duration = overlays.probe_duration(target) or 0.0
    except Exception:
        duration = 0.0
    if duration <= 0:
        target.unlink(missing_ok=True)
        raise HTTPException(
            status_code=400,
            detail="That recording could not be read. Try recording again.",
        )
    if duration < MIN_SAMPLE_SECONDS:
        target.unlink(missing_ok=True)
        raise HTTPException(
            status_code=400,
            detail=(
                f"Your sample is {int(duration)} seconds — speak for at "
                f"least {int(MIN_SAMPLE_SECONDS)} seconds. About 30 "
                "seconds makes the clearest copy."
            ),
        )

    try:
        voice_id = await fish_audio.create_voice_clone(
            target,
            title=f"{profile.get('brand_name') or 'My voice'} voice",
            transcript=transcript.strip(),
        )
    except Exception:
        target.unlink(missing_ok=True)
        raise HTTPException(
            status_code=502,
            detail="The voice service could not make your clone. Try again.",
        )
    try:
        asset = await _store_asset_file(
            profile_id=profile_id, asset_kind="voice_sample",
            filename=file.filename or f"voice-sample{ext}",
            content_type=file.content_type, asset_id=asset_id, target=target,
            label="Voice sample", notes="", rights_confirmed=True,
            user_id=user_id,
        )
    except Exception:
        try:
            await fish_audio.delete_voice_clone(voice_id)
        except Exception:
            pass
        target.unlink(missing_ok=True)
        raise HTTPException(
            status_code=502,
            detail="Your sample could not be saved. Try again.",
        )
    try:
        preview_audio, preview_media_type = await fish_audio.synthesize_with_voice(
            voice_id, PREVIEW_LINE
        )
    except Exception:
        # The copy exists but cannot be heard, so it cannot be
        # judged — the sample is refused and the staged clone and
        # sample are removed, the discard path's own shape.
        try:
            await fish_audio.delete_voice_clone(voice_id)
        except Exception:
            pass
        try:
            await _delete_one_asset(asset_id, user_id)
        except Exception:
            pass
        raise HTTPException(
            status_code=502,
            detail=(
                "Your clone was made, but it could not speak its test "
                "line, so nothing was saved. Try again."
            ),
        )
    return {
        "voice_id": voice_id,
        "asset_id": asset["id"],
        "preview_audio": base64.b64encode(preview_audio).decode("ascii"),
        "preview_media_type": preview_media_type,
    }


@router.post("/app-profiles/{profile_id}/voice/accept")
async def accept_profile_voice(
    profile_id: str,
    payload: VoiceKeepRequest,
    user_id: str = Depends(get_current_user_id),
):
    """Keep a staged voice: the profile takes the clone, and a
    voice that stood before is removed whole in the same action —
    its clone deleted at the service, its sample deleted from the
    library — so replacing a voice never leaves two."""
    profile = await _profile_or_404(profile_id, user_id)
    asset = await _cfg("_fetch_one")(
        "SELECT * FROM assets WHERE id = ? AND brand_profile_id = ? AND user_id = ?",
        (payload.asset_id, profile_id, user_id),
    )
    if not asset or asset.get("kind") != "voice_sample":
        raise HTTPException(status_code=404, detail="Voice sample not found")
    old_voice_id = profile.get("voice_id") or ""
    old_asset_id = profile.get("voice_asset_id") or ""
    await _cfg("_execute")(
        "UPDATE brand_profiles SET voice_id = ?, voice_sampled_at = ?, "
        "voice_asset_id = ? WHERE id = ? AND user_id = ?",
        (payload.voice_id, now_iso(), payload.asset_id, profile_id, user_id),
    )
    if old_voice_id and old_voice_id != payload.voice_id:
        try:
            await fish_audio.delete_voice_clone(old_voice_id)
        except Exception as exc:
            logger.warning(
                "Replaced voice clone delete failed for profile %s (%s)",
                profile_id, type(exc).__name__)
    if old_asset_id and old_asset_id != payload.asset_id:
        # The profile already points at the new sample, so the
        # library delete's own voice hook leaves the new voice
        # standing and only the old sample goes.
        try:
            await _delete_one_asset(old_asset_id, user_id)
        except Exception as exc:
            logger.warning(
                "Replaced voice sample delete failed for profile %s (%s)",
                profile_id, type(exc).__name__)
    profile = await _profile_or_404(profile_id, user_id)
    return _voice_state(profile)


@router.post("/app-profiles/{profile_id}/voice/discard")
async def discard_profile_voice(
    profile_id: str,
    payload: VoiceKeepRequest,
    user_id: str = Depends(get_current_user_id),
):
    """Throw a staged voice away: the clone at the service and the
    sample in the library go together, and a voice already saved
    on the character is untouched. A staged id that names the
    saved voice itself is refused — that voice is removed through
    the delete below, in words."""
    profile = await _profile_or_404(profile_id, user_id)
    if payload.asset_id and payload.asset_id == (profile.get("voice_asset_id") or ""):
        raise HTTPException(
            status_code=409,
            detail="That voice is saved on your character. Delete it from the voice seat instead.",
        )
    if payload.voice_id:
        try:
            await fish_audio.delete_voice_clone(payload.voice_id)
        except Exception as exc:
            logger.warning(
                "Discarded voice clone delete failed for profile %s (%s)",
                profile_id, type(exc).__name__)
    if payload.asset_id:
        try:
            await _delete_one_asset(payload.asset_id, user_id)
        except HTTPException:
            pass
    return _voice_state(profile)


@router.delete("/app-profiles/{profile_id}/voice")
async def delete_profile_voice(
    profile_id: str, user_id: str = Depends(get_current_user_id)
):
    """Remove the character's voice whole: the clone at the
    service, the sample in the library, and the profile's record
    of both, in one action. With a sample standing, the library
    delete carries the whole removal (its voice hook clears the
    profile and deletes the clone); a voice id standing without a
    sample is cleared here directly."""
    profile = await _profile_or_404(profile_id, user_id)
    voice_id = profile.get("voice_id") or ""
    asset_id = profile.get("voice_asset_id") or ""
    if asset_id:
        await _delete_one_asset(asset_id, user_id)
    elif voice_id:
        try:
            await fish_audio.delete_voice_clone(voice_id)
        except Exception as exc:
            logger.warning(
                "Voice clone delete failed for profile %s (%s)",
                profile_id, type(exc).__name__)
        await _cfg("_execute")(
            "UPDATE brand_profiles SET voice_id = NULL, "
            "voice_sampled_at = NULL, voice_asset_id = NULL "
            "WHERE id = ? AND user_id = ?",
            (profile_id, user_id),
        )
    profile = await _profile_or_404(profile_id, user_id)
    return _voice_state(profile)
