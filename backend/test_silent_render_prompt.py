"""The silent render's prompt: the performance restated as acting.

Kasra's report (Nov 28 2026), from his own HookSnap renders: with Voice
set to "Character stays silent", the rendered video's physical behavior
did not match the hook line — for "My chest tight after lunch, why
can't I name it before fading?" a talking render showed her holding her
chest and the silent render did not — and in that same silent render
she picked up a phone and started filming herself, which a HookSnap
clip must never do: she is already recording a selfie, and the camera
already is her phone.

The cause, traced in the code: the render prompt builders never learned
the render's voice mode. They assembled the talking prompt verbatim —
the line framed as spoken on camera, the beats framed as her speaking
from the first frame — and the submit path appended one block at the
very tail saying she does not speak while the gestures still happen.
The performance was never restated in silent terms, so the model
dropped the behavior that was hanging on the speech and improvised;
the improvisation produced the phone grab, which the prompt's only
phone rule could not prevent because that rule guarded the final beat
alone.

These pins hold the fix: the builders take the resolved mode, a silent
prompt frames the line as the moment being lived and acted, the
physical score stands whole, the clip carries the no-phone rule for
its whole length (in the silent performance section, and — the flagged
spillover — in the selfie final beat's guard, widened from the final
beat to the whole clip on the talking path too, Kasra's rule being
absolute for a selfie), and a talking prompt is the prompt it always
was apart from that widening.
"""
import copy

import pytest

import generation_planning as gp


@pytest.fixture(autouse=True)
def _fixed_opening_angle(monkeypatch):
    """This file pins the silent/talking wording, not the opening
    angle: since Nov 29 2026 every HookSnap build rolls its opening
    angle per generation, which varies the framed shot's length and
    with it the fit scale these wording pins are measured against.
    The roll is pinned to the shortest framing so the wording stands
    or falls on its own; the angle itself is pinned in
    test_hook_opening_angle.py."""
    monkeypatch.setattr(
        gp, "pick_hook_opening_angle", lambda: "straight-on")


HOOK_LINE = "My chest tight after lunch, why can't I name it before fading?"
CHEST_ACTION = (
    "One hand presses flat over the chest, fingers spread, as the "
    "breath catches; the shoulders rise and hold."
)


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


def _hook_prompt(budget, silent, **plan_extra):
    return gp.build_segment_prompt(
        strategy=_hook_strategy(), profile={"brand_name": "Vocolens"},
        template={}, duration=5, plan=_hook_plan(**plan_extra),
        prompt_budget=budget, silent=silent)


class TestSilentHookPrompt:
    def test_the_performance_is_stated_as_acting(self):
        """The silent prompt carries the performance itself, up front:
        the words are the moment being lived, and the feeling they
        name is acted through gesture, posture and expression."""
        # The roomy budget is 7,600 since Dec 9 2026: the Energy
        # section grew the hook build's fixed text by ~390 chars
        # at the full tier, and 6,800 already stood within ~100
        # chars of saturation for these builds — at 6,800 the fit
        # loop now rightly drops a tier, and this pin judges the
        # FULL forms standing whole.
        prompt = _hook_prompt(7600, silent=True)
        assert "SILENT PERFORMANCE" in prompt
        assert "does not speak" in prompt
        assert "no lip movement" in prompt
        assert "mouth stays closed and still" in prompt
        assert "moment being lived" in prompt
        assert "gesture, posture and expression" in prompt

    def test_the_physical_score_stands_whole(self):
        """The behavior the talking render performs is the behavior
        the silent render is directed to perform: the chest gesture
        from Kasra's example reaches the silent prompt verbatim, and
        the hook surface's standing physical direction stands."""
        prompt = _hook_prompt(7600, silent=True)
        assert "presses flat over the chest" in prompt
        assert "FOR THIS HOOK, THE OPENING IS PHYSICAL" in prompt
        assert "THE SCENE STAYS ALIVE" in prompt

    def test_the_line_is_never_framed_as_spoken(self):
        """No carrier of the talking framing survives into a silent
        prompt, in the full form or in the condensed form HeyGen's
        4,090 ceiling actually renders with."""
        for budget in (6800, 4090):
            prompt = _hook_prompt(budget, silent=True)
            assert "The spoken hook line" not in prompt
            assert "delivered on camera" not in prompt
            assert "spoken, performed naturally" not in prompt
            assert "already speaking" not in prompt
            assert "voice already speaking" not in prompt
            assert "presenter's spoken voice" not in prompt
            assert "does not speak" in prompt

    def test_the_phone_is_banned_for_the_whole_clip(self):
        """The silent performance carries the rule for the clip's
        whole length, in Kasra's terms: she never picks one up,
        because the take is already a selfie."""
        for budget in (6800, 4090):
            prompt = _hook_prompt(budget, silent=True)
            assert "never picks up, holds, raises or films with a phone" in prompt
            assert "already a selfie" in prompt

    def test_a_silent_hook_prompt_fits_the_heygen_ceiling(self):
        """The 4,090 fit guarantee (ADR 0327) covers the silent
        restatement the same way it covers the talking prompt."""
        prompt = _hook_prompt(4090, silent=True)
        assert len(prompt) <= 4090

    def test_a_saturated_silent_hook_prompt_still_fits(self):
        """A strategy saturated in every field squeezes to the same
        ceiling in silent mode: the restatement is fixed text the fit
        accounts for, not an appendage priced outside it."""
        strategy = _hook_strategy()
        filler = "Detailed direction that keeps elaborating the moment. " * 12
        strategy["hook_action"] = filler
        strategy["hook_concept"] = filler
        strategy["strategy_summary"] = filler
        for section in strategy["segments"]:
            section["goal"] = filler
            section["action"] = filler
        strategy["performance"]["movement"] = filler
        prompt = gp.build_segment_prompt(
            strategy=strategy, profile={"brand_name": "Vocolens"},
            template={}, duration=5, plan=_hook_plan(),
            prompt_budget=4090, script_sacred=True, silent=True)
        assert len(prompt) <= 4090
        assert "SILENT PERFORMANCE" in prompt


class TestTalkingHookPromptStands:
    def test_the_talking_prompt_keeps_its_framing(self):
        """The talking path is untouched apart from the widened phone
        guard: the line is spoken on camera, the voice starts with
        the first frame, and no silence direction appears."""
        # Roomy budget 7,600 since Dec 9 2026 — see the silent
        # acting pin above: the Energy section's fixed text leaves
        # 6,800 too tight for the hook line to stand whole.
        prompt = _hook_prompt(7600, silent=False)
        assert f'The spoken hook line, delivered on camera: "{HOOK_LINE}"' in prompt
        assert "already speaking" in prompt
        assert "SILENT PERFORMANCE" not in prompt
        assert "does not speak" not in prompt

    def test_the_default_build_is_the_talking_build(self):
        """A caller that passes no mode gets exactly the build the
        explicit talking mode gets: silence is opt-in, never a leak
        from a neighbouring render."""
        default = gp.build_segment_prompt(
            strategy=_hook_strategy(), profile={"brand_name": "Vocolens"},
            template={}, duration=5, plan=_hook_plan(), prompt_budget=6800)
        explicit = _hook_prompt(6800, silent=False)
        assert default == explicit
        _hook_prompt(6800, silent=True)
        assert gp._PROMPT_SILENT.get() is False
        after = gp.build_segment_prompt(
            strategy=_hook_strategy(), profile={"brand_name": "Vocolens"},
            template={}, duration=5, plan=_hook_plan(), prompt_budget=6800)
        assert after == default

    def test_the_phone_guard_now_covers_the_whole_clip(self):
        """The flagged spillover of the silent fix (Kasra's order,
        Nov 28 2026): the selfie final beat's guard guarded the last
        1-2 seconds alone; in the shared builder it now states the
        rule for the whole clip, so a talking selfie render carries
        it too. Kasra's rule is absolute for a selfie — the camera
        is the phone — and the final beat was simply its last carrier."""
        for budget in (6800, 4090):
            prompt = _hook_prompt(budget, silent=False)
            assert "for the whole clip" in prompt
            assert "never reach toward" in prompt
            assert "second free hand" in prompt


class TestSilentCreateSurface:
    def test_a_silent_create_prompt_is_restated_too(self):
        """The mode rides the shared builder, not the surface: a
        Create render with no hook-surface marker gets the same
        silent restatement and none of the spoken framing."""
        plan = _hook_plan()
        del plan["surface"]
        prompt = gp.build_segment_prompt(
            strategy=_hook_strategy(), profile={"brand_name": "Vocolens"},
            template={}, duration=5, plan=plan, prompt_budget=6800,
            silent=True)
        assert "SILENT PERFORMANCE" in prompt
        assert "delivered on camera" not in prompt
        assert "spoken, performed naturally" not in prompt
        assert "presenter's spoken voice" not in prompt

    def test_a_silent_walking_prompt_never_says_talking(self):
        """The walking starting shot tells a talking render she
        walks "while talking"; a silent one must not carry it."""
        strategy = _hook_strategy()
        strategy["camera_setup"] = "walking"
        plan = _hook_plan()
        del plan["surface"]
        silent = gp.build_segment_prompt(
            strategy=copy.deepcopy(strategy),
            profile={"brand_name": "Vocolens"}, template={}, duration=5,
            plan=plan, prompt_budget=6800, silent=True)
        assert "while talking" not in silent
        talking = gp.build_segment_prompt(
            strategy=strategy, profile={"brand_name": "Vocolens"},
            template={}, duration=5, plan=plan, prompt_budget=6800)
        assert "while talking" in talking


class TestSilentSinglePassPrompt:
    def _plan(self):
        return {
            "hook_line": HOOK_LINE,
            "script": "It sits there unnamed while the afternoon slides by.",
            "visual_direction": "Kitchen table by a window, afternoon light.",
            "voice_direction": "Fast and close, like telling a friend.",
            "camera_setup": "handheld",
            "hook_seconds": 3,
        }

    def test_the_single_pass_silent_prompt_is_restated(self):
        """The no-strategy fallback builder takes the mode as well,
        so the two builders cannot disagree about a silent render."""
        prompt = gp.build_single_pass_prompt(
            plan=self._plan(), profile={"brand_name": "Vocolens"},
            template={}, duration=10, prompt_budget=4090, silent=True)
        assert len(prompt) <= 4090
        assert "SILENT PERFORMANCE" in prompt
        assert "does not speak" in prompt
        assert "already speaking from the first frame" not in prompt
        assert "Spoken script" not in prompt
        assert "presenter's spoken voice" not in prompt
        assert "never picks up, holds, raises or films with a phone" in prompt

    def test_the_single_pass_talking_prompt_stands(self):
        prompt = gp.build_single_pass_prompt(
            plan=self._plan(), profile={"brand_name": "Vocolens"},
            template={}, duration=10, prompt_budget=4090)
        assert "already speaking from the first frame" in prompt
        assert "Spoken script, performed naturally" in prompt
        assert "SILENT PERFORMANCE" not in prompt
