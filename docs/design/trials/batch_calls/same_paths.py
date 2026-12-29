"""Each batch of a real run, step by step and in one call: the costs must be equal bit by bit, and each path must cost the same.
    real.py SRC BOARD OUT [SECONDS]     Also the time of both, and how often step by step gives another path than itself."""
import os, runpy, sys, time
from pathlib import Path
from copperway.router import route, grid as G
import numpy as np, torch
src, board, out = sys.argv[1:4]; END = float(sys.argv[4]) if len(sys.argv) > 4 else 150.0; t0 = None
N = dict(costs=0, cost_diff=0, batches=0, jobs=0, reach_diff=0, price_diff=0, path_diff=0, self_diff=0); T = dict(c_old=0.0, c_new=0.0, s_old=0.0, s_new=0.0); worst = 0.0
core = route.Router._costs; search = route.search

def tick(k, f):
    torch.cuda.synchronize(); q = time.perf_counter(); r = f(); torch.cuda.synchronize(); T[k] += time.perf_counter() - q; return r

def costs(self, *a, **k):
    global t0
    t0 = t0 or time.time(); r = {}
    for on in (False, True) if N["costs"] % 2 else (True, False):
        route.BATCH_CORE = on; r[on] = tick("c_new" if on else "c_old", lambda: core(self, *a, **k))
    N["costs"] += 1; N["cost_diff"] += not (torch.equal(r[0][0], r[1][0]) and torch.equal(r[0][1], r[1][1]))
    if N["costs"] % 500 == 0: show()
    if time.time() - t0 > END: show(); os._exit(0)
    return r[True]

def price(p, b, j, C, CV):
    if p is None: return None
    i0, _, j0, _ = j["win"]; q = torch.as_tensor(p - [0, i0, j0], device=C.device); a, z = q[:-1], q[1:]
    s = torch.where((a[:, 1] != z[:, 1]) & (a[:, 2] != z[:, 2]), 2 ** 0.5, 1.0) * C[b, z[:, 0], z[:, 1], z[:, 2]]
    s = torch.where(a[:, 0] != z[:, 0], CV[b, z[:, 1], z[:, 2]], s).double().sum().item()
    return s + (CV[b, q[-1, 1], q[-1, 2]].item() if j.get("via_end") else 0.0)

def both(g, jobs, C, CV, *a, **k):
    global worst
    r, u = {}, {}
    for on in ("old", "new", "again") if N["batches"] % 2 else ("new", "old", "again"):
        G.BATCH = on == "new"; f = lambda: search(g, jobs, C, CV, *a, **k)
        r[on] = tick("s_" + on, f) if on != "again" else f(); u[on] = [j["unreachable"] for j in jobs]
    N["batches"] += 1; same = lambda p, q: (p is None) == (q is None) and (p is None or np.array_equal(p, q))
    for b, j in enumerate(jobs):
        p, q = r["old"][b], r["new"][b]; N["jobs"] += 1; N["reach_diff"] += (p is None) != (q is None) or u["old"][b] != u["new"][b]
        N["path_diff"] += not same(p, q); N["self_diff"] += not same(p, r["again"][b])
        if p is not None and q is not None and not same(p, q):
            x, y = price(p, b, j, C, CV), price(q, b, j, C, CV); e = abs(x - y) / max(x, 1e-9); worst = max(worst, e); N["price_diff"] += e > 1e-4
    for b, j in enumerate(jobs): j["unreachable"] = u["new"][b]
    return r["new"]

def show():
    print("REAL", Path(board).stem, N, "worst price", f"{worst:.1e}", {k: f"{1000 * v / max(N['costs' if k[0] == 'c' else 'batches'], 1):.2f} ms" for k, v in T.items()}, flush=True)
route.Router._costs = costs; route.search = both
sys.argv = ["compare_versions.py", "--child", "1", "0", board, out, "--budget", "300", "--plain"]
runpy.run_path(str(Path(src) / "scripts/compare_versions.py"), run_name="__main__")
show()
