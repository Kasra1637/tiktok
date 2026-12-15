import { PersonStanding } from "lucide-react";
import { GroupLabel } from "../SectionCard";
import { PickDropDown } from "./PickSelect";
import { PickInfoHint } from "./HookPicksControl";

/**
 * The wardrobe wearer pick (Kasra's order, Dec 8 2026; the
 * seat and the face re-scoped Dec 9 2026, Kasra's order,
 * superseding the two-seat half of the Dec 8 order and the
 * Dec 9 "keep both seats" tap that followed it): who wears
 * the clothes — a woman or a man — is picked in ONE seat,
 * the wardrobe section itself, above the clothing options,
 * on both pages that carry a wardrobe pick (HookSnap's
 * Place and wardrobe card and Create's direction section).
 * The presenter-photo step carries no seat any more: the
 * Dec 8 reasoning (the photo is chosen late, so the pick
 * must be changeable there too) gave way to Kasra's call
 * that one pick standing in two places reads as two picks.
 *
 * The face is the unified selection design (Kasra's order,
 * Dec 11 2026, approved from his mock): ONE drop-down
 * button showing only the current pick with a small
 * chevron at its right edge, opening its two-option list
 * on tap — the face every list pick in the Hook container
 * and Place and Wardrobe wears, replacing first the flip
 * button (Dec 9) and then the unified slider this round
 * opened with. The unset state carries over whole: the
 * button reads "Not set" until a pick stands, no option
 * reads as chosen, and nothing ever writes the unset
 * state back — a tap picks Woman or Man, and once made,
 * the pick always stands on one of the two.
 *
 * Two choices steer the wardrobe offers only — the standing
 * lists and the fresh options are that wearer's — and
 * nothing else: the voice does not follow it, the place
 * does not follow it, and no video-facing text names a
 * gender (the words live only in the offering seats; ADR
 * 0089's neutrality stands untouched).
 *
 * Unset is a real state, not a third stop: while no pick
 * stands the offers are exactly the ones every project has
 * always had. The control is presentational like its
 * neighbours: the page owns the stored value and the write;
 * a change rides the project's own draft save, and the
 * server clears the wardrobe pick in that same save, so an
 * outfit chosen under the other setting can never reach
 * filming.
 */
// The pick's explanation (Kasra's words, Dec 12 2026),
// carried in the hint beside the title since Dec 14 2026
// (Kasra's order): the eye the other picks wear, on demand
// only — the standing line that stood under this toggle
// since Dec 12 2026 is removed, the words unchanged.
const WEARER_INFO =
  "Who the clothing is picked for — it steers the wardrobe options and nothing else.";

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
    <div className="space-y-2">
      <div className="flex items-center gap-1.5 pick-head">
        <GroupLabel icon={PersonStanding}>Clothing for</GroupLabel>
        <PickInfoHint label="Clothing for" text={WEARER_INFO} testId={`${testId}-info`} />
      </div>
      <PickDropDown
        options={OPTIONS}
        current={current}
        restLabel="Not set"
        onChange={onChange}
        disabled={disabled}
        testId={testId}
        ariaLabel="Clothing for"
      />
    </div>
  );
}
