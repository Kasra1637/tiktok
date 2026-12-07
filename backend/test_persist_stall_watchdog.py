"""
A claimed persist whose work stops progressing is recovered by the
poll itself (the stalled-save watchdog).

The live failure this closes (Kasra, Dec 6 2026): a finished render's
save sat for over ten minutes. The detached runner's heartbeat kept
the job's lease alive, so every poll was answered "still saving"
against the live claim — the heartbeat proves the holder's process
lives, not that the save is moving — and the panel's "Check again
now" was a bare re-poll, a no-op by construction while the claim
stood. The save eventually landed, very late, after a restart from
byte zero nobody ordered or announced.

The fix these tests pin: the pipeline stamps REAL progress on the job
(a phase crossing, bytes moving) apart from the heartbeat; a poll
that finds a claimed job whose lease lapsed, or whose progress has
been silent past the panel's own stuck budget while its holder still
heartbeats, releases the stale claim — guarded on the exact stale
stamp it read — and the standing queue path restarts the save from
the finished render (never a re-render). The poll that restarts one
says so on the row (`persist_restarted`), and every poll carries the
job's progress stamps (`persist_progress_at`, `persist_phase`) so
the page's saving clock reads the save's real state.

Its own module database, like the execution-bound suite: these tests
enqueue jobs of their own and the wiring suite counts the table.
"""
import asyncio
import importlib
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

ANON = "anonymous"
URL = "https://provider.example/v.mp4"


@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-persistwatch-")
    os.environ["TURSO_DATABASE_URL"] = ""
    os.environ["OPENROUTER_API_KEY"] = "test-key-not-real"
    os.environ["CLERK_JWKS_URL"] = ""
    if "server" in sys.modules:
        del sys.modules["server"]
    server = importlib.import_module("server")
    server.DB_PATH = Path(tmpdir) / "test.db"
    server.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    asyncio.run(server.init_db())
    try:
        yield server
    finally:
        sys.modules.pop("server", None)


def _run(coro):
    return asyncio.run(coro)


def _iso_ago(seconds):
    return (datetime.now(timezone.utc) - timedelta(seconds=seconds)).isoformat()


async def _insert_generation(api, generation_id, status="generating"):
    await api._execute(
        "INSERT INTO generations (id, user_id, status, openrouter_job_id, "
        "duration, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (generation_id, ANON, status, "job-123", 10,
         "2026-01-01T00:00:00+00:00", "2026-01-01T00:00:00+00:00"),
    )


async def _stage_claimed_persist(api, generation_id, *, lease_seconds=3600,
                                 progress_ago=None, phase="download",
                                 attempts=None):
    """A persist job claimed by another (dead or stalled) worker, with
    its progress stamp staged exactly as that worker left it."""
    job_id = await api._enqueue_persist_job(generation_id, ANON, URL)
    job = await api._claim_job_by_id(job_id, "other-worker",
                                     lease_seconds=lease_seconds)
    assert job is not None
    if progress_ago is not None:
        await api._execute(
            "UPDATE jobs SET progress_at = ?, progress_phase = ? WHERE id = ?",
            (_iso_ago(progress_ago), phase, job_id),
        )
    if attempts is not None:
        await api._execute(
            "UPDATE jobs SET attempts = ? WHERE id = ?", (attempts, job_id)
        )
    return job_id


def _stub_pipeline(api, monkeypatch, calls):
    async def fake_persist(row, user_id, video_url=""):
        calls.append(row["id"])
        return (f"https://storage.example/{row['id']}.mp4", None, 10)

    async def fake_poll(job_id):
        return {"status": "completed", "unsigned_urls": [URL]}

    async def no_kit(background_tasks, generation_id, user_id):
        return None

    monkeypatch.setattr("server._persist_generation_clip", fake_persist)
    monkeypatch.setattr("server.poll_video_job", fake_poll)
    monkeypatch.setattr("server._schedule_post_kit", no_kit)


class TestStalledClaimRecoveredByPoll:
    def test_poll_restarts_a_save_whose_progress_went_silent(self, api, monkeypatch):
        async def main():
            await _insert_generation(api, "gen-stall-1")
            # The holder still heartbeats (its lease is live for an
            # hour) but the save itself has not progressed for longer
            # than the panel's stuck budget: the heartbeat is not
            # progress, and the claim must not shield the stall.
            job_id = await _stage_claimed_persist(
                api, "gen-stall-1", lease_seconds=3600, progress_ago=700)
            calls = []
            _stub_pipeline(api, monkeypatch, calls)

            from starlette.background import BackgroundTasks

            tasks = BackgroundTasks()
            out = await api.poll_generation(
                "gen-stall-1", user_id=ANON, background_tasks=tasks)
            # The poll that recovers the save says so. Since ADR
            # 0395 the poll runs the save inside its own request —
            # a restarted save too — so this answer is the landed
            # save itself, where the detach era answered with the
            # still-saving row and ran the restart behind it; the
            # restart flag rides the answer either way.
            assert out["status"] == "completed"
            assert out["persist_in_flight"] is False
            assert out["persist_restarted"] is True

            await tasks()
            row = await api._fetch_one(
                "SELECT status, r2_url FROM generations WHERE id = 'gen-stall-1'")
            assert row["status"] == "completed"
            assert row["r2_url"] == "https://storage.example/gen-stall-1.mp4"
            # The save restarted from the finished render — the
            # pipeline ran once, and no new render was ever submitted.
            assert calls == ["gen-stall-1"]
            job = await api._fetch_job(job_id)
            assert job["status"] == "completed"

        _run(main())

    def test_poll_leaves_a_progressing_save_alone(self, api, monkeypatch):
        async def main():
            await _insert_generation(api, "gen-stall-2")
            # A live claim whose progress stamp is fresh: the save is
            # moving, and a poll must not break its claim or start a
            # second save beside it.
            await _stage_claimed_persist(
                api, "gen-stall-2", lease_seconds=3600, progress_ago=5)
            calls = []
            _stub_pipeline(api, monkeypatch, calls)

            out = await api.poll_generation("gen-stall-2", user_id=ANON)
            assert out["status"] == "generating"
            assert out["persist_in_flight"] is True
            assert not out["persist_restarted"]
            assert calls == []
            row = await api._fetch_one(
                "SELECT status FROM generations WHERE id = 'gen-stall-2'")
            assert row["status"] == "generating"

        _run(main())

    def test_poll_does_not_break_a_composite_in_its_long_phase(self, api, monkeypatch):
        async def main():
            await _insert_generation(api, "gen-stall-3")
            # The backdrop composite is one long bounded step with no
            # stamp inside it; its silence is not a stall. The
            # execution bound, not the watchdog, governs it.
            await _stage_claimed_persist(
                api, "gen-stall-3", lease_seconds=3600, progress_ago=1500,
                phase="composite")
            calls = []
            _stub_pipeline(api, monkeypatch, calls)

            out = await api.poll_generation("gen-stall-3", user_id=ANON)
            assert out["status"] == "generating"
            assert not out["persist_restarted"]
            assert calls == []

        _run(main())

    def test_poll_recovers_a_composite_whose_holder_died(self, api, monkeypatch):
        async def main():
            await _insert_generation(api, "gen-stall-4")
            # The composite exemption covers silence, not death: a
            # lapsed lease is the holder's death certificate whatever
            # phase it died in.
            await _stage_claimed_persist(
                api, "gen-stall-4", lease_seconds=0, progress_ago=1500,
                phase="composite")
            calls = []
            _stub_pipeline(api, monkeypatch, calls)

            from starlette.background import BackgroundTasks

            tasks = BackgroundTasks()
            out = await api.poll_generation(
                "gen-stall-4", user_id=ANON, background_tasks=tasks)
            # The recovery lands inside this poll's own request
            # (ADR 0395), so the answer is the completed save, with
            # the restart flag riding it.
            assert out["status"] == "completed"
            assert out["persist_restarted"] is True
            await tasks()
            row = await api._fetch_one(
                "SELECT status FROM generations WHERE id = 'gen-stall-4'")
            assert row["status"] == "completed"
            assert calls == ["gen-stall-4"]

        _run(main())

    def test_watchdog_stops_breaking_claims_past_the_attempt_budget(self, api, monkeypatch):
        async def main():
            await _insert_generation(api, "gen-stall-5")
            # A job that has already been claimed more often than its
            # failure budget is left to the execution bound and the
            # fail/park path, which name the error on the row — the
            # watchdog must not turn it into an endless break/reclaim
            # loop behind the panel's polls.
            await _stage_claimed_persist(
                api, "gen-stall-5", lease_seconds=3600, progress_ago=700,
                attempts=4)
            calls = []
            _stub_pipeline(api, monkeypatch, calls)

            out = await api.poll_generation("gen-stall-5", user_id=ANON)
            assert out["status"] == "generating"
            assert not out["persist_restarted"]
            assert calls == []

        _run(main())


class TestExecutionStampsProgress:
    def test_the_pipeline_progress_callback_stamps_the_job(self, api, monkeypatch):
        async def main():
            await _insert_generation(api, "gen-stamp-1")
            job_id = await api._enqueue_persist_job("gen-stamp-1", ANON, URL)
            job = await api._claim_job_by_id(job_id, api._JOB_WORKER)
            assert job is not None

            async def stamping_persist(row, user_id, video_url=""):
                # What the real pipeline does at each phase crossing:
                # note progress through the execution's own channel.
                await api._note_persist_progress("download")
                return ("https://storage.example/gen-stamp-1.mp4", None, 10)

            monkeypatch.setattr("server._persist_generation_clip", stamping_persist)
            outcome = await api._execute_claimed_persist_job(job)
            assert outcome[0] == "https://storage.example/gen-stamp-1.mp4"
            job_after = await api._fetch_job(job_id)
            assert job_after["progress_phase"] == "download"
            assert job_after["progress_at"]

        _run(main())

    def test_the_downloader_stamps_progress_while_bytes_move(self, api, monkeypatch):
        async def main():
            stamps = []

            async def recorder(phase):
                stamps.append(phase)

            class _FakeResp:
                def raise_for_status(self):
                    pass

                async def aiter_bytes(self):
                    for _ in range(5):
                        await asyncio.sleep(0.01)
                        yield b"x" * 1024

            class _FakeStream:
                async def __aenter__(self):
                    return _FakeResp()

                async def __aexit__(self, *exc):
                    return False

            class _FakeClient:
                def __init__(self, *a, **k):
                    pass

                async def __aenter__(self):
                    return self

                async def __aexit__(self, *exc):
                    return False

                def stream(self, method, url):
                    return _FakeStream()

            monkeypatch.setattr("server.httpx.AsyncClient", _FakeClient)
            monkeypatch.setattr(
                "server._PERSIST_PROGRESS_STAMP_SECONDS", 0, raising=False)

            token = api._persist_progress_callback.set(recorder)
            try:
                # The bytes are not a usable MP4, so the download
                # itself fails its gate — what this pins is that
                # progress was stamped while the bytes were moving,
                # which is what keeps a long honest download from
                # ever reading as stalled.
                await api._download_generation_video(URL, "gen-stamp-dl")
            finally:
                api._persist_progress_callback.reset(token)
            assert stamps.count("download") >= 2

        _run(main())
