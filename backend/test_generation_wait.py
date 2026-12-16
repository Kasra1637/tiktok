"""
The generation-wait repair (Kasra's order, Dec 13 2026: "fix
the generation" — the time itself, and the silence).

Tonight's evidence: a HookSnap hook write sat on "Writing the
hook" for roughly five minutes before the line landed. The
diagnosis (~/memory/2026-12-13.md) found no deadlock: a serial
chain of model calls on a slow free route, under a 300-second
generation deadline that was only ever checked when a NEW call
started — so a call already in flight ran to its own
120-second timeout past the deadline, and the page waited in
silence for an answer the budget believed it had stopped.

The repair's two halves, pinned here:

(a) THE TIME. No raw post may outlive the generation that
    ordered it: inside a generation budget, a post whose
    caller's bound runs past the budget's remaining wall clock
    goes out capped at what is left (the first try, the
    temperature retry and the Ember fallback alike), so the
    endpoint answers by its deadline with its best settled
    draft instead of minutes past it. When the cap does not
    bind — a budget with room, or no generation at all — the
    post is byte-for-byte the post it has always been.

(b) THE OVERLAP. A hook write's two closing judges — coverage
    and the opening — read the same settled set and neither
    verdict feeds the other's prompt, so they are judged in
    one breath instead of back to back. Each gate consumes
    its own verdicts exactly as it did alone: same prompts,
    same standards, same ships. The opening gate reuses its
    verdicts per line for lines that survived coverage
    unchanged (a trimmed set is not re-judged, and its set
    charge does not carry over), and judges a set the
    coverage gate rewrote — a new winner — fresh.

Nothing else moves: no judge's prompt, charge or standard, no
model string, no budget number, no writer's attempts or
reasoning — the standing pins in test_generation_call_budget
and test_hook_opening_gate hold beside these.
"""
import asyncio
import json
import re
import sys
from pathlib import Path

import httpx
import pytest

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import ai_service


def _run(coro):
    return asyncio.run(coro)


# --- Transport harness: a recorder that accepts (and records)
# the per-request timeout kwarg the cap travels in ---

class _Response:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status
        self.text = json.dumps(payload)

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self._payload


def _completion(content):
    return {"choices": [{"finish_reason": "stop",
                         "message": {"content": content}}]}


class _CapRecorder:
    """Stands in for httpx.AsyncClient; records every post's
    payload and the timeout kwarg it carried (None when the
    post went out with no per-request bound, the standing
    shape). `behaviour` decides each post's fate by its
    1-based number: return a _Response/payload, or raise."""

    def __init__(self, behaviour):
        self.behaviour = behaviour
        self.posts = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def post(self, url, headers=None, json=None, timeout=None):
        self.posts.append({"payload": json, "timeout": timeout})
        outcome = self.behaviour(len(self.posts), timeout)
        if isinstance(outcome, Exception):
            raise outcome
        if isinstance(outcome, _Response):
            return outcome
        return _Response(outcome)


def _patch_cap_client(monkeypatch, behaviour):
    rec = _CapRecorder(behaviour)
    monkeypatch.setattr(ai_service.httpx, "AsyncClient", lambda *a, **k: rec)
    monkeypatch.setattr(ai_service, "OPENROUTER_API_KEY", "test")
    return rec


class TestDeadlineCappedPosts:
    def test_a_post_is_capped_at_the_time_its_generation_has_left(
            self, monkeypatch):
        rec = _patch_cap_client(
            monkeypatch, lambda _n, _t: _completion('{"a": 1}'))
        with ai_service._generation_budget_scope("hook", 24, 0.3):
            assert _run(ai_service._chat_json(
                "s", "p", "Ctx", timeout=120)) == {"a": 1}
        assert len(rec.posts) == 1
        cap = rec.posts[0]["timeout"]
        assert cap is not None and 0 < cap <= 0.3

    def test_no_cap_travels_while_the_budget_has_room(self, monkeypatch):
        # The standing post, unchanged: with seconds to spare the
        # cap does not bind, so no per-request bound is passed
        # and the client's own timeout stands — every transport
        # double and every non-generation call sees the request
        # it has always seen.
        rec = _patch_cap_client(
            monkeypatch, lambda _n, _t: _completion('{"a": 1}'))
        with ai_service._generation_budget_scope("hook", 24, 600):
            assert _run(ai_service._chat_json(
                "s", "p", "Ctx", timeout=120)) == {"a": 1}
        assert len(rec.posts) == 1
        assert rec.posts[0]["timeout"] is None

    def test_no_cap_travels_outside_a_generation(self, monkeypatch):
        rec = _patch_cap_client(
            monkeypatch, lambda _n, _t: _completion('{"a": 1}'))
        assert _run(ai_service._chat_json(
            "s", "p", "Ctx", timeout=120)) == {"a": 1}
        assert rec.posts[0]["timeout"] is None

    def test_the_ember_fallback_post_is_capped_too(self, monkeypatch):
        # A failed 1.1 call falls back once to the old Ember
        # (Kasra's Dec 8 2026 condition, untouched): the fallback
        # post is a raw request inside the same generation, so
        # the deadline caps it exactly like the first try — the
        # fallback can no longer double a wait past the stop.
        def behaviour(n, _t):
            if n == 1:
                return _Response({"error": "x"}, status=500)
            return _completion('{"a": 1}')

        rec = _patch_cap_client(monkeypatch, behaviour)
        with ai_service._generation_budget_scope("hook", 24, 0.3):
            assert _run(ai_service._chat_json(
                "s", "p", "Ctx", timeout=120)) == {"a": 1}
        assert len(rec.posts) == 2
        for post in rec.posts:
            assert post["timeout"] is not None
            assert 0 < post["timeout"] <= 0.3

    def test_a_cut_post_cannot_stack_attempts_past_the_deadline(
            self, monkeypatch):
        # A provider that would answer at 120 seconds, cut by
        # the cap: the timeout surfaces as a transport failure,
        # the fallback is charged and capped the same way, and
        # the whole logical call dies inside the generation's
        # remaining time — where the standing code stacked a
        # second full-length attempt (and its fallback) on top.
        def behaviour(_n, timeout):
            if timeout is not None and timeout < 1:
                return httpx.ReadTimeout("cut by the deadline cap")
            return _completion('{"a": 1}')

        rec = _patch_cap_client(monkeypatch, behaviour)
        with ai_service._generation_budget_scope("hook", 24, 0.3):
            with pytest.raises(httpx.ReadTimeout):
                _run(ai_service._chat_json(
                    "s", "p", "Ctx", timeout=120, attempts=2))
        assert len(rec.posts) == 2
        for post in rec.posts:
            assert post["timeout"] is not None
            assert post["timeout"] <= 0.3


# --- The hook flow's fixtures (the coverage/opening suites'
# Vocolens profile and line shapes) ---

PROFILE = {
    "brand_name": "Vocolens",
    "app_category": "Wellness",
    "brand_description": "A voice journal: speak your feelings out loud instead of typing them.",
    "core_features": ["Voice entries", "Emotion check-ins"],
    "primary_use_cases": ["Naming a feeling out loud at night"],
    "problems_solved": ["Feelings stay blank and unnamed"],
    "desired_outcomes": ["Naming the feeling out loud"],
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

# The draft the bake-off keeps: it outscores both runner-ups
# on the shipped craft scorer (57 against their 50 and 51), so
# the winner the gates judge is the draft, deterministically.
WINNER = "I'm trying to catch this thought before it loops all night."
assert len(WINNER) <= 60

# Two gate-passing runner-ups behind the winner: one the
# coverage judge convicts, one the opening judge convicts.
ALT_OFF_COVERAGE = "I'm trying to unclog this drain before the sink floods."
ALT_OFF_OPENING = "My jaw aches, and the words for this feeling won't come."
for _line in (ALT_OFF_COVERAGE, ALT_OFF_OPENING):
    assert len(_line) <= 60

# The on-coverage line the coverage correction lands when the
# winner is convicted, and the set the opening correction
# returns when it must rebuild around a rewritten winner.
FIXED = "I'm trying to name this tight feeling before it fades."
assert len(FIXED) <= 60


def _hook_reply(hook_line):
    return {
        "hook_line": hook_line,
        "hook_action": "Jerks upright in her chair, both hands flying up as the thought lands.",
        "closing_action": "Leans in, eyebrows up, holding the look straight at the camera.",
        "location": "A quiet bedroom in the evening",
    }


def _project(**overrides):
    project = {
        "id": "hook-cta-1", "kind": "video", "surface": "hook_cta",
        "duration_seconds": 5, "camera_setup": "handheld",
        "hook_shape": "statement", "hook_opening": "feeling",
        "location": "", "visual_direction": "",
    }
    project.update(overrides)
    return project


def _judged_lines(kwargs):
    section = kwargs["prompt"].split("THE LINES:\n", 1)[1]
    lines = []
    for raw in section.splitlines():
        match = re.match(r"^\d+\.\s+(.*)$", raw.strip())
        if match:
            lines.append(match.group(1))
    return lines


def _coverage_judge(verdicts):
    """verdicts maps a line's exact text to (on_coverage,
    reason); unmapped lines judge on-coverage."""
    def reply(kwargs):
        return {"verdicts": [
            {"on_coverage": verdicts.get(line, (True, ""))[0],
             "reason": verdicts.get(line, (True, ""))[1]}
            for line in _judged_lines(kwargs)
        ]}
    return reply


def _opening_judge(convicted=None):
    """convicted maps a line's exact text to the reason it
    misses the pick's opening; unmapped lines open right."""
    convicted = convicted or {}

    def reply(kwargs):
        return {
            "verdicts": [
                {"opens_right": line not in convicted,
                 "reason": convicted.get(line, "")}
                for line in _judged_lines(kwargs)
            ],
            "set_issue": "",
        }
    return reply


def _stub_chat(monkeypatch, replies_by_context):
    """Script _chat_json by call context; a callable reply may
    be a plain function of the call kwargs or an async one (the
    overlap test needs the judges to wait on each other)."""
    calls = []

    async def fake_chat(*args, **kwargs):
        if args:
            kwargs.setdefault("system_message", args[0] if len(args) > 0 else None)
            kwargs.setdefault("prompt", args[1] if len(args) > 1 else None)
            kwargs.setdefault("context", args[2] if len(args) > 2 else None)
        calls.append(kwargs)
        reply = replies_by_context.get(kwargs.get("context"), {})
        if isinstance(reply, Exception):
            raise reply
        if callable(reply):
            out = reply(kwargs)
            if asyncio.iscoroutine(out):
                out = await out
            return out
        return reply

    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    return calls


def _calls(calls, context):
    return [c for c in calls if c.get("context") == context]


def _clean_replies(**overrides):
    replies = {
        "Hook line": _hook_reply(WINNER),
        "Creative plan hook candidates": {
            "hooks": [ALT_OFF_COVERAGE, ALT_OFF_OPENING]},
        "Hook coverage check": _coverage_judge({
            ALT_OFF_COVERAGE: (False, "its content sits outside the app's coverage"),
        }),
        "Hook opening check": _opening_judge({
            ALT_OFF_OPENING: "its first beat is a bare ache, not the picked opening",
        }),
    }
    replies.update(overrides)
    return replies


class TestClosingJudgesRunTogether:
    def test_the_judges_are_asked_in_one_breath(self, monkeypatch):
        # The overlap itself: the coverage judge does not
        # answer until the opening judge has been asked. Asked
        # one after the other (the standing shape this round
        # replaces), coverage would wait out the guard, its
        # judgment would fail, and the off-coverage runner-up
        # below would ship — so the shipped set proves the
        # breath was shared.
        opening_asked = asyncio.Event()

        async def coverage_reply(kwargs):
            await asyncio.wait_for(opening_asked.wait(), timeout=5)
            return _coverage_judge({
                ALT_OFF_COVERAGE: (False, "outside the coverage"),
            })(kwargs)

        async def opening_reply(kwargs):
            opening_asked.set()
            return _opening_judge({})(kwargs)

        calls = _stub_chat(monkeypatch, _clean_replies(**{
            "Hook coverage check": coverage_reply,
            "Hook opening check": opening_reply,
        }))
        out = _run(ai_service.generate_hook_line(_project(), PROFILE))
        assert out["hook_line"] == WINNER
        assert ALT_OFF_COVERAGE not in out["hook_alternates"]
        assert len(_calls(calls, "Hook coverage check")) == 1
        assert len(_calls(calls, "Hook opening check")) == 1

    def test_each_gate_still_consumes_its_own_verdicts(self, monkeypatch):
        # The shipped set is exactly what the serial gates
        # shipped: coverage's convicted runner-up dropped by
        # coverage, the opening's convicted runner-up dropped
        # by the opening, the clean winner standing — and the
        # opening judged ONCE, its verdicts reused per line
        # across the coverage trim rather than re-asked.
        calls = _stub_chat(monkeypatch, _clean_replies())
        out = _run(ai_service.generate_hook_line(_project(), PROFILE))
        assert out["hook_line"] == WINNER
        assert out["hook_alternates"] == []
        assert len(_calls(calls, "Hook coverage check")) == 1
        assert len(_calls(calls, "Hook opening check")) == 1

    def test_a_coverage_rewrite_is_judged_fresh_by_the_opening(
            self, monkeypatch):
        # The winner coverage convicts is rewritten; the new
        # winner was never in the set the opening judged beside
        # coverage, so the opening gate judges the standing set
        # fresh — a second opening call, on the new line — and
        # the rewritten package ships.
        calls = _stub_chat(monkeypatch, _clean_replies(**{
            "Creative plan hook candidates": {"hooks": []},
            "Hook coverage check": _coverage_judge({
                WINNER: (False, "its content sits outside the app's coverage"),
                FIXED: (True, ""),
            }),
            "Hook line coverage correction": _hook_reply(FIXED),
        }))
        out = _run(ai_service.generate_hook_line(_project(), PROFILE))
        assert out["hook_line"] == FIXED
        opening_calls = _calls(calls, "Hook opening check")
        assert len(opening_calls) == 2
        assert FIXED in opening_calls[1]["prompt"]
        assert WINNER not in opening_calls[1]["prompt"].split(
            "THE LINES:\n", 1)[1].split("Return ONLY")[0]
