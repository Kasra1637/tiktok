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

/** The PageHeader's shape: page icon tile, title bar, lede bar. */
function HeaderMirror({ description = true }) {
  return (
    <div aria-hidden="true">
      <div className="flex items-center gap-3">
        <Skeleton className="h-10 w-10 rounded-xl" />
        <Skeleton className="h-7 w-56" />
      </div>
      {description && <Skeleton className="mt-2 h-4 w-full max-w-2xl" />}
    </div>
  );
}

export function DashboardLoading() {
  return (
    <Frame testId="page-loading-dashboard" label="Loading the dashboard" className="space-y-6">
      <HeaderMirror />
      {/* The next-step hero, in the page's own HeroLoading shape. */}
      <div className="surface" aria-hidden="true">
        <div className="flex items-center gap-4">
          <Skeleton className="h-10 w-10 rounded-xl" />
          <div className="flex-1 space-y-2">
            <Skeleton className="h-4 w-1/3" />
            <Skeleton className="h-4 w-2/3" />
          </div>
          <Skeleton className="h-11 w-40 rounded-xl" />
        </div>
      </div>
      <div className="space-y-4" aria-hidden="true">
        <Skeleton className="h-4 w-44" />
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {[0, 1, 2, 3, 4, 5].map((i) => (
            <div key={i} className="surface-compact flex items-center gap-4">
              <Skeleton className="h-8 w-8 rounded-lg" />
              <div className="flex-1 space-y-2">
                <Skeleton className="h-4 w-2/3" />
                <Skeleton className="h-3 w-1/2" />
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
    <Frame testId="page-loading-hook-cta" label="Loading HookSnap" className="space-y-6">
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
    <Frame testId="page-loading-choose" label="Loading Create" className="space-y-6">
      <HeaderMirror />
      {/* The chooser's one row: two equal .surface cards, each with its
          tile-and-title head, subline, three bullet lines and the
          bottom-riding button bar. */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2" aria-hidden="true">
        {[0, 1].map((i) => (
          <div key={i} className="surface flex flex-col">
            <div className="flex items-center gap-3">
              <Skeleton className="h-10 w-10 rounded-xl" />
              <Skeleton className="h-6 w-32" />
            </div>
            <Skeleton className="mt-3 h-4 w-2/3" />
            <div className="mt-5 space-y-3">
              {[0, 1, 2].map((j) => (
                <div key={j} className="flex items-center gap-3">
                  <Skeleton className="h-5 w-5 rounded-full" />
                  <Skeleton className="h-4 w-1/2" />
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
    <Frame testId="page-loading-create" label="Loading Create" className="space-y-4">
      {/* The wizard's own loading face: the rail's four segments over
          one step card. (The page's loading state carries no masthead,
          so neither does its fallback.) */}
      <div className="flex items-center gap-2" aria-hidden="true">
        {[0, 1, 2, 3].map((i) => (
          <Skeleton key={i} className="h-7 w-24 shrink-0 rounded-full" />
        ))}
      </div>
      <div className="surface rounded-2xl" aria-hidden="true">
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
  return (
    <div className="surface surface-flush history-card min-w-0" aria-hidden="true">
      <div className="history-row-grid">
        <div className="history-media min-w-0">
          <div className="history-stage history-stage-flush">
            <span className="history-preview-frame relative block w-full max-w-full">
              <Skeleton className="aspect-[9/16] w-full" />
            </span>
          </div>
          <div className="flex gap-2 border-t border-[color:var(--hairline)] px-3 py-2">
            <Skeleton className="h-9 min-w-0 flex-1" />
            <Skeleton className="h-9 w-9 shrink-0" />
          </div>
          <div className="space-y-2 border-t border-[color:var(--hairline)] px-3 py-3">
            <Skeleton className="h-3 w-36" />
            <div className="flex flex-wrap gap-2">
              <Skeleton className="h-10 min-w-[150px] flex-1" />
              <Skeleton className="h-10 min-w-[150px] flex-1" />
            </div>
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
              <div className="history-record-sections history-record-sections-paired grid grid-cols-1 items-start gap-3">
                {[0, 1].map((i) => (
                  <div key={i} className="space-y-2 rounded-xl border border-[color:var(--hairline)] px-3 py-3">
                    <Skeleton className="h-3 w-24" />
                    <Skeleton className="h-3 w-full" />
                    <Skeleton className="h-3 w-2/3" />
                  </div>
                ))}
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
    <Frame testId="page-loading-history" label="Loading History" className="space-y-6">
      <HeaderMirror />
      {/* The filter row's pills: search, app picker, sort, more. */}
      <div className="flex flex-wrap items-center gap-2" aria-hidden="true">
        <Skeleton className="h-10 w-64 rounded-full" />
        <Skeleton className="h-10 w-44 rounded-full" />
        <Skeleton className="h-10 w-40 rounded-full" />
        <Skeleton className="h-10 w-32 rounded-full" />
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
    <Frame testId="page-loading-profile-detail" label="Loading the profile" className="space-y-6">
      {/* The page's own loading face: header row, one group bar, two
          group cards. */}
      <div className="flex items-start gap-3" aria-hidden="true">
        <Skeleton className="h-10 w-10 shrink-0 rounded-xl" />
        <div className="flex-1 space-y-2">
          <Skeleton className="h-5 w-48" />
          <Skeleton className="h-3 w-full" />
        </div>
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
    <Frame testId="page-loading-assets" label="Loading Assets" className="space-y-6">
      <HeaderMirror description={false} />
      {/* The presenter photos card: heading, the upload row, the
          rights line. */}
      <div className="surface space-y-5" aria-hidden="true">
        <div className="space-y-1">
          <Skeleton className="h-4 w-44" />
          <Skeleton className="h-4 w-full max-w-xl" />
        </div>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-[1fr_auto]">
          <Skeleton className="h-10 w-full rounded-xl" />
          <Skeleton className="h-10 w-32 rounded-xl" />
        </div>
        <Skeleton className="h-4 w-64" />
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
    <Frame testId="page-loading-brand" label="Loading the App Profile" className="space-y-6">
      <HeaderMirror />
      {/* The research card: heading over the URL form. */}
      <div className="surface space-y-5" aria-hidden="true">
        <div className="space-y-1">
          <Skeleton className="h-4 w-44" />
          <Skeleton className="h-4 w-full max-w-xl" />
        </div>
        <Skeleton className="h-10 w-full rounded-xl" />
        <Skeleton className="h-10 w-40 rounded-xl" />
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
    <Frame testId="page-loading-analytics" label="Loading Analytics" className="space-y-6">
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
