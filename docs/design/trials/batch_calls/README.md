# Trial: one call of the core for each batch

Status: **added** (2026-12-29). The negotiation is 1.6 to 4 times faster, and the paths stay the same. For developers.

**The question.** The router works in batches of connections. For each batch, Python sent about 200 small jobs or more to the graphics card. Does the card wait for them, and can the compiled core do this work in one call?
([Issue 82](https://github.com/twigley/copperway/issues/82))

## How much the card waits

We measured the first 240 s of the negotiation (100 s for `pocketmage-v36-keyboard`) on a laptop card (8 GB), one run for each board. The [script](idle.py) records when the card has work.

| Board | Time per batch | Card busy | Card has no work |
|---|---|---|---|
| `zynq-som-pinguz` | 12.8 ms | 6.2 ms | 52 % |
| `cm4-baseboard` | 73.3 ms | 54.5 ms | 26 % |
| `pocketmage-v36-keyboard` | 8.5 ms | 3.5 ms | 59 % |
| `ottercast-audio-v2` | 10.2 ms | 4.2 ms | 59 % |

The rule, written before these runs, was: go on if the mean is more than 25 %. The mean is 49 %. The rows are in [rows.jsonl](rows.jsonl).

**A slow step for differential pairs** also showed up on `cm4-baseboard`. A convolution over the whole window marked the cells that are too near to the other half of a pair, and it took about half of the negotiation.
The router now marks the disk around each cell of that half. A call takes 0.5 ms and not 57 ms, and 1200 of 1200 calls gave the same cells ([issue 86](https://github.com/twigley/copperway/issues/86)).

## The change

- `costs_batch` makes the cost maps of a batch: one copy to the card, then the kernels.
- `search_tiles` does the whole search: the start, the [search in tiles](../tiles/README.md), the choice of the target and the walk back.
- Both are in `rust/pcbroute-core/src/lib.rs`, for Nvidia cards only. An older core package does not have them. Then the router works step by step, as before.
- `COPPERWAY_BATCH=0` turns both off.

## Result

The [check](same_paths.py) does each batch of a real run in both ways, for 150 s on each board. The times include a wait for the card after each step, so they are not the times of a normal run.

| Board | Batches | Costs that differ | Paths that differ | Costs, old to new | Search, old to new | Both |
|---|---|---|---|---|---|---|
| `zynq-som-pinguz` | 5253 | 0 | 0 of 13 926 | 2.64 to 1.77 ms | 7.45 to 5.84 ms | -25 % |
| `cm4-baseboard` | 2763 | 0 | 0 of 7890 | 6.92 to 6.17 ms | 13.59 to 11.56 ms | -14 % |
| `pocketmage-v36-keyboard` | 8893 | 0 | 0 of 13 414 | 1.38 to 0.46 ms | 4.92 to 3.36 ms | -39 % |
| `ottercast-audio-v2` | 6747 | 0 | 0 of 11 512 | 2.79 to 1.97 ms | 5.81 to 4.18 ms | -28 % |

The answers are the same, so [the protocol](../../BENCHMARK_PROTOCOL.md#before-a-push-that-changes-routes) asks for no comparison of boards.

## The second part: smaller vias and pairs with a gap

After the first part, the core could not make the costs of each batch. The others still used the small steps of PyTorch. A count over 100 s of each board:

| Board | Costs in the core | Smaller vias (via level) | Pairs with a gap or beside their partner |
|---|---|---|---|
| `ottercast-audio-v2` | 11 771 batches, 1.4 ms each | 1597 batches, 5.8 ms each | 10 batches, 19.8 ms each |
| `zynq-som-pinguz` | 9007 batches, 1.3 ms each | 390 batches, 7.3 ms each | 218 batches, 11 ms each |
| `cm4-baseboard` | 1770 batches, 1.1 ms each | 7 batches, 4.0 ms each | 1775 batches, 11 ms each |

The core now does the smaller vias and the pairs with a gap too (`pair_grow` and `pair_near` in `kernels.cu`). The same check, 100 s on each board, against the version without batch calls:

| Board | Costs that differ | Paths that differ | Costs, old to new |
|---|---|---|---|
| `cm4-baseboard` | 0 of 1589 | 0 of 6320 | 6.97 to 2.74 ms |
| `ottercast-audio-v2` | 0 of 4648 | 0 of 8395 | 2.77 to 1.42 ms |
| `zynq-som-pinguz` | 0 of 3430 | 0 of 10 187 | 2.74 to 1.39 ms |

These batches still use the small steps: guides, widened tracks, a clearance between two groups of nets, and the second net of a pair beside its partner.

## The third part: the footprints of a batch

A [footprint](../core_footprints/README.md) is the list of cells that a connection closes for other nets. After the first two parts, the card had no work in 44 % of the time (mean of the four boards). On `zynq-som-pinguz` and `cm4-baseboard`, more than half of
that time was in the footprints: the core made them one connection at a time and waited for the card after each one.

Now the core makes the footprints of a batch together, with one wait (`foot_marks`), and corrects all counts in one call (`foot_counts`). A [check](same_feet.py) did each update of a real run in both ways, for 70 s on each board:

| Board | Updates | Counts or cells that differ | Time per update |
|---|---|---|---|
| `cm4-baseboard` | 2074 | 0 | 5.04 to 4.13 ms |
| `ottercast-audio-v2` | 7539 | 0 | 0.90 to 0.66 ms |
| `zynq-som-pinguz` | 3549 | 0 | 3.17 to 2.18 ms |
| `pocketmage-v36-keyboard` | 10 274 | 0 | 0.70 to 0.48 ms |

Nets with a required width still used the small steps, about 5 ms for each connection. Now the core makes them too. The same check:

| Board | Updates | Counts or cells that differ | Time per update, before all of this part to now |
|---|---|---|---|
| `cm4-baseboard` | 2367 | 0 | 4.30 to 1.03 ms |
| `zynq-som-pinguz` | 3808 | 0 | 3.11 to 1.09 ms |

Connections with smaller vias still use the small steps.

## All parts together

The time for the same first batches of the negotiation, in a normal run on a laptop card (8 GB), one run each. "Before" is the version with the search in tiles, without this work and without the correction of the slow step for pairs:

| Board | Batches | Before | Now | Faster |
|---|---|---|---|---|
| `cm4-baseboard` | 750 | 57.7 s | 14.3 s | 4.0 times |
| `zynq-som-pinguz` | 4250 | 57.9 s | 36.0 s | 1.6 times |
| `pocketmage-v36-keyboard` | 8000 | 59.9 s | 37.2 s | 1.6 times |
| `ottercast-audio-v2` | 5750 | 58.8 s | 37.2 s | 1.6 times |

## Later: one wait for the paths

After a search, the core read the results and then each path, with one wait for the card for each path. Now the card puts all paths together (`tile_pack`), and one read is enough for most batches. Both builds of the core searched the same batches of real runs:

| Board | Paths that differ | Time per search |
|---|---|---|
| `ottercast-audio-v2` | 0 of 3371 | 3.84 to 3.75 ms |
| `pocketmage-v36-keyboard` | 0 of 3008 | 4.11 to 4.02 ms |
| `zynq-som-pinguz` | 0 of 4445 | 5.17 to 4.96 ms |

We also tried to ask the card less often if the search is ready. The host asks after 8 passes and then after each 4. Six other settings, up to 16 and 16, gave the same time within 3 % on two boards, so this stays as it is.

## Later: the cells beside other vias

A via may not stand too close to another via of the same net. Python made the list of these cells for each connection while the card had no work. Now the card finds them (`near_vias`), and Python looks for the vias near a connection once for each batch, not twice. A [check](same_near_vias.py) made the costs of each batch of a real run in both ways, for 30 s on each board:

| Board | Batches | Costs that differ | Time per batch |
|---|---|---|---|
| `ottercast-audio-v2` | 2470 | 0 | 2.00 to 0.93 ms |
| `zynq-som-pinguz` | 2004 | 0 | 2.22 to 1.46 ms |
| `cm4-baseboard` | 899 | 0 | 2.73 to 2.47 ms |
| `pocketmage-v36-keyboard` | 3526 | 0 | 0.60 to 0.54 ms |

Two boards ran at the same time on one card, so these times are only for a comparison between the two ways.

In a normal run with one board at a time, the first 25 s of the negotiation did this number of batches (one run each):

| Board | Before | Now | More |
|---|---|---|---|
| `ottercast-audio-v2` | 3715 | 4276 | 15 % |
| `zynq-som-pinguz` | 2907 | 3205 | 10 % |
| `cm4-baseboard` | 1107 | 1150 | 4 % |
| `pocketmage-v36-keyboard` | 4970 | 5045 | 1.5 % |

## Dropped: reuse of the footprint of a net

After a batch, the router joins the footprints of all connections of each changed net, up to about 100. We tried to reuse the part that did not change. All 12 163 joins of four real runs had the same cells, but the time did not improve: 0.289 to 0.282 ms on `ottercast-audio-v2`, and 0.02 ms more on the three other boards. The router joins all of them, as before.

What is left outside the search is many small steps. None of them takes more than about 5 % of the loop on `zynq-som-pinguz` and `ottercast-audio-v2`. The search takes about 70 %.

## A whole round in one call

Status: **added** (2026-12-30). The start of the negotiation takes 3 to 16 % less time, and the routes stay the same.

Python still did the work between the batches: it made the lists for the card, read the paths back and changed the footprints of each net. `route_batches` in `rust/pcbroute-core/src/rounds.rs` now does all batches in a row that it can.
The core keeps the paths, the vias and the footprints of the nets in the call. Python (`copperway/router/rounds.py`) gives it the connections and gets the results at the end.

- **Less work for nets with many connections.** The core changes only the footprints near a new path. Before, each batch took the whole net out of the counts and put it back.
- **No wait for the end of a search.** The core puts the next passes in the queue before it reads if the search is at its end.
- **Still one batch at a time from Python:** board-sized windows, guides, a clearance between groups of nets, and via neck rules.
- `COPPERWAY_ROUND=0` turns it off. An older core package does not have the call, and then the router works as before.

**The answers.** The [check](same_rounds.py) does each round of a real run in both ways from the same state. No path, footprint, count or mark of a blocked connection differs on four boards.

**The speed.** [The time](speed.py) to the same number of searches at the start of a normal run (about 25 s), one laptop card (8 GB), one run each. The routes are the same after each round, so the two runs do the same work.

| Board | Searches | Before | Now | Less time |
|---|---|---|---|---|
| `ottercast-audio-v2` | 4473 | 25.0 s | 21.1 s | 16 % |
| `pocketmage-v36-keyboard` | 5221 | 25.0 s | 22.2 s | 11 % |
| `zynq-som-pinguz` | 3485 | 25.6 s | 23.0 s | 10 % |
| `cm4-baseboard` | 1630 | 25.5 s | 24.7 s | 3 % |

The rule, written before the work, was: the same answers, and at least 10 % less time on three of four boards.

**Whole runs** of 300 s, one for each version: all rounds that both runs did are the same (586 and 451).

| Board | The same rounds | Faster | Open connections |
|---|---|---|---|
| `ottercast-audio-v2` | 240 s to 203 s | 1.18 times | 22 to 19 |
| `zynq-som-pinguz` | 240 s to 213 s | 1.13 times | 31 to 27 |

On `ottercast-audio-v2` the negotiation then stopped at its standstill, and the router had time for 20 more tries in place of 7. One run does not prove a gain in open connections.

The search call is now about 80 % of the time of the negotiation. `cm4-baseboard` gains little at the start, because its large windows keep the card busy.

## The card works while the computer prepares

Status: **added** (2026-12-30). The negotiation does 1.7 to 1.9 times as many rounds as before the call for a whole round, and 64.6 to 58.4 connections stay open on four boards.

**What the card waited for.** We [measured each kernel and each gap](passes.py). The card had no work in about 27 % of the time. And in the search, most of the card did nothing: a pass without work took 2 to 4 µs, but a pass with work took about 75 µs, however few tiles had work. Each pass waited for one long chain of steps in a tile.

**The changes:**

- **Four scans of a tile at the same time.** A tile has 128 threads and not 32, and it does not read its cells a second time (`tile_relax` in `kernels.cu`). This is the largest gain: 1.2 to 1.5 times.
- **The next batch gets ready while the card searches.** This is possible when the two batches have no net in common.
- **No wait for the sizes of new footprints.** The counts use them on the card, and the sizes come back later.
- **One copy for all results of a round**, in place of about 300. The router joins the footprints of a net only if a later step asks for them.
- **The walk back to the start** reads the cells around it in one block (`tile_walk`).

**A margin for rounding.** The search leaves out cells that cannot be on a better path. With four scans at the same time, two runs of one board gave different routes: rounding sometimes left out a cell on a path that is as good as the best one. The search now keeps cells within 0.003 % of the best cost. After this, five versions of the kernel gave the same routes.

**Correct.** On real batches, the path of each connection is [the path of the full search](same_cost.py): 1896 of 1896 connections on three boards.

**The comparison.** The margin changes the choice between paths of equal cost, so the routes are not those of before. Four boards, five orders, 300 s, one laptop card (8 GB), against the version before the call for a whole round. The rows are in [rows_round.jsonl](rows_round.jsonl).

| Board | Rounds, mean | Open in each order, before | Open in each order, now | Open, mean |
|---|---|---|---|---|
| `zynq-som-pinguz` | 428 to 792 | 22, 26, 35, 29, 17 | 25, 24, 20, 21, 24 | 25.8 to 22.8 |
| `cm4-baseboard` | 511 to 886 | 5, 10, 11, 9, 8 | 7, 4, 10, 9, 8 | 8.6 to 7.6 |
| `ottercast-audio-v2` | 598 to 1129 | 20, 22, 20, 21, 27 | 20, 20, 21, 19, 18 | 22.0 to 19.6 |
| `pocketmage-v36-keyboard` | not comparable | 8, 10, 8, 7, 8 | 8, 8, 9, 9, 8 | 8.2 to 8.4 |
| Together | | | | **64.6 to 58.4** |

The rule, written before the last four orders, was: the total is not higher, and no board fails the limits of [the protocol](../../BENCHMARK_PROTOCOL.md). **It passes.** The gain of 10 % in open connections is near the noise of such a comparison, so only the speed is sure.
Routing errors: 17.8 to 18.2 on average for the four boards together. `ottercast-audio-v2` had one error (`starved_thermal`) in one of five runs, and none before.

## The steps after the negotiation

Status: **added** (2026-12-30). These steps take 5 to 37 % less time, with the same answers.

After the negotiation, the router routes the connections that are still in conflict again, one by one (legalisation). Then it makes the tracks straight, wider and tidy. We planned to move the loops of these steps to the core. A [measurement](late.py) showed that most of the time was in a few functions, so we changed only those:

- **Which connections are in the way** (`touching` in `lib.rs`): one call of the core, only for connections whose copper is near. It is 6 to 8 times faster.
- **The clearances of other nets in a window** (`others_window`): one call, and not about ten small steps. It is 6 to 8 times faster.
- **Straight tracks** (`_pull`): the router first looks if there are bends to remove, and it copies its map from the card in one byte for each cell, not eight.

**The answers.** The [check](same_late.py) does each call of a real run in both ways: about 11 700 calls on three boards, and none differs. To run it, put the old `route.py` beside the new one as `route_old.py`.

**The speed**, all steps after the negotiation, with a limit of 120 s, one laptop card (8 GB), one run each:

| Board | Before | Now | Less time |
|---|---|---|---|
| `ottercast-audio-v2` | 15.7 s | 10.4 s | 34 % |
| `pocketmage-v36-keyboard` | 8.2 s | 5.2 s | 37 % |
| `zynq-som-pinguz` | 28.8 s | 21.6 s | 25 % |
| `cm4-baseboard` | 38.6 s | 36.7 s | 5 % |

The two runs of a board do not start these steps from the same routes, because the negotiation ends by time. So the numbers are only approximate.
The rule was: the same answers, and at least 10 % less time on three of four boards. **It passes.**

On `cm4-baseboard`, most of this time goes to differential pairs. It is spread over many small functions, so there is no single part to move.
