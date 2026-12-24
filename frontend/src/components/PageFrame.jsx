import { cn } from "../lib/utils";

/**
 * The one place a page's width is decided.
 *
 * Every page inside the sidebar used to open with its own `mx-auto max-w-*`,
 * and they were all different: 1024px on Analytics, 1152px on four pages,
 * 1280px on Demo + CTA, and the full frame on App Profile Details. Moving
 * between two pages therefore re-solved the same centering math and the
 * content moved sideways — which is the one thing navigation must not do,
 * because the reader has to re-find the thing they were looking at.
 *
 * One width, and only one:
 *
 * - `default` — the workspace column: 1300px, centred inside the shell frame.
 *   Work and editor pages spend their room on grids, timelines and players.
 *   The column stood at 1150px until Kasra widened it on Dec 23 2026: the
 *   extra room helps readability, usability and UX, and the one width covers
 *   every page — the marketing pages carry the same 1300px cap at their
 *   section seats (Landing, Features, Marketing), so the landing page and
 *   the app pages share one measure. The cap binds only on wide viewports,
 *   so smaller windows keep the layout they had.
 *
 * `max-w-*` only binds once the viewport is wider than the cap, so smaller
 * screens and phones are untouched.
 *
 * The earlier design note called for a third `wide` token, but it was defined
 * as the full frame — identical to `default`. Two names for one value is a way
 * for two pages to drift apart again, so it collapsed into `default`. The
 * `narrow` token collapsed into it for the same reason: two names for the same
 * 1300px value was drift waiting to happen.
 *
 * The outer frame itself (1400px plus its padding) belongs to AppShell and is
 * deliberately not touched here; this component decides the column inside it.
 * The masthead text caps one step tighter (`PageHeader`'s `max-w-3xl`).
 *
 * `PAGE_WIDTH_CLASS` is exported so a page with a second container that must
 * line up with the first reuses the exact same class string instead of
 * re-typing a pixel value that can drift.
 */
export const PAGE_WIDTH_CLASS = {
  default: "mx-auto w-full max-w-[1300px]",
};

// A sticky footer (the wizard arrows, `position: sticky; bottom: 1rem`) paints
// over the end of a long page, so the frame keeps its own bottom clearance:
// enough that the last lines of content can scroll past the bar, plus the
// device safe-area so iOS' home indicator never clips anything either.
export const PAGE_BOTTOM_CLEARANCE = "pb-24";
export const PAGE_SAFE_AREA = "pb-[env(safe-area-inset-bottom)]";

export function PageFrame({ width = "default", className, children }) {
  // An unknown token falls back to the full frame rather than rendering an
  // unstyled div, so a typo widens the page instead of collapsing it.
  const token = PAGE_WIDTH_CLASS[width] ? width : "default";
  return <div className={cn(PAGE_WIDTH_CLASS[token], PAGE_BOTTOM_CLEARANCE, PAGE_SAFE_AREA, className)}>{children}</div>;
}

export default PageFrame;