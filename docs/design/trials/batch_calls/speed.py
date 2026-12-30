"""How far the negotiation gets in SECONDS of a normal run. speed.py SRC BOARD OUT SECONDS"""
import json, os, runpy, sys, time
from pathlib import Path
from copperway.router import route, grid as G
src, board, out = sys.argv[1:4]; END = float(sys.argv[4]); R = route.Router; ac = R.all_conflicts; s = dict(t0=None, b=0, r=0, marks=[])
def f(self):  # (once after each round)
    x = ac(self); now = time.monotonic(); n = G.STATS["batches"]
    if s["t0"] is None: s["t0"], s["b"] = now, n; return x
    s["r"] += 1; s["marks"].append((round(now - s["t0"], 3), n - s["b"]))
    if now - s["t0"] > END:
        row = dict(board=Path(board).stem, src=Path(src).name, rounds=s["r"], marks=s["marks"], prof={k: round(v, 2) for k, v in self.prof.items()}, passes=G.STATS["relax_iters"])
        open(out, "a").write(json.dumps(row) + "\n"); os._exit(0)
    return x
R.all_conflicts = f
sys.argv = ["compare_versions.py", "--child", "1", "0", board, out + ".d", "--budget", "300", "--plain"]
runpy.run_path(str(Path(src) / "scripts/compare_versions.py"), run_name="__main__")
