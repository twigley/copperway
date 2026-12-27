# Count: is an open connection too narrow, or crossed?

Status: **the idea of small moves is stopped** (2026-12-27). Small moves could open 42 % of the connections that other nets block, and the
rule asks for 50 % ([result](#result)). For developers.

**The question.** When the router gives up on a connection, is the space only too narrow, or is a track of another net across the way? Small
moves of tracks and parts can repair the first. They cannot repair the second. The answer decides about the idea of finishing a board with small moves.

## Method

The [script](count.py) reads finished boards of earlier trials. For each piece of a net that is not connected, it looks for a way to any other piece:

1. The pads and the board edge are fixed. The tracks and vias of other nets may each move aside by a distance *m*.
2. No way may cross the centre line of a track of another net, or go through its via.
3. The smallest *m* that opens a way gives the class. *m* is a part of the track pitch (track width plus clearance).

| Class | Meaning |
|---|---|
| `now` | A way is there without a move, with the margin of 0.012 mm that the router keeps for its grid |
| `margin` | A way is there without a move, but only without that margin |
| `quarter`, `half` | A way opens when each neighbour moves by at most a quarter or a half of the track pitch |
| `squeezed` | There is a way between the centre lines, but it needs larger moves |
| `crossed` | Each way crosses a track or a via of another net |
| `fixed` | There is no way past the pads and the edge, also without all other tracks |

The count is kind to the idea: it does not ask if the neighbours have room to move.

## The rule, written before the first run

Start with `ottercast-audio-v2`, `moteus-r5` and `zynq-som-pinguz`, then all saved boards. The connections that other nets block are `quarter`,
`half`, `squeezed` and `crossed`. (`margin` came later. It has one connection, and does not count.) Keep the idea of small moves only if at least 50 % of them are `quarter` or `half`, and also without the
board with the most open connections. Otherwise stop it.

## Result

The first three boards were not a clear stop, so we counted all 17 saved boards. Seven boards have no open connection in KiCad's check. The table has the other ten.

| Board | `now` | `margin` | `quarter` | `half` | `squeezed` | `crossed` | `fixed` | Small moves |
|---|---|---|---|---|---|---|---|---|
| `cm4-baseboard` | 20 | 0 | 12 | 10 | 5 | 0 | 0 | 22 of 27 |
| `fcd-0003-1s-xplorer64` | 7 | 0 | 8 | 3 | 0 | 0 | 0 | 11 of 11 |
| `glasgow-revc3` | 3 | 0 | 0 | 2 | 14 | 0 | 24 | 2 of 16 |
| `machdyne-kolsch` | 0 | 0 | 2 | 0 | 1 | 0 | 1 | 2 of 3 |
| `machdyne-sechzig-mx2` | 0 | 0 | 2 | 5 | 5 | 0 | 0 | 7 of 12 |
| `moteus-r5` | 2 | 0 | 2 | 7 | 4 | 1 | 4 | 9 of 14 |
| `ottercast-audio-v2` | 4 | 0 | 2 | 1 | 11 | 0 | 11 | 3 of 14 |
| `pocketmage-v36-keyboard` | 5 | 0 | 0 | 0 | 3 | 1 | 4 | 0 of 4 |
| `twistedfields-rp2040-base` | 2 | 0 | 3 | 1 | 11 | 0 | 0 | 4 of 15 |
| `zynq-som-pinguz` | 0 | 1 | 1 | 6 | 35 | 1 | 1 | 7 of 43 |
| **Total** | **43** | **1** | **32** | **35** | **89** | **3** | **45** | **67 of 159 (42 %)** |

Without `cm4-baseboard`, the board with the most open connections, it is 45 of 132 (34 %). Both numbers are under the limit of 50 %. The rows are in [rows.jsonl](rows.jsonl).

**What this means.**

- Few connections are crossed (3 of 159). Most need many neighbours to move far (89 of 159). That is work for the negotiation, not for a small repair at the end.
- The boards where small moves look good are mostly not the hard ones. `cm4-baseboard` ran out of its 300 s, so more time is the first thing to try there.
- The count is kind to the idea, because it does not ask if the neighbours have room. So the true share is lower.

**An error in the first version.** The first script let a way slip between two blocked cells that touch at a corner. The router does not allow
that. It also did not know the distances of holes. That version gave 59 %, which was a pass. We found the error because it gave 8 ways on
`zynq-som-pinguz` that the router could not find. With the correction, there are none.

**A limit of the count.** It looks for a way to any other piece of the net, and it permits the narrow track everywhere. The router connects two given
pads, and uses the narrow track beside fixed copper only. So a connection in `now` is not always one that the router missed. The
script also counts pieces that KiCad does not list, on `pocketmage-v36-keyboard` (4), `glasgow-revc3` (1) and `twistedfields-rp2040-base` (1).
