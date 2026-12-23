"""
Tests for the last hook-craft fold (Kasra's order, Dec 9 2026):
the four S's completed inside the existing hook judgment, and
the power phrase as a soft steer in the shared spoken-line
block — two of the three remaining tips from the Kallaway hook
video, folded into the seats the app already has rather than
built as new machinery beside them.

TIP A — THE FOUR-S CHECK, FOLDED INTO THE COVERAGE JUDGE.
Kallaway's four S's: Subject, Stakes, Speed, Super clear.
Subject already rides the coverage judgment and THE GROUND;
Speed rides the surfaces' word and character budgets. The two
S's with no seat — STAKES (the line carries what the trying
costs her; her stated next step is not itself stakes) and
SUPER CLEAR (the line reads one way only, no second read) —
stand as named charges inside `_judge_hook_coverage`, beside
PLAIN WORDS and BEFORE THE APP, on the same (on_coverage,
reason) verdict, so both surfaces' standing correction loops
correct a convicted line by name exactly as they already do.
No second gate, no double judgment: the line is judged once,
on every charge, in the one call.

The claims under test:
  * The judge's prompt carries the STAKES charge — its cost
    definition, and the rule that her stated next step is not
    stakes by itself — and the SUPER CLEAR charge with its
    worked pair, and its closing line names both charges.
  * The verdict shape is unchanged: one (bool, reason) pair
    per line, None when the judge cannot speak.
  * A cost-free line convicted on the stakes charge is
    corrected on HookSnap through the standing loop, and the
    correction charge carries the judge's stakes reason.
  * A two-readings line convicted on the super-clear charge
    is corrected the same way.

TIP B — POWER PHRASES AS A SOFT STEER. The shared block
(`_spoken_line_rules_block`) steers the writer to build ONE
fresh one-to-three-word high-punch phrase into the hook line,
by the twist method (take a phrase shape with punch, twist its
words to this moment, keep the punch, change the wording).
Soft only: no judge charges its absence, and PLAIN WORDS WIN
EVERY FIGHT — a phrase that turns clever, vague or poetic
goes, and the plain wording stands.

The claims under test:
  * The block carries the POWER PHRASE bullet with the twist
    method, the freshness rule, the steer-not-a-gate statement
    and the plain-words precedence, and the bullet rides the
    rewrite seat like every other block rule.
"""
import asyncio
import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import ai_service


def _run(coro):
    return asyncio.run(coro)


# The grounding suite's profile: a clear coverage, and audience
# lines that voice the problem, for the judge to judge against.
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

ANGLE_PROBLEM = (
    "Sad, tired mornings: the day starts heavy and the feeling "
    "still has no name")

# Effort and a stated next step, but NOTHING at stake: no loss
# named, no cost riding along — only the stakes charge can
# convict it.
COST_FREE = "I'm naming this tight feeling and I'll say it out loud."
assert len(COST_FREE) <= 60

# Wordplay that reads two ways — "feeling my way through the
# feeling" plays on its own words — only the super-clear
# charge can convict it.
TWO_READINGS = "I'm feeling my way through the feeling again tonight."
assert len(TWO_READINGS) <= 60

# The corrected line both convictions rewrite toward: the
# effort against a named loss (the stakes ride in it), one
# reading. (Softened from "racing" to "trying" on Dec 15 2026:
# the softening check holds a correction's landing to the same
# bill as any draft.)
CORRECTED = "I'm trying to name this tight feeling before it slips away."
assert len(CORRECTED) <= 60


def _facts_dict():
    return {
        "app_name": PROFILE["brand_name"],
        "problems": PROFILE["problems_solved"],
        "desired_outcomes": PROFILE["desired_outcomes"],
        "outcome_statements": PROFILE["outcome_statements"],
        "use_cases": PROFILE["primary_use_cases"],
        "usage_moments": PROFILE["usage_moments"],
        "features": PROFILE["core_features"],
        "description": PROFILE["brand_description"],
        "voice": PROFILE["tone_voice"],
        "viewer_objections": PROFILE["viewer_objections"],
        "ideal_customer_profile": PROFILE["ideal_customer_profile"],
        "must_not_show": PROFILE["must_not_show"],
    }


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


def _judge(verdicts):
    """A 'Hook coverage check' reply builder (the coverage
    suite's contract): `verdicts` maps a line's exact text to
    (on_coverage, reason); an unmapped line judges on."""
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


def _stub_chat_by_context(monkeypatch, replies_by_context):
    calls = []

    async def fake_chat(**kwargs):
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


class TestTheFourSChargesStandInTheJudge:
    def _judge_prompt(self, monkeypatch):
        captured = {}

        async def fake_chat_json(**call_kwargs):
            captured.update(call_kwargs)
            return {"verdicts": [
                {"on_coverage": True, "reason": ""}]}

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        verdicts = _run(ai_service._judge_hook_coverage(
            [CORRECTED], _facts_dict(), angle_problem=ANGLE_PROBLEM))
        # The verdict shape is unchanged: one (bool, reason) pair.
        assert verdicts == [(True, "")]
        return captured["prompt"]

    def test_the_stakes_charge_stands_with_its_cost_definition(
            self, monkeypatch):
        prompt = self._judge_prompt(monkeypatch)
        assert "STAKES" in prompt
        # The charge convicts a line carrying no cost: what she
        # stands to lose, or what keeps going wrong, if the
        # loop runs on.
        assert "stands to lose" in prompt
        assert "keeps going wrong" in prompt
        assert "nothing at stake" in prompt

    def test_the_stakes_charge_does_not_count_her_next_step(
            self, monkeypatch):
        prompt = self._judge_prompt(monkeypatch)
        # Her stated next step (tip 1) is what she will DO; the
        # stakes are what rides on it — the charge says so, so
        # a line is never passed on its step alone.
        assert "next step is NOT stakes" in prompt

    def test_the_super_clear_charge_stands_with_its_worked_pair(
            self, monkeypatch):
        prompt = self._judge_prompt(monkeypatch)
        assert "SUPER CLEAR" in prompt
        assert "reads one way only" in prompt
        assert "second read" in prompt
        # The worked pair: the one-reading line passes, the
        # wordplay line fails.
        assert "I'm reaching to name this tight feeling before " in prompt
        assert "I'm feeling my way through the feeling" in prompt

    def test_the_closing_line_names_both_charges(self, monkeypatch):
        prompt = self._judge_prompt(monkeypatch)
        assert "stakes and super-clear only" in prompt


class TestTheFourSConvictionsAreCorrected:
    def test_a_cost_free_line_is_corrected_on_the_stakes_charge(
            self, monkeypatch):
        reason = ("the line carries no cost — nothing she stands "
                  "to lose if the loop runs on")
        calls = _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(COST_FREE),
            "Creative plan hook candidates": {"hooks": []},
            "Hook coverage check": _judge({COST_FREE: (False, reason)}),
            "Hook line coverage correction": _hook_reply(CORRECTED),
        })
        out = _run(ai_service.generate_hook_line(_project(), PROFILE))
        assert out["hook_line"] == CORRECTED
        corrections = _calls(calls, "Hook line coverage correction")
        assert len(corrections) == 1
        # The standing charge carries the judge's stakes reason
        # by name, so the rewrite is aimed at the missing cost.
        assert reason in corrections[0]["prompt"]

    def test_a_two_readings_line_is_corrected_on_the_super_clear_charge(
            self, monkeypatch):
        reason = ("the line needs a second read — 'feeling my way "
                  "through the feeling' plays on its own words and "
                  "reads two ways")
        calls = _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(TWO_READINGS),
            "Creative plan hook candidates": {"hooks": []},
            "Hook coverage check": _judge(
                {TWO_READINGS: (False, reason)}),
            "Hook line coverage correction": _hook_reply(CORRECTED),
        })
        out = _run(ai_service.generate_hook_line(_project(), PROFILE))
        assert out["hook_line"] == CORRECTED
        corrections = _calls(calls, "Hook line coverage correction")
        assert len(corrections) == 1
        assert reason in corrections[0]["prompt"]


class TestThePowerPhraseSteer:
    def test_the_block_carries_the_power_phrase_bullet(self):
        block = ai_service._spoken_line_rules_block()
        assert "POWER PHRASE" in block
        # One phrase, one to three words, carrying extra punch.
        assert "one to three words" in block
        assert "extra punch" in block

    def test_the_bullet_teaches_the_twist_method_and_freshness(self):
        block = ai_service._spoken_line_rules_block()
        # Take a phrase shape with punch, twist its words to
        # this moment, keep the punch, change the wording —
        # fresh every time, never lifted whole, never reused.
        assert "twist" in block
        assert "keep the punch" in block or "keeping the punch" in block
        assert "never lift a phrase whole" in block
        assert "fresh" in block

    def test_the_steer_is_soft_and_plain_words_win(self):
        block = ai_service._spoken_line_rules_block()
        # A steer, not a gate: no line is refused for lacking
        # the phrase, and no judge charges its absence.
        assert "steer, not a gate" in block
        assert "no line is refused" in block
        # The precedence, recorded in the block itself: when a
        # phrase turns clever, vague or poetic, it goes.
        assert "PLAIN WORDS WIN" in block
        assert "clever, vague or poetic" in block

    def test_the_steer_rides_the_rewrite_seat(self, monkeypatch):
        captured = {}

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            captured["prompt"] = prompt
            return {"hook_line": CORRECTED}

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        out = _run(ai_service.rewrite_hook_line(
            PROFILE,
            {"kind": "sad_tired_morning",
             "label": "Naming a sad or tired morning",
             "user_problem": ANGLE_PROBLEM},
            COST_FREE))
        assert out == CORRECTED
        assert "POWER PHRASE" in captured["prompt"]
