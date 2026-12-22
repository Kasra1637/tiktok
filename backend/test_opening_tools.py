"""The Opening Tools (Kasra's order, Dec 10 2026).

Four add-only toggles in the hook area, from the heyDominik
hooks video — tips 1, 3, 4 and 5 of the reviewed set (tip 2,
the two-lines test, is excluded by Kasra's order, and tip 6
stays out under his add-only rule). They stand on BOTH pages:
HookSnap carries belief, cost and frame (charges has no seat
there — HookSnap has no script middle to charge), Create
carries all four. The row is named "Opening Tools". Every
tool is inert while off: a project with every tool off is
built from byte-for-byte the prompts it has always been
built from. The start changed on Dec 12 2026 (Kasra's
order): a fresh project is born with Cost-first opening and
First-frame match on — the create paths write them — while
a saved state is never overwritten by that default.

The collision research's settled shape, built exactly:
  * The standing Opening pick leads first — it is a founder
    pick with its own judge and outranks every tool.
  * One lead owns the hook's first clause. Toggles 1 and 3
    are LINKED in the UI (turning one on turns the other
    off, with a note saying why), and the backend precedence
    stands as the safety net when both arrive on: the
    belief-break leads and the cost rides inside the line
    as its stakes.
  * Tip 3 is built as COST-FIRST ONLY. Its result half is
    refused by settled law (the coverage judgment's BEFORE
    THE APP charge, "no payoff, no result, no relief yet",
    the certified-outcome promise rule), so no steer in
    this file ever instructs a line to lead with a result.
  * Toggle 1 yields to a Question Shape pick (statement and
    confession compose); on Create it outranks the plan's
    HOOK FORM block.
  * Toggle 4's charges are dealt BY SENTENCE ROLE — proof
    on the action, stakes on the problem/insight, contrast
    on the shift — folded into the writing rules, never a
    fourth blanket script-rewriting judge (the lock-in
    already charges proof early).
  * Toggle 5 is decided last, on the finished line: it
    folds into the existing visual beat sentence (the
    writing block on the plan/strategy surfaces, the
    hook_action clause on HookSnap) and never appends a
    section to any render prompt — the 4,090 fit guarantee
    and the no-fixed-VISUAL-BEAT-section pin stand.
"""
import asyncio
import importlib
import os
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi import HTTPException

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import ai_service

ANON = "anonymous"

PROFILE = {
    "brand_name": "Vocolens", "app_category": "Wellness",
    "brand_description": "A voice journal.",
    "core_features": ["Voice entries"],
    "primary_use_cases": ["Naming a feeling out loud"],
    "problems_solved": ["Feelings stay blank and unnamed"],
    "desired_outcomes": ["Naming the feeling out loud"],
    "outcome_statements": [],
    "tone_voice": "Plain and warm.",
    "viewer_objections": [],
    "ideal_customer_profile": "Adults who go blank",
    "usage_moments": ["Lying awake at night"],
    "must_not_show": [],
}


def _run(coro):
    return asyncio.run(coro)


def _hook_project(**overrides):
    project = {
        "id": "hook-cta-1", "kind": "video", "surface": "hook_cta",
        "duration_seconds": 5, "camera_setup": "handheld",
        "hook_shape": "statement", "hook_opening": "action",
        "location": "", "visual_direction": "",
    }
    project.update(overrides)
    return project


# ------------------------------------------------------------ the vocabulary


class TestOpeningToolsVocabulary:
    def test_the_tools_stand_in_their_order(self):
        assert ai_service.OPENING_TOOLS == (
            "belief", "cost", "charges", "frame")

    def test_each_tool_rides_its_own_column(self):
        assert ai_service.OPENING_TOOL_COLUMNS == {
            "belief": "opening_tool_belief",
            "cost": "opening_tool_cost",
            "charges": "opening_tool_charges",
            "frame": "opening_tool_frame",
        }

    def test_unset_and_stale_values_read_off(self):
        for source in (
            {}, None,
            {"opening_tool_belief": ""},
            {"opening_tool_belief": None},
            {"opening_tool_belief": "yes"},
            {"belief": "off"},
        ):
            assert ai_service.resolve_opening_tools(source) == {
                "belief": False, "cost": False,
                "charges": False, "frame": False,
            }, source

    def test_on_reads_on_from_columns_and_from_payloads(self):
        from_columns = ai_service.resolve_opening_tools(
            {"opening_tool_belief": "on", "opening_tool_frame": "on"})
        assert from_columns["belief"] is True
        assert from_columns["frame"] is True
        assert from_columns["cost"] is False
        from_payload = ai_service.resolve_opening_tools(
            {"belief": "on", "cost": True})
        assert from_payload["belief"] is True
        assert from_payload["cost"] is True

    def test_the_payload_carries_the_stored_values(self):
        payload = ai_service.opening_tools_payload(
            {"opening_tool_cost": "on", "opening_tool_frame": "on"})
        assert payload == {
            "belief": "", "cost": "on", "charges": "", "frame": "on"}


# ------------------------------------------------- HookSnap's steering block


class TestHookSteeringCarriesTheTools:
    def test_all_off_the_block_is_byte_identical(self):
        plain = ai_service._hook_steering_block(_hook_project(), PROFILE)
        explicit_off = ai_service._hook_steering_block(_hook_project(
            opening_tool_belief="", opening_tool_cost="",
            opening_tool_charges="", opening_tool_frame=""), PROFILE)
        assert explicit_off == plain
        assert "OPENING TOOL" not in plain

    def test_belief_on_a_statement_shape_leads(self):
        block = ai_service._hook_steering_block(
            _hook_project(opening_tool_belief="on"), PROFILE)
        assert "BELIEF-BREAKING HOOK" in block
        assert "challenges a common belief" in block
        # The lead is the first clause's content; the Opening
        # pick's demanded first beat still shapes the opening.
        assert "owns the first clause" in block
        assert "Opening pick" in block

    def test_belief_no_longer_yields_to_a_stored_question_pick(self):
        # Renamed and inverted Dec 16 2026: the belief tool used
        # to yield to a founder's Question pick. There is no
        # pick now — the stored value below is inert, Belief
        # itself resolves Statement (rule 2), and under a
        # Statement resolution the belief leads. The yield
        # survives only where the cost-first lead stands over
        # it (pinned beside it): it rode Cost-first's Question
        # resolution until Dec 22 2026, and reads the cost tool
        # itself now.
        block = ai_service._hook_steering_block(_hook_project(
            hook_shape="question", opening_tool_belief="on"), PROFILE)
        assert "BELIEF-BREAKING HOOK" in block
        assert "SHAPE: a statement" in block

    def test_belief_composes_with_a_command_shape(self):
        block = ai_service._hook_steering_block(_hook_project(
            hook_shape="command", opening_tool_belief="on"), PROFILE)
        assert "BELIEF-BREAKING HOOK" in block

    def test_cost_alone_leads_with_the_cost(self):
        block = ai_service._hook_steering_block(
            _hook_project(opening_tool_cost="on"), PROFILE)
        assert "COST-FIRST OPENING" in block
        assert "leads with the cost of waiting" in block

    def test_cost_never_instructs_a_result_lead(self):
        # Tip 3's result half is refused by settled law, so the
        # cost steer carries the refusal in its own words: a
        # cost-first line the steer produces passes the coverage
        # judgment's BEFORE THE APP charge by construction.
        for project in (
            _hook_project(opening_tool_cost="on"),
            _hook_project(opening_tool_belief="on",
                          opening_tool_cost="on"),
        ):
            block = ai_service._hook_steering_block(project, PROFILE)
            assert ("never a result" in block
                    or "never as a result" in block)
            assert "no payoff, no relief" in block

    def test_both_on_the_cost_leads_and_the_belief_stands_down(self):
        # Renamed and inverted Dec 16 2026: both arriving on
        # used to leave the belief owning the lead with the
        # cost riding as its stakes. Kasra's hard rule ends
        # that pairing — while Cost-first stands, the cost
        # leads outright as the only lead standing and the
        # belief stands down. (The yield rode Cost-first's
        # Question resolution until Dec 22 2026; it reads the
        # cost tool itself now, and the resolution is a
        # Statement — the lead did not move.)
        block = ai_service._hook_steering_block(_hook_project(
            opening_tool_belief="on", opening_tool_cost="on"), PROFILE)
        assert "BELIEF-BREAKING HOOK" not in block
        assert "leads with the cost of waiting" in block
        assert "rides inside the line as its stakes" not in block

    def test_both_on_under_a_question_shape_the_cost_leads(self):
        # The stored Question pick below is inert; with
        # Cost-first standing the belief stands down, so the
        # cost is the only lead standing and takes the lead
        # form.
        block = ai_service._hook_steering_block(_hook_project(
            hook_shape="question", opening_tool_belief="on",
            opening_tool_cost="on"), PROFILE)
        assert "BELIEF-BREAKING HOOK" not in block
        assert "leads with the cost of waiting" in block

    def test_charges_has_no_hooksnap_seat(self):
        block = ai_service._hook_steering_block(
            _hook_project(opening_tool_charges="on"), PROFILE)
        assert "CHARGED MIDDLE" not in block
        assert "OPENING TOOL" not in block

    def test_frame_binds_the_line_object_to_the_frame(self):
        block = ai_service._hook_steering_block(
            _hook_project(opening_tool_frame="on"), PROFILE)
        assert "FIRST-FRAME MATCH" in block
        assert ("first frame visibly promises exactly what the "
                "first spoken words say" in block)


# ---------------------------------------------------- Create's steering block


class TestPlanSteeringCarriesTheTools:
    def test_no_pick_and_no_tools_stays_empty(self):
        assert ai_service._plan_steering_block("") == ""
        assert ai_service._plan_steering_block("auto") == ""
        assert ai_service._plan_steering_block(
            "", {"belief": "", "cost": "", "charges": "",
                 "frame": ""}) == ""

    def test_tools_stand_without_a_shape_pick(self):
        block = ai_service._plan_steering_block(
            "", {"belief": "on", "cost": "", "charges": "on",
                 "frame": ""})
        assert "FOUNDER'S STEERING" in block
        assert "BELIEF-BREAKING HOOK" in block
        assert "CHARGED MIDDLE BEATS" in block

    def test_belief_outranks_the_hook_form_block_on_create(self):
        block = ai_service._plan_steering_block(
            "statement", {"belief": "on"})
        assert "outranks it" in block
        assert "HOOK FORM" in block

    def test_belief_yields_to_a_question_pick_on_create(self):
        block = ai_service._plan_steering_block(
            "question", {"belief": "on"})
        assert "BELIEF-BREAKING HOOK" not in block

    def test_charges_are_dealt_by_sentence_role(self):
        block = ai_service._plan_steering_block(
            "", {"charges": "on"})
        assert "PROOF rides the action" in block
        assert "STAKES rides the problem and insight" in block
        assert "CONTRAST rides the shift" in block
        # No sentence is added for a charge — the script's
        # shape and budgets stand.
        assert "no sentence is added for a charge" in block

    def test_frame_and_cost_ride_the_plan_block_too(self):
        block = ai_service._plan_steering_block(
            "", {"cost": "on", "frame": "on"})
        assert "COST-FIRST OPENING" in block
        assert "FIRST-FRAME MATCH" in block


# ------------------------------------------------------- the visual beat fold


class TestTheFrameMatchFoldsIntoTheBeat:
    def test_off_the_block_is_byte_identical(self):
        for setup in ("", "handheld", "fixed"):
            assert ai_service._visual_beat_rules_block(
                setup) == ai_service._visual_beat_rules_block(
                setup, frame_match=False, cost_first=False)
            assert "FIRST-FRAME MATCH" not in (
                ai_service._visual_beat_rules_block(setup))

    def test_on_the_match_sentence_folds_into_both_variants(self):
        for setup in ("handheld", "fixed"):
            block = ai_service._visual_beat_rules_block(
                setup, frame_match=True)
            assert "FIRST-FRAME MATCH" in block
            assert ("the first frame promises exactly what the "
                    "first words say" in block)
            # The match is read off the finished line, never
            # off the belief clause.
            assert "never off a belief the line challenges" in block
            # The beat's standing bounds are untouched.
            assert "one beat only" in block.lower()
            assert "first seconds only" in block

    def test_on_under_fixed_the_lean_stays_off_the_menu(self):
        block = ai_service._visual_beat_rules_block(
            "fixed", frame_match=True, cost_first=True)
        assert "she leans in toward the lens" not in block
        assert "off the menu" in block

    def test_cost_first_the_frame_promises_the_cost_never_a_result(self):
        block = ai_service._visual_beat_rules_block(
            "handheld", frame_match=True, cost_first=True)
        assert "the frame promises the cost the words name" in block
        assert "never a result the words withhold" in block

    def test_cost_without_the_match_folds_nothing(self):
        # The cost's frame restriction rides the match steer;
        # cost alone leaves the beat exactly as it stands.
        assert ai_service._visual_beat_rules_block(
            "handheld", cost_first=True) == (
            ai_service._visual_beat_rules_block("handheld"))


# ------------------------------------------------------- captured prompts


class TestThePromptsCarryTheTools:
    def test_the_hooksnap_draft_and_bakeoff_prompts_carry_belief(
            self, monkeypatch):
        captured = {}

        async def fake_chat(**kwargs):
            captured.setdefault(
                kwargs.get("context"), kwargs.get("prompt", ""))
            if kwargs.get("context") == "Hook line":
                return {
                    # The stub line carries the belief lead: the
                    # draft answers to the standing lead since
                    # Dec 13 2026, so a lead-less stub would be
                    # charged and rewritten before the prompts
                    # this test reads were ever captured whole.
                    "hook_line": "You don't need the perfect word "
                                 "to name this feeling.",
                    "hook_action": "She gestures toward the camera, "
                                   "bringing the notebook up into frame.",
                    "closing_action": "Holds the look.",
                    "location": "A quiet bedroom in the evening",
                }
            return {}

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
        _run(ai_service.generate_hook_line(
            _hook_project(opening_tool_belief="on"), PROFILE))
        assert "BELIEF-BREAKING HOOK" in captured["Hook line"]
        # The bake-off writes the candidates, so the steer
        # rides its instructions too — a steer in the draft
        # prompt only would be washed out there.
        candidates = captured.get("Creative plan hook candidates")
        assert candidates is not None
        assert "BELIEF-BREAKING HOOK" in candidates

    def test_the_hooksnap_beat_sentence_carries_the_match(
            self, monkeypatch):
        captured = {}

        async def fake_chat(**kwargs):
            captured.setdefault(
                kwargs.get("context"), kwargs.get("prompt", ""))
            if kwargs.get("context") == "Hook line":
                return {
                    # The stub line leads with the cost, as the
                    # cost-first draft must since Dec 13 2026.
                    # Cost-first resolved the Question shape from
                    # Dec 16 to Dec 22 2026; since Kasra's
                    # Dec 22 2026 order it resolves Statement, so
                    # the stub line stands in that form too: the
                    # cost in the first clause, one plain
                    # statement behind it.
                    "hook_line": "Every day costs me a word, I'm "
                                 "losing how I feel.",
                    "hook_action": "She gestures toward the camera, "
                                   "bringing the notebook up into frame.",
                    "closing_action": "Holds the look.",
                    "location": "A quiet bedroom in the evening",
                }
            return {}

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
        _run(ai_service.generate_hook_line(
            _hook_project(opening_tool_frame="on",
                          opening_tool_cost="on"), PROFILE))
        prompt = captured["Hook line"]
        assert "first-frame match" in prompt
        assert "frame promises the cost the words name" in prompt

    def _plan_capture(self, monkeypatch, **plan_kwargs):
        captured = {}
        plan = {
            "hook_line": "Starting is where the setup friction wins.",
            "script": "One timer makes the list feel smaller. "
            "I start the first task without the setup friction, and the "
            "rest of the list waits its turn quietly behind it.",
            "beat_timeline": [
                {"start": 0, "end": 3, "label": "hook",
                 "text": "Starting is where the setup friction wins."},
                {"start": 3, "end": 15, "label": "middle",
                 "text": "One timer makes the list feel smaller."},
            ],
            "visual_direction": "Desk",
            "demo_brief": "Record the timer afterwards.",
            "voice_direction": "Calm", "sound_direction": "Room tone",
            "claims_used": [],
        }

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            captured.setdefault(context, prompt)
            return plan

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        _run(ai_service.generate_creative_plan(
            profile={
                "id": "profile-1", "brand_name": "Taskly",
                "core_features": ["Task timer"],
                "outcome_statements": [{
                    "from_feature": "Task timer",
                    "outcome": "Starting without setup friction",
                }],
            },
            template={"id": "template-1", "name": "Name the misdiagnosis",
                      "hook_seconds": 3},
            angle={
                "id": "angle-1", "kind": "problem_solution",
                "label": "Too many lists",
                "user_problem": "Nothing gets finished",
                "target_audience": "Busy professionals",
                "app_feature": "Task timer",
                "viewer_outcome": "Invented unsupported outcome",
            },
            objective="demonstrate_feature",
            duration_seconds=15,
            **plan_kwargs,
        ))
        return captured

    def test_the_plan_prompt_carries_the_tools(self, monkeypatch):
        captured = self._plan_capture(
            monkeypatch,
            opening_tools={"belief": "on", "cost": "",
                           "charges": "on", "frame": "on"})
        prompt = captured["Creative plan"]
        assert "BELIEF-BREAKING HOOK" in prompt
        assert "CHARGED MIDDLE BEATS" in prompt
        # The frame match folds into the plan's visual beat.
        assert "FIRST-FRAME MATCH" in prompt
        assert ("the first frame promises exactly what the "
                "first words say" in prompt)

    def test_the_plan_prompt_without_tools_is_untouched(
            self, monkeypatch):
        captured = self._plan_capture(monkeypatch)
        prompt = captured["Creative plan"]
        assert "OPENING TOOL" not in prompt
        assert "FIRST-FRAME MATCH" not in prompt

    def test_the_strategy_prompt_carries_the_match(self, monkeypatch):
        captured = {}

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            captured.setdefault("prompt", prompt)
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
            opening_tools={"frame": "on"},
        ))
        assert "FIRST-FRAME MATCH" in captured["prompt"]
        assert ("the first frame promises exactly what the "
                "first words say" in captured["prompt"])


# ------------------------------------------------------- the clearer rewrite


class TestTheRewriteKeepsTheTools:
    def _rewrite_capture(self, monkeypatch, **kwargs):
        captured = {}
        # The default reply carries the belief lead and the cost
        # stakes (audit fix Bundle C): the rewrite now holds a
        # reply to the toggled checks, so the steering tests'
        # reply must keep the lead it was steered to keep. A test
        # whose steering puts the cost in the lead hands its own
        # cost-leading reply instead.
        reply = kwargs.pop(
            "reply",
            "You don't need the perfect word, and waiting costs me the feeling.")

        async def fake_chat_json(system_message, prompt, context, **kw):
            captured["prompt"] = prompt
            return {"hook_line": reply}

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        _run(ai_service.rewrite_hook_line(
            PROFILE, None, "I'm racing to name this feeling.",
            **kwargs))
        return captured["prompt"]

    def test_belief_rides_the_rewrite(self, monkeypatch):
        prompt = self._rewrite_capture(
            monkeypatch, hook_shape="statement",
            opening_tools={"belief": "on"})
        assert "belief-breaking opening" in prompt
        assert "keeps the belief it challenges in the lead" in prompt

    def test_belief_yields_in_the_rewrite_under_a_question(
            self, monkeypatch):
        prompt = self._rewrite_capture(
            monkeypatch, hook_shape="question",
            opening_tools={"belief": "on"})
        assert "belief-breaking opening" not in prompt

    def test_cost_rides_the_rewrite_as_stakes_behind_a_belief_lead(
            self, monkeypatch):
        # No shape handed in — a plan row's rewrite seat, where
        # no resolution stands: the belief lead stands there as
        # it always has, and the cost rides as its stakes. (In
        # the picking era this scenario was stood up by handing
        # a founder-picked "statement" in; that hand-in no longer
        # exists — every handed-in statement today is a
        # resolution, and a resolution with Cost-first standing
        # puts the cost in the lead, pinned next.)
        prompt = self._rewrite_capture(
            monkeypatch, hook_shape="",
            opening_tools={"belief": "on", "cost": "on"})
        assert ("cost of waiting stays inside the line as its "
                "stakes" in prompt)

    def test_cost_leads_the_rewrite_under_a_resolved_shape(
            self, monkeypatch):
        # Since Kasra's Dec 22 2026 order the resolution a
        # hook_cta line is born under answers Statement even
        # with Cost-first standing, and the belief tool's yield
        # reads the cost tool itself wherever a resolved shape
        # stands — so the rewrite of such a line keeps the cost
        # in the lead, exactly as its generation wrote it, and
        # the belief stands down there too.
        prompt = self._rewrite_capture(
            monkeypatch, hook_shape="statement",
            opening_tools={"belief": "on", "cost": "on"},
            reply="Every day costs me words I keep trying to say.")
        assert "keeps leading with the cost of waiting" in prompt
        assert "stays inside the line as its stakes" not in prompt

    def test_no_tools_no_tool_sentences(self, monkeypatch):
        prompt = self._rewrite_capture(monkeypatch)
        assert "Opening Tool" not in prompt


# ------------------------------------------------------- the stored picks


@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-opening-tools-")
    os.environ.pop("TURSO_DATABASE_URL", None)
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


def _patch(api, project_id, **fields):
    from models import UpdateStudioProjectRequest
    return _run(api.update_studio_project(
        project_id, UpdateStudioProjectRequest(**fields), ANON))


class TestTheStoredPicks:
    def test_a_fresh_hook_project_starts_with_cost_and_frame_on(self, api):
        # Kasra's order (Dec 12 2026): a fresh project is born
        # with Cost-first opening and First-frame match standing
        # on — a default, not a lock — while Belief-breaking hook
        # and Charged middle beats still start off. The all-off
        # start of Dec 10 2026 is superseded.
        from models import CreateHookCtaProjectRequest
        profile = _profile(api, "Tools Fresh")
        project = _run(api.create_hook_cta_project(
            payload=CreateHookCtaProjectRequest(
                brand_profile_id=profile["id"]), user_id=ANON))
        assert project["opening_tool_cost"] == "on"
        assert project["opening_tool_frame"] == "on"
        assert project["opening_tool_belief"] == ""
        assert project["opening_tool_charges"] == ""

    def test_a_fresh_studio_project_starts_with_cost_and_frame_on(self, api):
        # The same birth default on the wizard's create path:
        # both pages' fresh projects stand the same way.
        from models import CreateStudioProjectRequest
        profile = _profile(api, "Tools Fresh Studio")
        project = _run(api.create_studio_project(
            payload=CreateStudioProjectRequest(
                brand_profile_id=profile["id"]), user_id=ANON))
        assert project["opening_tool_cost"] == "on"
        assert project["opening_tool_frame"] == "on"
        assert project["opening_tool_belief"] == ""
        assert project["opening_tool_charges"] == ""

    def test_a_cleared_default_stays_cleared(self, api):
        # The default enters only at birth: a founder who turns
        # the two standing tools off keeps them off — a later
        # save of another tool never revives them, so a saved
        # state round-trips untouched by the default.
        from models import CreateHookCtaProjectRequest
        profile = _profile(api, "Tools Cleared")
        project = _run(api.create_hook_cta_project(
            payload=CreateHookCtaProjectRequest(
                brand_profile_id=profile["id"]), user_id=ANON))
        cleared = _patch(
            api, project["id"],
            opening_tool_cost="", opening_tool_frame="")
        assert cleared["opening_tool_cost"] == ""
        assert cleared["opening_tool_frame"] == ""
        saved = _patch(api, project["id"], opening_tool_belief="on")
        assert saved["opening_tool_belief"] == "on"
        assert saved["opening_tool_cost"] == ""
        assert saved["opening_tool_frame"] == ""

    def test_the_tools_save_clear_and_read_back(self, api):
        from models import CreateHookCtaProjectRequest
        profile = _profile(api, "Tools Save")
        project = _run(api.create_hook_cta_project(
            payload=CreateHookCtaProjectRequest(
                brand_profile_id=profile["id"]), user_id=ANON))
        saved = _patch(
            api, project["id"],
            opening_tool_belief="on", opening_tool_frame="on")
        assert saved["opening_tool_belief"] == "on"
        assert saved["opening_tool_frame"] == "on"
        # Cost-first stands from the project's birth (Dec 12
        # 2026) — the save above never touched it.
        assert saved["opening_tool_cost"] == "on"
        cleared = _patch(api, project["id"], opening_tool_belief="")
        assert cleared["opening_tool_belief"] == ""
        assert cleared["opening_tool_frame"] == "on"

    def test_a_value_no_control_offers_is_refused_in_words(self, api):
        from models import CreateStudioProjectRequest
        profile = _profile(api, "Tools Refuse")
        project = _run(api.create_studio_project(
            payload=CreateStudioProjectRequest(
                brand_profile_id=profile["id"]), user_id=ANON))
        with pytest.raises(HTTPException) as excinfo:
            _patch(api, project["id"], opening_tool_cost="yes")
        assert excinfo.value.status_code == 400
        assert "on or off" in excinfo.value.detail
