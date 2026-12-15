"""
The call-budget round (Kasra's order, Dec 9 2026): one user
generation must never again burn dozens of model calls and then
error with nothing saved.

The diagnosis this round answers to, proven from the code: one
HookSnap generation was 4 logical calls clean and up to ~46 raw
requests worst case; one Create generation 8 clean and up to
~91 raw — _chat_json gave writers AND judges two attempts, every
call reasoned at extra-high, correction loops ran three attempts
each, and several gates raised on exhaustion, so a fully
convicted generation spent everything and saved nothing. The
free listing caps at 20 requests a minute, and failed requests
spend the day too.

These pin the round's four parts:
(a) a generation stopped by its budget SHIPS the best settled
    draft it holds instead of raising — on both pages' paths
    (one exception since Kasra's Dec 14 2026 ruling: the plan
    coverage gate no longer ships a hook its judge convicted
    when the budget stops its corrections — it raises, pinned
    at the end of TestShipOnBudgetStop and in test_plan_cap);
(b) the budget actually stops further calls once hit — the
    charge at _post_chat raises before the request is spent,
    counting every raw post (first try, temperature retry and
    the Ember fallback alike);
(c) judge calls go out with attempts=1 and high reasoning
    while writer calls keep their attempts and extra-high;
(d) every generation correction loop runs two attempts.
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


# --- Transport harness (test_ai_json_calls' recorder pattern) ---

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


class _Recorder:
    """Stands in for httpx.AsyncClient and records the payloads."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.payloads = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def post(self, url, headers=None, json=None):
        self.payloads.append(json)
        payload = self.responses[
            min(len(self.payloads) - 1, len(self.responses) - 1)]
        if isinstance(payload, _Response):
            return payload
        return _Response(payload)


def _completion(content, finish_reason="stop"):
    return {"choices": [{"finish_reason": finish_reason,
                         "message": {"content": content}}]}


def _patch_client(monkeypatch, responses):
    rec = _Recorder(responses)
    monkeypatch.setattr(ai_service.httpx, "AsyncClient", lambda *a, **k: rec)
    monkeypatch.setattr(ai_service, "OPENROUTER_API_KEY", "test")
    return rec


# --- Fixtures shared by the flow tests (the coverage suites'
# Vocolens profile and line shapes) ---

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

# Structurally perfect, wholly off-coverage (the coverage suites'
# line): inside every budget and gate, so only the coverage
# judgment can charge it.
OFF_COVERAGE = "I'm trying to unclog this drain before the sink floods."
assert len(OFF_COVERAGE) == 55

ON_COVERAGE = "I'm racing to name this tight feeling before it slips away."
assert len(ON_COVERAGE) <= 60

# A finished line past HookSnap's 60-character cap: the draft
# loop's own gates convict it on arithmetic alone.
OVERLONG = "I'm racing to name this tight heavy draining feeling before it slips away."
assert len(OVERLONG) > 60 and OVERLONG.endswith(".")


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


def _coverage_judge(verdicts):
    """A 'Hook coverage check' reply builder (the coverage
    suites' contract): verdicts maps a line's exact text to
    (on_coverage, reason); unmapped lines judge on-coverage."""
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


def _stub_chat(monkeypatch, replies_by_context):
    """Script _chat_json by call context: a dict is returned, an
    Exception raised, a callable called with the call kwargs;
    unscripted contexts return {}. Records every call's kwargs."""
    calls = []

    async def fake_chat(*args, **kwargs):
        if args:
            # A few seats call _chat_json positionally
            # (system_message, prompt, context, ...).
            kwargs.setdefault("system_message", args[0] if len(args) > 0 else None)
            kwargs.setdefault("prompt", args[1] if len(args) > 1 else None)
            kwargs.setdefault("context", args[2] if len(args) > 2 else None)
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


# --- The plan chain's fixtures (the parity suite's shapes) ---

HOOK = "I'm racing to name this tight feeling before it slips away."
assert len(HOOK) == 59

SCRIPT = (
    "I shake out my palms mid-step and speak aloud for a minute "
    "instead of typing it all. The tightness in my chest loosens. "
    "I still wonder what name fits."
)

# Complete sentences, far past a 12-second script's ceiling: the
# editorial loop convicts it on length alone.
LONG_SCRIPT = (SCRIPT + " " + SCRIPT + " " + SCRIPT)

UNFINISHED = "I'm racing to name the feeling and"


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


def _stub_plan_chat(monkeypatch, handlers, draft):
    """The parity suite's plan fake: every stage answered so the
    draft survives unchanged, except the seats the caller scripts
    in `handlers` (context -> dict | Exception | callable)."""
    calls = []

    async def fake(system_message=None, prompt=None, context=None, **kwargs):
        calls.append({"context": context, "prompt": prompt, "kwargs": kwargs})
        if context in handlers:
            reply = handlers[context]
            if isinstance(reply, Exception):
                raise reply
            if callable(reply):
                return reply({"prompt": prompt, "kwargs": kwargs})
            return reply
        if context == "Hook coverage check":
            return _coverage_judge({})({"prompt": prompt})
        if context == "Creative plan hook candidates":
            return {"hooks": []}
        if context == "Script shift check":
            return {"stands": True, "charge": ""}
        return draft

    monkeypatch.setattr(ai_service, "_chat_json", fake)
    return calls


def _plan_contexts(calls):
    return [c["context"] for c in calls]


class TestBudgetNumbers:
    def test_the_budgets_are_three_times_the_clean_paths(self):
        # Clean raw paths measured by the diagnosis: ~8 requests
        # for a HookSnap hook, ~16 for a Create plan. The ceilings
        # sit at three times clean — room for ordinary correction,
        # never room for the burn.
        assert ai_service.HOOK_GENERATION_MAX_REQUESTS == 24
        assert ai_service.PLAN_GENERATION_MAX_REQUESTS == 48
        assert ai_service.HOOK_GENERATION_DEADLINE_SECONDS == 300
        assert ai_service.PLAN_GENERATION_DEADLINE_SECONDS == 600

    def test_judges_reason_at_high_and_writers_stay_extra_high(self):
        assert ai_service.JUDGE_REASONING_EFFORT == "high"
        assert ai_service.REASONING_EFFORT == "xhigh"
        assert ai_service.PLAN_CHAIN_REASONING_EFFORT == "xhigh"
        assert ai_service.CHAT_TEMPERATURE == 0.4


class TestBudgetStopsCalls:
    def test_the_charge_stops_further_calls_once_the_ceiling_is_hit(
            self, monkeypatch):
        rec = _patch_client(monkeypatch, [_completion('{"a": 1}')])
        with ai_service._generation_budget_scope("hook", 2, 600):
            assert _run(ai_service._chat_json("s", "p", "Ctx")) == {"a": 1}
            assert _run(ai_service._chat_json("s", "p", "Ctx")) == {"a": 1}
            with pytest.raises(ai_service.GenerationBudgetExhausted):
                _run(ai_service._chat_json("s", "p", "Ctx"))
        # The third call never reached the provider: the charge
        # raises before the request is spent.
        assert len(rec.payloads) == 2

    def test_the_deadline_stops_calls_the_same_way(self, monkeypatch):
        rec = _patch_client(monkeypatch, [_completion('{"a": 1}')])
        with ai_service._generation_budget_scope("hook", 24, 0):
            with pytest.raises(ai_service.GenerationBudgetExhausted):
                _run(ai_service._chat_json("s", "p", "Ctx"))
        assert rec.payloads == []

    def test_outside_a_generation_no_budget_binds(self, monkeypatch):
        rec = _patch_client(monkeypatch, [_completion('{"a": 1}')])
        assert _run(ai_service._chat_json("s", "p", "Ctx")) == {"a": 1}
        assert len(rec.payloads) == 1

    def test_the_ember_fallback_post_is_charged_too(self, monkeypatch):
        # Kasra's Dec 8 fallback stands untouched — one retry on
        # the old Ember when 1.1 fails — but the fallback post is
        # a raw request against the same caps, so it is charged:
        # with one request of budget left, the first post spends
        # it, the failure is seen, and the budget stops the
        # fallback before it is sent.
        rec = _patch_client(monkeypatch, [_Response({"error": "x"}, status=500)])
        with ai_service._generation_budget_scope("hook", 1, 600):
            with pytest.raises(ai_service.GenerationBudgetExhausted):
                _run(ai_service._chat_json("s", "p", "Ctx"))
        assert len(rec.payloads) == 1


class TestJudgeEconomy:
    """Every verdict-only call: one attempt, high reasoning."""

    def _judge_kwargs(self, monkeypatch, invoke):
        calls = _stub_chat(monkeypatch, {})
        _run(invoke())
        assert len(calls) == 1
        return calls[0]

    def test_direction_relevance_judge(self, monkeypatch):
        kwargs = self._judge_kwargs(monkeypatch, lambda: ai_service._judge_direction_relevance(
            PROFILE, "location", ["A quiet bedroom", "A busy airport"]))
        assert kwargs["attempts"] == 1
        assert kwargs["reasoning_effort"] == "high"

    def test_outcome_coverage_judge(self, monkeypatch):
        kwargs = self._judge_kwargs(monkeypatch, lambda: ai_service._judge_outcome_coverage(
            ["A line"], PROFILE))
        assert kwargs["attempts"] == 1
        assert kwargs["reasoning_effort"] == "high"

    def test_script_shift_judge(self, monkeypatch):
        kwargs = self._judge_kwargs(monkeypatch, lambda: ai_service._judge_script_shift(
            HOOK, SCRIPT))
        assert kwargs["attempts"] == 1
        assert kwargs["reasoning_effort"] == "high"

    def test_script_answer_judge(self, monkeypatch):
        kwargs = self._judge_kwargs(monkeypatch, lambda: ai_service._judge_script_answer(
            HOOK, SCRIPT))
        assert kwargs["attempts"] == 1
        assert kwargs["reasoning_effort"] == "high"

    def test_script_lock_in_judge(self, monkeypatch):
        kwargs = self._judge_kwargs(monkeypatch, lambda: ai_service._judge_script_lock_in(
            HOOK, SCRIPT, PROFILE))
        assert kwargs["attempts"] == 1
        assert kwargs["reasoning_effort"] == "high"

    def test_hook_coverage_judge(self, monkeypatch):
        kwargs = self._judge_kwargs(monkeypatch, lambda: ai_service._judge_hook_coverage(
            [ON_COVERAGE], PROFILE, ""))
        assert kwargs["attempts"] == 1
        assert kwargs["reasoning_effort"] == "high"

    def test_hook_opening_judge(self, monkeypatch):
        kwargs = self._judge_kwargs(monkeypatch, lambda: ai_service._judge_hook_opening(
            [ON_COVERAGE], "feeling"))
        assert kwargs["attempts"] == 1
        assert kwargs["reasoning_effort"] == "high"

    def test_angle_title_judge(self, monkeypatch):
        kwargs = self._judge_kwargs(monkeypatch, lambda: ai_service._judge_angle_titles(
            [{"label": "Naming a feeling at night"}]))
        assert kwargs["attempts"] == 1
        assert kwargs["reasoning_effort"] == "high"

    def test_craft_evaluation(self, monkeypatch):
        kwargs = self._judge_kwargs(monkeypatch, lambda: ai_service.assess_spoken_quality_with_model(
            HOOK, SCRIPT))
        assert kwargs["attempts"] == 1
        assert kwargs["reasoning_effort"] == "high"

    def test_a_judge_whose_one_attempt_is_unusable_stands_down(
            self, monkeypatch):
        # The judge's standing failure contract, unchanged: one
        # attempt, an unusable reply, and the subject stands
        # unjudged (None) — never a retry, never a refusal.
        _stub_chat(monkeypatch, {"Script shift check": {"nonsense": True}})
        assert _run(ai_service._judge_script_shift(HOOK, SCRIPT)) is None


class TestWriterEconomy:
    def test_the_hook_draft_writer_keeps_two_attempts(self, monkeypatch):
        calls = _stub_chat(monkeypatch, {
            "Hook line": _hook_reply(ON_COVERAGE),
            "Creative plan hook candidates": {"hooks": []},
            "Hook coverage check": _coverage_judge({}),
        })
        _run(ai_service.generate_hook_line(_project(), PROFILE))
        draft_calls = _calls(calls, "Hook line")
        assert len(draft_calls) == 1
        assert draft_calls[0]["attempts"] == 2
        # No lighter override: the writer reasons at the default
        # extra-high pin.
        assert draft_calls[0].get("reasoning_effort") is None

    def test_the_plan_writer_keeps_the_chain_reasoning(self, monkeypatch):
        calls = _stub_plan_chat(monkeypatch, {}, _plan(HOOK, SCRIPT))
        _run(ai_service.generate_creative_plan(
            profile=PROFILE, template={"hook_seconds": 3},
            duration_seconds=15))
        plan_calls = [c for c in calls if c["context"] == "Creative plan"]
        assert len(plan_calls) == 1
        assert plan_calls[0]["kwargs"]["reasoning_effort"] == "xhigh"

    def test_the_strategy_writer_keeps_three_attempts(self, monkeypatch):
        calls = []

        async def fake(**kwargs):
            calls.append(kwargs)
            raise RuntimeError("stop after the writer call")

        monkeypatch.setattr(ai_service, "_chat_json", fake)
        with pytest.raises(RuntimeError, match="stop after the writer call"):
            _run(ai_service.generate_video_strategy(
                profile=PROFILE, template={"hook_seconds": 3},
                plan=_plan(HOOK, SCRIPT), total_duration=15))
        strategy_calls = _calls(calls, "Video strategy")
        assert len(strategy_calls) == 1
        assert strategy_calls[0]["attempts"] == 3
        assert strategy_calls[0]["reasoning_effort"] == "xhigh"


class TestLoopBoundsAreTwo:
    def test_the_hook_draft_loop_runs_two_attempts(self, monkeypatch):
        calls = _stub_chat(monkeypatch, {
            "Hook line": _hook_reply(OVERLONG),
        })
        with pytest.raises(RuntimeError, match="hook could not be written"):
            _run(ai_service.generate_hook_line(_project(), PROFILE))
        assert len(_calls(calls, "Hook line")) == 2

    def test_the_hook_coverage_loop_runs_two_attempts(self, monkeypatch):
        reason = "a blocked drain is a plumbing problem"
        calls = _stub_chat(monkeypatch, {
            "Hook line": _hook_reply(OFF_COVERAGE),
            "Creative plan hook candidates": {"hooks": []},
            "Hook coverage check": _coverage_judge(
                {OFF_COVERAGE: (False, reason)}),
            "Hook line coverage correction": _hook_reply(OFF_COVERAGE),
        })
        with pytest.raises(RuntimeError, match="coverage"):
            _run(ai_service.generate_hook_line(_project(), PROFILE))
        assert len(_calls(calls, "Hook line coverage correction")) == 2

    def test_the_plan_hook_line_gate_runs_two_attempts(self, monkeypatch):
        calls = []

        async def fake(system_message=None, prompt=None, context=None, **kwargs):
            calls.append(context)
            return _plan(UNFINISHED, SCRIPT)

        monkeypatch.setattr(ai_service, "_chat_json", fake)
        with pytest.raises(RuntimeError, match="hook's own checks"):
            _run(ai_service._enforce_plan_hook_line_gates(
                _plan(UNFINISHED, SCRIPT), UNFINISHED, SCRIPT,
                system_message="sys", prompt="prompt",
                hook_budget=60, middle_budget=1000,
                allows_question=False, script_band=None))
        assert calls.count("Creative plan hook correction") == 2

    def test_the_plan_coverage_gate_runs_two_attempts(self, monkeypatch):
        calls = _stub_plan_chat(monkeypatch, {
            "Hook coverage check": _coverage_judge(
                {OFF_COVERAGE: (False, "a plumbing problem")}),
            "Creative plan hook coverage correction": _plan(OFF_COVERAGE, SCRIPT),
        }, _plan(OFF_COVERAGE, SCRIPT))
        with pytest.raises(RuntimeError, match="coverage"):
            _run(ai_service.generate_creative_plan(
                profile=PROFILE, template={"hook_seconds": 3},
                duration_seconds=15))
        assert _plan_contexts(calls).count(
            "Creative plan hook coverage correction") == 2

    def test_the_plan_shift_gate_runs_two_attempts(self, monkeypatch):
        async def convict(hook, script):
            return False, "its ending merges the shift into the last line"

        monkeypatch.setattr(ai_service, "_judge_script_shift", convict)
        calls = []

        async def fake(system_message=None, prompt=None, context=None, **kwargs):
            calls.append(context)
            return _plan(HOOK, SCRIPT)

        monkeypatch.setattr(ai_service, "_chat_json", fake)
        with pytest.raises(RuntimeError, match="shift"):
            _run(ai_service._enforce_plan_script_shift(
                _plan(HOOK, SCRIPT), HOOK, SCRIPT,
                system_message="sys", prompt="prompt",
                hook_budget=60, middle_budget=1000,
                allows_question=False, script_band=None))
        assert calls.count("Creative plan shift correction") == 2

    def test_the_plan_answer_gate_runs_two_attempts_and_ships(
            self, monkeypatch):
        async def convict(hook, script, **kwargs):
            return False, "its first sentence does not answer the hook"

        monkeypatch.setattr(ai_service, "_judge_script_answer", convict)

        async def stands(hook, script):
            return True, ""

        monkeypatch.setattr(ai_service, "_judge_script_shift", stands)
        calls = []

        async def fake(system_message=None, prompt=None, context=None, **kwargs):
            calls.append(context)
            return _plan(HOOK, SCRIPT)

        monkeypatch.setattr(ai_service, "_chat_json", fake)
        result, hook, script = _run(ai_service._enforce_plan_script_answer(
            _plan(HOOK, SCRIPT), HOOK, SCRIPT,
            system_message="sys", prompt="prompt",
            hook_budget=60, middle_budget=1000,
            allows_question=False, certified_outcome="",
            script_band=None))
        # The answer gate's standing contract: exhaustion ships
        # the settled plan rather than failing it.
        assert (hook, script) == (HOOK, SCRIPT)
        assert calls.count("Creative plan answer correction") == 2

    def test_the_plan_lock_in_gate_runs_two_attempts_and_ships(
            self, monkeypatch):
        async def convict(hook, script, facts):
            return False, "its opening sentences do not lock in"

        monkeypatch.setattr(ai_service, "_judge_script_lock_in", convict)

        async def stands(hook, script):
            return True, ""

        monkeypatch.setattr(ai_service, "_judge_script_shift", stands)
        calls = []

        async def fake(system_message=None, prompt=None, context=None, **kwargs):
            calls.append(context)
            return _plan(HOOK, SCRIPT)

        monkeypatch.setattr(ai_service, "_chat_json", fake)
        result, hook, script = _run(ai_service._enforce_plan_script_lock_in(
            _plan(HOOK, SCRIPT), HOOK, SCRIPT,
            system_message="sys", prompt="prompt",
            hook_budget=60, middle_budget=1000,
            allows_question=False, script_band=None, facts=PROFILE))
        assert (hook, script) == (HOOK, SCRIPT)
        assert calls.count("Creative plan lock-in correction") == 2

    def test_the_editorial_loop_runs_two_attempts(self, monkeypatch):
        calls = _stub_plan_chat(monkeypatch, {}, _plan(HOOK, LONG_SCRIPT))
        with pytest.raises(RuntimeError, match="could not produce complete"):
            _run(ai_service.generate_creative_plan(
                profile=PROFILE, template={"hook_seconds": 3},
                duration_seconds=15))
        assert _plan_contexts(calls).count("Creative plan") == 2


class TestShipOnBudgetStop:
    def test_the_hook_coverage_gate_ships_the_settled_package(
            self, monkeypatch):
        # The draft stands, the coverage judge convicts it, and
        # the budget dies on the first correction: the settled
        # package ships as it stands instead of raising.
        reason = "a blocked drain is a plumbing problem"
        calls = _stub_chat(monkeypatch, {
            "Hook line": _hook_reply(OFF_COVERAGE),
            "Creative plan hook candidates": {"hooks": []},
            "Hook coverage check": _coverage_judge(
                {OFF_COVERAGE: (False, reason)}),
            "Hook line coverage correction":
                ai_service.GenerationBudgetExhausted("budget spent"),
        })
        out = _run(ai_service.generate_hook_line(_project(), PROFILE))
        assert out["hook_line"] == OFF_COVERAGE

    def test_the_draft_loop_ships_the_best_reply_it_holds(
            self, monkeypatch):
        # The first reply is a real line that fails the cap; the
        # budget dies on its correction: the line ships as the
        # draft (the later stages still judge it) instead of the
        # generation erroring over a line it could have shown.
        replies = iter([
            _hook_reply(OVERLONG),
            ai_service.GenerationBudgetExhausted("budget spent"),
        ])

        def draft_reply(kwargs):
            reply = next(replies)
            if isinstance(reply, Exception):
                raise reply
            return reply

        calls = _stub_chat(monkeypatch, {
            "Hook line": draft_reply,
            "Creative plan hook candidates": {"hooks": []},
            "Hook coverage check": _coverage_judge({}),
        })
        out = _run(ai_service.generate_hook_line(_project(), PROFILE))
        assert out["hook_line"] == OVERLONG

    def test_the_draft_loop_still_raises_when_no_draft_exists(
            self, monkeypatch):
        # The one surviving raise on this path: the very first
        # draft write dies on the budget — there is nothing to
        # ship, and the stop names itself.
        _stub_chat(monkeypatch, {
            "Hook line": ai_service.GenerationBudgetExhausted("budget spent"),
        })
        with pytest.raises(ai_service.GenerationBudgetExhausted):
            _run(ai_service.generate_hook_line(_project(), PROFILE))

    def test_the_editorial_loop_ships_the_last_complete_draft(
            self, monkeypatch):
        # The first plan is complete but over-long; the budget
        # dies on its correction: the draft ships as settled and
        # the chain finishes on it.
        replies = iter([
            _plan(HOOK, LONG_SCRIPT),
            ai_service.GenerationBudgetExhausted("budget spent"),
        ])

        def plan_reply(kwargs):
            reply = next(replies)
            if isinstance(reply, Exception):
                raise reply
            return reply

        calls = _stub_plan_chat(monkeypatch, {
            "Creative plan": plan_reply,
            # If the craft bar calls for its one advisory retry,
            # the retry is the same over-long draft: it carries
            # hard issues, so the settled draft is kept — the
            # ship assertion below never rides on a craft score.
            "Creative plan craft correction": _plan(HOOK, LONG_SCRIPT),
        }, _plan(HOOK, SCRIPT))
        result = _run(ai_service.generate_creative_plan(
            profile=PROFILE, template={"hook_seconds": 3},
            duration_seconds=15))
        assert result["hook_line"] == HOOK
        assert result["script"] == LONG_SCRIPT

    def test_the_plan_hook_line_gate_ships_the_settled_plan(
            self, monkeypatch):
        # A real budget scope, spent before the gate runs: the
        # gate makes no call at all and returns the settled plan
        # instead of raising on its convicted hook.
        async def no_call(**kwargs):
            raise AssertionError("no call should be made")

        monkeypatch.setattr(ai_service, "_chat_json", no_call)

        async def drive():
            with ai_service._generation_budget_scope("plan", 1, 600) as budget:
                budget.charge()
                return await ai_service._enforce_plan_hook_line_gates(
                    _plan(UNFINISHED, SCRIPT), UNFINISHED, SCRIPT,
                    system_message="sys", prompt="prompt",
                    hook_budget=60, middle_budget=1000,
                    allows_question=False, script_band=None)

        result, hook, script = _run(drive())
        assert (hook, script) == (UNFINISHED, SCRIPT)
        assert result["hook_line"] == UNFINISHED

    def test_the_plan_shift_gate_ships_the_settled_plan(
            self, monkeypatch):
        async def convict(hook, script):
            return False, "its ending merges the shift into the last line"

        monkeypatch.setattr(ai_service, "_judge_script_shift", convict)

        async def no_call(**kwargs):
            raise AssertionError("no call should be made")

        monkeypatch.setattr(ai_service, "_chat_json", no_call)

        async def drive():
            with ai_service._generation_budget_scope("plan", 1, 600) as budget:
                budget.charge()
                return await ai_service._enforce_plan_script_shift(
                    _plan(HOOK, SCRIPT), HOOK, SCRIPT,
                    system_message="sys", prompt="prompt",
                    hook_budget=60, middle_budget=1000,
                    allows_question=False, script_band=None)

        result, hook, script = _run(drive())
        assert (hook, script) == (HOOK, SCRIPT)

    def test_the_plan_coverage_gate_raises_on_a_budget_stop(
            self, monkeypatch):
        # This seat pinned the opposite until Dec 14 2026: the
        # Dec 9 exception shipped the settled plan when the
        # budget stopped the coverage gate's corrections.
        # Kasra's one-minute-cap ruling removed the exception —
        # a hook the coverage judge convicted never ships, at
        # any deadline — so a spent budget now meets the gate's
        # standing refusal, exactly as loop exhaustion does.
        async def convict(lines, facts, picked_moment="", **kwargs):
            return [(False, "a plumbing problem", "")]

        monkeypatch.setattr(ai_service, "_judge_hook_coverage", convict)

        async def no_call(**kwargs):
            raise AssertionError("no call should be made")

        monkeypatch.setattr(ai_service, "_chat_json", no_call)

        async def drive():
            with ai_service._generation_budget_scope("plan", 1, 600) as budget:
                budget.charge()
                return await ai_service._enforce_plan_hook_coverage(
                    _plan(OFF_COVERAGE, SCRIPT), OFF_COVERAGE, SCRIPT,
                    system_message="sys", prompt="prompt",
                    facts=PROFILE, picked_moment="",
                    hook_budget=60, middle_budget=1000,
                    allows_question=False, script_band=None)

        with pytest.raises(
                RuntimeError,
                match="could not write a hook line inside the "
                      "app's coverage"):
            _run(drive())
