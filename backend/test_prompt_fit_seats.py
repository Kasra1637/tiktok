"""The second prompt refit (Dec 11 2026, later the same day).

The first refit (test_prompt_refit.py) priced the silent
restatement and measured the tightest floors on fixtures whose
builds carried no assets, a brand-name-only profile and empty
brief fields. Hours after it shipped, a live HookSnap render
was refused at 4,416 characters [request_id=d2972c8a3fee]: a
realistic build — silent, sacred, hook surface, a presenter
photo attached, a full brief, a full scene lock, template
structures, a camera-beat gesture and the profile's must-not
list — assembles a tightest-tier residue of ~4,650, because
whole seats stand on every live render and in NO floor and NO
fixture: the person anchor (+281 over the walk's model), the
must-not section (+285 at four items, up to ~449 at the
assembler's own 8x30 cap), the hook's sacred words and their
labels (+~290), the framing baseline mispriced by 184, the
WHERE line's place carrier (+87), the template structure
labels (+54) and the gesture's excess (+25).

The structural close pinned here: the fit's tightest walk now
MEASURES each build's seat extra from its own bottomed-out
assembly and tops the tier's floor up with the excess, so no
seat can go unpriced again (the standing walks keep their
analytic floors — priced there, the measured floor shrank
ordinary builds' opening scales and their first fitting
assemblies came back clipped to stubs); the fattest seats
carry tightest forms of their own; the WHERE line gives way
at the tightest tier (the place stands in the lock and both
scenery statements there); and the genuinely unbounded texts
are bounded at their source — the story's screen text (200),
the final beat's ending (120), the place (120: one dealt
line, riding three carriers) and the moment (150: one dealt
line). The guarantee envelope is the write-path working
maxima: every axis at once below, each seat at the size the
app's own write paths produce (the hook script bound to the
hook line by bind_spoken_words; picks single lines). The one
stack still outside it is the assembler's outer safety clips
all maxed at once — a 200-char hook line beside a DISTINCT
160-char hook script the spoken binder never lets stand —
which no write path reaches, as it lay outside the first
refit's envelope too; the single-seat corners at the clips
are pinned individually below.
"""

import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import generation_planning as gp

F = ("Detailed, specific direction that keeps elaborating the moment "
     "with concrete physical and emotional detail. ")

PLACE = "A small apartment living room beside a tall window with plants"
WARDROBE = "Women's dark jeans, a soft white tee and a cream cardigan over it"
MOMENT = "My inbox is full and the reply I owe keeps glowing unsent on the screen"
HOOK_LINE = "Racing thoughts out loud before they fade, am I losing them?"
SCRIPT = ("It sits there unnamed while the afternoon slides by "
          "and the list grows longer.")
GESTURE = "the free hand rises, palm open, then settles flat over the heart"

PROFILE = {
    "brand_name": "Vocolens",
    "must_not_show": [
        "medical advice claims", "a diagnosis on screen",
        "therapy promises", "before and after results",
        "a cure for anything", "clinical settings",
        "medication bottles", "hospital corridors",
    ],
}
ASSETS = [{"kind": "character_reference", "name": "Maya presenter photo"}]
TEMPLATE = {"opening_structure": F, "middle_structure": F, "hook_seconds": 3}


def _strategy(place=PLACE, wardrobe=WARDROBE, moment=MOMENT,
              line=HOOK_LINE, script=SCRIPT, gesture=GESTURE,
              camera="handheld"):
    return {
        "hook_line": line, "hook_concept": F * 2, "hook_action": F,
        "hook_dialogue": F,
        "hook_promise": "A way to catch it in one quiet minute",
        "strategy_summary": F * 3, "audience_problem": F * 2,
        "primary_feature": F * 2, "desired_outcome": F * 2,
        "mechanism_beat": F * 3, "payoff_beat": F * 3,
        "differentiation_beat": F * 3,
        "emotional_triggers": [F] * 4, "messaging_pillars": [F * 2] * 4,
        "segments": [
            {"role": "hook", "goal": F * 2, "script": line, "action": F},
            {"role": "middle", "goal": F * 2, "script": script,
             "action": F * 2},
        ],
        "scene": {"location": place, "lighting": F, "visual_style": F,
                  "character_positioning": F, "wardrobe": wardrobe,
                  "moment": moment, "props": F, "color_palette": F},
        "performance": {"movement": F * 2, "voice_delivery": F},
        "camera_setup": camera,
        "camera_beat": {"direction": "right", "gesture": gesture},
        "final_beat": "",
        "story": {
            "logline": F, "protagonist": F, "want": F, "obstacle": F,
            "turning_point": F, "ending": F, "screen_text": F,
        },
    }


def _hook_plan(**extra):
    plan = {"surface": "hook_cta", "hook_seconds": 3, "location": PLACE,
            "camera_setup": "handheld", "duration_seconds": 5}
    plan.update(extra)
    return plan


def _build(strategy=None, plan=None, silent=True, energy="lively",
           budget=4090):
    return gp.build_segment_prompt(
        strategy=strategy if strategy is not None else _strategy(),
        profile=PROFILE, template=TEMPLATE, duration=5,
        assets=ASSETS, plan=plan if plan is not None else _hook_plan(),
        prompt_budget=budget, script_sacred=True, silent=silent,
        energy=energy)


class TestTheLiveOverflowClass:
    """The build shape that produced the live 4,416 refusal:
    silent, sacred, hook surface, presenter photo attached,
    full brief, full lock, must-not list — it returned 4,731
    before this round at one angle roll."""

    @pytest.mark.parametrize("angle", list(gp.HOOK_OPENING_ANGLES))
    def test_the_live_build_fits_at_every_angle(self, monkeypatch, angle):
        monkeypatch.setattr(gp, "pick_hook_opening_angle", lambda: angle)
        prompt = _build()
        assert len(prompt) <= 4090
        # The founder's words survive the fit whole.
        assert HOOK_LINE in prompt
        assert "SILENT PERFORMANCE" in prompt

    def test_the_talking_twin_fits(self, monkeypatch):
        monkeypatch.setattr(
            gp, "pick_hook_opening_angle", lambda: "straight-on")
        prompt = _build(silent=False)
        assert len(prompt) <= 4090
        assert HOOK_LINE in prompt

    @pytest.mark.parametrize("energy", ["steady", "lively", "bold"])
    def test_every_energy_fits(self, monkeypatch, energy):
        monkeypatch.setattr(
            gp, "pick_hook_opening_angle", lambda: "just looked up")
        assert len(_build(energy=energy)) <= 4090


class TestWorstCaseEnumeration:
    """Every reachable axis at once, each at its working
    maximum: surface x camera x backdrop x mode x energy."""

    @pytest.mark.parametrize("surface,camera,backdrop", [
        ("hook_cta", "handheld", False), ("hook_cta", "handheld", True),
        (None, "handheld", False), (None, "fixed", False),
        (None, "fixed", True),
    ])
    @pytest.mark.parametrize("silent", [True, False])
    @pytest.mark.parametrize("energy", ["steady", "lively", "bold"])
    def test_the_grid_fits(self, monkeypatch, surface, camera,
                           backdrop, silent, energy):
        monkeypatch.setattr(
            gp, "pick_hook_opening_angle", lambda: "just looked up")
        plan = {"hook_seconds": 3, "location": PLACE,
                "camera_setup": camera, "duration_seconds": 5}
        if surface:
            plan["surface"] = surface
        if backdrop:
            plan["backdrop_mode"] = "demo"
        prompt = _build(strategy=_strategy(camera=camera), plan=plan,
                        silent=silent, energy=energy)
        assert len(prompt) <= 4090

    @pytest.mark.parametrize("overrides", [
        {"place": "P" * 160}, {"moment": "M" * 200},
        {"wardrobe": "W" * 100}, {"line": "H" * 120},
        {"script": "S" * 160}, {"gesture": "G" * 90},
    ])
    def test_each_safety_clip_corner_fits_alone(self, monkeypatch,
                                                  overrides):
        """One seat at the assembler's outer safety clip, the
        rest of the live build at its working maximum."""
        monkeypatch.setattr(
            gp, "pick_hook_opening_angle", lambda: "just looked up")
        kwargs = {"place": PLACE, "wardrobe": WARDROBE, "moment": MOMENT,
                  "line": HOOK_LINE, "script": SCRIPT, "gesture": GESTURE}
        kwargs.update(overrides)
        plan = _hook_plan(location=kwargs["place"])
        prompt = _build(strategy=_strategy(**kwargs), plan=plan)
        assert len(prompt) <= 4090


class TestSinglePassSeats:
    """The Create builder's own unpriced seats: a saturated
    plan carrying the presenter photo and the must-not list."""

    def _plan(self):
        return {
            "hook_line": F, "script": F * 4, "visual_direction": F,
            "voice_direction": F, "tone": F, "hook_seconds": 3,
            "camera_setup": "handheld",
            "beat_timeline": [
                {"start": i, "end": i + 1, "label": "beat", "text": F}
                for i in range(10)],
            "assets": ASSETS,
        }

    @pytest.mark.parametrize("silent", [True, False])
    @pytest.mark.parametrize("energy", ["steady", "lively", "bold"])
    def test_the_saturated_plan_fits(self, silent, energy):
        prompt = gp.build_single_pass_prompt(
            plan=self._plan(), profile=PROFILE,
            template={"visual_style": F, "middle_structure": F,
                      "hook_seconds": 3},
            duration=15, segment="full", is_extension=False,
            prompt_budget=4090, script_sacred=True, silent=silent,
            energy=energy)
        assert len(prompt) <= 4090


class TestSourceBounds:
    """The two genuinely unbounded brief texts are bounded at
    their source, with the app's standing field pattern."""

    def test_the_story_screen_text_is_bounded(self):
        section = gp.story_brief_section(
            {"story": {"screen_text": "X" * 400}})
        assert "X" * 201 not in section
        assert len(section) <= 200 + len("On-screen text: . ")

    def test_the_final_beat_ending_is_bounded(self, monkeypatch):
        monkeypatch.setattr(
            gp, "pick_hook_opening_angle", lambda: "straight-on")
        strategy = _strategy()
        strategy["final_beat"] = "E" * 300
        prompt = _build(strategy=strategy)
        assert "E" * 121 not in prompt
        assert len(prompt) <= 4090


class TestTheFloorsStillMeasureTheEmptyBuilds:
    """The tightest constants still equal the builds they were
    measured on — the seat pricing tops them up per build, it
    does not replace them."""

    def test_the_segment_constants(self):
        empty = dict(profile={}, template={}, duration=10, assets=[],
                     plan={"hook_seconds": 3})
        handheld = gp.build_segment_prompt(
            strategy={}, prompt_budget=2000, **empty)
        fixed = gp.build_segment_prompt(
            strategy={"camera_setup": "fixed"}, prompt_budget=2000,
            **empty)
        assert len(handheld) == gp.TIGHTEST_PROMPT_FLOOR
        assert len(fixed) == gp.FIXED_TIGHTEST_PROMPT_FLOOR
