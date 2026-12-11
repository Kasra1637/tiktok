"""
Canvas and camera utilities for finished renders.

Every generated clip is vertical; these helpers fit one onto the 1080x1920
canvas and bake the hook-boundary camera move into the canonical file during
finalize, so the preview and the download carry it. Both are pure ffmpeg argv
plus soft-fail executors: a clip that cannot be resized or reframed is still a
watchable video, so losing either must never lose the generation.

Burned-in captions were removed from the Hook + Story path, and the
text/image/audio composition machinery went with them. Nothing here draws
anymore.
"""
import asyncio
import json
import logging
import math
import os
import select
import subprocess
import uuid
from pathlib import Path

logger = logging.getLogger(__name__)

# Portrait canvas. Every generated clip is vertical; the canvas fit is applied
# against this frame so geometry is predictable.
CANVAS_WIDTH = 1080
CANVAS_HEIGHT = 1920

# Processing owns exactly one centered zoom. The generated footage alone owns
# the orbit and actor gesture; there is no crop-based arc or face-following pan.
TRANSITION_MAGNIFICATION = 1.10  # Total, not an additive zoom percentage.
TRANSITION_RAMP_SECONDS = 0.6
TRANSITION_EDGE_MARGIN = 0.6
CAMERA_BEAT_FRACTION = 0.7


def camera_beat_seconds(hook_seconds, strategy: dict = None) -> float:
    """Zoom START time: 70% of hook_seconds, completing about 0.6s later.

    The unused strategy argument is accepted for legacy callers, but a saved
    camera_beat.at never overrides the ratio. The model is asked to orbit only
    'when the story begins', not at a timestamp or on a particular spoken word.
    """
    try:
        hook = float(hook_seconds or 0)
    except (TypeError, ValueError):
        return 0.0
    return round(CAMERA_BEAT_FRACTION * hook, 3) if math.isfinite(hook) and hook > 0 else 0.0


def canvas_fit_chain(source_label: str, out_label: str) -> list:
    """
    Filter fragments that fit a clip onto the 1080x1920 canvas, cropped to fill.

    Shared by the finalize rescale and the plain-download rescale so both
    produce the same frame size. The studio's cheaper providers render below
    this canvas (Grok at 720p), and a founder posting to TikTok wants the
    platform's own 1080x1920 rather than whatever the model emitted.

    The scale and crop MUST be chained through explicit labels. Chaining two
    filters off the same source label leaves the first one's output dangling
    and unconnected, so crop re-reads the raw input and everything downstream
    is silently orphaned — ffmpeg still exits 0 and writes a file.

    Lanczos, not bilinear. Most studio renders arrive BELOW this canvas (Grok
    at 720p, H3 Max and HeyGen at 768p) and are therefore scaled up, and
    bilinear is visibly mushier there. Lanczos resolves those edges materially
    better for a cost that is lost next to the x264 encode that follows, and it
    also cleans the down-scale direction when a 2K render is brought down to the
    canvas.

    It still adds no detail: it resamples, it does not super-resolve, and
    nothing here should be described to a founder as sharpening their video.
    """
    return [
        f"[{source_label}]scale={CANVAS_WIDTH}:{CANVAS_HEIGHT}:"
        f"force_original_aspect_ratio=increase:flags=lanczos[scaled_{out_label}]",
        f"[scaled_{out_label}]crop={CANVAS_WIDTH}:{CANVAS_HEIGHT}:(in_w-{CANVAS_WIDTH})/2:"
        f"(in_h-{CANVAS_HEIGHT})/2[{out_label}]",
    ]


def build_upscale_command(source: Path, output_path: Path) -> list:
    """
    ffmpeg argv that re-encodes one clip onto the canvas with no overlays.

    Used for the plain "Download MP4" path, which would otherwise hand the
    founder the provider's native size — 720p for Grok,
    which is below what the platform expects.

    Audio is copied when present and dropped when absent, because a render
    may arrive without an audio track (a silent render, or a past provider's
    clip in History). A graph referencing a stream that isn't there fails,
    so 0:a? is the only form that works for both.
    """
    graph = ";".join(canvas_fit_chain("0:v", "outv"))

    return [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        # Single-threaded for the same reason as trim_video_exact: this runs in
        # the web process on a 512MB host, and per-thread decode buffers are the
        # biggest thing ffmpeg allocates. A slower save beats an OOM restart.
        "-threads", "1",
        "-i", str(source),
        "-filter_complex", graph,
        "-map", "[outv]", "-map", "0:a?",
        # veryfast, not medium (ADR 0192): the scale resamples and adds
        # no detail (see canvas_fit_chain), so the slower preset's
        # extra analysis buys nothing a viewer can see on an upscale —
        # and it measured 39.7s against veryfast's 18.0s on the
        # reference 15s 480p clip. CRF is unchanged at 20, and the
        # trims already encode at veryfast for the same reason.
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p", "-c:a", "aac",
        # +faststart moves the moov atom to the front of the file. Without it
        # the index sits at the end, so a player must fetch the whole clip
        # before it can seek or report a duration — which is what made these
        # clips show 0:00 and refuse to scrub. It is a container-level move, not
        # a re-encode: no quality is touched and it costs a fraction of a second
        # on a file that was just re-encoded anyway.
        "-movflags", "+faststart",
        str(output_path),
    ]

def probe_duration(path: Path) -> float:
    """Duration in seconds via ffprobe, or 0.0 when unavailable."""
    try:
        proc = subprocess.run(
            [
                "ffprobe", "-v", "error", "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1", str(path),
            ],
            capture_output=True, text=True, timeout=30,
        )
        return round(float((proc.stdout or "0").strip()), 3)
    except Exception as e:
        logger.warning("ffprobe failed for %s: %s", path, e)
        return 0.0


def probe_video_dims(path: Path) -> tuple:
    """(width, height) of the first video stream, or (0, 0) when unavailable."""
    try:
        proc = subprocess.run(
            [
                "ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=width,height",
                "-of", "csv=p=0", str(path),
            ],
            capture_output=True, text=True, timeout=30,
        )
        parts = (proc.stdout or "").strip().split(",")
        return int(parts[0]), int(parts[1])
    except Exception as e:
        logger.warning("ffprobe dims failed for %s: %s", path, e)
        return 0, 0


def rescale_to_canvas_sync(video_path: Path, timeout: int = 600) -> tuple:
    """
    Re-encode one clip onto the 1080x1920 canvas in place.

    Returns (path_or_None, warnings). A failure is soft and always says so: the
    un-rescaled clip is still a watchable video, so losing the canvas resize
    must never lose the generation.

    Written to a sibling temp file and swapped, because ffmpeg cannot read and
    write the same path in one pass — the same reason replace_with_trimmed does
    it that way.
    """
    source = Path(video_path)
    if not source.is_file():
        return None, ["Source clip is missing; the canvas resize was skipped."]
    temp = source.with_name(f".{source.stem}_canvas_{uuid.uuid4().hex}{source.suffix}")
    try:
        argv = build_upscale_command(source, temp)
        try:
            proc = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return None, [f"Canvas resize timed out after {timeout}s."]
        except FileNotFoundError as e:
            return None, [f"ffmpeg is not available: {e}"]
        if proc.returncode != 0 or not temp.exists():
            detail = (proc.stderr or "").strip().splitlines()
            tail = detail[-1] if detail else "unknown error"
            logger.warning("Canvas resize failed: %s", tail)
            return None, [f"ffmpeg failed while resizing to the canvas: {tail[:200]}"]
        temp.replace(source)
        return source, []
    finally:
        temp.unlink(missing_ok=True)


async def rescale_to_canvas(video_path: Path, timeout: int = 600) -> tuple:
    """Async wrapper so the poll path can await this alongside its other work."""
    return await asyncio.to_thread(rescale_to_canvas_sync, video_path, timeout)


# ---------------------------------------------------------------------------
# The demo backdrop composite (Dec 2 2026, Kasra's order).
#
# A demo-backdrop render arrives as the presenter performing in front
# of a flat magenta screen (the prompt's magenta statement). The
# composite cuts her out of that clip with a real alpha matte
# (backend/matting.py, Robust Video Matting) and lays her over the
# founder's own demo clip, which was picked BEFORE the render — the
# demo does not exist at render time in the old flow, which is why
# this format needed its own persist path. The output is already the
# final 1080x1920 canvas: the caller's rescale and camera move do
# not run on it. Her audio carries; the demo's audio is dropped.
#
# Nothing here soft-fails into a delivery: any failure returns None
# and the persist step refuses the render outright — the uncut
# magenta clip is never delivered as a fallback.

# The presenter's on-canvas height per size pick, as a fraction of
# the canvas height. Full height right is not a size: the position
# itself sets the height to the whole canvas. Medium is the built-in
# default the composite forces (the server's BACKDROP_DEFAULT_SIZE),
# and its share is the 50% Kasra ordered on Dec 7 2026, superseding
# his Dec 6 2026 pick of 60%: at 60% her gestures crowded the frame
# and her shoulder rode its edge, and 50% keeps her hand movements,
# arm gestures, upper chest, arms and hands in the picture while
# the demo behind her gains room. A founder's own saved size pick
# in the backdrop adjust step is untouched.
PRESENTER_SIZE_HEIGHTS = {"small": 0.40, "medium": 0.50, "large": 0.72}
PRESENTER_POSITIONS = ("bottom_right", "bottom_left", "full_height_right")
PRESENTER_MARGIN = 28

# The character fit's inset (Dec 5 2026, Kasra's order): when the
# character herself reaches her frame's edge — the hair mass down
# its left side, a gesturing hand — the matte stands at full
# strength right up to that edge, and the old frame-led fit pasted
# the frame flush onto the seat, so the seat's straight edge
# sliced her there, floating over the demo. The composite now
# measures HER extent over the take and, when she would land on
# the seat's left or top edge, shrinks the layer just enough that
# her extent stands this far inside the seat instead. When she
# already stands clear, the placement is exactly what it was.
CHARACTER_FIT_INSET = 14

# The phone-frame fit's geometry: the demo stands inside a phone
# outline centred on the canvas, over its own blurred, darkened
# fill (the Demo + CTA editor's ground treatment, at persist scale).
PHONE_OUTER_WIDTH = 700
PHONE_OUTER_HEIGHT = 1452
PHONE_SCREEN_WIDTH = 664
PHONE_SCREEN_HEIGHT = 1416


def presenter_box(size: str, position: str, src_w: int, src_h: int) -> tuple:
    """(box_w, box_h, x, y) of the presenter on the canvas.

    Pure geometry, so the picks can be pinned without a render: the
    box keeps the presenter clip's own aspect; bottom positions
    anchor to the canvas's bottom edge with a side margin; full
    height right spans the canvas height, flush to the right edge.
    An unknown size or position heals to the standing defaults
    (medium, bottom right) rather than failing a finished render.
    """
    if position not in PRESENTER_POSITIONS:
        position = "bottom_right"
    if position == "full_height_right":
        box_h = CANVAS_HEIGHT
    else:
        fraction = PRESENTER_SIZE_HEIGHTS.get(size, PRESENTER_SIZE_HEIGHTS["medium"])
        box_h = int(round(CANVAS_HEIGHT * fraction))
    box_w = int(round(box_h * (src_w / float(src_h)))) if src_h else box_h
    box_w = max(2, min(box_w, CANVAS_WIDTH))
    if position == "bottom_left":
        x = PRESENTER_MARGIN
    elif position == "full_height_right":
        x = CANVAS_WIDTH - box_w
    else:
        x = CANVAS_WIDTH - box_w - PRESENTER_MARGIN
    y = CANVAS_HEIGHT - box_h
    return box_w, box_h, x, y


def _presenter_layer(box: tuple, position: str, src_w: int, src_h: int,
                     extent: "tuple | None") -> tuple:
    """(layer_w, layer_h, x, y) the presenter layer is pasted at.

    The seat (`box`, from presenter_box) never moves: this fits
    the presenter's frame INSIDE it by the character's own extent.
    The layer anchors to the seat's bottom and to its position
    side exactly as the frame-led fit did, at the frame's own
    scale — unless her extent would land on the seat's far edge
    (the left for a right seat, the top for every seat), in which
    case the layer shrinks by the smallest amount that leaves her
    extent CHARACTER_FIT_INSET inside that edge. A character who
    already stands clear of those edges composites exactly where
    she always did, at exactly her standing size.

    The width measure (Dec 7 2026, Kasra's order): the seat
    checks above are height-led and never held her extent
    against the FRAME — her near edge landed on the seat's near
    edge with no inset of its own, so on a flush seat her
    shoulder stood on the canvas's edge itself, sliced there,
    while every protection stood green. Her extent's own width
    now bounds the scale too (the whole width must fit the
    frame's inset span, and when her width needs the smaller
    size the width leads), and the placed layer shifts by the
    smallest amount that leaves her whole extent
    CHARACTER_FIT_INSET inside the frame's left and right edges.
    Her bottom stays anchored — the bottom is her ground, not
    an edge she can be sliced on.

    The layer keeps the source's own aspect throughout (Bundle
    E, audit finding 10): every scale above only ever shrinks
    the one fit scale, and the clamps below can no longer pull
    the layer's width and height apart — the seat is a ceiling
    the layer fits inside, never a mould it is resized into.
    """
    box_w, box_h, box_x, box_y = box
    if not src_w or not src_h:
        return box_w, box_h, box_x, box_y
    # One scale for both axes (Bundle E, audit finding 10): the
    # fit starts at the SMALLER of the seat's height-led and
    # width-led scales, so the layer always keeps the source's
    # own aspect and the seat is a ceiling, not a mould. The
    # seat's width follows the source's aspect only until the
    # canvas's width caps it, so for a wide source the height-led
    # scale alone overflowed the seat and the layer was clamped
    # into the seat's shape — a 1920x1080 return resized into
    # 1080x960, squashed. For a vertical source the cap never
    # binds and the two scales agree, so the fit is the seat
    # itself, exactly as it has always been.
    fit_scale = min(box_h / float(src_h), box_w / float(src_w))
    if not extent:
        # The frame-led fit, in the seat's own pixel arithmetic:
        # height-led exactly as presenter_box resolved it, and
        # only when that width overflows the seat — the wide
        # source whose seat the canvas's width capped — the
        # width leads instead and the height follows the source's
        # aspect. A source whose seat never hit the cap gets the
        # seat itself back, byte for byte.
        layer_h = box_h
        layer_w = int(round(box_h * src_w / float(src_h)))
        if layer_w > box_w:
            layer_w = box_w
            layer_h = int(round(box_w * src_h / float(src_w)))
        layer_w = max(2, layer_w)
        layer_h = max(2, layer_h)
        if position == "bottom_left":
            x = box_x
        else:
            x = box_x + box_w - layer_w
        y = box_y + box_h - layer_h
        x = max(0, min(x, CANVAS_WIDTH - layer_w))
        y = max(0, min(y, CANVAS_HEIGHT - layer_h))
        return layer_w, layer_h, x, y
    ex0, ey0, ex1, ey1 = extent
    ex0 = max(0, min(int(ex0), src_w - 1))
    ey0 = max(0, min(int(ey0), src_h - 1))
    ex1 = max(ex0 + 1, min(int(ex1), src_w))
    ey1 = max(ey0 + 1, min(int(ey1), src_h))
    scale = fit_scale
    if position == "bottom_left":
        reach_w = float(ex1)
    else:
        reach_w = float(src_w - ex0)
    reach_h = float(src_h - ey0)
    if reach_w > 0:
        scale = min(scale, (box_w - CHARACTER_FIT_INSET) / reach_w)
    if reach_h > 0:
        scale = min(scale, (box_h - CHARACTER_FIT_INSET) / reach_h)
    # Her width as its own measure: the whole extent, side to
    # side, must fit the frame's inset span — when her width
    # needs the smaller size, the width leads the scale.
    extent_w = float(ex1 - ex0)
    if extent_w > 0:
        scale = min(
            scale, (CANVAS_WIDTH - 2 * CHARACTER_FIT_INSET) / extent_w)
    if scale <= 0:
        return box_w, box_h, box_x, box_y
    layer_w = max(2, int(round(src_w * scale)))
    layer_h = max(2, int(round(src_h * scale)))
    if position == "bottom_left":
        x = box_x
    else:
        x = box_x + box_w - layer_w
    y = box_y + box_h - layer_h
    layer_w = min(layer_w, box_w)
    layer_h = min(layer_h, box_h)
    x = max(0, min(x, CANVAS_WIDTH - layer_w))
    y = max(0, min(y, CANVAS_HEIGHT - layer_h))
    # The frame's own edges: the seat checks never held her near
    # edge, so the placed layer shifts by the smallest amount
    # that leaves her whole extent inset from the frame's left
    # and right. The width bound above leaves room for both
    # insets at once; if a rounding ever leaves room for only
    # one, the near edge — the shoulder side — keeps its inset.
    sx = layer_w / float(src_w)
    lo = CHARACTER_FIT_INSET - ex0 * sx
    hi = CANVAS_WIDTH - CHARACTER_FIT_INSET - ex1 * sx
    if lo <= hi:
        x = int(round(max(lo, min(x, hi))))
    elif position == "bottom_left":
        x = int(round(lo))
    else:
        x = int(round(hi))
    x = max(0, min(x, CANVAS_WIDTH - layer_w))
    return layer_w, layer_h, x, y


def _walk_to_soft_edge(start: int, step: int, soft, bar: float) -> int:
    """Walk an extent edge outward through the soft mass.

    From the mass box's edge (an exclusive index in the walk
    direction), the edge advances one row or column at a time
    while the next line still carries at least `bar` of soft
    (alpha-weighted) mass, and stops at the first quiet line —
    so the box grows through her hair's faint continuation but
    never leaps a gap to a detached speck.
    """
    edge = start
    nxt = start + step
    while 0 <= nxt < len(soft) and soft[nxt] >= bar:
        edge = nxt
        nxt += step
    return edge


def _character_extent_from_mass(col_mass, row_mass,
                                col_soft=None, row_soft=None) -> "tuple | None":
    """The character's bounding box from accumulated matte mass.

    A column or row joins the extent only when it holds a real
    share of the take's person mass, so a lone speck in one sampled
    frame cannot stretch the box; the box is then padded a little,
    because the measure samples the take rather than reading every
    frame and a gesture's extreme can fall between samples.

    The mass box alone reads her top low (Dec 6 2026, Kasra's
    order): the narrow top of the hair mass and the fine strands
    above it never accumulate the mass the floor demands, so the
    fit's headroom protection stood down and her hair landed
    flush on the seat's top edge. When the caller passes the
    soft (alpha-weighted) mass, each edge of the mass box walks
    outward through it — a line joins the walk while it carries
    a hundredth of the axis's peak soft mass — which is how far
    her hair visibly reaches, strands included. The walk stops
    at the first quiet line, so the anti-speck property stands.
    """
    import numpy as np

    total = float(col_mass.sum())
    if total <= 0:
        return None
    floor = max(2.0, total * 0.0005)
    cols = np.where(col_mass >= floor)[0]
    rows = np.where(row_mass >= floor)[0]
    if not len(cols) or not len(rows):
        return None
    height = int(row_mass.shape[0])
    width = int(col_mass.shape[0])
    x0, x1 = int(cols.min()), int(cols.max()) + 1
    y0, y1 = int(rows.min()), int(rows.max()) + 1
    if col_soft is not None and row_soft is not None:
        bar_x = max(1.0, 0.01 * float(col_soft.max()))
        bar_y = max(1.0, 0.01 * float(row_soft.max()))
        x0 = _walk_to_soft_edge(x0, -1, col_soft, bar_x) if x0 > 0 else 0
        x1 = _walk_to_soft_edge(x1 - 1, 1, col_soft, bar_x) + 1
        y0 = _walk_to_soft_edge(y0, -1, row_soft, bar_y) if y0 > 0 else 0
        y1 = _walk_to_soft_edge(y1 - 1, 1, row_soft, bar_y) + 1
    pad_x = max(2, int(round(width * 0.015)))
    pad_y = max(2, int(round(height * 0.015)))
    return (
        max(0, x0 - pad_x),
        max(0, y0 - pad_y),
        min(width, x1 + pad_x),
        min(height, y1 + pad_y),
    )


def _measure_character_extent(source: Path, sample_every: int = 6,
                              start_frame: int = 0) -> "tuple | None":
    """The character's extent over the take, or None when it
    cannot be measured — the caller then keeps the frame-led fit,
    exactly as before this measure existed. A sampled pre-pass
    with its own matter: the extent is a bounding box, so reading
    every sixth frame (and padding the box, above) covers a
    gesture's extremes without a second full matting pass. Any
    failure reads as None for the same reason: measuring must
    never break a composite that would otherwise run — the main
    pass's own matte still decides the delivery.

    `start_frame` opens the measure part-way in: the composite's
    presenter window (its head cut) means the first frames are
    never composited, so they are not measured either — the extent
    describes the take that is actually delivered.
    """
    try:
        import cv2
        import numpy as np

        import matting
    except ImportError:
        return None
    cap = cv2.VideoCapture(str(source))
    if not cap.isOpened():
        return None
    try:
        try:
            matter = matting.FrameMatter()
        except Exception:
            return None
        col_mass = None
        row_mass = None
        col_soft = None
        row_soft = None
        idx = 0
        while True:
            ok, frame = cap.read()
            if not ok or frame is None:
                break
            if idx < start_frame:
                idx += 1
                continue
            if (idx - start_frame) % sample_every == 0:
                try:
                    alpha = matter.matte(frame)
                except matting.MattingError:
                    return None
                alpha = _damp_screen_fringe(alpha, frame)
                person = alpha >= 0.5
                cols = person.sum(axis=0).astype(np.float64)
                rows = person.sum(axis=1).astype(np.float64)
                # The soft (alpha-weighted) mass rides along: the
                # extent's edges walk outward through it to where
                # her hair visibly ends, which the hard mass alone
                # reads low (see _character_extent_from_mass).
                soft_cols = alpha.sum(axis=0).astype(np.float64)
                soft_rows = alpha.sum(axis=1).astype(np.float64)
                if col_mass is None:
                    col_mass, row_mass = cols, rows
                    col_soft, row_soft = soft_cols, soft_rows
                else:
                    col_mass += cols
                    row_mass += rows
                    col_soft += soft_cols
                    row_soft += soft_rows
            idx += 1
        if col_mass is None or row_mass is None:
            return None
        return _character_extent_from_mass(
            col_mass, row_mass, col_soft, row_soft)
    except Exception:
        return None
    finally:
        cap.release()


def _magenta_strength(frame_bgr) -> "object":
    """Per-pixel magenta strength in [0, 1] for one BGR frame.

    The chroma pre-mask: pixels that ARE the backdrop (hue near
    magenta's 300 degrees, strongly saturated and lit) approach 1;
    skin, hair and clothing stay near 0. The composite damps the
    matte by this — it cleans the screen's fringe out of the alpha
    — but it never stands as the cutout on its own: the matte
    decides, this only tidies its edge.
    """
    import cv2
    import numpy as np

    hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV).astype(np.float32)
    hue, sat, val = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    hue_dist = np.abs(hue - 150.0)
    hue_dist = np.minimum(hue_dist, 180.0 - hue_dist)
    hue_factor = np.clip(1.0 - hue_dist / 25.0, 0.0, 1.0)
    sat_factor = np.clip((sat - 90.0) / 165.0, 0.0, 1.0)
    val_factor = np.clip((val - 60.0) / 195.0, 0.0, 1.0)
    return hue_factor * sat_factor * val_factor


# The matte tidy reserves its cut for pixels that read as the
# screen itself (Dec 7 2026, the second hunt): the shipped form
# scaled the cut linearly with the magenta strength, so a pixel
# whose colour is half her hair and half the screen lost a
# quarter to a third of its matte, and her fine hair — strands
# that are blends by nature — was tidied away before the
# picture was built and before the fit measured it. A blend is
# not the screen: the cut now feathers in only over the
# strength's top half, so a strand up to 60% screen keeps all
# of its matte, heavier blends keep most of theirs, and the
# pure screen (strength 1.0) is cut by the full 0.75 exactly
# as before.
_FRINGE_STRENGTH_FLOOR = 0.5


def _damp_screen_fringe(alpha, frame_bgr) -> "object":
    """The matte with the screen's fringe tidied out of it.

    One definition for both seats that tidy the matte — the
    composite loop and the character extent measure — so the
    fit keeps measuring the same matte the picture is built
    from, as it always has. The matte alone decides the
    cutout; this only cleans the fringe where the matte leaks
    onto pixels that ARE the screen (see
    _FRINGE_STRENGTH_FLOOR above).
    """
    import numpy as np

    strength = _magenta_strength(frame_bgr)
    fringe = np.clip(
        (strength - _FRINGE_STRENGTH_FLOOR) / (1.0 - _FRINGE_STRENGTH_FLOOR),
        0.0, 1.0)
    return np.clip(alpha * (1.0 - 0.75 * fringe), 0.0, 1.0)


def _magenta_chroma_strength(frame_bgr) -> "object":
    """Per-pixel magenta chroma strength in [0, 1]: the hue and
    saturation factors of _magenta_strength WITHOUT its brightness
    factor.

    The despill's own read of the screen's colour (Dec 6 2026,
    Kasra's order). _magenta_strength rewards brightness because
    it hunts the lit screen itself; a pixel of HER hair blended
    with the screen is dark, so its brightness factor collapses
    and the gated strength reads ~0.1 on a rim pixel carrying a
    heavy cast — the despill then pulled only a third of the cast
    off exactly the dark blends that ring her head, and the rest
    printed as the reddish fringe. Hue and saturation carry the
    screen's signature at any brightness; skin and hair, far from
    the screen's hue, still read near 0.

    Saturation SCALES the read but never vetoes it (Dec 7 2026,
    the second hunt): the shipped factor read exactly 0 below
    sat 90, so a blend washed pale by the take's own compression
    — hue still on the screen's, magenta excess still real —
    was disqualified by its paleness alone and kept its whole
    cast. The factor now stands on a floor: hue is the guard
    (skin and hair sit 40+ hue units away and still read
    exactly 0), saturation only weighs how much of the pull a
    saturated pixel earns over a pale one.
    """
    import cv2
    import numpy as np

    hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV).astype(np.float32)
    hue, sat = hsv[:, :, 0], hsv[:, :, 1]
    hue_dist = np.abs(hue - 150.0)
    hue_dist = np.minimum(hue_dist, 180.0 - hue_dist)
    hue_factor = np.clip(1.0 - hue_dist / 25.0, 0.0, 1.0)
    sat_factor = 0.45 + 0.55 * np.clip((sat - 90.0) / 165.0, 0.0, 1.0)
    return hue_factor * sat_factor


def _despill_foreground(frame_bgr, alpha) -> "object":
    """The presenter frame with the screen's colour cast removed
    from her edge pixels.

    A rendered edge pixel is her colour already blended with the
    screen's magenta, and damping the matte alone never touches
    that blend — laid over the demo at partial alpha it reads as
    the reddish fringe Kasra's first backdrop render showed. The
    cast is the magenta excess (red and blue standing together
    above green); this pulls it wherever the pixel prints. The
    pull scales with the pixel's own magenta CHROMA strength
    (see _magenta_chroma_strength), so it reaches the cast on
    dark edge pixels too, while skin and hair — far from the
    screen's hue — are untouched.

    The band covers the near-solid matte too (Dec 7 2026, the
    second hunt): the shipped band faded to exactly 0 at
    alpha 0.98, on the ground that pixels the matte holds
    solidly hers keep their exact colour. But the matte's alpha
    and the frame's colour are different signals — a fine-hair
    clump over the screen reads near-solid in the matte while
    its RGB is still a hair/screen blend, and that family kept
    its WHOLE cast (measured: excess 81 at alpha 0.99, removed
    0). A pixel that truly is hers carries no magenta excess
    and no chroma strength, so the pull still leaves it exact;
    the band now only excludes pixels that do not print at all.
    """
    import numpy as np

    strength = _magenta_chroma_strength(frame_bgr)
    fg = frame_bgr.astype(np.float32)
    blue = fg[:, :, 0]
    green = fg[:, :, 1]
    red = fg[:, :, 2]
    excess = np.clip(np.minimum(red, blue) - green, 0.0, None)
    band = (alpha > 0.02).astype(np.float32)
    pull = excess * np.clip(3.0 * strength, 0.0, 1.0) * band
    fg[:, :, 0] = blue - pull
    fg[:, :, 2] = red - pull
    return np.clip(fg, 0.0, 255.0).astype(np.uint8)


def _resize_layer(frame_bgr, alpha, layer_w: int, layer_h: int) -> tuple:
    """The presenter layer at its seat size: (frame, alpha).

    The resize is PREMULTIPLIED (Dec 6 2026, Kasra's order): the
    colour is weighted by the matte before scaling and divided
    back after, with colour and alpha sharing one filter. The
    separate resize it replaces averaged the raw frame — whose
    empty half is pure screen colour the despill never touches
    (its band is shut where the matte is empty) — into her edge
    colours, re-mixing the screen's cast into the rim after the
    despill had cleaned it: the second half of the fringe. A
    pixel the matte leaves empty now contributes no colour at
    any scale, exactly as it contributes no coverage.
    """
    import cv2
    import numpy as np

    src_h, src_w = alpha.shape
    interp = (cv2.INTER_AREA if layer_h <= src_h and layer_w <= src_w
              else cv2.INTER_LINEAR)
    a = alpha.astype(np.float32)
    premult = frame_bgr.astype(np.float32) * a[:, :, None]
    pm_small = cv2.resize(premult, (layer_w, layer_h), interpolation=interp)
    a_small = cv2.resize(a, (layer_w, layer_h), interpolation=interp)
    colour = np.zeros_like(pm_small)
    np.divide(pm_small, a_small[:, :, None], out=colour,
              where=a_small[:, :, None] > 1e-3)
    return np.clip(colour, 0.0, 255.0).astype(np.uint8), a_small


def normalize_backdrop_layout(value) -> "dict | None":
    """The stored demo layout as {scale, x, y} fractions, or None.

    None is the built-in default — the demo fills the whole canvas,
    exactly as it has since the composite shipped — and anything
    unreadable, out of range, or indistinguishable from that default
    reads as None too, so an untouched generation's canvas command
    stays byte-identical to today's. `scale` is the demo window's
    width as a fraction of the canvas width (its height follows the
    canvas's own shape); `x`/`y` place the window across the free
    space (0 = the near edge, 1 = the far edge). The offered range
    is scale 0.3–1.0; stored values clamp into it.
    """
    if value is None:
        return None
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (TypeError, ValueError):
            return None
    if not isinstance(value, dict):
        return None
    try:
        scale = float(value.get("scale"))
        x = float(value.get("x"))
        y = float(value.get("y"))
    except (TypeError, ValueError):
        return None
    if not all(math.isfinite(v) for v in (scale, x, y)):
        return None
    scale = min(1.0, max(0.3, scale))
    x = min(1.0, max(0.0, x))
    y = min(1.0, max(0.0, y))
    if scale >= 0.999 and x <= 0.001 and y <= 0.001:
        return None
    return {"scale": scale, "x": x, "y": y}


def backdrop_layout_rect(layout: dict) -> tuple:
    """A normalized layout as canvas pixels: (x, y, w, h), all even
    (the composite encodes yuv420p, whose planes halve the frame)."""
    w = int(round(CANVAS_WIDTH * layout["scale"]))
    h = int(round(CANVAS_HEIGHT * layout["scale"]))
    w -= w % 2
    h -= h % 2
    x = int(round(layout["x"] * (CANVAS_WIDTH - w)))
    y = int(round(layout["y"] * (CANVAS_HEIGHT - h)))
    x -= x % 2
    y -= y % 2
    return x, y, w, h


def _demo_canvas_command(demo: Path, output_path: Path, fit: str,
                         duration: float, fps: float,
                         layout: "dict | None" = None) -> list:
    """ffmpeg argv rendering the picked demo onto the canvas alone.

    "fill" runs the shared canvas fit chain — the demo fills the
    whole frame. "phone" stands the demo inside a phone outline
    centred on the canvas over its own blurred, darkened fill. A
    `layout` (the after-render adjust's placed demo window) stands
    the demo inside its rect over that same blurred, darkened fill;
    with no layout the argv is exactly what it was before the
    adjust existed. The clip loops to the presenter's length and
    is re-timed to her frame rate so the composite loop reads the
    two in lockstep. No audio track is written: the composite maps
    the presenter's audio, and the demo's is dropped by design.
    """
    fps_text = f"{fps:.3f}"
    if layout is not None and fit != "phone":
        rect_x, rect_y, rect_w, rect_h = backdrop_layout_rect(layout)
        graph = ";".join([
            f"[0:v]fps={fps_text},split=2[din_bg][din_scr]",
            f"[din_bg]scale={CANVAS_WIDTH}:{CANVAS_HEIGHT}:"
            "force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop={CANVAS_WIDTH}:{CANVAS_HEIGHT},gblur=sigma=42,"
            "eq=brightness=-0.12:saturation=0.85[bg]",
            f"[din_scr]scale={rect_w}:{rect_h}:"
            "force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop={rect_w}:{rect_h}[scr]",
            f"[bg][scr]overlay={rect_x}:{rect_y}[outv]",
        ])
    elif fit == "phone":
        graph = ";".join([
            f"[0:v]fps={fps_text},split=2[din_bg][din_scr]",
            f"[din_bg]scale={CANVAS_WIDTH}:{CANVAS_HEIGHT}:"
            "force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop={CANVAS_WIDTH}:{CANVAS_HEIGHT},gblur=sigma=42,"
            "eq=brightness=-0.12:saturation=0.85[bg]",
            f"[bg]drawbox=x={(CANVAS_WIDTH - PHONE_OUTER_WIDTH) // 2}:"
            f"y={(CANVAS_HEIGHT - PHONE_OUTER_HEIGHT) // 2}:"
            f"w={PHONE_OUTER_WIDTH}:h={PHONE_OUTER_HEIGHT}:color=black@1:t=fill[ph]",
            f"[din_scr]scale={PHONE_SCREEN_WIDTH}:{PHONE_SCREEN_HEIGHT}:"
            "force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop={PHONE_SCREEN_WIDTH}:{PHONE_SCREEN_HEIGHT}[scr]",
            "[ph][scr]overlay=(W-w)/2:(H-h)/2[outv]",
        ])
    else:
        graph = ";".join(
            [f"[0:v]fps={fps_text}[din]"] + canvas_fit_chain("din", "outv")
        )
    return [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-threads", "1",
        "-stream_loop", "-1", "-i", str(demo),
        "-filter_complex", graph,
        "-map", "[outv]", "-an",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
        "-pix_fmt", "yuv420p",
        "-t", f"{max(0.1, duration):.3f}",
        str(output_path),
    ]


def _demo_canvas_pipe_command(demo: Path, fit: str, duration: float,
                              fps: float,
                              layout: "dict | None" = None) -> list:
    """ffmpeg argv streaming the demo canvas as raw frames on stdout.

    The composite's frame loop is the canvas's only consumer, and it
    used to be fed by a whole intermediate encode: _demo_canvas_command
    wrote the canvas to a file at CRF 18 and the loop decoded it back,
    frame by frame, only to re-encode every frame into the composite.
    This streams the SAME graph (taken from _demo_canvas_command
    itself, so the two can never drift) as raw bgr24 — the format the
    loop already works in — and the intermediate encode and decode
    both disappear. The demo's pixels reach the composite without the
    intermediate's lossy generation; everything downstream of the
    graph is untouched.
    """
    probe = _demo_canvas_command(
        demo, Path("canvas.mp4"), fit, duration, fps, layout=layout)
    graph = probe[probe.index("-filter_complex") + 1]
    return [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-threads", "1",
        "-stream_loop", "-1", "-i", str(demo),
        "-filter_complex", graph,
        "-map", "[outv]", "-an",
        "-c:v", "rawvideo", "-pix_fmt", "bgr24",
        "-t", f"{max(0.1, duration):.3f}",
        "-f", "rawvideo", "-",
    ]


# The cutout delivery gate's bounds (the blur gate's pattern, ADR
# 0347): a composite whose matte never separated the presenter from
# her backdrop is not a finished video, and delivering it would hand
# the founder a magenta clip wearing the demo's name. Coverage is
# the matte's own measure — the fraction of the presenter frame the
# matte calls person, averaged over the take; the frame's TOP
# corners are pure backdrop in every framing this app renders (her
# body legitimately fills the bottom corners — measured on the
# proof render, whose bottom corners are the presenter herself), so
# their matte must rest low: an inverted or unseparated matte
# claims them wholesale. The bounds are wide — a real presenter in
# a 9:16 frame stands well inside them — and exist to catch the
# catastrophic failures (no separation at all, the whole frame
# claimed, the matte inverted), not to grade edges; edge quality
# is the proof's and the founder's eye.
CUTOUT_MIN_COVERAGE = 0.04
CUTOUT_MAX_COVERAGE = 0.93
CUTOUT_MAX_TOP_CORNER_ALPHA = 0.25
CUTOUT_MAX_BAD_FRAME_FRACTION = 0.10

_CUTOUT_GATE_ERROR = (
    "The presenter cutout did not come out clean, so this render was "
    "not delivered as a finished video. Generate again — the version "
    "with the backdrop still on it was not saved."
)


CUTOUT_GATE_ERROR = _CUTOUT_GATE_ERROR

# The magenta-render probe's bound: a raw demo-backdrop render's
# frames are mostly the screen itself, so their mean magenta
# strength stands far above anything a finished composite (a real
# demo behind her) or an ordinary render produces.
MAGENTA_RENDER_MIN_STRENGTH = 0.30


def looks_like_magenta_backdrop(path: Path) -> bool:
    """Whether a clip still reads as a raw magenta-backdrop render.

    The persist step's idempotency guard for marked rows: trims and
    the composite run only on a fresh download, so a persist that
    died after the download but before the composite would leave
    the raw magenta file standing as the local copy, and a re-run
    would deliver it untouched — the one outcome this format must
    never produce. Sampling the file's frames for the screen's own
    colour tells the re-run the truth: still magenta means the
    composite never landed, and the row is processed as fresh. A
    file that cannot be read reads as magenta — the composite path
    is the safe direction for a marked row, never the delivery of
    an unread file.
    """
    try:
        import cv2
    except ImportError:
        return True
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        return True
    strengths = []
    try:
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        picks = (
            {int(total * f) for f in (0.1, 0.3, 0.5, 0.7, 0.9)}
            if total > 0 else {0}
        )
        idx = 0
        while len(strengths) < 5:
            ok, frame = cap.read()
            if not ok or frame is None:
                break
            if idx in picks:
                strengths.append(float(_magenta_strength(frame).mean()))
            idx += 1
    finally:
        cap.release()
    if not strengths:
        return True
    return (sum(strengths) / len(strengths)) > MAGENTA_RENDER_MIN_STRENGTH


def cutout_gate_verdict(stats: dict) -> "str | None":
    """The plain refusal for a failed cutout, or None when it stands.

    `stats` is composite_over_demo_sync's own measure of the matte
    it actually used — the gate judges the delivered frames, never
    a promise about them.
    """
    stats = stats or {}
    frames = int(stats.get("frames") or 0)
    if frames <= 0:
        return _CUTOUT_GATE_ERROR
    coverage = float(stats.get("coverage_mean") or 0.0)
    if not (CUTOUT_MIN_COVERAGE <= coverage <= CUTOUT_MAX_COVERAGE):
        return _CUTOUT_GATE_ERROR
    if float(stats.get("bad_frame_fraction") or 0.0) > CUTOUT_MAX_BAD_FRAME_FRACTION:
        return _CUTOUT_GATE_ERROR
    if float(stats.get("top_corner_mean") or 0.0) > CUTOUT_MAX_TOP_CORNER_ALPHA:
        return _CUTOUT_GATE_ERROR
    return None


def _rotated_demo_command(demo: Path, output_path: Path,
                          offset: float) -> list:
    """ffmpeg argv for the rotated demo source: the demo cut at
    `offset`, its tail first and its head after, so a player that
    starts at 0 and loops shows demo time (offset + t) mod duration
    at canvas time t. One pass, video only — the canvas command
    drops the demo's audio by design either way."""
    return [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-threads", "1",
        "-i", str(demo),
        "-filter_complex",
        (f"[0:v]trim=start={offset:.3f},setpts=PTS-STARTPTS[tail];"
         f"[0:v]trim=end={offset:.3f},setpts=PTS-STARTPTS[head];"
         "[tail][head]concat=n=2:v=1:a=0[outv]"),
        "-map", "[outv]", "-an",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
        "-pix_fmt", "yuv420p",
        str(output_path),
    ]


def _build_rotated_demo(demo: Path, offset: float,
                        target: Path) -> "Path | None":
    """Build the rotated demo source beside the composite's work.

    Soft by construction: a failed rotation returns None and the
    caller falls back to the demo from its start rather than
    losing the composite over a preview adjustment.
    """
    try:
        proc = subprocess.run(
            _rotated_demo_command(demo, target, offset),
            capture_output=True, text=True, timeout=600)
    except (subprocess.TimeoutExpired, FileNotFoundError) as e:
        logger.warning("Demo rotation did not run: %s", e)
        return None
    if proc.returncode != 0 or not target.is_file():
        detail = (proc.stderr or "").strip().splitlines()
        tail = detail[-1] if detail else "unknown error"
        logger.warning("Demo rotation failed: %s", tail)
        return None
    return target


def effective_demo_end(offset_seconds, end_seconds, demo_duration):
    """The end that stands for a demo window, or None.

    The one normalization every seat that reads an Ends at uses
    (Dec 7 2026): an end carries something only when it lands
    inside the demo, past the window's start. Unset, zero, at or
    past the demo's own length (the whole remaining demo is the
    window — the behaviour from before the end existed), or not
    past the start (itself taken modulo the demo, the way the
    offset is read) all read as no end. With no known demo
    length only the start comparison can be made. Mirrors the
    offset's discipline: normalized into the demo, never refused.
    """
    if end_seconds is None:
        return None
    end = float(end_seconds)
    if end <= 0:
        return None
    duration = float(demo_duration or 0.0)
    offset = float(offset_seconds or 0.0)
    if duration > 0:
        end = min(end, duration)
        if end >= duration - 0.05:
            return None
        start = offset % duration
    else:
        start = offset
    if end <= start + 0.05:
        return None
    return end


def _demo_segment_command(demo: Path, output_path: Path,
                          start: float, end: float) -> list:
    """ffmpeg argv for the demo segment source: exactly the
    [start, end) stretch, cut once, so a player that starts at 0
    and loops shows the window looping inside itself. One pass,
    video only — the canvas command drops the demo's audio by
    design either way."""
    return [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-threads", "1",
        "-i", str(demo),
        "-filter_complex",
        (f"[0:v]trim=start={start:.3f}:end={end:.3f},"
         "setpts=PTS-STARTPTS[outv]"),
        "-map", "[outv]", "-an",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
        "-pix_fmt", "yuv420p",
        str(output_path),
    ]


def _build_demo_segment(demo: Path, start: float, end: float,
                        target: Path) -> "Path | None":
    """Build the demo segment source beside the composite's work.

    Soft by construction, like the rotation beside it: a failed
    cut returns None and the caller falls back to the rotated or
    plain demo rather than losing the composite over an adjust.
    """
    try:
        proc = subprocess.run(
            _demo_segment_command(demo, target, start, end),
            capture_output=True, text=True, timeout=600)
    except (subprocess.TimeoutExpired, FileNotFoundError) as e:
        logger.warning("Demo segment did not run: %s", e)
        return None
    if proc.returncode != 0 or not target.is_file():
        detail = (proc.stderr or "").strip().splitlines()
        tail = detail[-1] if detail else "unknown error"
        logger.warning("Demo segment failed: %s", tail)
        return None
    return target


class _CanvasStalled(Exception):
    """The streamed demo canvas went silent mid-composite — the
    streamed form of the canvas build's timeout."""


def composite_over_demo_sync(
    presenter_path: Path,
    demo_path: Path,
    size: str = "medium",
    position: str = "bottom_right",
    fit: str = "fill",
    timeout: int = 1800,
    demo_offset_seconds: float = 0.0,
    demo_layout: "dict | None" = None,
    presenter_start_seconds: float = 0.0,
    presenter_limit_seconds: float = 0.0,
    demo_end_seconds: float = 0.0,
) -> tuple:
    """
    Composite the presenter over the picked demo, in place.

    The presenter is seated by her own measured extent, not by
    her frame (Dec 5 2026, Kasra's order): the frame-led fit
    sliced her wherever she reached her frame's edge — the hair
    down its left side, a gesturing hand — and left the screen's
    cast in her edge colours as a fringe. The fit and the despill
    live in _presenter_layer and _despill_foreground; the seat
    itself (presenter_box) is unchanged, and a character who
    already stands clear of the seat's edges composites exactly
    where she always did.

    The presenter window (`presenter_start_seconds` /
    `presenter_limit_seconds`) is the model's head cut and the
    row's length trim, taken by the composite itself: the persist
    path used to run both as whole encodes and hand this function
    the trimmed file, and the composite then re-encoded every
    frame a third time. The window discards the head frames as
    they are read (frame-exact, no seek), seeks the audio input
    by the same offset, and bounds the output at the limit — the
    delivered take is the trimmed take, arrived at in one encode
    instead of three. Both default to 0, which is no window: the
    call then behaves exactly as it did before the window existed.
    A window that would leave nothing is ignored rather than
    refused — the head cut's own soft failure, carried over.

    Returns (path_or_None, warnings, stats). Unlike the canvas
    resize beside it, a failure here is NOT soft: the caller refuses
    the delivery, because the only fallback would be the uncut
    magenta clip. `stats` carries the matte measures the cutout
    gate judges (frames, coverage_mean, bad_frame_fraction,
    top_corner_mean), taken from the alpha actually composited.

    Written to a sibling temp file and swapped, like the rescale:
    ffmpeg cannot read and write the same path in one pass.
    """
    source = Path(presenter_path)
    demo = Path(demo_path)
    if not source.is_file():
        return None, ["The rendered clip is missing; the demo composite was not run."], {}
    if not demo.is_file():
        return None, ["The picked demo clip is missing; the demo composite was not run."], {}
    try:
        import cv2
        import numpy as np
    except ImportError as e:
        return None, [f"OpenCV is not available for the demo composite: {e}"], {}
    try:
        import matting
    except ImportError as e:
        return None, [f"The matting module is not available: {e}"], {}

    src_w, src_h = probe_video_dims(source)
    if not src_w or not src_h:
        return None, ["The rendered clip's size could not be read; the demo composite was not run."], {}
    duration = probe_duration(source)
    if duration <= 0:
        return None, ["The rendered clip's length could not be read; the demo composite was not run."], {}

    # The presenter window (see the docstring): from here on,
    # `duration` is the DELIVERED take's length — the raw length less
    # the head cut, bounded by the length trim — and the demo canvas
    # and the output both size themselves to it. A window that would
    # leave less than half a second is dropped whole: the head cut's
    # soft failure, so a short render still delivers as rendered.
    win_start = max(0.0, float(presenter_start_seconds or 0.0))
    win_limit = max(0.0, float(presenter_limit_seconds or 0.0))
    if win_start > 0 and duration - win_start < 0.5:
        win_start = 0.0
    duration = duration - win_start
    if win_limit > 0:
        duration = min(duration, win_limit)

    box_w, box_h, box_x, box_y = presenter_box(size, position, src_w, src_h)
    temp = source.with_name(f".{source.stem}_demo_{uuid.uuid4().hex}{source.suffix}")
    canvas_proc = None
    rotated = None
    segment = None
    stats = {"frames": 0, "coverage_mean": 0.0, "bad_frame_fraction": 0.0, "top_corner_mean": 0.0}
    try:
        presenter_cap = cv2.VideoCapture(str(source))
        if not presenter_cap.isOpened():
            return None, ["The rendered clip could not be opened; the demo composite was not run."], stats
        fps = float(presenter_cap.get(cv2.CAP_PROP_FPS) or 0.0)
        if not (1.0 <= fps <= 120.0):
            fps = 30.0
        # The window's head as a frame count: the loop below reads
        # and drops this many presenter frames before the first
        # composited one — decode-and-discard, so the cut lands on
        # the exact frame the old trim encode cut on, and the
        # matter's recurrent state starts on the delivered take just
        # as it did when the trimmed file was handed over.
        start_frame = int(round(win_start * fps)) if win_start > 0 else 0

        # The after-render adjust (Dec 5 2026): an offset rotates
        # the demo source first — one extra pass building the demo
        # starting at the offset and wrapping to its own start — so
        # the canvas command below, which always starts its input
        # at 0 and loops it, shows demo time (offset + t) mod the
        # demo's length. Offset 0 builds nothing and feeds the
        # canvas the demo itself, byte-identical to before.
        #
        # The Ends at (Dec 7 2026) extends the same window: when
        # an end stands inside the demo, the canvas source is the
        # [start, end) segment itself, so the canvas's own loop
        # loops inside the window. An end that carries nothing
        # (effective_demo_end reads None) leaves the rotation path
        # exactly as it was; a failed segment build falls back to
        # it the same soft way the rotation's own failure does.
        canvas_demo = demo
        demo_duration = 0.0
        if (demo_offset_seconds and float(demo_offset_seconds) > 0) or (
                demo_end_seconds and float(demo_end_seconds) > 0):
            demo_duration = probe_duration(demo)
        end_value = None
        if demo_duration > 0:
            end_value = effective_demo_end(
                float(demo_offset_seconds or 0.0),
                float(demo_end_seconds) if demo_end_seconds else None,
                demo_duration)
        start_offset = 0.0
        if demo_duration > 0 and demo_offset_seconds \
                and float(demo_offset_seconds) > 0:
            start_offset = float(demo_offset_seconds) % demo_duration
        if end_value is not None:
            segment = source.with_name(
                f".{source.stem}_demoseg_{uuid.uuid4().hex}.mp4")
            if _build_demo_segment(
                    demo, start_offset, end_value, segment) is not None:
                canvas_demo = segment
            else:
                segment = None
        if canvas_demo is demo and 0.05 <= start_offset \
                <= demo_duration - 0.05:
            rotated = source.with_name(
                f".{source.stem}_demorot_{uuid.uuid4().hex}.mp4")
            if _build_rotated_demo(demo, start_offset, rotated) is not None:
                canvas_demo = rotated
            else:
                rotated = None

        # The demo canvas streams in as raw frames (see
        # _demo_canvas_pipe_command): no intermediate file, no
        # intermediate encode. The reader assembles one frame per
        # call from the pipe; a canvas that ends early or goes
        # silent is the preparation failure the file build's
        # return-code check used to catch, surfaced at the read
        # that finds it instead of before the loop.
        try:
            canvas_proc = subprocess.Popen(
                _demo_canvas_pipe_command(
                    canvas_demo, fit, duration, fps, layout=demo_layout),
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            )
        except FileNotFoundError as e:
            return None, [f"ffmpeg is not available: {e}"], stats
        canvas_fd = canvas_proc.stdout.fileno()
        frame_bytes = CANVAS_WIDTH * CANVAS_HEIGHT * 3
        canvas_buffer = bytearray()

        def read_canvas_frame():
            """One canvas frame as an array, or None when the stream
            has ended. Raises _CanvasStalled when the canvas goes
            silent — the streamed form of the build's timeout."""
            while len(canvas_buffer) < frame_bytes:
                ready, _, _ = select.select([canvas_fd], [], [], 120)
                if not ready:
                    raise _CanvasStalled()
                chunk = os.read(canvas_fd, frame_bytes - len(canvas_buffer))
                if not chunk:
                    return None
                canvas_buffer.extend(chunk)
            frame = np.frombuffer(
                bytes(canvas_buffer[:frame_bytes]), dtype=np.uint8
            ).reshape(CANVAS_HEIGHT, CANVAS_WIDTH, 3).copy()
            del canvas_buffer[:frame_bytes]
            return frame

        # The character fit (Dec 5 2026, Kasra's order): measure
        # where SHE stands in her frame over the take, so the layer
        # below can be fitted by her extent rather than by her
        # frame — the frame-led fit sliced her wherever she reached
        # her frame's edge. An unmeasurable extent keeps the
        # frame-led placement, exactly as before.
        extent = _measure_character_extent(source, start_frame=start_frame)
        layer_w, layer_h, layer_x, layer_y = _presenter_layer(
            (box_w, box_h, box_x, box_y), position, src_w, src_h, extent)

        # The encode settings are build_upscale_command's own: the
        # composite IS this render's final encode. With a window, the
        # audio input seeks by the head cut so voice and picture start
        # on the same moment the old trimmed file started on; without
        # one the argv is byte-identical to before the window existed.
        audio_in = (
            ["-ss", f"{win_start:.3f}", "-i", str(source)]
            if win_start > 0 else ["-i", str(source)]
        )
        encode = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-threads", "1",
            "-f", "rawvideo", "-pix_fmt", "bgr24",
            "-s", f"{CANVAS_WIDTH}x{CANVAS_HEIGHT}", "-r", f"{fps:.3f}",
            "-i", "-",
            *audio_in,
            "-map", "0:v", "-map", "1:a?",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-pix_fmt", "yuv420p", "-c:a", "aac",
            "-movflags", "+faststart",
            "-t", f"{duration:.3f}",
            str(temp),
        ]
        writer = subprocess.Popen(
            encode, stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
        try:
            matter = matting.FrameMatter()
        except matting.MattingError as e:
            writer.kill()
            return None, [f"The presenter cutout could not start: {e}"], stats

        frames = 0
        coverage_sum = 0.0
        corner_sum = 0.0
        bad_frames = 0
        corner_h = max(1, src_h // 12)
        corner_w = max(1, src_w // 12)
        skipped = 0
        last_demo_frame = None
        expected_frames = int(round(duration * fps))
        try:
            while True:
                ok_p, pframe = presenter_cap.read()
                if not ok_p or pframe is None:
                    break
                if skipped < start_frame:
                    # The window's head: read and dropped, never
                    # matted or composited (see start_frame above).
                    skipped += 1
                    continue
                if frames >= expected_frames:
                    # The window's length is spent: the take the old
                    # flow handed over ENDED here, so the loop stops
                    # instead of writing past the encode's own bound.
                    break
                try:
                    fresh_demo = read_canvas_frame()
                except _CanvasStalled:
                    writer.kill()
                    return None, ["Preparing the demo backdrop timed out."], stats
                if fresh_demo is None:
                    # The canvas is built to the delivered take's
                    # length; an end inside the last second is the
                    # frame-count rounding the file build absorbed
                    # by looping its canvas, so the last canvas frame
                    # stands in for the tail. An earlier end is a
                    # failed canvas — the streamed form of the file
                    # build's non-zero return — and refuses.
                    if (last_demo_frame is None
                            or frames < expected_frames - int(fps)):
                        writer.kill()
                        return None, [
                            "ffmpeg failed while preparing the demo "
                            "backdrop: the demo canvas ended early"
                        ], stats
                    dframe = last_demo_frame.copy()
                else:
                    dframe = fresh_demo
                    last_demo_frame = fresh_demo.copy()
                try:
                    alpha = matter.matte(pframe)
                except matting.MattingError as e:
                    writer.kill()
                    return None, [f"The presenter cutout failed: {e}"], stats
                # The chroma pre-mask tidies the screen's fringe out
                # of the matte; the matte alone decides the cutout.
                alpha = _damp_screen_fringe(alpha, pframe)

                coverage = float((alpha >= 0.5).mean())
                corners = float(np.concatenate([
                    alpha[:corner_h, :corner_w].ravel(),
                    alpha[:corner_h, -corner_w:].ravel(),
                ]).mean())
                frames += 1
                coverage_sum += coverage
                corner_sum += corners
                if coverage < 0.02 or coverage > 0.97:
                    bad_frames += 1

                # The despill takes the screen's cast out of her
                # edge colours themselves — damping the matte
                # alone left it in the foreground, where it fringed
                # over the demo — the layer resize is premultiplied
                # so the screen's colour cannot average back into
                # her edge at the scaling, and the layer is fitted
                # by her measured extent, so the seat's edge never
                # slices her where she reaches her frame's edge.
                pres_frame = _despill_foreground(pframe, alpha)
                pres_small, alpha_small = _resize_layer(
                    pres_frame, alpha, layer_w, layer_h)
                region = dframe[layer_y:layer_y + layer_h,
                                layer_x:layer_x + layer_w]
                a3 = alpha_small[:, :, None]
                blended = (
                    pres_small.astype(np.float32) * a3
                    + region.astype(np.float32) * (1.0 - a3)
                )
                dframe[layer_y:layer_y + layer_h,
                       layer_x:layer_x + layer_w] = blended.astype(np.uint8)
                writer.stdin.write(dframe.tobytes())
        finally:
            presenter_cap.release()
            if canvas_proc is not None:
                try:
                    canvas_proc.stdout.close()
                except Exception:
                    pass
                if canvas_proc.poll() is None:
                    canvas_proc.terminate()
                    try:
                        canvas_proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        canvas_proc.kill()
        stats = {
            "frames": frames,
            "coverage_mean": (coverage_sum / frames) if frames else 0.0,
            "bad_frame_fraction": (bad_frames / frames) if frames else 0.0,
            "top_corner_mean": (corner_sum / frames) if frames else 0.0,
        }
        try:
            writer.stdin.close()
        except (BrokenPipeError, OSError):
            pass
        try:
            writer.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            writer.kill()
            return None, [f"The demo composite timed out after {timeout}s."], stats
        if writer.returncode != 0 or not temp.exists():
            tail = ""
            try:
                tail = (writer.stderr.read() or b"").decode("utf-8", "replace").strip().splitlines()
                tail = tail[-1] if tail else ""
            except Exception:
                tail = ""
            logger.warning("Demo composite encode failed: %s", tail)
            return None, [f"ffmpeg failed while compositing the demo backdrop: {tail[:200]}"], stats
        temp.replace(source)
        return source, [], stats
    finally:
        temp.unlink(missing_ok=True)
        if rotated is not None:
            rotated.unlink(missing_ok=True)
        if segment is not None:
            segment.unlink(missing_ok=True)


async def composite_over_demo(
    presenter_path: Path,
    demo_path: Path,
    size: str = "medium",
    position: str = "bottom_right",
    fit: str = "fill",
    timeout: int = 1800,
    demo_offset_seconds: float = 0.0,
    demo_layout: "dict | None" = None,
    presenter_start_seconds: float = 0.0,
    presenter_limit_seconds: float = 0.0,
    demo_end_seconds: float = 0.0,
) -> tuple:
    """Async wrapper so the persist path can await this alongside its other work."""
    return await asyncio.to_thread(
        composite_over_demo_sync, presenter_path, demo_path,
        size, position, fit, timeout,
        demo_offset_seconds, demo_layout,
        presenter_start_seconds, presenter_limit_seconds,
        demo_end_seconds,
    )


def camera_move_graph(
    at_seconds: float,
    magnification: float = TRANSITION_MAGNIFICATION,
) -> str:
    """The camera move's filter graph, ending at the [outv] label.

    One definition for both seats that run the move — the standalone
    pass (build_camera_move_command) and the combined save pass
    (build_move_canvas_command) — so the zoom's math can never drift
    between them. Smoothstep starts with zero velocity and ends with
    zero velocity; time is relative to the post-start half, not the
    original file clock. Every destination pixel maps back into a
    centered source window: W/H refer to each plane, so chroma follows
    exactly the same geometry as luma. No lateral offset, extra
    magnification, face anchor or integer crop step.
    """
    magnification = float(magnification)
    if not 1.08 <= magnification <= 1.12:
        raise ValueError("Camera zoom must be a total magnification from 1.08 to 1.12.")
    cut_at = float(at_seconds)
    ramp = f"min(max(T/{TRANSITION_RAMP_SECONDS},0),1)"
    ease = f"({ramp})*({ramp})*(3-2*({ramp}))"
    grow = f"(1+({magnification!r}-1)*{ease})"
    coordinates = f"(X-W/2)/{grow}+W/2,(Y-H/2)/{grow}+H/2"
    return ";".join([
        "[0:v]split=2[pre0][post0]",
        f"[pre0]trim=end={cut_at:.3f},setpts=PTS-STARTPTS[pre]",
        f"[post0]trim=start={cut_at:.3f},setpts=PTS-STARTPTS,"
        f"geq=lum='lum({coordinates})':cb='cb({coordinates})'"
        f":cr='cr({coordinates})':interpolation=bilinear[post]",
        "[pre][post]concat=n=2:v=1:a=0,format=yuv420p[outv]",
    ])


def build_camera_move_command(
    source: Path,
    output_path: Path,
    at_seconds: float,
    duration: float,
    magnification: float = TRANSITION_MAGNIFICATION,
) -> list:
    """Apply one straight centered zoom, starting at at_seconds.

    Magnification is the TOTAL setting (1.08–1.12, default exactly 1.10), with
    no extra scale for sideways travel. Smoothstep reaches it 0.6s after the
    start and holds to the end. Center remains fixed; there is no pan, face
    repositioning or synthetic orbit. One inverse-coordinate resampling keeps
    fractional crop coordinates and the exact setting, without integer scale
    rounding or dynamic-scale/crop reconfiguration shifting the crop origin.

    The generated shot must keep head/chin/phone inside the central 88% so the
    centered crop preserves them. Processing cannot recover already-missing
    pixels or guarantee safe framing for arbitrary older source clips.
    """
    graph = camera_move_graph(at_seconds, magnification)
    return [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        # Single-threaded for the same reason as every other call site here:
        # per-thread decode buffers are the largest thing ffmpeg allocates on a
        # small host, and a slower finalize beats an OOM restart.
        "-threads", "1",
        "-i", str(source),
        "-filter_complex", graph,
        "-map", "[outv]", "-map", "0:a?",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-t", str(float(duration)),
        "-c:a", "aac",
        "-movflags", "+faststart",
        str(output_path),
    ]


def apply_camera_move_sync(
    video_path: Path,
    at_seconds: float,
    timeout: int = 600,
) -> tuple:
    """
    Bake the single centered zoom into one clip in place.

    Returns (path_or_None, warnings). Soft by design, like the canvas resize: an
    unmoved clip is still a watchable video, so losing the move must never lose
    the generation. Skipped (not failed) when the boundary has no room on either
    side for the ramp.

    Written to a sibling temp file and swapped, because ffmpeg cannot read and
    write the same path in one pass.
    """
    source = Path(video_path)
    if not source.is_file():
        return None, ["Source clip is missing; the camera move was skipped."]
    duration = probe_duration(source)
    if duration <= 0:
        return None, ["Could not read the base clip's duration; the camera move was skipped."]
    # The move runs at whatever size the clip already is (ADR 0192). The
    # geq maps every destination pixel back into a centered window of the
    # SAME frame — its coordinates are built from the plane's own W/H and
    # the magnification is >= 1, so a sampled point can never fall
    # outside the frame, at any resolution. An earlier guard refused
    # sub-canvas clips on the belief that the crop window was the canvas;
    # there is no crop in this graph. Refusing them mattered once the
    # finalize path began moving the clip BEFORE the canvas rescale:
    # every sub-canvas render (480p HeyGen, 720p Grok) would have lost
    # its zoom entirely.
    try:
        cut_at = float(at_seconds or 0)
    except (TypeError, ValueError):
        cut_at = 0
    latest = duration - TRANSITION_EDGE_MARGIN
    if not (TRANSITION_EDGE_MARGIN < cut_at < latest):
        return None, []
    temp = source.with_name(f".{source.stem}_move_{uuid.uuid4().hex}{source.suffix}")
    try:
        argv = build_camera_move_command(
            source, temp, cut_at, duration,
        )
        try:
            proc = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return None, [f"Camera move timed out after {timeout}s."]
        except FileNotFoundError as e:
            return None, [f"ffmpeg is not available: {e}"]
        if proc.returncode != 0 or not temp.exists():
            detail = (proc.stderr or "").strip().splitlines()
            tail = detail[-1] if detail else "unknown error"
            logger.warning("Camera move failed: %s", tail)
            return None, [f"ffmpeg failed while applying the camera move: {tail[:200]}"]
        temp.replace(source)
        return source, []
    finally:
        temp.unlink(missing_ok=True)


async def apply_camera_move(
    video_path: Path,
    at_seconds: float,
    timeout: int = 600,
) -> tuple:
    """Async wrapper so the poll path can await this alongside its other work."""
    return await asyncio.to_thread(
        apply_camera_move_sync, video_path, at_seconds, timeout,
    )


def build_move_canvas_command(
    source: Path,
    output_path: Path,
    at_seconds,
    duration: float,
    head_offset: float = 0.0,
) -> list:
    """
    ffmpeg argv for the durable save's combined pass (Dec 5 2026).

    The save used to run the head cut, the camera move and the canvas
    rescale as three full encodes in a row, each decoding and
    re-encoding every frame the previous one had just written — most
    of the minutes between "render finished" and the video standing
    in History. This argv runs the same three steps as ONE pass: the
    head cut as the pass's input seek (the decoder discards up to the
    exact offset, so the graph downstream sees the post-cut timeline
    and the move starts at the same delivered second as it does when
    it runs on the already-cut file), the move's own geq graph
    unchanged, then the canvas fit chain unchanged, encoded once with
    the rescale's settings — veryfast, CRF 20 — which are the final
    encode's settings in the sequential chain too. No filter, setting
    or geometry differs; only the two repeated encodes between the
    steps are gone.

    `at_seconds` is the move's start on the post-cut timeline, or
    None when no move applies (the pass is then the head cut and the
    canvas fit alone). `duration` is the post-cut length, carried as
    the move graph's bound exactly as build_camera_move_command
    carries it.
    """
    if at_seconds is not None:
        graph = ";".join([
            camera_move_graph(at_seconds).replace("[outv]", "[moved]"),
            *canvas_fit_chain("moved", "outv"),
        ])
    else:
        graph = ";".join(canvas_fit_chain("0:v", "outv"))
    argv = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        # Single-threaded for the same reason as every other call site
        # here: per-thread decode buffers are the largest thing ffmpeg
        # allocates on a small host.
        "-threads", "1",
    ]
    if head_offset and float(head_offset) > 0:
        argv += ["-ss", f"{float(head_offset):g}"]
    argv += [
        "-i", str(source),
        "-filter_complex", graph,
        "-map", "[outv]", "-map", "0:a?",
    ]
    if at_seconds is not None:
        argv += ["-t", str(float(duration))]
    argv += [
        # The rescale's own encode settings (build_upscale_command):
        # they are the save's final encode today, so the combined
        # pass's output carries exactly them.
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p", "-c:a", "aac",
        "-movflags", "+faststart",
        str(output_path),
    ]
    return argv


def apply_move_and_canvas_sync(
    video_path: Path,
    at_seconds,
    head_offset: float = 0.0,
    timeout: int = 600,
) -> tuple:
    """
    Run the save's combined pass in place: head cut, camera move and
    canvas rescale as one encode (build_move_canvas_command).

    Returns (path_or_None, warnings) with the standing seats'
    contract: a failure is soft and always says so, because the
    caller falls back to the sequential steps, whose own soft
    failures then decide what is delivered — this pass must never be
    the reason a finished render is lost. The move's edge guard is
    the standalone seat's own: a start with no room on either side
    for the ramp skips the move inside the pass, exactly as
    apply_camera_move_sync skips it, rather than refusing the pass.

    Written to a sibling temp file and swapped, like every other
    in-place pass here.
    """
    source = Path(video_path)
    if not source.is_file():
        return None, ["Source clip is missing; the combined save pass was skipped."]
    duration = probe_duration(source)
    if duration <= 0:
        return None, ["Could not read the base clip's duration; the combined save pass was skipped."]
    try:
        head = max(0.0, float(head_offset or 0))
    except (TypeError, ValueError):
        head = 0.0
    remaining = duration - head
    if remaining <= 0:
        return None, ["The head cut leaves nothing; the combined save pass was skipped."]
    move_at = None
    if at_seconds is not None:
        try:
            cut_at = float(at_seconds or 0)
        except (TypeError, ValueError):
            cut_at = 0
        latest = remaining - TRANSITION_EDGE_MARGIN
        if TRANSITION_EDGE_MARGIN < cut_at < latest:
            move_at = cut_at
    temp = source.with_name(f".{source.stem}_movecanvas_{uuid.uuid4().hex}{source.suffix}")
    try:
        argv = build_move_canvas_command(source, temp, move_at, remaining, head_offset=head)
        try:
            proc = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return None, [f"Combined save pass timed out after {timeout}s."]
        except FileNotFoundError as e:
            return None, [f"ffmpeg is not available: {e}"]
        if proc.returncode != 0 or not temp.exists():
            detail = (proc.stderr or "").strip().splitlines()
            tail = detail[-1] if detail else "unknown error"
            logger.warning("Combined save pass failed: %s", tail)
            return None, [f"ffmpeg failed during the combined save pass: {tail[:200]}"]
        temp.replace(source)
        return source, []
    finally:
        temp.unlink(missing_ok=True)


async def apply_move_and_canvas(
    video_path: Path,
    at_seconds,
    head_offset: float = 0.0,
    timeout: int = 600,
) -> tuple:
    """Async wrapper so the persist path can await this alongside its other work."""
    return await asyncio.to_thread(
        apply_move_and_canvas_sync, video_path, at_seconds, head_offset, timeout,
    )
