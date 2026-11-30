"""
Start at the distance, one soft move at most (ADR 0323 as
superseded in part by Kasra's orders, Nov 30 2026).

A Hook + CTA hook must OPEN wide — camera further from her face,
waist-up, the place visible around her, even on a handheld
selfie — that half of ADR 0323 stands. The landing-close half is
gone: Kasra's fresh render started tight and blurry and drifted
to the distance it should have opened at, and his order is that
the take STARTS at the further distance, sharp, with at most
one slight, soft move closer ending at a comfortable distance —
no pull-back, no zoom ramp, no focus ramp, never a tight
face-filling end. The shared
selfie hold ("hold that framing, no push in") is Create Video's
framing and must not change: the hook surface swaps it for its
own camera move, in both budget modes, and only there.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import generation_planning as gp


def _strategy(camera_setup="handheld"):
    return {
        "camera_setup": camera_setup,
        "camera_beat": {"direction": "left", "gesture": "a small relieved smile"},
    }


def _segment_prompt(plan, prompt_budget=None):
    kwargs = dict(
        strategy=_strategy(), profile={}, template={}, duration=5, plan=plan,
    )
    if prompt_budget is not None:
        kwargs["prompt_budget"] = prompt_budget
    return gp.build_segment_prompt(**kwargs)


class TestHookCameraMove:
    def test_the_hook_move_starts_at_the_distance_and_holds_it(self):
        section = gp.camera_move_section(_strategy(), hook_surface=True)
        assert "START AT THE FURTHER DISTANCE" in section
        assert "waist up" in section.lower()
        assert "opens on the wide framing above" in section
        assert "At most one move closer: slight and soft" in section
        assert "comfortable distance" in section
        assert "No pull-back, no zoom ramp" in section
        # The landing-close move it replaces is gone from this
        # surface — no travelling toward her face, no phone eased
        # anywhere.
        assert "landing" not in section.lower()
        assert "eases the phone" not in section
        # The shared hold it replaces is gone from this surface.
        assert "Hold that straight-on selfie framing" not in section

    def test_the_hook_move_condensed_twin_carries_the_same_rule(self):
        section = gp.camera_move_section(
            _strategy(), condensed=True, hook_surface=True)
        assert "At most one slight, soft move closer" in section
        assert "comfortable distance" in section
        assert "no pull-back, no zoom ramp" in section.lower()
        assert "landing" not in section.lower()
        assert "Hold that straight-on selfie framing" not in section

    def test_the_default_move_is_unchanged(self):
        section = gp.camera_move_section(_strategy())
        assert "Hold that straight-on selfie framing" in section
        assert "START AT THE DISTANCE" not in section

    def test_a_fixed_strategy_keeps_the_fixed_move_even_for_a_hook(self):
        section = gp.camera_move_section(_strategy("fixed"), hook_surface=True)
        assert "Camera stays locked" in section
        assert "START AT THE DISTANCE" not in section


class TestHookRenderPrompt:
    def test_a_hook_prompt_starts_at_the_distance_in_both_budget_modes(self):
        for budget in (None, 4090):
            prompt = _segment_prompt(
                {"hook_seconds": 3, "surface": "hook_cta"}, budget)
            assert "at most one slight, soft move closer" in prompt.lower()
            assert "comfortable distance" in prompt.lower()
            assert "landing close" not in prompt.lower()
            assert "Hold that straight-on selfie framing" not in prompt
            # The surface's standing rules ride along untouched.
            assert "FOR THIS HOOK, THE OPENING IS PHYSICAL" in prompt or \
                "This hook opens on its physical gesture" in prompt

    def test_a_wizard_prompt_keeps_the_hold_and_never_starts_wide(self):
        for budget in (None, 4090):
            prompt = _segment_prompt({"hook_seconds": 3}, budget)
            assert "straight-on selfie framing" in prompt
            assert "start wide" not in prompt.lower()
            assert "START AT THE DISTANCE" not in prompt
