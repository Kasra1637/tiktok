"""The model's craft judgment of a project's words is stored, not re-judged per open.

The single-project read (the one the wizard and the Hook + CTA page
both load) used to await a live model evaluation on EVERY open,
replacing the deterministic mirror with the model's report for words
that usually had not changed since they were generated — and the
generation that produced those words had already paid for the same
judgment and thrown it away. Now the judgment is stored on the
project row under a stamp of the exact inputs it judged (migration
step 13): generation stores it, the read serves it while the words
stand, and a mismatch — a hand edit, a legacy row — is judged once
and stored, never once per open. A failed evaluation stores nothing,
so the deterministic mirror stays the fallback and a later read may
retry, exactly as before.
"""
import asyncio
import importlib
import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

ANON = "anonymous"

HOOK = "Friday morning in the bakery queue, the words won't come."
SCRIPT = (
    "I move the two sliders for how pleasant and calm I feel, warm paper "
    "bag in my hand. What sets it off is still unclear."
)
NEW_HOOK = "Sunday night at the kitchen table, the week won't settle."

# One score per category, inside every reachable cap (ADR 0300).
# The two sets total differently so a test can tell at a glance which
# evaluation a response is carrying.
SCORES_A = {
    "hook_stopping_power": 14,
    "audience_truth": 11,
    "clarity": 9,
    "concreteness": 8,
    "story_arc": 12,
    "spoken_naturalness": 9,
    "demo_handoff": 4,
    "trust_compliance": 10,
}
SCORES_B = {
    "hook_stopping_power": 10,
    "audience_truth": 11,
    "clarity": 10,
    "concreteness": 8,
    "story_arc": 12,
    "spoken_naturalness": 9,
    "demo_handoff": 4,
    "trust_compliance": 10,
}
TOTAL_A = sum(SCORES_A.values())
TOTAL_B = sum(SCORES_B.values())
assert TOTAL_A != TOTAL_B


@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-quality-project-")
    os.environ["TURSO_DATABASE_URL"] = ""
    os.environ["OPENROUTER_API_KEY"] = "test-key-not-real"
    os.environ["CLERK_JWKS_URL"] = ""
    sys.modules.pop("server", None)
    server = importlib.import_module("server")
    server.DB_PATH = Path(tmpdir) / "test.db"
    asyncio.run(server.init_db())
    yield server
    sys.modules.pop("server", None)


def _run(coro):
    return asyncio.run(coro)


def _evaluation(scores):
    return {
        "dimensions": {
            key: {
                "score": score,
                "evidence": [f"Finding for {key} on this clip."],
                "next_step": f"Lift for {key}.",
            }
            for key, score in scores.items()
        }
    }


def _install_chat(monkeypatch, api, *, scores=None, error=None):
    """Fake the model transport; returns the list of calls it saw."""
    calls = []

    async def fake_chat_json(system_message, prompt, context, **kwargs):
        calls.append({"prompt": prompt, "context": context})
        if error is not None:
            raise error
        return _evaluation(SCORES_A if scores is None else scores)

    monkeypatch.setattr(api.ai_service, "_chat_json", fake_chat_json)
    return calls


def _project(api, with_words=True):
    from models import (
        ApproveAppProfileRequest, BrandProfileCreateRequest,
        CreateStudioProjectRequest, UpdateStudioProjectRequest,
    )
    profile = _run(api.create_brand(payload=BrandProfileCreateRequest(
        brand_name="Voice Journal", app_category="Wellness",
        brand_description="Speak your journal entry instead of writing it.",
        core_features=["Voice entries"],
        usage_moments=["Winding down after work"],
        outcome_statements=[{
            "outcome": "Clearing the day's thoughts out loud",
            "who_feels_it": "people too tired to write",
            "from_feature": "Voice entries",
            "how_it_helps": "Talking replaces writing the entry",
        }],
    ), user_id=ANON))
    _run(api.approve_app_profile(
        profile_id=profile["id"], payload=ApproveAppProfileRequest(), user_id=ANON))
    project = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
        brand_profile_id=profile["id"]), user_id=ANON))
    if with_words:
        _run(api.update_studio_project(project["id"], UpdateStudioProjectRequest(
            hook_line=HOOK, script=SCRIPT), ANON))
    return project


def _stored(api, project_id):
    return _run(api._fetch_one(
        "SELECT quality_report_model, quality_report_stamp"
        " FROM studio_projects WHERE id = ?", (project_id,)))


class TestStoredReportOnRead:
    def test_a_stored_report_is_served_verbatim_with_no_model_call(self, api, monkeypatch):
        project = _project(api)
        calls = _install_chat(monkeypatch, api, scores=SCORES_A)
        first = _run(api.get_studio_project(project["id"], ANON))
        assert first["quality_report"]["total"] == TOTAL_A
        assert len(calls) == 1
        # The storage columns are the row's business, never the payload's.
        assert "quality_report_model" not in first
        assert "quality_report_stamp" not in first

        stored = _stored(api, project["id"])
        assert stored["quality_report_stamp"]
        assert json.loads(stored["quality_report_model"]) == first["quality_report"]

        # A second open, with a model that would now judge differently,
        # is served the stored judgment and never calls the model.
        calls_b = _install_chat(monkeypatch, api, scores=SCORES_B)
        second = _run(api.get_studio_project(project["id"], ANON))
        assert calls_b == []
        assert second["quality_report"] == first["quality_report"]
        assert second["quality_report"] == json.loads(stored["quality_report_model"])

    def test_a_first_read_judges_once_stores_and_never_again(self, api, monkeypatch):
        project = _project(api)
        assert _stored(api, project["id"])["quality_report_model"] is None

        calls = _install_chat(monkeypatch, api, scores=SCORES_A)
        first = _run(api.get_studio_project(project["id"], ANON))
        assert first["quality_report"]["total"] == TOTAL_A
        assert len(calls) == 1
        stored = _stored(api, project["id"])
        assert json.loads(stored["quality_report_model"])["total"] == TOTAL_A
        assert stored["quality_report_stamp"]

        _run(api.get_studio_project(project["id"], ANON))
        _run(api.get_studio_project(project["id"], ANON))
        assert len(calls) == 1

    def test_changed_words_are_rejudged_once_and_the_stale_report_never_served(
        self, api, monkeypatch
    ):
        from models import UpdateStudioProjectRequest
        project = _project(api)
        _install_chat(monkeypatch, api, scores=SCORES_A)
        _run(api.get_studio_project(project["id"], ANON))
        stamp_before = _stored(api, project["id"])["quality_report_stamp"]

        _run(api.update_studio_project(
            project["id"], UpdateStudioProjectRequest(hook_line=NEW_HOOK), ANON))

        calls_b = _install_chat(monkeypatch, api, scores=SCORES_B)
        reopened = _run(api.get_studio_project(project["id"], ANON))
        assert len(calls_b) == 1
        # The new words carry the new judgment, not the stored one.
        assert reopened["quality_report"]["total"] == TOTAL_B
        stored = _stored(api, project["id"])
        assert stored["quality_report_stamp"] != stamp_before
        assert json.loads(stored["quality_report_model"])["total"] == TOTAL_B

        _run(api.get_studio_project(project["id"], ANON))
        assert len(calls_b) == 1

    def test_a_hook_swap_rejudges_once_and_never_serves_the_stale_report(
        self, api, monkeypatch
    ):
        # The HookSnap runner-up swap (Kasra's Nov 29 2026 order)
        # rides the ordinary hook_line PATCH: it makes no model
        # call of its own and leaves the stored report standing,
        # exactly as a hand edit does — so the next read's stamp
        # mismatch re-judges the swapped line once and stores that.
        from models import UpdateStudioProjectRequest
        project = _project(api)
        alternate = "I'm trying to stop replaying today before it steals tonight too."
        _run(api._execute(
            "UPDATE studio_projects SET hook_alternates = ? WHERE id = ?",
            (json.dumps([alternate]), project["id"])))
        _install_chat(monkeypatch, api, scores=SCORES_A)
        _run(api.get_studio_project(project["id"], ANON))

        calls_swap = _install_chat(monkeypatch, api, scores=SCORES_B)
        swapped = _run(api.update_studio_project(
            project["id"], UpdateStudioProjectRequest(hook_line=alternate), ANON))
        assert calls_swap == []
        # The swap exchanged: the old hook takes the alternate's seat.
        assert swapped["hook_line"] == alternate
        assert swapped["hook_alternates"] == [HOOK]

        reopened = _run(api.get_studio_project(project["id"], ANON))
        assert len(calls_swap) == 1
        assert reopened["quality_report"]["total"] == TOTAL_B
        _run(api.get_studio_project(project["id"], ANON))
        assert len(calls_swap) == 1

    def test_a_failed_evaluation_serves_the_mirror_and_stores_nothing(
        self, api, monkeypatch
    ):
        import creative_quality
        project = _project(api)
        _install_chat(monkeypatch, api, error=RuntimeError("provider down"))
        out = _run(api.get_studio_project(project["id"], ANON))
        # Today's fallback, byte for byte: the deterministic report for
        # the read's own inputs.
        expected = creative_quality.assess_spoken_quality(
            HOOK, SCRIPT,
            hook_seconds=out["hook_seconds"] or 3,
            total_seconds=out["duration_seconds"] or 0,
            app_name="",
            spoken_check=out["spoken_check"],
            cover_text=out.get("cover_text") or "",
        )
        expected["pre_render_note"] = creative_quality.pre_render_note(HOOK, SCRIPT, out.get("demo_brief"))
        assert out["quality_report"] == expected
        # Nothing poisonous stored: the failure is not frozen as the
        # words' judgment, so a later read retries the model.
        stored = _stored(api, project["id"])
        assert stored["quality_report_model"] is None
        assert stored["quality_report_stamp"] is None

        calls = _install_chat(monkeypatch, api, scores=SCORES_A)
        retried = _run(api.get_studio_project(project["id"], ANON))
        assert len(calls) == 1
        assert retried["quality_report"]["total"] == TOTAL_A
        assert _stored(api, project["id"])["quality_report_model"] is not None


class TestGenerationStoresTheReport:
    def test_plan_generation_stores_the_judgment_it_paid_for(self, api, monkeypatch):
        from models import (
            ApproveAppProfileRequest, BrandProfileCreateRequest,
            CreateStudioProjectRequest, GeneratePlanRequest,
        )
        profile = _run(api.create_brand(payload=BrandProfileCreateRequest(
            brand_name="Plan Journal", app_category="Wellness",
            brand_description="Speak your journal entry instead of writing it.",
            core_features=["Voice entries"],
            usage_moments=["Winding down after work"],
            outcome_statements=[{
                "outcome": "Clearing the day's thoughts out loud",
                "who_feels_it": "people too tired to write",
                "from_feature": "Voice entries",
                "how_it_helps": "Talking replaces writing the entry",
            }],
        ), user_id=ANON))
        _run(api.approve_app_profile(
            profile_id=profile["id"], payload=ApproveAppProfileRequest(), user_id=ANON))
        template = _run(api.list_templates(
            q="Stop Doing This", user_id=ANON))["templates"][0]
        project = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
            brand_profile_id=profile["id"], template_id=template["id"],
            objective="demonstrate_feature"), user_id=ANON))

        fake_plan = {
            "hook_line": HOOK,
            "script": SCRIPT,
            "beat_timeline": [
                {"start": 0, "end": 3, "label": "hook", "text": HOOK},
                {"start": 3, "end": 15, "label": "middle", "text": "The middle."},
            ],
            "visual_direction": "Close on hands at the kitchen table.",
            "demo_brief": "Record yourself tapping the timer once.",
            "voice_direction": "Warm, unhurried",
            "sound_direction": "Lo-fi bed, rights-safe",
        }

        async def fake_generate_creative_plan(**kwargs):
            return dict(fake_plan)

        monkeypatch.setattr(api, "generate_creative_plan", fake_generate_creative_plan)
        calls = _install_chat(monkeypatch, api, scores=SCORES_A)
        out = _run(api.generate_plan(
            project["id"], GeneratePlanRequest(), user_id=ANON))
        # The plan response itself carries the model's judgment of the
        # words it just wrote, and the row stores it under its stamp.
        assert out["quality_report"]["total"] == TOTAL_A
        assert len(calls) == 1
        stored = _stored(api, project["id"])
        assert json.loads(stored["quality_report_model"])["total"] == TOTAL_A
        assert stored["quality_report_stamp"]

        calls_b = _install_chat(monkeypatch, api, scores=SCORES_B)
        reopened = _run(api.get_studio_project(project["id"], ANON))
        assert calls_b == []
        assert reopened["quality_report"]["total"] == TOTAL_A

    def test_hook_generation_stores_its_judgment_for_the_read(self, api, monkeypatch):
        from models import (
            ApproveAppProfileRequest, BrandProfileCreateRequest,
            CreateHookCtaProjectRequest, GenerateHookLineRequest,
        )
        profile = _run(api.create_brand(payload=BrandProfileCreateRequest(
            brand_name="Hook Journal", app_category="Wellness",
            brand_description="Speak your journal entry instead of writing it.",
            core_features=["Voice entries"],
            usage_moments=["Winding down after work"],
            outcome_statements=[{
                "outcome": "Clearing the day's thoughts out loud",
                "who_feels_it": "people too tired to write",
                "from_feature": "Voice entries",
                "how_it_helps": "Talking replaces writing the entry",
            }],
        ), user_id=ANON))
        _run(api.approve_app_profile(
            profile_id=profile["id"], payload=ApproveAppProfileRequest(), user_id=ANON))
        project = _run(api.create_hook_cta_project(payload=CreateHookCtaProjectRequest(
            brand_profile_id=profile["id"]), user_id=ANON))

        hook = "I'm trying to clear my head before bed but my thoughts race."
        assert len(hook.split()) == 12  # the 5-second budget, as the hook tests use

        async def fake_hook_line(project_arg, profile_arg):
            return {
                "hook_line": hook,
                "hook_action": "Jerks upright in her chair, both hands flying up.",
                "closing_action": "Leans in, eyebrows up, holding the look.",
                "location": "A quiet bedroom in the evening",
            }

        monkeypatch.setattr(api.ai_service, "generate_hook_line", fake_hook_line)
        calls = _install_chat(monkeypatch, api, scores=SCORES_A)
        out = _run(api.generate_hook_cta_hook(
            project["id"], GenerateHookLineRequest(), ANON))
        # The generation response still carries the model report...
        assert out["quality_report"]["total"] == TOTAL_A
        assert len(calls) == 1
        # ...and the row now stores it, so the page's own read — the
        # single-project read — serves it without judging again.
        stored = _stored(api, project["id"])
        assert json.loads(stored["quality_report_model"])["total"] == TOTAL_A
        assert stored["quality_report_stamp"]

        calls_b = _install_chat(monkeypatch, api, scores=SCORES_B)
        reopened = _run(api.get_studio_project(project["id"], ANON))
        assert calls_b == []
        assert reopened["quality_report"] == out["quality_report"]
