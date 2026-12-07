"""Render speed: the safe cuts (Dec 6 2026, Kasra's order).

Four cuts, each pinned at its own seat:

  (1)+(2) The backdrop persist used to run the head cut and the
  length trim as whole encodes and hand the composite a trimmed
  file, and the composite built its demo canvas as another whole
  encode the frame loop then decoded. The composite now takes the
  two cuts as a window on the raw take and streams its canvas —
  the delivered take is the same take, arrived at with three
  fewer passes. Pinned here at the persist seat (the trim encodes
  never run for a marked row; the composite receives the window)
  and at the composite itself (a windowed composite delivers the
  window's frames, and the streamed canvas carries the same graph
  as the file build it replaces).

  (3) A download source that sends nothing held its attempt for
  the whole 600s attempt cap. An attempt that goes silent for the
  stall bound is now abandoned and retried like any other failed
  attempt; a source that keeps moving, however slowly, is never
  touched by the bound.

  (4) The frozen craft score was computed BEFORE the provider
  submit, so every render started seconds late. The submit now
  goes first and the score lands on the row after; a scoring
  failure leaves the running render standing.

  (5) A render only ever resolved while a page polled it. The
  server-side generation watch now polls in-flight rows on its
  own interval through the same poll_generation seat, so a render
  completes and saves with no page open.

What these pins cannot prove: the live composite's picture on a
real presenter. That proof is the founder's next backdrop render.
"""

import asyncio
import importlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import matting  # noqa: E402
import overlays  # noqa: E402

FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")
needs_ffmpeg = pytest.mark.skipif(
    not (FFMPEG and FFPROBE), reason="ffmpeg/ffprobe not on PATH")


def _cv2_available():
    try:
        import cv2  # noqa: F401
        return True
    except ImportError:
        return False


needs_cv2 = pytest.mark.skipif(
    not _cv2_available(), reason="opencv not available")

ANON = "anonymous"
OWNER = "owner-user"
GOOD_STATS = {"frames": 30, "coverage_mean": 0.35,
              "bad_frame_fraction": 0.0, "top_corner_mean": 0.0}


@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-r7-")
    os.environ["TURSO_DATABASE_URL"] = ""
    os.environ["OPENROUTER_API_KEY"] = "test-key-not-real"
    os.environ["CLERK_JWKS_URL"] = ""
    os.environ.pop("VIDEO_MODEL_DEFAULT", None)
    os.environ.pop("VIDEO_MODEL_ALLOWLIST", None)
    if "server" in sys.modules:
        del sys.modules["server"]
    server = importlib.import_module("server")
    server.DB_PATH = Path(tmpdir) / "test.db"
    server.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    server.pipeline.STORAGE_DIR = Path(tmpdir) / "storage"
    server.pipeline.VIDEOS_DIR = server.pipeline.STORAGE_DIR / "videos"
    server.pipeline.ASSETS_DIR = server.pipeline.STORAGE_DIR / "assets"
    server.pipeline.GENERATED_DIR = server.pipeline.STORAGE_DIR / "generated"
    server.pipeline.VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
    server.pipeline.ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    server.pipeline.GENERATED_DIR.mkdir(parents=True, exist_ok=True)
    asyncio.run(server.init_db())
    yield server
    sys.modules.pop("server", None)


def _run(coro):
    return asyncio.run(coro)


# ---------------------------------------------------------------------------
# (5) The generation watch: completion with no page open
# ---------------------------------------------------------------------------

async def _insert_generation(api, *, status, job_id, age_seconds,
                             user_id=OWNER):
    gen_id = str(uuid.uuid4())
    created = (datetime.now(timezone.utc)
               - timedelta(seconds=age_seconds)).isoformat()
    await api._execute(
        "INSERT INTO generations (id, status, openrouter_job_id, user_id,"
        " created_at, requested_at, started_at, updated_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (gen_id, status, job_id, user_id, created, created, created,
         created),
    )
    return gen_id


@pytest.fixture(autouse=True)
def _clean_generations(api):
    _run(api._execute("DELETE FROM generations"))
    yield
    _run(api._execute("DELETE FROM generations"))


class TestGenerationWatch:
    def test_a_render_completes_with_no_page_polling_it(
            self, api, monkeypatch):
        gen_id = _run(_insert_generation(
            api, status="generating", job_id="job-watch-1",
            age_seconds=300))
        seen = []

        async def fake_poll(generation_id, user_id=None):
            seen.append((generation_id, user_id))
            return {"status": "completed"}

        monkeypatch.setattr(api, "poll_generation", fake_poll)
        assert _run(api._watch_generations_once(min_age_seconds=60)) == 1
        assert seen == [(gen_id, OWNER)]

    def test_a_fresh_render_is_left_to_its_page(self, api, monkeypatch):
        _run(_insert_generation(
            api, status="generating", job_id="job-watch-fresh",
            age_seconds=10))
        monkeypatch.setattr(
            api, "poll_generation",
            lambda *a, **k: pytest.fail(
                "a fresh render must not be watch-polled"))
        assert _run(api._watch_generations_once()) == 0

    def test_a_row_that_never_reached_the_provider_is_skipped(
            self, api, monkeypatch):
        _run(_insert_generation(
            api, status="generating", job_id=None, age_seconds=3600))
        monkeypatch.setattr(
            api, "poll_generation",
            lambda *a, **k: pytest.fail(
                "a jobless row has nothing to poll"))
        assert _run(api._watch_generations_once(min_age_seconds=60)) == 0

    def test_a_throttled_status_check_ends_the_pass(
            self, api, monkeypatch):
        from fastapi import HTTPException
        first = _run(_insert_generation(
            api, status="generating", job_id="job-watch-429a",
            age_seconds=900))
        _run(_insert_generation(
            api, status="generating", job_id="job-watch-429b",
            age_seconds=800))
        polled = []

        async def throttled(generation_id, user_id=None):
            polled.append(generation_id)
            raise HTTPException(status_code=429, detail="slow down")

        monkeypatch.setattr(api, "poll_generation", throttled)
        assert _run(api._watch_generations_once(min_age_seconds=60)) == 0
        assert polled == [first], (
            "a 429 ends the pass; the remaining rows wait for the "
            "next interval instead of deepening the throttle")

    def test_a_row_being_repaired_by_hand_is_skipped(
            self, api, monkeypatch):
        gen_id = _run(_insert_generation(
            api, status="generating", job_id="job-watch-busy",
            age_seconds=900))
        monkeypatch.setattr(
            api, "poll_generation",
            lambda *a, **k: pytest.fail(
                "must not poll a row already being repaired"))
        api._storage_repairs_in_flight.add(gen_id)
        try:
            assert _run(api._watch_generations_once(
                min_age_seconds=60)) == 0
        finally:
            api._storage_repairs_in_flight.discard(gen_id)

    def test_one_bad_row_does_not_abandon_the_pass(
            self, api, monkeypatch):
        first = _run(_insert_generation(
            api, status="generating", job_id="job-watch-a1",
            age_seconds=900))
        second = _run(_insert_generation(
            api, status="generating", job_id="job-watch-a2",
            age_seconds=800))
        polled = []

        async def fake_poll(generation_id, user_id=None):
            polled.append(generation_id)
            if generation_id == first:
                raise RuntimeError("provider unreachable")
            return {"status": "completed"}

        monkeypatch.setattr(api, "poll_generation", fake_poll)
        assert _run(api._watch_generations_once(min_age_seconds=60)) == 1
        assert polled == [first, second]

    def test_the_watch_goes_through_poll_generation(self, api):
        """Structural: the watch reuses the one resolve path, like
        the sweep — a private copy would skip the durable save."""
        names = set(api._watch_generations_once.__code__.co_names)
        for const in api._watch_generations_once.__code__.co_consts:
            inner = getattr(const, "co_code", None)
            if inner is not None:
                names.update(inner.co_names)
        assert "poll_generation" in names
        assert "_persist_generation_clip" not in names


# ---------------------------------------------------------------------------
# (3) The download stall bound
# ---------------------------------------------------------------------------

class _FakeStream:
    def __init__(self, chunks):
        self.status_code = 200
        self._chunks = chunks

    def raise_for_status(self):
        return None

    async def aiter_bytes(self):
        for chunk in self._chunks:
            if isinstance(chunk, (int, float)):
                await asyncio.sleep(chunk)
            else:
                yield chunk

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


def _fake_client(streams, counter):
    class FakeClient:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        def stream(self, method, url):
            counter.append(url)
            return streams.pop(0)

    return FakeClient


class TestDownloadStall:
    def test_a_silent_source_is_abandoned_at_the_stall_bound(
            self, api, monkeypatch):
        monkeypatch.setattr(api, "_DOWNLOAD_STALL_SECONDS", 0.2)
        monkeypatch.setattr(api, "_DOWNLOAD_BACKOFF", (0.0, 0.0))
        attempts = []
        # Every attempt: one chunk, then silence forever.
        streams = [_FakeStream([b"x" * 64, 3600.0])
                   for _ in range(api._DOWNLOAD_ATTEMPTS)]
        monkeypatch.setattr(
            api.httpx, "AsyncClient", _fake_client(streams, attempts))
        started = time.monotonic()
        path, detail = _run(api._download_generation_video(
            "https://provider.example/clip.mp4", "stall-case"))
        elapsed = time.monotonic() - started
        assert path is None
        assert detail.startswith("download stalled"), detail
        assert len(attempts) == api._DOWNLOAD_ATTEMPTS, (
            "the stall abandons the ATTEMPT, not the download: the "
            "standing retries still run")
        assert elapsed < 30, (
            f"three silent attempts took {elapsed:.1f}s; the stall "
            "bound is not what ended them")

    def test_a_slow_but_moving_source_is_never_stalled(
            self, api, monkeypatch):
        monkeypatch.setattr(api, "_DOWNLOAD_STALL_SECONDS", 0.3)
        monkeypatch.setattr(api, "_DOWNLOAD_BACKOFF", (0.0, 0.0))
        monkeypatch.setattr(
            api.storage_service, "is_usable_video", lambda path: True)
        attempts = []
        # Six chunks 0.15s apart: every gap is inside the stall
        # bound, the whole download runs well past it.
        chunks = []
        for _ in range(6):
            chunks += [0.15, b"y" * 32]
        streams = [_FakeStream(chunks)]
        monkeypatch.setattr(
            api.httpx, "AsyncClient", _fake_client(streams, attempts))
        path, detail = _run(api._download_generation_video(
            "https://provider.example/clip.mp4", "slow-case"))
        assert detail is None
        assert path is not None and path.exists()
        assert path.read_bytes() == b"y" * 192


# ---------------------------------------------------------------------------
# (4) The frozen score lands after the submit
# ---------------------------------------------------------------------------

FAKE_STRATEGY = {
    "strategy_summary": "Stop opening a blank page.",
    "audience_problem": "Starting is harder than doing.",
    "emotional_triggers": ["frustration"],
    "hook_concept": "Name the blank page",
    "hook_line": "You do not have a writing problem.",
    "hook_promise": "One prompt gets you going.",
    "hook_action": "Look straight down the lens.",
    "messaging_pillars": ["one prompt at a time"],
    "primary_feature": "Task timer",
    "desired_outcome": "A finished page",
    "differentiation_beat": "It works offline.",
    "cta_strategy": "Try it free",
    "scene": {"environment": "kitchen"},
    "performance": {"movement": "still"},
    "segments": [{
        "index": 0, "role": "hook", "seconds": 5,
        "goal": "name the problem",
        "script": "You do not have a writing problem.",
        "action": "hold the look",
    }],
    "continuity_contract": {
        "established": ["kitchen"],
        "must_not_change": ["shirt"],
        "do_not_repeat": ["the opening line"],
    },
}


def _ready_project(api, name):
    """test_demo_backdrop.py's ready-project shape: an approved
    profile, a template, a face asset, a stamped strategy, marked
    ready."""
    from models import (
        ApproveAppProfileRequest, BrandProfileCreateRequest,
        CreateStudioProjectRequest, now_iso,
    )
    profile = _run(api.create_brand(payload=BrandProfileCreateRequest(
        brand_name=name,
        app_category="Productivity",
        brand_description="A focus timer for people who stall on starting.",
        core_features=["Task timer"],
        usage_moments=["Starting a task they have been avoiding"],
        outcome_statements=[{
            "outcome": "Starting without stalling on setup",
            "who_feels_it": "people who stall on starting",
            "from_feature": "Task timer",
            "how_it_helps": "The timer starts in one tap so there is nothing to set up",
        }],
        claims_approved=["3-day free trial"],
        claims_banned=["cures anxiety"],
    ), user_id=ANON))
    _run(api.approve_app_profile(
        profile_id=profile["id"], payload=ApproveAppProfileRequest(),
        user_id=ANON))
    template = _run(api.list_templates(
        q="Stop Doing This", user_id=ANON))["templates"][0]
    project = _run(api.create_studio_project(
        payload=CreateStudioProjectRequest(
            brand_profile_id=profile["id"],
            template_id=template["id"],
            duration_seconds=20,
            objective="demonstrate_feature",
        ), user_id=ANON))
    face = Path(tempfile.mkdtemp(prefix="tiktok-r7-face-")) / "face.png"
    face.write_bytes(bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
        "0000000d49444154789c626001000000ffff0300000600055d3866680000000049454e44ae426082"))
    asset_id = str(uuid.uuid4())
    now = now_iso()
    _run(api._execute(
        "INSERT INTO assets (id, brand_profile_id, kind, name, file_path, label,"
        " created_at, updated_at, user_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (asset_id, profile["id"], "character_reference", "Founder face",
         str(face), "Founder face", now, now, ANON)))
    assets = [{
        "asset_id": asset_id, "kind": "character_reference",
        "label": "Founder face", "file_path": str(face),
    }]
    _run(api._execute(
        """UPDATE studio_projects SET assets = ?, hook_line = ?, script = ?,
              status = 'ready_for_generation', script_version = 1,
              strategy = ?, strategy_version = 1, strategy_script_version = 1
           WHERE id = ?""",
        (json.dumps(assets), "Stop writing empty pages",
         "A short script for the app.", json.dumps(FAKE_STRATEGY),
         project["id"])))
    return _run(api.get_studio_project(project["id"], ANON)), profile


@pytest.fixture(autouse=True)
def _stub_generation_side_calls(monkeypatch):
    """Setup-phase stubs (the backdrop suite's pattern): the angle
    auto-generation and the opening-angle roll are not this file's
    subject. The frozen-score seat itself is patched per test,
    AFTER the project stands ready."""
    import generation_planning as gp
    from routers import brands

    async def skip_text(*args, **kwargs):
        return None

    monkeypatch.setattr(brands, "_auto_generate_content_angles", skip_text)
    monkeypatch.setattr(gp, "pick_hook_opening_angle", lambda: "straight-on")


class TestScoreAfterSubmit:
    def _submit_with_recorders(self, api, monkeypatch, assess):
        import ai_service
        from models import StudioGenerationRequest
        order = []

        async def fake_generate_video(**kwargs):
            order.append("submit")
            return {"id": "job-score-1", "status": "queued",
                    "usage": {"cost": 0.25}}

        async def recording_assess(*args, **kwargs):
            order.append("score")
            return await assess(*args, **kwargs)

        # The ready project first, with the score seat stubbed
        # silent: the project read's own judge-once fallback runs
        # during setup and is not this pin's subject. The recorders
        # are installed only once the project stands ready, so the
        # order below is the submit's own.
        async def silent_assess(*args, **kwargs):
            return None

        monkeypatch.setattr(
            ai_service, "assess_spoken_quality_with_model", silent_assess)
        project, _profile = _ready_project(api, "Score Order App")
        monkeypatch.setattr(api, "generate_video", fake_generate_video)
        monkeypatch.setattr(
            ai_service, "assess_spoken_quality_with_model",
            recording_assess)
        _run(api.submit_project_generation(
            project_id=project["id"], payload=StudioGenerationRequest(),
            user_id=ANON))
        row = _run(api._fetch_one(
            "SELECT * FROM generations WHERE studio_project_id = ?",
            (project["id"],)))
        return order, row

    def test_the_provider_submit_runs_before_the_score(
            self, api, monkeypatch):
        async def report(*args, **kwargs):
            return {"overall_grade": "B", "overall_score": 7.5}

        order, row = self._submit_with_recorders(api, monkeypatch, report)
        assert order == ["submit", "score"], (
            "the frozen craft score must be computed after the "
            "provider submit, never on the render's start line")
        assert row["status"] == "generating"
        assert row["openrouter_job_id"] == "job-score-1"
        # ADR 0117 stands: the report still lands on the row, for
        # the same words — it just lands after the render starts.
        assert json.loads(row["quality_report"]) == {
            "overall_grade": "B", "overall_score": 7.5}

    def test_a_scoring_failure_leaves_the_render_standing(
            self, api, monkeypatch):
        async def boom(*args, **kwargs):
            raise RuntimeError("scorer unavailable")

        order, row = self._submit_with_recorders(api, monkeypatch, boom)
        assert order == ["submit", "score"]
        assert row["status"] == "generating"
        assert row["openrouter_job_id"] == "job-score-1"
        assert not row["quality_report"]


# ---------------------------------------------------------------------------
# (1)+(2) The backdrop window and the streamed canvas
# ---------------------------------------------------------------------------

def _make_clip(path: Path) -> Path:
    """A 3s detailed synthetic clip (the backdrop suite's shape)."""
    subprocess.run(
        [
            FFMPEG, "-y", "-v", "error",
            "-f", "lavfi", "-i", "testsrc2=size=360x640:rate=10:duration=3",
            "-f", "lavfi", "-i",
            "anullsrc=channel_layout=stereo:sample_rate=48000",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
            "-shortest", str(path),
        ],
        check=True, capture_output=True,
    )
    return path


@needs_ffmpeg
class TestBackdropPersistWindow:
    def test_the_trim_encodes_never_run_for_a_marked_row(
            self, api, monkeypatch, tmp_path):
        from models import now_iso
        source = _make_clip(tmp_path / "window-source.mp4")
        demo_file = _make_clip(tmp_path / "window-demo.mp4")
        now = now_iso()
        _run(api._execute(
            "INSERT INTO assets (id, brand_profile_id, kind, name, file_path,"
            " label, created_at, updated_at, user_id)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("demo-window", "profile-window", "screen_recording",
             "Demo", str(demo_file), "Demo", now, now, ANON)))
        row = {
            "id": "window-row",
            "model": "heygen-video-1",
            "duration": 3,
            "trim_to_seconds": 2,
            "video_url": "https://provider.example/render.mp4",
            "openrouter_job_id": "job-window",
            "r2_url": "",
            "studio_project_id": "",
            "camera_setup": "handheld",
            "backdrop_mode": "demo",
            "backdrop_demo_asset_id": "demo-window",
        }

        async def fake_download(url, gid):
            target = api.pipeline.VIDEOS_DIR / f"{gid}.mp4"
            shutil.copyfile(source, target)
            return target, None

        def trim_must_not_run(*args, **kwargs):
            raise AssertionError(
                "a marked row's head/length trims are the composite's "
                "window now; the standalone encodes must not run")

        seen = {}

        async def fake_composite(path, demo, size="medium",
                                 position="bottom_right", fit="fill",
                                 timeout=1800, **kwargs):
            seen.update(kwargs)
            shutil.copyfile(source, path)
            return path, [], GOOD_STATS

        async def fake_combined_refused(path, at, head_offset=0.0):
            return None, ["combined pass refused in the stub"]

        monkeypatch.setattr(
            "server._download_generation_video", fake_download)
        monkeypatch.setattr(
            "server.pipeline.replace_with_head_trimmed", trim_must_not_run)
        monkeypatch.setattr(
            "server.pipeline.replace_with_trimmed", trim_must_not_run)
        monkeypatch.setattr(
            "server.overlays.apply_move_and_canvas", fake_combined_refused)
        monkeypatch.setattr(
            "server.overlays.composite_over_demo", fake_composite)
        monkeypatch.setattr(
            "server.storage_service.upload_video",
            lambda user_id, gid, path:
                f"https://storage.example/{gid}.mp4")
        stored_url, storage_error, _ = _run(
            api._persist_generation_clip(
                row, ANON, "https://provider.example/render.mp4"))
        assert stored_url == "https://storage.example/window-row.mp4"
        # The persist's second seat is the storage error OR the
        # trim note; a delivered marked row with a length trim
        # carries the note exactly as it did when the trim ran as
        # its own encode — the window keeps the accounting.
        assert storage_error == "Cut down to 2s."
        # The window the composite received: the model's 0.2s head
        # cut and the row's 2s length trim, exactly the two encodes
        # that used to run before it.
        assert seen.get("presenter_start_seconds") == 0.2
        assert seen.get("presenter_limit_seconds") == 2.0


class TestStreamedCanvasGraph:
    def test_the_pipe_carries_the_file_builds_own_graph(self, tmp_path):
        demo = tmp_path / "demo.mp4"
        out = tmp_path / "canvas.mp4"
        for layout in (None, {"scale": 0.5, "x": 0.0, "y": 0.0}):
            file_argv = overlays._demo_canvas_command(
                demo, out, "fill", 3.0, 30.0, layout=layout)
            pipe_argv = overlays._demo_canvas_pipe_command(
                demo, "fill", 3.0, 30.0, layout=layout)
            assert (pipe_argv[pipe_argv.index("-filter_complex") + 1]
                    == file_argv[file_argv.index("-filter_complex") + 1])
            assert pipe_argv[-2:] == ["rawvideo", "-"]
            assert "rawvideo" in pipe_argv


class _KeyMatter:
    """Alpha from the screen's own colour (test_backdrop_fit's)."""

    def matte(self, frame_bgr):
        strength = overlays._magenta_strength(frame_bgr)
        return np.clip(1.0 - 1.6 * strength, 0.0, 1.0).astype(np.float32)


@pytest.fixture
def _stub_matter(monkeypatch):
    monkeypatch.setattr(matting, "FrameMatter", _KeyMatter)


def _write_moving_presenter(path: Path, seconds: float = 3.0) -> Path:
    """Magenta with a character block that walks right 6px a frame,
    so a read-back frame names its source frame by the block's seat."""
    import cv2
    writer = cv2.VideoWriter(
        str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10, (360, 640))
    assert writer.isOpened()
    for i in range(int(seconds * 10)):
        frame = np.zeros((640, 360, 3), dtype=np.uint8)
        frame[:, :] = (255.0, 0.0, 255.0)
        x = 30 + 6 * i
        cv2.rectangle(frame, (x, 380), (x + 90, 630), (40.0, 60.0, 120.0), -1)
        writer.write(frame)
    writer.release()
    return path


def _write_solid_demo(path: Path, seconds: float = 2.0) -> Path:
    import cv2
    writer = cv2.VideoWriter(
        str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10, (360, 640))
    assert writer.isOpened()
    frame = np.zeros((640, 360, 3), dtype=np.uint8)
    frame[:, :] = (180.0, 120.0, 40.0)
    for _ in range(int(seconds * 10)):
        writer.write(frame)
    writer.release()
    return path


def _block_centroid_x(frame) -> float:
    """The character block's centre column in a composited frame:
    the block's BGR (40, 60, 120) stands far from the demo's
    (180, 120, 40) and from magenta, so a colour mask finds it."""
    mask = (
        (np.abs(frame[:, :, 0].astype(int) - 40) < 45)
        & (np.abs(frame[:, :, 1].astype(int) - 60) < 45)
        & (np.abs(frame[:, :, 2].astype(int) - 120) < 45)
    )
    cols = np.where(mask.any(axis=0))[0]
    assert len(cols) > 0, "no character block found in the frame"
    return float(cols.mean())


def _read_all_frames(path: Path):
    import cv2
    cap = cv2.VideoCapture(str(path))
    frames = []
    while True:
        ok, frame = cap.read()
        if not ok or frame is None:
            break
        frames.append(frame)
    cap.release()
    return frames


@needs_ffmpeg
@needs_cv2
class TestCompositeWindow:
    def test_a_windowed_composite_delivers_the_window_frames(
            self, tmp_path, _stub_matter):
        presenter = _write_moving_presenter(tmp_path / "presenter.mp4")
        demo = _write_solid_demo(tmp_path / "demo.mp4")
        full, warnings, _ = overlays.composite_over_demo_sync(
            presenter, demo)
        assert full is not None, warnings
        presenter2 = _write_moving_presenter(tmp_path / "presenter2.mp4")
        windowed, warnings, _ = overlays.composite_over_demo_sync(
            presenter2, demo,
            presenter_start_seconds=1.0, presenter_limit_seconds=1.0)
        assert windowed is not None, warnings
        full_frames = _read_all_frames(full)
        win_frames = _read_all_frames(windowed)
        # The window delivers its own length: 1.0s of the 3.0s take.
        assert len(full_frames) >= 28
        assert 8 <= len(win_frames) <= 12, len(win_frames)
        # And it starts where the window starts: the block in the
        # windowed first frame stands where the full composite's
        # frame 10 (t=1.0s) puts it — far right of frame 0's seat.
        x_first = _block_centroid_x(win_frames[0])
        x_frame10 = _block_centroid_x(full_frames[10])
        x_frame0 = _block_centroid_x(full_frames[0])
        assert abs(x_first - x_frame10) < 60, (x_first, x_frame10)
        assert abs(x_first - x_frame0) > 60, (x_first, x_frame0)
