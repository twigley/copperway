"""Is an open connection too narrow, or crossed? python count.py out.jsonl board.kicad_pcb ... (see README.md)"""
import json
import sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from scipy import ndimage

from copperway.router import board as bmod, rejoin
from copperway.router.grid import FREE, Grid
from copperway.router.quality import _copper

MARGIN = 0.012  # mm: what the router keeps on top of each clearance, for its grid (grid.margin)
STEPS = ("now", None), ("margin", 0.0), ("quarter", 0.25), ("half", 0.5), ("squeezed", 9.0)
SIDES = ndimage.generate_binary_structure(2, 1)  # (a diagonal step needs both cells beside it free, so it adds no way)


def joined(free: np.ndarray, via: np.ndarray, src: np.ndarray, dst: np.ndarray) -> bool:
    """Is there a way from a src cell to a dst cell (layer, i, j) over free cells (L, H, W), with layer changes at via (H, W)?"""
    free = free.copy()
    for c in (src, dst):
        free[c[:, 0], c[:, 1], c[:, 2]] = True
    lab, n = np.zeros(free.shape, np.int64), 0
    for l in range(len(free)):
        a, m = ndimage.label(free[l], SIDES)
        lab[l] = np.where(a, a + n, 0)
        n += m
    at = lab[:, via]  # (L, spots): a via joins the areas of all layers
    pairs = np.concatenate([np.stack([at[0], at[l]], 1) for l in range(1, len(free))]) if len(free) > 1 else np.zeros((0, 2), int)
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    pairs = np.unique(pairs[(pairs > 0).all(1)], axis=0)
    _, root = connected_components(coo_matrix((np.ones(len(pairs)), pairs.T), shape=(n + 1, n + 1)), directed=False)
    return bool(np.intersect1d(root[lab[tuple(src.T)]], root[lab[tuple(dst.T)]]).size)


def room(g, r, net: str, tracks, vias) -> tuple:
    """How much room (mm, negative: too near) a track (L, H, W) and a via (H, W) of the net have to the tracks and vias of other nets,
    and the cells on their centre lines (L, H, W)."""
    t, v = np.full((g.L, g.H, g.W), 9.0), np.full((g.H, g.W), 9.0)
    line = np.zeros((g.L, g.H, g.W), bool)
    vd, vh = r.via(net)
    things = [([tuple(x[:2]), tuple(x[2:4])], x[4] / 2, (x[5],), x[6]) for x in tracks] + [([tuple(x[:2])], x[2] / 2, range(g.L), x[3]) for x in vias]
    for pts, w, layers, other in things:
        hole = r.via(other)[1] / 2 if len(pts) == 1 else None  # (the size of its class: a smaller via is rare)
        if other == net:  # its copper is no obstacle, but two holes keep their distance (the same spot is a shared via)
            if hole is not None:
                sl, d = g._line(pts, r.hole_to_hole + hole + vh / 2 + g.pitch)
                if sl is not None:
                    v[sl] = np.where(d > g.pitch, np.minimum(v[sl], d - r.hole_to_hole - hole - vh / 2), v[sl])
            continue
        clear = w + max(r.clr(net), r.clr(other))
        need = clear if hole is None else max(clear, hole + r.hole_clearance)  # for a track
        via = max(clear + vd / 2, w + r.hole_clearance + vh / 2)  # for a via
        if hole is not None:
            via = max(via, hole + r.hole_clearance + vd / 2, hole + r.hole_to_hole + vh / 2)
        sl, d = g._line(pts, max(via, need + r.neck / 2) + g.pitch)
        if sl is None:
            continue
        for l in layers:
            t[l][sl] = np.minimum(t[l][sl], d - need - r.neck / 2)
            line[l][sl] |= d <= (max(w, 0.71 * g.pitch) if len(pts) == 1 else 0.71 * g.pitch)
        v[sl] = np.minimum(v[sl], d - via)
    return t, v, line


def count(path: Path) -> list[dict]:
    b = bmod.load(path, "jlcpcb", keep="locked")
    r = b.rules
    g = Grid(b, r.pitch(), "cpu")
    tracks, vias, fills = _copper(path, b)
    out, router = [], SimpleNamespace(g=g, b=b)
    for net, k in g.net_id.items():
        parts = [c for p in rejoin.pieces(b, net, tracks, vias, fills) if len(c := rejoin._cells(router, k, p))]
        if len(parts) < 2:
            continue
        ci = g.net_cls[k]
        own = lambda m: (m == FREE) | (m == k)  # noqa: E731
        ft, fv = own(g.owner_n[ci].numpy()), own(g.owner_vs[-1][ci].numpy())
        t, v, line = room(g, r, net, tracks, vias)
        pitch = r.track + r.clearance
        least = lambda m: MARGIN if m is None else -m * pitch  # noqa: E731
        for n, src in enumerate(parts[1:], 1):  # (the first piece is the largest)
            dst = np.concatenate(parts[:n] + parts[n + 1:])
            kind = next((name for name, m in STEPS if joined(ft & (t >= least(m)) & ~line, fv & (v >= least(m)) & ~line.any(0), src, dst)), None)
            if kind is None:
                kind = "crossed" if joined(ft, fv, src, dst) else "fixed"
            out.append({"board": path.parent.name if path.parent.name else path.stem, "net": net, "piece": n, "class": kind})
    return out


if __name__ == "__main__":
    with open(sys.argv[1], "a", encoding="utf-8") as f:
        for p in map(Path, sys.argv[2:]):
            rows = count(p)
            for row in rows:
                f.write(json.dumps(row) + "\n")
            f.flush()
            print(p.parent.name, len(rows), dict(Counter(x["class"] for x in rows)), flush=True)
