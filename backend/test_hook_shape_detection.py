"""The marked Shape must be the hook's true shape (Kasra's live
catch, Dec 5 2026).

Plan generation took the Shape pick raw off the row, and an
unset pick steered nothing — so a statement hook could be
generated with no pick ever made. The read path then healed the
unset value to the first standing pick, Question, and the page
marked Question over a plainly statement hook.

The heal answers to the line itself when one stands: a formed
question reads as Question, everything else as Statement. Since
Dec 16 2026 the founder picks the shape nowhere: a stored pick
from the picking era is inert and never outranks the line's own
form, and with no hook line yet the serve is the app's own
resolution of the row's standing picks — Statement for a bare
row, Question while Cost-first stands.
"""

from test_plan_create_picks import HOOK, QUESTION_HOOK, UNFORMED_QUESTION, DANGLING_QUESTION


class TestDetectHookShape:
    def test_a_formed_question_reads_as_question(self):
        import ai_service

        assert ai_service.detect_hook_shape(QUESTION_HOOK) == "question"

    def test_a_plain_statement_reads_as_statement(self):
        import ai_service

        assert ai_service.detect_hook_shape(HOOK) == "statement"

    def test_a_statement_wearing_a_question_mark_reads_as_statement(self):
        import ai_service

        assert ai_service.detect_hook_shape(UNFORMED_QUESTION) == "statement"

    def test_a_dangling_question_tail_reads_as_statement(self):
        import ai_service

        assert ai_service.detect_hook_shape(DANGLING_QUESTION) == "statement"

    def test_no_line_keeps_the_question_default(self):
        import ai_service

        assert ai_service.detect_hook_shape("") == "question"
        assert ai_service.detect_hook_shape(None) == "question"


class TestPublicProjectShapeHeal:
    def test_an_unset_shape_reads_the_lines_own_shape(self):
        import server

        out = server._public_project({"hook_shape": "", "hook_line": HOOK})
        assert out["hook_shape"] == "statement"

    def test_a_dead_stored_value_reads_the_lines_own_shape(self):
        import server

        out = server._public_project({"hook_shape": "auto", "hook_line": QUESTION_HOOK})
        assert out["hook_shape"] == "question"

    def test_a_stored_pick_never_outranks_the_lines_own_shape(self):
        # The stored pick is inert since Dec 16 2026: the serve
        # is the standing line's own form, whatever the row
        # still carries from the picking era.
        import server

        out = server._public_project({"hook_shape": "statement", "hook_line": QUESTION_HOOK})
        assert out["hook_shape"] == "question"
        out = server._public_project({"hook_shape": "command", "hook_line": HOOK})
        assert out["hook_shape"] == "statement"

    def test_no_hook_line_yet_serves_the_resolution(self):
        # No line stands, so the serve is the shape the next
        # generation would resolve off the row's standing
        # picks: Statement for a bare row, and Statement while
        # Cost-first stands too (the Dec 16 2026 hard rule
        # answered Question there until Kasra's Dec 22 2026
        # order retired it).
        import server

        out = server._public_project({"hook_shape": "", "hook_line": ""})
        assert out["hook_shape"] == "statement"
        out = server._public_project({
            "hook_shape": "command", "hook_line": "",
            "opening_tool_cost": "on"})
        assert out["hook_shape"] == "statement"
