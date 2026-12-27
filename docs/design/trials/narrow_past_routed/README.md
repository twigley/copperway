# Count: narrow tracks past routed copper

Status: **not worth a change** (2026-12-27). The limit costs 1 of 242 open connections on ten boards. For developers.

**The question.** Beside pads and kept copper, the router can use a narrower track (the "neck"). Beside copper that it has just routed, it
always keeps room for the full width. How many connections stay open because of this?

**Where it comes from.** One run of `moteus-r5` left a piece of a cut `+3V` pour open. A track of 2.6 mm joins the piece, and KiCad accepts
it. The track passes a via of another net where only the neck fits. We did not see the search fail during that run. This cause is what is
left after the other causes: the step saw both pieces, and it finds the way when the same copper comes from the file. Six more runs of the
board did not leave a `+3V` connection open.

## Method

1. Take finished boards of earlier trials.
2. Keep all copper, so that the router reads it as fixed copper.
3. Route only the nets with an open connection, for at most 120 s.
4. Do this with the neck, and again with the neck as wide as the track. The [script](child.py) sets the width.

The difference between the two is the effect of the neck. KiCad counts the open connections.

## Result

| Board | Open before | With the neck | Without the neck |
|---|---|---|---|
| `fcd-0003-1s-xplorer64` | 18 | 15 | 16 |
| `ottercast-audio-v2` | 29 | 27 | 27 |
| `cm4-baseboard` | 47 | 38 | 38 |
| Seven other boards | 148 | 148 | 148 |
| **Total** | **242** | **228** | **229** |

No run adds a routing error. The rows are in [rows.jsonl](rows.jsonl).

**What this means.** The neck wins one connection, so the search stays as it is. The other 13 connections close without it. Nine of them
are on `cm4-baseboard`, where the reason of every open connection is `time`: 300 s is too short for its 1,426 connections.
