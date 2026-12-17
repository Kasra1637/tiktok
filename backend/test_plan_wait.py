"""
The plan-wait repair (Kasra's order, Dec 14 2026: "takes a
long time — fix the long wait so it happens fast as
possible", with his screenshot of the Full Video Review step:
"Regenerating plan in 50s · 5:38" and the plan still empty;
the same regeneration later failed outright — see the ladder
pins below).

The trace (backend + frontend, read end to end):

The button's flight is ONE request — CreateVideo's
generatePlanAndStrategy → POST /plan-and-strategy — running
two stages back to back: the plan (generate_creative_plan)
and the strategy built from it (generate_video_strategy).
Inside each stage the Dec 13 generation-wait repair already
holds: every raw post is charged to the stage's budget and
capped at its remaining wall clock. But each stage opened
its OWN plan budget — 48 raw requests and a 600-second
deadline apiece — so one tap could hold the founder through
the better part of twenty minutes of server work while the
client's own timeout for the flight is ten minutes, and the
plan stage's closing craft evaluation ran after its budget
had closed, uncharged and uncapped. At 5:38 nothing had
failed: the chain was spending two budgets serially on the
free route. The closing gates could not be joined to save
the wait either — each gate judges the settled set the gate
before it produced, and their rechecks are short-circuit
pairs whose second verdict is not always consumed, so no
two judges read one settled set the way the hook's closing
pair did; their order stands.

The repair, pinned here:

(a) ONE TAP, ONE BUDGET. A budget scope opened inside a
    live scope of the same label joins it. The one-pass
    endpoint opens the plan budget around both stages, so
    the whole pass — plan chain, closing evaluation,
    strategy writes — charges one ceiling and answers by
    one deadline with its best settled work: a strategy
    stage the budget stops answers with the landed plan
    (the budget's standing contract — a stopped generation
    ships what it holds), the strategy panel's rebuild
    being the standing recovery. Standalone stages, opened
    with nothing live, keep their own fresh budgets exactly
    as before.

(b) THE LADDER'S TOP RUNG. The same day's live failure —
    "Creative plan could not write a hook line inside the
    app's coverage (the hook line is off-coverage: Line
    shows a tight chest tonight and no words but …)" — was
    the Dec 7 2026 failure shape again: a body-signal line
    that never names the covered problem. (The quote's
    mid-thought cut is the plan handler's 150-character
    error slice cutting the JUDGE'S reason for display;
    no draft is ever cut — a truncated reply raises and
    retries at double tokens, the parser never salvages a
    cut object, and the finished-sentence gate refuses a
    fragment deterministically before any judging, pinned
    below.) The coverage gate's Dec 7 ladder has three
    rungs — the judge's named missing piece, the audience's
    own words, the hook rewritten as the problem itself —
    but the Dec 9 call-budget order cut the loop to two
    tries, and one rung per try meant the strongest rung
    was composed and dropped whenever all three stood, the
    freshest missing piece with it. The last try now
    carries the whole ladder; the tries stay two, the
    rungs keep their order, the first try is unchanged,
    and a writer that ignores every aim still exhausts the
    loop and fails loudly (test_plan_coverage_reground).

Nothing else moves: no judge's prompt, charge or standard,
no model string, no effort level, no temperature, no
budget number — the ceiling and the deadline are the
standing constants; the pass simply honours one of them
instead of two.
"""
import asyncio
import json
import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import ai_service


def _run(coro):
    return asyncio.run(coro)


# --- Transport harness (test_generation_wait's recorder) ---

class _Response:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status
        self.text = json.dumps(payload)

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self._payload


def _completion(content):
    return {"choices": [{"finish_reason": "stop",
                         "message": {"content": content}}]}


class _CapRecorder:
    """Stands in for httpx.AsyncClient; records every post's
    payload and the timeout kwarg it carried."""

    def __init__(self, behaviour):
        self.behaviour = behaviour
        self.posts = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def post(self, url, headers=None, json=None, timeout=None):
        self.posts.append({"payload": json, "timeout": timeout})
        outcome = self.behaviour(len(self.posts), timeout)
        if isinstance(outcome, Exception):
            raise outcome
        if isinstance(outcome, _Response):
            return outcome
        return _Response(outcome)


def _patch_cap_client(monkeypatch, behaviour):
    rec = _CapRecorder(behaviour)
    monkeypatch.setattr(ai_service.httpx, "AsyncClient", lambda *a, **k: rec)
    monkeypatch.setattr(ai_service, "OPENROUTER_API_KEY", "test")
    return rec


# --- (a) The scope itself: joining, and only joining ---

class TestSameLabelScopesJoin:
    def test_a_nested_same_label_scope_is_the_same_budget(self):
        async def drive():
            with ai_service._generation_budget_scope(
                    "plan", 48, 600) as outer:
                with ai_service._generation_budget_scope(
                        "plan", 48, 600) as inner:
                    assert inner is outer
                    inner.charge()
                # The inner scope's exit did not close the
                # generation: the outer budget is still the
                # active one, carrying the inner charge.
                assert ai_service._ACTIVE_GENERATION_BUDGET.get() is outer
                assert outer.spent == 1
            assert ai_service._ACTIVE_GENERATION_BUDGET.get() is None

        _run(drive())

    def test_a_different_label_still_replaces(self):
        # The standing behaviour the join must not widen: a
        # scope of another label opened inside a live one
        # replaces it for its span, and the outer resumes.
        async def drive():
            with ai_service._generation_budget_scope(
                    "plan", 48, 600) as outer:
                with ai_service._generation_budget_scope(
                        "hook", 24, 300) as inner:
                    assert inner is not outer
                    assert ai_service._ACTIVE_GENERATION_BUDGET.get() is inner
                assert ai_service._ACTIVE_GENERATION_BUDGET.get() is outer

        _run(drive())

    def test_unjoined_scopes_stay_fresh(self):
        # No scope live: two sequential scopes are two
        # budgets — the standalone stages' standing shape.
        with ai_service._generation_budget_scope("plan", 48, 600) as first:
            pass
        with ai_service._generation_budget_scope("plan", 48, 600) as second:
            pass
        assert first is not second


# --- (a) The pass's shape: two stages, one budget ---

@ai_service._generation_scoped(
    "plan", "PLAN_GENERATION_MAX_REQUESTS",
    "PLAN_GENERATION_DEADLINE_SECONDS")
async def _one_stage_post():
    """One plan-scoped stage making one raw post, the shape
    both of the pass's stages share."""
    return await ai_service._chat_json("s", "p", "Stage", timeout=120)


class TestThePassSharesOneBudget:
    def test_the_second_stage_spends_the_first_stages_budget(
            self, monkeypatch):
        # The endpoint's shape in miniature: an outer plan
        # scope (the endpoint's) around two scoped stages.
        # The ceiling is shrunk to two posts; the first stage
        # spends one, the second spends the last, and a third
        # stage finds the budget already spent — where two
        # budgets would have given it a fresh 48.
        monkeypatch.setattr(ai_service, "PLAN_GENERATION_MAX_REQUESTS", 2)
        rec = _patch_cap_client(
            monkeypatch, lambda _n, _t: _completion('{"a": 1}'))
        with ai_service._generation_budget_scope(
                "plan", ai_service.PLAN_GENERATION_MAX_REQUESTS,
                ai_service.PLAN_GENERATION_DEADLINE_SECONDS):
            assert _run(_one_stage_post()) == {"a": 1}
            assert _run(_one_stage_post()) == {"a": 1}
            with pytest.raises(ai_service.GenerationBudgetExhausted):
                _run(_one_stage_post())
        assert len(rec.posts) == 2

    def test_a_standalone_stage_still_gets_its_own_budget(
            self, monkeypatch):
        # The control: no outer scope — each scoped entry
        # opens a fresh budget, byte-identical to the
        # standing behaviour of the single-stage endpoints.
        monkeypatch.setattr(ai_service, "PLAN_GENERATION_MAX_REQUESTS", 2)
        rec = _patch_cap_client(
            monkeypatch, lambda _n, _t: _completion('{"a": 1}'))
        for _ in range(3):
            assert _run(_one_stage_post()) == {"a": 1}
        assert len(rec.posts) == 3

    def test_the_second_stage_answers_to_the_first_stages_clock(
            self, monkeypatch):
        # The deadline half: inside the pass's one scope, a
        # post made by the second stage is capped at the
        # FIRST stage's remaining wall clock — no fresh ten
        # minutes opens when the strategy stage starts.
        rec = _patch_cap_client(
            monkeypatch, lambda _n, _t: _completion('{"a": 1}'))
        with ai_service._generation_budget_scope("plan", 48, 0.3):
            assert _run(_one_stage_post()) == {"a": 1}
            assert _run(_one_stage_post()) == {"a": 1}
        assert len(rec.posts) == 2
        for post in rec.posts:
            assert post["timeout"] is not None
            assert 0 < post["timeout"] <= 0.3


# --- (a) The endpoint itself: one budget, and the budget
# stop ships the plan ---

class TestTheOnePassEndpoint:
    def _stub_stages(self, monkeypatch, *, plan_charge=0,
                     strategy_error=None):
        from routers import studio

        seen = {}

        async def fake_plan(project_id, payload, user_id):
            budget = ai_service._ACTIVE_GENERATION_BUDGET.get()
            seen["plan_budget"] = budget
            for _ in range(plan_charge):
                budget.charge()
            return {"id": project_id, "script_version": 1,
                    "hook_line": "the settled plan"}

        async def fake_strategy(project_id, payload, user_id):
            budget = ai_service._ACTIVE_GENERATION_BUDGET.get()
            seen["strategy_budget"] = budget
            seen["strategy_spent_on_entry"] = (
                budget.spent if budget is not None else None)
            if strategy_error is not None:
                raise strategy_error
            return {"id": project_id, "script_version": 1,
                    "strategy_version": 1}

        monkeypatch.setattr(studio, "generate_plan", fake_plan)
        monkeypatch.setattr(
            studio, "generate_project_strategy", fake_strategy)
        return studio, seen

    def _call(self, studio):
        from models import GeneratePlanAndStrategyRequest
        return _run(studio.generate_plan_and_strategy(
            project_id="p1",
            payload=GeneratePlanAndStrategyRequest(),
            user_id="u1"))

    def test_both_stages_run_under_one_budget(self, monkeypatch):
        studio, seen = self._stub_stages(monkeypatch, plan_charge=2)
        result = self._call(studio)
        assert result["strategy_version"] == 1
        # The same budget object stood over both stages, and
        # the strategy stage met it already spent by the plan
        # stage — one generation, not two.
        assert seen["plan_budget"] is not None
        assert seen["strategy_budget"] is seen["plan_budget"]
        assert seen["strategy_spent_on_entry"] == 2
        # And it closed with the pass.
        assert ai_service._ACTIVE_GENERATION_BUDGET.get() is None

    def test_a_budget_stopped_strategy_answers_with_the_plan(
            self, monkeypatch):
        # The budget's standing contract at the pass's seat:
        # the plan landed, so the pass answers with it instead
        # of erroring over the strategy that never landed.
        studio, _seen = self._stub_stages(
            monkeypatch,
            strategy_error=ai_service.GenerationBudgetExhausted(
                "the plan generation stopped at its call budget"))
        result = self._call(studio)
        assert result["script_version"] == 1
        assert result["hook_line"] == "the settled plan"
        assert "strategy_version" not in result

    def test_another_strategy_failure_still_surfaces(
            self, monkeypatch):
        # Only the budget stop ships the plan; a strategy
        # stage that fails any other way keeps the standing
        # one-error surface.
        studio, _seen = self._stub_stages(
            monkeypatch, strategy_error=RuntimeError("model unavailable"))
        with pytest.raises(RuntimeError, match="model unavailable"):
            self._call(studio)


# --- (b) The coverage ladder (the reground fixture's
# profile, angle and line shapes) ---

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

ANGLE = {
    "kind": "blank_feelings",
    "label": "Finding a name for blank feelings",
    "user_problem": "She goes blank and can't find the words for how she feels",
    "target_audience": "Adults who go blank when they try to write about their day",
    "app_feature": "Voice entries",
    "desired_emotion": "Relief",
}

# Kasra's failing shape (the reground fixture's): a tight
# chest and racing for words — the body signal and the vague
# effort, the covered problem never named. (The fixture's verb
# stands softened to "trying" since the Dec 15 2026 softening
# round, so the coverage charge stays the only one it meets.)
FAILING = "My chest tightens, I'm trying for my words before they slip."
VARIANT1 = "My chest is tight, I'm seeking my words before they slip."
COVERED = "Tight chest at night, I can't find the words for how I feel."
SCRIPT = (
    "I shake out my palms mid-step and speak aloud for a minute "
    "instead of typing it all. The tightness in my chest loosens. "
    "I still wonder what name fits."
)
REASON = "it names only a tight chest and trying for words"
MISSING = ("the covered problem named plainly — she can't find "
           "the words for how she feels")
MISSING2 = ("the cost of the blank moment, in the audience's "
            "own words for going blank")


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


def _judged_lines(prompt):
    section = prompt.split("THE LINES:\n", 1)[1]
    lines = []
    for raw in section.splitlines():
        raw = raw.strip()
        if not raw or raw.startswith("Return ONLY"):
            continue
        lines.append(raw.split(". ", 1)[1] if ". " in raw else raw)
    return lines


def _mini_judge(kwargs, missing_by_line=None):
    """The coverage judge, scripted the way the live one
    ruled: a line stands only when it names the covered
    problem in its plain words; anything else is convicted
    with the live reason and a named missing piece."""
    missing_by_line = missing_by_line or {}
    out = []
    for text in _judged_lines(kwargs["prompt"]):
        if "can't find the words" in text:
            out.append({"on_coverage": True, "reason": "",
                        "missing": ""})
        else:
            out.append({
                "on_coverage": False, "reason": REASON,
                "missing": missing_by_line.get(text, MISSING)})
    return {"verdicts": out}


def _case_fake(monkeypatch, *, writer, missing_by_line=None):
    """The reground case's harness: the draft is the failing
    hook, every other stage answers so the draft survives it,
    and the coverage correction is the caller's writer."""
    calls = []
    draft = _plan(FAILING, SCRIPT)

    async def fake(system_message, prompt, context, **kwargs):
        calls.append((context, prompt))
        if context == "Hook coverage check":
            return _mini_judge({"prompt": prompt}, missing_by_line)
        if context == "Creative plan hook candidates":
            return {"hooks": []}
        if context == "Script shift check":
            return {"stands": True, "charge": ""}
        if context == "Creative plan hook coverage correction":
            return writer(prompt)
        return draft

    monkeypatch.setattr(ai_service, "_chat_json", fake)
    return calls


def _corrections(calls):
    return [prompt for context, prompt in calls
            if context == "Creative plan hook coverage correction"]


def _coverage_checks(calls):
    return [prompt for context, prompt in calls
            if context == "Hook coverage check"]


class TestTheLadderTopRung:
    def test_the_last_try_carries_the_problem_itself(self, monkeypatch):
        # Kasra's Dec 14 2026 live failure, scripted: the
        # writer answers the missing-piece aim and the
        # audience aim with the same failing shape, and lands
        # the covered line only when the charge tells it to
        # write the hook as the problem itself. Before this
        # repair that rung was never handed over when all
        # three stood, and the plan died on the refusal.
        def writer(prompt):
            if "WRITE THE HOOK AS THE PROBLEM ITSELF" in prompt:
                return _plan(COVERED, SCRIPT)
            return _plan(VARIANT1, SCRIPT)

        calls = _case_fake(monkeypatch, writer=writer)
        result = _run(ai_service.generate_creative_plan(
            profile=PROFILE, template={"hook_seconds": 3},
            angle=ANGLE, duration_seconds=15,
        ))
        assert result["hook_line"] == COVERED
        charges = _corrections(calls)
        assert len(charges) == 2
        # The first try is the standing one: the missing
        # piece alone, the judge's reason riding the charge.
        assert "WHAT IS MISSING" in charges[0]
        assert MISSING in charges[0]
        assert REASON in charges[0]
        assert "WRITE THE HOOK AS THE PROBLEM ITSELF" not in charges[0]
        # The last try carries the whole ladder: the fresh
        # missing piece, the audience's own words, and the
        # problem itself.
        assert "WHAT IS MISSING" in charges[1]
        assert "THE AUDIENCE'S OWN WORDS" in charges[1]
        assert "WRITE THE HOOK AS THE PROBLEM ITSELF" in charges[1]

    def test_the_freshest_missing_piece_rides_the_last_try(
            self, monkeypatch):
        # The missing piece is re-read from the latest
        # verdict before each try; on the last try the piece
        # the RECHECK named — not the first draft's — is the
        # one the writer is handed.
        def writer(prompt):
            if "WRITE THE HOOK AS THE PROBLEM ITSELF" in prompt:
                return _plan(COVERED, SCRIPT)
            return _plan(VARIANT1, SCRIPT)

        calls = _case_fake(
            monkeypatch, writer=writer,
            missing_by_line={VARIANT1: MISSING2})
        result = _run(ai_service.generate_creative_plan(
            profile=PROFILE, template={"hook_seconds": 3},
            angle=ANGLE, duration_seconds=15,
        ))
        assert result["hook_line"] == COVERED
        charges = _corrections(calls)
        assert len(charges) == 2
        assert MISSING in charges[0]
        assert MISSING2 in charges[1]

    def test_a_fragment_is_never_judged_as_a_finished_line(
            self, monkeypatch):
        # The mid-thought shape from Kasra's screenshot,
        # offered as a correction candidate: the finished-
        # sentence gate refuses it deterministically, so it
        # is re-asked — never handed to the coverage judge
        # as a line to judge — and the next try lands.
        fragment = "Tight chest tonight, and no words but"
        seen = {"count": 0}

        def writer(prompt):
            seen["count"] += 1
            if seen["count"] == 1:
                return _plan(fragment, SCRIPT)
            return _plan(COVERED, SCRIPT)

        calls = _case_fake(monkeypatch, writer=writer)
        result = _run(ai_service.generate_creative_plan(
            profile=PROFILE, template={"hook_seconds": 3},
            angle=ANGLE, duration_seconds=15,
        ))
        assert result["hook_line"] == COVERED
        # Judged exactly twice: the settled draft, and the
        # landed candidate's recheck. The fragment was never
        # a judged line.
        checks = _coverage_checks(calls)
        assert len(checks) == 2
        assert all(fragment not in prompt for prompt in checks)
        # And its refusal was charged by name into the next
        # try, like every failed check at this seat.
        charges = _corrections(calls)
        assert len(charges) == 2
        assert "failed these checks" in charges[1]
