"""Each call of the changed late steps in both ways. samelate.py SRC BOARD OUT BUDGET"""
import collections, os, runpy, sys, time
from pathlib import Path
from copperway.router import route, route_old, grid as G
import numpy as np, torch
src, board, out, budget = sys.argv[1:5]; R, O = route.Router, route_old.Router; n, bad, T = collections.Counter(), collections.Counter(), collections.defaultdict(lambda: [0.0, 0.0])
def tick(f):
    torch.cuda.synchronize(); q = time.perf_counter(); r = f(); torch.cuda.synchronize(); return r, time.perf_counter() - q
def both(name, same, every=1):
    new, old = getattr(R, name), getattr(O, name)
    def f(self, *a, **k):
        n[name] += 1
        if n[name] % every: return new(self, *a, **k)
        (x, tx), (y, ty) = tick(lambda: new(self, *a, **k)), tick(lambda: old(self, *a, **k)); T[name][0] += tx; T[name][1] += ty; bad[name] += not same(x, y); return x
    setattr(R, name, f)
both("_touching", lambda x, y: len(x) == len(y) and all(a is b for a, b in zip(x, y)))
both("_others", lambda x, y: all(torch.equal(a, b) for a, b in zip(x, y)))
both("all_conflicts", lambda x, y: all(np.array_equal(a, b) for a, b in zip(x, y)), 5)
pull = R._pull
def f(self, t0, budget_s):
    dl, G.DEADLINE = G.DEADLINE, None
    try: return h(self, t0, budget_s)
    finally: G.DEADLINE = dl
def h(self, t0, budget_s):
    keep = self._keep(); (a, ta) = tick(lambda: pull(self, t0, 1e9)); P = [None if j["path"] is None else j["path"].copy() for j in self.jobs]; occ = self.occ_t.clone(); self._put_back(keep)
    (b, tb) = tick(lambda: O._pull(self, t0, 1e9)); T["_pull"][0] += ta; T["_pull"][1] += tb; n["_pull"] += 1
    bad["_pull"] += a != b or not torch.equal(occ, self.occ_t) or any((p is None) != (j["path"] is None) or p is not None and not np.array_equal(p, j["path"]) for p, j in zip(P, self.jobs)); return b
R._pull = f; run = R.run
def g(self, *a, **k):
    r = run(self, *a, **k); print("SAME", Path(board).stem, {x: (n[x], "bad", bad[x], "new %.2f old %.2f s" % tuple(T[x])) for x in n}, flush=True); os._exit(0)
R.run = g
sys.argv = ["compare_versions.py", "--child", "1", "0", board, out + ".d", "--budget", budget, "--plain"]
runpy.run_path(str(Path(src) / "scripts/compare_versions.py"), run_name="__main__")
