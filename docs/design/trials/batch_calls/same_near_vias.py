"""Each cost call of a real run, the cells beside other vias from Python and from the core: equal bit by bit? nv.py SRC BOARD OUT SECONDS"""
import os, runpy, sys, time
from pathlib import Path
from copperway.router import route
import torch
src, board, out = sys.argv[1:4]; END = float(sys.argv[4]); t0 = None
pc = route._core.load(); new = pc.near_vias; R = route.Router; core = R._costs_batch
N = dict(calls=0, differ=0, with_vias=0); T = dict(old=0.0, new=0.0); used = [0]
def counted(*a): used[0] += 1; return new(*a)
def costs(self, pc_, jobs, rows, ot, ov, C, CV, *a):
    global t0
    t0 = t0 or time.time(); r = {}; keep = self._near_now; used[0] = 0
    for w in ("old", "new") if N["calls"] % 2 else ("new", "old"):
        if w == "new": pc.near_vias = counted; self._near_now = keep
        else:
            if hasattr(pc, "near_vias"): del pc.near_vias
            self._near_now = None
        torch.cuda.synchronize(); q = time.perf_counter()
        r[w] = core(self, pc_, jobs, rows.copy(), ot, ov, C.clone(), CV.clone(), *a)
        torch.cuda.synchronize(); T[w] += time.perf_counter() - q
    self._near_now = keep; N["calls"] += 1; N["with_vias"] += used[0] > 0
    N["differ"] += not (torch.equal(r["old"][0], r["new"][0]) and torch.equal(r["old"][1], r["new"][1]))
    if time.time() - t0 > END:
        print("NEAR", Path(board).stem, N, {k: "%.2f ms" % (1000 * v / N["calls"]) for k, v in T.items()}, flush=True); os._exit(0)
    return r["new"]
R._costs_batch = costs
sys.argv = ["compare_versions.py", "--child", "1", "0", board, out + ".nv", "--budget", "300", "--plain"]
runpy.run_path(str(Path(src) / "scripts/compare_versions.py"), run_name="__main__")
