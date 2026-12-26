"""Synthetic clips for native export tests."""

from functools import lru_cache
from pathlib import Path
import subprocess
import tempfile


@lru_cache(maxsize=2)
def sample_export(container="mp4"):
    codec = {"mp4": "libx264", "webm": "libvpx-vp9"}[container]
    with tempfile.TemporaryDirectory() as directory:
        clip = Path(directory) / f"fixture.{container}"
        subprocess.run([
            "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=navy:s=64x64:r=10:d=0.5",
            "-c:v", codec, "-threads", "1", "-pix_fmt", "yuv420p", str(clip),
        ], check=True, timeout=20)
        return clip.read_bytes()
