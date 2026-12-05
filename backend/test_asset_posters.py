"""
Server posters for video assets: the demo picker's tiles must show a picture.

Kasra's live report (Dec 4 2026): Create's "Pick the demo behind the
character" pop-up showed his screen recordings as empty dark rectangles.
The client fix — seek the tile's <video> a breath into the clip — is
deployed, and his clips still paint nothing: his browser does not decode
a frame from those files in that seat. Assets therefore get what History
generations already have: a JPEG extracted once on the server (the
standing 0.5s frame), stored through the asset's own storage path,
recorded on the asset row, and served as a plain signed image
(`poster_url`). Clips uploaded before posters existed gain one lazily on
first read and keep it; a poster that cannot be made never breaks the
upload or the read — the asset simply stands poster-less, as before.
"""
import asyncio
import importlib
import os
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

import pytest
from fastapi import HTTPException

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import media_signing
import posters
import storage_service

ANON = "anonymous"

PORTRAIT_BYTES = (BACKEND_DIR / "storage" / "samples" / "test_portrait.jpg").read_bytes()


def _run(coro):
    return asyncio.run(coro)


@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-assetposter-")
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


@pytest.fixture()
def clip(tmp_path):
    """A real one-second clip with picture content at the 0.5s frame."""
    target = tmp_path / "capture.mp4"
    proc = subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
         "-f", "lavfi", "-i", "testsrc=size=540x960:rate=30:duration=1",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(target)],
        capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    return target


def _profile(api, name="Poster Assets"):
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
    ), user_id=ANON))
    _run(api.approve_app_profile(
        profile_id=p["id"], payload=ApproveAppProfileRequest(), user_id=ANON))
    return _run(api.get_app_profile(p["id"], ANON))


def _upload(api, profile_id, kind, filename, src: Path):
    from fastapi import UploadFile
    with open(src, "rb") as fh:
        return _run(api.upload_asset(
            profile_id=profile_id,
            kind=kind,
            file=UploadFile(filename=filename, file=fh),
            label="",
            notes="",
            rights_confirmed=True,
            user_id=ANON,
        ))


def _insert_legacy_clip(api, profile_id, source: Path) -> str:
    """A screen recording from before posters existed: file + row, no poster."""
    asset_id = str(uuid.uuid4())
    target = api.pipeline.ASSETS_DIR / profile_id / f"{asset_id}.mp4"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(source.read_bytes())
    _run(api._execute(
        """INSERT INTO assets
           (id, brand_profile_id, kind, name, label, notes, file_path, content_type,
            duration_seconds, face_count, rights_confirmed, status, created_at, updated_at, user_id)
           VALUES (?, ?, 'screen_recording', 'legacy.mp4', '', '', ?, 'video/mp4',
                   1.0, NULL, 1, 'active', '2026-01-01T00:00:00', '2026-01-01T00:00:00', ?)""",
        (asset_id, profile_id, str(target), ANON),
    ))
    return asset_id


class TestUploadPoster:
    def test_video_upload_produces_a_poster_and_the_payload_carries_its_url(self, api, clip):
        profile = _profile(api)
        created = _upload(api, profile["id"], "screen_recording", "capture.mp4", clip)

        poster_url = created.get("poster_url")
        assert poster_url, "a video upload must answer with its poster URL"
        assert poster_url.startswith(f"/api/media/asset-posters/{created['id']}?")

        row = _run(api._fetch_one("SELECT * FROM assets WHERE id = ?", (created["id"],)))
        assert row.get("poster_path"), "the poster must be recorded on the asset row"
        poster_file = Path(row["poster_path"])
        assert posters.is_usable_poster(poster_file), "the recorded poster must be a real JPEG on disk"

    def test_still_upload_has_no_poster(self, api, tmp_path):
        profile = _profile(api)
        photo = tmp_path / "portrait.jpg"
        photo.write_bytes(PORTRAIT_BYTES)
        created = _upload(api, profile["id"], "character_reference", "portrait.jpg", photo)
        assert not created.get("poster_url"), "a still is its own picture — no poster is made"


class TestLegacyBackfill:
    def test_first_list_gives_a_poster_and_the_second_does_not_regenerate(
            self, api, clip, monkeypatch):
        profile = _profile(api)
        asset_id = _insert_legacy_clip(api, profile["id"], clip)

        calls = []
        real_generate = posters.generate_poster

        def counting_generate(video, poster, width=480):
            calls.append(str(poster))
            return real_generate(video, poster, width=width)

        monkeypatch.setattr(posters, "generate_poster", counting_generate)

        first = _run(api.list_assets(profile_id=profile["id"], user_id=ANON))
        mine = [a for a in first["assets"] if a["id"] == asset_id]
        assert len(mine) == 1
        assert mine[0].get("poster_url"), "a legacy clip must gain its poster on first read"
        assert mine[0]["poster_url"].startswith(f"/api/media/asset-posters/{asset_id}?")
        assert len(calls) == 1, f"expected exactly one poster encode, got {len(calls)}"

        second = _run(api.list_assets(profile_id=profile["id"], user_id=ANON))
        mine = [a for a in second["assets"] if a["id"] == asset_id]
        assert mine[0].get("poster_url"), "the second read must still carry the poster URL"
        assert len(calls) == 1, "the second read must serve the recorded poster, not re-encode"

    def test_poster_failure_never_breaks_the_read(self, api, clip, monkeypatch):
        profile = _profile(api)
        asset_id = _insert_legacy_clip(api, profile["id"], clip)
        monkeypatch.setattr(posters, "generate_poster", lambda *a, **k: False)

        listed = _run(api.list_assets(profile_id=profile["id"], user_id=ANON))
        mine = [a for a in listed["assets"] if a["id"] == asset_id]
        assert len(mine) == 1, "the asset itself must still be served"
        assert not mine[0].get("poster_url"), "a failed poster leaves the asset poster-less, not broken"

    def test_poster_failure_never_breaks_the_upload(self, api, clip, monkeypatch):
        profile = _profile(api)
        monkeypatch.setattr(posters, "generate_poster", lambda *a, **k: False)
        created = _upload(api, profile["id"], "screen_recording", "capture.mp4", clip)
        assert created.get("id"), "the upload itself must still succeed"
        assert not created.get("poster_url")


class TestPosterRoute:
    def test_route_serves_the_jpeg_and_refuses_a_bad_signature(self, api, clip):
        profile = _profile(api)
        created = _upload(api, profile["id"], "screen_recording", "capture.mp4", clip)
        asset_id = created["id"]
        row = _run(api._fetch_one("SELECT * FROM assets WHERE id = ?", (asset_id,)))

        signed = media_signing.build_signed_asset_poster_path(asset_id)
        query = dict(part.split("=", 1) for part in signed.split("?", 1)[1].split("&"))
        response = _run(api.serve_asset_poster(asset_id, sig=query["sig"], exp=query["exp"]))
        assert Path(response.path) == Path(row["poster_path"])
        assert response.media_type == "image/jpeg"

        with pytest.raises(HTTPException) as refused:
            _run(api.serve_asset_poster(asset_id, sig="0" * 64, exp=query["exp"]))
        assert refused.value.status_code == 404


class TestAssetPosterStorage:
    def test_poster_round_trips_through_the_asset_namespace(self, tmp_path, monkeypatch):
        stored = {}

        class Client:
            def upload_file(self, filename, bucket, key, ExtraArgs=None):
                stored[key] = Path(filename).read_bytes()

            def download_file(self, bucket, key, filename):
                Path(filename).write_bytes(stored[key])

            def delete_object(self, Bucket=None, Key=None):
                stored.pop(Key, None)

        monkeypatch.setattr(storage_service, "_get_client", lambda: Client())
        monkeypatch.setattr(storage_service, "is_configured", lambda: True)

        poster = tmp_path / "poster.jpg"
        poster.write_bytes(b"\xff\xd8\xff" + b"\x00" * 1024)
        assert storage_service.upload_asset_poster(ANON, "asset-1", poster)
        key = next(iter(stored))
        assert key == f"{ANON}/assets/asset-1.poster.jpg", key

        back = tmp_path / "back.jpg"
        assert storage_service.download_asset_poster(ANON, "asset-1", back)
        assert back.read_bytes() == poster.read_bytes()

        assert storage_service.delete_asset_poster(ANON, "asset-1")
        assert not stored
