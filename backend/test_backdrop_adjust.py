"""The after-render backdrop adjust: demo offset + layout (Dec 5 2026).

Kasra's order, one round: after a demo-backdrop render lands, the
founder can slide WHICH part of the demo plays behind the character
(the offset), move and size the demo itself on the canvas (the
layout), and reset both to the built-in defaults — previewing the
true combined video on the server before locking it in, never
paying for a new character render.

These pins hold the overlay half: the untouched path is
byte-identical to today's composite (offset 0, no layout), the
offset wraps around the demo's end, and a placed demo lands in the
canvas at the placed rect. The composite machinery runs for real
(ffmpeg + the blend loop) with the deterministic colour-key matter
from test_backdrop_fit.py standing in for the RVM model.
"""

import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import matting
import overlays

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

SRC_W, SRC_H = 360, 640
MAGENTA_BGR = (255.0, 0.0, 255.0)
CHARACTER_BGR = (40.0, 60.0, 120.0)

# Twenty demo frames, each a colour far from every other (channels
# drawn from {40, 140, 240}), so a read-back frame names its source
# frame by nearest colour with room to spare.
_LEVELS = (40, 140, 240)
PALETTE = [
    (float(_LEVELS[i % 3]), float(_LEVELS[(i // 3) % 3]),
     float(_LEVELS[(i // 9) % 3]))
    for i in range(20)
]
DEMO_FPS = 10
DEMO_FRAMES = 20  # 2.0 seconds


def _write_numbered_demo(path: Path) -> Path:
    import cv2
    writer = cv2.VideoWriter(
        str(path), cv2.VideoWriter_fourcc(*"mp4v"), DEMO_FPS,
        (SRC_W, SRC_H))
    assert writer.isOpened()
    for colour in PALETTE:
        frame = np.zeros((SRC_H, SRC_W, 3), dtype=np.uint8)
        frame[:, :] = colour
        writer.write(frame)
    writer.release()
    return path


def _write_presenter(path: Path, seconds: float = 3.0) -> Path:
    """Flat magenta with a small character block low in the frame:
    the colour-key matter below cuts everything but the block."""
    import cv2
    writer = cv2.VideoWriter(
        str(path), cv2.VideoWriter_fourcc(*"mp4v"), DEMO_FPS,
        (SRC_W, SRC_H))
    assert writer.isOpened()
    frame = np.zeros((SRC_H, SRC_W, 3), dtype=np.uint8)
    frame[:, :] = MAGENTA_BGR
    cv2.rectangle(frame, (140, 380), (330, 630), CHARACTER_BGR, -1)
    for _ in range(int(seconds * DEMO_FPS)):
        writer.write(frame)
    writer.release()
    return path


def _write_solid_demo(path: Path, colour, seconds: float = 2.0) -> Path:
    import cv2
    writer = cv2.VideoWriter(
        str(path), cv2.VideoWriter_fourcc(*"mp4v"), DEMO_FPS,
        (SRC_W, SRC_H))
    assert writer.isOpened()
    frame = np.zeros((SRC_H, SRC_W, 3), dtype=np.uint8)
    frame[:, :] = colour
    for _ in range(int(seconds * DEMO_FPS)):
        writer.write(frame)
    writer.release()
    return path


class _KeyMatter:
    """Alpha from the screen's own colour, as in test_backdrop_fit."""

    def matte(self, frame_bgr):
        strength = overlays._magenta_strength(frame_bgr)
        return np.clip(1.0 - 1.6 * strength, 0.0, 1.0).astype(np.float32)


@pytest.fixture()
def _stub_matter(monkeypatch):
    monkeypatch.setattr(matting, "FrameMatter", _KeyMatter)


def _read_frames(path: Path, count: int):
    import cv2
    cap = cv2.VideoCapture(str(path))
    frames = []
    while len(frames) < count:
        ok, frame = cap.read()
        if not ok or frame is None:
            break
        frames.append(frame)
    cap.release()
    return frames


def _nearest_palette_index(patch) -> int:
    mean = patch.reshape(-1, 3).mean(axis=0).astype(np.float32)
    dists = [
        float(np.abs(mean - np.array(colour)).sum()) for colour in PALETTE
    ]
    return int(np.argmin(dists))


def _demo_patch(frame, x0=30, y0=30, x1=150, y1=150):
    """A patch of the canvas's top-left: demo country, far from the
    character's bottom-right seat."""
    return frame[y0:y1, x0:x1]


class TestDemoEndNormalization:
    """The end's one normalization (Dec 7 2026): an end that
    carries nothing — unset, at or past the demo's own length, or
    not past the start — reads as no end, so the composite keeps
    today's path and the record stores no end. Mirrors the
    offset's soft discipline: normalized, never refused."""

    def test_unset_and_whole_length_ends_read_as_no_end(self):
        assert overlays.effective_demo_end(0.0, None, 2.0) is None
        assert overlays.effective_demo_end(0.0, 2.0, 2.0) is None
        assert overlays.effective_demo_end(0.5, 2.0, 2.0) is None
        assert overlays.effective_demo_end(0.0, 25.0, 2.0) is None
        assert overlays.effective_demo_end(0.0, 0.0, 2.0) is None

    def test_an_end_inside_the_demo_stands(self):
        assert overlays.effective_demo_end(0.5, 1.5, 2.0) == 1.5
        assert overlays.effective_demo_end(0.0, 0.5, 2.0) == 0.5

    def test_an_end_not_past_the_start_reads_as_no_end(self):
        assert overlays.effective_demo_end(1.5, 1.0, 2.0) is None
        assert overlays.effective_demo_end(1.5, 1.5, 2.0) is None

    def test_the_start_is_taken_modulo_the_demo_first(self):
        # Offset 25 on a 2s demo starts at 1.0; an end at 1.5
        # stands against THAT start, not against 25.
        assert overlays.effective_demo_end(25.0, 1.5, 2.0) == 1.5
        assert overlays.effective_demo_end(25.0, 0.5, 2.0) is None

    def test_an_unknown_demo_length_keeps_a_sane_end(self):
        assert overlays.effective_demo_end(0.0, 1.5, 0.0) == 1.5
        assert overlays.effective_demo_end(0.0, 1.5, None) == 1.5
        assert overlays.effective_demo_end(1.5, 1.0, None) is None


@needs_ffmpeg
@needs_cv2
class TestSegmentedDemo:
    def test_the_segment_holds_exactly_the_window(self, tmp_path):
        demo = _write_numbered_demo(tmp_path / "demo.mp4")
        segment = tmp_path / "segment.mp4"
        built = overlays._build_demo_segment(demo, 0.5, 1.5, segment)
        assert built is not None
        frames = _read_frames(segment, 12)
        assert len(frames) >= 10
        # Segment frame 0 is demo frame 5 (t=0.5); frame 9 is
        # demo frame 14 (t=1.4) — the window [0.5, 1.5) whole.
        assert _nearest_palette_index(_demo_patch(frames[0])) == 5
        assert _nearest_palette_index(_demo_patch(frames[9])) == 14


@needs_ffmpeg
@needs_cv2
class TestCompositeEndWindow:
    def test_an_end_makes_the_demo_loop_inside_its_window(
            self, tmp_path, _stub_matter):
        presenter = _write_presenter(tmp_path / "presenter.mp4")
        demo = _write_numbered_demo(tmp_path / "demo.mp4")
        out, warnings, stats = overlays.composite_over_demo_sync(
            presenter, demo,
            demo_offset_seconds=0.5, demo_end_seconds=1.5)
        assert out is not None, warnings
        frames = _read_frames(out, 12)
        assert len(frames) >= 12
        # Canvas t=0 shows demo t=0.5 (frame 5); t=0.9 shows
        # demo t=1.4 (frame 14); t=1.1 is past the window's 1.0s
        # length, so the demo has looped back to its start:
        # demo t=0.6 (frame 6) — NOT the rotation's frame 16.
        assert _nearest_palette_index(_demo_patch(frames[0])) == 5
        assert _nearest_palette_index(_demo_patch(frames[9])) == 14
        assert _nearest_palette_index(_demo_patch(frames[11])) == 6

    def test_an_end_at_the_demos_length_feeds_the_canvas_as_today(
            self, tmp_path, _stub_matter, monkeypatch):
        presenter = _write_presenter(tmp_path / "presenter.mp4")
        demo = _write_numbered_demo(tmp_path / "demo.mp4")
        seen = {}
        real_command = overlays._demo_canvas_command

        def spy(demo_arg, *a, **k):
            seen["demo"] = demo_arg
            return real_command(demo_arg, *a, **k)

        monkeypatch.setattr(overlays, "_demo_canvas_command", spy)
        out, warnings, stats = overlays.composite_over_demo_sync(
            presenter, demo, demo_end_seconds=2.0)
        assert out is not None, warnings
        assert Path(seen["demo"]) == demo, (
            "an end at the demo's own length must not build a segment")

    def test_an_end_before_the_start_falls_back_to_the_rotation(
            self, tmp_path, _stub_matter):
        presenter = _write_presenter(tmp_path / "presenter.mp4")
        demo = _write_numbered_demo(tmp_path / "demo.mp4")
        out, warnings, stats = overlays.composite_over_demo_sync(
            presenter, demo,
            demo_offset_seconds=1.5, demo_end_seconds=1.0)
        assert out is not None, warnings
        frames = _read_frames(out, 7)
        assert len(frames) >= 7
        # The end carries nothing, so the offset's rotation rules:
        # canvas t=0 shows demo t=1.5 (frame 15), t=0.6 wraps to
        # demo t=0.1 (frame 1) — exactly the no-end behaviour.
        assert _nearest_palette_index(_demo_patch(frames[0])) == 15
        assert _nearest_palette_index(_demo_patch(frames[6])) == 1


class TestLayoutNormalization:
    def test_none_and_garbage_read_as_the_default(self):
        assert overlays.normalize_backdrop_layout(None) is None
        assert overlays.normalize_backdrop_layout("") is None
        assert overlays.normalize_backdrop_layout("not json") is None
        assert overlays.normalize_backdrop_layout({"scale": "big"}) is None
        assert overlays.normalize_backdrop_layout([1, 2]) is None

    def test_the_full_frame_default_reads_as_none(self):
        # A stored layout that IS the built-in default must not turn
        # the untouched path into the layout path.
        assert overlays.normalize_backdrop_layout(
            {"scale": 1.0, "x": 0.0, "y": 0.0}) is None

    def test_values_clamp_into_the_offered_range(self):
        out = overlays.normalize_backdrop_layout(
            {"scale": 9.0, "x": -2.0, "y": 0.5})
        assert out == {"scale": 1.0, "x": 0.0, "y": 0.5}
        out = overlays.normalize_backdrop_layout(
            '{"scale": 0.1, "x": 0.25, "y": 0.75}')
        assert out == {"scale": 0.3, "x": 0.25, "y": 0.75}

    def test_the_rect_maps_fractions_onto_the_canvas(self):
        x, y, w, h = overlays.backdrop_layout_rect(
            {"scale": 0.5, "x": 0.0, "y": 0.0})
        assert (w, h) == (540, 960)
        assert (x, y) == (0, 0)
        x, y, w, h = overlays.backdrop_layout_rect(
            {"scale": 0.5, "x": 1.0, "y": 1.0})
        assert (x, y) == (1080 - 540, 1920 - 960)


class TestCanvasCommandGuardrails:
    def test_no_layout_keeps_todays_argv(self, tmp_path):
        demo = tmp_path / "demo.mp4"
        out = tmp_path / "canvas.mp4"
        plain = overlays._demo_canvas_command(demo, out, "fill", 3.0, 30.0)
        explicit = overlays._demo_canvas_command(
            demo, out, "fill", 3.0, 30.0, layout=None)
        assert plain == explicit

    def test_a_layout_changes_the_graph_to_the_placed_rect(self, tmp_path):
        demo = tmp_path / "demo.mp4"
        out = tmp_path / "canvas.mp4"
        argv = overlays._demo_canvas_command(
            demo, out, "fill", 3.0, 30.0,
            layout={"scale": 0.5, "x": 0.0, "y": 0.0})
        graph = argv[argv.index("-filter_complex") + 1]
        assert "overlay=0:0" in graph
        assert "scale=540:960" in graph


@needs_ffmpeg
@needs_cv2
class TestRotatedDemo:
    def test_the_rotation_starts_at_the_offset_and_wraps(self, tmp_path):
        demo = _write_numbered_demo(tmp_path / "demo.mp4")
        rotated = tmp_path / "rotated.mp4"
        built = overlays._build_rotated_demo(demo, 1.5, rotated)
        assert built is not None
        frames = _read_frames(rotated, 20)
        assert len(frames) >= 19
        # Rotated frame 0 is demo frame 15 (t=1.5); frame 4 is demo
        # frame 19; frame 5 wraps to demo frame 0.
        assert _nearest_palette_index(_demo_patch(frames[0])) == 15
        assert _nearest_palette_index(_demo_patch(frames[4])) == 19
        assert _nearest_palette_index(_demo_patch(frames[5])) == 0


@needs_ffmpeg
@needs_cv2
class TestCompositeAdjustments:
    def test_offset_zero_feeds_the_canvas_the_demo_itself(
            self, tmp_path, _stub_matter, monkeypatch):
        presenter = _write_presenter(tmp_path / "presenter.mp4")
        demo = _write_numbered_demo(tmp_path / "demo.mp4")
        seen = {}
        real_command = overlays._demo_canvas_command

        def spy(demo_arg, *a, **k):
            seen["demo"] = demo_arg
            return real_command(demo_arg, *a, **k)

        monkeypatch.setattr(overlays, "_demo_canvas_command", spy)
        out, warnings, stats = overlays.composite_over_demo_sync(
            presenter, demo)
        assert out is not None, warnings
        assert Path(seen["demo"]) == demo, (
            "an untouched offset must not build a rotated demo")

    def test_an_offset_near_the_end_wraps_in_the_composite(
            self, tmp_path, _stub_matter):
        presenter = _write_presenter(tmp_path / "presenter.mp4")
        demo = _write_numbered_demo(tmp_path / "demo.mp4")
        out, warnings, stats = overlays.composite_over_demo_sync(
            presenter, demo, demo_offset_seconds=1.5)
        assert out is not None, warnings
        frames = _read_frames(out, 7)
        assert len(frames) >= 7
        # Canvas t=0 shows demo t=1.5 (frame 15); canvas t=0.6
        # shows demo t=(1.5+0.6) mod 2.0 = 0.1 (frame 1).
        assert _nearest_palette_index(_demo_patch(frames[0])) == 15
        assert _nearest_palette_index(_demo_patch(frames[6])) == 1

    def test_a_placed_demo_lands_at_its_rect(self, tmp_path, _stub_matter):
        presenter = _write_presenter(tmp_path / "presenter.mp4")
        colour = (180.0, 120.0, 40.0)
        demo = _write_solid_demo(tmp_path / "demo.mp4", colour)
        out, warnings, stats = overlays.composite_over_demo_sync(
            presenter, demo,
            demo_layout={"scale": 0.5, "x": 0.0, "y": 0.0})
        assert out is not None, warnings
        frame = _read_frames(out, 1)[0]
        inside = frame[100:200, 60:160].reshape(-1, 3).mean(axis=0)
        assert np.abs(inside - np.array(colour)).max() <= 20, (
            f"the placed demo does not stand at its rect: {inside}")
        # Outside the rect the canvas carries the demo's blurred,
        # darkened fill — visibly darker than the demo itself.
        outside = frame[100:200, 800:1000].reshape(-1, 3).mean(axis=0)
        assert outside.mean() < 0.8 * np.array(colour).mean(), (
            f"outside the rect should be the darkened fill: {outside}")

    def test_no_layout_fills_the_canvas_as_today(self, tmp_path, _stub_matter):
        presenter = _write_presenter(tmp_path / "presenter.mp4")
        colour = (180.0, 120.0, 40.0)
        demo = _write_solid_demo(tmp_path / "demo.mp4", colour)
        out, warnings, stats = overlays.composite_over_demo_sync(
            presenter, demo)
        assert out is not None, warnings
        frame = _read_frames(out, 1)[0]
        patch = frame[100:200, 800:1000].reshape(-1, 3).mean(axis=0)
        assert np.abs(patch - np.array(colour)).max() <= 20


# ---------------------------------------------------------------------------
# Server-backed pins: migration, retention, the endpoints
# ---------------------------------------------------------------------------

import asyncio
import hashlib
import importlib
import os
import sqlite3
import tempfile
import uuid

ANON = "anonymous"


@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-backdrop-adjust-")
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

    original = (
        server.pipeline.VIDEOS_DIR,
        server.pipeline.GENERATED_DIR,
        server.pipeline.FRAMES_DIR,
    )
    server.pipeline.VIDEOS_DIR = Path(tmpdir) / "videos"
    server.pipeline.GENERATED_DIR = Path(tmpdir) / "generated"
    server.pipeline.FRAMES_DIR = Path(tmpdir) / "frames"
    for d in (
        server.pipeline.VIDEOS_DIR,
        server.pipeline.GENERATED_DIR,
        server.pipeline.FRAMES_DIR,
    ):
        d.mkdir(parents=True, exist_ok=True)

    asyncio.run(server.init_db())
    try:
        yield server
    finally:
        (
            server.pipeline.VIDEOS_DIR,
            server.pipeline.GENERATED_DIR,
            server.pipeline.FRAMES_DIR,
        ) = original
        sys.modules.pop("server", None)


def _run(coro):
    return asyncio.run(coro)


def _sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class TestMigrationStep20:
    def test_step_20_stands_recorded_with_its_columns(self, api):
        import schema
        assert 20 in [step[0] for step in schema.MIGRATION_STEPS]
        conn = sqlite3.connect(str(api.DB_PATH))
        try:
            cols = {row[1] for row in conn.execute(
                "PRAGMA table_info(generations)")}
            assert "backdrop_demo_offset_seconds" in cols
            assert "backdrop_demo_layout" in cols
            recorded = [row[0] for row in conn.execute(
                "SELECT version FROM schema_migrations WHERE version = 20")]
            assert recorded == [20]
        finally:
            conn.close()

    def test_the_boot_path_runs_twice_clean(self, api):
        # apply_schema is the boot path: a second boot over the same
        # database must pass through step 20 untouched.
        _run(api.init_db())
        conn = sqlite3.connect(str(api.DB_PATH))
        try:
            recorded = [row[0] for row in conn.execute(
                "SELECT version FROM schema_migrations WHERE version = 20")]
            assert recorded == [20]
        finally:
            conn.close()


class TestMigrationStep22:
    def test_step_22_stands_recorded_with_its_column(self, api):
        import schema
        assert 22 in [step[0] for step in schema.MIGRATION_STEPS]
        conn = sqlite3.connect(str(api.DB_PATH))
        try:
            cols = {row[1] for row in conn.execute(
                "PRAGMA table_info(generations)")}
            assert "backdrop_demo_end_seconds" in cols
            recorded = [row[0] for row in conn.execute(
                "SELECT version FROM schema_migrations WHERE version = 22")]
            assert recorded == [22]
        finally:
            conn.close()

    def test_the_boot_path_runs_twice_clean(self, api):
        _run(api.init_db())
        conn = sqlite3.connect(str(api.DB_PATH))
        try:
            recorded = [row[0] for row in conn.execute(
                "SELECT version FROM schema_migrations WHERE version = 22")]
            assert recorded == [22]
        finally:
            conn.close()


@needs_ffmpeg
class TestPresenterRetention:
    """The persist keeps the raw character clip before the
    composite overwrites it — and keeps it even when the composite
    then refuses the delivery."""

    def _setup(self, api, monkeypatch, tmp: Path, generation_id: str,
               composite_result):
        import shutil as _shutil
        # A detailed synthetic clip (the blur gate suite's shape):
        # the persist measures sharpness through the delivery, and
        # a flat-colour clip reads as a blurred render to it.
        source = tmp / f"{generation_id}-source.mp4"
        subprocess.run(
            [
                FFMPEG, "-y", "-v", "error",
                "-f", "lavfi", "-i",
                "testsrc2=size=360x640:rate=10:duration=3",
                "-f", "lavfi", "-i",
                "anullsrc=channel_layout=stereo:sample_rate=48000",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                "-shortest", str(source),
            ],
            check=True, capture_output=True,
        )
        demo_file = _write_solid_demo(
            tmp / f"{generation_id}-demo.mp4", (60.0, 60.0, 60.0), seconds=1.0)
        from models import now_iso
        now = now_iso()
        _run(api._execute(
            "INSERT INTO assets (id, brand_profile_id, kind, name, file_path,"
            " label, created_at, updated_at, user_id)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (f"demo-{generation_id}", "profile-backdrop", "screen_recording",
             "Demo", str(demo_file), "Demo", now, now, ANON)))
        row = {
            "id": generation_id,
            "model": "heygen-video-1",
            "duration": 3,
            "trim_to_seconds": 0,
            "video_url": "https://provider.example/render.mp4",
            "openrouter_job_id": f"job-{generation_id}",
            "r2_url": "",
            "studio_project_id": "",
            "camera_setup": "handheld",
            "backdrop_mode": "demo",
            "backdrop_demo_asset_id": f"demo-{generation_id}",
        }
        seen = {}

        async def fake_download(url, gid):
            target = api.pipeline.VIDEOS_DIR / f"{gid}.mp4"
            _shutil.copyfile(source, target)
            return target, None

        async def fake_composite(path, demo, size="medium",
                                 position="bottom_right", fit="fill",
                                 timeout=1800, presenter_start_seconds=0.0,
                                 presenter_limit_seconds=0.0):
            sibling = api.pipeline.VIDEOS_DIR / f"{generation_id}.presenter.mp4"
            # The retained clip is the presenter AS THE COMPOSITE
            # RECEIVES IT — the raw take, since the composite takes
            # the head/length trims as its window — so the sibling
            # is compared to the composite's own input.
            seen["presenter_sha_at_composite"] = _sha(path)
            seen["sibling_at_composite"] = (
                sibling.is_file() and _sha(sibling) == _sha(path))
            if composite_result is None:
                return None, ["stubbed composite failure"], {}
            _shutil.copyfile(source, path)
            return path, [], composite_result

        async def fake_rescale(path, timeout=600):
            return None, []

        async def fake_combined_refused(path, at, head_offset=0.0):
            return None, ["combined pass refused in the stub"]

        monkeypatch.setattr("server._download_generation_video", fake_download)
        monkeypatch.setattr(
            "server.overlays.apply_move_and_canvas", fake_combined_refused)
        monkeypatch.setattr("server.overlays.composite_over_demo", fake_composite)
        monkeypatch.setattr("server.overlays.rescale_to_canvas", fake_rescale)
        monkeypatch.setattr(
            "server.storage_service.upload_video",
            lambda user_id, gid, path: f"https://storage.example/{gid}.mp4")
        outcome = _run(api._persist_generation_clip(
            row, ANON, "https://provider.example/render.mp4"))
        return outcome, seen, source

    def test_the_raw_clip_is_kept_before_the_composite_runs(
            self, api, monkeypatch, tmp_path):
        good = {"frames": 30, "coverage_mean": 0.35,
                "bad_frame_fraction": 0.0, "top_corner_mean": 0.0}
        (stored_url, _, _), seen, source = self._setup(
            api, monkeypatch, tmp_path, "adjust-keep", good)
        assert stored_url == "https://storage.example/adjust-keep.mp4"
        sibling = api.pipeline.VIDEOS_DIR / "adjust-keep.presenter.mp4"
        assert sibling.is_file()
        assert _sha(sibling) == seen["presenter_sha_at_composite"]
        assert seen["sibling_at_composite"] is True, (
            "retention must land before the composite overwrites the file")

    def test_a_refused_composite_leaves_the_kept_clip_intact(
            self, api, monkeypatch, tmp_path):
        (stored_url, storage_error, _), seen, source = self._setup(
            api, monkeypatch, tmp_path, "adjust-keep-refused", None)
        assert stored_url is None
        assert storage_error == api._BACKDROP_COMPOSITE_ERROR
        sibling = api.pipeline.VIDEOS_DIR / "adjust-keep-refused.presenter.mp4"
        assert sibling.is_file()
        assert _sha(sibling) == seen["presenter_sha_at_composite"]


class _FullMatter:
    """A matte that claims the whole frame: the cutout gate refuses."""

    def matte(self, frame_bgr):
        return np.ones(frame_bgr.shape[:2], dtype=np.float32)


@needs_ffmpeg
@needs_cv2
class TestAdjustEndpoints:
    def _seed(self, api, tmp: Path, generation_id: str, *,
              backdrop_mode="demo", status="completed", kept=True):
        from models import now_iso
        now = now_iso()
        demo_file = _write_numbered_demo(tmp / f"{generation_id}-demo.mp4")
        _run(api._execute(
            "INSERT INTO assets (id, brand_profile_id, kind, name, file_path,"
            " label, duration_seconds, created_at, updated_at, user_id)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (f"demo-{generation_id}", "profile-backdrop", "screen_recording",
             "Demo", str(demo_file), "Demo", 2.0, now, now, ANON)))
        _run(api._execute(
            "INSERT INTO generations (id, user_id, status, duration,"
            " backdrop_mode, backdrop_demo_asset_id, r2_url,"
            " created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (generation_id, ANON, status, 3, backdrop_mode,
             f"demo-{generation_id}", "", now, now)))
        standing = api.pipeline.VIDEOS_DIR / f"{generation_id}.mp4"
        _write_solid_demo(standing, (60.0, 60.0, 60.0), seconds=1.0)
        if kept:
            _write_presenter(
                api.pipeline.VIDEOS_DIR / f"{generation_id}.presenter.mp4",
                seconds=3.0)
        return standing

    def _handlers(self):
        from routers import history as history_router
        return history_router

    def test_preview_lock_in_and_reset(self, api, tmp_path, _stub_matter):
        history = self._handlers()
        from models import (
            BackdropAdjustLayoutRequest, BackdropAdjustPreviewRequest)
        standing = self._seed(api, tmp_path, "adjust-flow")
        standing_sha = _sha(standing)

        payload = _run(history.preview_backdrop_adjust(
            "adjust-flow",
            BackdropAdjustPreviewRequest(
                offset_seconds=1.5, end_seconds=1.75,
                layout=BackdropAdjustLayoutRequest(
                    scale=0.5, x=0.0, y=0.0)),
            user_id=ANON, background_tasks=None))
        assert payload["adjustable"] is True
        assert payload["demo_duration_seconds"] == 2.0
        # Nothing stored yet: the end reads as the full length, and
        # the payload carries the retained presenter for the panel's
        # live preview (Dec 7 2026: the preview is the panel's own
        # combined stage, no Preview press).
        assert payload["end_seconds"] is None
        assert "backdrop-presenters" in payload["presenter_url"]
        assert payload["presenter_start_seconds"] == 0
        assert payload["presenter_limit_seconds"] == 0
        candidate = payload["candidate"]
        assert candidate["state"] == "ready", candidate
        assert candidate["offset_seconds"] == 1.5
        assert candidate["end_seconds"] == 1.75
        assert candidate["layout"] == {"scale": 0.5, "x": 0.0, "y": 0.0}
        assert "backdrop-candidates" in candidate["url"]
        candidate_file = (
            api.pipeline.VIDEOS_DIR / "adjust-flow.backdrop-candidate.mp4")
        assert candidate_file.is_file()
        assert _sha(standing) == standing_sha, (
            "a preview never touches the standing video")

        # Lock-in (Dec 7 2026) takes the settings and performs the
        # ONE composite itself — no preview stands behind it. The
        # standing video is replaced by that composite's bytes and
        # the row records start AND end.
        locked = _run(history.lock_in_backdrop_adjust(
            "adjust-flow",
            BackdropAdjustPreviewRequest(
                offset_seconds=1.5, end_seconds=1.75,
                layout=BackdropAdjustLayoutRequest(
                    scale=0.5, x=0.0, y=0.0)),
            user_id=ANON, background_tasks=None))
        assert locked["offset_seconds"] == 1.5
        assert locked["end_seconds"] == 1.75
        assert locked["layout"] == {"scale": 0.5, "x": 0.0, "y": 0.0}
        assert _sha(standing) != standing_sha, (
            "lock-in replaces the standing video with the composite")
        locked_sha = _sha(standing)
        assert not candidate_file.exists(), (
            "the candidate seat is consumed by the lock-in")
        row = _run(api._fetch_one(
            "SELECT * FROM generations WHERE id = ?", ("adjust-flow",)))
        assert row["backdrop_demo_offset_seconds"] == 1.5
        assert row["backdrop_demo_end_seconds"] == 1.75

        reset = _run(history.reset_backdrop_adjust(
            "adjust-flow", user_id=ANON))
        assert reset["offset_seconds"] == 0
        assert reset["end_seconds"] is None
        assert reset["layout"] is None
        row = _run(api._fetch_one(
            "SELECT * FROM generations WHERE id = ?", ("adjust-flow",)))
        assert row["backdrop_demo_offset_seconds"] is None
        assert row["backdrop_demo_end_seconds"] is None
        assert row["backdrop_demo_layout"] is None
        # Reset does not re-make the video: the locked-in bytes stand.
        assert _sha(standing) == locked_sha

    def test_preview_refuses_a_place_render(self, api, tmp_path, _stub_matter):
        from fastapi import HTTPException
        from models import BackdropAdjustPreviewRequest
        history = self._handlers()
        self._seed(api, tmp_path, "adjust-place", backdrop_mode="place")
        with pytest.raises(HTTPException) as caught:
            _run(history.preview_backdrop_adjust(
                "adjust-place", BackdropAdjustPreviewRequest(),
                user_id=ANON, background_tasks=None))
        assert caught.value.status_code == 409
        assert caught.value.detail == api._BACKDROP_ADJUST_NOT_BACKDROP_ERROR

    def test_preview_refuses_a_render_whose_clip_was_not_kept(
            self, api, tmp_path, _stub_matter):
        from fastapi import HTTPException
        from models import BackdropAdjustPreviewRequest
        history = self._handlers()
        self._seed(api, tmp_path, "adjust-not-kept", kept=False)
        with pytest.raises(HTTPException) as caught:
            _run(history.preview_backdrop_adjust(
                "adjust-not-kept", BackdropAdjustPreviewRequest(),
                user_id=ANON, background_tasks=None))
        assert caught.value.status_code == 409
        assert caught.value.detail == api._BACKDROP_ADJUST_NOT_KEPT_ERROR

    def test_lock_in_composites_without_any_preview(
            self, api, tmp_path, _stub_matter):
        """Supersedes test_lock_in_without_a_preview_is_refused
        (Dec 7 2026): with the live preview in the panel there is
        no Preview press, so lock-in performs the composite itself
        from the settings it is handed — and the standing video
        honours the [start, end) window it records."""
        history = self._handlers()
        from models import BackdropAdjustPreviewRequest
        standing = self._seed(api, tmp_path, "adjust-direct")
        standing_sha = _sha(standing)
        locked = _run(history.lock_in_backdrop_adjust(
            "adjust-direct",
            BackdropAdjustPreviewRequest(
                offset_seconds=0.5, end_seconds=1.5),
            user_id=ANON, background_tasks=None))
        assert locked["offset_seconds"] == 0.5
        assert locked["end_seconds"] == 1.5
        assert _sha(standing) != standing_sha
        frames = _read_frames(standing, 12)
        assert len(frames) >= 12
        # The locked-in video opens on demo t=0.5 (frame 5) and,
        # past the window's 1.0s length, has looped back inside
        # the window (frame 6 at t=1.1, not the rotation's 16).
        assert _nearest_palette_index(_demo_patch(frames[0])) == 5
        assert _nearest_palette_index(_demo_patch(frames[11])) == 6
        row = _run(api._fetch_one(
            "SELECT * FROM generations WHERE id = ?", ("adjust-direct",)))
        assert row["backdrop_demo_offset_seconds"] == 0.5
        assert row["backdrop_demo_end_seconds"] == 1.5

    def test_lock_in_records_no_end_for_a_whole_demo_window(
            self, api, tmp_path, _stub_matter):
        history = self._handlers()
        from models import BackdropAdjustPreviewRequest
        self._seed(api, tmp_path, "adjust-whole-end")
        locked = _run(history.lock_in_backdrop_adjust(
            "adjust-whole-end",
            BackdropAdjustPreviewRequest(
                offset_seconds=0.0, end_seconds=2.0),
            user_id=ANON, background_tasks=None))
        assert locked["end_seconds"] is None
        row = _run(api._fetch_one(
            "SELECT * FROM generations WHERE id = ?", ("adjust-whole-end",)))
        assert row["backdrop_demo_end_seconds"] is None

    def test_lock_in_refuses_a_place_render(
            self, api, tmp_path, _stub_matter):
        from fastapi import HTTPException
        from models import BackdropAdjustPreviewRequest
        history = self._handlers()
        self._seed(api, tmp_path, "adjust-lock-place", backdrop_mode="place")
        with pytest.raises(HTTPException) as caught:
            _run(history.lock_in_backdrop_adjust(
                "adjust-lock-place", BackdropAdjustPreviewRequest(),
                user_id=ANON, background_tasks=None))
        assert caught.value.status_code == 409
        assert caught.value.detail == api._BACKDROP_ADJUST_NOT_BACKDROP_ERROR

    def test_lock_in_refuses_a_render_whose_clip_was_not_kept(
            self, api, tmp_path, _stub_matter):
        from fastapi import HTTPException
        from models import BackdropAdjustPreviewRequest
        history = self._handlers()
        self._seed(api, tmp_path, "adjust-lock-not-kept", kept=False)
        with pytest.raises(HTTPException) as caught:
            _run(history.lock_in_backdrop_adjust(
                "adjust-lock-not-kept", BackdropAdjustPreviewRequest(),
                user_id=ANON, background_tasks=None))
        assert caught.value.status_code == 409
        assert caught.value.detail == api._BACKDROP_ADJUST_NOT_KEPT_ERROR

    def test_a_gate_refusal_at_lock_in_keeps_the_standing_video(
            self, api, tmp_path, monkeypatch):
        from fastapi import HTTPException
        from models import BackdropAdjustPreviewRequest
        monkeypatch.setattr(matting, "FrameMatter", _FullMatter)
        history = self._handlers()
        standing = self._seed(api, tmp_path, "adjust-lock-gate")
        standing_sha = _sha(standing)
        with pytest.raises(HTTPException) as caught:
            _run(history.lock_in_backdrop_adjust(
                "adjust-lock-gate",
                BackdropAdjustPreviewRequest(offset_seconds=0.5),
                user_id=ANON, background_tasks=None))
        assert caught.value.status_code == 409
        assert caught.value.detail == overlays.CUTOUT_GATE_ERROR
        assert _sha(standing) == standing_sha
        row = _run(api._fetch_one(
            "SELECT * FROM generations WHERE id = ?", ("adjust-lock-gate",)))
        assert row["backdrop_demo_offset_seconds"] is None
        assert row["backdrop_demo_end_seconds"] is None

    def test_a_gate_refusal_keeps_the_standing_video_untouched(
            self, api, tmp_path, monkeypatch):
        monkeypatch.setattr(matting, "FrameMatter", _FullMatter)
        standing = self._seed(api, tmp_path, "adjust-gate")
        standing_sha = _sha(standing)
        job_id = _run(api._enqueue_backdrop_adjust_job(
            "adjust-gate", ANON, 0.5, None))
        job = _run(api._fetch_job(job_id))
        with pytest.raises(RuntimeError) as caught:
            _run(api._execute_backdrop_adjust_job(job))
        assert str(caught.value) == overlays.CUTOUT_GATE_ERROR
        assert _sha(standing) == standing_sha
        assert not (
            api.pipeline.VIDEOS_DIR
            / "adjust-gate.backdrop-candidate.mp4").exists()

    def test_the_preview_never_reaches_a_provider(
            self, api, tmp_path, _stub_matter, monkeypatch):
        """The tripwire: the provider's doors are nailed shut, and
        the whole preview still runs — the composite is local."""
        def nailed(*a, **k):
            raise AssertionError("a provider door was touched")

        monkeypatch.setattr(
            "server.provider_download_candidates", nailed)
        monkeypatch.setattr("server._download_generation_video", nailed)
        monkeypatch.setattr("server.ai_service.generate_video", nailed)
        history = self._handlers()
        from models import BackdropAdjustPreviewRequest
        self._seed(api, tmp_path, "adjust-tripwire")
        payload = _run(history.preview_backdrop_adjust(
            "adjust-tripwire",
            BackdropAdjustPreviewRequest(offset_seconds=0.5),
            user_id=ANON, background_tasks=None))
        assert payload["candidate"]["state"] == "ready", payload["candidate"]

    def test_the_composite_sources_carry_no_provider_calls(self):
        # The audit's own grep, case-sensitive: the composite path
        # names no provider, no model catalog and no HTTP client.
        for module_name in ("overlays", "matting"):
            source = (BACKEND_DIR / f"{module_name}.py").read_text()
            for pattern in ("heygen", "video_providers", "openrouter",
                            "requests.", "httpx"):
                assert pattern not in source, (module_name, pattern)
