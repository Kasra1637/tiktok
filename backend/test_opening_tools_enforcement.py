"""The Opening Tools' enforcement (audit fix Bundle C, findings
6, 8 and 9 — Dec 10 2026).

The tools shipped as steering text only: `_opening_tool_steering_lines`
wrote the founder's toggles into the prompts, and no judge, scorer
or gate ever checked a finished line against them. A bake-off
candidate that ignored the belief lead but scored one craft point
higher won and shipped; toggle 4's charges had no post-hoc check
anywhere in the plan chain; the script and middle-line rewrites
dropped the tools entirely; and a plan-less strategy never even
received three of the four steers.

The fix gives the toggles teeth at the selection seats, with
deterministic checks in the hard gates' own spirit — no new model
judge, so the call budgets (24/48) never grow:

  * `_opening_lead_issues` — the toggled lead's shape read off the
    hook's first clause (belief-breaking or cost-first, under the
    steering lines' own precedence), charged by name.
  * `_script_charges_issues` — toggle 4's charges dealt by sentence
    role (proof on the doing, stakes on the problem and the body,
    contrast on the shift), charged by name.
  * A candidate failing a toggled check never displaces one that
    passes it — in the bake-off's filter and its one correction,
    in both craft corrections, and in every plan guard's candidate
    check — and the loops that can repair a failing candidate name
    the charge and get their bounded chance.
  * The rewrites (whole script, middle line, clearer hook) are
    steered AND held to the same checks.
  * The plan-less strategy prompt carries the same steering block,
    and its own acceptance gate holds its words to the same checks.

With every toggle off, nothing here binds: the checkers return no
issues, the bake-off's new seam is never passed, and the standing
flows behave byte-for-byte as they always have.
"""
import asyncio
import importlib
import os
import sys
import tempfile
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import ai_service

ANON = "anonymous"

PROFILE = {
    "brand_name": "Vocolens", "app_category": "Wellness",
    "brand_description": "A voice journal.",
    "core_features": ["Voice entries"],
    "primary_use_cases": ["Naming a feeling out loud"],
    "problems_solved": ["Feelings stay blank and unnamed"],
    "desired_outcomes": ["Naming the feeling out loud"],
    "outcome_statements": [],
    "tone_voice": "Plain and warm.",
    "viewer_objections": [],
    "ideal_customer_profile": "Adults who go blank",
    "usage_moments": ["Lying awake at night"],
    "must_not_show": [],
}


def _run(coro):
    return asyncio.run(coro)


# The lines the pins are built from. The lead-carrying lines hold
# their lead in the first clause; the plain lines hold none of the
# markers the deterministic checks read.
BELIEF_DRAFT = "You don't need a perfect word to name this feeling."
BELIEF_B = "The blank feeling is not laziness, it's a missing word."
BELIEF_C = "Everyone thinks rest fixes this drained, blank feeling."
NO_LEAD = "I'm racing to name this tight feeling before it slips."
COST_DRAFT = "Every day this blank costs me another word."
COST_B = "Waiting costs me the words I need most."

HOOK = "Starting is where the setup friction wins."
# A pair-clean plan script (the standing fixture's shape and band)
# carrying none of toggle 4's charges: no proof detail in the
# doing, no stakes, no contrast on a shift.
CHARGELESS_SCRIPT = (
    "One timer makes the list feel smaller. "
    "I start the first task without the setup friction, and the "
    "rest of the list waits its turn quietly behind it."
)
# The same story with the charges dealt by role: stakes on the
# problem ("costs me sleep") and again in the body, proof inside
# the doing ("three words"), contrast on the shift ("Now ...
# eases").
CHARGED_SCRIPT = (
    "Every night, this costs me sleep. "
    "I speak three words out loud. "
    "Holding it in costs me more. "
    "Now the tightness eases. "
    "I wonder what word comes next."
)
ORIGINAL_SCRIPT = (
    "I open the app and say the feeling out loud. "
    "The words come slowly, one after another, and I wait for "
    "something to change."
)


def _stub_scores(monkeypatch, totals):
    """The craft scorer, stubbed to fixed totals keyed by the
    hook line (the bake-off) or by the script (the plan chain)."""
    def fake(hook, script, **kwargs):
        key = hook if hook in totals else script
        return {"total": totals[key], "grade": "B", "dimensions": {}}
    monkeypatch.setattr(
        ai_service.creative_quality, "assess_spoken_quality", fake)


# ------------------------------------------------------- the checkers


class TestTheDeterministicChecks:
    def test_off_the_checkers_charge_nothing(self):
        off = {"belief": False, "cost": False,
               "charges": False, "frame": False}
        assert ai_service._opening_lead_issues(NO_LEAD, off) == []
        assert ai_service._opening_lead_issues(
            NO_LEAD, ai_service.resolve_opening_tools(None)) == []
        assert ai_service._script_charges_issues(
            CHARGELESS_SCRIPT, off) == []
        assert ai_service._script_charges_issues(
            CHARGELESS_SCRIPT,
            ai_service.resolve_opening_tools(None)) == []

    def test_the_belief_lead_is_read_off_the_first_clause(self):
        tools = {"belief": True}
        assert ai_service._opening_lead_issues(BELIEF_DRAFT, tools) == []
        assert ai_service._opening_lead_issues(BELIEF_B, tools) == []
        issues = ai_service._opening_lead_issues(NO_LEAD, tools)
        assert len(issues) == 1
        assert "belief-breaking" in issues[0]
        assert "challenges no belief" in issues[0]

    def test_belief_yields_to_a_question_shape(self):
        # The steering lines' own precedence: under a Question
        # pick the belief tool stands down, so the check does too.
        assert ai_service._opening_lead_issues(
            NO_LEAD, {"belief": True}, "question") == []

    def test_the_cost_lead_and_the_cost_as_stakes(self):
        assert ai_service._opening_lead_issues(
            COST_DRAFT, {"cost": True}) == []
        issues = ai_service._opening_lead_issues(NO_LEAD, {"cost": True})
        assert len(issues) == 1
        assert "cost-first" in issues[0]
        # Both on: the belief leads and the cost must ride inside
        # the line as its stakes.
        both = {"belief": True, "cost": True}
        assert ai_service._opening_lead_issues(
            "You don't need the perfect word, and waiting costs me "
            "the feeling.", both) == []
        issues = ai_service._opening_lead_issues(BELIEF_DRAFT, both)
        assert len(issues) == 1
        assert "as its stakes" in issues[0]

    def test_the_charges_are_read_by_sentence_role(self):
        tools = {"charges": True}
        assert ai_service._script_charges_issues(
            CHARGED_SCRIPT, tools) == []
        issues = ai_service._script_charges_issues(
            CHARGELESS_SCRIPT, tools)
        text = "; ".join(issues)
        assert "carries no proof" in text
        assert "carry no stakes" in text
        assert "carries no contrast" in text


# ---------------------------------------------------------- the bake-off


def _bake_off_kwargs(**overrides):
    kwargs = dict(
        system_message="You write hook lines. Return one JSON object only.",
        draft_hook=BELIEF_DRAFT,
        script="The demo that follows shows the feeling being named.",
        hook_budget=60,
        middle_budget=300,
        hook_target=60,
        hook_seconds=5,
        duration_seconds=5,
        app_name="Vocolens",
        allows_question=False,
        story_context="",
        rules_block="",
        hook_form_block="",
        promise_rule="",
        issues_fn=lambda line: [],
        scoring_script="",
    )
    kwargs.update(overrides)
    return kwargs


class TestTheBakeOffHoldsTheLead:
    def test_a_higher_craft_candidate_missing_the_lead_loses(
            self, monkeypatch):
        async def fake_chat(**kwargs):
            return {"hooks": [NO_LEAD, BELIEF_B, BELIEF_C]}
        monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
        _stub_scores(monkeypatch, {
            BELIEF_DRAFT: 50, NO_LEAD: 90, BELIEF_B: 70, BELIEF_C: 60})
        hook, _craft, alternates = _run(ai_service._hook_bake_off(
            **_bake_off_kwargs(
                hook_issues_fn=lambda line: ai_service._opening_lead_issues(
                    line, {"belief": True}, "statement"))))
        # The 90-point line missing the belief lead is out before
        # scoring; the 70-point line carrying it ships, and the
        # lead-less line is never offered as a runner-up either.
        assert hook == BELIEF_B
        assert NO_LEAD not in alternates
        assert alternates[0] == BELIEF_C

    def test_a_higher_craft_candidate_missing_the_cost_loses(
            self, monkeypatch):
        async def fake_chat(**kwargs):
            return {"hooks": [NO_LEAD, COST_B]}
        monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
        _stub_scores(monkeypatch, {
            COST_DRAFT: 50, NO_LEAD: 90, COST_B: 70})
        hook, _craft, _alternates = _run(ai_service._hook_bake_off(
            **_bake_off_kwargs(
                draft_hook=COST_DRAFT,
                hook_issues_fn=lambda line: ai_service._opening_lead_issues(
                    line, {"cost": True}, "statement"))))
        assert hook == COST_B

    def test_the_bake_off_correction_can_repair_a_missing_lead(
            self, monkeypatch):
        replies = [
            {"hooks": [NO_LEAD]},
            {"hook_line": BELIEF_B},
        ]
        calls = []

        async def fake_chat(**kwargs):
            calls.append(kwargs)
            return replies[len(calls) - 1]
        monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
        _stub_scores(monkeypatch, {BELIEF_DRAFT: 50, BELIEF_B: 80, NO_LEAD: 90})
        hook, _craft, _alternates = _run(ai_service._hook_bake_off(
            **_bake_off_kwargs(
                hook_issues_fn=lambda line: ai_service._opening_lead_issues(
                    line, {"belief": True}, "statement"))))
        # Every candidate missed the lead, so the best of them
        # earned the one bounded correction — with the lead's
        # charge named in it — and the repaired line ships.
        assert hook == BELIEF_B
        assert calls[1]["context"] == "Creative plan hook correction"
        assert "challenges no belief" in calls[1]["prompt"]

    def test_no_seam_no_change_the_craft_winner_ships(
            self, monkeypatch):
        # Pin (e) at this seat: called the standing way, with no
        # tool seam passed, the bake-off is exactly today's —
        # the highest craft score among the gate-passing wins.
        async def fake_chat(**kwargs):
            return {"hooks": [NO_LEAD, BELIEF_B]}
        monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
        _stub_scores(monkeypatch, {
            BELIEF_DRAFT: 50, NO_LEAD: 90, BELIEF_B: 70})
        kwargs = _bake_off_kwargs()
        kwargs.pop("issues_fn")
        kwargs.pop("scoring_script")
        hook, _craft, _alternates = _run(
            ai_service._hook_bake_off(**kwargs))
        assert hook == NO_LEAD


# ------------------------------------------------------------- the plan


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


def _run_plan(monkeypatch, *, tools, first_script, totals):
    """One plan generation on scripted replies: the first draft
    carries `first_script`; every later reply carries the charged
    script. Returns (result, prompts-by-context)."""
    chargeless = _plan_dict(HOOK, first_script)
    charged = _plan_dict(HOOK, CHARGED_SCRIPT)
    prompts = {}
    calls = {"plan": 0}

    async def fake_chat_json(system_message, prompt, context, **kwargs):
        prompts.setdefault(context, prompt)
        if context == "Creative plan":
            calls["plan"] += 1
            if calls["plan"] == 1:
                return chargeless
        return charged

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
    _stub_scores(monkeypatch, totals)
    result = _run(ai_service.generate_creative_plan(
        profile={
            "id": "profile-1", "brand_name": "Taskly",
            "core_features": ["Task timer"],
            "outcome_statements": [{
                "from_feature": "Task timer",
                "outcome": "Starting without setup friction",
            }],
        },
        template={"id": "template-1", "name": "Name the misdiagnosis",
                  "hook_seconds": 3},
        angle={
            "id": "angle-1", "kind": "problem_solution",
            "label": "Too many lists",
            "user_problem": "Nothing gets finished",
            "target_audience": "Busy professionals",
            "app_feature": "Task timer",
            "viewer_outcome": "Invented unsupported outcome",
        },
        objective="demonstrate_feature",
        duration_seconds=15,
        opening_tools=tools,
    ))
    return result, prompts


class TestThePlanHoldsTheCharges:
    def test_a_chargeless_plan_is_repaired_before_it_ships(
            self, monkeypatch):
        result, prompts = _run_plan(
            monkeypatch,
            tools={"belief": "", "cost": "", "charges": "on",
                   "frame": ""},
            first_script=CHARGELESS_SCRIPT,
            totals={CHARGELESS_SCRIPT: 70, CHARGED_SCRIPT: 70})
        # The craft correction fired on the charges (the scores
        # are level, so craft alone could not displace), the
        # missing charges were named in its prompt, and the
        # repaired script is the one that ships.
        assert result["script"] == CHARGED_SCRIPT
        correction = prompts.get("Creative plan craft correction")
        assert correction is not None
        assert "carries no proof" in correction
        assert "carry no stakes" in correction

    def test_a_charged_plan_needs_no_correction(self, monkeypatch):
        result, prompts = _run_plan(
            monkeypatch,
            tools={"charges": "on"},
            first_script=CHARGED_SCRIPT,
            totals={CHARGED_SCRIPT: 95})
        assert result["script"] == CHARGED_SCRIPT
        assert "Creative plan craft correction" not in prompts


# ---------------------------------------------------------- the rewrites


class TestTheRewritesHoldTheTools:
    def test_the_whole_script_remake_keeps_the_charges(
            self, monkeypatch):
        replies = [{"line": CHARGELESS_SCRIPT},
                   {"line": CHARGED_SCRIPT}]
        prompts = []

        async def fake_chat(**kwargs):
            prompts.append(kwargs.get("prompt", ""))
            return replies[len(prompts) - 1]
        monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
        result = _run(ai_service.rewrite_whole_script(
            PROFILE, None, ORIGINAL_SCRIPT,
            hook_line=HOOK, max_chars=300,
            opening_tools={"charges": "on"}))
        # The first remake dropped every charge: it was charged
        # by name and corrected, and the charged remake is the
        # suggestion — never the chargeless one.
        assert result == CHARGED_SCRIPT
        assert "carries no proof" in prompts[1]
        assert "charged middle beats" in prompts[0]
        assert "dealt by sentence role" in prompts[0]

    def test_a_middle_line_rewrite_keeps_its_own_charge(
            self, monkeypatch):
        # The line being rewritten is the script's doing, and it
        # carries the proof ("three words"). A clearer line that
        # drops the detail drops the line's charge.
        replies = [{"line": "I say the words out loud slowly."},
                   {"line": "I speak four words out loud."}]
        prompts = []

        async def fake_chat(**kwargs):
            prompts.append(kwargs.get("prompt", ""))
            return replies[len(prompts) - 1]
        monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
        result = _run(ai_service.rewrite_spoken_line(
            PROFILE, None, "I speak three words out loud.",
            role="middle", hook_line=HOOK, script=CHARGED_SCRIPT,
            max_chars=80, opening_tools={"charges": "on"}))
        assert result == "I speak four words out loud."
        assert "proof" in prompts[1]

    def test_a_hook_rewrite_keeps_its_lead(self, monkeypatch):
        replies = [{"hook_line": "I keep losing the words I need."},
                   {"hook_line": BELIEF_DRAFT}]
        prompts = []

        async def fake_chat(**kwargs):
            prompts.append(kwargs.get("prompt", ""))
            return replies[len(prompts) - 1]
        monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
        result = _run(ai_service.rewrite_spoken_line(
            PROFILE, None, "I'm racing to name this feeling.",
            role="hook", max_chars=60, hook_shape="statement",
            opening_tools={"belief": "on"}))
        # The first clearer line lost the belief lead the tool
        # gave the hook: charged by name, corrected, and the
        # lead-carrying line is the suggestion.
        assert result == BELIEF_DRAFT
        assert "challenges no belief" in prompts[1]


# ---------------------------------------------------------- the strategy


def _strategy_reply(hook_line, middle_script):
    return {
        "strategy_summary": "s", "audience_problem": "p",
        "emotional_triggers": ["t"], "hook_concept": "c",
        "hook_line": hook_line, "hook_promise": "p",
        "hook_action": "a", "messaging_pillars": ["m"],
        "primary_feature": "f", "desired_outcome": "o",
        "mechanism_beat": "mb", "payoff_beat": "pb",
        "differentiation_beat": "b",
        "scene": {"location": "kitchen"},
        "performance": {"movement": "still"},
        "segments": [
            {"index": 0, "role": "hook", "seconds": 3,
             "goal": "g", "script": hook_line, "action": "a"},
            {"index": 1, "role": "middle", "seconds": 17,
             "goal": "g", "script": middle_script, "action": "a"},
        ],
    }


def _run_strategy(monkeypatch, *, tools, reply, plan=None):
    captured = {}

    async def fake_chat_json(system_message, prompt, context, **kwargs):
        captured["prompt"] = prompt
        return reply

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
    kwargs = {}
    if plan is not None:
        kwargs["plan"] = plan
    result = _run(ai_service.generate_video_strategy(
        profile={"brand_name": "Test"},
        template={"name": "T", "hook_seconds": 3},
        hook_seconds=3, total_duration=20,
        opening_tools=tools, **kwargs))
    return result, captured["prompt"]


class TestThePlanLessStrategyHoldsTheTools:
    def test_the_plan_less_prompt_carries_the_steering(
            self, monkeypatch):
        _result, prompt = _run_strategy(
            monkeypatch,
            tools={"belief": "on", "charges": "on"},
            reply=_strategy_reply(BELIEF_DRAFT, CHARGED_SCRIPT))
        assert "BELIEF-BREAKING HOOK" in prompt
        assert "CHARGED MIDDLE BEATS" in prompt

    def test_a_plan_less_strategy_missing_the_lead_is_refused(
            self, monkeypatch):
        with pytest.raises(RuntimeError) as excinfo:
            _run_strategy(
                monkeypatch,
                tools={"belief": "on", "charges": "on"},
                reply=_strategy_reply(NO_LEAD, CHARGED_SCRIPT))
        assert "belief-breaking" in str(excinfo.value)

    def test_a_plan_less_strategy_missing_the_charges_is_refused(
            self, monkeypatch):
        with pytest.raises(RuntimeError) as excinfo:
            _run_strategy(
                monkeypatch,
                tools={"belief": "on", "charges": "on"},
                reply=_strategy_reply(BELIEF_DRAFT, CHARGELESS_SCRIPT))
        assert "carries no proof" in str(excinfo.value)

    def test_an_approved_plan_keeps_the_strategy_prompt_untouched(
            self, monkeypatch):
        # The plan's words were written (and steered, and held)
        # at the plan; the strategy that binds them gains no
        # steering block and no acceptance charges.
        _result, prompt = _run_strategy(
            monkeypatch,
            tools={"belief": "on", "charges": "on"},
            reply=_strategy_reply(NO_LEAD, CHARGELESS_SCRIPT),
            plan={"hook_line": HOOK, "script": CHARGELESS_SCRIPT,
                  "beat_timeline": []})
        assert "OPENING TOOL" not in prompt

    def test_tools_off_the_strategy_prompt_is_untouched(
            self, monkeypatch):
        _r1, plain = _run_strategy(
            monkeypatch, tools=None,
            reply=_strategy_reply("h", "s"))
        _r2, explicit_off = _run_strategy(
            monkeypatch,
            tools={"belief": "", "cost": "", "charges": "",
                   "frame": ""},
            reply=_strategy_reply("h", "s"))
        assert explicit_off == plain
        assert "OPENING TOOL" not in plain


# ------------------------------------------- the studio rewrite threading


@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-opening-enforcement-")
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


class TestTheStudioRewriteHandsOverTheTools:
    def test_the_script_role_rewrite_carries_the_project_tools(
            self, api, monkeypatch):
        from models import (
            ApproveAppProfileRequest, BrandProfileCreateRequest,
            CreateStudioProjectRequest, RewriteLineRequest,
            UpdateStudioProjectRequest,
        )
        profile = _run(api.create_brand(payload=BrandProfileCreateRequest(
            brand_name="Enforcement",
            app_category="Wellness",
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
            profile_id=profile["id"],
            payload=ApproveAppProfileRequest(), user_id=ANON))
        project = _run(api.create_studio_project(
            payload=CreateStudioProjectRequest(
                brand_profile_id=profile["id"]), user_id=ANON))
        _run(api.update_studio_project(
            project["id"],
            UpdateStudioProjectRequest(opening_tool_charges="on"),
            ANON))

        replies = [{"line": CHARGELESS_SCRIPT},
                   {"line": CHARGED_SCRIPT}]
        prompts = []

        async def fake_chat(**kwargs):
            prompts.append(kwargs.get("prompt", ""))
            return replies[len(prompts) - 1]
        monkeypatch.setattr(ai_service, "_chat_json", fake_chat)

        result = _run(api.suggest_line_rewrite(
            project["id"],
            RewriteLineRequest(
                role="script", line=ORIGINAL_SCRIPT,
                hook_line=HOOK, script=ORIGINAL_SCRIPT),
            ANON))
        # The endpoint handed the remake the project's standing
        # charges tool, so the chargeless first remake was
        # charged and corrected instead of suggested.
        assert result["line"] == CHARGED_SCRIPT
        assert "carries no proof" in prompts[1]
