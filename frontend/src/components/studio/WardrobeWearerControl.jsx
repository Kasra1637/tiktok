import { ArrowLeftRight, PersonStanding } from "lucide-react";
import { GroupLabel } from "../SectionCard";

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
 * The seat is ONE clean button, not the two-stop slider it
 * wore for a day: the button's face is the current pick's
 * name — "Not set" while no pick stands — and one push
 * flips it, Woman to Man, Man to Woman, in place, on the
 * same row, so the change is seen where it is made. From
 * no pick the first push picks Woman (the first name in
 * Kasra's own naming of the pick). No push clears back to
 * no pick: once made, the pick always stands on one of the
 * two, and the rejected clear-on-second-push reading stays
 * rejected — a stray push can never silently unpick.
 *
 * Two choices steer the wardrobe offers only — the standing
 * lists and the fresh options are that wearer's — and
 * nothing else: the voice does not follow it, the place
 * does not follow it, and no video-facing text names a
 * gender (the words live only in the offering seats; ADR
 * 0089's neutrality stands untouched).
 *
 * Unset is a real state, not a third stop: while no pick
 * stands the button reads "Not set" with no picked face,
 * and the offers are exactly the ones every project has
 * always had. The control is presentational like its
 * neighbours: the page owns the stored value and the write;
 * a change rides the project's own draft save, and the
 * server clears the wardrobe pick in that same save, so an
 * outfit chosen under the other setting can never reach
 * filming.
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
  const currentLabel = current
    ? OPTIONS.find((option) => option.value === current).label
    : "Not set";
  // The flip: Woman goes to Man, and everything else —
  // Man, and no pick at all — goes to Woman, so the first
  // push on an unpicked project picks Woman and no push
  // ever lands on the unset state.
  const next = current === "woman" ? "man" : "woman";
  const nextLabel = OPTIONS.find((option) => option.value === next).label;
  return (
    <div className="space-y-2" data-testid={testId} data-value={current}>
      <GroupLabel icon={PersonStanding}>Clothing for</GroupLabel>
      {/* The one button wears the filter pill's skin (the
          PILL_SELECT_CLASS face in AppPicker): the pill is
          the app's one-button chip, and its data-active face
          — the selection indigo — is the picked statement,
          worn while a pick stands. */}
      <button
        type="button"
        className="pill-studio tap-chip filter-control focus-ring inline-flex h-10 items-center gap-2 rounded-full border border-[color:var(--hairline)] bg-secondary/30 px-4 text-sm font-semibold text-foreground hover:border-[color:var(--hairline-strong)] disabled:cursor-not-allowed disabled:opacity-50"
        data-testid={`${testId}-button`}
        data-active={current ? "true" : undefined}
        aria-label={`Clothing for: ${currentLabel}. Switch to ${nextLabel}`}
        disabled={disabled}
        onClick={() => onChange?.(next)}
      >
        <span data-testid={`${testId}-value`}>{currentLabel}</span>
        <ArrowLeftRight className="h-3.5 w-3.5" aria-hidden />
      </button>
    </div>
  );
}
