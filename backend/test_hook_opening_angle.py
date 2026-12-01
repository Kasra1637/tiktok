"""
HookSnap's opening angle, accurate background and camera distance
(Kasra's orders, Nov 29 2026, from a live render whose first frame
was locked straight-on, whose background was a blank wall, and
which framed as a tight head-and-shoulders close-up).

The claims under test:

  * Every HookSnap generation opens on ONE angle chosen at random
    for that generation alone — three-quarter left, three-quarter
    right, chin turned with eyes back to camera, head tilted as if
    she just looked up, or straight-on as one option of five, never
    the locked default. Two consecutive generations choose
    independently; the choice is never derived from the project.
  * The assembled HookSnap prompt never contradicts itself: a
    prompt that opens three-quarter carries no "No 3/4 angle /
    no off-centre" instruction. Create's prompts are byte-for-byte
    what they were — the shared HANDHELD_SELFIE_FRAMING, straight-on
    lock and all — and the Create path never rolls the angle.
  * The HookSnap prompt states the EXACT selected location as the
    visible setting: that place's own name in the scenery wording,
    rendered as its own real setting with its real features and
    furnishings — never a generic backdrop, a blank wall, or a
    different place. When the plan copy reaches the submit with no
    place (the row's pair emptied it), the strategy's own scene
    place — built by the hook generation from that same place —
    still supplies it, so a hook prompt is never assembled placeless
    while a place stands in the render's own record.
  * The HookSnap framing holds the camera a bit further back: arm
    fully extended, about a metre and a half, waist up with the
    place visible around her — and names the tight head-and-
    shoulders close-up (face filling the frame) as a failed
    framing. Create's distance wording is untouched.
  * The fully assembled HookSnap prompt fits HeyGen's 4,090
    ceiling for every angle, saturated strategy included.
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

import generation_planning as gp

ANON = "anonymous"
PLACE = "A tidy desk with a notebook"

HOOK_STRATEGY = {
    "hook_concept": "I'm trying to journal tonight and I keep stalling.",
    "hook_promise": "",
    "strategy_summary": "",
    "audience_problem": "",
    "segments": [
        {
            "index": 0, "role": "hook", "seconds": 4,
            "goal": "Open on the goal",
            "script": "I'm trying to journal tonight and I keep stalling.",
            "action": "Hand already moving, pen scratching across the notebook page.",
        },
        {
            "index": 1, "role": "middle", "seconds": 1,
            "goal": "Hold the moment for the demo",
            "script": "",
            "action": "Looks up from the page, pen still in hand.",
        },
    ],
    "scene": {
        "location": PLACE,
        "camera_angle": "", "framing": "", "lighting": "",
        "visual_style": "", "character_positioning": "",
        "wardrobe": "Comfortable cream knit top",
        "props": "", "color_palette": "",
    },
    "camera_setup": "handheld",
    "camera_beat": {"direction": "left", "gesture": "a small relieved smile"},
}

SATURATED_HOOK_STRATEGY = {
    "hook_concept": (
        "I'm trying to clear my head before bed but the thoughts keep "
        "racing and I keep losing the thread of everything that happened "
        "today, again."),
    "hook_promise": "A calmer head before sleep tonight",
    "hook_action": (
        "She jerks upright in her chair, both hands flying up as the "
        "thought lands, then grabs the notebook and starts writing "
        "fast, pen scratching across the page while she shakes her "
        "head at how loud her own head is tonight, again and again, "
        "underlining the same word twice before she catches herself."),
    "hook_dialogue": "Delivered fast and tired, half laughing at herself.",
    "strategy_summary": (
        "A tired founder at the desk at night, racing her own thoughts "
        "onto the page before they scatter."),
    "audience_problem": "Thoughts race at night and nothing holds them.",
    "segments": [
        {
            "index": 0, "role": "hook", "seconds": 4,
            "goal": "Open on the goal: name the racing head before bed",
            "script": "I'm trying to journal tonight and I keep stalling.",
            "action": (
                "Hand already moving, pen scratching across the notebook "
                "page, shoulders up around her ears with the effort of "
                "holding the thought still."),
        },
        {
            "index": 1, "role": "middle", "seconds": 1,
            "goal": "Hold the moment for the demo",
            "script": "",
            "action": "Looks up from the page, pen still in hand, and breathes out.",
        },
    ],
    "scene": {
        "location": PLACE,
        "camera_angle": "", "framing": "", "lighting": "",
        "visual_style": "",
        "character_positioning": (
            "Waist-up, hands and body in frame; the opening is the "
            "physical action, never face-only."),
        "wardrobe": "Comfortable cream knit top",
        "props": "A notebook and a pen on the desk",
        "color_palette": "",
    },
    "camera_setup": "handheld",
    "camera_beat": {"direction": "left", "gesture": "a small relieved smile"},
}

# The distinctive wording each angle lands in the prompt.
ANGLE_MARKERS = {
    "three-quarter left": "three-quarter to her left",
    "three-quarter right": "three-quarter to her right",
    "chin turned, eyes back": "chin turned to one side, eyes looking back into the lens",
    "just looked up": "only just looked up at the camera",
    "straight-on": "she opens facing the lens straight-on",
}


def _hook_prompt(budget=6800, strategy=None, **plan_extra):
    plan = {
        "surface": "hook_cta",
        "hook_seconds": 4,
        "location": PLACE,
        "duration_seconds": 5,
        "camera_setup": "handheld",
    }
    plan.update(plan_extra)
    return gp.build_segment_prompt(
        strategy=strategy or HOOK_STRATEGY,
        profile={"brand_name": "Vocolens"}, template={}, duration=5,
        plan=plan, prompt_budget=budget)


def _create_prompt(budget=6800):
    plan = {"hook_seconds": 4, "location": PLACE, "duration_seconds": 5,
            "camera_setup": "handheld"}
    return gp.build_segment_prompt(
        strategy=HOOK_STRATEGY, profile={"brand_name": "Vocolens"},
        template={}, duration=5, plan=plan, prompt_budget=budget)


def _stub_angle(monkeypatch, angle):
    monkeypatch.setattr(gp, "pick_hook_opening_angle", lambda: angle)


# ------------------------------------------------------------- the roll

class TestTheOpeningAngleRoll:
    def test_the_five_angles_are_the_whole_set(self):
        """Exactly Kasra's five natural starts, straight-on one of
        five — never a sixth, never a default weighted apart."""
        assert gp.HOOK_OPENING_ANGLES == (
            "three-quarter left",
            "three-quarter right",
            "chin turned, eyes back",
            "just looked up",
            "straight-on",
        )

    def test_the_pick_is_a_random_choice_over_the_five(self, monkeypatch):
        """The choice is a true per-generation random roll over the
        set (stubbed here, never a statistical test): the chooser
        hands random.choice the five and returns what it returns."""
        seen = {}

        def fake_choice(options):
            seen["options"] = options
            return options[-1]

        monkeypatch.setattr(gp.random, "choice", fake_choice)
        assert gp.pick_hook_opening_angle() == "straight-on"
        assert tuple(seen["options"]) == gp.HOOK_OPENING_ANGLES

    @pytest.mark.parametrize("angle", list(ANGLE_MARKERS))
    def test_each_angle_can_be_selected(self, monkeypatch, angle):
        """Every one of the five angles can be the one a generation
        opens on, and the prompt carries that angle's own wording —
        once, as the framing's opening beat."""
        _stub_angle(monkeypatch, angle)
        prompt = _hook_prompt()
        assert ANGLE_MARKERS[angle] in prompt
        assert prompt.count("HANDHELD SELFIE") == 1

    def test_two_consecutive_generations_choose_independently(
            self, monkeypatch):
        """The choice is per generation, not per project: the same
        plan and strategy, built twice, open on the two angles the
        roll gives them, in order — neither build inherits the
        other's angle."""
        rolls = iter(["three-quarter right", "straight-on"])
        monkeypatch.setattr(
            gp, "pick_hook_opening_angle", lambda: next(rolls))
        first = _hook_prompt()
        second = _hook_prompt()
        assert ANGLE_MARKERS["three-quarter right"] in first
        assert ANGLE_MARKERS["straight-on"] not in first
        assert ANGLE_MARKERS["straight-on"] in second
        assert ANGLE_MARKERS["three-quarter right"] not in second


# ------------------------------------------------------ no contradiction

class TestNoPromptContradiction:
    @pytest.mark.parametrize("angle", ["three-quarter left", "three-quarter right"])
    def test_a_three_quarter_opening_carries_no_no_three_quarter_rule(
            self, monkeypatch, angle):
        """A HookSnap prompt that opens three-quarter is never also
        told "No 3/4 angle, no off-centre framing" — the render is
        told one framing, not two, in both budget forms."""
        _stub_angle(monkeypatch, angle)
        for budget in (6800, 4090):
            prompt = _hook_prompt(budget)
            assert ANGLE_MARKERS[angle] in prompt
            assert "No 3/4 angle" not in prompt
            assert "no off-centre" not in prompt

    def test_the_create_path_never_rolls_and_keeps_its_framing(
            self, monkeypatch):
        """Create's prompts are byte-for-byte what they were: the
        shared selfie framing stands verbatim, straight-on lock and
        no-3/4 rule included, and building one never consults the
        angle roll at all."""
        def forbidden():
            raise AssertionError("the Create path rolled an opening angle")

        monkeypatch.setattr(gp, "pick_hook_opening_angle", forbidden)
        for budget in (6800, 4090):
            prompt = _create_prompt(budget)
            assert gp.SELFIE_STARTING_SHOT in prompt
            assert "No 3/4 angle" in prompt
            for marker in ANGLE_MARKERS.values():
                assert marker not in prompt
        assert _create_prompt() == _create_prompt()


# ------------------------------------------------------------- distance

class TestTheFurtherBackDistance:
    def test_the_hook_framing_holds_the_further_back_distance(
            self, monkeypatch):
        """Part 3: the HookSnap framing states the further-back
        distance plainly and names the tight close-up as the failed
        framing — while every standing constraint (waist up, full
        head and hair, headroom) stands."""
        _stub_angle(monkeypatch, "straight-on")
        prompt = _hook_prompt()
        assert "a little further out" in prompt
        assert "about a metre and a half away" in prompt
        assert "Her face must not fill the frame" in prompt
        assert "no tight head-and-shoulders close-up" in prompt
        assert "waist up" in prompt
        assert "all her hair in frame" in prompt
        assert "headroom above the hair" in prompt
        assert "never crop the hair" in prompt

    def test_the_create_distance_wording_is_untouched(self):
        """Create keeps its own distance exactly: about a metre,
        none of the HookSnap further-back wording anywhere."""
        prompt = _create_prompt()
        assert "about a metre away" in prompt
        assert "metre and a half" not in prompt
        assert "failed framing" not in prompt
        assert gp.HANDHELD_SELFIE_FRAMING == gp.SELFIE_STARTING_SHOT
        assert "straight-on" in gp.HANDHELD_SELFIE_FRAMING


# ------------------------------------------------------------ background

class TestTheAccurateBackground:
    def test_the_hook_prompt_names_the_exact_place_as_the_setting(self):
        """Part 2: the place's own name stands in the scenery
        wording — that exact place, its real features and
        furnishings, always shown — in both budget forms."""
        full = _hook_prompt(6800)
        assert (
            f"THE PLACE MUST BE IN FRAME: {PLACE} — that exact place, "
            "rendered as its own real setting" in full)
        assert "Never a generic backdrop" in full
        assert "never a different place" in full
        tight = _hook_prompt(4090)
        assert (
            f"{PLACE} — that exact place — is a real "
            "setting" in tight)
        assert "never a different place" in tight

    def test_a_create_prompt_carries_no_hook_scenery_statement(self):
        """The named-setting passage is the hook surface's alone:
        a Create prompt with the same location builds as it always
        built — no real-scene passage, no exact-place wording."""
        prompt = _create_prompt()
        assert "that exact place" not in prompt
        assert "THE PLACE MUST BE IN FRAME" not in prompt


# -------------------------------------------------------------- ceiling

class TestTheCeilingHolds:
    @pytest.mark.parametrize("angle", list(ANGLE_MARKERS))
    def test_a_saturated_hook_prompt_fits_for_every_angle(
            self, monkeypatch, angle):
        """The fully assembled HookSnap prompt — angle, distance
        and named setting included — fits HeyGen's 4,090 ceiling
        on a saturated strategy, whichever angle the roll gave."""
        _stub_angle(monkeypatch, angle)
        prompt = _hook_prompt(4090, strategy=SATURATED_HOOK_STRATEGY)
        assert len(prompt) <= 4090
        assert ANGLE_MARKERS[angle] in prompt


# ------------------------------------------- the submit's place fallback

@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-hookangle-")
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
        core_features=["Voice entries"],
        usage_moments=["Winding down after work"],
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


def _hook_cta(api, name):
    from models import CreateHookCtaProjectRequest
    profile = _profile(api, name)
    project = _run(api.create_hook_cta_project(payload=CreateHookCtaProjectRequest(
        brand_profile_id=profile["id"],
    ), user_id=ANON))
    return project, profile


def _hook_reply(**overrides):
    reply = {
        "hook_line": "I'm trying to clear my head before bed but my thoughts race.",
        "hook_action": "Jerks upright in her chair, both hands flying up as the thought lands.",
        "closing_action": "Leans in, eyebrows up, holding the look straight at the camera.",
        "location": "A quiet bedroom in the evening",
    }
    reply.update(overrides)
    return reply


def _write_hook(api, project_id, monkeypatch, reply=None):
    from models import GenerateHookLineRequest

    async def fake_hook_line(project, profile):
        return _hook_reply(**(reply or {}))

    monkeypatch.setattr(api.ai_service, "generate_hook_line", fake_hook_line)
    return _run(api.generate_hook_cta_hook(
        project_id, GenerateHookLineRequest(), ANON))


def _attach_face(api, project):
    from models import now_iso
    face = Path(tempfile.mkdtemp(prefix="tiktok-hookangle-face-")) / "face.png"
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


class TestThePlaceFallback:
    def test_an_untouched_draft_takes_the_hook_calls_own_location(
            self, api, monkeypatch):
        """The standing fallback stands: with no direction picks
        saved, the hook generation builds its scene from the hook
        call's own location and stores that place on the row.
        Since the Location–Moment sync (Nov 30 2026) the stored
        place is the RESOLVED one: the untouched draft rests on
        "App chooses", so the call's place is split to its bare
        place and qualified by the standing moment ("Winding
        down after work")."""
        project, _ = _hook_cta(api, "Angle Fallback Hook")
        _write_hook(api, project["id"], monkeypatch)
        row = _run(api._fetch_one(
            "SELECT location, strategy FROM studio_projects WHERE id = ?",
            (project["id"],)))
        assert row["location"] == "A quiet bedroom after work"
        strategy = row["strategy"]
        if isinstance(strategy, str):
            strategy = json.loads(strategy)
        assert strategy["scene"]["location"] == "A quiet bedroom after work"

    def test_a_render_with_an_emptied_row_still_names_the_scene_place(
            self, api, monkeypatch):
        """The hole, closed: the row's pair reaches the submit
        emptied (the mirror's cross, uncrossed to nothing), so the
        plan copy carries no place — but the strategy's scene,
        built by the hook generation from that same place, still
        supplies it, and the assembled prompt names it in its
        WHERE line and its scenery statement alike."""
        from models import GenerateHookRequest
        project, _ = _hook_cta(api, "Angle Fallback Render")
        _write_hook(api, project["id"], monkeypatch)
        _run(api._execute(
            "UPDATE studio_projects SET location = NULL, "
            "visual_direction = NULL WHERE id = ?",
            (project["id"],)))
        _attach_face(api, project)
        # The pin's subject is the place, not the angle: the shortest
        # framing keeps the ceiling squeeze deterministic here (every
        # angle's own fit is pinned in the pure-prompt tests above).
        monkeypatch.setattr(
            gp, "pick_hook_opening_angle", lambda: "straight-on")
        calls = _mock_submit(api, monkeypatch)
        _silence_poster(api, monkeypatch)
        _run(api.generate_hook_cta(
            project["id"], GenerateHookRequest(), ANON))
        prompt = calls[0]["prompt"]
        assert len(prompt) <= 4090
        where_lines = [line for line in prompt.splitlines() if "WHERE" in line]
        assert where_lines and any(
            "A quiet bedroom" in line for line in where_lines), where_lines
        assert (
            "A quiet bedroom — that exact place — is a "
            "real setting" in prompt)
