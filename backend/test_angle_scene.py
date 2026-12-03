"""The angle owns when the video happens, never where (Kasra's order,
Dec 2 2026): its time of day still binds the dropdowns, the look and
the template fit, but its place binds nothing — the founder's Location
pick is the only place source. `scene_of` still reads place from other
text (the Location's own lines, judged by reconcile_location)."""
import subprocess
import sys
import asyncio
from pathlib import Path

import pytest

import angle_scene
import template_library
from template_recommendations import score_template_for_angle

OFFICE = {"id": "a1", "hook_promise": "a person steps outside an office building after a call"}


def test_policy_imports_no_adapter():
    result = subprocess.run(
        [sys.executable, "-c", (
            "import angle_scene, sys; "
            "bad = {'server', 'ai_service', 'auth', 'httpx', 'fastapi', 'aiosqlite'} & set(sys.modules); "
            "assert not bad, bad"
        )], cwd=Path(__file__).resolve().parent, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr


def test_the_angle_scene_carries_the_moment_and_time_only():
    # The angle's own scene no longer carries a place at all: the pick
    # is the only place source. The place READING of text stands —
    # scene_of still reads it for the Location's own lines.
    scene = angle_scene.angle_scene(OFFICE)
    assert scene == {
        "moment": "A person steps outside an office building after a call",
        "time": "",
    }
    assert angle_scene.scene_of(OFFICE["hook_promise"])["place"] == "outdoor"


def test_dropdowns_are_not_filtered_by_the_angles_place():
    # The Location list is the profile's own options, whole: an indoor
    # option stands for an angle whose moment reads outdoors, and the
    # angle's moment never enters the list — the founder picks the
    # place, the angle does not offer one.
    options = template_library.DIRECTION_OPTIONS["wellness"]
    fitted = angle_scene.fit_direction_options(options, OFFICE)
    assert fitted["location"] == options["location"]
    assert "Living room" in fitted["location"]
    assert "A person steps outside an office building after a call" \
        not in fitted["location"]
    assert "angle_moment" not in fitted


def test_dropdowns_still_drop_options_at_a_clashing_time():
    # The angle still owns WHEN: a morning lighting option contradicts
    # a night moment and is removed, place never enters into it.
    options = template_library.DIRECTION_OPTIONS["wellness"]
    night = {"hook_promise": "A person names the feeling at night"}
    fitted = angle_scene.fit_direction_options(options, night)
    assert "Soft morning window light" not in fitted["lighting"]
    assert len(fitted["lighting"]) >= 3
    assert fitted["location"] == options["location"]


def test_no_angle_leaves_dropdowns_unchanged():
    options = template_library.DIRECTION_OPTIONS["wellness"]
    fitted = angle_scene.fit_direction_options(options, None)
    assert fitted["location"] == options["location"]


def test_a_place_only_clash_no_longer_adjusts_the_look():
    # The look's place clauses are the Location pick's business now:
    # an indoor look under an outdoor-reading angle comes back
    # untouched, with no note.
    out = angle_scene.reconcile_look(
        "Quiet living room corner, Warm low lamp glow, Plain charcoal t-shirt", OFFICE
    )
    assert out == {
        "visual_direction": "Quiet living room corner, Warm low lamp glow, "
                            "Plain charcoal t-shirt",
        "note": "", "dropped": [],
    }


def test_a_time_clash_still_adjusts_the_look_with_a_note():
    night = {"hook_promise": "A person names the feeling at night"}
    out = angle_scene.reconcile_look(
        "Soft morning window light, Plain charcoal t-shirt", night
    )
    assert "morning" not in out["visual_direction"].lower()
    assert "Plain charcoal t-shirt" in out["visual_direction"]
    assert out["visual_direction"].startswith("A person names the feeling at night")
    assert "adjusted your look" in out["note"]


def test_matching_look_is_untouched():
    out = angle_scene.reconcile_look("Plain charcoal t-shirt", OFFICE)
    assert out == {"visual_direction": "Plain charcoal t-shirt", "note": "", "dropped": []}


def test_night_bed_template_ranks_lower_for_a_morning_angle():
    # The fit judges TIME now, not place: a template opening at night
    # contradicts an angle whose moment is the morning, and ranks lower
    # with the plain reason first.
    morning = {"id": "a1", "hook_promise": "a person steps outside an office building in the morning after a call"}
    bed = {"name": "Bed", "opening_structure": "Lies in bed late at night with racing thoughts"}
    neutral = {"name": "Neutral", "opening_structure": "Names the frustration in one line"}
    profile = {"id": "p1"}
    a = score_template_for_angle(bed, profile, morning, "")
    b = score_template_for_angle(neutral, profile, morning, "")
    assert a["angle_scene"]["fits"] is False
    assert a["limitations"][0].startswith("Doesn't fit this angle")
    assert b["angle_scene"]["fits"] is True
    assert a["score"] <= b["score"]


def test_conflicting_example_is_flagged_for_replacement():
    tpl = {"opening_structure": "Names the frustration", "example_preview": "Lies in bed at eleven at night"}
    morning = {"id": "a1", "hook_promise": "a person steps outside an office building in the morning after a call"}
    assert angle_scene.template_angle_fit(tpl, morning)["example_conflicts"] is True
    # A place-only difference no longer flags the example: the example's
    # night means nothing to an angle that names no time of day.
    assert angle_scene.template_angle_fit(tpl, OFFICE)["example_conflicts"] is False


def test_prompts_bind_the_angle_moment_and_name_the_pain():
    import ai_service
    # The strategy guidance no longer takes a scene from the angle at
    # all — no ANGLE SCENE block for any angle; the usage_moments
    # steering that never belonged to the angle stands.
    assert "ANGLE SCENE" not in ai_service.scene_location_guidance(OFFICE)
    assert "ANGLE SCENE" not in ai_service.scene_location_guidance()
    assert "scene.location must come from usage_moments" in \
        ai_service.scene_location_guidance(OFFICE)
    # The pain-first doctrine (ADR 0289, Kasra's order Nov 23 2026):
    # the hook names the internal pain the app resolves, never the
    # app's activity — the old NAME THE ACTION rule, whose exemplar
    # was a journaling line, is superseded.
    block = ai_service._spoken_line_rules_block()
    assert "NAME THE PAIN, NOT THE ACTIVITY" in block
    assert "NAME THE ACTION" not in block
    assert "nobody cares about writing a journal" in block
    assert "the demo that follows lands as the answer" in block
    # The goal block still binds the whole video to the angle's moment
    # and its time — and names no place for it: the moment stands bare,
    # with no "(outdoors)" the angle used to append.
    goal_block = ai_service._angle_goal_block(OFFICE, "")
    assert "steps outside an office building" in goal_block
    assert "(outdoors)" not in goal_block
    assert "PLACE + TIME" not in goal_block


TRAVEL_MOMENTS = [
    ("stuck on her commute home after work", "outdoor", "evening"),
    ("waiting on the station platform", "outdoor", ""),
    ("sitting in her parked car before going in", "indoor", ""),
    ("on the train at the end of the day", "", "evening"),
    ("walks out of the office after a long meeting", "outdoor", ""),
    ("alone in his apartment on a Sunday", "indoor", ""),
    ("steps out of the car outside the cafe", "outdoor", ""),
]


def test_travel_and_room_wording_is_read():
    for moment, place, time in TRAVEL_MOMENTS:
        assert angle_scene.scene_of(moment) == {"place": place, "time": time}, moment


def test_lighting_words_are_not_mistaken_for_places():
    assert angle_scene.scene_of("Flat even studio light")["place"] == ""


def test_hook_rewrite_returns_the_clearer_line(monkeypatch):
    import ai_service
    # The canned reply carries its period: since ADR 0231 the rewrite
    # surface runs the finished-sentence gate, and a reply without a
    # terminator is a fragment it corrects or refuses, never returns.
    seen = {}

    async def fake_chat(**kwargs):
        seen.update(kwargs)
        return {"hook_line": "I don't want to write in my journal today."}
    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    line = asyncio.run(ai_service.rewrite_hook_line(
        {"brand_name": "Voice Journal"}, OFFICE, "I don't want to type anything"))
    assert line == "I don't want to write in my journal today."
    assert "I don't want to type anything" in seen["prompt"]
    assert "NAME THE PAIN, NOT THE ACTIVITY" in seen["prompt"]
    assert seen["json_schema"] is ai_service.HOOK_REWRITE_JSON_SCHEMA


def test_hook_rewrite_refuses_empty_and_unchanged(monkeypatch):
    import ai_service

    async def same(**kwargs):
        return {"hook_line": "I don't want to type anything"}
    monkeypatch.setattr(ai_service, "_chat_json", same)
    with pytest.raises(RuntimeError):
        asyncio.run(ai_service.rewrite_hook_line({}, OFFICE, "   "))
    with pytest.raises(RuntimeError):
        asyncio.run(ai_service.rewrite_hook_line({}, OFFICE, "I don't want to type anything"))

