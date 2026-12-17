"""The plan's script answers its hook (Kasra's order, Dec 5 2026).

Kasra's Craft check scored Story arc / payoff 2/10 on two
consecutive real plans (v8 and v11 of the same project) while
every other dimension scored 7 to 10 — and both scripts opened
with the same sentence shape under unrelated hooks: the standing
action plus a body signal the hook never named ("I talk it out
loud right then and my chest feels tight" / "I speak out loud
right then and my chest feels tight"), the hook's own effort
never engaged, and a third object ("heaviness") by the last
line. The plan prompt already carried the instruction — answer
the hook's question in the first clause — so what was missing is
a judge at the plan seat, the shift gate's shape pointed at the
opening instead of the ending:

1. `_judge_script_answer` charges a script whose first sentence
   does not take up the hook's effort or image (or opens
   on an unrelated new body signal), and a script that trades
   the hook's effort for a new one midway. (Until Kasra's
   Dec 17 2026 removal this charge ran on the hook's object;
   the one-object rule is gone whole, and the charge now runs
   on the effort the hook names.)
2. `_enforce_plan_script_answer` corrects a convicted script in
   a bounded script-only loop with the hook frozen — and where
   the shift gate raises on exhaustion, this gate stands the
   plan down instead: a weak story is not an unshippable plan,
   and a silent judge never refuses a draft.

The hook below is plan v11's own, verbatim; its script is the
shipped shape sized to the 15-second plan band the generation
enforces — the shift tests' precedent for rated shapes.
"""

import asyncio


def _run(coro):
    return asyncio.run(coro)


HOOK = "I'm trying for my words after masking before they fade."
# Plan v11's script's shape: the standing action opens it, a
# body signal the hook never named arrives in the same breath,
# the hook's race for its words is never engaged, and the story
# ends on a third object.
DRIFTING = (
    "I speak out loud right then and my chest feels tight. "
    "Hearing my voice back eases me a little straight away. "
    "I still wonder what this heaviness is called."
)
# The answering shape: the first sentence takes up the hook's
# words and their fading, the loosening lands in its own
# sentence, and the last sentence carries only the open wonder.
ANSWERING = (
    "Out loud, my words hold steady instead of fading. "
    "Hearing them back, my chest loosens a little. "
    "I still wonder what this heaviness is called."
)
# An answering opening whose ending trades the settled shift
# away: the felt change is merged into the last sentence.
MERGED_ENDING = (
    "Out loud, my words hold steady instead of fading. "
    "Hearing them back, I still wonder what this heaviness "
    "is called while my chest loosens a little."
)

CHARGE = (
    "the first sentence opens on the standing action and a new "
    "body signal instead of answering the hook"
)


def _plan(script):
    return {
        "hook_line": HOOK,
        "script": script,
        "beat_timeline": [
            {"start": 0, "end": 3, "label": "hook", "text": HOOK},
            {"start": 3, "end": 15, "label": "middle", "text": script},
        ],
        "visual_direction": "A person reflecting at their desk.",
        "demo_brief": "Record the emotion suggestions.",
        "voice_direction": "Conversational.",
        "sound_direction": "Voice only.",
        "claims_used": [],
    }


def _plan_fake(monkeypatch, draft_script, answer_verdicts,
               corrections=(), shift_verdicts=()):
    """A context-dispatching _chat_json fake for the plan chain.

    `answer_verdicts` is a queue for the answer check and
    `shift_verdicts` one for the shift check; once a queue runs
    out its judge stands the script. The gate under test runs
    after the shift gate, so the draft reaches it with its ending
    settled. Every other stage of the chain is answered so the
    draft survives it unchanged: no bake-off candidates, and a
    craft correction that returns the draft itself.
    """
    import ai_service

    calls = []
    answers = list(answer_verdicts)
    shifts = list(shift_verdicts)
    fixes = list(corrections)

    async def fake(system_message, prompt, context, **kwargs):
        calls.append((context, prompt))
        if context == "Script answer check":
            if answers:
                return answers.pop(0)
            return {"stands": True, "charge": ""}
        if context == "Script shift check":
            if shifts:
                return shifts.pop(0)
            return {"stands": True, "charge": ""}
        if context == "Creative plan answer correction":
            return _plan(fixes.pop(0) if fixes else ANSWERING)
        if context == "Creative plan hook candidates":
            return {"hooks": []}
        return _plan(draft_script)

    monkeypatch.setattr(ai_service, "_chat_json", fake)
    return calls


def _contexts(calls):
    return [context for context, _prompt in calls]


class TestAnswerJudge:
    def test_a_standing_verdict_parses(self, monkeypatch):
        import ai_service

        async def fake(system_message, prompt, context, **kwargs):
            assert context == "Script answer check"
            return {"stands": True, "charge": ""}

        monkeypatch.setattr(ai_service, "_chat_json", fake)
        assert _run(ai_service._judge_script_answer(HOOK, ANSWERING)) == (True, "")

    def test_a_conviction_carries_its_charge(self, monkeypatch):
        import ai_service

        async def fake(system_message, prompt, context, **kwargs):
            return {"stands": False, "charge": CHARGE}

        monkeypatch.setattr(ai_service, "_chat_json", fake)
        stands, charge = _run(ai_service._judge_script_answer(HOOK, DRIFTING))
        assert stands is False
        assert "first sentence" in charge

    def test_an_unusable_reply_leaves_the_script_standing(self, monkeypatch):
        import ai_service

        async def fake(system_message, prompt, context, **kwargs):
            return {"verdicts": []}

        monkeypatch.setattr(ai_service, "_chat_json", fake)
        assert _run(ai_service._judge_script_answer(HOOK, DRIFTING)) is None

    def test_a_failed_judge_call_leaves_the_script_standing(self, monkeypatch):
        import ai_service

        async def fake(system_message, prompt, context, **kwargs):
            raise RuntimeError("provider down")

        monkeypatch.setattr(ai_service, "_chat_json", fake)
        assert _run(ai_service._judge_script_answer(HOOK, DRIFTING)) is None

    def test_an_empty_script_is_never_judged(self, monkeypatch):
        import ai_service

        async def fake(system_message, prompt, context, **kwargs):
            raise AssertionError("no call should be made")

        monkeypatch.setattr(ai_service, "_chat_json", fake)
        assert _run(ai_service._judge_script_answer(HOOK, "")) is None
        assert _run(ai_service._judge_script_answer(HOOK, "   ")) is None


class TestPlanAnswerGate:
    def test_the_v11_shape_is_charged_and_rewritten(self, monkeypatch):
        import ai_service

        calls = _plan_fake(monkeypatch, DRIFTING, [
            {"stands": False, "charge": CHARGE},
            {"stands": True, "charge": ""},
        ], corrections=[ANSWERING])
        result = _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3}, duration_seconds=15,
        ))
        assert result["script"] == ANSWERING
        assert result["hook_line"] == HOOK
        assert "Creative plan answer correction" in _contexts(calls)
        correction_prompt = next(
            prompt for context, prompt in calls
            if context == "Creative plan answer correction")
        assert CHARGE in correction_prompt

    def test_an_answering_script_passes_untouched(self, monkeypatch):
        import ai_service

        calls = _plan_fake(monkeypatch, ANSWERING, [
            {"stands": True, "charge": ""},
        ])
        result = _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3}, duration_seconds=15,
        ))
        assert result["script"] == ANSWERING
        assert "Creative plan answer correction" not in _contexts(calls)

    def test_a_silent_judge_leaves_the_plan_standing(self, monkeypatch):
        import ai_service

        async def failing(system_message, prompt, context, **kwargs):
            if context == "Script answer check":
                raise RuntimeError("provider down")
            if context == "Script shift check":
                return {"stands": True, "charge": ""}
            if context == "Creative plan hook candidates":
                return {"hooks": []}
            return _plan(DRIFTING)

        monkeypatch.setattr(ai_service, "_chat_json", failing)
        result = _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3}, duration_seconds=15,
        ))
        assert result["script"] == DRIFTING
        assert result["hook_line"] == HOOK

    def test_a_correction_that_trades_the_shift_away_is_refused(self, monkeypatch):
        import ai_service

        calls = _plan_fake(
            monkeypatch, DRIFTING,
            [{"stands": False, "charge": CHARGE},
             {"stands": True, "charge": ""},
             {"stands": True, "charge": ""}],
            corrections=[MERGED_ENDING, ANSWERING],
            shift_verdicts=[
                {"stands": True, "charge": ""},
                {"stands": False,
                 "charge": "the shift shares the last sentence with the open wonder"},
                {"stands": True, "charge": ""},
            ],
        )
        result = _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3}, duration_seconds=15,
        ))
        assert result["script"] == ANSWERING
        assert _contexts(calls).count("Creative plan answer correction") == 2

    def test_a_budget_that_runs_out_leaves_the_plan_standing(self, monkeypatch):
        import ai_service

        calls = _plan_fake(
            monkeypatch, DRIFTING,
            [{"stands": False, "charge": CHARGE}] * 8,
            corrections=[DRIFTING, DRIFTING, DRIFTING],
        )
        result = _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3}, duration_seconds=15,
        ))
        assert result["script"] == DRIFTING
        assert result["hook_line"] == HOOK
        # Two corrections since Kasra's Dec 9 2026 call-budget
        # order (three before it); the plan still stands.
        assert _contexts(calls).count("Creative plan answer correction") == 2


class TestAnswerInstruction:
    def test_the_plan_prompt_forbids_a_new_signal_opening(self, monkeypatch):
        import ai_service

        prompts = []

        async def fake(system_message, prompt, context, **kwargs):
            prompts.append((context, prompt))
            if context == "Creative plan hook candidates":
                return {"hooks": []}
            if context in ("Script shift check", "Script answer check"):
                return {"stands": True, "charge": ""}
            return _plan(ANSWERING)

        monkeypatch.setattr(ai_service, "_chat_json", fake)
        _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3}, duration_seconds=15,
        ))
        draft_prompt = next(p for c, p in prompts if c == "Creative plan")
        assert "let no new body signal open the script" in draft_prompt


# The gate's extension (Kasra's order, Dec 6 2026): the same
# judge also charges the arc and the relevance. The Craft check
# kept scoring Story arc / payoff extremely low, and a real plan
# paired a body-routine script — pressing a palm to the chest,
# marking sore spots shoulder to stomach — with a demo showing
# the app's voice recording: her words and the footage behind
# her told two different stories. So the judge now fails a
# script whose shift lands in the last line, whose last line is
# closed, quoted, narrated, a hook repeat or a vague stand-in
# instead of the open question the demo answers (ADR 0348), and
# whose spoken experience is one the plan's own demo cannot
# answer — judged against the demo brief and the angle's
# feature and promised outcome. The script still never narrates
# app use: relevance is the person's experience matching what
# the app serves, not app talk.
DEMO_BRIEF = "Speak the racing words into the app and read back the name it gives the feeling."
FEATURE = "voice journaling that names the feeling in the speaker's own words"
OUTCOME = "words named before they fade"
ANGLE = {"app_feature": FEATURE, "viewer_outcome": OUTCOME}

SHIFT_LATE_CHARGE = (
    "the shift lands inside the last sentence instead of "
    "standing as its own sentence before it"
)
CLOSED_CHARGE = (
    "the last line wraps the story up instead of staying open "
    "on the question the demo answers"
)
REPEAT_CHARGE = (
    "the last line repeats the hook instead of staying open "
    "on the question the demo answers"
)
MISMATCH_CHARGE = (
    "the script walks a body routine the demo cannot answer — "
    "the demo shows the words spoken into the app"
)

# The shift merged into the last sentence (MERGED_ENDING above
# is the same failure), a wrapped-up ending, the hook said
# again as the ending, and Kasra's own reported mismatch: a
# body routine under a voice-recording demo.
CLOSED_ENDING = (
    "Out loud, my words hold steady instead of fading. "
    "Hearing them back, my chest loosens a little. "
    "And now I know exactly what I feel, every time."
)
REPEATED_ENDING = (
    "Out loud, my words hold steady instead of fading. "
    "Hearing them back, my chest loosens a little. "
    "I'm trying for my words after masking before they fade."
)
BODY_ROUTINE = (
    "I press my palm to my chest and mark each sore spot "
    "from shoulder to stomach. That slows the looping a "
    "little. I wonder which feeling will tighten next."
)


def _judge_prompt(monkeypatch, **judge_kwargs):
    import ai_service

    seen = {}

    async def fake(system_message, prompt, context, **kwargs):
        seen["prompt"] = prompt
        return {"stands": True, "charge": ""}

    monkeypatch.setattr(ai_service, "_chat_json", fake)
    _run(ai_service._judge_script_answer(HOOK, ANSWERING, **judge_kwargs))
    return seen["prompt"]


class TestExtendedJudgePrompt:
    def test_the_judge_charges_the_shift_landing_in_the_last_line(
            self, monkeypatch):
        prompt = _judge_prompt(monkeypatch)
        assert "BEFORE the last" in prompt
        assert "last sentence" in prompt

    def test_the_judge_charges_a_closed_or_repeated_ending(
            self, monkeypatch):
        prompt = _judge_prompt(monkeypatch)
        assert "vague stand-in" in prompt
        assert "repeat of the hook" in prompt
        assert "question the demo answers" in prompt

    def test_the_judge_reads_the_demo_context_when_given_it(
            self, monkeypatch):
        prompt = _judge_prompt(
            monkeypatch, demo_brief=DEMO_BRIEF,
            app_feature=FEATURE, viewer_outcome=OUTCOME)
        assert DEMO_BRIEF in prompt
        assert FEATURE in prompt
        assert OUTCOME in prompt
        assert "cannot answer" in prompt

    def test_no_demo_context_no_relevance_charge(self, monkeypatch):
        prompt = _judge_prompt(monkeypatch)
        assert "WHAT THE DEMO ANSWERS" not in prompt


class TestPlanArcRelevanceGate:
    def test_a_shift_in_the_last_line_is_charged_and_rewritten(
            self, monkeypatch):
        import ai_service

        calls = _plan_fake(monkeypatch, MERGED_ENDING, [
            {"stands": False, "charge": SHIFT_LATE_CHARGE},
            {"stands": True, "charge": ""},
        ], corrections=[ANSWERING])
        result = _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3}, duration_seconds=15,
        ))
        assert result["script"] == ANSWERING
        assert result["hook_line"] == HOOK
        correction_prompt = next(
            prompt for context, prompt in calls
            if context == "Creative plan answer correction")
        assert SHIFT_LATE_CHARGE in correction_prompt

    def test_a_closed_ending_is_charged_and_rewritten(self, monkeypatch):
        import ai_service

        calls = _plan_fake(monkeypatch, CLOSED_ENDING, [
            {"stands": False, "charge": CLOSED_CHARGE},
            {"stands": True, "charge": ""},
        ], corrections=[ANSWERING])
        result = _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3}, duration_seconds=15,
        ))
        assert result["script"] == ANSWERING
        assert result["hook_line"] == HOOK
        correction_prompt = next(
            prompt for context, prompt in calls
            if context == "Creative plan answer correction")
        assert CLOSED_CHARGE in correction_prompt

    def test_a_hook_repeat_ending_is_charged_and_rewritten(
            self, monkeypatch):
        import ai_service

        calls = _plan_fake(monkeypatch, REPEATED_ENDING, [
            {"stands": False, "charge": REPEAT_CHARGE},
            {"stands": True, "charge": ""},
        ], corrections=[ANSWERING])
        result = _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3}, duration_seconds=15,
        ))
        assert result["script"] == ANSWERING
        assert result["hook_line"] == HOOK
        correction_prompt = next(
            prompt for context, prompt in calls
            if context == "Creative plan answer correction")
        assert REPEAT_CHARGE in correction_prompt

    def test_a_demo_mismatched_script_is_charged_and_rewritten(
            self, monkeypatch):
        import ai_service

        calls = _plan_fake(monkeypatch, BODY_ROUTINE, [
            {"stands": False, "charge": MISMATCH_CHARGE},
            {"stands": True, "charge": ""},
        ], corrections=[ANSWERING])
        result = _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3}, duration_seconds=15,
            angle=ANGLE,
        ))
        assert result["script"] == ANSWERING
        assert result["hook_line"] == HOOK
        correction_prompt = next(
            prompt for context, prompt in calls
            if context == "Creative plan answer correction")
        assert MISMATCH_CHARGE in correction_prompt

    def test_the_judge_sees_the_demo_brief_and_angle(self, monkeypatch):
        import ai_service

        calls = _plan_fake(monkeypatch, ANSWERING, [
            {"stands": True, "charge": ""},
        ])
        result = _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3}, duration_seconds=15,
            angle=ANGLE,
        ))
        assert result["script"] == ANSWERING
        judge_prompt = next(
            prompt for context, prompt in calls
            if context == "Script answer check")
        # The plan's own demo brief rides in from the draft, and
        # the angle's feature and outcome from the call.
        assert "Record the emotion suggestions." in judge_prompt
        assert FEATURE in judge_prompt
        assert OUTCOME in judge_prompt


class TestPlanPromptArcRelevance:
    def test_the_plan_prompt_states_the_arc_and_relevance_rules(
            self, monkeypatch):
        import ai_service

        prompts = []

        async def fake(system_message, prompt, context, **kwargs):
            prompts.append((context, prompt))
            if context == "Creative plan hook candidates":
                return {"hooks": []}
            if context in ("Script shift check", "Script answer check"):
                return {"stands": True, "charge": ""}
            return _plan(ANSWERING)

        monkeypatch.setattr(ai_service, "_chat_json", fake)
        _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3}, duration_seconds=15,
        ))
        draft_prompt = next(p for c, p in prompts if c == "Creative plan")
        assert "the question the demo answers" in draft_prompt
        assert "a routine the demo cannot answer" in draft_prompt


# Kasra's live walk (Dec 6 2026) produced this exact pair on a real
# plan: the script opened by repeating the hook's whole first clause
# near-verbatim, and a middle line leaned on the vague stand-in
# "That blank". The gate now charges both.
WALK_HOOK = "I'm hearing my words reflected back as a clear emotion name."
WALK_SCRIPT = (
    "Hearing my words reflected back as a clear emotion name helped when my manager added a task. "
    "That blank eased a bit. "
    "I still wonder what name fits it."
)
WALK_ANSWERING = (
    "Out loud, the flat feeling finds its word before breakfast. "
    "My chest loosens a little as the name lands. "
    "I still wonder what it will be called tomorrow."
)
WALK_DEMO = (
    "The phone footage shows a voice entry being spoken and the screen "
    "suggesting a clear emotion label from the person's own words."
)
WALK_CHARGE = (
    "the script's first sentence restates the hook line's own wording instead of "
    "answering it in fresh words, and a middle sentence leans on the vague "
    "stand-in 'that blank'"
)


def _walk_plan(script):
    plan = _plan(script)
    plan["hook_line"] = WALK_HOOK
    plan["beat_timeline"] = [
        {"start": 0, "end": 3, "label": "hook", "text": WALK_HOOK},
        {"start": 3, "end": 15, "label": "middle", "text": script},
    ]
    plan["demo_brief"] = WALK_DEMO
    return plan


def _walk_plan_fake(monkeypatch, corrections):
    """The plan-chain fake for the walk pair: the first answer
    judgment convicts on both new charges, the correction stands."""
    import ai_service

    calls = []
    answers = [
        {"stands": False, "charge": WALK_CHARGE},
        {"stands": True, "charge": ""},
    ]
    fixes = list(corrections)

    async def fake(system_message, prompt, context, **kwargs):
        calls.append((context, prompt))
        if context == "Script answer check":
            return answers.pop(0) if answers else {"stands": True, "charge": ""}
        if context == "Script shift check":
            return {"stands": True, "charge": ""}
        if context == "Creative plan answer correction":
            return _walk_plan(fixes.pop(0) if fixes else WALK_ANSWERING)
        if context == "Creative plan hook candidates":
            return {"hooks": []}
        return _walk_plan(WALK_SCRIPT)

    monkeypatch.setattr(ai_service, "_chat_json", fake)
    return calls


class TestWalkJudgeCharges:
    def test_the_judge_charges_a_first_sentence_that_restates_the_hook(self, monkeypatch):
        prompt = _judge_prompt(monkeypatch)
        assert "restates the hook" in prompt

    def test_the_judge_charges_a_vague_stand_in_in_any_sentence(self, monkeypatch):
        prompt = _judge_prompt(monkeypatch)
        assert "ANY sentence" in prompt
        assert "vague stand-in" in prompt


class TestWalkPair:
    def test_the_walk_pair_is_corrected_once_and_the_hook_is_untouched(self, monkeypatch):
        import ai_service

        calls = _walk_plan_fake(monkeypatch, [WALK_ANSWERING])
        result = _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3}, duration_seconds=15,
        ))
        assert result["script"] == WALK_ANSWERING
        assert result["hook_line"] == WALK_HOOK
        assert _contexts(calls).count("Creative plan answer correction") == 1
        # The correction carries the new charges' remedy in words:
        # answer in fresh words, never restate the hook's wording.
        correction_prompt = next(
            prompt for context, prompt in calls
            if context == "Creative plan answer correction")
        assert "fresh words" in correction_prompt
