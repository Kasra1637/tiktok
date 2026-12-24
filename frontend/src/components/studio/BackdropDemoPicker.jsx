import { useCallback, useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { Check, Film, X } from "lucide-react";
import { Button } from "../ui/button";
import { Skeleton } from "../ui/skeleton";
import { api, getErrorMessage, mediaUrl } from "../../lib/api";

/**
 * The demo picker for Create's demo backdrop (Dec 2 2026, Kasra's
 * order): the founder picks WHICH of the app's screen recordings
 * plays behind the presenter, before the render — the demo has to
 * exist at render time for the persist step to composite it, which
 * is why this pick stands in the direction section and not after
 * the video lands.
 *
 * The shell follows the Demo + CTA library pop-up's pattern (the
 * pop-scrim portal, skeleton tiles while the library loads, an
 * error face with its retry), but the copy and the pick shape are
 * this seat's own: one video, from the profile's active screen
 * recordings only — a screenshot cannot play behind her, so stills
 * are not listed at all. Picking reports the asset and closes; the
 * page stores the pick on the project through its draft edit.
 */

// A tile's frame (Dec 4 2026, Kasra's live report): the tile stood
// as an empty dark rectangle with only its name showing — a
// metadata-only preload never paints the frame at time zero, and
// some clips never paint one in this seat at all, because the
// browser will not decode a frame from them here. A video asset
// therefore carries a server poster now, and the tile shows it as
// a plain image whenever one stands. For a clip with no poster
// yet, the seek below is the fallback face: once the metadata
// lands, the tile seeks a breath into the clip and holds that
// frame, paused; the offset clamps inside the clip, so a recording
// shorter than the offset lands near its own end instead of past
// it.
function paintTileFrame(video) {
  const duration = Number(video?.duration);
  if (!Number.isFinite(duration) || duration <= 0) return;
  try {
    video.currentTime = Math.min(0.5, Math.max(0, duration - 0.05));
  } catch {
    /* the tile is gone; its frame no longer matters */
  }
}
export function BackdropDemoPicker({ open, profileId, selectedAssetId = "", onPick, onClose }) {
  const [assets, setAssets] = useState([]);
  const [loadSettled, setLoadSettled] = useState(false);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    if (!profileId) {
      setAssets([]);
      setError(null);
      setLoadSettled(true);
      return;
    }
    setLoadSettled(false);
    setError(null);
    try {
      const data = await api.getAssets(profileId);
      setAssets(
        (data.assets || []).filter(
          (asset) => asset && asset.status === "active" && asset.kind === "screen_recording",
        ),
      );
    } catch (err) {
      setAssets([]);
      setError(getErrorMessage(err));
    } finally {
      setLoadSettled(true);
    }
  }, [profileId]);

  useEffect(() => {
    if (!open) return undefined;
    load();
    const onKey = (event) => {
      if (event.key === "Escape") onClose?.();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, load, onClose]);

  if (!open) return null;

  const showSkeleton = Boolean(profileId) && !loadSettled;

  return createPortal(
    <div className="fixed inset-0 z-[100] flex items-center justify-center p-4" data-testid="backdrop-demo-picker">
      <div aria-hidden="true" className="absolute inset-0 pop-scrim" onClick={() => onClose?.()} />
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Pick the demo behind the character"
        className="relative flex max-h-[85vh] w-full max-w-2xl flex-col overflow-hidden rounded-xl border border-[color:var(--hairline)] bg-card shadow-lg"
      >
        {showSkeleton ? (
          <div className="row-pad" data-testid="backdrop-demo-picker-loading" aria-hidden="true">
            <div className="grid grid-cols-3 gap-2 sm:grid-cols-4">
              {Array.from({ length: 8 }).map((_, index) => (
                <div key={index} className="overflow-hidden rounded-xl border border-[color:var(--hairline)]">
                  <Skeleton className="aspect-[3/4] w-full rounded-none border-0" />
                  {/* The real tile's one label line in its own
                      padded seat, at the label's line height
                      (skeleton alignment round, Dec 23 2026) —
                      the two short bars it replaces stood 10px
                      taller than the tile they mirrored. */}
                  <div className="px-2 py-1.5">
                    <Skeleton className="h-5 w-3/4 rounded-md border-0" />
                  </div>
                </div>
              ))}
            </div>
          </div>
        ) : (
          <>
            <div className="flex items-center justify-between gap-2 divider-fade-b row-pad">
              <span className="min-w-0 truncate text-sm font-semibold">Pick the demo behind the character</span>
              <button
                type="button"
                aria-label="Close demo picker"
                data-testid="backdrop-demo-picker-close"
                onClick={() => onClose?.()}
                className="shrink-0 text-muted-foreground"
              >
                <X aria-hidden="true" className="h-4 w-4" />
              </button>
            </div>
            <div className="min-h-0 flex-1 space-y-4 overflow-y-auto row-pad">
              <p className="text-sm text-muted-foreground">
                Pick the one screen recording that plays behind the character for the whole video.
              </p>
              {!profileId ? (
                <p className="text-base text-muted-foreground" role="status">
                  Your screen recordings live with their app, and no app is attached to this edit yet.
                </p>
              ) : error ? (
                <div className="space-y-2">
                  <p className="text-base text-destructive-text" role="alert">{error}</p>
                  <Button variant="secondary" size="sm" onClick={load} data-testid="backdrop-demo-picker-retry">
                    Try again
                  </Button>
                </div>
              ) : assets.length === 0 ? (
                <p className="text-base text-muted-foreground" role="status">
                  No demo clips in this app&rsquo;s library yet. Add a screen recording on the Assets page, then pick it here.
                </p>
              ) : (
                <div className="grid grid-cols-3 gap-2 sm:grid-cols-4">
                  {assets.map((asset) => {
                    const selected = asset.id === selectedAssetId;
                    const name = asset.label || asset.name || "Screen recording";
                    return (
                      <button
                        key={asset.id}
                        type="button"
                        aria-pressed={selected}
                        aria-label={`Play ${name} behind the character`}
                        title={name}
                        data-testid={`backdrop-demo-picker-asset-${asset.id}`}
                        data-selected={selected ? "true" : undefined}
                        onClick={() => {
                          onPick?.(asset);
                          onClose?.();
                        }}
                        className={`focus-ring group overflow-hidden rounded-xl border text-left transition ${
                          selected
                            ? "border-[color:var(--brand-indigo)] ring-2 ring-[color:var(--brand-indigo)]/40"
                            : "border-[color:var(--hairline)] hover:border-[color:var(--hairline-strong)]"
                        }`}
                      >
                        <div className="relative aspect-[3/4] w-full bg-secondary/20">
                          {asset.poster_url ? (
                            <img
                              src={mediaUrl(asset.poster_url)}
                              alt=""
                              className="h-full w-full object-cover"
                            />
                          ) : asset.media_url ? (
                            <video
                              src={mediaUrl(asset.media_url)}
                              className="h-full w-full object-cover"
                              muted
                              preload="metadata"
                              onLoadedMetadata={(event) => paintTileFrame(event.currentTarget)}
                            />
                          ) : (
                            <div className="flex h-full w-full items-center justify-center text-muted-foreground" aria-hidden="true">
                              <Film className="h-6 w-6" />
                            </div>
                          )}
                          {selected && (
                            <span className="absolute right-1.5 top-1.5 flex h-5 w-5 items-center justify-center rounded-full bg-card text-[color:var(--brand-indigo)] ring-1 ring-[color:var(--brand-indigo)]">
                              <Check className="h-3 w-3" aria-hidden="true" />
                            </span>
                          )}
                        </div>
                        <div className="px-2 py-1.5">
                          <span className="block truncate text-sm">{name}</span>
                        </div>
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          </>
        )}
      </div>
    </div>,
    document.body,
  );
}
