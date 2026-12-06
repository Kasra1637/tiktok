"""The refresh variety round (Kasra's order, Nov 30 2026).

New options for Location, Moment and Wardrobe showed a redundant
list — near-duplicates of what was already shown came back, because
the avoid list was capped at twelve entries, nothing checked the
reply, and the brief never asked for a spread. Kasra ordered the
options widened so each New options click shows much more variety,
and added: "And that applies to results" — the outcome (Result)
refresh gets the same treatment.

Three mechanisms, both endpoints:
- the avoid list carries EVERY option already shown for the field
  in this session — no cap, no trimming;
- a deterministic near-duplicate guard checks the fresh set
  against the shown history and against itself; offenders are
  dropped and re-asked inside the same refresh on the standing
  bounded-retry shape, and exhaustion fails loudly;
- the briefs ask for a spread across kinds, not four variations
  of one kind.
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

ANON = "anonymous"


def _run(coro):
    return asyncio.run(coro)


@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-variety-")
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


def _stub_chat(monkeypatch, replies):
    """Queue-backed _chat_json stub, the moment tests' shape: each
    call pops the next reply; an exhausted queue answers {}."""
    import ai_service
    queue = list(replies)
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return queue.pop(0) if queue else {}

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    return calls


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


PROFILE = {
    "brand_name": "Vocolens",
    "app_category": "Wellness",
    "brand_description": "Speak your journal entry instead of writing it.",
    "target_audience": "people too tired to write at night",
    "core_features": ["Voice entries", "Emotion check-ins"],
    "primary_use_cases": ["Winding down after work"],
    "problems_solved": ["Thoughts race at night"],
    "desired_outcomes": ["Clearing the day's thoughts out loud"],
    "usage_moments": ["Trying to sleep while thoughts race"],
    "outcome_statements": [{
        "outcome": "Hearing your own words name the feeling",
        "who_feels_it": "people who go blank at night",
        "from_feature": "Voice entries",
        "how_it_helps": "Talking replaces typing the entry",
    }],
}


# ------------------------------------------------------- the memory

class TestFullShownHistory:
    def test_the_avoid_list_is_never_capped(self, monkeypatch):
        """Twenty shown options all ride into the prompt — the old
        twelve-entry cap let the thirteenth and older come back."""
        import ai_service
        shown = [f"Shown place {n:02d}" for n in range(1, 21)]
        calls = _stub_chat(monkeypatch, [{"options": [
            "Garden bench", "Kitchen table", "Front porch", "Park path",
        ]}])
        out = _run(ai_service.refresh_direction_options(
            PROFILE, "location", shown))
        assert len(out) == 4
        prompt = calls[0]["prompt"]
        for entry in shown:
            assert entry in prompt, f"{entry} fell off the avoid list"

    def test_the_moment_endpoint_avoids_every_recorded_moment(
            self, api, monkeypatch):
        """For the Moment field the profile itself is the memory:
        every recorded usage moment was shown once, so the refresh
        avoids the whole recorded list — not just the standing
        four the page sent."""
        from models import RefreshDirectionOptionsRequest
        profile = _profile(api, "Variety Moments", [
            "Trying to sleep while thoughts race",
            "On the train home after a long shift",
            "At the desk, overwhelmed by the inbox",
            "Waking up with a tight chest",
            "After a hard conversation at home",
        ])
        calls = _stub_chat(monkeypatch, [{"options": [
            "Lying awake replaying one hard conversation",
            "On the bus, dreading the day ahead",
            "In the shower, mind already racing",
            "At midnight, scrolling instead of sleeping",
        ]}])
        out = _run(api.refresh_profile_direction_options(
            profile["id"],
            RefreshDirectionOptionsRequest(
                field="moment",
                avoid=["Trying to sleep while thoughts race"]),
            ANON))
        assert len(out["options"]) == 4
        prompt = calls[0]["prompt"]
        # The fifth recorded moment was never sent by the page; it
        # rode in from the profile's own recorded list — in the
        # ALREADY SHOWN block specifically (the profile's moments
        # also ride as grounding context, which proves nothing).
        shown_block = prompt.split("ALREADY SHOWN", 1)[1]
        assert "After a hard conversation at home" in shown_block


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


# -------------------------------------------------------- the guard

class TestNearDuplicateGuard:
    def test_a_reworded_repeat_of_a_shown_option_is_reasked(
            self, monkeypatch):
        """'Bench in the garden' is 'Garden bench' reworded: the
        set is not served; the refresh asks again inside itself
        and serves the clean set."""
        import ai_service
        calls = _stub_chat(monkeypatch, [
            {"options": [
                "Bench in the garden", "Kitchen table",
                "Front porch", "Park path",
            ]},
            {"options": [
                "Riverside steps", "Kitchen table",
                "Front porch", "Park path",
            ]},
        ])
        out = _run(ai_service.refresh_direction_options(
            PROFILE, "location", ["Garden bench"]))
        assert out == [
            "Riverside steps", "Kitchen table", "Front porch", "Park path",
        ]
        # Two generation calls and the relevance gate's judge call
        # (Dec 5 2026): the queue stub leaves the judge unanswered,
        # so the clean set stands unjudged.
        assert len(calls) == 3
        # The re-ask carries the offender in its avoid list.
        assert "Bench in the garden" in calls[1]["prompt"]

    def test_a_duplicate_inside_the_set_is_reasked(self, monkeypatch):
        import ai_service
        calls = _stub_chat(monkeypatch, [
            {"options": [
                "Navy zip hoodie", "Zip hoodie in navy",
                "Denim jacket", "Wool coat",
            ]},
            {"options": [
                "Navy zip hoodie", "Linen shirt",
                "Denim jacket", "Wool coat",
            ]},
        ])
        out = _run(ai_service.refresh_direction_options(
            PROFILE, "wardrobe", []))
        assert out == [
            "Navy zip hoodie", "Linen shirt", "Denim jacket", "Wool coat",
        ]
        # Two generation calls plus the relevance judge's call.
        assert len(calls) == 3

    def test_a_moment_rewording_its_own_set_is_reasked(self, monkeypatch):
        import ai_service
        calls = _stub_chat(monkeypatch, [
            {"options": [
                "Lying awake replaying one hard conversation",
                "Replaying one hard conversation, lying awake",
                "On the bus, dreading the day ahead",
                "In the shower, mind already racing",
            ]},
            {"options": [
                "Lying awake replaying one hard conversation",
                "At midnight, scrolling instead of sleeping",
                "On the bus, dreading the day ahead",
                "In the shower, mind already racing",
            ]},
        ])
        out = _run(ai_service.refresh_direction_options(
            PROFILE, "moment", []))
        assert len(out) == 4
        assert len(calls) == 2

    def test_exhaustion_fails_loudly(self, monkeypatch):
        """A model that keeps handing back a reworded repeat never
        gets its set served: the refresh raises, the way a failed
        refresh fails today."""
        import ai_service
        calls = _stub_chat(monkeypatch, [
            {"options": [
                "Bench in the garden", "Kitchen table",
                "Front porch", "Park path",
            ]},
        ] * 3)
        with pytest.raises(RuntimeError):
            _run(ai_service.refresh_direction_options(
                PROFILE, "location", ["Garden bench"]))
        assert len(calls) == 3

    def test_a_wholly_duplicate_reply_raises_like_an_unusable_one(
            self, monkeypatch):
        """Every option a repeat of the shown list: the reply is
        wholly unusable, the class that raises at once today — the
        endpoint's own bounded retry owns the next ask."""
        import ai_service
        shown = ["Garden bench", "Kitchen table", "Front porch", "Park path"]
        calls = _stub_chat(monkeypatch, [{"options": list(shown)}])
        with pytest.raises(RuntimeError):
            _run(ai_service.refresh_direction_options(
                PROFILE, "location", shown))
        assert len(calls) == 1

    def test_a_genuinely_different_near_neighbour_stands(
            self, monkeypatch):
        """The guard convicts rewordings, not neighbours: 'Quiet
        library corner' shares words with the shown 'Quiet bedroom
        corner with a cushion on the floor' and is a different
        place — it stands, in one generation call."""
        import ai_service
        calls = _stub_chat(monkeypatch, [{"options": [
            "Rooftop garden at blue hour",
            "Riverside steps with city glow",
            "Quiet library corner, tall shelves",
            "Open-air market aisle, morning",
        ]}])
        out = _run(ai_service.refresh_direction_options(
            PROFILE, "location",
            ["Quiet bedroom corner with a cushion on the floor"]))
        assert len(out) == 4
        # One generation call; the relevance judge's call rides
        # after it (Dec 5 2026) and its unanswered stub leaves the
        # set standing.
        assert len(calls) == 2


# -------------------------------------------------------- the spread

class TestSpreadBriefs:
    def test_each_named_field_asks_for_a_spread(self, monkeypatch):
        import ai_service
        clean = {
            "location": ["Garden bench", "Kitchen table", "Front porch", "Park path"],
            "wardrobe": ["Denim jacket", "Linen shirt", "Wool coat", "Canvas vest"],
            "moment": [
                "Lying awake replaying one hard conversation",
                "On the bus, dreading the day ahead",
                "In the shower, mind already racing",
                "At midnight, scrolling instead of sleeping",
            ],
        }
        for field, ask in (
            ("location", "different kinds of place"),
            ("wardrobe", "outfit families"),
            ("moment", "different times and situations"),
        ):
            calls = _stub_chat(monkeypatch, [{"options": clean[field]}])
            _run(ai_service.refresh_direction_options(PROFILE, field, []))
            assert ask in calls[0]["prompt"], field


# ------------------------------------------------- the outcome seat

def _layer(statements, desired):
    return {
        "outcome_statements": [
            {"outcome": outcome, "who_feels_it": "people who go blank",
             "from_feature": feature, "how_it_helps": "It helps"}
            for outcome, feature in statements
        ],
        "desired_outcomes": list(desired),
    }


HISTORY_LINE = "Naming the feeling out loud at night"

CLEAN_LAYER = _layer([
    ("A word for the tight feeling before sleep", "Voice entries"),
    ("Your own rhythms, visible at a glance", "Emotion check-ins"),
    ("Checking in even when words will not come", "Voice entries"),
], ["Seeing the pattern in your weeks", "Emotional clarity without hunting"])


class TestOutcomeVariety:
    def test_the_history_rides_the_prompt(self, monkeypatch):
        import ai_service
        calls = _stub_chat_by_context(monkeypatch, {
            "Outcome refresh": CLEAN_LAYER,
            "Outcome coverage check": {},
        })
        out = _run(ai_service.generate_outcome_refresh(
            PROFILE, avoid=[HISTORY_LINE]))
        assert out is not None
        prompt = _calls(calls, "Outcome refresh")[0]["prompt"]
        assert HISTORY_LINE in prompt
        assert "different kinds of outcome" in prompt

    def test_a_reworded_history_line_is_redrafted(self, monkeypatch):
        """A fresh statement that rewords a line shown in an
        earlier refresh is charged and rewritten inside the same
        refresh; the clean layer stands."""
        import ai_service
        reworded = _layer([
            ("Naming the feeling out loud in the night", "Voice entries"),
            ("Your own rhythms, visible at a glance", "Emotion check-ins"),
            ("Checking in even when words will not come", "Voice entries"),
        ], ["Seeing the pattern in your weeks", "Emotional clarity without hunting"])
        calls = _stub_chat_by_context(monkeypatch, {
            "Outcome refresh": reworded,
            "Outcome refresh variety correction": CLEAN_LAYER,
            "Outcome coverage check": {},
        })
        out = _run(ai_service.generate_outcome_refresh(
            PROFILE, avoid=[HISTORY_LINE]))
        outcomes = [s["outcome"] for s in out["outcome_statements"]]
        assert "Naming the feeling out loud in the night" not in outcomes
        assert len(_calls(calls, "Outcome refresh variety correction")) == 1

    def test_a_current_profile_line_may_stand_again(self, monkeypatch):
        """The standing contract: the avoid list instructs, it is
        not a bar — a line the profile currently carries may stand
        in the fresh layer (the coverage round's own fixture does
        exactly this). The guard watches the earlier history, not
        the layer being replaced."""
        import ai_service
        layer = _layer([
            ("Hearing your own words name the feeling", "Voice entries"),
            ("Your own rhythms, visible at a glance", "Emotion check-ins"),
            ("Checking in even when words will not come", "Voice entries"),
        ], ["Seeing the pattern in your weeks", "Emotional clarity without hunting"])
        calls = _stub_chat_by_context(monkeypatch, {
            "Outcome refresh": layer,
            "Outcome coverage check": {},
        })
        out = _run(ai_service.generate_outcome_refresh(
            PROFILE, avoid=[HISTORY_LINE]))
        outcomes = [s["outcome"] for s in out["outcome_statements"]]
        assert "Hearing your own words name the feeling" in outcomes
        assert not _calls(calls, "Outcome refresh variety correction")

    def test_variety_exhaustion_fails_loudly(self, monkeypatch):
        import ai_service
        reworded = _layer([
            ("Naming the feeling out loud in the night", "Voice entries"),
            ("Your own rhythms, visible at a glance", "Emotion check-ins"),
            ("Checking in even when words will not come", "Voice entries"),
        ], ["Seeing the pattern in your weeks", "Emotional clarity without hunting"])
        calls = _stub_chat_by_context(monkeypatch, {
            "Outcome refresh": reworded,
            "Outcome refresh variety correction": reworded,
            "Outcome coverage check": {},
        })
        with pytest.raises(RuntimeError):
            _run(ai_service.generate_outcome_refresh(
                PROFILE, avoid=[HISTORY_LINE]))
        drafts = [c for c in calls if c["context"].startswith("Outcome refresh")]
        assert len(drafts) == 4  # the draft plus three bounded corrections

    def test_the_endpoint_accepts_the_history_and_uses_it(
            self, api, monkeypatch):
        """Through the endpoint: the founder's sent history reaches
        the refresh, and a layer that rewords it is not what gets
        stored — the corrected layer is."""
        from models import RefreshOutcomesRequest
        profile = _profile(api, "Variety Outcomes", ["Trying to sleep"])
        reworded = _layer([
            ("Naming the feeling out loud in the night", "Voice entries"),
            ("Your own rhythms, visible at a glance", "Emotion check-ins"),
            ("Checking in even when words will not come", "Voice entries"),
        ], ["Seeing the pattern in your weeks", "Emotional clarity without hunting"])
        _stub_chat_by_context(monkeypatch, {
            "Outcome refresh": reworded,
            "Outcome refresh variety correction": CLEAN_LAYER,
            "Outcome coverage check": {},
        })
        out = _run(api.refresh_profile_outcomes(
            profile_id=profile["id"],
            payload=RefreshOutcomesRequest(avoid=[HISTORY_LINE]),
            user_id=ANON))
        outcomes = [s["outcome"] for s in out["outcome_statements"]]
        assert "Naming the feeling out loud in the night" not in outcomes
        assert "A word for the tight feeling before sleep" in outcomes
