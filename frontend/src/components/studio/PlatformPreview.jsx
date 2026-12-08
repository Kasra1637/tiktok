/**
 * The platform phone-frame preview (ADR 0245): a CSS phone frame
 * holding a finished clip as the founder will post it.
 *
 * Dec 7 2026 (Kasra's order): the Instagram / TikTok toggle and
 * the safe-zone bands it switched are gone — the frame is the
 * plain video in its frame, the way HookSnap's finished preview
 * has stood since Nov 28 2026. Nothing else about the frame
 * changes: the same recovered 9:16 seat, the same controls
 * contract on the clip.
 *
 * A viewer, nothing more. Before a render exists the frame holds
 * the same honest placeholder the retired Stories preview used,
 * never a fake video. A clip the browser cannot play says so
 * inside the frame, in the panels' own words; the host panel owns
 * that state and any retry it offers.
 */
export default function PlatformPreview({
  videoUrl = "",
  posterUrl = "",
  videoBroken = false,
  onVideoError,
}) {
  return (
    <div className="mx-auto w-full max-w-[280px] space-y-3" data-testid="platform-preview">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm font-semibold">Preview</p>
      </div>

      <div className="relative aspect-[9/16] w-full overflow-hidden rounded-[1.6rem] border border-[color:var(--hairline-strong)] bg-neutral-900 shadow-lg">
        {videoBroken ? (
          <div className="absolute inset-0 flex items-center justify-center px-6">
            <p className="text-center text-sm text-muted-foreground">
              Preview unavailable — download it to view.
            </p>
          </div>
        ) : videoUrl ? (
          <video
            key={videoUrl}
            src={videoUrl}
            poster={posterUrl || undefined}
            controls
            playsInline
            controlsList="nodownload noremoteplayback"
            disablePictureInPicture
            preload="none"
            onError={() => onVideoError?.()}
            className="absolute inset-0 h-full w-full object-cover"
            data-testid="platform-preview-video"
          />
        ) : posterUrl ? (
          <img
            src={posterUrl}
            alt=""
            className="absolute inset-0 h-full w-full object-cover"
          />
        ) : (
          <div className="absolute inset-0 flex items-center justify-center px-6">
            <p className="text-center text-sm text-muted-foreground">
              The frame previews here once it renders.
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
