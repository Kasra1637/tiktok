"""
Reproduction and pins for the direction-options refresh failure Kasra
hit live (Dec 14 2026, ~23:00 PST): on the Hook + CTA page with a
Fixed camera pick, "New options" answered "AI direction options
failed. Please try again." twice in one session, across a restart.

The proven mechanism (this file's first test, run against the
unfixed code): a location refresh under a fixed camera keeps only
options the deterministic classifier (template_library.
location_setting) calls "indoor" — a closed signal-word list. The
ADR 0257 prompt steering states the rule in prose ("every location
must be an indoor place"), but whole families of genuinely indoor
places carry no signal word — a couch, a sofa, a bed, a window
seat, a reading nook — so the model can obey the prose exactly and
still have every offer dropped. The endpoint's one bounded retry
adds the dead options to the avoid list but teaches the model
nothing about the vocabulary, and the near-duplicate guard then
bans the dead options' neighbours too, so the second reply dies
the same way and the endpoint raises its 502.

The server-side model-call log (the model_requests table in the
production database) is not reachable from this machine — its
Turso URL and token live only in the deployed server's
environment — so the diagnosis rests on this reproduction, not
on the two live attempts' records.

Runs against a temporary SQLite file, like every DB-backed suite.
No network: the model is a fake transport throughout.
"""
import asyncio
import importlib
import os
import sys
import tempfile
import uuid
from pathlib import Path

import pytest
from fastapi import HTTPException

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

ANON = "anonymous"


@pytest.fixture(scope="module")
def api():
    """Import server against an isolated temp DB, initialised once."""
    tmpdir = tempfile.mkdtemp(prefix="tiktok-direction-fixed-")
    db_path = Path(tmpdir) / "test.db"

    os.environ["TURSO_DATABASE_URL"] = ""
    os.environ["TURSO_AUTH_TOKEN"] = ""
    os.environ["OPENROUTER_API_KEY"] = "test-key-not-real"
    os.environ["CLERK_JWKS_URL"] = ""  # anonymous auth

    if "server" in sys.modules:
        del sys.modules["server"]
    server = importlib.import_module("server")
    server.DB_PATH = db_path
    server.DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    async def _init():
        await server.init_db()

    asyncio.run(_init())
    server.TEST_ANON = ANON
    yield server
    sys.modules.pop("server", None)


def _run(coro):
    return asyncio.run(coro)


def _make_profile(server, user_id, name="Vocolens", category="Health"):
    from models import BrandProfileCreateRequest
    return _run(server.create_brand(
        payload=BrandProfileCreateRequest(
            brand_name=name,
            app_category=category,
            core_features=["Voice journaling", "Emotion check-ins"],
            usage_moments=["Lying in bed unable to sleep"],
            brand_description="A private voice journal for naming feelings.",
            icp_segments=["People with ADHD — thoughts race at night"],
            outcome_statements=[{
                "outcome": "Falling asleep with a quieter head",
                "who_feels_it": "people whose thoughts race at night",
                "from_feature": "Voice journaling",
                "how_it_helps": "Speaking the thought out loud parks it",
            }],
        ),
        user_id=user_id,
    ))


def _fake_transport(monkeypatch, replies, calls):
    """A scripted model: `replies` is the queue of option sets for
    generation calls; the relevance judge passes every set, so the
    endpoint's deterministic filters are the only thing that can
    kill an option — the isolation this diagnosis needs."""
    import ai_service

    queue = list(replies)

    async def fake_chat_json(system_message, prompt, context, **kwargs):
        calls.append(context)
        if context == "Direction relevance check":
            return {"verdicts": [
                {"fits": True, "reason": ""},
                {"fits": True, "reason": ""},
                {"fits": True, "reason": ""},
            ]}
        assert queue, "the endpoint asked more times than scripted"
        return {"options": queue.pop(0)}

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)


class TestFixedCameraLocationRefresh:
    def test_natural_indoor_places_without_signal_words_empty_both_attempts(
            self, api, monkeypatch):
        # THE REPRODUCTION. Every label below is a plainly indoor
        # place — the model's natural answers for a voice journal
        # used in bed and on the couch — and every one classifies
        # as None (no signal either way), so the fixed camera's
        # indoor-only filter drops all three, on both of the
        # endpoint's attempts, and the founder gets the 502.
        import template_library
        for label in ("On the couch", "By the window", "Reading nook",
                      "Sofa corner", "In bed", "Floor cushions"):
            assert template_library.location_setting(label) is None

        from models import RefreshDirectionOptionsRequest
        calls = []
        _fake_transport(monkeypatch, [
            ["On the couch", "By the window", "Reading nook"],
            ["Sofa corner", "In bed", "Floor cushions"],
        ], calls)
        profile = _make_profile(api, ANON)
        with pytest.raises(HTTPException) as err:
            _run(api.refresh_profile_direction_options(
                profile_id=profile["id"],
                payload=RefreshDirectionOptionsRequest(
                    field="location", camera_setup="fixed"),
                user_id=ANON))
        assert err.value.status_code == 502
        assert err.value.detail == "AI direction options failed. Please try again."
        # Both endpoint attempts were spent; the filter, not the
        # transport or the judge, emptied them.
        assert calls.count("Direction options") == 2

    def test_signal_carrying_indoor_places_survive_the_same_shape(
            self, api, monkeypatch):
        # The control: the same Fixed shape, with the model naming
        # its indoor places in the classifier's own vocabulary,
        # returns options — the filter is the difference, nothing
        # else in the path.
        from models import RefreshDirectionOptionsRequest
        calls = []
        _fake_transport(monkeypatch, [
            ["Kitchen table", "Library corner", "Desk by window"],
        ], calls)
        profile = _make_profile(api, ANON, name="Vocolens Control")
        out = _run(api.refresh_profile_direction_options(
            profile_id=profile["id"],
            payload=RefreshDirectionOptionsRequest(
                field="location", camera_setup="fixed"),
            user_id=ANON))
        assert out["options"] == [
            "Kitchen table", "Library corner", "Desk by window"]
        assert calls.count("Direction options") == 1


# The fix (Dec 15 2026): the ADR 0257 steering states the indoor
# rule in prose while the endpoint's filter is lexical, and the
# two disagreed on vocabulary. The steering now names the
# classifier's own indoor signal words — read from the classifier
# itself — and the prompt's format examples turn indoor under a
# fixed camera, so the offers the model writes are places the
# filter can see. The filter itself does not move: unknown is
# still never permission (ADR 0219), which the reproduction
# above continues to pin.
_PROFILE_DICT = {
    "brand_name": "Vocolens",
    "app_category": "Health",
    "brand_description": "A private voice journal for naming feelings.",
    "target_audience": "People with ADHD whose thoughts race at night",
    "core_features": ["Voice journaling", "Emotion check-ins"],
    "usage_moments": ["Lying in bed unable to sleep"],
    "outcome_statements": [],
    "must_not_show": [],
}

_VOCABULARY_SENTENCE = "room words the app itself recognises"


def _capturing_transport(monkeypatch, prompts, reply):
    import ai_service

    async def fake_chat_json(system_message, prompt, context, **kwargs):
        if context == "Direction relevance check":
            return {"verdicts": [
                {"fits": True, "reason": ""},
                {"fits": True, "reason": ""},
                {"fits": True, "reason": ""},
            ]}
        prompts.append(prompt)
        return {"options": list(reply)}

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)


class TestFixedSteeringNamesTheFilterVocabulary:
    def test_fixed_prompt_names_the_classifier_vocabulary(self, monkeypatch):
        import ai_service
        import template_library
        prompts = []
        _capturing_transport(monkeypatch, prompts, [
            "Kitchen table", "Library corner", "Desk by window"])
        out = _run(ai_service.refresh_direction_options(
            _PROFILE_DICT, "location", [], camera_setup="fixed"))
        assert out == ["Kitchen table", "Library corner", "Desk by window"]
        prompt = prompts[0]
        assert "FIXED" in prompt
        assert _VOCABULARY_SENTENCE in prompt
        # The named words are the classifier's own list, whole —
        # the two halves of the rule cannot drift apart.
        assert ", ".join(template_library.indoor_location_signals()) in prompt
        # The format examples no longer model banned answers.
        assert "Garden bench" not in prompt
        assert "In the car" not in prompt
        assert "Kitchen table" in prompt

    def test_fixed_prompt_with_an_angle_names_it_too(self, monkeypatch):
        import ai_service
        import template_library
        prompts = []
        _capturing_transport(monkeypatch, prompts, [
            "Kitchen table", "Library corner", "Desk by window"])
        angle = {
            "kind": "problem",
            "label": "Racing thoughts at night",
            "user_problem": "Thoughts race when the lights go out",
            "hook_promise": "The person lies awake in bed at night",
            "viewer_outcome": "A quieter head",
            "desired_emotion": "relief",
        }
        out = _run(ai_service.refresh_direction_options(
            _PROFILE_DICT, "location", [], angle, camera_setup="fixed"))
        assert len(out) == 3
        prompt = prompts[0]
        assert _VOCABULARY_SENTENCE in prompt
        assert ", ".join(template_library.indoor_location_signals()) in prompt
        assert "Garden bench" not in prompt

    def test_non_fixed_location_prompt_is_unchanged(self, monkeypatch):
        # No camera rule, no vocabulary sentence, and the standing
        # format examples stand — the fix touches the fixed seat
        # only.
        import ai_service
        prompts = []
        _capturing_transport(monkeypatch, prompts, [
            "Garden bench", "Kitchen table", "Front porch"])
        out = _run(ai_service.refresh_direction_options(
            _PROFILE_DICT, "location", []))
        assert len(out) == 3
        prompt = prompts[0]
        assert _VOCABULARY_SENTENCE not in prompt
        assert "Garden bench" in prompt
        assert "In the car" in prompt

    def test_prompt_following_model_now_returns_options(
            self, api, monkeypatch):
        # Kasra's shape end to end, with a transport that behaves
        # the way the model does: it answers in the vocabulary
        # the prompt names. Before the fix the prompt named no
        # vocabulary and the natural answers died in the filter
        # (the reproduction above); with the steering bound to
        # the filter's words, the first reply stands whole.
        import ai_service
        from models import RefreshDirectionOptionsRequest

        calls = []

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            calls.append(context)
            if context == "Direction relevance check":
                return {"verdicts": [
                    {"fits": True, "reason": ""},
                    {"fits": True, "reason": ""},
                    {"fits": True, "reason": ""},
                ]}
            if _VOCABULARY_SENTENCE in prompt:
                return {"options": [
                    "Kitchen table", "Library corner", "Desk by window"]}
            return {"options": [
                "On the couch", "By the window", "Reading nook"]}

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        profile = _make_profile(api, ANON, name="Vocolens Fixed Live")
        out = _run(api.refresh_profile_direction_options(
            profile_id=profile["id"],
            payload=RefreshDirectionOptionsRequest(
                field="location", camera_setup="fixed"),
            user_id=ANON))
        assert out["options"] == [
            "Kitchen table", "Library corner", "Desk by window"]
        assert calls.count("Direction options") == 1
