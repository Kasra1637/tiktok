"""
Persist-a-completed-render rides the durable job queue (ADR 0120).

The gap this closes: poll_generation resolved a finished provider job by
persisting the clip inline. If the container died between the provider
finishing and the durable save landing, nothing recorded that the persist
was owed — the row sat at `generating` until the stranded sweep happened
to re-poll it. Now the completion branch enqueues a `persist_generation_clip`
job BEFORE attempting the work, claims it, and runs it; a restart leaves
the job in the table for the next process's sweep to drain.

These tests pin both halves with the persist itself stubbed (the pipeline
has its own suites): poll completes through the queue, and a job stranded
by a dead worker is drained by the sweep after its lease lapses.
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
    tmpdir = tempfile.mkdtemp(prefix="tiktok-persistjob-")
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


class TestPollPersistsThroughTheQueue:
    def test_poll_enqueues_claims_and_completes_a_persist_job(self, api, monkeypatch):
        async def main():
            await _insert_generation(api, "gen-poll-1")

            calls = []

            async def fake_persist(row, user_id, video_url=""):
                calls.append((row["id"], user_id, video_url))
                return ("https://storage.example/gen-poll-1.mp4", None, 10)

            async def fake_poll(job_id):
                return {"status": "completed",
                        "unsigned_urls": ["https://provider.example/v.mp4"]}

            monkeypatch.setattr("server._persist_generation_clip", fake_persist)
            monkeypatch.setattr("server.poll_video_job", fake_poll)
            # Post kit runs inline when background_tasks is None; keep this
            # test about the queue, not the kit writer.
            async def no_kit(background_tasks, generation_id, user_id):
                return None

            monkeypatch.setattr("server._schedule_post_kit", no_kit)

            # The poll runs the save it claimed inside its own request
            # (ADR 0395, superseding ADR 0138's detach): the answer it
            # returns IS the completed row, and the queue job stands
            # completed beside it — no BackgroundTasks carrier is run,
            # because none carries the save anymore.
            from starlette.background import BackgroundTasks

            tasks = BackgroundTasks()
            out = await api.poll_generation(
                "gen-poll-1", user_id=ANON, background_tasks=tasks
            )
            assert out["status"] == "completed"

            row = await _wait_for_row_status(api, "gen-poll-1", "completed")
            assert row["status"] == "completed"
            assert calls == [("gen-poll-1", ANON, "https://provider.example/v.mp4")]

            jobs = await api._fetch_all(
                "SELECT * FROM jobs WHERE kind = 'persist_generation_clip'"
            )
            assert len(jobs) == 1
            assert jobs[0]["status"] == "completed"
            assert jobs[0]["dedupe_key"] == "persist:gen-poll-1"

            out = await api.poll_generation("gen-poll-1", user_id=ANON)
            assert out["status"] == "completed"

        _run(main())


class TestPollRunsASlowPersistInsideTheRequest:
    def test_poll_holds_the_save_and_a_second_poll_answers_current_state(
        self, api, monkeypatch
    ):
        async def main():
            await _insert_generation(api, "gen-detach-1")

            started = asyncio.Event()
            release = asyncio.Event()
            calls = []

            async def slow_persist(row, user_id, video_url=""):
                calls.append(row["id"])
                started.set()
                await release.wait()
                return ("https://storage.example/gen-detach-1.mp4", None, 10)

            async def fake_poll(job_id):
                return {"status": "completed",
                        "unsigned_urls": ["https://provider.example/v.mp4"]}

            monkeypatch.setattr("server._persist_generation_clip", slow_persist)
            monkeypatch.setattr("server.poll_video_job", fake_poll)

            async def no_kit(background_tasks, generation_id, user_id):
                return None

            monkeypatch.setattr("server._schedule_post_kit", no_kit)

            # ADR 0138's freeze, inverted (ADR 0395): the detached save
            # was the starved one — post-response work on the deployed
            # service gets only a trickle of CPU between polls, so the
            # save crept for ten minutes and more. The poll now runs
            # the save inside its own request: the save starts with the
            # poll call itself (no BackgroundTasks carrier is run —
            # under the detach, `started` could only fire from inside
            # tasks()), and the poll answers when the save lands.
            from starlette.background import BackgroundTasks

            tasks = BackgroundTasks()
            running = asyncio.create_task(
                api.poll_generation(
                    "gen-detach-1", user_id=ANON, background_tasks=tasks
                )
            )
            await asyncio.wait_for(started.wait(), timeout=5)

            # A second poll while the save runs starts no second save:
            # the queue dedupe + the heartbeated live claim answer
            # "still generating" with the row's current state.
            out = await asyncio.wait_for(
                api.poll_generation("gen-detach-1", user_id=ANON), timeout=5
            )
            assert out["status"] == "generating"
            assert calls == ["gen-detach-1"]

            release.set()
            out = await asyncio.wait_for(running, timeout=5)
            assert out["status"] == "completed"
            row = await _wait_for_row_status(api, "gen-detach-1", "completed")
            assert row["status"] == "completed"

            out = await api.poll_generation("gen-detach-1", user_id=ANON)
            assert out["status"] == "completed"

        _run(main())


class TestSweepDrainsStrandedPersistJobs:
    def test_dead_workers_job_is_drained_after_its_lease_lapses(self, api, monkeypatch):
        async def main():
            await _insert_generation(api, "gen-stranded-1")

            # The completion was recorded, then the worker died mid-persist:
            # the job sits claimed under a lease that has already lapsed.
            job_id = await api._enqueue_persist_job(
                "gen-stranded-1", ANON, "https://provider.example/v.mp4"
            )
            claimed = await api._claim_job_by_id(job_id, "dead-worker", lease_seconds=0)
            assert claimed is not None

            async def fake_persist(row, user_id, video_url=""):
                return ("https://storage.example/gen-stranded-1.mp4", None, 10)

            monkeypatch.setattr("server._persist_generation_clip", fake_persist)

            async def no_kit(background_tasks, generation_id, user_id):
                return None

            monkeypatch.setattr("server._schedule_post_kit", no_kit)

            drained = await api._drain_pending_persist_jobs()
            assert drained == 1

            row = await api._fetch_one(
                "SELECT status, r2_url FROM generations WHERE id = 'gen-stranded-1'"
            )
            assert row["status"] == "completed"
            assert row["r2_url"] == "https://storage.example/gen-stranded-1.mp4"
            job = await api._fetch_job(job_id)
            assert job["status"] == "completed"
            assert job["attempts"] == 2  # the dead worker's claim + the drain's

        _run(main())


class TestPollReconcilesACompletedPersistOutcome:
    """A persist whose job completed — the outcome recorded on the job —
    but whose outcome never reached the row must not be re-run by the
    next poll (ADR 0179).

    The detached runner settles in two steps: _execute_claimed_persist_job
    completes the job WITH the outcome in its result, then the runner
    applies the outcome to the generation row. If the runner dies between
    the two, or the apply's write is refused at exactly that moment (ADR
    0083's outage), the finished save exists only in the job's result and
    nothing reconciled it: the row sat at `generating` while later polls
    re-ran the whole save from scratch — or, behind a live-looking claim,
    appeared to be saving long after the save had landed.
    """

    def test_poll_applies_the_recorded_outcome_instead_of_rerunning(self, api, monkeypatch):
        async def main():
            await _insert_generation(api, "gen-reconcile-1")

            calls = []

            async def fake_persist(row, user_id, video_url=""):
                calls.append(row["id"])
                return ("https://storage.example/gen-reconcile-1.mp4", None, 10)

            monkeypatch.setattr("server._persist_generation_clip", fake_persist)

            async def no_kit(background_tasks, generation_id, user_id):
                return None

            monkeypatch.setattr("server._schedule_post_kit", no_kit)

            # The dead runner's leavings, staged exactly as it left them:
            # this process's worker claimed the job and ran the save to
            # completion — the job recorded the outcome — and the outcome
            # never reached the row.
            job_id = await api._enqueue_persist_job(
                "gen-reconcile-1", ANON, "https://provider.example/v.mp4"
            )
            job = await api._claim_job_by_id(job_id, api._JOB_WORKER)
            assert job is not None
            outcome = await api._execute_claimed_persist_job(job)
            assert outcome[0] == "https://storage.example/gen-reconcile-1.mp4"
            assert calls == ["gen-reconcile-1"]
            job_row = await api._fetch_job(job_id)
            assert job_row["status"] == "completed"
            row = await api._fetch_one(
                "SELECT status FROM generations WHERE id = 'gen-reconcile-1'"
            )
            assert row["status"] == "generating"

            async def fake_poll(job_id):
                return {"status": "completed",
                        "unsigned_urls": ["https://provider.example/v.mp4"]}

            monkeypatch.setattr("server.poll_video_job", fake_poll)

            out = await api.poll_generation("gen-reconcile-1", user_id=ANON)
            assert out["status"] == "completed"
            # The finished save was applied from the job's record — the
            # pipeline did NOT run a second time for the same render.
            assert calls == ["gen-reconcile-1"]
            row = await api._fetch_one(
                "SELECT status, r2_url FROM generations WHERE id = 'gen-reconcile-1'"
            )
            assert row["status"] == "completed"
            assert row["r2_url"] == "https://storage.example/gen-reconcile-1.mp4"

        _run(main())


class TestPollReportsPersistInFlight:
    """The panel's third stage is the durable save (ADR 0170).

    'generating' covers two real phases — the provider rendering and,
    after it finishes, our save. The only honest signal for the save is
    the persist job itself, so the poll and list payloads carry
    persist_in_flight, true exactly while a persist job for the row is
    recorded or claimed and the row has not completed.
    """

    def test_poll_without_a_persist_job_reports_not_saving(self, api, monkeypatch):
        async def main():
            await _insert_generation(api, "gen-signal-1")

            async def fake_poll(job_id):
                return {"status": "in_progress"}

            monkeypatch.setattr("server.poll_video_job", fake_poll)

            out = await api.poll_generation("gen-signal-1", user_id=ANON)
            assert out["status"] == "generating"
            assert out["persist_in_flight"] is False

        _run(main())

    def test_poll_and_list_report_saving_while_the_persist_runs(self, api, monkeypatch):
        async def main():
            await _insert_generation(api, "gen-signal-2")

            started = asyncio.Event()
            release = asyncio.Event()

            async def slow_persist(row, user_id, video_url=""):
                started.set()
                await release.wait()
                return ("https://storage.example/gen-signal-2.mp4", None, 10)

            async def fake_poll(job_id):
                return {"status": "completed",
                        "unsigned_urls": ["https://provider.example/v.mp4"]}

            monkeypatch.setattr("server._persist_generation_clip", slow_persist)
            monkeypatch.setattr("server.poll_video_job", fake_poll)

            async def no_kit(background_tasks, generation_id, user_id):
                return None

            monkeypatch.setattr("server._schedule_post_kit", no_kit)

            from starlette.background import BackgroundTasks

            # The save runs inside the first poll's own request (ADR
            # 0395): the poll is started as a task and the persist is
            # underway inside it — no carrier is run to start it.
            tasks = BackgroundTasks()
            running = asyncio.create_task(
                api.poll_generation(
                    "gen-signal-2", user_id=ANON, background_tasks=tasks
                )
            )
            await asyncio.wait_for(started.wait(), timeout=5)

            # The provider is done; the save is the phase in flight, and
            # both payloads the panel reads must say so.
            out = await asyncio.wait_for(
                api.poll_generation("gen-signal-2", user_id=ANON), timeout=5
            )
            assert out["status"] == "generating"
            assert out["persist_in_flight"] is True

            listed = await api.list_generations(
                studio_project_id="", user_id=ANON
            )
            row = next(
                g for g in listed["generations"] if g["id"] == "gen-signal-2"
            )
            assert row["persist_in_flight"] is True

            release.set()
            out = await asyncio.wait_for(running, timeout=5)
            assert out["status"] == "completed"
            row = await _wait_for_row_status(api, "gen-signal-2", "completed")
            assert row["status"] == "completed"

            out = await api.poll_generation("gen-signal-2", user_id=ANON)
            assert out["status"] == "completed"
            assert out["persist_in_flight"] is False

        _run(main())
