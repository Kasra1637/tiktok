"""The caption completeness gate + the post-kit cut-off recovery
(Kasra's order, Dec 12 2026).

Kasra's live HookSnap kit stood at 111 of 2,200 characters,
stopping mid-thought on "…note body", and shipped as finished
copy; and remaking post copy on a finished render failed
outright with the raw transport error — "Post kit was cut off
after 12000 tokens (finish_reason=length) before the JSON
closed." The claims under test:

  * A caption that stops mid-thought is corrected inside the
    same generation flow on every caption path — the post kit
    (the frozen write at render completion and Regenerate are
    one generator) and the HookSnap caption preview — with the
    exact reason handed back to the writer.
  * A write cut off before its JSON closed recovers inside
    the same tap under a part-by-part budget charge; a flow
    cut off on every write raises the standing budget error,
    never the raw cut-off text.
  * The caption seats' truncation retry inside _chat_json no
    longer orders every string under 25 words — the note that
    shrank descriptions toward the short captions above —
    while the standing note survives for every other seat.
  * The standing rules stand: the 2,200-character limit, no
    link in the caption, the hashtags in their own field, and
    length free under the limit for a description that ends
    on a finished sentence.
"""
import asyncio
import json
import sys
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ai_service
import hashtag_volume


def _run(coro):
    return asyncio.run(coro)


class _ScriptedChat:
    """A `_chat_json` stub playing one action per call, in
    order — a reply dict to return, or an exception to raise —
    and remembering every prompt and keyword set it was asked
    with."""

    def __init__(self, actions):
        self.actions = list(actions)
        self.prompts = []
        self.kwargs = []

    async def __call__(self, system_message=None, prompt=None,
                       context=None, **kwargs):
        self.prompts.append(prompt or "")
        self.kwargs.append(kwargs)
        action = self.actions[min(len(self.prompts) - 1,
                                  len(self.actions) - 1)]
        if isinstance(action, Exception):
            raise action
        return action


# ------------------------------------------------------------- fixtures

KIT_PROJECT = {
    "hook_line": "You do not have a focus problem.",
    "script": "You have too many lists, and every one of them asks for you.",
    "cta": "Clear one list by hand today.",
    "objective": "address_user_problem",
    "audience": "people with too many lists",
}
KIT_PROFILE = {
    "id": "app-1",
    "brand_name": "FocusTimer",
    "status": "approved",
    "brand_description": "One list, not eleven.",
    "app_category": "productivity",
    "target_audience": ["people with too many lists"],
    "claims_banned": ["cures ADHD"],
}
FULL_CAPTION = (
    "I stopped keeping eleven lists and cleared one list by hand "
    "instead. Here is why it works. Every list you keep open asks "
    "for a little of you each time you see it, and eleven of them "
    "ask all day. Clearing one list by hand takes five quiet "
    "minutes: read it once, do the one thing that matters, and "
    "let the rest wait until tomorrow. By the third evening the "
    "noise drops, because one finished list stops asking. Start "
    "with the shortest list you own tonight."
)
# Kasra's live shape: the words run, then stop mid-thought with
# no finished sentence — "…note body" and nothing after it.
CUT_OFF_CAPTION = (
    "I stopped keeping eleven lists last week and cleared the "
    "first one by hand after dinner, and the part nobody tells "
    "you is how you note body"
)
GOOD_TAGS = ["#doomscrolling", "#productivitytok", "#productivity",
             "#FocusTimer", "#deepwork"]
RAW_CUT_OFF = (
    "Post kit was cut off after 12000 tokens "
    "(finish_reason=length) before the JSON closed"
)


def _kit(caption=FULL_CAPTION):
    return {"caption": caption, "hashtags": GOOD_TAGS,
            "cover_text": "One list not eleven"}


def _run_kit(monkeypatch, actions):
    chat = _ScriptedChat(actions)
    monkeypatch.setattr(ai_service, "_chat_json", chat)
    monkeypatch.setattr(
        hashtag_volume, "lookup_hashtag_counts",
        AsyncMock(return_value={}))
    return chat


# ------------------------------------------------------------- the gate


class TestTheCompletenessGate:
    @pytest.mark.parametrize("caption", [
        "It finally had a name.",
        "I cleared one list instead — you?",
        'She said "it is done."',
        "One list (cleared by hand).",
        "And then it just fades…",
    ])
    def test_finished_endings_pass(self, caption):
        assert ai_service._caption_ends_finished(caption)

    @pytest.mark.parametrize("caption", [
        "…and the part nobody tells you is how you note body",
        "and then I",
        "the whole list,",
        "step one: open the",
        "",
    ])
    def test_cut_off_endings_fail(self, caption):
        assert not ai_service._caption_ends_finished(caption)


# ------------------------------------------------------------- post kit


class TestThePostKitCaptionGate:
    def test_a_cut_off_caption_is_corrected_in_the_same_tap(
            self, monkeypatch):
        chat = _run_kit(monkeypatch, [
            _kit(caption=CUT_OFF_CAPTION), _kit()])
        result = _run(ai_service.generate_post_kit(
            KIT_PROJECT, KIT_PROFILE))
        assert result["caption"] == FULL_CAPTION
        assert result["hashtags"] == GOOD_TAGS
        assert len(chat.prompts) == 2
        # The exact refusal reason reached the writer.
        assert "CORRECTION" in chat.prompts[1]
        assert "stops mid-thought" in chat.prompts[1]
        assert "note body" in chat.prompts[1]

    def test_a_kit_cut_off_on_every_write_raises_the_gate_error(
            self, monkeypatch):
        chat = _run_kit(monkeypatch, [_kit(caption=CUT_OFF_CAPTION)])
        with pytest.raises(RuntimeError) as excinfo:
            _run(ai_service.generate_post_kit(KIT_PROJECT, KIT_PROFILE))
        assert "stops mid-thought" in str(excinfo.value)
        # One write plus two corrective rounds, never more.
        assert len(chat.prompts) == 3


class TestThePostKitCutOffRecovery:
    def test_a_truncated_write_recovers_inside_the_same_tap(
            self, monkeypatch):
        chat = _run_kit(monkeypatch, [
            ai_service.TruncatedResponse(RAW_CUT_OFF), _kit()])
        result = _run(ai_service.generate_post_kit(
            KIT_PROJECT, KIT_PROFILE))
        assert result["caption"] == FULL_CAPTION
        assert len(chat.prompts) == 2
        # The recovery write carries the part-by-part budget.
        assert "CORRECTION" in chat.prompts[1]
        assert "token budget" in chat.prompts[1]
        assert "2,200" in chat.prompts[1]

    def test_a_kit_cut_off_on_every_write_raises_the_budget_error(
            self, monkeypatch):
        chat = _run_kit(monkeypatch, [
            ai_service.TruncatedResponse(RAW_CUT_OFF)])
        with pytest.raises(RuntimeError) as excinfo:
            _run(ai_service.generate_post_kit(KIT_PROJECT, KIT_PROFILE))
        message = str(excinfo.value)
        assert "token budget" in message
        # Never the raw cut-off text the founder used to see.
        assert "12000" not in message
        assert "finish_reason" not in message
        assert len(chat.prompts) == 3

    def test_the_kit_passes_its_own_retry_note(self, monkeypatch):
        chat = _run_kit(monkeypatch, [_kit()])
        _run(ai_service.generate_post_kit(KIT_PROJECT, KIT_PROFILE))
        assert chat.kwargs[0].get("retry_note") == (
            ai_service.POST_KIT_RETRY_NOTE)
        assert "WITHOUT shrinking" in ai_service.POST_KIT_RETRY_NOTE


# ------------------------------------------------------- caption preview

PREVIEW_PROJECT = {
    "hook_line": "I'm trying to clear my head before bed but my thoughts race.",
    "cta": "Speak one entry tonight.",
    "objective": "address_user_problem",
    "audience": "people too tired to write at night",
}
PREVIEW_PROFILE = {
    "id": "app-1",
    "brand_name": "Vocolens",
    "status": "approved",
    "brand_description": "Speak your journal entry instead of writing it.",
    "app_category": "Wellness",
    "target_audience": ["people too tired to write at night"],
    "core_features": ["Voice entries"],
}


class TestTheCaptionPreviewGateAndRecovery:
    def test_a_cut_off_preview_is_corrected_in_the_same_tap(
            self, monkeypatch):
        chat = _ScriptedChat([
            {"caption": CUT_OFF_CAPTION}, {"caption": FULL_CAPTION}])
        monkeypatch.setattr(ai_service, "_chat_json", chat)
        out = _run(ai_service.generate_caption_preview(
            PREVIEW_PROJECT, PREVIEW_PROFILE))
        assert out == {"caption": FULL_CAPTION}
        assert len(chat.prompts) == 2
        assert "CORRECTION" in chat.prompts[1]
        assert "stops mid-thought" in chat.prompts[1]

    def test_a_truncated_preview_recovers_inside_the_same_tap(
            self, monkeypatch):
        chat = _ScriptedChat([
            ai_service.TruncatedResponse(RAW_CUT_OFF),
            {"caption": FULL_CAPTION}])
        monkeypatch.setattr(ai_service, "_chat_json", chat)
        out = _run(ai_service.generate_caption_preview(
            PREVIEW_PROJECT, PREVIEW_PROFILE))
        assert out == {"caption": FULL_CAPTION}
        assert len(chat.prompts) == 2
        assert "token budget" in chat.prompts[1]

    def test_a_preview_cut_off_on_every_write_raises_the_budget_error(
            self, monkeypatch):
        chat = _ScriptedChat([
            ai_service.TruncatedResponse(RAW_CUT_OFF)])
        monkeypatch.setattr(ai_service, "_chat_json", chat)
        with pytest.raises(RuntimeError) as excinfo:
            _run(ai_service.generate_caption_preview(
                PREVIEW_PROJECT, PREVIEW_PROFILE))
        message = str(excinfo.value)
        assert "token budget" in message
        assert "12000" not in message
        assert "finish_reason" not in message
        assert len(chat.prompts) == 3

    def test_the_preview_passes_its_own_retry_note(self, monkeypatch):
        chat = _ScriptedChat([{"caption": FULL_CAPTION}])
        monkeypatch.setattr(ai_service, "_chat_json", chat)
        _run(ai_service.generate_caption_preview(
            PREVIEW_PROJECT, PREVIEW_PROFILE))
        assert chat.kwargs[0].get("retry_note") == (
            ai_service.CAPTION_PREVIEW_RETRY_NOTE)


# ------------------------------------------------- the _chat_json note


class _Response:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status
        self.text = json.dumps(payload)

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self._payload


class _Recorder:
    """Stands in for httpx.AsyncClient and records the payloads
    it is given (the test_ai_json_calls pattern)."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.payloads = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def post(self, url, headers=None, json=None):
        self.payloads.append(json)
        payload = self.responses[min(len(self.payloads) - 1,
                                     len(self.responses) - 1)]
        if isinstance(payload, _Response):
            return payload
        return _Response(payload)


def _completion(content, finish_reason="stop"):
    return {"choices": [{"finish_reason": finish_reason,
                         "message": {"content": content}}]}


def _patch_client(monkeypatch, responses):
    rec = _Recorder(responses)
    monkeypatch.setattr(ai_service.httpx, "AsyncClient",
                        lambda *a, **k: rec)
    monkeypatch.setattr(ai_service, "OPENROUTER_API_KEY", "test")
    return rec


class TestTheRetryNote:
    def test_a_retry_note_replaces_the_shrink_order(self, monkeypatch):
        rec = _patch_client(monkeypatch, [
            _completion('{"caption": "It starts', finish_reason="length"),
            _completion('{"caption": "It starts and lands."}'),
        ])
        result = _run(ai_service._chat_json(
            "sys", "prompt", "Ctx", max_tokens=100,
            retry_note="PART BUDGET NOTE"))
        assert result == {"caption": "It starts and lands."}
        retry_prompt = rec.payloads[1]["messages"][1]["content"]
        assert "PART BUDGET NOTE" in retry_prompt
        assert "under 25 words" not in retry_prompt

    def test_the_standing_note_survives_without_an_override(
            self, monkeypatch):
        rec = _patch_client(monkeypatch, [
            _completion('{"caption": "It starts', finish_reason="length"),
            _completion('{"caption": "It starts and lands."}'),
        ])
        _run(ai_service._chat_json("sys", "prompt", "Ctx",
                                   max_tokens=100))
        retry_prompt = rec.payloads[1]["messages"][1]["content"]
        assert "Keep every string value to under 25 words" in retry_prompt
