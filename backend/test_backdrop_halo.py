"""The demo backdrop composite's head crop + red halo (Dec 6 2026,
Kasra's order).

Kasra's finished backdrop video — made AFTER the Dec 5 fit and
despill round — still showed the presenter cut off at the head
and a reddish fringe around her head. Proven against the shipped
path, the two faults are:

1. THE FRINGE. The despill gated its pull on the magenta
   strength's brightness factor, which collapses on dark pixels:
   the rim pixels around her head (her colour already blended
   with the screen's) carry a heavy magenta excess (measured mean
   82 on the real-matte fixture) while their gated strength reads
   ~0.1–0.19, so the pull removed only a third to a half of the
   cast on exactly the dark hair blends that ring her head. And
   the layer resize ran the foreground colour and the alpha
   through separate filters, un-premultiplied: raw screen colour
   from the pixels the matte leaves empty averaged into her edge
   colours at the resize, re-mixing the cast after the despill
   had cleaned it.

2. THE CROP. The character extent measure reads her top tens of
   pixels low — its person threshold and mass floor cannot see
   the narrow top of the hair mass or the fine strands above it —
   so when her hair nears her frame's top without touching a side
   edge, the fit's headroom protection never engages and her hair
   lands flush on the seat's straight top edge, sliced there.

The matter here is the same deterministic colour-keyed stand-in
test_backdrop_fit.py uses; the geometry, despill and resize under
test live in overlays. The composite path itself runs for real.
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

needs_matting_model = pytest.mark.skipif(
    not matting.MODEL_PATH.exists(),
    reason="the production matting model is not on this machine")
PORTRAIT = BACKEND_DIR / "storage" / "samples" / "test_portrait.jpg"
needs_portrait = pytest.mark.skipif(
    not PORTRAIT.exists(), reason="the sample portrait is not in the tree")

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

HAIR_BGR = (30.0, 42.0, 66.0)
SKIN_BGR = (140.0, 180.0, 230.0)
TOP_BGR = (90.0, 70.0, 40.0)
MAGENTA_BGR = (255.0, 0.0, 255.0)
DEMO_BGR = (60.0, 60.0, 60.0)


def _blend(colour, frac_magenta):
    return tuple(
        (1.0 - frac_magenta) * c + frac_magenta * m
        for c, m in zip(colour, MAGENTA_BGR))


class _KeyMatter:
    """Alpha from the screen's own colour, as in test_backdrop_fit."""

    def matte(self, frame_bgr):
        strength = overlays._magenta_strength(frame_bgr)
        return np.clip(1.0 - 1.6 * strength, 0.0, 1.0).astype(np.float32)


@pytest.fixture()
def _stub_matter(monkeypatch):
    monkeypatch.setattr(matting, "FrameMatter", _KeyMatter)


def _excess(pixel_bgr):
    b, g, r = (float(pixel_bgr[0]), float(pixel_bgr[1]), float(pixel_bgr[2]))
    return min(r, b) - g


class TestDespillOnDarkBlends:
    """The despill's pull must reach the cast on DARK edge pixels:
    her hair blended with a quarter of the screen is the rim that
    rings her head, and its brightness is low."""

    def test_a_quarter_screen_blend_of_dark_hair_is_despilled(self):
        frame = np.zeros((1, 3, 3), dtype=np.uint8)
        frame[0, 0] = _blend(HAIR_BGR, 0.25)   # the dark rim pixel
        frame[0, 1] = _blend(HAIR_BGR, 0.50)   # a heavier blend
        frame[0, 2] = SKIN_BGR                 # skin: never the screen's cast
        alpha = np.array([[0.7, 0.45, 1.0]], dtype=np.float32)
        out = overlays._despill_foreground(frame, alpha).astype(np.float32)
        for col in (0, 1):
            before = _excess(frame[0, col])
            assert before > 30, "the fixture's blend carries no cast to remove"
            assert _excess(out[0, col]) <= 0.25 * before, (
                f"the cast survives on a dark blend: "
                f"{_excess(out[0, col]):.1f} of {before:.1f} left")
        assert np.abs(out[0, 2] - np.array(SKIN_BGR)).max() <= 2


# ----------------------------------------------------------------
# The extent measure in Kasra's framing: her hair mass nearly on
# her frame's top edge, fine strands fanning to the very top, and
# clear of the frame's side edges — the case where the fit's
# headroom protection is the only thing between her hair and the
# seat's straight top edge.

SRC_W, SRC_H = 768, 1344
MASS_TOP = 10


def _top_hair_frame():
    import cv2
    s = 3  # supersampled so every edge is a natural blend
    f = np.zeros((SRC_H * s, SRC_W * s, 3), dtype=np.uint8)
    f[:, :] = MAGENTA_BGR

    def pt(x, y):
        return (int(x * s), int(y * s))

    cv2.ellipse(f, pt(420, 1180), (330 * s, 430 * s), 0, 0, 360, TOP_BGR, -1)
    cv2.rectangle(f, pt(385, 340), pt(455, 480), SKIN_BGR, -1)
    cv2.ellipse(f, pt(400, 205), (170 * s, 195 * s), 0, 0, 360, HAIR_BGR, -1)
    cv2.ellipse(f, pt(420, 230), (105 * s, 130 * s), 0, 0, 360, SKIN_BGR, -1)
    rng = np.random.default_rng(7)
    for i, x in enumerate(range(300, 545, 16)):
        top = (i % 4) * 6  # strands reach y=0..18, the frame's very top
        lean = int(rng.integers(-14, 15))
        colour = HAIR_BGR if i % 3 else _blend(HAIR_BGR, 0.5)
        cv2.line(f, pt(x, top), pt(x + lean, 30), colour, 2 * s)
    return cv2.resize(f, (SRC_W, SRC_H), interpolation=cv2.INTER_AREA)


def _write_frames(path: Path, frame, count: int, fps: int = 10) -> Path:
    import cv2
    writer = cv2.VideoWriter(
        str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (SRC_W, SRC_H))
    assert writer.isOpened()
    for _ in range(count):
        writer.write(frame)
    writer.release()
    return path


@needs_cv2
class TestExtentSeesTheTopOfHerHair:
    def test_the_measured_top_reaches_her_hair(self, tmp_path, _stub_matter):
        presenter = _write_frames(
            tmp_path / "presenter.mp4", _top_hair_frame(), 36)
        extent = overlays._measure_character_extent(presenter)
        assert extent is not None
        assert extent[1] <= MASS_TOP + 4, (
            f"her top reads {extent[1]}, her hair mass tops at {MASS_TOP} "
            "and her strands reach the frame's top edge")

    def test_her_hair_lands_inset_from_the_seats_top_edge(
            self, tmp_path, _stub_matter):
        presenter = _write_frames(
            tmp_path / "presenter.mp4", _top_hair_frame(), 36)
        extent = overlays._measure_character_extent(presenter)
        box = overlays.presenter_box("medium", "bottom_right", SRC_W, SRC_H)
        layer_w, layer_h, layer_x, layer_y = overlays._presenter_layer(
            box, "bottom_right", SRC_W, SRC_H, extent)
        # Her strands stand on her frame's top edge (source y=0), so
        # the layer's own top is where her hair lands.
        headroom = layer_y - box[3]
        assert headroom >= overlays.CHARACTER_FIT_INSET - 1, (
            f"her hair lands flush on the seat's top edge "
            f"(headroom {headroom}px, the fit's inset is "
            f"{overlays.CHARACTER_FIT_INSET}px)")

    def test_a_detached_speck_never_stretches_the_extent(
            self, tmp_path, _stub_matter):
        import cv2
        frame = _top_hair_frame()
        # She stands 400px lower in this variant, and a lone speck
        # of blended colour sits near the frame's top-left corner,
        # far from her on every side.
        shifted = np.zeros_like(frame)
        shifted[:, :] = MAGENTA_BGR
        shifted[400:, :] = frame[:-400, :]
        cv2.circle(shifted, (30, 30), 6, _blend(HAIR_BGR, 0.5), -1)
        presenter = _write_frames(tmp_path / "presenter.mp4", shifted, 36)
        extent = overlays._measure_character_extent(presenter)
        assert extent is not None
        assert extent[1] >= 380, (
            f"the speck stretched her extent to y={extent[1]}")
        assert extent[0] >= 40, (
            f"the speck stretched her extent to x={extent[0]}")


# ----------------------------------------------------------------
# The resize: her layer is scaled from a frame whose empty half is
# raw screen colour. The scaled edge must not average that colour
# into her — the cast the despill already removed.

@needs_ffmpeg
@needs_cv2
class TestCompositeEdgeCarriesNoScreenColour:
    def _curtain_clip(self, path: Path) -> Path:
        import cv2
        frame = np.zeros((SRC_H, SRC_W, 3), dtype=np.uint8)
        frame[:, :] = MAGENTA_BGR
        frame[:, SRC_W // 2:] = HAIR_BGR  # a straight curtain edge
        return _write_frames(path, frame, 10)

    def test_the_scaled_edge_is_free_of_the_screen(
            self, tmp_path, _stub_matter):
        presenter = self._curtain_clip(tmp_path / "presenter.mp4")
        demo_frame = np.zeros((SRC_H, SRC_W, 3), dtype=np.uint8)
        demo_frame[:, :] = DEMO_BGR
        demo = _write_frames(tmp_path / "demo.mp4", demo_frame, 10)

        # Measured before the composite: the composite overwrites
        # the presenter file in place.
        extent = overlays._measure_character_extent(presenter)
        out, warnings, stats = overlays.composite_over_demo_sync(
            presenter, demo, size="medium", position="bottom_right",
            fit="fill")
        assert out is not None, warnings

        import cv2
        cap = cv2.VideoCapture(str(out))
        ok, frame = cap.read()
        cap.release()
        assert ok and frame is not None

        box = overlays.presenter_box("medium", "bottom_right", SRC_W, SRC_H)
        layer = overlays._presenter_layer(
            box, "bottom_right", SRC_W, SRC_H, extent)
        layer_w, layer_h, layer_x, layer_y = layer
        scale = layer_h / SRC_H
        edge_x = int(round(layer_x + (SRC_W // 2) * scale))
        band = frame[
            layer_y + 300:layer_y + 900,
            edge_x - 2:edge_x + 3].astype(np.float32)
        excess = np.minimum(band[:, :, 2], band[:, :, 0]) - band[:, :, 1]
        assert excess.max() < 45, (
            f"the screen's cast stands in her scaled edge: "
            f"max excess {excess.max():.0f}")
        assert excess.mean() < 12, (
            f"the screen's cast stands in her scaled edge: "
            f"mean excess {excess.mean():.0f}")


# ----------------------------------------------------------------
# The same two faults at production scale, with the real matter:
# the presenter is the tree's sample portrait, matted by the real
# model and blended onto the flat screen by her own alpha — the
# way a render's edge arrives — placed so her crown stands on her
# frame's top edge and her side on its left, then softened a
# little, as a real take is. On the shipped code her measured
# extent read (60, 78) on this fixture — her silhouette landed
# flush on the seat's top and left edges (gap 0 and 0) — and the
# band around her head carried a positive magenta excess.

@needs_ffmpeg
@needs_cv2
@needs_matting_model
@needs_portrait
class TestRealMatterHaloAndCrop:
    def _presenter(self, path: Path) -> Path:
        import cv2
        img = cv2.imread(str(PORTRAIT))
        matter = matting.FrameMatter()
        alpha = matter.matte(img).astype(np.float32)
        scale = 1.4
        big_img = cv2.resize(img, None, fx=scale, fy=scale,
                             interpolation=cv2.INTER_AREA)
        big_a = cv2.resize(alpha, None, fx=scale, fy=scale,
                           interpolation=cv2.INTER_LINEAR)
        oy, ox = -129, -60  # her crown to the top edge, her side to the left
        canvas = np.zeros((SRC_H, SRC_W, 3), dtype=np.float32)
        canvas_a = np.zeros((SRC_H, SRC_W), dtype=np.float32)
        sh, sw = big_img.shape[:2]
        y0, y1 = max(0, oy), min(SRC_H, oy + sh)
        x0, x1 = max(0, ox), min(SRC_W, ox + sw)
        canvas[y0:y1, x0:x1] = big_img[y0 - oy:y1 - oy, x0 - ox:x1 - ox]
        canvas_a[y0:y1, x0:x1] = big_a[y0 - oy:y1 - oy, x0 - ox:x1 - ox]
        magenta = np.array(MAGENTA_BGR, dtype=np.float32)
        frame = (canvas * canvas_a[:, :, None]
                 + magenta[None, None, :] * (1 - canvas_a[:, :, None]))
        frame = np.clip(frame, 0, 255).astype(np.uint8)
        frame = cv2.GaussianBlur(frame, (0, 0), 1.4)
        return _write_frames(path, frame, 12)

    def test_her_head_stands_inside_the_seat_and_carries_no_cast(
            self, tmp_path):
        import cv2
        presenter = self._presenter(tmp_path / "presenter.mp4")
        demo_frame = np.zeros((SRC_H, SRC_W, 3), dtype=np.uint8)
        demo_frame[:, :] = (96.0, 88.0, 72.0)
        demo = _write_frames(tmp_path / "demo.mp4", demo_frame, 12)

        # Measured before the composite: it overwrites the
        # presenter file in place.
        extent = overlays._measure_character_extent(presenter)
        assert extent is not None
        assert extent[0] <= 4 and extent[1] <= 4, (
            f"the measure reads her reach low: extent {extent}, "
            "her crown and side stand on her frame's edges")

        out, warnings, stats = overlays.composite_over_demo_sync(
            presenter, demo, size="medium", position="bottom_right",
            fit="fill")
        assert out is not None, warnings
        cap = cv2.VideoCapture(str(out))
        ok, frame = cap.read()
        cap.release()
        assert ok and frame is not None

        box_w, box_h, box_x, box_y = overlays.presenter_box(
            "medium", "bottom_right", SRC_W, SRC_H)
        demo_colour = np.array([96.0, 88.0, 72.0])
        dist = np.abs(frame.astype(np.float32) - demo_colour).max(axis=2)
        stands = dist > 18
        seat = stands[box_y:box_y + box_h, box_x:box_x + box_w]
        rows = np.where(seat.any(axis=1))[0]
        cols = np.where(seat.any(axis=0))[0]
        assert rows.min() >= 8, (
            f"her head is sliced at the seat's top edge: "
            f"gap {rows.min()}px")
        assert cols.min() >= 8, (
            f"her side is sliced at the seat's left edge: "
            f"gap {cols.min()}px")

        # The fringe: the band straddling her silhouette inside
        # the seat, its head half judged on its own — on the
        # shipped despill the head band's mean magenta excess was
        # positive (the cast survived); it must sit at or below
        # the demo's own balance now.
        sil = stands.astype(np.uint8)
        kernel = np.ones((7, 7), np.uint8)
        band = (cv2.dilate(sil, kernel) > 0) & ~(cv2.erode(sil, kernel) > 0)
        band[:box_y, :] = False
        band[:, :box_x] = False
        head = band & (np.indices(band.shape)[0] < box_y + box_h // 2)
        px = frame[head].astype(np.float32)
        assert len(px) > 500
        excess = np.minimum(px[:, 2], px[:, 0]) - px[:, 1]
        assert (excess > 45).mean() < 0.05, (
            f"the screen's cast rings her head: "
            f"{(excess > 45).mean():.3f} of the head band carries it")
        assert excess.mean() < 0, (
            f"the screen's cast rings her head: "
            f"mean excess {excess.mean():.2f}")
