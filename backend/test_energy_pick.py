"""The Energy pick (Kasra's order, Dec 9 2026).

Kasra's own idea, from his research into what makes a short
video hold a viewer: how alive the presenter is on screen is a
performance level of its own, and the middle of the range —
alive and animated, delivery varying in pace, grounded and
serious when the topic is serious — is where the level belongs
by default. So Energy stands with the other picks on both
pages (HookSnap's Place and wardrobe row, Create's direction
row), one word like Voice, Moment, Wardrobe, Result, Shape and
Opening, with three stops — Steady, Lively, Bold — and it
RESTS ON LIVELY, the middle stop: a deliberate exception to
the standing left-stop default, recorded where the default is
defined (template_library.DEFAULT_ENERGY). An old project that
never touches the pick resolves to Lively everywhere — on
read, in the plan and strategy prompts, and at render — so its
behaviour is Lively's, exactly as a fresh project's is.

The pick steers the character's whole performance in the
filming instructions: the strategy and plan prompts carry it
beside the behavior block, and the render prompts state it as
the ENERGY section immediately after the performance block.
In a silent build it steers face, hands and body only — the
mouth stays closed, as the standing silent rule holds — and
it blends with the standing performance rules: the level sets
the overall aliveness while the opening move, the hook style
and the Opening pick shape the specific moves.
"""
import asyncio
import importlib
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


@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-energy-")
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
    return _run(api.create_hook_cta_project(payload=CreateHookCtaProjectRequest(
        brand_profile_id=profile["id"],
    ), user_id=ANON))


def _wizard_project(api, name):
    from models import CreateStudioProjectRequest
    profile = _profile(api, name)
    return _run(api.create_studio_project(payload=CreateStudioProjectRequest(
        brand_profile_id=profile["id"]), user_id=ANON))


def _patch(api, project_id, **fields):
    from models import UpdateStudioProjectRequest
    return _run(api.update_studio_project(
        project_id, UpdateStudioProjectRequest(**fields), ANON))


# ------------------------------------------------------------ the vocabulary


class TestEnergyVocabulary:
    def test_the_stops_stand_in_order_with_lively_in_the_middle(self):
        import template_library
        assert template_library.ENERGY_LEVELS == ("steady", "lively", "bold")

    def test_the_default_is_lively_the_deliberate_middle(self):
        import template_library
        assert template_library.DEFAULT_ENERGY == "lively"

    def test_normalize_keeps_the_closed_set_and_drops_the_rest(self):
        import template_library
        assert template_library.normalize_energy("steady") == "steady"
        assert template_library.normalize_energy(" Lively ") == "lively"
        assert template_library.normalize_energy("bold") == "bold"
        assert template_library.normalize_energy("frantic") == ""
        assert template_library.normalize_energy("") == ""
        assert template_library.normalize_energy(None) == ""

    def test_resolve_reads_unset_and_stale_as_lively(self):
        import template_library
        assert template_library.resolve_energy("") == "lively"
        assert template_library.resolve_energy(None) == "lively"
        assert template_library.resolve_energy("frantic") == "lively"
        assert template_library.resolve_energy("steady") == "steady"
        assert template_library.resolve_energy("bold") == "bold"


# ------------------------------------------------------------ migration + read


class TestEnergyMigrationAndRead:
    def test_step_24_column_stands(self, api):
        conn = sqlite3.connect(str(api.DB_PATH))
        try:
            cols = {row[1] for row in conn.execute(
                "PRAGMA table_info(studio_projects)")}
        finally:
            conn.close()
        assert "energy" in cols

    def test_the_steps_list_records_step_24(self):
        import schema
        names = {step[0]: step[1] for step in schema.MIGRATION_STEPS}
        assert names[24] == "project energy"

    def test_a_fresh_project_reads_lively_on_both_pages(self, api):
        hook_project = _hook_cta(api, "Energy Fresh Hook")
        out = _run(api.get_studio_project(hook_project["id"], ANON))
        assert out["energy"] == "lively"
        wizard_project = _wizard_project(api, "Energy Fresh Wizard")
        out = _run(api.get_studio_project(wizard_project["id"], ANON))
        assert out["energy"] == "lively"

    def test_a_stored_value_outside_the_set_heals_to_lively(self, api):
        project = _hook_cta(api, "Energy Heals")
        _run(api._execute(
            "UPDATE studio_projects SET energy = 'frantic' WHERE id = ?",
            (project["id"],)))
        out = _run(api.get_studio_project(project["id"], ANON))
        assert out["energy"] == "lively"


# ------------------------------------------------------------ patch validation


class TestEnergyPatchValidation:
    def test_the_three_stops_save(self, api):
        project = _hook_cta(api, "Energy Saves")
        for level in ("steady", "lively", "bold"):
            out = _patch(api, project["id"], energy=level)
            assert out["energy"] == level

    def test_an_empty_value_clears_back_to_the_default(self, api):
        project = _hook_cta(api, "Energy Clears")
        _patch(api, project["id"], energy="bold")
        out = _patch(api, project["id"], energy="")
        # Cleared is unset, and unset reads as the default.
        assert out["energy"] == "lively"
        row = _run(api._fetch_one(
            "SELECT energy FROM studio_projects WHERE id = ?",
            (project["id"],)))
        assert row["energy"] is None

    def test_a_value_no_control_offers_is_refused(self, api):
        project = _hook_cta(api, "Energy Refuses")
        with pytest.raises(HTTPException) as exc:
            _patch(api, project["id"], energy="frantic")
        assert exc.value.status_code == 400
        assert exc.value.detail == "Energy is steady, lively, or bold."


# ------------------------------------------------------------ the writing prompts


class TestEnergyWritingPrompts:
    def test_the_block_names_the_level_and_its_definition(self):
        import ai_service
        steady = ai_service._energy_rules_block("steady")
        lively = ai_service._energy_rules_block("lively")
        bold = ai_service._energy_rules_block("bold")
        assert "STEADY" in steady and "natural and grounded" in steady
        assert "LIVELY" in lively and "alive and animated" in lively
        assert "never constant full hype" in lively
        assert "BOLD" in bold and "full force" in bold
        for block in (steady, lively, bold):
            assert "face, hands and body only" in block

    def test_an_unset_level_writes_the_lively_block(self):
        import ai_service
        assert ai_service._energy_rules_block("") == (
            ai_service._energy_rules_block("lively"))
        assert ai_service._energy_rules_block("frantic") == (
            ai_service._energy_rules_block("lively"))

    def test_the_strategy_prompt_carries_the_pick(self, monkeypatch):
        import ai_service
        captured = {}

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            captured["prompt"] = prompt
            return {
                "strategy_summary": "s", "audience_problem": "p",
                "emotional_triggers": ["t"], "hook_concept": "c",
                "hook_line": "h", "hook_promise": "p", "hook_action": "a",
                "messaging_pillars": ["m"], "primary_feature": "f",
                "desired_outcome": "o", "mechanism_beat": "mb",
                "payoff_beat": "pb", "differentiation_beat": "b",
                "scene": {"location": "kitchen"},
                "performance": {"movement": "still"},
                "segments": [
                    {"index": 0, "role": "hook", "seconds": 3,
                     "goal": "g", "script": "s", "action": "a"},
                    {"index": 1, "role": "middle", "seconds": 17,
                     "goal": "g", "script": "s", "action": "a"},
                ],
            }

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        _run(ai_service.generate_video_strategy(
            profile={"brand_name": "Test"},
            template={"name": "T", "hook_seconds": 3},
            hook_seconds=3, energy="bold",
        ))
        assert "ENERGY" in captured["prompt"]
        assert "BOLD" in captured["prompt"]
        assert "full force" in captured["prompt"]


# ------------------------------------------------------------ the render prompts


STRATEGY = {
    "hook_line": "I keep losing the words before they land.",
    "hook_concept": "caught mid-reach for the words",
    "hook_action": "one hand rising, fingers spread, mid-word",
    "hook_dialogue": "I keep losing the words before they land.",
    "hook_promise": "the words, held",
    "scene": {
        "location": "a kitchen table at dawn",
        "lighting": "soft morning light",
        "wardrobe": "a plain rust-coloured overshirt",
        "props": "a mug",
    },
    "performance": {
        "movement": "small, quick movements; hands busy throughout",
        "voice_delivery": "warm and a little out of breath",
    },
    "segments": [
        {"role": "hook", "goal": "stop the scroll",
         "script": "I keep losing the words before they land.",
         "action": "one hand rising, mid-word"},
        {"role": "middle", "goal": "develop it",
         "script": "Out loud they stop slipping away from me.",
         "action": "the shoulders drop"},
    ],
}


class TestEnergyRenderPrompts:
    def test_each_level_stands_in_the_segment_prompt(self):
        import generation_planning as gp
        for level, fragment in (
                ("steady", "ENERGY — STEADY"),
                ("lively", "ENERGY — LIVELY"),
                ("bold", "ENERGY — BOLD")):
            prompt = gp.build_segment_prompt(
                strategy=dict(STRATEGY), profile={}, template={},
                duration=10, plan={"hook_seconds": 3},
                prompt_budget=6800, energy=level)
            assert fragment in prompt

    def test_the_default_level_is_lively(self):
        import generation_planning as gp
        prompt = gp.build_segment_prompt(
            strategy=dict(STRATEGY), profile={}, template={},
            duration=10, plan={"hook_seconds": 3}, prompt_budget=6800)
        assert "ENERGY — LIVELY" in prompt

    def test_the_full_form_states_the_blend_and_the_silent_steering(self):
        import generation_planning as gp
        prompt = gp.build_segment_prompt(
            strategy=dict(STRATEGY), profile={}, template={},
            duration=10, plan={"hook_seconds": 3},
            prompt_budget=6800, energy="lively")
        assert "opening move, hook style and Opening pick" in prompt
        assert "face, hands and body only" in prompt

    def test_a_silent_build_keeps_the_closed_mouth_beside_the_level(self):
        import generation_planning as gp
        prompt = gp.build_segment_prompt(
            strategy=dict(STRATEGY), profile={}, template={},
            duration=10, plan={"hook_seconds": 3},
            prompt_budget=4090, energy="bold", silent=True)
        assert "ENERGY — BOLD" in prompt
        assert "mouth stays closed" in prompt
        assert "no lip movement" in prompt.lower()
        assert len(prompt) <= 4090

    def test_every_level_fits_the_catalog_ceiling(self):
        import generation_planning as gp
        for level in ("steady", "lively", "bold"):
            for silent in (False, True):
                prompt = gp.build_segment_prompt(
                    strategy=dict(STRATEGY), profile={}, template={},
                    duration=10, plan={"hook_seconds": 3},
                    prompt_budget=4090, energy=level, silent=silent)
                assert len(prompt) <= 4090

    def test_the_single_pass_prompt_carries_the_level_too(self):
        import generation_planning as gp
        plan = {
            "hook_line": "I keep losing the words before they land.",
            "script": "Out loud they stop slipping away from me.",
            "beat_timeline": [
                {"start": 0, "end": 3, "label": "hook",
                 "text": "I keep losing the words before they land."},
                {"start": 3, "end": 10, "label": "middle",
                 "text": "Out loud they stop slipping away from me."},
            ],
        }
        for level, fragment in (
                ("steady", "ENERGY — STEADY"),
                ("lively", "ENERGY — LIVELY"),
                ("bold", "ENERGY — BOLD")):
            prompt = gp.build_single_pass_prompt(
                plan=plan, profile={}, template={}, duration=10,
                energy=level)
            assert fragment in prompt
            assert len(prompt) <= 4090

    def test_the_floor_prices_the_swap_from_lively(self):
        import generation_planning as gp
        assert gp._energy_floor_extra("lively", condensed=False) == 0
        assert gp._energy_floor_extra("lively", condensed=True) == 0
        assert gp._energy_floor_extra("steady", condensed=False) == (
            len(gp._ENERGY_PERFORMANCE["steady"])
            - len(gp._ENERGY_PERFORMANCE["lively"]))
        assert gp._energy_floor_extra("bold", condensed=True) == (
            len(gp._CONDENSED_ENERGY_PERFORMANCE["bold"])
            - len(gp._CONDENSED_ENERGY_PERFORMANCE["lively"]))
        base = gp._prompt_floors({}, condensed=False)
        assert gp._prompt_floors({}, condensed=False, energy="bold") == (
            base + gp._energy_floor_extra("bold", condensed=False))
