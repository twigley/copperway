"""How full would the batches of a round be, if connections whose last paths do not touch could share one?

    count.py child SRC ORDER BOARD OUT BUDGET    routes one board as trial.py does, and writes OUT/batches.jsonl
The routes stay as they are. After every third round the script groups the connections of the next round in three ways:
window (as now: windows apart), flat (last paths apart, all layers seen as one), layer (last paths apart on each layer).
A connection without a path counts with its whole window. Two connections of one net never share a batch in flat and layer."""
import json, math, runpy, sys, time
from pathlib import Path
import numpy as np
import torch


def group(jobs, L, clash, max_cells=24_000_000):
    """The loop of Router.route_batch, with another test for `apart`. Returns the batches as [indices, h, w]."""
    out = []
    for n, j in enumerate(jobs):
        h, w = j["win"][1] - j["win"][0], j["win"][3] - j["win"][2]
        for bt in reversed(out):
            hb, wb = max(bt[1], h), max(bt[2], w)
            if (len(bt[0]) + 1) * L * hb * wb <= max_cells and not clash[n, bt[0]].any():
                bt[0].append(n); bt[1], bt[2] = hb, wb
                break
        else:
            out.append([[n], h, w])
    return out


def main(src, order, board, out, budget):
    from copperway.router import route
    seen, spent, busy = [0], [0.0], [False]
    rows = open(out + ".batches.jsonl", "w")

    def trace(what, r):
        if what != "round":
            return
        seen[0] += 1
        if seen[0] % 3 != 1:
            return
        t = time.monotonic()
        jobs = [j for j, c in zip(r.jobs, r.all_conflicts()) if len(c) and j["path"] is not None and id(j) not in r.locked]
        jobs.sort(key=lambda j: (j["win"][1] - j["win"][0]) * (j["win"][3] - j["win"][2]))
        n, L, m = len(jobs), r.g.L, r.k_pad
        if n < 2:
            return
        far = (lambda a, c: max(m, r.apart.cells(a["net"], c["net"]))) if r.apart is not None else (lambda a, c: m)
        W = np.zeros((n, n), bool); N = np.zeros((n, n), bool)
        for a in range(n):
            for b in range(a):
                W[a, b] = W[b, a] = route._overlap(jobs[a]["win"], jobs[b]["win"], far(jobs[a], jobs[b]))
                N[a, b] = N[b, a] = jobs[a]["net"] == jobs[b]["net"]
        # tiles of q = m / 4 cells: paths nearer than m cells are at most 5 tiles apart. Never less strict than m, at most 1.5 m
        need, q = m, max(1, m // 4)
        R = -(-need // q)
        m = q
        th, tw = r.g.H // m + 3, r.g.W // m + 3
        cells = []
        for j in jobs:
            t3 = np.zeros((L, th, tw), bool)
            if j["path"] is None:
                i0, i1, j0, j1 = j["win"]; t3[:, i0 // m + 1:i1 // m + 2, j0 // m + 1:j1 // m + 2] = True
            else:
                p = np.asarray(j["path"]); t3[p[:, 0], p[:, 1] // m + 1, p[:, 2] // m + 1] = True
                for v in np.asarray(r._vias(j)).reshape(-1, 3):  # a via takes every layer
                    t3[:, int(v[-2]) // m + 1, int(v[-1]) // m + 1] = True
            cells.append(t3)
        def grow(x):  # every tile within R tiles, in both directions
            t = torch.as_tensor(x, dtype=torch.float32)
            t = t[None, None] if t.dim() == 2 else t[None]
            return torch.nn.functional.max_pool2d(t, 2 * R + 1, 1, R).numpy() > 0
        big3 = [set(np.flatnonzero(grow(c)).tolist()) for c in cells]; own3 = [set(np.flatnonzero(c).tolist()) for c in cells]
        big2 = [set(np.flatnonzero(grow(c.any(0))).tolist()) for c in cells]; own2 = [set(np.flatnonzero(c.any(0)).tolist()) for c in cells]
        P3 = N.copy(); P2 = N.copy()
        for a in range(n):
            for b in range(a):
                P3[a, b] = P3[b, a] = N[a, b] or not big3[a].isdisjoint(own3[b])
                P2[a, b] = P2[b, a] = N[a, b] or not big2[a].isdisjoint(own2[b])
        area = sum((j["win"][1] - j["win"][0]) * (j["win"][3] - j["win"][2]) for j in jobs)
        row = dict(round=seen[0], jobs=n, layers=L, m=need, mean_window=round(area / n))
        for name, clash in (("window", W), ("flat", P2), ("layer", P3)):
            g = group(jobs, L, clash)
            row[name] = len(g); row[name + "_fill"] = round(area / sum(len(b) * h * w for b, h, w in g), 3)
        spent[0] += time.monotonic() - t; row["spent"] = round(spent[0], 1)
        rows.write(json.dumps(row) + "\n"); rows.flush()

    # compare_versions.py sets route.TRACE itself: call this count from the log of the round, which it leaves alone
    first = route.Router.all_conflicts
    def all_conflicts(self, *a, **k):
        r = first(self, *a, **k)
        if sys._getframe(1).f_code.co_name == "_run" and not busy[0]:
            busy[0] = True
            try:
                trace("round", self)
            finally:
                busy[0] = False
        return r
    route.Router.all_conflicts = all_conflicts
    sys.argv = ["compare_versions.py", "--child", order, "0", board, out, "--budget", budget, "--plain"]
    runpy.run_path(str(Path(src) / "scripts/compare_versions.py"), run_name="__main__")


if __name__ == "__main__":
    main(*sys.argv[2:7])
