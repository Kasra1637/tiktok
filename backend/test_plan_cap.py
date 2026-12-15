"""
The one-minute plan cap (Kasra's order, Dec 14 2026: "It
should take a minute. Fucking only." — given after a live
plan pass again ran past a minute and a half, on top of the
same day's plan-wait repair, which had made the pass share
ONE budget but left that budget the standalone plan's
600-second deadline).

Three repairs, pinned here:

(a) THE CAP. The plan+strategy pass opens its budget with
    PLAN_PASS_DEADLINE_SECONDS = 60: one tap, one budget,
    sixty seconds, and the pass answers inside the minute
    with its best settled work. The 48-request ceiling is
    shared with the standalone plan; the standalone plan
    and strategy endpoints keep their own budgets (600s /
    their scoped entries) exactly as before. The client's
    flight timeout for the pass drops to just past the cap
    (75s, pinned in the Jest suite) and the busy faces
    declare 60 (pinned in the render smoke).

(b) NO CONVICTED LINE SHIPS AT THE CAP. The coverage gate
    carried a Dec 9 2026 exception: when the generation
    budget stopped its correction loop, the settled plan
    shipped as it stood — even when the judge had convicted
    its hook and no correction had ever passed. Under a
    one-minute cap that exception would have become the
    common path, so Kasra's ruling removes it: the loop
    ending with no candidate passed raises the gate's
    standing refusal, whether it ended on its tries or on
    the budget. A judge that cannot speak still stands the
    gate down before the loop — a never-convicted line is
    untouched — and exhaustion anywhere else still ships
    the settled plan whole (the budget's standing contract,
    pinned by test_plan_wait and the generation-wait suite).

(c) THE STAGE-2 STOP REACHES THE PASS. The pass endpoint's
    budget-stop answer — a stopped strategy stage answers
    with the landed plan — held only through stubbed stages:
    on the real path generate_project_strategy's handler
    converted every exception, GenerationBudgetExhausted
    included, into a 502 before the pass could see it. The
    handler now re-raises the budget stop unconverted when
    a generation budget is live at the handler (the mark
    that an outer caller — the pass — owns the signal);
    with no budget live it converts to the standing 502
    exactly as before, so the standalone strategy endpoint's
    surface is byte-identical.

Nothing else moves: no judge's prompt, charge or standard,
no model string, no effort level, no temperature, no call
count — the pass's deadline is the only number that moves,
plus the convicted-line exception it removes.
"""
import asyncio
import importlib
import json
import os
import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import ai_service
from test_plan_wait import ANGLE, COVERED, FAILING, PROFILE, SCRIPT, _plan


def _run(coro):
    return asyncio.run(coro)


# --- (a) The cap at the pass's seat ---

class TestThePassCap:
    def test_the_pass_deadline_is_sixty_seconds(self):
        # The cap itself, and the standalone numbers it must
        # not move: the plan keeps its ten minutes, the hook
        # its five, the shared ceiling its 48.
        assert ai_service.PLAN_PASS_DEADLINE_SECONDS == 60
        assert ai_service.PLAN_GENERATION_DEADLINE_SECONDS == 600
        assert ai_service.HOOK_GENERATION_DEADLINE_SECONDS == 300
        assert ai_service.PLAN_GENERATION_MAX_REQUESTS == 48

    def _stub_stages(self, monkeypatch, *, strategy_error=None):
        from routers import studio

        seen = {}

        async def fake_plan(project_id, payload, user_id):
            budget = ai_service._ACTIVE_GENERATION_BUDGET.get()
            seen["plan_budget"] = budget
            seen["plan_remaining_on_entry"] = (
                budget.remaining() if budget is not None else None)
            return {"id": project_id, "script_version": 1,
                    "hook_line": "the settled plan"}

        async def fake_strategy(project_id, payload, user_id):
            seen["strategy_budget"] = (
                ai_service._ACTIVE_GENERATION_BUDGET.get())
            if strategy_error is not None:
                raise strategy_error
            return {"id": project_id, "script_version": 1,
                    "strategy_version": 1}

        monkeypatch.setattr(studio, "generate_plan", fake_plan)
        monkeypatch.setattr(
            studio, "generate_project_strategy", fake_strategy)
        return studio, seen

    def _call(self, studio):
        from models import GeneratePlanAndStrategyRequest
        return _run(studio.generate_plan_and_strategy(
            project_id="p1",
            payload=GeneratePlanAndStrategyRequest(),
            user_id="u1"))

    def test_both_stages_share_the_sixty_second_budget(
            self, monkeypatch):
        studio, seen = self._stub_stages(monkeypatch)
        result = self._call(studio)
        # A fast pass answers with the strategy payload,
        # exactly as before the cap.
        assert result["strategy_version"] == 1
        # One budget over both stages (the plan-wait repair),
        # and its clock is the pass's sixty seconds — not the
        # standalone plan's six hundred.
        assert seen["plan_budget"] is not None
        assert seen["strategy_budget"] is seen["plan_budget"]
        remaining = seen["plan_remaining_on_entry"]
        assert remaining is not None
        assert 50 < remaining <= 60
        assert ai_service._ACTIVE_GENERATION_BUDGET.get() is None


# --- (b) The coverage gate at the cap ---

def _case_fake(monkeypatch, *, draft_hook, writer):
    """test_plan_wait's reground harness shape: the draft is
    the caller's hook, every other stage answers so the draft
    survives it, the coverage judge is the mini judge (a line
    stands only when it names the covered problem), and the
    coverage correction is the caller's writer."""
    from test_plan_wait import _mini_judge

    calls = []
    draft = _plan(draft_hook, SCRIPT)

    async def fake(system_message, prompt, context, **kwargs):
        calls.append((context, prompt))
        if context == "Hook coverage check":
            return _mini_judge({"prompt": prompt})
        if context == "Creative plan hook candidates":
            return {"hooks": []}
        if context == "Script shift check":
            return {"stands": True, "charge": ""}
        if context == "Creative plan hook coverage correction":
            return writer(prompt)
        return draft

    monkeypatch.setattr(ai_service, "_chat_json", fake)
    return calls


class TestNoConvictedLineShipsAtTheCap:
    def test_a_convicted_line_whose_corrections_are_budget_stopped_raises(
            self, monkeypatch):
        # The draft is convicted; the budget is already spent
        # when the pass reaches the gate, so the correction
        # loop stops before its first try. Before this round
        # the gate shipped the convicted plan under the Dec 9
        # exception; now it raises its standing refusal, word
        # for word as on ordinary exhaustion.
        _case_fake(
            monkeypatch, draft_hook=FAILING,
            writer=lambda prompt: _plan(FAILING, SCRIPT))
        with ai_service._generation_budget_scope("plan", 0, 600):
            with pytest.raises(
                    RuntimeError,
                    match="could not write a hook line inside the "
                          "app's coverage"):
                _run(ai_service.generate_creative_plan(
                    profile=PROFILE, template={"hook_seconds": 3},
                    angle=ANGLE, duration_seconds=15,
                ))

    def test_exhaustion_after_coverage_passes_returns_the_settled_plan(
            self, monkeypatch):
        # The other half of the ruling: the draft's line
        # passes coverage, and the budget stopping anywhere
        # around it still ships the settled plan whole — the
        # budget's standing contract everywhere but the
        # convicted-line seat.
        _case_fake(
            monkeypatch, draft_hook=COVERED,
            writer=lambda prompt: _plan(COVERED, SCRIPT))
        with ai_service._generation_budget_scope("plan", 0, 600):
            result = _run(ai_service.generate_creative_plan(
                profile=PROFILE, template={"hook_seconds": 3},
                angle=ANGLE, duration_seconds=15,
            ))
        assert result["hook_line"] == COVERED

    def test_a_covered_plan_under_no_pressure_returns_normally(
            self, monkeypatch):
        # The control: no outer scope, no stop — the fast
        # path is the standing one, byte for byte.
        _case_fake(
            monkeypatch, draft_hook=COVERED,
            writer=lambda prompt: _plan(COVERED, SCRIPT))
        result = _run(ai_service.generate_creative_plan(
            profile=PROFILE, template={"hook_seconds": 3},
            angle=ANGLE, duration_seconds=15,
        ))
        assert result["hook_line"] == COVERED


# --- (c) The real strategy wrapper carries the stop ---

class TestStageTwoStopReachesThePass:
    """The DB harness pattern of test_ai_json_calls'
    TestStrategyEndpointError: a real project row, the real
    generate_project_strategy, and only the model call
    itself stubbed out."""

    @pytest.fixture(scope="class")
    @classmethod
    def api(cls):
        tmpdir = importlib.import_module("tempfile").mkdtemp(
            prefix="tiktok-plan-cap-")
        os.environ["TURSO_DATABASE_URL"] = ""
        os.environ["OPENROUTER_API_KEY"] = "test-key-not-real"
        os.environ["CLERK_JWKS_URL"] = ""
        os.environ.pop("VIDEO_MODEL_DEFAULT", None)
        os.environ.pop("VIDEO_MODEL_ALLOWLIST", None)
        if "server" in sys.modules:
            del sys.modules["server"]
        server = importlib.import_module("server")
        server.DB_PATH = Path(tmpdir) / "test.db"
        server.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        original = (server.pipeline.VIDEOS_DIR,
                    server.pipeline.GENERATED_DIR)
        server.pipeline.VIDEOS_DIR = Path(tmpdir) / "videos"
        server.pipeline.GENERATED_DIR = Path(tmpdir) / "generated"
        server.pipeline.VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
        asyncio.run(server.init_db())
        yield server
        server.pipeline.VIDEOS_DIR, server.pipeline.GENERATED_DIR = original

    def _project(self, api):
        from models import (
            ApproveAppProfileRequest, BrandProfileCreateRequest,
            CreateStudioProjectRequest,
        )
        profile = _run(api.create_brand(payload=BrandProfileCreateRequest(
            brand_name="Cap", app_category="Productivity",
            brand_description="A focus timer for people who stall on starting.",
            core_features=["Task timer", "Reminders"],
            usage_moments=["Starting a task they have been avoiding"],
            outcome_statements=[{
                "outcome": "Starting without stalling on setup",
                "who_feels_it": "people who stall on starting",
                "from_feature": "Task timer",
                "how_it_helps": "The timer starts in one tap so there is nothing to set up",
            }],
        ), user_id="anonymous"))
        _run(api.approve_app_profile(
            profile_id=profile["id"],
            payload=ApproveAppProfileRequest(), user_id="anonymous"))
        template = _run(api.list_templates(user_id="anonymous"))["templates"][0]
        project = _run(api.create_studio_project(
            payload=CreateStudioProjectRequest(
                brand_profile_id=profile["id"],
                template_id=template["id"]),
            user_id="anonymous"))
        return project["id"]

    def _stop_the_strategy(self, api, monkeypatch):
        async def boom(**kwargs):
            raise ai_service.GenerationBudgetExhausted(
                "the plan generation stopped at its call budget "
                "(48/48 requests spent, or its deadline reached); "
                "the settled draft ships as it stands")

        monkeypatch.setattr(api, "generate_video_strategy", boom)

    def test_a_stopped_strategy_stage_answers_with_the_landed_plan(
            self, api, monkeypatch):
        # Through the REAL wrapper: the strategy stage's
        # generation stops on the pass's budget, the handler
        # hands the stop back unconverted, and the pass
        # answers with the plan it landed — the contract the
        # stubbed-stage pin in test_plan_wait promised and
        # the real path used to bury under a 502.
        from models import GeneratePlanAndStrategyRequest
        from routers import studio

        self._stop_the_strategy(api, monkeypatch)
        plan_payload = {"id": "p1", "script_version": 1,
                        "hook_line": "the settled plan"}

        async def fake_plan(project_id, payload, user_id):
            return plan_payload

        monkeypatch.setattr(studio, "generate_plan", fake_plan)
        project_id = self._project(api)
        result = _run(studio.generate_plan_and_strategy(
            project_id=project_id,
            payload=GeneratePlanAndStrategyRequest(),
            user_id="anonymous"))
        assert result is plan_payload

    def test_the_standalone_strategy_still_converts_a_stop_to_502(
            self, api, monkeypatch):
        # No budget live at the handler: the same stop is the
        # standalone endpoint's own failure and converts to
        # the standing 502, byte-identical to before.
        from fastapi import HTTPException
        from models import GenerateStrategyRequest
        from routers import studio

        self._stop_the_strategy(api, monkeypatch)
        project_id = self._project(api)
        with pytest.raises(HTTPException) as err:
            _run(studio.generate_project_strategy(
                project_id=project_id,
                payload=GenerateStrategyRequest(),
                user_id="anonymous"))
        assert err.value.status_code == 502
