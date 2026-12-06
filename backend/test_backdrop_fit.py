"""The demo backdrop composite's character fit (Dec 5 2026, Kasra's order).

Kasra's first real backdrop render came back with three faults:
her hair sliced in one straight vertical line at the seat's left
edge, her hand partly out of frame, and a reddish fringe around
her hair. The cause, proven against the shipped path: the
composite fitted her whole FRAME into the seat as a rectangle and
never measured the character herself, so wherever she reaches her
frame's edge — the hair mass down its left side, a gesturing
hand — the matte stands at full strength right up to that edge
and the seat's straight edge slices her there, floating over the
demo; and the only edge treatment damped the matte's alpha while
the foreground colour of her edge pixels kept their magenta
blend, which is the fringe.

The fix these pins hold: the composite measures the character's
own extent over the take and fits THAT inside the seat — same
seat, same standing scale whenever she already stands clear of
the seat's edges — and despills the foreground colour at her
edge, so the magenta cast never reaches the demo.

The matter here is a deterministic stand-in keyed on the screen's
own colour: the geometry and the despill under test live in
overlays, and the real model's machinery carries its own pin in
test_demo_backdrop.py. The composite path itself — ffmpeg demo
canvas, the blend loop, the canvas encode — runs for real.
"""

import shutil
import subprocess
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


# The synthetic presenter: 360x640 against flat magenta. Her hair
# mass runs down the LEFT side and reaches the frame's left edge,
# as it did in Kasra's render; a hand disc sits centred almost on
# that edge; a magenta-blended rim stands along the hair's inner
# edge — the render's own edge blend, the fringe's source.
SRC_W, SRC_H = 360, 640
HAIR_BGR = (30.0, 42.0, 66.0)       # dark warm brown
SKIN_BGR = (140.0, 180.0, 230.0)
TOP_BGR = (90.0, 70.0, 40.0)
MAGENTA_BGR = (255.0, 0.0, 255.0)
RIM_BGR = tuple(0.65 * h + 0.35 * m for h, m in zip(HAIR_BGR, MAGENTA_BGR))
DEMO_BGR = (60.0, 60.0, 60.0)       # a plain demo grey, nothing like her or the screen


def _presenter_frame():
    import cv2
    frame = np.zeros((SRC_H, SRC_W, 3), dtype=np.uint8)
    frame[:, :] = MAGENTA_BGR
    # Torso.
    cv2.ellipse(frame, (185, 560), (150, 220), 0, 0, 360, TOP_BGR, -1)
    # Face and neck.
    cv2.rectangle(frame, (160, 250), (210, 340), SKIN_BGR, -1)
    cv2.ellipse(frame, (185, 195), (62, 80), 0, 0, 360, SKIN_BGR, -1)
    # Hair mass around the head, spilling to the left frame edge.
    cv2.ellipse(frame, (170, 185), (95, 108), 0, 0, 360, HAIR_BGR, -1)
    cv2.ellipse(frame, (185, 198), (60, 78), 0, 0, 360, SKIN_BGR, -1)
    cv2.rectangle(frame, (0, 120), (95, 430), HAIR_BGR, -1)
    # The blended rim along the hair's inner (right) edge: hair and
    # screen colour already mixed, as a real render's edge arrives.
    cv2.rectangle(frame, (95, 120), (103, 430), RIM_BGR, -1)
    # Hair strands hanging inside the frame on the right.
    for i, x in enumerate(range(245, 300, 12)):
        cv2.line(frame, (x, 150), (x - 18, 400 + (i % 3) * 25), HAIR_BGR, 5)
    # The hand: a skin disc centred almost on the left edge, so
    # part of it stands past the frame, as a gesturing hand does.
    cv2.line(frame, (120, 470), (14, 430), TOP_BGR, 22)
    cv2.circle(frame, (10, 428), 17, SKIN_BGR, -1)
    return frame


def _write_clip(path: Path, frame) -> Path:
    import cv2
    writer = cv2.VideoWriter(
        str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10, (SRC_W, SRC_H))
    assert writer.isOpened()
    for _ in range(10):
        writer.write(frame)
    writer.release()
    return path


class _KeyMatter:
    """Alpha from the screen's own colour: 1 where the pixel is
    not the screen, 0 on the screen, partial on a blend — the
    shape a real matte takes at her edge, deterministically."""

    def matte(self, frame_bgr):
        strength = overlays._magenta_strength(frame_bgr)
        return np.clip(1.0 - 1.6 * strength, 0.0, 1.0).astype(np.float32)


@pytest.fixture()
def _stub_matter(monkeypatch):
    monkeypatch.setattr(matting, "FrameMatter", _KeyMatter)


def _read_frame(path: Path):
    import cv2
    cap = cv2.VideoCapture(str(path))
    ok, frame = cap.read()
    cap.release()
    assert ok and frame is not None
    return frame


@needs_ffmpeg
@needs_cv2
class TestCompositeCharacterFit:
    def test_the_whole_character_stands_inside_her_seat(
            self, tmp_path, _stub_matter):
        presenter = _write_clip(tmp_path / "presenter.mp4", _presenter_frame())
        demo_frame = np.zeros((SRC_H, SRC_W, 3), dtype=np.uint8)
        demo_frame[:, :] = DEMO_BGR
        demo = _write_clip(tmp_path / "demo.mp4", demo_frame)

        out, warnings, stats = overlays.composite_over_demo_sync(
            presenter, demo, size="medium", position="bottom_right",
            fit="fill")
        assert out is not None, warnings
        assert stats["frames"] > 0
        assert overlays.probe_video_dims(out) == (
            overlays.CANVAS_WIDTH, overlays.CANVAS_HEIGHT)

        frame = _read_frame(out)
        box_w, box_h, box_x, box_y = overlays.presenter_box(
            "medium", "bottom_right", SRC_W, SRC_H)

        def colour_columns(target, tol=18):
            dist = np.abs(frame.astype(np.float32) - np.array(target)).max(axis=2)
            return np.where((dist <= tol).any(axis=0))[0]

        # (a) No straight-edge clip inside her seat: her hair's
        # leftmost stand is inset from the seat's left edge — on
        # the shipped fit it stood exactly ON that edge, sliced.
        hair_cols = colour_columns(HAIR_BGR)
        assert len(hair_cols), "her hair never reached the composite"
        assert hair_cols.min() >= box_x + 6, (
            f"hair sliced at the seat edge: leftmost {hair_cols.min()}, "
            f"seat left {box_x}")

        # (b) The hand survives whole: every hand pixel the source
        # holds reaches the composite (within codec tolerance),
        # inset from the seat's edge like the rest of her.
        src_hand = int((np.abs(
            _presenter_frame().astype(np.float32) - np.array(SKIN_BGR)
        ).max(axis=2) <= 18).sum())
        hand_cols = colour_columns(SKIN_BGR)
        out_hand = int((np.abs(
            frame.astype(np.float32) - np.array(SKIN_BGR)
        ).max(axis=2) <= 18).sum())
        scale = box_h / SRC_H
        assert out_hand >= 0.55 * src_hand * scale * scale, (
            f"the hand lost pixels: {out_hand} out, {src_hand} in source")
        assert hand_cols.min() >= box_x + 6

        # (c) No magenta fringe at her edge: along the hair's
        # boundary band in the composite, almost no pixel may
        # carry the screen's cast (red and blue standing together
        # far above green).
        hair_mask = (np.abs(frame.astype(np.float32) - np.array(HAIR_BGR)
                            ).max(axis=2) <= 18)
        import cv2
        band = cv2.dilate(hair_mask.astype(np.uint8),
                          np.ones((7, 7), np.uint8)) > 0
        band &= ~hair_mask
        edge_px = frame[band].astype(np.float32)
        assert len(edge_px) > 50
        b, g, r = edge_px[:, 0], edge_px[:, 1], edge_px[:, 2]
        excess = np.minimum(r, b) - g
        assert (excess > 45).mean() < 0.05, (
            f"magenta fringe at her edge: {(excess > 45).mean():.2f} "
            "of boundary pixels carry the cast")

        # (d) The demo behind her is unchanged where she does not
        # stand: the canvas's top-left reads as the demo's colour.
        patch = frame[60:160, 60:220].astype(np.float32)
        dist = np.abs(patch - np.array(DEMO_BGR)).max(axis=2)
        assert (dist <= 14).mean() > 0.98


class TestPresenterLayerFit:
    """The pure fit: same seat, same scale whenever she already
    stands clear; the extent pulled inside when she reaches an
    edge."""

    def test_clear_of_the_edges_keeps_todays_placement(self):
        box = overlays.presenter_box("medium", "bottom_right", 720, 1280)
        extent = (90, 60, 660, 1280)  # margins on the slicing sides
        assert overlays._presenter_layer(
            box, "bottom_right", 720, 1280, extent) == box

    def test_no_extent_keeps_todays_placement(self):
        box = overlays.presenter_box("medium", "bottom_right", 720, 1280)
        assert overlays._presenter_layer(
            box, "bottom_right", 720, 1280, None) == box

    def test_hair_on_the_left_edge_pulls_her_inside(self):
        box = overlays.presenter_box("medium", "bottom_right", 720, 1280)
        box_w, box_h, box_x, box_y = box
        extent = (0, 40, 700, 1280)  # hair stands on the frame's left edge
        w, h, x, y = overlays._presenter_layer(
            box, "bottom_right", 720, 1280, extent)
        s = h / 1280
        # Her extent's left lands inset from the seat's left edge,
        # and her bottom stays on the seat's bottom as today.
        assert x + extent[0] * s >= box_x + overlays.CHARACTER_FIT_INSET - 1
        assert y + h == box_y + box_h
        assert w <= box_w and h <= box_h

    def test_hair_on_the_top_edge_pulls_her_inside(self):
        box = overlays.presenter_box("medium", "bottom_right", 720, 1280)
        box_w, box_h, box_x, box_y = box
        extent = (60, 0, 700, 1280)  # hair stands on the frame's top edge
        w, h, x, y = overlays._presenter_layer(
            box, "bottom_right", 720, 1280, extent)
        s = h / 1280
        assert y + extent[1] * s >= box_y + overlays.CHARACTER_FIT_INSET - 1


class TestDespill:
    def test_the_screens_cast_comes_off_edge_pixels(self):
        frame = np.zeros((1, 4, 3), dtype=np.uint8)
        frame[0, 0] = MAGENTA_BGR                       # the screen itself
        frame[0, 1] = RIM_BGR                           # hair/screen blend
        frame[0, 2] = SKIN_BGR                          # skin: untouched
        frame[0, 3] = HAIR_BGR                          # hair: untouched
        strength = overlays._magenta_strength(frame)
        alpha = np.array([[0.0, 0.7, 1.0, 1.0]], dtype=np.float32)
        out = overlays._despill_foreground(
            frame, strength, alpha).astype(np.float32)
        # The blend pixel's magenta excess is at most half of what
        # it carried in.
        b, g, r = out[0, 1]
        before = min(RIM_BGR[2], RIM_BGR[0]) - RIM_BGR[1]
        assert min(r, b) - g < 0.5 * before
        # Skin and hair (solidly hers, alpha 1) keep their colour.
        assert np.abs(out[0, 2] - np.array(SKIN_BGR)).max() <= 2
        assert np.abs(out[0, 3] - np.array(HAIR_BGR)).max() <= 2
