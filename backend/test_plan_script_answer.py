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
   does not take up the hook's effort, object or image (or opens
   on an unrelated new body signal), and a script that trades
   the hook's one object for a new one midway.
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


HOOK = "I'm racing for my words after masking before they fade."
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
        assert _contexts(calls).count("Creative plan answer correction") == 3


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
