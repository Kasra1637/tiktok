"""Angles carry no place (Kasra's order, Dec 2 2026).

The audience angle stays the angle — kind, audience, the moment and its
cost, the promise, the feeling — and names no place anywhere: the
founder's Location pick is the single source for where the video
happens, and the split holds through generation, plan, strategy,
templates and render. These pins cover the deterministic conviction in
angle_policy and the prompt surfaces that used to take a place from
the angle; the consumer pins live with their own test files
(test_angle_scene, test_location_source, test_generation_api).
"""
import angle_policy
import angle_scene


def _angle(label, user_problem, hook_promise):
    return {
        "kind": "problem_solution", "label": label,
        "target_audience": "Busy professionals",
        "user_problem": user_problem, "hook_promise": hook_promise,
        "app_feature": "Task timer", "desired_emotion": "Relief",
        "viewer_outcome": "Starting without setup friction",
        "claims_to_respect": [],
    }


PLACE_FREE_SET = [
    _angle("First task focus",
           "The late start loses the morning focus time",
           "One task before the day fills"),
    _angle("Paper rota",
           "Paper rota disappears before the shift swap",
           "Where is the rota?"),
    _angle("Tea goes cold",
           "Timer setup eats the first work block",
           "Start before tea cools"),
    _angle("The forgotten note",
           "The grocery note is forgotten again",
           "Remember the list before the till"),
]


class TestPlaceConviction:
    def test_the_witnessed_kitchen_door_moment_is_convicted_by_name(self):
        # The failure Kasra's order names: a moment staged at a place,
        # here the kitchen door of the old generation prompt's own
        # worked example.
        angles = [_angle(
            "One line first",
            "She stops at the kitchen door, phone out, and writes one "
            "line before the kettle boils",
            "One line before the kettle boils",
        )]
        hits = angle_policy.place_carrying_angles(angles)
        assert len(hits) == 1
        index, label, wordings = hits[0]
        assert index == 1
        assert label == "One line first"
        assert any("kitchen" in wording for wording in wordings), wordings

    def test_a_locative_phrase_is_convicted(self):
        angles = [_angle("Bus task", "The late start loses focus time",
                         "One task on the bus")]
        hits = angle_policy.place_carrying_angles(angles)
        assert len(hits) == 1
        assert any("bus" in wording for wording in hits[0][2])

    def test_at_home_is_a_place_but_the_home_screen_is_not(self):
        at_home = [_angle("Home start", "The list waits at home again",
                          "One line before the day fills")]
        assert angle_policy.place_carrying_angles(at_home)
        home_screen = [_angle(
            "Home screen start",
            "The home screen buries the one button that starts the timer",
            "One tap from the first screen")]
        assert angle_policy.place_carrying_angles(home_screen) == []

    def test_whole_tokens_only_never_substrings(self):
        # "desktop" contains "desk" and "sparkling" contains "park";
        # neither is a place, and neither may convict.
        angles = [_angle(
            "Desktop start",
            "The desktop app loses the thread before the first task",
            "One sparkling idea, written down before it fades")]
        assert angle_policy.place_carrying_angles(angles) == []

    def test_place_free_sets_pass_untouched(self):
        assert angle_policy.place_carrying_angles(PLACE_FREE_SET) == []

    def test_time_and_cost_prose_is_not_place(self):
        angles = [_angle(
            "Night list",
            "At night the unfinished list costs another hour of sleep",
            "Name one task before midnight")]
        assert angle_policy.place_carrying_angles(angles) == []


class TestPromptsCarryNoAnglePlace:
    def test_strategy_guidance_has_no_angle_scene_block(self):
        import ai_service
        angle = {"hook_promise": "A person steps outside an office "
                                 "building after a call"}
        guidance = ai_service.scene_location_guidance(angle)
        assert "ANGLE SCENE" not in guidance
        assert "ANGLE PLACE" not in guidance
        # The usage_moments steering that never belonged to the angle
        # stands exactly as it was.
        assert "scene.location must come from usage_moments" in guidance
        assert guidance == ai_service.scene_location_guidance()

    def test_a_vague_angle_invents_no_place(self):
        import ai_service
        vague = {"hook_promise": "Right after a hard conversation"}
        assert "ANGLE PLACE" not in ai_service.scene_location_guidance(vague)
        assert "ANGLE PLACE" not in ai_service._angle_goal_block(vague, "")

    def test_the_goal_block_binds_the_moment_without_a_place(self):
        import ai_service
        angle = {"hook_promise": "A person steps outside an office "
                                 "building after a call",
                 "user_problem": "Calls eat the first work block"}
        block = ai_service._angle_goal_block(angle, "")
        assert "steps outside an office building" in block
        assert "(outdoors)" not in block
        assert "(indoors)" not in block
        assert "PLACE + TIME" not in block

    def test_the_scene_moment_is_the_bare_moment(self):
        import ai_service
        angle = {"hook_promise": "A person steps outside an office "
                                 "building after a call"}
        assert ai_service._angle_scene_moment(angle) == \
            angle_scene.angle_moment(angle)
        assert "(outdoors)" not in ai_service._angle_scene_moment(angle)


class TestTheAngleSceneCarriesNoPlace:
    def test_angle_scene_returns_moment_and_time_only(self):
        scene = angle_scene.angle_scene(
            {"hook_promise": "A person names the feeling at night"})
        assert scene == {"moment": "A person names the feeling at night",
                         "time": "night"}

    def test_scene_of_still_reads_place_from_other_text(self):
        # The Location's own lines are still judged with the place
        # reading (reconcile_location, ADR 0090): only the ANGLE's
        # scene stopped carrying a place.
        assert angle_scene.scene_of("A park bench by the pond")["place"] \
            == "outdoor"
        assert angle_scene.scene_of("A quiet kitchen at night") == \
            {"place": "indoor", "time": "night"}
