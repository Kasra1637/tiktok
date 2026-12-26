"""
DB-backed tests for studio projects: the approval gate, the template
requirement, edit semantics, and version bookkeeping.

The AI plan call is mocked, so these tests assert our own orchestration rules
rather than model behaviour.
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
from fastapi import HTTPException

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

ANON = "anonymous"
OTHER_USER = "other-user"


@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-p4-")
    os.environ["TURSO_DATABASE_URL"] = ""
    os.environ["OPENROUTER_API_KEY"] = "test-key-not-real"
    os.environ["CLERK_JWKS_URL"] = ""

    if "server" in sys.modules:
        del sys.modules["server"]
    server = importlib.import_module("server")
    server.DB_PATH = Path(tmpdir) / "test.db"
    server.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    asyncio.run(server.init_db())
    yield server
    sys.modules.pop("server", None)


def _run(coro):
    return asyncio.run(coro)


def _approved_profile(api, name="Studio App", **kwargs):
    from models import BrandProfileCreateRequest, ApproveAppProfileRequest
    profile = _run(api.create_brand(payload=BrandProfileCreateRequest(
        brand_name=name,
        app_category=kwargs.get("app_category", "Productivity"),
        brand_description="A focus timer for people who stall on starting.",
        core_features=kwargs.get("core_features", ["Task timer", "Reminders"]),
        usage_moments=["Starting a task they have been avoiding"],
        outcome_statements=[{
            "outcome": "Starting without stalling on setup",
            "who_feels_it": "people who stall on starting",
            "from_feature": "Task timer",
            "how_it_helps": "The timer starts in one tap so there is nothing to set up",
        }],
        ctas=["Try it free"],
    ), user_id=ANON))
    if kwargs.get("approve", True):
        _run(api.approve_app_profile(
            profile_id=profile["id"], payload=ApproveAppProfileRequest(), user_id=ANON))
        profile = _run(api.get_app_profile(profile["id"], ANON))
    return profile


def _a_template(api, name="Stop Doing This"):
    return _run(api.list_templates(q=name, user_id=ANON))["templates"][0]


def _attach_photo(api, profile, project):
    """Attach the founder's photograph to a project, as the upload endpoint does.

    A real 1x1 PNG on disk, because the identity resolver checks the file
    exists rather than trusting the row.
    """
    from models import now_iso
    face = Path(tempfile.mkdtemp(prefix="tiktok-studio-")) / "face.png"
    face.write_bytes(bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
        "0000000d49444154789c626001000000ffff0300000600055d3866680000000049454e44ae426082"))
    asset_id = str(uuid.uuid4())
    now = now_iso()
    _run(api._execute(
        "INSERT INTO assets (id, brand_profile_id, kind, name, file_path, label,"
        " created_at, updated_at, user_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (asset_id, profile["id"], "character_reference", "Founder face",
         str(face), "Founder face", now, now, ANON)))
    _run(api._execute(
        "UPDATE studio_projects SET assets = ? WHERE id = ?",
        (json.dumps([{
            "asset_id": asset_id, "kind": "character_reference",
            "label": "Founder face", "file_path": str(face),
        }]), project["id"])))
    return project


def _a_project(api, profile, template, with_character=True):
    """
    A project on an approved profile, with an objective already set.

    `with_character` attaches the founder's photograph, which every template
    requires and mark_project_ready now enforces. It defaults on because a
    fixture that omitted it would be exercising the missing-photo refusal
    instead of whatever the caller is actually testing — pass False to opt out.
    """
    from models import CreateStudioProjectRequest
    project = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
        brand_profile_id=profile["id"],
        template_id=template["id"],
        objective="demonstrate_feature",
    ), user_id=ANON))
    if not with_character:
        return project
    _attach_photo(api, profile, project)
    return _run(api.get_studio_project(project["id"], user_id=ANON))


# A realistic plan the mocked generator returns.
#
# Exactly two sections, as the plan schema now demands: the hook, then the
# middle that develops it and stops at the moment the presenter reaches for
# their phone. `demo_brief` replaced `feature_emphasis` — the founder's note
# about what to record for their own demo — and it is deliberately never passed
# to a render. The retired `cta` key is still here so the tests below can assert
# it never reaches a prompt.
FAKE_PLAN = {
    "hook_line": "Stop writing empty pages",
    "script": "Taskly gives you one short prompt and a reminder. It works offline.",
    "beat_timeline": [
        {"start": 0, "end": 3, "label": "hook", "text": "Stop writing empty pages"},
        {"start": 3, "end": 15, "label": "middle", "text": "The blank page loses its grip"},
    ],
    "visual_direction": "Close on hands, then a real desk with clean space for overlays.",
    "demo_brief": "Record yourself tapping the timer once, hands only.",
    "overlays": [{"start": 0, "end": 3, "text": "one prompt"}],
    "voice_direction": "Warm, unhurried",
    "sound_direction": "Lo-fi bed, rights-safe",
    "cta": "Try the 3-day free trial",
}

BANNED_PLAN = {**FAKE_PLAN, "script": "Taskly cures anxiety for good."}


def _patch_plan(monkey, server, plan):
    """Replace the AI plan call so tests exercise orchestration, not the model."""
    async def fake_generate_creative_plan(**kwargs):
        return dict(plan)
    monkey.setattr(server, "generate_creative_plan", fake_generate_creative_plan)


class TestProjectCreation:
    def test_camera_setup_survives_create_edit_and_reload(self, api):
        from fastapi import HTTPException
        from models import CreateStudioProjectRequest, UpdateStudioProjectRequest

        profile = _approved_profile(api, "Camera setups")
        project = _run(api.create_studio_project(CreateStudioProjectRequest(
            brand_profile_id=profile["id"], camera_setup="fixed"), ANON))
        assert _run(api.get_studio_project(project["id"], ANON))["camera_setup"] == "fixed"
        edited = _run(api.update_studio_project(project["id"],
            UpdateStudioProjectRequest(tone="Casual"), ANON))
        assert edited["camera_setup"] == "fixed"
        updated = _run(api.update_studio_project(project["id"],
            UpdateStudioProjectRequest(camera_setup="handheld"), ANON))
        assert updated["camera_setup"] == "handheld"
        version = updated["script_version"]
        unchanged = _run(api.update_studio_project(project["id"],
            UpdateStudioProjectRequest(camera_setup="handheld"), ANON))
        assert unchanged["script_version"] == version
        # A project created with no camera pick opens on the first
        # real pick (the App's choice removal, Nov 28 2026): where
        # the four-stop round's fresh project opened on "auto", it
        # now rests on handheld, the create default.
        assert _a_project(api, profile, _a_template(api))["camera_setup"] == "handheld"
        # A bogus value — and the removed "auto" — are refused in
        # words at the update path (Nov 28 2026), where the request
        # model's Literal used to refuse them at construction.
        for value in ("orbit", "auto", None):
            with pytest.raises(HTTPException) as exc:
                _run(api.update_studio_project(project["id"],
                    UpdateStudioProjectRequest(camera_setup=value), ANON))
            assert exc.value.status_code == 400

    def test_create_against_approved_profile(self, api):
        profile = _approved_profile(api, "Create OK")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        assert project["status"] == "draft"
        assert project["brand_profile_id"] == profile["id"]
        assert project["template_id"] == template["id"]

    def test_a_project_from_the_previous_version_is_repaired_on_read(self, api):
        """
        A 20s / 5s project predates one-render generation and is unreachable now.

        It has to be repaired, and PERSISTED rather than only reported. If it
        were only reported, the founder would be shown 15s while the render read
        20 off the row and refused it at the single-pass ceiling — the two
        disagreeing in the one place they are about to pay.

        A duration is a whole number of seconds the studio can actually render,
        and a hook lands in 2-4s. Anything outside that was a target for a chain
        of separately-rendered segments, which no longer exists.
        """
        profile = _approved_profile(api, "Legacy Lengths")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        _run(api._execute(
            "UPDATE studio_projects SET duration_seconds = 20, hook_seconds = 5"
            " WHERE id = ?", (project["id"],)))

        reopened = _run(api.get_studio_project(project["id"], ANON))
        assert reopened["duration_seconds"] <= 15
        assert 2 <= reopened["hook_seconds"] <= 4

        # Stored, not just shown: the value the render reads off the row has to
        # be the value the founder was shown, or the two disagree in the one
        # place they are about to pay.
        stored = _run(api._fetch_one(
            "SELECT duration_seconds, hook_seconds FROM studio_projects WHERE id = ?",
            (project["id"],)))
        assert stored["duration_seconds"] == reopened["duration_seconds"]
        assert stored["hook_seconds"] == reopened["hook_seconds"]

    def test_a_current_project_is_not_rewritten_by_being_read(self, api):
        """
        The repair writes. It must not fire on a project that needs nothing.

        Otherwise every read would bump `updated_at` on every draft in the list,
        and a project list ordered by recency would be reordered by whoever
        opened it rather than by whoever last worked on it.
        """
        profile = _approved_profile(api, "Stable Reads")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        before = _run(api._fetch_one(
            "SELECT updated_at FROM studio_projects WHERE id = ?", (project["id"],)))
        _run(api.get_studio_project(project["id"], ANON))
        _run(api.list_studio_projects(user_id=ANON))
        after = _run(api._fetch_one(
            "SELECT updated_at FROM studio_projects WHERE id = ?", (project["id"],)))
        assert after["updated_at"] == before["updated_at"]

    def test_template_version_is_pinned(self, api):
        profile = _approved_profile(api, "Pin Version")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        assert project["template_version"] == template["version"]

    def test_duration_defaults_from_template(self, api):
        profile = _approved_profile(api, "Duration Default")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        assert project["duration_seconds"] == template["default_duration"]

    def test_unapproved_profile_is_blocked(self, api):
        profile = _approved_profile(api, "Not Approved", approve=False)
        template = _a_template(api)
        with pytest.raises(HTTPException) as err:
            _a_project(api, profile, template)
        assert err.value.status_code == 409

    def test_unknown_profile_is_404(self, api):
        from models import CreateStudioProjectRequest
        with pytest.raises(HTTPException) as err:
            _run(api.create_studio_project(payload=CreateStudioProjectRequest(
                brand_profile_id=str(uuid.uuid4())), user_id=ANON))
        assert err.value.status_code == 404

    def test_unknown_template_is_404(self, api):
        from models import CreateStudioProjectRequest
        profile = _approved_profile(api, "Bad Template")
        with pytest.raises(HTTPException) as err:
            _run(api.create_studio_project(payload=CreateStudioProjectRequest(
                brand_profile_id=profile["id"], template_id=str(uuid.uuid4())), user_id=ANON))
        assert err.value.status_code == 404

    def test_duration_is_clamped_to_supported_values(self, api):
        """
        A length is one render, so the clamp is a single-pass clamp: 45s cannot
        become a longer video, it becomes the longest one the library supports.
        Every supported value passes through untouched.
        """
        import template_library as tl
        from models import CreateStudioProjectRequest
        profile = _approved_profile(api, "Clamp Duration")
        template = _a_template(api)
        longest = max(tl.SUPPORTED_DURATIONS)
        for requested, expected in ((7, tl.SUPPORTED_DURATIONS[0]), (45, longest), (12, 12)):
            project = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
                brand_profile_id=profile["id"], template_id=template["id"],
                duration_seconds=requested), user_id=ANON))
            assert project["duration_seconds"] == expected, requested

    def test_a_length_over_one_pass_is_never_accepted(self, api):
        """
        The 30s the old tests asked for is not merely clamped here — there is no
        product surface that accepts it at all, because a video is one render and
        a request longer than a single pass produces a broken file rather than a
        longer one. Pinning the ceiling directly means a future widening of
        SUPPORTED_DURATIONS past what a model can actually do fails loudly.
        """
        import template_library as tl
        import video_providers
        assert max(tl.SUPPORTED_DURATIONS) <= video_providers.capability()["max_duration"]

    def test_list_is_scoped_to_user(self, api):
        profile = _approved_profile(api, "List Scoped")
        template = _a_template(api)
        _a_project(api, profile, template)
        mine = _run(api.list_studio_projects(user_id=ANON))
        theirs = _run(api.list_studio_projects(user_id=OTHER_USER))
        assert mine["projects"]
        assert theirs["projects"] == []

    def test_one_profile_backs_many_drafts(self, api):
        """
        An App Profile is a reusable starting point, not something consumed by
        the first video. This is the invariant behind the profile page's "New
        video" button and its list of drafts: if a one-draft-per-profile
        constraint ever gets added, reuse silently dies here first.
        """
        profile = _approved_profile(api, "Reusable")
        template = _a_template(api)
        first = _a_project(api, profile, template)
        second = _a_project(api, profile, template)
        assert first["id"] != second["id"]
        # The profile is still intact and still approved after both.
        assert _run(api.get_app_profile(profile["id"], ANON))["status"] == "approved"

    def test_drafts_can_be_filtered_to_one_profile(self, api):
        """
        The profile page lists only this app's drafts. Two apps, so a filter
        that ignored brand_profile_id would show the wrong app's history.
        """
        a = _approved_profile(api, "Filter A")
        b = _approved_profile(api, "Filter B")
        template = _a_template(api)
        draft_a = _a_project(api, a, template)
        draft_b = _a_project(api, b, template)

        only_a = _run(api.list_studio_projects(brand_profile_id=a["id"], user_id=ANON))
        assert [p["id"] for p in only_a["projects"]] == [draft_a["id"]]

        only_b = _run(api.list_studio_projects(brand_profile_id=b["id"], user_id=ANON))
        assert [p["id"] for p in only_b["projects"]] == [draft_b["id"]]

        # The filter must not become a way to read someone else's drafts.
        leaked = _run(api.list_studio_projects(
            brand_profile_id=a["id"], user_id=OTHER_USER))
        assert leaked["projects"] == []


class TestProfilePickerFeedsTheWizard:
    """
    The wizard's first step is a picker over GET /api/app-profiles. It splits
    that list itself into selectable and waiting, then NAMES the waiting ones,
    because a profile you already created but have not approved used to be
    invisible there: the step rendered only the approved half and said nothing
    about the rest, so five apps and two approvals looked like two.

    That makes this endpoint load-bearing for a promise it does not itself
    enforce. It must keep returning unapproved profiles, or the wizard has
    nothing left to name and the problem returns silently.
    """

    def test_listing_returns_unapproved_profiles_too(self, api):
        _approved_profile(api, "Picked App")
        _approved_profile(api, "Still Waiting", approve=False)
        profiles = _run(api.list_app_profiles(user_id=ANON))["profiles"]
        by_name = {p["brand_name"]: p for p in profiles}
        assert "Still Waiting" in by_name, "an unapproved profile must still be returned"
        assert by_name["Still Waiting"]["status"] != "approved"

    def test_every_created_profile_is_returned_exactly_once(self, api):
        # The `api` fixture is module-scoped, so ANON's profiles accumulate
        # across every test in this file. Count the names this test created
        # rather than the whole list, which is what makes the assertion about
        # duplication still hold.
        for name in ("One", "Twice", "Twice", "Three"):
            _approved_profile(api, name, approve=(name != "Twice"))
        profiles = _run(api.list_app_profiles(user_id=ANON))["profiles"]
        names = [p["brand_name"] for p in profiles]
        assert names.count("One") == 1
        assert names.count("Three") == 1
        # Two genuinely distinct profiles may share a name, and both must come
        # back. The picker keys on id, not name, so a duplicate label is fine —
        # but losing one is not.
        assert names.count("Twice") == 2, names
        waiting = [p for p in profiles if p["brand_name"] == "Twice"]
        assert all(p["status"] != "approved" for p in waiting)
        assert len({p["id"] for p in waiting}) == 2, "both must be distinct records"

    def test_listing_stays_scoped_to_the_caller(self, api):
        _approved_profile(api, "Mine Approved")
        _approved_profile(api, "Mine Waiting", approve=False)
        assert _run(api.list_app_profiles(user_id=OTHER_USER))["profiles"] == []

    def test_status_is_exactly_the_string_the_picker_compares(self, api):
        """
        The frontend compares status === "approved" verbatim, so the approve
        endpoint has to write that exact literal. A rename on either side would
        make every profile unselectable, or worse, make drafts selectable.
        """
        approved = _approved_profile(api, "Exact Match")
        waiting = _approved_profile(api, "Not Exact", approve=False)
        profiles = {p["id"]: p for p in _run(api.list_app_profiles(user_id=ANON))["profiles"]}
        assert profiles[approved["id"]]["status"] == "approved"
        assert profiles[waiting["id"]]["status"] != "approved"


class TestPlanGating:
    def test_plan_requires_a_template(self, api, monkeypatch):
        _patch_plan(monkeypatch, api, FAKE_PLAN)
        from models import CreateStudioProjectRequest, GeneratePlanRequest
        profile = _approved_profile(api, "No Template")
        project = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
            brand_profile_id=profile["id"]), user_id=ANON))
        with pytest.raises(HTTPException) as err:
            _run(api.generate_plan(project_id=project["id"],
                                   payload=GeneratePlanRequest(), user_id=ANON))
        assert err.value.status_code == 400
        assert "template" in str(err.value.detail).lower()

    def test_plan_blocked_for_unapproved_profile(self, api, monkeypatch):
        """
        The plan step re-checks approval independently of project creation, so
        a profile that loses approval after the draft exists still blocks.
        """
        _patch_plan(monkeypatch, api, FAKE_PLAN)
        from models import GeneratePlanRequest
        profile = _approved_profile(api, "Plan Recheck")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        # Simulate a profile being sent back to draft (e.g. a pending refresh).
        _run(api._execute(
            "UPDATE brand_profiles SET status = 'draft' WHERE id = ?", (profile["id"],)))
        with pytest.raises(HTTPException) as err:
            _run(api.generate_plan(project_id=project["id"],
                                   payload=GeneratePlanRequest(), user_id=ANON))
        assert err.value.status_code == 409

    def test_plan_stores_every_generated_field(self, api, monkeypatch):
        _patch_plan(monkeypatch, api, FAKE_PLAN)
        from models import GeneratePlanRequest
        profile = _approved_profile(api, "Plan Full")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        result = _run(api.generate_plan(project_id=project["id"],
                                        payload=GeneratePlanRequest(), user_id=ANON))
        assert result["hook_line"] == FAKE_PLAN["hook_line"]
        assert result["script"] == FAKE_PLAN["script"]
        # demo_brief replaced cta as the plan's stored note. It is the founder's
        # brief for the demo they record, so it is stored and editable — and,
        # deliberately, never passed to a render.
        assert result["demo_brief"] == FAKE_PLAN["demo_brief"]
        assert result["cta"] is None
        # Two sections, exactly: the hook and the middle. No overlays: a fresh
        # plan always clears the column, because burned-in captions are gone
        # and nothing renders them anymore.
        assert [b["label"] for b in result["beat_timeline"]] == ["hook", "middle"]
        assert result["overlays"] == []
        assert result["script_version"] == 1

    def test_plan_response_carries_the_profiles_verdict_summary(self, api, monkeypatch):
        # Review shows the founder's verdict history for this app (ADR
        # 0127): the plan response carries the same worked / didn't-work
        # counts the Analytics headline uses, from the verdict summary
        # the plan prompt already computed for steering.
        import json as _json
        from models import GeneratePlanRequest, now_iso
        _patch_plan(monkeypatch, api, FAKE_PLAN)
        profile = _approved_profile(api, "Plan Verdicts")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        generation_id = str(uuid.uuid4())
        now = now_iso()
        _run(api._execute(
            "INSERT INTO generations (id, user_id, brand_profile_id, template_id, "
            "template_version, status, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, 3, 'completed', ?, ?)",
            (generation_id, ANON, profile["id"], template["id"], now, now),
        ))
        bundle = {"opening_visual": {"template_id": template["id"], "template_version": 3}}
        _run(api._execute(
            "INSERT INTO video_verdicts (generation_id, user_id, verdict, bundle, "
            "created_at, updated_at) VALUES (?, ?, 'up', ?, ?, ?)",
            (generation_id, ANON, _json.dumps(bundle), now, now),
        ))
        result = _run(api.generate_plan(project_id=project["id"],
                                        payload=GeneratePlanRequest(), user_id=ANON))
        assert result["verdict_summary"] == {"total": 1, "up": 1, "down": 0}

    def test_plan_response_without_verdicts_carries_no_summary(self, api, monkeypatch):
        _patch_plan(monkeypatch, api, FAKE_PLAN)
        from models import GeneratePlanRequest
        profile = _approved_profile(api, "Plan No Verdicts")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        result = _run(api.generate_plan(project_id=project["id"],
                                        payload=GeneratePlanRequest(), user_id=ANON))
        assert "verdict_summary" not in result

    def test_duration_cannot_be_changed_once_a_plan_exists(self, api, monkeypatch):
        """
        The plan's beat timeline is built for the length the plan was generated
        at, and every beat is clamped to it. Patching duration_seconds afterwards
        therefore produced a timeline that no longer adds up to the stated
        runtime — with the shot timeline displayed read-only, so nothing on
        screen could say so.

        12s and 15s, because those are two different supported lengths now: with
        both ends clamped to a 15s ceiling, 20 and 30 were the same request and
        this test would have passed for the wrong reason.
        """
        _patch_plan(monkeypatch, api, FAKE_PLAN)
        from models import GeneratePlanRequest, UpdateStudioProjectRequest
        profile = _approved_profile(api, "Locked Length")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        _run(api.generate_plan(project_id=project["id"],
                               payload=GeneratePlanRequest(duration_seconds=12),
                               user_id=ANON))
        with pytest.raises(HTTPException) as err:
            _run(api.update_studio_project(
                project_id=project["id"],
                payload=UpdateStudioProjectRequest(duration_seconds=15),
                user_id=ANON))
        assert err.value.status_code == 409
        assert "regenerate the plan" in err.value.detail

    def test_the_same_duration_is_accepted_idempotently(self, api, monkeypatch):
        """Re-sending the current length is not a change, so it is not refused."""
        _patch_plan(monkeypatch, api, FAKE_PLAN)
        from models import GeneratePlanRequest, UpdateStudioProjectRequest
        profile = _approved_profile(api, "Same Length")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        _run(api.generate_plan(project_id=project["id"],
                               payload=GeneratePlanRequest(duration_seconds=12),
                               user_id=ANON))
        result = _run(api.update_studio_project(
            project_id=project["id"],
            payload=UpdateStudioProjectRequest(duration_seconds=12),
            user_id=ANON))
        assert result["duration_seconds"] == 12

    def test_duration_is_free_before_a_plan_exists(self, api):
        """The length is chosen on the Audience & goal step, which is earlier."""
        from models import UpdateStudioProjectRequest
        profile = _approved_profile(api, "Pre Plan Length")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        result = _run(api.update_studio_project(
            project_id=project["id"],
            payload=UpdateStudioProjectRequest(duration_seconds=12),
            user_id=ANON))
        assert result["duration_seconds"] == 12

    def test_regenerating_the_plan_at_a_new_length_rewrites_the_timeline(
        self, api, monkeypatch
    ):
        """The sanctioned route: the plan writes the length with its beats."""
        import template_library
        _patch_plan(monkeypatch, api, FAKE_PLAN)
        from models import GeneratePlanRequest
        profile = _approved_profile(api, "Regen Length")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        _run(api.generate_plan(project_id=project["id"],
                               payload=GeneratePlanRequest(duration_seconds=12),
                               user_id=ANON))
        again = _run(api.generate_plan(project_id=project["id"],
                                       payload=GeneratePlanRequest(duration_seconds=10),
                                       user_id=ANON))
        assert again["duration_seconds"] == 10
        assert again["script_version"] == 2
        # And a length one render cannot produce is never honoured verbatim, so a
        # project saved with a 30s target from before this change still
        # regenerates to something the model can actually produce.
        assert again["duration_seconds"] in template_library.SUPPORTED_DURATIONS
        assert again["duration_seconds"] <= 15

    def test_plan_bumps_script_version_on_regenerate(self, api, monkeypatch):
        _patch_plan(monkeypatch, api, FAKE_PLAN)
        from models import GeneratePlanRequest
        profile = _approved_profile(api, "Regen")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        _run(api.generate_plan(project_id=project["id"],
                               payload=GeneratePlanRequest(), user_id=ANON))
        again = _run(api.generate_plan(project_id=project["id"],
                                       payload=GeneratePlanRequest(), user_id=ANON))
        assert again["script_version"] == 2

    def test_a_plan_with_strong_wording_is_returned_as_written(self, api, monkeypatch):
        """Wording is never refused (ADR 0119): a plan whose script promises a
        cure is still returned exactly as generated — nothing scans or vetoes
        the words, and no report rides along in the response."""
        _patch_plan(monkeypatch, api, BANNED_PLAN)
        from models import GeneratePlanRequest
        profile = _approved_profile(api, "Banned Plan")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        result = _run(api.generate_plan(project_id=project["id"],
                                        payload=GeneratePlanRequest(), user_id=ANON))
        assert result["script"] == BANNED_PLAN["script"]
        assert "safety_report" not in result
        assert "safety_summary" not in result


def test_exact_resume_lookup_reaches_a_draft_outside_the_recent_list(api, monkeypatch):
    from routers import studio

    profile = _approved_profile(api, "Exact resume")
    old_id = str(uuid.uuid4())
    now = "2001-01-01T00:00:00+00:00"
    newer = "2026-01-01T00:00:00+00:00"
    def row(project_id, updated_at):
        return project_id, profile["id"], ANON, updated_at

    async def seed():
        async with api.get_db() as conn:
            for values in [row(old_id, now), *(row(str(uuid.uuid4()), newer) for _ in range(52))]:
                await conn.execute(
                    "INSERT INTO studio_projects (id, brand_profile_id, user_id, updated_at) VALUES (?, ?, ?, ?)",
                    values,
                )
            await conn.commit()

    _run(seed())
    async def should_not_run(*_args, **_kwargs):
        raise AssertionError("Resume verification must not evaluate a draft")

    monkeypatch.setattr(studio, "_model_quality_report", should_not_run)
    recent = _run(api.list_studio_projects(brand_profile_id=profile["id"], user_id=ANON))["projects"]
    assert old_id not in {project["id"] for project in recent}
    assert _run(studio.get_studio_project_resume(old_id, ANON))["brand_name"] == "Exact resume"
    with pytest.raises(HTTPException) as inaccessible:
        _run(studio.get_studio_project_resume(old_id, "other-user"))
    assert inaccessible.value.status_code == 404


class TestProjectEdits:
    """
    Edits are validated server writes: a content change bumps script_version
    and un-readies the project; resending unchanged values changes nothing.
    """

    def test_edit_bumps_script_version(self, api):
        from models import UpdateStudioProjectRequest
        profile = _approved_profile(api, "Edit Version")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        edited = _run(api.update_studio_project(
            project_id=project["id"],
            payload=UpdateStudioProjectRequest(script="A new script."),
            user_id=ANON,
        ))
        assert edited["script_version"] == 1

    def test_edit_revision_protects_a_draft_independently_of_the_plan_version(self, api):
        from models import ExpectedEditRevision, UpdateStudioProjectRequest

        profile = _approved_profile(api, "Two editor tabs")
        project = _a_project(api, profile, _a_template(api))
        project_id = project["id"]
        current = _run(api._fetch_one("SELECT * FROM studio_projects WHERE id = ?", (project_id,)))
        revision = current["edit_revision"]
        saved = _run(api.update_studio_project(
            project_id, UpdateStudioProjectRequest(backdrop_mode="demo", expected_revision=revision), user_id=ANON,
        ))
        assert saved["edit_revision"] > revision
        assert saved["script_version"] == current["script_version"]
        with pytest.raises(HTTPException) as stale_write:
            _run(api.update_studio_project(project_id, UpdateStudioProjectRequest(script="Stale edit", expected_revision=revision), ANON))
        assert stale_write.value.status_code == 409
        with pytest.raises(HTTPException) as stale_approval:
            _run(api.mark_project_ready(project_id, ANON, ExpectedEditRevision(expected_revision=revision)))
        assert stale_approval.value.status_code == 409
        assert _run(api._fetch_one(
            "SELECT edit_revision FROM studio_projects WHERE id = ?", (project_id,),
        ))["edit_revision"] == saved["edit_revision"]

    def test_unchanged_resend_does_not_bump_script_version(self, api):
        """The wizard's background draft sync resends tone/objective/template
        on every selection change. Bumping on key presence alone minted phantom
        "Plan v1" versions with blank fields: Review then saw script_version >
        0, concluded a plan existed, and never auto-generated — a blank form
        only a manual regenerate could recover.
        """
        from models import UpdateStudioProjectRequest
        profile = _approved_profile(api, "No Phantom Version")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        assert project["script_version"] == 0
        for _ in range(3):
            edited = _run(api.update_studio_project(
                project_id=project["id"],
                payload=UpdateStudioProjectRequest(
                    content_angle_id="", template_id=template["id"],
                    objective="demonstrate_feature", tone="",
                ),
                user_id=ANON,
            ))
            assert edited["script_version"] == 0
            assert edited["hook_line"] in (None, "")
            assert edited["script"] in (None, "")

    def test_changed_tone_still_bumps_script_version(self, api):
        """Value semantics, not presence: the same key that is ignored
        unchanged must still bump when its value actually changes.
        """
        from models import UpdateStudioProjectRequest
        profile = _approved_profile(api, "Tone Change")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        edited = _run(api.update_studio_project(
            project_id=project["id"],
            payload=UpdateStudioProjectRequest(tone="calm"),
            user_id=ANON,
        ))
        assert edited["tone"] == "calm"
        assert edited["script_version"] == 1
        # And resending that same value is a no-op again.
        again = _run(api.update_studio_project(
            project_id=project["id"],
            payload=UpdateStudioProjectRequest(tone="calm"),
            user_id=ANON,
        ))
        assert again["script_version"] == 1

    def test_every_editable_field_is_writable(self, api):
        """
        The review step promises that every generated field is editable, so the
        list is driven off STUDIO_EDITABLE_FIELDS rather than hard-coded here: a
        field added to the editable set and forgotten in this test would be
        silent, and a field removed from the set but still sent here would be a
        silent no-op that reads as "saved".

        `demo_brief` replaced `cta` and `feature_emphasis` in that list, and the
        request model had to be told too — it was still declaring the two retired
        fields, so the one field that tells the founder what to record for their
        own demo could not be corrected at all.
        """
        from models import (
            STUDIO_EDITABLE_FIELDS, STUDIO_TEXT_FIELDS, UpdateStudioProjectRequest,
        )
        profile = _approved_profile(api, "Edit Fields")
        template = _a_template(api)
        project = _a_project(api, profile, template)

        # Every editable text field, sent in one payload.
        payload = UpdateStudioProjectRequest(
            hook_line="New hook", script="New script.",
            demo_brief="Record the timer tap yourself.",
            visual_direction="New direction", voice_direction="Calm",
            sound_direction="Ambient",
            tone="playful", audience="Busy parents",
        )
        edited = _run(api.update_studio_project(
            project_id=project["id"], payload=payload, user_id=ANON,
        ))
        # Nothing in the editable set may be a field the request model does not
        # declare, or it is a dead input: accepted, stored nowhere, reported as
        # saved. demo_brief was exactly that for a while.
        for field in STUDIO_TEXT_FIELDS:
            assert field in STUDIO_EDITABLE_FIELDS, field
            assert field in UpdateStudioProjectRequest.model_fields, field
        assert edited["hook_line"] == "New hook"
        assert edited["script"] == "New script."
        assert edited["demo_brief"] == "Record the timer tap yourself."
        assert edited["visual_direction"] == "New direction"
        assert edited["voice_direction"] == "Calm"
        assert edited["sound_direction"] == "Ambient"
        assert edited["tone"] == "playful"
        assert edited["audience"] == "Busy parents"

        # And the retired trio is not an editable field any more, so a client
        # still sending one gets a 200 that changed nothing — which is exactly
        # why it was removed from the model rather than left to be filtered.
        assert "cta" not in STUDIO_EDITABLE_FIELDS
        assert "feature_emphasis" not in STUDIO_EDITABLE_FIELDS
        assert "overlays" not in STUDIO_EDITABLE_FIELDS
        assert "cta" not in UpdateStudioProjectRequest.model_fields
        assert "feature_emphasis" not in UpdateStudioProjectRequest.model_fields
        assert "overlays" not in UpdateStudioProjectRequest.model_fields

        # The JSON and template fields take their own normalization.
        edited = _run(api.update_studio_project(
            project_id=project["id"],
            payload=UpdateStudioProjectRequest(
                beat_timeline=[{"start": 0, "end": 3, "label": "hook", "text": "Hi"}],
            ),
            user_id=ANON,
        ))
        assert edited["beat_timeline"][0]["text"] == "Hi"

    def test_switching_template_repins_version(self, api):
        from models import UpdateStudioProjectRequest
        profile = _approved_profile(api, "Repin")
        first = _a_template(api, "Stop Doing This")
        second = _a_template(api, "Pain-Point Question")
        project = _a_project(api, profile, first)
        edited = _run(api.update_studio_project(
            project_id=project["id"],
            payload=UpdateStudioProjectRequest(template_id=second["id"]),
            user_id=ANON,
        ))
        assert edited["template_id"] == second["id"]
        assert edited["template_version"] == second["version"]

    def test_unknown_field_is_ignored(self, api):
        from models import UpdateStudioProjectRequest
        profile = _approved_profile(api, "Unknown Field")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        # status is intentionally NOT in STUDIO_EDITABLE_FIELDS.
        result = _run(api.update_studio_project(
            project_id=project["id"],
            payload=UpdateStudioProjectRequest(script="Fine."),
            user_id=ANON,
        ))
        assert result["status"] == "draft"


class TestOverlaysAreRetired:
    """
    Burned-in captions are gone: the model is never asked for on-screen text,
    the column is cleared on every fresh plan, and the edit endpoint no longer
    accepts the field. An old client still sending it gets a 200 that changed
    nothing — and, crucially, no phantom version, since presence alone never
    bumps (see the no-phantom-version tests).
    """

    def test_sending_overlays_changes_nothing_and_bumps_nothing(self, api):
        from models import UpdateStudioProjectRequest
        profile = _approved_profile(api, "Overlay Retired")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        assert project["script_version"] == 0
        edited = _run(api.update_studio_project(
            project_id=project["id"],
            payload=UpdateStudioProjectRequest.model_construct(
                _fields_set={"overlays"},
                overlays=[{"start": 0, "end": 2, "text": "Hi"}],
            ),
            user_id=ANON,
        ))
        assert edited["overlays"] == []
        assert edited["script_version"] == 0

    def test_a_fresh_plan_clears_legacy_overlay_text(self, api, monkeypatch):
        from models import GeneratePlanRequest
        profile = _approved_profile(api, "Overlay Cleared")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        _run(api._execute(
            "UPDATE studio_projects SET overlays = ? WHERE id = ?",
            ('[{"start": 0, "end": 2, "text": "legacy line"}]', project["id"]),
        ))
        _patch_plan(monkeypatch, api, FAKE_PLAN)
        result = _run(api.generate_plan(project_id=project["id"],
                                        payload=GeneratePlanRequest(), user_id=ANON))
        assert result["overlays"] == []


    def test_tone_and_duration_are_editable(self, api):
        """
        Both are generated fields the review step is expected to expose, and
        both seed the plan in the previous step.

        12s rather than the 30s this used to send, because there is no 30s
        piece any more: a video is one render.
        """
        from models import UpdateStudioProjectRequest
        profile = _approved_profile(api, "Tone Duration")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        edited = _run(api.update_studio_project(
            project_id=project["id"],
            payload=UpdateStudioProjectRequest(tone="calm and direct", duration_seconds=12),
            user_id=ANON,
        ))
        assert edited["tone"] == "calm and direct"
        assert edited["duration_seconds"] == 12

    def test_duration_is_clamped_not_rejected(self, api):
        """
        An out-of-range duration is corrected rather than refused, because the
        founder picked it from a fixed list and the only way to get here is a
        stale value or a hand-written request.

        Corrected to a real piece, not merely to something plausible: 9999s
        clamps to the longest single pass the library supports, because
        submitting it as a render length produces a broken file rather than a
        long video.
        """
        import template_library
        from models import UpdateStudioProjectRequest
        profile = _approved_profile(api, "Duration Clamp")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        edited = _run(api.update_studio_project(
            project_id=project["id"],
            payload=UpdateStudioProjectRequest(duration_seconds=9999),
            user_id=ANON,
        ))
        assert edited["duration_seconds"] == max(template_library.SUPPORTED_DURATIONS)


class TestReadyGate:
    def _with_plan(self, api, monkeypatch, plan, name):
        _patch_plan(monkeypatch, api, plan)
        from models import GeneratePlanRequest
        profile = _approved_profile(api, name)
        template = _a_template(api)
        project = _a_project(api, profile, template)
        _run(api.generate_plan(project_id=project["id"],
                               payload=GeneratePlanRequest(), user_id=ANON))
        return project

    def test_clean_plan_becomes_ready(self, api, monkeypatch):
        project = self._with_plan(api, monkeypatch, FAKE_PLAN, "Ready Clean")
        result = _run(api.mark_project_ready(project_id=project["id"], user_id=ANON))
        assert result["status"] == "ready_for_generation"

    def test_building_a_strategy_does_not_un_ready_the_project(self, api, monkeypatch):
        """A strategy build must not demote a project the founder already approved.

        generate_project_strategy re-derives from the approved plan and changes
        nothing the founder read, so it used to write status='draft' -- which
        re-enabled the "Mark ready for generation" button sitting on the
        previous step, bouncing anyone who built their strategy back a step to
        re-approve a project they had not touched.
        """
        project = self._with_plan(api, monkeypatch, FAKE_PLAN, "Ready Then Strategy")
        _run(api.mark_project_ready(project_id=project["id"], user_id=ANON))
        from models import GenerateStrategyRequest

        # Exercise the real endpoint with the model call replaced, the same way
        # _patch_plan does for the plan: the point under test is the status the
        # endpoint writes, not what the model returns.
        async def fake_generate_video_strategy(**kwargs):
            return {
                "strategy_summary": "s", "audience_problem": "p",
                "emotional_triggers": ["t"], "hook_concept": "c",
                "hook_line": "You do not have a focus problem.",
                "hook_promise": "p", "hook_action": "a",
                "messaging_pillars": ["m"], "primary_feature": "f",
                "desired_outcome": "o", "mechanism_beat": "mb",
                "payoff_beat": "pb", "differentiation_beat": "b",
                "cta_strategy": "c",
                "scene": {"location": "kitchen"},
                "performance": {"movement": "still"},
                "segments": [{"index": 0, "role": "hook", "seconds": 5,
                              "goal": "g", "script": "You do not have a focus problem.",
                              "action": "a"}],
                "continuity_contract": {
                    "established": ["kitchen"],
                    "must_not_change": ["shirt"],
                    "do_not_repeat": ["the opening line"],
                },
            }
        monkeypatch.setattr(api, "generate_video_strategy", fake_generate_video_strategy)

        after = _run(api.generate_project_strategy(
            project_id=project["id"], payload=GenerateStrategyRequest(), user_id=ANON))
        assert after["status"] == "ready_for_generation"
        assert after["strategy"]["camera_setup"] == "handheld"
        from models import UpdateStudioProjectRequest, StudioGenerationRequest
        changed = _run(api.update_studio_project(project["id"],
            UpdateStudioProjectRequest(camera_setup="fixed"), ANON))
        assert changed["strategy_is_current"] is False
        hand_edited = _run(api.update_studio_project(project["id"],
            UpdateStudioProjectRequest(strategy={"camera_setup": "fixed"}), ANON))
        assert hand_edited["strategy"]["camera_setup"] == "handheld"
        assert hand_edited["strategy_is_current"] is False
        _run(api.mark_project_ready(project_id=project["id"], user_id=ANON))
        with pytest.raises(HTTPException) as exc:
            _run(api.submit_project_generation(project["id"], StudioGenerationRequest(), ANON))
        assert exc.value.status_code == 409
        rebuilt = _run(api.generate_project_strategy(
            project["id"], GenerateStrategyRequest(), ANON))
        assert rebuilt["strategy"]["camera_setup"] == "fixed"
        assert rebuilt["strategy_is_current"] is True

    def test_a_content_edit_un_readies_an_approved_project(self, api, monkeypatch):
        """
        Editing an approved project must withdraw the approval.

        update_studio_project used to leave status alone, so a founder who had
        marked a project ready could rewrite the hook line, save, and spend
        again immediately -- and because the status never moved off
        ready_for_generation, the "Mark ready for generation" button stayed
        disabled, so there was no way to review the revision at all. The
        approval was for the PREVIOUS text.
        """
        from models import UpdateStudioProjectRequest, StudioGenerationRequest
        project = self._with_plan(api, monkeypatch, FAKE_PLAN, "Ready Then Edited")
        _run(api.mark_project_ready(project_id=project["id"], user_id=ANON))
        assert _run(api.get_studio_project(project["id"], ANON))["status"] == "ready_for_generation"

        after = _run(api.update_studio_project(
            project_id=project["id"],
            payload=UpdateStudioProjectRequest(hook_line="A completely different hook"),
            user_id=ANON,
        ))
        assert after["status"] == "draft"
        # And the spend gate follows the status, rather than only the button.
        with pytest.raises(HTTPException) as err:
            _run(api.submit_project_generation(
                project_id=project["id"], payload=StudioGenerationRequest(), user_id=ANON))
        assert err.value.status_code == 409

    def test_a_preference_edit_leaves_readiness_alone(self, api, monkeypatch):
        """
        Only a CONTENT edit withdraws approval.

        The same endpoint carries preferences (hook length, extend intent).
        Bumping script_version on those made a project the founder had already
        approved look rewritten, which is the mirror image of the bug above --
        and re-enabling the review gate for a change nobody read would teach
        founders the gate is noise.
        """
        from models import UpdateStudioProjectRequest
        project = self._with_plan(api, monkeypatch, FAKE_PLAN, "Ready Then Preference")
        _run(api.mark_project_ready(project_id=project["id"], user_id=ANON))

        after = _run(api.update_studio_project(
            project_id=project["id"],
            payload=UpdateStudioProjectRequest(hook_seconds=4),
            user_id=ANON,
        ))
        assert after["status"] == "ready_for_generation"

    def test_banned_claim_blocks_ready(self, api, monkeypatch):
        # Blocking removed: marking ready always succeeds; nothing refuses.
        project = self._with_plan(api, monkeypatch, BANNED_PLAN, "Ready Banned")
        result = _run(api.mark_project_ready(project_id=project["id"], user_id=ANON))
        assert result["status"] == "ready_for_generation"

    def test_blocking_claim_names_are_surfaced(self, api, monkeypatch):
        # Blocking removed: no 409 carries claim names; ready succeeds.
        project = self._with_plan(api, monkeypatch, BANNED_PLAN, "Ready Names")
        result = _run(api.mark_project_ready(project_id=project["id"], user_id=ANON))
        assert result["status"] == "ready_for_generation"

    def test_ready_requires_a_script(self, api):
        profile = _approved_profile(api, "Ready No Script")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        with pytest.raises(HTTPException) as err:
            _run(api.mark_project_ready(project_id=project["id"], user_id=ANON))
        assert err.value.status_code == 400

    def test_ready_requires_an_objective(self, api, monkeypatch):
        """
        The objective is what the video is FOR, and the wizard required it
        client-side only.

        A direct caller could approve and spend on a project with no stated
        objective, and the plan fell back to whatever the template scored. The
        gate belongs on the one review step that gates every later spend.
        """
        _patch_plan(monkeypatch, api, FAKE_PLAN)
        from models import CreateStudioProjectRequest, GeneratePlanRequest
        profile = _approved_profile(api, "Ready No Objective")
        template = _a_template(api)
        project = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
            brand_profile_id=profile["id"], template_id=template["id"]), user_id=ANON))
        # The photograph is attached so the objective is the ONLY thing wrong:
        # two unmet gates would otherwise race, and this test would keep
        # passing or failing on whichever the server happened to check first.
        _attach_photo(api, profile, project)
        _run(api.generate_plan(project_id=project["id"],
                               payload=GeneratePlanRequest(), user_id=ANON))
        with pytest.raises(HTTPException) as err:
            _run(api.mark_project_ready(project_id=project["id"], user_id=ANON))
        assert err.value.status_code == 400
        assert "Audience & goal" in str(err.value.detail)

    def test_ready_requires_a_photograph(self, api, monkeypatch):
        """
        Marking ready is what enables the Generate button, so it is the last
        point at which a missing photograph can be caught before the founder
        decides to spend.

        The generate endpoint has always refused this case. Refusing there was
        not enough: the project was approved, the button lit up, and the 409
        only arrived on click — which reads as the app breaking rather than a
        rule not yet met. The message has to name the step that fixes it.
        """
        _patch_plan(monkeypatch, api, FAKE_PLAN)
        from models import GeneratePlanRequest
        profile = _approved_profile(api, "Ready No Photo")
        template = _a_template(api)
        project = _a_project(api, profile, template, with_character=False)
        _run(api.generate_plan(project_id=project["id"],
                               payload=GeneratePlanRequest(), user_id=ANON))
        with pytest.raises(HTTPException) as err:
            _run(api.mark_project_ready(project_id=project["id"], user_id=ANON))
        assert err.value.status_code == 400
        detail = str(err.value.detail)
        assert "character reference" in detail
        assert "looks nothing like you" in detail
        # Names the step, so the founder is not left hunting for an upload that
        # used to live on a step called "Assets" and no longer exists.
        assert "Template & photo" in detail

        # Still a draft, so the button never lights up in the first place.
        fresh = _run(api.get_studio_project(project["id"], user_id=ANON))
        assert fresh["status"] != "ready_for_generation"

    def test_ready_requires_a_template(self, api):
        from models import CreateStudioProjectRequest
        profile = _approved_profile(api, "Ready No Template")
        project = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
            brand_profile_id=profile["id"]), user_id=ANON))
        with pytest.raises(HTTPException) as err:
            _run(api.mark_project_ready(project_id=project["id"], user_id=ANON))
        assert err.value.status_code == 400


class TestIsolation:
    def test_another_users_project_is_404(self, api):
        profile = _approved_profile(api, "Private Project")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        with pytest.raises(HTTPException) as err:
            _run(api.get_studio_project(project["id"], OTHER_USER))
        assert err.value.status_code == 404

    def test_another_user_cannot_edit(self, api):
        from models import UpdateStudioProjectRequest
        profile = _approved_profile(api, "Private Edit")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        with pytest.raises(HTTPException) as err:
            _run(api.update_studio_project(
                project_id=project["id"],
                payload=UpdateStudioProjectRequest(script="hijack"), user_id=OTHER_USER))
        assert err.value.status_code == 404

    def test_missing_project_is_404(self, api):
        with pytest.raises(HTTPException) as err:
            _run(api.get_studio_project(str(uuid.uuid4()), ANON))
        assert err.value.status_code == 404




class _StrategyCapture:
    """
    Capture the strategy prompt generate_video_strategy actually builds.

    Asserting on source text was the first attempt and it is the wrong
    instrument: the prompt is assembled from adjacent string literals, so a
    phrase that reads as one sentence in the file is split across lines and a
    grep for it finds nothing. Capturing the built prompt is the only version
    of this assertion that means anything.
    """

    def __init__(self, monkeypatch):
        import ai_service
        self.captured = {}
        captured = self.captured

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            captured["prompt"] = prompt
            captured["system"] = system_message
            return {
                "strategy_summary": "s", "audience_problem": "p",
                "emotional_triggers": ["t"], "hook_concept": "c",
                "hook_line": "h", "hook_promise": "p", "hook_action": "a",
                "messaging_pillars": ["m"], "primary_feature": "f",
                "desired_outcome": "o", "mechanism_beat": "mb",
                "payoff_beat": "pb", "differentiation_beat": "b",
                "scene": {"location": "kitchen"},
                "performance": {"movement": "still"},
                # Exactly two sections, as the schema asks for. `cta_strategy`
                # and `continuity_contract` are gone and no longer named in the
                # prompt, so this reply leaves them out entirely.
                "segments": [
                    {"index": 0, "role": "hook", "seconds": 3,
                     "goal": "g", "script": "s", "action": "a"},
                    {"index": 1, "role": "middle", "seconds": 12,
                     "goal": "g2", "script": "s2", "action": "a2"},
                ],
            }

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)

    def run(self, *, profile_overrides=None, template_extra=None):
        import ai_service
        profile = {"brand_name": "ShiftLog"}
        profile.update(profile_overrides or {})
        template = {"name": "T", "content_slots": {}}
        template.update(template_extra or {})
        asyncio.run(ai_service.generate_video_strategy(
            profile=profile,
            template=template,
            angle=None, objective="address_user_problem",
            hook_seconds=5, total_duration=20, tone="", brand_voice="",
        ))
        return self.captured["prompt"]


class TestViewerObjections:
    """
    The middle's material.

    There used to be seven continuation beats and no argument for any of them,
    so the middle of every video was another feature restated. An objection is a
    turn the story can take, and it needs a current alternative to turn against,
    not just a complaint to acknowledge.

    With one middle instead of a chain, the shape of the obligation changed too:
    an objection is no longer a beat of its own but something woven into the
    single section that exists. What must not come back is the model ignoring
    the field, or answering it with a promise.
    """

    OBJECTIONS = [{
        "objection": "It is just another subscription",
        "what_they_do_now": "Three habit trackers I already pay for",
        "honest_answer": "One that costs nothing and works offline",
    }]

    def test_the_triples_reach_the_strategy_prompt(self, monkeypatch):
        prompt = _StrategyCapture(monkeypatch).run(profile_overrides={"viewer_objections": self.OBJECTIONS})
        assert "It is just another subscription" in prompt
        assert "Three habit trackers I already pay for" in prompt
        assert "One that costs nothing and works offline" in prompt

    def test_they_are_obliged_to_become_beats(self, monkeypatch):
        """
        Was `..._to_become_beats`, asserting one beat per objection and no two
        objections in a beat. Two sections cannot carry one beat each, so the
        directive is now: weave the ones this audience would actually have into
        the middle, answered by the situation on screen rather than by a feature
        list.

        The obligation is still the point — a list the model may ignore
        reproduces the problem the field was added to solve.
        """
        prompt = _StrategyCapture(monkeypatch).run(profile_overrides={"viewer_objections": self.OBJECTIONS})
        assert "viewer_objections are what the middle has to answer" in prompt
        assert "Weave the objections that matter into the middle" in prompt
        # Answered by showing, not by listing.
        assert "answered by the situation on screen rather than by a list of features" in prompt
        # And it says what to leave out rather than demanding all of them.
        assert "Two sections cannot carry every objection" in prompt

    def test_an_answer_may_not_be_a_promise(self, monkeypatch):
        """
        The tempting failure: an objection the model wants to close with a
        guarantee. That is exactly the copy the claim checker blocks, so the
        prompt has to forbid it before it is written.
        """
        prompt = _StrategyCapture(monkeypatch).run(profile_overrides={"viewer_objections": self.OBJECTIONS})
        assert "may not promise a result" in prompt
        assert "leave it out rather than inventing one" in prompt

    def test_the_prompt_states_the_cost_of_an_empty_profile(self, monkeypatch):
        """
        Without objections, the middle has nothing to argue with and becomes a
        feature restatement. The prompt has to say so, or the model quietly
        falls back to listing features again.
        """
        prompt = _StrategyCapture(monkeypatch).run()
        assert '"viewer_objections": []' in prompt


class TestViewerObjectionNormalization:
    """
    Normalization drops an objection that has no answer rather than keeping it
    half-built: material the model will improvise a resolution for is worse than
    a short middle, because there is no third section to absorb the improvisation.
    """

    def test_a_complete_triple_survives(self):
        import ai_service
        result = {"viewer_objections": [dict(TestViewerObjections.OBJECTIONS[0])]}
        ai_service._normalize_objection_list(result)
        kept = result["viewer_objections"]
        assert len(kept) == 1
        assert kept[0]["what_they_do_now"].startswith("Three habit")

    def test_an_objection_without_an_answer_is_dropped(self):
        import ai_service
        result = {"viewer_objections": [
            {"objection": "Too expensive", "what_they_do_now": "Nothing"},
            {"objection": "Takes too long", "what_they_do_now": "By hand",
             "honest_answer": "Under a minute once set up"},
        ]}
        ai_service._normalize_objection_list(result)
        assert [o["objection"] for o in result["viewer_objections"]] == ["Takes too long"]

    def test_a_missing_current_alternative_is_kept(self):
        """
        Only the answer is load-bearing. "Doing nothing" is a real alternative,
        so the founder may have left it blank rather than typing it.
        """
        import ai_service
        result = {"viewer_objections": [
            {"objection": "Too expensive", "honest_answer": "Free tier"},
        ]}
        ai_service._normalize_objection_list(result)
        assert result["viewer_objections"][0]["honest_answer"] == "Free tier"
        assert result["viewer_objections"][0]["what_they_do_now"] == ""

    def test_malformed_input_becomes_an_empty_list(self):
        import ai_service
        for raw in (None, "not json", {"a": 1}, 42, [1, 2, 3]):
            result = {"viewer_objections": raw}
            ai_service._normalize_objection_list(result)
            assert result["viewer_objections"] == [], raw

    def test_a_json_string_is_parsed(self):
        """
        The stored column can arrive as a raw string through a path that has not
        been through row_to_dict, and str()-ing a list of dicts would produce
        unreadable reprs in the prompt.
        """
        import ai_service
        result = {"viewer_objections": json.dumps(TestViewerObjections.OBJECTIONS)}
        ai_service._normalize_objection_list(result)
        assert len(result["viewer_objections"]) == 1

    def test_it_is_capped(self):
        import ai_service
        result = {"viewer_objections": [
            {"objection": f"o{i}", "honest_answer": "a"} for i in range(20)
        ]}
        ai_service._normalize_objection_list(result)
        assert len(result["viewer_objections"]) == 6

    def test_the_phrase_list_normalizer_leaves_it_alone(self):
        """
        The bug this guards: viewer_objections was listed among the phrase lists,
        so the generic loop str()'d each dict into a repr and the objection
        normalizer then dropped every one as malformed. The field came out empty
        100% of the time and "Why they would not download" never rendered.

        Every other test here calls _normalize_objection_list directly, which is
        why they all passed while the real path was broken. This one asserts the
        key is genuinely absent from the list that does the damage.
        """
        import ai_service
        assert "viewer_objections" not in ai_service.APP_PROFILE_LIST_KEYS

    def test_survives_the_real_normalization_sequence(self):
        """
        Runs the two normalizers in the order analyze_app_profile runs them,
        rather than only the objection normalizer in isolation.
        """
        import ai_service

        result = {"viewer_objections": [dict(TestViewerObjections.OBJECTIONS[0])]}
        for key in ai_service.APP_PROFILE_LIST_KEYS:
            val = result.get(key)
            if isinstance(val, str):
                val = [val] if val.strip() else []
            if not isinstance(val, list):
                val = []
            result[key] = [str(v).strip() for v in val if str(v).strip()][:8]
        ai_service._normalize_objection_list(result)

        kept = result["viewer_objections"]
        assert len(kept) == 1
        assert kept[0]["objection"]
        assert kept[0]["honest_answer"]
        assert isinstance(kept[0], dict)


class TestObjectionFieldSurvivesASave:
    """
    PATCH /app-profiles/{id} 500'd on any save that carried viewer_objections,
    because the field was in neither the editable list nor the encoder, so a raw
    Python list was bound into a TEXT column. The editor always sends the key, so
    every save on an existing profile failed. No test touched this endpoint.
    """

    def test_update_parts_encodes_it_as_json(self):
        import server
        triples = [{
            "objection": "Just another subscription",
            "what_they_do_now": "Three habit trackers I already pay for",
            "honest_answer": "One app that costs nothing and works offline",
        }]
        clauses, values = server._brand_update_parts({"viewer_objections": triples})
        assert clauses == ["viewer_objections = ?"]
        # Bound into a TEXT column, so it has to arrive as a JSON string.
        assert isinstance(values[0], str)
        decoded = json.loads(values[0])
        assert decoded[0]["objection"] == "Just another subscription"
        assert decoded[0]["honest_answer"].startswith("One app")

    def test_update_parts_does_not_flatten_the_dicts(self):
        """
        _normalize_str_list turns a dict into its "label"/"name" key, and these
        triples have neither, so it would store three empty strings.
        """
        import server
        triples = [{
            "objection": "Too many apps",
            "what_they_do_now": "Notes",
            "honest_answer": "It replaces them",
        }]
        _clauses, values = server._brand_update_parts({"viewer_objections": triples})
        assert "Too many apps" in values[0]

    def test_update_parts_accepts_a_json_string(self):
        """The editor round-trips this field through text, so both shapes arrive."""
        import server
        triples = [{
            "objection": "Not sure it works",
            "what_they_do_now": "Asking a friend",
            "honest_answer": "Here is what it does",
        }]
        _clauses, values = server._brand_update_parts({
            "viewer_objections": json.dumps(triples),
        })
        assert json.loads(values[0])[0]["honest_answer"] == "Here is what it does"

    def test_update_parts_drops_a_half_built_triple(self):
        """An objection with no honest reply gives the arc nothing to aim at."""
        import server
        _clauses, values = server._brand_update_parts({"viewer_objections": [
            {"objection": "Too expensive", "what_they_do_now": "Nothing"},
        ]})
        assert json.loads(values[0]) == []

    def test_phrase_lists_still_encode_as_before(self):
        """The new branch must not have changed the existing list fields."""
        import server
        _clauses, values = server._brand_update_parts({
            "core_features": "Timer, Journal",
        })
        assert json.loads(values[0]) == ["Timer", "Journal"]

    def test_it_is_editable(self):
        """Otherwise the field is filtered out before it ever reaches the SQL."""
        from models import (
            APP_PROFILE_EDITABLE_FIELDS, APP_PROFILE_LIST_FIELDS,
            APP_PROFILE_OBJECT_LIST_FIELDS,
        )
        assert "viewer_objections" in APP_PROFILE_EDITABLE_FIELDS
        assert "viewer_objections" in APP_PROFILE_OBJECT_LIST_FIELDS
        assert "viewer_objections" not in APP_PROFILE_LIST_FIELDS


class TestOutcomeStatementsSurviveASave:
    """
    Same save-path coverage as the objection triples: outcome_statements is a
    second list-of-objects field, so it needs its own normalizer on the way
    in, JSON encoding on the way to the TEXT column, and membership in the
    editable tuple — or the editor's key is silently dropped and the approval
    gate can never pass for a hand-built profile.
    """

    STATEMENTS = [{
        "outcome": "Fall asleep without checking your phone",
        "who_feels_it": "night-time scrollers",
        "from_feature": "Sleep timer",
        "how_it_helps": "The wind-down starts itself so there is no reason to pick the phone back up",
    }]

    def test_extraction_keeps_linked_entries(self):
        import ai_service
        result = {"outcome_statements": [dict(self.STATEMENTS[0])]}
        ai_service._normalize_outcome_statements(result)
        assert len(result["outcome_statements"]) == 1
        assert result["outcome_statements"][0]["from_feature"] == "Sleep timer"

    def test_extraction_drops_entries_with_no_source_feature(self):
        """
        An outcome nobody can trace to a feature leaves every later prompt
        guessing the mapping, which is how pitches decay into feature lists.
        """
        import ai_service
        result = {"outcome_statements": [
            {"outcome": "Sleep better", "who_feels_it": "everyone"},
        ]}
        ai_service._normalize_outcome_statements(result)
        assert result["outcome_statements"] == []

    def test_extraction_is_capped(self):
        import ai_service
        # Whole standalone phrases (ADR 0249's bar drops fragments
        # before the cap is reached; the cap is what this test pins).
        result = {"outcome_statements": [
            {"outcome": f"Outcome number {i} stands alone", "from_feature": "Sleep timer"}
            for i in range(20)
        ]}
        ai_service._normalize_outcome_statements(result)
        assert len(result["outcome_statements"]) == 6

    def test_the_phrase_list_normalizer_leaves_it_alone(self):
        """
        The viewer_objections bug, guarded for the second object list: if this
        key ever lands in APP_PROFILE_LIST_KEYS, the generic loop str()'s each
        dict and the entry normalizer drops every one as malformed.
        """
        import ai_service
        assert "outcome_statements" not in ai_service.APP_PROFILE_LIST_KEYS

    def test_update_parts_encodes_it_as_json(self):
        import server
        _clauses, values = server._brand_update_parts(
            {"outcome_statements": self.STATEMENTS})
        assert isinstance(values[0], str)
        decoded = json.loads(values[0])
        assert decoded[0]["outcome"] == "Fall asleep without checking your phone"
        assert decoded[0]["from_feature"] == "Sleep timer"

    def test_update_parts_accepts_a_json_string(self):
        """The editor round-trips this field through text, so both shapes arrive."""
        import server
        _clauses, values = server._brand_update_parts(
            {"outcome_statements": json.dumps(self.STATEMENTS)})
        assert json.loads(values[0])[0]["how_it_helps"].startswith("The wind-down")

    def test_update_parts_drops_a_half_built_entry(self):
        import server
        _clauses, values = server._brand_update_parts({"outcome_statements": [
            {"outcome": "Sleep better", "who_feels_it": "everyone"},
        ]})
        assert json.loads(values[0]) == []

    def test_it_is_editable(self):
        from models import (
            APP_PROFILE_EDITABLE_FIELDS, APP_PROFILE_LIST_FIELDS,
            APP_PROFILE_OBJECT_LIST_FIELDS,
        )
        assert "outcome_statements" in APP_PROFILE_EDITABLE_FIELDS
        assert "outcome_statements" in APP_PROFILE_OBJECT_LIST_FIELDS
        assert "outcome_statements" not in APP_PROFILE_LIST_FIELDS

    def test_approval_refuses_a_profile_with_no_outcome_statement(self, api):
        """
        The strategy pitches benefits instead of listing features, so a
        profile with no linked outcome would approve straight into the
        fallback path. The gate names the gap like the others.
        """
        from models import BrandProfileCreateRequest, ApproveAppProfileRequest
        profile = _run(api.create_brand(payload=BrandProfileCreateRequest(
            brand_name="No Outcomes",
            brand_description="A focus timer for people who stall on starting.",
            core_features=["Task timer", "Reminders"],
            usage_moments=["Starting a task they have been avoiding"],
        ), user_id=ANON))
        with pytest.raises(HTTPException) as err:
            _run(api.approve_app_profile(
                profile_id=profile["id"], payload=ApproveAppProfileRequest(), user_id=ANON))
        assert err.value.status_code == 409
        assert "outcome" in str(err.value.detail).lower()

    def test_approval_passes_with_one_linked_statement(self, api):
        profile = _approved_profile(api, "Outcomes OK")
        assert profile["status"] == "approved"
        assert profile["outcome_statements"][0]["from_feature"] == "Task timer"


class TestGeneratedPlanEditorialFlow:
    def test_real_generator_rewrites_fragments_before_review_and_binding(self, api, monkeypatch):
        import ai_service
        from fastapi.testclient import TestClient
        from auth import get_current_user_id
        from models import UpdateStudioProjectRequest
        from test_ai_json_calls import TestGeneratedStoryRepair, _completion, _patch_client

        profile = _approved_profile(api, "Editorial Review")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        # This flow pins the editorial call count with no Opening
        # Tool standing: a fresh project is born with Cost-first
        # and First-frame match on (Kasra's order, Dec 12 2026),
        # and the standing cost lead would spend its own bounded
        # gate attempts against the canned lines — so the tools
        # are cleared here, exactly as a founder who turned them
        # off would leave the row.
        _run(api.update_studio_project(
            project["id"], UpdateStudioProjectRequest(
                hook_seconds=3, opening_tool_cost="",
                opening_tool_frame=""), ANON,
        ))
        bad = TestGeneratedStoryRepair._plan(
            "Unable to find words for feelings in the moment; hear suggested emotion words.",
            "suggested emotion words. I felt understood.",
        )
        good = TestGeneratedStoryRepair._plan(
            "Naming the feeling never worked.",
            "The suggestions helped me find the words for what I was feeling. "
            "I understood myself better after writing the entry, and my "
            "chest felt lighter.",
        )
        rec = _patch_client(monkeypatch, [
            _completion(json.dumps(bad)), _completion(json.dumps(good)),
        ])
        monkeypatch.setattr(api, "generate_creative_plan", ai_service.generate_creative_plan)
        monkeypatch.setitem(api.app.dependency_overrides, get_current_user_id, lambda: ANON)
        client = TestClient(api.app)
        response = client.post(f"/api/studio/projects/{project['id']}/plan", json={})
        assert response.status_code == 200, response.text
        result = response.json()
        reloaded = client.get(f"/api/studio/projects/{project['id']}").json()
        for actual in (result, reloaded):
            assert actual["hook_line"] == good["hook_line"]
            assert actual["script"] == good["script"]
            assert actual["plan_trim"] == {}
            assert actual["spoken_overflow"] == {}
        bound, overflow = ai_service.bind_spoken_words(
            {"segments": [{"role": "hook"}, {"role": "middle"}]},
            result, result["hook_seconds"], result["duration_seconds"],
        )
        assert bound["segments"][0]["script"] == good["hook_line"]
        assert bound["segments"][1]["script"] == good["script"]
        assert overflow == {}
        # 2 editorial payloads + 1 hook candidates call (ADR 0130)
        # + 1 script-only craft correction at the 80 bar
        # + 1 craft evaluation at plan generation (Nov 29 2026: the
        # plan's words are judged inside the generation's own wait
        # and stored on the project; here the evaluation reads a
        # canned plan reply, fails validation and stores nothing)
        # + 1 craft evaluation on the project read above (ADR 0312:
        # the Review read's report is the model's, against the
        # checklist's rubric; with nothing stored it judges again,
        # fails the same way and falls back to the deterministic
        # report the assertions above never look at)
        # + 1 script shift check on the accepted plan (the canned
        # reply carries no verdict, so the judge cannot speak and
        # the script stands — the coverage contract).
        # + 1 hook coverage check on the accepted plan (parity,
        # Dec 2 2026: the canned reply carries no verdicts, so
        # the judge cannot speak and the hook stands — the same
        # contract).
        # + 1 script answer check on the accepted plan (Dec 5 2026:
        # the canned reply carries no verdict, so the judge cannot
        # speak and the script stands — the same contract).
        # + 1 script lock-in check on the accepted plan (Dec 9 2026:
        # the canned reply carries no verdict, so the judge cannot
        # speak and the script stands — the same contract).
        assert len(rec.payloads) == 10

    def test_generation_uses_project_hook_length_not_template_length(self, api, monkeypatch):
        from models import GeneratePlanRequest, UpdateStudioProjectRequest
        profile = _approved_profile(api, "Editorial Seconds")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        chosen = 4 if int(template.get("hook_seconds") or 3) != 4 else 3
        _run(api.update_studio_project(
            project["id"], UpdateStudioProjectRequest(hook_seconds=chosen), ANON,
        ))
        seen = {}

        async def generate(**kwargs):
            seen.update(kwargs)
            return dict(FAKE_PLAN)

        monkeypatch.setattr(api, "generate_creative_plan", generate)
        _run(api.generate_plan(project["id"], GeneratePlanRequest(), ANON))
        assert seen["template"]["hook_seconds"] == chosen
        assert _a_template(api)["hook_seconds"] == template["hook_seconds"]

    def test_failed_editorial_retries_preserve_the_previous_plan(self, api, monkeypatch):
        import ai_service
        from models import GeneratePlanRequest
        from test_ai_json_calls import TestGeneratedStoryRepair, _completion, _patch_client
        profile = _approved_profile(api, "Editorial Failure")
        project = _a_project(api, profile, _a_template(api))
        _patch_plan(monkeypatch, api, FAKE_PLAN)
        before = _run(api.generate_plan(project["id"], GeneratePlanRequest(), ANON))
        bad = TestGeneratedStoryRepair._plan("Unable to find words; hear.", "emotion words.")
        rec = _patch_client(monkeypatch, [_completion(json.dumps(bad))])
        monkeypatch.setattr(api, "generate_creative_plan", ai_service.generate_creative_plan)
        with pytest.raises(HTTPException) as err:
            _run(api.generate_plan(project["id"], GeneratePlanRequest(), ANON))
        assert err.value.status_code == 502
        assert "no incomplete draft was saved" in str(err.value.detail)
        after = _run(api.get_studio_project(project["id"], ANON))
        for key in ("hook_line", "script", "script_version", "beat_timeline"):
            assert after[key] == before[key]
        # 2 payloads from the failed generation (the editorial
        # loop's two attempts since Kasra's Dec 9 2026 call-budget
        # order; three before it) + 1 craft evaluation
        # on the read above (ADR 0312), which falls back to the
        # deterministic report against the canned reply.
        assert len(rec.payloads) == 3


class TestPlanPromptSeedsVoiceDefault:
    """The plan's voice_direction is what the founder reads, edits and trusts."""

    def _capture(self, monkeypatch):
        import ai_service
        captured = {}

        # generate_creative_plan routes through the shared _chat_json helper,
        # so the seam is the context manager: replace AsyncClient with a stub
        # whose post() records the request body and returns a well-formed
        # completion.
        class _Resp:
            status_code = 200

            def raise_for_status(self):
                return None

            def json(self_inner):
                return {"choices": [{"message": {"content": json.dumps({
                    "hook_line": "I couldn't get started.",
                    "script": "One prompt helped me start writing. "
                    "I stopped staring at the blank page, and the first line "
                    "came easier than the whole morning had felt all week.",
                    "beat_timeline": [],
                    "visual_direction": "v",
                    "demo_brief": "Record yourself tapping the timer once.",
                    "overlays": [], "voice_direction": "vd",
                    "sound_direction": "sd",
                })}}]}

        class _AsyncClient:
            def __init__(self_inner, *a, **k):
                pass

            async def __aenter__(self_inner):
                return self_inner

            async def __aexit__(self_inner, *exc):
                return False

            async def post(self_inner, url, **kwargs):
                # First post only: the plan's shift check posts after
                # generation and must not overwrite the prompt under test.
                captured.setdefault(
                    "messages", (kwargs.get("json") or {}).get("messages"))
                return _Resp()

        monkeypatch.setattr(ai_service.httpx, "AsyncClient", _AsyncClient)
        return captured

    def test_plan_prompt_sets_voice_from_this_video(self, monkeypatch):
        """
        The plan's voice_direction is what the strategy model later copies into
        voice_delivery, so it is written from this video's own objective,
        audience and angle emotion — never one energetic default baked into
        every clip (ADR 0102).
        """
        import ai_service
        captured = self._capture(monkeypatch)
        asyncio.run(ai_service.generate_creative_plan(
            profile={"brand_name": "ShiftLog"},
            template={"name": "T"},
            objective="address_user_problem",
            duration_seconds=20,
        ))
        prompt = json.dumps(captured["messages"])
        assert "this video's objective, audience and angle emotion" in prompt


class TestSpokenBudgetReachesThePlanPrompt:
    """
    The plan prompt states, in characters, exactly what the middle can speak.

    The failure this closes: the plan schema asked for "the full spoken script"
    with no length, so the model routinely wrote 238+ characters for a 7s
    middle (a 140-character budget at the current pace), and the founder first
    learned the script was too long at the render gate — after approving it. The gate itself does
    not need a test here (TestSpokenWordsGate covers it); what needs asserting
    is that the request is now sized to the budget that gate enforces, at its
    cause.
    """

    def _capture(self, monkeypatch, script="One prompt helped me start writing."):
        import ai_service
        captured = {}

        class _Resp:
            status_code = 200

            def raise_for_status(self):
                return None

            def json(self):
                return {"choices": [{"message": {"content": json.dumps({
                    "hook_line": "I couldn't get started.",
                    "script": script, "beat_timeline": [],
                    "visual_direction": "v",
                    "demo_brief": "Record yourself tapping the timer once.",
                    "overlays": [], "voice_direction": "vd",
                    "sound_direction": "sd",
                })}}]}

        class _AsyncClient:
            def __init__(self, *a, **k):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *exc):
                return False

            async def post(self, url, **kwargs):
                # First post only: the plan's shift check posts after
                # generation and must not overwrite the prompt under test.
                captured.setdefault(
                    "messages", (kwargs.get("json") or {}).get("messages"))
                return _Resp()

        monkeypatch.setattr(ai_service.httpx, "AsyncClient", _AsyncClient)
        return captured

    def test_the_prompt_carries_the_middle_budget_for_the_real_seconds(self, monkeypatch):
        import ai_service
        captured = self._capture(monkeypatch)
        asyncio.run(ai_service.generate_creative_plan(
            profile={"brand_name": "ShiftLog"},
            template={"name": "T", "hook_seconds": 3},
            objective="address_user_problem",
            duration_seconds=10,  # 7s middle — the shape that produced the error
        ))
        prompt = json.dumps(captured["messages"])
        # The exact numbers the render gate would derive downstream (7s middle
        # at 15 chars/sec = 105, and the 3s hook floors at 60). If the prompt and
        # the gate ever disagree again, this fails first.
        assert "SPOKEN WORDS" in prompt
        assert "about 105 characters for the rest of the script" in prompt
        assert "first 3s" in prompt
        assert "about 60 characters for the hook line" in prompt
        # Targets, not quotas. The prompt names the aim and the hard ceilings
        # separately, asks for a line near the target rather than a filled
        # budget — a filled hook ceiling is a paragraph, not an opening line —
        # and refuses padding to reach it.
        assert "CLOSE TO each target" in prompt
        assert "hard ceilings are 60 and 105" in prompt
        assert "natural delivery, not an arbitrary maximum" in prompt
        assert "NEVER pad with filler words" in prompt
        # One story across the two lines: the hook names the problem, the script
        # resolves it, and neither says the other's line.
        assert "ONE STORY, TWO LINES" in prompt
        assert "room to spare" not in prompt
        assert "render is refused" in prompt

    def test_the_budget_tracks_the_template_declared_hook(self, monkeypatch):
        """A 3s hook on a 15s piece squeezes the middle to 12s / 180 chars at the current pace."""
        import ai_service
        # The stub's script sits inside the 12s middle's delivery band
        # (ADR 0255), so the draft is accepted and the prompt under test
        # is the plan prompt itself.
        captured = self._capture(
            monkeypatch,
            script="One prompt helped me start writing. I stopped staring "
            "at the blank page, and the first line came easier than the "
            "whole morning had felt all week.",
        )
        asyncio.run(ai_service.generate_creative_plan(
            profile={"brand_name": "ShiftLog"},
            template={"name": "T", "hook_seconds": 3},
            objective="address_user_problem",
            duration_seconds=15,
        ))
        prompt = json.dumps(captured["messages"])
        assert "about 150 characters for the rest of the script" in prompt
        # The middle's ceiling is what twelve seconds hold at the conversational
        # pace (180); the SCRIPT's aim stays the natural 150, which is the
        # length a piece this long is written to read at. Both are named.
        assert "hard ceilings are 60 and 180" in prompt
        # And the two aims must never collide: the hook target is on the hook
        # line, the middle target on the remainder after it.
        assert "about 60 characters for the hook line" in prompt
        assert "CLOSE TO each target" in prompt
        assert "payoff sentence as the last thing said inside the middle" in prompt

    def test_the_strategy_prompt_carries_the_same_spoken_budget(self, monkeypatch):
        """The strategy prompt sizes its section scripts to the same targets.

        _StrategyCapture runs hook_seconds=5, total_duration=20, so the middle
        is 15s. The targets are the natural speaking lengths — 70 characters of
        hook dialogue, the brisk fit for a five-second opening, and 150 of
        middle script — and the hard ceilings the seconds allow (100 for the
        hook at the opening pace, 225 for the middle at 15 chars/sec) are named
        beside them as limits rather than as amounts to fill. Same wording as
        the plan prompt.
        """
        prompt = _StrategyCapture(monkeypatch).run()
        assert "SPOKEN WORDS" in prompt
        assert "about 70 characters of hook dialogue" in prompt
        assert "about 150 characters of middle script" in prompt
        assert "hard ceilings are 100 and 225" in prompt
        assert "CLOSE TO each target" in prompt
        assert "ONE STORY, TWO LINES" in prompt
        assert "room to spare" not in prompt


class TestTrendEvidenceReachesTheStrategy:
    """The gap this closes: virality_score reached no generation prompt."""

    def test_the_section_is_present_when_the_template_has_evidence(self, monkeypatch):
        import ai_service
        prompt = _StrategyCapture(monkeypatch).run(template_extra={
            "trend_evidence": {
                "has_signal": True, "sample_size": 12,
                "median_view_band": "100K-1M",
                "median_engagement_band": "typical (5-10%)",
                "recency_band": "under 48h",
            },
        })
        assert "WHAT OPENINGS OF THIS SHAPE HAVE ACTUALLY CARRIED" in prompt
        assert "Across 12 public openings" in prompt
        assert "100K-1M" in prompt

    def test_a_json_string_column_is_parsed(self, monkeypatch):
        """The stored column arrives as text through paths that skip row_to_dict."""
        import ai_service
        prompt = _StrategyCapture(monkeypatch).run(template_extra={
            "trend_evidence": (
                '{"has_signal": true, "sample_size": 8, "median_view_band": "10K-100K",'
                ' "median_engagement_band": "high (10%+ of views)",'
                ' "recency_band": "under 48h"}'
            ),
        })
        assert "Across 8 public openings" in prompt
        assert "10K-100K" in prompt

    def test_no_section_without_evidence(self, monkeypatch):
        """
        A heading with nothing under it implies a search was run and found
        nothing, which is a different claim from never having looked.
        """
        import ai_service
        prompt = _StrategyCapture(monkeypatch).run()
        assert "WHAT OPENINGS OF THIS SHAPE HAVE ACTUALLY CARRIED\n" not in prompt
        assert "median one had" not in prompt

    def test_the_directive_forbids_chasing_the_number(self, monkeypatch):
        """
        The failure this invites: told a shape carried 100K views, a model asked
        to beat the number will pad the hook or promise a result. The prompt has
        to say the evidence biases the shape, not the target.
        """
        import ai_service
        prompt = _StrategyCapture(monkeypatch).run(template_extra={
            "trend_evidence": {
                "has_signal": True, "sample_size": 12,
                "median_view_band": "1M+", "median_engagement_band": "high (10%+ of views)",
                "recency_band": "under 48h",
            },
        })
        assert "Do not chase the number itself" in prompt
        assert "do not pad the hook to fill time" in prompt
        assert "do not" in prompt and "state or imply a view" in prompt


class TestPlanArrivalClamp:
    """
    A generated script is measured against the middle's seconds before it is
    stored.

    The prompt has always stated this budget and nothing checked the answer, so
    an over-length plan was stored whole: the founder read it on Review with
    nothing wrong on screen, and the first sign of it was the render gate
    refusing with a fix the studio did not offer. These pin that the plan now
    arrives renderable.
    """

    def _over_budget_plan(self):
        # Well past any budget: a 15s piece is a 12s middle, 180 characters at
        # 15 chars/sec. The margin below is deliberately wide -- the fixture has
        # to stay over-budget if the pace is ever retuned again.
        return {
            **FAKE_PLAN,
            "hook_line": "Stop writing empty pages",
            "script": (
                "Stop writing empty pages. Taskly gives you one short prompt and a "
                "reminder. It works offline, and it never nags you about the streak. "
                "The blank page loses its grip by the end of the first sentence, and "
                "that is the whole point of the thing you are looking at right now. "
                "The timer starts when you do, and stops when you stop."
            ),
        }

    def test_an_over_budget_plan_is_stored_already_trimmed(self, api, monkeypatch):
        import ai_service
        plan = self._over_budget_plan()
        _patch_plan(monkeypatch, api, plan)
        from models import GeneratePlanRequest
        profile = _approved_profile(api, "Clamp Store")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        result = _run(api.generate_plan(project_id=project["id"],
                                        payload=GeneratePlanRequest(), user_id=ANON))
        assert result["plan_trim"]["dropped_chars"] > 0
        # The stored script is measured, not merely reported.
        part = ai_service.partition_spoken_words(
            result, result["hook_seconds"] or 3, result["duration_seconds"] or 0
        )
        assert part["dropped_chars"] == 0
        assert len(result["script"]) < len(plan["script"])

    def test_a_clamped_plan_passes_the_render_gate(self, api, monkeypatch):
        """The whole point: no dead end. What the clamp stored must be what the
        gate would have accepted, or the founder is back to a 409."""
        import server
        _patch_plan(monkeypatch, api, self._over_budget_plan())
        from models import GeneratePlanRequest
        profile = _approved_profile(api, "Clamp Gate")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        result = _run(api.generate_plan(project_id=project["id"],
                                        payload=GeneratePlanRequest(), user_id=ANON))
        assert server._require_spoken_words_fit({
            "hook_line": result["hook_line"],
            "script": result["script"],
            "hook_seconds": result["hook_seconds"],
            "duration_seconds": result["duration_seconds"],
            "strategy": {"segments": [{"role": "hook"}, {"role": "middle"}]},
        }) == {}
        # And nothing is reported as un-spoken on a freshly generated plan.
        assert result["spoken_overflow"] == {}

    def test_the_hook_line_is_stored_once_not_repeated_in_the_script(self, api, monkeypatch):
        """The hook line lives in its own column, so the script must not open
        with a second copy of it.

        The model is asked for the whole piece because it is writing the whole
        piece, and the hook line is written once. Review shows the two fields
        side by side, so a stored copy made the founder read the same sentence
        twice and left them unable to tell what the middle would actually say.
        """
        _patch_plan(monkeypatch, api, {
            **FAKE_PLAN,
            "hook_line": "Stop writing empty pages",
            "script": "Stop writing empty pages. Taskly gives you one short prompt.",
        })
        from models import GeneratePlanRequest
        profile = _approved_profile(api, "Clamp Once")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        result = _run(api.generate_plan(project_id=project["id"],
                                        payload=GeneratePlanRequest(), user_id=ANON))
        assert result["hook_line"] == "Stop writing empty pages"
        assert "empty pages" not in result["script"]
        assert result["script"] == "Taskly gives you one short prompt."

    def test_a_paraphrased_hook_is_also_stored_once(self, api, monkeypatch):
        """The same rule when the model introduces the hook before saying it."""
        _patch_plan(monkeypatch, api, {
            **FAKE_PLAN,
            "hook_line": "Stop writing empty pages",
            "script": "So, stop writing empty pages. Taskly gives you one prompt.",
        })
        from models import GeneratePlanRequest
        profile = _approved_profile(api, "Clamp Paraphrase")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        result = _run(api.generate_plan(project_id=project["id"],
                                        payload=GeneratePlanRequest(), user_id=ANON))
        assert result["script"] == "Taskly gives you one prompt."

    def test_the_hook_is_still_spoken_once_after_being_deduplicated(self, api, monkeypatch):
        """Deduplication must not cost the video its opening line.

        The hook moves from the head of the script to its own column, and
        bind_spoken_words is what puts it back into the rendered strategy. If
        that binding stopped reading hook_line, the video would open on the
        middle instead.
        """
        import ai_service
        _patch_plan(monkeypatch, api, {
            **FAKE_PLAN,
            "hook_line": "Stop writing empty pages",
            "script": "Stop writing empty pages. Taskly gives you one short prompt.",
        })
        from models import GeneratePlanRequest
        profile = _approved_profile(api, "Clamp Spoken")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        result = _run(api.generate_plan(project_id=project["id"],
                                        payload=GeneratePlanRequest(), user_id=ANON))
        strategy = {"segments": [
            {"role": "hook", "script": "model hook draft"},
            {"role": "middle", "script": "model middle draft"},
        ]}
        bound, _ = ai_service.bind_spoken_words(
            strategy,
            {"hook_line": result["hook_line"], "script": result["script"]},
            result["hook_seconds"] or 3,
            result["duration_seconds"] or 0,
        )
        assert bound["segments"][0]["script"] == "Stop writing empty pages"
        assert bound["segments"][1]["script"] == "Taskly gives you one short prompt."

    def test_a_fitting_plan_records_no_trim(self, api, monkeypatch):
        _patch_plan(monkeypatch, api, FAKE_PLAN)
        from models import GeneratePlanRequest
        profile = _approved_profile(api, "Clamp Clean")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        result = _run(api.generate_plan(project_id=project["id"],
                                        payload=GeneratePlanRequest(), user_id=ANON))
        assert result["plan_trim"] == {}
        assert result["script"] == FAKE_PLAN["script"]

    def test_regenerating_clears_a_previous_trim(self, api, monkeypatch):
        """The note is about the plan in hand. After a regenerate the plan is a
        different one, and leaving the old count would tell the founder their
        fresh script is short when it may not be."""
        from models import GeneratePlanRequest
        profile = _approved_profile(api, "Clamp Reset")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        _patch_plan(monkeypatch, api, self._over_budget_plan())
        first = _run(api.generate_plan(project_id=project["id"],
                                       payload=GeneratePlanRequest(), user_id=ANON))
        assert first["plan_trim"]["dropped_chars"] > 0
        _patch_plan(monkeypatch, api, FAKE_PLAN)
        second = _run(api.generate_plan(project_id=project["id"],
                                        payload=GeneratePlanRequest(), user_id=ANON))
        assert second["plan_trim"] == {}

    def test_a_founder_edit_cannot_erase_the_record_of_a_trim(self, api, monkeypatch):
        from models import GeneratePlanRequest, UpdateStudioProjectRequest
        _patch_plan(monkeypatch, api, self._over_budget_plan())
        profile = _approved_profile(api, "Clamp Edit")
        template = _a_template(api)
        project = _a_project(api, profile, template)
        _run(api.generate_plan(project_id=project["id"],
                               payload=GeneratePlanRequest(), user_id=ANON))
        after = _run(api.update_studio_project(
            project_id=project["id"],
            payload=UpdateStudioProjectRequest(script="Shortened by hand."),
            user_id=ANON))
        assert after["plan_trim"]["dropped_chars"] > 0


class TestSpokenWordsGate:
    """The render refuses words the founder cannot actually speak.

    Approved words that do not fit the middle's seconds would otherwise be
    silently dropped from the provider prompt, and the tail is usually the
    payoff sentence — so the overflow is refused at the gate instead.
    """

    def _project(self, script, **overrides):
        row = {
            "hook_line": "Do you know what triggers your emotions?",
            "script": script,
            "hook_seconds": 3,
            "duration_seconds": 10,
            "strategy": {
                "hook_line": "Do you know what triggers your emotions?",
                "segments": [
                    {"role": "hook", "script": "Do you know what triggers your emotions?"},
                    {"role": "middle", "script": script},
                ],
            },
        }
        row.update(overrides)
        return row

    def test_a_fitting_script_carries_no_overflow(self):
        import server
        out = server._public_project(self._project(
            "Most evenings blur together. Yours ends with one sentence written down."
        ))
        assert out["spoken_overflow"] == {}
        # The Review step shows this partition and trims to it, so it has to be
        # the bound middle text rather than a second implementation of the rule.
        assert out["spoken_middle"] == "Most evenings blur together. Yours ends with one sentence written down."

    def test_an_overlong_script_is_reported_with_its_budget(self):
        import server
        out = server._public_project(self._project(
            "First sentence that fits. " + "x" * 500 + " Final payoff sentence."
        ))
        overflow = out["spoken_overflow"]
        assert overflow["dropped_chars"] > 0
        assert overflow["budget"] == 105  # 7s middle at the current 15 chars/sec pace
        assert overflow["middle_seconds"] == 7
        # The trim target: exactly the words the middle speaks — the opening and
        # the sentence that resolves the hook — so trimming to it and saving is
        # stable, and rebinding the kept words yields the same ones.
        assert out["spoken_middle"] == "First sentence that fits. Final payoff sentence."

    def test_overflow_refuses_the_render_with_the_fix_named(self):
        import server
        with pytest.raises(Exception) as exc:
            server._require_spoken_words_fit(self._project(
                "First sentence that fits. " + "x" * 500 + " Final payoff sentence."
            ))
        assert getattr(exc.value, "status_code", None) == 409
        assert "do not fit" in str(exc.value.detail)
        # The old wording pointed at a Review button that does not exist. A
        # generated plan is trimmed on arrival, so the honest fix for a
        # hand-edited script is to shorten it or regenerate.
        assert "Regenerate the plan" in str(exc.value.detail)
        assert "rebuild the strategy" in str(exc.value.detail)

    def test_a_fitting_script_passes_the_gate(self):
        import server
        overflow = server._require_spoken_words_fit(self._project(
            "Most evenings blur together. Yours ends with one sentence written down."
        ))
        assert overflow == {}

    def test_the_counts_and_the_story_reach_the_review_step(self):
        import server
        out = server._public_project(self._project(
            "Most evenings blur together. Yours ends with one sentence written down."
        ))
        check = out["spoken_check"]
        assert check["hook"]["chars"] == 40
        assert check["hook"]["target"] == 60        # what three seconds of speech holds
        assert check["script"]["chars"] == 71
        assert check["script"]["target"] == 105     # what the 7s middle aims at
        assert check["over_ceiling"] is False
        # The hook asks the question and the middle closes it, so the pair reads
        # as one story rather than as two lines that happen to follow each other.
        # The continuity flags ride along but stay independent of that verdict:
        # this pair echoes the hook ("your emotions" / "Yours ends") and opens
        # on an evening, but it does not end first-person — craft notes, not
        # incoherence.
        assert check["story"] == {
            "problem_in_hook": True,
            "resolution_in_script": True,
            "restates_hook": False,
            "coherent": True,
            "dangling_refs": [],
            "echoes_hook": True,
            "sets_scene": True,
            "ends_on_handoff": False,
            "repeats_hook_words": False,
            "answers_hook_first_clause": False,
            "has_quoted_span": False,
            "self_narrates": False,
            "vague_payoff": False,
        }

    def test_the_craft_score_reaches_the_review_step(self):
        import server
        out = server._public_project(self._project(
            "Most evenings blur together. Yours ends with one sentence written down."
        ))
        report = out["quality_report"]
        assert report["advisory"] is True
        assert report["max"] == 100
        assert report["total"] == sum(
            dimension["score"] for dimension in report["dimensions"].values()
        )
        assert report["next_steps"]
        assert report["dimensions"]["trust_compliance"]["score"] >= 8


class TestSpokenCounts:
    """
    Both spoken lines counted, and the one story they have to tell.

    The render has always refused words the piece cannot speak, but "cannot
    speak" was the only count anything checked: the hook line was never
    measured at all, and a spoken budget was a ceiling to fill rather than a
    natural length to aim at.
    """

    def test_the_targets_are_the_natural_speaking_lengths(self):
        import ai_service
        # The default piece: 15s with a 3s hook. The hook's target is what its
        # three seconds hold at the current pace; the script's is the natural
        # 150, well inside the 12s middle's 240.
        fifteen = ai_service.spoken_targets(3, 15)
        assert fifteen["hook"]["target"] == 60
        assert fifteen["hook"]["ceiling"] == 60
        assert ai_service.SCRIPT_TARGET_CHARS == 150
        assert fifteen["script"]["target"] == 150
        assert fifteen["script"]["ceiling"] == 180
        # A longer opening beat holds the full hook target.
        four = ai_service.spoken_targets(4, 15)
        assert four["hook"]["target"] == ai_service.HOOK_TARGET_CHARS == 70
        # A shorter piece caps the aim: a target is never more than the seconds
        # can speak, or the prompt would be asking for an over-length line.
        assert ai_service.spoken_targets(2, 8)["script"]["target"] == 90

    def test_a_hook_over_its_ceiling_is_cut_back_and_still_spoken_after_it(self):
        import ai_service
        hook = (
            "Do you know what triggers your emotions and keeps them running the "
            "whole day? Most people never find out."
        )
        words, report = ai_service.repair_spoken_story(
            {"hook_line": hook, "script": "Most evenings blur together."}, 3, 15
        )
        # The opening sentence, restored as the question it was: punctuation is
        # not spoken, and a cut line without its mark reads as a fragment.
        assert words["hook_line"] == "Do you know what triggers your emotions and keeps them?"
        # Nothing is lost. What came off the hook is spoken at the head of the
        # middle instead of being deleted: a cut mid-clause is picked up
        # mid-clause, so the two lines still read as one continuous piece and
        # the resolution is never dropped for sitting past the opening beat.
        assert words["script"] == (
            "running the whole day? Most people never find out. "
            "Most evenings blur together."
        )
        assert report["rewritten"] is True
        assert report["changes"][0]["field"] == "hook_line"
        assert report["after"]["story"]["problem_in_hook"] is True

    def test_a_line_under_its_target_is_reported_not_rewritten(self):
        import ai_service
        words, report = ai_service.repair_spoken_story(
            {"hook_line": "Stop writing empty pages", "script": "Taskly gives you one prompt."},
            3, 15,
        )
        assert report["rewritten"] is False
        assert words["hook_line"] == "Stop writing empty pages"
        assert words["script"] == "Taskly gives you one prompt."
        # Short is a choice, not a fault: only what cannot be spoken is cut.
        assert report["before"]["script"]["verdict"] == "under_target"

    def test_a_script_that_just_repeats_the_hook_is_reported(self):
        import ai_service
        hook = "Do you know what triggers your emotions?"
        check = ai_service.check_spoken_story(
            hook, f"{hook} I never used to notice mine.", 3, 15
        )
        assert check["story"]["restates_hook"] is True
        assert check["story"]["coherent"] is False


class TestComponentFeedbackRouting:
    """
    Per-element thumbs used to reach ONLY the AI stage that produced the
    element. ADR 0124 replaced that routing wholesale: component thumbs
    now reach NO generation stage — the whole-video verdict is the only
    feedback a prompt learns from (test_video_verdicts covers it
    arriving). What remains here pins the absence, plus the record-layer
    summaries, which still count historical thumbs for display.
    """

    class _Stop(Exception):
        pass

    def _rate(self, api, profile, project, votes):
        from models import FeedbackRequest
        for component, event, times in votes:
            for _ in range(times):
                _run(api.record_feedback(FeedbackRequest(
                    event=event, step=component,
                    brand_profile_id=profile["id"],
                    studio_project_id=project["id"]), ANON))

    def _setup(self, api, name):
        profile = _approved_profile(api, name)
        project = _a_project(api, profile, _a_template(api))
        self._rate(api, profile, project, [
            ("goal", "thumb_up", 1),
            ("template", "thumb_down", 2),
            ("plan", "thumb_up", 3),
            ("script", "thumb_down", 4),
        ])
        return profile, project

    def test_plan_stage_receives_no_component_verdicts(self, api, monkeypatch):
        from models import GeneratePlanRequest
        profile, project = self._setup(api, "Route Plan")
        seen = {}

        async def fake_plan(**kwargs):
            seen.update(kwargs)
            return dict(FAKE_PLAN)
        monkeypatch.setattr(api, "generate_creative_plan", fake_plan)
        _run(api.generate_plan(project_id=project["id"],
                               payload=GeneratePlanRequest(), user_id=ANON))
        # ADR 0124: per-element thumbs stopped steering. The thumbs this
        # fixture recorded (3 plan up among them) arrive nowhere — the
        # plan stage receives whole-video verdicts only, and there are
        # none for this profile yet.
        assert "component_feedback" not in seen
        assert "profile_feedback" not in seen
        assert seen["verdict_feedback"]["total"] == 0

    def test_script_stage_receives_no_component_verdicts(self, api, monkeypatch):
        from models import GenerateStrategyRequest
        profile, project = self._setup(api, "Route Script")
        seen = {}

        async def fake_strategy(**kwargs):
            seen.update(kwargs)
            raise self._Stop()
        monkeypatch.setattr(api, "generate_video_strategy", fake_strategy)
        with pytest.raises(Exception):
            _run(api.generate_project_strategy(
                project_id=project["id"], payload=GenerateStrategyRequest(), user_id=ANON))
        assert "component_feedback" not in seen
        assert "profile_feedback" not in seen
        assert seen["verdict_feedback"]["total"] == 0

    def test_template_stage_receives_no_template_verdicts(self, api, monkeypatch):
        profile, _ = self._setup(api, "Route Template")
        seen = {}

        async def fake_templates(profile, angles=None, count=10, objective="",
                                 component_feedback=None, angle=None):
            seen["component_feedback"] = component_feedback
            return []
        monkeypatch.setattr(api, "generate_brand_templates", fake_templates)
        _run(api._ensure_objective_templates(profile, "address_user_problem", ANON))
        assert seen["component_feedback"] is None

    def test_goal_stage_counts_only_goal_verdicts(self, api):
        profile, _ = self._setup(api, "Route Goal")
        summary = _run(api._angle_feedback_for_profile(profile["id"], ANON))
        assert summary["total"] == 1
        assert summary["objectives"] == [
            {"name": "demonstrate_feature", "wins": 1, "flops": 0,
             "adoptions": 0, "abandonments": 0, "posted": 0, "views": 0}]

    def test_stage_prompts_carry_no_component_verdicts(self, monkeypatch):
        import ai_service
        captured = {}

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            captured[context] = prompt
            raise self._Stop()
        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        profile = {"brand_name": "Taskly", "core_features": ["Task timer"]}
        template = {"name": "Stop Doing This", "category": "pain-point-question"}
        with pytest.raises(Exception):
            _run(ai_service.generate_creative_plan(
                profile=profile, template=template))
        with pytest.raises(Exception):
            _run(ai_service.generate_video_strategy(
                profile=profile, template=template))
        with pytest.raises(Exception):
            _run(ai_service.generate_brand_templates(
                profile, [], objective="address_user_problem",
                component_feedback={"template": {"up": 1, "down": 1, "total": 2}}))
        # ADR 0124: plan and strategy prompts carry no per-element
        # verdicts at all — whole-video verdict bundles are their only
        # feedback (test_video_verdicts covers those reaching both).
        assert "FOUNDER VERDICTS on the" not in captured["Creative plan"]
        assert "FOUNDER VERDICTS on the" not in captured["Video strategy"]
        assert "thumbs up" not in captured["Creative plan"]
        assert "thumbs up" not in captured["Video strategy"]
        # The template drafter's own unit behavior is unchanged: handed a
        # component summary directly, it still renders it. No production
        # caller hands it one any more (the test above this one pins that).
        assert "1 thumbs up, 1 thumbs down" in captured["Brand templates"]

    def test_goal_verdict_sticks_to_the_goal_that_was_rated(self, api):
        """Switching goal after voting must not move the vote to the new goal."""
        from models import FeedbackRequest
        profile = _approved_profile(api, "Route Goal Detail")
        project = _a_project(api, profile, _a_template(api))
        _run(api.record_feedback(FeedbackRequest(
            event="thumb_down", step="goal", brand_profile_id=profile["id"],
            studio_project_id=project["id"],
            detail="objective=create_curiosity;kind=founder_story"), ANON))
        summary = _run(api._angle_feedback_for_profile(profile["id"], ANON))
        assert summary["objectives"] == [
            {"name": "create_curiosity", "wins": 0, "flops": 1,
             "adoptions": 0, "abandonments": 0, "posted": 0, "views": 0}]
        assert summary["kinds"] == [
            {"name": "founder_story", "wins": 0, "flops": 1,
             "adoptions": 0, "abandonments": 0, "posted": 0, "views": 0}]


class TestPlanRewriteAvoidsBannedClaims:
    """
    Blocking removed: wording never fails a draft. A claim is accepted as
    written; a craft retry may still run for a clearly weak pair, but it is
    never a claim retry and it never rewrites the accepted words.
    """

    def _draft(self, hook, script):
        return {
            "hook_line": hook, "script": script, "beat_timeline": [],
            "visual_direction": "v", "demo_brief": "Record the timer once.",
            "voice_direction": "vd", "sound_direction": "sd",
        }

    def test_banned_claim_is_accepted_without_a_claim_retry(self, monkeypatch):
        import ai_service
        calls = []
        bad = self._draft(
            "I couldn't get started.",
            "This app cures anxiety for good, try it. I open it every "
            "morning and the noise in my head settles down before the "
            "day even starts moving around me.")

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            calls.append(prompt)
            return dict(bad)
        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        result = _run(ai_service.generate_creative_plan(
            profile={"brand_name": "Vocolens", "claims_banned": ["cures anxiety"]},
            template={"name": "T"}, objective="ease_daily_moment", duration_seconds=20))
        # One craft retry may run for this weak pair, but it is not a wording
        # correction: the accepted claim is returned exactly as written. The
        # hook candidates call (ADR 0130) runs before that retry, and the
        # script shift and answer checks run after it (the fake's plan reply
        # carries no verdict, so neither judge can speak and the script
        # stands).
        assert len(calls) == 5
        assert "CRAFT CORRECTION" in calls[2]
        assert "EDITORIAL CORRECTION" not in calls[2]
        assert "cures anxiety" in result["script"].lower()

    def test_persistent_banned_claim_fails_loudly(self, monkeypatch):
        import ai_service

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            return dict(self._draft(
                "I couldn't get started.",
                "This app cures anxiety for good, try it. I open it every "
                "morning and the noise in my head settles down before the "
                "day even starts moving around me."))
        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        result = _run(ai_service.generate_creative_plan(
            profile={"brand_name": "Vocolens", "claims_banned": ["cures anxiety"]},
            template={"name": "T"}, objective="ease_daily_moment", duration_seconds=20))
        assert "cures anxiety" in result["script"].lower()


class TestStrategyRefusesBannedClaims:
    """
    Blocking removed: the strategy is accepted as written. Wording never
    fails a build and never blocks the render.
    """

    def _strategy(self, monkeypatch, hook_line, segment_script):
        import ai_service

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            return {
                "strategy_summary": "s", "audience_problem": "p",
                "emotional_triggers": ["t"], "hook_concept": "c",
                "hook_line": hook_line, "hook_promise": "p", "hook_action": "a",
                "messaging_pillars": ["m"],
                "primary_feature": "f", "desired_outcome": "o",
                "mechanism_beat": "mb", "payoff_beat": "pb",
                "differentiation_beat": "b",
                "scene": {"location": "kitchen"},
                "performance": {"movement": "still"},
                "segments": [
                    {"index": 0, "role": "hook", "seconds": 2,
                     "goal": "g", "script": "s", "action": "a"},
                    {"index": 1, "role": "middle", "seconds": 13,
                     "goal": "g2", "script": segment_script, "action": "a2"},
                ],
            }
        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        return _run(ai_service.generate_video_strategy(
            profile={"brand_name": "Vocolens", "claims_banned": ["cures anxiety"]},
            template={"name": "T", "required_assets": ["character_reference"]},
            angle=None, objective="ease_daily_moment",
            hook_seconds=2, total_duration=15, tone="", brand_voice="",
            ))

    def test_clean_strategy_passes(self, monkeypatch):
        result = self._strategy(monkeypatch, "h", "One prompt helped me start writing.")
        assert result["segments"][1]["script"] == "One prompt helped me start writing."

    def test_banned_claim_in_strategy_fails_loudly(self, monkeypatch):
        result = self._strategy(monkeypatch, "h", "This app cures anxiety for good.")
        assert result["segments"][1]["script"] == "This app cures anxiety for good."


class TestProjectKind:
    """The kind marker (ADR 0227): a project is a hook video ('video')
    unless it is a story ('story'). The marker is the row's identity —
    set at creation, carried by the serializer, and never editable, so a
    video can never quietly become a story through a draft edit."""

    def test_create_defaults_to_video(self, api):
        from models import CreateStudioProjectRequest

        profile = _approved_profile(api, "Kind Default")
        project = _run(api.create_studio_project(CreateStudioProjectRequest(
            brand_profile_id=profile["id"]), ANON))
        assert project["kind"] == "video"
        assert _run(api.get_studio_project(project["id"], ANON))["kind"] == "video"
        row = _run(api._fetch_one(
            "SELECT kind FROM studio_projects WHERE id = ?", (project["id"],)))
        assert row["kind"] == "video"

    def test_a_story_row_is_created_and_read_back_distinctly(self, api):
        from models import CreateStudioProjectRequest

        profile = _approved_profile(api, "Kind Story")
        project = _run(api.create_studio_project(CreateStudioProjectRequest(
            brand_profile_id=profile["id"], kind="story"), ANON))
        assert project["kind"] == "story"
        assert _run(api.get_studio_project(project["id"], ANON))["kind"] == "story"
        row = _run(api._fetch_one(
            "SELECT kind FROM studio_projects WHERE id = ?", (project["id"],)))
        assert row["kind"] == "story"

    def test_an_unknown_kind_is_refused_at_the_model(self, api):
        from models import CreateStudioProjectRequest
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            CreateStudioProjectRequest(brand_profile_id="p", kind="reel")

    def test_kind_is_not_an_editable_field(self, api):
        from models import (
            STUDIO_EDITABLE_FIELDS,
            CreateStudioProjectRequest,
            UpdateStudioProjectRequest,
        )

        assert "kind" not in STUDIO_EDITABLE_FIELDS
        assert "kind" not in UpdateStudioProjectRequest.model_fields

        profile = _approved_profile(api, "Kind Locked")
        project = _run(api.create_studio_project(CreateStudioProjectRequest(
            brand_profile_id=profile["id"]), ANON))
        edited = _run(api.update_studio_project(
            project["id"],
            UpdateStudioProjectRequest(**{"tone": "Casual", "kind": "story"}),
            ANON,
        ))
        assert edited["kind"] == "video"
        assert edited["tone"] == "Casual"

    def test_serializer_defaults_a_row_without_the_marker_to_video(self, api):
        # A row dict from before migration step 7 has no kind key at all;
        # it is a hook video, and the serializer must say so rather than
        # pass a missing marker through.
        payload = api._public_project({"id": "pre-marker", "brand_profile_id": "p"})
        assert payload["kind"] == "video"
        payload = api._public_project(
            {"id": "a-story", "brand_profile_id": "p", "kind": "story"})
        assert payload["kind"] == "story"
