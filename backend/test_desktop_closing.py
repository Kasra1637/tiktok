"""The desktop-aware closing beat (Kasra's order, Dec 1 2026).

In the Create flow, a fixed-camera render ends today with the
character raising her phone into view — the handoff that leads into
the founder's demo. Kasra's order: when the app profile is a
NON-mobile product (a desktop SaaS / web app), that ending is wrong —
the character should walk to a computer and sit down at it instead,
leading into the demo at the machine the product actually runs on.
A mobile app keeps the phone ending exactly as it is.

The recognition is automatic and comes from the extraction the app
itself made from the product's URL at research time: the URLs the
research read (a store listing is a mobile app), the sources that
actually returned text, and the platforms the research extracted.
No founder-set label: `platform_kind` is written by the research
paths from those facts alone, and a profile whose stored facts
cannot tell keeps the phone ending — the derivation never guesses
a profile into the computer ending.

The gate is narrow on purpose: Create surface only (HookSnap is
handheld by rule and its prompts stay byte-identical), fixed camera
only, desktop kind only. Every other combination assembles exactly
the prompt it assembled before this round.
"""
import asyncio
import importlib
import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import generation_planning as gp
import profile_platform as pp


@pytest.fixture(autouse=True)
def _fixed_opening_angle(monkeypatch):
    """Pin the hook opening roll, as in test_talking_render_prompt.py:
    these pins judge the closing beat, not the opening angle."""
    monkeypatch.setattr(
        gp, "pick_hook_opening_angle", lambda: "straight-on")


HOOK_LINE = "My head buzzes mornings, I'm holding words before they slip."
SCRIPT = "It sits there unnamed while the morning slides by."


def _create_strategy(camera="fixed"):
    return {
        "hook_line": HOOK_LINE,
        "hook_concept": "Naming the buzzing head before the words slip.",
        "hook_action": "One hand rises to the temple, eyes wide.",
        "segments": [
            {"index": 0, "role": "hook", "seconds": 4,
             "goal": "Stop the scroll on the buzzing head",
             "script": HOOK_LINE,
             "action": "One hand rises to the temple, eyes wide."},
            {"index": 1, "role": "middle", "seconds": 6,
             "goal": "Hold the moment for the demo",
             "script": SCRIPT,
             "action": "The hand drops as she reaches for the words."},
        ],
        "scene": {
            "location": "Bedroom in the morning",
            "camera_angle": "", "framing": "", "lighting": "",
            "visual_style": "", "character_positioning": "",
            "wardrobe": "Plain charcoal t-shirt",
            "props": "", "color_palette": "",
        },
        "performance": {"movement": "Sudden, wide-awake movements."},
        "camera_setup": camera,
    }


def _create_plan(camera="fixed", **extra):
    plan = {"hook_seconds": 4, "location": "Bedroom in the morning",
            "duration_seconds": 10, "camera_setup": camera}
    plan.update(extra)
    return plan


def _create_prompt(profile, budget=6800, camera="fixed", **plan_extra):
    return gp.build_segment_prompt(
        strategy=_create_strategy(camera), profile=profile,
        template={}, duration=10, plan=_create_plan(camera, **plan_extra),
        prompt_budget=budget, silent=False)


# One brand name across the compared profiles: the prompt names the
# app, so a byte-identity pin may differ only in the platform facts.
DESKTOP_PROFILE = {"brand_name": "SameApp", "platforms": ["Web"]}
MOBILE_PROFILE = {"brand_name": "SameApp", "platforms": ["iOS", "Android"]}
UNKNOWN_PROFILE = {"brand_name": "SameApp"}


class TestDerivePlatformKind:
    """The derivation reads only the extraction's own facts: the URLs
    research was given, the sources that actually returned text, and
    the platforms the research extracted from those pages."""

    def test_a_store_url_is_a_mobile_app(self):
        assert pp.derive_platform_kind(
            {"appstore_url": "https://apps.apple.com/us/app/id123"}) == "mobile"
        assert pp.derive_platform_kind(
            {"play_url": "https://play.google.com/store/apps/details?id=x"}
        ) == "mobile"

    def test_a_store_source_that_was_read_is_a_mobile_app(self):
        assert pp.derive_platform_kind(
            {"research_sources": ["app_store"]}) == "mobile"
        assert pp.derive_platform_kind(
            {"research_sources": '["website", "google_play"]'}) == "mobile"

    def test_a_store_link_pasted_as_the_website_is_still_a_store(self):
        """The URL itself is judged, not the field it arrived in."""
        assert pp.derive_platform_kind(
            {"website_url": "https://play.google.com/store/apps/details?id=x"}
        ) == "mobile"

    def test_mobile_platforms_are_a_mobile_app(self):
        assert pp.derive_platform_kind({"platforms": ["iOS"]}) == "mobile"
        assert pp.derive_platform_kind(
            {"platforms": '["Web", "Android"]'}) == "mobile"

    def test_desktop_platforms_only_are_a_desktop_product(self):
        assert pp.derive_platform_kind({"platforms": ["Web"]}) == "desktop"
        assert pp.derive_platform_kind(
            {"platforms": ["macOS", "Windows"]}) == "desktop"
        assert pp.derive_platform_kind(
            {"platforms": ["Browser Extension"]}) == "desktop"

    def test_a_website_alone_cannot_tell(self):
        """A website URL with no extracted platform facts is not
        evidence either way: plenty of mobile apps have websites."""
        assert pp.derive_platform_kind(
            {"website_url": "https://example.com"}) == ""
        assert pp.derive_platform_kind(
            {"research_sources": ["website"]}) == ""

    def test_no_facts_cannot_tell(self):
        assert pp.derive_platform_kind({}) == ""
        assert pp.derive_platform_kind({"platforms": []}) == ""
        assert pp.derive_platform_kind(None) == ""


class TestResolvePlatformKind:
    """The stored record of the research-time extraction wins; a
    profile without one — every profile researched before this
    round — heals by deriving from its stored facts."""

    def test_the_stored_kind_wins(self):
        assert pp.resolve_platform_kind(
            {"platform_kind": "desktop", "platforms": ["iOS"]}) == "desktop"
        assert pp.resolve_platform_kind(
            {"platform_kind": "mobile"}) == "mobile"

    def test_a_missing_kind_heals_from_the_stored_facts(self):
        assert pp.resolve_platform_kind({"platforms": ["Web"]}) == "desktop"
        assert pp.resolve_platform_kind(
            {"play_url": "https://play.google.com/x"}) == "mobile"
        assert pp.resolve_platform_kind({}) == ""

    def test_an_unrecognised_stored_value_heals_too(self):
        assert pp.resolve_platform_kind(
            {"platform_kind": "nonsense", "platforms": ["Web"]}) == "desktop"


class TestDesktopClosingPrompt:
    def test_fixed_desktop_create_ends_at_the_computer(self):
        """The whole order in one prompt: fixed camera, desktop
        profile, Create surface — the closing beat walks her to a
        computer and sits her at it, hands at the keyboard, and no
        phone is raised or held in that beat."""
        prompt = _create_prompt(DESKTOP_PROFILE)
        assert "walks to the computer" in prompt
        assert "sits down at it" in prompt
        assert "hands coming to rest at the keyboard" in prompt
        assert "No phone in her hands" in prompt
        assert "raises the phone" not in prompt

    def test_fixed_desktop_at_the_shipping_tier(self):
        """The condensed form HeyGen's 4,090 ceiling renders with
        carries the computer closing whole and still fits."""
        prompt = _create_prompt(DESKTOP_PROFILE, budget=4090)
        assert len(prompt) <= 4090
        assert "walks to the computer" in prompt
        assert "hands at the keyboard" in prompt
        assert "raises the phone" not in prompt

    def test_fixed_desktop_at_the_tightest_tier(self):
        """Pinned at the assembler, where the tier is exact: the
        tightest squeeze keeps the computer closing in its tightest
        form."""
        strategy = _create_strategy()
        plan = _create_plan()
        t1 = gp._PROMPT_CONDENSED.set(True)
        t2 = gp._PROMPT_TIGHTEST.set(True)
        try:
            prompt = gp._assemble_prompt(
                strategy, DESKTOP_PROFILE, {}, 10, {}, plan)
        finally:
            gp._PROMPT_TIGHTEST.reset(t2)
            gp._PROMPT_CONDENSED.reset(t1)
        assert gp._TIGHTEST_DESKTOP_CLOSING_FRAMING in prompt
        assert "raises the phone" not in prompt

    def test_the_desktop_texts_spend_no_more_than_the_handoff(self):
        """The closing swap is paid for by construction: each
        desktop form is no longer than the phone handoff it
        replaces, so the measured fixed floors — taken on a
        profile that cannot tell — do not move, and a desktop
        assembly fits everywhere the phone one did."""
        assert len(gp._DESKTOP_CLOSING_FRAMING) <= len(gp._PHONE_HANDOFF_FRAMING)
        assert len(gp._CONDENSED_DESKTOP_CLOSING_FRAMING) \
            <= len(gp._CONDENSED_PHONE_HANDOFF_FRAMING)
        assert len(gp._TIGHTEST_DESKTOP_CLOSING_FRAMING) \
            <= len(gp._TIGHTEST_PHONE_HANDOFF_FRAMING)

    def test_a_saturated_fixed_desktop_prompt_still_fits(self):
        strategy = _create_strategy()
        filler = "Detailed direction that keeps elaborating the moment. " * 12
        strategy["hook_action"] = filler
        strategy["hook_concept"] = filler
        for section in strategy["segments"]:
            section["goal"] = filler
            section["action"] = filler
        strategy["performance"]["movement"] = filler
        prompt = gp.build_segment_prompt(
            strategy=strategy, profile=DESKTOP_PROFILE,
            template={}, duration=10, plan=_create_plan(),
            prompt_budget=4090, script_sacred=True, silent=False)
        assert len(prompt) <= 4090
        assert "walks to the computer" in prompt
        assert "raises the phone" not in prompt

    def test_the_stored_kind_alone_drives_the_closing(self):
        """A profile the research recorded as desktop — the stored
        platform_kind, no platform list needed — ends at the
        computer."""
        prompt = _create_prompt(
            {"brand_name": "SameApp", "platform_kind": "desktop"})
        assert "walks to the computer" in prompt
        assert "raises the phone" not in prompt

    def test_fixed_mobile_is_byte_identical_to_today(self):
        """A mobile app keeps the phone ending exactly: same prompt,
        byte for byte, as a profile that cannot tell."""
        for budget in (6800, 4090):
            assert _create_prompt(MOBILE_PROFILE, budget) \
                == _create_prompt(UNKNOWN_PROFILE, budget)
        assert "raises the phone" in _create_prompt(MOBILE_PROFILE)

    def test_fixed_unknown_is_byte_identical_and_keeps_the_phone(self):
        prompt = _create_prompt(UNKNOWN_PROFILE)
        assert gp._PHONE_HANDOFF_FRAMING in prompt
        assert "walks to the computer" not in prompt

    def test_handheld_desktop_is_byte_identical(self):
        """The gate is fixed-camera only: a handheld Create render
        for a desktop product assembles exactly as before."""
        for budget in (6800, 4090):
            assert _create_prompt(DESKTOP_PROFILE, budget, camera="handheld") \
                == _create_prompt(UNKNOWN_PROFILE, budget, camera="handheld")
        assert "walks to the computer" not in _create_prompt(
            DESKTOP_PROFILE, camera="handheld")

    def test_walking_desktop_is_byte_identical(self):
        assert _create_prompt(DESKTOP_PROFILE, camera="walking") \
            == _create_prompt(UNKNOWN_PROFILE, camera="walking")

    def test_hook_surface_fixed_desktop_is_byte_identical(self):
        """HookSnap never takes the computer closing, even built
        (outside production) with a fixed strategy and a desktop
        profile: the surface gate holds, and the fixed hook prompt
        keeps the phone handoff it has today."""
        def hook_prompt(profile):
            strategy = _create_strategy()
            plan = {"surface": "hook_cta", "hook_seconds": 4,
                    "location": "Bedroom in the morning",
                    "duration_seconds": 10, "camera_setup": "fixed"}
            return gp.build_segment_prompt(
                strategy=strategy, profile=profile, template={},
                duration=10, plan=plan, prompt_budget=6800, silent=False)

        assert hook_prompt(DESKTOP_PROFILE) == hook_prompt(UNKNOWN_PROFILE)
        assert "raises the phone" in hook_prompt(DESKTOP_PROFILE)
        assert "walks to the computer" not in hook_prompt(DESKTOP_PROFILE)


@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-desktop-closing-")
    os.environ["TURSO_DATABASE_URL"] = ""
    os.environ["OPENROUTER_API_KEY"] = "test-key-not-real"
    os.environ["CLERK_JWKS_URL"] = ""
    if "server" in sys.modules:
        del sys.modules["server"]
    server = importlib.import_module("server")
    server.DB_PATH = Path(tmpdir) / "test.db"
    asyncio.run(server.init_db())
    yield server
    sys.modules.pop("server", None)


def _run(coro):
    return asyncio.run(coro)


class TestResearchStoresTheKind:
    """The extraction records its own conclusion: research writes
    platform_kind from the URLs it read and the facts it extracted —
    never from a founder-set field (the field is not editable)."""

    def _research(self, api, monkeypatch, payload_kwargs, analyzed):
        from models import AppProfileResearchRequest

        async def fake_fetch(url, max_chars):
            return "A product page with real readable text on it."

        async def fake_analyze(sources, notes):
            return analyzed

        monkeypatch.setattr(api, "_fetch_url_text", fake_fetch)
        monkeypatch.setattr(api, "analyze_app_profile", fake_analyze)
        return _run(api.research_app_profile(
            payload=AppProfileResearchRequest(**payload_kwargs),
            user_id="anonymous"))

    def test_a_store_research_records_mobile(self, api, monkeypatch):
        profile = self._research(
            api, monkeypatch,
            {"appstore_url": "https://apps.apple.com/x"},
            {"brand_name": "ShiftLog", "platforms": []})
        assert profile["platform_kind"] == "mobile"

    def test_a_website_research_with_desktop_platforms_records_desktop(
            self, api, monkeypatch):
        profile = self._research(
            api, monkeypatch,
            {"website_url": "https://desktool.example"},
            {"brand_name": "DeskTool", "platforms": ["Web"]})
        assert profile["platform_kind"] == "desktop"

    def test_a_research_that_cannot_tell_records_nothing(self, api, monkeypatch):
        profile = self._research(
            api, monkeypatch,
            {"website_url": "https://mystery.example"},
            {"brand_name": "Mystery", "platforms": []})
        assert (profile["platform_kind"] or "") == ""

    def test_a_legacy_row_heals_from_its_stored_facts(self, api):
        """Rows researched before the column existed carry no
        stored kind; the resolver derives from what the research
        stored at the time — its URLs and extracted platforms, in
        the row's own JSON-text shape."""
        assert pp.resolve_platform_kind(
            {"platform_kind": None,
             "play_url": "https://play.google.com/x",
             "platforms": '["Android"]'}) == "mobile"
        assert pp.resolve_platform_kind(
            {"platform_kind": "",
             "research_sources": '["website"]',
             "platforms": '["Web"]'}) == "desktop"
        assert json.loads('["Web"]') == ["Web"]
