"""
Tests for the Result-to-Moment matching round (Kasra's order,
Dec 13 2026): "the result comes after the moment, it MUST link
up accurately and precisely and tie together."

Before this round the outcome (Result) refresh wrote its lines
from the profile's facts alone — the facts carry the profile's
whole recorded usage_moments list, but the ONE Moment the
founder has actually picked never reached the writer, so the
fresh options could sit beside a Moment they did not fit even
though the hook pairs the picked Result with the picked Moment.

The claims under test:
  * The refresh request carries the resolved Moment pick: the
    endpoint hands the payload's `moment` to the refresh, and
    the writer's prompt names that exact Moment with the charge
    that every line be an outcome OF that situation.
  * The fresh layer is judged against the picked Moment before
    it can replace the old set: a line whose outcome belongs to
    a different situation is charged by name and rewritten
    inside the refresh's bounded attempts; exhaustion raises,
    so the endpoint fails loudly (502) and the old set stands.
  * A judge that cannot speak leaves the layer as the other
    gates settled it (the advisory stages' standing contract).
  * No Moment carried — absent, empty or whitespace — and the
    refresh behaves exactly as it did before this round: no
    moment block in the prompt, no moment-fit judgment call,
    the same call sequence as the standing refresh.
  * The backend steers on the carried pick itself, not on the
    profile's recorded list: a Moment the recorded list does
    not carry still names the charge and reaches the judge.
"""
import asyncio
import importlib
import os
import sys
import tempfile
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import ai_service

ANON = "anonymous"


def _run(coro):
    return asyncio.run(coro)


# A Vocolens-like stored profile, the focus-coverage fixture's
# shape: a clear coverage and two recorded moments, so the
# standing gates (variety, coverage) run exactly as they do in
# their own rounds and only the moment-fit machinery is new.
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

# The founder's picked Moment: one of the recorded situations,
# the one the hook is built on.
MOMENT = "Lying awake at night"


def _statement(outcome, feature, helps="Talking replaces typing the entry"):
    return {
        "outcome": outcome,
        "who_feels_it": "people who go blank at night",
        "from_feature": feature,
        "how_it_helps": helps,
    }


# A fresh layer whose lines are outcomes of lying awake at
# night: form-perfect and inside the coverage, so only the
# moment-fit judgment has anything to say about it.
FIT_LAYER = {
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

# Form-perfect, on coverage — but its first line is the outcome
# of a different situation entirely (the drive home, not the
# night awake). Only the moment-fit judgment can charge it.
MISFIT_LINE = "A calmer drive home after the shift ends"
MISFIT_LAYER = {
    "outcome_statements": [
        _statement(MISFIT_LINE, "Voice entries"),
        _statement("Hearing your own words name the feeling", "Voice entries"),
        _statement("A check-in that takes seconds, not a blank page",
                   "Emotion check-ins", "Speaking counts as checking in"),
    ],
    "desired_outcomes": [
        "Naming the feeling out loud",
        "Words for the blank moments",
    ],
}


def _verdicts_judge(field, verdicts):
    """A judgment reply builder, as in test_focus_coverage:
    `verdicts` maps a line's exact text to (verdict, reason); a
    line the map does not name passes. The reply is aligned to
    the numbered lines in the judgment prompt, the way the real
    judge answers."""
    def reply(kwargs):
        section = kwargs["prompt"].split("THE LINES:\n", 1)[1]
        out = []
        for raw in section.splitlines():
            raw = raw.strip()
            if not raw or raw.startswith("Return ONLY"):
                continue
            text = raw.split(". ", 1)[1] if ". " in raw else raw
            verdict, reason = verdicts.get(text, (True, ""))
            out.append({field: verdict, "reason": reason})
        return {"verdicts": out}
    return reply


def _stub_chat_by_context(monkeypatch, replies_by_context):
    """Script _chat_json by call context, as in
    test_focus_coverage: a dict is returned, an Exception raised,
    a callable called with the call kwargs; unscripted contexts
    return {}."""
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


class TestOutcomeRefreshMomentFit:
    def test_the_prompt_names_the_picked_moment_and_the_fit_rule(self, monkeypatch):
        calls = _stub_chat_by_context(monkeypatch, {
            "Outcome refresh": FIT_LAYER,
            "Outcome moment fit check": _verdicts_judge("fits_moment", {}),
            "Outcome coverage check": _verdicts_judge("on_coverage", {}),
        })
        out = _run(ai_service.generate_outcome_refresh(PROFILE, moment=MOMENT))
        assert _layer_lines(out) == _layer_lines(FIT_LAYER)
        prompt = _calls(calls, "Outcome refresh")[0]["prompt"]
        # The writer's charge names the picked Moment and states
        # the tie: every outcome an outcome OF that situation.
        assert "THE PICKED MOMENT" in prompt
        assert MOMENT in prompt
        assert "outcome OF that situation" in prompt
        # A fitting layer pays exactly one moment-fit judgment
        # and no correction call; the coverage gate still takes
        # its standing last pass.
        assert len(_calls(calls, "Outcome moment fit check")) == 1
        assert not _calls(calls, "Outcome refresh moment fit correction")
        assert len(_calls(calls, "Outcome coverage check")) == 1

    def test_a_line_that_misses_the_moment_is_charged_by_name_and_rewritten(self, monkeypatch):
        reason = "its outcome belongs to the drive home, not to lying awake at night"
        calls = _stub_chat_by_context(monkeypatch, {
            "Outcome refresh": MISFIT_LAYER,
            "Outcome moment fit check": _verdicts_judge(
                "fits_moment", {MISFIT_LINE: (False, reason)}),
            "Outcome refresh moment fit correction": FIT_LAYER,
            "Outcome coverage check": _verdicts_judge("on_coverage", {}),
        })
        out = _run(ai_service.generate_outcome_refresh(PROFILE, moment=MOMENT))
        # The stored layer is the rewritten one: the misfit line
        # never reaches the profile the Result pick reads.
        assert _layer_lines(out) == _layer_lines(FIT_LAYER)
        assert MISFIT_LINE not in _layer_lines(out)
        corrections = _calls(calls, "Outcome refresh moment fit correction")
        assert len(corrections) == 1
        charge = corrections[0]["prompt"]
        # The charge names the miss: the line itself, the judge's
        # reason, and the Moment the rewrite must tie to.
        assert MISFIT_LINE in charge
        assert "does not tie to the picked moment" in charge
        assert reason in charge
        assert MOMENT in charge
        # The judgment's own prompt names the picked Moment and
        # the line it convicted.
        judge_prompt = _calls(calls, "Outcome moment fit check")[0]["prompt"]
        assert MOMENT in judge_prompt
        assert MISFIT_LINE in judge_prompt

    def test_persistent_misfit_fails_loudly(self, monkeypatch):
        calls = _stub_chat_by_context(monkeypatch, {
            "Outcome refresh": MISFIT_LAYER,
            "Outcome moment fit check": _verdicts_judge(
                "fits_moment", {MISFIT_LINE: (False, "a different situation")}),
            "Outcome refresh moment fit correction": MISFIT_LAYER,
            "Outcome coverage check": _verdicts_judge("on_coverage", {}),
        })
        with pytest.raises(RuntimeError) as exc:
            _run(ai_service.generate_outcome_refresh(PROFILE, moment=MOMENT))
        assert "picked moment" in str(exc.value)
        # The bounded loop spent its three attempts and returned
        # nothing — the raise is what lets the endpoint fail with
        # its 502 and change nothing, so the old set stands.
        assert len(_calls(calls, "Outcome refresh moment fit correction")) == 3
        # The coverage gate never ran: the raise precedes it.
        assert not _calls(calls, "Outcome coverage check")

    def test_a_silent_moment_judge_leaves_the_layer_standing(self, monkeypatch):
        # The advisory stages' standing contract: a judge that
        # cannot speak (here, an unusable reply) never refuses a
        # layer the other gates accepted.
        calls = _stub_chat_by_context(monkeypatch, {
            "Outcome refresh": MISFIT_LAYER,
            "Outcome moment fit check": {},
            "Outcome coverage check": _verdicts_judge("on_coverage", {}),
        })
        out = _run(ai_service.generate_outcome_refresh(PROFILE, moment=MOMENT))
        assert _layer_lines(out) == _layer_lines(MISFIT_LAYER)
        assert len(_calls(calls, "Outcome moment fit check")) == 1
        assert not _calls(calls, "Outcome refresh moment fit correction")

    def test_no_moment_refresh_behaves_exactly_as_before(self, monkeypatch):
        for kwargs in ({}, {"moment": None}, {"moment": ""}, {"moment": "   "}):
            calls = _stub_chat_by_context(monkeypatch, {
                "Outcome refresh": FIT_LAYER,
                "Outcome coverage check": _verdicts_judge("on_coverage", {}),
            })
            out = _run(ai_service.generate_outcome_refresh(PROFILE, **kwargs))
            assert _layer_lines(out) == _layer_lines(FIT_LAYER)
            prompt = _calls(calls, "Outcome refresh")[0]["prompt"]
            # No moment block rides the prompt, no moment-fit
            # judgment is paid, and the call sequence is the
            # standing refresh's own: draft, then the coverage
            # judgment — nothing else.
            assert "THE PICKED MOMENT" not in prompt
            assert not _calls(calls, "Outcome moment fit check")
            assert not _calls(calls, "Outcome refresh moment fit correction")
            assert [c["context"] for c in calls] == [
                "Outcome refresh", "Outcome coverage check"]

    def test_the_carried_pick_steers_even_off_the_recorded_list(self, monkeypatch):
        # The steering fact is the pick the caller carried, not
        # membership in the profile's recorded moments: a Moment
        # the recorded list does not hold still names the charge
        # and reaches the judge.
        unrecorded = "Sitting in the parked car after the school run"
        assert unrecorded not in PROFILE["usage_moments"]
        calls = _stub_chat_by_context(monkeypatch, {
            "Outcome refresh": FIT_LAYER,
            "Outcome moment fit check": _verdicts_judge("fits_moment", {}),
            "Outcome coverage check": _verdicts_judge("on_coverage", {}),
        })
        out = _run(ai_service.generate_outcome_refresh(PROFILE, moment=unrecorded))
        assert _layer_lines(out) == _layer_lines(FIT_LAYER)
        assert unrecorded in _calls(calls, "Outcome refresh")[0]["prompt"]
        assert unrecorded in _calls(calls, "Outcome moment fit check")[0]["prompt"]


@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-moment-fit-")
    os.environ["TURSO_DATABASE_URL"] = ""
    os.environ["OPENROUTER_API_KEY"] = "test-key-not-real"
    os.environ["CLERK_JWKS_URL"] = ""

    if "server" in sys.modules:
        del sys.modules["server"]
    server = importlib.import_module("server")
    server.DB_PATH = Path(tmpdir) / "test.db"
    server.DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    original = (server.pipeline.VIDEOS_DIR, server.pipeline.GENERATED_DIR)
    server.pipeline.VIDEOS_DIR = Path(tmpdir) / "videos"
    server.pipeline.GENERATED_DIR = Path(tmpdir) / "generated"
    server.pipeline.VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
    server.pipeline.GENERATED_DIR.mkdir(parents=True, exist_ok=True)

    asyncio.run(server.init_db())
    try:
        yield server
    finally:
        server.pipeline.VIDEOS_DIR, server.pipeline.GENERATED_DIR = original
        sys.modules.pop("server", None)


def _profile(api, name, moments):
    from models import ApproveAppProfileRequest, BrandProfileCreateRequest
    profile = _run(api.create_brand(payload=BrandProfileCreateRequest(
        brand_name=name, app_category="Wellness",
        brand_description="Speak your journal entry instead of writing it.",
        target_audience="people too tired to write at night",
        core_features=["Voice entries", "Emotion check-ins"],
        usage_moments=list(moments),
        outcome_statements=[{
            "outcome": "Clearing the day's thoughts out loud",
            "who_feels_it": "people too tired to write",
            "from_feature": "Voice entries",
            "how_it_helps": "Talking replaces writing the entry",
        }],
    ), user_id=ANON))
    _run(api.approve_app_profile(
        profile_id=profile["id"], payload=ApproveAppProfileRequest(),
        user_id=ANON))
    return profile


class TestOutcomeRefreshEndpointMoment:
    def test_the_endpoint_carries_the_moment_to_the_refresh(self, api, monkeypatch):
        """Through the endpoint: the payload's Moment reaches the
        writer's prompt and the fit judgment, and the matched
        layer is what gets stored."""
        from models import RefreshOutcomesRequest
        profile = _profile(api, "Moment Fit Outcomes",
                           ["Lying awake at night", "Right after a hard conversation"])
        calls = _stub_chat_by_context(monkeypatch, {
            "Outcome refresh": FIT_LAYER,
            "Outcome moment fit check": _verdicts_judge("fits_moment", {}),
            "Outcome coverage check": {},
        })
        out = _run(api.refresh_profile_outcomes(
            profile_id=profile["id"],
            payload=RefreshOutcomesRequest(moment="Lying awake at night"),
            user_id=ANON))
        outcomes = [s["outcome"] for s in out["outcome_statements"]]
        assert "Naming the feeling out loud before sleep" in outcomes
        prompt = _calls(calls, "Outcome refresh")[0]["prompt"]
        assert "THE PICKED MOMENT" in prompt
        assert "Lying awake at night" in prompt
        assert len(_calls(calls, "Outcome moment fit check")) == 1

    def test_the_endpoint_without_a_moment_refreshes_as_before(self, api, monkeypatch):
        """Through the endpoint: no Moment in the payload — no
        moment block, no fit judgment; the layer still lands."""
        from models import RefreshOutcomesRequest
        profile = _profile(api, "Moment Fit No Pick",
                           ["Lying awake at night"])
        calls = _stub_chat_by_context(monkeypatch, {
            "Outcome refresh": FIT_LAYER,
            "Outcome coverage check": {},
        })
        out = _run(api.refresh_profile_outcomes(
            profile_id=profile["id"],
            payload=RefreshOutcomesRequest(avoid=[]),
            user_id=ANON))
        outcomes = [s["outcome"] for s in out["outcome_statements"]]
        assert "Naming the feeling out loud before sleep" in outcomes
        assert "THE PICKED MOMENT" not in _calls(calls, "Outcome refresh")[0]["prompt"]
        assert not _calls(calls, "Outcome moment fit check")
