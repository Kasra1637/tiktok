"""The demo backdrop composite's red glow + bitten outline,
second hunt (Dec 7 2026, Kasra's order).

A FRESH backdrop video rendered after the Dec 6 head/halo fix
(318af8b9) still showed her head cut on the LEFT side and the
red glow. The fit and seating were measured clean across the
grid — the faults live in the matte's own post-processing, in
two families December's fixtures never built:

1. THE GLOW — the despill's blind families. Its band
   (clip((0.98 - alpha)/0.1)) reads exactly 0 at alpha >= 0.98,
   on the stated ground that pixels the matte holds solidly
   hers keep their exact colour. But the matte's alpha and the
   frame's colour are different signals: a fine-hair clump over
   the screen can read near-solid in the matte while its RGB is
   still a hair/screen blend — measured here, a 35% blend at
   alpha 0.99 carries magenta excess 81 and the shipped despill
   removes NONE of it (81 -> 81); at alpha 1.0, 122 -> 121.
   Second family: the chroma strength's saturation factor
   (clip((sat - 90)/165)) reads 0 on blends washed pale by
   compression — a blend greyed to sat 80 keeps excess 24 with
   a chroma strength of ~0, so no pull however real the cast.

2. THE BITTEN OUTLINE — the matte tidy eats fine hair. Both
   the composite loop and the extent measure damp the matte by
   (1 - 0.75 * _magenta_strength): wherever the screen's colour
   shows through her fine hair, the matte is cut BEFORE the
   picture is built — a 50% hair/screen blend loses 26% of its
   matte, a 60% blend 35%, a 70% blend 44% — and the extent
   measure reads the same thinned matte, so the fit never
   learns the hair was there. On Kasra's take the head's left
   side is bitten away by exactly this. The damping's real job
   is the true screen fringe (a pixel that IS the screen reads
   strength 1.0 and keeps the full 0.75 cut); a hair blend is
   not the screen and must not be tidied as if it were.

The matter here is the same deterministic colour-keyed
stand-in the other backdrop tests use.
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

HAIR_BGR = (30.0, 42.0, 66.0)
SKIN_BGR = (140.0, 180.0, 230.0)
MAGENTA_BGR = (255.0, 0.0, 255.0)
DEMO_BGR = (60.0, 60.0, 60.0)


def _blend(colour, frac_magenta):
    return tuple(
        (1.0 - frac_magenta) * c + frac_magenta * m
        for c, m in zip(colour, MAGENTA_BGR))


def _washed(colour, frac_grey):
    """A blend washed pale, the way compression greys a rim:
    pulled toward its own mean, hue kept, saturation dropped."""
    grey = sum(colour) / 3.0
    return tuple((1.0 - frac_grey) * c + frac_grey * grey
                 for c in colour)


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


def _sat(pixel_bgr):
    import cv2
    px = np.array([[tuple(int(round(c)) for c in pixel_bgr)]],
                  dtype=np.uint8)
    return float(cv2.cvtColor(px, cv2.COLOR_BGR2HSV)[0, 0, 1])


# ----------------------------------------------------------------
# Fault 1a: near-solid hair — the matte reads the clump as hers
# while its colour is still part screen. The shipped band is 0
# there, so the whole cast prints.

class TestDespillNearSolid:
    def test_a_near_solid_hair_clump_loses_its_cast(self):
        frame = np.zeros((1, 3, 3), dtype=np.uint8)
        frame[0, 0] = _blend(HAIR_BGR, 0.35)
        frame[0, 1] = _blend(HAIR_BGR, 0.40)
        frame[0, 2] = _blend(HAIR_BGR, 0.50)
        alpha = np.array([[0.99, 1.0, 1.0]], dtype=np.float32)
        out = overlays._despill_foreground(frame, alpha).astype(np.float32)
        for col in range(3):
            before = _excess(frame[0, col])
            assert before > 60, "the fixture's blend carries no cast"
            assert _excess(out[0, col]) <= 0.10 * before, (
                f"the cast survives on a near-solid pixel: "
                f"{_excess(out[0, col]):.1f} of {before:.1f} left")


# ----------------------------------------------------------------
# Fault 1b: washed pale — compression greys the blend until its
# saturation falls under the chroma read's floor (sat <= 90),
# which vetoed the pull outright however real the excess.

class TestDespillWashedPale:
    def test_a_washed_pale_blend_loses_its_cast(self):
        frame = np.zeros((1, 2, 3), dtype=np.uint8)
        frame[0, 0] = _washed(_blend(HAIR_BGR, 0.35), 0.70)
        frame[0, 1] = _washed(_blend(HAIR_BGR, 0.50), 0.70)
        for col in range(2):
            sat = _sat(frame[0, col])
            assert sat <= 90, (
                f"the fixture is not washed pale: sat {sat:.0f}")
            assert _excess(frame[0, col]) >= 20, (
                "the fixture's washed blend carries no cast to remove")
        alpha = np.array([[0.6, 0.6]], dtype=np.float32)
        out = overlays._despill_foreground(frame, alpha).astype(np.float32)
        for col in range(2):
            before = _excess(frame[0, col])
            assert _excess(out[0, col]) <= 0.25 * before, (
                f"the cast survives on a washed pale blend: "
                f"{_excess(out[0, col]):.1f} of {before:.1f} left")


# ----------------------------------------------------------------
# The guard that must hold: skin and hair far from the screen's
# hue are not the cast, at any alpha — their colour is exact.

class TestDespillControlsUntouched:
    def test_skin_and_hair_keep_their_exact_colour(self):
        frame = np.zeros((1, 2, 3), dtype=np.uint8)
        frame[0, 0] = SKIN_BGR
        frame[0, 1] = HAIR_BGR
        for a in (1.0, 0.99, 0.6):
            alpha = np.array([[a, a]], dtype=np.float32)
            out = overlays._despill_foreground(frame, alpha)
            assert np.array_equal(out[0, 0], frame[0, 0]), (
                f"skin moved at alpha {a}")
            assert np.array_equal(out[0, 1], frame[0, 1]), (
                f"hair moved at alpha {a}")


# ----------------------------------------------------------------
# Fault 2: the matte tidy. One definition now serves both seats
# (the composite loop and the extent measure). Its guarantee,
# named: a strand whose colour is up to 60% screen keeps ALL of
# its matte mass; the feather above that still spares most of
# it; and a pixel that IS the screen is cleaned exactly as
# before — the full 0.75 cut at strength 1.0.

def _strand_field(fracs, rows=40, cols=60):
    """Blocks of hair/screen blends over the screen, with the
    key matter's own alpha — the strand field of the fault."""
    frame = np.zeros((rows, cols, 3), dtype=np.uint8)
    frame[:, :] = MAGENTA_BGR
    block = cols // len(fracs)
    for i, f in enumerate(fracs):
        frame[:, i * block:(i + 1) * block] = _blend(HAIR_BGR, f)
    return frame


class TestDampingSparesFineHair:
    def test_strands_up_to_sixty_percent_screen_keep_their_matte(self):
        fracs = (0.25, 0.4, 0.5, 0.6)
        frame = _strand_field(fracs)
        alpha = _KeyMatter().matte(frame)
        damped = overlays._damp_screen_fringe(alpha, frame)
        block = frame.shape[1] // len(fracs)
        for i, f in enumerate(fracs):
            own = alpha[:, i * block:(i + 1) * block].sum()
            kept = damped[:, i * block:(i + 1) * block].sum()
            assert own > 0, "the fixture's strand carries no matte"
            assert kept >= 0.99 * own, (
                f"a {f:.0%} screen strand keeps only "
                f"{kept / own:.2f} of its matte")

    def test_heavier_blends_still_keep_most_of_their_matte(self):
        frame = _strand_field((0.7, 0.85))
        alpha = _KeyMatter().matte(frame)
        damped = overlays._damp_screen_fringe(alpha, frame)
        block = frame.shape[1] // 2
        for i, bar in enumerate((0.80, 0.50)):
            own = alpha[:, i * block:(i + 1) * block].sum()
            kept = damped[:, i * block:(i + 1) * block].sum()
            assert kept >= bar * own, (
                f"a heavy blend keeps only {kept / own:.2f} "
                f"of its matte (the repair guarantees {bar:.2f})")

    def test_the_pure_screen_fringe_is_cleaned_exactly_as_before(self):
        frame = np.zeros((4, 4, 3), dtype=np.uint8)
        frame[:, :] = MAGENTA_BGR
        alpha = np.full((4, 4), 0.6, dtype=np.float32)
        damped = overlays._damp_screen_fringe(alpha, frame)
        # The shipped tidy at strength 1.0: alpha * (1 - 0.75).
        assert np.allclose(damped, 0.6 * 0.25), (
            "the true screen fringe is no longer cleaned as before")


# ----------------------------------------------------------------
# Fault 2 in the extent measure's own seat: fine strands fan
# from her body to her frame's left edge. Their matte never
# reaches the person threshold, so only the soft-mass walk can
# see them — and the shipped damping thinned that soft mass
# under the walk's bar, so the measure read her left edge at
# her body's edge (x=400) and the fit protected a head that
# was not all there. The strands below carry a soft mass of
# 1.2% of the peak per column under the repair, 0.89% under
# the shipped damping — the walk's bar sits at 1%.

SRC_W, SRC_H = 768, 1344


def _strand_frame():
    import cv2
    frame = np.zeros((SRC_H, SRC_W, 3), dtype=np.uint8)
    frame[:, :] = MAGENTA_BGR
    cv2.rectangle(frame, (400, 0), (SRC_W - 1, SRC_H - 1), HAIR_BGR, -1)
    for i in range(9):
        y = 500 + i * 31
        cv2.rectangle(frame, (0, y), (420, y + 4),
                      _blend(HAIR_BGR, 0.5), -1)
    return frame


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
class TestExtentSeesTheStrands:
    def test_the_measured_left_edge_reaches_her_strands(
            self, tmp_path, _stub_matter):
        presenter = _write_frames(
            tmp_path / "presenter.mp4", _strand_frame(), 36)
        extent = overlays._measure_character_extent(presenter)
        assert extent is not None
        assert extent[0] <= 4, (
            f"her left edge reads {extent[0]} — her strands reach "
            "her frame's left edge and the measure never saw them")


# ----------------------------------------------------------------
# Fault 2 in the composite's own seat: a presenter whose whole
# frame is one 50% hair/screen blend — the strand field at
# full size. Her printed strength over the demo is her damped
# alpha; the despill never touches green, so over a light demo
# the output's green reads the alpha directly:
# out = a*19 + (1-a)*200. The key matte gives a = 0.457; the
# shipped damping cut it to 0.341 (green 138), the repair
# keeps 0.457 (green 117).

@needs_ffmpeg
@needs_cv2
class TestCompositeStrandsSurvive:
    def test_the_blend_prints_at_its_mattes_own_strength(
            self, tmp_path, _stub_matter):
        frame = np.zeros((SRC_H, SRC_W, 3), dtype=np.uint8)
        frame[:, :] = _blend(HAIR_BGR, 0.5)
        presenter = _write_frames(tmp_path / "presenter.mp4", frame, 10)
        demo_frame = np.zeros((SRC_H, SRC_W, 3), dtype=np.uint8)
        demo_frame[:, :] = (200.0, 200.0, 200.0)
        demo = _write_frames(tmp_path / "demo.mp4", demo_frame, 10)

        out, warnings, stats = overlays.composite_over_demo_sync(
            presenter, demo, size="medium", position="bottom_right",
            fit="fill")
        assert out is not None, warnings

        import cv2
        cap = cv2.VideoCapture(str(out))
        ok, out_frame = cap.read()
        cap.release()
        assert ok and out_frame is not None
        box = overlays.presenter_box("medium", "bottom_right", SRC_W, SRC_H)
        cx = box[2] + box[0] // 2
        cy = box[3] + box[1] // 2
        strip = out_frame[cy - 40:cy + 40, cx - 40:cx + 40].astype(np.float32)
        green = float(strip[:, :, 1].mean())
        assert 100.0 <= green <= 128.0, (
            f"the blend prints thin: green {green:.1f} — her matte "
            "was cut before the picture was built (the shipped "
            "damping reads 138, her matte's own strength 117)")
