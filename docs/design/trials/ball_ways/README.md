# Ways out on the exact middle lines of a ball grid

Status: **added** (2026-12-31). The open connections of four boards with ball grids fall by 26 %. For developers.

**The question.** On `ottercast-audio-v2`, the same 15 connections had no way in each run, all at one chip with a ball grid. Why, and can they get one?
([Issue 94](https://github.com/twigley/copperway/issues/94))

## The cause

The gap between two balls of this chip is 0.350 mm. A track with its clearances needs 0.127 + 2 x 0.110 = 0.347 mm. So a track fits, but only on the exact middle line, with 0.0015 mm to spare on each side. The cells of the grid do not lie there, and they keep a safety margin of 0.01 mm. So the router saw a closed gap.

A via in the ball is no way out on this board. The designer locked the tracks of the Ethernet pairs, and they run on the back of the board under the chip. A via in 11 of the 12 closed balls hits them.

**The [count](count.py).** We calculated for each closed pad if it opens with a track on the middle lines, or with a via in the exact middle of the ball. The rule was: go on if at least 8 of the 17 connections open. All 17 did (13 pads): 15 with a track, and 2 on `zynq-som-pinguz` with a via.

## The change

The router had exact ways out for fine-pitch pins already (`copperway/router/escape.py`). `ball_ways` in the same file adds them for ball grids:

- It looks for parts with at least 36 round or square pads on a square raster.
- Only a ball that is shut gets a way: no track from it gets 1.5 mm away or to a place for a via.
- The way goes along the middle lines between the balls, to the nearest place from which the grid goes on. Each piece is checked exactly against the pads, the kept copper and the other ways.
- Two ways never use the same place. A way that shuts another ball is refused. The router tries up to four orders of the balls and keeps the one that opens the most.
- The planning takes 0.5 to 5 s more on these boards. `COPPERWAY_BALLS=0` turns it off.

A via in the exact middle of a ball is not in this version.

| Board | Balls with a new way out |
|---|---|
| `ottercast-audio-v2` | 11 |
| `glasgow-revc3` | 11 |
| `cynthion` | 5 |
| `zynq-som-pinguz` | 3 |

## The trial

**The rule, written before the runs:** the mean of the open connections in total is at least 5 % lower, and no board fails the limits of [the protocol](../../BENCHMARK_PROTOCOL.md), in open connections or in routing errors. Five orders, 300 s, one laptop card (8 GB). The rows are in [rows.jsonl](rows.jsonl). A board without a shut ball gets no such way, so only these four boards ran.

| Board | Open in each order, before | Open in each order, after | Open, mean |
|---|---|---|---|
| `cynthion` | 14, 14, 14, 14, 14 | 8, 8, 8, 8, 8 | 14.0 to 8.0 |
| `glasgow-revc3` | 32, 29, 31, 29, 30 | 23, 27, 26, 19, 26 | 30.2 to 24.2 |
| `ottercast-audio-v2` | 22, 19, 21, 16, 23 | 21, 18, 16, 18, 13 | 20.2 to 17.2 |
| `zynq-som-pinguz` | 20, 18, 21, 26, 22 | 21, 12, 13, 12, 14 | 21.4 to 14.4 |
| Together | | | **85.8 to 63.8** |

**It passes.** The routing errors fall from 2.0 to 0.8 on average for the four boards together. None of them is a clearance error with the new version.

## What we learn

- **A few closed balls cost more than their own connections.** `zynq-som-pinguz` gets three ways, but it has 7 open connections fewer. We did not test why.
- **Opened is not always closed.** On `ottercast-audio-v2`, about 7 fewer connections have no way at all, but only 3 fewer stay open. The others now stop where tracks of other nets are in the way.
- **What still has no way:** 8 connections on `cynthion`, 14 to 17 on `glasgow-revc3`, 6 to 8 on `ottercast-audio-v2` and 2 on `zynq-som-pinguz`.
