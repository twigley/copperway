"""Real batches: the cost of each path of the core against the full relaxation. cost.py SRC BOARD OUT SECONDS"""
import json, os, runpy, sys, time
from pathlib import Path
from copperway.router import route, rounds, grid as G
import numpy as np, torch
rounds.ON = False; src, board, out = sys.argv[1:4]; END = float(sys.argv[4]); search = route.search; s = dict(t0=None, n=0, paths=0, none=0, other=0, dearer=0, cheaper=0, worst=0.0)
def price(p, b, j, C, CV):
    i0, _, j0, _ = j["win"]; q = torch.as_tensor(p - [0, i0, j0], device=C.device); a, z = q[:-1], q[1:]
    w = torch.where((a[:, 1] != z[:, 1]) & (a[:, 2] != z[:, 2]), 2 ** 0.5, 1.0) * C[b, z[:, 0], z[:, 1], z[:, 2]]
    return torch.where(a[:, 0] != z[:, 0], CV[b, z[:, 1], z[:, 2]], w).double().sum().item() + (CV[b, q[-1, 1], q[-1, 2]].item() if j.get("via_end") else 0.0)
def f(g, jobs, C, CV, *a, **k):
    if not isinstance(g, G.Grid): return search(g, jobs, C, CV, *a, **k)
    s["t0"] = s["t0"] or time.time(); s["n"] += 1
    if s["n"] % 4 or time.time() - s["t0"] < 4: return search(g, jobs, C, CV, *a, **k)
    G.TILES = False; old = search(g, [dict(j) for j in jobs], C.clone(), CV.clone(), settle=True); G.TILES = True; new = search(g, jobs, C, CV, *a, **k)
    for b, (p, q, j) in enumerate(zip(old, new, jobs)):
        s["none"] += (p is None) != (q is None)
        if p is None or q is None: continue
        x, y = price(p, b, j, C, CV), price(q, b, j, C, CV); s["paths"] += 1; s["other"] += not np.array_equal(p, q); r = y / x - 1 if x else 0; s["dearer"] += r > 1e-5; s["cheaper"] += r < -1e-5; s["worst"] = max(s["worst"], r)
    if time.time() - s["t0"] > END: print("COST", Path(board).stem, Path(src).name, {k: v for k, v in s.items() if k != "t0"}, flush=True); os._exit(0)
    return new
route.search = f
sys.argv = ["compare_versions.py", "--child", "1", "0", board, out + ".d", "--budget", "300", "--plain"]
runpy.run_path(str(Path(src) / "scripts/compare_versions.py"), run_name="__main__")
