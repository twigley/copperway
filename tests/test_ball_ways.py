"""Ways out on the exact middle lines between the balls of a ball grid (escape.ball_ways, issue 94)."""
import json
import math

import numpy as np
import pytest

from copperway.router import board as bmod
from copperway.router import escape, grid
from copperway.router.grid import pad_dist
from copperway.router.route import Router

N, PITCH, BALL = 9, 0.65, 0.3
TRACK, CLEARANCE = 0.127, 0.11  # with 0.350 mm between two balls: 0.0015 mm to spare on each side of a track in the middle


def _grid(tmp_path, clearance=CLEARANCE):
    """A ball grid on one layer. The ball in its middle belongs to net A, as does a pad outside. All others are alone on their nets."""
    mid = N // 2
    balls = "".join(f'(pad "{r}_{c}" smd circle (at {(c - mid) * PITCH:.4f} {(r - mid) * PITCH:.4f}) (size {BALL} {BALL}) (layers "F.Cu") '
                    + (f'(net 1 "A"))' if r == c == mid else f'(net {2 + r * N + c} "N{r}_{c}"))') for r in range(N) for c in range(N))
    nets = '(net 0 "") (net 1 "A") ' + " ".join(f'(net {2 + r * N + c} "N{r}_{c}")' for r in range(N) for c in range(N) if not r == c == mid)
    edge = " ".join(f'(gr_line (start {a}) (end {b}) (layer "Edge.Cuts"))'
                    for a, b in [("0 0", "20 0"), ("20 0", "20 14"), ("20 14", "0 14"), ("0 14", "0 0")])
    p = tmp_path / "g.kicad_pcb"
    p.write_text(f'(kicad_pcb (version 20241229) (layers (0 "F.Cu" signal)) {nets} (footprint "BGA" (layer "F.Cu") (at 7.013 7.007) '
                 f'(property "Reference" "U1") {balls}) (footprint "R" (layer "F.Cu") (at 17 7) (property "Reference" "R1") '
                 f'(pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net 1 "A"))) {edge})')
    p.with_suffix(".kicad_pro").write_text(json.dumps({"board": {"design_settings": {"rules": {"min_track_width": TRACK, "min_clearance": 0.0}}},
        "net_settings": {"classes": [{"name": "Default", "clearance": clearance, "track_width": TRACK, "via_diameter": 0.6, "via_drill": 0.3}]}}))
    return bmod.load(p)


def _open(b):
    return Router(b, b.rules.pitch(), "cpu").run(6, 60.0, log=lambda *_: None)["unrouted"]


def test_a_shut_ball_gets_a_way_on_the_middle_lines(tmp_path, monkeypatch):
    b = _grid(tmp_path)
    monkeypatch.setattr(escape, "BALLS", False)
    assert not grid.Grid(b, b.rules.pitch(), "cpu").escapes and _open(b) == 1
    monkeypatch.setattr(escape, "BALLS", True)
    (q, (_, pts, w)), = grid.Grid(b, b.rules.pitch(), "cpu").escapes.items()
    assert b.pads[q].net == "A" and b.pads[q].ref == "U1" and w == pytest.approx(TRACK)
    least = min(float(pad_dist(p, np.linspace(x[0], y[0], 400), np.linspace(x[1], y[1], 400)).min())
                for p in b.pads if p.net != "A" for x, y in zip(pts, pts[1:]))
    assert CLEARANCE + TRACK / 2 - 1e-5 <= least < CLEARANCE + TRACK / 2 + 0.002  # (it is the exact middle: nothing else fits)
    assert _open(b) == 0


def test_no_way_where_the_gap_is_too_small(tmp_path, monkeypatch):
    b = _grid(tmp_path, clearance=0.113)  # 0.353 mm for a gap of 0.350 mm
    monkeypatch.setattr(escape, "BALLS", True)
    assert not grid.Grid(b, b.rules.pitch(), "cpu").escapes


def test_only_a_square_raster_of_round_pads_is_a_ball_grid(tmp_path):
    pads = [p for p in _grid(tmp_path).pads if p.ref == "U1"]
    _, u, v, pitch = escape._raster(pads)
    assert pitch == pytest.approx(PITCH, abs=1e-6) and abs(math.hypot(*u) - 1) < 1e-9 and abs(float(u @ v)) < 1e-9
    assert escape._raster(pads[:20]) is None
    pads[5].x += 0.1
    assert escape._raster(pads) is None
