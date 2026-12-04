"""
Chunked library uploads (ADR 0389).

A file past 8 MB cannot arrive in one request on the hosted app: the host
answers any single HTTP/1 request over 32 MiB with a 413 before this app
runs. So the browser slices a large clip into parts, the server stages them
under one upload id, and the complete call joins them and takes the exact
store path a single-shot upload takes.

Everything asserted here is about that protocol and about the single-shot
path staying what it was: order-free assembly, refusal of gaps, oversize
parts and foreign upload ids, the library's own kind/extension rules, and a
row that matches the single-shot row field for field.
"""
import asyncio
import importlib
import io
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

PORTRAIT_BYTES = (BACKEND_DIR / "storage" / "samples" / "test_portrait.jpg").read_bytes()


def _run(coro):
    return asyncio.run(coro)


@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-assetparts-")
    os.environ["TURSO_DATABASE_URL"] = ""
    os.environ["OPENROUTER_API_KEY"] = "test-key-not-real"
    os.environ["CLERK_JWKS_URL"] = ""

    if "server" in sys.modules:
        del sys.modules["server"]
    server = importlib.import_module("server")
    server.DB_PATH = Path(tmpdir) / "test.db"
    server.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    server.pipeline.ASSETS_DIR = Path(tmpdir) / "assets"
    server.pipeline.UPLOADS_DIR = Path(tmpdir) / "uploads"
    server.pipeline.ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    server.pipeline.UPLOADS_DIR.mkdir(parents=True, exist_ok=True)

    asyncio.run(server.init_db())
    try:
        yield server
    finally:
        sys.modules.pop("server", None)


def _profile(api, name="Chunked uploads", user_id=ANON):
    from models import ApproveAppProfileRequest, BrandProfileCreateRequest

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
    ), user_id=user_id))
    _run(api.approve_app_profile(
        profile_id=profile["id"], payload=ApproveAppProfileRequest(), user_id=user_id))
    return profile


def _upload(name="clip.mp4", data=b"x" * 16, content_type=None):
    from starlette.datastructures import UploadFile
    headers = {"content-type": content_type} if content_type else None
    return UploadFile(filename=name, file=io.BytesIO(data), headers=headers)


def _send_parts(api, upload_id, chunks, profile_id, kind="screen_recording", user_id=ANON, total=None):
    total = len(chunks) if total is None else total
    for index, data in enumerate(chunks):
        _run(api.upload_asset_part(
            upload_id=upload_id, index=index, total=total, profile_id=profile_id,
            kind=kind, chunk=_upload(name=f"part-{index}.bin", data=data), user_id=user_id))


def _complete(api, upload_id, profile_id, *, kind="screen_recording", filename="clip.mp4",
              total=2, label="", notes="", rights_confirmed=True, content_type="video/mp4",
              user_id=ANON):
    from models import AssetUploadCompleteRequest
    return _run(api.complete_asset_upload(
        upload_id=upload_id,
        payload=AssetUploadCompleteRequest(
            profile_id=profile_id, kind=kind, filename=filename, total=total,
            content_type=content_type, label=label, notes=notes,
            rights_confirmed=rights_confirmed),
        user_id=user_id))


def _row_count(api):
    return _run(api._fetch_one("SELECT COUNT(*) AS n FROM assets"))["n"]


class TestChunkedAssetUpload:
    @pytest.fixture(autouse=True)
    def _no_angle_generation(self, monkeypatch):
        # Approving a profile would otherwise call the model with a fake key.
        from routers import brands

        async def skip_angles(*_):
            pass

        monkeypatch.setattr(brands, "_auto_generate_content_angles", skip_angles)

    def test_parts_assemble_in_order_even_when_sent_out_of_order(self, api):
        profile = _profile(api)
        upload_id = str(uuid.uuid4())
        chunks = [b"A" * 100, b"B" * 100, b"C" * 100]
        for index in (2, 0, 1):
            _run(api.upload_asset_part(
                upload_id=upload_id, index=index, total=3, profile_id=profile["id"],
                kind="screen_recording", chunk=_upload(name=f"part-{index}.bin", data=chunks[index]),
                user_id=ANON))
        created = _complete(api, upload_id, profile["id"], total=3)
        assert created["kind"] == "screen_recording"
        assert Path(created["file_path"]).read_bytes() == b"".join(chunks)
        assert created["name"] == "clip.mp4"
        assert created["rights_confirmed"] is True

    def test_a_chunked_row_matches_the_single_shot_row(self, api):
        profile = _profile(api, "Row parity")
        single = _run(api.upload_asset(
            profile_id=profile["id"], kind="screenshot",
            file=_upload(name="shot.png", data=PORTRAIT_BYTES, content_type="image/png"),
            label="Shot", notes="A note", rights_confirmed=True, user_id=ANON))
        upload_id = str(uuid.uuid4())
        _send_parts(api, upload_id, [PORTRAIT_BYTES[:100], PORTRAIT_BYTES[100:]],
                    profile["id"], kind="screenshot")
        chunked = _complete(
            api, upload_id, profile["id"], kind="screenshot", filename="shot.png",
            label="Shot", notes="A note", content_type="image/png")
        assert set(chunked) == set(single)
        for key in ("kind", "name", "label", "notes", "content_type", "rights_confirmed",
                    "status", "brand_profile_id", "user_id", "face_count"):
            assert chunked[key] == single[key], key
        assert chunked["id"] != single["id"]
        # Counted by id: the module's other tests share this database.
        assert _run(api._fetch_one(
            "SELECT COUNT(*) AS n FROM assets WHERE id IN (?, ?)",
            (single["id"], chunked["id"])))["n"] == 2

    def test_complete_rejects_a_missing_part_and_stores_nothing(self, api):
        profile = _profile(api, "Missing part")
        before = _row_count(api)
        upload_id = str(uuid.uuid4())
        _send_parts(api, upload_id, [b"A" * 10, b"C" * 10], profile["id"], total=3)
        # Only parts 0 and 1 arrived; part 2 never did.
        with pytest.raises(HTTPException) as err:
            _complete(api, upload_id, profile["id"], total=3)
        assert err.value.status_code == 409
        assert "2" in err.value.detail
        assert _row_count(api) == before

    def test_a_part_bigger_than_the_ceiling_is_refused(self, api):
        profile = _profile(api, "Oversize part")
        with pytest.raises(HTTPException) as err:
            _run(api.upload_asset_part(
                upload_id=str(uuid.uuid4()), index=0, total=1, profile_id=profile["id"],
                kind="screen_recording",
                chunk=_upload(name="huge.bin", data=b"z" * (api.ASSET_PART_MAX_BYTES + 1)),
                user_id=ANON))
        assert err.value.status_code == 413

    def test_too_many_parts_are_refused(self, api):
        profile = _profile(api, "Too many parts")
        with pytest.raises(HTTPException) as err:
            _run(api.upload_asset_part(
                upload_id=str(uuid.uuid4()), index=0, total=api.ASSET_MAX_PARTS + 1,
                profile_id=profile["id"], kind="screen_recording",
                chunk=_upload(name="part.bin", data=b"x"), user_id=ANON))
        assert err.value.status_code == 400
        assert str(api.ASSET_MAX_PARTS) in err.value.detail

    def test_a_non_uuid_upload_id_is_refused(self, api):
        profile = _profile(api, "Bad id")
        with pytest.raises(HTTPException) as err:
            _run(api.upload_asset_part(
                upload_id="../evil", index=0, total=1, profile_id=profile["id"],
                kind="screen_recording", chunk=_upload(name="part.bin", data=b"x"), user_id=ANON))
        assert err.value.status_code == 400

    def test_parts_belong_to_the_uploader(self, api):
        profile = _profile(api, "Owned parts")
        upload_id = str(uuid.uuid4())
        _send_parts(api, upload_id, [b"A" * 10], profile["id"])
        with pytest.raises(HTTPException) as err:
            _run(api.upload_asset_part(
                upload_id=upload_id, index=0, total=1, profile_id=profile["id"],
                kind="screen_recording", chunk=_upload(name="part.bin", data=b"H"), user_id=OTHER))
        assert err.value.status_code == 404
        with pytest.raises(HTTPException) as err:
            _complete(api, upload_id, profile["id"], total=1, user_id=OTHER)
        assert err.value.status_code == 404

    def test_a_profile_the_caller_does_not_own_is_refused(self, api):
        profile = _profile(api, "Foreign profile")
        with pytest.raises(HTTPException) as err:
            _run(api.upload_asset_part(
                upload_id=str(uuid.uuid4()), index=0, total=1, profile_id=profile["id"],
                kind="screen_recording", chunk=_upload(name="part.bin", data=b"x"), user_id=OTHER))
        assert err.value.status_code == 404

    def test_the_library_kind_and_extension_rules_still_apply(self, api):
        profile = _profile(api, "Rules")
        with pytest.raises(HTTPException) as err:
            _run(api.upload_asset_part(
                upload_id=str(uuid.uuid4()), index=0, total=1, profile_id=profile["id"],
                kind="logo", chunk=_upload(name="part.bin", data=b"x"), user_id=ANON))
        assert err.value.status_code == 400
        assert "cannot be uploaded" in err.value.detail

        upload_id = str(uuid.uuid4())
        _send_parts(api, upload_id, [b"x" * 10], profile["id"], kind="character_reference")
        with pytest.raises(HTTPException) as err:
            _complete(api, upload_id, profile["id"], kind="character_reference",
                      filename="clip.mp4", total=1)
        assert err.value.status_code == 400
        assert "must be one of" in err.value.detail

    def test_an_empty_upload_is_refused(self, api):
        profile = _profile(api, "Empty")
        upload_id = str(uuid.uuid4())
        _send_parts(api, upload_id, [b""], profile["id"])
        with pytest.raises(HTTPException) as err:
            _complete(api, upload_id, profile["id"], total=1)
        assert err.value.status_code == 400
        assert "empty" in err.value.detail

    def test_complete_cleans_up_its_staged_parts(self, api):
        profile = _profile(api, "Cleanup")
        upload_id = str(uuid.uuid4())
        _send_parts(api, upload_id, [b"A" * 10, b"B" * 10], profile["id"])
        _complete(api, upload_id, profile["id"])
        assert not (api.pipeline.UPLOADS_DIR / "asset-parts" / upload_id).exists()

    def test_complete_rejects_an_unknown_upload(self, api):
        profile = _profile(api, "Unknown upload")
        with pytest.raises(HTTPException) as err:
            _complete(api, str(uuid.uuid4()), profile["id"])
        assert err.value.status_code == 404
