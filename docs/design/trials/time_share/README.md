# Trial: end the negotiation sooner

Status: **added** (2026-12-31). The negotiation ends at 60 % of the time and not at 80 %. The open connections of four boards fall by 8.5 %. For developers.

**The question.** The negotiation now does about two times as many rounds in the same time ([the work in the core](../batch_calls/README.md)), but more rounds bring few extra connections. The steps after it bring more for each second ([a trial](../other_starts/README.md)). Is it better to give them more of the time?
([Issue 93](https://github.com/twigley/copperway/issues/93))

**The change** is one number, `NEGOTIATE` in `copperway/router/route.py`. With a limit of 300 s, the negotiation ends after 180 s and not after 240 s. A negotiation that settles sooner is as before.

**The rule, written before the runs:** the mean of the open connections in total is at least 5 % lower, and no board fails the limits of [the protocol](../../BENCHMARK_PROTOCOL.md). Four boards, five orders, 300 s, one laptop card (8 GB). The rows are in [rows.jsonl](rows.jsonl).

| Board | Open in each order, before | Open in each order, after | Open, mean |
|---|---|---|---|
| `cm4-baseboard` | 11, 8, 7, 9, 7 | 7, 0, 0, 1, 0 | 8.4 to 1.6 |
| `ottercast-audio-v2` | 21, 16, 22, 17, 18 | 18, 21, 22, 18, 18 | 18.8 to 19.4 |
| `pocketmage-v36-keyboard` | 8, 8, 9, 9, 8 | 8, 8, 9, 9, 8 | 8.4 to 8.4 |
| `zynq-som-pinguz` | 17, 18, 20, 21, 18 | 16, 22, 18, 26, 20 | 18.8 to 20.4 |
| Together | | | **54.4 to 49.8** |

**It passes.** The routing errors do not change (18.0 for the four boards together, all on `pocketmage-v36-keyboard`).

## What we learn

- **The gain comes from one board.** `cm4-baseboard` had no time for [the tries at the end](../spare_time/README.md) before. Now it has 43 to 61 s in four of five runs, and then all connections or all but one are complete.
- **The one run with 7 open connections** on this board did not reach these tries.
- **`zynq-som-pinguz` and `ottercast-audio-v2` do not gain.** They had time for these tries before. On `zynq-som-pinguz` the tries now have about 93 s and not 34 s, but the board does not end better. Both are a little higher, inside their limits, and this can be chance.
- We tested one new value (60 %) and one limit of time (300 s). Other limits can behave in another way.

## A check on six other boards

One order for each version, 300 s, the same card. No board changes: `buspirate5-rev10`, `fcd-0003-1s-xplorer64`, `hackrf-one` and `machdyne-sechzig-mx2` are complete in both versions, `moteus-r5` has 7 open connections and `twistedfields-rp2040-base` has 3. There are no routing errors.
