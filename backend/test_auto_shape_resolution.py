"""The app's hook-shape resolution (Kasra's order, Dec 16 2026).

The founder picked the hook's shape (Statement / Question /
Command) until tonight; the app resolves it now, in both flows,
from the picks already standing — so an opening tool is never
paired with a shape that fights it (the incident: Cost-first
beside a stored shape failed Quick Hook twice with the
cost-first hard error). These pins hold the rule set itself:
small, ordered, deterministic, and deaf to the stored pick from
the picking era.

Dec 22 2026 restatement (Kasra's order): the Dec 16 rule set
answered Question while Cost-first stood and behind a self-ask
angle, plan question-format request or Moment — and his hooks
kept coming out as questions with no way to steer them. His
live word: "Automatically by default hook line should generate
a statement." Both Question rules are retired; the resolution
answers Statement in every case except an explicit Bold energy
pick, which still resolves Command. The pins below hold the
new outcomes, the cost-first and self-ask ones included.
"""

import ai_service


PROFILE = {
    "usage_moments": [
        "Why do I feel nothing today",
        "Winding down after work",
    ],
    "desired_outcomes": ["Clearing the day's thoughts out loud"],
}

# A profile whose standing moment asks nothing: an unpicked
# Moment heals to the first standing one, so the default and
# energy pins read against this profile.
PLAIN_PROFILE = {
    "usage_moments": ["Winding down after work"],
    "desired_outcomes": ["Clearing the day's thoughts out loud"],
}


class TestTheResolution:
    def test_cost_first_resolves_statement_over_everything(self):
        # Kasra's Dec 22 2026 rule: while Cost-first stands, the
        # shape is Statement — over a stored Command pick, over
        # Belief, over Bold energy, over a plain moment. (Dec 16
        # 2026 resolved Question here by hard rule; that rule is
        # retired, and the cost lead is taught as a statement in
        # the steering instead.)
        source = {
            "hook_shape": "command",
            "opening_tool_cost": "on",
            "opening_tool_belief": "on",
            "energy": "bold",
            "hook_moment": "Winding down after work",
        }
        assert ai_service.resolve_hook_shape(source, PROFILE) == "statement"

    def test_belief_resolves_statement(self):
        # A belief is broken by being stated; with Cost-first
        # off, Belief-break resolves Statement even over a
        # stored Question pick and a self-ask moment.
        source = {
            "hook_shape": "question",
            "opening_tool_belief": "on",
            "hook_moment": "Why do I feel nothing today",
        }
        assert ai_service.resolve_hook_shape(source, PROFILE) == "statement"

    def test_a_self_ask_moment_resolves_statement(self):
        # The self-ask resolved Question from Dec 16 2026 until
        # Kasra's Dec 22 2026 order retired that rule too: the
        # problem viewers silently ask themselves is stated
        # outright now.
        source = {"hook_moment": "Why do I feel nothing today"}
        assert ai_service.resolve_hook_shape(source, PROFILE) == "statement"

    def test_a_self_ask_problem_off_the_raw_moment_resolves_statement(self):
        # No profile in hand (the serializer's seat): the raw
        # stored moment still carries the self-ask.
        source = {"hook_moment": "Why do I feel nothing today"}
        assert ai_service.resolve_hook_shape(source) == "statement"

    def test_a_question_format_template_resolves_statement(self):
        # Full Video's inputs: a template whose own form asks.
        assert ai_service.resolve_hook_shape(
            {}, PROFILE, question_format=True) == "statement"

    def test_a_self_ask_angle_resolves_statement(self):
        angle = {"user_problem": "Why do I keep going numb in meetings?"}
        assert ai_service.resolve_hook_shape(
            {}, PROFILE, angle=angle) == "statement"

    def test_bold_energy_resolves_command(self):
        # The dare takes the delivery's top stop.
        source = {"hook_shape": "statement", "energy": "bold"}
        assert ai_service.resolve_hook_shape(
            source, PLAIN_PROFILE) == "command"

    def test_the_default_is_statement(self):
        # The standing doctrine: never default to a question.
        assert ai_service.resolve_hook_shape(
            {}, PLAIN_PROFILE) == "statement"
        assert ai_service.resolve_hook_shape(
            {"energy": "steady"}, PLAIN_PROFILE) == "statement"
        assert ai_service.resolve_hook_shape(
            {"hook_moment": "Winding down after work"},
            PLAIN_PROFILE) == "statement"

    def test_the_stored_pick_is_never_read(self):
        # Every stored value from the picking era resolves the
        # same as no stored value at all.
        for stored in ("question", "statement", "command", "auto", ""):
            assert ai_service.resolve_hook_shape(
                {"hook_shape": stored}, PLAIN_PROFILE) == "statement"


class TestTheStampRoundTrip:
    def test_the_stamp_records_the_resolution_and_the_energy(self):
        stamp = ai_service.hook_birth_stamp(
            {"opening_tool_cost": "on", "energy": "bold"}, PROFILE)
        assert stamp["hook_shape"] == "statement"
        assert stamp["energy"] == "bold"

    def test_a_birth_selection_reresolves_to_the_birth_shape(self):
        # The hook endpoint applies the stamp's picks and energy
        # to the working copy; resolving that copy must give the
        # stamped shape back, or the birth regeneration would
        # write under a different shape than the line was born
        # under.
        source = {"energy": "bold", "hook_moment": "Winding down after work"}
        stamp = ai_service.hook_birth_stamp(source, PROFILE)
        assert stamp["hook_shape"] == "command"
        reborn = {
            "hook_focus": stamp["hook_focus"],
            "hook_opening": stamp["hook_opening"],
            "hook_moment": stamp["hook_moment"],
            "energy": stamp["energy"],
        }
        for tool, on in stamp["tools"].items():
            reborn[f"opening_tool_{tool}"] = "on" if on else ""
        assert ai_service.resolve_hook_shape(reborn, PROFILE) == "command"


class TestTheWorkedExample:
    def test_the_example_passes_the_cost_first_check(self):
        # The teaching fix's worked example must pass the very
        # check it teaches: a cost marker in the first clause,
        # inside the spoken budgets, no race word.
        example = ai_service._COST_LEAD_EXAMPLE
        tools = ai_service.resolve_opening_tools({})
        tools["cost"] = True
        assert ai_service._opening_lead_issues(example, tools) == []
        assert len(example) <= 60

    def test_the_example_rides_the_cost_steering_line(self):
        lines = ai_service._opening_tool_steering_lines(
            {"cost": True, "belief": False, "charges": False,
             "frame": False},
            "feeling", "statement")
        assert ai_service._COST_LEAD_EXAMPLE in "\n".join(lines)
