"""The cost-first opening must LEAD (Kasra's order, Dec 13 2026).

Kasra's live line, Hook + CTA, Dec 13 2026 — Moment "I'm lacing
my shoes for a run and feel flat already", Result "Get racing
thoughts out by talking when typing feels too much", Shape
Question, Opening Feeling, Opening Tools Cost-first ON and
First-frame match ON (Belief-breaking off):

    "Flat again today, am I racing my thoughts before they fade?"

The feeling led; the cost of waiting — the thoughts fading
before she speaks them — sat at the very END of the line.
Cost-first was selected and did not lead.

The deterministic check already existed (audit fix Bundle C,
Dec 10 2026): `_opening_lead_issues` charges exactly this line.
What leaked was a seat: Bundle C held every SELECTION seat to
the lead — the bake-off's filter and correction, the craft
correction's acceptance, the coverage and opening corrections,
the rewrites, the plan's settled-hook gate — but exempted the
HookSnap DRAFT as the incumbent the seats judge against, never
a candidate they refuse. The incumbent is a line that can
STAND: it ships whenever no candidate outscores it, so the
draft that dropped the lead shipped untouched.

The fix: the draft loop's own bill now carries the lead charge
beside its hard gates. A draft that drops the standing lead is
charged by name — the exact reason handed back in the loop's
correction — and rewritten inside the same generation;
exhaustion refuses like the loop's other hard charges, and the
generation budget's standing exception (ship the best reply
held, logged) is the loop's own, unchanged. Every later seat
already held its candidates to the lead, so no line can stand
on this page without it. First generation and regenerate are
the one endpoint and the one function, so both flows carry it.

Create's plan hook already answers to the same charge at its
settled-hook gate (`_enforce_plan_hook_line_gates`, Bundle C);
its seat is pinned here beside HookSnap's, unchanged.

With the tools off, nothing here binds: `_tool_issues` is
empty, the draft loop's bill is exactly the standing one, and
the same lead-less line ships as it always has. (Dec 15 2026:
the hook softening check binds at the same seat with no tool
and no toggle — a line carrying a hard race word is rewritten
softer even with every tool off, and the tools-off pin below
now stands on that shape.)

The failure close (Kasra's order, Dec 17 2026) narrows the
refusal above for the cost-first charge alone: both tries
spent and the best reply the loop holds failing that lead
alone — every other gate passed on it — ships that best
reply, logged, the standing rescue's own pick, instead of
raising. Kasra's line in the refusal pin below keeps its
refusal: the softening charge stands beside the lead on it,
and any other charge beside the lead keeps exhaustion's
refusal exactly as it stood. The close is pinned in
TestTheFailureClose below.
"""
import asyncio
import re
import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import ai_service


def _run(coro):
    return asyncio.run(coro)


# A Vocolens-like profile (the coverage suite's shape), carrying
# Kasra's Result among its outcomes so his Focus pick resolves.
PROFILE = {
    "brand_name": "Vocolens",
    "app_category": "Wellness",
    "brand_description": "A voice journal: speak your feelings out loud instead of typing them.",
    "core_features": ["Voice entries", "Emotion check-ins"],
    "primary_use_cases": ["Naming a feeling out loud at night"],
    "problems_solved": ["Feelings stay blank and unnamed"],
    "desired_outcomes": [
        "Naming the feeling out loud",
        "Get racing thoughts out by talking when typing feels too much",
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

MOMENT = "I'm lacing my shoes for a run and feel flat already"
RESULT = "Get racing thoughts out by talking when typing feels too much"

# Kasra's exact live line (Dec 13 2026): clean under every
# standing gate — it shipped — and charged by the cost-lead
# check alone: its first clause names the feeling, and the cost
# (thoughts fading before she speaks them) closes the line.
KASRAS_LINE = "Flat again today, am I racing my thoughts before they fade?"
assert len(KASRAS_LINE) <= 60 and len(KASRAS_LINE.split()) <= 12

# The same case written the way the pick demands: the cost of
# waiting opens the line ("Waiting costs me words"), the race
# and the fade ride behind it, one plain statement. (Until
# Kasra's Dec 22 2026 order this line was a formed question —
# the shape Cost-first resolved to; the resolution answers
# Statement now, and the cost lead is carried in that form.)
COST_LEAD_LINE = "Waiting costs me words, I'm losing them as they fade."
assert len(COST_LEAD_LINE) <= 60 and len(COST_LEAD_LINE.split()) <= 12

COST_TOOLS = {"belief": False, "cost": True,
              "charges": False, "frame": True}


def _hook_reply(hook_line):
    return {
        "hook_line": hook_line,
        "hook_action": "Jerks upright in her chair, both hands flying up as the thought lands.",
        "closing_action": "Leans in, eyebrows up, holding the look straight at the camera.",
        "location": "A quiet bedroom in the evening",
    }


def _kasras_project(**overrides):
    """Kasra's exact picks (Dec 13 2026): the Moment, the Result
    as the Focus, Shape Question, Opening Feeling, Cost-first and
    First-frame match on, Belief-breaking off."""
    project = {
        "id": "hook-cta-1", "kind": "video", "surface": "hook_cta",
        "duration_seconds": 5, "camera_setup": "handheld",
        "hook_shape": "question", "hook_opening": "feeling",
        "hook_moment": MOMENT, "hook_focus": RESULT,
        "opening_tool_cost": "on", "opening_tool_frame": "on",
        "location": "", "visual_direction": "",
    }
    project.update(overrides)
    return project


def _coverage_judge():
    """Every line on-coverage: the coverage gate stands in these
    generations, and none of these tests charges it."""
    def reply(kwargs):
        section = kwargs["prompt"].split("THE LINES:\n", 1)[1]
        out = []
        for raw in section.splitlines():
            raw = raw.strip()
            if re.match(r"^\d+\.\s+", raw):
                out.append({"on_coverage": True, "reason": ""})
        return {"verdicts": out}
    return reply


def _opening_judge():
    """Every line opens right: the opening gate stands in these
    generations, and none of these tests charges it."""
    def reply(kwargs):
        section = kwargs["prompt"].split("THE LINES:\n", 1)[1]
        out = []
        for raw in section.splitlines():
            raw = raw.strip()
            if re.match(r"^\d+\.\s+", raw):
                out.append({"opens_right": True, "reason": ""})
        return {"verdicts": out, "set_issue": ""}
    return reply


def _stub_generation(monkeypatch, hook_line_replies):
    """One HookSnap generation on scripted replies.

    `hook_line_replies` is the queue the draft loop's "Hook line"
    calls draw from (the last entry repeats). The bake-off offers
    no candidates, and the coverage and opening judges pass every
    line, so the draft loop is the only seat that can move the
    outcome. Returns the calls, in order.
    """
    calls = []
    queue = list(hook_line_replies)

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        context = kwargs.get("context")
        if context == "Hook line":
            reply = queue.pop(0) if len(queue) > 1 else queue[0]
            return _hook_reply(reply)
        if context == "Creative plan hook candidates":
            return {"hooks": []}
        if context == "Hook coverage check":
            return _coverage_judge()(kwargs)
        if context == "Hook opening check":
            return _opening_judge()(kwargs)
        return {}

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    return calls


def _calls(calls, context):
    return [c for c in calls if c.get("context") == context]


# ------------------------------------------------------- the check


class TestTheCheckItself:
    def test_kasras_line_fails_the_cost_lead_check(self):
        # The shape handed in is the one Kasra's project now
        # resolves (Statement, since Dec 22 2026); with Belief
        # off the check reads the first clause either way.
        issues = ai_service._opening_lead_issues(
            KASRAS_LINE, COST_TOOLS, "statement")
        assert len(issues) == 1
        assert "cost-first" in issues[0]
        assert "first clause names no cost of waiting" in issues[0]

    def test_a_cost_lead_line_passes_the_check(self):
        assert ai_service._opening_lead_issues(
            COST_LEAD_LINE, COST_TOOLS, "statement") == []

    def test_kasras_line_passes_every_other_standing_gate(self):
        # The line shipped live, so the lead must be its ONLY
        # charge: budgets, the finished-sentence gate and the
        # question charges all stand clean on it.
        assert ai_service._spoken_gate_issues(
            KASRAS_LINE, budget=60, allows_question=True) == []
        assert ai_service._dangling_question_issue(KASRAS_LINE) is None
        assert ai_service._unformed_question_issue(KASRAS_LINE) is None


# ------------------------------------------------ HookSnap's draft


class TestTheDraftAnswersToTheLead:
    def test_kasras_exact_case_is_charged_and_rewritten(self, monkeypatch):
        calls = _stub_generation(
            monkeypatch, [KASRAS_LINE, COST_LEAD_LINE])
        out = _run(ai_service.generate_hook_line(
            _kasras_project(), PROFILE))
        # The line that stands opens on the cost of waiting.
        assert out["hook_line"] == COST_LEAD_LINE
        # The draft loop wrote twice: the failing draft, then the
        # rewrite inside the same generation — and the second
        # call's correction hands back the exact reason.
        drafts = _calls(calls, "Hook line")
        assert len(drafts) == 2
        assert "first clause names no cost of waiting" in drafts[1]["prompt"]
        assert "cost-first" in drafts[1]["prompt"]

    def test_a_cost_lead_draft_stands_on_the_first_write(self, monkeypatch):
        calls = _stub_generation(monkeypatch, [COST_LEAD_LINE])
        out = _run(ai_service.generate_hook_line(
            _kasras_project(), PROFILE))
        assert out["hook_line"] == COST_LEAD_LINE
        assert len(_calls(calls, "Hook line")) == 1

    def test_a_draft_that_never_leads_is_refused(self, monkeypatch):
        _stub_generation(monkeypatch, [KASRAS_LINE])
        with pytest.raises(RuntimeError, match="names no cost of waiting"):
            _run(ai_service.generate_hook_line(
                _kasras_project(), PROFILE))

    def test_tools_off_the_same_line_ships_as_it_always_has(
            self, monkeypatch):
        # Cost-first off (and every tool off): the lead charges
        # nothing — that half of the Dec 13 claim stands. What
        # changed on Dec 15 2026 is the softening check, which
        # has no tool and no toggle: Kasra's line carries the
        # race word, so it is charged for softness alone and
        # rewritten softer inside the same generation, and the
        # correction names the softness charge and never the
        # cost lead. Since Dec 16 2026 the shape is the app's
        # resolution, not the row's stored Question: this
        # project's moment is no self-ask, so the resolution is
        # Statement and the softer rewrite ships in that form.
        softened = ("Flat again today, I'm holding my thoughts "
                    "before they fade.")
        assert len(softened) <= 60
        calls = _stub_generation(monkeypatch, [KASRAS_LINE, softened])
        project = _kasras_project()
        del project["opening_tool_cost"]
        del project["opening_tool_frame"]
        out = _run(ai_service.generate_hook_line(project, PROFILE))
        assert out["hook_line"] == softened
        drafts = _calls(calls, "Hook line")
        assert len(drafts) == 2
        assert "hard race word" in drafts[1]["prompt"]
        assert "names no cost of waiting" not in drafts[1]["prompt"]


# ------------------------------------------- the failure close


# Two feeling-led lines that pass every standing gate and fail
# the cost-first check ALONE: no race word (the softening rule
# stands clean on both), inside both budgets, plain statements
# that name a feeling. (They were formed questions until
# Kasra's Dec 22 2026 order: the project's shape resolves
# Statement now, so a question reply would carry the form
# charge beside the lead and the close could not engage —
# the statements keep the lead the ONLY charge, exactly the
# path this class pins.) Proven against the check itself in
# the first test below.
FEELING_LED_ONE = (
    "Flat again today, I'm losing my words before I speak them.")
FEELING_LED_TWO = (
    "Words keep slipping, I catch what this feeling means.")
assert len(FEELING_LED_ONE) <= 60 and len(FEELING_LED_ONE.split()) <= 12
assert len(FEELING_LED_TWO) <= 60 and len(FEELING_LED_TWO.split()) <= 12

# A line that fails the cost lead AND both budgets at once:
# the lead is not its only charge, so the close must not ship
# it — exhaustion keeps its refusal.
OVERLONG_COST_MISS = (
    "Flat again today, am I losing all of my words before I "
    "can even speak them out loud?")
assert len(OVERLONG_COST_MISS) > 60
assert len(OVERLONG_COST_MISS.split()) > 12


class TestTheFailureClose:
    """The failure close (Kasra's order, Dec 17 2026).

    The narrowed path the Dec 13 2026 fix left standing:
    cost-first on, both judged tries spent, and the candidates
    failing the cost-first check — the endpoint raised the
    hard error ("...names no cost of waiting") over lines
    that passed every other gate, and Kasra hit it twice live
    on Dec 16 2026. The draft loop's standing rescue — the
    best reply it holds, the very pick the generation budget's
    stop already ships — now engages on that exhaustion too:
    when the best reply failed the cost-first lead ALONE, it
    ships as the draft instead of raising, and the stages
    below judge it as they judge any shipped draft. The
    two-try budget, the check and its word list stand exactly
    as they were, and so does every other charge's refusal:
    a best reply carrying any other charge beside the lead
    still refuses (Kasra's own line in the class above,
    charged for softness beside the lead, keeps its refusal).
    """

    def test_the_close_walks_the_exact_path(self):
        # Both lines fail the cost-first check alone — the
        # check itself, read directly, says so, and the
        # softening rule stands clean on both.
        for line in (FEELING_LED_ONE, FEELING_LED_TWO):
            assert ai_service._opening_lead_issues(
                line, COST_TOOLS, "statement") == [
                    ai_service._COST_LEAD_ISSUE]
            assert ai_service._hook_softness_issues(line) == []

    def test_exhaustion_over_the_cost_lead_alone_ships_the_best_line(
            self, monkeypatch):
        calls = _stub_generation(
            monkeypatch, [FEELING_LED_ONE, FEELING_LED_TWO])
        out = _run(ai_service.generate_hook_line(
            _kasras_project(), PROFILE))
        # No hard error: the generation returns a line. Both
        # tries failed the lead with one issue apiece, so the
        # rescue's standing pick — fewest issues, the later
        # reply on a tie — is the second line.
        assert out["hook_line"] == FEELING_LED_TWO
        # The two-try budget stands: exactly two draft writes,
        # no extra call bought the rescue, and the second
        # write's correction still names the charge (the check
        # and its steering are unchanged).
        drafts = _calls(calls, "Hook line")
        assert len(drafts) == 2
        assert "first clause names no cost of waiting" in drafts[1]["prompt"]

    def test_a_best_reply_carrying_another_charge_still_refuses(
            self, monkeypatch):
        _stub_generation(monkeypatch, [OVERLONG_COST_MISS])
        with pytest.raises(RuntimeError, match="names no cost of waiting"):
            _run(ai_service.generate_hook_line(
                _kasras_project(), PROFILE))


# ------------------------------------------------- Create's plan


# A pair-clean plan script (the parity suite's shape): the hook
# gate's corrections are held to the pair gates beside the lead.
PLAN_SCRIPT = (
    "I shake out my palms mid-step and speak aloud for a minute "
    "instead of typing it all. The tightness in my chest loosens. "
    "I still wonder what name fits."
)
# A settled plan hook clean under every base gate, missing the
# cost lead (and carrying the race word the Dec 15 2026
# softening check charges beside it) — and the cost-leading
# line its correction lands, clean under both charges.
PLAN_MISS = "I'm racing to name this tight feeling before it slips."
PLAN_LEAD = "Every day this blank costs me another word."


def _plan_dict(hook, script):
    return {
        "hook_line": hook,
        "script": script,
        "beat_timeline": [
            {"start": 0, "end": 3, "label": "hook", "text": hook},
            {"start": 3, "end": 15, "label": "middle", "text": script},
        ],
        "visual_direction": "Desk",
        "demo_brief": "Record the timer afterwards.",
        "voice_direction": "Calm", "sound_direction": "Room tone",
        "claims_used": [],
    }


class TestThePlanHookAnswersToTheLead:
    def test_a_settled_plan_hook_missing_the_cost_lead_is_rewritten(
            self, monkeypatch):
        calls = []

        async def fake_chat(**kwargs):
            calls.append(kwargs)
            return _plan_dict(PLAN_LEAD, PLAN_SCRIPT)

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
        result, hook, script = _run(
            ai_service._enforce_plan_hook_line_gates(
                _plan_dict(PLAN_MISS, PLAN_SCRIPT),
                PLAN_MISS, PLAN_SCRIPT,
                system_message="sys", prompt="prompt",
                hook_budget=60, middle_budget=1000,
                allows_question=False, script_band=None,
                hook_shape="statement",
                opening_tools={"opening_tool_cost": "on"},
            ))
        # The gate charged the settled hook by name and the plan
        # carries the cost-leading rewrite.
        assert hook == PLAN_LEAD
        assert result["hook_line"] == PLAN_LEAD
        assert len(calls) == 1
        assert calls[0]["context"] == "Creative plan hook correction"
        assert "first clause names no cost of waiting" in calls[0]["prompt"]
