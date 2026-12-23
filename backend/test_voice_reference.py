"""
The presenter's voice reference, sent direct to the video model
(Kasra's order, Dec 22 2026).

The claim under test: a founder can upload one audio clip of the
presenter's voice in the character's voice setup — no clone, no
second service, no new key — and a talking render then carries
that clip to the video model itself, as an audio entry in
input_references, beside the model's identity input. The clip rides only
on a talking render: the silent pick keeps meaning a silent
presenter, so a silent render never carries it. And when the
founder has picked the saved clone ("My voice", the Dec 21 2026
overlay road), the overlay owns the render's voice and the
reference does not ride — one render, one voice road.

The first live renders settled the carriage the same night
(Dec 22 2026), and the pins below hold the settled shapes:
HeyGen refused the clip beside the pinned first frame (its
image-to-video mode takes no input_references beside a
first_frame image), so on HeyGen a render carrying the clip
sends the photo as a reference image instead and pins no
frame; Muse refused the clip as a data URI ("Invalid upload
request") — its endpoint takes an audio reference only as a
public HTTPS URL it can fetch — and then refused the clip at
the app's blanket media URL as text/plain, because that
mount lets the server guess the file's type. So on Muse the
clip rides at the app's provider-media route, which states
the clip's real audio type outright, while the photo stays
a data-URI image reference. The HeyGen half was proven by
Kasra's live render the same night — the presenter spoke in
his voice; whether Muse speaks in it is still its next live
render's to settle. No provider key is reachable from the
build environment, so these pins hold the app's own
contract — the storage, the resolution, and the exact wire
shape the request leaves with. The provider is faked at the
transport throughout.
"""
import asyncio
import importlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

import pytest
from fastapi import HTTPException
from starlette.datastructures import UploadFile

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import ai_service
import video_providers as vp
from routers import voice_reference

ANON = "anonymous"

FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")
needs_ffmpeg = pytest.mark.skipif(
    not (FFMPEG and FFPROBE), reason="ffmpeg/ffprobe not on PATH"
)


@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-voiceref-")
    os.environ.pop("TURSO_DATABASE_URL", None)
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
        server.pipeline.VIDEOS_DIR, server.pipeline.GENERATED_DIR,
        server.pipeline.ASSETS_DIR,
    )
    server.pipeline.VIDEOS_DIR = Path(tmpdir) / "videos"
    server.pipeline.GENERATED_DIR = Path(tmpdir) / "generated"
    server.pipeline.ASSETS_DIR = Path(tmpdir) / "assets"
    for folder in (
        server.pipeline.VIDEOS_DIR, server.pipeline.GENERATED_DIR,
        server.pipeline.ASSETS_DIR,
    ):
        folder.mkdir(parents=True, exist_ok=True)

    asyncio.run(server.init_db())
    try:
        yield server
    finally:
        (server.pipeline.VIDEOS_DIR, server.pipeline.GENERATED_DIR,
         server.pipeline.ASSETS_DIR) = original
        sys.modules.pop("server", None)


def _run(coro):
    return asyncio.run(coro)


def _profile(api, name="Taskly"):
    from models import BrandProfileCreateRequest
    return _run(api.create_brand(payload=BrandProfileCreateRequest(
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


def _tone_mp3(path: Path, seconds: float, freq: int = 440) -> Path:
    subprocess.run(
        [FFMPEG, "-y", "-v", "error", "-f", "lavfi",
         "-i", f"sine=frequency={freq}:duration={seconds}",
         "-c:a", "libmp3lame", str(path)],
        check=True, capture_output=True,
    )
    return path


def _upload(path: Path, filename: str) -> UploadFile:
    return UploadFile(filename=filename, file=io.BytesIO(path.read_bytes()))


def _give_reference(api, profile_id: str, tmp_path: Path, seconds: float = 6):
    clip = _tone_mp3(tmp_path / f"ref-{uuid.uuid4().hex[:8]}.mp3", seconds)
    return _run(voice_reference.upload_profile_voice_reference(
        profile_id, file=_upload(clip, "my-voice.mp3"), user_id=ANON))


# ---------------------------------------------------------------------------
# The seat: upload, replace, delete
# ---------------------------------------------------------------------------

@needs_ffmpeg
class TestReferenceSeat:
    def test_state_read_starts_empty(self, api):
        profile = _profile(api)
        state = _run(voice_reference.get_profile_voice_reference(
            profile["id"], user_id=ANON))
        assert state["reference"] is None

    def test_an_upload_saves_the_clip_on_the_character(self, api, tmp_path):
        profile = _profile(api)
        state = _give_reference(api, profile["id"], tmp_path)
        reference = state["reference"]
        assert reference is not None
        assert reference["asset_id"]
        assert reference["at"]
        assert reference["media_url"]
        # The clip stands in the library as an audio asset, and
        # the profile points at it.
        asset = _run(api._fetch_one(
            "SELECT * FROM assets WHERE id = ?", (reference["asset_id"],)))
        assert asset["kind"] == "voice_reference"
        assert asset["duration_seconds"] >= 5
        row = _run(api._fetch_one(
            "SELECT voice_reference_asset_id FROM brand_profiles WHERE id = ?",
            (profile["id"],)))
        assert row["voice_reference_asset_id"] == reference["asset_id"]

    def test_an_upload_needs_no_key_and_no_agreement(self, api, tmp_path):
        # The direct route's whole point: no voice-service key
        # stands anywhere in this fixture's world, and no
        # agreement or transcript is asked for — the upload alone
        # saves the reference.
        profile = _profile(api)
        state = _give_reference(api, profile["id"], tmp_path)
        assert state["reference"] is not None

    def test_a_non_audio_file_is_refused(self, api, tmp_path):
        profile = _profile(api)
        clip = _tone_mp3(tmp_path / "ref.mp3", 6)
        with pytest.raises(HTTPException) as refused:
            _run(voice_reference.upload_profile_voice_reference(
                profile["id"], file=_upload(clip, "photo.png"), user_id=ANON))
        assert refused.value.status_code == 400

    def test_an_unreadable_clip_is_refused(self, api, tmp_path):
        profile = _profile(api)
        junk = tmp_path / "junk.mp3"
        junk.write_bytes(b"this is not audio at all" * 16)
        with pytest.raises(HTTPException) as refused:
            _run(voice_reference.upload_profile_voice_reference(
                profile["id"], file=_upload(junk, "junk.mp3"), user_id=ANON))
        assert refused.value.status_code == 400
        state = _run(voice_reference.get_profile_voice_reference(
            profile["id"], user_id=ANON))
        assert state["reference"] is None

    def test_a_new_upload_replaces_the_old_clip_whole(self, api, tmp_path):
        profile = _profile(api)
        first = _give_reference(api, profile["id"], tmp_path)["reference"]
        second = _give_reference(api, profile["id"], tmp_path)["reference"]
        assert second["asset_id"] != first["asset_id"]
        gone = _run(api._fetch_one(
            "SELECT * FROM assets WHERE id = ?", (first["asset_id"],)))
        assert gone is None
        row = _run(api._fetch_one(
            "SELECT voice_reference_asset_id FROM brand_profiles WHERE id = ?",
            (profile["id"],)))
        assert row["voice_reference_asset_id"] == second["asset_id"]

    def test_delete_removes_the_clip_and_the_pointer(self, api, tmp_path):
        profile = _profile(api)
        reference = _give_reference(api, profile["id"], tmp_path)["reference"]
        state = _run(voice_reference.delete_profile_voice_reference(
            profile["id"], user_id=ANON))
        assert state["reference"] is None
        gone = _run(api._fetch_one(
            "SELECT * FROM assets WHERE id = ?", (reference["asset_id"],)))
        assert gone is None

    def test_deleting_the_clip_in_the_library_clears_the_character(self, api, tmp_path):
        profile = _profile(api)
        reference = _give_reference(api, profile["id"], tmp_path)["reference"]
        _run(api.delete_asset(reference["asset_id"], user_id=ANON))
        state = _run(voice_reference.get_profile_voice_reference(
            profile["id"], user_id=ANON))
        assert state["reference"] is None

    def test_the_generic_upload_refuses_a_voice_reference(self, api, tmp_path):
        profile = _profile(api)
        clip = _tone_mp3(tmp_path / "ref.mp3", 6)
        with pytest.raises(HTTPException) as refused:
            _run(api.upload_asset(
                profile["id"], kind="voice_reference",
                file=_upload(clip, "ref.mp3"),
                label="", notes="", rights_confirmed=True, user_id=ANON,
            ))
        assert refused.value.status_code == 400
        assert "voice setup" in refused.value.detail

    def test_another_account_cannot_see_the_reference(self, api):
        profile = _profile(api)
        with pytest.raises(HTTPException) as refused:
            _run(voice_reference.get_profile_voice_reference(
                profile["id"], user_id="someone-else"))
        assert refused.value.status_code == 404


# ---------------------------------------------------------------------------
# The resolution: whose renders carry the clip
# ---------------------------------------------------------------------------

class TestReferenceResolution:
    WITH_CLIP = {"voice_reference_asset_id": "asset-1"}
    WITHOUT_CLIP = {"voice_reference_asset_id": ""}

    def test_a_talking_render_with_a_clip_carries_it(self, api):
        assert api.resolve_voice_reference(self.WITH_CLIP, "talking", "model") is True

    def test_the_silent_pick_never_carries_it(self, api):
        # The care point, pinned: silent means a silent presenter,
        # so the reference stays home however it was picked.
        assert api.resolve_voice_reference(self.WITH_CLIP, "silent", "model") is False

    def test_the_clone_pick_owns_its_renders_voice(self, api):
        # "My voice" is the overlay road: the clone's speech is
        # laid over the finished render, so the model's own take
        # is not also steered by the clip — one render, one road.
        assert api.resolve_voice_reference(self.WITH_CLIP, "talking", "mine") is False

    def test_no_clip_no_carriage(self, api):
        assert api.resolve_voice_reference(self.WITHOUT_CLIP, "talking", "model") is False
        assert api.resolve_voice_reference({}, "talking", "model") is False
        assert api.resolve_voice_reference(None, "talking", "model") is False


# ---------------------------------------------------------------------------
# The submit: the clip reaches the one render call
# ---------------------------------------------------------------------------

_FAKE_STRATEGY = {
    "strategy_summary": "Stop opening a blank page.",
    "audience_problem": "Starting is harder than doing.",
    "emotional_triggers": ["frustration"],
    "hook_concept": "Name the blank page",
    "hook_line": "You do not have a writing problem.",
    "hook_promise": "One prompt gets you going.",
    "hook_action": "Look straight down the lens.",
    "messaging_pillars": ["one prompt at a time"],
    "primary_feature": "Task timer",
    "desired_outcome": "A finished page",
    "differentiation_beat": "It works offline.",
    "cta_strategy": "Try it free",
    "scene": {"environment": "kitchen"},
    "performance": {"movement": "still"},
    "segments": [{
        "index": 0, "role": "hook", "seconds": 5,
        "goal": "name the problem",
        "script": "You do not have a writing problem.",
        "action": "hold the look",
    }],
    "continuity_contract": {
        "established": ["kitchen"],
        "must_not_change": ["shirt"],
        "do_not_repeat": ["the opening line"],
    },
}


def _ready_project(api, name):
    """test_voice_clone.py's ready-project shape: an approved
    profile, a template, a face asset, a stamped strategy, marked
    ready."""
    from models import (
        ApproveAppProfileRequest, BrandProfileCreateRequest,
        CreateStudioProjectRequest, now_iso,
    )
    profile = _run(api.create_brand(payload=BrandProfileCreateRequest(
        brand_name=name,
        app_category="Productivity",
        brand_description="A focus timer for people who stall on starting.",
        core_features=["Task timer"],
        usage_moments=["Starting a task they have been avoiding"],
        outcome_statements=[{
            "outcome": "Starting without stalling on setup",
            "who_feels_it": "people who stall on starting",
            "from_feature": "Task timer",
            "how_it_helps": "The timer starts in one tap so there is nothing to set up",
        }],
        claims_approved=["3-day free trial"],
        claims_banned=["cures anxiety"],
    ), user_id=ANON))
    _run(api.approve_app_profile(
        profile_id=profile["id"], payload=ApproveAppProfileRequest(),
        user_id=ANON))
    template = _run(api.list_templates(q="Stop Doing This", user_id=ANON))["templates"][0]
    project = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
        brand_profile_id=profile["id"],
        template_id=template["id"],
        duration_seconds=20,
        objective="demonstrate_feature",
    ), user_id=ANON))
    face = Path(tempfile.mkdtemp(prefix="tiktok-voiceref-")) / "face.png"
    face.write_bytes(bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
        "0000000d49444154789c626001000000ffff0300000600055d3866680000000049454e44ae426082"))
    asset_id = str(uuid.uuid4())
    now = now_iso()
    _run(api._execute(
        "INSERT INTO assets (id, brand_profile_id, kind, name, file_path, label,"
        " created_at, updated_at, user_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (asset_id, profile["id"], "character_reference", "Founder face",
         str(face), "Founder face", now, now, ANON)))
    assets = [{
        "asset_id": asset_id, "kind": "character_reference",
        "label": "Founder face", "file_path": str(face),
    }]
    _run(api._execute(
        """UPDATE studio_projects SET assets = ?, hook_line = ?, script = ?,
              status = 'ready_for_generation', script_version = 1,
              strategy = ?, strategy_version = 1, strategy_script_version = 1
           WHERE id = ?""",
        (json.dumps(assets), "Stop writing empty pages",
         "A short script for the app.", json.dumps(_FAKE_STRATEGY),
         project["id"])))
    return _run(api.get_studio_project(project["id"], ANON)), profile


def _mock_submit(api, monkeypatch):
    calls = []

    async def fake_generate_video(**kwargs):
        calls.append(kwargs)
        return {"id": f"job-{len(calls)}", "status": "queued",
                "usage": {"cost": 0.25}}

    monkeypatch.setattr(api, "generate_video", fake_generate_video)
    return calls


@needs_ffmpeg
class TestSubmitCarriesTheReference:
    @pytest.fixture(autouse=True)
    def _stub_text_calls(self, monkeypatch):
        from routers import brands

        async def skip_text(*args, **kwargs):
            return None

        monkeypatch.setattr(brands, "_auto_generate_content_angles", skip_text)
        monkeypatch.setattr(ai_service, "assess_spoken_quality_with_model", skip_text)

    def _submit(self, api, monkeypatch, name, *, voice_mode, voice_source="model",
                with_reference=False, with_clone=False, tmp_path=None, model=None):
        from models import StudioGenerationRequest, UpdateStudioProjectRequest
        calls = _mock_submit(api, monkeypatch)
        project, profile = _ready_project(api, name)
        if with_reference:
            _give_reference(api, profile["id"], tmp_path)
        if with_clone:
            _run(api._execute(
                "UPDATE brand_profiles SET voice_id = 'fish-voice-1' WHERE id = ?",
                (profile["id"],)))
        _run(api.update_studio_project(
            project["id"],
            UpdateStudioProjectRequest(
                voice_mode=voice_mode, voice_source=voice_source),
            ANON))
        _run(api.submit_project_generation(
            project_id=project["id"],
            payload=StudioGenerationRequest(model=model),
            user_id=ANON))
        assert len(calls) == 1
        return calls[0]

    def test_a_talking_submit_carries_the_clip_as_a_data_uri(self, api, monkeypatch, tmp_path):
        call = self._submit(
            api, monkeypatch, "Ref Submit Talking",
            voice_mode="talking", with_reference=True, tmp_path=tmp_path)
        url = call.get("reference_audio_url") or ""
        assert url.startswith("data:audio/mpeg;base64,")

    def test_a_silent_submit_carries_nothing(self, api, monkeypatch, tmp_path):
        call = self._submit(
            api, monkeypatch, "Ref Submit Silent",
            voice_mode="silent", with_reference=True, tmp_path=tmp_path)
        assert not call.get("reference_audio_url")

    def test_a_clone_submit_carries_nothing(self, api, monkeypatch, tmp_path):
        # The character also carries a saved clone and the pick
        # stands on it: the overlay road owns this render's voice.
        call = self._submit(
            api, monkeypatch, "Ref Submit Clone",
            voice_mode="talking", voice_source="mine",
            with_reference=True, with_clone=True, tmp_path=tmp_path)
        assert not call.get("reference_audio_url")

    def test_a_submit_without_a_clip_is_unchanged(self, api, monkeypatch, tmp_path):
        call = self._submit(
            api, monkeypatch, "Ref Submit Bare",
            voice_mode="talking", with_reference=False, tmp_path=tmp_path)
        assert not call.get("reference_audio_url")

    def test_a_muse_submit_carries_the_clip_as_a_public_url(self, api, monkeypatch, tmp_path):
        # Muse's endpoint takes an audio reference only as a
        # public HTTPS URL it can fetch — the data URI HeyGen
        # accepts was refused live as an invalid upload — and
        # when the clip then rode at the app's blanket media
        # URL, the same endpoint read it as text/plain and
        # refused it again, because that mount lets the server
        # guess the file's type and the guess failed there. So
        # a Muse submit hands the provider call the clip's
        # provider-media URL: a route that states the clip's
        # real audio type outright (see TestProviderMediaRoute
        # below). The clip itself still rides; only its
        # carriage changes.
        monkeypatch.setattr(api, "PUBLIC_BASE_URL", "https://app.example.test")
        call = self._submit(
            api, monkeypatch, "Ref Submit Muse",
            voice_mode="talking", with_reference=True, tmp_path=tmp_path,
            model="muse-video-2")
        url = call.get("reference_audio_url") or ""
        assert url.startswith(
            "https://app.example.test/api/provider-media/voice-reference/")
        assert "/api/media/" not in url

    def test_a_muse_submit_with_no_public_base_refuses_loudly(self, api, monkeypatch, tmp_path):
        # With no public base configured there is no URL to
        # hand Muse, and the clip is never dropped quietly or
        # sent in the refused form: the submit refuses before
        # the provider call, in plain words.
        from models import StudioGenerationRequest, UpdateStudioProjectRequest
        monkeypatch.setattr(api, "PUBLIC_BASE_URL", "")
        calls = _mock_submit(api, monkeypatch)
        project, profile = _ready_project(api, "Ref Submit Muse No Base")
        _give_reference(api, profile["id"], tmp_path)
        _run(api.update_studio_project(
            project["id"],
            UpdateStudioProjectRequest(voice_mode="talking"),
            ANON))
        with pytest.raises(HTTPException) as caught:
            _run(api.submit_project_generation(
                project_id=project["id"],
                payload=StudioGenerationRequest(model="muse-video-2"),
                user_id=ANON))
        assert caught.value.status_code == 409
        assert "voice reference" in caught.value.detail
        assert calls == []


@needs_ffmpeg
class TestProviderMediaRoute:
    """The provider-facing seat that serves the clip to a
    model which takes its audio reference as a fetched URL.

    The claim under test: the route answers with the clip's
    real audio type stated outright — never the blanket media
    mount's guess, which reached Muse Video 2 as text/plain
    on the second live render — and it serves nothing but a
    standing voice reference: an unknown id, or an asset of
    any other kind, is a plain 404. The route carries no
    session: the provider's fetch has none to give, and the
    asset id it answers to is an unguessable UUID naming the
    same bytes the blanket mount already serves.
    """

    def test_the_route_serves_the_clip_with_its_audio_type(self, api, tmp_path):
        profile = _profile(api)
        state = _give_reference(api, profile["id"], tmp_path)
        response = _run(api.provider_voice_reference_media(
            state["reference"]["asset_id"]))
        assert response.status_code == 200
        assert response.media_type == "audio/mpeg"

    def test_an_unknown_asset_is_refused(self, api):
        with pytest.raises(HTTPException) as caught:
            _run(api.provider_voice_reference_media(str(uuid.uuid4())))
        assert caught.value.status_code == 404

    def test_a_non_reference_asset_is_refused(self, api, tmp_path):
        profile = _profile(api)
        state = _give_reference(api, profile["id"], tmp_path)
        asset_id = state["reference"]["asset_id"]
        _run(api._execute(
            "UPDATE assets SET kind = 'image' WHERE id = ?", (asset_id,)))
        with pytest.raises(HTTPException) as caught:
            _run(api.provider_voice_reference_media(asset_id))
        assert caught.value.status_code == 404


# ---------------------------------------------------------------------------
# The wire: the exact payload the request leaves with
# ---------------------------------------------------------------------------

def _capture(monkeypatch):
    """Run generate_video against a fake transport (the
    TestModelPayloads pattern) and return the payload it sent."""
    captured = {}

    class FakeResponse:
        status_code = 200

        def json(self):
            return {"id": "job-1", "status": "queued"}

        def raise_for_status(self):
            return None

    class FakeClient:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, json=None, headers=None):
            captured["url"] = url
            captured["payload"] = json
            return FakeResponse()

    monkeypatch.setattr(ai_service, "OPENROUTER_API_KEY", "test")
    monkeypatch.setattr(ai_service.httpx, "AsyncClient", FakeClient)
    return captured


def _face(tmp_path) -> Path:
    face = tmp_path / "face.png"
    face.write_bytes(bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
        "0000000d49444154789c626001000000ffff0300000600055d3866680000000049454e44ae426082"))
    return face


AUDIO_REF = {
    "type": "audio_url",
    "audio_url": {"url": "data:audio/mpeg;base64,AAAA"},
}


class TestAudioReferenceWire:
    def test_the_listing_facts_stand_in_both_records(self):
        # OpenRouter's live video model listing, read Dec 22 2026:
        # both studio models accept audio among their input
        # modalities. The capability records and the request
        # catalog carry that fact, and nothing else about the
        # models' records moved.
        for key in ("heygen-video-1", "muse-video-2"):
            assert vp.capability(key)["max_reference_audio"] == 1
            assert ai_service.VIDEO_MODELS[key]["supports_audio_reference"] is True

    def test_heygen_sends_the_photo_as_a_reference_when_audio_rides(self, monkeypatch, tmp_path):
        # The live settlement (Dec 22 2026): the first live
        # render with a voice clip standing was refused whole —
        # HeyGen Video 1 image-to-video accepts no
        # input_references beside a first_frame image (HTTP
        # 400), and the provider's own words named the road
        # out: pass the image as an input_reference instead, to
        # use reference-to-video. So when a voice clip rides,
        # the photo leaves the frame seat and rides as the
        # first reference, the clip rides after it, and no
        # frame_images leaves at all.
        captured = _capture(monkeypatch)
        face = _face(tmp_path)
        result = asyncio.run(ai_service.generate_video(
            "PROMPT", model="heygen-video-1", duration=10,
            reference_image_path=face,
            reference_audio_url=AUDIO_REF["audio_url"]["url"]))
        payload = captured["payload"]
        assert "frame_images" not in payload
        photo = {"type": "image_url", "image_url": {"url": ai_service.image_data_uri(face)}}
        assert payload["input_references"] == [photo, AUDIO_REF]
        assert result["continuity"]["reference_types"] == ["image_url", "audio_url"]
        assert result["continuity"]["dropped_anchors"] == []

    def test_heygen_still_drops_other_references_beside_the_frame(self, monkeypatch, tmp_path):
        # Untouched behaviour: with no audio in play, a reference
        # beside the pinned frame is still dropped and reported,
        # exactly as before this round.
        captured = _capture(monkeypatch)
        result = asyncio.run(ai_service.generate_video(
            "PROMPT", model="heygen-video-1", duration=10,
            reference_image_path=_face(tmp_path),
            reference_video_url="https://example.com/clip.mp4"))
        payload = captured["payload"]
        assert "input_references" not in payload
        assert result["continuity"]["dropped_anchors"] == ["clip"]

    def test_heygen_drops_the_clip_and_rides_photo_and_audio_as_references(self, monkeypatch, tmp_path):
        # A clip reference beside the photo still drops, as
        # before; what changed is only the photo's seat — with
        # a voice clip riding, the photo and the clip leave as
        # references together and no frame is pinned.
        captured = _capture(monkeypatch)
        face = _face(tmp_path)
        result = asyncio.run(ai_service.generate_video(
            "PROMPT", model="heygen-video-1", duration=10,
            reference_image_path=face,
            reference_video_url="https://example.com/clip.mp4",
            reference_audio_url=AUDIO_REF["audio_url"]["url"]))
        payload = captured["payload"]
        assert "frame_images" not in payload
        photo = {"type": "image_url", "image_url": {"url": ai_service.image_data_uri(face)}}
        assert payload["input_references"] == [photo, AUDIO_REF]
        assert result["continuity"]["dropped_anchors"] == ["clip"]
        assert result["continuity"]["reference_types"] == ["image_url", "audio_url"]

    def test_a_seam_frame_keeps_its_pin_and_the_audio_drops(self, monkeypatch, tmp_path):
        # The continuity seam frame is the one frame that must
        # stay pinned — it carries the face AND the scene the
        # last shot ended on — so it never moves into the
        # references. A voice clip cannot ride beside any
        # pinned frame (the same refusal), so the clip drops
        # and is reported, and the request leaves with the
        # frame alone: the clash shape is never sent.
        captured = _capture(monkeypatch)
        result = asyncio.run(ai_service.generate_video(
            "PROMPT", model="heygen-video-1", duration=10,
            continuity_frame_path=_face(tmp_path),
            reference_audio_url=AUDIO_REF["audio_url"]["url"]))
        payload = captured["payload"]
        assert payload["frame_images"][0]["frame_type"] == "first_frame"
        assert "input_references" not in payload
        assert result["continuity"]["dropped_anchors"] == ["audio"]

    def test_muse_carries_the_audio_beside_the_photo_reference(self, monkeypatch):
        # The shape the submit hands over for Muse (pinned at
        # the submit seat below): the photo rides as a data-URI
        # image reference, which every model that takes image
        # input accepts, and the clip rides as a public HTTPS
        # URL — the only audio form Muse's endpoint accepts.
        captured = _capture(monkeypatch)
        photo = {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}}
        audio = {"type": "audio_url", "audio_url": {
            "url": "https://app.example.test/api/provider-media/voice-reference/p1"}}
        asyncio.run(ai_service.generate_video(
            "PROMPT", model="muse-video-2", duration=10,
            input_references=[photo],
            reference_audio_url=audio["audio_url"]["url"]))
        payload = captured["payload"]
        assert payload["input_references"] == [photo, audio]
        assert "frame_images" not in payload

    def test_a_model_without_the_fact_still_drops_the_audio(self, monkeypatch, tmp_path):
        # The carriage is capability-driven, not universal: with
        # the listing fact removed, the frame-and-references drop
        # takes the audio with everything else, as before.
        import copy
        models = copy.deepcopy(ai_service.VIDEO_MODELS)
        models["heygen-video-1"]["supports_audio_reference"] = False
        monkeypatch.setattr(ai_service, "VIDEO_MODELS", models)
        captured = _capture(monkeypatch)
        result = asyncio.run(ai_service.generate_video(
            "PROMPT", model="heygen-video-1", duration=10,
            reference_image_path=_face(tmp_path),
            reference_audio_url=AUDIO_REF["audio_url"]["url"]))
        payload = captured["payload"]
        assert "input_references" not in payload
        assert result["continuity"]["dropped_anchors"] == ["audio"]

    def test_audio_data_uri_names_the_real_mime(self, tmp_path):
        mp3 = tmp_path / "clip.mp3"
        mp3.write_bytes(b"\xff\xfb" + b"\x00" * 32)
        assert ai_service.audio_data_uri(mp3).startswith("data:audio/mpeg;base64,")
        wav = tmp_path / "clip.wav"
        wav.write_bytes(b"RIFF" + b"\x00" * 32)
        assert ai_service.audio_data_uri(wav).startswith("data:audio/wav;base64,")
