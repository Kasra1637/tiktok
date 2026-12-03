"""Templates are generated from, checked against, and shown as the angle (ADR 0089).

Two failures are pinned here:

- a tailored card about a different problem than the one the founder picked;
- a card whose "Shape" and "In your video" lines describe two different
  openings.

Both are policy, not prompt hope: `check_template_relevance` drops the drifted
template, and `angle_scene.opening_shape` builds the one opening from the First
3 Seconds Promise.
"""
import angle_scene
from angle_policy import (
    angle_grounding,
    duplicate_angle_pairs,
    normalize_content_angles,
    same_moment_angle_pairs,
    same_outcome_goal_pairs,
)
from template_recommendations import (
    check_template_relevance,
    diversify_template_recommendations,
    filter_relevant_templates,
    problem_anchors,
    same_structure_template_pairs,
    score_template_for_angle,
    template_structure_key,
)

# One angle, stated the way the wizard shows it: the Problem and the Promise
# name the same moment, and the promise is what the video opens on.
ANGLE = {
    "id": "a1",
    "kind": "problem_solution",
    "label": "Guessing a feeling before bed",
    "target_audience": "Anyone who cannot name what they feel",
    "user_problem": (
        "On the back step at night, before sleep, you type a guess like happy "
        "and delete it because nothing fits"
    ),
    "hook_promise": (
        "A woman on the back step types the word tired, deletes it, and says "
        "out loud that it is not it either"
    ),
    "app_feature": "Reflections",
    "desired_emotion": "Less stuck",
    "viewer_outcome": "A clearer read on the day",
    "claims_to_respect": [
        "Reflections are suggestions, not a verdict on anyone's inner life",
        "Do not claim the app replaces therapy or professional care",
    ],
}


def _template(name, opening, middle="Then it stops at the reach for the phone."):
    return {
        "id": name.lower().replace(" ", "-"),
        "name": name,
        "category": "pain-point-question",
        "objective": "address_user_problem",
        "opening_structure": opening,
        "middle_structure": middle,
        "app_categories": [],
        "audiences": [],
        "required_assets": ["character_reference"],
        "review_status": "approved",
    }


ON_TOPIC = _template(
    "Name the word that does not fit",
    "The person on the back step at night types the word tired, deletes it, and "
    "says out loud that it is not it either.",
)

# The exact drift the picker showed: templates about the app's general topic


class TestRelevance:
    def test_a_template_about_this_problem_passes(self):
        assert check_template_relevance(ON_TOPIC, ANGLE)["passes"]

    def test_a_template_about_another_problem_fails_with_a_reason(self):
        result = check_template_relevance(DRIFTED[1], ANGLE)
        assert not result["passes"]
        assert "different problem" in result["reason"]

    def test_the_whole_drifted_set_is_dropped(self):
        assert filter_relevant_templates(DRIFTED, ANGLE) == []

    def test_filtering_keeps_the_surviving_order(self):
        second = _template(
            "Say the feeling out loud",
            "The person deletes the word on the back step and says it is not it either.",
        )
        kept = filter_relevant_templates([DRIFTED[0], ON_TOPIC, second], ANGLE)
        assert [t["name"] for t in kept] == [ON_TOPIC["name"], second["name"]]

    def test_without_an_angle_nothing_is_dropped(self):
        # A caller with no angle (approval-time generation) has nothing to be
        # relevant to, so the check never invents a constraint.
        assert filter_relevant_templates(DRIFTED, None) == DRIFTED
        assert problem_anchors({}) == set()

    def test_identity_words_are_not_anchors(self):
        # Templates are written without a gender (ADR 0089), so "woman" could
        # never be shared and must not count against them.
        assert "woman" not in problem_anchors(ANGLE)
        assert "person" not in problem_anchors(ANGLE)


class TestOpeningShape:
    def test_shape_is_built_from_the_promise(self):
        shape = angle_scene.opening_shape(ANGLE)
        assert shape.startswith("The person on the back step types the word tired")
        assert shape.endswith(".")

    def test_shape_never_names_a_gender_or_a_role(self):
        shape = angle_scene.opening_shape(ANGLE)
        assert "woman" not in shape
        assert "founder" not in shape

    def test_shape_is_the_promise_and_nothing_else(self):
        # One character doing one thing: the shape may not carry a second
        # clause of its own, or the card describes two openings again.
        shape = angle_scene.opening_shape(
            ANGLE,
            _template("Name it", "Within the first 3 seconds the person holds both hands up."),
        )
        assert shape == (
            "The person on the back step types the word tired, deletes it, and says "
            "out loud that it is not it either."
        )

    def test_the_template_turn_is_its_own_line(self):
        development = angle_scene.opening_development(
            ANGLE, _template("Name it", "ignored", "Then the person names the gap out loud.")
        )
        assert development == "Then the person names the gap out loud."

    def test_a_middle_written_in_the_prompt_voice_keeps_its_action(self):
        # Model middles read like "The middle names the cost"; the sentence
        # keeps its action and gains the video as its subject rather than
        # losing the subject entirely (ADR 0196).
        development = angle_scene.opening_development(
            ANGLE, _template("Name it", "ignored", "The middle names the cost of guessing.")
        )
        assert development == "The video names the cost of guessing."

    def test_a_middle_that_moves_the_video_to_another_time_is_not_used(self):
        # A middle set at a different time of day is a second opening
        # in disguise: the card keeps the opening alone rather than
        # showing both. A middle that merely moves the video to
        # another PLACE no longer drops — where the video happens is
        # the Location pick's business, never the angle's (Kasra's
        # order, Dec 2 2026).
        template = _template("Name it", "ignored", "Then the person tries again at sunrise.")
        assert angle_scene.opening_development(ANGLE, template) == ""
        assert "sunrise" not in angle_scene.opening_shape(ANGLE, template)

    def test_a_template_never_states_its_own_opening_over_the_promise(self):
        shape = angle_scene.opening_shape(
            ANGLE,
            _template(
                "Journaling is not homework",
                "Within the first 3 seconds the founder says journaling is not homework.",
            ),
        )
        assert "journaling" not in shape
        assert "founder" not in shape

    def test_without_a_promise_the_template_opening_is_all_there_is(self):
        template = _template("Name it", "The founder holds both hands away from the keyboard.")
        assert angle_scene.opening_shape({}, template) == (
            "The person holds both hands away from the keyboard."
        )

    def test_an_approved_hook_line_is_the_shape_exactly_as_written(self):
        # ADR 0108: once a plan exists, the shape quotes what the video
        # actually opens with — never the promise's unspoken words.
        hook = "Waiting for the right words means the day goes unsaid."
        shape = angle_scene.opening_shape(ANGLE, _template("Name it", "ignored"), hook_line=hook)
        assert shape == hook
        assert "I will write it when they have the words" not in shape

    def test_an_approved_middle_is_the_development(self):
        development = angle_scene.opening_development(
            ANGLE,
            _template("Name it", "ignored",
                      "Then they pick up the phone and open the app."),
            middle=("On the porch step, I stopped waiting and just talked, "
                    "messy and out of order. Afterward, the reflection helped me see "
                    "what had happened inside me."),
        )
        assert development == "On the porch step, I stopped waiting and just talked, messy and out of order."
        assert "pick up the phone" not in development

    def test_a_long_development_beat_is_closed_short_at_a_clause_boundary(self):
        # The old rule printed the beat whole (it had replaced a
        # 150-character ellipsis clip). Kasra's order (Dec 2 2026)
        # supersedes it for this line: "Develops as" is shorter,
        # always — one short line of at most 90 characters. The bound
        # is held without reviving the clip: the sentence is closed at
        # a clause boundary inside the bound, in its own words, with a
        # real final word and no ellipsis.
        development = angle_scene.opening_development(
            ANGLE,
            _template(
                "Name it", "ignored",
                "The person keeps typing and deleting the same first word, "
                "noticing that a tight jaw, a shallow breath and a restless "
                "hand all arrive together again, and that saying the feeling "
                "out loud is what finally settles it.",
            ),
        )
        assert len(development) <= 90
        assert "\u2026" not in development
        assert development == (
            "The person keeps typing and deleting the same first word, "
            "noticing that a tight jaw."
        )

    def test_a_long_approved_middle_is_closed_short_the_same_way(self):
        # The approved plan's middle takes the same card line, so it is
        # held to the same bound: its first sentence, closed at a
        # clause boundary inside 90 characters.
        development = angle_scene.opening_development(
            ANGLE,
            _template("Name it", "ignored"),
            middle=(
                "The person continues along the same tree lined path, "
                "noticing that a vague body sensation and a mood shift "
                "arrive together again, and that speaking the words out "
                "loud is what finally settles both of them."
            ),
        )
        assert len(development) <= 90
        assert "\u2026" not in development
        assert development == "The person continues along the same tree lined path."

    def test_the_witnessed_two_sentence_development_comes_back_one_short_line(self):
        # Kasra's screenshot (Dec 2 2026): the card's Develops as ran
        # "The video develops the friction of feeling a sensation
        # without a word for it and the urge to notice where it lives
        # before it builds up, and it." — two long sentences' worth of
        # line trailing off the card. The card now carries one short
        # line, closed whole.
        development = angle_scene.opening_development(
            ANGLE,
            _template(
                "Name it", "ignored",
                "The video develops the friction of feeling a sensation "
                "without a word for it and the urge to notice where it "
                "lives before it builds up, and it.",
            ),
        )
        assert development == (
            "The video develops the friction of feeling a sensation "
            "without a word for it."
        )
        assert len(development) <= 90

    def test_a_long_shape_is_never_cut_mid_thought(self):
        # The shape clipped at 220 characters the same way. An approved hook
        # line is quoted exactly as written (ADR 0108), however long it is.
        hook = (
            "Standing on the back step I keep typing the word tired and "
            "deleting it again because it is not the word and neither is "
            "fine and neither is okay and the longer I stand there the "
            "clearer it gets that I need to say the real one out loud."
        )
        assert len(hook) > 220
        shape = angle_scene.opening_shape(ANGLE, _template("Name it", "ignored"), hook_line=hook)
        assert shape == hook
        assert "\u2026" not in shape

    def test_the_scored_card_quotes_the_plan_when_one_exists(self):
        profile = {"id": "p1", "brand_name": "Vocolens", "app_category": "Health"}
        hook = "Waiting for the right words means the day goes unsaid."
        result = score_template_for_angle(
            ON_TOPIC, profile, ANGLE, "address_user_problem",
            hook_line=hook, middle="I talked and the day went unsaid.",
        )
        assert result["angle_scene"]["shape"] == hook
        assert result["angle_scene"]["development"] == "I talked and the day went unsaid."

    def test_a_chart_promise_is_repaired_to_its_place(self):
        angle = {"hook_promise": "The character scrolls a weekly chart on a phone while leaning on a park railing."}
        shape = angle_scene.opening_shape(angle, {"opening_structure": "Ignored."})
        assert shape == "Leaning on a park railing."
        assert "chart" not in shape.lower()
        assert "phone" not in shape.lower()

    def test_a_stored_chart_angle_is_repaired_on_normalize(self):
        angles = normalize_content_angles(
            [{
                "kind": "problem_solution",
                "target_audience": "a",
                "user_problem": "p",
                "hook_promise": "The character scrolls a weekly chart on a phone while leaning on a park railing.",
                "app_feature": "f",
            }],
            6,
            {"core_features": ["f"]},
        )
        assert angles[0]["hook_promise"] == "Leaning on a park railing"
        assert "chart" not in angles[0]["hook_promise"].lower()


class TestNoStagingLine:
    def test_the_card_payload_carries_no_staging_value(self):
        # Kasra's order (Dec 2 2026): the template card's "In your
        # video" line — "The character's look comes from the photo you
        # upload." — is removed whole, and the staging value that
        # existed only for that line is no longer produced at all:
        # opening_staging is gone and neither the fit dict nor the
        # scored payload carries a staging key.
        assert not hasattr(angle_scene, "opening_staging")
        fit = angle_scene.template_angle_fit(ON_TOPIC, ANGLE)
        assert "staging" not in fit


class TestRecommendationPayload:
    def test_the_scored_card_carries_one_opening_and_the_relevance_verdict(self):
        profile = {"id": "p1", "brand_name": "Vocolens", "app_category": "Health"}
        result = score_template_for_angle(ON_TOPIC, profile, ANGLE, "address_user_problem")
        assert result["angle_scene"]["shape"].startswith("The person on the back step")
        assert "staging" not in result["angle_scene"]
        assert result["relevance"]["passes"] is True
        assert "woman" not in result["angle_scene"]["moment"]

    def test_the_scorer_no_longer_threads_the_camera_to_the_card(self):
        # The setup used to restate the card's staging line indoors
        # under a fixed camera (ADR 0224). The angle carries no place
        # now and the staging line itself is removed (Dec 2 2026), so
        # the card's scene payload is the same under every setup and
        # carries no staging at all.
        profile = {"id": "p1", "brand_name": "Vocolens", "app_category": "Health"}
        fixed = score_template_for_angle(
            ON_TOPIC, profile, ANGLE, "address_user_problem", camera_setup="fixed")
        handheld = score_template_for_angle(ON_TOPIC, profile, ANGLE, "address_user_problem")
        assert fixed["angle_scene"] == handheld["angle_scene"]
        assert "staging" not in fixed["angle_scene"]

    def test_an_off_topic_card_says_why_on_the_card(self):
        # A tailored row for THIS profile that opens elsewhere is the failure
        # this check exists for, and the card says so in plain words.
        profile = {"id": "p1", "brand_name": "Vocolens", "app_category": "Health"}
        template = dict(DRIFTED[1], brand_profile_id="p1")
        result = score_template_for_angle(template, profile, ANGLE, "address_user_problem")
        assert result["relevance"]["passes"] is False
        assert result["limitations"][0] == result["relevance"]["reason"]

    def test_a_curated_shape_is_not_called_off_topic(self):
        # Curated rows are shapes the plan fills with this angle's problem, not
        # content about another one, so they keep a clean card and their score.
        profile = {"id": "p1", "brand_name": "Vocolens", "app_category": "Health"}
        result = score_template_for_angle(DRIFTED[1], profile, ANGLE, "address_user_problem")
        assert result["relevance"]["passes"] is False
        assert result["relevance"]["reason"] not in result["limitations"]

    def test_a_matching_outcome_cannot_rescue_an_off_topic_opening(self):
        # The payoff line and the visual notes describe the result and the
        # look; only what the viewer sees happen is evidence that this card is
        # about the founder's problem.
        template = dict(
            DRIFTED[1],
            outcome="Hears the exact moment a guessed word fails.",
            content_slots={"the_concrete_beat": "The word is not it either."},
            visual_style="Close on the back step at night.",
        )
        assert check_template_relevance(template, ANGLE)["passes"] is False

# (journaling) instead of the problem the founder picked.
DRIFTED = [
    _template("Journaling is not homework",
              "The viewer hears journaling described as schoolwork and feels permission to try again."),
    _template("The blank page stall",
              "The viewer recognizes the stall of an empty journal page and feels understood."),
    _template("Three reasons your journal keeps stalling",
              "The viewer hears the common reasons a journal stalls and picks the one they recognize."),
    _template("Who could pick up your phone",
              "The viewer hears their own hesitation about privacy named out loud."),
]


class TestAngleGrounding:
    """Two-tier grounding (ADR 0125): exact wording still wins, a unique
    near match on word tokens now certifies, ambiguity never does."""

    PROFILE = {"core_features": ["One-tap voice journaling", "Evening mood check-in"]}

    def test_exact_match_still_links(self):
        result = angle_grounding(self.PROFILE, {"app_feature": "One-tap voice journaling"})
        assert result == {"feature": "One-tap voice journaling"}

    def test_reordered_words_paraphrase_links_by_containment(self):
        result = angle_grounding(self.PROFILE, {"app_feature": "voice journaling with one tap"})
        assert result["feature"] == "One-tap voice journaling"

    def test_high_overlap_paraphrase_links_by_jaccard(self):
        profile = {"core_features": [
            "Guided breathing exercises for calmer mornings at home every day",
            "Evening mood check-in",
        ]}
        result = angle_grounding(profile, {
            "app_feature": "Guided breathing exercises for calmer mornings at home every night"})
        assert result["feature"] == "Guided breathing exercises for calmer mornings at home every day"

    def test_a_genuinely_different_feature_does_not_link(self):
        assert angle_grounding(self.PROFILE, {"app_feature": "Photo habit streaks"}) == {}

    def test_two_qualifying_candidates_mean_no_link(self):
        profile = {"core_features": ["One-tap voice journaling", "Voice journaling with one tap"]}
        assert angle_grounding(profile, {"app_feature": "voice journaling one tap"}) == {}

    def test_exact_match_beats_a_near_match_elsewhere(self):
        profile = {"core_features": ["Voice journaling", "One-tap voice journaling"]}
        result = angle_grounding(profile, {"app_feature": "Voice journaling"})
        assert result["feature"] == "Voice journaling"

    def test_outcome_link_resolves_a_paraphrased_from_feature(self):
        profile = {
            "core_features": ["One-tap voice journaling"],
            "outcome_statements": [
                {"from_feature": "voice journaling with one tap",
                 "outcome": "The day gets said out loud"}],
        }
        result = angle_grounding(profile, {"app_feature": "One-tap voice journaling"})
        assert result == {"feature": "One-tap voice journaling",
                          "outcome": "The day gets said out loud"}

    def test_an_outcome_for_another_feature_is_not_pulled_in(self):
        profile = {
            "core_features": ["One-tap voice journaling", "Voice journaling reminders"],
            "outcome_statements": [
                {"from_feature": "voice journaling reminders daily",
                 "outcome": "Never miss the evening prompt"}],
        }
        result = angle_grounding(profile, {"app_feature": "One-tap voice journaling"})
        assert result == {"feature": "One-tap voice journaling"}

    def test_an_ambiguous_from_feature_links_nothing(self):
        profile = {
            "core_features": ["One-tap voice journaling", "Voice journaling with one tap"],
            "outcome_statements": [
                {"from_feature": "voice journaling one tap",
                 "outcome": "The day gets said out loud"}],
        }
        result = angle_grounding(profile, {"app_feature": "One-tap voice journaling"})
        assert result == {"feature": "One-tap voice journaling"}

    def test_a_paraphrased_feature_is_certified_on_normalize(self):
        angles = normalize_content_angles(
            [{"kind": "problem_solution", "target_audience": "a", "user_problem": "p",
              "hook_promise": "h", "app_feature": "voice journaling with one tap"}],
            6, self.PROFILE)
        assert angles[0]["app_feature"] == "One-tap voice journaling"

    def test_unlinked_prose_is_left_as_written_on_normalize(self):
        angles = normalize_content_angles(
            [{"kind": "problem_solution", "target_audience": "a", "user_problem": "p",
              "hook_promise": "h", "app_feature": "A quiet page for the day"}],
            6, self.PROFILE)
        assert angles[0]["app_feature"] == "A quiet page for the day"


class TestSameMomentAngles:
    """Same moment, different words (ADR 0125): token-set overlap catches
    what the trigram check cannot see, and only that."""

    FIRST = {
        "user_problem": "At the kitchen table after dinner, the unsent message sits open and the words will not come",
        "hook_promise": "The character pauses at the kitchen table and says the unsent message out loud",
    }
    SECOND = {
        "user_problem": "The words will not come for the unsent message sitting open at the kitchen table after dinner",
        "hook_promise": "Saying the unsent message out loud, the character pauses by the kitchen table",
    }

    def test_same_moment_in_different_words_is_flagged(self):
        angles = [self.FIRST, self.SECOND]
        # The lexical check cannot see this pair: wording, not moment, differs.
        assert duplicate_angle_pairs(angles) == []
        assert same_moment_angle_pairs(angles) == [(2, 1)]

    def test_the_same_feature_with_genuinely_different_problems_is_not_flagged(self):
        angles = [
            {"app_feature": "Task timer",
             "user_problem": "The grocery list is forgotten at home again and dinner becomes a guessing game all week",
             "hook_promise": "The character reads the list out loud in the supermarket aisle"},
            {"app_feature": "Task timer",
             "user_problem": "A parking ticket arrives in the post for a car sold last spring",
             "hook_promise": "The character laughs while holding the letter beside the mailbox"},
        ]
        assert same_moment_angle_pairs(angles) == []

    def test_a_lexically_flagged_pair_still_flags_on_the_old_path(self):
        angles = [self.FIRST, dict(self.FIRST)]
        assert duplicate_angle_pairs(angles) == [(2, 1)]
        assert same_moment_angle_pairs(angles) == [(2, 1)]


class TestSameOutcomeGoals:
    """Same promised outcome, different goal names (ADR 0126): the six
    goals are distinct by vocabulary name already; this check reads the
    outcome-bearing text (description + why_it_fits) the way the
    same-moment check reads an angle's two fields."""

    SAME_OUTCOME = [
        {"name": "address_user_problem",
         "description": "Shows the missed deadline at the desk while the morning slips away",
         "why_it_fits": "Fits because the angle shows the missed deadline at the desk in the morning"},
        {"name": "feel_seen_and_understood",
         "description": "The missed deadline at the desk, with the morning slipping away",
         "why_it_fits": "Fits because the angle stages the missed deadline at the desk in the morning"},
    ]

    def test_same_outcome_in_different_words_is_flagged(self):
        assert same_outcome_goal_pairs(self.SAME_OUTCOME) == [(2, 1)]

    def test_genuinely_distinct_outcomes_pass(self):
        goals = [
            {"name": "address_user_problem",
             "description": "Gets them naming the problem out loud.",
             "why_it_fits": "Fits this angle's problem."},
            {"name": "feel_seen_and_understood",
             "description": "Makes them feel described, not sold to.",
             "why_it_fits": "Fits this angle's feeling."},
            {"name": "avoid_common_mistake",
             "description": "Catches them before the mistake.",
             "why_it_fits": "Fits this angle's promise."},
            {"name": "create_curiosity",
             "description": "Leaves them wanting the answer.",
             "why_it_fits": "Fits this angle's outcome."},
            {"name": "ease_daily_moment",
             "description": "Makes the daily moment feel lighter.",
             "why_it_fits": "Fits this angle's moment."},
            {"name": "educate_viewers",
             "description": "Leaves them with one thing they got wrong.",
             "why_it_fits": "Fits this angle's feature."},
        ]
        assert same_outcome_goal_pairs(goals) == []

    def test_a_shared_fit_phrase_alone_does_not_flag(self):
        # Both whys lean on the same filler; the promised outcomes differ,
        # and filler alone stays far under the bar.
        goals = [
            {"name": "address_user_problem",
             "description": "Names the exact bill they forgot to pay",
             "why_it_fits": "Fits this angle"},
            {"name": "ease_daily_moment",
             "description": "Shows the quiet minute after the alarm rings",
             "why_it_fits": "Fits this angle"},
        ]
        assert same_outcome_goal_pairs(goals) == []


def _verdict_row(verdict, template_id):
    """One whole-video verdict row, the shape the recommendation read parses."""
    return {"verdict": verdict, "bundle": {"opening_visual": {
        "template_id": template_id, "template_version": 3}}}


def _bare_template(tid="tpl-1", name="Quiet demo"):
    return {
        "id": tid, "objective": "create_curiosity", "app_categories": [],
        "audiences": [], "content_slots": {}, "name": name,
        "category": "demo",
    }


class TestVerdictTemplateRanking:
    """Template ranking learns from whole-video verdicts only (ADR 0127).

    ADR 0124 flagged the scorer's thumbs/outcome inputs as a deliberate
    keep pending a founder decision; the decision is made, so the frozen
    bundles' template ids are the ranking input and the per-element
    record no longer moves a template's score.
    """

    PROFILE = {"id": "app-1"}

    def _score(self, template, rows=()):
        return score_template_for_angle(
            template, self.PROFILE, {}, "create_curiosity", rows)

    def test_worked_verdicts_raise_the_score_and_name_it(self):
        base = self._score(_bare_template())
        lifted = self._score(_bare_template(), [
            _verdict_row("up", "tpl-1"), _verdict_row("up", "tpl-1")])
        assert lifted["score"] == min(10.0, base["score"] + 2.0)
        assert lifted["verdicts"]["worked"] == 2
        assert lifted["verdicts"]["delta"] == 2.0
        assert any("worked 2 time(s)" in r for r in lifted["reasons"])

    def test_a_didnt_work_verdict_pulls_the_score_down(self):
        base = self._score(_bare_template())
        lowered = self._score(_bare_template(), [_verdict_row("down", "tpl-1")])
        assert lowered["score"] == max(0.0, base["score"] - 1.5)
        assert lowered["verdicts"]["didnt_work"] == 1
        assert any("didn't work 1 time(s)" in lim for lim in lowered["limitations"])

    def test_a_worked_verdict_outranks_an_equal_fit_template_without_one(self):
        plain = self._score(_bare_template("tpl-1"))
        proven = self._score(_bare_template("tpl-2"), [_verdict_row("up", "tpl-2")])
        assert proven["score"] > plain["score"]

    def test_verdicts_for_other_templates_do_not_move_this_one(self):
        base = self._score(_bare_template("tpl-1"))
        other = self._score(_bare_template("tpl-1"), [
            _verdict_row("up", "tpl-2"), _verdict_row("down", "tpl-2")])
        assert other["score"] == base["score"]
        assert other["verdicts"]["delta"] == 0

    def test_zero_verdicts_is_exactly_the_base_order(self):
        # No signal, no change: with no verdict rows the score is the base
        # fit score and no verdict reason or limitation appears.
        result = self._score(_bare_template(), [])
        assert result["verdicts"] == {
            "template_id": "tpl-1", "worked": 0, "didnt_work": 0, "delta": 0.0}
        assert not any("worked" in r or "didn't work" in r for r in result["reasons"])
        assert not any("didn't work" in lim for lim in result["limitations"])
        assert result["retired"] is False

    def test_the_verdict_lift_is_capped(self):
        rows = [_verdict_row("up", "tpl-1") for _ in range(10)]
        result = self._score(_bare_template(), rows)
        assert result["verdicts"]["worked"] == 10
        assert result["verdicts"]["delta"] == 3.0


def _structured_template(tid, name, opening="Open on the back step at night.",
                         middle="Then it stops at the reach for the phone.",
                         **overrides):
    template = {
        "id": tid, "name": name, "category": "demo",
        "objective": "create_curiosity", "app_categories": [], "audiences": [],
        "opening_structure": opening, "middle_structure": middle,
        "hook_seconds": 3, "camera_pacing": "quick handheld, hard cut",
        "required_assets": ["character_reference"],
        "content_slots": {"moment": "the reach for the phone"},
    }
    template.update(overrides)
    return template


class TestSameStructureTemplates:
    """Same structure under a different name is one template twice (ADR 0127)."""

    def test_same_structure_different_name_is_flagged(self):
        pair = same_structure_template_pairs([
            _structured_template("tpl-1", "Quiet demo"),
            _structured_template("tpl-2", "Morning version"),
        ])
        assert pair == [("tpl-2", "tpl-1")]

    def test_a_different_middle_is_a_different_structure(self):
        assert same_structure_template_pairs([
            _structured_template("tpl-1", "Quiet demo"),
            _structured_template("tpl-2", "Morning version",
                                 middle="Then a slow zoom on the empty chair."),
        ]) == []

    def test_a_different_camera_setup_is_a_different_structure(self):
        assert same_structure_template_pairs([
            _structured_template("tpl-1", "Quiet demo"),
            _structured_template("tpl-2", "Morning version",
                                 camera_pacing="locked tripod, one slow push"),
        ]) == []

    def test_different_required_assets_are_a_different_structure(self):
        assert same_structure_template_pairs([
            _structured_template("tpl-1", "Quiet demo"),
            _structured_template("tpl-2", "Morning version",
                                 required_assets=["character_reference", "logo"]),
        ]) == []

    def test_the_key_ignores_name_outcome_and_objective(self):
        left = _structured_template("tpl-1", "Quiet demo")
        right = _structured_template(
            "tpl-2", "Morning version", objective="build_trust",
            outcome="A completely different promise to the viewer.")
        assert template_structure_key(left) == template_structure_key(right)


class TestDiversifyRecommendations:
    """The presented set prefers structurally distinct templates (ADR 0127).

    Rank order still rules: diversification only reorders WITHIN the
    presented set's reach, and the set never shrinks below the count the
    picker shows today — duplicates backfill in rank order.
    """

    def _scored(self, specs):
        return [{
            "template": _structured_template(tid, name, **kw),
            "score": 9.0 - i, "retired": retired,
        } for i, (tid, name, retired, kw) in enumerate(specs)]

    def test_a_structural_duplicate_yields_to_a_distinct_template(self):
        scored = self._scored([
            ("tpl-1", "First", False, {}),
            ("tpl-2", "First again", False, {}),
            ("tpl-3", "Distinct", False, {"middle": "A slow zoom instead."}),
            ("tpl-4", "Also distinct", False, {"opening": "Open at the sink."}),
        ])
        visible = diversify_template_recommendations(scored, 3)
        assert [r["template"]["id"] for r in visible] == ["tpl-1", "tpl-3", "tpl-4"]

    def test_duplicates_backfill_when_nothing_distinct_remains(self):
        scored = self._scored([
            ("tpl-1", "First", False, {}),
            ("tpl-2", "First again", False, {}),
            ("tpl-3", "First once more", False, {}),
        ])
        visible = diversify_template_recommendations(scored, 3)
        assert [r["template"]["id"] for r in visible] == ["tpl-1", "tpl-2", "tpl-3"]

    def test_retired_templates_stay_out_of_the_pool_while_enough_active_exist(self):
        scored = self._scored([
            ("tpl-1", "First", False, {}),
            ("tpl-2", "Retired twin", True, {}),
            ("tpl-3", "Distinct", False, {"middle": "A slow zoom instead."}),
            ("tpl-4", "Also distinct", False, {"opening": "Open at the sink."}),
        ])
        visible = diversify_template_recommendations(scored, 3)
        assert [r["template"]["id"] for r in visible] == ["tpl-1", "tpl-3", "tpl-4"]

    def test_fewer_candidates_than_wanted_returns_what_exists(self):
        scored = self._scored([("tpl-1", "Only", False, {})])
        visible = diversify_template_recommendations(scored, 3)
        assert [r["template"]["id"] for r in visible] == ["tpl-1"]
