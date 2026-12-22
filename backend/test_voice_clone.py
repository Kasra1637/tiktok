"""
The character's own cloned voice (Kasra's order, Dec 21 2026).

The claim under test: a founder can give the character their own
voice once — a short sample that begins with the agreement read
aloud, cloned by the voice service, heard back before it is kept —
and from then on a talking render can speak in that voice on
either video model, the clone's speech laid over the render in
place of the model's own track. The consent and honesty rules are
the feature: no key on the server means the seat says the feature
is off and accepts nothing; a sample that skips the agreement or
runs under the service's floor is refused in words; a staged
clone is not the character's voice until it is kept; deleting the
voice — at the seat or by deleting its sample in the library —
removes clone and sample together; and a "My voice" render whose
speech cannot be made or laid over fails with a named error,
never delivering the model's own voice under the pick.

The voice service is faked throughout: these tests are about the
app's own contract — the wire shapes to Fish, the storage, the
resolution, the lay-over — not about Fish itself.
"""
import asyncio
import base64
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

import fish_audio
from routers import voice_clone

ANON = "anonymous"

FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")
needs_ffmpeg = pytest.mark.skipif(
    not (FFMPEG and FFPROBE), reason="ffmpeg/ffprobe not on PATH"
)

AGREEMENT = voice_clone.AGREEMENT_LINE
PREVIEW_BYTES = b"\xff\xfb" + b"\x00" * 256


@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-voiceclone-")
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


class _FakeFish:
    """The voice service, faked at the module the app calls: every
    clone made, spoken and deleted is recorded, and a failure can
    be armed per operation."""

    def __init__(self, monkeypatch):
        self.made = []
        self.spoken = []
        self.deleted = []
        self.fail_on = set()
        counter = {"n": 0}

        async def create(sample_path, title, transcript=""):
            if "create" in self.fail_on:
                raise RuntimeError("fish is down")
            counter["n"] += 1
            voice_id = f"fish-voice-{counter['n']}"
            self.made.append({"id": voice_id, "title": title, "transcript": transcript})
            return voice_id

        async def speak(voice_id, text):
            if "speak" in self.fail_on:
                raise RuntimeError("fish is down")
            self.spoken.append({"voice_id": voice_id, "text": text})
            return PREVIEW_BYTES, "audio/mpeg"

        async def delete(voice_id):
            self.deleted.append(voice_id)

        monkeypatch.setattr(fish_audio, "FISH_AUDIO_API_KEY", "test-fish-key")
        monkeypatch.setattr(fish_audio, "create_voice_clone", create)
        monkeypatch.setattr(fish_audio, "synthesize_with_voice", speak)
        monkeypatch.setattr(fish_audio, "delete_voice_clone", delete)


def _sample(api, profile_id, sample_path, *, agreed=True, transcript=None, filename="voice.mp3"):
    return _run(voice_clone.sample_profile_voice(
        profile_id,
        file=_upload(sample_path, filename),
        agreed=agreed,
        transcript=AGREEMENT + " Then I keep talking about my morning." if transcript is None else transcript,
        user_id=ANON,
    ))


# ---------------------------------------------------------------------------
# The Fish client: gating and wire shapes
# ---------------------------------------------------------------------------

class _FishResponse:
    def __init__(self, status_code=200, content=b"", json_body=None):
        self.status_code = status_code
        self.content = content
        self._json_body = json_body

    def json(self):
        if self._json_body is None:
            raise ValueError("no json body")
        return self._json_body


def _fish_client(calls, responses):
    class Client:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def post(self, url, headers=None, json=None, data=None, files=None):
            calls.append({"method": "post", "url": url, "headers": headers,
                          "json": json, "data": data, "files": files})
            return responses.pop(0)

        async def delete(self, url, headers=None):
            calls.append({"method": "delete", "url": url, "headers": headers})
            return responses.pop(0)

    return Client


class TestFishClient:
    def test_no_key_means_the_feature_is_off(self, monkeypatch):
        monkeypatch.setattr(fish_audio, "FISH_AUDIO_API_KEY", "")
        assert fish_audio.voice_cloning_enabled() is False
        monkeypatch.setattr(fish_audio, "FISH_AUDIO_API_KEY", "a-key")
        assert fish_audio.voice_cloning_enabled() is True

    def test_create_clone_posts_the_sample_as_a_private_fast_model(self, monkeypatch, tmp_path):
        monkeypatch.setattr(fish_audio, "FISH_AUDIO_API_KEY", "a-key")
        calls = []
        monkeypatch.setattr(
            fish_audio.httpx, "AsyncClient",
            _fish_client(calls, [_FishResponse(200, json_body={"_id": "voice-9", "state": "trained"})]),
        )
        sample = tmp_path / "sample.mp3"
        sample.write_bytes(b"\xff\xfb" + b"\x00" * 128)
        voice_id = _run(fish_audio.create_voice_clone(sample, "Taskly voice", transcript="words"))
        assert voice_id == "voice-9"
        (call,) = calls
        assert call["url"] == "https://api.fish.audio/model"
        assert call["headers"]["Authorization"] == "Bearer a-key"
        assert call["data"]["type"] == "tts"
        assert call["data"]["train_mode"] == "fast"
        assert call["data"]["visibility"] == "private"
        assert call["data"]["texts"] == "words"
        assert "voices" in call["files"]

    def test_speak_posts_the_voice_id_under_the_engine_header(self, monkeypatch):
        monkeypatch.setattr(fish_audio, "FISH_AUDIO_API_KEY", "a-key")
        calls = []
        monkeypatch.setattr(
            fish_audio.httpx, "AsyncClient",
            _fish_client(calls, [_FishResponse(200, content=PREVIEW_BYTES)]),
        )
        audio, media_type = _run(fish_audio.synthesize_with_voice("voice-9", "Say this line."))
        assert audio == PREVIEW_BYTES
        assert media_type == "audio/mpeg"
        (call,) = calls
        assert call["url"] == "https://api.fish.audio/v1/tts"
        assert call["headers"]["model"] == "s3-pro"
        assert call["json"] == {
            "text": "Say this line.", "reference_id": "voice-9", "format": "mp3",
        }

    def test_speak_raises_on_a_refusal(self, monkeypatch):
        monkeypatch.setattr(fish_audio, "FISH_AUDIO_API_KEY", "a-key")
        monkeypatch.setattr(
            fish_audio.httpx, "AsyncClient",
            _fish_client([], [_FishResponse(500, content=b"no")]),
        )
        with pytest.raises(RuntimeError):
            _run(fish_audio.synthesize_with_voice("voice-9", "Say this line."))

    def test_delete_hits_the_model_path(self, monkeypatch):
        monkeypatch.setattr(fish_audio, "FISH_AUDIO_API_KEY", "a-key")
        calls = []
        monkeypatch.setattr(
            fish_audio.httpx, "AsyncClient",
            _fish_client(calls, [_FishResponse(204)]),
        )
        _run(fish_audio.delete_voice_clone("voice-9"))
        (call,) = calls
        assert call["method"] == "delete"
        assert call["url"] == "https://api.fish.audio/model/voice-9"


# ---------------------------------------------------------------------------
# The seat: state, sample, keep, discard, delete
# ---------------------------------------------------------------------------

@needs_ffmpeg
class TestVoiceSeat:
    def test_state_read_reports_off_without_a_key(self, api, monkeypatch):
        monkeypatch.setattr(fish_audio, "FISH_AUDIO_API_KEY", "")
        profile = _profile(api)
        state = _run(voice_clone.get_profile_voice(profile["id"], user_id=ANON))
        assert state["enabled"] is False
        assert state["voice"] is None
        assert state["agreement_line"] == AGREEMENT

    def test_no_key_refuses_the_sample_before_anything(self, api, monkeypatch, tmp_path):
        monkeypatch.setattr(fish_audio, "FISH_AUDIO_API_KEY", "")
        profile = _profile(api)
        sample = _tone_mp3(tmp_path / "voice.mp3", 12)
        with pytest.raises(HTTPException) as refused:
            _sample(api, profile["id"], sample)
        assert refused.value.status_code == 503
        assert refused.value.detail == "Voice cloning is not switched on yet."

    def test_the_sample_needs_the_agreement_tick(self, api, monkeypatch, tmp_path):
        _FakeFish(monkeypatch)
        profile = _profile(api)
        sample = _tone_mp3(tmp_path / "voice.mp3", 12)
        with pytest.raises(HTTPException) as refused:
            _sample(api, profile["id"], sample, agreed=False)
        assert refused.value.status_code == 400

    def test_the_sample_must_start_with_the_agreement_line(self, api, monkeypatch, tmp_path):
        _FakeFish(monkeypatch)
        profile = _profile(api)
        sample = _tone_mp3(tmp_path / "voice.mp3", 12)
        with pytest.raises(HTTPException) as refused:
            _sample(api, profile["id"], sample,
                    transcript="I just talked about my morning for a while.")
        assert refused.value.status_code == 400
        assert "agreement line" in refused.value.detail

    def test_a_short_sample_is_refused_in_words(self, api, monkeypatch, tmp_path):
        fish = _FakeFish(monkeypatch)
        profile = _profile(api)
        sample = _tone_mp3(tmp_path / "voice.mp3", 3)
        with pytest.raises(HTTPException) as refused:
            _sample(api, profile["id"], sample)
        assert refused.value.status_code == 400
        assert "at least 10 seconds" in refused.value.detail
        assert fish.made == [], "a refused sample never reaches the clone service"

    def test_a_sample_stages_and_only_the_keep_saves_it(self, api, monkeypatch, tmp_path):
        fish = _FakeFish(monkeypatch)
        profile = _profile(api)
        sample = _tone_mp3(tmp_path / "voice.mp3", 12)
        staged = _sample(api, profile["id"], sample)
        assert staged["voice_id"] == "fish-voice-1"
        assert base64.b64decode(staged["preview_audio"]) == PREVIEW_BYTES
        assert fish.spoken[0]["voice_id"] == "fish-voice-1"
        assert fish.spoken[0]["text"] == voice_clone.PREVIEW_LINE
        # The sample stands in the library as an audio asset, its
        # agreement marked, and the profile carries no voice yet.
        asset = _run(api._fetch_one(
            "SELECT * FROM assets WHERE id = ?", (staged["asset_id"],)))
        assert asset["kind"] == "voice_sample"
        assert asset["rights_confirmed"] == 1
        assert asset["duration_seconds"] >= 10
        row = _run(api._fetch_one(
            "SELECT voice_id FROM brand_profiles WHERE id = ?", (profile["id"],)))
        assert not row["voice_id"]
        # The keep writes the voice onto the character.
        state = _run(voice_clone.accept_profile_voice(
            profile["id"],
            voice_clone.VoiceKeepRequest(
                voice_id=staged["voice_id"], asset_id=staged["asset_id"]),
            user_id=ANON,
        ))
        assert state["voice"]["voice_id"] == "fish-voice-1"
        assert state["voice"]["asset_id"] == staged["asset_id"]
        assert state["voice"]["sampled_at"]

    def test_discard_removes_the_staged_voice_whole(self, api, monkeypatch, tmp_path):
        fish = _FakeFish(monkeypatch)
        profile = _profile(api)
        sample = _tone_mp3(tmp_path / "voice.mp3", 12)
        staged = _sample(api, profile["id"], sample)
        state = _run(voice_clone.discard_profile_voice(
            profile["id"],
            voice_clone.VoiceKeepRequest(
                voice_id=staged["voice_id"], asset_id=staged["asset_id"]),
            user_id=ANON,
        ))
        assert state["voice"] is None
        assert fish.deleted == ["fish-voice-1"]
        assert not _run(api._fetch_one(
            "SELECT id FROM assets WHERE id = ?", (staged["asset_id"],)))

    def test_keeping_a_new_voice_removes_the_old_one_whole(self, api, monkeypatch, tmp_path):
        fish = _FakeFish(monkeypatch)
        profile = _profile(api)
        first = _sample(api, profile["id"], _tone_mp3(tmp_path / "one.mp3", 12))
        _run(voice_clone.accept_profile_voice(
            profile["id"],
            voice_clone.VoiceKeepRequest(
                voice_id=first["voice_id"], asset_id=first["asset_id"]),
            user_id=ANON))
        second = _sample(api, profile["id"], _tone_mp3(tmp_path / "two.mp3", 12))
        state = _run(voice_clone.accept_profile_voice(
            profile["id"],
            voice_clone.VoiceKeepRequest(
                voice_id=second["voice_id"], asset_id=second["asset_id"]),
            user_id=ANON))
        assert state["voice"]["voice_id"] == "fish-voice-2"
        assert fish.deleted == ["fish-voice-1"]
        assert not _run(api._fetch_one(
            "SELECT id FROM assets WHERE id = ?", (first["asset_id"],)))
        assert _run(api._fetch_one(
            "SELECT id FROM assets WHERE id = ?", (second["asset_id"],)))

    def test_delete_removes_clone_and_sample_together(self, api, monkeypatch, tmp_path):
        fish = _FakeFish(monkeypatch)
        profile = _profile(api)
        staged = _sample(api, profile["id"], _tone_mp3(tmp_path / "voice.mp3", 12))
        _run(voice_clone.accept_profile_voice(
            profile["id"],
            voice_clone.VoiceKeepRequest(
                voice_id=staged["voice_id"], asset_id=staged["asset_id"]),
            user_id=ANON))
        state = _run(voice_clone.delete_profile_voice(profile["id"], user_id=ANON))
        assert state["voice"] is None
        assert fish.deleted == ["fish-voice-1"]
        assert not _run(api._fetch_one(
            "SELECT id FROM assets WHERE id = ?", (staged["asset_id"],)))
        row = _run(api._fetch_one(
            "SELECT voice_id, voice_asset_id FROM brand_profiles WHERE id = ?",
            (profile["id"],)))
        assert not row["voice_id"] and not row["voice_asset_id"]

    def test_deleting_the_sample_in_the_library_deletes_the_voice(self, api, monkeypatch, tmp_path):
        fish = _FakeFish(monkeypatch)
        profile = _profile(api)
        staged = _sample(api, profile["id"], _tone_mp3(tmp_path / "voice.mp3", 12))
        _run(voice_clone.accept_profile_voice(
            profile["id"],
            voice_clone.VoiceKeepRequest(
                voice_id=staged["voice_id"], asset_id=staged["asset_id"]),
            user_id=ANON))
        _run(api.delete_asset(staged["asset_id"], user_id=ANON))
        state = _run(voice_clone.get_profile_voice(profile["id"], user_id=ANON))
        assert state["voice"] is None
        assert fish.deleted == ["fish-voice-1"]

    def test_the_generic_upload_refuses_a_voice_sample(self, api, monkeypatch, tmp_path):
        _FakeFish(monkeypatch)
        profile = _profile(api)
        sample = _tone_mp3(tmp_path / "voice.mp3", 12)
        with pytest.raises(HTTPException) as refused:
            _run(api.upload_asset(
                profile["id"], kind="voice_sample",
                file=_upload(sample, "voice.mp3"),
                label="", notes="", rights_confirmed=True, user_id=ANON,
            ))
        assert refused.value.status_code == 400
        assert "voice setup" in refused.value.detail

    def test_another_account_cannot_see_the_voice(self, api, monkeypatch, tmp_path):
        _FakeFish(monkeypatch)
        profile = _profile(api)
        with pytest.raises(HTTPException) as refused:
            _run(voice_clone.get_profile_voice(profile["id"], user_id="someone-else"))
        assert refused.value.status_code == 404

    def test_a_preview_that_cannot_speak_saves_nothing(self, api, monkeypatch, tmp_path):
        fish = _FakeFish(monkeypatch)
        fish.fail_on.add("speak")
        profile = _profile(api)
        with pytest.raises(HTTPException) as refused:
            _sample(api, profile["id"], _tone_mp3(tmp_path / "voice.mp3", 12))
        assert refused.value.status_code == 502
        assert fish.deleted == ["fish-voice-1"], "the unheard clone is removed"
        rows = _run(api._fetch_all(
            "SELECT id FROM assets WHERE brand_profile_id = ?", (profile["id"],)))
        assert rows == [], "the unheard sample is removed with it"


# ---------------------------------------------------------------------------
# The pick: validation, healing, resolution
# ---------------------------------------------------------------------------

def _approved_profile(api, name="Taskly"):
    from models import ApproveAppProfileRequest
    profile = _profile(api, name=name)
    _run(api.approve_app_profile(
        profile_id=profile["id"], payload=ApproveAppProfileRequest(), user_id=ANON))
    return profile


class TestVoiceSourcePick:
    def test_the_pick_is_a_closed_set(self, api):
        from models import CreateStudioProjectRequest, UpdateStudioProjectRequest
        profile = _approved_profile(api)
        project = _run(api.create_studio_project(
            payload=CreateStudioProjectRequest(brand_profile_id=profile["id"]),
            user_id=ANON))
        updated = _run(api.update_studio_project(
            project["id"], UpdateStudioProjectRequest(voice_source="mine"), ANON))
        assert updated["voice_source"] == "mine"
        with pytest.raises(HTTPException) as refused:
            _run(api.update_studio_project(
                project["id"], UpdateStudioProjectRequest(voice_source="celebrity"), ANON))
        assert refused.value.status_code == 400

    def test_an_unset_pick_reads_as_the_models_voice(self, api):
        from models import CreateStudioProjectRequest
        profile = _approved_profile(api)
        project = _run(api.create_studio_project(
            payload=CreateStudioProjectRequest(brand_profile_id=profile["id"]),
            user_id=ANON))
        assert project["voice_source"] == "model"

    def test_resolution_honours_mine_only_on_a_talking_render_with_a_voice(self, api):
        with_voice = {"voice_id": "fish-voice-1"}
        without_voice = {"voice_id": ""}
        assert api.resolve_voice_source("mine", "talking", with_voice) == "mine"
        # The silent pick never carries the founder's voice: the
        # overlay starts from a talking render by construction.
        assert api.resolve_voice_source("mine", "silent", with_voice) == "model"
        # A voice deleted since the pick heals to the model's voice.
        assert api.resolve_voice_source("mine", "talking", without_voice) == "model"
        assert api.resolve_voice_source("mine", "talking", None) == "model"
        assert api.resolve_voice_source("model", "talking", with_voice) == "model"
        assert api.resolve_voice_source("", "talking", with_voice) == "model"
        assert api.resolve_voice_source("bogus", "talking", with_voice) == "model"


# ---------------------------------------------------------------------------
# The submit: the resolved source freezes onto the generation row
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
    """test_demo_backdrop.py's ready-project shape: an approved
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
    face = Path(tempfile.mkdtemp(prefix="tiktok-voiceclone-")) / "face.png"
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


class TestSubmitFreezesTheVoiceSource:
    @pytest.fixture(autouse=True)
    def _stub_text_calls(self, monkeypatch):
        import ai_service
        from routers import brands

        async def skip_text(*args, **kwargs):
            return None

        monkeypatch.setattr(brands, "_auto_generate_content_angles", skip_text)
        monkeypatch.setattr(ai_service, "assess_spoken_quality_with_model", skip_text)

    def _submit(self, api, monkeypatch, name, *, voice_mode, voice_source, with_voice):
        from models import StudioGenerationRequest, UpdateStudioProjectRequest
        _mock_submit(api, monkeypatch)
        project, profile = _ready_project(api, name)
        if with_voice:
            _run(api._execute(
                "UPDATE brand_profiles SET voice_id = 'fish-voice-1' WHERE id = ?",
                (profile["id"],)))
        _run(api.update_studio_project(
            project["id"],
            UpdateStudioProjectRequest(
                voice_mode=voice_mode, voice_source=voice_source),
            ANON))
        _run(api.submit_project_generation(
            project_id=project["id"], payload=StudioGenerationRequest(),
            user_id=ANON))
        return _run(api._fetch_one(
            "SELECT * FROM generations WHERE studio_project_id = ?",
            (project["id"],)))

    def test_a_talking_mine_submit_freezes_mine(self, api, monkeypatch):
        row = self._submit(
            api, monkeypatch, "Voice Submit Mine",
            voice_mode="talking", voice_source="mine", with_voice=True)
        assert row["voice_mode"] == "talking"
        assert row["voice_source"] == "mine"

    def test_a_silent_mine_submit_freezes_the_models_voice(self, api, monkeypatch):
        row = self._submit(
            api, monkeypatch, "Voice Submit Silent",
            voice_mode="silent", voice_source="mine", with_voice=True)
        assert row["voice_mode"] == "silent"
        assert row["voice_source"] == "model"

    def test_a_mine_submit_without_a_saved_voice_freezes_the_models(self, api, monkeypatch):
        row = self._submit(
            api, monkeypatch, "Voice Submit No Voice",
            voice_mode="talking", voice_source="mine", with_voice=False)
        assert row["voice_source"] == "model"


# ---------------------------------------------------------------------------
# The lay-over: the pipeline pair and the save's overlay seat
# ---------------------------------------------------------------------------

def _make_clip(path: Path, seconds: int, freq: int = 200) -> Path:
    subprocess.run(
        [FFMPEG, "-y", "-v", "error",
         "-f", "lavfi", "-i", f"color=c=blue:size=360x640:rate=10:duration={seconds}",
         "-f", "lavfi", "-i", f"sine=frequency={freq}:duration={seconds}",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
         "-t", str(seconds), str(path)],
        check=True, capture_output=True,
    )
    return path


def _stream_kinds(path: Path) -> list:
    out = subprocess.run(
        [FFPROBE, "-v", "error", "-show_entries", "stream=codec_type",
         "-of", "json", str(path)],
        check=True, capture_output=True, text=True,
    ).stdout
    return sorted(s["codec_type"] for s in json.loads(out)["streams"])


def _duration(path: Path) -> float:
    out = subprocess.run(
        [FFPROBE, "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        check=True, capture_output=True, text=True,
    ).stdout
    return float(out.strip())


@needs_ffmpeg
class TestReplaceAudioTrack:
    def test_the_clone_track_replaces_the_models_and_keeps_the_length(self, api, tmp_path):
        import pipeline
        canonical = _make_clip(tmp_path / "canonical.mp4", 4, freq=200)
        speech = _tone_mp3(tmp_path / "speech.mp3", 2, freq=900)
        result = _run(pipeline.replace_with_audio_replaced(canonical, speech))
        assert result == canonical
        assert _stream_kinds(canonical) == ["audio", "video"]
        # The picture's length is the delivered length, though the
        # spoken copy ran shorter.
        assert abs(_duration(canonical) - 4.0) < 0.15
        assert not [p for p in tmp_path.iterdir() if p.name.startswith(".")]

    def test_missing_files_return_none_rather_than_raising(self, api, tmp_path):
        import pipeline
        clip = _make_clip(tmp_path / "clip.mp4", 2)
        assert _run(pipeline.replace_audio_track(
            tmp_path / "nope.mp4", tmp_path / "nope.mp3", tmp_path / "o.mp4")) is None
        assert _run(pipeline.replace_audio_track(
            clip, tmp_path / "nope.mp3", tmp_path / "o.mp4")) is None
        assert _run(pipeline.replace_with_audio_replaced(
            tmp_path / "nope.mp4", tmp_path / "nope.mp3")) is None


@needs_ffmpeg
class TestPersistOverlay:
    def _persist(self, api, monkeypatch, tmp: Path, generation_id: str, row_extra: dict):
        source = _make_clip(tmp / f"{generation_id}-source.mp4", 4, freq=200)
        row = {
            "id": generation_id,
            "model": "heygen-video-1",
            "duration": 4,
            "trim_to_seconds": 0,
            "video_url": "https://provider.example/render.mp4",
            "openrouter_job_id": f"job-{generation_id}",
            "r2_url": "",
            "studio_project_id": "",
            "camera_setup": "fixed",
            "brand_profile_id": "",
            "voice_mode": "talking",
            "voice_source": "model",
            "hook_line": "Your lists are not the problem.",
            "script": "You have too many of them.",
        }
        row.update(row_extra)

        async def fake_download(url, gid):
            target = api.pipeline.VIDEOS_DIR / f"{gid}.mp4"
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            return target, None

        uploads = []
        monkeypatch.setattr("server._download_generation_video", fake_download)
        monkeypatch.setattr(
            "server.storage_service.upload_video",
            lambda user_id, gid, path: uploads.append(gid)
            or f"https://storage.example/{gid}.mp4",
        )
        outcome = _run(
            api._persist_generation_clip(row, ANON, "https://provider.example/render.mp4")
        )
        return outcome, uploads

    def _profile_with_voice(self, api, voice_id="fish-voice-1"):
        profile = _profile(api, name=f"Taskly {uuid.uuid4().hex[:6]}")
        _run(api._execute(
            "UPDATE brand_profiles SET voice_id = ? WHERE id = ?",
            (voice_id, profile["id"])))
        return profile

    def test_a_mine_render_delivers_with_the_clones_track(self, api, monkeypatch, tmp_path):
        import fish_audio as fish
        profile = self._profile_with_voice(api)
        speech = _tone_mp3(tmp_path / "speech.mp3", 3, freq=900)
        spoken = []

        async def fake_speak(voice_id, text):
            spoken.append((voice_id, text))
            return speech.read_bytes(), "audio/mpeg"

        monkeypatch.setattr(fish, "synthesize_with_voice", fake_speak)
        (stored_url, storage_error, _seconds), uploads = self._persist(
            api, monkeypatch, tmp_path, "voice-ok",
            {"voice_source": "mine", "brand_profile_id": profile["id"]},
        )
        assert stored_url is not None and not storage_error
        assert uploads == ["voice-ok"]
        # The clone spoke the render's exact frozen lines.
        assert spoken == [(
            "fish-voice-1",
            "Your lists are not the problem. You have too many of them.",
        )]
        delivered = api.pipeline.VIDEOS_DIR / "voice-ok.mp4"
        assert _stream_kinds(delivered) == ["audio", "video"]
        # The lay-over keeps the render's own length: the same
        # render saved under the model's voice (head trim and all)
        # runs exactly as long.
        (twin_url, _twin_error, _s), _twin_uploads = self._persist(
            api, monkeypatch, tmp_path, "voice-twin",
            {"voice_source": "model", "brand_profile_id": profile["id"]},
        )
        assert twin_url is not None
        twin = api.pipeline.VIDEOS_DIR / "voice-twin.mp4"
        assert abs(_duration(delivered) - _duration(twin)) < 0.05

    def test_a_mine_render_on_muse_takes_the_same_road(self, api, monkeypatch, tmp_path):
        import fish_audio as fish
        profile = self._profile_with_voice(api)
        speech = _tone_mp3(tmp_path / "speech.mp3", 3, freq=900)

        async def fake_speak(voice_id, text):
            return speech.read_bytes(), "audio/mpeg"

        monkeypatch.setattr(fish, "synthesize_with_voice", fake_speak)
        (stored_url, storage_error, _seconds), _uploads = self._persist(
            api, monkeypatch, tmp_path, "voice-muse",
            {"voice_source": "mine", "brand_profile_id": profile["id"],
             "model": "muse-video-2"},
        )
        assert stored_url is not None and not storage_error

    def test_when_the_clone_cannot_speak_the_generation_fails_named(self, api, monkeypatch, tmp_path):
        import fish_audio as fish
        profile = self._profile_with_voice(api)

        async def broken_speak(voice_id, text):
            raise RuntimeError("fish is down")

        monkeypatch.setattr(fish, "synthesize_with_voice", broken_speak)
        (stored_url, storage_error, _seconds), uploads = self._persist(
            api, monkeypatch, tmp_path, "voice-broken",
            {"voice_source": "mine", "brand_profile_id": profile["id"]},
        )
        assert stored_url is None
        assert storage_error and "your saved voice" in storage_error
        assert uploads == [], "the model's own voice is never delivered under the pick"

    def test_a_voice_deleted_since_the_submit_fails_named(self, api, monkeypatch, tmp_path):
        profile = _profile(api, name=f"Taskly {uuid.uuid4().hex[:6]}")
        (stored_url, storage_error, _seconds), uploads = self._persist(
            api, monkeypatch, tmp_path, "voice-gone",
            {"voice_source": "mine", "brand_profile_id": profile["id"]},
        )
        assert stored_url is None
        assert storage_error and "no longer saved" in storage_error
        assert uploads == []

    def test_a_model_render_never_touches_the_voice(self, api, monkeypatch, tmp_path):
        import fish_audio as fish
        profile = self._profile_with_voice(api)

        async def forbidden_speak(voice_id, text):
            raise AssertionError("the model's own render must not speak the clone")

        monkeypatch.setattr(fish, "synthesize_with_voice", forbidden_speak)
        (stored_url, storage_error, _seconds), uploads = self._persist(
            api, monkeypatch, tmp_path, "voice-model",
            {"voice_source": "model", "brand_profile_id": profile["id"]},
        )
        assert stored_url is not None and not storage_error
        assert uploads == ["voice-model"]


# ---------------------------------------------------------------------------
# The migration: the columns land
# ---------------------------------------------------------------------------

class TestMigrationStep28:
    def test_the_voice_columns_stand(self, api):
        async def columns(table):
            rows = await api._fetch_all(f"PRAGMA table_info({table})")
            return {row["name"] for row in rows}

        profiles = _run(columns("brand_profiles"))
        assert {"voice_id", "voice_sampled_at", "voice_asset_id"} <= profiles
        assert "voice_source" in _run(columns("studio_projects"))
        assert "voice_source" in _run(columns("generations"))
