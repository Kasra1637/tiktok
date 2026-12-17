"""The demo backdrop for Create (Dec 2 2026, Kasra's order).

Kasra ordered a REAL green-screen format for Create only: the
presenter performs in front of the founder's own demo clip. The
real path built here: the render is prompted against one flat
MAGENTA screen (green and blue are wardrobe colours in this app;
magenta is in no wardrobe list and sits far from skin), the
persist step cuts her out of the returned clip with Robust Video
Matting and composites her over the demo the founder picked
BEFORE the render, and a cutout gate refuses the delivery loudly
when the matte never separated — the uncut magenta clip is never
delivered as a fallback.

Kasra's hard condition stands over the whole round: nothing else
breaks or is affected. With the default pick (the place behind
her), prompt assembly and the persist chain are byte-for-byte and
call-for-call what they were; HookSnap takes none of it. These
pins hold that line.
"""

import asyncio
import importlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import generation_planning as gp
import matting
import overlays
import template_library

ANON = "anonymous"

FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")
needs_ffmpeg = pytest.mark.skipif(
    not (FFMPEG and FFPROBE), reason="ffmpeg/ffprobe not on PATH"
)
# The real-machinery composite test needs the RVM model file
# itself. The model is never committed (15MB, gitignored by
# design — the Dockerfile fetches and checksum-verifies it at
# image build), so a bare checkout — CI included — has no file
# to run against, and that one test skips there instead of
# failing (the CI-red test on 93048427 and 0634050a: 2,685 of
# 2,686 passed, this the only failure). The condition reads
# the production module's own MODEL_PATH — never a second
# hard-coded path — so the skip can never drift from the file
# the app loads; the pin inside TestCompositeEndToEnd holds
# that. Where the model IS present the test runs in full.
needs_matting_model = pytest.mark.skipif(
    not matting.MODEL_PATH.exists(),
    reason="the RVM matting model is not present in this checkout",
)


@pytest.fixture(autouse=True)
def _fixed_opening_angle(monkeypatch):
    """Pin the hook opening roll, as in test_desktop_closing.py:
    these pins judge the backdrop swap, not the opening angle."""
    monkeypatch.setattr(
        gp, "pick_hook_opening_angle", lambda: "straight-on")


# ---------------------------------------------------------------------------
# The prompt swap (pure)
# ---------------------------------------------------------------------------

HOOK_LINE = "My head buzzes mornings, I'm holding words before they slip."
SCRIPT = "It sits there unnamed while the morning slides by."


def _create_strategy(camera="handheld"):
    return {
        "hook_line": HOOK_LINE,
        "hook_concept": "Naming the buzzing head before the words slip.",
        "hook_action": "One hand rises to the temple, eyes wide.",
        "segments": [
            {"index": 0, "role": "hook", "seconds": 4,
             "goal": "Stop the scroll on the buzzing head",
             "script": HOOK_LINE,
             "action": "One hand rises to the temple, eyes wide."},
            {"index": 1, "role": "middle", "seconds": 6,
             "goal": "Hold the moment for the demo",
             "script": SCRIPT,
             "action": "The hand drops as she reaches for the words."},
        ],
        "scene": {
            "location": "Bedroom in the morning",
            "camera_angle": "", "framing": "", "lighting": "",
            "visual_style": "", "character_positioning": "",
            "wardrobe": "Plain charcoal t-shirt",
            "props": "", "color_palette": "",
        },
        "performance": {"movement": "Sudden, wide-awake movements."},
        "camera_setup": camera,
    }


def _create_plan(**extra):
    plan = {"hook_seconds": 4, "location": "Bedroom in the morning",
            "duration_seconds": 10, "camera_setup": "handheld"}
    plan.update(extra)
    return plan


PROFILE = {"brand_name": "SameApp", "platforms": ["iOS", "Android"]}


def _prompt(budget, **plan_extra):
    return gp.build_segment_prompt(
        strategy=_create_strategy(), profile=PROFILE, template={},
        duration=10, plan=_create_plan(**plan_extra),
        prompt_budget=budget, silent=False)


class TestMagentaPrompt:
    def test_the_default_pick_assembles_byte_identically(self):
        """No backdrop key, an explicit "place", and a stale value
        all assemble the prompt Create assembled before this round."""
        for budget in (6800, 4090):
            plain = _prompt(budget)
            explicit = _prompt(budget, backdrop_mode="place")
            stale = _prompt(budget, backdrop_mode="green-screen")
            assert explicit == plain
            assert stale == plain
            assert "MAGENTA" not in plain
            assert "WHERE THIS HAPPENS" in plain

    def test_the_demo_pick_swaps_the_where_for_the_magenta(self):
        demo = _prompt(6800, backdrop_mode="demo")
        assert gp._MAGENTA_BACKDROP in demo
        assert "WHERE THIS HAPPENS" not in demo
        assert "WHERE — one place" not in demo
        # The place itself is gone with its statement: nothing may
        # have the model build the room around the screen.
        assert "Bedroom in the morning" not in demo

    def test_the_magenta_stands_at_every_tier(self):
        """Full, condensed and tightest: whichever form the fit
        selects, a demo build carries the statement and no WHERE."""
        assert gp._MAGENTA_BACKDROP in _prompt(6800, backdrop_mode="demo")
        squeezed = _prompt(4090, backdrop_mode="demo")
        assert "MAGENTA SCREEN" in squeezed
        assert "WHERE THIS HAPPENS" not in squeezed
        tightest = _prompt(2400, backdrop_mode="demo")
        assert gp._TIGHTEST_MAGENTA_BACKDROP in tightest

    def test_a_saturated_demo_build_fits_the_ceiling(self):
        """The magenta is priced into the floors (the Dec 1
        talking-block precedent): a demo build at the model's own
        4,090 ceiling comes back under it."""
        demo = _prompt(4090, backdrop_mode="demo")
        assert len(demo) <= 4090

    def test_the_magenta_stands_even_with_no_place_on_the_plan(self):
        """A demo render has no place to fall back on: the statement
        is emitted on the pick alone, not on a location's presence."""
        plan = _create_plan(backdrop_mode="demo")
        del plan["location"]
        demo = gp.build_segment_prompt(
            strategy=_create_strategy(), profile=PROFILE, template={},
            duration=10, plan=plan, prompt_budget=6800, silent=False)
        assert "MAGENTA SCREEN" in demo


# ---------------------------------------------------------------------------
# The wardrobe steering (pure)
# ---------------------------------------------------------------------------

class TestMagentaWardrobe:
    def test_the_classifier_names_the_family_and_nothing_else(self):
        assert template_library.wardrobe_colour_family(
            "Soft pink knit sweater") == "magenta"
        assert template_library.wardrobe_colour_family(
            "Magenta blouse") == "magenta"
        assert template_library.wardrobe_colour_family(
            "Fuchsia scarf over a white tee") == "magenta"
        assert template_library.wardrobe_colour_family(
            "Sage green cardigan") is None
        assert template_library.wardrobe_colour_family(
            "Navy blazer") is None
        assert template_library.wardrobe_colour_family("") is None
        assert template_library.wardrobe_colour_family(None) is None

    def test_the_drop_keeps_the_rest_and_never_empties(self):
        options = {"wardrobe": ["Soft pink sweater", "Navy blazer",
                                "Charcoal t-shirt"],
                   "location": ["Kitchen"]}
        out = template_library.drop_magenta_wardrobe(options)
        assert out["wardrobe"] == ["Navy blazer", "Charcoal t-shirt"]
        assert out["location"] == ["Kitchen"]
        only = {"wardrobe": ["Soft pink sweater"]}
        assert template_library.drop_magenta_wardrobe(only)["wardrobe"] == [
            "Soft pink sweater"]


# ---------------------------------------------------------------------------
# Server-backed pins: migration, PATCH, submit, persist
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-backdrop-")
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

    original = (
        server.pipeline.VIDEOS_DIR,
        server.pipeline.GENERATED_DIR,
        server.pipeline.FRAMES_DIR,
    )
    server.pipeline.VIDEOS_DIR = Path(tmpdir) / "videos"
    server.pipeline.GENERATED_DIR = Path(tmpdir) / "generated"
    server.pipeline.FRAMES_DIR = Path(tmpdir) / "frames"
    for d in (
        server.pipeline.VIDEOS_DIR,
        server.pipeline.GENERATED_DIR,
        server.pipeline.FRAMES_DIR,
    ):
        d.mkdir(parents=True, exist_ok=True)

    asyncio.run(server.init_db())
    try:
        yield server
    finally:
        (
            server.pipeline.VIDEOS_DIR,
            server.pipeline.GENERATED_DIR,
            server.pipeline.FRAMES_DIR,
        ) = original
        sys.modules.pop("server", None)


def _run(coro):
    return asyncio.run(coro)


def _profile(api, name):
    from models import ApproveAppProfileRequest, BrandProfileCreateRequest
    profile = _run(api.create_brand(payload=BrandProfileCreateRequest(
        brand_name=name, app_category="Wellness",
        brand_description="Speak your journal entry instead of writing it.",
        target_audience="people too tired to write at night",
        core_features=["Voice entries", "Emotion check-ins"],
        usage_moments=["Winding down after work"],
        outcome_statements=[{
            "outcome": "Clearing the day's thoughts out loud",
            "who_feels_it": "people too tired to write",
            "from_feature": "Voice entries",
            "how_it_helps": "Talking replaces writing the entry",
        }],
    ), user_id=ANON))
    _run(api.approve_app_profile(
        profile_id=profile["id"], payload=ApproveAppProfileRequest(),
        user_id=ANON))
    return profile


def _wizard_project(api, name):
    from models import CreateStudioProjectRequest
    profile = _profile(api, name)
    project = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
        brand_profile_id=profile["id"]), user_id=ANON))
    return project, profile


class TestBackdropMigration:
    def test_step_18_columns_stand_on_both_tables(self, api):
        conn = sqlite3.connect(str(api.DB_PATH))
        try:
            project_cols = {row[1] for row in conn.execute(
                "PRAGMA table_info(studio_projects)")}
            generation_cols = {row[1] for row in conn.execute(
                "PRAGMA table_info(generations)")}
        finally:
            conn.close()
        for col in ("backdrop_mode", "backdrop_demo_asset_id",
                    "backdrop_presenter_size", "backdrop_presenter_position",
                    "backdrop_demo_fit"):
            assert col in project_cols, col
            assert col in generation_cols, col


class TestBackdropPickValidation:
    def test_a_fresh_project_reads_the_standing_defaults(self, api):
        project, _ = _wizard_project(api, "Backdrop Defaults")
        out = _run(api.get_studio_project(project["id"], ANON))
        assert out["backdrop_mode"] == "place"
        assert out["backdrop_presenter_size"] == "medium"
        assert out["backdrop_presenter_position"] == "bottom_right"
        assert out["backdrop_demo_fit"] == "fill"

    def test_the_picks_save_and_read_back(self, api):
        from models import UpdateStudioProjectRequest
        project, _ = _wizard_project(api, "Backdrop Saves")
        out = _run(api.update_studio_project(
            project["id"],
            UpdateStudioProjectRequest(
                backdrop_mode="demo",
                backdrop_demo_asset_id="asset-123",
                backdrop_presenter_size="large",
                backdrop_presenter_position="full_height_right",
                backdrop_demo_fit="phone"),
            ANON))
        assert out["backdrop_mode"] == "demo"
        assert out["backdrop_demo_asset_id"] == "asset-123"
        assert out["backdrop_presenter_size"] == "large"
        assert out["backdrop_presenter_position"] == "full_height_right"
        assert out["backdrop_demo_fit"] == "phone"
        # And an empty demo pick clears.
        out = _run(api.update_studio_project(
            project["id"],
            UpdateStudioProjectRequest(backdrop_demo_asset_id=""),
            ANON))
        assert not out["backdrop_demo_asset_id"]

    def test_values_no_control_offers_are_refused(self, api):
        from fastapi import HTTPException
        from models import UpdateStudioProjectRequest
        project, _ = _wizard_project(api, "Backdrop Refused")
        for field, value in (
            ("backdrop_mode", "green"),
            ("backdrop_presenter_size", "huge"),
            ("backdrop_presenter_position", "top_left"),
            ("backdrop_demo_fit", "stretch"),
        ):
            with pytest.raises(HTTPException) as exc:
                _run(api.update_studio_project(
                    project["id"],
                    UpdateStudioProjectRequest(**{field: value}),
                    ANON))
            assert exc.value.status_code == 400, field

    def test_a_stale_stored_pick_heals_on_read(self, api):
        project, _ = _wizard_project(api, "Backdrop Heals")
        _run(api._execute(
            "UPDATE studio_projects SET backdrop_mode = 'green-screen', "
            "backdrop_presenter_size = 'huge' WHERE id = ?",
            (project["id"],)))
        out = _run(api.get_studio_project(project["id"], ANON))
        assert out["backdrop_mode"] == "place"
        assert out["backdrop_presenter_size"] == "medium"


class TestDirectionOptionsSteering:
    def test_the_static_offer_is_unchanged_by_the_demo_pick(self, api):
        """Today's static wardrobe lists carry no magenta-family
        option, so the demo drop is a no-op on the first offer —
        the steering bites on refreshed options (pinned below) and
        stands as a guard. What this pins is that asking under the
        demo pick changes nothing else about the reply."""
        _, profile = _wizard_project(api, "Backdrop Options")
        place = _run(api.profile_direction_options(
            profile["id"], "", "", "place", ANON))
        demo = _run(api.profile_direction_options(
            profile["id"], "", "", "demo", ANON))
        assert demo == place

    def test_a_wardrobe_refresh_drops_magenta_under_the_demo_pick(
            self, api, monkeypatch):
        import ai_service
        from models import RefreshDirectionOptionsRequest
        _, profile = _wizard_project(api, "Backdrop Refresh")
        fresh = [
            "Soft pink knit sweater", "Navy blazer over a white tee",
            "Charcoal t-shirt", "Sage green cardigan", "Cream blouse",
        ]

        async def fake_chat(**kwargs):
            return {"options": list(fresh)}

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
        demo = _run(api.refresh_profile_direction_options(
            profile["id"],
            RefreshDirectionOptionsRequest(
                field="wardrobe", backdrop_mode="demo"),
            ANON))
        assert "Soft pink knit sweater" not in demo["options"]
        assert "Navy blazer over a white tee" in demo["options"]
        place = _run(api.refresh_profile_direction_options(
            profile["id"],
            RefreshDirectionOptionsRequest(
                field="wardrobe", backdrop_mode="place"),
            ANON))
        assert "Soft pink knit sweater" in place["options"]


# ---------------------------------------------------------------------------
# Submit: the freeze and the refusal
# ---------------------------------------------------------------------------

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
    """test_generation_api.py's ready-project shape, trimmed: an
    approved profile, a template, a face asset, a stamped strategy,
    marked ready."""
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
    face = Path(tempfile.mkdtemp(prefix="tiktok-backdrop-")) / "face.png"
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
         "A short script for the app.", json.dumps(FAKE_STRATEGY),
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


def _backdrop_asset(api, profile_id, path, *, owner=ANON, kind="screen_recording", status="active"):
    asset_id = str(uuid.uuid4())
    _run(api._execute(
        "INSERT INTO assets (id, brand_profile_id, user_id, kind, file_path, status) VALUES (?, ?, ?, ?, ?, ?)",
        (asset_id, profile_id, owner, kind, str(path), status),
    ))
    return asset_id


class TestSubmitBackdrop:
    @pytest.fixture(autouse=True)
    def _stub_text_calls(self, monkeypatch):
        import ai_service
        from routers import brands

        async def skip_text(*args, **kwargs):
            return None

        monkeypatch.setattr(brands, "_auto_generate_content_angles", skip_text)
        monkeypatch.setattr(ai_service, "assess_spoken_quality_with_model", skip_text)

    @needs_ffmpeg
    def test_a_demo_submit_freezes_the_pick_and_prompts_magenta(
            self, api, monkeypatch, tmp_path):
        from models import StudioGenerationRequest, UpdateStudioProjectRequest
        calls = _mock_submit(api, monkeypatch)
        project, profile = _ready_project(api, "Backdrop Submit Demo")
        asset_id = _backdrop_asset(api, profile["id"], _make_clip(tmp_path / "demo.mov"))
        _run(api.update_studio_project(
            project["id"],
            UpdateStudioProjectRequest(
                backdrop_mode="demo", backdrop_demo_asset_id=asset_id,
                backdrop_presenter_size="small",
                backdrop_presenter_position="bottom_left",
                backdrop_demo_fit="phone"),
            ANON))
        _run(api.submit_project_generation(
            project_id=project["id"], payload=StudioGenerationRequest(),
            user_id=ANON))
        assert len(calls) == 1
        assert "MAGENTA SCREEN" in calls[0]["prompt"]
        row = _run(api._fetch_one(
            "SELECT * FROM generations WHERE studio_project_id = ?",
            (project["id"],)))
        assert row["backdrop_mode"] == "demo"
        assert row["backdrop_demo_asset_id"] == asset_id
        # The size/position/fit picks were removed (Dec 2 2026,
        # Kasra's reversal): the stored values above are accepted
        # and stored on the project, but the render freezes the
        # built-in defaults — a stored Large never reaches a
        # composite, because the founder cannot preview what a
        # pick would look like.
        assert row["backdrop_presenter_size"] == "medium"
        assert row["backdrop_presenter_position"] == "bottom_right"
        assert row["backdrop_demo_fit"] == "fill"

    @needs_ffmpeg
    def test_a_demo_submit_freezes_the_picked_stretch(
            self, api, monkeypatch, tmp_path):
        # The backdrop stretch (Dec 17 2026, Kasra's order): the
        # Generation section's pre-render pick rides the request
        # and freezes onto the row, where the persist composite
        # reads it exactly as it reads a locked-in adjust's.
        from models import StudioGenerationRequest, UpdateStudioProjectRequest
        _mock_submit(api, monkeypatch)
        project, profile = _ready_project(api, "Backdrop Submit Stretch")
        asset_id = _backdrop_asset(api, profile["id"], _make_clip(tmp_path / "demo.mov"))
        _run(api.update_studio_project(
            project["id"],
            UpdateStudioProjectRequest(
                backdrop_mode="demo", backdrop_demo_asset_id=asset_id),
            ANON))
        _run(api.submit_project_generation(
            project_id=project["id"],
            payload=StudioGenerationRequest(
                backdrop_offset_seconds=2.5, backdrop_end_seconds=9.5),
            user_id=ANON))
        row = _run(api._fetch_one(
            "SELECT * FROM generations WHERE studio_project_id = ?",
            (project["id"],)))
        assert row["backdrop_demo_offset_seconds"] == 2.5
        assert row["backdrop_demo_end_seconds"] == 9.5

    @needs_ffmpeg
    def test_a_demo_submit_without_a_stretch_freezes_none(
            self, api, monkeypatch, tmp_path):
        from models import StudioGenerationRequest, UpdateStudioProjectRequest
        _mock_submit(api, monkeypatch)
        project, profile = _ready_project(api, "Backdrop Submit No Stretch")
        asset_id = _backdrop_asset(api, profile["id"], _make_clip(tmp_path / "demo.mov"))
        _run(api.update_studio_project(
            project["id"],
            UpdateStudioProjectRequest(
                backdrop_mode="demo", backdrop_demo_asset_id=asset_id),
            ANON))
        _run(api.submit_project_generation(
            project_id=project["id"], payload=StudioGenerationRequest(),
            user_id=ANON))
        row = _run(api._fetch_one(
            "SELECT * FROM generations WHERE studio_project_id = ?",
            (project["id"],)))
        assert row["backdrop_demo_offset_seconds"] is None
        assert row["backdrop_demo_end_seconds"] is None

    @needs_ffmpeg
    def test_an_end_not_past_the_start_freezes_as_no_end(
            self, api, monkeypatch, tmp_path):
        from models import StudioGenerationRequest, UpdateStudioProjectRequest
        _mock_submit(api, monkeypatch)
        project, profile = _ready_project(api, "Backdrop Submit Crossed Stretch")
        asset_id = _backdrop_asset(api, profile["id"], _make_clip(tmp_path / "demo.mov"))
        _run(api.update_studio_project(
            project["id"],
            UpdateStudioProjectRequest(
                backdrop_mode="demo", backdrop_demo_asset_id=asset_id),
            ANON))
        _run(api.submit_project_generation(
            project_id=project["id"],
            payload=StudioGenerationRequest(
                backdrop_offset_seconds=9.5, backdrop_end_seconds=2.5),
            user_id=ANON))
        row = _run(api._fetch_one(
            "SELECT * FROM generations WHERE studio_project_id = ?",
            (project["id"],)))
        assert row["backdrop_demo_offset_seconds"] == 9.5
        assert row["backdrop_demo_end_seconds"] is None

    def test_a_place_submit_carries_no_stretch(self, api, monkeypatch):
        # The stretch exists only under the demo backdrop: a
        # place render freezes none, whatever the request says.
        from models import StudioGenerationRequest
        _mock_submit(api, monkeypatch)
        project, profile = _ready_project(api, "Backdrop Place Stretch")
        _run(api.submit_project_generation(
            project_id=project["id"],
            payload=StudioGenerationRequest(
                backdrop_offset_seconds=2.5, backdrop_end_seconds=9.5),
            user_id=ANON))
        row = _run(api._fetch_one(
            "SELECT * FROM generations WHERE studio_project_id = ?",
            (project["id"],)))
        assert row["backdrop_mode"] == "place"
        assert row["backdrop_demo_offset_seconds"] is None
        assert row["backdrop_demo_end_seconds"] is None

    @pytest.mark.parametrize("failure", ["missing row", "missing file", "corrupt", "archived", "different app", "different owner", "image"])
    def test_unavailable_demo_does_not_submit_to_provider(self, api, monkeypatch, tmp_path, failure):
        from fastapi import HTTPException
        from models import StudioGenerationRequest, UpdateStudioProjectRequest

        calls = _mock_submit(api, monkeypatch)
        monkeypatch.setattr(api.storage_service, "is_configured", lambda: False)
        project, profile = _ready_project(api, "Unavailable demo")
        path = tmp_path / "demo.mp4"
        if failure != "missing file":
            path.write_bytes(b"not a video")
        asset_id = str(uuid.uuid4()) if failure == "missing row" else _backdrop_asset(
            api, str(uuid.uuid4()) if failure == "different app" else profile["id"], path,
            owner="someone-else" if failure == "different owner" else ANON,
            kind="screenshot" if failure == "image" else "screen_recording",
            status="archived" if failure == "archived" else "active",
        )
        _run(api.update_studio_project(project["id"], UpdateStudioProjectRequest(
            backdrop_mode="demo", backdrop_demo_asset_id=asset_id), ANON))

        with pytest.raises(HTTPException) as exc:
            _run(api.submit_project_generation(project["id"], StudioGenerationRequest(), ANON))
        assert exc.value.status_code == 409
        assert "Pick another demo clip" in exc.value.detail
        assert calls == []
        assert not _run(api._fetch_one("SELECT id FROM generations WHERE studio_project_id = ?", (project["id"],)))

    @needs_ffmpeg
    def test_removal_between_probe_and_reservation_does_not_submit(self, api, monkeypatch, tmp_path):
        from fastapi import HTTPException
        from models import StudioGenerationRequest, UpdateStudioProjectRequest

        calls = _mock_submit(api, monkeypatch)
        monkeypatch.setattr(api.storage_service, "delete_asset", lambda *_: True)
        project, profile = _ready_project(api, "Removed after preflight")
        asset_id = _backdrop_asset(api, profile["id"], _make_clip(tmp_path / "demo.mp4"))
        _run(api.update_studio_project(project["id"], UpdateStudioProjectRequest(
            backdrop_mode="demo", backdrop_demo_asset_id=asset_id), ANON))
        preflight = api._preflight_demo_backdrop

        async def probe_then_delete(scope):
            await preflight(scope)
            await api.delete_asset(asset_id, ANON)

        monkeypatch.setattr(api, "_preflight_demo_backdrop", probe_then_delete)
        with pytest.raises(HTTPException) as exc:
            _run(api.submit_project_generation(project["id"], StudioGenerationRequest(), ANON))
        assert exc.value.status_code == 409
        assert calls == []
        assert not _run(api._fetch_one("SELECT id FROM generations WHERE studio_project_id = ?", (project["id"],)))

    def test_backdrop_use_warns_and_live_render_blocks_deletion(self, api, monkeypatch, tmp_path):
        from fastapi import HTTPException
        from models import UpdateStudioProjectRequest

        monkeypatch.setattr(api.storage_service, "delete_asset", lambda *_: True)
        project, profile = _wizard_project(api, "Backing demo usage")
        asset_id = _backdrop_asset(api, profile["id"], tmp_path / "demo.mp4")
        _run(api.update_studio_project(project["id"], UpdateStudioProjectRequest(
            backdrop_mode="demo", backdrop_demo_asset_id=asset_id), ANON))
        uses = _run(api.get_asset_usage(asset_id, ANON))
        assert uses["usage_count"] == 1
        assert uses["used_in"][0]["studio_project_id"] == project["id"]
        gen_id = str(uuid.uuid4())
        _run(api._execute(
            "INSERT INTO generations (id, brand_profile_id, user_id, status, backdrop_mode, backdrop_demo_asset_id)"
            " VALUES (?, ?, ?, 'submitted', 'demo', ?)", (gen_id, profile["id"], ANON, asset_id)))
        with pytest.raises(HTTPException) as exc:
            _run(api.delete_asset(asset_id, ANON))
        assert exc.value.status_code == 409
        assert "Wait for the render to finish" in exc.value.detail
        _run(api._execute("UPDATE generations SET status = 'completed' WHERE id = ?", (gen_id,)))
        job = _run(api._enqueue_persist_job(gen_id, ANON))
        with pytest.raises(HTTPException) as exc:
            _run(api.delete_asset(asset_id, ANON))
        assert exc.value.status_code == 409
        _run(api._execute("UPDATE jobs SET status = 'completed' WHERE id = ?", (job,)))
        assert _run(api.delete_asset(asset_id, ANON))["usage_count"] == 1

    def test_a_demo_submit_with_no_demo_refuses_before_spend(
            self, api, monkeypatch):
        from fastapi import HTTPException
        from models import StudioGenerationRequest, UpdateStudioProjectRequest
        calls = _mock_submit(api, monkeypatch)
        project, _ = _ready_project(api, "Backdrop Submit Refused")
        _run(api.update_studio_project(
            project["id"],
            UpdateStudioProjectRequest(backdrop_mode="demo"),
            ANON))
        with pytest.raises(HTTPException) as exc:
            _run(api.submit_project_generation(
                project_id=project["id"], payload=StudioGenerationRequest(),
                user_id=ANON))
        assert exc.value.status_code == 409
        assert "Pick the demo clip that plays behind her first" in exc.value.detail
        assert calls == [], "a refused submit never reaches the provider"
        row = _run(api._fetch_one(
            "SELECT * FROM generations WHERE studio_project_id = ?",
            (project["id"],)))
        assert row is None

    def test_a_place_submit_is_the_render_it_always_was(
            self, api, monkeypatch):
        from models import StudioGenerationRequest
        calls = _mock_submit(api, monkeypatch)
        project, _ = _ready_project(api, "Backdrop Submit Place")
        _run(api.submit_project_generation(
            project_id=project["id"], payload=StudioGenerationRequest(),
            user_id=ANON))
        assert len(calls) == 1
        assert "MAGENTA" not in calls[0]["prompt"]
        row = _run(api._fetch_one(
            "SELECT * FROM generations WHERE studio_project_id = ?",
            (project["id"],)))
        assert row["backdrop_mode"] == "place"

    @needs_ffmpeg
    def test_a_demo_submit_renders_fixed_whatever_the_pick_says(
            self, api, monkeypatch, tmp_path):
        # The backdrop forces the fixed camera (Kasra's order,
        # Dec 9 2026): while the demo stands behind her, the
        # render is shot on the placed camera whatever the
        # camera pick says — the app behind her is the proof
        # and must stay readable and steady. The pick itself is
        # never rewritten: the stored value stands for when the
        # backdrop turns off again.
        from models import StudioGenerationRequest, UpdateStudioProjectRequest
        calls = _mock_submit(api, monkeypatch)
        project, profile = _ready_project(api, "Backdrop Submit Fixed")
        asset_id = _backdrop_asset(api, profile["id"], _make_clip(tmp_path / "demo.mov"))
        _run(api.update_studio_project(
            project["id"],
            UpdateStudioProjectRequest(
                camera_setup="handheld",
                backdrop_mode="demo", backdrop_demo_asset_id=asset_id),
            ANON))
        _run(api.submit_project_generation(
            project_id=project["id"], payload=StudioGenerationRequest(),
            user_id=ANON))
        assert len(calls) == 1
        assert "Fixed camera: a stationary phone" in calls[0]["prompt"]
        row = _run(api._fetch_one(
            "SELECT * FROM generations WHERE studio_project_id = ?",
            (project["id"],)))
        assert row["backdrop_mode"] == "demo"
        assert row["camera_setup"] == "fixed"
        # The stored pick stands untouched by the forcing.
        stored = _run(api._fetch_one(
            "SELECT camera_setup FROM studio_projects WHERE id = ?",
            (project["id"],)))
        assert stored["camera_setup"] == "handheld"

    def test_a_place_submit_records_the_pick_it_was_given(
            self, api, monkeypatch):
        # The other way (Kasra's order, Dec 9 2026): with the
        # backdrop off, the render follows the camera setup
        # again — the row records the pick, not the forcing.
        from models import StudioGenerationRequest, UpdateStudioProjectRequest
        calls = _mock_submit(api, monkeypatch)
        project, _ = _ready_project(api, "Backdrop Submit Pick")
        _run(api.update_studio_project(
            project["id"],
            UpdateStudioProjectRequest(camera_setup="handheld"),
            ANON))
        _run(api.submit_project_generation(
            project_id=project["id"], payload=StudioGenerationRequest(),
            user_id=ANON))
        assert len(calls) == 1
        row = _run(api._fetch_one(
            "SELECT * FROM generations WHERE studio_project_id = ?",
            (project["id"],)))
        assert row["backdrop_mode"] == "place"
        assert row["camera_setup"] == "handheld"


class TestGenerationCameraSetup:
    """The generation-time half of the backdrop forcing (Kasra's
    order, Dec 9 2026): a plan or strategy written while the
    demo backdrop stands is written under the fixed camera, so
    its staging and its opening beat are planned for the placed
    camera from the start. The resolution is the router's one
    helper, read off the project row as it stands."""

    def test_the_demo_backdrop_forces_fixed_for_generation(self):
        from routers import studio as studio_router
        resolve = studio_router._generation_camera_setup
        assert resolve({"backdrop_mode": "demo", "camera_setup": "handheld"}) == "fixed"
        assert resolve({"backdrop_mode": "demo"}) == "fixed"

    def test_the_pick_rules_again_with_the_backdrop_off(self):
        from routers import studio as studio_router
        resolve = studio_router._generation_camera_setup
        assert resolve({"backdrop_mode": "place", "camera_setup": "handheld"}) == "handheld"
        assert resolve({"backdrop_mode": "place", "camera_setup": "fixed"}) == "fixed"
        assert resolve({"camera_setup": "fixed"}) == "fixed"
        assert resolve({}) == "handheld"

    def test_hooksnap_never_carries_the_forcing(self):
        from routers import studio as studio_router
        resolve = studio_router._generation_camera_setup
        assert resolve({
            "backdrop_mode": "demo", "surface": "hook_cta",
            "camera_setup": "handheld",
        }) == "handheld"


# ---------------------------------------------------------------------------
# Persist: the composite runs only for marked rows, and refuses loudly
# ---------------------------------------------------------------------------

def _make_clip(path: Path) -> Path:
    """A 3s detailed synthetic clip (the blur gate suite's shape)."""
    subprocess.run(
        [
            FFMPEG, "-y", "-v", "error",
            "-f", "lavfi", "-i", "testsrc2=size=360x640:rate=10:duration=3",
            "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
            "-shortest", str(path),
        ],
        check=True, capture_output=True,
    )
    return path


GOOD_STATS = {"frames": 30, "coverage_mean": 0.35,
              "bad_frame_fraction": 0.0, "top_corner_mean": 0.0}


@needs_ffmpeg
class TestPersistBackdrop:
    def _setup(self, api, monkeypatch, tmp: Path, generation_id: str,
               backdrop: dict, composite_result):
        """A fresh-download persist with the composite stubbed:
        records composite and rescale calls, returns the delivery."""
        source = _make_clip(tmp / f"{generation_id}-source.mp4")
        demo_file = _make_clip(tmp / f"{generation_id}-demo.mp4")
        from models import now_iso
        now = now_iso()
        _run(api._execute(
            "INSERT INTO assets (id, brand_profile_id, kind, name, file_path,"
            " label, created_at, updated_at, user_id)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (f"demo-{generation_id}", "profile-backdrop", "screen_recording",
             "Demo", str(demo_file), "Demo", now, now, ANON)))
        row = {
            "id": generation_id,
            "model": "heygen-video-1",
            "duration": 3,
            "trim_to_seconds": 0,
            "video_url": "https://provider.example/render.mp4",
            "openrouter_job_id": f"job-{generation_id}",
            "r2_url": "",
            "studio_project_id": "",
            "camera_setup": "handheld",
            **backdrop,
        }

        async def fake_download(url, gid):
            target = api.pipeline.VIDEOS_DIR / f"{gid}.mp4"
            shutil.copyfile(source, target)
            return target, None

        calls = {"composite": [], "rescale": []}

        async def fake_composite(path, demo, size="medium",
                                 position="bottom_right", fit="fill",
                                 timeout=1800, presenter_start_seconds=0.0,
                                 presenter_limit_seconds=0.0):
            calls["composite"].append(
                {"path": path, "demo": demo, "size": size,
                 "position": position, "fit": fit,
                 "presenter_start_seconds": presenter_start_seconds,
                 "presenter_limit_seconds": presenter_limit_seconds})
            if composite_result is None:
                return None, ["stubbed composite failure"], {}
            shutil.copyfile(source, path)
            return path, [], composite_result

        async def fake_rescale(path, timeout=600):
            calls["rescale"].append(path)
            return None, []

        async def fake_combined_refused(path, at, head_offset=0.0):
            return None, ["combined pass refused in the stub"]

        uploads = []
        monkeypatch.setattr("server._download_generation_video", fake_download)
        # These tests pin the backdrop seats on the sequential save
        # chain; the combined pass (test_save_speed.py's subject) is
        # refused here so the sequence below is the one exercised.
        monkeypatch.setattr(
            "server.overlays.apply_move_and_canvas", fake_combined_refused)
        monkeypatch.setattr("server.overlays.composite_over_demo", fake_composite)
        monkeypatch.setattr("server.overlays.rescale_to_canvas", fake_rescale)
        monkeypatch.setattr(
            "server.storage_service.upload_video",
            lambda user_id, gid, path: uploads.append(gid)
            or f"https://storage.example/{gid}.mp4",
        )
        outcome = _run(api._persist_generation_clip(
            row, ANON, "https://provider.example/render.mp4"))
        return outcome, uploads, calls

    def test_a_marked_row_composites_and_delivers(self, api, monkeypatch, tmp_path):
        backdrop = {
            "backdrop_mode": "demo",
            "backdrop_demo_asset_id": "demo-marked-ok",
            "backdrop_presenter_size": "large",
            "backdrop_presenter_position": "bottom_left",
            "backdrop_demo_fit": "phone",
        }
        (stored_url, storage_error, _), uploads, calls = self._setup(
            api, monkeypatch, tmp_path, "marked-ok", backdrop, GOOD_STATS)
        assert stored_url == "https://storage.example/marked-ok.mp4"
        assert uploads == ["marked-ok"]
        assert len(calls["composite"]) == 1
        call = calls["composite"][0]
        # The row above carries the pre-removal picks (large /
        # bottom_left / phone, frozen before Dec 2 2026): the
        # composite resolves the built-in defaults regardless of
        # any stored value, because the picks are gone and the
        # founder cannot preview what they would look like.
        assert call["size"] == "medium"
        assert call["position"] == "bottom_right"
        assert call["fit"] == "fill"
        # The composite output IS the canvas: no rescale follows it.
        assert calls["rescale"] == []

    def test_an_unmarked_row_never_composites(self, api, monkeypatch, tmp_path):
        (stored_url, _, _), uploads, calls = self._setup(
            api, monkeypatch, tmp_path, "unmarked", {}, GOOD_STATS)
        assert stored_url == "https://storage.example/unmarked.mp4"
        assert uploads == ["unmarked"]
        assert calls["composite"] == []
        assert len(calls["rescale"]) == 1

    def test_a_failed_composite_refuses_delivery(self, api, monkeypatch, tmp_path):
        backdrop = {"backdrop_mode": "demo",
                    "backdrop_demo_asset_id": "demo-marked-fail"}
        (stored_url, storage_error, _), uploads, _ = self._setup(
            api, monkeypatch, tmp_path, "marked-fail", backdrop, None)
        assert stored_url is None
        assert storage_error == api._BACKDROP_COMPOSITE_ERROR
        assert uploads == [], "a refused render is never uploaded"

    def test_a_failed_cutout_gate_refuses_delivery(self, api, monkeypatch, tmp_path):
        backdrop = {"backdrop_mode": "demo",
                    "backdrop_demo_asset_id": "demo-marked-gate"}
        bad_stats = {"frames": 30, "coverage_mean": 0.35,
                     "bad_frame_fraction": 0.0, "top_corner_mean": 0.9}
        (stored_url, storage_error, _), uploads, _ = self._setup(
            api, monkeypatch, tmp_path, "marked-gate", backdrop, bad_stats)
        assert stored_url is None
        assert storage_error == overlays.CUTOUT_GATE_ERROR
        assert uploads == []

    def test_a_missing_demo_refuses_delivery(self, api, monkeypatch, tmp_path):
        backdrop = {"backdrop_mode": "demo",
                    "backdrop_demo_asset_id": "demo-not-on-file"}
        (stored_url, storage_error, _), uploads, calls = self._setup(
            api, monkeypatch, tmp_path, "marked-missing", backdrop, GOOD_STATS)
        assert stored_url is None
        assert storage_error == api._BACKDROP_DEMO_MISSING_ERROR
        assert uploads == []
        assert calls["composite"] == []

    def test_the_backdrop_refusal_fails_the_generation_row(self, api):
        generation_id = "backdrop-row-fails"
        _run(api._execute(
            "INSERT INTO generations (id, user_id, status, created_at, updated_at) "
            "VALUES (?, ?, 'generating', ?, ?)",
            (generation_id, ANON, api.now_iso(), api.now_iso()),
        ))
        _run(api._apply_persist_outcome(
            generation_id, ANON, "", None, api._BACKDROP_COMPOSITE_ERROR, 3))
        row = _run(api._fetch_one(
            "SELECT * FROM generations WHERE id = ?", (generation_id,)))
        assert row["status"] == "failed"
        assert row["error"] == api._BACKDROP_COMPOSITE_ERROR
        assert row["retryable"] == 1

    def _persist_with_standing_copy(self, api, monkeypatch, tmp: Path,
                                    generation_id: str, standing: Path):
        """A re-run persist: the local copy already stands (a prior
        persist died mid-flight), the composite is stubbed, and the
        delivery is returned with the composite calls recorded."""
        shutil.copyfile(standing, api.pipeline.VIDEOS_DIR / f"{generation_id}.mp4")
        demo_file = _make_clip(tmp / f"{generation_id}-demo.mp4")
        from models import now_iso
        now = now_iso()
        _run(api._execute(
            "INSERT INTO assets (id, brand_profile_id, kind, name, file_path,"
            " label, created_at, updated_at, user_id)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (f"demo-{generation_id}", "profile-backdrop", "screen_recording",
             "Demo", str(demo_file), "Demo", now, now, ANON)))
        sharp = _make_clip(tmp / f"{generation_id}-sharp.mp4")
        row = {
            "id": generation_id,
            "model": "heygen-video-1",
            "duration": 3,
            "trim_to_seconds": 0,
            "video_url": "https://provider.example/render.mp4",
            "openrouter_job_id": f"job-{generation_id}",
            "r2_url": "",
            "studio_project_id": "",
            "camera_setup": "handheld",
            "backdrop_mode": "demo",
            "backdrop_demo_asset_id": f"demo-{generation_id}",
        }
        calls = []

        async def fake_composite(path, demo, size="medium",
                                 position="bottom_right", fit="fill",
                                 timeout=1800, presenter_start_seconds=0.0,
                                 presenter_limit_seconds=0.0):
            calls.append(path)
            shutil.copyfile(sharp, path)
            return path, [], GOOD_STATS

        uploads = []
        monkeypatch.setattr("server.overlays.composite_over_demo", fake_composite)
        monkeypatch.setattr(
            "server.storage_service.upload_video",
            lambda user_id, gid, path: uploads.append(gid)
            or f"https://storage.example/{gid}.mp4",
        )
        outcome = _run(api._persist_generation_clip(
            row, ANON, "https://provider.example/render.mp4"))
        return outcome, uploads, calls

    def test_a_rerun_over_a_raw_magenta_copy_composites_it(
            self, api, monkeypatch, tmp_path):
        """The idempotency guard: a prior persist died after the
        download, leaving the raw magenta render as the local copy.
        The re-run must composite it, never deliver it as-is."""
        magenta = tmp_path / "raw-magenta.mp4"
        subprocess.run(
            [FFMPEG, "-y", "-v", "error", "-f", "lavfi",
             "-i", "color=c=magenta:size=360x640:rate=10:duration=3",
             "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
             "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
             "-shortest", str(magenta)],
            check=True, capture_output=True)
        (stored_url, _, _), uploads, calls = self._persist_with_standing_copy(
            api, monkeypatch, tmp_path, "rerun-magenta", magenta)
        assert len(calls) == 1, "the re-run never composited the raw copy"
        assert stored_url == "https://storage.example/rerun-magenta.mp4"
        assert uploads == ["rerun-magenta"]

    def test_a_rerun_over_a_finished_composite_delivers_it(
            self, api, monkeypatch, tmp_path):
        """The other side: a prior persist landed the composite and
        died before the upload. The standing copy is the finished
        video (a sharp non-magenta clip stands in for it) — the
        re-run delivers it without compositing again."""
        finished = _make_clip(tmp_path / "finished.mp4")
        (stored_url, _, _), uploads, calls = self._persist_with_standing_copy(
            api, monkeypatch, tmp_path, "rerun-finished", finished)
        assert calls == [], "a finished composite was composited again"
        assert stored_url == "https://storage.example/rerun-finished.mp4"
        assert uploads == ["rerun-finished"]


# ---------------------------------------------------------------------------
# The composite machinery itself
# ---------------------------------------------------------------------------

class TestCompositeGeometry:
    def test_presenter_box_seats(self):
        # Medium bottom right on a 9:16 source: height-led box,
        # bottom-anchored, right margin. Medium is the built-in
        # default size, and its share is the 50% Kasra ordered
        # (Dec 7 2026, superseding his Dec 6 2026 pick of 60%) —
        # see the default-seat pin below.
        w, h, x, y = overlays.presenter_box("medium", "bottom_right", 720, 1280)
        assert h == round(overlays.CANVAS_HEIGHT * 0.50)
        assert w == round(h * 720 / 1280)
        assert x == overlays.CANVAS_WIDTH - w - overlays.PRESENTER_MARGIN
        assert y == overlays.CANVAS_HEIGHT - h
        # Bottom left mirrors the margin.
        w2, h2, x2, y2 = overlays.presenter_box("medium", "bottom_left", 720, 1280)
        assert (w2, h2, y2) == (w, h, y)
        assert x2 == overlays.PRESENTER_MARGIN
        # Full height right spans the canvas, flush right.
        w3, h3, x3, y3 = overlays.presenter_box("small", "full_height_right", 720, 1280)
        assert h3 == overlays.CANVAS_HEIGHT and y3 == 0
        assert x3 == overlays.CANVAS_WIDTH - w3
        # Unknown picks heal to the standing defaults.
        assert overlays.presenter_box("huge", "top", 720, 1280) == \
            overlays.presenter_box("medium", "bottom_right", 720, 1280)

    def test_the_default_composite_seat_stands_at_fifty_percent(self):
        # Kasra's order (Dec 7 2026), superseding his Dec 6 2026
        # pick of 60%: the built-in default size for the character
        # over the demo is 50% of the frame height, so her hand
        # movements, arm gestures, upper chest, arms and hands
        # always show. The server forces its BACKDROP_DEFAULT_*
        # picks into every composite regardless of stored rows,
        # so the seat those picks resolve to must stand at 0.50.
        # A founder's own saved demo layout still wins in the
        # backdrop adjust step — only the untouched default moves.
        server = importlib.import_module("server")
        _w, h, _x, _y = overlays.presenter_box(
            server.BACKDROP_DEFAULT_SIZE,
            server.BACKDROP_DEFAULT_POSITION, 720, 1280)
        assert h == round(overlays.CANVAS_HEIGHT * 0.50)

    def test_the_gate_verdicts(self):
        assert overlays.cutout_gate_verdict(GOOD_STATS) is None
        assert overlays.cutout_gate_verdict({}) == overlays.CUTOUT_GATE_ERROR
        assert overlays.cutout_gate_verdict(
            {**GOOD_STATS, "coverage_mean": 0.0}) == overlays.CUTOUT_GATE_ERROR
        assert overlays.cutout_gate_verdict(
            {**GOOD_STATS, "coverage_mean": 0.99}) == overlays.CUTOUT_GATE_ERROR
        assert overlays.cutout_gate_verdict(
            {**GOOD_STATS, "bad_frame_fraction": 0.5}) == overlays.CUTOUT_GATE_ERROR
        assert overlays.cutout_gate_verdict(
            {**GOOD_STATS, "top_corner_mean": 0.9}) == overlays.CUTOUT_GATE_ERROR


@needs_ffmpeg
class TestMagentaProbe:
    def test_a_magenta_render_reads_as_magenta(self, tmp_path):
        clip = tmp_path / "magenta.mp4"
        subprocess.run(
            [FFMPEG, "-y", "-v", "error", "-f", "lavfi",
             "-i", "color=c=magenta:size=360x640:rate=10:duration=2",
             "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip)],
            check=True, capture_output=True)
        assert overlays.looks_like_magenta_backdrop(clip) is True

    def test_an_ordinary_render_does_not(self, tmp_path):
        clip = _make_clip(tmp_path / "ordinary.mp4")
        assert overlays.looks_like_magenta_backdrop(clip) is False

    def test_an_unreadable_file_reads_as_magenta(self, tmp_path):
        assert overlays.looks_like_magenta_backdrop(
            tmp_path / "missing.mp4") is True


@needs_ffmpeg
class TestCompositeEndToEnd:
    def test_the_model_skip_reads_the_production_model_path(self):
        # The drift pin for the skip below: the real-machinery
        # test's skip condition must be the existence of the
        # production module's own model path (matting.MODEL_PATH,
        # the file _get_session loads) — if the skip ever read a
        # second, hard-coded path, the two could drift apart and
        # the test would run (and fail) where the app itself has
        # no model, or skip where it has one.
        marks = getattr(
            TestCompositeEndToEnd.test_the_composite_runs_on_real_machinery,
            "pytestmark", [])
        skipif = [mark for mark in marks if mark.name == "skipif"]
        assert skipif, "the real-machinery test carries no model skip"
        assert skipif[0].args[0] == (not matting.MODEL_PATH.exists())
        assert matting.MODEL_PATH.name == "rvm_mobilenetv3_fp32.onnx"
        assert matting.MODEL_PATH.parent.name == "models"

    @needs_matting_model
    def test_the_composite_runs_on_real_machinery(self, tmp_path):
        """The real RVM matte + composite over synthetic clips: the
        presenter is a moving test pattern (no person — the matte
        still runs and the composite still produces the canvas),
        the demo a plain colour. What this pins is the machinery:
        canvas out, frames counted, no crash on real model I/O.
        Cutout QUALITY is the proof's verdict, not this pin's."""
        presenter = _make_clip(tmp_path / "presenter.mp4")
        demo = tmp_path / "demo.mp4"
        subprocess.run(
            [FFMPEG, "-y", "-v", "error", "-f", "lavfi",
             "-i", "color=c=purple:size=360x640:rate=10:duration=3",
             "-c:v", "libx264", "-pix_fmt", "yuv420p", str(demo)],
            check=True, capture_output=True)
        out, warnings, stats = overlays.composite_over_demo_sync(
            presenter, demo, size="medium", position="bottom_right",
            fit="fill")
        assert out is not None, warnings
        assert stats["frames"] > 0
        assert overlays.probe_video_dims(out) == (
            overlays.CANVAS_WIDTH, overlays.CANVAS_HEIGHT)
