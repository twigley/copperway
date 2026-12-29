# Trial: the search in tiles

Status: **added** (2026-12-29). The search is about 2 times faster, and most dense boards close more connections. `moteus-r5` failed at first and passes in a [second run](#the-second-run-of-moteus-r5).
It also passes [the last comparison](#the-last-comparison) before `main`. For developers.

**The question.** Cut the search window into tiles of 32 x 32 cells. The graphics card copies a tile into its fast memory, relaxes it there and writes it back. A tile runs again only when something changed at
its side. Does the router close more connections in the same time? ([Issue 77](https://github.com/twigley/copperway/issues/77))

The search finds paths with the lowest cost, as before. But of two paths with an equal cost it can choose the other one, so the routes change.

## The rule, written before the first board

1. On 24 saved searches: the lowest cost each time, and at least 2 times faster than the search that [loads 16 cells at once](../load_ahead/README.md).
2. Three dense boards, three orders, 300 s: at least 1.5 times as many rounds, and the total of open connections is not higher.
3. 14 boards, three orders. The total is not higher. No board gets worse by more than the larger of 0.5 and the spread of the old version, in open connections or in routing errors.

## Result

**Step 1 passes:** 2.3 times faster on the 24 searches, always the lowest cost.

**Step 2 failed at first, then passed.** In the first trial no board did 1.5 times as many batches, and the total went from 92.3 to 95.0. The footprint updates hid the gain. The second trial had the
[faster footprints](../core_footprints/README.md) in both versions: 1.55 to 1.84 times as many rounds, and 89.0 to 69.7 open connections.

**Step 3 fails.** Both versions have the faster footprints. The card is a laptop card (8 GB).

| Board | Open, old | Open, tiles | Routing errors, old | Routing errors, tiles |
|---|---|---|---|---|
| `cm4-baseboard` | 44, 35, 28 | 25, 10, 17 | 0, 0, 0 | 0, 0, 0 |
| `cynthion` | 14, 14, 14 | 14, 14, 14 | 2, 0, 0 | 2, 0, 0 |
| `fcd-0003-1s-xplorer64` | 5, 9, 10 | 0, 0, 0 | 0, 0, 0 | 0, 0, 0 |
| `glasgow-revc3` | 29, 27, 29 | 29, 28, 28 | 0, 0, 0 | 0, 0, 0 |
| `healthypi-move-main` | 2, 2, 2 | 2, 3, 2 | 0, 0, 0 | 0, 0, 0 |
| `machdyne-kolsch` | 2, 5, 2 | 3, 4, 4 | 0, 0, 0 | 0, 0, 0 |
| `machdyne-sechzig-mx2` | 11, 9, 15 | 9, 10, 3 | 0, 0, 0 | 0, 0, 0 |
| `moteus-r5` | 14, 14, 10 | 25, 17, 13 | 0, 0, 0 | 0, 0, 0 |
| `mushak-micromouse` | 0, 0, 0 | 0, 0, 0 | 0, 0, 0 | 0, 0, 0 |
| `otter-iron` | 0, 0, 0 | 0, 0, 0 | 0, 0, 2 | 2, 2, 0 |
| `ottercast-audio-v2` | 27, 30, 30 | 30, 29, 25 | 0, 0, 0 | 0, 0, 1 |
| `pocketmage-v36-keyboard` | 8, 8, 9 | 8, 10, 8 | 18, 18, 18 | 18, 17, 18 |
| `twistedfields-rp2040-base` | 7, 7, 11 | 6, 9, 10 | 0, 0, 0 | 0, 0, 0 |
| `zynq-som-pinguz` | 44, 53, 48 | 31, 37, 35 | 0, 0, 0 | 0, 0, 0 |

- **The total falls** from 209.3 to 170.7 open connections (-18.5 %). Most of it is `cm4-baseboard`, `zynq-som-pinguz` and `fcd-0003-1s-xplorer64`.
- **`moteus-r5` fails:** the mean goes from 12.7 to 18.3. The spread of the old version is 4. It got about 1.5 times as many batches, so the time is not the cause.
  In the run with 25, the graphics card stopped, and the last steps did not run ([second run](#the-second-run-of-moteus-r5)).
- **Routing errors:** 19.3 before and 20.0 after, inside the rule. The two errors of `otter-iron` occur with both versions, in different orders. They come from a fault in how the router reads trapezoid
  pads, not from the tiles.

The rows are in [rows.jsonl](rows.jsonl), and those of the first trial of step 2 are in [rows_first.jsonl](rows_first.jsonl).

## The second run of `moteus-r5`

The run with 25 open connections stopped the graphics card in the step "removing vias" ([issue 75](https://github.com/twigley/copperway/issues/75)). The steps that join pieces of pours did not run. So that run was not fair.
A fault in the router is a probable cause, and its fix is now in both versions.

**The rule, written before the run:** 8 orders. The mean does not rise by more than the larger of 0.5 and the spread of the old version, and not by more than 2.0. The routing errors do not rise.

| Version | Open, 8 orders | Mean | Routing errors |
|---|---|---|---|
| Old | 15, 15, 15, 13, 14, 11, 15, 11 | 13.6 | 0 |
| Tiles | 13, 14, 15, 12, 14, 10, 14, 10 | 12.8 | 0 |

**It passes.** No run lost the card. We ran only the board that had failed, not all 14 again. The rows are in [rows_moteus.jsonl](rows_moteus.jsonl).

## The last comparison

This is [the comparison that each router change needs](../../BENCHMARK_PROTOCOL.md#before-a-push-that-changes-routes). Both versions have all the other changes on `main`. The card is the same laptop card (8 GB), with 300 s for each run.

**The rule, written before the runs:**

1. The core tests pass on the card.
2. The total of open connections does not rise.
3. No board gets worse by more than the larger of 0.5 and the range of the old version, in open connections or in routing errors.
4. No run with tiles loses the card.

| Board | Open, old, 5 orders | Open, tiles, 5 orders | Mean | Routing errors, old | Routing errors, tiles |
|---|---|---|---|---|---|
| `cm4-baseboard` | 31, 24, 26, 34, 37 | 15, 14, 11, 15, 15 | 30.4 to 14.0 | 0 | 0 |
| `ottercast-audio-v2` | 35, 32, 29, 31, 29 | 24, 27, 23, 21, 27 | 31.2 to 24.4 | 0 | 0 |
| `pocketmage-v36-keyboard` | 8, 8, 9, 10, 9 | 9, 10, 8, 11, 7 | 8.8 to 9.0 | 18 in each run | 18, 17, 18, 18, 18 |
| `zynq-som-pinguz` | 44, 38, 34, 42, 33 | 26, 42, 33, 43, 33 | 38.2 to 35.4 | 0 | 0 |

**It passes.** The total goes from 108.6 to 82.8 open connections (-23.8 %). In the same time, the three boards that gain do 1.4 to 1.6 times as many batches.
`pocketmage-v36-keyboard` does not gain. The gain on `zynq-som-pinguz` comes mostly from one order. The rows are in [rows_main.jsonl](rows_main.jsonl).

## The code

- The search is `tile_relax` in `rust/pcbroute-core/src/kernels.cu`. `_tiles` in `copperway/router/grid.py` calls it.
- It runs only on Nvidia cards with the compiled core. AMD cards and the other devices keep their old search.
- An older core package does not have it. Then the router uses the old search.
- `COPPERWAY_TILES=0` turns it off.

## The path of now as a limit

In the negotiation, most connections already have a path (86 to 90 % on two boards). The new path cannot cost more than this one, so the search now leaves out each cell that only a dearer path can use (`tile_bound` in `kernels.cu`).
In the middle case, the path of now costs 1.15 to 1.21 times as much as the best path.

The check searched each batch of a real run with the limit and without it, for 70 s on each board, on a laptop card (8 GB):

| Board | Paths that differ | Time per search |
|---|---|---|
| `cm4-baseboard` | 0 of 5590 | 9.33 to 8.95 ms |
| `ottercast-audio-v2` | 0 of 7197 | 4.12 to 4.10 ms |
| `pocketmage-v36-keyboard` | 0 of 8422 | 3.42 to 3.25 ms |
| `zynq-som-pinguz` | 0 of 8937 | 5.92 to 5.14 ms |

**The gain is small** (0.5 to 13 %), and the number of passes stays the same. The search must still go tile by tile to its target, and it left out the dear cells after that point before too. On `ottercast-audio-v2` the limit takes away only 9 % of the cells.
`COPPERWAY_BOUND=0` turns it off.
