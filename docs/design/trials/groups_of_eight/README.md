# Trial: groups of 8 connections on one picture of the board

Status: **not added** (2026-12-29). A test of the idea gives 1.3 times less time for the negotiation steps, under the limit of 1.5. For developers.

**The question.** A batch holds only connections whose windows do not overlap, so most batches are small. Is it faster to search 8 connections together, also when they overlap, and to repeat only those that clash?
([Issue 80](https://github.com/twigley/copperway/issues/80))

**The test.** We did not build the idea. At every fifth round of a real negotiation, a [script](eight.py) searched the same connections in both ways, and measured the costs, the search and the footprints. The results of the groups of 8 were not kept.
A clash is a new path that runs into the new copper or the clearance of an earlier one in its group. One laptop card (8 GB), one run of about 90 s for each board.

**The rule, written before the run:** go on if (time as now) / (time in groups of 8 x (1 + share of clashes)) is at least 1.5 for the four boards together.

| Board | Connections | Groups now | Groups of 8 | Time now | Time in groups of 8 | Clashes | Ratio |
|---|---|---|---|---|---|---|---|
| `zynq-som-pinguz` | 4022 | 1656 | 580 | 13.1 s | 9.6 s | 4 % | 1.31 |
| `ottercast-audio-v2` | 3534 | 2168 | 455 | 12.6 s | 7.2 s | 8 % | 1.61 |
| `pocketmage-v36-keyboard` | 3247 | 2315 | 513 | 10.5 s | 6.4 s | 19 % | 1.37 |
| `cm4-baseboard` | 2137 | 679 | 385 | 12.7 s | 11.0 s | 7 % | 1.08 |
| Together | | | | 48.9 s | 34.3 s | | **1.31** |

**It fails.** The clashes are few. But the search in a larger group takes longer: the card has more to do, and a group waits for its slowest connection. The [batch calls of the core](../batch_calls/README.md) also made small groups cheaper, so there is less to win.
The test also leaves out the risk that connections change places again and again.
