"""The wardrobe wearer pick (Kasra's order, Dec 8 2026).

Kasra's live finding: the clothing options never look at the
character. The standing lists follow the app's group, and the
fresh sets are generated and judged against the app's AUDIENCE —
so for a women-leaning audience the outfits lean women's, and
picking a male presenter changed nothing: a women's outfit pick
was carried into the filming instructions exactly as written.

His settled design: a Woman / Man toggle inside the wardrobe
section itself, above the clothing options, on both pages that
carry a wardrobe pick (HookSnap's Place and wardrobe, Create's
direction section), and the SAME pick shown and changeable at
the presenter-photo step, because the photo is picked late, at
render time. The pick is clothing-only: it steers which clothing
is offered and nothing else — Voice, the place and every other
pick stand, and no video-facing text names a gender (the
character policy's neutrality is untouched; the wearer words
live only in the wardrobe offering seats: the lists, the
refresh prompt, the relevance judge).

Unset is today's behaviour, byte-identical: a project that
never touches the toggle is offered exactly the lists and the
refresh grounding it is offered now. Setting the pick serves
that wearer's standing set and grounds the refresh in the
wearer as well as the audience. Changing the pick re-deals:
the project's current wardrobe pick is cleared in the same
save, so an outfit chosen under the other setting can never
reach filming.
"""
import asyncio
import importlib
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi import HTTPException

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

ANON = "anonymous"
HOOK = "I'm trying to clear my head before bed but my thoughts race."
OUTFIT = "Soft sage crewneck sweater"
PLACE = "Garden bench"


@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-wearer-")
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


def _profile(api, name):
    from models import ApproveAppProfileRequest, BrandProfileCreateRequest
    profile = _run(api.create_brand(payload=BrandProfileCreateRequest(
        brand_name=name, app_category="Wellness",
        brand_description="Speak your journal entry instead of writing it.",
        target_audience="people too tired to write at night",
        core_features=["Voice entries", "Emotion check-ins"],
        usage_moments=["Winding down after work"],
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


def _hook_cta(api, name):
    from models import CreateHookCtaProjectRequest
    profile = _profile(api, name)
    project = _run(api.create_hook_cta_project(payload=CreateHookCtaProjectRequest(
        brand_profile_id=profile["id"],
    ), user_id=ANON))
    return project, profile


def _wizard_project(api, name):
    from models import CreateStudioProjectRequest
    profile = _profile(api, name)
    project = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
        brand_profile_id=profile["id"]), user_id=ANON))
    return project, profile


def _patch(api, project_id, **fields):
    from models import UpdateStudioProjectRequest
    return _run(api.update_studio_project(
        project_id, UpdateStudioProjectRequest(**fields), ANON))


def _row(api, project_id):
    return _run(api._fetch_one(
        "SELECT * FROM studio_projects WHERE id = ?", (project_id,)))


def _pair(api, project_id):
    import scene_consistency
    row = _row(api, project_id)
    return scene_consistency.uncross_direction_pair(
        row.get("location"), row.get("visual_direction"))


# ------------------------------------------------------------ migration + read


class TestWearerMigrationAndRead:
    def test_step_23_column_stands(self, api):
        conn = sqlite3.connect(str(api.DB_PATH))
        try:
            cols = {row[1] for row in conn.execute(
                "PRAGMA table_info(studio_projects)")}
        finally:
            conn.close()
        assert "wardrobe_wearer" in cols

    def test_a_fresh_project_reads_unset(self, api):
        project, _ = _hook_cta(api, "Wearer Fresh")
        out = _run(api.get_studio_project(project["id"], ANON))
        assert out["wardrobe_wearer"] == ""

    def test_a_stored_value_outside_the_set_heals_to_unset(self, api):
        project, _ = _hook_cta(api, "Wearer Heals")
        _run(api._execute(
            "UPDATE studio_projects SET wardrobe_wearer = 'alien' WHERE id = ?",
            (project["id"],)))
        out = _run(api.get_studio_project(project["id"], ANON))
        assert out["wardrobe_wearer"] == ""


# ------------------------------------------------------------ patch validation


class TestWearerPatchValidation:
    def test_woman_and_man_save(self, api):
        project, _ = _hook_cta(api, "Wearer Saves")
        out = _patch(api, project["id"], wardrobe_wearer="woman")
        assert out["wardrobe_wearer"] == "woman"
        out = _patch(api, project["id"], wardrobe_wearer="man")
        assert out["wardrobe_wearer"] == "man"

    def test_an_empty_value_clears_the_pick(self, api):
        project, _ = _hook_cta(api, "Wearer Clears")
        _patch(api, project["id"], wardrobe_wearer="woman")
        out = _patch(api, project["id"], wardrobe_wearer="")
        assert out["wardrobe_wearer"] == ""

    def test_a_value_no_control_offers_is_refused(self, api):
        project, _ = _hook_cta(api, "Wearer Refuses")
        with pytest.raises(HTTPException) as exc:
            _patch(api, project["id"], wardrobe_wearer="alien")
        assert exc.value.status_code == 400


# ------------------------------------------------------------ the standing lists


WELLNESS_PROFILE = {
    "app_category": "Wellness",
    "brand_description": "A meditation and journal app for winding down.",
}
DEFAULT_PROFILE = {
    "app_category": "Tools",
    "brand_description": "A plain utility for lists.",
}
# Today's lists, pinned verbatim: the unset path must serve
# exactly these, forever (the byte-identical rule).
WELLNESS_UNSET = [
    "Loose oatmeal linen shirt",
    "Soft sage crewneck sweater",
    "Plain charcoal t-shirt",
    "Comfortable cream knit top",
]
DEFAULT_UNSET = [
    "Plain navy t-shirt",
    "Simple white casual shirt",
    "Casual grey crewneck",
    "Neat black polo",
]


class TestStandingLists:
    def test_the_unset_offer_is_todays_lists_verbatim(self):
        import template_library as tl
        assert tl.direction_options_for_profile(WELLNESS_PROFILE)["wardrobe"] == WELLNESS_UNSET
        assert tl.direction_options_for_profile(DEFAULT_PROFILE)["wardrobe"] == DEFAULT_UNSET
        # Naming the unset state outright changes nothing either.
        assert tl.direction_options_for_profile(
            WELLNESS_PROFILE, wearer="")["wardrobe"] == WELLNESS_UNSET

    def test_every_group_carries_both_wearer_sets_of_four(self):
        import template_library as tl
        for wearer in ("woman", "man"):
            for group in tl.DIRECTION_OPTIONS:
                options = tl.DIRECTION_WARDROBE_BY_WEARER[wearer][group]
                assert len(options) == 4, (wearer, group)
                assert all(str(o).strip() for o in options)

    def test_a_set_pick_serves_only_that_wearers_set(self):
        import template_library as tl
        woman = tl.direction_options_for_profile(WELLNESS_PROFILE, wearer="woman")
        man = tl.direction_options_for_profile(WELLNESS_PROFILE, wearer="man")
        assert woman["wardrobe"] == tl.DIRECTION_WARDROBE_BY_WEARER["woman"]["wellness"]
        assert man["wardrobe"] == tl.DIRECTION_WARDROBE_BY_WEARER["man"]["wellness"]
        # Neither wearer's set is the unset list, nor each other's.
        assert woman["wardrobe"] != WELLNESS_UNSET
        assert man["wardrobe"] != WELLNESS_UNSET
        assert woman["wardrobe"] != man["wardrobe"]
        # The pick steers wardrobe alone: every other list is today's.
        unset = tl.direction_options_for_profile(WELLNESS_PROFILE)
        for field in ("location", "lighting", "voice", "tone"):
            assert woman[field] == unset[field]
            assert man[field] == unset[field]

    def test_a_bogus_wearer_reads_as_unset(self):
        import template_library as tl
        assert tl.direction_options_for_profile(
            WELLNESS_PROFILE, wearer="alien")["wardrobe"] == WELLNESS_UNSET


# ------------------------------------------------------------ the options endpoint


class TestDirectionOptionsEndpoint:
    def test_the_endpoint_serves_the_wearer_set_only_when_asked(self, api):
        import template_library as tl
        _, profile = _wizard_project(api, "Wearer Endpoint")
        plain = _run(api.profile_direction_options(
            profile["id"], "", "", "", ANON))
        assert plain["wardrobe"] == WELLNESS_UNSET
        woman = _run(api.profile_direction_options(
            profile["id"], "", "", "", ANON, wearer="woman"))
        assert woman["wardrobe"] == tl.DIRECTION_WARDROBE_BY_WEARER["woman"]["wellness"]
        man = _run(api.profile_direction_options(
            profile["id"], "", "", "", ANON, wearer="man"))
        assert man["wardrobe"] == tl.DIRECTION_WARDROBE_BY_WEARER["man"]["wellness"]
        # The wearer steers the wardrobe list alone on the wire too.
        for field in ("location", "lighting", "voice", "tone"):
            assert woman[field] == plain[field]
            assert man[field] == plain[field]


# ------------------------------------------------------------ the flip re-deals


class TestFlipClearsThePick:
    def _project_with_pick(self, api, name, surface="hook"):
        """A project wearing a picked outfit, saved the way the
        page autosaves it (visual_direction alone — the pair
        crosses into the location column, the standing shape),
        with the outfit also frozen into a stored strategy's
        scene, and two bystander picks standing."""
        if surface == "hook":
            project, profile = _hook_cta(api, name)
        else:
            project, profile = _wizard_project(api, name)
        _patch(api, project["id"], visual_direction=OUTFIT)
        _patch(api, project["id"], voice_mode="silent")
        _patch(api, project["id"], hook_moment="Winding down after work")
        strategy = {
            "hook_concept": "Name the day",
            "scene": {"location": PLACE, "wardrobe": OUTFIT},
        }
        _run(api._execute(
            "UPDATE studio_projects SET strategy = ? WHERE id = ?",
            (json.dumps(strategy), project["id"])))
        location, wardrobe, _ = _pair(api, project["id"])
        assert wardrobe == OUTFIT
        return project, profile

    def test_a_flip_clears_the_pick_and_the_frozen_outfit(self, api):
        project, _ = self._project_with_pick(api, "Flip Clears")
        out = _patch(api, project["id"], wardrobe_wearer="man")
        assert out["wardrobe_wearer"] == "man"
        # The stored pick is gone in the same save: the pair's
        # wardrobe seat stands empty. (Its place seat was the
        # mirror's casualty before the flip — the outfit stood
        # in both columns — and the clearing invents no place:
        # the seat stands empty for the hook call's own place,
        # exactly as the crossed-pair rule leaves it.)
        location, wardrobe, _ = _pair(api, project["id"])
        assert wardrobe == ""
        assert location == ""
        # The strategy's frozen outfit is gone too — a render
        # after the flip cannot wear what the other setting chose.
        # Its place is not the clearing's business and stands.
        row = _row(api, project["id"])
        strategy = row.get("strategy")
        if isinstance(strategy, str):
            strategy = json.loads(strategy)
        assert (strategy.get("scene") or {}).get("wardrobe") in ("", None)
        assert (strategy.get("scene") or {}).get("location") == PLACE
        # Bystanders stand: the voice pick and the Moment pick
        # are exactly where the founder left them.
        assert row.get("voice_mode") == "silent"
        assert row.get("hook_moment") == "Winding down after work"

    def test_a_flip_clears_on_create_too(self, api):
        project, _ = self._project_with_pick(api, "Flip Clears Create", surface="wizard")
        out = _patch(api, project["id"], wardrobe_wearer="woman")
        assert out["wardrobe_wearer"] == "woman"
        _location, wardrobe, _ = _pair(api, project["id"])
        assert wardrobe == ""

    def test_resending_the_standing_wearer_clears_nothing(self, api):
        project, _ = _hook_cta(api, "Flip Stands")
        _patch(api, project["id"], wardrobe_wearer="woman")
        _patch(api, project["id"], visual_direction=OUTFIT)
        # The draft sync resends the standing pick with unrelated
        # edits: no change of setting, no clearing.
        _patch(api, project["id"], wardrobe_wearer="woman")
        _location, wardrobe, _ = _pair(api, project["id"])
        assert wardrobe == OUTFIT

    def test_a_flip_with_no_pick_standing_just_saves(self, api):
        project, _ = _hook_cta(api, "Flip Bare")
        out = _patch(api, project["id"], wardrobe_wearer="man")
        assert out["wardrobe_wearer"] == "man"
        _location, wardrobe, _ = _pair(api, project["id"])
        assert wardrobe == ""

    def test_generation_after_a_flip_wears_no_stale_outfit(self, api, monkeypatch):
        from models import GenerateHookLineRequest
        project, _ = self._project_with_pick(api, "Flip Generation")
        _patch(api, project["id"], wardrobe_wearer="man")

        async def fake_hook_line(project, profile):
            return {
                "hook_line": HOOK,
                "hook_action": "Jerks upright in her chair, both hands flying up as the thought lands.",
                "closing_action": "Leans in, eyebrows up, holding the look straight at the camera.",
                "location": "A quiet bedroom in the evening",
            }

        monkeypatch.setattr(api.ai_service, "generate_hook_line", fake_hook_line)
        _run(api.generate_hook_cta_hook(
            project["id"], GenerateHookLineRequest(), ANON))
        row = _row(api, project["id"])
        strategy = row.get("strategy")
        if isinstance(strategy, str):
            strategy = json.loads(strategy)
        assert (strategy.get("scene") or {}).get("wardrobe") in ("", None)


# ------------------------------------------------------------ the refresh grounding


PROFILE = {
    "brand_name": "Vocolens",
    "app_category": "Wellness",
    "brand_description": "Speak your journal entry instead of writing it.",
    "target_audience": "adults with ADHD who go blank trying to write at night",
    "core_features": ["Voice entries", "Emotion check-ins"],
    "primary_use_cases": ["Winding down after work", "Naming the day before sleep"],
    "usage_moments": ["Trying to sleep while thoughts race"],
    "outcome_statements": [{
        "outcome": "Hearing your own words name the feeling",
        "who_feels_it": "people who go blank at night",
        "from_feature": "Voice entries",
        "how_it_helps": "Talking replaces typing the entry",
    }],
    "must_not_show": [],
}
FRESH = [
    "Soft cream cardigan", "Plain navy sweatshirt",
    "Gentle grey knit top", "Warm rust sweater",
]


def _stub_refresh_chat(monkeypatch):
    import ai_service
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        if kwargs.get("context") == "Direction relevance check":
            return {"verdicts": [{"fits": True, "reason": ""}] * 4}
        return {"options": list(FRESH)}

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    return calls


class TestRefreshWearer:
    def test_a_set_wearer_grounds_the_writer_and_the_judge(self, monkeypatch):
        import ai_service
        calls = _stub_refresh_chat(monkeypatch)
        out = _run(ai_service.refresh_direction_options(
            PROFILE, "wardrobe", [], None, wearer="woman"))
        assert out == FRESH
        writer = [c for c in calls if c.get("context") == "Direction options"]
        judge = [c for c in calls if c.get("context") == "Direction relevance check"]
        assert writer and "THE WEARER" in writer[0]["prompt"]
        assert "woman" in writer[0]["prompt"]
        assert judge and "woman" in judge[0]["prompt"]

    def test_an_unset_wearer_is_todays_grounding_verbatim(self, monkeypatch):
        import ai_service
        calls = _stub_refresh_chat(monkeypatch)
        out = _run(ai_service.refresh_direction_options(PROFILE, "wardrobe", [], None))
        assert out == FRESH
        writer = [c for c in calls if c.get("context") == "Direction options"]
        judge = [c for c in calls if c.get("context") == "Direction relevance check"]
        assert writer and "THE WEARER" not in writer[0]["prompt"]
        assert judge and "clothing matched to the app's potential users" in judge[0]["prompt"]
        assert "wearer" not in judge[0]["prompt"].lower()

    def test_the_endpoint_carries_the_wearer_into_the_refresh(self, api, monkeypatch):
        import ai_service
        from models import RefreshDirectionOptionsRequest
        _, profile = _wizard_project(api, "Wearer Refresh Wire")
        calls = _stub_refresh_chat(monkeypatch)
        out = _run(api.refresh_profile_direction_options(
            profile["id"],
            RefreshDirectionOptionsRequest(field="wardrobe", wearer="man"),
            ANON))
        assert out["options"] == FRESH
        writer = [c for c in calls if c.get("context") == "Direction options"]
        assert writer and "THE WEARER" in writer[0]["prompt"]
        assert "man" in writer[0]["prompt"]
