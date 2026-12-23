"""The one-object hook rule is REMOVED (Kasra's order, Dec 17 2026).

The rule (Kasra's dictated sentence, Nov 29 2026) made every hook
keep one object from start to end, the story hold that object, and
the opening's visual beat bring the hook's object up into frame.
Its live cost: the video model followed the direction seat and
placed a small round container in the presenter's hand while she
said "Dread makes me blank" — an object with no relevance to the
line, pulling focus from the feeling. Kasra's settlement: "Remove
that rule from all clips." No object is placed in the presenter's
hand per clip any more; her hands stay empty unless a clip's own
demo genuinely needs a thing in hand (the demo itself is
untouched — the props a scene's own actions use stand as they
always have).

What survives in the shared spoken-line block
(`_spoken_line_rules_block`), byte-for-byte in spirit and pinned
below: the plain picturable effort, the literal verb-fit law (a
verb fits what it acts on — breath catches, a name fades,
heaviness cannot slip), the one-read clarity gate rewritten
inside the same generation, and Kasra's universal structure
minus its object thread — a body signal grounded in time, a verb
in motion, the end a live reach, her next step stated without
settling the reach, the picks modulating and never breaking it.
(The model's verb and the ending's name were softened with the
teaching on Dec 22 2026, Kasra's order: the block no longer
models the racing form the softening rule charges.)

These tests pin the removal (the rule's exact wording stands at
zero in the block and in every surface's assembled prompt) and
pin the surviving doctrine standing in the same seats: the
HookSnap draft and bake-off, the hook rewrite, the Create plan
and its bake-off, and the video strategy.
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ai_service

# The removed rule's exact wording — none of it may stand in the
# generation doctrine any more.
REMOVED = (
    "ONE OBJECT, VERBS THAT FIT",
    "keep one object from start to end",
    "make every verb fit that object literally",
    "one object is named plainly and held to the end",
    "one clear object is named plainly",
    "the one object from the effort to the vanishing",
    "the words are the one object",
    "rides this same object",
    "never switches the object",
    "a switched object",
    "does not fit its object",
    "Every verb fits its object",
)

# The bullet's surviving head sentence: the effort in plain words
# and the verb-fit law, with the object clause gone.
SURVIVING_SENTENCE = (
    "Land the effort in plain words, and make every verb "
    "fit what it acts on literally, or rewrite it before showing it."
)

# The surviving substance, as phrases the bullet itself must
# carry: the plain picturable effort, the banned abstract middle,
# the literal verb fits (subject form), and the one-read gate
# rewritten inside the same generation.
SUBSTANCE = (
    "trying to name it",
    "words that sound like me",
    "heaviness cannot slip",
    "breath catches",
    "a name fades",
    "second read",
    "same generation",
)

# The universal structure, as phrases the bullet itself must
# carry: the 8.5 example standing as the pattern, the grounded
# body-signal opening, the live-race ending, and the picks'
# standing under it — they modulate, they never break it, and
# the structure wins. No object thread stands among them.
UNIVERSAL = (
    "whatever the founder's picks say",
    "Tight throat after dinner, I'm reaching for my words before they vanish",
    "grounded in time",
    "live reach",
    "never break it",
    "the structure wins",
)


def _run(coro):
    return asyncio.run(coro)


def test_the_shared_block_carries_no_object_rule():
    block = ai_service._spoken_line_rules_block()
    for phrase in REMOVED:
        assert phrase not in block, f"{phrase!r} still stands in the spoken-line block"


def test_the_shared_block_carries_the_surviving_sentence():
    block = ai_service._spoken_line_rules_block()
    assert SURVIVING_SENTENCE in block
    assert "PLAIN EFFORT, VERBS THAT FIT" in block


def test_the_shared_block_carries_the_rules_substance():
    block = ai_service._spoken_line_rules_block()
    for phrase in SUBSTANCE:
        assert phrase in block, f"{phrase!r} missing from the spoken-line block"


def test_the_shared_block_carries_the_universal_structure():
    block = ai_service._spoken_line_rules_block()
    for phrase in UNIVERSAL:
        assert phrase in block, f"{phrase!r} missing from the spoken-line block"


def _stub_chat_by_context(monkeypatch, replies_by_context):
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        reply = replies_by_context.get(kwargs.get("context"), {})
        if callable(reply):
            return reply(kwargs)
        return reply

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    return calls


def _prompts_for(calls, context):
    return [c["prompt"] for c in calls if c.get("context") == context]


def _assert_prompt_carries_the_settlement(prompt):
    for phrase in REMOVED:
        assert phrase not in prompt, f"{phrase!r} still stands in a generation prompt"
    assert SURVIVING_SENTENCE in prompt
    for phrase in UNIVERSAL:
        assert phrase in prompt, f"{phrase!r} missing from a generation prompt"


def test_the_hook_snap_prompts_carry_the_settlement(monkeypatch):
    """The Hook + CTA draft prompt and its bake-off prompt both
    assemble from the shared block, so both carry the removal and
    the surviving doctrine."""
    hook_reply = {
        "hook_line": "I'm trying to clear my head before bed but my thoughts spin.",
        "hook_action": "Jerks upright in her chair, both hands flying up as the thought lands.",
        "closing_action": "Leans in, eyebrows up, holding the look straight at the camera.",
        "location": "A quiet bedroom in the evening",
    }
    calls = _stub_chat_by_context(monkeypatch, {
        "Hook line": hook_reply,
        "Creative plan hook candidates": {"hooks": []},
    })
    project = {
        "id": "hook-cta-1", "kind": "video", "surface": "hook_cta",
        "duration_seconds": 5, "camera_setup": "handheld",
        "hook_shape": "statement", "location": "", "visual_direction": "",
    }
    profile = {
        "brand_name": "Vocolens", "app_category": "Wellness",
        "brand_description": "Speak your journal entry instead of writing it.",
        "core_features": ["Voice entries"],
        "primary_use_cases": ["Winding down after work"],
        "desired_outcomes": ["Clearing the day's thoughts out loud"],
    }
    _run(ai_service.generate_hook_line(project, profile))
    draft_prompts = _prompts_for(calls, "Hook line")
    assert draft_prompts, "the hook draft call never happened"
    _assert_prompt_carries_the_settlement(draft_prompts[0])
    bakeoff_prompts = _prompts_for(calls, "Creative plan hook candidates")
    assert bakeoff_prompts, "the bake-off call never happened"
    _assert_prompt_carries_the_settlement(bakeoff_prompts[0])


def test_the_plan_prompts_carry_the_settlement(monkeypatch):
    """The Create plan prompt and its bake-off prompt both carry
    the settlement (the plan dict is returned for every call, the
    proven shape from test_craft_gap_prompts)."""
    plan_reply = {
        "hook_line": "Naming what I felt never worked.",
        "script": "One sentence each night helped me understand the pattern. "
        "I stopped guessing what the day had done to me, and the tight "
        "feeling in my chest eased.",
        "beat_timeline": [{"start": 0, "end": 3, "label": "hook", "text": "t"}],
        "visual_direction": "v", "demo_brief": "d",
        "voice_direction": "vd", "sound_direction": "sd", "claims_used": [],
    }
    # Any further plan-chain call gets the plan dict back, as in
    # test_craft_gap_prompts' capture.
    recorded = []

    async def fake_chat(**kwargs):
        recorded.append(kwargs)
        if kwargs.get("context") == "Creative plan hook candidates":
            return {"hooks": []}
        return plan_reply

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    _run(ai_service.generate_creative_plan(
        profile={"brand_name": "Journal"}, template={"name": "T", "hook_seconds": 3},
        duration_seconds=15,
    ))
    plan_prompts = _prompts_for(recorded, "Creative plan")
    assert plan_prompts, "the plan call never happened"
    _assert_prompt_carries_the_settlement(plan_prompts[0])
    bakeoff_prompts = _prompts_for(recorded, "Creative plan hook candidates")
    assert bakeoff_prompts, "the plan bake-off call never happened"
    _assert_prompt_carries_the_settlement(bakeoff_prompts[0])


def test_the_strategy_prompt_carries_the_settlement(monkeypatch):
    captured = {}

    async def fake_chat_json(system_message, prompt, context, **kwargs):
        captured[context] = prompt
        return {
            "strategy_summary": "s", "audience_problem": "p",
            "emotional_triggers": ["t"], "hook_concept": "c",
            "hook_line": "h", "hook_promise": "p", "hook_action": "a",
            "messaging_pillars": ["m"], "primary_feature": "f",
            "desired_outcome": "o", "mechanism_beat": "mb",
            "payoff_beat": "pb", "differentiation_beat": "b",
            "cta_strategy": "c", "scene": {"location": "kitchen"},
            "performance": {"movement": "still"},
            "segments": [{"index": 0, "role": "hook", "seconds": 5,
                          "goal": "g", "script": "s", "action": "a"}],
            "continuity_contract": {
                "established": [], "must_not_change": [], "do_not_repeat": [],
            },
        }

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
    _run(ai_service.generate_video_strategy(
        profile={"brand_name": "Sleeply"},
        template={"name": "T", "hook_seconds": 3},
        hook_seconds=3,
    ))
    assert "Video strategy" in captured
    _assert_prompt_carries_the_settlement(captured["Video strategy"])


def test_the_hook_rewrite_prompt_carries_the_settlement(monkeypatch):
    """The rewrite helper rewrites hooks, so its assembled prompt
    carries the settlement too — the trigger line itself is the
    input."""
    captured = {}

    async def fake_chat_json(system_message, prompt, context, **kwargs):
        captured["prompt"] = prompt
        return {"hook_line": "My breath catches, and I keep trying to say it before the words slip away."}

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
    out = _run(ai_service.rewrite_hook_line(
        {"brand_name": "Vocolens", "app_category": "Wellness"},
        None,
        "My breath catches, holding words that sound like me before heaviness slips?",
    ))
    assert out.startswith("My breath catches")
    _assert_prompt_carries_the_settlement(captured["prompt"])
