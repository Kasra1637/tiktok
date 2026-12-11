"""
Bulk delete in History removes a founder's picked renders in one
call, with exactly single delete's semantics per item.

Single delete (DELETE /generations/{id}) is the contract this round
extends: the generations row goes, its video_assets and video_verdicts
rows go with it, the R2 video and poster objects go, and the local
.mp4 and poster files go — file failures are best-effort and never
fail the delete. What it spares matters as much: the studio project
the render came from is untouched, and the dated performance
snapshots stay (a record that outlives the row). Nothing about a
render being a project's latest blocks the delete. A render that is
missing, or belongs to someone else, is a 404 per item. The bulk
endpoint loops that same helper, so a batch reports per item:
deleted, or failed with the same reason single delete would have
raised. An empty selection is refused whole, before anything is
touched.
"""
import asyncio
import importlib
import os
import sys
import tempfile
import uuid
from pathlib import Path

import pytest
from fastapi import HTTPException

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

ANON = "anonymous"
OTHER = "someone-else"


def _run(coro):
    return asyncio.run(coro)


@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-history-bulkdel-")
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

    original_dirs = (
        server.pipeline.VIDEOS_DIR, server.pipeline.GENERATED_DIR,
        server.posters.POSTERS_DIR,
    )
    server.pipeline.VIDEOS_DIR = Path(tmpdir) / "videos"
    server.pipeline.GENERATED_DIR = Path(tmpdir) / "generated"
    server.posters.POSTERS_DIR = Path(tmpdir) / "posters"
    for d in (server.pipeline.VIDEOS_DIR, server.pipeline.GENERATED_DIR,
              server.posters.POSTERS_DIR):
        d.mkdir(parents=True, exist_ok=True)

    asyncio.run(server.init_db())
    try:
        yield server
    finally:
        (server.pipeline.VIDEOS_DIR, server.pipeline.GENERATED_DIR,
         server.posters.POSTERS_DIR) = original_dirs
        sys.modules.pop("server", None)


def _insert_generation(api, user_id=ANON, project_id=None):
    from models import now_iso

    generation_id = str(uuid.uuid4())
    now = now_iso()
    _run(api._execute(
        "INSERT INTO generations (id, user_id, studio_project_id, status,"
        " created_at, updated_at) VALUES (?, ?, ?, 'completed', ?, ?)",
        (generation_id, user_id, project_id, now, now),
    ))
    return generation_id


def _history_ids(api, user_id=ANON):
    history = _run(api.generation_history(user_id=user_id))["generations"]
    return [g["id"] for g in history]


def _bulk(api, ids, user_id=ANON):
    from models import BulkDeleteGenerationsRequest
    return _run(api.bulk_delete_generations(
        payload=BulkDeleteGenerationsRequest(generation_ids=ids),
        user_id=user_id))


class TestBulkDeleteGenerations:
    def test_the_listed_renders_go_rows_files_and_r2(self, api, monkeypatch):
        keep = _insert_generation(api)
        one = _insert_generation(api)
        two = _insert_generation(api)
        # Derived records single delete takes with the row.
        for gid in (one, two):
            _run(api._execute(
                "INSERT INTO video_assets (job_id, user_id, r2_url)"
                " VALUES (?, ?, ?)",
                (gid, ANON, f"https://r2.example/{gid}.mp4"),
            ))
            _run(api._execute(
                "INSERT INTO video_verdicts (generation_id, user_id, verdict)"
                " VALUES (?, ?, 'up')",
                (gid, ANON),
            ))
        # Local copies single delete unlinks.
        local_files = []
        for gid in (keep, one, two):
            mp4 = api.pipeline.VIDEOS_DIR / f"{gid}.mp4"
            mp4.write_bytes(b"video")
            poster = api.posters.poster_path(gid)
            poster.write_bytes(b"poster")
            local_files.append((gid, mp4, poster))
        r2_calls = []
        monkeypatch.setattr(
            api.storage_service, "delete_video",
            lambda user_id, gid: r2_calls.append(("video", user_id, gid)) or True,
        )
        monkeypatch.setattr(
            api.storage_service, "delete_poster",
            lambda user_id, gid: r2_calls.append(("poster", user_id, gid)) or True,
        )

        response = _bulk(api, [one, two])

        assert response["deleted"] == [one, two]
        assert response["failed"] == []
        by_id = {r["id"]: r for r in response["results"]}
        assert by_id[one]["deleted"] is True
        assert by_id[two]["deleted"] is True
        # Rows gone, the unlisted one untouched.
        assert _history_ids(api) == [keep]
        # Derived rows went with their renders.
        for table, column in (("video_assets", "job_id"),
                              ("video_verdicts", "generation_id")):
            rows = _run(api._fetch_all(
                f"SELECT {column} FROM {table} WHERE {column} IN (?, ?)",
                (one, two),
            ))
            assert rows == [], f"{table} rows survived the bulk delete"
        # Local files gone with their rows; the kept render's stand.
        for gid, mp4, poster in local_files:
            if gid == keep:
                assert mp4.exists() and poster.exists()
            else:
                assert not mp4.exists() and not poster.exists()
        # The durable copies went too, one call per kind per item.
        assert sorted(r2_calls) == sorted([
            ("video", ANON, one), ("poster", ANON, one),
            ("video", ANON, two), ("poster", ANON, two),
        ])

    def test_the_project_and_the_dated_snapshots_survive(self, api, monkeypatch):
        # Single delete's spares: the project the render came from is
        # untouched, and the dated performance snapshots are a record
        # that outlives the row.
        from models import (
            BrandProfileCreateRequest, ApproveAppProfileRequest,
            CreateStudioProjectRequest, PerformanceSnapshotRequest,
        )
        profile = _run(api.create_brand(payload=BrandProfileCreateRequest(
            brand_name="Bulk Delete History Project",
            brand_description="A focus timer for people who stall on starting.",
            core_features=["Task timer"],
            usage_moments=["Starting a task they have been avoiding"],
            outcome_statements=[{
                "outcome": "Starting without stalling on setup",
                "who_feels_it": "people who stall on starting",
                "from_feature": "Task timer",
                "how_it_helps": "The timer starts in one tap",
            }],
        ), user_id=ANON))
        _run(api.approve_app_profile(
            profile_id=profile["id"],
            payload=ApproveAppProfileRequest(), user_id=ANON))
        project = _run(api.create_studio_project(
            payload=CreateStudioProjectRequest(brand_profile_id=profile["id"]),
            user_id=ANON,
        ))
        gid = _insert_generation(api, project_id=project["id"])
        _run(api.set_generation_performance_snapshot(
            gid, PerformanceSnapshotRequest(views=1200), ANON))
        monkeypatch.setattr(api.storage_service, "delete_video", lambda u, g: True)
        monkeypatch.setattr(api.storage_service, "delete_poster", lambda u, g: True)

        response = _bulk(api, [gid])

        assert response["deleted"] == [gid]
        assert gid not in _history_ids(api)
        # The project stands, exactly as single delete leaves it.
        row = _run(api.get_studio_project(project["id"], ANON))
        assert row["id"] == project["id"]
        # The dated snapshot record outlives the render row.
        snaps = _run(api._fetch_all(
            "SELECT id FROM performance_snapshots WHERE generation_id = ?",
            (gid,),
        ))
        assert len(snaps) == 1

    def test_another_users_id_fails_for_that_item_only(self, api, monkeypatch):
        mine = _insert_generation(api)
        theirs = _insert_generation(api, user_id=OTHER)
        monkeypatch.setattr(api.storage_service, "delete_video", lambda u, g: True)
        monkeypatch.setattr(api.storage_service, "delete_poster", lambda u, g: True)

        response = _bulk(api, [theirs, mine])

        assert response["deleted"] == [mine]
        assert len(response["failed"]) == 1
        assert response["failed"][0]["id"] == theirs
        assert "not found" in response["failed"][0]["reason"].lower()
        # Their render is untouched, exactly as single delete's 404 leaves it.
        assert _history_ids(api, user_id=OTHER) == [theirs]

    def test_an_empty_selection_is_refused(self, api):
        from models import BulkDeleteGenerationsRequest
        with pytest.raises(HTTPException) as err:
            _run(api.bulk_delete_generations(
                payload=BulkDeleteGenerationsRequest(generation_ids=[]),
                user_id=ANON))
        assert err.value.status_code == 400

    def test_blank_ids_alone_are_refused(self, api):
        with pytest.raises(HTTPException) as err:
            _bulk(api, ["", "   "])
        assert err.value.status_code == 400

    def test_a_duplicate_id_deletes_once(self, api, monkeypatch):
        gid = _insert_generation(api)
        monkeypatch.setattr(api.storage_service, "delete_video", lambda u, g: True)
        monkeypatch.setattr(api.storage_service, "delete_poster", lambda u, g: True)

        response = _bulk(api, [gid, gid])

        assert response["deleted"] == [gid]
        assert response["failed"] == []


class TestDeleteRemovesBackdropMedia:
    def test_presenter_and_candidate_go_in_both_stores(self, api, monkeypatch):
        # The audit's orphan finding (Dec 10 2026): single delete took
        # the row, the R2 video and poster and the local mp4 and
        # poster — but never the backdrop presenter's take or a
        # standing adjust candidate, so every deleted backdrop render
        # leaked both files in both stores forever.
        gid = _insert_generation(api)
        keep = _insert_generation(api)
        local_files = []
        for gen_id in (gid, keep):
            for suffix in (".presenter.mp4", ".backdrop-candidate.mp4"):
                path = api.pipeline.VIDEOS_DIR / f"{gen_id}{suffix}"
                path.write_bytes(b"backdrop")
                local_files.append((gen_id, path))
        r2_calls = []
        for name in ("delete_video", "delete_poster",
                     "delete_presenter", "delete_candidate"):
            monkeypatch.setattr(
                api.storage_service, name,
                lambda user_id, g, _name=name: r2_calls.append(
                    (_name, user_id, g)) or True,
            )

        response = _run(api.delete_generation(gid, ANON))

        assert response == {"deleted": gid}
        for gen_id, path in local_files:
            if gen_id == gid:
                assert not path.exists(), f"backdrop file survived: {path}"
            else:
                assert path.exists(), f"a kept render lost a file: {path}"
        assert sorted(r2_calls) == sorted([
            ("delete_video", ANON, gid), ("delete_poster", ANON, gid),
            ("delete_presenter", ANON, gid), ("delete_candidate", ANON, gid),
        ])


class TestSingleDeleteStands:
    def test_single_delete_still_deletes(self, api, monkeypatch):
        gid = _insert_generation(api)
        monkeypatch.setattr(api.storage_service, "delete_video", lambda u, g: True)
        monkeypatch.setattr(api.storage_service, "delete_poster", lambda u, g: True)

        response = _run(api.delete_generation(gid, ANON))

        assert response == {"deleted": gid}
        assert gid not in _history_ids(api)

    def test_single_delete_of_a_missing_render_still_404s(self, api):
        with pytest.raises(HTTPException) as err:
            _run(api.delete_generation("no-such-generation", ANON))
        assert err.value.status_code == 404
