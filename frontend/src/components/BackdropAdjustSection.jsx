import { useCallback, useEffect, useRef, useState } from "react";
import { Download, Pause, Play } from "lucide-react";
import { Button } from "./ui/button";
import { GroupLabel } from "./SectionCard";
import { api, getErrorMessage, mediaUrl } from "../lib/api";
import { formatTime } from "../demoCta/constants";

const DEFAULT_LAYOUT = { scale: 1, x: 0, y: 0 };

function sameLayout(a, b) {
  const left = a || DEFAULT_LAYOUT;
  const right = b || DEFAULT_LAYOUT;
  return (
    Math.abs(left.scale - right.scale) < 0.001 &&
    Math.abs(left.x - right.x) < 0.001 &&
    Math.abs(left.y - right.y) < 0.001
  );
}

function clamp01(value) {
  return value < 0 ? 0 : value > 1 ? 1 : value;
}

// The composite's canvas and the character's seat on it (backend
// overlays.presenter_box, the built-in presentation): a 1080x1920
// canvas, her box 60% of its height, bottom right with a 28px
// margin, the box keeping her clip's own aspect. The live preview
// seats her by the same numbers, so the stage she stands in here
// is the stage the locked-in video seats her in.
const CANVAS_W = 1080;
const CANVAS_H = 1920;
const BOX_HEIGHT_FRACTION = 0.6;
const BOX_MARGIN = 28;
// The keying canvas's own height in pixels: the box's height at
// half the composite's resolution — fine enough that her edges
// read clean, coarse enough that a frame keys in a few
// milliseconds.
const KEY_CANVAS_HEIGHT = 576;

function safePlay(video) {
  if (!video) return;
  try {
    const attempt = video.play();
    if (attempt && typeof attempt.catch === "function") {
      attempt.catch(() => {});
    }
  } catch {
    /* a browser that refuses waits for the founder's own press */
  }
}

/**
 * Key one presenter frame over transparency, in place on the
 * canvas: the retained take is the character on flat magenta, and
 * this is the pipeline's own measure of that magenta
 * (overlays._magenta_strength — hue about 300 degrees, with the
 * saturation and value floors), turned into an alpha the way the
 * composite damps hers: a pixel that measures fully magenta
 * clears, a pixel that measures none of it stands whole, and the
 * band between feathers. A light despill pulls the magenta
 * channels toward the green in proportion to the measure, the
 * panel-scale echo of the composite's own despill.
 *
 * It is a colour key, not the composite's learned matte: fine
 * hair edges read a little softer here than in the locked-in
 * video, and she is seated by her frame where the composite
 * seats her by her measured extent. The picture is honest about
 * placement, window and timing — the three things this step
 * adjusts — and the locked-in video is the composite's own.
 */
function keyPresenterFrame(source, canvas) {
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  if (!ctx) return;
  const width = canvas.width;
  const height = canvas.height;
  if (!width || !height) return;
  ctx.drawImage(source, 0, 0, width, height);
  let image;
  try {
    image = ctx.getImageData(0, 0, width, height);
  } catch {
    return;
  }
  const data = image.data;
  for (let i = 0; i < data.length; i += 4) {
    const r = data[i];
    const g = data[i + 1];
    const b = data[i + 2];
    const max = Math.max(r, g, b);
    const min = Math.min(r, g, b);
    const delta = max - min;
    let hue = 0;
    if (delta > 0) {
      if (max === r) hue = 60 * (((g - b) / delta) % 6);
      else if (max === g) hue = 60 * ((b - r) / delta + 2);
      else hue = 60 * ((r - g) / delta + 4);
    }
    if (hue < 0) hue += 360;
    let hueDist = Math.abs(hue - 300);
    if (hueDist > 180) hueDist = 360 - hueDist;
    // The pipeline's units: hue distance in OpenCV's degrees/2,
    // saturation and value on the 0-255 scale.
    const hueFactor = clamp01(1 - hueDist / 50);
    const sat = max === 0 ? 0 : (delta / max) * 255;
    const satFactor = clamp01((sat - 90) / 165);
    const valFactor = clamp01((max - 60) / 195);
    const strength = hueFactor * satFactor * valFactor;
    data[i + 3] = Math.round(clamp01((0.85 - strength) / 0.5) * 255);
    if (strength > 0.02) {
      const pull = strength * 0.65;
      data[i] = Math.round(r + (g - r) * pull);
      data[i + 2] = Math.round(b + (g - b) * pull);
    }
  }
  ctx.putImageData(image, 0, 0);
}

function StepHeading({ index, children }) {
  return (
    <p className="flex items-center gap-2 text-sm font-semibold">
      <span className="flex h-5 w-5 items-center justify-center rounded-full bg-[color:var(--indigo-6)] text-[11px] font-semibold text-[color:var(--brand-indigo)]">
        {index}
      </span>
      {children}
    </p>
  );
}

function ValueChip({ children }) {
  return (
    <span className="rounded-full border border-[color:var(--hairline)] px-2 py-0.5 text-xs tabular-nums text-muted-foreground">
      {children}
    </span>
  );
}

/**
 * The backdrop adjust step for one finished demo-backdrop render
 * (Dec 7 2026, Kasra's approved mock, superseding the Dec 5 2026
 * preview-then-lock-in face).
 *
 * The stage in this section IS the preview: the retained raw
 * character take, keyed off its flat magenta in the browser and
 * seated exactly where the composite seats her, over the demo
 * playing the picked stretch — [start, end), looping back to the
 * start — with the demo layer carrying the layout (the demo
 * moves; the character never does). Every adjustment shows in
 * the stage at once; there is no Preview press. Lock in performs
 * the one server composite with the settings as they stand and
 * makes it the saved video; nothing is saved before it. Reset
 * restores the stored settings to untouched — the demo from its
 * start, to its end, filling the frame — and the saved video
 * keeps its last locked-in look until a new one is locked in.
 *
 * The section reads its own state from the adjust endpoint and
 * renders nothing until that read says the render can be
 * adjusted (a finished backdrop render whose character clip was
 * kept) — old renders and every other kind simply never see it.
 */
export function BackdropAdjustSection({ generationId, onLockedIn, downloadUrl }) {
  const [info, setInfo] = useState(null);
  const [offset, setOffset] = useState(0);
  const [end, setEnd] = useState(null);
  const [layout, setLayout] = useState(DEFAULT_LAYOUT);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState(null);
  const [playing, setPlaying] = useState(false);
  const [presenterAspect, setPresenterAspect] = useState(9 / 16);
  const fillVideoRef = useRef(null);
  const demoVideoRef = useRef(null);
  const presenterVideoRef = useRef(null);
  const canvasRef = useRef(null);
  const stageRef = useRef(null);
  const dragRef = useRef(null);
  const progressRef = useRef(null);
  const timeRef = useRef(null);
  const drawDirtyRef = useRef(true);
  const phaseResetRef = useRef(true);

  // The stage engine's clock reads the settings through a mirror,
  // so the loop itself never has to be rebuilt when a slider moves.
  const liveRef = useRef({
    offset: 0, end: null, demoDuration: 0,
    presenterStart: 0, presenterLimit: 0, playing: false,
  });
  liveRef.current = {
    offset,
    end,
    demoDuration: info?.demo_duration_seconds || 0,
    presenterStart: info?.presenter_start_seconds || 0,
    presenterLimit: info?.presenter_limit_seconds || 0,
    playing,
  };

  const applyInfo = useCallback((next, { adoptStored = false } = {}) => {
    setInfo(next);
    if (next && adoptStored) {
      setOffset(next.offset_seconds || 0);
      setEnd(next.end_seconds ?? null);
      setLayout(next.layout || DEFAULT_LAYOUT);
      phaseResetRef.current = true;
      drawDirtyRef.current = true;
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const next = await api.getBackdropAdjust(generationId);
        if (!cancelled) applyInfo(next, { adoptStored: true });
      } catch {
        if (!cancelled) setInfo(null);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [generationId, applyInfo]);

  // A new stretch restarts the stage's clock: the composite starts
  // the demo at the window's start when the character's window
  // starts, so the preview re-phases the same way.
  useEffect(() => {
    phaseResetRef.current = true;
    drawDirtyRef.current = true;
  }, [offset, end]);

  // The stage engine: one animation loop driving the three layers
  // off the character's own clock — her window enforced (the head
  // cut and length trim the composite reads off the row), the demo
  // held on the picked stretch at her elapsed time, her frame
  // keyed onto the canvas, and the play bar following her.
  useEffect(() => {
    if (!info?.adjustable) return undefined;
    let raf = 0;
    const seekDemo = (live, elapsed) => {
      const duration = live.demoDuration;
      if (duration <= 0) return;
      let target;
      if (live.end != null && live.end > live.offset) {
        target = live.offset + (elapsed % (live.end - live.offset));
      } else {
        target = (live.offset + elapsed) % duration;
      }
      for (const video of [fillVideoRef.current, demoVideoRef.current]) {
        if (video && video.readyState >= 1) {
          try {
            video.currentTime = target;
          } catch {
            /* a fresh seek lands on the next frame */
          }
        }
      }
    };
    const tick = () => {
      raf = requestAnimationFrame(tick);
      const presenter = presenterVideoRef.current;
      const canvas = canvasRef.current;
      if (!presenter || !canvas) return;
      const live = liveRef.current;
      // The play intent drives every layer, the character's first.
      for (const video of [presenter, fillVideoRef.current, demoVideoRef.current]) {
        if (!video) continue;
        if (live.playing && video.paused) safePlay(video);
        if (!live.playing && !video.paused) video.pause();
      }
      if (presenter.readyState < 2) return;
      const start = live.presenterStart;
      const limit = live.presenterLimit;
      let elapsed = presenter.currentTime - start;
      if (phaseResetRef.current) {
        phaseResetRef.current = false;
        try {
          presenter.currentTime = start;
        } catch {
          /* metadata not ready; the next frame retries */
        }
        elapsed = 0;
        seekDemo(live, 0);
        drawDirtyRef.current = true;
      } else if ((limit > 0 && elapsed >= limit) || (limit <= 0 && presenter.ended)) {
        try {
          presenter.currentTime = start;
        } catch {
          /* metadata not ready; the next frame retries */
        }
        elapsed = 0;
        seekDemo(live, 0);
        drawDirtyRef.current = true;
      }
      if (elapsed < 0) elapsed = 0;
      // The demo rides at her elapsed time inside its stretch;
      // only a real drift earns a seek, so playback stays smooth.
      const duration = live.demoDuration;
      if (duration > 0) {
        let target;
        if (live.end != null && live.end > live.offset) {
          target = live.offset + (elapsed % (live.end - live.offset));
        } else {
          target = (live.offset + elapsed) % duration;
        }
        for (const video of [fillVideoRef.current, demoVideoRef.current]) {
          if (
            video &&
            video.readyState >= 1 &&
            Math.abs(video.currentTime - target) > 0.35
          ) {
            try {
              video.currentTime = target;
            } catch {
              /* a fresh seek lands on the next frame */
            }
          }
        }
      }
      const total = limit > 0 ? limit : Math.max(0, (presenter.duration || 0) - start);
      if (progressRef.current) {
        progressRef.current.style.width = `${
          total > 0 ? Math.min(100, (elapsed / total) * 100) : 0
        }%`;
      }
      if (timeRef.current) {
        timeRef.current.textContent = formatTime(elapsed);
      }
      if (live.playing || drawDirtyRef.current) {
        keyPresenterFrame(presenter, canvas);
        drawDirtyRef.current = false;
      }
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [info?.adjustable, info?.presenter_url, info?.demo_url]);

  if (!info || !info.adjustable) return null;

  const demoDuration = info.demo_duration_seconds || 0;
  const storedOffset = info.offset_seconds || 0;
  const storedEnd = info.end_seconds ?? null;
  const storedLayout = info.layout || DEFAULT_LAYOUT;
  const settingsMoved =
    Math.abs(offset - storedOffset) > 0.001 ||
    end !== storedEnd ||
    !sameLayout(layout, storedLayout);
  const endDisplay = end ?? demoDuration;

  // The marked stretch on the demo's own timeline: the one
  // segment from the picked start to the picked end.
  const segment =
    demoDuration > 0
      ? {
          left: (offset / demoDuration) * 100,
          width: (Math.max(0, endDisplay - offset) / demoDuration) * 100,
        }
      : null;

  const rectWidthPct = layout.scale * 100;
  const rectLeftPct = layout.x * (100 - rectWidthPct);
  const rectTopPct = layout.y * (100 - rectWidthPct);
  const layoutPlaced = !sameLayout(layout, DEFAULT_LAYOUT);

  // Her seat on the stage, from the composite's own box numbers.
  const boxWidth = Math.min(
    Math.round(CANVAS_W * BOX_HEIGHT_FRACTION * presenterAspect),
    CANVAS_W,
  );
  const boxLeftPct = ((CANVAS_W - boxWidth - BOX_MARGIN) / CANVAS_W) * 100;
  const boxWidthPct = (boxWidth / CANVAS_W) * 100;

  const runAction = async (action) => {
    setBusy(true);
    setActionError(null);
    try {
      const next = await action();
      if (next) applyInfo(next);
      return next;
    } catch (error) {
      setActionError(getErrorMessage(error));
      return null;
    } finally {
      setBusy(false);
    }
  };

  const handleLockIn = async () => {
    const next = await runAction(() =>
      api.lockInBackdropAdjust(generationId, {
        offset_seconds: offset,
        end_seconds: end,
        layout: { ...layout },
      }),
    );
    if (next) {
      applyInfo(next, { adoptStored: true });
      onLockedIn?.();
    }
  };

  const handleReset = async () => {
    setOffset(0);
    setEnd(null);
    setLayout(DEFAULT_LAYOUT);
    await runAction(() => api.resetBackdropAdjust(generationId));
  };

  const handlePresenterMetadata = (event) => {
    const video = event.currentTarget;
    if (video.videoWidth > 0 && video.videoHeight > 0) {
      setPresenterAspect(video.videoWidth / video.videoHeight);
    }
    const canvas = canvasRef.current;
    if (canvas && video.videoWidth > 0 && video.videoHeight > 0) {
      canvas.height = KEY_CANVAS_HEIGHT;
      canvas.width = Math.min(
        Math.round(KEY_CANVAS_HEIGHT * (video.videoWidth / video.videoHeight)),
        Math.round(KEY_CANVAS_HEIGHT * (CANVAS_W / (CANVAS_H * BOX_HEIGHT_FRACTION))),
      );
    }
    phaseResetRef.current = true;
    drawDirtyRef.current = true;
  };

  const handleStagePointerDown = (event) => {
    if (layout.scale >= 0.999) return;
    const stage = stageRef.current;
    if (!stage) return;
    const rect = stage.getBoundingClientRect();
    dragRef.current = {
      pointerId: event.pointerId,
      startX: event.clientX,
      startY: event.clientY,
      stageWidth: rect.width,
      stageHeight: rect.height,
      layout: { ...layout },
    };
    event.currentTarget.setPointerCapture?.(event.pointerId);
  };

  const handleStagePointerMove = (event) => {
    const drag = dragRef.current;
    if (!drag || drag.pointerId !== event.pointerId) return;
    const free = 1 - drag.layout.scale;
    if (free <= 0) return;
    const dx = (event.clientX - drag.startX) / drag.stageWidth / free;
    const dy = (event.clientY - drag.startY) / drag.stageHeight / free;
    setLayout({
      scale: drag.layout.scale,
      x: Math.min(1, Math.max(0, drag.layout.x + dx)),
      y: Math.min(1, Math.max(0, drag.layout.y + dy)),
    });
  };

  const handleStagePointerUp = (event) => {
    if (dragRef.current?.pointerId === event.pointerId) {
      dragRef.current = null;
    }
  };

  return (
    <section data-testid="backdrop-adjust-section" className="space-y-3">
      <GroupLabel>Adjust the backdrop</GroupLabel>
      <p className="text-sm text-muted-foreground">
        Line the demo up behind the character. Every change shows in the
        video at once — nothing is saved until you lock it in.
      </p>

      <div className="flex flex-col gap-3 lg:flex-row lg:items-stretch">
        <div className="inset-panel flex w-full flex-col gap-2 lg:max-w-[320px]">
          <div
            ref={stageRef}
            data-testid="backdrop-adjust-stage"
            className="relative aspect-[9/16] w-full overflow-hidden rounded-xl bg-black"
            onPointerDown={handleStagePointerDown}
            onPointerMove={handleStagePointerMove}
            onPointerUp={handleStagePointerUp}
          >
            {info.demo_url && layoutPlaced && (
              <video
                ref={fillVideoRef}
                src={mediaUrl(info.demo_url)}
                muted
                playsInline
                preload="auto"
                aria-hidden="true"
                className="pointer-events-none absolute inset-0 h-full w-full object-cover"
                style={{
                  filter: "blur(24px) brightness(0.88) saturate(0.85)",
                  transform: "scale(1.06)",
                }}
              />
            )}
            {info.demo_url && (
              <video
                ref={demoVideoRef}
                data-testid="backdrop-adjust-demo-video"
                src={mediaUrl(info.demo_url)}
                muted
                playsInline
                preload="auto"
                className="pointer-events-none absolute object-cover"
                style={{
                  left: `${rectLeftPct}%`,
                  top: `${rectTopPct}%`,
                  width: `${rectWidthPct}%`,
                  height: `${rectWidthPct}%`,
                }}
              />
            )}
            {info.presenter_url && (
              <>
                <video
                  ref={presenterVideoRef}
                  src={mediaUrl(info.presenter_url)}
                  playsInline
                  preload="auto"
                  aria-hidden="true"
                  onLoadedMetadata={handlePresenterMetadata}
                  onSeeked={() => {
                    drawDirtyRef.current = true;
                  }}
                  className="pointer-events-none absolute h-px w-px opacity-0"
                />
                <canvas
                  ref={canvasRef}
                  data-testid="backdrop-adjust-presenter-canvas"
                  width={Math.round(KEY_CANVAS_HEIGHT * (9 / 16))}
                  height={KEY_CANVAS_HEIGHT}
                  className="pointer-events-none absolute"
                  style={{
                    left: `${boxLeftPct}%`,
                    top: `${(1 - BOX_HEIGHT_FRACTION) * 100}%`,
                    width: `${boxWidthPct}%`,
                    height: `${BOX_HEIGHT_FRACTION * 100}%`,
                  }}
                />
              </>
            )}
            <div
              className="absolute inset-x-0 bottom-0 flex items-center gap-2 bg-black/55 px-2 py-1.5"
              onPointerDown={(event) => event.stopPropagation()}
            >
              <button
                type="button"
                data-testid="backdrop-adjust-play"
                aria-label={playing ? "Pause" : "Play"}
                onClick={() => setPlaying((current) => !current)}
                className="flex h-6 w-6 items-center justify-center rounded-full text-white"
              >
                {playing ? (
                  <Pause className="h-3.5 w-3.5" />
                ) : (
                  <Play className="h-3.5 w-3.5" />
                )}
              </button>
              <div className="h-1 flex-1 overflow-hidden rounded-full bg-white/25">
                <div
                  ref={progressRef}
                  className="h-full rounded-full bg-white"
                  style={{ width: "0%" }}
                />
              </div>
              <span
                ref={timeRef}
                className="text-[11px] tabular-nums text-white/85"
              >
                {formatTime(0)}
              </span>
            </div>
          </div>
          <p className="text-sm text-muted-foreground">
            The finished video, live — drag the demo inside it.
          </p>
          {downloadUrl && (
            <div>
              <Button variant="secondary" size="sm" asChild>
                <a href={downloadUrl} download>
                  <Download className="h-3.5 w-3.5" /> Download MP4
                </a>
              </Button>
            </div>
          )}
        </div>

        <div className="inset-panel flex min-w-0 flex-1 flex-col gap-4">
          <div className="space-y-2">
            <StepHeading index={1}>Place it</StepHeading>
            <div className="space-y-1">
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm">Demo size</span>
                <ValueChip>{Math.round(layout.scale * 100)}%</ValueChip>
              </div>
              <input
                type="range"
                min={30}
                max={100}
                step={1}
                value={Math.round(layout.scale * 100)}
                data-testid="backdrop-adjust-size"
                aria-label="Demo size"
                className="trim-range w-full"
                onChange={(event) =>
                  setLayout((current) => ({
                    ...current,
                    scale: Number(event.target.value) / 100,
                  }))
                }
              />
            </div>
            <p className="text-sm text-muted-foreground">
              Drag the demo in the video to move it. At full size it fills
              the frame.
            </p>
          </div>

          <div className="space-y-2">
            <StepHeading index={2}>Pick its stretch</StepHeading>
            <div className="space-y-1">
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm">Starts at</span>
                <ValueChip>{formatTime(offset)}</ValueChip>
              </div>
              <input
                type="range"
                min={0}
                max={demoDuration || 0}
                step={0.1}
                value={offset}
                data-testid="backdrop-adjust-offset"
                aria-label="Starts at"
                className="trim-range w-full"
                onChange={(event) => {
                  let next = Number(event.target.value);
                  if (end != null) next = Math.min(next, end - 0.1);
                  setOffset(Math.max(0, next));
                }}
              />
            </div>
            <div className="space-y-1">
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm">Ends at</span>
                <ValueChip>{formatTime(endDisplay)}</ValueChip>
              </div>
              <input
                type="range"
                min={0}
                max={demoDuration || 0}
                step={0.1}
                value={endDisplay}
                data-testid="backdrop-adjust-end"
                aria-label="Ends at"
                className="trim-range w-full"
                onChange={(event) => {
                  const next = Number(event.target.value);
                  if (next >= demoDuration) {
                    setEnd(null);
                  } else {
                    setEnd(Math.max(next, offset + 0.1));
                  }
                }}
              />
            </div>
            <div
              data-testid="backdrop-adjust-window-bar"
              className="relative h-2 w-full overflow-hidden rounded-full bg-[color:var(--hairline)]"
            >
              {segment && (
                <div
                  data-testid="backdrop-adjust-window-segment"
                  className="absolute inset-y-0 bg-[color:var(--brand-indigo)]"
                  style={{ left: `${segment.left}%`, width: `${segment.width}%` }}
                />
              )}
            </div>
            <p className="text-sm text-muted-foreground">
              Your video uses {formatTime(offset)} to {formatTime(endDisplay)}{" "}
              of the demo. Past the end, it loops back to the start.
            </p>
          </div>

          <div className="space-y-2">
            <StepHeading index={3}>Lock it in</StepHeading>
            <div>
              <Button
                size="sm"
                data-testid="backdrop-adjust-lock-in"
                disabled={busy || !settingsMoved}
                busy={busy}
                onClick={handleLockIn}
              >
                Lock in
              </Button>
            </div>
            <p className="text-sm text-muted-foreground">
              {busy
                ? "Locking in… this can take a few minutes."
                : settingsMoved
                  ? "Ready when you are — this look is what locks in."
                  : "Lock in wakes from your first change — you are already previewing."}
            </p>
            {actionError && (
              <p
                data-testid="backdrop-adjust-action-error"
                className="text-sm text-destructive-text"
              >
                {actionError}
              </p>
            )}
          </div>

          <div className="mt-auto flex flex-wrap items-center justify-between gap-2 border-t border-[color:var(--hairline)] pt-3">
            <p className="text-sm text-muted-foreground">
              Your video keeps its last locked-in look until you lock a new
              one.
            </p>
            <Button
              variant="link"
              size="sm"
              data-testid="backdrop-adjust-reset"
              disabled={busy}
              onClick={handleReset}
            >
              Reset
            </Button>
          </div>
        </div>
      </div>
    </section>
  );
}

export default BackdropAdjustSection;
