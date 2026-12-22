"""Audit fix Bundle D — the generation gates (Dec 10 2026
deep audit, findings 5, 7, 12 and 13).

Four gates each failed in the direction of trading away a win
an earlier gate had already earned:

  * Finding 5 — the plan's lock-in gate runs LAST, and its
    correction candidates were re-checked against everything
    except the answer gate: a lock-in rewrite that dropped the
    certified outcome's key terms, or stopped answering the
    hook, shipped — and no later stage exists to catch it. A
    candidate now passes the outcome charge and the answer
    judge before adoption, and a candidate the judge cannot
    verify never displaces the settled script (the settled
    script already passed the answer gate; the answer gate's
    own silent-judge rule protects scripts no verified
    version of exists).
  * Finding 7 — a stored strategy was stamped with the raw
    camera pick while generation itself ran under the
    backdrop-forced fixed setup, and the currency checks
    compared against the raw pick: under a demo backdrop the
    strategy read "current" while describing the wrong
    camera, and flipping the backdrop on after an off-backdrop
    strategy still read current until the render click itself
    refused. The stamp now records the generation-effective
    setup (`_generation_camera_setup`), the read-side currency
    judges that same value (a flip marks the strategy stale
    on read, before any render attempt), and the spend
    boundary accepts a strategy built for either the
    effective setup or the standing pick — the two differ
    only while a backdrop stands, and Kasra's Dec 9 2026
    order is that a backdrop submit renders fixed with the
    standing strategy — while refusing a stamp that matches
    neither.
  * Finding 12 — HookSnap's opening correction replaced the
    whole package with any rewrite passing the line gates,
    coverage and the opening re-judge, with no craft
    comparison, while every other displacement seat (the
    bake-off, the craft correction) ships a replacement only
    when it scores strictly higher. The rebuilt set's hook
    line must now beat the settled winner's craft score —
    scored with the craft correction's own call — unless it
    IS the settled winner (a set rebuild displaces nothing).
  * Finding 13 — the render-time fixed-camera guard's
    matcher was narrower than the prompt-side lean rule
    ("She leans in over the notebook", "She bends toward the
    camera" and "She moves toward the camera" all passed),
    and it scanned hook_dialogue although its own contract
    excludes spoken words. The matcher now covers the
    lean/bend/move-toward family, and spoken dialogue is no
    longer scanned.
"""
import asyncio
import importlib
import json
import os
import re
import sys
import tempfile
import uuid
from pathlib import Path

import pytest
from fastapi import HTTPException

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import ai_service
import generation_planning


def _run(coro):
    return asyncio.run(coro)


# ---------------------------------------------------------------------------
# Finding 13 — the fixed-camera guard's family and its field set.
# ---------------------------------------------------------------------------

class TestFixedCameraGuardFamily:
    def test_the_audit_example_lines_now_raise(self):
        for directions in (
            {"camera_setup": "fixed",
             "hook_action": "She leans in over the notebook, notebook already rising."},
            {"camera_setup": "fixed",
             "hook_action": "She bends toward the camera, hands already up."},
            {"camera_setup": "fixed",
             "segments": [{"goal": "g",
                           "action": "She moves toward the camera as she speaks."}]},
        ):
            with pytest.raises(ValueError, match="Fixed camera conflicts"):
                generation_planning.require_camera_setup_directions(directions)

    def test_spoken_dialogue_is_not_scanned(self):
        # hook_dialogue is the spoken hook line, not a direction:
        # words that merely MENTION leaning toward a camera are
        # speech, and the guard's own docstring excludes scripts.
        generation_planning.require_camera_setup_directions({
            "camera_setup": "fixed",
            "hook_dialogue": "I keep leaning toward the camera in my head.",
        })

    def test_the_standing_direction_still_raises(self):
        with pytest.raises(ValueError, match="Fixed camera conflicts"):
            generation_planning.require_camera_setup_directions({
                "camera_setup": "fixed",
                "hook_action": "Mid-exhale leaning toward camera, hands already up.",
            })

    def test_a_negated_lean_still_stands_down(self):
        generation_planning.require_camera_setup_directions({
            "camera_setup": "fixed",
            "hook_action": "No leaning toward the camera; she stays upright, already in frame.",
        })


# ---------------------------------------------------------------------------
# Finding 5 — the lock-in gate may not trade away the answer gate's win.
# The HOOK/LOCKING/DRIFTING shapes are test_script_lock_in's: LOCKING
# carries the certified outcome below, DRIFTING drops it.
# ---------------------------------------------------------------------------

HOOK = "I'm trying for my words after masking before they fade."
LOCKING = (
    "Out loud, my words stop fading. "
    "I speak, and it names the exact feeling in my words. "
    "My chest loosens a little. "
    "I still wonder what it carries."
)
DRIFTING = (
    "I speak out loud right then and my chest feels tight. "
    "Hearing my voice back eases me a little straight away. "
    "I still wonder what this heaviness is called."
)
# A locking-shaped candidate that still carries the outcome:
# the verified shape a lock-in correction may legitimately land.
LOCKING_VARIANT = (
    "Out loud, my words stop fading. "
    "I speak, and it names the exact feeling in my words. "
    "My shoulders drop a little. "
    "I still wonder what it carries."
)
# Carries the outcome's key terms but opens on a new topic, so
# only the answer judge can convict it.
OFF_ANSWER = (
    "Out loud, the kettle clicks off behind me. "
    "I speak, and it names the exact feeling in my words. "
    "My chest loosens a little. "
    "I still wonder what it carries."
)
CERTIFIED = "the feeling gets its exact name"
PROOF_CHARGE = "no sentence in the block carries a detail the facts record"

PROFILE = {
    "brand_name": "Vocolens",
    "app_category": "voice journaling",
    "brand_description": "A private voice journal that names feelings.",
    "core_features": [
        "voice journaling that names the exact feeling in your words",
    ],
    "problems_solved": ["feelings go unnamed in the moment"],
    "primary_use_cases": ["naming a feeling out loud"],
    "outcome_statements": [{
        "outcome": CERTIFIED,
        "from_feature": (
            "voice journaling that names the exact feeling in "
            "your words"),
    }],
}
FACTS = {
    "app_name": "Vocolens",
    "category": "voice journaling",
    "problems": ["feelings go unnamed in the moment"],
    "features": [
        "voice journaling that names the exact feeling in your words",
    ],
    "outcome_statements": [{
        "outcome": CERTIFIED,
        "from_feature": (
            "voice journaling that names the exact feeling in "
            "your words"),
    }],
}


def _plan(script):
    return {
        "hook_line": HOOK,
        "script": script,
        "beat_timeline": [
            {"start": 0, "end": 3, "label": "hook", "text": HOOK},
            {"start": 3, "end": 15, "label": "middle", "text": script},
        ],
        "visual_direction": "A person reflecting at their desk.",
        "demo_brief": "Record the emotion suggestions.",
        "voice_direction": "Conversational.",
        "sound_direction": "Voice only.",
        "claims_used": [],
    }


def _run_lock_in_gate(monkeypatch, *, candidate, answer_judge,
                      certified=CERTIFIED):
    """Drive _enforce_plan_script_lock_in directly: the settled
    script is LOCKING, the lock-in judge convicts it once and
    stands every recheck, the shift judge stands, and the
    correction loop is handed `candidate` on every attempt.
    `answer_judge` answers the answer rechecks."""
    calls = []

    async def fake_chat(system_message, prompt, context, **kwargs):
        calls.append((context, prompt))
        if context == "Creative plan lock-in correction":
            return _plan(candidate)
        return {}

    lock_in_verdicts = [(False, PROOF_CHARGE)]

    async def fake_lock_in(hook, script, facts):
        if lock_in_verdicts:
            return lock_in_verdicts.pop(0)
        return (True, "")

    async def fake_shift(hook, script):
        return (True, "")

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    monkeypatch.setattr(ai_service, "_judge_script_lock_in", fake_lock_in)
    monkeypatch.setattr(ai_service, "_judge_script_answer", answer_judge)
    monkeypatch.setattr(ai_service, "_judge_script_shift", fake_shift)
    _result, _hook, script = _run(ai_service._enforce_plan_script_lock_in(
        _plan(LOCKING), HOOK, LOCKING,
        system_message="sys", prompt="prompt",
        hook_budget=60, middle_budget=1000,
        allows_question=False, script_band=None, facts=FACTS,
        certified_outcome=certified,
        demo_brief="Record the emotion suggestions.",
        app_feature="voice journaling",
        viewer_outcome=CERTIFIED))
    return script, calls


def _correction_prompts(calls):
    return [prompt for context, prompt in calls
            if context == "Creative plan lock-in correction"]


class TestLockInGateKeepsTheAnswerWin:
    def test_a_candidate_dropping_the_certified_outcome_is_refused(
            self, monkeypatch):
        async def stands(hook, script, **kwargs):
            return (True, "")

        script, calls = _run_lock_in_gate(
            monkeypatch, candidate=DRIFTING, answer_judge=stands)
        # The settled script ships; the loop spent both attempts
        # and the second was charged with the outcome it dropped.
        assert script == LOCKING
        prompts = _correction_prompts(calls)
        assert len(prompts) == 2
        assert "certified outcome" in prompts[1]
        assert "opening sentences must still confirm" in prompts[1]

    def test_a_candidate_the_answer_judge_convicts_is_refused(
            self, monkeypatch):
        async def convict_the_drift(hook, script, **kwargs):
            if "kettle" in script:
                return (False, "its first sentence does not answer the hook")
            return (True, "")

        script, calls = _run_lock_in_gate(
            monkeypatch, candidate=OFF_ANSWER,
            answer_judge=convict_the_drift)
        assert script == LOCKING
        prompts = _correction_prompts(calls)
        assert len(prompts) == 2
        assert "does not answer the hook" in prompts[1]

    def test_a_candidate_the_answer_judge_cannot_verify_is_refused(
            self, monkeypatch):
        async def silent(hook, script, **kwargs):
            return None

        script, calls = _run_lock_in_gate(
            monkeypatch, candidate=LOCKING_VARIANT, answer_judge=silent)
        # The settled script already passed the answer gate, so
        # an unverifiable candidate never displaces it.
        assert script == LOCKING
        prompts = _correction_prompts(calls)
        assert len(prompts) == 2
        assert "could not verify" in prompts[1]

    def test_a_verified_candidate_still_ships(self, monkeypatch):
        async def stands(hook, script, **kwargs):
            return (True, "")

        script, calls = _run_lock_in_gate(
            monkeypatch, candidate=LOCKING_VARIANT, answer_judge=stands)
        assert script == LOCKING_VARIANT
        assert len(_correction_prompts(calls)) == 1

    def test_the_plan_chain_holds_the_outcome_at_the_lock_in_gate(
            self, monkeypatch):
        """The wiring: generate_creative_plan hands the gate the
        certified outcome, so a chain-level lock-in correction
        that drops it leaves the settled script standing."""
        calls = []
        verdicts = [{"stands": False, "charge": PROOF_CHARGE}]

        async def fake(system_message, prompt, context, **kwargs):
            calls.append((context, prompt))
            if context == "Script lock-in check":
                if verdicts:
                    return verdicts.pop(0)
                return {"stands": True, "charge": ""}
            if context == "Creative plan lock-in correction":
                return _plan(DRIFTING)
            if context in ("Script answer check", "Script shift check"):
                return {"stands": True, "charge": ""}
            if context == "Creative plan hook candidates":
                return {"hooks": []}
            return _plan(LOCKING)

        monkeypatch.setattr(ai_service, "_chat_json", fake)
        result = _run(ai_service.generate_creative_plan(
            profile=PROFILE, template={"hook_seconds": 3},
            angle={
                "id": "a1",
                "app_feature": (
                    "voice journaling that names the exact feeling "
                    "in your words"),
                "viewer_outcome": CERTIFIED,
            },
            duration_seconds=15,
        ))
        assert result["script"] == LOCKING
        prompts = [prompt for context, prompt in calls
                   if context == "Creative plan lock-in correction"]
        assert len(prompts) == 2
        assert "certified outcome" in prompts[1]


# ---------------------------------------------------------------------------
# Finding 7 — the strategy's stamp and currency read the
# generation-effective camera setup. The harness is
# test_influencer_workflow's: a module-scoped server on a temp DB,
# the strategy model call replaced at the server module.
# ---------------------------------------------------------------------------

ANON = "anonymous"

NURSE_APP = {
    "brand_name": "ShiftLog",
    "app_category": "Productivity",
    "brand_description": "Shift logging for healthcare workers.",
    "target_audience": "hospital nurses working rotating shifts",
    "core_features": ["One-tap shift logging", "Automatic break tracking"],
    "primary_use_cases": ["Clocking on and off between shifts"],
    "problems_solved": ["Shift paperwork eats the end of a long shift"],
    "desired_outcomes": ["Leaving work on time"],
    "outcome_statements": [{
        "outcome": "Leaving work on time",
        "who_feels_it": "hospital nurses working rotating shifts",
        "from_feature": "One-tap shift logging",
        "how_it_helps": "One tap logs the whole shift so handover writes itself",
    }],
    "tone_voice": "plain, tired, warm",
}


@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-bundle-d-")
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


def _make_project(api, spec):
    from models import (
        ApproveAppProfileRequest, BrandProfileCreateRequest,
        CreateStudioProjectRequest,
    )
    profile = _run(api.create_brand(
        payload=BrandProfileCreateRequest(**spec), user_id=ANON))
    _run(api.approve_app_profile(
        profile_id=profile["id"], payload=ApproveAppProfileRequest(),
        user_id=ANON))
    template = _run(api.list_templates(user_id=ANON))["templates"][0]
    project = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
        brand_profile_id=profile["id"], template_id=template["id"],
        duration_seconds=20,
    ), user_id=ANON))
    return _run(api.get_studio_project(project["id"], ANON))


def _fake_strategy(seen):
    async def fake_strategy(**kwargs):
        seen.update(kwargs)
        return {
            "strategy_summary": "s", "audience_problem": "p",
            "emotional_triggers": ["t"], "hook_concept": "c",
            "hook_line": "h", "hook_promise": "p", "hook_action": "a",
            "messaging_pillars": ["m"], "primary_feature": "f",
            "desired_outcome": "o", "mechanism_beat": "mb",
            "payoff_beat": "pb", "differentiation_beat": "b",
            "scene": {"location": "kitchen"},
            "performance": {"movement": "still"},
            "segments": [
                {"index": 0, "role": "hook", "seconds": 5,
                 "goal": "g", "script": "s", "action": "a"},
                {"index": 1, "role": "middle", "seconds": 7,
                 "goal": "g2", "script": "s2", "action": "a2"},
            ],
        }
    return fake_strategy


class TestStrategyCameraTruth:
    def test_a_strategy_built_under_a_backdrop_stamps_fixed(
            self, api, monkeypatch):
        from models import GenerateStrategyRequest, UpdateStudioProjectRequest
        project = _make_project(api, NURSE_APP)
        pid = project["id"]
        _run(api.update_studio_project(
            pid,
            UpdateStudioProjectRequest(
                camera_setup="handheld", backdrop_mode="demo",
                backdrop_demo_asset_id="asset-123"),
            ANON))
        seen = {}
        monkeypatch.setattr(api, "generate_video_strategy",
                            _fake_strategy(seen))
        payload = _run(api.generate_project_strategy(
            project_id=pid, payload=GenerateStrategyRequest(), user_id=ANON))
        # Generation itself already ran under the forced setup…
        assert seen["camera_setup"] == "fixed"
        # …and now the stored strategy says so too, and reads
        # current against the same effective value.
        assert payload["strategy"]["camera_setup"] == "fixed"
        assert payload["strategy_is_current"] is True

    def test_a_backdrop_flip_marks_an_off_backdrop_strategy_stale(
            self, api, monkeypatch):
        from models import GenerateStrategyRequest, UpdateStudioProjectRequest
        from routers import studio as studio_router
        project = _make_project(api, NURSE_APP)
        pid = project["id"]
        seen = {}
        monkeypatch.setattr(api, "generate_video_strategy",
                            _fake_strategy(seen))
        payload = _run(api.generate_project_strategy(
            project_id=pid, payload=GenerateStrategyRequest(), user_id=ANON))
        assert payload["strategy"]["camera_setup"] == "handheld"
        assert payload["strategy_is_current"] is True
        # The founder turns the demo backdrop on: the strategy
        # was written for the handheld pick, so it must read
        # stale on the very next read — before any render click.
        out = _run(api.update_studio_project(
            pid,
            UpdateStudioProjectRequest(
                backdrop_mode="demo", backdrop_demo_asset_id="asset-123"),
            ANON))
        assert out["strategy_is_current"] is False
        # The spend boundary still honours it, though: it was
        # built for the standing pick, and Kasra's Dec 9 2026
        # order is that a backdrop submit renders fixed with
        # the standing strategy — the submit restamps its
        # working copy, and the fixed guard inside the render
        # refuses directions written for a moving camera.
        row = _run(api._fetch_one(
            "SELECT * FROM studio_projects WHERE id = ?", (pid,)))
        studio_router._require_current_strategy(row)

    def test_a_backdrop_strategy_is_refused_once_the_backdrop_goes(
            self, api, monkeypatch):
        from models import GenerateStrategyRequest, UpdateStudioProjectRequest
        from routers import studio as studio_router
        project = _make_project(api, NURSE_APP)
        pid = project["id"]
        _run(api.update_studio_project(
            pid,
            UpdateStudioProjectRequest(
                camera_setup="handheld", backdrop_mode="demo",
                backdrop_demo_asset_id="asset-123"),
            ANON))
        seen = {}
        monkeypatch.setattr(api, "generate_video_strategy",
                            _fake_strategy(seen))
        payload = _run(api.generate_project_strategy(
            project_id=pid, payload=GenerateStrategyRequest(), user_id=ANON))
        assert payload["strategy"]["camera_setup"] == "fixed"
        assert payload["strategy_is_current"] is True
        row = _run(api._fetch_one(
            "SELECT * FROM studio_projects WHERE id = ?", (pid,)))
        studio_router._require_current_strategy(row)
        # The backdrop goes off again: the strategy was built
        # for the forced fixed setup, which now matches neither
        # the pick nor the setup generation would run — it
        # reads stale and the spend boundary refuses it.
        out = _run(api.update_studio_project(
            pid,
            UpdateStudioProjectRequest(backdrop_mode="place"),
            ANON))
        assert out["strategy_is_current"] is False
        row = _run(api._fetch_one(
            "SELECT * FROM studio_projects WHERE id = ?", (pid,)))
        with pytest.raises(HTTPException) as excinfo:
            studio_router._require_current_strategy(row)
        assert excinfo.value.status_code == 409


# ---------------------------------------------------------------------------
# Finding 12 — the opening correction answers to the craft bar.
# The harness and the SWAP set are test_hook_opening_gate's: under a
# Feeling pick the three SWAP lines are one skeleton (the set is
# convicted, every line opens right). On the shipped scorer the
# bake-off settles on SWAP_2 over the draft SWAP_1. The set
# stood in question form until Kasra's Dec 22 2026 order (52
# over 50 then) and stands in statement form since — the same
# skeleton stated, and the same two-point relation on the
# shipped scorer (53 over 51).
# ---------------------------------------------------------------------------

HOOK_PROFILE = {
    "brand_name": "Vocolens",
    "app_category": "Wellness",
    "brand_description": "A voice journal: speak your feelings out loud instead of typing them.",
    "core_features": ["Voice entries", "Emotion check-ins"],
    "primary_use_cases": ["Naming a feeling out loud at night"],
    "problems_solved": ["Feelings stay blank and unnamed"],
    "desired_outcomes": [
        "Naming the feeling out loud",
        "Catching a racing thought in 60 seconds before it loops all night",
    ],
    "outcome_statements": [{
        "outcome": "Hearing your own words name the feeling",
        "who_feels_it": "people who go blank at night",
        "from_feature": "Voice entries",
        "how_it_helps": "Talking replaces typing the entry",
    }],
    "tone_voice": "Plain and warm, like talking to a friend at the kitchen table.",
    "viewer_objections": [{
        "objection": "I never know what I actually feel",
        "what_they_do_now": "Scroll until it passes",
        "honest_answer": "Naming it out loud is the first step",
    }],
    "ideal_customer_profile": "Adults who go blank when they try to write about their day",
    "usage_moments": ["Lying awake at night", "Right after a hard conversation"],
    "must_not_show": ["Diagnoses", "Therapy advice"],
}

SWAP_1 = "Tight chest at dawn, I'm seeking my words before they fade."
SWAP_2 = "Sore jaw at dawn, I'm holding my words before they fade."
SWAP_3 = "Dry throat at dawn, I'm racing my words before they fade."
SWAP_SET = [SWAP_1, SWAP_2, SWAP_3]
SWAP_ISSUE = (
    "the set is one construction repeated: a sensation, then "
    "'I'm … my words before they fade.' with only the sensation "
    "and the verb swapped")
SWAP_FIXED_2 = "My jaw aches while my words fade before I speak."
SWAP_FIXED_3 = "Dry throat — my words fade before I catch them."


def _hook_reply(hook_line):
    return {
        "hook_line": hook_line,
        "hook_action": "Jerks upright in her chair, both hands flying up as the thought lands.",
        "closing_action": "Leans in, eyebrows up, holding the look straight at the camera.",
        "location": "A quiet bedroom in the evening",
    }


def _set_reply(hook_line, alternates=()):
    reply = _hook_reply(hook_line)
    reply["alternates"] = list(alternates)
    return reply


def _hook_project(**overrides):
    project = {
        "id": "hook-cta-1", "kind": "video", "surface": "hook_cta",
        "duration_seconds": 5, "camera_setup": "handheld",
        "hook_shape": "statement", "location": "", "visual_direction": "",
    }
    project.update(overrides)
    return project


def _coverage_judge():
    def reply(kwargs):
        section = kwargs["prompt"].split("THE LINES:\n", 1)[1]
        out = []
        for raw in section.splitlines():
            raw = raw.strip()
            if re.match(r"^\d+\.\s+", raw):
                out.append({"on_coverage": True, "reason": ""})
        return {"verdicts": out}
    return reply


def _opening_judge(convicted=None, skeleton=(), set_issue=""):
    convicted = convicted or {}
    skeleton = set(skeleton)

    def reply(kwargs):
        section = kwargs["prompt"].split("THE LINES:\n", 1)[1]
        lines = []
        for raw in section.splitlines():
            match = re.match(r"^\d+\.\s+(.*)$", raw.strip())
            if match:
                lines.append(match.group(1))
        verdicts = [{
            "opens_right": line not in convicted,
            "reason": convicted.get(line, ""),
        } for line in lines]
        shared = sum(1 for line in lines if line in skeleton)
        return {
            "verdicts": verdicts,
            "set_issue": set_issue if shared >= 2 else "",
        }
    return reply


def _stub_chat_by_context(monkeypatch, replies_by_context):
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


def _calls(calls, context):
    return [c for c in calls if c.get("context") == context]


class TestOpeningCorrectionCraftBar:
    def test_a_lower_craft_rewrite_cannot_displace_the_winner(
            self, monkeypatch):
        replies = iter([
            # Opens the picked way, set rebuilt — but the new
            # winner scores 51 against the settled winner's 53,
            # so the bar refuses it…
            _set_reply(SWAP_1, [SWAP_FIXED_2, SWAP_FIXED_3]),
            # …and the rebuild that keeps the standing winner
            # itself displaces nothing, so it ships.
            _set_reply(SWAP_2, [SWAP_FIXED_2, SWAP_FIXED_3]),
        ])
        calls = _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(SWAP_1),
            "Creative plan hook candidates": {"hooks": [SWAP_2, SWAP_3]},
            "Hook coverage check": _coverage_judge(),
            "Hook opening check": _opening_judge(
                skeleton=SWAP_SET, set_issue=SWAP_ISSUE),
            "Hook line opening correction": lambda kwargs: next(replies),
        })
        # The SWAP lines stood in question form from Dec 16 to
        # Dec 22 2026, stood up by a self-ask Moment; since
        # Kasra's Dec 22 2026 order the resolution answers
        # Statement on every standing pick, so the set stands
        # in statement form and the project needs no Moment —
        # the stored "question" below is inert, as it was.
        out = _run(ai_service.generate_hook_line(
            _hook_project(hook_shape="question", hook_opening="feeling"),
            HOOK_PROFILE))
        assert out["hook_line"] == SWAP_2
        assert out["hook_alternates"] == [SWAP_FIXED_2, SWAP_FIXED_3]
        corrections = _calls(calls, "Hook line opening correction")
        assert len(corrections) == 2
        # The refusal named the bar: the rewrite's score, the
        # standing hook's score, and the displacement rule.
        assert "scores 51" in corrections[1]["prompt"]
        assert "standing hook's 53" in corrections[1]["prompt"]
