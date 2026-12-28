# Trial: load 16 cells at once in the search

Status: **added** (2026-12-28). The search is 1.2 to 2.8 times faster on an Nvidia card. In 300 s, 14 boards have 211 open connections in place of 247, and no board gets worse than the rule allows. For developers.

**The question.** The search walks lines of cells on the graphics card. A thread loaded one cell, waited for the memory, then loaded the next. Only the sums need this order, the loads do not. Is the
router better when a thread loads 16 cells at once? ([Issue 76](https://github.com/twigley/copperway/issues/76))

## The change

`scan_dir` in `rust/pcbroute-core/src/kernels.cu` loads 16 cells of its line, then adds them in order. The distances stay equal bit for bit. AMD cards keep the old loop, because nobody has timed the
new one there.

**The compiled core needs a new build.** A release before this change has the old loop.

## The rule, written before the first board

1. The tests of the core pass on a card, and four dense boards go through the same stages.
2. Three dense boards, three orders, 300 s: at least 1.25 times as many rounds, and the total of open connections is not higher.
3. 14 boards, three orders. The total of open connections is not higher. No board gets worse by more than the larger of 0.5 and the spread of the old version, in open connections or in routing errors.

## Result

All three steps pass. In step 2, the three boards had 1.35 to 1.8 times as many rounds. All rounds that both versions reached were equal.

The table shows step 3, the three orders of each board. A batch is a group of connections that the card searches together.

| Board | Open, old | Open, new | Batches, new / old | Search per batch, old / new |
|---|---|---|---|---|
| `cm4-baseboard` | 50, 43, 44 | 38, 42, 22 | 1.1 to 1.2 | 1.2 to 1.3 |
| `cynthion` | 14, 14, 15 | 14, 14, 15 | 1.0 | 1.3 to 1.8 |
| `fcd-0003-1s-xplorer64` | 14, 2, 14 | 0, 0, 6 | 1.7 to 1.9 | 2.2 to 2.8 |
| `glasgow-revc3` | 29, 33, 37 | 29, 28, 33 | 1.6 to 1.7 | 1.8 to 2.1 |
| `healthypi-move-main` | 2, 2, 2 | 2, 2, 2 | 1.0 to 1.9 | 2.1 to 2.3 |
| `machdyne-kolsch` | 3, 3, 4 | 2, 2, 5 | 1.3 to 2.2 | 1.6 to 2.5 |
| `machdyne-sechzig-mx2` | 14, 18, 9 | 9, 12, 7 | 1.3 to 1.4 | 1.7 to 1.8 |
| `moteus-r5` | 14, 16, 20 | 17, 16, 18 | 1.3 to 1.8 | 1.7 to 2.2 |
| `mushak-micromouse` | 0, 0, 0 | 0, 0, 0 | 1.0 | 1.4 to 2.3 |
| `otter-iron` | 0, 0, 0 | 0, 0, 0 | 1.0 | 1.5 to 2.4 |
| `ottercast-audio-v2` | 27, 30, 33 | 25, 34, 29 | 1.6 | 2.2 to 2.3 |
| `pocketmage-v36-keyboard` | 8, 8, 8 | 8, 8, 9 | 1.1 to 1.5 | 1.9 to 2.7 |
| `twistedfields-rp2040-base` | 10, 14, 14 | 4, 6, 8 | 1.4 to 2.0 | 1.9 to 2.6 |
| `zynq-som-pinguz` | 43, 63, 66 | 54, 62, 50 | 1.3 | 1.6 |

- **Open connections:** the sum of the means of the boards falls from 246.7 to 210.7 (-14.6 %). Two boards have a small rise, inside the rule: `moteus-r5` and `pocketmage-v36-keyboard` (0.3 each).
- **Routing errors:** 19.7 before and 19.3 after. They are on `pocketmage-v36-keyboard`, `cynthion` and `otter-iron`, in both versions.
- **Finished boards** have the same number of batches or nearly so, and end earlier.
- **Machines:** both versions of a pair ran on one machine. The three boards of step 2 and `cm4-baseboard` ran on a laptop card (8 GB), and so did the third order of the other ten. Their first two orders ran on a rented
  A10. So do not compare the orders of those ten boards with each other.

The rows are in [rows.jsonl](rows.jsonl). The [trial script](../grid_cells/trial.py) made them.

## The first estimate was too high

A test on saved searches gave 1.8 to 4.1 times, and we expected 1.7 times for the whole routing. That test repeated steps on the card without the cost to start each one. In the real loop the gain is
smaller. Measure a change of the search in the full loop before you give a number.

## What is next

The footprint updates (the cells that a net fills) are now a large part of the time ([issue 78](https://github.com/twigley/copperway/issues/78)). A
[search in tiles](https://github.com/twigley/copperway/issues/77) needs that change first.
