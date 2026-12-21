"""
Unit tests for the provider capability layer and generation planning.

Pure logic, no network: these are the rules that keep the app swappable across
video models and guarantee a single coherent generation.
"""
import os

import pytest

import generation_planning as gp
import final_beat
import video_providers as vp


class TestProviderResolution:
    def test_default_is_the_configured_app_default(self):
        assert vp.default_model_key() == "heygen-video-1"

    def test_env_override_changes_the_default(self, monkeypatch):
        monkeypatch.setenv("VIDEO_MODEL_DEFAULT", "heygen-video-1")
        assert vp.default_model_key() == "heygen-video-1"

    def test_env_override_naming_a_removed_model_is_ignored(self, monkeypatch):
        """ADR 0327: MiniMax H3 Max is out of the catalog, so an env
        override still naming it cannot resurrect it — the default
        resolves to HeyGen with the override ignored, as for any
        unusable value."""
        monkeypatch.setenv("VIDEO_MODEL_DEFAULT", "minimax-h3-max")
        assert vp.default_model_key() == "heygen-video-1"

    def test_bad_env_default_is_ignored(self, monkeypatch):
        monkeypatch.setenv("VIDEO_MODEL_DEFAULT", "not-a-model")
        assert vp.default_model_key() == "heygen-video-1"

    def test_allowlist_restricts_usage(self, monkeypatch):
        monkeypatch.setenv("VIDEO_MODEL_ALLOWLIST", "heygen-video-1")
        assert vp.is_allowed("heygen-video-1") is True
        assert vp.is_allowed("aleph-2") is False
        assert vp.default_model_key() == "heygen-video-1"

    def test_unknown_keys_in_allowlist_do_not_break_default(self, monkeypatch):
        monkeypatch.setenv("VIDEO_MODEL_ALLOWLIST", "garbage,heygen-video-1")
        assert vp.default_model_key() == "heygen-video-1"

    def test_resolve_honours_an_allowed_request(self):
        key, reason = vp.resolve("heygen-video-1")
        assert key == "heygen-video-1"
        assert "requested" in reason

    def test_resolve_falls_back_for_the_removed_h3_max(self):
        """
        MiniMax H3 Max was removed from VIDEO_MODELS in ADR 0327. Rows
        and saved choices saved before that still name minimax-h3-max,
        so resolving it must degrade to the default — HeyGen — with a
        reason, never raise and never silently keep it. Same contract
        as Hailuo 3 below.
        """
        assert vp.is_known("minimax-h3-max") is False
        key, reason = vp.resolve("minimax-h3-max")
        assert key == "heygen-video-1"
        assert "unknown" in reason
        assert vp.capability("minimax-h3-max")["key"] == "heygen-video-1"

    def test_resolve_falls_back_for_unknown_model(self):
        key, reason = vp.resolve("does-not-exist")
        assert key == vp.default_model_key()
        assert "unknown" in reason

    def test_resolve_falls_back_for_a_removed_provider(self):
        """
        Seedance was removed from VIDEO_MODELS. Old rows still name it, so
        resolving it must degrade to the default with a reason — never raise,
        never silently keep it.
        """
        key, reason = vp.resolve("seedance-2.5")
        assert key == "heygen-video-1"
        assert "unknown" in reason

    def test_resolve_falls_back_for_the_removed_hailuo_3(self):
        """
        Hailuo 3 was removed from VIDEO_MODELS in ADR 0221. Projects and
        generation rows saved before that still name minimax-h3, so
        resolving it must degrade to the default — HeyGen — with a reason,
        never raise and never silently keep it. Same contract as Seedance
        above; this pins it for the model whose removal this change made.
        """
        assert vp.is_known("minimax-h3") is False
        key, reason = vp.resolve("minimax-h3")
        assert key == "heygen-video-1"
        assert "unknown" in reason
        assert vp.capability("minimax-h3")["key"] == "heygen-video-1"


    def test_resolve_defaults_when_no_model_named(self):
        key, reason = vp.resolve(None)
        assert key == vp.default_model_key()
        assert "default" in reason

    def test_editor_is_not_studio_eligible(self):
        assert vp.is_studio_eligible("aleph-2") is False
        assert vp.is_studio_eligible("heygen-video-1") is True

    def test_removed_provider_is_not_studio_eligible(self):
        assert vp.is_studio_eligible("seedance-2.5") is False
        assert vp.is_allowed("seedance-2.5") is False

    def test_capability_falls_back_for_a_removed_provider(self):
        """
        A stale model id in the database degrades to a working generation
        rather than a 500 — that is the contract that makes removal safe.
        """
        cap = vp.capability("seedance-2.5")
        assert cap["key"] == "heygen-video-1"


class TestCapabilities:
    def test_every_studio_model_reports_vertical(self):
        for cap in vp.list_capabilities():
            assert cap["vertical"] is True

    def test_only_generative_models_are_studio_providers(self):
        """
        The point of this list is that every entry can generate a video from a
        prompt, so no in-context editor is ever offered. From ADR 0327 the
        list was exactly one model — HeyGen Video; MiniMax H3 Max was removed
        outright. Muse Video 2 joins it on Kasra's order (Dec 21 2026) as
        the per-video quality pick. Aleph stays out because it edits a clip
        rather than making one.
        """
        keys = [c["key"] for c in vp.list_capabilities()]
        assert keys == ["heygen-video-1", "muse-video-2"]
        assert "aleph-2" not in keys
        for cap in vp.list_capabilities():
            assert cap["is_video_editor"] is False











    def test_heygen_video_is_the_default(self):
        """
        Kasra's ruling (ADR 0221, Nov 19 2026): Hailuo 3 leaves the list and
        HeyGen Video is the default in its place. From ADR 0327 it was also
        the only model, until Muse Video 2 joined as the second offer on
        Kasra's order (Dec 21 2026) — the default did not move: a render
        that names no model uses HeyGen, and a render naming the removed
        H3 Max degrades to it (pinned in TestProviderResolution).
        """
        assert vp.is_studio_eligible("heygen-video-1") is True
        assert vp.default_model_key() == "heygen-video-1"
        assert vp.resolve(None)[0] == "heygen-video-1"

    def test_heygen_video_is_registered_at_its_real_id(self):
        cap = vp.capability("heygen-video-1")
        assert cap["id"] == "heygen/heygen-video-1"
        assert cap["max_duration"] == 15
        assert cap["min_duration"] == 5

    def test_heygen_video_requests_768p_not_2k(self):
        """
        2K is listed but costs 3x 768p per the live price SKUs ($0.09/s vs
        $0.03/s) for detail no render has proven real. 768p is the cheapest
        credible tier and is equally drift-clean; revisit 2K only on render
        evidence.
        """
        assert vp.capability("heygen-video-1")["resolution"] == "768p"

    def test_heygen_video_does_not_request_native_audio(self):
        """
        The listing still shows generate_audio as accepted (defaults off),
        but on Nov 28 2026 the live endpoint refused the field outright —
        HTTP 400, "generate_audio is not supported for this model" — on
        talking renders, so the flag stands flipped to False and the field
        is never sent; the provider applies its own audio handling, the
        way renders worked before the field was requested. Kasra's order:
        the same model, no switch (his standing rule). The catalog comment
        beside the entry named this exact remedy in advance.
        """
        assert vp.capability("heygen-video-1")["supports_native_audio"] is False

    def test_heygen_lists_its_offered_resolutions(self):
        """
        The studio toggle is data-driven: only models listing
        supported_resolutions offer a choice, and the default stays 768p.
        """
        cap = vp.capability("heygen-video-1")
        assert cap["supported_resolutions"] == ["480p", "768p"]
        assert cap["resolution"] == "768p"

    def test_a_pinned_opening_frame_is_told_to_open_in_the_prompted_scene(self):
        """
        A model that pins the photo as its first frame opens ON that photo, so
        without an explicit instruction the opening is the uploaded room and
        the prompted scene only arrives mid-clip. HeyGen Video is the renderer
        that pins one; the photo supplies the person, the place comes
        from text — asserted on the anchor and on both prompt paths.
        """
        cap = vp.capability("heygen-video-1")
        assert cap["supports_first_frame"] is True
        assert cap["identity_via_first_frame"] is True
        assert vp.accepts_identity_reference("heygen-video-1") is True
        assets = [{"kind": "character_reference", "label": "Founder face"}]
        anchor = gp.person_anchor_notes(assets)
        assert "only authority on the person" in anchor
        assert "not the place" in anchor
        segment = gp.build_segment_prompt(
            strategy={}, profile={}, template={}, duration=12,
            assets=assets, plan={"hook_seconds": 3},
        )
        assert "never the photo's room" in segment
        fallback = gp.build_single_pass_prompt(
            dict(PLAN, assets=assets), PROFILE, TEMPLATE, 20)
        assert "never the photo's room" in fallback

    def test_heygen_never_pins_the_photo_as_its_opening_frame(self):
        """
        A first frame is a pixel pin, not a hint: with the founder's photograph
        in that slot the opening of every HeyGen clip WAS that photo — its room,
        its light, its framing, its wardrobe — and the planned scene only
        arrived once the model had morphed away from it. No prompt can overrule
        a pinned frame, which is why the "open in the locked scene" instruction
        never fixed it.

        Identity therefore rides as an input_references image, the field Hailuo
        3 uses, so the whole clip is generated from the plan. The model still
        *lists* first_frame support — that is a fact the drift check verifies —
        so what this pins is that nothing routes our photo into that slot.
        """
        cap = vp.capability("heygen-video-1")
        assert cap.get("identity_via_first_frame") is True
        assert cap["max_reference_images"] == 1
        assert vp.accepts_identity_reference("heygen-video-1") is True
        # Listed by OpenRouter, deliberately unused — see above.
        assert cap["supports_first_frame"] is True

    def test_heygen_script_is_sacred_on_its_tight_ceiling(self):
        """
        4,090 is the ceiling that tripped HeyGen's protection withdrawal
        on ordinary strategies. The founder's spoken words hold their full
        budget on every attempt and only the direction absorbs the squeeze —
        recorded per model so a future tight-ceiling entry does not inherit
        it silently, and a future loose one does not keep it pointlessly.
        """
        assert vp.script_is_sacred("heygen-video-1") is True

    def test_an_removed_provider_falls_back_to_the_default(self):
        """
        Providers get retired, and generation rows or a founder's saved model
        choice may still name one. Whether it was removed deliberately or never
        existed, capability() and resolve() must degrade to a working provider
        rather than raise or 400.
        """
        for gone in ("heygen-avatar-iv", "heygen-video-9", "grok-imagine-video-1.5-lite", "some-retired-model"):
            assert vp.is_known(gone) is False
            assert vp.is_studio_eligible(gone) is False
            assert vp.capability(gone)["key"] == vp.default_model_key()
            key, reason = vp.resolve(gone)
            assert key == vp.default_model_key()
            assert "unknown provider" in reason

    def test_unknown_key_falls_back_instead_of_raising(self):
        cap = vp.capability("nope")
        assert cap["key"] == vp.default_model_key()

    def test_ineligible_list_excludes_editors_from_models(self):
        keys = [c["key"] for c in vp.list_capabilities()]
        assert "aleph-2" not in keys

    def test_capability_record_has_the_planning_fields(self):
        cap = vp.capability("heygen-video-1")
        for field in (
            "id", "name", "min_duration", "max_duration", "resolution",
            "supports_references", "supports_native_audio", "vertical",
            "supports_first_frame", "supports_last_frame", "notes",
        ):
            assert field in cap




class TestMuseVideo2:
    """
    Muse Video 2 (Kasra's order, Dec 21 2026): the second model,
    standing beside HeyGen Video as a per-video pick for the renders
    that need the stronger quality. It joins through the standing
    capability layer and the standing submit — no second render
    path — so these pins are its catalog facts, its identity route
    and its wire payload, in TestModelPayloads' style.
    """

    @staticmethod
    def _capture(monkeypatch):
        """Run generate_video against a fake transport (the
        TestModelPayloads pattern) and return the payload it sent."""
        import ai_service

        captured = {}

        class FakeResponse:
            status_code = 200

            def json(self):
                return {"id": "job-1", "status": "queued"}

            def raise_for_status(self):
                return None

        class FakeClient:
            def __init__(self, *a, **k):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return False

            async def post(self, url, json=None, headers=None):
                captured["url"] = url
                captured["payload"] = json
                return FakeResponse()

        monkeypatch.setattr(ai_service, "OPENROUTER_API_KEY", "test")
        monkeypatch.setattr(ai_service.httpx, "AsyncClient", FakeClient)
        return captured

    def test_registered_at_its_real_provider_id(self):
        cap = vp.capability("muse-video-2")
        assert cap["id"] == "meta/muse-video-2"
        assert cap["name"] == "Muse Video 2"
        assert vp.is_studio_eligible("muse-video-2")
        assert vp.resolve("muse-video-2")[0] == "muse-video-2"

    def test_limits_are_the_listings(self):
        # OpenRouter's own list, read at entry time (Dec 21 2026):
        # 720p only, clips of 4-30 seconds, no per-render resolution
        # choice (supported_resolutions stands empty, HeyGen's
        # no-choice shape).
        cap = vp.capability("muse-video-2")
        assert cap["max_duration"] == 30
        assert cap["min_duration"] == 4
        assert cap["resolution"] == "720p"
        assert cap["supported_resolutions"] == []

    def test_identity_rides_as_a_reference_never_a_frame(self):
        # The listing's supported_frame_images is empty: the
        # endpoint takes no frame images, so the presenter's photo
        # guides the render as a reference image — the same
        # image-to-video shape as the chat workshop — and never as
        # a pinned first frame.
        cap = vp.capability("muse-video-2")
        assert vp.accepts_identity_reference("muse-video-2")
        assert cap["identity_via_first_frame"] is False
        assert cap["supports_first_frame"] is False
        assert cap["max_reference_images"] == 1

    def test_the_audio_field_is_never_sent(self):
        # The model synthesizes its own synchronized audio and its
        # listing carries no sendable generate_audio parameter, so
        # the flag stands False like HeyGen's (Nov 28 2026): the
        # field is never sent and the model applies its own audio.
        cap = vp.capability("muse-video-2")
        assert cap["supports_native_audio"] is False

    def test_prompt_ceiling_and_sacred_script_match_heygen(self):
        # Muse's own prompt limit is unpublished; the conservative
        # 4,090 the app's builders already guarantee their fit
        # against stands, and the founder's script stays sacred.
        cap = vp.capability("muse-video-2")
        assert cap["prompt_char_limit"] == 4090
        assert cap["script_sacred"] is True

    def test_duration_plan_clamps_at_thirty(self):
        plan = vp.plan_duration("muse-video-2", 20)
        assert plan["primary_seconds"] == 20
        assert plan["needs_extension"] is False
        plan = vp.plan_duration("muse-video-2", 45)
        assert plan["primary_seconds"] == 30
        assert plan["needs_extension"] is True
        assert plan["extension_seconds"] == 15

    def test_payload_sends_the_muse_id_at_the_standing_length(self, monkeypatch):
        # Steer (Kasra, Dec 21 2026): the length is the app's
        # standing length — a 10s piece sends 10, never a shortened
        # Muse-only length.
        import asyncio
        import ai_service
        captured = self._capture(monkeypatch)
        asyncio.run(ai_service.generate_video(
            "PROMPT", model="muse-video-2", duration=10))
        payload = captured["payload"]
        assert payload["model"] == "meta/muse-video-2"
        assert payload["duration"] == 10
        assert payload["resolution"] == "720p"
        assert payload["aspect_ratio"] == "9:16"

    def test_payload_clamps_only_outside_the_4_to_30_span(self, monkeypatch):
        import asyncio
        import ai_service
        captured = self._capture(monkeypatch)
        asyncio.run(ai_service.generate_video(
            "PROMPT", model="muse-video-2", duration=45))
        assert captured["payload"]["duration"] == 30
        asyncio.run(ai_service.generate_video(
            "PROMPT", model="muse-video-2", duration=2))
        assert captured["payload"]["duration"] == 4

    def test_payload_rides_the_photo_as_a_reference(self, monkeypatch, tmp_path):
        # The submit's Muse shape: the face arrives pre-built in
        # input_references (the capability carries no first-frame
        # route), and no frame_images key is sent.
        import asyncio
        import ai_service
        captured = self._capture(monkeypatch)
        ref = {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}}
        asyncio.run(ai_service.generate_video(
            "PROMPT", model="muse-video-2", duration=10,
            input_references=[ref]))
        payload = captured["payload"]
        assert payload["input_references"] == [ref]
        assert "frame_images" not in payload

    def test_payload_never_carries_the_audio_field(self, monkeypatch):
        # Even when the caller asks for audio, the field is not
        # sent: the model applies its own audio handling.
        import asyncio
        import ai_service
        captured = self._capture(monkeypatch)
        asyncio.run(ai_service.generate_video(
            "PROMPT", model="muse-video-2", duration=10,
            generate_audio=True))
        assert "generate_audio" not in captured["payload"]


class TestMiniMaxH3MaxIsRemoved:
    """
    MiniMax H3 Max is out (ADR 0327, Kasra's order, Nov 24 2026: "Fully
    remove minimax"). It was the opt-in comparison beside HeyGen Video
    (ADR 0221); its 6,800 prompt ceiling was also the escape the old
    prompt-length refusal offered, which is why the removal and the
    refusal's deletion land together. These pin the removal contract:
    the key is gone from the catalog and the eligible list, and every
    stale reference to it — a saved row, an env override, an allowlist —
    degrades to HeyGen rather than resurrecting it or raising. Stored
    History rows keep the label they were rendered under; only the
    going-forward offering changed.
    """

    def test_h3_max_is_gone_from_the_catalog(self):
        from ai_service import VIDEO_MODELS

        assert "minimax-h3-max" not in VIDEO_MODELS
        assert "minimax/hailuo-3-max" not in [m["id"] for m in VIDEO_MODELS.values()]
        assert "minimax-h3-max" not in vp.STUDIO_ELIGIBLE

    def test_hailuo_3_stays_gone_too(self):
        """ADR 0221's removal, still pinned: neither MiniMax key creeps back."""
        from ai_service import VIDEO_MODELS

        assert "minimax-h3" not in VIDEO_MODELS
        assert "minimax/hailuo-3" not in [m["id"] for m in VIDEO_MODELS.values()]
        assert "minimax-h3" not in vp.STUDIO_ELIGIBLE

    def test_heygen_is_the_default_and_the_first_offer(self):
        # Kasra's Dec 21 2026 order adds Muse Video 2 beside HeyGen;
        # the default and the head of the offer are unchanged.
        assert vp.default_model_key() == "heygen-video-1"
        assert vp.resolve(None)[0] == "heygen-video-1"
        assert vp.resolve("")[0] == "heygen-video-1"
        assert [c["key"] for c in vp.list_capabilities()] == [
            "heygen-video-1", "muse-video-2"]

    def test_allowlisting_h3_max_alone_does_not_resurrect_it(self, monkeypatch):
        """An allowlist naming only the removed key has no valid entry
        left, so it falls back to the studio's eligible list — HeyGen —
        rather than making a removed model the default."""
        monkeypatch.setenv("VIDEO_MODEL_ALLOWLIST", "minimax-h3-max")
        assert vp.is_allowed("minimax-h3-max") is False
        assert vp.default_model_key() == "heygen-video-1"

    def test_allowlisting_heygen_alone_still_pins_to_it(self, monkeypatch):
        monkeypatch.setenv("VIDEO_MODEL_ALLOWLIST", "heygen-video-1")
        assert vp.is_allowed("heygen-video-1") is True
        assert vp.is_studio_eligible("minimax-h3-max") is False
        assert [c["key"] for c in vp.list_capabilities()] == ["heygen-video-1"]


class TestModelPayloads:
    """
    What actually goes over the wire, per model.

    The capability record is only half the answer; these assert the request
    body, because the failure this guards against is a 400 from the provider on
    a parameter the docs say it does not accept.
    """

    @staticmethod
    def _capture(monkeypatch):
        import ai_service

        seen = []

        class _Resp:
            status_code = 202
            text = '{"id": "job-1", "status": "queued"}'

            def json(self):
                return {"id": "job-1", "status": "queued"}

        class _Client:
            def __init__(self, *a, **k):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return False

            async def post(self, url, headers=None, json=None):
                seen.append(json)
                return _Resp()

        monkeypatch.setattr(ai_service.httpx, "AsyncClient", _Client)
        monkeypatch.setattr(ai_service, "OPENROUTER_API_KEY", "test")
        return seen

    def test_sends_the_model_id_and_768p(self, monkeypatch):
        import asyncio

        import ai_service

        seen = self._capture(monkeypatch)
        asyncio.run(ai_service.generate_video(prompt="A founder reaches for their phone.",
                                             duration=10, model="heygen-video-1"))
        assert len(seen) == 1
        assert seen[0]["model"] == "heygen/heygen-video-1"
        assert seen[0]["resolution"] == "768p"
        assert seen[0]["aspect_ratio"] == "9:16"
        assert seen[0]["duration"] == 10

    def test_a_removed_h3_max_key_falls_back_to_heygen_inside_the_provider(self, monkeypatch):
        """ADR 0327: a direct caller still naming the removed H3 Max —
        a stale row, an old script — is resolved to the default before
        anything is sent, the same last-resort guard the Hailuo 3 test
        below pins."""
        import asyncio

        import ai_service

        seen = self._capture(monkeypatch)
        asyncio.run(ai_service.generate_video(prompt="A founder reaches for their phone.",
                                             duration=10, model="minimax-h3-max"))
        assert seen[0]["model"] == "heygen/heygen-video-1"
        assert seen[0]["resolution"] == "768p"

    def test_a_removed_key_falls_back_to_heygen_inside_the_provider(self, monkeypatch):
        """
        Hailuo 3 left the catalog in ADR 0221, so a direct caller still
        naming it — a stale row, an old script — is resolved to the default
        before anything is sent, the same last-resort guard the unknown-key
        test below pins. The payload is HeyGen's: its id and its 768p — and
        no generate_audio key, even though the caller asked for audio: the
        live endpoint refused that field on Nov 28 2026, so it is never
        sent for this model (see the capability test above).
        """
        import asyncio

        import ai_service

        seen = self._capture(monkeypatch)
        asyncio.run(ai_service.generate_video(prompt="A founder reaches for their phone.",
                                             duration=10, model="minimax-h3",
                                             generate_audio=True))
        assert seen[0]["model"] == "heygen/heygen-video-1"
        assert seen[0]["resolution"] == "768p"
        assert "generate_audio" not in seen[0]

    def test_heygen_sends_768p_and_no_audio_field(self, monkeypatch):
        """
        The whole point of the entry, reversed on Nov 28 2026: the live
        endpoint refuses generate_audio with a 400 even though the listing
        shows it accepted, so asking for audio must NOT put the field in
        the payload — 768p still rides, and the provider applies its own
        audio handling. This is the regression pin for the talking-render
        failure Kasra hit live: it fails while the catalog flag stands
        True and passes once the field is never sent.
        """
        import asyncio

        import ai_service

        seen = self._capture(monkeypatch)
        asyncio.run(ai_service.generate_video(prompt="A founder reaches for their phone.",
                                             duration=10, model="heygen-video-1",
                                             generate_audio=True))
        assert seen[0]["model"] == "heygen/heygen-video-1"
        assert seen[0]["resolution"] == "768p"
        assert "generate_audio" not in seen[0]

    def test_heygen_resolution_override_reaches_the_payload(self, monkeypatch):
        """
        480p is offered as an explicit test choice: a requested override must
        reach the payload verbatim rather than being overwritten by the default.
        """
        import asyncio

        import ai_service

        seen = self._capture(monkeypatch)
        asyncio.run(ai_service.generate_video(prompt="A founder reaches for their phone.",
                                             duration=10, model="heygen-video-1",
                                             resolution="480p"))
        assert seen[0]["model"] == "heygen/heygen-video-1"
        assert seen[0]["resolution"] == "480p"

    def test_unlisted_resolution_falls_back_to_the_catalog_default(self, monkeypatch):
        """
        The payload layer is the last-resort guard: an unlisted value never
        reaches the provider, where it is a 400 after billing the attempt.
        (The studio endpoint refuses it first with the allowed list.)
        """
        import asyncio

        import ai_service

        seen = self._capture(monkeypatch)
        asyncio.run(ai_service.generate_video(prompt="A founder reaches for their phone.",
                                             duration=10, model="heygen-video-1",
                                             resolution="2K"))
        assert seen[0]["resolution"] == "768p"
        seen = self._capture(monkeypatch)
        asyncio.run(ai_service.generate_video(prompt="A founder reaches for their phone.",
                                             duration=10, model="minimax-h3-max",
                                             resolution="2K"))
        assert seen[0]["resolution"] == "768p"

    def test_face_rides_as_first_frame_not_references(self, monkeypatch, tmp_path):
        """
        HeyGen takes the photo as the opening frame — the pinned hard
        anchor — not as an input_references suggestion, which let the
        face drift. Same face, different field; the data-URI encoding
        is unchanged.
        """
        import asyncio

        import ai_service

        face = tmp_path / "face.png"
        face.write_bytes(bytes.fromhex(
            "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
            "0000000d49444154789c626001000000ffff0300000600055d3866680000000049454e44ae426082"))
        seen = self._capture(monkeypatch)
        asyncio.run(ai_service.generate_video(prompt="A founder reaches for their phone.",
                                             duration=10, model="heygen-video-1",
                                             reference_image_path=face))
        assert "input_references" not in seen[0]
        frames = seen[0]["frame_images"]
        assert len(frames) == 1
        assert frames[0]["frame_type"] == "first_frame"
        assert frames[0]["image_url"]["url"].startswith("data:image/png;base64,")

    def test_unknown_key_still_falls_back_inside_the_provider(self, monkeypatch):
        """
        The 400 for an unknown key lives at the API boundary, not here. This
        records that generate_video itself remains a last-resort guard, so a
        direct caller cannot reach the provider with a nonsense model.
        """
        import asyncio

        import ai_service

        seen = self._capture(monkeypatch)
        asyncio.run(ai_service.generate_video(prompt="A founder reaches for their phone.",
                                              duration=10, model="not-a-real-model"))
        assert seen[0]["model"] == "heygen/heygen-video-1"




class TestDurationPlanning:
    """
    A second model call is only justified when the duration genuinely exceeds
    one pass, so these rules must be exact.
    """

    def test_duration_within_one_pass_needs_no_extension(self):
        plan = vp.plan_duration("heygen-video-1", 12)
        assert plan["primary_seconds"] == 12
        assert plan["needs_extension"] is False
        assert plan["extension_seconds"] == 0

    def test_over_limit_splits_into_primary_plus_extension(self):
        plan = vp.plan_duration("heygen-video-1", 30)
        assert plan["primary_seconds"] == 15
        assert plan["extension_seconds"] == 15
        assert plan["needs_extension"] is True

    def test_split_is_explicitly_explained(self):
        plan = vp.plan_duration("heygen-video-1", 20)
        assert plan["needs_extension"] is True
        assert any("second job" in a for a in plan["adjustments"])

    def test_a_second_job_is_needed_past_15s(self):
        for want in (20, 30):
            plan = vp.plan_duration("heygen-video-1", want)
            assert plan["needs_extension"] is True
            assert plan["primary_seconds"] == 15

    def test_below_provider_floor_is_raised(self):
        plan = vp.plan_duration("heygen-video-1", 2)
        assert plan["primary_seconds"] == vp.capability("heygen-video-1")["min_duration"]
        assert any("cannot go below" in a for a in plan["adjustments"])

    def test_never_returns_zero(self):
        assert vp.plan_duration("heygen-video-1", 1)["primary_seconds"] > 0

    def test_adjustment_records_provider_fallback(self):
        plan = vp.plan_duration("aleph-2", 20)
        assert plan["model"] != "aleph-2"
        assert plan["adjustments"]

    def test_clamp_helper_matches_plan(self):
        assert vp.clamp_for_single_pass("heygen-video-1", 30) == 15


PLAN = {
    "hook_line": "Stop writing empty pages",
    "script": "Taskly gives you one prompt and a reminder.",
    # Exactly two sections, as the plan schema now demands: the hook, then the
    # middle that develops it and stops at the moment the presenter reaches for
    # their phone. There is no demonstration beat and no closing beat — the
    # founder records the demo and adds their own call to action.
    "beat_timeline": [
        {"start": 0, "end": 3, "label": "hook", "text": "Stop writing empty pages"},
        {"start": 3, "end": 20, "label": "middle", "text": "The blank page loses its grip"},
    ],
    "overlays": [{"start": 0, "end": 3, "text": "one prompt"}],
    "visual_direction": "Close on hands, then a screen recording.",
    "voice_direction": "Warm and unhurried",
    "sound_direction": "Lo-fi bed",
    # A note to the founder about what to record themselves. It is stored on the
    # project and read in their studio, and it must never reach a render.
    "demo_brief": "Record yourself tapping the timer once.",
    # The two retired fields are left in deliberately. Their columns survive in
    # the schema for rows written before they were dropped, so this fixture is
    # what proves a stale one cannot reach a prompt.
    "feature_emphasis": "The task timer",
    "cta": "Try the free trial",
}
PROFILE = {"brand_name": "Taskly", "app_category": "Productivity"}
TEMPLATE = {
    "name": "Quick App Demonstration",
    "visual_style": "screen_recording_first",
    "camera_pacing": "follows the interaction",
    "middle_structure": "Name the friction, then stop at the reach.",
    "continuation_structure": "Complete one task, then CTA.",
}


class TestSinglePassPrompt:
    def test_one_prompt_covers_the_hook_and_the_middle(self):
        """
        Was `test_one_prompt_covers_hook_and_continuation`, and it asserted the
        plan's CTA reached the prompt.

        A video is now ONE render with exactly two sections: a hook and a
        middle. There is no continuation in the old sense — it is not a second
        clip — and no CTA, because the founder adds their own after the demo they
        record. So the third assertion became the property that matters more:
        nothing from the retired CTA column can reach the render.
        """
        prompt = gp.build_single_pass_prompt(PLAN, PROFILE, TEMPLATE, 20)
        # The whole timeline must be described in a single generation.
        assert "Stop writing empty pages" in prompt
        assert "The blank page loses its grip" in prompt
        assert "Try the free trial" not in prompt
        # And the founder's demo brief is a note to them, not to the model.
        assert "Record yourself tapping the timer once." not in prompt

    def test_the_prompt_says_the_demo_and_close_are_not_generated(self):
        """
        The strongest form of "no CTA reaches the render": the prompt does not
        merely omit one, it forbids the model from inventing a demonstration or
        a request, and says where the video stops.
        """
        prompt = gp.build_single_pass_prompt(PLAN, PROFILE, TEMPLATE, 20)
        lowered = prompt.lower()
        assert "do not film the app being used" in lowered
        assert "do not ask the viewer to do anything" in lowered
        assert "never reach toward" in lowered
        assert "physical ending" in lowered
        assert "reaches for their phone" not in lowered
        assert "adds their own call to action" in lowered

    def test_the_middle_boundary_comes_from_the_hook_length(self):
        """
        The two sections are split at the hook's own length, so the plan and the
        render agree on where the hook ends instead of each re-deriving it.
        """
        prompt = gp.build_single_pass_prompt(PLAN, PROFILE, TEMPLATE, 20)
        assert "The first 3 seconds are the hook" in prompt
        assert "The rest of the 20 seconds are the middle" in prompt

    def test_demands_a_single_coherent_take(self):
        prompt = gp.build_single_pass_prompt(PLAN, PROFILE, TEMPLATE, 20)
        assert "single coherent take" in prompt.lower()
        assert "20-second" in prompt

    def test_forbids_rendering_app_ui_or_text(self):
        prompt = gp.build_single_pass_prompt(PLAN, PROFILE, TEMPLATE, 20)
        lowered = prompt.lower()
        for banned in ("interface", "screenshot", "price", "rating", "logo"):
            assert banned in lowered
        assert "do not draw or render" in lowered

    def test_requests_vertical_framing(self):
        prompt = gp.build_single_pass_prompt(PLAN, PROFILE, TEMPLATE, 20)
        assert "9:16" in prompt

    def test_includes_beat_timings(self):
        prompt = gp.build_single_pass_prompt(PLAN, PROFILE, TEMPLATE, 20)
        assert "0-3s" in prompt
        assert "3-20s" in prompt

    def test_no_text_appears_on_screen(self):
        prompt = gp.build_single_pass_prompt(PLAN, PROFILE, TEMPLATE, 20)
        assert "No text appears on screen at all" in prompt
        assert "added afterwards" not in prompt

    def test_uses_the_real_app_name(self):
        prompt = gp.build_single_pass_prompt(PLAN, PROFILE, TEMPLATE, 20)
        assert "Taskly" in prompt

    def test_extension_prompt_does_not_repeat_the_hook(self):
        prompt = gp.build_single_pass_prompt(
            PLAN, PROFILE, TEMPLATE, 10, is_extension=True
        )
        lowered = prompt.lower()
        assert "continues" in lowered
        assert "do not re-introduce" in lowered
        assert "repeat the hook" in lowered

    def test_primary_prompt_does_not_claim_to_continue(self):
        prompt = gp.build_single_pass_prompt(PLAN, PROFILE, TEMPLATE, 20)
        assert "CONTINUES an existing video" not in prompt

    def test_the_fallback_bans_background_music(self):
        """
        Dialogue and music arrive in one inseparable native-audio pass, so the
        ban has to be explicit prompt text — otherwise every fallback render
        arrives with a music bed under the speech. The founder's saved sound
        direction is deliberately not read: music is banned from these renders,
        so printing it would hand the model an instruction the product overrides.
        """
        prompt = gp.build_single_pass_prompt(PLAN, PROFILE, TEMPLATE, 20)
        assert "No background music" in prompt
        assert "voice only" in prompt
        assert "Sound direction:" not in prompt
        # The fixture's own sound direction must not leak through either.
        assert "Lo-fi bed" not in prompt
        assert "licensed audio" not in prompt

    def test_the_fallback_defaults_to_energetic_delivery(self):
        """
        A plan with no voice direction still needs a delivery: without this the
        model invents its own pace, usually slow and flat. A plan that HAS one
        keeps it — the default only fills the gap.
        """
        voiceless = {k: v for k, v in PLAN.items() if k != "voice_direction"}
        prompt = gp.build_single_pass_prompt(voiceless, PROFILE, TEMPLATE, 20)
        assert "fast, upbeat, high-energy" in prompt
        voiced = gp.build_single_pass_prompt(PLAN, PROFILE, TEMPLATE, 20)
        assert "Voice direction: Warm and unhurried" in voiced

    def test_no_composited_assets_section(self):
        # Face-only product: the photograph is covered by the person anchor
        # and nothing else can be attached, so the prompt no longer lists
        # real assets to composite — and no on-screen text is planned at all.
        prompt = gp.build_single_pass_prompt(PLAN, PROFILE, TEMPLATE, 20)
        assert "Real app assets" not in prompt

    def test_person_anchor_locks_the_face(self):
        plan = dict(PLAN, assets=[{
            "kind": "character_reference", "name": "Founder face",
            "label": "Founder face", "file_path": "face.png",
        }])
        prompt = gp.build_single_pass_prompt(plan, PROFILE, TEMPLATE, 20)
        assert "the person in the attached character reference" in prompt

    def test_missing_plan_fields_do_not_crash(self):
        prompt = gp.build_single_pass_prompt({}, {}, {}, 15)
        assert isinstance(prompt, str) and len(prompt) > 0

    def test_person_anchor_ignores_retired_kinds(self):
        assert gp.person_anchor_notes([]) == ""
        assert gp.person_anchor_notes([{"kind": "screenshot", "name": "Home"}]) == ""
        assert "character reference" in gp.person_anchor_notes(
            [{"kind": "character_reference", "name": "Home"}])


class TestAppearanceIsLockedAndClothingIsNot:
    """
    The person's appearance comes from their photograph and nothing may change
    it; their clothing is the one thing a scene may decide.

    This split is the whole policy. It exists because the render prompt used to
    (a) require the clothing to match the photograph, which contradicted the
    scene deciding it, and (b) say the person was "animated rather than
    re-imagined" while only asking the model to *match* what it was shown —
    which is how a founder with short hair got long black hair added, because
    nothing forbade adding any.
    """

    ANCHOR = [{"kind": "character_reference", "name": "face.png"}]

    def test_the_anchor_forbids_adding_to_the_hair(self):
        anchor = gp.person_anchor_notes(self.ANCHOR)
        # Naming hair specifically, since that is what the model invents:
        # video models express motion in hair by lengthening it.
        assert "do not add, lengthen, restyle or recolour their hair" in anchor
        assert "same hairline, colour, length, texture and parting" in anchor
        # And the general form, so the next invented attribute is covered too.
        assert "do not add or remove anything absent from the image" in anchor

    def test_the_anchor_no_longer_asks_for_the_person_to_be_animated(self):
        """
        "Animated rather than re-imagined" is removed rather than reworded: it
        is the phrasing that invited hair growth in the first place. Movement is
        still asked for, but as movement only — the identity stays fixed.
        """
        anchor = gp.person_anchor_notes(self.ANCHOR)
        assert "animated rather than re-imagined" not in anchor
        assert "Move and speak naturally, but do not change who they are" in anchor

    def test_the_anchor_no_longer_binds_clothing_to_the_photograph(self):
        anchor = gp.person_anchor_notes(self.ANCHOR)
        assert "clothing as they appear in the photograph" not in anchor
        # ...and it says the opposite, so the two halves cannot be misread.
        assert "Their clothing is the one exception" in anchor

    def test_the_anchor_still_names_the_photograph_as_the_only_authority(self):
        anchor = gp.person_anchor_notes(self.ANCHOR)
        assert "the person in the attached character reference" in anchor
        assert "The image is the only authority on the person" in anchor

    def test_a_scene_may_choose_the_wardrobe_and_it_is_locked(self):
        """
        Clothing belongs to the scene, so it reaches the lock and holds for both
        sections like the room does. Its trailer already forbade re-wardrobing;
        this is what makes that enforceable.
        """
        lock = gp.character_scene_lock({
            "scene": {"wardrobe": "teal scrubs, silver ID badge", "lighting": "cool fluorescents"},
        })
        assert "wardrobe: teal scrubs, silver ID badge" in lock
        assert "THE SCENE AND THE DELIVERY ARE LOCKED" in lock

    def test_a_legacy_written_appearance_is_still_refused(self):
        """
        Strategies written before `character` was dropped still carry one. It
        stays excluded by name — a fabricated face next to the real photograph
        is the failure that put a founder's own face on someone else.
        """
        assert gp.character_scene_lock({
            "character": {
                "appearance": "a late-20s nurse", "hairstyle": "low bun",
                "wardrobe": "teal scrubs", "age_range": "late 20s",
            },
        }) == ""

    def test_an_empty_wardrobe_simply_omits_the_line(self):
        """
        Degrades gracefully: a strategy that named no clothing falls back to the
        photograph's own, so nothing breaks and the rest of the lock still ships.
        """
        lock = gp.character_scene_lock({
            "scene": {"wardrobe": "", "lighting": "cool fluorescents"},
        })
        # The labelled field line is what carries the value; the trailer still
        # says "do not re-wardrobe", so the bare word is always present.
        assert "wardrobe:" not in lock
        assert "lighting: cool fluorescents" in lock

    def test_the_strategy_schema_actually_carries_a_wardrobe(self):
        """
        A field the schema never asks for is never returned, so the scene cannot
        choose clothing at all. This is the whole reason wardrobe was readmitted
        alongside — and the reason it is a scene field rather than a character
        one.
        """
        import ai_service

        assert "wardrobe" in ai_service.STRATEGY_SCENE_FIELDS

    def test_setting_guidance_demands_active_varied_places(self):
        """
        Bedrooms and car interiors are the model's lazy defaults: enclosed,
        easy to hold stable. Without explicit steering every strategy comes
        back sitting indoors. The guidance must demand the opposite — a
        person doing something in a concrete, preferably outdoor place tied
        to the usage moment or the outcome — or the render stays redundant.
        """
        import ai_service

        block = ai_service.scene_location_guidance()
        lowered = block.lower()
        assert "usage_moments" in lowered
        assert "kitchen" in lowered and "desk" in lowered
        assert "bedroom" in lowered and "car" in lowered
        for needle in ("walking", "outdoor", "sitting"):
            assert needle in lowered, f"setting guidance never says {needle!r}"
        assert "coastal" in lowered or "trail" in lowered or "market" in lowered
        normalized = ai_service.normalize_strategy(
            {"scene": {"wardrobe": "a grey knit jumper"}}
        )
        assert normalized["scene"]["wardrobe"] == "a grey knit jumper"


class TestRenderPromptLengthCap:
    """
    HeyGen Video's prompt ceiling is 4,090 characters (ADR 0327: it is the
    only model's ceiling, and the builders are built against it). The
    founder cannot fix an over-long prompt themselves — the verbosity
    lives in model-generated strategy text, not in anything they typed —
    so the builders must guarantee the cap instead of letting a long
    strategy spend a failed submit.
    """
    BIG = "w " * 3000

    def _verbose_strategy(self):
        big = self.BIG
        return {
            "hook_line": big, "hook_concept": big, "hook_action": big,
            "hook_dialogue": big, "hook_promise": big,
            "strategy_summary": big, "audience_problem": big,
            "emotional_triggers": [big] * 6, "messaging_pillars": [big] * 6,
            "primary_feature": big, "desired_outcome": big,
            "differentiation_beat": big,
            "scene": {
                "location": big,
                "camera_angle": big, "framing": big, "lighting": big,
                "color_palette": big,
            },
            "performance": {"movement": big, "voice_delivery": big},
            "segments": [
                {"role": "hook", "goal": big, "script": big, "action": big},
                {"role": "middle", "goal": big, "script": big, "action": big},
            ],
        }

    def _verbose_template(self):
        big = self.BIG
        return {
            "opening_structure": big, "middle_structure": big,
            "visual_style": big, "camera_pacing": big, "hook_seconds": 3,
        }

    def _verbose_profile(self):
        return {
            "brand_name": "Taskly",
            "must_not_show": [self.BIG] * 10,
        }

    def _verbose_assets(self):
        return [{"kind": "character_reference", "name": self.BIG}]

    def test_segment_prompt_stays_within_the_provider_limit(self):
        """
        Every variable field at 6,000 chars — far past anything a strategy,
        template, profile or asset label really carries — must still assemble
        under RENDER_PROMPT_LIMIT, HeyGen's 4,090 since ADR 0327. The fit is
        structural (scaling, condensing, the tightest tier), so the saturated
        fixture lands under the one ceiling there is.
        """
        prompt = gp.build_segment_prompt(
            strategy=self._verbose_strategy(),
            profile=self._verbose_profile(),
            template=self._verbose_template(),
            duration=12,
            assets=self._verbose_assets(),
            plan={"hook_seconds": 3},
        )
        assert len(prompt) <= gp.RENDER_PROMPT_LIMIT, (
            f"verbose render prompt is {len(prompt)} chars, over the "
            f"{gp.RENDER_PROMPT_LIMIT} ceiling — a submit this long 400s."
        )

    def test_the_render_bans_background_music(self):
        """
        Same inseparable-track problem as the fallback: the main path never
        had a sound section at all, so music arrived purely on model defaults.
        The ban is fixed text, unconditional on strategy content, so an empty
        strategy already carries it.
        """
        prompt = gp.build_segment_prompt(
            strategy={}, profile={}, template={}, duration=12,
            assets={}, plan={"hook_seconds": 3},
        )
        assert "No background music" in prompt
        assert "voice only" in prompt

    def test_clipping_never_amputates_the_identity_close(self):
        """
        The cap is enforced by clipping variable content, never by cutting the
        finished tail: the person anchor and the same-individual close are the
        worst part of the prompt to lose, and they sit at the end.
        """
        prompt = gp.build_segment_prompt(
            strategy=self._verbose_strategy(),
            profile=self._verbose_profile(),
            template=self._verbose_template(),
            duration=12,
            assets=self._verbose_assets(),
            plan={"hook_seconds": 3},
            prompt_budget=6800,
        )
        assert prompt.startswith("Create ONE continuous 12-second")
        assert "The person on camera is the same individual" in prompt
        assert prompt.rstrip().endswith("under the same light.")

    def test_single_pass_prompt_stays_within_the_provider_limit(self):
        """
        The no-strategy fallback reads founder-written fields (script, beats)
        that are equally unbounded, so it gets the same guarantee:
        a 12-beat plan at 6,000 chars a field still assembles
        under the ceiling.
        """
        big = self.BIG
        prompt = gp.build_single_pass_prompt(
            plan={
                "hook_line": big, "script": big,
                "visual_direction": big, "voice_direction": big,
                "sound_direction": big, "tone": big,
                "beat_timeline": [
                    {"start": i, "end": i + 1, "label": "b", "text": big}
                    for i in range(12)
                ],
                "assets": self._verbose_assets(),
            },
            profile=self._verbose_profile(),
            template=self._verbose_template(),
            duration=20,
        )
        assert len(prompt) <= gp.RENDER_PROMPT_LIMIT, (
            f"verbose fallback prompt is {len(prompt)} chars, over the "
            f"{gp.RENDER_PROMPT_LIMIT} ceiling — a submit this long 400s."
        )


class TestRecoverableErrors:
    @pytest.mark.parametrize("message", [
        "Request timed out",
        "HTTP 429 rate limit exceeded",
        "HTTP 502 bad gateway",
        "HTTP 503 service unavailable",
        "Connection reset by peer",
        "Server temporarily overloaded",
    ])
    def test_transient_failures_are_retryable(self, message):
        assert gp.is_recoverable_error(message) is True

    @pytest.mark.parametrize("message", [
        "Blocked by content policy",
        "Safety system triggered",
        "Unsupported parameter: duration",
        "Validation error: prompt too long",
        "Video job not found (404). It may have expired.",
        # Real provider refusal of the character reference photo: the model
        # vendors it as InputImageSensitiveContentDetected. Retrying the same
        # photo burns money and always fails identically.
        '{"error":{"code":"InputImageSensitiveContentDetected.PrivacyInformation",'
        '"message":"The request failed because the input image contains private content"}}',
        "Video generation failed (HTTP 400): {\"error\":{\"message\":\"HTTP 400: "
        "{\"error\":{\"code\":\"InputImageSensitiveContentDetected.PrivacyInformation\"}}\"}}}}",
    ])
    def test_permanent_failures_are_not_retryable(self, message):
        assert gp.is_recoverable_error(message) is False

    def test_empty_message_is_not_retryable(self):
        assert gp.is_recoverable_error("") is False
        assert gp.is_recoverable_error(None) is False


class TestProviderRefusalMessage:
    def test_photo_refusal_gets_a_human_message(self):
        import ai_service
        message = ai_service.describe_provider_refusal(
            '{"error":{"code":"InputImageSensitiveContentDetected.PrivacyInformation",'
            '"message":"The request failed because the input image"}}'
        )
        assert message is not None
        assert "privacy filter" in message
        assert "different photo" in message
        # Short enough to survive the server's truncation of the submit
        # detail: the raw nested JSON used to arrive cut off mid-string.
        assert len(message) <= 190

    def test_unrecognised_provider_error_is_left_to_the_caller(self):
        """
        This helper classifies only the failures it can explain. An unrecognised
        body must return None so the caller can describe the request it sent,
        rather than being told the photo was the problem.
        """
        import ai_service
        assert ai_service.describe_provider_refusal("HTTP 500 internal error") is None
        assert ai_service.describe_provider_refusal("") is None
        assert ai_service.describe_provider_refusal(None) is None

    def test_non_refusal_errors_get_no_message(self):
        import ai_service
        assert ai_service.describe_provider_refusal("Request timed out") is None
        assert ai_service.describe_provider_refusal("HTTP 500 internal error") is None
        assert ai_service.describe_provider_refusal("") is None
        assert ai_service.describe_provider_refusal(None) is None


class TestPromptFitGuarantee:
    """
    The builder's contract is that the FINAL assembled prompt fits the
    budget it was given (ADR 0255).

    The live failure: a fixed-camera project whose presenter stays silent.
    The submit path reserves the silence direction's 459 characters from
    HeyGen's 4,090, so the builder works to 3,631 — and handed back a
    prompt over even that, which the guard then refused with instructions
    to cut the script. Two faults combined: the condensed floor the fit
    subtracts is the HANDHELD floor (2,475) while a fixed camera's
    condensed fixed text measures 2,588, and the final walk restarted
    its stepping from a scale sized as though the prompt in hand were
    unscaled — eight decaying steps from ~0.83 never reach the ~0.03
    scale where this prompt actually fits, so the walk ran out of steps
    still over budget and returned the over-budget assembly.
    """

    SCRIPT = (
        "At the market stall I count the coins twice and lose track of the "
        "total. The list in my head slips away every time someone calls my "
        "name across the rows."
    )
    HOOK = (
        "I'm trying to keep count, Saturday morning, and the coins keep "
        "slipping away from me."
    )
    ACTION = (
        "Frame one is already moving: the hand snaps up holding the phone, thumb "
        "turning it to the lens; on that beat the brows lift and the eyes widen, "
        "jaw dropping open; the hand drops out of frame as the shoulders break "
        "forward and they step in; end on the sharp look into the camera."
    )
    LOCATION = (
        "the covered market hall in the old town, beside the vegetable stall by the "
        "north entrance, early on a Saturday morning in June"
    )

    def _kwargs(self):
        strategy = {
            "hook_line": self.HOOK,
            "hook_concept": (
                "The viewer catches the middle of a gesture they did not see "
                "start, so they have to stay to find out what it was about."
            ),
            "hook_action": self.ACTION,
            "hook_dialogue": "Delivered straight to camera, quick and a little breathless, like a confession.",
            "hook_promise": "the count finally holds",
            "camera_setup": "fixed",
            "final_beat": "They lower the phone slowly, look down at the coins in their palm, and give one small, satisfied nod.",
            "audience_problem": "Market traders and flea-market sellers who count cash takings by hand several times a day and keep losing the total halfway through the count.",
            "mechanism_beat": "The running total is kept out loud, coin by coin, so the count lives outside their head and a interruption no longer wipes it clean.",
            "payoff_beat": "By the last coin the total is simply there, said once, and the morning rush no longer means starting the whole count again.",
            "differentiation_beat": "Unlike a calculator app it never asks them to stop, unlock a phone and type with full hands in the middle of serving a customer.",
            "primary_feature": "A voice-kept running total for cash counted by hand, built for people whose hands and eyes are busy with the money itself.",
            "desired_outcome": "They finish the count once, trust the number, and get back to the customers waiting at the stall without the recount dread.",
            "emotional_triggers": ["the recount dread", "mid-count interruption", "queue pressure", "quiet pride"],
            "messaging_pillars": ["the total survives interruptions", "hands stay on the money", "one count, said once", "made for market mornings"],
            "strategy_summary": "A market-morning story: the count keeps slipping at the stall until the total is kept out loud, coin by coin, and the recount dread is gone.",
            "scene": {
                "location": self.LOCATION,
                "lighting": "soft morning light through the hall's glass roof, warm and even",
                "color_palette": "warm ambers and greens, gentle contrast, nothing neon or cold",
                "visual_style": "natural footage from a placed camera, true colours, even light",
                "character_positioning": "centred in frame, the stall's stacked crates and hanging scale visible just behind the shoulder",
                "wardrobe": "a plain rust-coloured overshirt over a white tee, sleeves pushed up",
                "props": "a handful of coins, a paper list, stacked crates of oranges",
            },
            "performance": {
                "movement": "small, quick, restless movements; hands busy with the coins throughout",
                "voice_delivery": "fast, warm, a little out of breath, like telling a friend mid-errand",
            },
            "segments": [
                {"role": "hook", "goal": "Stop the scroll inside the first half second with the coin fumble, mid-count, before a word is spoken.",
                 "script": self.HOOK, "action": self.ACTION},
                {"role": "middle", "goal": "Develop the fumble through one more lost count into the moment they finally reach for the phone.",
                 "script": self.SCRIPT,
                 "action": "The shoulders drop; the coins are counted again slowly, one by one, into the open palm, lips moving with each coin."},
            ],
        }
        return dict(
            strategy=strategy,
            profile={"brand_name": "CoinCount", "app_category": "Finance",
                     "must_not_show": ["bank logos", "card numbers", "a rival app", "cash totals on screen"]},
            template={"opening_structure": "Open mid-action on the problem, the moment already going wrong.",
                      "middle_structure": "Stay in the same moment and let it build to the reach for the phone."},
            duration=15,
            assets=[{"kind": "character_reference", "name": "Kasra reference photo"}],
            plan={"hook_seconds": 4, "location": self.LOCATION},
        )

    def test_the_fixed_silent_build_fits_its_budget(self):
        """The reproduced incident: builder budget 4,090 − 459 (the silent
        reserve) on a fixed-camera strategy. The returned prompt must fit
        the budget it was given, so the assembled prompt plus the silence
        direction lands under HeyGen's real ceiling."""
        assert 140 <= len(self.SCRIPT) <= 155  # an in-band script (ADR 0255)
        prompt = gp.build_segment_prompt(
            **self._kwargs(), prompt_budget=4090 - 459, script_sacred=True)
        assert len(prompt) <= 4090 - 459, (
            f"builder returned {len(prompt)} chars against a 3631 budget; "
            "the fit was meant to save this render, not hand it back over"
        )

    def test_the_script_survives_the_squeeze_byte_identical(self):
        """Fitting is the direction wording's job: the founder's spoken
        script reaches the prompt whole, exactly as approved."""
        prompt = gp.build_segment_prompt(
            **self._kwargs(), prompt_budget=4090 - 459, script_sacred=True)
        assert self.SCRIPT in prompt
        assert self.HOOK in prompt

    def test_the_fixed_floors_match_their_constants(self):
        """The fit subtracts a floor per camera setup; a fixed camera's
        fixed text is longer than the handheld text the one floor was
        measured on, so it carries its own measured constants."""
        empty = dict(profile={}, template={}, duration=10, assets={},
                     plan={"hook_seconds": 3})
        fixed_strategy = {"camera_setup": "fixed"}
        full = gp.build_segment_prompt(
            strategy=fixed_strategy, prompt_budget=6800, **empty)
        condensed = gp.build_segment_prompt(
            strategy=fixed_strategy, prompt_budget=4096, **empty)
        assert len(full) == gp.FIXED_FULL_PROMPT_FLOOR
        assert len(condensed) == gp.FIXED_CONDENSED_PROMPT_FLOOR
        # Nov 30 2026 (render fix round): the selfie condensed floor
        # rose past the fixed one when the final beat's no-phone guard
        # was restated with its reason — the handheld condensed text
        # is now the longer of the two, measured, not assumed.
        assert gp.FIXED_CONDENSED_PROMPT_FLOOR < gp.CONDENSED_PROMPT_FLOOR

    def test_the_fallback_build_also_fits_a_tight_budget(self):
        """The no-strategy builder had no final walk at all: its correction
        loop bottomed out at MIN_SCALE and returned whatever it had — here
        3,180 characters against a 3,100 budget, measured on this fixture.
        The budget is below anything the submit path passes; the pin is the
        builder's own stated contract, that the scale is corrected until
        the prompt fits."""
        prose = (
            "The morning rush is already building at the stall and the queue is watching. "
            "Every coin has to be counted twice because the first count never survives "
            "an interruption. It is the same small dread every single market day."
        )
        plan = {"hook_line": prose, "script": prose * 2,
                "visual_direction": prose, "voice_direction": prose,
                "tone": prose, "camera_setup": "fixed",
                "beat_timeline": [
                    {"start": i * 1.5, "end": i * 1.5 + 1.5,
                     "label": "beat", "text": prose}
                    for i in range(10)
                ]}
        prompt = gp.build_single_pass_prompt(
            plan=plan,
            profile={"brand_name": "Test",
                     "must_not_show": ["a hospital corridor", "a competitor's app icon"]},
            template={"name": "T", "opening_structure": prose,
                      "middle_structure": prose, "hook_seconds": 3,
                      "visual_style": prose, "camera_pacing": prose},
            duration=15, prompt_budget=3100, script_sacred=True,
        )
        assert len(prompt) <= 3100, (
            f"fallback builder returned {len(prompt)} chars against a 3100 budget"
        )

    def test_the_ceiling_refusal_is_gone(self):
        """ADR 0327: the refusal Kasra hit live — a 4,108-character prompt,
        18 over HeyGen's 4,090, answered with "Switch to MiniMax H3 Max" —
        is deleted, not reworded. The builder function that composed it
        no longer exists, and no capability record offers a roomier
        ceiling to switch to."""
        assert not hasattr(gp, "prompt_ceiling_refusal")
        for cap in vp.list_capabilities(include_ineligible=True):
            assert cap["prompt_char_limit"] <= 4090
            assert "minimax" not in cap["key"]
            assert "MiniMax" not in cap["name"]

    def test_a_saturated_strategy_and_photo_fit_speaking_and_silent(self):
        """The guarantee at its hardest: every field saturated (the
        TestRenderPromptLengthCap fixture), a photo attached, the script
        held sacred — at HeyGen's full 4,090 and at the silent build's
        3,631, on both cameras. Before the tightest tier existed, the
        fixed silent build bottomed out 26 over its budget; the tier's
        trimmed direction phrasing is what lands it under."""
        cap = TestRenderPromptLengthCap()
        for camera in ("handheld", "fixed"):
            strategy = cap._verbose_strategy()
            strategy["camera_setup"] = camera
            for budget in (4090, 4090 - 459):
                prompt = gp.build_segment_prompt(
                    strategy=strategy,
                    profile=cap._verbose_profile(),
                    template=cap._verbose_template(),
                    duration=12,
                    assets=cap._verbose_assets(),
                    plan={"hook_seconds": 3},
                    prompt_budget=budget,
                    script_sacred=True,
                )
                assert len(prompt) <= budget, (
                    f"{camera} at budget {budget}: {len(prompt)} chars — the "
                    f"tightest tier did not land the fit it exists to guarantee"
                )


class TestRefusalNamesWhereThePhotoWent:
    """
    The founder-facing refusal describes the request we actually sent.

    Keying that description off frame_images alone reported "without your
    photo" on every reference-image render — false, and it sends someone to
    re-upload a file that did reach the provider. It matters most on the
    reference route: a provider that refuses input_references is exactly the
    case this message exists to make legible, and the first live HeyGen render
    is what settles whether it does.
    """

    _PNG = bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
        "0000000d49444154789c626001000000ffff0300000600055d3866680000000049454e44ae426082"
    )

    @staticmethod
    def _refusing_client(monkeypatch):
        """A provider that 400s a parameter it will not accept.

        Returns the list of request bodies it was sent, so a test can assert on
        the payload the refusal is describing rather than only the message.
        """
        import ai_service

        sent = []

        class _Resp:
            status_code = 400
            text = '{"error": {"message": "unsupported parameter: input_references"}}'

            def json(self):
                return {}

        class _Client:
            def __init__(self, *a, **k):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return False

            async def post(self, url, headers=None, json=None):
                sent.append(json)
                return _Resp()

        monkeypatch.setattr(ai_service.httpx, "AsyncClient", _Client)
        monkeypatch.setattr(ai_service, "OPENROUTER_API_KEY", "test")
        return sent

    def _refusal(self, monkeypatch, **kwargs):
        """Run one submit against the refusing provider; return (message, bodies)."""
        import asyncio

        import ai_service

        sent = self._refusing_client(monkeypatch)
        kwargs.setdefault("duration", 10)
        kwargs.setdefault("prompt", "A founder reaches for their phone.")
        with pytest.raises(RuntimeError) as err:
            asyncio.run(ai_service.generate_video(**kwargs))
        return str(err.value), sent

    def test_a_reference_render_says_the_photo_was_attached(self, monkeypatch):
        """
        The route HeyGen takes. No frame pin may appear in the request — that
        absence is the whole fix — and the refusal has to say the photo was
        attached, because otherwise the founder goes looking for a missed
        upload instead of at the field the provider refused.
        """
        message, sent = self._refusal(
            monkeypatch,
            model="heygen-video-1",
            input_references=[{
                "type": "image_url",
                "image_url": {"url": f"data:image/png;base64,{self._PNG.hex()}"},
            }],
        )
        assert len(sent) == 1
        assert "frame_images" not in sent[0], \
            "a pinned frame is what made the opening the uploaded photo"
        assert [ref["type"] for ref in sent[0]["input_references"]] == ["image_url"]
        assert "reference image" in message
        assert "without your photo" not in message

    def test_a_pinned_frame_render_says_the_photo_opens_it(self, monkeypatch, tmp_path):
        self._refusing_client(monkeypatch)
        face = tmp_path / "face.png"
        face.write_bytes(self._PNG)
        message, sent = self._refusal(
            monkeypatch, model="minimax-h3-max", reference_image_path=face)
        assert sent[0]["frame_images"][0]["frame_type"] == "first_frame"
        assert "opening frame" in message
        assert "without your photo" not in message

    def test_a_render_with_no_photo_says_so(self, monkeypatch):
        self._refusing_client(monkeypatch)
        message, sent = self._refusal(monkeypatch, model="heygen-video-1")
        assert "frame_images" not in sent[0]
        assert "without your photo" in message

    def test_400_quotes_the_provider_and_names_the_request(self, monkeypatch):
        # A loud failure must carry both: what we sent (model, duration,
        # resolution, aspect, photo route) and what the provider said, with no
        # silent fallback to another model.
        self._refusing_client(monkeypatch)
        message, sent = self._refusal(
            monkeypatch,
            model="heygen-video-1",
            duration=15,
            resolution="480p",
            input_references=[{
                "type": "image_url",
                "image_url": {"url": f"data:image/png;base64,{self._PNG.hex()}"},
            }],
        )
        assert "HeyGen Video" in message
        assert "15s" in message
        assert "480p" in message
        assert "reference image" in message
        assert "Provider said:" in message
        assert "unsupported parameter: input_references" in message
        assert "nothing was charged" in message

    def test_provider_excerpt_never_raises(self):
        import ai_service
        assert ai_service._extract_provider_message("") == ""
        assert "oops" in ai_service._extract_provider_message("oops").lower()
        nested = '{"error": {"code": "X", "message": "does not support image input references"}}'
        assert "does not support" in ai_service._extract_provider_message(nested)


class TestSubmitFailureIsPermanent:
    @pytest.mark.parametrize("message", [
        "The provider rejected this render before it started (HTTP 400), so no clip was produced",
        '{"error":{"message":"does not support image input references"}}',
    ])
    def test_400_is_not_retryable(self, message):
        assert gp.is_recoverable_error(message) is False


class TestFinalPhoneFraming:
    @pytest.mark.parametrize("prompt_budget", [gp.RENDER_PROMPT_LIMIT, 4090])
    @pytest.mark.parametrize("field, direction", [
        ("scene.visual_style", "Handheld selfie, close framing."),
        ("performance.movement", "No zoom, but the camera pans left."),
        ("performance.movement", "Holds the recording phone at arm’s length."),
        ("scene.character_positioning", "Tight close-up of her face."),
        ("hook_action", "She walks toward the lens."),
        ("segments.0.action", "The camera pans left."),
        ("camera_beat.gesture", "Push in toward her face."),
    ])
    def test_fixed_camera_refuses_conflicting_strategy_directions(self, prompt_budget, field, direction):
        from ai_service import normalize_strategy

        strategy = {"camera_setup": "fixed", "scene": {
            "location": "kitchen", "lighting": "soft window light", "wardrobe": "blue shirt",
        }, "segments": [{"role": "hook", "action": "Raises her eyebrows."}]}
        target = strategy
        parts = field.split(".")
        for part in parts[:-1]:
            target = target[int(part)] if isinstance(target, list) else target.setdefault(part, {})
        target[parts[-1]] = direction
        strategy = normalize_strategy(strategy)

        with pytest.raises(ValueError, match="Fixed camera") as exc:
            gp.build_segment_prompt(strategy=strategy, profile={}, duration=10,
                                    prompt_budget=prompt_budget, script_sacred=True)
        assert field in str(exc.value)
        assert "rebuild" in str(exc.value).lower()
        assert strategy["scene"]["location"] == "kitchen."
        assert strategy["scene"]["lighting"] == "soft window light"
        assert strategy["scene"]["wardrobe"] == "blue shirt"

    @pytest.mark.parametrize("prompt_budget", [gp.RENDER_PROMPT_LIMIT, 4090])
    def test_fixed_camera_rewrites_handheld_style_wording(self, prompt_budget):
        # ADR 0108: simple setup wording in scene direction is rewritten to
        # the setup the founder picked, so the model never films the wrong
        # setup for a bare style phrase. Action wording that cannot be
        # rewritten by substitution still refuses above.
        from ai_service import normalize_strategy

        strategy = normalize_strategy({"camera_setup": "fixed", "scene": {
            "location": "kitchen", "lighting": "soft window light", "wardrobe": "blue shirt",
            "visual_style": "Not polished, handheld selfie.",
        }, "segments": [{"role": "hook", "action": "Raises her eyebrows."}]})
        assert strategy["scene"]["visual_style"] == "Not polished, fixed camera."
        prompt = gp.build_segment_prompt(strategy=strategy, profile={}, duration=10,
                                         prompt_budget=prompt_budget, script_sacred=True)
        assert "selfie" not in prompt.lower()
        assert strategy["scene"]["location"] == "kitchen."

    @pytest.mark.parametrize("prompt_budget", [gp.RENDER_PROMPT_LIMIT, 4090])
    def test_fixed_camera_keeps_scene_delivery_gestures_and_spoken_words(self, prompt_budget):
        prompt = gp.build_segment_prompt(
            strategy={
                "camera_setup": "fixed", "hook_line": "I took a selfie.",
                "scene": {"location": "kitchen with a frying pan", "lighting": "soft window light",
                          "wardrobe": "blue shirt", "visual_style": "Amateur footage. No zoom, orbit or handheld sway."},
                "performance": {"movement": "A small head tilt, then she raises a second phone into view.",
                                "voice_delivery": "Warm and conversational."},
                "camera_beat": {"gesture": "a small relieved smile"},
                "segments": [{"role": "middle", "script": "Start with one small task."}],
            }, profile={}, duration=10, prompt_budget=prompt_budget, script_sacred=True,
        )
        for detail in ("kitchen with a frying pan", "soft window light", "blue shirt",
                       "Warm and conversational", "A small head tilt", "a small relieved smile",
                       "I took a selfie.", "Start with one small task.", "head to mid-thigh"):
            assert detail in prompt
        assert len(prompt) <= prompt_budget

    @pytest.mark.parametrize("prompt_budget", [gp.RENDER_PROMPT_LIMIT, 4090])
    def test_fixed_camera_is_wide_and_stationary_without_losing_speech(self, prompt_budget):
        prompt = gp.build_segment_prompt(
            strategy={"camera_setup": "fixed", "hook_line": "Stop waiting.",
                      "camera_beat": {"gesture": "a small relieved smile"},
                      "segments": [{"role": "middle", "script": "Start with one small task."}]},
            profile={}, template={"camera_pacing": "handheld orbit right", "visual_style": "handheld selfie"}, duration=10,
            plan={"hook_line": "Stop waiting.", "script": "Start with one small task.", "hook_seconds": 3},
            prompt_budget=prompt_budget, script_sacred=True,
        )
        assert "head to mid-thigh" in prompt
        assert "stationary" in prompt
        assert "both hands" in prompt
        assert "a small relieved smile" in prompt
        assert "selfie" not in prompt.lower()
        assert "orbit right" not in prompt
        assert "then hold that angle" not in prompt
        assert "Stop waiting." in prompt
        assert "Start with one small task." in prompt
        assert "whole phone" in prompt
        assert len(prompt) <= prompt_budget

    @pytest.mark.parametrize("prompt_budget", [gp.RENDER_PROMPT_LIMIT, 4090])
    def test_selfie_final_beat_survives_full_and_condensed_prompts(self, prompt_budget):
        # The camera is the phone in their hand, so the final moment carries
        # the physical ending chosen for this render, never a phone (ADR 0093).
        ending = "Eyes drop off to the side for a beat, then snap back to the lens with a small nod."
        prompt = gp.build_segment_prompt(
            strategy={"scene": {"camera_angle": "Eye-level handheld 1.1 metres away."},
                      "camera_beat": {"direction": "left", "gesture": "a slight puzzled head tilt"},
                      "final_beat": ending},
            profile={}, template={}, duration=10, plan={"hook_seconds": 3},
            prompt_budget=prompt_budget,
        )
        assert "1.1 metres" not in prompt
        assert gp.SELFIE_STARTING_SHOT in prompt
        assert "HANDHELD SELFIE" in prompt
        assert "straight-on" in prompt
        assert "when the story begins" not in prompt.lower()
        assert "orbit left" not in prompt
        assert "a slight puzzled head tilt" in prompt
        assert "same distance from the face" not in prompt
        condensed = prompt_budget < gp.CONDENSE_BELOW
        assert "Final 1-2s" in prompt
        assert ending in prompt
        assert "raises the phone into view" not in prompt
        assert "whole phone" not in prompt
        assert "never reach toward" in prompt
        assert "no phone/camera" in prompt or "never reach toward" in prompt
        assert "split-second hold" in prompt or "split second" in prompt
        assert "about a metre away" in prompt
        if condensed:
            assert "face central" in prompt
        else:
            assert "central 88%" in prompt
            assert "Physical only" in prompt
        assert gp.camera_move_section(
            {"camera_beat": {"direction": "left", "gesture": "a slight puzzled head tilt"}},
            3, prompt_budget < gp.CONDENSE_BELOW,
        ) in prompt
        assert len(prompt) <= prompt_budget

    @pytest.mark.parametrize("prompt_budget", [gp.RENDER_PROMPT_LIMIT, 4090])
    def test_fixed_camera_keeps_the_phone_handoff(self, prompt_budget):
        # Both hands are free: the phone handoff survives in both budget modes.
        prompt = gp.build_segment_prompt(
            strategy={"camera_setup": "fixed",
                      "camera_beat": {"direction": "left", "gesture": "a small relieved smile"}},
            profile={}, template={}, duration=10, plan={"hook_seconds": 3},
            prompt_budget=prompt_budget,
        )
        assert gp.FIXED_STARTING_SHOT in prompt
        assert "Camera stays locked" in prompt
        assert "raises the phone into view" in prompt
        assert "whole phone" in prompt
        assert "Final 1-2s" in prompt
        assert "no phone on camera" not in prompt
        assert len(prompt) <= prompt_budget

    def test_fixed_camera_survives_a_saturated_strategy_at_every_ceiling(self):
        kwargs = TestPerProviderPromptBudget()._verbose_kwargs()
        kwargs["strategy"]["camera_setup"] = "fixed"
        for key in vp.STUDIO_ELIGIBLE:
            limit = vp.capability(key)["prompt_char_limit"]
            prompt = gp.build_segment_prompt(
                **kwargs, prompt_budget=limit, script_sacred=vp.script_is_sacred(key),
            )
            assert "head to mid-thigh" in prompt
            assert "Camera stays locked" in prompt
            assert "whole phone" in prompt
            assert gp.SELFIE_STARTING_SHOT not in prompt
            assert len(prompt) <= limit

    def test_fixed_camera_fits_the_action_to_the_room(self):
        # ADR 0233 extends ADR 0219's indoor rule from place to activity
        # at the render prompt too: the fixed starting shot states that
        # every action is one that fits the room. The fuller restaging
        # instruction lives in the plan and strategy prompts, which write
        # the actions; this is the render's compact backstop, and it must
        # survive saturation at the tightest ceiling.
        prompt = gp.build_segment_prompt(
            strategy={"camera_setup": "fixed"},
            profile={}, template={}, duration=10, plan={"hook_seconds": 3},
        )
        assert "every action is one that fits that room" in prompt
        kwargs = TestPerProviderPromptBudget()._verbose_kwargs()
        kwargs["strategy"]["camera_setup"] = "fixed"
        for key in vp.STUDIO_ELIGIBLE:
            limit = vp.capability(key)["prompt_char_limit"]
            saturated = gp.build_segment_prompt(
                **kwargs, prompt_budget=limit, script_sacred=vp.script_is_sacred(key),
            )
            assert "every action is one that fits that room" in saturated
            assert len(saturated) <= limit
        # Handheld carries no such line: the rule is fixed-only.
        handheld = gp.build_segment_prompt(
            strategy={"camera_setup": "handheld"},
            profile={}, template={}, duration=10, plan={"hook_seconds": 3},
        )
        assert "every action is one that fits that room" not in handheld

    @pytest.mark.parametrize("direction", ["left", "right"])
    def test_selfie_final_beat_survives_a_saturated_strategy_at_every_ceiling(self, direction):
        kwargs = TestPerProviderPromptBudget()._verbose_kwargs()
        kwargs["strategy"]["camera_beat"] = {
            "direction": direction, "gesture": "a small relieved smile",
        }
        for key in vp.STUDIO_ELIGIBLE:
            limit = vp.capability(key)["prompt_char_limit"]
            prompt = gp.build_segment_prompt(
                **kwargs, prompt_budget=limit, script_sacred=vp.script_is_sacred(key),
            )
            assert gp.SELFIE_STARTING_SHOT in prompt
            assert "HANDHELD SELFIE" in prompt
            assert "straight-on" in prompt
            assert "orbit" not in prompt or "no orbit" in prompt
            assert f"orbit {direction}" not in prompt
            assert "a small relieved smile" in prompt
            assert "when the story begins" not in prompt.lower()
            assert "same distance from the face" not in prompt
            assert "then hold" not in prompt
            assert "on the hook line" not in prompt
            assert "push in and arc" not in prompt
            assert "Final 1-2s" in prompt
            assert "raises the phone into view" not in prompt
            assert "whole phone" not in prompt
            assert "never reach toward" in prompt
            assert "no phone/camera" in prompt or "never reach toward" in prompt
            assert final_beat.DEFAULT_ENDING in prompt
            assert "about a metre away" in prompt
            assert len(prompt) <= limit


class TestPerProviderPromptBudget:
    """
    RENDER_PROMPT_LIMIT is HeyGen Video's 4,090 (ADR 0327) — the only
    ceiling there is. A caller working to a lower budget cannot be handed
    the same prompt: it 400s, and the founder pays for the attempt.
    These pin the scaling.
    """

    # Derived, never typed in: a literal here goes stale the moment a ceiling
    # moves, and a stale literal keeps testing a budget no provider uses.
    _TIGHTEST = min(
        vp.capability(k)["prompt_char_limit"] for k in vp.STUDIO_ELIGIBLE
    )

    def _verbose_kwargs(self):
        """
        A strategy with every field saturated, so the prompt is as large as this
        code can build.

        Sized from the real refusal, not invented. A founder's render came back
        4,689 characters against Grok's ceiling; this saturates every field and
        reaches well past that, so the ceiling tests below are strictly harder
        than the case that actually failed.

        Every field the assembler reads has to be populated, not just the obvious
        ones: `scene` and `performance` feed the locked-scene block, which is the
        single largest variable section at 1,100 characters. A fixture missing
        them lands around 4,775 and fits every ceiling whether the scaling works
        or not, which is how the floor-blind formula survived the first version
        of this test.
        """
        big = "P" * 900
        return {
            "strategy": {
                "hook_line": "H" * 200, "hook_concept": "C" * 200,
                "hook_action": "A" * 200, "hook_promise": "P" * 200,
                "hook_dialogue": "D" * 200,
                "audience_problem": big, "primary_feature": big,
                "desired_outcome": big, "differentiation_beat": big,
                "strategy_summary": big, "proof_moment": big, "key_takeaway": big,
                "emotional_triggers": [big] * 5, "messaging_pillars": [big] * 5,
                "objection_overcomes": [big] * 5,
                "scene": {k: big for k, _ in gp._SECTION_LABELS["scene"]},
                "performance": {k: big for k, _ in gp._SECTION_LABELS["performance"]},
                "segments": [
                    {"role": "hook", "goal": big, "script": big, "action": big},
                    {"role": "middle", "goal": big, "script": big, "action": big},
                ],
            },
            "profile": {
                "brand_name": "Test", "must_not_show": [big] * 8,
                "viewer_objections": [big] * 5,
                "proof_moment": "R" * 900, "usage_moments": [big] * 5,
                "tone_voice": big,
            },
            "template": {
                "name": "T", "opening_structure": big, "middle_structure": big,
                "visual_style": big, "camera_pacing": big,
            },
            "duration": 12,
            "assets": {"character_reference": {
                "kind": "character_reference", "name": "A" * 400,
            }},
            "plan": {"hook_seconds": 3},
        }

    def test_the_fixture_is_harder_than_the_render_that_broke(self):
        """
        Guard the guard. The founder's real prompt was 4,689; if this fixture ever
        assembles below that, every ceiling test resting on it is vacuous and will
        pass without exercising the scaling at all. Measured unscaled — a
        roomy caller budget, so nothing squeezes it.
        """
        unscaled = len(gp.build_segment_prompt(
            **self._verbose_kwargs(), prompt_budget=20000))
        assert unscaled >= 5500, (
            f"fixture assembles to {unscaled} chars, below the 4,689 that actually "
            f"failed and near the 4,775 of a fixture missing the locked-scene "
            f"fields. Ceiling tests resting on it stop testing anything."
        )

    def test_the_default_is_unchanged(self):
        """
        Every pre-existing caller passes no budget, so the assembled prompt must
        be byte-identical to what it was before this parameter existed.
        """
        kwargs = self._verbose_kwargs()
        assert gp.build_segment_prompt(**kwargs) == gp.build_segment_prompt(
            **kwargs, prompt_budget=gp.RENDER_PROMPT_LIMIT
        )

    def test_a_lower_ceiling_produces_a_shorter_prompt(self):
        kwargs = self._verbose_kwargs()
        full = len(gp.build_segment_prompt(**kwargs, prompt_budget=20000))
        tight = len(gp.build_segment_prompt(**kwargs, prompt_budget=self._TIGHTEST))
        assert tight < full

    def test_the_scale_does_not_leak_between_calls(self):
        """
        The scale is a ContextVar, so it must be cleared even though the builder
        is the only thing that sets it. A leak would silently shrink the NEXT
        render's Hailuo prompt.
        """
        kwargs = self._verbose_kwargs()
        before = gp._PROMPT_SCALE.get()
        gp.build_segment_prompt(**kwargs, prompt_budget=1200)
        assert gp._PROMPT_SCALE.get() == before

    def test_the_condensed_flag_does_not_leak_between_calls(self):
        """
        Same reason as the scale. A leak would condense a Hailuo render after a
        Grok one, which is silent: the prompt is still valid, just thinner, and
        nothing in the submit log would say why.
        """
        kwargs = self._verbose_kwargs()
        before = gp._PROMPT_CONDENSED.get()
        gp.build_segment_prompt(**kwargs, prompt_budget=4096)
        assert gp._PROMPT_CONDENSED.get() == before
        assert gp._PROMPT_CONDENSED.get() is before

    def test_every_studio_prompt_fits_its_own_ceiling(self):
        """
        The regression that motivated condensing, on the verbose strategy that
        produced the founder's 4,689-character refusal.

        Scaling the variable budget alone could not fix this: the fixed
        instructions do not scale, and measured with no app data at all they are
        2,047 characters — over half of a 4,090 ceiling. Every provider has to
        fit its real data now, not just the small-strategy case.
        """
        kwargs = self._verbose_kwargs()
        for key in vp.STUDIO_ELIGIBLE:
            limit = vp.capability(key)["prompt_char_limit"]
            prompt = gp.build_segment_prompt(**kwargs, prompt_budget=limit)
            assert len(prompt) <= limit, (
                f"{key}: {len(prompt)} chars exceeds its {limit} ceiling. The "
                f"provider would refuse this submit, and the model is then "
                f"unusable for any realistic strategy."
            )

    def test_the_measured_floors_still_match_their_constants(self):
        """
        The scale divides by the variable space these constants imply, so drift in
        either one silently pushes every prompt back over its ceiling. The scale
        would keep producing plausible numbers while the prompts stopped fitting,
        which is exactly how the 4,689-character refusal happened unnoticed.
        """
        empty = dict(strategy={}, profile={}, template={}, duration=10,
                     assets={}, plan={"hook_seconds": 3})
        full = gp.build_segment_prompt(**empty, prompt_budget=6800)
        condensed = gp.build_segment_prompt(**empty, prompt_budget=4096)
        assert len(full) == gp.FULL_PROMPT_FLOOR
        assert len(condensed) == gp.CONDENSED_PROMPT_FLOOR
        assert gp.CONDENSED_PROMPT_FLOOR < gp.FULL_PROMPT_FLOOR

    def test_every_ceiling_in_the_catalog_is_reachable(self):
        """
        The prompt cannot shrink below the fixed instructions, the founder's
        spoken words, and one character per remaining field. That total — about
        2,960 characters for a saturated strategy — is the floor no ceiling can
        ask under, so a provider whose ceiling fell below it could never render
        at all, and the founder would get a 409 on every project with no way to
        tell which of their words was too many.

        HeyGen's 4,090 is the tightest ceiling in the catalog. The mandatory
        camera-ownership text (the verbatim selfie shot, the orbit/gesture beat
        and the final-phone rule) is what raised the fixed floor; the selfie
        reach/second-hand prohibition added by ADR 0093 (as superseded) costs
        it a little more again. That is the documented trade in ADR 0053: the
        camera instructions outrank descriptive wording, and every catalog
        prompt still fits its own ceiling (pinned separately). The pin is
        recalibrated, not removed, so a further fixed-text addition that spends
        the remaining slack still fails here instead of at a provider 400.
        """
        kwargs = self._verbose_kwargs()
        tightest = min(
            vp.capability(k)["prompt_char_limit"] for k in vp.STUDIO_ELIGIBLE
        )
        prompt = gp.build_segment_prompt(
            **kwargs, prompt_budget=2000, script_sacred=True)
        assert len(prompt) > 2000, (
            "a saturated prompt fit under 2,000 characters, so the irreducible "
            "floor has moved and this margin no longer means anything"
        )
        assert tightest >= len(prompt) + 50, (
            f"the tightest ceiling ({tightest}) is within 50 chars of this "
            f"builder's {len(prompt)}-character floor; the fixed-text budget has "
            f"no room left, and a saturated strategy would be refused on that "
            f"provider — trim existing fixed wording before adding more"
        )

    def test_the_fallback_prompt_floor_still_matches_its_constant(self):
        """The other builder's floor is load-bearing for the same reason.

        The strategy builder's floor is pinned above; this is the no-strategy
        path's, and it now divides a scale the same way. A stale value here
        means a scale that is slightly too generous, which is invisible until a
        prompt lands over a ceiling again.
        """
        measured = len(gp._assemble_single_pass_prompt({}, {}, {}, 10, "full", False))
        assert measured == gp.SINGLE_PASS_PROMPT_FLOOR

    def test_a_small_overflow_is_squeezed_not_destroyed(self):
        """
        The stage that decides what a founder's prompt says when it will not fit
        whole used to collapse to its most destructive setting every time, so a
        prompt over its ceiling by 101 characters came back with the scene, the
        spoken words and both sections truncated to about ten characters each.

        Two faults combined. The final fit clamped its own scale to MIN_SCALE, so
        it could not be anything but maximally destructive however small the
        overshoot. And it computed that one scale from a linear model of the
        variable text, which is wrong: `_clip` applies an effective limit per
        field, so a field already under its limit does not shrink at all. It
        predicted reclaiming 133 characters a pass and reclaimed 11, exhausted
        its six attempts, and fell through to the collapse.

        So this pins the behaviour rather than a constant: an overflow must cost
        the founder roughly the overflow, not the prompt. A collapse to
        MIN_SCALE lands far below its budget; a squeeze lands within a few
        percent of it.
        """
        kwargs = self._verbose_kwargs()
        full = gp.build_segment_prompt(**kwargs, prompt_budget=6800)
        for overflow in (40, 400):
            budget = len(full) + overflow
            squeezed = gp.build_segment_prompt(**kwargs, prompt_budget=budget)
            assert len(squeezed) <= budget, (
                f"a {overflow}-character overflow did not fit: {len(squeezed)}"
            )
            assert len(squeezed) > budget * 0.9, (
                f"a {overflow}-character overflow cost the founder most of the prompt: "
                f"{len(squeezed)} against a budget of {budget}. The final fit collapsed "
                f"instead of squeezing."
            )

    def test_a_refit_keeps_the_recorded_prohibition_whole(self):
        """
        A refit that clips a prohibition to a stub sends noise, not a rule.

        Fixed-text growth pushed a saturated default-ceiling prompt just over
        6,800, and the refit scaled every field down together — so the render
        was told "a hospita" must not appear while the founder believed the
        whole rule had reached it. The prohibition now holds its full field
        budget on every attempt while the descriptive text absorbs the squeeze.
        """
        kwargs = self._verbose_kwargs()
        kwargs["profile"] = {
            "brand_name": "Test",
            "must_not_show": ["a hospital corridor", "a competitor's app icon"],
        }
        # Full mode (above CONDENSE_BELOW) but far enough under the saturated
        # assembly that the refit always runs: the harder-than-the-render
        # guard above pins that assembly at or past 5,500.
        prompt = gp.build_segment_prompt(**kwargs, prompt_budget=5200)
        assert len(prompt) <= 5200
        assert "a hospital corridor" in prompt
        assert "a competitor's app icon" in prompt

    def test_a_hopeless_overflow_still_collapses_rather_than_looping(self):
        """
        The other end of the same walk. A budget below the fixed floor has no
        room at all, so the walk must terminate at FINAL_SCALE instead of
        iterating -- this is what stops the new loop trading a mangled prompt for
        an unbounded one.
        """
        kwargs = self._verbose_kwargs()
        prompt = gp.build_segment_prompt(**kwargs, prompt_budget=2000, script_sacred=True)
        assert len(prompt) < 4000, f"final fit did not bound the prompt: {len(prompt)}"

    def test_the_app_name_cannot_blow_a_ceiling_on_its_own(self):
        """
        Every value in a prompt scales with the ceiling except the app's name.

        It was the one value that never went through `_clip`, and it appears
        three times in the strategy prompt and once in the fallback one, so it
        was the single input that could push a prompt past a ceiling no amount
        of squeezing could pull back: at 1,200 characters the fallback prompt
        measured 4,453 against HeyGen's 4,090, and the submit guard could only
        refuse it.

        The profile normalizer caps how many items a list has and never how long
        a string is, so a long pasted name reaches the builder whole — which is
        why this is a prompt-side guarantee and not a data-side one.
        """
        long_name = "N" * 1200
        for name in ("heygen-video-1",):
            limit = vp.capability(name)["prompt_char_limit"]
            saturated = dict(self._verbose_kwargs())
            saturated["profile"] = {**saturated["profile"], "brand_name": long_name}
            strategy_prompt = gp.build_segment_prompt(
                **saturated, prompt_budget=limit,
                script_sacred=(name == "heygen-video-1"),
            )
            assert len(strategy_prompt) <= limit, (
                f"{name}: a long app name produced {len(strategy_prompt)} chars, over "
                f"its {limit} ceiling"
            )
            fallback = gp.build_single_pass_prompt(
                plan={k: "D" * 400 for k in (
                    "hook_line", "script", "visual_direction", "voice_direction", "tone")},
                profile={"brand_name": long_name},
                template={"name": "T", "opening_structure": "D" * 80,
                          "middle_structure": "D" * 80, "hook_seconds": 3,
                          "visual_style": "D" * 80, "camera_pacing": "D" * 80},
                duration=15, prompt_budget=limit,
                script_sacred=(name == "heygen-video-1"),
            )
            assert len(fallback) <= limit, (
                f"{name}: the no-strategy prompt is {len(fallback)} chars, over its "
                f"{limit} ceiling — the path that had no budget at all"
            )

    def test_the_fallback_prompt_takes_a_ceiling_and_keeps_the_script(self):
        """
        The regression: HeyGen refused a project with no strategy, while every
        other model rendered the same project.

        This path is the fallback used when a project has no video strategy yet.
        It accepted no budget, so nothing in it could fit a tight ceiling and the
        submit guard's 409 was the only available outcome — a founder reading
        that the script was too long, when the script was the same one the other
        providers had just rendered. It now takes the ceiling and the same
        sacred-script rule, and the founder's words survive the squeeze whole.
        """
        hook = "You do not have a writing problem."
        script = "You have eleven apps and none of them says what matters today."
        limit = vp.capability("heygen-video-1")["prompt_char_limit"]
        prompt = gp.build_single_pass_prompt(
            plan={"hook_line": hook, "script": script,
                  "visual_direction": "D" * 120, "voice_direction": "D" * 120,
                  "tone": "D" * 120},
            profile={"brand_name": "ShiftLog"},
            template={"name": "Stop Doing This", "opening_structure": "D" * 80,
                      "middle_structure": "D" * 80, "hook_seconds": 3,
                      "visual_style": "D" * 80, "camera_pacing": "D" * 80},
            duration=15, prompt_budget=limit, script_sacred=True,
        )
        assert len(prompt) <= limit
        assert hook in prompt, "the founder's hook line lost its tail"
        assert script in prompt, "the founder's script lost its tail"

    def test_the_fallback_prompt_does_not_squeeze_at_a_normal_ceiling(self):
        """
        Fitting a tight ceiling is not a licence to shorten every render.
        At a roomy ceiling the fallback is whole — the scale is clamped at
        1.0 there, so nothing is cut. (The default ceiling is HeyGen's
        tight 4,090 since ADR 0327, so "roomy" is named explicitly.)
        """
        whole = gp.build_single_pass_prompt(
            plan={"hook_line": "A" * 150, "script": "B" * 400,
                  "visual_direction": "C" * 120, "voice_direction": "D" * 120,
                  "tone": "E" * 120},
            profile={"brand_name": "ShiftLog"},
            template={"name": "T", "hook_seconds": 3},
            duration=15,
            prompt_budget=20000,
        )
        assert "A" * 150 in whole
        assert "B" * 400 in whole

    def test_the_variable_budget_excludes_the_fixed_floor(self):
        """
        A ceiling is a TOTAL, so the floor comes out of it before the variables
        get anything. The old scale divided by the total, over-allocating by the
        floor and producing 4,175 characters against a 4,096 ceiling.
        """
        kwargs = self._verbose_kwargs()
        full_budget = len(gp.build_segment_prompt(**kwargs))
        for limit in (4096, 4600, gp.RENDER_PROMPT_LIMIT):
            prompt = gp.build_segment_prompt(**kwargs, prompt_budget=limit)
            headroom = limit - gp.CONDENSED_PROMPT_FLOOR
            assert len(prompt) <= limit
            assert len(prompt) <= (
                gp.CONDENSED_PROMPT_FLOOR + headroom
                if limit < gp.CONDENSE_BELOW
                else limit
            )

    def test_condensing_drops_only_redundant_words(self):
        """
        Condensing exists to buy room for the app-specific brief, so it must not
        quietly become censorship. Every constraint has to survive it, checked
        against the full prompt for the parts it compresses.
        """
        kwargs = self._verbose_kwargs()
        full = gp.build_segment_prompt(**kwargs, prompt_budget=20000)
        condensed = gp.build_segment_prompt(**kwargs, prompt_budget=4096)
        for constraint in (
            "reference photograph",  # identity lock, appears only in the close
            "verified app facts",    # invented-claims rule, merged into the handoff
            "do not",                 # the prohibitions
            "one outfit",
        ):
            assert constraint in full, f"fixture drifted: {constraint!r} not in full"
            assert constraint in condensed, (
                f"condensing dropped {constraint!r} — that is a lost constraint, not "
                f"redundant wording"
            )
        assert len(condensed) < len(full)

    def test_a_nonsense_budget_falls_back_to_the_default(self):
        kwargs = self._verbose_kwargs()
        baseline = gp.build_segment_prompt(**kwargs)
        assert gp.build_segment_prompt(**kwargs, prompt_budget=0) == baseline
        assert gp.build_segment_prompt(**kwargs, prompt_budget="nonsense") == baseline
        assert gp.build_segment_prompt(**kwargs, prompt_budget=-5) == baseline


    def test_the_budget_leaves_the_condensed_path_for_tight_providers_only(self):
        kwargs = self._verbose_kwargs()
        assert gp._budget_scale(4096, True) < 1.0
        assert gp._budget_scale(20000, False) == 1.0
        # A ceiling below the condensed floor still cannot go to zero: a prompt of
        # one-character stubs reads as corruption, so the scale floors at
        # MIN_SCALE and the fit walk takes the rest.
        assert gp._budget_scale(500, True) >= 0.10

    def test_every_studio_model_declares_a_ceiling(self):
        for key in vp.STUDIO_ELIGIBLE:
            limit = vp.capability(key).get("prompt_char_limit")
            assert isinstance(limit, int) and limit > 0, key

    def test_the_protect_flag_does_not_leak_between_calls(self):
        """
        Same reason as the scale: protection is withdrawn mid-render when a
        prompt will not fit, and leaking that would leave the NEXT render short
        of its script with nothing in the logs to explain it.
        """
        kwargs = self._verbose_kwargs()
        assert gp._PROMPT_PROTECT.get() is True
        gp.build_segment_prompt(**kwargs, prompt_budget=self._TIGHTEST)
        assert gp._PROMPT_PROTECT.get() is True

    def test_the_spoken_script_survives_a_tight_ceiling(self):
        """
        The regression that motivates protection. Scaling every value equally cut
        the founder's dialogue mid-word — "he list I actually needed th" — which
        is the one field the render cannot be built without. A prompt missing
        half of what the person says is not a shorter prompt, it is a different
        video.

        Each value here is deliberately longer than its scaled budget and shorter
        than its protected one, and each is asserted WHOLE. Asserting a prefix
        would pass either way and prove nothing: protection only changes how much
        of the tail survives, so the tail is what has to be checked.
        """
        script = (
            "I used to have nine lists open at once, and not one of them was "
            "the list I actually needed that day, which is the whole joke."
        )
        action = (
            "exhales, half a laugh, shrugs once, then looks back down at the desk"
        )
        strategy = {
            "hook_line": "You are not lazy, you are just carrying eleven apps.",
            "segments": [
                {
                    "role": "hook",
                    "goal": "stop the scroll with recognition",
                    "script": script,
                    "action": action,
                },
                {
                    "role": "middle",
                    "goal": "show the relief",
                    "script": "Now there is just the one, already sorted, waiting.",
                    "action": "taps the phone once and slides it face-down",
                },
            ],
        }
        prompt = gp.build_segment_prompt(
            strategy=strategy, profile={}, template={}, duration=10,
            assets={"character_reference": {"kind": "character_reference",
                                           "name": "Founder"}},
            plan={"hook_seconds": 3}, prompt_budget=self._TIGHTEST,
        )
        assert script in prompt, "the spoken script lost its tail"
        assert action in prompt, "the on-camera action lost its tail"
        # And the budget actually is tight enough that protection was needed,
        # otherwise this test would pass with protection switched off.
        scale = gp._budget_scale(self._TIGHTEST, True)
        assert len(script) > 160 * scale, (
            f"fixture is too short to test protection: {len(script)} chars vs a "
            f"scaled budget of {160 * scale:.0f}"
        )

    def test_clipping_ends_cleanly_rather_than_mid_word(self):
        """
        The founder-facing bug this replaced: a hard character cut produced
        instructions like "looks up from the phone, tired, into the le", which a
        model either ignores or reads as complete. This pins the clean ending
        directly, with a value whose budget lands mid-word.
        """
        source = "looks up slowly from the phone into the lens and holds a long beat"
        scale = gp._PROMPT_SCALE.set(1.0)
        condensed = gp._PROMPT_CONDENSED.set(True)
        try:
            clipped = gp._clip(source, 30)
        finally:
            gp._PROMPT_CONDENSED.reset(condensed)
            gp._PROMPT_SCALE.reset(scale)
        assert clipped == "looks up slowly from the", (
            f"expected a word-boundary ending, got {clipped!r}"
        )

    def test_a_line_delimited_block_ends_on_a_line(self):
        """
        The strategy brief and the locked scene are newline-delimited, so cutting
        them mid-line drops a field's label along with its value. Line has to be
        preferred over sentence for those two, or the condensed brief loses whole
        fields that the full prompt keeps.
        """
        scale = gp._PROMPT_SCALE.set(1.0)
        condensed = gp._PROMPT_CONDENSED.set(True)
        try:
            clipped = gp._clip(
                "location: a dark office\nlighting: one lamp\nprops: a phone", 40
            )
        finally:
            gp._PROMPT_CONDENSED.reset(condensed)
            gp._PROMPT_SCALE.reset(scale)
        # 40 reaches just past the first newline, so the line boundary is
        # available. Without the line rule this would stop at the last space
        # instead and read "location: a dark", losing the value with the label.
        assert clipped == "location: a dark office", (
            f"expected the line-boundary ending, got {clipped!r}"
        )

    def test_a_saturated_strategy_still_fits_by_giving_up_protection(self):
        """
        Protection has to be best-effort. Holding the script, brief and locked
        scene at full length costs about 1,000 characters, and a saturated
        strategy can spend more than that on those three alone — which produced a
        4,879 prompt against a 4,090 ceiling and made the model unusable for the
        most detailed founders. The retry has to converge regardless.
        """
        kwargs = self._verbose_kwargs()
        for key in vp.STUDIO_ELIGIBLE:
            limit = vp.capability(key)["prompt_char_limit"]
            prompt = gp.build_segment_prompt(**kwargs, prompt_budget=limit)
            assert len(prompt) <= limit, f"{key}: {len(prompt)} over {limit}"

    def test_the_tail_survives_a_tight_budget(self):
        """
        Clipping must stay structural. Cutting the finished string instead would
        amputate the identity close at the very end, which is the worst part of
        the prompt to lose -- so the ending has to be intact at any budget.
        """
        kwargs = self._verbose_kwargs()
        prompt = gp.build_segment_prompt(**kwargs, prompt_budget=self._TIGHTEST)
        assert "Vertical 9:16 throughout" in prompt
        assert prompt.rstrip().endswith("under the same light.")


class TestHeygenScriptSacred:
    """
    heygen-video-1's 4,090 ceiling tripped the protection withdrawal on
    ordinary strategies: the first assembly came out over budget holding the
    script at full length, protection was withdrawn, and the retry trimmed the
    founder's own words to fit. Sacred keeps the hook line and the two section
    scripts whole on every attempt and takes the whole cut out of the
    direction and template wording instead.
    """

    _HEYGEN = 4090

    def test_heygen_ceiling_is_4090(self):
        assert vp.capability("heygen-video-1")["prompt_char_limit"] == self._HEYGEN

    def _strained_kwargs(self):
        """
        Direction and template wording saturated past the ceiling, with spoken
        lines that fit their budgets — so any trimming the builder does is a
        choice about WHAT to trim, not whether the script fits.
        """
        hook_line = "You are not lazy, you are just carrying eleven apps at once."
        hook_script = (
            "You are not lazy, you are just carrying eleven apps at once, "
            "and none of them tells you what matters today."
        )
        middle_script = (
            "Now there is just the one list, already sorted, waiting for you."
        )
        assert len(hook_line) <= 200
        assert len(hook_script) <= 160
        assert len(middle_script) <= 160
        big = "D" * 900
        kwargs = {
            "strategy": {
                "hook_line": hook_line,
                "hook_concept": big,
                "hook_action": big,
                "hook_dialogue": big,
                "hook_promise": big,
                "strategy_summary": big,
                "audience_problem": big,
                "primary_feature": big,
                "desired_outcome": big,
                "mechanism_beat": big,
                "payoff_beat": big,
                "differentiation_beat": big,
                "emotional_triggers": [big] * 5,
                "messaging_pillars": [big] * 5,
                "scene": {k: big for k, _ in gp._SECTION_LABELS["scene"]},
                "performance": {k: big for k, _ in gp._SECTION_LABELS["performance"]},
                "segments": [
                    {"role": "hook", "goal": big, "script": hook_script,
                     "action": big},
                    {"role": "middle", "goal": big, "script": middle_script,
                     "action": big},
                ],
            },
            "profile": {"brand_name": "Test"},
            "template": {
                "opening_structure": big, "middle_structure": big,
                "visual_style": big, "camera_pacing": big,
            },
            "duration": 12,
            "assets": {},
            "plan": {"hook_seconds": 3},
        }
        return kwargs, hook_line, hook_script, middle_script, big

    def test_the_fixture_actually_strains_the_ceiling(self):
        """
        Guard the guard: if the unscaled assembly fits 4,090, the tests below
        pass without trimming anything. Measured at a roomy budget — the
        default build is budgeted at the ceiling itself since ADR 0327.
        """
        kwargs, _, _, _, _ = self._strained_kwargs()
        full = len(gp.build_segment_prompt(**kwargs, prompt_budget=20000))
        assert full > self._HEYGEN, (
            f"fixture assembles to {full} chars, inside the heygen ceiling — "
            f"nothing below exercises the trim."
        )

    def test_sacred_keeps_the_script_whole_and_trims_direction(self):
        kwargs, hook_line, hook_script, middle_script, big = self._strained_kwargs()
        prompt = gp.build_segment_prompt(
            **kwargs, prompt_budget=self._HEYGEN, script_sacred=True)
        assert len(prompt) <= self._HEYGEN
        assert hook_line in prompt, "the hook line lost its tail"
        assert hook_script in prompt, "the hook script lost its tail"
        assert middle_script in prompt, "the middle script lost its tail"
        # The direction absorbed the cut instead: nothing close to the full
        # 900-character wording survives anywhere in the prompt.
        assert big not in prompt, "direction wording survived whole"
        # And the trim stayed structural: the identity close at the very end
        # is the worst part of the prompt to lose.
        assert "Vertical 9:16 throughout" in prompt

    def test_without_sacred_the_same_script_is_trimmed(self):
        """
        The control: identical input without the flag takes the old path — the
        first assembly comes out over budget, protection is withdrawn, and the
        retry scales the script down with everything else. If this ever passes
        its script assertion, the withdrawal no longer triggers here and the
        fixture above stops testing sacred.
        """
        kwargs, _, hook_script, _, _ = self._strained_kwargs()
        prompt = gp.build_segment_prompt(**kwargs, prompt_budget=self._HEYGEN)
        assert len(prompt) <= self._HEYGEN
        assert hook_script not in prompt, (
            "the script survived without sacred — the withdrawal this guards "
            "against no longer triggers on this fixture"
        )

    def test_a_saturated_strategy_still_fits_with_the_script_held(self):
        """
        The worst case: every field saturated, scripts at 900 characters each.
        Sacred holds the script budgets (200/160/160) rather than the whole
        unbounded text, so the prompt still converges — heygen stays usable
        for the most detailed founders instead of 409ing.
        """
        kwargs = TestPerProviderPromptBudget()._verbose_kwargs()
        prompt = gp.build_segment_prompt(
            **kwargs, prompt_budget=self._HEYGEN, script_sacred=True)
        assert len(prompt) <= self._HEYGEN
        assert "H" * 200 in prompt
        assert "P" * 160 in prompt

    def test_photo_and_prohibitions_still_fit_with_the_script_held(self):
        kwargs = TestPerProviderPromptBudget()._verbose_kwargs()
        kwargs["assets"] = [{"kind": "character_reference", "name": "Founder face"}]
        prompt = gp.build_segment_prompt(
            **kwargs, prompt_budget=self._HEYGEN, script_sacred=True)

        assert len(prompt) <= self._HEYGEN
        assert "H" * 200 in prompt
        assert "P" * 160 in prompt
        assert "; ".join(["P" * 30] * 8) in prompt
        assert "The person on camera is the person in the attached character reference" in prompt
        assert "same face" in prompt
        assert "same hair" in prompt
        assert "not the place" in prompt

    def test_the_sacred_flag_does_not_leak_between_calls(self):
        """
        Same reason as the scale and the protect flag: a leak would hold the
        script at full length on the NEXT render's tighter retry, silently
        unbalancing a budget another provider asked for.
        """
        kwargs, _, _, _, _ = self._strained_kwargs()
        assert gp._PROMPT_SCRIPT_SACRED.get() is False
        gp.build_segment_prompt(
            **kwargs, prompt_budget=self._HEYGEN, script_sacred=True)
        assert gp._PROMPT_SCRIPT_SACRED.get() is False


class TestTheReferenceCarriesNoScene:
    """
    The identity reference used to carry the room.

    A render came back with the uploaded photograph's background, environment,
    clothing and lighting in it, while a portion of the clip was on the planned
    scene. The split is the diagnosis: the prompt wins where the photograph is
    the only signal, and the photograph wins wherever it is still a
    photograph. The person-anchor prompt had said all along that the image is
    authority on the person and "not the place" — and that sentence changes
    nothing, because it is text about pixels rather than an edit to them.

    The crop bounded the person and left the surroundings in: 60% of the face
    width down each side, 100% above it, 40% below the chin. So the room, its
    light and the founder's own garment all still reached the model. These pin
    the part that is fixed by the image rather than by the prompt: the person's
    head stays exact, and the scene does not survive.
    """

    def _portrait(self):
        """A synthetic portrait: a head against a hard-edged room, in a garment.

        The background is a high-contrast checkerboard rather than a soft
        gradient on purpose. A gradient is already defocus-proof, so it would
        pass a blur that leaves a real photograph's structure readable.
        """
        import numpy as np
        from PIL import Image
        width, height = 600, 800
        img = Image.new("RGB", (width, height), (20, 90, 160))
        px = np.array(img)
        yy, xx = np.mgrid[0:height, 0:width]
        px[(((xx // 40) + (yy // 40)) % 2).astype(bool)] = (30, 160, 90)
        fx, fy, fw, fh = 200, 220, 200, 240
        px[fy:fy + fh, fx:fx + fw] = (222, 176, 140)          # skin
        px[fy - 70:fy + 20, fx - 20:fx + fw + 20] = (40, 28, 22)  # hair
        px[fy + fh:fy + fh + 150, fx - 40:fx + fw + 40] = (200, 30, 30)  # garment
        return Image.fromarray(px), (fx, fy, fw, fh, 0.99)

    def _detail(self, arr, region):
        import numpy as np
        y0, x0, h, w = region
        return float(np.asarray(arr, dtype=np.float32)[y0:y0 + h, x0:x0 + w].std())

    def test_the_person_is_untouched_and_the_scene_is_not(self):
        import numpy as np
        import face_crop
        img, bbox = self._portrait()
        out = face_crop.defocus_outside_person(img, bbox)
        before = np.asarray(img, dtype=np.float32)
        after = np.asarray(out, dtype=np.float32)
        fx, fy, fw, fh = 200, 220, 200, 240

        # Identity is not negotiable: the head is returned bit for bit, because
        # a softer reference would trade a scene leak for a worse likeness and
        # that is a strictly worse outcome. Measured well inside the person
        # mask — the feathered edge is supposed to change, and comparing a
        # rectangle corner that overhangs the ellipse would only measure that.
        head = (fy - 40, fx + 40, fh + 60, fw - 80)
        y0, x0, h, w = head
        assert np.array_equal(after[y0:y0 + h, x0:x0 + w], before[y0:y0 + h, x0:x0 + w]), (
            "the face and hair were altered; the reference must be the person "
            "exactly, only the surroundings may change"
        )

        # The room and the garment lose their structure. Measured as detail
        # (local standard deviation), because a blurred room is still a room
        # if its edges are readable.
        for name, region in (
            ("background", (20, 20, 120, 120)),
            ("garment", (fy + fh + 100, fx + 80, 40, 40)),
        ):
            before_detail = self._detail(before, region)
            after_detail = self._detail(after, region)
            assert after_detail < before_detail * 0.6, (
                f"the {name} kept its detail after defocus "
                f"({before_detail:.1f} -> {after_detail:.1f}); a softened room is "
                f"still a room a model can copy"
            )

    def test_the_size_and_the_format_are_preserved(self):
        """The submit path re-reads this file and encodes it directly."""
        import face_crop
        img, bbox = self._portrait()
        out = face_crop.defocus_outside_person(img, bbox)
        assert out.size == img.size
        assert out.mode == "RGB"

    def test_a_degenerate_image_is_returned_untouched(self):
        """Never fail a render over a preprocessing step."""
        import face_crop
        from PIL import Image
        tiny = Image.new("RGB", (4, 4), (10, 20, 30))
        assert face_crop.defocus_outside_person(tiny, (1, 1, 2, 2, 0.9)).size == (4, 4)

    def test_a_failure_inside_the_defocus_returns_the_original(self, monkeypatch):
        """A blur that raises must not take the render with it."""
        import face_crop
        from PIL import Image
        img, bbox = self._portrait()

        def boom(self, radius):
            raise RuntimeError("filter unavailable")
        monkeypatch.setattr(Image.Image, "filter", boom, raising=False)
        assert face_crop.defocus_outside_person(img, bbox) is img

    def test_the_headshot_path_defocuses_instead_of_returning_the_upload(self, monkeypatch):
        """
        A close-up selfie against a busy wall is the same leak as a full shot.

        The face-dominates branch existed to skip a pointless crop, and it
        returned the upload untouched — so the tightest, most background-heavy
        kind of photo was the one that never got any processing at all. It
        keeps skipping the crop and now still defocuses.

        What is asserted is that the upload is processed at all, not that the
        corners vanish. A frame whose face is nearly half the image is mostly
        person, so the head mask legitimately covers most of it and there is
        little background left to take; the strong background measurements
        belong to the full-body portrait above, where there is a real room.
        """
        import numpy as np
        import face_crop
        from PIL import Image
        from pathlib import Path
        import tempfile

        img, _ = self._portrait()
        img = img.resize((300, 300))
        bbox = (60, 60, 190, 220, 0.99)
        assert (bbox[2] * bbox[3]) / (img.size[0] * img.size[1]) * 100 > 40

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "headshot.png"
            img.save(path)
            monkeypatch.setattr(face_crop, "_detect_face", lambda a: bbox)
            out_path = face_crop.crop_face_from_path(path)
            assert out_path != path, "the upload was returned untouched"
            result = np.asarray(Image.open(out_path).convert("RGB"), dtype=np.float32)
        assert not np.array_equal(result, np.asarray(img, dtype=np.float32)), (
            "the headshot branch returned the upload unprocessed; a close-up "
            "against a busy wall keeps its background the same way a full shot does"
        )

    def test_no_face_still_returns_the_upload_unchanged(self, monkeypatch):
        """Graceful degradation is unchanged: nothing to anchor a mask to."""
        import face_crop
        from pathlib import Path
        import tempfile
        img, _ = self._portrait()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "no-face.png"
            img.save(path)
            monkeypatch.setattr(face_crop, "_detect_face", lambda a: None)
            assert face_crop.crop_face_from_path(path) == path


class TestBoundForSubmit:
    """
    The identity reference is embedded as a base64 data URI inside a JSON body,
    and nothing capped it: the upload ceiling is 200 MB, and crop_face_from_path
    crops without resizing -- and two of its three return paths hand back the
    original untouched. A phone photo therefore arrives as megabytes of data URI
    that the provider can refuse without naming anything we control.
    """

    def _photo(self, tmp_path, size, fmt="PNG"):
        from PIL import Image
        img = Image.new("RGB", size, (120, 90, 60))
        path = tmp_path / f"face{fmt.lower() if fmt == 'JPEG' else ''}.{ 'jpg' if fmt == 'JPEG' else 'png'}"
        img.save(path, format=fmt)
        return path

    def test_a_large_photo_is_downscaled(self, tmp_path):
        import face_crop
        src = self._photo(tmp_path, (4000, 3000))
        out = face_crop.bound_for_submit(src)
        from PIL import Image
        with Image.open(out) as img:
            assert max(img.size) <= 1024

    def test_a_small_photo_is_left_alone(self, tmp_path):
        """
        Re-encoding a small JPEG would only lose quality, so a reference already
        inside the bound is passed through byte-identical.
        """
        import face_crop
        src = self._photo(tmp_path, (400, 300), fmt="JPEG")
        assert face_crop.bound_for_submit(src) == src

    def test_the_encoded_size_actually_drops(self, tmp_path):
        """
        The point of the exercise. Noise defeats compression, so this is the
        worst realistic case: a photo that will not compress well but still has
        to fit in a request body.
        """
        import random
        import face_crop
        from PIL import Image
        rnd = random.Random(7)
        img = Image.new("RGB", (4000, 3000))
        img.putdata([
            (rnd.randrange(256), rnd.randrange(256), rnd.randrange(256))
            for _ in range(4000 * 3000)
        ])
        src = tmp_path / "noise.png"
        img.save(src, format="PNG")
        before = src.stat().st_size
        out = face_crop.bound_for_submit(src)
        after = out.stat().st_size
        assert after < before / 4, f"{before} -> {after}"

    def test_bounding_twice_does_not_chain(self, tmp_path):
        import face_crop
        src = self._photo(tmp_path, (4000, 3000))
        once = face_crop.bound_for_submit(src)
        twice = face_crop.bound_for_submit(once)
        assert twice == once

    def test_a_missing_file_is_returned_unchanged(self, tmp_path):
        import face_crop
        missing = tmp_path / "gone.png"
        assert face_crop.bound_for_submit(missing) == missing

    def test_an_unreadable_file_is_returned_unchanged(self, tmp_path):
        """
        Never raises. An oversized-but-valid reference still renders, so losing
        the generation over a failed re-encode would be strictly worse.
        """
        import face_crop
        broken = tmp_path / "broken.png"
        broken.write_bytes(b"this is not an image")
        assert face_crop.bound_for_submit(broken) == broken

    def test_the_result_is_a_jpeg(self, tmp_path):
        """
        The declared MIME has to match the bytes, and image_data_uri derives it
        from the extension.
        """
        import face_crop
        from PIL import Image
        src = self._photo(tmp_path, (2000, 2000))
        out = face_crop.bound_for_submit(src)
        with Image.open(out) as img:
            assert img.format == "JPEG"
class TestOpeningPatternInterrupt:
    """
    The opening is a pattern interrupt, so the physical detail that makes one
    has to survive the trip to the video model.

    It used to not: `hook_action` was clipped to 75 characters, which is roughly
    thirteen words, so a strategy written as ordered timed beats arrived at the
    render as a fragment and the opening reverted to a person standing still and
    then talking. These pin the detail arriving intact at both ceilings.
    """

    # A realistic opening performance: ordered, timed, body part by body part.
    ACTION = (
        "Frame one is already moving: the hand snaps up holding the phone, thumb "
        "turning it to the lens; on that beat the brows lift and the eyes widen, "
        "jaw dropping open; the hand drops out of frame as the shoulders break "
        "forward and they step in; end on the sharp look into the camera."
    )

    def _strategy(self):
        return {
            "hook_line": "Nobody warned me this would happen at 3am.",
            "hook_concept": (
                "The viewer catches the middle of a gesture they did not see "
                "start, so they have to stay to find out what it was."
            ),
            "hook_action": self.ACTION,
            "segments": [
                {
                    "role": "hook",
                    "goal": "Stop the scroll inside half a second.",
                    "script": "Nobody warned me this would happen at 3am.",
                    "action": self.ACTION,
                },
                {
                    "role": "middle",
                    "goal": "Develop it into the moment they reach for the phone.",
                    "script": "I was mid-shift and completely done for the night.",
                    "action": "The shoulders drop, the hands stay low and busy.",
                },
            ],
        }

    def _prompt(self, budget=None):
        kwargs = dict(
            strategy=self._strategy(), profile={"brand_name": "ShiftLog"},
            template={}, duration=12, assets={}, plan={"hook_seconds": 3},
        )
        if budget is None:
            return gp.build_segment_prompt(**kwargs)
        return gp.build_segment_prompt(**kwargs, prompt_budget=budget)

    def test_the_directive_is_in_both_prompt_forms(self):
        """
        Condensing must not cost the model the requirement. The condensed form
        carries every constraint of the full one; only the examples of how to
        satisfy them are dropped. The full form is selected with a roomy
        budget — the default is the tight ceiling itself since ADR 0327.
        """
        full = self._prompt(20000)
        tight = self._prompt(min(vp.capability(k)["prompt_char_limit"]
                                 for k in vp.STUDIO_ELIGIBLE))
        assert gp._OPENING_INTERRUPT in full
        assert gp._CONDENSED_OPENING in tight
        for constraint in ("first frame is already", "half-second", "escalat",
                           "face, gaze, hands", "own situation", "question"):
            assert constraint in full
            assert constraint in tight

    def test_the_directive_precedes_the_beats_it_governs(self):
        """A requirement read after the beats is read as a footnote."""
        full = self._prompt(20000)
        assert full.index(gp._OPENING_INTERRUPT) < full.index(
            "What the person physically does in the opening"
        )

    def test_the_opening_detail_arrives_whole_at_the_default_ceiling(self):
        """The whole point: no fragment of the performance at 280 characters."""
        prompt = self._prompt()
        assert self.ACTION in prompt
        assert f"What the person physically does in the opening: {self.ACTION}" \
            in prompt

    def test_the_opening_detail_survives_condensing(self):
        """
        Protected means protected. HeyGen's 4,090 ceiling is the tight one, and
        losing the physical score there would put the opening back to a talking
        head on the provider most likely to need the help.
        """
        tight = self._prompt(4090)
        assert self.ACTION in tight
        assert len(tight) <= 4090

    def test_the_opening_and_the_middle_share_one_situation(self):
        """
        The failure this closes: a striking opening the rest of the video has
        nothing to do with. The directive says so, and the section headings carry
        the same props and place into both halves, so a strategy that grounds its
        hook on the scene reaches the render with both sections describing it.
        """
        strategy = self._strategy()
        strategy["scene"] = {
            "location": "a hospital corridor at night",
            "props": "a scrunchie on the wrist, a phone in the hand",
        }
        strategy["segments"][1]["action"] = (
            "The scrunchie comes off the wrist and is pocketed; they look back "
            "down the corridor and start walking."
        )
        prompt = gp.build_segment_prompt(
            strategy=strategy, profile={"brand_name": "ShiftLog"},
            template={}, duration=12, assets={}, plan={"hook_seconds": 3},
        )
        assert "hospital corridor at night" in prompt
        assert "scrunchie" in prompt
        assert "own situation" in prompt
        assert prompt.index("HOOK") < prompt.index("MIDDLE")

    def test_a_pathological_opening_still_respects_the_ceiling(self):
        """Detail is never a licence to overflow: the guard is the ceiling."""
        strategy = self._strategy()
        strategy["hook_action"] = "A" * 3000
        strategy["segments"][0]["action"] = "B" * 3000
        prompt = gp.build_segment_prompt(
            strategy=strategy, profile={"brand_name": "ShiftLog"}, template={},
            duration=12, assets={}, plan={"hook_seconds": 3}, prompt_budget=4096,
        )
        assert len(prompt) <= 4096


class TestBindSpokenWords:
    """The spoken words are the founder's approved words, verbatim.

    The strategy prompt also asks the model for its own section scripts, and
    those drafts reached the provider as "spoken, performed naturally" — so a
    founder could approve outcome-framed words on the Review step and hear the
    model's paraphrase in the render. Binding runs after the model call and
    rewrites the two section scripts from the plan, and these tests pin that
    the words that reach the video model are the approved ones.
    """

    def _strategy(self, hook_script="Model wrote this hook.", middle_script="Model wrote this middle."):
        return {
            "hook_line": "Model wrote a hook line.",
            "segments": [
                {"index": 0, "role": "hook", "seconds": 3, "goal": "stop",
                 "script": hook_script, "action": "look up"},
                {"index": 1, "role": "middle", "seconds": 7, "goal": "develop",
                 "script": middle_script, "action": "count"},
            ],
        }

    def test_hook_and_middle_take_the_approved_words(self):
        import ai_service
        plan = {
            "hook_line": "Do you know what triggers your emotions?",
            "script": "Most evenings blur together. Yours ends with one sentence written down.",
        }
        bound, overflow = ai_service.bind_spoken_words(self._strategy(), plan, 3, 10)
        assert bound["hook_line"] == plan["hook_line"]
        assert bound["segments"][0]["script"] == plan["hook_line"]
        assert bound["segments"][1]["script"] == plan["script"]
        assert overflow == {}
        # Delivery stays the model's: the binding touches words, not action.
        assert bound["segments"][1]["action"] == "count"

    def test_the_caller_keeps_its_own_words(self):
        """Binding returns a copy — persisting the caller's dict unbound would
        mean the stored strategy says one thing while the words spoken say
        another, which is exactly the drift being removed."""
        import ai_service
        strategy = self._strategy()
        plan = {"hook_line": "Approved hook.", "script": "Approved middle."}
        bound, _ = ai_service.bind_spoken_words(strategy, plan, 3, 10)
        assert strategy["segments"][1]["script"] == "Model wrote this middle."
        assert bound["segments"][1]["script"] == "Approved middle."

    def test_a_script_opening_with_its_hook_line_does_not_stutter(self):
        import ai_service
        plan = {
            "hook_line": "Do you know what triggers your emotions?",
            "script": "Do you know what triggers your emotions? I never used to notice mine.",
        }
        bound, _ = ai_service.bind_spoken_words(self._strategy(), plan, 3, 10)
        assert bound["segments"][1]["script"] == "I never used to notice mine."

    def test_an_overlong_script_is_cut_at_a_sentence_and_reported(self):
        import ai_service
        script = "First sentence that fits. " + "x" * 500 + " Final payoff sentence."
        bound, overflow = ai_service.bind_spoken_words(
            self._strategy(), {"hook_line": "Hook.", "script": script}, 3, 10
        )
        assert overflow["dropped_chars"] > 0
        assert overflow["budget"] == ai_service.spoken_budget(7)
        # The opening and the sentence that RESOLVES the hook are what survive.
        # The rule used to keep the prefix and cut the tail, and the tail is
        # where the payoff lives: an over-long plan lost the one sentence the
        # middle exists to say. The sentences in between are what give way.
        assert bound["segments"][1]["script"] == (
            "First sentence that fits. Final payoff sentence."
        )
        # The budget is per-second, not flat: a longer middle speaks more.
        assert ai_service.spoken_budget(7) > ai_service.spoken_budget(3)

    def test_no_plan_means_no_binding_and_no_overflow(self):
        """A strategy built without a plan keeps the model's words.

        No approval exists to bind to, and reporting overflow of nothing would
        be a false alarm — so both the words and the record stay untouched."""
        import ai_service
        strategy = self._strategy()
        bound, overflow = ai_service.bind_spoken_words(strategy, None, 3, 10)
        assert bound["segments"][1]["script"] == "Model wrote this middle."
        assert overflow == {}

    def test_a_paraphrased_opening_hook_is_not_spent_twice(self):
        """The hook must be found in the script even when the model introduces it.

        The plan's script is the whole piece, so it normally opens with the hook
        line. Matching was an exact prefix test, so "So, <hook line>? ..." kept
        that copy in the middle: the hook was spoken twice and its characters
        were charged to the middle's seconds, which the render then reports as
        an overflow the founder is asked to fix.
        """
        import ai_service
        hook = "Do you know what triggers your emotions?"
        plan = {
            "hook_line": hook,
            "script": f"So, {hook} I never used to notice mine.",
        }
        part = ai_service.partition_spoken_words(plan, 3, 10)
        assert part["middle_text"] == "I never used to notice mine."
        bound, overflow = ai_service.bind_spoken_words(self._strategy(), plan, 3, 10)
        assert bound["segments"][0]["script"] == hook
        assert bound["segments"][1]["script"] == "I never used to notice mine."
        assert overflow == {}

    def test_a_middle_that_merely_mentions_the_hook_is_left_alone(self):
        """Only a leading sentence is the hook. A longer first sentence that
        happens to contain the hook's words is the middle, and cutting it would
        delete the founder's actual words."""
        import ai_service
        hook = "Save more."
        middle = "Saving more is what I do every payday, once I stopped guessing."
        plan = {"hook_line": hook, "script": middle}
        part = ai_service.partition_spoken_words(plan, 3, 10)
        assert part["middle_text"] == middle

    def test_partition_is_the_one_rule_the_clamp_and_the_gate_share(self):
        """The arrival clamp and the render gate must not disagree.

        The clamp decides a stored script fits; the gate decides the same script
        fits. If they were separate arithmetic, a plan could be stored short
        enough for one and refused by the other, and the founder would have no
        action that resolves it.
        """
        import ai_service
        plan = {
            "hook_line": "Hook line here.",
            "script": "Hook line here. " + "Filler sentence. " * 40 + "The payoff.",
        }
        part = ai_service.partition_spoken_words(plan, 3, 12)
        assert part["dropped_chars"] > 0
        # Whatever the clamp kept is what the gate recomputes as fitting.
        stored = {"hook_line": part["hook_line"], "script": f"{part['hook_line']} {part['kept']}"}
        again = ai_service.partition_spoken_words(stored, 3, 12)
        assert again["dropped_chars"] == 0
        assert again["kept"] == part["kept"]

    def test_bound_words_reach_the_provider_verbatim(self):
        """The end-to-end leg: approved plan words in, identical spoken lines in
        the real segment prompt. This is the user-visible guarantee, asserted
        against the prompt text rather than the strategy dict."""
        import ai_service
        plan = {
            "hook_line": "Do you know what triggers your emotions?",
            "script": "Most evenings blur together. Yours ends with one sentence written down.",
        }
        bound, _ = ai_service.bind_spoken_words(self._strategy(), plan, 3, 10)
        prompt = gp.build_segment_prompt(
            strategy=bound, profile={"brand_name": "Vocolens"}, template={},
            duration=10, assets={}, plan={"hook_seconds": 3},
            prompt_budget=16384,
        )
        assert f'The spoken hook line, delivered on camera: "{plan["hook_line"]}"' in prompt
        assert f'spoken, performed naturally: "{plan["script"]}"' in prompt


class TestOverLengthScriptIsRewrittenToFit:
    """
    A script the model overshot is rewritten to fit BEFORE it is stored or sent,
    so an oversized answer cannot reach the video model and be refused there.

    The rewrite is ONE rule — partition_spoken_words, the same arithmetic the
    render gate and the Review step read — and it keeps whole sentences,
    invents nothing and pads nothing. It drops the sentences in the MIDDLE of
    the body rather than its tail, so the sentence that resolves the hook is
    the last thing cut instead of the first.
    """

    def test_a_script_within_target_is_returned_unchanged(self):
        import ai_service
        text = "Short and natural."
        part = ai_service.partition_spoken_words(
            {"hook_line": "Why does it always go wrong?", "script": text}, 3, 10)
        assert part["kept"] == text
        assert part["dropped_chars"] == 0

    def test_an_over_length_script_is_condensed_to_whole_sentences(self):
        import ai_service
        script = (
            "It changed my evenings completely. "
            "I used to lie awake for hours. "
            "Now I drift off before the second page. "
            "The wind-down starts on its own. "
            "I stopped checking my phone in bed."
        )
        # The middle of a 10s piece with a 3s hook is 7s: 105 characters at the
        # conversational pace.
        part = ai_service.partition_spoken_words(
            {"hook_line": "", "script": script}, 3, 10)
        kept = part["kept"]
        assert part["dropped_chars"] > 0
        assert len(kept) <= ai_service.spoken_budget(7)
        assert kept.endswith(".")
        assert "  " not in kept
        # Whole sentences, taken verbatim: the opening that links back to the
        # hook, and the closing sentence that resolves it.
        assert kept.startswith("It changed my evenings completely.")
        assert kept.endswith("I stopped checking my phone in bed.")

    def test_the_opening_hook_line_is_spoken_from_its_own_column(self):
        """The hook is never cut away, and never doubled into the middle.

        The plan's script is written as the whole piece, so it opens with the
        hook line; the hook is spoken from its own column, so keeping that copy
        in the middle would say the opening twice and charge its characters to
        the middle's seconds.
        """
        import ai_service
        hook = "Do you know what triggers your emotions?"
        script = hook + " " + "I never used to notice mine. " * 6
        plan = {"hook_line": hook, "script": script}
        part = ai_service.partition_spoken_words(plan, 3, 10)
        assert part["dropped_chars"] > 0
        assert part["hook_line"] == hook
        assert not part["kept"].startswith(hook)
        bound, _ = ai_service.bind_spoken_words(
            {"segments": [{"role": "hook"}, {"role": "middle"}]}, plan, 3, 10)
        assert bound["segments"][0]["script"] == hook

    def test_a_single_over_length_sentence_falls_back_to_a_word_cut(self):
        import ai_service
        script = "word " * 80
        part = ai_service.partition_spoken_words(
            {"hook_line": "", "script": script}, 3, 10)
        assert part["dropped_chars"] > 0
        assert len(part["kept"]) <= ai_service.spoken_budget(7)
        assert part["kept"].endswith("word")

    def test_the_result_always_fits_the_render_gate(self):
        """The rewritten text must be one the render gate accepts, or the
        rewrite has only moved the refusal one step later — and re-running the
        rule over it must be a no-op, so saving the trimmed words is stable."""
        import ai_service
        plan = {"hook_line": "Hook.", "script": "Hook. " + "Sentence here. " * 40}
        part = ai_service.partition_spoken_words(plan, 3, 10)
        again = ai_service.partition_spoken_words(
            {"hook_line": part["hook_line"], "script": part["kept"]}, 3, 10)
        assert again["dropped_chars"] == 0
        assert again["kept"] == part["kept"]
