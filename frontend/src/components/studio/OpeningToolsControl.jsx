import { Wrench } from "lucide-react";
import { GroupLabel } from "../SectionCard";
import { PickInfoHint } from "./HookPicksControl";
import { Switch } from "../ui/switch";

/**
 * The Opening Tools (Kasra's order, Dec 10 2026): one row in
 * the hook area on both pages that carry hook picks — HookSnap
 * and Create — holding four add-only on/off tools from the
 * hooks research: Belief-breaking hook, Cost-first opening,
 * Charged middle beats and First-frame match. Every tool is
 * OFF by default and steers nothing while off; turning one on
 * steers only the writing it names (the backend reads the
 * stored picks beside hook_shape / hook_opening / hook_focus).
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
 * note under the row says why, so the pair can never be
 * picked by accident. The other two tools stand free.
 *
 * The control is presentational like its neighbours: the
 * page owns the stored values and the writes, which ride the
 * project's own draft save, one field per changed tool.
 */
export const OPENING_TOOL_OPTIONS = [
  { key: "belief", label: "Belief-breaking hook" },
  { key: "cost", label: "Cost-first opening" },
  { key: "charges", label: "Charged middle beats" },
  { key: "frame", label: "First-frame match" },
];

const TOOLS_INFO =
  "Extra ways to open the video. Each one steers the writing only while it is on.";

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
}) {
  const current = {
    belief: false, cost: false, charges: false, frame: false,
    ...(tools || {}),
  };
  const options = OPENING_TOOL_OPTIONS.filter(
    (option) => showCharges || option.key !== "charges"
  );
  const aLeadStands = current.belief || current.cost;
  return (
    <div className="space-y-2" data-testid={testId}>
      <div className="flex items-center gap-1.5">
        <GroupLabel icon={Wrench}>Opening Tools</GroupLabel>
        <PickInfoHint label="Opening Tools" text={TOOLS_INFO} testId={`${testId}-info`} />
      </div>
      <div className="space-y-2">
        {options.map((option) => (
          <label
            key={option.key}
            className="flex items-center gap-2 text-sm text-foreground"
          >
            <Switch
              data-testid={`${testId}-${option.key}`}
              checked={Boolean(current[option.key])}
              onCheckedChange={(next) =>
                onChange?.(nextOpeningTools(current, option.key, next))
              }
              disabled={disabled}
              aria-label={option.label}
            />
            <span>{option.label}</span>
          </label>
        ))}
      </div>
      {aLeadStands ? (
        <p
          className="text-xs text-muted-foreground"
          data-testid={`${testId}-link-note`}
        >
          Belief-breaking hook and Cost-first opening both lead the
          hook, so only one can be on at a time.
        </p>
      ) : null}
    </div>
  );
}
