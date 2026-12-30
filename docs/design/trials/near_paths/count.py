"""What a smaller search area around the last route could give (issue 81), on each batch of a real run. area.py SRC BOARD OUT SECONDS
Changes nothing in the run: the result of the normal search is used."""
import json, os, runpy, sys, time
from pathlib import Path
from copperway.router import route, grid as G
import numpy as np, torch
src, board, out = sys.argv[1:4]; END = float(sys.argv[4]); M = (32, 16); t0 = None; R = route.Router; search = route.search
N = dict(batches=0, jobs=0, with_path=0, able=0, able_jobs=0, cells=0); T = dict(all=0.0, able=0.0); extra = [0.0]
X = {m: dict(t=0.0, dearer=0, none=0, worst=0.0, cells=0) for m in M}; Gr = {"now": 0, 32: 0, 16: 0, "jobs": 0, "rounds": 0}
def tick(f):
    torch.cuda.synchronize(); q = time.perf_counter(); r = f(); torch.cuda.synchronize(); return r, time.perf_counter() - q
def crop(j, m):
    P = G._old_path(j)
    if P is None: return None
    c = np.concatenate([P, j["src"], j["dst"]])[:, 1:]; i0, i1, j0, j1 = j["win"]; a, z = c.min(0) - m, c.max(0) + m + 1
    return max(i0, int(a[0])), min(i1, int(z[0])), max(j0, int(a[1])), min(j1, int(z[1]))
def price(p, b, j, C, CV):
    i0, _, j0, _ = j["win"]; q = torch.as_tensor(p - [0, i0, j0], device=C.device); a, z = q[:-1], q[1:]
    s = torch.where((a[:, 1] != z[:, 1]) & (a[:, 2] != z[:, 2]), 2 ** 0.5, 1.0) * C[b, z[:, 0], z[:, 1], z[:, 2]]
    s = torch.where(a[:, 0] != z[:, 0], CV[b, z[:, 1], z[:, 2]], s).double().sum().item()
    return s + (CV[b, q[-1, 1], q[-1, 2]].item() if j.get("via_end") else 0.0)
def f(g, jobs, C, CV, *a, **k):
    global t0
    if not isinstance(g, G.Grid): return search(g, jobs, C, CV, *a, **k)
    t0 = t0 or time.time(); wins = {m: [crop(j, m) for j in jobs] for m in M}
    keep = [dict(j) for j in jobs]; r, t = tick(lambda: search(g, jobs, C, CV, *a, **k)); u = [j["unreachable"] for j in jobs]
    B, L, H, W = C.shape; N["batches"] += 1; N["jobs"] += B; T["all"] += t; N["with_path"] += sum(w is not None for w in wins[32])
    if all(w is not None for w in wins[32]) and all(p is not None for p in r):
        N["able"] += 1; N["able_jobs"] += B; T["able"] += t; N["cells"] += B * L * H * W
        base = [price(p, b, j, C, CV) for b, (p, j) in enumerate(zip(r, jobs))]
        for m in M if N["able"] % 2 else M[::-1]:
            ws = wins[m]; h, w = max(x[1] - x[0] for x in ws), max(x[3] - x[2] for x in ws)
            c, v = torch.full((B, L, h, w), G.INF, device=C.device), torch.full((B, h, w), G.INF, device=C.device); js = []
            for b, (x, d) in enumerate(zip(ws, keep)):
                i, j = x[0] - d["win"][0], x[2] - d["win"][2]; hh, ww = x[1] - x[0], x[3] - x[2]
                c[b, :, :hh, :ww] = C[b, :, i:i + hh, j:j + ww]; v[b, :hh, :ww] = CV[b, i:i + hh, j:j + ww]; js.append({**d, "win": x})
            q, t = tick(lambda: search(g, js, c, v, *a, **k)); s = X[m]; s["t"] += t; s["cells"] += B * L * h * w
            for b, p in enumerate(q):
                if p is None: s["none"] += 1; continue
                e = price(p, b, js[b], c, v) / max(base[b], 1e-9) - 1; s["dearer"] += e > 2e-3; s["worst"] = max(s["worst"], e)
    for j, x in zip(jobs, u): j["unreachable"] = x
    if time.time() - t0 > END:
        n = N["able_jobs"]; s = T["able"] / T["all"]
        print("AREA", Path(board).stem, N, f"search {1000 * T['all'] / N['batches']:.2f} ms, share of time that can {s:.0%}", flush=True)
        for m in M: x = X[m]; print(f"  margin {m}: time {x['t'] / T['able']:.2f} of now, cells {x['cells'] / N['cells']:.2f}, dearer {x['dearer'] / n:.1%}, none {x['none'] / n:.2%}, worst +{x['worst']:.0%}", flush=True)
        print("  groups", Gr, flush=True); os._exit(0)
    return r
route.search = f
real = R.route_batch
def groups(self, jobs, win):
    m = self.k_pad; far = (lambda a, c: max(m, self.apart.cells(a["net"], c["net"]))) if self.apart is not None else (lambda a, c: m); bs = []
    size = lambda w: ((w[1] - w[0]), (w[3] - w[2]))
    for j in sorted(jobs, key=lambda j: np.prod(size(win(j)))):
        h, w = size(win(j))
        for bt in reversed(bs):
            hb, wb = max(bt[1], h), max(bt[2], w)
            if (len(bt[0]) + 1) * self.g.L * hb * wb <= 24_000_000 and not any(route._overlap(win(j), win(q), far(j, q)) for q in bt[0]):
                bt[0].append(j); bt[1], bt[2] = hb, wb; break
        else: bs.append([[j], h, w])
    return len(bs)
def rb(self, jobs, *a, **k):
    jobs = list(jobs)
    if k.get("apart") and len(jobs) > 1 and t0 is not None:
        Gr["rounds"] += 1; Gr["jobs"] += len(jobs); Gr["now"] += groups(self, jobs, lambda j: j["win"])
        for m in M:
            w = {id(j): crop(j, m) or j["win"] for j in jobs}; Gr[m] += groups(self, jobs, lambda j: w[id(j)])
    return real(self, jobs, *a, **k)
R.route_batch = rb
sys.argv = ["compare_versions.py", "--child", "1", "0", board, out + ".ar", "--budget", "300", "--plain"]
runpy.run_path(str(Path(src) / "scripts/compare_versions.py"), run_name="__main__")
