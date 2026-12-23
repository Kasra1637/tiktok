"""
Tests for the JSON-call failure modes that produced
"Video strategy did not return valid JSON" in production.

The bug: generate_video_strategy asked for the largest JSON schema in the
codebase (~45 values across five nested objects) with a 4000-token budget on
a thinking model whose thought tokens are drawn from the same completion
budget. The reply was cut off mid-object, and the truncated
JSON failed the parser in exactly the same way as a model that wrapped its
answer in prose, so the only clue was "did not return valid JSON" and the real
cause — a too-small budget — went unquestioned.

These pin: truncation is detected and named as such, the retry actually grows
the budget, a formatting slip is retried with a stricter instruction, and a
truncation is never reported as a JSON-formatting problem.
"""
import asyncio
import importlib
import json
import os
import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))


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


class _Recorder:
    """Stands in for httpx.AsyncClient and records the payloads it is given."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.payloads = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def post(self, url, headers=None, json=None):
        self.payloads.append(json)
        payload = self.responses[min(len(self.payloads) - 1, len(self.responses) - 1)]
        if isinstance(payload, _Response):
            return payload
        return _Response(payload)


def _completion(content, finish_reason="stop"):
    return {"choices": [{"finish_reason": finish_reason,
                         "message": {"content": content}}]}


def _patch_client(monkeypatch, responses):
    import ai_service
    rec = _Recorder(responses)
    monkeypatch.setattr(ai_service.httpx, "AsyncClient", lambda *a, **k: rec)
    monkeypatch.setattr(ai_service, "OPENROUTER_API_KEY", "test")
    return rec


class _GetRecorder:
    """Stands in for httpx.AsyncClient for the capability lookup (GET only)."""

    def __init__(self, payload, status=200):
        self._payload = payload
        self._status = status
        self.urls = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def get(self, url):
        self.urls.append(url)
        return _Response(self._payload, status=self._status)


class TestChatJson:
    def test_a_clean_object_parses_on_the_first_attempt(self, monkeypatch):
        import ai_service
        rec = _patch_client(monkeypatch, [_completion('{"hook_line": "Hi"}')])
        result = _run(ai_service._chat_json("sys", "prompt", "Ctx"))
        assert result == {"hook_line": "Hi"}
        assert len(rec.payloads) == 1, "a good reply must not cost a retry"

    def test_fences_and_trailing_prose_are_tolerated(self, monkeypatch):
        import ai_service
        body = 'Sure!\n```json\n{"a": 1, "b": {"c": 2}}\n```\nHope that helps.'
        _patch_client(monkeypatch, [_completion(body)])
        assert _run(ai_service._chat_json("sys", "prompt", "Ctx")) == {"a": 1, "b": {"c": 2}}

    def test_truncation_raises_truncated_not_a_json_error(self, monkeypatch):
        """
        The distinction that was missing. A cut-off reply is a length problem;
        reporting it as "did not return valid JSON" sends you hunting for a
        formatting bug that does not exist.
        """
        import ai_service
        half = '{"hook_line": "It was always this one tap", "character": {"appearance": "a n'
        # Both attempts truncated: the budget is genuinely too small.
        _patch_client(monkeypatch, [_completion(half, finish_reason="length")])
        with pytest.raises(ai_service.TruncatedResponse) as err:
            _run(ai_service._chat_json("sys", "prompt", "Ctx", max_tokens=8192))
        assert "cut off" in str(err.value)
        assert "valid JSON" not in str(err.value)

    def test_the_retry_actually_grows_the_budget(self, monkeypatch):
        """
        Repeating a truncated request at the same size truncates identically,
        so the retry must differ. This asserts the number, not just the count.
        """
        import ai_service
        half = '{"hook_line": "abc'
        rec = _patch_client(
            monkeypatch, [_completion(half, finish_reason="length")])
        with pytest.raises(ai_service.TruncatedResponse):
            _run(ai_service._chat_json("sys", "prompt", "Ctx", max_tokens=8000))
        assert len(rec.payloads) == 2
        first, second = rec.payloads[0]["max_tokens"], rec.payloads[1]["max_tokens"]
        assert first == 8000
        assert second > first, f"retry budget {second} did not grow from {first}"
        # And the retry also asks for shorter values, since a bigger budget
        # alone is not a fix for an over-long schema.
        assert "under 25 words" in rec.payloads[1]["messages"][1]["content"]

    def test_truncation_recovers_when_the_bigger_budget_is_enough(self, monkeypatch):
        """The happy path for the fix: one retry turns a failure into a result."""
        import ai_service
        half = '{"hook_line": "It was always this one tap", "character": {"appear'
        rec = _patch_client(monkeypatch, [
            _completion(half, finish_reason="length"),
            _completion('{"hook_line": "It was always this one tap"}'),
        ])
        result = _run(ai_service._chat_json("sys", "prompt", "Ctx", max_tokens=8000))
        assert result["hook_line"] == "It was always this one tap"
        assert len(rec.payloads) == 2

    def test_a_prose_refusal_is_named_not_a_json_error(self, monkeypatch):
        """
        "I cannot help with that." has no braces at all — it is a refusal,
        not a formatting slip. Reporting it as "did not return valid JSON"
        used to send everyone hunting for a parser or budget problem while
        the model had simply declined the prompt.
        """
        import ai_service
        rec = _patch_client(monkeypatch, [_completion("I cannot help with that.")])
        with pytest.raises(ai_service.ModelRefusal) as err:
            _run(ai_service._chat_json("sys", "prompt", "Ctx"))
        # Retried once (temperature sometimes works), then named as a refusal.
        assert len(rec.payloads) == 2
        assert "prose" in str(err.value) or "declined" in str(err.value)
        assert "valid JSON" not in str(err.value)
        assert not isinstance(err.value, ai_service.TruncatedResponse)

    def test_malformed_json_with_braces_is_still_a_json_error(self, monkeypatch):
        """
        The counterpart: braces present but unparseable is genuinely a format
        problem, and must keep the JSON error rather than being renamed.
        """
        import ai_service
        rec = _patch_client(monkeypatch, [_completion('{"a": 1,')])
        with pytest.raises(RuntimeError) as err:
            _run(ai_service._chat_json("sys", "prompt", "Ctx", attempts=1))
        assert "valid JSON" in str(err.value)
        assert not isinstance(err.value, ai_service.ModelRefusal)

    def test_a_filtered_reply_names_the_finish_reason(self, monkeypatch):
        import ai_service
        rec = _patch_client(monkeypatch, [
            _completion("I can't help with that topic.", finish_reason="content_filter")])
        with pytest.raises(ai_service.ModelRefusal) as err:
            _run(ai_service._chat_json("sys", "prompt", "Ctx", attempts=1))
        assert "content_filter" in str(err.value)

    def test_literal_newlines_inside_strings_are_salvaged(self, monkeypatch):
        """
        The most common model formatting slip: a raw newline inside a string
        value. strict=False accepts it with zero semantic change, so this
        parses on the first attempt instead of costing a retry.
        """
        import ai_service
        rec = _patch_client(monkeypatch, [_completion('{"a": "line one\nline two"}')])
        assert _run(ai_service._chat_json("sys", "prompt", "Ctx")) == {"a": "line one\nline two"}
        assert len(rec.payloads) == 1

    def test_a_formatting_slip_recovers_on_retry(self, monkeypatch):
        import ai_service
        rec = _patch_client(monkeypatch, [
            _completion("Here you go:\n```json\n{'single': 'quotes'}\n```"),
            _completion('{"ok": true}'),
        ])
        assert _run(ai_service._chat_json("sys", "prompt", "Ctx")) == {"ok": True}
        assert len(rec.payloads) == 2
        assert "ONE complete JSON object" in rec.payloads[1]["messages"][1]["content"]

    def test_no_choices_is_its_own_error(self, monkeypatch):
        import ai_service
        _patch_client(monkeypatch, [{"id": "x"}])
        with pytest.raises(RuntimeError) as err:
            _run(ai_service._chat_json("sys", "prompt", "Ctx"))
        assert "no response" in str(err.value)

    def test_no_choices_recovers_on_retry(self, monkeypatch):
        # An empty-choices reply is a provider hiccup, not an answer: the
        # call already promises `attempts` tries, so a hiccup on the first
        # must not spend the whole call. Before the fix this raised on the
        # spot, and a one-line rewrite died on a transient empty reply.
        import ai_service
        rec = _patch_client(monkeypatch, [
            {"id": "x"},
            _completion('{"line": "A clearer line."}'),
        ])
        result = _run(ai_service._chat_json("sys", "prompt", "Ctx"))
        assert result == {"line": "A clearer line."}
        assert len(rec.payloads) == 2

    def test_an_unparseable_reply_is_an_unusable_response(self, monkeypatch):
        # The parse failure gets its own type so callers can tell "the
        # model answered in a shape we cannot use" from every other
        # RuntimeError, instead of pattern-matching the message.
        import ai_service
        _patch_client(monkeypatch, [
            _completion('{"line": "cut off mid-thought'),
            _completion('{"line": "cut off mid-thought'),
        ])
        with pytest.raises(ai_service.UnusableResponse) as err:
            _run(ai_service._chat_json("sys", "prompt", "Ctx"))
        assert "valid JSON" in str(err.value)

    def test_empty_content_names_the_finish_reason(self, monkeypatch):
        import ai_service
        _patch_client(monkeypatch, [
            _completion("", finish_reason="content_filter")])
        with pytest.raises(RuntimeError) as err:
            _run(ai_service._chat_json("sys", "prompt", "Ctx", attempts=1))
        assert "content_filter" in str(err.value)


class TestModelConfiguration:
    """
    The chat slugs are env-overridable so a model swap is a config change, the
    same way VIDEO_MODEL_DEFAULT already works for the video provider.
    """

    def test_a_missing_or_blank_var_falls_back_to_the_shipped_default(self, monkeypatch):
        import ai_service
        monkeypatch.delenv("AI_TEXT_MODEL", raising=False)
        assert ai_service._model_from_env("AI_TEXT_MODEL", "fallback/model") == "fallback/model"
        monkeypatch.setenv("AI_TEXT_MODEL", "   ")
        assert ai_service._model_from_env("AI_TEXT_MODEL", "fallback/model") == "fallback/model"

    def test_a_set_var_wins_over_the_default(self, monkeypatch):
        import ai_service
        monkeypatch.setenv("AI_VISION_MODEL", "vendor/other-model")
        assert ai_service._model_from_env("AI_VISION_MODEL", "fallback/model") == "vendor/other-model"


class TestTemperatureIsDataDriven:
    """
    Whether a model accepts a `temperature` field is read from OpenRouter's
    per-endpoint supported_parameters rather than guessed from the model family,
    so pointing the service at a new model needs no code change and no
    discovery-by-400. The prefix list is only the offline fallback.
    """

    def test_the_declaration_beats_the_offline_fallback(self, monkeypatch):
        import ai_service
        monkeypatch.setattr(ai_service, "_TEMPERATURE_SUPPORT", {})
        # A family the fallback omits, declared as accepting it.
        # (The shipped slug moved to Ember 1.1 on Dec 8 2026; this pin
        # names the shipped slug, as it did when it named Ember.)
        monkeypatch.setitem(
            ai_service._TEMPERATURE_SUPPORT, "meta/muse-ember-1.1", True)
        assert ai_service._temperature_param(
            "meta/muse-ember-1.1", 0.4) == {"temperature": 0.4}
        # A family the fallback sends to, declared as refusing it.
        monkeypatch.setitem(ai_service._TEMPERATURE_SUPPORT, "z-ai/glm-5.3-flash", False)
        assert ai_service._temperature_param("z-ai/glm-5.3-flash", 0.4) == {}

    def test_an_unknown_model_falls_back_to_the_prefix_list(self, monkeypatch):
        import ai_service
        monkeypatch.setattr(ai_service, "_TEMPERATURE_SUPPORT", {})
        assert ai_service.temperature_support("openai/gpt-5-mini") is None
        assert ai_service._temperature_param("openai/gpt-5-mini", 0.4) == {}
        assert ai_service._temperature_param("z-ai/glm-5.3-flash", 0.4) == {"temperature": 0.4}

    def test_the_lookup_reads_the_declared_parameters(self, monkeypatch):
        import ai_service
        monkeypatch.setattr(ai_service, "_TEMPERATURE_SUPPORT", {})
        rec = _GetRecorder({"data": {"endpoints": [
            {"supported_parameters": ["reasoning", "temperature"]},
            {"supported_parameters": ["reasoning", "temperature"]},
        ]}})
        monkeypatch.setattr(ai_service.httpx, "AsyncClient", lambda *a, **k: rec)
        out = _run(ai_service.refresh_temperature_support(["vendor/takes-temp"]))
        assert out["vendor/takes-temp"] is True
        assert rec.urls == [
            "https://openrouter.ai/api/v1/models/vendor/takes-temp/endpoints"]

    def test_one_endpoint_without_it_is_enough_to_omit(self, monkeypatch):
        """
        OpenRouter routes to one endpoint, so a partial listing is a coin flip.
        The conservative reading is the one that cannot 400.
        """
        import ai_service
        monkeypatch.setattr(ai_service, "_TEMPERATURE_SUPPORT", {})
        rec = _GetRecorder({"data": {"endpoints": [
            {"supported_parameters": ["temperature"]},
            {"supported_parameters": ["reasoning"]},
        ]}})
        monkeypatch.setattr(ai_service.httpx, "AsyncClient", lambda *a, **k: rec)
        out = _run(ai_service.refresh_temperature_support(["vendor/mixed"]))
        assert out["vendor/mixed"] is False

    def test_a_failed_lookup_keeps_the_fallback(self, monkeypatch):
        import ai_service
        monkeypatch.setattr(ai_service, "_TEMPERATURE_SUPPORT", {})
        rec = _GetRecorder({"error": "nope"}, status=500)
        monkeypatch.setattr(ai_service.httpx, "AsyncClient", lambda *a, **k: rec)
        out = _run(ai_service.refresh_temperature_support(["vendor/down"]))
        assert "vendor/down" not in out
        # ...and the offline fallback still answers.
        assert ai_service._temperature_param("vendor/down", 0.4) == {"temperature": 0.4}

    def test_a_lookup_that_raises_is_swallowed(self, monkeypatch):
        """The boot path must never be taken down by this lookup."""
        import ai_service
        monkeypatch.setattr(ai_service, "_TEMPERATURE_SUPPORT", {})

        def boom(*a, **k):
            raise RuntimeError("network down")

        monkeypatch.setattr(ai_service.httpx, "AsyncClient", boom)
        out = _run(ai_service.refresh_temperature_support(["vendor/boom"]))
        assert "vendor/boom" not in out


class TestChatModelRequestShape:
    """
    Muse Ember is restored on every chat flow (ADR 0310), after
    one day on GPT-6.2 Sol (ADR 0295) and one evening on Claude
    Sonnet 5.5 (ADR 0299). The consequences that travel with the
    model are pinned here rather than re-discovered as production
    400s:

    - temperature is sent ONLY where the endpoint declares it. Muse
      Ember declares temperature on its endpoints, so the field is
      sent for it; the offline fallback sends it too. _post_chat's
      retry stays as the net under both the declared data and the
      offline fallback;
    - reasoning_effort=medium (ADR 0297, kept through the restore)
      is sent for the shipped slug, and for no other slug;
    - max_tokens stays (OpenRouter maps it), and reasoning tokens are billed
      against the same budget, which the truncation retry already covers.

    Superseded in part on Dec 8 2026 (Kasra's order): the shipped
    slug is now Muse Ember 1.1's free listing
    (meta/muse-ember-1.1), successor to the meta/muse-ember
    these pins named until then. The request-shape consequences
    above carry over — 1.1 declares temperature and
    reasoning_effort like Ember did.
    """

    def test_chat_models_point_at_muse_ember(self):
        import ai_service
        assert ai_service.TEXT_MODEL == "meta/muse-ember-1.1"
        assert ai_service.VISION_MODEL == "meta/muse-ember-1.1"
        assert ai_service.ANGLE_MODEL == "meta/muse-ember-1.1"
        assert ai_service.DEFAULT_TEXT_MODEL == "meta/muse-ember-1.1"
        assert ai_service.DEFAULT_VISION_MODEL == "meta/muse-ember-1.1"
        assert ai_service.REASONING_EFFORT == "xhigh"

    def test_the_shipped_default_gets_temperature_and_medium(self, monkeypatch):
        """
        Muse Ember declares temperature on its endpoints, so the
        field is sent rather than spent discovering by 400 — and
        reasoning_effort=medium (ADR 0297) travels with every call
        to the shipped slug.
        """
        import ai_service
        rec = _patch_client(monkeypatch, [_completion('{"a": 1}')])
        assert _run(ai_service._chat_json("sys", "prompt", "Ctx")) == {"a": 1}
        assert rec.payloads[0]["model"] == "meta/muse-ember-1.1"
        assert rec.payloads[0]["temperature"] == 0.4
        assert rec.payloads[0]["reasoning_effort"] == "xhigh"

    def test_no_reasoning_effort_for_an_override_model(self, monkeypatch):
        """
        An effort level meant for the shipped model is not a parameter
        another model declared, so an env override changes the request
        shape with the slug.
        """
        import ai_service
        rec = _patch_client(monkeypatch, [_completion('{"a": 1}')])
        assert _run(ai_service._chat_json(
            "sys", "prompt", "Ctx", model="z-ai/glm-5.3-flash")) == {"a": 1}
        assert rec.payloads[0]["model"] == "z-ai/glm-5.3-flash"
        assert "reasoning_effort" not in rec.payloads[0]

    def test_an_explicit_temperature_reaches_a_model_that_takes_it(self, monkeypatch):
        import ai_service
        monkeypatch.setitem(
            ai_service._TEMPERATURE_SUPPORT, "meta/muse-ember-1.1", True)
        rec = _patch_client(monkeypatch, [_completion('{"a": 1}')])
        assert _run(ai_service._chat_json(
            "sys", "prompt", "Ctx", model="meta/muse-ember-1.1",
            temperature=0.5)) == {"a": 1}
        assert rec.payloads[0]["temperature"] == 0.5

    def test_chat_temperature_is_the_documented_default(self):
        import ai_service
        assert ai_service.CHAT_TEMPERATURE == 0.4

    def test_the_offline_fallback_omits_for_the_known_families(self, monkeypatch):
        import ai_service
        monkeypatch.setattr(ai_service, "_TEMPERATURE_SUPPORT", {})
        for slug in ("openai/gpt-5-mini", "openai/gpt-6-sol", "o3-mini"):
            assert ai_service._temperature_param(slug, 0.4) == {}, slug
        assert ai_service._temperature_param(
            "z-ai/glm-5.3-flash", 0.4) == {"temperature": 0.4}
        assert ai_service._temperature_param(
            "meta/muse-ember-1.1", 0.4) == {"temperature": 0.4}

    def test_a_refused_temperature_is_retried_without_it(self, monkeypatch):
        """
        The net under both the declared data and the offline fallback. If the
        provider refuses the field, the identical request goes again without it,
        so a wrong answer costs the field and never the call.
        """
        import ai_service
        monkeypatch.setitem(
            ai_service._TEMPERATURE_SUPPORT, "meta/muse-ember-1.1", True)
        refusal = _Response(
            {"error": {"message": "Unsupported value: temperature"}}, status=400)
        rec = _patch_client(monkeypatch, [refusal, _completion('{"a": 1}')])
        assert _run(ai_service._chat_json(
            "sys", "prompt", "Ctx", model="meta/muse-ember-1.1",
            temperature=0.4)) == {"a": 1}
        assert len(rec.payloads) == 2
        assert rec.payloads[0]["temperature"] == 0.4
        assert "temperature" not in rec.payloads[1]
        assert rec.payloads[1]["model"] == rec.payloads[0]["model"]

    def test_an_unrelated_400_is_not_retried(self, monkeypatch):
        """
        Only a refusal that NAMES temperature is worth a second
        request TO THE SAME MODEL. The one second request this 400
        does earn is the Ember 1.1 fallback (Kasra's confirmed
        condition, Dec 8 2026 — any 1.1 failure retries once on the
        previous Ember): it goes to meta/muse-ember with the
        temperature field intact, which is what proves it is the
        model fallback and not a temperature drop. (Until that
        order this pin asserted exactly one payload.)
        """
        import ai_service
        refusal = _Response({"error": {"message": "bad request"}}, status=400)
        rec = _patch_client(monkeypatch, [refusal])
        with pytest.raises(RuntimeError):
            _run(ai_service._chat_json("sys", "prompt", "Ctx", temperature=0.4, attempts=1))
        assert len(rec.payloads) == 2
        assert rec.payloads[0]["model"] == "meta/muse-ember-1.1"
        assert rec.payloads[1]["model"] == "meta/muse-ember"
        assert rec.payloads[1]["temperature"] == 0.4

    def test_no_response_format_without_a_schema(self, monkeypatch):
        import ai_service
        rec = _patch_client(monkeypatch, [_completion('{"a": 1}')])
        _run(ai_service._chat_json("sys", "prompt", "Ctx"))
        assert "response_format" not in rec.payloads[0]

    def test_response_format_carries_a_strict_schema(self, monkeypatch):
        import ai_service
        schema = {
            "type": "object",
            "properties": {"a": {"type": "string"}},
            "required": ["a"],
            "additionalProperties": False,
        }
        rec = _patch_client(monkeypatch, [_completion('{"a": "1"}')])
        _run(ai_service._chat_json("sys", "prompt", "Ctx", json_schema=schema))
        rf = rec.payloads[0]["response_format"]
        assert rf["type"] == "json_schema"
        assert rf["json_schema"]["strict"] is True
        assert rf["json_schema"]["schema"] == schema
        assert rf["json_schema"]["name"] == "ctx"

    def test_every_shipped_schema_is_strict(self):
        """
        Strict mode rejects any object whose properties are not all required
        with nothing else admitted. A helper walks every shipped schema the
        way the provider validates it, so a loose object cannot slip in with
        a new field and fail every call at request time.
        """
        import ai_service

        def check(node, path):
            if isinstance(node, dict) and node.get("type") == "object":
                props = node.get("properties", {})
                assert sorted(node.get("required", [])) == sorted(props), (
                    f"{path}: required must list every property"
                )
                assert node.get("additionalProperties") is False, (
                    f"{path}: additionalProperties must be false"
                )
                for key, sub in props.items():
                    check(sub, f"{path}.{key}")
            elif isinstance(node, dict) and node.get("type") == "array":
                check(node.get("items", {}), f"{path}[]")

        for name in (
            "APP_PROFILE_JSON_SCHEMA",
            "ANGLES_JSON_SCHEMA", "PLAN_JSON_SCHEMA", "STRATEGY_JSON_SCHEMA",
        ):
            check(getattr(ai_service, name), name)

    def test_direct_flows_send_response_format(self, monkeypatch):
        """
        The flows that post httpx directly (not through _chat_json) must
        still carry the envelope: app research, angles, plan.
        """
        import ai_service

        profile_keys = ai_service.REQUIRED_APP_PROFILE_KEYS
        list_keys = set(ai_service.APP_PROFILE_LIST_KEYS) | {
            "outcome_statements", "viewer_objections"}
        profile = {
            k: ([] if k in list_keys else "") for k in profile_keys}
        angle = {
            "kind": "problem_solution", "label": "L",
            "target_audience": "a", "user_problem": "p",
            "hook_promise": "h", "app_feature": "f",
            "desired_emotion": "e", "claims_to_respect": [],
        }
        plan = {
            "hook_line": "I couldn't get started.", "script": "One prompt helped me start writing. "
            "I stopped staring at the blank page, and the first line came easier than the whole morning had felt all week.",
            "beat_timeline": [
                {"start": 0, "end": 3, "label": "hook", "text": "t"},
                {"start": 3, "end": 20, "label": "middle", "text": "t"},
            ],
            "visual_direction": "v", "demo_brief": "d",
            "voice_direction": "vd", "sound_direction": "sd",
            "claims_used": [],
        }
        rec = _patch_client(monkeypatch, [
            _completion(json.dumps(profile)),
            _completion(json.dumps({"angles": [angle]})),
            _completion(json.dumps(plan)),
        ])
        _run(ai_service.analyze_app_profile({"app_store": "text"}))
        _run(ai_service.generate_content_angles({"brand_name": "B"}))
        _run(ai_service.generate_creative_plan(
            profile={"brand_name": "B"}, template={"name": "T"}))
        assert len(rec.payloads) == 8  # +1 hook candidates call (ADR 0130), +1 script-only craft correction at the 80 bar, +1 script shift check (Dec 1 2026), +1 angle title judgment on the settled set (Dec 3 2026), +1 script answer check (Dec 5 2026)
        for payload in rec.payloads:
            assert payload["response_format"]["type"] == "json_schema"
        # The direct flows (profile research, angles) keep the pinned
        # extra high level; the plan chain's writer calls — draft, hook
        # candidates, craft correction — run at extra high too since
        # ADR 0297 retired the one-level-under structure (ADR 0349).
        # The verdict-only calls in the run — the angle title
        # judgment and the script shift and answer checks — reason
        # at high since Kasra's Dec 14 2026 order (medium before,
        # his Dec 9 2026 call-budget order).
        assert [p["reasoning_effort"] for p in rec.payloads] == [
            "xhigh", "xhigh", "high", "xhigh", "xhigh", "xhigh", "high", "high"]


class TestEmber11FreeTierFallback:
    """
    The one bounded fallback (Kasra's order, Dec 8 2026, his
    confirmed condition in his words: "only if 1.1 ever failed use
    the old version"). Every call goes to Ember 1.1 FIRST, always.
    When a call to the 1.1 slug FAILS — a refusal, an error status
    of any kind, a rate-limit stop, or the request never landing
    at all — _post_chat retries that single call ONCE on the
    previous Ember (meta/muse-ember) with identical parameters and
    logs the fallback. If the retry fails too, its failure surfaces
    exactly as failures surface today. A successful 1.1 call never
    touches the old model; the old model is never a parallel route,
    never a preference, never a cost choice; and no other model's
    failure ever falls back. (The first build of this round gated
    the fallback to the free listing's 429 / no-endpoints shape
    only; Kasra's confirmed words widened it to any failure the
    same day, and these pins carry the wider condition.) The
    fallback stands even now that 1.1 rides the paid listing
    (Kasra's standing rule, reaffirmed Dec 12 2026).
    """

    def test_the_fallback_constant_is_the_previous_ember(self):
        import ai_service
        assert ai_service.EMBER_1_1_MODEL == "meta/muse-ember-1.1"
        assert ai_service.EMBER_FALLBACK_MODEL == "meta/muse-ember"

    def test_the_free_variant_string_appears_nowhere_in_the_backend(self):
        # Dec 12 2026 (Kasra's order): the writers ride the PAID
        # Ember 1.1 listing, so the free variant's id survives
        # nowhere in the backend — code, tests, fixtures, docs.
        # The string is built here, never written, so this pin
        # does not trip over its own text.
        import ai_service
        free_variant = ai_service.EMBER_1_1_MODEL + ":free"
        offenders = []
        for path in sorted(BACKEND_DIR.rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if free_variant in text:
                offenders.append(str(path.relative_to(BACKEND_DIR)))
        assert offenders == []

    def test_a_429_retries_once_on_the_previous_ember(self, monkeypatch, caplog):
        import logging
        import ai_service
        capped = _Response(
            {"error": {"code": 429, "message": "Rate limit exceeded"}}, status=429)
        rec = _patch_client(monkeypatch, [capped, _completion('{"a": 1}')])
        with caplog.at_level(logging.WARNING, logger="ai_service"):
            assert _run(ai_service._chat_json(
                "sys", "prompt", "Ctx")) == {"a": 1}
        assert len(rec.payloads) == 2
        assert rec.payloads[0]["model"] == "meta/muse-ember-1.1"
        # Identical parameters apart from the model itself.
        assert rec.payloads[1] == {
            **rec.payloads[0], "model": "meta/muse-ember"}
        assert "meta/muse-ember" in caplog.text
        assert "falling back" in caplog.text.lower() or \
            "fallback" in caplog.text.lower()

    def test_a_no_endpoints_404_retries_on_the_previous_ember(self, monkeypatch):
        import ai_service
        down = _Response(
            {"error": {"code": 404,
                       "message": "No endpoints found for meta/muse-ember-1.1"}},
            status=404)
        rec = _patch_client(monkeypatch, [down, _completion('{"a": 1}')])
        assert _run(ai_service._chat_json("sys", "prompt", "Ctx")) == {"a": 1}
        assert len(rec.payloads) == 2
        assert rec.payloads[1]["model"] == "meta/muse-ember"

    def test_a_second_429_is_not_retried_again(self, monkeypatch):
        import ai_service
        capped = _Response(
            {"error": {"code": 429, "message": "Rate limit exceeded"}}, status=429)
        rec = _patch_client(monkeypatch, [capped, capped])
        with pytest.raises(RuntimeError):
            _run(ai_service._chat_json(
                "sys", "prompt", "Ctx", attempts=1))
        assert len(rec.payloads) == 2

    def test_a_400_retries_once_on_the_previous_ember(self, monkeypatch):
        """Any failure falls back — a plain refusal included, not
        only the free listing's cap shape (Kasra's confirmed
        condition, Dec 8 2026, widening this round's first build,
        whose pin here said a 400 is not retried)."""
        import ai_service
        refusal = _Response({"error": {"message": "bad request"}}, status=400)
        rec = _patch_client(monkeypatch, [refusal, _completion('{"a": 1}')])
        assert _run(ai_service._chat_json(
            "sys", "prompt", "Ctx", attempts=1)) == {"a": 1}
        assert len(rec.payloads) == 2
        assert rec.payloads[1] == {
            **rec.payloads[0], "model": "meta/muse-ember"}

    def test_a_500_retries_once_on_the_previous_ember(self, monkeypatch):
        import ai_service
        boom = _Response({"error": {"message": "internal"}}, status=500)
        rec = _patch_client(monkeypatch, [boom, _completion('{"a": 1}')])
        assert _run(ai_service._chat_json(
            "sys", "prompt", "Ctx", attempts=1)) == {"a": 1}
        assert len(rec.payloads) == 2
        assert rec.payloads[1]["model"] == "meta/muse-ember"

    def test_a_failed_fallback_surfaces_the_error(self, monkeypatch):
        """The retry is the call's last word: when it fails too, the
        failure surfaces as failures do today — no third request."""
        import ai_service
        refusal = _Response({"error": {"message": "bad request"}}, status=400)
        rec = _patch_client(monkeypatch, [refusal, refusal])
        with pytest.raises(RuntimeError):
            _run(ai_service._chat_json(
                "sys", "prompt", "Ctx", attempts=1))
        assert len(rec.payloads) == 2
        assert rec.payloads[1]["model"] == "meta/muse-ember"

    def test_a_request_that_never_lands_retries_on_the_previous_ember(
            self, monkeypatch):
        """A transport failure is the call failing too: the request
        is retried once, addressed to the previous Ember."""
        import httpx
        import ai_service

        class FlakyClient:
            def __init__(self):
                self.payloads = []

            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return False

            async def post(self, url, headers=None, json=None):
                self.payloads.append(json)
                if len(self.payloads) == 1:
                    raise httpx.ConnectError("connection refused")
                return _Response(_completion('{"a": 1}'))

        client = FlakyClient()
        monkeypatch.setattr(
            ai_service.httpx, "AsyncClient", lambda *a, **k: client)
        monkeypatch.setattr(ai_service, "OPENROUTER_API_KEY", "test")
        assert _run(ai_service._chat_json(
            "sys", "prompt", "Ctx", attempts=1)) == {"a": 1}
        assert len(client.payloads) == 2
        assert client.payloads[0]["model"] == "meta/muse-ember-1.1"
        assert client.payloads[1] == {
            **client.payloads[0], "model": "meta/muse-ember"}

    def test_a_request_that_never_lands_twice_surfaces(self, monkeypatch):
        import httpx
        import ai_service

        class DownClient:
            def __init__(self):
                self.payloads = []

            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return False

            async def post(self, url, headers=None, json=None):
                self.payloads.append(json)
                raise httpx.ConnectError("connection refused")

        client = DownClient()
        monkeypatch.setattr(
            ai_service.httpx, "AsyncClient", lambda *a, **k: client)
        monkeypatch.setattr(ai_service, "OPENROUTER_API_KEY", "test")
        with pytest.raises(httpx.ConnectError):
            _run(ai_service._chat_json(
                "sys", "prompt", "Ctx", attempts=1))
        assert len(client.payloads) == 2
        assert client.payloads[1]["model"] == "meta/muse-ember"

    def test_another_models_transport_failure_is_not_retried(
            self, monkeypatch):
        import httpx
        import ai_service

        class DownClient:
            def __init__(self):
                self.payloads = []

            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return False

            async def post(self, url, headers=None, json=None):
                self.payloads.append(json)
                raise httpx.ConnectError("connection refused")

        client = DownClient()
        monkeypatch.setattr(
            ai_service.httpx, "AsyncClient", lambda *a, **k: client)
        monkeypatch.setattr(ai_service, "OPENROUTER_API_KEY", "test")
        with pytest.raises(httpx.ConnectError):
            _run(ai_service._chat_json(
                "sys", "prompt", "Ctx", model="z-ai/glm-5.3-flash",
                attempts=1))
        assert len(client.payloads) == 1

    def test_a_429_for_another_model_is_not_retried(self, monkeypatch):
        import ai_service
        capped = _Response(
            {"error": {"code": 429, "message": "Rate limit exceeded"}}, status=429)
        rec = _patch_client(monkeypatch, [capped])
        with pytest.raises(RuntimeError):
            _run(ai_service._chat_json(
                "sys", "prompt", "Ctx", model="z-ai/glm-5.3-flash",
                attempts=1))
        assert len(rec.payloads) == 1
        assert rec.payloads[0]["model"] == "z-ai/glm-5.3-flash"

    def test_a_clean_1_1_call_makes_no_fallback_call(self, monkeypatch):
        import ai_service
        rec = _patch_client(monkeypatch, [_completion('{"a": 1}')])
        assert _run(ai_service._chat_json("sys", "prompt", "Ctx")) == {"a": 1}
        assert len(rec.payloads) == 1
        assert rec.payloads[0]["model"] == "meta/muse-ember-1.1"


class TestLiveAngleGoals:
    ANGLE = {
        "kind": "problem_solution", "label": "Too many lists",
        "target_audience": "Busy professionals", "user_problem": "Nothing gets finished",
        "hook_promise": "Finish one thing", "app_feature": "Task timer",
        "desired_emotion": "Relief", "viewer_outcome": "Starting without setup friction",
        "claims_to_respect": [],
    }
    GOALS = [
        {"name": "address_user_problem", "description": "Gets them naming the problem out loud.", "why_it_fits": "Fits this angle's problem.", "fit_score": 9},
        {"name": "feel_seen_and_understood", "description": "Makes them feel described, not sold to.", "why_it_fits": "Fits this angle's feeling.", "fit_score": 8},
        {"name": "avoid_common_mistake", "description": "Catches them before the mistake.", "why_it_fits": "Fits this angle's promise.", "fit_score": 7},
        {"name": "create_curiosity", "description": "Leaves them wanting the answer.", "why_it_fits": "Fits this angle's outcome.", "fit_score": 6},
        {"name": "ease_daily_moment", "description": "Makes the daily moment feel lighter.", "why_it_fits": "Fits this angle's moment.", "fit_score": 5},
        {"name": "educate_viewers", "description": "Leaves them with one thing they got wrong.", "why_it_fits": "Fits this angle's feature.", "fit_score": 4},
    ]

    def _capture(self, monkeypatch, reply=None):
        import ai_service
        captured = {}

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            captured["prompt"] = prompt
            captured["context"] = context
            captured["kwargs"] = kwargs
            return reply if reply is not None else {"goals": [dict(g) for g in self.GOALS]}

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        return captured

    def test_goals_are_generated_from_the_angle_context(self, monkeypatch):
        import ai_service
        captured = self._capture(monkeypatch)
        out = _run(ai_service.generate_angle_goals({"brand_name": "Taskly"}, dict(self.ANGLE)))
        assert [g["name"] for g in out] == [g["name"] for g in self.GOALS[:3]]
        assert captured["context"] == "Angle goals"
        for fragment in ("Busy professionals", "Nothing gets finished", "Finish one thing",
                         "Task timer", "Relief", "Starting without setup friction",
                         "address_user_problem"):
            assert fragment in captured["prompt"]

    def test_goals_must_be_six_vocabulary_objectives(self, monkeypatch):
        import ai_service
        bad = {"goals": [dict(g) for g in self.GOALS]}
        bad["goals"][0] = dict(bad["goals"][0], name="not_a_goal")
        self._capture(monkeypatch, reply=bad)
        with pytest.raises(RuntimeError, match="known objective"):
            _run(ai_service.generate_angle_goals({"brand_name": "Taskly"}, dict(self.ANGLE)))

    def test_goals_must_be_distinct_and_scored(self, monkeypatch):
        import ai_service
        bad = {"goals": [dict(g) for g in self.GOALS]}
        bad["goals"][1] = dict(bad["goals"][1], name=bad["goals"][0]["name"])
        self._capture(monkeypatch, reply=bad)
        with pytest.raises(RuntimeError, match="repeated"):
            _run(ai_service.generate_angle_goals({"brand_name": "Taskly"}, dict(self.ANGLE)))

    def test_goals_must_be_exactly_six(self, monkeypatch):
        import ai_service
        self._capture(monkeypatch, reply={"goals": [dict(g) for g in self.GOALS[:5]]})
        with pytest.raises(RuntimeError, match="6 video goals"):
            _run(ai_service.generate_angle_goals({"brand_name": "Taskly"}, dict(self.ANGLE)))

    def test_hook_and_middle_rules_stay_out_of_the_goal_prompt(self, monkeypatch):
        # The goal call ranks objectives only: it must not carry the spoken-line
        # targets, which stay in the plan and strategy prompts.
        import ai_service
        captured = self._capture(monkeypatch)
        _run(ai_service.generate_angle_goals({"brand_name": "Taskly"}, dict(self.ANGLE)))
        assert "TWO BEATS MAX" not in captured["prompt"]
        assert "70 characters" not in captured["prompt"]

    # The angle's app_feature is "Task timer"; this profile records that
    # feature and an outcome statement for it, so the angle certifies.
    PROFILE_WITH_FACTS = {
        "brand_name": "Taskly",
        "core_features": ["Task timer", "Reminders"],
        "outcome_statements": [{
            "outcome": "Starting without stalling on setup",
            "who_feels_it": "people who stall on starting",
            "from_feature": "Task timer",
            "how_it_helps": "The timer starts in one tap",
        }],
    }

    def test_goals_are_aimed_at_the_certified_outcome(self, monkeypatch):
        # When the angle carries a certified feature/outcome pair, the goal
        # prompt names it (the same verified_feature_outcome the plan and
        # strategy briefs trust) and aims every why_it_fits at it.
        import ai_service
        captured = self._capture(monkeypatch)
        _run(ai_service.generate_angle_goals(
            dict(self.PROFILE_WITH_FACTS), dict(self.ANGLE)))
        assert "verified_feature_outcome" in captured["prompt"]
        assert "Starting without stalling on setup" in captured["prompt"]
        assert "why_it_fits" in captured["prompt"]

    def test_goal_prompt_is_unchanged_without_a_certified_pair(self, monkeypatch):
        # No recorded feature matches the angle: no grounding section at
        # all — the prompt is exactly today's.
        import ai_service
        captured = self._capture(monkeypatch)
        _run(ai_service.generate_angle_goals({"brand_name": "Taskly"}, dict(self.ANGLE)))
        assert "verified_feature_outcome" not in captured["prompt"]
        assert "CERTIFIED" not in captured["prompt"]

    def _capture_sequence(self, monkeypatch, replies):
        import ai_service
        prompts = []

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            prompts.append(prompt)
            return replies[len(prompts) - 1]

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        return prompts

    # Two goals promising the viewer the same outcome in different words:
    # the missed deadline at the desk, twice.
    OVERLAPPING = [
        {"name": "address_user_problem",
         "description": "Shows the missed deadline at the desk while the morning slips away",
         "why_it_fits": "Fits because the angle shows the missed deadline at the desk in the morning",
         "fit_score": 9},
        {"name": "feel_seen_and_understood",
         "description": "The missed deadline at the desk, with the morning slipping away",
         "why_it_fits": "Fits because the angle stages the missed deadline at the desk in the morning",
         "fit_score": 8},
    ]

    def _overlapping_reply(self):
        goals = [dict(g) for g in self.GOALS]
        goals[0] = dict(self.OVERLAPPING[0])
        goals[1] = dict(self.OVERLAPPING[1])
        return {"goals": goals}

    def test_same_outcome_goals_get_one_correction(self, monkeypatch):
        import ai_service
        prompts = self._capture_sequence(monkeypatch, [
            self._overlapping_reply(),
            {"goals": [dict(g) for g in self.GOALS]},
        ])
        out = _run(ai_service.generate_angle_goals({"brand_name": "Taskly"}, dict(self.ANGLE)))
        assert len(prompts) == 2
        assert "same-outcome" in prompts[1].lower()
        assert [g["name"] for g in out] == [g["name"] for g in self.GOALS[:3]]

    def test_persistent_same_outcome_goals_fail_loudly(self, monkeypatch):
        import ai_service
        prompts = self._capture_sequence(monkeypatch, [
            self._overlapping_reply(), self._overlapping_reply()])
        with pytest.raises(RuntimeError, match="distinct"):
            _run(ai_service.generate_angle_goals({"brand_name": "Taskly"}, dict(self.ANGLE)))
        assert len(prompts) == 2

    def test_distinct_goals_cost_one_call(self, monkeypatch):
        import ai_service
        prompts = self._capture_sequence(monkeypatch, [
            {"goals": [dict(g) for g in self.GOALS]}])
        out = _run(ai_service.generate_angle_goals({"brand_name": "Taskly"}, dict(self.ANGLE)))
        assert len(prompts) == 1
        assert len(out) == 3

    def test_only_the_top_three_goals_are_returned(self, monkeypatch):
        # ADR 0131: the picker shows only the top 3 goals for the angle.
        # The generated pool is still six (normalization demands exactly
        # six, diversity runs over the whole pool); the return is the top
        # 3 by the ranking rule — with no certified outcome that is
        # fit_score, generation order breaking ties.
        import ai_service
        self._capture(monkeypatch)
        out = _run(ai_service.generate_angle_goals({"brand_name": "Taskly"}, dict(self.ANGLE)))
        assert len(out) == 3
        assert [g["name"] for g in out] == [g["name"] for g in self.GOALS[:3]]
        # The three shown keep every field they had in the pool.
        for goal in out:
            assert set(goal) == {"name", "description", "why_it_fits", "fit_score"}

    def test_outcome_coverage_outranks_fit_score_for_the_top_three(self, monkeypatch):
        # ADR 0131 ranking, certified case: the certified outcome for
        # PROFILE_WITH_FACTS + ANGLE is "Starting without stalling on
        # setup" (key terms: starting, stalling, setup). A low-fit goal
        # whose own words carry those terms outranks a high-fit goal
        # that never touches them — carrying the certified outcome is
        # the measured fit (ADR 0126), fit_score only breaks the tie.
        import ai_service
        goals = [dict(g) for g in self.GOALS]
        goals[0] = dict(goals[0],
                        description="Gets them naming the problem out loud.",
                        why_it_fits="Fits this angle's problem.",
                        fit_score=10)
        goals[5] = dict(goals[5],
                        description="Helps them start without stalling on setup.",
                        why_it_fits="Fits because starting without stalling on setup is the win.",
                        fit_score=4)
        self._capture(monkeypatch, reply={"goals": goals})
        out = _run(ai_service.generate_angle_goals(
            dict(self.PROFILE_WITH_FACTS), dict(self.ANGLE)))
        assert [g["name"] for g in out] == [
            "educate_viewers", "address_user_problem", "feel_seen_and_understood"]


class TestAngleFeedbackPromptWiring:
    ANGLE = {
        "kind": "problem_solution", "label": "Too many lists",
        "target_audience": "Busy professionals", "user_problem": "Nothing gets finished",
        "hook_promise": "Finish one thing", "app_feature": "Task timer",
        "desired_emotion": "Relief", "claims_to_respect": [],
    }

    def _capture(self, monkeypatch):
        import ai_service
        captured = {}

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            # Only the generation call's prompt is captured: the
            # settled set's title judgment (Dec 3 2026) runs after it
            # on the same fake and must not overwrite the capture.
            if context == "Content angles":
                captured["prompt"] = prompt
            return [dict(self.ANGLE)]

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        return captured

    def test_verdicts_reach_the_angle_prompt(self, monkeypatch):
        import ai_service
        import feedback as feedback_mod
        captured = self._capture(monkeypatch)
        summary = feedback_mod.summarize_angle_feedback([
            {"kind": "problem_solution", "objective": "demonstrate_feature",
             "event": "thumb_up", "step": "goal"},
        ])
        _run(ai_service.generate_content_angles(
            {"brand_name": "Taskly"}, angle_feedback=summary))
        assert "problem_solution (1 win(s), 0 flop(s))" in captured["prompt"]

    def test_no_record_reads_as_no_evidence_not_silence(self, monkeypatch):
        import ai_service
        import feedback as feedback_mod
        captured = self._capture(monkeypatch)
        _run(ai_service.generate_content_angles(
            {"brand_name": "Taskly"},
            angle_feedback=feedback_mod.summarize_angle_feedback([])))
        assert "PAST VERDICTS: none recorded" in captured["prompt"]

    def test_omitted_feedback_leaves_the_prompt_untouched(self, monkeypatch):
        import ai_service
        captured = self._capture(monkeypatch)
        _run(ai_service.generate_content_angles({"brand_name": "Taskly"}))
        assert "PAST VERDICTS" not in captured["prompt"]

    def test_generation_caps_at_four_angles(self, monkeypatch):
        """The audience step shows exactly four suggestions: the prompt asks
        for exactly four and the cap holds even when the model overshoots."""
        import ai_service

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            assert "exactly 4" in prompt
            return [{**self.ANGLE, "user_problem": problem, "hook_promise": hook} for problem, hook in [
                ("Paper rota disappears", "Where is the rota?"),
                ("Timer setup takes too long", "Start before tea cools"),
                ("The late start loses focus time", "One task before the day fills"),
                ("Forgot the grocery note", "Remember dinner at checkout"),
                ("Meetings eat the morning", "Protect the first hour"),
                ("Inbox buries urgent work", "Which task comes first?"),
                ("Notifications interrupt reading", "Read one quiet page"),
                ("Handover notes are missing", "Leave the next shift ready"),
                ("Weekend chores pile up", "Finish laundry before lunch"),
            ]]

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        out = _run(ai_service.generate_content_angles({"brand_name": "Taskly"}))
        assert len(out) == 4


class TestAngleDiversity:
    def test_duplicate_arguments_get_one_correction(self, monkeypatch):
        import ai_service
        calls = []
        first = dict(TestAngleFeedbackPromptWiring.ANGLE)
        other = {**first, "kind": "objection_handling", "user_problem": "Paper notes vanish before handover", "hook_promise": "Where did the shift note go?"}
        async def fake_chat_json(**kwargs):
            calls.append(kwargs["prompt"])
            if kwargs["context"] == "Angle title check":
                # The title judgment (Dec 3 2026) judges the settled
                # set clean; it is not a generation reply.
                return {"verdicts": [
                    {"clean": True, "reason": "", "rewrite": ""}
                    for _ in range(kwargs["prompt"].count('. Title: "'))]}
            return [first, first] if len(calls) == 1 else [first, other]
        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        result = _run(ai_service.generate_content_angles({"brand_name": "Taskly"}, max_angles=2))
        # Generation, the correction, and the title judgment.
        assert len(calls) == 3
        assert result[1]["hook_promise"] == "Where did the shift note go?"
        assert "duplicate" in calls[1].lower()

    def test_persistent_duplicates_fail_without_a_depleted_set(self, monkeypatch):
        import ai_service
        calls = []
        async def fake_chat_json(**kwargs):
            calls.append(kwargs)
            return [dict(TestAngleFeedbackPromptWiring.ANGLE)] * 2
        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        with pytest.raises(RuntimeError, match="distinct"):
            _run(ai_service.generate_content_angles({"brand_name": "Taskly"}, max_angles=2))
        assert len(calls) == 2

    def test_shared_outcome_and_short_different_hooks_are_not_duplicates(self, monkeypatch):
        import ai_service
        calls = []
        async def fake_chat_json(**kwargs):
            calls.append(kwargs)
            if kwargs["context"] == "Angle title check":
                # The title judgment (Dec 3 2026) judges the settled
                # set clean; it is not a generation reply.
                return {"verdicts": [
                    {"clean": True, "reason": "", "rewrite": ""}
                    for _ in range(kwargs["prompt"].count('. Title: "'))]}
            return [{**TestAngleFeedbackPromptWiring.ANGLE, "hook_promise": hook, "viewer_outcome": "Start today"}
                    for hook in ["Start before tea", "Start after work"]]
        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        result = _run(ai_service.generate_content_angles({}, max_angles=2))
        # The generation and its title judgment.
        assert len(calls) == 2
        assert len(result) == 2

    def test_near_identical_long_arguments_are_corrected(self, monkeypatch):
        import ai_service
        calls = []
        async def fake_chat_json(**kwargs):
            calls.append(kwargs)
            return [{**TestAngleFeedbackPromptWiring.ANGLE,
                     "user_problem": "Every morning the same long list of unfinished tasks keeps growing before breakfast " + end,
                     "hook_promise": "I open my notebook at the kitchen table and stare at yesterday unfinished list " + end}
                    for end in ["again", "today"]]
        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        with pytest.raises(RuntimeError, match="distinct"):
            _run(ai_service.generate_content_angles({}, max_angles=2))
        assert len(calls) == 2

    def test_correction_cannot_return_a_silently_depleted_batch(self, monkeypatch):
        import ai_service
        calls = []
        async def fake_chat_json(**kwargs):
            calls.append(kwargs)
            return [dict(TestAngleFeedbackPromptWiring.ANGLE)] * (2 if len(calls) == 1 else 1)
        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        with pytest.raises(RuntimeError, match="distinct"):
            _run(ai_service.generate_content_angles({}, max_angles=2))

    def test_same_moment_pairs_get_one_correction(self, monkeypatch):
        import ai_service
        calls = []
        first = {**TestAngleFeedbackPromptWiring.ANGLE,
                 "user_problem": "After dinner, the unsent message sits open and the words will not come",
                 "hook_promise": "The character pauses and says the unsent message out loud"}
        second = {**first, "kind": "objection_handling",
                  "user_problem": "The words will not come for the unsent message sitting open after dinner",
                  "hook_promise": "Saying the unsent message out loud, the character pauses"}
        other = {**first, "kind": "objection_handling", "user_problem": "Paper notes vanish before handover", "hook_promise": "Where did the shift note go?"}
        async def fake_chat_json(**kwargs):
            calls.append(kwargs["prompt"])
            if kwargs["context"] == "Angle title check":
                # The title judgment (Dec 3 2026) judges the settled
                # set clean; it is not a generation reply.
                return {"verdicts": [
                    {"clean": True, "reason": "", "rewrite": ""}
                    for _ in range(kwargs["prompt"].count('. Title: "'))]}
            return [first, second] if len(calls) == 1 else [first, other]
        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        result = _run(ai_service.generate_content_angles({"brand_name": "Taskly"}, max_angles=2))
        # Generation, the correction, and the title judgment.
        assert len(calls) == 3
        assert "same-moment" in calls[1].lower()
        assert result[1]["hook_promise"] == "Where did the shift note go?"

    def test_persistent_same_moment_pairs_fail_loudly(self, monkeypatch):
        import ai_service
        calls = []
        first = {**TestAngleFeedbackPromptWiring.ANGLE,
                 "user_problem": "After dinner, the unsent message sits open and the words will not come",
                 "hook_promise": "The character pauses and says the unsent message out loud"}
        second = {**first, "kind": "objection_handling",
                  "user_problem": "The words will not come for the unsent message sitting open after dinner",
                  "hook_promise": "Saying the unsent message out loud, the character pauses"}
        async def fake_chat_json(**kwargs):
            calls.append(kwargs["prompt"])
            return [first, second]
        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        with pytest.raises(RuntimeError, match="distinct"):
            _run(ai_service.generate_content_angles({"brand_name": "Taskly"}, max_angles=2))
        assert len(calls) == 2

    def test_profile_linked_outcome_replaces_invented_outcome(self, monkeypatch):
        import ai_service
        async def fake_chat_json(**kwargs):
            return [{**TestAngleFeedbackPromptWiring.ANGLE, "viewer_outcome": "Win every award"}]
        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        result = _run(ai_service.generate_content_angles({
            "core_features": ["Task timer"],
            "outcome_statements": [{"from_feature": "Task timer", "outcome": "Start before the kettle boils"}],
        }, max_angles=1))
        assert result[0]["viewer_outcome"] == "Start before the kettle boils"


class TestAnglePlaceConviction:
    """Angles carry no place (Kasra's order, Dec 2 2026).

    The Location pick is the only place source in Create, so a generated
    angle whose problem or promise stages its moment somewhere is
    convicted deterministically (angle_policy.place_carrying_angles)
    inside the same one-correction loop as the diversity judges: the
    correction names the convicted place wording, and a survivor fails
    the generation loudly rather than shipping.
    """
    CLEAN = {
        "kind": "problem_solution", "label": "First task focus",
        "target_audience": "Busy professionals",
        "user_problem": "The late start loses the morning focus time",
        "hook_promise": "One task before the day fills",
        "app_feature": "Task timer", "desired_emotion": "Relief",
        "claims_to_respect": [],
    }
    STAGED = {
        "kind": "daily_life_use_case", "label": "One line first",
        "target_audience": "Busy professionals",
        "user_problem": "She stops at the kitchen door, phone out, and "
                       "writes one line before the kettle boils",
        "hook_promise": "One line before the kettle boils",
        "app_feature": "Task timer", "desired_emotion": "Relief",
        "claims_to_respect": [],
    }

    def _sequence(self, monkeypatch, replies):
        import ai_service
        calls = []
        generations = []

        async def fake_chat_json(**kwargs):
            calls.append(kwargs["prompt"])
            if kwargs["context"] == "Angle title check":
                # The title judgment (Dec 3 2026) is not a generation
                # reply: it judges the settled set clean and consumes
                # none of the scripted replies.
                return {"verdicts": [
                    {"clean": True, "reason": "", "rewrite": ""}
                    for _ in range(kwargs["prompt"].count('. Title: "'))]}
            generations.append(kwargs["prompt"])
            return replies[len(generations) - 1]

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        return calls

    def test_a_place_carrying_set_is_convicted_and_replaced(self, monkeypatch):
        import ai_service
        calls = self._sequence(monkeypatch, [
            [dict(self.STAGED), dict(self.CLEAN)],
            [dict(self.CLEAN), {**self.CLEAN, "kind": "common_mistake",
                                "label": "Inbox first",
                                "user_problem": "Inbox buries urgent work",
                                "hook_promise": "Which task comes first?"}],
        ])
        result = _run(ai_service.generate_content_angles(
            {"brand_name": "Taskly"}, max_angles=2))
        # Generation, the correction, and the settled set's title
        # judgment (Dec 3 2026).
        assert len(calls) == 3
        assert "PLACE CORRECTION" in calls[1]
        # The correction names the convicted place wording itself.
        assert "kitchen" in calls[1]
        assert [a["label"] for a in result] == ["First task focus", "Inbox first"]

    def test_a_persistent_place_fails_loudly(self, monkeypatch):
        import ai_service
        calls = self._sequence(monkeypatch, [
            [dict(self.STAGED)], [dict(self.STAGED)],
        ])
        with pytest.raises(RuntimeError, match="no place"):
            _run(ai_service.generate_content_angles(
                {"brand_name": "Taskly"}, max_angles=1))
        assert len(calls) == 2

    def test_a_place_free_set_passes_without_correction(self, monkeypatch):
        import ai_service
        calls = self._sequence(monkeypatch, [[dict(self.CLEAN)]])
        result = _run(ai_service.generate_content_angles(
            {"brand_name": "Taskly"}, max_angles=1))
        # One generation call and no correction; the second call is
        # the settled set's title judgment (Dec 3 2026), which the
        # old name's "one call" predates.
        assert len(calls) == 2
        assert result[0]["label"] == "First task focus"


class TestAngleTitlePlaceConviction:
    """The no-place rule reaches the angle TITLE (Kasra's order, Dec 2 2026).

    The prose conviction (TestAnglePlaceConviction) left the label
    unchecked, and a fresh set reached Kasra with all four titles
    staging their moment somewhere ("Catching Racing Thoughts Outside
    Library" and its siblings). angle_policy.place_carrying_titles
    judges the label with the same two readings, inside the same
    one-correction loop: the correction names the title and its place
    wording, and a survivor fails loudly rather than shipping.
    """
    CLEAN = TestAnglePlaceConviction.CLEAN
    STAGED_TITLE = {
        "kind": "daily_life_use_case",
        "label": "Catching Racing Thoughts Outside Library",
        "target_audience": "Busy professionals",
        "user_problem": "Racing thoughts scatter the first work block",
        "hook_promise": "Catch one thought before it fades",
        "app_feature": "Task timer", "desired_emotion": "Relief",
        "claims_to_respect": [],
    }

    def _sequence(self, monkeypatch, replies):
        import ai_service
        calls = []
        generations = []

        async def fake_chat_json(**kwargs):
            calls.append(kwargs["prompt"])
            if kwargs["context"] == "Angle title check":
                # The title judgment (Dec 3 2026) is not a generation
                # reply: it judges the settled set clean and consumes
                # none of the scripted replies.
                return {"verdicts": [
                    {"clean": True, "reason": "", "rewrite": ""}
                    for _ in range(kwargs["prompt"].count('. Title: "'))]}
            generations.append(kwargs["prompt"])
            return replies[len(generations) - 1]

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        return calls

    def test_a_place_carrying_title_is_convicted_and_replaced(self, monkeypatch):
        import ai_service
        calls = self._sequence(monkeypatch, [
            [dict(self.STAGED_TITLE), dict(self.CLEAN)],
            [dict(self.CLEAN), {**self.CLEAN, "kind": "common_mistake",
                                "label": "Inbox first",
                                "user_problem": "Inbox buries urgent work",
                                "hook_promise": "Which task comes first?"}],
        ])
        result = _run(ai_service.generate_content_angles(
            {"brand_name": "Taskly"}, max_angles=2))
        # Generation, the correction, and the settled set's title
        # judgment (Dec 3 2026).
        assert len(calls) == 3
        assert "TITLE PLACE CORRECTION" in calls[1]
        # The correction names the title's convicted place wording. The
        # title reaches the loop already sentence-cased (normalization
        # applies Kasra's sentence-case rule first), so the place is
        # named in its normalized form: "outside library".
        assert "outside library" in calls[1]
        assert [a["label"] for a in result] == ["First task focus", "Inbox first"]

    def test_a_persistent_title_place_fails_loudly(self, monkeypatch):
        import ai_service
        calls = self._sequence(monkeypatch, [
            [dict(self.STAGED_TITLE)], [dict(self.STAGED_TITLE)],
        ])
        with pytest.raises(RuntimeError, match="in its title"):
            _run(ai_service.generate_content_angles(
                {"brand_name": "Taskly"}, max_angles=1))
        assert len(calls) == 2

    def test_the_prompt_forbids_place_in_the_label(self, monkeypatch):
        import ai_service
        captured = {}

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            # Only the generation call's prompt is captured: the
            # title judgment (Dec 3 2026) runs after it on the same
            # fake and must not overwrite the capture.
            if context == "Content angles":
                captured["prompt"] = prompt
            return [dict(self.CLEAN)]

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        _run(ai_service.generate_content_angles({"brand_name": "Taskly"}, max_angles=1))
        assert "no place noun and no locative phrase" in captured["prompt"]
        assert "bedroom-or-car" not in captured["prompt"]


class TestPlanLocationSource:
    """The plan's Location comes from the pick or the plan itself — never
    the angle (Kasra's order, Dec 2 2026).

    With a pick, the pick overwrites the model's written location exactly
    as before. With no pick, the model's own written location stands;
    the angle's moment used to fill an empty one, and that fallback is
    gone — an unwritten location stays empty.
    """
    ANGLE = {
        "kind": "problem_solution", "label": "Outside after a call",
        "target_audience": "Busy professionals",
        "user_problem": "Calls eat the first work block",
        "hook_promise": "A person steps outside an office building after a call",
        "app_feature": "Task timer", "desired_emotion": "Relief",
        "claims_to_respect": [],
    }
    PLAN = {
        "hook_line": "Naming the feeling never worked.",
        "script": ("The suggestions helped me find the words for what I was feeling. "
                   "I understood myself better after writing the entry, and my "
                   "chest felt lighter."),
        "beat_timeline": [
            {"start": 0, "end": 3, "label": "hook",
             "text": "Naming the feeling never worked."},
            {"start": 3, "end": 15, "label": "middle", "text": "script"},
        ],
        "visual_direction": "Soft even light, plain charcoal t-shirt.",
        "demo_brief": "Record the timer afterwards.",
        "voice_direction": "Conversational.",
        "sound_direction": "Voice only.",
        "claims_used": [],
    }

    def test_no_pick_keeps_the_models_written_location(self, monkeypatch):
        import ai_service
        plan = {**self.PLAN, "location": "A garden bench by the pond"}
        _patch_client(monkeypatch, [_completion(json.dumps(plan))])
        result = _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3}, angle=dict(self.ANGLE),
            duration_seconds=15,
        ))
        assert result["location"] == "A garden bench by the pond"

    def test_no_pick_and_no_written_location_stays_empty(self, monkeypatch):
        import ai_service
        _patch_client(monkeypatch, [_completion(json.dumps(self.PLAN))])
        result = _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3}, angle=dict(self.ANGLE),
            duration_seconds=15,
        ))
        assert result["location"] == ""

    def test_a_pick_overwrites_exactly_as_before(self, monkeypatch):
        import ai_service
        plan = {**self.PLAN, "location": "A garden bench by the pond"}
        _patch_client(monkeypatch, [_completion(json.dumps(plan))])
        result = _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3}, angle=dict(self.ANGLE),
            duration_seconds=15, location="A quiet studio corner",
        ))
        assert result["location"] == "A quiet studio corner"


class TestAngleUniquenessAcrossGenerations:
    """ADR 0132: a profile is never offered the same angle twice.

    Within-set diversity (ADR 0125) judges one batch. These pin the
    across-generation rule: candidates are checked against the angles
    the profile has already been offered (prior_angles) with the same
    two judges — wording duplicates and same-moment retellings — get
    the same one bounded correction, and then fail loudly rather than
    repeat an old angle.
    """
    BASE = TestAngleFeedbackPromptWiring.ANGLE
    FRESH_1 = {**BASE, "kind": "daily_life_use_case", "label": "First task focus",
               "user_problem": "The late start loses focus time",
               "hook_promise": "One task before the day fills"}
    FRESH_2 = {**BASE, "kind": "common_mistake", "label": "Inbox first",
               "user_problem": "Inbox buries urgent work",
               "hook_promise": "Which task comes first?"}

    def _sequence(self, monkeypatch, replies):
        import ai_service
        calls = []
        generations = []

        async def fake_chat_json(**kwargs):
            calls.append(kwargs["prompt"])
            if kwargs["context"] == "Angle title check":
                # The title judgment (Dec 3 2026) is not a generation
                # reply: it judges the settled set clean and consumes
                # none of the scripted replies.
                return {"verdicts": [
                    {"clean": True, "reason": "", "rewrite": ""}
                    for _ in range(kwargs["prompt"].count('. Title: "'))]}
            generations.append(kwargs["prompt"])
            return replies[len(generations) - 1]

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        return calls

    def test_a_previously_offered_angle_is_corrected_away(self, monkeypatch):
        import ai_service
        calls = self._sequence(monkeypatch, [
            [dict(self.BASE), dict(self.FRESH_1)],
            [dict(self.FRESH_1), dict(self.FRESH_2)],
        ])
        result = _run(ai_service.generate_content_angles(
            {"brand_name": "Taskly"}, max_angles=2,
            prior_angles=[dict(self.BASE)]))
        # Generation, the correction, and the settled set's title
        # judgment (Dec 3 2026).
        assert len(calls) == 3
        assert "already" in calls[1].lower()
        assert [a["label"] for a in result] == ["First task focus", "Inbox first"]

    def test_a_persistent_repeat_fails_loudly(self, monkeypatch):
        import ai_service
        calls = self._sequence(monkeypatch, [
            [dict(self.BASE), dict(self.FRESH_1)],
            [dict(self.BASE), dict(self.FRESH_2)],
        ])
        with pytest.raises(RuntimeError, match="new for this app"):
            _run(ai_service.generate_content_angles(
                {"brand_name": "Taskly"}, max_angles=2,
                prior_angles=[dict(self.BASE)]))
        assert len(calls) == 2

    def test_a_same_moment_retelling_of_an_offered_angle_is_a_repeat(self, monkeypatch):
        import ai_service
        prior = [{**self.BASE,
                  "user_problem": "At the kitchen table after dinner, the unsent message sits open and the words will not come",
                  "hook_promise": "The character pauses at the kitchen table and says the unsent message out loud"}]
        retelling = {**self.BASE, "kind": "objection_handling",
                     "user_problem": "The words will not come for the unsent message sitting open at the kitchen table after dinner",
                     "hook_promise": "Saying the unsent message out loud, the character pauses by the kitchen table"}
        calls = self._sequence(monkeypatch, [
            [retelling, dict(self.FRESH_1)],
            [dict(self.FRESH_1), dict(self.FRESH_2)],
        ])
        result = _run(ai_service.generate_content_angles(
            {"brand_name": "Taskly"}, max_angles=2, prior_angles=prior))
        # Generation, the correction, and the settled set's title
        # judgment (Dec 3 2026).
        assert len(calls) == 3
        assert [a["label"] for a in result] == ["First task focus", "Inbox first"]

    def test_the_second_generation_repairs_away_from_the_first(self, monkeypatch):
        # The disjointness contract end to end: generation two is handed
        # generation one's set as prior_angles; a provider that simply
        # re-offers it is corrected, and the two offered sets share no
        # angle by either judge.
        import angle_policy
        import ai_service
        first_calls = self._sequence(monkeypatch, [
            [dict(self.BASE), dict(self.FRESH_1)]])
        first = _run(ai_service.generate_content_angles(
            {"brand_name": "Taskly"}, max_angles=2))
        # The generation and its title judgment (Dec 3 2026).
        assert len(first_calls) == 2
        second_calls = self._sequence(monkeypatch, [
            [dict(self.BASE), dict(self.FRESH_1)],
            [dict(self.FRESH_2), {**self.BASE, "kind": "fast_tutorial",
                                  "label": "First hour",
                                  "user_problem": "Meetings eat the morning",
                                  "hook_promise": "Protect the first hour"}],
        ])
        second = _run(ai_service.generate_content_angles(
            {"brand_name": "Taskly"}, max_angles=2, prior_angles=first))
        # Generation, the correction, and the title judgment.
        assert len(second_calls) == 3
        combined = list(first) + list(second)
        cross = [(i, j) for i, j in (
            angle_policy.duplicate_angle_pairs(combined)
            + angle_policy.same_moment_angle_pairs(combined))
            if j <= len(first) < i]
        assert cross == []

    def test_no_prior_angles_leaves_the_prompt_untouched(self, monkeypatch):
        import ai_service
        captured = {}

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            captured["prompt"] = prompt
            return [dict(self.BASE)]

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        _run(ai_service.generate_content_angles({"brand_name": "Taskly"}, max_angles=1))
        assert "ALREADY OFFERED" not in captured["prompt"]


class TestAngleBudget:
    """
    Production failure, 2026-11-01: angle generation at max_tokens=3000
    truncated mid-object on BOTH attempts (3000, then 6000) on a thinking
    model whose thought tokens share the completion budget, surfacing as
    "AI content angle generation failed" with finish_reason=length.
    Same fix as research/plan/strategy: start with headroom (8000) so the
    retry doubles to 16000.
    """

    def test_truncated_angles_recover_on_the_doubled_retry(self, monkeypatch):
        import ai_service
        angle = dict(TestAngleFeedbackPromptWiring.ANGLE)
        half = '{"angles": [{"kind": "problem_solution", "label": "Stop sta'
        rec = _patch_client(monkeypatch, [
            _completion(half, finish_reason="length"),
            _completion(json.dumps({"angles": [angle]})),
        ])
        result = _run(ai_service.generate_content_angles({"brand_name": "Taskly"}))
        assert result[0]["label"] == angle["label"]
        # The doubled generation retry, then the settled set's title
        # judgment at its own 2500 budget (Dec 3 2026) — the clamped
        # recorder answers it with the angles reply, an unusable
        # verdict set, so the set stands unjudged.
        assert [p["max_tokens"] for p in rec.payloads] == [8000, 16000, 2500]

    def test_persistently_truncated_angles_name_truncation(self, monkeypatch):
        import ai_service
        half = '{"angles": [{"kind": "problem_solution", "label": "Stop sta'
        _patch_client(monkeypatch, [_completion(half, finish_reason="length")])
        with pytest.raises(ai_service.TruncatedResponse) as err:
            _run(ai_service.generate_content_angles({"brand_name": "Taskly"}))
        assert "cut off" in str(err.value)
        assert "valid JSON" not in str(err.value)


class TestAnglePromptGrounding:
    """
    Angles were the thinnest prompt in the studio. The profile already carries
    the moment the app is reached for, the reason a viewer would refuse it, and
    what must never be shown — and none of it reached generation, so the model
    generalised from a feature list and produced copy that read like a category
    description instead of something filmable. These pin the material, the
    craft bar that turns it into a scene, and the one field that stays out.
    """

    ANGLE = {
        "kind": "problem_solution", "label": "Log the shift",
        "target_audience": "Shift workers", "user_problem": "Timesheets go missing",
        "hook_promise": "One tap as the shift ends", "app_feature": "Shift log",
        "desired_emotion": "Relief", "claims_to_respect": [],
    }

    PROFILE = {
        "brand_name": "Shiftly",
        "app_category": "scheduling",
        "core_features": ["One-tap shift log"],
        "problems_solved": ["Paper timesheets go missing"],
        "target_audience": "Shift workers",
        "usage_moments": ["End of a night shift", "Handover at 7am"],
        "viewer_objections": [
            {"objection": "Another app to keep updated",
             "what_they_do_now": "Screenshots of the rota",
             "honest_answer": "One tap logs it"},
        ],
        "must_not_show": ["managers approving shifts"],
        # Recorded decision: the demo the founder films later, never a
        # generation input. Passed here so its absence is an assertion.
        "proof_moment": "One tap and the shift is on the log",
    }

    def _capture(self, monkeypatch):
        import ai_service
        captured = {}

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            # Only the generation call is captured: the settled
            # set's title judgment (Dec 3 2026) runs after it on the
            # same fake and must not overwrite the capture.
            if context == "Content angles":
                captured["prompt"] = prompt
                captured["kwargs"] = kwargs
            return [dict(self.ANGLE)]

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        return captured

    def test_the_usage_moment_reaches_the_prompt(self, monkeypatch):
        import ai_service
        captured = self._capture(monkeypatch)
        _run(ai_service.generate_content_angles(dict(self.PROFILE)))
        assert "End of a night shift" in captured["prompt"]
        assert "Handover at 7am" in captured["prompt"]

    def test_the_objection_reaches_the_prompt(self, monkeypatch):
        import ai_service
        captured = self._capture(monkeypatch)
        _run(ai_service.generate_content_angles(dict(self.PROFILE)))
        assert "Another app to keep updated" in captured["prompt"]
        assert "Screenshots of the rota" in captured["prompt"]

    def test_must_not_show_reaches_the_prompt(self, monkeypatch):
        import ai_service
        captured = self._capture(monkeypatch)
        _run(ai_service.generate_content_angles(dict(self.PROFILE)))
        assert "managers approving shifts" in captured["prompt"]

    def test_proof_moment_stays_out(self, monkeypatch):
        """
        proof_moment is the product demo the founder records separately. It was
        excluded from the strategy prompt because supplying it was the route by
        which "show this happening" reached a prompt that may not show the app.
        The same rule has to hold now that angles get the other rich fields.
        """
        import ai_service
        captured = self._capture(monkeypatch)
        _run(ai_service.generate_content_angles(dict(self.PROFILE)))
        assert '\"proof_moment\"' not in captured["prompt"]
        assert "One tap and the shift is on the log" not in captured["prompt"]

    def test_the_craft_bar_is_stated(self, monkeypatch):
        """Rich input alone still produced benefit-speak. These are the rules
        that turn a field into a scene, and the filler they exist to stop."""
        import ai_service
        captured = self._capture(monkeypatch)
        _run(ai_service.generate_content_angles(dict(self.PROFILE)))
        prompt = captured["prompt"]
        assert "a camera can SEE" in prompt
        assert "differ in ARGUMENT" in prompt
        for filler in ("seamless", "effortless", "game-changing", "unlock"):
            assert filler in prompt, filler

    def test_angles_request_the_dedicated_model(self, monkeypatch):
        import ai_service
        captured = self._capture(monkeypatch)
        monkeypatch.setattr(ai_service, "ANGLE_MODEL", "vendor/strong-model")
        _run(ai_service.generate_content_angles(dict(self.PROFILE)))
        assert captured["kwargs"]["model"] == "vendor/strong-model"

    def test_the_angle_model_falls_back_to_the_text_model(self):
        """Unset is the shipped behavior: same model as every other text flow.
        A stronger default is a paid product decision, not a code change."""
        import ai_service
        override = (os.environ.get("AI_ANGLE_MODEL") or "").strip()
        assert ai_service.ANGLE_MODEL == (override or ai_service.TEXT_MODEL)

    def test_chat_json_sends_the_model_it_is_given(self, monkeypatch):
        import ai_service
        rec = _patch_client(monkeypatch, [_completion('{"ok": true}')])
        _run(ai_service._chat_json("sys", "prompt", "Ctx", model="vendor/strong-model"))
        assert rec.payloads[0]["model"] == "vendor/strong-model"

    def test_chat_json_still_defaults_to_the_text_model(self, monkeypatch):
        import ai_service
        rec = _patch_client(monkeypatch, [_completion('{"ok": true}')])
        _run(ai_service._chat_json("sys", "prompt", "Ctx"))
        assert rec.payloads[0]["model"] == ai_service.TEXT_MODEL


class TestAngleGoalPromptWiring:
    @pytest.mark.parametrize("flow", ["plan", "strategy"])
    def test_an_override_advances_the_goal_without_replacing_the_angle(self, monkeypatch, flow):
        import ai_service

        captured = {}
        plan = {
            # The hook carries the certified outcome's key terms (ADR
            # 0127): this profile certifies "Starting without setup
            # friction", so a hook promising only the problem would now
            # be rewritten by the editorial loop instead of accepted.
            "hook_line": "Starting is where the setup friction wins.", "script": "One timer makes the list feel smaller. "
            "I start the first task without the setup friction, and the rest of the list waits its turn quietly behind it.",
            "beat_timeline": [{"start": 0, "end": 3, "label": "hook", "text": "Starting is where the setup friction wins."},
                              {"start": 3, "end": 15, "label": "middle", "text": "One timer makes the list feel smaller."}],
            "visual_direction": "Desk", "demo_brief": "Record the timer afterwards.",
            "voice_direction": "Calm", "sound_direction": "Room tone", "claims_used": [],
        }
        strategy = {key: "x" for key in ai_service.REQUIRED_STRATEGY_KEYS}
        strategy.update({"scene": {}, "performance": {}, "segments": [],
                         "messaging_pillars": [], "emotional_triggers": []})

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            captured.setdefault("prompt", prompt)  # the generation call: later chain calls (the shift check) are not the writing prompt
            return plan if flow == "plan" else strategy

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        args = {
            "profile": {"id": "profile-1", "brand_name": "Taskly", "core_features": ["Task timer"],
                        "outcome_statements": [{"from_feature": "Task timer", "outcome": "Starting without setup friction"}]},
            "template": {"id": "template-1", "name": "Name the misdiagnosis", "hook_seconds": 3},
            "angle": {"id": "angle-1", "kind": "problem_solution", "label": "Too many lists",
                      "user_problem": "Nothing gets finished", "target_audience": "Busy professionals",
                      "app_feature": "Task timer", "viewer_outcome": "Invented unsupported outcome"},
            "objective": "demonstrate_feature",
        }
        if flow == "plan":
            _run(ai_service.generate_creative_plan(**args, duration_seconds=15))
        else:
            result = _run(ai_service.generate_video_strategy(**args, hook_seconds=3, total_duration=15))
            assert result["objective"] == "demonstrate_feature"
            assert result["content_angle_id"] == "angle-1"

        prompt = captured["prompt"]
        for required in ("ANGLE + GOAL RULE", "Busy professionals", "Nothing gets finished",
                         "demonstrate_feature", "founder's later demo/CTA"):
            assert required in prompt
        assert "NEVER" in prompt and "product demonstration" in prompt
        assert '"verified_feature_outcome"' in prompt
        assert '"outcome": "Starting without setup friction"' in prompt
        assert "Invented unsupported outcome" not in prompt


class TestTruncatedResearchRetriesDoubled:
    """
    Production failure, 2026-10-10: app-profile research at max_tokens=4000
    truncated mid-object under GPT-5 Mini (reasoning tokens share the
    budget) and surfaced as "App profile did not return valid JSON" — a
    formatting error for what was a length problem, with no retry. These
    flows now route through _chat_json, so truncation is detected, retried
    doubled, and named as truncation when it persists.
    """

    def _full_profile(self):
        import ai_service
        list_keys = set(ai_service.APP_PROFILE_LIST_KEYS) | {
            "outcome_statements", "viewer_objections"}
        profile = {
            k: ([] if k in list_keys else "x")
            for k in ai_service.REQUIRED_APP_PROFILE_KEYS}
        profile["brand_name"] = "Vocolens"
        return profile

    def test_truncated_research_recovers_on_the_doubled_retry(self, monkeypatch):
        import ai_service
        half = '{"brand_name": "Vocolens", "brand_description": "Voice-first AI journal'
        rec = _patch_client(monkeypatch, [
            _completion(half, finish_reason="length"),
            _completion(json.dumps(self._full_profile())),
        ])
        result = _run(ai_service.analyze_app_profile({"website": "text"}))
        assert result["brand_name"] == "Vocolens"
        assert len(rec.payloads) == 2
        assert rec.payloads[0]["max_tokens"] == 8000
        assert rec.payloads[1]["max_tokens"] == 16000
        for payload in rec.payloads:
            assert payload["response_format"]["type"] == "json_schema"

    def test_persistently_truncated_research_names_truncation(self, monkeypatch):
        import ai_service
        half = '{"brand_name": "Vocolens", "brand_description": "Voice-first AI journal'
        _patch_client(monkeypatch, [_completion(half, finish_reason="length")])
        with pytest.raises(ai_service.TruncatedResponse) as err:
            _run(ai_service.analyze_app_profile({"website": "text"}))
        assert "cut off" in str(err.value)
        assert "valid JSON" not in str(err.value)


class TestResearchedDescriptionIsOneLine:
    """
    The App Profile description is the page subtitle, read at a glance.

    The research schema used to ask for 1-3 sentences, so a 196-character
    three-sentence blurb rendered as three lines under the page title while the
    editor labelled the same field "a one-line description". The schema now asks
    for one sentence of 80 characters or fewer, and the reply is clipped to that
    budget rather than trusted, because this model has already ignored the
    length instruction once.
    """

    LONG = (
        "Vocolens is an AI voice journal and mood tracker. Users speak their "
        "thoughts instead of typing, and the app transcribes them, analyzes "
        "emotions, and offers personalized reflections and mood trends over time."
    )

    def _profile(self, description):
        import ai_service
        list_keys = set(ai_service.APP_PROFILE_LIST_KEYS) | {
            "outcome_statements", "viewer_objections"}
        profile = {
            k: ([] if k in list_keys else "x")
            for k in ai_service.REQUIRED_APP_PROFILE_KEYS}
        profile["brand_name"] = "Vocolens"
        profile["brand_description"] = description
        return profile

    def test_the_prompt_asks_for_one_short_sentence(self, monkeypatch):
        import ai_service
        rec = _patch_client(monkeypatch, [_completion(json.dumps(self._profile("x")))])
        _run(ai_service.analyze_app_profile({"website": "text"}))
        prompt = rec.payloads[0]["messages"][1]["content"]
        assert "one sentence, 80 characters or fewer" in prompt
        assert "1-3 sentence" not in prompt

    def test_an_overshooting_reply_is_cut_to_the_first_sentence(self, monkeypatch):
        import ai_service
        _patch_client(monkeypatch, [_completion(json.dumps(self._profile(self.LONG)))])
        result = _run(ai_service.analyze_app_profile({"website": "text"}))
        description = result["brand_description"]
        assert len(description) <= ai_service.APP_DESCRIPTION_MAX_CHARS
        # The whole point: the app is still identifiable, and the restatement
        # that used to run to three lines is gone.
        assert description.startswith("Vocolens is an AI voice journal and mood tracker.")
        assert "transcribes" not in description
        assert description.endswith(".")

    def test_a_long_single_sentence_ends_on_a_word_boundary(self):
        import ai_service
        source = (
            "A shared household list that replaces the eleven separate chat "
            "threads every family ends up maintaining across the week."
        )
        clipped = ai_service.clip_app_description(source)
        assert len(clipped) <= ai_service.APP_DESCRIPTION_MAX_CHARS
        assert clipped.endswith("…")
        assert not clipped.endswith(" …")
        # No half words: the last visible token is a whole word of the source,
        # so the cut fell on a space rather than inside "maintaining".
        last_word = clipped[:-1].rstrip().split()[-1]
        assert f"{last_word} " in source

    def test_a_description_inside_the_budget_is_untouched(self):
        import ai_service
        short = "One shared list for the whole household."
        assert ai_service.clip_app_description(short) == short


class TestResearchedOutcomesStandAlone:
    """
    The outcome layer is stored whole (ADR 0249).

    A research run chopped its own outcome sentences at their commas
    and stored the pieces as separate outcomes — "See your own
    rhythms", "triggers", "and growth over time" — so the Hook + CTA
    focus pick offered sentence fragments as if they were outcomes.
    Nothing downstream splits the list; the research acceptance layer
    let the pieces in. The bar lives there: an outcome is ONE complete
    phrase that stands alone, or it is not stored. A lowercase verb
    phrase ("fall asleep without replaying the day") stands alone and
    stays — the bar refuses continuations and stray words, not case.
    """

    FRAGMENTS = ["triggers", "and growth over time", "on your terms", "from your own words"]
    WHOLE = [
        "See your own rhythms",
        "Emotional clarity without hunting for labels yourself",
        "Reflect privately at your own pace",
    ]

    def _profile(self):
        import ai_service
        list_keys = set(ai_service.APP_PROFILE_LIST_KEYS) | {
            "outcome_statements", "viewer_objections"}
        profile = {
            k: ([] if k in list_keys else "x")
            for k in ai_service.REQUIRED_APP_PROFILE_KEYS}
        profile["brand_name"] = "Vocolens"
        profile["desired_outcomes"] = [
            self.WHOLE[0], self.FRAGMENTS[0], self.FRAGMENTS[1],
            self.WHOLE[1], self.FRAGMENTS[2], self.FRAGMENTS[3], self.WHOLE[2],
        ]
        profile["outcome_statements"] = [
            {
                "outcome": "Name the feeling in your own words",
                "who_feels_it": "people who go blank on their feelings",
                "from_feature": "Voice entries",
                "how_it_helps": "speaking names it without a blank page",
            },
            {
                "outcome": "and growth over time",
                "who_feels_it": "people who go blank on their feelings",
                "from_feature": "Voice entries",
                "how_it_helps": "the tail of a chopped sentence, not an outcome",
            },
            {
                "outcome": "fall asleep without replaying the day",
                "who_feels_it": "people who journal at night",
                "from_feature": "Voice entries",
                "how_it_helps": "the day is said, so it stops looping",
            },
        ]
        return profile

    def test_fragments_are_not_stored_and_whole_outcomes_are(self, monkeypatch):
        import ai_service
        _patch_client(monkeypatch, [_completion(json.dumps(self._profile()))])
        result = _run(ai_service.analyze_app_profile({"website": "text"}))
        assert result["desired_outcomes"] == self.WHOLE
        kept = [entry["outcome"] for entry in result["outcome_statements"]]
        assert kept == [
            "Name the feeling in your own words",
            "fall asleep without replaying the day",
        ]

    def test_the_prompt_asks_for_whole_punchy_outcomes(self, monkeypatch):
        import ai_service
        rec = _patch_client(monkeypatch, [_completion(json.dumps(self._profile()))])
        _run(ai_service.analyze_app_profile({"website": "text"}))
        prompt = rec.payloads[0]["messages"][1]["content"]
        assert "stands alone" in prompt
        assert "Never chop one sentence" in prompt


class TestScriptVoiceAndTarget:
    """
    The script generation rules: a natural-delivery target rather than a hard
    model ceiling, no padding to reach it, a customer's voice rather than the
    founder's, and a rewrite-to-fit before the video model is called.
    """

    def test_the_spoken_pace_is_150_characters_over_10_seconds(self):
        import ai_service
        assert ai_service.SPOKEN_CHARS_PER_SECOND == 15
        assert ai_service.spoken_budget(10) == 150

    def test_the_prompts_write_from_the_customer_perspective(self):
        src = (BACKEND_DIR / "ai_service.py").read_text(encoding="utf-8")
        assert "CUSTOMER PERSPECTIVE" in src
        assert "satisfied customer" in src
        assert "never the app's founder, owner, developer or marketer" in src

    def test_the_budget_is_a_natural_delivery_target_not_a_hard_ceiling(self):
        src = (BACKEND_DIR / "ai_service.py").read_text(encoding="utf-8")
        assert "natural delivery, not an arbitrary maximum" in src
        assert "NEVER pad with filler words" in src

    def test_an_over_length_script_is_rewritten_by_the_one_rule(self):
        """One arithmetic does the rewriting, not a second one beside it.

        `partition_spoken_words` sizes both spoken lines: the plan arrival clamp
        calls it before the row is written, and the render path calls it (as
        `repair_spoken_story`) before the prompt is built. A separate condensing
        helper existed for a moment and cut the script's TAIL, which is where
        the payoff sentence lives; it is gone.
        """
        src = (BACKEND_DIR / "ai_spoken.py").read_text(encoding="utf-8")
        assert "def partition_spoken_words" in src
        assert "def repair_spoken_story" in src
        assert "condense_script_to_target" not in src
        # Re-exported from the adapter so the call seams keep working (ADR 0112).
        import ai_service
        assert ai_service.partition_spoken_words.__module__ == "ai_spoken"
        assert ai_service.repair_spoken_story.__module__ == "ai_spoken"
        studio_src = (BACKEND_DIR / "routers/studio.py").read_text(encoding="utf-8")
        assert "partition_spoken_words(" in studio_src
        # Called in server._submit_generation, which stays the sole submit path.
        server_src = (BACKEND_DIR / "server.py").read_text(encoding="utf-8")
        assert "repair_spoken_story(" in server_src


class _BudgetGate:
    """A provider whose thought tokens eat the completion budget.

    The shipped text model reasons at Max and bills that reasoning
    against max_tokens (see the note at the top of ai_service.py), so a
    budget under the reasoning demand comes back as empty content with
    finish_reason=length even though the model had an answer — the
    production failure behind ADR 0129, where the plan's 8000 start AND
    its doubled 16000 retry both came back empty. Below THRESHOLD every
    reply truncates; at or above it the document comes back whole.
    """

    THRESHOLD = 20000

    def __init__(self, body):
        self.body = body
        self.payloads = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def post(self, url, headers=None, json=None):
        self.payloads.append(json)
        if (json or {}).get("max_tokens", 0) < self.THRESHOLD:
            return _Response(_completion("", finish_reason="length"))
        return _Response(_completion(self.body))


def _patch_budget_gate(monkeypatch, body):
    import ai_service
    rec = _BudgetGate(body)
    monkeypatch.setattr(ai_service.httpx, "AsyncClient", lambda *a, **k: rec)
    monkeypatch.setattr(ai_service, "OPENROUTER_API_KEY", "test")
    return rec


class TestCreativePlanBudget:
    """
    Production failure, 2026-10-13: the creative plan at max_tokens=3500
    truncated mid-object under GPT-5 Mini (reasoning tokens share the
    budget) on both the first attempt and the doubled retry, surfacing as
    "AI plan generation failed ... cut off after 7000 tokens". Same fix as
    the research and strategy budgets before it: start with headroom.

    Second production failure, 2026-11-13 (ADR 0129): at 8000 the reply
    came back as EMPTY content with finish_reason=length — and so did
    the doubled 16000 retry — after verdict steering, the certified-
    promise check and the spoken gates grew the prompt. The budget now
    lives in PLAN_MAX_TOKENS, sized at twice the largest budget observed
    to return empty, and BOTH plan calls (the draft/editorial loop and
    the craft correction, which re-sends the whole plan) route through
    it.
    """

    def test_plan_uses_a_budget_that_fits_its_schema(self):
        """Guard the number itself, scoped to this caller."""
        import ai_service
        src = (BACKEND_DIR / "ai_service.py").read_text(encoding="utf-8")
        assert ai_service.PLAN_MAX_TOKENS >= 32768, (
            f"PLAN_MAX_TOKENS is {ai_service.PLAN_MAX_TOKENS}; 16000 already "
            f"returned empty content in production on the grown plan prompt, "
            f"so the start must clear it with headroom, not match it"
        )
        assert src.count("max_tokens=PLAN_MAX_TOKENS") == 8, (
            "the plan calls — the draft/editorial loop, the craft "
            "correction, the shift correction, the answer correction, "
            "the lock-in correction (Dec 9 2026), the parity hook "
            "corrections (line gates and coverage, "
            "Dec 2 2026) and the picked-angle correction "
            "(Dec 16 2026) — must route through PLAN_MAX_TOKENS"
        )

    def test_plan_survives_a_reasoning_sized_budget(self, monkeypatch):
        """The user-visible failure becomes a result on the first attempt.

        Mirrors the rewrite budget pin (test_spoken_line_rewrite): the
        gate truncates any call whose budget is under the reasoning
        demand. The pre-fix 8000 start and its 16000 retry both sit
        under it, so the old code raises TruncatedResponse here.
        """
        import ai_service
        plan = {
            "hook_line": "Naming the feeling never worked.",
            "script": ("The suggestions helped me find the words for what I was feeling. "
                       "I understood myself better after writing the entry, and my "
                       "chest felt lighter."),
            "beat_timeline": [
                {"start": 0, "end": 3, "label": "hook",
                 "text": "Naming the feeling never worked."},
                {"start": 3, "end": 15, "label": "middle", "text": "script"},
            ],
            "visual_direction": "A person reflecting at their desk.",
            "demo_brief": "Record the emotion suggestions.",
            "voice_direction": "Conversational.",
            "sound_direction": "Voice only.",
            "claims_used": [],
        }
        rec = _patch_budget_gate(monkeypatch, json.dumps(plan))
        result = _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3}, duration_seconds=15,
        ))
        assert result["hook_line"] == plan["hook_line"]
        assert result["script"] == plan["script"]
        # The first attempt's budget already clears the truncation gate:
        # the pre-fix 8000 (and its doubled 16000 retry) both came back
        # empty with finish_reason=length.
        assert rec.payloads[0]["max_tokens"] >= _BudgetGate.THRESHOLD
        assert rec.payloads[0]["max_tokens"] == ai_service.PLAN_MAX_TOKENS

    def test_truncated_plan_recovers_on_the_doubled_retry(self, monkeypatch):
        """The user-visible failure becomes a result: one retry is enough."""
        import ai_service
        plan = {
            "hook_line": "Naming the feeling never worked.",
            "script": ("The suggestions helped me find the words for what I was feeling. "
                       "I understood myself better after writing the entry, and my "
                       "chest felt lighter."),
            "beat_timeline": [
                {"start": 0, "end": 3, "label": "hook",
                 "text": "Naming the feeling never worked."},
                {"start": 3, "end": 15, "label": "middle", "text": "script"},
            ],
            "visual_direction": "A person reflecting at their desk.",
            "demo_brief": "Record the emotion suggestions.",
            "voice_direction": "Conversational.",
            "sound_direction": "Voice only.",
            "claims_used": [],
        }
        half = '{"hook_line": "I couldn\'t name what I was feeling.', \
            '"script": "The sugg'
        rec = _patch_client(monkeypatch, [
            _completion(half, finish_reason="length"),
            _completion(json.dumps(plan)),
        ])
        result = _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3}, duration_seconds=15,
        ))
        assert result["hook_line"] == plan["hook_line"]
        assert result["script"] == plan["script"]
        # PLAN_MAX_TOKENS truncates, the doubled retry recovers, then the
        # hook candidates call runs at HOOK_CANDIDATES_MAX_TOKENS
        # (ADR 0130), the 80-bar craft correction at PLAN_MAX_TOKENS again,
        # and the script shift and answer checks at 2500 (Dec 1 / Dec 5 2026).
        assert [p["max_tokens"] for p in rec.payloads] == [32768, 65536, 6000, 32768, 2500, 2500]


class TestRewriteBudget:
    """
    Production failure, 2026-12-17: the clearer line truncated live
    again — Kasra's clearer-hook click answered "The clearer line ran
    long and was cut off before it finished." The rewrite family had
    started at REWRITE_MAX_TOKENS = 6000 since the 2026-11-13 failure
    (ADR 0129), but the rewrite prompts grew after that sizing — the
    steering blocks, the picked-angle ground, the Opening Tools — and
    the model's reasoning grew with them: the first attempt at 6000
    AND the retry at its doubled 12000 both came back cut, so the
    TruncatedResponse reached the founder. The start now stands at
    24000, twice the largest budget observed to truncate for this
    family — the family's standing rule, the same one that sized 6000
    and PLAN_MAX_TOKENS — and the retry doubles it to 48000.
    """

    def test_the_rewrite_budget_clears_the_retry_that_truncated(self):
        """Guard the number itself, and the seats that route through it."""
        import ai_service
        src = (BACKEND_DIR / "ai_service.py").read_text(encoding="utf-8")
        assert ai_service.REWRITE_MAX_TOKENS >= 24000, (
            f"REWRITE_MAX_TOKENS is {ai_service.REWRITE_MAX_TOKENS}; the "
            f"old 6000 start AND its doubled 12000 retry both truncated "
            f"live on 2026-12-17, so the start must stand at twice the "
            f"12000, not at it"
        )
        assert src.count("max_tokens=REWRITE_MAX_TOKENS") == 5, (
            "the cover suggestion, the hook rewrite, the line rewrite, "
            "the whole-script remake and the bake-off's hook correction "
            "must route through REWRITE_MAX_TOKENS"
        )
        assert src.count("Think briefly") == 4, (
            "the four founder-facing rewrite prompts — hook, line, "
            "whole script, cover — each carry the brief-thinking "
            "steering, so the budget is spent on the line, not the "
            "preamble"
        )

    def test_a_reply_that_truncated_at_the_old_budgets_lands(self, monkeypatch):
        """The user-visible failure becomes a result on the first attempt.

        The budget gate truncates any call under its reasoning demand
        (20000): the pre-fix attempts at 6000 and the doubled 12000
        both sit under it, so the old code raises TruncatedResponse
        here and the founder sees the cut-off message. At the new
        start the first attempt already clears the gate, the line
        lands, and no retry is spent.
        """
        import ai_service
        angle = {
            "user_problem": "I keep losing count of my good days",
            "hook_promise": "counting on her fingers at the mural",
            "target_audience": "people with ADHD",
        }
        body = json.dumps({"hook_line": "I'm trying to keep count of my good days."})
        rec = _patch_budget_gate(monkeypatch, body)
        result = _run(ai_service.rewrite_hook_line(
            {"brand_name": "Journal"}, angle,
            "Saturday afternoon at the mural, I keep losing count.",
            objective="address_user_problem",
        ))
        assert result == "I'm trying to keep count of my good days."
        assert len(rec.payloads) == 1, "a good reply must not cost a retry"
        assert rec.payloads[0]["max_tokens"] == ai_service.REWRITE_MAX_TOKENS
        assert rec.payloads[0]["max_tokens"] >= _BudgetGate.THRESHOLD
        prompt = rec.payloads[0]["messages"][1]["content"]
        assert "Think briefly" in prompt


class TestPlanChainReasoningEffort:
    """
    ADR 0297's ruling: the plan-and-strategy chain runs at the
    app-wide pin — Medium, the level Kasra named (ADR 0211's
    one-level-below structure, Low under Medium at ADR 0295, is
    retired after the founder's first live plan generation on the
    new model failed all three editorial attempts at Low).

    One click on Generate plan chains three to seven reasoning calls
    behind it — the plan's editorial loop, the hook bake-off and its
    correction, the craft correction, then the strategy call — and at
    the old global Max pin the founder waited 90-100+ seconds for the
    pair. The chain's call sites pass
    reasoning_effort=PLAN_CHAIN_REASONING_EFFORT ("xhigh") through
    _chat_json, the same level as the app-wide default
    (REASONING_EFFORT="xhigh"; the TestChatModelRequestShape pins
    above pin that default). The override rides the same declaration
    gate as the default (ADR 0003): the field goes only to the
    shipped slug, never to a model that did not declare it.
    """

    PLAN = {
        "hook_line": "Naming the feeling never worked.",
        "script": ("The suggestions helped me find the words for what I was feeling. "
                   "I understood myself better after writing the entry, and my "
                   "chest felt lighter."),
        "beat_timeline": [
            {"start": 0, "end": 3, "label": "hook",
             "text": "Naming the feeling never worked."},
            {"start": 3, "end": 15, "label": "middle", "text": "script"},
        ],
        "visual_direction": "A person reflecting at their desk.",
        "demo_brief": "Record the emotion suggestions.",
        "voice_direction": "Conversational.",
        "sound_direction": "Voice only.",
        "claims_used": [],
    }

    def test_the_chain_is_extra_high_and_the_default_is_extra_high(self):
        import ai_service
        assert ai_service.REASONING_EFFORT == "xhigh"
        assert ai_service.PLAN_CHAIN_REASONING_EFFORT == "xhigh"

    def test_an_overridden_call_sends_the_override(self, monkeypatch):
        import ai_service
        rec = _patch_client(monkeypatch, [_completion('{"a": 1}')])
        assert _run(ai_service._chat_json(
            "sys", "prompt", "Ctx", reasoning_effort="high")) == {"a": 1}
        assert rec.payloads[0]["reasoning_effort"] == "high"

    def test_an_override_for_another_slug_sends_no_effort_field(self, monkeypatch):
        """The override is gated exactly where the default is (ADR 0003)."""
        import ai_service
        rec = _patch_client(monkeypatch, [_completion('{"a": 1}')])
        assert _run(ai_service._chat_json(
            "sys", "prompt", "Ctx", model="z-ai/glm-5.3-flash",
            reasoning_effort="high")) == {"a": 1}
        assert "reasoning_effort" not in rec.payloads[0]

    def test_the_plan_chain_carries_its_efforts_on_every_call(self, monkeypatch):
        """Writers at extra high throughout; the closing judges at high."""
        import ai_service
        half = '{"hook_line": "I couldn\'t name what I was feeling.', \
            '"script": "The sugg'
        rec = _patch_client(monkeypatch, [
            _completion(half, finish_reason="length"),
            _completion(json.dumps(self.PLAN)),
        ])
        result = _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3}, duration_seconds=15,
        ))
        assert result["hook_line"] == self.PLAN["hook_line"]
        # The same run shape the budget pin records: the truncated
        # draft, its doubled retry, the bake-off candidates call
        # (ADR 0130), the 80-bar craft correction (ADR 0115) and
        # the script shift and answer checks (Dec 1 / Dec 5 2026).
        assert [p["max_tokens"] for p in rec.payloads] == [32768, 65536, 6000, 32768, 2500, 2500]
        # The writers reason at extra high; the two verdict-only
        # checks at the end (shift, answer) reason at high
        # since Kasra's Dec 14 2026 order (medium before, his
        # Dec 9 2026 call-budget order).
        assert [p["reasoning_effort"] for p in rec.payloads] == (
            ["xhigh"] * 4 + ["high", "high"])

    def test_the_bake_off_correction_call_carries_medium(self, monkeypatch):
        """When every candidate breaks a gate, its correction is chained too."""
        import ai_service
        script = ("At the kitchen table I speak for sixty seconds before "
                  "the day starts. My shoulders drop. I don't know what "
                  "sets off the rush in my head.")
        too_long = [
            "I am trying to say the thing that keeps slipping away from me again.",
            "I keep reaching for the words that vanish every single morning now.",
            "I want to catch the thought before it dissolves into the noise again.",
        ]
        rec = _patch_client(monkeypatch, [
            _completion(json.dumps({"hooks": too_long})),
            _completion(json.dumps(
                {"hook_line": "I keep losing count of my own thoughts."})),
        ])
        _run(ai_service._hook_bake_off(
            system_message="sys",
            draft_hook="I keep losing the words I mean to say.",
            script=script,
            hook_budget=50,
            middle_budget=220,
            hook_target=40,
            hook_seconds=3,
            duration_seconds=15,
            app_name="",
            allows_question=False,
            story_context="",
            rules_block="",
            hook_form_block="",
            promise_rule="",
        ))
        assert [p["max_tokens"] for p in rec.payloads] == [
            ai_service.HOOK_CANDIDATES_MAX_TOKENS, ai_service.REWRITE_MAX_TOKENS]
        assert [p["reasoning_effort"] for p in rec.payloads] == ["xhigh", "xhigh"]

    def test_the_strategy_call_carries_medium(self, monkeypatch):
        import ai_service
        strategy = {
            "strategy_summary": "s", "audience_problem": "p",
            "emotional_triggers": ["t"], "hook_concept": "c",
            "hook_line": "h", "hook_promise": "p", "hook_action": "a",
            "messaging_pillars": ["m"], "primary_feature": "f",
            "desired_outcome": "o", "mechanism_beat": "mb",
            "payoff_beat": "pb", "differentiation_beat": "b",
            "scene": {"location": "kitchen"},
            "performance": {"movement": "still"},
            "segments": [
                {"index": 0, "role": "hook", "seconds": 3,
                 "goal": "g", "script": "s", "action": "a"},
                {"index": 1, "role": "middle", "seconds": 17,
                 "goal": "g", "script": "s", "action": "a"},
            ],
        }
        rec = _patch_client(monkeypatch, [_completion(json.dumps(strategy))])
        result = asyncio.run(ai_service.generate_video_strategy(
            profile={"brand_name": "Test"},
            template={"name": "T", "hook_seconds": 3},
            hook_seconds=3,
        ))
        assert result["strategy_summary"] == "s"
        assert len(rec.payloads) == 1, "a good reply must not cost a retry"
        assert rec.payloads[0]["max_tokens"] == ai_service.STRATEGY_MAX_TOKENS
        assert rec.payloads[0]["reasoning_effort"] == "xhigh"


class _PostKitBudgetGate(_BudgetGate):
    """The budget gate at the post kit's reasoning demand.

    The threshold sits between the two budgets observed failing live
    and the fixed start, the way ADR 0129's pins are set: the kit's
    old 1500 start and its doubled 3000 retry both came back as
    length finishes on the mural render's History card (2026-11-16),
    so anything under 4000 truncates here and the fixed first attempt
    must already clear it.
    """

    THRESHOLD = 4000


def _patch_post_kit_gate(monkeypatch, body):
    import ai_service
    rec = _PostKitBudgetGate(body)
    monkeypatch.setattr(ai_service.httpx, "AsyncClient", lambda *a, **k: rec)
    monkeypatch.setattr(ai_service, "OPENROUTER_API_KEY", "test")
    return rec


class TestPostKitBudget:
    """
    Production failure, 2026-11-16 (ADR 0183): regenerating the mural
    render's post copy failed twice on its History card — "Post kit
    was cut off after 3000 tokens (finish_reason=length) before the
    JSON closed", then "Post kit: model returned no content
    (finish_reason=length)". The kit's visible answer is tiny
    (measured: ~94 tokens realistic, ~297 worst case under the
    validators), but the call still started at the inline 1500
    ADR 0129 named as a watch item, and the shipped model reasons at
    Max against the same budget — so the thinking spent the 1500
    start AND its doubled 3000 retry before the JSON could close.
    ADR 0129's own rule for a fired watch item: double the largest
    budget observed to fail into a named constant with a gate pin.
    Largest observed failing: 3000. The start is 6000.
    """

    PROJECT = {
        "hook_line": "You do not have a focus problem.",
        "script": "You have too many lists, and every one of them asks for you.",
        "cta": "Clear one list by hand today.",
        "objective": "address_user_problem",
        "audience": "people with too many lists",
    }
    PROFILE = {
        "id": "app-1",
        "brand_name": "FocusTimer",
        "status": "approved",
        "brand_description": "One list, not eleven.",
        "app_category": "productivity",
        "target_audience": ["people with too many lists"],
        "claims_banned": ["cures ADHD"],
    }
    KIT = {
        "caption": "I stopped fighting my phone and cleared one list instead \u2014 you?",
        "hashtags": [
            "#doomscrolling", "#productivitytok", "#productivity",
            "#FocusTimer", "#deepwork", "#phonehabits",
        ],
        # Dec 9 2026: the mock cover loses its comma — the
        # text-hook formula Kasra folded into the cover rule
        # that day bans punctuation in a cover, so a comma'd
        # reply is one the kit now refuses.
        "cover_text": "One list not eleven",
    }

    def test_post_kit_uses_a_budget_that_fits_its_reasoning(self):
        """Guard the number itself, scoped to this caller."""
        import ai_service
        src = (BACKEND_DIR / "ai_service.py").read_text(encoding="utf-8")
        assert ai_service.POST_KIT_MAX_TOKENS >= 6000, (
            f"POST_KIT_MAX_TOKENS is {ai_service.POST_KIT_MAX_TOKENS}; the "
            f"3000 doubled retry already returned length finishes in "
            f"production, so the start must clear it at twice the size, "
            f"not match it (ADR 0129)"
        )
        assert src.count("max_tokens=POST_KIT_MAX_TOKENS") == 1, (
            "the post kit call must route through POST_KIT_MAX_TOKENS"
        )

    def test_post_kit_survives_a_reasoning_sized_budget(self, monkeypatch):
        """The user-visible failure becomes a result on the first attempt.

        The gate truncates any call whose budget is under the kit's
        reasoning demand. The pre-fix 1500 start and its doubled 3000
        retry both sit under it, so the old code raises
        TruncatedResponse here — the founder's exact History error.
        """
        import ai_service
        import hashtag_volume

        async def no_counts(tags):
            return {}

        monkeypatch.setattr(hashtag_volume, "lookup_hashtag_counts", no_counts)
        rec = _patch_post_kit_gate(monkeypatch, json.dumps(self.KIT))
        result = asyncio.run(
            ai_service.generate_post_kit(self.PROJECT, self.PROFILE)
        )
        assert result["caption"] == self.KIT["caption"]
        assert len(result["hashtags"]) == 5
        assert result["cover_text"] == self.KIT["cover_text"]
        assert len(rec.payloads) == 1, "a good reply must not cost a retry"
        # The first attempt's budget already clears the truncation gate:
        # the pre-fix 1500 (and its doubled 3000 retry) both came back
        # as length finishes with no closed JSON.
        assert rec.payloads[0]["max_tokens"] >= _PostKitBudgetGate.THRESHOLD
        assert rec.payloads[0]["max_tokens"] == ai_service.POST_KIT_MAX_TOKENS


class _DirectionRefreshGate:
    """A provider whose first reply is all thought and no answer.

    Attempt one always comes back as empty content with
    finish_reason=length — the reasoning spike. A retry only lands
    if its (doubled) budget clears THRESHOLD: the recovery the live
    failure never got, because the old 500 start doubled only to
    1000, under the demand the shipped model brings to this call
    at the pinned extra-high reasoning effort (ADR 0211).
    """

    THRESHOLD = 2000

    def __init__(self, body):
        self.body = body
        self.payloads = []
        self.timeouts = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def post(self, url, headers=None, json=None):
        self.payloads.append(json)
        if len(self.payloads) == 1:
            return _Response(_completion("", finish_reason="length"))
        if (json or {}).get("max_tokens", 0) < self.THRESHOLD:
            return _Response(_completion("", finish_reason="length"))
        return _Response(_completion(self.body))


def _install_direction_transport(monkeypatch, client):
    """Stand `client` in for httpx.AsyncClient on the direction call.

    The stock doubles swallow the AsyncClient constructor kwargs;
    the direction refresh's timeout lives there (not in the payload),
    so this factory records it on the client beside the payloads.
    The client must carry a `timeouts` list.
    """
    import ai_service

    def factory(*a, **k):
        client.timeouts.append(k.get("timeout"))
        return client

    monkeypatch.setattr(ai_service.httpx, "AsyncClient", factory)
    monkeypatch.setattr(ai_service, "OPENROUTER_API_KEY", "test")
    return client


class TestDirectionRefreshBudget:
    """
    Production failure, 2026-11-20 (ADR 0241): refreshing the
    Location or Wardrobe dropdown failed with "AI direction options
    failed. Please try again." — the refresh endpoint's 502. Both
    fields are the same call, and it was the last small budget on
    ADR 0129's watch list: the ONLY model call in the app still
    starting at 500 tokens, running at the pinned extra-high
    reasoning effort (ADR 0211), so the model's reasoning alone
    could spend the 500 — and its doubled 1000 retry, the smallest
    retry in the system — before any JSON was written. _chat_json
    named it TruncatedResponse; the endpoint wrapped it as the 502.
    The ADR 0183 remedy, sized for this call: a named
    DIRECTION_REFRESH_MAX_TOKENS = 4000 (the answer is three short
    phrases; the room is for thought), the doubled retry reaching
    8000, and the timeout raised 60 → 90 to match the call's
    lightweight peers.
    """

    PROFILE = {
        "brand_name": "FocusTimer",
        "app_category": "productivity",
        "target_audience": "people with too many lists",
        "usage_moments": ["morning planning"],
        "outcome_statements": [{"outcome": "one clear list for the day"}],
        "must_not_show": [],
    }
    OPTIONS = [
        "a kitchen table by a bright window",
        "a quiet library corner with wooden shelves",
        "a park bench under tall trees",
    ]

    def test_direction_refresh_uses_a_budget_that_fits_its_reasoning(self):
        """Guard the number itself, scoped to this caller."""
        import ai_service
        src = (BACKEND_DIR / "ai_service.py").read_text(encoding="utf-8")
        assert ai_service.DIRECTION_REFRESH_MAX_TOKENS >= 4000, (
            f"DIRECTION_REFRESH_MAX_TOKENS is "
            f"{ai_service.DIRECTION_REFRESH_MAX_TOKENS}; the 500 start "
            f"and its doubled 1000 retry both returned length finishes "
            f"in production, so the start must clear the reasoning "
            f"demand with headroom, not match it (ADRs 0129/0241)"
        )
        assert src.count("max_tokens=DIRECTION_REFRESH_MAX_TOKENS") == 1, (
            "the direction refresh call must route through "
            "DIRECTION_REFRESH_MAX_TOKENS"
        )

    def test_direction_refresh_requests_the_new_budget_and_timeout(self, monkeypatch):
        """One clean reply: the payload carries the new budget, the client 90s.

        The relevance gate's judge call rides after the generation
        (Dec 5 2026): the recorder repeats its last reply, which
        carries no verdicts, so the judge stands down and the set
        is served — two payloads, the judge at its own budget and
        60s client, and no re-ask.
        """
        import ai_service
        rec = _Recorder([_completion(json.dumps({"options": self.OPTIONS}))])
        rec.timeouts = []
        _install_direction_transport(monkeypatch, rec)
        result = asyncio.run(
            ai_service.refresh_direction_options(self.PROFILE, "location")
        )
        assert result == self.OPTIONS
        assert len(rec.payloads) == 2, "one generation call and the relevance judge's call, no re-ask"
        assert rec.payloads[0]["max_tokens"] == ai_service.DIRECTION_REFRESH_MAX_TOKENS
        assert rec.payloads[1]["max_tokens"] == ai_service.DIRECTION_RELEVANCE_MAX_TOKENS
        assert rec.timeouts == [90, 60]

    def test_direction_refresh_asks_for_short_complete_labels(self, monkeypatch):
        """ADR 0337: fresh options are born inside the button's 25
        characters, each a complete phrase — the display trim is
        only the safety net, never the writer."""
        import ai_service
        rec = _Recorder([_completion(json.dumps({"options": self.OPTIONS}))])
        rec.timeouts = []
        _install_direction_transport(monkeypatch, rec)
        asyncio.run(ai_service.refresh_direction_options(self.PROFILE, "location"))
        payload = json.dumps(rec.payloads[0])
        assert "at most 25 characters" in payload
        assert "stands complete on its own" in payload

    def test_direction_refresh_location_names_only_the_place(self, monkeypatch):
        """ADR 0339 (Kasra's rule): a location option names only the
        place itself, in two or three words — no adjectives, no
        extra wording. Wardrobe carries no such rule."""
        import ai_service
        rec = _Recorder([_completion(json.dumps({"options": self.OPTIONS}))])
        rec.timeouts = []
        _install_direction_transport(monkeypatch, rec)
        asyncio.run(ai_service.refresh_direction_options(self.PROFILE, "location"))
        payload = json.dumps(rec.payloads[0])
        assert "name only the place itself" in payload
        assert "two or three words" in payload
        rec2 = _Recorder([_completion(json.dumps({"options": self.OPTIONS}))])
        rec2.timeouts = []
        _install_direction_transport(monkeypatch, rec2)
        asyncio.run(ai_service.refresh_direction_options(self.PROFILE, "wardrobe"))
        assert "name only the place itself" not in json.dumps(rec2.payloads[0])

    def test_direction_refresh_wardrobe_reads_the_current_location(self, monkeypatch):
        """Kasra's order (Nov 29 2026): a wardrobe refresh carries the
        founder's picked place and holds every outfit to it — clothing
        someone would actually wear there, sleepwear never for an
        outdoor or public place. No other field's prompt changes, and
        a wardrobe refresh with no location reads exactly as before."""
        import ai_service
        rec = _Recorder([_completion(json.dumps({"options": self.OPTIONS}))])
        rec.timeouts = []
        _install_direction_transport(monkeypatch, rec)
        asyncio.run(ai_service.refresh_direction_options(
            self.PROFILE, "wardrobe", location="Garden bench"))
        payload = json.dumps(rec.payloads[0])
        assert "Garden bench" in payload
        assert "suit that exact place" in payload
        assert "Sleepwear and at-home-only clothing" in payload

        rec2 = _Recorder([_completion(json.dumps({"options": self.OPTIONS}))])
        rec2.timeouts = []
        _install_direction_transport(monkeypatch, rec2)
        asyncio.run(ai_service.refresh_direction_options(self.PROFILE, "wardrobe"))
        assert "CURRENT LOCATION" not in json.dumps(rec2.payloads[0])

        rec3 = _Recorder([_completion(json.dumps({"options": self.OPTIONS}))])
        rec3.timeouts = []
        _install_direction_transport(monkeypatch, rec3)
        asyncio.run(ai_service.refresh_direction_options(
            self.PROFILE, "location", location="Garden bench"))
        assert "CURRENT LOCATION" not in json.dumps(rec3.payloads[0])

    def test_spoken_rules_land_the_verb(self):
        """ADR 0340 (Kasra's rule): the shared spoken-line block tells
        the generator to finish the sentence itself — a question
        carries its verb, and a verb takes its second half."""
        import ai_service
        block = ai_service._spoken_line_rules_block()
        assert "LAND THE VERB" in block
        assert "why don't my words come out right?" in block
        assert "before they slip away" in block

    def test_spoken_rules_use_no_word_twice(self):
        """ADR 0346 (Kasra's rule): the shared spoken-line block bars
        a repeated content word in the hook — his own line spent
        "drains" twice and said it once."""
        import ai_service
        block = ai_service._spoken_line_rules_block()
        assert "NO WORD TWICE" in block
        assert "why do drains hide?" in block
        assert "Grammar words" in block
        assert "synonym" in block

    def test_spoken_rules_open_on_a_verb_in_motion(self):
        """ADR 0350 (Kasra's rule, from his own line): the shared
        block opens the hook on the striving itself — a verb of
        active effort against the loss — never a bare statement
        of intent, and the verb changes with the scenario."""
        import ai_service
        block = ai_service._spoken_line_rules_block()
        assert "THE EFFORT IS A VERB IN MOTION" in block
        assert "I'm reaching to name" in block
        assert "only reports that she means to" in block
        assert "no two hooks open the same way" in block

    def test_cover_rules_carry_the_race_in_miniature(self):
        """ADR 0350 extended to the cover (Kasra: "let's do that
        on the cover text too"): the cover block compresses the
        hook's race — a verb in motion plus the loss — into its
        3 to 5 words, never a plain question or a topic label."""
        import ai_service
        block = ai_service._cover_text_rules_block()
        assert "THE RACE IN MINIATURE" in block
        assert "Chasing it before it slips" in block
        assert "never a plain question" in block

    def test_spoken_rules_score_the_open_ending_as_demo_handoff(self):
        """ADR 0348 (Kasra's dictation): the shared block ties the
        script's open last line to the Demo handoff score and bans
        the four dead forms — a quote, a narration, a repeat of the
        hook, a vague stand-in."""
        import ai_service
        block = ai_service._spoken_line_rules_block()
        assert "what Demo handoff scores" in block
        assert "never a quote, never a narration, never a repeat of" in block
        assert "never a vague stand-in" in block

    def test_direction_refresh_recovers_when_the_first_reply_is_all_thinking(self, monkeypatch):
        """The live failure becomes a result on the doubled retry.

        The gate's first reply is empty content with
        finish_reason=length — reasoning ate the budget — and a
        retry lands only if its budget clears the gate. The old
        500 start doubled to 1000, under the gate, so the old code
        raises TruncatedResponse here: the founder's exact 502.
        """
        import ai_service
        gate = _DirectionRefreshGate(json.dumps({"options": self.OPTIONS}))
        _install_direction_transport(monkeypatch, gate)
        result = asyncio.run(
            ai_service.refresh_direction_options(self.PROFILE, "wardrobe")
        )
        assert result == self.OPTIONS
        # The relevance judge's call rides last (Dec 5 2026) at its
        # own budget; the gate serves it the options reply, which
        # carries no verdicts, so the judge stands down.
        assert [p["max_tokens"] for p in gate.payloads] == [
            ai_service.DIRECTION_REFRESH_MAX_TOKENS,
            ai_service.DIRECTION_REFRESH_MAX_TOKENS * 2,
            ai_service.DIRECTION_RELEVANCE_MAX_TOKENS,
        ]
        assert gate.timeouts == [90, 90, 60]


def _worst_verdict_bundle(i):
    """A verdict bundle with every field past the prompt builder's caps.

    The section truncates hook/caption at 160 chars and the script at
    260, and shows at most 6 hashtags, so a bundle built from longer
    values renders at exactly the section's maximum line length.
    """
    return {
        "hook_line": f"Hook {i} " + "h" * 200,
        "script": f"Script {i} " + "s" * 320,
        "caption": f"Caption {i} " + "c" * 200,
        "hashtags": [f"#tag{i}{j}" + "t" * 14 for j in range(6)],
        "cover_text": None,
        "opening_visual": {"poster_url": None, "poster_path": "/api/media/posters/x.jpg",
                           "template_id": f"template-{i}-with-a-long-name",
                           "template_version": 3},
        "audio": {"model": "Kling 2.1", "model_id": "kling-2.1",
                  "voice_direction": None, "sound_direction": None},
        "context": {"angle_id": None, "angle_kind": "problem",
                    "objective": "demonstrate_feature", "duration_seconds": 18,
                    "segment_role": "hook_story"},
    }


class TestStrategyBudget:
    @pytest.mark.parametrize("camera_setup", ["handheld", "fixed"])
    def test_strategy_requests_selected_camera_and_setup_specific_final_beat(self, monkeypatch, camera_setup):
        import ai_service

        captured = {}

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            captured["prompt"] = prompt
            return {
                "strategy_summary": "s", "audience_problem": "p",
                "emotional_triggers": ["t"], "hook_concept": "c",
                "hook_line": "h", "hook_promise": "p", "hook_action": "a",
                "messaging_pillars": ["m"], "primary_feature": "f",
                "desired_outcome": "o", "mechanism_beat": "mb",
                "payoff_beat": "pb", "differentiation_beat": "b",
                "scene": {"location": "kitchen"},
                "performance": {"movement": "still"},
                "segments": [
                    {"index": 0, "role": "hook", "seconds": 3,
                     "goal": "g", "script": "s", "action": "a"},
                    {"index": 1, "role": "middle", "seconds": 17,
                     "goal": "g", "script": "s", "action": "a"},
                ],
            }

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        asyncio.run(ai_service.generate_video_strategy(
            profile={"brand_name": "Test"},
            template={"name": "T", "hook_seconds": 3},
            hook_seconds=3, camera_setup=camera_setup,
        ))
        prompt = captured["prompt"]
        from generation_planning import SELFIE_STARTING_SHOT, FIXED_STARTING_SHOT
        if camera_setup == "fixed":
            assert FIXED_STARTING_SHOT in prompt
            assert "Camera stays locked" in prompt
            # ADR 0219 reverses ADR 0216: no set-down staging reaches a
            # fixed strategy — the take opens on the presenter already
            # in frame, never on a phone being placed.
            assert "SET-DOWN" not in prompt
            assert "sets the phone" not in prompt
            assert "already running" not in prompt
            # ADR 0219: a fixed scene is indoors, stated where the scene
            # is written — an interior, never outdoors or in transit,
            # with an outdoor moment moved to the nearest indoor setting.
            assert "THE SCENE IS INDOORS" in prompt
            assert "never outdoors" in prompt
            assert "nearest indoor setting" in prompt
            assert SELFIE_STARTING_SHOT not in prompt
            assert "same distance from the face" not in prompt
            assert "whole phone" in prompt
            return
        assert SELFIE_STARTING_SHOT in prompt
        # The set-down reversal and the indoor rule are both fixed-only:
        # neither reaches a handheld strategy prompt (ADR 0219).
        assert "SET-DOWN OPENING" not in prompt
        assert "THE SCENE IS INDOORS" not in prompt
        assert "1.1 metres" not in prompt
        assert '"direction": "left or right"' in prompt
        assert "when the story begins" not in prompt.lower()
        assert "same distance from the face" not in prompt
        assert "Do not push in, pull back, or zoom" not in prompt
        assert '"at":' not in prompt
        assert "Final 1-2s" in prompt
        # A selfie render ends on a physical beat: the camera is the phone in
        # their hand, so no phone or camera can be reached toward, held, raised
        # or shown, and no action needs a second free hand (ADR 0093, 0097).
        assert "the camera is the phone in their hand" in prompt
        assert "NEVER reach toward, hold, raise or show a phone or camera" in prompt
        assert "second free hand" in prompt
        assert "chosen per render" in prompt
        assert "raise the phone into view" not in prompt
        assert "whole phone" not in prompt
        assert "screen to her" not in prompt
        assert "eyes on it" not in prompt
        assert "about a metre away" in prompt
        # The strategy-side handheld paragraph restates the same framing the
        # render prompt carries (ADR 0108: one framing, not two), so its
        # never-crop rule covers the hair too (ADR 0213). This fragment is
        # unique to that paragraph — the verbatim starting shot does not
        # contain it — so the pin cannot pass on the shot alone.
        assert "no push in, pull back, or zoom, never crop the hair" in prompt
        assert "do not show a screen" in prompt
        assert "NEVER write a call to action" in prompt

    @pytest.mark.parametrize("camera_setup", ["handheld", "fixed"])
    def test_plan_prompt_carries_the_indoor_rule_for_fixed_only(self, monkeypatch, camera_setup):
        # ADR 0219: the plan is where the location is first written, so
        # the fixed setup's indoor rule is stated in the plan prompt
        # itself — a fixed plan is born indoors instead of being
        # corrected by the strategy or the render.
        import ai_service
        plan = {
            "hook_line": "Naming the feeling never worked.",
            "script": ("The suggestions helped me find the words for what I was feeling. "
                       "I understood myself better after writing the entry, and my "
                       "chest felt lighter."),
            "beat_timeline": [
                {"start": 0, "end": 3, "label": "hook",
                 "text": "Naming the feeling never worked."},
                {"start": 3, "end": 15, "label": "middle", "text": "script"},
            ],
            "visual_direction": "A person reflecting at their desk.",
            "demo_brief": "Record the emotion suggestions.",
            "voice_direction": "Conversational.",
            "sound_direction": "Voice only.",
            "claims_used": [],
        }
        rec = _patch_client(monkeypatch, [_completion(json.dumps(plan))])
        _run(ai_service.generate_creative_plan(
            profile={"brand_name": "B"}, template={"name": "T", "hook_seconds": 3},
            duration_seconds=15, camera_setup=camera_setup,
        ))
        text = "\n".join(
            str(message.get("content") or "")
            for payload in rec.payloads
            for message in payload.get("messages", [])
        )
        if camera_setup == "fixed":
            assert "FIXED CAMERA" in text
            assert "must be INDOORS" in text
            assert "never outdoors" in text
        else:
            assert "must be INDOORS" not in text
            assert "FIXED CAMERA" not in text

    @pytest.mark.parametrize("camera_setup", ["handheld", "fixed"])
    def test_plan_prompt_fits_the_action_to_the_room_for_fixed_only(self, monkeypatch, camera_setup):
        # ADR 0233 extends ADR 0219 from place to activity: a fixed plan
        # must stage actions that can happen in the room, restaging an
        # outdoor activity as its indoor-plausible equivalent — and the
        # rule is fixed-only, so a handheld plan prompt never carries it.
        import ai_service
        plan = {
            "hook_line": "Naming the feeling never worked.",
            "script": ("The suggestions helped me find the words for what I was feeling. "
                       "I understood myself better after writing the entry, and my "
                       "chest felt lighter."),
            "beat_timeline": [
                {"start": 0, "end": 3, "label": "hook",
                 "text": "Naming the feeling never worked."},
                {"start": 3, "end": 15, "label": "middle", "text": "script"},
            ],
            "visual_direction": "A person reflecting at their desk.",
            "demo_brief": "Record the emotion suggestions.",
            "voice_direction": "Conversational.",
            "sound_direction": "Voice only.",
            "claims_used": [],
        }
        rec = _patch_client(monkeypatch, [_completion(json.dumps(plan))])
        _run(ai_service.generate_creative_plan(
            profile={"brand_name": "B"}, template={"name": "T", "hook_seconds": 3},
            duration_seconds=15, camera_setup=camera_setup,
        ))
        text = "\n".join(
            str(message.get("content") or "")
            for payload in rec.payloads
            for message in payload.get("messages", [])
        )
        if camera_setup == "fixed":
            assert "THE ACTION MUST FIT THE ROOM" in text
            assert "pacing by a large window" in text
            assert "only bedroom-plausible actions" in text
            assert "The spoken words never change" in text
        else:
            assert "THE ACTION MUST FIT THE ROOM" not in text

    @pytest.mark.parametrize("camera_setup", ["handheld", "fixed"])
    def test_strategy_prompt_fits_the_action_to_the_room_for_fixed_only(self, monkeypatch, camera_setup):
        # ADR 0233: the strategy writes the hook_action and the segment
        # actions the render performs, so the activity-fit rule is stated
        # in its indoor block too — fixed-only, like the place rule.
        import ai_service

        captured = {}

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            captured["prompt"] = prompt
            return {
                "strategy_summary": "s", "audience_problem": "p",
                "emotional_triggers": ["t"], "hook_concept": "c",
                "hook_line": "h", "hook_promise": "p", "hook_action": "a",
                "messaging_pillars": ["m"], "primary_feature": "f",
                "desired_outcome": "o", "mechanism_beat": "mb",
                "payoff_beat": "pb", "differentiation_beat": "b",
                "scene": {"location": "kitchen"},
                "performance": {"movement": "still"},
                "segments": [
                    {"index": 0, "role": "hook", "seconds": 3,
                     "goal": "g", "script": "s", "action": "a"},
                    {"index": 1, "role": "middle", "seconds": 17,
                     "goal": "g", "script": "s", "action": "a"},
                ],
            }

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        asyncio.run(ai_service.generate_video_strategy(
            profile={"brand_name": "Test"},
            template={"name": "T", "hook_seconds": 3},
            hook_seconds=3, camera_setup=camera_setup,
        ))
        prompt = captured["prompt"]
        if camera_setup == "fixed":
            assert "THE ACTION MUST FIT THE ROOM" in prompt
            assert "pacing by a large window" in prompt
            assert "only bedroom-plausible actions" in prompt
        else:
            assert "THE ACTION MUST FIT THE ROOM" not in prompt

    def test_camera_beat_keeps_only_direction_and_a_short_gesture(self):
        import ai_service

        strategy = ai_service.normalize_strategy({
            "camera_beat": {"at": 99, "direction": " LEFT ",
                            "gesture": "a small puzzled head tilt", "arc": 0.09},
        })
        assert strategy["camera_beat"] == {
            "direction": "left", "gesture": "a small puzzled head tilt",
        }
        assert set(ai_service.STRATEGY_CAMERA_BEAT_JSON_SCHEMA["properties"]) == {"direction", "gesture"}
        assert ai_service.STRATEGY_CAMERA_BEAT_JSON_SCHEMA["properties"]["direction"]["enum"] == ["left", "right"]

    def test_camera_gesture_is_short_without_splitting_a_word(self):
        import ai_service

        gesture = ai_service.normalize_strategy({
            "camera_beat": {"direction": "right", "gesture": "a slight head tilt " * 20},
        })["camera_beat"]["gesture"]
        assert len(gesture) <= 90
        assert ("a slight head tilt " * 20).startswith(gesture)
        assert not gesture.endswith("ti")

    @pytest.mark.parametrize("direction", ["left", "right"])
    def test_normalization_preserves_each_orbit_direction(self, direction):
        import ai_service

        beat = ai_service.normalize_strategy({"camera_beat": {
            "direction": direction, "gesture": "a small relieved smile",
        }})["camera_beat"]
        assert beat == {"direction": direction, "gesture": "a small relieved smile"}

    def test_invalid_orbit_direction_names_the_next_step(self):
        import ai_service

        with pytest.raises(ValueError, match="regenerate the strategy"):
            ai_service.normalize_strategy({"camera_beat": {
                "direction": "up", "gesture": "a small relieved smile",
            }})

    def test_strategy_uses_a_budget_that_fits_its_schema(self):
        """
        Guard the number itself. The strategy object is the largest in the
        codebase, and 4000 tokens is what produced the production failure.
        ADR 0129: the start also sat below the 16000 the creative plan
        proved can return empty at Max reasoning effort on a verdict-grown
        prompt, so the budget lives in STRATEGY_MAX_TOKENS now, at twice
        the old 12288 start.
        """
        import ai_service
        src = (BACKEND_DIR / "ai_service.py").read_text(encoding="utf-8")
        assert ai_service.STRATEGY_MAX_TOKENS >= 24576, (
            f"STRATEGY_MAX_TOKENS is {ai_service.STRATEGY_MAX_TOKENS}; the "
            f"schema needs headroom for thinking tokens on top of ~45 JSON "
            f"values, and 12288 sat below a proven-insufficient budget"
        )
        assert 'context="Video strategy"' in src
        assert src.count("max_tokens=STRATEGY_MAX_TOKENS") == 1, (
            "the strategy call must route through STRATEGY_MAX_TOKENS"
        )

    def test_strategy_survives_a_reasoning_sized_budget(self, monkeypatch):
        """First attempt clears the gate; no recovery retry is spent.

        The strategy has not been seen emptying in production yet, but
        its old 12288 start sat below the budget the plan proved
        insufficient (ADR 0129) while carrying the largest schema in
        the codebase — the pin is that the FIRST attempt already
        budgets for the reasoning, exactly as the rewrite pin does.
        """
        import ai_service
        strategy = {
            "strategy_summary": "s", "audience_problem": "p",
            "emotional_triggers": ["t"], "hook_concept": "c",
            "hook_line": "h", "hook_promise": "p", "hook_action": "a",
            "messaging_pillars": ["m"], "primary_feature": "f",
            "desired_outcome": "o", "mechanism_beat": "mb",
            "payoff_beat": "pb", "differentiation_beat": "b",
            "scene": {"location": "kitchen"},
            "performance": {"movement": "still"},
            "segments": [
                {"index": 0, "role": "hook", "seconds": 3,
                 "goal": "g", "script": "s", "action": "a"},
                {"index": 1, "role": "middle", "seconds": 17,
                 "goal": "g", "script": "s", "action": "a"},
            ],
        }
        rec = _patch_budget_gate(monkeypatch, json.dumps(strategy))
        result = asyncio.run(ai_service.generate_video_strategy(
            profile={"brand_name": "Test"},
            template={"name": "T", "hook_seconds": 3},
            hook_seconds=3,
        ))
        assert result["strategy_summary"] == "s"
        assert len(rec.payloads) == 1, "a good reply must not cost a retry"
        assert rec.payloads[0]["max_tokens"] >= _BudgetGate.THRESHOLD
        assert rec.payloads[0]["max_tokens"] == ai_service.STRATEGY_MAX_TOKENS

    def test_the_prompt_bounds_value_length(self):
        """
        A budget is a backstop, not the fix. The prompt also has to ask for
        concise values, or every strategy costs a retry.

        The opening's physical performance is the one deliberate exemption: it is
        written as ordered timed beats, and a 25-word cap would cut it back to
        the generic gesture this change exists to replace.
        """
        src = (BACKEND_DIR / "ai_service.py").read_text(encoding="utf-8")
        assert "Keep every string value under 25 words" in src
        assert "no markdown fence" in src
        assert "may run to about 45 words" in src

    def test_the_prompt_demands_a_physical_pattern_interrupt_opening(self, monkeypatch):
        """
        The render cannot invent an opening: it films the beats the strategy
        writes. So the strategy prompt has to ask for them by body part, timed,
        with the expression treated as an action rather than as a description of
        the face, which the founder's photograph owns.
        """
        import ai_service

        captured = {}

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            captured["prompt"] = prompt
            return {
                "strategy_summary": "s", "audience_problem": "p",
                "emotional_triggers": ["t"], "hook_concept": "c",
                "hook_line": "h", "hook_promise": "p", "hook_action": "a",
                "messaging_pillars": ["m"], "primary_feature": "f",
                "desired_outcome": "o", "mechanism_beat": "mb",
                "payoff_beat": "pb", "differentiation_beat": "b",
                "scene": {"location": "kitchen"},
                "performance": {"movement": "still"},
                "segments": [{"index": 0, "role": "hook", "seconds": 3,
                              "goal": "g", "script": "s", "action": "a"},
                             {"index": 1, "role": "middle", "seconds": 17,
                              "goal": "g", "script": "s", "action": "a"}],
            }

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        asyncio.run(ai_service.generate_video_strategy(
            profile={
                "brand_name": "ShiftLog",
                "brand_description": "Shift logging for healthcare workers.",
                "app_category": "Productivity",
                "usage_moments": ["the end of a night shift"],
            },
            template={"name": "T", "hook_seconds": 3},
            hook_seconds=3,
        ))
        prompt = captured["prompt"]

        assert "PATTERN INTERRUPT" in prompt
        for requirement in (
            "first frame must already be moving",
            "first half-second",
            "Never a neutral pose",
            "escalate",
            "posture and shoulders",
            "brows",
            "aimed at the lens",
            "own situation",
            "only the middle resolves",
        ):
            assert requirement in prompt, f"opening rule missing: {requirement}"
        # The appearance prohibition still governs: expression is an action, and
        # the photograph is the only authority on who the person is.
        assert "Say what the face does, never what the face is" in prompt
        assert "may run to about 45 words" in prompt

    def test_the_prompt_frames_the_pitch_as_outcomes_not_features(self, monkeypatch):
        """
        The middle earns the download by describing what changes for the
        viewer, not what the app contains. The prompt has to demand the
        translation explicitly -- "focus on benefits" alone kept the feature
        list and appended adjectives -- and it has to scope the outcome
        language to the mechanism and payoff moments, never the hook.
        """
        import ai_service

        captured = {}

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            captured["prompt"] = prompt
            return {
                "strategy_summary": "s", "audience_problem": "p",
                "emotional_triggers": ["t"], "hook_concept": "c",
                "hook_line": "h", "hook_promise": "p", "hook_action": "a",
                "messaging_pillars": ["m"], "primary_feature": "f",
                "desired_outcome": "o", "mechanism_beat": "mb",
                "payoff_beat": "pb", "differentiation_beat": "b",
                "scene": {"location": "kitchen"},
                "performance": {"movement": "still"},
                "segments": [{"index": 0, "role": "hook", "seconds": 3,
                              "goal": "g", "script": "s", "action": "a"},
                             {"index": 1, "role": "middle", "seconds": 17,
                              "goal": "g", "script": "s", "action": "a"}],
            }

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        asyncio.run(ai_service.generate_video_strategy(
            profile={
                "brand_name": "Sleeply",
                "brand_description": "A sleep app.",
                "app_category": "Health & Fitness",
                "core_features": ["sleep timer"],
                "desired_outcomes": ["Falling asleep faster"],
                "outcome_statements": [{
                    "outcome": "fall asleep without checking your phone",
                    "who_feels_it": "night-time scrollers",
                    "from_feature": "sleep timer",
                    "how_it_helps": "the wind-down starts itself",
                }],
            },
            template={"name": "T", "hook_seconds": 3},
            hook_seconds=3,
        ))
        prompt = captured["prompt"]

        for requirement in (
            # The translate step, with the worked example.
            "Translate every feature",
            "helps you fall asleep",
            "without checking your phone",
            # The two pitch moments, in order, scoped to the middle.
            "MECHANISM moment",
            "PAYOFF moment",
            "the hook has neither",
            "The hook stays attention-only",
            # Source precedence: linked statements first, derivation last.
            "outcome_statements first",
            "Never invent an outcome",
            # Benefits, not promises: the existing guarantee rule governs.
            "Benefits, not promises",
        ):
            assert requirement in prompt, f"pitch rule missing: {requirement}"
        # The schema asks for the moments, so the model must write them back.
        assert '"mechanism_beat"' in prompt
        assert '"payoff_beat"' in prompt
        # primary_feature stays the feature: it grounds the video, it does
        # not pitch it.
        assert '"primary_feature": "the ONE feature this video shows' in prompt

    def test_the_strategy_schema_sets_delivery_from_this_video(self, monkeypatch):
        """
        Delivery has no numeric knob on any provider — the only lever is the
        prose the strategy model writes into voice_delivery. It is set from
        this video's own objective, audience and angle emotion now, never from
        one energetic default baked into every clip (ADR 0102).
        """
        import ai_service

        captured = {}

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            captured["prompt"] = prompt
            return {
                "strategy_summary": "s", "audience_problem": "p",
                "emotional_triggers": ["t"], "hook_concept": "c",
                "hook_line": "h", "hook_promise": "p", "hook_action": "a",
                "messaging_pillars": ["m"], "primary_feature": "f",
                "desired_outcome": "o", "mechanism_beat": "mb",
                "payoff_beat": "pb", "differentiation_beat": "b",
                "scene": {"location": "kitchen"},
                "performance": {"movement": "still"},
                "segments": [{"index": 0, "role": "hook", "seconds": 3,
                              "goal": "g", "script": "s", "action": "a"},
                             {"index": 1, "role": "middle", "seconds": 17,
                              "goal": "g", "script": "s", "action": "a"}],
            }

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        asyncio.run(ai_service.generate_video_strategy(
            profile={"brand_name": "Sleeply"},
            template={"name": "T", "hook_seconds": 3},
            hook_seconds=3,
        ))
        assert "this video's objective, audience and angle emotion" in captured["prompt"]

    def test_the_strategy_schema_defaults_to_unpolished_handheld_look(self, monkeypatch):
        """
        The visual_style schema hint is the only lever on the look: whatever it
        names, the model writes into scene.visual_style, and the scene lock
        then enforces exactly that on the render. Polished studio footage
        reads as an ad on TikTok and dies there, so the hint must ask for a
        natural, amateur, handheld look up front. Otherwise every strategy
        defaults to polished UGC and the founder pays for a render that looks
        like marketing. The filming device is called the camera, never the
        phone, so the model does not draw one in the character's hand.
        """
        import ai_service

        captured = {}

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            captured["prompt"] = prompt
            return {
                "strategy_summary": "s", "audience_problem": "p",
                "emotional_triggers": ["t"], "hook_concept": "c",
                "hook_line": "h", "hook_promise": "p", "hook_action": "a",
                "messaging_pillars": ["m"], "primary_feature": "f",
                "desired_outcome": "o", "mechanism_beat": "mb",
                "payoff_beat": "pb", "differentiation_beat": "b",
                "scene": {"location": "kitchen"},
                "performance": {"movement": "still"},
                "segments": [{"index": 0, "role": "hook", "seconds": 3,
                              "goal": "g", "script": "s", "action": "a"},
                             {"index": 1, "role": "middle", "seconds": 17,
                              "goal": "g", "script": "s", "action": "a"}],
            }

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        asyncio.run(ai_service.generate_video_strategy(
            profile={"brand_name": "Sleeply"},
            template={"name": "T", "hook_seconds": 3},
            hook_seconds=3,
        ))
        assert "polished UGC" not in captured["prompt"]
        assert "never polished" in captured["prompt"]
        assert "natural amateur handheld camera footage" in captured["prompt"]
        assert "phone UGC" not in captured["prompt"]

    def test_a_fully_populated_prompt_stays_under_a_ceiling(self, monkeypatch):
        """
        The guard I promised and did not write the first time.

        Prompt length is not itself the budget problem -- the prompt is an input
        and 8192 covers the completion. It is a proxy for the thing that actually
        bites: every field the prompt asks for is a value the model must write
        back, so growing the request grows the reply, and the reply is what gets
        truncated. The strategy schema is already the largest in the codebase
        and 4000 tokens produced a real production failure, so this measures a
        worst case -- every field filled to its cap, the approved plan attached,
        whole-video verdict bundles at their prompt cap -- and fails with the
        measured number, so raising the ceiling is a decision made with the
        figure in hand rather than a shrug.
        """
        import ai_service

        captured = {}

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            captured["prompt"] = prompt
            return {
                "strategy_summary": "s", "audience_problem": "p",
                "emotional_triggers": ["t"], "hook_concept": "c",
                "hook_line": "h", "hook_promise": "p", "hook_action": "a",
                "messaging_pillars": ["m"], "primary_feature": "f",
                "desired_outcome": "o", "mechanism_beat": "mb",
                "payoff_beat": "pb", "differentiation_beat": "b",
                "cta_strategy": "c", "scene": {"location": "kitchen"},
                "performance": {"movement": "still"},
                "segments": [{"index": 0, "role": "hook", "seconds": 5,
                              "goal": "g", "script": "s", "action": "a"}],
                "continuity_contract": {
                    "established": [], "must_not_change": [], "do_not_repeat": [],
                },
            }

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)

        # Eight items per list: that is the cap APP_PROFILE_LIST_KEYS applies on
        # the way in, so it is the true worst case rather than a generous one.
        eight = [f"item {i}" for i in range(1, 9)]
        asyncio.run(ai_service.generate_video_strategy(
            profile={
                "brand_name": "ShiftLog",
                "brand_description": "Shift logging for healthcare workers.",
                "app_category": "Productivity",
                "platforms": ["iOS", "Android"],
                "core_features": eight,
                "primary_use_cases": eight,
                "problems_solved": eight,
                "icp_segments": eight,
                "desired_outcomes": eight,
                # Six linked statements: the normalizer's cap, so the worst
                # case rather than a generous one. Leaving this out would
                # understate the real maximum now that every prompt carries it.
                "outcome_statements": [
                    {
                        "outcome": f"Benefit number {i} in the viewer's own terms",
                        "who_feels_it": "hospital nurses working rotating shifts",
                        "from_feature": "item 1",
                        "how_it_helps": f"How the solution works as a benefit, number {i}",
                    }
                    for i in range(6)
                ],
                "known_limitations": "iOS and Android only; no offline mode yet.",
                "must_not_show": eight,
                "usage_moments": eight,
                "proof_moment": "One tap and the shift is on the log",
                # Six is the normalizer's cap, so six is the worst case rather
                # than a generous guess. Leaving this field out of the fixture
                # would have made the ceiling test measure a profile that no
                # real profile resembles.
                "viewer_objections": [
                    {
                        "objection": f"Objection {i}",
                        "what_they_do_now": f"The alternative they use today, number {i}",
                        "honest_answer": f"The honest answer from the facts, number {i}",
                    }
                    for i in range(6)
                ],
                "target_audience": "hospital nurses working rotating shifts",
            },
            template={
                "name": "Stop Doing This", "category": "problem",
                "opening_structure": "Name the mistake.", "hook_seconds": 5,
                "continuation_structure": "Then the fix.", "cta_pattern": "Try it",
                "visual_style": "Talking head.", "camera_pacing": "Steady.",
            "content_slots": {f"slot{i}": f"value{i}" for i in range(1, 9)},
            "required_assets": ["character_reference"],
            # The anonymous trend aggregate a research-published template
            # carries. Part of the worst case: it is a prompt section, and its
            # absence from this fixture would understate the real maximum.
            "trend_evidence": json.dumps({
                "has_signal": True,
                "sample_size": 40,
                "median_view_band": "100K-1M",
                "median_engagement_band": "typical (5-10%)",
                "recency_band": "under 48h",
            }),
        },
            angle={
                "kind": "problem", "label": "Too many lists",
                "target_audience": "nurses", "user_problem": "paperwork",
                "hook_promise": "less admin", "app_feature": "one-tap logging",
                "desired_emotion": "relief", "recommended_cta": "Try it free",
                "claims_to_respect": ["works offline"],
            },
            objective="address_user_problem", hook_seconds=5,
            total_duration=30, tone="calm", brand_voice="plain, tired, warm",
            # The worst case for the one feedback section the prompt still
            # carries (ADR 0124): verdict bundles at the prompt cap, three
            # per side, every field past the section builder's truncation
            # limits, so the rendered lines are at their true maximum.
            verdict_feedback={
                "total": 6, "up": 3, "down": 3, "ready": True,
                "up_bundles": [_worst_verdict_bundle(i) for i in range(3)],
                "down_bundles": [_worst_verdict_bundle(i) for i in range(3)],
                "shared": {"templates": [], "angle_kinds": [], "objectives": []},
            },
            plan={
                "hook_line": "h", "cta": "c", "feature_emphasis": "f",
                "visual_direction": "v", "voice_direction": "vd",
                "sound_direction": "sd",
                "beat_timeline": [
                    {"start": i * 5, "end": i * 5 + 5, "beat": f"beat {i}"}
                    for i in range(4)
                ],
            },
            # The recent-script lessons at their caps (Kasra's
            # order, Dec 1 2026): four judged scripts, each script
            # and loss at the block's own truncation limits — the
            # worst case the section can render.
            recent_scripts=[
                {"script": "s" * 260, "loss": "L" * 240}
                for _ in range(4)
            ],
        ))

        prompt = captured["prompt"]
        # Measured worst case, with every list at its cap, six viewer objections,
        # six outcome statements and the anonymous trend aggregate.
        #
        # The number has moved five times now -- 13,692 before the objections,
        # 15,226 after, 20,675 after the outcome layer (linked statements in
        # every prompt plus the pitch rules that consume them), then the true
        # 22,499 at HEAD -- and four of those moved *because* the fixture was
        # corrected, not because the ceiling was raised. Two earlier versions of
        # this test used a round number picked without measuring and let a real
        # inflation through, so the figure quoted in the failure message is the
        # one to trust.
        #
        # This move is a raise, and it is deliberate and measured. HEAD measured
        # 22,499 against a 22,500 ceiling -- 1 character of headroom, so a quoted
        # 21,065 nobody had re-measured. Every spoken line now has to be held to
        # the same craft rules in BOTH prompts, and the strategy writes its own
        # hook_line and section scripts whenever it has no approved plan to bind
        # to. Withholding them there would leave exactly the draft this change
        # exists to fix. The block is 1,077 characters, so the ceiling moves by
        # a measured 2,000 to 24,500: ~250 tokens of prompt against the 8,192
        # output budget the schema already needs headroom in, which is the trade
        # this makes and the reason it is affordable.
        #
        # ADR 0084 raises it again, measured: 24,499 -> 25,499 (+1,000) for the
        # ANGLE SCENE rule that pins scene, lighting and hook_action to the
        # angle's opening moment. Without it the strategy drifted to the
        # template's or look's indoor/night setting. 26,500 keeps ~1,000 of
        # headroom for the next measured change.
        #
        # ADR 0090 raises it once more, measured: 26,729 -> 27,500 (+~770) for
        # the OPENING'S FIRST BEAT IS A VISIBLE MOVE rule and its wording in
        # the hook_action and section-action schema lines. The opening now
        # must show a clearly visible movement inside the first 1-2 seconds,
        # stated in the prompt rather than left to chance. 27,500 keeps ~770
        # of headroom for the next measured change.
        #
        # ADR 0092 raises it again, measured: 27,932 -> 28,500 (+~570) for the
        # scene-agreement rules: Location names the place only with lighting
        # and time of day in Lighting, Props and Movement are complete lists
        # built from the actions and the timeline, and the three viewer lines
        # are written from the viewer's point of view. 28,500 keeps ~570 of
        # headroom for the next measured change.
        #
        # ADR 0101 raises it once more, measured: 28,537 -> 29,000 (+~460) for
        # the hook voice rule: the HOOK bullet now asks for the problem said TO
        # or ABOUT the viewer with 'I' at most once. The plan's editorial loop
        # enforces the same line, and 29,000 keeps ~460 of headroom for the
        # next measured change.
        #
        # ADR 0105 raises it again, measured: 29,000 -> 31,000 (+~1,400) for
        # the middle-voice rules: the middle continues the hook as one spoken
        # thought, answers its question in the first clause, uses plain spoken
        # language with one lived detail, and ends on its strongest line, with
        # a say-it-out-loud self-check. 31,000 keeps ~600 of headroom.
        #
        # ADR 0106 raises it once more, measured: 31,000 -> 32,000 (+~950) for
        # the statement-hook default and the two-beat middle: the HOOK bullet
        # now defaults to a statement naming the viewer's feeling or situation,
        # unless the plan requests a question format, and the middle is two
        # beats max (one action, then one lingering thought) on the arc
        # problem, then insight, then the shift. 32,000 keeps ~950 of headroom.
        #
        # HOOK FORM raises it again, measured: 32,000 -> 33,500 (+~1,300) for
        # choosing the hook's spoken form from the angle/problem and naming
        # the last few generations' forms so the next one varies. 33,500
        # keeps ~1,200 of headroom for the next measured change.
        #
        # REAL PERSON, HOLDING THE VIEWER raises it once more, measured:
        # 33,771 against the 33,500 ceiling. Kasra's read-aloud rule joins
        # the shared spoken-line block as a 416-char bullet — one person
        # talking to their phone, no repeated or filler words, no forced
        # slang, nothing written or ad-style, no run-ons, the question in
        # the hook only, the script ending on its strongest concrete line,
        # and a read-it-out-loud rewrite pass before returning. The ceiling
        # moves by a measured 750 to 34,250, keeping ~480 of headroom.
        #
        # Kasra's three line rules (Nov 12) raise it again, measured:
        # 33,696 -> 34,133 (+437, exactly the shared block's growth) for
        # NAME THE MOMENT (the hook names a time or a place, never 'halfway
        # down this path'), one idea per sentence with softeners like
        # 'I keep thinking' cut, and the ending rule merged into one line —
        # the strongest concrete line is the one that opens the discovery,
        # so the demo feels like the answer. 34,133 leaves only ~120 of
        # headroom under 34,250, so the ceiling moves by a measured 500
        # to 34,750, keeping ~620.
        #
        # The SCRIPT BAR (middle script only; hook line untouched) raises it
        # again, measured: 34,133 -> 34,833 (+~700) for the 8-or-9 bar — one
        # real person to their phone, answer the hook first, one visual
        # detail, filler ('just'/'really'/'actually') and metaphor ('stops
        # winning') bans, generic/softener/vague cuts, a connected no-question
        # ending and the read-it-out-loud pass. The ceiling moves by a
        # measured 500 to 35,250, keeping ~417 of headroom.
        #
        # Kasra's question-ending fix (Nov 12) raises it once more,
        # measured: 34,833 -> 35,633 (+800, exactly the shared block's
        # growth 3,926 -> 4,726) for three strengthenings in
        # _spoken_line_rules_block: the last line stays on the hook's own
        # subject and names what is still unknown in the story's own terms
        # as a statement, never switching to a new topic in the final line;
        # the hook and the script are one text for repeated words ('still
        # felt wrong' in the hook, 'not wrong' in the script is the same
        # word spent twice); and a spoken line never uses the app's own
        # feature names ('now reflections sound like me' — say 'what I
        # wrote' instead). The ceiling moves by a measured 1,000 to
        # 36,250, keeping ~620 of headroom.
        #
        # ADR 0124 raises it again, measured: 35,633 -> 40,816 (+5,183)
        # for swapping the prompt's feedback section. The profile-feedback
        # counts and the posted-performance note leave (~450 rendered
        # chars), and the whole-video verdict section enters at its cap:
        # six frozen bundles — three that worked, three that didn't — each
        # rendered as one line with its fields truncated (hook/caption
        # 160, script 260, six hashtags), plus the header that names the
        # 5–7-verdict firming note. The bundles are the founder's own past
        # words coming back as steering, which is the trade this makes:
        # ~1,300 more prompt tokens against the same output budget, spent
        # on the only feedback that can actually say what went out. The
        # ceiling moves by a measured 5,250 to 41,500, keeping ~680 of
        # headroom.
        #
        # ADR 0135 raises it again, measured: 40,816 -> 42,153 (+1,337,
        # exactly the shared block's growth 4,726 -> 6,063) for the HOOK
        # POWER bullet — the five hook rules (first person lived feeling,
        # resolution withheld, one statement, felt detail over verdict
        # words, the moment rule doubled) taught with the founder's own
        # scored pairs (7/20, 12/20, 13/20 and the strong shape). The
        # block rides in every prompt that writes a hook, strategy
        # included, because a strategy with no approved plan writes its
        # own hook line. The ceiling moves by a measured 1,300 to
        # 42,800, keeping ~650 of headroom.
        #
        # ADR 0167 raises it again, measured: 42,221 -> 43,102 (+881,
        # exactly the shared block's growth 6,062 -> 6,943) for the
        # sharpened hook rules — NAME THE MOMENT tightened to the
        # script's own moment in the hook's first words, the new HOOK
        # SENTENCE bullet (one complete sentence that parses on the
        # first read), and HOOK POWER's meta ban extended to pages and
        # the act of naming. The scorer does not change (Kasra's
        # explicit order); the generator carries the fix, so the block
        # grows in every prompt that writes a hook, strategy included.
        # The ceiling moves by a measured 950 to 43,750, keeping ~650
        # of headroom.
        #
        # ADR 0182 raises it again, measured: 43,102 -> 44,040 (+938 —
        # the shared block's growth 6,943 -> 7,739, plus the ANGLE +
        # GOAL block's place line) for the goal-opening doctrine: NAME
        # THE MOMENT's place half is superseded, so the hook opens with
        # what she is trying to do — the video's selected goal as a
        # plain first-person trying-line — and never names or announces
        # the place, which the viewer can already see. The scorer does
        # not change (Kasra's standing order); the generator carries
        # the doctrine, so the block grows in every prompt that writes
        # a hook, strategy included. The ceiling moves by a measured
        # 1,000 to 44,750, keeping ~710 of headroom.
        #
        # ADR 0187 raises it again, measured: 44,040 -> 46,244 (+2,204)
        # for the behavior-direction block (1,728 chars, shared with the
        # plan prompt) plus the strengthened hook_action and section-action
        # schema lines: the opening movement is rapid, already underway in
        # the first frame, physically performs the script's central action
        # through the channel this story calls for — never a resting pose,
        # a hand sitting on the chest, or a slow settle — and the piece
        # closes on a sharp beat with the opening's energy. The scorer
        # does not change (Kasra's standing order); the generator carries
        # the rule, so the block grows in every prompt that writes
        # behavior direction. The ceiling moves by a measured 2,250 to
        # 47,000, keeping ~750 of headroom.
        #
        # ADR 0201 raises it again, measured: 46,244 -> 47,813 (+1,569,
        # exactly the shared block's growth 7,739 -> 9,308) for the
        # craft-gap rules the founder ordered on Nov 18 2026: the hook
        # names its cost in the same sentence, both lines are finished
        # sentences, the script opens inside its scene and answers in
        # its first sentence, no sentence runs past 18 words, and the
        # payoff is never a vague stand-in. The scorer does not change
        # (Kasra's standing order); the generator carries the lessons,
        # so the block grows in every prompt that writes spoken lines,
        # strategy included. The ceiling moves by a measured 1,600 to
        # 48,600, keeping ~790 of headroom.
        #
        # ADR 0340 adds Kasra's LAND THE VERB passage to the same
        # block (+430 chars; the fully populated prompt now measures
        # 48,978), so the ceiling moves by a measured 900 to 49,500,
        # keeping ~520 of headroom.
        #
        # ADR 0346 adds NO WORD TWICE and ADR 0348 the Demo handoff
        # sharpening to the same block (the fully populated prompt
        # now measures 49,624), so the ceiling moves by a measured
        # 700 to 50,200, keeping ~575 of headroom.
        #
        # Kasra's one-object rule (Nov 29 2026, his own dictated
        # sentence) adds the ONE OBJECT, VERBS THAT FIT bullet to
        # the same block (+2,035 chars, exactly the block's growth
        # 11,096 -> 13,131): the middle names a plain picturable
        # effort, one object is held from start to end, every verb
        # fits its object literally, a middle that needs a second
        # read is rewritten inside the same generation — and the
        # bullet carries his universal structure with it (the 8.5
        # pattern: a grounded body signal, a verb in motion, one
        # object, a live-race end), which the Focus, Shape
        # and Opening picks modulate and never break. The fully
        # populated prompt now measures 52,139, so the ceiling
        # moves by a measured 2,550 to 52,750, keeping ~610 of
        # headroom.
        #
        # Kasra's script-shift order (Dec 1 2026) grows it again,
        # measured: 52,139 -> 55,041 (+2,902) for two things. The
        # recent-scripts lessons enter as a section of their own —
        # the app's last four judged scripts at the block's caps
        # (260 chars of script, 240 of stored loss, ~2,320 rendered
        # with its header) — the founder's own past words coming
        # back as steering, the ADR 0124 trade made for scripts.
        # And the shared block's arc text is restated as a hard
        # two-sentence ending (~+580 across the block and this
        # prompt's own arc line): the shift in its own sentence,
        # second from last, the last sentence only the open
        # wonder. The ceiling moves by a measured 2,950 to 55,700,
        # keeping ~660 of headroom.
        # Kasra's question-generation order (Dec 5 2026) grows the
        # shared block once more, measured: the block itself grows
        # by exactly 900 (13,542 -> 14,442) for the WHEN THE HOOK IS
        # A QUESTION bullet — HOOK FORM said when to choose a
        # question but nothing said what a chosen question must do,
        # so the bullet states it beside the choice rule: one real
        # concern from the profile/angle's named pain, asked the
        # way she asks it in the moment, built on the universal
        # structure with the trying and its cost (ADR 0344), so the
        # demo that follows lands as its answer. The fully
        # populated prompt now measures 55,249, so the ceiling
        # moves by a measured 150 to 55,850, keeping ~600 of
        # headroom.
        #
        # Kasra's grounding order (Dec 6 2026) grows the shared
        # block once more, measured: the block itself grows by
        # exactly 1,673 (14,442 -> 16,115) for three bullets at its
        # head — THE PROBLEM IS THE SUBJECT (the hook's subject is
        # the potential user's biggest problem: the picked angle's
        # recorded problem is the ground, the profile's audience
        # lines shape its voicing, and the Shape pick governs the
        # form only), NAME THE PROBLEM IN PLAIN WORDS (the problem
        # named the way a person says it out loud, his worked pair
        # — 'I can't find the words for how I feel' over 'I'm
        # losing the words for how I feel' — standing as the
        # example), and BEFORE THE APP (the hook spoken from
        # before she knew the app or any solution existed). The
        # fully populated prompt now measures 56,922, so the
        # ceiling moves by a measured 1,700 to 57,550, keeping
        # ~630 of headroom.
        #
        # Kasra's Dec 9 2026 combined order grows the shared
        # block and this prompt once more, measured: the block's
        # hook bullet is restated for the hook's own next step
        # (the Dec 6 withholding law repealed by Kasra himself)
        # and gains THE LOCK-IN BLOCK bullet — the sentences
        # after the hook confirm its promise and land one
        # recorded proof detail early — and the Energy pick's
        # block joins this prompt beside the behavior block.
        # The fully populated prompt now measures 59,912, so the
        # ceiling moves by a measured 3,000 to 60,550, keeping
        # ~640 of headroom.
        #
        # Kasra's Dec 9 2026 order for the last Kallaway tips
        # grows both once more, measured: the shared block gains
        # the POWER PHRASE bullet (+813 — one fresh, twisted,
        # high-punch phrase of one to three words in the hook
        # line, a soft steer with plain words winning every
        # fight), and the VISUAL BEAT block joins this prompt
        # beside the Energy block (+554 with its newline — the
        # opening's one planned visual hook, planned into the
        # hook action for this scene and this hook's object).
        # The fully populated prompt now measures 61,279, so the
        # ceiling moves by a measured 1,400 to 61,950, keeping
        # ~670 of headroom.
        #
        # Kasra's Dec 11 2026 combined order grows the shared
        # block once more, measured: the block itself grows by
        # exactly 1,408 (19,238 -> 20,646) for the verb-fit law
        # inside HOOK POWER (the verb's pace must fit the Moment
        # and Result picks — a quiet Result may open still and
        # plain, racing never the default reach) and the
        # both-ends settled-loss law beside END MID-RACE (a
        # completed-loss opening refused the same way, the cost
        # riding only as a live 'before it…' threat). The fully
        # populated prompt now measures 62,687, so the ceiling
        # moves by a measured 1,400 to 63,350, keeping ~660 of
        # headroom.
        #
        # Kasra's Dec 17 2026 order removes the one-object rule
        # whole (the Nov 29 2026 entry above): the shared block's
        # ONE OBJECT bullet is restated as PLAIN EFFORT, VERBS
        # THAT FIT — the plain effort, the literal verb-fit law
        # and the universal structure stand, the object thread
        # is gone — and the block shrinks by a measured 294
        # (20,646 -> 20,352); the VISUAL BEAT block shrinks with
        # it (553 -> 500 free, 805 -> 735 fixed) as the object
        # leaves the beat's menu. The fully populated prompt now
        # measures 62,665, so the ceiling stands at 63,350,
        # keeping ~685 of headroom.
        CEILING = 63_350
        assert len(prompt) <= CEILING, (
            f"fully-populated strategy prompt is {len(prompt)} chars "
            f"(~{len(prompt) // 4} tokens), over the {CEILING} ceiling. "
            f"Every field added here is a value the model must "
            f"write back, and a truncated strategy is a 502 the founder cannot fix."
        )
        for rule in ("THE MIDDLE IS TWO BEATS MAX",
                     "WRITE THE MIDDLE AS SPOKEN WORDS, NOT APP COPY",
                     "SHOW ONE LIVED DETAIL, NOT A SUMMARY",
                     "END ON THE STRONGEST LINE"):
            assert rule in prompt, f"the middle-voice rule {rule!r} is missing from the strategy prompt"

    def test_strategy_budget_grew_and_retries_three_times(self, monkeypatch):
        """8192 truncated twice and still 502'd; the fix is a larger floor
        plus a third attempt, not another blind retry at the same size."""
        import ai_service

        captured = {}

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            captured.update(kwargs)
            return {
                "strategy_summary": "s", "audience_problem": "p",
                "emotional_triggers": ["t"], "hook_concept": "c",
                "hook_line": "h", "hook_promise": "p", "hook_action": "a",
                "messaging_pillars": ["m"], "primary_feature": "f",
                "desired_outcome": "o", "mechanism_beat": "mb",
                "payoff_beat": "pb", "differentiation_beat": "b",
                "scene": {"location": "kitchen"},
                "performance": {"movement": "still"},
                "segments": [{"index": 0, "role": "hook", "seconds": 5,
                              "goal": "g", "script": "s", "action": "a"}],
            }

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        asyncio.run(ai_service.generate_video_strategy(
            profile={"brand_name": "Sleeply"},
            template={"name": "T"},
            hook_seconds=3,
        ))
        assert captured.get("max_tokens", 0) >= 24576, (
            f"strategy floor is {captured.get('max_tokens')}; 12288 sat "
            "below the 16000 the creative plan proved can return empty "
            "at Max reasoning effort (ADR 0129)"
        )
        assert captured.get("attempts", 0) >= 3, (
            f"strategy retries is {captured.get('attempts')}; a second "
            "truncation at 49152 must get one more shortened attempt"
        )

    def test_script_bar_governs_the_middle_and_leaves_the_hook(self, monkeypatch):
        """The 8-or-9 bar is prompt-only for the middle script; the hook
        line's form/wording rules must survive verbatim beside it."""
        import ai_service

        captured = {}

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            captured["prompt"] = prompt
            return {
                "strategy_summary": "s", "audience_problem": "p",
                "emotional_triggers": ["t"], "hook_concept": "c",
                "hook_line": "h", "hook_promise": "p", "hook_action": "a",
                "messaging_pillars": ["m"], "primary_feature": "f",
                "desired_outcome": "o", "mechanism_beat": "mb",
                "payoff_beat": "pb", "differentiation_beat": "b",
                "scene": {"location": "kitchen"},
                "performance": {"movement": "still"},
                "segments": [{"index": 0, "role": "hook", "seconds": 5,
                              "goal": "g", "script": "s", "action": "a"}],
            }

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        asyncio.run(ai_service.generate_video_strategy(
            profile={"brand_name": "Sleeply"},
            template={"name": "T"},
            hook_seconds=3,
        ))
        prompt = captured["prompt"]
        for needle in ("8 or 9", "answering the hook", "stops winning",
                       "middle script only", "hook line is untouched"):
            assert needle in prompt, f"script bar piece {needle!r} is missing"
        # Hook writing rules survive beside the bar: form choice and the
        # hook's own length/word floor are not swallowed by it.
        assert "HOOK FORM" in prompt
        assert "hook_line" in prompt

    def test_the_schema_still_asks_for_a_bounded_number_of_values(self):
        """
        The same concern counted directly rather than through prompt length.

        Was pinned on CONTINUATION_BEATS, which was the one part of the schema
        that scaled with a constant: pinning it is what stopped a future edit
        from quietly asking for twenty beats and paying for it in truncation
        retries.

        That constant is gone. A video is ONE render with exactly TWO sections —
        the hook and the middle — so the number is structural rather than a
        budget: a third section would be the product demo, which this workflow
        does not generate. What still has to hold is that the count is exactly
        two, that the two roles are the ones everything downstream reads, and
        that normalization cannot hand back more than the schema asked for.
        """
        import ai_service
        assert ai_service.GENERATED_SECTIONS == 2, (
            f"GENERATED_SECTIONS is {ai_service.GENERATED_SECTIONS}. It used to be "
            f"CONTINUATION_BEATS, a tunable budget; it is now structural — a third "
            f"generated section is a product demo, and the demo is the founder's own "
            f"recording attached afterwards."
        )
        assert ai_service.SECTION_ROLES == ("hook", "middle")
        # Truncation cannot rescue an over-long reply either: anything past the
        # second section is dropped rather than written out.
        assert ai_service.normalize_strategy({
            "hook_line": "h",
            "segments": [
                {"index": i, "role": "hook", "seconds": 3,
                 "goal": f"g{i}", "script": f"s{i}", "action": f"a{i}"}
                for i in range(9)
            ],
        })["segments"] == [
            {"index": 0, "role": "hook", "seconds": 3,
             "goal": "g0", "script": "s0", "action": "a0"},
            {"index": 1, "role": "middle", "seconds": 3,
             "goal": "g1", "script": "s1", "action": "a1"},
        ]


class TestStrategyEndpointError:
    """The endpoint must name truncation rather than leaking a JSON message."""

    @pytest.fixture(scope="class")
    @classmethod
    def api(cls):
        tmpdir = importlib.import_module("tempfile").mkdtemp(prefix="tiktok-strategy-err-")
        os.environ["TURSO_DATABASE_URL"] = ""
        os.environ["OPENROUTER_API_KEY"] = "test-key-not-real"
        os.environ["CLERK_JWKS_URL"] = ""
        os.environ.pop("VIDEO_MODEL_DEFAULT", None)
        os.environ.pop("VIDEO_MODEL_ALLOWLIST", None)
        if "server" in sys.modules:
            del sys.modules["server"]
        server = importlib.import_module("server")
        server.DB_PATH = Path(tmpdir) / "test.db"
        server.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        original = (server.pipeline.VIDEOS_DIR, server.pipeline.GENERATED_DIR)
        server.pipeline.VIDEOS_DIR = Path(tmpdir) / "videos"
        server.pipeline.GENERATED_DIR = Path(tmpdir) / "generated"
        server.pipeline.VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
        asyncio.run(server.init_db())
        yield server
        server.pipeline.VIDEOS_DIR, server.pipeline.GENERATED_DIR = original

    def _project(self, api):
        from models import (
            ApproveAppProfileRequest, BrandProfileCreateRequest,
            CreateStudioProjectRequest,
        )
        profile = _run(api.create_brand(payload=BrandProfileCreateRequest(
            brand_name="Truncation", app_category="Productivity",
            brand_description="A focus timer for people who stall on starting.",
            core_features=["Task timer", "Reminders"],
            usage_moments=["Starting a task they have been avoiding"],
            outcome_statements=[{
                "outcome": "Starting without stalling on setup",
                "who_feels_it": "people who stall on starting",
                "from_feature": "Task timer",
                "how_it_helps": "The timer starts in one tap so there is nothing to set up",
            }],
        ), user_id="anonymous"))
        _run(api.approve_app_profile(
            profile_id=profile["id"], payload=ApproveAppProfileRequest(),
            user_id="anonymous"))
        template = _run(api.list_templates(user_id="anonymous"))["templates"][0]
        project = _run(api.create_studio_project(payload=CreateStudioProjectRequest(
            brand_profile_id=profile["id"], template_id=template["id"]),
            user_id="anonymous"))
        return project["id"]

    def test_truncation_is_reported_as_a_length_problem(self, api, monkeypatch):
        from fastapi import HTTPException
        from models import GenerateStrategyRequest
        from ai_service import TruncatedResponse

        async def boom(**kwargs):
            raise TruncatedResponse(
                "Video strategy was cut off after 8192 tokens (finish_reason=length) "
                "before the JSON closed"
            )

        monkeypatch.setattr(api, "generate_video_strategy", boom)
        project_id = self._project(api)
        with pytest.raises(HTTPException) as err:
            _run(api.generate_project_strategy(
                project_id=project_id, payload=GenerateStrategyRequest(),
                user_id="anonymous"))
        assert err.value.status_code == 502
        message = str(err.value.detail)
        assert "cut off" in message
        assert "valid JSON" not in message
        assert "length problem" in message

    def test_refusal_is_reported_as_a_refusal(self, api, monkeypatch):
        """
        A model that declines the prompt must not surface as a JSON error:
        the founder would retry a request that fails the same way every
        time, instead of reporting it.
        """
        from fastapi import HTTPException
        from models import GenerateStrategyRequest
        from ai_service import ModelRefusal

        async def boom(**kwargs):
            raise ModelRefusal("Video strategy returned no JSON object")

        monkeypatch.setattr(api, "generate_video_strategy", boom)
        project_id = self._project(api)
        with pytest.raises(HTTPException) as err:
            _run(api.generate_project_strategy(
                project_id=project_id, payload=GenerateStrategyRequest(),
                user_id="anonymous"))
        assert err.value.status_code == 502
        message = str(err.value.detail)
        assert "declined" in message
        assert "valid JSON" not in message

    def test_any_other_failure_still_reports_itself(self, api, monkeypatch):
        from fastapi import HTTPException
        from models import GenerateStrategyRequest

        async def boom(**kwargs):
            raise RuntimeError("Video strategy missing required fields: {'character'}")

        monkeypatch.setattr(api, "generate_video_strategy", boom)
        project_id = self._project(api)
        with pytest.raises(HTTPException) as err:
            _run(api.generate_project_strategy(
                project_id=project_id, payload=GenerateStrategyRequest(),
                user_id="anonymous"))
        assert "missing required fields" in str(err.value.detail)


class TestPlanIsForcedToTwoSections:
    """
    The plan's beat timeline is the video's spine, and it is read straight into
    the render prompt. A video is ONE render with exactly two sections — a hook
    and a middle — so a four-beat hook/problem/demo/cta timeline would render a
    product demonstration and a closing ask in footage that is supposed to stop
    at the moment the presenter reaches for their phone.

    The prompt asks for two beats and the schema names only those two labels.
    This pins that the correction actually happens where the shape is known,
    because a model returning the old four-beat shape is strongly represented in
    its training and nothing downstream would stop it.
    """

    def _plan(self, beats, hook_seconds=3, duration=15):
        import ai_service
        return ai_service._enforce_two_sections(beats, hook_seconds)

    def test_the_old_four_beat_shape_is_folded_down_to_two(self):
        """
        The four-beat hook/problem/demo/cta arc a model returns from habit comes
        back as two sections, so there is no third beat for the render to film
        and no timeline whose length reserves seconds for a demo or a close.

        The SHAPE is corrected, and so are the WORDS of the two beats that were
        only ever a demonstration and a close. Correcting the labels while
        keeping their prose was the earlier behaviour, and it left "Show the
        timer" and "Try it free" sitting in the middle's text — which goes
        verbatim into the render prompt. So a demo gets dropped on the floor
        even while the story beats are kept, because a workflow that must not
        generate a product demo cannot inherit one from a beat's text.
        """
        import ai_service
        beats = ai_service._normalize_beats([
            {"start": 0, "end": 3, "label": "hook", "text": "Open hard"},
            {"start": 3, "end": 7, "label": "problem", "text": "The friction"},
            {"start": 7, "end": 13, "label": "demo", "text": "Show the timer"},
            {"start": 13, "end": 15, "label": "cta", "text": "Try it free"},
        ], 15)
        out = self._plan(beats)
        assert [b["label"] for b in out] == ["hook", "middle"]
        assert out[0]["text"] == "Open hard"
        assert out[0]["start"] == 0 and out[0]["end"] == 3
        assert out[1]["start"] == 3
        # Nothing survives as a separately-timed third or fourth beat.
        assert len(out) == 2
        # The story the model actually told is kept.
        assert "The friction" in out[1]["text"]
        # The demonstration and the call to action are not, in any form.
        blob = " ".join(str(b.get("text") or "") for b in out)
        assert "Show the timer" not in blob
        assert "Try it free" not in blob

    def test_the_middle_absorbs_the_remainder(self):
        out = self._plan([
            {"start": 0, "end": 3, "label": "hook", "text": "h"},
            {"start": 3, "end": 8, "label": "middle", "text": "m"},
            {"start": 8, "end": 15, "label": "extra", "text": "e"},
        ])
        assert len(out) == 2
        assert out[0]["end"] == 3
        assert out[1]["start"] == 3

    def test_a_hook_only_plan_is_left_alone_rather_than_invented(self):
        """
        One section is a real possibility — a model that returned a hook and
        nothing else has said less, not more. Padding the middle with invented
        text would be worse than letting the prompt state what is missing.
        """
        out = self._plan([{"start": 0, "end": 3, "label": "hook", "text": "h"}])
        assert [b["label"] for b in out] == ["hook"]

    def test_an_unlabelled_arc_is_not_thrown_away(self):
        out = self._plan([
            {"start": 0, "end": 2, "label": "", "text": "first"},
            {"start": 2, "end": 15, "label": "", "text": "then this"},
        ])
        assert [b["label"] for b in out] == ["hook", "middle"]
        assert out[1]["text"] == "then this"

    def test_junk_is_survivable(self):
        assert self._plan([]) == []
        assert self._plan(None) == []
        assert self._plan(["not a dict", None]) == []


def _run(coro):
    return asyncio.run(coro)


class TestGeneratedStoryRepair:
    @staticmethod
    def _plan(hook, script):
        return {
            "hook_line": hook, "script": script,
            "beat_timeline": [
                {"start": 0, "end": 3, "label": "hook", "text": hook},
                {"start": 3, "end": 15, "label": "middle", "text": script},
            ],
            "visual_direction": "A person reflecting at their desk.",
            "demo_brief": "Record the emotion suggestions.",
            "voice_direction": "Conversational.", "sound_direction": "Voice only.",
            "claims_used": [],
        }

    def test_overlong_hook_is_rewritten_not_split_into_fragments(self, monkeypatch):
        import ai_service
        bad = self._plan(
            "Unable to find words for feelings in the moment; hear suggested emotion words.",
            "It suggested emotion words and Body sensation mapping. Find words for feelings "
            "you couldn’t name before and leave an entry feeling more understood.",
        )
        good = self._plan(
            "Naming what I felt never worked.",
            "The suggestions helped me name the feeling. I left the entry "
            "understanding myself better, and the tight knot in my chest "
            "had loosened at last.",
        )
        rec = _patch_client(monkeypatch, [
            _completion(json.dumps(bad)), _completion(json.dumps(good)),
        ])
        result = _run(ai_service.generate_creative_plan(
            profile={"brand_name": "Journal", "core_features": ["Emotion suggestions"]},
            template={"name": "T", "hook_seconds": 3}, duration_seconds=15,
        ))
        assert result["hook_line"] == good["hook_line"]
        assert result["script"] == good["script"]
        assert len(rec.payloads) == 8  # +1 hook candidates call (ADR 0130), +1 script shift check (Dec 1 2026), +1 hook coverage check (parity, Dec 2 2026), +1 script answer check (Dec 5 2026), +1 script lock-in check (Dec 9 2026)
        correction = rec.payloads[1]["messages"][1]["content"]
        assert bad["hook_line"] in correction
        assert "Rewrite" in correction
        assert "60" in correction and "180" in correction

    def test_already_short_fragments_are_rewritten_together(self, monkeypatch):
        import ai_service
        bad = self._plan(
            "End-of-day thoughts go uncaptured because typing feels like.",
            "a chore—one spoken minute. I felt understood.",
        )
        good = self._plan(
            "Typing my thoughts felt like a chore.",
            "I spoke instead. The reflection helped me understand what was "
            "on my mind, and the weight I carried into the evening felt "
            "lighter than before.",
        )
        rec = _patch_client(monkeypatch, [
            _completion(json.dumps(bad)), _completion(json.dumps(good)),
        ])
        result = _run(ai_service.generate_creative_plan(
            profile={"brand_name": "Journal"}, template={"hook_seconds": 3},
            duration_seconds=15,
        ))
        assert result["hook_line"] == good["hook_line"]
        assert result["script"] == good["script"]
        assert len(rec.payloads) == 6  # +1 hook candidates call (ADR 0130), +1 script shift check (Dec 1 2026), +1 script answer check (Dec 5 2026)

    def test_oversized_middle_is_rewritten_without_losing_its_resolution(self, monkeypatch):
        import ai_service
        bad = self._plan(
            "Naming the feeling never worked.",
            "I tried describing the day in detail, but I kept circling around the same "
            "thoughts without getting anywhere. " * 4 + "The suggestions helped me find the words.",
        )
        good = self._plan(
            bad["hook_line"],
            "The suggestions helped me find the words. I understood the "
            "feeling instead of circling around it, and the evening opened "
            "up a little more than before.",
        )
        rec = _patch_client(monkeypatch, [
            _completion(json.dumps(bad)), _completion(json.dumps(good)),
        ])
        result = _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3}, duration_seconds=15,
        ))
        assert result["hook_line"] == good["hook_line"]
        assert result["script"] == good["script"]
        assert len(rec.payloads) == 6  # +1 hook candidates call (ADR 0130), +1 script shift check (Dec 1 2026), +1 script answer check (Dec 5 2026)

    def test_grammatical_preposition_endings_do_not_trigger_retries(self, monkeypatch):
        import ai_service
        good = self._plan(
            "I used to feel like that.",
            "Now I know what that feeling was like. The words came slower "
            "than I wanted, but they came, and they were mine. Writing is "
            "something I look forward to.",
        )
        rec = _patch_client(monkeypatch, [_completion(json.dumps(good))])
        result = _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3}, duration_seconds=15,
        ))
        assert result["hook_line"] == good["hook_line"]
        assert result["script"] == good["script"]
        assert len(rec.payloads) == 5  # +1 hook candidates call (ADR 0130), +1 script shift check (Dec 1 2026), +1 script answer check (Dec 5 2026)

    def test_repeated_bad_drafts_fail_without_returning_chopped_copy(self, monkeypatch):
        import ai_service
        bad = self._plan("Unable to find words; hear.", "suggested emotion words.")
        rec = _patch_client(monkeypatch, [_completion(json.dumps(bad))])
        with pytest.raises(RuntimeError, match="complete.*spoken"):
            _run(ai_service.generate_creative_plan(
                profile={}, template={"hook_seconds": 3}, duration_seconds=15,
            ))
        # Two editorial attempts since Kasra's Dec 9 2026
        # call-budget order (three before it).
        assert len(rec.payloads) == 2, "editorial retries must be bounded"

    def test_clean_connected_draft_is_unchanged_without_extra_call(self, monkeypatch):
        import ai_service
        good = self._plan(
            "Naming the feeling never worked.",
            "The suggestions helped me find the words for what I was feeling. "
            "I understood myself better after writing the entry, and my "
            "chest felt lighter.",
        )
        rec = _patch_client(monkeypatch, [_completion(json.dumps(good))])
        result = _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3}, duration_seconds=15,
        ))
        assert result["hook_line"] == good["hook_line"]
        assert result["script"] == good["script"]
        assert len(rec.payloads) == 5  # +1 hook candidates call (ADR 0130), +1 script shift check (Dec 1 2026), +1 script answer check (Dec 5 2026)
        prompt = rec.payloads[0]["messages"][1]["content"]
        assert "MIDDLE ONLY" in prompt
        assert "full spoken script for BOTH" not in prompt
        assert "SELF-REVIEW" in prompt


class TestScriptBand:
    """
    Kasra's sizing rule for generated scripts (ADR 0255, Nov 21 2026).

    The live failure: a generated script arrived at 172 characters against
    the band his video's shape allows, reached the render, and the prompt
    guard refused the spend — the script should never have been delivered
    at that length, and a short one is the same defect in the other
    direction. For the standard shape (a middle whose target is the full
    150 — any middle of ten seconds or more) a delivered script lands
    INSIDE its band: 140 to 155 characters at the 150 target, over the
    band rewritten like over the ceiling, under the band rewritten like
    any other hard defect, and a draft that never lands refused after the
    bounded attempts rather than shipped.
    """

    HOOK = "Naming the feeling never worked."
    UNDER = (
        "The suggestions helped me find the words. I understood myself "
        "better after writing the entry."
    )
    INBAND = (
        "The suggestions helped me find the words for what I was feeling. "
        "I understood myself better after writing the entry, and my chest "
        "felt lighter."
    )
    OVERBAND = INBAND + " The evening felt quieter."

    def test_fixture_lengths_are_the_shapes_they_claim(self):
        assert len(self.UNDER) < 140
        assert 140 <= len(self.INBAND) <= 155
        assert 155 < len(self.OVERBAND) <= 180

    def test_an_under_band_script_is_rewritten_into_the_band(self, monkeypatch):
        import ai_service
        bad = TestGeneratedStoryRepair._plan(self.HOOK, self.UNDER)
        good = TestGeneratedStoryRepair._plan(self.HOOK, self.INBAND)
        rec = _patch_client(monkeypatch, [
            _completion(json.dumps(bad)), _completion(json.dumps(good)),
        ])
        result = _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3}, duration_seconds=15,
        ))
        assert result["script"] == self.INBAND
        correction = rec.payloads[1]["messages"][1]["content"]
        assert "EDITORIAL CORRECTION" in correction
        assert "140" in correction and "155" in correction

    def test_an_over_band_script_is_rewritten_into_the_band(self, monkeypatch):
        import ai_service
        bad = TestGeneratedStoryRepair._plan(self.HOOK, self.OVERBAND)
        good = TestGeneratedStoryRepair._plan(self.HOOK, self.INBAND)
        rec = _patch_client(monkeypatch, [
            _completion(json.dumps(bad)), _completion(json.dumps(good)),
        ])
        result = _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3}, duration_seconds=15,
        ))
        assert result["script"] == self.INBAND
        correction = rec.payloads[1]["messages"][1]["content"]
        assert "EDITORIAL CORRECTION" in correction

    def test_a_script_that_never_lands_in_band_is_refused(self, monkeypatch):
        import ai_service
        bad = TestGeneratedStoryRepair._plan(self.HOOK, self.UNDER)
        rec = _patch_client(monkeypatch, [_completion(json.dumps(bad))])
        with pytest.raises(RuntimeError, match="complete, fitting spoken sentences"):
            _run(ai_service.generate_creative_plan(
                profile={}, template={"hook_seconds": 3}, duration_seconds=15,
            ))
        # Two editorial attempts since Kasra's Dec 9 2026
        # call-budget order (three before it).
        assert len(rec.payloads) == 2, "editorial retries must be bounded"

    def test_short_shapes_have_no_band(self, monkeypatch):
        """A seven-second middle's target is its ceiling (105): there is no
        150 target for a band to bracket, so a complete shorter script is
        delivered exactly as before — no correction call is spent on it."""
        import ai_service
        plan = TestGeneratedStoryRepair._plan(self.HOOK, self.UNDER)
        rec = _patch_client(monkeypatch, [_completion(json.dumps(plan))])
        result = _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3}, duration_seconds=10,
        ))
        assert result["script"] == self.UNDER
        for payload in rec.payloads:
            assert "EDITORIAL CORRECTION" not in payload["messages"][1]["content"]

    def _strategy_reply(self, middle_script):
        import ai_service
        strategy = {key: "x" for key in ai_service.REQUIRED_STRATEGY_KEYS}
        strategy.update({
            "scene": {}, "performance": {},
            "segments": [
                {"seconds": 3, "goal": "g", "script": "A short hook line.", "action": "a"},
                {"seconds": 12, "goal": "g", "script": middle_script, "action": "a"},
            ],
            "messaging_pillars": [], "emotional_triggers": [],
        })
        return strategy

    def test_a_planless_strategy_over_its_ceiling_is_refused(self, monkeypatch):
        """The strategy generator is a script producer too: with no approved
        plan to bind, its own section scripts are the words a render speaks,
        and it accepted them at any length — the prompt stated the ceilings
        and nothing enforced them (ADR 0255)."""
        import ai_service

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            return self._strategy_reply("y" * 300)

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        with pytest.raises(RuntimeError, match="ceiling"):
            _run(ai_service.generate_video_strategy(
                profile={}, template={}, hook_seconds=3, total_duration=15,
            ))

    def test_a_planless_strategy_with_fitting_words_is_delivered(self, monkeypatch):
        import ai_service

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            return self._strategy_reply("A short middle line.")

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        result = _run(ai_service.generate_video_strategy(
            profile={}, template={}, hook_seconds=3, total_duration=15,
        ))
        assert result["segments"][1]["script"] == "A short middle line."

    def test_a_remake_under_the_band_gets_one_correction(self, monkeypatch):
        """The whole-script remake is a generation too: bounded below by the
        band as well as above by the ceiling, with bounded corrections
        before it refuses (ADR 0255; three attempts since ADR 0303)."""
        import ai_service
        replies = iter([{"line": "The words helped."}, {"line": self.INBAND}])
        prompts = []

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            prompts.append(prompt)
            return next(replies)

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        result = _run(ai_service.rewrite_whole_script(
            {}, None, self.UNDER,
            hook_line=self.HOOK, max_chars=180, min_chars=140,
        ))
        assert result == self.INBAND
        assert "140" in prompts[1]

    def test_a_remake_over_the_ceiling_twice_still_lands(self, monkeypatch):
        """ADR 0303: the remake runs three attempts and its first prompt
        names an aim inside the band — Sonnet 5.5's first live remake
        ran past the 180 ceiling on both of the old loop's two
        attempts and the founder was told to try again or edit it
        himself, for a length the instruction never gave a target
        inside the edges."""
        import ai_service
        replies = iter([
            {"line": "y" * 200}, {"line": "y" * 190}, {"line": self.INBAND}])
        prompts = []

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            prompts.append(prompt)
            return next(replies)

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        result = _run(ai_service.rewrite_whole_script(
            {}, None, self.UNDER,
            hook_line=self.HOOK, max_chars=180, min_chars=140,
        ))
        assert result == self.INBAND
        assert len(prompts) == 4  # +1 script shift check on the accepted remake (Dec 1 2026)
        assert "160" in prompts[0]

    def test_a_remake_that_stays_under_the_band_is_refused(self, monkeypatch):
        import ai_service

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            return {"line": "The words helped."}

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        with pytest.raises(ai_service.RewriteRefusal, match="140"):
            _run(ai_service.rewrite_whole_script(
                {}, None, self.UNDER,
                hook_line=self.HOOK, max_chars=180, min_chars=140,
            ))


class TestSpokenLineCraft:
    """
    The two spoken lines are held to the same craft rules in BOTH prompts: the
    plan and the strategy. The strategy matters as much as the plan because it
    writes its own hook_line and section scripts whenever it has no approved
    plan to bind to — which is the draft that reaches a founder unrevised.

    The prompt is only half of it. The other half is that a draft which breaks
    these rules is rewritten rather than accepted, and that a genuinely good
    draft is not: a check that fires on a real customer line turns one bad plan
    into no plan at all, because the retry raises after its third attempt.
    """

    SRC = (BACKEND_DIR / "ai_service.py").read_text(encoding="utf-8")

    def test_the_rules_reach_both_prompts(self, monkeypatch):
        import ai_service
        prompts = []

        async def capture(system_message, prompt, context, **kwargs):
            prompts.append((context, prompt))
            return {
                "hook_line": "Naming what I felt never worked.",
                "script": "One sentence each night helped me understand the pattern. I stopped guessing what the day had done to me, and the tight feeling in my chest eased.",
                "beat_timeline": [{"start": 0, "end": 3, "label": "hook", "text": "t"}],
                "visual_direction": "v", "demo_brief": "d",
                "voice_direction": "vd", "sound_direction": "sd", "claims_used": [],
            }

        monkeypatch.setattr(ai_service, "_chat_json", capture)
        _run(ai_service.generate_creative_plan(
            profile={"brand_name": "Journal"}, template={"name": "T", "hook_seconds": 3},
            duration_seconds=15,
        ))

        # Every WRITING prompt in the chain carries the rules. The
        # script shift check (Dec 1 2026) and the script answer
        # check (Dec 5 2026) judge the settled words; they write
        # nothing, so they are not held to this.
        for context, prompt in prompts:
            if context in ("Script shift check", "Script answer check"):
                continue
            assert "SPOKEN LINE CRAFT" in prompt
            assert "OUTCOMES, NOT FEATURES" in prompt
            assert "NO PROMOTION" in prompt

    def test_a_promotional_draft_is_rewritten(self, monkeypatch):
        """A draft that asks for the download is promotion, not a customer."""
        import ai_service
        bad = {
            "hook_line": "Download the app and start feeling better.",
            "script": "Install the app. It helps you name the feeling.",
            "beat_timeline": [{"start": 0, "end": 3, "label": "hook", "text": "t"}],
            "visual_direction": "v", "demo_brief": "d",
            "voice_direction": "vd", "sound_direction": "sd", "claims_used": [],
        }
        good = dict(bad, hook_line="Naming what I felt never worked.",
                    script="One sentence each night helped me understand the pattern. I stopped guessing what the day had done to me, and the tight feeling in my chest eased.")
        rec = _patch_client(monkeypatch, [
            _completion(json.dumps(bad)), _completion(json.dumps(good)),
        ])
        result = _run(ai_service.generate_creative_plan(
            profile={"brand_name": "Journal"}, template={"name": "T", "hook_seconds": 3},
            duration_seconds=15,
        ))
        assert "download" not in result["script"].lower()
        assert len(rec.payloads) == 6  # +1 hook candidates call (ADR 0130), +1 script shift check (Dec 1 2026), +1 script answer check (Dec 5 2026)
        assert "download" in rec.payloads[1]["messages"][1]["content"]

    def test_an_ai_sounding_draft_is_rewritten(self, monkeypatch):
        """The generic openers a customer never says out loud."""
        import ai_service
        bad = {
            "hook_line": "In today's fast-paced world, feelings get lost.",
            "script": "Imagine a world where you can name them all. It helps.",
            "beat_timeline": [{"start": 0, "end": 3, "label": "hook", "text": "t"}],
            "visual_direction": "v", "demo_brief": "d",
            "voice_direction": "vd", "sound_direction": "sd", "claims_used": [],
        }
        good = dict(bad, hook_line="Naming what I felt never worked.",
                    script="One sentence each night helped me understand the pattern. I stopped guessing what the day had done to me, and the tight feeling in my chest eased.")
        rec = _patch_client(monkeypatch, [
            _completion(json.dumps(bad)), _completion(json.dumps(good)),
        ])
        _run(ai_service.generate_creative_plan(
            profile={"brand_name": "Journal"}, template={"name": "T", "hook_seconds": 3},
            duration_seconds=15,
        ))
        assert len(rec.payloads) == 6  # +1 hook candidates call (ADR 0130), +1 script shift check (Dec 1 2026), +1 script answer check (Dec 5 2026)

    def test_a_genuine_customer_draft_is_not_rewritten(self, monkeypatch):
        """The false-positive guard: these are real lines, so one call only.

        Each of them trips an ordinary substring test — "look forward to"
        ends on a preposition, "I used to feel like that" is a comparison, and
        "download" would match a naive keyword scan if any of this fixture were
        about installing something. A check that rejects them is worse than no
        check, so they are the fixture.
        """
        import ai_service
        good = {
            "hook_line": "I used to feel like that.",
            "script": (
                "Now I know what that feeling was like. Writing is something I "
                "look forward to, and I finally understand where it came from. "
                "The quiet felt earned."
            ),
            "beat_timeline": [{"start": 0, "end": 3, "label": "hook", "text": "t"}],
            "visual_direction": "v", "demo_brief": "d",
            "voice_direction": "vd", "sound_direction": "sd", "claims_used": [],
        }
        rec = _patch_client(monkeypatch, [_completion(json.dumps(good))])
        result = _run(ai_service.generate_creative_plan(
            profile={"brand_name": "Journal"}, template={"name": "T", "hook_seconds": 3},
            duration_seconds=15,
        ))
        assert result["hook_line"] == good["hook_line"]
        assert result["script"] == good["script"]
        assert len(rec.payloads) == 5  # +1 hook candidates call (ADR 0130), +1 script shift check (Dec 1 2026), +1 script answer check (Dec 5 2026)

    def test_a_claimed_history_with_the_app_is_rewritten(self, monkeypatch):
        """The generator catching its own invented testimonial.

        A spoken line that claims a personal history with the app ("I use
        this every morning") states a testimonial no record can substantiate,
        so a draft that does it is rewritten here instead of accepted. The
        patterns live in ai_spoken beside the check that uses them.
        """
        import ai_service
        bad = {
            "hook_line": "I use this every single morning.",
            "script": "I have been using it for months now. It helps me a lot.",
            "beat_timeline": [{"start": 0, "end": 3, "label": "hook", "text": "t"}],
            "visual_direction": "v", "demo_brief": "d",
            "voice_direction": "vd", "sound_direction": "sd", "claims_used": [],
        }
        good = dict(bad, hook_line="Naming what I felt never worked.",
                    script="One sentence each night helped me understand the pattern. I stopped guessing what the day had done to me, and the tight feeling in my chest eased.")
        rec = _patch_client(monkeypatch, [
            _completion(json.dumps(bad)), _completion(json.dumps(good)),
        ])
        result = _run(ai_service.generate_creative_plan(
            profile={"brand_name": "Journal"}, template={"name": "T", "hook_seconds": 3},
            duration_seconds=15,
        ))
        assert result["hook_line"] == good["hook_line"]
        assert len(rec.payloads) == 6  # +1 hook candidates call (ADR 0130), +1 script shift check (Dec 1 2026), +1 script answer check (Dec 5 2026)
        correction = rec.payloads[1]["messages"][1]["content"]
        assert "personal history" in correction

    def test_a_past_habit_is_not_rewritten(self, monkeypatch):
        """'I used to <verb>' is a past habit, not a usage claim.

        The exclusion lives in the shared FIRST_PERSON_PATTERNS in ai_spoken,
        so the generator must not rewrite a draft that uses one.
        """
        import ai_service
        good = {
            "hook_line": "I used to dread mornings.",
            "script": "One sentence each night helped me understand the pattern. I stopped guessing what the day had done to me, and the tight feeling in my chest eased.",
            "beat_timeline": [{"start": 0, "end": 3, "label": "hook", "text": "t"}],
            "visual_direction": "v", "demo_brief": "d",
            "voice_direction": "vd", "sound_direction": "sd",
        }
        rec = _patch_client(monkeypatch, [_completion(json.dumps(good))])
        result = _run(ai_service.generate_creative_plan(
            profile={"brand_name": "Journal"}, template={"name": "T", "hook_seconds": 3},
            duration_seconds=15,
        ))
        assert result["hook_line"] == good["hook_line"]
        assert len(rec.payloads) == 5  # +1 hook candidates call (ADR 0130), +1 script shift check (Dec 1 2026), +1 script answer check (Dec 5 2026)

    def test_the_character_limits_are_untouched(self):
        """Rule one of the brief, pinned as a number rather than a promise.

        The craft rules steer wording; the budgets are what the render enforces,
        so a change here would change what fits even though nothing else moved.
        """
        import ai_service
        assert ai_service.SPOKEN_CHARS_PER_SECOND == 15
        assert ai_service.HOOK_CHARS_PER_SECOND == 20
        assert ai_service.spoken_budget(10) == 150
        assert ai_service.hook_ceiling(3) == 60
        assert ai_service.hook_ceiling(5) == 100
        assert ai_service.HOOK_TARGET_CHARS == 70
        assert ai_service.SCRIPT_TARGET_CHARS == 150

    def test_naming_the_app_is_reported_not_refused(self):
        """The founder sees the flag; the plan is not destroyed for it.

        A veto would take a whole plan down the moment an app was named after a
        common noun ("Journal", "Notes"), and a customer's line that mentions
        the product is one sentence the founder can rewrite themselves.
        """
        import ai_service
        check = ai_service.check_spoken_story(
            "Journal every night.", "It helps me name the feeling.", 3, 15,
            app_name="Journal",
        )
        assert check["story"]["names_the_app"] is True
        clean = ai_service.check_spoken_story(
            "I could never name what I felt.",
            "One sentence each night helped me understand the pattern.",
            3, 15, app_name="Journal",
        )
        assert clean["story"]["names_the_app"] is False
        # And the flag is opt-in: without a name there is nothing to match.
        assert "names_the_app" not in ai_service.check_spoken_story("Hi.", "There.", 3, 15)

    def test_the_founder_location_reaches_the_prompt(self, monkeypatch):
        """Rule two: a regeneration drafts for what is already selected.

        The audience and the look were chosen on the project; a regeneration
        that ignored both answered a different brief than the one selected.
        """
        import ai_service
        captured = {}

        async def capture(system_message, prompt, context, **kwargs):
            captured.setdefault("prompt", prompt)  # the generation call: later chain calls (the shift check) are not the writing prompt
            return {
                "hook_line": "Naming what I felt never worked.",
                "script": "One sentence each night helped me understand the pattern. I stopped guessing what the day had done to me, and the tight feeling in my chest eased.",
                "beat_timeline": [{"start": 0, "end": 3, "label": "hook", "text": "t"}],
                "visual_direction": "v", "demo_brief": "d",
                "voice_direction": "vd", "sound_direction": "sd", "claims_used": [],
            }

        monkeypatch.setattr(ai_service, "_chat_json", capture)
        _run(ai_service.generate_creative_plan(
            profile={"brand_name": "Journal", "target_audience": "shift workers",
                     "tone_voice": "plain and tired"},
            template={"name": "T", "hook_seconds": 3},
            angle={"target_audience": "the angle's audience", "user_problem": "p"},
            duration_seconds=15,
            audience="nurses on a night shift",
            location="A kitchen at 2am.",
            visual_direction="Warm lamp light.",
        ))
        prompt = captured["prompt"]
        # The founder's audience beats the angle's.
        assert "nurses on a night shift" in prompt
        assert "the angle's audience" not in prompt
        # Location and visual treatment have separate, unambiguous inputs.
        assert "A kitchen at 2am." in prompt
        assert "Warm lamp light." in prompt
        assert "copy it exactly" in prompt
        # And the profile's own voice reached the prompt.
        assert "plain and tired" in prompt

    def test_the_project_serializer_carries_the_app_name_for_the_check(self):
        """The flag is only real if the name actually reaches the check.

        `studio_projects` has no brand_name column, so the serializer takes it
        from the caller. Without this the flag is silently absent on every
        response — a test on the pure function alone would not notice.
        """
        import server
        out = server._public_project(
            {"hook_line": "Journal every night.", "script": "It helps me name the feeling."},
            brand_name="Journal",
        )
        assert out["spoken_check"]["story"]["names_the_app"] is True
        bare = server._public_project(
            {"hook_line": "Journal every night.", "script": "It helps me name the feeling."}
        )
        assert "names_the_app" not in bare["spoken_check"]["story"]


class TestHookScriptContinuity:
    """
    Production failure: a stored plan reached Review with hook "My workday is
    still loud in my head." and script "I just start talking right here in
    the car. By the time I walk in, the day is written down and I can finally
    put it down." — the hook and the script read as two separate pieces, and
    "walk in" has no destination. The validator must read the two lines
    together and flag exactly that: the dangling reference, and the hook's
    image word the script never resolves.

    The flags are reported, never acted on: the editorial retry loop stays for
    observable defects (promotion, fragments, over-length lines), because a
    continuity check that fires on a real customer line turns one bad plan
    into no plan at all. The prompt carries the five rules; the check carries
    the evidence.
    """

    HOOK = "My workday is still loud in my head."
    # ADR 0377: the recorded production line also named its place ("in
    # the car"), which is a hard defect of its own now — the gate refuses
    # a named place outright. The fixture keeps the dangling "walk in"
    # and drops the place, so the continuity point stands alone: what
    # remains is grammatical, complete, fitting and defect-free, and
    # only the advisory flags speak.
    DANGLING_SCRIPT = (
        "I just start talking right here, coat still on. By the time I walk in, "
        "the day is written down and I can finally put it down. "
        "The house stays quiet."
    )
    CONTINUOUS_SCRIPT = (
        "I am sitting in my car outside my house and the loud day is still buzzing. "
        "I say it all out here, and by the time I walk into my house the noise "
        "is written down and I can finally put it down."
    )

    def test_a_dangling_walk_in_and_unresolved_hook_word_are_flagged(self):
        import ai_service
        check = ai_service.check_spoken_story(self.HOOK, self.DANGLING_SCRIPT, 3, 15)
        assert any("walk in" in ref for ref in check["story"]["dangling_refs"])
        # "loud" is the hook's image; the script never echoes or resolves it.
        assert check["story"]["echoes_hook"] is False

    def test_a_continuous_pair_passes_every_continuity_flag(self):
        import ai_service
        check = ai_service.check_spoken_story(self.HOOK, self.CONTINUOUS_SCRIPT, 3, 15)
        assert check["story"]["dangling_refs"] == []
        assert check["story"]["echoes_hook"] is True
        assert check["story"]["sets_scene"] is True
        assert check["story"]["ends_on_handoff"] is True

    def test_unestablished_person_and_meeting_are_flagged(self):
        import ai_service
        check = ai_service.check_spoken_story(
            "I dread the weekly review.",
            "He told me that meeting went fine. I wrote it down after.",
            3, 15,
        )
        refs = " ".join(check["story"]["dangling_refs"])
        assert "he" in refs.lower()
        assert "that meeting" in refs.lower()

    def test_the_prompt_writes_hook_and_script_as_one_thought(self, monkeypatch):
        import ai_service
        captured = {}

        async def capture(system_message, prompt, context, **kwargs):
            captured.setdefault("prompt", prompt)  # the generation call: later chain calls (the shift check) are not the writing prompt
            return {
                "hook_line": "Naming what I felt never worked.",
                "script": "One sentence each night helped me understand the pattern. I stopped guessing what the day had done to me, and the tight feeling in my chest eased.",
                "beat_timeline": [{"start": 0, "end": 3, "label": "hook", "text": "t"}],
                "visual_direction": "v", "demo_brief": "d",
                "voice_direction": "vd", "sound_direction": "sd", "claims_used": [],
            }

        monkeypatch.setattr(ai_service, "_chat_json", capture)
        _run(ai_service.generate_creative_plan(
            profile={"brand_name": "Journal"}, template={"name": "T", "hook_seconds": 3},
            duration_seconds=15,
        ))
        prompt = captured["prompt"]
        assert "ONE CONTINUOUS THOUGHT" in prompt
        assert "one breath" in prompt
        # The old rule stays: one problem named, one problem answered.
        assert "ONE STORY, TWO LINES" in prompt

    def test_the_prompt_demands_natural_speech_a_concrete_moment_and_a_small_ending(self, monkeypatch):
        """The script must read as one person talking to camera to a friend.

        Plain sentences with contractions, no polished or poetic phrasing; one
        concrete moment instead of a vague line like "showed me what happened
        inside me"; the hook's own scene throughout; and a small, believable
        shift at the end rather than a big transformation the story did not earn.
        """
        import ai_service
        captured = {}

        async def capture(system_message, prompt, context, **kwargs):
            captured.setdefault("prompt", prompt)  # the generation call: later chain calls (the shift check) are not the writing prompt
            return {
                "hook_line": "Naming what I felt never worked.",
                "script": "One sentence each night helped me understand the pattern. I stopped guessing what the day had done to me, and the tight feeling in my chest eased.",
                "beat_timeline": [{"start": 0, "end": 3, "label": "hook", "text": "t"}],
                "visual_direction": "v", "demo_brief": "d",
                "voice_direction": "vd", "sound_direction": "sd", "claims_used": [],
            }

        monkeypatch.setattr(ai_service, "_chat_json", capture)
        _run(ai_service.generate_creative_plan(
            profile={"brand_name": "Journal"}, template={"name": "T", "hook_seconds": 3},
            duration_seconds=15,
        ))
        prompt = captured["prompt"]
        assert "talking to camera" in prompt
        assert "to a friend" in prompt
        assert "contractions" in prompt
        assert "concrete" in prompt.lower() and "lived detail" in prompt.lower()
        assert "showed me what happened inside me" in prompt
        assert "hook's question in the script's first clause" in prompt
        assert "no quotation marks" in prompt.lower()
        assert "big" in prompt and "transformation" in prompt
        assert "I felt lighter" in prompt

    def test_the_prompt_demands_plain_loose_words_not_app_copy(self, monkeypatch):
        """Every spoken line must sound like a real person talking to a friend.

        Plain, loose words, never analytical or formal ones: the prompt must
        carry the bad/better pairs verbatim — 'noticing it repeat makes the
        dip feel less random' becomes 'it's weirdly the same every day', and
        'weekly' becomes 'every week' — so the model stops writing app copy
        into the hook and the script.
        """
        import ai_service
        block = ai_service._spoken_line_rules_block()
        assert "PLAIN LOOSE WORDS" in block
        assert "noticing it repeat makes the dip feel less random" in block
        assert "it's weirdly the same every day" in block
        assert "'weekly'" in block
        assert "'every week'" in block
        captured = {}

        async def capture(system_message, prompt, context, **kwargs):
            captured.setdefault("prompt", prompt)  # the generation call: later chain calls (the shift check) are not the writing prompt
            return {
                "hook_line": "Naming what I felt never worked.",
                "script": "One sentence each night helped me understand the pattern. I stopped guessing what the day had done to me, and the tight feeling in my chest eased.",
                "beat_timeline": [{"start": 0, "end": 3, "label": "hook", "text": "t"}],
                "visual_direction": "v", "demo_brief": "d",
                "voice_direction": "vd", "sound_direction": "sd", "claims_used": [],
            }

        monkeypatch.setattr(ai_service, "_chat_json", capture)
        _run(ai_service.generate_creative_plan(
            profile={"brand_name": "Journal"}, template={"name": "T", "hook_seconds": 3},
            duration_seconds=15,
        ))
        prompt = captured["prompt"]
        assert "PLAIN LOOSE WORDS" in prompt
        assert "noticing it repeat makes the dip feel less random" in prompt
        assert "it's weirdly the same every day" in prompt
        assert "'weekly'" in prompt
        assert "'every week'" in prompt

    def test_the_prompt_demands_a_real_person_holding_the_viewer(self, monkeypatch):
        """The script must sound like a real person talking to their phone.

        Kasra's rule: hold a TikTok viewer with speech, not writing. The
        prompt bans repeated words, filler words, forced slang, written or
        ad-style phrasing and run-on sentences; the question lives in the
        hook while the script never asks one and ends on its strongest
        concrete line; and before returning, the model reads both lines
        out loud as if to a friend and rewrites anything robotic.
        """
        import ai_service
        block = ai_service._spoken_line_rules_block()
        assert "REAL PERSON, HOLDING THE VIEWER" in block
        assert "talking to their phone" in block
        assert "No repeated words" in block
        assert "No filler words" in block
        assert "forced slang" in block
        assert "ad-style" in block
        assert "run-on" in block
        assert "script never asks one" in block
        assert "strongest concrete line" in block
        assert "out loud as if to a friend" in block
        assert "robotic" in block
        captured = {}

        async def capture(system_message, prompt, context, **kwargs):
            captured.setdefault("prompt", prompt)  # the generation call: later chain calls (the shift check) are not the writing prompt
            return {
                "hook_line": "Naming what I felt never worked.",
                "script": "One sentence each night helped me understand the pattern. I stopped guessing what the day had done to me, and the tight feeling in my chest eased.",
                "beat_timeline": [{"start": 0, "end": 3, "label": "hook", "text": "t"}],
                "visual_direction": "v", "demo_brief": "d",
                "voice_direction": "vd", "sound_direction": "sd", "claims_used": [],
            }

        monkeypatch.setattr(ai_service, "_chat_json", capture)
        _run(ai_service.generate_creative_plan(
            profile={"brand_name": "Journal"}, template={"name": "T", "hook_seconds": 3},
            duration_seconds=15,
        ))
        prompt = captured["prompt"]
        assert "REAL PERSON, HOLDING THE VIEWER" in prompt
        assert "script never asks one" in prompt
        assert "strongest concrete line" in prompt

    def test_the_prompt_opens_with_the_goal_cuts_softeners_and_opens_the_discovery(self, monkeypatch):
        """Kasra's line rules, in the shared spoken block.

        The hook opens with the goal, not the place (ADR 0182): what
        she is trying to do, as a plain first-person trying-line —
        never a vague attempt like 'I'm trying to feel better', and
        never the place the viewer can already see. The script keeps
        one idea per sentence and cuts softeners like 'I keep
        thinking', hedges that pad a line without adding meaning.
        And the ending stays ONE instruction, not two that fight: the
        script ends on its strongest concrete line, and that line opens
        the discovery, so the demo feels like the answer.
        """
        import ai_service
        block = ai_service._spoken_line_rules_block()
        assert "OPEN WITH THE GOAL, NOT THE PLACE" in block
        assert "I'm trying to feel better" in block
        assert "NAME THE MOMENT" not in block
        assert "One idea per sentence" in block
        assert "softeners" in block
        assert "I keep thinking" in block
        assert "strongest concrete line" in block
        assert "opens the discovery" in block
        assert "feels like the answer" in block
        captured = {}

        async def capture(system_message, prompt, context, **kwargs):
            captured.setdefault("prompt", prompt)  # the generation call: later chain calls (the shift check) are not the writing prompt
            return {
                "hook_line": "Naming what I felt never worked.",
                "script": "One sentence each night helped me understand the pattern. I stopped guessing what the day had done to me, and the tight feeling in my chest eased.",
                "beat_timeline": [{"start": 0, "end": 3, "label": "hook", "text": "t"}],
                "visual_direction": "v", "demo_brief": "d",
                "voice_direction": "vd", "sound_direction": "sd", "claims_used": [],
            }

        monkeypatch.setattr(ai_service, "_chat_json", capture)
        _run(ai_service.generate_creative_plan(
            profile={"brand_name": "Journal"}, template={"name": "T", "hook_seconds": 3},
            duration_seconds=15,
        ))
        prompt = captured["prompt"]
        assert "OPEN WITH THE GOAL, NOT THE PLACE" in prompt
        assert "One idea per sentence" in prompt
        assert "I keep thinking" in prompt
        assert "opens the discovery" in prompt

    def test_the_goal_itself_reaches_every_hook_surface(self, monkeypatch):
        """ADR 0182: the goal-opening rule is only as real as the goal
        text in the prompt. The selected goal — its outcome meaning,
        from the same OBJECTIVE_OUTCOMES the goal block prints — must
        ride in the plan prompt, the strategy prompt and the hook
        rewrite, beside the rule that tells the model to open with it.
        """
        import ai_service
        goal_line = "- GOAL: 'address_user_problem' means: Gets them naming the problem out loud"
        angle = {
            "user_problem": "I keep losing count of my good days",
            "hook_promise": "counting on her fingers at the mural",
            "target_audience": "people with ADHD",
        }
        prompts = {"plan": [], "strategy": [], "rewrite": []}

        async def capture_plan(system_message, prompt, context, **kwargs):
            prompts["plan"].append(prompt)
            return {
                "hook_line": "I'm trying to keep count of my good days.",
                "script": "Saying the days out loud shows me the pattern. "
                "I stopped losing the good ones in the noise of the week, "
                "and the count finally held at long last.",
                "beat_timeline": [{"start": 0, "end": 3, "label": "hook", "text": "t"}],
                "visual_direction": "v", "demo_brief": "d",
                "voice_direction": "vd", "sound_direction": "sd", "claims_used": [],
            }

        monkeypatch.setattr(ai_service, "_chat_json", capture_plan)
        _run(ai_service.generate_creative_plan(
            profile={"brand_name": "Journal"}, template={"name": "T", "hook_seconds": 3},
            angle=angle, objective="address_user_problem", duration_seconds=15,
        ))
        assert any(goal_line in p for p in prompts["plan"])
        assert any("OPEN WITH THE GOAL, NOT THE PLACE" in p for p in prompts["plan"])

        async def capture_strategy(system_message, prompt, context, **kwargs):
            prompts["strategy"].append(prompt)
            return {
                "strategy_summary": "s", "audience_problem": "p",
                "emotional_triggers": ["t"], "hook_concept": "c",
                "hook_line": "I'm trying to keep count of my good days.",
                "hook_promise": "p", "hook_action": "a",
                "messaging_pillars": ["m"], "primary_feature": "f",
                "desired_outcome": "o", "mechanism_beat": "mb",
                "payoff_beat": "pb", "differentiation_beat": "b",
                "scene": {"location": "kitchen"},
                "performance": {"movement": "still"},
                "segments": [
                    {"index": 0, "role": "hook", "seconds": 3,
                     "goal": "g", "script": "s", "action": "a"},
                    {"index": 1, "role": "middle", "seconds": 17,
                     "goal": "g", "script": "s", "action": "a"},
                ],
            }

        monkeypatch.setattr(ai_service, "_chat_json", capture_strategy)
        _run(ai_service.generate_video_strategy(
            profile={"brand_name": "Journal"}, template={"name": "T", "hook_seconds": 3},
            angle=angle, objective="address_user_problem", hook_seconds=3,
        ))
        assert any(goal_line in p for p in prompts["strategy"])
        assert any("OPEN WITH THE GOAL, NOT THE PLACE" in p for p in prompts["strategy"])

        async def capture_rewrite(**kwargs):
            prompts["rewrite"].append(kwargs["prompt"])
            return {"hook_line": "I'm trying to keep count of my good days."}

        monkeypatch.setattr(ai_service, "_chat_json", capture_rewrite)
        _run(ai_service.rewrite_hook_line(
            {"brand_name": "Journal"}, angle,
            "Saturday afternoon at the mural, I keep losing count.",
            objective="address_user_problem",
        ))
        assert any(goal_line in p for p in prompts["rewrite"])
        assert any("opens with the goal" in p for p in prompts["rewrite"])

    def test_the_prompt_grounds_object_nouns_in_product_facts(self, monkeypatch):
        """The ownership rule must work for any product, not just journaling.

        Before naming anything the speaker acted on, the prompt must tell the
        model to read VERIFIED APP FACTS and identify what the speaker handles
        and who owns it — allowing 'message' only when the product receives
        messages — and the self-review must flag any noun a viewer could
        read as someone else's content or a different action than the product
        supports. No journaling-specific wording may remain in the rule.
        """
        import ai_service
        captured = {}

        async def capture(system_message, prompt, context, **kwargs):
            captured.setdefault("prompt", prompt)  # the generation call: later chain calls (the shift check) are not the writing prompt
            return {
                "hook_line": "I don't want to type anything today, not even a word.",
                "script": "So I just talked instead. The words came out plain, "
                "one after another, and by the end of it the whole day felt "
                "smaller and much easier to carry.",
                "beat_timeline": [{"start": 0, "end": 3, "label": "hook", "text": "t"}],
                "visual_direction": "v", "demo_brief": "d",
                "voice_direction": "vd", "sound_direction": "sd", "claims_used": [],
            }

        monkeypatch.setattr(ai_service, "_chat_json", capture)
        _run(ai_service.generate_creative_plan(
            profile={"brand_name": "Journal"}, template={"name": "T", "hook_seconds": 3},
            duration_seconds=15,
        ))
        prompt = captured["prompt"]
        assert "VERIFIED APP FACTS" in prompt
        assert "who owns it" in prompt
        assert "different kind of action than the product supports" in prompt
        assert "different kind of action than VERIFIED APP FACTS supports" in prompt
        assert "what I'd been avoiding saying" not in prompt
        assert "what was on my mind" not in prompt
        assert "unanswered message" not in prompt

    def test_the_prompt_demands_a_thumb_stopping_hook(self, monkeypatch):
        """The hook must stop a mid-scroll thumb, not introduce the topic.

        Cold open — mid-thought, mid-feeling, mid-scene — or a flat correction,
        or a stake; never a calm summary from outside the problem; tension in
        the first clause; and the self-review flags a summarizing hook.
        """
        import ai_service
        captured = {}

        async def capture(system_message, prompt, context, **kwargs):
            captured.setdefault("prompt", prompt)  # the generation call: later chain calls (the shift check) are not the writing prompt
            return {
                "hook_line": "Naming what I felt never worked.",
                "script": "One sentence each night helped me understand the pattern. I stopped guessing what the day had done to me, and the tight feeling in my chest eased.",
                "beat_timeline": [{"start": 0, "end": 3, "label": "hook", "text": "t"}],
                "visual_direction": "v", "demo_brief": "d",
                "voice_direction": "vd", "sound_direction": "sd", "claims_used": [],
            }

        monkeypatch.setattr(ai_service, "_chat_json", capture)
        _run(ai_service.generate_creative_plan(
            profile={"brand_name": "Journal"}, template={"name": "T", "hook_seconds": 3},
            duration_seconds=15,
        ))
        prompt = captured["prompt"]
        assert "HOOK PUNCH" in prompt
        assert "Open cold" in prompt
        assert "summarizing the problem from outside it" in prompt
        assert "could agree with without stopping" in prompt

    def test_continuity_flags_never_trigger_an_editorial_retry(self, monkeypatch):
        """A draft with a dangling reference is returned, not rewritten.

        The walk-in script is grammatical, complete, fitting and promotion-free,
        so the retry loop must accept it on the first call exactly as written —
        the continuity flags travel in the report for the founder, and a third
        failed attempt must never destroy a plan over a matter of craft.
        """
        import ai_service
        plan = {
            "hook_line": self.HOOK, "script": self.DANGLING_SCRIPT,
            "beat_timeline": [
                {"start": 0, "end": 3, "label": "hook", "text": "t"},
                {"start": 3, "end": 15, "label": "middle", "text": "t"},
            ],
            "visual_direction": "v", "demo_brief": "d",
            "voice_direction": "vd", "sound_direction": "sd", "claims_used": [],
        }
        rec = _patch_client(monkeypatch, [_completion(json.dumps(plan))])
        result = _run(ai_service.generate_creative_plan(
            profile={}, template={"hook_seconds": 3}, duration_seconds=15,
        ))
        assert result["hook_line"] == self.HOOK
        assert result["script"] == self.DANGLING_SCRIPT
        assert len(rec.payloads) == 5  # +1 hook candidates call (ADR 0130), +1 script shift check (Dec 1 2026), +1 script answer check (Dec 5 2026)


class TestCompleteSentences:
    """
    Production failure, 2026-10-13: a stored plan reached Review with hook_line
    "End-of-day thoughts go uncaptured because typing feels like." and its
    script opening "a chore—..." — a fragment that satisfied the word-count
    floor ("never a short fragment") while ending on a preposition. The prompt
    never required complete sentences. Even the later sentence-aware clamp
    still split a long first sentence at a word and added punctuation. Bad
    generated dialogue must be rewritten, not passed through either clamp.
    """

    def _generate(self, monkeypatch, hook, script, corrected=None):
        import ai_service
        captured = {}
        plan = {
            "hook_line": hook, "script": script,
            "beat_timeline": [
                {"start": 0, "end": 3, "label": "hook", "text": "t"},
                {"start": 3, "end": 20, "label": "middle", "text": "t"},
            ],
            "visual_direction": "v", "demo_brief": "d",
            "voice_direction": "vd", "sound_direction": "sd",
            "claims_used": [],
        }

        calls = []

        async def fake_chat_json(system_message, prompt, context, **kwargs):
            captured["prompt"] = prompt
            calls.append(prompt)
            return {**plan, **(corrected or {})} if len(calls) > 1 else dict(plan)

        monkeypatch.setattr(ai_service, "_chat_json", fake_chat_json)
        out = _run(ai_service.generate_creative_plan(
            profile={"brand_name": "B"}, template={"name": "T"}))
        # The craft correction may run after the editorial rewrite; these
        # tests assert on the editorial prompt, not whichever call ran last.
        editorial = next((p for p in calls if "EDITORIAL CORRECTION" in p), None)
        # The shift check runs after the writing calls (Dec 1 2026),
        # so the fallback is the first call — the draft prompt itself.
        return out, editorial or calls[0]

    def test_the_prompt_demands_complete_sentences(self, monkeypatch):
        _, prompt = self._generate(
            monkeypatch, "A full hook line here.",
            "A full script here. It tells the moment in the order it "
            "happened, in plain words, and it ends on the small part "
            "that stayed with me longest.",
        )
        assert "COMPLETE SENTENCES" in prompt
        assert "conjunction, preposition or article" in prompt
        assert "no semicolon joining a statement to a command" in prompt

    def test_an_overlong_hook_is_rewritten_as_a_complete_sentence(self, monkeypatch):
        hook = "First complete opener here. " + "filler words " * 60
        out, prompt = self._generate(
            monkeypatch, hook,
            "A full script here. It tells the moment in the order it "
            "happened, in plain words, and it ends on the small part "
            "that stayed with me longest.",
            corrected={"hook_line": "I finally found the words."},
        )
        assert out["hook_line"] == "I finally found the words."
        assert "EDITORIAL CORRECTION" in prompt

    def test_a_hook_without_any_terminator_is_not_returned_as_a_fragment(self, monkeypatch):
        hook = ("word " * 60).strip()
        with pytest.raises(RuntimeError, match="complete.*spoken"):
            self._generate(monkeypatch, hook, "A full script here.")

    def test_an_overlong_script_is_rewritten_not_sliced(self, monkeypatch):
        script = "Opening sentence here. " + "filler words " * 900
        assert len(script) > 6000
        replacement = (
            "The suggestions helped me name it. I understood my feelings "
            "better, and the rest of the evening felt quieter than the "
            "long day had been. The quiet stayed."
        )
        out, prompt = self._generate(
            monkeypatch, "A full hook line here.", script,
            corrected={"script": replacement},
        )
        assert out["script"] == replacement
        assert "EDITORIAL CORRECTION" in prompt

    def test_a_strategy_hook_snaps_to_a_sentence(self):
        import ai_service
        hook = "First complete opener here. " + "filler words " * 60
        out = ai_service.normalize_strategy({"hook_line": hook})
        assert out["hook_line"] == "First complete opener here."
        assert len(out["hook_line"]) <= 200


class TestStatedAudiencePreserved:
    """A condition the sources state must survive research into angles.

    The app's own pages say who it is for (e.g. built for people with
    ADHD). The ban is on inferring a diagnosis beyond the sources, not on
    repeating the app's stated positioning — otherwise every angle comes
    out generic and the founder's real audience never reaches a video.
    """

    def test_research_prompt_keeps_stated_conditions(self, monkeypatch):
        import ai_service
        rec = _patch_client(monkeypatch, [_completion(json.dumps({
            k: ([] if k in set(ai_service.APP_PROFILE_LIST_KEYS) | {
                "outcome_statements", "viewer_objections"} else "x")
            for k in ai_service.REQUIRED_APP_PROFILE_KEYS
        }))])
        _run(ai_service.analyze_app_profile({"website": "built for people with ADHD"}))
        prompt = rec.payloads[0]["messages"][1]["content"]
        assert "never a sensitive trait or diagnosis" not in prompt
        assert "stated" in prompt.lower()

    def test_multi_condition_audiences_are_listed_not_compressed(self, monkeypatch):
        import ai_service
        rec = _patch_client(monkeypatch, [_completion(json.dumps({
            k: ([] if k in set(ai_service.APP_PROFILE_LIST_KEYS) | {
                "outcome_statements", "viewer_objections"} else "x")
            for k in ai_service.REQUIRED_APP_PROFILE_KEYS
        }))])
        _run(ai_service.analyze_app_profile({"website": "for ADHD, ADD and OCD"}))
        prompt = rec.payloads[0]["messages"][1]["content"]
        assert "comma-separated" in prompt

    def test_angles_are_never_staged_in_bedrooms_or_cars(self, monkeypatch):
        """Bedroom/car are the model's lazy defaults; an angle staged there
        folds through strategy scene into the render. The angle prompt must ban
        that staging the same way the scene guidance does."""
        import ai_service
        rec = _patch_client(monkeypatch, [_completion(json.dumps({"angles": [{
            "kind": "problem_solution", "label": "L", "target_audience": "a",
            "user_problem": "p", "hook_promise": "h", "app_feature": "f",
            "desired_emotion": "e", "viewer_outcome": "v", "claims_to_respect": [],
        }]}))])
        _run(ai_service.generate_content_angles({
            "brand_name": "V", "target_audience": "people with ADHD",
        }))
        combined = " ".join(
            m.get("content", "") for m in rec.payloads[0]["messages"]
        ).lower()
        assert "bedroom" in combined
        assert "car" in combined

    def test_objective_reaches_the_angle_prompt(self, monkeypatch):
        """Angles generated for a chosen objective must argue toward it."""
        import ai_service
        rec = _patch_client(monkeypatch, [_completion(json.dumps({"angles": [{
            "kind": "problem_solution", "label": "L", "target_audience": "a",
            "user_problem": "p", "hook_promise": "h", "app_feature": "f",
            "desired_emotion": "e", "viewer_outcome": "v", "claims_to_respect": [],
        }]}))])
        _run(ai_service.generate_content_angles(
            {"brand_name": "V"}, objective="Win back an evening routine"))
        combined = " ".join(
            m.get("content", "") for m in rec.payloads[0]["messages"]
        )
        assert "Win back an evening routine" in combined

    def test_no_objective_means_no_aim_block(self, monkeypatch):
        import ai_service
        rec = _patch_client(monkeypatch, [_completion(json.dumps({"angles": [{
            "kind": "problem_solution", "label": "L", "target_audience": "a",
            "user_problem": "p", "hook_promise": "h", "app_feature": "f",
            "desired_emotion": "e", "viewer_outcome": "v", "claims_to_respect": [],
        }]}))])
        _run(ai_service.generate_content_angles({"brand_name": "V"}))
        combined = " ".join(
            m.get("content", "") for m in rec.payloads[0]["messages"]
        )
        assert "OBJECTIVE TO ARGUE TOWARD" not in combined

    def test_manual_audience_survives_as_verified_context(self, monkeypatch):
        import server as srv
        existing = {"notes": "", "target_audience": "people with ADHD",
                    "ideal_customer_profile": "", "icp_segments": ["ADHD line"]}
        ctx = srv._founder_verified_context(existing)
        assert "people with ADHD" in ctx
        assert "ADHD line" in ctx

    def test_angles_spread_across_segments(self, monkeypatch):
        import ai_service
        rec = _patch_client(monkeypatch, [_completion(json.dumps({"angles": [{
            "kind": "problem_solution", "label": "L", "target_audience": "a",
            "user_problem": "p", "hook_promise": "h", "app_feature": "f",
            "desired_emotion": "e", "viewer_outcome": "v", "claims_to_respect": [],
        }]}))])
        _run(ai_service.generate_content_angles({
            "brand_name": "V", "target_audience": "people with ADHD",
            "icp_segments": ["ADHD", "alexithymia"],
        }))
        combined = " ".join(
            m.get("content", "") for m in rec.payloads[0]["messages"]
        )
        assert "icp_segments" in combined.lower() or "segments" in combined.lower()

    def test_angle_prompt_repeats_stated_positioning(self, monkeypatch):
        import ai_service
        rec = _patch_client(monkeypatch, [_completion(json.dumps({"angles": [{
            "kind": "problem_solution", "label": "L", "target_audience": "a",
            "user_problem": "p", "hook_promise": "h", "app_feature": "f",
            "desired_emotion": "e", "viewer_outcome": "v", "claims_to_respect": [],
        }]}))])
        _run(ai_service.generate_content_angles({
            "brand_name": "V", "target_audience": "people with ADHD",
        }))
        combined = " ".join(
            m.get("content", "") for m in rec.payloads[0]["messages"]
        )
        assert "not a diagnosis" not in combined
