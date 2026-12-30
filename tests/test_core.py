"""The Rust core (rust/pcbroute-core) gives bit-identical distances and paths to the Triton kernels in sweep.py."""
import json

import pytest
import torch

from copperway.router import core, sweep
from copperway.router.grid import TIE

pc = core.load() if torch.cuda.is_available() else None
pytestmark = pytest.mark.skipif(pc is None or sweep.triton is None or not sweep.available(torch.zeros(1, device="cuda") if torch.cuda.is_available()
                                                                   else torch.zeros(1)), reason="needs CUDA, Triton and pcbroute_core")


def _search(D, C, CV, rust: bool):
    B, L, H, W = D.shape
    stream = torch.cuda.current_stream().cuda_stream
    cache = {}
    for _ in range(500):
        flag = torch.zeros(5, dtype=torch.int32, device=D.device)  # (the core's kernels read a round state: done = [3])
        if not rust:
            sweep.relax(D, C, flag, cache)
            sweep.via(D, CV)
        else:
            if "T" not in cache:
                cache["T"] = C.transpose(-1, -2).contiguous()
                cache["Dt"] = torch.empty_like(cache["T"])
            Dt, Ct = cache["Dt"], cache["T"]
            Dt.copy_(D.transpose(-1, -2))
            for dx in (1, -1):
                pc.scan(Dt.data_ptr(), Ct.data_ptr(), flag.data_ptr(), B * L, W, H, H, dx, 0, stream)
            D.copy_(Dt.transpose(-1, -2))
            for dy, dx in ((1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                pc.scan(D.data_ptr(), C.data_ptr(), flag.data_ptr(), B * L, H, W, W + H - 1 if dx else W, dy, dx, stream)
            pc.via(D.data_ptr(), CV.data_ptr(), B, H * W, L, flag.data_ptr(), stream)
        if not int(flag[0].item()):
            return


@pytest.mark.parametrize("shape", [(1, 1, 7, 5), (3, 2, 40, 63), (2, 4, 130, 257), (1, 2, 300, 129)])
def test_rust_core_matches_triton(shape):
    B, L, H, W = shape
    g = torch.Generator(device="cuda").manual_seed(1)
    C = torch.rand(B, L, H, W, device="cuda", generator=g) * 3 + 1
    C[torch.rand(C.shape, device="cuda", generator=g) < 0.25] = float("inf")
    CV = torch.rand(B, H, W, device="cuda", generator=g) * 8 + 1
    D0 = torch.full_like(C, float("inf"))
    D0[:, 0, H // 2, W // 3] = 0.0
    start = torch.full((B,), (L - 1) * H * W + (H - 3) * W + (W - 2), dtype=torch.int64, device="cuda")
    maxlen = 4 * (H + W) * L
    Da, Db = D0.clone(), D0.clone()
    _search(Da, C, CV, rust=False)
    _search(Db, C, CV, rust=True)
    assert torch.equal(Da, Db)
    ca, na = sweep.trace(Da, C, CV, start, maxlen)
    cb = torch.empty((B, maxlen), dtype=torch.int64, device="cuda")
    nb = torch.empty((B,), dtype=torch.int64, device="cuda")
    pc.trace(Db.data_ptr(), C.data_ptr(), CV.data_ptr(), start.data_ptr(), cb.data_ptr(), nb.data_ptr(), B, H, W, maxlen,
             float(TIE), L, torch.cuda.current_stream().cuda_stream)
    assert torch.equal(na, nb) and all(torch.equal(ca[b, :na[b]], cb[b, :nb[b]]) for b in range(B))


def _wide_class(tmp_path):
    """The fixture with a user class: a required track width, a larger clearance and a larger via."""
    from pathlib import Path
    src = Path(__file__).parent / "fixtures" / "pic_programmer" / "pic_programmer.kicad_pcb"
    pro = json.loads(src.with_suffix(".kicad_pro").read_text())
    ns = pro["net_settings"]
    ns["classes"].append({"name": "Wide", "clearance": 0.3, "track_width": 0.8, "via_diameter": 2.0, "via_drill": 0.8})
    ns["netclass_patterns"] = [{"netclass": "Wide", "pattern": x} for x in ("*VCC*", "*VPP*", "*PC-CLOCK*")]
    out = tmp_path / src.name
    out.write_text(src.read_text())
    out.with_suffix(".kicad_pro").write_text(json.dumps(pro))
    return out


@pytest.mark.parametrize("hard", [False, True])
@pytest.mark.parametrize("classes", [False, True])
@pytest.mark.parametrize("pairs", [False, True])
def test_rust_costs_match_torch(monkeypatch, tmp_path, hard, classes, pairs):
    # a real board a few rounds in (occupancy, history, footprints, wide power nets): every batch's cost maps equal
    from pathlib import Path

    from copperway.router import board as bmod
    from copperway.router import route
    from copperway.router.route import Router
    src = Path(__file__).parent / "fixtures" / "pic_programmer" / "pic_programmer.kicad_pcb"
    if classes:
        src = _wide_class(tmp_path)
    b = bmod.load(src)
    r = Router(b, 0.1, "cuda")
    r.run(iters=3, budget_s=120, log=lambda *_: None)
    jobs = [j for j in r.jobs if j["path"] is not None]
    assert any(r.extra[j["net"]] for j in jobs), "the fixture should exercise a wider net"
    if classes:
        assert any(r.must[j["net"]] for j in jobs) and any(r.vgrow)
    if pairs:  # nets with the gap of a pair, and vias of another level
        ks = sorted({j["net"] for j in jobs})
        for a, c in list(zip(ks[::3], ks[1::3])):
            r.gap[a], r.gap[c] = (c, 4.3), (a, 4.3)
            r.b.rules.pair_gap[r.b.nets[a]] = r.b.rules.pair_gap[r.b.nets[c]] = 0.3
        for n, j in enumerate(jobs):
            j["via_level"] = n % 3
    for n in range(0, len(jobs), 7):
        batch = jobs[n:n + 7]
        monkeypatch.setenv("COPPERWAY_CORE", "0")
        Ca, CVa = r._costs(batch, 3.7, hard)
        monkeypatch.setenv("COPPERWAY_CORE", "1")
        for one_call in (False, True):
            monkeypatch.setattr(route, "BATCH_CORE", one_call)
            Cb, CVb = r._costs(batch, 3.7, hard)
            assert torch.equal(Ca, Cb) and torch.equal(CVa, CVb), one_call


@pytest.mark.skipif(not hasattr(pc, "foot_mark"), reason="needs a pcbroute_core with foot_mark")
@pytest.mark.parametrize("classes", [False, True])
def test_core_footprints_match_torch(monkeypatch, tmp_path, classes):
    """The footprints and the counts of the core are those of the torch code: a real board, some rounds in."""
    from pathlib import Path

    from copperway.router import board as bmod
    from copperway.router import route
    b = bmod.load(_wide_class(tmp_path) if classes else Path(__file__).parent / "fixtures" / "pic_programmer" / "pic_programmer.kicad_pcb")
    r = route.Router(b, 0.1, "cuda")
    calls = []
    marked = route.Router._foot_rows
    monkeypatch.setattr(route.Router, "_foot_rows", lambda self, j: calls.append(marked(self, j)) or calls[-1])
    r.run(iters=3, budget_s=120, log=lambda *_: None)
    assert any(c is not None for c in calls), "the core made no footprint"
    jobs = [j for j in r.jobs if j["path"] is not None]
    assert any(r.extra[j["net"]] for j in jobs), "the fixture should exercise a wider net"
    assert not classes or any(r.must[j["net"]] for j in jobs)
    kept = r.occ_t.clone(), r.occ_v.clone()

    def fresh(on, batch=False):  # all footprints and counts from the paths alone
        monkeypatch.setattr(route, "FOOT_CORE", on)
        monkeypatch.setattr(route, "BATCH_CORE", batch)
        r.foot = {}
        r.occ_t, r.occ_v = torch.zeros_like(r.occ_t), torch.zeros_like(r.occ_v)
        feet = []
        for j in jobs:
            j.pop("_foot", None)
            if not batch:
                feet.append([x.sort().values for x in r._job_foot(j)])
        r._refresh_nets(sorted({j["net"] for j in jobs}))
        if batch:
            feet = [[x.sort().values for x in r._job_foot(j)] for j in jobs]
        return feet, r.occ_t, r.occ_v

    old = fresh(False)
    for new in (fresh(True), fresh(True, batch=True)):
        for a, c in zip(old[0], new[0], strict=True):
            assert all(torch.equal(x, y) for x, y in zip(a, c))
        assert torch.equal(old[1], new[1]) and torch.equal(old[2], new[2])
        assert torch.equal(kept[0], new[1]) and torch.equal(kept[1], new[2])  # (and the run kept its counts right)
    assert int(r._bits.abs().max()) == 0


@pytest.mark.skipif(not hasattr(pc, "route_batches"), reason="needs a pcbroute_core with route_batches")
@pytest.mark.parametrize("kind", ["plain", "classes", "gap"])
def test_a_round_in_the_core_gives_the_same_board(monkeypatch, tmp_path, kind):
    """rounds.run and one batch at a time: the same paths, footprints, counts and marks after some rounds of a real board."""
    import numpy as np
    from pathlib import Path

    from copperway.router import board as bmod
    from copperway.router import rounds, route
    path = _wide_class(tmp_path) if kind == "classes" else Path(__file__).parent / "fixtures" / "pic_programmer" / "pic_programmer.kicad_pcb"
    run, done = rounds.run, []
    monkeypatch.setattr(rounds, "run", lambda *a: done.append(run(*a)) or done[-1])

    def routed(on):
        monkeypatch.setattr(rounds, "ON", on)
        r = route.Router(bmod.load(path), 0.1, "cuda")
        if kind == "gap":
            a, c = [k for k in r.by_net if not r.must[k]][:2]
            r.gap[a], r.gap[c] = (c, 4.3), (a, 4.3)
            r.b.rules.pair_gap[r.b.nets[a]] = r.b.rules.pair_gap[r.b.nets[c]] = 0.3
        jobs = list(r.jobs)
        for it in range(6):
            r.route_batch(jobs, 0.5 * 1.6 ** it, apart=it > 0)
            if it == 0:
                r._refresh({j["net"] for j in jobs})
        return r
    old, new = routed(False), routed(True)
    assert sum(n for n, _ in done) > 20, "the core did no round"
    for a, b in zip(old.jobs, new.jobs, strict=True):
        assert (a["path"] is None) == (b["path"] is None) and a.get("unreachable") == b.get("unreachable") and a["tries"] == b["tries"]
        assert (a.get("blocked") or [0] * 5)[4] == (b.get("blocked") or [0] * 5)[4]
        if a["path"] is not None:
            assert np.array_equal(a["path"], b["path"]) and np.array_equal(old._vias(a), new._vias(b))
            assert all(torch.equal(x.sort().values, y.sort().values) for x, y in zip(old._job_foot(a), new._job_foot(b)))
    assert torch.equal(old.occ_t, new.occ_t) and torch.equal(old.occ_v, new.occ_v)
    assert int(new._bits.abs().max()) == 0
    # a full card inside the call: the counts are as before it
    counts = new.occ_t.clone(), new.occ_v.clone()
    pc_run = pc.route_batches

    class Full:
        def __getattr__(self, name):
            return getattr(pc, name)

        def route_batches(self, *a):
            pc_run(*a)
            raise torch.OutOfMemoryError("full")
    b = [[[new.jobs[0]], *[new.jobs[0]["win"][x + 1] - new.jobs[0]["win"][x] for x in (0, 2)]]]
    with pytest.raises(torch.OutOfMemoryError):
        run(new, Full(), b, 1.0, False, lambda: True)
    assert torch.equal(counts[0], new.occ_t) and torch.equal(counts[1], new.occ_v)


@pytest.mark.skipif(not hasattr(pc, "touching"), reason="needs a pcbroute_core with touching")
@pytest.mark.parametrize("larger", [0, 2])
def test_core_finds_what_a_connection_touches(monkeypatch, larger):
    """`_touching` and `_others` of the core and of torch: the same connections and counts, in a board with conflicts."""
    from pathlib import Path

    from copperway.router import board as bmod
    from copperway.router import route
    r = route.Router(bmod.load(Path(__file__).parent / "fixtures" / "pic_programmer" / "pic_programmer.kicad_pcb"), 0.1, "cuda")
    r.route_batch(r.jobs, 0.5)  # (each one alone: many run into each other)
    r._refresh({j["net"] for j in r.jobs})
    if larger:
        monkeypatch.setattr(route.Router, "_via_cells", lambda self, j: larger)
    jobs = [j for j in r.jobs if j["path"] is not None]

    def both():
        return [r._touching(j) for j in jobs], [r._others(j["net"], j["win"]) for j in jobs]
    core_hits, core_counts = both()
    monkeypatch.setattr(route, "FOOT_CORE", False)
    hits, counts = both()
    assert sum(map(len, hits)) > 10
    for a, b in zip(core_hits, hits, strict=True):
        assert [id(x) for x in a] == [id(x) for x in b]
    for a, b in zip(core_counts, counts, strict=True):
        assert torch.equal(a[0], b[0]) and torch.equal(a[1], b[1])
    assert int(r._bits.abs().max()) == 0


@pytest.mark.skipif(not hasattr(pc, "relax_tiles"), reason="needs a pcbroute_core with relax_tiles")
@pytest.mark.parametrize("shape", [(1, 1, 7, 5), (3, 2, 40, 63), (2, 4, 130, 257), (1, 8, 300, 129), (5, 6, 64, 96)])
@pytest.mark.parametrize("seed", range(4))
def test_tiles_find_the_lowest_cost(shape, seed, monkeypatch):
    """The search in tiles gives each job a path with the cost of the full relaxation, or none where there is none."""
    from copperway.router import grid as gridmod
    B, L, H, W = shape
    g = torch.Generator(device="cuda").manual_seed(seed)
    C = torch.rand(B, L, H, W, device="cuda", generator=g) * 3 + 1
    C[torch.rand(C.shape, device="cuda", generator=g) < 0.05] = 400.0  # cells in conflict
    C[torch.rand(C.shape, device="cuda", generator=g) < (0.45 if seed == 3 else 0.2)] = float("inf")
    CV = torch.rand(B, H, W, device="cuda", generator=g) * 8 + 1
    CV[torch.rand(CV.shape, device="cuda", generator=g) < 0.7] = float("inf")
    pick = lambda n: torch.stack([torch.randint(k, (n,), device="cuda", generator=g) for k in (L, H, W)], 1).cpu().numpy()  # noqa: E731
    jobs = [{"net": 0, "win": (0, H, 0, W), "src": pick(3), "dst": pick(1 + 40 * b), "via_end": b % 2 == 1} for b in range(B)]
    fake = type("G", (), {"device": "cuda", "L": L})()

    def cost(b, p):
        if p is None:
            return None
        c = 0.0
        for q, r in zip(p[:-1], p[1:]):
            c += CV[b, r[1], r[2]].item() if q[0] != r[0] else C[b, r[0], r[1], r[2]].item() * (2 ** 0.5 if q[1] != r[1] and q[2] != r[2] else 1)
        return c + (CV[b, p[-1][1], p[-1][2]].item() if jobs[b]["via_end"] else 0.0)

    found, walks = {}, {}
    for tiles in (False, True, "one call"):
        monkeypatch.setattr(gridmod, "TILES", bool(tiles))
        monkeypatch.setattr(gridmod, "BATCH", tiles == "one call")
        js = [dict(j) for j in jobs]
        paths = gridmod.search(fake, js, C.clone(), CV.clone(), settle=True)
        walks[tiles] = paths
        found[tiles] = [(cost(b, p), j["unreachable"]) for b, (p, j) in enumerate(zip(paths, js))]
    for how in (True, "one call"):
        for (a, ua), (b, ub) in zip(found[False], found[how]):
            assert (a is None) == (b is None) and ua == ub, how
            assert a is None or b == pytest.approx(a, rel=1e-4), how
    for p, q in zip(walks[True], walks["one call"]):  # (tile_walk goes the way of trace)
        assert p is None or [tuple(x) for x in p] == [tuple(x) for x in q]


@pytest.mark.skipif(not hasattr(pc, "search_tiles"), reason="needs a pcbroute_core with search_tiles")
@pytest.mark.parametrize("seed", range(4))
def test_the_path_of_now_limits_the_search_and_changes_no_path(seed, monkeypatch):
    """A second search after the costs changed: the same paths with the limit and without it, also where the old path is not allowed any more."""
    from copperway.router import grid as gridmod
    B, L, H, W = 5, 3, 130, 161
    g = torch.Generator(device="cuda").manual_seed(seed)
    rand = lambda *s: torch.rand(*s, device="cuda", generator=g)  # noqa: E731
    C, CV = rand(B, L, H, W) * 3 + 1, rand(B, H, W) * 8 + 1
    C[rand(B, L, H, W) < 0.15] = float("inf")
    CV[rand(B, H, W) < 0.6] = float("inf")
    pick = lambda n: torch.stack([torch.randint(k, (n,), device="cuda", generator=g) for k in (L, H, W)], 1).cpu().numpy()  # noqa: E731
    jobs = [{"net": 0, "win": (0, H, 0, W), "src": pick(3), "dst": pick(1 + 9 * b), "via_end": b % 2 == 1} for b in range(B)]
    fake = type("G", (), {"device": "cuda", "L": L})()
    first = gridmod.search(fake, jobs, C.clone(), CV.clone())
    assert sum(p is not None and len(p) > 1 for p in first) >= 3
    for blocked in (0.0, 0.03):
        C2 = torch.where(rand(B, L, H, W) < 0.3, C * 2, C)
        C2[rand(B, L, H, W) < blocked] = float("inf")
        found = {}
        for on in (False, True):
            monkeypatch.setattr(gridmod, "BOUND", on)
            js = [{**j, "path": p} for j, p in zip(jobs, first)]
            assert not on or any(gridmod._old_path(j) is not None for j in js)
            found[on] = [None if p is None else p.tolist() for p in gridmod.search(fake, js, C2.clone(), CV.clone())]
        assert found[False] == found[True]
