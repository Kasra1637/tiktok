import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { Badge } from "../components/ui/badge";
import { Alert, AlertDescription } from "../components/ui/alert";
import PageHeader from "../components/PageHeader";
import PageFrame from "../components/PageFrame";
import EmptyState from "../components/EmptyState";
import { SectionCard, GroupLabel } from "../components/SectionCard";
import { AppPicker, PILL_SELECT_CLASS } from "../components/AppPicker";
import { AppSelect } from "../components/AppSelect";
import { Skeleton } from "../components/ui/skeleton";
import { api, getErrorMessage, mediaUrl, ASSET_MAX_BYTES } from "../lib/api";
import { FactChip, FactList } from "../components/FactChip";
import { resolveActiveProfileId, profileLabel, partitionProfiles } from "../lib/profileSelection";
import { readCurrentAppId, rememberCurrentAppId } from "../lib/currentApp";
import { useTourEligibility } from "../components/onboarding/OnboardingProvider";
import { DeleteAssetConfirmDialog } from "../components/studio/DeleteAssetConfirmDialog";
import { BulkDeleteConfirmDialog } from "../components/studio/BulkDeleteConfirmDialog";
import { Checkbox } from "../components/ui/checkbox";
import {
  Images, AlertTriangle, Upload, Trash2, Archive, ArchiveRestore,
  ShieldCheck, Paperclip, UserRound, Music, Link2, Check, ImageOff, X, Info,
  Film,
} from "lucide-react";

// The library holds three kinds (ADR 0274): the character reference — the
// only kind passed to the video model as an identity reference, and the
// only kind that can be attached to a project — plus the Demo + CTA kinds,
// screen_recording (a video clip) and screenshot (an image), which the
// editor files here when a founder adds them. Rows of retired kinds can
// still sit in the library from before; they can be archived or deleted
// here but never attached again.
//
// Uploads from this page are unconditional rather than chosen — this
// used to be a one-option <select>, a dropdown whose only possible
// answer read as a choice the founder had to get right and changed
// nothing. The kind follows the file instead: a photo is the presenter
// photo, and on the standalone page a video clip files as a screen
// recording, kept for later use (Kasra's order, Dec 3 2026) — the same
// kind Demo + CTA's uploads already carry. The embedded presenter seat
// takes the photo only, exactly as before.
const UPLOAD_KIND = "character_reference";

// The backend's own media families (ASSET_ALLOWED_EXT in the assets
// router): the images the picker has always offered, plus the video
// extensions. The kind decision reads the same extensions the server
// checks the uploaded file against.
const IMAGE_UPLOAD_ACCEPT = "image/png,image/jpeg,image/webp,image/gif";
const VIDEO_UPLOAD_EXTS = [".mp4", ".mov", ".webm"];
const VIDEO_UPLOAD_ACCEPT = VIDEO_UPLOAD_EXTS.join(",");

function uploadKindFor(file, embedded) {
  if (embedded) return UPLOAD_KIND;
  const name = (file?.name || "").toLowerCase();
  return VIDEO_UPLOAD_EXTS.some((ext) => name.endsWith(ext))
    ? "screen_recording"
    : UPLOAD_KIND;
}

// The kinds the library accepts today. Anything else on a row is retired.
const LIBRARY_KINDS = ["character_reference", "screen_recording", "screenshot"];

// Plain-words names for the kinds a founder meets as files, shown on the
// row beside its facts. The character reference needs none — the section
// it lives in already says it is the presenter photo.
const KIND_LABELS = {
  screen_recording: "Video clip",
  screenshot: "Image",
  voice_sample: "Voice sample",
  voice_reference: "Voice reference",
};

function isVideoAsset(asset) {
  return asset.kind === "screen_recording" || asset.kind === "background_video";
}

// The audio family (Dec 21 2026): the retired bare "audio" kind and
// the character's voice sample — one group, one player, one thumb.
// The voice reference joins the family Dec 22 2026, the sample's
// own shape: the character's clip, grouped and played as audio.
function isAudioAsset(asset) {
  return asset.kind === "audio" || asset.kind === "voice_sample" || asset.kind === "voice_reference";
}

function humanize(value) {
  return String(value || "").replace(/[-_]/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function formatSeconds(value) {
  const seconds = Number(value);
  if (!Number.isFinite(seconds) || seconds < 0) return "";
  return `${seconds % 1 === 0 ? seconds : seconds.toFixed(1)}s`;
}

/**
 * An asset's thumbnail, which degrades instead of breaking.
 *
 * A failed image load paints the ALT TEXT across the frame, so a photo whose
 * `media_url` 404s rendered its own filename spilling out of a 56px box — which
 * reads as a layout bug rather than a missing file, and hides the real cause.
 * `onError` swaps in a neutral placeholder that keeps the box's exact shape, so
 * a broken source looks broken on purpose and the name stays where it belongs,
 * in the row's text.
 *
 * `media_url` is signed at serialization with a 12h TTL, and the server
 * re-signs fresh on every list — but an asset card the founder leaves open
 * long enough (page kept open past expiry, backend restarted with a fresh
 * per-process signing key) carries a dead signature, so every thumbnail in
 * the list breaks at once while the rows themselves are fine. The first
 * failure therefore asks the parent for a fresh list, which mints new
 * signatures; only a second consecutive failure is shown as missing. The
 * `src` guard stops the refetch from looping on a genuinely missing file —
 * a fresh URL that still does not load is a missing asset, not an expiry.
 *
 * A video's tile shows the server-made poster when the asset carries one:
 * the bare video element paints no frame on its own, so the row stood as
 * an empty dark box even though the picture existed. The poster rides the
 * same error path as a photo; without one the video element stands as it
 * always did.
 */
function AssetThumb({ asset, isVideo, isAudio, onRefresh }) {
  const [failed, setFailed] = useState(false);
  const [retriedSrc, setRetriedSrc] = useState(null);
  const src = asset.media_url;
  useEffect(() => {
    setFailed(false);
    setRetriedSrc(null);
  }, [src]);
  const handleError = () => {
    if (retriedSrc !== src && onRefresh) {
      setRetriedSrc(src);
      onRefresh();
      return;
    }
    setFailed(true);
  };
  return (
    <div className="h-14 w-14 shrink-0 overflow-hidden rounded-lg bg-secondary/40">
      {!src ? null : failed || isAudio ? (
        <div
          className="flex h-full w-full items-center justify-center text-muted-foreground"
          aria-hidden="true"
        >
          {isAudio ? <Music className="h-5 w-5" /> : <ImageOff className="h-5 w-5" />}
        </div>
      ) : isVideo && asset.poster_url ? (
        <img
          src={mediaUrl(asset.poster_url)}
          alt=""
          className="h-full w-full object-cover"
          loading="lazy"
          decoding="async"
          onError={handleError}
        />
      ) : isVideo ? (
        <video src={mediaUrl(src)} className="h-full w-full object-cover" muted />
      ) : (
        <img
          src={mediaUrl(src)}
          alt={asset.label || asset.name || asset.kind}
          className="h-full w-full object-cover"
          loading="lazy"
          decoding="async"
          onError={handleError}
        />
      )}
    </div>
  );
}

/**
 * The photograph a draft uses, when the library cannot describe it.
 *
 * The draft's own attachment list is the authority on whether a photo is
 * attached — it is what the render will actually use. The library row is only a
 * richer view of the same file, and it is not always available: the list can be
 * empty, still loading, or the asset can have been archived since it was
 * attached. Promoting the library row alone therefore made the section claim no
 * photo was attached while one demonstrably was, which is worse than showing less
 * detail. So when the file cannot be described, the attachment itself is still
 * reported — name, what it is used for, and the control that detaches it.
 */
function AttachedReference({ attachment, onDetach, busy, flat = false }) {
  const name = attachment.label || String(attachment.asset_id || "").slice(0, 8);
  return (
    <div
      className={
        flat
          ? "flex flex-wrap items-center gap-3"
          : "flex flex-wrap items-center gap-3 rounded-xl border border-[color:var(--indigo-35)] bg-[color:var(--indigo-6)] p-5"
      }
    >
      <span className="min-w-0 flex-1 truncate text-base font-semibold">{name}</span>
      <span className="shrink-0 text-sm text-muted-foreground">Used for the whole video</span>
      {onDetach && (
        <Button
          variant="secondary"
          size="sm"
          disabled={busy}
          onClick={() => onDetach({ id: attachment.asset_id, label: name, kind: attachment.kind })}
          title="Detach from current video"
        >
          <X className="h-3.5 w-3.5" /> Remove
        </Button>
      )}
    </div>
  );
}

function AssetRow({
  asset,
  onDelete,
  onArchive,
  onAttach,
  onDetach,
  onRefresh,
  embedded = false,
  flat = false,
  projectId,
  attached,
  attachDisabled,
  attachBusy,
  busy,
  highlight = false,
  uploadWarning = "",
  // Select mode (the standalone page only): the row carries a checkbox
  // and a click anywhere on the tile ticks it. The row's own controls
  // keep their jobs — the click handler below ignores any click that
  // lands on a control, so Delete, Archive and the rest never tick.
  selectable = false,
  selected = false,
  onToggleSelect,
}) {
  const isVideo = isVideoAsset(asset);
  const isAudio = isAudioAsset(asset);
  // Rows of retired kinds still render — archive and delete stay available so
  // the library can be cleaned — but they can never be attached again.
  const isRetired = !LIBRARY_KINDS.includes(asset.kind);
  const uses = asset.used_in || [];
  const attachable = Boolean(projectId && onAttach);
  const usable = attachable && asset.status === "active" && asset.rights_confirmed;
  // "Attach" named the mechanism, not the outcome: nothing on screen said what
  // attaching did, so the button read as a mystery action. It links this
  // photograph to the draft the founder is working on, which is what the studio
  // needs and what the section is for.
  //
  // It is also hidden, not merely disabled, when the draft already holds a
  // face. Embedded in the wizard an upload attaches itself (see handleUpload),
  // so on the row that matters this button was a second route to something the
  // app had already done — and a permanently disabled control invites the
  // question of what went wrong.
  const slotHeldByAnother = attachDisabled && !busy && asset.kind === "character_reference";
  return (
    <div
      className={`${flat ? "" : "inset-panel "}space-y-2${highlight || selected ? " ring-2 ring-[color:var(--brand-indigo)]/40" : ""}`}
      data-new-upload={highlight ? "true" : undefined}
      data-selected={selected ? "true" : undefined}
      onClick={
        selectable
          ? (e) => {
              if (e.target.closest("button, a, input, audio, video, [role='checkbox']")) return;
              onToggleSelect?.(asset);
            }
          : undefined
      }
    >
      <div className="flex items-center gap-3">
        {selectable && (
          <Checkbox
            checked={selected}
            onCheckedChange={() => onToggleSelect?.(asset)}
            aria-label={`Select ${asset.label || asset.name || "asset"}`}
            data-testid="asset-select-checkbox"
            data-asset-id={asset.id}
            className="h-5 w-5"
          />
        )}
        <AssetThumb asset={asset} isVideo={isVideo} isAudio={isAudio} onRefresh={onRefresh} />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="truncate text-base font-semibold">
              {asset.label || asset.name || humanize(asset.kind)}
            </span>
            {asset.status === "archived" && (
              <Badge variant="secondary" className="text-xs">Archived</Badge>
            )}
            {!asset.rights_confirmed && (
              <Badge variant="secondary" className="text-xs">Rights unconfirmed</Badge>
            )}
            {/* Pre-flight face check, counted at upload time. A photo with no
                detectable face — or several competing ones — is what the
                video provider's privacy filter refuses at generation time. */}
            {asset.face_count === 0 && (
              <Badge variant="secondary" className="text-xs">No face detected — may be refused</Badge>
            )}
            {Number(asset.face_count) >= 2 && (
              <Badge variant="secondary" className="text-xs">
                Faces detected: {asset.face_count} — may be flagged
              </Badge>
            )}
            {/* The embedded row states it beside Remove instead, so the
                same attached photo never claims it twice. */}
            {attachable && attached && !embedded && (
              <Badge variant="secondary" className="text-xs">
                <Check className="mr-1 h-3 w-3" /> Attached
              </Badge>
            )}
          </div>
          {asset.notes && <p className="mt-0.5 text-sm text-muted-foreground">{asset.notes}</p>}
          {uploadWarning && (
            <p className="mt-0.5 text-sm text-muted-foreground" role="status">
              {uploadWarning}
            </p>
          )}
          {/* Facts as chips, not a middot sentence. The badges above are status
              ("Archived", "Rights unconfirmed") and stay badges; a date and a
              duration are measurements, and this is the same vocabulary the
              generation row uses for them. */}
          {(KIND_LABELS[asset.kind] || asset.created_at || asset.duration_seconds) && (
            <FactList className="mt-1">
              {KIND_LABELS[asset.kind] ? (
                <FactChip>{KIND_LABELS[asset.kind]}</FactChip>
              ) : null}
              {asset.created_at ? (
                <FactChip>Uploaded {new Date(asset.created_at).toLocaleDateString()}</FactChip>
              ) : null}
              {asset.duration_seconds ? (
                <FactChip>{formatSeconds(asset.duration_seconds)}</FactChip>
              ) : null}
            </FactList>
          )}
          <UsageHistory uses={uses} embedded={embedded} />
        </div>
        <div className="flex shrink-0 gap-1">
          {attachable && asset.kind === "character_reference" && !attached && !slotHeldByAnother && (
            <Button
              variant="secondary"
              size="sm"
              disabled={!usable || attachDisabled || attachBusy || busy}
              busy={attachBusy}
              title={
                asset.status !== "active"
                    ? "Restore this asset before using it."
                    : !asset.rights_confirmed
                      ? "Confirm rights before using this asset in a project."
                      : "Uses this photograph as the face for the video you are building"
              }
              onClick={() => onAttach(asset)}
            >
              <Link2 className="h-3.5 w-3.5" /> Use this photo
            </Button>
          )}
          {/* Detaching lives on the photograph itself, so the one card that says
              which photo this video uses is also where that photo is removed
              from the video. It used to be a second card further down the step
              with its own Remove, which meant the photo the founder was looking
              at and the control that changed it were never in the same place. */}
          {/* The attached state reads beside Remove, not up in the title:
              a green branded check to the left of the control that undoes it,
              so the photo that is on the video says so where it is removed. */}
          {embedded && attached && onDetach && (
            <>
              <span className="inline-flex shrink-0 items-center gap-1 text-xs font-semibold text-muted-foreground">
                <Check className="h-3.5 w-3.5 text-green-500" aria-hidden="true" /> Attached
              </span>
              <Button
                variant="secondary"
                size="sm"
                disabled={busy}
                busy={busy}
                onClick={() => onDetach(asset)}
                title="Detach from current video"
              >
                <X className="h-3.5 w-3.5" /> Remove
              </Button>
            </>
          )}
          {/* Archive and Delete are held at the right edge with a gap before
              them, so they cannot be reached by muscle memory on the way to
              "Use this photo" — the same rule the generation card's action bar
              follows. No hairline here: this is a compact row in a list, and a
              divider between a one-line description and three small buttons
              repeated down the page reads as scaffolding rather than
              structure. The divider belongs on the card, not the row.
              Both wear their names as text, not icons alone (ADR 0248):
              as two small glyphs beside Remove they read as duplicate
              bins — Kasra's screenshot of the Hook + CTA page showed
              exactly that — while the actions are distinct (archive
              shelves the asset and can be undone; delete is final), so
              each reads as its own labeled action.
              In the presenter photo section (the embedded usage, on
              HookSnap and Create alike) Archive does not stand at all
              (Kasra's order, Nov 29 2026): the row there is Attached /
              Remove / Delete, and shelving the face belongs to the
              Assets page, which keeps its Archive untouched. */}
          <span className="ml-auto flex items-center gap-1 pl-2">
            {!embedded && (
              <Button
                variant="secondary"
                size="sm"
                disabled={busy}
                busy={busy}
                onClick={() => onArchive(asset)}
                aria-label={asset.status === "archived" ? "Restore asset" : "Archive asset"}
              >
                {asset.status === "archived" ? (
                  <ArchiveRestore className="h-3.5 w-3.5" />
                ) : (
                  <Archive className="h-3.5 w-3.5" />
                )}
                {asset.status === "archived" ? "Restore" : "Archive"}
              </Button>
            )}
            <Button
              variant="secondary"
              size="sm"
              disabled={busy}
              busy={busy}
              onClick={() => onDelete(asset)}
              aria-label="Delete asset"
            >
              <Trash2 className="h-3.5 w-3.5" /> Delete
            </Button>
          </span>
        </div>
      </div>
      {isAudio && asset.media_url && (
        <audio
          src={mediaUrl(asset.media_url)}
          controls
          preload="metadata"
          className="h-9 w-full"
          aria-label={`Preview ${asset.label || asset.name || "audio asset"}`}
        />
      )}
      {isRetired && (
        <p className="text-sm text-muted-foreground">
          Retired kind — it can no longer be attached to a project.
          Archive or delete it to clean up.
        </p>
      )}
      {attachable && asset.kind === "character_reference" && !usable && !attached && (
        <p className="text-sm text-muted-foreground">
          {asset.status !== "active"
            ? "Restore this asset before attaching it."
            : "Confirm rights before attaching this asset to a project."}
        </p>
      )}
    </div>
  );
}

/**
 * The standalone list, grouped by photo and by video, with a search.
 *
 * Kasra's grouping (ADR 0274): photos — presenter photos and images —
 * under one heading, video clips under another, so a founder hunting a
 * file finds it by what it is before they read a single name. Retired
 * audio rows, when any survive, get a group of their own rather than
 * being filed under a heading they do not match. A group with nothing
 * in it does not render.
 *
 * The filter is client-side over the loaded list — the endpoint has no
 * text query — and it crosses the groups: one search over everything,
 * not one per group. A query that matches nothing says so instead of
 * rendering an empty list.
 */
const ASSET_GROUPS = [
  { id: "photos", label: "Photos", icon: Images },
  { id: "videos", label: "Videos", icon: Film },
  { id: "audio", label: "Audio", icon: Music },
];

function assetGroupId(asset) {
  if (isVideoAsset(asset)) return "videos";
  if (isAudioAsset(asset)) return "audio";
  return "photos";
}

function AssetSearchList({ assets, query, onQueryChange, renderRow }) {
  // The kind filter (Dec 21 2026, Kasra's order): one kind at a
  // time — photos, videos, or audio — beside the search, in the
  // same pill face every filter bar wears (ADR 0161: a chosen
  // kind is an active filter and says so on its face). It stands
  // here, in the list's own control row, because the groups it
  // narrows are this list's; the embedded library never renders
  // this component, so the presenter section is untouched.
  const [kindFilter, setKindFilter] = useState("all");
  const q = query.trim().toLowerCase();
  const searched = q
    ? assets.filter((a) =>
        [a.label, a.name, a.kind, a.notes].some((v) =>
          String(v || "").toLowerCase().includes(q)
        )
      )
    : assets;
  const listed =
    kindFilter === "all"
      ? searched
      : searched.filter((a) => assetGroupId(a) === kindFilter);
  return (
    <div className="space-y-7">
      {(assets.length > 1 || q || kindFilter !== "all") && (
        // Layout reset: the search row starts at its area's
        // inset like everything else in the app; the field keeps
        // its own pill width, only its placement moves.
        <div className="flex flex-wrap items-center gap-2">
          <label className="sr-only" htmlFor="asset-search">Search assets</label>
          <input
            id="asset-search"
            type="search"
            value={query}
            onChange={(e) => onQueryChange(e.target.value)}
            placeholder="Search assets…"
            aria-label="Search assets by name or kind"
            data-testid="asset-search"
            data-active={query ? "true" : undefined}
            className={PILL_SELECT_CLASS}
          />
          <AppSelect
            options={[
              { value: "all", label: "All kinds" },
              { value: "photos", label: "Photos" },
              { value: "videos", label: "Videos" },
              { value: "audio", label: "Audio" },
            ]}
            value={kindFilter}
            onChange={setKindFilter}
            ariaLabel="Filter assets by kind"
            testId="asset-kind-filter"
            dataActive={kindFilter !== "all"}
            className={PILL_SELECT_CLASS}
          />
          {q && (
            <span className="text-sm text-muted-foreground" role="status">
              {listed.length} of {assets.length} match “{query.trim()}”
            </span>
          )}
        </div>
      )}
      {listed.length === 0 ? (
        <p className="text-base text-muted-foreground" role="status">
          {q
            ? `No assets match “${query.trim()}”. Clear the search to see everything.`
            : "Nothing of that kind here yet. Choose All kinds to see everything."}
        </p>
      ) : (
        ASSET_GROUPS.map((group) => {
          const rows = listed.filter((a) => assetGroupId(a) === group.id);
          if (!rows.length) return null;
          return (
            <div key={group.id} data-testid={`asset-group-${group.id}`} className="space-y-4">
              <GroupLabel icon={group.icon}>{group.label}</GroupLabel>
              {rows.map((a) => <div key={a.id}>{renderRow(a)}</div>)}
            </div>
          );
        })
      )}
    </div>
  );
}

/**
 * Where this asset is already in use, on one line.
 *
 * This listed one project per row with its own status badge, so a single use
 * wrapped to three lines and the project name out-shouted the asset it
 * described. The names still drive the delete warning (which reads `used_in`
 * directly), so nothing is lost by rendering them inline and truncating.
 *
 * In the presenter photo section (the embedded usage, HookSnap and Create
 * alike) the line keeps only the count (Kasra's order, Nov 30 2026): each
 * name is a project's whole hook line, so a photo used in dozens of
 * projects ran off the row and was cut mid-word. The count is the fact
 * that section needs; the names stand on the Assets page's rows, whose
 * list has the room, and in the delete warning everywhere.
 */
function UsageHistory({ uses, embedded = false }) {
  // No zero-state line: the absence of a "Used in" line already says unused.
  if (!uses.length) {
    return null;
  }
  const names = embedded ? [] : uses.map((u) => u.name).filter(Boolean);
  return (
    <p className="mt-0.5 truncate text-sm text-muted-foreground">
      Used in {uses.length} project{uses.length === 1 ? "" : "s"}
      {names.length > 0 ? ` · ${names.join(", ")}` : ""}
    </p>
  );
}

/**
 * The upload panel's shell. Standing, it is the library's own
 * SectionCard. Flat (the presenter sections, Kasra's order,
 * Nov 28 2026), the host section's card is the only box:
 * the panel adds no card of its own, just the body's spacing
 * rhythm, and the tour target testid stays on the wrapper so the
 * section is found exactly where it always was.
 */
function UploadPanelShell({ flat, embedded, children }) {
  if (flat) {
    return (
      <div className="space-y-5" data-testid="asset-upload-panel">
        {children}
      </div>
    );
  }
  return (
    <SectionCard
      className={embedded ? undefined : "page-content-enter"}
      title={embedded ? undefined : "Presenter photos"}
      icon={UserRound}
      description={embedded ? undefined : "Upload a clear, front-facing photo in good lighting. It becomes your video's presenter reference."}
      data-testid="asset-upload-panel"
    >
      {children}
    </SectionCard>
  );
}

export default function AssetLibrary({
  profileId,
  projectId,
  projectAssets,
  projectRevision,
  onProjectChanged,
  onChanged,
  /**
   * The attach/detach endpoints answer with the project's resulting
   * assets, and that answer is handed here as it lands: the host
   * adopts it into the project it holds, so the section shows the
   * action's result on the first click (see handleAttach). Optional —
   * a host that does not pass it keeps the follow-up read as its
   * only path, exactly as before.
   */
  onProjectAssetsChanged,
  /**
   * True when rendered inside the Create Video wizard, which already supplies
   * a step header ("Assets" + why assets matter) directly above. In that case
   * this component must not restate it: two headers saying the same thing is
   * the duplication you see stacked at the top of the step.
   */
  embedded = false,
  /**
   * The flat section (Kasra's order, Nov 28 2026): the host section's
   * own card is the only box — the upload panel adds no card of its
   * own and the photo stands as one clean row under a hairline,
   * never as an inset panel inside a card inside the card. Both
   * presenter sections pass it — HookSnap first, then Create at
   * Kasra's extension of the order the same day.
   */
  flat = false,
}) {
  const flatSection = flat && embedded;
  // Usable as a route (/app-profiles/:profileId/assets), embedded in the
  // wizard, which already knows which profile it is working on, or opened from
  // the sidebar at plain /assets — where nothing supplied a profile at all and
  // the page dead-ended. The standalone case resolves its own below.
  const params = useParams();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const [profiles, setProfiles] = useState([]);
  const [rememberedId, setRememberedId] = useState(() => readCurrentAppId());

  const activeProfileId = resolveActiveProfileId({
    propId: profileId,
    paramId: params.profileId,
    queryId: searchParams.get("profile") || "",
    rememberedId,
    profiles,
  });

  const selectableProfiles = useMemo(
    () => (profiles.length > 0 ? profiles : activeProfileId ? [{ id: activeProfileId }] : []),
    [profiles, activeProfileId]
  );

  // The active profile as a record, when it is one we know about. Embedded in
  // the studio the profile list is deliberately not fetched, so this is null
  // there and the approval state is left to the wizard, which already gates on
  // it and would not have let the step render.
  const activeProfile = useMemo(
    () => profiles.find((p) => p.id === activeProfileId) || null,
    [profiles, activeProfileId]
  );

  const [assets, setAssets] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);
  // The branded delete confirmation (ADR 0212): while deleting an asset
  // that projects still use waits on the founder's answer, this holds
  // what the dialog says — the use count and the project names — and
  // the ref holds the waiting click's resolver. Opening the dialog
  // deletes nothing; cancelling, closing or unmounting resolves the
  // wait as a refusal.
  const [deleteConfirm, setDeleteConfirm] = useState(null);
  const deleteConfirmResolveRef = useRef(null);
  const settleDeleteConfirm = (answer) => {
    const resolve = deleteConfirmResolveRef.current;
    deleteConfirmResolveRef.current = null;
    setDeleteConfirm(null);
    resolve?.(answer);
  };
  useEffect(() => () => {
    deleteConfirmResolveRef.current?.(false);
    deleteConfirmResolveRef.current = null;
  }, []);
  // Bulk delete (Kasra's order, Nov 30 2026): select mode exists only
  // on the standalone page. The grid stays clean until Select is
  // tapped; in the mode every tile carries a checkbox, and one Delete
  // selected removes the ticked items after one confirm that names
  // the count — the same promise-and-dialog pattern as single delete
  // above. Selection is page-local state: leaving the page drops it.
  const [selectMode, setSelectMode] = useState(false);
  const [selectedIds, setSelectedIds] = useState(() => new Set());
  const [bulkConfirm, setBulkConfirm] = useState(null);
  const bulkConfirmResolveRef = useRef(null);
  const settleBulkConfirm = (answer) => {
    const resolve = bulkConfirmResolveRef.current;
    bulkConfirmResolveRef.current = null;
    setBulkConfirm(null);
    resolve?.(answer);
  };
  useEffect(() => () => {
    bulkConfirmResolveRef.current?.(false);
    bulkConfirmResolveRef.current = null;
  }, []);
  // A reload can retire rows (an archive toggle, a profile switch), so
  // the selection keeps only ids the current list still holds.
  useEffect(() => {
    setSelectedIds((prev) => {
      if (!prev.size) return prev;
      const alive = new Set(assets.map((a) => a.id));
      const next = new Set([...prev].filter((id) => alive.has(id)));
      return next.size === prev.size ? prev : next;
    });
  }, [assets]);
  const exitSelectMode = useCallback(() => {
    setSelectMode(false);
    setSelectedIds(new Set());
  }, []);
  const toggleSelected = useCallback((asset) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(asset.id)) next.delete(asset.id);
      else next.add(asset.id);
      return next;
    });
  }, []);
  const [label, setLabel] = useState("");
  const [includeArchived, setIncludeArchived] = useState(false);
  // Standalone only: the library reads like History, so it searches like it.
  // Embedded in the wizard the section is one face plus a footnote, and a
  // search box there would be a second way to do what the count button does.
  const [assetQuery, setAssetQuery] = useState("");
  const [attachBusyId, setAttachBusyId] = useState("");
  const [showAllPhotos, setShowAllPhotos] = useState(false);
  // The upload just made, so its row can carry the server's face warning
  // inline instead of only in the notice line above the list.
  const [lastUploadedId, setLastUploadedId] = useState(null);
  const [uploadWarnings, setUploadWarnings] = useState({});
  const fileRef = useRef(null);
  const attachedIds = new Set(
    (projectAssets || []).map((a) => a?.asset_id).filter(Boolean)
  );
  // One project carries exactly one character reference: the server refuses a
  // render with two rather than guess which face is on camera. Offering a
  // second Attach button would only produce a 409 at the expensive moment, so
  // the control is disabled and says which photo already holds the slot.
  const attachedCharacterCount = (projectAssets || []).filter(
    (a) => a?.kind === "character_reference"
  ).length;
  const characterSlotTaken = attachedCharacterCount >= 1;

  // The one photograph this video renders from, and everything else.
  //
  // Embedded, the studio needs exactly one face, so the attached asset is the
  // subject of the section and the rest are a footnote. The founder's complaint
  // was that an upload appeared in one component and then "showed up" somewhere
  // else below it, so the photo and the control that manages it now sit in one
  // surface with the other assets behind a count. Standalone, the library is
  // genuinely a library of many assets, so nothing is collapsed there.
  const attachedAsset = embedded
    ? assets.find((a) => attachedIds.has(a.id) && a.kind === "character_reference") || null
    : null;
  const otherAssets = embedded
    ? assets.filter((a) => !(attachedIds.has(a.id) && a.kind === "character_reference"))
    : assets;
  // The attachment the draft itself reports. Preferred over anything derived
  // from the library list, which can be empty or lagging.
  const attachedReference =
    embedded && !attachedAsset
      ? (projectAssets || []).find((a) => a && a.kind === "character_reference") || null
      : null;

  // When the draft holds no photo at all, an unattached character photo in
  // the library is not a footnote — it is the presenter this section asks
  // for, and the founder may already have uploaded it (on the library page,
  // or for an earlier draft) without it ever being attached here.
  // Collapsing it behind the count left the section blank beside a number,
  // so those photos stand as rows until one is attached; only once a
  // presenter is in place do the rest return to the footnote below.
  const presenterCandidates =
    embedded && !attachedAsset && !attachedReference
      ? otherAssets.filter((a) => a.kind === "character_reference")
      : [];
  // Video assets never appear in the embedded picker at all (ADR 0274):
  // it is a photo picker, and a clip behind the "other photos" fold would
  // be a video hiding in a photo control.
  const collapsedAssets = (
    presenterCandidates.length
      ? otherAssets.filter((a) => a.kind !== "character_reference")
      : otherAssets
  ).filter((a) => !isVideoAsset(a));

  const scope = useMemo(() => ({ activeProfileId, projectId }), [activeProfileId, projectId]);
  const scopeRef = useRef(null);
  const inScope = useCallback(() => scopeRef.current === scope, [scope]);
  const currentLoad = useRef(null);
  useLayoutEffect(() => {
    scopeRef.current = scope;
    setAssets([]);
    setError(null);
    setNotice(null);
    setBusy(false);
    setAttachBusyId("");
    setLabel("");
    if (fileRef.current) fileRef.current.value = "";
    setLastUploadedId("");
    setUploadWarnings({});
    exitSelectMode();
    deleteConfirmResolveRef.current?.(false);
    deleteConfirmResolveRef.current = null;
    setDeleteConfirm(null);
    bulkConfirmResolveRef.current?.(false);
    bulkConfirmResolveRef.current = null;
    setBulkConfirm(null);
    return () => { scopeRef.current = null; };
  }, [scope, exitSelectMode]);

  // Only the newest list read may land. Switching apps starts a second read
  // while the first is still in the air, and whichever answer arrives last is
  // not the app the founder is looking at (ADR 0391).
  const loadSeq = useRef(0);
  const load = useCallback(async () => {
    if (!activeProfileId || !inScope()) return;
    const seq = (loadSeq.current += 1);
    setLoading(true);
    setError(null);
    try {
      const data = await api.getAssets(activeProfileId, {
        include_archived: includeArchived || undefined,
      });
      if (!inScope() || seq !== loadSeq.current) return;
      // ADR 0326: embedded, this list IS the presenter photo section,
      // and that section is for faces only — the uploads split by job.
      // Every upload is typed server-side by kind (ADR 0274) and only
      // the character reference is a presenter photo, so screenshots
      // and screen recordings never enter the section at all; they
      // live in the standalone library and the Demo + CTA area. The
      // standalone page keeps the full collection, unfiltered.
      const rows = data.assets || [];
      setAssets(
        embedded
          ? rows.filter((a) => a.kind === "character_reference")
          : rows
      );
    } catch (err) {
      if (!inScope() || seq !== loadSeq.current) return;
      // A profile that no longer exists, or belongs to someone else, arrives as
      // a 404 with a bare "App Profile not found". On the standalone page the
      // founder can fix that by picking another app, so say so instead of
      // leaving a dead end. Embedded in the studio there is nothing to pick, so
      // the raw error is the honest thing to show.
      if (!embedded && err?.response?.status === 404) {
        setAssets([]);
        setError(
          "That app is no longer available. Pick one of your apps below to see its assets."
        );
      } else {
        setError(getErrorMessage(err));
      }
    } finally {
      if (inScope() && seq === loadSeq.current) setLoading(false);
    }
  }, [activeProfileId, includeArchived, embedded, inScope]);
  useLayoutEffect(() => {
    loadSeq.current += 1;
    currentLoad.current = load;
  }, [load]);

  useEffect(() => {
    load();
  }, [load]);

  // The standalone page has to discover which apps exist, because the sidebar
  // link carries no profile. Only there: embedded in the studio the profile is
  // already known and this would be a wasted request on every step render.
  // An empty list here also means "you have no apps", so a failed fetch
  // must not collapse into the empty state: it names itself with a retry.
  const [profilesError, setProfilesError] = useState(null);
  // Whether the app list itself is still being discovered. The assets
  // `loading` flag cannot carry this state: with no app at all there is
  // no profile to load assets for, `load` returns early, and `loading`
  // would stand forever — the page sat on "Loading your apps" with the
  // "No app yet" setup state unreachable behind it. The no-profile
  // branch below keys its skeleton on this flag instead.
  const [profilesPending, setProfilesPending] = useState(!embedded);
  const loadProfiles = useCallback(() => {
    if (embedded) return;
    setProfilesError(null);
    setProfilesPending(true);
    api
      .getAppProfiles()
      .then((d) => {
        setProfiles(d.profiles || []);
      })
      .catch((err) => {
        setProfiles([]);
        setProfilesError(getErrorMessage(err));
      })
      .finally(() => {
        setProfilesPending(false);
      });
  }, [embedded]);
  useEffect(() => {
    loadProfiles();
  }, [loadProfiles]);

  // First-run help (ADR 0118): the tour may auto-open only once the library
  // has loaded cleanly and is still empty — a library with photos in it is
  // a workspace in use, not a first run.
  useTourEligibility("assets", !loading && !error && assets.length === 0);

  // Choosing an app here is the same choice the editor makes, so it is
  // remembered and becomes the default the next time /assets is opened with no
  // profile in the URL.
  const handleSwitchProfile = (nextId) => {
    setAssets([]);
    setError(null);
    setNotice(null);
    exitSelectMode();
    rememberCurrentAppId(nextId);
    setRememberedId(nextId);
    if (!embedded && params.profileId) {
      // On the per-app route the URL's id outranks the ?profile=
      // query (profileSelection), so remembering the pick alone
      // would leave the page — and every upload it makes — on the
      // URL's app while the picker shows the new one. Move the
      // route itself to the picked app.
      navigate(`/app-profiles/${nextId}/assets`);
      return;
    }
    setSearchParams(nextId ? { profile: nextId } : {}, { replace: true });
  };

  const handleUpload = async (event) => {
    const file = event.target.files?.[0];
    if (!file || !activeProfileId) return;
    if (file.size > ASSET_MAX_BYTES) {
      // Refused before any request: the library's ceiling, stated on the page.
      setError(`That file is larger than ${Math.floor(ASSET_MAX_BYTES / (1024 * 1024))} MB. Choose a shorter clip or a smaller image.`);
      setNotice(null);
      if (fileRef.current) fileRef.current.value = "";
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const form = new FormData();
      form.append("kind", uploadKindFor(file, embedded));
      form.append("file", file);
      form.append("label", label);
      // The operator asserts they have the right to use this asset.
      form.append("rights_confirmed", "true");
      const created = await api.uploadAsset(activeProfileId, form);
      if (!inScope()) return;
      setLabel("");
      if (fileRef.current) fileRef.current.value = "";
      // Embedded in the wizard with an open draft that has no face yet, the
      // upload IS the intent — link it at once instead of demanding a second
      // click on Attach. Scoped tightly: embedded only, face kind only, and
      // never a replacement (a draft that already has a face is untouched, as
      // is the standalone library page, which has no draft at all).
      let attachedNote = "";
      const draftHasFace = (projectAssets || []).some(
        (a) => a && a.kind === "character_reference"
      );
      if (embedded && projectId && created && created.kind === "character_reference" && !draftHasFace) {
        try {
          const attachResult = await api.attachAsset(projectId, { asset_id: created.id, expected_revision: projectRevision });
          if (!inScope()) return;
          attachedNote = " It is attached to this draft.";
          onProjectChanged?.();
          if (Array.isArray(attachResult?.assets)) {
            onProjectAssetsChanged?.(attachResult.assets, attachResult);
          }
        } catch (attachErr) {
          if (!inScope()) return;
          // The upload itself succeeded, so this is additive: the photo is
          // in the library and can still be attached by hand.
          setError(getErrorMessage(attachErr));
        }
      }
      setNotice(`Added "${created.label || created.name}".${attachedNote}`);
// The server counts faces on upload and warns when the photo will not work
// as a reference -- no face at all, or a group shot. That warning used to die
// in the response object: the row badges only appear after the list reloads,
// and nothing at the moment of upload said the photo was wrong. It rides on
// the notice rather than the error because the upload itself succeeded; the
// 0-face case is still the one to read carefully, since the provider is
// likely to refuse a render built on it and that refusal costs an attempt.
      if (created?.face_warning) {
        setNotice((current) => `${current || ""} ${created.face_warning}`.trim());
        setUploadWarnings((prev) => ({ ...prev, [created.id]: created.face_warning }));
      }
      if (created?.id) setLastUploadedId(created.id);
      currentLoad.current();
      onChanged?.();
    } catch (err) {
      if (inScope()) setError(getErrorMessage(err));
    } finally {
      if (inScope()) setBusy(false);
    }
  };

  // No options. The old builder forwarded start/end/audio_role/audio_gain from
  // the retired time-range controls; no caller set them and the server had
  // stopped reading them, so keeping the loop implied an attachment could carry
  // a trim or a mix that would be silently dropped.
  // The action's own answer is the section's truth (Kasra's live
  // report, Nov 28 2026): attach and detach respond with the
  // project's resulting assets, and those answers used to be
  // thrown away — the Attached state moved only when the host's
  // separate follow-up read of the whole project landed. On
  // HookSnap that read pays a model call for the craft report,
  // and the page swallows its failure in silence, so a slow or
  // failed read left the photo standing as Attached through
  // click after click, and Attach read the same stale way. Now
  // the answer is adopted on the click (onProjectAssetsChanged),
  // after the standing no-argument signal and before the
  // follow-up read, which stays as the backstop that reconciles
  // the rest of the project.
  const handleAttach = async (asset) => {
    if (!projectId) return;
    setAttachBusyId(asset.id);
    setError(null);
    setNotice(null);
    try {
      const result = await api.attachAsset(projectId, { asset_id: asset.id, expected_revision: projectRevision });
      if (!inScope()) return;
      // No announcement (ADR 0263): the row's own Attached state is
      // the confirmation, and it is already on screen — the old
      // "Now using ... for this video." notice repeated it inside
      // the Presenter Photo card.
      await currentLoad.current();
      if (!inScope()) return;
      onProjectChanged?.();
      if (Array.isArray(result?.assets)) {
        onProjectAssetsChanged?.(result.assets, result);
      }
      onChanged?.();
    } catch (err) {
      if (inScope()) setError(getErrorMessage(err));
    } finally {
      if (inScope()) setAttachBusyId("");
    }
  };

  const handleDetach = async (asset) => {
    if (!projectId) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const result = await api.detachAsset(projectId, asset.id, projectRevision);
      if (!inScope()) return;
      setNotice(`Removed "${asset.label || asset.name || asset.kind}" from this video.`);
      await currentLoad.current();
      if (!inScope()) return;
      onProjectChanged?.();
      if (Array.isArray(result?.assets)) {
        onProjectAssetsChanged?.(result.assets, result);
      }
      onChanged?.();
    } catch (err) {
      if (inScope()) setError(getErrorMessage(err));
    } finally {
      if (inScope()) setBusy(false);
    }
  };

  const handleDelete = async (asset) => {
    // Deleting the file does not rewrite the projects that referenced it, so
    // the founder is warned first — in the branded dialog (ADR 0212), not
    // the browser's confirm box: those projects lose their reference until
    // a new photograph is attached. The click waits on the promise the
    // dialog settles, so the ask itself deletes nothing. An asset used
    // nowhere asks nothing and deletes on the click.
    const uses = asset.used_in || [];
    if (uses.length) {
      const confirmed = await new Promise((resolve) => {
        deleteConfirmResolveRef.current = resolve;
        setDeleteConfirm({
          count: uses.length,
          names: uses.map((u) => u.name).join(", "),
        });
      });
      if (!confirmed || !inScope()) return;
    }
    setBusy(true);
    try {
      const result = await api.deleteAsset(asset.id);
      if (!inScope()) return;
      if (result?.note) setNotice(result.note);
      // Awaited, like the attach/detach reloads: the row's new
      // state stands when the click settles, not whenever the
      // list happens to land (Nov 28 2026 — the same first-click
      // rule as the rest of this section's actions).
      await currentLoad.current();
      if (!inScope()) return;
      onChanged?.();
    } catch (err) {
      if (inScope()) setError(getErrorMessage(err));
    } finally {
      if (inScope()) setBusy(false);
    }
  };

  const handleBulkDelete = async () => {
    const picked = assets.filter((a) => selectedIds.has(a.id));
    if (!picked.length) return;
    // The one confirm names the count, like the order settled: how
    // many items, that it cannot be undone, and — when some picked
    // items are in use — the consequence single delete's dialog
    // states for one. Cancelling deletes nothing.
    const usedCount = picked.filter((a) => (a.used_in || []).length > 0).length;
    const confirmed = await new Promise((resolve) => {
      bulkConfirmResolveRef.current = resolve;
      setBulkConfirm({ count: picked.length, usedCount });
    });
    if (!confirmed || !inScope()) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const result = await api.bulkDeleteAssets(picked.map((a) => a.id));
      if (!inScope()) return;
      const deletedIds = new Set(result?.deleted || []);
      const failed = result?.failed || [];
      // The answer is the truth, applied directly: deleted tiles
      // leave, failed ones stay, exactly as the endpoint reports.
      if (deletedIds.size) {
        setAssets((current) => current.filter((a) => !deletedIds.has(a.id)));
      }
      const referenced = (result?.results || [])
        .filter((r) => r.deleted && r.usage_count)
        .reduce((sum, r) => sum + r.usage_count, 0);
      if (referenced) {
        setNotice(`${referenced} project(s) still reference the deleted items.`);
      }
      if (failed.length) {
        const reasons = [...new Set(failed.map((f) => f.reason).filter(Boolean))];
        setError(
          `${failed.length} item${failed.length === 1 ? "" : "s"} could not be deleted` +
            (reasons.length ? `: ${reasons.join("; ")}` : ".")
        );
      }
      exitSelectMode();
      onChanged?.();
    } catch (err) {
      if (inScope()) setError(getErrorMessage(err));
    } finally {
      if (inScope()) setBusy(false);
    }
  };

  const handleArchive = async (asset) => {
    setBusy(true);
    try {
      await api.updateAsset(asset.id, {
        status: asset.status === "archived" ? "active" : "archived",
      });
      if (!inScope()) return;
      await currentLoad.current();
      if (!inScope()) return;
    } catch (err) {
      if (inScope()) setError(getErrorMessage(err));
    } finally {
      if (inScope()) setBusy(false);
    }
  };

  if (!activeProfileId) {
    // This used to be a dead end: EmptyState accepts an action, and none was
    // passed, so the sidebar's Asset Library told you to choose an app and
    // offered no way to choose one. Two different causes need two different
    // next steps, so they are told apart rather than merged into one message.
    const { approved, unapproved } = partitionProfiles(profiles);
    const waiting = unapproved.length > 0;
    return (
      <PageFrame className="space-y-7">
        {!embedded && (
          <PageHeader
            data-testid="asset-library-header"
            icon={Images}
            title="Assets"
          />
        )}
        {profilesPending ? (
          <Skeleton className="h-48 w-full rounded-2xl" aria-label="Loading your apps" />
        ) : profilesError ? (
          <EmptyState
            icon={Images}
            title="Could not load your apps"
            description={profilesError}
            action={
              <Button variant="secondary" onClick={loadProfiles} data-testid="profiles-retry">
                Try again
              </Button>
            }
          />
        ) : profiles.length === 0 ? (
          <EmptyState
            icon={Images}
            title="No app yet"
            description="Assets belong to one App Profile and are used only in that app's videos. Create an app profile first, then add a photo of the person you want on camera."
            action={
              <Button variant="accent" asChild>
                <Link to="/brand">Set up your app</Link>
              </Button>
            }
          />
        ) : (
          <EmptyState
            icon={Images}
            title="Choose an App Profile"
            description={
              waiting
                ? `Assets belong to one app. You have ${approved.length} approved and ${unapproved.length} still waiting for approval. Select an app below to manage its photos.`
                : "Choose an app below to manage the presenter photos used in its videos."
            }
            action={
              <div className="flex flex-col items-center gap-2">
                {selectableProfiles.length > 1 ? (
                  <AppPicker
                    profiles={selectableProfiles}
                    value=""
                    onChange={handleSwitchProfile}
                    placeholder="Choose an app..."
                    showStatus
                    ariaLabel="Choose which app these assets belong to"
                    testId="asset-profile-picker"
                  />
                ) : (
                  <Button variant="accent" asChild>
                    <Link to={`/app-profiles/${selectableProfiles[0].id}`}>
                      Open {profileLabel(selectableProfiles[0])}
                    </Link>
                  </Button>
                )}
                {waiting && (
                  <p className="text-sm text-muted-foreground">
                    Approval is needed before a video can be generated, not before
                    you can upload visuals.
                  </p>
                )}
              </div>
            }
          />
        )}
      </PageFrame>
    );
  }

  return (
    <PageFrame className="space-y-7">
      {/* Only the standalone route owns a title. Embedded, the wizard step
          header above already says this. */}
      {!embedded && (
        <PageHeader
          data-testid="asset-library-header"
          icon={Images}
          title="Assets"
          actions={
            <div className="flex flex-wrap items-center gap-2">
              {/* Shown whenever there is something to switch between. With a
                  single app it would be a one-option menu, which is noise. */}
              {profiles.length > 1 && (
                <AppPicker
                  profiles={profiles}
                  value={activeProfileId}
                  onChange={handleSwitchProfile}
                  placeholder="Choose an app..."
                  showStatus
                  ariaLabel="Choose which app these assets belong to"
                  testId="asset-profile-picker"
                  align="end"
                />
              )}
              {profilesError && (
                <span role="alert" className="flex items-center gap-1 text-sm text-destructive-text">
                  {profilesError}{" "}
                  <button type="button" className="underline" onClick={loadProfiles} data-testid="profiles-retry">
                    Try again
                  </button>
                </span>
              )}
              {/* The approval state is stated here unconditionally, not left to
                  the picker. With exactly one app there is no picker, so this
                  line is the only place it can appear — and "here but not
                  approved" is precisely what someone checking for a missing
                  app needs to be able to see. */}
              {activeProfile && (
                <span className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
                  {profiles.length === 1 && <span>Assets for {profileLabel(activeProfile)}</span>}
                  {activeProfile.status === "approved" ? (
                    <Badge variant="secondary" className="text-xs">Approved</Badge>
                  ) : (
                    <Badge variant="secondary" className="text-xs">Needs approval</Badge>
                  )}
                </span>
              )}
            </div>
          }
        />
      )}

      {error && (
        <Alert variant="destructive">
          <AlertTriangle className="h-4 w-4" />
          <AlertDescription className="flex flex-wrap items-center gap-2">
            <span>{error}</span>
            <Button variant="secondary" size="sm" onClick={load} data-testid="asset-retry">
              Try again
            </Button>
          </AlertDescription>
        </Alert>
      )}
      {notice && (
        <Alert variant="warning">
          <Info className="h-4 w-4 text-[color:var(--brand-indigo)]" />
          <AlertDescription>{notice}</AlertDescription>
        </Alert>
      )}

      {/* One surface: the upload control and the photograph it produces sit
          together, so an upload no longer appears to "turn up" in a separate
          component further down the step. Flat, that surface is the host
          section's own card and nothing inside it boxes again. */}
      <UploadPanelShell flat={flatSection} embedded={embedded}>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-[1fr_auto]">
          <Input
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            placeholder="Optional label — for example: Founder photo"
            aria-label="Optional photo label"
          />
          <Button variant="accent" onClick={() => fileRef.current?.click()} disabled={busy} busy={busy}>
            <Upload className="h-4 w-4" />
            {attachedAsset ? "Upload a different photo" : "Upload"}
          </Button>
        </div>
        {/* Rights sit with the upload action; enforcement stays visible on the rows. */}
        <p
          className="flex items-center gap-2 text-sm text-muted-foreground"
          data-testid="asset-rights-alert"
        >
          <ShieldCheck className="h-3.5 w-3.5 shrink-0 text-[color:var(--brand-indigo)]" />
          Upload only a file you have the right to use.
        </p>
        <p
          className="flex items-center gap-2 text-sm text-muted-foreground"
          data-testid="asset-size-alert"
        >
          <Film className="h-3.5 w-3.5 shrink-0 text-[color:var(--brand-indigo)]" />
          Photos, images and clips up to 200 MB.
        </p>
        <input
          ref={fileRef}
          type="file"
          className="hidden"
          accept={embedded ? IMAGE_UPLOAD_ACCEPT : `${IMAGE_UPLOAD_ACCEPT},${VIDEO_UPLOAD_ACCEPT}`}
          onChange={handleUpload}
          aria-label="Asset file"
        />

        {/* The photograph this video renders from, in the same surface as the
            control that put it there. */}
        {attachedReference && (
          <div className="divider-fade pt-4">
            <AttachedReference
              attachment={attachedReference}
              onDetach={handleDetach}
              busy={busy}
              flat={flatSection}
            />
          </div>
        )}
        {attachedAsset && (
          <div className="divider-fade pt-4">
            <AssetRow
              asset={attachedAsset}
              onDelete={handleDelete}
              onArchive={handleArchive}
              onAttach={handleAttach}
              onDetach={handleDetach}
              onRefresh={load}
              embedded
              flat={flatSection}
              projectId={projectId}
              attached
              attachDisabled={busy || characterSlotTaken}
              attachBusy={attachBusyId === attachedAsset.id}
              busy={busy}
            />
          </div>
        )}
        {presenterCandidates.length > 0 && (
          <div className="divider-fade pt-4">
            <div className="space-y-4">
              {presenterCandidates.map((a) => (
                <AssetRow
                  key={a.id}
                  asset={a}
                  onDelete={handleDelete}
                  onArchive={handleArchive}
                  onAttach={handleAttach}
                  onDetach={handleDetach}
                  onRefresh={load}
                  embedded
                  flat={flatSection}
                  projectId={projectId}
                  attached={false}
                  attachDisabled={busy || characterSlotTaken}
                  attachBusy={attachBusyId === a.id}
                  busy={busy}
                  highlight={a.id === lastUploadedId}
                  uploadWarning={uploadWarnings[a.id] || ""}
                />
              ))}
            </div>
          </div>
        )}

        {/* Everything else stays out of the way until it is asked for: the
            studio needs one face, and a wall of unused photographs read as
            more to do. */}
        {embedded && collapsedAssets.length > 0 && (
          <div className="divider-fade pt-4">
            {!showAllPhotos ? (
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setShowAllPhotos(true)}
              >
                {collapsedAssets.length} other photo{collapsedAssets.length === 1 ? "" : "s"}
              </Button>
            ) : (
              <div className="space-y-4">
                {collapsedAssets.map((a) => (
                  <AssetRow
                    key={a.id}
                    asset={a}
                    onDelete={handleDelete}
                    onArchive={handleArchive}
                    onAttach={handleAttach}
                    onDetach={handleDetach}
                    onRefresh={load}
                    embedded
                    flat={flatSection}
                    projectId={projectId}
                    attached={attachedIds.has(a.id)}
                    attachDisabled={busy || characterSlotTaken}
                    attachBusy={attachBusyId === a.id}
                    busy={busy}
                    highlight={a.id === lastUploadedId}
                    uploadWarning={uploadWarnings[a.id] || ""}
                  />
                ))}
              </div>
            )}
          </div>
        )}

      </UploadPanelShell>

      {/* The count heads the list it counts, not the upload card. */}
      {!embedded && !loading && !error && (
        <div className="flex flex-wrap items-center justify-between gap-2">
          {selectMode ? (
            <span className="text-sm text-muted-foreground" role="status" data-testid="asset-select-count">
              {selectedIds.size} of {assets.length} selected
            </span>
          ) : (
            <span className="text-sm text-muted-foreground" role="status">
              {assets.length} asset{assets.length === 1 ? "" : "s"}
            </span>
          )}
          <div className="flex flex-wrap items-center gap-2">
            {selectMode ? (
              <>
                <Button
                  variant="accent"
                  size="sm"
                  disabled={busy || selectedIds.size === 0}
                  busy={busy}
                  onClick={handleBulkDelete}
                  data-testid="asset-bulk-delete"
                >
                  <Trash2 className="h-3.5 w-3.5" /> Delete selected
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={exitSelectMode}
                  data-testid="asset-select-cancel"
                >
                  Cancel
                </Button>
              </>
            ) : (
              assets.length > 0 && (
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => setSelectMode(true)}
                  data-testid="asset-select-toggle"
                >
                  Select
                </Button>
              )
            )}
          <Button
            variant="secondary"
            size="sm"
            onClick={() => setIncludeArchived((v) => !v)}
            aria-pressed={includeArchived}
          >
            <Paperclip className="h-3.5 w-3.5" />
            {includeArchived ? "Hide archived" : "Show archived"}
          </Button>
          </div>
        </div>
      )}

      <div data-testid="asset-list" className={!embedded && !loading && assets.length > 0 ? "page-content-enter" : undefined}>
      {loading ? (
        <div className="space-y-4" aria-label="Loading assets">
          <Skeleton className="h-20 w-full rounded-xl" />
          <Skeleton className="h-20 w-full rounded-xl" />
        </div>
      ) : assets.length === 0 ? (
        // Nothing here. This was a line telling an embedded reader to press the
        // Upload button sitting directly above it, which is a pointer to a
        // control they can already see, next to an input they can already type
        // into. On the standalone route the equivalent line earns its place —
        // it says what the photo is for — so that branch stays.
        embedded ? null : (
          <p className="text-base text-muted-foreground">
            Nothing here yet. Upload a presenter photo above, or add clips and images in Demo + CTA — they are filed here too.
          </p>
        )
      ) : embedded ? (
        // Already rendered above, inside the upload surface, so it is not
        // repeated here. The empty case above is the only copy the section
        // shows when there is nothing attached yet.
        null
      ) : (
        <AssetSearchList
          assets={assets}
          query={assetQuery}
          onQueryChange={setAssetQuery}
          renderRow={(a) => (
            <AssetRow
              key={a.id}
              asset={a}
              onDelete={handleDelete}
              onArchive={handleArchive}
              onAttach={handleAttach}
              onDetach={handleDetach}
              onRefresh={load}
              projectId={projectId}
              attached={attachedIds.has(a.id)}
              attachDisabled={busy || (characterSlotTaken && a.kind === "character_reference")}
              attachBusy={attachBusyId === a.id}
              busy={busy}
              highlight={a.id === lastUploadedId}
              uploadWarning={uploadWarnings[a.id] || ""}
              selectable={selectMode}
              selected={selectedIds.has(a.id)}
              onToggleSelect={toggleSelected}
            />
          )}
        />
      )}
      </div>
      <DeleteAssetConfirmDialog
        confirm={deleteConfirm}
        onCancel={() => settleDeleteConfirm(false)}
        onConfirm={() => settleDeleteConfirm(true)}
      />
      <BulkDeleteConfirmDialog
        confirm={bulkConfirm}
        onCancel={() => settleBulkConfirm(false)}
        onConfirm={() => settleBulkConfirm(true)}
      />
    </PageFrame>
  );
}
