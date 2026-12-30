"""Own time of the steps after the negotiation. late.py SRC BOARD OUT BUDGET"""
import collections, functools, json, os, runpy, sys, time
from pathlib import Path
from copperway.router import route, rounds, small_via, grid as G
import torch
src, board, out, budget = sys.argv[1:5]; R = route.Router; route.SPARE = False
own, cnt, whole, st, t = collections.Counter(), collections.Counter(), collections.Counter(), ["other"], [time.perf_counter()]; on = [False]; ph = ["-"]
def sw(n):
    x = time.perf_counter(); own[ph[-1], st[-1]] += x - t[0]; t[0] = x; st.append(n) if n else st.pop()
def part(n, fn, phase=False):
    @functools.wraps(fn)
    def w(*a, **k):
        if phase: on[0] = True; sw(n); ph.append(n)
        else: sw(n)
        cnt[ph[-1], n] += 1; q = time.perf_counter()
        try: return fn(*a, **k)
        finally:
            if phase: whole[n] += time.perf_counter() - q; sw(None); ph.pop()
            else: sw(None)
    return w
for n in ("_legalise", "_repair_planes", "_straighten", "_couple", "_tune_pairs", "_improve", "_unvia", "_fatten", "_pull", "_tighten", "_last_try", "_share_vias", "_neck_repair", "_tune_groups", "_widen", "_spare_time"): setattr(R, n, part(n, getattr(R, n), True))
for n in ("route_batch", "_blockers", "_touching", "_refresh", "_costs", "_blocked_key", "_known_blocked", "_corridor", "_near_vias", "_job_foot", "_flat", "_occ", "_others", "_grow", "all_conflicts", "_keep", "_put_back", "_mark_feet", "_net_foot"): setattr(R, n, part(n, getattr(R, n)))
route.search = part("search", route.search); small_via.connect = part("small_via", small_via.connect, True)
run = R.run
def f(self, *a, **k):
    r = run(self, *a, **k); d = {}
    for (p, n), v in own.items(): d.setdefault(p, {})[n] = (round(v, 2), cnt[p, n])
    print("LATE", Path(board).stem, Path(src).name, "open", r["unrouted"], "late steps in all %.1f s" % sum(whole.values()))
    for p, v in whole.most_common(12): print("  %-15s %5.1f s x%d " % (p, v, cnt[p, p] or 1), dict(sorted(((n, x) for n, x in d.get(p, {}).items() if x[0] >= 0.05), key=lambda z: -z[1][0])[:11]))
    sys.stdout.flush(); os._exit(0)
R.run = f
sys.argv = ["compare_versions.py", "--child", "1", "0", board, out + ".d", "--budget", budget, "--plain"]
runpy.run_path(str(Path(src) / "scripts/compare_versions.py"), run_name="__main__")
