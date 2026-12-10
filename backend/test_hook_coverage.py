"""
Tests for the HookSnap coverage rule (Kasra's order, Nov 29 2026):
a HookSnap hook line must ALWAYS be relevant to the app it is
generated for — its pain, its moment and the object it holds belong
to the app's coverage as its profile records it (problems solved,
use cases, desired outcomes, outcome statements, features,
description), and its words are the app's own language for those
things. Content that could belong to any app, or to a domain the
profile does not cover, is off-coverage.

The claims under test:
  * The rule is stated where HookSnap's hook is written — the draft
    prompt and the bake-off instructions — from the profile in hand
    (nothing hardcoded to one app).
  * The finished package is judged against the coverage before it
    is stored: an off-coverage winner is charged BY NAME inside the
    same generation and rewritten; exhaustion fails loudly and
    nothing is stored.
  * A bare body-signal line is off-coverage even when the signal
    sits near the app's world and the line scores well on craft
    (Kasra's named example): the signal alone does not establish
    coverage — the line as a whole must land in the coverage, in
    the app's own words.
  * The runner-up alternates pass the same judgment: an
    off-coverage alternate never reaches the stored list.
  * An on-coverage generation pays exactly one judgment call and
    no correction call.
  * A profile that records no coverage stands the judgment down —
    there is nothing for a line to fall outside of.
  * Create's plan prompts carry no coverage block, and the hook
    rewrite is untouched. The plan's settled hook IS coverage-
    judged since the parity order (Dec 2 2026) — the plan test
    below uses a profile that records no coverage, so the gate
    stands down there and pays no judgment call; the with-coverage
    behaviour is pinned in test_plan_hook_parity.py.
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


# A Vocolens-like profile: voice journaling, naming feelings, body
# signals, speaking instead of typing — a clear coverage a line can
# sit inside or outside of.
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
    # The app's language sources (Kasra's enrichment, Nov 29 2026):
    # its recorded voice, its audience's doubts in their own
    # framing, and the person the profile describes.
    "tone_voice": "Plain and warm, like talking to a friend at the kitchen table.",
    "viewer_objections": [{
        "objection": "I never know what I actually feel",
        "what_they_do_now": "Scroll until it passes",
        "honest_answer": "Naming it out loud is the first step",
    }],
    "ideal_customer_profile": "Adults who go blank when they try to write about their day",
    # The audit's second pair (Nov 29 2026): the recorded moments
    # the app is used in, and its must-not-show list.
    "usage_moments": ["Lying awake at night", "Right after a hard conversation"],
    "must_not_show": ["Diagnoses", "Therapy advice"],
}

# Structurally perfect, wholly off-coverage: a plumbing pain the
# profile nowhere covers. 10 words, 55 characters — inside every
# budget and gate, so only the coverage judgment can charge it.
OFF_COVERAGE = "I'm trying to unclog this drain before the sink floods."
assert len(OFF_COVERAGE) == 55 and len(OFF_COVERAGE.split()) == 10

# Kasra's named bare-signal example (Nov 29 2026): a body signal
# adjacent to the app's world, but the line as a whole never touches
# what the app covers — no naming a feeling, nothing said out loud,
# in generic words that could belong to any app.
BARE_SIGNAL = "Sore jaw after work, I'm holding my words before they fade."
assert len(BARE_SIGNAL) <= 60

# The rewrite the coverage correction must land: the body signal
# stays, and the pain and object land inside the coverage in the
# app's own words — naming the feeling, out loud.
ON_COVERAGE_REWRITE = "Sore jaw tonight, I'm racing to name this feeling out loud."
assert len(ON_COVERAGE_REWRITE) <= 60

ON_COVERAGE = "I'm racing to name this tight feeling before it slips away."
assert len(ON_COVERAGE) <= 60

# The measured bake-off set (deterministic scores against an empty
# script, shipped scorer): draft 55, strong 60, mid 51.
DRAFT = "I'm trying to clear my head before bed but my thoughts race."
STRONG = "I'm trying to name why my chest tightens every single night."
MID = "I'm trying to say it out loud before the moment races off."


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
    """A 'Hook coverage check' reply builder.

    `verdicts` maps a line's exact text to (on_coverage, reason);
    a line the map does not name judges on-coverage. The reply is
    aligned to the numbered lines in the judgment prompt, the way
    the real judge answers.
    """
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
    """Script _chat_json by call context, as in test_hook_cta_api:
    a dict is returned, an Exception raised, a callable called with
    the call kwargs; unscripted contexts return {}."""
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


class TestCoverageStatedAndEnforced:
    def test_an_off_coverage_line_is_charged_by_name_and_rewritten(self, monkeypatch):
        reason = "a blocked drain is a plumbing problem; the app covers naming feelings out loud"
        calls = _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(OFF_COVERAGE),
            "Creative plan hook candidates": {"hooks": []},
            "Hook coverage check": _judge({OFF_COVERAGE: (False, reason)}),
            "Hook line coverage correction": _hook_reply(ON_COVERAGE),
        })
        out = _run(ai_service.generate_hook_line(_project(), PROFILE))
        # The stored line is the on-coverage rewrite, not the draft.
        assert out["hook_line"] == ON_COVERAGE
        # The rule was stated where the hook is written: the draft
        # prompt and the bake-off instructions both carry it.
        draft_prompt = _calls(calls, "Hook line")[0]["prompt"]
        assert "COVERAGE" in draft_prompt and "app's own words" in draft_prompt
        bakeoff_prompt = _calls(calls, "Creative plan hook candidates")[0]["prompt"]
        assert "COVERAGE" in bakeoff_prompt and "app's own words" in bakeoff_prompt
        # The charge names the miss: the line falls outside the app's
        # coverage, the judge's reason rides, and the correction
        # points at the coverage the rewrite must come from.
        corrections = _calls(calls, "Hook line coverage correction")
        assert len(corrections) == 1
        charge = corrections[0]["prompt"]
        assert "falls outside the app's coverage" in charge
        assert reason in charge
        assert "Naming the feeling out loud" in charge

    def test_a_bare_body_signal_line_is_off_coverage(self, monkeypatch):
        # Kasra's calibration (Nov 29 2026): the body signal alone
        # does not establish coverage, even beside the app's world
        # and even though the line scores well on craft.
        reason = "a sore jaw and held words never touch naming a feeling out loud"
        calls = _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(BARE_SIGNAL),
            "Creative plan hook candidates": {"hooks": []},
            "Hook coverage check": _judge({BARE_SIGNAL: (False, reason)}),
            "Hook line coverage correction": _hook_reply(ON_COVERAGE_REWRITE),
        })
        out = _run(ai_service.generate_hook_line(_project(), PROFILE))
        assert out["hook_line"] == ON_COVERAGE_REWRITE
        # The rewrite keeps a body signal — and lands it inside the
        # coverage, in the app's own words.
        assert out["hook_line"].startswith("Sore jaw")
        assert "name this feeling out loud" in out["hook_line"]
        corrections = _calls(calls, "Hook line coverage correction")
        assert len(corrections) == 1
        assert "falls outside the app's coverage" in corrections[0]["prompt"]

    def test_an_on_coverage_line_pays_one_judgment_and_no_correction(self, monkeypatch):
        calls = _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(ON_COVERAGE),
            "Creative plan hook candidates": {"hooks": []},
            "Hook coverage check": _judge({}),
        })
        out = _run(ai_service.generate_hook_line(_project(), PROFILE))
        assert out["hook_line"] == ON_COVERAGE
        assert out["hook_alternates"] == []
        # The call-count expectation: exactly one batched judgment
        # over the package, and no coverage correction at all.
        assert len(_calls(calls, "Hook coverage check")) == 1
        assert not _calls(calls, "Hook line coverage correction")

    def test_persistent_off_coverage_fails_loudly(self, monkeypatch):
        calls = _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(OFF_COVERAGE),
            "Creative plan hook candidates": {"hooks": []},
            "Hook coverage check": _judge({
                OFF_COVERAGE: (False, "a blocked drain is a plumbing problem")}),
            "Hook line coverage correction": _hook_reply(OFF_COVERAGE),
        })
        with pytest.raises(RuntimeError) as exc:
            _run(ai_service.generate_hook_line(_project(), PROFILE))
        assert "coverage" in str(exc.value)
        # The bounded loop spent its two attempts and stored
        # nothing — the raise is the outcome. (Two since Kasra's
        # Dec 9 2026 call-budget order; three before it.)
        assert len(_calls(calls, "Hook line coverage correction")) == 2

    def test_an_off_coverage_alternate_never_reaches_the_stored_list(self, monkeypatch):
        calls = _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(DRAFT),
            "Creative plan hook candidates": {"hooks": [STRONG, MID]},
            "Hook coverage check": _judge({
                MID: (False, "the moment races off without naming what the app covers")}),
        })
        out = _run(ai_service.generate_hook_line(_project(), PROFILE))
        assert out["hook_line"] == STRONG
        # The bake-off ranked [draft, mid] behind the winner; the
        # judged-off-coverage mid line is dropped, never shown.
        assert out["hook_alternates"] == [DRAFT]
        assert len(_calls(calls, "Hook coverage check")) == 1

    def test_the_coverage_language_draws_on_voice_objections_and_person(self, monkeypatch):
        # Kasra's enrichment (Nov 29 2026): the app's language is
        # not only its problems and features — the hook prompt's
        # coverage instruction and the judgment's reference set both
        # draw on the recorded voice, the audience's doubts in their
        # own words, and the person the profile describes.
        calls = _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(ON_COVERAGE),
            "Creative plan hook candidates": {"hooks": []},
            "Hook coverage check": _judge({}),
        })
        out = _run(ai_service.generate_hook_line(_project(), PROFILE))
        assert out["hook_line"] == ON_COVERAGE
        draft_prompt = _calls(calls, "Hook line")[0]["prompt"]
        assert "the app's own voice:" in draft_prompt
        assert "doubts its audience voices" in draft_prompt
        assert "the person it is for" in draft_prompt
        judge_prompts = _calls(calls, "Hook coverage check")
        assert len(judge_prompts) == 1
        judge_prompt = judge_prompts[0]["prompt"]
        assert "kitchen table" in judge_prompt
        assert "I never know what I actually feel" in judge_prompt
        assert "go blank when they try to write" in judge_prompt

    def test_the_coverage_carries_linked_outcomes_moments_and_exclusions(self, monkeypatch):
        # Kasra's calibrations (Nov 29 2026): the coverage reference
        # set carries each outcome statement as a LINKED pair — the
        # outcome plus the feature that earns it, never a bare
        # outcome — the recorded usage moments ground the line, and
        # the must-not-show list stands as the judgment's explicit
        # exclusion list.
        calls = _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(ON_COVERAGE),
            "Creative plan hook candidates": {"hooks": []},
            "Hook coverage check": _judge({}),
        })
        out = _run(ai_service.generate_hook_line(_project(), PROFILE))
        assert out["hook_line"] == ON_COVERAGE
        judge_prompt = _calls(calls, "Hook coverage check")[0]["prompt"]
        assert "Hearing your own words name the feeling (earned by Voice entries)" in judge_prompt
        assert "moments it is used in:" in judge_prompt
        assert "Lying awake at night" in judge_prompt
        assert "MUST NOT SHOW" in judge_prompt
        assert "Therapy advice" in judge_prompt
        draft_prompt = _calls(calls, "Hook line")[0]["prompt"]
        assert "(earned by Voice entries)" in draft_prompt
        assert "off-coverage by definition" in draft_prompt

    def test_a_line_naming_a_must_not_show_item_is_off_coverage_by_definition(self, monkeypatch):
        therapy_line = "I'm trying to name what my therapist missed about me."
        assert len(therapy_line) <= 60
        reason = "the line leans on therapy, which the app must not show"
        calls = _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(therapy_line),
            "Creative plan hook candidates": {"hooks": []},
            "Hook coverage check": _judge({therapy_line: (False, reason)}),
            "Hook line coverage correction": _hook_reply(ON_COVERAGE),
        })
        out = _run(ai_service.generate_hook_line(_project(), PROFILE))
        assert out["hook_line"] == ON_COVERAGE
        corrections = _calls(calls, "Hook line coverage correction")
        assert len(corrections) == 1
        assert "falls outside the app's coverage" in corrections[0]["prompt"]

    def test_a_profile_with_no_coverage_stands_the_judgment_down(self, monkeypatch):
        calls = _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(ON_COVERAGE),
            "Creative plan hook candidates": {"hooks": []},
        })
        out = _run(ai_service.generate_hook_line(_project(), {}))
        assert out["hook_line"] == ON_COVERAGE
        # Nothing recorded to be outside of: no judgment call, and
        # the draft prompt carries no coverage block.
        assert not _calls(calls, "Hook coverage check")
        assert "COVERAGE" not in _calls(calls, "Hook line")[0]["prompt"]


class TestCreateAndRewriteUntouched:
    def test_the_plan_prompts_carry_no_coverage_block_and_no_judgment(self, monkeypatch):
        plan_reply = {
            "hook_line": "Naming what I felt never worked.",
            "script": "One sentence each night helped me understand the pattern. "
            "I stopped guessing what the day had done to me, and the tight "
            "feeling in my chest eased.",
            "beat_timeline": [{"start": 0, "end": 3, "label": "hook", "text": "t"}],
            "visual_direction": "v", "demo_brief": "d",
            "voice_direction": "vd", "sound_direction": "sd", "claims_used": [],
        }
        recorded = []

        async def fake_chat(**kwargs):
            recorded.append(kwargs)
            if kwargs.get("context") == "Creative plan hook candidates":
                return {"hooks": []}
            return plan_reply

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
        _run(ai_service.generate_creative_plan(
            profile={"brand_name": "Journal"}, template={"name": "T", "hook_seconds": 3},
            duration_seconds=15,
        ))
        assert not _calls(recorded, "Hook coverage check")
        for context in ("Creative plan", "Creative plan hook candidates"):
            prompts = _calls(recorded, context)
            assert prompts, f"the {context} call never happened"
            assert "the line stays inside THIS app's coverage" not in prompts[0]["prompt"]

    def test_the_hook_rewrite_carries_no_coverage_block_and_no_judgment(self, monkeypatch):
        captured = {}

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            captured["context"] = context
            captured["prompt"] = prompt
            return {"hook_line": "My breath catches, and I keep trying to say it before the words slip away."}

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        out = _run(ai_service.rewrite_hook_line(
            PROFILE, None,
            "My breath catches, holding words that sound like me before heaviness slips?",
        ))
        assert out.startswith("My breath catches")
        assert captured["context"] != "Hook coverage check"
        assert "the line stays inside THIS app's coverage" not in captured["prompt"]
