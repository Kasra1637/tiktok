"""Person matting for the demo backdrop (Dec 2 2026, Kasra's order).

Create's demo-backdrop renders come back against a flat magenta
screen; turning one into a presenter cutout needs a real alpha
matte, not a colour key — a chroma key alone eats hair edges,
fingers and anything near the screen's colour. The matte comes
from Robust Video Matting (MobileNetV3), run locally through
onnxruntime on the model beside YuNet's
(`models/rvm_mobilenetv3_fp32.onnx`, the official v1.0.0 fp32
release; the 15MB binary is never committed — the Dockerfile
fetches and checksum-verifies it into the image at build time,
so it rides the deploy like YuNet's does). RVM is recurrent: each frame's
matte is conditioned on the frames before it, which is what keeps
edges stable across a take instead of flickering frame to frame.

This module owns only the model: session loading, the recurrent
state, and one frame in -> one alpha matte out. The composite that
consumes the mattes lives in overlays.py beside the other ffmpeg
work. A magenta chroma pre-mask may clean the matte's fringe in
the composite; it never stands as the cutout on its own.
"""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)

MODEL_PATH = Path(__file__).resolve().parent / "models" / "rvm_mobilenetv3_fp32.onnx"

_session = None


class MattingError(RuntimeError):
    """The matting model could not run — the composite must refuse,
    never fall back to delivering the uncut clip."""


def _get_session():
    global _session
    if _session is None:
        try:
            import onnxruntime as ort
        except ImportError as exc:  # pragma: no cover - deploy guard
            raise MattingError("onnxruntime is not installed") from exc
        if not MODEL_PATH.exists():
            raise MattingError(f"matting model missing: {MODEL_PATH}")
        _session = ort.InferenceSession(
            str(MODEL_PATH), providers=["CPUExecutionProvider"]
        )
        logger.info("RVM matting session loaded from %s", MODEL_PATH)
    return _session


def downsample_ratio_for(width: int, height: int) -> float:
    """RVM's own guidance: matte at ~512px on the long side.

    The model internally downsamples by this ratio for its
    recurrent reasoning and upsamples the matte back to the
    frame's own size, so the returned alpha is always full-frame.
    """
    longest = max(int(width or 0), int(height or 0), 1)
    return min(1.0, max(0.25, 512.0 / longest))


class FrameMatter:
    """One video's matting run: feed frames in order, get alpha back.

    A fresh instance per clip — the recurrent state belongs to one
    continuous take and must never leak across clips.
    """

    def __init__(self) -> None:
        self._session = _get_session()
        # The export's recurrent inputs accept a [1,1,1,1] zero seed
        # on the first frame and return their true shapes after it.
        seed = np.zeros([1, 1, 1, 1], dtype=np.float32)
        self._rec = [seed, seed, seed, seed]

    def matte(self, frame_bgr: np.ndarray) -> np.ndarray:
        """Alpha matte for one BGR uint8 frame, float32 in [0, 1],
        at the frame's own height x width."""
        height, width = frame_bgr.shape[:2]
        rgb = frame_bgr[:, :, ::-1]  # BGR -> RGB, a view
        src = (
            np.ascontiguousarray(rgb.transpose(2, 0, 1)[None], dtype=np.float32)
            / 255.0
        )
        feed = {
            "src": src,
            "r1i": self._rec[0],
            "r2i": self._rec[1],
            "r3i": self._rec[2],
            "r4i": self._rec[3],
            "downsample_ratio": np.array(
                [downsample_ratio_for(width, height)], dtype=np.float32
            ),
        }
        try:
            _fgr, pha, r1o, r2o, r3o, r4o = self._session.run(None, feed)
        except Exception as exc:
            raise MattingError(f"matting run failed: {exc}") from exc
        self._rec = [r1o, r2o, r3o, r4o]
        return pha[0, 0].astype(np.float32)
