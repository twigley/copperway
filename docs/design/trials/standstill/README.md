# Trial: start again sooner after a standstill

Status: **added** (2026-12-29). Both trials pass, but the gain is small and can be partly chance. For developers.

**The question.** A negotiation is the main loop of the router: it routes again and again until no two nets use the same place. Each such place is a conflict. The negotiation stopped after 100 rounds without a new best, or after twice the
rounds that the best took, whichever is more. So one small gain at round 1300 permitted 2600 more rounds. Is it better to stop sooner and negotiate again from a legal state?
([Issue 84](https://github.com/twigley/copperway/issues/84))

The idea comes from [the trial of the round limit](../round_limit/README.md): there, the second negotiation got lower than the first one.

## The change

With more than 8 conflicts left, the router waits at most 300 rounds for a new best (`STANDSTILL` in `copperway/router/route.py`). The old rule stays in two cases:

- **8 conflicts or fewer are left.** `fcd-0003-1s-xplorer64` once went from 4 conflicts to 2 after 526 rounds, and then to 0.
- **Half of the time has passed.** After that the router starts no new negotiation, so a stop saves nothing.

## The first trial

**The rule, written before the runs:**

1. The total of the mean open connections falls by at least 2.0.
2. No board gets worse by more than the larger of 0.5 and the standard deviation of the old version, in open connections or in routing errors.

One laptop card (8 GB), three orders, 300 s (1800 s for `twistedfields-rp2040-base`):

| Board | Open, old | Open, new | Mean |
|---|---|---|---|
| `twistedfields-rp2040-base` | 3, 3, 7 | 3, 3, 1 | 4.3 to 2.3 |
| `glasgow-revc3` | 31, 31, 28 | 26, 30, 30 | 30.0 to 28.7 |
| `pocketmage-v36-keyboard` | 8, 8, 9 | 8, 8, 9 | 8.3 to 8.3 |
| `fcd-0003-1s-xplorer64` | 0, 1, 7 | 0, 0, 3 | 2.7 to 1.3 |

**It passes.** The total falls from 45.3 to 40.3, and the routing errors are the same. The rows of the three boards with 300 s are in [rows.jsonl](rows.jsonl).

## The last comparison

This is [the comparison that each router change needs](../../BENCHMARK_PROTOCOL.md#before-a-push-that-changes-routes). Both versions have the [search in tiles](../tiles/README.md).

**The rule, written before the runs:** the total does not rise. No board gets worse by more than the larger of 0.5 and the range of the old version, in open connections or in routing errors.

| Board | Open, old, 5 orders | Open, new, 5 orders | Mean |
|---|---|---|---|
| `cm4-baseboard` | 15, 14, 11, 15, 15 | 15, 12, 11, 15, 15 | 14.0 to 13.6 |
| `ottercast-audio-v2` | 32, 28, 24, 26, 24 | 32, 24, 27, 25, 25 | 26.8 to 26.6 |
| `pocketmage-v36-keyboard` | 9, 10, 8, 11, 7 | 8, 10, 8, 10, 8 | 9.0 to 8.8 |
| `zynq-som-pinguz` | 34, 37, 34, 41, 36 | 31, 38, 26, 45, 36 | 36.4 to 35.2 |

**It passes.** The total goes from 86.2 to 84.2 (-2.3 %), and no mean rises. The routing errors are the same in each run. The rows are in [rows_main.jsonl](rows_main.jsonl).

## How sure this is

- The comparison shows that the change does no harm. Its gain of 2.0 is smaller than the differences between orders.
- In the first trial, chance alone gives the difference on `twistedfields-rp2040-base` in 60 % of cases.
- On `fcd-0003-1s-xplorer64` the number of rounds is nearly the same in both versions, so that gain is probably chance.
