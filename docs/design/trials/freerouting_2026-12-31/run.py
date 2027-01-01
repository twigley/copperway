"""Freerouting on the boards of LIST: run.py LIST. Prepared, exported and read by KiCad 10, judged as Copperway's own runs."""
import json, os, re, shutil, subprocess, sys, time
from collections import Counter
from pathlib import Path
from copperway.router import route as R, board as bmod
from copperway.verify import drc_kicad
H = Path.home(); C = H / "routed/.work/corpus"; W = Path(os.environ["WORK"])  # a folder on the Windows drive; OURS = H / "bench_easy/out/runs"
M = {m["slug"]: C / m["slug"] / m["local_pcb"] for m in json.loads((C / "manifest.json").read_text())}
for f in (H / "bench_easy/corpus4").rglob("*.kicad_pcb"): M.setdefault(f.relative_to(H / "bench_easy/corpus4").parts[0], f)  # the four boards kept apart
KP = "/mnt/c/Program Files/KiCad/10.0/bin/python.exe"; w = lambda p: subprocess.run(["wslpath", "-w", str(p)], capture_output=True, text=True).stdout.strip()
def kpy(*a): r = subprocess.run([KP, w(W / "kicad_side.py"), a[0], *map(w, a[1:])], capture_output=True, text=True, timeout=60, cwd=W); print("  ", (r.stdout.strip() or r.stderr[-400:]).splitlines()[-1:], flush=True); return r.returncode
os.environ["COPPERWAY_REFILL_POURS"] = "1"  # pours are filled again round the new tracks, as in our own runs
old = {r["slug"]: r for r in map(json.loads, (W / "rows_nofill.jsonl").read_text().splitlines())} if (W / "rows_nofill.jsonl").exists() else {}
rows = W / "rows.jsonl"; done = {json.loads(l)["slug"] for l in rows.read_text().splitlines()} if rows.exists() else set()
for slug in Path(sys.argv[1]).read_text().split():
  try:
      if slug in done: continue
      src, d = M[slug], W / slug; d.mkdir(exist_ok=True); print(slug, flush=True); r = dict(slug=slug)
      inp, unr, out, dsn, ses = d / "input.kicad_pcb", d / "unrouted.kicad_pcb", d / "routed.kicad_pcb", d / "b.dsn", d / "b.ses"
      shutil.copy(src, inp); mine = next(p for o in (OURS, H / "bench_easy/out4/runs") for p in (o / f"{slug}-0").glob("*.kicad_pcb"))
      r["same_project"] = json.loads(mine.with_suffix(".kicad_pro").read_text()) == json.loads(src.with_suffix(".kicad_pro").read_text()) if src.with_suffix(".kicad_pro").exists() else None
      for x in (inp, unr, out):
          for e in (".kicad_pro", ".kicad_dru"):
              if mine.with_suffix(e).exists(): shutil.copy(mine.with_suffix(e), x.with_suffix(e))
      if slug in old and ses.stat().st_size: r.update({k: old[slug][k] for k in ("code", "seconds")})
      else:
        up = subprocess.run([KP.replace("python.exe", "kicad-cli.exe"), "pcb", "upgrade", w(inp)], capture_output=True, text=True, timeout=120); r["upgrade"] = up.returncode
        for f in (dsn, ses): f.write_text("")  # (wslpath needs a file)
        unr.write_text(""); out.write_text("")
        r["prep"] = kpy("prep", inp, unr, dsn); shutil.copy(dsn, H / "fr_cmp/b.dsn"); (H / "fr_cmp/b.ses").unlink(missing_ok=True); t = time.time()
        log = H / f"fr_cmp/{slug}.log"
        with log.open("w") as f:
            try: r["code"] = subprocess.run([str(H / "fr_cmp/java/bin/java"), "-Djava.awt.headless=true", "-Xmx8g", "-jar", str(H / "tools/freerouting/freerouting-2.6.0.jar"), "-de", "b.dsn", "-do", "b.ses",
                "--gui.enabled=false", "--api_server.enabled=false", "--usage_and_diagnostic_data.disable_analytics=true", "--router.job_timeout=00:05:00"], cwd=H / "fr_cmp", stdout=f, stderr=subprocess.STDOUT, timeout=420).returncode
            except subprocess.TimeoutExpired: r["code"] = "timeout"
        r["seconds"] = round(time.time() - t, 1)
      if slug not in old and (H / "fr_cmp/b.ses").exists(): shutil.copy(H / "fr_cmp/b.ses", ses)
      if ses.stat().st_size:
          r["read"] = kpy("read", unr, ses, out)
          b = bmod.load(inp, "jlcpcb", keep="locked"); D = drc_kicad.run_drc(out, save=True); was = drc_kicad.run_drc(inp)
          new, routing = R.drc_new_and_routing(D.errors, was.errors, R.input_copper(inp, b.rules))
          r.update(kopen=len(D.unconnected), capped=D.unconnected_capped, rerr=len(routing), rtype=dict(Counter(v["type"] for v in routing)), vias=len(re.findall(r"^\s*\(via\b", out.read_text(encoding="utf-8"), re.M)))
      print("  ", r, flush=True)
      with rows.open("a") as f: f.write(json.dumps(r) + "\n")
  except subprocess.TimeoutExpired as e: print("   SKIPPED: it hangs", str(e)[-40:], flush=True)
print("ALL DONE")
