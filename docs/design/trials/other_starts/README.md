# Trial: legalise from several rounds, and keep the best result

Status: **not added** (2026-12-31). The open connections fall by 3.6 %, and the rule asked for 5 %. For developers.

**The question.** After the negotiation, legalisation routes the connections that are in conflict again, one by one. Its result changes much with the round it starts from ([the test of the best round](../best_round/README.md)). Is it better to start from several rounds and to keep the result with the fewest open connections?
([Issue 92](https://github.com/twigley/copperway/issues/92))

**The [change](change.patch).** When the negotiation ends by time, legalisation runs from the last round, as before. Then it runs from up to four other rounds: the best one, and those with the fewest conflicts of the last 100. These starts get at most 6 % of the time.

**The rule, written before the runs:** the mean of the open connections in total is at least 5 % lower, and no board fails the limits of [the protocol](../../BENCHMARK_PROTOCOL.md). Four boards, five orders, 300 s, one laptop card (8 GB). The rows are in [rows.jsonl](rows.jsonl).

| Board | Open in each order, before | Open in each order, after | Open, mean |
|---|---|---|---|
| `cm4-baseboard` | 8, 6, 10, 10, 7 | 6, 2, 7, 4, 5 | 8.2 to 4.8 |
| `ottercast-audio-v2` | 22, 16, 22, 19, 22 | 17, 20, 18, 18, 21 | 20.2 to 18.8 |
| `pocketmage-v36-keyboard` | 8, 8, 9, 9, 8 | 8, 8, 9, 9, 8 | 8.4 to 8.4 |
| `zynq-som-pinguz` | 21, 15, 21, 15, 20 | 18, 24, 24, 18, 22 | 18.4 to 21.2 |
| Together | | | **55.2 to 53.2** |

**It fails.** No board fails its own limit, but the gain is too small. On `pocketmage-v36-keyboard` the negotiation ends before its time, so the step never runs.

## Why

The step itself works. In each run, we can compare the first start with the best one:

| Board | Open after the first start, mean | Open after the best start, mean |
|---|---|---|
| `zynq-som-pinguz` | 26.2 | 23.6 |
| `cm4-baseboard` | 9.0 | 6.2 |
| `ottercast-audio-v2` | 32.8 | 30.0 |

But it takes time from [the tries at the end](../spare_time/README.md), which bring more on `zynq-som-pinguz`. There these tries had 31 to 36 s before, and 7 to 24 s with the new step. On `cm4-baseboard` there is no time for them in both versions, so the new step is a gain.

So the question is how to share the time between the negotiation and the steps after it ([issue 93](https://github.com/twigley/copperway/issues/93)).
