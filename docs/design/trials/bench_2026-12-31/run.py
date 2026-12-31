"""Easy and mid boards: each board of LIST with each seed, one at a time. Starts again where it stopped. easy.py SRC LIST OUT SEEDS..."""
import json, os, subprocess, sys, time
from pathlib import Path
SRC, LIST, B, SEEDS = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), [int(x) for x in sys.argv[4:]]
C = Path.home() / "routed/.work/corpus"; boards = {m["slug"]: C / m["slug"] / m["local_pcb"] for m in json.loads((C / "manifest.json").read_text())}
names = [x for x in LIST.read_text().split() if x]; rows = B / "rows.jsonl"; B.mkdir(parents=True, exist_ok=True)
done = {(r["slug"], r["seed"]) for r in map(json.loads, rows.read_text().splitlines())} if rows.exists() else set()
missing = [s for s in names if s not in boards or not boards[s].exists()]; print(len(names), "boards, missing:", missing, flush=True)
for seed in SEEDS:
    for slug in names:
        if (slug, seed) in done or slug in missing: continue
        out = B / "runs" / f"{slug}-{seed}"; out.parent.mkdir(exist_ok=True); t = time.time(); r = dict(slug=slug, seed=seed)
        try:
            with out.with_suffix(".log").open("w") as f:
                r["code"] = subprocess.run([sys.executable, "-P", str(SRC / "scripts/compare_versions.py"), "--child", str(seed), "0", str(boards[slug]), str(out), "--budget", "300"],
                                           env=dict(os.environ, PYTHONPATH=f"{SRC}/site:{SRC}"), stdout=f, stderr=subprocess.STDOUT, timeout=1500).returncode
        except subprocess.TimeoutExpired: r["code"] = "timeout"
        r["wall"] = round(time.time() - t, 1)
        try:
            p = json.loads((out / "report.json").read_text()); k = p.get("kicad_drc") or {}
            r.update(conn=p.get("connections"), open=p.get("unrouted"), kopen=k.get("unconnected"), capped=k.get("unconnected_capped"), rerr=k.get("routing_errors"), rtype=k.get("routing_by_type"),
                     ok=(p.get("result") or {}).get("ok"), why=(p.get("open_reasons") or {}).get("by_category"), search=(p.get("timing_s") or {}).get("route_and_repair"), vias=p.get("vias"),
                     length=(p.get("quality") or {}).get("length_mm"), fails=p.get("step_failures"), device=p.get("device"))
        except (OSError, ValueError) as e: r["error"] = type(e).__name__
        with rows.open("a") as f: f.write(json.dumps(r) + "\n")
    (B / f"SEED{seed}").write_text("0")
