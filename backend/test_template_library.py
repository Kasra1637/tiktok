"""
Tests for the Hook Template Library: curated seed integrity, controlled
vocabularies, duration clamping, and the recommendation scorer.

Pure unit tests — no network, no database. The DB-backed endpoint behaviour
lives in test_template_library_api.py.
"""
import pytest

import template_library as tl
from template_recommendations import score_template_for_angle as _score_template_for_angle


class TestCuratedSeeds:
    """The shipped library must be complete, abstract, and honestly labelled."""

    def test_ten_templates_seeded(self):
        assert len(tl.CURATED_TEMPLATES) == 10

    def test_every_template_has_full_structure(self):
        """
        A template missing any structural field cannot drive a generation.

        `continuation_structure` + `cta_pattern` used to be required here. They
        are replaced by `middle_structure`, one field, and the list below
        deliberately does NOT ask for a CTA: a template promising a closing
        action would be describing footage this product does not make.
        """
        required = (
            "name", "category", "opening_structure", "hook_seconds",
            "middle_structure", "visual_style",
            "camera_pacing", "required_assets", "default_duration", "content_slots",
        )
        for tpl in tl.CURATED_TEMPLATES:
            for key in required:
                assert tpl.get(key), f"{tpl.get('name')} is missing {key}"

    def test_no_template_carries_the_retired_arc_fields(self):
        """
        `middle_structure` replaced `continuation_structure` + `cta_pattern`, so
        a curated row holding either would describe footage this product does not
        generate — a third beat would be the product demo, and a CTA beat has no
        ending left to write towards.
        """
        for tpl in tl.CURATED_TEMPLATES:
            assert "continuation_structure" not in tpl, tpl["name"]
            assert "cta_pattern" not in tpl, tpl["name"]

    def test_the_middle_never_describes_a_demonstration(self):
        """
        Each curated middle has to stop at the reach, because the demo and the
        call to action are the founder's own footage. A template whose middle
        "shows the app working" would reintroduce the product demo through the
        template library, which is the one route the plan and strategy prompts
        cannot police.
        """
        for tpl in tl.CURATED_TEMPLATES:
            middle = tpl["middle_structure"].lower()
            for banned in ("show the app", "show the feature", "demo the app",
                           "screen recording", "swipe to", "tap through"):
                assert banned not in middle, f"{tpl['name']} uses {banned!r}"

    def test_categories_are_all_in_vocabulary(self):
        for tpl in tl.CURATED_TEMPLATES:
            assert tpl["category"] in tl.HOOK_CATEGORIES, tpl["name"]

    def test_objectives_are_all_in_vocabulary(self):
        for tpl in tl.CURATED_TEMPLATES:
            assert tpl["objective"] in tl.VIDEO_OBJECTIVES, tpl["name"]

    def test_every_angle_has_six_unique_recommended_existing_goals(self):
        assert set(tl.ANGLE_GOAL_RECOMMENDATIONS) == set(tl.CONTENT_ANGLE_KINDS)
        for kind, goals in tl.ANGLE_GOAL_RECOMMENDATIONS.items():
            assert len(goals) == 6, kind
            assert len(set(goals)) == 6, kind
            assert set(goals) <= set(tl.VIDEO_OBJECTIVES), kind

    def test_pain_focused_angles_prioritize_viewer_problem_goals(self):
        assert tl.ANGLE_GOAL_RECOMMENDATIONS["problem_solution"][:3] == (
            "address_user_problem", "feel_seen_and_understood", "avoid_common_mistake"
        )
        assert "demonstrate_feature" not in tl.ANGLE_GOAL_RECOMMENDATIONS["problem_solution"]

    def test_feature_angles_prioritize_feature_and_explanation_goals(self):
        assert tl.ANGLE_GOAL_RECOMMENDATIONS["feature_demonstration"][:3] == (
            "demonstrate_feature", "explain_app", "achieve_desired_outcome"
        )


    def test_every_template_requires_exactly_the_character_reference(self):
        """
        Face-only library: the character reference is the single permitted
        asset kind. Every template puts the founder on camera, so each one
        requires exactly ["character_reference"] — no screenshots, recordings,
        logos, photos, or audio, not even as options.
        """
        for tpl in tl.CURATED_TEMPLATES:
            assert tpl["required_assets"] == ["character_reference"], tpl["name"]

    def test_hook_seconds_land_inside_the_hook_window(self):
        """
        Was pinned to the first three seconds, which every curated template
        happened to satisfy. The window is now named: 2-4 seconds, and 4 is the
        ceiling because the first four seconds are the only window a viewer
        decides in. A hook that needs longer to land is not a hook.
        """
        assert tl.MIN_HOOK_SECONDS == 2
        assert tl.MAX_HOOK_SECONDS == 4
        for tpl in tl.CURATED_TEMPLATES:
            assert tl.MIN_HOOK_SECONDS <= tpl["hook_seconds"] <= tl.MAX_HOOK_SECONDS, tpl["name"]

    def test_the_hook_fits_inside_its_own_piece(self):
        """
        The hook is directorial — where the middle begins — so it can never eat
        the whole runtime. A 4s hook on a 8s piece still leaves four seconds of
        middle to film, which is the least this product can produce.
        """
        for tpl in tl.CURATED_TEMPLATES:
            assert tpl["hook_seconds"] < tpl["default_duration"], tpl["name"]

    def test_durations_are_supported_values(self):
        for tpl in tl.CURATED_TEMPLATES:
            assert tpl["default_duration"] in tl.SUPPORTED_DURATIONS, tpl["name"]

    def test_no_template_claims_to_be_proven(self):
        """
        No template has internal performance data, so nothing may be described
        as proven. This is the wording rule from the product spec.
        """
        for tpl in tl.CURATED_TEMPLATES:
            blob = " ".join(str(v) for v in tpl.values()).lower()
            for banned in ("proven", "guaranteed", "viral"):
                assert banned not in blob, f"{tpl['name']} uses {banned!r}"

    def test_no_template_requires_a_source_video(self):
        """
        The library replaced exact-match recreation, so a template must be
        usable with no source clip at all.
        """
        for tpl in tl.CURATED_TEMPLATES:
            assert "reference_video_path" not in tpl
            for asset in tpl["required_assets"]:
                assert asset != "reference_video", tpl["name"]

    def test_content_slots_are_non_empty(self):
        for tpl in tl.CURATED_TEMPLATES:
            assert isinstance(tpl["content_slots"], dict) and tpl["content_slots"]

    def test_retired_interface_led_templates_are_gone(self):
        """
        Templates whose whole mechanic was real app footage were deleted, not
        rewritten: no screenshot, recording, logo, or product shot can ever be
        uploaded again, so nothing may reference them.
        """
        names = {tpl["name"] for tpl in tl.CURATED_TEMPLATES}
        for retired in (
            "Before and After",
            "Quick App Demonstration",
            "Feature Reveal",
            "Competitor Alternative",
            "Fast Tutorial",
            "Screen-Recording Reveal",
            "Problem, App, Result",
            "Three Taps to Solve This",
        ):
            assert retired not in names, retired

    def test_creator_photo_is_gone_everywhere(self):
        """
        Inversion of the old pin. creator_photo never anchored a face and no
        second upload kind survives: "Three Mistakes" and "Short
        Transformation Story" are presenter-led now and require the same
        character reference as everything else.
        """
        for tpl in tl.CURATED_TEMPLATES:
            assert "creator_photo" not in tpl["required_assets"], tpl["name"]
        by_name = {tpl["name"]: tpl for tpl in tl.CURATED_TEMPLATES}
        for name in ("Three Mistakes", "Short Transformation Story"):
            assert by_name[name]["required_assets"] == ["character_reference"]

    def test_seed_rows_carry_honest_evidence_note(self):
        for row in tl.curated_template_rows():
            assert "No internal performance data" in row["evidence_note"]
            assert row["origin"] == "curated"
            assert row["review_status"] == "approved"
            assert row["archived"] == 0

    def test_every_template_carries_a_viewer_outcome(self):
        """
        The picker leads each card with what the viewer ends up with, so a
        template without one is described only by its mechanics again.
        """
        for tpl in tl.CURATED_TEMPLATES:
            assert isinstance(tpl.get("outcome"), str) and tpl["outcome"].strip(), (
                f"{tpl.get('name')} has no outcome"
            )

    def test_outcomes_are_distinct_per_template(self):
        """
        One shared sentence across templates would make the picker read as
        ten copies of the same promise. Each mechanic earns its own outcome.
        """
        outcomes = [tpl["outcome"].strip() for tpl in tl.CURATED_TEMPLATES]
        assert len(set(outcomes)) == len(outcomes)

    def test_outcomes_name_no_mechanic_and_claim_nothing(self):
        """
        An outcome that says "hook", "slot" or "structure" is the feature
        list wearing outcome clothes; one that says "proven" or "guaranteed"
        is a performance claim with no data behind it. Both fail the wording
        rule from the product spec.
        """
        for tpl in tl.CURATED_TEMPLATES:
            lowered = tpl["outcome"].lower()
            for banned in ("hook", "slot", "structure", "template",
                           "proven", "guaranteed", "viral"):
                assert banned not in lowered, f"{tpl['name']} outcome uses {banned!r}"


class TestVocabularies:
    def test_twelve_content_angle_kinds(self):
        assert len(tl.CONTENT_ANGLE_KINDS) == 12

    def test_every_objective_outcome_is_a_capitalized_sentence(self):
        """
        These are shown on their own line under the goal name on the picker,
        where a lowercase opener reads as a typo rather than a clause. They
        used to be lowercase clause fragments ("catches them before the
        mistake") and the picker displayed them verbatim.
        """
        for objective, outcome in tl.OBJECTIVE_OUTCOMES.items():
            assert outcome[:1].isupper(), f"{objective}: {outcome!r}"

    def test_unknown_values_fall_back(self):
        assert tl.normalize_category("not-a-real-category") == "other"
        assert tl.normalize_objective("not_a_real_objective") == ""
        assert tl.normalize_angle_kind("nonsense") == "problem_solution"
        assert tl.normalize_asset_kind("nonsense") == ""

    def test_normalizers_accept_loose_input(self):
        assert tl.normalize_category("Pain Point Question") == "pain-point-question"
        assert tl.normalize_category("pain_point_question") == "pain-point-question"
        assert tl.normalize_objective("Build Awareness") == "build_awareness"
        assert tl.normalize_angle_kind("Before-After") == "before_after"

    def test_empty_input_is_safe(self):
        assert tl.normalize_category(None) == "other"
        assert tl.normalize_objective(None) == ""
        assert tl.normalize_angle_kind("") == "problem_solution"


class TestGoalSuggestionVariants:
    """The Shuffle button's contract, without a database: every angle kind
    offers exactly six suggestions, and variants 1..3 are three distinct
    non-starting orders, so every press shows a fresh list."""

    def test_every_kind_recommends_exactly_six_goals(self):
        assert len(tl.ANGLE_GOAL_RECOMMENDATIONS) == 12
        for kind, goals in tl.ANGLE_GOAL_RECOMMENDATIONS.items():
            assert len(goals) == 6, f"{kind}: {goals!r}"
            assert len(set(goals)) == 6, f"{kind} repeats a goal: {goals!r}"

    def test_shuffled_variants_are_distinct_for_every_kind(self):
        # Regression: the old stride (variant*5 mod 6 with an `or 1`
        # fallback) collided for every one-underscore kind, so the second
        # and third presses showed the identical order.
        for kind in tl.ANGLE_GOAL_RECOMMENDATIONS:
            start = tl.goal_suggestions_for_kind(kind, 0)
            orders = [tl.goal_suggestions_for_kind(kind, v) for v in (1, 2, 3)]
            for order in orders:
                assert len(order) == 6
                assert sorted(order) == sorted(start)
                assert order != start, f"{kind}: a shuffled order equals the curated one"
            assert len({tuple(o) for o in orders}) == 3, f"{kind}: two presses share an order"

    def test_cycle_never_returns_to_the_curated_order(self):
        # Regression: the old cycle landed on a fourth value that collapsed
        # back to variant 0, so every fourth press snapped the list back to
        # the exact order the founder started from.
        assert tl.next_goal_suggestion_variant(None) == 1
        assert tl.next_goal_suggestion_variant(0) == 1
        assert tl.next_goal_suggestion_variant(1) == 2
        assert tl.next_goal_suggestion_variant(2) == 3
        assert tl.next_goal_suggestion_variant(3) == 1
        assert tl.next_goal_suggestion_variant("garbage") == 1


class TestProfileTailoredGoalOrder:
    """The six suggestions keep their kind, but their starting order follows
    the profile: a goal the profile gives nothing to stand on drops to the
    back instead of leading the row."""

    PROFILE_WITHOUT_ALTERNATIVE = {
        "brand_description": "A journaling app with short prompts and reminders.",
        "differentiation": "Private by design, works offline.",
        "viewer_objections": [],
        "desired_outcomes": ["Write every day"],
    }

    PROFILE_WITH_ALTERNATIVE = {
        "brand_description": "A journaling app for people switching from Day One.",
        "differentiation": "Cheaper than the competitor and private by design.",
        "viewer_objections": [
            {"objection": "Why switch?", "what_they_do_now": "I use Day One today",
             "honest_answer": "Import takes a minute."},
        ],
        "desired_outcomes": ["Write every day"],
    }

    def test_compare_goal_drops_to_back_without_profile_alternative(self):
        ordered = tl.goal_suggestions_for_profile(
            "competitor_alternative", self.PROFILE_WITHOUT_ALTERNATIVE, 0)
        # Both comparison and doubt demote (no alternative, no objections),
        # keeping their curated relative order at the back.
        assert ordered[-2:] == ["compare_alternative", "overcome_viewer_doubt"]
        assert sorted(ordered) == sorted(
            tl.ANGLE_GOAL_RECOMMENDATIONS["competitor_alternative"])

    def test_compare_goal_leads_when_profile_names_an_alternative(self):
        ordered = tl.goal_suggestions_for_profile(
            "competitor_alternative", self.PROFILE_WITH_ALTERNATIVE, 0)
        assert ordered[0] == "compare_alternative"

    def test_doubt_goal_drops_to_last_without_objections(self):
        ordered = tl.goal_suggestions_for_profile(
            "objection_handling", self.PROFILE_WITHOUT_ALTERNATIVE, 0)
        assert ordered[-1] == "overcome_viewer_doubt"
        assert sorted(ordered) == sorted(
            tl.ANGLE_GOAL_RECOMMENDATIONS["objection_handling"])

    def test_tailored_order_still_shuffles_by_variant(self):
        first = tl.goal_suggestions_for_profile(
            "competitor_alternative", self.PROFILE_WITHOUT_ALTERNATIVE, 0)
        second = tl.goal_suggestions_for_profile(
            "competitor_alternative", self.PROFILE_WITHOUT_ALTERNATIVE, 1)
        assert sorted(second) == sorted(first)
        assert second != first


class TestDirectionOptions:
    """Review-step dropdowns follow the app's profile: a meditation app is
offered calm, modest options while a fitness app is offered energetic ones.
No option may describe the presenter's face or body — the photograph is
the only authority on appearance."""

    MEDITATION = {
        "brand_description": "A meditation app with guided breathing sessions.",
        "app_category": "health",
        "niche": "mindfulness",
    }
    FITNESS = {
        "brand_description": "A workout tracker with gym plans.",
        "app_category": "fitness",
        "niche": "strength training",
    }

    def test_meditation_profile_reads_as_wellness(self):
        assert tl.direction_group_for_profile(self.MEDITATION) == "wellness"

    def test_fitness_profile_reads_as_fitness(self):
        assert tl.direction_group_for_profile(self.FITNESS) == "fitness"

    def test_unknown_profile_falls_back_to_default(self):
        assert tl.direction_group_for_profile({}) == "default"
        assert tl.direction_group_for_profile(None) == "default"

    def test_meditation_and_fitness_wardrobes_differ(self):
        calm = tl.direction_options_for_profile(self.MEDITATION)["wardrobe"]
        energetic = tl.direction_options_for_profile(self.FITNESS)["wardrobe"]
        assert calm != energetic
        assert any("linen" in w or "knit" in w or "sweater" in w for w in calm)

    def test_every_group_has_five_fields_of_four_unique_options(self):
        for group in tl.DIRECTION_OPTIONS:
            options = tl.DIRECTION_OPTIONS[group]
            assert set(options) == {"location", "lighting", "wardrobe", "voice", "tone"}, group
            for field, values in options.items():
                assert len(values) == 4, f"{group}.{field}"
                assert len(set(values)) == 4, f"{group}.{field} repeats an option"
                assert all(v.strip() for v in values), f"{group}.{field} has a blank option"

    def test_every_curated_location_classifies_indoor_or_outdoor(self):
        # ADR 0219: the shared indoor/outdoor classification covers the
        # whole curated location list — a location the classifier cannot
        # place is a gap the fixed-camera rule would fall through.
        for group, options in tl.DIRECTION_OPTIONS.items():
            for value in options["location"]:
                assert tl.location_setting(value) in ("indoor", "outdoor"), \
                    f"{group}.location is unclassified: {value!r}"

    def test_location_setting_reads_the_curated_examples(self):
        # The outdoor entries are the ones Kasra's indoor rule names:
        # benches, balconies, rooftops and park spots are not interiors.
        assert tl.location_setting("Quiet garden bench") == "outdoor"
        assert tl.location_setting("Park bench beside a running path") == "outdoor"
        assert tl.location_setting("Airy rooftop corner") == "outdoor"
        assert tl.location_setting("Neutral balcony") == "outdoor"
        assert tl.location_setting("Park table with a notebook") == "outdoor"
        assert tl.location_setting("Calm living room with a plant beside the chair") == "indoor"
        assert tl.location_setting("Tidy home office desk with a laptop") == "indoor"
        assert tl.location_setting("Market aisle") == "indoor"
        assert tl.location_setting("Clean cafe corner table") == "indoor"
        assert tl.location_setting("Tidy desk with a notebook") == "indoor"

    def test_location_setting_reads_free_text_and_transit(self):
        # Refreshed options and founder text are free prose, and transit
        # counts as not-indoors: a fixed camera never stands in a plane.
        assert tl.location_setting("her bedroom by the window") == "indoor"
        assert tl.location_setting("an airplane seat") == "outdoor"
        assert tl.location_setting("a cafe terrace") == "outdoor"
        assert tl.location_setting("") is None
        assert tl.location_setting(None) is None
        assert tl.location_setting("somewhere unspecified") is None

    def test_wardrobe_setting_names_home_only_clothing(self):
        # Kasra's order (Nov 29 2026): wardrobe reads the location, and
        # sleepwear / at-home-only clothing is the class that must never
        # be offered for an outdoor place. The classifier names that
        # class only — everything else is None (wearable anywhere the
        # classifier can tell), never a guess the other way.
        assert tl.wardrobe_setting("Flannel pajama set") == "home"
        assert tl.wardrobe_setting("Striped pyjamas") == "home"
        assert tl.wardrobe_setting("Long nightgown") == "home"
        assert tl.wardrobe_setting("Bathrobe and slippers") == "home"
        assert tl.wardrobe_setting("Soft loungewear set") == "home"
        assert tl.wardrobe_setting("Plain navy t-shirt") is None
        assert tl.wardrobe_setting("Grey workout tee with shorts") is None
        assert tl.wardrobe_setting("Navy button-down shirt") is None
        assert tl.wardrobe_setting("") is None
        assert tl.wardrobe_setting(None) is None

    def test_no_curated_wardrobe_is_home_only(self):
        # The static lists are pre-vetted: no group's wardrobe may read
        # as home-only, or the pairing below would bite the curated set.
        for group, options in tl.DIRECTION_OPTIONS.items():
            for value in options["wardrobe"]:
                assert tl.wardrobe_setting(value) is None, \
                    f"{group}.wardrobe reads home-only: {value!r}"

    def test_pairing_drops_home_wardrobe_when_every_location_is_outdoor(self):
        options = {
            "location": ["Garden bench", "Rooftop corner"],
            "wardrobe": ["Flannel pajama set", "Plain navy t-shirt"],
        }
        paired = tl.pair_wardrobe_with_locations(options)
        assert paired["wardrobe"] == ["Plain navy t-shirt"]
        assert paired["location"] == ["Garden bench", "Rooftop corner"]

    def test_pairing_keeps_home_wardrobe_when_a_location_is_indoor(self):
        # The founder may pick the indoor place, so its clothing stands.
        options = {
            "location": ["Garden bench", "Living room"],
            "wardrobe": ["Flannel pajama set", "Plain navy t-shirt"],
        }
        paired = tl.pair_wardrobe_with_locations(options)
        assert paired["wardrobe"] == ["Flannel pajama set", "Plain navy t-shirt"]

    def test_pairing_keeps_home_wardrobe_when_a_location_is_unclassified(self):
        # Unclassified is unknown, never guessed at: the pairing fires
        # only when every offered location classifies outdoor.
        options = {
            "location": ["Garden bench", "Somewhere unspecified"],
            "wardrobe": ["Flannel pajama set", "Plain navy t-shirt"],
        }
        paired = tl.pair_wardrobe_with_locations(options)
        assert paired["wardrobe"] == ["Flannel pajama set", "Plain navy t-shirt"]

    def test_pairing_never_empties_the_wardrobe_list(self):
        # The static lists are curated; an empty dropdown is worse than
        # an unpaired one, so a filter that would take every option
        # leaves the list whole.
        options = {
            "location": ["Garden bench", "Park bench"],
            "wardrobe": ["Flannel pajama set", "Striped pyjamas"],
        }
        paired = tl.pair_wardrobe_with_locations(options)
        assert paired["wardrobe"] == ["Flannel pajama set", "Striped pyjamas"]

    def test_no_option_describes_face_or_body(self):
        import re
        banned = [
            "slim", "skinny", "muscular", "beard", "moustache", "mustache",
            "blonde", "brunette", "ginger", "redhead", "bald",
            "blue eyes", "green eyes", "brown eyes", "hazel eyes",
            "beautiful", "handsome", "pretty", "sexy", "attractive",
            "gorgeous", "young", "elderly", "tall", "glasses",
            "makeup", "lipstick", "tattoo", "piercing", "curvy",
            "jawline", "chiseled",
        ]
        patterns = [re.compile(r"\b" + re.escape(w) + r"\b") for w in banned]
        for group, fields in tl.DIRECTION_OPTIONS.items():
            for field, values in fields.items():
                for value in values:
                    lowered = value.lower()
                    for pattern in patterns:
                        assert not pattern.search(lowered), \
                            f"{group}.{field} describes appearance: {value!r}"


class TestClampDuration:
    """
    Duration clamping is the guard against silently requesting more than a
    model can produce, which yields a broken file rather than a clear error.

    A video is now ONE render, so this is the whole story: exceeding a single
    pass is not a longer video, it is a failed one. That is why
    SUPPORTED_DURATIONS stops at 15 and why `model_max` defaults to asking the
    provider rather than assuming the old 30s ceiling.
    """

    def test_supported_durations_are_single_pass_lengths(self):
        assert tl.SUPPORTED_DURATIONS == [8, 10, 12, 15]
        assert tl.DEFAULT_DURATION == 15

    def test_exact_supported_value_passes_through(self):
        assert tl.clamp_duration(12, model_max=30) == 12
        assert tl.clamp_duration(15, model_max=30) == 15
        assert tl.clamp_duration(8, model_max=30) == 8

    def test_clamps_down_to_model_ceiling(self):
        assert tl.clamp_duration(15, model_max=15) == 15
        assert tl.clamp_duration(15, model_max=10) == 10
        # 20s was the shape of every test in this file before one render; the
        # ceiling is now a single pass, so it lands on the longest one.
        assert tl.clamp_duration(20, model_max=30) == 15

    def test_rounds_unsupported_values_down(self):
        assert tl.clamp_duration(14, model_max=30) == 12
        assert tl.clamp_duration(11, model_max=30) == 10

    def test_rounds_up_to_smallest_supported_when_below_all(self):
        # Nothing supported sits under 7 any more — the shortest piece is 8s —
        # so a shorter request is raised to the smallest length that exists
        # rather than returned as something unrenderable.
        assert tl.clamp_duration(7, model_max=30) == 8
        assert tl.clamp_duration(3, model_max=30) == 8

    def test_garbage_input_falls_back_to_default(self):
        assert tl.clamp_duration("banana", model_max=30) == tl.DEFAULT_DURATION
        assert tl.clamp_duration(None, model_max=30) == tl.DEFAULT_DURATION

    def test_never_exceeds_model_max(self):
        for model_max in (5, 10, 15, 20, 30):
            for want in (1, 5, 8, 10, 15, 20, 30, 99):
                assert tl.clamp_duration(want, model_max=model_max) <= model_max

    def test_no_model_max_asks_the_provider_for_the_ceiling(self):
        """
        `model_max=0` means "ask the model", not "assume 30s". A caller that has
        not loaded provider capability would otherwise clamp to a 30s ceiling
        this product can no longer reach — and a video over one pass is a
        broken file, not a longer one.

        Pinned against video_providers directly so the test states what the
        fallback is actually consulting.
        """
        import video_providers
        ceiling = int(video_providers.capability()["max_duration"])
        assert ceiling <= max(tl.SUPPORTED_DURATIONS)
        assert tl.clamp_duration(99) == min(ceiling, max(tl.SUPPORTED_DURATIONS))


class TestRecommendationScorer:
    """
    The scorer is deliberately transparent and deterministic so a
    recommendation can be re-derived and audited by the founder.
    """

    def _template(self, **overrides):
        base = {
            "name": "T", "category": "demo", "objective": "demonstrate_feature",
            "app_categories": ["productivity"], "audiences": ["cold_audience"],
            "required_assets": ["character_reference"], "content_slots": {"app_feature": "the timer"},
            "middle_structure": "Then stop at the reach.", "review_status": "approved",
        }
        base.update(overrides)
        return base

    def _profile(self, **overrides):
        base = {"app_category": "Productivity", "target_audience": "Busy professionals"}
        base.update(overrides)
        return base

    def test_objective_match_scores_highest(self):
        angle = {"kind": "feature_demonstration", "target_audience": "Busy professionals",
                 "app_feature": "timer", "claims_to_respect": []}
        result = _score_template_for_angle(
            self._template(), self._profile(), angle, "demonstrate_feature"
        )
        # The floor is the rebalanced scale's arithmetic (ADR 0195):
        # objective 2.5 + category 1.5 + affinity 1.5 + feature 1.0 = 6.5
        # for this fixture, where the pre-rebalance weights summed past 9.
        assert result["score"] >= 6.0
        assert any("demonstrate feature" in r for r in result["reasons"])

    def test_a_reason_never_splices_a_capitalized_outcome_after_a_dash(self):
        """
        The outcome sentences are capitalized for the picker, so the reason
        cannot paste one mid-sentence after an em dash -- that rendered
        "Built for 'create curiosity' — Leaves them wanting the answer." The
        separator is a full stop, and this pins the joined shape so a future
        edit back to the dash fails here rather than in the UI.
        """
        angle = {"kind": "feature_demonstration", "target_audience": "Busy professionals",
                 "app_feature": "timer", "claims_to_respect": []}
        result = _score_template_for_angle(
            self._template(), self._profile(), angle, "demonstrate_feature"
        )
        built = next(r for r in result["reasons"] if r.startswith("Built for"))
        assert built == (
            "Built for 'demonstrate feature'. "
            "Keeps them watching long enough to see it work."
        )
        assert " — K" not in built and "— L" not in built

    def test_a_mismatched_objective_reason_joins_cleanly_too(self):
        angle = {"kind": "feature_demonstration", "target_audience": "x",
                 "app_feature": "timer", "claims_to_respect": []}
        result = _score_template_for_angle(
            self._template(), self._profile(), angle, "build_awareness"
        )
        made = next(r for r in result["reasons"] if r.startswith("Made for"))
        assert made.endswith("Close to your 'build awareness' goal.")
        assert " — P" not in made

    def test_objective_mismatch_scores_lower(self):
        angle = {"kind": "feature_demonstration", "target_audience": "x",
                 "app_feature": "timer", "claims_to_respect": []}
        match = _score_template_for_angle(
            self._template(), self._profile(), angle, "demonstrate_feature"
        )
        mismatch = _score_template_for_angle(
            self._template(), self._profile(), angle, "build_awareness"
        )
        assert match["score"] > mismatch["score"]

    def test_category_mismatch_is_flagged_as_limitation(self):
        angle = {"kind": "problem_solution", "target_audience": "", "app_feature": "",
                 "claims_to_respect": []}
        result = _score_template_for_angle(
            self._template(app_categories=["fitness"]),
            self._profile(app_category="Productivity"),
            angle, "",
        )
        assert any("fitness" in lim for lim in result["limitations"])

    def test_required_assets_always_surface_as_limitation(self):
        angle = {"kind": "problem_solution", "target_audience": "", "app_feature": "",
                 "claims_to_respect": []}
        result = _score_template_for_angle(
            self._template(required_assets=["character_reference"]),
            self._profile(), angle, "",
        )
        assert any("character reference" in lim for lim in result["limitations"])

    def test_brand_tailored_template_outranks_identical_generic(self):
        angle = {"kind": "problem_solution", "target_audience": "", "app_feature": "",
                 "claims_to_respect": []}
        profile = self._profile(id="p1", brand_name="Taskly")
        generic = _score_template_for_angle(self._template(), profile, angle, "")
        tailored = _score_template_for_angle(
            self._template(brand_profile_id="p1"), profile, angle, "")
        assert tailored["score"] > generic["score"]
        # The bonus is silent: the tailored set is labelled on the step, so
        # no per-card bullet repeats it — while the ranking still prefers it.
        assert tailored["reasons"]
        assert not any("Tailored for" in r for r in tailored["reasons"])

    def test_other_brands_template_gets_no_bonus(self):
        angle = {"kind": "problem_solution", "target_audience": "", "app_feature": "",
                 "claims_to_respect": []}
        profile = self._profile(id="p1", brand_name="Taskly")
        foreign = _score_template_for_angle(
            self._template(brand_profile_id="p2"), profile, angle, "")
        plain = _score_template_for_angle(self._template(), profile, angle, "")
        assert foreign["score"] == plain["score"]
        assert not any("Tailored for" in r for r in foreign["reasons"])

    def test_angle_claims_are_not_repeated_as_template_limits(self):
        """
        The claims bound the ANGLE, and the angle's own panel already reads them
        as a "Bounded by" row above the template list. Carried into the
        template's limitations they duplicated that row on every card, in the
        model's imperative voice, and hoisted into the section's shared limits
        as a paragraph of instructions the founder cannot act on.
        """
        angle = {
            "kind": "problem_solution", "target_audience": "", "app_feature": "",
            "claims_to_respect": ["Do not claim iOS support", "Trial terms unverified"],
        }
        result = _score_template_for_angle(self._template(), self._profile(), angle, "")
        joined = " ".join(result["limitations"])
        assert "iOS" not in joined
        assert "Trial terms" not in joined
        assert not any(lim.startswith("Bounded by") for lim in result["limitations"])

    def test_unpublished_draft_is_flagged(self):
        angle = {"kind": "problem_solution", "target_audience": "", "app_feature": "",
                 "claims_to_respect": []}
        result = _score_template_for_angle(
            self._template(review_status="draft"), self._profile(), angle, ""
        )
        assert any("draft" in lim.lower() for lim in result["limitations"])

    def test_scoring_without_an_angle_still_works(self):
        result = _score_template_for_angle(self._template(), self._profile(), None, "build_awareness")
        assert result["score"] > 0
        assert isinstance(result["reasons"], list)

    def test_perfect_match_clamps_at_ten(self):
        """
        The founder-facing scale is 0–10: a template matching every signal
        sums to 13.5 raw, and the template step shows "Fit X/10", so the
        scorer clamps rather than leaking the raw sum (which once rendered
        as Fit 11). The clamp keeps every reason — only the number is
        bounded, never the evidence.
        """
        angle = {"kind": "feature_demonstration", "target_audience": "Busy students",
                 "app_feature": "timer", "claims_to_respect": []}
        template = self._template(
            brand_profile_id="p1",
            objective="demonstrate_feature",
            app_categories=["Productivity"],
            audiences=["targeted_audience", "evaluating_viewers"],
            name="Beat procrastination on camera",
            middle_structure="Win back your time in one take.",
        )
        profile = self._profile(id="p1", brand_name="Taskly",
                                target_audience="Busy students",
                                problems_solved=["I keep procrastinating and losing track of time"])
        result = _score_template_for_angle(template, profile, angle, "demonstrate_feature")
        assert result["score"] == 10.0
        # Six bullets, not seven: the tailored +2.0 is a silent bonus with no
        # per-card reason, so only the six evidenced signals narrate themselves.
        assert len(result["reasons"]) == 6

    def test_heavy_rejections_floor_at_zero(self):
        """
        The same 0–10 scale from below: feedback can push the raw sum
        negative, and a negative fit would read as a bug, so it floors at 0.
        """
        template = self._template(name="Unrelated", category="story",
                                  app_categories=[], audiences=[],
                                  content_slots={}, middle_structure="",
                                  required_assets=[])
        profile = self._profile(app_category="", target_audience="")
        events = [
            {"template_id": "t1", "event": "template_rejected",
             "reason": "hook_too_weak", "signal": ""}
            for _ in range(4)
        ]
        result = _score_template_for_angle(
            dict(template, id="t1"), profile,
            {"kind": "", "target_audience": "", "app_feature": "", "claims_to_respect": []},
            "", events,
        )
        assert result["score"] == 0.0

    def test_always_returns_why_and_limitations_lists(self):
        for kind in tl.CONTENT_ANGLE_KINDS:
            angle = {"kind": kind, "target_audience": "a", "app_feature": "f",
                     "claims_to_respect": []}
            result = _score_template_for_angle(self._template(), self._profile(), angle, "")
            assert isinstance(result["reasons"], list)
            assert isinstance(result["limitations"], list)
            assert isinstance(result["score"], float)


class TestAbstractStructureGuarantee:
    """
    The library replaced exact-match recreation. These tests fail if a
    template ever starts depending on a specific creator's recording.
    """

    def test_templates_reference_no_creator_identity(self):
        for tpl in tl.CURATED_TEMPLATES:
            blob = " ".join(str(v) for v in tpl.values()).lower()
            assert "@" not in blob, tpl["name"]

    def test_no_template_requires_gesture_replication(self):
        for tpl in tl.CURATED_TEMPLATES:
            blob = " ".join(str(v) for v in tpl.values()).lower()
            for banned in ("frame by frame", "frame-by-frame", "exact copy", "replicate the"):
                assert banned not in blob, f"{tpl['name']} uses {banned!r}"


class TestBrandTemplateNormalization:
    """Invalid model-drafted structures are dropped, never repaired into guesses."""

    def test_drops_nameless_and_structureless_items(self):
        import ai_service
        assert ai_service.normalize_brand_template({}) is None
        assert ai_service.normalize_brand_template({"name": "No opening"}) is None
        assert ai_service.normalize_brand_template({"opening_structure": "No name"}) is None
        assert ai_service.normalize_brand_template("nonsense") is None

    def test_coerces_vocabularies_and_bounds(self):
        import ai_service
        good = ai_service.normalize_brand_template({
            "name": "T", "category": "nonsense-kind", "objective": "nonsense-objective",
            "opening_structure": "Open.", "hook_seconds": 99, "default_duration": 99,
            "content_slots": {"a": "b", "": "junk", "c": ""},
        })
        assert good["category"] == "other"
        # hook_seconds is directorial, not a render length, and a 99s opening is
        # not a hook: it clamps to the 4s window rather than being trusted.
        assert good["hook_seconds"] == tl.MAX_HOOK_SECONDS
        # default_duration IS a render length, and one video is one render, so
        # 99s clamps to the longest single pass the library supports.
        assert good["default_duration"] == max(tl.SUPPORTED_DURATIONS)
        assert good["content_slots"] == {"a": "b"}

    def test_a_cta_content_slot_is_dropped(self):
        """
        The CTA is added by the founder in their own editor. A template that
        asks for one is describing footage this product does not make, so the
        slots are popped rather than relabelled — a model asked for a slot it can
        only fill with a call to action will invent one.
        """
        import ai_service
        good = ai_service.normalize_brand_template({
            "name": "T", "opening_structure": "Open.",
            "content_slots": {"app_feature": "the timer", "cta": "Try it free",
                              "call_to_action": "Get it", "next_action": "Download"},
        })
        assert good["content_slots"] == {"app_feature": "the timer"}

    def test_a_retired_continuation_field_still_migrates(self):
        """
        `normalize_brand_template` accepts the old `continuation_structure` as a
        fallback for `middle_structure`. A template drafted by a model reading a
        cached older prompt lands with the old key, and dropping it outright
        would leave a curated row whose middle says nothing at all.
        """
        import ai_service
        good = ai_service.normalize_brand_template({
            "name": "T", "opening_structure": "Open.",
            "continuation_structure": "Name the friction, then stop at the reach.",
        })
        assert good["middle_structure"] == "Name the friction, then stop at the reach."

    def test_an_outcome_line_survives_normalization(self):
        """
        Tailored templates carry the same picker headline as curated ones. A
        missing outcome degrades to no headline rather than invented copy, so
        it is optional — but a supplied one must survive, capped.
        """
        import ai_service
        good = ai_service.normalize_brand_template({
            "name": "T", "opening_structure": "Open.",
            "outcome": "Stays to work out what it meant.",
        })
        assert good["outcome"] == "Stays to work out what it meant."
        missing = ai_service.normalize_brand_template({
            "name": "T", "opening_structure": "Open.",
        })
        assert missing["outcome"] == ""
        long = ai_service.normalize_brand_template({
            "name": "T", "opening_structure": "Open.",
            "outcome": "x" * 500,
        })
        assert len(long["outcome"]) == 300


class TestBrandTemplatePrompt:
    """
    The generator's directives, captured by stubbing _chat_json — no network.
    The prompt must demand brand-specific, presenter-led structures, because
    that is the entire justification for generating templates per profile.
    """

    def _capture(self, monkeypatch, reply):
        import ai_service
        captured = {}

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            captured["system"] = system_message
            captured["prompt"] = prompt
            return reply

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        return captured

    def _reply(self, n):
        return [
            {
                "name": f"Brand Hook {i}",
                "category": "pain-point-question",
                "objective": "address_user_problem",
                "opening_structure": f"Open on pain {i}.",
                "hook_seconds": 3,
                "middle_structure": "Name the cost, then stop at the reach.",
                # Retired keys, left in deliberately: a model reading a cached
                # older prompt still emits them, and normalization must fold
                # them into the middle and refuse the CTA pattern rather than
                # storing a close this product does not generate.
                "continuation_structure": "Then the fix.",
                "cta_pattern": "Try it.",
                "visual_style": "Talking head.",
                "camera_pacing": "Steady.",
                "content_slots": {"app_feature": "Task timer", "cta": "Try it free"},
                "default_duration": 10,
            }
            for i in range(n)
        ]

    def test_the_default_set_is_three(self, monkeypatch):
        """
        Every generation targets three structures, not six. Three is the
        picker's own size, and the number is a product decision rather than a
        per-call choice: no caller passes a count, so the default is the
        product.
        """
        import asyncio
        import ai_service
        assert ai_service.BRAND_TEMPLATE_COUNT == 3
        captured = self._capture(monkeypatch, self._reply(10))
        result = asyncio.run(ai_service.generate_brand_templates(
            {"brand_name": "Taskly", "core_features": ["timer"]}, [],
            objective="demonstrate_feature"))
        assert len(result) == 3
        assert "Design exactly 3 DISTINCT" in captured["prompt"]

    def test_the_prompt_bounds_the_middle_opening_sentence(self, monkeypatch):
        """
        Kasra's order (Dec 2 2026): the card's "Develops as" line is the
        middle's first sentence, and it must be short — so the generation
        instruction itself asks for one short opening sentence (at most
        90 characters) before the rest of the development. The card seat
        holds the same bound deterministically for anything stored
        (angle_scene._bound_development); this pins the source half.
        """
        import asyncio
        import ai_service
        captured = self._capture(monkeypatch, self._reply(10))
        asyncio.run(ai_service.generate_brand_templates(
            {"brand_name": "Taskly", "core_features": ["timer"]}, [],
            objective="demonstrate_feature"))
        assert "ONE short sentence of at most 90 characters" in captured["prompt"]

    def _draft(self, offset, n):
        return [
            {"name": f"Hook {offset + i}", "category": "pain-point-question",
             "objective": "address_user_problem",
             "opening_structure": f"Open on pain {offset + i}.",
             "middle_structure": "Name the cost, then stop at the reach."}
            for i in range(n)
        ]

    def _sequence(self, monkeypatch, replies):
        import ai_service
        prompts = []

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            prompts.append(prompt)
            return replies[len(prompts) - 1]

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        return prompts

    def test_a_short_reply_is_topped_up_to_three(self, monkeypatch):
        """
        A model that returns one of three must not leave the picker on one.
        The second call asks for the shortfall and names the titles already
        taken, so the top-up cannot spend another call restating the same one.
        """
        import asyncio
        import ai_service
        prompts = self._sequence(monkeypatch, [self._draft(0, 1), self._draft(100, 3)])
        result = asyncio.run(ai_service.generate_brand_templates(
            {"brand_name": "Taskly", "core_features": ["timer"]}, [],
            objective="demonstrate_feature"))
        assert len(result) == 3
        assert len(prompts) == 2
        assert "Design exactly 2 DISTINCT" in prompts[1]
        assert "taken: hook 0" in prompts[1]

    def test_a_persistently_short_reply_returns_what_exists(self, monkeypatch):
        """
        One top-up, then stop. A model that keeps under-delivering would
        otherwise be asked again and again for a set it will not produce, and
        the founder would pay for every ask.
        """
        import asyncio
        import ai_service
        prompts = self._sequence(monkeypatch, [self._draft(0, 1), self._draft(100, 1)])
        result = asyncio.run(ai_service.generate_brand_templates(
            {"brand_name": "Taskly", "core_features": ["timer"]}, [],
            objective="demonstrate_feature"))
        assert len(result) == 2
        assert len(prompts) == 2, "the top-up must not loop"

    def test_generates_the_requested_count(self, monkeypatch):
        import asyncio
        import ai_service
        self._capture(monkeypatch, self._reply(10))
        result = asyncio.run(ai_service.generate_brand_templates(
            {"brand_name": "Taskly", "core_features": ["timer"], "target_audience": "Busy"},
            [{"kind": "problem_solution", "label": "L", "target_audience": "Busy",
              "user_problem": "P", "app_feature": "timer"}],
            count=3,
        ))
        assert len(result) == 3
        assert all(t["category"] == "pain-point-question" for t in result)
        assert all("cta_pattern" not in t for t in result)
        assert all(t["content_slots"].get("cta") is None for t in result)

    def test_prompt_demands_brand_specific_presenter_led_structures(self, monkeypatch):
        import asyncio
        import ai_service
        captured = self._capture(monkeypatch, self._reply(1))
        asyncio.run(ai_service.generate_brand_templates(
            {"brand_name": "Taskly", "core_features": ["timer"]}, [], count=1))
        prompt = captured["prompt"]
        assert "Pre-fill every content slot" in prompt
        assert "screenshots" in prompt
        assert "double-quote" in prompt
        assert "required_assets" not in prompt
        # The picker headline: tailored templates carry the same outcome line
        # as curated ones, or the regenerated set renders mechanics again.
        assert '"outcome"' in prompt

    def test_prompt_targets_the_selected_objective(self, monkeypatch):
        import asyncio
        import ai_service
        captured = self._capture(monkeypatch, self._reply(10))
        result = asyncio.run(ai_service.generate_brand_templates(
            {"brand_name": "Taskly", "core_features": ["timer"]}, [],
            count=10, objective="demonstrate_feature"))
        assert len(result) == 10
        assert "demonstrate_feature" in captured["prompt"]
        assert "must serve that objective" in captured["prompt"]

    GROUNDING_ANGLE = {
        "id": "a1",
        "kind": "problem_solution",
        "target_audience": "Anyone who cannot name what they feel",
        "user_problem": (
            "On the back step at night you type a guess like happy and delete it "
            "because nothing fits"
        ),
        "hook_promise": (
            "The person on the back step types the word tired, deletes it, and "
            "says out loud that it is not it either"
        ),
        "claims_to_respect": ["Reflections are suggestions, not a verdict"],
    }

    def _grounded(self, name):
        """One structure that IS about this angle's problem and promise."""
        return {
            "name": name,
            "category": "pain-point-question",
            "objective": "address_user_problem",
            "opening_structure": (
                "The person on the back step at night types the word tired, deletes it, "
                "and says out loud that it is not it either."
            ),
            "hook_seconds": 3,
            "middle_structure": "The middle names the gap between the feeling and its word.",
        }

    def test_prompt_states_the_video_source_of_truth(self, monkeypatch):
        """
        Every tailored structure is built from the selected angle — the Problem,
        the First 3 Seconds Promise, the Audience and the Bounded By claims are
        restated at the top of the prompt, so a set generated for the app's
        general topic instead of the founder's moment is a prompt failure rather
        than a mystery (ADR 0089).
        """
        import asyncio
        import ai_service
        captured = self._capture(monkeypatch, [self._grounded("Say the word out loud")])
        asyncio.run(ai_service.generate_brand_templates(
            {"brand_name": "Vocolens", "core_features": ["Reflections"]},
            [self.GROUNDING_ANGLE], count=1, objective="address_user_problem",
            angle=self.GROUNDING_ANGLE))
        prompt = captured["prompt"]
        assert "PROBLEM: On the back step at night" in prompt
        assert "FIRST 3 SECONDS PROMISE: The person on the back step" in prompt
        assert "AUDIENCE: Anyone who cannot name what they feel" in prompt
        assert "BOUNDED BY" in prompt
        assert "Reflections are suggestions, not a verdict" in prompt
        # One opening, and one neutral way to name the person on screen.
        assert "never a second, different opening" in prompt
        assert "(no woman, man, girl" in prompt


    def test_prompt_seeds_the_schema_example_at_the_full_length(self, monkeypatch):
        """
        The failure this closes: the schema example read "default_duration": 10,
        and the model copied the example, so every custom template landed at
        10s. With a 3s hook that is a 7s middle — a 105-character spoken budget
        — and plans written for the piece kept overflowing the render gate.
        The example is the strongest anchor in a JSON-schema prompt, so it has
        to show the ceiling, and the rule has to say why shorter is worse.
        """
        import asyncio
        import ai_service
        captured = self._capture(monkeypatch, self._reply(1))
        asyncio.run(ai_service.generate_brand_templates(
            {"brand_name": "Taskly", "core_features": ["timer"]}, [], count=1))
        prompt = captured["prompt"]
        assert '"default_duration": 15,' in prompt
        assert "Always set default_duration to 15 seconds" in prompt
        assert "silently cuts the payoff sentence" in prompt

    def test_a_draft_about_another_problem_is_replaced_not_shipped(self, monkeypatch):
        """
        The failure this closes: the picker filled with structures about the
        app's topic area (journaling as homework, the blank page) while the
        founder's problem was failing to name a feeling. Such a draft is dropped
        and the one briefed top-up call asks for the shortfall (ADR 0089).
        """
        import asyncio
        import ai_service
        off_topic = [{
            "name": "Journaling is not homework",
            "category": "pain-point-question",
            "objective": "address_user_problem",
            "opening_structure": "The person hears journaling described as schoolwork.",
            "hook_seconds": 3,
            "middle_structure": "The middle stops at the moment the viewer would reach for the app.",
        }]
        prompts = self._sequence(
            monkeypatch, [off_topic, [self._grounded("Say the word out loud")]])
        result = asyncio.run(ai_service.generate_brand_templates(
            {"brand_name": "Vocolens", "core_features": ["Reflections"]},
            [self.GROUNDING_ANGLE], count=1, objective="address_user_problem",
            angle=self.GROUNDING_ANGLE))
        assert [t["name"] for t in result] == ["Say the word out loud"]
        assert len(prompts) == 2, "a dropped draft must be replaced, not skipped"
        assert "Design exactly 1 DISTINCT" in prompts[1]

    def test_an_off_topic_set_comes_back_short_rather_than_padded(self, monkeypatch):
        import asyncio
        import ai_service
        off_topic = [{
            "name": "The blank page stall",
            "category": "pain-point-question",
            "objective": "address_user_problem",
            "opening_structure": "The person recognizes the stall of an empty journal page.",
            "hook_seconds": 3,
            "middle_structure": "The middle stops at the moment the viewer would reach for the app.",
        }]
        self._sequence(monkeypatch, [off_topic, off_topic])
        with pytest.raises(RuntimeError) as err:
            asyncio.run(ai_service.generate_brand_templates(
                {"brand_name": "Vocolens", "core_features": ["Reflections"]},
                [self.GROUNDING_ANGLE], count=1, objective="address_user_problem",
                angle=self.GROUNDING_ANGLE))
        assert "no usable templates" in str(err.value)

    def test_a_draft_that_names_the_person_is_rewritten(self, monkeypatch):
        """
        The founder uploads the photo of whoever is on camera, so a draft that
        says "a woman" or "the founder" is rewritten to "the person" on the way
        in — every video-facing field, name included (ADR 0089).
        """
        import asyncio
        import json
        import ai_service
        draft = self._grounded("Say the word out loud")
        draft["opening_structure"] = (
            "A woman on the back step at night types the word tired and deletes it."
        )
        draft["middle_structure"] = "Then the founder says it out loud instead."
        self._capture(monkeypatch, [draft])
        result = asyncio.run(ai_service.generate_brand_templates(
            {"brand_name": "Vocolens", "core_features": ["Reflections"]},
            [self.GROUNDING_ANGLE], count=1, objective="address_user_problem",
            angle=self.GROUNDING_ANGLE))
        stored = json.dumps(result)
        assert "woman" not in stored
        assert "founder" not in stored
        assert "The person on the back step" in result[0]["opening_structure"]




class TestBrandTemplateNameCase:
    def test_a_template_name_is_sentence_cased_at_normalization(self):
        # Kasra's live walk (Dec 6 2026): the picked template's
        # name stood in the progress rail and the angle-step
        # header as "See Emotion Intensity In The Moment." —
        # Title Case — while angle titles are sentence case. The
        # name gets the angle label's own treatment at the same
        # kind of seat: parsed angle labels are sentence-cased in
        # normalize_content_angles, so a drafted template name is
        # sentence-cased in normalize_brand_template. The trailing
        # full stop is the render layer's to strip, exactly as it
        # already does for angle titles.
        import ai_service
        good = ai_service.normalize_brand_template({
            "name": "See Emotion Intensity In The Moment.",
            "opening_structure": "Open.",
        })
        assert good["name"] == "See emotion intensity in the moment."
