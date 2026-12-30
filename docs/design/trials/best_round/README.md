# Test: go on from the best round of the negotiation

Status: **not added** (2026-12-30). The round with the fewest conflicts is not a better start for the next step. For developers.

**The question.** When the time of the negotiation is over, the router goes on from the last round. An earlier round often had fewer conflicts. In the trial of the [smaller search area](../near_paths/README.md), `zynq-som-pinguz` had a better best round (106.6 to 98.6 conflicts) but a worse last round (119.0 to 135.2), and it ended with more open connections. Is the best round a better start?
([Issue 91](https://github.com/twigley/copperway/issues/91))

**The test.** A [script](start.py) stops a real negotiation at up to seven moments. Each time, legalisation runs from the last round and from the best round. Legalisation removes the connections that are in conflict and routes them again one by one. Then the state comes back and the negotiation goes on.
Two orders for each board, both at the same time on one laptop card (8 GB), so each run had fewer rounds than normal. The rows are in [rows.jsonl](rows.jsonl).

**The rule, written before the result:** go on to whole runs if the best round gives at least 3 open connections fewer for the three boards together, and no board is worse by more than 1.

| Board | Moments | Open from the last round | Open from the best round | Best round is better, same, worse |
|---|---|---|---|---|
| `zynq-som-pinguz` | 12 | 47.5 | 49.8 | 4, 0, 6 |
| `cm4-baseboard` | 12 | 15.4 | 15.6 | 4, 1, 5 |
| `ottercast-audio-v2` | 14 | 36.1 | 35.6 | 5, 3, 6 |
| Together | | **99.0** | **101.1** | 13, 4, 17 |

The last column leaves out the moments at which the last round was also the best one.

**It fails.** This agrees with [the trial of 2026-12-01](../../../history/M10_REVIEW2.md).

## What we learn

- The number of conflicts says little about the end result. From 120 s on, its correlation with the open connections is 0.05 on `zynq-som-pinguz` and about 0.5 on the other two boards.
- The result of legalisation changes much from start to start. On `zynq-som-pinguz`, the difference between the two starts has a standard deviation of 8 connections.
- So it may be better to legalise from several rounds and to keep the best result. From 150 s on, the better of the two starts left about 5 connections fewer than the last round, for the three boards together. We saw this after the test, so it needs its own trial ([issue 92](https://github.com/twigley/copperway/issues/92)).
