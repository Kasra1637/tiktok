"""The first post-kit description must land at regenerate quality
(Kasra's order, Nov 30 2026), and the description itself is the long,
valuable kind (Kasra's order, Dec 5 2026).

The trace these pins stand on: the frozen kit written at render
completion and the kit written by Regenerate are the SAME call — one
materials loader (`routers.post_kit._load_post_kit_materials`), one
generator (`ai_service.generate_post_kit`) — so the first attempt
already receives everything Regenerate has. The weakness was never
missing context; it was the shared caption instruction, which let a
vague, generic caption pass every gate. And the HookSnap caption
preview carried a hand-copied second version of that instruction —
the drift hazard. The claims under test:

  * Completion and Regenerate hand the generator identical materials
    (the render's hook, script, CTA and plan fields, the full profile).
  * Every description path — the kit and the preview — draws its
    instruction from ONE shared spec (`ai_service._caption_spec`).
  * The shared spec carries Kasra's Dec 5 2026 shape: the description
    TEACHES what the clip teaches, carries at least as much value as
    the video itself and goes deeper than the clip's seconds allow,
    matches THIS clip exactly (the stranger rule and the
    match-this-hook rule from Nov 30 2026 stand inside it), carries
    NO link, and is never over TikTok's 2,200-character posting
    limit. The old 50-to-80 frame and the forced closing '?' are
    gone — length is free under the limit, and a closing question is
    welcome but never required.
  * The deterministic gates: a description over 2,200 characters
    raises, a description carrying a URL raises, and the five
    hashtags are selected in their own field, outside the
    description.
"""
import asyncio
import sys
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ai_service
import hashtag_volume
from routers import post_kit as post_kit_router

HOOK = "Tight throat after dinner, I'm racing for my words before they vanish."
SCRIPT = "I say the feeling out loud once, before the moment moves on."
# The Dec 5 2026 shape: a long description that teaches the thing the
# clip shows — the naming race, why saying it out loud works, and how
# to do it tonight — grounded in this clip's own hook and script. It
# ends on a plain statement, not a forced question, and carries no
# link.
EXAMPLE_DESCRIPTION = (
    "That tight throat after dinner is not you being dramatic. It is a "
    "feeling that has not been named yet, and unnamed feelings do not "
    "fade — they sit in your body and keep asking for attention. "
    "Here is what helps, and it takes less than a minute. First, stop "
    "trying to write it perfectly. Writing asks for the right words "
    "before you know them. Speaking does not. Say the feeling out loud "
    "once, exactly as it comes, before the moment moves on: flat, "
    "heavy, wired, numb — the rough word is close enough to start. "
    "Second, listen to what you just said. Hearing your own voice say "
    "it turns a body sensation into a name you can hold, and a named "
    "feeling is one you can answer instead of chase. Third, do it the "
    "same night it happens. The race in this clip is real: wait until "
    "morning and the words have already slipped. You do not need the "
    "perfect name tonight. You need the first honest one, said out "
    "loud while it is still yours."
)
assert len(EXAMPLE_DESCRIPTION) <= 2200
assert not EXAMPLE_DESCRIPTION.endswith("?")
assert "http" not in EXAMPLE_DESCRIPTION

PROJECT = {
    "hook_line": HOOK,
    "script": SCRIPT,
    "cta": "Speak one entry tonight.",
    "objective": "address_user_problem",
    "audience": "people who lose the word for what they feel",
    "demo_brief": "Show the entry being spoken, then named.",
    "kind": "hook_cta",
}
PROFILE = {
    "id": "app-1",
    "brand_name": "Vocolens",
    "status": "approved",
    "brand_description": "Speak your journal entry instead of writing it.",
    "app_category": "Wellness",
    "target_audience": ["people who lose the word for what they feel"],
    "ideal_customer_profile": "Someone who feels plenty and names little.",
    "tone_voice": "Plain, warm, first person.",
    "differentiation": "Names the feeling from your own voice.",
    "core_features": ["Voice entries", "Emotion naming"],
    "primary_use_cases": ["Naming a feeling before it fades"],
    "usage_moments": ["After dinner, when the day lands"],
}

STRANGER_PHRASES = (
    "words a stranger recognizes from their own life",
    "reading the description cold, must come away having "
    "learned the thing",
)
MATCH_PHRASES = (
    "the same effort and the same object the hook names",
    "never a generic description that could sit under any clip",
)
DOCTRINE_PHRASES = (
    "TEACHES what this clip teaches",
    "at least as much value as the video itself",
    "go deeper than the clip\u2019s seconds allow",
    "Never narrate the recording, the place, or using the app",
    "never make the app the description\u2019s subject",
    "never over TikTok\u2019s 2,200-character posting limit",
    "No link stands in the description",
    "the product link lives in the profile\u2019s bio",
    "a welcome close, never a required one",
)


def _patch_kit_chat(monkeypatch, reply):
    chat = AsyncMock(return_value=reply)
    monkeypatch.setattr(ai_service, "_chat_json", chat)
    monkeypatch.setattr(
        hashtag_volume, "lookup_hashtag_counts", AsyncMock(return_value={})
    )
    return chat


def _kit_reply(caption=EXAMPLE_DESCRIPTION):
    return {
        "caption": caption,
        "hashtags": [
            "#alexithymia", "#emotions", "#journaling",
            "#mentalhealth", "#selfawareness", "#voicenotes",
        ],
        "cover_text": "Reaching to name it",
    }


# -- the shared spec ---------------------------------------------------


def test_the_shared_spec_carries_the_teaching_doctrine():
    spec = ai_service._caption_spec()
    for phrase in DOCTRINE_PHRASES + STRANGER_PHRASES + MATCH_PHRASES:
        assert phrase in spec, phrase


def test_the_shared_spec_drops_the_old_short_frame():
    spec = ai_service._caption_spec()
    assert "50 to 80" not in spec
    assert "SELLS THE WATCH" not in spec
    assert "final character must be" not in spec


def test_kit_and_preview_prompts_carry_the_identical_spec(monkeypatch):
    kit_chat = _patch_kit_chat(monkeypatch, _kit_reply())
    asyncio.run(ai_service.generate_post_kit(PROJECT, PROFILE))
    kit_prompt = kit_chat.call_args.kwargs["prompt"]
    preview_chat = AsyncMock(return_value={"caption": EXAMPLE_DESCRIPTION})
    monkeypatch.setattr(ai_service, "_chat_json", preview_chat)
    asyncio.run(ai_service.generate_caption_preview(PROJECT, PROFILE))
    preview_prompt = preview_chat.call_args.kwargs["prompt"]
    # One builder, interpolated whole into both prompts: the two
    # description paths cannot drift apart again.
    assert ai_service._caption_spec() in kit_prompt
    assert ai_service._caption_spec() in preview_prompt
    # Neither prompt still teaches the old short frame.
    assert "50 to 80" not in kit_prompt
    assert "50 to 80" not in preview_prompt


# -- the first attempt's material --------------------------------------


def test_first_attempt_prompt_carries_the_full_render_material(monkeypatch):
    chat = _patch_kit_chat(monkeypatch, _kit_reply())
    asyncio.run(ai_service.generate_post_kit(PROJECT, PROFILE))
    prompt = chat.call_args.kwargs["prompt"]
    # The hook's own words and the script reach the model verbatim —
    # the material the description must match.
    assert HOOK in prompt
    assert SCRIPT in prompt
    # Every context field the loader and generator carry, named.
    for field in (
        "app_name", "description", "app_category", "audience", "voice",
        "differentiators", "features", "use_moments", "hook_line",
        "script", "call_to_action", "plan_objective", "plan_audience",
        "demo_brief",
    ):
        assert f'"{field}"' in prompt, field


def test_completion_and_regenerate_hand_the_generator_identical_materials(
    monkeypatch,
):
    profile_row = dict(PROFILE)
    # The generation row carries the render's own frozen record
    # (migration step 26), stamped at submit from the project's
    # words: both kit paths ground in that record, never in the
    # live project, so the stub row carries it the way submit
    # writes it.
    generation_row = {
        "post_kit": None,
        "studio_project_id": "project-1",
        "brand_profile_id": "profile-1",
        "status": "completed",
        **{key: PROJECT.get(key) for key in (
            "hook_line", "script", "cta", "objective", "audience",
            "demo_brief", "kind", "surface", "hook_moment")},
    }

    async def fake_fetch_one(sql, params=()):
        if "FROM brand_profiles" in sql:
            return profile_row
        if "FROM generations" in sql:
            return generation_row
        raise AssertionError(f"unexpected query: {sql}")

    async def fake_execute(sql, params=()):
        return None

    async def fake_log(kind, _type, _model, fn, user_id, **kwargs):
        return await fn()

    monkeypatch.setattr(post_kit_router, "_fetch_one", fake_fetch_one)
    monkeypatch.setattr(post_kit_router, "_execute", fake_execute)
    monkeypatch.setattr(post_kit_router, "_log_model_call", fake_log)

    handed = []

    async def fake_generate_post_kit(project, profile):
        handed.append((project, profile))
        return {"caption": EXAMPLE_DESCRIPTION, "hashtags": [], "cover_text": "x"}

    monkeypatch.setattr(
        ai_service, "generate_post_kit", fake_generate_post_kit)

    # The first attempt: the frozen write at render completion.
    asyncio.run(post_kit_router._maybe_write_post_kit("gen-1", "user-1"))
    # Regenerate: the same generation, the founder's later click.
    generation_row["post_kit"] = '{"caption": "an earlier kit"}'
    asyncio.run(post_kit_router.regenerate_post_kit("gen-1", "user-1"))

    assert len(handed) == 2
    first_project, first_profile = handed[0]
    second_project, second_profile = handed[1]
    assert first_project == second_project
    assert first_profile == second_profile
    # The shared materials, named: the render's own words and plan,
    # and the full profile row.
    for field in (
        "hook_line", "script", "cta", "objective", "audience", "demo_brief",
    ):
        assert first_project[field] == PROJECT[field], field
    assert first_profile == PROFILE


# -- the gates ----------------------------------------------------------


def test_a_long_teaching_description_ships_verbatim_with_tags_outside_it(
    monkeypatch,
):
    _patch_kit_chat(monkeypatch, _kit_reply())
    out = asyncio.run(ai_service.generate_post_kit(PROJECT, PROFILE))
    assert out["caption"] == EXAMPLE_DESCRIPTION
    assert "#" not in out["caption"]
    # The research is silent here, so the pool's first five ship in
    # their own field — the description's count never includes them.
    assert out["hashtags"] == [
        "#alexithymia", "#emotions", "#journaling",
        "#mentalhealth", "#selfawareness",
    ]


def test_a_short_plain_description_ships_too(monkeypatch):
    # The old floor is gone with the old frame: a short description
    # that ends on a plain statement is valid copy now.
    short = "Said it out loud after dinner. It finally had a name."
    _patch_kit_chat(monkeypatch, _kit_reply(caption=short))
    out = asyncio.run(ai_service.generate_post_kit(PROJECT, PROFILE))
    assert out["caption"] == short


def test_a_description_over_the_posting_limit_never_ships(monkeypatch):
    over = "The feeling fades fast. " * 100  # 2,400 characters
    assert len(over) > 2200
    _patch_kit_chat(monkeypatch, _kit_reply(caption=over))
    with pytest.raises(RuntimeError):
        asyncio.run(ai_service.generate_post_kit(PROJECT, PROFILE))


def test_a_description_carrying_a_link_never_ships(monkeypatch):
    linked = EXAMPLE_DESCRIPTION + " Get it at https://example.com/app today."
    _patch_kit_chat(monkeypatch, _kit_reply(caption=linked))
    with pytest.raises(RuntimeError):
        asyncio.run(ai_service.generate_post_kit(PROJECT, PROFILE))
