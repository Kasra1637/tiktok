"""Angle titles must read grammatically clean in one pass (Kasra's
order, Dec 3 2026).

Kasra's screenshot of a live angle set offered four titles: "Buzzing
morning talk before typing" (grammar stands, but the purpose —
speaking instead of typing — never shows), "A name for a loud
morning" (clean), "Naming a meeting feeling by body" (a dropped
article) and "Seeing my week in calm summary" (a dropped article).
The deterministic gates in angle_policy hold the label's place,
time-grounding and case; grammar and one-read clarity are judgment,
so a title judge now stands at the same seat, in the coverage
judge's shape:

- one judge call per settled set, all four titles judged together
  for grammar (spelling, dropped articles, broken phrases, wrong
  agreement) and one-read clarity (a stranger gets the moment, the
  feeling and the purpose in one read, in plain words);
- a convicted title is rewritten by the judge's own minimal
  rewrite, and the rewrite re-enters the full deterministic label
  gates before it can stand; the set is re-judged after each round;
- three rounds bound the loop, and a title still convicted after
  them fails the generation loudly — no broken title is shown;
- a judge that cannot speak leaves the set exactly as the
  deterministic gates left it, the advisory stages' standing
  contract;
- a title the judge passes is never touched, and no field but a
  convicted angle's label ever changes.
"""
import asyncio
import re
import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))


def _run(coro):
    return asyncio.run(coro)


# Kasra's witnessed set (Dec 3 2026), on bodies distinct in moment
# and argument so the diversity judges stay silent: the cases under
# test are the titles alone.
KASRA_SET = [
    {"kind": "daily_life_use_case", "label": "Buzzing morning talk before typing",
     "target_audience": "Adults who go blank when they try to write",
     "user_problem": "Waking with a buzzing head and no words for it yet",
     "hook_promise": "Speak the feeling before typing a word",
     "app_feature": "Voice entries", "desired_emotion": "Relief",
     "viewer_outcome": "Naming the feeling out loud", "claims_to_respect": []},
    {"kind": "problem_solution", "label": "A name for a loud morning",
     "target_audience": "Adults who go blank when they try to write",
     "user_problem": "A loud start leaves the whole day unlabelled",
     "hook_promise": "Name it in one spoken line",
     "app_feature": "Voice entries", "desired_emotion": "Relief",
     "viewer_outcome": "Naming the feeling out loud", "claims_to_respect": []},
    {"kind": "objection_handling", "label": "Naming a meeting feeling by body",
     "target_audience": "Adults who go blank when they try to write",
     "user_problem": "Meetings end and the feeling stays unnamed in the chest",
     "hook_promise": "Say where the feeling sits",
     "app_feature": "Voice entries", "desired_emotion": "Relief",
     "viewer_outcome": "Naming the feeling out loud", "claims_to_respect": []},
    {"kind": "common_mistake", "label": "Seeing my week in calm summary",
     "target_audience": "Adults who go blank when they try to write",
     "user_problem": "By Friday the week's feelings blur into one another",
     "hook_promise": "Hear the week read back as one summary",
     "app_feature": "Voice entries", "desired_emotion": "Relief",
     "viewer_outcome": "Naming the feeling out loud", "claims_to_respect": []},
]

PROFILE = {"brand_name": "Vocolens"}


def _judge_reply(prompt, queues):
    """An 'Angle title check' reply aligned to the prompt's titles.

    `queues` maps a title's exact text to the verdicts it earns, in
    the order the judge is asked about it — a title judged twice
    (its rewrite refused, judged again) can earn a different
    verdict the second time. A title the map does not name, or
    whose queue is spent, judges clean.
    """
    verdicts = []
    for match in re.finditer(r'(?m)^\d+\. Title: "(.*)"$', prompt):
        queue = queues.get(match.group(1)) or []
        clean, reason, rewrite = queue.pop(0) if queue else (True, "", "")
        verdicts.append({"clean": clean, "reason": reason, "rewrite": rewrite})
    return {"verdicts": verdicts}


def _fake(monkeypatch, *, verdict_queues=None, judge_error=None):
    """A context-dispatching _chat_json fake for the angle seat.

    The generation call returns Kasra's set; the title check is
    answered from the verdict queues. Returns the contexts in
    order, so a test counts the generation calls and the judgment
    calls separately.
    """
    import ai_service
    calls = []

    async def fake_chat_json(system_message, prompt, context, **kwargs):
        calls.append(context)
        if context == "Angle title check":
            if judge_error is not None:
                raise judge_error
            return _judge_reply(prompt, verdict_queues or {})
        return [dict(angle) for angle in KASRA_SET]

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
    return calls


def _labels(result):
    return [angle["label"] for angle in result]


class TestTitleJudgePass:
    def test_the_dropped_articles_are_rewritten_and_stand(self, monkeypatch):
        import ai_service
        calls = _fake(monkeypatch, verdict_queues={
            "Naming a meeting feeling by body": [
                (False, "the phrase drops the article it needs",
                 "Naming a meeting feeling in my body")],
            "Seeing my week in calm summary": [
                (False, "the phrase drops the article it needs",
                 "Seeing my week in a calm summary")],
        })
        result = _run(ai_service.generate_content_angles(dict(PROFILE)))
        assert _labels(result) == [
            "Buzzing morning talk before typing",
            "A name for a loud morning",
            "Naming a meeting feeling in my body",
            "Seeing my week in a calm summary",
        ]
        # One generation call; the judgment, then one re-judgment
        # confirming the rewrites stand.
        assert calls == ["Content angles", "Angle title check", "Angle title check"]
        # Only the convicted angles' labels changed — every other
        # field of every angle stands as generated.
        for original, settled in zip(KASRA_SET, result):
            for field, value in original.items():
                if field != "label":
                    assert settled[field] == value

    def test_the_hidden_purpose_is_rewritten_for_clarity(self, monkeypatch):
        import ai_service
        calls = _fake(monkeypatch, verdict_queues={
            "Buzzing morning talk before typing": [
                (False, "the purpose — speaking instead of typing — never shows",
                 "Saying the feeling before typing it")],
        })
        result = _run(ai_service.generate_content_angles(dict(PROFILE)))
        assert _labels(result)[0] == "Saying the feeling before typing it"
        assert _labels(result)[1:] == [
            "A name for a loud morning",
            "Naming a meeting feeling by body",
            "Seeing my week in calm summary",
        ]
        assert calls == ["Content angles", "Angle title check", "Angle title check"]

    def test_a_place_smuggling_rewrite_is_convicted_and_rewritten_again(
            self, monkeypatch):
        import ai_service
        calls = _fake(monkeypatch, verdict_queues={
            "Naming a meeting feeling by body": [
                (False, "the phrase drops the article it needs",
                 "Naming a meeting feeling in my body at the park"),
                (False, "the phrase drops the article it needs",
                 "Naming a meeting feeling in my body")],
        })
        result = _run(ai_service.generate_content_angles(dict(PROFILE)))
        # The first rewrite named a place, so the deterministic
        # gates refused it whole; the judge's second rewrite stands.
        assert _labels(result)[2] == "Naming a meeting feeling in my body"
        assert calls == [
            "Content angles",
            "Angle title check", "Angle title check", "Angle title check"]

    def test_a_title_that_never_cleans_up_fails_loudly(self, monkeypatch):
        import ai_service
        calls = _fake(monkeypatch, verdict_queues={
            "Naming a meeting feeling by body": [
                (False, "the phrase drops the article it needs",
                 "Naming a meeting feeling in my body at the park"),
            ] * 4,
        })
        with pytest.raises(RuntimeError, match="grammar and clarity"):
            _run(ai_service.generate_content_angles(dict(PROFILE)))
        # The initial judgment plus one re-judgment per round —
        # three rounds bound the loop, then the generation raises.
        assert calls == ["Content angles"] + ["Angle title check"] * 4

    def test_a_silent_judge_leaves_the_set_untouched(self, monkeypatch):
        import ai_service
        calls = _fake(monkeypatch, judge_error=RuntimeError("provider down"))
        result = _run(ai_service.generate_content_angles(dict(PROFILE)))
        assert _labels(result) == [angle["label"] for angle in KASRA_SET]
        assert calls == ["Content angles", "Angle title check"]

    def test_a_clean_set_costs_exactly_one_judge_call(self, monkeypatch):
        import ai_service
        calls = _fake(monkeypatch)
        result = _run(ai_service.generate_content_angles(dict(PROFILE)))
        assert _labels(result) == [angle["label"] for angle in KASRA_SET]
        assert calls == ["Content angles", "Angle title check"]
        # Nothing but the standing normalization touched the set.
        for original, settled in zip(KASRA_SET, result):
            assert settled == original

    def test_the_prompt_carries_the_one_pass_rule(self, monkeypatch):
        import ai_service
        captured = {}

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            if context == "Content angles":
                captured["prompt"] = prompt
            if context == "Angle title check":
                return _judge_reply(prompt, {})
            return [dict(KASRA_SET[0])]

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        _run(ai_service.generate_content_angles(dict(PROFILE), max_angles=1))
        assert "read clearly in ONE pass" in captured["prompt"]
        assert "Naming a meeting feeling by body" in captured["prompt"]


class TestTitleJudgeContract:
    def _judge_fake(self, monkeypatch, reply=None, error=None):
        import ai_service
        calls = []

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            calls.append(context)
            if error is not None:
                raise error
            return reply

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        return calls

    def test_a_clean_set_judges_aligned_and_empty(self, monkeypatch):
        import ai_service
        self._judge_fake(monkeypatch, reply={"verdicts": [
            {"clean": True, "reason": "", "rewrite": ""} for _ in KASRA_SET]})
        verdicts = _run(ai_service._judge_angle_titles(KASRA_SET))
        assert verdicts == [(True, "", "")] * len(KASRA_SET)

    def test_a_provider_error_judges_nothing(self, monkeypatch):
        import ai_service
        self._judge_fake(monkeypatch, error=RuntimeError("provider down"))
        assert _run(ai_service._judge_angle_titles(KASRA_SET)) is None

    def test_a_short_verdict_set_judges_nothing(self, monkeypatch):
        import ai_service
        self._judge_fake(monkeypatch, reply={"verdicts": [
            {"clean": True, "reason": "", "rewrite": ""}]})
        assert _run(ai_service._judge_angle_titles(KASRA_SET)) is None

    def test_a_malformed_verdict_judges_nothing(self, monkeypatch):
        import ai_service
        self._judge_fake(monkeypatch, reply={"verdicts": [
            {"clean": "yes", "reason": "", "rewrite": ""}
            for _ in KASRA_SET]})
        assert _run(ai_service._judge_angle_titles(KASRA_SET)) is None


class TestRewriteRegating:
    def test_the_place_rewrite_is_convicted_by_the_label_gates(self):
        import ai_service
        hits = ai_service._title_label_gate_hits(
            "Naming a meeting feeling in my body at the park")
        assert hits and any("place" in hit for hit in hits)

    def test_the_stacked_time_rewrite_is_convicted_by_the_label_gates(self):
        import ai_service
        hits = ai_service._title_label_gate_hits("A name for today tonight")
        assert hits and any("time" in hit for hit in hits)

    def test_kasras_settled_rewrites_pass_the_label_gates(self):
        import ai_service
        for label in ("Naming a meeting feeling in my body",
                      "Seeing my week in a calm summary",
                      "Saying the feeling before typing it",
                      "Seeing my whole week clearly"):
            assert ai_service._title_label_gate_hits(label) == []

    def test_a_rewrite_stands_with_the_parse_seats_treatment(self):
        import ai_service
        # Title Case from the judge is sentence-cased mechanically,
        # exactly as a parsed label is at the normalization seat.
        assert ai_service._standing_title_label(
            "Naming A Meeting Feeling In My Body") == \
            "Naming a meeting feeling in my body"
