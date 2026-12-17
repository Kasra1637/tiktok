// The hook line's birth selection (Kasra's order, Dec 11 2026).
//
// The generation seats stamp the project with the steering picks
// they consumed (the row's hook_birth_picks, served parsed). The
// pages compare their live picks against that stamp to decide
// whether the standing line is stale for the current selection:
// a live pick that differs from the stamp raises the freshness
// Generate button beside the line; matching picks hide it. The
// comparison heals both sides the way generation heals them —
// an opening stored outside its standing set reads as
// the set's first pick — so an untouched project never reads
// stale over a heal, and a pick changed and changed back hides
// the button again.
//
// `scope` names the keys a surface steers its line with:
// HookSnap compares every recorded pick ("hook"); Create's
// plan-born line compares the picks the plan consumed — the
// Opening Tools alone ("plan"). (Both scopes compared the
// shape too until Dec 16 2026: the shape is the app's
// resolution now, derived from the compared picks themselves,
// so it can never differ while they match — and a stamp from
// the picking era, whose recorded shape was the founder's
// pick, must not read every line born under it stale
// forever.)

const OPENING_PICKS = ["action", "feeling", "reaction"];
const TOOL_KEYS = ["belief", "cost", "charges", "frame"];

function healedOpening(value) {
  const pick = String(value || "").trim().toLowerCase();
  return OPENING_PICKS.includes(pick) ? pick : OPENING_PICKS[0];
}

function sameTools(a, b) {
  const left = a || {};
  const right = b || {};
  return TOOL_KEYS.every((key) => Boolean(left[key]) === Boolean(right[key]));
}

// live: { hook_focus, hook_opening, hook_moment,
//         tools: { belief, cost, charges, frame } } — the page's
// current picks in the stamp's shape. stamp: the served
// hook_birth_picks object. Returns true when every compared
// pick matches; a missing stamp never matches (callers only
// ask while a stamp stands).
export function hookPicksMatchStamp(live, stamp, scope = "hook") {
  if (!live || !stamp) return false;
  if (!sameTools(live.tools, stamp.tools)) return false;
  if (scope === "plan") return true;
  if (String(live.hook_focus || "") !== String(stamp.hook_focus || "")) {
    return false;
  }
  if (healedOpening(live.hook_opening) !== healedOpening(stamp.hook_opening)) {
    return false;
  }
  if (String(live.hook_moment || "") !== String(stamp.hook_moment || "")) {
    return false;
  }
  return true;
}
