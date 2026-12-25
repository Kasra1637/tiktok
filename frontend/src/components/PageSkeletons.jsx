import { Skeleton } from "./ui/skeleton";
import { PAGE_WIDTH_CLASS, PAGE_BOTTOM_CLEARANCE, PAGE_SAFE_AREA } from "./PageFrame";
import { cn } from "../lib/utils";

/**
 * Per-page chunk fallbacks (Kasra's order, Nov 30 2026).
 *
 * Every lazy page used to fall back to one generic three-block
 * placeholder that mirrored no page at all, so the page jumped when
 * the skeleton gave way to the real container. Each fallback below
 * stands in the page's own frame (the PageFrame column, imported so
 * the strings cannot drift) and mirrors that page's own structure —
 * its masthead, its first sections, their widths and arrangement —
 * the same shapes the pages' own data-loading skeletons already use,
 * so chunk load and data load read as one continuous shape and
 * nothing moves when the content lands.
 *
 * Skeletons carry no text, no data and no behaviour: they render
 * while the page's chunk downloads and yield the moment it mounts,
 * exactly when the old fallback yielded.
 *
 * The skeleton alignment round (Kasra's order, Dec 23 2026) held
 * every mirror to its page's real geometry element by element —
 * frame, masthead, each card's surface, padding, gaps, grid and
 * block heights, with a text bar standing at the line box of the
 * text it replaces — after later rounds had moved several pages
 * (the 1300 column, the Voice Guide, the History card's one
 * container, the editor's equal columns) and the mirrors had
 * drifted behind them. The render smoke checks pin the mirrored
 * geometry to the pages' real classes so the two cannot drift
 * apart again silently.
 */
function Frame({ testId, label, className, children }) {
  return (
    <div
      className={cn(PAGE_WIDTH_CLASS.default, PAGE_BOTTOM_CLEARANCE, PAGE_SAFE_AREA, className)}
      role="status"
      aria-label={label}
      data-testid={testId}
    >
      {children}
      <span className="sr-only">Loading…</span>
    </div>
  );
}

/** The PageHeader's shape: page icon tile, title bar, lede bar.
 *
 * The bars stand at the header's own heights (skeleton alignment
 * round, Dec 23 2026): the tile is the IconTile's 40px box, the
 * title bar the h1's 36px line box, and the lede bar the
 * description's 26px relaxed line box — a bar drawn at text-sm
 * height left every mirrored page's first card standing 10px
 * above where the page puts it. */
export function HeaderMirror({ description = true }) {
  return (
    <div aria-hidden="true">
      <div className="flex items-center gap-3">
        <Skeleton className="h-10 w-10 rounded-xl" />
        <Skeleton className="h-9 w-56" />
      </div>
      {description && <Skeleton className="mt-2 h-[26px] w-full max-w-2xl" />}
    </div>
  );
}

export function DashboardLoading() {
  return (
    <Frame testId="page-loading-dashboard" label="Loading the dashboard" className="space-y-7">
      <HeaderMirror />
      {/* The next-step hero, in the page's own HeroLoading shape. */}
      <div className="surface" aria-hidden="true">
        <div className="flex items-center gap-4">
          <Skeleton className="h-10 w-10 rounded-xl" />
          <div className="flex-1 space-y-1">
            <Skeleton className="h-6 w-1/3" />
            <Skeleton className="h-5 w-2/3" />
          </div>
          <Skeleton className="h-11 w-40 rounded-xl" />
        </div>
      </div>
      <div className="space-y-4" aria-hidden="true">
        <Skeleton className="h-[22px] w-44" />
        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {[0, 1, 2, 3, 4, 5].map((i) => (
            <div key={i} className="surface-compact flex items-center gap-4">
              <Skeleton className="h-8 w-8 rounded-lg" />
              <div className="flex-1">
                <Skeleton className="h-6 w-2/3" />
                <Skeleton className="h-5 w-1/2" />
              </div>
            </div>
          ))}
        </div>
      </div>
    </Frame>
  );
}

export function HookCtaLoading() {
  return (
    <Frame testId="page-loading-hook-cta" label="Loading Quick Hook" className="space-y-7">
      <HeaderMirror />
      {/* The page's own loading card, block for block. */}
      <div className="surface" aria-hidden="true">
        <div className="space-y-3">
          <Skeleton className="h-4 w-1/3" />
          <Skeleton className="h-10 w-full rounded-xl" />
          <Skeleton className="h-24 w-full rounded-xl" />
        </div>
      </div>
    </Frame>
  );
}

export function ChooserLoading() {
  return (
    <Frame testId="page-loading-choose" label="Loading Full Video" className="space-y-7">
      <HeaderMirror />
      {/* The chooser's one row: two equal .surface cards, each with its
          tile-and-title head, subline, three bullet lines and the
          bottom-riding button bar. */}
      <div className="grid grid-cols-1 gap-5 md:grid-cols-2" aria-hidden="true">
        {[0, 1].map((i) => (
          <div key={i} className="surface flex flex-col">
            <div className="flex items-center gap-3">
              <Skeleton className="h-10 w-10 rounded-xl" />
              <Skeleton className="h-6 w-32" />
            </div>
            <Skeleton className="mt-3 h-[23px] w-2/3" />
            <div className="mt-5 space-y-3">
              {[0, 1, 2].map((j) => (
                <div key={j} className="flex items-center gap-3">
                  <Skeleton className="h-5 w-5 rounded-full" />
                  <Skeleton className="h-5 w-1/2" />
                </div>
              ))}
            </div>
            <div className="mt-auto pt-6">
              <Skeleton className="h-11 w-full rounded-full" />
            </div>
          </div>
        ))}
      </div>
    </Frame>
  );
}

export function CreateLoading() {
  return (
    <Frame testId="page-loading-create" label="Loading Full Video" className="space-y-7">
      {/* The wizard's own loading face, mirrored seat for seat
          (skeleton alignment round, Dec 23 2026): the masthead and
          the step task line the loaded page opens with, the rail's
          four full-width segments with their number badges, and one
          step card wearing the step card's own surface-step gutter.
          The rail mirror used to draw four small pills at the left,
          which matched neither the rail's width nor its height. */}
      <HeaderMirror description={false} />
      <Skeleton className="h-5 w-72" aria-hidden="true" />
      <div className="flex min-w-0 items-stretch gap-1 sm:gap-1.5" aria-hidden="true">
        {[0, 1, 2, 3].map((i) => (
          <div
            key={i}
            className="flex min-w-0 flex-1 flex-col items-center gap-1 px-1 py-2 sm:flex-row sm:gap-2 sm:px-2.5"
          >
            <Skeleton className="h-5 w-5 shrink-0 rounded-full" />
            <div className="flex min-w-0 flex-1 flex-col items-center sm:items-stretch">
              <Skeleton className="h-4 w-16" />
              <Skeleton className="hidden h-4 w-24 sm:block" />
            </div>
          </div>
        ))}
      </div>
      <div className="surface surface-step rounded-2xl" aria-hidden="true">
        <div className="w-full space-y-4">
          <div className="flex items-start gap-3">
            <Skeleton className="h-8 w-8 shrink-0 rounded-lg" />
            <div className="flex-1 space-y-2">
              <Skeleton className="h-4 w-40" />
              <Skeleton className="h-3 w-full" />
            </div>
          </div>
          <Skeleton className="h-24 rounded-2xl" />
          <Skeleton className="h-24 rounded-2xl" />
        </div>
      </div>
    </Frame>
  );
}

function HistoryCardMirror() {
  // The page's own loading card, block for block (skeleton
  // alignment round, Dec 23 2026): the work row stacked as a
  // column, the feedback block standing in the media column under
  // it, and the record's one container — the mirror used to keep
  // the retired side-by-side work row and the paired section
  // boxes the page consolidated on Dec 10 2026, and carried no
  // feedback block at all, so its card stood shorter than the
  // page's own loading card.
  return (
    <div className="surface surface-flush history-card min-w-0" aria-hidden="true">
      <div className="history-row-grid">
        <div className="history-media min-w-0">
          <div className="history-stage history-stage-flush">
            <span className="history-preview-frame relative block w-full max-w-full">
              <Skeleton className="aspect-[9/16] w-full" />
            </span>
          </div>
          <div className="flex gap-2 divider-fade px-3 py-2">
            <Skeleton className="h-9 min-w-0 flex-1" />
            <Skeleton className="h-9 w-9 shrink-0" />
          </div>
          <div className="space-y-2 divider-fade px-3 py-3">
            <Skeleton className="h-3 w-36" />
            <div className="flex flex-col gap-2">
              <Skeleton className="h-10 w-full" />
              <Skeleton className="h-10 w-full" />
            </div>
          </div>
          <div className="space-y-2 divider-fade px-3 py-3">
            <Skeleton className="h-9 w-full" />
            <Skeleton className="h-3 w-2/3" />
          </div>
        </div>
        <div className="history-detail min-w-0">
          <div className="history-body">
            <div className="history-record min-w-0 space-y-5">
              <div className="space-y-2">
                <Skeleton className="h-3 w-52" />
                <Skeleton className="h-5 w-3/4" />
                <Skeleton className="h-3 w-40" />
              </div>
              <Skeleton className="h-3 w-64" />
              <Skeleton className="h-[46px] w-full" />
              <div className="space-y-2 rounded-xl border border-[color:var(--hairline)] px-3 py-3">
                <Skeleton className="h-3 w-24" />
                <Skeleton className="h-3 w-full" />
                <Skeleton className="h-3 w-2/3" />
                <Skeleton className="h-3 w-1/2" />
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

export function HistoryLoading() {
  return (
    <Frame testId="page-loading-history" label="Loading History" className="space-y-7">
      <HeaderMirror />
      {/* The filter row's six seats in the row's own order
          (skeleton alignment round, Dec 23 2026): the search, app
          picker and sort pills, the More filters button at its
          h-8, then the status and kind pills that stand in the
          same row on desktop. */}
      <div className="flex flex-wrap items-center gap-2" aria-hidden="true">
        <Skeleton className="h-10 w-64 rounded-full" />
        <Skeleton className="h-10 w-44 rounded-full" />
        <Skeleton className="h-10 w-40 rounded-full" />
        <Skeleton className="h-8 w-32 rounded-full" />
        <Skeleton className="h-10 w-40 rounded-full" />
        <Skeleton className="h-10 w-36 rounded-full" />
      </div>
      {/* The finished card's own geometry, as the page's loading
          skeleton already draws it. */}
      <div className="space-y-4">
        {[0, 1, 2].map((i) => (
          <HistoryCardMirror key={i} />
        ))}
      </div>
    </Frame>
  );
}

export function ProfileDetailLoading() {
  return (
    <Frame testId="page-loading-profile-detail" label="Loading the profile" className="space-y-7">
      {/* The page's own loading face: the back button's seat over
          the masthead, then one group bar and two group cards
          (skeleton alignment round, Dec 23 2026 — the loaded page
          opens with its back button over the shared PageHeader,
          and the face used to carry neither the button's seat nor
          the masthead's own heights, so the whole page dropped in
          when the profile landed). */}
      <Skeleton className="h-9 w-28 rounded-full" aria-hidden="true" />
      <div aria-hidden="true">
        <div className="flex items-center gap-3">
          <Skeleton className="h-10 w-10 shrink-0 rounded-xl" />
          <Skeleton className="h-9 w-48" />
        </div>
        <Skeleton className="mt-2 h-[26px] w-full max-w-2xl" />
      </div>
      <div className="space-y-4" aria-hidden="true">
        <Skeleton className="h-14 w-full rounded-2xl" />
        <Skeleton className="h-40 w-full rounded-2xl" />
        <Skeleton className="h-40 w-full rounded-2xl" />
      </div>
    </Frame>
  );
}

export function AssetsLoading() {
  return (
    <Frame testId="page-loading-assets" label="Loading Assets" className="space-y-7">
      <HeaderMirror description={false} />
      {/* The presenter photos card: heading, the upload row, the
          two note lines — at the card's own heights (skeleton
          alignment round, Dec 23 2026): the SectionCard heading's
          22px line and description's 24px line, the input's and
          button's h-11, and both note lines the card carries,
          where the mirror used to draw one short line for them. */}
      <div className="surface space-y-5" aria-hidden="true">
        <div className="space-y-1">
          <Skeleton className="h-[22px] w-44" />
          <Skeleton className="h-6 w-full max-w-xl" />
        </div>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-[1fr_auto]">
          <Skeleton className="h-11 w-full rounded-xl" />
          <Skeleton className="h-11 w-32 rounded-full" />
        </div>
        <Skeleton className="h-5 w-64" />
        <Skeleton className="h-5 w-56" />
      </div>
      {/* The asset rows, in the page's own loading shape. */}
      <div className="space-y-4" aria-hidden="true">
        <Skeleton className="h-20 w-full rounded-xl" />
        <Skeleton className="h-20 w-full rounded-xl" />
      </div>
    </Frame>
  );
}

export function BrandLoading() {
  return (
    <Frame testId="page-loading-brand" label="Loading the App Profile" className="space-y-7">
      <HeaderMirror />
      {/* The research card: the card head at its own line heights
          over the form's real blocks (skeleton alignment round,
          Dec 23 2026): the URL grid — the website field spanning
          both columns over the two store fields, all at the
          inputs' h-11 — the disclosure row, and the actions row
          with its research button. The mirror used to draw one
          short input bar and one short button bar for the whole
          form, so the details card below it stood far above its
          real seat. */}
      <div className="surface space-y-5" aria-hidden="true">
        <div className="space-y-1">
          <Skeleton className="h-[22px] w-44" />
          <Skeleton className="h-6 w-full max-w-xl" />
        </div>
        <div className="flex min-w-0 flex-col gap-2">
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            <Skeleton className="h-11 w-full rounded-xl sm:col-span-2" />
            <Skeleton className="h-11 w-full rounded-xl" />
            <Skeleton className="h-11 w-full rounded-xl" />
          </div>
          <Skeleton className="h-[38px] w-full rounded-lg" />
          <div className="divider-fade pt-4">
            <Skeleton className="h-11 w-full rounded-full sm:w-44" />
          </div>
        </div>
      </div>
      {/* The details card's own loading face. */}
      <div className="surface surface-flush space-y-2 rounded-2xl px-4 py-3 md:px-6" aria-hidden="true">
        <Skeleton className="h-10 w-full rounded-xl" />
        <Skeleton className="h-24 w-full rounded-xl" />
        <Skeleton className="h-10 w-2/3 rounded-xl" />
      </div>
    </Frame>
  );
}

export function AnalyticsLoading() {
  return (
    <Frame testId="page-loading-analytics" label="Loading Analytics" className="space-y-7">
      <HeaderMirror />
      {/* The page's own skeleton card, block for block. */}
      <div className="surface space-y-4" aria-hidden="true">
        <Skeleton className="h-8 w-48" />
        <Skeleton className="h-4 w-full" />
        <Skeleton className="h-4 w-4/5" />
      </div>
    </Frame>
  );
}

/** One editor section's head: the group label alone, in the
 * section card's flush head row (the number chip that stood
 * beside it came off the real headers, Dec 24 2026). The lead
 * section stands open, with the first of its body blocks under
 * the head — as the real Base clip & look now stands always. */
function EditorSectionMirror({ lead = false }) {
  return (
    <div className="surface surface-flush space-y-0 rounded-2xl">
      <div className="row-pad flex items-center gap-2">
        <Skeleton className="h-4 w-36" />
        {!lead && <Skeleton className="ml-auto h-4 w-20" />}
      </div>
      {lead && (
        <div className="demo-cta-panel-body space-y-3 px-4 pb-3">
          <Skeleton className="h-10 w-full rounded-xl" />
          <Skeleton className="h-24 w-full rounded-xl" />
        </div>
      )}
    </div>
  );
}

/**
 * The Demo + CTA editor's own layout mirror (skeleton alignment
 * round, Dec 23 2026): the edit-session toolbar's undo and redo
 * seats over the editor's grid — two equal columns at lg, the
 * settings column's five section cards stacked at their gap-7
 * rhythm with the lead section open, and the preview column
 * carrying the phone at its locked seat width with the player
 * row under the stage. It stands wherever the editor itself is
 * loading: under the studio page's masthead in the page's two
 * waits, and in the chunk fallback below, which adds the frame
 * and the masthead the page wraps around it.
 */
export function EditorGridMirror() {
  return (
    <div aria-hidden="true">
      <div className="mb-4 flex items-center gap-2">
        <Skeleton className="h-9 w-9 rounded-full" />
        <Skeleton className="h-9 w-9 rounded-full" />
      </div>
      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div className="flex min-w-0 flex-col gap-7">
          <EditorSectionMirror lead />
          <EditorSectionMirror />
          <EditorSectionMirror />
          <EditorSectionMirror />
          <EditorSectionMirror />
        </div>
        <div className="demo-cta-column flex min-w-0 flex-col space-y-3 px-2">
          <div className="flex items-center justify-center">
            <Skeleton className="aspect-[9/16] w-full max-w-[260px] rounded-[34px]" />
          </div>
          <Skeleton className="h-11 w-full rounded-xl" />
        </div>
      </div>
    </div>
  );
}

export function EditorLoading() {
  return (
    <Frame testId="page-loading-editor" label="Loading the editor" className="space-y-7">
      <HeaderMirror />
      <EditorGridMirror />
    </Frame>
  );
}
