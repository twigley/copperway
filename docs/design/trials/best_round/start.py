"""Issue 91: a real negotiation stops at set times. Legalisation runs from the last round and from the round with the fewest conflicts, then the
state comes back and the negotiation goes on. The clock of the run does not count the tests. start.py SRC BOARD OUT ORDER"""
import json, os, runpy, sys, time as T, types
from pathlib import Path
from copperway.router import route, grid as G
import numpy as np
src, board, out, order = sys.argv[1:5]; MARKS = [60, 90, 120, 150, 180, 210, 238]; LIMIT = 60
off = [0.0]; shim = types.SimpleNamespace(**{k: getattr(T, k) for k in dir(T) if not k.startswith("__")}); shim.monotonic = lambda: T.monotonic() - off[0]
for m in list(sys.modules.values()):
    if (getattr(m, "__name__", "") or "").startswith("copperway") and getattr(m, "time", None) is T: m.time = shim
s = dict(t0=None, best=None, at=0, n=0, marks=list(MARKS)); last = []
def bad_of(r):
    return [j for j, c in zip(r.jobs, r.all_conflicts()) if (len(c) and id(j) not in r.locked) or j["path"] is None]
def legal(r):
    bad = bad_of(r); n = len(bad)
    for j in r.jobs: j["end"] = {"clean": True}
    for j in bad: j["end"]["clean"] = False; j["path"] = None
    r._refresh({j["net"] for j in bad}); t = T.monotonic()
    r._legalise(sorted(bad, key=lambda q: len(q["src"]) + len(q["dst"])), 1000.0, False, lambda: T.monotonic() - t > LIMIT)
    return dict(bad=n, open=len(r._open()), s=round(T.monotonic() - t, 1))
def trace(stage, r):
    if stage != "round": return
    now = shim.monotonic(); s["t0"] = s["t0"] or now; e = now - s["t0"]; n = len(bad_of(r)); last.append(n); s["n"] += 1
    if s["best"] is None or n < s["best"]: s["best"], s["at"], s["snap"] = n, s["n"], {id(j): j["path"] for j in r.jobs}
    if not s["marks"] or e < s["marks"][0]: return
    m = s["marks"].pop(0); a = T.monotonic(); keep, hist, dl, prof, cb = r._keep(), r.hist.clone(), G.DEADLINE, dict(r.prof), r.on_batch
    G.DEADLINE = None; r.on_batch = None; res = {}
    for arm in ("last", "best") if len(s["marks"]) % 2 else ("best", "last"):
        if arm == "best":
            for j in r.jobs: j["path"] = s["snap"][id(j)]
            q = T.monotonic(); r._refresh(set(r.by_net)); res["back_s"] = round(T.monotonic() - q, 2)
        res[arm] = legal(r); r._put_back(keep); r.hist.copy_(hist)
    same = len(bad_of(r)); G.DEADLINE = dl; r.on_batch = cb; r.prof.clear(); r.prof.update(prof); off[0] += T.monotonic() - a
    row = dict(board=Path(board).parent.name if 0 else os.environ["SLUG"], src=Path(src).name, order=int(order), at=m, round=s["n"], best_round=s["at"], restored=same == n, now=n, **res)
    open(out, "a").write(json.dumps(row) + "\n"); print("PROBE", json.dumps(row), flush=True)
    if not s["marks"]: os._exit(0)
_was = route.Router._run
def _run(self, *a, **k):  # (compare_versions sets its own TRACE before this)
    route.TRACE = trace; return _was(self, *a, **k)
route.Router._run = _run
sys.argv = ["compare_versions.py", "--child", order, "0", board, out + ".d", "--budget", "300", "--plain"]
runpy.run_path(str(Path(src) / "scripts/compare_versions.py"), run_name="__main__")
