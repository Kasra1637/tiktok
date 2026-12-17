"""The caption's first line and the cover formula (Kasra's
orders, Dec 9 2026).

Two of the four hook rules Kasra picked from the hook research
he worked through that night:

TIP 9 — the caption's first line is a hook. The Demo + CTA
export post kit's caption used to open with a summary of the
clip. Now the caption spec — the one spec both the kit and the
caption preview are written from — opens with a first line
written as a hook: the clip's subject and its stakes, in plain
words, in the voice of the video's own hook, standing as its
own first line; the teaching that made the caption valuable
follows exactly as it did.

TIP 4 — the cover text takes the text-hook formula, merged
with Kasra's standing cover rule. His rule stands (3–5 words,
the racing verb and the cost, the outcome left open); the
formula folds in: the subject named first in its real name,
then one of the pain, the outcome or a change that is coming;
NO punctuation anywhere; NO joining words (and, but, or); at
most two lines when drawn. The two bans are deterministic —
`_cover_formula_issues`, inside the one cover validation every
drafted cover answers to — so a drafted cover that breaks
them is refused and corrected like any other rule break. A
founder-approved cover that passes the charges still ships
verbatim (ADR 0145); since Kasra's Dec 16 2026 order an
approved cover answers to the same charges before it stands
in the post kit — the verbatim seat no longer bypasses them.
"""

import asyncio


def _run(coro):
    return asyncio.run(coro)


HOOK = "Friday morning in the bakery queue, the words won't come."
SCRIPT = (
    "I move the two sliders for how pleasant and calm I feel, warm paper "
    "bag in my hand. What sets it off is still unclear."
)
CAPTION = "I stopped fighting my phone and cleared one list instead — you?"
assert 50 <= len(CAPTION) <= 80 and CAPTION.endswith("?")


class TestCaptionFirstLine:
    def test_the_spec_opens_with_the_first_line_hook(self):
        import ai_service
        spec = ai_service._caption_spec()
        assert "FIRST LINE is a hook" in spec
        assert "subject and its" in spec and "stakes" in spec
        assert "voice of the clip's own hook" in spec
        # ...and the teaching the caption always carried follows.
        assert "TEACHES" in spec or "teaches" in spec

    def test_the_post_kit_prompt_carries_the_first_line_rule(
            self, monkeypatch):
        import ai_service
        import hashtag_volume
        from unittest.mock import AsyncMock
        captured = {}

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            captured[context] = prompt
            return {
                "caption": CAPTION,
                "hashtags": [
                    "#doomscrolling", "#productivitytok", "#productivity",
                    "#FocusTimer", "#deepwork", "#phonehabits",
                ],
                "cover_text": "One list not eleven",
            }

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        # No volume source in this test: the research stays
        # silent and the kit ships the pool's first five.
        monkeypatch.setattr(
            hashtag_volume, "lookup_hashtag_counts",
            AsyncMock(return_value={}),
        )
        kit = _run(ai_service.generate_post_kit(
            {"hook_line": HOOK, "script": SCRIPT},
            {"brand_name": "Listless"},
        ))
        assert kit["caption"] == CAPTION
        prompt = captured["Post kit"]
        assert "FIRST LINE is a hook" in prompt

    def test_the_caption_preview_shares_the_same_spec(self, monkeypatch):
        import ai_service
        captured = {}

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            captured[context] = prompt
            return {"caption": CAPTION}

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        _run(ai_service.generate_caption_preview(
            {"hook_line": HOOK, "script": SCRIPT},
            {"brand_name": "Listless"},
        ))
        prompt = next(iter(captured.values()))
        assert "FIRST LINE is a hook" in prompt


class TestCoverFormula:
    def test_a_clean_cover_passes(self):
        import ai_service
        assert ai_service._cover_formula_issues(
            "Bakery queue words won't come") == []
        assert ai_service._cover_text_issues(
            "Bakery queue words won't come") == []

    def test_punctuation_is_charged_by_name(self):
        import ai_service
        issues = ai_service._cover_formula_issues(
            "Bakery queue, words won't come")
        assert len(issues) == 1
        assert "punctuation" in issues[0]
        assert "no comma, period" in issues[0]
        # The one validation carries the charge too.
        assert any("punctuation" in issue for issue in
                   ai_service._cover_text_issues(
                       "Bakery queue, words won't come"))

    def test_each_banned_punctuation_mark_is_charged(self):
        import ai_service
        for cover in ("Words racing.", "Words racing?",
                      "Words racing!", "Words racing; slipping"):
            assert ai_service._cover_formula_issues(cover), cover

    def test_an_apostrophe_inside_a_word_is_not_punctuation(self):
        import ai_service
        assert ai_service._cover_formula_issues(
            "Words won't come out") == []

    def test_joining_words_are_charged_by_name(self):
        import ai_service
        for cover, word in (
                ("Words racing and slipping", "and"),
                ("Tired but wired awake", "but"),
                ("Name it or lose it", "or")):
            issues = ai_service._cover_formula_issues(cover)
            assert len(issues) == 1, cover
            assert f"'{word}'" in issues[0]
            assert "no joining words" in issues[0]

    def test_the_rules_block_carries_the_formula(self):
        import ai_service
        block = ai_service._cover_text_rules_block()
        assert "THE TEXT-HOOK FORMULA" in block
        assert "subject is named FIRST" in block
        assert "NO punctuation anywhere" in block
        assert "NO joining words" in block
        assert "never more than two lines" in block
        # Kasra's standing rule stands beside it, unamended.
        assert "THE RACE IN MINIATURE" in block

    def test_a_punctuated_draft_is_corrected_not_shipped(
            self, monkeypatch):
        import ai_service
        prompts = []
        queue = [
            {"cover_text": "Bakery queue, words won't come"},
            {"cover_text": "Bakery queue words won't come"},
        ]

        async def fake_chat(**kwargs):
            prompts.append(kwargs["prompt"])
            return queue.pop(0) if queue else {}

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
        out = _run(ai_service.generate_cover_text(
            {"brand_name": "Voice Journal"}, None, HOOK, SCRIPT,
            current_cover="",
        ))
        assert out == "Bakery queue words won't come"
        assert len(prompts) == 2
        assert "cover formula" in prompts[1]
        assert "punctuation" in prompts[1]

    def test_a_joined_draft_is_corrected_not_shipped(self, monkeypatch):
        import ai_service
        prompts = []
        queue = [
            {"cover_text": "Words racing and slipping fast"},
            {"cover_text": "Words reaching before they slip"},
        ]

        async def fake_chat(**kwargs):
            prompts.append(kwargs["prompt"])
            return queue.pop(0) if queue else {}

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
        out = _run(ai_service.generate_cover_text(
            {"brand_name": "Voice Journal"}, None, HOOK, SCRIPT,
            current_cover="",
        ))
        assert out == "Words reaching before they slip"
        assert len(prompts) == 2
        assert "joining words" in prompts[1]
