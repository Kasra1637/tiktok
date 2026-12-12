import { Zap } from "lucide-react";
import { GroupLabel } from "../SectionCard";
import { PickInfoHint } from "./HookPicksControl";
import { PickDropDown } from "./PickSelect";

/**
 * The Energy pick (Kasra's order, Dec 9 2026), shared by the two
 * pages that carry the direction picks — HookSnap's Place and
 * wardrobe card and Create's direction section — standing in the
 * same row as Voice, Moment, Wardrobe, Result, Shape and Opening.
 *
 * Three stops: Steady (natural and grounded, small true
 * movements, a real-person delivery), Lively (alive and
 * animated, more expression and movement, delivery varying in
 * pace — grounded and serious when the topic is serious, never
 * flat, never constant full hype) and Bold (full force, big
 * reactions, strong movement, urgent delivery). The pick steers
 * the character's whole performance in the filming instructions
 * — voice delivery and movement together; in a silent video it
 * steers face, hands and body only, the mouth staying closed.
 *
 * The pick RESTS ON LIVELY, the middle stop — a deliberate
 * exception to the standing left-stop default, ordered by Kasra
 * the same day: Lively's definition is the level the research
 * behind the pick points at, so an unset project resolves to it
 * on read (the server serves the resolved value) and the knob
 * stands there. There is no unset face: the value the page
 * hands this control is already resolved, so a stop always
 * reads as picked. The control is presentational like its
 * neighbours: the page owns the stored value and the write,
 * which rides the project's own draft save.
 *
 * Kasra's one line for the pick — how alive she is on screen,
 * in her voice, face, hands, and body — lives in the hint
 * beside the title (the eye the other picks wear), on demand
 * only: no explainer sentence stands under any toggle (his
 * Nov 27 2026 rule, the hint seat his Nov 28 2026 ruling).
 * The line stood under this pick for its first hours on
 * Dec 9 2026, ordered with the pick itself; the same day
 * Kasra ordered it into the hint seat like every other
 * pick's, the words moving unchanged.
 */

// Kasra's exact words for what the pick steers (Dec 9 2026),
// carried in the hint beside the title.
const ENERGY_INFO =
  "How alive she is on screen, in her voice, face, hands, and body.";

const OPTIONS = [
  { value: "steady", label: "Steady" },
  { value: "lively", label: "Lively" },
  { value: "bold", label: "Bold" },
];

export default function EnergyControl({
  value = "lively",
  onChange,
  disabled = false,
  testId = "energy",
}) {
  const current = OPTIONS.some((option) => option.value === value) ? value : "lively";
  return (
    <div className="space-y-2">
      <div className="flex items-center gap-1.5 pick-head">
        <GroupLabel icon={Zap}>Energy</GroupLabel>
        <PickInfoHint label="Energy" text={ENERGY_INFO} testId={`${testId}-info`} />
      </div>
      {/* The unified selection design (Dec 11 2026): the pick
          is one drop-down button like every pick in its row —
          the slider it wore since Dec 9 is gone. */}
      <PickDropDown
        options={OPTIONS}
        current={current}
        restValue="lively"
        onChange={onChange}
        disabled={disabled}
        testId={testId}
        ariaLabel="Energy"
      />
    </div>
  );
}
