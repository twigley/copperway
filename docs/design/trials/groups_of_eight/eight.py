"""Issue 80: groups of 8 on one picture of the board, against the groups of today. eight.py SRC BOARD OUT [SECONDS]"""
import json, os, runpy, sys, time
from pathlib import Path
from copperway.router import route
import numpy as np, torch
src, board, out = sys.argv[1:4]; END = float(sys.argv[4]) if len(sys.argv) > 4 else 90.0
R = route.Router; real = R.route_batch; s = dict(t0=None, calls=0, busy=False); N = dict(rounds=0, conns=0, now_s=0.0, now_groups=0, eight_s=0.0, eight_groups=0, clash=0, found=0)
live = R._search_live
def cl(self, *a, **k):
    if s["busy"]: N["now_groups"] += 1
    return live(self, *a, **k)
R._search_live = cl
def sync(): torch.cuda.synchronize(); return time.perf_counter()
def hits(self, g, f, p, V):  # does path p (its vias V) run into the footprint f?
    a = torch.as_tensor(p[:, 0] * g.H * g.W + p[:, 1] * g.W + p[:, 2], device=self.dev)
    if torch.isin(a, f[0]).any(): return True
    return len(V) > 0 and bool(torch.isin(torch.as_tensor(V[:, 1] * g.W + V[:, 2], device=self.dev), f[1]).any())
def eight(self, jobs, pres):
    g, L = self.g, self.g.L; js = sorted(jobs, key=lambda j: (j["win"][1] - j["win"][0]) * (j["win"][3] - j["win"][2])); groups = [[]]; box = (0, 0)
    for j in js:
        h, w = j["win"][1] - j["win"][0], j["win"][3] - j["win"][2]; nb = max(box[0], h), max(box[1], w)
        if groups[-1] and (len(groups[-1]) == 8 or (len(groups[-1]) + 1) * L * nb[0] * nb[1] > 24_000_000): groups.append([]); nb = h, w
        groups[-1].append(j); box = nb
    for G in groups:
        flags = [(j.get("unreachable"), j["path"], j.get("_foot")) for j in G]
        t = sync(); C, CV = self._costs(G, pres, False); res = route.search(g, G, C, CV); N["eight_s"] += sync() - t; N["eight_groups"] += 1
        for j, p in zip(G, res): j["path"] = p; j.pop("_foot", None)
        t = sync(); pc = self._foot_core(); self._mark_feet(pc, [j for j in G if j["path"] is not None]); N["eight_s"] += sync() - t
        # (the two counts for each net, as in _refresh: out and in again, so that the counts stay as they are)
        t = sync()
        for k in {j["net"] for j in G}:
            if k in self.foot:
                for sg in (-1.0, 1.0): self._later = None; self._count(k, self.foot[k], sg)
        N["eight_s"] += sync() - t
        done = []
        for j, p in zip(G, res):
            if p is None: continue
            N["found"] += 1; V = self._vias(j)
            if any(q["net"] != j["net"] and hits(self, g, self._job_foot(q), p, V) for q in done): N["clash"] += 1; continue
            done.append(j)
        for j, (u, p, f) in zip(G, flags):
            j["unreachable"], j["path"] = u, p; j.pop("_foot", None)
            if f is not None: j["_foot"] = f
def rb(self, jobs, pres, hard=False, max_cells=24_000_000, apart=False, couple=False, until=None):
    s["t0"] = s["t0"] or time.time(); test = apart and not hard and len(jobs) >= 8 and s["calls"] % 5 == 0; s["calls"] += apart
    if test:
        js = [j for j in jobs if not self._known_blocked(j) and (j["win"][1] - j["win"][0]) * (j["win"][3] - j["win"][2]) <= route.CORRIDOR_CELLS]
        if len(js) >= 8:
            eight(self, js, pres); s["busy"] = True; t = sync(); a = real(self, js, pres, hard, max_cells, apart, couple, until); N["now_s"] += sync() - t; s["busy"] = False
            N["rounds"] += 1; N["conns"] += len(js); ids = {id(j) for j in js}; rest = [j for j in jobs if id(j) not in ids]
            if time.time() - s["t0"] > END: show(); os._exit(0)
            return a + (real(self, rest, pres, hard, max_cells, apart, couple, until) if rest else 0)
    if time.time() - s["t0"] > END and N["rounds"]: show(); os._exit(0)
    return real(self, jobs, pres, hard, max_cells, apart, couple, until)
def show(): print("EIGHT", json.dumps({"board": Path(board).stem, **{k: round(v, 3) for k, v in N.items()}}), flush=True)
R.route_batch = rb
sys.argv = ["compare_versions.py", "--child", "1", "0", board, out + ".8", "--budget", "300", "--plain"]
runpy.run_path(str(Path(src) / "scripts/compare_versions.py"), run_name="__main__"); show()
