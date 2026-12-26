import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, Check, Clapperboard, Clock, Download, Info, Monitor, Play, RotateCcw } from "lucide-react";
import { Button } from "../ui/button";
import { Badge } from "../ui/badge";
import { StatusBadge } from "../StatusBadge";
import { Alert, AlertTitle, AlertDescription } from "../ui/alert";
import { CONTROL_CLASS } from "../formControls";
import { GroupLabel } from "../SectionCard";
import { PickDropDown } from "./PickSelect";
import { GenerateAnotherConfirmDialog } from "./GenerateAnotherConfirmDialog";
import { api, getErrorMessage, downloadMediaUrl, durableMediaUrl } from "../../lib/api";
import { exceedsSinglePass, readPieceSeconds } from "../../lib/videoLength";

/**
 * The hook render panel (ADR 0244): one hook, one render, modeled
 * on `GenerationPanel.jsx` and deliberately NOT that component — its
 * readiness gate is coupled to the wizard's strategy state, which a
 * hook-cta project does not have. A hook's readiness is its line:
 * no line, no render, plus the presenter photo the identity is
 * built from and the same model, resolution and single-pass checks
 * every submit makes. The gates are named in words on the panel,
 * never left to a click into a server refusal.
 *
 * The submit goes through the hook-cta router's generate endpoint,
 * which renders the hook at its OWN seconds (exact duration —
 * a 4-second hook renders at 4 and the saved file is cut back to
 * exactly 4 below the provider floor, never at the hook-video
 * clamp's 8). Progress is the app's pattern: an indeterminate
 * bar, a stage checklist naming the real backend phase, and the
 * elapsed clock — never a percentage (ADR 0140). The poll chain
 * never retires a live render (ADR 0171): failures stretch the
 * interval and narrate themselves from the third.
 *
 * When the render lands, the finished clip's one home is the
 * Demo + CTA section below, where it stands as the base clip
 * (Kasra's order, Nov 29 2026): this area mounts no player of
 * its own. Its completed face is a done state at the area's
 * full width — the resolution control and the Completed badge
 * on the top row, one done line, the full progress bar, the
 * three steps in one row, and one action row carrying the
 * re-run control, Download MP4 and the model and duration
 * chips. The running face is unchanged: the pill bar, the
 * elapsed pill and the stacked steps, in the layout as
 * shipped. The render area takes the same width and inset as
 * the carded sections above it (.hook-render-area). The post
 * kit the backend writes at completion no longer stands on
 * this page at all — Kasra removed that section Nov 28 2026;
 * the kit still rides with the render in History.
 */
const STAGES = [
  "Sending your approved script",
  "Rendering your hook",
  "Saving your finished video",
];

function stageIndexFor(status, persistInFlight) {
  if (status === "submitted") return 0;
  if (status === "generating") return persistInFlight ? 2 : 1;
  return 0;
}

function formatElapsed(ms) {
  const totalSeconds = Math.max(0, Math.floor(ms / 1000));
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = String(totalSeconds % 60).padStart(2, "0");
  return `${minutes}:${seconds}`;
}

function HookRenderProgress({ status, videoUrl, startedAt, persistInFlight = false, stepsInRow = false }) {
  const hasUrl = Boolean(videoUrl);
  const isDone = status === "completed" || hasUrl;
  const stageIndex = isDone ? 3 : stageIndexFor(status, persistInFlight);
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
    <div className="space-y-3" aria-live="polite" data-testid="hook-render-progress">
      {/* The bar is a rounded pill and the elapsed time rides in
          its own small pill beside it (Kasra's order, Nov 28
          2026): the long flat bar and the plain "2:36 elapsed"
          text at its end are gone. The fill's motion and the
          step list below are unchanged. */}
      <div className="flex items-center gap-3">
        <div
          role="progressbar"
          aria-label="Hook render progress"
          data-testid="hook-render-progress-bar"
          className="h-3.5 w-full flex-1 overflow-hidden rounded-full bg-[color:var(--indigo-8)]"
        >
          <div
            className={`h-full rounded-full bg-gradient-to-r from-[color:var(--brand-indigo)] to-[color:var(--brand-indigo-dark)] ${
              isDone ? "w-full" : "render-progress-fill"
            }`}
          />
        </div>
        {!isDone && (
          <span
            className="shrink-0 rounded-full border border-[color:var(--hairline)] px-2.5 py-0.5 text-xs tabular-nums text-muted-foreground"
            data-testid="hook-render-elapsed"
          >
            {formatElapsed(now - anchorRef.current)}
          </span>
        )}
      </div>
      {/* The steps stack while the render runs; in the done
          state they stand in one row of three across the width
          (Kasra's approved done face, Nov 29 2026), carried by
          the .hook-render-steps-row rule in index.css. */}
      <ul className={stepsInRow ? "hook-render-steps-row" : "space-y-1.5"}>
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

const POLL_INTERVAL_MS = 6000;

function modelStorageKey(projectId) {
  return `hook-cta-video-model:${projectId}`;
}

function resolutionStorageKey(projectId) {
  return `hook-cta-video-resolution:${projectId}`;
}

export default function HookRenderPanel({
  project, generation, onGenerationChange, hasUnsavedEdits = false, autosaving = false,
}) {
  const [models, setModels] = useState(null);
  const [modelError, setModelError] = useState(null);
  const [modelRetry, setModelRetry] = useState(0);
  const [selectedModel, setSelectedModel] = useState("");
  const [selectedResolution, setSelectedResolution] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);
  const [retryingStorage, setRetryingStorage] = useState(false);
  const [pollStalled, setPollStalled] = useState(false);
  const [rerollConfirm, setRerollConfirm] = useState(false);
  const rerollConfirmResolveRef = useRef(null);
  const timer = useRef(null);
  const pollFailures = useRef(0);
  const pollingId = useRef(null);
  const intentKey = useRef(null);
  const generationRef = useRef(null);
  useEffect(() => { generationRef.current = generation; }, [generation]);

  const projectId = project?.id;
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

  // The hook's gates, each named in words on the panel. Order is
  // the founder's order: the line first (it is the readiness), then
  // the photo the identity is built from, then the save state —
  // the render reads the SAVED line, never unsaved text.
  const hasHook = Boolean(String(project?.hook_line || "").trim());
  const hasPhoto = (project?.assets || []).some(
    (a) => String(a?.kind || "").trim().toLowerCase() === "character_reference"
  );
  const gate = !hasHook
    ? "Generate the hook first — the render speaks its line, and there is no hook yet."
    : !hasPhoto
      ? "Add your presenter photo in the direction section — the render is built from it, and without one the model would invent a presenter."
      : hasUnsavedEdits || autosaving
        ? "Your edits are still saving — the render uses the saved line, so it waits for the save to land."
        : null;

  useEffect(() => {
    let cancelled = false;
    setModels(null);
    setModelError(null);
    api
      .getStudioVideoModels()
      .then((data) => {
        if (cancelled) return;
        setModels(data);
        let saved = "";
        try {
          saved = projectId ? window.localStorage.getItem(modelStorageKey(projectId)) || "" : "";
        } catch {
          saved = "";
        }
        const offered = (data.models || []).some((m) => m.key === saved);
        const nextModel = offered ? saved : data.default || "";
        setSelectedModel(nextModel);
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

  const onPollSettled = useCallback((updated) => {
    onGenerationChange?.(updated);
    return updated.status === "submitted" || updated.status === "generating";
  }, [onGenerationChange]);

  const pollOnce = useCallback(async (id) => {
    try {
      const updated = await api.pollGeneration(id);
      pollFailures.current = 0;
      setPollStalled(false);
      if (onPollSettled(updated)) {
        schedulePollRef.current?.(id);
      }
    } catch {
      // Never retire a live render (ADR 0171): the chain keeps
      // firing at a slower cadence, and from the third consecutive
      // failure the stall notice says checks are being slowed.
      pollFailures.current += 1;
      if (pollFailures.current >= 3) setPollStalled(true);
      schedulePollRef.current?.(id);
    }
  }, [onPollSettled]);

  const schedulePoll = useCallback((id) => {
    if (pollingId.current !== id) {
      pollingId.current = id;
      pollFailures.current = 0;
      setPollStalled(false);
    }
    if (timer.current) clearTimeout(timer.current);
    const delay = pollFailures.current >= 3 ? POLL_INTERVAL_MS * 2 : POLL_INTERVAL_MS;
    timer.current = setTimeout(() => {
      pollOnce(id);
    }, delay);
  }, [pollOnce]);

  const schedulePollRef = useRef(schedulePoll);
  schedulePollRef.current = schedulePoll;

  // A backgrounded tab throttles timers to minutes; on return, poll
  // at once rather than leaving a frozen stage (ADR 0171's rule).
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

  // Adopt the newest generation for THIS project, and keep watching
  // one that is still in flight.
  useEffect(() => {
    let cancelled = false;
    async function load() {
      if (!projectId) return;
      try {
        const data = await api.getGenerations({ studio_project_id: projectId, limit: 1, exclude_segment_role: "demo_cta" });
        if (cancelled) return;
        const newest = data.generations?.[0] || null;
        if (newest && newest.studio_project_id && newest.studio_project_id !== projectId) return;
        if (newest) {
          onGenerationChange?.(newest);
          if (newest.status === "submitted" || newest.status === "generating") {
            schedulePoll(newest.id);
          }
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
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId]);

  // The kit re-read that used to stand here is gone with the
  // page's Post kit section (Kasra's removal order, Nov 28 2026):
  // nothing on this page reads the row's post_kit anymore, so a
  // completed row landing a breath before its kit needs no watch
  // — the kit still rides with the render in History, which
  // reads it there.

  const handleGenerate = async () => {
    if (generation?.status === "submission_unknown") return;
    // A second render on a hook the founder has already seen asks
    // first, in the branded dialog (ADR 0212) — the click waits on
    // the promise the dialog settles, so the ask itself spends
    // nothing. One click when there is nothing to lose.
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
    try {
      if (!intentKey.current) {
        intentKey.current =
          typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
            ? crypto.randomUUID()
            : `hook-render-${projectId}-${Date.now()}-${Math.random().toString(36).slice(2)}`;
      }
      const created = await api.generateHookCta(projectId, {
        model: selectedModel || undefined,
        resolution: selectedResolution || undefined,
        // The silent pick (ADR 0246): audio off, sent only when it is
        // off — an explicit true could hand a model a field its
        // catalog does not list. The server forces the same off for
        // a silent project, so retries keep the pick too.
        ...(project?.voice_mode === "silent" ? { generate_audio: false } : {}),
        // The hook's own seconds (ADR 0244): the endpoint renders
        // exactly this length, so the pick the founder made is the
        // length that bills.
        duration_seconds: Number(project?.duration_seconds) || undefined,
        idempotency_key: intentKey.current,
        expected_revision: project?.edit_revision,
      });
      intentKey.current = null;
      onGenerationChange?.(created);
      if (created.status !== "submission_unknown") schedulePoll(created.id);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const handleRetry = async () => {
    if (!generation) return;
    setBusy(true);
    setError(null);
    try {
      const created = await api.retryGeneration(generation.id);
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
      const fresh = await api.getGeneration(generation.id);
      onGenerationChange?.(fresh);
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

  const capability = models?.models?.find((m) => m.key === selectedModel);
  const inFlight = generation && (generation.status === "submitted" || generation.status === "generating");
  const submissionNeedsReview = generation?.status === "submission_unknown";
  const pieceSeconds = readPieceSeconds(project, null);
  const tooLong = exceedsSinglePass(pieceSeconds, capability);
  const downloadUrl = generation ? durableMediaUrl(generation) : null;
  const saveUrl = generation ? downloadMediaUrl(generation) || downloadUrl : null;
  // The button names the video it renders (ADR 0313): "Generate
  // the hook" collided with the hook card's Generate a new hook
  // above it — two near-identical labels for writing a line and
  // rendering a video.
  const generateLabel = generation ? "Generate another video" : "Generate the video";
  // The busy face names the same work — "Generating video"
  // (Kasra's order, Nov 30 2026: the wait he sat through said
  // "Generating hook"). The Play icon stands in both faces.

  const isCompleted = generation?.status === "completed";

  // The panel's standing blocks, composed once and arranged by
  // state in the return below: the running face keeps the
  // shipped order exactly, and the completed face arranges the
  // same blocks into Kasra's approved done state (Nov 29 2026).
  const statusBadge = generation ? <StatusBadge status={generation.status} /> : null;

  const errorAlert = error ? (
    <Alert variant="destructive">
      <AlertTriangle className="h-4 w-4" />
      <AlertDescription className="break-words whitespace-pre-wrap">{error}</AlertDescription>
    </Alert>
  ) : null;

  const noticeAlert = notice ? (
    <Alert variant="warning">
      <Info className="h-4 w-4 text-[color:var(--brand-indigo)]" />
      <AlertDescription>{notice}</AlertDescription>
    </Alert>
  ) : null;

  const gateLine = gate ? (
    <p role="status" className="text-base text-muted-foreground" data-testid="hook-render-gate">
      {gate}
    </p>
  ) : null;

  const modelBlock = models && (models.models || []).length > 1 ? (
    // The model pick (Kasra's order, Dec 21 2026): Muse Video 2
    // stands beside HeyGen Video as a per-video choice, so the
    // pick ADR 0329 removed — when HeyGen was the only model
    // (ADR 0327) and there was nothing to pick — stands again,
    // in the one drop-down face every list pick wears. HeyGen
    // Video is the standard result and the default; Muse Video 2
    // is there for when the video needs the stronger quality.
    // The pick shows only when the server offers more than one
    // model, so a narrowed offer keeps the one-model face
    // exactly as it stood.
    <div className="space-y-2">
      <GroupLabel icon={Clapperboard}>Video model</GroupLabel>
      <div data-value={selectedModel}>
        <PickDropDown
          options={(models.models || []).map((m) => ({ value: m.key, label: m.name }))}
          current={selectedModel}
          onChange={(key) => {
            setSelectedModel(key);
            // A resolution pick the new model does not offer
            // clears with the switch, the load path's own rule:
            // a stale pick must never ride a render the model
            // would refuse.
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
          disabled={Boolean(inFlight)}
          testId="hook-gen-video-model"
          ariaLabel="Video model"
        />
      </div>
      {selectedModel === "muse-video-2" && (
        // The one voice fact the pick carries (Kasra's order,
        // Dec 21 2026): Muse renders with its own voice, so the
        // picked voice cannot apply to it. The line stands only
        // while Muse is the shown choice — the HeyGen face stays
        // exactly as it was.
        <p className="pick-note" data-testid="hook-gen-video-model-note">
          Muse Video 2 speaks in its own voice. Your picked voice applies to HeyGen Video.
        </p>
      )}
    </div>
  ) : null;

  const resolutionBlock = models ? (
    // The panel still resolves the model it renders on (the pick
    // above, when the server offers more than one). The resolution
    // wears the one unified slider when the model offers a
    // choice beside its default.
    <div className="space-y-2">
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
              disabled={Boolean(inFlight)}
              testId="hook-gen-resolution"
              ariaLabel="Resolution"
            />
          </div>
        </div>
      )}
    </div>
  ) : null;

  const modelLoadingBlock = !models ? (
    <div role={modelError ? "alert" : "status"} className="space-y-2 text-base text-muted-foreground" data-testid="hook-render-model-status">
      <p>{modelError ? `Video models could not load: ${modelError}` : "Loading video models before rendering…"}</p>
      {modelError && (
        <Button variant="secondary" size="sm" onClick={() => setModelRetry((value) => value + 1)}>
          Retry loading models
        </Button>
      )}
    </div>
  ) : null;

  const generateButton = (
    <Button
      variant="accent"
      onClick={handleGenerate}
      disabled={busy || Boolean(inFlight) || submissionNeedsReview || !models || Boolean(gate) || tooLong || !projectId}
      busy={busy || Boolean(inFlight)}
      data-testid="hook-render-generate"
    >
      <Play className="h-4 w-4" />
      {inFlight || busy ? "Generating video" : generateLabel}
    </Button>
  );

  const tooLongLine = tooLong ? (
    <p role="status" className="text-base text-muted-foreground">
      Pick a shorter hook length.
    </p>
  ) : null;

  const pollStalledBlock = pollStalled && inFlight ? (
    <div
      role="status"
      data-testid="hook-render-poll-stalled"
      className="flex flex-wrap items-center gap-2 text-base text-muted-foreground"
    >
      <p>
        Still rendering — status checks are being slowed down right now, so this
        panel is checking less often. It has not stopped: the finished hook
        will appear here.
      </p>
      <Button
        variant="secondary"
        size="sm"
        onClick={() => {
          const current = generationRef.current;
          if (current) pollOnce(current.id);
        }}
      >
        Check again now
      </Button>
    </div>
  ) : null;

  // A save the server recovered says so (Dec 6 2026): when a poll
  // found the save stalled and restarted it from the finished
  // render, the row carries persist_restarted for that one answer —
  // the founder's check-again tap visibly did something.
  const saveRestartedBlock = generation?.persist_restarted && inFlight ? (
    <p
      role="status"
      data-testid="hook-render-save-restarted"
      className="text-base text-muted-foreground"
    >
      The save had stalled, so it was restarted from your finished
      render. No new render was made.
    </p>
  ) : null;

  const progressBlock = busy || inFlight || (generation && (generation.playback_url || generation.r2_url || generation.video_url)) ? (
    <HookRenderProgress
      status={generation?.status || "submitted"}
      videoUrl={generation?.playback_url || generation?.r2_url || generation?.video_url}
      startedAt={generation?.created_at}
      persistInFlight={Boolean(generation?.persist_in_flight)}
      stepsInRow={isCompleted}
    />
  ) : null;

  const historyLink = generation?.id && ["completed", "failed", "submission_unknown"].includes(generation.status) ? (
    <Button variant="secondary" size="sm" asChild data-testid="quick-hook-result-history">
      <Link to={`/history#generation-${encodeURIComponent(generation.id)}`}>View result in History</Link>
    </Button>
  ) : null;

  const failedBlock = generation?.status === "failed" ? (
    <Alert variant="destructive">
      <AlertTriangle className="h-4 w-4" />
      <AlertTitle>This render did not finish</AlertTitle>
      <AlertDescription>
        {generation.error_message || generation.error || "The provider did not return a video."}
        <div className="mt-2">
          <Button variant="secondary" size="sm" onClick={handleRetry} disabled={busy} busy={busy}>
            <RotateCcw className="h-3.5 w-3.5" />
            Retry render
          </Button>
        </div>
      </AlertDescription>
    </Alert>
  ) : null;

  const chipsBlock = isCompleted ? (
    <div className="flex flex-wrap items-center gap-2" data-testid="hook-render-chips">
      {generation.model && <Badge variant="secondary" className="text-xs">{generation.model}</Badge>}
      {generation.duration && (
        <Badge variant="secondary" className="text-xs">
          <Clock className="mr-1 h-2.5 w-2.5" />{generation.duration}s
        </Badge>
      )}
    </div>
  ) : null;

  // The alert's copy names where the temporary copy stands now
  // (Kasra's one-home order, Nov 29 2026): it used to say "what
  // plays below", for the player this area no longer mounts.
  // The alert and its Retry durable save stand unchanged, and
  // Download MP4 below is how he keeps that copy.
  const storageAlert = isCompleted && generation.storage_error ? (
    <Alert variant="destructive">
      <AlertTriangle className="h-4 w-4" />
      <AlertTitle>Durable copy missing — download this video now</AlertTitle>
      <AlertDescription>
        The render finished, but saving a permanent copy failed
        ({generation.storage_error}). The copy standing below in Demo + CTA is the
        provider's temporary copy and it expires — download it now so
        you keep the video either way, then retry the durable save.
        <div className="mt-2">
          <Button
            variant="secondary"
            size="sm"
            onClick={handleRetryStorage}
            disabled={retryingStorage}
            busy={retryingStorage}
          >
            Retry durable save
          </Button>
        </div>
      </AlertDescription>
    </Alert>
  ) : null;

  const downloadButton = isCompleted && saveUrl ? (
    <Button variant="secondary" size="sm" asChild data-testid="hook-render-download">
      <a href={saveUrl} download>
        <Download className="h-3.5 w-3.5" />
        Download MP4
      </a>
    </Button>
  ) : null;

  return (
    <div className="hook-render-area" data-testid="hook-render-panel">
      {/* The render area wears the carded sections' inset. The
          layout stands in its shipped arrangement while a render
          runs; once the render lands it takes the done modifier
          and the completed face works at the area's full width —
          no preview column stands here anymore (Kasra's orders,
          Nov 28–29 2026; the .hook-render-area and
          .hook-render-layout rules in index.css carry both). */}
      <div className={isCompleted ? "hook-render-layout hook-render-layout-done" : "hook-render-layout"}>
        <div className="hook-render-controls min-w-0 space-y-3">
          {isCompleted ? (
            <>
              {/* The done state's top row (Kasra's approved face,
                  Nov 29 2026): the resolution control on the
                  left, the Completed badge on the right. */}
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0 space-y-3">
                  {modelBlock}
                  {resolutionBlock}
                  {modelLoadingBlock}
                </div>
                {statusBadge}
              </div>
              {errorAlert}
              {noticeAlert}
              {gateLine}
              <p className="text-base">
                Video ready — it stands below in Demo + CTA, ready to trim and build on.
              </p>
              {progressBlock}
              {storageAlert}
              <div
                className="flex flex-wrap items-center gap-2 divider-fade pt-3"
                data-testid="hook-render-actions"
              >
                {generateButton}
                {downloadButton}
                {historyLink}
                {chipsBlock}
              </div>
              {tooLongLine}
            </>
          ) : (
            <>
              {/* No label of the panel's own (ADR 0246): the card above
                  carries the section's one header, and a second "Render the
                  hook" here only restated it — the status badge is the only
                  thing this row still has to say. */}
              {generation && (
                <div className="flex flex-wrap items-center justify-end gap-2">
                  {statusBadge}
                </div>
              )}
              {errorAlert}
              {noticeAlert}
              {gateLine}
              {modelBlock}
              {resolutionBlock}
              {modelLoadingBlock}
              {generateButton}
              {tooLongLine}
              {pollStalledBlock}
              {saveRestartedBlock}
              {progressBlock}
              {failedBlock}
              {submissionNeedsReview && (
                <Alert variant="destructive">
                  <AlertTriangle className="h-4 w-4" />
                  <AlertTitle>Submission needs review</AlertTitle>
                  <AlertDescription>{generation.error}</AlertDescription>
                </Alert>
              )}
              {historyLink}
            </>
          )}
        </div>
      </div>

      <GenerateAnotherConfirmDialog
        confirm={rerollConfirm}
        onCancel={() => settleRerollConfirm(false)}
        onConfirm={() => settleRerollConfirm(true)}
      />
    </div>
  );
}
