"""The prompt refit (Dec 11 2026, Kasra's order): the silent fit floor.

Kasra's live report: a silent HookSnap submit was refused at the
submit seat — "The video could not be submitted: the assembled
prompt ran to 4382 characters, over the model's 4090 limit.
Nothing was charged" (request b72d8906d1d1). The backstop that
refused it (Bundle F, audit finding 19) was correct; the fault
was the builder's fit accounting, measured in the refit round:

- A silent build's restatement weighs +307 characters over its
  talking twin at the tightest tier, across five passages — the
  performance (+248), the opening (+19), the hook line's label
  (+38), the hook camera move (+20), the audio rule (−18). The
  fit floor priced only the performance swap, at the wrong
  tier's form; the label and camera swaps were priced nowhere.
- The tightest tier — the tier that exists to guarantee the fit
  under the condensed floor — had no floor of its own at all:
  its walk inherited the scale the condensed walk had bottomed
  out at and fitted blind. The silent hook assembly bottomed
  out there at 4,285 characters against the 4,090 ceiling (the
  live case read 4,382 with a wardrobe statement the fixture
  lacked), and the priced condensed floor for the shape
  (4,664) already exceeded the budget, so the correction loop
  broke on its first check with room to spare nowhere.

The refit prices the whole restatement at every tier (performance,
opening and audio in _silent_floor_extra; the label, the camera
move and the tightest final beat in _silent_label_camera_extra),
measures the tightest tier's own floors (TIGHTEST_PROMPT_FLOOR /
FIXED_TIGHTEST_PROMPT_FLOOR, and the single-pass builder's pair),
sizes both builders' tightest walks from those floors, and — at
that tier only — states the silent seats' rules once: the
performance's no-phone rule in one clause, the opening without
the mouth clause the performance heads, the hook line under the
short label, the camera move without the acting restatement, the
final beat carrying its own bans alone. Full and condensed
prompts are what they were; hook generation is untouched; the
submit backstop stands as the guard (its pins live in
test_submit_prompt_backstop.py, unchanged).

These pins hold the outcome: the overflow shape lands under the
ceiling at every angle roll, the assembled length never exceeds
the budget at any standing tier for either voice mode or camera,
and the tightest floors still measure what their constants say.
"""
import copy

import generation_planning as gp

HOOK_LINE = "My chest tight after lunch, why can't I name it before fading?"
CHEST_ACTION = (
    "One hand presses flat over the chest, fingers spread, as the "
    "breath catches; the shoulders rise and hold."
)
FILLER = "Detailed direction that keeps elaborating the moment. " * 12


def _hook_strategy():
    return {
        "hook_line": HOOK_LINE,
        "hook_concept": "Naming the tight feeling in the chest before it fades.",
        "hook_action": CHEST_ACTION,
        "hook_promise": "",
        "strategy_summary": "",
        "audience_problem": "",
        "segments": [
            {
                "index": 0, "role": "hook", "seconds": 3,
                "goal": "Stop the scroll on the unnamed feeling",
                "script": HOOK_LINE,
                "action": CHEST_ACTION,
            },
            {
                "index": 1, "role": "middle", "seconds": 2,
                "goal": "Hold the moment for the demo",
                "script": "It sits there unnamed while the afternoon slides by.",
                "action": "The hand stays on the chest, then drops as "
                          "the shoulders fall.",
            },
        ],
        "scene": {
            "location": "A kitchen table by a window",
            "camera_angle": "", "framing": "", "lighting": "",
            "visual_style": "", "character_positioning": "",
            "wardrobe": "Comfortable cream knit top",
            "moment": "The moment the tightness peaks, just before lunch ends",
            "props": "", "color_palette": "",
        },
        "performance": {"movement": "Small, tense movements; little settles."},
        "camera_setup": "handheld",
    }


def _hook_plan(**extra):
    plan = {
        "surface": "hook_cta",
        "hook_seconds": 3,
        "location": "A kitchen table by a window",
        "duration_seconds": 5,
        "camera_setup": "handheld",
    }
    plan.update(extra)
    return plan


def _saturated_hook_strategy():
    """The overflow fixture: the hook strategy saturated in every
    direction field, with the wardrobe and moment statements
    standing — the shape of Kasra's live 4,382 refusal."""
    strategy = _hook_strategy()
    strategy["hook_action"] = FILLER
    strategy["hook_concept"] = FILLER
    strategy["strategy_summary"] = FILLER
    for section in strategy["segments"]:
        section["goal"] = FILLER
        section["action"] = FILLER
    strategy["performance"]["movement"] = FILLER
    return strategy


def _build(strategy, budget, silent, plan=None):
    return gp.build_segment_prompt(
        strategy=strategy, profile={"brand_name": "Vocolens"},
        template={}, duration=5, plan=plan or _hook_plan(),
        prompt_budget=budget, script_sacred=True, silent=silent)


class TestTheOverflowShapeFits:
    def test_the_saturated_silent_hook_lands_under_the_ceiling(
            self, monkeypatch):
        """The old overflow, rebuilt: before the refit this shape
        bottomed out at the tightest tier over the ceiling (4,285
        measured on the investigation fixture; 4,382 live) and the
        submit backstop refused it. It now lands under 4,090 at
        every opening-angle roll, with the founder's line whole."""
        for angle in gp.HOOK_OPENING_ANGLES:
            monkeypatch.setattr(
                gp, "pick_hook_opening_angle", lambda a=angle: a)
            prompt = _build(_saturated_hook_strategy(), 4090, silent=True)
            assert len(prompt) <= 4090, (
                f"angle {angle}: the saturated silent hook assembled "
                f"{len(prompt)} characters against the 4,090 ceiling — "
                "the submit backstop would refuse this render uncharged"
            )
            assert HOOK_LINE in prompt
            assert "SILENT PERFORMANCE" in prompt

    def test_the_tightest_tier_keeps_the_silent_rules_whole(
            self, monkeypatch):
        """The tightest tier's give comes from stating the rules
        once, never from dropping one: at the tier the saturated
        shape lands on, the performance still carries the closed
        mouth, the moment being lived, and the whole-clip no-phone
        rule in Kasra's own terms."""
        monkeypatch.setattr(
            gp, "pick_hook_opening_angle", lambda: "straight-on")
        prompt = _build(_saturated_hook_strategy(), 4090, silent=True)
        # The tightest performance's own signature: the tier engaged.
        assert "No phone, whole clip:" in prompt
        assert "does not speak" in prompt
        assert "mouth stays closed and still" in prompt
        assert "moment being lived" in prompt
        assert "never picks up, holds, raises or films with a phone" in prompt
        assert "already a selfie" in prompt
        # The final beat keeps its own bans at the tier.
        assert "never reach toward" in prompt
        assert "no second free hand" in prompt


class TestNoTierExceedsItsBudget:
    def test_the_hook_shape_fits_at_every_standing_budget(self, monkeypatch):
        monkeypatch.setattr(
            gp, "pick_hook_opening_angle", lambda: "straight-on")
        for budget in (6800, 4096, 4090):
            for silent in (False, True):
                for camera in ("handheld", "fixed"):
                    strategy = _saturated_hook_strategy()
                    strategy["camera_setup"] = camera
                    prompt = _build(
                        strategy, budget, silent,
                        plan=_hook_plan(camera_setup=camera))
                    assert len(prompt) <= budget, (
                        f"budget {budget}, silent={silent}, camera "
                        f"{camera}: assembled {len(prompt)}"
                    )

    def test_the_verbose_shape_fits_at_every_standing_budget(self):
        big = "w " * 3000
        strategy = {
            "hook_line": big, "hook_concept": big, "hook_action": big,
            "hook_dialogue": big, "hook_promise": big,
            "strategy_summary": big, "audience_problem": big,
            "emotional_triggers": [big] * 6, "messaging_pillars": [big] * 6,
            "primary_feature": big, "desired_outcome": big,
            "differentiation_beat": big,
            "scene": {
                "location": big, "camera_angle": big, "framing": big,
                "lighting": big, "color_palette": big,
            },
            "performance": {"movement": big, "voice_delivery": big},
            "segments": [
                {"role": "hook", "goal": big, "script": big, "action": big},
                {"role": "middle", "goal": big, "script": big, "action": big},
            ],
        }
        template = {
            "opening_structure": big, "middle_structure": big,
            "visual_style": big, "camera_pacing": big, "hook_seconds": 3,
        }
        profile = {"brand_name": "Taskly", "must_not_show": [big] * 10}
        assets = [{"kind": "character_reference", "name": big}]
        for budget in (6800, 4096, 4090):
            for silent in (False, True):
                for camera in ("handheld", "fixed"):
                    s = copy.deepcopy(strategy)
                    s["camera_setup"] = camera
                    prompt = gp.build_segment_prompt(
                        strategy=s, profile=profile, template=template,
                        duration=12, assets=assets,
                        plan={"hook_seconds": 3},
                        prompt_budget=budget, silent=silent)
                    assert len(prompt) <= budget, (
                        f"budget {budget}, silent={silent}, camera "
                        f"{camera}: assembled {len(prompt)}"
                    )


class TestTheTightestFloorsMeasureTrue:
    def test_the_segment_tightest_floors_match_their_constants(self):
        """Measured the way the full and condensed pairs are: an
        empty build driven to the tier returns the tier's own
        assembly, and its length is the constant. Drift here means
        the tightest walk sizes its step from a floor that is not
        the tier's text, and the fit guarantee rests on decay
        alone again."""
        empty = dict(profile={}, template={}, duration=10,
                     assets={}, plan={"hook_seconds": 3})
        handheld = gp.build_segment_prompt(
            strategy={}, prompt_budget=2000, **empty)
        fixed = gp.build_segment_prompt(
            strategy={"camera_setup": "fixed"}, prompt_budget=2000, **empty)
        assert len(handheld) == gp.TIGHTEST_PROMPT_FLOOR
        assert len(fixed) == gp.FIXED_TIGHTEST_PROMPT_FLOOR
        assert gp.TIGHTEST_PROMPT_FLOOR < gp.CONDENSED_PROMPT_FLOOR

    def test_the_single_pass_tightest_floor_matches_its_constants(self):
        empty = dict(profile={}, template={}, duration=10,
                     segment="full", is_extension=False)
        talking = gp.build_single_pass_prompt(
            plan={}, prompt_budget=2000, **empty)
        silent = gp.build_single_pass_prompt(
            plan={}, prompt_budget=2000, silent=True, **empty)
        assert len(talking) == gp.SINGLE_PASS_TIGHTEST_PROMPT_FLOOR
        assert (
            len(silent) - len(talking)
            == gp._SINGLE_PASS_TIGHTEST_SILENT_EXTRA
        )
