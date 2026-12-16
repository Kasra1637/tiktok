"""Create/HookSnap quality parity (Kasra's order, Dec 2 2026).

The rules TEXT was always shared — both hook prompts carry
`_spoken_line_rules_block()` — but the ENFORCEMENT was HookSnap-only.
HookSnap's hook answers to two guards before it can stand: a
hook-only hard gate (the line judged on its own — budgets and the
finished-sentence checks — and rewritten until clean) and the
coverage judge (the line judged against the app profile's coverage,
charged by name and rewritten, exhaustion failing loudly). Create's
plan hook answered to neither: it rode inside the whole-plan reply,
judged only as half of a pair, so a weak hook inside a decent plan
shipped — Kasra's witnessed line "I'm noticing where feeling lives
in body before it builds." (a dropped word, no signal, no race)
passed a plan whose other gates were all satisfied.

The claims under test:
  * The settled plan hook is run through the hook's own line gates
    at the plan's own budgets (its character ceiling — never
    HookSnap's 60-character cap): a convicted hook is rewritten
    inside the same generation and the stored plan carries the
    clean line; exhaustion fails loudly.
  * The settled plan hook is judged by `_judge_hook_coverage`
    against the plan profile's coverage, with HookSnap's exact
    contract: off-coverage is charged by name and rewritten in a
    bounded loop, re-judged before it stands; exhaustion raises;
    a judge that cannot speak leaves the plan standing; a profile
    with no recorded coverage stands the gate down and generates
    exactly as before.
  * The judge's picked moment is the plan's selected angle's
    moment (its user_problem).
  * Both guards run BEFORE `_enforce_plan_script_shift`, which
    keeps running last on the settled words.
  * HookSnap's behaviour is unchanged — its own suites are the
    proof, and this file never touches its seat.
"""

import asyncio

import pytest


def _run(coro):
    return asyncio.run(coro)


# A Vocolens-like profile with a clear coverage a line can sit
# inside or outside of (the test_hook_coverage fixture's shape).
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

# Clean under every plan gate and inside the coverage: signal
# first, one object, the effort live in it, inside the 3-second plan
# ceiling (60) — the ceiling is the plan's own, and this line
# standing under it is not HookSnap's cap doing the work.
HOOK = "I'm trying to name this tight feeling before it slips away."
assert len(HOOK) == 59

# The compliant script (the shift test's shape): action, the shift
# as its own sentence, the open wonder last — inside the 15-second
# plan's delivery band beside HOOK.
SCRIPT = (
    "I shake out my palms mid-step and speak aloud for a minute "
    "instead of typing it all. The tightness in my chest loosens. "
    "I still wonder what name fits."
)

# Structurally perfect, wholly off-coverage: a plumbing pain the
# profile nowhere covers — inside every budget and pair gate, so
# only the coverage judgment can charge it.
OFF_COVERAGE = "I'm trying to unclog this drain before the sink floods."
assert len(OFF_COVERAGE) == 55

# A hook the line gates convict on their own arithmetic: no
# terminator, and the thought cut off on a dangling word.
UNFINISHED = "I'm trying to name the feeling and"

# A clean line past 60 characters: it must stand at a plan budget
# above 60 — the parity gate holds the plan's own ceiling, never
# HookSnap's cap.
LONG_CLEAN = "Tight chest at night, I'm trying to name it before it fades away."
assert 60 < len(LONG_CLEAN) <= 70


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


def _judge_reply(prompt, verdicts_by_line):
    """A 'Hook coverage check' reply aligned to the prompt's lines.

    `verdicts_by_line` maps a line's exact text to (on_coverage,
    reason); a line the map does not name judges on-coverage — the
    test_hook_coverage judge's contract.
    """
    section = prompt.split("THE LINES:\n", 1)[1]
    out = []
    for raw in section.splitlines():
        raw = raw.strip()
        if not raw or raw.startswith("Return ONLY"):
            continue
        text = raw.split(". ", 1)[1] if ". " in raw else raw
        on_coverage, reason = verdicts_by_line.get(text, (True, ""))
        out.append({"on_coverage": on_coverage, "reason": reason})
    return {"verdicts": out}


def _plan_fake(monkeypatch, draft, *, coverage_map=None, coverage_error=None,
               line_correction=None, coverage_correction=None):
    """A context-dispatching _chat_json fake for the plan chain.

    Every stage of the chain is answered so the draft survives it
    unchanged (no bake-off candidates, the shift judge stands the
    script), except the two new guards' seats, which the caller
    scripts. Returns the (context, prompt) calls in order.
    """
    import ai_service

    calls = []

    async def fake(system_message, prompt, context, **kwargs):
        calls.append((context, prompt))
        if context == "Hook coverage check":
            if coverage_error is not None:
                raise coverage_error
            return _judge_reply(prompt, coverage_map or {})
        if context == "Creative plan hook candidates":
            return {"hooks": []}
        if context == "Script shift check":
            return {"stands": True, "charge": ""}
        if context == "Creative plan hook correction":
            return line_correction
        if context == "Creative plan hook coverage correction":
            return coverage_correction
        return draft

    monkeypatch.setattr(ai_service, "_chat_json", fake)
    return calls


def _contexts(calls):
    return [context for context, _prompt in calls]


class TestPlanHookLineIssues:
    def test_a_clean_line_passes(self):
        import ai_service

        assert ai_service._plan_hook_line_issues(
            HOOK, hook_budget=60, allows_question=False) == []

    def test_an_unfinished_line_is_convicted(self):
        import ai_service

        issues = ai_service._plan_hook_line_issues(
            UNFINISHED, hook_budget=60, allows_question=False)
        assert issues
        assert any("unfinished" in issue for issue in issues)

    def test_a_missing_line_is_convicted(self):
        import ai_service

        assert ai_service._plan_hook_line_issues(
            "", hook_budget=60, allows_question=False)

    def test_the_plan_budget_binds_not_hooksnaps_cap(self):
        import ai_service

        # 65 characters: over HookSnap's 60 cap, inside a plan
        # budget of 70 — the line stands at the plan's own number.
        assert ai_service._plan_hook_line_issues(
            LONG_CLEAN, hook_budget=70, allows_question=False) == []
        assert ai_service._plan_hook_line_issues(
            LONG_CLEAN, hook_budget=60, allows_question=False)

    def test_a_question_is_convicted_only_when_the_plan_allows_none(self):
        import ai_service

        line = "Why does my chest tighten every single night?"
        assert ai_service._plan_hook_line_issues(
            line, hook_budget=60, allows_question=False)
        assert ai_service._plan_hook_line_issues(
            line, hook_budget=60, allows_question=True) == []


class TestPlanHookLineGate:
    def _guard(self, result, hook, script, monkeypatch, correction):
        import ai_service

        calls = []

        async def fake(system_message, prompt, context, **kwargs):
            calls.append(context)
            return correction

        monkeypatch.setattr(ai_service, "_chat_json", fake)
        out = _run(ai_service._enforce_plan_hook_line_gates(
            result, hook, script,
            system_message="sys", prompt="prompt",
            hook_budget=60, middle_budget=1000,
            allows_question=False, script_band=None,
        ))
        return out, calls

    def test_a_convicted_hook_is_rewritten_and_the_plan_carries_the_clean_line(
            self, monkeypatch):
        (result, hook, script), calls = self._guard(
            _plan(UNFINISHED, SCRIPT), UNFINISHED, SCRIPT,
            monkeypatch, _plan(HOOK, SCRIPT))
        assert hook == HOOK
        assert script == SCRIPT
        assert result["hook_line"] == HOOK
        assert calls == ["Creative plan hook correction"]

    def test_a_clean_hook_pays_no_correction_call(self, monkeypatch):
        import ai_service

        async def fake(system_message, prompt, context, **kwargs):
            raise AssertionError("no call should be made")

        monkeypatch.setattr(ai_service, "_chat_json", fake)
        result, hook, script = _run(ai_service._enforce_plan_hook_line_gates(
            _plan(HOOK, SCRIPT), HOOK, SCRIPT,
            system_message="sys", prompt="prompt",
            hook_budget=60, middle_budget=1000,
            allows_question=False, script_band=None,
        ))
        assert (hook, script) == (HOOK, SCRIPT)
        assert result["hook_line"] == HOOK

    def test_a_hook_that_never_cleans_up_fails_loudly(self, monkeypatch):
        with pytest.raises(RuntimeError, match="hook's own checks"):
            self._guard(
                _plan(UNFINISHED, SCRIPT), UNFINISHED, SCRIPT,
                monkeypatch, _plan(UNFINISHED, SCRIPT))


class TestPlanCoverageGate:
    def test_an_off_coverage_hook_is_charged_by_name_and_rewritten(
            self, monkeypatch):
        reason = "a blocked drain is a plumbing problem; the app covers naming feelings out loud"
        calls = _plan_fake(
            monkeypatch, _plan(OFF_COVERAGE, SCRIPT),
            coverage_map={OFF_COVERAGE: (False, reason)},
            coverage_correction=_plan(HOOK, SCRIPT),
        )
        import ai_service

        result = _run(ai_service.generate_creative_plan(
            profile=PROFILE, template={"hook_seconds": 3},
            duration_seconds=15,
        ))
        # The stored plan carries the on-coverage rewrite.
        assert result["hook_line"] == HOOK
        assert result["script"] == SCRIPT
        contexts = _contexts(calls)
        # Judged, corrected once, re-judged before it stands.
        assert contexts.count("Hook coverage check") == 2
        assert contexts.count("Creative plan hook coverage correction") == 1
        # The charge names the line, the judge's reason, and the
        # coverage the rewrite must come from.
        charge = next(
            prompt for context, prompt in calls
            if context == "Creative plan hook coverage correction")
        assert OFF_COVERAGE in charge
        assert "falls outside the app's coverage" in charge
        assert reason in charge
        assert "Naming the feeling out loud" in charge

    def test_an_on_coverage_hook_pays_one_judgment_and_no_correction(
            self, monkeypatch):
        calls = _plan_fake(monkeypatch, _plan(HOOK, SCRIPT))
        import ai_service

        result = _run(ai_service.generate_creative_plan(
            profile=PROFILE, template={"hook_seconds": 3},
            duration_seconds=15,
        ))
        assert result["hook_line"] == HOOK
        contexts = _contexts(calls)
        assert contexts.count("Hook coverage check") == 1
        assert "Creative plan hook coverage correction" not in contexts

    def test_persistent_off_coverage_fails_loudly(self, monkeypatch):
        calls = _plan_fake(
            monkeypatch, _plan(OFF_COVERAGE, SCRIPT),
            coverage_map={OFF_COVERAGE: (False, "a plumbing problem")},
            coverage_correction=_plan(OFF_COVERAGE, SCRIPT),
        )
        import ai_service

        with pytest.raises(RuntimeError, match="coverage"):
            _run(ai_service.generate_creative_plan(
                profile=PROFILE, template={"hook_seconds": 3},
                duration_seconds=15,
            ))
        # The bounded loop spent its two attempts and stored
        # nothing — the raise is the outcome. (Two since Kasra's
        # Dec 9 2026 call-budget order; three before it.)
        assert _contexts(calls).count(
            "Creative plan hook coverage correction") == 2

    def test_a_silent_judge_leaves_the_plan_standing(self, monkeypatch):
        # The advisory stages' standing contract, HookSnap's
        # exactly: a judge that cannot speak never refuses a plan
        # the hard gates accepted — its failure is logged inside
        # the judge, and the draft ships unjudged.
        _plan_fake(
            monkeypatch, _plan(OFF_COVERAGE, SCRIPT),
            coverage_error=RuntimeError("provider down"),
        )
        import ai_service

        result = _run(ai_service.generate_creative_plan(
            profile=PROFILE, template={"hook_seconds": 3},
            duration_seconds=15,
        ))
        assert result["hook_line"] == OFF_COVERAGE

    def test_a_profile_with_no_coverage_generates_exactly_as_before(
            self, monkeypatch):
        calls = _plan_fake(monkeypatch, _plan(HOOK, SCRIPT))
        import ai_service

        result = _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3},
            duration_seconds=15,
        ))
        assert result["hook_line"] == HOOK
        contexts = _contexts(calls)
        # Nothing recorded to be outside of: no judgment call, no
        # correction call — the gate stood down whole.
        assert "Hook coverage check" not in contexts
        assert "Creative plan hook coverage correction" not in contexts

    def test_the_judge_is_told_the_angles_moment(self, monkeypatch):
        # The picked moment at the plan seat is the selected
        # angle's moment (its user_problem): the situation the
        # founder picked for this video, coverage by definition.
        moment = "Lying awake at night, the feeling still has no name"
        calls = _plan_fake(monkeypatch, _plan(HOOK, SCRIPT))
        import ai_service

        result = _run(ai_service.generate_creative_plan(
            profile=PROFILE, template={"hook_seconds": 3},
            angle={"kind": "blank_at_night", "user_problem": moment},
            duration_seconds=15,
        ))
        assert result["hook_line"] == HOOK
        judge_prompts = [
            prompt for context, prompt in calls
            if context == "Hook coverage check"]
        assert len(judge_prompts) == 1
        assert "THE PICKED MOMENT" in judge_prompts[0]
        assert moment in judge_prompts[0]

    def test_the_coverage_gate_runs_before_the_shift_gate(self, monkeypatch):
        calls = _plan_fake(
            monkeypatch, _plan(OFF_COVERAGE, SCRIPT),
            coverage_map={OFF_COVERAGE: (False, "a plumbing problem")},
            coverage_correction=_plan(HOOK, SCRIPT),
        )
        import ai_service

        _run(ai_service.generate_creative_plan(
            profile=PROFILE, template={"hook_seconds": 3},
            duration_seconds=15,
        ))
        contexts = _contexts(calls)
        # Both new guards settle the hook before the shift gate
        # judges the ending — the shift gate still runs last.
        assert contexts.index("Hook coverage check") < contexts.index(
            "Script shift check")
        assert contexts.index(
            "Creative plan hook coverage correction") < contexts.index(
            "Script shift check")

    def test_a_coverage_rewrite_that_breaks_the_line_gates_is_refused(
            self, monkeypatch):
        # The coverage loop holds its candidates to the hook's own
        # gates too: a rewrite that lands inside the coverage but
        # arrives unfinished is charged and rewritten again, never
        # shipped.
        calls = _plan_fake(
            monkeypatch, _plan(OFF_COVERAGE, SCRIPT),
            coverage_map={OFF_COVERAGE: (False, "a plumbing problem")},
            coverage_correction=_plan(UNFINISHED, SCRIPT),
        )
        import ai_service

        with pytest.raises(RuntimeError, match="coverage"):
            _run(ai_service.generate_creative_plan(
                profile=PROFILE, template={"hook_seconds": 3},
                duration_seconds=15,
            ))
        # Two corrections since Kasra's Dec 9 2026 call-budget
        # order (three before it).
        assert _contexts(calls).count(
            "Creative plan hook coverage correction") == 2
