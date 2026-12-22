"""
Tests for the HookSnap Opening gate (Kasra's order, Dec 8 2026):
the Opening pick must actually govern the hook lines' opening
beat, and a set must not be one skeleton three times.

Kasra's photographed set — Result "Catching a racing thought in
60 seconds before it loops all night", Shape Question, Opening
REACTION — came out as "Blank this morning, am I seeking my
thought before it loops?", "Head buzzing early, am I holding my
thought before it loops?", "Mind loud early, am I racing my
thought before it loops?": every line opens on a state or a
sensation (the FEELING opening's shape), none starts from inside
a reaction, and all three are one skeleton with the opener and
the verb swapped. The steering text stood in the prompt the
whole time; nothing judged the opening beat of a generated line
against the pick, so the miss shipped.

The claims under test:
  * Every line that leaves a HookSnap generation — the winner
    and the runner-ups — is judged against the standing Opening
    pick: action opens on the verb in motion, feeling on the
    concrete sensation, reaction from inside the reaction.
  * A runner-up that misses its pick's opening is dropped, the
    coverage gate's pattern; a winner that misses is charged by
    name and the set is rebuilt inside a bounded loop whose
    rewrites still answer to every standing hard gate and to
    coverage.
  * The set is judged as a set: one construction repeated —
    the same opening-beat shape and the same verb frame with
    only the opener words and the effort verb swapped — is
    convicted and rebuilt into differing constructions, the
    object and the race held.
  * Exhaustion never refuses: the package the earlier stages
    settled ships, exactly as the advisory stages behave — no
    new refusal, no new failure face. A judge that cannot speak
    likewise leaves the package standing.
  * A clean set under each pick pays exactly one judgment call
    and no correction, and ships byte-for-byte.
  * Create's plan path is untouched: the Opening pick exists
    nowhere else, and the plan pays no opening judgment.
"""
import asyncio
import re
import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import ai_service


def _run(coro):
    return asyncio.run(coro)


# The same Vocolens-like profile the coverage suite judges
# against: a clear coverage, so the coverage gate stands in
# these generations too and the opening gate's rewrites must
# answer to it.
PROFILE = {
    "brand_name": "Vocolens",
    "app_category": "Wellness",
    "brand_description": "A voice journal: speak your feelings out loud instead of typing them.",
    "core_features": ["Voice entries", "Emotion check-ins"],
    "primary_use_cases": ["Naming a feeling out loud at night"],
    "problems_solved": ["Feelings stay blank and unnamed"],
    "desired_outcomes": [
        "Naming the feeling out loud",
        "Catching a racing thought in 60 seconds before it loops all night",
    ],
    "outcome_statements": [{
        "outcome": "Hearing your own words name the feeling",
        "who_feels_it": "people who go blank at night",
        "from_feature": "Voice entries",
        "how_it_helps": "Talking replaces typing the entry",
    }],
    "tone_voice": "Plain and warm, like talking to a friend at the kitchen table.",
    "viewer_objections": [{
        "objection": "I never know what I actually feel",
        "what_they_do_now": "Scroll until it passes",
        "honest_answer": "Naming it out loud is the first step",
    }],
    "ideal_customer_profile": "Adults who go blank when they try to write about their day",
    "usage_moments": ["Lying awake at night", "Right after a hard conversation"],
    "must_not_show": ["Diagnoses", "Therapy advice"],
}

RESULT = "Catching a racing thought in 60 seconds before it loops all night"

# The question-form sets below (Kasra's photographed set, its
# rebuild) were generated under a founder's Question pick.
# From Dec 16 to Dec 22 2026 the generation scenarios stood a
# Question resolution up with a self-ask Moment; since Kasra's
# Dec 22 2026 order the resolution answers Question on no
# standing picks, so a question-form draft is corrected to a
# statement in the draft loop and never reaches the opening
# gate. The verbatim sets therefore stand only in the judge
# unit pins (TestTheJudgeItself, which hands lines to the
# judge directly), and the generation scenarios run on the
# statement mirrors below — the same sets, beat for beat, in
# the form the resolution now enforces. The stored hook_shape
# values the fixtures still carry are inert.

# Kasra's photographed set (Dec 8 2026), verbatim: Shape
# Question, Opening Reaction — and every line opens on a state
# or a sensation, in one shared skeleton.
PHOTO_LEAD = "Blank this morning, am I seeking my thought before it loops?"
PHOTO_RU1 = "Head buzzing early, am I holding my thought before it loops?"
PHOTO_RU2 = "Mind loud early, am I racing my thought before it loops?"
PHOTO_SET = [PHOTO_LEAD, PHOTO_RU1, PHOTO_RU2]
for _line in PHOTO_SET:
    assert len(_line) <= 60 and _line.endswith("?")

# The corrected set the loop must land: every line starts from
# inside a reaction (a gasp, a flinch, a wince), the
# constructions differ, the object (my thought) and the race
# (before it loops) hold, and every standing gate still passes.
# Since audit fix Bundle D the winner must also outscore the
# convicted lead on the shipped craft scorer — the lead below
# scores 56, the gasp line 59 — because a rewrite may only
# displace a settled winner by beating it, the bake-off's rule.
FIXED_1 = "Why do I gasp each night as my thought starts to loop?"
FIXED_2 = "Why do I flinch each time my thought starts to loop?"
FIXED_3 = "A wince, then — can I hold my thought before it loops?"
FIXED_SET = [FIXED_1, FIXED_2, FIXED_3]
for _line in FIXED_SET:
    assert len(_line) <= 60 and _line.endswith("?")

# The statement mirrors of the two sets above, for the
# generation scenarios (Dec 22 2026): the same openers, verbs,
# object and race, stated instead of asked. The mirror gasp
# line carries the recurrence cue ("again") the scorer pays
# for, so it outscores the flat mirror lead on the shipped
# scorer — the same craft relation the originals held — and
# Bundle D's bar passes the rebuild the same way.
MIRROR_LEAD = "Blank this morning, I'm seeking my thought before it loops."
MIRROR_RU1 = "Head buzzing early, I'm holding my thought before it loops."
MIRROR_RU2 = "Mind loud early, I'm racing my thought before it loops."
MIRROR_SET = [MIRROR_LEAD, MIRROR_RU1, MIRROR_RU2]
MIRROR_FIXED_1 = "I gasp again each night as my thought starts to loop."
MIRROR_FIXED_2 = "I flinch each time my thought starts to loop."
MIRROR_FIXED_3 = "A wince, then — I hold my thought before it loops."
MIRROR_SET_ISSUE = (
    "the set is one construction repeated: an opener, then "
    "'I'm … my thought before it loops.' with only the opener "
    "and the verb swapped")
for _line in MIRROR_SET + [MIRROR_FIXED_1, MIRROR_FIXED_2, MIRROR_FIXED_3]:
    assert len(_line) <= 60 and _line.endswith(".")

PHOTO_REASON = (
    "the line opens on a flat state or a bare sensation, not from "
    "inside a reaction")
PHOTO_SET_ISSUE = (
    "the set is one construction repeated: an opener, then "
    "'am I … my thought before it loops?' with only the opener "
    "and the verb swapped")

# The action case: a sensation-first line under an Action pick,
# and the motion-first line its correction must land. Bundle D's
# craft bar applies here too: the convicted line scores 53 on
# the shipped scorer, the chase line 60.
ACTION_BAD = "Tight chest at dawn, I'm holding my words before they fade."
ACTION_FIXED = "I'm seeking the words again this morning, still losing them."
# The feeling case: a reaction-first line under a Feeling pick,
# and the sensation-first line its correction must land (the
# convicted line scores 48, the tight-chest line 50).
FEELING_BAD = "I flinch at dawn, still seeking the words for this feeling."
FEELING_FIXED = "A tight chest wakes me, and my words stall before dawn."
for _line in (ACTION_BAD, ACTION_FIXED, FEELING_BAD, FEELING_FIXED):
    assert len(_line) <= 60

# The word-swap set under a Feeling pick: every line opens on a
# sensation (the opening stands), but the three are one skeleton.
# The set stood in question form from Dec 16 to Dec 22 2026
# (stood up by the self-ask Moment, like the photographed
# set); since Kasra's Dec 22 2026 order it stands in statement
# form, the same skeleton stated.
SWAP_1 = "Tight chest at dawn, I'm seeking my words before they fade."
SWAP_2 = "Sore jaw at dawn, I'm holding my words before they fade."
SWAP_3 = "Dry throat at dawn, I'm racing my words before they fade."
SWAP_SET = [SWAP_1, SWAP_2, SWAP_3]
SWAP_ISSUE = (
    "the set is one construction repeated: a sensation, then "
    "'I'm … my words before they fade.' with only the sensation "
    "and the verb swapped")
# Its rebuild: the same race (fade), three
# different doors in.
SWAP_FIXED_2 = "My jaw aches while my words fade before I speak."
SWAP_FIXED_3 = "Dry throat — my words fade before I catch them."
SKELETON_RE = re.compile(
    r"I'm (seeking|holding|racing) my words before they fade")

# Clean sets, one per pick (Shape Statement): each line opens
# the pick's way and the constructions differ, so the whole set
# ships untouched.
CLEAN_SETS = {
    "action": [
        "I'm trying to name this feeling before it slips away.",
        "Halfway through saying it, I lose the feeling's name.",
        "I say it out loud fast, before the blank swallows it.",
    ],
    "feeling": [
        "Tight chest at dawn, I'm trying to name this feeling.",
        "My jaw aches, and the words for this feeling won't come.",
        "A heaviness sits in my throat when I try to speak.",
    ],
    "reaction": [
        "Breath caught, I'm seeking the words before they fade.",
        "I flinch awake, still trying to name this tight feeling.",
        "My breath catches — the feeling slips before I name it.",
    ],
}
for _set in CLEAN_SETS.values():
    for _line in _set:
        assert len(_line) <= 60


def _hook_reply(hook_line):
    return {
        "hook_line": hook_line,
        "hook_action": "Jerks upright in her chair, both hands flying up as the thought lands.",
        "closing_action": "Leans in, eyebrows up, holding the look straight at the camera.",
        "location": "A quiet bedroom in the evening",
    }


def _set_reply(hook_line, alternates=()):
    reply = _hook_reply(hook_line)
    reply["alternates"] = list(alternates)
    return reply


def _project(**overrides):
    project = {
        "id": "hook-cta-1", "kind": "video", "surface": "hook_cta",
        "duration_seconds": 5, "camera_setup": "handheld",
        "hook_shape": "statement", "location": "", "visual_direction": "",
    }
    project.update(overrides)
    return project


def _coverage_judge():
    """Every line on-coverage: the coverage gate stands in these
    generations, and none of these tests charges it."""
    def reply(kwargs):
        section = kwargs["prompt"].split("THE LINES:\n", 1)[1]
        out = []
        for raw in section.splitlines():
            raw = raw.strip()
            if re.match(r"^\d+\.\s+", raw):
                out.append({"on_coverage": True, "reason": ""})
        return {"verdicts": out}
    return reply


def _opening_judge(convicted=None, skeleton=(), set_issue=""):
    """A 'Hook opening check' reply builder.

    `convicted` maps a line's exact text to the reason it misses
    the pick's opening; a line the map does not name opens right.
    `skeleton` names the lines sharing one construction: when
    two or more of the judged lines stand in it, the reply
    carries `set_issue`; otherwise the set reads clean. The
    reply is aligned to the numbered lines in the judgment
    prompt, the way the real judge answers.
    """
    convicted = convicted or {}
    skeleton = set(skeleton)

    def reply(kwargs):
        section = kwargs["prompt"].split("THE LINES:\n", 1)[1]
        lines = []
        for raw in section.splitlines():
            match = re.match(r"^\d+\.\s+(.*)$", raw.strip())
            if match:
                lines.append(match.group(1))
        verdicts = [{
            "opens_right": line not in convicted,
            "reason": convicted.get(line, ""),
        } for line in lines]
        shared = sum(1 for line in lines if line in skeleton)
        return {
            "verdicts": verdicts,
            "set_issue": set_issue if shared >= 2 else "",
        }
    return reply


def _stub_chat_by_context(monkeypatch, replies_by_context):
    """Script _chat_json by call context, as in test_hook_coverage:
    a dict is returned, an Exception raised, a callable called with
    the call kwargs; unscripted contexts return {}."""
    calls = []

    async def fake_chat(**kwargs):
        calls.append(kwargs)
        reply = replies_by_context.get(kwargs.get("context"), {})
        if isinstance(reply, Exception):
            raise reply
        if callable(reply):
            return reply(kwargs)
        return reply

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    return calls


def _calls(calls, context):
    return [c for c in calls if c.get("context") == context]


class TestKasrasPhotographedSet:
    def test_the_reaction_set_is_convicted_and_rebuilt(self, monkeypatch):
        # The scenario runs on the statement mirrors of Kasra's
        # photographed set (Dec 22 2026): the same conviction —
        # every line opens on a state or a sensation under a
        # Reaction pick, in one shared skeleton — and the same
        # rebuild, in the form the resolution now enforces.
        calls = _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(MIRROR_LEAD),
            "Creative plan hook candidates": {"hooks": [MIRROR_RU1, MIRROR_RU2]},
            "Hook coverage check": _coverage_judge(),
            "Hook opening check": _opening_judge(
                convicted={line: PHOTO_REASON for line in MIRROR_SET},
                skeleton=MIRROR_SET, set_issue=MIRROR_SET_ISSUE),
            "Hook line opening correction": _set_reply(
                MIRROR_FIXED_1, [MIRROR_FIXED_2, MIRROR_FIXED_3]),
        })
        out = _run(ai_service.generate_hook_line(
            _project(hook_opening="reaction", hook_focus=RESULT),
            PROFILE))
        # The shipped set is the rebuilt one: every line starts
        # from inside a reaction, on differing constructions.
        assert out["hook_line"] == MIRROR_FIXED_1
        assert out["hook_alternates"] == [MIRROR_FIXED_2, MIRROR_FIXED_3]
        shipped = [out["hook_line"], *out["hook_alternates"]]
        assert not any(line in MIRROR_SET for line in shipped)
        # The charge named both misses: the winner's opening, with
        # the judge's reason, what the reaction opening must be,
        # and the set's shared construction.
        corrections = _calls(calls, "Hook line opening correction")
        assert len(corrections) == 1
        charge = corrections[0]["prompt"]
        assert PHOTO_REASON in charge
        assert "caught breath" in charge
        assert MIRROR_SET_ISSUE in charge


class TestEachPickEnforced:
    def test_an_action_pick_corrects_a_sensation_first_line(self, monkeypatch):
        reason = "the line opens on a sensation, a tight chest, before any effort moves"
        calls = _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(ACTION_BAD),
            "Creative plan hook candidates": {"hooks": []},
            "Hook coverage check": _coverage_judge(),
            "Hook opening check": _opening_judge(
                convicted={ACTION_BAD: reason}),
            "Hook line opening correction": _set_reply(ACTION_FIXED),
        })
        out = _run(ai_service.generate_hook_line(
            _project(hook_opening="action"), PROFILE))
        assert out["hook_line"] == ACTION_FIXED
        corrections = _calls(calls, "Hook line opening correction")
        assert len(corrections) == 1
        charge = corrections[0]["prompt"]
        assert reason in charge
        assert "verb in motion" in charge

    def test_a_feeling_pick_corrects_a_reaction_first_line(self, monkeypatch):
        reason = "the line opens on her reaction, a flinch, not on the felt sensation"
        calls = _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(FEELING_BAD),
            "Creative plan hook candidates": {"hooks": []},
            "Hook coverage check": _coverage_judge(),
            "Hook opening check": _opening_judge(
                convicted={FEELING_BAD: reason}),
            "Hook line opening correction": _set_reply(FEELING_FIXED),
        })
        out = _run(ai_service.generate_hook_line(
            _project(hook_opening="feeling"), PROFILE))
        assert out["hook_line"] == FEELING_FIXED
        corrections = _calls(calls, "Hook line opening correction")
        assert len(corrections) == 1
        charge = corrections[0]["prompt"]
        assert reason in charge
        assert "concrete felt sensation" in charge

    def test_a_missed_alternate_is_dropped_and_no_correction_runs(self, monkeypatch):
        clean = CLEAN_SETS["reaction"]
        # A flat state opener: it passes every hard gate and
        # scores below the clean draft (49 against 51 on the
        # shipped scorer), so it stands in the runner-up pool
        # when the opening judgment reads the set.
        bad_alternate = "I feel blank today, like most days this month, I guess."
        assert len(bad_alternate) <= 60
        reason = "the line opens on a flat state, 'I feel blank', not from inside a reaction"
        calls = _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(clean[0]),
            "Creative plan hook candidates": {"hooks": [clean[1], bad_alternate]},
            "Hook coverage check": _coverage_judge(),
            "Hook opening check": _opening_judge(
                convicted={bad_alternate: reason}),
        })
        out = _run(ai_service.generate_hook_line(
            _project(hook_opening="reaction"), PROFILE))
        # The winner stands untouched and the convicted alternate
        # never reaches the stored list; the clean one stays.
        assert out["hook_line"] in clean
        assert bad_alternate not in out["hook_alternates"]
        assert set(out["hook_alternates"]) <= set(clean)
        assert len(_calls(calls, "Hook opening check")) >= 1
        assert not _calls(calls, "Hook line opening correction")


class TestSetConstruction:
    def test_a_word_swap_set_is_convicted_and_rebuilt(self, monkeypatch):
        calls = _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(SWAP_1),
            "Creative plan hook candidates": {"hooks": [SWAP_2, SWAP_3]},
            "Hook coverage check": _coverage_judge(),
            "Hook opening check": _opening_judge(
                skeleton=SWAP_SET, set_issue=SWAP_ISSUE),
            # The rebuild keeps the bake-off's own winning line
            # (SWAP_2, the set's highest craft score) and
            # diversifies around it: since audit fix Bundle D a
            # rebuild may not displace the winner with a
            # lower-scoring line, so the set is rebuilt around
            # the winner rather than over it.
            "Hook line opening correction": _set_reply(
                SWAP_2, [SWAP_FIXED_2, SWAP_FIXED_3]),
        })
        out = _run(ai_service.generate_hook_line(
            _project(hook_opening="feeling"),
            PROFILE))
        shipped = [out["hook_line"], *out["hook_alternates"]]
        assert set(shipped) == {SWAP_2, SWAP_FIXED_2, SWAP_FIXED_3}
        # The object and the race hold on every line, and only the
        # kept line still wears the shared skeleton.
        assert all("words" in line for line in shipped)
        assert sum(1 for line in shipped if SKELETON_RE.search(line)) == 1
        corrections = _calls(calls, "Hook line opening correction")
        assert len(corrections) == 1
        assert SWAP_ISSUE in corrections[0]["prompt"]


class TestCleanSetsShipUntouched:
    @pytest.mark.parametrize("opening", ["action", "feeling", "reaction"])
    def test_a_clean_set_pays_one_judgment_and_no_correction(
            self, monkeypatch, opening):
        lines = CLEAN_SETS[opening]
        calls = _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(lines[0]),
            "Creative plan hook candidates": {"hooks": lines[1:]},
            "Hook coverage check": _coverage_judge(),
            "Hook opening check": _opening_judge(),
        })
        out = _run(ai_service.generate_hook_line(
            _project(hook_opening=opening), PROFILE))
        # The whole set ships byte-for-byte: the winner and both
        # runner-ups are the generation's own lines, unrewritten.
        assert {out["hook_line"], *out["hook_alternates"]} == set(lines)
        assert len(_calls(calls, "Hook opening check")) == 1
        assert not _calls(calls, "Hook line opening correction")


class TestTheLoopStillAnswersToTheStandingGates:
    def test_an_over_cap_correction_is_refused_and_the_loop_retries(self, monkeypatch):
        over_cap = ("Breath caught this morning, I'm seeking my "
                    "thought before it loops away.")
        assert len(over_cap) > 60
        replies = iter([
            _set_reply(over_cap, [MIRROR_FIXED_2, MIRROR_FIXED_3]),
            _set_reply(MIRROR_FIXED_1, [MIRROR_FIXED_2, MIRROR_FIXED_3]),
        ])
        calls = _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(MIRROR_LEAD),
            "Creative plan hook candidates": {"hooks": [MIRROR_RU1, MIRROR_RU2]},
            "Hook coverage check": _coverage_judge(),
            "Hook opening check": _opening_judge(
                convicted={line: PHOTO_REASON for line in MIRROR_SET},
                skeleton=MIRROR_SET, set_issue=MIRROR_SET_ISSUE),
            "Hook line opening correction": lambda kwargs: next(replies),
        })
        out = _run(ai_service.generate_hook_line(
            _project(hook_opening="reaction", hook_focus=RESULT),
            PROFILE))
        # The over-cap rewrite never shipped; the loop spent a
        # second attempt and landed the set that passes every
        # standing gate — the 60 cap and the statement shape
        # among them.
        assert out["hook_line"] == MIRROR_FIXED_1
        assert out["hook_alternates"] == [MIRROR_FIXED_2, MIRROR_FIXED_3]
        for line in [out["hook_line"], *out["hook_alternates"]]:
            assert len(line) <= 60 and line.endswith(".")
        assert len(_calls(calls, "Hook line opening correction")) == 2

    def test_exhaustion_ships_the_settled_package_without_refusing(self, monkeypatch):
        calls = _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(MIRROR_LEAD),
            "Creative plan hook candidates": {"hooks": [MIRROR_RU1, MIRROR_RU2]},
            "Hook coverage check": _coverage_judge(),
            "Hook opening check": _opening_judge(
                convicted={line: PHOTO_REASON for line in MIRROR_SET},
                skeleton=MIRROR_SET, set_issue=MIRROR_SET_ISSUE),
            # The writer keeps handing back the convicted set.
            "Hook line opening correction": _set_reply(
                MIRROR_LEAD, [MIRROR_RU1, MIRROR_RU2]),
        })
        out = _run(ai_service.generate_hook_line(
            _project(hook_opening="reaction", hook_focus=RESULT),
            PROFILE))
        # No refusal, no new failure face: the winner the earlier
        # stages settled ships, the convicted runner-ups are
        # dropped, and the loop spent exactly its two attempts.
        # (Two since Kasra's Dec 9 2026 call-budget order; three
        # before it.)
        assert out["hook_line"] in MIRROR_SET
        assert out["hook_alternates"] == []
        assert len(_calls(calls, "Hook line opening correction")) == 2

    def test_a_silent_opening_judge_leaves_the_package_standing(self, monkeypatch):
        calls = _stub_chat_by_context(monkeypatch, {
            "Hook line": _hook_reply(MIRROR_LEAD),
            "Creative plan hook candidates": {"hooks": []},
            "Hook coverage check": _coverage_judge(),
            "Hook opening check": RuntimeError("provider down"),
        })
        out = _run(ai_service.generate_hook_line(
            _project(hook_opening="reaction"),
            PROFILE))
        assert out["hook_line"] == MIRROR_LEAD
        assert not _calls(calls, "Hook line opening correction")


class TestTheJudgeItself:
    def test_verdicts_align_and_the_set_issue_rides(self, monkeypatch):
        async def fake_chat(**kwargs):
            return {
                "verdicts": [
                    {"opens_right": False, "reason": "a flat state"},
                    {"opens_right": True, "reason": ""},
                ],
                "set_issue": "one construction repeated",
            }
        monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
        judged = _run(ai_service._judge_hook_opening(
            [PHOTO_LEAD, FIXED_1], "reaction"))
        verdicts, set_issue = judged
        assert verdicts == [(False, "a flat state"), (True, "")]
        assert set_issue == "one construction repeated"

    def test_a_judge_that_cannot_speak_returns_none(self, monkeypatch):
        async def fake_chat(**kwargs):
            raise RuntimeError("provider down")
        monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
        assert _run(ai_service._judge_hook_opening(
            [PHOTO_LEAD], "reaction")) is None

    def test_an_unusable_verdict_set_returns_none(self, monkeypatch):
        async def fake_chat(**kwargs):
            return {"verdicts": [{"opens_right": True, "reason": ""}]}
        monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
        assert _run(ai_service._judge_hook_opening(
            [PHOTO_LEAD, FIXED_1], "reaction")) is None


class TestCreateUntouched:
    def test_the_plan_pays_no_opening_judgment(self, monkeypatch):
        plan_reply = {
            "hook_line": "Naming what I felt never worked.",
            "script": "One sentence each night helped me understand the pattern. "
            "I stopped guessing what the day had done to me, and the tight "
            "feeling in my chest eased.",
            "beat_timeline": [{"start": 0, "end": 3, "label": "hook", "text": "t"}],
            "visual_direction": "v", "demo_brief": "d",
            "voice_direction": "vd", "sound_direction": "sd", "claims_used": [],
        }
        recorded = []

        async def fake_chat(**kwargs):
            recorded.append(kwargs)
            if kwargs.get("context") == "Creative plan hook candidates":
                return {"hooks": []}
            return plan_reply

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
        _run(ai_service.generate_creative_plan(
            profile={"brand_name": "Journal"}, template={"name": "T", "hook_seconds": 3},
            duration_seconds=15,
        ))
        assert not _calls(recorded, "Hook opening check")
        assert not _calls(recorded, "Hook line opening correction")
