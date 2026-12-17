"""The picked Moment becomes the cover text's source (Kasra's order,
Nov 30 2026, folded into the text cover round).

The claims under test:

  * On the HookSnap surface, when a Moment resolves for the project
    (the stored pick, or the first standing moment the page rests
    on), the post kit's cover instruction names that moment as the
    cover's source and directs a SHARPENED REWRITE of it — punchy,
    in the cover's own racing style, the situation recognisable in
    fewer, stronger words — never the moment copied word for word
    and never its first words cut short.
  * The cover that ships is the rewrite, not the moment: it differs
    from the moment string itself and still lands inside the
    standing cover band (3 to 5 words, 30 to 35 characters, the
    deterministic cover checks clean).
  * The band still governs: a reply that hands back the moment
    itself, over the caps, fails the kit loudly — the moment is
    never shipped verbatim by slicing.
  * Where no moment resolves — a profile with no moments, or any
    non-HookSnap surface (Create has no Moment pick) — the cover
    prompt carries no moment direction at all.
  * A founder-approved cover that passes the cover charges still
    wins verbatim (ADR 0145) and the moment direction stands down
    when one stands. (Dec 16 2026: the fixtures' covers softened —
    a racing cover is charged now, in a cover as in a hook.)
  * The kit paths hand the generator the project's surface and
    Moment pick: the materials loader's studio read carries both.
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
CAPTION = "That unnamed feeling fading fast, do you chase it too?"
assert 50 <= len(CAPTION) <= 80 and CAPTION.endswith("?")

MOMENT = "Trying to sleep while thoughts race"
FIRST_MOMENT = "After dinner, when the day lands"
# Kasra's example shape: the moment above, sharpened into cover form.
# Dec 9 2026: the comma leaves it — the text-hook formula Kasra
# folded into his cover rule that day bans punctuation anywhere
# in a cover (superseding the comma this fixture carried).
MOMENT_COVER = "Trying to sleep thoughts circling"
assert MOMENT_COVER != MOMENT
assert 30 <= len(MOMENT_COVER) <= 35 and 3 <= len(MOMENT_COVER.split()) <= 5
assert ai_service._cover_text_issues(MOMENT_COVER) == []

LONG_MOMENT = "Lying awake at midnight while my thoughts keep racing"
assert ai_service._cover_text_issues(LONG_MOMENT)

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
    "usage_moments": [FIRST_MOMENT, MOMENT],
}

HOOK_PROJECT = {
    "hook_line": HOOK,
    "script": "",
    "cta": "Speak one entry tonight.",
    "objective": "address_user_problem",
    "audience": "people who lose the word for what they feel",
    "demo_brief": "Show the entry being spoken, then named.",
    "kind": "hook_cta",
    "surface": "hook_cta",
    "hook_moment": MOMENT,
}

BLOCK_PHRASES = (
    "COVER FROM THE MOMENT",
    "sharpened rewrite",
    "Never the moment copied word for word",
    "a rewrite, not a truncation",
    "3 to 5 words",
    "30 to 35 characters",
)


def _patch_kit_chat(monkeypatch, reply):
    chat = AsyncMock(return_value=reply)
    monkeypatch.setattr(ai_service, "_chat_json", chat)
    monkeypatch.setattr(
        hashtag_volume, "lookup_hashtag_counts", AsyncMock(return_value={})
    )
    return chat


def _kit_reply(cover=MOMENT_COVER):
    return {
        "caption": CAPTION,
        "hashtags": [
            "#alexithymia", "#emotions", "#journaling",
            "#mentalhealth", "#selfawareness", "#voicenotes",
        ],
        "cover_text": cover,
    }


def test_picked_moment_prompts_a_sharpened_rewrite_and_ships_it(monkeypatch):
    chat = _patch_kit_chat(monkeypatch, _kit_reply())
    kit = asyncio.run(ai_service.generate_post_kit(HOOK_PROJECT, PROFILE))
    prompt = chat.call_args.kwargs["prompt"]
    # The instruction names the picked moment as the cover's source.
    assert MOMENT in prompt
    for phrase in BLOCK_PHRASES:
        assert phrase in prompt, phrase
    # What ships is the rewrite: the moment's situation in cover
    # form, never the moment string itself, inside the band.
    assert kit["cover_text"] == MOMENT_COVER
    assert kit["cover_text"] != MOMENT
    assert ai_service._cover_text_issues(kit["cover_text"]) == []


def test_unstored_pick_rests_on_the_first_standing_moment(monkeypatch):
    project = {k: v for k, v in HOOK_PROJECT.items() if k != "hook_moment"}
    chat = _patch_kit_chat(monkeypatch, _kit_reply())
    asyncio.run(ai_service.generate_post_kit(project, PROFILE))
    prompt = chat.call_args.kwargs["prompt"]
    assert "COVER FROM THE MOMENT" in prompt
    assert FIRST_MOMENT in prompt


def test_no_moments_on_the_profile_no_moment_direction(monkeypatch):
    profile = {**PROFILE, "usage_moments": []}
    chat = _patch_kit_chat(monkeypatch, _kit_reply(cover="Reaching to name it"))
    asyncio.run(ai_service.generate_post_kit(HOOK_PROJECT, profile))
    prompt = chat.call_args.kwargs["prompt"]
    assert "COVER FROM THE MOMENT" not in prompt
    assert MOMENT not in prompt


def test_create_surface_gets_no_moment_direction(monkeypatch):
    # Create has no Moment pick: even with a stored hook_moment on
    # the row and moments on the profile, its cover generation is
    # byte-identical to today — no block, and the moment never named
    # as the cover's source.
    for surface in ("wizard", "", None):
        project = {**HOOK_PROJECT, "surface": surface}
        chat = _patch_kit_chat(monkeypatch, _kit_reply(cover="Reaching to name it"))
        asyncio.run(ai_service.generate_post_kit(project, PROFILE))
        prompt = chat.call_args.kwargs["prompt"]
        assert "COVER FROM THE MOMENT" not in prompt


def test_an_over_cap_verbatim_moment_fails_the_kit_loudly(monkeypatch):
    project = {**HOOK_PROJECT, "hook_moment": LONG_MOMENT}
    profile = {**PROFILE, "usage_moments": [LONG_MOMENT]}
    _patch_kit_chat(monkeypatch, _kit_reply(cover=LONG_MOMENT))
    with pytest.raises(RuntimeError, match="cover text failed the cover rules"):
        asyncio.run(ai_service.generate_post_kit(project, profile))


def test_an_approved_cover_wins_and_the_moment_stands_down(monkeypatch):
    project = {**HOOK_PROJECT, "cover_text": "Reaching to name it"}
    chat = _patch_kit_chat(monkeypatch, _kit_reply())
    kit = asyncio.run(ai_service.generate_post_kit(project, PROFILE))
    prompt = chat.call_args.kwargs["prompt"]
    assert "COVER FROM THE MOMENT" not in prompt
    assert kit["cover_text"] == "Reaching to name it"


def test_the_kit_loader_hands_over_surface_and_moment(monkeypatch):
    async def fake_fetch_one(sql, params=()):
        raise AssertionError(f"unexpected query: {sql}")

    monkeypatch.setattr(post_kit_router, "_fetch_one", fake_fetch_one)
    monkeypatch.setattr(post_kit_router, "_require_configured", lambda: None)
    # The loader serves the materials from the render's own frozen
    # record (migration step 26): the surface and the resolved
    # Moment pick ride the generation row itself, and no project
    # read stands behind them — the fake above refuses every query
    # (this row carries no profile either, so none is fetched).
    generation_row = {
        "studio_project_id": "project-1",
        "brand_profile_id": None,
        **{key: HOOK_PROJECT.get(key) for key in (
            "hook_line", "script", "cta", "objective", "audience",
            "demo_brief", "kind", "surface", "hook_moment")},
    }
    project, profile = asyncio.run(
        post_kit_router._load_post_kit_materials(generation_row, "user-1")
    )
    assert project["surface"] == "hook_cta"
    assert project["hook_moment"] == MOMENT
