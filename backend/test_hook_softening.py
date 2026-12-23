"""The softening rule: no hook line stands with a hard race
word in it (Kasra's order, Dec 12 2026).

Kasra's rule, agreed Dec 12 2026 and built Dec 15 2026: a
check reads every generated hook line before the line stands.
Hard race words — the race and rush stems he named — fail the
check, and the writer rewrites the line softer inside the same
generation. The Cost-first lead fix (Dec 13 2026, live) is the
pattern: a deterministic charge (`_hook_softness_issues`,
beside `_opening_lead_issues`), named in the correction, the
rewrite bounded by the standing loops and the generation
budget, no user-facing step added.

Unlike the lead, the rule is not a toggle: it stands with
every Opening Tool off, on every hook surface —

  * HookSnap: the charge rides the draft loop's one bill
    (`_line_issues` in `generate_hook_line`), so the bake-off's
    filter, the craft correction's acceptance and the coverage
    and opening corrections all hold their lines to it too;
  * Create's plan: the charge rides `_plan_hook_line_issues`,
    so the settled hook is judged for it at the hook-line gate
    (in the base issues, never in the lead's stand-down) and
    every coverage correction candidate is held to it, and the
    plan bake-off's filter carries it beside the lead's;
  * the plan-less strategy: its own hook line answers to it
    at the acceptance seat, refused under its own name;
  * the clearer-hook rewrite: a suggestion that keeps or
    lands a race word is charged and corrected in its loop,
    and refused if it never softens.

A line with no race word is charged nothing: every pin below
that asserts a clean line's path (one write, no correction,
byte-for-byte the old outcome) is the rule's other half.

The Dec 22 2026 round (Kasra's order, after his live hook
failed whole over the word "racing"): the softening now
applies to the generation output in the first attempt,
without failing. The teaching was rewritten first — the
shared spoken-line block and the steering no longer model
the racing form, they model the reaching one — and at the
two seats that hand the founder a hook (the HookSnap draft
loop and the clearer-hook rewrite) a line whose ONLY charge
is the softening rule is softened in place by
`_soften_hook_line` inside the same attempt and re-read by
every gate before it stands. The check itself is untouched
and still charges first, everywhere it stood: the plan's
line gate, the bake-off filters and the plan-less strategy
keep their model-rewrite paths and their refusals exactly
as the pins below hold them.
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

# The racing line and its softened twin: same trying, same
# object, same open end — the only difference is the race word.
RACING = "I'm racing to name this tight feeling before it slips away."
SOFT = "I'm trying to name this tight feeling before it slips away."
assert len(RACING) <= 60 and len(SOFT) <= 60
assert len(RACING.split()) <= 12 and len(SOFT.split()) <= 12

RUSHING = "Always in a rush, I lose the word before I can say it."
assert len(RUSHING) <= 60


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


def _stub_generation(monkeypatch, hook_line_replies, candidates=()):
    """One HookSnap generation on scripted replies, the
    cost-first suite's shape: the draft loop draws from the
    queue (the last entry repeats), the bake-off offers the
    scripted candidates, and both judges pass every line, so
    only the seats under test can move the outcome."""
    calls = []
    queue = list(hook_line_replies)

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        context = kwargs.get("context")
        if context == "Hook line":
            reply = queue.pop(0) if len(queue) > 1 else queue[0]
            if isinstance(reply, Exception):
                raise reply
            return _hook_reply(reply)
        if context == "Creative plan hook candidates":
            return {"hooks": list(candidates)}
        if context == "Hook coverage check":
            section = kwargs["prompt"].split("THE LINES:\n", 1)[1]
            return {"verdicts": [
                {"on_coverage": True, "reason": ""}
                for raw in section.splitlines()
                if re.match(r"^\d+\.\s+", raw.strip())]}
        if context == "Hook opening check":
            section = kwargs["prompt"].split("THE LINES:\n", 1)[1]
            return {
                "verdicts": [
                    {"opens_right": True, "reason": ""}
                    for raw in section.splitlines()
                    if re.match(r"^\d+\.\s+", raw.strip())],
                "set_issue": ""}
        return {}

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    return calls


def _calls(calls, context):
    return [c for c in calls if c.get("context") == context]


# ------------------------------------------------------- the check


class TestTheCheckItself:
    def test_a_racing_line_is_charged_and_the_word_named(self):
        issues = ai_service._hook_softness_issues(RACING)
        assert len(issues) == 1
        assert "hard race word 'racing'" in issues[0]
        assert "a hook never races" in issues[0]

    def test_a_rush_line_is_charged_and_the_word_named(self):
        issues = ai_service._hook_softness_issues(RUSHING)
        assert len(issues) == 1
        assert "hard race word 'rush'" in issues[0]

    def test_every_spoken_form_of_the_two_stems_charges(self):
        for line in (
            "My thoughts race before I can name them.",
            "My thoughts raced all night before dawn.",
            "She races for the word before it fades.",
            "I'm rushing to say it before the moment goes.",
            "I rushed the words and lost the feeling.",
            "The words rush out before I can hold them.",
        ):
            assert ai_service._hook_softness_issues(line), line

    def test_soft_lines_are_charged_nothing(self):
        for line in (
            SOFT,
            "I'm reaching to name this tight feeling before it slips.",
            "I'm catching the word for this feeling before it fades.",
            "I hold my thought steady before it loops again.",
            # Substrings are not hits: the stems bind as words,
            # so grace and crush never trip the check.
            "Her grace under pressure, no crush of words at all.",
        ):
            assert ai_service._hook_softness_issues(line) == [], line

    def test_an_empty_line_is_charged_nothing(self):
        assert ai_service._hook_softness_issues("") == []
        assert ai_service._hook_softness_issues(None) == []


# ------------------------------------------------ HookSnap's draft


class TestHookSnapDraftLoop:
    def test_a_racing_draft_is_softened_inside_the_first_attempt(
            self, monkeypatch):
        # Kasra's Dec 22 2026 bar: the softening applies to
        # the output in the first attempt, without failing —
        # one write, and the line that stands is the same
        # line with the race word swapped for its soft form.
        # (The fixture is sized so the softened line still
        # fits the 60 characters: reaching runs two letters
        # longer than racing.)
        calls = _stub_generation(monkeypatch, [
            "I'm racing to name this feeling before it slips away."])
        out = _run(ai_service.generate_hook_line(_project(), PROFILE))
        assert out["hook_line"] == (
            "I'm reaching to name this feeling before "
            "it slips away.")
        assert len(_calls(calls, "Hook line")) == 1

    def test_a_chasing_draft_is_softened_to_catching_on_the_first_write(
            self, monkeypatch):
        calls = _stub_generation(monkeypatch, [
            "I'm chasing the word for this feeling before it fades."])
        out = _run(ai_service.generate_hook_line(_project(), PROFILE))
        assert out["hook_line"] == (
            "I'm catching the word for this feeling before it fades.")
        assert len(_calls(calls, "Hook line")) == 1

    def test_a_clean_draft_stands_on_the_first_write(self, monkeypatch):
        calls = _stub_generation(monkeypatch, [SOFT])
        out = _run(ai_service.generate_hook_line(_project(), PROFILE))
        assert out["hook_line"] == SOFT
        assert len(_calls(calls, "Hook line")) == 1

    def test_a_racing_draft_with_another_charge_keeps_the_rewrite_path(
            self, monkeypatch):
        # The in-place softening stands down when any other
        # charge stands beside the softening rule: an
        # unfinished racing line is corrected by the writer
        # inside the loop, as before — the correction naming
        # the race word — and the soft reply that follows is
        # the line that stands.
        unfinished = (
            "I'm racing to name this tight feeling before it slips away")
        calls = _stub_generation(monkeypatch, [unfinished, SOFT])
        out = _run(ai_service.generate_hook_line(_project(), PROFILE))
        assert out["hook_line"] == SOFT
        drafts = _calls(calls, "Hook line")
        assert len(drafts) == 2
        assert "hard race word 'racing'" in drafts[1]["prompt"]

    def test_a_racing_draft_with_another_charge_still_refuses(
            self, monkeypatch):
        # Exhaustion still refuses when the best reply
        # carries a charge beside the softening rule: the
        # in-place seat never fires, so the loop's standing
        # refusal is the outcome, the race word named in it.
        unfinished = (
            "I'm racing to name this tight feeling before it slips away")
        _stub_generation(monkeypatch, [unfinished])
        with pytest.raises(RuntimeError, match="hard race word"):
            _run(ai_service.generate_hook_line(_project(), PROFILE))

    def test_a_racing_draft_whose_softened_form_runs_long_still_refuses(
            self, monkeypatch):
        # RACING stands at 59 characters; softened, it runs
        # 61 — past the 60 the hook holds — so the in-place
        # seat stands down (the seat never ships a line a
        # gate would charge) and the loop's standing refusal
        # is the outcome.
        _stub_generation(monkeypatch, [RACING])
        with pytest.raises(RuntimeError, match="hard race word"):
            _run(ai_service.generate_hook_line(_project(), PROFILE))

    def test_the_budget_stop_ships_the_best_reply_the_loop_holds(
            self, monkeypatch):
        # The standing Dec 9 2026 machinery binds a charged
        # correction like every charge in this loop: the
        # budget dying on the correction ships the best reply
        # held, logged — the later stages still judge it.
        # The charge here is the finished-sentence gate, not
        # the softening rule, so the first-attempt seat never
        # fires and the machinery is the loop's own.
        unfinished = (
            "I'm trying to name this tight feeling before it slips away")
        calls = _stub_generation(monkeypatch, [
            unfinished,
            ai_service.GenerationBudgetExhausted("budget spent"),
        ])
        out = _run(ai_service.generate_hook_line(_project(), PROFILE))
        assert out["hook_line"] == unfinished
        assert len(_calls(calls, "Hook line")) == 2


# --------------------------------------- the softening hand


class TestTheSofteningHand:
    def test_every_banned_form_swaps_for_its_soft_form(self):
        pairs = (
            ("My thoughts are racing before dawn.",
             "My thoughts are reaching before dawn."),
            ("She races for the word before it fades.",
             "She reaches for the word before it fades."),
            ("I raced all night and lost the feeling.",
             "I reached all night and lost the feeling."),
            ("I keep a race against the blank page.",
             "I keep a reach against the blank page."),
            ("I'm rushing to say it before the moment goes.",
             "I'm reaching to say it before the moment goes."),
            ("The words rush out before I can hold them.",
             "The words reach out before I can hold them."),
            ("I'm chasing the word before it fades.",
             "I'm catching the word before it fades."),
            ("She chases the name before it hides.",
             "She catches the name before it hides."),
            ("I chased the word and lost the feeling.",
             "I caught the word and lost the feeling."),
        )
        for hard, soft in pairs:
            assert ai_service._soften_hook_line(hard) == soft, hard

    def test_the_swap_keeps_the_words_case(self):
        assert ai_service._soften_hook_line(
            "Racing to name it, I lose the word."
        ) == "Reaching to name it, I lose the word."

    def test_a_clean_line_stands_word_for_word(self):
        assert ai_service._soften_hook_line(SOFT) == SOFT

    def test_a_softened_line_is_charged_nothing(self):
        for line in (RACING, RUSHING,
                     "I'm chasing the word before it fades."):
            softened = ai_service._soften_hook_line(line)
            assert ai_service._hook_softness_issues(softened) == [], line


# ------------------------------------------- the teaching


class TestTheTeachingStandsSoft:
    def test_the_shared_block_models_the_reaching_form(self):
        block = ai_service._spoken_line_rules_block()
        # The model lines stand softened...
        assert "I'm reaching to name" in block
        assert "I'm reaching for my words" in block
        assert "am I reaching for my words" in block
        assert "END MID-REACH, NOT ON THE VERDICT" in block
        assert "live reach" in block
        # ...and no model line or law in the block carries
        # the form the check charges any more.
        assert "I'm racing" not in block
        assert "am I racing" not in block
        assert "live race" not in block
        assert "END MID-RACE" not in block
        assert "(racing, catching" not in block

    def test_the_action_opening_steer_models_the_reaching_form(self):
        block = ai_service._hook_steering_block(_project(), PROFILE)
        assert "(the reaching form)" in block
        assert "(the racing form)" not in block


# ------------------------------------------------ the bake-off


class TestBakeOffFilter:
    # Measured on the shipped scorer against an empty script
    # (this page's scoring): the draft 48, the racing star 60,
    # the clean low candidate 47. Score is not the decider for
    # the star — the gate is.
    DRAFT = "I'm trying to say it out loud before the moment slips away."
    RACING_STAR = "I'm racing to name why my chest tightens every single night."
    CLEAN_LOW = "I'm trying to name the feeling before it slips."

    def test_a_racing_candidate_never_wins_and_never_stands_as_alternate(
            self, monkeypatch):
        _stub_generation(
            monkeypatch, [self.DRAFT],
            candidates=[self.RACING_STAR, self.CLEAN_LOW])
        out = _run(ai_service.generate_hook_line(_project(), PROFILE))
        # The star outscores the draft by twelve and is out
        # before scoring: the draft stands, and the only
        # alternate is the clean candidate.
        assert out["hook_line"] == self.DRAFT
        assert out["hook_alternates"] == [self.CLEAN_LOW]


# ------------------------------------------------ Create's plan


SCRIPT = (
    "I shake out my palms mid-step and speak aloud for a minute "
    "instead of typing it all. The tightness in my chest loosens. "
    "I still wonder what name fits."
)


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


class TestPlanLineGate:
    def test_the_plan_bill_charges_a_racing_line_by_name(self):
        issues = ai_service._plan_hook_line_issues(
            RACING, hook_budget=60, allows_question=False)
        assert len(issues) == 1
        assert "hard race word 'racing'" in issues[0]

    def test_the_plan_bill_passes_the_softened_line(self):
        assert ai_service._plan_hook_line_issues(
            SOFT, hook_budget=60, allows_question=False) == []

    def _guard(self, monkeypatch, correction):
        calls = []

        async def fake(system_message, prompt, context, **kwargs):
            calls.append((context, prompt))
            return correction

        monkeypatch.setattr(ai_service, "_chat_json", fake)
        out = _run(ai_service._enforce_plan_hook_line_gates(
            _plan(RACING, SCRIPT), RACING, SCRIPT,
            system_message="sys", prompt="prompt",
            hook_budget=60, middle_budget=1000,
            allows_question=False, script_band=None,
        ))
        return out, calls

    def test_a_racing_settled_hook_is_rewritten_and_the_plan_carries_the_soft_line(
            self, monkeypatch):
        (result, hook, script), calls = self._guard(
            monkeypatch, _plan(SOFT, SCRIPT))
        assert hook == SOFT
        assert result["hook_line"] == SOFT
        assert [context for context, _ in calls] == [
            "Creative plan hook correction"]
        assert "hard race word 'racing'" in calls[0][1]

    def test_a_settled_hook_that_never_softens_fails_loudly(
            self, monkeypatch):
        with pytest.raises(RuntimeError, match="hard race word"):
            self._guard(monkeypatch, _plan(RACING, SCRIPT))


# --------------------------------------------------- the rewrite


class TestTheRewriteSeat:
    def _fake_chat(self, monkeypatch, replies):
        calls = []

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            calls.append({"prompt": prompt, "context": context})
            return replies[min(len(calls) - 1, len(replies) - 1)]

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        return calls

    def test_a_racing_suggestion_is_softened_inside_the_first_attempt(
            self, monkeypatch):
        # Kasra's Dec 22 2026 bar at the rewrite seat: the
        # first suggestion carries the race word as its only
        # fault, so the softening is applied to it in place —
        # one call, and the founder is handed the softer line
        # instead of the refusal his live run hit.
        calls = self._fake_chat(monkeypatch, [
            {"hook_line": "I'm racing to name the feeling before it slips."},
        ])
        line = _run(ai_service.rewrite_hook_line(
            {}, None, "I lose the feeling before I can name it.",
            max_chars=60))
        assert line == "I'm reaching to name the feeling before it slips."
        assert len(calls) == 1

    def test_a_suggestion_whose_softened_form_breaks_its_length_fails_honestly(
            self, monkeypatch):
        # The in-place seat stands down when the softened
        # line would break a seat the swap can move: this
        # suggestion fits its 48 characters racing (47) and
        # runs long softened (49), so the standing correction
        # runs, the writer never lands a fitting soft line,
        # and the refusal names the racing honestly.
        self._fake_chat(monkeypatch, [
            {"hook_line": "I'm racing to name the feeling before it slips."},
        ])
        with pytest.raises(ai_service.RewriteRefusal) as err:
            _run(ai_service.rewrite_hook_line(
                {}, None, "I lose the feeling before I can name it.",
                max_chars=48))
        assert "kept racing" in str(err.value)


# --------------------------------------------------- the strategy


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


class TestThePlanLessStrategy:
    MIDDLE = (
        "I speak the feeling out loud for a minute instead of "
        "typing it. The tightness loosens as the words land.")

    def _run_strategy(self, monkeypatch, reply):
        async def fake_chat_json(system_message, prompt, context, **kwargs):
            return reply

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        return _run(ai_service.generate_video_strategy(
            profile={"brand_name": "Test"},
            template={"name": "T", "hook_seconds": 3},
            hook_seconds=3, total_duration=20,
            opening_tools=None))

    def test_a_plan_less_strategy_with_a_racing_hook_is_refused(
            self, monkeypatch):
        with pytest.raises(RuntimeError, match="hook line races"):
            self._run_strategy(monkeypatch, _strategy_reply(
                "I'm racing to name it before it slips.", self.MIDDLE))

    def test_a_plan_less_strategy_with_a_soft_hook_stands(
            self, monkeypatch):
        result = self._run_strategy(monkeypatch, _strategy_reply(
            "I'm reaching to name it before it slips.", self.MIDDLE))
        assert result["hook_line"] == (
            "I'm reaching to name it before it slips.")
