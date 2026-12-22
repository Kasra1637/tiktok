"""
Core media pipeline: TikTok video metadata/download via yt-dlp and
first-2-3-second frame extraction via ffmpeg. All subprocess calls are async
so they never block the FastAPI event loop.

MEMORY OFFLOADING (Modal): downloading a video + decoding frames is the most
memory-hungry part of this app and can exceed Render free tier's 512MB RAM
budget, causing OOM restarts. When MODAL_FRAME_EXTRACTOR_URL is set, that work
is delegated to a Modal serverless function (see backend/modal_worker.py)
which runs with its own dedicated RAM — this process only writes the bytes it
gets back to disk. When unset, everything runs locally exactly as before
(this is the default for local development).
"""
import asyncio
import base64
import hashlib
import json
import logging
import os
import sys
import uuid
from pathlib import Path
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

MODAL_FRAME_EXTRACTOR_URL = os.environ.get("MODAL_FRAME_EXTRACTOR_URL", "").strip()
MODAL_SHARED_SECRET = os.environ.get("MODAL_SHARED_SECRET", "").strip()


class ModalFrameDownloadError(RuntimeError):
    """The Modal worker could not obtain the TikTok source video."""


STORAGE_DIR = Path(__file__).parent / "storage"
VIDEOS_DIR = STORAGE_DIR / "videos"
FRAMES_DIR = STORAGE_DIR / "frames"
UPLOADS_DIR = STORAGE_DIR / "uploads"
GENERATED_DIR = STORAGE_DIR / "generated"
# Saved hook templates keep their own copy of the source clip (V2V motion
# reference) and key frame so a template stays reusable even after the
# original download or frame cache is cleaned up.
TEMPLATES_DIR = STORAGE_DIR / "templates"
# App-scoped library assets (screenshots, logos, screen recordings). Files
# live under a per-App-Profile subfolder so one app's media can never be
# resolved through another app's project.
ASSETS_DIR = STORAGE_DIR / "assets"
for _d in [VIDEOS_DIR, FRAMES_DIR, UPLOADS_DIR, GENERATED_DIR, TEMPLATES_DIR, ASSETS_DIR]:
    _d.mkdir(parents=True, exist_ok=True)

# Use `python -m yt_dlp` (same interpreter/venv as this process) instead of relying
# on the `yt-dlp` console script being present on PATH for the supervisor process.
YTDLP_CMD = [sys.executable, "-m", "yt_dlp"]


def url_hash(url: str) -> str:
    return hashlib.sha256(url.strip().encode()).hexdigest()[:16]


async def run_cmd(cmd: list, timeout: int = 60):
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        try:
            proc.kill()
        except ProcessLookupError:
            pass
        raise RuntimeError(f"Command timed out after {timeout}s: {' '.join(cmd[:2])}...")
    return proc.returncode, stdout.decode(errors="ignore"), stderr.decode(errors="ignore")


def _pick_thumbnail(data: dict):
    thumbs = data.get("thumbnails") or []
    if thumbs:
        for t in thumbs:
            if t.get("id") == "cover":
                return t.get("url")
        return thumbs[0].get("url")
    return data.get("thumbnail")


async def fetch_video_metadata(tiktok_url: str) -> dict:
    """Fetch real metadata for a single TikTok video without downloading it."""
    cmd = YTDLP_CMD + ["-j", "--no-warnings", tiktok_url]
    rc, out, err = await run_cmd(cmd, timeout=30)
    if rc != 0 or not out.strip():
        raise RuntimeError(f"Failed to fetch video metadata: {err.strip()[-400:] or 'unknown error'}")
    data = json.loads(out.strip().splitlines()[0])
    return {
        "video_platform_id": data.get("id"),
        "creator": data.get("uploader"),
        "creator_display": data.get("channel") or data.get("uploader"),
        "title": (data.get("title") or data.get("description") or "Untitled video")[:220],
        "description": (data.get("description") or "")[:500],
        "view_count": data.get("view_count") or 0,
        "like_count": data.get("like_count") or 0,
        "comment_count": data.get("comment_count") or 0,
        "share_count": data.get("repost_count") or 0,
        "bookmark_count": 0,
        "duration": data.get("duration") or 0,
        "thumbnail_url": _pick_thumbnail(data),
        "timestamp": data.get("timestamp") or 0,
        # Fields only a scraper would fill; yt-dlp leaves them at defaults
        "direct_video_url": "",
        "hashtags": [],
        "song_id": "",
        "song_title": "",
        "song_artist": "",
        "song_album": "",
        "song_duration": 0,
        "song_cover_url": "",
        "subtitles_url": "",
        "subtitles_language": "",
        "is_ad": False,
        "creator_followers": 0,
        "creator_following": 0,
        "creator_verified": False,
        "creator_bio": "",
        "creator_avatar": "",
        "creator_total_videos": 0,
        "creator_total_likes": 0,
    }


async def fetch_creator_videos(handle: str, limit: int = 10) -> list:
    """Fetch the latest `limit` videos for a creator handle via yt-dlp."""
    # Fallback: yt-dlp (may be unreliable)
    cmd = YTDLP_CMD + [
        "--flat-playlist", "--playlist-end", str(limit),
        "-j", "--no-warnings", f"https://www.tiktok.com/@{handle}",
    ]
    results = []
    try:
        rc, out, err = await run_cmd(cmd, timeout=25)
    except RuntimeError as e:
        logger.warning(f"Timed out fetching creator {handle}: {e}")
        return results
    if rc != 0 or not out.strip():
        logger.warning(f"Failed fetching creator {handle}: {err.strip()[-300:]}")
        return results
    for line in out.strip().splitlines():
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            continue
        results.append({
            "tiktok_url": data.get("webpage_url") or data.get("url"),
            "video_platform_id": data.get("id"),
            "creator": data.get("uploader") or handle,
            "creator_display": data.get("channel") or data.get("uploader") or handle,
            "title": (data.get("title") or data.get("description") or "Untitled video")[:220],
            "view_count": data.get("view_count") or 0,
            "like_count": data.get("like_count") or 0,
            "comment_count": data.get("comment_count") or 0,
            "share_count": data.get("repost_count") or 0,
            "bookmark_count": 0,
            "duration": data.get("duration") or 0,
            "thumbnail_url": _pick_thumbnail(data),
            "timestamp": data.get("timestamp") or 0,
            # Fields only a scraper would fill; yt-dlp leaves them at defaults
            "direct_video_url": "",
            "hashtags": [],
            "song_id": "",
            "song_title": "",
            "song_artist": "",
            "song_album": "",
            "song_duration": 0,
            "song_cover_url": "",
            "subtitles_url": "",
            "subtitles_language": "",
            "is_ad": False,
            "creator_followers": 0,
            "creator_following": 0,
            "creator_verified": False,
            "creator_bio": "",
            "creator_avatar": "",
            "creator_total_videos": 0,
            "creator_total_likes": 0,
        })
    return results


async def fetch_subtitles(subtitles_url: str) -> Optional[str]:
    """
    Fetch subtitle/transcript text from a subtitle URL.
    Returns the raw WebVTT/subtitle text, or None if fetch fails.

    Moved here from the deleted apify_tiktok module: this is a plain HTTP GET
    of a URL the video record already carries, not an Apify API call, and
    historical rows may still hold one. New rows always carry "" (see above),
    so this path goes quiet on its own.
    """
    if not subtitles_url:
        return None

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(subtitles_url)
            if resp.status_code == 200:
                return resp.text
    except Exception as e:
        logger.warning(f"Failed to fetch subtitles from {subtitles_url}: {e}")
    return None


def parse_webvtt_to_text(vtt_content: str) -> str:
    """
    Parse WebVTT subtitle content into plain text (just the spoken words).
    Strips timing information and formatting cues.
    """
    if not vtt_content:
        return ""

    import re
    lines = vtt_content.strip().splitlines()
    text_lines = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        if line.startswith("WEBVTT"):
            continue
        if line.startswith("NOTE"):
            continue
        if "-->" in line:
            continue
        if line.isdigit():
            continue
        clean = re.sub(r"<[^>]+>", "", line)
        if clean.strip():
            text_lines.append(clean.strip())

    return " ".join(text_lines)


async def download_and_extract_via_modal(
    tiktok_url: str, direct_video_url: str = "", num_frames: int = 8, duration: float = 3.0
) -> tuple:
    """
    Delegate video download + frame extraction to the Modal worker so the
    memory-heavy work never runs on this (RAM-constrained) process.

    Returns (video_path, frame_paths) written to the normal local
    directories, so every caller downstream works unmodified.
    """
    vhash = url_hash(tiktok_url)
    video_path = VIDEOS_DIR / f"{vhash}.mp4"
    frame_dir = FRAMES_DIR / vhash
    frame_dir.mkdir(parents=True, exist_ok=True)

    async with httpx.AsyncClient(timeout=170) as client:
        resp = await client.post(
            MODAL_FRAME_EXTRACTOR_URL,
            json={
                "tiktok_url": tiktok_url,
                "direct_video_url": direct_video_url,
                "num_frames": num_frames,
                "duration": duration,
                "secret": MODAL_SHARED_SECRET,
            },
        )
        if resp.status_code >= 400:
            message = f"Modal frame extraction failed (HTTP {resp.status_code}): {resp.text[:400]}"
            # The worker returns this specific 502 only after both its direct
            # CDN request and TikTok yt-dlp request fail. Other 502s can be
            # gateway/provider failures and must remain terminal.
            if resp.status_code == 502 and "Video download failed" in resp.text:
                raise ModalFrameDownloadError(message)
            raise RuntimeError(message)
        data = resp.json()

    video_bytes = base64.b64decode(data["video_b64"])
    video_path.write_bytes(video_bytes)

    frame_paths = []
    for frame in data["frames"]:
        fp = frame_dir / frame["filename"]
        fp.write_bytes(base64.b64decode(frame["data_b64"]))
        frame_paths.append(fp)

    if not frame_paths:
        raise RuntimeError("Modal returned no frames.")
    return video_path, sorted(frame_paths)


async def download_video(tiktok_url: str, direct_video_url: str = "") -> Path:
    """
    Download a TikTok video. Tries direct_video_url first (a stored CDN link,
    when an older video record carries one), falls back to yt-dlp if the
    direct URL is unavailable or fails.
    """
    vhash = url_hash(tiktok_url)
    out_path = VIDEOS_DIR / f"{vhash}.mp4"
    if out_path.exists() and out_path.stat().st_size > 0:
        return out_path

    # Try direct video URL first (faster, no yt-dlp dependency).
    # Streamed to disk in chunks — `resp.content` would buffer the entire
    # video in RAM at once, which is a meaningful chunk of a 512MB container's
    # budget when several requests overlap.
    if direct_video_url:
        try:
            async with httpx.AsyncClient(timeout=60, follow_redirects=True) as client:
                async with client.stream("GET", direct_video_url, headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                    "Referer": "https://www.tiktok.com/",
                }) as resp:
                    if resp.status_code == 200:
                        total = 0
                        with open(out_path, "wb") as f:
                            async for chunk in resp.aiter_bytes(chunk_size=262144):
                                f.write(chunk)
                                total += len(chunk)
                        if total > 1000:
                            logger.info(f"Downloaded video via direct URL: {out_path} ({total} bytes)")
                            return out_path
                        out_path.unlink(missing_ok=True)
                        logger.warning("Direct video URL returned too little data, falling back to yt-dlp")
                    else:
                        logger.warning(f"Direct video URL returned status {resp.status_code}, falling back to yt-dlp")
        except Exception as e:
            out_path.unlink(missing_ok=True)
            logger.warning(f"Direct video download failed ({e}), falling back to yt-dlp")

    # Fallback: yt-dlp
    cmd = YTDLP_CMD + ["-f", "b[ext=mp4]/best", "--no-warnings", "-o", str(out_path), tiktok_url]
    rc, out, err = await run_cmd(cmd, timeout=100)
    if rc != 0 or not out_path.exists():
        raise RuntimeError(f"Video download failed: {err.strip()[-400:] or 'unknown error'}")
    return out_path


def _valid_frame_files(paths: list) -> list:
    """
    Filter out empty/corrupted frame files. ffmpeg can be killed mid-extraction
    under memory pressure (common on low-RAM hosts), leaving behind 0-byte or
    truncated .jpg files. Reusing those silently produces blank filmstrip
    thumbnails forever, since the cache-hit check only counted file names.
    """
    valid = []
    for p in paths:
        try:
            if p.stat().st_size > 1024:  # a real JPEG frame is always >1KB
                valid.append(p)
        except OSError:
            continue
    return valid


async def extract_hook_frames(video_path: Path, num_frames: int = 8, duration: float = 3.0) -> list:
    vhash = video_path.stem
    frame_dir = FRAMES_DIR / vhash
    frame_dir.mkdir(parents=True, exist_ok=True)
    existing = _valid_frame_files(sorted(frame_dir.glob("frame_*.jpg")))
    if len(existing) >= num_frames:
        return existing[:num_frames]

    # Clear out any stale/corrupted partial extraction before retrying —
    # otherwise ffmpeg's "-y" only overwrites files it regenerates, and any
    # leftover bad file beyond the new count would stick around.
    for stale in frame_dir.glob("frame_*.jpg"):
        stale.unlink(missing_ok=True)

    fps = num_frames / duration
    cmd = [
        "ffmpeg", "-y", "-i", str(video_path),
        "-t", str(duration),
        # Downscale before frame extraction and cap threads so ffmpeg doesn't
        # spike memory on low-RAM hosts (e.g. Render's 512MB free tier) —
        # a runaway/OOM-killed ffmpeg process is what produced empty frame
        # files in the first place.
        "-threads", "1",
        "-vf", f"fps={fps},scale=480:-1",
        "-q:v", "3",
        str(frame_dir / "frame_%03d.jpg"),
    ]
    rc, out, err = await run_cmd(cmd, timeout=60)
    frames = _valid_frame_files(sorted(frame_dir.glob("frame_*.jpg")))
    if rc != 0 or not frames:
        raise RuntimeError(f"Frame extraction failed: {err.strip()[-400:] or 'unknown error'}")
    return frames


async def extract_last_frame(video_path: Path, out_path: Path) -> Optional[Path]:
    """
    Extract the final frame of a video as an image.

    Used to bridge a generated hook clip into its continuation: feeding the
    hook's LAST frame as the first frame of the next generation makes the two
    clips read as one continuous take, instead of the continuation restarting
    from the same opening pose the hook already used.

    Returns None (rather than raising) when extraction isn't possible, so
    callers can fall back to the original still image.
    """
    out_path.parent.mkdir(parents=True, exist_ok=True)
    # -sseof seeks relative to end-of-file; -update 1 keeps overwriting the same
    # output file while decoding, so the frame left on disk is the final one.
    cmd = [
        "ffmpeg", "-y",
        "-sseof", "-1",
        "-i", str(video_path),
        "-update", "1",
        "-q:v", "2",
        str(out_path),
    ]
    try:
        rc, _out, err = await run_cmd(cmd, timeout=45)
    except RuntimeError as e:
        logger.warning(f"Last-frame extraction timed out for {video_path.name}: {e}")
        return None
    if rc != 0 or not out_path.exists() or out_path.stat().st_size == 0:
        logger.warning(
            f"Last-frame extraction failed for {video_path.name}: "
            f"{err.strip()[-300:] or 'unknown error'}"
        )
        return None
    return out_path


# A finished render that comes back blurred wall to wall must never
# be delivered as a finished video (ADR 0347 — Kasra's order after a
# blurred render reached him: fix it so this never occurs). The
# floor is a catastrophe gate, not a quality judge. Calibrated on
# synthetic clips measured through clip_sharpness itself: a sharp
# render ~289, the app's own downscale-then-upscale delivery path
# ~172, a wall-to-wall blur ~2. The floor sits an order of magnitude
# above the blur and far below the softest honest render.
BLUR_FLOOR = 25.0


async def clip_sharpness(video_path: Path) -> Optional[float]:
    """
    Median frame sharpness (Laplacian variance) sampled THROUGH
    the clip — at a quarter, a half and three quarters of its
    length (ADR 0347). Sampling through the whole clip matters:
    Kasra's blurred render was blurred end to end, not just in
    its opening frame, and a soft first frame alone must never
    condemn a render either.

    Returns None when the clip cannot be measured (no duration,
    no frames, no numpy): an unmeasurable clip is delivered,
    because a measurement failure must never strand a finished
    render. Only a measured blur refuses delivery. A frame with
    essentially no luminance variation carries no scene to judge
    — a flat color's sharpness is meaningless — so such frames
    are skipped, and a clip with no judgeable frame is
    unmeasurable: measured, a blurred SCENE still holds its
    light and dark regions (luminance std ~62) while a flat
    frame holds none (~0).
    """
    try:
        rc, out, _err = await run_cmd([
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(video_path),
        ], timeout=30)
        duration = float((out or "").strip() or 0)
    except Exception:
        return None
    if rc != 0 or duration <= 0:
        return None
    sample_dir = FRAMES_DIR / f"sharp_{uuid.uuid4().hex[:12]}"
    try:
        sample_dir.mkdir(parents=True, exist_ok=True)
        import numpy as np
        from PIL import Image
        values = []
        for fraction in (0.25, 0.5, 0.75):
            frame_path = sample_dir / f"f{int(fraction * 100)}.jpg"
            rc, _o, _e = await run_cmd([
                "ffmpeg", "-y", "-ss", f"{duration * fraction:.2f}",
                "-i", str(video_path), "-frames:v", "1",
                "-threads", "1", "-vf", "scale=480:-1", "-q:v", "3",
                str(frame_path),
            ], timeout=45)
            if rc != 0 or not frame_path.exists() or frame_path.stat().st_size == 0:
                continue
            grey = np.asarray(
                Image.open(frame_path).convert("L"), dtype=np.float32)
            if float(grey.std()) < 5.0:
                continue  # no scene in this frame — nothing to judge
            lap = (-4.0 * grey[1:-1, 1:-1] + grey[:-2, 1:-1]
                   + grey[2:, 1:-1] + grey[1:-1, :-2] + grey[1:-1, 2:])
            values.append(float(lap.var()))
        if not values:
            return None
        values.sort()
        return values[len(values) // 2]
    except Exception:
        return None
    finally:
        for f in sample_dir.glob("*.jpg"):
            f.unlink(missing_ok=True)
        try:
            sample_dir.rmdir()
        except OSError:
            pass


async def trim_video_to_hook(video_path: Path, duration: float = 3.0) -> Optional[Path]:
    """
    Extract the first `duration` seconds of a video as a standalone clip.

    Used for V2V motion transfer: sending only the hook portion (first 3s)
    gives the video model a clean 1:1 timing reference that matches the
    generated video's length, rather than forcing the model to guess which
    segment of a longer clip to replicate.

    The trimmed clip is cached at storage/videos/{stem}_hook{duration}s.mp4
    so repeated generations from the same source video don't re-encode.

    Returns None (rather than raising) when trimming isn't possible, so the
    caller can fall back to the full video or skip the reference entirely.
    """
    if not video_path or not video_path.exists():
        return None

    # Cache the trimmed clip alongside the original
    cache_name = f"{video_path.stem}_hook{int(duration)}s.mp4"
    trimmed_path = video_path.parent / cache_name

    # Reuse cached trim if it already exists and is non-empty
    if trimmed_path.exists() and trimmed_path.stat().st_size > 0:
        return trimmed_path

    cmd = [
        "ffmpeg", "-y",
        "-i", str(video_path),
        "-t", str(duration),
        "-c:v", "copy",    # No re-encoding — fast, lossless copy
        "-c:a", "copy",
        "-threads", "1",
        str(trimmed_path),
    ]
    try:
        rc, _out, err = await run_cmd(cmd, timeout=30)
    except RuntimeError as e:
        logger.warning(f"Hook trim timed out for {video_path.name}: {e}")
        return None
    except (FileNotFoundError, OSError) as e:
        logger.warning(f"Hook trim unavailable (ffmpeg missing?) for {video_path.name}: {e}")
        return None

    if rc != 0 or not trimmed_path.exists() or trimmed_path.stat().st_size == 0:
        logger.warning(
            f"Hook trim failed for {video_path.name}: "
            f"{err.strip()[-300:] or 'unknown error'}"
        )
        trimmed_path.unlink(missing_ok=True)
        return None

    logger.info(f"Trimmed {video_path.name} to {duration}s hook clip: {trimmed_path.name}")
    return trimmed_path


async def concat_videos(paths: list, out_path: Path) -> Optional[Path]:
    """
    Join an ordered list of clips into ONE deliverable MP4.

    Used to turn an approved hook plus its approved extensions into a single
    file, which is what "one continuous video" has to mean to be downloadable
    and postable.

    The clips are re-encoded rather than stream-copied. Segments can come back
    from a provider with different resolution, frame rate or codec parameters,
    and the concat demuxer with `-c copy` produces a corrupt or unplayable file
    in that case rather than failing loudly. Re-encoding normalises every
    segment to the same parameters, which is also what makes the join seamless
    rather than a series of visible re-inits.

    Returns None (rather than raising) when the join is not possible, so the
    caller can fall back to the individual clips and say so.
    """
    sources = [Path(p) for p in (paths or []) if p and Path(p).is_file()]
    if not sources:
        logger.warning("concat_videos: no readable source clips.")
        return None
    if len(sources) == 1:
        # A single-segment video is already the deliverable; copying would
        # re-encode for nothing.
        return sources[0]

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    list_path = out_path.parent / f".{out_path.stem}_concat.txt"
    try:
        # The concat demuxer needs a file, and the paths can contain spaces or
        # drive letters, so each entry is quoted per its own spec.
        list_path.write_text(
            "\n".join(f"file '{str(p).replace(chr(39), chr(39) * 3)}'" for p in sources),
            encoding="utf-8",
        )
        cmd = [
            "ffmpeg", "-y",
            # Capped like every other call site: per-thread decode buffers are
            # the largest single allocator on the 512MB host, and an uncapped
            # concat overlapping a save is an OOM kill.
            "-threads", "1",
            "-f", "concat",
            "-safe", "0",
            "-i", str(list_path),
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-crf", "20",
            "-pix_fmt", "yuv420p",
            # Force identical timebase and frame rate so the join is a clean
            # cut with no duplicated or dropped frame at each boundary.
            "-r", "30",
            "-video_track_timescale", "30000",
            "-c:a", "aac",
            "-b:a", "128k",
            "-ar", "48000",
            "-ac", "2",
            "-movflags", "+faststart",
            str(out_path),
        ]
        try:
            rc, _stdout, err = await run_cmd(cmd, timeout=300)
        except FileNotFoundError:
            logger.warning("concat_videos: ffmpeg is not available on PATH.")
            return None
        except RuntimeError as e:
            logger.warning(f"concat_videos timed out: {e}")
            return None

        if rc != 0 or not out_path.exists() or out_path.stat().st_size == 0:
            logger.warning(
                f"concat_videos failed for {len(sources)} clips: "
                f"{err.strip()[-300:] or 'unknown error'}"
            )
            out_path.unlink(missing_ok=True)
            return None
    finally:
        list_path.unlink(missing_ok=True)

    logger.info(f"Concatenated {len(sources)} clips into {out_path.name}")
    return out_path


async def trim_video_exact(video_path: Path, seconds: float, out_path: Path) -> Optional[Path]:
    """
    Cut a clip to an exact length, for delivery.

    Needed because the shortest hook a founder can ask for (2-3s) is below
    every provider's minimum render length, so the hook is rendered at the
    floor and then cut down here.

    Deliberately NOT trim_video_to_hook(). That one uses `-c copy` and is
    correct for a V2V *reference* (fast, and a few frames of slack does not
    matter when the model is only reading motion), but a stream copy cuts on a
    packet boundary: measured on a 4s render with 2s keyframes, `-c copy -t 3`
    produced 3.067s while this re-encode produces exactly 3.000s. A deliverable
    that is advertised as a 3-second hook and is 3.067s long is a small lie
    that compounds across every segment, so the delivered file is re-encoded.

    Encoding parameters intentionally match concat_videos() so a trimmed hook
    and an untrimmed extension join without a visible re-init.

    Returns None (rather than raising) when the cut is not possible, so the
    caller can keep the untrimmed render and say so rather than lose it.
    """
    source = Path(video_path)
    out_path = Path(out_path)
    if not source.is_file():
        logger.warning(f"trim_video_exact: source {source.name} does not exist.")
        return None
    try:
        target = float(seconds)
    except (TypeError, ValueError):
        logger.warning(f"trim_video_exact: bad duration {seconds!r}.")
        return None
    if target <= 0:
        logger.warning(f"trim_video_exact: refusing non-positive duration {target}.")
        return None

    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y",
        # One thread, on purpose. This runs inside the web process on a host
        # with 512MB shared between Python, Uvicorn and the DB connection, and
        # libx264's frame-level threading is the largest single allocator here --
        # a whole extra decode buffer per thread. Serialising costs a little
        # wall-clock on a job that is already minutes long, and the alternative
        # is Render OOM-killing the container, which takes the whole app down
        # rather than just failing one save. The parallel saving is in the Modal
        # worker, which is where it belongs.
        "-threads", "1",
        "-i", str(source),
        "-t", f"{target:g}",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-r", "30",
        "-video_track_timescale", "30000",
        "-c:a", "aac",
        "-b:a", "128k",
        "-ar", "48000",
        "-ac", "2",
        "-movflags", "+faststart",
        str(out_path),
    ]
    try:
        rc, _stdout, err = await run_cmd(cmd, timeout=180)
    except FileNotFoundError:
        logger.warning("trim_video_exact: ffmpeg is not available on PATH.")
        return None
    except RuntimeError as e:
        logger.warning(f"trim_video_exact timed out: {e}")
        return None

    if rc != 0 or not out_path.exists() or out_path.stat().st_size == 0:
        logger.warning(
            f"trim_video_exact failed for {source.name} -> {target:g}s: "
            f"{err.strip()[-300:] or 'unknown error'}"
        )
        out_path.unlink(missing_ok=True)
        return None

    logger.info(f"Trimmed {source.name} to {target:g}s: {out_path.name}")
    return out_path


async def trim_head_exact(video_path: Path, offset: float, out_path: Path) -> Optional[Path]:
    """
    Cut the first `offset` seconds off a clip, for delivery.

    The mirror of trim_video_exact: that one keeps the head and cuts
    the tail to an exact length; this one drops the head and keeps the
    rest. It exists for the HeyGen Video model, whose renders open
    with a blurry dissolve of about 0.2s — the model's own conversion
    artifact — which the founder otherwise hand-edits out of every
    video (ADR 0181).

    The seek is an OUTPUT seek (`-ss` after `-i`) with a re-encode, on
    purpose: the decoder discards up to the exact offset, so the cut
    is frame-exact rather than keyframe-bound, and audio is cut at
    the same offset in the same pass, so picture and sound start
    together on the first clean frame. A stream copy could do
    neither. Encoding parameters match trim_video_exact so a
    head-cut clip and a length-trimmed one carry identical settings.

    Returns None (rather than raising) when the cut is not possible,
    so the caller can keep the untrimmed render rather than lose it.
    """
    source = Path(video_path)
    out_path = Path(out_path)
    if not source.is_file():
        logger.warning(f"trim_head_exact: source {source.name} does not exist.")
        return None
    try:
        cut = float(offset)
    except (TypeError, ValueError):
        logger.warning(f"trim_head_exact: bad offset {offset!r}.")
        return None
    if cut <= 0:
        logger.warning(f"trim_head_exact: refusing non-positive offset {cut}.")
        return None

    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y",
        # One thread, for the same reason as trim_video_exact: this
        # runs inside the web process on a 512MB host, and libx264's
        # frame-level threading is the largest single allocator here.
        "-threads", "1",
        "-i", str(source),
        "-ss", f"{cut:g}",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-r", "30",
        "-video_track_timescale", "30000",
        "-c:a", "aac",
        "-b:a", "128k",
        "-ar", "48000",
        "-ac", "2",
        "-movflags", "+faststart",
        str(out_path),
    ]
    try:
        rc, _stdout, err = await run_cmd(cmd, timeout=180)
    except FileNotFoundError:
        logger.warning("trim_head_exact: ffmpeg is not available on PATH.")
        return None
    except RuntimeError as e:
        logger.warning(f"trim_head_exact timed out: {e}")
        return None

    if rc != 0 or not out_path.exists() or out_path.stat().st_size == 0:
        logger.warning(
            f"trim_head_exact failed for {source.name} at {cut:g}s: "
            f"{err.strip()[-300:] or 'unknown error'}"
        )
        out_path.unlink(missing_ok=True)
        return None

    logger.info(f"Cut the first {cut:g}s off {source.name}: {out_path.name}")
    return out_path


async def replace_with_head_trimmed(video_path: Path, offset: float) -> Optional[Path]:
    """
    Cut a clip's head off in place, atomically.

    The head-cut file must REPLACE the render at the canonical path,
    for the same reason as replace_with_trimmed: the canonical path
    is what gets uploaded, previewed and bridged from, so a sidecar
    would leave the blur in everything the founder actually sees.

    Cuts to a sibling temp file and then swaps, because ffmpeg
    cannot read and write the same path in one pass.

    Returns the canonical path on success, or None if the cut failed
    (in which case the original is untouched and still usable).
    """
    source = Path(video_path)
    if not source.is_file():
        return None
    temp = source.with_name(f".{source.stem}_headcut_{uuid.uuid4().hex}{source.suffix}")
    try:
        cut = await trim_head_exact(source, offset, temp)
        if not cut:
            temp.unlink(missing_ok=True)
            return None
        temp.replace(source)
        return source
    finally:
        temp.unlink(missing_ok=True)


async def replace_with_trimmed(video_path: Path, seconds: float) -> Optional[Path]:
    """
    Trim a clip in place, atomically.

    The hook's canonical path is also what an extension bridges from (the
    previous clip's FINAL FRAME), so the trimmed file must REPLACE the render
    rather than sit beside it as a sidecar. Leaving the full-length render at
    the canonical path would make every extension continue from a frame the
    viewer never saw.

    Trims to a sibling temp file and then swaps, because ffmpeg cannot read and
    write the same path in one pass.

    Returns the canonical path on success, or None if the trim failed (in which
    case the original is untouched and still usable).
    """
    source = Path(video_path)
    if not source.is_file():
        return None
    temp = source.with_name(f".{source.stem}_trim_{uuid.uuid4().hex}{source.suffix}")
    try:
        trimmed = await trim_video_exact(source, seconds, temp)
        if not trimmed:
            temp.unlink(missing_ok=True)
            return None
        temp.replace(source)
        return source
    finally:
        temp.unlink(missing_ok=True)


async def strip_audio_track(video_path: Path, out_path: Path) -> Optional[Path]:
    """
    Write the clip with NO audio track, for delivery.

    The video stream is copied, never re-encoded: dropping a track is a
    container operation, so the picture the founder approved is bit-for-bit
    the picture they get, and the pass costs a file copy rather than an
    encode. Exists for the models whose audio is always their own
    (server._MODELS_WITH_OWN_AUDIO): their renders take no generate_audio
    field, so a silent pick cannot be honoured at submit, and the file can
    arrive carrying the model's own ambience. Stripping the track in the
    save is what makes the pick mean the same thing on those models as on
    the ones the submit can switch off.

    Returns None (rather than raising) when the strip is not possible, so
    the caller can keep the render and say so rather than lose it.
    """
    source = Path(video_path)
    out_path = Path(out_path)
    if not source.is_file():
        logger.warning(f"strip_audio_track: source {source.name} does not exist.")
        return None

    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y",
        "-threads", "1",
        "-i", str(source),
        "-map", "0:v:0",
        "-c:v", "copy",
        "-an",
        "-movflags", "+faststart",
        str(out_path),
    ]
    try:
        rc, _stdout, err = await run_cmd(cmd, timeout=180)
    except FileNotFoundError:
        logger.warning("strip_audio_track: ffmpeg is not available on PATH.")
        return None
    except RuntimeError as e:
        logger.warning(f"strip_audio_track timed out: {e}")
        return None

    if rc != 0 or not out_path.exists() or out_path.stat().st_size == 0:
        logger.warning(
            f"strip_audio_track failed for {source.name}: "
            f"{err.strip()[-300:] or 'unknown error'}"
        )
        out_path.unlink(missing_ok=True)
        return None
    return out_path


async def replace_with_audio_stripped(video_path: Path) -> Optional[Path]:
    """
    Strip a clip's audio track in place, atomically.

    Same shape as replace_with_trimmed, for the same reason: the canonical
    path is what gets uploaded, previewed and bridged from, so the stripped
    file must REPLACE the render rather than sit beside it as a sidecar.

    Returns the canonical path on success, or None if the strip failed (in
    which case the original is untouched and still usable).
    """
    source = Path(video_path)
    if not source.is_file():
        return None
    temp = source.with_name(f".{source.stem}_noaudio_{uuid.uuid4().hex}{source.suffix}")
    try:
        stripped = await strip_audio_track(source, temp)
        if not stripped:
            temp.unlink(missing_ok=True)
            return None
        temp.replace(source)
        return source
    finally:
        temp.unlink(missing_ok=True)


async def replace_audio_track(video_path: Path, audio_path: Path, out_path: Path) -> Optional[Path]:
    """
    Write the clip carrying `audio_path`'s sound INSTEAD of its own.

    The mirror of strip_audio_track, one step further (Dec 21 2026):
    where the strip drops the model's track, this lays the founder's
    cloned voice over the render — the picture stream is copied
    bit-for-bit exactly as the strip copies it, the model's own
    audio is simply never mapped, and the clone's speech is encoded
    in its place. The output is bounded to the clip's own length
    (probed first, the sharpness gate's own probe), so the
    delivered length is the render's length whatever the spoken
    copy does: a copy that runs short leaves the tail silent, and
    a copy that runs long is cut at the picture's end. An
    unprobeable clip is laid over unbounded rather than refused —
    the length is then the longer stream's, and the save's own
    bookkeeping still records the render's length.

    Returns None (rather than raising) when the lay-over is not
    possible, so the caller can fail the generation honestly rather
    than deliver the model's own voice under a "My voice" pick.
    """
    source = Path(video_path)
    audio = Path(audio_path)
    out_path = Path(out_path)
    if not source.is_file():
        logger.warning(f"replace_audio_track: source {source.name} does not exist.")
        return None
    if not audio.is_file():
        logger.warning(f"replace_audio_track: audio {audio.name} does not exist.")
        return None

    duration = 0.0
    try:
        _rc, probe_out, _probe_err = await run_cmd([
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(source),
        ], timeout=30)
        duration = float((probe_out or "").strip() or 0)
    except Exception:
        duration = 0.0

    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y",
        "-threads", "1",
        "-i", str(source),
        "-i", str(audio),
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-c:v", "copy",
        "-c:a", "aac",
        *(["-t", f"{duration:.3f}"] if duration > 0 else []),
        "-movflags", "+faststart",
        str(out_path),
    ]
    try:
        rc, _stdout, err = await run_cmd(cmd, timeout=180)
    except FileNotFoundError:
        logger.warning("replace_audio_track: ffmpeg is not available on PATH.")
        return None
    except RuntimeError as e:
        logger.warning(f"replace_audio_track timed out: {e}")
        return None

    if rc != 0 or not out_path.exists() or out_path.stat().st_size == 0:
        logger.warning(
            f"replace_audio_track failed for {source.name}: "
            f"{err.strip()[-300:] or 'unknown error'}"
        )
        out_path.unlink(missing_ok=True)
        return None
    return out_path


async def replace_with_audio_replaced(video_path: Path, audio_path: Path) -> Optional[Path]:
    """
    Lay a new audio track over a clip in place, atomically.

    Same shape as replace_with_audio_stripped, for the same reason:
    the canonical path is what gets uploaded, previewed and bridged
    from, so the re-voiced file must REPLACE the render rather than
    sit beside it as a sidecar.

    Returns the canonical path on success, or None if the lay-over
    failed (in which case the original is untouched and still
    usable — and still carrying the model's own voice, which is why
    the caller fails the generation rather than deliver it).
    """
    source = Path(video_path)
    if not source.is_file():
        return None
    temp = source.with_name(f".{source.stem}_revoiced_{uuid.uuid4().hex}{source.suffix}")
    try:
        replaced = await replace_audio_track(source, audio_path, temp)
        if not replaced:
            temp.unlink(missing_ok=True)
            return None
        temp.replace(source)
        return source
    finally:
        temp.unlink(missing_ok=True)
