# Trial: search only around the last path

Status: **not added** (2026-12-30). The negotiation does 22 to 38 % more rounds in the same time, but the boards do not end with fewer open connections. For developers.

**The question.** In each negotiation round, the router searches a new path for a connection in its whole window. Most new paths stay near the last one. Is it better to search only the area around the last path?
([Issue 81](https://github.com/twigley/copperway/issues/81))

## The count

A [script](count.py) searched each batch of a real run in both ways, and kept the result of the normal search. The small area is the box around the last path and the two ends, plus 32 cells.

| Board | Search time, small area to whole window | Paths that cost more | Fewer batches in a round |
|---|---|---|---|
| `cm4-baseboard` | 0.62 | 3.5 % | 25 % |
| `zynq-som-pinguz` | 0.78 | 3.0 % | 21 % |
| `ottercast-audio-v2` | 0.79 | 3.2 % | 13 % |
| `pocketmage-v36-keyboard` | 0.85 | 1.4 % | 10 % |

The rule, written before the count, was: go on if the estimated gain is at least 10 % on two boards, and at least 95 % of the paths cost the same. The count passed.

## The trial

The [change](change.patch) uses the small area in three of four rounds. Every fourth round searches the whole window, so that the router still finds a long detour.
Each version routed four boards in five orders, with 300 s for each run, on one laptop card (8 GB). The rows are in [rows.jsonl](rows.jsonl).

**The rule, written before the result:** add it if the mean of the open connections in total is not higher, and no board fails the limits of [the protocol](../../BENCHMARK_PROTOCOL.md).

| Board | Rounds, mean | Fewest conflicts in a round, mean | Open in each order, before | Open in each order, after | Open, mean |
|---|---|---|---|---|---|
| `zynq-som-pinguz` | 428 to 576 | 106.6 to 98.6 | 31, 24, 29, 31, 20 | 35, 26, 35, 34, 27 | 27.0 to 31.4 |
| `cm4-baseboard` | 515 to 709 | 44.0 to 41.4 | 10, 9, 9, 6, 8 | 8, 5, 12, 7, 11 | 8.4 to 8.6 |
| `ottercast-audio-v2` | 595 to 727 | 129.6 to 121.6 | 26, 17, 20, 20, 27 | 20, 17, 20, 20, 20 | 22.0 to 19.4 |
| `pocketmage-v36-keyboard` | not comparable | not comparable | 8, 10, 8, 7, 8 | 9, 8, 8, 8, 8 | 8.2 to 8.2 |
| Together | | | | | **65.6 to 67.6** |

Routing errors: 17.8 to 18.8 on average for the four boards together. `ottercast-audio-v2` had one error (`starved_thermal`) in two of five runs, and none before.
On `pocketmage-v36-keyboard` the negotiation ends early and starts again several times, so its rounds are not comparable.

**It fails.** No board fails its own limit, but the total is higher. The difference of 2 connections is small and can be chance. `zynq-som-pinguz` is worse in all five orders.

## What we learn

On the three dense boards, more rounds gave 6 to 8 % fewer conflicts in the best round. That gain did not reach the end result: the steps after the negotiation may lose it, but we did not measure this ([issue 91](https://github.com/twigley/copperway/issues/91)).
So a faster negotiation alone may not help these boards at this time limit. We did not test why `zynq-som-pinguz` gets worse.
