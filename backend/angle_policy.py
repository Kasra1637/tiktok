"""Content-angle normalization, source grounding and lexical diversity policy.

No model calls, persistence, or HTTP state: angles, plan briefs and strategy
briefs share these rules. Correction requests remain owned by ai_service.
"""
import re

import character_policy
import final_beat
from template_library import normalize_angle_kind


def _fact_key(value) -> str:
    return " ".join(re.findall(r"\w+", str(value or "").casefold()))


def _token_set(value) -> frozenset:
    return frozenset(_fact_key(value).split())


# Time groundings for the stacked-title check: the day references,
# day-parts and mealtimes, and weekday names that angle titles use.
_TIME_GROUNDING_WORDS = frozenset((
    "today", "tonight", "tomorrow", "yesterday",
    "morning", "mornings", "afternoon", "evening", "evenings",
    "night", "nights", "noon", "midday", "midnight",
    "dawn", "daybreak", "sunrise", "sunset", "dusk",
    "breakfast", "lunch", "dinner", "bedtime", "weekend",
    "monday", "tuesday", "wednesday", "thursday", "friday",
    "saturday", "sunday",
))


def _near_feature_match(angle_tokens: frozenset, feature_tokens: frozenset) -> bool:
    """Tier-2 near match on word tokens: containment either way, or Jaccard >= 0.8."""
    if not angle_tokens or not feature_tokens:
        return False
    if angle_tokens <= feature_tokens or feature_tokens <= angle_tokens:
        return True
    return len(angle_tokens & feature_tokens) / len(angle_tokens | feature_tokens) >= 0.8


def _select_feature(features: list, feature_text) -> str:
    """Resolve a feature text to one recorded profile feature, or "".

    Tier 1 is the historical rule — exact normalized-wording equality,
    first match — and it always wins, so a tier-2 candidate can never
    beat another feature's exact match. Tier 2 accepts a near match
    (see _near_feature_match) only when exactly one profile feature
    qualifies; two qualifying features are ambiguity, not a link, and
    identical recorded features count once. No qualifying feature
    resolves to "".
    """
    selected = next((str(f).strip() for f in features
                     if _fact_key(f) == _fact_key(feature_text)), "")
    if selected:
        return selected
    tokens = _token_set(feature_text)
    qualifying, seen = [], set()
    for f in features:
        key = _fact_key(f)
        if key in seen:
            continue
        seen.add(key)
        if _near_feature_match(tokens, _token_set(f)):
            qualifying.append(str(f).strip())
    return qualifying[0] if len(qualifying) == 1 else ""


def angle_grounding(profile: dict, angle: dict) -> dict:
    """Resolve a recorded feature/outcome pair, never an invented promise.

    Two tiers, both conservative, because the certified feature replaces
    the angle's own app_feature text in normalize_content_angles and the
    pair feeds the plan and strategy briefs as verified material — a
    wrong link would propagate as fact:

    - Tier 1: exact normalized-wording equality with a profile
      core_feature (the historical rule; it always wins).
    - Tier 2: a near match on word tokens — one token set fully
      contained in the other, or token Jaccard >= 0.8 — accepted ONLY
      when exactly one profile feature qualifies. Two qualifying
      features means no link, and a tier-2 candidate never beats
      another feature's exact match.

    Each outcome statement's from_feature is resolved through the same
    two tiers, so an outcome links only to the feature it names, exact
    or uniquely near. Old/manual angles can still paraphrase beyond
    both tiers: their prose remains in the brief but is not certified
    as a source link. Missing profile facts invent no constraint.
    """
    features = profile.get("core_features") or []
    if isinstance(features, str):
        features = [features]
    selected = _select_feature(features, angle.get("app_feature"))
    if not selected:
        return {}
    linked = [str(item.get("outcome") or "").strip()
              for item in profile.get("outcome_statements") or []
              if isinstance(item, dict)
              and _select_feature(features, item.get("from_feature")) == selected
              and str(item.get("outcome") or "").strip()]
    outcomes = linked or profile.get("desired_outcomes") or []
    if isinstance(outcomes, str):
        outcomes = [outcomes]
    outcomes = [str(value).strip() for value in outcomes if str(value).strip()]
    chosen = next((o for o in outcomes if _fact_key(o) == _fact_key(angle.get("viewer_outcome"))), "")
    result = {"feature": selected}
    if outcomes:
        result["outcome"] = chosen or outcomes[0]
    return result


def angle_content_fit(profile: dict, angle: dict) -> dict:
    """Fit /10 for one angle, scored on its content against the profile.

    The angle picker's Fit pill used to be computed in the frontend
    from the angle's suggestion rank alone — a pure rank transform
    floored at 3 — so six untested angles scored {4,3,3,3,3,3}
    whatever they said, and the number could not help the founder
    choose (ADR 0193). This score reads what the angle is actually
    built from, using the same grounding the plan and strategy
    briefs already trust:

    - the angle's feature links to a recorded profile feature:
      +4 for the exact wording (tier 1), +3 for the unique near
      match (tier 2), nothing when the feature text grounds to no
      profile feature — the prose remains, uncertified;
    - the angle's stated outcome is the certified outcome for that
      feature: +2; a certified outcome exists but the angle states
      a different one: +1;
    - the problem is stated in full (a real moment, not a stub):
      +2, stated thinly: +1; the promise likewise: +2 / +1.

    Rank plays no part: two angles with identical content score
    identically, and a lower-ranked angle that grounds better
    outscores the suggested-first one that does not. The basis
    names the strongest fact so the founder can see WHY, in the
    same plain style as the template reasons. The basis also
    names the angle's own stated outcome whenever it has one:
    the live walk (Dec 6 2026) showed the old clause — "its
    outcome is the one that feature is recorded to deliver" —
    stating no outcome at all, identical on every card; an
    angle with no recorded outcome carries no outcome clause
    rather than the stand-in.
    """
    profile = profile or {}
    angle = angle or {}
    features = profile.get("core_features") or []
    if isinstance(features, str):
        features = [features]
    features = [str(f).strip() for f in features if str(f).strip()]
    feature_text = str(angle.get("app_feature") or "").strip()
    selected = _select_feature(features, feature_text) if feature_text else ""

    score = 0
    basis_parts = []
    if selected:
        exact = any(_fact_key(f) == _fact_key(feature_text) for f in features)
        score += 4 if exact else 3
        basis_parts.append(
            f"Built on your feature '{selected}'" if exact
            else f"Closely matches your feature '{selected}'"
        )
    elif feature_text:
        basis_parts.append("Its feature is not tied to a feature on your profile")

    grounding = angle_grounding(profile, angle)
    certified_outcome = str(grounding.get("outcome") or "").strip()
    stated_outcome = str(angle.get("viewer_outcome") or "").strip()
    if certified_outcome and stated_outcome and _fact_key(certified_outcome) == _fact_key(stated_outcome):
        score += 2
        basis_parts.append(
            f"its outcome '{stated_outcome}' is the one that feature is recorded to deliver")
    elif certified_outcome:
        score += 1
        if stated_outcome:
            basis_parts.append(f"its outcome is '{stated_outcome}'")
    elif stated_outcome:
        basis_parts.append(f"its outcome is '{stated_outcome}'")

    for field in ("user_problem", "hook_promise"):
        text = str(angle.get(field) or "").strip()
        if len(text) >= 40:
            score += 2
        elif text:
            score += 1

    if not basis_parts:
        basis_parts.append("Written for this profile, with no feature link recorded")
    return {"score": max(0, min(10, score)), "basis": "; ".join(basis_parts) + "."}


def duplicate_angle_pairs(angles: list) -> list:
    """Conservative lexical overlap, not a claim of semantic similarity.

    Short fields only match exactly. Longer fields need >=80% shared word
    trigrams on BOTH the problem and promise; different arguments may use the
    same feature, outcome, or kind without being duplicates.
    """
    def similar(left, right):
        a, b = _fact_key(left).split(), _fact_key(right).split()
        if not a or not b:
            return False
        if a == b:
            return True
        if min(len(a), len(b)) < 6:
            return False
        aa = {tuple(a[i:i + 3]) for i in range(len(a) - 2)}
        bb = {tuple(b[i:i + 3]) for i in range(len(b) - 2)}
        return len(aa & bb) / max(len(aa), len(bb)) >= 0.8
    return [(i + 1, j + 1) for i, a in enumerate(angles) for j, b in enumerate(angles[:i])
            if all(similar(a.get(field), b.get(field)) for field in ("user_problem", "hook_promise"))]


def same_moment_angle_pairs(angles: list) -> list:
    """Same moment in different words: token-set overlap, not wording.

    duplicate_angle_pairs compares word trigrams, so a pair retelling
    the same moment with fresh wording passes it — its own docstring
    says it is not a claim of semantic similarity. This check compares
    the token SETS of the same two fields instead: a pair is the same
    moment when BOTH user_problem and hook_promise reach >= 0.6 Jaccard
    similarity on _fact_key tokens. The bar sits below the lexical
    check's 0.8 trigram bar because token sets ignore word order and
    repetition: a retold moment scores high here while its trigrams
    diverge, and requiring both fields keeps a shared topic with a
    different problem (or the reverse) from flagging.

    Deterministic and explainable by construction: this module makes
    no model calls, so "same moment" can only ever mean this token
    rule — a reader can reproduce any flag from the two texts alone.
    """
    def same_moment(left, right):
        a, b = _token_set(left), _token_set(right)
        if not a or not b:
            return False
        return len(a & b) / len(a | b) >= 0.6
    return [(i + 1, j + 1) for i, a in enumerate(angles) for j, b in enumerate(angles[:i])
            if all(same_moment(a.get(field), b.get(field)) for field in ("user_problem", "hook_promise"))]


def angle_collisions_with_prior(new_angles: list, prior_angles: list) -> list:
    """New angles that repeat an already-offered one (ADR 0132).

    Across-generation uniqueness runs the same two judges as within-set
    diversity — duplicate_angle_pairs (wording) and
    same_moment_angle_pairs (the moment retold) — over prior + new as
    one list, and keeps only the pairs that cross the boundary: one
    side already offered, the other a fresh candidate. Pairs inside
    either side are not this check's business (within-set diversity
    owns the new batch; the prior record is history, not a set under
    review). Returns (new_index, prior_index) pairs, 1-based on each
    side, sorted by new index — the correction names candidates by the
    position the model gave them.
    """
    if not new_angles or not prior_angles:
        return []
    combined = list(prior_angles) + list(new_angles)
    boundary = len(prior_angles)
    hits = set()
    for later, earlier in duplicate_angle_pairs(combined) + same_moment_angle_pairs(combined):
        if earlier <= boundary < later:
            hits.add((later - boundary, earlier))
    return sorted(hits)


def same_outcome_goal_pairs(goals: list) -> list:
    """Same promised outcome in different words: token-set overlap.

    The six ranked goals are distinct by vocabulary NAME already (a
    repeated name fails loudly), but two goals with different names can
    still promise the viewer the same outcome — the goal-step analogue
    of two angles staging the same moment. The outcome a goal promises
    lives in its outcome-bearing text, description + why_it_fits read
    as one text; a pair is the same outcome when that combined text
    reaches >= 0.6 Jaccard similarity on _fact_key tokens — the
    same-moment bar, for the same reason: token sets ignore word
    order, so a retold outcome scores high while its wording diverges,
    and 0.6 stays far above what shared connective filler ("fits
    because the angle...") contributes on its own. One combined text
    per goal, not a both-fields rule like the angle check: a goal's
    two fields are one promise split across a description and a fit
    reason, where an angle's two fields are two different claims (the
    problem, the promise) that must EACH repeat before the moment is
    the same.

    Deterministic and explainable by construction, like every check
    in this module: no model calls, so any flag reproduces from the
    two texts alone.
    """
    def outcome_tokens(goal):
        return _token_set(" ".join(str(goal.get(field) or "")
                                   for field in ("description", "why_it_fits")))
    def same_outcome(left, right):
        a, b = outcome_tokens(left), outcome_tokens(right)
        if not a or not b:
            return False
        return len(a & b) / len(a | b) >= 0.6
    return [(i + 1, j + 1) for i, a in enumerate(goals) for j, b in enumerate(goals[:i])
            if same_outcome(a, b)]


# Place vocabulary for the no-place conviction (Kasra's order,
# Dec 2 2026): the angle carries no place — the founder's Location pick
# is the only place source — so a problem or promise that stages its
# moment somewhere is convicted deterministically, the way stacked
# titles are. The words are the codebase's own bounded lists, not a new
# classifier:
#
# - _PLACE_TOKENS / _PLACE_PHRASES: the place nouns angle_scene's scene
#   lists treat as a place on their own (a kitchen, a bedroom, a park),
#   minus the ones ordinary prose uses figuratively (a "window" of
#   time, the job "market", a software "platform", "bridge" the gap,
#   the "path" forward) — those convict only inside a locative phrase.
# - _LOCATIVE_PLACE_RE: ai_spoken's locative construction — a locative
#   preposition plus a place noun ("on the bus", "at the office",
#   "at home") — over ai_spoken's own noun list. A bare noun outside
#   the construction carries no charge there, and none here: "the home
#   screen" is the app's interface, not a place the video happens.
_PLACE_TOKENS = frozenset((
    "indoors", "outdoors", "outside", "kitchen", "bedroom", "bed",
    "couch", "sofa", "desk", "armchair", "bookshelf", "lamp", "candle",
    "bathroom", "hallway", "office", "cubicle", "gym", "apartment",
    "dorm", "classroom", "library", "shower", "street", "sidewalk",
    "pavement", "park", "trail", "garden", "balcony", "beach",
    "rooftop", "crosswalk", "courtyard", "plaza", "porch", "stoop",
    "cafe", "café", "hilltop", "campus", "driveway", "backyard",
    "waterfront", "coastline", "coast", "courthouse",
))
_PLACE_PHRASES = (
    ("living", "room"), ("dining", "room"), ("waiting", "room"),
    ("home", "office"), ("parking", "lot"), ("bus", "stop"),
    ("open", "air"), ("back", "step"), ("back", "steps"),
    ("front", "step"), ("front", "steps"),
)
_LOCATIVE_PLACE_NOUNS = (
    "living room", "dining room", "waiting room", "home office",
    "car", "home", "house", "apartment", "flat", "dorm", "kitchen",
    "desk", "office", "couch", "sofa", "bed", "bedroom", "bathroom",
    "shower", "street", "train", "bus", "park", "gym", "store", "shop",
    "cafe", "restaurant", "diner", "bar", "work", "school", "library",
    "classroom", "porch", "driveway", "garage", "yard", "backyard",
    "garden", "sidewalk", "elevator", "lobby", "hall", "hallway",
    "stairs", "parking", "table", "counter", "window", "door",
    "doorway", "closet", "basement", "attic", "balcony", "patio",
    "deck", "playground", "field", "beach", "pool", "lake", "river",
    "trail", "woods", "forest", "city", "town", "farm", "room",
    "harbour", "harbor", "seafront", "promenade", "boardwalk",
    "waterfront", "riverside", "lakeside", "pier", "coast", "shore",
    "cliff", "hillside", "mountain", "valley", "island", "village",
    "downtown", "neighborhood", "neighbourhood", "suburb", "station",
    "airport", "market", "bakery", "clinic", "hospital", "church",
    "museum", "cinema", "stadium", "campus", "bridge", "platform",
    "step",
)
_LOCATIVE_PLACE_RE = re.compile(
    r"\b(?:at|on|in|by|near|beside|outside|inside|along|across|around|past|into)"
    r"\s+(?:(?:the|a|an|her|his|their|my|your|our)\s+)?"
    r"(?:" + "|".join(re.escape(noun) for noun in _LOCATIVE_PLACE_NOUNS) + r")"
    r"(?:\s+(?:walk|table|stop|room|lot|path|front|side|station|shop|road|street))?",
    re.IGNORECASE,
)


def _place_wordings_in(text: str) -> list:
    """The convicted place wordings in one text, in the order they stand.

    The two standing readings, shared by the prose conviction and the
    title conviction so a flag means the same thing in either field:
    a locative phrase (ai_spoken's construction), or a scene noun /
    phrase standing outside one (angle_scene's lists, whole tokens
    only — a token already inside a locative span is not charged
    twice).
    """
    found = []  # (start, wording)
    locative_spans = []
    for match in _LOCATIVE_PLACE_RE.finditer(text):
        locative_spans.append((match.start(), match.end()))
        found.append((match.start(), match.group(0)))

    def _inside_locative(start):
        return any(s <= start < e for s, e in locative_spans)

    tokens = [(m.group(0), m.start())
              for m in re.finditer(r"\w+", text.casefold())]
    for pos, (token, start) in enumerate(tokens):
        if token in _PLACE_TOKENS and not _inside_locative(start):
            found.append((start, token))
        for phrase in _PLACE_PHRASES:
            size = len(phrase)
            if tuple(t for t, _ in tokens[pos:pos + size]) == phrase \
                    and not _inside_locative(start):
                found.append((start, " ".join(phrase)))
    wordings = []
    for _start, wording in sorted(found):
        if wording not in wordings:
            wordings.append(wording)
    return wordings


def place_carrying_angles(angles: list) -> list:
    """Angles whose problem or promise stages the moment in a place.

    Kasra's order (Dec 2 2026): the angle carries no place — the
    founder's Location pick is the single source for where the video
    happens — so user_problem and hook_promise name the moment (a time,
    an object, a repeated task, a cost) and stage it nowhere. A field
    is convicted when it carries place in either of the codebase's two
    standing readings: a place noun angle_scene's scene lists treat as
    a place on its own (whole tokens and phrases only, never
    substrings — "desktop" is not "desk"), or a locative phrase in
    ai_spoken's construction (a locative preposition plus a place
    noun — "on the bus", "at the office"). A bare noun outside the
    construction carries no charge: "the home screen" is the app's
    interface, not a place.

    Returns (index, label, wordings) triples, 1-based, wordings the
    convicted place text as written, in the order the fields carry
    them — the correction names the wording, not just the angle.

    Deterministic and explainable by construction, like every check
    in this module: no model calls, so any flag reproduces from the
    two texts alone.
    """
    hits = []
    for index, angle in enumerate(angles, start=1):
        wordings = []
        for field in ("user_problem", "hook_promise"):
            text = str((angle or {}).get(field) or "")
            for wording in _place_wordings_in(text):
                if wording not in wordings:
                    wordings.append(wording)
        if wordings:
            hits.append((index, str((angle or {}).get("label") or ""), wordings))
    return hits


def place_carrying_titles(angles: list) -> list:
    """Angles whose TITLE stages the moment in a place.

    The same order, one field further (Dec 2 2026): the prose
    conviction left the label unchecked, and a fresh set reached the
    founder with all four titles staging their moment somewhere —
    "Catching Racing Thoughts Outside Library", "Naming Feelings
    Outside Office Entrance", "Private Talk On Front Step", "Seeing
    Week From Park Bench". In a three-to-six-word title a standing
    scene noun IS the staging — there is no surrounding prose to read
    it down — so the label is judged by the same two readings as the
    prose (_place_wordings_in), whole tokens only: "desktop" is not
    "desk", "sparkling" is not "park", and a bare "home" outside a
    locative phrase is the app's interface ("The Home Screen Moment"
    stands; "Feelings Named At Home" is convicted).

    Returns (index, label, wordings) triples, 1-based, wordings the
    convicted place text as written — the correction names the title
    and its wording.

    Deterministic and explainable by construction, like every check
    in this module: no model calls, so any flag reproduces from the
    title alone.
    """
    hits = []
    for index, angle in enumerate(angles, start=1):
        label = str((angle or {}).get("label") or "")
        wordings = _place_wordings_in(label)
        if wordings:
            hits.append((index, label, wordings))
    return hits


def _sentence_case_word(word: str, *, first: bool) -> str:
    """One word of a title, cased for its seat in a sentence-case line."""
    letters = [i for i, ch in enumerate(word) if ch.isalpha()]
    if not letters:
        return word
    start, end = letters[0], letters[-1]
    core = word[start:end + 1]
    lowered = core.lower()
    if len(core) >= 2 and core.isupper():
        cased = core  # an all-caps acronym (ADHD) stands as written
    elif lowered == "i" or lowered.startswith(("i'", "i\u2019")):
        cased = "I" + lowered[1:]  # the word I, and I'm / I've / I'll
    elif first:
        cased = lowered[:1].upper() + lowered[1:]
    else:
        cased = lowered
    return word[:start] + cased + word[end + 1:]


def sentence_case_title(label) -> str:
    """An angle title in sentence case (Kasra's order, Dec 2 2026).

    Kasra's screenshot offered "Voice Entry When Typing Fails" and
    "Where The Feeling Lives" — Title Case, every word capitalized.
    His ruling: only the first letter of the line is capitalized, so
    the title reads as a sentence: "Voice entry when typing fails",
    "Where the feeling lives". Nothing in the code cased titles
    before — the model wrote the case and the label rule never named
    one — so the guarantee is mechanical, applied to every parsed
    label in normalize_content_angles: the first word is capitalized,
    every later word is lowercased, except the word "I" (and its
    contractions), which keeps its capital anywhere in the line, and
    an all-caps acronym of two or more letters (ADHD), which stands
    as written. A title already in sentence case stands unchanged.
    """
    text = " ".join(str(label or "").split()).strip()
    if not text:
        return ""
    return " ".join(
        _sentence_case_word(word, first=(index == 0))
        for index, word in enumerate(text.split(" "))
    )


def stacked_time_grounding_titles(angles: list) -> list:
    """Titles stacking two or more time groundings (Kasra's order).

    An angle's label is a three-to-six-word title for ONE moment. Two
    time groundings stacked in it — "A Name For Today Tonight" is the
    witnessed case, today + tonight — read as two half-titles glued
    together, because the title never settles on the one moment the
    angle is about. The conviction is a token rule over the title's
    words: a title is convicted when two or more of its words are time
    groundings. Whole tokens only, never substrings — "tonight" and
    "midnight" each contain "night" yet each is ONE grounding and
    stands. A single grounding (tomorrow, sunrise) and no grounding
    both stand: the rule is at most one, not exactly one.

    The vocabulary is the time words angle titles themselves use:
    day references, day-parts and mealtimes, and the weekday names —
    the same families ai_spoken treats as light time grounding.
    Returns (index, label, groundings) triples, 1-based, groundings
    in the order the title carries them — the correction names titles
    by the position the model gave them.

    Deterministic and explainable by construction, like every check
    in this module: no model calls, so any flag reproduces from the
    title alone.
    """
    hits = []
    for index, angle in enumerate(angles, start=1):
        label = str((angle or {}).get("label") or "")
        groundings = [token for token in _fact_key(label).split()
                      if token in _TIME_GROUNDING_WORDS]
        if len(groundings) >= 2:
            hits.append((index, label, groundings))
    return hits


def normalize_content_angles(parsed, max_angles: int, profile: dict) -> list:
    if isinstance(parsed, dict):
        parsed = parsed.get("angles") or parsed.get("content_angles") or []
    if not isinstance(parsed, list):
        raise RuntimeError("Content angles response was not a list.")
    angles = []
    for item in parsed:
        if not isinstance(item, dict):
            continue
        normalized = {"kind": normalize_angle_kind(item.get("kind")), "claims_to_respect": []}
        for field, limit in (("label", 120), ("target_audience", 400), ("user_problem", 600),
                             ("hook_promise", 300), ("app_feature", 300),
                             ("desired_emotion", 200), ("viewer_outcome", 300)):
            # Identity-neutral (ADR 0089): the founder's uploaded photo decides
            # who is on screen, so no angle field may name a gender, a role or a
            # pronoun. app_feature is the app's own feature name — product text,
            # not a description of a person — so it is left exactly as written.
            value = str(item.get(field) or "").strip()
            if field != "app_feature":
                value = character_policy.neutralize(value)
            if field == "label":
                # Sentence case, guaranteed mechanically (Kasra's
                # order, Dec 2 2026): the model writes Title Case and
                # the prompt rule alone cannot hold the line, so every
                # parsed label is normalized here — the one seat every
                # generated angle passes through.
                value = sentence_case_title(value)
            # A generated clip never shows app content in any setup, so a
            # screen-interaction clause ("scrolls a weekly chart") is not
            # a filmable opening moment. Strip it here so it is never
            # stored; emptying the promise is left for the fallback path.
            # The same holds for a phone in hand ("with a phone in one
            # hand"): in a selfie the phone IS the camera (ADR 0097), and
            # the promise is stored before the setup is picked, so the
            # stored moment must be the filmable one both setups share.
            if field == "hook_promise" and value:
                kept, removed = final_beat.split_screen_clauses(value)
                if removed and kept:
                    value = kept
                value = final_beat.strip_phone_phrases(value)
            normalized[field] = value[:limit]
        raw_claims = item.get("claims_to_respect")
        if isinstance(raw_claims, str):
            raw_claims = [raw_claims]
        if isinstance(raw_claims, list):
            normalized["claims_to_respect"] = [str(c).strip()[:200] for c in raw_claims if str(c).strip()][:6]
        if not normalized["target_audience"] or not normalized["user_problem"]:
            continue
        source = angle_grounding(profile, normalized)
        if source:
            normalized["app_feature"] = source["feature"]
            if source.get("outcome"):
                normalized["viewer_outcome"] = source["outcome"][:300]
        angles.append(normalized)
        if len(angles) >= max_angles:
            break
    if not angles:
        raise RuntimeError("Content angles response contained no usable angles.")
    return angles
