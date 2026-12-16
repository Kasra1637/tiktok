"""Create's off-coverage plan failure — the re-grounding fix
(Kasra's order, Dec 7 2026).

Kasra's fresh plan died live with: "Creative plan could not write
a hook line inside the app's coverage (the hook line is
off-coverage: it names only a tight chest and racing for words)".
The draft hook carried only the body signal and a vague effort —
"racing for words" — and never named the problem the app covers.
The coverage judge rightly refused it (a body signal alone is not
coverage, Kasra's standing ruling); the bounded rewrites came back
the same way, because every try carried the same aim; the tries
ran out and the whole plan died with nothing stored.

The fix is in the WRITING, never in the check — the coverage
judge's strictness is untouched, and a hook truly outside the
coverage still fails loudly exactly as before:

  * GROUND BOTH AT ONCE: the plan prompt now hands the writer the
    two grounds together — the felt moment AND the covered
    problem, drawn from the angle's recorded problem and the
    profile's audience/people lines (which until now only the
    judge ever saw: they were fenced into the coverage facts and
    kept out of the facts the plan prompt prints). The hook field's
    own instruction names the covered problem, plainly, as what
    the line must say, and the shared spoken-line block states the
    both-at-once build at the one seat both surfaces read.
  * NAME THE MISSING PIECE: at this seat the coverage judge also
    names the one coverage element the line lacks (`missing`),
    and the rewrite charge carries it by name — WHAT IS MISSING —
    so the new line adds that piece in plain words. The judge's
    standing contract is unchanged everywhere else: same
    (on_coverage, reason) verdicts, same accept/refuse line; the
    missing channel is opt-in at this seat alone.
  * EACH TRY CHANGES AIM: the bounded tries escalate — first the
    named missing piece, then the audience's own words for the
    trouble, then the hook rewritten as the angle's recorded
    problem itself. A writer that ignores every aim still
    exhausts the loop and fails loudly, word for word as before.

The centre test is Kasra's exact failing case: a Vocolens-shaped
profile and angle, the tight-chest / racing-for-words hook, a
judge that convicts it the way the live judge did, and a writer
that — like the live writer — restates the same failing shape
until the charge's aim truly changes, landing the covered line
only when the final try re-grounds the hook on the problem
itself. On the old flow that writer never lands it: three
same-aim tries, the refusal, no plan. That is the red this file
ran before the fix; here it stands green.
"""

import asyncio

import pytest


def _run(coro):
    return asyncio.run(coro)


# The test_plan_hook_parity fixture's profile: a clear coverage,
# and the audience lines that voice the problem in the people's
# own words — the material the Dec 6 grounding rule says shapes
# the hook's voicing, and the material the writer never saw.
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

# Kasra's failing angle: the name-for-blank-feelings angle, its
# recorded problem stated the plain way.
ANGLE = {
    "kind": "blank_feelings",
    "label": "Finding a name for blank feelings",
    "user_problem": "She goes blank and can't find the words for how she feels",
    "target_audience": "Adults who go blank when they try to write about their day",
    "app_feature": "Voice entries",
    "desired_emotion": "Relief",
}

# Kasra's exact failing shape: a tight chest and racing for
# words — the body signal and the vague effort, the covered
# problem never named. Clean under every deterministic gate (60
# chars, finished, one object), so only the coverage judgment can
# charge it — exactly as live. (The fixture's verb stands
# softened to "trying" since the Dec 15 2026 softening round:
# the live line's "racing" would now be charged by the line
# gates before coverage ever sees it, and this suite's subject
# is the coverage charge alone.)
FAILING = "My chest tightens, I'm trying for my words before they slip."
assert len(FAILING) == 60

# The same shape restated — the live writer's habit across the
# bounded tries: a swapped verb, the same missing problem.
VARIANT1 = "My chest is tight, I'm chasing my words before they slip."
VARIANT2 = "Tight chest, I'm hunting for my words before they fade."
assert len(VARIANT1) <= 60 and len(VARIANT2) <= 60

# The covered line: the signal rides at the open and the problem
# stands named in its plain words — Kasra's approved shape.
COVERED = "Tight chest at night, I can't find the words for how I feel."
assert len(COVERED) == 60

# The compliant script (the parity fixture's shape): action, the
# shift as its own sentence, the open wonder last.
SCRIPT = (
    "I shake out my palms mid-step and speak aloud for a minute "
    "instead of typing it all. The tightness in my chest loosens. "
    "I still wonder what name fits."
)

# The live judge's reason, in its shape, and the missing element
# the extended judgment names: the covered problem, named plainly.
REASON = "it names only a tight chest and trying for words"
MISSING = ("the covered problem named plainly — she can't find "
           "the words for how she feels")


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


def _mini_judge(kwargs):
    """The coverage judge, scripted the way the live one ruled:
    a line stands only when it names the covered problem in its
    plain words; the body-signal shapes are convicted with the
    live reason, and the extended reply names the missing piece.
    """
    out = []
    for text in _judged_lines(kwargs["prompt"]):
        if "can't find the words" in text:
            out.append({"on_coverage": True, "reason": "",
                        "missing": ""})
        else:
            out.append({"on_coverage": False, "reason": REASON,
                        "missing": MISSING})
    return {"verdicts": out}


def _case_fake(monkeypatch, *, writer, draft=None):
    """The plan chain for Kasra's case: the draft is the failing
    hook (or the caller's `draft`), the judge is the mini-judge
    above, every other stage answers so the draft survives it
    (the parity fake's shape), and the coverage correction is
    the caller's scripted writer. Returns the (context, prompt)
    calls in order."""
    import ai_service

    calls = []
    draft = _plan(FAILING, SCRIPT) if draft is None else draft

    async def fake(system_message, prompt, context, **kwargs):
        calls.append((context, prompt))
        if context == "Hook coverage check":
            return _mini_judge({"prompt": prompt})
        if context == "Creative plan hook candidates":
            return {"hooks": []}
        if context == "Script shift check":
            return {"stands": True, "charge": ""}
        if context == "Creative plan hook coverage correction":
            return writer(prompt)
        return draft

    monkeypatch.setattr(ai_service, "_chat_json", fake)
    return calls


def _contexts(calls):
    return [context for context, _prompt in calls]


def _corrections(calls):
    return [prompt for context, prompt in calls
            if context == "Creative plan hook coverage correction"]


class TestKasrasExactCase:
    def test_the_regrounded_flow_lands_the_covered_hook(self, monkeypatch):
        # The writer restates the failing shape — a swapped verb,
        # the same missing problem — under the first aim, and the
        # changed aim re-grounds it: on the audience's own words
        # it lands the covered line. That is the live writer's
        # witnessed behaviour, and it is what the old same-aim
        # loop could never move. (The loop ran three tries when
        # this case was written, the third re-grounding on the
        # problem itself; Kasra's Dec 9 2026 call-budget order
        # cut every correction loop to two, so the escalation's
        # last aim is now reached only when an earlier aim is
        # absent — the aims keep their Dec 7 order.)
        def writer(prompt):
            if "THE AUDIENCE'S OWN WORDS" in prompt:
                return _plan(COVERED, SCRIPT)
            return _plan(VARIANT1, SCRIPT)

        calls = _case_fake(monkeypatch, writer=writer)
        import ai_service

        result = _run(ai_service.generate_creative_plan(
            profile=PROFILE, template={"hook_seconds": 3},
            angle=ANGLE, duration_seconds=15,
        ))
        # The plan stands, carrying the covered hook.
        assert result["hook_line"] == COVERED
        assert result["script"] == SCRIPT
        # Judged, rewritten twice with a changed aim each
        # time, re-judged before it stands.
        assert _contexts(calls).count("Hook coverage check") == 3
        charges = _corrections(calls)
        assert len(charges) == 2
        # Try one names the missing piece, from the judge's own
        # extended verdict, as the thing the rewrite must add.
        assert "WHAT IS MISSING" in charges[0]
        assert MISSING in charges[0]
        assert REASON in charges[0]
        # Try two re-grounds on the audience's own words.
        assert "THE AUDIENCE'S OWN WORDS" in charges[1]
        assert "I never know what I actually feel" in charges[1]

    def test_a_writer_that_ignores_every_aim_still_fails_loudly(
            self, monkeypatch):
        # The escalation never softens the ending: a writer that
        # keeps returning the failing shape exhausts the bounded
        # loop and the plan dies with the standing refusal, word
        # for word — an off-coverage hook is never stored.
        def writer(prompt):
            return _plan(FAILING, SCRIPT)

        calls = _case_fake(monkeypatch, writer=writer)
        import ai_service

        with pytest.raises(RuntimeError, match="inside the app's coverage"):
            _run(ai_service.generate_creative_plan(
                profile=PROFILE, template={"hook_seconds": 3},
                angle=ANGLE, duration_seconds=15,
            ))
        # Two corrections since Kasra's Dec 9 2026 call-budget
        # order (three before it); the refusal is unchanged.
        assert len(_corrections(calls)) == 2


class TestTheWritersGround:
    def test_the_first_prompt_hands_the_writer_both_grounds(
            self, monkeypatch):
        # The draft prompt itself — before any gate runs — now
        # carries the both-at-once ground: the angle's recorded
        # problem AND the profile's audience lines, which the old
        # prompt never showed the writer at all (they lived only
        # in the judge's facts).
        def writer(prompt):  # never reached: the draft stands judged on
            raise AssertionError("no correction should run")

        # A covered draft this time, so the flow pays one judgment
        # and no correction — what is under test is the prompt the
        # draft itself was written from.
        calls = _case_fake(
            monkeypatch, writer=writer, draft=_plan(COVERED, SCRIPT))
        import ai_service

        result = _run(ai_service.generate_creative_plan(
            profile=PROFILE, template={"hook_seconds": 3},
            angle=ANGLE, duration_seconds=15,
        ))
        assert result["hook_line"] == COVERED
        draft_prompt = next(
            prompt for context, prompt in calls
            if context == "Creative plan")
        assert "BOTH AT ONCE" in draft_prompt
        assert ANGLE["user_problem"] in draft_prompt
        # The audience's own words and the person line — the
        # voicing ground — stand in the writer's prompt.
        assert "I never know what I actually feel" in draft_prompt
        assert ("Adults who go blank when they try to write "
                "about their day") in draft_prompt
        # And the hook field's own instruction names the covered
        # problem, plainly, as what the line must say.
        assert "the covered problem itself, named plainly" in draft_prompt


class TestTheMissingChannel:
    FACTS = {
        "app_name": "Vocolens",
        "category": "Wellness",
        "description": "A voice journal: speak your feelings out loud instead of typing them.",
        "features": ["Voice entries", "Emotion check-ins"],
        "use_cases": ["Naming a feeling out loud at night"],
        "problems": ["Feelings stay blank and unnamed"],
        "desired_outcomes": ["Naming the feeling out loud"],
        "outcome_statements": [{
            "outcome": "Hearing your own words name the feeling",
            "from_feature": "Voice entries",
        }],
        "voice": "Plain and warm, like talking to a friend at the kitchen table.",
        "viewer_objections": [{
            "objection": "I never know what I actually feel",
        }],
        "ideal_customer_profile": "Adults who go blank when they try to write about their day",
        "usage_moments": ["Lying awake at night"],
        "must_not_show": ["Diagnoses"],
    }

    def _stub_judge_chat(self, monkeypatch):
        import ai_service

        calls = []

        async def fake(system_message, prompt, context, **kwargs):
            calls.append((context, prompt, kwargs))
            return _mini_judge({"prompt": prompt})

        monkeypatch.setattr(ai_service, "_chat_json", fake)
        return calls

    def test_the_plan_seat_verdict_names_the_missing_piece(
            self, monkeypatch):
        calls = self._stub_judge_chat(monkeypatch)
        import ai_service

        verdicts = _run(ai_service._judge_hook_coverage(
            [FAILING], self.FACTS, "", missing_element=True))
        # The extended verdict: the standing pair plus the named
        # missing element, the judge's strictness untouched.
        assert verdicts == [(False, REASON, MISSING)]
        # The judge was asked for the missing element by name.
        _context, prompt, _kwargs = calls[0]
        assert '"missing"' in prompt

    def test_the_standing_verdict_shape_is_unchanged(self, monkeypatch):
        calls = self._stub_judge_chat(monkeypatch)
        import ai_service

        verdicts = _run(ai_service._judge_hook_coverage(
            [FAILING], self.FACTS, ""))
        # HookSnap's contract, byte for byte: (on_coverage,
        # reason) pairs, and a prompt that never mentions the
        # missing channel.
        assert verdicts == [(False, REASON)]
        _context, prompt, _kwargs = calls[0]
        assert '"missing"' not in prompt
