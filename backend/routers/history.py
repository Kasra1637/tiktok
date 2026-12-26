"""Generation history: list, detail, poll, retry, archive, and delete.

One router owns the `/generations` and `/history/generations` endpoints that
read or update a render after it has been submitted: both history listings,
detail, provider polling, the durable-save retry, the failed-render retry,
the TikTok link and view-count fields, archive, and delete. Routes are moved
verbatim from `server.py`; the wrapper is an `APIRouter` included under the
existing `/api` prefix.

The render lifecycle they drive stays in the composition root:
`_submit_generation` is still the sole submit path, and
`_persist_generation_clip` still owns download/trim/upload. This module
resolves those helpers, the DB helpers, and the row serializers through
`_cfg` over the `_server` back-reference, so the tests that patch
`server.<name>` keep intercepting at call time (same mechanism as
`db._server`/`db._cfg`). No import of server here, in either direction: an
unconfigured call fails loudly instead of half-working. `server.py`
re-exports the handlers and `_run_storage_repair` for existing callers.
"""

import asyncio
import json
import logging
import uuid
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request

import ai_service
import feedback as feedback_mod
import generation_planning
import media_signing
import overlays
import pipeline
import posters
import storage_service
import video_providers
from auth import get_current_user_id
from models import (
    BackdropAdjustPreviewRequest, BulkDeleteGenerationsRequest,
    PerformanceSnapshotRequest,
    TikTokLinkRequest, TikTokViewsRequest, VideoVerdictRequest, now_iso,
)

logger = logging.getLogger(__name__)

router = APIRouter()

_server = None


def _cfg(name, default=None):
    """Read a live binding from the composition root.

    Call sites resolve through this so test monkeypatching of
    `server.<name>` is seen at call time, never a stale import-time binding.
    """
    if _server is None:
        raise RuntimeError("history router used before configure_history ran")
    return getattr(_server, name, default)


def configure_history(server):
    """Inject the composition root. Called once at include time."""
    global _server
    _server = server


def _fetch_one(*a, **k):
    return _cfg("_fetch_one")(*a, **k)


def _fetch_all(*a, **k):
    return _cfg("_fetch_all")(*a, **k)


def _execute(*a, **k):
    return _cfg("_execute")(*a, **k)


def _log_model_call(*a, **k):
    return _cfg("_log_model_call")(*a, **k)


def _public_generation(*a, **k):
    return _cfg("_public_generation")(*a, **k)


def _public_generation_detail(*a, **k):
    return _cfg("_public_generation_detail")(*a, **k)


def _with_verdicts(*a, **k):
    return _cfg("_with_verdicts")(*a, **k)


def _persist_generation_clip(*a, **k):
    return _cfg("_persist_generation_clip")(*a, **k)


def _persist_via_queue(*a, **k):
    return _cfg("_persist_via_queue")(*a, **k)


def _persist_in_flight(*a, **k):
    return _cfg("_persist_in_flight")(*a, **k)


def _backdrop_adjust_via_queue(*a, **k):
    return _cfg("_backdrop_adjust_via_queue")(*a, **k)


def _resume_backdrop_adjust_job(*a, **k):
    return _cfg("_resume_backdrop_adjust_job")(*a, **k)


def _latest_backdrop_adjust_job(*a, **k):
    return _cfg("_latest_backdrop_adjust_job")(*a, **k)


def _backdrop_adjust_info(*a, **k):
    return _cfg("_backdrop_adjust_info")(*a, **k)


def _backdrop_presenter_available(*a, **k):
    return _cfg("_backdrop_presenter_available")(*a, **k)


def _backdrop_candidate_available(*a, **k):
    return _cfg("_backdrop_candidate_available")(*a, **k)


def _delete_backdrop_candidate(*a, **k):
    return _cfg("_delete_backdrop_candidate")(*a, **k)


def _promote_backdrop_candidate(*a, **k):
    return _cfg("_promote_backdrop_candidate")(*a, **k)


def _composite_backdrop_to_candidate(*a, **k):
    return _cfg("_composite_backdrop_to_candidate")(*a, **k)


def _live_persist_generation_ids(*a, **k):
    return _cfg("_live_persist_generation_ids")(*a, **k)


def _stamp_persist_progress(*a, **k):
    return _cfg("_stamp_persist_progress")(*a, **k)


def _live_persist_progress(*a, **k):
    return _cfg("_live_persist_progress")(*a, **k)


def _apply_persist_outcome(*a, **k):
    return _cfg("_apply_persist_outcome")(*a, **k)


def _recovery_sources(*a, **k):
    return _cfg("_recovery_sources")(*a, **k)


def _schedule_post_kit(*a, **k):
    return _cfg("_schedule_post_kit")(*a, **k)


def _schedule_poster(*a, **k):
    return _cfg("_schedule_poster")(*a, **k)


def _playback_url(*a, **k):
    return _cfg("_playback_url")(*a, **k)


def _poster_url(*a, **k):
    return _cfg("_poster_url")(*a, **k)


def _parse_post_kit(*a, **k):
    return _cfg("_parse_post_kit")(*a, **k)


def _parse_story_kit(value):
    """The frozen story kit for a generation, or None when never written.

    The read half of the retired Stories feature (ADR 0243): no surface
    writes a story kit anymore, but a legacy story render's saved kit
    stays readable here — History shows it read-only beside the render.
    The parser moved from the deleted stories router to this, its last
    reader's, home; `server` re-exports it for the generation serializer.
    """
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip():
        try:
            parsed = json.loads(value)
        except (json.JSONDecodeError, TypeError, ValueError):
            return None
        return parsed if isinstance(parsed, dict) else None
    return None


def _require_renderable_project(*a, **k):
    return _cfg("_require_renderable_project")(*a, **k)


def _assert_within_single_pass_cap(*a, **k):
    return _cfg("_assert_within_single_pass_cap")(*a, **k)


def _submit_generation(*a, **k):
    return _cfg("_submit_generation")(*a, **k)


def _request_id(*a, **k):
    return _cfg("_request_id")(*a, **k)


def _with_request_id(*a, **k):
    return _cfg("_with_request_id")(*a, **k)


def poll_video_job(*a, **k):
    return _cfg("poll_video_job")(*a, **k)


@router.get("/generations")
async def list_generations(
    studio_project_id: str = "",
    brand_profile_id: str = "",
    status: str = "",
    exclude_segment_role: str = "",
    limit: int = 50,
    user_id: str = Depends(get_current_user_id),
):
    """Generation history, newest first.

    `exclude_segment_role` lets a reader that means "the render" skip rows of
    another role: the panels and the finishing step ask for the provider render
    and never the Demo + CTA export filed beside it (ADR 0388). A row with no
    role recorded is never excluded.
    """
    clauses = ["user_id = ?"]
    params: list = [user_id]
    if studio_project_id.strip():
        clauses.append("studio_project_id = ?")
        params.append(studio_project_id.strip())
    if brand_profile_id.strip():
        clauses.append("brand_profile_id = ?")
        params.append(brand_profile_id.strip())
    if status.strip():
        clauses.append("status = ?")
        params.append(status.strip().lower())
    role = exclude_segment_role.strip().lower()
    if role:
        clauses.append("COALESCE(segment_role, '') != ?")
        params.append(role)
    rows = await _fetch_all(
        f"""SELECT * FROM generations WHERE {' AND '.join(clauses)}
            ORDER BY created_at DESC LIMIT ?""",
        tuple(params) + (max(1, min(int(limit or 50), 200)),),
    )
    # One set query marks every row whose durable save is live, so the
    # panel's list read can show the saving stage without a query per
    # row (ADR 0170).
    live_persists = await _live_persist_generation_ids()
    # The same batch carries each live save's progress stamps, so the
    # panel's first read already anchors its saving clock on the
    # save's real state rather than the row's age.
    live_progress = await _live_persist_progress()
    for r in rows:
        r["persist_in_flight"] = r.get("id") in live_persists
        progress = live_progress.get(r.get("id")) or (None, None)
        r["persist_progress_at"] = progress[0]
        r["persist_phase"] = progress[1]
    out = [_public_generation(r) for r in rows]
    await _with_verdicts(out, user_id)
    return {"generations": out}


@router.get("/generations/{generation_id}")
async def get_generation(generation_id: str, user_id: str = Depends(get_current_user_id)):
    # `demo_brief` rides along from the project. It is the plan's note telling
    # the founder what to record for their own demo, and the Demo + CTA editor —
    # the one screen where that footage is actually added — opens through this
    # endpoint. Without it here the founder had to leave the editor and reopen
    # Review to remember what they were told to show. The LEFT JOIN keeps the
    # standalone case working: a row with no project (an export filed with no
    # Hook + Story behind it, or a project deleted since) simply carries None,
    # and the editor renders no note rather than an empty one.
    # The project's stored cover text rides the same join (Kasra's order,
    # Dec 5 2026): the editor's Export Ready cover line falls back to the
    # plan's cover when the export's kit carries none, and that fallback
    # must not depend on the editor's second, heavier project read
    # landing — this read is already in hand before the editor opens.
    # It is the one joined project word the serializer keeps, beside
    # demo_brief: _public_generation pops the rest.
    row = await _fetch_one(
        """SELECT g.*, p.demo_brief, p.cover_text, p.hook_line, p.script, p.hook_seconds,
                  p.duration_seconds, b.brand_name
             FROM generations g
             LEFT JOIN studio_projects p ON p.id = g.studio_project_id AND p.user_id = g.user_id
             LEFT JOIN brand_profiles b ON b.id = g.brand_profile_id AND b.user_id = g.user_id
            WHERE g.id = ? AND g.user_id = ?""",
        (generation_id, user_id),
    )
    if not row:
        raise HTTPException(status_code=404, detail="Generation not found")
    await _stamp_backdrop_adjust(row, user_id)
    detail = _public_generation_detail(row)
    # The serializer pops the row's frozen record (migration step 26);
    # the joined demo_brief above is the project's current note — the
    # one payload field the editor takes from this read — so it is
    # restored explicitly. (The join lists the project's column after
    # g.*, so the value here is the project's, exactly as before.)
    detail["demo_brief"] = row.get("demo_brief")
    detail["performance_snapshot"] = await _latest_performance_snapshot(generation_id)
    verdicts = await _video_verdicts([generation_id], user_id)
    detail["video_verdict"] = (verdicts.get(generation_id) or {}).get("verdict")
    return await _with_verdicts(detail, user_id)


async def _stamp_backdrop_adjust(row, user_id):
    """Ride the adjust step's facts on a generation read (the info
    helper does I/O — an R2 head check — so it stamps detail and
    poll reads only, never the list serializer)."""
    if row:
        row.update(await _backdrop_adjust_info(row, user_id))
    return row


def _job_json(value):
    """A jobs-table JSON column as data, whether the row reader
    already parsed it or left it as text."""
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip():
        try:
            parsed = json.loads(value)
        except (TypeError, ValueError):
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


async def _backdrop_adjust_payload(row, user_id):
    """The adjust step's whole state for one generation: the stored
    (locked-in) settings — start, end and layout — the demo's own
    facts, the retained presenter's signed seat and window for the
    panel's live preview, and the standing preview candidate's
    state — none, working, ready or failed — with the candidate's
    own settings when one stands, so the page can tell a current
    preview from a stale one."""
    info = await _backdrop_adjust_info(row, user_id)
    stored_offset = row.get("backdrop_demo_offset_seconds")
    stored_end = row.get("backdrop_demo_end_seconds")
    payload = {
        "generation_id": row.get("id"),
        "adjustable": bool(info["backdrop_adjustable"]),
        "offset_seconds": (
            float(stored_offset) if stored_offset is not None else 0),
        "end_seconds": (
            float(stored_end) if stored_end is not None else None),
        "layout": overlays.normalize_backdrop_layout(
            row.get("backdrop_demo_layout")),
        "demo_duration_seconds": info["backdrop_demo_duration_seconds"],
        "demo_url": info["backdrop_demo_url"],
        "presenter_url": info["backdrop_presenter_url"],
        "presenter_start_seconds": info["backdrop_presenter_start_seconds"],
        "presenter_limit_seconds": info["backdrop_presenter_limit_seconds"],
        "delivered_duration_seconds": int(row.get("duration") or 0),
        "candidate": {
            "state": "none", "url": None,
            "offset_seconds": None, "end_seconds": None,
            "layout": None, "error": None,
        },
    }
    job = await _latest_backdrop_adjust_job(row.get("id"))
    if job:
        candidate = payload["candidate"]
        status = job.get("status")
        if status in ("pending", "claimed"):
            candidate["state"] = "working"
        elif status == "completed":
            if await _backdrop_candidate_available(user_id, row.get("id")):
                result = _job_json(job.get("result"))
                candidate["state"] = "ready"
                candidate["url"] = media_signing.build_signed_candidate_path(
                    f"{row.get('id')}.backdrop-candidate.mp4")
                result_offset = result.get("offset_seconds")
                candidate["offset_seconds"] = (
                    float(result_offset) if result_offset is not None else 0)
                result_end = result.get("end_seconds")
                candidate["end_seconds"] = (
                    float(result_end) if result_end is not None else None)
                candidate["layout"] = overlays.normalize_backdrop_layout(
                    result.get("layout"))
        elif status == "failed":
            candidate["state"] = "failed"
            candidate["error"] = (
                job.get("last_error")
                or "The preview could not be made. Try it again.")
    return payload


async def _require_backdrop_row(generation_id, user_id):
    """The row an adjust action may touch: the founder's own,
    finished, and a demo-backdrop render — each refusal named."""
    row = await _fetch_one(
        "SELECT * FROM generations WHERE id = ? AND user_id = ?",
        (generation_id, user_id),
    )
    if not row:
        raise HTTPException(status_code=404, detail="Generation not found")
    if (row.get("backdrop_mode") or "") != "demo":
        raise HTTPException(
            status_code=409,
            detail=_cfg("_BACKDROP_ADJUST_NOT_BACKDROP_ERROR"))
    if row.get("status") != "completed":
        raise HTTPException(
            status_code=409,
            detail=_cfg("_BACKDROP_ADJUST_NOT_FINISHED_ERROR"))
    return row


@router.get("/generations/{generation_id}/backdrop-adjust")
async def get_backdrop_adjust(
    generation_id: str, user_id: str = Depends(get_current_user_id),
    background_tasks: BackgroundTasks = None,
):
    """The adjust step's state for one generation. A pending
    preview whose runner died is re-kicked here — the poll path's
    reconciliation habit — so a founder watching the step is never
    stranded by a restart."""
    row = await _fetch_one(
        "SELECT * FROM generations WHERE id = ? AND user_id = ?",
        (generation_id, user_id),
    )
    if not row:
        raise HTTPException(status_code=404, detail="Generation not found")
    job = await _latest_backdrop_adjust_job(generation_id)
    if job and job.get("status") == "pending":
        try:
            await _resume_backdrop_adjust_job(job["id"], background_tasks)
        except Exception:
            pass  # the job row carries the state; the payload reports it
    return await _backdrop_adjust_payload(row, user_id)


@router.post("/generations/{generation_id}/backdrop-adjust/preview")
async def preview_backdrop_adjust(
    generation_id: str, payload: BackdropAdjustPreviewRequest,
    user_id: str = Depends(get_current_user_id),
    background_tasks: BackgroundTasks = None,
):
    """Ask for a preview: the retained character clip composited
    over the demo with the candidate settings, into the candidate
    seat. The standing video is never touched. Runs through the
    durable job queue, detached when the request carries a carrier.
    """
    row = await _require_backdrop_row(generation_id, user_id)
    if not await _backdrop_presenter_available(user_id, generation_id):
        raise HTTPException(
            status_code=409,
            detail=_cfg("_BACKDROP_ADJUST_NOT_KEPT_ERROR"))
    layout = overlays.normalize_backdrop_layout(
        payload.layout.model_dump() if payload.layout is not None else None)
    try:
        offset = float(payload.offset_seconds or 0)
    except (TypeError, ValueError):
        offset = 0.0
    offset = min(3600.0, max(0.0, offset))
    end = payload.end_seconds
    if end is not None:
        try:
            end = float(end)
        except (TypeError, ValueError):
            end = None
        if end is not None:
            end = min(3600.0, max(0.0, end))
    # A fresh ask supersedes any standing candidate: it was made
    # with settings the founder has already moved away from.
    await _delete_backdrop_candidate(user_id, generation_id)
    try:
        await _backdrop_adjust_via_queue(
            generation_id, user_id, offset, layout, background_tasks, end)
    except Exception:
        pass  # an inline refusal rides the job row; the payload reports it
    fresh = await _fetch_one(
        "SELECT * FROM generations WHERE id = ?", (generation_id,))
    return await _backdrop_adjust_payload(fresh or row, user_id)


@router.post("/generations/{generation_id}/backdrop-adjust/lock-in")
async def lock_in_backdrop_adjust(
    generation_id: str, payload: BackdropAdjustPreviewRequest,
    user_id: str = Depends(get_current_user_id),
    background_tasks: BackgroundTasks = None,
):
    """Lock the panel's current look in (Dec 7 2026): the panel
    previews live, so no candidate stands behind this call — the
    lock-in performs the ONE composite itself, from the settings
    it is handed, through the same seat the preview job uses,
    promotes the result exactly as a preview candidate was
    promoted, and records the settings the completed composite
    reports (its end normalized against the demo's own length),
    never the client's raw ask. The promotion moves bytes
    between the app's own storage seats only; the character
    render is never re-made and no second composite runs."""
    row = await _require_backdrop_row(generation_id, user_id)
    if not await _backdrop_presenter_available(user_id, generation_id):
        raise HTTPException(
            status_code=409,
            detail=_cfg("_BACKDROP_ADJUST_NOT_KEPT_ERROR"))
    # The layout rides raw (not pre-normalized): a full-frame
    # layout dict must reach the composite as an explicit
    # override, or it would fall back to the stored layout.
    layout = (
        payload.layout.model_dump() if payload.layout is not None else None)
    try:
        offset = float(payload.offset_seconds or 0)
    except (TypeError, ValueError):
        offset = 0.0
    offset = min(3600.0, max(0.0, offset))
    end = payload.end_seconds
    if end is not None:
        try:
            end = float(end)
        except (TypeError, ValueError):
            end = None
        if end is not None:
            end = min(3600.0, max(0.0, end))
    # A standing candidate was made with settings the founder has
    # already moved away from; the lock-in's composite replaces it.
    await _delete_backdrop_candidate(user_id, generation_id)
    try:
        settings = await _composite_backdrop_to_candidate(
            row, user_id, offset, end, layout)
    except RuntimeError as refusal:
        raise HTTPException(status_code=409, detail=str(refusal))
    promoted = await _promote_backdrop_candidate(user_id, generation_id)
    if not promoted:
        raise HTTPException(
            status_code=409,
            detail=_cfg("_BACKDROP_ADJUST_LOCK_IN_ERROR"))
    offset = settings.get("offset_seconds")
    end = settings.get("end_seconds")
    layout = overlays.normalize_backdrop_layout(settings.get("layout"))
    await _execute(
        "UPDATE generations SET backdrop_demo_offset_seconds = ?, "
        "backdrop_demo_end_seconds = ?, backdrop_demo_layout = ?, "
        "updated_at = ? WHERE id = ?",
        (
            float(offset) if offset else None,
            float(end) if end is not None else None,
            json.dumps(layout) if layout is not None else None,
            now_iso(), generation_id,
        ),
    )
    await _schedule_poster(background_tasks, generation_id, user_id)
    fresh = await _fetch_one(
        "SELECT * FROM generations WHERE id = ?", (generation_id,))
    return await _backdrop_adjust_payload(fresh or row, user_id)


@router.post("/generations/{generation_id}/backdrop-adjust/reset")
async def reset_backdrop_adjust(
    generation_id: str, user_id: str = Depends(get_current_user_id),
):
    """Put the stored settings back to untouched: the demo from its
    start, to its end, filling the frame. The standing video is NOT
    re-made — it keeps its last locked-in look until the founder
    locks in again, which the page says in plain words."""
    row = await _require_backdrop_row(generation_id, user_id)
    await _execute(
        "UPDATE generations SET backdrop_demo_offset_seconds = NULL, "
        "backdrop_demo_end_seconds = NULL, backdrop_demo_layout = NULL, "
        "updated_at = ? WHERE id = ?",
        (now_iso(), generation_id),
    )
    await _delete_backdrop_candidate(user_id, generation_id)
    fresh = await _fetch_one(
        "SELECT * FROM generations WHERE id = ?", (generation_id,))
    return await _backdrop_adjust_payload(fresh or row, user_id)


@router.post("/generations/{generation_id}/backdrop-adjust/discard")
async def discard_backdrop_adjust(
    generation_id: str, user_id: str = Depends(get_current_user_id),
):
    """Drop the standing preview candidate; the saved video stands
    exactly as it was."""
    row = await _fetch_one(
        "SELECT * FROM generations WHERE id = ? AND user_id = ?",
        (generation_id, user_id),
    )
    if not row:
        raise HTTPException(status_code=404, detail="Generation not found")
    await _delete_backdrop_candidate(user_id, generation_id)
    return await _backdrop_adjust_payload(row, user_id)


@router.post("/generations/{generation_id}/poll")
async def poll_generation(
    generation_id: str,
    user_id: str = Depends(get_current_user_id),
    background_tasks: BackgroundTasks = None,
    request: Request = None,
):
    """
    Refresh a generation's status and resolve a finished clip to a URL.

    Poll is the only place a completed clip is resolved to a URL and handed to
    persistent storage, so a completed generation always has a durable copy
    even if the provider's links later expire.
    """
    rid = (request.state.request_id if request is not None and getattr(request, "state", None) else "") or _request_id()
    logger.info("poll_generation id=%s user=%s request_id=%s", generation_id, user_id, rid)
    row = await _fetch_one(
        "SELECT * FROM generations WHERE id = ? AND user_id = ?", (generation_id, user_id)
    )
    if not row:
        raise HTTPException(status_code=404, detail="Generation not found")
    if row.get("status") in ("completed", "archived"):
        await _stamp_backdrop_adjust(row, user_id)
        return await _with_verdicts(_public_generation_detail(row), user_id)

    if row.get("status") == generation_planning.SUBMISSION_UNKNOWN or (
        row.get("status") == "submitted" and row.get("created_at") and not row.get("openrouter_job_id")
    ):
        return await _with_verdicts(_public_generation_detail(row), user_id)

    job_id = row.get("openrouter_job_id")
    if not job_id:
        raise HTTPException(
            status_code=409,
            detail="This generation was never submitted to the provider.",
        )

    try:
        response = await _log_model_call(
            "video_poll", "video", row.get("model") or "",
            lambda: poll_video_job(job_id),
            user_id,
            brand_profile_id=row.get("brand_profile_id"),
            studio_project_id=row.get("studio_project_id"),
            generation_id=generation_id,
            template_id=row.get("template_id"),
        )
    except Exception as e:
        message = str(e)
        if generation_planning.is_rate_limit_error(message):
            # Throttled status check, not a broken render — words owned by
            # planning; the row is untouched and the panel keeps waiting.
            raise HTTPException(
                status_code=429,
                detail=generation_planning.RATE_LIMIT_POLL_DETAIL,
            )
        await _execute(
            "UPDATE generations SET error = ?, retryable = ?, updated_at = ? WHERE id = ?",
            (message[:2000], 1 if generation_planning.is_recoverable_error(message) else 0,
             now_iso(), generation_id),
        )
        raise HTTPException(status_code=502, detail=f"Could not check generation status: {message[:800]}")

    status = str(response.get("status") or "").lower()
    urls = response.get("unsigned_urls") or response.get("urls") or []
    video_url = urls[0] if isinstance(urls, list) and urls else response.get("video_url") or ""
    if not video_url:
        # A completed job can arrive with no URL list at all. The content
        # endpoint is derivable from the job id we already hold, and it is what
        # those URLs point at anyway, so use it rather than completing the row
        # with nothing playable and an empty video_url.
        video_url = ai_service.video_content_url(job_id)
        if video_url:
            logger.info(
                f"Generation {generation_id}: poll returned no URL for job {job_id}; "
                f"using the provider content endpoint instead."
            )
    now = now_iso()
    # The persist queue call below reports a stalled-save recovery
    # here, so the answer can carry it (see the returns below).
    persist_events: dict = {}

    if status in ("completed", "succeeded", "success") and video_url:
        delivered_seconds = int(row.get("duration") or 0)
        # The durable save is owed work, so it goes through the job queue
        # (ADR 0120): _persist_via_queue records the persist as a job before
        # attempting it, claims it, runs _persist_generation_clip — the one
        # pipeline retry_generation_storage also runs (download, trim,
        # rescale, upload, local fallback, so the two can never drift) —
        # and applies the outcome. If the container dies anywhere in there,
        # the job is still in the table for the next process's sweep to
        # drain, instead of the save being owed by nobody.
        #
        # The claimed job runs INSIDE this request (ADR 0395,
        # superseding ADR 0138's detach). The detach was built for the
        # failure ADR 0138 records — the inline poll aborted at the
        # client's 120s timeout and stranded the job — but on the
        # deployed service it starved the save it meant to protect:
        # the service bills by the request, so a container gets
        # meaningful CPU only while a request is in flight, and the
        # detached save — minutes of encode work — advanced only in
        # bursts between the panel's 6-second polls. A plain save
        # took ten minutes and more to land, then completed whole;
        # the Dec 5 2026 17m46s save was the same shape, and ADR
        # 0138's own record shows only unattached runs ever landed
        # completions under the old inline design's failure mode.
        # In-request, the save runs at full pace and this poll's
        # answer is the completed row. The two failure shapes the
        # detach guarded against are closed at their own seats: the
        # client's poll timeout now sits past the server's execution
        # bound (lib/api.js), so no healthy save is aborted; and the
        # queue path shields the execution, so a client that goes
        # away anyway cannot take the save down with it — the save
        # finishes in this process and applies its own outcome, and
        # a later poll reconciles from the job's record (ADR 0179)
        # if even that is lost.
        #
        # The pipeline resolves error precedence for us: a real problem
        # outranks a trim note, so "the upload fell back to local storage"
        # is never overwritten by "Cut down to 5s", and a clean run reports
        # neither.
        try:
            outcome = await _persist_via_queue(
                generation_id, user_id, video_url, background_tasks,
                delivered_seconds=delivered_seconds,
                events=persist_events,
            )
        except Exception as e:
            # Recording or claiming the job failed before any save ran,
            # or the save itself raised while this request lived; the
            # row still completes with the error named, exactly as it
            # did when the persist ran inline here. (A failure inside a
            # save whose caller had already gone away is applied by
            # the execution itself, the same way.)
            storage_error = str(e)[:500]
            logger.warning(f"Generation {generation_id}: storage step failed: {e}")
            await _apply_persist_outcome(
                generation_id, user_id, video_url,
                None, storage_error, delivered_seconds, background_tasks,
            )
        else:
            if outcome is None:
                # The persist is not this request's to finish: another
                # worker holds the job (the startup sweep draining in this
                # same process), or this request was cancelled out from
                # under a save that runs on without it. Either way the
                # outcome is applied when the save finishes; answer with
                # the row's current state (still generating) and let the
                # panel keep polling, the same contract as a throttled
                # status check.
                row["persist_in_flight"] = await _persist_in_flight(generation_id)
                # The save's real state rides this answer (Dec 6
                # 2026): its progress stamps, so the panel's clock
                # reads the job — and, when this very poll recovered
                # a stalled save, the restart flag, so the founder's
                # check-again tap visibly did something.
                row["persist_restarted"] = bool(
                    persist_events.get("persist_restarted"))
                await _stamp_persist_progress(row)
                await _stamp_backdrop_adjust(row, user_id)
                return await _with_verdicts(_public_generation_detail(row), user_id)
    elif status in ("failed", "error", "cancelled", "canceled", "expired"):
        # "expired" is terminal but arrived here as infinite "generating":
        # OpenRouter lists it in the status enum, yet it matched none of the
        # failure branches, so the row polled forever with no banner. Name it
        # plainly: the provider discarded the job, its clip is not
        # recoverable, and retrying renders it anew (a fresh render, not a
        # repair — recovery of this clip is no longer possible).
        if status == "expired":
            message = (
                "The provider discarded this render job before it could be "
                "saved (expired). Its clip is no longer recoverable; retrying "
                "renders it anew."
            )
            retryable = 1
        else:
            message = str(response.get("error") or response.get("message") or "Generation failed.")
            retryable = 1 if generation_planning.is_recoverable_error(message) else 0
        await _execute(
            "UPDATE generations SET status = 'failed', error = ?, retryable = ?, completed_at = ?, "
            "updated_at = ? WHERE id = ?",
            (message[:1000], retryable,
             now_iso(), now_iso(), generation_id),
        )
    else:
        await _execute(
            "UPDATE generations SET status = 'generating', updated_at = ? WHERE id = ?",
            (now, generation_id),
        )

    final_row = await _fetch_one(
        "SELECT * FROM generations WHERE id = ?", (generation_id,)
    )
    if final_row is not None:
        # The provider may still be rendering, or the detached save may
        # now be the phase in flight; the jobs table knows (ADR 0170).
        final_row["persist_in_flight"] = await _persist_in_flight(generation_id)
        if persist_events.get("persist_restarted"):
            final_row["persist_restarted"] = True
        await _stamp_persist_progress(final_row)
        await _stamp_backdrop_adjust(final_row, user_id)
    return await _with_verdicts(_public_generation_detail(final_row), user_id)


@router.post("/generations/{generation_id}/storage/retry")
async def retry_generation_storage(
    generation_id: str,
    user_id: str = Depends(get_current_user_id),
    background_tasks: BackgroundTasks = None,
):
    """
    Retry durable storage for a completed generation.

    This is separate from retrying a failed render: the video itself is done,
    but its durable copy failed.

    It runs the same pipeline the poll path does, via _persist_generation_clip,
    because a download failure and an upload failure need different repairs:

    - Upload failed, local file survived -> re-upload that file. One PUT.
    - Download failed -> the partial file was deleted, so the only copy left is
      the provider's, and the retry re-fetches it. This is the case the old
      endpoint could not service at all: it demanded a local file that the
      failure had just removed, so the button the panel offered for a download
      failure was guaranteed to answer 409. That is how a finished render could
      sit finished and unrecoverable behind a "Retry durable save" button.

    Recovery checks the exact owner's R2 object before a provider source.
    Relative media paths are local locators, never network download sources.
    Native exports have no provider rendition and must never be substituted
    with their parent render. If every copy is gone, re-upload is required.

    It no longer refuses when R2 is unconfigured. _persist_generation_clip falls
    back to serving the local copy, which is a watchable, downloadable result;
    an error the founder can do nothing about is strictly worse than that.
    """
    row = await _fetch_one(
        "SELECT * FROM generations WHERE id = ? AND user_id = ?", (generation_id, user_id)
    )
    if not row:
        raise HTTPException(status_code=404, detail="Generation not found")
    if row.get("status") != "completed":
        raise HTTPException(
            status_code=409,
            detail="Storage can be retried only after the video has completed.",
        )

    local_path = pipeline.VIDEOS_DIR / f"{generation_id}.mp4"
    if generation_id in _cfg("_storage_repairs_in_flight"):
        # Not an error so much as an answer: the work is already happening, and a
        # second run would fight the first one for the same file.
        raise HTTPException(
            status_code=409,
            detail=(
                "A durable save for this render is already running. It can take a "
                "few minutes; wait for it to finish rather than starting another."
            ),
        )
    _cfg("_storage_repairs_in_flight").add(generation_id)
    try:
        # Resolved through _cfg at call time so the tests that patch
        # server._run_storage_repair still intercept (the arrival test for
        # the single-flight guard), even though the repair lives here.
        return await _cfg("_run_storage_repair")(row, generation_id, user_id, local_path, background_tasks)
    finally:
        _cfg("_storage_repairs_in_flight").discard(generation_id)


async def _run_storage_repair(
    row: dict,
    generation_id: str,
    user_id: str,
    local_path: Path,
    background_tasks: BackgroundTasks = None,
):
    """The body of a durable-save repair, run under the single-flight guard."""
    # Same test the helper uses, so this log line describes what will actually
    # happen rather than what is merely on disk.
    has_local = await asyncio.to_thread(storage_service.is_usable_video, local_path)
    durable, source = _recovery_sources(row)
    if not has_local and not durable and not source and not storage_service.is_configured():
        raise HTTPException(
            status_code=409,
            detail=(
                "This video has no local copy and no cloud or provider copy to recover, "
                "so it cannot be recovered. Re-upload your saved export if you have it."
            ),
        )

    logger.info(
        f"Retrying durable storage for generation {generation_id}: "
        f"usable local copy={'yes' if has_local else 'no'}, "
        f"provider link={'yes' if source else 'no'}"
    )
    try:
        stored_url, storage_error, _delivered = await _persist_generation_clip(row, user_id)
    except Exception as e:
        logger.error("Storage retry failed for %s (%s)", generation_id, type(e).__name__)
        raise HTTPException(status_code=502, detail="Storage recovery failed. Please try again.")

    if not stored_url:
        # The helper already phrased this for the founder and knows which half
        # failed -- nothing to work from, or a download that was refused. Pass
        # it through rather than flattening it, because the two need different
        # actions from the founder.
        raise HTTPException(
            status_code=502,
            detail=storage_error or "Storage retry failed without a provider error.",
        )

    await _execute(
        "UPDATE generations SET r2_url = ?, storage_error = ?, updated_at = ? WHERE id = ?",
        (stored_url, storage_error or None, now_iso(), generation_id),
    )
    await _execute(
        "UPDATE video_assets SET r2_url = ? WHERE job_id = ?", (stored_url, generation_id)
    )
    logger.info("Generation %s: saved copy recovered", generation_id)
    await _schedule_poster(background_tasks, generation_id, user_id)
    return {"id": generation_id,
            "r2_url": media_signing.sign_stored_path(stored_url),
            "playback_url": media_signing.build_signed_path(f"{generation_id}.mp4"),
            "poster_url": media_signing.build_signed_poster_path(f"{generation_id}.jpg"),
            "storage_error": storage_error or None}


@router.post("/generations/{generation_id}/retry", status_code=202)
async def retry_generation(generation_id: str, user_id: str = Depends(get_current_user_id), request: Request = None):
    """
    Replace a failed segment.

    The new attempt is recorded as a child of the failed generation rather
    than overwriting it, so the failure stays in history — a failed generation
    that is silently replaced makes the history read as though it worked.
    """
    row = await _fetch_one(
        "SELECT * FROM generations WHERE id = ? AND user_id = ?", (generation_id, user_id)
    )
    if not row:
        raise HTTPException(status_code=404, detail="Generation not found")
    if row.get("status") != "failed":
        raise HTTPException(
            status_code=409,
            detail="Only a failed generation can be retried. This one is "
                   f"'{row.get('status')}'.",
        )
    if not row.get("retryable"):
        raise HTTPException(
            status_code=409,
            detail="This failure is not retryable: " + str(row.get("error") or "")[:200],
        )

    retry_key = f"history-retry:{generation_id}"
    existing = await _fetch_one(
        "SELECT * FROM generations WHERE user_id = ? AND idempotency_key = ?",
        (user_id, retry_key),
    )
    if existing:
        result = await _with_verdicts(_public_generation(existing), user_id)
        result["idempotent_replay"] = True
        return result

    project_id = row.get("studio_project_id")
    if not project_id:
            raise HTTPException(
                status_code=409, detail=_with_request_id("Cannot retry: this generation is not tied to a studio project.")
            )

    project_row = await _fetch_one(
        "SELECT * FROM studio_projects WHERE id = ? AND user_id = ?",
        (project_id, user_id))
    if project_row and (project_row.get("surface") or "") == "hook_cta":
        # A HookSnap render has no wizard readiness to demand: no
        # ready_for_generation status, no template row, no current
        # strategy — its readiness is its hook line, so the gate below
        # refused every hook retry before the provider. The retry
        # answers the hook flow's own questions instead (an approved
        # profile, no retired assets, a hook line standing, the
        # recorded model still usable) and submits through the hook
        # flow's own preparation, so the retry renders exactly what a
        # fresh Generate on that page would.
        profile = await _cfg("_require_profile_for_studio")(
            project_row.get("brand_profile_id"), user_id)
        _cfg("_refuse_retired_project_assets")(project_row.get("assets"))
        if not (project_row.get("hook_line") or "").strip():
            raise HTTPException(
                status_code=409,
                detail=_with_request_id(
                    "Generate the hook first — the render speaks its line."),
            )
        model_key = row.get("model") or ""
        if model_key:
            resolved, reason = video_providers.resolve(model_key)
            if resolved != model_key:
                raise HTTPException(
                    status_code=409,
                    detail=_with_request_id(
                        f"This retry was recorded on {model_key!r}, which is no longer usable "
                        f"({reason}). Pick a model and generate again rather than retrying, "
                        "so you know what the render will use."
                    ),
                )
        return await _cfg("_submit_hook_render")(
            project_row, profile,
            user_id=user_id,
            model=model_key,
            segment_index=int(row.get("segment_index") or 0),
            generate_audio=None,
            resolution=None,
            attempt=int(row.get("attempt") or 1) + 1,
            idempotency_key=retry_key,
            segment_role=row.get("segment_role") or "primary",
            request_id=(request.state.request_id if request is not None and getattr(request, "state", None) else ""),
        )

    # Same gates as a fresh render, and for the same reason. This path used to
    # load the project, profile and template by id and call _submit_generation
    # directly, so it inherited none of the submit checks: a project edited back
    # to draft, or an App Profile no longer approved, still spent real money.
    # A retry is the same render, so it answers to the same questions.
    project, profile, template = await _require_renderable_project(project_id, user_id)

    # The retry reuses the recorded model and length rather than accepting new
    # ones, so the question is whether those choices are still valid. Both used
    # to drift silently: _submit_generation clamps a length past the model's cap
    # and video_providers.resolve() falls back to the default for a model that
    # has left the allowlist. Either way the founder got one render and got
    # another -- a different model, or a shorter clip than the plan describes.
    # Refusing is cheaper than a surprise.
    model_key = row.get("model") or ""
    if model_key:
        resolved, reason = video_providers.resolve(model_key)
        if resolved != model_key:
            # video_providers.capability() falls back to the default for an
            # unknown key, so it would name the wrong model here. Use the
            # recorded key verbatim and let resolve() explain the substitution.
            raise HTTPException(
                status_code=409,
                detail=_with_request_id(
                    f"This retry was recorded on {model_key!r}, which is no longer usable "
                    f"({reason}). Pick a model and generate again rather than retrying, "
                    "so you know what the render will use."
                ),
            )
    wanted = row.get("duration")
    if wanted:
        _assert_within_single_pass_cap(model_key or video_providers.default_model_key(), int(wanted))

    return await _submit_generation(
        project=project,
        profile=profile,
        template=template,
        user_id=user_id,
        model=row.get("model") or "",
        duration=row.get("duration"),
        segment_role=row.get("segment_role") or "primary",
        segment_index=int(row.get("segment_index") or 0),
        attempt=int(row.get("attempt") or 1) + 1,
        idempotency_key=retry_key,
        # The failed row's frozen backdrop stretch rides the
        # retry (Dec 17 2026): a retry is the same render, so the
        # stretch the founder picked for it is part of what is
        # being retried, not a default to fall back to.
        backdrop_offset_seconds=row.get("backdrop_demo_offset_seconds"),
        backdrop_end_seconds=row.get("backdrop_demo_end_seconds"),
    )


def _performance_snapshot_view(row):
    """One snapshot row as the payload shape, or None.

    Percentages ride as numbers (whole or decimal, as recorded); counts as
    ints. Absent metrics stay None: a reading that did not carry a number
    must not read as a zero.
    """
    if not row:
        return None
    def _count(key):
        value = row.get(key)
        return int(value) if value is not None else None

    def _pct(key):
        value = row.get(key)
        return float(value) if value is not None else None

    return {
        "recorded_at": row.get("recorded_at"),
        "views": _count("views"),
        "retention_3s_pct": _pct("retention_3s_pct"),
        "avg_watch_pct": _pct("avg_watch_pct"),
        "saves": _count("saves"),
        "shares": _count("shares"),
    }


def _stored_quality_report(value):
    """The craft report frozen on a row, parsed, or None.

    Stored only: the list never recomputes (the script stays on the
    detail endpoint), so a pre-column row reads as unscored here rather
    than wearing a score its render never carried (ADR 0117).
    """
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip():
        try:
            parsed = json.loads(value)
        except (TypeError, ValueError):
            return None
        return parsed if isinstance(parsed, dict) else None
    return None


async def _latest_performance_snapshot(generation_id):
    rows = await _fetch_all(
        "SELECT * FROM performance_snapshots WHERE generation_id = ?"
        " ORDER BY recorded_at DESC, rowid DESC LIMIT 1",
        (generation_id,),
    )
    return _performance_snapshot_view(rows[0] if rows else None)


async def _latest_performance_snapshots(generation_ids):
    """The latest snapshot per generation, one query for a whole page.

    Rows arrive newest first, so the first row seen per generation is its
    latest reading; rowid breaks a same-timestamp tie toward the later save.
    """
    ids = [g for g in generation_ids if g]
    if not ids:
        return {}
    placeholders = ", ".join("?" for _ in ids)
    rows = await _fetch_all(
        f"SELECT * FROM performance_snapshots WHERE generation_id IN ({placeholders})"
        " ORDER BY recorded_at DESC, rowid DESC",
        tuple(ids),
    )
    latest = {}
    for row in rows:
        if row["generation_id"] not in latest:
            latest[row["generation_id"]] = _performance_snapshot_view(row)
    return latest


async def _posted_performance_rows(brand_profile_id, user_id):
    """Posted clips for one profile, shaped for the performance join.

    Each row carries the stored craft report (the JSON frozen on the row
    at submit, parsed back to a dict) beside the clip's latest results
    snapshot — the two halves feedback.summarize_posted_performance
    joins. A clip missing either half stays in the list, so it still
    counts as posted for the view tallies, and simply teaches the join
    nothing.
    """
    rows = await _fetch_all(
        "SELECT id, tiktok_url, tiktok_views, quality_report FROM generations "
        "WHERE brand_profile_id = ? AND user_id = ? AND tiktok_url IS NOT NULL "
        "AND TRIM(tiktok_url) != '' ORDER BY created_at DESC LIMIT 200",
        (brand_profile_id, user_id),
    )
    snapshots = await _latest_performance_snapshots([row.get("id") for row in rows])
    posted = []
    for row in rows:
        report = row.get("quality_report")
        if isinstance(report, str) and report.strip():
            try:
                report = json.loads(report)
            except (TypeError, ValueError):
                report = None
        posted.append({
            "tiktok_url": row.get("tiktok_url"),
            "tiktok_views": row.get("tiktok_views"),
            "quality_report": report if isinstance(report, dict) else None,
            "performance": snapshots.get(row.get("id")),
        })
    return posted


async def _video_verdicts(generation_ids, user_id):
    """Current whole-video verdicts for a set of generations, one query.

    Returns {generation_id: {"verdict": "up"|"down", "bundle": {...}}} —
    the founder's one verdict per video (ADR 0124), with the frozen bundle
    it was cast on. Generations without a verdict are simply absent.
    """
    ids = [g for g in generation_ids if g]
    if not ids:
        return {}
    placeholders = ", ".join("?" for _ in ids)
    rows = await _fetch_all(
        f"SELECT generation_id, verdict, bundle FROM video_verdicts "
        f"WHERE user_id = ? AND generation_id IN ({placeholders})",
        (user_id, *ids),
    )
    verdicts = {}
    for row in rows:
        bundle = row.get("bundle")
        if isinstance(bundle, str):
            try:
                bundle = json.loads(bundle)
            except (TypeError, ValueError):
                bundle = None
        verdicts[row["generation_id"]] = {
            "verdict": row.get("verdict"),
            "bundle": bundle if isinstance(bundle, dict) else {},
        }
    return verdicts


async def _verdict_rows_for_summary(user_id, brand_profile_id=""):
    """Every current verdict row in the summary's scope, newest first.

    The verdict summary is a claim about the founder's verdicts — the
    Analytics headline reads it as "verdicts so far" — so it aggregates
    the verdict table itself (joined to generations for the profile
    scope), never the rows one history fetch happened to return: a
    verdict on an older render used to vanish from the count whenever
    newer renders pushed its generation off the fetched page (ADR 0197).
    """
    clauses = ["vv.user_id = ?"]
    params: list = [user_id]
    if (brand_profile_id or "").strip():
        clauses.append("g.brand_profile_id = ?")
        params.append(brand_profile_id.strip())
    rows = await _fetch_all(
        "SELECT vv.verdict AS verdict, vv.bundle AS bundle "
        "FROM video_verdicts vv "
        "JOIN generations g ON g.id = vv.generation_id "
        f"WHERE {' AND '.join(clauses)} ORDER BY vv.updated_at DESC",
        tuple(params),
    )
    out = []
    for row in rows:
        bundle = row.get("bundle")
        if isinstance(bundle, str):
            try:
                bundle = json.loads(bundle)
            except (TypeError, ValueError):
                bundle = None
        out.append({
            "verdict": row.get("verdict"),
            "bundle": bundle if isinstance(bundle, dict) else {},
        })
    return out


async def _generation_detail(generation_id, user_id):
    """The detail payload with its latest performance snapshot attached."""
    row = await _fetch_one("SELECT * FROM generations WHERE id = ?", (generation_id,))
    detail = _public_generation_detail(row)
    detail["performance_snapshot"] = await _latest_performance_snapshot(generation_id)
    verdicts = await _video_verdicts([generation_id], user_id)
    detail["video_verdict"] = (verdicts.get(generation_id) or {}).get("verdict")
    return await _with_verdicts(detail, user_id)


@router.post("/generations/{generation_id}/tiktok-link")
async def set_generation_tiktok_link(
    generation_id: str, payload: TikTokLinkRequest, user_id: str = Depends(get_current_user_id)
):
    row = await _fetch_one(
        "SELECT id FROM generations WHERE id = ? AND user_id = ?", (generation_id, user_id)
    )
    if not row:
        raise HTTPException(status_code=404, detail="Generation not found")
    link = (payload.tiktok_url or "").strip()
    if link:
        if len(link) > 500:
            raise HTTPException(status_code=400, detail="That link is too long to be a TikTok URL.")
        try:
            parts = urlsplit(link)
        except ValueError:
            raise HTTPException(status_code=400, detail="That is not a TikTok link. Paste the video's tiktok.com URL.")
        host = (parts.hostname or "").lower()
        if (parts.scheme not in ("http", "https")
                or not (host == "tiktok.com" or host.endswith(".tiktok.com"))
                or parts.username is not None or parts.password is not None):
            raise HTTPException(status_code=400, detail="That is not a TikTok link. Paste the video's tiktok.com URL.")
    await _execute(
        "UPDATE generations SET tiktok_url = ?, updated_at = ? WHERE id = ?",
        (link or None, now_iso(), generation_id),
    )
    return await _generation_detail(generation_id, user_id)


@router.post("/generations/{generation_id}/tiktok-views")
async def set_generation_tiktok_views(
    generation_id: str, payload: TikTokViewsRequest, user_id: str = Depends(get_current_user_id)
):
    row = await _fetch_one(
        "SELECT id FROM generations WHERE id = ? AND user_id = ?", (generation_id, user_id)
    )
    if not row:
        raise HTTPException(status_code=404, detail="Generation not found")
    stored = payload.tiktok_views
    if stored is not None and not 0 <= stored <= 10_000_000_000:
        raise HTTPException(status_code=400, detail="Views must be a whole number from 0 to 10 billion.")
    stamped = now_iso()
    await _execute(
        "UPDATE generations SET tiktok_views = ?, tiktok_views_at = ?, updated_at = ? WHERE id = ?",
        (stored, stamped if stored is not None else None, stamped, generation_id),
    )
    return await _generation_detail(generation_id, user_id)


@router.post("/generations/{generation_id}/performance-snapshot")
async def set_generation_performance_snapshot(
    generation_id: str, payload: PerformanceSnapshotRequest, user_id: str = Depends(get_current_user_id)
):
    """Record one dated reading of the posted clip's numbers (ADR 0117).

    Snapshots accumulate — the founder pastes the numbers TikTok shows
    today, and again next week — and reads show the latest. A reading that
    carries views also refreshes the legacy single view count, so every
    surface that already reads views (ranking, Analytics) keeps working
    from the newest number instead of a stale hand-entered one.
    """
    row = await _fetch_one(
        "SELECT id, tiktok_views FROM generations WHERE id = ? AND user_id = ?",
        (generation_id, user_id),
    )
    if not row:
        raise HTTPException(status_code=404, detail="Generation not found")
    metrics = {
        "views": payload.views,
        "retention_3s_pct": payload.retention_3s_pct,
        "avg_watch_pct": payload.avg_watch_pct,
        "saves": payload.saves,
        "shares": payload.shares,
    }
    if all(value is None for value in metrics.values()):
        raise HTTPException(
            status_code=400,
            detail="Add at least one number from the posted video — views, "
                   "3-second retention, average watch, saves, or shares.",
        )
    for key in ("retention_3s_pct", "avg_watch_pct"):
        value = metrics[key]
        if value is not None and not 0 <= value <= 100:
            raise HTTPException(
                status_code=400,
                detail="Percentages run from 0 to 100.")
    for key in ("views", "saves", "shares"):
        value = metrics[key]
        if value is not None and not 0 <= value <= 10_000_000_000:
            raise HTTPException(
                status_code=400,
                detail="Counts must be whole numbers from 0 to 10 billion.")
    stamped = now_iso()
    # A reading that omits views inherits the count already on the row, so
    # every snapshot stays a complete record of its day; only a supplied
    # count is a fresh observation, and only it re-stamps the legacy fields.
    snapshot_views = metrics["views"] if metrics["views"] is not None else row.get("tiktok_views")
    await _execute(
        "INSERT INTO performance_snapshots"
        " (id, generation_id, user_id, views, retention_3s_pct, avg_watch_pct,"
        "  saves, shares, recorded_at, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (str(uuid.uuid4()), generation_id, user_id, snapshot_views,
         metrics["retention_3s_pct"], metrics["avg_watch_pct"], metrics["saves"],
         metrics["shares"], stamped, stamped),
    )
    if metrics["views"] is not None:
        await _execute(
            "UPDATE generations SET tiktok_views = ?, tiktok_views_at = ?, updated_at = ?"
            " WHERE id = ?",
            (metrics["views"], stamped, stamped, generation_id),
        )
    return await _generation_detail(generation_id, user_id)


@router.post("/generations/{generation_id}/verdict")
async def set_generation_video_verdict(
    generation_id: str, payload: VideoVerdictRequest, user_id: str = Depends(get_current_user_id)
):
    """Set, replace or clear the founder's one verdict on a whole video.

    The verdict judges the video exactly as it went out (ADR 0124), so
    setting one freezes a bundle of that render — its spoken words, post
    caption and hashtags, opening visual and audio identity — copied from
    the generation's own frozen record (migration step 26): the words
    and directions the render went out with, never the project's current
    ones, so a re-plan between render and verdict cannot put the new
    take's words into the old take's bundle. Later edits or a
    regenerated post kit never rewrite a stored bundle: what was judged
    stays what was judged. One current verdict per video per user:
    setting replaces, and a null verdict clears.
    """
    row = await _fetch_one(
        "SELECT * FROM generations WHERE id = ? AND user_id = ?", (generation_id, user_id)
    )
    if not row:
        raise HTTPException(status_code=404, detail="Generation not found")
    if payload.verdict is None:
        await _execute(
            "DELETE FROM video_verdicts WHERE generation_id = ? AND user_id = ?",
            (generation_id, user_id),
        )
        return await _generation_detail(generation_id, user_id)
    project = None
    angle_kind = ""
    if row.get("studio_project_id"):
        # The bundle's project-shaped fields, served entirely from the
        # render's frozen record on its own row.
        project = {
            key: row.get(key)
            for key in ("hook_line", "script", "voice_direction",
                        "sound_direction", "content_angle_id", "objective")
        }
        if project.get("content_angle_id"):
            angle = await _fetch_one(
                "SELECT kind FROM content_angles WHERE id = ?",
                (project["content_angle_id"],))
            angle_kind = (angle or {}).get("kind") or ""
    bundle = feedback_mod.build_verdict_bundle(
        row, project, angle_kind=angle_kind, poster_url=_poster_url(row))
    stamped = now_iso()
    await _execute(
        "INSERT INTO video_verdicts (generation_id, user_id, verdict, bundle, created_at, updated_at)"
        " VALUES (?, ?, ?, ?, ?, ?)"
        " ON CONFLICT(generation_id, user_id) DO UPDATE SET"
        " verdict = excluded.verdict, bundle = excluded.bundle, updated_at = excluded.updated_at",
        (generation_id, user_id, payload.verdict, json.dumps(bundle), stamped, stamped),
    )
    return await _generation_detail(generation_id, user_id)


@router.post("/generations/{generation_id}/archive")
async def archive_generation(generation_id: str, user_id: str = Depends(get_current_user_id)):
    row = await _fetch_one(
        "SELECT id, status, created_at, openrouter_job_id FROM generations WHERE id = ? AND user_id = ?", (generation_id, user_id)
    )
    if not row:
        raise HTTPException(status_code=404, detail="Generation not found")
    if row.get("status") == generation_planning.SUBMISSION_UNKNOWN or (
        row.get("status") == "submitted" and row.get("created_at") and not row.get("openrouter_job_id")
    ):
        raise HTTPException(status_code=409, detail=generation_planning.SUBMISSION_REVIEW_DETAIL)
    await _execute(
        "UPDATE generations SET status = 'archived', updated_at = ? WHERE id = ? AND user_id = ?",
        (now_iso(), generation_id, user_id),
    )
    return await _with_verdicts(_public_generation_detail(
        await _fetch_one("SELECT * FROM generations WHERE id = ?", (generation_id,))
    ), user_id)


async def _dashboard_generation_state(user_id: str) -> dict:
    """Account-wide progress and sources, independent of the recent list."""
    milestones = await _fetch_one(
        """SELECT
               MAX(CASE WHEN status IN ('completed', 'archived') AND
                    COALESCE(segment_role, '') != 'demo_cta' THEN 1 ELSE 0 END) AS has_render,
               MAX(CASE WHEN status IN ('completed', 'archived') AND
                    segment_role = 'demo_cta' THEN 1 ELSE 0 END) AS has_export,
               MAX(CASE WHEN status IN ('submitted', 'generating') THEN 1 ELSE 0 END) AS rendering
           FROM generations WHERE user_id = ?""",
        (user_id,),
    )
    # Native exports record their source id in prompt_used.
    candidates = await _fetch_all(
        """SELECT g.id, g.status, g.video_url, g.r2_url FROM generations g
           WHERE g.user_id = ? AND g.status = 'completed'
             AND COALESCE(g.segment_role, '') != 'demo_cta'
             AND NOT EXISTS (
                 SELECT 1 FROM generations export
                 WHERE export.user_id = g.user_id AND export.segment_role = 'demo_cta'
                   AND export.prompt_used = g.id AND export.status IN ('completed', 'archived')
             )
           ORDER BY g.created_at DESC""",
        (user_id,),
    )
    source_id = next((row["id"] for row in candidates if _playback_url(row)), None)
    return {
        "has_render": bool(milestones["has_render"]),
        "has_export": bool(milestones["has_export"]),
        "rendering": bool(milestones["rendering"]),
        "source_id": source_id,
    }


@router.get("/history/generations")
async def generation_history(
    brand_profile_id: str = "",
    status: str = "",
    limit: int = 100,
    user_id: str = Depends(get_current_user_id),
    dashboard: bool = False,
):
    """
    Generation history with everything needed to judge a result at a glance:
    profile, template, objective, duration, status, and output links.
    The script itself stays on the detail endpoint to keep this list light.
    """
    clauses = ["g.user_id = ?"]
    params: list = [user_id]
    if brand_profile_id.strip():
        clauses.append("g.brand_profile_id = ?")
        params.append(brand_profile_id.strip())
    if status.strip():
        clauses.append("g.status = ?")
        params.append(status.strip().lower())

    rows = await _fetch_all(
        f"""SELECT g.id, g.studio_project_id, g.brand_profile_id, g.template_id,
                   g.template_version, g.script_version, g.model, g.duration,
                   g.status, g.segment_role, g.attempt, g.video_url,
                   g.r2_url, g.error, g.retryable, g.created_at, g.completed_at,
                   g.post_kit, g.story_kit, g.tiktok_url, g.tiktok_views, g.tiktok_views_at, g.location,
                   g.wardrobe, g.quality_report,
                   b.brand_name, g.objective, g.hook_line, g.demo_brief, g.audience,
                   p.strategy_version, p.kind AS project_kind,
                   p.surface AS project_surface, p.id AS live_project_id, ca.kind AS angle_kind
            FROM generations g
            LEFT JOIN studio_projects p ON p.id = g.studio_project_id AND p.user_id = g.user_id
            LEFT JOIN content_angles ca ON ca.id = p.content_angle_id
            LEFT JOIN brand_profiles b ON b.id = g.brand_profile_id
            WHERE {' AND '.join(clauses)}
            ORDER BY g.created_at DESC LIMIT ?""",
        tuple(params) + (max(1, min(int(limit or 100), 500)),),
    )

    out = []
    for row in rows:
        entry = dict(row)
        entry["retryable"] = bool(entry.get("retryable"))
        # This endpoint builds its rows by hand rather than through
        # _public_generation, so both media paths have to be signed here too.
        # Both, because this is the one row whose player and download take
        # `r2_url || video_url`. Signing only video_url left the field the
        # browser actually asks for unsigned, so the now-signed media route
        # answered the <video> with a 404 — the "Preview unavailable" that
        # appears instead of the clip whenever the durable copy is the local
        # fallback path written when the R2 upload returned None.
        entry["video_url"] = media_signing.sign_stored_path(entry.get("video_url"))
        entry["r2_url"] = media_signing.sign_stored_path(entry.get("r2_url"))
        entry["playback_url"] = _playback_url(row)
        entry["poster_url"] = _poster_url(row)
        # The plan's Goal in plain language (Kasra's order, Nov 30
        # 2026): the objective the render went out with — frozen on
        # its own row at submit (migration step 26), like the hook,
        # brief and audience beside it, so a re-plan never rewrites
        # an old card — read through the library's own outcome
        # sentence for it, the same sentence the goal picker shows
        # under the goal's name. Nothing is invented here: an
        # objective outside the vocabulary, or none stored, carries
        # no goal and the card's Goal line simply does not stand.
        entry["goal"] = ai_service.OBJECTIVE_OUTCOMES.get(
            ai_service.normalize_objective(entry.get("objective"))) or None
        entry["post_kit"] = _parse_post_kit(entry.get("post_kit"))
        # A story render's card offers its story kit, never post copy
        # (ADR 0242): the card can only tell the two apart if the row
        # names the project's kind, and the kit must arrive parsed
        # like the post kit beside it. A row whose project is gone
        # reads as a video — the kind every pre-Stories row is.
        entry["story_kit"] = _parse_story_kit(entry.get("story_kit"))
        entry["project_kind"] = entry.get("project_kind") or "video"
        # The project's surface rides beside its kind (ADR 0253):
        # kind says WHAT a render is (every Hook + CTA render is a
        # video), surface says WHERE it was made — the distinction
        # the card needs to send a hook render's draft link back to
        # its own page instead of into the wizard. "" when the
        # project carries no surface (every wizard row) or is gone.
        entry["project_surface"] = entry.get("project_surface") or ""
        entry["project_exists"] = bool(entry.pop("live_project_id", None))
        entry["tiktok_url"] = (entry.get("tiktok_url") or "").strip() or None
        views = entry.get("tiktok_views")
        entry["tiktok_views"] = int(views) if views is not None else None
        entry["tiktok_views_at"] = entry.get("tiktok_views_at")
        entry["quality_report"] = _stored_quality_report(entry.get("quality_report"))
        entry["composition"] = None
        out.append(entry)
    snapshots = await _latest_performance_snapshots([entry["id"] for entry in out])
    for entry in out:
        entry["performance_snapshot"] = snapshots.get(entry["id"])
    await _with_verdicts(out, user_id)
    verdicts = await _video_verdicts([entry["id"] for entry in out], user_id)
    for entry in out:
        entry["video_verdict"] = (verdicts.get(entry["id"]) or {}).get("verdict")
    # The headline signal Analytics renders (ADR 0124): the founder's
    # whole-video verdicts in this scope — counts, and what the worked
    # bundles share once there are verdicts enough to share anything.
    # The summary aggregates the verdict table, not this page of rows
    # (ADR 0197): a verdict whose generation fell off the fetched page
    # still counts. Posted metrics stay on each row as the founder's
    # record; they no longer summarize into a steering claim of their own.
    verdict_full = feedback_mod.summarize_video_verdicts(
        await _verdict_rows_for_summary(user_id, brand_profile_id))
    verdict_summary = {key: verdict_full[key]
                       for key in ("total", "up", "down", "ready", "shared")}
    result = {"generations": out, "verdict_summary": verdict_summary}
    if dashboard:
        result["dashboard"] = await _dashboard_generation_state(user_id)
    return result


async def _delete_one_generation(generation_id: str, user_id: str) -> dict:
    """Single delete's whole behaviour, shared by the bulk endpoint:
    the generations row goes with its video_assets and video_verdicts
    rows, the R2 video and poster objects go, and the local video and
    poster files go — file failures are best-effort and never fail the
    delete. The backdrop render's own media goes too, in both stores
    (audit finding, Dec 10 2026): the retained presenter take and any
    standing adjust candidate, local and R2 — they existed only for
    this render, and leaving them orphaned leaked both files on every
    backdrop delete. The studio project the render came from is
    untouched, and the dated performance snapshots stay: they are a
    record that outlives the row. A missing render, or one owned by
    someone else, is the same 404 single delete raises."""
    row = await _fetch_one(
        "SELECT * FROM generations WHERE id = ? AND user_id = ?", (generation_id, user_id)
    )
    if not row:
        raise HTTPException(status_code=404, detail="Generation not found")

    if row.get("status") == generation_planning.SUBMISSION_UNKNOWN or (
        row.get("status") == "submitted" and row.get("created_at") and not row.get("openrouter_job_id")
    ):
        raise HTTPException(status_code=409, detail=generation_planning.SUBMISSION_REVIEW_DETAIL)

    await _execute("DELETE FROM video_assets WHERE job_id = ?", (generation_id,))
    # A deleted video's verdict must not keep steering generation: unlike
    # the dated result snapshots (a record that outlives the row), the
    # verdict is a live teaching signal, so it goes with its render.
    await _execute("DELETE FROM video_verdicts WHERE generation_id = ? AND user_id = ?", (generation_id, user_id))
    await _execute("DELETE FROM generations WHERE id = ? AND user_id = ?", (generation_id, user_id))
    try:
        storage_service.delete_video(user_id, generation_id)
    except Exception as e:
        logger.warning(f"R2 delete failed for generation {generation_id}: {e}")
    try:
        storage_service.delete_poster(user_id, generation_id)
    except Exception as e:
        logger.warning(f"R2 poster delete failed for generation {generation_id}: {e}")
    try:
        storage_service.delete_presenter(user_id, generation_id)
    except Exception as e:
        logger.warning(f"R2 presenter delete failed for generation {generation_id}: {e}")
    try:
        storage_service.delete_candidate(user_id, generation_id)
    except Exception as e:
        logger.warning(f"R2 candidate delete failed for generation {generation_id}: {e}")
    for local in (pipeline.VIDEOS_DIR / f"{generation_id}.mp4",
                  pipeline.VIDEOS_DIR / f"{generation_id}.presenter.mp4",
                  pipeline.VIDEOS_DIR / f"{generation_id}.backdrop-candidate.mp4",
                  posters.poster_path(generation_id)):
        try:
            if local.is_file():
                local.unlink()
        except OSError as e:
            logger.warning(f"Could not remove {local}: {e}")
    logger.info(f"Deleted generation {generation_id}")
    return {"deleted": generation_id}


@router.delete("/generations/{generation_id}")
async def delete_generation(generation_id: str, user_id: str = Depends(get_current_user_id)):
    """
    Delete a generation and its derived records.

    Archiving is usually the better choice: the row keeps the render, its
    prompt, and its verdict while dropping it from the working list. Delete is
    for removing something that was never usable.
    """
    return await _delete_one_generation(generation_id, user_id)


@router.post("/generations/bulk-delete")
async def bulk_delete_generations(
    payload: BulkDeleteGenerationsRequest, user_id: str = Depends(get_current_user_id)
):
    """
    Delete several of the caller's own renders in one call — the
    History page's select mode. Every id runs through single delete's
    helper, so ownership and file cleanup are identical item for item;
    one bad id fails that item alone, with single delete's own reason,
    and never blocks the rest. An empty selection is refused whole,
    before anything is touched.
    """
    ids = list(dict.fromkeys(
        str(raw).strip() for raw in payload.generation_ids if str(raw or "").strip()
    ))
    if not ids:
        raise HTTPException(
            status_code=400, detail="Select at least one render to delete."
        )
    deleted: list = []
    failed: list = []
    results: list = []
    for generation_id in ids:
        try:
            await _delete_one_generation(generation_id, user_id)
        except HTTPException as exc:
            reason = str(exc.detail)
            failed.append({"id": generation_id, "reason": reason})
            results.append({"id": generation_id, "deleted": False, "reason": reason})
        else:
            deleted.append(generation_id)
            results.append({"id": generation_id, "deleted": True})
    return {"deleted": deleted, "failed": failed, "results": results}
