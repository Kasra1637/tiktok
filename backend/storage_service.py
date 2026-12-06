"""
Cloudflare R2 object storage service for persisting generated videos.

R2 is S3-compatible, so we use boto3 with a custom endpoint URL. Videos are
stored at: {user_id}/{job_id}.mp4 — giving each user their own namespace.

Required environment variables:
    R2_ACCOUNT_ID       — Cloudflare account ID (32-char hex)
    R2_ACCESS_KEY_ID    — R2 API token access key
    R2_SECRET_ACCESS_KEY — R2 API token secret key
    R2_BUCKET_NAME      — Bucket name (e.g. "hookforge-videos")
    R2_PUBLIC_URL       — (Optional) Public storage locator. Playback uses
                          authenticated presigned reads even without a public
                          bucket; the account-endpoint fallback is private.

When R2 is not configured (env vars missing), all functions return None/False
gracefully so the app still works — videos just won't persist across deploys.
"""
import json
import logging
import os
import subprocess
import uuid
from pathlib import Path
from typing import Optional
from urllib.parse import urlsplit

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

logger = logging.getLogger(__name__)


class CloudObjectMissing(Exception):
    """A specific object is absent, as opposed to storage being unusable."""


# Configuration from environment
R2_ACCOUNT_ID = os.environ.get("R2_ACCOUNT_ID", "").strip()
R2_ACCESS_KEY_ID = os.environ.get("R2_ACCESS_KEY_ID", "").strip()
R2_SECRET_ACCESS_KEY = os.environ.get("R2_SECRET_ACCESS_KEY", "").strip()
R2_BUCKET_NAME = os.environ.get("R2_BUCKET_NAME", "").strip()
R2_PUBLIC_URL = os.environ.get("R2_PUBLIC_URL", "").strip().rstrip("/")


def is_configured() -> bool:
    """Check whether R2 credentials are available."""
    return bool(R2_ACCOUNT_ID and R2_ACCESS_KEY_ID and R2_SECRET_ACCESS_KEY and R2_BUCKET_NAME)


def _get_client():
    """Create a boto3 S3 client configured for Cloudflare R2."""
    if not is_configured():
        return None
    return boto3.client(
        "s3",
        endpoint_url=f"https://{R2_ACCOUNT_ID}.r2.cloudflarestorage.com",
        aws_access_key_id=R2_ACCESS_KEY_ID,
        aws_secret_access_key=R2_SECRET_ACCESS_KEY,
        config=Config(
            signature_version="s3v4",
            connect_timeout=10,
            read_timeout=30,
            retries={"max_attempts": 2, "mode": "standard"},
        ),
        region_name="auto",
    )


def _object_key(user_id: str, job_id: str) -> str:
    """Build the R2 object key: {user_id}/{job_id}.mp4"""
    return f"{user_id}/{job_id}.mp4"


def public_url(user_id: str, job_id: str) -> str:
    """Build a stable storage locator; private locators require signed reads."""
    key = _object_key(user_id, job_id)
    if R2_PUBLIC_URL:
        return f"{R2_PUBLIC_URL}/{key}"
    # This is a private S3 locator, NOT a public playback URL. Browser reads
    # must use signed app playback or signed_read_url(), never this raw URL.
    return f"https://{R2_ACCOUNT_ID}.r2.cloudflarestorage.com/{R2_BUCKET_NAME}/{key}"


def upload_video(user_id: str, job_id: str, video_path: Path) -> Optional[str]:
    """
    Upload a video file to R2.

    Args:
        user_id: The authenticated user's ID (namespace prefix).
        job_id: The video generation job ID (unique filename).
        video_path: Local path to the .mp4 file.

    Returns:
        A stable storage locator (not necessarily publicly readable), or None
        if upload failed or R2 is not configured.
    """
    if not is_configured():
        logger.debug("R2 not configured — skipping video upload")
        return None

    if not video_path or not video_path.exists():
        logger.warning(f"Cannot upload to R2: video file does not exist: {video_path}")
        return None

    client = _get_client()
    if not client:
        return None

    key = _object_key(user_id, job_id)
    try:
        client.upload_file(
            str(video_path),
            R2_BUCKET_NAME,
            key,
            ExtraArgs={
                "ContentType": video_content_type(video_path) or "video/mp4",
                "CacheControl": "public, max-age=31536000, immutable",
            },
        )
        url = public_url(user_id, job_id)
        logger.info(f"Uploaded video to R2: {key} ({video_path.stat().st_size} bytes)")
        return url
    except ClientError as e:
        logger.error(f"R2 upload failed for {key}: {e}")
        return None
    except Exception as e:
        logger.error(f"Unexpected error uploading to R2 {key}: {e}")
        return None


def _poster_key(user_id: str, job_id: str) -> str:
    """Build the R2 object key for a poster: {user_id}/{job_id}.jpg"""
    return f"{user_id}/{job_id}.jpg"


def upload_poster(user_id: str, job_id: str, poster_path: Path) -> bool:
    """
    Upload a poster JPEG to R2 for durability across deploys.

    Returns True on success, False otherwise. Never raises for service
    errors: the local poster still serves History on this instance.
    """
    if not is_configured():
        return False
    try:
        if not poster_path or not Path(poster_path).is_file():
            return False
    except OSError:
        return False
    client = _get_client()
    if not client:
        return False
    key = _poster_key(user_id, job_id)
    try:
        client.upload_file(
            str(poster_path),
            R2_BUCKET_NAME,
            key,
            ExtraArgs={
                "ContentType": "image/jpeg",
                "CacheControl": "public, max-age=31536000, immutable",
            },
        )
        logger.info(f"Uploaded poster to R2: {key}")
        return True
    except ClientError as e:
        logger.error(f"R2 poster upload failed for {key}: {e}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error uploading poster to R2 {key}: {e}")
        return False


def download_poster(user_id: str, job_id: str, target: Path) -> bool:
    """Download a poster from R2 to `target`. Validates it is a JPEG."""
    client = _get_client()
    if client is None:
        return False
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(f".{target.name}.{uuid.uuid4().hex}.poster")
    try:
        client.download_file(R2_BUCKET_NAME, _poster_key(user_id, job_id), str(temp))
        try:
            if not temp.is_file() or temp.stat().st_size < 512:
                return False
            with temp.open("rb") as fh:
                head = fh.read(2)
            if head != b"\xff\xd8":
                return False
        except OSError:
            return False
        temp.replace(target)
        return True
    except ClientError as error:
        if _missing_object(error):
            return False
        raise
    finally:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass


def delete_poster(user_id: str, job_id: str) -> bool:
    """Delete a poster from R2. True if deleted or absent, False on error."""
    if not is_configured():
        return False
    client = _get_client()
    if not client:
        return False
    key = _poster_key(user_id, job_id)
    try:
        client.delete_object(Bucket=R2_BUCKET_NAME, Key=key)
        return True
    except ClientError as e:
        logger.error(f"R2 poster delete failed for {key}: {e}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error deleting poster from R2 {key}: {e}")
        return False


def _presenter_key(user_id: str, job_id: str) -> str:
    """Build the R2 object key for a retained raw presenter clip:
    {user_id}/{job_id}.presenter.mp4 — the backdrop adjust's raw
    material, kept beside the finished composite it was cut from."""
    return f"{user_id}/{job_id}.presenter.mp4"


def _candidate_key(user_id: str, job_id: str) -> str:
    """Build the R2 object key for a backdrop adjust preview:
    {user_id}/{job_id}.backdrop-candidate.mp4 — the combined video
    the founder is shown before locking it in over the standing one."""
    return f"{user_id}/{job_id}.backdrop-candidate.mp4"


def _upload_sibling_video(user_id: str, key: str, video_path: Path) -> bool:
    """Upload one sibling video object. True on success; never
    raises for service errors — the local copy still serves."""
    if not is_configured():
        return False
    try:
        if not video_path or not Path(video_path).is_file():
            return False
    except OSError:
        return False
    client = _get_client()
    if not client:
        return False
    try:
        client.upload_file(
            str(video_path),
            R2_BUCKET_NAME,
            key,
            ExtraArgs={
                "ContentType": video_content_type(video_path) or "video/mp4",
                "CacheControl": "public, max-age=31536000, immutable",
            },
        )
        logger.info(f"Uploaded sibling video to R2: {key}")
        return True
    except ClientError as e:
        logger.error(f"R2 sibling upload failed for {key}: {e}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error uploading sibling to R2 {key}: {e}")
        return False


def _download_sibling_video(user_id: str, key: str, target: Path) -> bool:
    """Download a sibling video object to `target`, validated as a
    usable video before it lands (the restore_video discipline)."""
    client = _get_client()
    if client is None:
        return False
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(f".{target.name}.{uuid.uuid4().hex}.restore")
    try:
        client.download_file(R2_BUCKET_NAME, key, str(temp))
        if not is_usable_video(temp):
            return False
        temp.replace(target)
        return True
    except ClientError as error:
        if _missing_object(error):
            return False
        raise
    finally:
        temp.unlink(missing_ok=True)


def _sibling_exists(key: str) -> bool:
    if not is_configured():
        return False
    client = _get_client()
    if not client:
        return False
    try:
        client.head_object(Bucket=R2_BUCKET_NAME, Key=key)
        return True
    except ClientError:
        return False


def _delete_sibling(key: str) -> bool:
    """Delete a sibling object. True if deleted or absent."""
    if not is_configured():
        return False
    client = _get_client()
    if not client:
        return False
    try:
        client.delete_object(Bucket=R2_BUCKET_NAME, Key=key)
        return True
    except ClientError as e:
        logger.error(f"R2 sibling delete failed for {key}: {e}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error deleting sibling from R2 {key}: {e}")
        return False


def upload_presenter(user_id: str, job_id: str, video_path: Path) -> bool:
    """Upload the retained raw presenter clip for the backdrop adjust."""
    return _upload_sibling_video(user_id, _presenter_key(user_id, job_id), video_path)


def download_presenter(user_id: str, job_id: str, target: Path) -> bool:
    """Restore the retained raw presenter clip to `target`."""
    return _download_sibling_video(user_id, _presenter_key(user_id, job_id), target)


def presenter_exists(user_id: str, job_id: str) -> bool:
    """Check whether a retained raw presenter clip exists in R2."""
    return _sibling_exists(_presenter_key(user_id, job_id))


def delete_presenter(user_id: str, job_id: str) -> bool:
    """Delete the retained raw presenter clip from R2."""
    return _delete_sibling(_presenter_key(user_id, job_id))


def upload_candidate(user_id: str, job_id: str, video_path: Path) -> bool:
    """Upload a backdrop adjust preview candidate."""
    return _upload_sibling_video(user_id, _candidate_key(user_id, job_id), video_path)


def download_candidate(user_id: str, job_id: str, target: Path) -> bool:
    """Restore a backdrop adjust preview candidate to `target`."""
    return _download_sibling_video(user_id, _candidate_key(user_id, job_id), target)


def candidate_exists(user_id: str, job_id: str) -> bool:
    """Check whether a backdrop adjust preview candidate exists in R2."""
    return _sibling_exists(_candidate_key(user_id, job_id))


def delete_candidate(user_id: str, job_id: str) -> bool:
    """Delete a backdrop adjust preview candidate from R2."""
    return _delete_sibling(_candidate_key(user_id, job_id))


def _asset_key(user_id: str, asset_id: str) -> str:
    """Build the R2 object key for a library asset: {user_id}/assets/{asset_id}"""
    return f"{user_id}/assets/{asset_id}"


_ASSET_CONTENT_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}


def _looks_like_image(head: bytes) -> bool:
    """PNG / JPEG / WEBP / GIF magic bytes — the formats the library accepts."""
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return True
    if head.startswith(b"\xff\xd8\xff"):
        return True
    if head.startswith(b"GIF87a") or head.startswith(b"GIF89a"):
        return True
    return head.startswith(b"RIFF") and head[8:12] == b"WEBP"


def _looks_like_video(head: bytes) -> bool:
    """Magic bytes of the video containers the library accepts for a screen
    recording: the ISO-BMFF family (.mp4/.mov) carries an `ftyp` box after
    its 4-byte size, and WebM opens with the EBML header."""
    if len(head) >= 8 and head[4:8] == b"ftyp":
        return True
    return head.startswith(b"\x1a\x45\xdf\xa3")


def upload_asset(user_id: str, asset_id: str, source_path: Path) -> bool:
    """
    Upload a library asset to R2 so it survives deploys.

    A Cloud Run container gets a fresh disk on every deploy, so a photograph
    kept only locally is gone the next morning — and the library, the attach
    step, and generation all read that file. Returns True on success, False
    otherwise, never raising: the local copy still serves this instance.
    """
    if not is_configured():
        return False
    try:
        if not source_path or not Path(source_path).is_file():
            return False
    except OSError:
        return False
    client = _get_client()
    if not client:
        return False
    key = _asset_key(user_id, asset_id)
    suffix = Path(source_path).suffix.lower()
    try:
        client.upload_file(
            str(source_path),
            R2_BUCKET_NAME,
            key,
            ExtraArgs={
                "ContentType": _ASSET_CONTENT_TYPES.get(suffix, "application/octet-stream"),
                "CacheControl": "private, max-age=31536000, immutable",
            },
        )
        logger.info(f"Uploaded asset to R2: {key}")
        return True
    except ClientError as e:
        logger.error(f"R2 asset upload failed for {key}: {e}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error uploading asset to R2 {key}: {e}")
        return False


def download_asset(user_id: str, asset_id: str, target: Path) -> bool:
    """
    Download a library asset from R2 to `target`.

    The object is validated as one of the formats the library accepts —
    an image for a photograph or screenshot, a video container for a
    screen recording — before it is installed, so a truncated or wrong
    object can never take the place of the founder's file. The video
    half matters: this check once knew images only, so every recording's
    restore was refused and its route answered "Asset not found" while
    photographs served.
    """
    client = _get_client()
    if client is None:
        return False
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(f".{target.name}.{uuid.uuid4().hex}.asset")
    try:
        client.download_file(R2_BUCKET_NAME, _asset_key(user_id, asset_id), str(temp))
        try:
            if not temp.is_file() or temp.stat().st_size < 64:
                return False
            with temp.open("rb") as fh:
                head = fh.read(12)
            if not (_looks_like_image(head) or _looks_like_video(head)):
                return False
        except OSError:
            return False
        temp.replace(target)
        return True
    except ClientError as error:
        if _missing_object(error):
            return False
        raise
    finally:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass


def _asset_poster_key(user_id: str, asset_id: str) -> str:
    """Build the R2 object key for a library asset's poster: {user_id}/assets/{asset_id}.poster.jpg"""
    return f"{user_id}/assets/{asset_id}.poster.jpg"


def upload_asset_poster(user_id: str, asset_id: str, poster_path: Path) -> bool:
    """
    Upload a library asset's poster JPEG to R2 for durability across deploys.

    The poster is a frame of the founder's own clip, so it rides the
    asset's namespace and the asset's private cache treatment, not the
    generation posters' public one. Returns True on success, False
    otherwise. Never raises for service errors: the local poster still
    serves this instance.
    """
    if not is_configured():
        return False
    try:
        if not poster_path or not Path(poster_path).is_file():
            return False
    except OSError:
        return False
    client = _get_client()
    if not client:
        return False
    key = _asset_poster_key(user_id, asset_id)
    try:
        client.upload_file(
            str(poster_path),
            R2_BUCKET_NAME,
            key,
            ExtraArgs={
                "ContentType": "image/jpeg",
                "CacheControl": "private, max-age=31536000, immutable",
            },
        )
        logger.info(f"Uploaded asset poster to R2: {key}")
        return True
    except ClientError as e:
        logger.error(f"R2 asset poster upload failed for {key}: {e}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error uploading asset poster to R2 {key}: {e}")
        return False


def download_asset_poster(user_id: str, asset_id: str, target: Path) -> bool:
    """Download a library asset's poster from R2 to `target`. Validates it is a JPEG."""
    client = _get_client()
    if client is None:
        return False
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(f".{target.name}.{uuid.uuid4().hex}.poster")
    try:
        client.download_file(R2_BUCKET_NAME, _asset_poster_key(user_id, asset_id), str(temp))
        try:
            if not temp.is_file() or temp.stat().st_size < 512:
                return False
            with temp.open("rb") as fh:
                head = fh.read(2)
            if head != b"\xff\xd8":
                return False
        except OSError:
            return False
        temp.replace(target)
        return True
    except ClientError as error:
        if _missing_object(error):
            return False
        raise
    finally:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass


def delete_asset_poster(user_id: str, asset_id: str) -> bool:
    """Delete a library asset's poster from R2. True if deleted or absent, False on error."""
    if not is_configured():
        return False
    client = _get_client()
    if not client:
        return False
    key = _asset_poster_key(user_id, asset_id)
    try:
        client.delete_object(Bucket=R2_BUCKET_NAME, Key=key)
        return True
    except ClientError as e:
        logger.error(f"R2 asset poster delete failed for {key}: {e}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error deleting asset poster from R2 {key}: {e}")
        return False


def delete_asset(user_id: str, asset_id: str) -> bool:
    """Delete a library asset from R2. True if deleted or absent, False on error."""
    if not is_configured():
        return False
    client = _get_client()
    if not client:
        return False
    key = _asset_key(user_id, asset_id)
    try:
        client.delete_object(Bucket=R2_BUCKET_NAME, Key=key)
        return True
    except ClientError as e:
        logger.error(f"R2 asset delete failed for {key}: {e}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error deleting asset from R2 {key}: {e}")
        return False


def is_managed_url(value: str) -> bool:
    """Recognize our stable cloud locators, including the private S3 endpoint."""
    try:
        parsed = urlsplit(value)
        if (parsed.hostname or "").endswith(".r2.cloudflarestorage.com"):
            return True
        if R2_PUBLIC_URL:
            base = urlsplit(R2_PUBLIC_URL)
            return parsed.netloc == base.netloc and parsed.path.startswith(base.path.rstrip("/") + "/")
    except ValueError:
        pass
    return False


def video_content_type(path: Path) -> Optional[str]:
    """Identify the container, including legacy WebM files named .mp4."""
    try:
        with Path(path).open("rb") as stream:
            head = stream.read(16)
        if head.startswith(b"\x1a\x45\xdf\xa3"):
            return "video/webm"
        if head[4:8] == b"ftyp":
            return "video/mp4"
    except OSError:
        pass
    return None


def mp4_has_moov(path: Path) -> bool:
    """
    Whether a file carries a top-level `moov` atom, found by walking the box
    chain rather than probing fixed windows.

    Why not a head/tail probe: `moov` is the sample index every player seeks
    through, and for a non-fragmented file the provider writes it LAST. The
    four bytes spelling "moov" are the first four bytes *of that atom*, so for a
    real render -- whose index runs to tens of kilobytes of sample tables -- the
    tag sits well before the last 4KB of the file. A tail probe therefore cannot
    see it, and every finished render was being rejected as "truncated" while
    being perfectly playable. One of those renders, with a 9KB index, is the
    reproduction in the tests for this function.

    Walking by declared size reads 8 bytes per box regardless of file size, so
    this stays cheap on a 50MB clip.

    Handles the three awkward forms the format allows: a 64-bit size (the 32-bit
    field reads 1 and the real length follows in 8 bytes), a size of 0 meaning
    "extends to end of file", and a truncated or nonsensical size, which stops
    the walk rather than trusting it.
    """
    try:
        size = Path(path).stat().st_size
    except OSError:
        return False
    if size < 8:
        return False

    offset = 0
    try:
        with Path(path).open("rb") as stream:
            while offset + 8 <= size:
                stream.seek(offset)
                header = stream.read(8)
                if len(header) < 8:
                    return False
                box_size = int.from_bytes(header[0:4], "big")
                box_type = header[4:8]
                if box_type == b"moov":
                    return True
                header_len = 8
                if box_size == 1:
                    if offset + 16 > size:
                        return False
                    extended = stream.read(8)
                    if len(extended) < 8:
                        return False
                    box_size = int.from_bytes(extended, "big")
                    header_len = 16
                elif box_size == 0:
                    box_size = size - offset
                if box_size < header_len:
                    # A box cannot be smaller than its own header. Trusting it
                    # here would let offset go backwards or stand still and spin.
                    return False
                offset += box_size
    except OSError:
        return False
    return False


def _probe_decodable_video_packets(path: Path) -> Optional[bool]:
    """
    Whether ffprobe counts decodable video packets, or None if it cannot say.

    None is a real answer and means "no opinion": ffprobe missing, not
    executable, or timed out. Callers decide what an unknown is worth, because
    the two containers do not treat it the same way (see is_usable_video).
    """
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-count_packets", "-show_entries", "stream=nb_read_packets",
             "-of", "json", str(path)],
            capture_output=True, text=True, timeout=30,
        )
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    try:
        streams = json.loads(result.stdout or "{}").get("streams", [])
    except ValueError:
        return None
    if result.returncode != 0 or not streams:
        return False
    try:
        return int(streams[0].get("nb_read_packets") or 0) > 0
    except (TypeError, ValueError):
        return None


def is_usable_video(path: Path) -> bool:
    """Reject incomplete containers without relying on a filename suffix."""
    kind = video_content_type(path)
    if kind == "video/mp4":
        # Two independent questions, and both have to pass.
        #
        # Structural: is the index actually there? Found by walking the boxes,
        # because no fixed window can see a large index at the end of a file.
        #
        # Depth: does it contain media a player can decode? A box walk proves a
        # file is a well-formed MP4, not that it still has its samples -- and
        # that gap is the one this check historically described as covered.
        #
        # An unknown from ffprobe does NOT reject here, and the asymmetry with
        # WebM below is deliberate. MP4 has a real structural check standing
        # behind the probe, so a missing binary loses depth and keeps the file.
        # WebM has no equivalent -- MediaRecorder output can carry no duration
        # header at all -- so there the probe is the only evidence and an
        # unknown has to fail closed. Making ffprobe's absence able to discard a
        # finished, paid render would be a worse bug than the one being fixed.
        if not mp4_has_moov(path):
            return False
        return _probe_decodable_video_packets(path) is not False
    if kind == "video/webm":
        # MediaRecorder WebM can have no duration header. Decodable video
        # packets, rather than a duration or an EBML header alone, prove reuse
        # is safe. ffprobe is already required by this app's video pipeline.
        return _probe_decodable_video_packets(path) is True
    return False


def _missing_object(error: ClientError) -> bool:
    return str(error.response.get("Error", {}).get("Code")) in (
        "404", "NoSuchKey", "NotFound",
    )


def signed_read_url(user_id: str, job_id: str, ttl_seconds: int = 900) -> Optional[str]:
    """Authorize a bounded browser read of this owner's exact private object.

    A small ranged read both confirms existence and detects old WebM objects
    incorrectly uploaded with MP4 metadata. No whole-video buffering is needed.
    Service failures propagate; only a missing object/unconfigured store is None.
    """
    client = _get_client()
    if client is None:
        return None
    key = _object_key(user_id, job_id)
    try:
        response = client.get_object(Bucket=R2_BUCKET_NAME, Key=key, Range="bytes=0-15")
    except ClientError as error:
        if _missing_object(error):
            return None
        raise
    body = response["Body"]
    try:
        head = body.read(16)
    finally:
        body.close()
    content_type = "video/webm" if head.startswith(b"\x1a\x45\xdf\xa3") else "video/mp4"
    return client.generate_presigned_url(
        "get_object",
        Params={"Bucket": R2_BUCKET_NAME, "Key": key,
                "ResponseContentType": content_type},
        ExpiresIn=max(60, min(int(ttl_seconds), 3600)),
    )


def open_video_for_download(user_id: str, job_id: str):
    """
    Open the owner's clip for streaming, returning (total_bytes, open_body).

    Distinct from signed_read_url: that hands the browser a presigned URL to
    fetch directly, which is right for playback but not for a download -- the
    `download` attribute is ignored cross-origin, so the save has to originate
    same-origin and the bytes have to pass through the app.

    Probes with a one-byte ranged GET first so a missing object raises here,
    before the response is committed and the browser has started a save it
    cannot complete. Returns None when storage is unconfigured; raises
    CloudObjectMissing when the object is genuinely absent. Service errors
    propagate -- they are not "missing", and swallowing them here would report a
    reachable file as gone.
    """
    client = _get_client()
    if client is None:
        return None
    key = _object_key(user_id, job_id)
    try:
        head = client.get_object(Bucket=R2_BUCKET_NAME, Key=key, Range="bytes=0-0")
    except ClientError as error:
        if _missing_object(error):
            raise CloudObjectMissing(key) from error
        raise
    try:
        total = int(head["ContentRange"].rsplit("/", 1)[-1])
    except (KeyError, IndexError, ValueError) as error:
        head["Body"].close()
        raise CloudObjectMissing(key) from error
    head["Body"].close()

    body = client.get_object(Bucket=R2_BUCKET_NAME, Key=key)["Body"]
    return total, body


def cloud_video_head(user_id: str, job_id: str):
    """
    Total bytes and content type of the owner's clip, via HEAD.

    Returns (total_bytes, content_type), or None when storage is
    unconfigured. Raises CloudObjectMissing when the object is genuinely
    absent; service errors propagate -- they are not "missing".
    """
    client = _get_client()
    if client is None:
        return None
    key = _object_key(user_id, job_id)
    try:
        head = client.head_object(Bucket=R2_BUCKET_NAME, Key=key)
    except ClientError as error:
        if _missing_object(error):
            raise CloudObjectMissing(key) from error
        raise
    try:
        total = int(head.get("ContentLength") or 0)
    except (TypeError, ValueError) as error:
        raise CloudObjectMissing(key) from error
    return total, head.get("ContentType") or "video/mp4"


def open_cloud_range(user_id: str, job_id: str, start: int, end: int):
    """
    Open bytes[start..end] of the owner's clip for streaming.

    The caller clamps the span first -- it knows the total from
    cloud_video_head -- so S3 answers the exact span. Returns the open body,
    or None when storage is unconfigured. Raises CloudObjectMissing when the
    object is genuinely absent; service errors propagate.
    """
    client = _get_client()
    if client is None:
        return None
    key = _object_key(user_id, job_id)
    try:
        return client.get_object(
            Bucket=R2_BUCKET_NAME, Key=key, Range=f"bytes={start}-{end}"
        )["Body"]
    except ClientError as error:
        if _missing_object(error):
            raise CloudObjectMissing(key) from error
        raise


def restore_video(user_id: str, job_id: str, target: Path) -> tuple:
    """Restore exact stored bytes atomically, never destroying a surviving file."""
    client = _get_client()
    if client is None:
        return None, "Cloud storage is not configured."
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(f".{target.name}.{uuid.uuid4().hex}.restore")
    try:
        client.download_file(R2_BUCKET_NAME, _object_key(user_id, job_id), str(temp))
        if not is_usable_video(temp):
            return None, "The cloud copy is not a complete playable video."
        temp.replace(target)
        return target, None
    except ClientError as error:
        if _missing_object(error):
            return None, "Cloud copy not found."
        raise
    finally:
        temp.unlink(missing_ok=True)


def delete_video(user_id: str, job_id: str) -> bool:
    """
    Delete a video from R2.

    Returns True if deleted (or didn't exist), False on error.
    """
    if not is_configured():
        return False

    client = _get_client()
    if not client:
        return False

    key = _object_key(user_id, job_id)
    try:
        client.delete_object(Bucket=R2_BUCKET_NAME, Key=key)
        logger.info(f"Deleted video from R2: {key}")
        return True
    except ClientError as e:
        logger.error(f"R2 delete failed for {key}: {e}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error deleting from R2 {key}: {e}")
        return False


def video_exists(user_id: str, job_id: str) -> bool:
    """Check whether a video exists in R2."""
    if not is_configured():
        return False

    client = _get_client()
    if not client:
        return False

    key = _object_key(user_id, job_id)
    try:
        client.head_object(Bucket=R2_BUCKET_NAME, Key=key)
        return True
    except ClientError:
        return False
