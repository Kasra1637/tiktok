"""
HookSnap render fidelity (Kasra's bug report, Nov 30 2026): a fresh
render of the hook "Heavy chest. Tonight. I'm racing for a name
before it fades." faulted three ways against its own picks — the
wardrobe pick was "Soft sage crewneck" (a soft GREEN crewneck) and
the render wore BLACK; a phone stood visible in the presenter's
hand while the view itself is her phone camera; and the first
frame was blurry and close, the camera then pulling back to the
distance it should have started at.

The claims under test:

  * The selected wardrobe reaches the model as an explicit hard
    requirement — its name and colour words verbatim, stated as
    what she wears, exactly this and no other clothing or colour —
    at every fit tier, talking and silent. It is the only clothing
    the prompt names.
  * The moving element can never be a phone or a camera: the
    clause now excludes devices and held objects outright.
  * The no-phone guard carries its reason — the camera view IS
    the phone she records with, so no phone can ever be visible
    in frame and her hands hold no phone — and no passage in the
    prompt directs a hand to move a phone toward her face.
  * The take starts at the further distance, sharp and in focus
    from the first frame, at the rolled opening angle, with at
    most one slight, soft move closer ending at a comfortable
    distance: no pull-back, no zoom ramp, no focus ramp, never
    a tight face-filling end. (This supersedes the land-close
    half of ADR 0323 on this surface; opening wide — at the
    distance — stands.)
  * Create prompts carry none of the new statements and build
    exactly as they built before.
"""
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import generation_planning as gp

PLACE = "A tidy desk with a notebook"
WARDROBE = "Soft sage crewneck"

HOOK_STRATEGY = {
    "hook_concept": "I'm trying to journal tonight and I keep stalling.",
    "hook_promise": "",
    "strategy_summary": "",
    "audience_problem": "",
    "segments": [
        {
            "index": 0, "role": "hook", "seconds": 4,
            "goal": "Open on the goal",
            "script": "I'm trying to name this tight feeling before it slips away.",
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
        "wardrobe": WARDROBE,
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
            "script": "I'm trying to name this tight feeling before it slips away.",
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
        "wardrobe": WARDROBE,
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


def _create_prompt(budget=6800, silent=False):
    plan = {"hook_seconds": 4, "location": PLACE, "duration_seconds": 5,
            "camera_setup": "handheld"}
    return gp.build_segment_prompt(
        strategy=HOOK_STRATEGY, profile={"brand_name": "Vocolens"},
        template={}, duration=5, plan=plan, prompt_budget=budget,
        silent=silent)


# ------------------------------------------------------- wardrobe

class TestTheWardrobeIsExact:
    def test_the_standard_tier_states_the_wardrobe_as_a_hard_requirement(self):
        """The pick stands as its own requirement sentence — name
        and colour words verbatim, the colour named is the colour
        worn, exactly this outfit and no other — beside the scene
        lock's own wardrobe line. It is the only clothing named."""
        prompt = _hook_prompt(6800)
        assert "THE WARDROBE IS EXACT" in prompt
        assert f"she wears {WARDROBE}" in prompt
        assert "colour words are literal" in prompt
        assert "no different garment, no different colour" in prompt
        assert "no default outfit" in prompt
        # The lock's line plus this statement: the pick is named
        # exactly twice, and no other clothing is named anywhere.
        assert prompt.count(WARDROBE) == 2

    def test_the_condensed_tier_carries_the_condensed_statement(self):
        """The tight tier carries the statement's condensed form,
        whole — the full form's header is not what a tight prompt
        pays for. The statement is clipped absolute, so the pick
        itself stands whole at this tier even where the fit walk
        squeezes the scene lock's own copy of it."""
        prompt = _hook_prompt(4090)
        assert "Wardrobe, exact" in prompt
        assert f"she wears {WARDROBE}" in prompt
        assert "This outfit only" in prompt
        assert "THE WARDROBE IS EXACT" not in prompt
        assert prompt.count(WARDROBE) >= 1

    def test_the_statement_survives_the_silent_variant(self):
        """A silent build restates the performance, never the
        wardrobe: the exact statement stands in both tiers."""
        full = _hook_prompt(6800, silent=True)
        assert "THE WARDROBE IS EXACT" in full
        assert f"she wears {WARDROBE}" in full
        tight = _hook_prompt(4090, silent=True)
        assert "Wardrobe, exact" in tight
        assert f"she wears {WARDROBE}" in tight

    def test_a_saturated_hook_prompt_fits_and_keeps_the_statement(
            self, monkeypatch):
        """The tightest seat of all — saturated, at the ceiling —
        still fits, with the condensed wardrobe statement standing
        whole inside it."""
        monkeypatch.setattr(
            gp, "pick_hook_opening_angle", lambda: "straight-on")
        prompt = _hook_prompt(4090, strategy=SATURATED_HOOK_STRATEGY)
        assert len(prompt) <= 4090
        assert "Wardrobe, exact" in prompt
        assert f"she wears {WARDROBE}" in prompt
        silent = _hook_prompt(
            4090, strategy=SATURATED_HOOK_STRATEGY, silent=True)
        assert len(silent) <= 4090
        assert "Wardrobe, exact" in silent

    def test_a_create_prompt_carries_no_wardrobe_statement(self):
        """The statement is the hook surface's alone: a Create
        prompt with the same scene carries the lock's wardrobe
        line and nothing more, and builds as it built before."""
        for budget in (6800, 4090):
            prompt = _create_prompt(budget)
            assert "THE WARDROBE IS EXACT" not in prompt
            assert "Wardrobe, exact" not in prompt
            assert prompt.count(WARDROBE) == 1
        assert _create_prompt() == _create_prompt()


# ---------------------------------------------------------- phone

class TestNoPhoneCanAppear:
    def test_the_moving_element_excludes_devices_and_held_objects(self):
        """The moving-element clause closes its own hole: the
        element is part of the place itself — never a held or
        carried object, never a phone, a camera or any device —
        in both forms."""
        for clause in (gp._HOOK_MOVING_ELEMENT,
                       gp._CONDENSED_HOOK_MOVING_ELEMENT):
            assert "never a phone" in clause
            assert "device" in clause
        assert "never a held or carried object" in gp._HOOK_MOVING_ELEMENT
        prompt = _hook_prompt(6800)
        assert "never a phone, a camera or any device" in prompt
        tight = _hook_prompt(4090)
        assert "never a phone, camera or device" in tight

    def test_the_guard_states_its_reason(self):
        """The whole-clip guard now says WHY: the camera view is
        the phone she records with — the lens itself, never an
        object in the frame — so no phone can ever be visible and
        her hands hold no phone."""
        prompt = _hook_prompt(6800)
        assert "the camera IS the phone recording this take" in prompt
        assert "no phone or camera is ever visible" in prompt
        assert "hands hold no phone" in prompt
        assert "never reach toward" in prompt
        silent = _hook_prompt(6800, silent=True)
        assert "no phone or camera is ever visible in frame" in silent
        assert "presenter's hands hold no phone" in silent

    def test_no_passage_directs_a_hand_to_move_a_phone(self):
        """The old hook camera move told the model her hand eases
        the phone toward her face — a direction to render a hand
        and a phone travelling through frame. It is gone at every
        tier, talking and silent, and no passage anywhere in the
        prompt places a phone in her hand."""
        for budget in (6800, 4090):
            for silent in (False, True):
                prompt = _hook_prompt(budget, silent=silent)
                assert "eases the phone" not in prompt
                assert "phone in the presenter's hand" not in prompt
                assert "phone in their hand" not in prompt
                assert "phone in hand" not in prompt


# -------------------------------------------------------- framing

class TestSharpStartAtDistance:
    def test_the_hook_move_starts_far_with_one_soft_move_at_most(self):
        """The hook's camera move starts at the further distance,
        sharp, and allows at most one slight, soft move closer
        ending at a comfortable distance (Kasra's softening,
        Nov 30 2026) — no pull-back, no zoom ramp, no focus ramp,
        never a tight face-filling end — in both forms, talking
        and silent."""
        full = gp.camera_move_section(
            HOOK_STRATEGY, hook_surface=True)
        assert "START AT THE FURTHER DISTANCE" in full
        assert "At most one move closer: slight and soft" in full
        assert "ending at a comfortable distance" in full
        assert "her face never filling the frame" in full
        assert "No pull-back, no zoom ramp, no focus ramp" in full
        assert "ending tight in her face" in full
        assert "landing" not in full.lower()
        assert "eases the phone" not in full
        silent = gp.camera_move_section(
            HOOK_STRATEGY, hook_surface=True, silent=True)
        assert "START AT THE FURTHER DISTANCE" in silent
        assert "At most one move closer: slight and soft" in silent
        assert "No pull-back, no zoom ramp, no focus ramp" in silent
        condensed = gp.camera_move_section(
            HOOK_STRATEGY, condensed=True, hook_surface=True)
        assert "At most one slight, soft move closer" in condensed
        assert "comfortable distance" in condensed
        assert "never face-filling" in condensed
        assert "no focus ramp" in condensed
        assert "landing" not in condensed.lower()

    def test_the_starting_shot_opens_sharp(self):
        """The rolled starting shot states the focus rule with
        the distance: sharp and in focus from the very first
        frame — no soft or blurry opening, no focus ramp — at
        both tiers. Create's shared framing carries none of it."""
        for budget in (6800, 4090):
            prompt = _hook_prompt(budget)
            assert "Sharp and in focus from the very first frame" in prompt
            assert "no soft or blurry opening" in prompt
            # The distance it starts at is the angle round's own.
            assert "about a metre and a half away" in prompt
        create = _create_prompt()
        assert "Sharp and in focus from the very first frame" not in create
        assert "no soft or blurry opening" not in create

    def test_the_opening_angle_and_background_still_stand(self):
        """The fixes do not regress the angle round: the prompt
        still opens on a rolled angle over the exact named place,
        and the saturated build still fits."""
        prompt = _hook_prompt(6800)
        assert "The opening:" in prompt
        assert "THE PLACE MUST BE IN FRAME" in prompt
        assert f"belongs to {PLACE}, and to no other place" in prompt
