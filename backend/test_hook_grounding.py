"""
Tests for hook grounding, plain words, and the before-the-app
moment (Kasra's orders, Dec 6 2026) — three hard rules at the one
shared spoken-line seat (`_spoken_line_rules_block`), so HookSnap
and Create generate under the same instruction, and the standing
coverage judgment (`_judge_hook_coverage`) enforces them beside
coverage, its verdict shape unchanged, so both surfaces' standing
correction loops correct a convicted line before it is shown.

The rules:
  (1) GROUNDING: the hook's subject is the app's potential user's
      biggest problem. The picked angle's recorded user_problem is
      the ground; the profile's audience lines shape how that
      problem is voiced. The app's shape resolution (Dec 16 2026)
      governs the FORM only — question, statement or command —
      and a command is never inferred.
  (2) PLAIN WORDS: the problem is named in plain, natural words a
      stranger scrolling TikTok understands on first hearing — no
      insider or app-familiar phrasing, no vague coinages. Kasra's
      worked correction: "I can't find the words for how I feel"
      beats "I'm losing the words for how I feel". The rule binds
      the hook AND the script's spoken lines.
  (3) BEFORE THE APP: the hook is spoken from the moment BEFORE
      she knew the app or any solution existed — inside the
      problem, no hint of the solution, the app, or help found.
      The script continues from that moment toward the demo.

The claims under test:
  * The shared block states all three rules, with Kasra's plain-
    words example pair, so every seat that writes a hook (draft,
    bake-off, craft correction, plan, strategy, rewrites) holds
    them from the one text.
  * The coverage judge is handed the angle's problem as THE
    GROUND at the plan seat, and its prompt carries the plain-
    words and before-the-app charges on both surfaces; the
    verdict shape is unchanged (one (on_coverage, reason) per
    line, None when the judge cannot speak).
  * A hook grounded in an unrelated problem is corrected at the
    plan seat; a hook carrying solution-knowledge is corrected
    on both surfaces; Kasra's vague phrasing is corrected toward
    plain words on HookSnap, and the correction charge itself
    carries the plain-words / before-the-app instruction.
  * On-ground hooks in the shapes the resolution can answer
    (statement, command) pass untouched on HookSnap — one
    judgment, no correction — each shape stood up by the picks
    that resolve it, the stored Shape pick being inert. The
    question case stood here from Dec 16 to Dec 22 2026; since
    Kasra's Dec 22 2026 order the resolution answers Question
    on no standing picks, so a question-form line is corrected
    to a statement in the loop rather than passing untouched,
    and the case is removed (named in the round's report).
"""
import asyncio
import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import ai_service


def _run(coro):
    return asyncio.run(coro)


# The test_hook_coverage fixture's profile: a clear coverage, and
# audience lines that voice the problem ("I never know what I
# actually feel", people who go blank) for the grounding rule to
# draw on.
PROFILE = {
    "brand_name": "Vocolens",
    "app_category": "Wellness",
    "brand_description": "A voice journal: speak your feelings out loud instead of typing them.",
    "core_features": ["Voice entries", "Emotion check-ins"],
    "primary_use_cases": ["Naming a feeling out loud at night"],
    "problems_solved": ["Feelings stay blank and unnamed"],
    "desired_outcomes": ["Naming the feeling out loud"],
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

# Kasra's approved worked example's angle (Dec 6 2026): naming a
# sad or tired morning. Its recorded problem is the ground every
# plan hook in these tests must stand on.
ANGLE_PROBLEM = (
    "Sad, tired mornings: the day starts heavy and the feeling "
    "still has no name")
ANGLE = {
    "kind": "sad_tired_morning",
    "label": "Naming a sad or tired morning",
    "user_problem": ANGLE_PROBLEM,
}

# On the angle's ground, in plain words, spoken from before the
# app: Kasra's approved statement shape, at the plan's budget.
ON_GROUND = "Heavy chest at dawn, I can't find the words for how I feel."
assert len(ON_GROUND) <= 60

# Inside the profile's coverage (the night use case) but NOT the
# picked angle's problem: the morning is the ground, and this line
# lives in the night instead — only the grounding charge can
# convict it. (The verb stands softened to "trying" since the
# Dec 15 2026 softening round, so the grounding charge stays
# the only one it meets.)
OFF_GROUND = "Lying awake at night, I'm trying to name it before it fades."
assert len(OFF_GROUND) <= 60

# Solution-knowledge: the line speaks from AFTER she found the
# app — the before-the-app charge's named fault.
AFTER_THE_APP = "Since I found the app, my mornings finally have a name."
assert len(AFTER_THE_APP) <= 60

# Kasra's rejected phrasing (Dec 6 2026): a written phrase nobody
# says out loud, where the plain way exists. Structurally clean —
# only the plain-words charge can convict it.
VAGUE = "Heavy chest at dawn, I'm losing the words for how I feel."
assert len(VAGUE) <= 60

# The plain-words correction at HookSnap's tighter budgets (60
# characters, 12 words at 5 seconds): Kasra's plain phrase whole.
PLAIN = "At dawn I can't find the words for how I feel."
assert len(PLAIN) <= 60 and len(PLAIN.split()) <= 12

# The compliant script (the parity fixture's shape): the answer
# in the first clause, the shift as its own sentence, the open
# wonder last.
SCRIPT = (
    "I shake out my palms mid-step and speak aloud for a minute "
    "instead of typing it all. The tightness in my chest loosens. "
    "I still wonder what name fits."
)

# On-ground HookSnap lines, one per resolved shape — each must
# pass untouched: one judgment call, no correction. (A
# question-form line stood here until Dec 22 2026; the
# resolution answers Question on no standing picks since
# Kasra's order that day, so it has no case below.)
STATEMENT = "I'm trying to name this tight feeling before it slips away."
COMMAND = "Name the sad morning feeling before it slips away."
for _line in (STATEMENT, COMMAND):
    assert len(_line) <= 60


def _hook_reply(hook_line):
    return {
        "hook_line": hook_line,
        "hook_action": "Jerks upright in her chair, both hands flying up as the thought lands.",
        "closing_action": "Leans in, eyebrows up, holding the look straight at the camera.",
        "location": "A quiet bedroom in the evening",
    }


def _project(**overrides):
    project = {
        "id": "hook-cta-1", "kind": "video", "surface": "hook_cta",
        "duration_seconds": 5, "camera_setup": "handheld",
        "hook_shape": "statement", "location": "", "visual_direction": "",
    }
    project.update(overrides)
    return project


def _judge(verdicts):
    """A 'Hook coverage check' reply builder (the coverage
    suite's contract): `verdicts` maps a line's exact text to
    (on_coverage, reason); an unmapped line judges on."""
    def reply(kwargs):
        section = kwargs["prompt"].split("THE LINES:\n", 1)[1]
        out = []
        for raw in section.splitlines():
            raw = raw.strip()
            if not raw or raw.startswith("Return ONLY"):
                continue
            text = raw.split(". ", 1)[1] if ". " in raw else raw
            on_coverage, reason = verdicts.get(text, (True, ""))
            out.append({"on_coverage": on_coverage, "reason": reason})
        return {"verdicts": out}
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


def _plan(hook, script):
    return {
        "hook_line": hook,
        "script": script,
        "beat_timeline": [
            {"start": 0, "end": 3, "label": "hook", "text": hook},
            {"start": 3, "end": 15, "label": "middle", "text": script},
        ],
        "visual_direction": "A person reflecting at their desk.",
        "demo_brief": "Record the emotion suggestions.",
        "voice_direction": "Conversational.",
        "sound_direction": "Voice only.",
        "claims_used": [],
    }


def _plan_fake(monkeypatch, draft, *, coverage_map=None,
               coverage_correction=None):
    """The parity suite's plan-chain fake: every stage answers so
    the draft survives unchanged, except the coverage seats the
    caller scripts."""
    calls = []

    async def fake(system_message, prompt, context, **kwargs):
        calls.append((context, prompt))
        if context == "Hook coverage check":
            return _judge(coverage_map or {})({"prompt": prompt})
        if context == "Creative plan hook candidates":
            return {"hooks": []}
        if context == "Script shift check":
            return {"stands": True, "charge": ""}
        if context == "Creative plan hook coverage correction":
            return coverage_correction
        return draft

    monkeypatch.setattr(ai_service, "_chat_json", fake)
    return calls


class TestTheSharedBlockStatesTheRules:
    def test_the_block_grounds_the_hook_in_the_angles_problem(self):
        block = ai_service._spoken_line_rules_block()
        # The subject is the potential user's biggest problem, the
        # angle's recorded problem is the ground, and the profile's
        # audience lines shape how it is voiced.
        assert "biggest problem" in block
        assert "angle records" in block
        assert "audience" in block

    def test_the_block_names_the_problem_in_plain_words(self):
        block = ai_service._spoken_line_rules_block()
        # Kasra's worked pair, stated in the block itself: the
        # plain way and the written phrase it beats.
        assert "I can't find the words for how I feel" in block
        assert "I'm losing the words for how I feel" in block
        assert "PLAIN WORDS" in block

    def test_the_block_speaks_the_hook_from_before_the_app(self):
        block = ai_service._spoken_line_rules_block()
        assert "BEFORE THE APP" in block
        assert "before she knew the app" in block

    def test_the_rules_ride_the_rewrite_seat_too(self, monkeypatch):
        # The hook rewrite prompt is built from the same block:
        # the three rules stand in it without any new machinery.
        captured = {}

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            captured["prompt"] = prompt
            return {"hook_line": ON_GROUND}

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        out = _run(ai_service.rewrite_hook_line(PROFILE, ANGLE, VAGUE))
        assert out == ON_GROUND
        assert "BEFORE THE APP" in captured["prompt"]
        assert "I can't find the words for how I feel" in captured["prompt"]


class TestTheJudgeCarriesTheNewCharges:
    def _judge_prompt(self, monkeypatch, **kwargs):
        captured = {}

        async def fake_chat_json(**call_kwargs):
            captured.update(call_kwargs)
            return {"verdicts": [
                {"on_coverage": True, "reason": ""}]}

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        facts = ai_service._hook_coverage_summary(PROFILE)
        assert facts  # the fixture profile records coverage
        import ai_service as svc
        facts_dict = {
            "app_name": PROFILE["brand_name"],
            "problems": PROFILE["problems_solved"],
            "desired_outcomes": PROFILE["desired_outcomes"],
            "outcome_statements": PROFILE["outcome_statements"],
            "use_cases": PROFILE["primary_use_cases"],
            "usage_moments": PROFILE["usage_moments"],
            "features": PROFILE["core_features"],
            "description": PROFILE["brand_description"],
            "voice": PROFILE["tone_voice"],
            "viewer_objections": PROFILE["viewer_objections"],
            "ideal_customer_profile": PROFILE["ideal_customer_profile"],
            "must_not_show": PROFILE["must_not_show"],
        }
        verdicts = _run(svc._judge_hook_coverage(
            [STATEMENT], facts_dict, **kwargs))
        # The verdict shape is unchanged: one (bool, reason) pair.
        assert verdicts == [(True, "")]
        return captured["prompt"]

    def test_the_ground_is_stated_when_the_angle_problem_is_handed(
            self, monkeypatch):
        prompt = self._judge_prompt(
            monkeypatch, angle_problem=ANGLE_PROBLEM)
        assert "THE GROUND" in prompt
        assert ANGLE_PROBLEM in prompt

    def test_no_ground_block_stands_without_an_angle_problem(
            self, monkeypatch):
        prompt = self._judge_prompt(monkeypatch)
        assert "THE GROUND" not in prompt

    def test_the_plain_words_and_before_the_app_charges_stand(
            self, monkeypatch):
        prompt = self._judge_prompt(
            monkeypatch, angle_problem=ANGLE_PROBLEM)
        # The plain-words charge carries Kasra's pair, so the
        # judge holds the same standard the writer was given.
        assert "I can't find the words for how I feel" in prompt
        assert "I'm losing the words for how I feel" in prompt
        # The before-the-app charge: no line speaks from after
        # the solution.
        assert "BEFORE THE APP" in prompt or "before she knew" in prompt


class TestHookSnapEnforcement:
    def test_solution_knowledge_is_corrected(self, monkeypatch):
        reason = ("the line speaks from after she found the app; "
                  "the hook stands before any solution was known")
        calls = _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(AFTER_THE_APP),
            "Creative plan hook candidates": {"hooks": []},
            "Hook coverage check": _judge({AFTER_THE_APP: (False, reason)}),
            "Hook line coverage correction": _hook_reply(STATEMENT),
        })
        out = _run(ai_service.generate_hook_line(_project(), PROFILE))
        assert out["hook_line"] == STATEMENT
        corrections = _calls(calls, "Hook line coverage correction")
        assert len(corrections) == 1
        # The charge carries the judge's reason AND the standing
        # plain-words / before-the-app instruction, so the rewrite
        # is aimed at the fault, not only at the coverage.
        charge = corrections[0]["prompt"]
        assert reason in charge
        assert "before she knew the app" in charge

    def test_vague_phrasing_is_corrected_toward_plain_words(self, monkeypatch):
        reason = ("the problem is named in a written phrase nobody "
                  "says out loud; the plain way is 'I can't find "
                  "the words for how I feel'")
        calls = _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(VAGUE),
            "Creative plan hook candidates": {"hooks": []},
            "Hook coverage check": _judge({VAGUE: (False, reason)}),
            "Hook line coverage correction": _hook_reply(PLAIN),
        })
        out = _run(ai_service.generate_hook_line(_project(), PROFILE))
        assert out["hook_line"] == PLAIN
        assert "can't find the words" in out["hook_line"]
        corrections = _calls(calls, "Hook line coverage correction")
        assert len(corrections) == 1
        assert "plain" in corrections[0]["prompt"].lower()

    @pytest.mark.parametrize("shape,line,overrides,profile", [
        # Since Dec 16 2026 the shape is the app's resolution,
        # never the stored pick (the row still carries one, and
        # it is inert): each case stands the picks that RESOLVE
        # its shape — the plain row for Statement, Bold energy
        # for Command. A Question case stood between them until
        # Dec 22 2026, stood up by a self-ask Moment; since
        # Kasra's Dec 22 2026 order the self-ask resolves
        # Statement, so the case's premise is gone and it is
        # removed — the one dropped case in this round.
        ("statement", STATEMENT, {}, PROFILE),
        ("command", COMMAND, {"energy": "bold"}, PROFILE),
    ])
    def test_on_ground_hooks_pass_untouched_in_every_shape(
            self, monkeypatch, shape, line, overrides, profile):
        # The resolved shape governs the form; an on-ground line
        # in the resolved form pays one judgment and no
        # correction.
        calls = _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(line),
            "Creative plan hook candidates": {"hooks": []},
            "Hook coverage check": _judge({}),
        })
        out = _run(ai_service.generate_hook_line(
            _project(hook_shape=shape, **overrides), profile))
        assert out["hook_line"] == line
        assert len(_calls(calls, "Hook coverage check")) == 1
        assert not _calls(calls, "Hook line coverage correction")


class TestPlanEnforcement:
    def test_the_plan_judge_is_handed_the_angle_problem_as_ground(
            self, monkeypatch):
        calls = _plan_fake(monkeypatch, _plan(ON_GROUND, SCRIPT))
        result = _run(ai_service.generate_creative_plan(
            profile=PROFILE, template={"hook_seconds": 3},
            angle=ANGLE, duration_seconds=15,
        ))
        assert result["hook_line"] == ON_GROUND
        judge_prompts = [
            prompt for context, prompt in calls
            if context == "Hook coverage check"]
        assert len(judge_prompts) == 1
        assert "THE GROUND" in judge_prompts[0]
        assert ANGLE_PROBLEM in judge_prompts[0]

    def test_an_unrelated_problem_is_corrected_at_the_plan_seat(
            self, monkeypatch):
        reason = ("the line lives in the night problem; the picked "
                  "angle's problem is the sad, tired morning")
        calls = _plan_fake(
            monkeypatch, _plan(OFF_GROUND, SCRIPT),
            coverage_map={OFF_GROUND: (False, reason)},
            coverage_correction=_plan(ON_GROUND, SCRIPT),
        )
        result = _run(ai_service.generate_creative_plan(
            profile=PROFILE, template={"hook_seconds": 3},
            angle=ANGLE, duration_seconds=15,
        ))
        assert result["hook_line"] == ON_GROUND
        corrections = [
            prompt for context, prompt in calls
            if context == "Creative plan hook coverage correction"]
        assert len(corrections) == 1
        # The charge names the ground the rewrite must stand on.
        assert ANGLE_PROBLEM in corrections[0]
        assert reason in corrections[0]

    def test_solution_knowledge_is_corrected_at_the_plan_seat(
            self, monkeypatch):
        reason = ("the line speaks from after she found the app; "
                  "the hook stands before any solution was known")
        calls = _plan_fake(
            monkeypatch, _plan(AFTER_THE_APP, SCRIPT),
            coverage_map={AFTER_THE_APP: (False, reason)},
            coverage_correction=_plan(ON_GROUND, SCRIPT),
        )
        result = _run(ai_service.generate_creative_plan(
            profile=PROFILE, template={"hook_seconds": 3},
            angle=ANGLE, duration_seconds=15,
        ))
        assert result["hook_line"] == ON_GROUND
        corrections = [
            prompt for context, prompt in calls
            if context == "Creative plan hook coverage correction"]
        assert len(corrections) == 1
        assert "before she knew the app" in corrections[0]
