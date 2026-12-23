"""
Curated Hook Template Library — the creative structures that drive generation.

A template is an ABSTRACT creative structure: an opening mechanic, a middle
shape, and the assets a generation needs. It is deliberately NOT a recording of
a specific creator's clip. Nothing here requires, references, or reproduces a
source video, and no template needs a source video to be used.

WHAT A GENERATED VIDEO IS
-------------------------
Every video this product makes is TWO generated sections and nothing else:

    HOOK  (the first ~4s)  ->  MIDDLE (the rest)

The MIDDLE develops the hook and the situation it sets up. It stops at the
moment the viewer wants the app in their hand. The product demo and the call to
action are NOT generated — the founder records the demo and adds the CTA in
their own editor, so templates describe a video that deliberately ends before
the payoff.

That is why there is no CTA field and no "paid off by 15s" beat here any more.
A template that promised a closing action would be describing footage this
product does not make.

Deliberate wording rule: templates are "curated" and "based on recurring
high-performing hook mechanics". Nothing is called "proven" because no
internal performance data exists yet — `evidence_note` says so explicitly
until a template accumulates real results in this app's own history.

Kept separate from server.py: this is curated content, not request handling.
Seeding reads it; tests assert it.
"""

from typing import Optional

# ---------------------------------------------------------------------------
# Controlled vocabularies
# ---------------------------------------------------------------------------

# Hook categories. These are MECHANISMS (what stops the scroll), not genres.
#
# "demo" and "tutorial" stay in the vocabulary but describe the OPENING only —
# a hook can promise a demonstration without the generated footage containing
# one. "The five things this app does" is a fine opening for a video whose demo
# the founder attaches later; what the generated middle must not do is deliver
# that demonstration itself. See the plan and strategy prompts, which is where
# the boundary is enforced.
HOOK_CATEGORIES = [
    "pattern-interrupt",
    "pain-point-question",
    "contrarian",
    "curiosity-gap",
    "before-after",
    "reveal",
    "demo",
    "tutorial",
    "story",
    "pov",
    "listicle",
    "social-proof",
    "other",
]

# Campaign objectives a founder can pick for a video.
#
# These describe what the WHOLE video is for, including the demo and CTA the
# founder attaches. "demonstrate_feature" is therefore still a legitimate
# goal: the generated sections earn the viewer's attention for a demonstration
# that happens after the generated footage ends. The generated sections are
# never asked to perform the demonstration.
VIDEO_OBJECTIVES = [
    "explain_app",
    "demonstrate_feature",
    "create_curiosity",
    "address_user_problem",
    "compare_alternative",
    "introduce_new_app",
    "build_awareness",
    "educate_viewers",
    "achieve_desired_outcome",
    "overcome_viewer_doubt",
    "ease_daily_moment",
    "avoid_common_mistake",
    "feel_seen_and_understood",
]

# Six featured goals for each selected audience angle. The picker offers only
# these suggestions; existing saved goals and the full objective vocabulary
# remain valid for recommendations, persisted projects, and generation prompts.
# Order is the UI ranking; every recognized angle kind has exactly six goals.
ANGLE_GOAL_RECOMMENDATIONS = {
    "problem_solution": ("address_user_problem", "feel_seen_and_understood", "avoid_common_mistake", "create_curiosity", "ease_daily_moment", "educate_viewers"),
    "before_after": ("achieve_desired_outcome", "address_user_problem", "create_curiosity", "feel_seen_and_understood", "demonstrate_feature", "ease_daily_moment"),
    "competitor_alternative": ("compare_alternative", "overcome_viewer_doubt", "explain_app", "build_awareness", "demonstrate_feature", "achieve_desired_outcome"),
    "feature_demonstration": ("demonstrate_feature", "explain_app", "achieve_desired_outcome", "educate_viewers", "create_curiosity", "ease_daily_moment"),
    "common_mistake": ("avoid_common_mistake", "educate_viewers", "address_user_problem", "create_curiosity", "feel_seen_and_understood", "achieve_desired_outcome"),
    "fast_tutorial": ("educate_viewers", "demonstrate_feature", "explain_app", "achieve_desired_outcome", "create_curiosity", "avoid_common_mistake"),
    "unexpected_benefit": ("achieve_desired_outcome", "create_curiosity", "ease_daily_moment", "build_awareness", "explain_app", "feel_seen_and_understood"),
    "founder_story": ("build_awareness", "introduce_new_app", "feel_seen_and_understood", "overcome_viewer_doubt", "create_curiosity", "address_user_problem"),
    "daily_life_use_case": ("ease_daily_moment", "feel_seen_and_understood", "achieve_desired_outcome", "build_awareness", "demonstrate_feature", "address_user_problem"),
    "product_comparison": ("compare_alternative", "overcome_viewer_doubt", "explain_app", "build_awareness", "demonstrate_feature", "achieve_desired_outcome"),
    "objection_handling": ("overcome_viewer_doubt", "feel_seen_and_understood", "compare_alternative", "address_user_problem", "explain_app", "educate_viewers"),
    "privacy_pricing_differentiation": ("overcome_viewer_doubt", "compare_alternative", "explain_app", "build_awareness", "create_curiosity", "educate_viewers"),
}

# What each campaign objective leaves the viewer with, in the viewer's terms.
#
# This is what the recommender says when a template serves an objective: the
# outcome, not the taxonomy. Each sentence describes what the footage DOES —
# where it leaves the person watching — never what it will earn. No reach,
# no conversion, no performance claim of any kind, which is the same honesty
# rule the evidence note follows. Keyed to VIDEO_OBJECTIVES above; the
# scorer falls back to a neutral sentence for anything outside the vocabulary.
#
# These are capitalized because they are shown on their own line under the goal
# name on the picker, where a lowercase opener reads as a typo. Anything that
# SPLICES one of these into the middle of its own sentence must re-word around
# the capital rather than paste it after an em dash — see _score_template_for_angle,
# which reads "Built for 'x'. Leaves them wanting the answer." instead of
# "... — leaves them wanting the answer."
OBJECTIVE_OUTCOMES = {
    "explain_app": "Walks them into what the app is without a feature list",
    "demonstrate_feature": "Keeps them watching long enough to see it work",
    "create_curiosity": "Leaves them wanting the answer",
    "address_user_problem": "Gets them naming the problem out loud",
    "compare_alternative": "Puts the choice in front of them honestly",
    "introduce_new_app": "Gets them to recognise it and remember it",
    "build_awareness": "Puts the app in their head as familiar",
    "educate_viewers": "Leaves them with one thing they got wrong",
    "achieve_desired_outcome": "Shows the outcome as reachable",
    "overcome_viewer_doubt": "Takes the doubt seriously instead of dismissing it",
    "ease_daily_moment": "Makes the daily moment feel lighter",
    "avoid_common_mistake": "Catches them before the mistake",
    "feel_seen_and_understood": "Makes them feel described, not sold to",
}

# Why each suggested goal fits the angle it was suggested for, in plain words.
#
# OBJECTIVE_OUTCOMES above says what a goal DOES in general; this says why
# that goal suits THIS angle kind. The picker shows it as optional explanatory
# text under the outcome so founders can choose among the six suggestions. It
# changes nothing about selection, ranking, or saving: every angle kind maps
# exactly its six ANGLE_GOAL_RECOMMENDATIONS entries, and anything outside
# the vocabulary simply has no fit line.
#
# Same honesty rule as the outcomes: each line describes the structural fit
# between the angle's mechanic and the goal — never reach, conversion, or any
# performance claim.
ANGLE_GOAL_FIT_REASONS = {
    "problem_solution": {
        "address_user_problem": "Fits because this angle starts from the problem itself.",
        "feel_seen_and_understood": "Fits because naming the problem makes viewers feel described.",
        "avoid_common_mistake": "Fits because the problem often comes from a repeated habit.",
        "create_curiosity": "Fits because the problem opens a gap the answer can fill.",
        "ease_daily_moment": "Fits because the problem shows up in an ordinary moment.",
        "educate_viewers": "Fits because the problem lets one correction land.",
    },
    "before_after": {
        "achieve_desired_outcome": "Fits because this angle is built around the change.",
        "address_user_problem": "Fits because the before names the starting problem.",
        "create_curiosity": "Fits because the gap between before and after invites a look.",
        "feel_seen_and_understood": "Fits because the before mirrors what viewers live now.",
        "demonstrate_feature": "Fits because the change needs something to explain it.",
        "ease_daily_moment": "Fits because the after lightens the same daily moment.",
    },
    "competitor_alternative": {
        "compare_alternative": "Fits because this angle puts the choice side by side.",
        "overcome_viewer_doubt": "Fits because switching raises doubts worth answering.",
        "explain_app": "Fits because a new option needs a plain introduction.",
        "build_awareness": "Fits because the alternative only helps if remembered.",
        "demonstrate_feature": "Fits because the difference is easier watched than told.",
        "achieve_desired_outcome": "Fits because the comparison ends on what changes.",
    },
    "feature_demonstration": {
        "demonstrate_feature": "Fits because this angle centers on one thing working.",
        "explain_app": "Fits because the feature needs its context named.",
        "achieve_desired_outcome": "Fits because the demo points at what it makes possible.",
        "educate_viewers": "Fits because watching corrects how it is usually done.",
        "create_curiosity": "Fits because a glimpse leaves the rest wanted.",
        "ease_daily_moment": "Fits because the feature lives in a daily routine.",
    },
    "common_mistake": {
        "avoid_common_mistake": "Fits because this angle names the mistake directly.",
        "educate_viewers": "Fits because the mistake is a chance to correct one belief.",
        "address_user_problem": "Fits because the mistake explains the ongoing problem.",
        "create_curiosity": "Fits because naming a mistake makes viewers check themselves.",
        "feel_seen_and_understood": "Fits because admitting the mistake feels familiar.",
        "achieve_desired_outcome": "Fits because avoiding it points at what opens up.",
    },
    "fast_tutorial": {
        "educate_viewers": "Fits because this angle teaches one quick thing.",
        "demonstrate_feature": "Fits because the lesson is easier shown than described.",
        "explain_app": "Fits because a quick how-to still needs what it is for.",
        "achieve_desired_outcome": "Fits because the tutorial ends on what they can now do.",
        "create_curiosity": "Fits because a first step hints at the next ones.",
        "avoid_common_mistake": "Fits because quick lessons can head off the usual error.",
    },
    "unexpected_benefit": {
        "achieve_desired_outcome": "Fits because the surprise is a reachable outcome.",
        "create_curiosity": "Fits because an unexpected claim invites a second look.",
        "ease_daily_moment": "Fits because the benefit lands in an ordinary moment.",
        "build_awareness": "Fits because a surprise makes the app memorable.",
        "explain_app": "Fits because the surprise needs its context named.",
        "feel_seen_and_understood": "Fits because the benefit names something viewers wanted.",
    },
    "founder_story": {
        "build_awareness": "Fits because the origin story makes the app familiar.",
        "introduce_new_app": "Fits because a new app needs its name and reason stated.",
        "feel_seen_and_understood": "Fits because the story shares the viewers frustration.",
        "overcome_viewer_doubt": "Fits because a personal story answers quiet skepticism.",
        "create_curiosity": "Fits because an origin leaves viewers wanting what came next.",
        "address_user_problem": "Fits because the story starts from the problem that prompted it.",
    },
    "daily_life_use_case": {
        "ease_daily_moment": "Fits because this angle lives inside the routine.",
        "feel_seen_and_understood": "Fits because the routine mirrors the viewers day.",
        "achieve_desired_outcome": "Fits because the routine shows the outcome as ordinary.",
        "build_awareness": "Fits because a familiar setting makes the app familiar.",
        "demonstrate_feature": "Fits because the moment is easier shown in place.",
        "address_user_problem": "Fits because the routine is where the friction shows.",
    },
    "product_comparison": {
        "compare_alternative": "Fits because this angle lays the options out honestly.",
        "overcome_viewer_doubt": "Fits because choosing raises doubts worth answering.",
        "explain_app": "Fits because comparison needs each side plainly stated.",
        "build_awareness": "Fits because being compared keeps the app in mind.",
        "demonstrate_feature": "Fits because the difference reads clearest when shown.",
        "achieve_desired_outcome": "Fits because the comparison ends on what each delivers.",
    },
    "objection_handling": {
        "overcome_viewer_doubt": "Fits because this angle takes the doubt head-on.",
        "feel_seen_and_understood": "Fits because voicing the doubt makes viewers feel heard.",
        "compare_alternative": "Fits because doubts often compare against the old way.",
        "address_user_problem": "Fits because the doubt points back to the real problem.",
        "explain_app": "Fits because answering needs the app stated plainly.",
        "educate_viewers": "Fits because the doubt rests on one correctable belief.",
    },
    "privacy_pricing_differentiation": {
        "overcome_viewer_doubt": "Fits because cost and privacy worries need answering.",
        "compare_alternative": "Fits because trust and price invite direct comparison.",
        "explain_app": "Fits because what it costs and keeps private needs stating.",
        "build_awareness": "Fits because a clear stance makes the app memorable.",
        "create_curiosity": "Fits because a different stance invites a closer look.",
        "educate_viewers": "Fits because pricing and privacy rest on one misunderstanding.",
    },
}


def angle_goal_fit_reason(kind: Optional[str], goal: Optional[str]) -> str:
    """Return the angle-specific fit line for one kind + goal, or "" when none."""
    return ANGLE_GOAL_FIT_REASONS.get((kind or "").strip(), {}).get((goal or "").strip(), "")


# How many orderings of the six-suggestion set one angle can cycle through:
# the curated ranking plus three shuffled ones. A shuffle of six goals has
# 720 orders; three shuffled orders stay far enough apart to feel like a
# fresh take while keeping the whole cycle small and testable. The count is
# 4 (not 3) because variant 0 is the curated order the cycle starts from but
# never returns to — every press after the first must show an order different
# from the one on screen.
GOAL_SUGGESTION_VARIANTS = 4


def goal_suggestions_for_kind(kind: Optional[str], variant: int = 0) -> list:
    """
    The six suggested goals for one angle kind, in a deterministic variant
    order.

    Variant 0 is the curated ranking (ANGLE_GOAL_RECOMMENDATIONS as written).
    Each higher variant applies a rotation seeded by (kind, variant), so the
    same angle kind always produces the SAME order for a given variant —
    shuffling with a clock would make a page reload move a ranking the
    founder is reading mid-scroll. The six goals never change; only their
    order cycles, and the codebase's cache-stability rule (server-side
    preference state, hand-pick latches) is what "different versions" means
    here: Regenerate promises a different ORDER, not a different vocabulary.
    Unknown kinds normalize first, so the picker never renders an empty card
    grid for a retired kind name.
    """
    k = normalize_angle_kind(kind)
    goals = ANGLE_GOAL_RECOMMENDATIONS.get(k)
    if not goals:
        return []
    variant = int(variant) % GOAL_SUGGESTION_VARIANTS if variant is not None else 0
    if variant <= 0:
        return list(goals)
    # Rotation, not random.Random: a pure rotation is stable across Python
    # runs and trivially testable. The step depends only on the kind's name
    # and the variant, so the same angle kind always produces the SAME order
    # for a given variant, and no process-salted hash() can creep in.
    # Steps live in 1..5 and are pairwise distinct across variants 1..3 for
    # every kind (stride 2 is coprime to 5): no shuffled order ever equals
    # the curated one (a step-6 rotation would be the identity), and no two
    # presses in a row ever show the same order. The old stride (5 mod 6
    # with an `or 1` fallback) collided for every one-underscore kind, so
    # the second and third presses showed the identical order.
    step = ((k.count("_") + variant * 2 + 1) % 5) + 1
    return list(goals[step:]) + list(goals[:step])


# Words that mean the profile actually names something to compare against.
# Checked against differentiation, description, niche, desired outcomes and
# every viewer-objection field — a profile that never names an alternative
# has nothing for a comparison goal to stand on.
_ALTERNATIVE_SIGNALS = (
    "competitor", "alternative", "instead of", "switch", "compared",
    "comparison", "versus", " vs ", "rival", "other app",
)


def _profile_text_blob(profile: Optional[dict]) -> str:
    """Flatten the profile fields a goal decision can read, lowercased."""
    if not isinstance(profile, dict):
        return ""
    parts: list = []
    for key in ("brand_description", "app_category", "niche", "differentiation",
                 "known_limitations", "target_audience",
                 "ideal_customer_profile"):
        value = profile.get(key)
        if value:
            parts.append(str(value))
    for key in ("desired_outcomes", "problems_solved", "core_features"):
        value = profile.get(key)
        if isinstance(value, list):
            parts.extend(str(v) for v in value if str(v).strip())
        elif value:
            parts.append(str(value))
    objections = profile.get("viewer_objections")
    if isinstance(objections, list):
        for entry in objections:
            if isinstance(entry, dict):
                for sub in ("objection", "what_they_do_now", "honest_answer"):
                    if entry.get(sub):
                        parts.append(str(entry[sub]))
            elif entry:
                parts.append(str(entry))
    return "\n".join(parts).lower()


def _profile_names_alternative(profile: Optional[dict]) -> bool:
    """Whether the profile names a current alternative worth comparing."""
    blob = _profile_text_blob(profile)
    if not blob.strip():
        return False
    return any(signal in blob for signal in _ALTERNATIVE_SIGNALS)


def _profile_has_objections(profile: Optional[dict]) -> bool:
    """Whether the profile records any viewer objection to answer."""
    if not isinstance(profile, dict):
        return False
    objections = profile.get("viewer_objections")
    if isinstance(objections, list):
        return any(
            (str(e.get("objection") or str(e)).strip() if isinstance(e, dict)
             else str(e).strip())
            for e in objections
        )
    return False


def goal_suggestions_for_profile(kind: Optional[str], profile: Optional[dict] = None,
                                  variant: int = 0) -> list:
    """The six suggested goals for one angle kind, tailored to the profile.

    Same six goals as goal_suggestions_for_kind — only the starting order can
    move, and only by demotion: a goal the profile gives nothing to stand on
    sinks to the back, keeping the curated relative order otherwise. Today
    that means `compare_alternative` drops last when the profile names no
    alternative, and `overcome_viewer_doubt` drops last when the profile
    records no objection. Variant rotation then applies on top of the tailored
    order, so Shuffle still cycles through distinct, stable orders.
    """
    k = normalize_angle_kind(kind)
    goals = ANGLE_GOAL_RECOMMENDATIONS.get(k)
    if not goals:
        return []
    ordered = list(goals)
    demote: list = []
    if "compare_alternative" in ordered and not _profile_names_alternative(profile):
        demote.append("compare_alternative")
    if "overcome_viewer_doubt" in ordered and not _profile_has_objections(profile):
        demote.append("overcome_viewer_doubt")
    for goal in demote:
        ordered.remove(goal)
        ordered.append(goal)
    variant = int(variant) % GOAL_SUGGESTION_VARIANTS if variant is not None else 0
    if variant <= 0:
        return ordered
    step = ((k.count("_") + variant * 2 + 1) % 5) + 1
    return ordered[step:] + ordered[:step]


def next_goal_suggestion_variant(variant, count: int = GOAL_SUGGESTION_VARIANTS) -> int:
    """Cycle: -1/None/0 -> 1 -> 2 -> 3 -> 1 -> ... Variant 0 is the initial
    curated set, so after the first shuffle the cycle never returns to it:
    every press shows an order different from the one on screen. (The old
    `(current % count) + 1` landed on a fourth value that collapsed back to
    variant 0, so every fourth press snapped the list back to the exact
    order the founder started from.)"""
    try:
        current = int(variant) if variant is not None else 0
    except (TypeError, ValueError):
        current = 0
    slots = max(int(count) - 1, 1)
    return (current % slots) + 1


# Direction dropdowns, keyed by the app's category group.
#
# Each group offers four plain-language options per field (Location, lighting,
# wardrobe, voice direction, tone). The options are pre-vetted by
# construction: none describes the presenter's face or body (the character
# reference photograph is the only authority on appearance), and none makes
# a claim the claim-check would refuse. A dropdown is a UX constraint, not a
# trust boundary — saving still runs the normal claim check.
DIRECTION_OPTIONS = {
    "wellness": {
        "location": [
            "Garden bench",
            "Living room",
            "Home balcony",
            "Home desk",
        ],
        "lighting": [
            "Soft morning window light",
            "Warm low lamp glow",
            "Gentle diffused daylight",
            "Cool even shade, no harsh shadows",
        ],
        "wardrobe": [
            "Loose oatmeal linen shirt",
            "Soft sage crewneck sweater",
            "Plain charcoal t-shirt",
            "Comfortable cream knit top",
        ],
        "voice": [
            "Slow, soft-spoken delivery with pauses",
            "Warm low-volume narration",
            "Gentle steady pace, unhurried",
            "Quiet confiding tone, close to the mic",
        ],
        "tone": [
            "calm and gentle",
            "soothing and patient",
            "quiet and reassuring",
            "soft and unhurried",
        ],
    },
    "fitness": {
        "location": [
            "Home gym",
            "Park bench",
            "Kitchen counter",
            "City balcony",
        ],
        "lighting": [
            "Bright daylight, crisp and clear",
            "High-energy gym overhead light",
            "Fresh morning sun",
            "Clean even daylight, vivid colors",
        ],
        "wardrobe": [
            "Plain black athletic t-shirt",
            "Navy training top",
            "Grey workout tee with shorts",
            "Simple white gym shirt",
        ],
        "voice": [
            "Upbeat high-energy delivery",
            "Punchy motivating pace",
            "Bright confident narration",
            "Fast friendly coaching tone",
        ],
        "tone": [
            "energetic and motivating",
            "bold and upbeat",
            "confident and punchy",
            "lively and direct",
        ],
    },
    "finance": {
        "location": [
            "Home office",
            "Kitchen table",
            "Living room",
            "Cafe table",
        ],
        "lighting": [
            "Clear neutral office daylight",
            "Bright even window light",
            "Professional soft overhead light",
            "Crisp morning light, no glare",
        ],
        "wardrobe": [
            "Navy button-down shirt",
            "Smart grey blazer over a plain tee",
            "Crisp white shirt",
            "Dark green polo shirt",
        ],
        "voice": [
            "Steady trustworthy narration",
            "Calm assured delivery",
            "Clear measured pace",
            "Confident plain-spoken tone",
        ],
        "tone": [
            "trustworthy and clear",
            "calm and assured",
            "straightforward and honest",
            "steady and confident",
        ],
    },
    "food": {
        "location": [
            "Kitchen counter",
            "Dining table",
            "Market aisle",
            "Cafe table",
        ],
        "lighting": [
            "Warm kitchen daylight",
            "Bright appetizing window light",
            "Cozy warm overhead glow",
            "Fresh natural daylight, true colors",
        ],
        "wardrobe": [
            "Plain denim shirt with sleeves rolled",
            "Simple striped apron over a tee",
            "Casual rust-colored henley",
            "Clean white casual shirt",
        ],
        "voice": [
            "Warm appetizing narration",
            "Friendly unhurried delivery",
            "Cheerful inviting pace",
            "Relaxed conversational tone",
        ],
        "tone": [
            "warm and inviting",
            "cheerful and relaxed",
            "friendly and appetizing",
            "cozy and casual",
        ],
    },
    "learning": {
        "location": [
            "Study desk",
            "Library table",
            "Park table",
            "Home armchair",
        ],
        "lighting": [
            "Clear study-friendly daylight",
            "Bright even desk light",
            "Soft focused reading light",
            "Clean morning window light",
        ],
        "wardrobe": [
            "Plain casual button-down shirt",
            "Simple navy sweater",
            "Smart casual check shirt",
            "Neat grey polo",
        ],
        "voice": [
            "Clear teaching pace, one idea at a time",
            "Patient explanatory delivery",
            "Bright encouraging narration",
            "Steady instructive tone",
        ],
        "tone": [
            "patient and clear",
            "encouraging and bright",
            "steady and instructive",
            "friendly and precise",
        ],
    },
    "work": {
        "location": [
            "Home office",
            "Coworking desk",
            "Living room",
            "Cafe table",
        ],
        "lighting": [
            "Clean professional daylight",
            "Bright even office light",
            "Soft window light, no screen glare",
            "Crisp neutral overhead light",
        ],
        "wardrobe": [
            "Light blue business-casual shirt",
            "Charcoal casual blazer",
            "Smart black polo",
            "Crisp light-grey shirt",
        ],
        "voice": [
            "Crisp professional delivery",
            "Confident efficient pace",
            "Clear direct narration",
            "Assured businesslike tone",
        ],
        "tone": [
            "professional and direct",
            "confident and efficient",
            "clear and businesslike",
            "sharp and practical",
        ],
    },
    "default": {
        "location": [
            "Living room",
            "Rooftop corner",
            "Home office",
            "Home balcony",
        ],
        "lighting": [
            "Soft natural window light",
            "Bright even daylight",
            "Warm friendly indoor light",
            "Clean balanced daylight",
        ],
        "wardrobe": [
            "Plain navy t-shirt",
            "Simple white casual shirt",
            "Casual grey crewneck",
            "Neat black polo",
        ],
        "voice": [
            "Natural friendly delivery",
            "Clear conversational pace",
            "Warm upbeat narration",
            "Relaxed confident tone",
        ],
        "tone": [
            "friendly and natural",
            "clear and upbeat",
            "warm and relaxed",
            "confident and casual",
        ],
    },
}

# Keyword signals mapping profile text to a direction group. First match
# wins; wellness leads so a yoga-fitness hybrid reads calm, not energetic.
_DIRECTION_GROUP_SIGNALS = (
    ("wellness", ("meditat", "yoga", "sleep", "mindfulness", "calm", "journal",
                    "mental health", "breath", "relax", "therapy")),
    ("fitness", ("workout", "gym", "fitness", "runn", "sport", "muscle",
                   "training", "exercise", "crossfit")),
    ("finance", ("money", "budget", "invest", "financ", "bank", "saving",
                   "expense", "tax", "debt")),
    ("food", ("recipe", "cook", "meal", "food", "diet", "restaurant",
                "grocery", "kitchen", "bake")),
    ("learning", ("learn", "study", "course", "language", "school",
                    "student", "exam", "tutor")),
    ("work", ("productiv", "business", "work", "focus", "task", "project",
                "team", "freelance", "crm", "office")),
)


# The wardrobe wearer pick (Kasra's order, Dec 8 2026): the
# clothing options never looked at the character — the standing
# lists above follow the app's group and the fresh sets follow
# the app's audience, so a male presenter was offered the same
# outfits as anyone. The founder now picks who wears the
# clothes — a woman or a man — in the wardrobe section itself,
# and the pick steers the wardrobe offers only: the standing
# lists below are that wearer's set for each group, written in
# the same plain style as the lists above (garments only, none
# describing a face or a body, suited to the group's world).
# Unset is not a third set: a project that never touches the
# toggle is served the lists above, exactly as before.
WARDROBE_WEARERS = ("woman", "man")


def normalize_wardrobe_wearer(value) -> str:
    """The wearer pick as stored: "woman", "man", or "" when no
    pick stands — anything else a row or a request carries reads
    as unset, so a value no control offers steers nothing."""
    wearer = " ".join(str(value or "").split()).strip().lower()
    return wearer if wearer in WARDROBE_WEARERS else ""


# The Energy pick (Kasra's own idea, Dec 9 2026 — his design from
# separate short-form research, not from any single video): how
# alive the presenter is on screen, in her voice, face, hands
# and body. Three stops — Steady (natural and grounded, small
# true movements), Lively (more expression, bigger movement,
# delivery varying in pace), Bold (full force, big reactions,
# urgent delivery) — and the pick steers the character's whole
# performance in the filming instructions: the strategy's
# action and delivery writing and the render prompt's own
# performance section. It touches nothing else: not the words,
# not the place, not the wardrobe.
#
# THE DEFAULT IS THE MIDDLE STOP, deliberately (Kasra's order):
# an unset project — fresh or old — resolves to Lively, the
# researched level: alive and animated, pace varying, grounded
# and serious when the topic is serious, never flat, never
# constant full hype. That is a deliberate exception to the
# standing left-stop default rule every other pick follows;
# it is recorded here, at the seat that defines the default,
# so the exception is never mistaken for an oversight.
ENERGY_LEVELS = ("steady", "lively", "bold")
DEFAULT_ENERGY = "lively"


def normalize_energy(value) -> str:
    """The Energy pick as stored: one of ENERGY_LEVELS, or ""
    when no pick stands — anything else a row or a request
    carries reads as unset, so a value no control offers
    steers nothing."""
    level = " ".join(str(value or "").split()).strip().lower()
    return level if level in ENERGY_LEVELS else ""


def resolve_energy(value) -> str:
    """The Energy level a generation actually uses: the standing
    pick, or DEFAULT_ENERGY (Lively, the middle stop) when no
    pick stands — the deliberate default exception recorded
    above, so an old project's behaviour is Lively's."""
    return normalize_energy(value) or DEFAULT_ENERGY


DIRECTION_WARDROBE_BY_WEARER = {
    "woman": {
        "wellness": [
            "Soft rose knit sweater",
            "Loose cream linen blouse",
            "Pale sage wrap cardigan",
            "Flowy floral midi dress",
        ],
        "fitness": [
            "Pink athletic tank top",
            "Black training top with shorts",
            "Simple coral workout tee",
            "Violet gym tank and leggings",
        ],
        "finance": [
            "Navy blouse under a blazer",
            "Crisp white silk blouse",
            "Elegant charcoal dress",
            "Soft cream knit blouse",
        ],
        "food": [
            "Striped apron over a blouse",
            "Casual rust-colored dress",
            "Clean white casual blouse",
            "Plain denim shirt dress",
        ],
        "learning": [
            "Simple navy cardigan",
            "Smart casual check blouse",
            "Neat grey knit dress",
            "Plain button-up blouse",
        ],
        "work": [
            "Light blue business blouse",
            "Smart black knit blouse",
            "Crisp light-grey blouse",
            "Elegant navy wrap dress",
        ],
        "default": [
            "Plain navy blouse",
            "Simple white casual blouse",
            "Casual grey knit top",
            "Neat black tea dress",
        ],
    },
    "man": {
        "wellness": [
            "Sand linen button shirt",
            "Soft olive crewneck sweater",
            "Plain charcoal henley top",
            "Comfortable cream knit tee",
        ],
        "fitness": [
            "Sleeveless grey gym tank",
            "Navy training tee with shorts",
            "Simple white workout shirt",
            "Black athletic tank top",
        ],
        "finance": [
            "Pale blue dress shirt",
            "Charcoal blazer over a tee",
            "Neat burgundy polo shirt",
            "Plain grey suit jacket",
        ],
        "food": [
            "Checked flannel shirt",
            "Plain olive apron over a tee",
            "Casual navy henley shirt",
            "Clean white cook shirt",
        ],
        "learning": [
            "Casual burgundy sweater",
            "Plain striped button shirt",
            "Smart casual navy blazer",
            "Neat cream polo shirt",
        ],
        "work": [
            "Pale blue business shirt",
            "Dark grey casual blazer",
            "Smart navy polo shirt",
            "Crisp white oxford shirt",
        ],
        "default": [
            "Plain navy pocket tee",
            "Casual grey henley shirt",
            "Neat black polo shirt",
            "Simple white button shirt",
        ],
    },
}


def direction_group_for_profile(profile: Optional[dict]) -> str:
    """The direction-dropdown group for one App Profile, by keyword."""
    blob = _profile_text_blob(profile)
    for group, signals in _DIRECTION_GROUP_SIGNALS:
        if any(signal in blob for signal in signals):
            return group
    return "default"


def direction_options_for_profile(profile: Optional[dict] = None,
                                  paired: bool = True,
                                  wearer: str = "") -> dict:
    """The five direction dropdown option lists for one App Profile.

    With `paired` (the default) the wardrobe list is paired against
    the location list here (see pair_wardrobe_with_locations). A
    caller that goes on to filter the location list itself — the
    direction-options endpoint, whose angle fit and fixed-camera
    filter can change which locations are actually offered — passes
    paired=False and pairs against the final lists instead, so the
    pairing judges the locations the founder is truly offered.

    `wearer` is the project's wardrobe wearer pick (Kasra's order,
    Dec 8 2026): when a pick stands, the wardrobe list is that
    wearer's set for the group and every other list is exactly as
    before; when none stands the reply is byte-identical to what
    it has always been. The pairing still runs over whichever
    wardrobe list stands — wardrobe reads the location the same
    way under every setting.
    """
    group = direction_group_for_profile(profile)
    options = DIRECTION_OPTIONS.get(group) or DIRECTION_OPTIONS["default"]
    out = {"group": group, **{k: list(v) for k, v in options.items()}}
    wearer = normalize_wardrobe_wearer(wearer)
    if wearer:
        by_group = DIRECTION_WARDROBE_BY_WEARER[wearer]
        out["wardrobe"] = list(by_group.get(group) or by_group["default"])
    if paired:
        return pair_wardrobe_with_locations(out)
    return out

# Indoor/outdoor classification for direction locations (ADR 0219).
#
# Fixed camera is an indoor-only setup, so the app needs one shared
# answer to "is this location an interior?" The generation prompts
# state the rule in prose for the model; this classifier is the
# deterministic half a surface can check — the direction options
# above are its first subject, and the direction-options endpoint
# spends it to offer a fixed camera indoor locations only
# (ADR 0220). It reads signal words
# in the location text. Outdoor signals win on a clash, because the
# rule it serves is a ban: a place that reads both ways (a cafe
# terrace) is not an interior. Transit counts as outdoor — a vehicle
# is never a room. A location with no signal either way returns
# None: unclassified, never guessed at.
_OUTDOOR_LOCATION_SIGNALS = (
    "bench", "park", "garden", "balcony", "rooftop", "terrace",
    "street", "sidewalk", "trail", "beach", "patio", "forest",
    "hilltop", "outdoor", "outside", "airplane", "airport",
    "in a car", "car interior",
)

_INDOOR_LOCATION_SIGNALS = (
    "living room", "kitchen", "office", "bedroom", "bathroom",
    "library", "cafe", "café", "dining", "desk", "study",
    "armchair", "aisle", "coworking", "home", "gym", "hallway",
)


def location_setting(location: Optional[str]) -> Optional[str]:
    """Classify a direction location as "indoor", "outdoor" or None.

    None means the text carries no signal either way (or is empty);
    callers must treat it as unknown, never as permission.
    """
    text = str(location or "").strip().lower()
    if not text:
        return None
    if any(signal in text for signal in _OUTDOOR_LOCATION_SIGNALS):
        return "outdoor"
    if any(signal in text for signal in _INDOOR_LOCATION_SIGNALS):
        return "indoor"
    return None


def indoor_location_signals() -> tuple:
    """The indoor signal words `location_setting` recognises.

    The generation half of the fixed camera's indoor rule: a
    prompt that holds the model to indoor places names these
    words, so the offers it writes are places the classifier
    can see. The two halves of the rule share this one list and
    cannot drift apart (Dec 15 2026: Kasra's fixed-camera
    location refresh failed live twice because the prose rule
    alone let the model answer in indoor words the classifier
    does not carry — a couch, a bed, a window seat).
    """
    return _INDOOR_LOCATION_SIGNALS


# Home-only wardrobe classification (Nov 29 2026, Kasra's order).
#
# Wardrobe reads the location now: an outfit someone wears to bed or
# only around the house must never be offered for an outdoor place.
# Like location_setting this is a one-way ban — it names the home-only
# class and nothing else. Sleepwear and at-home-only signals only;
# anything without one returns None (not home-only — wearable
# anywhere the classifier can tell), never a guess the other way.
_HOME_WARDROBE_SIGNALS = (
    "pajama", "pyjama", "nightgown", "nightdress", "nightshirt",
    "nightwear", "sleepwear", "sleep shirt", "sleep pants",
    "bathrobe", "dressing gown", "slipper", "loungewear",
    "lounge set", "onesie", "housecoat", "house coat",
)


def wardrobe_setting(wardrobe: Optional[str]) -> Optional[str]:
    """Classify a wardrobe option as "home" (home-only) or None.

    "home" means sleepwear or at-home-only clothing — the class that
    must never stand beside an outdoor location. None means the text
    carries no home-only signal (or is empty); it is not a claim the
    outfit suits any particular place.
    """
    text = str(wardrobe or "").strip().lower()
    if not text:
        return None
    if any(signal in text for signal in _HOME_WARDROBE_SIGNALS):
        return "home"
    return None


# The demo backdrop is a flat, saturated magenta screen (Dec 2 2026,
# Kasra's order): a pink/magenta-family outfit would sit close to the
# screen's own colour and fight the cutout measured against it. Like
# wardrobe_setting this is a one-way classification — it names the
# magenta family and nothing else; anything without one of its
# signals returns None, never a guess the other way.
_MAGENTA_WARDROBE_SIGNALS = ("magenta", "fuchsia", "pink")


def wardrobe_colour_family(wardrobe: Optional[str]) -> Optional[str]:
    """Classify a wardrobe option as "magenta" (pink/magenta family) or None.

    "magenta" means the option's text names the pink/magenta family —
    the class that must not stand in front of the demo backdrop's
    magenta screen. None means the text carries no such signal (or is
    empty); it is not a claim about the outfit's exact colour.
    """
    text = str(wardrobe or "").strip().lower()
    if not text:
        return None
    if any(signal in text for signal in _MAGENTA_WARDROBE_SIGNALS):
        return "magenta"
    return None


def drop_magenta_wardrobe(options: dict) -> dict:
    """Drop pink/magenta-family wardrobe options from an options dict.

    The demo-backdrop pairing (Dec 2 2026, Kasra's order): while the
    demo backdrop stands, magenta-family outfits leave the wardrobe
    list, first offer and refresh alike. A drop that would empty the
    list leaves it whole instead — an empty dropdown is worse than
    an unpaired one (the pair_wardrobe_with_locations guard).
    """
    out = dict(options or {})
    wardrobe = out.get("wardrobe") or []
    if not wardrobe:
        return out
    kept = [o for o in wardrobe if wardrobe_colour_family(o) != "magenta"]
    if kept:
        out["wardrobe"] = kept
    return out


def pair_wardrobe_with_locations(options: dict) -> dict:
    """Drop home-only wardrobe options when every location is outdoors.

    The first offer pairs the two lists (Nov 29 2026, Kasra's order):
    if none of the offered locations is a place home clothing belongs
    — every one classifies outdoor — sleepwear leaves the wardrobe
    list. One indoor or unclassified location keeps the list whole:
    the founder may pick that place, and unclassified is unknown,
    never guessed at. A pairing that would empty the wardrobe list
    leaves it whole instead — the static lists are curated, and an
    empty dropdown is worse than an unpaired one.
    """
    out = dict(options or {})
    locations = out.get("location") or []
    wardrobe = out.get("wardrobe") or []
    if not locations or not wardrobe:
        return out
    if not all(location_setting(place) == "outdoor" for place in locations):
        return out
    kept = [o for o in wardrobe if wardrobe_setting(o) != "home"]
    if kept:
        out["wardrobe"] = kept
    return out

# Content angles, per the product spec. Angles are app-specific and get
# generated per App Profile; this list is the controlled set of kinds.
CONTENT_ANGLE_KINDS = [
    "problem_solution",
    "before_after",
    "competitor_alternative",
    "feature_demonstration",
    "common_mistake",
    "fast_tutorial",
    "unexpected_benefit",
    "founder_story",
    "daily_life_use_case",
    "product_comparison",
    "objection_handling",
    "privacy_pricing_differentiation",
]

# Where a template row came from. `curated` rows ship with the app; a
# `research_draft` is a legacy category retained for existing rows; `custom`
# was created by the wizard or an operator.
TEMPLATE_ORIGINS = ["curated", "research_draft", "custom"]

# The asset kinds the product accepts. Drives the studio's asset picker
# and the facets endpoint. There used to be nine (screenshots, recordings,
# logos, photos, audio...); the library then went face-only, because every
# video is generated from the founder's photograph plus App Profile facts.
# ADR 0274 revived exactly two of the retired kinds — screen_recording for
# video clips and screenshot for images — so everything a founder adds in
# Demo + CTA is also held in the library. The character reference remains
# the only kind that can be attached to a project.
ASSET_KINDS = [
    "character_reference",
    "screen_recording",
    "screenshot",
    # The character's voice sample (Dec 21 2026): filed only by the
    # voice seat in routers.voice_clone, where the agreement is read
    # first — the generic upload refuses this kind (see
    # routers.assets._asset_kind_or_reject), so a sample can never
    # enter the library without its consent step.
    "voice_sample",
    # The presenter's voice reference (Dec 22 2026): one audio
    # clip of the presenter's voice, filed only by the voice
    # reference seat in routers.voice_reference and carried to
    # the video model itself as a render's audio reference —
    # the generic upload refuses this kind too, so the clip
    # always arrives through the seat that sends it.
    "voice_reference",
]

# The honest evidence note for templates that have no measured performance yet.
_DEFAULT_EVIDENCE_NOTE = (
    "Curated from recurring high-performing hook mechanics. No internal "
    "performance data for this template yet."
)

# The length of ONE generated piece. A video is a single render covering a
# hook and a middle; it is no longer assembled from a chain of segments, so
# these are the only lengths that exist.
#
# The ceiling is 15s because that is the longest single pass the only
# studio-eligible model can produce. The founder no longer picks a length — a
# template declares one for its mechanic and the strategy may settle lower, but
# never higher. See `clamp_duration`.
SUPPORTED_DURATIONS = [8, 10, 12, 15]
DEFAULT_DURATION = 15

# The longest piece any supported model can produce in one pass. 15s is
# every studio model's real ceiling, and a piece is one render — so this is a hard
# product limit rather than the top of a menu. A project saved before the
# one-render change can still carry 20s or 30s, and those are not longer
# videos: they are unrenderable, so they are brought down to this on read.
MAX_SUPPORTED_DURATION = max(SUPPORTED_DURATIONS)

# The opening beat of a piece. DIRECTORIAL, not a render length: nothing is
# rendered for exactly this many seconds. The whole piece is one render, and
# this is how much of the opening the hook has to land in.
#
# 4s is the ceiling. A hook that needs longer to land is not a hook, and the
# first four seconds are the only window a viewer decides in.
MAX_HOOK_SECONDS = 4
MIN_HOOK_SECONDS = 2


# ---------------------------------------------------------------------------
# Curated template seeds
# ---------------------------------------------------------------------------
# Each entry is abstract. `content_slots` are the fill-in points the creative
# plan fills for a specific app; `required_assets` is always exactly
# ["character_reference"] — the face that anchors every video. Other asset
# kinds are held in the library (ADR 0274) but never attached or composited.
CURATED_TEMPLATES = [
    {
        "name": "Pattern Interrupt",
        "category": "pattern-interrupt",
        # Viewer-facing, not structural: what the person watching ends up
        # with. Every curated template carries one so the picker can lead
        # with the result instead of the mechanic. No performance claims --
        # the evidence-note rule applies here too.
        "outcome": "Stops mid-scroll on something they can't explain, then stays to work out what it meant.",
        "app_categories": [],
        "audiences": ["cold_audience", "scrollers"],
        "objective": "create_curiosity",
        "opening_structure": (
            "Open mid-motion on something visually unexpected in the first frame, then "
            "resolve it into the product question by ~2s."
        ),
        "hook_seconds": 2,
        "middle_structure": (
            "The unexpected beat resolves into the situation it came from, and the "
            "presenter is visibly in it — the problem they have right now, at the moment "
            "they would first reach for the app. End on them picking the phone up. The "
            "app is never shown working."
        ),
        "visual_style": "fast_cuts_high_contrast",
        "camera_pacing": "quick handheld, hard cut on the beat, no slow build",
        "required_assets": ["character_reference"],
        "default_duration": 15,
        "content_slots": {
            "pattern_beat": "the unexpected visual beat",
            "situation": "the situation the beat came from",
            "moment": "the point where they reach for the app",
        },
    },
    {
        "name": "Pain-Point Question",
        "category": "pain-point-question",
        "outcome": "Hears their own frustration said out loud by someone else, and stops pretending it's manageable.",
        "app_categories": [],
        "audiences": ["cold_audience", "targeted_audience"],
        "objective": "address_user_problem",
        "opening_structure": (
            "Ask the viewer's problem out loud as a question in the first 2 seconds. "
            "It must be specific enough that the viewer recognises themselves."
        ),
        "hook_seconds": 3,
        "middle_structure": (
            "Answer the question with the reality rather than the app: what the problem "
            "actually feels like, and what it costs to keep ignoring it. The presenter "
            "shows the friction, then the small decision to do something about it. Stop "
            "before the payoff."
        ),
        "visual_style": "talking_head_with_broll",
        "camera_pacing": "steady, eye-level, hold on the presenter's face for the cost",
        "required_assets": ["character_reference"],
        "default_duration": 15,
        "content_slots": {
            "question": "the pain-point question",
            "cost": "what it actually costs to ignore",
            "moment": "the decision to do something about it",
        },
    },
    {
        "name": "Stop Doing This",
        "category": "contrarian",
        "outcome": "Gets told, flatly, that what they're doing is costing them — and can't argue with it.",
        "app_categories": [],
        "audiences": ["cold_audience", "scrollers"],
        "objective": "create_curiosity",
        "opening_structure": (
            "Tell the viewer to stop doing the thing they are currently doing, in under "
            "3 seconds, flatly enough to be worth arguing with."
        ),
        "hook_seconds": 2,
        "middle_structure": (
            "Justify the instruction by naming what the habit actually costs, and let the "
            "presenter be caught inside it rather than describing it. Build to the moment "
            "they would notice a better way. No correction is delivered on camera."
        ),
        "visual_style": "direct_to_camera_hard_cut",
        "camera_pacing": "still frame, one hard cut, no build",
        "required_assets": ["character_reference"],
        "default_duration": 15,
        "content_slots": {
            "instruction": "the thing to stop doing",
            "cost": "what the habit actually costs",
            "moment": "where they would notice a better way",
        },
    },
    {
        "name": "I Wish I Knew This Earlier",
        "category": "curiosity-gap",
        "outcome": "Recognises a version of their own past they'd rather not relive.",
        "app_categories": [],
        "audiences": ["targeted_audience", "existing_users"],
        "objective": "create_curiosity",
        "opening_structure": (
            "Regret-shaped opener that withholds the answer: 'I wish I'd known this "
            "earlier' with the reason held back."
        ),
        "hook_seconds": 3,
        "middle_structure": (
            "Stay inside the regret rather than resolving it. Show the version of the "
            "presenter's day that came before, and the specific thing that was harder "
            "then. The gap stays open: the answer is what the attached demo is for."
        ),
        "visual_style": "talking_head_intimate",
        "camera_pacing": "hold the beat, slow push, no cut on a reveal that isn't coming",
        "required_assets": ["character_reference"],
        "default_duration": 15,
        "content_slots": {
            "regret": "the regret framing",
            "before": "the harder version of their day",
            "moment": "the exact thing that used to be difficult",
        },
    },
    {
        "name": "Three Mistakes",
        "category": "listicle",
        "outcome": "Catches themselves making the first mistake, before the second one is even named.",
        "app_categories": [],
        "audiences": ["cold_audience", "targeted_audience"],
        "objective": "educate_viewers",
        "opening_structure": (
            "Promise a specific count in the first 3 seconds: three mistakes, named, and "
            "specific enough to be uncomfortable."
        ),
        "hook_seconds": 3,
        "middle_structure": (
            "Land the first mistake as a recognition — the presenter makes it, or admits "
            "to it. The count is never completed: the generated piece stops after the "
            "mistake lands, and the remaining beats belong to whatever the founder "
            "attaches."
        ),
        "visual_style": "talking_head_counted_on_screen_space",
        "camera_pacing": "one beat per cut, hold each mistake a beat longer than feels right",
        "required_assets": ["character_reference"],
        "default_duration": 15,
        "content_slots": {
            "count": "how many, stated in the hook",
            "first_mistake": "the mistake that lands in the middle",
            "moment": "where the presenter admits it",
        },
    },
    {
        "name": "POV Scenario",
        "category": "pov",
        "outcome": "Is inside their own worst-case day and sees the exact moment it turns around.",
        "app_categories": [],
        "audiences": ["cold_audience", "scrollers"],
        "objective": "address_user_problem",
        "opening_structure": (
            "Drop the viewer into second person mid-scenario, in under 3 seconds, with no "
            "setup and no introduction."
        ),
        "hook_seconds": 3,
        "middle_structure": (
            "Play the scenario out from inside it rather than describing it afterwards. "
            "The presenter is the viewer, hitting the specific friction the app exists to "
            "remove. The piece ends mid-scenario, at the moment the alternative is obvious "
            "but not yet taken."
        ),
        "visual_style": "first_person_vlog",
        "camera_pacing": "handheld, continuous, no establishing shot",
        "required_assets": ["character_reference"],
        "default_duration": 15,
        "content_slots": {
            "scenario": "the second-person situation",
            "friction": "the specific thing that goes wrong in it",
            "moment": "where the alternative becomes obvious",
        },
    },
    {
        "name": "Curiosity Gap",
        "category": "curiosity-gap",
        "outcome": "Left holding an unanswered claim, still thinking about it after the scroll.",
        "app_categories": [],
        "audiences": ["cold_audience", "scrollers"],
        "objective": "create_curiosity",
        "opening_structure": (
            "Open on a claim the video will not support, stated flatly enough that the "
            "viewer needs to see what happens next. The gap must be answerable by what "
            "comes AFTER this generated piece."
        ),
        "hook_seconds": 3,
        "middle_structure": (
            "Add pressure to the claim instead of resolving it — show the presenter living "
            "the thing that makes the claim doubtful. The gap stays deliberately open at "
            "the cut. The generated footage is not permitted to pay it off."
        ),
        "visual_style": "tight_talking_head",
        "camera_pacing": "no cuts, one long take, framing gets tighter",
        "required_assets": ["character_reference"],
        "default_duration": 15,
        "content_slots": {
            "claim": "the unsupported claim",
            "pressure": "what makes it doubtful",
            "moment": "the point the viewer needs answered",
        },
    },
    {
        "name": "Contrarian Statement",
        "category": "contrarian",
        "outcome": "Takes a side against what they assumed, and owes the video a watch to defend it.",
        "app_categories": [],
        "audiences": ["cold_audience", "scrollers"],
        "objective": "create_curiosity",
        "opening_structure": (
            "State a position the viewer's default assumption contradicts, in under 3 "
            "seconds, without hedging it."
        ),
        "hook_seconds": 3,
        "middle_structure": (
            "Justify the position with the presenter's own experience rather than the "
            "app's feature list, and name the honest counterargument out loud. The piece "
            "stops while the counterargument is still standing, so the demo that follows "
            "has something left to answer."
        ),
        "visual_style": "direct_to_camera",
        "camera_pacing": "locked frame, one cut, no music swell",
        "required_assets": ["character_reference"],
        "default_duration": 15,
        "content_slots": {
            "position": "the contradicted position",
            "justification": "the presenter's own experience of it",
            "counterargument": "the honest objection left standing",
        },
    },
    {
        "name": "Short Transformation Story",
        "category": "before-after",
        "outcome": "Sees the version of themselves they've outgrown, and what made the difference.",
        "app_categories": [],
        "audiences": ["targeted_audience", "existing_users"],
        "objective": "address_user_problem",
        "opening_structure": (
            "Open on the present-day presenter and name what changed, in under 3 seconds, "
            "with the before deliberately withheld."
        ),
        "hook_seconds": 3,
        "middle_structure": (
            "Go back to the friction: the specific before, filmed as the presenter "
            "remembers it rather than reconstructed. The after is stated as something "
            "they will go and do, and the piece ends on the reach for the phone. The "
            "transformation itself is never shown on camera."
        ),
        "visual_style": "present_day_then_memory",
        "camera_pacing": "clean present-tense, then one soft cut back",
        "required_assets": ["character_reference"],
        "default_duration": 15,
        "content_slots": {
            "changed": "what changed, stated in the hook",
            "before": "the specific before",
            "moment": "the reach for the phone",
        },
    },
    {
        "name": "Day in the Life",
        "category": "story",
        "outcome": "Recognises their own ordinary day as worth watching, and the one moment it could go better.",
        "app_categories": [],
        "audiences": ["targeted_audience", "existing_users"],
        "objective": "build_awareness",
        "opening_structure": (
            "Drop into an ordinary moment with no setup, in under 3 seconds. Mundane "
            "specificity is the hook."
        ),
        "hook_seconds": 3,
        "middle_structure": (
            "Stay in the routine and let it accumulate — two ordinary moments, filmed as "
            "they actually happen, with the friction building quietly across them. Stop "
            "at the moment the routine would be interrupted by something better."
        ),
        "visual_style": "daylight_documentary",
        "camera_pacing": "natural, unpolished, chronological",
        "required_assets": ["character_reference"],
        "default_duration": 15,
        "content_slots": {
            "moment": "the ordinary opening moment",
            "routine": "the second moment that shows it repeating",
            "moment_two": "where the routine breaks",
        },
    },
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

TEMPLATE_NAME_MAX = 80
TEMPLATE_NOTES_MAX = 500


def normalize_category(category: Optional[str]) -> str:
    """Map free-form category input onto the controlled vocabulary."""
    c = (category or "").strip().lower().replace("_", "-").replace(" ", "-")
    return c if c in HOOK_CATEGORIES else "other"


def normalize_objective(objective: Optional[str]) -> str:
    o = (objective or "").strip().lower().replace("-", "_").replace(" ", "_")
    return o if o in VIDEO_OBJECTIVES else ""


def normalize_angle_kind(kind: Optional[str]) -> str:
    k = (kind or "").strip().lower().replace("-", "_").replace(" ", "_")
    return k if k in CONTENT_ANGLE_KINDS else "problem_solution"


def normalize_asset_kind(kind: Optional[str]) -> str:
    """
    Map free-form kind input onto the controlled vocabulary.

    Anything outside ASSET_KINDS normalizes to "". Callers treat "" as
    absent — the upload endpoint refuses it, the list filter matches
    nothing — so a retired or mistyped kind can never silently become a
    screenshot overlay the way the old "screenshot" fallback allowed.
    """
    k = (kind or "").strip().lower().replace("-", "_").replace(" ", "_")
    return k if k in ASSET_KINDS else ""


def clamp_duration(seconds, model_max: int = 0) -> int:
    """
    Clamp a requested piece length to what the model can actually produce in one pass.

    Never returns a value above `model_max`: asking for more than the provider
    can render in a single pass silently produces a broken file rather than a
    clear error, so the clamp happens here and the caller reports the
    adjustment.

    `model_max` defaults to 0, meaning "ask the model". Callers that have not
    loaded provider capability would otherwise fall back to a 30s ceiling this
    product can no longer reach — a video is now one render, not a chain, so
    exceeding a single pass is not a longer video but a failed one.
    """
    if not model_max:
        # Imported here rather than at module scope: video_providers imports
        # nothing from this module, and a top-level import would make the
        # curated-content module depend on provider config just to seed tests.
        import video_providers

        model_max = int(video_providers.capability().get("max_duration") or 15)
    try:
        want = int(seconds)
    except (TypeError, ValueError):
        want = DEFAULT_DURATION
    ceiling = min(max(int(model_max), 1), max(SUPPORTED_DURATIONS))
    eligible = [d for d in SUPPORTED_DURATIONS if d <= ceiling]
    if not eligible:
        return min(ceiling, SUPPORTED_DURATIONS[-1])
    if want in eligible:
        return want
    lower = [d for d in eligible if d < want]
    if lower:
        return max(lower)
    return eligible[0]


def curated_template_rows() -> list:
    """
    Curated templates as insert-ready dicts.

    Every curated row gets `evidence_note` set to the honest default so no
    template can be described as proven without measured data.
    """
    rows = []
    for t in CURATED_TEMPLATES:
        row = dict(t)
        row.setdefault("evidence_note", _DEFAULT_EVIDENCE_NOTE)
        row.setdefault("is_favorite", 0)
        row.setdefault("archived", 0)
        row.setdefault("version", 1)
        row.setdefault("origin", "curated")
        row.setdefault("review_status", "approved")
        row.setdefault("audiences", [])
        row.setdefault("app_categories", [])
        row.setdefault("required_assets", [])
        rows.append(row)
    return rows


def find_curated_by_name(name: str) -> Optional[dict]:
    for t in CURATED_TEMPLATES:
        if t["name"].lower() == (name or "").strip().lower():
            return t
    return None
