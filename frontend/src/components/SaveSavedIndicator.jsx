import { useEffect, useRef, useState } from "react";
import { Check } from "lucide-react";
import { onSaved } from "../lib/saveSignal";

/** How long the check stands at full strength after a save lands,
 *  and how long its fade-out then plays — exported so the smoke
 *  pin walks the same clock instead of a copied number. */
export const SAVE_CHECK_HOLD_MS = 2000;
export const SAVE_CHECK_FADE_MS = 600;

/**
 * The single saved indicator (Kasra's order, Nov 27 2026): one
 * green check, icon only, no words, seated at the top of the page
 * in the app chrome — AppShell mounts this one instance, so every
 * page reads the same signal in the same seat. It stands only
 * once a save has completed, and every completed autosave
 * re-triggers it: the save count keys the element, so each save
 * remounts it and its pulse plays anew instead of the icon
 * sitting static from the first save on. What saves, and when,
 * is unchanged — the pages' own autosaves call the signal at
 * their existing completion points (see lib/saveSignal.js).
 *
 * Its show/hide life (Kasra's fade order, Nov 28 2026 — the
 * Google Docs / Notion pattern): the check pops as above, holds
 * briefly at full strength, then fades out gently and leaves
 * the seat empty until the next save. A save landing during the
 * hold or the fade clears the timers and restarts the whole
 * cycle on the fresh element, so rapid saves are never cut off
 * mid-pulse. Under reduced motion the pop and the fade stand
 * down (their CSS lives inside the no-preference gate) and the
 * check simply appears and disappears on the same timers.
 */
export function SaveSavedIndicator() {
  const [saves, setSaves] = useState(0);
  const [phase, setPhase] = useState("shown");
  const timers = useRef([]);

  useEffect(() => {
    const clearTimers = () => {
      for (const timer of timers.current) clearTimeout(timer);
      timers.current = [];
    };
    const unsubscribe = onSaved(() => {
      clearTimers();
      setPhase("shown");
      setSaves((count) => count + 1);
      timers.current = [
        setTimeout(() => setPhase("fading"), SAVE_CHECK_HOLD_MS),
        setTimeout(() => setPhase("gone"), SAVE_CHECK_HOLD_MS + SAVE_CHECK_FADE_MS),
      ];
    });
    return () => {
      clearTimers();
      unsubscribe();
    };
  }, []);

  if (!saves || phase === "gone") return null;
  return (
    <span
      key={saves}
      data-testid="autosave-saved-check"
      role="status"
      aria-label="All changes saved"
      className={`save-check-pop fixed right-4 top-16 z-30 flex h-9 w-9 items-center justify-center rounded-full border border-[color:var(--hairline)] bg-[hsl(228_14%_7%_/_0.85)] backdrop-blur-xl lg:right-6 lg:top-5${phase === "fading" ? " save-check-fade" : ""}`}
    >
      <Check className="h-5 w-5 text-green-500" aria-hidden="true" />
    </span>
  );
}

export default SaveSavedIndicator;
