"""
Tests for the provider capability drift check.

The point of the module is that two providers reached this studio which could
not render anything, and both were discovered by spending a founder's money
rather than by reading a listing. Both failures were visible in the free,
unauthenticated model list beforehand, so these tests pin the comparisons that
would have surfaced them.

compare_catalog_to_live is pure: every case here runs against a fixture, never
the network. Only the fetch wrapper touches OpenRouter, and it is asserted to
return None rather than raise so a boot is never blocked by it.
"""
import asyncio

import pytest

import provider_capabilities as pc
import video_providers as vp


def _healthy_records() -> dict:
    """
    A live record per studio-eligible model, all currently matching.

    compare_catalog_to_live walks every eligible model, so a fixture supplying
    only one of them would report the others as withdrawn and drown the case
    under test. Tests override exactly the one model they are about.
    """
    return {
        "minimax/hailuo-3-max": {
            "id": "minimax/hailuo-3-max",
            "supported_resolutions": ["768p", "480p"],
            "supported_durations": list(range(5, 16)),
            "supported_frame_images": ["first_frame", "last_frame"],
            "generate_audio": False,
            "allowed_passthrough_parameters": ["aigc_watermark"],
        },
        "heygen/heygen-video-1": {
            "id": "heygen/heygen-video-1",
            "supported_resolutions": ["480p", "768p", "2K"],
            "supported_durations": list(range(5, 16)),
            "supported_frame_images": ["first_frame"],
            "generate_audio": False,
            "allowed_passthrough_parameters": [],
        },
        # Muse Video 2's live record as listed at its entry time
        # (Dec 21 2026): 720p only, 4-30s, NO frame images (the
        # photo rides as a reference), and generate_audio true at
        # the model level — its audio is always its own, and the
        # catalog never sends the field, so no state of it is drift.
        "meta/muse-video-2": {
            "id": "meta/muse-video-2",
            "supported_resolutions": ["720p"],
            "supported_durations": list(range(4, 31)),
            "supported_frame_images": [],
            "generate_audio": True,
            "allowed_passthrough_parameters": [],
        },
    }


def _live(**overrides) -> dict:
    """Healthy fixture with the HeyGen entry's fields overridden."""
    live = _healthy_records()
    live["heygen/heygen-video-1"].update(overrides)
    return live


class TestCompareCatalogToLive:
    def test_a_matching_provider_produces_no_warning(self):
        """
        The control case, and the one that decides whether anyone trusts this:
        a check that fires on a healthy catalog is a check nobody reads.
        """
        assert pc.compare_catalog_to_live(_healthy_records()) == []

    def test_a_known_optional_passthrough_is_not_reported(self):
        """
        aigc_watermark has been advertised by the Hailuo entry all along and
        is never sent; it renders fine. Reporting it every boot would mark a
        working model as broken and train everyone to ignore the output.
        """
        assert "aigc_watermark" in pc._KNOWN_OPTIONAL_PASSTHROUGH
        assert pc.compare_catalog_to_live(_healthy_records()) == []

    def test_an_unlisted_resolution_is_reported(self):
        """
        The expensive one: an unlisted resolution 400s on every attempt, so the
        founder pays for the attempt and gets nothing.
        """
        problems = pc.compare_catalog_to_live(_live(supported_resolutions=["480p"]))
        assert any("768p" in p and "heygen" in p for p in problems)



    def test_heygen_audio_accepted_means_no_drift(self):
        """
        HeyGen lists generate_audio as accepted-but-off (False, not null),
        and the catalog no longer requests the field at all (the live
        endpoint refused it on Nov 28 2026, so the flag stands False), so
        the healthy listing is consistent — the drift rule only fires when
        the field is absent entirely (null) while a catalog claims it.
        """
        assert pc.compare_catalog_to_live(_healthy_records()) == []

    def test_heygen_claiming_no_audio_means_no_listing_state_is_drift(self):
        """
        The shipped catalog state since Nov 28 2026: heygen-video-1 does
        not claim native audio (the live endpoint refused generate_audio
        with a 400 though the listing shows it accepted), and the studio
        never sends the field — so NO live listing state for the field,
        listed-off, listed-on or absent entirely, is drift for it.
        """
        assert pc.compare_catalog_to_live(_live(generate_audio=None)) == []
        assert pc.compare_catalog_to_live(_live(generate_audio=False)) == []
        assert pc.compare_catalog_to_live(_live(generate_audio=True)) == []

    def test_a_withdrawn_heygen_model_is_reported(self):
        """
        Retirement tripwire for the fifth entry.
        """
        live = _healthy_records()
        del live["heygen/heygen-video-1"]
        problems = pc.compare_catalog_to_live(live)
        assert any("heygen" in p and "no longer listed" in p for p in problems)

    def test_empty_durations_is_reported(self):
        """
        This is the Avatar IV signature. Its listing declared NO supported
        durations, which is what a text-driven-only provider looks like from
        here -- and the studio always renders from the approved script, so such a
        model can never work.
        """
        problems = pc.compare_catalog_to_live(_live(supported_durations=[]))
        assert any("NO supported durations" in p for p in problems)

    def test_a_first_frame_we_send_to_a_model_with_none_is_reported(self):
        """
        The Hailuo 3 Max failure in a different field: OpenRouter listed the
        field, the provider refused it live, and the only evidence was a 400.
        """
        problems = pc.compare_catalog_to_live(_live(supported_frame_images=[]))
        assert any("first_frame" in p for p in problems)

    def test_a_duration_beyond_the_provider_ceiling_is_reported(self):
        live = _healthy_records()
        live["heygen/heygen-video-1"]["supported_durations"] = list(range(1, 11))
        problems = pc.compare_catalog_to_live(live)
        assert any("longest is 10s" in p for p in problems)

    def test_claiming_audio_the_provider_does_not_list_is_reported(self, monkeypatch):
        """
        generate_audio is null when the field is not accepted at all, and a
        catalog entry claiming audio the provider does not list is drift the
        boot check must report — sending it would 400.

        No shipped entry claims audio any more: heygen-video-1's flag was
        flipped to False on Nov 28 2026 after the live endpoint refused the
        field, so the claim is simulated here by standing the flag back up
        for this test only. The tripwire stays honest for the next entry
        that ever claims the field.
        """
        monkeypatch.setitem(
            vp.VIDEO_MODELS["heygen-video-1"], "supports_native_audio", True)
        # The simulated claim against a provider that lists no field at
        # all is drift the boot check must report.
        problems = pc.compare_catalog_to_live(_live(generate_audio=None))
        assert any("heygen" in p and "generate_audio" in p for p in problems)
        # Consistent: provider lists the field (accepted, off or on).
        assert pc.compare_catalog_to_live(_live(generate_audio=False)) == []
        assert pc.compare_catalog_to_live(_live(generate_audio=True)) == []

    def test_a_withdrawn_muse_video_2_is_reported(self):
        """
        The second model's retirement tripwire, the first model's
        shape: Muse Video 2 is selectable from Dec 21 2026, so its
        disappearance from the live list is drift the boot check
        must name rather than a submit the founder pays to learn.
        """
        live = _healthy_records()
        del live["meta/muse-video-2"]
        problems = pc.compare_catalog_to_live(live)
        assert any("muse-video-2" in p and "no longer listed" in p for p in problems)

    def test_a_muse_duration_ceiling_below_the_catalog_is_reported(self):
        """
        The catalog offers Muse renders up to 30s; a live ceiling
        below that would 400 the longer pieces the studio can
        already ask for.
        """
        live = _healthy_records()
        live["meta/muse-video-2"]["supported_durations"] = list(range(4, 21))
        problems = pc.compare_catalog_to_live(live)
        assert any("muse-video-2" in p and "longest is 20s" in p for p in problems)

    def test_a_new_required_passthrough_is_reported(self):
        """
        The one free warning available against the Avatar IV shape: a parameter
        the studio does not send appearing in the allowed list.
        """
        problems = pc.compare_catalog_to_live(
            _live(allowed_passthrough_parameters=["voice_id"])
        )
        assert any("voice_id" in p for p in problems)


class TestFetchIsNeverFatal:
    def test_a_network_failure_returns_none_rather_than_raising(self, monkeypatch):
        """
        This runs on the boot path. A DNS failure or a hung provider must not be
        able to delay or take down startup, and must not be reported as drift.
        """

        class Boom:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return False

            async def get(self, url):
                raise OSError("network unreachable")

        monkeypatch.setattr(pc.httpx, "AsyncClient", lambda **k: Boom())
        assert asyncio.run(pc.fetch_live_models()) is None
        assert asyncio.run(pc.check_provider_drift()) == []

    def test_a_non_200_returns_none(self, monkeypatch):
        class Resp:
            status_code = 503

        class Client:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return False

            async def get(self, url):
                return Resp()

        monkeypatch.setattr(pc.httpx, "AsyncClient", lambda **k: Client())
        assert asyncio.run(pc.fetch_live_models()) is None


class TestCatalogIsSelfConsistent:
    def test_every_studio_model_has_capability_notes(self):
        """
        A key in STUDIO_ELIGIBLE with no notes falls back to _FALLBACK_NOTES,
        which is deliberately conservative and would understate the model.
        """
        for key in vp.STUDIO_ELIGIBLE:
            assert key in vp._CAPABILITY_NOTES, f"{key} has no capability notes"

    def test_the_live_endpoint_is_reachable_without_a_key(self):
        """
        The whole premise of the check: it must cost nothing to run and need no
        credential, or it would not run on every boot.
        """
        assert pc._MODELS_URL.endswith("/v1/videos/models")
        assert "openrouter.ai" in pc._MODELS_URL
        # No Authorization header is constructed anywhere in the module.
        source = open(pc.__file__, encoding="utf-8").read()
        assert "Authorization" not in source
        assert "OPENROUTER_API_KEY" not in source