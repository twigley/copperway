"""Write the licence texts of the Rust crates that are linked into the compiled search core. The release ZIP holds the file.

usage: python scripts/rust_notices.py OUT.txt   (needs cargo, and a build of rust/pcbroute-core so that the crates are there)
"""
import json
import subprocess
import sys
from pathlib import Path

CRATE = Path(__file__).resolve().parents[1] / "rust" / "pcbroute-core"


def main(out: str) -> int:
    meta = json.loads(subprocess.run(["cargo", "metadata", "--locked", "--format-version", "1"], cwd=CRATE, check=True,
                                     capture_output=True, encoding="utf-8").stdout)
    parts, missing = [], []
    for p in sorted(meta["packages"], key=lambda p: p["name"]):
        if p["source"] is None:
            continue  # our own crate
        texts = sorted(f for f in Path(p["manifest_path"]).parent.iterdir()
                       if f.is_file() and f.name.upper().startswith(("LICENSE", "LICENCE", "COPYING", "NOTICE", "COPYRIGHT")))
        if not texts:
            missing.append(p["name"])
        head = f"{p['name']} {p['version']}\nLicence: {p['license']}\nSource: {p['repository'] or 'https://crates.io/crates/' + p['name']}"
        parts.append("\n\n".join([("=" * 100) + "\n" + head, *(f"--- {f.name}\n{f.read_text(encoding='utf-8', errors='replace').strip()}" for f in texts)]))
    intro = ("The compiled search core of Copperway (pcbroute_core) is built with these Rust packages. Their licences ask that these\n"
             "notices go with the compiled files. Copperway itself is under the licence in the file LICENSE.")
    Path(out).write_text("\n\n".join([intro, *parts]) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(parts)} packages", *(["without a licence file:", *missing] if missing else []))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
