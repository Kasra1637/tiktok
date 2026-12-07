"""The certified outcome binds the script, never the hook (Kasra's
order, Dec 7 2026).

Kasra's first fresh plan after the Dec 6 hook rules failed live in
the app: "Creative plan could not write the hook line inside the
app's coverage (hook_line does not carry the certified outcome this
video's goal promises...)". ADR 0127 charged the hook with carrying
at least half the certified outcome's key words; a certified outcome
is phrased in the solution's words, while the Dec 6 rules bind the
hook to plain words spoken from before the app, inside the pain —
the two orders could not both bind one short line, so the bounded
correction loops exhausted and the whole plan was refused, no draft
saved.

The charge now lives at the script's seat: the hook is never charged
for the outcome's words, and the script's answer must carry them —
enforced by the answer gate in its stand-down shape, so a script
that cannot be corrected inside the budget ships as settled rather
than failing the plan. The fixtures below are the live failure's
own shape: Kasra's approved hook ("I can't find the words for how
I feel") under the certified outcome his goal recorded ("Hearing
your own words reflected back as a clear emotion name") — solution
words a before-the-app pain hook cannot honestly carry.
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ai_service


CERTIFIED_PROFILE = {
    "brand_name": "Vocolens",
    "core_features": ["Voice journal"],
    "outcome_statements": [{
        "from_feature": "Voice journal",
        "outcome": "Hearing your own words reflected back as a clear emotion name",
    }],
}
CERTIFIED_ANGLE = {
    "kind": "problem_solution",
    "app_feature": "Voice journal",
    "target_audience": "People who feel a feeling they cannot name",
    "user_problem": "The feeling sits in my chest and I cannot find the words for it.",
    "hook_promise": "A person sitting with a tight chest, the feeling unnamed.",
}
CERTIFIED_OUTCOME = (
    "Hearing your own words reflected back as a clear emotion name")
# Kasra's approved plain-words, before-the-app hook: it carries one
# of the outcome's seven key terms ("words") — far under the old
# hook charge's half-the-terms bar.
PAIN_HOOK = "I can't find the words for how I feel."
# The script speaks the solution, so it can carry the outcome's key
# words in its answer — and does here.
CARRYING_SCRIPT = (
    "I speak it out loud and the word lands. Hearing my own words "
    "reflected back gives this feeling its clear emotion name, "
    "and the morning loosens."
)
# The same story with none of the outcome's key terms in it.
UNCARRYING_SCRIPT = (
    "I speak it out loud and something lands. The tight place "
    "in my chest loosens a little as I stay with it. I still wonder "
    "what this feeling is carrying."
)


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


def _generate(monkeypatch, plan):
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return plan

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    result = asyncio.run(
        ai_service.generate_creative_plan(
            profile=dict(CERTIFIED_PROFILE),
            template={"name": "T", "hook_seconds": 3},
            angle=dict(CERTIFIED_ANGLE),
            duration_seconds=15,
        )
    )
    return result, calls


def test_a_pain_hook_under_a_certified_outcome_ships(monkeypatch):
    # The live failure, reproduced: on the old code this generation
    # raised — the editorial loop charged the hook with the outcome's
    # words on every attempt and refused the plan. The hook now
    # stands exactly as written, and a compliant first draft (the
    # script carries the outcome) needs no correction pass at all.
    result, calls = _generate(monkeypatch, _plan(PAIN_HOOK, CARRYING_SCRIPT))
    assert result["hook_line"] == PAIN_HOOK
    assert result["script"] == CARRYING_SCRIPT
    assert all("EDITORIAL CORRECTION" not in c["prompt"] for c in calls)


def test_an_uncarrying_script_is_charged_at_the_answer_gate_and_the_plan_still_ships(
        monkeypatch):
    # The outcome's charge moved, not vanished: a script carrying
    # none of its key terms is charged by name at the answer gate,
    # corrected inside the bounded attempts — and when the words
    # never land, the gate stands the plan down instead of refusing
    # it. On the old code this generation died in the editorial loop
    # over the hook and never reached the answer gate at all.
    result, calls = _generate(
        monkeypatch, _plan(PAIN_HOOK, UNCARRYING_SCRIPT))
    assert result["hook_line"] == PAIN_HOOK
    assert result["script"] == UNCARRYING_SCRIPT
    assert any(
        "ANSWER CORRECTION" in c["prompt"]
        and "certified outcome" in c["prompt"]
        for c in calls)


def test_the_script_outcome_charge_and_its_bar():
    charged = ai_service._script_outcome_issue(
        UNCARRYING_SCRIPT, CERTIFIED_OUTCOME)
    assert "certified outcome" in charged
    assert CERTIFIED_OUTCOME in charged
    assert ai_service._script_outcome_issue(
        CARRYING_SCRIPT, CERTIFIED_OUTCOME) == ""
    # No certified outcome (older projects, uncertified angles)
    # means no charge, exactly as before.
    assert ai_service._script_outcome_issue(UNCARRYING_SCRIPT, "") == ""
