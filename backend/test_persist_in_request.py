"""
The save runs inside the poll that noticed the finish (ADR 0395).

The delay this closes: the poll handed the claimed save to a
BackgroundTask (ADR 0138's detach), and on the deployed service —
Cloud Run on request-based billing — a container gets meaningful CPU
only while a request is in flight, so the detached save crept between
the panel's polls and a plain save took ten minutes and more to land,
then completed whole. The Dec 5 2026 freeze had the same shape (a
17m46s save, no single hanging step): the work was never hung, it was
starved. So the poll runs the save inside its own request again, with
the two protections the inline era lacked: the execution heartbeats
its lease (the inline path and the startup drain ran claimed
executions bare), and it is shielded from its caller's death, so a
client that gives up anyway cannot take the save down with it.

The same round convicts a second fault the hunt found in the save
itself: an execution cut after its download landed and before its
processing finished left the RAW render standing at the clip's path,
and the next execution read "standing copy" as "finished copy" and
uploaded the raw file while the row still credited the trim. The
encode block now leaves a processing marker beside the clip; a
standing copy is processed unless the marker proves it was.

These tests pin all three behaviors with the pipeline stubbed at its
seams. The classes live in their own file for the wiring suite's
reason: its module database is shared per worker process under
xdist, and these tests keep their own.
"""
import asyncio
import importlib
import os
import sys
import tempfile
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

ANON = "anonymous"


@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-persistreq-")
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
    server.pipeline.ASSETS_DIR = server.pipeline.STORAGE_DIR / "assets"
    server.pipeline.VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
    server.pipeline.ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    asyncio.run(server.init_db())
    try:
        yield server
    finally:
        sys.modules.pop("server", None)


def _run(coro):
    return asyncio.run(coro)


async def _insert_generation(api, generation_id, status="generating"):
    await api._execute(
        "INSERT INTO generations (id, user_id, status, openrouter_job_id, "
        "duration, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (generation_id, ANON, status, "job-123", 10,
         "2026-01-01T00:00:00+00:00", "2026-01-01T00:00:00+00:00"),
    )


async def _wait_for_row_status(api, generation_id, status, tries=100):
    row = None
    for _ in range(tries):
        row = await api._fetch_one(
            "SELECT status FROM generations WHERE id = ?", (generation_id,)
        )
        if row and row["status"] == status:
            return row
        await asyncio.sleep(0.05)
    return row


async def _no_kit(background_tasks, generation_id, user_id):
    return None


class TestInlinePersistHeartbeats:
    def test_inline_execution_heartbeats_its_lease(self, api, monkeypatch):
        async def main():
            await _insert_generation(api, "gen-inline-hb-1")

            async def slow_persist(row, user_id, video_url=""):
                await asyncio.sleep(0.6)
                return ("https://storage.example/gen-inline-hb-1.mp4", None, 10)

            monkeypatch.setattr("server._persist_generation_clip", slow_persist)
            monkeypatch.setattr(
                "server._PERSIST_EXECUTION_LIMIT_SECONDS", 30, raising=False
            )
            monkeypatch.setattr(
                "server._PERSIST_HEARTBEAT_SECONDS", 0.05, raising=False
            )
            monkeypatch.setattr("server._schedule_post_kit", _no_kit)

            # The inline queue path ran its claimed execution bare: the
            # lease was set once at the claim and never moved, so a save
            # outliving the 300s lease on this seat could be re-claimed
            # mid-flight and run twice. Every seat heartbeats now.
            running = asyncio.create_task(
                api._persist_via_queue(
                    "gen-inline-hb-1", ANON, "https://provider.example/v.mp4"
                )
            )
            leases = set()
            while not running.done():
                job = await api._fetch_one(
                    "SELECT lease_expires_at FROM jobs WHERE dedupe_key = ?",
                    ("persist:gen-inline-hb-1",),
                )
                if job and job["lease_expires_at"]:
                    leases.add(job["lease_expires_at"])
                await asyncio.sleep(0.02)
            outcome = await running
            assert outcome is not None
            assert len(leases) >= 2, "the inline execution never heartbeated"

            row = await api._fetch_one(
                "SELECT status, r2_url FROM generations WHERE id = 'gen-inline-hb-1'"
            )
            assert row["status"] == "completed"
            assert row["r2_url"] == "https://storage.example/gen-inline-hb-1.mp4"

        _run(main())


class TestInlinePersistSurvivesItsCaller:
    def test_cancelling_the_caller_does_not_kill_the_save(self, api, monkeypatch):
        async def main():
            await _insert_generation(api, "gen-shield-1")

            started = asyncio.Event()
            release = asyncio.Event()

            async def gated_persist(row, user_id, video_url=""):
                started.set()
                await release.wait()
                return ("https://storage.example/gen-shield-1.mp4", None, 10)

            monkeypatch.setattr("server._persist_generation_clip", gated_persist)
            monkeypatch.setattr(
                "server._PERSIST_EXECUTION_LIMIT_SECONDS", 30, raising=False
            )
            monkeypatch.setattr("server._schedule_post_kit", _no_kit)

            # The client gives up mid-save (its own timeout, a closed
            # tab): the awaiting request is cancelled. Before the
            # shield, the cancellation fell straight into the save and
            # killed it — the job failed back to the queue and the
            # whole save started over under the next claim. Now the
            # caller is answered with the row's current state (None,
            # as when another worker holds the job) and the save runs
            # on in this process and applies its own outcome.
            caller = asyncio.create_task(
                api._persist_via_queue(
                    "gen-shield-1", ANON, "https://provider.example/v.mp4"
                )
            )
            await asyncio.wait_for(started.wait(), timeout=5)
            caller.cancel()
            result = await caller
            assert result is None

            release.set()
            row = await _wait_for_row_status(api, "gen-shield-1", "completed")
            assert row["status"] == "completed"
            row = await api._fetch_one(
                "SELECT r2_url FROM generations WHERE id = 'gen-shield-1'"
            )
            assert row["r2_url"] == "https://storage.example/gen-shield-1.mp4"
            job = await api._fetch_one(
                "SELECT status FROM jobs WHERE dedupe_key = 'persist:gen-shield-1'"
            )
            assert job["status"] == "completed"

        _run(main())


def _clip_row(generation_id, status="generating"):
    return {
        "id": generation_id,
        "user_id": ANON,
        "status": status,
        "trim_to_seconds": 5,
        "requested_duration": 0,
        "duration": 10,
        "model": "",
        "camera_setup": "fixed",
        "backdrop_mode": "",
        "studio_project_id": "",
        "r2_url": "",
        "video_url": "",
        "openrouter_job_id": "job-123",
    }


class TestProcessingWitness:
    """The standing-copy rule, with the encode seats stubbed to record.

    The row asks for a 5s trim of a 10s render: on the unfixed code a
    standing copy skipped the whole processing block yet the outcome
    still credited the trim — the founder was delivered the raw render
    at its full length wearing the finished save's bookkeeping.
    """

    def _stub_pipeline(self, api, monkeypatch):
        calls = {"trim": 0, "rescale": 0, "upload": 0}

        async def fake_trim(path, seconds):
            calls["trim"] += 1
            return path

        async def fake_rescale(path, timeout=600):
            calls["rescale"] += 1
            return path, []

        async def fake_sharpness(path):
            return None  # unmeasurable: delivered, as before

        def fake_upload(user_id, generation_id, path):
            calls["upload"] += 1
            return f"https://storage.example/{generation_id}.mp4"

        monkeypatch.setattr(
            "server.storage_service.is_usable_video", lambda path: True
        )
        monkeypatch.setattr("server.pipeline.replace_with_trimmed", fake_trim)
        monkeypatch.setattr("server.overlays.rescale_to_canvas", fake_rescale)
        monkeypatch.setattr("server.pipeline.clip_sharpness", fake_sharpness)
        monkeypatch.setattr("server.storage_service.upload_video", fake_upload)
        return calls

    def test_standing_raw_download_is_processed_not_uploaded_raw(
        self, api, monkeypatch
    ):
        async def main():
            gid = "gen-witness-raw-1"
            # The earlier execution's download, standing at the clip's
            # path; no marker — its processing never landed.
            (api.pipeline.VIDEOS_DIR / f"{gid}.mp4").write_bytes(b"raw")
            calls = self._stub_pipeline(api, monkeypatch)

            stored_url, storage_error, delivered = (
                await api._persist_generation_clip(_clip_row(gid), ANON, "")
            )
            # The standing bytes are processed where they stand: no
            # re-download (the download seats are not stubbed — any
            # attempt would fail the save), no new render.
            assert calls["trim"] == 1
            assert calls["rescale"] == 1
            assert calls["upload"] == 1
            assert stored_url == f"https://storage.example/{gid}.mp4"
            # The credited length is now the truth: the trim ran.
            assert delivered == 5
            # And the block left its witness for the next execution.
            assert api._processing_marker_path(gid).exists()

        _run(main())

    def test_standing_processed_clip_is_not_processed_twice(
        self, api, monkeypatch
    ):
        async def main():
            gid = "gen-witness-done-1"
            (api.pipeline.VIDEOS_DIR / f"{gid}.mp4").write_bytes(b"finished")
            row = _clip_row(gid)
            api._write_processing_marker(
                gid, api._processing_fingerprint(row, None)
            )
            calls = self._stub_pipeline(api, monkeypatch)

            stored_url, storage_error, delivered = (
                await api._persist_generation_clip(row, ANON, "")
            )
            # A pure upload retry: the finished processing stands, only
            # the upload runs again — a second trim or zoom on the
            # canonical clip is the outcome this refuses.
            assert calls["trim"] == 0
            assert calls["rescale"] == 0
            assert calls["upload"] == 1
            assert stored_url == f"https://storage.example/{gid}.mp4"
            assert delivered == 5

        _run(main())

    def test_delivered_rows_standing_clip_is_never_reprocessed(
        self, api, monkeypatch
    ):
        async def main():
            gid = "gen-witness-legacy-1"
            (api.pipeline.VIDEOS_DIR / f"{gid}.mp4").write_bytes(b"delivered")
            calls = self._stub_pipeline(api, monkeypatch)

            # A row that already delivered, from before the witness
            # existed: no marker stands, and none is needed — its
            # standing copy IS its delivered video, so a storage retry
            # uploads it untouched exactly as it always has.
            stored_url, storage_error, delivered = (
                await api._persist_generation_clip(
                    _clip_row(gid, status="completed"), ANON, ""
                )
            )
            assert calls["trim"] == 0
            assert calls["rescale"] == 0
            assert calls["upload"] == 1
            assert stored_url == f"https://storage.example/{gid}.mp4"

        _run(main())
