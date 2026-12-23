"""
DB-backed tests for the Hook Template Library and content-angle endpoints.

Runs against a temporary SQLite file so it never touches the dev database.
No network: the AI paths (content-angle generation) are exercised only for
their approval gate, which rejects before any model call.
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
OTHER_USER = "other-user"


@pytest.fixture(scope="module")
def api():
    """Import server against an isolated temp DB, initialised once."""
    tmpdir = tempfile.mkdtemp(prefix="tiktok-p3-")
    db_path = Path(tmpdir) / "test.db"

    os.environ["TURSO_DATABASE_URL"] = ""  # force local aiosqlite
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


def _make_profile(server, user_id, name="Testly", category="Productivity", approve=False):
    from models import BrandProfileCreateRequest, ApproveAppProfileRequest
    profile = _run(server.create_brand(
        payload=BrandProfileCreateRequest(
            brand_name=name,
            app_category=category,
            core_features=["Task timer", "Reminders"],
            usage_moments=["Starting a task they have been avoiding"],
            brand_description="A focus timer for people who stall on starting.",
            icp_segments=["Busy students — need structure"],
            outcome_statements=[{
                "outcome": "Starting without stalling on setup",
                "who_feels_it": "people who stall on starting",
                "from_feature": "Task timer",
                "how_it_helps": "The timer starts in one tap so there is nothing to set up",
            }],
        ),
        user_id=user_id,
    ))
    # Recommendations (like every other studio step) require an approved
    # profile, so fixtures approve unless the test is about the draft state.
    if approve:
        _run(server.approve_app_profile(
            profile_id=profile["id"], payload=ApproveAppProfileRequest(), user_id=user_id))
        profile = _run(server.get_app_profile(profile["id"], user_id))
    return profile


class TestLibrarySeeding:
    def test_curated_templates_seeded_once(self, api):
        rows = _run(api._fetch_all(
            "SELECT id FROM hook_templates WHERE origin = 'curated'"
        ))
        assert len(rows) == 10

    def test_seed_is_idempotent(self, api):
        _run(api.init_db())
        _run(api.init_db())
        rows = _run(api._fetch_all(
            "SELECT id FROM hook_templates WHERE origin = 'curated'"
        ))
        assert len(rows) == 10

    def test_seeded_templates_are_shared_and_approved(self, api):
        rows = _run(api._fetch_all(
            "SELECT user_id, review_status, opening_structure FROM hook_templates "
            "WHERE origin = 'curated'"
        ))
        assert all(r["user_id"] == "system" for r in rows)
        assert all(r["review_status"] == "approved" for r in rows)
        assert all(r["opening_structure"] for r in rows)


class TestFaceOnlyMigration:
    """
    Face-only library: every curated template requires exactly
    ["character_reference"], and templates whose whole mechanic was real app
    footage are archived, not deleted. The literals alone cannot do either:
    seeding matches on name and skips anything already present, so a database
    seeded before the rule keeps stale requirements and retired templates
    forever. These tests drive init_db against rows that already exist, which
    is the only case that actually happens in production.
    """

    def test_fresh_database_seeds_face_only_requirements(self, api):
        import template_library as tl
        assert len(tl.CURATED_TEMPLATES) == 10
        for tpl in tl.CURATED_TEMPLATES:
            row = _run(api._fetch_one(
                "SELECT required_assets, archived FROM hook_templates "
                "WHERE name = ? AND origin = 'curated'",
                (tpl["name"],),
            ))
            assert row["required_assets"] == ["character_reference"], (tpl["name"], row)
            assert not row["archived"], tpl["name"]

    def test_migration_resets_a_stale_requirement(self, api):
        """
        Simulates the real upgrade: the row is already there with retired
        requirements, so the name-match seed skips it and only the migration
        can put it right. Ends in the clean state, so the shared fixture is
        left as found.
        """
        name = "Pain-Point Question"
        _run(api._execute(
            "UPDATE hook_templates SET required_assets = ? WHERE name = ? AND origin = 'curated'",
            ('["screenshot", "logo"]', name),
        ))
        stale = _run(api._fetch_one(
            "SELECT required_assets FROM hook_templates WHERE name = ?", (name,)))
        assert stale["required_assets"] == ["screenshot", "logo"]

        _run(api.init_db())

        fixed = _run(api._fetch_one(
            "SELECT required_assets FROM hook_templates WHERE name = ?", (name,)))
        assert fixed["required_assets"] == ["character_reference"], fixed

    def test_migration_leaves_an_already_correct_row_alone(self, api):
        name = "Pain-Point Question"
        before = _run(api._fetch_one(
            "SELECT required_assets, version FROM hook_templates WHERE name = ?", (name,)))
        _run(api.init_db())
        row = _run(api._fetch_one(
            "SELECT required_assets, version FROM hook_templates WHERE name = ?", (name,)))
        assert row["required_assets"] == ["character_reference"], row
        assert row["version"] == before["version"], row

    def test_migration_archives_retired_templates(self, api):
        """
        Simulates the real upgrade: the database was seeded when "Fast
        Tutorial" was still a library template. Deleting the literal cannot
        remove the row, so the migration archives it instead — the picker
        hides archived rows but existing projects keep their foreign keys.
        The row is removed afterwards so the shared fixture is left clean.
        """
        import uuid as _uuid
        _run(api._execute(
            "INSERT INTO hook_templates (id, name, category, origin, required_assets, "
            "archived, created_at, updated_at, user_id) VALUES (?, 'Fast Tutorial', "
            "'tutorial', 'curated', ?, 0, '', '', 'system')",
            (str(_uuid.uuid4()), '["screen_recording"]'),
        ))
        _run(api.init_db())
        row = _run(api._fetch_one(
            "SELECT archived FROM hook_templates "
            "WHERE name = 'Fast Tutorial' AND origin = 'curated'"))
        assert row["archived"] == 1, row
        assert "Fast Tutorial" not in [
            t["name"] for t in _run(api.list_templates(user_id=ANON))["templates"]]
        _run(api._execute(
            "DELETE FROM hook_templates WHERE name = 'Fast Tutorial' AND origin = 'curated'"))

    def test_backfill_never_touches_a_users_own_template(self, api):
        """
        Curated rows are shared and editable, so the backfill is keyed on
        origin='curated' and must not follow a same-named private copy.
        """
        import uuid as _uuid
        mine = str(_uuid.uuid4())
        _run(api._execute(
            "INSERT INTO hook_templates (id, name, category, origin, required_assets, "
            "created_at, updated_at, user_id) VALUES (?, ?, 'other', 'custom', ?, '', '', ?)",
            (mine, "Pain-Point Question", '["creator_photo"]', ANON),
        ))
        _run(api.init_db())
        row = _run(api._fetch_one(
            "SELECT required_assets FROM hook_templates WHERE id = ?", (mine,)))
        assert row["required_assets"] == ["creator_photo"], row
        _run(api._execute("DELETE FROM hook_templates WHERE id = ?", (mine,)))


    def test_legacy_bookmarks_backfilled_to_bookmark_origin(self, api):
        """Rows predating the library must not masquerade as curated."""
        _run(api._execute(
            """INSERT INTO hook_templates (id, name, category, created_at, updated_at, user_id)
               VALUES (?, 'Legacy saved hook', 'other', '', '', ?)""",
            (str(uuid.uuid4()), ANON),
        ))
        row = _run(api._fetch_one(
            "SELECT origin, review_status FROM hook_templates WHERE name = 'Legacy saved hook'"
        ))
        assert row["origin"] == "bookmark"
        # A bookmark is not a library template and must not be usable as one.
        public = api._public_library_template(row)
        assert public["is_library_template"] is False
        assert public["is_usable"] is False


class TestTwoSectionTemplateMigration:
    """
    A curated row seeded before the two-section change still describes a
    three-beat arc ending in a CTA, with a `continuation_structure`, a
    `cta_pattern` and a default_duration of 20 or 30.

    Those descriptions are read straight into the plan and render prompts, so
    leaving them would have the prompts contradicting the two-section model.
    Seeding cannot fix it — it matches on name and skips anything already
    present — so init_db rewrites the row in place, once, by name.
    """

    def _restore_old_shape(self, api, name="Pattern Interrupt"):
        _run(api._execute(
            "UPDATE hook_templates SET middle_structure = NULL, hook_seconds = 7, "
            "opening_structure = 'Old three-beat opening.', default_duration = 30, "
            "content_slots = ? WHERE name = ? AND origin = 'curated'",
            ('{"pattern_beat": "old"}', name),
        ))
        _run(api.init_db())

    def test_an_old_shape_row_is_rewritten_to_two_sections(self, api):
        import template_library as tl
        curated = next(t for t in tl.CURATED_TEMPLATES if t["name"] == "Pattern Interrupt")
        self._restore_old_shape(api)
        row = _run(api._fetch_one(
            "SELECT opening_structure, hook_seconds, middle_structure, "
            "content_slots, default_duration FROM hook_templates "
            "WHERE name = 'Pattern Interrupt' AND origin = 'curated'"))
        assert row["middle_structure"] == curated["middle_structure"]
        assert row["opening_structure"] == curated["opening_structure"]
        assert row["hook_seconds"] == curated["hook_seconds"]
        assert row["content_slots"] == curated["content_slots"]
        # 30s is a length no studio-eligible model can produce in one pass, and
        # a video is one render, so it cannot survive as a template default.
        assert row["default_duration"] == curated["default_duration"]
        assert row["default_duration"] in tl.SUPPORTED_DURATIONS

    def test_the_rewrite_happens_once_not_on_every_boot(self, api):
        """
        The rewrite is guarded on the row actually differing. Doing it
        unconditionally meant every deploy bumped every curated template's
        version by one forever — which destroys the only thing the bump exists
        to carry, "this project was built against a different structure", and
        makes a redeploy with no schema change look like a content change to
        every project pinned to a template.
        """
        import template_library as tl
        self._restore_old_shape(api)
        after_migration = _run(api._fetch_one(
            "SELECT version FROM hook_templates "
            "WHERE name = 'Pattern Interrupt' AND origin = 'curated'"))["version"]
        assert after_migration > 1, "the stale row should have been rewritten"

        for _ in range(3):
            _run(api.init_db())
        settled = _run(api._fetch_one(
            "SELECT version FROM hook_templates "
            "WHERE name = 'Pattern Interrupt' AND origin = 'curated'"))["version"]
        assert settled == after_migration, (
            "a further boot changed a curated template's version with nothing to "
            "rewrite, which reads as a content change"
        )
        assert len(tl.CURATED_TEMPLATES) == 10


class TestTemplateListing:
    def test_lists_curated_templates(self, api):
        # Scoped to origin='curated': other tests in this shared database
        # create custom rows, which the default listing correctly includes.
        result = _run(api.list_templates(origin="curated", user_id=ANON))
        assert len(result["templates"]) == 10

    def test_every_listed_template_is_usable(self, api):
        result = _run(api.list_templates(origin="curated", user_id=ANON))
        assert all(t["is_usable"] for t in result["templates"])

    def test_no_template_claims_proven(self, api):
        result = _run(api.list_templates(user_id=ANON))
        for t in result["templates"]:
            assert "proven" not in (t.get("evidence_note") or "").lower()

    def test_search_matches_name(self, api):
        result = _run(api.list_templates(q="mistakes", user_id=ANON))
        names = [t["name"] for t in result["templates"]]
        assert "Three Mistakes" in names

    def test_search_matches_opening_structure(self, api):
        result = _run(api.list_templates(q="open mid-motion", user_id=ANON))
        assert "Pattern Interrupt" in [t["name"] for t in result["templates"]]

    def test_category_filter(self, api):
        """
        Was a bare `len(...) == 2`, which depended on a row some other test in
        this shared database happened to leave behind. Pinned to the curated
        library instead: the filter must return the curated template that
        declares the mechanic and nothing from another category, and the count
        follows the library rather than the fixtures.

        Exactly one curated template is a story. The other used to be a retired
        template-led one, so the count fell from two to one when those were
        archived.
        """
        import template_library as tl
        expected = [t["name"] for t in tl.CURATED_TEMPLATES if t["category"] == "story"]
        assert expected == ["Day in the Life"]
        result = _run(api.list_templates(category="story", user_id=ANON))
        assert all(t["category"] == "story" for t in result["templates"])
        curated = sorted(
            t["name"] for t in result["templates"]
            if t.get("origin") == "curated" and not t.get("archived")
        )
        assert curated == expected

    def test_objective_filter(self, api):
        result = _run(api.list_templates(objective="educate_viewers", user_id=ANON))
        assert result["templates"]
        assert all(t["objective"] == "educate_viewers" for t in result["templates"])

    def test_app_category_filter_matches_json_array(self, api):
        result = _run(api.list_templates(app_category="productivity", user_id=ANON))
        assert isinstance(result["templates"], list)

    def test_facets_expose_vocabularies(self, api):
        facets = _run(api.template_facets(user_id=ANON))
        assert len(facets["hook_categories"]) >= 12
        assert len(facets["objectives"]) == 13
        assert len(facets["content_angle_kinds"]) == 12
        # Every supported length is one render now. Was [10, 15, 20, 30], which
        # offered two lengths no studio-eligible model could produce in a single
        # pass — a length is a render length, not a plan for several.
        assert facets["supported_durations"] == [8, 10, 12, 15]
        # ADR 0274: the library accepts the presenter photo plus the two
        # Demo + CTA kinds — video clips and images — alongside it.
        # The voice sample joins the vocabulary Dec 21 2026: it is
        # filed only through the voice seat (the generic upload
        # refuses the kind), and it stands in the library as audio.
        # The voice reference joins it Dec 22 2026, the sample's
        # own shape: filed only through its seat in the voice
        # setup, refused by the generic upload, standing as audio.
        assert facets["asset_kinds"] == [
            "character_reference", "screen_recording", "screenshot",
            "voice_sample", "voice_reference"]

    def test_facets_state_how_many_renders_each_length_costs(self, api):
        """The length picker labels the render cost before the length is chosen.

        Every segment past the first is a separate render, and the count
        has to be readable off the option rather than discovered at the extend
        button.

        Every supported length is now ONE render — that is what the list means —
        so the count is 1 for all of them, and the invariant worth pinning is
        that the ceiling is derived from the live model's single-pass limit
        rather than baked in. Pointing VIDEO_MODEL_DEFAULT at a shorter model
        would still have to raise a length's count rather than silently lie.
        """
        import video_providers

        facets = _run(api.template_facets(user_id=ANON))
        counts = facets["duration_segments"]
        assert set(counts) == set(facets["supported_durations"])

        max_pass = video_providers.capability()["max_duration"]
        for d in facets["supported_durations"]:
            assert counts[d] == max(1, -(-d // max_pass))
            assert counts[d] >= 1
        # No supported total is ever free, whatever the model turns out to be.
        assert all(v >= 1 for v in counts.values())
        # And with the current model, one render each.
        assert max_pass >= max(facets["supported_durations"])
        assert all(v == 1 for v in counts.values())

    def test_unknown_category_filter_returns_empty_not_error(self, api):
        # Scoped to curated: "nonsense" normalizes to "other", which matches
        # other tests' leftover custom rows in this shared database.
        result = _run(api.list_templates(category="nonsense", origin="curated", user_id=ANON))
        assert result["templates"] == []


class TestContentAngles:
    def test_manual_angle_requires_label_audience_and_problem(self, api):
        from models import CreateContentAngleRequest
        profile = _make_profile(api, ANON)
        with pytest.raises(HTTPException) as no_label:
            _run(api.create_manual_content_angle(
                profile_id=profile["id"],
                payload=CreateContentAngleRequest(label="", target_audience="a", user_problem="p"),
                user_id=ANON))
        assert no_label.value.status_code == 400
        with pytest.raises(HTTPException) as no_problem:
            _run(api.create_manual_content_angle(
                profile_id=profile["id"],
                payload=CreateContentAngleRequest(label="L", target_audience="a", user_problem=""),
                user_id=ANON))
        assert no_problem.value.status_code == 400

    def test_manual_angle_created_and_listed(self, api):
        from models import CreateContentAngleRequest
        profile = _make_profile(api, ANON)
        made = _run(api.create_manual_content_angle(
            profile_id=profile["id"],
            payload=CreateContentAngleRequest(
                kind="feature_demonstration", label="Show the timer",
                target_audience="People who lose track of time",
                user_problem="Cannot remember what to do next",
                app_feature="Task timer",
                claims_to_respect=["Do not claim iOS support"],
            ),
            user_id=ANON,
        ))
        assert made["kind"] == "feature_demonstration"
        assert made["claims_to_respect"] == ["Do not claim iOS support"]
        listed = _run(api.list_content_angles(profile_id=profile["id"], user_id=ANON))
        assert made["id"] in [a["id"] for a in listed["angles"]]

    def test_angle_list_shows_the_angle_as_written_for_every_camera(self, api):
        # The fixed camera's display restatement (ADR 0233) is retired
        # (Kasra's order, Dec 2 2026): the angle carries no place for
        # the display to restate, so the serialized angle is the angle
        # as written under every camera setup — the stored text and
        # the shown text are the same text.
        from models import CreateContentAngleRequest
        profile = _make_profile(api, ANON)
        made = _run(api.create_manual_content_angle(
            profile_id=profile["id"],
            payload=CreateContentAngleRequest(
                label="The courthouse queue",
                target_audience="busy professionals",
                user_problem="You wait at the courthouse and the blank page wins.",
                hook_promise="Feelings at the coastline finally get words",
            ),
            user_id=ANON,
        ))
        for listing in (
            _run(api.list_content_angles(profile_id=profile["id"], user_id=ANON)),
            _run(api.list_content_angles(
                profile_id=profile["id"], camera_setup="fixed", user_id=ANON)),
            _run(api.list_content_angles(
                profile_id=profile["id"], camera_setup="handheld", user_id=ANON)),
        ):
            (shown,) = [a for a in listing["angles"] if a["id"] == made["id"]]
            assert shown["hook_promise"] == "Feelings at the coastline finally get words"
            assert shown["user_problem"] == "You wait at the courthouse and the blank page wins."
            assert shown["label"] == "The courthouse queue"
            assert shown["target_audience"] == "busy professionals"

    def test_angles_carry_a_content_fit_scored_from_the_profile(self, api):
        # ADR 0193: the serialized angle carries the server-side content
        # fit the picker displays. This angle's feature is the profile's
        # own "Task timer" (exact link, +4), a certified outcome exists
        # for it (+1), its problem is stated thinly (+1) and it has no
        # promise (+0): 6, with the basis naming the feature.
        from models import CreateContentAngleRequest
        profile = _make_profile(api, ANON)
        made = _run(api.create_manual_content_angle(
            profile_id=profile["id"],
            payload=CreateContentAngleRequest(
                kind="feature_demonstration", label="Show the timer",
                target_audience="People who lose track of time",
                user_problem="Cannot remember what to do next",
                app_feature="Task timer",
            ),
            user_id=ANON,
        ))
        assert made["content_fit"]["score"] == 6
        assert "Task timer" in made["content_fit"]["basis"]
        listed = _run(api.list_content_angles(profile_id=profile["id"], user_id=ANON))
        row = next(a for a in listed["angles"] if a["id"] == made["id"])
        assert row["content_fit"] == made["content_fit"]

    def test_regen_impact_counts_drafts_on_generated_angles_only(self, api):
        # The pre-click count behind the regenerate confirm (ADR 0198):
        # the same count the regen endpoint reports afterwards, readable
        # BEFORE anything is deleted. A draft on a hand-written angle is
        # not counted — regeneration keeps manual rows, so that draft
        # loses nothing. A draft on a generated angle is not counted
        # either: regeneration now keeps that referenced row too, so
        # the draft keeps its story and the count reads 0.
        from models import CreateContentAngleRequest, CreateStudioProjectRequest
        profile = _make_profile(api, ANON, approve=True)
        made = _run(api.create_manual_content_angle(
            profile_id=profile["id"],
            payload=CreateContentAngleRequest(
                kind="feature_demonstration", label="Show the timer",
                target_audience="People who lose track of time",
                user_problem="Cannot remember what to do next",
                app_feature="Task timer",
            ),
            user_id=ANON,
        ))
        _run(api.create_studio_project(
            payload=CreateStudioProjectRequest(
                brand_profile_id=profile["id"], content_angle_id=made["id"]),
            user_id=ANON,
        ))
        impact = _run(api.content_angle_regen_impact(
            profile_id=profile["id"], user_id=ANON))
        assert impact["projects_affected"] == 0
        # The same draft, once its angle is a generated row, still loses
        # nothing: a regen keeps the derived row a draft is built on.
        _run(api._execute(
            "UPDATE content_angles SET origin = 'generated' WHERE id = ?",
            (made["id"],),
        ))
        impact = _run(api.content_angle_regen_impact(
            profile_id=profile["id"], user_id=ANON))
        assert impact["projects_affected"] == 0

    def test_unknown_angle_kind_falls_back(self, api):
        from models import CreateContentAngleRequest
        profile = _make_profile(api, ANON)
        made = _run(api.create_manual_content_angle(
            profile_id=profile["id"],
            payload=CreateContentAngleRequest(
                kind="nonsense_kind", label="Fallback", target_audience="a", user_problem="p"),
            user_id=ANON,
        ))
        assert made["kind"] == "problem_solution"

    def test_angle_update_and_delete(self, api):
        from models import CreateContentAngleRequest, UpdateContentAngleRequest
        profile = _make_profile(api, ANON)
        made = _run(api.create_manual_content_angle(
            profile_id=profile["id"],
            payload=CreateContentAngleRequest(label="Editable", target_audience="a", user_problem="p"),
            user_id=ANON,
        ))
        updated = _run(api.update_content_angle(
            profile_id=profile["id"], angle_id=made["id"],
            payload=UpdateContentAngleRequest(label="Edited", desired_emotion="relief"),
            user_id=ANON,
        ))
        assert updated["label"] == "Edited"
        assert updated["desired_emotion"] == "relief"

        _run(api.delete_content_angle(profile_id=profile["id"], angle_id=made["id"], user_id=ANON))
        remaining = _run(api.list_content_angles(profile_id=profile["id"], user_id=ANON))
        assert made["id"] not in [a["id"] for a in remaining["angles"]]

    def test_an_angle_carries_no_call_to_action(self, api):
        """
        An angle used to store, return and edit a `recommended_cta`, and the
        research prompt asked the model for one. That text was then injected
        into the strategy brief as `angle_cta` — the same prompt forbidding a
        call to action a few rules later. Pinned here on both halves: the field
        is not part of an angle any more, and no request can write it.
        """
        from models import CreateContentAngleRequest, UpdateContentAngleRequest
        profile = _make_profile(api, ANON)
        made = _run(api.create_manual_content_angle(
            profile_id=profile["id"],
            payload=CreateContentAngleRequest(label="No CTA", target_audience="a", user_problem="p"),
            user_id=ANON,
        ))
        assert "recommended_cta" not in made
        assert "recommended_cta" not in _run(api.list_content_angles(
            profile_id=profile["id"], user_id=ANON))["angles"][0]

        # The request models no longer accept it, so an old client sending one
        # is dropped rather than silently stored.
        assert "recommended_cta" not in CreateContentAngleRequest.model_fields
        assert "recommended_cta" not in UpdateContentAngleRequest.model_fields
        assert "recommended_cta" not in api.CONTENT_ANGLE_TEXT_FIELDS
        updated = _run(api.update_content_angle(
            profile_id=profile["id"], angle_id=made["id"],
            payload=UpdateContentAngleRequest.model_validate(
                {"desired_emotion": "relief", "recommended_cta": "Try it free"}),
            user_id=ANON,
        ))
        assert "recommended_cta" not in updated

    def test_angles_scoped_to_owning_profile(self, api):
        from models import CreateContentAngleRequest, UpdateContentAngleRequest
        p1 = _make_profile(api, ANON, name="App One")
        p2 = _make_profile(api, ANON, name="App Two")
        made = _run(api.create_manual_content_angle(
            profile_id=p1["id"],
            payload=CreateContentAngleRequest(label="Scoped", target_audience="a", user_problem="p"),
            user_id=ANON,
        ))
        # Same angle id under the wrong profile must not resolve.
        with pytest.raises(HTTPException) as err:
            _run(api.update_content_angle(
                profile_id=p2["id"], angle_id=made["id"],
                payload=UpdateContentAngleRequest(label="hijack"), user_id=ANON))
        assert err.value.status_code == 404

    def test_ai_generation_blocked_until_profile_approved(self, api):
        """Unverified research must not steer the video plan."""
        profile = _make_profile(api, ANON, name="Unapproved App")
        assert profile["status"] == "draft"
        with pytest.raises(HTTPException) as err:
            _run(api.generate_profile_content_angles(profile_id=profile["id"], user_id=ANON))
        assert err.value.status_code == 409

    def test_ai_generation_allowed_after_approval(self, api):
        """After approval the gate passes; the model call itself is the only
        thing left, so this asserts the gate no longer rejects."""
        profile = _make_profile(api, ANON, name="Approved App")
        _run(api.approve_app_profile(profile_id=profile["id"], payload={}, user_id=ANON))
        try:
            _run(api.generate_profile_content_angles(profile_id=profile["id"], user_id=ANON))
            gate = "passed"
        except Exception as e:
            gate = getattr(e, "status_code", "other")
            assert gate == 502, f"expected a model error, got {gate}"
        assert gate in ("passed", 502)

    def test_listed_angles_carry_their_kinds_verdict_tally(self, api):
        """
        The picker shows founder verdicts per angle kind, from the same
        aggregate the generation prompt already reads. Counts only, and the
        tally annotates: ordering still comes from generation rank even when
        the later-ranked angle is the one with the win.
        """
        import uuid as _uuid
        from models import CreateContentAngleRequest, CreateStudioProjectRequest
        profile = _make_profile(api, ANON, name="Evidence App")
        _run(api.approve_app_profile(profile_id=profile["id"], payload={}, user_id=ANON))
        quiet = _run(api.create_manual_content_angle(
            profile_id=profile["id"],
            payload=CreateContentAngleRequest(
                kind="founder_story", label="Quiet", target_audience="a", user_problem="p"),
            user_id=ANON))
        winner = _run(api.create_manual_content_angle(
            profile_id=profile["id"],
            payload=CreateContentAngleRequest(
                kind="problem_solution", label="Winner", target_audience="a", user_problem="p"),
            user_id=ANON))
        project = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
            brand_profile_id=profile["id"], content_angle_id=winner["id"]), user_id=ANON))
        _run(api._execute(
            "INSERT INTO feedback_events (id, brand_profile_id, studio_project_id, event, created_at, user_id, step)"
            " VALUES (?, ?, ?, ?, ?, ?, 'goal')",
            (str(_uuid.uuid4()), profile["id"], project["id"],
             "thumb_up", "2026-01-01T00:00:00", ANON)))
        listed = _run(api.list_content_angles(profile_id=profile["id"], user_id=ANON))
        assert [a["id"] for a in listed["angles"]] == [quiet["id"], winner["id"]]
        by_id = {a["id"]: a for a in listed["angles"]}
        assert by_id[winner["id"]]["evidence"] == {"wins": 1, "flops": 0, "adoptions": 0, "posted": 0, "views": 0}
        assert by_id[quiet["id"]]["evidence"] == {"wins": 0, "flops": 0, "adoptions": 0, "posted": 0, "views": 0}

    def test_adopted_goal_surfaces_as_moved_forward_in_evidence(self, api):
        """
        Proceeding to build (submit records adopted on the goal behind the
        render) must reach the picker as momentum beside the verdict tally:
        the front end can only reflect what the payload carries. The key
        annotates, exactly like wins/flops — no score reads it.
        """
        import uuid as _uuid
        from models import CreateContentAngleRequest, CreateStudioProjectRequest
        profile = _make_profile(api, ANON, name="Momentum App")
        _run(api.approve_app_profile(profile_id=profile["id"], payload={}, user_id=ANON))
        angle = _run(api.create_manual_content_angle(
            profile_id=profile["id"],
            payload=CreateContentAngleRequest(
                kind="problem_solution", label="M", target_audience="a", user_problem="p"),
            user_id=ANON))
        project = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
            brand_profile_id=profile["id"], content_angle_id=angle["id"],
            objective="address_user_problem"), user_id=ANON))
        # The submit seam's adoption row, verbatim in shape.
        _run(api._execute(
            "INSERT INTO feedback_events (id, brand_profile_id, studio_project_id, event, detail, created_at, user_id, step)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, 'goal')",
            (str(_uuid.uuid4()), profile["id"], project["id"],
             "adopted", "objective=address_user_problem;kind=problem_solution",
             "2026-01-01T00:00:00", ANON)))
        listed = _run(api.list_content_angles(profile_id=profile["id"], user_id=ANON))
        by_id = {a["id"]: a for a in listed["angles"]}
        assert by_id[angle["id"]]["evidence"] == {"wins": 0, "flops": 0, "adoptions": 1, "posted": 0, "views": 0}
        assert listed["objective_evidence"] == {"address_user_problem": {"wins": 0, "flops": 0, "adoptions": 1, "posted": 0, "views": 0}}

    def test_evidence_is_zeroed_without_verdicts_and_never_crosses_profiles(self, api):
        import uuid as _uuid
        from models import CreateContentAngleRequest, CreateStudioProjectRequest
        p1 = _make_profile(api, ANON, name="Evidence One")
        p2 = _make_profile(api, ANON, name="Evidence Two")
        _run(api.approve_app_profile(profile_id=p1["id"], payload={}, user_id=ANON))
        for profile in (p1, p2):
            _run(api.create_manual_content_angle(
                profile_id=profile["id"],
                payload=CreateContentAngleRequest(
                    kind="problem_solution", label="L", target_audience="a", user_problem="p"),
                user_id=ANON))
        # A verdict for p1's angle must not leak into p2's same-kind angle:
        # the summary is scoped by brand_profile_id, like the prompt feed.
        a1 = _run(api.list_content_angles(profile_id=p1["id"], user_id=ANON))["angles"][0]
        project = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
            brand_profile_id=p1["id"], content_angle_id=a1["id"]), user_id=ANON))
        _run(api._execute(
            "INSERT INTO feedback_events (id, brand_profile_id, studio_project_id, event, created_at, user_id, step)"
            " VALUES (?, ?, ?, ?, ?, ?, 'goal')",
            (str(_uuid.uuid4()), p1["id"], project["id"],
             "thumb_up", "2026-01-01T00:00:00", ANON)))
        assert _run(api.list_content_angles(profile_id=p1["id"], user_id=ANON))["angles"][0]["evidence"] == {"wins": 1, "flops": 0, "adoptions": 0, "posted": 0, "views": 0}
        assert _run(api.list_content_angles(profile_id=p2["id"], user_id=ANON))["angles"][0]["evidence"] == {"wins": 0, "flops": 0, "adoptions": 0, "posted": 0, "views": 0}

    def test_objective_evidence_aggregates_by_goal_and_is_scoped(self, api):
        """
        The objectives axis of the same aggregate surfaces on the response.
        Two angles sharing an objective share that objective's tally; the map
        is keyed by objective name and scoped by profile.
        """
        import uuid as _uuid
        from models import CreateContentAngleRequest, CreateStudioProjectRequest
        profile = _make_profile(api, ANON, name="Objective Evidence")
        _run(api.approve_app_profile(profile_id=profile["id"], payload={}, user_id=ANON))

        # Two angles sharing the same objective
        a1 = _run(api.create_manual_content_angle(
            profile_id=profile["id"],
            payload=CreateContentAngleRequest(
                kind="problem_solution", label="A", target_audience="a", user_problem="p"),
            user_id=ANON))
        a2 = _run(api.create_manual_content_angle(
            profile_id=profile["id"],
            payload=CreateContentAngleRequest(
                kind="feature_demonstration", label="B", target_audience="a", user_problem="p"),
            user_id=ANON))

        # The objective lives on the project (that is what a video was made
        # FOR), not on the angle — the join reads sp.objective.
        project = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
            brand_profile_id=profile["id"], content_angle_id=a1["id"],
            objective="address_user_problem"), user_id=ANON))

        # One goal thumbs-up for the shared objective "address_user_problem"
        _run(api._execute(
            "INSERT INTO feedback_events (id, brand_profile_id, studio_project_id, event, created_at, user_id, step)"
            " VALUES (?, ?, ?, ?, ?, ?, 'goal')",
            (str(_uuid.uuid4()), profile["id"], project["id"],
             "thumb_up", "2026-01-01T00:00:00", ANON)))

        listed = _run(api.list_content_angles(profile_id=profile["id"], user_id=ANON))
        assert listed["objective_evidence"] == {"address_user_problem": {"wins": 1, "flops": 0, "adoptions": 0, "posted": 0, "views": 0}}
        # Angle rows keep the kind axis only; the goal axis is response-level.
        for a in listed["angles"]:
            assert a["evidence"] in ({"wins": 1, "flops": 0, "adoptions": 0, "posted": 0, "views": 0}, {"wins": 0, "flops": 0, "adoptions": 0, "posted": 0, "views": 0})

        # Cross-profile isolation holds for objective axis too
        p2 = _make_profile(api, ANON, name="Other App")
        _run(api.approve_app_profile(profile_id=p2["id"], payload={}, user_id=ANON))
        _run(api.create_manual_content_angle(
            profile_id=p2["id"],
            payload=CreateContentAngleRequest(kind="problem_solution", label="X", target_audience="a", user_problem="p"),
            user_id=ANON))
        listed2 = _run(api.list_content_angles(profile_id=p2["id"], user_id=ANON))
        assert listed2["objective_evidence"] == {}  # no verdicts for p2

    def test_objective_evidence_does_not_leak_across_objectives(self, api):
        """
        Different objectives keep separate tallies even in the same profile.
        """
        import uuid as _uuid
        from models import CreateContentAngleRequest, CreateStudioProjectRequest
        profile = _make_profile(api, ANON, name="Multi-Objective")
        _run(api.approve_app_profile(profile_id=profile["id"], payload={}, user_id=ANON))

        # Angle 1: objective A
        a1 = _run(api.create_manual_content_angle(
            profile_id=profile["id"],
            payload=CreateContentAngleRequest(
                kind="problem_solution", label="Obj A", target_audience="a", user_problem="p"),
            user_id=ANON))
        p1 = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
            brand_profile_id=profile["id"], content_angle_id=a1["id"],
            objective="address_user_problem"), user_id=ANON))
        _run(api._execute(
            "INSERT INTO feedback_events (id, brand_profile_id, studio_project_id, event, created_at, user_id, step)"
            " VALUES (?, ?, ?, ?, ?, ?, 'goal')",
            (str(_uuid.uuid4()), profile["id"], p1["id"],
             "thumb_up", "2026-01-01T00:00:00", ANON)))

        # Angle 2: objective B
        a2 = _run(api.create_manual_content_angle(
            profile_id=profile["id"],
            payload=CreateContentAngleRequest(
                kind="feature_demonstration", label="Obj B", target_audience="a", user_problem="p"),
            user_id=ANON))
        p2 = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
            brand_profile_id=profile["id"], content_angle_id=a2["id"],
            objective="demonstrate_feature"), user_id=ANON))
        _run(api._execute(
            "INSERT INTO feedback_events (id, brand_profile_id, studio_project_id, event, created_at, user_id, step)"
            " VALUES (?, ?, ?, ?, ?, ?, 'goal')",
            (str(_uuid.uuid4()), profile["id"], p2["id"],
             "thumb_down", "2026-01-02T00:00:00", ANON)))

        listed = _run(api.list_content_angles(profile_id=profile["id"], user_id=ANON))
        obj_map = listed["objective_evidence"]
        assert obj_map["address_user_problem"] == {"wins": 1, "flops": 0, "adoptions": 0, "posted": 0, "views": 0}
        assert obj_map["demonstrate_feature"] == {"wins": 0, "flops": 1, "adoptions": 0, "posted": 0, "views": 0}
        assert len(obj_map) == 2


CANNED_ANGLES = [
    {
        "kind": "problem_solution",
        "label": "Stop stalling on starts",
        "target_audience": "People who stall on starting",
        "user_problem": "Cannot start without setup friction",
        "hook_promise": "Start in one tap",
        "app_feature": "Task timer",
        "desired_emotion": "relief",
        "claims_to_respect": [],
    },
]

class TestAngleViewerOutcome:
    """Angles must carry the viewer's outcome, not just the feature.

    A card with FEATURE SHOWN and no outcome line produces feature-demo
    videos: the model was never asked what changes in the viewer's life.
    The outcome comes from the profile's outcome_statements via the
    feature link — the same precedence the strategy already uses — never
    invented."""

    PROFILE = {
        "brand_name": "Testly",
        "app_category": "Productivity",
        "brand_description": "A focus timer.",
        "core_features": ["Task timer"],
        "outcome_statements": [{
            "outcome": "Starting without stalling on setup",
            "who_feels_it": "people who stall on starting",
            "from_feature": "Task timer",
            "how_it_helps": "The timer starts in one tap",
        }],
        "usage_moments": ["Starting a task they have been avoiding"],
    }

    def _captured_prompt(self, monkeypatch):
        import ai_service
        captured = {}

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            # Only the generation call's prompt is captured: the
            # settled set's title judgment (Dec 3 2026) runs after it
            # on the same fake and must not overwrite the capture.
            if context == "Content angles":
                captured["prompt"] = prompt
            return {"angles": [{
                "kind": "problem_solution",
                "label": "Stop stalling on starts",
                "target_audience": "People who stall on starting",
                "user_problem": "Cannot start without setup friction",
                "hook_promise": "Start in one tap",
                "app_feature": "Task timer",
                "desired_emotion": "relief",
                "viewer_outcome": "Starting without stalling on setup",
                "claims_to_respect": [],
            }]}
        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        return captured

    def test_prompt_asks_for_the_viewer_outcome(self, monkeypatch):
        import asyncio
        import ai_service
        captured = self._captured_prompt(monkeypatch)
        asyncio.run(ai_service.generate_content_angles(dict(self.PROFILE)))
        assert "viewer_outcome" in captured["prompt"]
        assert "outcome_statements" in captured["prompt"]

    def test_returned_row_keeps_the_viewer_outcome(self, monkeypatch):
        import asyncio
        import ai_service
        self._captured_prompt(monkeypatch)
        angles = asyncio.run(ai_service.generate_content_angles(dict(self.PROFILE)))
        assert angles[0]["viewer_outcome"] == "Starting without stalling on setup"

    def test_manual_angle_accepts_a_viewer_outcome(self, api):
        from models import CreateContentAngleRequest
        profile = _make_profile(api, ANON, name="Outcome Manual")
        angle = _run(api.create_manual_content_angle(
            profile_id=profile["id"],
            payload=CreateContentAngleRequest(
                kind="problem_solution", label="Outcome angle",
                target_audience="People who stall",
                user_problem="Cannot start",
                viewer_outcome="Starting without stalling"),
            user_id=ANON))
        listed = _run(api.list_content_angles(profile_id=profile["id"], user_id=ANON))
        row = next(a for a in listed["angles"] if a["id"] == angle["id"])
        assert row["viewer_outcome"] == "Starting without stalling"


def _failing_log(api, monkeypatch, calls=None):
    """A model layer that always fails, recording which operation asked."""
    async def fake_log(operation, modality, model, call, user_id, **refs):
        if calls is not None:
            calls.append(operation)
        raise RuntimeError("no model in this test")
    monkeypatch.setattr(api, "_log_model_call", fake_log)


def _canned_log(api, monkeypatch, angles, calls=None):
    """A model layer that answers content-angle generation with canned rows."""
    async def fake_log(operation, modality, model, call, user_id, **refs):
        if calls is not None:
            calls.append(operation)
        if operation == "content_angles":
            return [dict(a) for a in angles]
        raise AssertionError(f"unexpected model call: {operation}")
    monkeypatch.setattr(api, "_log_model_call", fake_log)


def _approve_empty(api, profile_id, user_id=ANON):
    """Approve a draft while the model layer fails: approved, zero angles."""
    from models import ApproveAppProfileRequest
    return _run(api.approve_app_profile(
        profile_id=profile_id, payload=ApproveAppProfileRequest(), user_id=user_id))


class TestApprovalAutoGeneratesAngles:
    def test_approving_fills_angles_with_no_extra_click(self, api, monkeypatch):
        """
        The regression: approval silently left the section blank because
        generation only ran behind a separate Generate button. Profiles
        approved after this change carry angles straight away.
        """
        profile = _make_profile(api, ANON, name="Auto Angles")
        _canned_log(api, monkeypatch, CANNED_ANGLES)
        _run(api.approve_app_profile(
            profile_id=profile["id"], payload={}, user_id=ANON))
        listed = _run(api.list_content_angles(profile_id=profile["id"], user_id=ANON))
        assert [a["label"] for a in listed["angles"]] == ["Stop stalling on starts"]


class TestAngleListingNeverGenerates:
    """
    The listing is a pure read (ADR 0122): it returns the rows that are
    stored and fires no model call, whatever the profile's state. Angles
    arrive from the approval or from the section's own Generate click —
    never because somebody looked at the list. (Before 0122 an approved
    profile with zero angles was backfilled by the listing itself, so
    opening the wizard, picking the profile or following a deep link
    spent a model call nobody asked for.)
    """

    def test_listing_returns_empty_and_fires_no_generation(self, api, monkeypatch):
        profile = _make_profile(api, ANON, name="Backfill Me")
        _failing_log(api, monkeypatch)
        _approve_empty(api, profile["id"])
        calls = []
        _canned_log(api, monkeypatch, CANNED_ANGLES, calls)
        first = _run(api.list_content_angles(profile_id=profile["id"], user_id=ANON))
        assert first["angles"] == []
        second = _run(api.list_content_angles(profile_id=profile["id"], user_id=ANON))
        assert second["angles"] == []
        assert calls == []

    def test_listing_never_generates_for_drafts(self, api, monkeypatch):
        profile = _make_profile(api, ANON, name="Draft Angles")

        async def boom(operation, modality, model, call, user_id, **refs):
            raise AssertionError("must not generate for drafts")

        monkeypatch.setattr(api, "_log_model_call", boom)
        listed = _run(api.list_content_angles(profile_id=profile["id"], user_id=ANON))
        assert listed["angles"] == []

    def test_listing_leaves_hand_written_angles_alone(self, api, monkeypatch):
        from models import CreateContentAngleRequest
        profile = _make_profile(api, ANON, name="Hand Written")
        _failing_log(api, monkeypatch)
        _approve_empty(api, profile["id"])
        _run(api.create_manual_content_angle(
            profile_id=profile["id"],
            payload=CreateContentAngleRequest(
                label="Mine", target_audience="a", user_problem="p"),
            user_id=ANON,
        ))

        async def boom(operation, modality, model, call, user_id, **refs):
            raise AssertionError("must not overwrite manual angles")

        monkeypatch.setattr(api, "_log_model_call", boom)
        listed = _run(api.list_content_angles(profile_id=profile["id"], user_id=ANON))
        assert [a["label"] for a in listed["angles"]] == ["Mine"]


def _fake_research(api, monkeypatch, proposal, angles, calls):
    async def fake_fetch(url, cap):
        return "research text about the app"

    async def fake_log(operation, modality, model, call, user_id, **refs):
        calls.append(operation)
        if operation == "app_profile_refresh":
            return dict(proposal)
        if operation == "content_angles":
            return [dict(a) for a in angles]
        raise AssertionError(f"unexpected model call: {operation}")

    monkeypatch.setattr(api, "_fetch_url_text", fake_fetch)
    monkeypatch.setattr(api, "_log_model_call", fake_log)


def _give_website(api, profile_id, url="https://example.com"):
    _run(api._execute(
        "UPDATE brand_profiles SET website_url = ? WHERE id = ?", (url, profile_id)))


class TestRegenerateEverything:
    def test_regenerate_researches_applies_and_regenerates_angles(self, api, monkeypatch):
        profile = _make_profile(api, ANON, name="Regen All")
        _give_website(api, profile["id"])
        calls = []
        _fake_research(api, monkeypatch,
                       {"brand_description": "Freshly researched desc"},
                       CANNED_ANGLES, calls)
        out = _run(api.regenerate_everything(profile_id=profile["id"], user_id=ANON))
        assert out["status"] == "approved"
        assert out["version"] == (profile.get("version") or 1) + 1
        assert out["brand_description"] == "Freshly researched desc"
        assert calls == ["app_profile_refresh", "content_angles"]
        assert out["research_sources"] == [
            {"label": "website", "url": "https://example.com",
             "chars": len("research text about the app"), "ok": True},
        ]
        listed = _run(api.list_content_angles(profile_id=profile["id"], user_id=ANON))
        assert [a["label"] for a in listed["angles"]] == ["Stop stalling on starts"]

    def test_regenerate_404s_for_unknown_profiles(self, api):
        with pytest.raises(HTTPException) as err:
            _run(api.regenerate_everything(profile_id=str(uuid.uuid4()), user_id=ANON))
        assert err.value.status_code == 404

    def test_regenerate_400s_without_source_urls(self, api, monkeypatch):
        profile = _make_profile(api, ANON, name="No Sources")
        calls = []
        _fake_research(api, monkeypatch, {"brand_description": "x"}, CANNED_ANGLES, calls)
        with pytest.raises(HTTPException) as err:
            _run(api.regenerate_everything(profile_id=profile["id"], user_id=ANON))
        assert err.value.status_code == 400
        assert calls == []

    def test_refresh_still_stages_pending_without_touching_live_fields(self, api, monkeypatch):
        """
        The research extraction must not change refresh: the proposal is
        staged for review and the live profile stays exactly as it was.
        """
        import json
        profile = _make_profile(api, ANON, name="Refresh Intact")
        before = _run(api.get_app_profile(profile["id"], ANON))
        _give_website(api, profile["id"])
        calls = []
        _fake_research(api, monkeypatch,
                       {"brand_description": "Pending desc"},
                       CANNED_ANGLES, calls)
        out = _run(api.refresh_app_profile(profile_id=profile["id"], user_id=ANON))
        assert out["status"] == "draft"
        assert out["brand_description"] == before["brand_description"]
        pending = out.get("pending_research") or {}
        if isinstance(pending, str):
            pending = json.loads(pending)
        assert pending.get("brand_description") == "Pending desc"
        assert out["research_sources"] == [
            {"label": "website", "url": "https://example.com",
             "chars": len("research text about the app"), "ok": True},
        ]
        assert calls == ["app_profile_refresh"]


class TestRecommendations:
    def test_facets_include_angle_goal_guidance_without_replacing_objectives(self, api):
        result = _run(api.template_facets(user_id=ANON))
        assert result["objectives"] == api.template_library.VIDEO_OBJECTIVES
        assert result["angle_goal_recommendations"] == {
            kind: list(goals)
            for kind, goals in api.template_library.ANGLE_GOAL_RECOMMENDATIONS.items()
        }
        assert result["objective_outcomes"] == api.template_library.OBJECTIVE_OUTCOMES

    def test_recommendations_returned_for_profile(self, api):
        profile = _approve_profile(api, name="Reco App")
        result = _run(api.recommend_templates(profile_id=profile["id"], user_id=ANON))
        assert result["recommendations"]
        top = result["recommendations"][0]
        for key in ("template", "why_it_fits", "target_audience", "required_assets",
                    "suggested_duration", "limitations"):
            assert key in top

    def test_the_picker_returns_exactly_three(self, api):
        """
        The angle/goal step shows exactly three template cards, always (ADR
        0096): the scored top three, from the longest list available — never
        fewer when the library offers more, and never more when a client asks
        for more. A limit can only ask for fewer than three.
        """
        profile = _approve_profile(api, name="Reco App Three")
        result = _run(api.recommend_templates(profile_id=profile["id"], user_id=ANON))
        assert len(result["recommendations"]) == 3
        asked = _run(api.recommend_templates(profile_id=profile["id"], limit=30, user_id=ANON))
        assert len(asked["recommendations"]) == 3, "a client limit cannot offer a fourth card"
        asked_two = _run(api.recommend_templates(profile_id=profile["id"], limit=2, user_id=ANON))
        assert len(asked_two["recommendations"]) == 2, "asking for fewer than three is honoured"

    def test_only_usable_templates_recommended(self, api):
        profile = _approve_profile(api, name="Reco App 2")
        result = _run(api.recommend_templates(profile_id=profile["id"], user_id=ANON))
        assert all(r["template"]["is_usable"] for r in result["recommendations"])

    def test_archived_templates_never_recommended(self, api):
        import uuid as _uuid
        archived_id = str(_uuid.uuid4())
        _run(api._execute(
            "INSERT INTO hook_templates (id, name, category, origin, required_assets, "
            "archived, created_at, updated_at, user_id) VALUES (?, 'Archived QA', 'other', "
            "'custom', ?, 1, '', '', ?)",
            (archived_id, '["character_reference"]', ANON)))
        profile = _approve_profile(api, name="Reco App 3")
        result = _run(api.recommend_templates(profile_id=profile["id"], user_id=ANON))
        assert archived_id not in [r["template"]["id"] for r in result["recommendations"]]
        _run(api._execute("DELETE FROM hook_templates WHERE id = ?", (archived_id,)))

    def test_demonstration_angle_returns_face_only_templates(self, api):
        """
        The interface-led demo templates are gone, so a demonstration angle
        can no longer prefer them. What it must still guarantee: every
        recommendation is usable with nothing but a character reference, and
        no limitation names a retired upload.
        """
        from models import CreateContentAngleRequest
        profile = _approve_profile(api, name="Reco App 4")
        angle = _run(api.create_manual_content_angle(
            profile_id=profile["id"],
            payload=CreateContentAngleRequest(
                kind="feature_demonstration", label="Demo",
                target_audience="Busy professionals", user_problem="No structure",
                app_feature="Task timer"),
            user_id=ANON,
        ))
        result = _run(api.recommend_templates(
            profile_id=profile["id"], angle_id=angle["id"],
            objective="demonstrate_feature", user_id=ANON))
        assert result["recommendations"]
        # Curated scope: other tests in this shared database create custom
        # rows with retired requirements, which recommendations correctly
        # include until those rows are edited under the face-only rule.
        curated = [r for r in result["recommendations"]
                   if r["template"].get("origin") == "curated"]
        assert curated
        for r in curated:
            assert r["required_assets"] == ["character_reference"], r
            assert not any(
                retired in lim
                for lim in r["limitations"]
                for retired in ("screenshot", "screen recording", "logo")
            ), r["limitations"]
        top = result["recommendations"][0]
        assert top["app_feature"] == "Task timer"

    def test_recommendations_sorted_by_score_desc(self, api):
        profile = _approve_profile(api, name="Reco App 5")
        result = _run(api.recommend_templates(profile_id=profile["id"], user_id=ANON))
        scores = [r["score"] for r in result["recommendations"]]
        assert scores == sorted(scores, reverse=True)

    def test_scores_stay_within_zero_to_ten(self, api):
        # The template step shows "Fit X/10", so no recommendation may
        # leave the scale in either direction.
        profile = _approve_profile(api, name="Reco Bounds")
        result = _run(api.recommend_templates(profile_id=profile["id"], limit=30, user_id=ANON))
        assert result["recommendations"], "expected seeded templates to recommend"
        for r in result["recommendations"]:
            assert 0.0 <= r["score"] <= 10.0

    def test_limit_respected(self, api):
        profile = _approve_profile(api, name="Reco App 6")
        result = _run(api.recommend_templates(profile_id=profile["id"], limit=3, user_id=ANON))
        assert len(result["recommendations"]) == 3

    def test_unknown_angle_is_404(self, api):
        import uuid as _uuid
        profile = _approve_profile(api, name="Reco App 7")
        with pytest.raises(HTTPException) as err:
            _run(api.recommend_templates(
                profile_id=profile["id"], angle_id=str(_uuid.uuid4()), user_id=ANON))
        assert err.value.status_code == 404

    def test_draft_profile_is_refused(self, api):
        """
        Ranking templates against unreviewed research would steer the founder's
        pick with claims nobody has verified -- the same reason every other
        studio step requires approval. The wizard only offers approved profiles
        and the profile page already says recommendations appear after approval,
        so the refusal names the fix instead of stranding anyone.
        """
        profile = _make_profile(api, ANON, name="Reco Draft")
        with pytest.raises(HTTPException) as err:
            _run(api.recommend_templates(profile_id=profile["id"], user_id=ANON))
        assert err.value.status_code == 409
        assert "approve" in str(err.value.detail).lower()


class TestSharedFitNotes:
    def test_notes_every_template_shares_are_hoisted_once(self, api):
        recs = [
            {"why_it_fits": ["Shared goal reason.", "Only on one."],
             "limitations": ["Shared bound.", "Only bound one."]},
            {"why_it_fits": ["Shared goal reason.", "Only on two."],
             "limitations": ["Shared bound.", "Only bound two."]},
        ]
        shared = api._split_shared_notes(recs)
        assert shared == {
            "shared_reasons": ["Shared goal reason."],
            "shared_limitations": ["Shared bound."],
        }
        assert recs[0]["why_it_fits"] == ["Only on one."]
        assert recs[1]["why_it_fits"] == ["Only on two."]
        assert recs[0]["limitations"] == ["Only bound one."]
        assert recs[1]["limitations"] == ["Only bound two."]

    def test_a_card_whose_notes_are_all_shared_keeps_its_verdict(self, api):
        # The witnessed failure (Kasra's screenshot, Dec 2 2026): three
        # tailored cards earned the same given reasons (goal, category,
        # structure), two also earned a differentiating feature line, and
        # the third earned nothing else — the hoist stripped every reason
        # it had, and its WHY IT FITS heading stood over an empty body.
        # The hoist may not empty a card: a card the hoist would leave
        # with no reasons keeps its strongest (first) reason as its
        # verdict, beside the section line that also reads it.
        recs = [
            {"why_it_fits": ["Shared goal reason.", "Shared category reason.", "Only on one."],
             "limitations": ["Shared bound."]},
            {"why_it_fits": ["Shared goal reason.", "Shared category reason.", "Only on two."],
             "limitations": ["Shared bound."]},
            {"why_it_fits": ["Shared goal reason.", "Shared category reason."],
             "limitations": ["Shared bound."]},
        ]
        shared = api._split_shared_notes(recs)
        assert shared == {
            "shared_reasons": ["Shared goal reason.", "Shared category reason."],
            "shared_limitations": ["Shared bound."],
        }
        assert recs[0]["why_it_fits"] == ["Only on one."]
        assert recs[1]["why_it_fits"] == ["Only on two."]
        assert recs[2]["why_it_fits"] == ["Shared goal reason."]
        # Same guard on limitations: the third card's only limitation was
        # shared, so it keeps it rather than standing bare.
        assert recs[2]["limitations"] == ["Shared bound."]

    def test_nothing_hoisted_from_a_single_recommendation(self, api):
        recs = [{"why_it_fits": ["Only reason."], "limitations": ["Only bound."]}]
        shared = api._split_shared_notes(recs)
        assert shared == {"shared_reasons": [], "shared_limitations": []}
        assert recs[0]["why_it_fits"] == ["Only reason."]
        assert recs[0]["limitations"] == ["Only bound."]

    def test_recommendations_response_carries_shared_notes(self, api):
        profile = _approve_profile(api, name="Reco Shared")
        result = _run(api.recommend_templates(profile_id=profile["id"], user_id=ANON))
        assert result["shared_reasons"] is not None
        assert result["shared_limitations"] is not None
        for r in result["recommendations"]:
            # A shared note never repeats on a card that has anything of
            # its own. The one exception is the bare-card guard (Dec 2
            # 2026): a card whose notes were ALL shared keeps its
            # strongest as its only line, so no card stands empty under
            # its heading — in this very fixture one card's only reason
            # is the shared no-category note, and the old blanket
            # invariant is what let that card ship bare.
            for reason in r["why_it_fits"]:
                if reason in result["shared_reasons"]:
                    assert r["why_it_fits"] == [reason]
            for lim in r["limitations"]:
                if lim in result["shared_limitations"]:
                    assert r["limitations"] == [lim]


class TestFeedbackInfluence:
    def _target(self, api, profile):
        # The endpoint always returns the top three (ADR 0096), so the target
        # comes from that visible list while the verdicts are re-scored across
        # the whole library below.
        baseline = _run(api.recommend_templates(
            profile_id=profile["id"], user_id=ANON
        ))
        target = baseline["recommendations"][0]
        return baseline, target["template"]["id"], target["score"]

    def _record(self, api, profile, template_id, event, reason="", signal="", step=""):
        from models import FeedbackRequest
        return _run(api.record_feedback(
            FeedbackRequest(
                event=event,
                reason=reason,
                signal=signal,
                step=step,
                brand_profile_id=profile["id"],
                template_id=template_id,
            ),
            ANON,
        ))

    def _scored(self, api, profile):
        """Every template, scored, in rank order — behind the top-3 cap."""
        rows = _run(api._fetch_all(
            "SELECT * FROM hook_templates "
            "WHERE (user_id = ? OR user_id = 'system') "
            "AND archived = 0 AND review_status = 'approved' "
            "AND opening_structure IS NOT NULL AND opening_structure != ''",
            (ANON,),
        ))
        verdict_rows = self._verdict_rows(api, profile)
        scored = []
        for row in rows:
            result = api._score_template_for_angle(row, profile, None, "", verdict_rows)
            scored.append({
                "template": {"id": row["id"], "name": row.get("name") or ""},
                "score": result["score"],
                "why_it_fits": result["reasons"],
                "limitations": result["limitations"],
                "verdicts": result["verdicts"],
                "retired": result["retired"],
            })
        scored.sort(key=lambda r: (r["retired"], -r["score"], r["template"]["name"]))
        return scored

    def _verdict_rows(self, api, profile):
        """The profile's parsed verdict rows, mirroring the endpoint's read."""
        import json as _json
        rows = _run(api._fetch_all(
            "SELECT vv.verdict AS verdict, vv.bundle AS bundle "
            "FROM video_verdicts vv "
            "JOIN generations g ON g.id = vv.generation_id "
            "WHERE g.brand_profile_id = ? AND vv.user_id = ? "
            "ORDER BY vv.updated_at DESC LIMIT 200",
            (profile["id"], ANON),
        ))
        parsed = []
        for row in rows:
            bundle = row.get("bundle")
            if isinstance(bundle, str):
                try:
                    bundle = _json.loads(bundle)
                except (TypeError, ValueError):
                    bundle = None
            parsed.append({"verdict": row.get("verdict"),
                           "bundle": bundle if isinstance(bundle, dict) else {}})
        return parsed

    def _seed_verdict(self, api, profile, template_id, verdict):
        """A finished render on this profile, judged whole (ADR 0124)."""
        import json as _json
        from models import now_iso
        generation_id = str(uuid.uuid4())
        now = now_iso()
        _run(api._execute(
            "INSERT INTO generations (id, user_id, brand_profile_id, template_id, "
            "template_version, status, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, 3, 'completed', ?, ?)",
            (generation_id, ANON, profile["id"], template_id, now, now),
        ))
        bundle = {"opening_visual": {"template_id": template_id, "template_version": 3}}
        _run(api._execute(
            "INSERT INTO video_verdicts (generation_id, user_id, verdict, bundle, "
            "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (generation_id, ANON, verdict, _json.dumps(bundle), now, now),
        ))
        return generation_id

    def _after(self, api, profile, template_id):
        return next(r for r in self._scored(api, profile) if r["template"]["id"] == template_id)

    def test_the_old_record_no_longer_moves_a_template_score(self, api):
        # ADR 0127: the per-element record (template rejections, thumbs)
        # is kept as the founder's record, but ranking stopped reading it —
        # only whole-video verdicts move a template now.
        profile = _approve_profile(api, name="Feedback Record Only")
        _, template_id, before = self._target(api, profile)
        self._record(api, profile, template_id, "template_rejected", reason="hook_too_weak")
        self._record(api, profile, template_id, "template_rejected", reason="hook_too_weak")
        self._record(api, profile, template_id, "thumb_up", step="template")
        self._record(api, profile, template_id, "thumb_down", step="template")
        updated = self._after(api, profile, template_id)
        assert updated["score"] == pytest.approx(before)
        assert updated["verdicts"]["worked"] == 0
        assert updated["verdicts"]["didnt_work"] == 0
        assert updated["verdicts"]["delta"] == 0

    def test_a_worked_verdict_raises_score_and_names_it(self, api):
        profile = _approve_profile(api, name="Verdict Success")
        _, template_id, before = self._target(api, profile)
        self._seed_verdict(api, profile, template_id, "up")
        updated = self._after(api, profile, template_id)
        assert updated["score"] == pytest.approx(min(10.0, before + 1.0))
        assert updated["verdicts"]["worked"] == 1
        assert any("worked 1 time(s)" in r for r in updated["why_it_fits"])

    def test_a_didnt_work_verdict_lowers_score_and_names_it(self, api):
        profile = _approve_profile(api, name="Verdict Flop")
        _, template_id, before = self._target(api, profile)
        self._seed_verdict(api, profile, template_id, "down")
        updated = self._after(api, profile, template_id)
        assert updated["score"] == pytest.approx(max(0.0, before - 1.5))
        assert updated["verdicts"]["didnt_work"] == 1
        assert any("didn't work 1 time(s)" in lim for lim in updated["limitations"])

    def test_recommendations_carry_the_templates_verdict_evidence(self, api):
        profile = _approve_profile(api, name="Verdict Evidence")
        _, template_id, _ = self._target(api, profile)
        self._seed_verdict(api, profile, template_id, "up")
        self._seed_verdict(api, profile, template_id, "up")
        recs = _run(api.recommend_templates(
            profile_id=profile["id"], user_id=ANON))["recommendations"]
        target = next(r for r in recs if r["template"]["id"] == template_id)
        assert target["verdict_evidence"]["wins"] == 2
        assert target["verdict_evidence"]["flops"] == 0
        # A template with no finished-video verdicts carries no evidence.
        others = [r for r in recs if r["template"]["id"] != template_id]
        assert all(r["verdict_evidence"] is None for r in others)

    def test_feedback_is_capped_and_template_scoped(self, api):
        import feedback as feedback_mod
        profile = _approve_profile(api, name="Feedback Cap")
        _, template_id, _ = self._target(api, profile)
        rows = [
            {
                "event": "template_rejected",
                "signal": "",
                "reason": "hook_too_weak",
                "template_id": template_id,
            }
            for _ in range(10)
        ]
        rows.append({
            "event": "template_rejected",
            "signal": "",
            "reason": "hook_too_weak",
            "template_id": "another-template",
        })
        facts = feedback_mod.template_feedback_adjustment(rows, template_id)
        assert facts["explicit_rejections"] == 10
        assert facts["delta"] == pytest.approx(-6.0)

    def test_prompt_context_uses_counts_and_stated_reasons_only(self, api):
        import feedback as feedback_mod
        summary = feedback_mod.summarize_profile_feedback([
            {
                "event": "template_rejected",
                "signal": "",
                "reason": "hook_too_weak",
                "template_id": "template-one",
            },
            {
                "event": "video_regenerated",
                "signal": "regenerated",
                "reason": "",
                "template_id": "template-one",
            },
            {
                "event": "thumb_down",
                "step": "plan",
                "template_id": "template-one",
            },
        ], "template-one")
        section = feedback_mod.build_profile_feedback_section(summary)
        assert "Template rejections: 1." in section
        assert "hook too weak (1)" in section
        assert "regenerated" not in section
        # Component verdicts travel only through their own stage.
        assert summary["total"] == 2
        assert "thumb" not in section.lower()


class TestGoalFeedback:
    def test_verdicts_group_by_kind_and_objective(self):
        import feedback as feedback_mod
        summary = feedback_mod.summarize_angle_feedback([
            {"kind": "problem_solution", "objective": "demonstrate_feature",
             "event": "thumb_up", "step": "goal"},
            {"kind": "problem_solution", "objective": "demonstrate_feature",
             "event": "thumb_up", "step": "goal"},
            {"kind": "founder_story", "objective": "demonstrate_feature",
             "event": "thumb_down", "step": "goal"},
            # Not a verdict: never steers generation.
            {"kind": "problem_solution", "objective": "demonstrate_feature",
             "event": "video_downloaded"},
            # A verdict on another component says nothing about the goal.
            {"kind": "problem_solution", "objective": "demonstrate_feature",
             "event": "thumb_down", "step": "script"},
            {"kind": "problem_solution", "objective": "demonstrate_feature",
             "event": "thumb_down", "step": "template"},
            # Attributable to nothing: skipped, not lumped.
            {"kind": "", "objective": "", "event": "thumb_up", "step": "goal"},
        ])
        assert summary["total"] == 3
        assert summary["posted_clips"] == 0
        assert summary["posted_views"] == 0
        assert {"name": "problem_solution", "wins": 2, "flops": 0,
                "adoptions": 0, "abandonments": 0,
                "posted": 0, "views": 0} in summary["kinds"]
        assert {"name": "founder_story", "wins": 0, "flops": 1,
                "adoptions": 0, "abandonments": 0,
                "posted": 0, "views": 0} in summary["kinds"]
        assert {"name": "demonstrate_feature", "wins": 2, "flops": 1,
                "adoptions": 0, "abandonments": 0,
                "posted": 0, "views": 0} in summary["objectives"]

    def test_empty_record_is_stated_not_silent(self):
        import feedback as feedback_mod
        section = feedback_mod.build_angle_feedback_section(
            feedback_mod.summarize_angle_feedback([]))
        assert "none recorded" in section

    def test_section_names_wins_and_flops_without_inventing_more(self):
        import feedback as feedback_mod
        section = feedback_mod.build_angle_feedback_section(
            feedback_mod.summarize_angle_feedback([
                {"kind": "problem_solution", "objective": "",
                 "event": "thumb_up", "step": "goal"},
                {"kind": "founder_story", "objective": "",
                 "event": "thumb_down", "step": "goal"},
            ]))
        assert "problem_solution (1 win(s), 0 flop(s))" in section
        assert "founder_story (0 win(s), 1 flop(s))" in section
        assert "Weak evidence, not proof" in section

    def test_posted_clips_attribute_to_kind_and_objective(self):
        import feedback as feedback_mod
        summary = feedback_mod.summarize_angle_feedback(
            [{"kind": "problem_solution", "objective": "demonstrate_feature",
              "event": "thumb_up", "step": "goal",
              "created_at": "2026-10-29T00:00:00"}],
            posted_rows=[
                {"kind": "problem_solution", "objective": "demonstrate_feature",
                 "views": 12400, "at": "2026-10-30T00:00:00"},
                {"kind": "problem_solution", "objective": "demonstrate_feature",
                 "views": None, "at": "2026-10-30T00:00:00"},
                # Posted with no attributable kind/objective: counted in the
                # totals, never lumped onto a kind.
                {"kind": "", "objective": "", "views": 50,
                 "at": "2026-10-30T00:00:00"},
            ],
        )
        kind = next(e for e in summary["kinds"]
                    if e["name"] == "problem_solution")
        assert kind["posted"] == 2
        assert kind["views"] == 12400
        objective = next(e for e in summary["objectives"]
                         if e["name"] == "demonstrate_feature")
        assert objective["posted"] == 2
        assert objective["views"] == 12400
        assert summary["posted_clips"] == 3
        assert summary["posted_views"] == 12450

    def test_posted_performance_leads_the_prompt_section(self):
        import feedback as feedback_mod
        section = feedback_mod.build_angle_feedback_section(
            feedback_mod.summarize_angle_feedback(
                [{"kind": "problem_solution", "objective": "",
                  "event": "thumb_up", "step": "goal"}],
                posted_rows=[
                    {"kind": "problem_solution", "objective": "",
                     "views": 12400, "at": "2026-10-30T00:00:00"},
                ],
            ))
        assert "POSTED PERFORMANCE" in section
        assert section.index("POSTED PERFORMANCE") < \
            section.index("PAST VERDICTS")
        assert "12.4k views" in section

    def test_old_verdicts_decay_below_fresh_ones(self):
        import feedback as feedback_mod
        summary = feedback_mod.summarize_angle_feedback(
            [{"kind": "stale_kind", "objective": "",
              "event": "thumb_up", "step": "goal",
              "created_at": "2025-01-01T00:00:00"},
             {"kind": "fresh_kind", "objective": "",
              "event": "thumb_up", "step": "goal",
              "created_at": "2026-10-29T00:00:00"}],
            now="2026-10-30T00:00:00",
        )
        # Raw counts stay exact — only the order decays.
        assert {"name": "stale_kind", "wins": 1, "flops": 0,
                "adoptions": 0, "abandonments": 0,
                "posted": 0, "views": 0} in summary["kinds"]
        names = [e["name"] for e in summary["kinds"]]
        assert names.index("fresh_kind") < names.index("stale_kind")

    def test_ninety_day_old_verdict_steers_half_as_hard(self):
        import feedback as feedback_mod
        assert feedback_mod._decay_weight("2026-10-30T00:00:00",
                                          "2026-10-30T00:00:00") == 1.0
        assert feedback_mod._decay_weight("2026-07-31T12:00:00",
                                          "2026-10-29T12:00:00") == 0.5
        # Undated rows are treated as fresh, never dropped.
        assert feedback_mod._decay_weight(None) == 1.0

    def test_pairs_attribute_the_intersection_not_each_axis(self):
        import feedback as feedback_mod
        summary = feedback_mod.summarize_angle_feedback([
            {"kind": "problem_solution", "objective": "demonstrate_feature",
             "event": "thumb_up", "step": "goal"},
            {"kind": "problem_solution", "objective": "build_trust",
             "event": "thumb_down", "step": "goal"},
        ])
        pair = next(e for e in summary["pairs"]
                    if e["kind"] == "problem_solution"
                    and e["objective"] == "demonstrate_feature")
        assert pair["wins"] == 1
        assert pair["flops"] == 0
        flop_pair = next(e for e in summary["pairs"]
                         if e["objective"] == "build_trust")
        assert flop_pair["flops"] == 1
        # A verdict naming only a kind never invents a pair.
        assert all(e["kind"] and e["objective"] for e in summary["pairs"])

    def test_pairs_carry_posted_clips_and_lead_with_them(self):
        import feedback as feedback_mod
        section = feedback_mod.build_angle_feedback_section(
            feedback_mod.summarize_angle_feedback(
                [{"kind": "problem_solution",
                  "objective": "demonstrate_feature",
                  "event": "thumb_up", "step": "goal"}],
                posted_rows=[
                    {"kind": "problem_solution",
                     "objective": "demonstrate_feature",
                     "views": 12400, "at": "2026-10-30T00:00:00"},
                ],
            ))
        assert "problem_solution × demonstrate_feature" in section
        assert section.index("Proven pairs") < section.index("Angle kinds")

    def test_thin_evidence_invites_one_untried_kind(self):
        import feedback as feedback_mod
        thin = feedback_mod.build_angle_feedback_section(
            feedback_mod.summarize_angle_feedback([
                {"kind": "problem_solution", "objective": "",
                 "event": "thumb_up", "step": "goal"},
            ]))
        assert "propose one untried kind" in thin
        rich = feedback_mod.build_angle_feedback_section(
            feedback_mod.summarize_angle_feedback([
                {"kind": "problem_solution", "objective": "",
                 "event": "thumb_up", "step": "goal"},
                {"kind": "founder_story", "objective": "",
                 "event": "thumb_up", "step": "goal"},
                {"kind": "social_proof", "objective": "",
                 "event": "thumb_up", "step": "goal"},
            ]))
        assert "propose one untried kind" not in rich

    def test_angle_feedback_joins_posted_generation_views(self, api):
        import uuid as _uuid
        profile = _make_profile(api, ANON, name="Posted Probe")
        angle_id = str(_uuid.uuid4())
        _run(api._execute(
            "INSERT INTO content_angles (id, brand_profile_id, kind, label, "
            "created_at, user_id, origin) VALUES (?, ?, 'problem_solution', "
            "'Probe angle', '2026-10-29T00:00:00', ?, 'generated')",
            (angle_id, profile["id"], ANON),
        ))
        project_id = str(_uuid.uuid4())
        _run(api._execute(
            "INSERT INTO studio_projects (id, brand_profile_id, "
            "content_angle_id, objective, user_id) VALUES (?, ?, ?, "
            "'demonstrate_feature', ?)",
            (project_id, profile["id"], angle_id, ANON),
        ))
        _run(api._execute(
            "INSERT INTO generations (id, studio_project_id, brand_profile_id, "
            "status, tiktok_url, tiktok_views, tiktok_views_at, user_id) "
            "VALUES (?, ?, ?, 'completed', "
            "'https://www.tiktok.com/@probe/video/1', 12400, "
            "'2026-10-30T00:00:00', ?)",
            (str(_uuid.uuid4()), project_id, profile["id"], ANON),
        ))
        # Unposted renders are commitment, not performance: no link, no count.
        _run(api._execute(
            "INSERT INTO generations (id, studio_project_id, brand_profile_id, "
            "status, tiktok_views, user_id) VALUES (?, ?, ?, 'completed', "
            "100, ?)",
            (str(_uuid.uuid4()), project_id, profile["id"], ANON),
        ))
        summary = _run(api._angle_feedback_for_profile(profile["id"], ANON))
        kind = next(e for e in summary["kinds"]
                    if e["name"] == "problem_solution")
        assert kind["posted"] == 1
        assert kind["views"] == 12400


class TestCrossUserIsolation:
    def test_another_users_custom_template_is_hidden(self, api):
        import uuid as _uuid
        mine = str(_uuid.uuid4())
        _run(api._execute(
            "INSERT INTO hook_templates (id, name, category, origin, required_assets, "
            "created_at, updated_at, user_id) VALUES (?, 'Private QA Template', 'other', "
            "'custom', ?, '', '', ?)",
            (mine, '["character_reference"]', OTHER_USER),
        ))
        theirs = _run(api.list_templates(user_id=ANON))
        assert mine not in [t["id"] for t in theirs["templates"]]
        # The owner-scoped template lookup in create_studio_project is the
        # remaining write-path that fetches by id; it must 404 cross-user.
        from models import BrandProfileCreateRequest, ApproveAppProfileRequest, CreateStudioProjectRequest
        profile = _run(api.create_brand(payload=BrandProfileCreateRequest(
            brand_name="Iso Probe",
            brand_description="A focus timer for people who stall on starting.",
            core_features=["Task timer"],
            usage_moments=["Starting a task"],
            outcome_statements=[{
                "outcome": "Starting without stalling on setup",
                "who_feels_it": "people who stall on starting",
                "from_feature": "Task timer",
                "how_it_helps": "The timer starts in one tap so there is nothing to set up",
            }],
        ), user_id=ANON))
        _run(api.approve_app_profile(
            profile_id=profile["id"], payload=ApproveAppProfileRequest(), user_id=ANON))
        with pytest.raises(HTTPException) as err:
            _run(api.create_studio_project(payload=CreateStudioProjectRequest(
                brand_profile_id=profile["id"], template_id=mine), user_id=ANON))
        assert err.value.status_code == 404
        _run(api._execute("DELETE FROM hook_templates WHERE id = ?", (mine,)))

    def test_curated_templates_visible_to_everyone(self, api):
        listing = _run(api.list_templates(user_id=OTHER_USER))
        assert len(listing["templates"]) >= 10

    def test_another_users_profile_is_404(self, api):
        profile = _make_profile(api, ANON, name="Secret App")
        with pytest.raises(HTTPException) as err:
            _run(api.list_content_angles(profile_id=profile["id"], user_id=OTHER_USER))
        assert err.value.status_code == 404
        with pytest.raises(HTTPException) as err2:
            _run(api.recommend_templates(profile_id=profile["id"], user_id=OTHER_USER))
        assert err2.value.status_code == 404


def _brand_fake(names=("ZZZ Brand Hook One", "ZZZ Brand Hook Two")):
    """Stub generate_brand_templates: valid drafts, no network."""
    async def fake(profile, angles=None, count=10, objective="", component_feedback=None,
                   angle=None):
        return [
            {
                "name": name,
                "category": "pain-point-question",
                "objective": "address_user_problem",
                "opening_structure": f"Open on {name}.",
                "hook_seconds": 3,
                "continuation_structure": "Then the fix.",
                "cta_pattern": "Try it.",
                "visual_style": "Talking head.",
                "camera_pacing": "Steady.",
                "content_slots": {"app_feature": "Task timer", "cta": "Try it free"},
                "default_duration": 20,
            }
            for name in names
        ]
    return fake


def _approve_profile(api, name):
    profile = _make_profile(api, ANON, name=name)
    _run(api.approve_app_profile(profile_id=profile["id"], payload={}, user_id=ANON))
    return profile


def _clean_brand_rows(api, profile_id):
    _run(api._execute("DELETE FROM hook_templates WHERE brand_profile_id = ?", (profile_id,)))
    _run(api._execute("DELETE FROM brand_profiles WHERE id = ?", (profile_id,)))


class TestBrandTailoredTemplates:
    """
    Tailored templates generate per (profile, selected objective) when the
    wizard asks — never at approve time, where no objective exists. Runs
    last in this file so its rows cannot pollute the shared database for
    earlier tests — and still cleans up regardless.
    """

    def test_generates_scoped_usable_templates_for_the_objective(self, api, monkeypatch):
        from models import ObjectiveTemplatesRequest
        monkeypatch.setattr(api, "generate_brand_templates", _brand_fake())
        profile = _approve_profile(api, "ZZZ Brand App")
        result = _run(api.ensure_objective_templates(
            profile_id=profile["id"],
            payload=ObjectiveTemplatesRequest(objective="address_user_problem"),
            user_id=ANON))
        assert result["generated"] is True
        assert result["objective"] == "address_user_problem"
        assert len(result["templates"]) == 2
        rows = _run(api._fetch_all(
            "SELECT name, brand_profile_id, objective, origin, review_status, required_assets "
            "FROM hook_templates WHERE brand_profile_id = ?", (profile["id"],)))
        assert {r["name"] for r in rows} == {"ZZZ Brand Hook One", "ZZZ Brand Hook Two"}
        for r in rows:
            assert r["objective"] == "address_user_problem"
            assert r["origin"] == "custom"
            assert r["review_status"] == "approved"
            assert r["required_assets"] == ["character_reference"]
        # Surfaced first in this profile's picker. The bonus is silent now —
        # the tailored set is labelled on the step — so this asserts the
        # surfacing and the absence of the bullet, not a reason string.
        recs = _run(api.recommend_templates(
            profile_id=profile["id"], objective="address_user_problem", user_id=ANON))
        mine = [r for r in recs["recommendations"]
                if r["template"].get("brand_profile_id") == profile["id"]]
        assert mine
        assert not any("Tailored for" in reason for r in mine for reason in r["why_it_fits"])
        _clean_brand_rows(api, profile["id"])

    def test_cache_hit_makes_no_model_call(self, api, monkeypatch):
        import uuid as _uuid
        from models import ObjectiveTemplatesRequest

        async def boom(*a, **k):
            raise AssertionError("model must not be called on a cache hit")

        monkeypatch.setattr(api, "generate_brand_templates", boom)
        profile = _approve_profile(api, "ZZZ Brand Cached")
        _run(api._execute(
            "INSERT INTO hook_templates (id, name, category, origin, required_assets, "
            "objective, brand_profile_id, review_status, created_at, updated_at, user_id) "
            "VALUES (?, 'ZZZ Brand Cached One', 'other', 'custom', ?, ?, ?, 'approved', '', '', ?)",
            (str(_uuid.uuid4()), '["character_reference"]',
             "address_user_problem", profile["id"], ANON)))
        result = _run(api.ensure_objective_templates(
            profile_id=profile["id"],
            payload=ObjectiveTemplatesRequest(objective="address_user_problem"),
            user_id=ANON))
        assert result["generated"] is False
        assert [t["name"] for t in result["templates"]] == ["ZZZ Brand Cached One"]
        _clean_brand_rows(api, profile["id"])

    def test_regenerate_replaces_only_its_key(self, api, monkeypatch):
        import uuid as _uuid
        from models import ObjectiveTemplatesRequest
        monkeypatch.setattr(api, "generate_brand_templates", _brand_fake(names=("ZZZ Brand New",)))
        profile = _approve_profile(api, "ZZZ Brand Replace")
        for objective, name in (("address_user_problem", "ZZZ Brand Old"),
                                ("demonstrate_feature", "ZZZ Brand Other")):
            _run(api._execute(
                "INSERT INTO hook_templates (id, name, category, origin, required_assets, "
                "objective, brand_profile_id, review_status, created_at, updated_at, user_id) "
                "VALUES (?, ?, 'other', 'custom', ?, ?, ?, 'approved', '', '', ?)",
                (str(_uuid.uuid4()), name, '["character_reference"]',
                 objective, profile["id"], ANON)))
        result = _run(api.ensure_objective_templates(
            profile_id=profile["id"],
            payload=ObjectiveTemplatesRequest(
                objective="address_user_problem", regenerate=True),
            user_id=ANON))
        assert result["generated"] is True
        rows = _run(api._fetch_all(
            "SELECT name, objective FROM hook_templates WHERE brand_profile_id = ?",
            (profile["id"],)))
        assert sorted((r["name"], r["objective"]) for r in rows) == [
            ("ZZZ Brand New", "address_user_problem"),
            ("ZZZ Brand Other", "demonstrate_feature"),
        ]
        _clean_brand_rows(api, profile["id"])

    def test_failure_returns_empty_with_error(self, api, monkeypatch):
        from models import ObjectiveTemplatesRequest

        async def boom(*a, **k):
            raise RuntimeError("model down")

        monkeypatch.setattr(api, "generate_brand_templates", boom)
        profile = _approve_profile(api, "ZZZ Brand Failure")
        result = _run(api.ensure_objective_templates(
            profile_id=profile["id"],
            payload=ObjectiveTemplatesRequest(objective="address_user_problem"),
            user_id=ANON))
        assert result["templates"] == []
        assert result["generated"] is False
        assert result["error"]
        _clean_brand_rows(api, profile["id"])

    def test_empty_objective_is_refused(self, api):
        from models import ObjectiveTemplatesRequest
        profile = _approve_profile(api, "ZZZ Brand Empty")
        with pytest.raises(HTTPException) as err:
            _run(api.ensure_objective_templates(
                profile_id=profile["id"],
                payload=ObjectiveTemplatesRequest(objective=""),
                user_id=ANON))
        assert err.value.status_code == 400
        _clean_brand_rows(api, profile["id"])

    def test_unapproved_profile_is_refused(self, api):
        from models import ObjectiveTemplatesRequest
        profile = _make_profile(api, ANON, name="ZZZ Brand Draft")
        with pytest.raises(HTTPException) as err:
            _run(api.ensure_objective_templates(
                profile_id=profile["id"],
                payload=ObjectiveTemplatesRequest(objective="address_user_problem"),
                user_id=ANON))
        assert err.value.status_code == 409
        _run(api._execute("DELETE FROM brand_profiles WHERE id = ?", (profile["id"],)))

    def test_approve_never_triggers_generation(self, api, monkeypatch):
        async def boom(*a, **k):
            raise AssertionError("approve must not generate templates")

        monkeypatch.setattr(api, "generate_brand_templates", boom)
        profile = _make_profile(api, ANON, name="ZZZ Brand Decoupled")
        approved = _run(api.approve_app_profile(profile_id=profile["id"], payload={}, user_id=ANON))
        assert approved["status"] == "approved"
        rows = _run(api._fetch_all(
            "SELECT id FROM hook_templates WHERE brand_profile_id = ?", (profile["id"],)))
        assert rows == []
        _run(api._execute("DELETE FROM brand_profiles WHERE id = ?", (profile["id"],)))


class TestRegenerateContentAngles:
    """The user-facing regen buttons: replace AI angles, keep hand-written
    ones, and cycle the goal suggestions without a model call."""

    def test_regenerate_requires_approved_profile(self, api, monkeypatch):
        profile = _make_profile(api, ANON, name="Regen Draft")
        calls = []
        _canned_log(api, monkeypatch, CANNED_ANGLES, calls)
        with pytest.raises(HTTPException) as err:
            _run(api.regenerate_content_angles(profile_id=profile["id"], user_id=ANON))
        assert err.value.status_code == 409
        assert calls == []

    def test_regenerate_replaces_generated_and_keeps_manual(self, api, monkeypatch):
        """The core guarantee: a founder's hand-written angle survives a
        regeneration they requested, and the generated set is replaced."""
        from models import CreateContentAngleRequest
        profile = _make_profile(api, ANON, name="Regen Mixed")
        _run(api.approve_app_profile(profile_id=profile["id"], payload={}, user_id=ANON))
        manual = _run(api.create_manual_content_angle(
            profile_id=profile["id"],
            payload=CreateContentAngleRequest(
                label="Founder wrote this", target_audience="a", user_problem="p"),
            user_id=ANON))
        _canned_log(api, monkeypatch, CANNED_ANGLES)
        out = _run(api.regenerate_content_angles(profile_id=profile["id"], user_id=ANON))
        assert out["manual_kept"] == 1
        listed = _run(api.list_content_angles(profile_id=profile["id"], user_id=ANON))
        labels = [a["label"] for a in listed["angles"]]
        assert "Stop stalling on starts" in labels
        assert "Founder wrote this" in labels
        by_id = {a["id"]: a for a in listed["angles"]}
        assert by_id[manual["id"]]["origin"] == "manual"
        generated = [a for a in listed["angles"] if a["id"] != manual["id"]]
        assert all(a["origin"] == "generated" for a in generated)
        # Manual rows move behind the fresh generated set.
        assert listed["angles"][-1]["id"] == manual["id"]

    def test_regenerate_forwards_the_chosen_objective(self, api, monkeypatch):
        """A picked objective aims the fresh set instead of hedging."""
        from models import GenerateContentAnglesRequest
        profile = _make_profile(api, ANON, name="Regen Aimed")
        _run(api.approve_app_profile(profile_id=profile["id"], payload={}, user_id=ANON))
        seen = {}

        async def fake_generate(profile_arg, max_angles=4, angle_feedback=None, objective="", prior_angles=None):
            seen["objective"] = objective
            return [dict(a) for a in CANNED_ANGLES]

        monkeypatch.setattr(api, "generate_content_angles", fake_generate)
        _run(api.regenerate_content_angles(
            profile_id=profile["id"],
            payload=GenerateContentAnglesRequest(objective="Win back evenings"),
            user_id=ANON))
        assert seen["objective"] == "Win back evenings"

    def test_regenerate_model_failure_leaves_everything_intact(self, api, monkeypatch):
        """Generate-then-replace: a model failure deletes nothing."""
        from models import CreateContentAngleRequest
        profile = _make_profile(api, ANON, name="Regen Fails")
        _run(api.approve_app_profile(profile_id=profile["id"], payload={}, user_id=ANON))
        manual = _run(api.create_manual_content_angle(
            profile_id=profile["id"],
            payload=CreateContentAngleRequest(
                label="Keep me", target_audience="a", user_problem="p"),
            user_id=ANON))
        _failing_log(api, monkeypatch)
        with pytest.raises(HTTPException) as err:
            _run(api.regenerate_content_angles(profile_id=profile["id"], user_id=ANON))
        assert err.value.status_code == 502
        listed = _run(api.list_content_angles(profile_id=profile["id"], user_id=ANON))
        assert [a["id"] for a in listed["angles"]] == [manual["id"]]

    def test_regenerate_404s_for_unknown_profiles(self, api, monkeypatch):
        _canned_log(api, monkeypatch, CANNED_ANGLES)
        with pytest.raises(HTTPException) as err:
            _run(api.regenerate_content_angles(
                profile_id=str(uuid.uuid4()), user_id=ANON))
        assert err.value.status_code == 404

    def test_regenerate_counts_projects_on_replaced_angles(self, api, monkeypatch):
        """A regen keeps the derived angle drafts are built on: the drafts
        keep their stories, projects_affected reads 0 for this flow, and
        the kept row stands at the back of the response in rank order."""
        from models import CreateStudioProjectRequest
        profile = _make_profile(api, ANON, name="Regen Affected")
        _run(api.approve_app_profile(profile_id=profile["id"], payload={}, user_id=ANON))
        _canned_log(api, monkeypatch, CANNED_ANGLES)
        # First gen creates the derived angle this test points projects at.
        first = _run(api.generate_profile_content_angles(
            profile_id=profile["id"], user_id=ANON))
        target = first["angles"][0]
        # Two drafts on the derived angle, plus one with no angle. A draft
        # owned by another user pointing at the same id string is
        # impossible through the API (drafts require an approved profile
        # the owner can see), so ownership is enforced by the query, not
        # re-proven here.
        projects = []
        for angle_ref in (target["id"], target["id"], ""):
            projects.append(_run(api.create_studio_project(
                payload=CreateStudioProjectRequest(
                    brand_profile_id=profile["id"], content_angle_id=angle_ref),
                user_id=ANON)))

        out = _run(api.regenerate_content_angles(profile_id=profile["id"], user_id=ANON))
        # No draft loses its story in this flow, so the count reads 0 —
        # and the kept angle rides the response at the back of the fresh
        # set, behind the one fresh angle.
        assert out["projects_affected"] == 0
        assert out["angles"][-1]["id"] == target["id"]
        assert out["angles"][-1]["label"] == target["label"]
        # Each draft on the derived angle still resolves that exact angle
        # row — the lookup the studio reads make against the project.
        for project in projects[:2]:
            row = _run(api._fetch_one(
                "SELECT * FROM content_angles WHERE id = ? AND brand_profile_id = ? AND user_id = ?",
                (project["content_angle_id"], profile["id"], ANON)))
            assert row is not None
            assert row["id"] == target["id"]
            assert row["label"] == target["label"]
        out2 = _run(api.regenerate_content_angles(profile_id=profile["id"], user_id=ANON))
        # Second regen: the kept angle is referenced still, so it survives
        # again and the count still reads 0.
        assert out2["projects_affected"] == 0
        assert out2["angles"][-1]["id"] == target["id"]

    def test_regenerate_does_not_keep_unreferenced_derived_angle(self, api, monkeypatch):
        """Only referenced derived rows are kept: a derived angle no draft
        is built on is replaced by the fresh set exactly as before."""
        profile = _make_profile(api, ANON, name="Regen Unreferenced")
        _run(api.approve_app_profile(profile_id=profile["id"], payload={}, user_id=ANON))
        _canned_log(api, monkeypatch, CANNED_ANGLES)
        first = _run(api.generate_profile_content_angles(
            profile_id=profile["id"], user_id=ANON))
        stale = first["angles"][0]
        out = _run(api.regenerate_content_angles(profile_id=profile["id"], user_id=ANON))
        assert out["projects_affected"] == 0
        assert stale["id"] not in [a["id"] for a in out["angles"]]
        assert len(out["angles"]) == len(CANNED_ANGLES)

    def test_regenerate_response_matches_list_shape(self, api, monkeypatch):
        """The wizard adopts the regen response into the same state the list
        feeds: serialized rows (goal suggestions, evidence, origin) plus the
        objective map. The old raw model echo dropped all three until the
        next reload, so verdict chips vanished and goals fell back to the
        static order right after regenerating."""
        profile = _make_profile(api, ANON, name="Regen Shape")
        _run(api.approve_app_profile(profile_id=profile["id"], payload={}, user_id=ANON))
        _canned_log(api, monkeypatch, CANNED_ANGLES)
        out = _run(api.regenerate_content_angles(profile_id=profile["id"], user_id=ANON))
        assert out["manual_kept"] == 0
        assert out["objective_evidence"] == {}
        assert len(out["angles"]) == len(CANNED_ANGLES)
        row = out["angles"][0]
        assert row["origin"] == "generated"
        assert row["goal_variant"] == 0
        assert row["evidence"] == {"wins": 0, "flops": 0, "adoptions": 0,
                                      "posted": 0, "views": 0}
        assert len(row["goal_suggestions"]) == 6
        listed = _run(api.list_content_angles(profile_id=profile["id"], user_id=ANON))
        assert listed["angles"] == out["angles"]

    def test_list_serves_pair_evidence_keyed_by_kind_and_objective(self, api):
        import uuid as _uuid
        profile = _make_profile(api, ANON, name="Pair Payload")
        angle_id = str(_uuid.uuid4())
        _run(api._execute(
            "INSERT INTO content_angles (id, brand_profile_id, kind, label, "
            "created_at, user_id, origin) VALUES (?, ?, 'problem_solution', "
            "'Pair angle', '2026-10-29T00:00:00', ?, 'generated')",
            (angle_id, profile["id"], ANON),
        ))
        project_id = str(_uuid.uuid4())
        _run(api._execute(
            "INSERT INTO studio_projects (id, brand_profile_id, "
            "content_angle_id, objective, user_id) VALUES (?, ?, ?, "
            "'demonstrate_feature', ?)",
            (project_id, profile["id"], angle_id, ANON),
        ))
        _run(api._execute(
            "INSERT INTO feedback_events (id, brand_profile_id, "
            "studio_project_id, event, step, detail, created_at, user_id) "
            "VALUES (?, ?, ?, 'thumb_up', 'goal', "
            "'objective=demonstrate_feature;kind=problem_solution', "
            "'2026-10-29T00:00:00', ?)",
            (str(_uuid.uuid4()), profile["id"], project_id, ANON),
        ))
        listed = _run(api.list_content_angles(profile_id=profile["id"], user_id=ANON))
        pair = listed["pair_evidence"].get("problem_solution‖demonstrate_feature")
        assert pair is not None
        assert pair["wins"] == 1
        assert pair["posted"] == 0

    def test_generate_response_matches_list_shape(self, api, monkeypatch):
        """Same serialized-shape guarantee for the bare generate endpoint,
        which the wizard's empty-state button adopts the same way."""
        profile = _make_profile(api, ANON, name="Generate Shape")
        _run(api.approve_app_profile(profile_id=profile["id"], payload={}, user_id=ANON))
        _canned_log(api, monkeypatch, CANNED_ANGLES)
        out = _run(api.generate_profile_content_angles(profile_id=profile["id"], user_id=ANON))
        assert "objective_evidence" in out
        row = out["angles"][0]
        assert row["origin"] == "generated"
        assert len(row["goal_suggestions"]) == 6
        listed = _run(api.list_content_angles(profile_id=profile["id"], user_id=ANON))
        assert listed["angles"] == out["angles"]


class TestGoalSuggestionsCycle:
    """The Shuffle button: same six goals, deterministic next order, no model
    call, and the picked order persists on the angle row."""

    def _angle_with_kind(self, api, profile_id, kind="problem_solution"):
        from models import CreateContentAngleRequest
        return _run(api.create_manual_content_angle(
            profile_id=profile_id,
            payload=CreateContentAngleRequest(
                kind=kind, label="Shufflable", target_audience="a", user_problem="p"),
            user_id=ANON))

    def test_shuffle_cycles_deterministically_and_persists(self, api):
        profile = _make_profile(api, ANON, name="Shuffle Rider")
        angle = self._angle_with_kind(api, profile["id"])
        static = api.template_library.ANGLE_GOAL_RECOMMENDATIONS["problem_solution"]
        seen = []
        for _ in range(6):
            out = _run(api.regenerate_angle_goal_suggestions(
                profile_id=profile["id"], angle_id=angle["id"], user_id=ANON))
            assert sorted(out["suggestions"]) == sorted(static)
            assert out["suggestions"] != []
            seen.append(tuple(out["suggestions"]))
            # Persisted: the serializer computes the same order the endpoint
            # just returned, without a second shuffle call.
            listed = _run(api.list_content_angles(profile_id=profile["id"], user_id=ANON))
            row = next(a for a in listed["angles"] if a["id"] == angle["id"])
            assert row["goal_suggestions"] == list(out["suggestions"])
            assert row["goal_variant"] == out["goal_variant"]
        # The cycle repeats every three shuffles and never revisits the
        # curated order: picks 4, 5, 6 repeat picks 1, 2, 3.
        assert seen[3] == seen[0]
        assert seen[4] == seen[1]
        assert seen[5] == seen[2]
        # Every press shows an order different from the one on screen (the
        # founder-visible requirement): consecutive picks always differ, and
        # no shuffled pick equals the curated starting order.
        for i in range(5):
            assert seen[i] != seen[i + 1]
        for s in seen:
            assert list(s) != list(static)
            assert len(s) == 6

    def test_shuffle_starts_from_variant_one_not_zero(self, api):
        """Shuffle means shuffle: the first press leaves the curated order,
        so the founder always sees a change."""
        profile = _make_profile(api, ANON, name="Shuffle Start")
        angle = self._angle_with_kind(api, profile["id"])
        out = _run(api.regenerate_angle_goal_suggestions(
            profile_id=profile["id"], angle_id=angle["id"], user_id=ANON))
        assert out["goal_variant"] == 1
        static = api.template_library.ANGLE_GOAL_RECOMMENDATIONS["problem_solution"]
        assert out["suggestions"] != list(static)
        out2 = _run(api.regenerate_angle_goal_suggestions(
            profile_id=profile["id"], angle_id=angle["id"], user_id=ANON))
        assert out2["goal_variant"] == 2
        assert out2["suggestions"] != out["suggestions"]

    def test_goal_suggestions_readback_matches_saved_order(self, api):
        profile = _make_profile(api, ANON, name="Shuffle Read")
        angle = self._angle_with_kind(api, profile["id"])
        out = _run(api.regenerate_angle_goal_suggestions(
            profile_id=profile["id"], angle_id=angle["id"], user_id=ANON))
        read = _run(api.angle_goal_suggestions(
            profile_id=profile["id"], angle_id=angle["id"], user_id=ANON))
        assert read == out

    def test_shuffle_404s_for_foreign_and_missing_angles(self, api):
        profile = _make_profile(api, ANON, name="Shuffle Owner")
        p2 = _make_profile(api, OTHER_USER, name="Shuffle Stranger")
        angle = self._angle_with_kind(api, profile["id"])
        with pytest.raises(HTTPException) as err:
            _run(api.regenerate_angle_goal_suggestions(
                profile_id=p2["id"], angle_id=angle["id"], user_id=ANON))
        assert err.value.status_code == 404
        with pytest.raises(HTTPException) as err:
            _run(api.regenerate_angle_goal_suggestions(
                profile_id=profile["id"], angle_id=str(uuid.uuid4()), user_id=ANON))
        assert err.value.status_code == 404


class TestLiveAngleGoalsEndpoint:
    GOALS = [
        {"name": "address_user_problem", "description": "Gets them naming the problem out loud.", "why_it_fits": "Fits this angle.", "fit_score": 9},
        {"name": "feel_seen_and_understood", "description": "Makes them feel described.", "why_it_fits": "Fits this angle.", "fit_score": 8},
        {"name": "avoid_common_mistake", "description": "Catches them before the mistake.", "why_it_fits": "Fits this angle.", "fit_score": 7},
        {"name": "create_curiosity", "description": "Leaves them wanting the answer.", "why_it_fits": "Fits this angle.", "fit_score": 6},
        {"name": "ease_daily_moment", "description": "Makes the daily moment feel lighter.", "why_it_fits": "Fits this angle.", "fit_score": 5},
        {"name": "educate_viewers", "description": "Leaves them with one correction.", "why_it_fits": "Fits this angle.", "fit_score": 4},
    ]

    def _angle(self, api, profile_id):
        import uuid as _uuid
        angle_id = str(_uuid.uuid4())
        _run(api._execute(
            "INSERT INTO content_angles (id, brand_profile_id, kind, label, "
            "target_audience, user_problem, hook_promise, app_feature, "
            "desired_emotion, viewer_outcome, created_at, user_id, origin) "
            "VALUES (?, ?, 'problem_solution', 'Too many lists', 'Nurses', "
            "'Paperwork', 'Less admin', 'One-tap logging', 'Relief', "
            "'Less admin', '2026-10-29T00:00:00', ?, 'generated')",
            (angle_id, profile_id, ANON),
        ))
        return angle_id

    def test_live_goals_require_approved_profile(self, api, monkeypatch):
        import ai_service
        profile = _make_profile(api, ANON, name="Live Goals Unapproved")
        angle_id = self._angle(api, profile["id"])

        async def fake_goals(profile, angle):
            raise AssertionError("generated without approval")

        monkeypatch.setattr(ai_service, "generate_angle_goals", fake_goals)
        with pytest.raises(HTTPException) as err:
            _run(api.live_angle_goals(profile_id=profile["id"], angle_id=angle_id, user_id=ANON))
        assert err.value.status_code == 409

    def test_live_goals_return_angles_goals_for_approved_profile(self, api, monkeypatch):
        import ai_service
        profile = _make_profile(api, ANON, name="Live Goals Approved")
        _run(api.approve_app_profile(profile_id=profile["id"], payload={}, user_id=ANON))
        angle_id = self._angle(api, profile["id"])
        seen = {}

        async def fake_goals(profile, angle):
            seen["audience"] = angle.get("target_audience")
            return [dict(g) for g in self.GOALS]

        monkeypatch.setattr(api, "generate_angle_goals", fake_goals)
        out = _run(api.live_angle_goals(profile_id=profile["id"], angle_id=angle_id, user_id=ANON))
        assert out["angle_id"] == angle_id
        assert [g["name"] for g in out["goals"]] == [g["name"] for g in self.GOALS]
        assert seen["audience"] == "Nurses"

    def test_live_goals_404_for_missing_angle(self, api, monkeypatch):
        import ai_service
        profile = _make_profile(api, ANON, name="Live Goals Missing")
        _run(api.approve_app_profile(profile_id=profile["id"], payload={}, user_id=ANON))
        monkeypatch.setattr(ai_service, "generate_angle_goals", lambda p, a: self.GOALS)
        with pytest.raises(HTTPException) as err:
            _run(api.live_angle_goals(profile_id=profile["id"], angle_id=str(uuid.uuid4()), user_id=ANON))
        assert err.value.status_code == 404


class TestOfferedAngleHistory:
    """ADR 0132: every generated set is recorded per profile, and a later
    generation never re-offers an angle from the record — the replacement
    set differs from the set it replaces and from every earlier set."""

    SET_A = [
        {"kind": "problem_solution", "label": "Too many lists",
         "target_audience": "Busy professionals", "user_problem": "Nothing gets finished",
         "hook_promise": "Finish one thing", "app_feature": "Task timer",
         "desired_emotion": "Relief", "claims_to_respect": []},
        {"kind": "daily_life_use_case", "label": "First task focus",
         "target_audience": "Busy professionals", "user_problem": "The late start loses focus time",
         "hook_promise": "One task before the day fills", "app_feature": "Task timer",
         "desired_emotion": "Calm", "claims_to_respect": []},
    ]
    SET_B = [
        {"kind": "common_mistake", "label": "Inbox first",
         "target_audience": "Busy professionals", "user_problem": "Inbox buries urgent work",
         "hook_promise": "Which task comes first?", "app_feature": "Task timer",
         "desired_emotion": "Relief", "claims_to_respect": []},
        {"kind": "fast_tutorial", "label": "First hour",
         "target_audience": "Busy professionals", "user_problem": "Meetings eat the morning",
         "hook_promise": "Protect the first hour", "app_feature": "Task timer",
         "desired_emotion": "Focus", "claims_to_respect": []},
    ]

    def _sequence(self, monkeypatch, replies):
        import ai_service
        calls = []
        generations = []

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            calls.append(context)
            if context == "Angle title check":
                # The title judgment (Dec 3 2026) is not a generation
                # reply: it judges the settled set clean and consumes
                # none of the scripted replies.
                return {"verdicts": [
                    {"clean": True, "reason": "", "rewrite": ""}
                    for _ in range(prompt.count('. Title: "'))]}
            generations.append(context)
            return replies[len(generations) - 1]

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        return calls

    def _history_labels(self, api, profile_id):
        rows = _run(api._fetch_all(
            "SELECT label FROM offered_angle_history WHERE brand_profile_id = ?",
            (profile_id,)))
        return sorted(r["label"] for r in rows)

    def test_regeneration_records_history_and_never_reoffers(self, api, monkeypatch):
        # Approval offers SET_A. The regeneration's provider re-offers
        # SET_A verbatim; the uniqueness correction replaces it with
        # SET_B, and both sets land in the profile's history.
        calls = self._sequence(monkeypatch, [
            [dict(a) for a in self.SET_A],
            [dict(a) for a in self.SET_A],
            [dict(a) for a in self.SET_B],
        ])
        profile = _make_profile(api, ANON, name="History Rider")
        _run(api.approve_app_profile(profile_id=profile["id"], payload={}, user_id=ANON))
        out = _run(api.regenerate_content_angles(profile_id=profile["id"], user_id=ANON))
        assert [a["label"] for a in out["angles"]] == [a["label"] for a in self.SET_B]
        assert self._history_labels(api, profile["id"]) == sorted(
            [a["label"] for a in self.SET_A + self.SET_B])
        # Three generation calls (approval, the repeated offer, its
        # correction) and one title judgment per settled set
        # (Dec 3 2026).
        assert calls.count("Content angles") == 3
        assert calls.count("Angle title check") == 2

    def test_regeneration_that_only_repeats_fails_and_keeps_the_old_set(self, api, monkeypatch):
        # Both regeneration attempts re-offer the approval set: the
        # endpoint fails loudly (502) and the founder keeps SET_A —
        # a repeat is never silently written.
        calls = self._sequence(monkeypatch, [
            [dict(a) for a in self.SET_A],
            [dict(a) for a in self.SET_A],
            [dict(a) for a in self.SET_A],
        ])
        profile = _make_profile(api, ANON, name="History Stubborn")
        _run(api.approve_app_profile(profile_id=profile["id"], payload={}, user_id=ANON))
        with pytest.raises(HTTPException) as err:
            _run(api.regenerate_content_angles(profile_id=profile["id"], user_id=ANON))
        assert err.value.status_code == 502
        listed = _run(api.list_content_angles(profile_id=profile["id"], user_id=ANON))
        assert [a["label"] for a in listed["angles"]] == [a["label"] for a in self.SET_A]
        # The failed regeneration recorded nothing new.
        assert self._history_labels(api, profile["id"]) == sorted(
            [a["label"] for a in self.SET_A])
        # Three generation calls (approval and both regeneration
        # attempts); only the approval's settled set reached the
        # title judgment (Dec 3 2026) — the failed regeneration
        # raised before it.
        assert calls.count("Content angles") == 3
        assert calls.count("Angle title check") == 1


class TestGoalVerdictEvidencePayload:
    """ADR 0126: the goals payloads carry whole-video verdicts tallied per
    objective (each verdict bundle froze the goal its video was made for),
    so the goal card can show the same style of evidence line the angle
    cards show. The read is pure — it never generates goals."""

    def _seed_verdict(self, api, profile_id, objective, verdict, user_id=ANON):
        import json

        generation_id = str(uuid.uuid4())
        _run(api._execute(
            "INSERT INTO generations (id, user_id, status, brand_profile_id, "
            "created_at, updated_at) VALUES (?, ?, 'completed', ?, "
            "'2026-11-01T00:00:00', '2026-11-01T00:00:00')",
            (generation_id, user_id, profile_id),
        ))
        bundle = json.dumps({"context": {
            "objective": objective, "angle_kind": "problem_solution",
            "angle_id": "a1"}})
        _run(api._execute(
            "INSERT INTO video_verdicts (generation_id, user_id, verdict, "
            "bundle, created_at, updated_at) VALUES (?, ?, ?, ?, "
            "'2026-11-01T00:00:00', '2026-11-01T00:00:00')",
            (generation_id, user_id, verdict, bundle),
        ))

    def test_content_angles_carry_verdict_evidence_per_objective(self, api):
        profile = _make_profile(api, ANON, name="Verdict Goals", approve=True)
        other = _make_profile(api, ANON, name="Verdict Goals Other", approve=True)
        for verdict in ("up", "up", "down"):
            self._seed_verdict(api, profile["id"], "address_user_problem", verdict)
        self._seed_verdict(api, profile["id"], "create_curiosity", "up")
        # Another profile's verdicts and another user's verdicts stay out.
        self._seed_verdict(api, other["id"], "address_user_problem", "up")
        self._seed_verdict(api, profile["id"], "address_user_problem", "up",
                            user_id="someone-else")
        out = _run(api.list_content_angles(profile_id=profile["id"], user_id=ANON))
        evidence = out["verdict_objective_evidence"]
        assert evidence["address_user_problem"] == {
            "wins": 2, "flops": 1, "adoptions": 0, "posted": 0, "views": 0}
        assert evidence["create_curiosity"]["wins"] == 1

    def test_live_goals_carry_the_same_verdict_evidence(self, api, monkeypatch):
        profile = _make_profile(api, ANON, name="Verdict Live Goals", approve=True)
        angle_id = TestLiveAngleGoalsEndpoint()._angle(api, profile["id"])
        self._seed_verdict(api, profile["id"], "address_user_problem", "up")

        async def fake_goals(profile, angle):
            return [dict(g) for g in TestLiveAngleGoalsEndpoint.GOALS]

        monkeypatch.setattr(api, "generate_angle_goals", fake_goals)
        out = _run(api.live_angle_goals(
            profile_id=profile["id"], angle_id=angle_id, user_id=ANON))
        assert out["verdict_objective_evidence"]["address_user_problem"]["wins"] == 1

    def test_no_verdicts_means_an_empty_map(self, api):
        profile = _make_profile(api, ANON, name="Verdict Goals None", approve=True)
        out = _run(api.list_content_angles(profile_id=profile["id"], user_id=ANON))
        assert out["verdict_objective_evidence"] == {}


def _make_direction_angle(server, profile_id, promise):
    """Insert one generated angle row with the given opening promise."""
    angle_id = str(uuid.uuid4())
    _run(server._execute(
        "INSERT INTO content_angles (id, brand_profile_id, kind, label, "
        "target_audience, user_problem, hook_promise, app_feature, "
        "desired_emotion, viewer_outcome, created_at, user_id, origin) "
        "VALUES (?, ?, 'problem_solution', 'Angle', 'Nurses', "
        "'Paperwork', ?, 'One-tap logging', 'Relief', "
        "'Less admin', '2026-10-29T00:00:00', ?, 'generated')",
        (angle_id, profile_id, promise, ANON),
    ))
    return angle_id


class TestDirectionOptionsEndpoint:
    """Direction dropdowns follow the profile's category group."""

    def test_meditation_and_fitness_profiles_get_different_options(self, api):
        calm = _make_profile(api, ANON, name="Calm Rider", category="Meditation")
        pumped = _make_profile(api, ANON, name="Pumped Rider", category="Fitness")
        calm_out = _run(api.profile_direction_options(
            profile_id=calm["id"], user_id=ANON))
        pumped_out = _run(api.profile_direction_options(
            profile_id=pumped["id"], user_id=ANON))
        assert calm_out["group"] == "wellness"
        assert pumped_out["group"] == "fitness"
        assert calm_out["wardrobe"] != pumped_out["wardrobe"]
        for out in (calm_out, pumped_out):
            for field in ("location", "lighting", "wardrobe", "voice", "tone"):
                assert len(out[field]) == 4

    def test_missing_profile_404s(self, api):
        with pytest.raises(HTTPException) as err:
            _run(api.profile_direction_options(
                profile_id=str(uuid.uuid4()), user_id=ANON))
        assert err.value.status_code == 404

    def test_fixed_camera_offers_indoor_locations_only(self, api):
        # ADR 0220: the direction section now sits before the plan, so
        # the location list itself respects the camera setup. Fixed is
        # an indoor-only setup (ADR 0219): outdoor options and options
        # the classifier cannot place are both withheld — unknown is
        # never permission. Other fields are not the camera's business.
        calm = _make_profile(api, ANON, name="Calm Fixed", category="Meditation")
        out = _run(api.profile_direction_options(
            profile_id=calm["id"], camera_setup="fixed", user_id=ANON))
        assert out["location"] == [
            "Living room",
            "Home desk",
        ]
        assert len(out["wardrobe"]) == 4
        assert len(out["lighting"]) == 4

    def test_handheld_and_unstated_cameras_offer_every_location(self, api):
        calm = _make_profile(api, ANON, name="Calm Handheld", category="Meditation")
        full = _run(api.profile_direction_options(
            profile_id=calm["id"], user_id=ANON))
        handheld = _run(api.profile_direction_options(
            profile_id=calm["id"], camera_setup="handheld", user_id=ANON))
        assert handheld["location"] == full["location"]
        assert len(handheld["location"]) == 4

    def test_fixed_camera_still_offers_locations_when_the_angle_opens_outdoors(self, api):
        # Kasra's dead end (Nov 21 2026): with a plan and strategy already
        # generated he went BACK to change the location and the dropdown
        # was empty. The state that empties it: the chosen angle opens
        # outdoors and the camera is fixed. The angle fit removes every
        # indoor option for conflicting with the outdoor scene, then the
        # camera's indoor-only filter removes the outdoor moment the fit
        # kept — and nothing tops the list back up. The dropdown must
        # still offer the group's indoor places: under a fixed camera the
        # camera's indoor rule, not the angle's outdoor place, is the
        # place constraint on this list.
        calm = _make_profile(api, ANON, name="Calm Outdoor Angle", category="Meditation")
        angle_id = _make_direction_angle(
            api, calm["id"],
            "The person names the tight chest feeling on the park bench in the morning")
        out = _run(api.profile_direction_options(
            profile_id=calm["id"], angle_id=angle_id, camera_setup="fixed", user_id=ANON))
        assert out["location"] == [
            "Living room",
            "Home desk",
        ]

    def test_handheld_with_an_outdoor_angle_offers_the_profile_list_whole(self, api):
        # The angle's moment used to head the Location list (ADR 0084).
        # It no longer does (Kasra's order, Dec 2 2026): the angle
        # carries no place, so the list is the profile's own options
        # whole and the moment is nowhere in it — the founder picks
        # the place from the list, not from the angle.
        calm = _make_profile(api, ANON, name="Calm Moment", category="Meditation")
        angle_id = _make_direction_angle(
            api, calm["id"],
            "The person names the tight chest feeling on the park bench in the morning")
        out = _run(api.profile_direction_options(
            profile_id=calm["id"], angle_id=angle_id, camera_setup="handheld", user_id=ANON))
        assert out["location"] == [
            "Garden bench", "Living room", "Home balcony", "Home desk"]
        assert "The person names the tight chest feeling on the park bench in the morning" \
            not in out["location"]

    def _paired_group(self, locations):
        return {
            "location": locations,
            "lighting": ["Soft natural window light"],
            "wardrobe": ["Flannel pajama set", "Plain navy t-shirt",
                         "Denim jacket over a tee", "Grey crewneck sweater"],
            "voice": ["Natural friendly delivery"],
            "tone": ["friendly and natural"],
        }

    def test_first_options_drop_home_wardrobe_for_an_all_outdoor_group(
            self, api, monkeypatch):
        # Kasra's order (Nov 29 2026): wardrobe reads the location from
        # the first offer too. A group whose every location is outdoors
        # never offers sleepwear beside them.
        import template_library as tl
        group = self._paired_group(["Garden bench", "Rooftop corner",
                                    "Park table", "Beach path"])
        monkeypatch.setattr(tl, "DIRECTION_OPTIONS",
                            {name: group for name in tl.DIRECTION_OPTIONS})
        profile = _make_profile(api, ANON, name="Pairing Outdoor")
        out = _run(api.profile_direction_options(
            profile_id=profile["id"], user_id=ANON))
        assert "Flannel pajama set" not in out["wardrobe"]
        assert out["wardrobe"] == [
            "Plain navy t-shirt", "Denim jacket over a tee",
            "Grey crewneck sweater"]

    def test_first_options_keep_home_wardrobe_when_a_location_is_indoor(
            self, api, monkeypatch):
        # One indoor place in the group is enough: the founder may pick
        # it, and the pajamas are legitimate there.
        import template_library as tl
        group = self._paired_group(["Garden bench", "Living room",
                                    "Park table", "Beach path"])
        monkeypatch.setattr(tl, "DIRECTION_OPTIONS",
                            {name: group for name in tl.DIRECTION_OPTIONS})
        profile = _make_profile(api, ANON, name="Pairing Indoor")
        out = _run(api.profile_direction_options(
            profile_id=profile["id"], user_id=ANON))
        assert out["wardrobe"] == [
            "Flannel pajama set", "Plain navy t-shirt",
            "Denim jacket over a tee", "Grey crewneck sweater"]

    def test_first_options_pair_against_the_list_the_angle_leaves_whole(
            self, api, monkeypatch):
        # The pairing must judge the locations the founder is
        # actually offered, not the static list behind them. The
        # angle used to narrow that list first (its fit removed the
        # indoor place for contradicting its outdoor opening, and the
        # pajamas fell with it); the angle carries no place now, so
        # the offered list is the group's whole list, the indoor
        # place stands in it, and the pajamas are legitimate beside
        # it — the pairing reads the offered list and keeps them.
        import template_library as tl
        group = self._paired_group(["Garden bench", "Living room",
                                    "Park table", "Beach path"])
        monkeypatch.setattr(tl, "DIRECTION_OPTIONS",
                            {name: group for name in tl.DIRECTION_OPTIONS})
        calm = _make_profile(api, ANON, name="Pairing Fitted",
                             category="Meditation")
        angle_id = _make_direction_angle(
            api, calm["id"],
            "The person names the tight chest feeling on the park bench in the morning")
        out = _run(api.profile_direction_options(
            profile_id=calm["id"], angle_id=angle_id,
            camera_setup="handheld", user_id=ANON))
        assert "Living room" in out["location"]
        assert out["wardrobe"] == [
            "Flannel pajama set", "Plain navy t-shirt",
            "Denim jacket over a tee", "Grey crewneck sweater"]


class TestDirectionRefresh:
    """A founder can ask for a fresh list per dropdown, still profile-shaped.

    The static category lists repeat themselves across videos; a refresh
    asks the model for three new options for ONE field, grounded in the
    profile (category, usage moments, outcomes) and avoiding the options
    already shown. Pre-vetted by instruction like the static lists: no
    face or body descriptions, no claims — and saving still runs the
    normal claim check, since the dropdown is a UX constraint, not a
    trust boundary.
    """

    def _fake_refresh(self, monkeypatch, seen):
        import ai_service

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            seen["prompt"] = prompt
            return {"options": [
                "Rooftop garden at blue hour",
                "Quiet library corner, tall shelves",
                "Open-air market aisle, morning",
            ]}
        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)

    def test_refresh_returns_three_fresh_profile_shaped_options(
            self, api, monkeypatch):
        import asyncio
        import ai_service
        from models import RefreshDirectionOptionsRequest
        seen = {}
        self._fake_refresh(monkeypatch, seen)
        profile = _make_profile(api, ANON, name="Refresh Rider",
                                category="Meditation")
        out = _run(api.refresh_profile_direction_options(
            profile_id=profile["id"],
            payload=RefreshDirectionOptionsRequest(
                field="location",
                avoid=["Quiet bedroom corner with a cushion on the floor"]),
            user_id=ANON))
        assert out["field"] == "location"
        assert len(out["options"]) == 3
        assert "Quiet bedroom corner with a cushion on the floor" \
            not in out["options"]
        # Grounded in THIS profile, not generic: the prompt carries the
        # category and the usage moments the options must suit.
        assert "Meditation" in seen["prompt"]
        assert "Starting a task they have been avoiding" in seen["prompt"]

    def test_refresh_for_a_fixed_camera_filters_locations_to_indoor(
            self, api, monkeypatch):
        # ADR 0220: a refreshed location list obeys the same rule as the
        # static one. Of the fake model's three, the rooftop is outdoor
        # and is withheld; the two indoor places are kept. (A place
        # carrying no indoor signal at all is likewise withheld —
        # unknown is never permission, ADR 0219, pinned by the
        # classifier's own tests.)
        from models import RefreshDirectionOptionsRequest
        seen = {}
        self._fake_refresh(monkeypatch, seen)
        profile = _make_profile(api, ANON, name="Refresh Fixed",
                                category="Meditation")
        out = _run(api.refresh_profile_direction_options(
            profile_id=profile["id"],
            payload=RefreshDirectionOptionsRequest(
                field="location", camera_setup="fixed"),
            user_id=ANON))
        assert out["options"] == [
            "Quiet library corner, tall shelves",
            "Open-air market aisle, morning",
        ]

    def test_refresh_for_a_fixed_camera_leaves_other_fields_alone(
            self, api, monkeypatch):
        from models import RefreshDirectionOptionsRequest
        seen = {}
        self._fake_refresh(monkeypatch, seen)
        profile = _make_profile(api, ANON, name="Refresh Fixed Wardrobe",
                                category="Meditation")
        out = _run(api.refresh_profile_direction_options(
            profile_id=profile["id"],
            payload=RefreshDirectionOptionsRequest(
                field="wardrobe", camera_setup="fixed"),
            user_id=ANON))
        assert len(out["options"]) == 3

    def test_refresh_rejects_an_unknown_field(self, api, monkeypatch):
        from models import RefreshDirectionOptionsRequest
        seen = {}
        self._fake_refresh(monkeypatch, seen)
        profile = _make_profile(api, ANON, name="Refresh Reject")
        with pytest.raises(HTTPException) as err:
            _run(api.refresh_profile_direction_options(
                profile_id=profile["id"],
                payload=RefreshDirectionOptionsRequest(field="catering"),
                user_id=ANON))
        assert err.value.status_code == 400

    def test_refresh_missing_profile_404s(self, api, monkeypatch):
        from models import RefreshDirectionOptionsRequest
        seen = {}
        self._fake_refresh(monkeypatch, seen)
        with pytest.raises(HTTPException) as err:
            _run(api.refresh_profile_direction_options(
                profile_id=str(uuid.uuid4()),
                payload=RefreshDirectionOptionsRequest(field="location"),
                user_id=ANON))
        assert err.value.status_code == 404

    def test_fixed_camera_refresh_asks_for_indoor_places_and_keeps_them(self, api, monkeypatch):
        # Kasra's second failure (Nov 21 2026): with a fixed camera and
        # an angle that opens outdoors, "New options" for the location
        # produced nothing at all. The prompt demanded options fit the
        # angle's exact OUTDOOR place while the endpoint then discarded
        # every non-indoor answer — the two instructions fought and the
        # founder got an empty list. Under a fixed camera the camera's
        # indoor rule replaces the angle's place as the constraint (the
        # angle's time still binds), in the prompt and in the filter.
        import ai_service
        from models import RefreshDirectionOptionsRequest

        prompts = []

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            prompts.append(prompt)
            return {"options": [
                "Her desk by the window",
                "Quiet library corner, tall shelves",
                "Calm living room with a plant beside the chair",
            ]}

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        profile = _make_profile(api, ANON, name="Fixed Refresh", category="Meditation")
        angle_id = _make_direction_angle(
            api, profile["id"],
            "The person names the tight chest feeling on the park bench in the morning")
        out = _run(api.refresh_profile_direction_options(
            profile_id=profile["id"],
            payload=RefreshDirectionOptionsRequest(
                field="location", angle_id=angle_id, camera_setup="fixed"),
            user_id=ANON))
        assert out["options"] == [
            "Her desk by the window",
            "Quiet library corner, tall shelves",
            "Calm living room with a plant beside the chair",
        ]
        assert "FIXED" in prompts[0]
        assert "that exact place" not in prompts[0]

    def test_refresh_retries_once_when_every_first_option_conflicts(self, api, monkeypatch):
        # The other way "New options" died silently: the model's whole
        # first reply conflicts with the angle's scene (every option at
        # a clashing time of day — the one conflict the angle still
        # owns), the endpoint filtered it to nothing and returned a 200
        # with an empty list, and the page treated the empty success as
        # "nothing to do". One bounded retry — the rejected options
        # joining the avoid list — is the house pattern for generation
        # paths; the founder must end up with usable options, not
        # silence. (The conflict used to be place — all indoor against
        # an outdoor opening; the angle carries no place now, so place
        # alone no longer empties a reply.)
        import ai_service
        from models import RefreshDirectionOptionsRequest

        prompts = []
        replies = [
            {"options": [
                "Morning market aisle",
                "Midday plaza",
                "Sunrise pier",
            ]},
            {"options": [
                "Quiet garden bench",
                "Park path with tall trees",
                "Riverside steps",
            ]},
        ]

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            if context == "Direction relevance check":
                # The relevance gate's judge (Dec 5 2026) stands
                # down unanswered; it consumes no generation reply.
                return {}
            prompts.append(prompt)
            return replies[len(prompts) - 1]

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        profile = _make_profile(api, ANON, name="Retry Refresh", category="Meditation")
        angle_id = _make_direction_angle(
            api, profile["id"],
            "The person names the tight chest feeling on the park bench at night")
        out = _run(api.refresh_profile_direction_options(
            profile_id=profile["id"],
            payload=RefreshDirectionOptionsRequest(field="location", angle_id=angle_id),
            user_id=ANON))
        assert out["options"] == [
            "Quiet garden bench",
            "Park path with tall trees",
            "Riverside steps",
        ]
        assert len(prompts) == 2
        # The retry told the model what was already rejected.
        assert "Morning market aisle" in prompts[1]

    def test_refresh_fails_loudly_when_no_reply_survives(self, api, monkeypatch):
        # When even the bounded retry yields nothing usable, the answer
        # is the standard failure (ADR 0242's sentence), never a 200
        # with an empty list the page would swallow.
        import ai_service
        from models import RefreshDirectionOptionsRequest

        calls = []

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            calls.append(context)
            return {"options": [
                "Morning market aisle",
                "Midday plaza",
                "Sunrise pier",
                "Breakfast counter",
            ]}

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        profile = _make_profile(api, ANON, name="Hopeless Refresh", category="Meditation")
        angle_id = _make_direction_angle(
            api, profile["id"],
            "The person names the tight chest feeling on the park bench at night")
        with pytest.raises(HTTPException) as err:
            _run(api.refresh_profile_direction_options(
                profile_id=profile["id"],
                payload=RefreshDirectionOptionsRequest(field="location", angle_id=angle_id),
                user_id=ANON))
        assert err.value.status_code == 502
        assert err.value.detail == "AI direction options failed. Please try again."
        # Two generation calls; the relevance judge's calls ride
        # between them and change nothing here (its reply carries
        # no verdicts, so each set stands unjudged into the filter).
        assert calls.count("Direction options") == 2

    def test_refresh_failure_detail_names_no_model_internals(self, api, monkeypatch):
        # ADR 0242: the founder reads this failure beside the dropdown,
        # and the raw model error — finish reasons and all — is not a
        # sentence for them. It is not lost: _log_model_call records
        # the failure with its error server-side before the endpoint
        # converts it. The detail is the plain sentence only.
        import ai_service
        from models import RefreshDirectionOptionsRequest

        async def failing_chat_json(system_message, prompt, context, **kwargs):
            raise RuntimeError(
                "Direction options: model returned no content (finish_reason=length)")

        monkeypatch.setattr(ai_service, "_chat_json", failing_chat_json)
        profile = _make_profile(api, ANON, name="Refresh Failure")
        with pytest.raises(HTTPException) as err:
            _run(api.refresh_profile_direction_options(
                profile_id=profile["id"],
                payload=RefreshDirectionOptionsRequest(field="location"),
                user_id=ANON))
        assert err.value.status_code == 502
        assert err.value.detail == "AI direction options failed. Please try again."

    def _fake_wardrobe_refresh(self, monkeypatch, prompts, replies):
        import ai_service

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            prompts.append(prompt)
            return replies[min(len(prompts) - 1, len(replies) - 1)]
        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)

    def test_wardrobe_refresh_reads_the_current_location(self, api, monkeypatch):
        # Kasra's order (Nov 29 2026): a wardrobe refresh is grounded in
        # the founder's picked place — the prompt names it and holds
        # every outfit to it, and a home-only option in the reply is
        # filtered out for an outdoor place, like the location filters.
        from models import RefreshDirectionOptionsRequest
        prompts = []
        self._fake_wardrobe_refresh(monkeypatch, prompts, [
            {"options": [
                "Flannel pajama set",
                "Plain navy t-shirt",
                "Denim jacket over a tee",
            ]},
        ])
        profile = _make_profile(api, ANON, name="Wardrobe Outdoor",
                                category="Meditation")
        out = _run(api.refresh_profile_direction_options(
            profile_id=profile["id"],
            payload=RefreshDirectionOptionsRequest(
                field="wardrobe", location="Garden bench"),
            user_id=ANON))
        assert out["options"] == [
            "Plain navy t-shirt",
            "Denim jacket over a tee",
        ]
        # One generation call; the relevance judge's call rides
        # after it (Dec 5 2026) and its options-shaped reply leaves
        # the set unjudged.
        assert len(prompts) == 2
        assert "Garden bench" in prompts[0]
        assert "suit that exact place" in prompts[0]

    def test_wardrobe_refresh_retries_then_fails_when_every_option_is_home_only(
            self, api, monkeypatch):
        # The pairing filter feeds the endpoint's standing bounded
        # retry: an all-sleepwear reply against an outdoor place is
        # rejected whole, the rejected options join the avoid list, and
        # a second all-sleepwear reply ends in the loud 502 — never an
        # empty success.
        from models import RefreshDirectionOptionsRequest
        prompts = []
        self._fake_wardrobe_refresh(monkeypatch, prompts, [
            {"options": [
                "Flannel pajama set",
                "Striped pyjamas",
                "Long nightgown",
                "Bathrobe and slippers",
            ]},
        ])
        profile = _make_profile(api, ANON, name="Wardrobe Hopeless",
                                category="Meditation")
        with pytest.raises(HTTPException) as err:
            _run(api.refresh_profile_direction_options(
                profile_id=profile["id"],
                payload=RefreshDirectionOptionsRequest(
                    field="wardrobe", location="Garden bench"),
                user_id=ANON))
        assert err.value.status_code == 502
        assert err.value.detail == "AI direction options failed. Please try again."
        # Two generation calls; the relevance judge's call rides
        # after the first only (Dec 5 2026) — the retry's reply
        # repeats the banned set, so the duplicate guard raises
        # before any second judging. The retry's generation
        # prompt is the third recorded prompt.
        assert len(prompts) == 3
        assert "Flannel pajama set" in prompts[2]

    def test_wardrobe_refresh_with_an_indoor_location_filters_nothing(
            self, api, monkeypatch):
        # Home clothing is legitimate indoors: the prompt still names
        # the place, but the deterministic ban never fires.
        from models import RefreshDirectionOptionsRequest
        prompts = []
        self._fake_wardrobe_refresh(monkeypatch, prompts, [
            {"options": [
                "Flannel pajama set",
                "Plain navy t-shirt",
                "Denim jacket over a tee",
            ]},
        ])
        profile = _make_profile(api, ANON, name="Wardrobe Indoor",
                                category="Meditation")
        out = _run(api.refresh_profile_direction_options(
            profile_id=profile["id"],
            payload=RefreshDirectionOptionsRequest(
                field="wardrobe", location="Living room"),
            user_id=ANON))
        assert len(out["options"]) == 3
        assert "Flannel pajama set" in out["options"]
        assert "Living room" in prompts[0]

    def test_wardrobe_refresh_without_a_location_behaves_as_before(
            self, api, monkeypatch):
        # No location supplied: no place in the prompt, no filtering —
        # the refresh is exactly the one that shipped before the order.
        from models import RefreshDirectionOptionsRequest
        prompts = []
        self._fake_wardrobe_refresh(monkeypatch, prompts, [
            {"options": [
                "Flannel pajama set",
                "Plain navy t-shirt",
                "Denim jacket over a tee",
            ]},
        ])
        profile = _make_profile(api, ANON, name="Wardrobe No Place",
                                category="Meditation")
        out = _run(api.refresh_profile_direction_options(
            profile_id=profile["id"],
            payload=RefreshDirectionOptionsRequest(field="wardrobe"),
            user_id=ANON))
        assert len(out["options"]) == 3
        assert "CURRENT LOCATION" not in prompts[0]


class TestOutcomeRefresh:
    """The Focus pick's refresh (ADR 0288): a fresh outcome layer from
    the profile's stored facts, saved over the old one.

    Kasra's case, Nov 23 2026: his saved Vocolens profile predated
    ADR 0249's completeness bar, so its stored outcome lists still
    carried comma-chopped fragments — "triggers", "and growth over
    time", "from your own words" — and the Hook + CTA Focus dropdown
    offered them as broken options. The refresh is the remedy he
    ordered beside that list: one click, a fresh layer written from
    the profile's own facts and held to the research bars, and the
    fragments are gone because the layer they lived in is replaced.
    """

    FRAGMENTS = ["See your own rhythms", "triggers", "and growth over time"]

    def _profile_with_fragments(self, api):
        import json as _json
        profile = _make_profile(api, ANON, name="Fragmented", category="Journaling")
        statements = [{
            "outcome": "A name for what you felt",
            "who_feels_it": "people who go blank",
            "from_feature": "Task timer",
            "how_it_helps": "Speaking instead of typing gets the feeling out",
        }, {
            "outcome": "from your own words",
            "who_feels_it": "people who go blank",
            "from_feature": "Reminders",
            "how_it_helps": "The words are theirs, not a form's",
        }]
        _run(api._execute(
            "UPDATE brand_profiles SET outcome_statements = ?, desired_outcomes = ? WHERE id = ?",
            (_json.dumps(statements), _json.dumps(self.FRAGMENTS), profile["id"])))
        return _run(api.get_app_profile(profile["id"], ANON))

    def _fake_layer(self, monkeypatch, seen, layer):
        import ai_service

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            seen["prompt"] = prompt
            # Every call's prompt, in order: since the Focus
            # coverage round the refresh makes a second call (the
            # coverage judgment), whose reply here is the same layer
            # dict — no verdicts in it, so the judge cannot speak
            # and the layer stands as the form checks settled it.
            seen.setdefault("prompts", []).append(prompt)
            return layer
        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)

    def test_refresh_replaces_the_layer_with_whole_lines(self, api, monkeypatch):
        import ai_service
        seen = {}
        self._fake_layer(monkeypatch, seen, {
            "outcome_statements": [
                {"outcome": "A word for the tight feeling before sleep",
                 "who_feels_it": "people who go blank",
                 "from_feature": "Task timer",
                 "how_it_helps": "Naming it loosens its grip on the evening"},
                {"outcome": "triggers",
                 "who_feels_it": "people who go blank",
                 "from_feature": "Reminders",
                 "how_it_helps": "A fragment the bar must drop"},
                {"outcome": "Your own rhythms, visible at a glance",
                 "who_feels_it": "people who feel surprised by their mood",
                 "from_feature": "Reminders",
                 "how_it_helps": "The pattern shows up without hunting for it"},
                {"outcome": "Checking in even when words will not come",
                 "who_feels_it": "people who go blank",
                 "from_feature": "Task timer",
                 "how_it_helps": "Speaking counts as checking in"},
            ],
            "desired_outcomes": [
                "See your own rhythms and growth over time",
                "and growth over time",
                "Emotional clarity without hunting for labels",
            ],
        })
        profile = self._profile_with_fragments(api)
        out = _run(api.refresh_profile_outcomes(profile_id=profile["id"], user_id=ANON))
        outcomes = [s["outcome"] for s in out["outcome_statements"]]
        # The fragment statement the model offered is dropped by the
        # same bar a research run is accepted through; the whole ones
        # stand, linked to their features.
        assert outcomes == [
            "A word for the tight feeling before sleep",
            "Your own rhythms, visible at a glance",
            "Checking in even when words will not come",
        ]
        assert out["desired_outcomes"] == [
            "See your own rhythms and growth over time",
            "Emotional clarity without hunting for labels",
        ]
        # The Focus vocabulary is whole now: none of the stored
        # fragments survive in the lines the pick offers.
        lines = ai_service.profile_outcome_lines(out)
        for fragment in self.FRAGMENTS + ["from your own words"]:
            assert fragment not in lines
        # The old lines rode along as the avoid list — fresh means new.
        # (The draft call's prompt: the refresh's first call. A
        # second, judgment call follows it since the coverage round.)
        assert "triggers" in seen["prompts"][0]
        assert "Task timer" in seen["prompts"][0]

    def test_refresh_with_too_few_usable_outcomes_changes_nothing(self, api, monkeypatch):
        seen = {}
        self._fake_layer(monkeypatch, seen, {
            "outcome_statements": [
                {"outcome": "One whole outcome is not a layer",
                 "who_feels_it": "people who stall",
                 "from_feature": "Task timer",
                 "how_it_helps": "It helps"},
                {"outcome": "triggers",
                 "who_feels_it": "people who stall",
                 "from_feature": "Reminders",
                 "how_it_helps": "A fragment, dropped"},
            ],
            "desired_outcomes": ["See your own rhythms and growth over time"],
        })
        profile = self._profile_with_fragments(api)
        with pytest.raises(HTTPException) as err:
            _run(api.refresh_profile_outcomes(profile_id=profile["id"], user_id=ANON))
        assert err.value.status_code == 502
        assert err.value.detail == "AI outcome refresh failed. Please try again."
        # The stored layer is untouched: a failed refresh never halves
        # a profile's outcomes.
        stored = _run(api.get_app_profile(profile["id"], ANON))
        assert stored["desired_outcomes"] == self.FRAGMENTS

    def test_refresh_missing_profile_404s(self, api, monkeypatch):
        seen = {}
        self._fake_layer(monkeypatch, seen, {"outcome_statements": [], "desired_outcomes": []})
        with pytest.raises(HTTPException) as err:
            _run(api.refresh_profile_outcomes(profile_id=str(uuid.uuid4()), user_id=ANON))
        assert err.value.status_code == 404

    def test_refresh_that_cannot_reach_coverage_changes_nothing(self, api, monkeypatch):
        """The coverage gate's exhaustion at the endpoint (Kasra's
        order, Nov 30 2026): the judge keeps charging the fresh
        layer's diagnosis line, every rewrite hands it back, and
        the bounded loop gives up — the endpoint fails with the
        standard sentence and the stored layer, fragments and all,
        stands exactly as it was."""
        import ai_service

        bad_layer = {
            "outcome_statements": [
                {"outcome": "A diagnosis of the mood patterns behind your week",
                 "who_feels_it": "people who go blank",
                 "from_feature": "Task timer",
                 "how_it_helps": "The patterns are named for you"},
                {"outcome": "Starting without stalling on setup",
                 "who_feels_it": "people who stall on starting",
                 "from_feature": "Task timer",
                 "how_it_helps": "The timer starts in one tap so there is nothing to set up"},
                {"outcome": "A nudge that lands before the drift does",
                 "who_feels_it": "people who stall on starting",
                 "from_feature": "Reminders",
                 "how_it_helps": "The reminder arrives before the drift does"},
            ],
            "desired_outcomes": ["Starting without stalling on setup"],
        }

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            if context == "Outcome coverage check":
                section = prompt.split("THE LINES:\n", 1)[1]
                verdicts = []
                for raw in section.splitlines():
                    raw = raw.strip()
                    if not raw or raw.startswith("Return ONLY"):
                        continue
                    text = raw.split(". ", 1)[1] if ". " in raw else raw
                    bad = "diagnosis" in text.lower()
                    verdicts.append({
                        "on_coverage": not bad,
                        "reason": "the line promises a diagnosis" if bad else "",
                    })
                return {"verdicts": verdicts}
            return bad_layer

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        profile = self._profile_with_fragments(api)
        with pytest.raises(HTTPException) as err:
            _run(api.refresh_profile_outcomes(profile_id=profile["id"], user_id=ANON))
        assert err.value.status_code == 502
        assert err.value.detail == "AI outcome refresh failed. Please try again."
        stored = _run(api.get_app_profile(profile["id"], ANON))
        assert stored["desired_outcomes"] == self.FRAGMENTS
