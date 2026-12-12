"""The corrective retry (Kasra's order, Dec 11 2026): "apply these
on all components that needs it."

Kasra hit the belief-breaking refusal live: a generation seat
checked the writer's reply, the reply failed, and the whole tap
failed with the reason -- the writer never heard why. The seats
that already handed the reason back (the hook draft and coverage
loops, the clearer-hook / middle-line / whole-script rewrites, the
cover suggestion, the plan gates) keep their shape. Three seats
refused on the first failing reply and gain the pattern here:

  * the plan-less strategy acceptance in `generate_video_strategy`
    (spoken ceilings + the Opening Tools lead/charges checks),
  * `generate_post_kit` (hashtag gate, model-cover formula,
    missing / over-limit / linked description),
  * `generate_caption_preview` (missing / over-limit / linked
    description).

At each seat the exact refusal reason is handed back to the writer
inside the SAME call and the reply is rewritten, two corrective
rounds (three writes) inside the standing call budgets -- the
rewrite seats' bound. The checks are exactly as strict: a reply
still failing after the corrections raises the standing error,
and the write count never exceeds three.
"""
import asyncio
import sys
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ai_service
import hashtag_volume


def _run(coro):
    return asyncio.run(coro)


class _Sequence:
    """A `_chat_json` stub handing back one reply per call, in
    order, and remembering every prompt it was asked with."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.prompts = []

    async def __call__(self, system_message=None, prompt=None,
                       context=None, **kwargs):
        self.prompts.append(prompt or "")
        return self.replies[min(len(self.prompts) - 1,
                                 len(self.replies) - 1)]


# ------------------------------------------------------------- strategy

BELIEF_DRAFT = "You don't need a perfect word to name this feeling."
NO_LEAD = "I'm racing to name this tight feeling before it slips."
CHARGED_SCRIPT = (
    "Every night, this costs me sleep. "
    "I speak three words out loud. "
    "Holding it in costs me more. "
    "Now the tightness eases. "
    "I wonder what word comes next."
)
TOOLS = {"belief": "on", "charges": "on"}


def _strategy_reply(hook_line, middle_script):
    return {
        "strategy_summary": "s", "audience_problem": "p",
        "emotional_triggers": ["t"], "hook_concept": "c",
        "hook_line": hook_line, "hook_promise": "p",
        "hook_action": "a", "messaging_pillars": ["m"],
        "primary_feature": "f", "desired_outcome": "o",
        "mechanism_beat": "mb", "payoff_beat": "pb",
        "differentiation_beat": "b",
        "scene": {"location": "kitchen"},
        "performance": {"movement": "still"},
        "segments": [
            {"index": 0, "role": "hook", "seconds": 3,
             "goal": "g", "script": hook_line, "action": "a"},
            {"index": 1, "role": "middle", "seconds": 17,
             "goal": "g", "script": middle_script, "action": "a"},
        ],
    }


def _run_strategy(monkeypatch, replies):
    chat = _Sequence(replies)
    monkeypatch.setattr(ai_service, "_chat_json", chat)
    result = _run(ai_service.generate_video_strategy(
        profile={"brand_name": "Test"},
        template={"name": "T", "hook_seconds": 3},
        hook_seconds=3, total_duration=20,
        opening_tools=TOOLS))
    return result, chat


class TestTheStrategyCorrection:
    def test_a_leadless_first_strategy_is_corrected_in_the_same_tap(
            self, monkeypatch):
        result, chat = _run_strategy(monkeypatch, [
            _strategy_reply(NO_LEAD, CHARGED_SCRIPT),
            _strategy_reply(BELIEF_DRAFT, CHARGED_SCRIPT),
        ])
        assert result["hook_line"] == BELIEF_DRAFT
        assert len(chat.prompts) == 2
        # The exact refusal reason reached the writer.
        assert "CORRECTION" in chat.prompts[1]
        assert "challenges no belief" in chat.prompts[1]

    def test_an_overlong_first_strategy_is_corrected_in_the_same_tap(
            self, monkeypatch):
        result, chat = _run_strategy(monkeypatch, [
            _strategy_reply(BELIEF_DRAFT, CHARGED_SCRIPT * 10),
            _strategy_reply(BELIEF_DRAFT, CHARGED_SCRIPT),
        ])
        assert result["hook_line"] == BELIEF_DRAFT
        assert len(chat.prompts) == 2
        assert "CORRECTION" in chat.prompts[1]
        assert "ceiling" in chat.prompts[1]

    def test_a_strategy_still_missing_the_lead_raises_the_standing_error(
            self, monkeypatch):
        chat = _Sequence([_strategy_reply(NO_LEAD, CHARGED_SCRIPT)])
        monkeypatch.setattr(ai_service, "_chat_json", chat)
        with pytest.raises(RuntimeError) as excinfo:
            _run(ai_service.generate_video_strategy(
                profile={"brand_name": "Test"},
                template={"name": "T", "hook_seconds": 3},
                hook_seconds=3, total_duration=20,
                opening_tools=TOOLS))
        assert "missed the founder's standing Opening Tools" in str(
            excinfo.value)
        assert "challenges no belief" in str(excinfo.value)
        # One write plus two corrective rounds, never more.
        assert len(chat.prompts) == 3


# ------------------------------------------------------------- post kit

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
KIT_CAPTION = "I stopped fighting my phone and cleared one list instead \u2014 you?"
GOOD_TAGS = ["#doomscrolling", "#productivitytok", "#productivity",
             "#FocusTimer", "#deepwork"]


def _kit(cover_text, tags=GOOD_TAGS, caption=KIT_CAPTION):
    return {"caption": caption, "hashtags": tags,
            "cover_text": cover_text}


def _run_kit(monkeypatch, replies):
    chat = _Sequence(replies)
    monkeypatch.setattr(ai_service, "_chat_json", chat)
    monkeypatch.setattr(
        hashtag_volume, "lookup_hashtag_counts",
        AsyncMock(return_value={}))
    result = _run(ai_service.generate_post_kit(KIT_PROJECT, KIT_PROFILE))
    return result, chat


class TestThePostKitCorrection:
    def test_a_cover_off_the_formula_is_corrected_in_the_same_tap(
            self, monkeypatch):
        result, chat = _run_kit(monkeypatch, [
            _kit("One list, not eleven"),
            _kit("One list not eleven"),
        ])
        assert result["cover_text"] == "One list not eleven"
        assert len(chat.prompts) == 2
        # The exact refusal reason reached the writer.
        assert "CORRECTION" in chat.prompts[1]
        assert "carries punctuation" in chat.prompts[1]

    def test_a_short_tag_pool_is_corrected_in_the_same_tap(
            self, monkeypatch):
        result, chat = _run_kit(monkeypatch, [
            _kit("One list not eleven", tags=["#one", "#two", "#three"]),
            _kit("One list not eleven"),
        ])
        assert result["hashtags"] == GOOD_TAGS
        assert len(chat.prompts) == 2
        assert "CORRECTION" in chat.prompts[1]
        assert "exactly 5 hashtags" in chat.prompts[1]

    def test_a_linked_caption_is_corrected_in_the_same_tap(
            self, monkeypatch):
        result, chat = _run_kit(monkeypatch, [
            _kit("One list not eleven",
                 caption="Cleared one list. Get it at https://example.com."),
            _kit("One list not eleven"),
        ])
        assert result["caption"] == KIT_CAPTION
        assert len(chat.prompts) == 2
        assert "CORRECTION" in chat.prompts[1]
        assert "no link" in chat.prompts[1]

    def test_a_kit_still_off_the_formula_raises_the_standing_error(
            self, monkeypatch):
        chat = _Sequence([_kit("One list, not eleven")])
        monkeypatch.setattr(ai_service, "_chat_json", chat)
        monkeypatch.setattr(
            hashtag_volume, "lookup_hashtag_counts",
            AsyncMock(return_value={}))
        with pytest.raises(RuntimeError) as excinfo:
            _run(ai_service.generate_post_kit(KIT_PROJECT, KIT_PROFILE))
        assert "Post kit cover text failed the cover rules" in str(
            excinfo.value)
        assert len(chat.prompts) == 3


# ------------------------------------------------------- caption preview

DESCRIPTION = (
    "Replaying the whole day in your head at bedtime is not rest \u2014 it "
    "is your mind holding every unfinished moment open at once. Here "
    "is the way out, and it takes one minute. Say the day out loud, "
    "one sentence per moment, exactly as it comes."
)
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
LINKED = "Said it out loud. Get the app at https://example.com."


class TestTheCaptionPreviewCorrection:
    def test_a_linked_first_description_is_corrected_in_the_same_tap(
            self, monkeypatch):
        chat = _Sequence([{"caption": LINKED}, {"caption": DESCRIPTION}])
        monkeypatch.setattr(ai_service, "_chat_json", chat)
        out = _run(ai_service.generate_caption_preview(
            PREVIEW_PROJECT, PREVIEW_PROFILE))
        assert out == {"caption": DESCRIPTION}
        assert len(chat.prompts) == 2
        # The exact refusal reason reached the writer.
        assert "CORRECTION" in chat.prompts[1]
        assert "no link" in chat.prompts[1]

    def test_an_overlong_first_description_is_corrected_in_the_same_tap(
            self, monkeypatch):
        chat = _Sequence([
            {"caption": "The day replays. " * 130},
            {"caption": DESCRIPTION},
        ])
        monkeypatch.setattr(ai_service, "_chat_json", chat)
        out = _run(ai_service.generate_caption_preview(
            PREVIEW_PROJECT, PREVIEW_PROFILE))
        assert out == {"caption": DESCRIPTION}
        assert len(chat.prompts) == 2
        assert "CORRECTION" in chat.prompts[1]
        assert "2,200" in chat.prompts[1]

    def test_a_preview_still_carrying_a_link_raises_the_standing_error(
            self, monkeypatch):
        chat = _Sequence([{"caption": LINKED}])
        monkeypatch.setattr(ai_service, "_chat_json", chat)
        with pytest.raises(RuntimeError) as excinfo:
            _run(ai_service.generate_caption_preview(
                PREVIEW_PROJECT, PREVIEW_PROFILE))
        assert "must carry no link" in str(excinfo.value)
        assert len(chat.prompts) == 3
