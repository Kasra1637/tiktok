import { useCallback, useEffect, useRef, useState } from "react";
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

function isDefaultLayout(layout) {
  return sameLayout(layout, DEFAULT_LAYOUT);
}

/**
 * The backdrop adjust step for one finished demo-backdrop render.
 *
 * The founder has watched the finished video; here the demo behind
 * the character can still be lined up with it: which moment of the
 * demo plays (the trim), and where the demo sits and how big it is
 * (the layout — the character's own seat never moves). The preview
 * standing in this section is the demo on its own, playing from the
 * picked moment; the browser cannot paint the true combined
 * picture, so the combined video is made on the server when
 * Preview is pressed, and Lock in makes exactly that previewed
 * video the saved one — no new render of the character is ever
 * made. Reset clears the stored settings back to untouched; the
 * saved video keeps its last locked-in look until a new preview
 * is locked in.
 *
 * The section reads its own state from the adjust endpoint and
 * renders nothing until that read says the render can be adjusted
 * (a finished backdrop render whose character clip was kept) — old
 * renders and every other kind simply never see it.
 */
export function BackdropAdjustSection({ generationId, onLockedIn }) {
  const [info, setInfo] = useState(null);
  const [offset, setOffset] = useState(0);
  const [layout, setLayout] = useState(DEFAULT_LAYOUT);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState(null);
  const demoVideoRef = useRef(null);
  const stageRef = useRef(null);
  const dragRef = useRef(null);

  const applyInfo = useCallback((next, { adoptStored = false } = {}) => {
    setInfo(next);
    if (next && adoptStored) {
      setOffset(next.offset_seconds || 0);
      setLayout(next.layout || DEFAULT_LAYOUT);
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

  const candidateState = info?.candidate?.state || "none";

  // While the server makes a preview, keep asking until it lands.
  useEffect(() => {
    if (candidateState !== "working") return undefined;
    const timer = setInterval(async () => {
      try {
        const next = await api.getBackdropAdjust(generationId);
        setInfo(next);
      } catch {
        /* the next tick asks again */
      }
    }, 3000);
    return () => clearInterval(timer);
  }, [candidateState, generationId]);

  // The demo preview plays from the picked moment and loops back
  // to it, so what stands in the stage is the demo as it will run.
  useEffect(() => {
    const video = demoVideoRef.current;
    if (!video) return;
    const seek = () => {
      try {
        video.currentTime = offset;
      } catch {
        /* metadata not ready yet; loadedmetadata seeks again */
      }
    };
    seek();
    video.addEventListener("loadedmetadata", seek);
    return () => video.removeEventListener("loadedmetadata", seek);
  }, [offset, info?.demo_url]);

  if (!info || !info.adjustable) return null;

  const demoDuration = info.demo_duration_seconds || 0;
  const deliveredDuration = info.delivered_duration_seconds || 0;
  const storedOffset = info.offset_seconds || 0;
  const storedLayout = info.layout || DEFAULT_LAYOUT;
  const candidate = info.candidate || { state: "none" };
  const settingsMoved =
    Math.abs(offset - storedOffset) > 0.001 || !sameLayout(layout, storedLayout);
  const candidateCurrent =
    candidate.state === "ready" &&
    Math.abs((candidate.offset_seconds || 0) - offset) < 0.001 &&
    sameLayout(candidate.layout, layout);
  const canLockIn = !busy && candidateCurrent;

  // The used window on the demo's own timeline: it starts at the
  // picked moment, runs for the delivered video's length, and
  // wraps to the demo's start when it runs past the end.
  const windowSegments = [];
  if (demoDuration > 0 && deliveredDuration > 0) {
    if (deliveredDuration >= demoDuration) {
      windowSegments.push({ left: 0, width: 100 });
    } else {
      const start = ((offset % demoDuration) + demoDuration) % demoDuration;
      const end = start + deliveredDuration;
      if (end <= demoDuration) {
        windowSegments.push({
          left: (start / demoDuration) * 100,
          width: (deliveredDuration / demoDuration) * 100,
        });
      } else {
        windowSegments.push({
          left: (start / demoDuration) * 100,
          width: ((demoDuration - start) / demoDuration) * 100,
        });
        windowSegments.push({
          left: 0,
          width: ((end - demoDuration) / demoDuration) * 100,
        });
      }
    }
  }

  const rectWidthPct = layout.scale * 100;
  const rectLeftPct = layout.x * (100 - rectWidthPct);
  const rectTopPct = layout.y * (100 - rectWidthPct);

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

  const handlePreview = () =>
    runAction(() =>
      api.previewBackdropAdjust(generationId, {
        offset_seconds: offset,
        layout: isDefaultLayout(layout) ? null : layout,
      }),
    );

  const handleLockIn = async () => {
    const next = await runAction(() => api.lockInBackdropAdjust(generationId));
    if (next) {
      applyInfo(next, { adoptStored: true });
      onLockedIn?.();
    }
  };

  const handleReset = async () => {
    setOffset(0);
    setLayout(DEFAULT_LAYOUT);
    await runAction(() => api.resetBackdropAdjust(generationId));
  };

  const handleDiscard = () =>
    runAction(() => api.discardBackdropAdjust(generationId));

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
        Line the demo up with the finished video: pick the moment it starts
        from, and where it sits behind the character. The preview below is
        the demo on its own, playing from your moment. Press Preview and
        the app makes the true combined video for you to watch — nothing
        is saved until you lock it in.
      </p>

      <div
        ref={stageRef}
        data-testid="backdrop-adjust-stage"
        className="relative aspect-[9/16] w-full max-w-[220px] overflow-hidden rounded-xl bg-black"
        onPointerDown={handleStagePointerDown}
        onPointerMove={handleStagePointerMove}
        onPointerUp={handleStagePointerUp}
      >
        {info.demo_url && (
          <video
            ref={demoVideoRef}
            data-testid="backdrop-adjust-demo-video"
            src={mediaUrl(info.demo_url)}
            muted
            autoPlay
            playsInline
            onEnded={(event) => {
              const video = event.currentTarget;
              try {
                video.currentTime = offset;
              } catch {
                /* a fresh seek lands on the next frame */
              }
              video.play().catch(() => {});
            }}
            className="absolute object-cover"
            style={{
              left: `${rectLeftPct}%`,
              top: `${rectTopPct}%`,
              width: `${rectWidthPct}%`,
              height: `${rectWidthPct}%`,
            }}
          />
        )}
      </div>
      <p className="text-sm text-muted-foreground">
        Drag the demo to move it. At full size it fills the frame, as it
        does today.
      </p>

      <div className="space-y-1">
        <div className="flex items-center justify-between gap-2">
          <span className="text-sm">Demo size</span>
          <span className="text-sm text-muted-foreground">
            {Math.round(layout.scale * 100)}%
          </span>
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

      <div className="space-y-1">
        <div className="flex items-center justify-between gap-2">
          <span className="text-sm">Demo starts at</span>
          <span className="text-sm text-muted-foreground">
            {formatTime(offset)}
          </span>
        </div>
        <input
          type="range"
          min={0}
          max={demoDuration || 0}
          step={0.1}
          value={offset}
          data-testid="backdrop-adjust-offset"
          aria-label="Demo starts at"
          className="trim-range w-full"
          onChange={(event) => setOffset(Number(event.target.value))}
        />
        <div
          data-testid="backdrop-adjust-window-bar"
          className="relative h-2 w-full overflow-hidden rounded-full bg-[color:var(--hairline)]"
        >
          {windowSegments.map((segment, index) => (
            <div
              key={index}
              data-testid="backdrop-adjust-window-segment"
              className="absolute inset-y-0 bg-[color:var(--brand-indigo)]"
              style={{ left: `${segment.left}%`, width: `${segment.width}%` }}
            />
          ))}
        </div>
        <p className="text-sm text-muted-foreground">
          The marked stretch is the part of the demo your video uses. Past
          the demo&apos;s end it starts again from the beginning.
        </p>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <Button
          size="sm"
          data-testid="backdrop-adjust-preview"
          disabled={busy || candidateState === "working"}
          onClick={handlePreview}
        >
          Preview
        </Button>
        <Button
          size="sm"
          data-testid="backdrop-adjust-lock-in"
          disabled={!canLockIn}
          onClick={handleLockIn}
        >
          Lock in
        </Button>
        {candidate.state === "ready" && (
          <Button
            size="sm"
            variant="ghost"
            data-testid="backdrop-adjust-discard"
            disabled={busy}
            onClick={handleDiscard}
          >
            Discard preview
          </Button>
        )}
        <Button
          size="sm"
          variant="ghost"
          data-testid="backdrop-adjust-reset"
          disabled={busy}
          onClick={handleReset}
        >
          Reset
        </Button>
      </div>

      {candidateState === "working" && (
        <p data-testid="backdrop-adjust-working" className="text-sm text-muted-foreground">
          Making your preview… this can take a few minutes.
        </p>
      )}
      {candidateState === "failed" && candidate.error && (
        <p data-testid="backdrop-adjust-error" className="text-sm text-destructive-text">
          {candidate.error}
        </p>
      )}
      {actionError && (
        <p data-testid="backdrop-adjust-action-error" className="text-sm text-destructive-text">
          {actionError}
        </p>
      )}

      {candidate.state === "ready" && candidate.url && (
        <div className="space-y-2">
          <p className="text-sm text-muted-foreground">
            Your preview — the true combined video. Lock in makes this
            exact video your saved one.
          </p>
          <video
            data-testid="backdrop-adjust-candidate-video"
            src={mediaUrl(candidate.url)}
            controls
            playsInline
            className="aspect-[9/16] w-full max-w-[220px] rounded-xl bg-black"
          />
        </div>
      )}

      <p className="text-sm text-muted-foreground">
        Reset puts the demo back at its start, filling the frame. Your
        video keeps its last locked-in look until you preview and lock
        in again.
      </p>
      {settingsMoved && candidate.state !== "ready" && (
        <p className="text-sm text-muted-foreground">
          Your changes are not in the video yet — preview them, then lock
          in.
        </p>
      )}
    </section>
  );
}

export default BackdropAdjustSection;
