"""Bounded inspection of a native editor export before publishing it."""

import hashlib
import json
import math
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from fastapi import HTTPException

from storage_service import mp4_has_moov, video_content_type


# A decode needs room for ordinary 4K sources but must not allocate from
# arbitrary dimensions declared by uploaded metadata.
_MAX_SIDE = 4096
_TIMEOUT = 15
_INPUT_OPTIONS = [
    "-v", "error", "-max_alloc", str(64 * 1024 * 1024), "-protocol_whitelist", "file",
    "-format_whitelist", "mov,matroska,webm", "-threads", "1",
    "-analyzeduration", "5000000", "-probesize", "4194304",
]
_CODECS = {
    "video/mp4": {"h264", "hevc", "mpeg4", "av1", "vp9"},
    "video/webm": {"vp8", "vp9", "av1"},
}
_INVALID = "That file is not a complete playable video. Export the clip again and retry the save."


@dataclass(frozen=True)
class ExportMedia:
    byte_length: int
    checksum: str
    content_type: str
    codec: str
    width: int
    height: int
    duration: float


def _inspect(binary: str, options: list[str]) -> str:
    # Keep potentially repetitive decoder diagnostics off the Python heap.
    with tempfile.TemporaryFile() as errors:
        try:
            result = subprocess.run(
                [binary, *_INPUT_OPTIONS, *options], stdout=subprocess.PIPE, stderr=errors,
                stdin=subprocess.DEVNULL, text=True, timeout=_TIMEOUT, check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise HTTPException(
                status_code=503,
                detail="The server could not verify the video in time. Keep your download and try saving again.",
            ) from error
        if result.returncode or errors.tell():
            raise HTTPException(status_code=422, detail=_INVALID)
        return result.stdout


def inspect_export(path: Path, max_bytes: int) -> ExportMedia:
    size = path.stat().st_size
    if size > max_bytes:
        raise HTTPException(status_code=413, detail="The video exceeds the 200 MB History save limit.")
    if not size:
        raise HTTPException(status_code=400, detail="That file was empty.")

    content_type = video_content_type(path)
    if content_type not in _CODECS:
        raise HTTPException(status_code=415, detail="Export a playable MP4, MOV or WebM video before saving to History.")
    if content_type == "video/mp4" and not mp4_has_moov(path):
        raise HTTPException(status_code=422, detail=_INVALID)

    raw = _inspect("ffprobe", [
        "-select_streams", "V:0", "-count_packets", "-show_entries",
        "stream=codec_name,width,height,duration,nb_read_packets,nb_frames:format=duration",
        "-of", "json", str(path),
    ])
    try:
        document = json.loads(raw)
        stream = document["streams"][0]
        codec = stream["codec_name"]
        width, height = int(stream["width"]), int(stream["height"])
        duration = float(stream.get("duration") or document["format"]["duration"])
        packets = int(stream["nb_read_packets"])
        frames = stream.get("nb_frames", "N/A")
        missing_packets = frames != "N/A" and packets < int(frames)
    except (IndexError, KeyError, TypeError, ValueError) as error:
        raise HTTPException(status_code=422, detail=_INVALID) from error
    if codec not in _CODECS[content_type] or not (0 < width <= _MAX_SIDE and 0 < height <= _MAX_SIDE):
        raise HTTPException(status_code=415, detail="The video codec or resolution is unsupported. Try an H.264 MP4.")
    if not math.isfinite(duration) or duration <= 0 or packets <= 0 or missing_packets:
        raise HTTPException(status_code=422, detail=_INVALID)

    # A stream header and packet index still do not establish decodability.
    _inspect("ffmpeg", [
        "-xerror", "-i", str(path), "-map", "0:V:0", "-frames:v", "1",
        "-an", "-sn", "-dn", "-f", "null", "-",
    ])
    with path.open("rb") as source:
        checksum = hashlib.file_digest(source, "sha256").hexdigest()
    return ExportMedia(size, checksum, content_type, codec, width, height, duration)
