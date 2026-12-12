"""The backdrop wardrobe continuity lock (Dec 7 2026, Kasra's order).

In a demo-backdrop build the composite holds her position and the
background steady, so an outfit that drifts mid-take stands fully
exposed — and drift it did, live: her clothing switched mid-video.
The convicted cause: the Create render is one continuous take, and
the exact-wardrobe statement binds the hook surface alone (on the
Create surface it does not stand at all); nothing in a backdrop
prompt held the MIDDLE to the opening's outfit, or her appearance
to one face and hair throughout.

The fix pinned here: in backdrop builds only, a whole-take
wardrobe-and-appearance continuity statement stands beside the
magenta statement at every tier the fit can select, naming the
scene's wardrobe pick as the outfit for the whole take — and its
length is priced into the prompt floors through
_backdrop_floor_extra, so the fit can never squeeze it out.
Real-place builds assemble byte-identically to before the round:
the golden hashes below were captured from the pre-change tree,
and a place build must keep matching them exactly.
"""

import hashlib
import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import generation_planning as gp


@pytest.fixture(autouse=True)
def _fixed_opening_angle(monkeypatch):
    """Pin the hook opening roll, as in test_demo_backdrop.py:
    these pins judge the continuity lock, not the opening angle."""
    monkeypatch.setattr(
        gp, "pick_hook_opening_angle", lambda: "straight-on")


HOOK_LINE = "My head buzzes mornings, I'm holding words before they slip."
SCRIPT = "It sits there unnamed while the morning slides by."
WARDROBE = "Plain charcoal t-shirt"


def _create_strategy(camera="handheld", wardrobe=WARDROBE):
    return {
        "hook_line": HOOK_LINE,
        "hook_concept": "Naming the buzzing head before the words slip.",
        "hook_action": "One hand rises to the temple, eyes wide.",
        "segments": [
            {"index": 0, "role": "hook", "seconds": 4,
             "goal": "Stop the scroll on the buzzing head",
             "script": HOOK_LINE,
             "action": "One hand rises to the temple, eyes wide."},
            {"index": 1, "role": "middle", "seconds": 6,
             "goal": "Hold the moment for the demo",
             "script": SCRIPT,
             "action": "The hand drops as she reaches for the words."},
        ],
        "scene": {
            "location": "Bedroom in the morning",
            "camera_angle": "", "framing": "", "lighting": "",
            "visual_style": "", "character_positioning": "",
            "wardrobe": wardrobe,
            "moment": "Just woken, head already buzzing",
            "props": "", "color_palette": "",
        },
        "performance": {"movement": "Sudden, wide-awake movements."},
        "camera_setup": camera,
    }


def _create_plan(**extra):
    plan = {"hook_seconds": 4, "location": "Bedroom in the morning",
            "duration_seconds": 10, "camera_setup": "handheld"}
    plan.update(extra)
    return plan


PROFILE = {"brand_name": "SameApp", "platforms": ["iOS", "Android"]}


def _prompt(budget, strategy=None, **plan_extra):
    return gp.build_segment_prompt(
        strategy=strategy if strategy is not None else _create_strategy(),
        profile=PROFILE, template={}, duration=10,
        plan=_create_plan(**plan_extra),
        prompt_budget=budget, silent=False)


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# (a) The lock stands in backdrop builds, at every tier
# ---------------------------------------------------------------------------

class TestContinuityLockStands:
    def test_the_full_tier_carries_the_lock_beside_the_backdrop(self):
        demo = _prompt(6800, backdrop_mode="demo")
        lock = gp._BACKDROP_WARDROBE_CONTINUITY.format(wardrobe=WARDROBE)
        assert lock in demo
        # Beside the backdrop statement: after it, before the scene
        # lock and the sections it binds.
        assert demo.index(gp._MAGENTA_BACKDROP) < demo.index(lock)
        # The lock names the pick and binds the whole take, the
        # middle included — not the opening alone.
        assert WARDROBE in lock
        assert "whole take" in lock
        assert "middle" in lock
        assert "first frame to the last" in lock

    def test_the_condensed_tier_carries_the_lock(self):
        demo = _prompt(4090, backdrop_mode="demo")
        lock = gp._CONDENSED_BACKDROP_WARDROBE_CONTINUITY.format(
            wardrobe=WARDROBE)
        assert lock in demo
        assert gp._BACKDROP_WARDROBE_CONTINUITY.format(
            wardrobe=WARDROBE) not in demo

    def test_the_tightest_tier_carries_the_lock(self):
        demo = _prompt(2400, backdrop_mode="demo")
        assert gp._TIGHTEST_MAGENTA_BACKDROP in demo
        lock = gp._TIGHTEST_BACKDROP_WARDROBE_CONTINUITY.format(
            wardrobe=WARDROBE)
        assert lock in demo

    def test_a_hook_surface_backdrop_build_carries_it_too(self):
        """HookSnap takes the backdrop as well when its plan says
        demo: the lock binds the whole piece there too, beside the
        exact-wardrobe statement that binds its opening."""
        demo = _prompt(6800, backdrop_mode="demo", surface="hook_cta")
        assert gp._BACKDROP_WARDROBE_CONTINUITY.format(
            wardrobe=WARDROBE) in demo

    def test_no_wardrobe_on_the_scene_no_lock(self):
        """The statement names the pick; with no pick on the scene
        it does not stand — and prices nothing (see the floor pins
        below). The magenta statement stands regardless."""
        demo = _prompt(
            6800, strategy=_create_strategy(wardrobe=""),
            backdrop_mode="demo")
        assert gp._MAGENTA_BACKDROP in demo
        assert "NEVER CHANGE" not in demo
        assert "never change" not in demo


# ---------------------------------------------------------------------------
# (b) Real-place builds are byte-identical to before the round
# ---------------------------------------------------------------------------

# Golden hashes of the place prompts for these exact inputs. A
# place build must keep matching them byte for byte: the lock is
# backdrop-fenced, and a place prompt that moves by one character
# is a broken pin.
#
# Re-based Dec 9 2026 (Kasra's order): the Energy pick's section
# now stands in every render prompt, place builds included — the
# diff against the pre-change tree was verified seat by seat and
# is that section alone at the create budgets (at the tightest
# tier the section gives way and create_2400 / hook_4090 stand
# unchanged); at hook_6800 the section stands and the fit loop's
# scale correction clips the plan's own words deeper to pay for
# it, the standing trade at a near-saturated budget. The pin now
# guards against any FURTHER movement of a place prompt.
#
# hook_4090 re-based Dec 11 2026 (the prompt refit): this build
# lands on the tightest tier, whose walk used to start from the
# bottomed-out scale and return one-character stubs (the app
# name clipped to "S", the hook line to "M"). The tier now sizes
# its step from its own measured floor, so the same build returns
# the same seats with the variable text clipped to the room the
# floor actually leaves — fuller, and still under the ceiling.
# The diff against the pre-refit tree was verified seat by seat:
# no seat moved, no wording changed; only the clipping depth did.
# Every other golden stands as it was.
#
# create_2400, hook_6800 and hook_4090 re-based Dec 11 2026
# (the second refit): the tightest tier gained its own forms
# for the seats that used to restate rules (header, handoff,
# role headings, micro-labels, the scenery statements, the
# identity close), so the two tightest-tier builds wear the
# new forms; hook_6800 returns from the measured walk, whose
# framing seat has always been the tightest form — that form
# now has its own text, and the shorter fixed mass leaves the
# variable text fuller clips at the same budget. The diffs
# were verified seat by seat against the pre-round tree: no
# seat moved or vanished; the wording that changed is the
# tier's own forms, and the rest is clipping depth. The other
# three goldens stand as they were.
PLACE_GOLDENS = {
    "create_6800": "366a9e5392e1aa6c14d6d456e764d1101a299d09ade27e0e82e6aa26a050705a",
    "create_4090": "00cbc1afb4d46c5379527d495d48c6e67c0c47194142ba148bbdc3bc16c9370e",
    "create_2400": "8c99c6a7a30f4d486f3894d17dc1c7d21ad8f61b1f80bb7d6577781ff63983dc",
    "create_fixed_4090": "a82d5b83abe45aa6e26e38c49c2b5532b5782522138c7ba4ef8ab630099c4125",
    "hook_6800": "bb7bf22fee7ff975c78544b5c4f480cec943e348b6df828f345d13ef5f428908",
    "hook_4090": "39b9b2a3a8b1903d66ba072331c6a147d7acca4b1e765f6e78e78ca5d7d77863",
}


class TestPlaceBuildsByteIdentical:
    def test_create_place_prompts_match_the_pre_change_tree(self):
        assert _sha(_prompt(6800)) == PLACE_GOLDENS["create_6800"]
        assert _sha(_prompt(4090)) == PLACE_GOLDENS["create_4090"]
        assert _sha(_prompt(2400)) == PLACE_GOLDENS["create_2400"]

    def test_fixed_camera_place_prompt_matches(self):
        prompt = _prompt(
            4090, strategy=_create_strategy(camera="fixed"))
        assert _sha(prompt) == PLACE_GOLDENS["create_fixed_4090"]

    def test_hook_surface_place_prompts_match(self):
        assert _sha(_prompt(6800, surface="hook_cta")) == \
            PLACE_GOLDENS["hook_6800"]
        assert _sha(_prompt(4090, surface="hook_cta")) == \
            PLACE_GOLDENS["hook_4090"]

    def test_no_lock_text_leaks_into_a_place_build(self):
        for budget in (6800, 4090, 2400):
            plain = _prompt(budget)
            assert "NEVER CHANGE" not in plain
            assert "Outfit and appearance fixed" not in plain
            assert "MAGENTA" not in plain


# ---------------------------------------------------------------------------
# (c) The floors price the lock — it can never be squeezed out
# ---------------------------------------------------------------------------

BIG = (
    "The morning rush is already building at the market stall and the "
    "queue is watching every move she makes. Every coin has to be "
    "counted twice because the first count never survives an "
    "interruption, and the regulars all know her by name and by the "
    "order she is about to call out. It is the same small dread every "
    "single market day, and it never gets any easier to stand there "
    "smiling while the numbers slide away from her again."
)


def _saturated_strategy():
    return {
        "hook_line": BIG, "hook_concept": BIG, "hook_action": BIG,
        "hook_dialogue": BIG, "hook_promise": BIG,
        "strategy_summary": BIG, "audience_problem": BIG,
        "emotional_triggers": [BIG] * 6, "messaging_pillars": [BIG] * 6,
        "primary_feature": BIG, "desired_outcome": BIG,
        "differentiation_beat": BIG,
        "scene": {
            "location": BIG, "camera_angle": BIG, "framing": BIG,
            "lighting": BIG, "visual_style": BIG,
            "character_positioning": BIG, "wardrobe": WARDROBE,
            "moment": BIG, "props": BIG, "color_palette": BIG,
        },
        "performance": {"movement": BIG, "voice_delivery": BIG},
        "segments": [
            {"index": 0, "role": "hook", "seconds": 4,
             "goal": BIG, "script": BIG, "action": BIG},
            {"index": 1, "role": "middle", "seconds": 6,
             "goal": BIG, "script": BIG, "action": BIG},
        ],
        "camera_setup": "handheld",
    }


class TestFloorsPriceTheLock:
    def test_the_floor_extra_prices_the_statement_exactly(self):
        strategy = _create_strategy()
        full = gp._backdrop_floor_extra(strategy, False)
        assert full == (
            len(gp._MAGENTA_BACKDROP) - len(gp._WHERE_LABEL)
            + len(gp._BACKDROP_WARDROBE_CONTINUITY.format(
                wardrobe=WARDROBE))
        )
        condensed = gp._backdrop_floor_extra(strategy, True)
        assert condensed == (
            len(gp._CONDENSED_MAGENTA_BACKDROP) - len(gp._WHERE_LABEL)
            + len(gp._CONDENSED_BACKDROP_WARDROBE_CONTINUITY.format(
                wardrobe=WARDROBE))
        )

    def test_the_floor_extra_prices_nothing_without_a_wardrobe(self):
        strategy = _create_strategy(wardrobe="")
        assert gp._backdrop_floor_extra(strategy, False) == (
            len(gp._MAGENTA_BACKDROP) - len(gp._WHERE_LABEL))

    def test_a_saturated_demo_build_fits_and_keeps_the_lock(self):
        """The hardest case: every field saturated, HeyGen's own
        4,090 ceiling. The build comes back under the ceiling AND
        the lock still stands in it — priced into the floors, it is
        fixed text the squeeze cannot reach."""
        demo = gp.build_segment_prompt(
            strategy=_saturated_strategy(), profile=PROFILE,
            template={"opening_structure": BIG, "middle_structure": BIG,
                      "visual_style": BIG, "camera_pacing": BIG,
                      "hook_seconds": 4},
            duration=10, plan=_create_plan(backdrop_mode="demo"),
            prompt_budget=4090, silent=False)
        assert len(demo) <= 4090
        forms = (
            gp._BACKDROP_WARDROBE_CONTINUITY.format(wardrobe=WARDROBE),
            gp._CONDENSED_BACKDROP_WARDROBE_CONTINUITY.format(
                wardrobe=WARDROBE),
            gp._TIGHTEST_BACKDROP_WARDROBE_CONTINUITY.format(
                wardrobe=WARDROBE),
        )
        assert any(form in demo for form in forms), (
            "the continuity lock was squeezed out of a saturated "
            "backdrop build")
