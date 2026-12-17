"""
Tests for the planned visual beat (Kasra's order, Dec 9 2026 —
the last of the three remaining tips from the Kallaway hook
video): the opening's filming instructions carry ONE deliberate
small visual beat in the first seconds, from the visual-hook
family that fits a one-take take — she leans in toward the
lens, or gestures toward the camera. (The family's other
members — cuts and on-screen text — are banned by the
standing one-take and no-text rules, so the interrupt is
carried by purposeful movement. A third member, bringing an
object up into frame, stood here until Kasra's Dec 17 2026
order removed the one-object rule whole: no rule places
anything in her hand, so the beat is movement only.)

The beat is PLANNED where the scene and filming instructions
are written: the strategy and plan prompts steer the writer to
plan it into the opening action, fitted to the scene and the
hook, and HookSnap's hook_action bullet carries the
same instruction. From there it rides into every render prompt
as the strategy's own hook_action words — variable text the
builders carry whole at every tier — blended with the standing
performance rules (the mid-motion opening, the Energy level,
the Opening pick, the hook style) and overriding none of
them: one beat, first seconds only, everything after
untouched.

No fixed VISUAL BEAT section stands in the render prompts,
on measured evidence: the condensed segment assembly at the
catalog's 4,090 ceiling lands a saturated strategy at 4,088
(two characters of headroom — fifty added characters tip the
build into the tightest tier and the verbatim starting shot
gives way); the hook surface's full-tier build at 6,800 lands
at exactly 6,800 and its backdrop build at 6,782 (any growth
costs the wardrobe lock its full form); and the single-pass
builder's scale pays for any standing form out of a realistic
plan's own script lines. A restatement that breaks three
standing guarantees to repeat what the hook_action already
carries is the trade the Dec 1 2026 ledger entries refuse —
so, on that precedent, the restatement gives way at every
squeezed tier and the beat steers through the strategy's own
words, which is where this tip puts it.

The claims under test:
  * The writing block names the beat, its movement
    forms, its fit to the scene and the hook, and
    its one-beat / first-seconds bound.
  * The strategy prompt, the plan prompt and HookSnap's hook
    prompt all carry the instruction (captured prompts).
  * A strategy whose hook_action carries a planned beat
    reaches the segment render prompt whole — at the full
    tier and at the catalog's 4,090 ceiling alike — and a
    plan's beat timeline carries it into the single-pass
    render prompt.
  * No fixed VISUAL BEAT section stands in any render
    prompt, at any tier or in either builder (the measured
    give-way, pinned so the decision is read, not drifted
    into).
"""
import asyncio
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import ai_service
import generation_planning as gp


def _run(coro):
    return asyncio.run(coro)


# A strategy whose hook_action carries a planned visual beat:
# the lean-in and a quick gesture, inside the opening's own
# movement.
BEAT_ACTION = (
    "She leans in toward the lens, one hand snapping up in a "
    "quick gesture, already mid-word as the thought lands."
)

STRATEGY = {
    "hook_line": "I keep losing the words before they land.",
    "hook_concept": "caught mid-reach for the words",
    "hook_action": BEAT_ACTION,
    "hook_dialogue": "I keep losing the words before they land.",
    "hook_promise": "the words, held",
    "scene": {
        "location": "a kitchen table at dawn",
        "lighting": "soft morning light",
        "wardrobe": "a plain rust-coloured overshirt",
        "props": "none",
    },
    "performance": {
        "movement": "small, quick movements; hands busy throughout",
        "voice_delivery": "warm and a little out of breath",
    },
    "segments": [
        {"role": "hook", "goal": "stop the scroll",
         "script": "I keep losing the words before they land.",
         "action": BEAT_ACTION},
        {"role": "middle", "goal": "develop it",
         "script": "Out loud they stop slipping away from me.",
         "action": "the shoulders drop"},
    ],
}


def _segment(strategy=None, **kwargs):
    kwargs.setdefault("prompt_budget", 6800)
    return gp.build_segment_prompt(
        strategy=dict(strategy or STRATEGY), profile={}, template={},
        duration=10, plan={"hook_seconds": 3}, **kwargs)


class TestTheWritingBlock:
    def test_the_block_names_the_beat_and_its_forms(self):
        block = ai_service._visual_beat_rules_block()
        assert "VISUAL BEAT" in block
        assert "leans in toward the lens" in block
        assert "gestures toward the camera" in block
        # The object member is off the menu whole (Kasra's
        # Dec 17 2026 removal): no form of the beat places
        # anything in her hand.
        assert "object up into frame" not in block
        assert "hook's one object" not in block

    def test_the_block_fits_the_beat_to_scene_and_hook(self):
        block = ai_service._visual_beat_rules_block()
        # Chosen for THIS scene and THIS hook, written
        # into the opening action itself — one beat, first
        # seconds only, everything after untouched.
        assert "THIS scene" in block
        assert "THIS hook" in block
        assert "one beat only" in block.lower()
        assert "first seconds only" in block


class TestTheWritingPromptsCarryTheBeat:
    def test_the_strategy_prompt_carries_the_block(self, monkeypatch):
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
        assert "VISUAL BEAT" in captured["prompt"]
        assert "leans in toward the lens" in captured["prompt"]

    def test_the_plan_prompt_carries_the_block(self, monkeypatch):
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
            captured.setdefault("prompt", prompt)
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
        ))
        assert "VISUAL BEAT" in captured["prompt"]
        assert "leans in toward the lens" in captured["prompt"]

    def test_the_hooksnap_hook_prompt_carries_the_beat(self, monkeypatch):
        captured = {}

        async def fake_chat(**kwargs):
            captured.setdefault("prompt", kwargs.get("prompt", ""))
            if kwargs.get("context") == "Hook line":
                return {
                    "hook_line": "I'm trying to name this tight "
                                 "feeling before it slips away.",
                    "hook_action": BEAT_ACTION,
                    "closing_action": "Leans in, holding the look.",
                    "location": "A quiet bedroom in the evening",
                }
            return {}

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
        project = {
            "id": "hook-cta-1", "kind": "video", "surface": "hook_cta",
            "duration_seconds": 5, "camera_setup": "handheld",
            "hook_shape": "statement", "location": "",
            "visual_direction": "",
        }
        profile = {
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
        _run(ai_service.generate_hook_line(project, profile))
        # The instruction stands inside the hook_action bullet
        # itself, where the opening's filming direction is
        # written on this surface.
        assert "ONE deliberate visual beat" in captured["prompt"]
        assert "leans in toward the lens" in captured["prompt"]
        assert "brings the hook's one object up into frame" not in (
            captured["prompt"])
        assert "object up into frame" not in captured["prompt"]


class TestTheFixedCameraBeat:
    """The lean fix (Kasra's order, Dec 9 2026, later the same
    day): the beat's menu reads the camera setup as it stands
    at generation time. Under a FIXED camera the lean-in is
    off the menu — leaning toward the lens is camera movement,
    and the fixed camera owns framing and every movement — so
    the beat is planned as the gesture toward the camera
    instead, and the conflict the render guard
    (require_camera_setup_directions)
    used to refuse at render time is never written. The guard
    itself stands as the safety net. Under a free camera the
    lean stays on the menu, exactly as the tip wrote it. The
    block's callers pass the setup they resolved for the
    writing — the plan and strategy writers their resolved
    pick (the backdrop's forcing included, resolved by their
    callers), HookSnap its project's standing pick."""

    def test_the_fixed_block_takes_the_lean_off_the_menu(self):
        block = ai_service._visual_beat_rules_block("fixed")
        assert "VISUAL BEAT" in block
        # The offered form is the gesture — the lean is named
        # only as what is off the menu, and no object form
        # stands in either variant (Dec 17 2026 removal).
        assert "gestures toward the camera" in block
        assert "object up into frame" not in block
        assert "she leans in toward the lens" not in block
        assert "off the menu" in block
        assert "FIXED" in block
        # The beat's bounds stand as they stood.
        assert "THIS scene" in block
        assert "THIS hook" in block
        assert "one beat only" in block.lower()
        assert "first seconds only" in block

    def test_the_free_block_keeps_the_lean(self):
        for block in (
            ai_service._visual_beat_rules_block(),
            ai_service._visual_beat_rules_block("handheld"),
        ):
            assert "she leans in toward the lens" in block
            assert "off the menu" not in block

    def test_the_strategy_prompt_under_fixed_drops_the_lean(self, monkeypatch):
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
            hook_seconds=3, energy="bold", camera_setup="fixed",
        ))
        assert "VISUAL BEAT" in captured["prompt"]
        assert "off the menu" in captured["prompt"]
        assert "she leans in toward the lens" not in captured["prompt"]

    def test_the_plan_prompt_under_fixed_drops_the_lean(self, monkeypatch):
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
            captured.setdefault("prompt", prompt)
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
            camera_setup="fixed",
        ))
        assert "VISUAL BEAT" in captured["prompt"]
        assert "off the menu" in captured["prompt"]
        assert "she leans in toward the lens" not in captured["prompt"]

    def test_the_hooksnap_prompt_under_fixed_drops_the_lean(self, monkeypatch):
        captured = {}

        async def fake_chat(**kwargs):
            captured.setdefault("prompt", kwargs.get("prompt", ""))
            if kwargs.get("context") == "Hook line":
                return {
                    "hook_line": "I'm trying to name this tight "
                                 "feeling before it slips away.",
                    "hook_action": "She gestures toward the camera, "
                                   "bringing the notebook up into frame.",
                    "closing_action": "Holds the look.",
                    "location": "A quiet bedroom in the evening",
                }
            return {}

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
        project = {
            "id": "hook-cta-1", "kind": "video", "surface": "hook_cta",
            "duration_seconds": 5, "camera_setup": "fixed",
            "hook_shape": "statement", "location": "",
            "visual_direction": "",
        }
        profile = {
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
        _run(ai_service.generate_hook_line(project, profile))
        assert "ONE deliberate visual beat" in captured["prompt"]
        assert "she leans in toward the lens" not in captured["prompt"]
        assert "no lean toward the lens" in captured["prompt"]
        assert "gestures toward the camera" in captured["prompt"]


class TestTheRenderPromptsCarryTheBeat:
    def test_the_segment_prompt_carries_the_planned_beat(self):
        prompt = _segment()
        # The strategy's hook_action reaches the prompt whole,
        # as the opening's physical score — the planned beat
        # rides in it: the lean-in and the gesture.
        assert "What the person physically does in the opening" in prompt
        assert "leans in toward the lens" in prompt
        assert "snapping up in a quick gesture" in prompt

    def test_the_beat_rides_at_the_catalog_ceiling_too(self):
        for level in ("steady", "lively", "bold"):
            for silent in (False, True):
                prompt = _segment(
                    prompt_budget=4090, energy=level, silent=silent)
                assert len(prompt) <= 4090
                assert "leans in toward the lens" in prompt

    def test_the_single_pass_prompt_carries_the_plans_beat(self):
        plan = {
            "hook_line": "I keep losing the words before they land.",
            "script": "Out loud they stop slipping away from me.",
            "beat_timeline": [
                {"start": 0, "end": 3, "label": "hook",
                 "text": "She leans in toward the lens, mid-word."},
                {"start": 3, "end": 10, "label": "middle",
                 "text": "Out loud they stop slipping away from me."},
            ],
        }
        prompt = gp.build_single_pass_prompt(
            plan=plan, profile={}, template={}, duration=10)
        # The plan's own beat words stand in the timeline (the
        # identity rule neutralizes the pronoun and the fit
        # trims the tail — the beat itself rides whole).
        assert "leans in toward" in prompt
        assert len(prompt) <= 4090

    def test_no_fixed_visual_beat_section_stands(self):
        # The measured give-way, pinned: no render prompt in
        # either builder carries a fixed VISUAL BEAT section —
        # the beat steers through the planned words above, and
        # the standing guarantees the section would have broken
        # (the verbatim starting shot, the backdrop lock's full
        # form, a realistic plan's script) all stand.
        assert "VISUAL BEAT" not in _segment()
        assert "VISUAL BEAT" not in _segment(prompt_budget=4096)
        assert "VISUAL BEAT" not in _segment(prompt_budget=4090)
        single = gp._assemble_single_pass_prompt(
            {"hook_line": "I keep losing the words."},
            {}, {}, 10, "full", False)
        assert "VISUAL BEAT" not in single
        t1 = gp._PROMPT_CONDENSED.set(True)
        t2 = gp._PROMPT_TIGHTEST.set(True)
        try:
            tightest = gp._assemble_prompt(
                dict(STRATEGY), {}, {}, 10, {}, {"hook_seconds": 3})
        finally:
            gp._PROMPT_TIGHTEST.reset(t2)
            gp._PROMPT_CONDENSED.reset(t1)
        assert "VISUAL BEAT" not in tightest
        assert "leans in toward the lens" in tightest
