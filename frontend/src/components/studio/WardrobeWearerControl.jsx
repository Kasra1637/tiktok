import { PersonStanding } from "lucide-react";
import { GroupLabel } from "../SectionCard";
import { PickSlider } from "./HookPicksControl";

/**
 * The wardrobe wearer pick (Kasra's order, Dec 8 2026), shared by
 * the two pages that carry a wardrobe pick — HookSnap's Place and
 * wardrobe card and Create's direction section — and by both
 * pages' presenter-photo step, where the same pick stands again
 * because the photo is chosen late, at render time.
 *
 * Two choices: the clothing in this project's videos is for a
 * woman, or for a man. The pick steers the wardrobe offers only —
 * the standing lists and the fresh options are that wearer's —
 * and nothing else: the voice does not follow it, the place does
 * not follow it, and no video-facing text names a gender (the
 * words live only in the offering seats; ADR 0089's neutrality
 * stands untouched).
 *
 * Unset is a real state, not a third stop: while no pick stands
 * the knob rests on the first stop with no stop reading as
 * picked and the name under the track reads "Not set" — the
 * voice pick's unpicked face (ADR 0361) — and the offers are
 * exactly the ones every project has always had. The control is
 * presentational like its neighbours: the page owns the stored
 * value and the write; a change rides the project's own draft
 * save, and the server clears the wardrobe pick in that same
 * save, so an outfit chosen under the other setting can never
 * reach filming.
 */
const OPTIONS = [
  { value: "woman", label: "Woman" },
  { value: "man", label: "Man" },
];

export default function WardrobeWearerControl({
  value = "",
  onChange,
  disabled = false,
  testId = "wardrobe-wearer",
}) {
  const current = OPTIONS.some((option) => option.value === value) ? value : "";
  return (
    <div className="space-y-2" data-testid={testId} data-value={current}>
      <GroupLabel icon={PersonStanding}>Clothing for</GroupLabel>
      <PickSlider
        options={OPTIONS}
        current={current}
        restValue="woman"
        restLabel="Not set"
        onChange={onChange}
        disabled={disabled}
        testId={testId}
        ariaLabel="Clothing for"
      />
    </div>
  );
}
