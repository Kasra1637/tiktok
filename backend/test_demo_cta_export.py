"""
The native Product Demo + CTA export.

The editor lives inside HookForge, so there is no handoff: no config endpoint,
no outbound link, no origin. What remains is the save path — a finished export
posted from the same origin, filed as a child generation beside the original.
Everything asserted here is about that contract: the original is untouched, the
export is really on disk, History shows it with its lineage, and only the
owner of the parent can file one.
"""
import asyncio
import importlib
import hashlib
import io
import json
import subprocess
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

from test_export_fixtures import sample_export


@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-demo-cta-")
    os.environ["TURSO_DATABASE_URL"] = ""
    os.environ["OPENROUTER_API_KEY"] = "test-key-not-real"
    os.environ["CLERK_JWKS_URL"] = ""
    if "server" in sys.modules:
        del sys.modules["server"]
    server = importlib.import_module("server")
    server.DB_PATH = Path(tmpdir) / "test.db"
    server.DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    # Keep exported clips out of live storage: VIDEOS_DIR is a module-level
    # constant pointing at the real storage/videos, and this test writes files
    # into it on every export.
    server.pipeline.VIDEOS_DIR = Path(tmpdir) / "videos"
    server.pipeline.GENERATED_DIR = Path(tmpdir) / "generated"
    server.pipeline.UPLOADS_DIR = Path(tmpdir) / "uploads"
    server.pipeline.VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
    server.pipeline.GENERATED_DIR.mkdir(parents=True, exist_ok=True)
    server.pipeline.UPLOADS_DIR.mkdir(parents=True, exist_ok=True)

    asyncio.run(server.init_db())
    try:
        yield server
    finally:
        sys.modules.pop("server", None)


def _run(coro):
    return asyncio.run(coro)


def _profile(api, name="Export", approved=False):
    from models import BrandProfileCreateRequest

    profile = _run(api.create_brand(payload=BrandProfileCreateRequest(
        brand_name=name,
        brand_description="One list instead of eleven.",
        core_features=["One shared list"],
        primary_use_cases=["Evening reflection"],
        outcome_statements=[{
            "outcome": "One list instead of eleven",
            "who_feels_it": "people juggling lists",
            "from_feature": "One shared list",
            "how_it_helps": "Everything lands in one place so nothing needs reconciling",
        }],
    ), user_id=ANON))
    if approved:
        from models import ApproveAppProfileRequest
        _run(api.approve_app_profile(
            profile_id=profile["id"], payload=ApproveAppProfileRequest(), user_id=ANON))
    return profile


def _ready_project(api, name="Export"):
    """An approved profile and a project on it.

    Approved because that is the real starting state: the studio refuses to plan
    a video from an unreviewed profile, so this is what any founder's render
    actually sits on top of.
    """
    from models import CreateStudioProjectRequest

    profile = _profile(api, name, approved=True)
    project = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
        brand_profile_id=profile["id"]), user_id=ANON))
    return profile, project


def _completed_generation(api, user_id=ANON):
    """A finished generation with a real local media path on its row."""
    profile, project = _ready_project(api)
    gen_id = str(uuid.uuid4())
    api.pipeline.VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
    (api.pipeline.VIDEOS_DIR / f"{gen_id}.mp4").write_bytes(sample_export())
    _run(api._execute(
        """INSERT INTO generations
           (id, studio_project_id, brand_profile_id, status, segment_role,
            segment_index, requested_duration, duration, strategy_version, attempt,
            retryable, approved, requested_at, created_at, updated_at, user_id,
            video_url)
VALUES (?, ?, ?, 'completed', 'primary', 0, 10, 10, 1, 1, 0, 1,
                   ?, ?, ?, ?, ?)""",
        (gen_id, project["id"], profile["id"], "2026-01-01", "2026-01-01",
         "2026-01-01", ANON,
         f"/api/media/videos/{gen_id}.mp4")))
    return profile, project, gen_id


def _upload(name="hookforge-demo-cta.mp4", data=None):
    if data is None:
        data = sample_export()
    from starlette.datastructures import UploadFile
    return UploadFile(filename=name, file=io.BytesIO(data))


def test_the_provider_render_read_never_returns_the_export(api):
    """The panels and the finishing step mean the render, not the export."""
    _, project, gen_id = _completed_generation(api)
    export = _run(api.save_demo_cta_export(
        generation_id=gen_id, file=_upload(), user_id=ANON))

    unfiltered = _run(api.list_generations(
        studio_project_id=project["id"], limit=1, user_id=ANON))["generations"]
    assert [g["id"] for g in unfiltered] == [export["id"]]

    render = _run(api.list_generations(
        studio_project_id=project["id"], limit=1, exclude_segment_role="demo_cta",
        user_id=ANON))["generations"]
    assert [g["id"] for g in render] == [gen_id]

    completed = _run(api.list_generations(
        studio_project_id=project["id"], status="completed", limit=1,
        exclude_segment_role="demo_cta", user_id=ANON))["generations"]
    assert [g["id"] for g in completed] == [gen_id]

    # A row with no role recorded is never excluded by the filter.
    legacy = str(uuid.uuid4())
    _run(api._execute(
        "INSERT INTO generations (id, studio_project_id, user_id, status, segment_role, created_at)"
        " VALUES (?, ?, ?, 'completed', NULL, ?)", (legacy, project["id"], ANON, "2030-01-01")))
    rows = _run(api.list_generations(
        studio_project_id=project["id"], limit=5, exclude_segment_role="demo_cta",
        user_id=ANON))["generations"]
    assert legacy in {g["id"] for g in rows}


def test_export_requests_keep_the_original_account_during_a_session_switch(api):
    from httpx import ASGITransport, AsyncClient

    async def exercise():
        before = await api._fetch_one("SELECT COUNT(*) AS n FROM generations")
        upload_id = str(uuid.uuid4())
        files = {"file": ("demo.mp4", sample_export(), "video/mp4")}
        chunk = {"chunk": ("part.bin", sample_export(), "application/octet-stream")}
        parts = f"/api/demo-cta-uploads/{upload_id}/parts"
        complete = f"/api/demo-cta-uploads/{upload_id}/complete"
        owner = {"X-Export-Owner": ANON}
        async with AsyncClient(transport=ASGITransport(app=api.app), base_url="http://test") as client:
            api.app.dependency_overrides[api.get_current_user_id] = lambda: ANON
            staged = await client.post(parts, headers=owner, data={"index": "0", "total": "1"}, files=chunk)
            assert staged.status_code == 201

            api.app.dependency_overrides[api.get_current_user_id] = lambda: OTHER
            response = await client.post("/api/demo-cta-result", headers=owner, files=files)
            assert response.status_code == 409
            response = await client.post(parts, headers=owner, data={"index": "0", "total": "1"}, files=chunk)
            assert response.status_code == 409
            result = {"filename": "demo.mp4", "total": 1}
            response = await client.post(complete, headers=owner, json=result)
            assert response.status_code == 409
            assert "account that created this export" in response.json()["detail"]
            assert await api._fetch_one("SELECT COUNT(*) AS n FROM generations") == before

            api.app.dependency_overrides[api.get_current_user_id] = lambda: ANON
            response = await client.post(complete, headers=owner, json=result)
            assert response.status_code == 201
            row = await api._fetch_one("SELECT user_id FROM generations WHERE id = ?", (response.json()["id"],))
            assert row["user_id"] == ANON

    try:
        _run(exercise())
    finally:
        api.app.dependency_overrides.pop(api.get_current_user_id, None)


def _stable_history(rows):
    """History rows with signed media paths reduced to the file they name.

    A signed path is minted fresh on every read (its expiry is the reading
    second), so two reads of the same rows can differ by one second in the
    exp/sig query alone — that straddle failed this file's hosted-export
    test on the deploy run of Dec 4 2026 while 2,800 other tests passed.
    The claim under test is which rows stand, so the comparison drops the
    query and keeps every other field exact.
    """
    def stable(value):
        if isinstance(value, dict):
            return {k: stable(v) for k, v in value.items()}
        if isinstance(value, list):
            return [stable(v) for v in value]
        if isinstance(value, str) and "?exp=" in value:
            return value.split("?exp=")[0]
        return value

    return stable(rows)


@pytest.mark.parametrize("failure", ["unconfigured", "no-acknowledgment", "exception"])
def test_hosted_export_storage_failure_does_not_create_a_history_row(api, monkeypatch, failure):
    monkeypatch.setattr(api, "hosted_environment", lambda: True)
    monkeypatch.setattr(api.storage_service, "is_configured", lambda: failure != "unconfigured")

    def upload(*_):
        if failure == "unconfigured":
            pytest.fail("Unconfigured cloud storage should not be called")
        if failure == "exception":
            raise OSError("R2 unavailable")
        return None

    monkeypatch.setattr(api.storage_service, "upload_video", upload)
    before = _run(api.generation_history(user_id=ANON))["generations"]
    files = set(api.pipeline.VIDEOS_DIR.iterdir())
    with pytest.raises(HTTPException) as err:
        _run(api.save_demo_cta_export(file=_upload(), user_id=ANON))
    assert err.value.status_code == 503
    assert "Download" in err.value.detail and "try saving again" in err.value.detail
    assert _stable_history(_run(api.generation_history(user_id=ANON))["generations"]) == _stable_history(before)
    assert set(api.pipeline.VIDEOS_DIR.iterdir()) == files


class TestStandaloneExport:
    """
    The no-generation path: someone brings their own footage to the editor
    without rendering a Hook + Story first. Same save, same validation, same
    signed playback, no parent.
    """

    def test_a_standalone_export_is_saved_with_no_parent(self, api):
        result = _run(api.save_demo_cta_export(file=_upload(), user_id=ANON))
        assert result["status"] == "completed"

        stored = _run(api._fetch_one(
            "SELECT studio_project_id, brand_profile_id, template_id, "
            "status, video_url FROM generations WHERE id = ?",
            (result["id"],)))
        # Nothing to inherit, so nothing is invented. A row pointing at a project
        # it does not belong to would be worse than a null. parent_generation_id
        # used to be asserted here and went with the variations feature; the
        # inherited project linkage is what now stands in for "no parent", since
        # a standalone export has to invent all of it and cannot.
        assert stored["studio_project_id"] in (None, "")
        assert stored["brand_profile_id"] in (None, "")
        assert stored["template_id"] in (None, "")
        assert stored["status"] == "completed"
        assert stored["video_url"].startswith("/api/media/videos/")

    def test_a_standalone_export_is_on_disk_and_in_history(self, api):
        result = _run(api.save_demo_cta_export(file=_upload(), user_id=ANON))
        assert (api.pipeline.VIDEOS_DIR / f"{result['id']}.mp4").read_bytes() == sample_export()
        listed = _run(api.generation_history(user_id=ANON))["generations"]
        assert any(g["id"] == result["id"] for g in listed)

    def test_a_standalone_export_still_validates_the_file(self, api):
        with pytest.raises(HTTPException) as err:
            _run(api.save_demo_cta_export(
                file=_upload(name="notes.txt", data=b"not a video"), user_id=ANON))
        assert err.value.status_code == 400
        with pytest.raises(HTTPException) as err:
            _run(api.save_demo_cta_export(file=_upload(data=b""), user_id=ANON))
        assert err.value.status_code == 400

    def test_a_standalone_export_is_still_signed_for_playback(self, api):
        import media_signing

        result = _run(api.save_demo_cta_export(file=_upload(), user_id=ANON))
        url = next(
            g["video_url"] for g in _run(api.generation_history(user_id=ANON))["generations"]
            if g["id"] == result["id"]
        )
        query = dict(p.split("=", 1) for p in url.split("?", 1)[1].split("&"))
        assert media_signing.verify(url.split("/")[-1].split("?", 1)[0], query["exp"], query["sig"])

    def test_an_unknown_parent_still_404s_rather_than_saving_orphaned(self, api):
        """
        Naming a parent that does not exist is a mistake, not a request for a
        standalone row: silently dropping the parent would hide it.
        """
        with pytest.raises(HTTPException) as err:
            _run(api.save_demo_cta_export(
                generation_id=str(uuid.uuid4()), file=_upload(), user_id=ANON))
        assert err.value.status_code == 404


class TestExportSaved:
    def test_an_export_is_filed_beside_its_original(self, api):
        """
        Filed as its own row that inherits the render's project, so the finished
        piece appears next to the hook rather than replacing it. Both keep
        working as downloads.

        The parent pointer this used to assert on (parent_generation_id) went
        with the variations feature, so lineage is now carried by the inherited
        studio_project_id and the export's own segment role. What must not come
        back is the ORIGINAL being disturbed, which is pinned separately.
        """
        profile, project, gen_id = _completed_generation(api)
        result = _run(api.save_demo_cta_export(
            generation_id=gen_id, file=_upload(), user_id=ANON))
        assert result["status"] == "completed"

        stored = _run(api._fetch_one(
            "SELECT studio_project_id, brand_profile_id, video_url, status "
            "FROM generations WHERE id = ?", (result["id"],)))
        assert stored["studio_project_id"] == project["id"]
        assert stored["brand_profile_id"] == profile["id"]
        assert stored["status"] == "completed"
        # Filed beside it, not in place of it.
        original = _run(api._fetch_one(
            "SELECT video_url, status FROM generations WHERE id = ?", (gen_id,)))
        assert original["status"] == "completed"
        assert original["video_url"] != stored["video_url"]

    def test_the_export_really_is_on_disk_and_playable(self, api):
        """
        Asserted on the bytes, because a row pointing at nothing is the failure
        that looks fine until someone clicks it.
        """
        _, _, gen_id = _completed_generation(api)
        result = _run(api.save_demo_cta_export(
            generation_id=gen_id, file=_upload(), user_id=ANON))
        assert (api.pipeline.VIDEOS_DIR / f"{result['id']}.mp4").read_bytes() == sample_export()

    def test_a_webm_export_is_accepted(self, api):
        """The recorder falls back to WebM where MP4 is unsupported."""
        _, _, gen_id = _completed_generation(api)
        result = _run(api.save_demo_cta_export(
            generation_id=gen_id,
            file=_upload(name="hookforge-demo-cta.webm", data=sample_export("webm")),
            user_id=ANON))
        assert result["status"] == "completed"

    def test_an_export_is_marked_as_one_so_recovery_never_reaches_for_a_provider(self, api):
        """
        The native-export marker, asserted on the WRITER.

        Two guards read this value: provider_download_candidates returns nothing
        for a marked row, and recovery_report verdicts it unrecoverable with
        "re-export it in the editor". Both are only meaningful if some writer
        actually stores it.

        It did not. When the variations feature was retired, the marker moved
        from variation_kind to segment_role and the reader followed -- but the
        export writer kept inheriting the parent's segment_role, so no row was
        ever 'demo_cta' and both guards were dead while their own tests kept
        passing against a hand-built row. That gap is the reason this asserts
        the stored value rather than the consumer's behaviour.
        """
        _, _, gen_id = _completed_generation(api)
        result = _run(api.save_demo_cta_export(
            generation_id=gen_id, file=_upload(), user_id=ANON))
        stored = _run(api._fetch_one(
            "SELECT segment_role FROM generations WHERE id = ?", (result["id"],)))
        assert stored["segment_role"] == "demo_cta"

    def test_a_standalone_export_is_marked_too(self, api):
        """
        Unconditionally, including with no parent to inherit from: a standalone
        export has no provider rendition either, and is the clearest case of it.
        """
        result = _run(api.save_demo_cta_export(file=_upload(), user_id=ANON))
        stored = _run(api._fetch_one(
            "SELECT segment_role FROM generations WHERE id = ?", (result["id"],)))
        assert stored["segment_role"] == "demo_cta"
        # And the guard it feeds agrees.
        assert api.provider_download_candidates(
            {"segment_role": stored["segment_role"],
             "video_url": "https://cdn.example/stored.mp4"}) == []

    def test_the_original_is_untouched_and_still_listed(self, api):
        """
        The additive guarantee, stated as a test: saving an export must not
        disturb the render it came from.
        """
        _, _, gen_id = _completed_generation(api)
        _run(api.save_demo_cta_export(
            generation_id=gen_id, file=_upload(), user_id=ANON))
        original = _run(api.get_generation(gen_id, user_id=ANON))
        assert original["status"] == "completed"
        listed = _run(api.generation_history(user_id=ANON))["generations"]
        assert gen_id in {g["id"] for g in listed}

    def test_the_detail_read_carries_the_projects_stored_cover_text(self, api):
        """
        The Demo + CTA editor opens through this read, and its Export
        Ready cover line falls back to the plan's stored cover text
        (Kasra's order, Dec 5 2026: the cover never goes out blank
        when the project holds words). The cover rides the same join
        as the demo brief beside it — the editor's own read, already
        in hand before the editor opens — so the fallback does not
        depend on the second, heavier project read landing.
        """
        _, project, gen_id = _completed_generation(api)
        _run(api._execute(
            "UPDATE studio_projects SET cover_text = ? WHERE id = ?",
            ("Chasing words before they fade", project["id"])))
        detail = _run(api.get_generation(gen_id, user_id=ANON))
        assert detail["cover_text"] == "Chasing words before they fade"

    def test_the_export_appears_in_history_alongside_its_original(self, api):
        """
        The additive guarantee, restated on the listing: both rows are in
        history at once.

        The lineage assertions this used to make (parent_generation_id,
        variation_kind) went with the variations feature. What replaces them is
        that the export inherits the original's project — so the two sit under
        the same studio project rather than the export appearing unattached.
        """
        _, project, gen_id = _completed_generation(api)
        result = _run(api.save_demo_cta_export(
            generation_id=gen_id, file=_upload(), user_id=ANON))
        listed = _run(api.generation_history(user_id=ANON))["generations"]
        ids = {g["id"] for g in listed}
        assert {gen_id, result["id"]} <= ids
        entry = next(g for g in listed if g["id"] == result["id"])
        assert entry["studio_project_id"] == project["id"]

    def test_another_user_cannot_file_against_someone_elses_render(self, api):
        _, _, gen_id = _completed_generation(api)
        with pytest.raises(HTTPException) as err:
            _run(api.save_demo_cta_export(
                generation_id=gen_id, file=_upload(), user_id=OTHER))
        assert err.value.status_code == 404

    def test_an_unknown_parent_is_a_404(self, api):
        with pytest.raises(HTTPException) as err:
            _run(api.save_demo_cta_export(
                generation_id=str(uuid.uuid4()), file=_upload(), user_id=ANON))
        assert err.value.status_code == 404

    def test_a_non_video_upload_is_refused(self, api):
        _, _, gen_id = _completed_generation(api)
        with pytest.raises(HTTPException) as err:
            _run(api.save_demo_cta_export(
                generation_id=gen_id,
                file=_upload(name="notes.txt", data=b"not a video"),
                user_id=ANON))
        assert err.value.status_code == 400

    def test_an_empty_upload_is_refused_rather_than_stored(self, api):
        """
        A zero-byte row would look exactly like a real export in History and fail
        only on playback.
        """
        _, _, gen_id = _completed_generation(api)
        with pytest.raises(HTTPException) as err:
            _run(api.save_demo_cta_export(
                generation_id=gen_id,
                file=_upload(data=b""),
                user_id=ANON))
        assert err.value.status_code == 400

    def test_the_export_url_is_signed_so_history_can_play_it(self, api):
        """
        History's player reads this URL, and the media route is signed. An
        unsigned one would be a broken player on the page a founder uses most.
        """
        import media_signing

        _, _, gen_id = _completed_generation(api)
        result = _run(api.save_demo_cta_export(
            generation_id=gen_id, file=_upload(), user_id=ANON))
        history_url = next(
            g["video_url"] for g in _run(api.generation_history(user_id=ANON))["generations"]
            if g["id"] == result["id"]
        )
        query = dict(p.split("=", 1) for p in history_url.split("?", 1)[1].split("&"))
        assert media_signing.verify(
            history_url.split("/")[-1].split("?", 1)[0], query["exp"], query["sig"]
        )

    def test_the_step_spends_nothing_and_needs_no_approval(self, api):
        """
        The three gates guard a paid model call. This path stores a file the
        founder already exported, so it must not require readiness, a claim
        verdict, or an approved profile — otherwise the editor would be refusing
        work that costs nothing.
        """
        profile = _profile(api, "No Gates Needed")
        assert profile.get("status") != "approved"
        gen_id = str(uuid.uuid4())
        _run(api._execute(
            """INSERT INTO generations
               (id, studio_project_id, brand_profile_id, status, segment_role,
                segment_index, strategy_version, attempt, retryable, approved,
                requested_at, created_at, updated_at, user_id, video_url)
               VALUES (?, ?, ?, 'completed', 'primary', 0, 1, 1, 0, 0,
                       ?, ?, ?, ?, ?)""",
            (gen_id, "any-project", profile["id"], "2026-01-01", "2026-01-01",
             "2026-01-01", ANON,
             f"/api/media/videos/{gen_id}.mp4")))
        result = _run(api.save_demo_cta_export(
            generation_id=gen_id, file=_upload(), user_id=ANON))
        assert result["status"] == "completed"


class TestExistingFlowUntouched:
    def test_nothing_in_the_studio_flow_depends_on_the_editor(self, api):
        """
        A render, its download and its History row are all unaffected by whether
        anyone ever opens the Demo + CTA editor.
        """
        _, _, gen_id = _completed_generation(api)
        original = _run(api.generation_history(user_id=ANON))["generations"]
        assert any(g["id"] == gen_id for g in original)
        download = _run(api.get_generation(gen_id, user_id=ANON))["video_url"]
        assert download.startswith("/api/media/videos/")
        assert "?" in download


class TestChunkedUploadSave:
    """
    A finished export can clear the host's per-request ceiling: past 8 MB the
    browser sends the file in parts and the server joins them, so a 30s+
    TikTok export no longer dies with the 413 the host answers itself. The
    single-shot endpoint is untouched -- small saves keep the exact current
    path -- so every assertion here is about the parts protocol: order-free
    assembly, refusal of gaps and oversize chunks, and ownership of the
    staged bytes.
    """

    def _send_parts(self, api, upload_id, chunks, total=None, user_id=ANON):
        total = len(chunks) if total is None else total
        for index, data in enumerate(chunks):
            _run(api.save_demo_cta_part(
                upload_id=upload_id, index=index, total=total,
                chunk=_upload(name=f"part-{index}.bin", data=data),
                user_id=user_id))

    def _complete(self, api, upload_id, filename="hookforge-demo-cta.mp4", total=3,
                  generation_id=None, user_id=ANON):
        from models import DemoCtaUploadCompleteRequest
        return _run(api.complete_demo_cta_upload(
            upload_id=upload_id,
            payload=DemoCtaUploadCompleteRequest(
                generation_id=generation_id, filename=filename, total=total),
            user_id=user_id))

    def _row_count(self, api):
        return _run(api._fetch_one("SELECT COUNT(*) AS n FROM generations"))["n"]

    def test_hosted_chunked_export_can_retry_after_storage_recovers(self, api, monkeypatch):
        async def skip_poster(*_):
            pass

        monkeypatch.setattr(api, "hosted_environment", lambda: True)
        monkeypatch.setattr(api.storage_service, "is_configured", lambda: True)
        monkeypatch.setattr(api, "_schedule_poster", skip_poster)

        upload_id = str(uuid.uuid4())
        video = sample_export()
        chunks = [video[:64], video[64:]]
        self._send_parts(api, upload_id, chunks)
        before = self._row_count(api)
        files = set(api.pipeline.VIDEOS_DIR.iterdir())
        monkeypatch.setattr(api.storage_service, "upload_video", lambda *_: None)

        with pytest.raises(HTTPException) as err:
            self._complete(api, upload_id, total=2)
        assert err.value.status_code == 503
        assert self._row_count(api) == before
        assert set(api.pipeline.VIDEOS_DIR.iterdir()) == files

        locator = "https://storage.example/export.mp4"

        def acknowledge(owner, generation_id, target):
            assert owner == ANON
            assert target.read_bytes() == b"".join(chunks)
            return locator

        monkeypatch.setattr(api.storage_service, "upload_video", acknowledge)
        result = self._complete(api, upload_id, total=2)
        assert result["status"] == "completed"
        assert result["r2_url"] == locator
        assert self._row_count(api) == before + 1
        assert not (api.pipeline.UPLOADS_DIR / "demo-cta-parts" / upload_id).exists()

    def test_parts_assemble_in_order_even_when_sent_out_of_order(self, api):
        upload_id = str(uuid.uuid4())
        video = sample_export()
        chunks = [video[:97], video[97:193], video[193:]]
        # Arrival order 2, 0, 1 must still join as 0, 1, 2.
        for index in (2, 0, 1):
            _run(api.save_demo_cta_part(
                upload_id=upload_id, index=index, total=3,
                chunk=_upload(name=f"part-{index}.bin", data=chunks[index]),
                user_id=ANON))
        result = self._complete(api, upload_id)
        assert result["status"] == "completed"
        stored = api.pipeline.VIDEOS_DIR / f"{result['id']}.mp4"
        assert stored.read_bytes() == b"".join(chunks)

    def test_a_parented_chunked_save_files_beside_its_render(self, api):
        _, project, gen_id = _completed_generation(api)
        upload_id = str(uuid.uuid4())
        video = sample_export()
        self._send_parts(api, upload_id, [video[:64], video[64:]], total=2)
        result = self._complete(api, upload_id, total=2, generation_id=gen_id)
        row = _run(api._fetch_one(
            "SELECT studio_project_id FROM generations WHERE id = ?",
            (result["id"],)))
        assert row["studio_project_id"] == project["id"]

    @pytest.mark.parametrize("kind,status", [
        ("fake", 415), ("truncated", 422), ("empty", 400), ("too_large", 413), ("timeout", 503),
    ])
    def test_single_and_joined_exports_share_the_validation_boundary(self, api, monkeypatch, kind, status):
        import export_validation

        content = sample_export()
        if kind == "fake":
            content = b"not a video"
        elif kind == "truncated":
            content = content[:len(content) // 2]
        elif kind == "empty":
            content = b""
        elif kind == "too_large":
            monkeypatch.setattr(api, "DEMO_CTA_TOTAL_MAX_BYTES", len(content) - 1)
            monkeypatch.setattr(api, "DEMO_CTA_PART_MAX_BYTES", len(content) - 1)
        elif kind == "timeout":
            def stall(*args, **kwargs):
                raise subprocess.TimeoutExpired("ffprobe", 15)

            monkeypatch.setattr(export_validation.subprocess, "run", stall)

        upload_id = str(uuid.uuid4())
        if kind == "too_large":
            # Simulate parts staged under a previous server limit.
            with monkeypatch.context() as patch:
                patch.setattr(api, "DEMO_CTA_TOTAL_MAX_BYTES", len(content))
                patch.setattr(api, "DEMO_CTA_PART_MAX_BYTES", len(content))
                self._send_parts(api, upload_id, [content])
        else:
            self._send_parts(api, upload_id, [content])
        before = self._row_count(api)
        files = set(api.pipeline.VIDEOS_DIR.iterdir())
        for save in (
            lambda: _run(api.save_demo_cta_export(file=_upload(data=content), user_id=ANON)),
            lambda: self._complete(api, upload_id, total=1),
        ):
            with pytest.raises(HTTPException) as error:
                save()
            assert error.value.status_code == status
        assert self._row_count(api) == before
        assert set(api.pipeline.VIDEOS_DIR.iterdir()) == files

    def test_a_confirmed_export_persists_measured_properties_and_checksum(self, api, monkeypatch):
        content = sample_export()
        monkeypatch.setattr(api, "DEMO_CTA_TOTAL_MAX_BYTES", len(content))
        result = _run(api.save_demo_cta_export(file=_upload(data=content), user_id=ANON))
        row = _run(api._fetch_one("SELECT export_media, duration FROM generations WHERE id = ?", (result["id"],)))
        assert json.loads(row["export_media"]) == {
            "bytes": len(content), "sha256": hashlib.sha256(content).hexdigest(),
            "content_type": "video/mp4", "codec": "h264", "width": 64, "height": 64,
            "duration": 0.5,
        }
        assert row["duration"] == 0.5

    def test_complete_rejects_a_missing_part_and_stores_nothing(self, api):
        before = self._row_count(api)
        upload_id = str(uuid.uuid4())
        self._send_parts(api, upload_id, [b"A" * 10, b"C" * 10], total=3)
        # Only parts 0 and 1 arrived; part 2 never did.
        with pytest.raises(HTTPException) as err:
            self._complete(api, upload_id)
        assert err.value.status_code == 409
        assert "2" in err.value.detail
        assert self._row_count(api) == before

    def test_a_part_bigger_than_the_ceiling_is_refused(self, api):
        upload_id = str(uuid.uuid4())
        with pytest.raises(HTTPException) as err:
            _run(api.save_demo_cta_part(
                upload_id=upload_id, index=0, total=1,
                chunk=_upload(name="huge.bin",
                              data=b"z" * (api.DEMO_CTA_PART_MAX_BYTES + 1)),
                user_id=ANON))
        assert err.value.status_code == 413

    def test_a_non_uuid_upload_id_is_refused(self, api):
        with pytest.raises(HTTPException) as err:
            _run(api.save_demo_cta_part(
                upload_id="../evil", index=0, total=1,
                chunk=_upload(name="part-0.bin", data=b"x"),
                user_id=ANON))
        assert err.value.status_code == 400

    def test_parts_belong_to_the_uploader(self, api):
        upload_id = str(uuid.uuid4())
        self._send_parts(api, upload_id, [b"A" * 10, b"B" * 10], total=2,
                         user_id=ANON)
        with pytest.raises(HTTPException) as err:
            _run(api.save_demo_cta_part(
                upload_id=upload_id, index=0, total=2,
                chunk=_upload(name="part-0.bin", data=b"H"),
                user_id=OTHER))
        assert err.value.status_code == 404
        with pytest.raises(HTTPException) as err:
            self._complete(api, upload_id, total=2, user_id=OTHER)
        assert err.value.status_code == 404

    def test_complete_rejects_an_unknown_upload(self, api):
        with pytest.raises(HTTPException) as err:
            self._complete(api, str(uuid.uuid4()))
        assert err.value.status_code == 404

    def test_complete_cleans_up_its_staged_parts(self, api):
        upload_id = str(uuid.uuid4())
        video = sample_export()
        self._send_parts(api, upload_id, [video[:64], video[64:128], video[128:]])
        self._complete(api, upload_id)
        staged = api.pipeline.UPLOADS_DIR / "demo-cta-parts" / upload_id
        assert not staged.exists()


def test_single_save_concurrency_and_multipart_replay_share_one_export(api):
    from models import DemoCtaUploadCompleteRequest

    _, _, source = _completed_generation(api)
    export_id = str(uuid.uuid4())

    async def race():
        return await asyncio.gather(*(
            api.save_demo_cta_export(
                generation_id=source, file=_upload(), user_id=ANON, export_id=export_id,
            ) for _ in range(2)
        ))

    first, second = _run(race())
    assert second["id"] == first["id"]
    records = _run(api._fetch_all(
        "SELECT id FROM generations WHERE user_id = ? AND idempotency_key = ?",
        (ANON, f"demo-cta-export:{export_id}"),
    ))
    assert [row["id"] for row in records] == [first["id"]]

    joined_id = str(uuid.uuid4())
    request = DemoCtaUploadCompleteRequest(generation_id=source, filename="clip.mp4", total=1)
    _run(api.save_demo_cta_part(joined_id, 0, 1, _upload(), ANON))
    joined = _run(api.complete_demo_cta_upload(joined_id, request, ANON, export_id=joined_id))
    replay = _run(api.complete_demo_cta_upload(joined_id, request, ANON, export_id=joined_id))
    assert joined["id"] == replay["id"] != first["id"]
    assert _run(api.save_demo_cta_export(
        generation_id=source, file=_upload(), user_id=ANON, export_id=joined_id,
    ))["id"] == joined["id"]


def test_history_verifies_old_drafts_and_dashboard_uses_account_wide_state(api):
    owner = "audit-dashboard-fixture"
    _, draft, _ = _completed_generation(api)
    archived, exported, missing, eligible, exported_clip = [str(uuid.uuid4()) for _ in range(5)]

    async def seed():
        await api._execute("UPDATE studio_projects SET user_id = ? WHERE id = ?", (owner, draft["id"]))
        for _ in range(55):
            await api._execute(
                "INSERT INTO studio_projects (id, user_id, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (str(uuid.uuid4()), owner, "2026-02-01", "2026-02-01"),
            )
        for row_id, date, status, role, source, video, project in [
            (archived, "2026-01-10", "archived", "primary", None, True, None),
            (exported, "2026-01-09", "completed", "primary", None, True, None),
            (missing, "2026-01-08", "completed", "primary", None, False, None),
            (eligible, "2026-01-07", "completed", "primary", None, True, draft["id"]),
            (exported_clip, "2026-01-12", "archived", "demo_cta", exported, True, None),
            ("deleted-draft-render", "2026-01-13", "failed", "primary", None, False, "unknown-draft"),
        ]:
            await api._execute(
                "INSERT INTO generations (id, user_id, created_at, updated_at, status, segment_role, "
                "prompt_used, r2_url, studio_project_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (row_id, owner, date, date, status, role, source,
                 "https://example.invalid/local-fixture.mp4" if video else None, project),
            )

    _run(seed())
    recent = _run(api.generation_history(limit=1, user_id=owner, dashboard=True))
    assert [row["id"] for row in recent["generations"]] == ["deleted-draft-render"]
    assert recent["generations"][0]["project_exists"] is False
    assert recent["dashboard"] == {
        "has_render": True, "has_export": True, "rendering": False, "source_id": eligible,
    }
    all_rows = _run(api.generation_history(user_id=owner))["generations"]
    assert next(row for row in all_rows if row["id"] == eligible)["project_exists"] is True
