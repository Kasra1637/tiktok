"""
HookSnap's one moving element (Kasra's order, Nov 29 2026): the
selected location brings ONE dynamic moving element into the frame
— one small element of the place itself in gentle motion — so the
place feels filmed, not built.

The claims under test:

  * The HookSnap segment prompt carries the moving-element clause
    naming the EXACT selected place, in its full form at the
    standard tier and its condensed form at the tight tier. The
    video model picks the element from the place itself: the
    clause names no element and no catalogue, and the founder
    selects nothing — no toggle, field or UI stands behind it.
  * Exactly one element is asked for, in the clause's own wording
    — one element only, subtle and secondary, never competing
    with the presenter.
  * The clause is the HookSnap surface's alone: Create prompts
    carry none of it and build exactly as they built before.
  * The clause survives the silent-performance variant at both
    tiers.
  * The fully assembled HookSnap prompt still fits HeyGen's
    4,090 ceiling, saturated strategy included, talking and
    silent alike.
"""
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import generation_planning as gp

PLACE = "A tidy desk with a notebook"

HOOK_STRATEGY = {
    "hook_concept": "I'm trying to journal tonight and I keep stalling.",
    "hook_promise": "",
    "strategy_summary": "",
    "audience_problem": "",
    "segments": [
        {
            "index": 0, "role": "hook", "seconds": 4,
            "goal": "Open on the goal",
            "script": "I'm trying to journal tonight and I keep stalling.",
            "action": "Hand already moving, pen scratching across the notebook page.",
        },
        {
            "index": 1, "role": "middle", "seconds": 1,
            "goal": "Hold the moment for the demo",
            "script": "",
            "action": "Looks up from the page, pen still in hand.",
        },
    ],
    "scene": {
        "location": PLACE,
        "camera_angle": "", "framing": "", "lighting": "",
        "visual_style": "", "character_positioning": "",
        "wardrobe": "Comfortable cream knit top",
        "props": "", "color_palette": "",
    },
    "camera_setup": "handheld",
    "camera_beat": {"direction": "left", "gesture": "a small relieved smile"},
}

SATURATED_HOOK_STRATEGY = {
    "hook_concept": (
        "I'm trying to clear my head before bed but the thoughts keep "
        "racing and I keep losing the thread of everything that happened "
        "today, again."),
    "hook_promise": "A calmer head before sleep tonight",
    "hook_action": (
        "She jerks upright in her chair, both hands flying up as the "
        "thought lands, then grabs the notebook and starts writing "
        "fast, pen scratching across the page while she shakes her "
        "head at how loud her own head is tonight, again and again, "
        "underlining the same word twice before she catches herself."),
    "hook_dialogue": "Delivered fast and tired, half laughing at herself.",
    "strategy_summary": (
        "A tired founder at the desk at night, racing her own thoughts "
        "onto the page before they scatter."),
    "audience_problem": "Thoughts race at night and nothing holds them.",
    "segments": [
        {
            "index": 0, "role": "hook", "seconds": 4,
            "goal": "Open on the goal: name the racing head before bed",
            "script": "I'm trying to journal tonight and I keep stalling.",
            "action": (
                "Hand already moving, pen scratching across the notebook "
                "page, shoulders up around her ears with the effort of "
                "holding the thought still."),
        },
        {
            "index": 1, "role": "middle", "seconds": 1,
            "goal": "Hold the moment for the demo",
            "script": "",
            "action": "Looks up from the page, pen still in hand, and breathes out.",
        },
    ],
    "scene": {
        "location": PLACE,
        "camera_angle": "", "framing": "", "lighting": "",
        "visual_style": "",
        "character_positioning": (
            "Waist-up, hands and body in frame; the opening is the "
            "physical action, never face-only."),
        "wardrobe": "Comfortable cream knit top",
        "props": "A notebook and a pen on the desk",
        "color_palette": "",
    },
    "camera_setup": "handheld",
    "camera_beat": {"direction": "left", "gesture": "a small relieved smile"},
}


def _hook_prompt(budget=6800, strategy=None, silent=False, **plan_extra):
    plan = {
        "surface": "hook_cta",
        "hook_seconds": 4,
        "location": PLACE,
        "duration_seconds": 5,
        "camera_setup": "handheld",
    }
    plan.update(plan_extra)
    return gp.build_segment_prompt(
        strategy=strategy or HOOK_STRATEGY,
        profile={"brand_name": "Vocolens"}, template={}, duration=5,
        plan=plan, prompt_budget=budget, silent=silent)


def _create_prompt(budget=6800):
    plan = {"hook_seconds": 4, "location": PLACE, "duration_seconds": 5,
            "camera_setup": "handheld"}
    return gp.build_segment_prompt(
        strategy=HOOK_STRATEGY, profile={"brand_name": "Vocolens"},
        template={}, duration=5, plan=plan, prompt_budget=budget)


# ------------------------------------------------------- the clause

class TestTheMovingElementClause:
    def test_the_standard_tier_carries_the_clause_naming_the_place(self):
        """The full form stands in the standard-tier prompt with
        the exact selected place formatted into it — the element
        belongs to that place, and to no other place."""
        prompt = _hook_prompt(6800)
        assert "ONE MOVING ELEMENT" in prompt
        assert f"belongs to {PLACE}, and to no other place" in prompt
        assert "in gentle, natural motion for the whole take" in prompt
        assert "picked from the place itself" in prompt

    def test_the_condensed_tier_carries_the_condensed_clause(self):
        """The tight tier carries the clause's condensed form,
        still naming the exact place — the full form's header is
        not what a tight prompt pays for."""
        prompt = _hook_prompt(4090)
        assert (
            f"the one thing of {PLACE} that would move here "
            "is in gentle motion for the whole take" in prompt)
        assert "ONE MOVING ELEMENT" not in prompt

    def test_exactly_one_element_is_asked_for(self):
        """The clause's own wording asks for one element only, in
        both forms, and the clause itself stands once in the
        prompt — no second moving-element ask rides along."""
        full = _hook_prompt(6800)
        assert full.count("ONE MOVING ELEMENT") == 1
        assert "One element only" in full
        assert "never competes with the presenter" in full
        tight = _hook_prompt(4090)
        assert tight.lower().count("moving element") == 1
        assert "one only, subtle and secondary" in tight

    def test_the_clause_names_no_element_and_no_catalogue(self):
        """The model picks the element from the place itself: the
        clause text carries no candidate element of its own — no
        steam, no leaves, no water — so nothing is hardcoded to a
        place or an app."""
        for clause in (gp._HOOK_MOVING_ELEMENT,
                       gp._CONDENSED_HOOK_MOVING_ELEMENT):
            lowered = clause.lower()
            for candidate in ("steam", "leaf", "leaves", "water",
                              "curtain", "candle", "rain"):
                assert candidate not in lowered


# ---------------------------------------------------- HookSnap only

class TestHookSnapOnly:
    def test_a_create_prompt_carries_no_moving_element_clause(self):
        """The clause is the hook surface's alone: a Create prompt
        with the same location carries none of its wording, at
        either tier, and builds deterministically as it did."""
        for budget in (6800, 4090):
            prompt = _create_prompt(budget)
            assert "moving element" not in prompt.lower()
            assert "MOVING ELEMENT" not in prompt
            assert "the place's own" not in prompt
        assert _create_prompt() == _create_prompt()


# --------------------------------------------------------- silent

class TestTheSilentVariant:
    def test_the_clause_survives_the_silent_variant(self):
        """A silent HookSnap build restates the performance as
        acting, but the place still brings its one moving element:
        the clause stands in both tiers, naming the place."""
        full = _hook_prompt(6800, silent=True)
        assert f"belongs to {PLACE}, and to no other place" in full
        tight = _hook_prompt(4090, silent=True)
        assert (
            f"the one thing of {PLACE} that would move here" in tight)


# --------------------------------------------------------- ceiling

class TestTheCeilingHolds:
    def test_a_saturated_hook_prompt_fits_and_keeps_the_clause(
            self, monkeypatch):
        """The fully assembled saturated HookSnap prompt — angle,
        named setting, scene motion and the moving element
        included — fits HeyGen's 4,090 ceiling, with the
        condensed clause standing whole inside it."""
        monkeypatch.setattr(
            gp, "pick_hook_opening_angle", lambda: "straight-on")
        prompt = _hook_prompt(4090, strategy=SATURATED_HOOK_STRATEGY)
        assert len(prompt) <= 4090
        assert (
            f"the one thing of {PLACE} that would move here" in prompt)

    def test_a_saturated_silent_hook_prompt_fits(self, monkeypatch):
        """The tightest seat of all — saturated, silent, at the
        ceiling — still fits, clause included."""
        monkeypatch.setattr(
            gp, "pick_hook_opening_angle", lambda: "straight-on")
        prompt = _hook_prompt(
            4090, strategy=SATURATED_HOOK_STRATEGY, silent=True)
        assert len(prompt) <= 4090
        assert (
            f"the one thing of {PLACE} that would move here" in prompt)
