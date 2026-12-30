"""Each round of a real negotiation in both ways, from the same state: rounds.run and one batch at a time. same.py SRC BOARD OUT SECONDS"""
import json, os, runpy, sys, time
from pathlib import Path
from copperway.router import route, rounds, grid as G
import numpy as np, torch
src, board, out = sys.argv[1:4]; END = float(sys.argv[4]); R = route.Router; rb = R.route_batch; t0 = None
S = dict(rounds=0, batches=0, core_batches=0, jobs=0, path=0, foot=0, count=0, marks=0, found=0); T = [0.0, 0.0]; run = rounds.run; P = [{}, {}]; swap = [False]; warm = [0]
def counted(*a, **k):
    r = run(*a, **k); S["core_batches"] += r[0]; return r
rounds.run = counted
def snap(r): return [(j, dict(j)) for j in r.jobs], dict(r.foot), r.occ_t.clone(), r.occ_v.clone()
def back(r, s):
    for j, d in s[0]: j.clear(); j.update(d)
    r.foot.clear(); r.foot.update(s[1]); r.occ_t.copy_(s[2]); r.occ_v.copy_(s[3]); r._nv.clear()
def sync(): torch.cuda.synchronize(); return time.perf_counter()
def part(r, old, fn):
    a = dict(r.prof); x = fn()
    for k, v in r.prof.items(): P[old][k] = round(P[old].get(k, 0) + v - a.get(k, 0), 2)
    return x
def both(self, jobs, pres, *a, **k):
    global t0
    if not k.get("apart") or rounds.core(self) is None: return rb(self, jobs, pres, *a, **k)
    t0 = t0 or time.time(); k = {**k, "until": None}; s = snap(self); q = sync(); first = swap[0]; swap[0] = not first; rounds.ON = not first; n1 = part(self, first, lambda: rb(self, jobs, pres, *a, **k)); T[first] += sync() - q; bt = G.STATS["batches"]
    new = snap(self); back(self, s); rounds.ON = first; q = sync()
    try: n2 = part(self, not first, lambda: rb(self, jobs, pres, *a, **k))
    finally: rounds.ON = True
    T[not first] += sync() - q; S["rounds"] += 1; S["batches"] += G.STATS["batches"] - bt; S["jobs"] += len(jobs); S["found"] += n1 != n2
    S["count"] += int((self.occ_t != new[2]).sum()) + int((self.occ_v != new[3]).sum())
    for (j, d) in new[0]:
        p, o = d["path"], j["path"]
        S["path"] += not ((p is None and o is None) or (p is not None and o is not None and np.array_equal(p, o)))
        S["marks"] += (d.get("blocked", 0) and d["blocked"][4]) != (j.get("blocked", 0) and j["blocked"][4]) or bool(d.get("unreachable")) != bool(j.get("unreachable")) or d.get("tries") != j.get("tries")
        if o is not None and "_foot" in d and "_foot" in j and d["_foot"][0] is not j["_foot"][0]:
            S["foot"] += any(not torch.equal(x.sort()[0], y.sort()[0]) for x, y in zip(d["_foot"][1], j["_foot"][1]))
    if time.time() - t0 > END:
        row = dict(board=Path(board).stem, **S, new_s=round(T[0], 2), old_s=round(T[1], 2), ratio=round(T[1] / T[0], 3), new=P[0], old=P[1]); open(out, "a").write(json.dumps(row) + "\n"); print(row, flush=True); os._exit(0)
    return n2
R.route_batch = both
sys.argv = ["compare_versions.py", "--child", "1", "0", board, out + ".d", "--budget", "300", "--plain"]
runpy.run_path(str(Path(src) / "scripts/compare_versions.py"), run_name="__main__")
