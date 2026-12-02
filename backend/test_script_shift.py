"""The script's shift stands as its own sentence (Kasra's order,
Dec 1 2026).

Kasra rated three scripts Flash read back to him and every one lost
its ground at the same place — the emotional shift. In one the shift
was squeezed into the same final sentence as the open ending; in two
it never landed at all ("My chest stays tight while I wonder what
name fits that feeling." — the story ends in the state it began). He
ordered two changes:

1. The ending becomes a hard two-sentence structure in the
   script-writing instruction — the second-to-last sentence carries
   one concrete felt change, the last carries only the open wonder —
   enforced the way coverage is enforced: a judgment (the checklist's
   own question, asked of the model) plus a bounded rewrite loop at
   the generation seat, exhaustion failing loudly.
2. Each script generation also receives the app's own most recent
   scripts with the exact reason each lost ground, read from the
   stored craft judgments — never a fabricated verdict.

The three scripts below are Kasra's rated shapes, sized to the
15-second plan band the generation enforces.
"""

import asyncio
import json

import pytest


def _run(coro):
    return asyncio.run(coro)


HOOK = "Shaky hands Tuesday, I'm chasing words before they fade."
# The 8/10 shape: the shift ("stops blocking me") shares the last
# sentence with the open wonder.
MERGED = (
    "I just speak for a minute while I pace the room, and my hands "
    "stay empty. The blank page stops blocking me, and I still "
    "wonder what name fits this feeling."
)
# The 7.5/10 shape: no shift anywhere — the chest stays tight and
# the story ends in the state it began.
MISSING = (
    "I shake out my palms mid-step and talk aloud for a minute "
    "instead of typing it all out. My chest stays tight while I "
    "wonder what name fits that feeling."
)
# The ordered shape: action, the shift in its own sentence, then
# the last sentence carrying only the open wonder.
COMPLIANT = (
    "I shake out my palms mid-step and speak aloud for a minute "
    "instead of typing it all. The tightness in my chest loosens. "
    "I still wonder what name fits."
)
# The script on file in the remake tests: a remake candidate equal
# to it would be refused as unchanged before any other check, so
# the candidates below must differ from it.
ON_FILE = (
    "I talk through it while the kettle boils, one slow word at a "
    "time. My chest stays tight while I wonder what name fits "
    "that feeling."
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


def _plan_fake(monkeypatch, draft_script, judge_verdicts, correction_script=None):
    """A context-dispatching _chat_json fake for the plan chain.

    `judge_verdicts` is a queue for the shift check; once it runs
    out the judge stands the script. Every other stage of the chain
    is answered so the draft survives it unchanged: no bake-off
    candidates, and a craft correction that returns the draft
    itself (an equal score keeps the first draft by the chain's
    own rule).
    """
    import ai_service

    calls = []
    verdicts = list(judge_verdicts)

    async def fake(system_message, prompt, context, **kwargs):
        calls.append(context)
        if context == "Script shift check":
            if verdicts:
                return verdicts.pop(0)
            return {"stands": True, "charge": ""}
        if context == "Creative plan shift correction":
            return _plan(correction_script or COMPLIANT)
        if context == "Creative plan hook candidates":
            return {"hooks": []}
        return _plan(draft_script)

    monkeypatch.setattr(ai_service, "_chat_json", fake)
    return calls


class TestShiftJudge:
    def test_a_standing_verdict_parses(self, monkeypatch):
        import ai_service

        async def fake(system_message, prompt, context, **kwargs):
            assert context == "Script shift check"
            return {"stands": True, "charge": ""}

        monkeypatch.setattr(ai_service, "_chat_json", fake)
        assert _run(ai_service._judge_script_shift(HOOK, COMPLIANT)) == (True, "")

    def test_a_conviction_carries_its_charge(self, monkeypatch):
        import ai_service

        async def fake(system_message, prompt, context, **kwargs):
            return {
                "stands": False,
                "charge": "the shift shares the last sentence with the open wonder",
            }

        monkeypatch.setattr(ai_service, "_chat_json", fake)
        stands, charge = _run(ai_service._judge_script_shift(HOOK, MERGED))
        assert stands is False
        assert "last sentence" in charge

    def test_an_unusable_reply_leaves_the_script_standing(self, monkeypatch):
        import ai_service

        async def fake(system_message, prompt, context, **kwargs):
            return {"verdicts": []}

        monkeypatch.setattr(ai_service, "_chat_json", fake)
        assert _run(ai_service._judge_script_shift(HOOK, MERGED)) is None

    def test_a_failed_judge_call_leaves_the_script_standing(self, monkeypatch):
        import ai_service

        async def fake(system_message, prompt, context, **kwargs):
            raise RuntimeError("provider down")

        monkeypatch.setattr(ai_service, "_chat_json", fake)
        assert _run(ai_service._judge_script_shift(HOOK, MERGED)) is None

    def test_an_empty_script_is_never_judged(self, monkeypatch):
        import ai_service

        async def fake(system_message, prompt, context, **kwargs):
            raise AssertionError("no call should be made")

        monkeypatch.setattr(ai_service, "_chat_json", fake)
        assert _run(ai_service._judge_script_shift(HOOK, "")) is None
        assert _run(ai_service._judge_script_shift(HOOK, "   ")) is None


class TestPlanShiftGate:
    def test_a_merged_shift_is_rewritten_before_the_plan_is_shown(self, monkeypatch):
        import ai_service

        calls = _plan_fake(monkeypatch, MERGED, [
            {"stands": False,
             "charge": "the shift shares the last sentence with the open wonder"},
            {"stands": True, "charge": ""},
        ])
        result = _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3}, duration_seconds=15,
        ))
        assert result["script"] == COMPLIANT
        assert result["hook_line"] == HOOK
        assert "Creative plan shift correction" in calls

    def test_a_missing_shift_is_rewritten_before_the_plan_is_shown(self, monkeypatch):
        import ai_service

        calls = _plan_fake(monkeypatch, MISSING, [
            {"stands": False,
             "charge": "no sentence carries the shift — the story ends in the state it began"},
            {"stands": True, "charge": ""},
        ])
        result = _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3}, duration_seconds=15,
        ))
        assert result["script"] == COMPLIANT
        assert "Creative plan shift correction" in calls

    def test_a_script_that_never_lands_its_shift_fails_loudly(self, monkeypatch):
        import ai_service

        _plan_fake(
            monkeypatch, MISSING,
            [{"stands": False, "charge": "no sentence carries the shift"}] * 6,
            correction_script=MISSING,
        )
        with pytest.raises(RuntimeError, match="shift"):
            _run(ai_service.generate_creative_plan(
                profile={}, template={"hook_seconds": 3}, duration_seconds=15,
            ))

    def test_a_compliant_script_passes_untouched(self, monkeypatch):
        import ai_service

        calls = _plan_fake(monkeypatch, COMPLIANT, [
            {"stands": True, "charge": ""},
        ])
        result = _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3}, duration_seconds=15,
        ))
        assert result["script"] == COMPLIANT
        assert "Creative plan shift correction" not in calls

    def test_a_silent_judge_leaves_the_draft_standing(self, monkeypatch):
        import ai_service

        calls = _plan_fake(monkeypatch, MERGED, [])
        # An empty verdict queue answers "stands" in this fake; make
        # the judge fail outright instead — the coverage contract:
        # a judge that cannot speak never refuses a draft.
        import ai_service as _ai

        async def failing(system_message, prompt, context, **kwargs):
            if context == "Script shift check":
                raise RuntimeError("provider down")
            if context == "Creative plan hook candidates":
                return {"hooks": []}
            return _plan(MERGED)

        monkeypatch.setattr(_ai, "_chat_json", failing)
        result = _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3}, duration_seconds=15,
        ))
        assert result["script"] == MERGED


class TestRemakeShiftGate:
    def _remake_fake(self, monkeypatch, candidates, judge_verdicts):
        import ai_service

        replies = list(candidates)
        verdicts = list(judge_verdicts)
        calls = []

        async def fake(system_message, prompt, context, **kwargs):
            calls.append(context)
            if context == "Script shift check":
                if verdicts:
                    return verdicts.pop(0)
                return {"stands": True, "charge": ""}
            return {"line": replies.pop(0)}

        monkeypatch.setattr(ai_service, "_chat_json", fake)
        return calls

    def test_a_convicted_remake_is_corrected(self, monkeypatch):
        import ai_service

        self._remake_fake(monkeypatch, [MISSING, COMPLIANT], [
            {"stands": False, "charge": "no sentence carries the shift"},
            {"stands": True, "charge": ""},
        ])
        result = _run(ai_service.rewrite_whole_script(
            {}, None, ON_FILE, hook_line=HOOK, max_chars=300,
        ))
        assert result == COMPLIANT

    def test_a_remake_that_never_lands_its_shift_is_refused(self, monkeypatch):
        import ai_service

        self._remake_fake(monkeypatch, [MISSING, MISSING, MISSING], [
            {"stands": False, "charge": "no sentence carries the shift"},
        ] * 3)
        with pytest.raises(ai_service.RewriteRefusal, match="shift"):
            _run(ai_service.rewrite_whole_script(
                {}, None, ON_FILE, hook_line=HOOK, max_chars=300,
            ))

    def test_a_compliant_remake_passes_without_a_correction(self, monkeypatch):
        import ai_service

        calls = self._remake_fake(monkeypatch, [COMPLIANT], [
            {"stands": True, "charge": ""},
        ])
        result = _run(ai_service.rewrite_whole_script(
            {}, None, ON_FILE, hook_line=HOOK, max_chars=300,
        ))
        assert result == COMPLIANT
        assert calls.count("Script rewrite") == 1


class TestShiftInstruction:
    def test_the_shared_rules_state_the_two_sentence_ending(self):
        import ai_service

        block = ai_service._spoken_line_rules_block()
        assert "SECOND-TO-LAST" in block
        assert "ONLY the open wonder" in block

    def test_the_plan_prompt_states_the_structure(self, monkeypatch):
        import ai_service

        prompts = []

        async def fake(system_message, prompt, context, **kwargs):
            prompts.append((context, prompt))
            if context == "Creative plan hook candidates":
                return {"hooks": []}
            if context == "Script shift check":
                return {"stands": True, "charge": ""}
            return _plan(COMPLIANT)

        monkeypatch.setattr(ai_service, "_chat_json", fake)
        _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3}, duration_seconds=15,
        ))
        draft_prompt = next(p for c, p in prompts if c == "Creative plan")
        assert "second-to-last" in draft_prompt
        assert "only the open wonder" in draft_prompt.lower()


class TestRecentScriptLessons:
    def _row(self, hook, script, *, judged=True, stamp_matches=True):
        import ai_service
        import creative_quality

        row = {
            "hook_line": hook,
            "script": script,
            "hook_seconds": 3,
            "duration_seconds": 15,
            "cover_text": "",
            "quality_report_model": None,
            "quality_report_stamp": None,
        }
        if judged:
            report = creative_quality.assess_spoken_quality(
                hook, script, hook_seconds=3, total_seconds=15)
            row["quality_report_model"] = json.dumps(report)
            stamp = ai_service.quality_report_stamp(
                hook, script, hook_seconds=3, total_seconds=15,
                app_name="", cover_text="")
            row["quality_report_stamp"] = stamp if stamp_matches else "stale"
        return row

    def test_lessons_come_from_the_stored_judgment(self):
        import ai_service
        import creative_quality

        row = self._row(HOOK, MISSING)
        report = creative_quality.assess_spoken_quality(
            HOOK, MISSING, hook_seconds=3, total_seconds=15)
        weakest = min(
            report["dimensions"].values(),
            key=lambda d: d["score"] / d["weight"])
        lessons = ai_service.recent_script_lessons([row])
        assert len(lessons) == 1
        assert lessons[0]["script"] == MISSING
        assert weakest["label"] in lessons[0]["loss"]
        # The loss is the stored lift, bounded: its head rides
        # whole even when the cap trims the tail.
        assert weakest["next_step"][:80] in lessons[0]["loss"]

    def test_an_unjudged_row_is_simply_not_included(self):
        import ai_service

        rows = [
            self._row(HOOK, MISSING, judged=False),
            self._row(HOOK, COMPLIANT),
        ]
        lessons = ai_service.recent_script_lessons(rows)
        assert [lesson["script"] for lesson in lessons] == [COMPLIANT]

    def test_a_stale_stamp_is_no_judgment(self):
        import ai_service

        lessons = ai_service.recent_script_lessons(
            [self._row(HOOK, MISSING, stamp_matches=False)])
        assert lessons == []

    def test_at_most_four_lessons_ride(self):
        import ai_service

        rows = [self._row(HOOK, MISSING) for _ in range(6)]
        assert len(ai_service.recent_script_lessons(rows)) == 4

    def test_the_block_is_absent_without_lessons(self):
        import ai_service

        assert ai_service._recent_scripts_block(None) == ""
        assert ai_service._recent_scripts_block([]) == ""

    def test_the_block_names_each_loss(self):
        import ai_service

        block = ai_service._recent_scripts_block(
            [{"script": MISSING, "loss": "Story arc / payoff — land the shift"}])
        assert "most recent scripts for this app" in block.lower()
        assert "Do not repeat the named loss" in block
        assert MISSING in block
        assert "land the shift" in block
        # The lessons bind the script only — the hook line is never
        # steered by them.
        assert "hook" in block.lower()

    def test_the_plan_prompt_carries_the_block(self, monkeypatch):
        import ai_service

        prompts = []

        async def fake(system_message, prompt, context, **kwargs):
            prompts.append((context, prompt))
            if context == "Creative plan hook candidates":
                return {"hooks": []}
            if context == "Script shift check":
                return {"stands": True, "charge": ""}
            return _plan(COMPLIANT)

        monkeypatch.setattr(ai_service, "_chat_json", fake)
        _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3}, duration_seconds=15,
            recent_scripts=[{"script": MISSING, "loss": "Story arc — a loss"}],
        ))
        draft_prompt = next(p for c, p in prompts if c == "Creative plan")
        assert "most recent scripts for this app" in draft_prompt.lower()
        assert MISSING in draft_prompt

    def test_the_plan_prompt_has_no_block_without_history(self, monkeypatch):
        import ai_service

        prompts = []

        async def fake(system_message, prompt, context, **kwargs):
            prompts.append((context, prompt))
            if context == "Creative plan hook candidates":
                return {"hooks": []}
            if context == "Script shift check":
                return {"stands": True, "charge": ""}
            return _plan(COMPLIANT)

        monkeypatch.setattr(ai_service, "_chat_json", fake)
        _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3}, duration_seconds=15,
        ))
        draft_prompt = next(p for c, p in prompts if c == "Creative plan")
        assert "most recent scripts for this app" not in draft_prompt.lower()

    def test_the_strategy_prompt_carries_the_block(self, monkeypatch):
        import ai_service

        prompts = []

        async def fake(system_message, prompt, context, **kwargs):
            prompts.append(prompt)
            strategy = {key: "x" for key in ai_service.REQUIRED_STRATEGY_KEYS}
            strategy.update({
                "scene": {}, "performance": {},
                "segments": [
                    {"seconds": 3, "goal": "g", "script": "A short hook line.",
                     "action": "a"},
                    {"seconds": 12, "goal": "g", "script": "A short middle line.",
                     "action": "a"},
                ],
                "messaging_pillars": [], "emotional_triggers": [],
            })
            return strategy

        monkeypatch.setattr(ai_service, "_chat_json", fake)
        _run(ai_service.generate_video_strategy(
            profile={}, template={}, hook_seconds=3, total_duration=15,
            recent_scripts=[{"script": MISSING, "loss": "Story arc — a loss"}],
        ))
        assert "most recent scripts for this app" in prompts[0].lower()

    def test_the_hook_prompt_never_carries_the_block(self, monkeypatch):
        import ai_service

        prompts = []

        async def fake(system_message, prompt, context, **kwargs):
            prompts.append(prompt)
            if context == "Hook line hook candidates":
                return {"hooks": []}
            return {
                "hook_line": HOOK,
                "hook_action": "She shakes out her palms mid-step.",
                "closing_action": "She lifts her chin, still mid-step.",
                "location": "kitchen doorway",
            }

        monkeypatch.setattr(ai_service, "_chat_json", fake)
        try:
            _run(ai_service.generate_hook_line({"duration_seconds": 5}, {}))
        except Exception:
            pass
        assert prompts, "the hook generation should have asked the model"
        for prompt in prompts:
            assert "most recent scripts for this app" not in prompt.lower()
