import asyncio

import ai_service
import creative_quality


HOOK = "I try seeing my week as calm summary instead of remembering."
SCRIPT = ("I shake my head slowly, eyes closed, letting jumbled days pile up. "
          "My shoulders loosen and my breathing slows. I wonder how those moments look together.")
DEMO = "Show the real weekly summary of the speaker's voice entries."


def test_voccelens_draft_gets_actionable_advice_without_a_model():
    note = creative_quality.pre_render_note(HOOK, SCRIPT, DEMO)
    assert note["target"] == "script"
    assert "acting direction" in note["reason"]
    assert creative_quality.pre_render_note(
        "I'm trying to make sense of my week.",
        "The hard days are the ones I remember. Hearing the good moments changes how the week feels. What do my voice notes show?",
        DEMO,
    ) is None


def test_missing_demo_is_an_edit_not_a_passed_review():
    assert creative_quality.pre_render_note("I'm trying to remember my week.", "What do my notes show?", "")["target"] == "demo_brief"


def test_existing_craft_call_accepts_one_grounded_note_and_stamps_demo(monkeypatch):
    calls = []
    note = {"target": "demo_brief", "reason": "Show the weekly summary, not just the home screen."}

    async def evaluate(*args, **kwargs):
        calls.append((args, kwargs))
        return {"pre_render_note": note, "dimensions": {
            key: {"score": 5, "evidence": ["Observed"], "next_step": "Keep it concise."}
            for key, *_ in creative_quality._DIMENSIONS
        }}

    monkeypatch.setattr(ai_service, "_chat_json", evaluate)
    output = asyncio.run(ai_service.assess_spoken_quality_with_model(
        "I'm trying to make sense of my week.", "What do my notes show?", demo_brief=DEMO,
    ))
    assert output["pre_render_note"] == note
    assert len(calls) == 1
    assert DEMO in calls[0][0][1]
    assert "pre_render_note" in calls[0][1]["json_schema"]["properties"]
    assert ai_service.quality_report_stamp(HOOK, SCRIPT, demo_brief=DEMO) != ai_service.quality_report_stamp(
        HOOK, SCRIPT, demo_brief="Show the home screen."
    )
