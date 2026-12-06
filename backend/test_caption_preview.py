"""The HookSnap caption preview's generator (ADR 0353), under the
Dec 5 2026 description shape.

The claims under test:
  * The preview is ONE description written from the hook line — the
    project's script, when the row carries one, never reaches the
    prompt: the preview is grounded in the hook alone, because on
    HookSnap the hook is the whole spoken piece.
  * The description carries the post kit's own rules as Kasra
    settled them on Dec 5 2026: it teaches what the clip teaches,
    carries no link, and never exceeds TikTok's 2,200-character
    posting limit. The old 50-to-80 frame and the forced closing
    '?' are gone — a short description ending on a plain statement
    is valid. A reply outside the standing rules fails loudly —
    the preview never repairs a bad description into a plausible
    one.
  * A project with no hook line has nothing to preview from.
"""
import asyncio
import sys
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ai_service

DESCRIPTION = (
    "Replaying the whole day in your head at bedtime is not rest — it "
    "is your mind holding every unfinished moment open at once. Here "
    "is the way out, and it takes one minute. Say the day out loud, "
    "one sentence per moment, exactly as it comes. Speaking forces a "
    "line to end; thinking never does. When a sentence lands, that "
    "moment is filed, and your head stops carrying it. Start with "
    "the loudest one, not the first one. By the third or fourth "
    "sentence the racing slows, because each spoken line closes a "
    "loop your thoughts kept reopening. You do not need the perfect "
    "words. You need the first honest sentence, said out loud while "
    "the day is still yours to put down."
)
assert len(DESCRIPTION) <= 2200 and "http" not in DESCRIPTION

HOOK = "I'm trying to clear my head before bed but my thoughts race."
SCRIPT_MARKER = "SCRIPTONLYMARKER the middle nobody should read"

PROJECT = {
    "hook_line": HOOK,
    "script": SCRIPT_MARKER,
    "cta": "Speak one entry tonight.",
    "objective": "address_user_problem",
    "audience": "people too tired to write at night",
}
PROFILE = {
    "id": "app-1",
    "brand_name": "Vocolens",
    "status": "approved",
    "brand_description": "Speak your journal entry instead of writing it.",
    "app_category": "Wellness",
    "target_audience": ["people too tired to write at night"],
    "core_features": ["Voice entries"],
}


def _patch_chat(monkeypatch, reply):
    chat = AsyncMock(return_value=reply)
    monkeypatch.setattr(ai_service, "_chat_json", chat)
    return chat


def test_preview_returns_the_description_under_the_kit_rules(monkeypatch):
    _patch_chat(monkeypatch, {"caption": DESCRIPTION})
    out = asyncio.run(ai_service.generate_caption_preview(PROJECT, PROFILE))
    assert out == {"caption": DESCRIPTION}


def test_preview_no_longer_forces_the_short_frame_or_a_question(monkeypatch):
    short = "Said the day out loud before bed. My head finally quieted."
    _patch_chat(monkeypatch, {"caption": short})
    out = asyncio.run(ai_service.generate_caption_preview(PROJECT, PROFILE))
    assert out == {"caption": short}


def test_preview_is_grounded_in_the_hook_only(monkeypatch):
    chat = _patch_chat(monkeypatch, {"caption": DESCRIPTION})
    asyncio.run(ai_service.generate_caption_preview(PROJECT, PROFILE))
    prompt = chat.call_args.kwargs["prompt"]
    assert HOOK in prompt
    # Hook-only grounding: the project's script is not material for
    # the preview, so its words never reach the model.
    assert "SCRIPTONLYMARKER" not in prompt


def test_preview_requires_a_hook_line(monkeypatch):
    _patch_chat(monkeypatch, {"caption": DESCRIPTION})
    with pytest.raises(RuntimeError):
        asyncio.run(ai_service.generate_caption_preview(
            {**PROJECT, "hook_line": ""}, PROFILE))


@pytest.mark.parametrize("bad", [
    "",                                                     # nothing written
    "The day replays. " * 130,                              # 2,210 chars: over the limit
    "Said it out loud. Get the app at https://example.com.",  # a link inside
])
def test_preview_refuses_a_description_outside_the_rules(monkeypatch, bad):
    assert len(bad) > 2200 or "http" in bad or not bad
    _patch_chat(monkeypatch, {"caption": bad})
    with pytest.raises(RuntimeError):
        asyncio.run(ai_service.generate_caption_preview(PROJECT, PROFILE))
