"""The picked-angle round (Kasra's order, Dec 16 2026).

Kasra's live run, in his words: he picked the first angle,
"Talking instead of typing to start". His hook opened on
words blanking out — the SECOND angle's ground. His cover
text carried "dread", the second angle's own word, and
ended with a period. "Racing" stood in his cover text and
"chasing" in his hook. Four charges close that run:

  * THE GROUND: the hook, the script and the cover text stay
    on the PICKED angle's ground. Which ground a line is
    built on is a reading, so a model judge
    (`_judge_picked_angle_ground`, the moment-fit judge's
    pattern) reads each line against the picked angle and
    the rival angles of the same profile; a convicted line
    is charged by name and rewritten inside the same
    generation at the seats the softening charge rides —
    the plan's line gates (a gate of its own, last), the
    plan-less strategy's acceptance, the clearer-hook
    rewrite, the cover suggestion and the post kit's draft.
    A silent judge never refuses words the hard gates
    accepted. No rivals handed over, every seat behaves
    exactly as it did before.
  * THE PERIOD: `_cover_text_issues` already banned
    punctuation anywhere, yet his cover shipped with one —
    the bypass was the post kit's approved cover, shipped
    verbatim and never re-validated (ADR 0145's old seat).
    That seat is closed: an approved cover answers to the
    one cover validation before it stands in the kit, and a
    convicted one stands down whole — the kit drafts a
    fresh, validated cover instead. A clean approved cover
    still ships verbatim.
  * THE RUSH WORDS: racing and chasing rewrite softer in
    the cover too — `_cover_softness_issues` rides the one
    cover validation, and the cover suggestion loop reads
    it by name — and "chasing" joins the softening word
    set (`_HOOK_RACE_WORD_RE`) in hook and cover alike.
  * NOTHING ELSE: a line on the picked angle's ground, with
    no rush word and (for cover) no punctuation, takes the
    exact path it took before at every seat — the clean-path
    pins below are that half of the round.
"""
import asyncio
import re
import sys
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import ai_service
import hashtag_volume


def _run(coro):
    return asyncio.run(coro)


PICKED = {
    "id": "angle-1", "kind": "talking_instead_of_typing",
    "label": "Talking instead of typing to start",
    "user_problem": "Feelings stay unnamed because typing them out feels impossible",
    "hook_promise": "Talking instead of typing to start",
}
RIVAL = {
    "id": "angle-2", "kind": "words_blanking_out",
    "label": "Words blanking out at night",
    "user_problem": "Words blank out and dread creeps in when the day lands",
    "hook_promise": "Words blanking out at night",
}

PROFILE = {
    "brand_name": "Vocolens",
    "app_category": "Wellness",
    "brand_description": "A voice journal: speak your feelings out loud instead of typing them.",
    "core_features": ["Voice entries", "Emotion check-ins"],
    "tone_voice": "Plain and warm, like talking to a friend at the kitchen table.",
}


def _ground_verdicts(prompt):
    """The judge stub's reading: a line carrying the rival's
    own markers (blank, dread) is built on the rival's
    ground; anything else stands on the picked angle's."""
    section = prompt.split("THE LINES:\n", 1)[1].split("\n\nReturn", 1)[0]
    verdicts = []
    for raw in section.splitlines():
        match = re.match(r"^\d+\.\s+(.*)$", raw.strip())
        if not match:
            continue
        line = match.group(1).lower()
        off = "blank" in line or "dread" in line
        verdicts.append({
            "on_picked_angle": not off,
            "reason": (
                "it is built on the rival angle's ground — words "
                "blanking out, the second angle's moment"
                if off else ""),
        })
    return {"verdicts": verdicts}


# ------------------------------------------------------- the judge


class TestTheJudgeItself:
    def test_rival_grounds_exclude_the_picked_angle_itself(self):
        grounds = ai_service._rival_angle_grounds(
            PICKED, [PICKED, RIVAL, dict(RIVAL)])
        assert grounds == [ai_service._angle_ground_text(RIVAL)]

    def test_no_rivals_no_judgment_and_no_call(self, monkeypatch):
        calls = []

        async def fake_chat(**kwargs):
            calls.append(kwargs)
            return _ground_verdicts(kwargs["prompt"])

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
        assert _run(ai_service._judge_picked_angle_ground(
            ["Any line at all."], PICKED, [])) is None
        assert _run(ai_service._judge_picked_angle_ground(
            ["Any line at all."], None, [RIVAL])) is None
        assert calls == []

    def test_verdicts_align_with_the_lines(self, monkeypatch):
        async def fake_chat(**kwargs):
            return _ground_verdicts(kwargs["prompt"])

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
        verdicts = _run(ai_service._judge_picked_angle_ground(
            ["I talk it out loud instead of typing it.",
             "My words blank out before I can speak."],
            PICKED, [RIVAL]))
        assert verdicts[0] == (True, "")
        assert verdicts[1][0] is False
        assert "rival" in verdicts[1][1]

    def test_a_silent_judge_returns_none(self, monkeypatch):
        async def fake_chat(**kwargs):
            raise RuntimeError("provider down")

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
        assert _run(ai_service._judge_picked_angle_ground(
            ["My words blank out."], PICKED, [RIVAL])) is None


# --------------------------------------------------- the rush words


class TestTheRushWords:
    def test_chasing_is_charged_in_a_hook_by_name(self):
        issues = ai_service._hook_softness_issues(
            "I'm chasing the word before it slips away.")
        assert len(issues) == 1
        assert "hard race word 'chasing'" in issues[0]

    def test_every_spoken_form_of_chase_charges(self):
        for line in (
            "I chase the word before it fades.",
            "She chases the feeling before it goes.",
            "I chased the word all night long.",
            "I'm chasing the word before it slips.",
        ):
            assert ai_service._hook_softness_issues(line), line
            assert ai_service._cover_softness_issues(line), line

    def test_racing_in_a_cover_is_charged_by_name(self):
        issues = ai_service._cover_softness_issues(
            "Words racing before they slip")
        assert len(issues) == 1
        assert "hard race word 'racing'" in issues[0]
        # And the one cover validation carries the charge, so
        # every seat that validates a cover whole holds it.
        assert any(
            "hard race word 'racing'" in issue
            for issue in ai_service._cover_text_issues(
                "Words racing before they slip"))

    def test_a_cover_ending_in_a_period_is_charged(self):
        issues = ai_service._cover_text_issues(
            "Words reaching before they slip.")
        assert any("punctuation" in issue for issue in issues)

    def test_clean_lines_are_charged_nothing(self):
        assert ai_service._cover_softness_issues(
            "Words reaching before they slip") == []
        assert ai_service._cover_text_issues(
            "Talking names this tight feeling") == []
        assert ai_service._hook_softness_issues(
            "I'm reaching for the word before it fades.") == []


# --------------------------------------------- HookSnap's draft loop


CHASING = "I'm chasing to name this tight feeling before it slips."
REACHING = "I'm reaching to name this tight feeling before it slips."
assert len(CHASING) <= 60 and len(REACHING) <= 60
assert len(CHASING.split()) <= 12 and len(REACHING.split()) <= 12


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


def _stub_hook_generation(monkeypatch, hook_line_replies):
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


class TestHookSnapChasing:
    def test_a_chasing_draft_is_softened_inside_the_first_attempt(
            self, monkeypatch):
        # Dec 22 2026: the chase stem's draft is softened in
        # place on the first write, like the race stem's —
        # one write, the catching line stands.
        calls = _stub_hook_generation(monkeypatch, [CHASING])
        out = _run(ai_service.generate_hook_line(_project(), PROFILE))
        assert out["hook_line"] == (
            "I'm catching to name this tight feeling before it slips.")
        drafts = [c for c in calls if c.get("context") == "Hook line"]
        assert len(drafts) == 1

    def test_a_clean_draft_stands_on_the_first_write(self, monkeypatch):
        calls = _stub_hook_generation(monkeypatch, [REACHING])
        out = _run(ai_service.generate_hook_line(_project(), PROFILE))
        assert out["hook_line"] == REACHING
        assert len([c for c in calls if c.get("context") == "Hook line"]) == 1


# ------------------------------------------------ the cover suggestion


OFF_COVER = "Words blank out dread returns"
ON_COVER = "Talking names this tight feeling"
RACING_COVER = "Words racing before they slip"
SOFT_COVER = "Words reaching before they slip"
PERIOD_COVER = "Words reaching before they slip."
for _cover in (OFF_COVER, ON_COVER, SOFT_COVER):
    assert ai_service._cover_text_issues(_cover) == [], _cover
assert ai_service._cover_text_issues(RACING_COVER)
assert ai_service._cover_text_issues(PERIOD_COVER)

HOOK = "I talk it out loud instead of typing and the feeling gets named."
SCRIPT = (
    "I speak the feeling out loud for a minute instead of typing "
    "it. The tightness in my chest loosens."
)


def _stub_cover(monkeypatch, cover_replies):
    calls = []
    queue = list(cover_replies)

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        if kwargs.get("context") == "Picked angle ground check":
            return _ground_verdicts(kwargs["prompt"])
        reply = queue.pop(0) if len(queue) > 1 else queue[0]
        return {"cover_text": reply}

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    return calls


class TestCoverSuggestionSeat:
    def test_a_racing_cover_is_rewritten_softer(self, monkeypatch):
        calls = _stub_cover(monkeypatch, [RACING_COVER, SOFT_COVER])
        out = _run(ai_service.generate_cover_text(
            PROFILE, PICKED, HOOK, SCRIPT, rival_angles=[RIVAL]))
        assert out == SOFT_COVER
        cover_calls = [
            c for c in calls if c.get("context") == "Cover text"]
        assert len(cover_calls) == 2
        assert "hard race word 'racing'" in cover_calls[1]["prompt"]

    def test_a_cover_ending_in_a_period_is_corrected(self, monkeypatch):
        calls = _stub_cover(monkeypatch, [PERIOD_COVER, SOFT_COVER])
        out = _run(ai_service.generate_cover_text(
            PROFILE, PICKED, HOOK, SCRIPT, rival_angles=[RIVAL]))
        assert out == SOFT_COVER
        cover_calls = [
            c for c in calls if c.get("context") == "Cover text"]
        assert len(cover_calls) == 2
        assert "punctuation" in cover_calls[1]["prompt"]

    def test_a_cover_on_a_rival_ground_is_rewritten_on_the_picked_ground(
            self, monkeypatch):
        calls = _stub_cover(monkeypatch, [OFF_COVER, ON_COVER])
        out = _run(ai_service.generate_cover_text(
            PROFILE, PICKED, HOOK, SCRIPT, rival_angles=[RIVAL]))
        assert out == ON_COVER
        cover_calls = [
            c for c in calls if c.get("context") == "Cover text"]
        assert len(cover_calls) == 2
        assert "did not pick" in cover_calls[1]["prompt"]

    def test_a_clean_cover_stands_on_the_first_write(self, monkeypatch):
        calls = _stub_cover(monkeypatch, [ON_COVER])
        out = _run(ai_service.generate_cover_text(
            PROFILE, PICKED, HOOK, SCRIPT, rival_angles=[RIVAL]))
        assert out == ON_COVER
        assert len([
            c for c in calls if c.get("context") == "Cover text"]) == 1

    def test_no_rivals_the_cover_path_is_unchanged(self, monkeypatch):
        calls = _stub_cover(monkeypatch, [OFF_COVER])
        out = _run(ai_service.generate_cover_text(
            PROFILE, PICKED, HOOK, SCRIPT))
        # No rival ground handed over: the judge never speaks
        # and the cover stands on the first write, exactly as
        # before this round.
        assert out == OFF_COVER
        assert not [
            c for c in calls
            if c.get("context") == "Picked angle ground check"]


# ------------------------------------------------------- the post kit


CAPTION = "That unnamed feeling fading fast, do you chase it too?"
assert 50 <= len(CAPTION) <= 80 and CAPTION.endswith("?")
TAGS = [
    "#alexithymia", "#emotions", "#journaling",
    "#mentalhealth", "#selfawareness", "#voicenotes",
]


def _stub_kit(monkeypatch, cover_replies):
    calls = []
    queue = list(cover_replies)

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        if kwargs.get("context") == "Picked angle ground check":
            return _ground_verdicts(kwargs["prompt"])
        cover = queue.pop(0) if len(queue) > 1 else queue[0]
        return {"caption": CAPTION, "hashtags": TAGS, "cover_text": cover}

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    monkeypatch.setattr(
        hashtag_volume, "lookup_hashtag_counts",
        AsyncMock(return_value={}))
    return calls


KIT_PROJECT = {
    "hook_line": HOOK, "script": SCRIPT, "cta": "Speak one entry tonight.",
    "objective": "address_user_problem",
    "audience": "people who lose the word for what they feel",
    "demo_brief": "Show the entry being spoken, then named.",
}


class TestPostKitCoverSeats:
    def test_an_approved_cover_ending_in_a_period_stands_down(
            self, monkeypatch):
        _stub_kit(monkeypatch, [ON_COVER])
        project = {**KIT_PROJECT, "cover_text": PERIOD_COVER}
        kit = _run(ai_service.generate_post_kit(project, PROFILE))
        # The bypass is closed: the period cover does not ship;
        # the kit's own validated draft stands in its place.
        assert kit["cover_text"] == ON_COVER

    def test_an_approved_racing_cover_stands_down(self, monkeypatch):
        _stub_kit(monkeypatch, [ON_COVER])
        project = {**KIT_PROJECT, "cover_text": RACING_COVER}
        kit = _run(ai_service.generate_post_kit(project, PROFILE))
        assert kit["cover_text"] == ON_COVER

    def test_a_clean_approved_cover_still_ships_verbatim(
            self, monkeypatch):
        _stub_kit(monkeypatch, ["A different unseen draft"])
        project = {**KIT_PROJECT, "cover_text": ON_COVER}
        kit = _run(ai_service.generate_post_kit(project, PROFILE))
        assert kit["cover_text"] == ON_COVER

    def test_a_racing_model_draft_is_corrected_inside_the_kit(
            self, monkeypatch):
        calls = _stub_kit(monkeypatch, [RACING_COVER, SOFT_COVER])
        kit = _run(ai_service.generate_post_kit(
            dict(KIT_PROJECT), PROFILE))
        assert kit["cover_text"] == SOFT_COVER
        kit_calls = [c for c in calls if c.get("context") == "Post kit"]
        assert len(kit_calls) == 2
        assert "hard race word 'racing'" in kit_calls[1]["prompt"]

    def test_a_model_draft_on_a_rival_ground_is_corrected(
            self, monkeypatch):
        calls = _stub_kit(monkeypatch, [OFF_COVER, ON_COVER])
        kit = _run(ai_service.generate_post_kit(
            dict(KIT_PROJECT), PROFILE,
            picked_angle=PICKED, rival_angles=[RIVAL]))
        assert kit["cover_text"] == ON_COVER
        kit_calls = [c for c in calls if c.get("context") == "Post kit"]
        assert len(kit_calls) == 2
        assert "did not pick" in kit_calls[1]["prompt"]


# ------------------------------------------------------ the plan gate


ON_HOOK = "I talk it out loud instead of typing and the feeling gets named."
OFF_HOOK = "My words blank out and the dread creeps in before I can speak."
ON_SCRIPT = (
    "I speak the feeling out loud for a minute instead of typing "
    "it. The tightness in my chest loosens. I still wonder what "
    "name fits."
)
OFF_SCRIPT = (
    "My words blank out again and the dread sits there unnamed. "
    "The tightness in my chest loosens. I still wonder what name "
    "fits."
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


class TestPlanPickedAngleGate:
    def _stub(self, monkeypatch, correction):
        calls = []

        async def fake_chat(**kwargs):
            calls.append(kwargs)
            if kwargs.get("context") == "Picked angle ground check":
                return _ground_verdicts(kwargs["prompt"])
            return correction

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
        return calls

    def _enforce(self, result, hook, script):
        return _run(ai_service._enforce_plan_picked_angle(
            result, hook, script,
            system_message="sys", prompt="prompt",
            hook_budget=200, middle_budget=1000,
            allows_question=False, script_band=None,
            picked=PICKED, rivals=[RIVAL],
        ))

    def test_lines_on_a_rival_ground_are_rewritten_before_they_stand(
            self, monkeypatch):
        calls = self._stub(monkeypatch, _plan(ON_HOOK, ON_SCRIPT))
        result, hook, script = self._enforce(
            _plan(OFF_HOOK, OFF_SCRIPT), OFF_HOOK, OFF_SCRIPT)
        assert hook == ON_HOOK
        assert script == ON_SCRIPT
        assert result["hook_line"] == ON_HOOK
        corrections = [
            c for c in calls
            if c.get("context") == "Creative plan picked-angle correction"]
        assert len(corrections) == 1
        assert "did not pick" in corrections[0]["prompt"]

    def test_lines_that_never_land_on_the_picked_ground_fail_loudly(
            self, monkeypatch):
        self._stub(monkeypatch, _plan(OFF_HOOK, OFF_SCRIPT))
        with pytest.raises(RuntimeError, match="angle you picked"):
            self._enforce(
                _plan(OFF_HOOK, OFF_SCRIPT), OFF_HOOK, OFF_SCRIPT)

    def test_lines_on_the_picked_ground_stand_untouched(
            self, monkeypatch):
        calls = self._stub(monkeypatch, _plan(ON_HOOK, ON_SCRIPT))
        result, hook, script = self._enforce(
            _plan(ON_HOOK, ON_SCRIPT), ON_HOOK, ON_SCRIPT)
        assert (hook, script) == (ON_HOOK, ON_SCRIPT)
        assert not [
            c for c in calls
            if c.get("context") == "Creative plan picked-angle correction"]

    def test_no_rivals_stands_the_gate_down(self, monkeypatch):
        calls = self._stub(monkeypatch, _plan(ON_HOOK, ON_SCRIPT))
        result, hook, script = _run(ai_service._enforce_plan_picked_angle(
            _plan(OFF_HOOK, OFF_SCRIPT), OFF_HOOK, OFF_SCRIPT,
            system_message="sys", prompt="prompt",
            hook_budget=200, middle_budget=1000,
            allows_question=False, script_band=None,
            picked=PICKED, rivals=[],
        ))
        assert (hook, script) == (OFF_HOOK, OFF_SCRIPT)
        assert calls == []

    def test_a_silent_judge_leaves_the_plan_standing(self, monkeypatch):
        async def fake_chat(**kwargs):
            raise RuntimeError("provider down")

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
        result, hook, script = self._enforce(
            _plan(OFF_HOOK, OFF_SCRIPT), OFF_HOOK, OFF_SCRIPT)
        assert (hook, script) == (OFF_HOOK, OFF_SCRIPT)


# ------------------------------------------- the plan's drafted cover


class TestPlanDraftedCoverGround:
    def _stub_plan(self, monkeypatch, cover):
        async def fake_chat(**kwargs):
            if kwargs.get("context") == "Picked angle ground check":
                return _ground_verdicts(kwargs["prompt"])
            return {
                "hook_line": "Naming what I felt never worked.",
                "script": (
                    "One sentence each night helped me understand "
                    "the pattern. I stopped guessing what the day "
                    "had done to me, and the tight feeling in my "
                    "chest eased."),
                "cover_text": cover,
                "beat_timeline": [
                    {"start": 0, "end": 3, "label": "hook", "text": "t"}],
                "visual_direction": "v", "demo_brief": "d",
                "voice_direction": "vd", "sound_direction": "sd",
                "claims_used": [],
            }

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat)

    def test_a_cover_on_a_rival_ground_stores_no_cover(self, monkeypatch):
        self._stub_plan(monkeypatch, OFF_COVER)
        result = _run(ai_service.generate_creative_plan(
            profile={"brand_name": "Journal"},
            template={"name": "T", "hook_seconds": 3},
            angle=PICKED, duration_seconds=15,
            rival_angles=[RIVAL],
        ))
        assert result["cover_text"] == ""

    def test_a_cover_on_the_picked_ground_is_stored(self, monkeypatch):
        self._stub_plan(monkeypatch, ON_COVER)
        result = _run(ai_service.generate_creative_plan(
            profile={"brand_name": "Journal"},
            template={"name": "T", "hook_seconds": 3},
            angle=PICKED, duration_seconds=15,
            rival_angles=[RIVAL],
        ))
        assert result["cover_text"] == ON_COVER


# --------------------------------------------------- the rewrite seat


class TestRewriteSeat:
    def _stub(self, monkeypatch, replies):
        calls = []
        queue = list(replies)

        async def fake_chat(**kwargs):
            calls.append(kwargs)
            if kwargs.get("context") == "Picked angle ground check":
                return _ground_verdicts(kwargs["prompt"])
            line = queue.pop(0) if len(queue) > 1 else queue[0]
            return {"hook_line": line}

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
        return calls

    def test_a_suggestion_on_a_rival_ground_is_corrected(
            self, monkeypatch):
        calls = self._stub(monkeypatch, [
            "My words blank out and the dread creeps in nightly.",
            "I talk it out loud instead of typing it tonight.",
        ])
        line = _run(ai_service.rewrite_hook_line(
            PROFILE, PICKED,
            "I lose the feeling before I can name it.",
            rival_angles=[RIVAL]))
        assert line == "I talk it out loud instead of typing it tonight."
        rewrites = [c for c in calls if c.get("context") == "Hook rewrite"]
        assert len(rewrites) == 2
        assert "did not pick" in rewrites[1]["prompt"]

    def test_a_chasing_suggestion_is_softened_inside_the_first_attempt(
            self, monkeypatch):
        # Dec 22 2026: the suggestion's only fault is the
        # chase word, so the softening is applied in place —
        # one rewrite call, the catching line handed back,
        # and the ground check reads the softened line.
        calls = self._stub(monkeypatch, [
            "I'm chasing the word before it slips away.",
        ])
        line = _run(ai_service.rewrite_hook_line(
            PROFILE, PICKED,
            "I lose the feeling before I can name it.",
            max_chars=60, rival_angles=[RIVAL]))
        assert line == "I'm catching the word before it slips away."
        rewrites = [c for c in calls if c.get("context") == "Hook rewrite"]
        assert len(rewrites) == 1


# ------------------------------------------------------ the strategy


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


class TestPlanLessStrategy:
    MIDDLE = (
        "I speak the feeling out loud for a minute instead of "
        "typing it. The tightness loosens as the words land.")

    def _run_strategy(self, monkeypatch, reply):
        async def fake_chat(**kwargs):
            if kwargs.get("context") == "Picked angle ground check":
                return _ground_verdicts(kwargs["prompt"])
            return reply

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
        return _run(ai_service.generate_video_strategy(
            profile={"brand_name": "Test"},
            template={"name": "T", "hook_seconds": 3},
            angle=PICKED, rival_angles=[RIVAL],
            hook_seconds=3, total_duration=20,
            opening_tools=None))

    def test_a_strategy_on_a_rival_ground_is_refused(self, monkeypatch):
        with pytest.raises(RuntimeError, match="did not pick"):
            self._run_strategy(monkeypatch, _strategy_reply(
                "My words blank out before I can name them.",
                self.MIDDLE))

    def test_a_strategy_on_the_picked_ground_stands(self, monkeypatch):
        result = self._run_strategy(monkeypatch, _strategy_reply(
            "I talk it out loud instead of typing it.", self.MIDDLE))
        assert result["hook_line"] == (
            "I talk it out loud instead of typing it.")
