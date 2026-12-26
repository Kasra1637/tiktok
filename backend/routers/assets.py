"""Asset library routes for one App Profile: single owner.

Everything the library holds for one app — the founder's photograph, the
video clips and images a founder adds in Demo + CTA (ADR 0274), their
usage history, and the attach/detach wiring onto studio projects — lives
here. Only the photograph attaches: clips and images are stored and
listed, never fed to a project. server.py stays thin composition: it
includes this router and re-exports the helpers its serializers and the
render path still call (`_public_asset`, `_asset_usage_index`,
`_asset_dir`, `_ensure_asset_file`).

Shared stateless deps (auth, models, media_signing, pipeline, storage_service,
template_library) import here directly. The DB helpers and the couple of
server-owned utilities (`_write_durable_upload_cache`, `_record_asset_event`)
are resolved at call time through the composition root, because every test
redirects `server.DB_PATH` and monkeypatches `server.<name>` — a value captured
at configure time would miss both. No import of server here, in either
direction: an unconfigured call fails loudly instead of half-working.
"""

import asyncio
import json
import logging
import re
import shutil
import time
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

import fish_audio
import media_signing
import overlays
import pipeline
import posters
import storage_service
import template_library
from auth import get_current_user_id
from edit_revisions import edit_transaction, read_edit_row, require_edit_revision
from models import (
    AssetUploadCompleteRequest,
    AttachAssetRequest,
    BulkDeleteAssetsRequest,
    UpdateAssetRequest,
    now_iso,
)

logger = logging.getLogger(__name__)

router = APIRouter()

_server = None


def configure_assets(server_module):
    """Give the router its composition root. Called once at include time."""
    global _server
    _server = server_module


def _cfg(name):
    if _server is None:
        raise RuntimeError("assets router used before configure_assets ran")
    return getattr(_server, name)


ASSET_MAX_BYTES = 200 * 1024 * 1024  # 200 MB ceiling
# A file past 8 MB goes up in parts (ADR 0389): the host answers any single
# HTTP/1 request over 32 MiB with a 413 before this app runs, so a long screen
# recording can never arrive in one request. 25 parts of 8 MB reach the ceiling.
ASSET_PART_MAX_BYTES = 8 * 1024 * 1024
ASSET_MAX_PARTS = ASSET_MAX_BYTES // ASSET_PART_MAX_BYTES
ASSET_PART_TTL_SECONDS = 24 * 3600  # abandoned part dirs are swept after a day
# Each accepted kind's media family (ADR 0274): the presenter photo and a
# Demo + CTA image are stills; a Demo + CTA clip is a video. The extension
# allow-list is per family, so a file can never be stored under a kind its
# bytes do not match. The video set is the app's own — the same three the
# Demo + CTA export endpoint accepts.
ASSET_MEDIA_TYPES = {
    "character_reference": "image",
    "screenshot": "image",
    "screen_recording": "video",
    # The character's voice sample (Dec 21 2026): an audio file,
    # filed only through the voice seat (routers.voice_clone) —
    # the generic upload paths refuse the kind, so the sample
    # always arrives with its agreement read first.
    "voice_sample": "audio",
    # The presenter's voice reference (Dec 22 2026): an audio
    # file, filed only through the voice reference seat
    # (routers.voice_reference) — the generic upload paths
    # refuse the kind, so the clip that rides to the video
    # model always arrives through the seat that sends it.
    "voice_reference": "audio",
}
ASSET_ALLOWED_EXT = {
    "image": {".png", ".jpg", ".jpeg", ".webp", ".gif"},
    "video": {".mp4", ".mov", ".webm"},
    # The audio family: the shapes a phone's voice recorder and a
    # browser's microphone actually produce.
    "audio": {".mp3", ".m4a", ".wav", ".webm", ".ogg"},
}
ASSET_AUDIO_ROLES = ("background", "voiceover")
GENERATED_ID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def _public_asset(row: dict) -> dict:
    out = dict(row)
    out["rights_confirmed"] = bool(out.get("rights_confirmed"))
    if out.get("file_path"):
        out["media_url"] = media_signing.build_signed_asset_path(out["id"])
    if out.get("poster_path"):
        out["poster_url"] = media_signing.build_signed_asset_poster_path(out["id"])
    return out


async def _asset_usage_index(profile_id: str, user_id: str) -> dict:
    """
    Map each asset id to the studio projects that reference it.

    Resolved in Python rather than SQL. The attachment list lives in a JSON
    column on studio_projects, so SQLite would need json_each to join against
    it. At this tool's volumes -- a founder's own handful of projects per app --
    one query and a dict build is simpler, and far easier to read than a
    correlated subquery, which matters because "which videos used this asset"
    is the kind of question that gets audited.

    Attachments are snapshots, not foreign keys: detaching an asset leaves the
    history intact, which is the point. A project whose asset file has since
    been deleted still counts as a use.
    """
    index: dict = {}
    if not profile_id:
        return index
    rows = await _cfg("_fetch_all")(
        "SELECT id, hook_line, status, script_version, assets, surface, "
        "backdrop_mode, backdrop_demo_asset_id FROM studio_projects "
        "WHERE brand_profile_id = ? AND user_id = ? ORDER BY created_at DESC",
        (profile_id, user_id),
    )
    for row in rows:
        # The connection's row factory already decodes JSON columns, but a
        # hand-written or older row can still arrive as a string, and junk in
        # the column must not break the listing for every other asset.
        attached = row.get("assets")
        if isinstance(attached, str):
            try:
                attached = json.loads(attached or "[]")
            except ValueError:
                attached = []
        references = dict.fromkeys(
            str(item.get("asset_id") or "").strip()
            for item in (attached if isinstance(attached, list) else []) if isinstance(item, dict)
        )
        if row.get("backdrop_mode") == "demo" and row.get("surface") != "hook_cta":
            references[str(row.get("backdrop_demo_asset_id") or "").strip()] = None
        for asset_id in references:
            if not asset_id:
                continue
            # A project has no name of its own, so the hook line stands in. A
            # draft that has not been planned yet has no hook, and is labelled
            # by its stage instead of pretending to have a title.
            label = (row.get("hook_line") or "").strip()
            if not label:
                label = "Planned project" if row.get("script_version") else "Unplanned draft"
            index.setdefault(asset_id, []).append({
                "studio_project_id": row["id"],
                "name": label,
                "status": row.get("status") or "draft",
            })
    return index


def _attach_usage(asset: dict, index: dict) -> dict:
    """Add usage history to one asset, newest project first."""
    uses = index.get(asset.get("id"), [])
    out = dict(asset)
    out["usage_count"] = len(uses)
    out["used_in"] = uses
    return out


def _asset_dir(profile_id: str) -> Path:
    """Per-App-Profile asset folder, resolved safely from a known UUID."""
    safe = profile_id if GENERATED_ID_RE.match(profile_id or "") else "unscoped"
    target = pipeline.ASSETS_DIR / safe
    target.mkdir(parents=True, exist_ok=True)
    return target


async def _ensure_asset_file(row: dict) -> Path | None:
    """
    The asset's bytes on this disk, restored from R2 when they are gone.

    A Cloud Run container gets a fresh disk on every deploy, so a photograph
    that uploaded fine yesterday can be missing today even though R2 still
    holds it. Everything that needs the file — the preview route, attaching,
    and generation's identity pass — comes through here, so one restore
    covers all three instead of each refusing on a file the cloud can
    produce. Returns None when there is genuinely nothing to serve.
    """
    stored = row.get("file_path") or ""
    if not stored:
        return None
    file_path = Path(stored)
    if file_path.is_file():
        return file_path
    if not storage_service.is_configured():
        return None
    profile_id = str(row.get("brand_profile_id") or "")
    if not GENERATED_ID_RE.match(profile_id):
        return None
    target = _asset_dir(profile_id) / f"{row['id']}{file_path.suffix}"
    try:
        restored = await asyncio.to_thread(
            storage_service.download_asset, row.get("user_id") or "", row["id"], target
        )
    except Exception as error:
        logger.warning("Cloud asset restore failed for %s (%s)", row["id"], type(error).__name__)
        return None
    if not restored or not target.is_file():
        return None
    # Keep the row in step with where the file actually is: attach and
    # generation read `file_path` directly, so a restored copy at a
    # different path would still look missing to them.
    if str(target) != stored:
        await _cfg("_execute")(
            "UPDATE assets SET file_path = ? WHERE id = ?", (str(target), row["id"])
        )
    return target


def _asset_poster_path(row: dict) -> Path:
    """A video asset's poster file: beside the library's own files, named
    from the asset id alone so any seat can find it from the row."""
    return _asset_dir(str(row.get("brand_profile_id") or "")) / f"{row['id']}.poster.jpg"


async def _ensure_asset_poster(row: dict) -> dict:
    """
    The row with its server poster recorded, making it first if it can be.

    A video asset's poster is one JPEG extracted on the server — the
    History generations' answer to the same blank tile. A clip the
    founder's browser will not decode in a picker seat still shows its
    picture, because the picture no longer asks the browser to decode
    anything. The work happens once per asset: a row that already
    records a poster is returned untouched, and the recorded path is
    what the serializer turns into `poster_url`.

    This is the lazy backfill seat as well as the upload path's: clips
    uploaded before posters existed carry media and no poster, so the
    first read that serves one produces and records its poster here.
    Best-effort by contract, like the face count at upload: any failure
    — no file, an undecodable clip, a storage error — returns the row
    exactly as it was, poster-less, and never fails the read or the
    upload that asked.
    """
    if ASSET_MEDIA_TYPES.get(row.get("kind") or "") != "video":
        return row
    if row.get("poster_path") or not row.get("file_path"):
        return row
    try:
        poster = _asset_poster_path(row)
        if not posters.is_usable_poster(poster):
            source = await _ensure_asset_file(row)
            if source is None:
                return row
            # generate_poster runs ffmpeg synchronously under its own
            # process-wide lock; thread it off the event loop like
            # every other encode in this app.
            if not await asyncio.to_thread(posters.generate_poster, source, poster):
                return row
            try:
                await asyncio.to_thread(
                    storage_service.upload_asset_poster,
                    row.get("user_id") or "", row["id"], poster,
                )
            except Exception as exc:
                logger.warning(
                    "Asset poster R2 upload failed for %s (%s)",
                    row["id"], type(exc).__name__)
        await _cfg("_execute")(
            "UPDATE assets SET poster_path = ? WHERE id = ?", (str(poster), row["id"])
        )
        out = dict(row)
        out["poster_path"] = str(poster)
        return out
    except Exception as exc:
        logger.warning(
            "Asset poster skipped for %s (%s)", row.get("id"), type(exc).__name__)
        return row


@router.get("/app-profiles/{profile_id}/assets")
async def list_assets(
    profile_id: str,
    kind: str = "",
    include_archived: bool = False,
    user_id: str = Depends(get_current_user_id),
):
    """Library assets for one App Profile. Always scoped to that profile."""
    profile = await _cfg("_fetch_one")(
        "SELECT id FROM brand_profiles WHERE id = ? AND user_id = ?", (profile_id, user_id)
    )
    if not profile:
        raise HTTPException(status_code=404, detail="App Profile not found")
    clauses = ["brand_profile_id = ?", "user_id = ?"]
    params: list = [profile_id, user_id]
    if not include_archived:
        clauses.append("status = 'active'")
    if kind.strip():
        clauses.append("kind = ?")
        params.append(template_library.normalize_asset_kind(kind))
    rows = await _cfg("_fetch_all")(
        f"SELECT * FROM assets WHERE {' AND '.join(clauses)} ORDER BY created_at DESC LIMIT 300",
        tuple(params),
    )
    # One index for the whole page rather than a lookup per asset.
    index = await _asset_usage_index(profile_id, user_id)
    # A video asset from before posters existed gains its poster on
    # this first read that serves it (see _ensure_asset_poster); a row
    # that already records one costs nothing here.
    assets = []
    for r in rows:
        r = await _ensure_asset_poster(r)
        assets.append(_attach_usage(_public_asset(r), index))
    return {"assets": assets}


@router.get("/assets/{asset_id}/usage")
async def get_asset_usage(asset_id: str, user_id: str = Depends(get_current_user_id)):
    """
    Which projects have used this asset, and which videos came out of them.

    Scoped to the asset's own App Profile, so a user cannot read another
    profile's project names by guessing an asset id.
    """
    asset = await _cfg("_fetch_one")(
        "SELECT * FROM assets WHERE id = ? AND user_id = ?", (asset_id, user_id)
    )
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    asset = await _ensure_asset_poster(asset)

    index = await _asset_usage_index(asset.get("brand_profile_id"), user_id)
    uses = index.get(asset_id, [])
    for use in uses:
        gens = await _cfg("_fetch_all")(
            "SELECT id, status, video_url, r2_url, created_at FROM generations "
            "WHERE studio_project_id = ? AND user_id = ? ORDER BY created_at DESC LIMIT 20",
            (use["studio_project_id"], user_id),
        )
        # Signed for the same reason as everywhere else: this endpoint returns
        # raw generation rows rather than going through _public_generation, and
        # the media route rejects an unsigned one. Both fields, so a consumer
        # that reaches for r2_url (the durable copy) cannot be handed a 404 by
        # a row that was signed on one field only.
        gens = [
            {
                **g,
                "video_url": media_signing.sign_stored_path(g.get("video_url")),
                "r2_url": media_signing.sign_stored_path(g.get("r2_url")),
            }
            for g in gens
        ]
        use["generations"] = gens
    return {
        "asset": _attach_usage(_public_asset(asset), index),
        "usage_count": len(uses),
        "used_in": uses,
    }


async def _require_asset_profile(profile_id: str, user_id: str) -> None:
    profile = await _cfg("_fetch_one")(
        "SELECT id FROM brand_profiles WHERE id = ? AND user_id = ?", (profile_id, user_id)
    )
    if not profile:
        raise HTTPException(status_code=404, detail="App Profile not found")


async def _asset_kind_or_reject(kind: str, profile_id: str, user_id: str, filename: str) -> str:
    asset_kind = template_library.normalize_asset_kind(kind)
    if asset_kind == "voice_reference":
        # A registered kind the generic upload still refuses
        # (Dec 22 2026): the voice reference is the clip a render
        # carries to the video model, and it is given in the
        # character's voice setup, where the seat that sends it
        # stands. Filing one here would put a clip on the
        # character with no seat ever showing it.
        await _cfg("_record_asset_event")(
            "upload_rejected",
            "A voice reference is added from the character's voice setup, not the library upload.",
            user_id,
            brand_profile_id=profile_id, asset_kind=kind,
            filename=filename,
        )
        raise HTTPException(
            status_code=400,
            detail=(
                "A voice reference is added from your character's voice "
                "setup — it cannot be uploaded here."
            ),
        )
    if asset_kind == "voice_sample":
        # A registered kind the generic upload still refuses (Dec 21
        # 2026): a voice sample is a person's own voice, and it may
        # only enter the library through the voice seat, where the
        # agreement is read aloud into the sample itself before any
        # clone is made. Filing one here would skip that step whole.
        await _cfg("_record_asset_event")(
            "upload_rejected",
            "A voice sample is added from the character's voice setup, not the library upload.",
            user_id,
            brand_profile_id=profile_id, asset_kind=kind,
            filename=filename,
        )
        raise HTTPException(
            status_code=400,
            detail=(
                "A voice sample is added from your character's voice "
                "setup, where the agreement is read first — it cannot "
                "be uploaded here."
            ),
        )
    if not asset_kind:
        await _cfg("_record_asset_event")(
            "upload_rejected",
            f"That kind of asset cannot be uploaded (asked for: {kind}).",
            user_id,
            brand_profile_id=profile_id, asset_kind=kind,
            filename=filename,
        )
        raise HTTPException(
            status_code=400,
            detail=(
                "That kind of asset cannot be uploaded. The library holds "
                "a character reference photo, video clips, and images — "
                "logos and audio are not accepted."
            ),
        )
    return asset_kind


async def _asset_extension_or_reject(
    asset_kind: str, filename: str, profile_id: str, user_id: str
) -> str:
    expected_type = ASSET_MEDIA_TYPES.get(asset_kind)
    ext = Path(filename or "").suffix.lower()
    allowed = ASSET_ALLOWED_EXT[expected_type]
    if ext not in allowed:
        await _cfg("_record_asset_event")(
            "upload_rejected",
            f"A {asset_kind.replace('_', ' ')} must be one of: "
            f"{', '.join(sorted(allowed))}",
            user_id, brand_profile_id=profile_id, asset_kind=asset_kind,
            filename=filename,
        )
        raise HTTPException(
            status_code=400,
            detail=f"A {asset_kind.replace('_', ' ')} must be one of: "
                   f"{', '.join(sorted(allowed))}",
        )
    return ext


async def _store_asset_file(
    *,
    profile_id: str,
    asset_kind: str,
    filename: str,
    content_type: str | None,
    asset_id: str,
    target: Path,
    label: str,
    notes: str,
    rights_confirmed: bool,
    user_id: str,
) -> dict:
    """File one uploaded file into the library, from bytes already on disk.

    Both upload paths end here: the single-shot endpoint after writing the
    posted file, and the chunked complete call after joining its parts. The
    probe, the face count, the row, the R2 copy and the warning are therefore
    one implementation.
    """
    # A clip's length is measured, never taken from the caller — the same
    # rule the Demo + CTA export follows — so the library row states how
    # long the clip it holds actually is. Stills have no duration. A
    # voice sample is measured the same way (Dec 21 2026): its row
    # states how long the founder actually spoke.
    duration_seconds = None
    if asset_kind in ("screen_recording", "voice_sample", "voice_reference"):
        try:
            duration_seconds = overlays.probe_duration(target) or None
        except Exception:  # a probe failure must not fail the upload
            duration_seconds = None

    # Pre-flight face count, for the character reference only. The
    # provider's privacy filter fires on photos where no single face
    # anchors the frame, so count locally and warn now rather than at
    # generation time. Never blocks the upload: the detector can be wrong
    # (stylised photo, sunglasses), and a warning the founder can overrule
    # beats a refusal they cannot. A clip or a screenshot is not a face,
    # so the check does not run on them and their rows carry no count.
    face_count = None
    if asset_kind == "character_reference":
        try:
            from face_crop import count_faces_from_path
            face_count = count_faces_from_path(target)
        except Exception as e:  # never fail an upload over detection
            logger.warning(f"Face count skipped for {asset_id} ({e}).")
            face_count = None

    now = now_iso()
    await _cfg("_execute")(
        """INSERT INTO assets
           (id, brand_profile_id, kind, name, label, notes, file_path, content_type,
            duration_seconds, face_count, rights_confirmed, status, created_at, updated_at, user_id)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, ?)""",
        (asset_id, profile_id, asset_kind, (filename or "")[:200],
         (label or "")[:120], (notes or "")[:500], str(target), content_type,
         duration_seconds, face_count, 1 if rights_confirmed else 0, now, now, user_id),
    )
    logger.info(f"Uploaded {asset_kind} asset {asset_id} for profile {profile_id}")
    # Durable copy, best effort: the local file serves this instance, but a
    # Cloud Run deploy throws the disk away, and without this the photograph
    # would be gone from the library — and unusable by attach and generation —
    # the next morning. Failure only logs: the upload itself already succeeded.
    try:
        await asyncio.to_thread(storage_service.upload_asset, user_id, asset_id, target)
    except Exception as exc:
        logger.warning("Asset R2 upload failed for %s (%s)", asset_id, type(exc).__name__)
    # A clip gets its server poster at the same moment it is filed, so
    # the picker never has to ask a browser to decode a frame for its
    # tile. Best-effort inside the helper: a poster that cannot be made
    # leaves the upload exactly as successful, only poster-less.
    if ASSET_MEDIA_TYPES.get(asset_kind) == "video":
        await _ensure_asset_poster({
            "id": asset_id, "brand_profile_id": profile_id, "kind": asset_kind,
            "file_path": str(target), "user_id": user_id,
        })
    created = _public_asset(await _cfg("_fetch_one")("SELECT * FROM assets WHERE id = ?", (asset_id,)))
    if face_count is not None and face_count != 1:
        created["face_warning"] = (
            "No face detected in this photo — the video provider is likely to refuse it. "
            "Use a clear, front-facing shot."
            if face_count == 0 else
            f"{face_count} faces detected — the provider may flag photos with more than "
            "one person. Use a solo shot if generation is refused."
        )
    return created


@router.post("/app-profiles/{profile_id}/assets", status_code=201)
async def upload_asset(
    profile_id: str,
    kind: str = Form(...),
    file: UploadFile = File(...),
    label: str = Form(""),
    notes: str = Form(""),
    rights_confirmed: bool = Form(False),
    user_id: str = Depends(get_current_user_id),
):
    """
    Upload one file into one App Profile's library, in one request.

    Three kinds are accepted (ADR 0274): the character reference — the
    founder's photograph, still the only asset a project can attach — plus
    the two Demo + CTA kinds, screen_recording for a video clip and
    screenshot for an image, so everything a founder adds there is held
    here too. Logos, audio, and every other retired kind stay refused.

    The file extension must match the kind's media family. That check
    exists because a video file declared as a photograph would make the
    identity pass feed the wrong input and produce a silently broken
    submission — and a still declared as a clip would do the same to the
    library's video group.

    One request carries the whole file, so the browser keeps it to files of
    8 MB or less; anything larger arrives through the parts endpoints below
    (ADR 0389). The ceiling and the refusals are the same on both paths.
    """
    await _require_asset_profile(profile_id, user_id)
    asset_kind = await _asset_kind_or_reject(kind, profile_id, user_id, file.filename or "")

    raw = await file.read()
    if not raw:
        await _cfg("_record_asset_event")(
            "upload_rejected", "Uploaded file is empty.", user_id,
            brand_profile_id=profile_id, asset_kind=asset_kind,
            filename=file.filename or "",
        )
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(raw) > ASSET_MAX_BYTES:
        await _cfg("_record_asset_event")(
            "upload_rejected",
            f"Asset is larger than {ASSET_MAX_BYTES // (1024 * 1024)} MB.",
            user_id, brand_profile_id=profile_id, asset_kind=asset_kind,
            filename=file.filename or "",
        )
        raise HTTPException(
            status_code=400,
            detail=f"Asset is larger than {ASSET_MAX_BYTES // (1024 * 1024)} MB.",
        )

    ext = await _asset_extension_or_reject(asset_kind, file.filename or "", profile_id, user_id)

    asset_id = str(uuid.uuid4())
    target = _asset_dir(profile_id) / f"{asset_id}{ext}"
    _cfg("_write_durable_upload_cache")(target, raw)
    return await _store_asset_file(
        profile_id=profile_id, asset_kind=asset_kind, filename=file.filename or "",
        content_type=file.content_type, asset_id=asset_id, target=target,
        label=label, notes=notes, rights_confirmed=rights_confirmed, user_id=user_id,
    )


def _asset_upload_dir(upload_id: str) -> Path:
    """Stage dir for one chunked upload, resolved from a strict UUID."""
    if not GENERATED_ID_RE.match(upload_id or ""):
        raise HTTPException(
            status_code=400,
            detail="That upload id is not valid. Start the upload again for a fresh one.",
        )
    return pipeline.UPLOADS_DIR / "asset-parts" / upload_id


def _claim_asset_upload(upload_dir: Path, user_id: str) -> None:
    """First part stamps the owner; every later part and the complete call must match."""
    owner_file = upload_dir / "owner"
    try:
        owner = owner_file.read_text(encoding="utf-8").strip()
    except OSError:
        owner = ""
    if not owner:
        upload_dir.mkdir(parents=True, exist_ok=True)
        owner_file.write_text(user_id, encoding="utf-8")
        return
    if owner != user_id:
        # 404, not 403: the id is unguessable, so a mismatch means a wrong
        # id rather than a forbidden one, and there is nothing to disclose.
        raise HTTPException(status_code=404, detail="That upload was not found.")


def _sweep_stale_asset_parts() -> None:
    """Best-effort removal of part dirs older than a day."""
    base = pipeline.UPLOADS_DIR / "asset-parts"
    try:
        children = list(base.iterdir())
    except OSError:
        return
    cutoff = time.time() - ASSET_PART_TTL_SECONDS
    for child in children:
        try:
            if child.is_dir() and child.stat().st_mtime < cutoff:
                shutil.rmtree(child, ignore_errors=True)
        except OSError:
            continue


@router.post("/assets/uploads/{upload_id}/parts", status_code=201)
async def upload_asset_part(
    upload_id: str,
    index: int = Form(...),
    total: int = Form(...),
    profile_id: str = Form(...),
    kind: str = Form(...),
    chunk: UploadFile = File(...),
    user_id: str = Depends(get_current_user_id),
):
    """
    Stage one part of a chunked library upload (ADR 0389).

    The browser slices files past 8 MB so no single request trips the host's
    32 MB ceiling; parts arrive in any order and the complete call joins
    them. Every refusal names its remedy, because a part that cannot stage
    must tell the uploader what to re-send.
    """
    upload_dir = _asset_upload_dir(upload_id)
    if not 1 <= total <= ASSET_MAX_PARTS:
        raise HTTPException(
            status_code=400,
            detail=f"Declare between 1 and {ASSET_MAX_PARTS} parts; got {total}.",
        )
    if not 0 <= index < total:
        raise HTTPException(
            status_code=400,
            detail=f"Part {index} is outside the declared 0..{total - 1} range.",
        )
    if total * ASSET_PART_MAX_BYTES > ASSET_MAX_BYTES:
        raise HTTPException(
            status_code=400,
            detail="Those parts would join past the 200 MB upload ceiling. Choose a shorter clip.",
        )
    await _require_asset_profile(profile_id, user_id)
    await _asset_kind_or_reject(kind, profile_id, user_id, f"part-{index}.bin")
    _claim_asset_upload(upload_dir, user_id)
    total_file = upload_dir / "total"
    try:
        declared = int(total_file.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        declared = None
    if declared is None:
        total_file.write_text(str(total), encoding="utf-8")
    elif declared != total:
        raise HTTPException(
            status_code=400,
            detail=f"This upload already declared {declared} parts, not {total}. Start the upload again.",
        )
    # Streamed, not read whole: a hostile part must not park arbitrary bytes
    # in this process RAM on a 512 MB host.
    data = bytearray()
    while True:
        piece = await chunk.read(1024 * 1024)
        if not piece:
            break
        data += piece
        if len(data) > ASSET_PART_MAX_BYTES:
            raise HTTPException(
                status_code=413,
                detail=(
                    f"Part {index} is over 8 MB; keep every part under 8 MB so no single request trips the "
                    "host's 32 MB ceiling."
                ),
            )
    (upload_dir / f"{index:06d}.part").write_bytes(bytes(data))
    _sweep_stale_asset_parts()
    return {"upload_id": upload_id, "index": index, "total": total, "bytes": len(data)}


@router.post("/assets/uploads/{upload_id}/complete", status_code=201)
async def complete_asset_upload(
    upload_id: str,
    payload: AssetUploadCompleteRequest,
    user_id: str = Depends(get_current_user_id),
):
    """
    Join a chunked upload's staged parts and file the asset into the library.

    The join is verified before anything is stored: every declared part must
    be present, in order, under the ceiling. The joined file then takes the
    exact same store path as a single-shot upload.
    """
    upload_dir = _asset_upload_dir(upload_id)
    if not upload_dir.is_dir():
        raise HTTPException(status_code=404, detail="That upload was not found.")
    _claim_asset_upload(upload_dir, user_id)
    try:
        declared = int((upload_dir / "total").read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        declared = None
    if declared != payload.total:
        raise HTTPException(
            status_code=400,
            detail="The part count changed mid-upload. Send every part again under one count.",
        )
    missing = [i for i in range(payload.total) if not (upload_dir / f"{i:06d}.part").is_file()]
    if missing:
        shown = ", ".join(str(i) for i in missing[:5])
        more = "" if len(missing) <= 5 else f" and {len(missing) - 5} more"
        raise HTTPException(
            status_code=409,
            detail=f"Part {shown}{more} of {payload.total} never arrived. Re-send the missing parts, then complete again.",
        )
    size = sum((upload_dir / f"{i:06d}.part").stat().st_size for i in range(payload.total))
    if size > ASSET_MAX_BYTES:
        raise HTTPException(
            status_code=413,
            detail="The joined file is over 200 MB; uploads are capped at 200 MB. Choose a shorter clip.",
        )
    if size == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    await _require_asset_profile(payload.profile_id, user_id)
    asset_kind = await _asset_kind_or_reject(
        payload.kind, payload.profile_id, user_id, payload.filename)
    ext = await _asset_extension_or_reject(
        asset_kind, payload.filename, payload.profile_id, user_id)

    asset_id = str(uuid.uuid4())
    target = _asset_dir(payload.profile_id) / f"{asset_id}{ext}"
    with target.open("wb") as out:
        for i in range(payload.total):
            with (upload_dir / f"{i:06d}.part").open("rb") as part:
                shutil.copyfileobj(part, out, length=1024 * 1024)
    created = await _store_asset_file(
        profile_id=payload.profile_id, asset_kind=asset_kind, filename=payload.filename,
        content_type=payload.content_type or None, asset_id=asset_id, target=target,
        label=payload.label, notes=payload.notes,
        rights_confirmed=payload.rights_confirmed, user_id=user_id,
    )
    shutil.rmtree(upload_dir, ignore_errors=True)
    _sweep_stale_asset_parts()
    return created


@router.patch("/assets/{asset_id}")
async def update_asset(
    asset_id: str, payload: UpdateAssetRequest, user_id: str = Depends(get_current_user_id)
):
    row = await _cfg("_fetch_one")(
        "SELECT * FROM assets WHERE id = ? AND user_id = ?", (asset_id, user_id)
    )
    if not row:
        raise HTTPException(status_code=404, detail="Asset not found")

    updates = payload.model_dump(exclude_unset=True)
    if "kind" in updates:
        # A retired or mistyped kind normalizes to "" and must not be
        # written, or the row would advertise an asset the product does
        # not accept. The three library kinds (ADR 0274) may be written.
        kind = template_library.normalize_asset_kind(updates["kind"])
        if not kind:
            raise HTTPException(
                status_code=400,
                detail="That kind of asset cannot be stored in the library.",
            )
        updates["kind"] = kind
    set_clauses, values = [], []
    for key, value in updates.items():
        if key == "rights_confirmed":
            value = 1 if value else 0
        elif key == "kind":
            value = template_library.normalize_asset_kind(value)
        elif key == "status":
            value = "archived" if str(value or "").lower() == "archived" else "active"
        elif value is not None:
            value = str(value).strip()
        set_clauses.append(f"{key} = ?")
        values.append(value)
    if not set_clauses:
        return _public_asset(row)

    set_clauses.append("updated_at = ?")
    values.append(now_iso())
    values.extend([asset_id, user_id])
    await _cfg("_execute")(
        f"UPDATE assets SET {', '.join(set_clauses)} WHERE id = ? AND user_id = ?",
        tuple(values),
    )
    return _public_asset(await _cfg("_fetch_one")("SELECT * FROM assets WHERE id = ?", (asset_id,)))


async def _delete_one_asset(asset_id: str, user_id: str) -> dict:
    """Single delete's whole behaviour, shared by the bulk endpoint:
    the row goes, the local file goes when it sits inside the assets
    dir, the R2 object goes with it, and a project that referenced the
    asset is not rewritten — the answer reports how many projects still
    reference it. A running render locks the exact backdrop it reserved.
    A missing asset, or one owned by
    someone else, is the same 404 single delete raises."""
    row = await _cfg("_fetch_one")(
        "SELECT * FROM assets WHERE id = ? AND user_id = ?", (asset_id, user_id)
    )
    if not row:
        raise HTTPException(status_code=404, detail="Asset not found")
    # Deleting the file does not rewrite the projects that referenced it, so
    # their usage history survives as a record of what happened. Surfacing the
    # count lets the caller warn instead of silently orphaning them.
    index = await _asset_usage_index(row.get("brand_profile_id"), user_id)
    still_used = index.get(asset_id, [])
    async with _cfg("get_db")() as conn:
        # The guard runs in the same statement as DELETE, so a concurrent
        # generation can either reserve the source or see it disappear.
        deleted = await conn.execute("""DELETE FROM assets WHERE id = ? AND user_id = ?
            AND NOT EXISTS (
                SELECT 1 FROM generations g
                WHERE g.user_id = assets.user_id AND g.brand_profile_id = assets.brand_profile_id
                  AND g.backdrop_mode = 'demo' AND g.backdrop_demo_asset_id = assets.id
                  AND (g.status IN ('submitted', 'generating') OR EXISTS (
                      SELECT 1 FROM jobs j WHERE j.kind = 'persist_generation_clip'
                        AND j.dedupe_key = 'persist:' || g.id AND j.status IN ('pending', 'claimed')))
            )""", (asset_id, user_id))
        if not deleted.rowcount:
            if not await (await conn.execute(
                "SELECT 1 FROM assets WHERE id = ? AND user_id = ?", (asset_id, user_id),
            )).fetchone():
                raise HTTPException(status_code=404, detail="Asset not found")
            raise HTTPException(
                status_code=409,
                detail="This clip is the backdrop for a running render. Wait for the render to finish, then delete it.",
            )
        await conn.commit()
    # The voice sample's delete is the voice's delete (Dec 21 2026):
    # if this asset is the character's standing voice sample, the
    # clone goes with it — the profile's voice fields clear and the
    # clone at the voice service is deleted best-effort — so no seat
    # can be left pointing at a voice whose sample is gone, and no
    # clone outlives the sample it was made from. One delete, the
    # whole voice, whichever seat the founder used.
    if row.get("kind") == "voice_sample":
        profile_row = await _cfg("_fetch_one")(
            "SELECT voice_id, voice_asset_id FROM brand_profiles "
            "WHERE id = ? AND user_id = ?",
            (row.get("brand_profile_id"), user_id),
        )
        if profile_row and profile_row.get("voice_asset_id") == asset_id:
            await _cfg("_execute")(
                "UPDATE brand_profiles SET voice_id = NULL, "
                "voice_sampled_at = NULL, voice_asset_id = NULL "
                "WHERE id = ? AND user_id = ?",
                (row.get("brand_profile_id"), user_id),
            )
            standing_voice_id = profile_row.get("voice_id") or ""
            if standing_voice_id:
                try:
                    await fish_audio.delete_voice_clone(standing_voice_id)
                except Exception as exc:
                    logger.warning(
                        "Voice clone delete failed for profile %s (%s)",
                        row.get("brand_profile_id"), type(exc).__name__)
    # The voice reference's delete is the reference's delete
    # (Dec 22 2026), the sample's shape: if this asset is the
    # character's standing voice reference, the profile's pointer
    # clears with it, so no seat can be left pointing at a clip
    # that is gone and no render can set out to carry it.
    if row.get("kind") == "voice_reference":
        profile_row = await _cfg("_fetch_one")(
            "SELECT voice_reference_asset_id FROM brand_profiles "
            "WHERE id = ? AND user_id = ?",
            (row.get("brand_profile_id"), user_id),
        )
        if profile_row and profile_row.get("voice_reference_asset_id") == asset_id:
            await _cfg("_execute")(
                "UPDATE brand_profiles SET voice_reference_asset_id = NULL, "
                "voice_reference_at = NULL "
                "WHERE id = ? AND user_id = ?",
                (row.get("brand_profile_id"), user_id),
            )
    path = Path(row.get("file_path") or "")
    try:
        if path.is_file() and pipeline.ASSETS_DIR.resolve() in path.resolve().parents:
            path.unlink()
    except OSError as e:
        logger.warning(f"Could not remove asset file {path}: {e}")
    # The durable copy too, or a deleted photograph would outlive its row in
    # R2 with nothing left to delete it.
    try:
        await asyncio.to_thread(storage_service.delete_asset, user_id, asset_id)
    except Exception as e:
        logger.warning(f"Could not remove asset object from R2 for {asset_id}: {e}")
    # The poster goes with its clip, on both disks, for the same reason.
    poster = Path(row.get("poster_path") or "")
    try:
        if row.get("poster_path") and poster.is_file() \
                and pipeline.ASSETS_DIR.resolve() in poster.resolve().parents:
            poster.unlink()
    except OSError as e:
        logger.warning(f"Could not remove asset poster file {poster}: {e}")
    if row.get("poster_path"):
        try:
            await asyncio.to_thread(storage_service.delete_asset_poster, user_id, asset_id)
        except Exception as e:
            logger.warning(f"Could not remove asset poster from R2 for {asset_id}: {e}")
    return {
        "deleted": asset_id,
        "usage_count": len(still_used),
        "note": (
            f"{len(still_used)} project(s) still reference this asset."
            if still_used else None
        ),
    }


@router.delete("/assets/{asset_id}")
async def delete_asset(asset_id: str, user_id: str = Depends(get_current_user_id)):
    return await _delete_one_asset(asset_id, user_id)


@router.post("/assets/bulk-delete")
async def bulk_delete_assets(
    payload: BulkDeleteAssetsRequest, user_id: str = Depends(get_current_user_id)
):
    """
    Delete several of the caller's own assets in one call — the Assets
    page's select mode. Every id runs through single delete's helper,
    so ownership, the in-use rule and file cleanup are identical item
    for item; one bad id fails that item alone, with single delete's
    own reason, and never blocks the rest. An empty selection is
    refused whole, before anything is touched.
    """
    ids = list(dict.fromkeys(
        str(raw).strip() for raw in payload.asset_ids if str(raw or "").strip()
    ))
    if not ids:
        raise HTTPException(
            status_code=400, detail="Select at least one asset to delete."
        )
    deleted: list = []
    failed: list = []
    results: list = []
    for asset_id in ids:
        try:
            outcome = await _delete_one_asset(asset_id, user_id)
        except HTTPException as exc:
            reason = str(exc.detail)
            failed.append({"id": asset_id, "reason": reason})
            results.append({"id": asset_id, "deleted": False, "reason": reason})
        else:
            deleted.append(asset_id)
            results.append({
                "id": asset_id,
                "deleted": True,
                "usage_count": outcome["usage_count"],
                "note": outcome["note"],
            })
    return {"deleted": deleted, "failed": failed, "results": results}


@router.post("/studio/projects/{project_id}/assets", status_code=201)
async def attach_asset_to_project(
    project_id: str, payload: AttachAssetRequest, user_id: str = Depends(get_current_user_id)
):
    """
    Attach the character reference to a project.

    Enforces that the asset belongs to the SAME App Profile as the project.
    This is the cross-app guard: without it, one app's photograph could
    anchor another app's video.
    """
    project = await _cfg("_fetch_one")(
        "SELECT * FROM studio_projects WHERE id = ? AND user_id = ?", (project_id, user_id)
    )
    if not project:
        raise HTTPException(status_code=404, detail="Studio project not found")

    require_edit_revision(project, payload.expected_revision)

    asset = await _cfg("_fetch_one")(
        "SELECT * FROM assets WHERE id = ? AND user_id = ?", (payload.asset_id, user_id)
    )
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    if asset["brand_profile_id"] != project.get("brand_profile_id"):
        raise HTTPException(
            status_code=400,
            detail="That asset belongs to a different app. Assets can only be used in "
                   "their own App Profile's projects.",
        )
    # The disk this container booted with may be younger than the upload, so
    # restore from R2 before refusing — a photo the cloud still holds is not
    # missing, and telling the founder to re-upload it would be wrong.
    if await _ensure_asset_file(asset) is None:
        await _cfg("_record_asset_event")(
            "file_missing", "The asset file is missing on disk.", user_id,
            brand_profile_id=project.get("brand_profile_id"),
            studio_project_id=project_id, asset_id=asset["id"],
            asset_kind=asset.get("kind"),
        )
        raise HTTPException(status_code=409, detail="The asset file is missing on disk.")

    # Face-only product: a retired upload (screenshot, recording, logo,
    # photo, audio) can still sit in the library from before, but it can
    # never join a project again. Refused here, at attach time, rather than
    # failing later inside generation.
    if (asset.get("kind") or "") != "character_reference":
        raise HTTPException(
            status_code=400,
            detail=(
                "Only the character reference can be attached to a project. "
                f"This asset is a {(asset.get('kind') or 'file').replace('_', ' ')} "
                "from before uploads went face-only."
            ),
        )

    current = project.get("assets") or []
    if not isinstance(current, list):
        current = []
    is_audio = asset.get("kind") == "audio"
    audio_role = (payload.audio_role or "background").strip().lower()
    if audio_role not in ASSET_AUDIO_ROLES:
        raise HTTPException(
            status_code=400,
            detail=f"audio_role must be one of: {', '.join(ASSET_AUDIO_ROLES)}.",
        )
    if not is_audio and (payload.audio_role is not None or payload.audio_gain is not None):
        raise HTTPException(
            status_code=400,
            detail="Audio role and gain apply only to audio assets.",
        )
    try:
        audio_gain = float(payload.audio_gain) if payload.audio_gain is not None else None
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="audio_gain must be a number.")
    if audio_gain is not None and not 0.0 <= audio_gain <= 2.0:
        raise HTTPException(status_code=400, detail="audio_gain must be between 0 and 2.")
    entry = {
        "asset_id": asset["id"],
        "kind": asset["kind"],
        "label": asset.get("label") or asset.get("name") or "",
        "file_path": asset["file_path"],
    }
    for key in ("start", "end", "position", "scale"):
        value = getattr(payload, key, None)
        if value is not None:
            entry[key] = value
    if is_audio:
        entry["audio_role"] = audio_role
        entry["audio_gain"] = audio_gain if audio_gain is not None else (
            1.0 if audio_role == "voiceover" else 0.25
        )
    # One presenter photo per project (ADR 0345, Kasra's order): a
    # render takes exactly one face, so a new attach REPLACES the
    # photo on file instead of stacking a second one the founder
    # would later have to debug, and re-attaching the photo already
    # on file is a no-op — never two, never an error.
    current = [
        a for a in current
        if not (
            isinstance(a, dict)
            and (a.get("kind") or "") == "character_reference"
            and a.get("asset_id") != asset["id"]
        )
    ]
    if not any(isinstance(a, dict) and a.get("asset_id") == asset["id"] for a in current):
        current.append(entry)
    return await _save_project_attachments(project, user_id, current, asset_id=asset["id"])


async def _save_project_attachments(project: dict, user_id: str, attachments: list, *, asset_id: str = "") -> dict:
    project_id = project["id"]
    async with edit_transaction(
        _cfg("get_db"), "studio_projects", project_id, user_id, project["edit_revision"]
    ) as conn:
        if asset_id:
            asset = await (await conn.execute(
                "SELECT id FROM assets WHERE id = ? AND user_id = ? AND brand_profile_id = ?",
                (asset_id, user_id, project["brand_profile_id"]),
            )).fetchone()
            if asset is None:
                raise HTTPException(status_code=409, detail="This photo is no longer in the App Profile library.")
        if attachments != (project.get("assets") or []):
            await conn.execute(
                "UPDATE studio_projects SET assets = ?, updated_at = ?, "
                "status = CASE WHEN status = 'ready_for_generation' THEN 'draft' ELSE status END "
                "WHERE id = ? AND user_id = ?",
                (json.dumps(attachments), now_iso(), project_id, user_id),
            )
        saved = await read_edit_row(conn, "studio_projects", project_id, user_id)
    return {**{key: saved[key] for key in ("edit_revision", "status", "updated_at")},
            "assets": saved.get("assets") or []}


@router.delete("/studio/projects/{project_id}/assets/{asset_id}")
async def detach_asset_from_project(
    project_id: str, asset_id: str, user_id: str = Depends(get_current_user_id), expected_revision: int | None = None
):
    project = await _cfg("_fetch_one")(
        "SELECT * FROM studio_projects WHERE id = ? AND user_id = ?", (project_id, user_id)
    )
    if not project:
        raise HTTPException(status_code=404, detail="Studio project not found")
    require_edit_revision(project, expected_revision)
    current = project.get("assets") or []
    if not isinstance(current, list):
        current = []
    remaining = [a for a in current if a.get("asset_id") != asset_id]
    return await _save_project_attachments(project, user_id, remaining)
