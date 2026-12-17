"""
The Moment pick (Kasra's own idea, Nov 30 2026): HookSnap gains a
fourth direction pick beside Location — the exact situation a
potential user is in when they reach for the app ("When the app is
reached for", the profile's usage_moments). It is its OWN pick, not
part of Focus or any toggle: any moment combines freely with any
location, wardrobe and hook.

The claims under test:

  * The options are the selected app's own recorded usage_moments,
    in the profile's order — never hardcoded — capped at four
    standing picks (Kasra's 3–4 range rule), blanks and repeats
    dropped. A New options refresh rides the direction-options
    refresh with field "moment", but a moment is a complete
    situation line (the Focus lines' pattern), never a 25-character
    direction label.
  * The pick stores on the project (migration step 16,
    `hook_moment`) like hook_focus: the PATCH accepts a line the
    profile carries, stores an unresolvable one as cleared (the
    Nov 28 2026 autosave ruling — never a 400), an empty value
    clears, the serializers return it, and it never bumps the
    script version (picks are not content).
  * Resting behaviour (the left-default rule, named): the pick
    rests on its FIRST standing option. Nothing stored — or a
    stored line the profile no longer carries — resolves to the
    profile's first moment everywhere the pick is read for
    generation, exactly the Focus heal. A profile recording no
    moments offers no pick and steers nothing.
  * Steering, hook end: generate_hook_line's steering block names
    the picked moment as THIS generation's situation — an
    instruction, not the ambient usage_moments facts — and the
    coverage judgment is told the picked moment is coverage by
    definition, so a line built on it is never charged for it.
  * Steering, render end: the hook strategy's scene carries the
    resolved moment at hook generation, the submit rebinds it
    from the row's CURRENT pick (the wardrobe discipline — a
    re-pick after generation reaches the render), and the segment
    prompt states it as an exact requirement beside the exact
    place and the exact wardrobe, at every fit tier. Create
    prompts carry no moment statement.
  * THE PROOF (Kasra: "a pick that changes nothing in the output
    counts as not built"): with moment A picked, A's situation
    words stand in the hook draft prompt's steering block AND in
    the render prompt; with moment B picked instead, both carry
    B's words and not A's.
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
from fastapi import HTTPException

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

ANON = "anonymous"
HOOK = "I'm trying to clear my head before bed but my thoughts spin."
assert len(HOOK.split()) == 12  # exactly the 5-second budget (ADR 0238)
QUESTION_HOOK = "Why do my thoughts spin the moment I lie down at night?"
assert len(QUESTION_HOOK.split()) == 12

MOMENT_A = "Trying to sleep while thoughts race"
MOMENT_B = "On the train home after a long shift"
MOMENT_C = "At the desk, overwhelmed by the inbox"
MOMENT_D = "Waking up with a tight chest"
MOMENT_E = "After a hard conversation at home"

PROFILE = {
    "brand_name": "Vocolens",
    "app_category": "Wellness",
    "brand_description": "Speak your journal entry instead of writing it.",
    "core_features": ["Voice entries", "Emotion check-ins"],
    "primary_use_cases": ["Winding down after work"],
    "problems_solved": ["Thoughts race at night"],
    "desired_outcomes": ["Clearing the day's thoughts out loud"],
    "outcome_statements": [{
        "outcome": "Clearing the day's thoughts out loud",
        "from_feature": "Voice entries",
    }],
    "usage_moments": [MOMENT_A, MOMENT_B, MOMENT_C, MOMENT_D, MOMENT_E],
}


@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-moment-")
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


def _profile(api, name, moments):
    from models import ApproveAppProfileRequest, BrandProfileCreateRequest
    profile = _run(api.create_brand(payload=BrandProfileCreateRequest(
        brand_name=name, app_category="Wellness",
        brand_description="Speak your journal entry instead of writing it.",
        target_audience="people too tired to write at night",
        core_features=["Voice entries", "Emotion check-ins"],
        usage_moments=list(moments),
        outcome_statements=[{
            "outcome": "Clearing the day's thoughts out loud",
            "who_feels_it": "people too tired to write",
            "from_feature": "Voice entries",
            "how_it_helps": "Talking replaces writing the entry",
        }],
    ), user_id=ANON))
    _run(api.approve_app_profile(
        profile_id=profile["id"], payload=ApproveAppProfileRequest(), user_id=ANON))
    return profile


def _hook_cta(api, name, moments=(MOMENT_A, MOMENT_B)):
    from models import CreateHookCtaProjectRequest
    profile = _profile(api, name, moments)
    project = _run(api.create_hook_cta_project(payload=CreateHookCtaProjectRequest(
        brand_profile_id=profile["id"],
    ), user_id=ANON))
    return project, profile


def _patch_moment(api, project_id, moment):
    from models import UpdateStudioProjectRequest
    return _run(api.update_studio_project(
        project_id, UpdateStudioProjectRequest(hook_moment=moment), ANON))


def _hook_reply(**overrides):
    reply = {
        "hook_line": HOOK,
        "hook_action": "Jerks upright in her chair, both hands flying up as the thought lands.",
        "closing_action": "Leans in, eyebrows up, holding the look straight at the camera.",
        "location": "A quiet bedroom in the evening",
    }
    reply.update(overrides)
    return reply


def _stub_chat(monkeypatch, replies):
    import ai_service
    queue = list(replies)
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return queue.pop(0) if queue else {}

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    return calls


def _hook_project(**overrides):
    project = {
        "id": "hook-cta-1",
        "kind": "video",
        "surface": "hook_cta",
        "duration_seconds": 5,
        "camera_setup": "handheld",
        "location": "",
        "visual_direction": "",
    }
    project.update(overrides)
    return project


def _steering_block(prompt):
    start = prompt.index("\nFOUNDER'S STEERING")
    end = prompt.index("\nReturn ONLY")
    return prompt[start:end]


# ------------------------------------------------------- derivation

class TestMomentOptions:
    def test_the_options_are_the_profiles_own_moments_capped_at_three(self):
        """The pick's vocabulary is the profile's usage_moments in
        its own order — the first three standing (Kasra's universal
        three cap, Dec 11 2026); the rest wait for a refresh,
        exactly like the other picks' standing sets."""
        import ai_service
        assert ai_service.profile_moment_options(PROFILE) == [
            MOMENT_A, MOMENT_B, MOMENT_C]

    def test_blanks_repeats_and_ragged_spacing_never_stand(self):
        import ai_service
        profile = {"usage_moments": [
            "  Trying to sleep   while thoughts race ", "",
            MOMENT_B, MOMENT_B, "   ",
        ]}
        assert ai_service.profile_moment_options(profile) == [
            MOMENT_A, MOMENT_B]

    def test_a_profile_without_moments_offers_no_pick(self):
        import ai_service
        assert ai_service.profile_moment_options({}) == []
        assert ai_service.profile_moment_options({"usage_moments": []}) == []
        assert ai_service.profile_moment_options({"usage_moments": None}) == []

    def test_the_pick_resolves_like_the_other_picks(self):
        """The resolver (the Focus heal): a stored member wins; an
        unstored or stale pick reads as the first standing option —
        the resting state; no options, no pick."""
        import ai_service
        assert ai_service.hook_moment_pick(
            {"hook_moment": MOMENT_B}, PROFILE) == MOMENT_B
        assert ai_service.hook_moment_pick({}, PROFILE) == MOMENT_A
        assert ai_service.hook_moment_pick(
            {"hook_moment": "A moment the profile dropped"}, PROFILE) == MOMENT_A
        assert ai_service.hook_moment_pick(
            {"hook_moment": MOMENT_A}, {}) == ""


# ---------------------------------------------------------- storage

class TestMomentStorage:
    def test_the_migration_step_is_sixteen(self):
        """The column arrives by the repo's migration-step pattern:
        step 16, after the hook alternates' step 15. (It is no
        longer the LAST step: the Location pick's step 17 landed
        after it, Nov 30 2026 — the step's own number and name
        are what this pin holds.)"""
        import schema
        steps = {version: name for version, name, _fn in schema.MIGRATION_STEPS}
        assert steps[16] == "project hook moment"

    def test_a_member_moment_saves_and_reads_back(self, api):
        project, _profile = _hook_cta(api, "Moment Stores")
        out = _patch_moment(api, project["id"], MOMENT_B)
        assert out["hook_moment"] == MOMENT_B
        fresh = _run(api.get_studio_project(project["id"], ANON))
        assert fresh["hook_moment"] == MOMENT_B

    def test_an_unresolvable_moment_stores_as_cleared_never_a_400(self, api):
        """The Nov 28 2026 autosave ruling, the hook_focus shape:
        a line the profile does not carry is a stale pick, not an
        error — it stores as cleared so no autosave can fail on it,
        and an ungrounded line never steers."""
        project, _profile = _hook_cta(api, "Moment Stale")
        out = _patch_moment(api, project["id"], "A moment from another app")
        assert out["hook_moment"] == ""

    def test_an_empty_pick_clears_a_stored_one(self, api):
        project, _profile = _hook_cta(api, "Moment Clears")
        _patch_moment(api, project["id"], MOMENT_B)
        out = _patch_moment(api, project["id"], "")
        assert out["hook_moment"] == ""

    def test_a_fresh_project_reads_with_no_moment_stored(self, api):
        """Storage rests empty; the first-option rest is a
        generation-time resolution, not a stored value — the read
        reports what is stored, like hook_focus."""
        project, _profile = _hook_cta(api, "Moment Fresh")
        assert project["hook_moment"] == ""

    def test_the_pick_never_bumps_the_script_version(self, api):
        """Picks are not content (the hook_focus pattern): saving
        one moves no words, so the version the strategy staleness
        reads stays where it was."""
        project, _profile = _hook_cta(api, "Moment No Version")
        out = _patch_moment(api, project["id"], MOMENT_B)
        assert out["script_version"] == project["script_version"]


# ------------------------------------------------- steering: the hook

class TestMomentSteersTheHook:
    # The stub line stands in Statement form: since Dec 16 2026
    # the shape is the app's resolution, and none of this
    # profile's moments is a self-ask, no tool stands and the
    # energy is unset — so the resolution is Statement and a
    # question stub would be charged by the draft loop before
    # the prompt this class reads was ever captured. The Moment
    # is this class's subject, not the form.
    def test_moment_b_is_named_as_the_situation_in_the_draft_prompt(
            self, monkeypatch):
        """THE PROOF, hook end: with B picked, the draft prompt's
        steering block names B as this generation's situation —
        the instruction, not the ambient facts (both moments ride
        the facts JSON; only the picked one is named in the
        block)."""
        import ai_service
        calls = _stub_chat(monkeypatch, [_hook_reply(hook_line=HOOK)])
        _run(ai_service.generate_hook_line(
            _hook_project(hook_moment=MOMENT_B), PROFILE))
        block = _steering_block(calls[0]["prompt"])
        assert "MOMENT:" in block
        assert MOMENT_B in block
        assert MOMENT_A not in block

    def test_moment_a_instead_changes_the_draft_prompt(self, monkeypatch):
        """THE PROOF, the other direction: picking A instead puts
        A's situation in the block and takes B's out — the pick
        changes the output."""
        import ai_service
        calls = _stub_chat(monkeypatch, [_hook_reply(hook_line=HOOK)])
        _run(ai_service.generate_hook_line(
            _hook_project(hook_moment=MOMENT_A), PROFILE))
        block = _steering_block(calls[0]["prompt"])
        assert MOMENT_A in block
        assert MOMENT_B not in block

    def test_an_unstored_pick_rests_on_the_first_moment(self, monkeypatch):
        """The resting behaviour, named: a fresh project (nothing
        stored) generates on the profile's first moment — the
        left-default rule, the Focus heal's shape."""
        import ai_service
        calls = _stub_chat(monkeypatch, [_hook_reply(hook_line=HOOK)])
        _run(ai_service.generate_hook_line(_hook_project(), PROFILE))
        block = _steering_block(calls[0]["prompt"])
        assert MOMENT_A in block

    def test_a_stale_pick_heals_to_the_first_moment(self, monkeypatch):
        import ai_service
        calls = _stub_chat(monkeypatch, [_hook_reply(hook_line=HOOK)])
        _run(ai_service.generate_hook_line(
            _hook_project(hook_moment="A moment the profile dropped"),
            PROFILE))
        block = _steering_block(calls[0]["prompt"])
        assert MOMENT_A in block
        assert "A moment the profile dropped" not in block

    def test_a_profile_without_moments_steers_no_moment(self, monkeypatch):
        import ai_service
        profile = {k: v for k, v in PROFILE.items() if k != "usage_moments"}
        calls = _stub_chat(monkeypatch, [_hook_reply(hook_line=HOOK)])
        _run(ai_service.generate_hook_line(_hook_project(), profile))
        # The steering line's own wording (the doctrine's "OPEN ON
        # THE MOMENT" is a different, older sentence and stands).
        assert "- MOMENT: the founder picked" not in calls[0]["prompt"]


# -------------------------------------------------------- coverage

class TestMomentIsCoverageByDefinition:
    def _facts(self):
        return {
            "app_name": "Vocolens",
            "category": "Wellness",
            "description": "Speak your journal entry instead of writing it.",
            "features": ["Voice entries"],
            "use_cases": ["Winding down after work"],
            "problems": ["Thoughts race at night"],
            "desired_outcomes": ["Clearing the day's thoughts out loud"],
            "outcome_statements": [{
                "outcome": "Clearing the day's thoughts out loud",
                "from_feature": "Voice entries",
            }],
            "usage_moments": [MOMENT_A, MOMENT_B],
            "must_not_show": [],
        }

    def test_the_coverage_block_names_the_picked_moment(self):
        """The writer is told: a line built on the picked moment
        is inside the coverage by definition — the moment is one
        of the app's own recorded moments."""
        import ai_service
        block = ai_service._hook_coverage_block(
            self._facts(), picked_moment=MOMENT_B)
        assert MOMENT_B in block
        assert "by definition" in block

    def test_the_judge_is_told_the_picked_moment_cannot_be_charged(
            self, monkeypatch):
        """The judgment's prompt carries the same sentence, so a
        line living in the picked moment is never judged
        off-coverage for living in it."""
        import ai_service
        calls = _stub_chat(monkeypatch, [
            {"verdicts": [{"on_coverage": True, "reason": ""}]}])
        verdicts = _run(ai_service._judge_hook_coverage(
            ["Tight chest on the train, I'm racing for my words."],
            self._facts(), picked_moment=MOMENT_B))
        assert verdicts == [(True, "")]
        prompt = calls[0]["prompt"]
        assert MOMENT_B in prompt
        assert "by definition" in prompt


# ------------------------------------------------- steering: the render

def _hook_strategy(moment=None):
    scene = {
        "location": "A tidy desk with a notebook",
        "camera_angle": "", "framing": "", "lighting": "",
        "visual_style": "", "character_positioning": "",
        "wardrobe": "Soft sage crewneck",
        "props": "", "color_palette": "",
    }
    if moment is not None:
        scene["moment"] = moment
    return {
        "hook_concept": "I'm trying to journal tonight and I keep stalling.",
        "hook_promise": "",
        "strategy_summary": "",
        "audience_problem": "",
        "segments": [
            {
                "index": 0, "role": "hook", "seconds": 4,
                "goal": "Open on the goal",
                "script": "I'm trying to name this tight feeling before it slips away.",
                "action": "Hand already moving, pen scratching across the notebook page.",
            },
            {
                "index": 1, "role": "middle", "seconds": 1,
                "goal": "Hold the moment for the demo",
                "script": "",
                "action": "Looks up from the page, pen still in hand.",
            },
        ],
        "scene": scene,
        "camera_setup": "handheld",
        "camera_beat": {"direction": "left", "gesture": "a small relieved smile"},
    }


def _hook_prompt(budget=6800, strategy=None, silent=False):
    import generation_planning as gp
    plan = {
        "surface": "hook_cta",
        "hook_seconds": 4,
        "location": "A tidy desk with a notebook",
        "duration_seconds": 5,
        "camera_setup": "handheld",
    }
    return gp.build_segment_prompt(
        strategy=strategy or _hook_strategy(MOMENT_B),
        profile={"brand_name": "Vocolens"}, template={}, duration=5,
        plan=plan, prompt_budget=budget, silent=silent)


class TestMomentInTheRenderPrompt:
    def test_the_full_tier_states_the_moment_as_an_exact_requirement(self):
        """THE PROOF, render end (unit seat): the picked moment
        stands in the prompt as its own requirement — the exact
        situation, lived now, beside the place and the wardrobe."""
        prompt = _hook_prompt(6800)
        assert "THE MOMENT IS EXACT" in prompt
        assert MOMENT_B in prompt

    def test_the_other_moment_changes_the_render_prompt(self):
        """THE PROOF, the other direction at the same seat: scene
        moment A renders A's statement and not B's."""
        prompt = _hook_prompt(6800, strategy=_hook_strategy(MOMENT_A))
        assert MOMENT_A in prompt
        assert MOMENT_B not in prompt

    def test_the_condensed_tier_carries_the_condensed_statement(self):
        prompt = _hook_prompt(4090)
        assert "The moment is exact" in prompt
        assert MOMENT_B in prompt
        assert "THE MOMENT IS EXACT" not in prompt

    def test_the_statement_survives_the_silent_variant(self):
        full = _hook_prompt(6800, silent=True)
        assert "THE MOMENT IS EXACT" in full and MOMENT_B in full
        tight = _hook_prompt(4090, silent=True)
        assert "The moment is exact" in tight and MOMENT_B in tight

    def test_a_saturated_hook_prompt_fits_and_keeps_the_statement(
            self, monkeypatch):
        """At the ceiling the fit holds and the moment statement
        stands whole — the fit floor counts it (and the head-trim
        suite pins the floor's composition)."""
        import generation_planning as gp
        monkeypatch.setattr(
            gp, "pick_hook_opening_angle", lambda: "straight-on")
        strategy = _hook_strategy(MOMENT_B)
        strategy["strategy_summary"] = (
            "A tired founder at the desk at night, racing her own "
            "thoughts onto the page before they scatter, again and "
            "again, while the room stays quiet around her.")
        strategy["audience_problem"] = (
            "Thoughts race at night and nothing holds them.")
        strategy["scene"]["props"] = "A notebook and a pen on the desk"
        prompt = _hook_prompt(4090, strategy=strategy)
        assert len(prompt) <= 4090
        assert "The moment is exact" in prompt
        assert MOMENT_B in prompt

    def test_no_scene_moment_no_statement(self):
        prompt = _hook_prompt(6800, strategy=_hook_strategy())
        assert "THE MOMENT IS EXACT" not in prompt
        assert "The moment is exact" not in prompt

    def test_a_create_prompt_carries_no_moment_statement(self):
        """The statement is the hook surface's alone: a Create
        build with the same scene — moment included — states no
        moment requirement."""
        import generation_planning as gp
        plan = {"hook_seconds": 4, "location": "A tidy desk with a notebook",
                "duration_seconds": 5, "camera_setup": "handheld"}
        prompt = gp.build_segment_prompt(
            strategy=_hook_strategy(MOMENT_B),
            profile={"brand_name": "Vocolens"}, template={}, duration=5,
            plan=plan, prompt_budget=6800)
        assert "THE MOMENT IS EXACT" not in prompt
        assert "The moment is exact" not in prompt

    def test_the_strategy_schema_carries_a_scene_moment(self):
        """The scene's moment survives strategy normalization —
        the submit reads the strategy through it, so a field the
        schema drops would never reach the prompt (the wardrobe
        precedent, test_generation.py)."""
        import ai_service
        assert "moment" in ai_service.STRATEGY_SCENE_FIELDS
        out = ai_service.normalize_strategy({
            "scene": {"location": "Kitchen table", "moment": MOMENT_B},
        })
        assert out["scene"]["moment"] == MOMENT_B


# ------------------------------------------- end to end: pick to render

def _attach_face(api, project):
    from models import now_iso
    face = Path(tempfile.mkdtemp(prefix="tiktok-moment-face-")) / "face.png"
    face.write_bytes(bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
        "0000000d49444154789c626001000000ffff0300000600055d3866680000000049454e44ae426082"))
    asset_id = str(uuid.uuid4())
    now = now_iso()
    _run(api._execute(
        "INSERT INTO assets (id, brand_profile_id, kind, name, file_path, label,"
        " created_at, updated_at, user_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (asset_id, project["brand_profile_id"], "character_reference",
         "Founder face", str(face), "Founder face", now, now, ANON)))
    assets = [{"asset_id": asset_id, "kind": "character_reference",
               "label": "Founder face", "file_path": str(face)}]
    _run(api._execute(
        "UPDATE studio_projects SET assets = ? WHERE id = ?",
        (json.dumps(assets), project["id"])))
    return assets


def _mock_submit(api, monkeypatch):
    calls = []

    async def fake_generate_video(**kwargs):
        calls.append(kwargs)
        return {"id": f"job-{len(calls)}", "status": "queued",
                "usage": {"cost": 0.05}}

    monkeypatch.setattr(api, "generate_video", fake_generate_video)
    return calls


def _silence_poster(api, monkeypatch):
    async def no_poster(background_tasks, generation_id, user_id):
        return None

    monkeypatch.setattr(api, "_schedule_poster", no_poster)


def _write_hook(api, project_id, monkeypatch):
    from models import GenerateHookLineRequest

    async def fake_hook_line(project, profile):
        return _hook_reply()

    monkeypatch.setattr(api.ai_service, "generate_hook_line", fake_hook_line)
    return _run(api.generate_hook_cta_hook(
        project_id, GenerateHookLineRequest(), ANON))


def _stored_scene(api, project_id):
    row = _run(api._fetch_one(
        "SELECT strategy FROM studio_projects WHERE id = ?", (project_id,)))
    strategy = row["strategy"]
    if isinstance(strategy, str):
        strategy = json.loads(strategy)
    return strategy["scene"]


class TestMomentEndToEnd:
    def test_the_picked_moment_rides_the_strategy_into_the_render(
            self, api, monkeypatch):
        """THE PROOF, whole chain: pick B → the hook generation
        freezes B into the strategy's scene → the render prompt
        handed to the video model states B's situation."""
        from models import GenerateHookRequest
        project, _profile = _hook_cta(api, "Moment Chain B")
        _patch_moment(api, project["id"], MOMENT_B)
        _write_hook(api, project["id"], monkeypatch)
        assert _stored_scene(api, project["id"])["moment"] == MOMENT_B
        _attach_face(api, project)
        calls = _mock_submit(api, monkeypatch)
        _silence_poster(api, monkeypatch)
        _run(api.generate_hook_cta(
            project["id"], GenerateHookRequest(), ANON))
        prompt = calls[0]["prompt"]
        # The submit builds at the provider's 4,090 ceiling, so
        # the statement stands in its condensed form here; the
        # full form is pinned at the builder's own seat above.
        assert "The moment is exact" in prompt
        assert MOMENT_B in prompt
        assert MOMENT_A not in prompt

    def test_a_repick_after_generation_reaches_the_render(
            self, api, monkeypatch):
        """The wardrobe discipline: the submit rebinds the scene's
        moment from the row's CURRENT pick, so changing the pick
        after the hook was written changes the render — the frozen
        strategy does not win."""
        from models import GenerateHookRequest
        project, _profile = _hook_cta(api, "Moment Repick")
        _patch_moment(api, project["id"], MOMENT_B)
        _write_hook(api, project["id"], monkeypatch)
        assert _stored_scene(api, project["id"])["moment"] == MOMENT_B
        _patch_moment(api, project["id"], MOMENT_A)
        _attach_face(api, project)
        calls = _mock_submit(api, monkeypatch)
        _silence_poster(api, monkeypatch)
        _run(api.generate_hook_cta(
            project["id"], GenerateHookRequest(), ANON))
        prompt = calls[0]["prompt"]
        assert MOMENT_A in prompt
        assert MOMENT_B not in prompt

    def test_an_unpicked_project_renders_on_the_first_moment(
            self, api, monkeypatch):
        """The resting state end to end: nothing stored, the hook
        generation still freezes the first standing moment into
        the scene and the render states it."""
        from models import GenerateHookRequest
        project, _profile = _hook_cta(api, "Moment Resting")
        _write_hook(api, project["id"], monkeypatch)
        assert _stored_scene(api, project["id"])["moment"] == MOMENT_A
        _attach_face(api, project)
        calls = _mock_submit(api, monkeypatch)
        _silence_poster(api, monkeypatch)
        _run(api.generate_hook_cta(
            project["id"], GenerateHookRequest(), ANON))
        assert MOMENT_A in calls[0]["prompt"]


# ---------------------------------------------------------- refresh

FRESH_MOMENTS = [
    "Lying awake replaying one hard conversation",
    "On the bus, dreading the day ahead",
    "In the shower, mind already racing",
]


class TestMomentRefresh:
    def test_the_refresh_writes_complete_situations_not_labels(
            self, monkeypatch):
        """The moment field joins the direction refresh with its
        own length rule: complete situation lines (the Focus
        pattern) — the 25-character direction-label rule is NOT
        in its prompt, and the complete-situation rule is."""
        import ai_service
        calls = _stub_chat(monkeypatch, [{"options": FRESH_MOMENTS}])
        out = _run(ai_service.refresh_direction_options(
            PROFILE, "moment", [MOMENT_A, MOMENT_B]))
        assert out == FRESH_MOMENTS
        prompt = calls[0]["prompt"]
        assert "at most 25 characters" not in prompt
        assert "complete situation" in prompt

    def test_the_refresh_endpoint_accepts_the_moment_field(
            self, api, monkeypatch):
        """Through the endpoint the other picks refresh through:
        field "moment" returns three fresh lines for the profile."""
        from models import RefreshDirectionOptionsRequest
        profile = _profile(api, "Moment Refresh", [MOMENT_A, MOMENT_B])
        _stub_chat(monkeypatch, [{"options": FRESH_MOMENTS}])
        out = _run(api.refresh_profile_direction_options(
            profile["id"],
            RefreshDirectionOptionsRequest(field="moment", avoid=[MOMENT_A]),
            ANON))
        assert out["field"] == "moment"
        assert out["options"] == FRESH_MOMENTS

    def test_an_unknown_field_still_raises(self, monkeypatch):
        import ai_service
        with pytest.raises(RuntimeError):
            _run(ai_service.refresh_direction_options(PROFILE, "nonsense"))


# ------------------------------------- the refreshed pick sticks

MASKING = "Right after a long day of masking"
BED = "In bed at night, naming what I felt today"


class TestRefreshedMomentSticks:
    """Kasra's bug report (Nov 30 2026): anything selected on the
    Moment toggle undid itself and went back to the original
    selection — he picked a bed-at-night moment and it jumped
    back to "Right after a long day of masking", the first
    standing moment.

    The chain, traced: the refresh's fresh moments lived only in
    the page's state and never became the profile's recorded
    usage moments, so the studio PATCH's membership proof (the
    hook_focus rule) stored every refreshed pick as cleared, and
    the resolver — and the page, reading the same heal — fell
    back to the first standing moment. A standing pick was never
    broken; a refreshed one could never stick.

    The fix follows the Focus refresh's own shape (ADR 0288): a
    moment refresh now writes its fresh set onto the profile as
    the recorded usage moments — the standing set the endpoint
    returns, with the founder's current pick holding the last
    seat when the fresh set does not carry it (the direction
    takeover's rule) and the previously recorded moments kept
    below the standing three as facts. Membership, the resolver
    heal and the resting behaviour are untouched: what changed
    is that an offered moment is a recorded one.
    """

    def _refresh(self, api, profile_id, current_pick, avoid=None):
        from models import RefreshDirectionOptionsRequest
        return _run(api.refresh_profile_direction_options(
            profile_id,
            RefreshDirectionOptionsRequest(
                field="moment", avoid=avoid or [], current_pick=current_pick),
            ANON))

    def test_a_refreshed_moment_pick_saves_resolves_and_reads_back(
            self, api, monkeypatch):
        import ai_service
        project, profile = _hook_cta(
            api, "Refreshed Pick Sticks",
            moments=(MOMENT_A, MOMENT_B, MOMENT_C, MOMENT_D, MOMENT_E))
        _stub_chat(monkeypatch, [{"options": FRESH_MOMENTS}])
        out = self._refresh(api, profile["id"], MOMENT_B, avoid=[MOMENT_A])
        # The standing set: the fresh options in their order,
        # the founder's current pick holding the last seat —
        # three seats under the universal three cap (Dec 11 2026).
        standing = [FRESH_MOMENTS[0], FRESH_MOMENTS[1], MOMENT_B]
        assert out["options"] == standing
        # A fresh read of the profile — the page reload's shape —
        # offers the same standing set.
        reread = _run(api.get_app_profile(profile["id"], ANON))
        assert ai_service.profile_moment_options(reread) == standing
        # Picking a refreshed moment now stores it, the save's own
        # answer reads it back, and generation resolves to it.
        saved = _patch_moment(api, project["id"], FRESH_MOMENTS[1])
        assert saved["hook_moment"] == FRESH_MOMENTS[1]
        assert ai_service.hook_moment_pick(saved, reread) == FRESH_MOMENTS[1]

    def test_kasras_sequence_a_picked_refreshed_moment_never_reverts(
            self, api, monkeypatch):
        """His exact sequence: the standing pick is the masking
        moment; a refresh brings a bed-at-night moment; he picks
        the bed moment; the pick must stay the bed moment —
        stored, resolved and read back — never the masking one."""
        import ai_service
        project, profile = _hook_cta(
            api, "Kasra Sequence", moments=(MASKING, MOMENT_C, MOMENT_D))
        fresh = [BED, FRESH_MOMENTS[1], FRESH_MOMENTS[2]]
        _stub_chat(monkeypatch, [{"options": fresh}])
        self._refresh(api, profile["id"], MASKING, avoid=[MASKING])
        saved = _patch_moment(api, project["id"], BED)
        assert saved["hook_moment"] == BED
        reread = _run(api.get_app_profile(profile["id"], ANON))
        assert ai_service.hook_moment_pick(saved, reread) == BED

    def test_an_unpicked_project_rests_on_the_first_moment_after_a_refresh(
            self, api, monkeypatch):
        """The resting discipline survives the write: a project
        with nothing stored resolves to the first standing
        moment of the refreshed set, exactly as the page shows."""
        import ai_service
        _project, profile = _hook_cta(
            api, "Resting After Refresh", moments=(MOMENT_A, MOMENT_B))
        _stub_chat(monkeypatch, [{"options": FRESH_MOMENTS}])
        self._refresh(api, profile["id"], MOMENT_A, avoid=[MOMENT_A])
        reread = _run(api.get_app_profile(profile["id"], ANON))
        assert ai_service.hook_moment_pick({}, reread) == FRESH_MOMENTS[0]

    def test_recorded_moments_below_the_standing_three_survive_as_facts(
            self, api, monkeypatch):
        """The write replaces the standing set, not the record:
        moments the refresh displaced stay on the profile below
        the standing three, where generation still reads them as
        facts — they simply no longer stand as picks."""
        project, profile = _hook_cta(
            api, "Record Survives", moments=(MOMENT_A, MOMENT_B, MOMENT_C, MOMENT_D, MOMENT_E))
        _stub_chat(monkeypatch, [{"options": FRESH_MOMENTS}])
        self._refresh(api, profile["id"], MOMENT_B, avoid=[MOMENT_A])
        reread = _run(api.get_app_profile(profile["id"], ANON))
        recorded = reread["usage_moments"]
        for moment in (MOMENT_A, MOMENT_C, MOMENT_D, MOMENT_E):
            assert moment in recorded


# --------------------------------------- moment length (60 cap)

# Kasra's own example of the fault (Nov 30 2026): a generated
# moment running a full paragraph, 137 characters.
LONG_MOMENT = (
    "I finally have a quiet moment alone at home and I want to "
    "talk out loud about how today really felt now that I don't "
    "have to hold it in"
)
assert len(LONG_MOMENT) > 60
LONG_MOMENTS = [
    LONG_MOMENT,
    "When the whole house is finally asleep and the day keeps replaying itself in my head for an hour",
    "After everyone else has gone home and the office is empty and quiet for the first time today",
    "On the long drive back from my parents' place with the radio off and my thoughts getting louder",
]
assert all(len(m) > 60 for m in LONG_MOMENTS)


class TestMomentLength:
    """Generated moments are short and punchy (Kasra's order,
    Nov 30 2026): one short situation line, one breath, at most
    60 characters — the shape of "Trying to sleep while thoughts
    race" (35). The brief carries the cap, and the endpoint drops
    an over-cap reply deterministically, the way it drops every
    other field's rule-breakers — dropped, never clipped: a
    clipped moment is a fragment, not a shorter moment."""

    def test_the_moment_brief_carries_the_sixty_character_cap(
            self, monkeypatch):
        import ai_service
        calls = _stub_chat(monkeypatch, [{"options": FRESH_MOMENTS}])
        _run(ai_service.refresh_direction_options(PROFILE, "moment", []))
        assert "at most 60 characters" in calls[0]["prompt"]

    def test_over_cap_moments_never_reach_the_offered_set(
            self, api, monkeypatch):
        from models import RefreshDirectionOptionsRequest
        profile = _profile(api, "Moment Length", [MOMENT_A, MOMENT_B])
        reply = [FRESH_MOMENTS[0], LONG_MOMENT, FRESH_MOMENTS[1], LONG_MOMENTS[1]]
        _stub_chat(monkeypatch, [{"options": reply}])
        out = _run(api.refresh_profile_direction_options(
            profile["id"],
            RefreshDirectionOptionsRequest(field="moment", avoid=[MOMENT_A]),
            ANON))
        assert out["options"] == [FRESH_MOMENTS[0], FRESH_MOMENTS[1]]

    def test_an_all_over_cap_reply_retries_once_with_them_avoided(
            self, api, monkeypatch):
        from models import RefreshDirectionOptionsRequest
        profile = _profile(api, "Moment Length Retry", [MOMENT_A, MOMENT_B])
        calls = _stub_chat(monkeypatch, [
            {"options": LONG_MOMENTS},
            {"options": FRESH_MOMENTS},
        ])
        out = _run(api.refresh_profile_direction_options(
            profile["id"],
            RefreshDirectionOptionsRequest(field="moment", avoid=[MOMENT_A]),
            ANON))
        assert out["options"] == FRESH_MOMENTS
        assert len(calls) == 2

    def test_over_cap_replies_fail_loudly_like_every_field(
            self, api, monkeypatch):
        from models import RefreshDirectionOptionsRequest
        profile = _profile(api, "Moment Length Fail", [MOMENT_A, MOMENT_B])
        _stub_chat(monkeypatch, [
            {"options": LONG_MOMENTS},
            {"options": LONG_MOMENTS},
        ])
        with pytest.raises(HTTPException) as exc:
            _run(api.refresh_profile_direction_options(
                profile["id"],
                RefreshDirectionOptionsRequest(field="moment", avoid=[MOMENT_A]),
                ANON))
        assert exc.value.status_code == 502
