"""
Bulk delete in Assets removes a founder's picked photos and videos in
one call, with exactly single delete's semantics per item.

Single delete (DELETE /assets/{id}) is the contract this round extends:
the row goes, the local file goes when it sits inside the assets dir,
the R2 object goes with it, and a project that referenced the asset is
NOT rewritten and does NOT block the delete — the answer reports how
many projects still reference it. An asset that is missing, or belongs
to someone else, is a 404 per item. The bulk endpoint loops that same
helper, so a batch reports per item: deleted, or failed with the same
reason single delete would have raised. An empty selection is refused
whole, before anything is touched.
"""
import asyncio
import importlib
import os
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi import HTTPException

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

ANON = "anonymous"
OTHER = "someone-else"

PORTRAIT_BYTES = (BACKEND_DIR / "storage" / "samples" / "test_portrait.jpg").read_bytes()


def _run(coro):
    return asyncio.run(coro)


@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-bulkdel-")
    os.environ["TURSO_DATABASE_URL"] = ""
    os.environ["OPENROUTER_API_KEY"] = "test-key-not-real"
    os.environ["CLERK_JWKS_URL"] = ""

    if "server" in sys.modules:
        del sys.modules["server"]
    server = importlib.import_module("server")
    server.DB_PATH = Path(tmpdir) / "test.db"
    server.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    server.pipeline.ASSETS_DIR = Path(tmpdir) / "assets"
    server.pipeline.ASSETS_DIR.mkdir(parents=True, exist_ok=True)

    asyncio.run(server.init_db())
    yield server
    sys.modules.pop("server", None)


def _profile(api, user_id, name):
    from models import BrandProfileCreateRequest, ApproveAppProfileRequest
    p = _run(api.create_brand(payload=BrandProfileCreateRequest(
        brand_name=name,
        brand_description="A focus timer for people who stall on starting.",
        core_features=["Task timer", "Reminders"],
        usage_moments=["Starting a task they have been avoiding"],
        outcome_statements=[{
            "outcome": "Starting without stalling on setup",
            "who_feels_it": "people who stall on starting",
            "from_feature": "Task timer",
            "how_it_helps": "The timer starts in one tap so there is nothing to set up",
        }],
    ), user_id=user_id))
    _run(api.approve_app_profile(
        profile_id=p["id"], payload=ApproveAppProfileRequest(), user_id=user_id))
    return _run(api.get_app_profile(p["id"], user_id))


def _upload(api, profile_id, user_id, tmp_path, name="portrait.jpg"):
    from fastapi import UploadFile
    src = tmp_path / name
    src.write_bytes(PORTRAIT_BYTES)
    with open(src, "rb") as fh:
        return _run(api.upload_asset(
            profile_id=profile_id,
            kind="character_reference",
            file=UploadFile(filename=name, file=fh),
            label="",
            notes="",
            rights_confirmed=True,
            user_id=user_id,
        ))


def _bulk(api, ids, user_id=ANON):
    from models import BulkDeleteAssetsRequest
    return _run(api.bulk_delete_assets(
        payload=BulkDeleteAssetsRequest(asset_ids=ids), user_id=user_id))


def _listed_ids(api, profile_id, user_id=ANON):
    data = _run(api.list_assets(profile_id, user_id=user_id))
    return [a["id"] for a in data["assets"]]


class TestBulkDelete:
    def test_the_listed_items_go_rows_files_and_r2(self, api, tmp_path, monkeypatch):
        profile = _profile(api, ANON, "Bulk Delete Main")
        keep = _upload(api, profile["id"], ANON, tmp_path, "keep.jpg")
        one = _upload(api, profile["id"], ANON, tmp_path, "one.jpg")
        two = _upload(api, profile["id"], ANON, tmp_path, "two.jpg")
        r2_calls = []
        monkeypatch.setattr(
            api.storage_service, "delete_asset",
            lambda user_id, asset_id: r2_calls.append((user_id, asset_id)) or True,
        )

        response = _bulk(api, [one["id"], two["id"]])

        assert response["deleted"] == [one["id"], two["id"]]
        assert response["failed"] == []
        by_id = {r["id"]: r for r in response["results"]}
        assert by_id[one["id"]]["deleted"] is True
        assert by_id[two["id"]]["deleted"] is True
        # Rows gone, the unlisted one untouched.
        assert _listed_ids(api, profile["id"]) == [keep["id"]]
        # Local files gone with their rows; the kept file stands.
        assert not Path(one["file_path"]).exists()
        assert not Path(two["file_path"]).exists()
        assert Path(keep["file_path"]).exists()
        # The durable copies went too, one call per item, as single delete does.
        assert sorted(r2_calls) == sorted([(ANON, one["id"]), (ANON, two["id"])])

    def test_another_users_id_fails_for_that_item_only(self, api, tmp_path, monkeypatch):
        mine_profile = _profile(api, ANON, "Bulk Delete Mine")
        theirs_profile = _profile(api, OTHER, "Bulk Delete Theirs")
        mine = _upload(api, mine_profile["id"], ANON, tmp_path, "mine.jpg")
        theirs = _upload(api, theirs_profile["id"], OTHER, tmp_path, "theirs.jpg")
        monkeypatch.setattr(api.storage_service, "delete_asset", lambda u, a: True)

        response = _bulk(api, [theirs["id"], mine["id"]])

        assert response["deleted"] == [mine["id"]]
        assert len(response["failed"]) == 1
        assert response["failed"][0]["id"] == theirs["id"]
        assert "not found" in response["failed"][0]["reason"].lower()
        # Their asset is untouched, exactly as single delete's 404 leaves it.
        assert _listed_ids(api, theirs_profile["id"], user_id=OTHER) == [theirs["id"]]
        assert Path(theirs["file_path"]).exists()

    def test_an_in_use_item_deletes_and_reports_its_use(self, api, tmp_path, monkeypatch):
        # Single delete's rule: use never blocks. The project keeps its
        # snapshot reference, and the answer carries the count.
        profile = _profile(api, ANON, "Bulk Delete In Use")
        photo = _upload(api, profile["id"], ANON, tmp_path, "face.jpg")
        monkeypatch.setattr(api.storage_service, "delete_asset", lambda u, a: True)
        from models import AttachAssetRequest, CreateStudioProjectRequest
        project = _run(api.create_studio_project(
            payload=CreateStudioProjectRequest(brand_profile_id=profile["id"]),
            user_id=ANON,
        ))
        _run(api.attach_asset_to_project(
            project_id=project["id"],
            payload=AttachAssetRequest(asset_id=photo["id"]),
            user_id=ANON,
        ))

        response = _bulk(api, [photo["id"]])

        assert response["deleted"] == [photo["id"]]
        result = response["results"][0]
        assert result["usage_count"] == 1
        assert result["note"] and "1 project(s)" in result["note"]
        assert _listed_ids(api, profile["id"]) == []
        # The project's history is not rewritten by the delete.
        row = _run(api.get_studio_project(project["id"], ANON))
        attached = row.get("assets") or []
        assert any(a.get("asset_id") == photo["id"] for a in attached)

    def test_an_empty_selection_is_refused(self, api):
        from models import BulkDeleteAssetsRequest
        with pytest.raises(HTTPException) as err:
            _run(api.bulk_delete_assets(
                payload=BulkDeleteAssetsRequest(asset_ids=[]), user_id=ANON))
        assert err.value.status_code == 400

    def test_blank_ids_alone_are_refused(self, api):
        with pytest.raises(HTTPException) as err:
            _bulk(api, ["", "   "])
        assert err.value.status_code == 400

    def test_a_duplicate_id_deletes_once(self, api, tmp_path, monkeypatch):
        profile = _profile(api, ANON, "Bulk Delete Dupe")
        photo = _upload(api, profile["id"], ANON, tmp_path, "dupe.jpg")
        monkeypatch.setattr(api.storage_service, "delete_asset", lambda u, a: True)

        response = _bulk(api, [photo["id"], photo["id"]])

        assert response["deleted"] == [photo["id"]]
        assert response["failed"] == []


class TestSingleDeleteStands:
    def test_single_delete_still_deletes_and_reports(self, api, tmp_path, monkeypatch):
        profile = _profile(api, ANON, "Single Delete Stands")
        photo = _upload(api, profile["id"], ANON, tmp_path, "single.jpg")
        monkeypatch.setattr(api.storage_service, "delete_asset", lambda u, a: True)

        response = _run(api.delete_asset(photo["id"], ANON))

        assert response["deleted"] == photo["id"]
        assert response["usage_count"] == 0
        assert response["note"] is None
        assert _listed_ids(api, profile["id"]) == []

    def test_single_delete_of_a_missing_asset_still_404s(self, api):
        with pytest.raises(HTTPException) as err:
            _run(api.delete_asset("no-such-asset", ANON))
        assert err.value.status_code == 404
