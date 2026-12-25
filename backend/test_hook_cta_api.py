"""
Tests for the Hook + CTA page's backend (ADR 0244).

The claims under test:
  * A hook-cta draft is a VIDEO project (kind "video") carrying the
    surface marker, so History, post kits and analytics treat its
    renders as video renders — never a story, never a new kind.
  * The hook endpoint writes ONE goal-first hook line plus its render
    direction through the finished-sentence gate (ADR 0231) and the
    ADR 0238 word budgets re-homed in ai_spoken (4s ≤ 9 words,
    5s ≤ 12 words) — and never a script.
  * The generate endpoint submits through the exact-duration path, so
    a 4-second pick records trim_to_seconds 4 against the models' 5s
    floor (the beat trim itself is pinned in test_beat_trim.py), and
    a 5-second pick records no trim.
  * The page's endpoints refuse other surfaces' projects in words
    that send the founder to the right page.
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


@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-hookcta-")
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


def _profile(api, name, approve=True):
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
    if approve:
        _run(api.approve_app_profile(
            profile_id=profile["id"], payload=ApproveAppProfileRequest(), user_id=ANON))
    return profile


def _hook_cta(api, name, **kwargs):
    from models import CreateHookCtaProjectRequest
    profile = _profile(api, name)
    project = _run(api.create_hook_cta_project(payload=CreateHookCtaProjectRequest(
        brand_profile_id=profile["id"], **kwargs,
    ), user_id=ANON))
    return project, profile


def _hook_reply(**overrides):
    reply = {
        "hook_line": HOOK,
        "hook_action": "Jerks upright in her chair, both hands flying up as the thought lands.",
        "closing_action": "Leans in, eyebrows up, holding the look straight at the camera.",
        "location": "A quiet bedroom in the evening",
    }
    reply.update(overrides)
    return reply


def _stub_hook_model(api, monkeypatch, reply=None):
    async def fake_hook_line(project, profile):
        return _hook_reply(**(reply or {}))

    monkeypatch.setattr(api.ai_service, "generate_hook_line", fake_hook_line)


def _write_hook(api, project_id, monkeypatch, reply=None):
    from models import GenerateHookLineRequest
    _stub_hook_model(api, monkeypatch, reply)
    return _run(api.generate_hook_cta_hook(
        project_id, GenerateHookLineRequest(), ANON))


def _attach_face(api, project):
    """Attach a real character_reference so the identity resolver accepts it."""
    from models import now_iso
    face = Path(tempfile.mkdtemp(prefix="tiktok-hookcta-face-")) / "face.png"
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


# ---------------------------------------------------------------- create

class TestCreateHookCtaProject:
    def test_create_is_a_video_project_with_the_surface_marker(self, api):
        project, profile = _hook_cta(api, "Create Marker")
        assert project["kind"] == "video"
        assert project["surface"] == "hook_cta"
        # The settled default length (ADR 0244): the longer beat.
        assert project["duration_seconds"] == 5
        assert project["frame_count"] == 1
        assert project["status"] == "draft"
        assert project["audience"] == profile["target_audience"]
        row = _run(api._fetch_one(
            "SELECT kind, surface, hook_seconds FROM studio_projects WHERE id = ?",
            (project["id"],)))
        assert row["kind"] == "video" and row["surface"] == "hook_cta"
        # Stored at the shared machinery's widest hook window so the
        # line is never re-sliced into a script on read (ADR 0244).
        assert row["hook_seconds"] == 4

    def test_create_accepts_the_four_second_pick(self, api):
        project, _ = _hook_cta(api, "Create Four", frame_seconds=4)
        # ADR 0351: a legacy 4s ask is accepted and lands at five —
        # the length is no longer a pick.
        assert project["duration_seconds"] == 5

    def test_create_refuses_a_length_outside_the_pick(self, api):
        from models import CreateHookCtaProjectRequest
        profile = _profile(api, "Create Length")
        with pytest.raises(HTTPException) as exc:
            _run(api.create_hook_cta_project(payload=CreateHookCtaProjectRequest(
                brand_profile_id=profile["id"], frame_seconds=3,
            ), user_id=ANON))
        assert exc.value.status_code == 400

    def test_create_refuses_an_unapproved_profile(self, api):
        from models import CreateHookCtaProjectRequest
        profile = _profile(api, "Create Unapproved", approve=False)
        with pytest.raises(HTTPException):
            _run(api.create_hook_cta_project(payload=CreateHookCtaProjectRequest(
                brand_profile_id=profile["id"],
            ), user_id=ANON))


# ------------------------------------------------------------------ hook

class TestHookEndpoint:
    def test_hook_saves_the_line_the_strategy_and_no_script(self, api, monkeypatch):
        project, _ = _hook_cta(api, "Hook Saves")
        out = _write_hook(api, project["id"], monkeypatch)
        assert out["hook_line"] == HOOK
        # No script is ever written on this page.
        assert not (out["script"] or "").strip()
        strategy = out["strategy"]
        segments = {s["role"]: s for s in strategy["segments"]}
        assert segments["hook"]["script"] == HOOK
        assert segments["hook"]["seconds"] == 4
        assert segments["hook"]["action"]
        # The closing beat is direction only — it carries no words.
        assert segments["middle"]["script"] == ""
        assert segments["middle"]["action"]
        # The shared strategy normalizer punctuates the scene's place.
        # The place itself is the RESOLVED one since the
        # Location–Moment sync (Nov 30 2026): this untouched draft
        # rests on "App chooses", so the hook call's own place is
        # split to its bare place ("A quiet bedroom") and qualified
        # by the standing moment ("Winding down after work").
        assert strategy["scene"]["location"] == "A quiet bedroom after work."

    def test_hook_response_carries_the_model_craft_score_of_the_hook_only(self, api, monkeypatch):
        # Kasra's order (Nov 27 2026): HookSnap shows the same Craft
        # score indicator as Create, scored on the hook only — this
        # page has no script. The score is the model evaluation
        # (ADR 0312) run at generation time on the line just written,
        # replacing the deterministic mirror _public_project attaches,
        # exactly as the studio single-project read replaces it.
        project, _ = _hook_cta(api, "Hook Score")
        calls = []

        async def fake_evaluation(hook_line, script, **kwargs):
            calls.append((hook_line, script, kwargs))
            return {"total": 71, "score10": 7.5, "grade": "B", "dimensions": {}}

        monkeypatch.setattr(
            api.ai_service, "assess_spoken_quality_with_model", fake_evaluation)
        out = _write_hook(api, project["id"], monkeypatch)
        assert out["quality_report"]["score10"] == 7.5
        assert len(calls) == 1
        hook_arg, script_arg, _ = calls[0]
        assert hook_arg == HOOK
        # The hook only: no script is ever scored on this page.
        assert script_arg == ""

    def test_hook_pick_of_four_shortens_the_draft(self, api, monkeypatch):
        from models import GenerateHookLineRequest
        project, _ = _hook_cta(api, "Hook Pick")
        _stub_hook_model(api, monkeypatch)
        out = _run(api.generate_hook_cta_hook(
            project["id"], GenerateHookLineRequest(frame_seconds=4), ANON))
        # ADR 0351: generation resolves to five seconds regardless.
        assert out["duration_seconds"] == 5

    def test_hook_refuses_a_wizard_project(self, api):
        from models import CreateStudioProjectRequest, GenerateHookLineRequest
        profile = _profile(api, "Hook Wizard Refusal")
        wizard = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
            brand_profile_id=profile["id"]), user_id=ANON))
        with pytest.raises(HTTPException) as exc:
            _run(api.generate_hook_cta_hook(
                wizard["id"], GenerateHookLineRequest(), ANON))
        assert exc.value.status_code == 400
        assert "Create Video" in exc.value.detail

    def test_hook_refuses_a_legacy_story_project(self, api):
        from models import CreateStudioProjectRequest, GenerateHookLineRequest
        profile = _profile(api, "Hook Story Refusal")
        story = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
            brand_profile_id=profile["id"], kind="story"), user_id=ANON))
        with pytest.raises(HTTPException) as exc:
            _run(api.generate_hook_cta_hook(
                story["id"], GenerateHookLineRequest(), ANON))
        assert exc.value.status_code == 400
        assert "History" in exc.value.detail

    def test_hook_refuses_a_missing_project(self, api):
        from models import GenerateHookLineRequest
        with pytest.raises(HTTPException) as exc:
            _run(api.generate_hook_cta_hook(
                "no-such-project", GenerateHookLineRequest(), ANON))
        assert exc.value.status_code == 404


# ------------------------------------------------- the length pick (PATCH)

class TestHookCtaLengthPatch:
    """The page's picks autosave through the shared studio PATCH, and the
    hook length is one of those picks. A hook runs 4 or 5 seconds — the
    wizard's duration rules (clamp into 8/10/12/15, and the 409 that
    protects a written plan's timeline) must not reach this surface:
    clamped, the pick silently becomes 8s and the hook endpoint refuses
    it; refused, the autosave fails on every retry, the page's edits
    never clear, and the render gate reads them as still saving —
    the Generate button stays disabled forever (Kasra's live report,
    Nov 20 2026)."""

    def test_a_length_pick_saves_as_itself(self, api):
        from models import UpdateStudioProjectRequest
        project, _profile = _hook_cta(api, "Length Pick Saves")
        out = _run(api.update_studio_project(
            project["id"], UpdateStudioProjectRequest(duration_seconds=4), ANON))
        assert out["duration_seconds"] == 4

    def test_a_length_pick_after_the_hook_still_saves(self, api, monkeypatch):
        from models import UpdateStudioProjectRequest
        project, _profile = _hook_cta(api, "Length Pick After Hook")
        _write_hook(api, project["id"], monkeypatch)
        out = _run(api.update_studio_project(
            project["id"], UpdateStudioProjectRequest(duration_seconds=4), ANON))
        assert out["duration_seconds"] == 4

    def test_a_length_outside_the_pick_is_refused_in_the_pages_words(self, api):
        from models import UpdateStudioProjectRequest
        project, _profile = _hook_cta(api, "Length Pick Refused")
        with pytest.raises(HTTPException) as exc:
            _run(api.update_studio_project(
                project["id"], UpdateStudioProjectRequest(duration_seconds=9), ANON))
        assert exc.value.status_code == 400
        assert "A hook runs 4 or 5 seconds." in exc.value.detail

    def test_a_wizard_project_keeps_the_wizard_clamp(self, api):
        from models import CreateStudioProjectRequest, UpdateStudioProjectRequest
        profile = _profile(api, "Length Wizard Clamp")
        wizard = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
            brand_profile_id=profile["id"]), user_id=ANON))
        out = _run(api.update_studio_project(
            wizard["id"], UpdateStudioProjectRequest(duration_seconds=4), ANON))
        assert out["duration_seconds"] == 8


# ------------------------------------------------------- the model call

PROFILE_FACTS = {
    "name": "Vocolens",
    "category": "Wellness",
    "description": "Speak your journal entry instead of writing it.",
    "platforms": [],
    "features": ["Voice entries"],
    "use_cases": ["Winding down after work"],
    "problems": [],
    "desired_outcomes": ["Clearing the day's thoughts out loud"],
    "outcome_statements": [],
    "differentiators": "",
    "known_limitations": "",
}


def _stub_chat(monkeypatch, replies):
    import ai_service
    queue = list(replies)
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return queue.pop(0) if queue else {}

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    return calls


def _draft_calls(calls):
    """The hook's own draft-loop calls (context "Hook line").

    Since ADR 0323 the generation continues past the accepted draft —
    the bake-off's candidates call and the craft correction are
    separate calls with their own contexts — so the draft loop's
    bounded-correction counts are read on its own calls, and the new
    stages are counted in their own tests below.
    """
    return [c for c in calls if c.get("context") == "Hook line"]


def _stub_chat_by_context(monkeypatch, replies_by_context):
    """Script _chat_json by call context (ADR 0323's stages).

    A reply value may be a dict (returned), an Exception (raised) or
    a callable taking the call kwargs. Unscripted contexts return {}.
    """
    import ai_service
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        reply = replies_by_context.get(kwargs.get("context"), {})
        if isinstance(reply, Exception):
            raise reply
        if callable(reply):
            return reply(kwargs)
        return reply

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


def _statement_project(**overrides):
    """A hook project standing on the Statement shape pick.

    The generation-machinery tests below (budgets, gates, the
    craft pass, the bake-off) were written against the statement
    default the gate had while the App's choice stop stood — an
    unpicked shape steered nothing and the gate refused questions.
    Since the App's choice removal (Nov 28 2026, Kasra's order) an
    unpicked project stands on Question instead, so a test whose
    subject is the machinery names the Statement pick to keep the
    regime it was written against.
    """
    overrides.setdefault("hook_shape", "statement")
    return _hook_project(**overrides)


class TestGenerateHookLine:
    def test_the_budgets_are_the_settled_numbers(self):
        import ai_spoken
        # ADR 0238's story budgets, re-homed (ADR 0244): the 3-second
        # beat died with stories; 4 and 5 seconds are the page's pick.
        assert ai_spoken.SHORT_HOOK_SECONDS == (4, 5)
        assert ai_spoken.short_hook_word_budget(4) == 9
        assert ai_spoken.short_hook_word_budget(5) == 12

    def test_a_regenerate_names_the_line_on_file_and_refuses_its_repeat(self, monkeypatch):
        import ai_service
        # ADR 0343: the founder pressed Generate a new hook with a
        # line already on file. The prompt names that line as an
        # exclusion, and a reply that hands it straight back is a
        # hard failure the loop corrects — the button never reads
        # as doing nothing again.
        new_hook = "I'm trying to stop replaying today before it steals tonight."
        calls = _stub_chat(monkeypatch, [
            _hook_reply(hook_line=HOOK), _hook_reply(hook_line=new_hook)])
        out = _run(ai_service.generate_hook_line(
            _statement_project(hook_line=HOOK), PROFILE_FACTS))
        assert out["hook_line"] == new_hook
        assert "ALREADY ON FILE" in calls[0]["prompt"]
        assert HOOK in calls[0]["prompt"]
        assert len(_draft_calls(calls)) == 2
        assert "repeats the hook already on file" in str(calls[1])

    def test_a_first_generation_prompt_carries_no_already_on_file_block(self, monkeypatch):
        import ai_service
        calls = _stub_chat(monkeypatch, [_hook_reply()])
        _run(ai_service.generate_hook_line(_statement_project(), PROFILE_FACTS))
        assert "ALREADY ON FILE" not in calls[0]["prompt"]

    def test_a_quiet_result_pick_carries_the_fit_law_in_the_prompt(self, monkeypatch):
        import ai_service
        # Kasra's Dec 11 2026 softening: the Result pick here is
        # the quiet one — clearing the day's thoughts out loud,
        # at the winding-down moment — so the generation prompt
        # must carry the verb-fit law that lets the line open
        # still and plain instead of racing by default.
        calls = _stub_chat(monkeypatch, [_hook_reply()])
        _run(ai_service.generate_hook_line(
            _statement_project(
                hook_focus="Clearing the day's thoughts out loud",
                hook_moment="Winding down after work",
            ),
            PROFILE_FACTS))
        prompt = _draft_calls(calls)[0]["prompt"]
        assert "THE VERB'S PACE MUST FIT THE PICKS" in prompt
        assert (
            "Tight head at alarm, let's get these thoughts out before "
            "they fade, in one quiet minute."
        ) in prompt
        # The both-ends settled-loss law rides the same prompt.
        assert "THE SAME LAW GUARDS THE OPENING" in prompt

    def test_a_good_reply_returns_the_line_and_its_direction(self, monkeypatch):
        import ai_service
        _stub_chat(monkeypatch, [_hook_reply()])
        out = _run(ai_service.generate_hook_line(_statement_project(), PROFILE_FACTS))
        assert out["hook_line"] == HOOK
        assert out["hook_action"].startswith("Jerks upright")
        assert out["closing_action"].startswith("Leans in")
        assert out["location"] == "A quiet bedroom in the evening"

    def test_an_over_budget_reply_is_corrected_once(self, monkeypatch):
        import ai_service
        long_hook = " ".join(["word"] * 13) + "."
        calls = _stub_chat(monkeypatch, [
            _hook_reply(hook_line=long_hook), _hook_reply()])
        out = _run(ai_service.generate_hook_line(_statement_project(), PROFILE_FACTS))
        assert out["hook_line"] == HOOK
        assert len(_draft_calls(calls)) == 2
        assert "correction" in str(calls[1]).lower() or "12 words" in str(calls[1])

    def test_a_reply_corrected_once_still_lands(self, monkeypatch):
        import ai_service
        # ADR 0301 ran the loop at three attempts — Sonnet 5.5's first
        # live hook missed the 4-second word budget by one word on
        # both of the old loop's two attempts, correction named, and
        # the founder got a failure for a one-word miss. Kasra's
        # Dec 9 2026 call-budget order supersedes the count: the
        # loop runs two attempts, so a reply corrected once still
        # lands — and a second miss is refused, as the next test
        # pins.
        long_hook = " ".join(["word"] * 13) + "."
        calls = _stub_chat(monkeypatch, [
            _hook_reply(hook_line=long_hook),
            _hook_reply()])
        out = _run(ai_service.generate_hook_line(_statement_project(), PROFILE_FACTS))
        assert out["hook_line"] == HOOK
        assert len(_draft_calls(calls)) == 2

    def test_a_persistently_over_budget_reply_is_refused(self, monkeypatch):
        import ai_service
        long_hook = " ".join(["word"] * 13) + "."
        _stub_chat(monkeypatch, [
            _hook_reply(hook_line=long_hook), _hook_reply(hook_line=long_hook)])
        with pytest.raises(RuntimeError):
            _run(ai_service.generate_hook_line(_statement_project(), PROFILE_FACTS))

    def test_an_unfinished_sentence_is_refused(self, monkeypatch):
        import ai_service
        fragment = "I'm trying to clear my head before bed and my thoughts"
        _stub_chat(monkeypatch, [
            _hook_reply(hook_line=fragment), _hook_reply(hook_line=fragment)])
        with pytest.raises(RuntimeError):
            _run(ai_service.generate_hook_line(_statement_project(), PROFILE_FACTS))

    def test_the_four_second_budget_is_nine_words(self, monkeypatch):
        import ai_service
        ten_words = "I'm trying to sleep but my mind will not stop churning tonight."
        assert len(ten_words.split()) == 12  # over both budgets' edge use below
        nine = "I'm trying to sleep but my mind spins on."
        assert len(nine.split()) == 9
        _stub_chat(monkeypatch, [
            _hook_reply(hook_line=ten_words), _hook_reply(hook_line=nine)])
        out = _run(ai_service.generate_hook_line(
            _statement_project(duration_seconds=4), PROFILE_FACTS))
        assert out["hook_line"] == nine


# Kasra's standing hook cap, enforced (Nov 29 2026, his order): a hook
# line never runs past 60 characters — the Craft rubric's hook ceiling
# (creative_quality pays its compression points at "at most 60
# characters and 12 words"). The 5-second spoken budget alone runs to
# ~75 characters, so a 61–75 character line used to pass this page's
# gates untouched — Kasra rated a 68-character line and asked why it
# did not follow the requirement. The generator's character budget is
# now the spoken budget capped at 60, so the prompt, the hard gates,
# the bake-off filter and the craft correction all hold the one
# number, and an over-cap line is rewritten inside the generation,
# never trimmed. The word budget already stands at the rubric's 12
# (5s) and 9 (4s), so it does not move.
OVERLONG_STATEMENT = "I'm chasing words for this heavy chest after lunch before they fade."
assert len(OVERLONG_STATEMENT) == 68 and len(OVERLONG_STATEMENT.split()) == 12
OVERLONG_CANDIDATE = "I'm trying to name why my chest tightens every single night again."
assert len(OVERLONG_CANDIDATE) == 66 and len(OVERLONG_CANDIDATE.split()) == 12


class TestGenerateHookLineCharCap:
    def test_the_prompt_states_sixty_characters(self, monkeypatch):
        import ai_service
        calls = _stub_chat(monkeypatch, [_hook_reply()])
        _run(ai_service.generate_hook_line(_statement_project(), PROFILE_FACTS))
        prompt = calls[0]["prompt"]
        assert "at most 12 words and at most 60 characters" in prompt
        assert "at most 75 characters" not in prompt

    def test_a_line_between_sixty_one_and_seventy_five_is_corrected(self, monkeypatch):
        import ai_service
        # The rated line's shape as a statement: 68 characters, 12
        # words — inside the word budget and the old 75-character
        # spoken budget, past only the 60 cap. Before the cap it was
        # accepted untouched; now the loop charges it by name and
        # the corrected reply is what ships.
        calls = _stub_chat(monkeypatch, [
            _hook_reply(hook_line=OVERLONG_STATEMENT), _hook_reply()])
        out = _run(ai_service.generate_hook_line(_statement_project(), PROFILE_FACTS))
        assert out["hook_line"] == HOOK
        assert len(_draft_calls(calls)) == 2
        assert "runs 68 characters" in str(calls[1])
        assert "at most 60 characters" in str(calls[1])

    def test_an_over_cap_candidate_never_wins_the_bake_off(self, monkeypatch):
        import ai_service
        # The candidate outscores the draft (57 against its measured
        # 55 on the shipped scorer), so before the cap it shipped;
        # past the cap it is a broken candidate — the bake-off's one
        # bounded correction is spent on it, unscripted here it
        # returns nothing usable, and the within-limit draft stands.
        calls = _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(),
            "Creative plan hook candidates": {"hooks": [OVERLONG_CANDIDATE]},
        })
        out = _run(ai_service.generate_hook_line(_statement_project(), PROFILE_FACTS))
        assert out["hook_line"] == HOOK
        assert len(out["hook_line"]) <= 60
        corrections = [c for c in calls if c.get("context") == "Creative plan hook correction"]
        assert len(corrections) == 1

    def test_a_line_at_exactly_sixty_passes_untouched(self, monkeypatch):
        import ai_service
        calls = _stub_chat(monkeypatch, [_hook_reply(hook_line=STRONG_HOOK)])
        out = _run(ai_service.generate_hook_line(_statement_project(), PROFILE_FACTS))
        assert out["hook_line"] == STRONG_HOOK
        assert len(STRONG_HOOK) == 60
        assert len(_draft_calls(calls)) == 1

    def test_a_persistently_over_cap_reply_is_refused(self, monkeypatch):
        import ai_service
        # The loop's standing fallback is a loud refusal, never a
        # surfaced over-cap line: three over-cap replies exhaust the
        # attempts and the generation raises.
        _stub_chat(monkeypatch, [
            _hook_reply(hook_line=OVERLONG_STATEMENT),
            _hook_reply(hook_line=OVERLONG_STATEMENT),
            _hook_reply(hook_line=OVERLONG_STATEMENT)])
        with pytest.raises(RuntimeError):
            _run(ai_service.generate_hook_line(_statement_project(), PROFILE_FACTS))


# ------------------------------------------- ADR 0323: the plan's machinery

# Craft totals against an empty script (the demo is not spoken words),
# measured on the shipped scorer: the stub draft HOOK scores 55, the
# strong line 60, the low line 48. The question line scores 58 — above
# the draft — but breaks the statement default, so the gate, not the
# score, must decide wherever it appears.
STRONG_HOOK = "I'm trying to name why my chest tightens every single night."
LOW_HOOK = "I'm trying to stop replaying today before it steals tonight too."
GATED_QUESTION_HOOK = "Why does my chest tighten every single night before bed?"


class TestGenerateHookLineBakeOff:
    """The hook bake-off comes to Hook + CTA (ADR 0323, Kasra's order
    to match Create Video's framework): after the draft passes the
    page's hard gates, three alternatives are written for the same
    story — here the demo that follows — the same gates filter them,
    and the craft scorer picks the strongest survivor. The draft is
    the incumbent: a candidate ships only when it scores strictly
    higher, so the bake-off can never make the hook worse."""

    def test_a_stronger_clean_candidate_replaces_the_draft_hook(self, monkeypatch):
        import ai_service
        _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(),
            "Creative plan hook candidates": {"hooks": [LOW_HOOK, STRONG_HOOK]},
        })
        out = _run(ai_service.generate_hook_line(_statement_project(), PROFILE_FACTS))
        assert out["hook_line"] == STRONG_HOOK
        # The direction was written for the story's moment, which the
        # candidates share (the plan's own precedent: its direction
        # survives a hook swap the same way).
        assert out["hook_action"].startswith("Jerks upright")
        assert out["location"] == "A quiet bedroom in the evening"

    def test_a_gated_candidate_never_wins_even_when_it_outscores_the_draft(self, monkeypatch):
        import ai_service
        calls = _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(),
            "Creative plan hook candidates": {"hooks": [GATED_QUESTION_HOOK]},
        })
        out = _run(ai_service.generate_hook_line(_statement_project(), PROFILE_FACTS))
        assert out["hook_line"] == HOOK
        # Every candidate broke a gate, so the best of them got the
        # bake-off's one bounded correction — unscripted here, it
        # returns nothing usable and the draft stands.
        corrections = [c for c in calls if c.get("context") == "Creative plan hook correction"]
        assert len(corrections) == 1

    def test_all_broken_candidates_get_one_correction_and_a_clean_fix_ships(self, monkeypatch):
        import ai_service
        _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(),
            "Creative plan hook candidates": {"hooks": [GATED_QUESTION_HOOK]},
            "Creative plan hook correction": {"hook_line": STRONG_HOOK},
        })
        out = _run(ai_service.generate_hook_line(_statement_project(), PROFILE_FACTS))
        assert out["hook_line"] == STRONG_HOOK

    def test_a_failed_candidates_call_keeps_the_draft_byte_for_byte(self, monkeypatch):
        import ai_service
        _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(),
            "Creative plan hook candidates": RuntimeError("provider down"),
        })
        out = _run(ai_service.generate_hook_line(_statement_project(), PROFILE_FACTS))
        # Byte-for-byte the draft, plus the runner-up field the
        # Nov 29 2026 order added — empty when the bake-off never ran.
        assert out == {**_hook_reply(), "hook_alternates": []}

    def test_the_candidates_prompt_carries_the_demo_as_the_story(self, monkeypatch):
        import ai_service
        calls = _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(),
            "Creative plan hook candidates": {"hooks": []},
        })
        _run(ai_service.generate_hook_line(_statement_project(), PROFILE_FACTS))
        candidates = [c for c in calls if c.get("context") == "Creative plan hook candidates"]
        assert len(candidates) == 1
        prompt = candidates[0]["prompt"]
        assert "HOOK BAKE-OFF" in prompt
        # The demo stands in as the hook's story: the candidates open
        # for the demo that answers them, anchored on the profile's
        # promised outcome.
        assert "THE DEMO THAT FOLLOWS" in prompt
        assert "Clearing the day's thoughts out loud" in prompt


class TestGenerateHookLineAlternates:
    """Kasra's Nov 29 2026 order: the bake-off's top two runner-up
    lines ride the generation result — HookSnap shows them under
    the hook so the founder can swap one in instead of
    regenerating. Only gate-passing lines enter the pool, ranked
    by the same craft score, the winner excluded; fewer than two
    survive → fewer ride, never padded with a failing or duplicate
    line. Scores against an empty script, measured on the shipped
    scorer: the draft 55, the strong line 60, the mid line 51,
    the low line 48 — all inside the 60-character cap, so the
    gate passes them and the score alone ranks them."""

    MID_HOOK = "I'm trying to say it out loud before the moment slips off."
    LOW_HOOK_60 = "I'm trying to name this tight feeling before it slips away."

    def test_two_runner_ups_ride_when_the_bake_off_yields_them(self, monkeypatch):
        import ai_service
        _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(),
            "Creative plan hook candidates": {
                "hooks": [self.LOW_HOOK_60, self.MID_HOOK, STRONG_HOOK]},
        })
        out = _run(ai_service.generate_hook_line(_statement_project(), PROFILE_FACTS))
        assert out["hook_line"] == STRONG_HOOK
        # Behind the winner (60): the draft (55) and the mid line
        # (51) take the two seats, in score order; the low line
        # (48) stands third and does not ride.
        assert out["hook_alternates"] == [HOOK, self.MID_HOOK]

    def test_the_runner_up_follows_a_winning_draft(self, monkeypatch):
        import ai_service
        _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(),
            "Creative plan hook candidates": {"hooks": [self.LOW_HOOK_60]},
        })
        out = _run(ai_service.generate_hook_line(_statement_project(), PROFILE_FACTS))
        assert out["hook_line"] == HOOK
        assert out["hook_alternates"] == [self.LOW_HOOK_60]

    def test_no_runner_ups_when_nothing_else_survives(self, monkeypatch):
        import ai_service
        _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(),
            "Creative plan hook candidates": {"hooks": [GATED_QUESTION_HOOK]},
        })
        out = _run(ai_service.generate_hook_line(_statement_project(), PROFILE_FACTS))
        assert out["hook_line"] == HOOK
        assert out["hook_alternates"] == []

    def test_a_failed_candidates_call_yields_no_runner_ups(self, monkeypatch):
        import ai_service
        _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(),
            "Creative plan hook candidates": RuntimeError("provider down"),
        })
        out = _run(ai_service.generate_hook_line(_statement_project(), PROFILE_FACTS))
        assert out["hook_line"] == HOOK
        assert out["hook_alternates"] == []


class TestHookAlternatesOnTheProject:
    """The runner-ups persist on the project row and swap through
    the studio PATCH (Kasra's Nov 29 2026 order): generation
    stores them, tapping one exchanges it with the hook line,
    and a hand edit clears them whole."""

    ALT_ONE = STRONG_HOOK
    ALT_TWO = "I'm trying to say it out loud before the moment races off."

    def _generated(self, api, monkeypatch, name):
        project, _ = _hook_cta(api, name)
        payload = _write_hook(api, project["id"], monkeypatch, reply={
            "hook_alternates": [self.ALT_ONE, self.ALT_TWO]})
        return project, payload

    def test_generation_stores_the_runner_ups(self, api, monkeypatch):
        project, payload = self._generated(api, monkeypatch, "Alternates Stored")
        assert payload["hook_alternates"] == [self.ALT_ONE, self.ALT_TWO]
        read = _run(api.get_studio_project(project["id"], ANON))
        assert read["hook_alternates"] == [self.ALT_ONE, self.ALT_TWO]

    def test_a_swap_exchanges_the_lines(self, api, monkeypatch):
        from models import UpdateStudioProjectRequest
        project, _ = self._generated(api, monkeypatch, "Alternates Swap")
        swapped = _run(api.update_studio_project(
            project["id"],
            UpdateStudioProjectRequest(hook_line=self.ALT_ONE), ANON))
        assert swapped["hook_line"] == self.ALT_ONE
        # The line it replaced takes the alternate's seat, so the
        # founder can tap back.
        assert swapped["hook_alternates"] == [HOOK, self.ALT_TWO]
        back = _run(api.update_studio_project(
            project["id"],
            UpdateStudioProjectRequest(hook_line=HOOK), ANON))
        assert back["hook_line"] == HOOK
        assert back["hook_alternates"] == [self.ALT_ONE, self.ALT_TWO]

    def test_a_hand_edit_clears_the_runner_ups(self, api, monkeypatch):
        from models import UpdateStudioProjectRequest
        project, _ = self._generated(api, monkeypatch, "Alternates Hand Edit")
        edited = _run(api.update_studio_project(
            project["id"],
            UpdateStudioProjectRequest(hook_line="My own words for this hook."), ANON))
        assert edited["hook_alternates"] == []
        row = _run(api._fetch_one(
            "SELECT hook_alternates FROM studio_projects WHERE id = ?",
            (project["id"],)))
        assert row["hook_alternates"] is None


class TestGenerateHookLineCraftPass:
    """The craft correction comes to Hook + CTA (ADR 0323, ADR 0115's
    pattern adapted to the hook package): when the winning hook
    scores below the plan's bar — the same fraction of the total this
    surface can reach, the two script dimensions being structurally
    silent here — ONE correction, steered by the weakest dimensions'
    findings, rewrites the hook line and its direction as one
    package. It ships only when it passes the same hard gates and
    scores strictly higher; it never refuses the hook."""

    CORRECTED_ACTION = "Counts the tightness out on her fingers, palm pressed to her chest."

    def _script(self, monkeypatch, craft_reply):
        return _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(),
            "Creative plan hook candidates": {"hooks": []},
            "Hook line craft correction": craft_reply,
        })

    def test_a_weak_hook_gets_one_findings_steered_correction(self, monkeypatch):
        import ai_service
        calls = self._script(monkeypatch, _hook_reply(
            hook_line=STRONG_HOOK, hook_action=self.CORRECTED_ACTION))
        out = _run(ai_service.generate_hook_line(_statement_project(), PROFILE_FACTS))
        assert out["hook_line"] == STRONG_HOOK
        # The package ships whole: the direction was rewritten for
        # the corrected line, not left describing the draft's moment.
        assert out["hook_action"] == self.CORRECTED_ACTION
        corrections = [c for c in calls if c.get("context") == "Hook line craft correction"]
        assert len(corrections) == 1
        prompt = corrections[0]["prompt"]
        assert "CRAFT CORRECTION" in prompt
        # The findings are the weakest dimensions' own next steps —
        # the hook dimension's lift is the ADR 0316 instruction.
        assert "Open on the moment, one concrete detail" in prompt

    def test_a_correction_that_scores_no_higher_keeps_the_draft(self, monkeypatch):
        import ai_service
        self._script(monkeypatch, _hook_reply(
            hook_line=LOW_HOOK, hook_action=self.CORRECTED_ACTION))
        out = _run(ai_service.generate_hook_line(_statement_project(), PROFILE_FACTS))
        assert out == {**_hook_reply(), "hook_alternates": []}

    def test_a_correction_that_breaks_a_gate_keeps_the_draft(self, monkeypatch):
        import ai_service
        self._script(monkeypatch, _hook_reply(hook_line=GATED_QUESTION_HOOK))
        out = _run(ai_service.generate_hook_line(_statement_project(), PROFILE_FACTS))
        assert out == {**_hook_reply(), "hook_alternates": []}

    def test_a_failed_craft_call_keeps_the_draft(self, monkeypatch):
        import ai_service
        self._script(monkeypatch, RuntimeError("provider down"))
        out = _run(ai_service.generate_hook_line(_statement_project(), PROFILE_FACTS))
        assert out == {**_hook_reply(), "hook_alternates": []}

    def test_a_strong_hook_gets_no_craft_call(self, monkeypatch):
        import ai_service
        calls = _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(hook_line=STRONG_HOOK),
            "Creative plan hook candidates": {"hooks": []},
        })
        out = _run(ai_service.generate_hook_line(_statement_project(), PROFILE_FACTS))
        assert out["hook_line"] == STRONG_HOOK
        assert not [c for c in calls if c.get("context") == "Hook line craft correction"]


class TestHookDirectionWording:
    """The hook's opening direction is written the Create Video way
    (ADR 0323): anchored in the scene — the place, the gesture already
    mid-motion — never led by the head and eyes, which pushed the
    camera in and overrode the render's wide framing. The gesture
    rule and the start-wide framing ride the same bullet."""

    def test_the_hook_action_is_a_scene_not_a_face(self, monkeypatch):
        import ai_service
        calls = _stub_chat(monkeypatch, [_hook_reply()])
        _run(ai_service.generate_hook_line(_statement_project(), PROFILE_FACTS))
        prompt = calls[0]["prompt"]
        assert "head already lifting" not in prompt
        assert "eyes already rising" not in prompt
        assert "already mid-gesture" in prompt
        assert "starts WIDE" in prompt
        assert "landing close" in prompt or "landing at the close" in prompt
        # The gesture rule stands: a face-only change never counts,
        # and the face rides the gesture.
        assert "never counts as the opening beat" in prompt
        assert "the face rides the gesture" in prompt


# -------------------------------------------------------------- generate

class TestGenerateHook:
    def _ready(self, api, monkeypatch, name, **create_kwargs):
        from models import GenerateHookLineRequest
        project, _ = _hook_cta(api, name, **create_kwargs)
        _stub_hook_model(api, monkeypatch)
        _run(api.generate_hook_cta_hook(
            project["id"], GenerateHookLineRequest(), ANON))
        _attach_face(api, project)
        return project

    def test_generate_refuses_before_a_hook_exists(self, api):
        from models import GenerateHookRequest
        project, _ = _hook_cta(api, "Generate No Hook")
        with pytest.raises(HTTPException) as exc:
            _run(api.generate_hook_cta(
                project["id"], GenerateHookRequest(), ANON))
        assert exc.value.status_code == 409
        assert "hook" in exc.value.detail.lower()

    def test_a_legacy_four_second_ask_still_renders_at_five(self, api, monkeypatch):
        from models import GenerateHookRequest
        project = self._ready(api, monkeypatch, "Generate Four", frame_seconds=4)
        calls = _mock_submit(api, monkeypatch)
        _silence_poster(api, monkeypatch)
        generation = _run(api.generate_hook_cta(
            project["id"], GenerateHookRequest(), ANON))
        # ADR 0351: the length is not a pick — the submit asks for
        # five seconds (exact-duration) whatever the project asked
        # for when it was created, and at five there is no trim.
        assert calls[0]["duration"] == 5
        row = _run(api._fetch_one(
            "SELECT trim_to_seconds, duration, requested_duration"
            " FROM generations WHERE id = ?",
            (generation["id"],)))
        assert row["duration"] == 5
        assert row["requested_duration"] == 5
        assert row["trim_to_seconds"] == 0

    def test_a_five_second_hook_records_no_trim(self, api, monkeypatch):
        from models import GenerateHookRequest
        project = self._ready(api, monkeypatch, "Generate Five")
        calls = _mock_submit(api, monkeypatch)
        _silence_poster(api, monkeypatch)
        generation = _run(api.generate_hook_cta(
            project["id"], GenerateHookRequest(), ANON))
        assert calls[0]["duration"] == 5
        row = _run(api._fetch_one(
            "SELECT trim_to_seconds FROM generations WHERE id = ?",
            (generation["id"],)))
        # At the floor the render already IS the beat: nothing to cut.
        assert row["trim_to_seconds"] == 0

    def test_generate_refuses_an_unknown_model(self, api, monkeypatch):
        from models import GenerateHookRequest
        project = self._ready(api, monkeypatch, "Generate Model")
        with pytest.raises(HTTPException) as exc:
            _run(api.generate_hook_cta(
                project["id"], GenerateHookRequest(model="no-such-model"), ANON))
        assert exc.value.status_code == 400

    def test_the_render_is_a_video_kind_generation(self, api, monkeypatch):
        from models import GenerateHookRequest
        project = self._ready(api, monkeypatch, "Generate Kind")
        _mock_submit(api, monkeypatch)
        _silence_poster(api, monkeypatch)
        generation = _run(api.generate_hook_cta(
            project["id"], GenerateHookRequest(), ANON))
        # History reads the render's kind from its project: video, so
        # the post kit and analytics treat it as a video render.
        history = _run(api.generation_history(user_id=ANON))
        mine = [g for g in history["generations"] if g["id"] == generation["id"]]
        assert mine and mine[0]["project_kind"] == "video"


# ------------------------------------------------------------------ retry

class TestHookRetry:
    """
    Retry on a HookSnap render. The shared retry path gated on the
    wizard's readiness — a project marked ready_for_generation, with
    a template and a current strategy — which a hook project never
    has, so every hook retry was refused before the provider. It now
    runs the hook flow's own gates and submit preparation.
    """

    def _failed_hook(self, api, monkeypatch, name):
        from models import GenerateHookRequest, GenerateHookLineRequest
        project, _ = _hook_cta(api, name)
        _stub_hook_model(api, monkeypatch)
        _run(api.generate_hook_cta_hook(
            project["id"], GenerateHookLineRequest(), ANON))
        _attach_face(api, project)
        calls = _mock_submit(api, monkeypatch)
        _silence_poster(api, monkeypatch)
        gen = _run(api.generate_hook_cta(
            project["id"], GenerateHookRequest(), ANON))
        # Derive retryability the same way the poll path does, like
        # the wizard retry tests.
        import generation_planning as gp
        _run(api._execute(
            "UPDATE generations SET status = 'failed', error = ?, retryable = ? WHERE id = ?",
            ("HTTP 503 overloaded",
             1 if gp.is_recoverable_error("HTTP 503 overloaded") else 0,
             gen["id"])))
        return gen, calls, project

    def test_retry_reaches_the_provider_and_creates_a_child(self, api, monkeypatch):
        gen, calls, _project = self._failed_hook(api, monkeypatch, "Hook Retry Child")
        replacement = _run(api.retry_generation(gen["id"], ANON))
        assert replacement["id"] != gen["id"]
        assert replacement["attempt"] == 2
        # The provider was called again — the retry got past every
        # gate, which is the behaviour that could never happen while
        # the wizard readiness gate stood in front of this surface.
        assert len(calls) == 2
        original = _run(api.get_generation(gen["id"], ANON))
        assert original["status"] == "failed"

    def test_concurrent_history_retry_submits_once(self, api, monkeypatch):
        gen, calls, _ = self._failed_hook(api, monkeypatch, "Concurrent Hook Retry")

        async def retry_twice():
            return await asyncio.gather(*(
                api.retry_generation(gen["id"], ANON) for _ in range(2)
            ))

        first, second = _run(retry_twice())
        assert first["id"] == second["id"]
        assert first["attempt"] == second["attempt"] == 2
        assert len(calls) == 2  # Initial render plus one retry.


    def test_retry_without_a_hook_line_is_refused_before_the_provider(self, api, monkeypatch):
        gen, calls, project = self._failed_hook(api, monkeypatch, "Hook Retry No Line")
        _run(api._execute(
            "UPDATE studio_projects SET hook_line = '' WHERE id = ?",
            (project["id"],)))
        with pytest.raises(HTTPException) as err:
            _run(api.retry_generation(gen["id"], ANON))
        assert err.value.status_code == 409
        assert "hook" in err.value.detail.lower()
        assert len(calls) == 1

    def test_retry_is_refused_when_the_profile_is_no_longer_approved(self, api, monkeypatch):
        gen, calls, project = self._failed_hook(api, monkeypatch, "Hook Retry Unapproved")
        _run(api._execute(
            "UPDATE brand_profiles SET status = 'draft' WHERE id = ?",
            (project["brand_profile_id"],)))
        with pytest.raises(HTTPException) as err:
            _run(api.retry_generation(gen["id"], ANON))
        assert err.value.status_code == 409
        assert len(calls) == 1


# ------------------------------------------------------------- voice mode

class TestVoiceMode:
    """The presenter voice pick (ADR 0246, relabeled by ADR 0248):
    the character talks (voice with lip movement), or the character
    stays silent (no voice, and no lip movement at all). A fresh
    project starts talking (Kasra's order, Nov 27 2026 — every
    toggle rests on its left stop by default, and talking is the
    voice pick's left stop; this supersedes ADR 0248's silent
    start); a project that already carries a pick keeps it. The
    pick lives on the project row, saves through the same studio
    PATCH as every other pick, and a silent project submits with
    audio off and a prompt that says plainly the presenter does not
    speak and the lips do not move."""

    def test_a_fresh_project_reads_talking(self, api):
        project, _profile = _hook_cta(api, "Voice Default")
        assert project["voice_mode"] == "talking"

    def test_an_existing_silent_project_keeps_its_pick(self, api):
        from models import UpdateStudioProjectRequest
        project, _profile = _hook_cta(api, "Voice Existing Silent")
        _run(api.update_studio_project(
            project["id"], UpdateStudioProjectRequest(voice_mode="silent"), ANON))
        fresh, _profile = _hook_cta(api, "Voice Fresh Neighbour")
        assert fresh["voice_mode"] == "talking"
        reread = _run(api.get_studio_project(project["id"], ANON))
        assert reread["voice_mode"] == "silent"

    def test_the_pick_saves_and_reads_back(self, api):
        from models import UpdateStudioProjectRequest
        project, _profile = _hook_cta(api, "Voice Pick Saves")
        out = _run(api.update_studio_project(
            project["id"], UpdateStudioProjectRequest(voice_mode="silent"), ANON))
        assert out["voice_mode"] == "silent"
        fresh = _run(api.get_studio_project(project["id"], ANON))
        assert fresh["voice_mode"] == "silent"
        back = _run(api.update_studio_project(
            project["id"], UpdateStudioProjectRequest(voice_mode="talking"), ANON))
        assert back["voice_mode"] == "talking"

    def test_the_pick_saves_on_a_wizard_project_too(self, api):
        from models import CreateStudioProjectRequest, UpdateStudioProjectRequest
        profile = _profile(api, "Voice Wizard Pick")
        wizard = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
            brand_profile_id=profile["id"]), user_id=ANON))
        assert wizard["voice_mode"] == "talking"
        out = _run(api.update_studio_project(
            wizard["id"], UpdateStudioProjectRequest(voice_mode="silent"), ANON))
        assert out["voice_mode"] == "silent"

    def test_an_unknown_voice_value_is_refused(self, api):
        from models import UpdateStudioProjectRequest
        project, _profile = _hook_cta(api, "Voice Refused")
        with pytest.raises(HTTPException) as exc:
            _run(api.update_studio_project(
                project["id"], UpdateStudioProjectRequest(voice_mode="loud"), ANON))
        assert exc.value.status_code == 400

    def test_a_silent_hook_submits_audio_off_and_says_so(self, api, monkeypatch):
        from models import GenerateHookRequest, UpdateStudioProjectRequest
        project = TestGenerateHook()._ready(api, monkeypatch, "Voice Silent Submit")
        _run(api.update_studio_project(
            project["id"], UpdateStudioProjectRequest(voice_mode="silent"), ANON))
        # This test's subject is the voice pick, not the prompt fit.
        # It used to raise the recorded ceiling to 8,000 for the run:
        # the silent assembly for this fixture landed over the real
        # 4,090 ceiling and the submit seat's backstop (audit finding
        # 19, Dec 10 2026) refused it before the voice behaviour
        # could be observed. The prompt refit (Dec 11 2026) priced
        # the silent restatement into the builder's fit floors, so
        # the assembly fits the real ceiling and the raise is gone:
        # this test now also stands as proof the fixture's silent
        # submit clears the backstop at the recorded limit.
        calls = _mock_submit(api, monkeypatch)
        _silence_poster(api, monkeypatch)
        _run(api.generate_hook_cta(project["id"], GenerateHookRequest(), ANON))
        assert calls[0]["generate_audio"] is False
        prompt = calls[0]["prompt"]
        assert "does not speak" in prompt
        assert "no lip movement" in prompt
        assert "mouth stays closed and still" in prompt

    def test_a_talking_hook_carries_no_silence_direction(self, api, monkeypatch):
        from models import GenerateHookRequest, UpdateStudioProjectRequest
        project = TestGenerateHook()._ready(api, monkeypatch, "Voice Talking Submit")
        # The talking pick is this test's subject, so it is set on
        # purpose rather than left to the creation default.
        _run(api.update_studio_project(
            project["id"], UpdateStudioProjectRequest(voice_mode="talking"), ANON))
        calls = _mock_submit(api, monkeypatch)
        _silence_poster(api, monkeypatch)
        _run(api.generate_hook_cta(project["id"], GenerateHookRequest(), ANON))
        # A talking render resolves its audio request OFF since Nov 28
        # 2026: the live provider refused the generate_audio field with a
        # 400, so the catalog no longer claims native audio and the field
        # is never sent — the provider applies its own audio handling.
        # The resolved mode is still talking (no silence direction below).
        assert calls[0]["generate_audio"] is False
        assert "does not speak" not in calls[0]["prompt"]

    def test_a_talking_hook_states_the_performance_and_two_arms(self, api, monkeypatch):
        """The full chain for Kasra's Dec 1 2026 report: the pick
        stands on "Character talks" and the render came out silent
        with three hands in frame. The stored pick resolves to a
        talking generations row, and the submitted prompt states
        the talking performance as a headed requirement ahead of
        the line (the silent build's Nov 28 2026 pattern, mirrored)
        and carries the two-arms rule beside the selfie framing."""
        from models import GenerateHookRequest, UpdateStudioProjectRequest
        project = TestGenerateHook()._ready(api, monkeypatch, "Voice Talking States It")
        _run(api.update_studio_project(
            project["id"], UpdateStudioProjectRequest(voice_mode="talking"), ANON))
        calls = _mock_submit(api, monkeypatch)
        _silence_poster(api, monkeypatch)
        generation = _run(api.generate_hook_cta(project["id"], GenerateHookRequest(), ANON))
        assert generation["voice_mode"] == "talking"
        prompt = calls[0]["prompt"]
        assert "TALKING PERFORMANCE" in prompt
        assert "lips moving with the words" in prompt
        assert "never acted silently" in prompt
        assert "TWO ARMS ONLY" in prompt
        assert "exactly two arms" in prompt
        assert "At most one hand" in prompt
        assert "SILENT PERFORMANCE" not in prompt
        assert "does not speak" not in prompt
        assert "mouth stays closed" not in prompt


# --------------------------------------------------------- steering picks

# The outcome lines the fixture profile below carries: the evidenced
# statement first, then the flat desired outcomes.
STATEMENT_OUTCOME = "Clearing the day's thoughts out loud"
FLAT_OUTCOME = "Fall asleep without replaying the day"


def _steering_profile(api, name):
    from models import ApproveAppProfileRequest, BrandProfileCreateRequest
    profile = _run(api.create_brand(payload=BrandProfileCreateRequest(
        brand_name=name, app_category="Wellness",
        brand_description="Speak your journal entry instead of writing it.",
        target_audience="people too tired to write at night",
        core_features=["Voice entries", "Emotion check-ins"],
        usage_moments=["Winding down after work"],
        desired_outcomes=[FLAT_OUTCOME],
        outcome_statements=[{
            "outcome": STATEMENT_OUTCOME,
            "who_feels_it": "people too tired to write",
            "from_feature": "Voice entries",
            "how_it_helps": "Talking replaces writing the entry",
        }],
    ), user_id=ANON))
    _run(api.approve_app_profile(
        profile_id=profile["id"], payload=ApproveAppProfileRequest(), user_id=ANON))
    return profile


class TestHookSteeringPicks:
    """The founder's steering picks for the hook (ADR 0247): a focus
    (one of the app profile's own outcome lines — never an invented
    one), a tone (the project's tone column, a closed pick on this
    surface), and a shape (the app's choice, a question, or a
    statement). They ride the project row through the same studio
    PATCH as the voice pick, and like it they are picks, not plan
    content: saving one never moves the words already written."""

    def _draft(self, api, name):
        from models import CreateHookCtaProjectRequest
        profile = _steering_profile(api, name)
        project = _run(api.create_hook_cta_project(payload=CreateHookCtaProjectRequest(
            brand_profile_id=profile["id"],
        ), user_id=ANON))
        return project, profile

    def test_a_fresh_project_stands_on_the_first_picks(self, api):
        # The App's choice removal (Nov 28 2026): this test used to
        # pin a fresh project on the app's choice for everything.
        # A fresh project now rests on the first real picks — the
        # left-default rule. Focus alone still reads "": its heal
        # to the first line lives in the control and in generation
        # (the cleared state is a real save's end state here).
        project, _profile = self._draft(api, "Picks Fresh")
        # The shape serve is the app's resolution of the picks
        # a fresh row is born with — Cost-first standing, which
        # resolves Statement since Kasra's Dec 22 2026 order.
        assert project["hook_shape"] == "statement"
        assert project["hook_focus"] == ""
        assert project["tone"] == "catchy"

    def test_the_picks_save_and_read_back(self, api):
        from models import UpdateStudioProjectRequest
        project, _profile = self._draft(api, "Picks Save")
        out = _run(api.update_studio_project(
            project["id"],
            UpdateStudioProjectRequest(
                hook_focus=STATEMENT_OUTCOME, hook_shape="question", tone="warm"),
            ANON))
        assert out["hook_focus"] == STATEMENT_OUTCOME
        # The saved "question" is stored and inert: the serve
        # is the app's resolution — Statement, this row being
        # born with Cost-first standing (Dec 22 2026).
        assert out["hook_shape"] == "statement"
        assert out["tone"] == "warm"
        fresh = _run(api.get_studio_project(project["id"], ANON))
        assert fresh["hook_focus"] == STATEMENT_OUTCOME
        assert fresh["hook_shape"] == "statement"
        assert fresh["tone"] == "warm"

    def test_a_focus_from_the_flat_outcomes_saves(self, api):
        from models import UpdateStudioProjectRequest
        project, _profile = self._draft(api, "Picks Flat Focus")
        out = _run(api.update_studio_project(
            project["id"], UpdateStudioProjectRequest(hook_focus=FLAT_OUTCOME), ANON))
        assert out["hook_focus"] == FLAT_OUTCOME

    def test_a_focus_the_app_no_longer_has_clears_and_the_patch_saves(self, api):
        # Kasra's autosave failure, Nov 28 2026: this test used to
        # assert the 400 — the PATCH hard-refused a focus line the
        # profile does not carry. But the offered lists agree on
        # both sides, so the live path was a STALE pick: an outcome
        # refresh rewrote the profile's lines, the draft still
        # carried the dropped one, the background draft sync resent
        # it with every unrelated edit, and EVERY autosave failed
        # with "Focus has to be one of this app's own outcomes".
        # The read path already lands an unresolvable pick on
        # the cleared state; the PATCH now lands in the same end
        # state — an unresolvable incoming line is stored as
        # cleared, never stored at all, and every other field in
        # the patch saves normally. (Generation then heals the
        # cleared state to the first standing line, Nov 28 2026.)
        from models import UpdateStudioProjectRequest
        project, _profile = self._draft(api, "Picks Focus Stale")
        out = _run(api.update_studio_project(
            project["id"],
            UpdateStudioProjectRequest(
                hook_focus="An outcome this app never promised", tone="warm"),
            ANON))
        assert out["hook_focus"] == ""
        assert out["tone"] == "warm"
        fresh = _run(api.get_studio_project(project["id"], ANON))
        assert fresh["hook_focus"] == ""
        assert fresh["tone"] == "warm"

    def test_clearing_the_focus_saves_as_no_pick(self, api):
        from models import UpdateStudioProjectRequest
        project, _profile = self._draft(api, "Picks Focus Cleared")
        _run(api.update_studio_project(
            project["id"], UpdateStudioProjectRequest(hook_focus=STATEMENT_OUTCOME), ANON))
        out = _run(api.update_studio_project(
            project["id"], UpdateStudioProjectRequest(hook_focus=""), ANON))
        assert out["hook_focus"] == ""

    def test_an_unknown_shape_is_refused(self, api):
        from models import UpdateStudioProjectRequest
        project, _profile = self._draft(api, "Picks Shape Refused")
        with pytest.raises(HTTPException) as exc:
            _run(api.update_studio_project(
                project["id"], UpdateStudioProjectRequest(hook_shape="sideways"), ANON))
        assert exc.value.status_code == 400
        assert "Shape" in exc.value.detail

    def test_a_fresh_project_stands_on_the_first_opening(self, api):
        # The third pick (Nov 27 2026) opened a fresh draft on the
        # app's choice; since the App's choice removal (Nov 28
        # 2026) a fresh draft rests on the first real pick, Action.
        project, _profile = self._draft(api, "Picks Opening Fresh")
        assert project["hook_opening"] == "action"

    def test_the_opening_pick_saves_and_reads_back(self, api):
        from models import UpdateStudioProjectRequest
        project, _profile = self._draft(api, "Picks Opening Save")
        out = _run(api.update_studio_project(
            project["id"], UpdateStudioProjectRequest(hook_opening="action"), ANON))
        assert out["hook_opening"] == "action"
        fresh = _run(api.get_studio_project(project["id"], ANON))
        assert fresh["hook_opening"] == "action"
        out = _run(api.update_studio_project(
            project["id"], UpdateStudioProjectRequest(hook_opening="feeling"), ANON))
        assert out["hook_opening"] == "feeling"

    def test_an_unknown_opening_is_refused(self, api):
        from models import UpdateStudioProjectRequest
        project, _profile = self._draft(api, "Picks Opening Refused")
        with pytest.raises(HTTPException) as exc:
            _run(api.update_studio_project(
                project["id"], UpdateStudioProjectRequest(hook_opening="sideways"), ANON))
        assert exc.value.status_code == 400
        assert "Opening" in exc.value.detail

    def test_an_unknown_tone_is_refused_on_this_surface(self, api):
        from models import UpdateStudioProjectRequest
        project, _profile = self._draft(api, "Picks Tone Refused")
        with pytest.raises(HTTPException) as exc:
            _run(api.update_studio_project(
                project["id"], UpdateStudioProjectRequest(tone="loud"), ANON))
        assert exc.value.status_code == 400
        assert "Tone" in exc.value.detail

    def test_a_wizard_project_keeps_its_free_text_tone(self, api):
        from models import CreateStudioProjectRequest, UpdateStudioProjectRequest
        profile = _profile(api, "Picks Wizard Tone")
        wizard = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
            brand_profile_id=profile["id"]), user_id=ANON))
        out = _run(api.update_studio_project(
            wizard["id"],
            UpdateStudioProjectRequest(tone="Warm and a little playful"), ANON))
        assert out["tone"] == "Warm and a little playful"

    def test_the_picks_do_not_move_the_written_words(self, api, monkeypatch):
        from models import UpdateStudioProjectRequest
        project, _profile = self._draft(api, "Picks Words Stay")
        _write_hook(api, project["id"], monkeypatch)
        written = _run(api.get_studio_project(project["id"], ANON))
        assert written["script_version"] == 1
        out = _run(api.update_studio_project(
            project["id"],
            UpdateStudioProjectRequest(
                hook_focus=STATEMENT_OUTCOME, hook_shape="question", tone="bold"),
            ANON))
        # A pick is not a content edit (the voice pick's rule, ADR
        # 0246): no version bump, no un-readying, the line untouched.
        assert out["script_version"] == 1
        assert out["status"] == "draft"
        assert out["hook_line"] == written["hook_line"]


STEERING_PROFILE = {
    **PROFILE_FACTS,
    "desired_outcomes": [FLAT_OUTCOME],
    "outcome_statements": [{"outcome": STATEMENT_OUTCOME, "from_feature": "Voice entries"}],
}

QUESTION_HOOK = "Why do my thoughts spin the moment I lie down at night?"
assert len(QUESTION_HOOK.split()) == 12  # exactly the 5-second budget

# The same moment as a statement — the form the resolution
# below now enforces, and the reply the steering class's
# generations ship.
STATEMENT_HOOK = "My thoughts spin the moment I lie down at night."
assert len(STATEMENT_HOOK.split()) <= 12  # inside the 5-second budget

# Since Dec 16 2026 the shape is the app's resolution, not a
# pick: a stored hook_shape is inert. From Dec 16 to Dec 22
# 2026 the steering fixtures below stood the Question shape up
# the resolution's own way — a self-ask Moment: this profile
# copy carries one as its first standing moment, so an
# unpicked project heals to it. Since Kasra's Dec 22 2026
# order the self-ask resolves Statement like everything else,
# so the class's generations now run in Statement form; the
# profile copy and its self-ask first Moment stand as they
# were, and QUESTION_HOOK above survives as the charged reply
# the Statement resolution corrects.
SELF_ASK_MOMENT = "Why do I feel nothing today"
QUESTION_STEERING_PROFILE = {
    **STEERING_PROFILE,
    "usage_moments": [SELF_ASK_MOMENT, "Winding down after work"],
}
LONG_QUESTION = "Why do my thoughts spin every night when I lie down in bed?"
assert len(LONG_QUESTION.split()) == 13  # one word over the 5-second budget
LONG_STATEMENT = "My mind spins and spins each night as I lie down in bed."
assert len(LONG_STATEMENT.split()) == 13  # one word over the 5-second budget
assert len(LONG_STATEMENT) <= 60  # the word budget is its only defect


class TestGenerateHookLineSteering:
    """The picks in the prompt (ADR 0247): exactly one steering
    block joins the prompt, carrying the standing picks — and the
    shape is enforced beside the budgets, never instead of them.
    Since the App's choice removal (Nov 28 2026) there is no
    unpicked state: a project with nothing stored stands on the
    first picks, and the block carries those."""

    def test_the_outcome_lines_flatten_statements_first(self):
        import ai_service
        assert ai_service.profile_outcome_lines(STEERING_PROFILE) == [
            STATEMENT_OUTCOME, FLAT_OUTCOME]
        assert ai_service.profile_outcome_lines(PROFILE_FACTS) == [
            "Clearing the day's thoughts out loud"]

    def test_the_focus_lines_never_offer_a_fragment(self):
        """ADR 0307: the pick vocabulary drops the chopped pieces an old
        profile still stores — "triggers", "and growth over time",
        "from your own words" — while the raw lines stay whole for the
        refresh's avoid list."""
        import ai_service
        profile = {
            "outcome_statements": [
                {"outcome": "See your own rhythms", "from_feature": "Patterns"},
                {"outcome": "triggers", "from_feature": "Patterns"},
            ],
            "desired_outcomes": [
                "and growth over time",
                "from your own words",
                "Fall asleep without replaying the day",
            ],
        }
        assert ai_service.profile_focus_lines(profile) == [
            "See your own rhythms",
            "Fall asleep without replaying the day",
        ]
        assert "triggers" in ai_service.profile_outcome_lines(profile)

    def test_the_focus_lines_stop_at_three(self):
        """Kasra's universal three cap (Dec 11 2026, superseding
        the six of Nov 23 2026): the Focus pick shows three lines
        at a time — the first three that stand alone, never more."""
        import ai_service
        profile = {
            "desired_outcomes": [
                f"Outcome number {word} stands alone"
                for word in ["one", "two", "three", "four", "five", "six", "seven", "eight"]
            ],
        }
        lines = ai_service.profile_focus_lines(profile)
        assert len(lines) == 3
        assert lines[-1] == "Outcome number three stands alone"

    def test_the_focus_lines_stop_at_three_in_order(self):
        """ADR 0307's order rule under the three cap (Kasra's
        universal three cap, Dec 11 2026): the pick shows three
        lines at a time — the first three that stand alone, in
        the profile's own order; the rest are not offered."""
        import ai_service
        profile = {
            "desired_outcomes": [
                "Fall asleep without replaying the day",
                "See your own rhythms",
                "Name the feeling in plain words",
                "Spot the pattern before it builds",
                "End the day feeling settled",
                "Trust what your body is saying",
                "Carry the calm into the morning",
                "Notice the shift as it happens",
            ],
        }
        assert ai_service.profile_focus_lines(profile) == [
            "Fall asleep without replaying the day",
            "See your own rhythms",
            "Name the feeling in plain words",
        ]

    def test_an_unpicked_project_steers_with_the_first_standing_picks(self, monkeypatch):
        import ai_service
        # The App's choice removal (Nov 28 2026): this test used to
        # pin the opposite — unpicked, no steering block at all and
        # the prompt byte-for-byte the historical one. That state
        # no longer exists: an unpicked project stands on the first
        # picks, so the block joins carrying the profile's first
        # focus line, a catchy tone, the resolved shape and an action
        # opening — and the statement-shaped reply passes the gate
        # the standing shape now sets, in one draft. The shape is
        # the app's resolution since Dec 16 2026: this profile's
        # first standing Moment is a self-ask, which resolved
        # Question until Kasra's Dec 22 2026 order made the
        # self-ask resolve Statement like everything else.
        calls = _stub_chat(monkeypatch, [_hook_reply(hook_line=STATEMENT_HOOK)])
        out = _run(ai_service.generate_hook_line(
            _hook_project(), QUESTION_STEERING_PROFILE))
        assert out["hook_line"] == STATEMENT_HOOK
        assert len(_draft_calls(calls)) == 1
        prompt = calls[0]["prompt"]
        assert "FOUNDER'S STEERING" in prompt
        assert STATEMENT_OUTCOME in prompt
        assert "TONE: catchy" in prompt
        assert "SHAPE: a statement" in prompt
        assert "OPENING: action" in prompt
        assert "HOOK RULES (this hook, on top of the craft above):" in prompt
        assert "- hook_line opens with the GOAL:" in prompt
        # The pain-first doctrine (ADR 0289, Kasra's order Nov 23
        # 2026): the goal the hook opens with is the internal pain
        # the app resolves, never its activity, and the line ends
        # toward the demo that answers it.
        assert "the internal pain she is trying to get out of" in prompt
        assert "nobody cares about writing a journal" in prompt
        assert "the demo that follows lands as the answer to this exact pain" in prompt
        assert "Return ONLY a JSON object" in prompt

    def test_the_prompts_differ_only_by_their_steering_blocks(self, monkeypatch):
        import ai_service
        # Both prompts carry a steering block since the App's
        # choice removal (Nov 28 2026) — the standing-picks one and
        # the picked one — and outside their blocks they are the
        # same prompt, word for word.
        plain = _stub_chat(monkeypatch, [_hook_reply(hook_line=STATEMENT_HOOK)])
        _run(ai_service.generate_hook_line(
            _hook_project(), QUESTION_STEERING_PROFILE))
        picked = _stub_chat(monkeypatch, [_hook_reply(hook_line=STATEMENT_HOOK)])
        _run(ai_service.generate_hook_line(
            _hook_project(hook_focus=FLAT_OUTCOME, tone="bold"),
            QUESTION_STEERING_PROFILE))
        default_prompt = plain[0]["prompt"]
        picked_prompt = picked[0]["prompt"]

        def without_block(prompt):
            start = prompt.index("\nFOUNDER'S STEERING")
            end = prompt.index("\nReturn ONLY")
            return prompt[:start] + prompt[end:], prompt[start:end]

        default_rest, default_block = without_block(default_prompt)
        picked_rest, picked_block = without_block(picked_prompt)
        assert picked_rest == default_rest
        assert FLAT_OUTCOME in picked_block
        assert "TONE: bold" in picked_block
        assert "SHAPE: a statement" in picked_block
        # The standing block: the first focus line, catchy, action.
        assert STATEMENT_OUTCOME in default_block
        assert "TONE: catchy" in default_block
        assert "OPENING: action" in default_block

    def test_a_stored_tone_steers_the_prompt(self, monkeypatch):
        import ai_service
        # The Tone restore (Dec 22 2026, Kasra's order) supersedes
        # the Nov 30 2026 removal's indifference: two projects
        # that differ only in the tone a row carries generate
        # with prompts that differ in the steering block — the
        # stored pick steers again, as it did before the removal.
        plain = _stub_chat(monkeypatch, [_hook_reply(hook_line=STATEMENT_HOOK)])
        _run(ai_service.generate_hook_line(
            _hook_project(), QUESTION_STEERING_PROFILE))
        bold = _stub_chat(monkeypatch, [_hook_reply(hook_line=STATEMENT_HOOK)])
        _run(ai_service.generate_hook_line(
            _hook_project(tone="bold"), QUESTION_STEERING_PROFILE))
        assert bold[0]["prompt"] != plain[0]["prompt"]
        assert "TONE: bold" in bold[0]["prompt"]
        assert "TONE: catchy" in plain[0]["prompt"]

    def test_an_action_opening_steers_the_prompt(self, monkeypatch):
        import ai_service
        # The Opening pick (Nov 27 2026): "action" steers the hook
        # to open on the verb in motion — the racing form — inside
        # the same single steering block the other picks join. The
        # reply is statement-shaped because the resolution stands
        # on Statement (Dec 22 2026) — the gate follows the
        # resolution, not this test's subject.
        calls = _stub_chat(monkeypatch, [_hook_reply(hook_line=STATEMENT_HOOK)])
        _run(ai_service.generate_hook_line(
            _hook_project(hook_opening="action"), QUESTION_STEERING_PROFILE))
        prompt = calls[0]["prompt"]
        assert "FOUNDER'S STEERING" in prompt
        assert "OPENING: action" in prompt
        assert "verb in motion" in prompt

    def test_a_feeling_opening_steers_the_prompt(self, monkeypatch):
        import ai_service
        # "feeling" steers the hook to open on the concrete felt
        # sensation, before the effort. (Statement-shaped reply:
        # the standing Statement resolution governs the gate —
        # see the action test above.)
        calls = _stub_chat(monkeypatch, [_hook_reply(hook_line=STATEMENT_HOOK)])
        _run(ai_service.generate_hook_line(
            _hook_project(hook_opening="feeling"), QUESTION_STEERING_PROFILE))
        prompt = calls[0]["prompt"]
        assert "FOUNDER'S STEERING" in prompt
        assert "OPENING: feeling" in prompt
        assert "felt sensation" in prompt

    def test_an_unknown_opening_value_heals_to_the_first_pick(self, monkeypatch):
        import ai_service
        # A value no control offers used to read as the app's
        # choice and steer nothing; since the removal (Nov 28
        # 2026) it heals to the first standing pick, Action, the
        # shape pick's rule — and steers with it.
        calls = _stub_chat(monkeypatch, [_hook_reply(hook_line=STATEMENT_HOOK)])
        _run(ai_service.generate_hook_line(
            _hook_project(hook_opening="sideways"), QUESTION_STEERING_PROFILE))
        assert "OPENING: action" in calls[0]["prompt"]

    def test_the_question_steering_line_keeps_the_trying(self):
        import ai_service
        # ADR 0344 (Kasra's rule): a question-shaped hook is asked
        # from inside the struggle — the steering line itself
        # carries the trying and its cost, so the shape never
        # yields a bare "can I" ask that drops the effort. From
        # Dec 16 to Dec 22 2026 the line served in generation
        # prompts through the resolution's Question; since
        # Kasra's Dec 22 2026 order no standing picks resolve
        # Question, so the line now serves only where a question
        # shape is handed in directly (the clearer-hook rewrite's
        # seat) — its words are pinned here at their own seat.
        line = ai_service._shape_steering_line("question")
        assert "keeps the trying and what it costs her" in line
        assert "never" in line and "bare" in line and "ask that drops the effort" in line

    def test_a_stale_focus_pick_heals_to_the_first_line(self, monkeypatch):
        import ai_service
        # A stored line the profile no longer carries used to
        # steer nothing; since the App's choice removal (Nov 28
        # 2026) it reads as the first standing line — the pick the
        # page shows in its place — and steers with that line.
        calls = _stub_chat(monkeypatch, [_hook_reply(hook_line=STATEMENT_HOOK)])
        _run(ai_service.generate_hook_line(
            _hook_project(hook_focus="An outcome the profile no longer carries"),
            QUESTION_STEERING_PROFILE))
        prompt = calls[0]["prompt"]
        assert "FOUNDER'S STEERING" in prompt
        assert STATEMENT_OUTCOME in prompt
        assert "An outcome the profile no longer carries" not in prompt

    def test_a_statement_resolution_lets_a_statement_hook_pass(self, monkeypatch):
        import ai_service
        calls = _stub_chat(monkeypatch, [_hook_reply(hook_line=STATEMENT_HOOK)])
        out = _run(ai_service.generate_hook_line(
            _hook_project(), QUESTION_STEERING_PROFILE))
        assert out["hook_line"] == STATEMENT_HOOK
        assert len(_draft_calls(calls)) == 1

    def test_a_statement_resolution_corrects_a_question_reply(self, monkeypatch):
        import ai_service
        calls = _stub_chat(monkeypatch, [
            _hook_reply(hook_line=QUESTION_HOOK),
            _hook_reply(hook_line=STATEMENT_HOOK)])
        out = _run(ai_service.generate_hook_line(
            _hook_project(), QUESTION_STEERING_PROFILE))
        assert out["hook_line"] == STATEMENT_HOOK
        assert len(_draft_calls(calls)) == 2
        assert "hook_line is a question" in str(calls[1]["prompt"])

    def test_a_statement_resolution_refuses_a_persistent_question(self, monkeypatch):
        import ai_service
        _stub_chat(monkeypatch, [
            _hook_reply(hook_line=QUESTION_HOOK),
            _hook_reply(hook_line=QUESTION_HOOK)])
        with pytest.raises(RuntimeError):
            _run(ai_service.generate_hook_line(
                _hook_project(), QUESTION_STEERING_PROFILE))

    def test_a_statement_pick_refuses_a_question_reply(self, monkeypatch):
        import ai_service
        _stub_chat(monkeypatch, [
            _hook_reply(hook_line=QUESTION_HOOK),
            _hook_reply(hook_line=QUESTION_HOOK)])
        with pytest.raises(RuntimeError):
            _run(ai_service.generate_hook_line(
                _hook_project(hook_shape="statement"), STEERING_PROFILE))

    def test_the_budgets_still_bind_a_statement_resolution(self, monkeypatch):
        import ai_service
        calls = _stub_chat(monkeypatch, [
            _hook_reply(hook_line=LONG_STATEMENT),
            _hook_reply(hook_line=STATEMENT_HOOK)])
        out = _run(ai_service.generate_hook_line(
            _hook_project(), QUESTION_STEERING_PROFILE))
        assert out["hook_line"] == STATEMENT_HOOK
        assert len(_draft_calls(calls)) == 2


class TestHookRewriteSteering:
    """The clearer-hook surface on this page honors the same picks
    (ADR 0247): the rewrite endpoint hands the row's saved picks to
    the rewrite for a hook_cta project — and hands nothing for a
    wizard project, whose rewrite keeps its own rules.

    Since the birth selection (Dec 11 2026) the picks handed over
    are the ones the standing line was BORN under: the generation
    stamps them, and a pick changed after the line was written
    does not steer its rewrite — the founder regenerates under
    new picks instead."""

    def test_the_rewrite_endpoint_hands_the_picks_over(self, api, monkeypatch):
        from models import RewriteLineRequest, UpdateStudioProjectRequest
        project, _profile = TestHookSteeringPicks()._draft(api, "Rewrite Picks")
        _run(api.update_studio_project(
            project["id"],
            UpdateStudioProjectRequest(
                hook_focus=STATEMENT_OUTCOME, hook_shape="question", tone="warm"),
            ANON))
        # The generation stamps the picks it consumed...
        _write_hook(api, project["id"], monkeypatch)
        # ...and a pick changed after the line was born does not
        # steer the rewrite: the stamp governs, not the live row.
        _run(api.update_studio_project(
            project["id"],
            UpdateStudioProjectRequest(hook_focus=FLAT_OUTCOME),
            ANON))
        captured = {}

        async def fake_rewrite(profile, angle, line, role, **kwargs):
            captured.update(kwargs)
            captured["role"] = role
            return QUESTION_HOOK

        monkeypatch.setattr(api.ai_service, "rewrite_spoken_line", fake_rewrite)
        out = _run(api.suggest_line_rewrite(
            project["id"], RewriteLineRequest(line=HOOK, role="hook"), ANON))
        assert out["line"] == QUESTION_HOOK
        assert captured["role"] == "hook"
        assert captured["hook_focus"] == STATEMENT_OUTCOME
        # The stamp records the resolution the line was born
        # under: the row is born with Cost-first standing, which
        # resolved Question until Kasra's Dec 22 2026 order made
        # it Statement. The "question" saved on the row above is
        # stored and inert, exactly as it was.
        assert captured["hook_shape"] == "statement"
        # The tone is handed over too (restored Dec 22 2026):
        # the stamp records no tone, so the row's saved pick —
        # "warm", saved above before the line was born — is
        # what rides, healed the read path's way.
        assert captured["hook_tone"] == "warm"

    def test_a_wizard_project_hands_no_steering(self, api, monkeypatch):
        from models import CreateStudioProjectRequest, RewriteLineRequest
        profile = _profile(api, "Rewrite Wizard")
        wizard = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
            brand_profile_id=profile["id"]), user_id=ANON))
        _run(api._execute(
            "UPDATE studio_projects SET hook_line = ? WHERE id = ?",
            (HOOK, wizard["id"])))
        captured = {}

        async def fake_rewrite(profile, angle, line, role, **kwargs):
            captured.update(kwargs)
            return HOOK

        monkeypatch.setattr(api.ai_service, "rewrite_spoken_line", fake_rewrite)
        _run(api.suggest_line_rewrite(
            wizard["id"], RewriteLineRequest(line=HOOK, role="hook"), ANON))
        assert "hook_shape" not in captured
        assert "hook_focus" not in captured
        assert "hook_tone" not in captured

    def test_a_question_pick_rewrite_may_ask(self, monkeypatch):
        import ai_service
        _stub_chat(monkeypatch, [{"hook_line": "Why can't I clear my head before bed?"}])
        out = _run(ai_service.rewrite_hook_line(
            {"brand_name": "Vocolens", "app_category": "Wellness",
             "brand_description": "Speak your journal entry instead of writing it."},
            None, "I cannot clear my head before bed.", "",
            hook_shape="question"))
        assert out == "Why can't I clear my head before bed?"

    def test_the_rewrite_prompt_carries_the_focus_and_tone(self, monkeypatch):
        import ai_service
        # The rewrite honors the focus and tone picks (ADR 0247;
        # Tone restored Dec 22 2026): the tone pick's sentence
        # joins the rewrite instruction — the profile's recorded
        # voice (in the facts above) is the baseline it heats.
        calls = _stub_chat(monkeypatch, [
            {"hook_line": "I'm trying to clear my head before bed, warmly and simply."}])
        _run(ai_service.rewrite_hook_line(
            {"brand_name": "Vocolens", "app_category": "Wellness",
             "brand_description": "Speak your journal entry instead of writing it."},
            None, "I cannot clear my head before bed.", "",
            hook_focus=STATEMENT_OUTCOME, hook_tone="warm"))
        prompt = str(calls[0]["prompt"])
        assert STATEMENT_OUTCOME in prompt
        assert "Make the words warm" in prompt
        assert "warm" in prompt


# ------------------------------------------- complete in meaning (0249)

MOOD_FOCUS = (
    "You can spot your own rhythms instead of feeling surprised by your mood"
)
MOOD_PROFILE = {**PROFILE_FACTS, "desired_outcomes": [MOOD_FOCUS]}
# The CompleteThought class's question profile: MOOD_PROFILE
# plus the self-ask Moment its project picks. From Dec 16 to
# Dec 22 2026 the shape resolution the loop enforced on it was
# Question; since Kasra's Dec 22 2026 order the self-ask
# resolves Statement, so the class's flow scenarios now run in
# that form — the dangling-question check itself is pinned at
# its unit seat below, unchanged.
QUESTION_MOOD_PROFILE = {
    **MOOD_PROFILE,
    "usage_moments": [SELF_ASK_MOMENT, "Winding down after work"],
}

DANGLING_QUESTION = "I'm trying to spot my rhythms, why so surprised?"
assert len(DANGLING_QUESTION.split()) == 9  # exactly the 4-second budget
COMPLETE_QUESTION = "Why does my mood keep surprising me at night?"
assert len(COMPLETE_QUESTION.split()) == 9  # the same budget, thought whole
# The complete thought in the form the resolution now
# enforces: the focus's key noun kept, the thought whole.
COMPLETE_STATEMENT = "My mood surprises me before I spot my rhythms."
assert len(COMPLETE_STATEMENT.split()) == 9  # the same budget, thought whole


class TestGenerateHookLineCompleteThought:
    """A hook must be complete in MEANING, not only in punctuation (ADR 0249).

    The live failure: focus "…feeling surprised by your mood", shape
    Question, 4 seconds — the generator returned "I'm trying to spot
    my rhythms, why so surprised?". The finished-sentence gate passed
    it (it ends in "?") but the question dangles: surprised by WHAT?
    The focus's key noun (mood) was dropped to fit the budget, leaving
    a bare question tail spliced onto a statement with a comma. The
    correction loop now names that defect, and a reply that keeps
    dangling is refused rather than shipped.

    Since Kasra's Dec 22 2026 order the enforced shape is
    Statement, so in the generation loop the same dangling reply
    is charged as a question and corrected to a complete
    statement; the dangling charge itself still stands wherever
    a question shape is handed in, and the check is pinned
    directly below.
    """

    def _project(self):
        # The project picks the self-ask Moment the question
        # profile below carries. From Dec 16 to Dec 22 2026 the
        # resolution that pick produced was Question; since
        # Kasra's Dec 22 2026 order it is Statement.
        return _hook_project(
            duration_seconds=4, hook_focus=MOOD_FOCUS,
            hook_moment=SELF_ASK_MOMENT)

    def test_a_dangling_question_is_corrected_to_a_complete_one(self, monkeypatch):
        import ai_service
        calls = _stub_chat(monkeypatch, [
            _hook_reply(hook_line=DANGLING_QUESTION),
            _hook_reply(hook_line=COMPLETE_STATEMENT)])
        out = _run(ai_service.generate_hook_line(
            self._project(), QUESTION_MOOD_PROFILE))
        assert out["hook_line"] == COMPLETE_STATEMENT
        assert len(_draft_calls(calls)) == 2
        # The correction names the defect, so the rewrite knows what
        # to fix rather than merely that something failed. Under
        # the Statement resolution the charge is the form one —
        # the line is a question; the dangling charge rides only
        # where a question shape stands.
        assert "hook_line is a question" in str(calls[1]["prompt"])

    def test_a_persistently_dangling_question_is_refused(self, monkeypatch):
        import ai_service
        _stub_chat(monkeypatch, [
            _hook_reply(hook_line=DANGLING_QUESTION),
            _hook_reply(hook_line=DANGLING_QUESTION)])
        with pytest.raises(RuntimeError):
            _run(ai_service.generate_hook_line(self._project(), MOOD_PROFILE))

    def test_a_complete_statement_passes_first_try(self, monkeypatch):
        import ai_service
        calls = _stub_chat(monkeypatch, [
            _hook_reply(hook_line=COMPLETE_STATEMENT)])
        out = _run(ai_service.generate_hook_line(
            self._project(), QUESTION_MOOD_PROFILE))
        assert out["hook_line"] == COMPLETE_STATEMENT
        assert len(_draft_calls(calls)) == 1

    def test_the_dangling_check_spares_whole_questions(self):
        import ai_service
        check = ai_service._dangling_question_issue
        assert check(DANGLING_QUESTION)
        assert check("Why so hard?")
        assert not check(COMPLETE_QUESTION)
        assert not check("How do I stop losing count?")
        assert not check("What sets it off?")
        assert not check("I'm trying to keep count and I keep losing it.")


# --------------------------- formed as a question (Kasra, Dec 4 2026)

# Kasra's live screenshot (Dec 4 2026): the shape pick stood on
# Question, and the generation returned a main hook and two
# runner-ups that were plain statements in statement order with a
# question mark hung on the end — none of them formed as a question.
# (The two "racing" witnesses stand softened to "trying" since the
# Dec 15 2026 softening round, so form stays their only defect.)
WITNESSED_STATEMENT_QUESTIONS = [
    "I'm trying to talk after lunch before thoughts slip away?",
    "I'm trying to talk, not type, before my thoughts vanish?",
    "I'm trying to get thoughts out loud before they slip away?",
]
for _line in WITNESSED_STATEMENT_QUESTIONS:
    assert len(_line) <= 60  # inside the cap: form is their only defect
INVERTED_QUESTION = "Queasy at lunch, am I trying to hold words before they hide?"
assert len(INVERTED_QUESTION) == 60  # exactly Kasra's cap, and 12 words
OPENER_QUESTION = "Can I say this thought aloud before it slips away?"


class TestFormedQuestion:
    """A question pick must yield lines FORMED as questions (Kasra's
    order, Dec 4 2026, from his live screenshot above).

    The shape enforcement required a line under a question pick to
    end in "?", and the finished-sentence gate reads punctuation —
    so a declarative statement with a question mark appended passed
    every check while asking nothing. The conviction is lexical,
    the dangling check's kind: a formed question opens with a
    question word or an auxiliary, or turns an auxiliary back on
    its subject inside the line. It is wired only where a question
    is the resolved shape (the picked shape until Dec 16 2026),
    inside the same _line_issues the draft
    loop, the bake-off, the craft correction and the coverage
    correction all enforce — so the runner-ups face it too.

    Since Kasra's Dec 22 2026 order the resolution never
    answers Question, so the check itself is pinned directly
    below and the generation scenarios run under the Statement
    resolution — where the spoken gate refuses a question-marked
    line in its own words and this charge never joins.
    """

    def test_the_check_convicts_the_witnessed_lines(self):
        import ai_service
        check = ai_service._unformed_question_issue
        for line in WITNESSED_STATEMENT_QUESTIONS:
            assert check(line), line

    def test_the_check_spares_formed_questions(self):
        import ai_service
        check = ai_service._unformed_question_issue
        # The inversion carried inside the line (Kasra's settled form).
        assert not check(INVERTED_QUESTION)
        # The opener forms.
        assert not check(OPENER_QUESTION)
        assert not check(COMPLETE_QUESTION)
        assert not check(QUESTION_HOOK)
        assert not check("How do I stop losing count?")
        assert not check("What sets it off?")

    def test_the_check_judges_only_question_marked_lines(self):
        import ai_service
        check = ai_service._unformed_question_issue
        # A statement ending in a period is not this check's
        # business — the shape wiring owns whether a question was
        # owed at all.
        assert not check(HOOK)
        # A question-word tail is a question attempt, however
        # broken: the dangling check owns its charge, not this one.
        assert not check(DANGLING_QUESTION)

    def test_a_statement_resolution_corrects_a_statement_wearing_a_question_mark(
            self, monkeypatch):
        import ai_service
        # Under the Question resolution (Dec 16–22 2026) this
        # scenario pinned the formed-question charge itself; since
        # Kasra's Dec 22 2026 order the resolution is Statement,
        # so the witnessed line is charged by the spoken gate in
        # its own words — the line is a question — and corrected
        # to a statement. The formed-question charge never joins
        # (it belongs to the question shape alone, pinned at its
        # unit seat above and in test_a_statement_pick_never_
        # carries_the_charge below).
        calls = _stub_chat(monkeypatch, [
            _hook_reply(hook_line=WITNESSED_STATEMENT_QUESTIONS[0]),
            _hook_reply(hook_line=STATEMENT_HOOK)])
        out = _run(ai_service.generate_hook_line(
            _hook_project(), QUESTION_STEERING_PROFILE))
        assert out["hook_line"] == STATEMENT_HOOK
        assert len(_draft_calls(calls)) == 2
        assert "hook_line is a question" in str(calls[1]["prompt"])
        assert "wearing a question mark" not in str(calls[1]["prompt"])

    def test_a_statement_resolution_refuses_a_persistent_statement_question(
            self, monkeypatch):
        import ai_service
        _stub_chat(monkeypatch, [
            _hook_reply(hook_line=WITNESSED_STATEMENT_QUESTIONS[0]),
            _hook_reply(hook_line=WITNESSED_STATEMENT_QUESTIONS[0]),
            _hook_reply(hook_line=WITNESSED_STATEMENT_QUESTIONS[0])])
        with pytest.raises(RuntimeError):
            _run(ai_service.generate_hook_line(
                _hook_project(), QUESTION_STEERING_PROFILE))

    def test_an_inverted_question_is_corrected_to_a_statement(self, monkeypatch):
        import ai_service
        # A formed question passed first try under the Question
        # resolution; under the Statement resolution (Dec 22
        # 2026) formed or not, a question reply is corrected to
        # a statement. The check's own sparing of the inverted
        # form stands at its unit seat above.
        calls = _stub_chat(monkeypatch, [
            _hook_reply(hook_line=INVERTED_QUESTION),
            _hook_reply(hook_line=STATEMENT_HOOK)])
        out = _run(ai_service.generate_hook_line(
            _hook_project(), QUESTION_STEERING_PROFILE))
        assert out["hook_line"] == STATEMENT_HOOK
        assert len(_draft_calls(calls)) == 2

    def test_a_statement_pick_never_carries_the_charge(self, monkeypatch):
        import ai_service
        # Under a statement pick the spoken gate refuses a
        # question-marked line in its own words; the formed-question
        # charge belongs to the question pick alone and never joins
        # the correction.
        calls = _stub_chat(monkeypatch, [
            _hook_reply(hook_line=WITNESSED_STATEMENT_QUESTIONS[0]),
            _hook_reply(hook_line=HOOK)])
        out = _run(ai_service.generate_hook_line(
            _statement_project(), STEERING_PROFILE))
        assert out["hook_line"] == HOOK
        assert len(_draft_calls(calls)) == 2
        assert "wearing a question mark" not in str(calls[1]["prompt"])

    def test_the_runner_ups_face_the_same_conviction(self, monkeypatch):
        import ai_service
        # The runner-ups come from the bake-off, whose candidates
        # are filtered by the same _line_issues. Under the
        # Question resolution (Dec 16–22 2026) the witnessed
        # statement-question was convicted and the formed
        # inverted question stood as a swap; under the Statement
        # resolution (Dec 22 2026) both question-formed
        # candidates are convicted by the same filter the draft
        # faces, and neither ships.
        _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(hook_line=STATEMENT_HOOK),
            "Creative plan hook candidates": {"hooks": [
                WITNESSED_STATEMENT_QUESTIONS[0], INVERTED_QUESTION]},
        })
        out = _run(ai_service.generate_hook_line(
            _hook_project(), QUESTION_STEERING_PROFILE))
        shipped = [out["hook_line"], *out["hook_alternates"]]
        assert out["hook_line"] == STATEMENT_HOOK
        assert WITNESSED_STATEMENT_QUESTIONS[0] not in shipped
        assert INVERTED_QUESTION not in shipped

    def test_the_question_steering_demands_a_formed_question(self):
        import ai_service
        # The question shape's steering line carries ADR 0249's
        # demand in prompt form. From Dec 16 to Dec 22 2026 it
        # served in the generation prompt through the resolution;
        # since Kasra's Dec 22 2026 order no standing picks
        # resolve Question, so the line serves only where a
        # question shape is handed in — pinned here at its seat.
        line = ai_service._shape_steering_line("question")
        assert "SHAPE: a question" in line
        assert "FORMED as a question" in line


# --------------------------------------------------------- handheld only

class TestHandheldOnly:
    """Hook + CTA shoots handheld selfie only (ADR 0252, Kasra's
    ruling): the page's clips are short, and a selfie framing is more
    engaging than a zoomed-out environment, so the surface carries
    no camera choice at all. The forcing follows ADR 0246's
    voice_mode precedent — the submit path and the hook chain treat
    a hook_cta project as handheld whatever its row still stores,
    and the stored value is NOT rewritten: a row that somehow holds
    'fixed' (created before the ruling, or written by another
    client) renders handheld and reads back exactly as stored."""

    def test_a_stored_fixed_hook_renders_handheld(self, api, monkeypatch):
        from models import GenerateHookRequest
        project = TestGenerateHook()._ready(
            api, monkeypatch, "Handheld Stored Fixed", camera_setup="fixed")
        calls = _mock_submit(api, monkeypatch)
        _silence_poster(api, monkeypatch)
        generation = _run(api.generate_hook_cta(
            project["id"], GenerateHookRequest(), ANON))
        prompt = calls[0]["prompt"]
        assert "HANDHELD SELFIE" in prompt
        assert "Fixed camera: a stationary phone" not in prompt
        row = _run(api._fetch_one(
            "SELECT camera_setup FROM generations WHERE id = ?",
            (generation["id"],)))
        assert row["camera_setup"] == "handheld"
        # The stored pick is not rewritten by the forcing.
        stored = _run(api.get_studio_project(project["id"], ANON))
        assert stored["camera_setup"] == "fixed"

    def test_the_hook_line_is_written_for_a_handheld_camera(
            self, api, monkeypatch):
        """The hook write itself: a stored-fixed row's hook prompt
        carries no FIXED CAMERA block, because the working copy the
        endpoint hands the model is already handheld — the fixed
        indoor restatement never engages on this surface."""
        import ai_service
        from models import GenerateHookLineRequest
        project, _profile_row = _hook_cta(
            api, "Handheld Hook Write", camera_setup="fixed")
        seen = {}

        async def fake_hook_line(project_arg, profile):
            seen["camera_setup"] = project_arg.get("camera_setup")
            return {
                "hook_line": "I'm trying to clear my head before bed.",
                "hook_action": "Jerks upright, both hands flying up.",
                "closing_action": "Leans in, holding the look.",
                "location": "A quiet bedroom in the evening",
            }

        monkeypatch.setattr(ai_service, "generate_hook_line", fake_hook_line)
        out = _run(api.generate_hook_cta_hook(
            project["id"], GenerateHookLineRequest(), ANON))
        assert seen["camera_setup"] == "handheld"
        assert out["strategy"]["camera_setup"] == "handheld"
        stored = _run(api.get_studio_project(project["id"], ANON))
        assert stored["camera_setup"] == "fixed"


# ------------------------------------------------- history names the surface

class TestHistoryNamesTheSurface:
    """History shows every video in one layout (ADR 0253): the card
    is shared, but until the list payload named the project's
    surface it could not tell a hook render from a wizard render —
    the invisibility behind the hook card's one real divergence,
    its draft link walking into the wrong page. The list now
    carries project_surface beside project_kind: "hook_cta" for a
    hook render, "" for a wizard render (and for a row whose
    project is gone)."""

    def test_history_rows_carry_the_project_surface(self, api, monkeypatch):
        from models import CreateStudioProjectRequest, GenerateHookRequest
        project = TestGenerateHook()._ready(api, monkeypatch, "History Surface")
        _mock_submit(api, monkeypatch)
        _silence_poster(api, monkeypatch)
        generation = _run(api.generate_hook_cta(
            project["id"], GenerateHookRequest(), ANON))
        profile = _profile(api, "History Surface Wizard")
        wizard = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
            brand_profile_id=profile["id"]), user_id=ANON))
        _run(api._execute(
            "INSERT INTO generations"
            " (id, user_id, studio_project_id, brand_profile_id, status, created_at)"
            " VALUES (?, ?, ?, ?, 'completed', '2026-11-21T00:00:00Z')",
            ("history-surface-wizard", ANON, wizard["id"], profile["id"])))
        history = _run(api.generation_history(user_id=ANON))
        by_id = {g["id"]: g for g in history["generations"]}
        assert by_id[generation["id"]]["project_surface"] == "hook_cta"
        assert by_id[generation["id"]]["project_kind"] == "video"
        assert by_id["history-surface-wizard"]["project_surface"] == ""


# ------------------------------------------------------- caption preview

PREVIEW_CAPTION = (
    "I quit replaying the whole day in my head and said it out loud instead — you?"
)
assert 50 <= len(PREVIEW_CAPTION) <= 80 and PREVIEW_CAPTION.endswith("?")


def _stub_caption_preview(api, monkeypatch, caption=PREVIEW_CAPTION, seen=None):
    async def fake_preview(project, profile):
        if seen is not None:
            seen.append(project)
        return {"caption": caption}

    monkeypatch.setattr(api.ai_service, "generate_caption_preview", fake_preview)


class TestCaptionPreviewEndpoint:
    """ADR 0353: the caption can be previewed from the hook line as
    soon as one exists — one model call, nothing written. The frozen
    kit still arrives with the finished render exactly as before."""

    def test_preview_answers_from_the_hook_and_writes_nothing(self, api, monkeypatch):
        project, _ = _hook_cta(api, "Preview Writes Nothing")
        _write_hook(api, project["id"], monkeypatch)
        seen = []
        _stub_caption_preview(api, monkeypatch, seen=seen)
        before = _run(api._fetch_one(
            "SELECT * FROM studio_projects WHERE id = ?", (project["id"],)))
        out = _run(api.preview_hook_cta_caption(project["id"], ANON))
        assert out == {"caption": PREVIEW_CAPTION, "char_count": len(PREVIEW_CAPTION)}
        # The preview was written from the row's own hook line.
        assert seen and seen[0].get("hook_line") == HOOK
        # Nothing is written early: the project row is untouched and
        # no generation — the row a post kit hangs from — exists.
        after = _run(api._fetch_one(
            "SELECT * FROM studio_projects WHERE id = ?", (project["id"],)))
        assert after == before
        count = _run(api._fetch_one(
            "SELECT COUNT(*) AS n FROM generations WHERE studio_project_id = ?",
            (project["id"],)))
        assert count["n"] == 0

    def test_preview_refuses_before_a_hook_exists(self, api, monkeypatch):
        project, _ = _hook_cta(api, "Preview No Hook")
        _stub_caption_preview(api, monkeypatch)
        with pytest.raises(HTTPException) as exc:
            _run(api.preview_hook_cta_caption(project["id"], ANON))
        assert exc.value.status_code == 409
        assert "hook" in exc.value.detail.lower()

    def test_preview_refuses_a_wizard_project(self, api, monkeypatch):
        from models import CreateStudioProjectRequest
        profile = _profile(api, "Preview Wizard Refusal")
        wizard = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
            brand_profile_id=profile["id"]), user_id=ANON))
        _stub_caption_preview(api, monkeypatch)
        with pytest.raises(HTTPException) as exc:
            _run(api.preview_hook_cta_caption(wizard["id"], ANON))
        assert exc.value.status_code == 400
        assert "Create Video" in exc.value.detail

    def test_preview_failure_is_loud(self, api, monkeypatch):
        project, _ = _hook_cta(api, "Preview Loud Failure")
        _write_hook(api, project["id"], monkeypatch)

        async def boom_preview(project, profile):
            raise RuntimeError("model said no")

        monkeypatch.setattr(api.ai_service, "generate_caption_preview", boom_preview)
        with pytest.raises(HTTPException) as exc:
            _run(api.preview_hook_cta_caption(project["id"], ANON))
        assert exc.value.status_code == 502


# ------------------------------------------------- crossed direction pair

class TestCrossedDirectionPair:
    """Kasra's live bug (Nov 29 2026): the newest HookSnap render's Plan
    context showed LOCATION "Navy joggers and tee" — the wardrobe pick
    sitting in the location field, no wardrobe anywhere, and the clip
    itself a tight close-up against a blank wall.

    The chain, traced: a wardrobe pick autosaves as visual_direction
    alone, and the studio PATCH's Location mirror (ADR 0090) treats an
    incoming visual_direction as a Location edit — split_location keeps
    the outfit whole (it carries no light/time words) and the mirror
    writes it into the location column too. Hook generation then built
    the scene from the crossed row (location = outfit, wardrobe = the
    same outfit), the submit rebound scene.location from the row, the
    render guard reconciled the strategy TO the outfit as the plan's
    Location, and the generation row stored it — while no wardrobe
    column existed anywhere for the outfit to stand in as clothing.

    The pair is uncrossed where HookSnap builds and submits its scene
    (scene_consistency.uncross_direction_pair): the location seat must
    hold a place and the wardrobe seat an outfit, a plainly crossed
    pair is swapped back whole, an outfit restated in both seats (the
    mirror) leaves the location seat empty for the hook call's own
    place, and the generation row now stores the wardrobe beside the
    location so History can show each in its own row.
    """

    OUTFIT = "Navy joggers and tee"
    PLACE = "Garden bench"
    CLEAN_OUTFIT = "Plain charcoal t-shirt"

    # -- the pure pair guard -------------------------------------------

    def test_names_place_reads_the_codebase_vocabulary(self):
        import scene_consistency
        assert scene_consistency.names_place("Garden bench")
        assert scene_consistency.names_place("Home gym")
        assert scene_consistency.names_place("A quiet bedroom in the evening")
        assert not scene_consistency.names_place("Navy joggers and tee")
        assert not scene_consistency.names_place("Simple white gym shirt")
        assert not scene_consistency.names_place("")

    def test_a_mirrored_outfit_leaves_the_location_seat_empty(self):
        import scene_consistency
        # The PATCH mirror's signature: both seats hold the outfit.
        location, wardrobe, changed = scene_consistency.uncross_direction_pair(
            self.OUTFIT, self.OUTFIT)
        assert changed
        assert location == ""
        assert wardrobe == self.OUTFIT

    def test_a_plainly_crossed_pair_swaps_back_whole(self):
        import scene_consistency
        location, wardrobe, changed = scene_consistency.uncross_direction_pair(
            self.OUTFIT, self.PLACE)
        assert changed
        assert location == self.PLACE
        assert wardrobe == self.OUTFIT

    def test_an_outfit_alone_in_the_location_seat_moves_to_its_own(self):
        import scene_consistency
        location, wardrobe, changed = scene_consistency.uncross_direction_pair(
            self.OUTFIT, "")
        assert changed
        assert location == ""
        assert wardrobe == self.OUTFIT

    def test_a_mirrored_place_empties_the_wardrobe_seat(self):
        import scene_consistency
        # A location-only save mirrors the place into visual_direction:
        # the wardrobe seat then holds the place, not an outfit.
        location, wardrobe, changed = scene_consistency.uncross_direction_pair(
            self.PLACE, self.PLACE)
        assert changed
        assert location == self.PLACE
        assert wardrobe == ""

    def test_an_uncrossed_pair_is_untouched(self):
        import scene_consistency
        assert scene_consistency.uncross_direction_pair(
            self.PLACE, self.CLEAN_OUTFIT) == (self.PLACE, self.CLEAN_OUTFIT, False)
        assert scene_consistency.uncross_direction_pair(
            "", self.CLEAN_OUTFIT) == ("", self.CLEAN_OUTFIT, False)
        assert scene_consistency.uncross_direction_pair(
            self.PLACE, "") == (self.PLACE, "", False)

    # -- the seat itself, driven through the real PATCH -----------------

    def _cross_the_row(self, api, project):
        """Save the wardrobe pick the way the page autosaves it — and
        pin the crossing it causes on the project row, as evidence of
        the seat the generation guard now has to undo."""
        from models import UpdateStudioProjectRequest
        _run(api.update_studio_project(
            project["id"],
            UpdateStudioProjectRequest(visual_direction=self.OUTFIT), ANON))
        row = _run(api._fetch_one(
            "SELECT location, visual_direction FROM studio_projects WHERE id = ?",
            (project["id"],)))
        assert row["location"] == self.OUTFIT
        assert row["visual_direction"] == self.OUTFIT
        return row

    # -- hook generation -------------------------------------------------

    def _stored_scene(self, api, project_id):
        row = _run(api._fetch_one(
            "SELECT location, strategy FROM studio_projects WHERE id = ?",
            (project_id,)))
        strategy = row["strategy"]
        if isinstance(strategy, str):
            strategy = json.loads(strategy)
        return row, strategy["scene"]

    def test_hook_generation_uncrosses_a_crossed_row(self, api, monkeypatch):
        project, _ = _hook_cta(api, "Crossed Hook")
        self._cross_the_row(api, project)
        _write_hook(api, project["id"], monkeypatch,
                    reply={"location": self.PLACE})
        row, scene = self._stored_scene(api, project["id"])
        # The uncross claims stand whole (place in the place seat,
        # outfit in the wardrobe seat, the crossed value never
        # stored back); since the Location–Moment sync (Nov 30
        # 2026) the place the scene and the row carry is the
        # RESOLVED one — the hook call's place qualified by the
        # standing moment ("Winding down after work").
        assert scene["location"] == "Garden bench after work"
        assert scene["wardrobe"] == self.OUTFIT
        # The crossed value is never stored back: the row's location
        # heals to the place the hook call itself named, resolved.
        assert row["location"] == "Garden bench after work"

    def test_hook_generation_keeps_an_uncrossed_pair_as_before(self, api, monkeypatch):
        project, _ = _hook_cta(api, "Uncrossed Hook")
        _run(api._execute(
            "UPDATE studio_projects SET location = ?, visual_direction = ? WHERE id = ?",
            (self.PLACE, self.CLEAN_OUTFIT, project["id"])))
        _write_hook(api, project["id"], monkeypatch,
                    reply={"location": "A quiet bedroom in the evening"})
        row, scene = self._stored_scene(api, project["id"])
        # The pair stands uncrossed, as it always has — the
        # wardrobe seat keeps the outfit. The place seat changed
        # hands on Dec 8 2026 (evening, Kasra's order removing
        # the Location pick): the saved place in the location
        # column was the legacy pick's storage and ruled as the
        # pick, winning over the hook call's own; the pick is
        # gone, so the stored place rules nothing and the hook
        # call's own place leads. The winning place is stored
        # and shown RESOLVED — qualified by the standing moment
        # ("Winding down after work"), as the Location–Moment
        # sync (Nov 30 2026) settled.
        assert scene["location"] == "A quiet bedroom after work"
        assert scene["wardrobe"] == self.CLEAN_OUTFIT
        assert row["location"] == "A quiet bedroom after work"

    # -- the render: storage, prompt, History ----------------------------

    def test_the_render_stores_prompts_and_shows_the_uncrossed_pair(self, api, monkeypatch):
        from models import GenerateHookRequest
        # This pin's subject is the uncrossed pair reaching the
        # prompt, not the opening angle: since Nov 29 2026 each
        # HookSnap generation rolls its angle, which varies the
        # framed shot's length and the fit scale the pair is measured
        # against. Pin the roll to the shortest framing; the angle
        # itself is pinned in test_hook_opening_angle.py.
        import generation_planning as gp
        monkeypatch.setattr(
            gp, "pick_hook_opening_angle", lambda: "straight-on")
        project, _ = _hook_cta(api, "Crossed Render")
        self._cross_the_row(api, project)
        # The hook line names no place of its own: the fixture's
        # default line reads as set indoors, and the render guard
        # would rightly refuse it against an outdoor bench.
        _write_hook(api, project["id"], monkeypatch,
                    reply={"location": self.PLACE,
                           "hook_line": "I'm trying to name this tight "
                                        "feeling before it slips away."})
        _attach_face(api, project)
        calls = _mock_submit(api, monkeypatch)
        _silence_poster(api, monkeypatch)
        generation = _run(api.generate_hook_cta(
            project["id"], GenerateHookRequest(), ANON))
        row = _run(api._fetch_one(
            "SELECT location, wardrobe FROM generations WHERE id = ?",
            (generation["id"],)))
        # The stored place may carry the strategy normalization's
        # sentence period; the contract is the place itself.
        assert row["location"].rstrip(".") == self.PLACE
        assert row["wardrobe"] == self.OUTFIT
        prompt = calls[0]["prompt"]
        assert len(prompt) <= 4090
        where_lines = [line for line in prompt.splitlines() if "WHERE" in line]
        assert where_lines and any(self.PLACE in line for line in where_lines)
        assert not any(self.OUTFIT in line for line in where_lines)
        # The outfit reaches the render as the exact-wardrobe
        # requirement (Nov 30 2026): the pick stated verbatim as
        # what she wears — the carrier clipped absolute, so it
        # stands whole at this ceiling where the fit walk can
        # squeeze the scene lock's own copy of the line.
        assert f"she wears {self.OUTFIT}" in prompt
        # The framing shows the outfit: the hook's start-wide waist-up
        # ask, with the place visible around her.
        assert "waist up" in prompt
        assert "place visible around her" in prompt
        history = _run(api.generation_history(user_id=ANON))
        mine = [g for g in history["generations"] if g["id"] == generation["id"]]
        assert mine and mine[0]["location"].rstrip(".") == self.PLACE
        assert mine[0]["wardrobe"] == self.OUTFIT

    # -- a wardrobe re-pick after the hook was written -------------------

    SAGE = "Soft sage crewneck"

    def test_a_wardrobe_repick_after_generation_reaches_the_render(
            self, api, monkeypatch):
        """Kasra's render fault (Nov 30 2026): the page showed the
        pick "Soft sage crewneck" and the render wore black. The
        submit rebind refreshed the scene's place from the row's
        current pair but discarded the pair's wardrobe seat, so
        the render wore whatever outfit stood in the strategy
        when the hook line was generated — a re-pick after that
        moment never reached the model. The rebind now takes the
        row's current outfit the same way it takes its place."""
        import generation_planning as gp
        monkeypatch.setattr(
            gp, "pick_hook_opening_angle", lambda: "straight-on")
        project, _ = _hook_cta(api, "Repicked Wardrobe Render")
        _run(api._execute(
            "UPDATE studio_projects SET location = ?, visual_direction = ? "
            "WHERE id = ?",
            (self.PLACE, self.CLEAN_OUTFIT, project["id"])))
        _write_hook(api, project["id"], monkeypatch,
                    reply={"location": self.PLACE,
                           "hook_line": "I'm trying to name this tight "
                                        "feeling before it slips away."})
        _row, scene = self._stored_scene(api, project["id"])
        assert scene["wardrobe"] == self.CLEAN_OUTFIT
        # The re-pick: an uncrossed pair — the place in its seat,
        # the new outfit in its own.
        _run(api._execute(
            "UPDATE studio_projects SET visual_direction = ? WHERE id = ?",
            (self.SAGE, project["id"])))
        _attach_face(api, project)
        calls = _mock_submit(api, monkeypatch)
        _silence_poster(api, monkeypatch)
        from models import GenerateHookRequest
        generation = _run(api.generate_hook_cta(
            project["id"], GenerateHookRequest(), ANON))
        prompt = calls[0]["prompt"]
        assert f"she wears {self.SAGE}" in prompt
        assert self.CLEAN_OUTFIT not in prompt
        row = _run(api._fetch_one(
            "SELECT wardrobe FROM generations WHERE id = ?",
            (generation["id"],)))
        assert row["wardrobe"] == self.SAGE
