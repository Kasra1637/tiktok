import { RefreshCw } from "lucide-react";

/**
 * The one refresh button (Kasra's order, Dec 9 2026): everywhere
 * a text link used to deal a fresh selection or regenerate a
 * section's output — the direction picks' and the Moment's
 * "New options", the Result pick's refresh, Regenerate angles,
 * Shuffle, the templates Regenerate, the post kit's Regenerate,
 * Generate a new hook — the link is gone and this small icon
 * button stands in its seat: the cycling arrows alone on the
 * face, no words. The Buffet joined the family later the same
 * day (Kasra's decision, Dec 9 2026): its name — his own name
 * for that control (ADR 0308) — lives in its label like every
 * other seat's. The action's name lives in the accessible
 * label (and the hover title), so the meaning is never lost.
 * While its own fresh set is being dealt the arrows spin, so
 * the founder sees the app working; the button rests disabled
 * through the flight, exactly as the links did. One component,
 * one face, every seat — never restyled per area.
 */
export default function RefreshIconButton({
  label,
  onClick,
  refreshing = false,
  disabled = false,
  testId,
  title,
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled || refreshing}
      aria-label={label}
      aria-busy={refreshing || undefined}
      title={title || label}
      data-testid={testId}
      data-refreshing={refreshing || undefined}
      className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-muted-foreground transition-colors hover:bg-muted hover:text-foreground disabled:opacity-50"
    >
      <RefreshCw
        className={`h-4 w-4${refreshing ? " refresh-icon-spin" : ""}`}
        aria-hidden="true"
      />
    </button>
  );
}
