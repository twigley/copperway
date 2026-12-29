"""A connection can end on the track of another one (_improve, _share_vias). A later pass must not leave that end on nothing."""
import time
from types import SimpleNamespace

import numpy as np
import pytest
import torch

from copperway.router import grid as gridmod
from copperway.router import small_via
from copperway.router.board import load as _load_board
from copperway.router.route import Router
from tests.test_net_copper import CROWD, _open_pieces, _pads
from tests.test_small_boards import _load
from tests.test_small_via import _corridor, _open_a, _pad


def _cells(r, net):
    return {tuple(c) for q, p in enumerate(r.b.pads) if p.net == net for c in r.g.pad_cells[q].tolist()}


def test_a_connection_keeps_only_ends_that_stay(tmp_path):
    # _improve let each connection start and end anywhere on its side of the net, and left all these cells in it. Then another
    # connection of that side moved: 10 to 20 cells were left with no copper, and a later pass could start a path there
    r = Router(_load(tmp_path / "c.kicad_pcb", _pads(*CROWD)), 0.1, "cpu")
    assert r.run(iters=30, budget_s=90, log=lambda *_: None)["improved"]
    for j in r.jobs:
        net = r.b.nets[j["net"]]
        there = _cells(r, net).union(*(map(tuple, o["path"].tolist()) for o in r.by_net[j["net"]] if o is not j))
        assert {tuple(c) for c in np.concatenate([j["src"], j["dst"]]).tolist()} <= there


def test_a_new_end_on_a_long_pad_stays_in_the_window(tmp_path):
    # _improve can move an end to another pad of the net. It kept all cells of that pad, also those outside the window of the
    # search: the next search of the connection had an index past its maps, and the graphics card stopped (issue 75)
    pad = lambda ref, x, h: (f'(footprint "R" (layer "F.Cu") (at {x} 15) (property "Reference" "{ref}") '  # noqa: E731
                             f'(pad "1" smd rect (at 0 0) (size 1 {h}) (layers "F.Cu") (net 1 "A")))')
    edge = " ".join(f'(gr_line (start {a}) (end {b}) (layer "Edge.Cuts"))'
                    for a, b in [("0 0", "20 0"), ("20 0", "20 30"), ("20 30", "0 30"), ("0 30", "0 0")])
    board = tmp_path / "long.kicad_pcb"
    board.write_text('(kicad_pcb (version 20241229) (layers (0 "F.Cu" signal) (31 "B.Cu" signal)) (net 0 "") (net 1 "A") '
                     f'{pad("A1", 5, 1)} {pad("A2", 15, 1)} {pad("A3", 10, 28)} {edge})')
    r = Router(_load_board(board), 0.1, "cpu")
    q, k = {p.ref: n for n, p in enumerate(r.b.pads)}, r.g.net_id["A"]
    j, two = r._pair(k, q["A1"], q["A2"]), r._pair(k, q["A2"], q["A3"])
    for o in (j, two):
        o["path"] = None
    r.jobs, r.by_net[k] = [j, two], [j, two]
    r.route_batch(r.jobs, 1.0, hard=True)
    r._refresh({k})
    long = r.g.pad_cells[q["A3"]]
    assert long[:, 1].min() < j["win"][0] and long[:, 1].max() >= j["win"][1]  # (the pad goes past the window at both ends)
    assert r._improve(time.monotonic(), 60) >= 1 and ("pad", q["A3"]) in j["att"]
    i0, i1, j0, j1 = j["win"]
    for c in (j["src"], j["dst"]):
        assert len(c) and (c[:, 1] >= i0).all() and (c[:, 1] < i1).all() and (c[:, 2] >= j0).all() and (c[:, 2] < j1).all()
    r.route_batch([j], 1.0, hard=True)
    assert j["path"] is not None and {tuple(j["path"][0]), tuple(j["path"][-1])} <= _cells(r, "A")


def test_an_end_outside_the_window_does_not_reach_the_card():
    # any other fault like that of issue 75: the search leaves out the cells outside the window. Where none is left, it says so
    C, CV = torch.ones(1, 1, 8, 8), torch.full((1, 8, 8), 5.0)
    cells = lambda *c: np.array([(0, *x) for x in c])  # noqa: E731
    j = {"net": 0, "win": (10, 18, 10, 18), "src": cells((9, 12), (11, 12), (30, 12)), "dst": cells((11, 16), (11, 18), (11, 9))}
    n = gridmod.STATS["outside"]
    path = gridmod.search(SimpleNamespace(L=1, device="cpu"), [j], C, CV)[0]
    assert tuple(path[0]) == (0, 11, 12) and tuple(path[-1]) == (0, 11, 16) and gridmod.STATS["outside"] == n + 4
    with pytest.raises(IndexError, match="no cell of its dst"):
        gridmod.search(SimpleNamespace(L=1, device="cpu"), [{**j, "dst": cells((11, 18))}], C, CV)


def _hanger(tmp_path):
    """The corridor of test_small_via.py: B's track runs straight through it, and has to move aside for A's smaller via. Pad B3 joins
    B by a short track that ends on the straight track, beside the place of the via."""
    r = _corridor(tmp_path, 0.8, _pad("B3", 4.55, 4.65, "B", layer="B.Cu"))
    k = r.g.net_id["B"]
    b3 = next(q for q, p in enumerate(r.b.pads) if p.ref == "B3")
    pads = [next(q for q, p in enumerate(r.b.pads) if p.ref == ref) for ref in ("B1", "B2")]
    one, two = r.by_net[k]
    one.update(r._pair(k, *pads))
    r.jobs, r.by_net[k] = [x for x in r.jobs if x is not two], [one]
    j, o = _open_a(r)
    assert o is one
    l, i, c = r.g.pad_cells[b3][0][0], *r.g.cell(4.55, 4.65)
    to = r.g.cell(4.55, 4.0)[0]
    o["path"] = np.array([(l, to, x) for x in range(r.g.cell(1, 4)[1], r.g.cell(11, 4)[1] + 1)])
    two["path"] = np.array([(l, y, c) for y in range(i, to - 1, -1)])
    r.jobs.append(two)
    r.by_net[k].append(two)
    r._refresh({k})
    return r, j, o, two


def test_a_track_that_another_one_ends_on_does_not_move_away(tmp_path):
    r, j, o, two = _hanger(tmp_path)
    assert r._hung(o).tolist() == [two["path"][-1].tolist()] and _open_pieces(r, "B") == 1
    small_via.connect(r, time.monotonic() + 100)
    assert _open_pieces(r, "B") == 1 and r._holds(o, two["path"][-1:])
    assert (j["path"] is None) == (r.small is None)


def test_an_end_on_a_pad_or_a_shared_via_counts_as_it_should(tmp_path):
    r, _, o, two = _hanger(tmp_path)
    end = two["path"][-1:]
    other = o["path"].copy()
    other[:, 1] += 3
    assert not r._holds({**o, "path": other, "_vias": None}, end) and not r._holds({**o, "path": None}, end)
    assert r._holds({**o, "path": other, "via_end": False, "_vias": (other, end + [1, 0, 0])}, end)  # a via joins all layers
    two["path"] = o["path"][:1]  # (on pad B1: it stays there when o moves)
    assert not len(r._hung(o))
