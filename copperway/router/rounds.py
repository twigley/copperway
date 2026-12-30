"""Many batches of a negotiation round in one call of the compiled core (rust/pcbroute-core/src/rounds.rs). The core keeps the paths, the vias
and the footprints of the nets in it and does the costs, the search, the footprints and the counts of each batch, with the same answers as
route.Router.route_batch one batch at a time. `fits` says which batches it can do; the router does the others itself. Nvidia only."""
from __future__ import annotations

import math
import os
import time

import numpy as np
import torch

from . import core as _core
from . import grid as gridmod

ON = os.environ.get("COPPERWAY_ROUND", "1") != "0"
ROOM = 256 << 20  # bytes of old footprints that may stay on the card (_tidy)
DESK, FEET = 4_000_000, 8_000_000  # room on the card: words of 4 bytes that go there, cells of new footprints (more if a batch needs it)


class Feet(dict):
    """Net -> its footprint (route.Router._net_foot). `later` keeps the parts, and the first one who asks for the net joins them: during the
    negotiation nobody does."""

    def later(self, k: int, parts: list) -> None:
        super().__setitem__(k, parts[0] if len(parts) == 1 else parts)

    def __getitem__(self, k):
        f = super().__getitem__(k)
        if isinstance(f, list):
            f = self[k] = torch.cat([t for t, _ in f]), torch.cat([v for _, v in f])
        return f

    def get(self, k, default=None):
        return self[k] if k in self else default

    def pop(self, k, *default):
        if k in self:
            self[k]
        return super().pop(k, *default)

    def items(self):
        return [(k, self[k]) for k in self]


def core(r):
    """The core, where it can do whole batches for router r, else None."""
    from . import route
    if not ON or not (route.BATCH_CORE and route.SKIP_BLOCKED and gridmod.BATCH and gridmod.TILES) or os.environ.get("COPPERWAY_CORE", "1") == "0":
        return None
    pc = r._foot_core()
    if not hasattr(pc, "route_batches") or r.apart is not None or r.occ_up is not None or r.neck_ban or r.g_track or r.g_via:
        return None
    return pc


def fits(r, batch) -> bool:
    """The core can do this batch: no widening pass, and all terminals inside their windows."""
    for j in batch:
        if j.get("fat") is not None:
            return False
        was = j.get("_inside")  # (the ends and the window seldom change)
        if was is None or was[0] is not j["win"] or was[1] is not j["src"] or was[2] is not j["dst"]:
            i0, i1, j0, j1 = j["win"]
            ok = all(len(c) and c[:, 1].min() >= i0 and c[:, 1].max() < i1 and c[:, 2].min() >= j0 and c[:, 2].max() < j1 for c in (j["src"], j["dst"]))
            was = j["_inside"] = j["win"], j["src"], j["dst"], ok
        if not was[3]:
            return False
    return True


def _now(j, box):
    """gridmod._old_path(j), for a path whose rows and columns are in `box`: first, last, first, last."""
    P, (i0, i1, j0, j1) = j["path"], j["win"]
    if not gridmod.BOUND or len(P) < 2 or box[0] < i0 or box[1] >= i1 or box[2] < j0 or box[3] >= j1:
        return None
    was = j.get("_ends")
    if was is None or was[0] is not P or was[1] is not j["src"] or was[2] is not j["dst"]:
        was = j["_ends"] = P, j["src"], j["dst"], bool((j["src"] == P[0]).all(1).any() and (j["dst"] == P[-1]).all(1).any())
    return P if was[3] else None


def _tidy(r) -> None:
    """The footprints of one call lie in one piece of memory, which stays as long as one of them does. When most of it is of no use any more,
    each footprint gets its own memory."""
    held, live = {}, 0
    for j in r.jobs:
        if (f := j.get("_foot")) is not None:
            for x in f[1]:
                s = x.untyped_storage()
                held[s.data_ptr()] = s.nbytes()
                live += 8 * len(x)
    if sum(held.values()) < 2 * live + ROOM:
        return
    for j in r.jobs:
        if (f := j.get("_foot")) is not None:
            j["_foot"] = f[0], tuple(x.clone() for x in f[1])
    for k, js in r.by_net.items():  # (the parts that wait in r.foot are the old ones)
        if k in r.foot:
            r.foot.later(k, [r._job_foot(j) for j in js if j["path"] is not None])


def _width(r, k: int) -> tuple:
    """A required width of net k in cells, and the address of the map of where it does not hold: on the card, and as bits."""
    if not r.must[k]:
        return 0, 0, 0
    return r.must[k], r._escape(k).data_ptr(), r._escape_bits(k).ctypes.data


def _span(r, j) -> tuple:
    """The rows and columns of j's path, and those that hold its footprint: first, last, first, last. Kept until the path changes."""
    c = j.get("_span")
    if c is None or c[0] is not j["path"]:
        (_, a, b), (_, y, z) = j["path"].min(0), j["path"].max(0)
        reach = r.k_pad if j.get("step") is not None else r._head(j)[1][2]  # (k_pad: no footprint reaches farther)
        c = j["_span"] = j["path"], (int(a), int(y), int(b), int(z)), (int(a) - reach, int(y) + reach, int(b) - reach, int(z) + reach)
    return c[1:]


def _maps_bytes(r, batches) -> int:
    """The room for the maps of the largest batch (rounds.rs `need`)."""
    L, most = r.g.L, 0
    for jobs, h, w in batches:
        B, up = len(jobs), lambda x: (x + 7) & ~7
        most = max(most, 3 * up(4 * B * L * h * w) + 3 * up(4 * B * h * w) + 64 * B * (h + w) * L + B * ((h + 31) // 32) * ((w + 31) // 32) * (2 * L + 1))
    return most


def run(r, pc, batches, pres: float, ask_first: bool, going) -> tuple[int, int]:
    """Routes `batches` ([jobs, height, width] each) in order until going() is false. Returns how many batches and how many paths."""
    from . import route
    g, dev, t0 = r.g, r.dev, time.monotonic()
    todo = {id(j) for jobs, _, _ in batches for j in jobs}
    nets = list(dict.fromkeys(j["net"] for jobs, _, _ in batches for j in jobs))
    for k in nets:  # (it grows: the path of a net's partner keeps it apart)
        if k in r.gap and r.gap[k][0] not in nets:
            nets.append(r.gap[k][0])
    kept = {p for p, _ in r.gap.values()}  # nets whose paths the core needs
    number, gaps = {k: n for n, k in enumerate(nets)}, {}
    cells, at, place, members = [], 0, {}, []
    rows, net_rows, kinds, kind_rows, tables, holes = [], [], {}, [], {}, []

    def put(c):
        nonlocal at
        cells.append(np.asarray(c).reshape(-1, 3))
        at += len(cells[-1])
        return at - len(cells[-1]), len(cells[-1])

    def gap(k):  # the partner, the offsets within the gap, their reach, and the cells where it does not hold
        if k not in r.gap:
            return -1, 0, 0, 0, 0
        partner, R = r.gap[k]
        if R not in gaps:
            off = route._disk_offsets_np(R)
            gaps[R] = *put(np.column_stack([np.zeros(len(off), int), off])), math.ceil(R)
        return number[partner], *gaps[R], r._pair_pads(k).data_ptr()
    for n, k in enumerate(nets):
        off = r._holes(k)[0]
        if id(off) not in tables:
            tables[id(off)] = len(holes)
            holes.append(put(np.column_stack([np.zeros(len(off), int), off])))
        ci = int(g.net_cls[k])
        net_rows.append((k, ci, r.seek[k], r.grow[ci], tables[id(off)], len(rows), len(r.by_net.get(k, [])), *_width(r, k), *gap(k)))
        for j in r.by_net.get(k, []):
            place[id(j)] = len(rows)
            members.append(j)
            has = j["path"] is not None
            foot = r._job_foot(j) if has else None
            box, span = _span(r, j) if has else (None, (0, 0, 0, 0))
            ft = (foot[0].data_ptr(), len(foot[0]), foot[1].data_ptr(), len(foot[1])) if has else (0, -1, 0, -1)
            vias, src, dst, old, was, kind, level = put(r._vias(j)), (0, 0), (0, 0), (0, 0), (0, -1), 0, 0
            if id(j) in todo:
                src, dst, level = put(j["src"]), put(j["dst"]), g.owner_vs[j.get("via_level", 0)].data_ptr()
                if has and (p := _now(j, box)) is not None:
                    old = put(p)
                b = j.get("blocked")
                if b is not None and b[0] == j["win"] and b[1] == j.get("via_level", 0) and b[2] is j["src"] and b[3] is j["dst"]:
                    was = put(np.frombuffer(b[4], np.int64))
                key, (head, length, reach) = r._head(j)
                if key not in kinds:
                    kinds[key] = len(kind_rows)
                    kind_rows.append((head.data_ptr(), int(length.max()), reach, *length.tolist()))
                kind = kinds[key] | int(r._via_cells(j)) << 32
            path = put(j["path"]) if has and k in kept else (0, 0)
            rows.append((n, *j["win"], *src, *dst, *old, bool(j.get("via_end")), *ft, *was, *vias, kind, level, *span, *path))
    if r._tht32 is None:
        r._tht32 = np.ascontiguousarray(r.tht_np, np.int32)
    lc = g.layer_cost.float().contiguous()
    keep = [torch.empty(_maps_bytes(r, batches), dtype=torch.uint8, device=dev), torch.empty(DESK, dtype=torch.int32, device=dev),
            torch.empty(FEET, dtype=torch.int64, device=dev)]
    chunks = []

    def alloc(n):  # (more memory for the core: it stays until the call ends)
        chunks.append(torch.empty(n, dtype=torch.int64, device=dev))
        return chunks[-1].data_ptr()
    board = dict(l=g.L, h=g.H, w=g.W, i16=g.owner_t.dtype == torch.int16, hist=r.hist.data_ptr(), layer_cost=lc.data_ptr(), owner_t=g.owner_t.data_ptr(),
                 owner_n=g.owner_n.data_ptr(), tht=g.tht.data_ptr(), tht_host=r._tht32.ctypes.data, occ_t=r.occ_t.data_ptr(), occ_v=r.occ_v.data_ptr(),
                 bits=r._bits.data_ptr(), via_cost=float(r.via_cost), pres=float(pres), tie=float(gridmod.TIE),
                 stream=torch.cuda.current_stream().cuda_stream, maps=keep[0].data_ptr(), maps_bytes=len(keep[0]), desk=keep[1].data_ptr(),
                 desk_words=DESK, feet=keep[2].data_ptr(), feet_cells=FEET,
                 deadline=None if gridmod.DEADLINE is None else gridmod.DEADLINE - time.monotonic())
    raw = lambda x: np.asarray(x, np.int64).tobytes()  # noqa: E731
    try:
        done, out, got, (passes, searched, searches, costs_s, search_s, foot_s) = pc.route_batches(
            board, raw(rows), raw(net_rows), raw(kind_rows), holes, np.concatenate(cells).astype(np.int32).tobytes(),
            raw([x for jobs, h, w in batches for x in (h, w, len(jobs), *(place[id(j)] for j in jobs))]), ask_first, going, alloc)
    except BaseException:
        # the connections are as before the call, so the counts must be too; and a call that stopped half way can leave bits
        r._bits = None
        r.occ_t.zero_(), r.occ_v.zero_()
        for k, f in r.foot.items():
            r._count(k, f, 1.0)
        raise
    t1 = time.monotonic()
    out, got = np.frombuffer(out, np.int64).reshape(-1, 9), np.frombuffer(got, np.int32).reshape(-1, 3).astype(np.int64)
    feet = iter(torch.split(chunks[-1], out[:, [5, 7]].ravel().tolist()) if out[:, [5, 7]].any() else [])  # (all in the last piece)
    at = found = 0
    changed = set()
    for i, state, np_, nv, _, _, _, _, nn in out.tolist():
        j = members[i]
        path, vias, near = got[at:at + np_], got[at + np_:at + np_ + nv], got[at + np_ + nv:at + np_ + nv + nn]
        at += np_ + nv + nn
        foot = next(feet, None), next(feet, None)
        j["tries"] = j.get("tries", 0) + 1
        if j["path"] is not None or state == 1:
            changed.add(j["net"])
        j["path"] = None
        j.pop("_foot", None)  # (its memory can go)
        if state == 0:
            r.prof["blocked_skips"] += 1
            continue
        j["unreachable"] = state == 3
        if state == 1:
            j["path"] = path
            j["_vias"], j["_foot"] = (path, vias), (path, foot)
            j.pop("blocked", None)
            found += 1
        elif state == 3:
            j["blocked"] = j["win"], j.get("via_level", 0), j["src"], j["dst"], near.tobytes()
    for k in changed:  # (the counts have them already)
        dict.pop(r.foot, k, None)
        parts = [r._job_foot(j) for j in r.by_net[k] if j["path"] is not None]
        if parts and isinstance(r.foot, Feet):
            r.foot.later(k, parts)
        elif parts:
            r.foot[k] = r._net_foot(k)
    r._rounds += 1
    if r._rounds % 32 == 0 and isinstance(r.foot, Feet):
        _tidy(r)
    now = time.monotonic()
    gridmod.STATS["relax_iters"] += passes
    gridmod.STATS["batches"] += searches
    gridmod.STATS["cells"] += searched
    r.prof["costs_s"] += costs_s
    r.prof["search_s"] += search_s
    r.prof["foot_s"] += foot_s + now - t1
    r.prof["round_s"] = r.prof.get("round_s", 0.0) + now - t0
    return done, found
