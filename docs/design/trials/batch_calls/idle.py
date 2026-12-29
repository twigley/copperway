"""How much of the negotiation the graphics card does nothing (issue 82).

    idle.py SRC BOARD OUT [SECONDS]

Turns of 3 s: one with torch.profiler on, one with it off. The profiler gives the time of each kernel, those of the core included.
The turns without it show how much it slows the run. The run ends after SECONDS (240) of negotiation, with one JSON line."""
import collections, functools, json, os, runpy, sys, time
from pathlib import Path
from copperway.router import route
from copperway.router import grid as G
import torch
from torch.profiler import ProfilerActivity, profile

src, board, out = sys.argv[1:4]; END = float(sys.argv[4]) if len(sys.argv) > 4 else 240.0; TURN = 3.0
now = time.time_ns
marks, stack = [], ["other"]  # (time, the part of the program that runs from then on)
state = dict(t0=None, prof=None, at=0.0, n=0, w0=0)
on = dict(wall=0.0, n=0, busy=0.0, copy=0.0, idle=collections.Counter(), host=collections.Counter(), kern=collections.Counter(), count=collections.Counter(), calls=0)
off = dict(wall=0.0, n=0, host=collections.Counter())


def part(name, fn):
    @functools.wraps(fn)
    def w(*a, **k):
        stack.append(name); marks.append((now(), name))
        try:
            return fn(*a, **k)
        finally:
            stack.pop(); marks.append((now(), stack[-1]))
    return w


def spans(a, b):
    """[(start, end, part)] between a and b."""
    m = [(max(t, a), p) for t, p in marks if t < b] or [(a, stack[-1])]
    return [(t, u, p) for (t, p), (u, _) in zip(m, m[1:] + [(b, "")]) if u > t]


def close():
    """End this turn and add it up."""
    torch.cuda.synchronize(); b = now(); a = state["w0"]; sp = spans(a, b); p = state["prof"]
    d = on if p else off
    d["wall"] += (b - a) / 1e9; d["n"] += state["n"]
    for t, u, q in sp:
        d["host"][q] += (u - t) / 1e9
    if p is None:
        return
    p.stop(); iv = []
    for e in p.profiler.kineto_results.events():
        if "CUDA" not in str(e.device_type()):
            on["calls"] += e.name().startswith(("cuLaunch", "cudaLaunch"))
            continue
        s, n = e.start_ns(), e.duration_ns(); name = e.name()
        if s + n <= a or s >= b or n <= 0:
            continue
        iv.append((max(s, a), min(s + n, b))); on["kern"][name[:70]] += n / 1e9; on["count"][name[:70]] += 1
        if name.startswith("Mem"):
            on["copy"] += n / 1e9
    iv.sort(); free, end = [], a
    for s, e in iv:
        if s > end:
            free.append((end, s))
        end = max(end, e)
    if b > end:
        free.append((end, b))
    on["busy"] += (b - a - sum(e - s for s, e in free)) / 1e9
    k = 0
    for s, e in free:  # what the program did while the card had no work
        while k and sp[k][0] > s:
            k -= 1
        while k < len(sp) and sp[k][1] <= s:
            k += 1
        q = k
        while q < len(sp) and sp[q][0] < e:
            on["idle"][sp[q][2]] += (min(e, sp[q][1]) - max(s, sp[q][0])) / 1e9; q += 1


def finish():
    r = dict(board=Path(board).stem, on_s=round(on["wall"], 2), on_batches=on["n"], off_s=round(off["wall"], 2), off_batches=off["n"], busy_s=round(on["busy"], 2),
             copy_s=round(on["copy"], 2), launches=on["calls"], idle_by_part={k: round(v, 2) for k, v in on["idle"].most_common()},
             host_on={k: round(v, 2) for k, v in on["host"].most_common()}, host_off={k: round(v, 2) for k, v in off["host"].most_common()},
             kernels=[(k, round(v, 3), on["count"][k]) for k, v in on["kern"].most_common(40)], kernels_s=round(sum(on["kern"].values()), 2))
    with open(out, "a") as f:
        f.write(json.dumps(r) + "\n")
    print("RESULT", json.dumps(r)[:400], flush=True); os._exit(0)


def turn():
    """Before each batch: does a new turn start?"""
    t = time.monotonic()
    if state["t0"] is None:
        state["t0"] = t
    elif t - state["at"] < TURN:
        state["n"] += 1
        return
    else:
        close()
        if t - state["t0"] > END:
            finish()
    state["prof"] = profile(activities=[ProfilerActivity.CUDA]) if state["prof"] is None else None
    if state["prof"]:
        state["prof"].start()
    torch.cuda.synchronize(); marks[:] = [(now(), stack[-1])]
    state.update(at=time.monotonic(), n=1, w0=now())


R = route.Router
live = R._search_live
def _search_live(self, *a, **k):
    turn(); return live(self, *a, **k)
R._search_live = part("batch", _search_live)
for n, name in (("_costs", "costs"), ("_refresh", "footprints"), ("_blocked_key", "keys"), ("_note_blocked", "keys"), ("all_conflicts", "conflicts"),
                ("route_batch", "grouping"), ("_corridor", "corridor")):
    setattr(R, n, part(name, getattr(R, n)))
route.search = part("search: prepare and read back", route.search)
G._tiles = part("search: tiles", G._tiles)
G.sweep.trace = part("search: trace", G.sweep.trace)
sys.argv = ["compare_versions.py", "--child", "1", "0", board, out + ".d", "--budget", "300", "--plain"]
runpy.run_path(str(Path(src) / "scripts/compare_versions.py"), run_name="__main__")
print("the run ended before the measurement", flush=True)
if state["t0"]:
    finish()
