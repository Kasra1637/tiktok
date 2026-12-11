"""The backdrop composite keeps the presenter source's own shape
(Bundle E, audit finding 10).

The seat (presenter_box) is height-led: its width follows the
source's aspect until the canvas's width caps it. For a vertical
source the cap never binds, so the seat is the source's shape
exactly. For a WIDE source — a 16:9 return — the cap binds: the
seat came out 1080x960 for a 1920x1080 source, and the layer fit
then treated that seat as a mould: the no-extent path returned it
whole, and the extent path clamped the layer's width and height
independently into it. The presenter was resized into the seat's
shape — a severe horizontal squash — and no geometry test ever
saw it, because every one of them used a vertical source.

The fix these pins hold: the layer is fitted by ONE scale — the
smaller of the seat's height-led and width-led scales — so the
layer always keeps the source's aspect and the seat is a ceiling,
not a mould. The standing rules stand: the seat itself never
moves (50% at the medium size), the layer anchors to the seat's
bottom and to its position side, and a vertical source composites
exactly where it always did.
"""

import shutil
import sys
from pathlib import Path

import numpy as np
import pytest

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import matting
import overlays

FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")
needs_ffmpeg = pytest.mark.skipif(
    not (FFMPEG and FFPROBE), reason="ffmpeg/ffprobe not on PATH")


def _cv2_available():
    try:
        import cv2  # noqa: F401
        return True
    except ImportError:
        return False


needs_cv2 = pytest.mark.skipif(
    not _cv2_available(), reason="opencv not available")

CANVAS_W = overlays.CANVAS_WIDTH
CANVAS_H = overlays.CANVAS_HEIGHT


def _aspect(w, h):
    return w / float(h)


class TestWideSourceKeepsItsShape:
    def test_the_medium_seat_fits_a_16_9_source_by_its_width(self):
        box = overlays.presenter_box("medium", "bottom_right", 1920, 1080)
        # The seat itself is unchanged: height-led, width capped
        # at the canvas — the ceiling the layer must fit inside.
        assert box[1] == round(CANVAS_H * 0.50)
        assert box[0] == CANVAS_W
        layer_w, layer_h, x, y = overlays._presenter_layer(
            box, "bottom_right", 1920, 1080, None)
        # One scale on both axes: the layer is the source's shape.
        assert abs(_aspect(layer_w, layer_h) - 16 / 9) < 0.01, (
            f"the layer came out {layer_w}x{layer_h} — the source "
            "is 16:9 and the layer must keep that shape")
        # Fitted by the width: full canvas width, its own height.
        assert layer_w == CANVAS_W
        assert layer_h == round(1080 * (CANVAS_W / 1920))
        # Inside the seat, on the seat's bottom, at the frame's
        # right edge — the bottom-right lean stands.
        assert layer_w <= box[0] and layer_h <= box[1]
        assert y + layer_h == CANVAS_H
        assert x + layer_w == CANVAS_W
        assert x >= 0 and y >= 0

    @pytest.mark.parametrize("size", ["small", "medium", "large"])
    @pytest.mark.parametrize("position", [
        "bottom_right", "bottom_left", "full_height_right"])
    def test_every_seat_keeps_the_shape(self, size, position):
        box = overlays.presenter_box(size, position, 1920, 1080)
        layer_w, layer_h, x, y = overlays._presenter_layer(
            box, position, 1920, 1080, None)
        assert abs(_aspect(layer_w, layer_h) - 16 / 9) < 0.01, (
            f"{size}/{position}: the layer came out "
            f"{layer_w}x{layer_h} for a 16:9 source")
        assert layer_w <= box[0] and layer_h <= box[1]
        assert 0 <= x and x + layer_w <= CANVAS_W
        assert 0 <= y and y + layer_h <= CANVAS_H
        # The bottom is her ground at every seat.
        assert y + layer_h == CANVAS_H

    def test_a_4_3_source_keeps_its_shape_at_the_large_seat(self):
        box = overlays.presenter_box("large", "bottom_right", 1440, 1080)
        layer_w, layer_h, x, y = overlays._presenter_layer(
            box, "bottom_right", 1440, 1080, None)
        assert abs(_aspect(layer_w, layer_h) - 4 / 3) < 0.01
        assert layer_w <= box[0] and layer_h <= box[1]
        assert y + layer_h == CANVAS_H

    def test_a_wide_source_with_an_extent_keeps_its_shape(self):
        # She stands in the middle of her wide frame; the extent
        # fit may shrink her inside the seat, but the one scale
        # still rules both axes.
        box = overlays.presenter_box("medium", "bottom_right", 1920, 1080)
        extent = (500, 90, 1420, 1080)
        layer_w, layer_h, x, y = overlays._presenter_layer(
            box, "bottom_right", 1920, 1080, extent)
        assert abs(_aspect(layer_w, layer_h) - 16 / 9) < 0.01, (
            f"the extent fit squashed her to {layer_w}x{layer_h}")
        assert layer_w <= box[0] and layer_h <= box[1]
        assert 0 <= x and x + layer_w <= CANVAS_W
        assert y + layer_h == CANVAS_H

    def test_a_vertical_source_composites_exactly_as_today(self):
        # The width cap never binds for a vertical source, so the
        # fitted layer is the seat itself, as it has always been.
        for size in ("small", "medium", "large"):
            for position in ("bottom_right", "bottom_left",
                             "full_height_right"):
                box = overlays.presenter_box(size, position, 720, 1280)
                assert overlays._presenter_layer(
                    box, position, 720, 1280, None) == box


# ---------------------------------------------------------------------------
# The composite itself, on a wide presenter clip
# ---------------------------------------------------------------------------

WIDE_W, WIDE_H = 640, 360
SKIN_BGR = (140.0, 180.0, 230.0)
MAGENTA_BGR = (255.0, 0.0, 255.0)
DEMO_BGR = (60.0, 60.0, 60.0)
# Her block in the source: 320x240 centred — the aspect the
# composite must hand back.
HER_RECT = (160, 60, 480, 300)


def _wide_presenter_frame():
    import cv2
    frame = np.zeros((WIDE_H, WIDE_W, 3), dtype=np.uint8)
    frame[:, :] = MAGENTA_BGR
    cv2.rectangle(frame, (HER_RECT[0], HER_RECT[1]),
                  (HER_RECT[2], HER_RECT[3]), SKIN_BGR, -1)
    return frame


def _write_wide_clip(path: Path, frame, w: int, h: int) -> Path:
    import cv2
    writer = cv2.VideoWriter(
        str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10, (w, h))
    assert writer.isOpened()
    for _ in range(10):
        writer.write(frame)
    writer.release()
    return path


class _KeyMatter:
    """Alpha from the screen's own colour, the deterministic
    stand-in test_backdrop_fit.py stands on."""

    def matte(self, frame_bgr):
        strength = overlays._magenta_strength(frame_bgr)
        return np.clip(1.0 - 1.6 * strength, 0.0, 1.0).astype(np.float32)


@pytest.fixture()
def _stub_matter(monkeypatch):
    monkeypatch.setattr(matting, "FrameMatter", _KeyMatter)


@needs_ffmpeg
@needs_cv2
class TestWideComposite:
    def test_a_wide_presenter_composites_undistorted(
            self, tmp_path, _stub_matter):
        import cv2
        presenter = _write_wide_clip(
            tmp_path / "presenter.mp4", _wide_presenter_frame(),
            WIDE_W, WIDE_H)
        demo_frame = np.zeros((WIDE_H, WIDE_W, 3), dtype=np.uint8)
        demo_frame[:, :] = DEMO_BGR
        demo = _write_wide_clip(
            tmp_path / "demo.mp4", demo_frame, WIDE_W, WIDE_H)

        out, warnings, stats = overlays.composite_over_demo_sync(
            presenter, demo, size="medium", position="bottom_right",
            fit="fill")
        assert out is not None, warnings
        assert overlays.probe_video_dims(out) == (CANVAS_W, CANVAS_H)

        cap = cv2.VideoCapture(str(out))
        ok, frame = cap.read()
        cap.release()
        assert ok and frame is not None
        dist = np.abs(
            frame.astype(np.float32) - np.array(SKIN_BGR)).max(axis=2)
        hers = dist <= 18
        cols = np.where(hers.any(axis=0))[0]
        rows = np.where(hers.any(axis=1))[0]
        assert len(cols) and len(rows), "she never reached the composite"
        out_w = cols.max() - cols.min() + 1
        out_h = rows.max() - rows.min() + 1
        src_aspect = (HER_RECT[2] - HER_RECT[0]) / (HER_RECT[3] - HER_RECT[1])
        assert abs(_aspect(out_w, out_h) - src_aspect) < 0.12 * src_aspect, (
            f"her block came out {out_w}x{out_h} "
            f"(aspect {_aspect(out_w, out_h):.3f}) — in the source "
            f"it stands at aspect {src_aspect:.3f}; the composite "
            "stretched her onto the seat's shape")
