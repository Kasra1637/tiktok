"""The hook speaks in the founder's own first-person voice (ADR 0145).

First person is the voice the craft score rewards, not a ration: no gate
counts the hook's 'I's — not the plan's editorial loop, not the rewrite's
acceptance check. What stays banned is diary framing, a log of what
happened to me today, and that lives in the prompts and the scorer's
journal-opener tax, not in a count. The deterministic checks that remain
are form checks: an uninvited question, an echo, the set length.
"""
import asyncio
import sys
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ai_service


SCRIPT = "One prompt helped me start writing and I finished the entry."

WEAK_HOOK = "Every week I look back and my mood shifts surprise me again."
WEAK_SCRIPT = (
    "Before breakfast stretching, I speak my days out loud and notice shifts "
    "to come after busy mornings. That surprise feels steadier, a rhythm I can spot."
)
STRONG_HOOK = "Bad moods weren't random. They followed busy mornings."
STRONG_SCRIPT = (
    "I talked through my whole day out loud, slowly. There it was again: flat afternoon, "
    "busy morning. Now I can name it, but not what sets it off."
)


def issues_for(hook, script=SCRIPT):
    return ai_service._generated_spoken_issues(hook, script, 60, 300)


def test_two_first_person_hooks_are_not_an_issue():
    # ADR 0145 retired the count: a hook speaking as the person living
    # the moment is the rewarded voice, however many 'I's it takes.
    issues = issues_for("Friday evening, and I feel off, and I cannot say why.")
    assert not any("first person" in issue for issue in issues)


def test_contractions_are_first_person_and_allowed():
    issues = issues_for("I'm off on Fridays and I can't say why.")
    assert not any("first person" in issue for issue in issues)


def test_one_first_person_is_allowed():
    issues = issues_for("I can never say why Friday evenings feel off.")
    assert not any("first person" in issue for issue in issues)


def test_zero_first_person_is_also_fine():
    issues = issues_for("Friday evenings feel off, and the reason never has a name.")
    assert not any("first person" in issue for issue in issues)


def test_the_body_may_stay_first_person():
    # The rule is the hook's opening; the middle is the customer's own story.
    issues = issues_for(
        "Friday evenings feel off, and the reason never has a name.",
        "I tried journaling for a week. I realised how often I circled the same thought.",
    )
    assert not any("first person" in issue for issue in issues)


def test_the_craft_block_states_the_rule():
    block = ai_service._spoken_line_rules_block()
    assert "not a ration" in block
    assert "at most ONCE" not in block
    assert "zero is better" not in block
    assert "diary" in block


def test_the_craft_block_states_statement_default_and_two_beats():
    block = ai_service._spoken_line_rules_block()
    assert "HOOK FORM" in block
    assert "silently ask" in block
    assert "confession" in block
    assert "observation" in block
    assert "Never default to a" in block
    assert "TWO BEATS MAX" in block
    assert "one concrete action, then one lingering thought" in block
    assert "Cut filler items" in block
    assert "problem, then insight, then the shift" in block


def test_question_hooks_are_an_issue_by_default():
    issues = issues_for("Why do Friday evenings always feel so off?")
    assert any("question" in issue for issue in issues)


def test_question_hooks_pass_only_when_plan_requests_question():
    allowed = ai_service._generated_spoken_issues(
        "Why do Friday evenings always feel so off?", SCRIPT, 60, 300,
        allows_question=True,
    )
    assert not any("question" in issue for issue in allowed)


def test_statement_hooks_pass_by_default():
    issues = issues_for("Friday evenings feel off, and the reason never has a name.")
    assert not any("question" in issue for issue in issues)


def test_question_format_request_is_detected_from_the_template():
    assert ai_service._plan_requests_question_format(
        {"name": "Pain-Point Question", "category": "pain-point-question",
         "opening_structure": "Ask the viewer's problem out loud as a question in the first 2 seconds."},
    )
    assert not ai_service._plan_requests_question_format(
        {"name": "Pattern Interrupt", "category": "pattern-interrupt",
         "opening_structure": "Open mid-motion on something unexpected, then resolve it into the product question."},
    )
    assert not ai_service._plan_requests_question_format(
        {"name": "Stop Doing This", "category": "contrarian",
         "opening_structure": "Tell the viewer to stop doing the thing they are doing."},
    )


def test_rewrite_accepts_a_first_person_hook(monkeypatch):
    # ADR 0145: first person is the voice, not a ration — a rewrite that
    # speaks as the person living the moment is accepted on the first
    # reply, with no correction spent on counting its 'I's.
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return {"hook_line": "I feel off on Fridays and I cannot say why."}

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    line = asyncio.run(ai_service.rewrite_hook_line({}, None, "Fridays feel off."))
    assert line == "I feel off on Fridays and I cannot say why."
    assert len(calls) == 1


def test_the_rewrite_prompt_speaks_first_person(monkeypatch):
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return {"hook_line": "Friday off-feelings never come with a reason."}

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    asyncio.run(ai_service.rewrite_hook_line({}, None, "Fridays feel off."))
    prompt = calls[0]["prompt"]
    assert "not a ration" in prompt
    assert "at most once" not in prompt.lower()
    assert "zero is better" not in prompt


def test_rewrite_refuses_replies_that_keep_asking(monkeypatch):
    monkeypatch.setattr(
        ai_service,
        "_chat_json",
        AsyncMock(return_value={"hook_line": "Why do Friday evenings always feel off?"}),
    )
    with pytest.raises(RuntimeError, match="question"):
        asyncio.run(ai_service.rewrite_hook_line({}, None, "Fridays feel off."))


def test_rewrite_retries_a_question_hook(monkeypatch):
    replies = [
        {"hook_line": "Why do Friday evenings always feel off?"},
        {"hook_line": "Friday evenings feel off, and the reason never has a name."},
    ]
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return replies[len(calls) - 1]

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    line = asyncio.run(ai_service.rewrite_hook_line({}, None, "Fridays feel off."))
    assert line == "Friday evenings feel off, and the reason never has a name."
    assert len(calls) == 2
    assert "CORRECTION" in calls[1]["prompt"]
    assert "question" in calls[1]["prompt"].lower()


def test_rewrite_allows_question_when_founder_hook_asks_for_one(monkeypatch):
    monkeypatch.setattr(
        ai_service,
        "_chat_json",
        AsyncMock(return_value={"hook_line": "Why do Friday evenings feel so heavy?"}),
    )
    line = asyncio.run(
        ai_service.rewrite_hook_line({}, None, "Why do Fridays feel so heavy?")
    )
    assert line == "Why do Friday evenings feel so heavy?"


def test_rewrite_corrects_an_unchanged_reply(monkeypatch):
    # A provider that hands the current hook back — here in quotes, which
    # the cleanup strips — has not refused the rewrite; it gets the same
    # one bounded correction a question gets, instead of failing the
    # click on the spot.
    replies = [
        {"hook_line": '"Fridays feel off."'},
        {"hook_line": "Friday off-feelings never come with a reason."},
    ]
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return replies[len(calls) - 1]

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    line = asyncio.run(ai_service.rewrite_hook_line({}, None, "Fridays feel off."))
    assert line == "Friday off-feelings never come with a reason."
    assert len(calls) == 2
    assert "CORRECTION" in calls[1]["prompt"]
    assert "unchanged" in calls[1]["prompt"]


def test_rewrite_refuses_a_persistent_echo(monkeypatch):
    monkeypatch.setattr(
        ai_service,
        "_chat_json",
        AsyncMock(return_value={"hook_line": "Fridays feel off."}),
    )
    with pytest.raises(ai_service.RewriteRefusal, match="unchanged"):
        asyncio.run(ai_service.rewrite_hook_line({}, None, "Fridays feel off."))


def test_rewrite_corrects_a_fragment_hook(monkeypatch):
    # ADR 0231: the finished-sentence gate reaches the rewrite surface.
    # A reply squeezed against its length keeps its start and drops its
    # tail; before the gate, that fragment passed every check here.
    replies = [
        {"hook_line": "I'm trying to keep count, Saturday afternoon and I keep"},
        {"hook_line": "I'm trying to keep count, Saturday afternoon, and I keep losing count."},
    ]
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return replies[len(calls) - 1]

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    line = asyncio.run(ai_service.rewrite_hook_line(
        {}, None, "I'm trying to keep count on Saturdays."))
    assert line == "I'm trying to keep count, Saturday afternoon, and I keep losing count."
    assert len(calls) == 2
    assert "CORRECTION" in calls[1]["prompt"]
    assert "unfinished" in calls[1]["prompt"]


def test_rewrite_refuses_a_persistent_fragment_hook(monkeypatch):
    monkeypatch.setattr(
        ai_service,
        "_chat_json",
        AsyncMock(return_value={
            "hook_line": "I'm trying to keep count, Saturday afternoon and I keep"}),
    )
    with pytest.raises(ai_service.RewriteRefusal, match="unfinished"):
        asyncio.run(ai_service.rewrite_hook_line(
            {}, None, "I'm trying to keep count on Saturdays."))


def test_rewrite_prompt_opens_with_the_goal_not_the_place(monkeypatch):
    # ADR 0182 supersedes the place half of ADR 0167's NAME THE MOMENT
    # (Kasra's goal rule): the rewrite opens with what she is trying to
    # do — the goal as a plain first-person trying-line — and a place
    # the current line announces comes out, because the viewer can
    # already see where she is.
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return {"hook_line": "Friday off-feelings never come with a reason."}

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    asyncio.run(ai_service.rewrite_hook_line(
        {}, None, "Mood flipped again halfway down this path today."))
    prompt = calls[0]["prompt"]
    assert "OPEN WITH THE GOAL" in prompt
    assert "opens with the goal" in prompt
    assert "names the exact moment" not in prompt


def _plan(hook, script):
    return {
        "hook_line": hook,
        "script": script,
        "beat_timeline": [
            {"start": 0, "end": 3, "label": "hook", "text": hook},
            {"start": 3, "end": 15, "label": "middle", "text": script},
        ],
        "visual_direction": "A person reflecting at their desk.",
        "demo_brief": "Record the emotion suggestions.",
        "voice_direction": "Conversational.",
        "sound_direction": "Voice only.",
        "claims_used": [],
    }


def test_the_plan_loop_keeps_a_first_person_hook(monkeypatch):
    # ADR 0145: the editorial loop no longer rewrites a hook for speaking
    # in first person. This pair — first person, an open ending — is
    # calibrated to the shipped rubric: it totals over the craft-retry
    # bar, so no craft retry fires either, and the draft lands as
    # written with no EDITORIAL CORRECTION spent on it.
    # Recalibrated for ADR 0188: first person and the open ending are
    # each paid in one category now, which cost this pair 4 points; the
    # script earns them back with an insight the old draft lacked
    # ("because I said it out loud") and one fewer abstract noun, and
    # the pair totals 80 again. Recalibrated for ADR 0255: the script
    # also sits inside its delivery band, and the pair totals 82 —
    # still over the bar. Recalibrated for ADR 0377: the pair's porch
    # step came out — the gate now refuses a named place outright, so
    # a "good draft" can no longer carry one; the hook's recurrence
    # cue ("again", "still") earns back what the place words paid, and
    # the pair stays over the same bar.
    good = _plan(
        "Friday evening my mood drops again and I still freeze.",
        "I sit with my notebook open, pen in my hand, and name it out loud. It only moves because I said it out loud. What sets it off is still unclear.",
    )
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return good

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    result = asyncio.run(
        ai_service.generate_creative_plan(
            profile={"brand_name": "Journal"},
            template={"name": "T", "hook_seconds": 3},
            duration_seconds=15,
        )
    )
    assert result["hook_line"] == good["hook_line"]
    # draft + hook candidates call (ADR 0130) + the script shift check
    # and the script answer check on the settled plan (the fake's plan
    # reply carries no verdict, so neither judge can speak and the
    # script stands).
    assert len(calls) == 4
    assert all("EDITORIAL CORRECTION" not in c["prompt"] for c in calls)


def test_the_plan_loop_rewrites_a_question_hook(monkeypatch):
    bad = _plan(
        "Why do Friday evenings always feel so off?",
        "One prompt helped me start writing, and I finished the entry.",
    )
    good = _plan(
        "Friday evening my mood drops again and I still freeze.",
        "I sit with my notebook open, pen in my hand, and name it out loud. It only moves because I said it out loud. What sets it off is still unclear.",
    )
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return bad if len(calls) == 1 else good

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    result = asyncio.run(
        ai_service.generate_creative_plan(
            profile={"brand_name": "Journal"},
            template={"name": "T", "hook_seconds": 3},
            duration_seconds=15,
        )
    )
    assert result["hook_line"] == good["hook_line"]
    # +1 hook candidates call (ADR 0130) +1 script shift check and
    # +1 script answer check on the settled plan (silent judges: the
    # script stands).
    assert len(calls) == 5
    assert "question" in calls[1]["prompt"].lower()


def test_the_plan_loop_rewrites_a_question_hook_even_for_a_question_template(monkeypatch):
    # Until Kasra's Dec 22 2026 order the plan's question-format
    # request — this template's own ask — resolved Question, and
    # a question hook passed the loop untouched under it. The
    # order retired that route with the rest: the resolution
    # answers Statement for a question-format request too, so
    # the loop rewrites the question hook exactly as it does
    # under a plain template (the sibling test above).
    bad = _plan(
        "Why do Friday evenings always feel so off?",
        "One prompt helped me start writing, and I finished the entry.",
    )
    good = _plan(
        "Friday evening my mood drops again and I still freeze.",
        "I sit with my notebook open, pen in my hand, and name it out loud. It only moves because I said it out loud. What sets it off is still unclear.",
    )
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return bad if len(calls) == 1 else good

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    result = asyncio.run(
        ai_service.generate_creative_plan(
            profile={"brand_name": "Journal"},
            template={
                "name": "Pain-Point Question",
                "category": "pain-point-question",
                "opening_structure": "Ask the viewer's problem out loud as a question in the first 2 seconds.",
                "hook_seconds": 3,
            },
            duration_seconds=15,
        )
    )
    assert result["hook_line"] == good["hook_line"]
    assert len(calls) == 5
    assert "question" in calls[1]["prompt"].lower()


def test_the_plan_loop_retries_a_hard_valid_but_craft_weak_draft(monkeypatch):
    weak = _plan(WEAK_HOOK, WEAK_SCRIPT)
    strong = _plan(STRONG_HOOK, STRONG_SCRIPT)
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return weak if len(calls) == 1 else strong

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    result = asyncio.run(
        ai_service.generate_creative_plan(
            profile={"brand_name": "Journal"},
            template={"name": "T", "hook_seconds": 3},
            duration_seconds=15,
        )
    )
    # The quality pass rewrites the script only: the hook is frozen byte-for-
    # byte, so the strong script lands under the weak hook rather than the
    # retry's own hook. The retry is targeted at the craft finding, not a
    # generic "try again".
    assert result["hook_line"] == WEAK_HOOK
    assert result["script"] == STRONG_SCRIPT
    # +1 hook candidates call (ADR 0130) +1 script shift check and
    # +1 script answer check on the settled plan (silent judges: the
    # script stands).
    assert len(calls) == 5
    assert "CRAFT CORRECTION" in calls[2]["prompt"]
    assert "Rewrite ONLY the script" in calls[2]["prompt"]
    assert "EXACTLY as written" in calls[2]["prompt"]


def test_a_craft_retry_never_refuses_the_plan(monkeypatch):
    weak = _plan(WEAK_HOOK, WEAK_SCRIPT)
    invalid = _plan(
        "I feel off and I cannot say why.",
        "I use the app every day and it changed my life.",
    )
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return weak if len(calls) == 1 else invalid

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    result = asyncio.run(
        ai_service.generate_creative_plan(
            profile={"brand_name": "Journal"},
            template={"name": "T", "hook_seconds": 3},
            duration_seconds=15,
        )
    )
    # The craft retry is advisory: a worse or invalid rewrite keeps the
    # hard-valid draft instead of failing a plan the founder can already use.
    assert result["hook_line"] == WEAK_HOOK
    assert result["script"] == WEAK_SCRIPT
    # +1 hook candidates call (ADR 0130) +1 script shift check and
    # +1 script answer check on the settled plan (silent judges: the
    # script stands).
    assert len(calls) == 5


def test_a_good_draft_gets_no_craft_retry(monkeypatch):
    good = _plan(STRONG_HOOK, STRONG_SCRIPT)
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return good

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    result = asyncio.run(
        ai_service.generate_creative_plan(
            profile={"brand_name": "Journal"},
            template={"name": "T", "hook_seconds": 3},
            duration_seconds=15,
        )
    )
    assert result["hook_line"] == STRONG_HOOK
    # draft + hook candidates call (ADR 0130) + the script shift check
    # and the script answer check on the settled plan; still no craft
    # retry.
    assert len(calls) == 4


# Kasra's reviewed pair (Nov 12): the rules already said the script never
# asks one, yet the plan shipped "What sets it off?" as its last line — and
# the line had drifted off the story (a mood label, not a trigger). The
# prompt rule alone drifted, so the ending is now an observable defect in
# the same list the hook's question has always been checked in.
KASRA_HOOK = "On this sidewalk, that generic label still felt wrong."
KASRA_SCRIPT_QUESTION_END = (
    "I changed it to worn out on this sidewalk after my evening walk. "
    "Now reflections sound like me, not wrong. What sets it off?"
)
KASRA_SCRIPT_STATEMENT_END = (
    "I changed it to worn out on this sidewalk after my evening walk. "
    "Now the words sound like me. I still don't know what sets it off."
)


def test_a_script_ending_on_a_question_is_an_issue():
    issues = issues_for(KASRA_HOOK, KASRA_SCRIPT_QUESTION_END)
    assert any("ends on a question" in issue for issue in issues)


def test_a_script_naming_the_unknown_as_a_statement_passes():
    # The discovery stays open — what is unknown is named in the story's
    # own terms — but as a statement, not a question.
    issues = issues_for(KASRA_HOOK, KASRA_SCRIPT_STATEMENT_END)
    assert not any("ends on a question" in issue for issue in issues)


def test_a_question_ending_without_its_mark_is_an_issue():
    # Subject-auxiliary inversion is question form even when the model
    # drops the mark: the sentence still asks.
    issues = issues_for(
        KASRA_HOOK,
        "I changed it to worn out after my evening walk. Can I say it out loud",
    )
    assert any("ends on a question" in issue for issue in issues)


def test_the_question_guard_is_scoped_to_the_ending():
    # A question in the middle is the prompt's business (the rules ban it
    # there too); the deterministic guard owns only the ending, where the
    # handoff to the demo lives.
    issues = issues_for(
        KASRA_HOOK,
        "What sets it off? I still do not know, and I keep walking.",
    )
    assert not any("ends on a question" in issue for issue in issues)


def test_the_craft_block_bans_the_apps_own_feature_nouns():
    block = ai_service._spoken_line_rules_block()
    assert "feature names" in block
    assert "reflections sound like me" in block
    assert "what I wrote" in block


def test_the_craft_block_treats_hook_and_script_as_one_text():
    block = ai_service._spoken_line_rules_block()
    assert "one text" in block
    assert "still felt wrong" in block
    assert "not wrong" in block


def test_the_craft_block_keeps_the_last_line_on_the_subject():
    block = ai_service._spoken_line_rules_block()
    assert "stays on the hook's own subject" in block
    assert "still unknown" in block
    assert "new topic" in block


def test_the_craft_block_demands_a_complete_hook_sentence():
    # ADR 0167: the school-gate hook ('Losing thoughts in my head, moment
    # instead of blank page') scored 18/20 stopping power and still was
    # not a sentence a listener can parse on the first read — a participle
    # fragment with its thought arriving out of order. Kasra's ruling:
    # the scorer does not change; the generator learns the shape. One
    # complete sentence, subject and verb in their natural spoken order.
    block = ai_service._spoken_line_rules_block()
    assert "HOOK SENTENCE" in block
    assert "parses on the first read" in block
    assert "natural spoken order" in block
    assert "scrambled middle" in block
    assert "fragment" in block


def test_the_craft_block_opens_with_the_goal_not_the_place():
    # ADR 0182 supersedes the place half of ADR 0167 (Kasra's goal
    # rule): the hook opens with what she is trying to do — the
    # intention the video's selected goal names, as a plain
    # first-person trying-line — and never names or announces the
    # place, which the viewer can already see. The mural hook stood
    # at the mural; its replacement opens "I'm trying to keep count".
    block = ai_service._spoken_line_rules_block()
    assert "OPEN WITH THE GOAL, NOT THE PLACE" in block
    assert "trying-line" in block
    assert "Never name or announce the place" in block
    assert "can already see" in block
    assert "NAME THE MOMENT" not in block
    assert "SCRIPT'S OWN MOMENT" not in block


def test_the_craft_block_bans_meta_talk_about_pages_and_naming():
    # ADR 0167: 'moment instead of blank page' is the canonical failure —
    # the hook discussing words and pages instead of living the feeling.
    # The HOOK POWER bullet's meta ban now names pages and the act of
    # naming alongside labels and wording.
    block = ai_service._spoken_line_rules_block()
    assert "pages or the act of naming" in block
    assert "never discusses the words for it" in block


def test_rewrite_prompt_puts_the_goal_opening_first(monkeypatch):
    # ADR 0182: the clearer-hook rewrite inherits the goal rule — the
    # goal opens the rewrite as a trying-line, a place the current
    # line announces comes out — and the shared block's sentence rule
    # rides in the same prompt.
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return {"hook_line": "I'm trying to get one honest line in my journal."}

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    asyncio.run(ai_service.rewrite_hook_line(
        {}, None, "Losing thoughts in my head, moment instead of blank page."))
    prompt = calls[0]["prompt"]
    assert "opens with the goal" in prompt
    assert "the moment opens the rewrite" not in prompt
    assert "HOOK SENTENCE" in prompt


def test_the_plan_loop_rewrites_a_question_ending_script(monkeypatch):
    bad = _plan(KASRA_HOOK, KASRA_SCRIPT_QUESTION_END)
    good = _plan(STRONG_HOOK, STRONG_SCRIPT)
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return bad if len(calls) == 1 else good

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    result = asyncio.run(
        ai_service.generate_creative_plan(
            profile={"brand_name": "Journal"},
            template={"name": "T", "hook_seconds": 3},
            duration_seconds=15,
        )
    )
    assert result["script"] == STRONG_SCRIPT
    # +1 hook candidates call (ADR 0130) +1 script shift check and
    # +1 script answer check on the settled plan (silent judges: the
    # script stands).
    assert len(calls) == 5
    # The correction names the defect, so the rewrite is targeted.
    assert "ends on a question" in calls[1]["prompt"]


def test_the_plan_loop_refuses_a_script_that_keeps_ending_on_a_question(monkeypatch):
    bad = _plan(KASRA_HOOK, KASRA_SCRIPT_QUESTION_END)
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return bad

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    with pytest.raises(RuntimeError):
        asyncio.run(
            ai_service.generate_creative_plan(
                profile={"brand_name": "Journal"},
                template={"name": "T", "hook_seconds": 3},
                duration_seconds=15,
            )
        )
    # The bounded editorial loop, no more: two attempts, then an honest
    # refusal instead of a shipped question. (Two since Kasra's
    # Dec 9 2026 call-budget order; three before it.)
    assert len(calls) == 2


# ---------------------------------------------------------------------------
# The certified outcome binds the script, never the hook (Kasra's
# order, Dec 7 2026, superseding ADR 0127's hook charge)
#
# ADR 0127 charged the hook with carrying the certified outcome's key
# terms, enforced in the plan's pair gates: the hook had to carry the
# outcome's key terms, normalized the way the angle grounding
# near-match normalizes, or the editorial loop rewrote it — and a hook
# that still promised something else after the bounded attempts
# refused the plan rather than shipping. The Dec 6 rules then bound
# the hook to plain words spoken from before the app, inside the
# pain, and an outcome is phrased in the solution's words — the two
# orders could not both bind one line, and Kasra's first fresh plan
# under both failed live. The hook is never charged with the outcome
# now; the script — the line that speaks the solution — carries it,
# charged deterministically at the answer gate in its stand-down
# shape (test_plan_outcome_seat.py carries the live failure's own
# reproduction). The goal step still fits goals to the angle's
# certified outcome; the plan is still where that promise is kept —
# by the script.
# ---------------------------------------------------------------------------

CERTIFIED_PROFILE = {
    "brand_name": "Taskly",
    "core_features": ["Task timer"],
    "outcome_statements": [{
        "from_feature": "Task timer",
        "outcome": "Start before the kettle boils",
    }],
}
CERTIFIED_ANGLE = {
    "kind": "problem_solution",
    "app_feature": "Task timer",
    "target_audience": "People who stall on starting",
    "user_problem": "The task sits there while the kettle boils.",
    "hook_promise": "A person at the counter, kettle on, task not started.",
}
CERTIFIED_OUTCOME = "Start before the kettle boils"
GOOD_HOOK = "I start before the kettle boils."
GOOD_SCRIPT = (
    "The kettle is on and the timer is counting beside my notebook. "
    "I start the task before my tea is ready, and the morning opens "
    "up instead of stalling."
)
OFF_PROMISE_HOOK = "Naming the feeling never worked."


def test_the_pair_gate_never_charges_a_hook_for_the_certified_outcome():
    # Carrying the outcome's words or not, the hook is not the
    # outcome's line: neither hook draws a certified-outcome issue
    # from the pair gates — the gate takes no outcome at all now.
    for hook in (GOOD_HOOK, OFF_PROMISE_HOOK):
        issues = ai_service._generated_spoken_issues(
            hook, GOOD_SCRIPT, 60, 300)
        assert not any("certified outcome" in issue for issue in issues)


def test_the_script_carries_the_outcome_charge_at_its_own_seat():
    # GOOD_SCRIPT carries the kettle outcome's key terms (kettle,
    # start, before); a script without them is charged by name at
    # the answer gate's seat.
    assert ai_service._script_outcome_issue(
        GOOD_SCRIPT, CERTIFIED_OUTCOME) == ""
    charged = ai_service._script_outcome_issue(
        "I sit at the counter and wait for the water to heat. "
        "The morning feels stuck and I cannot settle into anything.",
        CERTIFIED_OUTCOME)
    assert "certified outcome" in charged and CERTIFIED_OUTCOME in charged
    # No certified outcome (older projects, uncertified angles)
    # means no charge, exactly as before.
    assert ai_service._script_outcome_issue(GOOD_SCRIPT, "") == ""


def test_half_the_key_terms_is_the_bar():
    # The measure itself is unchanged arithmetic — half the outcome's
    # key terms, rounded up — now read on the script's line.
    outcome = "fall asleep without checking your phone"
    assert ai_service.line_carries_certified_outcome(
        "Midnight, and I am still checking my phone.", outcome)
    assert not ai_service.line_carries_certified_outcome(
        "I keep checking the time at midnight.", outcome)


def test_the_plan_prompt_names_the_certified_outcome_as_the_scripts_promise(monkeypatch):
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return _plan(GOOD_HOOK, GOOD_SCRIPT)

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    result = asyncio.run(
        ai_service.generate_creative_plan(
            profile=dict(CERTIFIED_PROFILE),
            template={"name": "T", "hook_seconds": 3},
            angle=dict(CERTIFIED_ANGLE),
            duration_seconds=15,
        )
    )
    assert result["hook_line"] == GOOD_HOOK
    assert "HOOK PROMISE" in calls[0]["prompt"]
    assert CERTIFIED_OUTCOME in calls[0]["prompt"]
    # The outcome's key words are the script's to carry now — the
    # hook is promised the pain to name, never the outcome's words.
    assert "The SCRIPT carries the outcome" in calls[0]["prompt"]
    assert "in the hook itself" not in calls[0]["prompt"]
    # A compliant first draft needs no correction pass.
    assert all("EDITORIAL CORRECTION" not in c["prompt"] for c in calls)


def test_the_plan_prompt_has_no_promise_rule_without_a_certified_outcome(monkeypatch):
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return _plan(OFF_PROMISE_HOOK, GOOD_SCRIPT)

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    result = asyncio.run(
        ai_service.generate_creative_plan(
            profile={"brand_name": "Taskly"},
            template={"name": "T", "hook_seconds": 3},
            angle=dict(CERTIFIED_ANGLE),
            duration_seconds=15,
        )
    )
    # Nothing certified, nothing enforced: the off-promise hook ships,
    # exactly as plans behaved before the promise match existed.
    assert result["hook_line"] == OFF_PROMISE_HOOK
    assert "HOOK PROMISE" not in calls[0]["prompt"]


def test_the_plan_loop_leaves_an_off_promise_hook_standing(monkeypatch):
    # The hook promises by naming the pain now, so a hook carrying
    # none of the outcome's words is not rewritten for the promise —
    # even when a carrying hook is what every later call offers.
    bad = _plan(OFF_PROMISE_HOOK, GOOD_SCRIPT)
    good = _plan(GOOD_HOOK, GOOD_SCRIPT)
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return bad if len(calls) == 1 else good

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    result = asyncio.run(
        ai_service.generate_creative_plan(
            profile=dict(CERTIFIED_PROFILE),
            template={"name": "T", "hook_seconds": 3},
            angle=dict(CERTIFIED_ANGLE),
            duration_seconds=15,
        )
    )
    assert result["hook_line"] == OFF_PROMISE_HOOK


def test_the_plan_loop_never_refuses_an_off_promise_hook(monkeypatch):
    # The old refusal is gone with the charge: a plan whose hook
    # never carries the outcome ships with the hook standing.
    bad = _plan(OFF_PROMISE_HOOK, GOOD_SCRIPT)
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return bad

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    result = asyncio.run(
        ai_service.generate_creative_plan(
            profile=dict(CERTIFIED_PROFILE),
            template={"name": "T", "hook_seconds": 3},
            angle=dict(CERTIFIED_ANGLE),
            duration_seconds=15,
        )
    )
    assert result["hook_line"] == OFF_PROMISE_HOOK


# ---------------------------------------------------------------------------
# Kasra's Nov 13 quality gates (ADR 0128, extending ADR 0123)
#
# The live pair he rated 4/10 and 3/10, verbatim. Three observable defects
# in it had no deterministic check: the hook's place lost its article, the
# script spoke the app's slider vocabulary aloud, and the ending restated
# the hook's problem in problem words instead of opening the discovery.
# Each check below is pinned against that pair and against the natural
# lines that must never trip it.

NOV13_HOOK = "On days at bus stop, emotions come, words won't, I check in."
NOV13_SCRIPT = (
    "I choose pleasant and calm levels while waiting here, and that start "
    "feels enough. Words stay difficult to find, but I sit with it."
)


# -- Part 2: a place keeps its article -------------------------------------

def test_a_place_without_its_article_is_an_issue():
    issues = issues_for(NOV13_HOOK, NOV13_SCRIPT)
    assert any("article" in issue and "bus stop" in issue for issue in issues)


def test_bare_place_phrases_are_issues_wherever_they_land():
    for hook in (
        "I freeze at office doors every single morning.",
        "My chest gets loud at gym before the class starts.",
        "The words go missing at store, right at the till.",
        "I go quiet at park benches when the day piles up.",
    ):
        issues = issues_for(hook)
        assert any("article" in issue for issue in issues), hook


# -- ADR 0129: the gate widens past "at" ----------------------------------
#
# The next live pair repeated the break in shapes the first gate did
# not watch: the hook stood the place compound bare in front of "days",
# and the script dropped the article after "beside", before a noun the
# class did not list. Both exact lines are pinned below.

NOV13B_HOOK = "On bus stop days emotions come, words won't, I check in."
NOV13B_SCRIPT = (
    "I move pleasant down and calm-to-wired up each morning waiting "
    "beside signpost until 8:15. Still don't know what sets it off "
    "riding the bus."
)


def test_the_bus_stop_days_compound_is_an_issue():
    issues = issues_for(NOV13B_HOOK, NOV13B_SCRIPT)
    assert any("article" in issue and "bus stop" in issue for issue in issues)


def test_beside_signpost_in_the_script_is_an_issue():
    issues = issues_for(
        "At the bus stop, the words won't come at all.", NOV13B_SCRIPT)
    assert any("article" in issue and "signpost" in issue for issue in issues)


def test_bare_places_after_other_prepositions_are_issues():
    for hook in (
        "I wait beside signpost until the bus pulls in.",
        "The words dry up near office doors every morning.",
        "I go quiet inside store, right by the door.",
        "She paces outside gym before the class starts.",
        "I stand by bus stop and rehearse it silently.",
    ):
        issues = issues_for(hook)
        assert any("article" in issue for issue in issues), hook


def test_determined_places_after_other_prepositions_are_not_issues():
    for hook in (
        "I wait beside the signpost until the bus pulls in.",
        "The words dry up near the office doors every morning.",
        "She paces outside the gym before the class starts.",
        "I stand by the bus stop and rehearse it silently.",
    ):
        issues = issues_for(hook)
        assert not any("article" in issue for issue in issues), hook


def test_natural_bare_places_are_not_issues():
    # Idiomatic bare places: nobody says "at the home" or "at the work",
    # and "at school" is the standard US form for the institution — the
    # check judges it natural and leaves it out on purpose.
    for hook in (
        "I finally say it out loud at home, after dinner.",
        "The noise starts at work, before the first call.",
        "My kid says it plain at school, in front of everyone.",
        "The words come at night, never in the morning.",
    ):
        issues = issues_for(hook)
        assert not any("article" in issue for issue in issues), hook


def test_places_with_determiners_are_not_issues():
    for hook in (
        "At the bus stop, the words just won't come.",
        "I freeze outside my office every single morning.",
        "A park bench at noon is where it hits me.",
        "I check in at a store I have never liked.",
    ):
        issues = issues_for(hook)
        assert not any("article" in issue for issue in issues), hook


def test_loose_friendly_speech_is_not_an_issue():
    # The PLAIN LOOSE WORDS examples from the shared craft block: the
    # gates must never flag the voice they exist to protect.
    issues = issues_for(
        "It's weirdly the same every day, and I hate that.",
        "I don't want to write in my journal today. What I wrote yesterday "
        "still sounds like me, every week the same.",
    )
    assert not any("article" in issue for issue in issues)
    assert not any("slider" in issue for issue in issues)
    assert not any("restates" in issue for issue in issues)


# -- Part 3: the app is never worked out loud -------------------------------

def test_working_the_sliders_out_loud_is_an_issue():
    issues = issues_for(NOV13_HOOK, NOV13_SCRIPT)
    assert any("slider" in issue for issue in issues)


def test_control_verbs_governing_levels_are_issues():
    for script in (
        "I set the levels where the day feels calm.",
        "She picks calm levels and waits for the bus.",
        "I adjust my levels before I say any of it.",
        "I tap the slider until the feeling has a name.",
    ):
        issues = issues_for("The words won't come at the bus stop.", script)
        assert any("slider" in issue for issue in issues), script


def test_levels_in_a_persons_own_words_are_not_issues():
    for script in (
        "My stress levels are high before the first coffee.",
        "Energy levels crash by three, every single day.",
        "I watch my energy levels the way I watch the weather.",
    ):
        issues = issues_for("The words won't come at the bus stop.", script)
        assert not any("slider" in issue for issue in issues), script


# -- Part 4: the ending opens the discovery ---------------------------------

def test_an_ending_that_restates_the_problem_is_an_issue():
    issues = issues_for(NOV13_HOOK, NOV13_SCRIPT)
    assert any("restates" in issue for issue in issues)


def test_a_problem_restatement_ending_is_an_issue_in_other_words():
    issues = issues_for(
        "At the bus stop, the words never come when I need them.",
        "I breathe once and watch the street. Some days the words just won't come.",
    )
    assert any("restates" in issue for issue in issues)


def test_an_ending_that_names_the_unknown_passes():
    # ADR 0123's canonical good ending, and the not-knowing form: both
    # open the discovery by naming what is still unknown.
    issues = issues_for(KASRA_HOOK, KASRA_SCRIPT_STATEMENT_END)
    assert not any("restates" in issue for issue in issues)
    issues = issues_for(
        "My mood flips at one, right after lunch at my desk.",
        "I changed the label to worn out after my walk. What sets it off is still a mystery.",
    )
    assert not any("restates" in issue for issue in issues)


def test_an_ending_that_moves_somewhere_new_passes():
    # A new place or moment in the last line is the discovery opening,
    # even when the hook's problem word comes back with it.
    issues = issues_for(
        "At the bus stop, the words won't come at all.",
        "I breathe once on the steps. At the kitchen table, the words come easier.",
    )
    assert not any("restates" in issue for issue in issues)
    issues = issues_for(
        "The page stays blank every single morning.",
        "I make the coffee first. Tomorrow morning, I say it out loud instead.",
    )
    assert not any("restates" in issue for issue in issues)


def test_an_ending_that_resolves_passes():
    issues = issues_for(STRONG_HOOK, STRONG_SCRIPT)
    assert not any("restates" in issue for issue in issues)


def test_the_plan_loop_rewrites_the_nov13_pair(monkeypatch):
    bad = _plan(NOV13_HOOK, NOV13_SCRIPT)
    good = _plan(STRONG_HOOK, STRONG_SCRIPT)
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return bad if len(calls) == 1 else good

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    result = asyncio.run(
        ai_service.generate_creative_plan(
            profile={"brand_name": "Journal"},
            template={"name": "T", "hook_seconds": 3},
            duration_seconds=15,
        )
    )
    assert result["hook_line"] == STRONG_HOOK
    # +1 hook candidates call (ADR 0130) +1 script shift check and
    # +1 script answer check on the settled plan (silent judges: the
    # script stands).
    assert len(calls) == 5
    # The correction names all three defects, so the rewrite is targeted.
    assert "article" in calls[1]["prompt"]
    assert "slider" in calls[1]["prompt"]
    assert "restates" in calls[1]["prompt"]


def test_the_plan_loop_refuses_a_pair_that_keeps_failing_the_gates(monkeypatch):
    bad = _plan(NOV13_HOOK, NOV13_SCRIPT)
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return bad

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    with pytest.raises(RuntimeError):
        asyncio.run(
            ai_service.generate_creative_plan(
                profile={"brand_name": "Journal"},
                template={"name": "T", "hook_seconds": 3},
                duration_seconds=15,
            )
        )
    # Two editorial attempts since Kasra's Dec 9 2026
    # call-budget order (three before it).
    assert len(calls) == 2



# ---------------------------------------------------------------------------
# Kasra's Nov 14 hook rules (ADR 0135): hook power as instruction, and
# the feature-noun ban as a code gate.
#
# He walked six live garden/masking hooks scored 7-13/20 on Hook
# stopping power and set the bar at 15/20. The leaks he named: the hook
# gives away the resolution, meta talk about labels instead of the
# lived feeling, third-person report voice, abstract verdict words,
# and one app feature noun spoken aloud ("reflections" reached him in
# a hook — the ban was prompt-side only). His choice was the soft
# approach: stronger instructions so 15 becomes typical, no hard floor
# — and the feature ban becomes a deterministic gate in the same list
# as the grammar and UI-control gates, so the bake-off's hard filter
# inherits it.
# ---------------------------------------------------------------------------

def test_the_craft_block_teaches_hook_power_from_the_scored_pairs():
    block = ai_service._spoken_line_rules_block()
    assert "HOOK POWER" in block
    assert "WITHHOLD THE RESOLUTION" in block
    assert "ONE STATEMENT" in block
    # His fixtures, verbatim, scores attached.
    assert "Label isn't me after masking, I talk it out in quiet garden" in block
    assert "7/20" in block
    assert "Generic label after masking in quiet garden isn't your words" in block
    assert "12/20" in block
    assert "after masking all day quiet garden words feel borrowed" in block
    assert "13/20" in block
    # The shape that stops the scroll is ADR 0182's now: the scored
    # pairs above stand as evidence for their named flaws, but the
    # model shape opens with the goal as a trying-line — Kasra's
    # mural line — not with the garden.
    # ADR 0321 (Kasra's call, Nov 24 2026, from his own hook pair):
    # the ending rule — a hook never closes by announcing the loss as
    # settled fact; it ends mid-reach, on the reach the demo is about
    # to win, so the demo starts on the very next beat.
    assert "END MID-REACH" in block
    assert "and it keeps slipping away" in block
    assert "before it slips away" in block
    assert "I'm trying to keep count, Saturday afternoon and I keep losing count" in block
    assert "After masking all day words in the quiet garden aren't mine" not in block


def test_the_plan_prompt_carries_the_hook_power_rules(monkeypatch):
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return _plan(STRONG_HOOK, STRONG_SCRIPT)

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    asyncio.run(
        ai_service.generate_creative_plan(
            profile={"brand_name": "Journal"},
            template={"name": "T", "hook_seconds": 3},
            duration_seconds=15,
        )
    )
    assert "HOOK POWER" in calls[0]["prompt"]


def test_the_hook_rewrite_prompt_carries_the_hook_power_rules(monkeypatch):
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return {"hook_line": "After masking all day, the words still are not mine."}

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    result = asyncio.run(
        ai_service.rewrite_hook_line(
            {"brand_name": "Journal"}, None,
            "Now reflections sound like me after a long day.",
        )
    )
    assert result == "After masking all day, the words still are not mine."
    assert "HOOK POWER" in calls[0]["prompt"]


# -- The feature-noun gate ---------------------------------------------------

def test_a_hook_speaking_a_feature_noun_is_an_issue():
    # Kasra's witnessed hook: the line the craft block already quotes
    # as the bad example. The ban was prompt-side only and it shipped.
    issues = issues_for("Now reflections sound like me, every time.")
    assert any(
        "feature name" in issue and "reflections" in issue for issue in issues
    )


def test_a_script_speaking_a_feature_noun_is_an_issue():
    issues = issues_for(
        "Friday evenings feel off, and the reason never has a name.",
        "I read my reflections back on the walk home, and they finally "
        "sounded like me.",
    )
    assert any(
        "feature name" in issue and "reflections" in issue for issue in issues
    )


def test_the_everyday_names_for_the_thing_are_not_issues():
    # What the craft block offers instead — the words a person actually
    # says — must never trip the gate.
    for script in (
        "What I wrote yesterday still sounds like me, every week the same.",
        "My notes from the walk home say it plainer than I can.",
        "The words on the screen were mine for once, out in the garden.",
    ):
        issues = issues_for(
            "Friday evenings feel off, and the reason never has a name.", script)
        assert not any("feature name" in issue for issue in issues), script


def test_ordinary_words_that_only_share_the_letters_are_not_issues():
    # Whole-token matching: 'reflection' as an ordinary act of thought
    # and 'reflects' as a plain verb are a person talking, not the
    # product's noun.
    for hook in (
        "A quiet reflection on the porch is all I get some days.",
        "The lake reflects the last light on my evening walk.",
    ):
        issues = issues_for(hook)
        assert not any("feature name" in issue for issue in issues), hook


def test_the_plan_loop_rewrites_a_hook_that_speaks_a_feature_noun(monkeypatch):
    bad = _plan("Now reflections sound like me, every time.", STRONG_SCRIPT)
    good = _plan(STRONG_HOOK, STRONG_SCRIPT)
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return bad if len(calls) == 1 else good

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    result = asyncio.run(
        ai_service.generate_creative_plan(
            profile={"brand_name": "Journal"},
            template={"name": "T", "hook_seconds": 3},
            duration_seconds=15,
        )
    )
    assert result["hook_line"] == STRONG_HOOK
    # The correction names the defect, so the rewrite is targeted.
    assert "feature name" in calls[1]["prompt"]


# ---------------------------------------------------------------------------
# ADR 0145, addendum 2: the bake-off's own prompts complete the alignment
#
# The Nov 14 alignment swept the rewrite prompt and its gate, the HOOK
# FORM bullet, the plan's editorial correction and the ai_spoken count —
# and missed the two prompt strings _hook_bake_off builds itself. They
# sat below the rules block in the very same prompt and contradicted it:
# "'I' at most once". The candidates call and the correction now carry
# the same doctrine as every sibling; the bake-off's mechanics (three
# candidates, the hard filters, strictly-above-draft) are untouched.
# The blocks around the bake-off's own text are passed empty below, so
# what is pinned is the bake-off's wording alone.
# ---------------------------------------------------------------------------

def _bake_off_kwargs():
    return dict(
        system_message="You write hook lines. Return one JSON object only.",
        draft_hook=STRONG_HOOK,
        script=STRONG_SCRIPT,
        hook_budget=60,
        middle_budget=300,
        hook_target=60,
        hook_seconds=3,
        duration_seconds=15,
        app_name="Journal",
        allows_question=False,
        story_context="",
        rules_block="",
        hook_form_block="",
        promise_rule="",
    )


def test_the_bake_off_candidates_prompt_speaks_first_person(monkeypatch):
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return {"hooks": [
            "Friday evenings feel off, and the reason never has a name.",
            "I feel off on Fridays and I cannot say why.",
            "Busy mornings, flat afternoons, and no name for either.",
        ]}

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    asyncio.run(ai_service._hook_bake_off(**_bake_off_kwargs()))
    assert calls[0]["context"] == "Creative plan hook candidates"
    prompt = calls[0]["prompt"]
    assert "HOOK BAKE-OFF" in prompt
    assert "not a ration" in prompt
    assert "'I' at most" not in prompt
    assert "at most once" not in prompt


def test_the_bake_off_correction_prompt_speaks_first_person(monkeypatch):
    calls = []
    replies = [
        # Every candidate breaks a gate (an uninvited question), so the
        # best of them earns the one bounded correction.
        {"hooks": ["Why do Friday evenings always feel so off?"]},
        {"hook_line": "Friday evenings feel off, and the reason never has a name."},
    ]

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return replies[len(calls) - 1]

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    asyncio.run(ai_service._hook_bake_off(**_bake_off_kwargs()))
    assert len(calls) == 2
    assert calls[1]["context"] == "Creative plan hook correction"
    prompt = calls[1]["prompt"]
    assert "BAKE-OFF CORRECTION" in prompt
    assert "not a ration" in prompt
    assert "'I' at most" not in prompt
    assert "at most once" not in prompt


# ---------------------------------------------------------------------------
# ADR 0145, addendum 3: the plan and strategy schema descriptions finish it
#
# Addendum 2 named the last two rationing spots as known leftovers: the
# hook_line field descriptions in the plan prompt and the strategy
# prompt — "at most one 'I'" sitting in the schema the model fills in,
# in the same prompts as the rules block that retired the ration. Both
# descriptions now carry the same doctrine as every sibling; the
# character budget on the plan's field and the word budget on the
# strategy's are untouched. The assertions below isolate each schema
# description (the rules block elsewhere in the prompt already speaks
# first person, so a whole-prompt check could not go red).
# ---------------------------------------------------------------------------

def _schema_description(prompt, anchor):
    return prompt.split(anchor, 1)[1].split('"', 1)[0]


def test_the_plan_schema_hook_line_speaks_first_person(monkeypatch):
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return _plan(STRONG_HOOK, STRONG_SCRIPT)

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    asyncio.run(
        ai_service.generate_creative_plan(
            profile={"brand_name": "Journal"},
            template={"name": "T", "hook_seconds": 3},
            duration_seconds=15,
        )
    )
    description = _schema_description(
        calls[0]["prompt"],
        '"hook_line": "one complete spoken opening sentence',
    )
    assert "characters" in description  # the set-length budget survives
    assert "first-person voice" in description
    assert "not a ration" in description
    assert "at most one 'I'" not in description
    assert "at most one 'I'" not in calls[0]["prompt"]


def test_the_strategy_schema_hook_line_speaks_first_person(monkeypatch):
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return {
            "strategy_summary": "s", "audience_problem": "p",
            "emotional_triggers": ["t"], "hook_concept": "c",
            "hook_line": "h", "hook_promise": "p", "hook_action": "a",
            "messaging_pillars": ["m"], "primary_feature": "f",
            "desired_outcome": "o", "mechanism_beat": "mb",
            "payoff_beat": "pb", "differentiation_beat": "b",
            "scene": {"location": "kitchen"},
            "performance": {"movement": "still"},
            "segments": [
                {"index": 0, "role": "hook", "seconds": 3,
                 "goal": "g", "script": "s", "action": "a"},
                {"index": 1, "role": "middle", "seconds": 12,
                 "goal": "g", "script": "s", "action": "a"},
            ],
        }

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    asyncio.run(
        ai_service.generate_video_strategy(
            profile={"brand_name": "Journal"},
            template={"name": "T", "hook_seconds": 3},
            hook_seconds=3, total_duration=15,
        )
    )
    description = _schema_description(
        calls[0]["prompt"],
        '"hook_line": "the single spoken hook line',
    )
    assert "-12 words" in description  # the word budget survives
    assert "first-person voice" in description
    assert "not a ration" in description
    assert "at most one 'I'" not in description
    assert "at most one 'I'" not in calls[0]["prompt"]


# ---------------------------------------------------------------------------
# Kasra's Dec 11 2026 order: the verb-fit law and the both-ends
# settled-loss law, in the one block every hook-writing path reads.
#
# The racing lean shipped lines whose verb outran the founder's
# picks — a quiet Result ("get thoughts out in a quiet minute")
# answered with a racing verb — and a regenerated line opened on
# the settled loss ("I lost another morning…", rated 5/10 live).
# The softening is prompt law in the shared block, so generation
# and regeneration are held to it alike; these pins hold the text
# in the block and in the rewrite prompt that carries it.
# ---------------------------------------------------------------------------

def test_the_block_carries_the_verb_fit_law():
    block = ai_service._spoken_line_rules_block()
    # The verb's pace answers to the Moment and Result picks; a
    # quiet Result may open still and plain, in Kasra's approved
    # shape; and since Dec 22 2026 the hard words never stand
    # in the line at all, at any pace — the reaching verbs
    # carry the striving in a fast moment and a quiet one.
    assert "THE VERB'S PACE MUST FIT THE PICKS" in block
    assert (
        "Tight head at alarm, let's get these thoughts out before "
        "they fade, in one quiet minute."
    ) in block
    assert "never stand in the line at all" in block
    # The motion law itself stands — softened, not removed.
    assert "THE EFFORT IS A VERB IN MOTION" in block


def test_the_block_carries_the_settled_loss_law_at_both_ends():
    block = ai_service._spoken_line_rules_block()
    # The ending's law stands as it stood...
    assert "END MID-REACH, NOT ON THE VERDICT" in block
    assert "and it keeps slipping away" in block
    # ...and the same law now guards the opening: a completed-loss
    # first breath is refused the same way, the cost riding only
    # as a live threat, her next step still carried.
    assert "THE SAME LAW GUARDS THE OPENING" in block
    assert "I lost another morning" in block
    assert "never as something already lost" in block


def test_the_rewrite_prompt_carries_the_fit_law_and_the_both_ends_law(monkeypatch):
    # Regeneration reads the same block — the clearer-hook rewrite
    # prompt — so a regenerated line is held to the softened fit
    # and the both-ends law exactly as a fresh one is.
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return {"hook_line": "After masking all day, the words still are not mine."}

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    asyncio.run(
        ai_service.rewrite_hook_line(
            {"brand_name": "Journal"}, None,
            "Now reflections sound like me after a long day.",
        )
    )
    assert "THE VERB'S PACE MUST FIT THE PICKS" in calls[0]["prompt"]
    assert "THE SAME LAW GUARDS THE OPENING" in calls[0]["prompt"]
