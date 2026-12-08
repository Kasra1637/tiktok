"""The backdrop character's size and width fit (Dec 7 2026,
Kasra's orders).

Two orders land here:

1. THE SIZE. The built-in medium — the seat every backdrop
   composite forces — drops from 60% of the frame height to 50%,
   so her hand movements, arm gestures, upper chest, arms and
   hands always show. This supersedes his Dec 6 2026 pick of 60%
   (pinned until now in test_demo_backdrop.py). Small and large
   stand; there are still no user-facing size controls.

2. THE WIDTH FIT. Kasra's fresh backdrop video stood her head
   and hair whole (the Dec 7 head fix held) but sliced her left
   shoulder at the frame's right edge. The standing fit protects
   her extent against the seat's TOP edge and its FAR edge only:
   it is height-led, and her extent's near edge lands on the
   seat's near edge with no inset of its own — on a flush seat
   that is the frame's edge itself, so a wide stance rides out
   of the picture while every protection stands green. The fit
   now takes her WIDTH as a second measure beside her height:
   her whole measured extent must land inside the frame with
   CHARACTER_FIT_INSET on every side, and when her width needs
   the smaller size the width leads the scale. The seat itself
   never moves — she stays leaning to the bottom-right corner,
   bottom anchored, never centred.

The honest bound stands: the extent only sees what the take
holds. A shoulder the camera never caught cannot be fitted
into the frame, and nothing here invents one.

Pure geometry: presenter_box and _presenter_layer take no
render, so these pins need no clips.
"""

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import overlays

INSET = overlays.CHARACTER_FIT_INSET
CANVAS_W = overlays.CANVAS_WIDTH
CANVAS_H = overlays.CANVAS_HEIGHT


def _extent_edges(box, position, src_w, src_h, extent):
    """Her extent's landing edges (left, top, right, bottom) on
    the canvas, read off the fitted layer."""
    layer_w, layer_h, x, y = overlays._presenter_layer(
        box, position, src_w, src_h, extent)
    ex0, ey0, ex1, ey1 = extent
    sx = layer_w / src_w
    sy = layer_h / src_h
    return (
        x + ex0 * sx,
        y + ey0 * sy,
        x + ex1 * sx,
        y + ey1 * sy,
        (layer_w, layer_h, x, y),
    )


class TestTheSizeStandsAtFifty:
    def test_the_size_table(self):
        assert overlays.PRESENTER_SIZE_HEIGHTS == {
            "small": 0.40, "medium": 0.50, "large": 0.72}

    def test_the_default_seat_is_half_the_frame(self):
        w, h, x, y = overlays.presenter_box(
            "medium", "bottom_right", 720, 1280)
        assert h == round(CANVAS_H * 0.50)
        assert w == round(h * 720 / 1280)
        assert x == CANVAS_W - w - overlays.PRESENTER_MARGIN
        assert y == CANVAS_H - h


class TestTheWidthFit:
    def test_a_wide_stance_lands_inside_the_frame_on_every_side(self):
        # The flush seat is where the fault showed: her shoulder
        # stands on her own frame's right edge, so the old fit —
        # which insets only the far edge — landed that shoulder
        # exactly ON the canvas's right edge, sliced there.
        box = overlays.presenter_box(
            "medium", "full_height_right", 720, 1280)
        extent = (0, 200, 720, 1280)  # full-width stance, hair clear
        left, top, right, bottom, layer = _extent_edges(
            box, "full_height_right", 720, 1280, extent)
        assert left >= INSET - 1, f"her left lands at {left:.0f}"
        assert right <= CANVAS_W - INSET + 1, (
            f"her shoulder lands at {right:.0f}, the frame's edge "
            f"is {CANVAS_W} and the inset is {INSET}")
        assert top >= INSET - 1, f"her top lands at {top:.0f}"
        # Her width led the scale: the layer is no wider than the
        # frame's inset span, and she still stands on the bottom.
        assert layer[0] <= CANVAS_W - 2 * INSET + 1
        assert layer[3] + layer[1] == CANVAS_H

    def test_a_wide_stance_at_the_default_seat_stands_inside(self):
        box = overlays.presenter_box("medium", "bottom_right", 720, 1280)
        box_w, box_h, box_x, box_y = box
        extent = (0, 40, 720, 1280)  # arms wide, edge to edge
        left, top, right, bottom, layer = _extent_edges(
            box, "bottom_right", 720, 1280, extent)
        assert left >= box_x + INSET - 1
        assert right <= CANVAS_W - INSET + 1
        assert layer[3] + layer[1] == box_y + box_h

    def test_a_wide_stance_at_the_left_seat_stands_inside(self):
        box = overlays.presenter_box("medium", "bottom_left", 720, 1280)
        extent = (0, 200, 720, 1280)
        left, top, right, bottom, layer = _extent_edges(
            box, "bottom_left", 720, 1280, extent)
        assert left >= INSET - 1
        assert right <= CANVAS_W - INSET + 1
        assert layer[3] + layer[1] == CANVAS_H

    def test_a_narrow_stance_keeps_the_standing_placement(self):
        # She already stands clear of every edge: the width
        # measure must not shrink or shift her at all — the layer
        # is the seat, exactly as before this round.
        box = overlays.presenter_box("medium", "bottom_right", 720, 1280)
        extent = (200, 150, 520, 1280)
        assert overlays._presenter_layer(
            box, "bottom_right", 720, 1280, extent) == box

    def test_the_headroom_stands_at_the_new_size(self):
        # The Dec 7 head fix's promise, re-read at 50%: hair on
        # her frame's top edge still lands the fit's inset below
        # the seat's top edge.
        box = overlays.presenter_box("medium", "bottom_right", 768, 1344)
        extent = (90, 0, 700, 1344)
        layer_w, layer_h, x, y = overlays._presenter_layer(
            box, "bottom_right", 768, 1344, extent)
        assert y - box[3] >= INSET - 1, (
            f"her hair lands {y - box[3]}px below the seat's top "
            f"edge, the fit's inset is {INSET}")
        s = layer_w / 768
        assert x + extent[2] * s <= CANVAS_W - INSET + 1
