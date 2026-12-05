"""
The durable save's combined pass (Dec 5 2026, Kasra's order).

The complaint: the panel says "Your render is finished. The save is
just slow." and the finished video takes minutes to stand in History.
The trace: `_persist_generation_clip` ran the save as three full
encodes in a row — the model's head cut, the camera move, the canvas
rescale — each decoding and re-encoding every frame the previous one
had just written, all of it serial, all of it after the provider had
already finished. Measured on a 15s 768p render on the bench: head
cut ~7s, camera move ~94s, canvas rescale ~13s, ~109s end to end for
the processing block alone.

The fix under test: when nothing stands between the three steps, they
run as ONE encode (overlays.apply_move_and_canvas) — the head cut as
the pass's input seek, the move's own geq graph unchanged, the canvas
fit chain unchanged, the rescale's encode settings (the save's final
encode today). A failure of the combined pass falls back to the
sequential steps, untouched. These tests pin: the combined argv
carries the standing filters and settings verbatim; the persist takes
the combined pass when it can and the sequential steps when it
cannot or when the pass refuses; and a real combined encode matches
the sequential chain's output (same canvas, same delivered length,
the move landing at the same second with the same geometry).
"""
import asyncio
import importlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import overlays  # noqa: E402
import pipeline  # noqa: E402

FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")
needs_ffmpeg = pytest.mark.skipif(
    not (FFMPEG and FFPROBE), reason="ffmpeg/ffprobe not on PATH"
)


@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-savespeed-")
    os.environ["TURSO_DATABASE_URL"] = ""
    os.environ["OPENROUTER_API_KEY"] = "test-key-not-real"
    os.environ["CLERK_JWKS_URL"] = ""
    if "server" in sys.modules:
        del sys.modules["server"]
    server = importlib.import_module("server")
    server.DB_PATH = Path(tmpdir) / "test.db"
    server.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    server.pipeline.STORAGE_DIR = Path(tmpdir) / "storage"
    server.pipeline.VIDEOS_DIR = server.pipeline.STORAGE_DIR / "videos"
    server.pipeline.VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
    asyncio.run(server.init_db())
    yield server
    sys.modules.pop("server", None)


def provider_row(**overrides):
    row = {
        "id": "gen-save-1",
        "video_url": "https://cdn.example/stored.mp4",
        "openrouter_job_id": "job-save-1",
        "segment_role": "primary",
        "r2_url": "",
        "model": "heygen-video-1",
        "duration": 15,
        "trim_to_seconds": 0,
        "camera_setup": "handheld",
        "studio_project_id": "proj-save",
    }
    row.update(overrides)
    return row


class TestCombinedCommand:
    """The combined argv: standing filters and settings, verbatim."""

    def test_the_move_graph_is_the_standalone_seats_own(self):
        standalone = overlays.build_camera_move_command(
            Path("a.mp4"), Path("b.mp4"), 2.1, 14.8)
        combined = overlays.build_move_canvas_command(
            Path("a.mp4"), Path("b.mp4"), 2.1, 14.8, head_offset=0.2)
        move_graph = standalone[standalone.index("-filter_complex") + 1]
        combined_graph = combined[combined.index("-filter_complex") + 1]
        # The same geq graph, relabelled once so the canvas chain can
        # take its output — the zoom's math is not re-derived here.
        assert move_graph.replace("[outv]", "[moved]") in combined_graph
        # And the canvas fit chain follows it, unchanged.
        assert ";".join(overlays.canvas_fit_chain("moved", "outv")) in combined_graph

    def test_the_final_encode_is_the_rescales_own_settings(self):
        combined = overlays.build_move_canvas_command(
            Path("a.mp4"), Path("b.mp4"), 2.1, 14.8, head_offset=0.2)
        assert combined[combined.index("-preset") + 1] == "veryfast"
        assert combined[combined.index("-crf") + 1] == "20"
        assert combined[combined.index("-pix_fmt") + 1] == "yuv420p"
        assert "+faststart" in combined
        # The standalone move still encodes at its own medium preset:
        # the refactor that shared the graph did not move its settings.
        standalone = overlays.build_camera_move_command(
            Path("a.mp4"), Path("b.mp4"), 2.1, 14.8)
        assert standalone[standalone.index("-preset") + 1] == "medium"

    def test_the_head_cut_is_an_input_seek(self):
        combined = overlays.build_move_canvas_command(
            Path("a.mp4"), Path("b.mp4"), 2.1, 14.8, head_offset=0.2)
        # Before -i, so the graph sees the post-cut timeline and the
        # move starts at the same delivered second as the sequential
        # chain's move, which runs on the already-cut file.
        assert combined.index("-ss") < combined.index("-i")
        assert combined[combined.index("-ss") + 1] == "0.2"
        # The move graph's bound rides as -t, as the standalone carries it.
        assert combined[combined.index("-t") + 1] == "14.8"

    def test_no_head_no_seek_and_no_move_no_bound(self):
        combined = overlays.build_move_canvas_command(
            Path("a.mp4"), Path("b.mp4"), None, 14.8)
        assert "-ss" not in combined
        assert "-t" not in combined
        graph = combined[combined.index("-filter_complex") + 1]
        assert graph == ";".join(overlays.canvas_fit_chain("0:v", "outv"))


@needs_ffmpeg
class TestCombinedPassReal:
    """A real combined encode against the sequential chain's output."""

    def _clip(self, tmp_path, seconds=4):
        src = tmp_path / "src.mp4"
        subprocess.run(
            [FFMPEG, "-y", "-v", "error", "-f", "lavfi",
             "-i", f"testsrc=size=480x854:rate=30:duration={seconds}",
             "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
             "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", str(src)],
            check=True)
        return src

    def _frame(self, path, at, out):
        import numpy as np
        from PIL import Image
        subprocess.run(
            [FFMPEG, "-y", "-v", "error", "-ss", str(at), "-i", str(path),
             "-frames:v", "1", "-vf", "scale=270:480", str(out)], check=True)
        return np.asarray(Image.open(out).convert("L"), dtype=np.float32)

    def test_combined_matches_the_sequential_chain(self, tmp_path):
        import numpy as np
        src = self._clip(tmp_path)

        sequential = tmp_path / "seq.mp4"
        shutil.copy(src, sequential)
        asyncio.run(pipeline.replace_with_head_trimmed(sequential, 0.2))
        overlays.apply_camera_move_sync(sequential, 1.4)
        overlays.rescale_to_canvas_sync(sequential)

        combined = tmp_path / "combined.mp4"
        shutil.copy(src, combined)
        out, warnings = overlays.apply_move_and_canvas_sync(
            combined, 1.4, head_offset=0.2)
        assert out == combined, warnings

        plain = tmp_path / "plain.mp4"
        shutil.copy(src, plain)
        asyncio.run(pipeline.replace_with_head_trimmed(plain, 0.2))
        overlays.rescale_to_canvas_sync(plain)

        assert overlays.probe_video_dims(combined) == (1080, 1920)
        assert overlays.probe_duration(combined) == pytest.approx(
            overlays.probe_duration(sequential), abs=0.15)

        def mad(a, b):
            return float(np.abs(a - b).mean())

        # Before the beat: no zoom anywhere, and the two chains agree.
        seq_pre = self._frame(sequential, 0.7, tmp_path / "s_pre.png")
        com_pre = self._frame(combined, 0.7, tmp_path / "c_pre.png")
        assert mad(seq_pre, com_pre) < 2.0
        # After the beat: the combined move lands where the sequential
        # move lands — and it is a real zoom, not the unmoved frame.
        seq_post = self._frame(sequential, 3.0, tmp_path / "s_post.png")
        com_post = self._frame(combined, 3.0, tmp_path / "c_post.png")
        plain_post = self._frame(plain, 3.0, tmp_path / "p_post.png")
        assert mad(seq_post, com_post) < 2.0
        assert mad(plain_post, com_post) > 5.0

    def test_a_move_with_no_room_is_skipped_not_refused(self, tmp_path):
        src = self._clip(tmp_path, seconds=2)
        out, warnings = overlays.apply_move_and_canvas_sync(
            src, 1.9, head_offset=0.2)
        # 1.9s has no room on either side inside a 1.8s remainder: the
        # pass still lands the head cut and the canvas, unzoomed —
        # the standalone seat's skip, not a failure.
        assert out == src, warnings
        assert overlays.probe_video_dims(src) == (1080, 1920)
        assert overlays.probe_duration(src) == pytest.approx(1.8, abs=0.15)

    def test_a_missing_clip_is_refused_softly(self, tmp_path):
        out, warnings = overlays.apply_move_and_canvas_sync(
            tmp_path / "gone.mp4", 1.0, head_offset=0.2)
        assert out is None
        assert warnings


class TestPersistTakesTheCombinedPass:
    """The persist's seat choice, with the processing steps stubbed."""

    def _persist(self, api, monkeypatch, tmp_path, row, composed_result,
                 project_hook=3):
        downloaded = tmp_path / "dl.mp4"
        calls = {"composed": [], "sequential": []}

        async def fake_download(url, generation_id):
            downloaded.write_bytes(b"x")
            return str(downloaded), None

        async def fake_composed(path, at, head_offset=0.0):
            calls["composed"].append((Path(path).name, at, head_offset))
            if composed_result is None:
                return None, ["combined pass refused in the stub"]
            return Path(path), []

        async def fake_head_trim(path, offset):
            calls["sequential"].append("head")
            return Path(path)

        async def fake_move(path, at):
            calls["sequential"].append("move")
            return Path(path), []

        async def fake_rescale(path):
            calls["sequential"].append("rescale")
            return Path(path), []

        monkeypatch.setattr(api, "_download_generation_video", fake_download)
        monkeypatch.setattr(api.overlays, "apply_move_and_canvas", fake_composed)
        monkeypatch.setattr(api.overlays, "apply_camera_move", fake_move)
        monkeypatch.setattr(api.overlays, "rescale_to_canvas", fake_rescale)
        monkeypatch.setattr(
            api.pipeline, "replace_with_head_trimmed", fake_head_trim)
        monkeypatch.setattr(api.storage_service, "is_configured", lambda: False)
        monkeypatch.setattr(
            api.storage_service, "is_usable_video", lambda path: False)
        monkeypatch.setattr(
            api.storage_service, "upload_video",
            lambda *args, **kwargs: "https://cdn.example/saved.mp4")
        if project_hook is not None:
            asyncio.run(api._execute(
                "INSERT INTO studio_projects (id, hook_seconds) VALUES (?, ?)",
                (row["studio_project_id"], project_hook)))
        stored, error, delivered = asyncio.run(
            api._persist_generation_clip(row, "anonymous"))
        return stored, error, delivered, calls

    def test_the_combined_pass_replaces_the_three_encodes(
            self, api, monkeypatch, tmp_path):
        row = provider_row(id="gen-save-combined", studio_project_id="proj-save-a")
        stored, error, delivered, calls = self._persist(
            api, monkeypatch, tmp_path, row, composed_result=True)
        assert not error
        assert stored == "https://cdn.example/saved.mp4"
        # One combined call: the move at 70% of the 3s hook, the HeyGen
        # head cut riding as its seek. No sequential encode ran.
        assert calls["composed"] == [("dl.mp4", pytest.approx(2.1), 0.2)]
        assert calls["sequential"] == []
        # The delivered length still loses the head cut's 0.2s.
        assert delivered == 14

    def test_a_refused_combined_pass_falls_back_to_the_sequence(
            self, api, monkeypatch, tmp_path):
        row = provider_row(id="gen-save-fallback", studio_project_id="proj-save-b")
        stored, error, delivered, calls = self._persist(
            api, monkeypatch, tmp_path, row, composed_result=None)
        assert not error
        assert stored == "https://cdn.example/saved.mp4"
        assert len(calls["composed"]) == 1
        # Today's chain, in today's order (ADR 0192's pin included).
        assert calls["sequential"] == ["head", "move", "rescale"]
        assert delivered == 14

    def test_a_backdrop_row_never_takes_the_combined_pass(
            self, api, monkeypatch, tmp_path):
        row = provider_row(
            id="gen-save-backdrop", studio_project_id="proj-save-c", backdrop_mode="demo",
            backdrop_demo_asset_id="asset-1")

        async def fake_composite(row_, user_id, path):
            return Path(path), None

        monkeypatch.setattr(api, "_composite_demo_backdrop", fake_composite)
        stored, error, delivered, calls = self._persist(
            api, monkeypatch, tmp_path, row, composed_result=True)
        assert stored == "https://cdn.example/saved.mp4"
        assert calls["composed"] == []

    def test_a_plain_rescale_row_never_takes_the_combined_pass(
            self, api, monkeypatch, tmp_path):
        # No head cut on this model and a fixed camera: the rescale is
        # already a single encode, so there is nothing to combine.
        row = provider_row(
            id="gen-save-plain", studio_project_id="proj-save-d", model="minimax-h3", camera_setup="fixed")
        stored, error, delivered, calls = self._persist(
            api, monkeypatch, tmp_path, row, composed_result=True)
        assert stored == "https://cdn.example/saved.mp4"
        assert calls["composed"] == []
        assert calls["sequential"] == ["rescale"]
