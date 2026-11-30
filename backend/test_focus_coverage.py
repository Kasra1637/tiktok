"""
Tests for the Focus coverage rule (Kasra's order, Nov 30 2026):
the same profile-coverage method the hook coverage round
(bf24fb08) applied to HookSnap hook lines now governs the lines
the Focus pick offers — the profile's outcome lines. Focus lines
are written by two seats, the profile's first research
(`analyze_app_profile`) and the outcome refresh
(`generate_outcome_refresh`, behind POST /outcomes/refresh), and
both now write and judge them against the app's coverage in the
app's own language.

The claims under test:
  * The refresh's facts carry the five profile fields the writer
    never read — the recorded voice (tone_voice), the viewers'
    objections in their own words, the ideal customer description,
    the recorded usage moments, and the must-not-show list as a
    negative bound — and the coverage rule is stated in its prompt.
  * A fresh layer is judged against the coverage BEFORE it can
    replace the old set: a line outside coverage — one naming a
    must-not-show item, one phrased in language foreign to the
    profile — is charged by name and rewritten inside the
    refresh's bounded attempts; exhaustion raises, so the endpoint
    fails loudly (502) and the old Focus set stands.
  * The standing form checks keep working exactly as before: the
    refresh still drops fragments and still refuses a layer with
    fewer than three linked statements on the first reply.
  * The first research is the second seat: its outcome rules carry
    the same language feed (in the only form that seat admits —
    the five fields are co-drafted in the same reply), and its
    drafted outcome layer passes the same judgment and correction
    before the profile is returned; exhaustion raises, the
    research flow's own failure shape.
  * A judge that cannot speak leaves the layer as the form checks
    settled it (the advisory stages' standing contract), and a
    profile that records no coverage stands the judgment down.
  * The location and wardrobe refresh paths through the
    direction-options endpoint are untouched: no coverage block in
    their prompts, no outcome judgment call.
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


# A Vocolens-like stored profile: voice journaling, naming
# feelings, speaking instead of typing — a clear coverage an
# outcome line can sit inside or outside of, with all five of the
# fields the outcome writer never read.
PROFILE = {
    "brand_name": "Vocolens",
    "app_category": "Wellness",
    "brand_description": "A voice journal: speak your feelings out loud instead of typing them.",
    "target_audience": "Adults who go blank when they try to write about their day",
    "core_features": ["Voice entries", "Emotion check-ins"],
    "primary_use_cases": ["Naming a feeling out loud at night"],
    "problems_solved": ["Feelings stay blank and unnamed"],
    "differentiation": "Speaking instead of typing, and nothing leaves the phone",
    "tone_voice": "Plain and warm, like talking to a friend at the kitchen table.",
    "viewer_objections": [{
        "objection": "I never know what I actually feel",
        "what_they_do_now": "Scroll until it passes",
        "honest_answer": "Naming it out loud is the first step",
    }],
    "ideal_customer_profile": "Adults who go blank when they try to write about their day",
    "usage_moments": ["Lying awake at night", "Right after a hard conversation"],
    "must_not_show": ["Therapy advice", "Diagnoses"],
    "outcome_statements": [{
        "outcome": "Hearing your own words name the feeling",
        "who_feels_it": "people who go blank at night",
        "from_feature": "Voice entries",
        "how_it_helps": "Talking replaces typing the entry",
    }],
    "desired_outcomes": ["Naming the feeling out loud"],
}


def _statement(outcome, feature, helps="Talking replaces typing the entry"):
    return {
        "outcome": outcome,
        "who_feels_it": "people who go blank at night",
        "from_feature": feature,
        "how_it_helps": helps,
    }


# A fresh layer squarely inside the coverage: every statement
# linked to a real feature, every line standing alone, the words
# the profile's own.
GOOD_LAYER = {
    "outcome_statements": [
        _statement("Naming the feeling out loud before sleep", "Voice entries"),
        _statement("Hearing your own words name the feeling", "Voice entries"),
        _statement("A check-in that takes seconds, not a blank page",
                   "Emotion check-ins", "Speaking counts as checking in"),
    ],
    "desired_outcomes": [
        "Naming the feeling out loud",
        "Words for the blank moments",
    ],
}

# Form-perfect, off-coverage by content: the first statement
# promises a diagnosis — an item the profile's must-not-show list
# names — while passing every form check (stands alone, linked
# verbatim to a real feature). Only the coverage judgment can
# charge it.
THERAPY_LINE = "A diagnosis of the mood patterns behind your week"
THERAPY_LAYER = {
    "outcome_statements": [
        _statement(THERAPY_LINE, "Emotion check-ins",
                   "The patterns are named for you"),
        _statement("Hearing your own words name the feeling", "Voice entries"),
        _statement("A check-in that takes seconds, not a blank page",
                   "Emotion check-ins", "Speaking counts as checking in"),
    ],
    "desired_outcomes": [
        "Naming the feeling out loud",
        "Words for the blank moments",
    ],
}

# Form-perfect, off-coverage by language: the desired outcome is
# corporate jargon the profile's plain, warm voice never uses,
# for a benefit no feature earns.
JARGON_LINE = "Synergistic optimization of your emotional bandwidth"
JARGON_LAYER = {
    "outcome_statements": list(GOOD_LAYER["outcome_statements"]),
    "desired_outcomes": [JARGON_LINE, "Words for the blank moments"],
}


def _judge(verdicts):
    """An 'Outcome coverage check' reply builder, as in
    test_hook_coverage: `verdicts` maps a line's exact text to
    (on_coverage, reason); a line the map does not name judges
    on-coverage. The reply is aligned to the numbered lines in
    the judgment prompt, the way the real judge answers."""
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
    """Script _chat_json by call context, as in test_hook_coverage:
    a dict is returned, an Exception raised, a callable called with
    the call kwargs; unscripted contexts return {}."""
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


def _layer_lines(layer):
    return (
        [s["outcome"] for s in layer["outcome_statements"]]
        + list(layer["desired_outcomes"])
    )


class TestOutcomeRefreshCoverage:
    def test_the_refresh_prompt_carries_the_five_fields(self, monkeypatch):
        calls = _stub_chat_by_context(monkeypatch, {
            "Outcome refresh": GOOD_LAYER,
            "Outcome coverage check": _judge({}),
        })
        out = _run(ai_service.generate_outcome_refresh(PROFILE))
        assert _layer_lines(out) == _layer_lines(GOOD_LAYER)
        prompt = _calls(calls, "Outcome refresh")[0]["prompt"]
        # The five fields the writer never read now ride in its
        # facts: the recorded voice, the audience's doubts in their
        # own words, the person described, the moments, and the
        # must-not-show list.
        assert "kitchen table" in prompt
        assert "I never know what I actually feel" in prompt
        assert "go blank when they try to write" in prompt
        assert "Lying awake at night" in prompt
        assert "Therapy advice" in prompt
        # And the coverage rule is stated to the writer, in the
        # hook round's shape: inside THIS app's coverage, in the
        # app's own words.
        assert "COVERAGE" in prompt and "app's own words" in prompt
        # An on-coverage layer pays exactly one batched judgment
        # and no correction call.
        assert len(_calls(calls, "Outcome coverage check")) == 1
        assert not _calls(calls, "Outcome refresh coverage correction")

    def test_a_must_not_show_line_is_charged_by_name_and_rewritten(self, monkeypatch):
        reason = "the line promises a diagnosis, which the app must not show"
        calls = _stub_chat_by_context(monkeypatch, {
            "Outcome refresh": THERAPY_LAYER,
            "Outcome coverage check": _judge({THERAPY_LINE: (False, reason)}),
            "Outcome refresh coverage correction": GOOD_LAYER,
        })
        out = _run(ai_service.generate_outcome_refresh(PROFILE))
        # The stored layer is the rewritten one: the diagnosis line
        # never reaches the profile the Focus pick reads.
        assert _layer_lines(out) == _layer_lines(GOOD_LAYER)
        assert THERAPY_LINE not in _layer_lines(out)
        corrections = _calls(calls, "Outcome refresh coverage correction")
        assert len(corrections) == 1
        charge = corrections[0]["prompt"]
        # The charge names the miss: the line itself, the judge's
        # reason, and the coverage the rewrite must come from.
        assert THERAPY_LINE in charge
        assert "falls outside the app's coverage" in charge
        assert reason in charge
        assert "Feelings stay blank and unnamed" in charge
        # The judgment's own prompt carries the exclusion list as
        # its negative bound.
        judge_prompt = _calls(calls, "Outcome coverage check")[0]["prompt"]
        assert "MUST NOT SHOW" in judge_prompt
        assert "Therapy advice" in judge_prompt

    def test_a_line_in_language_foreign_to_the_profile_is_charged(self, monkeypatch):
        reason = "corporate jargon the profile's plain voice never uses, for a benefit no feature earns"
        calls = _stub_chat_by_context(monkeypatch, {
            "Outcome refresh": JARGON_LAYER,
            "Outcome coverage check": _judge({JARGON_LINE: (False, reason)}),
            "Outcome refresh coverage correction": GOOD_LAYER,
        })
        out = _run(ai_service.generate_outcome_refresh(PROFILE))
        assert _layer_lines(out) == _layer_lines(GOOD_LAYER)
        assert JARGON_LINE not in _layer_lines(out)
        corrections = _calls(calls, "Outcome refresh coverage correction")
        assert len(corrections) == 1
        assert JARGON_LINE in corrections[0]["prompt"]

    def test_persistent_off_coverage_fails_loudly(self, monkeypatch):
        calls = _stub_chat_by_context(monkeypatch, {
            "Outcome refresh": THERAPY_LAYER,
            "Outcome coverage check": _judge({
                THERAPY_LINE: (False, "the line promises a diagnosis")}),
            "Outcome refresh coverage correction": THERAPY_LAYER,
        })
        with pytest.raises(RuntimeError) as exc:
            _run(ai_service.generate_outcome_refresh(PROFILE))
        assert "coverage" in str(exc.value)
        # The bounded loop spent its three attempts and returned
        # nothing — the raise is what lets the endpoint fail with
        # its 502 and change nothing.
        assert len(_calls(calls, "Outcome refresh coverage correction")) == 3

    def test_a_silent_judge_leaves_the_layer_as_the_form_checks_settled_it(self, monkeypatch):
        # The advisory stages' standing contract, mirrored from the
        # hook round: a judge that cannot speak (here, an unusable
        # reply) never refuses a layer the form checks accepted.
        calls = _stub_chat_by_context(monkeypatch, {
            "Outcome refresh": THERAPY_LAYER,
            "Outcome coverage check": {},
        })
        out = _run(ai_service.generate_outcome_refresh(PROFILE))
        assert _layer_lines(out) == _layer_lines(THERAPY_LAYER)
        assert len(_calls(calls, "Outcome coverage check")) == 1
        assert not _calls(calls, "Outcome refresh coverage correction")

    def test_a_profile_with_no_coverage_stands_the_judgment_down(self, monkeypatch):
        calls = _stub_chat_by_context(monkeypatch, {
            "Outcome refresh": GOOD_LAYER,
        })
        out = _run(ai_service.generate_outcome_refresh({}))
        assert _layer_lines(out) == _layer_lines(GOOD_LAYER)
        # Nothing recorded to be outside of: no judgment call, and
        # the draft prompt carries no coverage block.
        assert not _calls(calls, "Outcome coverage check")
        assert "COVERAGE" not in _calls(calls, "Outcome refresh")[0]["prompt"]


class TestDirectionRefreshUntouched:
    def test_location_and_wardrobe_carry_no_coverage_machinery(self, monkeypatch):
        calls = _stub_chat_by_context(monkeypatch, {
            "Direction options": {
                "options": ["Garden bench", "Kitchen table", "Front porch", "Park path"],
            },
        })
        for field in ("location", "wardrobe"):
            options = _run(ai_service.refresh_direction_options(
                PROFILE, field, [], None,
                location="Garden bench" if field == "wardrobe" else ""))
            assert len(options) == 4
        assert len(_calls(calls, "Direction options")) == 2
        for call in _calls(calls, "Direction options"):
            assert "COVERAGE" not in call["prompt"]
        assert not _calls(calls, "Outcome coverage check")


# The first research's reply: a full drafted profile in the
# research schema's keys, carrying the same off-coverage therapy
# line among its outcomes.
def _research_reply(outcome_statements, desired_outcomes):
    return {
        "brand_name": "Vocolens",
        "brand_description": "A voice journal: speak your feelings out loud instead of typing them.",
        "app_category": "Wellness",
        "niche": "Wellness",
        "platforms": ["Android"],
        "core_features": ["Voice entries", "Emotion check-ins"],
        "primary_use_cases": ["Naming a feeling out loud at night"],
        "problems_solved": ["Feelings stay blank and unnamed"],
        "target_audience": "Adults who go blank when they try to write about their day",
        "ideal_customer_profile": "Adults who go blank when they try to write about their day",
        "icp_segments": ["Blank writers — need words for the day"],
        "desired_outcomes": desired_outcomes,
        "outcome_statements": outcome_statements,
        "differentiation": "Speaking instead of typing, and nothing leaves the phone",
        "known_limitations": "",
        "must_not_show": ["Therapy advice", "Diagnoses"],
        "usage_moments": ["Lying awake at night", "Right after a hard conversation"],
        "proof_moment": "",
        "viewer_objections": [{
            "objection": "I never know what I actually feel",
            "what_they_do_now": "Scroll until it passes",
            "honest_answer": "Naming it out loud is the first step",
        }],
        "tone_voice": "Plain and warm, like talking to a friend at the kitchen table.",
    }


class TestFirstResearchCoverage:
    def test_research_judges_and_repairs_its_outcome_layer(self, monkeypatch):
        reason = "the line promises a diagnosis, which the app must not show"
        calls = _stub_chat_by_context(monkeypatch, {
            "App profile": _research_reply(
                THERAPY_LAYER["outcome_statements"],
                THERAPY_LAYER["desired_outcomes"]),
            "Outcome coverage check": _judge({THERAPY_LINE: (False, reason)}),
            "App profile outcome correction": GOOD_LAYER,
        })
        result = _run(ai_service.analyze_app_profile({"website": "text"}))
        # The returned profile carries the repaired layer, not the
        # drafted one: the diagnosis line is nowhere in it.
        kept = [s["outcome"] for s in result["outcome_statements"]]
        assert kept == [s["outcome"] for s in GOOD_LAYER["outcome_statements"]]
        assert result["desired_outcomes"] == GOOD_LAYER["desired_outcomes"]
        assert THERAPY_LINE not in kept
        # The research prompt itself carries the language feed: the
        # outcomes are written against the voice, objections,
        # person and moments the same reply records.
        research_prompt = _calls(calls, "App profile")[0]["prompt"]
        assert "tone_voice you record" in research_prompt
        assert "must_not_show" in research_prompt
        corrections = _calls(calls, "App profile outcome correction")
        assert len(corrections) == 1
        assert THERAPY_LINE in corrections[0]["prompt"]
        assert reason in corrections[0]["prompt"]

    def test_research_exhaustion_raises(self, monkeypatch):
        calls = _stub_chat_by_context(monkeypatch, {
            "App profile": _research_reply(
                THERAPY_LAYER["outcome_statements"],
                THERAPY_LAYER["desired_outcomes"]),
            "Outcome coverage check": _judge({
                THERAPY_LINE: (False, "the line promises a diagnosis")}),
            "App profile outcome correction": THERAPY_LAYER,
        })
        with pytest.raises(RuntimeError) as exc:
            _run(ai_service.analyze_app_profile({"website": "text"}))
        assert "coverage" in str(exc.value)
        assert len(_calls(calls, "App profile outcome correction")) == 3

    def test_research_with_no_outcome_lines_never_calls_the_judge(self, monkeypatch):
        calls = _stub_chat_by_context(monkeypatch, {
            "App profile": _research_reply([], []),
        })
        result = _run(ai_service.analyze_app_profile({"website": "text"}))
        assert result["brand_name"] == "Vocolens"
        assert not _calls(calls, "Outcome coverage check")
        assert not _calls(calls, "App profile outcome correction")


# Kasra's paragraph-length example (Nov 30 2026): a generated
# moment must never run this long — one breath, at most 60
# characters, at the research seat as at the refresh's.
RESEARCH_LONG_MOMENT = (
    "I finally have a quiet moment alone at home and I want to "
    "talk out loud about how today really felt now that I don't "
    "have to hold it in"
)
assert len(RESEARCH_LONG_MOMENT) > 60


class TestResearchMomentLength:
    def test_research_drops_over_cap_moments_at_acceptance(self, monkeypatch):
        """The research seat's own bar (Kasra's order, Nov 30
        2026): the drafting rules carry the 60-character cap, and
        an over-cap drafted moment is dropped at acceptance —
        the desired_outcomes completeness filter's shape, beside
        it in the same normalization: dropped whole, never
        clipped into a fragment. The in-cap moments stand in
        their drafted order."""
        reply = {
            **_research_reply([], []),
            "usage_moments": [
                "Lying awake at night",
                RESEARCH_LONG_MOMENT,
                "Right after a hard conversation",
            ],
        }
        calls = _stub_chat_by_context(monkeypatch, {"App profile": reply})
        result = _run(ai_service.analyze_app_profile({"website": "text"}))
        assert result["usage_moments"] == [
            "Lying awake at night",
            "Right after a hard conversation",
        ]
        research_prompt = _calls(calls, "App profile")[0]["prompt"]
        assert "at most 60 characters" in research_prompt
