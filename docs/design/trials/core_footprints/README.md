# Trial: footprints in the compiled core

Status: **added** (2026-12-28). The router spends half the time or less on footprints, and the routes stay the same. For developers.

**The question.** A footprint is the list of cells that a routed connection closes for other nets: its copper and the clearance around it. After each batch of searches, the router makes the footprints of
the changed nets again and corrects a count for each cell. This took about 200 small steps on the graphics card for each connection, and 17 to 27 % of the run on dense boards. Can one step of the
compiled core do it? ([Issue 78](https://github.com/twigley/copperway/issues/78))

## The change

The core marks the cells of a connection in a map with one bit for each cell of the board. So it lists each cell once and needs no sort. The counts use the same map (`foot_mark`, `foot_count` and `foot_clear` in
`rust/pcbroute-core/src/kernels.cu`).

- Only Nvidia cards use it. Other devices, and a core that was built before this change, use the old code.
- Nets with a required width and connections with a smaller via use the old code too.
- `COPPERWAY_FOOT=0` turns it off.

**The compiled core needs a new build.** A release before this change has the old one.

## The rule, written before the first board

1. The counts are equal after each batch on three boards.
2. The time for footprints falls by half or more.
3. `compare_versions.py stages` gives the same stages on four dense boards.

## Result

All three steps pass. A laptop card (8 GB) routed each board for 100 s with one net order. A separate run compared each update with the old code.

| Board | Updates compared | Differences | Time per batch, old | Time per batch, new |
|---|---|---|---|---|
| `machdyne-sechzig-mx2` | 1731 | 0 | 9.4 ms | 4.7 ms |
| `zynq-som-pinguz` | 762 | 0 | 15.4 ms | 4.2 ms |
| `ottercast-audio-v2` | 819 | 0 | 8.0 ms | 1.5 ms |

The stages are the same on `zynq-som-pinguz`, `cm4-baseboard`, `pocketmage-v36-keyboard` and `ottercast-audio-v2`.

The routes of each round stay the same, but the router reaches more rounds in the same time. So a dense board can end with another result than before. The number of batches in 100 s rose by 17 %, 41 % and 42 %.
These are single runs, so they do not show how many more connections close.

The test `test_core_footprints_match_torch` compares both ways on a small board.
