import { useEffect, useRef, useState } from "react";
import { GroupLabel } from "../SectionCard";
import { PickDropDown } from "./PickSelect";
import { PickInfoHint } from "./HookPicksControl";
import RefreshIconButton from "./RefreshIconButton";

/**
 * One profile-aware set of option buttons for a direction field (the
 * section sits on the Audience & template step since ADR 0220; this
 * file keeps the name it shares with the plan-phase narration below).
 *
 * The options come from the profile's category group (no free typing), and
 * picking only fills the draft — saving still validates like any edit
 * and the strategy still needs a rebuild, exactly as with typed notes.
 *
 * The label stands as a plain bold span unless the caller passes
 * `labelIcon`, in which case it wears the shared GroupLabel face —
 * the uppercase eyebrow with the icon at its left (ADR 0362:
 * Create's direction section unifies its four group headings on
 * that face; ADR 0364: HookSnap's card passes its icons too, so
 * both pages' Location and Wardrobe wear the face). The "New
 * options" action sits beside the label either way — since
 * Dec 9 2026 (Kasra's order) as the shared refresh icon
 * button, its name in the button's label, no words on its face.
 */
// Kasra's cap (ADR 0332): a direction button's text never runs
// past 25 characters, so the row stays a row of buttons instead
// of a wall of prose. The full option still applies underneath —
// The button label stays inside Kasra's 25 characters
// (ADR 0332), shortened the safe way (ADR 0337, his ruling,
// Nov 25 2026): the old trim backed off to the last whole word
// and still amputated phrases mid-thought on his screen —
// "Calm living room with a", "Balcony with a simple". A
// shortened label must still read as a complete phrase with
// its spelling, meaning and grammar intact, so the trim cuts
// at a word boundary and then drops any trailing word still
// waiting for the rest of its phrase: articles, prepositions
// and conjunctions, and an article + describing word whose
// noun was cut away. The pick stores the whole string; only
// the button's text is shortened, and it never wears dots.
const DIRECTION_BUTTON_MAX = 25;
const DANGLING_END_WORDS = new Set([
  "a", "an", "the", "with", "in", "on", "at", "by", "of", "for",
  "to", "and", "or", "but", "beside", "near", "under", "over",
  "from", "into", "onto", "behind", "between", "against",
]);
function directionButtonLabel(option) {
  const text = String(option);
  if (text.length <= DIRECTION_BUTTON_MAX) return text;
  const cut = text.slice(0, DIRECTION_BUTTON_MAX);
  const lastSpace = cut.lastIndexOf(" ");
  const words = (lastSpace > 0 ? cut.slice(0, lastSpace) : cut).trimEnd().split(/\s+/);
  while (words.length > 1) {
    const last = words[words.length - 1].toLowerCase();
    if (DANGLING_END_WORDS.has(last)) {
      words.pop();
      continue;
    }
    const prev = (words[words.length - 2] || "").toLowerCase();
    if (prev === "a" || prev === "an" || prev === "the") {
      words.splice(words.length - 2, 2);
      continue;
    }
    break;
  }
  return words.join(" ");
}

export function DirectionSelect({
  id,
  testId,
  label,
  labelIcon = null,
  value,
  onPick,
  options,
  // Per-option label overrides (HookSnap's Location, Nov 30
  // 2026): the picked place's label carries the Moment's
  // qualifier ("Balcony chair at night"), a composition the
  // 25-character direction trim must not cut. Only the picked
  // option's label is ever overridden; hosts that pass nothing
  // render exactly as before.
  optionLabels = null,
  placeholder,
  disabled,
  // Fresh-list generation for this field alone. When provided, the
  // "New options" action beside the label spends one text model call
  // for three new options grounded in the profile and the selected
  // angle — the static category list repeats itself across videos, and
  // a founder who has seen all three has nowhere else to go.
  // { onRefresh, refreshing, refreshTestId }. The action's face is
  // the shared RefreshIconButton (Dec 9 2026): the cycling icon
  // alone, named "New <field> options" in its accessible label.
  refresh = null,
  // The slider form (Kasra's order, Nov 27 2026): the standing
  // picks stand as the unified slider's stops instead of buttons
  // — first on HookSnap's surface, then on Create's too, when
  // the unified toggle spread app-wide. On a slider surface the
  // slider is the control through the whole New options flow
  // (Kasra's order, Nov 28 2026, superseding the reveal-to-pills
  // design this comment used to state): the press never swaps
  // the face to the pill row — the fresh set that lands becomes
  // the slider's stops under the standing rule below.
  // The toggle sweep (Kasra's order, Dec 11 2026, built
  // Dec 12 2026) retires the pill form on the remaining hosts
  // too: every host now wears the one drop-down button, and
  // `asSlider` is accepted and ignored — the reveal survives
  // only as the menu's set: a press of New options still earns
  // the full set, which the menu then carries whole.
  asSlider = false,
  // The pick's explanation (Kasra's order, Dec 12 2026; the
  // seat moved Dec 14 2026, Kasra's order): the host names
  // what this pick means in one or two short lines, and the
  // words live behind the eye beside the title — on hover,
  // focus or tap — never standing under the drop-down.
  info,
}) {
  // The options stand side by side wearing the resolution
  // treatment (ADR 0331): the shared Button in a thumb-pair row,
  // brand and thumb-selected on the pick, exactly as the render
  // panels' 480p / 768p row stands — spaced by the row's gap,
  // never stuck together.
  //
  // THREE picks stand by default (Kasra's universal three
  // cap, Dec 11 2026, superseding the four of Nov 27 2026 —
  // every pick in the app shows at most three options at a
  // time, so choosing stays easy and no container ever needs
  // a scroller or a taller page). The rest of the set stands
  // only once the founder presses "New options": on a pill host
  // the press reveals the set in place, and the refreshed set
  // that lands in answer stays revealed; on a slider host the
  // press changes no face — the refreshed set simply becomes
  // the slider's stops (Nov 28 2026). A set that arrives any
  // other way — a profile or camera change re-reads the lists —
  // starts collapsed at three again. The last-seat rule
  // survives at the narrower width: a saved pick outside the
  // standing three takes the THIRD seat beside the first two
  // options, so what applies is always on a lit button and
  // never hides behind the reveal.
  const all = options || [];
  const [revealed, setRevealed] = useState(false);
  const revealEarnedRef = useRef(false);
  const optionsSeenRef = useRef(options);
  useEffect(() => {
    if (optionsSeenRef.current !== options) {
      optionsSeenRef.current = options;
      if (!revealEarnedRef.current) setRevealed(false);
      revealEarnedRef.current = false;
    }
  }, [options]);
  const wasRefreshingRef = useRef(false);
  useEffect(() => {
    // A refresh that fails lands no new set: its press must not
    // keep a later, unrelated set revealed. Once the flight
    // settles, the earned reveal is spent — the options effect
    // above has already honored it if a set landed with it.
    if (wasRefreshingRef.current && !refresh?.refreshing) {
      revealEarnedRef.current = false;
    }
    wasRefreshingRef.current = Boolean(refresh?.refreshing);
  }, [refresh?.refreshing]);
  // The reveal (earned by the New options press above) widens
  // the menu's set from the standing three to the whole list;
  // the face itself never flips — it is the one drop-down
  // button in every state (the toggle sweep, Dec 12 2026).
  const reveal = revealed;
  let shown = reveal ? all : all.slice(0, 3);
  if (!reveal && value && all.includes(value) && !shown.includes(value)) {
    shown = [...all.slice(0, 2), value];
  }
  return (
    <div className="space-y-2">
      <div className="flex items-center gap-2 pick-head">
        {labelIcon ? (
          <GroupLabel icon={labelIcon} id={`${id}-label`}>{label}</GroupLabel>
        ) : (
          <span id={`${id}-label`} className="text-sm font-semibold">{label}</span>
        )}
        {info ? (
          <PickInfoHint label={label} text={info} testId={`${testId}-info`} />
        ) : null}
        {refresh && (
          <RefreshIconButton
            label={`New ${label} options`}
            testId={refresh.refreshTestId}
            refreshing={refresh.refreshing}
            disabled={disabled}
            onClick={() => {
              revealEarnedRef.current = true;
              setRevealed(true);
              refresh.onRefresh();
            }}
          />
        )}
      </div>
      {options ? (
        // The unified selection design (Dec 11 2026), completed
        // by the toggle sweep (Dec 12 2026): on every host the
        // pick is ONE drop-down button — the standing set waits
        // inside its menu (three options at a time under
        // Kasra's universal three cap, Dec 11 2026 — the set
        // the pill row would stand, no more, widened to the
        // whole set once a New options press earns the reveal),
        // the button shows the standing pick's label, or the
        // first option's while none stands, and the refresh
        // beside the label still re-deals the set the menu
        // carries. The pill row this seat also wore is gone.
        <PickDropDown
          options={shown.map((option) => ({ value: option, label: optionLabels?.[option] ?? directionButtonLabel(option) }))}
          current={value || ""}
          restValue={shown[0]}
          restLabel={value ? (optionLabels?.[value] ?? directionButtonLabel(value)) : undefined}
          onChange={onPick}
          disabled={disabled}
          testId={testId}
          ariaLabel={label}
        />
      ) : (
        <div data-testid={testId} data-value={value || ""}>
          <span className="text-sm text-muted-foreground">Loading options…</span>
        </div>
      )}
    </div>
  );
}

/**
 * The Moment pick's options, from the profile detail read (Kasra's
 * own idea, Nov 30 2026): the app's own recorded usage moments
 * ("When the app is reached for"), in the profile's order — the
 * mirror of `profile_moment_options` in ai_service.py. A moment
 * is a complete situation by construction, so no completeness
 * filter applies (the Focus lines' bar is for outcome lines):
 * the derivation only normalizes spacing, drops blanks and exact
 * repeats, and caps the standing set at three (Kasra's universal
 * three cap, Dec 11 2026) — the rest wait for the refresh, like
 * the other picks'.
 */
export function profileMomentOptions(profile) {
  const raw = profile?.usage_moments;
  const entries = Array.isArray(raw) ? raw : raw ? [raw] : [];
  const options = [];
  const seen = new Set();
  for (const entry of entries) {
    const line = String(entry || "").split(/\s+/).join(" ").trim();
    if (line && !seen.has(line)) {
      seen.add(line);
      options.push(line);
    }
  }
  return options.slice(0, 3);
}

/**
 * The Location–Moment sync's label half (Kasra's orders, Nov 30
 * 2026): the mirror of `moment_location_qualifier` /
 * `qualify_location` in ai_service.py. The picked Moment's own
 * time/situation phrase rides on the picked place's label —
 * "Balcony chair" under "In bed at night…" reads "Balcony chair
 * at night" — so the label the founder sees is the resolved
 * location the render states. A moment with no clear
 * time/situation leaves the place plain. The backend resolver
 * computes the same composition for generation and the render;
 * this mirror exists so the page can show it before either runs.
 */
const MOMENT_QUALIFIER_PATTERNS = [
  [/\bat night\b/, "at night"],
  [/\btonight\b/, "tonight"],
  [/\bin the morning\b/, "in the morning"],
  [/\bmorning\b/, "in the morning"],
  [/\bin the evening\b/, "in the evening"],
  [/\bevening\b/, "in the evening"],
  [/\bafternoon\b/, "in the afternoon"],
  [/\bat midnight\b/, "at midnight"],
  [/\bat lunch\b/, "at lunch"],
  [/\bafter (?:lunch|dinner|breakfast|work|school)\b/, null],
  [/\bbefore (?:bed|sleep|work|school|lunch|dinner|breakfast)\b/, null],
];
export function momentLocationQualifier(moment) {
  const text = String(moment || "").split(/\s+/).join(" ").trim().toLowerCase();
  if (!text) return "";
  for (const [pattern, phrase] of MOMENT_QUALIFIER_PATTERNS) {
    const match = text.match(pattern);
    if (match) return phrase !== null ? phrase : match[0];
  }
  return "";
}
export function qualifyLocationLabel(place, moment) {
  const text = String(place || "").split(/\s+/).join(" ").trim();
  if (!text) return "";
  const qualifier = momentLocationQualifier(moment);
  if (!qualifier || text.toLowerCase().includes(qualifier)) return text;
  return `${text} ${qualifier}`;
}

/**
 * The place the Moment itself NAMES (Kasra's order, Dec 8 2026):
 * the mirror of `moment_named_place` in ai_service.py. A closed
 * set of concrete place nouns, each read only inside a locative
 * frame — in / at / on, an optional article or possessive, then
 * the noun ("in the kitchen", "at my desk", "on the train",
 * "in bed"). Abstract phrases name no place ("in my head",
 * "in a loop", "in this feeling"), an implication is not a
 * naming, and a time anchor is not a frame ("before bed" is
 * the qualifier's phrase, its bed a time). Compounds stand
 * first so a tie at the same word goes to the fuller place;
 * across the text the FIRST place named wins. The label is the
 * bare place, keeping the Moment's own word for it. When this
 * returns a place, that place is the scene's place whatever
 * the Location pick says — the backend resolver resolves the
 * same way — and HookSnap's Location row names it instead of
 * the pick the render will not use.
 */
const MOMENT_PLACE_FRAME =
  /\b(?:in|at|on)(?:\s+(?:the|a|an|my|this|that|our|his|her|their))?\s+/;
const MOMENT_PLACE_NOUNS = [
  ["living room", "Living room"],
  ["dining room", "Dining room"],
  ["kitchen table", "Kitchen table"],
  ["bus stop", "Bus stop"],
  ["kitchen", "Kitchen"],
  ["desk", "Desk"],
  ["train", "Train"],
  ["bed", "Bed"],
  ["couch", "Couch"],
  ["sofa", "Sofa"],
  ["park", "Park"],
  ["shower", "Shower"],
  ["bathroom", "Bathroom"],
  ["bedroom", "Bedroom"],
  ["office", "Office"],
  ["gym", "Gym"],
  ["car", "Car"],
  ["bus", "Bus"],
  ["garden", "Garden"],
  ["street", "Street"],
  ["balcony", "Balcony"],
];
const MOMENT_PLACE_PATTERNS = MOMENT_PLACE_NOUNS.map(([noun, label]) => [
  new RegExp(
    MOMENT_PLACE_FRAME.source + noun.replace(/ /g, "\\s+") + "\\b"),
  label,
]);
export function momentNamedPlace(moment) {
  const text = String(moment || "").split(/\s+/).join(" ").trim().toLowerCase();
  if (!text) return "";
  let best = null;
  MOMENT_PLACE_PATTERNS.forEach(([pattern, label], index) => {
    const match = text.match(pattern);
    if (match && (!best || match.index < best.index
      || (match.index === best.index && index < best.order))) {
      best = { index: match.index, order: index, label };
    }
  });
  return best ? best.label : "";
}

/**
 * The Moment pick (Kasra's own idea, Nov 30 2026): HookSnap's own
 * pick beside Location — the exact situation a potential user is
 * in when they reach for the app, one of the profile's recorded
 * usage moments. It stands in the direction section's pattern —
 * the GroupLabel heading with its icon, the "New options" link
 * beside it, the one selection button under it (the unified
 * PickSlider until Dec 11 2026, the unified drop-down since,
 * under the unified selection design) — with ONE
 * deliberate difference from DirectionSelect above: a moment is
 * a complete situation line, so its stops carry the FULL line
 * (the Focus pick's pattern for line-length picks), never the
 * 25-character direction-label trim — a shortened situation is a
 * different situation. The standing stops cap at three (Kasra's
 * universal three cap, Dec 11 2026), and a saved pick outside
 * the three takes the third seat beside the first two, exactly
 * as the direction sliders rule. The pick is slider-only. It
 * stood on HookSnap alone until Dec 4 2026, when Kasra ordered
 * it onto Create's direction row too — the same component, the
 * same face, on both surfaces.
 */
// The Moment pick's explanation (Kasra's words, Dec 12 2026),
// carried in the hint beside the title since Dec 14 2026
// (Kasra's order): the eye the other picks wear, on demand
// only — the standing line that stood under this toggle
// since Dec 12 2026 is removed, the words unchanged.
const MOMENT_INFO =
  "The situation the viewer is in when they reach for the app — the hook speaks to that moment.";

export function MomentSelect({
  id,
  testId,
  label,
  labelIcon = null,
  value,
  onPick,
  options,
  disabled,
  // Fresh-list generation for this pick alone, the direction
  // picks' shape: { onRefresh, refreshing, refreshTestId }. The
  // press spends one text model call for three new moments
  // grounded in the profile; the fresh set becomes the slider's
  // stops and the face never changes.
  refresh = null,
}) {
  const all = options || [];
  let shown = all.slice(0, 3);
  if (value && all.includes(value) && !shown.includes(value)) {
    shown = [...all.slice(0, 2), value];
  }
  return (
    <div className="space-y-2">
      <div className="flex items-center gap-2 pick-head">
        {labelIcon ? (
          <GroupLabel icon={labelIcon} id={`${id}-label`}>{label}</GroupLabel>
        ) : (
          <span id={`${id}-label`} className="text-sm font-semibold">{label}</span>
        )}
        <PickInfoHint label={label} text={MOMENT_INFO} testId={`${testId}-info`} />
        {refresh && (
          <RefreshIconButton
            label={`New ${label} options`}
            testId={refresh.refreshTestId}
            refreshing={refresh.refreshing}
            disabled={disabled}
            onClick={() => refresh.onRefresh()}
          />
        )}
      </div>
      {!options ? (
        <div data-testid={testId} data-value={value || ""}>
          <span className="text-sm text-muted-foreground">Loading options…</span>
        </div>
      ) : shown.length > 0 ? (
        // The unified selection design (Dec 11 2026): one
        // drop-down button, the moments as full lines inside
        // its menu — the standing set the derivation deals,
        // three at a time under Kasra's universal three cap
        // (Dec 11 2026), the current pick holding the last
        // seat when the set does not carry it.
        <PickDropDown
          options={shown.map((option) => ({ value: option, label: option }))}
          current={value || ""}
          restValue={shown[0]}
          restLabel={value || undefined}
          onChange={onPick}
          disabled={disabled}
          testId={testId}
          ariaLabel={label}
        />
      ) : (
        <div data-testid={testId} data-value={value || ""} />
      )}
    </div>
  );
}

/**
 * The plan writes in one call with no observable intermediate stages, and
 * the Review step now carries the wait on the progress button itself
 * ("Generating your plan" with a looping sweep) instead of a phase line
 * cycling invented stage names. The export keeps the name the page imports
 * so the panel wiring does not churn; it renders nothing — the button is
 * the only narrator while the plan writes.
 */
export function PlanPhaseLine() {
  return null;
}
