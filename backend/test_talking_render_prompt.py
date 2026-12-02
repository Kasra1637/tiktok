"""The talking render's prompt: the performance stated as a requirement,
and the two-arms rule for a selfie take.

Kasra's report (Dec 1 2026), from his own HookSnap render: with Voice
set to "Character talks", the rendered character did not speak — she
performed the moment physically and stayed silent — and the same
render showed THREE hands/arms at once: one hand at her temple, a
second hand on the same side of her head, and the camera arm.

The cause, traced in the code: the pick, the submit resolution and the
generations row all carried "talking" faithfully, and no silent text
reached the prompt — but the talking build never stated the
performance itself as a requirement. The silent build has carried a
headed SILENT PERFORMANCE block ahead of the words it governs since
Nov 28 2026, because scattered direction failed live; the talking
build's speech direction was only scattered labels ("The spoken hook
line, delivered on camera"), one mid-paragraph clause ("voice already
speaking"), and an audio-content rule — and the one imperative form
("Move and speak naturally") lives in the full form's person anchor,
which HeyGen's 4,090 ceiling never reaches: every real render builds
condensed or tighter, where the prompt's dominant performance
language is physical acting. The model delivered the physical
performance and dropped the speech. For heygen-video-1 the speech
audio is synthesized from the prompt (the generate_audio field is
never sent — the live endpoint refused it on Nov 28 2026), so the
prompt's talking statement is the audio path.

These pins hold the fix: a talking build carries a headed TALKING
PERFORMANCE block ahead of the words it governs, at every tier, in
both builders, on both surfaces; a silent build carries none of it
and keeps its own block exactly; and a selfie take — either voice —
carries the two-arms rule beside its framing: exactly two arms and
two hands in the whole clip, at most one hand to her head, face or
hair, the other arm the camera arm, low and out of frame, and no
extra, partial or background hands or arms anywhere.
"""
import pytest

import generation_planning as gp


@pytest.fixture(autouse=True)
def _fixed_opening_angle(monkeypatch):
    """This file pins the talking/hands wording, not the opening
    angle: the roll is pinned as in test_silent_render_prompt.py so
    the wording stands or falls on its own."""
    monkeypatch.setattr(
        gp, "pick_hook_opening_angle", lambda: "straight-on")


HOOK_LINE = "My head buzzes mornings, I'm holding words before they slip."
HEAD_ACTION = (
    "One hand rises to the temple as she jerks upright in bed, eyes "
    "wide, the buzzing already there."
)


def _hook_strategy():
    return {
        "hook_line": HOOK_LINE,
        "hook_concept": "Naming the buzzing head before the words slip.",
        "hook_action": HEAD_ACTION,
        "hook_promise": "",
        "strategy_summary": "",
        "audience_problem": "",
        "segments": [
            {
                "index": 0, "role": "hook", "seconds": 4,
                "goal": "Stop the scroll on the buzzing head",
                "script": HOOK_LINE,
                "action": HEAD_ACTION,
            },
            {
                "index": 1, "role": "middle", "seconds": 1,
                "goal": "Hold the moment for the demo",
                "script": "",
                "action": "The hand drops as she reaches for the words.",
            },
        ],
        "scene": {
            "location": "Bedroom in the morning",
            "camera_angle": "", "framing": "", "lighting": "",
            "visual_style": "", "character_positioning": "",
            "wardrobe": "Plain charcoal t-shirt",
            "moment": "I wake up and my head is already buzzing with thoughts",
            "props": "", "color_palette": "",
        },
        "performance": {"movement": "Sudden, wide-awake movements."},
        "camera_setup": "handheld",
    }


def _hook_plan(**extra):
    plan = {
        "surface": "hook_cta",
        "hook_seconds": 4,
        "location": "Bedroom in the morning",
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


class TestTalkingPerformanceStated:
    def test_the_performance_is_stated_as_a_requirement(self):
        """The talking prompt carries the performance itself, up
        front: she speaks the words aloud on camera, voice from the
        first frame, lips moving with the words — the mirror of the
        silent build's headed block."""
        prompt = _hook_prompt(6800, silent=False)
        assert "TALKING PERFORMANCE" in prompt
        assert "SHE SPEAKS ALOUD" in prompt
        assert "lips moving with the words" in prompt
        assert "never acted silently" in prompt
        assert "never mouthed without voice" in prompt

    def test_the_block_stands_ahead_of_the_words_it_governs(self):
        """Like the silent block, the talking block is read before
        the hook line it governs, not appended after the speaking
        instructions it has to carry."""
        prompt = _hook_prompt(6800, silent=False)
        assert prompt.index("TALKING PERFORMANCE") < prompt.index(
            "The spoken hook line")

    def test_the_block_stands_at_the_shipping_tier(self):
        """The condensed form HeyGen's 4,090 ceiling actually
        renders with carries the requirement whole, and the prompt
        still fits the ceiling with no silence direction in it."""
        prompt = _hook_prompt(4090, silent=False)
        assert len(prompt) <= 4090
        assert "TALKING PERFORMANCE" in prompt
        assert "lips moving with the words" in prompt
        assert "never acted silently" in prompt
        assert "SILENT PERFORMANCE" not in prompt
        assert "does not speak" not in prompt
        assert "mouth stays closed" not in prompt

    def test_the_block_survives_the_tightest_tier(self):
        """The tightest squeeze keeps the requirement in its
        tightest form: fixed text the fit prices in, not a passage
        the squeeze can drop."""
        prompt = gp.build_segment_prompt(
            strategy=_hook_strategy(), profile={"brand_name": "Vocolens"},
            template={}, duration=5, plan=_hook_plan(),
            prompt_budget=2000, script_sacred=True, silent=False)
        assert "TALKING PERFORMANCE" in prompt
        assert "lips moving with the words" in prompt

    def test_a_silent_prompt_carries_no_talking_block(self):
        """The silent path is untouched: its own block stands, the
        talking block never appears beside it."""
        for budget in (6800, 4090):
            prompt = _hook_prompt(budget, silent=True)
            assert "SILENT PERFORMANCE" in prompt
            assert "TALKING PERFORMANCE" not in prompt
            assert "SHE SPEAKS ALOUD" not in prompt

    def test_a_saturated_talking_hook_still_fits(self):
        """A strategy saturated in every field squeezes to the same
        ceiling in talking mode: the requirement is fixed text the
        fit accounts for, not an appendage priced outside it."""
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
            prompt_budget=4090, script_sacred=True, silent=False)
        assert len(prompt) <= 4090
        assert "TALKING PERFORMANCE" in prompt


class TestTwoArmsOnly:
    def test_a_talking_hook_carries_the_rule(self):
        """Kasra's order (Dec 1 2026): exactly two arms and two
        hands exist in the whole clip; at most one hand rises to her
        head, face or hair, with no second hand on that side; the
        other arm is the camera arm, low and out of frame; no extra,
        partial or background hands or arms anywhere. The rule
        stands at the condensed tier — the tier every real render
        builds at, the catalog's ceiling sitting under
        CONDENSE_BELOW."""
        prompt = _hook_prompt(4090, silent=False)
        assert "TWO ARMS ONLY" in prompt
        assert "exactly two arms" in prompt
        assert "At most one hand" in prompt
        assert "camera arm" in prompt
        assert "No extra" in prompt

    def test_a_silent_hook_carries_the_rule_too(self):
        """The anatomy fault is voice-independent: the silent render
        that picked up a phone (Nov 28 2026) is the same selfie
        take, so the rule stands in both modes."""
        prompt = _hook_prompt(4090, silent=True)
        assert "TWO ARMS ONLY" in prompt
        assert "exactly two arms" in prompt
        assert "At most one hand" in prompt

    def test_the_rule_does_not_stand_at_the_full_tier(self):
        """The full tier is the legacy form no provider requests
        (the catalog's ceiling is 4,090, under CONDENSE_BELOW), and
        its standing fixtures had 186 (talking) and 8 (silent)
        characters of headroom over their fit walks: a standing
        form there would push every full-tier build of a detailed
        strategy into the fit's last-resort tier. Pinned at the
        assembler, where the tier is exact: a full-form assembly
        carries the talking block and no arms rule; a condensed
        assembly carries both."""
        strategy = _hook_strategy()
        plan = _hook_plan()
        full = gp._assemble_prompt(
            strategy, {"brand_name": "Vocolens"}, {}, 5, {}, plan)
        assert "TWO ARMS ONLY" not in full
        assert "TALKING PERFORMANCE" in full
        token = gp._PROMPT_CONDENSED.set(True)
        try:
            condensed = gp._assemble_prompt(
                strategy, {"brand_name": "Vocolens"}, {}, 5, {}, plan)
        finally:
            gp._PROMPT_CONDENSED.reset(token)
        assert "TWO ARMS ONLY" in condensed

    def test_the_rule_survives_the_tightest_tier(self):
        """The tightest tier is where realistic hook builds at the
        4,090 ceiling actually land, so the rule stands there in
        its tightest form — paid for by the hook framing's own
        tightest form, which drops the two sentences the hook's
        camera move carries in the same prompt."""
        prompt = gp.build_segment_prompt(
            strategy=_hook_strategy(), profile={"brand_name": "Vocolens"},
            template={}, duration=5, plan=_hook_plan(),
            prompt_budget=2000, script_sacred=True, silent=False)
        assert "TWO ARMS ONLY" in prompt
        assert "exactly two arms" in prompt
        assert "At most one hand" in prompt
        assert "TALKING PERFORMANCE" in prompt

    def test_the_rule_does_not_extend_to_create(self):
        """Create's segment builds take the shared selfie framing,
        not the hook framing that is the rule's seat — the added
        scope extends the rule only where the same selfie framing
        text stands, and Create's is a different text. Pinned so
        the boundary is a decision, not a drift: Create carries
        the talking requirement (the voice fix reaches it) and no
        two-arms rule."""
        prompt = gp.build_segment_prompt(
            strategy={"camera_setup": "handheld"},
            profile={"brand_name": "Vocolens"}, template={},
            duration=10, assets={}, plan={"hook_seconds": 3},
            prompt_budget=4090, silent=False)
        assert "TWO ARMS ONLY" not in prompt
        assert "TALKING PERFORMANCE" in prompt

    def test_a_fixed_camera_talks_but_has_no_camera_arm(self):
        """The two-arms rule is a selfie rule: a fixed camera has no
        camera arm and both hands are free for the handoff, so the
        rule does not stand there — while the talking requirement,
        which is not a framing rule, stands on every camera."""
        strategy = _hook_strategy()
        strategy["camera_setup"] = "fixed"
        plan = _hook_plan(camera_setup="fixed")
        del plan["surface"]
        prompt = gp.build_segment_prompt(
            strategy=strategy, profile={"brand_name": "Vocolens"},
            template={}, duration=5, plan=plan, prompt_budget=6800,
            silent=False)
        assert "TALKING PERFORMANCE" in prompt
        assert "TWO ARMS ONLY" not in prompt


class TestTalkingSinglePassPrompt:
    def _plan(self, **extra):
        plan = {
            "hook_line": HOOK_LINE,
            "script": "It sits there unnamed while the morning slides by.",
            "visual_direction": "Bedroom in the morning, first light.",
            "voice_direction": "Fast and close, like telling a friend.",
            "camera_setup": "handheld",
            "hook_seconds": 4,
        }
        plan.update(extra)
        return plan

    def test_the_single_pass_talking_prompt_states_it(self):
        """The no-strategy fallback builder cannot disagree on the
        voice: its talking build carries the same requirement. It
        carries no two-arms rule: that builder assembles no
        framing seat at all, and the rule's home is the framing —
        the segment builder's shared framing is where Create
        carries it."""
        prompt = gp.build_single_pass_prompt(
            plan=self._plan(), profile={"brand_name": "Vocolens"},
            template={}, duration=10, prompt_budget=4090, silent=False)
        assert len(prompt) <= 4090
        assert "TALKING PERFORMANCE" in prompt
        assert "lips moving with the words" in prompt
        assert "TWO ARMS ONLY" not in prompt
        assert "SILENT PERFORMANCE" not in prompt

    def test_the_single_pass_silent_prompt_keeps_its_own_block(self):
        prompt = gp.build_single_pass_prompt(
            plan=self._plan(), profile={"brand_name": "Vocolens"},
            template={}, duration=10, prompt_budget=4090, silent=True)
        assert "SILENT PERFORMANCE" in prompt
        assert "TALKING PERFORMANCE" not in prompt
        assert "TWO ARMS ONLY" not in prompt

    def test_the_single_pass_fixed_plan_has_no_camera_arm_rule(self):
        prompt = gp.build_single_pass_prompt(
            plan=self._plan(camera_setup="fixed"),
            profile={"brand_name": "Vocolens"},
            template={}, duration=10, prompt_budget=4090, silent=False)
        assert "TALKING PERFORMANCE" in prompt
        assert "TWO ARMS ONLY" not in prompt
