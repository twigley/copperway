"""Search from both ends, the best case: each side stops at half of the cost. Only the passes are timed, on 250 real batches. two.py SRC BOARD OUT"""
import os, runpy, sys, time
from pathlib import Path
from copperway.router import route, grid as G, core
import numpy as np, torch
src, board, out = sys.argv[1:4]; search = route.search; pc = core.load(); st = torch.cuda.current_stream().cuda_stream; t0 = [None]; R = []
def box(c, j, low, last): (_, r0, c0), (_, r1, c1) = c.min(0), c.max(0); i, k = j["win"][0], j["win"][2]; return [r0 - i, r1 - i, c0 - k, c1 - k, low, last]
def flat(j, c, H, W): return c[:, 0] * H * W + (c[:, 1] - j["win"][0]) * W + c[:, 2] - j["win"][2]
def relax(C, CV, starts, ends, bx, best):
    B, L, H, W = C.shape; cols = B * ((H + 31) // 32) * ((W + 31) // 32); T = max(map(len, ends)); tg = np.empty((B, T), np.int64)
    for b, e in enumerate(ends): tg[b, :len(e)], tg[b, len(e):] = e, e[0]
    D0 = torch.full((B, L * H * W), float("inf"), device="cuda")
    for b, s in enumerate(starts): D0[b, torch.as_tensor(s, device="cuda")] = 0
    D0 = D0.view(B, L, H, W); D0.masked_fill_(~torch.isfinite(C), float("inf")); tg = torch.as_tensor(tg, device="cuda"); ts = []
    for _ in range(2):  # the better of two
        D = D0.clone(); fl = torch.zeros(cols * (2 * L + 1), dtype=torch.uint8, device="cuda"); s = torch.zeros(5, dtype=torch.int32, device="cuda")
        x, be = torch.tensor(bx, dtype=torch.float32, device="cuda"), torch.tensor(best, dtype=torch.float32, device="cuda"); torch.cuda.synchronize(); q = time.perf_counter()
        n = pc.relax_tiles(D.data_ptr(), C.data_ptr(), CV.data_ptr(), x.data_ptr(), be.data_ptr(), fl.data_ptr(), fl[2 * L * cols:].data_ptr(), tg.data_ptr(), s.data_ptr(), B, L, H, W, T, 8, 8, 4, 9999, st)
        torch.cuda.synchronize(); ts.append(time.perf_counter() - q)
    return min(ts), n, be.cpu().numpy(), D
def price(p, b, j, C, CV):
    q = torch.as_tensor(np.asarray(p) - [0, j["win"][0], j["win"][2]], device="cuda"); a, z = q[:-1], q[1:]
    s = torch.where((a[:, 1] != z[:, 1]) & (a[:, 2] != z[:, 2]), 2 ** .5, 1.0) * C[b, z[:, 0], z[:, 1], z[:, 2]]; s = torch.where(a[:, 0] != z[:, 0], CV[b, z[:, 1], z[:, 2]], s).sum().item()
    return s + (CV[b, q[-1, 1], q[-1, 2]].item() if j.get("via_end") else 0.0)
def f(g, jobs, C, CV, *a, **k):
    t0[0] = t0[0] or time.time(); f.n = getattr(f, "n", 0) + 1
    if time.time() - t0[0] > 6 and f.n % 4 == 0 and C.shape[0] <= 24:
        C, CV = C.contiguous(), CV.contiguous(); B, L, H, W = C.shape; low = C.view(B, -1).amin(1).tolist(); S = [flat(j, G._in_window(j, "src"), H, W) for j in jobs]; E = [flat(j, G._in_window(j, "dst"), H, W) for j in jobs]
        lim = [price(p, b, j, C, CV) * 1.001 if (p := G._old_path(j)) is not None else float("inf") for b, j in enumerate(jobs)]
        t1, n1, best, _ = relax(C, CV, S, E, [box(j["dst"], j, low[b], float(bool(j.get("via_end")))) for b, j in enumerate(jobs)], lim)
        if np.isfinite(best).all():
            C2, V2 = torch.cat([C, C]), torch.cat([CV, CV]); r = [t1, n1]
            for lm in ([min(l, 1e30) for l in lim], best.tolist()):  # half of the cost of now (no path: no end), half of the best cost
                bx = [box(j["dst"], j, low[b], max(lm[b] / 2, 1.01)) for b, j in enumerate(jobs)] + [box(j["src"], j, low[b], max(lm[b] / 2, 1.01)) for b, j in enumerate(jobs)]
                t, n, _, D = relax(C2, V2, S + E, E + S, bx, [l * 1.001 for l in lm] * 2); r += [t, n]
            met = (D[:B] + D[B:]).view(B, -1).amin(1).cpu().numpy(); r.append(float(np.isfinite(met).mean())); r.append(max((j["win"][1] - j["win"][0]) for j in jobs)); R.append(r)
        if len(R) == 250:
            q = np.array(R); big = q[:, 0] >= np.median(q[:, 0]); s = lambda m, i: 1000 * q[m, i].mean()
            for name, m in (("all", big | True), ("longer half", big)):
                print("TWO", Path(board).stem, name, "one end %.2f ms %.1f passes | both, limit of now %.2f ms %.1f | both, best case %.2f ms %.1f | faster %.2f, best case %.2f | meet %.2f" % (
                    s(m, 0), q[m, 1].mean(), s(m, 2), q[m, 3].mean(), s(m, 4), q[m, 5].mean(), q[m, 0].sum() / q[m, 2].sum(), q[m, 0].sum() / q[m, 4].sum(), q[m, 6].mean()), flush=True)
            os._exit(0)
    return search(g, jobs, C, CV, *a, **k)
route.search = f
sys.argv = ["compare_versions.py", "--child", "1", "0", board, out + ".two", "--budget", "300", "--plain"]
runpy.run_path(str(Path(src) / "scripts/compare_versions.py"), run_name="__main__")
