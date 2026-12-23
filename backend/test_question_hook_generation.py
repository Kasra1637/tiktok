"""Question hook generation (Kasra's order, Dec 5 2026, voice call).

The order, in his words: for question generation only, the question
must read as one real concern the character is raising — drawn from
what the app profile already names — so the app demo attached to
the video naturally answers it, one concern and one solution; and
the generation must stay consistent with everything else the user
selected for that render, the standing picks included, never a
form generated in isolation from them.

Two gaps the order closes:

  * The shared spoken-line block (`_spoken_line_rules_block`)
    carried HOOK FORM — when to CHOOSE a question ("only when the
    problem is something viewers silently ask themselves... Never
    default to a question") — but nothing said what a question,
    once chosen, must DO. The block now carries WHEN THE HOOK IS A
    QUESTION beside it: one real concern from the profile/angle's
    named pain, asked the way she asks it in the moment, built on
    the universal structure (a concrete body signal first, time
    grounding never a place, a verb in motion carrying the trying
    AND its cost — ADR 0344 — the live
    race at the end), so the demo that follows lands as its
    answer. Never a quiz question, never a question about the app,
    never a question the demo cannot answer. The formed-question
    gate is untouched: form was already enforced; this is the
    concern the form must carry. Because the instruction lives in
    the shared block, it rides every prompt that writes a hook —
    both draft prompts, the bake-off, and every correction prompt
    that can rewrite a question line — in one dialect.

  * The consistency audit found one seat rewriting hook lines
    without the standing pick steering: Create's bake-off.
    HookSnap's bake-off call has always passed its steering block
    in the hook-form seat; the plan's call passed the form block
    alone, so a winning candidate — and the bake-off's own
    correction — could be written outside the founder's picked
    Shape while the draft it displaced was written inside it.
    The plan's call now appends `plan_steering` the same way.
    (The plan's steering carried the Moment pick too until
    Kasra removed the Moment pick from Create later on Dec 5
    2026; the bake-off now carries the Shape half alone, like
    the draft.)

Dec 16 2026 restatement: the founder picks the shape nowhere
now — generation resolves it. A Question resolution is stood
up in these pins the resolution's own way: a self-ask Moment
on HookSnap, a self-ask angle on Create. And the plan's
steering block always carries a shape line now (the resolved
one), so the old no-picks guardrail — no steering in the
bake-off prompt — is inverted below: no picks resolves
Statement, and the Statement line stands in the block.

Dec 22 2026 restatement (Kasra's order): the resolution
answers Statement for the self-ask routes too, so no standing
picks stand a Question resolution up any more. The question
instruction itself stands — the shared block still teaches
what a question must do, for the seats that still write one
(the clearer-hook rewrite under a handed-in question shape) —
and it still rides every hook prompt, which is what the
riding pins below check: the generations now run under the
Statement resolution the self-ask fixtures resolve to, the
question reply is the charged one, and the block's presence
in the draft and correction prompts is the claim.
"""

import asyncio


def _run(coro):
    return asyncio.run(coro)


# The question instruction's substance, as phrases the block
# itself must carry: the one real concern, the three nevers, the
# trying and its cost, and the standing example turned to a
# question — the universal structure's own shape, asked.
QUESTION_PHRASES = (
    "WHEN THE HOOK IS A QUESTION",
    "one real concern",
    "Never a quiz question",
    "never a question about the app",
    "cannot answer",
    "what the trying costs her (ADR 0344)",
    "am I reaching for my words before they vanish?",
    "the demo",
)

QUESTION_KEY_PHRASE = "WHEN THE HOOK IS A QUESTION"


# The plan suite's Vocolens-like profile (test_plan_create_picks):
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

# A formed question inside every HookSnap budget (12 words, 60
# characters at 5 seconds) and the plan's gates: the auxiliary
# turned back on its subject, the trying and its cost carried
# to the end. Since Dec 22 2026 it is the reply the Statement
# resolution charges and corrects in the draft loop.
QUESTION_HOOK = "Am I trying to name this feeling before it fades?"
assert len(QUESTION_HOOK) <= 60 and len(QUESTION_HOOK.split()) <= 12

# The same feeling as a statement — the reply the generations
# below ship under the Statement resolution.
STATEMENT_HOOK = "I'm trying to name this tight feeling before it slips away."
assert len(STATEMENT_HOOK) <= 60 and len(STATEMENT_HOOK.split()) <= 12

SCRIPT = (
    "I shake out my palms mid-step and speak aloud for a minute "
    "instead of typing it all. The tightness in my chest loosens. "
    "I still wonder what name fits."
)

FOUNDER_MOMENT = "Lying awake at night"

# A self-ask Moment and the profile copy that carries it: the
# HookSnap route to a Question resolution from Dec 16 to
# Dec 22 2026; since Kasra's Dec 22 2026 order it resolves
# Statement, and the generations below run under it.
SELF_ASK_MOMENT = "Why do I feel nothing today"
QUESTION_PROFILE = {
    **PROFILE,
    "usage_moments": [SELF_ASK_MOMENT, *PROFILE["usage_moments"]],
}

# A self-ask angle: the Create route to a Question resolution
# over the same span — the plan resolves the shape off the
# angle's own problem, and answers Statement for it now.
SELF_ASK_ANGLE = {
    "kind": "numb_meetings",
    "label": "Going numb in meetings",
    "user_problem": "Why do I keep going numb in meetings?",
}


def _judge_reply(prompt, verdicts_by_line):
    """The coverage judge's reply shape (the parity suite's):
    lines the map does not name judge on-coverage."""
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


def _hook_reply(hook):
    return {
        "hook_line": hook,
        "hook_action": "Jerks upright in her chair, both hands flying up as the thought lands.",
        "closing_action": "Leans in, eyebrows up, holding the look straight at the camera.",
        "location": "A quiet bedroom in the evening",
    }


def _hook_fake(monkeypatch, hook_replies):
    """A context-dispatching _chat_json fake for the HookSnap
    chain: the draft loop pops successive "Hook line" replies,
    every other stage answers so the accepted line survives.
    Returns the (context, prompt) calls in order."""
    import ai_service

    calls = []
    queue = list(hook_replies)

    async def fake(system_message, prompt, context, **kwargs):
        calls.append((context, prompt))
        if context == "Hook coverage check":
            return _judge_reply(prompt, {})
        if context == "Creative plan hook candidates":
            return {"hooks": []}
        if context == "Hook line" and queue:
            return queue.pop(0)
        return hook_replies[-1]

    monkeypatch.setattr(ai_service, "_chat_json", fake)
    return calls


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


def _plan_fake(monkeypatch, draft):
    """The plan chain's fake (the create-picks suite's shape):
    every stage answers so the draft survives unchanged. Returns
    the (context, prompt) calls in order."""
    import ai_service

    calls = []

    async def fake(system_message, prompt, context, **kwargs):
        calls.append((context, prompt))
        if context == "Hook coverage check":
            return _judge_reply(prompt, {})
        if context == "Creative plan hook candidates":
            return {"hooks": []}
        if context in ("Script shift check", "Script answer check"):
            return {"stands": True, "charge": ""}
        return draft

    monkeypatch.setattr(ai_service, "_chat_json", fake)
    return calls


def _prompts(calls, context):
    return [prompt for name, prompt in calls if name == context]


class TestTheQuestionInstruction:
    def test_the_block_states_what_a_question_must_do(self):
        import ai_service

        block = ai_service._spoken_line_rules_block()
        for phrase in QUESTION_PHRASES:
            assert phrase in block, (
                f"the question instruction is missing {phrase!r} "
                "from the shared spoken-line block")

    def test_the_question_instruction_rides_the_hooksnap_draft(self, monkeypatch):
        calls = _hook_fake(monkeypatch, [_hook_reply(STATEMENT_HOOK)])
        import ai_service

        result = _run(ai_service.generate_hook_line(
            {"duration_seconds": 5, "hook_moment": SELF_ASK_MOMENT},
            QUESTION_PROFILE,
        ))
        assert result["hook_line"] == STATEMENT_HOOK
        draft_prompt = _prompts(calls, "Hook line")[0]
        assert QUESTION_KEY_PHRASE in draft_prompt

    def test_the_question_instruction_rides_the_hooksnap_correction(self, monkeypatch):
        # A question under the Statement resolution (Dec 22
        # 2026) is charged by name and the draft loop rewrites
        # it: the correction prompt is a seat that rewrites a
        # hook line, so the instruction rides it too — the
        # mirror of this pin's Dec 16–22 2026 form, where a
        # statement was charged under a Question resolution.
        calls = _hook_fake(monkeypatch, [
            _hook_reply(QUESTION_HOOK), _hook_reply(STATEMENT_HOOK)])
        import ai_service

        result = _run(ai_service.generate_hook_line(
            {"duration_seconds": 5, "hook_moment": SELF_ASK_MOMENT},
            QUESTION_PROFILE,
        ))
        assert result["hook_line"] == STATEMENT_HOOK
        hook_prompts = _prompts(calls, "Hook line")
        assert len(hook_prompts) == 2
        assert "Correction:" in hook_prompts[1]
        assert QUESTION_KEY_PHRASE in hook_prompts[1]

    def test_the_question_instruction_rides_the_plan_draft(self, monkeypatch):
        calls = _plan_fake(monkeypatch, _plan(STATEMENT_HOOK, SCRIPT))
        import ai_service

        result = _run(ai_service.generate_creative_plan(
            profile=PROFILE, template={"hook_seconds": 3},
            duration_seconds=15, angle=SELF_ASK_ANGLE,
        ))
        assert result["hook_line"] == STATEMENT_HOOK
        draft_prompt = _prompts(calls, "Creative plan")[0]
        assert QUESTION_KEY_PHRASE in draft_prompt


class TestThePlanBakeOffCarriesTheSteering:
    def test_the_bakeoff_prompt_carries_the_resolved_shape(self, monkeypatch):
        calls = _plan_fake(monkeypatch, _plan(STATEMENT_HOOK, SCRIPT))
        import ai_service

        _run(ai_service.generate_creative_plan(
            profile=PROFILE, template={"hook_seconds": 3},
            duration_seconds=15, angle=SELF_ASK_ANGLE,
        ))
        bakeoff_prompt = _prompts(calls, "Creative plan hook candidates")[0]
        assert "FOUNDER'S STEERING" in bakeoff_prompt, (
            "the plan's bake-off writes hook lines without the "
            "founder's steering block — the seat the audit found "
            "lacking")
        # The resolved shape off a self-ask angle: Question
        # until Kasra's Dec 22 2026 order, Statement since.
        assert "- SHAPE: a statement" in bakeoff_prompt
        # The Moment half is gone with the pick (Dec 5 2026):
        # no Moment line rides the bake-off either.
        assert "- MOMENT:" not in bakeoff_prompt
        assert QUESTION_KEY_PHRASE in bakeoff_prompt

    def test_no_picks_the_bakeoff_carries_the_resolved_statement(
            self, monkeypatch):
        # Renamed and inverted Dec 16 2026: the standing
        # guardrail used to be that unset picks steer nothing.
        # The shape is the app's resolution now and always
        # stands, so with nothing picked the bake-off prompt
        # carries the steering block with the resolved
        # Statement line — the shape the draft below was
        # written under (a statement: with no self-ask or tool
        # standing, no question is allowed and a question draft
        # would be convicted by the editorial loop before the
        # bake-off ever runs).
        calls = _plan_fake(monkeypatch, _plan(STATEMENT_HOOK, SCRIPT))
        import ai_service

        _run(ai_service.generate_creative_plan(
            profile=PROFILE, template={"hook_seconds": 3},
            duration_seconds=15,
        ))
        bakeoff_prompt = _prompts(calls, "Creative plan hook candidates")[0]
        assert "FOUNDER'S STEERING" in bakeoff_prompt
        assert "- SHAPE: a statement" in bakeoff_prompt
        assert QUESTION_KEY_PHRASE in bakeoff_prompt
