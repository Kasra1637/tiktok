"""Create's Shape pick, and the Moment pick's removal (Kasra's
orders, Dec 4 and Dec 5 2026).

HookSnap's steering picks were reviewed one by one for the
creation side: Result already has its richer twin on Create (the
plan's goal) and Opening is the template's own job, so two were
carried over on Dec 4 2026 — Moment and Shape. The Moment pick
came off Create again the next day, on Kasra's word from his own
screenshot: the pick's options are the whole app's recorded
usage moments, so a standing pick could name a different
situation than the picked angle's own story (his angle said
looping thoughts at night; the Moment standing under it was
about making coffee), and the plan's hook is built on the pick —
two situations pulling at one line. The angle already carries
its own moment, and it leads alone again: generate_creative_plan
takes no hook_moment, the plan prompt carries no Moment
steering, and the coverage judge is told the angle's moment, as
before the picks round. Shape stays: it steers the plan's hook
the way it steers HookSnap's single hook — the same steering
words (`_shape_steering_line`), and the shape enforced in the
plan hook's line gates — a question pick yields FORMED
questions under the Dec 4 2026 standard, a statement or command
pick refuses one.

The guardrail: the pick steers only when set. The project
record's raw stored value is the pick — an unset pick (or a
value outside the closed shape set) leaves the plan prompt
byte-identical to the one generate_creative_plan has always
built. Stored hook_moment values on existing projects are left
in storage, unread by Create; HookSnap's Moment pick and its
seats are untouched, and its steering block still heals unset
picks to the first standing pick, as it always has.

Dec 16 2026 restatement (Kasra's order): the Shape pick itself
is gone — the founder picks it on neither page, and the plan
resolves its shape from the standing tools, the energy, the
angle and the template's question format (resolve_hook_shape).
generate_creative_plan takes no hook_shape at all; the plan
prompt always carries the steering block with the resolved
shape's line; a stored hook_shape on a row is inert — never
passed by the plan call sites and never handed to a wizard
row's clearer-hook rewrite (a hook_cta row's rewrite takes the
resolution instead, pinned in the hook-cta suites).
"""

import asyncio

import pytest


def _run(coro):
    return asyncio.run(coro)


# The parity suite's Vocolens-like profile (test_plan_hook_parity):
# a clear coverage, and recorded moments the Moment pick chooses
# from — "Lying awake at night" stands first.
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

# The parity suite's clean pair: inside every plan gate and the
# coverage, at the 3-second plan ceiling.
HOOK = "I'm trying to name this tight feeling before it slips away."
SCRIPT = (
    "I shake out my palms mid-step and speak aloud for a minute "
    "instead of typing it all. The tightness in my chest loosens. "
    "I still wonder what name fits."
)

# A formed question at the same ceiling: opens on the auxiliary
# turned back on its subject, carries the trying and its object,
# and names the outcome the profile certifies ("name").
QUESTION_HOOK = "Am I trying to name this feeling before it fades?"
assert len(QUESTION_HOOK) <= 60

# A statement wearing a question mark (Kasra's live catch, Dec 4
# 2026): statement order, nothing formed — the exact line the
# question round was built on.
UNFORMED_QUESTION = "I'm trying to talk after lunch before thoughts slip away?"

# A bare question tail spliced onto a statement (ADR 0249).
DANGLING_QUESTION = "I'm trying to spot my rhythms, why so surprised?"

# A plain question the pair gates accept when a question is
# allowed — the draft a statement pick must refuse.
PLAIN_QUESTION = "Why does my chest tighten every single night?"

FOUNDER_MOMENT = "Lying awake at night"
ANGLE_MOMENT = "Sitting at the desk as the inbox piles up"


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
    """The parity suite's judge reply: lines the map does not
    name judge on-coverage."""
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


def _plan_fake(monkeypatch, draft, *, plan_drafts=None, line_correction=None):
    """A context-dispatching _chat_json fake for the plan chain
    (the parity suite's shape): every stage answers so the draft
    survives unchanged, except the seats the caller scripts.
    `plan_drafts` queues successive replies for the draft loop's
    own "Creative plan" calls. Returns the (context, prompt)
    calls in order.
    """
    import ai_service

    calls = []
    queue = list(plan_drafts or [])

    async def fake(system_message, prompt, context, **kwargs):
        calls.append((context, prompt))
        if context == "Hook coverage check":
            return _judge_reply(prompt, {})
        if context == "Creative plan hook candidates":
            return {"hooks": []}
        if context == "Script shift check":
            return {"stands": True, "charge": ""}
        if context == "Creative plan hook correction":
            return line_correction
        if context == "Creative plan" and queue:
            return queue.pop(0)
        return draft

    monkeypatch.setattr(ai_service, "_chat_json", fake)
    return calls


def _prompts(calls, context):
    return [prompt for name, prompt in calls if name == context]


class TestPlanSteeringBlock:
    def test_no_pick_no_block(self):
        import ai_service

        assert ai_service._plan_steering_block("") == ""

    def test_a_value_outside_the_shape_set_steers_nothing(self):
        import ai_service

        assert ai_service._plan_steering_block("auto") == ""

    def test_the_block_reuses_the_hook_blocks_own_lines(self):
        import ai_service

        # One dialect: every steering line the plan block carries
        # is a line the hook surface's block carries for the same
        # shape, under the same header — no second phrasing. The
        # hook project stands Cost-first, the pick that resolved
        # Question from Dec 16 to Dec 22 2026 and resolves
        # Statement since Kasra's Dec 22 2026 order (a stored
        # "question" value would be inert), so the plan block
        # compared is the resolved shape's.
        project = {"opening_tool_cost": "on"}
        hook_block = ai_service._hook_steering_block(project, PROFILE)
        plan_block = ai_service._plan_steering_block("statement")
        assert plan_block
        assert "FOUNDER'S STEERING" in plan_block
        for line in plan_block.splitlines():
            if line.startswith("- "):
                assert line in hook_block

    def test_each_shape_carries_its_own_line(self):
        import ai_service

        for shape in ("question", "statement", "command"):
            block = ai_service._plan_steering_block(shape)
            assert f"- SHAPE: a {shape}" in block

    def test_the_block_never_carries_a_moment_line(self):
        import ai_service

        # The Moment removal (Dec 5 2026): the plan's steering
        # block is the Shape pick's alone — no shape value can
        # put a Moment line into a Create plan prompt.
        for shape in ("", "question", "statement", "command"):
            assert "- MOMENT:" not in ai_service._plan_steering_block(shape)


class TestPlanHookLineIssuesShape:
    def test_a_statement_is_convicted_under_a_question_pick(self):
        import ai_service

        issues = ai_service._plan_hook_line_issues(
            HOOK, hook_budget=60, allows_question=True,
            hook_shape="question")
        assert any("founder picked a question hook" in issue
                   for issue in issues)

    def test_an_unformed_question_is_convicted_under_a_question_pick(self):
        import ai_service

        issues = ai_service._plan_hook_line_issues(
            UNFORMED_QUESTION, hook_budget=60, allows_question=True,
            hook_shape="question")
        assert any("statement" in issue and "question mark" in issue
                   for issue in issues)

    def test_a_dangling_question_is_convicted_under_a_question_pick(self):
        import ai_service

        issues = ai_service._plan_hook_line_issues(
            DANGLING_QUESTION, hook_budget=60, allows_question=True,
            hook_shape="question")
        assert any("dangles" in issue for issue in issues)

    def test_a_formed_question_passes_under_a_question_pick(self):
        import ai_service

        assert ai_service._plan_hook_line_issues(
            QUESTION_HOOK, hook_budget=60, allows_question=True,
            hook_shape="question") == []

    def test_a_question_is_convicted_under_a_statement_pick(self):
        import ai_service

        issues = ai_service._plan_hook_line_issues(
            PLAIN_QUESTION, hook_budget=60, allows_question=False,
            hook_shape="statement")
        assert issues

    def test_a_first_person_line_is_convicted_under_a_command_pick(self):
        import ai_service

        issues = ai_service._plan_hook_line_issues(
            HOOK, hook_budget=60, allows_question=False,
            hook_shape="command")
        assert any("founder picked a command hook" in issue
                   for issue in issues)

    def test_no_pick_no_shape_charges(self):
        import ai_service

        # The guardrail at the gate seat: without a pick the plan
        # hook's issues are exactly the ones it has always had.
        assert ai_service._plan_hook_line_issues(
            HOOK, hook_budget=60, allows_question=False) == []
        assert ai_service._plan_hook_line_issues(
            UNFORMED_QUESTION, hook_budget=60, allows_question=True) == []


class TestPlanGenerationSteering:
    def test_the_generator_takes_no_moment(self):
        # The Moment removal at the signature seat (Dec 5 2026):
        # generate_creative_plan has no hook_moment to take, so
        # no caller can hand a Create plan the project's stored
        # Moment pick — the angle's own moment leads alone.
        import inspect

        import ai_service

        assert "hook_moment" not in inspect.signature(
            ai_service.generate_creative_plan).parameters

    def test_the_plan_prompt_carries_no_moment_steering(self, monkeypatch):
        calls = _plan_fake(monkeypatch, _plan(HOOK, SCRIPT))
        import ai_service

        result = _run(ai_service.generate_creative_plan(
            profile=PROFILE, template={"hook_seconds": 3},
            angle={"kind": "blank_at_night", "user_problem": ANGLE_MOMENT},
            duration_seconds=15,
        ))
        assert result["hook_line"] == HOOK
        prompt = _prompts(calls, "Creative plan")[0]
        assert "- MOMENT:" not in prompt
        # The steering block itself stands — it always does
        # since Dec 16 2026, carrying the resolved shape (this
        # angle asks nothing, so Statement) — but no Moment
        # line rides it on Create.
        assert "FOUNDER'S STEERING" in prompt
        assert "- SHAPE: a statement" in prompt

    def test_no_picks_the_prompt_carries_the_resolved_statement(self, monkeypatch):
        # Renamed and inverted Dec 16 2026: the byte-identical
        # guardrail (an unset pick left the prompt steeringless)
        # ended with the pick. The prompt now always carries
        # the steering block with the resolved shape's line —
        # Statement here, nothing standing to resolve otherwise
        # — and the equality half survives in the resolution's
        # terms: an unset energy and an explicit empty energy
        # build the very same prompt, because both resolve the
        # same way.
        calls = _plan_fake(monkeypatch, _plan(HOOK, SCRIPT))
        import ai_service

        _run(ai_service.generate_creative_plan(
            profile=PROFILE, template={"hook_seconds": 3},
            duration_seconds=15,
        ))
        unset_prompt = _prompts(calls, "Creative plan")[0]
        assert "FOUNDER'S STEERING" in unset_prompt
        assert "- SHAPE: a statement" in unset_prompt

        calls = _plan_fake(monkeypatch, _plan(HOOK, SCRIPT))
        _run(ai_service.generate_creative_plan(
            profile=PROFILE, template={"hook_seconds": 3},
            duration_seconds=15, energy="",
        ))
        assert _prompts(calls, "Creative plan")[0] == unset_prompt

    def test_the_judge_is_told_the_angles_moment(
            self, monkeypatch):
        # The coverage seat after the Moment removal (Dec 5
        # 2026): the angle's own moment is the picked moment the
        # judge is told — coverage by definition — the seat it
        # held before the picks round, with no project pick ahead
        # of it (the parity suite pins the same half from its
        # side).
        calls = _plan_fake(monkeypatch, _plan(HOOK, SCRIPT))
        import ai_service

        result = _run(ai_service.generate_creative_plan(
            profile=PROFILE, template={"hook_seconds": 3},
            angle={"kind": "blank_at_night", "user_problem": ANGLE_MOMENT},
            duration_seconds=15,
        ))
        assert result["hook_line"] == HOOK
        judge_prompts = _prompts(calls, "Hook coverage check")
        assert len(judge_prompts) == 1
        assert "THE PICKED MOMENT" in judge_prompts[0]
        assert ANGLE_MOMENT in judge_prompts[0]

    def test_a_statement_resolution_stands_under_a_self_ask_angle(
            self, monkeypatch):
        # From Dec 16 to Dec 22 2026 a self-ask angle — the
        # Create route in the resolution's rules — resolved
        # Question, and this test pinned the statement draft
        # being rewritten into a formed question under it.
        # Since Kasra's Dec 22 2026 order the self-ask resolves
        # Statement like everything else: the statement draft
        # stands untouched, no hook correction runs, and the
        # prompt carries the Statement line.
        calls = _plan_fake(
            monkeypatch, _plan(HOOK, SCRIPT),
            line_correction=_plan(QUESTION_HOOK, SCRIPT),
        )
        import ai_service

        result = _run(ai_service.generate_creative_plan(
            profile=PROFILE, template={"hook_seconds": 3},
            duration_seconds=15,
            angle={"kind": "numb_at_my_desk",
                   "user_problem": "Why do I keep going numb at my desk?"},
        ))
        assert result["hook_line"] == HOOK
        contexts = [name for name, _prompt in calls]
        assert "Creative plan hook correction" not in contexts
        prompt = _prompts(calls, "Creative plan")[0]
        assert "- SHAPE: a statement" in prompt

    def test_a_statement_resolution_rewrites_a_question_hook_into_a_statement(
            self, monkeypatch):
        # Renamed Dec 16 2026: no Statement pick is passed —
        # with no tool, self-ask or Bold energy standing, the
        # resolution itself is Statement, the doctrine's
        # default.
        calls = _plan_fake(
            monkeypatch, _plan(HOOK, SCRIPT),
            plan_drafts=[_plan(PLAIN_QUESTION, SCRIPT), _plan(HOOK, SCRIPT)],
        )
        import ai_service

        result = _run(ai_service.generate_creative_plan(
            profile=PROFILE, template={"hook_seconds": 3},
            duration_seconds=15,
        ))
        assert result["hook_line"] == HOOK
        # The question draft was refused inside the draft loop
        # itself — the resolution closed the gate's question
        # allowance — so the loop spent a second draft before
        # settling.
        assert len(_prompts(calls, "Creative plan")) >= 2
        assert "- SHAPE: a statement" in _prompts(calls, "Creative plan")[0]


class TestStudioSeats:
    """The two router seats: the plan call sites hand the
    generator no Shape pick at all since Dec 16 2026 (and no
    Moment — the removal of Dec 5 2026), and the clearer-hook
    rewrite takes no shape from a wizard row through the
    steering helper Hook + CTA already uses — the rewrite
    preserves the standing line's own form."""

    def test_a_wizard_rows_stored_shape_never_reaches_the_rewrite(self):
        # Renamed and inverted Dec 16 2026: a wizard row's stored
        # shape used to reach the rewrite through this helper.
        # The stored value is inert now and is handed over from
        # neither surface — the helper returns the tools payload
        # alone, exactly as it does for a row that never stored
        # a pick (pinned beside this test).
        from routers import studio

        row = {
            "id": "p1", "surface": "wizard",
            "hook_shape": "statement",
        }
        assert studio._hook_cta_steering(row) == {
            "opening_tools": {
                "belief": "", "cost": "", "charges": "", "frame": ""},
        }

    def test_a_wizard_row_without_a_pick_rewrites_unsteered(self):
        from routers import studio

        # The serializer heals hook_shape to "question" on read,
        # but the RAW stored value is the pick — a row that never
        # stored one rewrites exactly as it does today. (The
        # tools payload rides along since the Opening Tools
        # round, Dec 10 2026 — all off, so nothing steers.)
        all_off = {
            "belief": "", "cost": "", "charges": "", "frame": ""}
        row = {"id": "p1", "surface": "wizard", "hook_shape": None}
        assert studio._hook_cta_steering(row) == {
            "opening_tools": all_off}
        row = {"id": "p1", "surface": "wizard"}
        assert studio._hook_cta_steering(row) == {
            "opening_tools": all_off}

    def test_the_plan_call_sites_pass_no_shape_pick(self):
        # Renamed and inverted Dec 16 2026: the seats are pinned
        # at the source — neither create path (generate or
        # regenerate) hands the generator a Shape pick any
        # more, because the generator takes none: the plan
        # resolves the shape itself. The stored hook_moment
        # stays on the row too, unread by Create's plan
        # generation (Dec 5 2026).
        from pathlib import Path

        source = (
            Path(__file__).parent / "routers" / "studio.py").read_text()
        assert source.count('hook_moment=row.get("hook_moment") or ""') == 0
        assert source.count('hook_shape=row.get("hook_shape") or ""') == 0
