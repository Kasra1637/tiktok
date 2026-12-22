"""The four-stop unification (Nov 27 2026, Kasra's rule).

Every fixed setting toggle carries exactly four real, functional
choices. The new stops under test:

  * Shape gains "command" — the hook as a direct imperative dare,
    steered and enforced on the same path as question/statement.
  * Opening gains "reaction" — the hook opens on the presenter's
    facial reaction, in the same steering block as action/feeling.
  * Camera gains "auto" (resolves per angle at generation, else
    handheld) and "walking" (a selfie take while the presenter
    walks), wired through the plan/strategy/prompt chain. Fixed
    stays indoor-only exactly as before.
  * Voice gains "auto" (talking unless the angle/profile carries a
    silent direction). A further stop, "voiceover", was added the
    same day and removed again hours later at Kasra's order
    (TikTok itself offers a voiceover) — Voice stands on three
    stops, and the legacy heal for projects still stored with the
    dead value is pinned at the bottom of this file.

The App's choice removal (Nov 28 2026, Kasra's order — "REMOVE
App's choice AS SELECTION FOR TOGGLES"): the "auto" stop the
four-stop round added to Voice, Camera, Shape and Opening, the
tone's empty stop and the Focus "Let the app choose" stop are
all removed as selections. Every toggle opens on a real pick:
Voice stands on two stops (Character talks / Character stays
silent — both real, no third invented), Camera, Shape and
Opening on three, Tone on three. A project still stored with a
removed value heals on read to the first standing pick — the
voiceover heal's pattern — and the removed values no longer
save. The heals and refusals are pinned at the bottom of this
file (TestAppsChoiceRemoval).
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
COMMAND_HOOK = "Try naming the tight feeling before it slips away tonight."
assert len(HOOK.split()) == 12
assert len(COMMAND_HOOK.split()) <= 12


@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-fourstop-")
    os.environ.pop("TURSO_DATABASE_URL", None)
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
        profile_id=profile["id"], payload=ApproveAppProfileRequest(), user_id=ANON))
    return profile


def _hook_cta(api, name):
    from models import CreateHookCtaProjectRequest
    profile = _profile(api, name)
    project = _run(api.create_hook_cta_project(payload=CreateHookCtaProjectRequest(
        brand_profile_id=profile["id"],
    ), user_id=ANON))
    return project, profile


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
    return [c for c in calls if c.get("context") == "Hook line"]


def _hook_reply(**overrides):
    reply = {
        "hook_line": HOOK,
        "hook_action": "Jerks upright in her chair, both hands flying up as the thought lands.",
        "closing_action": "Leans in, eyebrows up, holding the look straight at the camera.",
        "location": "A quiet bedroom in the evening",
    }
    reply.update(overrides)
    return reply


def _plan_reply():
    return {
        "hook_line": "Naming the feeling never worked.",
        "script": (
            "The suggestions helped me find the words for what I was "
            "feeling. I understood myself better after speaking the "
            "entry, and my chest felt lighter."),
        "beat_timeline": [
            {"start": 0, "end": 3, "label": "hook",
             "text": "Naming the feeling never worked."},
            {"start": 3, "end": 15, "label": "middle", "text": "script"},
        ],
        "visual_direction": "A person reflecting at their desk.",
        "demo_brief": "Record the emotion suggestions.",
        "voice_direction": "Conversational.",
        "sound_direction": "Voice only.",
        "claims_used": [],
    }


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


# ------------------------------------------------------------ the sets

class TestTheSetsCarryFourStops:
    def test_shape_opening_camera_voice_sets(self):
        import ai_service
        import generation_planning
        import server
        # The App's choice removal (Nov 28 2026, Kasra's order):
        # the "auto" stop is gone from every set — Shape, Opening
        # and Camera stand on their three real picks, and Voice
        # on its two (Kasra was told Voice drops to two and did
        # not object; no third stop is invented to fill a range).
        # The Walking removal (Dec 2 2026, Kasra's order): Camera
        # drops to its two real setups, handheld and fixed — no
        # replacement stop is invented for walking either.
        assert ai_service.HOOK_SHAPE_PICKS == ("question", "statement", "command")
        assert ai_service.HOOK_OPENING_PICKS == ("action", "feeling", "reaction")
        assert generation_planning.CAMERA_SETUPS == ("handheld", "fixed")
        assert server.VOICE_MODES == ("talking", "silent")


# ------------------------------------------------------- shape: command

class TestCommandShape:
    def test_the_steering_block_carries_the_command_instruction(self):
        # Since Dec 16 2026 the shape is the app's resolution,
        # not a pick: Command is stood up by Bold energy (the
        # stored "command" value a row may still carry is
        # inert), so the fixture stands the energy that
        # resolves it.
        import ai_service
        block = ai_service._hook_steering_block(
            _hook_project(energy="bold"), PROFILE_FACTS)
        assert "SHAPE: a command" in block
        assert "imperative" in block
        assert "dare" in block

    def test_a_command_pick_normalizes_and_unknown_heals_to_the_first_pick(self):
        import ai_service
        assert ai_service._hook_shape_pick({"hook_shape": "command"}) == "command"
        # The App's choice removal (Nov 28 2026): the removed
        # "auto" — and anything unknown — reads as the first
        # standing pick, the voiceover heal's pattern, so a row
        # still stored with the dead value stands on Question.
        assert ai_service._hook_shape_pick({"hook_shape": "bogus"}) == "question"
        assert ai_service._hook_shape_pick({"hook_shape": "auto"}) == "question"
        assert ai_service._hook_shape_pick({}) == "question"

    def test_a_first_person_reply_is_charged_and_corrected(self, monkeypatch):
        import ai_service
        calls = _stub_chat(monkeypatch, [
            _hook_reply(hook_line=HOOK),
            _hook_reply(hook_line=COMMAND_HOOK),
        ])
        out = _run(ai_service.generate_hook_line(
            _hook_project(energy="bold"), PROFILE_FACTS))
        drafts = _draft_calls(calls)
        assert "SHAPE: a command" in drafts[0]["prompt"]
        assert len(drafts) == 2
        assert "command hook" in str(drafts[1])
        assert out["hook_line"] == COMMAND_HOOK

    def test_a_command_reply_passes_the_gate_in_one_draft(self, monkeypatch):
        import ai_service
        calls = _stub_chat(monkeypatch, [_hook_reply(hook_line=COMMAND_HOOK)])
        out = _run(ai_service.generate_hook_line(
            _hook_project(hook_shape="command"), PROFILE_FACTS))
        assert out["hook_line"] == COMMAND_HOOK
        assert len(_draft_calls(calls)) == 1

    def test_the_rewrite_carries_the_command_steering(self, monkeypatch):
        import ai_service
        calls = _stub_chat(monkeypatch, [
            {"hook_line": COMMAND_HOOK},
        ])
        out = _run(ai_service.rewrite_hook_line(
            PROFILE_FACTS, None, HOOK, hook_shape="command"))
        assert out == COMMAND_HOOK
        assert "command hook" in calls[0]["prompt"]


# ----------------------------------------------------- opening: reaction

class TestReactionOpening:
    def test_the_steering_block_carries_the_reaction_instruction(self):
        import ai_service
        block = ai_service._hook_steering_block(
            _hook_project(hook_opening="reaction"), PROFILE_FACTS)
        assert "OPENING: reaction" in block
        assert "face" in block

    def test_the_hook_prompt_carries_the_reaction_pick(self, monkeypatch):
        import ai_service
        # The fixture stands on the Statement shape pick: since
        # the App's choice removal (Nov 28 2026) an unpicked shape
        # stands on Question, whose gate would charge this test's
        # statement reply — the shape is not this test's subject.
        calls = _stub_chat(monkeypatch, [_hook_reply()])
        _run(ai_service.generate_hook_line(
            _hook_project(hook_opening="reaction", hook_shape="statement"),
            PROFILE_FACTS))
        assert "OPENING: reaction" in calls[0]["prompt"]
        assert ai_service._hook_opening_pick({"hook_opening": "reaction"}) == "reaction"


# ------------------------------------------------------------- camera

class TestCameraResolution:
    def test_auto_resolves_to_handheld_without_an_angle_direction(self):
        import generation_planning
        assert generation_planning.resolve_camera_setup("auto") == "handheld"
        assert generation_planning.resolve_camera_setup("") == "handheld"
        assert generation_planning.resolve_camera_setup(None) == "handheld"

    def test_the_removed_auto_pick_heals_to_handheld_even_with_an_angle(self):
        # The App's choice removal (Nov 28 2026): "auto" resolved
        # per angle while the stop stood — the angle's own setup
        # won. The stop is gone, so the dead value heals flat to
        # the first standing pick, Handheld selfie (auto's own
        # fallback), and an angle direction no longer overrides
        # it. Named difference: a project still stored "auto"
        # whose angle carries its own setup now renders handheld
        # instead of the angle's setup.
        import generation_planning
        angle = {"camera_setup": "fixed"}
        assert generation_planning.resolve_camera_setup("auto", angle) == "handheld"
        angle = {"camera_setup": "walking"}
        assert generation_planning.resolve_camera_setup("auto", angle) == "handheld"

    def test_explicit_picks_resolve_to_themselves(self):
        import generation_planning
        for pick in ("handheld", "fixed"):
            assert generation_planning.resolve_camera_setup(pick) == pick
            assert generation_planning.resolve_camera_setup(
                pick, {"camera_setup": "fixed"}) == pick

    def test_the_removed_walking_pick_heals_to_handheld(self):
        # The Walking removal (Dec 2 2026, Kasra's order): the
        # stop is gone from the pick, so a project still stored
        # "walking" resolves to handheld — the first standing
        # pick — the same flat heal the removed "auto" got.
        import generation_planning
        assert generation_planning.resolve_camera_setup("walking") == "handheld"
        assert generation_planning.resolve_camera_setup(
            "walking", {"camera_setup": "fixed"}) == "handheld"

    def test_normalize_strategy_accepts_walking_and_refuses_auto(self):
        import ai_strategy
        strategy = ai_strategy.normalize_strategy({"camera_setup": "walking"})
        assert strategy["camera_setup"] == "walking"
        with pytest.raises(ValueError, match="handheld, walking or fixed"):
            ai_strategy.normalize_strategy({"camera_setup": "auto"})

    def test_walking_starting_shot_and_camera_move(self):
        import generation_planning
        shot = generation_planning.starting_shot("walking")
        assert "Walking selfie" in shot
        move = generation_planning.camera_move_section(
            {"camera_setup": "walking",
             "camera_beat": {"direction": "right", "gesture": ""}})
        assert "Walking selfie for the whole take" in move
        # Fixed is untouched by the new stops.
        assert generation_planning.starting_shot("fixed") == (
            generation_planning.FIXED_STARTING_SHOT)

    def test_the_two_section_schema_writes_a_walking_middle(self):
        import ai_strategy
        schema = ai_strategy._two_section_schema(10, "walking")
        assert "while walking steadily through the scene" in schema
        fixed_schema = ai_strategy._two_section_schema(10, "fixed")
        assert "while walking" not in fixed_schema

    def test_the_plan_prompt_heals_the_removed_walking_pick(self, monkeypatch):
        # The Walking removal (Dec 2 2026): a caller still
        # carrying the removed pick gets the handheld plan —
        # the heal resolves it before a word is written, so no
        # walking rule stands in the prompt. (The walking
        # machinery itself stands for legacy strategies, pinned
        # by the starting-shot and schema tests above.)
        import ai_service
        calls = _stub_chat(monkeypatch, [_plan_reply() for _ in range(6)])
        _run(ai_service.generate_creative_plan(
            PROFILE_FACTS, {}, camera_setup="walking"))
        prompt = calls[0]["prompt"]
        assert "WALKING:" not in prompt
        assert "SELFIE:" in prompt

    def test_the_plan_prompt_resolves_auto_before_writing(self, monkeypatch):
        import ai_service
        calls = _stub_chat(monkeypatch, [_plan_reply() for _ in range(6)])
        _run(ai_service.generate_creative_plan(
            PROFILE_FACTS, {}, camera_setup="auto"))
        prompt = calls[0]["prompt"]
        # Resolved to handheld: the selfie rule stands, no walking or
        # fixed rule is written for the pick itself.
        assert "WALKING:" not in prompt
        assert "SELFIE:" in prompt


# -------------------------------------------------------------- voice

class TestVoiceResolution:
    def test_auto_talks_without_a_silent_direction(self, api):
        assert api.resolve_voice_mode("auto") == "talking"
        assert api.resolve_voice_mode("") == "talking"
        assert api.resolve_voice_mode(None) == "talking"
        assert api.resolve_voice_mode("bogus") == "talking"

    def test_the_removed_auto_pick_heals_to_talking_over_a_silent_direction(self, api):
        # The App's choice removal (Nov 28 2026): while the stop
        # stood, "auto" delegated — an angle or profile carrying
        # a silent direction resolved the render silent. The stop
        # is gone, so the dead value heals flat to the first
        # standing pick, talking, the voiceover heal's pattern.
        # Named difference: a project still stored "auto" whose
        # angle or profile carries a silent direction now talks;
        # only the founder's explicit silent pick renders silent.
        assert api.resolve_voice_mode(
            "auto", angle={"voice_delivery": "silent"}) == "talking"
        assert api.resolve_voice_mode(
            "auto", profile={"voice_mode": "silent"}) == "talking"

    def test_explicit_picks_resolve_to_themselves(self, api):
        for pick in ("talking", "silent"):
            assert api.resolve_voice_mode(pick) == pick
            assert api.resolve_voice_mode(
                pick, angle={"voice_delivery": "silent"}) == pick

    def test_the_removed_voiceover_pick_heals_to_talking(self, api):
        # The legacy heal (Nov 27 2026): a stored "voiceover" from
        # the hours the stop stood resolves to talking — voice on
        # is the closest standing behavior — even over a silent
        # direction, and never to the dead value itself.
        assert api.resolve_voice_mode("voiceover") == "talking"
        assert api.resolve_voice_mode(
            "voiceover", angle={"voice_delivery": "silent"}) == "talking"


# ------------------------------------------------------ API validation

class TestPickValidation:
    def test_the_new_voice_stops_save(self, api):
        from models import UpdateStudioProjectRequest
        project, _ = _hook_cta(api, "Four Stop Voice Saves")
        for value in ("talking", "silent"):
            out = _run(api.update_studio_project(
                project["id"], UpdateStudioProjectRequest(voice_mode=value), ANON))
            assert out["voice_mode"] == value

    def test_the_removed_auto_voice_stop_no_longer_saves(self, api):
        # The App's choice removal (Nov 28 2026): the dead value
        # is refused at the API like the removed voiceover stop —
        # only a row already stored with it heals.
        from models import UpdateStudioProjectRequest
        project, _ = _hook_cta(api, "Auto Voice No Longer Saves")
        with pytest.raises(HTTPException) as exc:
            _run(api.update_studio_project(
                project["id"], UpdateStudioProjectRequest(voice_mode="auto"), ANON))
        assert exc.value.status_code == 400
        assert "auto" not in exc.value.detail

    def test_the_removed_voiceover_stop_no_longer_saves(self, api):
        # The Voiceover removal (Nov 27 2026): the dead value is
        # refused at the API like any unknown pick — only a row
        # already stored with it heals (pinned at submit below).
        from models import UpdateStudioProjectRequest
        project, _ = _hook_cta(api, "Voiceover No Longer Saves")
        with pytest.raises(HTTPException) as exc:
            _run(api.update_studio_project(
                project["id"], UpdateStudioProjectRequest(voice_mode="voiceover"), ANON))
        assert exc.value.status_code == 400

    def test_an_unknown_voice_value_is_still_refused(self, api):
        from models import UpdateStudioProjectRequest
        project, _ = _hook_cta(api, "Four Stop Voice Refused")
        with pytest.raises(HTTPException) as exc:
            _run(api.update_studio_project(
                project["id"], UpdateStudioProjectRequest(voice_mode="loud"), ANON))
        assert exc.value.status_code == 400
        # The refusal names the standing stops — neither removed
        # stop (voiceover, Nov 27 2026; the app's choice, Nov 28
        # 2026) is among them.
        assert "voiceover" not in exc.value.detail
        assert "app's choice" not in exc.value.detail
        assert "talking" in exc.value.detail

    def test_the_opening_stop_saves_and_a_shape_write_is_inert(self, api):
        # Renamed Dec 16 2026: the Shape stop is no longer a
        # pick. A hook_shape write is still accepted and stored
        # (the tone pattern — old drafts and tastes load whole),
        # but nothing reads it: the serve is the app's
        # resolution of the standing picks, which for this
        # project is Statement — a hook_cta row is born with
        # Cost-first standing, and Cost-first resolves Statement
        # since Kasra's Dec 22 2026 order (Question by the hard
        # rule before it) — never the stored "command". The
        # Opening stop still saves and serves as itself.
        from models import UpdateStudioProjectRequest
        project, _ = _hook_cta(api, "Four Stop Hook Picks Save")
        out = _run(api.update_studio_project(
            project["id"], UpdateStudioProjectRequest(hook_shape="command"), ANON))
        assert out["hook_shape"] == "statement"
        out = _run(api.update_studio_project(
            project["id"], UpdateStudioProjectRequest(hook_opening="reaction"), ANON))
        assert out["hook_opening"] == "reaction"

    def test_a_fresh_wizard_project_opens_on_handheld(self, api):
        # The App's choice removal (Nov 28 2026): a fresh project
        # rests on the first real pick — the create default is
        # handheld now, where the four-stop round's fresh project
        # opened on the app's choice ("auto").
        from models import CreateStudioProjectRequest
        profile = _profile(api, "Four Stop Camera Fresh")
        wizard = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
            brand_profile_id=profile["id"]), user_id=ANON))
        assert wizard["camera_setup"] == "handheld"

    def test_the_camera_stops_save_and_bogus_values_are_refused(self, api):
        from models import CreateStudioProjectRequest, UpdateStudioProjectRequest
        profile = _profile(api, "Four Stop Camera Saves")
        wizard = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
            brand_profile_id=profile["id"]), user_id=ANON))
        for value in ("fixed", "handheld"):
            out = _run(api.update_studio_project(
                wizard["id"], UpdateStudioProjectRequest(camera_setup=value), ANON))
            assert out["camera_setup"] == value
        # The removed "auto" and any bogus value are refused in
        # words at the update path (Nov 28 2026) — the refusal
        # moved there from the request model's Literal, the same
        # seat the other picks' refusals live in. The removed
        # "walking" (Dec 2 2026) is refused the same way: it is
        # a value no control offers any more.
        for value in ("auto", "orbit", "walking"):
            with pytest.raises(HTTPException) as exc:
                _run(api.update_studio_project(
                    wizard["id"], UpdateStudioProjectRequest(camera_setup=value), ANON))
            assert exc.value.status_code == 400

    def test_a_stored_walking_pick_reads_as_handheld(self, api):
        # The read heal (Dec 2 2026): a row stored with the
        # removed walking pick before the removal — or written
        # by an older client — reads as handheld, the first
        # standing pick, the same heal the removed "auto" got.
        from models import CreateStudioProjectRequest
        profile = _profile(api, "Four Stop Camera Heal")
        wizard = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
            brand_profile_id=profile["id"]), user_id=ANON))
        _run(api._execute(
            "UPDATE studio_projects SET camera_setup = 'walking' WHERE id = ?",
            (wizard["id"],)))
        out = _run(api.get_studio_project(wizard["id"], ANON))
        assert out["camera_setup"] == "handheld"


# --------------------------------------- submit: the legacy heal

def _attach_face(api, project):
    from models import now_iso
    face = Path(tempfile.mkdtemp(prefix="tiktok-fourstop-face-")) / "face.png"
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


def _ready_hook(api, monkeypatch, name):
    from models import GenerateHookLineRequest
    project, _ = _hook_cta(api, name)

    async def fake_hook_line(project_arg, profile_arg):
        return _hook_reply()

    monkeypatch.setattr(api.ai_service, "generate_hook_line", fake_hook_line)
    _run(api.generate_hook_cta_hook(
        project["id"], GenerateHookLineRequest(), ANON))
    _attach_face(api, project)
    return project


class TestVoiceSubmit:
    def test_a_stored_voiceover_hook_heals_to_talking_at_submit(
            self, api, monkeypatch):
        # The legacy heal end to end (Nov 27 2026): a project row
        # still stored with the removed "voiceover" stop — written
        # directly here, since the API refuses the value now —
        # reads back as talking, submits as a talking render (its
        # audio request resolves off since Nov 28 2026, when the
        # provider refused the generate_audio field and the catalog
        # stopped claiming it — the field is never sent) with no
        # voiceover direction in the prompt, and its generations
        # row records the RESOLVED mode, never the dead value.
        from models import GenerateHookRequest
        project = _ready_hook(api, monkeypatch, "Legacy Voiceover Heal")
        _run(api._execute(
            "UPDATE studio_projects SET voice_mode = 'voiceover' WHERE id = ?",
            (project["id"],)))
        read = _run(api.get_studio_project(project["id"], ANON))
        assert read["voice_mode"] == "talking"
        calls = _mock_submit(api, monkeypatch)
        _silence_poster(api, monkeypatch)
        generation = _run(api.generate_hook_cta(
            project["id"], GenerateHookRequest(), ANON))
        # The healed talking render's audio request resolves off: since
        # Nov 28 2026 the catalog claims no native audio for HeyGen (the
        # live provider refused the field), so the field is never sent.
        assert calls[0]["generate_audio"] is False
        prompt = calls[0]["prompt"]
        assert "VOICEOVER PERFORMANCE" not in prompt
        assert "SILENT PERFORMANCE" not in prompt
        row = _run(api._fetch_one(
            "SELECT voice_mode FROM generations WHERE id = ?",
            (generation["id"],)))
        assert row["voice_mode"] == "talking"

    def test_a_stored_auto_hook_heals_to_talking_at_submit(self, api, monkeypatch):
        # The App's choice removal (Nov 28 2026): the API refuses
        # "auto" now, so the stored value is written directly, the
        # voiceover heal's test shape — the row reads back as
        # talking and submits as a talking render, and its
        # generations row records the healed mode.
        from models import GenerateHookRequest
        project = _ready_hook(api, monkeypatch, "Stored Auto Submit Heal")
        _run(api._execute(
            "UPDATE studio_projects SET voice_mode = 'auto' WHERE id = ?",
            (project["id"],)))
        read = _run(api.get_studio_project(project["id"], ANON))
        assert read["voice_mode"] == "talking"
        calls = _mock_submit(api, monkeypatch)
        _silence_poster(api, monkeypatch)
        generation = _run(api.generate_hook_cta(
            project["id"], GenerateHookRequest(), ANON))
        # Healed to talking; its audio request resolves off for
        # the same Nov 28 2026 reason as the heal case above.
        assert calls[0]["generate_audio"] is False
        assert "VOICEOVER PERFORMANCE" not in calls[0]["prompt"]
        assert "SILENT PERFORMANCE" not in calls[0]["prompt"]
        row = _run(api._fetch_one(
            "SELECT voice_mode FROM generations WHERE id = ?",
            (generation["id"],)))
        assert row["voice_mode"] == "talking"

    def test_a_silent_hook_records_silent_on_the_row(self, api, monkeypatch):
        from models import GenerateHookRequest, UpdateStudioProjectRequest
        project = _ready_hook(api, monkeypatch, "Four Stop Silent Submit")
        _run(api.update_studio_project(
            project["id"], UpdateStudioProjectRequest(voice_mode="silent"), ANON))
        # This test's subject is the voice pick, not the prompt fit.
        # It used to raise the recorded ceiling to 8,000 for the run:
        # the silent assembly for this fixture landed over the real
        # 4,090 ceiling and the submit seat's backstop (audit finding
        # 19, Dec 10 2026) refused it before the row could be
        # observed. The prompt refit (Dec 11 2026) priced the silent
        # restatement into the builder's fit floors, so the assembly
        # fits the real ceiling and the raise is gone: this test now
        # also stands as proof the fixture's silent submit clears
        # the backstop at the recorded limit.
        calls = _mock_submit(api, monkeypatch)
        _silence_poster(api, monkeypatch)
        generation = _run(api.generate_hook_cta(
            project["id"], GenerateHookRequest(), ANON))
        assert calls[0]["generate_audio"] is False
        row = _run(api._fetch_one(
            "SELECT voice_mode FROM generations WHERE id = ?",
            (generation["id"],)))
        assert row["voice_mode"] == "silent"


# --------------------------------- the App's choice removal (Nov 28 2026)

class TestAppsChoiceRemoval:
    """Kasra's order: "REMOVE App's choice AS SELECTION FOR
    TOGGLES". No toggle offers the stop; a project still stored
    with a removed value heals on read to the first standing
    pick — the voiceover heal's pattern — and the heal never
    rewrites the stored row itself."""

    def test_stored_auto_picks_read_back_as_the_first_real_pick(self, api):
        project, _ = _hook_cta(api, "Removal Read Heal Hook")
        _run(api._execute(
            "UPDATE studio_projects SET voice_mode = 'auto',"
            " hook_shape = 'auto', hook_opening = 'auto', tone = NULL"
            " WHERE id = ?",
            (project["id"],)))
        read = _run(api.get_studio_project(project["id"], ANON))
        assert read["voice_mode"] == "talking"
        # The shape's serve is the app's resolution, not a heal
        # of the stored value: this hook_cta row is born with
        # Cost-first standing, which resolves Statement since
        # Dec 22 2026.
        assert read["hook_shape"] == "statement"
        assert read["hook_opening"] == "action"
        # The Tone removal (Nov 30 2026, Kasra's order): the tone
        # column no longer heals — the pick is gone, and the value
        # reads back exactly as stored (NULL here).
        assert read["tone"] is None
        # The heal is a read, not a rewrite: the row still
        # carries the dead values until a real pick saves.
        row = _run(api._fetch_one(
            "SELECT voice_mode, hook_shape, hook_opening, tone"
            " FROM studio_projects WHERE id = ?",
            (project["id"],)))
        assert row["voice_mode"] == "auto"
        assert row["hook_shape"] == "auto"
        assert row["hook_opening"] == "auto"
        assert row["tone"] is None

    def test_a_stored_auto_camera_reads_back_as_handheld(self, api):
        from models import CreateStudioProjectRequest
        profile = _profile(api, "Removal Read Heal Camera")
        wizard = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
            brand_profile_id=profile["id"]), user_id=ANON))
        _run(api._execute(
            "UPDATE studio_projects SET camera_setup = 'auto' WHERE id = ?",
            (wizard["id"],)))
        read = _run(api.get_studio_project(wizard["id"], ANON))
        assert read["camera_setup"] == "handheld"

    def test_fresh_projects_rest_on_the_first_real_pick(self, api):
        from models import CreateStudioProjectRequest
        project, _ = _hook_cta(api, "Removal Fresh Hook")
        assert project["voice_mode"] == "talking"
        # The shape serve is the resolution of the picks the
        # row is born with — Cost-first standing, resolving
        # Statement since Dec 22 2026.
        assert project["hook_shape"] == "statement"
        assert project["hook_opening"] == "action"
        # No tone heal either (Nov 30 2026): a fresh hook row's
        # tone is NULL and reads back as stored — the pick is gone.
        assert project["tone"] is None
        # Focus has no API-level heal: its cleared state stays a
        # readable "" — the first-line heal lives in the control
        # and the steering block (pinned below), because clearing
        # the focus is a real save whose end state is "".
        assert project["hook_focus"] == ""
        profile = _profile(api, "Removal Fresh Wizard")
        wizard = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
            brand_profile_id=profile["id"]), user_id=ANON))
        assert wizard["camera_setup"] == "handheld"
        assert wizard["voice_mode"] == "talking"

    def test_a_stored_plain_tone_reads_back_as_stored(self, api):
        # The Tone removal (Nov 30 2026, Kasra's order) supersedes
        # the Nov 29 2026 Plain→Catchy heal: the pick is gone, so
        # nothing heals the column — a stored "plain" reads back
        # as "plain", inert, and the stored row is not rewritten.
        project, _ = _hook_cta(api, "Tone Inert Hook")
        _run(api._execute(
            "UPDATE studio_projects SET tone = 'plain' WHERE id = ?",
            (project["id"],)))
        read = _run(api.get_studio_project(project["id"], ANON))
        assert read["tone"] == "plain"
        row = _run(api._fetch_one(
            "SELECT tone FROM studio_projects WHERE id = ?",
            (project["id"],)))
        assert row["tone"] == "plain"

    def test_any_tone_value_saves_and_reads_back_as_stored(self, api):
        # No closed set remains on the hook surface (Nov 30 2026):
        # a tone write is accepted and stored like any text — an
        # old client still sending one must not start failing —
        # and nothing reads the value back into generation.
        from models import UpdateStudioProjectRequest
        project, _ = _hook_cta(api, "Tone Saves Inert")
        updated = _run(api.update_studio_project(
            project["id"], UpdateStudioProjectRequest(tone="warm"), ANON))
        assert updated["tone"] == "warm"
        updated = _run(api.update_studio_project(
            project["id"], UpdateStudioProjectRequest(tone="purple"), ANON))
        assert updated["tone"] == "purple"

    def test_the_removed_shape_and_opening_values_no_longer_save(self, api):
        from models import UpdateStudioProjectRequest
        project, _ = _hook_cta(api, "Removal Refusals")
        for field, value in (
            ("hook_shape", "auto"),
            ("hook_opening", "auto"),
        ):
            with pytest.raises(HTTPException) as exc:
                _run(api.update_studio_project(
                    project["id"],
                    UpdateStudioProjectRequest(**{field: value}), ANON))
            assert exc.value.status_code == 400, field
            assert "app's choice" not in exc.value.detail

    def test_the_steering_block_heals_unpicked_picks_to_the_first_stops(self):
        # Generation reads the same standing picks the page
        # shows: an unpicked hook_cta project steers with the
        # profile's first complete outcome line, the resolved
        # shape and an action opening — where the removed stops
        # steered nothing at all. That is the named difference
        # of this round: there is no unsteered state left to
        # preserve. The Tone removal (Nov 30 2026) adds: no TONE
        # line joins the block at all — the pick is gone. The
        # shape line is the app's resolution since Dec 16 2026:
        # this profile's moment asks nothing and no tool or
        # Bold energy stands, so it resolves Statement (the
        # picking era healed an unpicked shape to Question).
        import ai_service
        block = ai_service._hook_steering_block(_hook_project(), PROFILE_FACTS)
        assert "FOCUS:" in block
        assert "Clearing the day's thoughts out loud" in block
        assert "TONE:" not in block
        assert "SHAPE: a statement" in block
        assert "OPENING: action" in block

    def test_the_steering_block_ignores_the_stored_tone(self):
        # The Tone removal (Nov 30 2026, Kasra's order): the
        # block is identical whatever tone a row still carries —
        # catchy, warm, bold, a pre-removal "plain", or nothing —
        # because nothing reads the column for generation any
        # more; the profile's recorded voice steers instead.
        import ai_service
        blocks = {
            ai_service._hook_steering_block(
                _hook_project(tone=tone), PROFILE_FACTS)
            for tone in ("catchy", "warm", "bold", "plain", "", None)
        }
        assert len(blocks) == 1
        assert "TONE:" not in blocks.pop()

    def test_a_stale_focus_pick_heals_to_the_first_line_at_generation(self):
        # A stored line the profile no longer carries used to
        # steer nothing; it now reads as the first standing
        # line, the pick the page shows in its place.
        import ai_service
        block = ai_service._hook_steering_block(
            _hook_project(hook_focus="An outcome the profile dropped"),
            PROFILE_FACTS)
        assert "FOCUS:" in block
        assert "Clearing the day's thoughts out loud" in block
        assert "An outcome the profile dropped" not in block

    def test_a_profile_with_no_complete_lines_steers_no_focus(self):
        # The degenerate seat: no line stands alone, so there is
        # no real Focus pick to heal to — the focus steers
        # nothing, exactly as today, and the other heals stand.
        import ai_service
        profile = {**PROFILE_FACTS, "desired_outcomes": [],
                   "outcome_statements": []}
        block = ai_service._hook_steering_block(_hook_project(), profile)
        assert "FOCUS:" not in block
        assert "TONE:" not in block
