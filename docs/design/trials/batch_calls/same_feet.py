"""Each footprint update of a real run, as before and in one go: the counts and the cells must be equal. feet.py SRC BOARD OUT [SECONDS]"""
import os, runpy, sys, time
from pathlib import Path
from copperway.router import route
import torch
src, board, out = sys.argv[1:4]; END = float(sys.argv[4]) if len(sys.argv) > 4 else 100.0; R = route.Router; real = R._refresh_nets; t0 = None
N = dict(updates=0, nets=0, count_diff=0, cell_diff=0, bits_left=0); T = {False: 0.0, True: 0.0}
def occ(r): return [r.occ_t, r.occ_v, *(r.occ_up or ())]
def both(self, nets):
    global t0
    nets = list(nets); t0 = t0 or time.time(); js = [j for k in nets for j in self.by_net.get(k, [])]
    was = {k: self.foot[k] for k in nets if k in self.foot}; feet = [j.get("_foot") for j in js]; start = [o.clone() for o in occ(self)]; res = {}
    for on in (False, True) if N["updates"] % 2 else (True, False):
        for k in nets: self.foot.pop(k, None)
        self.foot.update(was)
        for j, f in zip(js, feet): j.pop("_foot", None) if f is None else j.__setitem__("_foot", f)
        for o, s in zip(occ(self), start): o.copy_(s)
        route.BATCH_CORE = on; torch.cuda.synchronize(); q = time.perf_counter(); real(self, nets); torch.cuda.synchronize(); T[on] += time.perf_counter() - q
        res[on] = [o.clone() for o in occ(self)], {k: self.foot.get(k) for k in nets}
        if self._bits is not None: N["bits_left"] += bool(self._bits.any())
    route.BATCH_CORE = True; N["updates"] += 1; N["nets"] += len(nets); N["count_diff"] += not all(map(torch.equal, res[True][0], res[False][0]))
    for k in nets:
        a, b = res[True][1][k], res[False][1][k]
        N["cell_diff"] += (a is None) != (b is None) or (a is not None and not all(torch.equal(x.unique(), y.unique()) for x, y in zip(a, b)))
    if N["updates"] % 300 == 0: show()
    if time.time() - t0 > END: show(); os._exit(0)
def show(): print("FEET", Path(board).stem, N, f"before {1000 * T[False] / N['updates']:.2f} ms, one go {1000 * T[True] / N['updates']:.2f} ms", flush=True)
R._refresh_nets = both
sys.argv = ["compare_versions.py", "--child", "1", "0", board, out, "--budget", "300", "--plain"]
runpy.run_path(str(Path(src) / "scripts/compare_versions.py"), run_name="__main__"); show()
