"""How the pads of a board are read: clearance rules for plated pads, rings, and mask openings of pads that are no rectangle.
Each fault closed pads that the designer had connected (docs/design/trials/designer_copper/)."""
import math

import numpy as np
import pytest

from copperway.io import sexpr
from copperway.router import board as bmod
from copperway.router.board import Pad, _pad, pads_touching
from copperway.router.grid import pad_dist

PLATED = """(version 1)
(rule "plated" (condition "A.Type == 'pad' && A.isPlated() && B.Type == 'track' && A.Net != B.Net") (constraint clearance (min 0.28mm)))
(rule "other" (condition "A.Type == 'pad' && !A.isPlated() && B.Type == 'track' && A.Net != B.Net") (constraint clearance (min 0.2mm)))
"""


def _board(tmp_path, pads: str, dru: str = "", more: str = ""):
    p = tmp_path / "b.kicad_pcb"
    edge = " ".join(f'(gr_line (start {a}) (end {b}) (layer "Edge.Cuts"))'
                    for a, b in [("0 0", "20 0"), ("20 0", "20 20"), ("20 20", "0 20"), ("0 20", "0 0")])
    p.write_text('(kicad_pcb (version 20241229) (layers (0 "F.Cu" signal) (2 "B.Cu" signal)) '
                 f'(footprint "U1" (layer "F.Cu") (at 10 10) (property "Reference" "U1") {pads}) {more} {edge})')
    p.with_suffix(".kicad_pro").write_text('{"board": {"design_settings": {"rules": {"min_clearance": 0.1}}}, "net_settings": {"classes": '
                                           '[{"name": "Default", "clearance": 0.1, "track_width": 0.15, "via_diameter": 0.6, "via_drill": 0.3}]}}')
    if dru:
        p.with_suffix(".kicad_dru").write_text(dru)
    return bmod.load(p, "jlcpcb")


SMD = '(pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net "A"))'
HOLE = '(pad "2" thru_hole circle (at 4 0) (size 1.6 1.6) (drill 0.8) (layers "*.Cu") (net "B"))'
BARE = '(pad "3" np_thru_hole circle (at 8 0) (size 1.6 1.6) (drill 0.8) (layers "*.Cu"))'


# --- A.isPlated()
def test_a_rule_for_plated_pads_does_not_count_for_the_others(tmp_path):
    b = _board(tmp_path, SMD + HOLE + BARE, PLATED)
    smd, hole, bare = b.pads
    r = b.rules
    assert r.pad_pair(hole, "track") == 0.28
    assert r.pad_pair(smd, "track") == r.pad_pair(bare, "track") == 0.2
    assert r.pad_pair(smd, "via") == 0.0


@pytest.mark.parametrize("cond", [
    "A.Type == 'pad' && B.Type == 'track'",  # no word about plating
    "A.Type == 'pad' && (A.isPlated() || A.Layer == 'F.Cu') && B.Type == 'track'",  # it can hold for others too
    "A.Type == 'pad' && A.isPlated() && B.Type == 'track' || A.Type == 'pad' && B.Type == 'via'",
    "A.Type == 'pad' && !(A.isPlated() && A.Layer == 'F.Cu') && B.Type == 'track'"])
def test_where_the_test_does_not_have_to_hold_the_rule_counts_for_all_pads(tmp_path, cond):
    b = _board(tmp_path, SMD + HOLE, f'(version 1)\n(rule "r" (condition "{cond}") (constraint clearance (min 0.28mm)))')
    assert [b.rules.pad_pair(p, "track") for p in b.pads] == [0.28, 0.28]


def test_the_side_b_and_a_pad_without_a_word_for_its_type(tmp_path):
    b = _board(tmp_path, SMD + HOLE, '(version 1)\n(rule "r" (condition "A.Type == \'track\' && B.isPlated()") (constraint clearance (min 0.28mm)))')
    assert [b.rules.pad_pair(p, "track") for p in b.pads] == [0.0, 0.28]


# --- shapes without a fill
def _custom(prims: str) -> str:
    return ('(pad "1" smd custom (at 0 0) (size 0.1 0.1) (layers "F.Cu") (net "A") (options (clearance outline) (anchor circle)) '
            f'(primitives {prims}))')


def test_a_ring_is_open_in_its_middle(tmp_path):
    # (the anchor sits on the ring, as in a real microphone: the middle of the ring is at (-1, 0))
    ring = _custom('(gr_circle (center -1 0) (end 0 0) (width 0.4) (fill none))')
    p, = _board(tmp_path, ring).pads
    at = lambda x, y: float(pad_dist(p, np.array([10.0 + x]), np.array([10.0 + y]))[0])  # noqa: E731
    assert at(-1, 0) == pytest.approx(0.8, abs=2e-3)  # free up to the inner edge
    for a in np.linspace(0, 2 * math.pi, 37):
        c, s = math.cos(a), math.sin(a)
        assert at(-1 + c, s) < -0.19 and at(-1 + 1.2 * c, 1.2 * s) == pytest.approx(0, abs=2e-3) == pytest.approx(at(-1 + 0.8 * c, 0.8 * s), abs=2e-3)


@pytest.mark.parametrize("fill", ["(fill yes)", "(fill solid)", ""])
def test_a_disc_stays_a_disc(tmp_path, fill):
    p, = _board(tmp_path, _custom(f'(gr_circle (center -1 0) (end 0 0) (width 0.4) {fill})')).pads
    assert float(pad_dist(p, np.array([9.0]), np.array([10.0]))[0]) < -1


def test_a_polygon_without_a_fill_is_its_outline(tmp_path):
    p, = _board(tmp_path, _custom('(gr_poly (pts (xy -1 -1) (xy 1 -1) (xy 1 1) (xy -1 1)) (width 0.2) (fill none))')).pads
    d = pad_dist(p, np.array([10.5, 11.0, 11.0]), np.array([10.5, 10.0, 11.0]))
    assert d[0] == pytest.approx(0.4, abs=1e-6) and d[1] == d[2] == pytest.approx(-0.1, abs=1e-6)  # (also the closing side)


# --- the mask opening of an L
L = (("poly", [(-1.0, -1.0), (1.0, -1.0), (1.0, -0.8), (-0.8, -0.8), (-0.8, 1.0), (-1.0, 1.0)], 0.0),)


@pytest.mark.parametrize("angle", [0.0, 90.0, 180.0, 37.0])
def test_the_opening_of_an_l_shaped_pad_belongs_to_the_pad(angle):
    p = Pad("U1", "1", "A", 5.0, 5.0, 2.0, 2.0, angle, 0.0, ("F.Cu",), prims=L)
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    turn = lambda x, y: (5 + c * x + s * y, 5 - s * x + c * y)  # noqa: E731
    g = 0.09  # the opening is larger all around, so its edge touches nothing
    opening = [turn(*q) for q in [(-1 - g, -1 - g), (1 + g, -1 - g), (1 + g, -0.8 + g), (-0.8 + g, -0.8 + g), (-0.8 + g, 1 + g), (-1 - g, 1 + g)]]
    assert float(pad_dist(p, np.array([5.0]), np.array([5.0]))[0]) > 0  # its middle is no copper
    assert all(float(pad_dist(p, np.array([x]), np.array([y]))[0]) < 1e-6 for x, y in bmod._on_copper(p))
    assert pads_touching(opening, 0.0, [p]) == [p]
    away = [turn(*q) for q in [(0.2, 0.2), (0.6, 0.2), (0.6, 0.6), (0.2, 0.6)]]  # in the inner corner, on no copper
    assert pads_touching(away, 0.0, [p]) == []


@pytest.mark.parametrize("delta, corners", [  # KiCad 10's own corners (PAD.GetEffectivePolygon) of a pad of 1.5 x 1 mm
    ((0, 0.7), [(-0.4, -0.5), (0.4, -0.5), (1.1, 0.5), (-1.1, 0.5)]),
    ((-0.3, 0), [(-0.75, -0.35), (0.75, -0.65), (0.75, 0.65), (-0.75, 0.35)]),
    ((0.4, -0.1), [(-0.8, -0.7), (0.8, -0.3), (0.7, 0.3), (-0.7, 0.7)])])
def test_a_trapezoid_pad_has_the_shape_of_kicad(delta, corners):
    fp = sexpr.parse("(footprint x (at 0 0))")
    pad = sexpr.parse(f'(pad "2" smd trapezoid (at 0 0) (size 1.5 1) (rect_delta {delta[0]} {delta[1]}) (layers "F.Cu"))')
    p = _pad(fp, pad, {}, ["F.Cu", "B.Cu"], "U2")
    x, y = np.array(corners).T
    assert np.allclose(pad_dist(p, x, y), 0, atol=1e-9)
    assert (pad_dist(p, x * 0.99, y * 0.99) < 0).all() and (pad_dist(p, x * 1.01, y * 1.01) > 0).all()
    assert p.w / 2 == pytest.approx(abs(x).max()) and p.h / 2 == pytest.approx(abs(y).max())


def test_a_via_beside_a_trapezoid_pad_is_too_close():
    # otter-iron, U2 pad 2: KiCad measured 0.1131 mm from the pad to a via of 0.5 mm. As a rectangle it was 0.218 mm.
    fp = sexpr.parse("(footprint x (at 118.4335 82.95 180))")
    pad = sexpr.parse('(pad "2" smd trapezoid (at -0.0762 0 270) (size 1.5 1) (rect_delta 0 0.7) (layers "F.Cu"))')
    p = _pad(fp, pad, {}, ["F.Cu", "B.Cu"], "U2")
    assert pad_dist(p, np.array([118.4737]), np.array([81.7316]))[0] - 0.25 == pytest.approx(0.1131, abs=2e-4)
