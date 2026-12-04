"""Angle titles must land grammatically clean (Kasra's order, Dec 2 2026).

Kasra's screenshot of the Audience Angle step offered "A Name For Today
Tonight" — two time groundings (today + tonight) stacked in one short
title, so the title reads as two half-titles glued together. His ruling:
generation must sound grammatically and spelling correct, always.

These pin the enforcement at the angle-generation seat:
- the deterministic conviction in angle_policy (stacked time groundings:
  two or more time words in one title);
- the clean titles from that same screenshot passing untouched;
- a convicted title rewritten inside the same generation through the
  seat's one bounded correction, and a persistent conviction failing
  loudly instead of shipping.
"""
import asyncio
import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))


def _run(coro):
    return asyncio.run(coro)


BASE = {
    "kind": "problem_solution", "label": "Too many lists",
    "target_audience": "Busy professionals", "user_problem": "Nothing gets finished",
    "hook_promise": "Finish one thing", "app_feature": "Task timer",
    "desired_emotion": "Relief", "claims_to_respect": [],
}


def _angle(label, problem, hook, kind="problem_solution"):
    return {**BASE, "kind": kind, "label": label,
            "user_problem": problem, "hook_promise": hook}


# Four angles distinct in moment and argument (so the diversity judges
# stay silent) whose titles carry the cases under test.
def _set_with_labels(labels):
    bodies = [
        ("Paper rota disappears before the shift swap", "Where is the rota?"),
        ("Timer setup eats the first work block", "Start before tea cools"),
        ("The late start loses the morning focus time", "One task before the day fills"),
        ("The grocery note is forgotten again", "Remember the list before the till"),
    ]
    kinds = ["problem_solution", "objection_handling", "daily_life_use_case", "common_mistake"]
    return [_angle(label, problem, hook, kind)
            for label, (problem, hook), kind in zip(labels, bodies, kinds)]


class TestStackedTimeGroundingTitles:
    def test_the_witnessed_title_is_convicted(self):
        import angle_policy
        hits = angle_policy.stacked_time_grounding_titles(
            [{"label": "A Name For Today Tonight"}])
        assert len(hits) == 1
        index, label, words = hits[0]
        assert index == 1
        assert label == "A Name For Today Tonight"
        assert words == ["today", "tonight"]

    def test_stacked_weekday_and_daypart_is_convicted(self):
        import angle_policy
        hits = angle_policy.stacked_time_grounding_titles([{"label": "Monday Tonight"}])
        assert len(hits) == 1
        assert hits[0][2] == ["monday", "tonight"]

    def test_the_clean_titles_from_the_same_screenshot_pass(self):
        import angle_policy
        angles = [{"label": label} for label in (
            "Sixty Seconds Before Sunrise Walk",   # one grounding: sunrise
            "My Correction Teaches Tomorrow Labels",  # one grounding: tomorrow
            "Where Tension Lands Mid Walk",        # no grounding
        )]
        assert angle_policy.stacked_time_grounding_titles(angles) == []

    def test_one_grounding_and_no_grounding_pass(self):
        import angle_policy
        assert angle_policy.stacked_time_grounding_titles(
            [{"label": "A Name For Tonight"}, {"label": "Too Many Lists"}]) == []

    def test_matching_is_case_insensitive(self):
        import angle_policy
        hits = angle_policy.stacked_time_grounding_titles(
            [{"label": "a name for today tonight"}])
        assert len(hits) == 1

    def test_compound_time_words_count_once(self):
        # "Tonight" contains "night" as a substring but is ONE grounding;
        # "Midnight" likewise. Token matching, never substring matching.
        import angle_policy
        assert angle_policy.stacked_time_grounding_titles(
            [{"label": "The Midnight Hour"}, {"label": "Tonight We Start"}]) == []


class TestAngleTitleEnforcement:
    def _sequence(self, monkeypatch, replies):
        import ai_service
        calls = []
        generations = []

        async def fake_chat_json(**kwargs):
            calls.append(kwargs["prompt"])
            if kwargs["context"] == "Angle title check":
                # The title judgment (Dec 3 2026) is not a generation
                # reply: it judges the settled set clean and consumes
                # none of the scripted replies.
                return {"verdicts": [
                    {"clean": True, "reason": "", "rewrite": ""}
                    for _ in range(kwargs["prompt"].count('. Title: "'))]}
            generations.append(kwargs["prompt"])
            return replies[len(generations) - 1]

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        return calls

    def test_a_convicted_title_is_rewritten_inside_the_generation(self, monkeypatch):
        import ai_service
        bad = _set_with_labels([
            "A Name For Today Tonight", "Rota Vanishes At Swap",
            "Timer Setup Eats Focus", "The Forgotten Grocery Note"])
        good = _set_with_labels([
            "A Name For Tonight", "Rota Vanishes At Swap",
            "Timer Setup Eats Focus", "The Forgotten Grocery Note"])
        calls = self._sequence(monkeypatch, [bad, good])
        result = _run(ai_service.generate_content_angles({"brand_name": "Taskly"}))
        # Generation, the correction, and the settled set's title
        # judgment (Dec 3 2026).
        assert len(calls) == 3
        assert "TITLE CORRECTION" in calls[1]
        # Labels are sentence-case normalized at the parse seat (Kasra's
        # order, Dec 2 2026), so the correction names the convicted title
        # in its standing case; the conviction itself is case-insensitive.
        assert "A name for today tonight" in calls[1]
        assert [a["label"] for a in result] == [
            "A name for tonight", "Rota vanishes at swap",
            "Timer setup eats focus", "The forgotten grocery note"]

    def test_a_persistent_conviction_fails_loudly(self, monkeypatch):
        import ai_service
        bad = _set_with_labels([
            "A Name For Today Tonight", "Rota Vanishes At Swap",
            "Timer Setup Eats Focus", "The Forgotten Grocery Note"])
        calls = self._sequence(monkeypatch, [bad, bad])
        with pytest.raises(RuntimeError, match="clean titles"):
            _run(ai_service.generate_content_angles({"brand_name": "Taskly"}))
        assert len(calls) == 2

    def test_clean_titles_pass_untouched_with_one_judgment(self, monkeypatch):
        import ai_service
        clean = _set_with_labels([
            "Sixty Seconds Before Sunrise Walk", "My Correction Teaches Tomorrow Labels",
            "Where Tension Lands Mid Walk", "A Name For Tonight"])
        calls = self._sequence(monkeypatch, [clean])
        result = _run(ai_service.generate_content_angles({"brand_name": "Taskly"}))
        # The generation and its one title judgment (Dec 3 2026) —
        # the old name's "one call" predates the judgment.
        assert len(calls) == 2
        # Untouched in words, count and order — the only change is the
        # standing case: labels return sentence-cased (Kasra's order,
        # Dec 2 2026), never Title Case.
        assert [a["label"] for a in result] == [
            "Sixty seconds before sunrise walk", "My correction teaches tomorrow labels",
            "Where tension lands mid walk", "A name for tonight"]

    def test_the_prompt_carries_the_one_time_grounding_rule(self, monkeypatch):
        import ai_service
        captured = {}

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            # Only the generation call's prompt is captured: the
            # title judgment (Dec 3 2026) runs after it on the same
            # fake and must not overwrite the capture.
            if context == "Content angles":
                captured["prompt"] = prompt
            return [dict(BASE)]

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        _run(ai_service.generate_content_angles({"brand_name": "Taskly"}, max_angles=1))
        assert "at most ONE time grounding" in captured["prompt"]


class TestSentenceCaseTitles:
    """Angle titles are sentence case (Kasra's order, Dec 2 2026).

    Kasra's screenshot offered "Voice Entry When Typing Fails", "A Name
    From My Own Words", "Where The Feeling Lives" and "Correcting A
    Label That Misses" — Title Case, every word capitalized. His ruling:
    only the first letter of the line is capitalized. The model writes
    the case (no transform existed), so the prompt states the rule and
    angle_policy.sentence_case_title normalizes every parsed label at
    the normalization seat — guaranteed, not prompt-only. The word "I"
    keeps its capital anywhere in the line, and an all-caps acronym
    (ADHD) stands as written.
    """

    def test_kasras_witnessed_titles_convert_exactly(self):
        import angle_policy
        cases = {
            "Voice Entry When Typing Fails": "Voice entry when typing fails",
            "A Name From My Own Words": "A name from my own words",
            "Where The Feeling Lives": "Where the feeling lives",
            "Correcting A Label That Misses": "Correcting a label that misses",
        }
        for raw, expected in cases.items():
            assert angle_policy.sentence_case_title(raw) == expected

    def test_the_word_i_keeps_its_capital(self):
        import angle_policy
        assert angle_policy.sentence_case_title(
            "Words I Keep Losing At Night") == "Words I keep losing at night"
        assert angle_policy.sentence_case_title(
            "When I'm Typing Too Fast") == "When I'm typing too fast"

    def test_acronyms_stand_as_written(self):
        import angle_policy
        assert angle_policy.sentence_case_title(
            "Naming ADHD Fog At Night") == "Naming ADHD fog at night"
        assert angle_policy.sentence_case_title(
            "ADHD Mornings Feel Loud") == "ADHD mornings feel loud"

    def test_a_sentence_case_title_stands_unchanged(self):
        import angle_policy
        assert angle_policy.sentence_case_title(
            "Where the feeling lives") == "Where the feeling lives"
        assert angle_policy.sentence_case_title("") == ""

    def test_a_generated_set_comes_back_sentence_cased(self, monkeypatch):
        import ai_service
        calls = []

        async def fake_chat_json(**kwargs):
            calls.append(kwargs["prompt"])
            return _set_with_labels([
                "Voice Entry When Typing Fails", "A Name From My Own Words",
                "Where The Feeling Lives", "Correcting A Label That Misses"])

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        result = _run(ai_service.generate_content_angles({"brand_name": "Vocolens"}))
        # The generation and the title judgment (Dec 3 2026), which
        # this fake answers with the set itself — an unusable
        # verdict reply, so the set stands unjudged and only the
        # standing case normalization has touched it.
        assert len(calls) == 2
        assert [a["label"] for a in result] == [
            "Voice entry when typing fails", "A name from my own words",
            "Where the feeling lives", "Correcting a label that misses"]

    def test_the_prompt_carries_the_sentence_case_rule(self, monkeypatch):
        import ai_service
        captured = {}

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            # Only the generation call's prompt is captured: the
            # title judgment (Dec 3 2026) runs after it on the same
            # fake and must not overwrite the capture.
            if context == "Content angles":
                captured["prompt"] = prompt
            return [dict(BASE)]

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        _run(ai_service.generate_content_angles({"brand_name": "Taskly"}, max_angles=1))
        assert "sentence case" in captured["prompt"]
