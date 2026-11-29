import { clipWindow, formatTime, MIN_CLIP_SECONDS } from "./constants";
import { Button } from "../components/ui/button";

/**
 * The two trim cards under the transport (Kasra's approved editor
 * mockup v3, Nov 27 2026; build ordered Nov 28 2026): each clip stands
 * in a card wearing the one `.inset-panel` face — a title row with the
 * kept-length pill, a pill trim bar under it, and ONE In/Out row whose
 * two tracks run full width with a time chip apiece. The bar is a
 * muted track with the indigo shown only across the kept range, so it
 * tells the truth about the trim and the middle of the column stays
 * quiet (Kasra's "get it to 9" refinement, Nov 28 2026). No time
 * ruler stands over the bar — the mockup dropped it, and the seek
 * strip below owns output time. The In/Out sliders carry full-size
 * touch targets (`.trim-range` in index.css: ~8px track, 22px knob)
 * so a finger lands cleanly. Trim math is untouched: `onTrim` receives
 * exactly the edges the old narrow sliders sent.
 */
export function TrimTimeline({ clips, onTrim, disabled }) {
  const visible = clips.filter((clip) => clip.duration > 0);
  if (visible.length === 0) return null;
  return <div className="trim-timeline space-y-2" data-testid="trim-timeline" aria-label="Clip timeline">
    {visible.map((clip) => {
      const run = clipWindow(clip.duration, clip.start, undefined, clip.end);
      const minimum = Math.min(MIN_CLIP_SECONDS, clip.duration);
      const change = (edge, value) => onTrim(clip.id, edge === "start" ? value : run.start, edge === "end" ? value : run.end);
      const keptPct = `${run.duration / clip.duration * 100}%`;
      const cutPct = `${run.start / clip.duration * 100}%`;
      const atStart = run.start <= 0.001;
      const atEnd = run.end >= clip.duration - 0.001;
      const trimmed = !atStart || !atEnd;
      return <div key={clip.id} className="inset-panel space-y-2.5" data-testid={`${clip.id}-trim-track`}>
        <div className="flex items-baseline justify-between gap-2">
          <span className="text-sm font-semibold">{clip.label}</span>
          <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${trimmed ? "bg-[color:var(--indigo-15)] text-[color:var(--brand-indigo)]" : "bg-secondary/60 text-muted-foreground"}`}>
            {run.duration.toFixed(1)}s kept
          </span>
        </div>
        <div className="relative h-2 overflow-hidden rounded-full bg-secondary/60" role="img" aria-label={`${clip.label}: keeping ${run.duration.toFixed(1)} seconds from ${formatTime(run.start)} to ${formatTime(run.end)}`} data-testid={`${clip.id}-trim-bar`}>
          <span className="absolute inset-y-0 rounded-full bg-[color:var(--brand-indigo)]" style={{ left: cutPct, width: keptPct }} data-testid={`${clip.id}-trim-kept`} />
          <span className="absolute inset-y-0 w-0.5 bg-[color:var(--hairline-strong)]" style={{ left: `calc(${cutPct} - 1px)`, opacity: atStart ? 0 : 1 }} />
          <span className="absolute inset-y-0 w-0.5 bg-[color:var(--hairline-strong)]" style={{ left: `calc(${cutPct} + ${keptPct} - 1px)`, opacity: atEnd ? 0 : 1 }} />
        </div>
        <div className="flex items-center gap-2.5 py-1">
          {["start", "end"].map((edge) => <label key={edge} className="flex min-w-0 flex-1 items-center gap-2 text-sm text-muted-foreground">
            <span>{edge === "start" ? "In" : "Out"}</span>
            <input type="range" className="trim-range block min-h-9 min-w-0 flex-1" disabled={disabled}
              aria-label={`${clip.label} ${edge} trim`} data-testid={`${clip.id}-trim-${edge}`}
              min={edge === "start" ? 0 : run.start + minimum} max={edge === "start" ? run.end - minimum : clip.duration}
              step="0.01" value={edge === "start" ? run.start : run.end}
              onChange={(event) => change(edge, Number(event.target.value))} />
            <span className="rounded-lg bg-secondary/60 px-2.5 py-1 font-mono text-xs tabular-nums text-foreground">
              {formatTime(edge === "start" ? run.start : run.end)}
            </span>
          </label>)}
          {trimmed && <Button type="button" className="tap-chip shrink-0" size="sm" variant="secondary" disabled={disabled} onClick={() => onTrim(clip.id, 0, null)}>Reset</Button>}
        </div>
      </div>;
    })}
  </div>;
}
