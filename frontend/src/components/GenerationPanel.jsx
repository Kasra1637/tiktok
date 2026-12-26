import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Button } from "./ui/button";
import { Badge } from "./ui/badge";
import { StatusBadge } from "./StatusBadge";
import { Alert, AlertTitle, AlertDescription } from "./ui/alert";
import { api, getErrorMessage, mediaUrl, downloadMediaUrl, durableMediaUrl } from "../lib/api";
import { recordSignal } from "../lib/feedback";
import { directionDrifted } from "../lib/strategyStaleness";
import { PostKitSection } from "./PostKitSection";
import { PostedLinkSection } from "./PostedLinkSection";
import { CONTROL_CLASS } from "./formControls";
import {
  exceedsSinglePass, readPieceSeconds, singlePassCeiling,
} from "../lib/videoLength";
import {
  Clapperboard, AlertTriangle, Download, RotateCcw,
  Play, Info, Clock, Smartphone, Check, Sparkles, Monitor, Layers,
} from "lucide-react";
import { formatTime } from "../demoCta/constants";
import { GroupLabel } from "./SectionCard";
import { PickDropDown } from "./studio/PickSelect";
import { GenerateAnotherConfirmDialog } from "./studio/GenerateAnotherConfirmDialog";
import PlatformPreview from "./studio/PlatformPreview";

/**
 * Paid render progress — the same UI the mock preview used.
 *
 * Three stages, one progress bar, one checklist, and the checklist alone
 * carries the stages: there is no headline stage line above the bar, so
 * the current stage's name appears exactly once (Kasra, Nov 16 2026).
 *
 * The stages name what the backend is actually doing at that moment
 * (ADR 0170, Kasra's order): 'submitted' is our backend sending the
 * approved script to the provider; 'generating' without a persist in
 * flight is the provider rendering; 'generating' WITH one is our
 * durable save (download, trim, upload) — the row stays 'generating'
 * through both, so the persist job's state, served as the row's
 * persist_in_flight flag, is what separates them. The labels they
 * replaced lied: the checklist claimed "Stitching one clip" for the
 * entire provider wait, and its middle stage could never light.
 *
 * The state is carried in WORDS plus the elapsed time, never a percentage:
 * the old staged figure (25 / 85 / 100, read off the row's status alone)
 * sat at 85 for the entire provider wait however long it ran, claiming a
 * precision the system does not have (audit 2026-11-14, finding 5). The
 * bar is indeterminate for the same reason — it moves, it does not measure.
 * No mock frame, no replay, no hypothetical copy — this only renders while
 * a paid render is in flight.
 */
const STAGES = [
  "Sending your approved script",
  "Rendering your hook + story",
  "Saving your finished video",
];

function stageIndexFor(status, persistInFlight) {
  if (status === "submitted") return 0;
  if (status === "generating") return persistInFlight ? 2 : 1;
  return 0;
}

/** Elapsed time as m:ss — the honest measure of a wait whose total is unknown. */
function formatElapsed(ms) {
  const totalSeconds = Math.max(0, Math.floor(ms / 1000));
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = String(totalSeconds % 60).padStart(2, "0");
  return `${minutes}:${seconds}`;
}

function PaidRenderProgress({ status, modelName, videoUrl, startedAt, persistInFlight = false }) {
  // Done is the row's completed status only (Dec 5 2026): a provider
  // playback URL stands on the row while its status is still
  // 'generating', and the block used to flip itself done on that URL
  // alone — full bar, stages checked — while the panel still waited
  // on the save. The URL is the player's business, not the state's.
  const isDone = status === "completed";
  const stageIndex = isDone ? 3 : stageIndexFor(status, persistInFlight);
  // The wait's anchor: the row's own creation time when the server sent
  // one, else the moment this panel first showed the render. A poll
  // refresh hands back the same row with the same created_at, so the
  // clock never restarts mid-wait.
  const anchorRef = useRef(null);
  if (anchorRef.current === null) {
    const parsed = Date.parse(startedAt || "");
    anchorRef.current = Number.isFinite(parsed) ? parsed : Date.now();
  }
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (isDone) return undefined;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [isDone]);
  return (
    <div className="space-y-3" aria-live="polite" data-testid="paid-render-progress">
      <div className="flex items-center gap-3">
        <div
          role="progressbar"
          aria-label="Render progress"
          className="h-2 w-full flex-1 overflow-hidden rounded-full bg-[color:var(--indigo-8)]"
        >
          <div
            className={`h-full rounded-full bg-gradient-to-r from-[color:var(--brand-indigo)] to-[color:var(--brand-indigo-dark)] ${
              isDone ? "w-full" : "render-progress-fill"
            }`}
          />
        </div>
        {!isDone && (
          <span className="shrink-0 text-xs tabular-nums text-muted-foreground">
            {formatElapsed(now - anchorRef.current)} elapsed
          </span>
        )}
      </div>
      <ul className="space-y-1.5">
        {STAGES.map((label, i) => (
          <li
            key={label}
            className={`flex items-center gap-2 text-sm ${
              i < stageIndex
                ? "text-muted-foreground"
                : i === stageIndex
                  ? "font-semibold text-foreground"
                  : "text-muted-foreground"
            }`}
          >
            {i < stageIndex ? (
              <Check className="h-3.5 w-3.5 text-[color:var(--brand-indigo)]" />
            ) : (
              <span
                aria-hidden="true"
                className={`h-2 w-2 rounded-full ${
                  i === stageIndex
                    ? "bg-[color:var(--brand-indigo)]"
                    : "border border-current opacity-40"
                }`}
              />
            )}
            {label}
            {i === stageIndex && !isDone ? "…" : ""}
          </li>
        ))}
      </ul>
    </div>
  );
}

/**
 * The save budget the page holds a saving render to (Dec 5 2026):
 * the backend's own storage-retry request budgets 600s for this
 * same save, so a save the panel has watched longer than that is
 * not presented as a normal wait any more — the state reads stuck
 * (see the panel's renderState), the clock stops, and the panel
 * offers a check-again instead of "not stuck". The save itself is
 * bounded harder on the server (one persist execution is cut at
 * 1800s and lands as a named error), and the poll keeps
 * reconciling, so a save that lands late still flips the page to
 * finished on its own.
 */
const SAVE_STUCK_MS = 600_000;

/**
 * The one flight line (Dec 5 2026, Kasra's order): while a video
 * is being made or saved, the Generate button is not rendered at
 * all — this line stands in its seat, the state in words plus the
 * elapsed time, nothing to press. The clock anchors where the
 * phase began: the row's creation for the making, the row's
 * updated_at for the save (the anchor the long-save note uses).
 * In the stuck state the clock stops and the line names the state
 * plainly, with the panel's check-again beside it. While a
 * check-again is in flight the button stands busy on a checking
 * face (the live-walk fix, Dec 6 2026): a tap that only fired a
 * silent poll read as dead when the row was still saving, so the
 * tap now visibly acts until the re-read settles.
 */
function RenderFlightStatus({ state, startedAt, saveStartedAt, onCheckAgain, checking }) {
  const anchorRef = useRef({ state: null, ms: 0 });
  if (anchorRef.current.state !== state) {
    const parsed = Date.parse(
      (state === "saving" || state === "stuck" ? saveStartedAt : startedAt) || ""
    );
    anchorRef.current = {
      state,
      ms: Number.isFinite(parsed) ? parsed : Date.now(),
    };
  }
  const [now, setNow] = useState(() => Date.now());
  const ticking = state === "making" || state === "saving";
  useEffect(() => {
    if (!ticking) return undefined;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [ticking]);
  if (state === "stuck") {
    return (
      <div
        role="status"
        data-testid="render-flight-status"
        className="flex flex-wrap items-center gap-2 text-base text-muted-foreground"
      >
        <p>The save has run far longer than it should — it may be stuck.</p>
        <Button
          variant="secondary"
          size="sm"
          onClick={onCheckAgain}
          disabled={checking}
          busy={checking}
        >
          {checking ? "Checking the save…" : "Check again now"}
        </Button>
      </div>
    );
  }
  if (!ticking) return null;
  return (
    <p
      role="status"
      data-testid="render-flight-status"
      className="text-base text-muted-foreground"
    >
      {state === "saving" ? "Saving your finished video" : "Generating your video"}
      {" — "}
      {formatElapsed(now - anchorRef.current.ms)} elapsed
    </p>
  );
}

/**
 * The render. One request, one job, one file.
 *
 * A video is a hook and a middle in a single pass. There is no second job, no
 * extension and nothing to join, so this panel has one button and one output —
 * where it used to offer a second render for a length the model could not
 * reach in one pass. That path is gone from the server as well: a request past
 * the ceiling is refused with a 400 rather than split, because handing back a
 * file that is not the video the plan describes is worse than refusing it.
 * What is left for the founder is the demo they record and the close they add,
 * and saying so is part of this panel's job.
 *
 * The ready gate stays. It is the thing standing
 * between an unreviewed plan and the render, and nothing about making the
 * render a single job weakened it.
 *
 * A third thing stands there now, and it is built here rather than asked for:
 * the strategy. Without one the render falls back to a generic take with a name
 * in it, and nothing on screen said so — the founder would only find out from
 * the log. It is built automatically on the way to the render they actually
 * asked for, and the panel above shows the result for reading either before or
 * after.
 *
 * If that build fails, the render does NOT proceed. Sending a less specific
 * video than the founder believes they are getting, without being told, is the
 * same dishonesty as silently shortening the piece — which this panel already
 * refuses to do.
 */
const POLL_INTERVAL_MS = 6000;

// The arrival celebration's dot burst (ADR 0180): twelve small indigo
// dots placed around the finished frame, each with its own drift and
// delay, drawn by the gated .render-celebrate-dots rules in index.css.
// CSS-only — no library, no image — and purely decorative: the layer
// is aria-hidden and pointer-events-none, and it never stands between
// the founder and the video it marks.
const CELEBRATE_DOTS = [
  { left: "6%", top: "10%", dx: "-16px", dy: "-20px", delay: "0ms" },
  { left: "22%", top: "2%", dx: "-8px", dy: "-26px", delay: "60ms" },
  { left: "42%", top: "6%", dx: "2px", dy: "-24px", delay: "120ms" },
  { left: "63%", top: "2%", dx: "10px", dy: "-26px", delay: "40ms" },
  { left: "84%", top: "8%", dx: "18px", dy: "-20px", delay: "100ms" },
  { left: "95%", top: "30%", dx: "24px", dy: "-8px", delay: "160ms" },
  { left: "3%", top: "38%", dx: "-24px", dy: "-6px", delay: "140ms" },
  { left: "90%", top: "62%", dx: "22px", dy: "10px", delay: "200ms" },
  { left: "8%", top: "68%", dx: "-20px", dy: "12px", delay: "220ms" },
  { left: "30%", top: "94%", dx: "-6px", dy: "22px", delay: "180ms" },
  { left: "55%", top: "96%", dx: "6px", dy: "24px", delay: "80ms" },
  { left: "78%", top: "92%", dx: "16px", dy: "20px", delay: "240ms" },
];

/** localStorage key holding one project's chosen video model. */
function modelStorageKey(projectId) {
  return `studio-video-model:${projectId}`;
}

function resolutionStorageKey(projectId) {
  return `studio-video-resolution:${projectId}`;
}

/** localStorage keys holding one project's chosen backdrop stretch. */
function backdropOffsetStorageKey(projectId) {
  return `studio-backdrop-offset:${projectId}`;
}

function backdropEndStorageKey(projectId) {
  return `studio-backdrop-end:${projectId}`;
}

export function GenerationPanel({ project, onGenerationChange, onProjectChange, hasUnsavedEdits = false, onNavigate, onRenderActionChange, onReviewNote }) {
  const [models, setModels] = useState(null);
  const [modelError, setModelError] = useState(null);
  const [modelRetry, setModelRetry] = useState(0);
  const [selectedModel, setSelectedModel] = useState("");  const [generation, setGeneration] = useState(null);
  // A per-render resolution override, only for models that offer a choice.
  // "" means the catalog default; anything else must be one of the model's
  // supported_resolutions or the server refuses the render.
  const [selectedResolution, setSelectedResolution] = useState("");
  // The backdrop stretch (Dec 17 2026, Kasra's order): which
  // stretch of the picked demo plays behind the presenter, chosen
  // here — in the section that renders — rather than after the
  // fact. A per-render choice like the resolution: held per
  // project in localStorage, and sent on the render request only
  // when it carries something. 0 is the demo's start; a null end
  // is its full length.
  const [backdropOffset, setBackdropOffset] = useState(0);
  const [backdropEnd, setBackdropEnd] = useState(null);
  // The picked demo's own length, read from the asset library —
  // the sliders' range and the helper line's end when no end is
  // picked. 0 is "not read yet" (or unreadable): no stretch
  // controls stand on a length nobody knows.
  const [backdropDemoDuration, setBackdropDemoDuration] = useState(0);
  const [backdropPickBusy, setBackdropPickBusy] = useState(false);
  const [busy, setBusy] = useState(false);
  // Set when the finished clip cannot be played inline, so the panel replaces a
  // dead-looking player with the truth instead of leaving a dead control.
  const [previewBroken, setPreviewBroken] = useState(false);
  const [retryingPreview, setRetryingPreview] = useState(false);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);
  const [retryingStorage, setRetryingStorage] = useState(false);
  // The branded re-roll confirmation (ADR 0212): while a second render
  // waits on the founder's answer, this holds the ask and the ref holds
  // the waiting click's resolver. Opening the dialog spends nothing;
  // cancelling, closing or unmounting resolves the wait as a refusal.
  const [rerollConfirm, setRerollConfirm] = useState(false);
  const rerollConfirmResolveRef = useRef(null);
  const settleRerollConfirm = (answer) => {
    const resolve = rerollConfirmResolveRef.current;
    rerollConfirmResolveRef.current = null;
    setRerollConfirm(false);
    resolve?.(answer);
  };
  useEffect(() => () => {
    rerollConfirmResolveRef.current?.(false);
    rerollConfirmResolveRef.current = null;
  }, []);
  const timer = useRef(null);
  const generationRef = useRef(null);
  // Keep generationRef current so visibility resumes can read the live row
  // without re-subscribing.
  useEffect(() => { generationRef.current = generation; }, [generation]);

  const projectId = project?.id;
  const ready = project?.status === "ready_for_generation";
  // The render gate refuses words that cannot be spoken in the piece's seconds,
  // and that verdict is recomputed from the live plan — so the button has to
  // answer to it too. Without this the founder clicks an enabled Generate into
  // a 409, which is the gate working and the UI lying about it.
  const overflowBlocked = (project?.spoken_overflow?.dropped_chars || 0) > 0;
  // The demo backdrop with no demo picked (Dec 2 2026, Kasra's
  // order): the demo has to be picked BEFORE the render — it is
  // composited behind the presenter when the render lands — so
  // Generate blocks here with the plain line below, and nothing
  // submits. The submit refuses the same state with the same words
  // for any caller that gets past this.
  const backdropDemoMissing =
    project?.backdrop_mode === "demo" &&
    !String(project?.backdrop_demo_asset_id || "").trim();
  const blocked = overflowBlocked || backdropDemoMissing;
  // The backdrop panel's own readings of the same project fields:
  // the picked demo's id (the duration read below keys on it) and
  // the stretch's standing display values — the end as the demo's
  // own length while none is picked, and the marked window on the
  // demo's timeline, the adjust section's own arithmetic.
  const backdropDemoAssetId = String(project?.backdrop_demo_asset_id || "").trim();
  const backdropEndDisplay = backdropEnd ?? backdropDemoDuration;
  const backdropSegment =
    backdropDemoDuration > 0
      ? {
          left: (backdropOffset / backdropDemoDuration) * 100,
          width:
            (Math.max(0, backdropEndDisplay - backdropOffset) /
              backdropDemoDuration) * 100,
        }
      : null;
  // The length this project will render at, and whether the selected model
  // can do it in one pass. Shown before the click because the endpoint
  // refuses anything longer with a 400: the founder should read that here
  // rather than spend a click to meet a raw error body. It is a
  // prediction, not the guarantee — the endpoint still decides. Computed
  // here, beside the other gates, because the readiness state below
  // answers to it too.
  const capability = models?.models?.find((m) => m.key === selectedModel);
  const pieceSeconds = readPieceSeconds(project, null);
  const ceiling = singlePassCeiling(capability);
  const tooLong = exceedsSinglePass(pieceSeconds, capability);
  // A render follows the strategy, so one must exist and must match the plan it
  // was built from. Both checks are the same ones the server makes, so the
  // button is disabled for the real reason instead of letting the founder click
  // into a 409 and wondering what they did wrong.
  //
  // Presence is judged by CONTENT, not by the object's truthiness: the server
  // sends an empty object rather than null for a project with no strategy, and
  // {} is truthy in JS, so `!project.strategy` is false for exactly the
  // projects that need one.
  const hasStrategy = Boolean(project?.strategy?.hook_line);
  const staleStrategy = hasStrategy && project?.strategy_is_current === false;
  // The angle is required: the strategy and the render are built around it.
  // Judged on the saved project, matching the server — the wizard's picked
  // value reaches the row through the normal save before anything here runs.
  const noAngle = !project?.content_angle_id;
  // Same drift the strategy panel names: strategy_is_current only tracks plan
  // versions, so an angle change after the build would otherwise render a
  // strategy describing the wrong video.
  const angleStale =
    hasStrategy &&
    (project?.strategy?.content_angle_id || "") !== (project?.content_angle_id || "");
  // Direction drift, the same ground the strategy panel names (ADR 0142):
  // the saved direction no longer matches the snapshot the strategy was
  // built against (ADR 0133), so the strategy describes a scene the render
  // would no longer follow. A strategy with no snapshot is missing
  // history, not drifted.
  const directionStale = hasStrategy && directionDrifted(project);
  const strategyReady = hasStrategy && !staleStrategy && !angleStale && !directionStale;
  // A rebuild is owed whenever a strategy exists but no longer matches what
  // it would render: the plan moved after the build (staleStrategy), the
  // angle did (angleStale) or the direction did (directionStale). The
  // remedies below offer exactly that rebuild —
  // except with no angle picked at all, where the standing remedy is the
  // angle pick itself and the disabled button stays as the gate it names.
  const rebuildRequired = !noAngle && (staleStrategy || angleStale || directionStale);
  // The same one-action rule before a strategy exists at all: the render
  // follows the strategy, so without one the generate control cannot
  // function — it stays unrendered beside the strategy panel's bright
  // build control, and the note below names the step. The no-angle state
  // is carved out: there the standing remedy is the angle pick itself,
  // and the disabled button stays as the gate that names it.
  const strategyMissing = !noAngle && !hasStrategy;

  // The presenter must be the founder's own face. Judged by the asset KIND on
  // what is attached, matching the server: a project can legitimately hold other
  // rows, and an attached photo of the wrong kind is still no presenter.
  const noPhoto = !(project?.assets || []).some(
    (a) => String(a?.kind || "").trim().toLowerCase() === "character_reference"
  );

  // A saved plan that stands un-readied (Kasra's stuck render, Dec 5
  // 2026): the backend withdraws the approval on ANY content save, and
  // several saves land outside the wizard's own save handler — the hook
  // swap, the clearer-hook rewrite — which is the one handler that
  // re-marks, so a project can sit at draft with its plan saved, every
  // other render condition green, and no control anywhere that
  // re-readies it: the save remedy below only scrolls, and regenerating
  // the plan would throw the edit away. This state is the way back —
  // Generate stands enabled, and its click re-marks first (see
  // handleGenerate). It is deliberately narrower than "not ready":
  // unsaved edits still owe their save, and every other gate keeps its
  // own block, so this holds only when nothing else is owed at all.
  const readyOnGenerate =
    !ready && !hasUnsavedEdits && strategyReady && !noPhoto && !noAngle &&
    !blocked && !tooLong && Boolean(projectId);

  // The plan itself is not saved yet (a content edit returns the project
  // to draft), so saving it is the one action that unblocks the render.
  // Named once so the remedy below and the generate gate further down
  // cannot drift apart: where this holds, the remedy is the only primary
  // action the panel shows (Kasra's one-action rule, extended to the
  // un-saved plan on Nov 14 — a greyed Generate stacked on the bright
  // save remedy read as two competing actions). The saved-but-un-readied
  // plan above is carved out: its edits are already saved, so a save
  // remedy there would be a dead end, and its way back is Generate.
  const planSaveRequired =
    !ready && !noPhoto && !noAngle && !staleStrategy && !angleStale && !directionStale &&
    !readyOnGenerate;

  // Every refusal the panel can name must also name its remedy. Since
  // ADR 0229 the remedies are only the ones this same step can act on:
  //   hasUnsavedEdits -> save edits on Review & submit (same page)
  //   angleStale      -> rebuild the strategy on Review & submit (same page)
  //   staleStrategy   -> rebuild the strategy on Review & submit (same page)
  //   directionStale  -> rebuild the strategy on Review & submit (same page)
  //   !ready          -> Review & submit (same page, save the plan) —
  //                      except the saved-but-un-readied plan
  //                      (readyOnGenerate), whose remedy is Generate
  //                      itself, so no remedy stands for it
  // A gap that lives on another step (no angle picked, no presenter
  // photo) is named by the panel's own alert in words, and the founder
  // walks there by the rail segments or the sticky bar — the panel
  // carries no jump to another step, so a block here is a named guard,
  // never a wall with a stranger's button on it. Anything the panel
  // cannot name here (overflow, camera-incompatible, tooLong, model
  // load) is self-evident from its own alert, so it needs no remedy.
  const remedies = [];
  if (!noAngle && (angleStale || staleStrategy || directionStale)) {
    // One label for the rebuild everywhere it is offered (the strategy
    // panel's button reads the same): the reason it is owed lives in the
    // alert above, and two phrasings of one action read as two actions.
    // It wears Sparkles, the same icon as the sticky bar's rebuild
    // action — never Play, which is Generate's signature (ADR 0144): a
    // Play on the rebuild made it read as Generate renamed (Kasra's
    // screenshot, Nov 14).
    remedies.push({ label: "Rebuild strategy", action: "rebuild-strategy", icon: "sparkles" });
  }
  if (planSaveRequired) {
    remedies.push({ label: "Review and save the plan", action: "save-edits" });
  }

  // One click, one render. The key identifies a single INTENT to render and is
  // reused for every retry of that intent, then cleared the moment a render
  // lands so "Generate another" gets a fresh one and can still bill.
  //
  // This is the half that matters: the server refusing a repeat only helps if
  // the repeat carries the same key. Minting a new one per click would close the
  // network-retry hole and leave the double-tap wide open, which is the one a
  // founder actually hits.
  const intentKey = useRef(null);

  useEffect(() => {
    let cancelled = false;
    setModels(null);
    setModelError(null);
    api
      .getStudioVideoModels()
      .then((data) => {
        if (cancelled) return;
        setModels(data);
        // The choice survives a reload, per project. A comparison run on a
        // since-removed model used to revert to the default on refresh, so
        // the founder could pay for a clip on a model they had already
        // switched away from. A saved key the server no longer offers —
        // minimax-h3-max after ADR 0327, say — falls back to the default
        // rather than sticking the select on a model that cannot render.
        let saved = "";
        try {
          saved = projectId ? window.localStorage.getItem(modelStorageKey(projectId)) || "" : "";
        } catch {
          saved = "";
        }
        const offered = (data.models || []).some((m) => m.key === saved);
        const nextModel = offered ? saved : data.default || "";
        setSelectedModel(nextModel);
        // Same rule for the resolution choice, validated against the model
        // actually selected: a saved value from another model (or a retired
        // option) falls back to that model's default rather than sticking.
        try {
          if (projectId) {
            const resSaved = window.localStorage.getItem(resolutionStorageKey(projectId)) || "";
            const caps = (data.models || []).find((m) => m.key === nextModel);
            if ((caps?.supported_resolutions || []).includes(resSaved)) {
              setSelectedResolution(resSaved);
            }
          }
        } catch {
          /* a choice that does not persist is still a choice for this render */
        }
      })
      .catch((err) => {
        if (!cancelled) setModelError(getErrorMessage(err));
      });
    return () => {
      cancelled = true;
    };
  }, [projectId, modelRetry]);

  // The saved stretch survives a reload, per project, under the
  // same rule as the model and resolution choices above: a value
  // that is not a usable number reads as no stretch at all.
  useEffect(() => {
    let offset = 0;
    let end = null;
    try {
      if (projectId) {
        const rawOffset = window.localStorage.getItem(backdropOffsetStorageKey(projectId));
        const parsedOffset = rawOffset === null ? NaN : Number(rawOffset);
        if (Number.isFinite(parsedOffset) && parsedOffset > 0) offset = parsedOffset;
        const rawEnd = window.localStorage.getItem(backdropEndStorageKey(projectId));
        const parsedEnd = rawEnd === null ? NaN : Number(rawEnd);
        if (Number.isFinite(parsedEnd) && parsedEnd > 0) end = parsedEnd;
      }
    } catch {
      /* a stretch that does not persist is still a stretch for this render */
    }
    setBackdropOffset(offset);
    setBackdropEnd(end);
  }, [projectId]);

  // The picked demo's length, from the same library read the
  // wizard's own demo label resolves from: the asset list for
  // the project's app, matched on the frozen pick's id. Without
  // it the stretch controls have no range to offer, so they
  // stand down — the pick above and the missing-demo line keep
  // their say either way.
  const backdropProfileId = project?.brand_profile_id || "";
  useEffect(() => {
    if (project?.backdrop_mode !== "demo" || !backdropDemoAssetId || !backdropProfileId) {
      setBackdropDemoDuration(0);
      return undefined;
    }
    let cancelled = false;
    api
      .getAssets(backdropProfileId)
      .then((data) => {
        if (cancelled) return;
        const asset = (data.assets || []).find((entry) => entry.id === backdropDemoAssetId);
        const duration = Number(asset?.duration_seconds || 0);
        setBackdropDemoDuration(Number.isFinite(duration) && duration > 0 ? duration : 0);
      })
      .catch(() => {
        if (!cancelled) setBackdropDemoDuration(0);
      });
    return () => {
      cancelled = true;
    };
  }, [project?.backdrop_mode, backdropDemoAssetId, backdropProfileId]);

  // schedulePoll is declared BEFORE the effect that depends on it. A dependency
  // array is evaluated during render, so listing this effect above the `const`
  // read the binding in its temporal dead zone and threw a ReferenceError on
  // every mount — which the app-wide ErrorBoundary turned into a blank screen
  // on every route. scripts/check-render-smoke.cjs mounts this component, so
  // that class of ordering mistake fails the gate instead of shipping.
  //
  // Consecutive poll failures and the generation they belong to. A
  // rate-limited poll is NEVER counted as an outage failure and NEVER
  // escalates the banner — 429 means the render is healthy at the
  // provider (see server ADR 0061: 429 is throttling, never a render
  // failure).
  //
  // The panel NEVER permanently stops watching a live render (ADR
  // 0171, reversing the old budgets). The retired rule stopped after
  // 20 consecutive 429s (~2 minutes of sustained throttling) or 5
  // consecutive failures — well inside a normal long render — and
  // left the founder on a frozen in-flight stage while the backend
  // finished the render into History. Throttling slows the CHECK,
  // not the render, so failures now only stretch the interval: 429s
  // grow it per consecutive throttle (capped at 60s), a run of
  // generic failures settles to a slower cadence, and the first
  // success resets both counters and the cadence. From the third
  // consecutive failure of either kind the panel says so — a stall
  // notice with a check-again button — instead of silently slowing.
  // Polling stops only on a terminal row status.
  //
  // The poll chain is the only thing that flips the panel off the in-flight stage. If the
  // chain dies — tab backgrounded past browser timer floors, unmount, a
  // missed timeout — the founder is left staring at a frozen bar while the
  // backend keeps rendering and History later shows the clip completed.
  // So every generation advance re-arms the chain, and a visibility return
  // forces an immediate poll: the first poll after the tab returns the
  // terminal row, not another silent wait.
  const pollFailures = useRef(0);
  const poll429s = useRef(0);
  const pollingId = useRef(null);
  const [pollStalled, setPollStalled] = useState(false);

  // The arrival celebration (ADR 0180): a one-shot marking of the
  // moment THIS panel watches its own render finish — the row it has
  // been polling flips from submitted/generating to completed. It
  // fires on that observed transition alone: never when the panel
  // mounts already showing a finished video, never on a re-render or
  // a later poll, and never when the storage retry completes a row
  // that was already completed. The state clears itself after 2.8s;
  // the motion itself lives in index.css under the reduced-motion
  // gate, so under reduced motion nothing plays and the video simply
  // appears.
  const [celebrating, setCelebrating] = useState(false);
  const prevGenerationRef = useRef(null);
  useEffect(() => {
    const prev = prevGenerationRef.current;
    prevGenerationRef.current = generation;
    if (!prev || !generation) return;
    const wasInFlight = prev.status === "submitted" || prev.status === "generating";
    if (wasInFlight && generation.status === "completed" && prev.id === generation.id) {
      setCelebrating(true);
    }
  }, [generation]);
  useEffect(() => {
    if (!celebrating) return undefined;
    const t = setTimeout(() => setCelebrating(false), 2800);
    return () => clearTimeout(t);
  }, [celebrating]);

  const onPollSettled = useCallback((updated) => {
    setGeneration(updated);
    onGenerationChange?.(updated);
    return updated.status === "submitted" || updated.status === "generating";
  }, [onGenerationChange]);

  // A posted-link or verdict save from the section below the
  // Demo + CTA button: the patch merges into the panel's row and
  // rides up like a poll's update, so the page and History read
  // the same record.
  const handlePostedUpdated = useCallback((id, patch) => {
    setGeneration((current) => {
      if (!current || current.id !== id) return current;
      const next = { ...current, ...patch };
      onGenerationChange?.(next);
      return next;
    });
  }, [onGenerationChange]);

  const pollOnce = useCallback(async (id) => {
    try {
      const updated = await api.pollGeneration(id);
      pollFailures.current = 0;
      poll429s.current = 0;
      setPollStalled(false);
      if (onPollSettled(updated)) {
        schedulePollRef.current?.(id);
      }
    } catch (err) {
      if (err?.response?.status === 429) {
        poll429s.current += 1;
        try {
          const data = await api.getGenerations({ studio_project_id: projectId, limit: 1, exclude_segment_role: "demo_cta" });
          const newest = data.generations?.[0] || null;
          if (newest && newest.id !== id) {
            onPollSettled(newest);
            if (newest.status === "submitted" || newest.status === "generating") {
              schedulePollRef.current?.(newest.id);
            }
            return;
          }
          if (newest && newest.id === id && newest.status !== "submitted" && newest.status !== "generating") {
            onPollSettled(newest);
            return;
          }
        } catch {
          /* best-effort */
        }
        // No cap on consecutive throttles (ADR 0171): the interval
        // stretches per 429 in schedulePoll and the panel keeps
        // watching; from the third, the stall notice says checks are
        // being slowed. A success resets the cadence.
        if (poll429s.current >= 3) setPollStalled(true);
        schedulePollRef.current?.(id);
        return;
      }
      // Transient failures never retire the view either (ADR 0171):
      // the render may still be running, so the chain keeps firing —
      // at a slower cadence once the run is sustained, with the stall
      // notice up — until a check lands or the row turns terminal.
      pollFailures.current += 1;
      if (pollFailures.current >= 3) setPollStalled(true);
      schedulePollRef.current?.(id);
    }
  }, [onPollSettled, projectId]);

  const schedulePoll = useCallback((id) => {
    if (pollingId.current !== id) {
      pollingId.current = id;
      pollFailures.current = 0;
      poll429s.current = 0;
      setPollStalled(false);
    }
    if (timer.current) clearTimeout(timer.current);
    const delay = poll429s.current > 0
      ? Math.min(POLL_INTERVAL_MS * (1 + poll429s.current), 60_000)
      : pollFailures.current >= 3
        ? POLL_INTERVAL_MS * 2
        : POLL_INTERVAL_MS;
    timer.current = setTimeout(() => {
      pollOnce(id);
    }, delay);
  }, [pollOnce]);

  // Keep the ref current so pollOnce (which runs outside render) always calls
  // the latest scheduler.
  const schedulePollRef = useRef(schedulePoll);
  schedulePollRef.current = schedulePoll;

  // The check-again behind every "Check again now" / "Check the save
  // again" seat (live-walk fix, Dec 6 2026): the tap used to fire one
  // silent poll, and when the row was still in flight nothing on
  // screen changed, so the tap read as dead. The tap now stands a
  // checking face — here and on the wizard bar, which registers this
  // same state — until the re-read settles, holding the face for a
  // brief minimum so even an instant answer visibly lands; the state
  // the poll settles is then read true from the server, as before.
  const [checkingSave, setCheckingSave] = useState(false);
  const checkingSaveRef = useRef(false);
  const panelMountedRef = useRef(true);
  useEffect(() => () => { panelMountedRef.current = false; }, []);
  const checkSaveAgain = useCallback(async () => {
    const current = generationRef.current;
    if (!current || checkingSaveRef.current) return;
    checkingSaveRef.current = true;
    setCheckingSave(true);
    const started = Date.now();
    try {
      await pollOnce(current.id);
    } finally {
      const remaining = 600 - (Date.now() - started);
      if (remaining > 0) {
        await new Promise((resolve) => setTimeout(resolve, remaining));
      }
      checkingSaveRef.current = false;
      if (panelMountedRef.current) setCheckingSave(false);
    }
  }, [pollOnce]);

  // A backgrounded tab throttles every setTimeout to minutes; when the
  // founder returns the chain may already be dead. Force one poll on
  // visibility return, and re-arm the chain if the row is still in flight.
  useEffect(() => {
    const resumePolling = () => {
      if (document.visibilityState !== "visible") return;
      const current = generationRef.current;
      if (!current || (current.status !== "submitted" && current.status !== "generating")) return;
      pollOnce(current.id);
    };
    document.addEventListener("visibilitychange", resumePolling);
    return () => document.removeEventListener("visibilitychange", resumePolling);
  }, [pollOnce]);

  // Adopt the newest generation for this project, and stop polling a
  // finished one so a completed video is not re-checked forever.
  useEffect(() => {
    let cancelled = false;
    async function load() {
      if (!projectId) return;
      try {
        const data = await api.getGenerations({ studio_project_id: projectId, limit: 1, exclude_segment_role: "demo_cta" });
        if (cancelled) return;
        const newest = data.generations?.[0] || null;
        setGeneration(newest);
        if (newest && (newest.status === "submitted" || newest.status === "generating")) {
          schedulePoll(newest.id);
        }
      } catch {
        /* a project with no generations yet is normal */
      }
    }
    load();
    return () => {
      cancelled = true;
      if (timer.current) clearTimeout(timer.current);
    };
  }, [projectId, schedulePoll]);

  // A HeyGen render that the polling chain died on leaves the panel frozen
  // on the in-flight stage while History shows completed. Re-arm the chain whenever the
  // panel mounts or the project changes and the newest row is still in
  // flight: this catches the "reload kept showing the message" case, where
  // getGenerations returned the in-flight row but the fetch died before
  // schedulePoll ran.
  useEffect(() => {
    const current = generation;
    if (!current) return;
    if (current.status !== "submitted" && current.status !== "generating") return;
    if (!timer.current) {
      schedulePoll(current.id);
    }
  }, [generation, schedulePoll]);


  // A new render's preview starts unbroken: a load error on the previous
  // clip must not hide this one's player before it has even been tried.
  const trackedGenerationId = generation?.id || "";
  useEffect(() => {
    setPreviewBroken(false);
  }, [trackedGenerationId]);

  // The backdrop pick's write from this seat: the same project
  // field the Audience & template step's pick writes, through
  // the same project save, with the settled row adopted up —
  // the mark-ready write's pattern. One field, one state: a
  // flip here is the flip the direction step reads, and the
  // server's own read-time rules (the strategy going stale,
  // the fixed camera) follow it exactly as they follow the
  // other seat's.
  const applyBackdropMode = async (value) => {
    if (!projectId || backdropPickBusy) return;
    setBackdropPickBusy(true);
    setError(null);
    try {
      const settled = await api.updateStudioProject(projectId, { backdrop_mode: value }, project?.edit_revision);
      if (settled) onProjectChange?.(settled);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setBackdropPickBusy(false);
    }
  };

  const persistBackdropOffset = (value) => {
    try {
      if (!projectId) return;
      if (value > 0) window.localStorage.setItem(backdropOffsetStorageKey(projectId), String(value));
      else window.localStorage.removeItem(backdropOffsetStorageKey(projectId));
    } catch {
      /* a stretch that does not persist is still a stretch for this render */
    }
  };

  const persistBackdropEnd = (value) => {
    try {
      if (!projectId) return;
      if (value != null) window.localStorage.setItem(backdropEndStorageKey(projectId), String(value));
      else window.localStorage.removeItem(backdropEndStorageKey(projectId));
    } catch {
      /* a stretch that does not persist is still a stretch for this render */
    }
  };

  // The stretch sliders keep the adjust section's own rules:
  // the start never reaches the end, and an end dragged to the
  // demo's own length is no end at all — the full stretch.
  const handleBackdropOffsetChange = (event) => {
    let next = Number(event.target.value);
    if (backdropEnd != null) next = Math.min(next, backdropEnd - 0.1);
    next = Math.max(0, next);
    setBackdropOffset(next);
    persistBackdropOffset(next);
  };

  const handleBackdropEndChange = (event) => {
    const next = Number(event.target.value);
    const resolved =
      next >= backdropDemoDuration
        ? null
        : Math.max(next, backdropOffset + 0.1);
    setBackdropEnd(resolved);
    persistBackdropEnd(resolved);
  };

const handleGenerate = async () => {
    if (generation?.status === "submission_unknown") return;
    let revision = project?.edit_revision;
    // The saved-but-un-readied plan (readyOnGenerate above): this click
    // is its way back. Marking ready re-checks every requirement on the
    // server and refuses with named reasons; a refusal surfaces here as
    // the panel's error and nothing generates. On success the settled
    // row is adopted and the generate below runs in the same click, so
    // the founder approves the exact saved words they are standing on —
    // the review the un-ready rule exists to force, without a control
    // that exists only to say "I saw it".
    if (!ready && readyOnGenerate) {
      setBusy(true);
      setError(null);
      setNotice(null);
      try {
        const settled = await api.markProjectReady(projectId, project?.edit_revision);
        if (settled) {
          revision = settled.edit_revision;
          onProjectChange?.(settled);
        }
      } catch (err) {
        setError(getErrorMessage(err));
        setBusy(false);
        return;
      }
      setBusy(false);
    }
    // "Generate another" runs a second render on a video the founder has
    // already seen. Idempotency stops accidental duplicates of one click, not a
    // deliberate click the founder did not mean, so a re-roll asks first — in
    // the branded dialog (ADR 0212), not the browser's confirm box: the
    // click waits on the promise the dialog settles, so the ask itself
    // spends nothing. One click when there is nothing to lose, two when
    // there is work on it.
    if (Boolean(generation)) {
      const confirmed = await new Promise((resolve) => {
        rerollConfirmResolveRef.current = resolve;
        setRerollConfirm(true);
      });
      if (!confirmed) return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    // "Generate another" re-rolls a video the founder has already seen, which
    // is the rework signal. A first generation is not rework, and a retry is a
    // recovery from a failure rather than a judgment about the result, so
    // neither is recorded.
    const isReroll = Boolean(generation);
    try {
      if (!intentKey.current) {
        intentKey.current =
          typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
            ? crypto.randomUUID()
            : `render-${projectId}-${Date.now()}-${Math.random().toString(36).slice(2)}`;
      }
      // No strategy is built here. This path used to build one and render in
      // the same click, which made the "read the strategy" copy above cosmetic:
      // the founder never got a chance to see it before the render went.
      // Building is a separate, text-only action on HookContinuityPanel
      // directly above this one, and the button below stays disabled until a
      // current strategy exists, so the review is a real step rather than a
      // race the founder loses.
      //
      // No duration is sent. The length is computed from the template, the
      // project carries it, and the response has no plan to return because
      // there is no second pass to arrange - so there is nothing here to
      // reconcile afterwards and nothing to warn about.
      //
      // Resolution IS sent, but only an explicit pick: omitted means the
      // model's catalog default, so a default change server-side never needs
      // a client change to follow it.
      const created = await api.generateVideo(projectId, {
        model: selectedModel || undefined,
        resolution: selectedResolution || undefined,
        // The silent pick (ADR 0246): audio off, sent only when it is
        // off — an explicit true could hand a model a field its
        // catalog does not list. The server forces the same off for
        // a silent project, so retries keep the pick too.
        ...(project?.voice_mode === "silent" ? { generate_audio: false } : {}),
        // The backdrop stretch, sent only when it carries
        // something (Dec 17 2026): an untouched stretch sends
        // nothing and the demo plays whole, as renders always
        // have. The server freezes what it is sent onto the
        // row, beside the frozen pick, for the composite.
        ...(project?.backdrop_mode === "demo" && backdropOffset > 0
          ? { backdrop_offset_seconds: backdropOffset }
          : {}),
        ...(project?.backdrop_mode === "demo" && backdropEnd != null
          ? { backdrop_end_seconds: backdropEnd }
          : {}),
        idempotency_key: intentKey.current,
        expected_revision: revision,
      });
      // The intent is spent. A later deliberate re-roll mints its own key, so
      // this only ever suppresses a genuine duplicate of THIS render.
      intentKey.current = null;
      setGeneration(created);
      onGenerationChange?.(created);
      if (isReroll) {
        recordSignal("video_regenerated", "regenerated", {
          studio_project_id: projectId,
          generation_id: created.id,
          template_id: created.template_id,
          brand_profile_id: created.brand_profile_id,
        });
      }
      if (created.status !== "submission_unknown") schedulePoll(created.id);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const handleRetry = async () => {
    setBusy(true);
    setError(null);
    try {
      const created = await api.retryGeneration(generation.id);
      setGeneration(created);
      onGenerationChange?.(created);
      schedulePoll(created.id);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const handleRetryStorage = async () => {
    if (!generation) return;
    setRetryingStorage(true);
    setError(null);
    try {
      const saved = await api.retryGenerationStorage(generation.id);
      // The endpoint returns only the save result, so re-read the row: the
      // alert above keys off storage_error, and only a fresh read clears it.
      const fresh = await api.getGeneration(generation.id);
      setGeneration(fresh);
      onGenerationChange?.(fresh);
      // "Durable copy saved." was a lie in one case. When the cloud upload fails
      // the server falls back to serving the local file, and on this host local
      // means the container's ephemeral disk -- so the clip plays now and is
      // gone on the next deploy. That is not a durable save, and the founder
      // has to be the one who decides whether to spend a retry on it.
      const degraded = saved?.storage_error || fresh?.storage_error || "";
      setNotice(
        degraded
          ? `Saved, but not durably: ${degraded}`
          : "Durable copy saved."
      );
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setRetryingStorage(false);
    }
  };

  // A preview error is often just an expired signed URL — the signature is
  // minted when the row is read and the panel stops polling once the render
  // completes, so a clip that finished a while ago can hold a dead link
  // while the clip itself is fine. Retry means refetching the row (fresh
  // signatures) and mounting the player again, not declaring it gone.
  const handleRetryPreview = async () => {
    if (!projectId) return;
    setRetryingPreview(true);
    try {
      const data = await api.getGenerations({ studio_project_id: projectId, limit: 1, exclude_segment_role: "demo_cta" });
      const newest = data.generations?.[0] || null;
      if (newest) setGeneration(newest);
    } catch {
      /* best-effort: clearing the flag below still remounts the player */
    } finally {
      setPreviewBroken(false);
      setRetryingPreview(false);
    }
  };

  // No camera/model pairing is incompatible (ADR 0225): every model left
  // pins the photo as its first frame, and a fixed submit renders on them
  // — the fixed prompt opens on the presenter already framed, so the
  // pinned photo is the opening frame the model animates from.
  const inFlight = generation && (generation.status === "submitted" || generation.status === "generating");
  const submissionNeedsReview = generation?.status === "submission_unknown";
  // The saving phase's own honesty (ADR 0179, extending 0171): a
  // failing poll speaks through the stall notice below, but a save
  // that simply runs LONG said nothing — the founder watched "Saving
  // your finished video…" for minutes with no way to tell a healthy
  // multi-minute encode (the durable save downloads the clip, then
  // re-encodes it onto TikTok's canvas and bakes the camera move, all
  // on a small box) from a dead one. The phase's anchor is the save's
  // own last progress, stamped by the backend's persist job as the
  // work moves (Dec 6 2026): the job's stamp, not the row's age, so
  // a save that is moving never reads as stuck, a restarted save's
  // clock starts at its restart, and the panel's stuck line and the
  // server's stall watchdog read the same silence. Rows the server
  // did not stamp (an older build) fall back to the row's updated_at
  // — the moment the save began, as before (a mid-save poll error
  // can only push it later, never earlier).
  // Past two minutes of watched saving, the panel names the wait.
  const saveAnchorMs = Date.parse(
    generation?.persist_progress_at || generation?.updated_at || ""
  );
  const saveLong =
    Boolean(inFlight) &&
    Boolean(generation?.persist_in_flight) &&
    Number.isFinite(saveAnchorMs) &&
    Date.now() - saveAnchorMs > 120_000;
  // One true state for the video (Dec 5 2026, Kasra's order): every
  // seat on the page — the header badge, the button seat, the
  // progress block, the sticky bar, the footer hint — reads this
  // one derivation, so the page can never say finished and
  // generating at once. A generating row with a persist in flight
  // is "saving", and past the save budget (SAVE_STUCK_MS) it reads
  // "stuck": the poll keeps reconciling and a late save still
  // flips the page to finished, but the page stops presenting the
  // wait as a normal one.
  const renderState = !generation && !busy
    ? null
    : generation?.status === "failed"
      ? "failed"
      : generation?.status === "completed"
        ? "finished"
        : busy || inFlight
          ? generation?.persist_in_flight
            ? Number.isFinite(saveAnchorMs) &&
              Date.now() - saveAnchorMs > SAVE_STUCK_MS &&
              generation?.persist_phase !== "composite"
              ? "stuck"
              : "saving"
            : "making"
          : null;
  // The playable URL follows the same rule History uses (durableMediaUrl):
  // the signed playback route first, then the durable copy. Never the
  // provider's temporary link in video_url — the browser cannot fetch it
  // (it needs a bearer token, then it expires), so a player or download
  // pointed at it never loads, and a completed render looked broken in
  // this panel while the same clip played fine in History.
  const downloadUrl = generation ? durableMediaUrl(generation) : null;
  // The save must originate same-origin: the playback href above is a raw
  // cross-origin R2 locator whenever the durable copy sits in R2, and browsers
  // ignore `download` there — the button opened an R2 error page instead of
  // saving. downloadMediaUrl splices the signed same-origin /download route,
  // whose signature is minted fresh by the server on every read. Falls back
  // to the playback href only when no same-origin source exists at all.
  const saveUrl = generation ? downloadMediaUrl(generation) || downloadUrl : null;
  // Preview through the fresh signed same-origin route for the same reason:
  // a raw R2 href fails on play (masked until then by preload="none").
  // durableMediaUrl already prefers that route, so the preview and the
  // download read the same source and cannot disagree about playability.
  const previewUrl = downloadUrl;
  const posterUrl = generation?.poster_url ? mediaUrl(generation.poster_url) : null;
  // ADR 0378: a finished, playable render stands BESIDE the panel's
  // content in its own column at desktop widths, so the layout below
  // turns into a two-column grid exactly when this stands — and only
  // then, so an idle or in-flight panel is never squeezed by an empty
  // video column.
  const finishedVideo = Boolean(
    generation && generation.status === "completed" && downloadUrl
  );
  // The ready-state invitation (ADR 0144): when nothing holds the founder
  // back — strategy current, plan saved, models loaded, no render in
  // flight — the Generate button below wears the invitation (the play
  // icon it already carries, plus the generate-invite glow), and the
  // panel registers the SAME action for the wizard's sticky bar: same
  // words, same icon, same invitation. The bar's click runs this panel's
  // own handleGenerate — with the model and resolution chosen here,
  // which live in this panel and nowhere else — and then asks the page
  // to bring the generation section into view, so the founder watches
  // the render where it happens. In every owed or blocked state the
  // panel registers nothing and invites nothing: the bar keeps the
  // unblocking action or the plain way forward (ADRs 0133/0142). The
  // click is an explicit press on a generate button, the sanctioned
  // trigger — navigation still generates nothing (ADR 0122).
  // Registration follows the strategy panel's pattern: keyed on the
  // action's visible state, the click goes through a ref so a re-render
  // never re-registers a stale closure, and unmounting clears the slot.
  const generateReady =
    !rebuildRequired && !strategyMissing && !planSaveRequired &&
    !busy && !inFlight && !submissionNeedsReview && Boolean(models) && !hasUnsavedEdits &&
    (ready || readyOnGenerate) &&
    !blocked && !tooLong && Boolean(projectId) &&
    strategyReady && !noPhoto && !noAngle;
  const generateLabel = generation ? "Generate another" : "Generate the video";
  const generateClickRef = useRef(null);
  generateClickRef.current = () => {
    handleGenerate();
    onNavigate?.("goto-render-section");
  };
  const stableGenerateClick = useRef(() => generateClickRef.current?.()).current;
  // A render in flight registers its own bar state (ADR 0147): this
  // panel's busy presentation — the same "Generating video" words the
  // button below carries, disabled and busy — so the bar narrates the
  // wait instead of offering the CTA again. It is not the ready action
  // with a busier label: no play icon, no invitation and no click,
  // because the click already happened. `busy` here is only ever the
  // render submit's own flight (the storage and preview retries carry
  // their own state), and `inFlight` is the submitted/generating row.
  const renderInFlight = busy || Boolean(inFlight);
  const renderBarSig = generateReady
    ? `ready|${generateLabel}`
    : renderInFlight
      ? `flight|${generation?.id || "starting"}|${renderState || ""}|${checkingSave ? "checking" : ""}`
      : "not-ready";
  useEffect(() => {
    if (!onRenderActionChange) return;
    if (generateReady) {
      onRenderActionChange({
        label: generateLabel,
        icon: "play",
        invite: true,
        blocks: false,
        testId: "wizard-generate-video",
        onClick: stableGenerateClick,
      });
    } else if (renderInFlight && renderState === "stuck") {
      // A stuck save's bar face is the way forward, not a spinner:
      // the same check-again the panel offers, pressable. While
      // that check is in flight the face stands busy on its
      // checking words instead (live-walk fix, Dec 6 2026), so
      // the bar shows the tap acting, exactly as the panel does.
      if (checkingSave) {
        onRenderActionChange({
          label: "Checking the save…",
          busy: true,
          disabled: true,
          flight: true,
          renderState,
          testId: "wizard-render-progress",
        });
      } else {
        onRenderActionChange({
          label: "Check the save again",
          flight: true,
          renderState,
          testId: "wizard-render-progress",
          onClick: checkSaveAgain,
        });
      }
    } else if (renderInFlight) {
      onRenderActionChange({
        label: renderState === "saving" ? "Saving your video" : "Generating video",
        busy: true,
        disabled: true,
        flight: true,
        renderState,
        testId: "wizard-render-progress",
      });
    } else {
      onRenderActionChange(null);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [renderBarSig]);
  useEffect(() => () => onRenderActionChange?.(null), [onRenderActionChange]);

  return (
    /* This panel is its own card now (ADR 0144): a full .surface below
       the strategy panel, with the section gap the page leaves above
       it, so Review's two halves read as two sections rather than one
       attached block. Inside the card the old discipline stands:
       everything grouped under it is separated by a hairline, not by
       another bordered box. The pre-render summary, "what you have",
       and the Product Demo call-out were each an inset or an indigo box
       inside the panel — three boxes in a box, each with its own 12px
       gutter and radius, which is what made this panel read as a stack
       of frames rather than one panel. They are divider-separated
       groups now, the level design_guidelines.md §4 calls "group
       inside a card". ADR 0378: inside the card the content stands in
       one column, and a finished render stands beside it — at desktop
       widths the layout is a grid whose flexible first column carries
       the controls, the progress and the record, and whose second
       column (320px, sized for the 9:16 clip) carries the video alone;
       below that width the columns stack in DOM order, the video after
       the content. With no finished video the grid never forms, so the
       content keeps the full width it always had. */
    <div className="surface" data-testid="generation-panel">
      <div
        data-testid="generation-panel-layout"
        className={
          finishedVideo
            ? "lg:grid lg:grid-cols-[minmax(0,1fr)_320px] lg:items-start lg:gap-6"
            : undefined
        }
      >
      <div
        data-testid="generation-panel-main"
        className="min-w-0 space-y-3 lg:col-start-1 lg:row-start-1"
      >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <GroupLabel icon={Clapperboard}>Generate your video</GroupLabel>
        {generation && (
          <StatusBadge
            status={
              renderState === "saving"
                ? "saving"
                : renderState === "stuck"
                  ? "stuck"
                  : generation.status
            }
          />
        )}
      </div>

      {error && (
        <Alert variant="destructive">
          <AlertTriangle className="h-4 w-4" />
          <AlertDescription className="break-words whitespace-pre-wrap">{error}</AlertDescription>
        </Alert>
      )}
      {notice && (
        <Alert variant="warning">
          <Info className="h-4 w-4 text-[color:var(--brand-indigo)]" />
          <AlertDescription>{notice}</AlertDescription>
        </Alert>
      )}

      {/* No photograph attached. Named here rather than left to the server's
          409, because this is the panel where the founder decides to generate:          telling them before the click is the difference between a rule they
          have not met yet and an app that appears to have broken. */}
      {noPhoto && (
        <Alert variant="destructive">
          <AlertTitle>No photo attached</AlertTitle>
          <AlertDescription>
            Add a clear photo of the person you want on camera on the Audience &amp; template step. The video model uses it as a presenter reference; rendering stays blocked until it is attached.
          </AlertDescription>
        </Alert>
      )}
      {!ready && !noPhoto && !readyOnGenerate && (
        <p className="text-base text-muted-foreground">
          Review and save your script plan first. A saved plan is checked before rendering.
        </p>
      )}
      {readyOnGenerate && (
        <p className="text-base text-muted-foreground" data-testid="render-unready-note">
          Your saved plan is not marked ready yet. Generate checks it and marks it ready before rendering.
        </p>
      )}
      {/* No overflow alert in this panel either: the strategy panel above
          carries the one detailed notice for this state (Kasra's one-notice
          rule). This panel's part of the stop is the disabled Generate
          button — the gate still refuses the render, it just speaks once. */}

      {models && (
        // The model pick (Kasra's order, Dec 21 2026): Muse Video 2
        // stands beside HeyGen Video as a per-video choice, so the
        // pick ADR 0329 removed — when HeyGen was the only model
        // (ADR 0327) and there was nothing to pick — stands again,
        // in the one drop-down face every list pick wears. HeyGen
        // Video is the standard result and the default; Muse Video 2
        // is there for when the video needs the stronger quality.
        // The pick shows only when the server offers more than one
        // model, so a narrowed offer keeps the one-model face
        // exactly as it stood. The resolution wears the one unified
        // slider when the model offers a choice beside its default.
        <div className="space-y-2">
          {(models.models || []).length > 1 && (
            <div className="space-y-2">
              <GroupLabel icon={Clapperboard}>Video model</GroupLabel>
              <div data-value={selectedModel}>
                <PickDropDown
                  options={(models.models || []).map((m) => ({ value: m.key, label: m.name }))}
                  current={selectedModel}
                  onChange={(key) => {
                    setSelectedModel(key);
                    // A resolution pick the new model does not
                    // offer clears with the switch, the load path's
                    // own rule: a stale pick must never ride a
                    // render the model would refuse.
                    const caps = (models.models || []).find((m) => m.key === key);
                    if (selectedResolution && !(caps?.supported_resolutions || []).includes(selectedResolution)) {
                      setSelectedResolution("");
                      try {
                        if (projectId) window.localStorage.removeItem(resolutionStorageKey(projectId));
                      } catch {
                        /* a choice that does not persist is still a choice for this render */
                      }
                    }
                    try {
                      if (projectId) window.localStorage.setItem(modelStorageKey(projectId), key);
                    } catch {
                      /* a choice that does not persist is still a choice for this render */
                    }
                  }}
                  disabled={inFlight}
                  testId="gen-video-model"
                  ariaLabel="Video model"
                />
              </div>
              {selectedModel === "muse-video-2" && (
                // The one voice fact the pick carries (Kasra's
                // order, Dec 21 2026): Muse renders with its own
                // voice, so the picked voice cannot apply to it.
                // The line stands only while Muse is the shown
                // choice — the HeyGen face stays exactly as it was.
                <p className="pick-note" data-testid="gen-video-model-note">
                  Muse Video 2 speaks in its own voice. Your picked voice applies to HeyGen Video.
                </p>
              )}
            </div>
          )}
          {(capability?.supported_resolutions || []).some((r) => r !== capability?.resolution) && (
            <div className="space-y-2">
              <GroupLabel icon={Monitor}>Resolution</GroupLabel>
              {/* The resolution pick (the unified slider from
                  Nov 27 2026, converted to the one drop-down
                  button by the toggle sweep, Dec 12 2026): the
                  model's own resolution stands first and stays the
                  default — the pick's standing value is the
                  override or, with none, the default itself, and
                  picking the default clears the override
                  exactly as its button did. */}
              <div data-value={selectedResolution || capability.resolution}>
                <PickDropDown
                  options={[capability.resolution, ...(capability.supported_resolutions || []).filter((r) => r !== capability.resolution)]
                    .map((r) => ({ value: r, label: r }))}
                  current={selectedResolution || capability.resolution}
                  onChange={(r) => {
                    const next = r === capability.resolution ? "" : r;
                    setSelectedResolution(next);
                    try {
                      if (projectId) {
                        if (next) window.localStorage.setItem(resolutionStorageKey(projectId), next);
                        else window.localStorage.removeItem(resolutionStorageKey(projectId));
                      }
                    } catch {
                      /* a choice that does not persist is still a choice for this render */
                    }
                  }}
                  disabled={inFlight}
                  testId="gen-resolution"
                  ariaLabel="Resolution"
                />
              </div>
            </div>
          )}
        </div>
      )}

      {/* The backdrop adjustment inside the Generation section
          (Dec 17 2026, Kasra's order, approved from the mock):
          one inset panel under the resolution and above the
          render button, so its settings feed the render itself.
          It holds the backdrop pick — the same pick that stands
          on the Audience & template step, writing the same
          project field through the same save (see
          applyBackdropMode), never a second state — and, while
          the demo stands with its clip picked and its length
          read, the stretch of it the next render plays, in the
          adjust section's own face. Nothing else joins it. */}
      <div className="inset-panel space-y-3" data-testid="gen-backdrop-panel">
        <div className="space-y-2">
          <GroupLabel icon={Layers}>Backdrop</GroupLabel>
          <PickDropDown
            options={[
              { value: "place", label: "Real place behind the character" },
              { value: "demo", label: "App demo behind the character" },
            ]}
            current={project?.backdrop_mode === "demo" ? "demo" : "place"}
            onChange={applyBackdropMode}
            disabled={busy || Boolean(inFlight) || backdropPickBusy || !projectId}
            testId="gen-backdrop-mode"
            ariaLabel="Backdrop"
            note="What stands behind the presenter — the place itself, or your app demo playing behind her."
          />
        </div>
        {project?.backdrop_mode === "demo" && backdropDemoAssetId && backdropDemoDuration > 0 && (
          <>
            <div className="divider-fade-line" aria-hidden="true" />
            <div className="space-y-2">
              <p className="text-sm font-semibold">Pick its stretch</p>
              <div className="space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm">Starts at</span>
                  <span className="rounded-full border border-[color:var(--hairline)] px-2 py-0.5 text-xs tabular-nums text-muted-foreground">
                    {formatTime(backdropOffset)}
                  </span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={backdropDemoDuration}
                  step={0.1}
                  value={backdropOffset}
                  data-testid="gen-backdrop-offset"
                  aria-label="Starts at"
                  className="trim-range w-full"
                  disabled={busy || Boolean(inFlight)}
                  onChange={handleBackdropOffsetChange}
                />
              </div>
              <div className="space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm">Ends at</span>
                  <span className="rounded-full border border-[color:var(--hairline)] px-2 py-0.5 text-xs tabular-nums text-muted-foreground">
                    {formatTime(backdropEndDisplay)}
                  </span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={backdropDemoDuration}
                  step={0.1}
                  value={backdropEndDisplay}
                  data-testid="gen-backdrop-end"
                  aria-label="Ends at"
                  className="trim-range w-full"
                  disabled={busy || Boolean(inFlight)}
                  onChange={handleBackdropEndChange}
                />
              </div>
              <div
                data-testid="gen-backdrop-window-bar"
                className="relative h-2 w-full overflow-hidden rounded-full bg-[color:var(--hairline)]"
              >
                {backdropSegment && (
                  <div
                    data-testid="gen-backdrop-window-segment"
                    className="absolute inset-y-0 bg-[color:var(--brand-indigo)]"
                    style={{ left: `${backdropSegment.left}%`, width: `${backdropSegment.width}%` }}
                  />
                )}
              </div>
              <p className="text-sm text-muted-foreground">
                Your video uses {formatTime(backdropOffset)} to{" "}
                {formatTime(backdropEndDisplay)} of the backdrop video. Past
                the end, it loops back to the start.
              </p>
            </div>
          </>
        )}
      </div>

      {generateReady && onReviewNote && project?.quality_report?.pre_render_note?.reason && (
        <div className="space-y-1 text-sm" data-testid="pre-render-note">
          <p className="font-semibold">Optional polish before rendering</p>
          <p className="text-muted-foreground">{project.quality_report.pre_render_note.reason}</p>
          <button type="button" className="underline" onClick={onReviewNote}>
            Review this edit
          </button>
        </div>
      )}

      {/* Kasra's rule: one action at a time in Review. While a strategy
          rebuild is owed — or before a strategy exists at all, or while
          the plan itself still needs saving — the generate control is
          not rendered at all: a greyed "Generate the video" beside the
          one bright control that unblocks the render reads as two
          competing actions. The control returns the moment nothing is
          owed. While a render is in flight the control is not rendered
          either (Kasra's approved change, Dec 5 2026): the flight line
          stands in its seat, so the wait is narrated once, in one
          place, with nothing to press. A failed render that the
          provider marks retryable stands the control down too — the
          failed block's "Render it again" is the one try-again. */}
      {busy || inFlight ? (
        <RenderFlightStatus
          state={renderState}
          startedAt={generation?.created_at}
          saveStartedAt={
            generation?.persist_progress_at || generation?.updated_at
          }
          checking={checkingSave}
          onCheckAgain={checkSaveAgain}
        />
      ) : (
        !submissionNeedsReview && !rebuildRequired && !strategyMissing && !planSaveRequired &&
        !(generation?.status === "failed" && generation?.retryable) && (
          <Button
            variant="accent"
            onClick={handleGenerate}
            className={generateReady ? "generate-invite" : undefined}
            disabled={
              busy || inFlight || !models || hasUnsavedEdits || (!ready && !readyOnGenerate) || blocked || tooLong || !projectId || !strategyReady || noPhoto || noAngle
            }
            busy={busy || inFlight}
            data-testid="render-generate-button"
          >
            <Play className="h-4 w-4" />
            {generateLabel}
          </Button>
        )
      )}

      {/* A save the server recovered says so (Dec 6 2026): when a poll
          found the save stalled and restarted it from the finished
          render, the row carries persist_restarted for that one
          answer — the founder's check-again tap visibly did
          something, and the restarted save's clock starts fresh off
          its own progress stamps, so this line stands beside the
          flight line for the rest of that save. */}
      {generation?.persist_restarted && (busy || inFlight) && (
        <p
          className="text-sm text-muted-foreground"
          data-testid="render-save-restarted"
        >
          The save had stalled, so it was restarted from your finished
          render. No new render was made.
        </p>
      )}

      {remedies.length > 0 && !(busy || inFlight) && (
        <div className="flex flex-wrap gap-2" data-testid="render-remedies">
          {remedies.map((remedy) => (
            <Button
              key={remedy.label}
              variant="accent"
              size="sm"
              className="gap-1.5"
              onClick={() => onNavigate?.(remedy.action)}
            >
              {remedy.icon === "sparkles" ? (
                <Sparkles className="h-3.5 w-3.5" />
              ) : (
                <Play className="h-3.5 w-3.5" />
              )}
              {remedy.label}
            </Button>
          ))}
        </div>
      )}

      {hasUnsavedEdits && (
        <p role="status" className="text-base text-muted-foreground" data-testid="render-unsaved-edits">
          Save edits in the script plan above before rendering. The video uses the saved plan, not your unsaved text.
        </p>
      )}
      {backdropDemoMissing && (
        <p role="status" className="text-base text-muted-foreground" data-testid="render-backdrop-demo-missing">
          Pick the demo clip that plays behind her first
        </p>
      )}
      {!models && (
        <div role={modelError ? "alert" : "status"} className="space-y-2 text-base text-muted-foreground" data-testid="render-model-status">
          <p>{modelError ? `Video models could not load: ${modelError}` : "Loading video models before rendering…"}</p>
          {modelError && (
            <Button variant="secondary" size="sm" onClick={() => setModelRetry((value) => value + 1)}>
              Retry loading models
            </Button>
          )}
        </div>
      )}
      {tooLong && (
        <p role="status" className="text-base text-muted-foreground">
          Pick a shorter template on Audience &amp; template and regenerate the plan.
        </p>
      )}
      {noAngle && (
        <Alert variant="destructive">
          <AlertTitle>No audience angle picked</AlertTitle>
          <AlertDescription>
            Pick one on the Audience &amp; template step. The strategy and the render are built around
            it — rendering is blocked until an angle is picked.
          </AlertDescription>
        </Alert>
      )}

      {!strategyReady && (
        <p className="text-base text-muted-foreground">
          {angleStale
            ? "The audience angle changed after this strategy was built. Rebuild it for the angle now picked, then render."
            : directionStale
              ? "The direction changed after this strategy was built. Rebuild it for the direction now saved, then render."
              : staleStrategy
                ? "The plan changed after this strategy was built. Rebuild it so it matches your saved plan, then render."
                : "Read the app-specific strategy above, then generate. It guides the Hook + Story clip and is separate from your filmed product demo."}
        </p>
      )}

      {/* Paid render progress is the stage checklist with an indeterminate
          bar — the button's looping sweep alone cannot carry a minutes-long
          paid wait with a stage state, so this stays as the result/queue
          narrator and is not a helper line under an idle CTA. It reads
          done on the row's completed status alone, never on a URL the
          row happens to carry, and it stands down whole in the stuck
          state, where the flight line above carries the one state. */}
      {pollStalled && inFlight && renderState !== "stuck" && (
        <div
          role="status"
          data-testid="render-poll-stalled"
          className="flex flex-wrap items-center gap-2 text-base text-muted-foreground"
        >
          <p>
            Still rendering — status checks are being slowed down right now, so this
            panel is checking less often. It has not stopped: the finished video
            will appear here.
          </p>
          <Button
            variant="secondary"
            size="sm"
            onClick={checkSaveAgain}
            disabled={checkingSave}
            busy={checkingSave}
          >
            {checkingSave ? "Checking…" : "Check again now"}
          </Button>
        </div>
      )}

      {saveLong && !pollStalled && renderState === "saving" && (
        <div
          role="status"
          data-testid="render-save-long"
          className="text-base text-muted-foreground"
        >
          <p>
            Your render is finished. The save is just slow, not stuck.
            It will appear here and in History the moment it lands.
          </p>
        </div>
      )}

      {renderState !== "stuck" && (busy || inFlight || (generation && (generation.playback_url || generation.r2_url || generation.video_url))) && (
        <PaidRenderProgress
          status={generation?.status || "submitted"}
          modelName={capability?.name || selectedModel || ""}
          videoUrl={generation?.playback_url || generation?.r2_url || generation?.video_url}
          startedAt={generation?.created_at}
          persistInFlight={Boolean(generation?.persist_in_flight)}
        />
      )}

      {generation && (
        <div className="space-y-2 divider-fade pt-3 text-base">
          <div className="flex flex-wrap items-center gap-2">
            {/* The model's plain name, never its provider key (Dec 5
                2026): the badge read "heygen-video-1", a key no seat
                on the page introduces. The name is the one the model
                list itself carries — the same name the picker shows;
                a key the list does not know earns no badge. */}
            {generation.model && models?.models?.find((m) => m.key === generation.model)?.name && (
              <Badge variant="secondary" className="text-xs">
                {models.models.find((m) => m.key === generation.model).name}
              </Badge>
            )}
            {generation.duration && (
              <Badge variant="secondary" className="text-xs">
                <Clock className="mr-1 h-2.5 w-2.5" />{generation.duration}s
              </Badge>
            )}
            {generation.attempt > 1 && (
              <Badge variant="secondary" className="text-xs">attempt {generation.attempt}</Badge>
            )}
          </div>

          {/* A storage failure used to be a muted line here, so a video that would
              not load later looked like a playback bug rather than a failed
              upload. It is now the loudest thing on the panel, because the
              stakes are expiry: the clip above is the provider's temporary
              copy, and once it lapses with no durable copy the render is gone. The
              retry endpoint existed but no UI called it, so the only recovery
              was one the founder could not reach. */}
          {generation.storage_error && (
            <Alert variant="destructive">
              <AlertTriangle className="h-4 w-4" />
              <AlertTitle>Durable copy missing — download this video now</AlertTitle>
              <AlertDescription>
                The render finished, but saving a permanent copy failed
                ({generation.storage_error}). What plays above is the
                provider's temporary copy and it expires — download it now so
                you keep the video either way, then retry the durable save.
                <div className="mt-2">
                  <Button
                    variant="secondary"
                    size="sm"                      onClick={handleRetryStorage}
                      disabled={retryingStorage}
                      busy={retryingStorage}
                  >
                    Retry durable save
                  </Button>
                </div>
              </AlertDescription>
            </Alert>
          )}

          {generation.status === "completed" && downloadUrl && !onNavigate && (
            <>
              {/* No rating on the render here (ADR 0124): the panel used
                  to carry its own video thumbs, a second whole-video
                  judgment beside History's. The one verdict lives on the
                  finished video's History card, judged as posted. */}
              {/* The native next step. The download in the video column is the finish line for
                  anyone who does not want it: this panel adds nothing to what
                  they already have, changes no gate, and takes nothing away.
                  Inside the wizard this block does not render at all (ADR
                  0229): the flow's own finishing step is the way onward —
                  the sticky bar's forward arrow carries a finished review
                  there, where this exact render is already loaded in the
                  editor — and a button inside this section that jumps
                  steps would compete with it. Mounted without the wizard's
                  navigation (a direct mount), the block stands with its
                  route link to the standalone editor. */}
              <div className="space-y-2 divider-fade pt-3">
                <GroupLabel icon={Smartphone}>Product Demo + CTA</GroupLabel>
                <div className="flex flex-wrap gap-2">
                  <Button variant="accent" size="sm" asChild>
                    <Link to={`/demo-cta/${generation.id}`}>
                      <Smartphone className="h-3.5 w-3.5" /> Open in Demo + CTA
                    </Link>
                  </Button>
                </div>
                <p className="text-sm text-muted-foreground">
                  This is the hook and the middle. Use it as is, or open it in Demo + CTA
                  to add your demo and call to action — exports save beside the original.
                </p>
              </div>

              {/* The posted-link section (Kasra's order, Nov 27
                  2026): the History card's verdict + link block,
                  standing directly below the Demo + CTA button so
                  the founder marks the render posted where the
                  finishing flow ends. Same record, same saves —
                  PostedLinkSection calls the History card's own
                  endpoints, and its saves merge back into this
                  panel's generation like a poll's would. */}
              <PostedLinkSection generation={generation} onUpdated={handlePostedUpdated} />
            </>
          )}

          {submissionNeedsReview && (
            <Alert variant="destructive">
              <AlertTriangle className="h-4 w-4" />
              <AlertTitle>Submission needs review</AlertTitle>
              <AlertDescription>{generation.error}</AlertDescription>
            </Alert>
          )}
          {generation.id && ["completed", "failed", "submission_unknown"].includes(generation.status) && (
            <Button variant="secondary" size="sm" asChild data-testid="full-video-result-history">
              <Link to={`/history#generation-${encodeURIComponent(generation.id)}`}>View result in History</Link>
            </Button>
          )}

          {generation.status === "failed" && (
            <div className="space-y-2">
              <p className="text-sm text-destructive-text break-words whitespace-pre-wrap">{generation.error}</p>
              {generation.retryable ? (
                <Button variant="secondary" size="sm" onClick={handleRetry} disabled={busy} busy={busy}>
                  <RotateCcw className="h-3.5 w-3.5" /> Render it again
                </Button>
              ) : (
                <p className="text-sm text-muted-foreground">
                  This failure is not retryable — change the script or model and generate again.
                </p>
              )}
            </div>
          )}

          </div>
      )}
      </div>

      {/* ADR 0378: the finished render stands in its own column beside
          the content — the second grid column at desktop widths, and
          stacked right after the content column below them. Says so
          when the clip cannot be played here: a player that renders
          its first frame and then does nothing on click looks like a
          broken app; the truth is usually a source the browser cannot
          stream (an expired provider link), and the download is the
          way through either way. */}
      {finishedVideo && (
        <aside
          data-testid="generation-panel-video"
          className="mt-3 space-y-2 lg:col-start-2 lg:row-span-2 lg:row-start-1 lg:mt-0"
        >
          <div
            className={`relative rounded-xl ${celebrating ? "render-celebrate" : ""}`}
            data-testid={celebrating ? "render-celebrate" : undefined}
          >
            {/* The finished render in the platform phone frame
                (ADR 0245): this column is where the founder judges
                the render before finishing, so the frame stands
                here — the clip under each platform's furniture,
                zones as guides over it. A clip that will not play
                says so inside the frame; the retry stays the
                panel's, below it. */}
            <PlatformPreview
              videoUrl={previewUrl}
              posterUrl={posterUrl || ""}
              videoBroken={previewBroken}
              onVideoError={() => setPreviewBroken(true)}
            />
            {celebrating && (
              <div aria-hidden="true" className="render-celebrate-dots">
                {CELEBRATE_DOTS.map((dot, i) => (
                  <span
                    key={i}
                    style={{
                      left: dot.left,
                      top: dot.top,
                      "--celebrate-dx": dot.dx,
                      "--celebrate-dy": dot.dy,
                      animationDelay: dot.delay,
                    }}
                  />
                ))}
              </div>
            )}
          </div>
          {previewBroken && (
            <Button
              variant="secondary"
              size="sm"
              onClick={handleRetryPreview}
              disabled={retryingPreview}
              busy={retryingPreview}
            >
              Try the preview again
            </Button>
          )}
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" size="sm" asChild>
              <a
                href={saveUrl}
                download
                onClick={() => recordSignal("video_downloaded", "downloaded", {
                  brand_profile_id: generation?.brand_profile_id || "",
                  studio_project_id: generation?.studio_project_id || "",
                  generation_id: generation?.id || "",
                  template_id: generation?.template_id || "",
                })}
              >
                <Download className="h-3.5 w-3.5" /> Download MP4
              </a>
            </Button>
          </div>
        </aside>
      )}

      {/* Frozen post copy for this render; pre-kit renders show
          nothing. It stays in the content column under the record —
          only the video moved beside the content (ADR 0378). */}
      {finishedVideo && generation.post_kit && (
        <div className="mt-3 min-w-0 space-y-3 divider-fade pt-3 lg:col-start-1 lg:row-start-2 lg:mt-0">
          <PostKitSection
            postKit={generation.post_kit}
            generationId={generation.id}
            ttsText={
              project?.voice_mode === "silent"
                ? [project?.hook_line, project?.script]
                    .map((line) => String(line || "").trim())
                    .filter(Boolean)
                    .join(" ")
                : ""
            }
          />
        </div>
      )}

      </div>

      <GenerateAnotherConfirmDialog
        confirm={rerollConfirm}
        onCancel={() => settleRerollConfirm(false)}
        onConfirm={() => settleRerollConfirm(true)}
      />
    </div>
  );
}

export default GenerationPanel;
