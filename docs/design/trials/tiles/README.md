# Trial: the search in tiles

Status: **not added** (2026-12-28). The search is about 2 times faster and most dense boards close more connections, but `moteus-r5` gets worse by more than the rule allows. For developers.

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
- **`moteus-r5` fails:** the mean goes from 12.7 to 18.3. The spread of the old version is 4. It got about 1.5 times as many batches, so the time is not the cause. We do not know the cause.
- **Routing errors:** 19.3 before and 20.0 after, inside the rule. The two errors of `otter-iron` occur with both versions, in different orders. They come from a fault in how the router reads trapezoid
  pads, not from the tiles.

The rows are in [rows.jsonl](rows.jsonl), and those of the first trial of step 2 are in [rows_first.jsonl](rows_first.jsonl).

## Before another trial

Find out why `moteus-r5` gets worse, on saved boards. Without a cause there is no third trial.

The code is not in the repository.
