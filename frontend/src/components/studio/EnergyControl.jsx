import { Zap } from "lucide-react";
import { GroupLabel } from "../SectionCard";
import { PickSlider } from "./HookPicksControl";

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
 * One short line stands under this pick — Kasra's words for it,
 * ordered with the pick itself: how alive she is on screen, in
 * her voice, face, hands, and body. It is this pick's own line,
 * not a return of the per-stop explainers removed on Nov 27
 * 2026: no other toggle carries one.
 */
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
    <div className="space-y-2" data-testid={testId} data-value={current}>
      <GroupLabel icon={Zap}>Energy</GroupLabel>
      <PickSlider
        options={OPTIONS}
        current={current}
        restValue="lively"
        onChange={onChange}
        disabled={disabled}
        testId={testId}
        ariaLabel="Energy"
      />
      <p className="text-sm text-muted-foreground">
        How alive she is on screen, in her voice, face, hands, and body.
      </p>
    </div>
  );
}
