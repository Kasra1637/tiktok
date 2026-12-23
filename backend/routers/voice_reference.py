"""The presenter's voice reference, sent direct to the video model.

One founder, one character, one clip (Kasra's order, Dec 22
2026). The seat stands in the character setup beside the cloned
voice, because the reference is a property of the character
exactly the way the photo is: given once, then standing behind
every talking video until it is replaced or removed.

The route is direct, and that is the whole design. The founder
uploads an audio clip of the presenter's voice; the clip is
filed in the library as a `voice_reference` asset; and a talking
render carries the clip itself to the video model, as an audio
entry in the generation request's input_references, through the
OpenRouter key the app already uses. No clone is made, no
second service is involved, and no new key exists. The model's
listing accepts audio among its input modalities (read live,
Dec 22 2026); whether the model speaks in the uploaded voice —
and, on HeyGen, whether the endpoint takes the clip beside the
pinned first frame — is settled by the first live render, not
promised here.

The carriage rules stand in server.resolve_voice_reference:
the clip rides only on a talking render (the silent pick keeps
meaning a silent presenter), and not on a render whose voice
the founder gave to the saved clone — the overlay road owns
that render's voice whole. Deleting the reference — here, or
by deleting its asset in the library (routers.assets carries
the same hook) — clears the character's pointer in the same
action, so no render can set out to carry a clip that is gone.

server.py stays thin composition: it includes this router and
hands it the composition root, and the DB helpers and the
asset filing helpers are resolved at call time through it,
because every test redirects `server.DB_PATH` and monkeypatches
`server.<name>`. No import of server here.
"""

import logging
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

import media_signing
import overlays
from auth import get_current_user_id
from models import now_iso
from routers.assets import ASSET_ALLOWED_EXT, _asset_dir, _delete_one_asset, _store_asset_file

logger = logging.getLogger(__name__)

router = APIRouter()

_server = None


def configure_voice_reference(server_module):
    """Give the router its composition root. Called once at include time."""
    global _server
    _server = server_module


def _cfg(name):
    if _server is None:
        raise RuntimeError("voice reference router used before configure_voice_reference ran")
    return getattr(_server, name)


# The same ceiling the voice sample carries: a reference clip
# is a short piece of speech, and the ceiling exists so a whole
# library cannot arrive through a seat built for one clip.
VOICE_REFERENCE_MAX_BYTES = 50 * 1024 * 1024  # 50 MB ceiling


async def _profile_or_404(profile_id: str, user_id: str) -> dict:
    profile = await _cfg("_fetch_one")(
        "SELECT * FROM brand_profiles WHERE id = ? AND user_id = ?",
        (profile_id, user_id),
    )
    if not profile:
        raise HTTPException(status_code=404, detail="App Profile not found")
    return profile


def _reference_state(profile: dict) -> dict:
    """The seat's whole read: the reference standing on the
    character (or none), with the signed path the seat plays it
    back through."""
    reference = None
    asset_id = (profile or {}).get("voice_reference_asset_id") or ""
    if asset_id:
        reference = {
            "asset_id": asset_id,
            "at": profile.get("voice_reference_at") or "",
            "media_url": media_signing.build_signed_asset_path(asset_id),
        }
    return {"reference": reference}


@router.get("/app-profiles/{profile_id}/voice-reference")
async def get_profile_voice_reference(
    profile_id: str, user_id: str = Depends(get_current_user_id)
):
    profile = await _profile_or_404(profile_id, user_id)
    return _reference_state(profile)


@router.post("/app-profiles/{profile_id}/voice-reference")
async def upload_profile_voice_reference(
    profile_id: str,
    file: UploadFile = File(...),
    user_id: str = Depends(get_current_user_id),
):
    """Take one clip and stand it on the character as the voice
    reference, replacing any clip that stood before — the old
    asset is deleted in the same action, so a character never
    carries two. The upload alone is the save: no clone is made
    from the clip and nothing is staged, because the model, not
    this app, does the speaking."""
    profile = await _profile_or_404(profile_id, user_id)
    ext = Path(file.filename or "").suffix.lower()
    allowed = ASSET_ALLOWED_EXT["audio"]
    if ext not in allowed:
        raise HTTPException(
            status_code=400,
            detail=f"A voice reference must be one of: {', '.join(sorted(allowed))}",
        )
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="The recording is empty.")
    if len(raw) > VOICE_REFERENCE_MAX_BYTES:
        raise HTTPException(
            status_code=400,
            detail=f"A voice reference is larger than {VOICE_REFERENCE_MAX_BYTES // (1024 * 1024)} MB.",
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
            detail="That recording could not be read. Try a different clip.",
        )

    try:
        asset = await _store_asset_file(
            profile_id=profile_id, asset_kind="voice_reference",
            filename=file.filename or f"voice-reference{ext}",
            content_type=file.content_type, asset_id=asset_id, target=target,
            label="Voice reference", notes="", rights_confirmed=False,
            user_id=user_id,
        )
    except Exception:
        target.unlink(missing_ok=True)
        raise HTTPException(
            status_code=502,
            detail="Your voice reference could not be saved. Try again.",
        )
    old_asset_id = profile.get("voice_reference_asset_id") or ""
    await _cfg("_execute")(
        "UPDATE brand_profiles SET voice_reference_asset_id = ?, "
        "voice_reference_at = ? WHERE id = ? AND user_id = ?",
        (asset["id"], now_iso(), profile_id, user_id),
    )
    if old_asset_id and old_asset_id != asset["id"]:
        # The profile already points at the new clip, so the
        # library delete's own reference hook leaves the new
        # reference standing and only the old clip goes.
        try:
            await _delete_one_asset(old_asset_id, user_id)
        except Exception as exc:
            logger.warning(
                "Replaced voice reference delete failed for profile %s (%s)",
                profile_id, type(exc).__name__)
    profile = await _profile_or_404(profile_id, user_id)
    return _reference_state(profile)


@router.delete("/app-profiles/{profile_id}/voice-reference")
async def delete_profile_voice_reference(
    profile_id: str, user_id: str = Depends(get_current_user_id)
):
    """Remove the character's voice reference whole: the clip
    in the library and the profile's pointer to it, in one
    action. With the asset standing, the library delete carries
    the whole removal (its reference hook clears the profile);
    a pointer standing without its asset is cleared here
    directly."""
    profile = await _profile_or_404(profile_id, user_id)
    asset_id = profile.get("voice_reference_asset_id") or ""
    if asset_id:
        asset = await _cfg("_fetch_one")(
            "SELECT * FROM assets WHERE id = ? AND brand_profile_id = ? AND user_id = ?",
            (asset_id, profile_id, user_id),
        )
        if asset:
            await _delete_one_asset(asset_id, user_id)
        else:
            await _cfg("_execute")(
                "UPDATE brand_profiles SET voice_reference_asset_id = NULL, "
                "voice_reference_at = NULL "
                "WHERE id = ? AND user_id = ?",
                (profile_id, user_id),
            )
    profile = await _profile_or_404(profile_id, user_id)
    return _reference_state(profile)
