"""Time of each kernel in SECONDS of negotiation, and the gaps between them. pas.py SRC BOARD OUT SECONDS (after 5 s, one profile)"""
import collections, json, os, runpy, sys, time
from pathlib import Path
from copperway.router import route, rounds, grid as G
import torch
from torch.profiler import ProfilerActivity, profile
src, board, out = sys.argv[1:4]; END = float(sys.argv[4]); s = dict(t0=None, p=None, n=0, it=0); run = rounds.run
def f(*a):
    now = time.monotonic(); s["t0"] = s["t0"] or now
    if s["p"] is None and now - s["t0"] > 5: s["p"] = profile(activities=[ProfilerActivity.CUDA]); s["p"].__enter__(); s["n"], s["it"], s["w"] = G.STATS["batches"], G.STATS["relax_iters"], time.monotonic()
    r = run(*a)
    if s["p"] is not None and time.monotonic() - s["w"] > END:
        torch.cuda.synchronize(); wall = time.monotonic() - s["w"]; p = s["p"]; p.__exit__(None, None, None); n = G.STATS["batches"] - s["n"]
        ev = sorted((e.start_ns(), e.duration_ns(), e.name()) for e in p.profiler.kineto_results.events() if e.duration_ns() > 0 and str(e.device_type()).endswith("CUDA"))
        k, c, gaps, end, after = collections.Counter(), collections.Counter(), collections.Counter(), None, "start"
        for t, d, name in ev:
            k[name[:28]] += d; c[name[:28]] += 1
            if end is not None and t > end: gaps[after[-34:] + " > " + name[-34:]] += t - end
            if end is None or t + d > end: end, after = t + d, name
        d=[]; run_=[]
        for t, u, name in ev:
            if name.startswith("tile_relax"): run_.append(u/1000)
            elif name.startswith("tile_walk"): d.append(run_); run_=[]
        import statistics as st
        q=lambda v,p: round(sorted(v)[int(p*(len(v)-1))],1)
        by=[[r[i] for r in d if len(r)>i] for i in range(40)]
        print("PASS", "median by pass", [round(st.median(v),1) for v in by if v], "last of each", q([r[-1] for r in d if r],.5), q([r[-1] for r in d if r],.9), flush=True)
        ms = lambda x: round(x / 1e6 / n, 3)
        row = dict(board=Path(board).stem, searches=n, passes=round((G.STATS["relax_iters"] - s["it"]) / n, 1), wall=round(1000 * wall / n, 2), busy=ms(sum(k.values())), gap=ms(sum(gaps.values())),
                   kernels={x: (ms(v), round(c[x] / n, 1)) for x, v in k.most_common(12)}, gaps={x: ms(v) for x, v in gaps.most_common(9)})
        open(out, "a").write(json.dumps(row) + "\n"); os._exit(0)
    return r
rounds.run = f
sys.argv = ["compare_versions.py", "--child", "1", "0", board, out + ".d", "--budget", "300", "--plain"]
runpy.run_path(str(Path(src) / "scripts/compare_versions.py"), run_name="__main__")
