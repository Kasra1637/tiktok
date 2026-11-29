"""Kasra's one-object hook rule (Nov 29 2026, his own dictated instruction).

The trigger was his own line, rated 6.5/10: "My breath catches, holding
words that sound like me before heaviness slips?" — its middle is an
abstract filler phrase no stranger can picture in one read, and its
ending race changes object (heaviness cannot slip). His settlement
allows the generator tuned only by instructions he dictates himself,
and this one is his, word for word:

    "Land the effort in plain words, keep one object from start to
    end, and make every verb fit that object literally, or rewrite
    it before showing it."

The rule lives in the shared spoken-line block
(`_spoken_line_rules_block`) — the one seat every hook-generating
prompt carries: the Hook + CTA single hook and its bake-off, the
hook rewrite, the Create plan and its bake-off, and the video
strategy. (creative_quality.py's similar sentence is the Craft
scorer's advice text, not a generation seat, and the rubric is not
touched.) The fourth part — the one-read clarity gate — rides each
surface's existing in-generation correction machinery as an
instruction to the model writing the line; there is deliberately no
deterministic clarity scorer, the same way Kasra's other dictated
instructions (ADR 0340, 0346, 0350) work.

The same bullet carries Kasra's universal structure (the "8.5
pattern", from his line "Tight throat after dinner, I'm racing for
my words before they vanish."): every hook opens on a concrete
body signal grounded in time, a verb already in motion carries the
effort, one clear object is held the whole way, and the end stays
a live race on that same object. The Tone, Focus, Shape and
Opening picks modulate that structure — flavour, subject,
sentence form, first beat — and never break it; a pick that would
pull the line off the structure loses to it, inside the same
generation, before the line is shown. These tests pin the exact
sentence, its substance and the universality in the block and in
each surface's assembled prompt.
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ai_service

KASRA_SENTENCE = (
    "Land the effort in plain words, keep one object from start to "
    "end, and make every verb fit that object literally, or rewrite "
    "it before showing it."
)

# The rule's four parts, as phrases the bullet itself must carry:
# the plain picturable effort, the banned abstract middle, the one
# object held to the end, the literal verb fits, and the one-read
# gate rewritten inside the same generation.
SUBSTANCE = (
    "trying to name it",
    "words that sound like me",
    "heaviness cannot slip",
    "breath catches",
    "a name fades",
    "second read",
    "same generation",
)

# The universal structure, as phrases the bullet itself must carry:
# the 8.5 example standing as the pattern, the grounded body-signal
# opening, the live-race ending, and the picks' standing under it —
# they modulate, they never break it, and the structure wins.
UNIVERSAL = (
    "whatever the founder's picks say",
    "Tight throat after dinner, I'm racing for my words before they vanish",
    "grounded in time",
    "live race",
    "never break it",
    "the structure wins",
)


def _run(coro):
    return asyncio.run(coro)


def test_the_shared_block_carries_kasras_sentence_verbatim():
    block = ai_service._spoken_line_rules_block()
    assert KASRA_SENTENCE in block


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


def test_the_hook_snap_prompts_carry_the_rule(monkeypatch):
    """The Hook + CTA draft prompt and its bake-off prompt both
    assemble from the shared block, so both carry the rule."""
    hook_reply = {
        "hook_line": "I'm trying to clear my head before bed but my thoughts race.",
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
    assert KASRA_SENTENCE in draft_prompts[0]
    for phrase in UNIVERSAL:
        assert phrase in draft_prompts[0], f"{phrase!r} missing from the hook draft prompt"
    bakeoff_prompts = _prompts_for(calls, "Creative plan hook candidates")
    assert bakeoff_prompts, "the bake-off call never happened"
    assert KASRA_SENTENCE in bakeoff_prompts[0]
    for phrase in UNIVERSAL:
        assert phrase in bakeoff_prompts[0], f"{phrase!r} missing from the bake-off prompt"


def test_the_plan_prompts_carry_the_rule(monkeypatch):
    """The Create plan prompt and its bake-off prompt both carry
    the rule (the plan dict is returned for every call, the proven
    shape from test_craft_gap_prompts)."""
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
    assert KASRA_SENTENCE in plan_prompts[0]
    for phrase in UNIVERSAL:
        assert phrase in plan_prompts[0], f"{phrase!r} missing from the plan prompt"
    bakeoff_prompts = _prompts_for(recorded, "Creative plan hook candidates")
    assert bakeoff_prompts, "the plan bake-off call never happened"
    assert KASRA_SENTENCE in bakeoff_prompts[0]
    for phrase in UNIVERSAL:
        assert phrase in bakeoff_prompts[0], f"{phrase!r} missing from the plan bake-off prompt"


def test_the_strategy_prompt_carries_the_rule(monkeypatch):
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
    assert KASRA_SENTENCE in captured["Video strategy"]
    for phrase in UNIVERSAL:
        assert phrase in captured["Video strategy"], f"{phrase!r} missing from the strategy prompt"


def test_the_hook_rewrite_prompt_carries_the_rule(monkeypatch):
    """The rewrite helper rewrites hooks, so its assembled prompt
    carries the rule too — the trigger line itself is the input."""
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
    assert KASRA_SENTENCE in captured["prompt"]
    for phrase in UNIVERSAL:
        assert phrase in captured["prompt"], f"{phrase!r} missing from the rewrite prompt"
