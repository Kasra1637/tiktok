"""The direction relevance gate (Kasra's orders, Dec 5 2026).

Kasra's live example: a location refresh offered "Bathroom stall"
for Vocolens, a private voice-journal app — a place that fits
nothing in its profile. His rule: offered locations must always
and only be relevant to the app profile (its audience, its usage
moments, its features, the kind of moment the app is used in),
and wardrobe generation follows the same rule against the app's
POTENTIAL USERS — clothing matched to the app's potential users,
what those people actually wear in daily life and in the app's
use moments.

The gate sits where the output is made — inside
refresh_direction_options, the one seat that generates both
surfaces' Location and Wardrobe sets, on the first generation and
on every refresh alike: the generator is given the fuller profile
(description and features join the facts it already read), the
prompt states the relevance rule per field, and a judge call —
the codebase's judge pattern, one call judging the whole set,
silent-judge-never-refuses — convicts any option that does not
fit. A convicted option is banned and re-asked inside the same
bounded loop the near-duplicate guard already runs, so the set
still lands at four, all relevant.
"""

import asyncio
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _run(coro):
    return asyncio.run(coro)


def _stub_chat_by_context(monkeypatch, replies_by_context):
    import ai_service
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        reply = replies_by_context.get(kwargs.get("context"), {})
        if isinstance(reply, list):
            return reply.pop(0) if reply else {}
        return reply

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    return calls


def _calls(calls, context):
    return [c for c in calls if c.get("context") == context]


# A private voice-journal app (Kasra's own example): its people
# journal at home, at night, in bed or on the sofa — nobody uses
# it in a bathroom stall, and its potential users wind down in
# soft home clothing, not formalwear.
PROFILE = {
    "brand_name": "Vocolens",
    "app_category": "Wellness",
    "brand_description": "Speak your journal entry instead of writing it.",
    "target_audience": "adults with ADHD who go blank trying to write at night",
    "core_features": ["Voice entries", "Emotion check-ins"],
    "primary_use_cases": ["Winding down after work", "Naming the day before sleep"],
    "problems_solved": ["Thoughts race at night"],
    "usage_moments": ["Trying to sleep while thoughts race", "On the sofa after dinner, replaying the day"],
    "outcome_statements": [{
        "outcome": "Hearing your own words name the feeling",
        "who_feels_it": "people who go blank at night",
        "from_feature": "Voice entries",
        "how_it_helps": "Talking replaces typing the entry",
    }],
    "must_not_show": [],
}


def _verdicts(*fits):
    return {"verdicts": [
        {"fits": fit, "reason": "" if fit else "does not fit this app"}
        for fit in fits
    ]}


class TestLocationRelevanceGate:
    def test_an_off_profile_place_is_refused_and_replaced(self, monkeypatch):
        """The bathroom-stall case: the judge convicts it, the
        refresh re-asks inside the same call, and the standing
        set lands at four relevant places without it."""
        import ai_service
        calls = _stub_chat_by_context(monkeypatch, {
            "Direction options": [
                {"options": ["Bedside table", "Bathroom stall", "Living room sofa", "Garden bench"]},
                {"options": ["Kitchen table", "Bedside table", "Living room sofa", "Garden bench"]},
            ],
            "Direction relevance check": [
                _verdicts(True, False, True, True),
                _verdicts(True, True, True, True),
            ],
        })
        out = _run(ai_service.refresh_direction_options(PROFILE, "location", []))
        assert "Bathroom stall" not in out
        assert len(out) == 4
        assert out[0] == "Kitchen table"
        # The re-ask bans the convicted place by name.
        reask = _calls(calls, "Direction options")[1]["prompt"]
        assert "Bathroom stall" in reask

    def test_on_profile_places_pass_untouched(self, monkeypatch):
        """Four fitting places cost one generation and one judge
        call, and come back exactly as generated."""
        import ai_service
        places = ["Bedside table", "Living room sofa", "Garden bench", "Kitchen table"]
        calls = _stub_chat_by_context(monkeypatch, {
            "Direction options": [{"options": places}],
            "Direction relevance check": [_verdicts(True, True, True, True)],
        })
        out = _run(ai_service.refresh_direction_options(PROFILE, "location", []))
        assert out == places
        assert len(_calls(calls, "Direction options")) == 1
        assert len(_calls(calls, "Direction relevance check")) == 1

    def test_the_judge_reads_the_profile_facts(self, monkeypatch):
        """The gate judges against the profile broadly: audience,
        usage moments and features all ride into its prompt."""
        import ai_service
        calls = _stub_chat_by_context(monkeypatch, {
            "Direction options": [{"options": ["Bedside table", "Living room sofa", "Garden bench", "Kitchen table"]}],
            "Direction relevance check": [_verdicts(True, True, True, True)],
        })
        _run(ai_service.refresh_direction_options(PROFILE, "location", []))
        judge_prompt = _calls(calls, "Direction relevance check")[0]["prompt"]
        assert "adults with ADHD" in judge_prompt
        assert "Trying to sleep while thoughts race" in judge_prompt
        assert "Voice entries" in judge_prompt

    def test_the_generator_is_given_the_fuller_profile(self, monkeypatch):
        """The generation prompt itself now carries the profile's
        description and features, and states the relevance rule."""
        import ai_service
        calls = _stub_chat_by_context(monkeypatch, {
            "Direction options": [{"options": ["Bedside table", "Living room sofa", "Garden bench", "Kitchen table"]}],
            "Direction relevance check": [_verdicts(True, True, True, True)],
        })
        _run(ai_service.refresh_direction_options(PROFILE, "location", []))
        prompt = _calls(calls, "Direction options")[0]["prompt"]
        assert "Speak your journal entry instead of writing it." in prompt
        assert "Voice entries" in prompt
        assert "actually uses the app" in prompt

    def test_a_silent_judge_never_refuses_the_set(self, monkeypatch):
        """The standing judge contract: an unusable judge reply
        leaves the generated set standing, unjudged."""
        import ai_service
        places = ["Bedside table", "Living room sofa", "Garden bench", "Kitchen table"]
        _stub_chat_by_context(monkeypatch, {
            "Direction options": [{"options": places}],
            "Direction relevance check": [{}],
        })
        out = _run(ai_service.refresh_direction_options(PROFILE, "location", []))
        assert out == places


class TestWardrobeRelevanceGate:
    def test_an_item_the_potential_users_would_not_wear_is_replaced(self, monkeypatch):
        """Clothing matched to the app's potential users: formal
        eveningwear for a wind-down-at-night journaling audience
        is convicted and replaced; the set still lands at four."""
        import ai_service
        calls = _stub_chat_by_context(monkeypatch, {
            "Direction options": [
                {"options": ["Soft sage crewneck", "Sequin ballgown", "Plain cotton tee", "Cream knit top"]},
                {"options": ["Loose linen shirt", "Soft sage crewneck", "Plain cotton tee", "Cream knit top"]},
            ],
            "Direction relevance check": [
                _verdicts(True, False, True, True),
                _verdicts(True, True, True, True),
            ],
        })
        out = _run(ai_service.refresh_direction_options(PROFILE, "wardrobe", []))
        assert "Sequin ballgown" not in out
        assert len(out) == 4
        # The judge was asked in the potential-users measure.
        judge_prompt = _calls(calls, "Direction relevance check")[0]["prompt"]
        assert "potential users" in judge_prompt.lower()
        # And the generator's own prompt states the same measure.
        gen_prompt = _calls(calls, "Direction options")[0]["prompt"]
        assert "potential users" in gen_prompt

    def test_fitting_wardrobe_passes_untouched(self, monkeypatch):
        import ai_service
        items = ["Soft sage crewneck", "Plain cotton tee", "Cream knit top", "Loose linen shirt"]
        _stub_chat_by_context(monkeypatch, {
            "Direction options": [{"options": items}],
            "Direction relevance check": [_verdicts(True, True, True, True)],
        })
        out = _run(ai_service.refresh_direction_options(PROFILE, "wardrobe", []))
        assert out == items


class TestOtherFieldsUngated:
    def test_a_voice_refresh_makes_no_judge_call(self, monkeypatch):
        """The gate binds location and wardrobe only — the other
        direction fields generate exactly as before."""
        import ai_service
        voices = ["Warm low narration", "Gentle steady pace", "Quiet confiding tone", "Soft-spoken delivery"]
        calls = _stub_chat_by_context(monkeypatch, {
            "Direction options": [{"options": voices}],
        })
        out = _run(ai_service.refresh_direction_options(PROFILE, "voice", []))
        assert out == voices
        assert _calls(calls, "Direction relevance check") == []
