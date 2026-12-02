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

    def test_a_legacy_place_with_a_qualifier_recovers_its_bare_pick(self):
        """A row whose stored place already carries a qualifier
        (a resolved value saved before the pick column, or one
        the generation stored) resolves from its BARE place:
        the qualifier is re-derived from the standing moment,
        never stacked or frozen."""
        import ai_service
        pick, resolved = ai_service.resolve_hook_location(
            {"location": "Balcony chair at night",
             "hook_moment": PLAIN_MOMENT}, PROFILE)
        assert pick == "Balcony chair"
        assert resolved == "Balcony chair"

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
        import ai_service
        pick, resolved = ai_service.resolve_hook_location(
            {"hook_location_pick": APP_CHOOSES, "hook_moment": NIGHT_MOMENT},
            PROFILE)
        assert pick == APP_CHOOSES
        assert resolved == "Living room at night"

    def test_no_pick_stored_rests_on_app_chooses(self):
        """The resting stop: a project with no location pick and
        no legacy place resolves as "App chooses" — the derived
        place — exactly what the page shows standing."""
        import ai_service
        pick, resolved = ai_service.resolve_hook_location(
            {"hook_moment": NIGHT_MOMENT}, PROFILE)
        assert pick == APP_CHOOSES
        assert resolved == "Living room at night"

    def test_a_manual_pick_is_qualified_by_the_moment(self):
        import ai_service
        pick, resolved = ai_service.resolve_hook_location(
            {"hook_location_pick": "Balcony chair",
             "hook_moment": NIGHT_MOMENT}, PROFILE)
        assert pick == "Balcony chair"
        assert resolved == "Balcony chair at night"

    def test_a_manual_pick_under_a_plain_moment_stands_plain(self):
        import ai_service
        _pick, resolved = ai_service.resolve_hook_location(
            {"hook_location_pick": "Balcony chair",
             "hook_moment": PLAIN_MOMENT}, PROFILE)
        assert resolved == "Balcony chair"

    def test_a_legacy_rows_place_is_its_manual_pick(self):
        """Rows from before the pick column carry their place in
        the location column: that place is the manual pick, and
        it syncs to the moment the same way."""
        import ai_service
        pick, resolved = ai_service.resolve_hook_location(
            {"location": "Park bench", "hook_moment": NIGHT_MOMENT}, PROFILE)
        assert pick == "Park bench"
        assert resolved == "Park bench at night"

    def test_a_model_place_wins_over_the_offer_list(self):
        """At hook generation the derivation is the hook call's
        own place — the model's judgment, written with the line
        and the moment in view — split to its bare place and
        qualified; the offered-list derivation is the fallback
        for callers with no hook reply in hand (the asserts
        above, which pass no model place)."""
        import ai_service
        pick, resolved = ai_service.resolve_hook_location(
            {"hook_location_pick": APP_CHOOSES, "hook_moment": NIGHT_MOMENT},
            PROFILE, model_location="A quiet bedroom in the evening")
        assert pick == APP_CHOOSES
        assert resolved == "A quiet bedroom at night"

    def test_the_derivation_follows_a_moment_change(self):
        """Same pick ("App chooses"), new moment: the resolved
        location follows — the sync recomputes from the current
        pick state, never from a frozen place."""
        import ai_service
        project = {"hook_location_pick": APP_CHOOSES,
                   "hook_moment": NIGHT_MOMENT}
        _p, before = ai_service.resolve_hook_location(project, PROFILE)
        project["hook_moment"] = TRAIN_MOMENT
        _p, after = ai_service.resolve_hook_location(project, PROFILE)
        assert before == "Living room at night"
        assert after != before


# ------------------------------------------------- the submit rebind

class TestRebindDerivedLocation:
    def test_the_frozen_place_stands_while_its_moment_stands(self):
        """The derived place carries the model's judgment from
        hook generation: with the moment unchanged, the submit
        rebind keeps it verbatim — it does not fall back to the
        offered list's place."""
        import ai_service
        scene = {"location": "A quiet bedroom at night",
                 "moment": NIGHT_MOMENT}
        out = ai_service.rebind_derived_location(
            {"hook_location_pick": APP_CHOOSES, "hook_moment": NIGHT_MOMENT},
            PROFILE, scene)
        assert out == "A quiet bedroom at night"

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
        assert out == "Living room at night"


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
        derived place: the hook call's own place for this moment
        (the stub's "A quiet bedroom in the evening"), split to
        its bare place and qualified by the moment ("…at
        night"). The project row stores the resolved location
        while the pick column keeps the pick."""
        project, _profile = _hook_cta(api, "Location Derives")
        _patch(api, project["id"], hook_moment=NIGHT_MOMENT)
        _patch(api, project["id"], hook_location_pick=APP_CHOOSES)
        _write_hook(api, project["id"], monkeypatch)
        assert _stored_scene(api, project["id"])["location"] == "A quiet bedroom at night"
        fresh = _run(api.get_studio_project(project["id"], ANON))
        assert fresh["location"] == "A quiet bedroom at night"
        assert fresh["hook_location_pick"] == APP_CHOOSES

    def test_a_manual_pick_syncs_in_either_pick_order(
            self, api, monkeypatch):
        """Order 3: location-then-moment and moment-then-location
        land on the same resolved location — the sync recomputes
        on either pick changing."""
        first, _p = _hook_cta(api, "Location Then Moment")
        _patch(api, first["id"], hook_location_pick="Balcony chair")
        _patch(api, first["id"], hook_moment=NIGHT_MOMENT)
        _write_hook(api, first["id"], monkeypatch)
        assert _stored_scene(api, first["id"])["location"] == "Balcony chair at night"

        second, _p = _hook_cta(api, "Moment Then Location")
        _patch(api, second["id"], hook_moment=NIGHT_MOMENT)
        _patch(api, second["id"], hook_location_pick="Balcony chair")
        _write_hook(api, second["id"], monkeypatch)
        assert _stored_scene(api, second["id"])["location"] == "Balcony chair at night"

    def test_a_moment_change_after_generation_reaches_the_render(
            self, api, monkeypatch):
        """The rebind: the hook was written under "App chooses" +
        the night moment (derived "A quiet bedroom at night");
        the founder then changes the Moment, and the submit's
        scene carries the derived place re-qualified against
        the NEW moment — the frozen qualification does not win."""
        from models import GenerateHookRequest
        project, _profile = _hook_cta(api, "Location Rebind")
        _patch(api, project["id"], hook_moment=NIGHT_MOMENT)
        _patch(api, project["id"], hook_location_pick=APP_CHOOSES)
        _write_hook(api, project["id"], monkeypatch)
        assert _stored_scene(api, project["id"])["location"] == "A quiet bedroom at night"
        _patch(api, project["id"], hook_moment=PLAIN_MOMENT)
        _attach_face(api, project)
        calls = _mock_submit(api, monkeypatch)
        _silence_poster(api, monkeypatch)
        _run(api.generate_hook_cta(
            project["id"], GenerateHookRequest(), ANON))
        prompt = calls[0]["prompt"]
        # The new moment carries no qualifier, so the derived
        # place stands plain: the frozen "…at night" is gone.
        assert "A quiet bedroom" in prompt
        assert "bedroom at night" not in prompt

    def test_a_location_repick_after_generation_reaches_the_render(
            self, api, monkeypatch):
        """The same rebind from the other seat: a manual Location
        re-pick after generation replaces the derived place in
        the render, qualified by the standing moment."""
        from models import GenerateHookRequest
        project, _profile = _hook_cta(api, "Location Repick")
        _patch(api, project["id"], hook_moment=NIGHT_MOMENT)
        _patch(api, project["id"], hook_location_pick=APP_CHOOSES)
        _write_hook(api, project["id"], monkeypatch)
        _patch(api, project["id"], hook_location_pick="Home desk")
        _attach_face(api, project)
        calls = _mock_submit(api, monkeypatch)
        _silence_poster(api, monkeypatch)
        _run(api.generate_hook_cta(
            project["id"], GenerateHookRequest(), ANON))
        prompt = calls[0]["prompt"]
        assert "Home desk" in prompt
        assert "night" in prompt.lower()
        assert "Living room" not in prompt
