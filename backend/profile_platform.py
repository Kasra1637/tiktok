"""What kind of product an App Profile is: a mobile app or a desktop
product, as extracted from the product's own URLs at research time.

Kasra's order (Dec 1 2026): the closing beat of a fixed-camera Create
render follows the product — a desktop SaaS app ends with the
character sitting down at a computer, a mobile app keeps the phone
handoff. The recognition is automatic and comes from the extraction
the app itself made from the product's URL: the URLs the research
read (an App Store / Google Play listing is a mobile app), the
sources that actually returned text, and the platforms the research
extracted from those pages. It is never a label the founder sets —
`platform_kind` is not an editable field; the research paths write
it from these facts alone, through the one derivation below.

A profile researched before the column existed carries no stored
kind; `resolve_platform_kind` heals it by deriving from the same
stored facts. When the facts cannot tell — a website alone, no
platforms extracted — the kind is empty and every caller keeps
today's behaviour: the derivation never guesses a profile into
the desktop kind.

Pure policy: no HTTP, AI, auth or persistence imports.
"""
import json
from urllib.parse import urlparse

MOBILE = "mobile"
DESKTOP = "desktop"
UNKNOWN = ""

# The research prompt's own platform vocabulary (analyze_app_profile):
# only platforms evidenced by the sources, with "Web" recorded when
# the product runs in a browser or is a web/SaaS app.
_MOBILE_PLATFORMS = {"ios", "android"}
_DESKTOP_PLATFORMS = {
    "web", "macos", "windows", "browser extension", "desktop", "linux",
}

# A store listing is a mobile app's home: a profile the research read
# from one — or was merely given one as a source URL — is a mobile
# app, whichever field the link arrived in.
_STORE_HOSTS = {"apps.apple.com", "itunes.apple.com", "play.google.com"}
_STORE_SOURCE_LABELS = {"app_store", "google_play"}


def _stored_list(value) -> list:
    """A stored list field as a list of strings.

    Rows carry these as JSON text; the research handlers build them
    as Python lists. Both shapes are the same facts."""
    if isinstance(value, (list, tuple)):
        return [str(item) for item in value]
    if isinstance(value, str) and value.strip():
        try:
            parsed = json.loads(value)
        except (json.JSONDecodeError, TypeError):
            return [value]
        if isinstance(parsed, list):
            return [str(item) for item in parsed]
        return [value]
    return []


def _is_store_url(url) -> bool:
    host = urlparse(str(url or "").strip()).netloc.lower()
    return host in _STORE_HOSTS


def derive_platform_kind(profile) -> str:
    """The platform kind a profile's stored research facts prove:
    "mobile", "desktop", or "" when they cannot tell.

    Store evidence is decisive and checked first — a product with a
    store listing is a mobile app even when it also runs on the web.
    Desktop requires extracted platform facts naming only desktop
    platforms; a bare website is not evidence either way.
    """
    facts = profile or {}
    for key in ("appstore_url", "play_url"):
        if str(facts.get(key) or "").strip():
            return MOBILE
    for key in ("website_url", "appstore_url", "play_url"):
        if _is_store_url(facts.get(key)):
            return MOBILE
    sources = {item.strip().lower()
               for item in _stored_list(facts.get("research_sources"))}
    if sources & _STORE_SOURCE_LABELS:
        return MOBILE
    platforms = {item.strip().lower()
                 for item in _stored_list(facts.get("platforms"))}
    if platforms & _MOBILE_PLATFORMS:
        return MOBILE
    if platforms & _DESKTOP_PLATFORMS:
        return DESKTOP
    return UNKNOWN


def resolve_platform_kind(profile) -> str:
    """The kind a caller acts on: the stored record of the
    research-time extraction when one stands, else the derivation
    from the stored facts — the heal for profiles researched
    before the record existed."""
    stored = str((profile or {}).get("platform_kind") or "").strip().lower()
    if stored in (MOBILE, DESKTOP):
        return stored
    return derive_platform_kind(profile)
