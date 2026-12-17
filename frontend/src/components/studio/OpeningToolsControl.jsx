import { useEffect, useRef, useState } from "react";
import { Check, ChevronDown, Wrench } from "lucide-react";
import { GroupLabel } from "../SectionCard";
import { PickInfoHint } from "./HookPicksControl";

/**
 * The Opening Tools (Kasra's order, Dec 10 2026): one row in
 * the hook area on both pages that carry hook picks — HookSnap
 * and Create — holding four add-only on/off tools from the
 * hooks research: Belief-breaking hook, Cost-first opening,
 * Charged middle beats and First-frame match. A tool steers
 * nothing while off; turning one on steers only the writing
 * it names (the backend reads the stored picks beside
 * hook_opening / hook_focus — and, since Dec 16 2026, the
 * hook's shape is resolved from those picks, the tools among
 * them). The start every
 * tool rested off (Dec 10 2026) was superseded on Dec 12 2026
 * (Kasra's order): a fresh project is born with Cost-first
 * opening and First-frame match standing on — the create
 * paths write them — and this control simply renders the
 * stored set the page hands it, exactly as before.
 *
 * HookSnap carries three of the four: Charged middle beats
 * has no seat there, because HookSnap has no script middle to
 * charge — the page passes showCharges={false}. Create
 * carries all four.
 *
 * Belief-breaking hook and Cost-first opening are LINKED:
 * both claim the hook's first clause, and one short line
 * cannot lead with both, so turning one on turns the other
 * off — the link lives in nextOpeningTools below, the one
 * place both pages share — and while either stands on, the
 * hint beside the title says why, so the pair can never be
 * picked by accident. The other two tools stand free.
 *
 * The face is the unified selection design (Kasra's order,
 * Dec 11 2026, approved from his mock): ONE button in the
 * shared selection face, showing the row's state — "None
 * on", the one tool's name, or the count standing on — with
 * the chevron at its right edge, opening on tap. A
 * multi-toggle cannot be a single-choice drop-down, so the
 * button opens a panel holding the four tools as toggle
 * rows (the closest single-button open-on-tap face; the
 * deviation from a pure drop-down is the panel's alone).
 * A flip names itself only on the button's summary face —
 * the shared info line that once named the tool just
 * flipped (under the row in the row form, the control's
 * own line standing alone) is removed whole by Kasra's
 * order of Dec 12 2026: all the information belongs to
 * its designated UI and toggle, not sitting outside
 * anywhere else. Same labels, same per-tool testids,
 * all-off allowed; nextOpeningTools is untouched. The
 * face this replaces: a vertical stack of switches
 * (Dec 10), then one row of toggle pills (earlier
 * the same Dec 11 round).
 *
 * The control is presentational like its neighbours: the
 * page owns the stored values and the writes, which ride the
 * project's own draft save, one field per changed tool.
 *
 * The row form (Kasra's order, Dec 11 2026, from his live
 * screenshots): the tools no longer stand alone above the
 * picks — with `inRow` the control stands as one column of
 * the hook picks row itself (HookSnap's row of Result,
 * Shape, Opening and Opening Tools; Create's row of Shape
 * and Opening Tools), so the two containers read as one
 * unified design. The head wears the row's one fixed head
 * height. The button, the panel, the tools and the link
 * are otherwise untouched.
 */
export const OPENING_TOOL_OPTIONS = [
  { key: "belief", label: "Belief-breaking hook" },
  { key: "cost", label: "Cost-first opening" },
  { key: "charges", label: "Charged middle beats" },
  { key: "frame", label: "First-frame match" },
];

const TOOLS_INFO =
  "Extra ways to open the video. Each one steers the writing only while it is on.";

// The leads' link, in the hint's own words (Dec 14 2026,
// Kasra's order): while a lead tool stands on, the hint
// beside the title carries this line after the overview —
// the standing link note that stood under the row is
// removed, and the standing explanation note under the
// toggle went with it; both live behind the eye alone.
const TOOLS_LINK =
  "Belief-breaking hook and Cost-first opening both lead the hook, so only one can be on at a time.";

/**
 * The next tools set after one toggle flips — the 1–3 link
 * applied: a lead tool turning on turns the other lead off;
 * turning one off, and flipping either free tool, leaves
 * every other tool exactly as it stands.
 */
export function nextOpeningTools(tools, key, on) {
  const next = {
    belief: false, cost: false, charges: false, frame: false,
    ...(tools || {}),
  };
  next[key] = Boolean(on);
  if (on && key === "belief") next.cost = false;
  if (on && key === "cost") next.belief = false;
  return next;
}

export default function OpeningToolsControl({
  tools,
  onChange,
  showCharges = true,
  disabled = false,
  testId = "opening-tools",
  inRow = false,
}) {
  const current = {
    belief: false, cost: false, charges: false, frame: false,
    ...(tools || {}),
  };
  const options = OPENING_TOOL_OPTIONS.filter(
    (option) => showCharges || option.key !== "charges"
  );
  const aLeadStands = current.belief || current.cost;
  const standing = options.filter((option) => current[option.key]);
  const summary = standing.length === 0
    ? "None on"
    : standing.length === 1
      ? standing[0].label
      : `${standing.length} tools on`;
  const [open, setOpen] = useState(false);
  const wrapRef = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    const onPointerDown = (event) => {
      if (wrapRef.current && !wrapRef.current.contains(event.target)) {
        setOpen(false);
      }
    };
    const onKey = (event) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open ]);
  const flip = (option) => {
    const on = !current[option.key];
    onChange?.(nextOpeningTools(current, option.key, on));
    // A flip writes no text anywhere (Kasra's order,
    // Dec 12 2026): the button's summary face names what
    // stands, and that is the flip's whole report.
  };
  return (
    <div className="space-y-2" data-testid={testId}>
      <div className={`flex items-center gap-1.5${inRow ? " pick-head" : ""}`}>
        <GroupLabel icon={Wrench}>Opening Tools</GroupLabel>
        <PickInfoHint
          label="Opening Tools"
          text={aLeadStands ? `${TOOLS_INFO} ${TOOLS_LINK}` : TOOLS_INFO}
          testId={`${testId}-info`}
        />
      </div>
      <div className="pick-select" ref={wrapRef}>
        <button
          type="button"
          disabled={disabled}
          data-testid={`${testId}-button`}
          aria-label="Opening Tools"
          aria-haspopup="true"
          aria-expanded={open}
          className="pick-select-button focus-ring"
          onClick={() => setOpen((value) => !value)}
        >
          <span className="pick-select-label">{summary}</span>
          <ChevronDown
            aria-hidden="true"
            className={`h-4 w-4 shrink-0 ${open ? "rotate-180" : ""}`}
          />
        </button>
        {open && (
          <div
            className="pick-select-menu"
            role="group"
            aria-label="Opening Tools"
            data-testid={`${testId}-menu`}
            style={{ width: "100%" }}
          >
            {options.map((option) => {
              const on = Boolean(current[option.key]);
              return (
                <button
                  key={option.key}
                  type="button"
                  aria-pressed={on}
                  data-testid={`${testId}-${option.key}`}
                  className={`pick-select-option ${on ? "pick-select-option-picked" : ""}`}
                  disabled={disabled}
                  onClick={() => flip(option)}
                >
                  <span className="pick-select-check" aria-hidden="true">
                    {on && <Check className="h-4 w-4" />}
                  </span>
                  <span>{option.label}</span>
                </button>
              );
            })}
          </div>
        )}
      </div>
      {/* No line stands under the button (Kasra's order,
          Dec 14 2026): the explanation and the leads' link
          both live behind the eye beside the title — the link
          in the hint's text while a lead tool stands on, the
          rule it always kept. */}
    </div>
  );
}
