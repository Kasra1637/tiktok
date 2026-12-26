"""Shared helpers and Pydantic request models."""
import json
from datetime import datetime, timezone
from typing import List, Optional, Literal
from pydantic import BaseModel, Field, StrictInt


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def row_to_dict(row, columns: list) -> dict:
    """Convert an sqlite3.Row to a dict, parsing JSON fields."""
    JSON_FIELDS = {
        "frames", "generation_spec", "generated_images", "prompt_breakdown",
        "reference_image_ids", "selected_image_ids", "replicable_mechanics",
        "products_services", "messages", "brief", "hashtags", "sound_reference",
        # App Profile (brand_profiles) structured fields
        "support_urls", "platforms", "core_features", "primary_use_cases",
        "problems_solved", "icp_segments", "desired_outcomes",
        "must_not_show", "usage_moments", "viewer_objections",
        "outcome_statements",
        "ctas", "video_themes", "research_sources", "pending_research",
        # Hook Template Library (hook_templates) structured fields
        "app_categories", "audiences", "required_assets", "content_slots",
        "claims_to_respect", "evidence", "trend_evidence",
        # Studio projects (structured plan fields)
        "beat_timeline", "overlays", "assets",
        # The HookSnap bake-off's runner-up hooks (migration step 15):
        # a JSON list of at most two lines on the project row, parsed
        # wherever the row is read like the plan fields above.
        "hook_alternates",
        # The hook line's birth selection (migration step 27): the
        # steering picks the standing line was written under, a JSON
        # object on the project row, parsed wherever the row is read.
        "hook_birth_picks",
        # Story projects (ADR 0228): the sticker plan is a JSON list on
        # the project row, parsed wherever the row is read.
        "sticker_plan",
        # App-specific influencer strategy + per-generation continuity record
        "strategy", "continuity",
        # Generation lineage and refinement history
        "variation_params", "adjustments",
        # Overlay compositions
        "spec", "applied",
    }
    d = {}
    for i, col in enumerate(columns):
        val = row[i]
        if col in JSON_FIELDS and isinstance(val, str):
            try:
                val = json.loads(val)
            except (json.JSONDecodeError, TypeError):
                pass
        d[col] = val
    return d


class OpeningMessagesRequest(BaseModel):
    profile_id: Optional[str] = None
    previous: List[str] = Field(default_factory=list, max_length=20)


class CustomizeRequest(BaseModel):
    environment: Optional[str] = ""
    background: Optional[str] = ""
    clothing: Optional[str] = ""
    custom_instructions: Optional[str] = ""


class BrandContextRequest(BaseModel):
    brand_name: str = ""
    brand_goal: str = ""
    brand_details: str = ""
    duration_seconds: int = 30
    use_original_sound: bool = False


class AppProfileResearchRequest(BaseModel):
    """
    Research an app or software product from its public pages and generate a draft App Profile.

    A website URL, an App Store URL, a Google Play URL, or any combination
    is accepted — at least one source is required. The website often carries
    the richest positioning (who the app is for), so leaving it out builds
    the first draft without it. support_urls is capped server-side; skipped
    URLs are reported, never silently dropped. notes are founder-supplied
    context passed straight to the research prompt.

    page_copy is the no-website door: the founder pastes the words from
    their own product page and the same extraction reads them as a source
    labelled page_copy, alongside (or instead of) the fetched pages. A
    non-blank paste under the server's length floor is refused outright —
    a thin paste must never become a thin profile in silence.
    """
    website_url: Optional[str] = None
    appstore_url: Optional[str] = None
    play_url: Optional[str] = None
    support_urls: Optional[List[str]] = None
    notes: Optional[str] = ""
    page_copy: Optional[str] = None


class ExpectedEditRevision(BaseModel):
    # Older callers can omit this during rollout. The write still checks
    # the revision used for validation before it changes the record.
    expected_revision: Optional[StrictInt] = Field(default=None, ge=1)


class ApproveAppProfileRequest(ExpectedEditRevision):
    """
    Approve an App Profile. When a refresh proposal is pending, it is applied
    to the live fields by default (apply_pending=True) and the version bumps.
    Pass apply_pending=False to approve the current fields as-is and keep the
    pending proposal for later review.
    """
    apply_pending: Optional[bool] = True


# Fields shared by App Profile create/update payloads.
#
# Lists of plain phrases. They serialize to JSON text columns, and the API
# accepts either a list or a comma-separated string.
APP_PROFILE_LIST_FIELDS = (
    "support_urls", "platforms", "core_features", "primary_use_cases",
    "problems_solved", "icp_segments", "desired_outcomes",
    "must_not_show", "usage_moments",
)

# Lists of objects. Same JSON text column, but the members cannot go through
# _normalize_str_list: that flattens a dict to its "label"/"name" key, which
# these triples do not have, so every entry would serialize to "".
APP_PROFILE_OBJECT_LIST_FIELDS = ("viewer_objections", "outcome_statements")

APP_PROFILE_TEXT_FIELDS = (
    "website_url", "appstore_url", "play_url", "notes", "brand_name",
    "brand_description", "niche", "app_category", "target_audience",
    "ideal_customer_profile", "differentiation", "tone_voice",
    "known_limitations", "proof_moment", "raw_extracted_text",
)

APP_PROFILE_EDITABLE_FIELDS = (
    APP_PROFILE_TEXT_FIELDS + APP_PROFILE_LIST_FIELDS + APP_PROFILE_OBJECT_LIST_FIELDS
)


class ViewerObjection(BaseModel):
    """
    One reason this viewer would not download, and the honest reply.

    `what_they_do_now` is the field that makes it usable: an objection without
    the current alternative has nothing to turn against, so the beat can only
    restate the feature.
    """
    objection: str = ""
    what_they_do_now: str = ""
    honest_answer: str = ""


class OutcomeStatement(BaseModel):
    """
    One feature translated into its resulting benefit, linked to its source.

    `from_feature` is the field that makes the layer usable downstream: an
    outcome without its source feature leaves every prompt guessing the
    mapping, which is how pitches decay into feature lists. `how_it_helps`
    feeds the mechanism moment (benefit-framed how-it-works); `outcome`
    feeds the payoff moment (the benefit stated directly).
    """
    outcome: str = ""
    who_feels_it: str = ""
    from_feature: str = ""
    how_it_helps: str = ""


class BrandProfileCreateRequest(BaseModel):
    """
    Create a brand profile from manually entered fields.

    The website-analysis path is optional — users without a scrapeable site
    (or whose site fails to fetch) need to be able to fill this in by hand.
    """
    website_url: Optional[str] = None
    brand_name: str
    brand_description: Optional[str] = ""
    niche: Optional[str] = ""
    target_audience: Optional[str] = ""
    ideal_customer_profile: Optional[str] = ""
    differentiation: Optional[str] = ""
    tone_voice: Optional[str] = ""
    # App Profile extensions — all optional so legacy brand creation is unaffected.
    appstore_url: Optional[str] = None
    play_url: Optional[str] = None
    support_urls: Optional[List[str]] = None
    notes: Optional[str] = ""
    app_category: Optional[str] = ""
    platforms: Optional[List[str]] = None
    core_features: Optional[List[str]] = None
    primary_use_cases: Optional[List[str]] = None
    problems_solved: Optional[List[str]] = None
    icp_segments: Optional[List[str]] = None
    desired_outcomes: Optional[List[str]] = None
    known_limitations: Optional[str] = ""
    # Enforced in the video prompt. known_limitations is advisory context for
    # the plan and strategy; this one is attached to the render that could
    # violate it, on every segment.
    must_not_show: Optional[List[str]] = None
    usage_moments: Optional[List[str]] = None
    proof_moment: Optional[str] = ""
    viewer_objections: Optional[List[ViewerObjection]] = None
    outcome_statements: Optional[List[OutcomeStatement]] = None


class BrandProfileUpdateRequest(ExpectedEditRevision):
    website_url: Optional[str] = None
    brand_name: Optional[str] = None
    brand_description: Optional[str] = None
    niche: Optional[str] = None
    target_audience: Optional[str] = None
    ideal_customer_profile: Optional[str] = None
    differentiation: Optional[str] = None
    tone_voice: Optional[str] = None
    raw_extracted_text: Optional[str] = None
    # App Profile extensions (same semantics as create).
    appstore_url: Optional[str] = None
    play_url: Optional[str] = None
    support_urls: Optional[List[str]] = None
    notes: Optional[str] = None
    app_category: Optional[str] = None
    platforms: Optional[List[str]] = None
    core_features: Optional[List[str]] = None
    primary_use_cases: Optional[List[str]] = None
    problems_solved: Optional[List[str]] = None
    icp_segments: Optional[List[str]] = None
    desired_outcomes: Optional[List[str]] = None
    known_limitations: Optional[str] = None
    must_not_show: Optional[List[str]] = None
    usage_moments: Optional[List[str]] = None
    proof_moment: Optional[str] = None
    viewer_objections: Optional[List[ViewerObjection]] = None
    outcome_statements: Optional[List[OutcomeStatement]] = None


# ---------------------------------------------------------------------------
# Hook Template Library
# ---------------------------------------------------------------------------
# Templates are code-owned (template_library.py), research-produced, or
# brand-tailored per profile + objective; there is no hand-edit path, so no
# create/update request models exist. The picker reads curated rows through
# list/recommendations, and research drafts are approved through the publish
# endpoint.


class ObjectiveTemplatesRequest(BaseModel):
    """Tailored template set for one profile, one selected objective and one angle."""
    objective: str = ""
    # The wizard's selected angle: the set is generated from its Problem, First
    # 3 Seconds Promise, Audience and Bounded By, so it is part of the key
    # (ADR 0089). Empty keeps the legacy profile+objective scope.
    angle_id: str = ""
    regenerate: bool = False


# ---------------------------------------------------------------------------
# Content angles
# ---------------------------------------------------------------------------
# `recommended_cta` used to be on both angle requests. It is gone: an angle is
# material for a hook and a middle, and a generated piece has no closing beat.
# The column stays in SQLite for rows written before this, and nothing reads or
# writes it.
class CreateContentAngleRequest(BaseModel):
    """Add one hand-written content angle to an App Profile."""
    kind: str = "problem_solution"
    label: Optional[str] = ""
    target_audience: Optional[str] = ""
    user_problem: Optional[str] = ""
    hook_promise: Optional[str] = ""
    app_feature: Optional[str] = ""
    desired_emotion: Optional[str] = ""
    viewer_outcome: Optional[str] = ""
    claims_to_respect: Optional[List[str]] = None


class GenerateContentAnglesRequest(BaseModel):
    """Optional aim for angle generation/regeneration.

    When the founder has already picked the video's objective, angles argue
    toward it instead of hedging across every outcome. Empty (approval-time
    generation, nothing chosen yet) reads exactly as before.

    `camera_setup` never aims or filters generation: it only shapes how
    the RESPONSE's angles are displayed — for a fixed camera, an outdoor
    angle's places restate indoors (ADR 0233), the same shaping the angle
    list applies.
    """
    objective: Optional[str] = ""
    camera_setup: Optional[str] = ""


class UpdateContentAngleRequest(BaseModel):
    kind: Optional[str] = None
    label: Optional[str] = None
    target_audience: Optional[str] = None
    user_problem: Optional[str] = None
    hook_promise: Optional[str] = None
    app_feature: Optional[str] = None
    desired_emotion: Optional[str] = None
    viewer_outcome: Optional[str] = None
    claims_to_respect: Optional[List[str]] = None


# ---------------------------------------------------------------------------
# Studio projects (the guided creation workflow)
# ---------------------------------------------------------------------------
STUDIO_TEXT_FIELDS = (
    "audience", "tone", "hook_line", "script", "location", "visual_direction",
    "demo_brief", "voice_direction", "sound_direction",
)
# `cta` and `feature_emphasis` used to be here. Neither is any more: a call to
# action is the founder's own, added in their editor after the demo they
# record, and a feature instruction in an editable field is a product demo being
# planned. `demo_brief` replaces the second — the founder still needs to know
# what to record, so the plan works it out, but it is deliberately never passed
# to the render.
#
# The columns themselves stay in the schema. SQLite cannot cheaply drop a
# column across every deployment, and leaving two unused TEXT columns costs
# nothing next to rewriting existing rows to match a shape they were never in.

# `overlays` was here too, while burned-in captions were composited onto Hook
# + Story clips. The column stays (see above); the field is no longer writable
# because there is no renderer left to read it.
STUDIO_EDITABLE_FIELDS = STUDIO_TEXT_FIELDS + (
    "content_angle_id", "template_id", "objective", "duration_seconds",
    "beat_timeline", "assets", "strategy", "hook_seconds", "camera_setup",
    # The presenter voice pick (ADR 0246): "talking" or "silent", saved
    # like camera_setup beside it. Deliberately NOT a studio text field:
    # the words never move when the voice does — the render reads the
    # pick at submit and the plan is untouched.
    "voice_mode",
    # Whose voice a talking render speaks in (Dec 21 2026): "model"
    # (the video model's own voice) or "mine" (the founder's cloned
    # voice, laid over the render at save). Saved like voice_mode
    # beside it, for the same reason: the pick steers the render at
    # submit and never moves the words.
    "voice_source",
    # The Hook + CTA hook picks (ADR 0247): the founder's focus (one
    # of the app profile's own outcome lines, stored verbatim) and
    # shape ("question", "statement" or "command" since the App's
    # choice removal, Nov 28 2026). Deliberately NOT
    # studio text fields, like voice_mode beside them: the picks
    # steer the next hook the founder generates — and its clearer-
    # hook rewrite — and never move the words already written. The
    # tone pick rides the existing `tone` column instead of a third
    # column: on the hook_cta surface that column is a closed pick
    # (catchy, warm or bold), validated in the update path; on wizard
    # rows it stays the plan's free-text tone. (The pick was
    # removed Nov 30 2026 and restored Dec 22 2026, Kasra's
    # orders both.)
    # The shape pick joined the tone's pattern on Dec 16 2026:
    # the app resolves the shape from the standing picks, so a
    # hook_shape write is accepted and stored and nothing reads
    # it — the field stands so old drafts and tastes load whole.
    "hook_focus",
    "hook_shape",
    # The Opening pick (Nov 27 2026) rides the same way as the shape
    # beside it: a closed pick ("action", "feeling" or "reaction"),
    # validated in the update path, steering the next hook only.
    "hook_opening",
    # The Moment pick (Kasra's own idea, Nov 30 2026): one of the
    # app profile's own recorded usage_moments, stored verbatim
    # like hook_focus beside it (migration step 16). Deliberately
    # NOT a studio text field: the pick steers the next hook and
    # its render's scene, and never moves the words already
    # written.
    "hook_moment",
    # The HookSnap Location pick (Kasra's orders, Nov 30 2026):
    # the founder's raw Location choice — the "App chooses" stop
    # or a manual place name — stored verbatim like hook_moment
    # beside it (migration step 17). Deliberately NOT a studio
    # text field: the RESOLVED place (derived from the Moment,
    # or qualified by it) is what the location column and the
    # render's scene carry, and the pick is what a Moment change
    # re-resolves from.
    "hook_location_pick",
    # `cover_text` is editable but deliberately NOT a studio text field:
    # it is post copy drafted with the plan (ADR 0145), not plan content,
    # so editing it writes the column without marking the plan changed
    # or the strategy stale — the spoken words never moved.
    "cover_text",
    # The demo backdrop picks (Dec 2 2026, Kasra's order): Create's
    # backdrop choice — "place" (the scene's place, as always) or
    # "demo" (the founder's own demo clip composited behind the
    # presenter) — plus which demo asset, the presenter's size and
    # position, and the demo's fit (migration step 18). Deliberately
    # NOT studio text fields, like voice_mode above them: the picks
    # steer the next render only and never move the words already
    # written; each is a closed set validated in the update path.
    # The size, position and fit picks were removed the same day
    # (Kasra's reversal: the founder cannot preview what a pick
    # would look like, so the composite carries one built-in
    # default) — like the tone column above, the three fields
    # stay accepted and stored here, and nothing reads them: the
    # submit and the composite resolve the defaults instead.
    "backdrop_mode",
    "backdrop_demo_asset_id",
    "backdrop_presenter_size",
    "backdrop_presenter_position",
    "backdrop_demo_fit",
    # The wardrobe wearer pick (Kasra's order, Dec 8 2026): who
    # wears the clothes — "woman" or "man", a closed set
    # validated in the update path (migration step 23).
    # Deliberately NOT a studio text field, like the picks above
    # it: it steers which wardrobe options the project is offered
    # (the standing lists and the refresh grounding) and nothing
    # else — never the words already written, never the voice,
    # never the place, and it names no gender in any video-facing
    # text. Changing it clears the project's wardrobe pick in the
    # same save, so an outfit chosen under the other setting can
    # never reach filming.
    "wardrobe_wearer",
    # The Energy pick (Kasra's own idea, Dec 9 2026): how alive
    # the presenter is on screen — "steady", "lively" or
    # "bold", a closed set validated in the update path
    # (migration step 24). Deliberately NOT a studio text field,
    # like the picks above it: it steers the character's whole
    # performance in the filming instructions and nothing else —
    # never the words already written, never the place, never
    # the wardrobe. No pick resolves to Lively, the middle stop
    # (the deliberate default exception in template_library).
    "energy",
    # The Opening Tools (Kasra's order, Dec 10 2026): four
    # add-only on/off tools in the hook area — belief-breaking
    # hook, cost-first opening, charged middle beats,
    # first-frame match (migration step 25). Deliberately NOT
    # studio text fields, like the picks above them: each
    # steers only the writing of the words and the beat it
    # names while it stands, and an unset tool steers nothing.
    # A project born since Dec 12 2026 starts with cost-first
    # and first-frame set "on" at creation (Kasra's order that
    # day); the columns themselves still store only what stands.
    "opening_tool_belief",
    "opening_tool_cost",
    "opening_tool_charges",
    "opening_tool_frame",
)


class CreateStudioProjectRequest(BaseModel):
    """
    Start a creation draft.

    Only brand_profile_id is required: the founder can pick an angle, objective,
    and template later, and the plan step will refuse to run without them.

    hook_seconds is the opening segment's length, NOT the total video length —
    that is duration_seconds. 0 means "decide from the template".
    """
    brand_profile_id: str
    # The row's kind (ADR 0227): a hook video unless it is a story. It is
    # the project's identity, set here at creation and carried by the
    # serializer — deliberately not an editable field, so a draft edit
    # can never turn a video into a story. Since the Stories removal
    # (ADR 0243) the story value is legacy only: no surface creates
    # story rows anymore, but existing rows keep the marker and History
    # reads it to show their saved story kits.
    kind: Literal["video", "story"] = "video"
    # The camera pick's standing stops (the "auto" App's choice
    # was removed Nov 28 2026, "walking" on Dec 2 2026): a fresh
    # project rests on the first real pick, handheld.
    camera_setup: Literal["handheld", "fixed"] = "handheld"
    content_angle_id: Optional[str] = ""
    template_id: Optional[str] = ""
    objective: Optional[str] = ""
    duration_seconds: Optional[int] = None
    hook_seconds: Optional[int] = 0
    # `extend_intent` used to be here — "hook only" versus "extend into a full
    # video". There is one render now, so the video is always a hook and a
    # middle and the question cannot be asked. Accepted so an old client is not
    # rejected with a validation error, and written nowhere.
    tone: Optional[str] = ""
    audience: Optional[str] = ""


class UpdateStudioProjectRequest(ExpectedEditRevision):
    """Edit any draft field. Every field optional; only set fields change."""
    # The camera pick is validated in the update path with a worded
    # refusal (Nov 28 2026), the seat the other picks' refusals live
    # in — so the field itself takes any string here.
    camera_setup: Optional[str] = None
    content_angle_id: Optional[str] = None
    template_id: Optional[str] = None
    objective: Optional[str] = None
    duration_seconds: Optional[int] = None
    hook_seconds: Optional[int] = None
    tone: Optional[str] = None
    audience: Optional[str] = None
    hook_line: Optional[str] = None
    script: Optional[str] = None
    beat_timeline: Optional[List[dict]] = None
    location: Optional[str] = None
    visual_direction: Optional[str] = None
    # `demo_brief` replaced `feature_emphasis` here as well as on the plan. The
    # plan writes it and STUDIO_TEXT_FIELDS counts it as content, so a founder
    # editing the review step could not have corrected the one field that tells
    # them what to record for their own demo.
    demo_brief: Optional[str] = None
    voice_direction: Optional[str] = None
    sound_direction: Optional[str] = None
    # The presenter voice pick (ADR 0246): "talking" or "silent",
    # validated in the update path like the hook length is.
    voice_mode: Optional[str] = None
    # Whose voice speaks a talking render (Dec 21 2026): "model" or
    # "mine", validated in the update path like the voice pick above.
    voice_source: Optional[str] = None
    # The demo backdrop picks (Dec 2 2026, Kasra's order): closed
    # sets validated in the update path like the voice pick above;
    # the demo asset id is a plain string (empty clears the pick).
    backdrop_mode: Optional[str] = None
    backdrop_demo_asset_id: Optional[str] = None
    backdrop_presenter_size: Optional[str] = None
    backdrop_presenter_position: Optional[str] = None
    backdrop_demo_fit: Optional[str] = None
    # The Hook + CTA hook picks (ADR 0247): the focus is one of the
    # app profile's own outcome lines (membership-validated in the
    # update path; empty clears the pick), the shape a closed set —
    # both validated there like the voice pick above.
    hook_focus: Optional[str] = None
    hook_shape: Optional[str] = None
    # The Opening pick (Nov 27 2026): the app's choice, an action, or
    # a feeling — validated in the update path like the shape above.
    hook_opening: Optional[str] = None
    # The Moment pick (Nov 30 2026): one of the app profile's own
    # usage_moments — membership-validated in the update path like
    # the focus above; empty clears the pick.
    hook_moment: Optional[str] = None
    # The HookSnap Location pick (Nov 30 2026): "App chooses" or
    # a manual place name, stored verbatim in the update path
    # like the moment above; empty clears the pick.
    hook_location_pick: Optional[str] = None
    # The wardrobe wearer pick (Dec 8 2026): "woman" or "man",
    # a closed set validated in the update path like the voice
    # pick above; empty clears the pick back to unset.
    wardrobe_wearer: Optional[str] = None
    # The Energy pick (Dec 9 2026): "steady", "lively" or
    # "bold", a closed set validated in the update path like
    # the voice pick above; empty clears the pick back to
    # unset, which resolves to Lively at every read.
    energy: Optional[str] = None
    # The Opening Tools (Dec 10 2026): each is \"on\" while it
    # stands and empty to clear it back off, validated in the
    # update path like the picks above.
    opening_tool_belief: Optional[str] = None
    opening_tool_cost: Optional[str] = None
    opening_tool_charges: Optional[str] = None
    opening_tool_frame: Optional[str] = None
    # The cover text (ADR 0145): post copy drafted with the plan. It is
    # editable like the plan's words, but it is not plan content — the
    # update path writes it without a version bump or a stale strategy.
    cover_text: Optional[str] = None
    assets: Optional[List[dict]] = None
    # The app-specific strategy is editable so a founder can correct the hook
    # line or tighten the locked persona without paying to regenerate. Edits
    # bump strategy_version, which invalidates any unapproved segment built
    # against the old one.
    strategy: Optional[dict] = None


class GeneratePlanRequest(ExpectedEditRevision):
    """
    Optional overrides for a plan regeneration.

    Empty means "reuse what the project already has", which is what a
    regenerate-after-review flow wants.
    """
    objective: Optional[str] = None
    duration_seconds: Optional[int] = None
    tone: Optional[str] = None
    audience: Optional[str] = None


class GeneratePlanAndStrategyRequest(ExpectedEditRevision):
    """
    Optional overrides for the one-pass plan + strategy generation.

    The union of the plan and strategy overrides: the pass runs the plan
    stage, then the strategy stage reads the plan that stage wrote, so one
    request carries both stages' inputs. Empty means "reuse what the
    project already has" for both stages.
    """
    objective: Optional[str] = None
    duration_seconds: Optional[int] = None
    tone: Optional[str] = None
    audience: Optional[str] = None
    hook_seconds: Optional[int] = None


class RefreshDirectionOptionsRequest(BaseModel):
    """Fresh dropdown options for one direction field."""
    field: str = ""
    avoid: Optional[List[str]] = None
    angle_id: Optional[str] = None
    # The camera setup the founder has picked on the Audience & template
    # step (ADR 0220): a fixed camera is indoors only (ADR 0219), so a
    # location refresh for it must not offer outdoor or unclassifiable
    # places.
    camera_setup: Optional[str] = None
    # The founder's current Location pick, sent on a wardrobe refresh
    # only (Nov 29 2026, Kasra's order): wardrobe reads the location,
    # so its fresh options are grounded in the picked place and
    # home-only clothing is never offered for an outdoor one.
    location: Optional[str] = None
    # The founder's current Moment pick, sent on a moment refresh
    # only (Nov 30 2026): the moment refresh writes its fresh set
    # onto the profile as the recorded usage moments (the Focus
    # refresh's shape), with this pick holding the standing set's
    # last seat when the fresh set does not carry it — so the pick
    # survives its own refresh instead of being displaced by it.
    current_pick: Optional[str] = None
    # The project's backdrop pick, sent on a wardrobe refresh only
    # (Dec 2 2026, Kasra's order): with the demo backdrop standing,
    # the render's backdrop is a saturated magenta screen, so
    # pink/magenta-family wardrobe options are filtered out of the
    # reply — the wardrobe would fight the screen the presenter is
    # cut out against.
    backdrop_mode: Optional[str] = None
    # The project's wardrobe wearer pick, sent on a wardrobe
    # refresh only (Dec 8 2026, Kasra's order): "woman" or "man"
    # — the fresh options are written for that wearer and the
    # relevance judge holds them to the wearer as well as the
    # app's audience. Unset (or any other field's refresh) sends
    # nothing and the grounding is exactly as it was.
    wearer: Optional[str] = None
    # The resolved Moment, sent on a wardrobe refresh only
    # (Dec 14 2026, Kasra's order): Quick Hook's picked Moment,
    # carried by the page the way the Result refresh carries it
    # (Dec 13 2026). Create carries no Moment pick — its angle's
    # own moment leads the plan — so Create sends nothing here
    # and the endpoint resolves the angle's moment from the
    # angle it already reads. With a moment standing, the fresh
    # outfits are written for that situation and the relevance
    # judge holds them to its setting and its customs; with
    # none resolved anywhere, the grounding is exactly as it was.
    moment: Optional[str] = None


class RefreshOutcomesRequest(BaseModel):
    """A fresh outcome layer for one app profile (the Result
    refresh). `avoid` carries the outcome lines shown in earlier
    refreshes, accumulated by the caller across the session
    (Kasra's order, Nov 30 2026 — the variety round): the refresh
    holds its fresh layer against that whole history, not just
    the layer it replaces. `moment` carries the founder's
    resolved Moment pick (Kasra's order, Dec 13 2026 — the
    Result-to-Moment matching round): the refresh writes and
    judges its fresh lines as outcomes of that exact situation.
    Absent or empty, the refresh behaves exactly as it did
    before the field existed."""
    avoid: Optional[List[str]] = None
    moment: Optional[str] = None


class GenerateStrategyRequest(ExpectedEditRevision):
    """
    Optional overrides for the app-specific video strategy.

    hook_seconds defaults to the project's own hook length and is clamped to
    2-4 seconds: the whole window a hook has to land in. That is the boundary
    between the hook and the middle within the single render, not a render
    length — nothing is rendered for exactly this many seconds.
    """
    objective: Optional[str] = None
    duration_seconds: Optional[int] = None
    tone: Optional[str] = None
    hook_seconds: Optional[int] = None


# GenerateHookRequest, ApproveSegmentRequest and AssembleChainRequest are gone.
# They described submitting a hook as its own job, approving it, and joining an
# approved chain — a segmented workflow in which a video was several renders.
# A video is one render of a hook and a middle now, so there is nothing to
# submit separately, approve between renders, or join.
# AssembleChainRequest follows below and is the same story.


class StudioGenerationRequest(ExpectedEditRevision):
    """
    Render the generated piece: one hook and one middle, in one job.

    duration_seconds is the whole piece. It must fit one pass on the chosen
    model; a longer request is refused rather than split or shortened, because
    the founder's own demo and call to action are what make a longer video now.

    model: optional provider key. When omitted the configured default is
        used. An unknown key is refused with a 400 rather than quietly rendered
        on the default, which would bill a model the founder did not choose. A
        known but unusable key (an editor, or one outside the allowlist) still
        falls back with a stated reason, because that is a configuration
        outcome the studio already reports, not a typo.
    duration_seconds: the length of the whole generated piece. A value beyond
        the provider's single-pass limit is REFUSED with a 400 naming the
        ceiling — it is not shortened, and not split into a second job. A
        shorter-than-one-pass video is not a thing this workflow can finish.
    generate_audio: request native audio where the provider supports it.
    idempotency_key: optional caller-supplied key identifying ONE intent to
        render. A repeat of the same key returns the generation already created
        for it instead of submitting a second job. The studio sends a key
        that survives a retried request but is fresh for "Generate another", so
        a double-tap or a network retry cannot run it twice while a deliberate
        re-roll still can. Omitted by any other caller, which is the same
        one-key-one-render behaviour as before.
    resolution: optional render resolution. Only models that list
        supported_resolutions accept one (heygen-video-1: 480p for testing,
        768p default); anything else is refused with a 400 naming the
        allowed values. Omitted means the model's catalog default.
    backdrop_offset_seconds / backdrop_end_seconds: the Generation
        section's backdrop stretch (Dec 17 2026) — which stretch of
        the picked demo plays behind the presenter, chosen before
        the render in the panel that submits it. The submit freezes
        the pair onto the generation row beside the other backdrop
        picks, and the persist composite reads them off the row
        exactly as it reads a locked-in adjust's. Omitted (or a
        place backdrop) means the demo plays from its start to its
        end, as renders always have.
    """
    model: Optional[str] = None
    duration_seconds: Optional[int] = None
    generate_audio: Optional[bool] = None
    idempotency_key: Optional[str] = None
    resolution: Optional[str] = None
    backdrop_offset_seconds: Optional[float] = None
    backdrop_end_seconds: Optional[float] = None


class CreateHookCtaProjectRequest(BaseModel):
    """Open a Hook + CTA draft (ADR 0244): a VIDEO project carrying the
    hook_cta surface marker, created against an approved App Profile.

    frame_seconds: the hook's length pick, 4 or 5 (ai_spoken's
        SHORT_HOOK_SECONDS). The wizard's create clamps durations to
        its own floor of 8, so this page keeps its own create; a pick
        outside the two lengths is refused with a 400 at the endpoint.
    """
    brand_profile_id: str
    camera_setup: str = "handheld"
    frame_seconds: Optional[int] = None


class GenerateHookLineRequest(ExpectedEditRevision):
    """Write (or rewrite) the draft's one hook line (ADR 0244).

    frame_seconds: an optional change to the length pick, validated
        against the same 4/5 set; the line is budgeted to the pick.

    use_birth_selection: the regeneration icon's one job (Dec 11
    2026) — write the fresh line under the selection the standing
    line was born under (the row's hook_birth_picks stamp),
    applied to the generation's working copy only; the row's
    standing picks are never rewritten by it. Absent or false,
    the generation reads the row's current picks, as always.
    """
    frame_seconds: Optional[int] = None
    use_birth_selection: Optional[bool] = None


class GenerateHookRequest(StudioGenerationRequest):
    """Render the hook at its picked length (ADR 0244).

    The submit goes through the exact-duration path: the pick is what
    is asked of the model, and when it sits below the model's floor
    the saved file is cut back to exactly the pick (ADR 0239's beat
    trim, re-homed). segment_index names the segment being rendered —
    always the hook segment, 0.
    """
    segment_index: int = 0


class UpdateAssetRequest(BaseModel):
    """Edit asset metadata. The file itself is immutable once uploaded."""
    kind: Optional[str] = None
    name: Optional[str] = None
    label: Optional[str] = None
    notes: Optional[str] = None
    rights_confirmed: Optional[bool] = None
    status: Optional[str] = None


class BulkDeleteAssetsRequest(BaseModel):
    """Delete several library assets in one call (the Assets page's
    select mode). Each id is deleted by single delete's own helper, so
    ownership, in-use reporting and file cleanup match it item for item;
    the answer reports per item rather than failing the batch."""
    asset_ids: List[str] = []


class AssetUploadCompleteRequest(BaseModel):
    """Finish a chunked library upload: join the staged parts into one asset.

    The browser slices files past 8 MB so no single request trips the host's
    32 MB ceiling (ADR 0389). `total` must match the count every part declared.
    """
    profile_id: str
    kind: str
    filename: str
    total: int
    content_type: str = ""
    label: str = ""
    notes: str = ""
    rights_confirmed: bool = False


class BulkDeleteGenerationsRequest(BaseModel):
    """Delete several History renders in one call (the History page's
    select mode). Each id is deleted by single delete's own helper, so
    ownership and file cleanup match it item for item; the answer
    reports per item rather than failing the batch."""
    generation_ids: List[str] = []


class AttachAssetRequest(ExpectedEditRevision):
    """Attach an existing library asset to a studio project, with timing."""
    asset_id: str
    start: Optional[float] = None
    end: Optional[float] = None
    position: Optional[str] = None
    scale: Optional[float] = None
    audio_role: Optional[str] = None
    audio_gain: Optional[float] = None


class TikTokLinkRequest(BaseModel):
    """Mark a render as posted by attaching its live TikTok URL.

    Empty string clears the link. A set link is the posted half of a real
    winner; the other half is a thumbs up on the render itself.
    """
    tiktok_url: str = ""


class TikTokViewsRequest(BaseModel):
    """Views pasted back from the posted TikTok, read by hand.

    Manual until any TikTok API: the founder reads the count off the live
    video and pastes it here. None clears it. Out-of-range values are
    refused at the endpoint, not coerced, so a typo never becomes data.
    """
    tiktok_views: Optional[StrictInt] = None


class PostKitCoverTextRequest(BaseModel):
    """The founder's own cover text for one finished render, typed over
    the frozen kit's line in History.

    Replaces only the kit's `cover_text`; every other field of the kit
    stands. An empty or over-long line is refused at the endpoint, not
    coerced, so a typo never becomes data.
    """
    cover_text: str = ""


class BackdropAdjustLayoutRequest(BaseModel):
    """The demo window's placement for the backdrop adjust: `scale`
    is its width as a fraction of the canvas width, `x`/`y` place it
    across the free space. Ranges are enforced at the endpoint via
    overlays.normalize_backdrop_layout, not coerced here."""
    scale: float
    x: float
    y: float


class BackdropAdjustPreviewRequest(BaseModel):
    """One backdrop adjust ask: where the demo starts, where it
    ends, and where it stands. A null layout is the built-in
    default — the demo filling the frame; a null end is the
    demo's full remaining length. The same body serves the
    preview and the lock-in (Dec 7 2026: the lock-in performs
    the composite from these settings)."""
    offset_seconds: float = 0
    end_seconds: Optional[float] = None
    layout: Optional[BackdropAdjustLayoutRequest] = None


class PerformanceSnapshotRequest(BaseModel):
    """One dated set of posted results, pasted back from TikTok by hand.

    Every field is optional — the founder records what TikTok shows them —
    but a snapshot with no numbers at all is refused at the endpoint.
    `views`, when supplied, also writes through to the generation's
    tiktok_views; when omitted, the snapshot inherits the stored count so
    each snapshot stays a complete record of that day. Ranges are refused
    at the endpoint, not coerced (ADR 0117).
    """
    views: Optional[StrictInt] = None
    retention_3s_pct: Optional[StrictInt] = None
    avg_watch_pct: Optional[StrictInt] = None
    saves: Optional[StrictInt] = None
    shares: Optional[StrictInt] = None


class VideoVerdictRequest(BaseModel):
    """The founder's one verdict on a whole finished video (ADR 0124).

    "up" means this one worked, "down" means it didn't, and null clears
    the verdict. The verdict judges the video as posted — spoken words,
    opening visual, captions and hashtags together — never one element,
    so anything outside the two values is refused, not coerced.
    """
    verdict: Optional[Literal["up", "down"]] = None


class FeedbackRequest(BaseModel):
    """
    Structured feedback captured at the moment something happened.

    Exactly one of `signal` (an automatic, factual trigger) or `reason` (an
    explicit judgment) is required, and both may be supplied together.

    A reason must be one of the codes permitted for the event. A signal must
    be a known trigger and must belong to the same event. Neither is ever
    inferred from the other, because a guessed reason would corrupt the
    "common regeneration reasons" aggregate.
    """
    event: str
    signal: Optional[str] = ""
    reason: Optional[str] = ""
    detail: Optional[str] = ""
    step: Optional[str] = ""
    brand_profile_id: Optional[str] = ""
    studio_project_id: Optional[str] = ""
    generation_id: Optional[str] = ""
    template_id: Optional[str] = ""


class DemoCtaUploadCompleteRequest(BaseModel):
    """Finish a chunked Demo + CTA save: join the staged parts."

    The browser slices files past 8 MB so no single request trips the
    host's 32 MB ceiling. `total` must match the count every part
    declared, or the join is refused rather than guessed.
    """
    generation_id: Optional[str] = None
    filename: str = "demo-cta.mp4"
    total: int


class RewriteHookRequest(BaseModel):
    """The hook to sharpen; empty means the project's saved hook line."""
    hook_line: Optional[str] = None


class RewriteLineRequest(BaseModel):
    """One spoken line to sharpen, and where it sits in the pair.

    `line` is the line itself, in the founder's current draft wording;
    `role` is "hook", "middle" or "script". For a middle line, `script`
    carries the full current script so the rewrite keeps its place in
    the story and is budgeted by the room the rest of the script leaves
    in the middle's seconds. For the script role, `line` carries the
    whole current script and the suggestion is the whole story remade,
    budgeted by the script's full set length; both context fields fall
    back to the project's saved words.
    """
    line: Optional[str] = None
    role: str = "middle"
    hook_line: Optional[str] = None
    script: Optional[str] = None


class CoverTextRequest(BaseModel):
    """A fresh cover text for the project's opening (ADR 0145).

    Every field is the founder's current draft wording and falls back to
    the project's saved words: `cover_text` is the cover as it stands
    (the suggestion must differ from it), and `hook_line` / `script` are
    the spoken pair the cover is a second angle on.
    """
    cover_text: Optional[str] = None
    hook_line: Optional[str] = None
    script: Optional[str] = None
