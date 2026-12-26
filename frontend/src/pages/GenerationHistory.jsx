import { memo, useCallback, useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { Button } from "../components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "../components/ui/dialog";
import { Alert, AlertDescription } from "../components/ui/alert";
import PageHeader from "../components/PageHeader";
import PageFrame from "../components/PageFrame";
import EmptyState from "../components/EmptyState";
import { HistoryEmptyArt } from "../components/EmptyStateArt";
import { StatusBadge } from "../components/StatusBadge";
import { AppPicker, PILL_SELECT_CLASS } from "../components/AppPicker";
import { AppSelect } from "../components/AppSelect";
import { GroupLabel } from "../components/SectionCard";
import { Skeleton } from "../components/ui/skeleton";
import { api, getErrorMessage, durableMediaUrl, downloadMediaUrl, mediaUrl } from "../lib/api";
import { FactChip } from "../components/FactChip";
import { Checkbox } from "../components/ui/checkbox";
import { PostKitSection } from "../components/PostKitSection";
import { HistoryFeedback } from "../components/HistoryFeedback";
import { VideoVerdict } from "../components/VideoVerdict";
import { recordSignal } from "../lib/feedback";
import { hasLiveDraft, isWinnerRow } from "../lib/nextTake";
import { PendingSaveRecovery } from "./PendingSaveCard";
import {
  historyActionError,
  isAwaitingProvider,
  getHistoryAttention,
  describeHistoryAttention,
  historyAttentionLink,
  shouldApplyDeepLinkPage,
  pageForRowIndex,
  shouldShowHistoryEmpty,
} from "./historyRepair";
import { useAwaitingHistoryPoll } from "./historyPolling";
import { useTourEligibility } from "../components/onboarding/OnboardingProvider";
import TourStartLink from "../components/onboarding/TourStartLink";
import { sentenceCase } from "../lib/copyCase";
import {
  History as HistoryIcon,
  TriangleAlert as AlertTriangle,
  Download,
  Trash as Trash2,
  RotateCcw,
  ChevronRight,
  ChevronDown,
  ChevronLeft,
  Film,
  Smartphone,
  CopyPlus,
  Clapperboard,
  MessageSquareText,
  ListChecks,
  Check,
} from "lucide-react";

/**
 * Rows per History page. The fetch window (100, then 200 via show-more) is
 * bytes; this is DOM. One page of heavy tiles — a video element, poster
 * logic, and feedback hooks each — keeps the 200-row path mounted light
 * while every row stays one pager turn away.
 */
const HISTORY_PAGE_SIZE = 50;

function humanize(value) {
  return String(value || "").replace(/[-_]/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

/**
 * A render timestamp that never reads "Invalid Date".
 *
 * Old rows can carry a created_at the browser cannot parse; the previous code
 * rendered whatever Date produced, so a corrupt timestamp showed up as the
 * literal words "Invalid Date" in the fact row. An unparseable date contributes
 * no fact, so it contributes no chip.
 */
function formatRenderDate(value) {
  const t = Date.parse(value);
  if (Number.isNaN(t)) return "";
  return new Date(t).toLocaleString(undefined, {
    month: "numeric",
    day: "numeric",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

/**
 * The one-line outcome of a render, written to be quiet by default.
 *
 * The row printed three separate negatives on every render nobody had touched
 * yet — "Not posted · Views not recorded · Not rated" — which is the most common
 * state in History and read as a list of failures rather than an invitation.
 * Now an untouched render is one sentence, a missing number is named only when
 * it is the next thing to fill in, and an absent vote says nothing at all: the
 * record beside the clip already offers the vote, and "Not rated" on every row
 * is noise, not information. The word "yet" is deliberate — it is the state,
 * not a verdict on the render.
 */
function describeResults(row) {
  const verdict = row.video_verdict === "up" ? 1 : row.video_verdict === "down" ? -1 : 0;
  const bits = [];
  if (row.tiktok_url) {
    bits.push("Posted");
    bits.push(
      row.tiktok_views == null
        ? "no views yet"
        : `${row.tiktok_views.toLocaleString("en-US")} views`
    );
  } else {
    bits.push("Not posted yet");
  }
  if (verdict !== 0) {
    bits.push(verdict > 0 ? "Your verdict: worked" : "Your verdict: didn't work");
  }
  return bits.join(" · ");
}

/**
 * Where one finished video stands: finished, posted, or measured.
 *
 * The four facts of a video's life after the render — the export, the post
 * copy, the posted link, the recorded results — used to live in four
 * different corners of this card: the download in the media row, the copy
 * in one collapsible, the link and results behind a second toggle. A
 * founder asking "what does this video still need" had to open the card
 * and hunt. The journey line in the summary now carries the four together
 * as one state, derived from the same row fields the scattered controls
 * write, so the line can never disagree with them: it is a reading of the
 * record, not a second record. The stage is the furthest point reached —
 * a link makes it posted, a results snapshot makes it measured.
 */
function journeyStage(row) {
  if (row.performance_snapshot) return "measured";
  if (row.tiktok_url) return "posted";
  return "finished";
}

/**
 * A legacy story render's saved story kit, read-only (ADR 0243).
 *
 * The Stories page is retired and no surface writes or regenerates a
 * story kit anymore, but a story render's kit was the founder's
 * posting layer for that clip — caption, screen text, sticker plan,
 * checklist — so it stays readable here, in the panel's own shape,
 * without its controls. Nothing here writes: there is no regenerate
 * and no edit, only the record of what the kit said.
 */
function LegacyStoryKit({ storyKit }) {
  const kit = storyKit && typeof storyKit === "object" ? storyKit : {};
  const caption = typeof kit.caption === "string" ? kit.caption.trim() : "";
  const screenText = typeof kit.screen_text === "string" ? kit.screen_text.trim() : "";
  const stickerPlan = Array.isArray(kit.sticker_plan)
    ? kit.sticker_plan.filter((entry) => entry && (entry.sticker || entry.wording))
    : [];
  const checklist = Array.isArray(kit.checklist)
    ? kit.checklist.map((line) => String(line || "").trim()).filter(Boolean)
    : [];
  if (!caption && !screenText && stickerPlan.length === 0 && checklist.length === 0) {
    return null;
  }
  return (
    <div className="space-y-3" data-testid="story-kit-panel">
      <GroupLabel icon={ListChecks}>Story kit</GroupLabel>
      <dl className="inset-panel divide-fade" data-testid="story-kit-fields">
        {caption && (
          <div className="post-kit-row post-kit-row-stacked">
            <dt className="eyebrow">Caption</dt>
            <dd className="min-w-0">
              <span className="generated-highlight break-words text-base leading-relaxed text-foreground/90">{caption}</span>
            </dd>
          </div>
        )}
        {screenText && (
          <div className="post-kit-row post-kit-row-stacked">
            <dt className="eyebrow">Screen text — add as a native text sticker</dt>
            <dd className="min-w-0">
              <span className="generated-highlight text-base font-semibold">{screenText}</span>
            </dd>
          </div>
        )}
        {stickerPlan.length > 0 && (
          <div className="post-kit-row post-kit-row-stacked">
            <dt className="eyebrow">Sticker plan</dt>
            <dd className="min-w-0">
              <ul className="space-y-2">
                {stickerPlan.map((entry, i) => (
                  <li key={i} className="text-base leading-relaxed text-foreground/90">
                    <span className="font-semibold">{String(entry.sticker || "Sticker")}</span>
                    {entry.platform && (
                      <span className="text-muted-foreground"> · {String(entry.platform)}</span>
                    )}
                    {entry.wording && <span> — {String(entry.wording)}</span>}
                    {entry.placement && (
                      <span className="block text-sm text-muted-foreground">{String(entry.placement)}</span>
                    )}
                  </li>
                ))}
              </ul>
            </dd>
          </div>
        )}
        {checklist.length > 0 && (
          <div className="post-kit-row post-kit-row-stacked">
            <dt className="eyebrow">Posting checklist</dt>
            <dd className="min-w-0">
              <ul className="space-y-2" data-testid="story-kit-checklist">
                {checklist.map((line, i) => (
                  <li key={i} className="flex items-start gap-2 text-base leading-relaxed text-foreground/90">
                    <Check className="mt-1 h-4 w-4 shrink-0 text-[color:var(--brand-indigo)]" aria-hidden="true" />
                    <span>{line}</span>
                  </li>
                ))}
              </ul>
            </dd>
          </div>
        )}
      </dl>
    </div>
  );
}

/** The latest results snapshot as one line, in HistoryFeedback's words. */
function describeSnapshot(snapshot) {
  if (!snapshot) return "";
  return [
    snapshot.retention_3s_pct != null ? `${Number(snapshot.retention_3s_pct)}% watched past 3 seconds` : null,
    snapshot.avg_watch_pct != null ? `${Number(snapshot.avg_watch_pct)}% average watch` : null,
    snapshot.saves != null ? `${Number(snapshot.saves).toLocaleString("en-US")} saves` : null,
    snapshot.shares != null ? `${Number(snapshot.shares).toLocaleString("en-US")} shares` : null,
  ].filter(Boolean).join(" · ");
}

/**
 * One render, as one attached card: the clip, then — as a separate full-width grid item
 * — its detail band.
 *
 * The old card spent most of its width on a 152px rail plus a context column,
 * so a page of history read as a stack of admin panels with a small video
 * attached. The clip is the thing being reviewed, so it leads:
 * a playable render shows the video, then its identity and saved results.
 * Detailed context and destructive actions live in the record beside it.
 *
 * A row with nothing to play is the one exception, and it keeps a notice in
 * place of the video: a blank card explains nothing, and each of those four
 * states has its own repair. Every action, its state, and the editors live
 * with the row that owns them.
 */
// Memoized: the parent re-renders on pagination, pending-save polls and
// deep-link state while the rows stay put. Props are stable callbacks plus
// row objects react-query structurally shares, so untouched rows skip the
// re-render and only the changed row pays for one.
const GenerationRow = memo(function GenerationRow({ row, onChanged, onUpdated, deepLinked = false, pollState = "active", selectable = false, selected = false, onToggleSelect }) {
  // A #generation- deep link (export "View in History", Analytics "View
  // render") opens this row; when it is still awaiting its TikTok link,
  // finish the job by focusing that input, so the founder lands with the
  // cursor where the next action is instead of having to remember the link
  // step and find the field inside the band. Scoped to the deep-linked
  // row and the awaiting state only: an ordinary visit never steals
  // focus, and a row that already has its link keeps focus where it
  // was. Full cards only (Nov 27 2026): the feedback block always
  // stands open in the media column, so the focus lands directly —
  // there is no secondary area left to open first.
  const linkAwaiting = deepLinked && !row.tiktok_url;
  useEffect(() => {
    if (!linkAwaiting) return;
    document.querySelector(`[data-testid="history-tiktok-input-${row.id}"]`)?.focus?.();
  }, [linkAwaiting, row.id]);
  const openResults = () => {
    requestAnimationFrame(() => {
      const suffix = row.tiktok_url ? "views-input" : "input";
      const input = document.querySelector(`[data-testid="history-tiktok-${suffix}-${row.id}"]`);
      input?.scrollIntoView?.({ block: "nearest", behavior: "auto" });
      input?.focus();
    });
  };
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  // Destructive confirmation: the trash icon's first click opens the
  // branded dialog, and only an explicit confirm calls the endpoint.
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState(null);

  // Set when the clip cannot be played inline, so the row can say so instead of
  // leaving a player that looks loaded and does nothing.
  const [previewBroken, setPreviewBroken] = useState(false);
  const [recoveredUrl, setRecoveredUrl] = useState(null);
  const [checkingRecovery, setCheckingRecovery] = useState(false);
  const [recoveryStorageError, setRecoveryStorageError] = useState(null);
  const [playerVersion, setPlayerVersion] = useState(0);
  // True once the founder presses play on this row's clip. Every badge over
  // the preview (goal, duration, delete) describes or acts on the idle frame;
  // once playback starts they all hide so nothing sits over the footage.
  const [hasPlayed, setHasPlayed] = useState(false);
  // Set when a stranded row was re-checked and the provider is genuinely still
  // rendering. Distinct from `error`: this is a successful check that found the
  // render unfinished, not a failed action, so it must not read as one.
  const [strandedNote, setStrandedNote] = useState(null);
  // Post copy and Plan context stand in the record as solid sections
  // (ADR 0151): no disclosure, no toggle, no collapsed state — both
  // stand fully expanded from the first render, so their content
  // fills the record column beside the clip instead of hiding behind
  // two headers. When both are present on a standard card they pair
  // side by side at wide widths (ADR 0153) rather than stacking, so a
  // full record stops towering over the media column; a lone section
  // keeps the full width. The journey line's post-copy item only
  // scrolls here; there is nothing left to open.

  const detailId = `generation-detail-${row.id}`;





  // The copy the browser can actually fetch, chosen by the same rule every
  // other screen uses (see durableMediaUrl): the durable upload, or the signed
  // local fallback path. It deliberately returns null for a row whose only URL
  // is the provider's temporary link, because a <video> cannot play that and an
  // <a download> cannot save it — handing either one the link produces a player
  // that never loads and a download that answers 401.
  const downloadUrl = recoveredUrl || durableMediaUrl(row);
  // The save button needs a same-origin URL, which the playback href is not
  // whenever the durable copy sits in R2. `recoveredUrl` is already same-origin
  // (it comes from a retry that returned a signed playback path), so it is
  // reused as-is; otherwise a signed path is spliced for the download route.
  const saveUrl = recoveredUrl || downloadMediaUrl(row);
  // Poster thumbnail: a tiny JPEG served as an image, so the card shows a
  // frame instantly without fetching video bytes. Missing poster (old rows,
  // generation in flight) simply omits the attribute and the <video> behaves
  // as before — a 404 poster must never break playback.
  const posterUrl = row.poster_url ? mediaUrl(row.poster_url) : null;
  const hasClip = row.status === "completed" && Boolean(downloadUrl);
  // A finished render with no fetchable copy still gets a card: the stage has
  // to say the copy is missing and the record offers the repair, which is the
  // only way a clip like that becomes playable again.
  //
  // A row stranded in `generating` gets one too. Those are not in-flight
  // renders: they are rows whose render finished at the provider while the app
  // was down, so nothing ever polled them and they kept the status forever.
  // They are invisible otherwise -- no stage, no player, no repair -- which is
  // how a paid render could sit finished and unreachable with no affordance.
  const awaitingProvider = isAwaitingProvider(row);
  const canRepair = awaitingProvider || (row.status === "completed" && (!downloadUrl || previewBroken));

  const signalRefs = {
    brand_profile_id: row.brand_profile_id,
    studio_project_id: row.studio_project_id,
    generation_id: row.id,
    template_id: row.template_id,
  };

  // A new URL means a new attempt. Every history response re-signs the media
  // path, so a failure recorded against the previous signature must not keep
  // the player hidden after the row is reloaded.
  useEffect(() => {
    setPreviewBroken(false);
    // A new playable URL is a new idle frame: show the pre-play badges again.
    setHasPlayed(false);
  }, [downloadUrl]);

  // The clip's source attaches only when the card nears the viewport
  // (Kasra's order, Nov 30 2026): a page mounts fifty of these cards
  // at once, and attaching every source at mount put fifty media
  // loads into the page's first paint, so the frames took their time
  // appearing. The poster stands in the frame from the first render;
  // the observer below attaches the source as the card approaches —
  // the LazyHeroVideo contract (a 400px margin, an immediate attach
  // where no observer exists) — and a press on the frame attaches it
  // too, so intent never waits on the observer. preload="none"
  // stands throughout, so the file itself still loads only on Play.
  const [videoAttached, setVideoAttached] = useState(false);
  const frameRef = useRef(null);
  useEffect(() => {
    if (videoAttached || !downloadUrl || previewBroken) return undefined;
    if (typeof IntersectionObserver === "undefined") {
      setVideoAttached(true);
      return undefined;
    }
    const frame = frameRef.current;
    if (!frame) return undefined;
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setVideoAttached(true);
          observer.disconnect();
        }
      },
      { rootMargin: "400px" }
    );
    observer.observe(frame);
    return () => observer.disconnect();
    // downloadUrl and previewBroken are the face's own lifecycle:
    // when the playable frame remounts (a recovery lands, a failure
    // clears), the observer must arm on the new frame, not the old.
  }, [videoAttached, downloadUrl, previewBroken]);

  const actionInFlight = useRef(false);
  const act = async (fn, action = "finish this") => {
    if (actionInFlight.current) return;
    actionInFlight.current = true;
    setBusy(true);
    setError(null);
    try {
      await fn();
      onChanged?.();
    } catch (err) {
      setError(historyActionError(err, action));
    } finally {
      actionInFlight.current = false;
      setBusy(false);
    }
  };

  // Confirming the delete dialog: the failure lands inside the dialog,
  // named, and the dialog stays open so the row is never silently
  // removed or silently kept.
  const handleConfirmDelete = async () => {
    setDeleting(true);
    setDeleteError(null);
    try {
      await api.deleteGeneration(row.id);
      setConfirmDelete(false);
      onChanged?.();
    } catch (err) {
      setDeleteError(historyActionError(err, "delete this render"));
    } finally {
      setDeleting(false);
    }
  };

  const handleRecheckStranded = async () => {
    setBusy(true);
    setError(null);
    setStrandedNote(null);
    try {
      const updated = await api.pollGeneration(row.id);
      if (updated.status === "submitted" || updated.status === "generating") {
        // Genuinely still rendering at the provider. Say so plainly rather than
        // claiming a fix, and keep the row visible so it can be checked again.
        setStrandedNote(
          "Checked just now — the provider is still rendering this. History keeps checking on its own too, and the clip will appear here when it lands."
        );
        onChanged?.();
        return;
      }
      const fresh = await api.getGeneration(row.id);
      const nextUrl = durableMediaUrl(fresh);
      if (nextUrl) {
        setRecoveredUrl(nextUrl);
        setPlayerVersion((version) => version + 1);
        setCheckingRecovery(true);
        setPreviewBroken(false);
      }
      onChanged?.();
    } catch (err) {
      setError(historyActionError(err, "check this render"));
    } finally {
      setBusy(false);
    }
  };

  // The studio panel offers this repair, and History is where a broken clip is
  // actually met, so the same action belongs here. Re-running storage re-fetches
  // the provider's copy and re-uploads it, which is the only way a clip whose
  // local copy was wiped by a redeploy becomes playable again. A refusal is
  // specific ("no local copy and no provider link left"), so it is shown rather
  // than flattened into a generic failure.
  const handleRetryStorage = async () => {
    setBusy(true);
    setError(null);
    try {
      const result = await api.retryGenerationStorage(row.id);
      const fresh = await api.getGeneration(row.id);
      const nextUrl = durableMediaUrl(fresh) || mediaUrl(result?.playback_url);
      if (!nextUrl) throw new Error("Storage recovered no playable source.");
      setRecoveredUrl(nextUrl);
      setRecoveryStorageError(result?.storage_error || null);
      setPlayerVersion((version) => version + 1);
      setCheckingRecovery(true);
      setPreviewBroken(false);
      // Keep this row mounted until loadeddata confirms the recovered file
      // actually decodes; an endpoint success alone is not playback success.
    } catch (err) {
      setError(historyActionError(err, "recover this clip's copy"));
    } finally {
      setBusy(false);
    }
  };

  // A finished render whose post copy never got written has no kit to show
  // and no regenerate control to reach — the section only renders around an
  // existing kit. This writes one on demand through the same regenerate
  // endpoint, and the fresh kit lands in the solid Post copy section. A refusal
  // names the next step instead of dying silently: without materials the
  // endpoint 404s and the founder learns the draft is gone rather than
  // staring at a button that does nothing.
  const handleGeneratePostKit = async () => {
    setBusy(true);
    setError(null);
    try {
      const res = await api.regeneratePostKit(row.id);
      const kit = res && typeof res === "object" && res.post_kit ? res.post_kit : res;
      if (!kit || typeof kit !== "object") {
        throw new Error("The server answered without post copy.");
      }
      // The fresh kit lands in this row's own Post copy section through
      // the update above: the row stays exactly where it stands in the
      // one list, and the generated copy is what lands on screen.
      onUpdated(row.id, { post_kit: kit });
    } catch (err) {
      setError(historyActionError(err, "write this render's post copy"));
    } finally {
      setBusy(false);
    }
  };

  // One place decides what the stage says, because the four reasons a clip is
  // not on screen are four different repairs and must not collapse into
  // "something went wrong".
  let stageNotice = null;
  if (row.status === "failed") {
    stageNotice = {
      title: "No clip — this render failed",
      body: row.error || "The provider returned an error instead of a video.",
    };
  } else if (row.status === "submitted" && !row.video_url) {
    stageNotice = {
      title: "Queued — waiting on the provider",
      body: "This render is still queued — nothing has reported back since it was submitted. History keeps checking on its own, and the finished video will appear here when it lands.",
    };
  } else if (awaitingProvider) {
    stageNotice = {
      title: "Still generating",
      body: "The provider is still rendering this. History keeps checking on its own, and the finished video will appear here when it lands.",
    };
  } else if (!downloadUrl) {
    stageNotice = {
      title: "No durable copy",
      body: "This render finished without a copy the browser can open, so there is nothing to play or download yet.",
    };
  } else if (previewBroken) {
    stageNotice = {
      title: "Preview unavailable",
      body: "The saved video could not be loaded. Retry recovery to check its local and cloud copies.",
    };
  }

  const submissionReview = row.status === "submission_unknown" ? (
    <p role="status" className="text-sm text-destructive-text">{row.error}</p>
  ) : null;
  const retryRenderButton = row.status === "failed" && row.retryable && (
    <Button variant="accent" disabled={busy} busy={busy} onClick={() => act(() => api.retryGeneration(row.id))} className="min-w-[150px] flex-1">
      <RotateCcw className="h-4 w-4" /> {busy ? "Retrying render" : "Retry render"}
    </Button>
  );
  const recheckButton = awaitingProvider && (
    <Button variant="secondary" size="sm" className="w-full" disabled={busy} busy={busy} onClick={handleRecheckStranded}
      data-testid={`recheck-stranded-${row.id}`} title="Ask the provider whether this render finished, and fetch it if it did">
      <RotateCcw className="h-3.5 w-3.5" />
      {busy ? "Checking" : "Check again"}
    </Button>
  );
  const retryStorageButton = canRepair && !awaitingProvider && (
    <Button variant="secondary" size="sm" className="w-full" disabled={busy} busy={busy} onClick={handleRetryStorage}
      data-testid={`retry-storage-${row.id}`} title="Re-fetch the finished render and save a durable copy, so it plays here">
      <RotateCcw className="h-3.5 w-3.5" />
      {busy ? "Retrying save" : "Retry durable save"}
    </Button>
  );
  // The joined finished → posted state shows only on a card that holds a
  // finished, fetchable clip: before that the stage notice above is the
  // honest surface, and a journey line would promise an export that does
  // not exist yet.
  const showJourney = (row.status === "completed" || row.status === "archived") && Boolean(downloadUrl);
  const resultsLine = describeSnapshot(row.performance_snapshot);
  // The record's copy and context stand in ONE container now
  // (Kasra's order, Dec 10 2026, superseding the ADR 0153 pair):
  // the kit slot — the kit when one is written, the generate panel
  // when a finished render has none (ADR 0184) — leads the
  // container, and the context row folds in under it, so a kit-less
  // card's empty panel and its context share the one box instead
  // of standing as two panels of one forced height.
  // A story render carries the story kit in the same slot and never
  // post copy (ADR 0242): the two kits are exclusive by the project's
  // kind, which the history row now names.
  const isStory = row.project_kind === "story";
  // A hook render is a video by kind, made on the Hook + CTA page:
  // the row names its surface too (ADR 0253), and the one place the
  // card acts on it is the draft link below — a hook's draft reopens
  // on its own page, never in the wizard, which would adopt it.
  const isHookCta = row.project_surface === "hook_cta";
  const showEmptyKit = !isStory && !row.post_kit && (row.status === "completed" || row.status === "archived");
  const showEmptyStoryKit = isStory && !row.story_kit && (row.status === "completed" || row.status === "archived");
  // The record's Plan context fields (Kasra's orders, Dec 15
  // 2026): the fields stand as ONE ROW under the post copy —
  // Audience, Location and Wardrobe side by side on that row
  // (Dec 13 2026), each part carrying a divider line above and
  // below, the row wrapping to stacked parts on a narrow card.
  // No listen control stands here (ADR 0159); the fields read
  // label above value, exactly as Post copy's do. And the
  // fields now stand in ONE NEST with the copy: when the kit's
  // fields box stands, the context fields close that same box
  // under the caption and the hashtags/cover pair — no second
  // box of their own, and no "Plan context" heading or target
  // icon over them in either seat; the fields name themselves.
  // When no kit stands (a context-only or kit-less row), the
  // fields keep their own box below, heading-less the same
  // way. Both seats render this one cells fragment, so the
  // fields' labels, values and layout are the same in both.
  // `kitFieldsStand` mirrors PostKitSection's own rule for
  // when its fields box renders (a caption, a hashtag or a
  // cover line standing), so the context is handed into the
  // box exactly when the box will stand.
  // The seat layout (Kasra's order, Dec 17 2026, approved
  // from his before/after mock) supersedes the divider lines
  // and the fields' own box above: every field now stands in
  // its own `.inset-panel` seat on the detail grid's uniform
  // rhythm — Audience, Location and Wardrobe as a row of
  // three equal seats, the demo brief and Goal closing as a
  // pair (the brief wide, the goal narrow) — in both seats:
  // closing the kit's seat grid when the kit stands, and as
  // the standalone seat grid when it does not. Same fields,
  // same words, same order; only the seats changed.
  const hasContextFields = !!(row.audience || row.demo_brief || row.location || row.wardrobe || row.goal);
  const kitFieldsStand = !!(
    (typeof row.post_kit?.caption === "string" && row.post_kit.caption.trim())
    || (Array.isArray(row.post_kit?.captions) && row.post_kit.captions.some((c) => String(c || "").trim()))
    || (Array.isArray(row.post_kit?.hashtags) && row.post_kit.hashtags.some((t) => String(t || "").trim()))
    || (typeof row.post_kit?.cover_text === "string" && row.post_kit.cover_text.trim())
  );
  const contextRowThree = (row.audience || row.location || row.wardrobe) ? (
    <div className="history-detail-three">
      {row.audience && (
        <div className="inset-panel history-context-cell">
          <dt className="eyebrow">Audience</dt>
          <dd className="min-w-0 break-words text-base leading-relaxed text-foreground/90">{row.audience}</dd>
        </div>
      )}
      {row.location && (
        <div className="inset-panel history-context-cell" data-testid={`history-location-${row.id}`}>
          <dt className="eyebrow">Location</dt>
          <dd className="min-w-0 break-words text-base leading-relaxed text-foreground/90">{row.location}</dd>
        </div>
      )}
      {row.wardrobe && (
        <div className="inset-panel history-context-cell" data-testid={`history-wardrobe-${row.id}`}>
          <dt className="eyebrow">Wardrobe</dt>
          <dd className="min-w-0 break-words text-base leading-relaxed text-foreground/90">{row.wardrobe}</dd>
        </div>
      )}
    </div>
  ) : null;
  const contextRowPair = (row.demo_brief || row.goal) ? (
    <div className="history-detail-pair">
      {row.demo_brief && (
        <div className="inset-panel history-context-cell">
          <dt className="eyebrow">Your demo brief</dt>
          <dd className="min-w-0 break-words text-base leading-relaxed text-foreground/90"><span className="generated-highlight">{row.demo_brief}</span></dd>
        </div>
      )}
      {row.goal && (
        <div className="inset-panel history-context-cell" data-testid={`history-goal-${row.id}`}>
          <dt className="eyebrow">Goal</dt>
          <dd className="min-w-0 break-words text-base leading-relaxed text-foreground/90">{row.goal}</dd>
        </div>
      )}
    </div>
  ) : null;
  const contextRows = (
    <>
      {contextRowThree}
      {contextRowPair}
    </>
  );
  // The journey line's kit item walks to the control that owns it:
  // the kit itself when one is written (scrolling to its solid section),
  // the generate prompt when none is. One click from the state to the
  // thing it names, the same contract openResults keeps for the link
  // and results. A story render's item names its story kit and walks
  // to the story kit's controls.
  const openPostCopy = () => {
    requestAnimationFrame(() => {
      const target = document.querySelector(
        isStory
          ? row.story_kit
            ? `[data-testid="history-story-kit-${row.id}"]`
            : `[data-testid="history-story-kit-missing-${row.id}"]`
          : row.post_kit
            ? `[data-testid="history-post-copy-${row.id}"]`
            : `[data-testid="history-generate-post-copy-${row.id}"]`
      );
      target?.scrollIntoView?.({ block: "nearest", behavior: "auto" });
    });
  };
  const notice = (
    <div className="history-stage-empty">
      <Film aria-hidden="true" className="h-4 w-4 shrink-0 text-muted-foreground" />
      <div className="min-w-0 space-y-1">
        {/* Dec 14 2026 (Kasra's order): the notice's title takes the
            app's title face step like the card titles — at the old
            face it blended with the body line under it. The body
            keeps its exact face and words. */}
        <p className="font-display text-base font-semibold tracking-tight">{stageNotice?.title}</p>
        <p className="text-sm leading-relaxed text-muted-foreground">{stageNotice?.body}</p>
      </div>
    </div>
  );

  return (
    <article
      id={`generation-${row.id}`}
      className={`surface surface-flush history-card history-row min-w-0 scroll-mt-6${selected ? " ring-2 ring-[color:var(--brand-indigo)]/40" : ""}`}
      data-testid="history-card"
      data-selected={selected ? "true" : undefined}
      onClick={
        selectable
          ? (e) => {
              // Select mode (the Assets pattern): a click anywhere on
              // the card ticks it, except a click that lands on one of
              // the card's own controls — the player, the verdict
              // thumbs, the fields and the buttons keep their jobs and
              // never tick the box.
              if (e.target.closest("button, a, input, textarea, select, video, audio, [role='checkbox'], [role='listbox'], [role='slider']")) return;
              onToggleSelect?.(row);
            }
          : undefined
      }
    >
      <div className="history-row-grid">
        <div className="history-media min-w-0">
          <div className="history-stage history-stage-flush">
            {downloadUrl && !previewBroken ? (
              /* The idle frame carries exactly two facts and no controls: the
                 goal angle top-left (where a viewer looks first) and the
                 duration top-right, so the length reads as one cluster. Both
                 are pre-play only — pressing play hides them together so
                 nothing sits over the footage. Removing the render never
                 floats over the clip: Delete lives beside Download in the row
                 below, for playable and dead rows alike. pointer-events-none
                 on the chips so they never intercept a play tap. */
              /* The clip sits flush in its column (ADR 0137): the frame
                 spans the media column edge to edge at the Download row's
                 width, with at most the card hairline for an edge — no
                 surround, no corner marks, nothing over the footage but
                 the two facts above. */
              <span
                ref={frameRef}
                className="history-preview-frame relative block w-full max-w-full"
                data-testid="history-brand-frame"
                // A press on the frame is intent to watch: attach the
                // source so the press can play, observer or no observer.
                onPointerDown={() => setVideoAttached(true)}
              >
                <video
                  key={`${row.id}-${playerVersion}`}
                  // The source stands only once the card has neared
                  // the viewport (or the frame was pressed): until
                  // then the element carries its poster alone, so a
                  // page of cards paints frames instead of fifty
                  // media loads. Attached, preload="none" still
                  // keeps the file itself for Play.
                  src={videoAttached ? downloadUrl : undefined}
                  controls
                  playsInline
                  // The native controls keep play, seek, volume and
                  // fullscreen; controlsList empties Chrome's three-dots
                  // overflow (Download, playback speed, PiP) and PiP is
                  // off, so the overflow button itself goes away.
                  controlsList="nodownload noremoteplayback"
                  disablePictureInPicture
                  // Poster first: the thumbnail is a tiny JPEG image, so the card
                  // shows a frame without fetching video bytes. preload="none"
                  // means the clip itself loads only on Play.
                  preload="none"
                  poster={posterUrl || undefined}
                  onPlay={() => setHasPlayed(true)}
                  onLoadedData={() => {
                    if (checkingRecovery) {
                      setCheckingRecovery(false);
                      toast.success(recoveryStorageError
                        ? "Video recovered locally. Download it now to keep a copy."
                        : "Video recovered and ready to play.");
                    }
                  }}
                  onError={() => {
                    setPreviewBroken(true);
                    setCheckingRecovery(false);
                  }}
                  className="history-preview"
                  // Wide face (900px up): the clip fills the stage
                  // height and cover crops its sides to the frame.
                  // Stacked below 900px it still contains the
                  // complete frame, never cropped.
                />
                {!hasPlayed && row.objective && (
                  <span
                    className="pointer-events-none absolute left-2 top-2 z-10 flex max-w-[calc(100%-1rem)] flex-wrap gap-1.5"
                    data-testid="history-preview-meta"
                  >
                    <FactChip className="border-white/25 bg-black/65 text-muted-foreground backdrop-blur-sm">{humanize(row.objective)}</FactChip>
                  </span>
                )}
                {!hasPlayed && row.duration ? (
                  <span
                    className="pointer-events-none absolute right-2 top-2 z-10 flex max-w-[calc(100%-1rem)] items-center gap-1.5"
                    data-testid="history-preview-duration"
                  >
                    <FactChip className="border-white/25 bg-black/65 text-muted-foreground backdrop-blur-sm">{row.duration}s</FactChip>
                  </span>
                ) : null}
              </span>
            ) : (
              /* No clip yet — most often a render still generating. The
                 notice stands inside the finished frame's geometry
                 (ADR 0143): a flush stage and a full-width 9:16 frame, so
                 the card already shows the whole container the clip will
                 land in and the finished render swaps in with no layout
                 shift. The notice keeps its words and its repair meaning —
                 only its footprint changes. It deliberately does not take
                 the playable clip's history-brand-frame testid: no clip
                 is being claimed. */
              <span className="history-preview-frame history-stage-frame relative block w-full max-w-full">
                {notice}
              </span>
            )}
          </div>

          <div
            className="flex gap-2 divider-fade py-2 px-3"
            data-testid="history-media-actions"
          >
            {selectable && (
              <Checkbox
                checked={selected}
                onCheckedChange={() => onToggleSelect?.(row)}
                aria-label="Select this render"
                data-testid="history-select-checkbox"
                data-generation-id={row.id}
                className="h-5 w-5 shrink-0 self-center"
              />
            )}
            {saveUrl && (
              <Button variant="secondary" size="sm" asChild className="min-w-0 flex-1">
                <a
                  href={saveUrl}
                  download
                  onClick={() => recordSignal("video_downloaded", "downloaded", signalRefs)}
                >
                  <Download className="h-3.5 w-3.5" /> Download
                </a>
              </Button>
            )}
            {/* Delete sits beside the file that saves the render, never over
                the footage: the same icon-only square for playable and dead
                rows, and never a "Delete" label competing with Download.
                Its first click only opens the confirmation dialog — nothing
                is removed until the founder confirms. */}
            <Button
              variant="secondary"
              size="icon"
              className="shrink-0 text-muted-foreground hover:text-destructive-text h-9 w-9"
              disabled={busy}
              onClick={() => {
                setDeleteError(null);
                setConfirmDelete(true);
              }}
              data-testid={`history-delete-${row.id}`}
              title="Remove this render from history"
              aria-label="Delete this render"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </Button>
          </div>

          {/* Work with this render lives under the Download row now
              (ADR 0137): one flush block in the media column — clip,
              Download, then the two things you do with the render — while
              the record column keeps the facts and the verdict. */}
          {/* Layout reset: the Work group starts at the media
              column's inset like everything else in the app —
              label over its buttons on the one line — while the
              column's rail structure itself is untouched. */}
          <div className="space-y-2 divider-fade px-3 py-3">
            <GroupLabel icon={Clapperboard}>Work with this render</GroupLabel>
            {/* The render's actions stack (Kasra's order, Dec 10
                2026): each button stands on its own full row —
                Demo + CTA first, the draft link under it — never
                side by side, the same stacked rhythm the Download
                row above keeps. */}
            <div
              className="flex flex-col gap-2"
              role="group"
              aria-label="Work with this render"
              data-testid="history-actions"
            >
              {hasClip && (
                <Button
                  variant="accent"
                  asChild
                  data-testid={`demo-cta-history-${row.id}`}
                  className="w-full"
                >
                  <Link to={`/demo-cta/${row.id}`} title="Wrap this clip in a phone mockup and add your close">
                    <Smartphone className="h-4 w-4" /> Demo + CTA
                  </Link>
                </Button>
              )}
              {hasLiveDraft(row) && (
                <Button
                  variant="secondary"
                  asChild
                  data-testid={`history-variation-${row.id}`}
                  className="w-full"
                >
                  <Link
                    to={isHookCta
                      ? `/hook-cta?project=${row.studio_project_id}`
                      : `/create?project=${row.studio_project_id}`}
                    onClick={() => recordSignal("plan_opened", "open_plan", signalRefs)}
                    title={isHookCta
                      ? isWinnerRow(row)
                        ? "Open this winner's hook in Hook + CTA for another take like this"
                        : "Reopen this hook in Hook + CTA \u2014 tweak one thing, the rest stays intact. Your verdicts on finished videos steer the next hook"
                      : isWinnerRow(row)
                        ? "Open this winner's plan in Create Video for another take like this"
                        : "Reopen this plan in Create Video \u2014 tweak one thing, the rest stays intact. Your verdicts on finished videos steer the next plan"}
                  >
                    <CopyPlus className="h-4 w-4" /> {isWinnerRow(row) ? "Another take like this" : isHookCta ? "Reopen this hook" : "Remix this plan"}
                  </Link>
                </Button>
              )}
            </div>
          </div>

          {/* The feedback block rides in the media column (ADR
              0153): the posted link and the results are actions on
              the render itself, so they join its action stack under
              the Work row — and their real height goes to the column
              that had room, instead of lengthening a record that
              already runs tall on a full card. Full cards are the
              only cards now (Nov 27 2026), so the block always
              stands here, open. */}
          <div className="history-media-feedback">
            <HistoryFeedback row={row} signalRefs={signalRefs} onUpdated={onUpdated} />
          </div>

        </div>

        <div
          id={detailId}
          role="region"
          aria-label="Render details"
          data-testid="history-detail-panel"
          className="history-detail min-w-0"
        >
          <div className="history-body">
            <div className="history-record min-w-0 space-y-5">
              {/* The render's identity opens the record (ADR 0150). Read
                  top to bottom in the order a founder actually scans: which
                  render this is (app, state, date), with its provenance
                  facts riding in the same header row as chips — model,
                  attempt and the template/script versions are how one take
                  is told from the next ("why does this take look different
                  from the last one?"), and as small labels in the header
                  they answer that without reading as a loose technical
                  line — then the hook that tells one row from another,
                  then what happened to it (posted, views, vote). This
                  stack is record content, not media: it used to ride under
                  the clip, where it made the media column the tall side
                  even after the video was capped (ADR 0149) and left the
                  record ending high above it with dead space at its foot.
                  The card balances by putting content in its right
                  column, never by stretching spacing. Length and goal
                  stay on the preview, where the clip they describe
                  plays. */}
              <div className="space-y-2" data-testid="history-summary">
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <span className="font-semibold">{row.brand_name || "Unassigned app"}</span>
                  <StatusBadge status={row.status} />
                  <span className="text-muted-foreground">{formatRenderDate(row.created_at)}</span>
                  <span className="flex flex-wrap items-center gap-1.5" data-testid="history-provenance">
                    {row.model && <FactChip>{row.model}</FactChip>}
                    {row.attempt > 1 && <FactChip>{`attempt ${row.attempt}`}</FactChip>}
                    {row.template_id && <FactChip>{`template v${row.template_version}`}</FactChip>}
                    <FactChip>{`script v${row.script_version}`}</FactChip>
                  </span>
                </div>
                <p className="break-words text-base font-semibold">
                  {row.hook_line ? sentenceCase(row.hook_line) : `${row.segment_role === "demo_cta" ? "Demo + CTA export" : "Render"} \u00b7 ${row.id.slice(0, 8)}`}
                </p>
                <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                  <span data-testid="history-result-line">{describeResults(row)}</span>
                  {isWinnerRow(row) && <FactChip>Winner</FactChip>}
                </div>
              </div>
              {/* The video's state and the founder's one call follow the
                  identity summary at the record's head. The joined
                  finished → posted line: export, post
                  copy, posted link and recorded results as a single line,
                  each item naming its state and walking to the control that
                  owns it — the controls themselves stay where they were, so
                  this line is their join, not a second set. Under it, the
                  one verdict on the whole video (ADR 0124): finished,
                  posted, measured — and judged. It is the only rating in
                  the app now; the per-element thumbs are gone, and this
                  verdict — on the whole video, frozen as it went out — is
                  what new plans and strategies learn from. Both used to
                  trail the summary under the clip; they ride in the record
                  now, under the summary that names the render they
                  complete. */}
              {(showJourney || row.status === "completed" || row.status === "archived") && (
                <div className="space-y-2">
                  {showJourney && (
                    <div
                      className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs"
                      data-testid={`history-journey-${row.id}`}
                      data-stage={journeyStage(row)}
                    >
                      <span className="font-semibold text-muted-foreground">Finished → posted:</span>
                      <span>Export ready</span>
                      <span aria-hidden="true" className="text-muted-foreground">·</span>
                      {isStory ? (
                        row.story_kit ? (
                          <button type="button" className="underline" onClick={openPostCopy}>Story kit written</button>
                        ) : (
                          <button type="button" className="underline" onClick={openPostCopy}>Story kit not written yet</button>
                        )
                      ) : row.post_kit ? (
                        <button type="button" className="underline" onClick={openPostCopy}>Post copy written</button>
                      ) : (
                        <button type="button" className="underline" onClick={openPostCopy}>Post copy not written yet</button>
                      )}
                      <span aria-hidden="true" className="text-muted-foreground">·</span>
                      {row.tiktok_url ? (
                        <span>Posted</span>
                      ) : (
                        <button type="button" className="underline" onClick={openResults}>Not posted yet</button>
                      )}
                      <span aria-hidden="true" className="text-muted-foreground">·</span>
                      {resultsLine ? (
                        <span>Results: {resultsLine}</span>
                      ) : (
                        <button type="button" className="underline" onClick={openResults}>No results yet</button>
                      )}
                    </div>
                  )}
                  {(row.status === "completed" || row.status === "archived") && (
                    <VideoVerdict
                      generationId={row.id}
                      value={row.video_verdict ?? null}
                      onChanged={(video_verdict) => onUpdated?.(row.id, { video_verdict })}
                    />
                  )}
                </div>
              )}
              {/* Identity lives once, in the summary at this record's head above — nothing below repeats it. */}
              {/* One container for the record's copy and context
                  (Kasra's order, Dec 10 2026, superseding the
                  ADR 0153 pair): Post copy and Plan context no
                  longer stand as two panels side by side, stretched
                  to one height — the context folds into this same
                  container under the post copy as one row of its
                  fields, and every box ends where its content
                  ends. The kit seats (written, empty, story) keep
                  their places at the container's head on the same
                  skeleton — header, hairline, content — and the
                  context row follows whichever stands. The long
                  caption is contained by the kit itself, so
                  nothing in this container can set a neighbour's
                  height either. */}
              {(row.post_kit || row.story_kit || showEmptyKit || showEmptyStoryKit || row.audience || row.demo_brief || row.location || row.goal) && (
                <section
                  className="rounded-xl border border-[color:var(--hairline)] bg-secondary/20 px-3 py-1.5"
                  data-testid={`history-record-panel-${row.id}`}
                >
                  {showEmptyStoryKit && (
                    <div
                      className="space-y-2 pb-3 pt-1.5"
                      data-testid={`history-story-kit-missing-${row.id}`}
                    >
                      <p className="flex items-center gap-2 py-1 text-sm font-semibold text-muted-foreground">
                        <ListChecks aria-hidden="true" className="h-3.5 w-3.5 shrink-0" />
                        <span>Story kit</span>
                      </p>
                      <p className="text-sm text-muted-foreground">
                        This story finished before its kit was written, so there is no story kit.
                      </p>
                    </div>
                  )}

                  {row.story_kit && (
                    <div
                      className="py-3"
                      data-testid={`history-story-kit-${row.id}`}
                    >
                      {/* A legacy story render's kit, read-only since
                          the Stories removal (ADR 0243): the slot is
                          the container's head, the kit's saved fields
                          are its content — no surface writes one
                          anymore. */}
                      <LegacyStoryKit storyKit={row.story_kit} />
                    </div>
                  )}

                  {showEmptyKit && (
                    <div
                      className="space-y-2 pb-3 pt-1.5"
                      data-testid={`history-generate-post-copy-${row.id}`}
                    >
                      <p className="flex items-center gap-2 py-1 text-sm font-semibold text-muted-foreground">
                        <MessageSquareText aria-hidden="true" className="h-3.5 w-3.5 shrink-0" />
                        <span>Post copy</span>
                      </p>
                      <p className="text-sm text-muted-foreground">
                        This render finished before its caption was written, so there is no post copy yet.
                      </p>
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={handleGeneratePostKit}
                        disabled={busy}
                        busy={busy}
                        data-testid={`history-generate-post-copy-button-${row.id}`}
                        className="gap-1.5"
                      >
                        <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                        {busy ? "Writing post copy" : "Generate post copy"}
                      </Button>
                    </div>
                  )}

                  {row.post_kit && (
                    <div data-testid={`history-post-copy-${row.id}`}>
                      <div className="flex items-center gap-2 py-1 text-sm font-semibold text-muted-foreground">
                        <MessageSquareText aria-hidden="true" className="h-3.5 w-3.5 shrink-0" />
                        <span>Post copy</span>
                      </div>
                      <div className="divider-fade py-3">
                        {/* The record's post copy pairs its hashtags
                            and cover text on one row under the
                            caption (Kasra's order, Dec 15 2026): the
                            wide pair is this seat's alone. The
                            record's context fields close the kit's
                            one box under that pair (Kasra's order,
                            Dec 15 2026): one nest for the copy and
                            its context, handed in here exactly when
                            the kit's fields box stands. Since the
                            Dec 17 2026 seat layout the box is the
                            detail seat grid, and the context rows
                            close it as seats of their own. The
                            cover text seat alone is editable here
                            (Kasra's order, Dec 17 2026): the
                            founder can replace the kit's cover
                            line in place and save it back to the
                            stored kit. */}
                        <PostKitSection
                          postKit={row.post_kit}
                          generationId={row.id}
                          onUpdated={(kit) => onUpdated(row.id, { post_kit: kit })}
                          pairHashtagsCoverWide
                          editableCoverText
                          contextFields={hasContextFields && kitFieldsStand ? (
                            <div className="history-detail-context" data-testid="history-context">
                              {contextRows}
                            </div>
                          ) : null}
                        />
                      </div>
                    </div>
                  )}

                  {hasContextFields && !kitFieldsStand && (
                    <div
                      className={(row.post_kit || row.story_kit || showEmptyKit || showEmptyStoryKit) ? "divider-fade" : undefined}
                      data-testid="history-context"
                    >
                      {/* The context's fields keep their own seat
                          only when no kit fields box stands to take
                          them in (the one-nest seat above, Kasra's
                          order, Dec 15 2026); the "Plan context"
                          heading and its target icon are gone in
                          both seats — the fields name themselves.
                          Since the Dec 17 2026 seat layout the own
                          seat is the standalone detail seat grid:
                          no outer panel of its own, the fields
                          standing as seats in the grid. */}
                      <dl className="history-detail-grid">
                        {contextRows}
                      </dl>
                    </div>
                  )}
                </section>
              )}

              {error && <p className="text-sm text-destructive-text">{error}</p>}
              {checkingRecovery && (
                <p className="text-sm text-muted-foreground" role="status">Checking recovered video\u2026</p>
              )}
              {strandedNote && (
                <p className="text-sm text-muted-foreground" role="status">{strandedNote}</p>
              )}

              {awaitingProvider && (
                /* The row's live state (ADR 0174): the poll never
                   retires an awaiting row, so there is no paused or
                   stopped state to announce — only whether checks are
                   running at the base cadence or have been slowed by
                   failures, in the render panel's words (ADR 0171). */
                <p role="status" className="text-sm text-muted-foreground" data-testid={`history-poll-state-${row.id}`}>
                  {pollState === "slowed"
                    ? "Still rendering — status checks are being slowed down right now, so History is checking less often. It has not stopped: the finished video will appear here."
                    : "Automatic checks are active — this render is still with the provider, and the finished video will appear here on its own when it lands."}
                </p>
              )}
              {submissionReview}
              {(retryRenderButton || recheckButton || retryStorageButton) && (
                <div className="flex flex-wrap justify-center gap-2">
                  {retryRenderButton}{recheckButton}{retryStorageButton}
                </div>
              )}
            </div>
          </div>
        </div>
      </div>

      <Dialog
        open={confirmDelete}
        onOpenChange={(open) => {
          if (deleting) return;
          setConfirmDelete(open);
          if (!open) setDeleteError(null);
        }}
      >
        <DialogContent data-testid={`delete-render-dialog-${row.id}`}>
          <DialogHeader>
            <DialogTitle>Delete this render?</DialogTitle>
            <DialogDescription>
              This cannot be undone. It removes the render from History and deletes its video file and post copy, so it cannot be played or downloaded here anymore.
            </DialogDescription>
          </DialogHeader>

          <ul className="list-disc space-y-1 pl-5 text-sm text-muted-foreground" data-testid={`delete-render-consequences-${row.id}`}>
            <li>Your project plan stays untouched.</li>
          </ul>

          {saveUrl && (
            <p className="text-sm text-muted-foreground" data-testid={`delete-render-download-hint-${row.id}`}>
              Download it first if you want to keep a copy.
            </p>
          )}

          {deleteError && (
            <Alert variant="destructive" data-testid={`delete-render-error-${row.id}`}>
              <AlertTriangle className="h-4 w-4" />
              <AlertDescription>{deleteError}</AlertDescription>
            </Alert>
          )}

          <DialogFooter>
            <Button
              variant="secondary"
              autoFocus
              onClick={() => setConfirmDelete(false)}
              disabled={deleting}
              data-testid={`delete-render-cancel-${row.id}`}
            >
              Cancel
            </Button>
            <Button
              variant="destructive"
              onClick={handleConfirmDelete}
              disabled={deleting}
              busy={deleting}
              data-testid={`delete-render-confirm-${row.id}`}
            >
              Delete permanently
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </article>
  );
});

export default function GenerationHistory() {
  const [rows, setRows] = useState([]);
  const [profiles, setProfiles] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [moreFiltersOpen, setMoreFiltersOpen] = useState(false);
  // Failed exports that created no server row: the save path files them in
  // the outbox, and they render here as repair cards above the list — so a
  // 413 never reads as a silently missing clip.
  // Bulk delete (Kasra's order, Nov 30 2026): select mode mirrors the
  // Assets page. The list stays clean until Select is tapped; in the
  // mode every card carries a checkbox, and one Delete selected
  // removes the ticked renders after one confirm that names the
  // count — the same promise-and-dialog pattern as the row's single
  // delete. Selection is page-local state: leaving the page drops it.
  const [selectMode, setSelectMode] = useState(false);
  const [selectedIds, setSelectedIds] = useState(() => new Set());
  const [bulkConfirmOpen, setBulkConfirmOpen] = useState(false);
  const [bulkBusy, setBulkBusy] = useState(false);
  const [bulkError, setBulkError] = useState(null);
  const exitSelectMode = useCallback(() => {
    setSelectMode(false);
    setSelectedIds(new Set());
  }, []);
  const toggleSelected = useCallback((row) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(row.id)) next.delete(row.id);
      else next.add(row.id);
      return next;
    });
  }, []);
  const handleBulkDelete = async () => {
    const picked = rows.filter((r) => selectedIds.has(r.id));
    if (!picked.length) return;
    setBulkBusy(true);
    setBulkError(null);
    try {
      const result = await api.bulkDeleteGenerations(picked.map((r) => r.id));
      const deletedIds = new Set(result?.deleted || []);
      const failed = result?.failed || [];
      // The answer is the truth, applied directly: deleted cards
      // leave, failed ones stay, exactly as the endpoint reports.
      if (deletedIds.size) {
        setRows((current) => current.filter((r) => !deletedIds.has(r.id)));
      }
      if (failed.length) {
        const reasons = [...new Set(failed.map((f) => f.reason).filter(Boolean))];
        setBulkError(
          `${failed.length} item${failed.length === 1 ? "" : "s"} could not be deleted` +
            (reasons.length ? `: ${reasons.join("; ")}` : ".")
        );
      }
      setBulkConfirmOpen(false);
      exitSelectMode();
    } catch (err) {
      // The call itself failed: nothing was applied, so the mode and
      // the picks stand and the failure names itself.
      setBulkConfirmOpen(false);
      setBulkError(getErrorMessage(err));
    } finally {
      setBulkBusy(false);
    }
  };
  // The URL owns filters, so back/forward and same-page links cannot disagree
  // with a second local copy. Preserve the clip anchor when editing a filter.
  const [searchParams] = useSearchParams();
  const location = useLocation();
  const navigate = useNavigate();
  const profileFilter = searchParams.get("profile") || "";
  const statusFilter = searchParams.get("status") || "";
  const query = searchParams.get("q") || "";
  // The kind filter (Kasra's order, Nov 30 2026): a plain render and
  // its Demo + CTA export stand as two rows with the same first clip
  // and the same hook, and read as duplicates. The URL owns it like
  // the other filters; it applies client-side like the search, over
  // the rows the server filters leave. "" shows every row, "render"
  // the plain renders, "demo_cta" the exports — a row's kind is its
  // segment_role, which the payload already carries.
  const kindFilter = searchParams.get("kind") || "";
  // A #generation-<id> deep link names one render. Resolve it early:
  // the pager and the scroll below settle on the named card once the
  // rows land.
  const hashId = (location.hash || "").startsWith("#generation-")
    ? location.hash.slice("#generation-".length)
    : "";
  const setFilter = (name, value) => {
    const next = new URLSearchParams(searchParams);
    if (value) next.set(name, value);
    else next.delete(name);
    navigate({ search: next.toString(), hash: location.hash }, { replace: true });
  };
  // Deep links load the same 200-row window as Analytics; other visits start
  // with 100 and offer a second page instead of silently cutting off history.
  const [limit, setLimit] = useState(() => location.hash.startsWith("#generation-") ? 200 : 100);
  // The pager navigates loaded rows; the reset below (after `sort`, which it
  // depends on) keeps a new filter, search, sort, or fetch window from
  // stranding the founder on page 3 of a one-page result.
  const [page, setPage] = useState(1);
  // Sort is client-side like the hook-text search: the endpoint owns
  // app + status filters, the page owns presentation. Uncounted renders
  // (no pasted-back views) always sort after counted ones.
  const [sort, setSort] = useState("newest");
  // Full cards only (Kasra's order, Nov 27 2026): the view toggle
  // and its compact scan rows are gone — every render stands as a
  // full card, by default and with no switch to flip.
  const updateRow = useCallback((id, patch) => {
    setRows((current) => current.map((row) => row.id === id ? { ...row, ...patch } : row));
  }, []);

  useEffect(() => {
    if (location.hash.startsWith("#generation-")) setLimit(200);
  }, [location.hash]);

  const loadRequest = useRef(null);
  const [linkedError, setLinkedError] = useState(null);

  const load = useCallback(async () => {
    loadRequest.current?.abort();
    const request = new AbortController();
    loadRequest.current = request;
    setLoading(true);
    setError(null);
    setLinkedError(null);

    let recent = [];
    try {
      const data = await api.getGenerationHistory({
        brand_profile_id: profileFilter || undefined,
        status: statusFilter || undefined,
        limit,
      });
      recent = data.generations || [];
    } catch (err) {
      if (!request.signal.aborted) setError(historyActionError(err, "load History"));
    }
    if (request.signal.aborted) return;

    if (hashId && !recent.some((row) => row.id === hashId)) {
      try {
        const target = await api.getGeneration(hashId, request.signal);
        if (request.signal.aborted) return;
        if (target?.id === hashId) recent = [target, ...recent];
        else setLinkedError("This linked result is unavailable.");
      } catch (err) {
        if (request.signal.aborted) return;
        setLinkedError([403, 404].includes(err.response?.status)
          ? "This linked result is unavailable. It may have been deleted or you may have lost access."
          : historyActionError(err, "open the linked result"));
      }
    }
    if (!request.signal.aborted) {
      setRows(recent);
      setLoading(false);
    }
  }, [hashId, profileFilter, statusFilter, limit]);

  useEffect(() => {
    load();
    return () => loadRequest.current?.abort();
  }, [load]);

  // Awaiting rows poll themselves through one hook; the page owns nothing
  // of the timer — rows in, finished rows out through updateRow.
  const pollStates = useAwaitingHistoryPoll(rows, updateRow);

  // The app filter is a convenience: its load failing must not silently
  // narrow the page to "All apps". It names itself with its own retry.
  const [profilesError, setProfilesError] = useState(null);
  const loadProfiles = useCallback(() => {
    setProfilesError(null);
    api.getAppProfiles()
      .then((d) => setProfiles(d.profiles || []))
      .catch((err) => {
        setProfiles([]);
        setProfilesError(getErrorMessage(err));
      });
  }, []);
  useEffect(() => {
    loadProfiles();
  }, [loadProfiles]);

  useTourEligibility("history", !loading && !error && rows.length === 0 && !profileFilter && !statusFilter && !query && !hashId);

  // One banner, driven by data: selection, words, and link each have one
  // owner in historyRepair, so the two cases cannot disagree.
  const attention = loading || rows.length === 0 ? null : getHistoryAttention(rows);
  const attentionWords = attention ? describeHistoryAttention(attention) : null;
  const attentionLink = attention ? historyAttentionLink(searchParams, attention) : null;

  // Hook-text search is client-side: founders remember "the plumber one",
  // not its status, and the endpoint only filters by app + status.
  // The kind filter composes into the same pass: a row is a Demo + CTA
  // export when its segment_role says so, and a plain render otherwise.
  const visible = (() => {
    const byKind = kindFilter
      ? rows.filter((r) => r.id === hashId || (r.segment_role === "demo_cta" ? "demo_cta" : "render") === kindFilter)
      : rows;
    const q = query.trim().toLowerCase();
    if (!q) return byKind;
    return byKind.filter((r) =>
      r.id === hashId || [r.hook_line, r.model, r.audience, r.demo_brief].some((v) =>
        String(v || "").toLowerCase().includes(q)
      )
    );
  })();

  // A reload can retire rows (a filter change, a finished poll), and
  // a client filter can hide them, so the selection keeps only ids
  // the filtered list still holds — the count below names that same
  // set, so what is ticked is always what is on screen.
  useEffect(() => {
    setSelectedIds((prev) => {
      if (!prev.size) return prev;
      const alive = new Set(visible.map((r) => r.id));
      const next = new Set([...prev].filter((id) => alive.has(id)));
      return next.size === prev.size ? prev : next;
    });
  }, [visible]);

  // One list (Kasra's order, Nov 27 2026): every render the search and
  // the server filters leave stands in a single run, whether or not it
  // carries post copy or plan context — the copy filter and its two
  // sections are gone, and the cards' own sections carry the copy.
  const completed = visible.filter((r) => r.status === "completed").length;
  const failed = visible.filter((r) => r.status === "failed").length;
  const ordered = sort === "views"
    ? [...visible].sort((a, b) => (b.tiktok_views ?? -1) - (a.tiktok_views ?? -1))
    : visible;
  // The render window over the loaded rows: at most one page mounts. The
  // fetch window above still owns how many rows arrive; this owns how many
  // are in the DOM. Clamped, never empty-headed: a shrink lands on page 1
  // via the reset above, and a mid-list page survives deletions.
  const pageCount = Math.max(1, Math.ceil(ordered.length / HISTORY_PAGE_SIZE));
  const safePage = Math.min(page, pageCount);
  const paged = ordered.slice((safePage - 1) * HISTORY_PAGE_SIZE, safePage * HISTORY_PAGE_SIZE);
  const renderRow = (row) => (
    <GenerationRow
      key={row.id}
      row={row}
      onChanged={load}
      onUpdated={updateRow}
      deepLinked={hashId !== "" && hashId === row.id}
      pollState={pollStates[row.id] || "active"}
      selectable={selectMode}
      selected={selectedIds.has(row.id)}
      onToggleSelect={toggleSelected}
    />
  );
  // Turning the page swaps the rows above the fold, so bring the list back
  // into view instead of stranding the founder at its bottom. The pager
  // buttons survive the turn, so the activating control keeps focus.
  const listRef = useRef(null);
  const goToPage = useCallback((next) => {
    setPage(next);
    // A manual page turn consumes the deep link: the anchor named a render,
    // not a standing claim on the pager, so leaving it would pull every
    // later turn back to the linked clip's page.
    if (location.hash) {
      navigate({ search: searchParams.toString(), hash: "" }, { replace: true });
    }
    const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;
    listRef.current?.scrollIntoView?.({ block: "start", behavior: reduce ? "auto" : "smooth" });
  }, [location.hash, navigate, searchParams]);
  // Focus needs no rescue here: the filter and sort controls that caused the
  // reset stay mounted, so focus is already somewhere sensible.
  useEffect(() => {
    setPage(1);
  }, [profileFilter, statusFilter, query, kindFilter, sort, limit]);

  // A #generation-<id> deep link (Analytics "View render") lands on a page
  // whose rows arrive after the fetch, so the browser's native anchor scroll
  // has nothing to land on. Settle it here once rows exist: bring the card
  // into view, so the link names a render that is
  // actually shown rather than a card somewhere below the fold.
  // A new anchor names the row to scroll to.
  // The deep link names a render, not a page: when the row sits past the
  // render window, jump the pager to its page exactly once per anchor. The
  // guard keeps manual pager turns on the page the founder chose instead of
  // pulling every turn back to the linked clip.
  const deepLinkHandledRef = useRef(null);
  useEffect(() => {
    if (!hashId) {
      deepLinkHandledRef.current = null;
      return;
    }
    if (!shouldApplyDeepLinkPage(deepLinkHandledRef.current, hashId)) return;
    if (ordered.length === 0) return;
    const index = ordered.findIndex((row) => row.id === hashId);
    if (index !== -1) {
      setPage(pageForRowIndex(index, HISTORY_PAGE_SIZE));
      deepLinkHandledRef.current = hashId;
    }
  }, [hashId, ordered]);
  useEffect(() => {
    if (!hashId || rows.length === 0) return;
    document.getElementById(`generation-${hashId}`)?.scrollIntoView?.({ block: "nearest" });
    // safePage re-fires this once the jump above mounts the named row; without
    // it the scroll runs while the row is still on another page.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hashId, rows, safePage]);

  return (
    <PageFrame className="space-y-7">
      <PageHeader
        data-testid="history-header"
        icon={HistoryIcon}
        title="History"
        description="Review finished clips, copy post kits, and log real results."
      />
      <div className="history-filters space-y-2" aria-label="History filters">
        {/* Layout reset: the filter row starts at its area's
            inset, like every other control row in the app —
            nothing centered. */}
        <div className="flex flex-wrap items-center gap-2">
          <label className="sr-only" htmlFor="history-search">Search by hook text</label>
          <input
            id="history-search"
            type="search"
            value={query}
            onChange={(e) => setFilter("q", e.target.value)}
            placeholder="Search hooks…"
            aria-label="Search by hook text"
            data-testid="history-search"
            data-active={query ? "true" : undefined}
            className={PILL_SELECT_CLASS}
          />
          {/* The top row's three controls (Kasra's order, Nov 27
              2026): the search, the app picker and the sort stand
              adjacent, in that order. The sort stays a dropdown —
              it is a true sort, not a filter pick. The copy filter
              that stood here is gone whole: the list no longer
              splits on post copy or plan context. The sort never
              wears the active-filter face (Kasra's order, later
              Nov 27 2026): picking Most viewed used to flip it to
              the indigo selected treatment, so the control stopped
              looking like itself after a pick — it keeps the one
              plain toggle face before, during and after any pick,
              so no dataActive is ever passed for it. */}
          <AppPicker
            profiles={profiles}
            value={profileFilter}
            onChange={(value) => setFilter("profile", value)}
            allLabel="All apps"
            ariaLabel="Filter by app"
          />
          <label className="sr-only" htmlFor="history-sort">Sort history</label>
          <AppSelect
            id="history-sort"
            value={sort}
            onChange={setSort}
            ariaLabel="Sort history"
            testId="history-sort"
            className={PILL_SELECT_CLASS}
            options={[
              { value: "newest", label: "Newest first" },
              { value: "views", label: "Most viewed" },
            ]}
          />
          <button type="button" className="history-more-filters pill-studio tap-chip filter-control focus-ring h-8 rounded-full border border-[color:var(--hairline)] px-3 text-sm font-semibold"
            data-active={statusFilter || kindFilter ? "true" : undefined}
            aria-expanded={moreFiltersOpen} aria-controls="history-secondary-filters" onClick={() => setMoreFiltersOpen((open) => !open)}>
            More filters{statusFilter || kindFilter ? " (active)" : ""} <ChevronDown aria-hidden="true" className={`inline h-3.5 w-3.5 ${moreFiltersOpen ? "rotate-180" : ""}`} />
          </button>
          {/* The secondary group holds the status dropdown and
              the kind dropdown: at desktop widths the wrapper
              renders as contents in index.css, so both dropdowns
              stand as items of this same row; below that width the
              wrapper keeps its disclosure behaviour, opening as a
              full-width row of its own. The top row above keeps
              its three controls — the kind filter is a filter pick,
              not a fourth seat there. */}
          <div id="history-secondary-filters" className="history-secondary-filters flex-wrap items-center gap-2" data-expanded={moreFiltersOpen}>
            <label className="sr-only" htmlFor="history-status-filter">Filter by status</label>
            {/* The status dropdown (Kasra's order, Dec 8 2026 —
                "all should be drop down, no toggles here"): the
                filter's six standings are the dropdown's options,
                writing the same filter value the Nov 27 2026
                slider's stops wrote; only the control changed. */}
            <div id="history-status-filter" data-value={statusFilter}
              data-active={statusFilter ? "true" : undefined}>
              <AppSelect
                options={[
                  { value: "", label: "All statuses" },
                  ...["completed", "failed", "generating", "submitted", "archived"].map((s) => (
                    { value: s, label: humanize(s) }
                  )),
                ]}
                value={statusFilter}
                onChange={(value) => setFilter("status", value)}
                testId="history-status-filter"
                ariaLabel="Filter by status"
                className={PILL_SELECT_CLASS}
                dataActive={Boolean(statusFilter)}
              />
            </div>
            <label className="sr-only" htmlFor="history-kind-filter">Filter by kind</label>
            {/* The kind dropdown (Kasra's order, Dec 8 2026,
                superseding the Nov 30 2026 slider — filter only,
                no badges on the cards): its three options separate
                the plain renders from the Demo + CTA exports that
                reuse the same first clip and hook, so the pair no
                longer reads as a duplicate. The option names are
                the page's own nouns — the card's fallback titles
                are "Render" and "Demo + CTA export". */}
            <div id="history-kind-filter" data-value={kindFilter}
              data-active={kindFilter ? "true" : undefined}>
              <AppSelect
                options={[
                  { value: "", label: "All videos" },
                  { value: "render", label: "Renders" },
                  { value: "demo_cta", label: "Demo + CTA exports" },
                ]}
                value={kindFilter}
                onChange={(value) => setFilter("kind", value)}
                testId="history-kind-filter"
                ariaLabel="Filter by kind"
                className={PILL_SELECT_CLASS}
                dataActive={Boolean(kindFilter)}
              />
            </div>
          </div>
          {/* The toolbar's right cluster (ADR 0204): the attention
              banner's action renders here whenever the banner shows —
              the banner itself keeps its sentence only. Same button,
              same label, same link the banner carried under
              ADR 0189; only the seat changed. The cluster carries
              the far-right seat (ml-auto), apart from the filters it
              does not belong to. The view toggle that shared this
              cluster is gone (Nov 27 2026): full cards are the only
              view, so there is nothing left to switch. */}
          <div className="ml-auto flex items-center gap-2">
            {attention && (
              <Button variant="secondary" size="sm" asChild>
                <Link to={{ search: attentionLink.search, hash: attentionLink.hash }} data-testid="history-attention-review">
                  {attentionWords.cta} <ChevronRight className="h-3.5 w-3.5" />
                </Link>
              </Button>
            )}
          </div>
        </div>
        {profilesError && (
          <span role="alert" className="flex items-center gap-1 text-sm text-destructive-text">
            {profilesError}{" "}
            <button type="button" className="underline" onClick={loadProfiles} data-testid="profiles-retry">Try again</button>
          </span>
        )}
      </div>

      {error && (
        <Alert variant="destructive">
          <AlertTriangle className="h-4 w-4" />
          <AlertDescription className="flex flex-wrap items-center gap-2">
            <span>{error}</span>
            <Button variant="secondary" size="sm" onClick={load} data-testid="history-retry">
              Try again
            </Button>
          </AlertDescription>
        </Alert>
      )}

      {linkedError && (
        <Alert variant="destructive" data-testid="history-linked-result-error">
          <AlertTriangle className="h-4 w-4" />
          <AlertDescription className="flex flex-wrap items-center gap-2">
            <span>{linkedError}</span>
            <Button variant="secondary" size="sm" onClick={load}>Try again</Button>
          </AlertDescription>
        </Alert>
      )}

      {!loading && <PendingSaveRecovery onResolved={load} />}

      {attention && (
        <Alert variant="warning" data-testid="history-attention">
          <AlertTriangle className="h-4 w-4" />
          {/* The banner is its sentence only (ADR 0204): the action
              ADR 0189 set inline after the guidance now renders in the
              toolbar's right cluster, beside the view toggle. The
              words here are unchanged — only the action's seat moved. */}
          <AlertDescription>
            <span data-testid="history-attention-text">
              {attentionWords.summary}
              {attentionWords.guidance}
            </span>
          </AlertDescription>
        </Alert>
      )}

      {bulkError && (
        <Alert variant="destructive" data-testid="history-bulk-error">
          <AlertTriangle className="h-4 w-4" />
          <AlertDescription>{bulkError}</AlertDescription>
        </Alert>
      )}

      {loading ? (
        /* Mirrors the finished card exactly (ADR 0143), not a centered
           spinner and not a lone phone-shaped box: the same flush card,
           the same two columns, the frame at its full width and 9:16
           height, and a placeholder row wherever the Download row, the
           Work with this render row, the feedback block and the record
           will sit, the summary placeholder at the record's head
           (ADR 0150) and its two section placeholders paired as the
           finished sections pair (ADR 0153) — so when the rows land,
           nothing on the page moves. The skeleton is the media column
           plus the record, because that is all an attached card is. */
        <div className="space-y-4" aria-label="Loading history" data-testid="history-loading">
          {[0, 1, 2].map((i) => (
            <div key={i} className="surface surface-flush history-card min-w-0" aria-hidden="true">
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
                  {/* The feedback placeholder rides in the media
                      column under the work row, where the finished
                      card's feedback block sits (ADR 0153). */}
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
                      {/* One container placeholder, as the finished
                          record's one container stands (Dec 10 2026):
                          the copy's lines, then the context row's. */}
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
          ))}
        </div>
      ) : shouldShowHistoryEmpty({ loading, error, rowsLength: rows.length }) ? (
        <EmptyState
          illustration={<HistoryEmptyArt />}
          title="No videos yet"
          description="Create Video saves generated Hook + Story clips here."
          action={
            <div className="flex flex-col items-center gap-3">
              <Button variant="accent" asChild>
                <Link to="/create">
                  Create a video <ChevronRight className="h-4 w-4" />
                </Link>
              </Button>
              <TourStartLink tourId="history" />
            </div>
          }
        />
      ) : (
        <div className="history-grid page-content-enter" data-testid="history-list" ref={listRef}>
          {/* The count heads the list it counts, and the bulk
              delete's Select seat rides the same row (the Assets
              pattern): out of select mode the row carries the count
              and the Select button; in the mode it carries the
              running count, Delete selected and Cancel. */}
          {(selectMode || visible.length > 0) && (
            <div className="col-span-full flex flex-wrap items-center justify-between gap-2">
              {selectMode ? (
                <span className="text-sm text-muted-foreground" role="status" data-testid="history-select-count">
                  {selectedIds.size} of {visible.length} selected
                </span>
              ) : visible.length > 1 ? (
                <span className="text-sm text-muted-foreground">
                  {visible.length} results · {completed} completed · {failed} failed
                </span>
              ) : (
                <span />
              )}
              <div className="flex flex-wrap items-center gap-2">
                {selectMode ? (
                  <>
                    <Button
                      variant="accent"
                      size="sm"
                      disabled={bulkBusy || selectedIds.size === 0}
                      busy={bulkBusy}
                      onClick={() => {
                        setBulkError(null);
                        setBulkConfirmOpen(true);
                      }}
                      data-testid="history-bulk-delete"
                    >
                      <Trash2 className="h-3.5 w-3.5" /> Delete selected
                    </Button>
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={exitSelectMode}
                      data-testid="history-select-cancel"
                    >
                      Cancel
                    </Button>
                  </>
                ) : (
                  visible.length > 0 && (
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() => setSelectMode(true)}
                      data-testid="history-select-toggle"
                    >
                      Select
                    </Button>
                  )
                )}
              </div>
            </div>
          )}
          {visible.length === 0 && rows.length > 0 && (
            <p className="col-span-full text-sm text-muted-foreground" role="status">
              {query.trim()
                ? <>No renders match “{query.trim()}”. Clear the search to see everything.</>
                : kindFilter === "demo_cta"
                  ? <>No Demo + CTA exports match this filter. Clear the filters to see everything.</>
                  : <>No renders match this filter. Clear the filters to see everything.</>}
            </p>
          )}
          {/* One run of cards (Kasra's order, Nov 27 2026): renders
              carrying post copy or plan context and renders carrying
              neither stand in the same list, in the sorted order —
              no section split, no per-side counts. Stable row keys
              let React reorder without remounting, so sorting or
              filtering never drops focus and typed input mid-edit. */}
          {paged.map(renderRow)}
          {rows.length >= limit && limit < 200 && (
            <div className="col-span-full flex justify-center pt-2">
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setLimit(200)}
                data-testid="history-show-more"
              >
                Show more <ChevronDown className="h-3.5 w-3.5" />
              </Button>
            </div>
          )}
        </div>
      )}
      {/* The pager navigates the loaded rows; show-more above still owns how
          many rows load. Numbered buttons all stay mounted so turning pages
          never unmounts the control holding focus. At most four pages: the
          fetch window caps at 200 rows of 50. */}
      {pageCount > 1 && (
        <nav aria-label="History pages" data-testid="history-pager" className="flex items-center justify-center gap-1 pt-2">
          <Button
            variant="secondary"
            size="sm"
            disabled={safePage === 1}
            onClick={() => goToPage(safePage - 1)}
            data-testid="history-prev-page"
            aria-label="Previous page"
          >
            <ChevronLeft className="h-3.5 w-3.5" />
          </Button>
          {Array.from({ length: pageCount }, (_, i) => i + 1).map((n) => (
            <Button
              key={n}
              variant="secondary"
              size="sm"
              onClick={() => goToPage(n)}
              data-testid={`history-page-${n}`}
              aria-label={`Page ${n}`}
              aria-current={n === safePage ? "page" : undefined}
            >
              {n}
            </Button>
          ))}
          <Button
            variant="secondary"
            size="sm"
            disabled={safePage === pageCount}
            onClick={() => goToPage(safePage + 1)}
            data-testid="history-next-page"
            aria-label="Next page"
          >
            <ChevronRight className="h-3.5 w-3.5" />
          </Button>
          <span className="ml-2 text-sm text-muted-foreground" data-testid="history-page-status">
            Page {safePage} of {pageCount}
          </span>
        </nav>
      )}

      {/* The one confirmation for a bulk delete: the ask names the
          count, states that it cannot be undone, and carries single
          delete's own consequence line — the picked renders, their
          video files and post copy go; the project plans stay
          untouched. Nothing is deleted while this is open: Cancel is
          the focused default, and the delete runs only from the
          confirm button. */}
      <Dialog
        open={bulkConfirmOpen}
        onOpenChange={(open) => {
          if (bulkBusy) return;
          setBulkConfirmOpen(open);
        }}
      >
        <DialogContent data-testid="history-bulk-delete-dialog">
          <DialogHeader>
            <DialogTitle>
              {`Delete ${selectedIds.size} item${selectedIds.size === 1 ? "" : "s"}?`}
            </DialogTitle>
            <DialogDescription>This cannot be undone.</DialogDescription>
          </DialogHeader>

          <ul
            className="list-disc space-y-1 pl-5 text-sm text-muted-foreground"
            data-testid="history-bulk-delete-consequences"
          >
            <li>
              Only the picked renders go — their video files and post copy are
              deleted with them. Your project plans stay untouched.
            </li>
          </ul>

          <DialogFooter>
            <Button
              variant="secondary"
              autoFocus
              onClick={() => setBulkConfirmOpen(false)}
              disabled={bulkBusy}
              data-testid="history-bulk-delete-cancel"
            >
              Cancel
            </Button>
            <Button
              variant="accent"
              onClick={handleBulkDelete}
              disabled={bulkBusy}
              busy={bulkBusy}
              data-testid="history-bulk-delete-confirm"
            >
              Delete items
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </PageFrame>
  );
}
