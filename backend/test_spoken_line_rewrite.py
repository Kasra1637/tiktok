"""Per-line rewrite assist: a suggestion for any spoken line, never saved.

The endpoint half mirrors test_hook_rewrite.py (the hook-only original);
the service half mirrors test_hook_voice.py's `_chat_json` fakes and pins
the two rules that are a middle line's own: the script never asks a
question, and the rewrite must fit the room the rest of the script leaves
in the middle's seconds.
"""
import asyncio
import importlib
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import ai_service
from ai_spoken import spoken_targets

ANON = "anonymous"

HOOK = "I don't want to type anything"
SCRIPT = (
    "Typing is the last thing I want to do at night. "
    "My head is still loud from the whole day."
)
FIRST_LINE = "Typing is the last thing I want to do at night."
CLEARER = "Writing in my journal is the last thing I want at night."


@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-line-rewrite-")
    os.environ["TURSO_DATABASE_URL"] = ""
    os.environ["OPENROUTER_API_KEY"] = "test-key-not-real"
    os.environ["CLERK_JWKS_URL"] = ""
    sys.modules.pop("server", None)
    server = importlib.import_module("server")
    server.DB_PATH = Path(tmpdir) / "test.db"
    asyncio.run(server.init_db())
    yield server
    sys.modules.pop("server", None)


def _run(coro):
    return asyncio.run(coro)


def _project(api, hook_line=HOOK, script=SCRIPT):
    from models import (
        ApproveAppProfileRequest, BrandProfileCreateRequest,
        CreateStudioProjectRequest, UpdateStudioProjectRequest,
    )
    profile = _run(api.create_brand(payload=BrandProfileCreateRequest(
        brand_name="Voice Journal", app_category="Wellness",
        brand_description="Speak your journal entry instead of writing it.",
        core_features=["Voice entries"],
        usage_moments=["Winding down after work"],
        outcome_statements=[{
            "outcome": "Clearing the day's thoughts out loud",
            "who_feels_it": "people too tired to write",
            "from_feature": "Voice entries",
            "how_it_helps": "Talking replaces writing the entry",
        }],
    ), user_id=ANON))
    _run(api.approve_app_profile(profile_id=profile["id"], payload=ApproveAppProfileRequest(), user_id=ANON))
    project = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
        brand_profile_id=profile["id"]), user_id=ANON))
    _run(api.update_studio_project(
        project["id"],
        UpdateStudioProjectRequest(hook_line=hook_line, script=script),
        ANON,
    ))
    return _run(api.get_studio_project(project["id"], ANON))


def _fake(calls, reply=CLEARER):
    async def fake(profile, angle, line, role="middle", **kwargs):
        calls.append({"line": line, "role": role, **kwargs})
        return reply
    return fake


# ---------------------------------------------------------------- endpoint


def test_middle_suggestion_returned_and_nothing_saved(api, monkeypatch):
    from models import RewriteLineRequest
    project = _project(api)
    calls = []
    monkeypatch.setattr(api.ai_service, "rewrite_spoken_line", _fake(calls))
    out = _run(api.suggest_line_rewrite(
        project["id"], RewriteLineRequest(line=FIRST_LINE, role="middle"), ANON))
    assert out == {"line": CLEARER, "original": FIRST_LINE, "role": "middle"}
    assert calls[0]["line"] == FIRST_LINE
    assert calls[0]["role"] == "middle"
    assert calls[0]["hook_line"] == HOOK
    assert calls[0]["script"] == SCRIPT
    # The budget handed to the rewrite is the room the rest of the script
    # leaves in the middle's ceiling — no more, so an accepted suggestion
    # cannot push the script over.
    ceiling = spoken_targets(
        project.get("hook_seconds") or 3, project.get("duration_seconds") or 15,
    )["script"]["ceiling"]
    assert calls[0]["max_chars"] == ceiling - (len(SCRIPT) - len(FIRST_LINE))
    stored = _run(api.get_studio_project(project["id"], ANON))
    assert stored["script"] == SCRIPT
    assert stored["hook_line"] == HOOK


def test_hook_role_falls_back_to_the_saved_hook(api, monkeypatch):
    from models import RewriteLineRequest
    project = _project(api)
    calls = []
    monkeypatch.setattr(api.ai_service, "rewrite_spoken_line", _fake(calls))
    out = _run(api.suggest_line_rewrite(
        project["id"], RewriteLineRequest(role="hook"), ANON))
    assert out == {"line": CLEARER, "original": HOOK, "role": "hook"}
    assert calls[0]["line"] == HOOK
    # The hook role is bounded by the hook's set length (ADR 0130) — the
    # aim Review prints for its seconds — not left unbounded as before.
    assert calls[0]["max_chars"] == spoken_targets(
        project.get("hook_seconds") or 3, project.get("duration_seconds") or 15,
    )["hook"]["target"]


def test_unknown_project_bad_role_and_empty_line_are_refused(api):
    from models import RewriteLineRequest
    with pytest.raises(HTTPException) as missing:
        _run(api.suggest_line_rewrite(
            "no-such-project", RewriteLineRequest(line="x", role="middle"), ANON))
    assert missing.value.status_code == 404
    project = _project(api)
    with pytest.raises(HTTPException) as bad_role:
        _run(api.suggest_line_rewrite(
            project["id"], RewriteLineRequest(line="x", role="chorus"), ANON))
    assert bad_role.value.status_code == 400
    with pytest.raises(HTTPException) as empty:
        _run(api.suggest_line_rewrite(
            project["id"], RewriteLineRequest(line="  ", role="middle"), ANON))
    assert empty.value.status_code == 400


def test_no_room_left_in_the_middle_names_the_fix(api, monkeypatch):
    from models import RewriteLineRequest
    # A script far past anything its seconds can hold leaves no room for
    # any one line: the refusal names the fix and the model is never called.
    project = _project(api, script="word " * 400)
    calls = []
    monkeypatch.setattr(api.ai_service, "rewrite_spoken_line", _fake(calls))
    with pytest.raises(HTTPException) as err:
        _run(api.suggest_line_rewrite(
            project["id"], RewriteLineRequest(line="word", role="middle"), ANON))
    assert err.value.status_code == 400
    assert "shorten it first" in err.value.detail
    assert calls == []


def test_failed_rewrite_names_the_next_step(api, monkeypatch):
    from models import RewriteLineRequest
    project = _project(api)

    async def boom(*args, **kwargs):
        raise RuntimeError("The rewrite came back unchanged.")
    monkeypatch.setattr(api.ai_service, "rewrite_spoken_line", boom)
    with pytest.raises(HTTPException) as err:
        _run(api.suggest_line_rewrite(
            project["id"], RewriteLineRequest(line=FIRST_LINE, role="middle"), ANON))
    assert err.value.status_code == 502
    assert "Try again" in err.value.detail


# ----------------------------------------------------------------- service


def _chat_fake(replies, calls):
    async def fake_chat(**kwargs):
        calls.append(kwargs)
        return replies[len(calls) - 1]
    return fake_chat


def test_middle_rewrite_prompts_with_the_whole_story(monkeypatch):
    calls = []
    monkeypatch.setattr(ai_service, "_chat_json", _chat_fake([{"line": CLEARER}], calls))
    line = asyncio.run(ai_service.rewrite_spoken_line(
        {}, None, FIRST_LINE, "middle", hook_line=HOOK, script=SCRIPT))
    assert line == CLEARER
    prompt = calls[0]["prompt"]
    assert f"HOOK: {HOOK}" in prompt
    assert f"FULL SCRIPT: {SCRIPT}" in prompt
    assert FIRST_LINE in prompt
    assert "never a question" in prompt


def test_middle_rewrite_corrects_a_question_reply(monkeypatch):
    calls = []
    monkeypatch.setattr(ai_service, "_chat_json", _chat_fake([
        {"line": "Why is typing the last thing I want at night?"},
        {"line": CLEARER},
    ], calls))
    line = asyncio.run(ai_service.rewrite_spoken_line(
        {}, None, FIRST_LINE, "middle", hook_line=HOOK, script=SCRIPT))
    assert line == CLEARER
    assert len(calls) == 2
    assert "CORRECTION" in calls[1]["prompt"]
    assert "never asks one" in calls[1]["prompt"]


def test_middle_rewrite_refuses_a_persistent_question(monkeypatch):
    monkeypatch.setattr(
        ai_service, "_chat_json",
        AsyncMock(return_value={"line": "Why is typing the last thing I want?"}),
    )
    with pytest.raises(RuntimeError, match="question"):
        asyncio.run(ai_service.rewrite_spoken_line(
            {}, None, FIRST_LINE, "middle", hook_line=HOOK, script=SCRIPT))


def test_middle_rewrite_keeps_the_lines_budget(monkeypatch):
    calls = []
    monkeypatch.setattr(ai_service, "_chat_json", _chat_fake([
        {"line": "Writing in my journal is honestly the very last thing I want to do."},
        {"line": "Journaling is the last thing I want."},
    ], calls))
    line = asyncio.run(ai_service.rewrite_spoken_line(
        {}, None, FIRST_LINE, "middle", hook_line=HOOK, script=SCRIPT, max_chars=40))
    assert line == "Journaling is the last thing I want."
    assert len(line) <= 40
    assert len(calls) == 2
    assert "CORRECTION" in calls[1]["prompt"]
    assert "40" in calls[1]["prompt"]


def test_middle_rewrite_lands_after_two_overruns(monkeypatch):
    # ADR 0304: three attempts, and the budget names an aim inside
    # the limit — a live remake-class failure on the old two-attempt
    # loop is what the founder ordered fixed.
    calls = []
    monkeypatch.setattr(ai_service, "_chat_json", _chat_fake([
        {"line": "Writing in my journal is honestly the very last thing I want to do."},
        {"line": "Writing in my journal is honestly the very last thing I want to do."},
        {"line": "Journaling is the last thing I want."},
    ], calls))
    line = asyncio.run(ai_service.rewrite_spoken_line(
        {}, None, FIRST_LINE, "middle", hook_line=HOOK, script=SCRIPT, max_chars=40))
    assert line == "Journaling is the last thing I want."
    assert len(calls) == 3
    assert "Aim for about 35" in calls[0]["prompt"]


def test_hook_rewrite_lands_after_two_overruns(monkeypatch):
    # ADR 0304, the hook surface of the same fix (rewrite_hook_line).
    calls = []
    long_line = "word " * 14 + "end."
    monkeypatch.setattr(ai_service, "_chat_json", _chat_fake([
        {"hook_line": long_line},
        {"hook_line": long_line},
        {"hook_line": "Typing feels impossible when my head is this loud."},
    ], calls))
    line = asyncio.run(ai_service.rewrite_hook_line(
        {}, None, "I don't want to type anything", max_chars=60))
    assert line == "Typing feels impossible when my head is this loud."
    assert len(calls) == 3
    assert "Aim for about 55" in calls[0]["prompt"]


def test_middle_rewrite_refuses_a_persistent_overrun(monkeypatch):
    monkeypatch.setattr(
        ai_service, "_chat_json",
        AsyncMock(return_value={"line": "Writing in my journal is the very last thing I want to do at night."}),
    )
    with pytest.raises(RuntimeError, match="running long"):
        asyncio.run(ai_service.rewrite_spoken_line(
            {}, None, FIRST_LINE, "middle", hook_line=HOOK, script=SCRIPT, max_chars=40))


def test_middle_rewrite_unchanged_reply_raises(monkeypatch):
    monkeypatch.setattr(
        ai_service, "_chat_json",
        AsyncMock(return_value={"line": FIRST_LINE}),
    )
    with pytest.raises(RuntimeError, match="unchanged"):
        asyncio.run(ai_service.rewrite_spoken_line(
            {}, None, FIRST_LINE, "middle", hook_line=HOOK, script=SCRIPT))


def test_hook_role_delegates_to_the_hook_rewrite(monkeypatch):
    async def fake_hook(profile, angle, hook_line, objective="", **kwargs):
        return "A sharper hook."
    monkeypatch.setattr(ai_service, "rewrite_hook_line", fake_hook)
    line = asyncio.run(ai_service.rewrite_spoken_line({}, None, "A dull hook.", "hook"))
    assert line == "A sharper hook."


# ------------------------------------------------- the Nov 12 screenshot
#
# Kasra's Review step: the script body sat over its ceiling, and every
# clearer-line click — the hook and both script sentences — came back with
# the one generic failure. Three defects compounded. The room the endpoint
# leaves a line did not credit the line's own length, so a rewrite shorter
# than the line it replaced was refused as running long. An unchanged
# reply (the current hook handed back in quotes) raised with no correction
# retry, though question and length failures got one. And the endpoint
# flattened every failure into the same sentence, so the reason the
# service had already named never reached the founder.
#
# The room rule itself was superseded by ADR 0130: the own-length credit
# is gone, a line is handed only its share of the set length, and the
# canned replies below fit those shares (the stored project measures
# the middle at nine seconds — a 135 ceiling, not the 150 the original
# fixture comment claimed; the credit had masked the difference).

SHOT_HOOK = "Mood flipped again halfway down this path today."
SHOT_S1 = (
    "It turns at one, after I eat lunch at my desk most days, and "
    "I keep thinking that flipped mood is not random."
)
SHOT_S2 = "I still don't know what sets that flip off."
SHOT_SCRIPT = SHOT_S1 + " " + SHOT_S2
# Clearer replies a real provider gives: each shorter than the line it
# replaces, the softener gone — and each inside its line's share of the
# (ADR 0377: the clearer replies no longer name the desk — the gate
# refuses a named place outright now, so a "clearer" line carrying one
# could never be accepted; the stored script keeps its place, as the
# flawed input the clicks exist to fix.)
# set length (91 and 25 against the 135 ceiling the stored seconds
# yield; the hook inside its 60). They used to sit a few characters
# over the shares the old formula left and were accepted under the
# own-length credit; ADR 0130's length rule removed the credit, so the
# replies themselves had to learn to fit.
SHOT_S1_CLEARER = "It turns at one, after lunch, and I notice the flipped mood is not random."
SHOT_S2_CLEARER = "Unsure what flips it."
SHOT_HOOK_CLEARER = "My mood flips at one daily, right after lunch."


def _shot_project(api):
    from models import (
        ApproveAppProfileRequest, BrandProfileCreateRequest,
        CreateStudioProjectRequest, UpdateStudioProjectRequest,
    )
    profile = _run(api.create_brand(payload=BrandProfileCreateRequest(
        brand_name="Voice Journal", app_category="Wellness",
        brand_description="Speak your journal entry instead of writing it.",
        core_features=["Voice entries"],
        usage_moments=["Winding down after work"],
        outcome_statements=[{
            "outcome": "Clearing the day's thoughts out loud",
            "who_feels_it": "people too tired to write",
            "from_feature": "Voice entries",
            "how_it_helps": "Talking replaces writing the entry",
        }],
    ), user_id=ANON))
    _run(api.approve_app_profile(
        profile_id=profile["id"], payload=ApproveAppProfileRequest(), user_id=ANON))
    project = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
        brand_profile_id=profile["id"]), user_id=ANON))
    # The screenshot's shape, written in one update: a 3-second hook in a
    # 13-second piece (the stored middle measures nine seconds — a
    # 135-character ceiling), and the body is 153 — over it.
    _run(api.update_studio_project(
        project["id"],
        UpdateStudioProjectRequest(
            hook_line=SHOT_HOOK, script=SHOT_SCRIPT,
            hook_seconds=3, duration_seconds=13),
        ANON,
    ))
    return _run(api.get_studio_project(project["id"], ANON))


def test_over_ceiling_body_hands_a_line_only_its_share(api, monkeypatch):
    from models import RewriteLineRequest
    project = _shot_project(api)
    calls = []
    monkeypatch.setattr(api.ai_service, "rewrite_spoken_line", _fake(calls))
    for line in (SHOT_S1, SHOT_S2):
        _run(api.suggest_line_rewrite(
            project["id"],
            RewriteLineRequest(
                line=line, role="middle", hook_line=SHOT_HOOK, script=SHOT_SCRIPT),
            ANON))
    # The room a line is handed is its share of the set length — the
    # ceiling minus what the rest of the script uses (ADR 0130). An
    # earlier rule credited the line's own length on top, so a
    # suggestion could be accepted at the length of a line that was
    # itself over its share; the founder's length rule removed the
    # credit, because an over-length line overlaps when rendered.
    ceiling = spoken_targets(
        project.get("hook_seconds") or 3, project.get("duration_seconds") or 15,
    )["script"]["ceiling"]
    assert [c["max_chars"] for c in calls] == [
        ceiling - (len(SHOT_SCRIPT) - len(SHOT_S1)),
        ceiling - (len(SHOT_SCRIPT) - len(SHOT_S2)),
    ]


def test_the_screenshot_clicks_all_succeed(api, monkeypatch):
    from models import RewriteLineRequest
    project = _shot_project(api)
    queues = {
        # The provider first hands the current hook back in quotes; the
        # correction retry is what wins the clearer line.
        "Hook rewrite": [
            {"hook_line": f'"{SHOT_HOOK}"'},
            {"hook_line": SHOT_HOOK_CLEARER},
        ],
        "Line rewrite": [
            {"line": SHOT_S1_CLEARER},
            {"line": SHOT_S2_CLEARER},
        ],
    }

    async def fake_chat(**kwargs):
        return queues[kwargs["context"]].pop(0)
    monkeypatch.setattr(ai_service, "_chat_json", fake_chat)
    hook = _run(api.suggest_line_rewrite(
        project["id"], RewriteLineRequest(line=SHOT_HOOK, role="hook"), ANON))
    assert hook["line"] == SHOT_HOOK_CLEARER
    first = _run(api.suggest_line_rewrite(
        project["id"],
        RewriteLineRequest(
            line=SHOT_S1, role="middle", hook_line=SHOT_HOOK, script=SHOT_SCRIPT),
        ANON))
    assert first["line"] == SHOT_S1_CLEARER
    second = _run(api.suggest_line_rewrite(
        project["id"],
        RewriteLineRequest(
            line=SHOT_S2, role="middle", hook_line=SHOT_HOOK, script=SHOT_SCRIPT),
        ANON))
    assert second["line"] == SHOT_S2_CLEARER
    # Suggestions still never save themselves.
    stored = _run(api.get_studio_project(project["id"], ANON))
    assert stored["script"] == SHOT_SCRIPT
    assert stored["hook_line"] == SHOT_HOOK


def test_a_refusal_reason_reaches_the_founder(api, monkeypatch):
    from models import RewriteLineRequest
    project = _project(api)
    reason = (
        "The rewrite kept running long — past the characters this line's "
        "seconds hold; try again, or edit the line yourself."
    )

    async def refuse(*args, **kwargs):
        raise ai_service.RewriteRefusal(reason)
    monkeypatch.setattr(api.ai_service, "rewrite_spoken_line", refuse)
    with pytest.raises(HTTPException) as err:
        _run(api.suggest_line_rewrite(
            project["id"], RewriteLineRequest(line=FIRST_LINE, role="middle"), ANON))
    # The service named why no clearer line exists; the founder sees that
    # reason, not the generic sentence kept for provider failures.
    assert err.value.status_code == 422
    assert err.value.detail == reason


def test_a_provider_failure_keeps_the_generic_line(api, monkeypatch):
    from models import RewriteLineRequest
    project = _project(api)

    async def boom(*args, **kwargs):
        raise RuntimeError("Line rewrite did not return valid JSON")
    monkeypatch.setattr(api.ai_service, "rewrite_spoken_line", boom)
    with pytest.raises(HTTPException) as err:
        _run(api.suggest_line_rewrite(
            project["id"], RewriteLineRequest(line=FIRST_LINE, role="middle"), ANON))
    assert err.value.status_code == 502
    assert err.value.detail == (
        "Couldn't write a clearer line just now. "
        "Try again, or edit the line yourself."
    )


def test_middle_rewrite_corrects_an_unchanged_reply(monkeypatch):
    calls = []
    monkeypatch.setattr(ai_service, "_chat_json", _chat_fake([
        {"line": FIRST_LINE},
        {"line": CLEARER},
    ], calls))
    line = asyncio.run(ai_service.rewrite_spoken_line(
        {}, None, FIRST_LINE, "middle", hook_line=HOOK, script=SCRIPT))
    assert line == CLEARER
    assert len(calls) == 2
    assert "CORRECTION" in calls[1]["prompt"]
    assert "unchanged" in calls[1]["prompt"]


def test_middle_rewrite_refuses_a_persistent_echo(monkeypatch):
    monkeypatch.setattr(
        ai_service, "_chat_json",
        AsyncMock(return_value={"line": FIRST_LINE}),
    )
    with pytest.raises(ai_service.RewriteRefusal, match="unchanged"):
        asyncio.run(ai_service.rewrite_spoken_line(
            {}, None, FIRST_LINE, "middle", hook_line=HOOK, script=SCRIPT))


def test_middle_rewrite_prompt_cuts_softeners(monkeypatch):
    calls = []
    monkeypatch.setattr(ai_service, "_chat_json", _chat_fake([{"line": CLEARER}], calls))
    asyncio.run(ai_service.rewrite_spoken_line(
        {}, None, FIRST_LINE, "middle", hook_line=HOOK, script=SCRIPT))
    prompt = calls[0]["prompt"]
    assert "One idea per sentence" in prompt
    assert "cut softeners" in prompt
    assert "I keep thinking" in prompt


# ------------------------------------------- the Nov 13 generic failures
#
# All three clearer-line clicks failed live AGAIN, this time on lines the
# Nov 12 fixes already handled, with the same flat sentence. The classes
# below are every way the rewrite path can die, pinned one by one: the
# token budget a Max-reasoning model truncates against, and the endpoint
# messages, which must name the class instead of flattening all of them
# into "Couldn't write a clearer line just now."


class _BudgetResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


class _BudgetRecorder:
    """A provider whose thought tokens eat the completion budget.

    The shipped text model reasons at Max and bills that reasoning
    against max_tokens (see the note at the top of ai_service.py), so a
    small budget comes back as empty content with finish_reason=length
    even though the visible answer is one short line. This recorder
    plays exactly that: below the threshold every reply truncates;
    above it the line comes back whole.

    The threshold started at 1000, between the 800 retry of the 400 era
    and the 1500 fix. The demand grew again: at 1500 the hook rewrite
    still truncated live, and its doubled 3000 retry with it (the typed
    truncation message reached the founder — ADR 0129), so the gate now
    sits between that 3000 and the raised budget.
    """

    THRESHOLD = 4000

    def __init__(self):
        self.payloads = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def post(self, url, headers=None, json=None):
        self.payloads.append(json)
        if (json or {}).get("max_tokens", 0) < self.THRESHOLD:
            return _BudgetResponse({"choices": [{
                "finish_reason": "length", "message": {"content": ""}}]})
        return _BudgetResponse({"choices": [{
            "finish_reason": "stop",
            "message": {"content": (
                '{"line": "Writing in my journal is the last thing '
                'I want at night.", "hook_line": "I don\'t want to '
                'write in my journal today."}'
            )},
        }]})


def _patch_budget_provider(monkeypatch):
    rec = _BudgetRecorder()
    monkeypatch.setattr(ai_service.httpx, "AsyncClient", lambda *a, **k: rec)
    monkeypatch.setattr(ai_service, "OPENROUTER_API_KEY", "test")
    return rec


def test_middle_rewrite_survives_a_reasoning_sized_budget(monkeypatch):
    rec = _patch_budget_provider(monkeypatch)
    line = asyncio.run(ai_service.rewrite_spoken_line(
        {}, None, FIRST_LINE, "middle", hook_line=HOOK, script=SCRIPT))
    assert line == CLEARER
    # The first attempt's budget already clears the truncation threshold:
    # every earlier budget — 400, 800, 1500 and the 3000 retry — came
    # back empty or cut off.
    assert rec.payloads[0]["max_tokens"] >= _BudgetRecorder.THRESHOLD
    assert len(rec.payloads) == 1


def test_hook_rewrite_survives_a_reasoning_sized_budget(monkeypatch):
    rec = _patch_budget_provider(monkeypatch)
    line = asyncio.run(ai_service.rewrite_hook_line(
        {}, None, "Typing is the last thing I want"))
    assert line == "I don't want to write in my journal today."
    assert rec.payloads[0]["max_tokens"] >= _BudgetRecorder.THRESHOLD
    assert len(rec.payloads) == 1


def test_rewrite_budget_constant_keeps_reasoning_headroom():
    # ADR 0129: pin the number itself, not just the gate behavior — a
    # future tidy-up that shrinks the constant back under the largest
    # budget observed to truncate for this family (3000, the doubled
    # retry of the 1500 era) must fail here, not in production.
    assert ai_service.REWRITE_MAX_TOKENS >= 6000


def _raise(exc):
    async def boom(*args, **kwargs):
        raise exc
    return boom


def test_a_truncated_rewrite_names_the_cutoff(api, monkeypatch):
    from models import RewriteLineRequest
    project = _project(api)
    monkeypatch.setattr(
        api.ai_service, "rewrite_spoken_line",
        _raise(ai_service.TruncatedResponse("Line rewrite was cut off")))
    with pytest.raises(HTTPException) as err:
        _run(api.suggest_line_rewrite(
            project["id"], RewriteLineRequest(line=FIRST_LINE, role="middle"), ANON))
    assert err.value.status_code == 502
    assert "cut off" in err.value.detail
    assert "Try again" in err.value.detail


def test_a_declined_rewrite_names_the_refusal(api, monkeypatch):
    from models import RewriteLineRequest
    project = _project(api)
    monkeypatch.setattr(
        api.ai_service, "rewrite_spoken_line",
        _raise(ai_service.ModelRefusal("Line rewrite was refused")))
    with pytest.raises(HTTPException) as err:
        _run(api.suggest_line_rewrite(
            project["id"], RewriteLineRequest(line=FIRST_LINE, role="middle"), ANON))
    assert err.value.status_code == 502
    assert "declined" in err.value.detail


def test_an_unusable_reply_names_the_shape(api, monkeypatch):
    from models import RewriteLineRequest
    project = _project(api)
    monkeypatch.setattr(
        api.ai_service, "rewrite_spoken_line",
        _raise(ai_service.UnusableResponse("Line rewrite did not return valid JSON")))
    with pytest.raises(HTTPException) as err:
        _run(api.suggest_line_rewrite(
            project["id"], RewriteLineRequest(line=FIRST_LINE, role="middle"), ANON))
    assert err.value.status_code == 502
    assert "couldn't be used" in err.value.detail
    # The parse class no longer hides behind the flat generic sentence.
    assert err.value.detail != (
        "Couldn't write a clearer line just now. "
        "Try again, or edit the line yourself."
    )


def test_a_slow_rewrite_names_the_wait(api, monkeypatch):
    import httpx
    from models import RewriteLineRequest
    project = _project(api)
    request = httpx.Request("POST", "https://openrouter.example/chat")
    monkeypatch.setattr(
        api.ai_service, "rewrite_spoken_line",
        _raise(httpx.TimeoutException("read timed out", request=request)))
    with pytest.raises(HTTPException) as err:
        _run(api.suggest_line_rewrite(
            project["id"], RewriteLineRequest(line=FIRST_LINE, role="middle"), ANON))
    assert err.value.status_code == 502
    assert "too long" in err.value.detail


def test_a_busy_provider_names_the_throttle(api, monkeypatch):
    import httpx
    from models import RewriteLineRequest
    project = _project(api)
    request = httpx.Request("POST", "https://openrouter.example/chat")
    response = httpx.Response(429, request=request)
    monkeypatch.setattr(
        api.ai_service, "rewrite_spoken_line",
        _raise(httpx.HTTPStatusError("429", request=request, response=response)))
    with pytest.raises(HTTPException) as err:
        _run(api.suggest_line_rewrite(
            project["id"], RewriteLineRequest(line=FIRST_LINE, role="middle"), ANON))
    assert err.value.status_code == 502
    assert "busy" in err.value.detail


def test_a_truly_unknown_failure_keeps_the_generic_line(api, monkeypatch):
    from models import RewriteLineRequest
    project = _project(api)
    monkeypatch.setattr(
        api.ai_service, "rewrite_spoken_line",
        _raise(ValueError("an unclassified surprise")))
    with pytest.raises(HTTPException) as err:
        _run(api.suggest_line_rewrite(
            project["id"], RewriteLineRequest(line=FIRST_LINE, role="middle"), ANON))
    # The flat sentence survives for exactly one class: a failure nobody
    # classified. Its cause is in the server log and the model-call
    # ledger, not hidden — it just has no honest name to give the founder.
    assert err.value.status_code == 502
    assert err.value.detail == (
        "Couldn't write a clearer line just now. "
        "Try again, or edit the line yourself."
    )


# --------------------------------------------- the whole-script remake
#
# ADR 0205: the per-sentence buttons in Review are replaced by one
# remake of the whole script. The endpoint grows a third role, "script":
# the payload's line is the entire current script, one model call
# rewrites the whole spoken story, and the suggestion is bounded by the
# script's full set-length ceiling (ADR 0130's rule at the scale of the
# whole middle) — never by a per-line share, and never refused for lack
# of room: when the current script already runs past its ceiling, a
# shorter compliant remake is exactly the fix being asked for.

REMADE_SCRIPT = (
    "Writing in my journal is the last thing I want at night. "
    "My head stays loud from the whole day. "
    "Saying it out loud is the only way it quiets down."
)


def test_script_suggestion_remakes_the_whole_script_and_saves_nothing(api, monkeypatch):
    from models import RewriteLineRequest
    project = _project(api)
    calls = []
    monkeypatch.setattr(api.ai_service, "rewrite_spoken_line", _fake(calls, REMADE_SCRIPT))
    out = _run(api.suggest_line_rewrite(
        project["id"], RewriteLineRequest(line=SCRIPT, role="script"), ANON))
    assert out == {"line": REMADE_SCRIPT, "original": SCRIPT, "role": "script"}
    assert calls[0]["line"] == SCRIPT
    assert calls[0]["role"] == "script"
    assert calls[0]["hook_line"] == HOOK
    assert calls[0]["script"] == SCRIPT
    # The budget handed to the remake is the script's FULL set-length
    # ceiling — the whole middle's seconds — not a per-line share of it.
    ceiling = spoken_targets(
        project.get("hook_seconds") or 3, project.get("duration_seconds") or 15,
    )["script"]["ceiling"]
    assert calls[0]["max_chars"] == ceiling
    stored = _run(api.get_studio_project(project["id"], ANON))
    assert stored["script"] == SCRIPT
    assert stored["hook_line"] == HOOK


def test_script_role_falls_back_to_the_saved_script(api, monkeypatch):
    from models import RewriteLineRequest
    project = _project(api)
    calls = []
    monkeypatch.setattr(api.ai_service, "rewrite_spoken_line", _fake(calls, REMADE_SCRIPT))
    out = _run(api.suggest_line_rewrite(
        project["id"], RewriteLineRequest(role="script"), ANON))
    assert out == {"line": REMADE_SCRIPT, "original": SCRIPT, "role": "script"}
    assert calls[0]["line"] == SCRIPT


def test_script_role_rewrites_a_script_already_past_its_ceiling(api, monkeypatch):
    from models import RewriteLineRequest
    # The middle role refuses this project outright — the rest of the
    # script leaves no line any room ("shorten it first"). The script
    # role must not: the over-ceiling script is the thing being fixed,
    # and the remake is handed the full ceiling to come back under it.
    project = _project(api, script="word " * 400)
    calls = []
    monkeypatch.setattr(api.ai_service, "rewrite_spoken_line", _fake(calls, REMADE_SCRIPT))
    out = _run(api.suggest_line_rewrite(
        project["id"], RewriteLineRequest(line=project["script"], role="script"), ANON))
    assert out["line"] == REMADE_SCRIPT
    assert out["role"] == "script"
    assert len(calls) == 1
    ceiling = spoken_targets(
        project.get("hook_seconds") or 3, project.get("duration_seconds") or 15,
    )["script"]["ceiling"]
    assert calls[0]["max_chars"] == ceiling


def test_script_rewrite_returns_every_sentence_of_the_reply(monkeypatch):
    calls = []
    monkeypatch.setattr(ai_service, "_chat_json", _chat_fake([{"line": REMADE_SCRIPT}], calls))
    line = asyncio.run(ai_service.rewrite_spoken_line(
        {}, None, SCRIPT, "script", hook_line=HOOK, script=SCRIPT))
    # The whole multi-sentence script comes back — the remake is never
    # cut down to its first sentence the way a one-line rewrite is read.
    assert line == REMADE_SCRIPT
    assert calls[0]["context"] == "Script rewrite"
    prompt = calls[0]["prompt"]
    assert f"HOOK: {HOOK}" in prompt
    assert f"CURRENT SCRIPT: {SCRIPT}" in prompt
    assert "Rewrite the CURRENT SCRIPT whole" in prompt
    # Kasra's named requirement for the remake: it opens on the moment
    # itself — the scene, in the moment — with no preamble before it.
    assert "opens on the moment" in prompt
    assert "never asks one" in prompt


def test_script_rewrite_corrects_a_question_reply(monkeypatch):
    calls = []
    monkeypatch.setattr(ai_service, "_chat_json", _chat_fake([
        {"line": "Why does my head stay loud the whole day?"},
        {"line": REMADE_SCRIPT},
    ], calls))
    line = asyncio.run(ai_service.rewrite_spoken_line(
        {}, None, SCRIPT, "script", hook_line=HOOK, script=SCRIPT))
    assert line == REMADE_SCRIPT
    # Two generation calls, then the shift check on the accepted remake (its
    # fake queue is empty, so the judge cannot speak and the script stands).
    assert len(calls) == 3
    assert "CORRECTION" in calls[1]["prompt"]
    assert "never asks one" in calls[1]["prompt"]
    assert calls[2]["context"] == "Script shift check"


def test_script_rewrite_keeps_the_whole_scripts_budget(monkeypatch):
    calls = []
    monkeypatch.setattr(ai_service, "_chat_json", _chat_fake([
        {"line": REMADE_SCRIPT},
        {"line": "My head stays loud all day. Saying it helps."},
    ], calls))
    line = asyncio.run(ai_service.rewrite_spoken_line(
        {}, None, SCRIPT, "script", hook_line=HOOK, script=SCRIPT, max_chars=60))
    assert line == "My head stays loud all day. Saying it helps."
    assert len(line) <= 60
    # Two generation calls, then the shift check on the accepted remake (its
    # fake queue is empty, so the judge cannot speak and the script stands).
    assert len(calls) == 3
    assert "CORRECTION" in calls[1]["prompt"]
    assert "script's seconds hold 60" in calls[1]["prompt"]
    assert calls[2]["context"] == "Script shift check"


def test_script_rewrite_refuses_a_persistent_overrun(monkeypatch):
    monkeypatch.setattr(
        ai_service, "_chat_json",
        AsyncMock(return_value={"line": REMADE_SCRIPT}),
    )
    with pytest.raises(RuntimeError, match="running long"):
        asyncio.run(ai_service.rewrite_spoken_line(
            {}, None, SCRIPT, "script", hook_line=HOOK, script=SCRIPT, max_chars=60))


def test_script_rewrite_unchanged_reply_raises(monkeypatch):
    monkeypatch.setattr(
        ai_service, "_chat_json",
        AsyncMock(return_value={"line": SCRIPT}),
    )
    with pytest.raises(RuntimeError, match="unchanged"):
        asyncio.run(ai_service.rewrite_spoken_line(
            {}, None, SCRIPT, "script", hook_line=HOOK, script=SCRIPT))


# ------------------------------------------------- the finished-sentence gate
#
# ADR 0231: the plan's editorial loop has always refused a draft whose
# sentence is unfinished; the suggestion surfaces checked length, echo
# and question shape only, so a reply squeezed against its ceiling
# kept its start, dropped its tail, and passed. The gate now runs on
# every surface: a fragment gets one correction naming the defect,
# then the surface's loud refusal — never a silent pass.


def test_middle_rewrite_corrects_a_fragment_reply(monkeypatch):
    calls = []
    monkeypatch.setattr(ai_service, "_chat_json", _chat_fake([
        {"line": "It turns at one, after lunch and"},
        {"line": "It turns at one, right after lunch."},
    ], calls))
    line = asyncio.run(ai_service.rewrite_spoken_line(
        {}, None, FIRST_LINE, "middle", hook_line=HOOK, script=SCRIPT))
    assert line == "It turns at one, right after lunch."
    assert len(calls) == 2
    assert "CORRECTION" in calls[1]["prompt"]
    assert "unfinished" in calls[1]["prompt"]


def test_middle_rewrite_refuses_a_persistent_fragment(monkeypatch):
    monkeypatch.setattr(
        ai_service, "_chat_json",
        AsyncMock(return_value={"line": "It turns at one, after lunch at my desk and"}),
    )
    with pytest.raises(RuntimeError, match="unfinished"):
        asyncio.run(ai_service.rewrite_spoken_line(
            {}, None, FIRST_LINE, "middle", hook_line=HOOK, script=SCRIPT))


def test_script_rewrite_corrects_a_fragment_reply(monkeypatch):
    calls = []
    monkeypatch.setattr(ai_service, "_chat_json", _chat_fake([
        {"line": "My head stays loud from the whole day and I"},
        {"line": REMADE_SCRIPT},
    ], calls))
    line = asyncio.run(ai_service.rewrite_spoken_line(
        {}, None, SCRIPT, "script", hook_line=HOOK, script=SCRIPT))
    assert line == REMADE_SCRIPT
    # Two generation calls, then the shift check on the accepted remake (its
    # fake queue is empty, so the judge cannot speak and the script stands).
    assert len(calls) == 3
    assert "CORRECTION" in calls[1]["prompt"]
    assert "unfinished" in calls[1]["prompt"]
    assert calls[2]["context"] == "Script shift check"


def test_script_rewrite_refuses_a_persistent_fragment(monkeypatch):
    monkeypatch.setattr(
        ai_service, "_chat_json",
        AsyncMock(return_value={"line": "My head stays loud from the whole day and I"}),
    )
    with pytest.raises(RuntimeError, match="unfinished"):
        asyncio.run(ai_service.rewrite_spoken_line(
            {}, None, SCRIPT, "script", hook_line=HOOK, script=SCRIPT))
