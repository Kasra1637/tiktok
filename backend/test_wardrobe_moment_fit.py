"""The Moment drives the wardrobe (Kasra's order, Dec 14 2026).

His live case: he picked a Moment — attending his family's
funeral, a memorial in a public park — and the Wardrobe options
the app generated for him were a pink hoodie with leggings and
jeans with a T-shirt: clothing that ignores the moment
completely. His ruling: the picked Moment dictates the video's
physical scene, and the wardrobe must be generated relevant to
that moment — its setting and its cultural norms (a funeral
means black formal clothing) — in both Quick Hook and Full
Video alike.

Before this round the wardrobe refresh read the profile, the
angle, the current Location pick (Nov 29 2026) and the wearer
pick (Dec 8 2026) — never the Moment. The claims under test:

  * The resolved Moment reaches wardrobe generation as a binding
    input: the writer's prompt names it and holds every outfit
    to its setting and customs, and the standing relevance gate
    judges the set against it too — the Result-to-Moment gate's
    pattern (Dec 13 2026) carried to this seat through the gate
    this seat already runs. A convicted outfit is banned and
    re-asked inside the same generation, charged with the
    moment; exhaustion raises the standing plain failure, so a
    set the judge convicted never silently stands.
  * Kasra's exact case: with a funeral moment resolved, a
    pink-hoodie-class option cannot stand as a generated offer;
    the same under a park-memorial moment.
  * The endpoint resolves the moment per page: Quick Hook's
    carried pick wins; with none carried, the angle's own moment
    — the situation that leads Create's plan — resolves it, so
    both pages' wardrobe seats read the moment their surface
    stands on.
  * No moment resolved anywhere: the refresh behaves exactly as
    it did before this round — the writer's prompt and the
    judge's prompt byte-identical, the same call sequence.
  * The moment binds the wardrobe field only: a location
    refresh carrying one steers exactly as it did.
  * A judge that cannot speak leaves the set standing, the
    advisory stages' standing contract, moment or none.
"""

import asyncio
import importlib
import os
import sys
import tempfile
import uuid
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

ANON = "anonymous"

FUNERAL = "Attending my family's funeral, held in the park"
MEMORIAL = "A memorial gathering in the public park, family all around"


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


def _verdicts(*fits):
    return {"verdicts": [
        {"fits": fit, "reason": "" if fit else "does not fit this moment"}
        for fit in fits
    ]}


# A private voice-journal app (the relevance round's fixture):
# its people journal at home, at night — a profile whose own
# measures pass ordinary home clothing, so only the moment
# measure can convict the funeral set below.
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

FUNERAL_SET_BAD = ["Pink hoodie and leggings", "Black formal dress", "Jeans and a T-shirt"]
FUNERAL_SET_GOOD = ["Black formal dress", "Charcoal suit and tie", "Long dark coat"]


class TestWardrobeMomentGate:
    def test_the_funeral_case_a_pink_hoodie_cannot_stand(self, monkeypatch):
        """Kasra's exact case: under a funeral moment the judge
        convicts the pink hoodie and the jeans, the refresh
        re-asks inside the same call charged with the moment,
        and the standing set is dark formal wear without them."""
        import ai_service
        calls = _stub_chat_by_context(monkeypatch, {
            "Direction options": [
                {"options": FUNERAL_SET_BAD},
                {"options": FUNERAL_SET_GOOD},
            ],
            "Direction relevance check": [
                _verdicts(False, True, False),
                _verdicts(True, True, True),
            ],
        })
        out = _run(ai_service.refresh_direction_options(
            PROFILE, "wardrobe", [], moment=FUNERAL))
        assert out == FUNERAL_SET_GOOD
        assert "Pink hoodie and leggings" not in out
        # The writer's prompt names the moment and holds the
        # outfits to it.
        first_prompt = _calls(calls, "Direction options")[0]["prompt"]
        assert "THE MOMENT" in first_prompt
        assert FUNERAL in first_prompt
        # The judge's prompt names the moment as a measure.
        judge_prompt = _calls(calls, "Direction relevance check")[0]["prompt"]
        assert FUNERAL in judge_prompt
        assert "picked MOMENT" in judge_prompt
        # The re-ask bans the convicted outfits by name and
        # charges the replacements with the moment.
        reask = _calls(calls, "Direction options")[1]["prompt"]
        assert "Pink hoodie and leggings" in reask
        assert "Jeans and a T-shirt" in reask
        assert "must suit the picked moment" in reask
        assert FUNERAL in reask

    def test_the_park_memorial_case(self, monkeypatch):
        """The same binding under Kasra's other shape of the
        moment — a memorial in a public park: bright casual wear
        is convicted and replaced by sober formal clothing."""
        import ai_service
        calls = _stub_chat_by_context(monkeypatch, {
            "Direction options": [
                {"options": ["Bright pink sundress", "Black formal dress",
                             "White sneakers and shorts"]},
                {"options": FUNERAL_SET_GOOD},
            ],
            "Direction relevance check": [
                _verdicts(False, True, False),
                _verdicts(True, True, True),
            ],
        })
        out = _run(ai_service.refresh_direction_options(
            PROFILE, "wardrobe", [], moment=MEMORIAL))
        assert out == FUNERAL_SET_GOOD
        assert "Bright pink sundress" not in out
        judge_prompt = _calls(calls, "Direction relevance check")[0]["prompt"]
        assert MEMORIAL in judge_prompt

    def test_a_wholly_convicted_set_raises_like_a_wholly_unusable_one(
            self, monkeypatch):
        """Every outfit convicted on the first reply: the refresh
        raises the standing sentence instead of serving any of
        them."""
        import ai_service
        _stub_chat_by_context(monkeypatch, {
            "Direction options": [{"options": FUNERAL_SET_BAD}],
            "Direction relevance check": [_verdicts(False, False, False)],
        })
        with pytest.raises(RuntimeError, match="no usable options"):
            _run(ai_service.refresh_direction_options(
                PROFILE, "wardrobe", [], moment=FUNERAL))

    def test_exhaustion_raises_the_standing_plain_failure(self, monkeypatch):
        """One outfit convicted on every attempt: the bounded
        loop exhausts and raises — a set the judge convicted
        never silently stands."""
        import ai_service
        _stub_chat_by_context(monkeypatch, {
            "Direction options": [
                {"options": ["Pink hoodie and leggings", "Black formal dress",
                             "Charcoal suit and tie"]},
                {"options": ["Neon pink party dress", "Black formal dress",
                             "Charcoal suit and tie"]},
                {"options": ["Bright red cocktail dress", "Black formal dress",
                             "Charcoal suit and tie"]},
            ],
            "Direction relevance check": [
                _verdicts(False, True, True),
                _verdicts(False, True, True),
                _verdicts(False, True, True),
            ],
        })
        with pytest.raises(RuntimeError, match="could not produce three distinct options"):
            _run(ai_service.refresh_direction_options(
                PROFILE, "wardrobe", [], moment=FUNERAL))

    def test_a_silent_judge_leaves_the_set_standing(self, monkeypatch):
        """The advisory contract, moment standing or not: a judge
        that cannot speak never refuses a set."""
        import ai_service
        _stub_chat_by_context(monkeypatch, {
            "Direction options": [{"options": FUNERAL_SET_BAD}],
            "Direction relevance check": [{}],
        })
        out = _run(ai_service.refresh_direction_options(
            PROFILE, "wardrobe", [], moment=FUNERAL))
        assert out == FUNERAL_SET_BAD

    def test_no_moment_resolved_is_byte_identical(self, monkeypatch):
        """No moment anywhere: the writer's prompt, the judge's
        prompt and the call sequence are exactly what they were
        before this round — pinned by running the refresh with
        the moment argument omitted and with it empty and
        comparing every recorded call."""
        import ai_service
        replies = lambda: {
            "Direction options": [
                {"options": ["Soft rose knit sweater", "Loose cream linen blouse",
                             "Pale sage wrap cardigan"]},
            ],
            "Direction relevance check": [_verdicts(True, True, True)],
        }
        calls_omitted = _stub_chat_by_context(monkeypatch, replies())
        out_omitted = _run(ai_service.refresh_direction_options(PROFILE, "wardrobe", []))
        calls_empty = _stub_chat_by_context(monkeypatch, replies())
        out_empty = _run(ai_service.refresh_direction_options(
            PROFILE, "wardrobe", [], moment="  "))
        assert out_omitted == out_empty
        assert len(calls_omitted) == len(calls_empty) == 2
        for before, after in zip(calls_omitted, calls_empty):
            assert before["context"] == after["context"]
            assert before["prompt"] == after["prompt"]
        assert "THE MOMENT" not in calls_omitted[0]["prompt"]
        assert "picked MOMENT" not in calls_omitted[1]["prompt"]

    def test_the_moment_binds_the_wardrobe_field_only(self, monkeypatch):
        """A location refresh carrying a moment steers exactly as
        it did: no moment block in its prompt, no moment measure
        in its judge."""
        import ai_service
        calls = _stub_chat_by_context(monkeypatch, {
            "Direction options": [
                {"options": ["Bedside table", "Living room sofa", "Garden bench"]},
            ],
            "Direction relevance check": [_verdicts(True, True, True)],
        })
        out = _run(ai_service.refresh_direction_options(
            PROFILE, "location", [], moment=FUNERAL))
        assert out == ["Bedside table", "Living room sofa", "Garden bench"]
        assert "THE MOMENT" not in calls[0]["prompt"]
        assert "picked MOMENT" not in calls[1]["prompt"]


# ---------------------------------------------------------------
# The endpoint: the moment resolves per page
# ---------------------------------------------------------------

@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-wardrobe-moment-")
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


def _profile(api, name):
    from models import ApproveAppProfileRequest, BrandProfileCreateRequest
    profile = _run(api.create_brand(payload=BrandProfileCreateRequest(
        brand_name=name, app_category="Wellness",
        brand_description="Speak your journal entry instead of writing it.",
        target_audience="people too tired to write at night",
        core_features=["Voice entries", "Emotion check-ins"],
        usage_moments=[FUNERAL, "Trying to sleep while thoughts race"],
        outcome_statements=[{
            "outcome": "Clearing the day's thoughts out loud",
            "who_feels_it": "people too tired to write",
            "from_feature": "Voice entries",
            "how_it_helps": "Talking replaces writing the entry",
        }],
    ), user_id=ANON))
    _run(api.approve_app_profile(
        profile_id=profile["id"], payload=ApproveAppProfileRequest(), user_id=ANON))
    return profile


def _angle(api, profile_id, hook_promise):
    from models import now_iso
    angle_id = str(uuid.uuid4())
    _run(api._execute(
        "INSERT INTO content_angles (id, brand_profile_id, kind, label, "
        "target_audience, user_problem, hook_promise, created_at, user_id) "
        "VALUES (?, ?, 'problem_solution', 'At the memorial', 'Family', "
        "'Grief keeps ambushing me in public', ?, ?, ?)",
        (angle_id, profile_id, hook_promise, now_iso(), ANON),
    ))
    return angle_id


def _record_refresh(monkeypatch):
    import ai_service
    seen = {}

    async def fake_refresh(profile, field, avoid, angle, **kwargs):
        seen.update(kwargs)
        seen["field"] = field
        return list(FUNERAL_SET_GOOD)

    monkeypatch.setattr(ai_service, "refresh_direction_options", fake_refresh)
    return seen


class TestEndpointMomentResolution:
    def test_quick_hook_sends_its_picked_moment(self, api, monkeypatch):
        """Quick Hook's seat: the page carries its resolved
        Moment pick, and the refresh receives exactly it."""
        from models import RefreshDirectionOptionsRequest
        profile = _profile(api, "Wardrobe Moment Hook")
        seen = _record_refresh(monkeypatch)
        out = _run(api.refresh_profile_direction_options(
            profile["id"],
            RefreshDirectionOptionsRequest(field="wardrobe", moment=FUNERAL),
            ANON))
        assert out["options"] == FUNERAL_SET_GOOD
        assert seen["moment"] == FUNERAL

    def test_create_resolves_the_angles_own_moment(self, api, monkeypatch):
        """Full Video's seat: Create carries no Moment pick, so
        the endpoint resolves the angle's own moment — the same
        moment that leads the plan — from the angle it reads."""
        import angle_scene
        from models import RefreshDirectionOptionsRequest
        profile = _profile(api, "Wardrobe Moment Create")
        promise = "She stands in the park at her family's memorial, holding a folded programme"
        angle_id = _angle(api, profile["id"], promise)
        seen = _record_refresh(monkeypatch)
        _run(api.refresh_profile_direction_options(
            profile["id"],
            RefreshDirectionOptionsRequest(field="wardrobe", angle_id=angle_id),
            ANON))
        assert seen["moment"] == angle_scene.angle_moment({"hook_promise": promise})
        assert "memorial" in seen["moment"]

    def test_a_carried_pick_wins_over_the_angle(self, api, monkeypatch):
        """Both standing: the page's carried pick is the
        resolution — the angle's moment is only the fallback."""
        from models import RefreshDirectionOptionsRequest
        profile = _profile(api, "Wardrobe Moment Both")
        angle_id = _angle(api, profile["id"], "She films a workout in the gym at dawn")
        seen = _record_refresh(monkeypatch)
        _run(api.refresh_profile_direction_options(
            profile["id"],
            RefreshDirectionOptionsRequest(
                field="wardrobe", angle_id=angle_id, moment=MEMORIAL),
            ANON))
        assert seen["moment"] == MEMORIAL

    def test_no_moment_anywhere_resolves_to_nothing(self, api, monkeypatch):
        """No pick carried and no angle: the refresh receives no
        moment and the grounding is exactly as it was."""
        from models import RefreshDirectionOptionsRequest
        profile = _profile(api, "WardrobeMoment None")
        seen = _record_refresh(monkeypatch)
        _run(api.refresh_profile_direction_options(
            profile["id"],
            RefreshDirectionOptionsRequest(field="wardrobe"),
            ANON))
        assert seen["moment"] == ""

    def test_a_location_refresh_resolves_no_moment(self, api, monkeypatch):
        """The moment binds the wardrobe field only: a location
        refresh under the same payload resolves nothing."""
        from models import RefreshDirectionOptionsRequest
        profile = _profile(api, "WardrobeMoment Location")
        seen = _record_refresh(monkeypatch)
        _run(api.refresh_profile_direction_options(
            profile["id"],
            RefreshDirectionOptionsRequest(field="location", moment=FUNERAL),
            ANON))
        assert seen["moment"] == ""
