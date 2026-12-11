"""
Structured feedback.

Two columns with deliberately different jobs:

- `signal` is a FACTUAL trigger, captured automatically the moment something
  happens. It is knowable without asking the founder anything, because it is
  just a record of what the software did.
- `reason` is a JUDGMENT about why, supplied explicitly. Optional.

Keeping them apart is the important design decision. A trigger such as
"regenerated" says nothing about *why*, and inferring a reason from it would
poison the "common regeneration reasons" aggregate with counterfactuals —
nothing knows the founder was unhappy with the hook specifically rather than
the length, the audience, or the day they had.

`reason` values are a fixed vocabulary rather than free text, because free
text cannot be aggregated, and this data is only useful if "hook too weak" and
"the ending felt abrupt" are distinguishable. `detail` is accepted as an
optional note but is never counted.

The vocabulary describes the generated piece only. "CTA unclear" was here for
as long as the plan carried a call to action; it is gone because a generated
piece has no closing beat — the middle stops at the moment the viewer would
reach for the app, and the close is the founder's own footage. Asking why a
generated video's CTA was unclear asked about something that was never in it.
"""
import json
import math
from collections import Counter
from datetime import datetime, timezone

# Half-life for outcome evidence: a verdict from ~90 days ago steers half as
# hard as one cast today. Old wins retire instead of ruling forever; the raw
# counts stay exact so the display never lies — only the sort order decays.
OUTCOME_HALF_LIFE_DAYS = 90.0
# One posted clip beside any number of thumbs. Stronger than a thumb (an
# audience of strangers beats one founder's judgment) but weaker than a
# verdict pattern: two posted clips do not overrule three thumbs down.
POSTED_CLIP_WEIGHT = 2.0


def _parse_ts(value):
    """Best-effort ISO-8601 parse; unparseable is treated as fresh."""
    if isinstance(value, datetime):
        moment = value
    elif isinstance(value, str) and value.strip():
        text = value.strip()
        try:
            if text.endswith("Z"):
                text = text[:-1] + "+00:00"
            moment = datetime.fromisoformat(text)
        except ValueError:
            return None
    else:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def _decay_weight(created_at, ref=None) -> float:
    """Exponential-decay weight for one evidence row, in half-lives."""
    moment = _parse_ts(created_at)
    if moment is None:
        return 1.0
    anchor = ref if isinstance(ref, datetime) else _parse_ts(ref)
    if anchor is None:
        anchor = datetime.now(timezone.utc)
    age_days = max(0.0, (anchor - moment).total_seconds() / 86400.0)
    return 0.5 ** (age_days / OUTCOME_HALF_LIFE_DAYS)


def _empty_angle_bucket() -> dict:
    return {"wins": 0, "flops": 0, "adoptions": 0, "abandonments": 0,
            "posted": 0, "views": 0, "effective": 0.0, "sort_weight": 0.0}


def _ranked_angle_buckets(buckets: dict) -> list:
    """Top five by decayed sort weight; ties break alphabetical."""
    return [
        {"name": name, "wins": counts["wins"], "flops": counts["flops"],
         "adoptions": counts["adoptions"],
         "abandonments": counts["abandonments"],
         "posted": counts["posted"], "views": counts["views"]}
        for name, counts in sorted(
            buckets.items(),
            key=lambda item: (-item[1]["sort_weight"], item[0]),
        )
    ][:5]

# What happened.
# thumb_up / thumb_down are founder verdicts on ONE component (goal, template,
# plan, script, or video), named in the `step` column. Each component's
# verdicts feed only the stage that produces it.
EVENTS = (
    "template_rejected",
    "script_edited",
    "video_regenerated",
    "video_downloaded",
    "plan_opened",
    "thumb_up",
    "thumb_down",
    # Implicit behavior beside the explicit thumbs. Thumbs stay the founder's
    # verdict; these add the dense evidence underneath:
    #
    # - adopted: the founder moved forward with exactly this item (picked it
    #   AND advanced: the goal/angle/template behind a generated plan, the
    #   plan and script behind a submitted render). Strongest positive.
    # - abandoned: the founder produced or picked this item and then moved
    #   past it without proceeding (regenerated over an unrendered plan,
    #   switched away from a template/angle that never rendered). Hard
    #   negative.
    # - generated: the item was shown as a candidate but never picked
    #   (an angle/goal/template on screen while another was chosen). Soft
    #   negative, and the weakest: being passed over once is not rejection.
    #
    # Like thumbs, behavior rows name their component in `step`, carry no
    # signal and no reason, and are never inferred into judgments. Adoption
    # and abandonment attribute exactly like thumbs (goal rows carry
    # `objective=..;kind=..` in detail); a shown-but-not-picked row carries
    # whatever identifies the item (template_id, or detail for angles/goals).
    "adopted",
    "abandoned",
    "generated",
)

COMPONENTS = ("goal", "template", "plan", "script", "video")

COMPONENT_LABELS = {
    "goal": "content goal",
    "template": "hook template",
    "plan": "script plan",
    "script": "spoken script",
    "video": "generated video",
}

# Rows recorded before component voting named the wizard step instead.
_LEGACY_STEPS = {
    "audience_goal": "goal",
    "template_photo": "template",
    "review": "plan",
    "hook_story": "script",
}


def parse_outcome_timestamp(value):
    """Public alias for the decay anchor parser, for tests and the UI."""
    return _parse_ts(value)


def normalize_component(step: str) -> str:
    """The component a thumbs verdict belongs to, or '' when unrecognised."""
    s = (step or "").strip().lower().replace("-", "_").replace(" ", "_")
    s = _LEGACY_STEPS.get(s, s)
    return s if s in COMPONENTS else ""

# Factual triggers, captured automatically. Each maps to the event it explains.
SIGNALS = {
    "template_changed": "template_rejected",
    "script_edited_heavy": "script_edited",
    "script_edited_light": "script_edited",
    "regenerated": "video_regenerated",
    "downloaded": "video_downloaded",
    "open_plan": "plan_opened",
}

# A heavy script edit is judged by a character-count diff. The threshold is
# arbitrary but fixed, and the signal records which side of it the edit fell
# on, so the number is auditable rather than buried in a constant.
HEAVY_EDIT_RATIO = 0.25
HEAVY_EDIT_MIN_CHARS = 40


def classify_script_edit(before: str, after: str) -> str:
    """
    Return script_edited_heavy or script_edited_light for a change.

    "Heavy" means either at least HEAVY_EDIT_RATIO of the script's length
    changed, or at least HEAVY_EDIT_MIN_CHARS characters changed. Length is
    measured on the longer of the two texts so a rewrite from short to long
    counts as substantial.
    """
    before = before or ""
    after = after or ""
    if before == after:
        return ""
    changed = abs(len(after) - len(before))
    longest = max(len(before), len(after), 1)
    if changed >= HEAVY_EDIT_MIN_CHARS or (changed / longest) >= HEAVY_EDIT_RATIO:
        return "script_edited_heavy"
    return "script_edited_light"

REASONS = {
    "template_rejected": (
        "hook_too_weak",
        "template_inappropriate",
        "audience_mismatch",
        "too_promotional",
        "visual_style_wrong",
    ),
    "script_edited": (
        "script_too_long",
        "hook_too_weak",
        "too_promotional",
        "app_feature_inaccurate",
        "pacing_too_slow",
    ),
    "video_regenerated": (
        "hook_too_weak",
        "pacing_too_slow",
        "ui_distorted",
        "character_inconsistent",
        "audio_unsuitable",
        "app_feature_inaccurate",
        "visual_style_wrong",
    ),
    "video_downloaded": (
        "ready_to_post",
    ),
}

# Human-readable labels for the UI. Labels for retired video-level reasons
# stay so older stored rows still print readably in the breakdown.
REASON_LABELS = {
    "hook_too_weak": "Hook too weak",
    "template_inappropriate": "Template inappropriate",
    "audience_mismatch": "Wrong audience",
    "too_promotional": "Too promotional",
    "app_feature_inaccurate": "App feature inaccurate",
    "ui_distorted": "UI distorted",
    "character_inconsistent": "Character inconsistent",
    "pacing_too_slow": "Pacing too slow",
    "script_too_long": "Script too long",
    "visual_style_wrong": "Visual style wrong",
    "audio_unsuitable": "Audio unsuitable",
    "model_error": "Model error",
    "worked_well": "Worked well",
    "hook_strong": "Hook was strong",
    "clear_cia": "Ended cleanly",
    "ready_to_post": "Ready to post",
    "good_performance": "Good performance",
    "poor_performance": "Poor performance",
}


def normalize_event(event: str) -> str:
    e = (event or "").strip().lower().replace("-", "_").replace(" ", "_")
    return e if e in EVENTS else ""


def normalize_signal(signal: str) -> str:
    """Validate an automatic trigger. Returns '' when unrecognised."""
    s = (signal or "").strip().lower().replace("-", "_").replace(" ", "_")
    return s if s in SIGNALS else ""


def signal_event(signal: str) -> str:
    """The event a given trigger belongs to, or '' when unrecognised."""
    return SIGNALS.get(normalize_signal(signal), "")


def normalize_reason(event: str, reason: str) -> str:
    """
    Validate an optional reason against its event.

    A reason is only counted when it belongs to the moment it was captured, so
    'hook_too_weak' is valid for a rejected template but not for a rejected
    generation. An unrecognised pair returns an empty string, which is legal:
    an automatically captured signal may legitimately carry no reason at all,
    because nothing knows the founder's judgment.
    """
    e = normalize_event(event)
    if not e:
        return ""
    r = (reason or "").strip().lower().replace("-", "_").replace(" ", "_")
    if not r:
        return ""
    allowed = REASONS.get(e, ())
    return r if r in allowed else ""


def allowed_reasons(event: str) -> list:
    e = normalize_event(event)
    return [
        {"key": reason, "label": REASON_LABELS.get(reason, reason)}
        for reason in REASONS.get(e, ())
    ]


# Goal verdicts attribute to the angle kind and objective that were picked.
# Rows are pre-joined server-side (feedback -> project -> angle kind +
# objective). Kinds and objectives are fixed vocabularies, so the counts
# survive an angle regeneration that replaces every angle row id.
def _goal_detail(detail: str) -> dict:
    """Parse 'objective=..;kind=..' written on a goal thumb at vote time."""
    parsed = {}
    for part in (detail or "").split(";"):
        key, _, value = part.partition("=")
        if key.strip() in ("objective", "kind") and value.strip():
            parsed[key.strip()] = value.strip()
    return parsed


def summarize_angle_feedback(rows, posted_rows=None, now=None) -> dict:
    """
    Goal thumbs grouped by the angle kind and objective they judged.

    `rows` are pre-joined dicts carrying `kind`, `objective`, `event`, `step`.
    Only thumbs on the goal component count; verdicts on a template, plan or
    script say nothing about the goal and are ignored.

    `posted_rows` carry what happened AFTER the founder's judgment: posted
    TikTok clips (`kind`, `objective`, `views`, `at`). A posted clip is
    audience evidence, not a founder verdict — it counts double beside
    thumbs inside `effective`, never inside wins/flops. `sort_weight`
    decays both with a 90-day half-life so an old win retires instead of
    ruling forever; the raw counts stay exact so the display never lies.
    """
    kinds: dict = {}
    objectives: dict = {}
    pairs: dict = {}
    total = 0
    ref = _parse_ts(now) if isinstance(now, str) else now
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        if normalize_component(row.get("step") or "") != "goal":
            continue
        event = row.get("event") or ""
        if event == "thumb_up":
            verdict = "wins"
        elif event == "thumb_down":
            verdict = "flops"
        elif event == "adopted":
            verdict = "adoptions"
        elif event == "abandoned":
            verdict = "abandonments"
        else:
            continue
        # What was on screen when the founder voted beats the project's
        # current values, which change if they switch goal afterwards.
        voted = _goal_detail(row.get("detail") or "")
        kind = (voted.get("kind") or row.get("kind") or "").strip()
        objective = (voted.get("objective") or row.get("objective") or "").strip()
        if not kind and not objective:
            continue
        total += 1
        weight = _decay_weight(row.get("created_at"), ref)
        # The pair is the sharpest regeneration-safe attribution: a kind and
        # an objective are each fixed vocabularies, so their intersection
        # survives an angle regeneration that replaces every row id. A
        # verdict naming only one axis never invents a pair.
        if kind:
            bucket = kinds.setdefault(kind, _empty_angle_bucket())
            bucket[verdict] += 1
            bucket["sort_weight"] += weight
        if objective:
            bucket = objectives.setdefault(objective, _empty_angle_bucket())
            bucket[verdict] += 1
            bucket["sort_weight"] += weight
        if kind and objective:
            bucket = pairs.setdefault((kind, objective), _empty_angle_bucket())
            bucket[verdict] += 1
            bucket["sort_weight"] += weight

    posted_clips = 0
    posted_views = 0
    for clip in posted_rows or []:
        if not isinstance(clip, dict):
            continue
        kind = (clip.get("kind") or "").strip()
        objective = (clip.get("objective") or "").strip()
        # A posted clip with no attributable kind/objective counts in the
        # totals, never lumped onto a kind. A views-less post is still a
        # completed post; NULL views just add no views.
        views = clip.get("views")
        views = int(views) if isinstance(views, (int, float)) and views > 0 else 0
        posted_clips += 1
        posted_views += views
        weight = 2.0 * _decay_weight(clip.get("at"), ref)
        for buckets, name in ((kinds, kind), (objectives, objective)):
            if not name:
                continue
            bucket = buckets.setdefault(name, _empty_angle_bucket())
            bucket["posted"] += 1
            bucket["views"] += views
            bucket["effective"] += weight
            bucket["sort_weight"] += weight
        if kind and objective:
            bucket = pairs.setdefault((kind, objective), _empty_angle_bucket())
            bucket["posted"] += 1
            bucket["views"] += views
            bucket["effective"] += weight
            bucket["sort_weight"] += weight

    ranked_pairs = [
        {"kind": key[0], "objective": key[1],
         "name": f"{key[0]} × {key[1]}",
         "wins": counts["wins"], "flops": counts["flops"],
         "adoptions": counts["adoptions"],
         "abandonments": counts["abandonments"],
         "posted": counts["posted"], "views": counts["views"]}
        for key, counts in sorted(
            pairs.items(),
            key=lambda item: (-item[1]["sort_weight"], item[0]),
        )
    ][:5]
    return {"total": total, "posted_clips": posted_clips,
            "posted_views": posted_views,
            "kinds": _ranked_angle_buckets(kinds),
            "objectives": _ranked_angle_buckets(objectives),
            "pairs": ranked_pairs}


def build_angle_feedback_section(summary: dict) -> str:
    """
    Render angle verdicts as prompt context, or say plainly that there are none.

    Only counts travel: no video text, no founder notes. A thin record is
    labelled weak evidence so one verdict cannot permanently steer generation.
    """
    summary = summary or {}
    kinds = summary.get("kinds") or []
    objectives = summary.get("objectives") or []
    pairs = summary.get("pairs") or []
    if not kinds and not objectives:
        return (
            "PAST VERDICTS: none recorded for this app yet. There is no evidence "
            "about which angles work, so propose from the verified facts and do "
            "not assume any approach is proven."
        )
    # Exploration guard: with almost nothing to learn from, exploiting the
    # one tried kind would freeze the loop on its first guess. Inviting one
    # untried kind keeps the loop exploring until the evidence earns weight.
    thin = (int(summary.get("total") or 0)
            + 2 * int(summary.get("posted_clips") or 0)) < 3

    def _views_label(views):
        views = int(views or 0)
        if views >= 1_000_000:
            return f"{views / 1_000_000:.1f}M"
        if views >= 1_000:
            return f"{views / 1_000:.1f}k"
        return str(views)

    def _describe(entries):
        parts = []
        for entry in entries:
            text = f"{entry['name']} ({entry['wins']} win(s), {entry['flops']} flop(s)"
            if entry.get("adoptions") or entry.get("abandonments"):
                text += (f", moved forward with {entry.get('adoptions', 0)}, "
                         f"dropped after picking {entry.get('abandonments', 0)}")
            if entry.get("posted"):
                text += (f", posted in {entry['posted']} clip(s), "
                         f"{_views_label(entry.get('views'))} views")
            parts.append(text + ")")
        return "; ".join(parts)

    posted_clips = int(summary.get("posted_clips") or 0)
    lines = []
    # Proven winners: same pair won founder thumbs AND earned posted clips.
    # Strongest signal in the loop — tell the model to reproduce the argument,
    # not just lean toward it. Ranked pairs already carry both axes.
    winners = [
        p for p in (pairs or [])
        if int(p.get("wins") or 0) > 0 and int(p.get("posted") or 0) > 0
    ][:3]
    if winners:
        names = "; ".join(
            f"{w['name']} ({w['wins']} win(s), posted in {w['posted']} clip(s), {w.get('views', 0)} views)"
            for w in winners
        )
        lines.append(
            "PROVEN WINNERS — reproduce their argument first: " + names + ". "
            "Keep the same kind for the same objective and vary only the moment; "
            "do not retire a winner to try something new."
        )
    if posted_clips:
        lines.append(
            "POSTED PERFORMANCE from TikTok clips the founder linked back "
            f"({posted_clips} posted clip(s), "
            f"{_views_label(summary.get('posted_views'))} views). Strongest "
            "evidence, still not proof: an audience of strangers outranks "
            "one founder's judgment, but one clip does not crown a kind — "
            "lean hard toward what was watched, away from what was posted "
            "and ignored."
        )
    lines.append(
        "PAST VERDICTS from the founder's thumbs on previously picked goals "
        f"({summary.get('total', 0)} attributed verdict(s)). Weak evidence, not proof: "
        "lean toward what won and away from what flopped, but do not exclude "
        "a kind or objective on one verdict alone."
    )
    if pairs:
        lines.append("Proven pairs (kind for objective): " + _describe(pairs) + ".")
    if kinds:
        lines.append("Angle kinds: " + _describe(kinds) + ".")
    if objectives:
        lines.append("Objectives: " + _describe(objectives) + ".")
    if thin:
        lines.append(
            "Evidence is thin (fewer than 3 verdicts or posted clips): "
            "propose one untried kind alongside the proven ones so the "
            "founder sees something new, and say which one it is."
        )
    return "\n".join(lines)


def catalog() -> dict:
    """Events, their permitted reasons, and the automatic triggers."""
    return {
        "events": [
            {
                "key": event,
                "reasons": allowed_reasons(event),
            }
            for event in EVENTS
        ],
        "signals": [
            {"key": signal, "event": event}
            for signal, event in SIGNALS.items()
        ],
        "components": list(COMPONENTS),
        "heavy_edit": {
            "ratio": HEAVY_EDIT_RATIO,
            "min_chars": HEAVY_EDIT_MIN_CHARS,
        },
    }


def summarize_component_feedback(events) -> dict:
    """
    Thumbs and behavior per component. Each bucket counts only rows naming
    that component, so a verdict on one component can never move another's
    counts. `total` stays the thumbs total so existing readers keep their
    meaning; behavior rides in its own counters.
    """
    per = {
        c: {"up": 0, "down": 0, "adopted": 0, "abandoned": 0, "shown": 0}
        for c in COMPONENTS
    }
    for row in events or []:
        if not isinstance(row, dict):
            continue
        event = row.get("event") or ""
        if event not in ("thumb_up", "thumb_down", "adopted", "abandoned",
                          "generated"):
            continue
        component = normalize_component(row.get("step") or "")
        if not component:
            continue
        if event == "thumb_up":
            per[component]["up"] += 1
        elif event == "thumb_down":
            per[component]["down"] += 1
        elif event == "adopted":
            per[component]["adopted"] += 1
        elif event == "abandoned":
            per[component]["abandoned"] += 1
        else:
            per[component]["shown"] += 1
    return {
        c: {"up": n["up"], "down": n["down"], "total": n["up"] + n["down"],
            "adopted": n["adopted"], "abandoned": n["abandoned"],
            "shown": n["shown"]}
        for c, n in per.items()
    }


def build_component_feedback_section(summary: dict, component: str) -> str:
    """Prompt context for ONE component's verdicts; '' for an unknown one."""
    component = normalize_component(component)
    if not component:
        return ""
    label = COMPONENT_LABELS[component]
    counts = (summary or {}).get(component) or {}
    up = int(counts.get("up") or 0)
    down = int(counts.get("down") or 0)
    if not up and not down:
        return (
            f"FOUNDER VERDICTS on the {label}: none recorded for this app yet. "
            "Work from the verified facts."
        )
    if down > up:
        steer = (
            f"Most past {label}s were rejected: take a noticeably different, "
            "sharper approach from the customer's point of view."
        )
    elif up > down:
        steer = (
            f"Past {label}s mostly landed: keep the same customer-first "
            "quality bar and do not drift toward generic copy."
        )
    else:
        steer = "Verdicts are mixed: weak evidence, do not over-correct."
    behavior = _describe_behavior(counts)
    return (
        f"FOUNDER VERDICTS on the {label} for this app: {up} thumbs up, "
        f"{down} thumbs down. {steer} These verdicts are about the {label} only."
        f"{behavior}"
    )


def _describe_behavior(counts: dict) -> str:
    """One behavior sentence for a prompt section, or '' when there is none."""
    adopted = int((counts or {}).get("adopted") or 0)
    abandoned = int((counts or {}).get("abandoned") or 0)
    shown = int((counts or {}).get("shown") or 0)
    if not adopted and not abandoned and not shown:
        return ""
    return (
        f" Behavior: moved forward with {adopted}, dropped after picking "
        f"{abandoned}, shown but not picked {shown}."
    )


# Transparent feedback weights. These are deliberately small and capped: past
# behavior should inform a recommendation, not permanently bury a template
# because a founder rejected it twice while exploring the library.
FEEDBACK_WEIGHTS = {
    "explicit_template_rejection": -2.0,
    "automatic_template_change": -1.0,
    "template_thumb_down": -1.5,
    "template_thumb_up": 1.0,
}
# Implicit behavior beside the explicit verdicts. Adoption is the strongest
# signal in the loop — the founder picked this item AND moved forward with
# it — so it outranks a thumb up. Abandonment (picked or produced, then
# dropped without proceeding) is a hard negative on par with an explicit
# rejection. A shown-but-not-picked impression is only a soft negative:
# being passed over once is not rejection, but a template that is always
# shown and never chosen is telling the founder something.
BEHAVIOR_WEIGHTS = {
    "adopted": 3.0,
    "abandoned": -2.0,
    "generated": -0.25,
}
FEEDBACK_CAPS = {
    "rejection": -6.0,
    "approval": 4.0,
}
# Recorded outcomes beside founder verdicts: a posted TikTok clip is audience
# evidence, not a founder opinion, so it adds a small bounded boost that can
# never outrank explicit verdicts. Views scale sub-linearly: the first
# thousand views matter more than the next ten thousand.
OUTCOME_WEIGHTS = {
    "posted_clip": 0.6,
    "winner_verdict": 1.0,
}
OUTCOME_CAPS = {
    "approval": 2.0,
}
# Whole-video verdicts (ADR 0124) as template-ranking weights (ADR 0127).
# The founder's one call on a finished video is the strongest per-template
# evidence the app has — it judges the template as part of the whole clip
# that went out, which is the only honest attribution available — so a
# didn't-work call weighs what a template thumb-down weighed, and a worked
# call what a thumb-up weighed. The caps keep a template's history from
# permanently burying or crowning it: verdicts inform the order, they do
# not end the conversation.
VERDICT_WEIGHTS = {
    "worked": 1.0,
    "didnt_work": -1.5,
}
VERDICT_CAPS = {
    "worked": 3.0,
    "didnt_work": -4.5,
}


def summarize(events) -> dict:
    """
    What happened, and why.

    Two independent breakdowns, kept apart on purpose:

    - by_event / top_signals count factual triggers. Every regenerate is
      recorded, so this says how often rework happens.
    - top_reasons counts only the explicit judgments a founder supplied. Since
      those are optional, this is usually smaller, and that is honest: it is the
      subset of rework someone bothered to explain.

    Reading them together is the point. A high regenerate count with a
    near-empty top_reasons means rework is frequent but unexplained, which is a
    different problem from a specific, repeatable complaint.

    Free-text detail is deliberately excluded from both: it is not a fixed code
    and cannot change a recommendation.
    """
    rows = list(events or [])
    by_event = Counter(r.get("event") or "unknown" for r in rows)
    by_signal = Counter(r.get("signal") for r in rows if r.get("signal"))
    by_reason = Counter(r.get("reason") for r in rows if r.get("reason"))
    return {
        "total": len(rows),
        "by_event": dict(by_event.most_common()),
        "top_signals": [{"signal": s, "count": n} for s, n in by_signal.most_common(10)],
        "top_reasons": [{"reason": r, "count": n} for r, n in by_reason.most_common(10)],
        # How many events carry an explanation, so a thin top_reasons is
        # readable as "unexplained" rather than mistaken for "no problem".
        "explained": sum(by_reason.values()),
    }


def is_template_retired(feedback: dict, outcome: dict) -> bool:
    """A template with repeated explicit flops and no posted proof retires.

    Retired is deprioritized, not deleted: two thumbs-down with zero posted
    clips and zero wins means the founder twice judged it poor and no audience
    proved otherwise. One post or win revives it immediately.
    """
    feedback = feedback or {}
    outcome = outcome or {}
    return (
        int(feedback.get("thumb_downs") or 0) >= 2
        and int(outcome.get("posted_clips") or 0) == 0
        and int(outcome.get("wins") or 0) == 0
    )


def _bundle_template_id(bundle) -> str:
    """The template a verdict bundle froze, or "" when it cannot say."""
    if not isinstance(bundle, dict):
        return ""
    visual = bundle.get("opening_visual")
    if not isinstance(visual, dict):
        return ""
    return str(visual.get("template_id") or "")


def template_verdict_facts(rows, template_id: str) -> dict:
    """One template's whole-video verdict tally, from the frozen bundles.

    `rows` are {"verdict": "up"|"down", "bundle": {...}} — the same rows
    summarize_video_verdicts counts. A verdict speaks for the template
    frozen in its bundle's opening visual: the template the finished
    video actually went out with, so a later project edit never moves
    the count onto another template. This is the ONLY learning input
    template ranking reads (ADR 0127): the per-element record above
    (template_feedback_adjustment, template_outcome_adjustment) stays
    as the founder's record, but a thumb on one element of a video can
    no more rank its template than it can steer a plan (ADR 0124).
    """
    worked = 0
    didnt_work = 0
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        if _bundle_template_id(row.get("bundle")) != (template_id or ""):
            continue
        if row.get("verdict") == "up":
            worked += 1
        elif row.get("verdict") == "down":
            didnt_work += 1
    delta = (
        min(VERDICT_CAPS["worked"], worked * VERDICT_WEIGHTS["worked"])
        + max(VERDICT_CAPS["didnt_work"], didnt_work * VERDICT_WEIGHTS["didnt_work"])
    )
    return {
        "template_id": template_id or "",
        "worked": worked,
        "didnt_work": didnt_work,
        "delta": round(delta, 2),
    }


def is_template_retired_by_verdicts(facts: dict) -> bool:
    """A template whose finished videos keep not working retires.

    The verdict-era form of is_template_retired: two didn't-work verdicts
    and not one worked verdict means the founder twice judged the whole
    video — this template's shape included — a failure, and no finished
    video proved otherwise. One worked verdict revives it immediately.
    Retired is deprioritized, not deleted, exactly as before.
    """
    facts = facts or {}
    return (
        int(facts.get("didnt_work") or 0) >= 2
        and int(facts.get("worked") or 0) == 0
    )


def verdict_template_evidence(rows) -> dict:
    """Whole-video verdicts tallied per template, from the frozen bundles.

    The display twin of verdict_objective_evidence: the same rows, the
    same bucket shape the pickers already render ({wins, flops, ...}),
    keyed by the template id frozen in each bundle's opening visual.
    Counts only — wins are worked verdicts, flops are didn't-work;
    adoptions/posted/views stay zero because those axes belong to the
    behavior record, not to verdicts. Rows that cannot name a template
    are skipped, never guessed at.
    """
    evidence: dict = {}
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        verdict = row.get("verdict")
        if verdict not in ("up", "down"):
            continue
        template_id = _bundle_template_id(row.get("bundle"))
        if not template_id:
            continue
        bucket = evidence.setdefault(template_id, {
            "wins": 0, "flops": 0, "adoptions": 0, "posted": 0, "views": 0})
        bucket["wins" if verdict == "up" else "flops"] += 1
    return evidence


def summarize_profile_feedback(events, template_id: str = "", posted_rows=()) -> dict:
    """
    Aggregate one App Profile's feedback into recommendation- and prompt-ready
    facts.

    Only fixed event/signal/reason codes are counted. Free-text detail is
    ignored here for the same reason it is ignored in summarize(): it cannot be
    applied consistently, and passing founder notes into a prompt would leak
    unstructured judgments into generated copy.
    """
    posted_clips = 0
    posted_views = 0
    for clip in posted_rows or []:
        if not isinstance(clip, dict):
            continue
        if not clip.get("tiktok_url"): 
            continue
        posted_clips += 1
        views = clip.get("tiktok_views")
        if isinstance(views, (int, float)) and views and views > 0:
            posted_views += int(views)
    summary = {
        "total": 0,
        "template_rejections": 0,
        "generation_rejections": 0,
        "heavy_script_edits": 0,
        "adoptions": 0,
        "abandonments": 0,
        "impressions": 0,
        "posted_clips": posted_clips,
        "posted_views": posted_views,
        # The score-to-outcome join over the same posted rows. Rows that
        # carry neither a stored craft report nor a results snapshot (the
        # older link/views-only shape) contribute no clips, so this stays
        # empty — and the prompt section stays silent — until real
        # snapshots exist (ADR 0117).
        "performance": summarize_posted_performance(posted_rows),
        "top_reasons": [],
        "selected_template": {
            "template_id": template_id or "",
            "rejections": 0,
            "top_reasons": [],
        },
    }
    reason_counts = {}
    selected_reason_counts = {}
    for row in events or []:
        if not isinstance(row, dict):
            continue
        event = row.get("event") or ""
        # Component thumbs travel only through their own stage, never this
        # shared aggregate. Behavior events DO travel here: an adoption is
        # exactly "this founder moves forward with this kind of thing".
        if event not in EVENTS or event in ("thumb_up", "thumb_down"):
            continue
        reason = row.get("reason") or ""
        row_template_id = str(row.get("template_id") or "")
        is_selected = bool(template_id) and row_template_id == template_id
        summary["total"] += 1
        if event == "template_rejected":
            summary["template_rejections"] += 1
        elif event == "video_regenerated":
            summary["generation_rejections"] += 1
        elif row.get("signal") == "script_edited_heavy":
            summary["heavy_script_edits"] += 1
        elif event == "adopted":
            summary["adoptions"] += 1
        elif event == "abandoned":
            summary["abandonments"] += 1
        elif event == "generated":
            summary["impressions"] += 1
        if reason:
            reason_counts[reason] = reason_counts.get(reason, 0) + 1
            if is_selected:
                selected_reason_counts[reason] = selected_reason_counts.get(reason, 0) + 1
        if is_selected and event == "template_rejected":
            summary["selected_template"]["rejections"] += 1
    summary["top_reasons"] = [
        {"reason": reason, "count": count}
        for reason, count in sorted(
            reason_counts.items(), key=lambda item: (-item[1], item[0])
        )[:5]
    ]
    summary["selected_template"]["top_reasons"] = [
        {"reason": reason, "count": count}
        for reason, count in sorted(
            selected_reason_counts.items(), key=lambda item: (-item[1], item[0])
        )[:5]
    ]
    return summary


def template_feedback_adjustment(events, template_id: str) -> dict:
    """
    Convert feedback into a bounded recommendation adjustment.

    The adjustment is returned alongside its factual basis so the UI can show
    exactly why a score moved. Automatic triggers count less than explicit
    judgments, and nothing here invents a reason the founder did not state.
    """
    facts = {
        "template_id": template_id or "",
        "explicit_rejections": 0,
        "automatic_changes": 0,
        "thumb_ups": 0,
        "thumb_downs": 0,
        "adoptions": 0,
        "abandonments": 0,
        "impressions": 0,
        "top_reasons": [],
    }
    rejection_delta = 0.0
    approval_delta = 0.0
    # Only rows naming this template affect its score. Profile-level totals
    # belong in prompts, not in one template's score.
    for row in events or []:
        if not isinstance(row, dict):
            continue
        if str(row.get("template_id") or "") != (template_id or ""):
            continue
        event = row.get("event") or ""
        reason = row.get("reason") or ""
        signal = row.get("signal") or ""
        if event == "template_rejected" and reason:
            facts["explicit_rejections"] += 1
            rejection_delta += FEEDBACK_WEIGHTS["explicit_template_rejection"]
        elif event == "template_rejected":
            facts["automatic_changes"] += 1
            rejection_delta += FEEDBACK_WEIGHTS["automatic_template_change"]
        elif event in ("thumb_up", "thumb_down"):
            # Only a verdict on the template itself moves its score.
            if normalize_component(row.get("step") or "") != "template":
                continue
            if event == "thumb_up":
                facts["thumb_ups"] += 1
                approval_delta += FEEDBACK_WEIGHTS["template_thumb_up"]
            else:
                facts["thumb_downs"] += 1
                rejection_delta += FEEDBACK_WEIGHTS["template_thumb_down"]
        elif event in ("adopted", "abandoned", "generated"):
            # Only behavior on the template itself moves its score.
            if normalize_component(row.get("step") or "") != "template":
                continue
            if event == "adopted":
                facts["adoptions"] += 1
                approval_delta += BEHAVIOR_WEIGHTS["adopted"]
            elif event == "abandoned":
                facts["abandonments"] += 1
                rejection_delta += BEHAVIOR_WEIGHTS["abandoned"]
            else:
                facts["impressions"] += 1
                rejection_delta += BEHAVIOR_WEIGHTS["generated"]
        else:
            continue
        if reason:
            for entry in facts["top_reasons"]:
                if entry["reason"] == reason:
                    entry["count"] += 1
                    break
            else:
                facts["top_reasons"].append({"reason": reason, "count": 1})
    facts["top_reasons"].sort(key=lambda entry: (-entry["count"], entry["reason"]))
    facts["top_reasons"] = facts["top_reasons"][:3]
    delta = max(FEEDBACK_CAPS["rejection"], min(0.0, rejection_delta))
    delta += max(0.0, min(FEEDBACK_CAPS["approval"], approval_delta))
    facts["delta"] = round(delta, 2)
    return facts


def template_outcome_adjustment(outcome_rows, template_id: str) -> dict:
    """Convert recorded post-render outcomes into a bounded ranking boost.

    `outcome_rows` are generation-level facts the server already stores:
    `template_id`, optional `tiktok_url`/`tiktok_views`, and optional winner
    verdicts (`winner` True when thumbs-up plus a posted link). Only rows
    naming this template count. Posted clips are audience evidence beside
    founder verdicts: they lift a template but can never bury one, and the
    boost caps so an old viral clip retires instead of ruling forever.
    """
    facts = {
        "template_id": template_id or "",
        "posted_clips": 0,
        "posted_views": 0,
        "wins": 0,
    }
    for row in outcome_rows or []:
        if not isinstance(row, dict):
            continue
        if str(row.get("template_id") or "") != (template_id or ""):
            continue
        if row.get("tiktok_url"):
            facts["posted_clips"] += 1
            views = row.get("tiktok_views")
            if isinstance(views, (int, float)) and views and views > 0:
                facts["posted_views"] += int(views)
        if row.get("winner"):
            facts["wins"] += 1
    delta = min(
        OUTCOME_CAPS["approval"],
        facts["posted_clips"] * OUTCOME_WEIGHTS["posted_clip"]
        + facts["wins"] * OUTCOME_WEIGHTS["winner_verdict"],
    )
    # Views nudge within the posted-clip budget: 12.4k views reads stronger
    # than a view-less post, but views alone never create a boost.
    if facts["posted_clips"] and facts["posted_views"]:
        import math

        view_bonus = min(0.5, 0.1 * math.log10(1 + facts["posted_views"] / 1000.0))
        delta = min(OUTCOME_CAPS["approval"], delta + view_bonus)
    facts["delta"] = round(delta, 2)
    return facts


# Posted-performance steering waits for a pattern, not a lucky clip: below
# this many posted clips with both a stored craft score and a results
# snapshot, the join contributes nothing to generation prompts (ADR 0117).
MIN_POSTED_CLIPS_FOR_PERFORMANCE_STEERING = 3

# A dimension counts as "scoring high" on a clip at 8+ of its 10 normalized
# points — the same split the Analytics summary shows the founder, so the
# prompt note and the page can never describe two different groups.
_PERFORMANCE_HIGH_SCORE = 8.0


def _dimension_metric_split(clips, key, metric):
    """Average one metric for clips scoring high vs low on one dimension.

    `clips` are (report, snapshot) pairs that already carry both halves.
    Returns None unless both groups have at least one clip with the metric
    recorded — a one-sided average would read as a comparison it is not.
    """
    high, low = [], []
    for report, snapshot in clips:
        value = snapshot.get(metric)
        if value is None:
            continue
        dimension = (report.get("dimensions") or {}).get(key) or {}
        maximum = dimension.get("max") or 0
        if not maximum:
            continue
        normalized = (dimension.get("score") or 0) / maximum * 10
        (high if normalized >= _PERFORMANCE_HIGH_SCORE else low).append(value)
    if not high or not low:
        return None
    return {
        "high_avg": round(sum(high) / len(high)),
        "low_avg": round(sum(low) / len(low)),
        "high_clips": len(high),
        "low_clips": len(low),
    }


def summarize_posted_performance(rows) -> dict:
    """
    Join stored craft scores to latest posted results, per dimension.

    `rows` are generation-shaped dicts carrying `quality_report` (the dict
    frozen at completion, ADR 0117) and `performance` (the latest snapshot
    dict or None). A row counts as a clip only with BOTH halves: a score
    with no outcome, or an outcome with no score, teaches the loop nothing.

    The summary is pure fact: counts and averages over the rows given. It
    invents no metric and names no cause — a dimension whose high scorers
    held viewers better is a correlation over a handful of clips, and the
    rendered note says exactly that much.
    """
    clips = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        report = row.get("quality_report")
        snapshot = row.get("performance")
        if isinstance(report, dict) and isinstance(snapshot, dict):
            clips.append((report, snapshot))
    labels = {}
    dimension_keys = []
    for report, _snapshot in clips:
        for key, dimension in (report.get("dimensions") or {}).items():
            if key not in labels:
                labels[key] = dimension.get("label") or key
                dimension_keys.append(key)
    dimensions = []
    for key in dimension_keys:
        dimensions.append({
            "key": key,
            "label": labels[key],
            "retention": _dimension_metric_split(clips, key, "retention_3s_pct"),
            "avg_watch": _dimension_metric_split(clips, key, "avg_watch_pct"),
        })
    retentions = [s["retention_3s_pct"] for _r, s in clips
                  if s.get("retention_3s_pct") is not None]
    watches = [s["avg_watch_pct"] for _r, s in clips
               if s.get("avg_watch_pct") is not None]
    return {
        "clips": len(clips),
        "ready": len(clips) >= MIN_POSTED_CLIPS_FOR_PERFORMANCE_STEERING,
        "dimensions": dimensions,
        "avg_retention_3s_pct": round(sum(retentions) / len(retentions)) if retentions else None,
        "avg_watch_pct": round(sum(watches) / len(watches)) if watches else None,
    }


def build_performance_section(summary: dict) -> str:
    """
    The one performance note generation prompts may receive, or "".

    Empty below MIN_POSTED_CLIPS_FOR_PERFORMANCE_STEERING clips: steering on
    one or two posts would chase noise. When ready, the note names the
    dimension whose high scorers held viewers best (3-second retention,
    the earliest honest signal), with the real averages and clip count —
    or, when no dimension splits both ways, the plain overall averages.
    """
    summary = summary or {}
    if not summary.get("ready"):
        return ""
    clips = int(summary.get("clips") or 0)
    best = None
    for dimension in summary.get("dimensions") or []:
        split = dimension.get("retention")
        if not split:
            continue
        gap = split["high_avg"] - split["low_avg"]
        if best is None or gap > best[0]:
            best = (gap, dimension, split)
    if best is not None:
        _gap, dimension, split = best
        return (
            f"Posted results so far ({clips} posted clips with results): clips "
            f"scoring high on {dimension.get('label')} averaged "
            f"{split['high_avg']}% watched past 3 seconds, vs {split['low_avg']}% "
            f"for the rest. Reproduce what held viewers; views alone are reach, "
            f"not proof a line worked."
        )
    facts = []
    if summary.get("avg_retention_3s_pct") is not None:
        facts.append(f"{summary['avg_retention_3s_pct']}% watched past 3 seconds on average")
    if summary.get("avg_watch_pct") is not None:
        facts.append(f"{summary['avg_watch_pct']}% average watch")
    if not facts:
        return ""
    return (
        f"Posted results so far ({clips} posted clips with results): "
        + ", ".join(facts) + "."
    )


def build_profile_feedback_section(summary: dict) -> str:
    """
    Render feedback as prompt context without leaking free text.

    The model receives counts and fixed reason codes only. It is explicitly
    told that automatic triggers do not explain themselves, so it can avoid
    repeating a stated problem without inventing a causal story.
    """
    summary = summary or {}
    lines = [
        f"Recorded feedback events: {summary.get('total', 0)}.",
        f"Template rejections: {summary.get('template_rejections', 0)}.",
        f"Video regenerations: {summary.get('generation_rejections', 0)}.",
        f"Heavy script edits: {summary.get('heavy_script_edits', 0)}.",
    ]
    # Behavior lines are conditional: a zero count carries no information, and
    # every prompt line spends ceiling the strategy budget test guards.
    if summary.get("adoptions"):
        lines.append(f"Moved forward with (adoptions): {summary.get('adoptions')}.")
    if summary.get("abandonments"):
        lines.append(
            f"Dropped after picking (abandonments): {summary.get('abandonments')}.")
    if summary.get("impressions"):
        lines.append(f"Shown but not picked: {summary.get('impressions')}.")
    if summary.get("posted_clips"):
        lines.append(
            f"Posted performance: {summary.get('posted_clips')} posted clip(s), "
            f"{summary.get('posted_views', 0)} views. Reproduce what earned posts; "
            f"do not repeat what flopped without posts."
        )
    top_reasons = summary.get("top_reasons") or []
    if top_reasons:
        stated = ", ".join(
            f"{item.get('reason', '').replace('_', ' ')} ({item.get('count', 0)})"
            for item in top_reasons
        )
        lines.append(f"Founder-stated recurring issues: {stated}.")
    else:
        lines.append("No founder-stated reason has been supplied yet.")
    selected = summary.get("selected_template") or {}
    if selected.get("template_id"):
        lines.append(
            "Selected template history: "
            f"{selected.get('rejections', 0)} rejections."
        )
        selected_reasons = selected.get("top_reasons") or []
        if selected_reasons:
            stated = ", ".join(
                f"{item.get('reason', '').replace('_', ' ')} ({item.get('count', 0)})"
                for item in selected_reasons
            )
            lines.append(f"Founder-stated issues for this template: {stated}.")
    # Posted performance joins here, through the same section, so plan and
    # strategy prompts receive it exactly where they receive the rest of
    # the profile's feedback. Guarded inside build_performance_section:
    # below 3 posted clips with results it contributes nothing (ADR 0117).
    performance_note = build_performance_section(summary.get("performance") or {})
    if performance_note:
        lines.append(performance_note)
    lines.append(
        "Automatic triggers record that rework happened; only the stated "
        "reasons above explain why. Avoid repeating a stated issue, but do not "
        "invent additional causes."
    )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Whole-video verdicts (ADR 0124)
# ---------------------------------------------------------------------------
#
# One verdict per finished video, judged on the video exactly as it went
# out. Neither the founder nor TikTok can say whether a video did well
# because of its words, its opening visual, its captions or its hashtags,
# so per-element feedback taught the loop lessons it could not support.
# The verdict therefore attaches to a frozen bundle of the whole thing,
# and generation learns from bundles — never from element scores, and
# never from posted metrics on their own.

MIN_VERDICTS_FOR_VERDICT_STEERING = 3
# How many bundles per side a prompt may carry. The steering test in
# test_ai_json_calls measures the worst case at exactly this cap.
VERDICT_PROMPT_BUNDLES_PER_SIDE = 3


def build_verdict_bundle(generation: dict, project: dict | None, *,
                         angle_kind: str = "", poster_url: str = "") -> dict:
    """
    Freeze everything that went out with one render, at verdict time.

    The words come from the render's own frozen record — the fields
    the caller hands in from the generation row (migration step 26;
    the post-kit reader reads the same record) — the caption and
    hashtags from the generation's own frozen post kit, and the
    visual and audio identity from the generation row itself. Every
    value is copied into the snapshot: later edits to the project or
    a regenerated post kit must not rewrite what was judged.
    A field the render genuinely does not have is stored as None rather
    than invented. There is no goal_id anywhere in the schema — the
    project's objective IS the goal — so no goal_id key exists here.
    """
    generation = generation or {}
    project = project or {}
    post_kit = generation.get("post_kit")
    if isinstance(post_kit, str):
        try:
            post_kit = json.loads(post_kit)
        except (TypeError, ValueError):
            post_kit = None
    if not isinstance(post_kit, dict):
        post_kit = {}
    hashtags = post_kit.get("hashtags")
    if not isinstance(hashtags, list):
        hashtags = []
    generation_id = generation.get("id") or ""
    return {
        "hook_line": (project.get("hook_line") or None),
        "script": (project.get("script") or None),
        "caption": (post_kit.get("caption") or None),
        "hashtags": [str(tag) for tag in hashtags if str(tag).strip()],
        "cover_text": (post_kit.get("cover_text") or None),
        "opening_visual": {
            "poster_url": poster_url or None,
            "poster_path": f"/api/media/posters/{generation_id}.jpg" if generation_id else None,
            "template_id": generation.get("template_id") or None,
            "template_version": generation.get("template_version"),
        },
        "audio": {
            "model": generation.get("model") or None,
            "model_id": generation.get("model_id") or None,
            "voice_direction": (project.get("voice_direction") or None),
            "sound_direction": (project.get("sound_direction") or None),
        },
        "context": {
            "angle_id": project.get("content_angle_id") or None,
            "angle_kind": angle_kind or None,
            "objective": project.get("objective") or None,
            "duration_seconds": generation.get("duration") or generation.get("requested_duration"),
            "segment_role": generation.get("segment_role") or None,
        },
    }


def summarize_video_verdicts(rows) -> dict:
    """
    Count a set of verdict rows and split their bundles by side.

    `rows` are {"verdict": "up"|"down", "bundle": {...}} in the caller's
    order (newest first). `ready` is the steering threshold: below
    MIN_VERDICTS_FOR_VERDICT_STEERING verdicts in total there is no
    pattern to teach, and every consumer of this summary stays silent.
    `shared` names what the worked bundles have in common — a trait only
    counts when EVERY worked bundle carries it, and only with 2+ worked
    bundles, where "shared" can mean anything at all.
    """
    up_bundles, down_bundles = [], []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        bundle = row.get("bundle")
        if not isinstance(bundle, dict):
            bundle = {}
        if row.get("verdict") == "up":
            up_bundles.append(bundle)
        elif row.get("verdict") == "down":
            down_bundles.append(bundle)
    shared = {"templates": [], "angle_kinds": [], "objectives": []}
    if len(up_bundles) >= 2:
        def _common(values):
            values = [v for v in values if v]
            if not values:
                return []
            first, rest = values[0], values[1:]
            return [first] if all(v == first for v in rest) else []

        shared = {
            "templates": _common(
                [(b.get("opening_visual") or {}).get("template_id") for b in up_bundles]),
            "angle_kinds": _common(
                [(b.get("context") or {}).get("angle_kind") for b in up_bundles]),
            "objectives": _common(
                [(b.get("context") or {}).get("objective") for b in up_bundles]),
        }
    total = len(up_bundles) + len(down_bundles)
    return {
        "total": total,
        "up": len(up_bundles),
        "down": len(down_bundles),
        "ready": total >= MIN_VERDICTS_FOR_VERDICT_STEERING,
        "up_bundles": up_bundles,
        "down_bundles": down_bundles,
        "shared": shared,
    }


def _verdict_bundle_line(bundle: dict) -> str:
    """One bundle as one prompt line: the words WITH their context."""
    bundle = bundle or {}
    visual = bundle.get("opening_visual") or {}
    context = bundle.get("context") or {}

    def _clip(value, limit):
        text = str(value or "").strip()
        return text if len(text) <= limit else text[:limit].rstrip() + "…"

    parts = []
    if bundle.get("hook_line"):
        parts.append(f"Hook: \"{_clip(bundle['hook_line'], 160)}\"")
    if bundle.get("script"):
        parts.append(f"Script: \"{_clip(bundle['script'], 260)}\"")
    if visual.get("template_id"):
        parts.append(f"Opening: template {visual['template_id']}")
    if context.get("angle_kind"):
        parts.append(f"Angle: {context['angle_kind']}")
    if context.get("objective"):
        parts.append(f"Goal: {context['objective']}")
    if bundle.get("caption"):
        parts.append(f"Caption: \"{_clip(bundle['caption'], 160)}\"")
    if bundle.get("hashtags"):
        parts.append("Hashtags: " + " ".join(str(t) for t in bundle["hashtags"][:6]))
    return "- " + " | ".join(parts) if parts else "- (no recorded material)"


def verdict_objective_evidence(rows) -> dict:
    """Whole-video verdicts tallied per objective, from the frozen bundles.

    `rows` are {"verdict": "up"|"down", "bundle": {...}} — the same rows
    summarize_video_verdicts counts. The objective a verdict speaks to
    is the one frozen in its bundle's context: the goal the video was
    made for when the founder judged it, so a later project edit never
    moves the count onto another goal. Counts only, in the same bucket
    shape the pickers already render — wins are up verdicts, flops are
    down; adoptions/posted/views stay zero because those axes belong
    to the behavior record, not to verdicts. Rows that cannot speak
    for a goal (no verdict, no bundle context, no objective) are
    skipped, never guessed at.
    """
    evidence: dict = {}
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        verdict = row.get("verdict")
        if verdict not in ("up", "down"):
            continue
        bundle = row.get("bundle")
        if not isinstance(bundle, dict):
            continue
        context = bundle.get("context")
        if not isinstance(context, dict):
            continue
        objective = str(context.get("objective") or "").strip()
        if not objective:
            continue
        bucket = evidence.setdefault(objective, {
            "wins": 0, "flops": 0, "adoptions": 0, "posted": 0, "views": 0})
        bucket["wins" if verdict == "up" else "flops"] += 1
    return evidence


def build_verdict_feedback_section(summary: dict) -> str:
    """
    The one feedback section generation prompts may receive, or "".

    Built only from whole-video verdict bundles (ADR 0124): the worked
    bundles' words and traits to lean toward, the didn't-work bundles' to
    steer away from, each presented as the whole video it was — words
    with their template and angle context, never as element scores.
    Silent below MIN_VERDICTS_FOR_VERDICT_STEERING verdicts in total:
    one or two calls would teach noise. Patterns firm up around 5–7
    verdicts, and the section says so, so the model leans rather than
    obeys.
    """
    summary = summary or {}
    if not summary.get("ready"):
        return ""
    lines = [
        f"FOUNDER VERDICTS ON WHOLE FINISHED VIDEOS ({summary.get('total', 0)} rated: "
        f"{summary.get('up', 0)} worked, {summary.get('down', 0)} didn't).",
        "Each verdict judges the video exactly as it went out — spoken words, "
        "opening visual, captions and hashtags together — so learn from each "
        "bundle as one unit, never from one element alone. Patterns firm up "
        "around 5–7 verdicts; treat this as a lean, not a law.",
    ]
    up = (summary.get("up_bundles") or [])[:VERDICT_PROMPT_BUNDLES_PER_SIDE]
    if up:
        lines.append("")
        lines.append("VIDEOS THAT WORKED — lean toward their words and shape:")
        lines.extend(_verdict_bundle_line(bundle) for bundle in up)
    down = (summary.get("down_bundles") or [])[:VERDICT_PROMPT_BUNDLES_PER_SIDE]
    if down:
        lines.append("")
        lines.append("VIDEOS THAT DIDN'T WORK — steer away from their words and shape:")
        lines.extend(_verdict_bundle_line(bundle) for bundle in down)
    return "\n".join(lines)
