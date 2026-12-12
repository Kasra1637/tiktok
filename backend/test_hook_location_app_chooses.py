"""
Location "App chooses" and the Location–Moment sync (Kasra's
orders, Nov 30 2026, HookSnap only):

  * HookSnap's Location toggle always shows exactly four stops,
    with a new FIRST stop named exactly "App chooses" — a
    deliberate Location-only exception to the Nov 28 2026 App's
    choice removal. "App chooses" is the resting stop: a fresh
    project, and a stored project with no location pick, rest
    there. Create's Location gets none of this (no Moment there).
  * Under "App chooses" the location DERIVES from the picked
    Moment: the moment is the context. At hook generation the
    derivation is the hook call's own place — the model's
    judgment, grounded in that app's profile facts and written
    with the line and the moment in view; where no model place
    is in hand, the place is found deterministically from that
    app's own profile world — the direction options its
    profile offers — never hardcoded to any app or place list.
    The derived location feeds hook generation and the render
    scene exactly as a manual pick does, and it follows the
    Moment when the Moment changes.
  * A MANUAL pick syncs to the Moment too, in either pick
    order: the label carries the Moment's own time/situation
    qualifier ("Balcony chair" under "In bed at night…" reads
    "Balcony chair at night") and the render prompt's scene
    states the qualified location, so the video shows it. A
    moment with no clear time/situation leaves the place plain.
  * The RESOLVED location (derived or qualified) is what is
    stored on the project at hook generation and what the
    submit rebinds from the CURRENT pick state — the wardrobe
    rebind discipline: a Moment or Location re-pick after the
    hook was written reaches the render.

The raw pick rides its own column (hook_location_pick,
migration step 17) like hook_moment beside it: the resolved
place cannot carry the pick, because a Moment change must
re-resolve from the pick the founder actually made.

UPDATE (Kasra's order, Dec 8 2026, evening): the Moment
drives the location ALONE. HookSnap's Location toggle is
removed from the page, and the pick is retired at every seat
that consumed it: a stored hook_location_pick — a manual
place, the "App chooses" sentinel, a legacy row's place read
as a pick — is IGNORED at resolution and at the submit
rebind, and the page no longer writes it. What resolves is
the Moment's own named place when it names one, else exactly
the app's-choice path above (the hook call's place at
generation, the deterministic derivation otherwise), and the
resolver reports "App chooses" for every project. The manual
pick's sync bullet above and the pick-return assertions the
Dec 8 order left standing are superseded; the tests below
were amended to say so where they stood. The column itself
still stores and reads back (TestLocationPickStorage) — that
is stored data, not a resolution.
"""
import asyncio
import importlib
import json
import os
import sys
import tempfile
import uuid
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

ANON = "anonymous"
HOOK = "I'm trying to clear my head before bed but my thoughts race."
assert len(HOOK.split()) == 12  # exactly the 5-second budget (ADR 0238)

APP_CHOOSES = "App chooses"
NIGHT_MOMENT = "In bed at night and can't name what I felt"
PLAIN_MOMENT = "Waking up with a tight chest"
TRAIN_MOMENT = "On the train home after a long shift"

PROFILE = {
    "brand_name": "Vocolens",
    "app_category": "Wellness",
    "brand_description": "Speak your journal entry instead of writing it.",
    "core_features": ["Voice entries", "Emotion check-ins"],
    "primary_use_cases": ["Winding down after work"],
    "problems_solved": ["Thoughts race at night"],
    "desired_outcomes": ["Clearing the day's thoughts out loud"],
    "outcome_statements": [{
        "outcome": "Clearing the day's thoughts out loud",
        "from_feature": "Voice entries",
    }],
    "usage_moments": [NIGHT_MOMENT, PLAIN_MOMENT, TRAIN_MOMENT],
}
# The wellness group's offered locations (template_library):
# Garden bench, Living room, Home balcony, Home desk.

# The Moment's named place (Kasra's order, Dec 8 2026): a Moment
# that NAMES a concrete place hands the scene that place, over
# both the Location pick and the derivation. His case, verbatim
# from his photo: the kitchen moment beside an "App chooses"
# Location — "it already said kitchen".
KITCHEN_MOMENT = "I'm in the kitchen before anyone wakes and feel blank"
MEETING_MOMENT = "I feel blank after the meeting"
AWAKE_NIGHT_MOMENT = "Lying awake at night, thoughts racing"
DESK_MOMENT = "At my desk, overwhelmed by the inbox"
PROFILE_NAMED = {
    **PROFILE,
    "usage_moments": [
        KITCHEN_MOMENT, MEETING_MOMENT, AWAKE_NIGHT_MOMENT,
        TRAIN_MOMENT, DESK_MOMENT,
    ],
}


@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-location-")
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


def _run(coro):
    return asyncio.run(coro)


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
        profile_id=profile["id"], payload=ApproveAppProfileRequest(), user_id=ANON))
    return profile


def _hook_cta(api, name, moments=(NIGHT_MOMENT, PLAIN_MOMENT, TRAIN_MOMENT)):
    from models import CreateHookCtaProjectRequest
    profile = _profile(api, name, moments)
    project = _run(api.create_hook_cta_project(payload=CreateHookCtaProjectRequest(
        brand_profile_id=profile["id"],
    ), user_id=ANON))
    return project, profile


def _patch(api, project_id, **fields):
    from models import UpdateStudioProjectRequest
    return _run(api.update_studio_project(
        project_id, UpdateStudioProjectRequest(**fields), ANON))


def _hook_reply(**overrides):
    reply = {
        "hook_line": HOOK,
        "hook_action": "Jerks upright in her chair, both hands flying up as the thought lands.",
        "closing_action": "Leans in, eyebrows up, holding the look straight at the camera.",
        "location": "A quiet bedroom in the evening",
    }
    reply.update(overrides)
    return reply


def _write_hook(api, project_id, monkeypatch):
    from models import GenerateHookLineRequest

    async def fake_hook_line(project, profile):
        return _hook_reply()

    monkeypatch.setattr(api.ai_service, "generate_hook_line", fake_hook_line)
    return _run(api.generate_hook_cta_hook(
        project_id, GenerateHookLineRequest(), ANON))


def _stored_scene(api, project_id):
    row = _run(api._fetch_one(
        "SELECT strategy FROM studio_projects WHERE id = ?", (project_id,)))
    strategy = row["strategy"]
    if isinstance(strategy, str):
        strategy = json.loads(strategy)
    return strategy["scene"]


def _attach_face(api, project):
    from models import now_iso
    face = Path(tempfile.mkdtemp(prefix="tiktok-location-face-")) / "face.png"
    face.write_bytes(bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
        "0000000d49444154789c626001000000ffff0300000600055d3866680000000049454e44ae426082"))
    asset_id = str(uuid.uuid4())
    now = now_iso()
    _run(api._execute(
        "INSERT INTO assets (id, brand_profile_id, kind, name, file_path, label,"
        " created_at, updated_at, user_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (asset_id, project["brand_profile_id"], "character_reference",
         "Founder face", str(face), "Founder face", now, now, ANON)))
    assets = [{"asset_id": asset_id, "kind": "character_reference",
               "label": "Founder face", "file_path": str(face)}]
    _run(api._execute(
        "UPDATE studio_projects SET assets = ? WHERE id = ?",
        (json.dumps(assets), project["id"])))
    return assets


def _mock_submit(api, monkeypatch):
    calls = []

    async def fake_generate_video(**kwargs):
        calls.append(kwargs)
        return {"id": f"job-{len(calls)}", "status": "queued",
                "usage": {"cost": 0.05}}

    monkeypatch.setattr(api, "generate_video", fake_generate_video)
    return calls


def _silence_poster(api, monkeypatch):
    async def no_poster(background_tasks, generation_id, user_id):
        return None

    monkeypatch.setattr(api, "_schedule_poster", no_poster)


# ------------------------------------------------------ the qualifier

class TestMomentQualifier:
    def test_the_night_qualifier_comes_from_the_moments_own_words(self):
        """Kasra's example: "In bed at night and can't name what
        I felt" carries "at night" — the qualifier is the moment's
        own phrase, never invented."""
        import ai_service
        assert ai_service.moment_location_qualifier(NIGHT_MOMENT) == "at night"

    def test_other_times_of_day_extract_the_same_way(self):
        import ai_service
        assert ai_service.moment_location_qualifier(
            "First thing in the morning, head already loud") == "in the morning"
        assert ai_service.moment_location_qualifier(
            "On the couch in the evening, too tired to move") == "in the evening"
        assert ai_service.moment_location_qualifier(
            "At my desk after lunch, mind drifting") == "after lunch"
        assert ai_service.moment_location_qualifier(
            "Lying in bed before sleep, thoughts racing") == "before sleep"

    def test_tonight_and_bare_time_words_extract_too(self):
        """The same extraction for the moment's other common
        time words: "tonight" rides as itself, a bare "morning"
        or "at lunch" states its phrase the way it will ride."""
        import ai_service
        assert ai_service.moment_location_qualifier(
            "Heavy chest tonight, racing for a name") == "tonight"
        assert ai_service.moment_location_qualifier(
            "This morning, before the house wakes") == "in the morning"
        assert ai_service.moment_location_qualifier(
            "At lunch, jaw still sore from masking") == "at lunch"
        assert ai_service.qualify_location(
            "Balcony chair", "Heavy chest tonight, racing for a name",
        ) == "Balcony chair tonight"

    def test_a_legacy_place_with_a_qualifier_no_longer_reads_as_a_pick(self):
        """Was "a legacy place with a qualifier recovers its
        bare pick": a row whose stored place already carries a
        qualifier used to resolve from its BARE place through
        the pick's legacy fallback. The pick is retired (Dec 8
        2026, evening), so the location column reads as no
        pick at the resolution seat: a place-less moment
        derives, and the stored qualified place is neither
        recovered nor stacked. The never-stacked discipline
        itself survives where it now lives — the submit
        rebind's re-qualification of the frozen place
        (TestRebindDerivedLocation)."""
        import ai_service
        pick, resolved = ai_service.resolve_hook_location(
            {"location": "Balcony chair at night",
             "hook_moment": PLAIN_MOMENT}, PROFILE)
        assert pick == APP_CHOOSES
        assert resolved == "Living room"

    def test_a_moment_with_no_time_or_situation_yields_no_qualifier(self):
        import ai_service
        assert ai_service.moment_location_qualifier(PLAIN_MOMENT) == ""
        assert ai_service.moment_location_qualifier("") == ""
        assert ai_service.moment_location_qualifier(None) == ""

    def test_qualifying_a_place_appends_the_moments_phrase(self):
        """Kasra's example end to end: Balcony chair under the
        night moment reads "Balcony chair at night"."""
        import ai_service
        assert ai_service.qualify_location(
            "Balcony chair", NIGHT_MOMENT) == "Balcony chair at night"
        assert ai_service.qualify_location(
            "Park bench", NIGHT_MOMENT) == "Park bench at night"

    def test_a_plain_moment_leaves_the_place_plain(self):
        import ai_service
        assert ai_service.qualify_location(
            "Balcony chair", PLAIN_MOMENT) == "Balcony chair"

    def test_a_place_already_carrying_the_phrase_is_not_doubled(self):
        import ai_service
        assert ai_service.qualify_location(
            "Balcony chair at night", NIGHT_MOMENT) == "Balcony chair at night"


# ------------------------------------------- the Moment's named place

class TestMomentNamedPlace:
    """The extraction (Kasra's order, Dec 8 2026): a read of the
    Moment's own text that returns the place it NAMES — a
    concrete place stated in a locative frame — or nothing.
    The set is closed: an abstract phrase names no place, and
    an implication is not a naming."""

    def test_kasras_kitchen_case(self):
        import ai_service
        assert ai_service.moment_named_place(KITCHEN_MOMENT) == "Kitchen"

    def test_the_named_place_variants(self):
        import ai_service
        cases = {
            DESK_MOMENT: "Desk",
            TRAIN_MOMENT: "Train",
            NIGHT_MOMENT: "Bed",
            "On the couch in the evening, too tired to move": "Couch",
            "At the park, trying to clear my head": "Park",
            "In the shower, rehearsing what to say": "Shower",
        }
        for moment, place in cases.items():
            assert ai_service.moment_named_place(moment) == place, moment

    def test_compounds_and_the_moments_own_word(self):
        """A compound names its whole place, and the label keeps
        the Moment's own word for it: a sofa moment reads Sofa,
        not a synonym the moment never said."""
        import ai_service
        assert ai_service.moment_named_place(
            "At the kitchen table, mail everywhere") == "Kitchen table"
        assert ai_service.moment_named_place(
            "Sitting in the living room, blank") == "Living room"
        assert ai_service.moment_named_place(
            "On the sofa in the evening, too tired to move") == "Sofa"

    def test_the_first_place_named_wins(self):
        """A moment naming two places opens in the first: the
        extraction reads the text in its own order, not the
        vocabulary's."""
        import ai_service
        assert ai_service.moment_named_place(
            "On the train home, thinking of the kitchen") == "Train"

    def test_abstract_phrases_name_no_place(self):
        """The false-positive pins: "in my head", "in a loop",
        "in this feeling", "in a fog" are situations, not
        places — the closed set extracts nothing from them."""
        import ai_service
        for moment in (
            "Stuck in my head again",
            "Going in a loop all morning",
            "Lost in this feeling",
            "In a fog since breakfast",
        ):
            assert ai_service.moment_named_place(moment) == "", moment

    def test_an_implication_is_not_a_naming(self):
        """Brushing your teeth happens in a bathroom, but the
        moment names no place — nothing extracts."""
        import ai_service
        assert ai_service.moment_named_place("I'm brushing my teeth") == ""

    def test_placeless_moments_extract_nothing(self):
        import ai_service
        for moment in (
            MEETING_MOMENT,
            PLAIN_MOMENT,
            AWAKE_NIGHT_MOMENT,
            "Trying to sleep while thoughts race",
            # A time anchor, not a locative frame: "before bed"
            # is the qualifier vocabulary's phrase, and the bed
            # in it is a time, not the scene's place.
            "Before bed, thoughts racing",
            "",
            None,
        ):
            assert ai_service.moment_named_place(moment) == "", moment


# ------------------------------------------------------ the derivation

class TestDeriveLocationForMoment:
    def test_a_night_moment_derives_an_indoor_place_from_the_profile(self):
        """Under "App chooses" the place comes from the app's own
        offered locations: a night moment lands indoors (the
        wellness offer's first indoor place, Living room), never
        on the outdoor bench or balcony."""
        import ai_service
        assert ai_service.derive_location_for_moment(
            PROFILE, NIGHT_MOMENT) == "Living room"

    def test_the_derivation_follows_the_moment(self):
        """A different moment derives a different place: the
        train-home moment pulls outdoors and names home, so the
        offer's Home balcony stands — what matters is that the
        resolved location MOVES with the moment."""
        import ai_service
        night = ai_service.derive_location_for_moment(PROFILE, NIGHT_MOMENT)
        train = ai_service.derive_location_for_moment(PROFILE, TRAIN_MOMENT)
        assert night != train

    def test_a_moment_naming_a_place_word_prefers_that_place(self):
        """Word overlap with the moment's own text wins: a moment
        at the desk derives the desk the profile offers."""
        import ai_service
        assert ai_service.derive_location_for_moment(
            PROFILE, "At my desk, overwhelmed by the inbox") == "Home desk"

    def test_another_apps_world_derives_from_its_own_offer(self):
        """Nothing is hardcoded: a finance-shaped profile (its
        group offers Home office / Kitchen table / Living room /
        Cafe table) derives from ITS list."""
        import ai_service
        finance = {**PROFILE, "app_category": "Finance",
                   "brand_description": "Budgeting for freelancers.",
                   "core_features": ["Expense tracking"]}
        place = ai_service.derive_location_for_moment(finance, NIGHT_MOMENT)
        assert place in ("Home office", "Kitchen table", "Living room", "Cafe table")


# -------------------------------------------------------- the resolver

class TestResolveHookLocation:
    def test_app_chooses_resolves_to_the_derived_qualified_place(self):
        """Superseded in part by Kasra's Dec 8 2026 order: the
        standing night moment NAMES its place ("In bed…"), so
        the Moment's place is what resolves. The derivation this
        test was named for now governs only moments naming no
        place (TestDeriveLocationForMoment, TestMomentPlaceWins)."""
        import ai_service
        pick, resolved = ai_service.resolve_hook_location(
            {"hook_location_pick": APP_CHOOSES, "hook_moment": NIGHT_MOMENT},
            PROFILE)
        assert pick == APP_CHOOSES
        assert resolved == "Bed at night"

    def test_no_pick_stored_rests_on_app_chooses(self):
        """The resting stop: a project with no location pick and
        no legacy place resolves as "App chooses" — under the
        Dec 8 order the night moment's own named place is what
        that resolution carries."""
        import ai_service
        pick, resolved = ai_service.resolve_hook_location(
            {"hook_moment": NIGHT_MOMENT}, PROFILE)
        assert pick == APP_CHOOSES
        assert resolved == "Bed at night"

    def test_a_stored_manual_pick_is_ignored_under_a_naming_moment(self):
        """Was "a manual pick yields to the Moment's named
        place" (itself the Dec 8 2026 supersession of the Dec 5
        composition): under Kasra's Dec 8 2026 evening order
        the pick is retired whole — the moment names the bed,
        the bed is the place, and the resolution no longer
        returns the stored pick at all: it reports the app's
        choice, the only pick the page can stand on now."""
        import ai_service
        pick, resolved = ai_service.resolve_hook_location(
            {"hook_location_pick": "Balcony chair",
             "hook_moment": NIGHT_MOMENT}, PROFILE)
        assert pick == APP_CHOOSES
        assert resolved == "Bed at night"

    def test_a_stored_manual_pick_is_ignored_under_a_plain_moment(self):
        """Was "a manual pick under a plain moment stands
        plain": the pick is dead on HookSnap (Dec 8 2026,
        evening), so a place-less moment over a stored manual
        pick resolves exactly as the app's choice resolves —
        the derivation from the profile's offered places —
        never the stored place."""
        import ai_service
        pick, resolved = ai_service.resolve_hook_location(
            {"hook_location_pick": "Balcony chair",
             "hook_moment": PLAIN_MOMENT}, PROFILE)
        assert pick == APP_CHOOSES
        assert resolved == "Living room"
        assert resolved != "Balcony chair"

    def test_a_legacy_rows_place_no_longer_reads_as_a_pick(self):
        """Was "a legacy row's place is its manual pick": rows
        from before the pick column carry their place in the
        location column, and that place used to read as the
        founder's pick. The pick is retired (Dec 8 2026,
        evening), so the column no longer reads as a pick at
        this seat either: a naming moment resolves to its own
        place, and a place-less one to the derivation — the
        row's stored place is neither."""
        import ai_service
        pick, resolved = ai_service.resolve_hook_location(
            {"location": "Park bench", "hook_moment": NIGHT_MOMENT}, PROFILE)
        assert pick == APP_CHOOSES
        assert resolved == "Bed at night"
        pick, resolved = ai_service.resolve_hook_location(
            {"location": "Park bench", "hook_moment": PLAIN_MOMENT}, PROFILE)
        assert pick == APP_CHOOSES
        assert resolved == "Living room"

    def test_a_model_place_yields_to_the_moments_named_place(self):
        """Was "a model place wins over the offer list": the
        model's place still beats the offer list, but under
        Kasra's Dec 8 2026 order the Moment's own named place
        beats them both — two places at once is the conflict
        being fixed, whoever the second one came from. The
        model-place doctrine stands for place-less moments
        (TestMomentPlaceWins)."""
        import ai_service
        pick, resolved = ai_service.resolve_hook_location(
            {"hook_location_pick": APP_CHOOSES, "hook_moment": NIGHT_MOMENT},
            PROFILE, model_location="A quiet bedroom in the evening")
        assert pick == APP_CHOOSES
        assert resolved == "Bed at night"

    def test_the_derivation_follows_a_moment_change(self):
        """Same pick ("App chooses"), new moment: the resolved
        location follows — the sync recomputes from the current
        pick state, never from a frozen place. Under the Dec 8
        order both standing moments name their places, so the
        follow is place to place."""
        import ai_service
        project = {"hook_location_pick": APP_CHOOSES,
                   "hook_moment": NIGHT_MOMENT}
        _p, before = ai_service.resolve_hook_location(project, PROFILE)
        project["hook_moment"] = TRAIN_MOMENT
        _p, after = ai_service.resolve_hook_location(project, PROFILE)
        assert before == "Bed at night"
        assert after == "Train"


# ------------------------------------- the Moment's place wins (Dec 8)

class TestMomentPlaceWins:
    """Kasra's order (Dec 8 2026): when the Moment names a
    place, THAT is the scene's place — for a specific pick and
    for "App chooses" alike. The stored pick is never
    rewritten; the override is derived at resolution time, so
    changing the Moment changes the place, and a place-less
    Moment restores the pick's rule untouched.

    Kasra's evening order the same day retired the pick
    itself: the override below is now the whole law — a
    place-less Moment no longer restores any pick's rule, it
    resolves by the app's choice, and the resolver reports
    "App chooses" whatever is stored. The tests that pinned
    the pick's return or restoration were amended to say so."""

    def test_kasras_case_under_app_chooses(self):
        import ai_service
        project = {"hook_moment": KITCHEN_MOMENT,
                   "hook_location_pick": "App chooses"}
        assert ai_service.resolve_hook_location(
            project, PROFILE_NAMED) == ("App chooses", "Kitchen")

    def test_kasras_case_under_a_conflicting_pick(self):
        import ai_service
        project = {"hook_moment": KITCHEN_MOMENT,
                   "hook_location_pick": "Balcony chair"}
        pick, resolved = ai_service.resolve_hook_location(
            project, PROFILE_NAMED)
        # The scene's place is the kitchen. Under the evening
        # order the stored pick is not returned either: the
        # resolution reports the app's choice — the pick is
        # retired, not merely outvoted. (Before the order this
        # test pinned the pick coming back raw.)
        assert resolved == "Kitchen"
        assert pick == APP_CHOOSES

    def test_kasras_case_with_a_stored_park_pick_and_with_none(self):
        """Kasra's exact case, his evening order's terms: the
        kitchen moment resolves to the qualified Kitchen with
        a stored pick of "Park" standing on the row, and with
        no pick stored at all — the stored pick moves nothing
        either way."""
        import ai_service
        project = {"hook_moment": KITCHEN_MOMENT,
                   "hook_location_pick": "Park"}
        assert ai_service.resolve_hook_location(
            project, PROFILE_NAMED) == (APP_CHOOSES, "Kitchen")
        project = {"hook_moment": KITCHEN_MOMENT}
        assert ai_service.resolve_hook_location(
            project, PROFILE_NAMED) == (APP_CHOOSES, "Kitchen")

    def test_the_moments_place_beats_the_model_place(self):
        """The hook call's own place for the moment yields too:
        two places at once is the conflict being fixed, whoever
        the second one came from."""
        import ai_service
        project = {"hook_moment": KITCHEN_MOMENT,
                   "hook_location_pick": "App chooses"}
        _pick, resolved = ai_service.resolve_hook_location(
            project, PROFILE_NAMED,
            model_location="A quiet bedroom in the evening")
        assert resolved == "Kitchen"

    def test_the_time_phrase_rides_on_the_named_place(self):
        """qualify_location still applies on top: a kitchen
        moment in the morning reads as the kitchen with its
        time phrase."""
        import ai_service
        moment = "In the kitchen in the morning, before anyone wakes"
        profile = {**PROFILE_NAMED, "usage_moments": [moment]}
        project = {"hook_moment": moment,
                   "hook_location_pick": "App chooses"}
        assert ai_service.resolve_hook_location(
            project, profile) == ("App chooses", "Kitchen in the morning")

    def test_changing_the_moment_changes_the_place(self):
        import ai_service
        # The two moments exercised stand in the pick's offered
        # set (Kasra's universal three cap, Dec 11 2026): a
        # moment past the standing three is not the pick's to
        # resolve, and the resolver heals to the first standing
        # moment — PROFILE_NAMED's train moment stands fourth
        # there, so this test's profile carries the pair alone.
        profile = {**PROFILE_NAMED,
                   "usage_moments": [KITCHEN_MOMENT, TRAIN_MOMENT]}
        project = {"hook_moment": KITCHEN_MOMENT,
                   "hook_location_pick": "App chooses"}
        assert ai_service.resolve_hook_location(
            project, profile)[1] == "Kitchen"
        project["hook_moment"] = TRAIN_MOMENT
        assert ai_service.resolve_hook_location(
            project, profile)[1] == "Train"

    def test_a_placeless_moment_ignores_the_stored_pick(self):
        """Was "a place-less moment restores the pick exactly":
        under the evening order there is no pick to restore.
        A place-less moment resolves by the app's choice — the
        standing derivation (the meeting moment carries no
        time phrase, so the place stands unqualified) — and
        the answer is the same whatever is stored: a manual
        place, the sentinel, or nothing."""
        import ai_service
        for stored in ("Park", "Balcony chair", APP_CHOOSES, None):
            project = {"hook_moment": MEETING_MOMENT}
            if stored is not None:
                project["hook_location_pick"] = stored
            assert ai_service.resolve_hook_location(
                project, PROFILE_NAMED) == (APP_CHOOSES, "Garden bench"), stored

    def test_the_qualifier_still_composes_for_a_placeless_moment(self):
        """The composition the Dec 5 round pinned survives on
        the moments it was pinned for — ones naming no place.
        Its carrier changed under the evening order: the
        qualifier now composes on the DERIVED place (the
        night moment derives the offer's indoor room), never
        on a stored pick."""
        import ai_service
        project = {"hook_moment": AWAKE_NIGHT_MOMENT,
                   "hook_location_pick": "Balcony chair"}
        assert ai_service.resolve_hook_location(
            project, PROFILE_NAMED) == (
                APP_CHOOSES, "Living room at night")

    def test_the_model_place_still_wins_when_no_place_is_named(self):
        """The Dec 5 doctrine stands where the Moment names no
        place: the hook call's place beats the offer list."""
        import ai_service
        project = {"hook_moment": AWAKE_NIGHT_MOMENT,
                   "hook_location_pick": "App chooses"}
        assert ai_service.resolve_hook_location(
            project, PROFILE_NAMED,
            model_location="A quiet bedroom in the evening",
        ) == ("App chooses", "A quiet bedroom at night")


# ------------------------------------------------- the submit rebind

class TestRebindDerivedLocation:
    def test_the_frozen_place_stands_while_its_moment_stands(self):
        """The derived place carries the model's judgment from
        hook generation: with the moment unchanged, the submit
        rebind keeps it verbatim — it does not fall back to the
        offered list's place. The fixture moved to a place-less
        moment under Kasra's Dec 8 2026 order: the night moment
        names the bed, and a named place now wins at the rebind
        too (pinned just below)."""
        import ai_service
        scene = {"location": "A quiet bedroom",
                 "moment": PLAIN_MOMENT}
        out = ai_service.rebind_derived_location(
            {"hook_location_pick": APP_CHOOSES, "hook_moment": PLAIN_MOMENT},
            PROFILE, scene)
        assert out == "A quiet bedroom"

    def test_a_moment_change_requalifies_the_frozen_place(self):
        import ai_service
        scene = {"location": "A quiet bedroom at night",
                 "moment": NIGHT_MOMENT}
        out = ai_service.rebind_derived_location(
            {"hook_location_pick": APP_CHOOSES, "hook_moment": PLAIN_MOMENT},
            PROFILE, scene)
        assert out == "A quiet bedroom"

    def test_no_frozen_place_falls_back_to_the_resolution(self):
        import ai_service
        out = ai_service.rebind_derived_location(
            {"hook_location_pick": APP_CHOOSES, "hook_moment": NIGHT_MOMENT},
            PROFILE, {})
        # The resolution the fallback reaches now carries the
        # moment's own named place (Dec 8 2026 order).
        assert out == "Bed at night"

    def test_the_frozen_place_yields_to_the_moments_named_place(self):
        """The submit seat of the Dec 8 2026 order: a strategy
        frozen under the night moment carries a model's
        bedroom, but the standing moment names the bed — the
        render's place is the bed, not the frozen room."""
        import ai_service
        scene = {"location": "A quiet bedroom at night",
                 "moment": NIGHT_MOMENT}
        out = ai_service.rebind_derived_location(
            {"hook_location_pick": APP_CHOOSES, "hook_moment": NIGHT_MOMENT},
            PROFILE, scene)
        assert out == "Bed at night"

    def test_a_moment_change_to_a_place_naming_moment_moves_the_rebind(self):
        """The frozen discipline governs place-less moments; a
        change to a moment naming its own place moves the
        render's place to that place."""
        import ai_service
        # The train moment stands in this profile's offered set
        # (Kasra's universal three cap, Dec 11 2026) — in
        # PROFILE_NAMED it stands fourth, past the cap, where
        # the resolver would heal it to the first standing
        # moment before the rebind ever read it.
        profile = {**PROFILE_NAMED,
                   "usage_moments": [KITCHEN_MOMENT, TRAIN_MOMENT]}
        scene = {"location": "Kitchen", "moment": KITCHEN_MOMENT}
        out = ai_service.rebind_derived_location(
            {"hook_location_pick": APP_CHOOSES,
             "hook_moment": TRAIN_MOMENT},
            profile, scene)
        assert out == "Train"

    def test_a_stored_pick_is_never_consulted_at_the_rebind(self):
        """Kasra's evening order at the submit seat: a stored
        manual pick ("Park") standing on the row moves nothing
        — a Moment change to a place-less Moment re-qualifies
        the frozen place exactly as it does under the app's
        choice, and with no frozen place the fallback
        resolution derives, never landing on the stored pick."""
        import ai_service
        scene = {"location": "A quiet bedroom at night",
                 "moment": NIGHT_MOMENT}
        out = ai_service.rebind_derived_location(
            {"hook_location_pick": "Park", "hook_moment": PLAIN_MOMENT},
            PROFILE, scene)
        assert out == "A quiet bedroom"
        out = ai_service.rebind_derived_location(
            {"hook_location_pick": "Park", "hook_moment": MEETING_MOMENT},
            PROFILE_NAMED, {})
        assert out == "Garden bench"
        assert out != "Park"


# ----------------------------------------------------------- storage

class TestLocationPickStorage:
    def test_the_migration_step_is_seventeen(self):
        import schema
        # Step 17 is this round's step; it is pinned by presence,
        # not by lastness — step 18 (the demo backdrop picks,
        # Dec 2 2026) stands after it now.
        steps = {step[0]: step[1] for step in schema.MIGRATION_STEPS}
        assert steps[17] == "project hook location pick"

    def test_app_chooses_saves_and_reads_back(self, api):
        """The stored sentinel survives reads on HookSnap — it is
        a real pick now (the Nov 29 removal's heals apply to the
        OTHER toggles, not to this one)."""
        project, _profile = _hook_cta(api, "Location Sentinel Stores")
        out = _patch(api, project["id"], hook_location_pick=APP_CHOOSES)
        assert out["hook_location_pick"] == APP_CHOOSES
        fresh = _run(api.get_studio_project(project["id"], ANON))
        assert fresh["hook_location_pick"] == APP_CHOOSES

    def test_a_manual_pick_saves_and_reads_back(self, api):
        project, _profile = _hook_cta(api, "Location Manual Stores")
        out = _patch(api, project["id"], hook_location_pick="Balcony chair")
        assert out["hook_location_pick"] == "Balcony chair"

    def test_an_empty_pick_clears_a_stored_one(self, api):
        project, _profile = _hook_cta(api, "Location Pick Clears")
        _patch(api, project["id"], hook_location_pick=APP_CHOOSES)
        out = _patch(api, project["id"], hook_location_pick="")
        assert out["hook_location_pick"] == ""

    def test_a_fresh_project_reads_with_no_pick_stored(self, api):
        """Storage rests empty; the "App chooses" rest is a
        resolution, not a stored value — the read reports what
        is stored, like hook_moment."""
        project, _profile = _hook_cta(api, "Location Fresh")
        assert project["hook_location_pick"] == ""

    def test_the_pick_never_bumps_the_script_version(self, api):
        project, _profile = _hook_cta(api, "Location No Version")
        out = _patch(api, project["id"], hook_location_pick=APP_CHOOSES)
        assert out["script_version"] == project["script_version"]


# ------------------------------------------------- generation + submit

class TestResolvedLocationEndToEnd:
    def test_app_chooses_freezes_the_derived_place_into_the_scene(
            self, api, monkeypatch):
        """Order 2 end to end: moment picked first, then "App
        chooses" — the hook generation's scene location is the
        resolved place. Under Kasra's Dec 8 2026 order that is
        the night moment's own named place ("In bed…" → the
        bed, qualified "…at night"), not the hook call's place
        this test pinned before the order. The project row
        stores the resolved location while the pick column
        keeps the pick."""
        project, _profile = _hook_cta(api, "Location Derives")
        _patch(api, project["id"], hook_moment=NIGHT_MOMENT)
        _patch(api, project["id"], hook_location_pick=APP_CHOOSES)
        _write_hook(api, project["id"], monkeypatch)
        assert _stored_scene(api, project["id"])["location"] == "Bed at night"
        fresh = _run(api.get_studio_project(project["id"], ANON))
        assert fresh["location"] == "Bed at night"
        assert fresh["hook_location_pick"] == APP_CHOOSES

    def test_a_manual_pick_syncs_in_either_pick_order(
            self, api, monkeypatch):
        """Order 3: location-then-moment and moment-then-location
        land on the same resolved location — the sync recomputes
        on either pick changing. Under the Dec 8 2026 order the
        night moment names the bed, so both orders land on the
        Moment's place; the pick stored on each row is still
        the founder's "Balcony chair"."""
        first, _p = _hook_cta(api, "Location Then Moment")
        _patch(api, first["id"], hook_location_pick="Balcony chair")
        _patch(api, first["id"], hook_moment=NIGHT_MOMENT)
        _write_hook(api, first["id"], monkeypatch)
        assert _stored_scene(api, first["id"])["location"] == "Bed at night"

        second, _p = _hook_cta(api, "Moment Then Location")
        _patch(api, second["id"], hook_moment=NIGHT_MOMENT)
        _patch(api, second["id"], hook_location_pick="Balcony chair")
        _write_hook(api, second["id"], monkeypatch)
        assert _stored_scene(api, second["id"])["location"] == "Bed at night"

    def test_a_moment_change_after_generation_reaches_the_render(
            self, api, monkeypatch):
        """The rebind: the hook was written under "App chooses" +
        the night moment (the Moment's place, "Bed at night");
        the founder then changes the Moment to Kasra's kitchen
        moment, and the submit's scene carries the NEW moment's
        named place — changing the Moment changes the place
        (Kasra's Dec 8 2026 order). The frozen-place requalify
        this test pinned before the order still governs
        place-less moments (TestRebindDerivedLocation). The
        train moment's change is pinned at the resolver and
        rebind seats (TestResolveHookLocation,
        TestRebindDerivedLocation): the prompt's WHERE line is
        not its carrier — the codebase's place vocabulary reads
        a bare vehicle word as no place, a property older than
        this round and shared with every producer of a bare
        "Train", so the scene lock is what states it there."""
        from models import GenerateHookRequest
        project, _profile = _hook_cta(
            api, "Location Rebind",
            moments=(NIGHT_MOMENT, KITCHEN_MOMENT))
        _patch(api, project["id"], hook_moment=NIGHT_MOMENT)
        _patch(api, project["id"], hook_location_pick=APP_CHOOSES)
        _write_hook(api, project["id"], monkeypatch)
        assert _stored_scene(api, project["id"])["location"] == "Bed at night"
        _patch(api, project["id"], hook_moment=KITCHEN_MOMENT)
        _attach_face(api, project)
        calls = _mock_submit(api, monkeypatch)
        _silence_poster(api, monkeypatch)
        _run(api.generate_hook_cta(
            project["id"], GenerateHookRequest(), ANON))
        prompt = calls[0]["prompt"]
        assert "Kitchen" in prompt
        assert "Bed at night" not in prompt

    def test_a_location_repick_after_generation_no_longer_reaches_the_render(
            self, api, monkeypatch):
        """Was "a Location re-pick after generation reaches the
        render": Kasra's Dec 8 2026 evening order retired the
        pick — the page's toggle is gone, and a stored pick
        written after generation (the PATCH still stores it;
        storage is not a resolution) is ignored at the submit
        rebind. The place the Moment drove at generation
        stands in the render while its Moment stands."""
        from models import GenerateHookRequest
        project, _profile = _hook_cta(api, "Location Repick")
        _patch(api, project["id"], hook_moment=PLAIN_MOMENT)
        _patch(api, project["id"], hook_location_pick=APP_CHOOSES)
        _write_hook(api, project["id"], monkeypatch)
        assert _stored_scene(api, project["id"])["location"] == "A quiet bedroom"
        _patch(api, project["id"], hook_location_pick="Home desk")
        _attach_face(api, project)
        calls = _mock_submit(api, monkeypatch)
        _silence_poster(api, monkeypatch)
        _run(api.generate_hook_cta(
            project["id"], GenerateHookRequest(), ANON))
        prompt = calls[0]["prompt"]
        assert "Home desk" not in prompt
        assert "quiet bedroom" in prompt.lower()

    def test_a_location_repick_does_not_reach_a_place_naming_render(
            self, api, monkeypatch):
        """Kasra's exact case, end to end (Dec 8 2026): the
        kitchen moment generates under "App chooses" with the
        kitchen as the scene's place; a Location re-pick after
        generation does NOT move the render to the re-picked
        place — the Moment already said kitchen, and the page
        never hands the model two places at once."""
        from models import GenerateHookRequest
        project, _profile = _hook_cta(
            api, "Location Moment Wins",
            moments=(KITCHEN_MOMENT, PLAIN_MOMENT))
        _patch(api, project["id"], hook_moment=KITCHEN_MOMENT)
        _patch(api, project["id"], hook_location_pick=APP_CHOOSES)
        _write_hook(api, project["id"], monkeypatch)
        assert _stored_scene(api, project["id"])["location"] == "Kitchen"
        _patch(api, project["id"], hook_location_pick="Home desk")
        _attach_face(api, project)
        calls = _mock_submit(api, monkeypatch)
        _silence_poster(api, monkeypatch)
        _run(api.generate_hook_cta(
            project["id"], GenerateHookRequest(), ANON))
        prompt = calls[0]["prompt"]
        assert "Kitchen" in prompt
        assert "Home desk" not in prompt
