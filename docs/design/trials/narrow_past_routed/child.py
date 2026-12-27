# finished board, all copper fixed, only the open nets: arm "neck" as today, arm "full" without the narrow width
import sys, json
from copperway.router import route, board as bmod
arm, board, out, nets = sys.argv[1:5]
L = bmod.load
def load(*a, **k):
    b = L(*a, **k); print("WIDTHS track", b.rules.track, "neck", b.rules.neck, flush=True)
    if arm == "full": b.rules.neck = b.rules.track
    return b
bmod.load = load
sys.exit(route.main([board, out, "--budget", "120", "--plain", "-c", "none", "--keep-tracks", "all"] + sum((["--only-nets", n] for n in json.loads(nets)), [])))
