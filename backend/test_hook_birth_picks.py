"""
Tests for the hook line's birth selection (Kasra's order, Dec 11
2026; migration step 27).

The claims under test:
  * The generation seats stamp the project row with the steering
    picks they consumed — the HookSnap hook endpoint with the
    working copy's Focus / Shape / Opening / Moment / Opening
    Tools, the Create plan with the row's Shape and tools — and
    the read serves the stamp parsed, beside the live picks.
  * The hook endpoint's use_birth_selection flag writes the
    fresh line under the stamped selection, applied to the
    generation's working copy only: the row's standing picks are
    never rewritten by it, and with no stamp standing the flag
    changes nothing.
  * The clearer-hook rewrite's steering (_hook_cta_steering)
    reads the stamp instead of the row's live picks when one
    stands, on both surfaces, and falls back to the live picks
    when none does.
"""
import asyncio
import importlib
import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

ANON = "anonymous"
HOOK = "I'm trying to clear my head before bed but my thoughts race."

PICKS_A = {
    "hook_focus": "Clearing the day's thoughts out loud",
    "hook_shape": "statement",
    "hook_opening": "feeling",
    "hook_moment": "Winding down after work",
    "opening_tool_belief": "on",
    "opening_tool_cost": "",
    "opening_tool_charges": "",
    "opening_tool_frame": "on",
}
PICKS_B = {
    "hook_focus": "Falling asleep without replaying the day",
    "hook_shape": "question",
    "hook_opening": "action",
    "hook_moment": "Lying awake at 2am",
    "opening_tool_belief": "",
    "opening_tool_cost": "on",
    "opening_tool_charges": "",
    "opening_tool_frame": "",
}
STAMP_A = {
    "hook_focus": PICKS_A["hook_focus"],
    # The stamp's shape is the RESOLVED one since Dec 16 2026:
    # PICKS_A stands Belief-break on, which resolves Statement —
    # the same value its stored pick carried, by the rule now.
    "hook_shape": "statement",
    "hook_opening": "feeling",
    "hook_moment": "Winding down after work",
    # The resolved energy rides the stamp too (Dec 16 2026):
    # neither fixture sets one, so both resolve Lively.
    "energy": "lively",
    "tools": {"belief": True, "cost": False, "charges": False, "frame": True},
}
STAMP_B = {
    "hook_focus": PICKS_B["hook_focus"],
    # PICKS_B stands Cost-first on, which resolved Question
    # under the Dec 16 2026 rule and resolves Statement since
    # Kasra's Dec 22 2026 order — the stamp records the
    # resolution, never the stored pick (which still says
    # Question from the picking era).
    "hook_shape": "statement",
    "hook_opening": "action",
    "hook_moment": "Lying awake at 2am",
    "energy": "lively",
    "tools": {"belief": False, "cost": True, "charges": False, "frame": False},
}


@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-birth-")
    os.environ["TURSO_DATABASE_URL"] = ""
    os.environ["OPENROUTER_API_KEY"] = "test-key-not-real"
    os.environ["CLERK_JWKS_URL"] = ""

    if "server" in sys.modules:
        del sys.modules["server"]
    server = importlib.import_module("server")
    server.DB_PATH = Path(tmpdir) / "test.db"
    server.DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    original = (server.pipeline.VIDEOS_DIR, server.pipeline.GENERATED_DIR)
    server.pipeline.VIDEOS_DIR = Path(tmpdir) / "videos"
    server.pipeline.GENERATED_DIR = Path(tmpdir) / "generated"
    server.pipeline.VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
    server.pipeline.GENERATED_DIR.mkdir(parents=True, exist_ok=True)

    asyncio.run(server.init_db())
    try:
        yield server
    finally:
        server.pipeline.VIDEOS_DIR, server.pipeline.GENERATED_DIR = original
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
        usage_moments=["Winding down after work", "Lying awake at 2am"],
        outcome_statements=[
            {"outcome": "Clearing the day's thoughts out loud",
             "who_feels_it": "people too tired to write",
             "from_feature": "Voice entries",
             "how_it_helps": "Speaking it out clears the head"},
            {"outcome": "Falling asleep without replaying the day",
             "who_feels_it": "people too tired to write",
             "from_feature": "Emotion check-ins",
             "how_it_helps": "Naming the feeling settles it"},
        ],
        desired_outcomes=["Clearing the day's thoughts out loud"],
        ctas=["Try it free"],
    ), user_id=ANON))
    _run(api.approve_app_profile(
        profile_id=profile["id"], payload=ApproveAppProfileRequest(),
        user_id=ANON))
    return _run(api.get_app_profile(profile["id"], ANON))


def _hook_cta(api, name):
    from models import CreateHookCtaProjectRequest
    profile = _profile(api, name)
    project = _run(api.create_hook_cta_project(payload=CreateHookCtaProjectRequest(
        brand_profile_id=profile["id"],
    ), user_id=ANON))
    return project, profile


def _set_picks(api, project_id, picks):
    columns = ", ".join(f"{field} = ?" for field in picks)
    _run(api._execute(
        f"UPDATE studio_projects SET {columns} WHERE id = ?",
        (*picks.values(), project_id)))


def _row(api, project_id):
    return _run(api._fetch_one(
        "SELECT * FROM studio_projects WHERE id = ?", (project_id,)))


def _stub_hook_model(api, monkeypatch):
    """Replace the hook writer, capturing the project it is
    handed — the working copy is where the birth selection is
    applied, so the capture is the pin's evidence."""
    captured = {}

    async def fake_hook_line(project, profile):
        captured.update(project)
        return {
            "hook_line": HOOK,
            "hook_action": "Jerks upright in her chair, hands flying up.",
            "closing_action": "Leans in, holding the look at the camera.",
            "location": "A quiet bedroom in the evening",
        }

    monkeypatch.setattr(api.ai_service, "generate_hook_line", fake_hook_line)
    return captured


# ---------------------------------------------------------------- helpers

class TestStampHelpers:
    def test_the_stamp_records_the_picks_and_the_tools(self):
        import ai_service
        assert ai_service.hook_birth_stamp(PICKS_A) == STAMP_A

    def test_the_stamp_of_an_untouched_source_is_all_unset(self):
        import ai_service
        stamp = ai_service.hook_birth_stamp({})
        assert stamp["hook_focus"] == ""
        assert stamp["tools"] == {
            "belief": False, "cost": False, "charges": False, "frame": False,
        }

    def test_the_parse_accepts_a_dict_a_json_string_and_absence(self):
        import ai_service
        assert ai_service.hook_birth_picks(
            {"hook_birth_picks": STAMP_A}) == STAMP_A
        assert ai_service.hook_birth_picks(
            {"hook_birth_picks": json.dumps(STAMP_A)}) == STAMP_A
        assert ai_service.hook_birth_picks({"hook_birth_picks": None}) is None
        assert ai_service.hook_birth_picks({}) is None
        assert ai_service.hook_birth_picks(
            {"hook_birth_picks": "not json"}) is None

    def test_the_tools_payload_speaks_the_generation_shape(self):
        import ai_service
        assert ai_service.hook_birth_tools_payload(STAMP_A) == {
            "belief": "on", "cost": "", "charges": "", "frame": "on",
        }


# ------------------------------------------------------- the hook endpoint

class TestHookEndpointStamps:
    def test_a_generation_stamps_the_picks_it_consumed(self, api, monkeypatch):
        from models import GenerateHookLineRequest
        project, _ = _hook_cta(api, "Stamp Consumed")
        _set_picks(api, project["id"], PICKS_A)
        _stub_hook_model(api, monkeypatch)
        out = _run(api.generate_hook_cta_hook(
            project["id"], GenerateHookLineRequest(), ANON))
        # The response serves the stamp parsed, and the row
        # carries it as the column's JSON.
        assert out["hook_birth_picks"] == STAMP_A
        row = _row(api, project["id"])
        assert row["hook_birth_picks"] == STAMP_A

    def test_the_birth_flag_writes_under_the_stamp_not_the_row(self, api, monkeypatch):
        from models import GenerateHookLineRequest
        project, _ = _hook_cta(api, "Stamp Governs")
        _set_picks(api, project["id"], PICKS_A)
        _stub_hook_model(api, monkeypatch)
        _run(api.generate_hook_cta_hook(
            project["id"], GenerateHookLineRequest(), ANON))
        # The founder changes every pick, then taps the icon.
        _set_picks(api, project["id"], PICKS_B)
        captured = _stub_hook_model(api, monkeypatch)
        out = _run(api.generate_hook_cta_hook(
            project["id"],
            GenerateHookLineRequest(use_birth_selection=True), ANON))
        # The generation was handed the STAMPED selection...
        for field in ("hook_focus", "hook_shape", "hook_opening", "hook_moment"):
            assert captured[field] == PICKS_A[field]
        assert captured["opening_tool_belief"] == "on"
        assert captured["opening_tool_frame"] == "on"
        assert captured["opening_tool_cost"] == ""
        # ...the row's standing picks were never rewritten...
        row = _row(api, project["id"])
        for field, value in PICKS_B.items():
            assert row[field] == value
        # ...and the line's birth selection is still A.
        assert out["hook_birth_picks"] == STAMP_A
        assert row["hook_birth_picks"] == STAMP_A

    def test_a_current_picks_generation_restamps(self, api, monkeypatch):
        from models import GenerateHookLineRequest
        project, _ = _hook_cta(api, "Stamp Restamps")
        _set_picks(api, project["id"], PICKS_A)
        _stub_hook_model(api, monkeypatch)
        _run(api.generate_hook_cta_hook(
            project["id"], GenerateHookLineRequest(), ANON))
        _set_picks(api, project["id"], PICKS_B)
        captured = _stub_hook_model(api, monkeypatch)
        out = _run(api.generate_hook_cta_hook(
            project["id"], GenerateHookLineRequest(), ANON))
        for field in ("hook_focus", "hook_shape", "hook_opening", "hook_moment"):
            assert captured[field] == PICKS_B[field]
        assert out["hook_birth_picks"] == STAMP_B

    def test_the_birth_flag_without_a_stamp_changes_nothing(self, api, monkeypatch):
        from models import GenerateHookLineRequest
        project, _ = _hook_cta(api, "Stamp Absent")
        _set_picks(api, project["id"], PICKS_B)
        captured = _stub_hook_model(api, monkeypatch)
        out = _run(api.generate_hook_cta_hook(
            project["id"],
            GenerateHookLineRequest(use_birth_selection=True), ANON))
        for field in ("hook_focus", "hook_shape", "hook_opening", "hook_moment"):
            assert captured[field] == PICKS_B[field]
        assert out["hook_birth_picks"] == STAMP_B


# ------------------------------------------------------------- the steering

class TestRewriteSteeringReadsTheStamp:
    def test_a_hook_cta_row_steers_from_its_stamp(self, api):
        from routers.studio import _hook_cta_steering
        row = {
            "surface": "hook_cta",
            **PICKS_B,
            "hook_birth_picks": STAMP_A,
        }
        steering = _hook_cta_steering(row)
        assert steering["hook_focus"] == PICKS_A["hook_focus"]
        assert steering["hook_shape"] == "statement"
        assert steering["opening_tools"] == {
            "belief": "on", "cost": "", "charges": "", "frame": "on",
        }

    def test_a_wizard_row_steers_from_its_stamp(self, api):
        from routers.studio import _hook_cta_steering
        row = {
            "surface": "wizard",
            "hook_shape": "command",
            "opening_tool_charges": "on",
            "hook_birth_picks": {
                "hook_focus": "", "hook_shape": "statement",
                "hook_opening": "", "hook_moment": "",
                "tools": {"belief": False, "cost": True,
                          "charges": True, "frame": False},
            },
        }
        steering = _hook_cta_steering(row)
        assert steering["hook_shape"] == "statement"
        assert steering["opening_tools"] == {
            "belief": "", "cost": "on", "charges": "on", "frame": "",
        }

    def test_a_row_without_a_stamp_steers_from_its_live_picks(self, api):
        from routers.studio import _hook_cta_steering
        row = {"surface": "hook_cta", **PICKS_B}
        steering = _hook_cta_steering(row)
        assert steering["hook_focus"] == PICKS_B["hook_focus"]
        assert steering["hook_shape"] == "statement"
        assert steering["opening_tools"]["cost"] == "on"


# ------------------------------------------------------------ the plan seat

FAKE_PLAN = {
    "hook_line": "Stop writing empty pages",
    "script": "Taskly gives you one short prompt and a reminder. It works offline.",
    "beat_timeline": [
        {"start": 0, "end": 3, "label": "hook", "text": "Stop writing empty pages"},
        {"start": 3, "end": 15, "label": "middle", "text": "The blank page loses its grip"},
    ],
    "visual_direction": "Close on hands, then a real desk with clean space for overlays.",
    "demo_brief": "Record yourself tapping the timer once, hands only.",
    "overlays": [{"start": 0, "end": 3, "text": "one prompt"}],
    "voice_direction": "Warm, unhurried",
    "sound_direction": "Lo-fi bed, rights-safe",
    "cta": "Try the 3-day free trial",
}


class TestPlanStamps:
    def test_a_plan_stamps_the_shape_and_tools_it_consumed(self, api, monkeypatch):
        import uuid

        from models import now_iso
        from models import CreateStudioProjectRequest, GeneratePlanRequest

        async def fake_generate_creative_plan(**kwargs):
            return dict(FAKE_PLAN)

        monkeypatch.setattr(api, "generate_creative_plan", fake_generate_creative_plan)
        profile = _profile(api, "Plan Stamp")
        template = _run(api.list_templates(
            q="Stop Doing This", user_id=ANON))["templates"][0]
        project = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
            brand_profile_id=profile["id"],
            template_id=template["id"],
            objective="demonstrate_feature",
        ), user_id=ANON))
        # The template requires the founder's photograph.
        face = Path(tempfile.mkdtemp(prefix="tiktok-birth-face-")) / "face.png"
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
        _run(api._execute(
            "UPDATE studio_projects SET assets = ? WHERE id = ?",
            (json.dumps([{
                "asset_id": asset_id, "kind": "character_reference",
                "label": "Founder face", "file_path": str(face),
            }]), project["id"])))
        _set_picks(api, project["id"], {
            "hook_shape": "command",
            "opening_tool_cost": "on",
            "opening_tool_charges": "on",
        })
        result = _run(api.generate_plan(
            project_id=project["id"], payload=GeneratePlanRequest(),
            user_id=ANON))
        stamp = result["hook_birth_picks"]
        # The row's stored pick says Command, but Cost-first
        # stands on, and since Dec 16 2026 the stamp records the
        # shape the plan resolved — Statement since Kasra's
        # Dec 22 2026 order (Question under the Dec 16 rule) —
        # never the stored pick the founder no longer makes.
        assert stamp["hook_shape"] == "statement"
        # Frame stands True beside the two picks set by hand: the
        # project was born with First-frame match on (Kasra's
        # order, Dec 12 2026), the plan consumed it, and the stamp
        # records the birth-default state like any hand-set one.
        assert stamp["tools"] == {
            "belief": False, "cost": True, "charges": True, "frame": True,
        }
        row = _row(api, project["id"])
        assert row["hook_birth_picks"]["hook_shape"] == "statement"
