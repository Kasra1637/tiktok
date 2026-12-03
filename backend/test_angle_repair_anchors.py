"""
The Location fragment repair never anchors on the angle (Dec 2 2026).

The angle-no-place round made the Location pick the only place source,
but three repair seats still let a stored legacy angle's prose supply
the place anchor that `repair_location_fragment` prepends to a fragment
Location:

1. the render guard (routers/studio.py, `_guard_render_scene`),
2. the submit path (server.py, `_submit_generation`),
3. the Location save (routers/studio.py, `update_studio_project` — its
   anchor fell back to the angle row when the strategy prose was empty).

At every seat the anchor now comes from the strategy's own prose only —
the same re-anchoring the strategy arrival received in the angle-no-place
round. A legacy angle carrying place prose must not leak its place into
a repaired location at any seat, and the strategy-prose anchor must
still repair a genuine fragment at every seat.
"""
import asyncio
import importlib
import json
import os
import sys
import tempfile
import uuid
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

ANON = "anonymous"

FRAGMENT = "with grass and trees behind"
ANGLE_PROMISE = (
    "Leaning on a park railing, she tries to name the feeling before it fades"
)
ANGLE_PROBLEM = "The feeling has no name yet"
ANGLE_ANCHORED = "A park railing, with grass and trees behind"
STRATEGY_PROMISE = "She leans on the kitchen counter at dawn, naming it"
STRATEGY_ANCHORED = "A kitchen counter, with grass and trees behind"
FREE_PROMISE = "A calmer morning, one clear name for the feeling"
FREE_CONCEPT = "Name the blank page"
FREE_SUMMARY = "Stuck on the words, a person finds the app"


def _run(coro):
    return asyncio.run(coro)


@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-repair-anchors-")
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

    original_dirs = (server.pipeline.VIDEOS_DIR, server.pipeline.GENERATED_DIR)
    server.pipeline.VIDEOS_DIR = Path(tmpdir) / "videos"
    server.pipeline.GENERATED_DIR = Path(tmpdir) / "generated"
    server.pipeline.VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
    server.pipeline.GENERATED_DIR.mkdir(parents=True, exist_ok=True)

    asyncio.run(server.init_db())
    try:
        yield server
    finally:
        server.pipeline.VIDEOS_DIR, server.pipeline.GENERATED_DIR = original_dirs
        sys.modules.pop("server", None)


def _desk_strategy(**overrides):
    """The desk strategy from test_location_source, with anchor-free prose.

    Only the fields a repair seat reads as anchor text are restated;
    everything else keeps the shape the render guard already exercises.
    """
    strategy = {
        "hook_concept": FREE_CONCEPT,
        "hook_action": "Sits at the desk and slams the phone down",
        "hook_line": "I keep losing track of my day",
        "hook_promise": FREE_PROMISE,
        "hook_dialogue": "Delivered while seated",
        "strategy_summary": FREE_SUMMARY,
        "audience_problem": "Days vanish at the desk",
        "messaging_pillars": ["See the day at a glance"],
        "primary_feature": "one-tap logging",
        "desired_outcome": "A visible day",
        "mechanism_beat": "One tap logs it",
        "payoff_beat": "Never lose a day again",
        "differentiation_beat": "No forms",
        "scene": {
            "location": "Home office desk",
            "lighting": "Warm lamp light",
            "color_palette": "Warm browns",
            "character_positioning": "Seated at the desk",
            "wardrobe": "Blue t-shirt",
            "props": "A mug",
            "visual_style": "Natural phone footage",
            "camera_angle": "Use STARTING SHOT",
            "framing": "",
        },
        "performance": {"movement": "Stands up from the desk", "voice_delivery": "fast, upbeat"},
        "segments": [
            {"index": 0, "role": "hook", "seconds": 3, "goal": "stop the scroll",
             "action": "Sits on the couch and looks up", "script": "I keep losing track of my day"},
            {"index": 1, "role": "middle", "seconds": 9, "goal": "develop the hook",
             "action": "Walks outside and reaches for the phone", "script": "Then I found one"},
        ],
        "camera_setup": "handheld",
        "camera_beat": {"direction": "left", "gesture": "a small head tilt"},
    }
    strategy.update(overrides)
    return strategy


def _legacy_angle(api, profile_id):
    """A stored angle from before the no-place rule: its prose names a place."""
    from models import now_iso
    angle_id = str(uuid.uuid4())
    _run(api._execute(
        "INSERT INTO content_angles (id, brand_profile_id, kind, label, "
        "target_audience, user_problem, hook_promise, rank, created_at, user_id) "
        "VALUES (?, ?, 'problem_solution', 'Railing at dawn', 'Nurses', "
        "?, ?, 1, ?, ?)",
        (angle_id, profile_id, ANGLE_PROBLEM, ANGLE_PROMISE, now_iso(), ANON),
    ))
    return angle_id


class TestRenderGuardAnchor:
    def test_a_legacy_angles_place_never_anchors_the_guard_repair(self, api):
        project = {
            "id": "p1", "location": FRAGMENT,
            "hook_line": "I keep losing track of my day",
            "script": "Then I found one",
            "hook_seconds": 3, "duration_seconds": 15,
        }
        angle = {"hook_promise": ANGLE_PROMISE, "user_problem": ANGLE_PROBLEM}
        patched = api._guard_render_scene(
            _desk_strategy(), project, content_angle=angle)
        assert patched["scene"]["location"] == FRAGMENT

    def test_the_strategy_prose_still_anchors_the_guard_repair(self, api):
        project = {
            "id": "p1", "location": FRAGMENT,
            "hook_line": "I keep losing track of my day",
            "script": "Then I found one",
            "hook_seconds": 3, "duration_seconds": 15,
        }
        angle = {"hook_promise": FREE_PROMISE, "user_problem": ANGLE_PROBLEM}
        patched = api._guard_render_scene(
            _desk_strategy(hook_promise=STRATEGY_PROMISE), project,
            content_angle=angle)
        assert patched["scene"]["location"] == STRATEGY_ANCHORED


def _project_with_strategy(api, strategy, angle_id=None):
    from models import (
        BrandProfileCreateRequest, ApproveAppProfileRequest,
        CreateStudioProjectRequest,
    )
    profile = _run(api.create_brand(payload=BrandProfileCreateRequest(
        brand_name="Anchor App",
        app_category="Productivity",
        brand_description="A focus timer.",
        core_features=["Timer"],
        usage_moments=["Starting a task"],
        outcome_statements=[{
            "outcome": "Starting without stalling on setup",
            "who_feels_it": "people who stall on starting",
            "from_feature": "Timer",
            "how_it_helps": "The timer starts in one tap so there is nothing to set up",
        }],
    ), user_id=ANON))
    _run(api.approve_app_profile(
        profile_id=profile["id"], payload=ApproveAppProfileRequest(), user_id=ANON))
    template = _run(api.list_templates(q="Stop", user_id=ANON))["templates"][0]
    project = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
        brand_profile_id=profile["id"], template_id=template["id"],
        objective="demonstrate_feature",
    ), user_id=ANON))
    _run(api._execute(
        "UPDATE studio_projects SET strategy = ?, strategy_version = 1,"
        " script_version = 2, strategy_script_version = 2, hook_line = ?,"
        " script = ?, location = ?, visual_direction = ?,"
        " content_angle_id = ? WHERE id = ?",
        (json.dumps(strategy), strategy["hook_line"],
         strategy["segments"][1]["script"], "An old desk at home",
         "An old desk at home", angle_id, project["id"]),
    ))
    return _run(api.get_studio_project(project["id"], user_id=ANON)), profile


class TestLocationSaveAnchor:
    def test_a_legacy_angles_place_never_anchors_the_save_repair(self, api):
        from models import UpdateStudioProjectRequest
        # No strategy prose at all: the save's anchor used to fall back to
        # the angle row exactly here.
        strategy = _desk_strategy(hook_promise="", hook_concept="",
                                  strategy_summary="")
        project, profile = _project_with_strategy(api, strategy)
        angle_id = _legacy_angle(api, profile["id"])
        _run(api._execute(
            "UPDATE studio_projects SET content_angle_id = ? WHERE id = ?",
            (angle_id, project["id"])))

        updated = _run(api.update_studio_project(
            project["id"], UpdateStudioProjectRequest(location=FRAGMENT), ANON))

        assert updated["location"] == FRAGMENT
        row = _run(api._fetch_one(
            "SELECT location FROM studio_projects WHERE id = ?",
            (project["id"],)))
        assert row["location"] == FRAGMENT

    def test_the_strategy_prose_still_anchors_the_save_repair(self, api):
        from models import UpdateStudioProjectRequest
        strategy = _desk_strategy(hook_promise=STRATEGY_PROMISE)
        project, _profile = _project_with_strategy(api, strategy)

        updated = _run(api.update_studio_project(
            project["id"], UpdateStudioProjectRequest(location=FRAGMENT), ANON))

        assert updated["location"] == STRATEGY_ANCHORED
        row = _run(api._fetch_one(
            "SELECT location FROM studio_projects WHERE id = ?",
            (project["id"],)))
        assert row["location"] == STRATEGY_ANCHORED


FAKE_STRATEGY = {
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
        "goal": "name the problem", "script": "You do not have a writing problem.",
        "action": "hold the look",
    }],
    "continuity_contract": {
        "established": ["kitchen"],
        "must_not_change": ["shirt"],
        "do_not_repeat": ["the opening line"],
    },
}


def _ready_project(api, name, strategy):
    from models import (
        BrandProfileCreateRequest, ApproveAppProfileRequest,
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
        profile_id=profile["id"], payload=ApproveAppProfileRequest(), user_id=ANON))
    template = _run(api.list_templates(q="Stop Doing This", user_id=ANON))["templates"][0]
    project = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
        brand_profile_id=profile["id"],
        template_id=template["id"],
        duration_seconds=20,
        objective="demonstrate_feature",
    ), user_id=ANON))
    face = Path(tempfile.mkdtemp(prefix="tiktok-ready-")) / "face.png"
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
        (json.dumps(assets), "Stop writing empty pages", "A short script for the app.",
         json.dumps(strategy), project["id"])))
    return _run(api.get_studio_project(project["id"], user_id=ANON)), profile


def _mock_submit(api, monkeypatch):
    calls = []

    async def fake_generate_video(**kwargs):
        calls.append(kwargs)
        return {"id": f"job-{len(calls)}", "status": "queued",
                "usage": {"cost": 0.25}}

    monkeypatch.setattr(api, "generate_video", fake_generate_video)
    return calls


class TestSubmitAnchor:
    def test_a_legacy_angles_place_never_anchors_the_submit_repair(
            self, api, monkeypatch):
        from models import StudioGenerationRequest
        calls = _mock_submit(api, monkeypatch)
        project, profile = _ready_project(api, "Submit Anchor", FAKE_STRATEGY)
        angle_id = _legacy_angle(api, profile["id"])
        strategy = {**FAKE_STRATEGY, "content_angle_id": angle_id}
        _run(api._execute(
            "UPDATE studio_projects SET content_angle_id = ?, location = ?,"
            " visual_direction = ?, strategy = ? WHERE id = ?",
            (angle_id, FRAGMENT, FRAGMENT, json.dumps(strategy), project["id"])))

        result = _run(api.submit_project_generation(
            project_id=project["id"], payload=StudioGenerationRequest(),
            user_id=ANON))

        assert result["status"] == "generating"
        assert calls, "the submit never reached the provider"
        prompt = calls[0]["prompt"]
        assert FRAGMENT in prompt
        assert ANGLE_ANCHORED not in prompt
        assert "park railing" not in prompt

    def test_the_strategy_prose_still_anchors_the_submit_repair(
            self, api, monkeypatch):
        from models import StudioGenerationRequest
        calls = _mock_submit(api, monkeypatch)
        strategy = {**FAKE_STRATEGY, "hook_promise": STRATEGY_PROMISE}
        project, _profile = _ready_project(api, "Submit Strategy Anchor", strategy)
        _run(api._execute(
            "UPDATE studio_projects SET location = ?, visual_direction = ?"
            " WHERE id = ?",
            (FRAGMENT, FRAGMENT, project["id"])))

        result = _run(api.submit_project_generation(
            project_id=project["id"], payload=StudioGenerationRequest(),
            user_id=ANON))

        assert result["status"] == "generating"
        assert calls, "the submit never reached the provider"
        assert STRATEGY_ANCHORED in calls[0]["prompt"]
