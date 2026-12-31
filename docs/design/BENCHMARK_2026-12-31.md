# Benchmark on easy and mid-size boards, 2026-12-31

Status: current, 2026-12-31. How does the router do on ordinary boards today, and is it really better than a week ago? We took every
board with fewer than 400 connections from our [set of 135](CORPUS_COVERAGE.md) and routed each one three times.

## The short answer

About three quarters of these boards come out fully connected, typically in 16 seconds.

| 81 boards | 23 December | 31 December, three passes |
|---|---|---|
| Fully connected | 55 | 61, 60, 59 |
| Fully connected with no routing errors | 52 | 56, 54, 54 |
| Unrouted connections in total | 287 | 154, 162, 154 |
| Routing errors in total | 140 | 135, 128, 124 |
| Median time for a board | 57 s | 16, 16, 17 s |
| All boards, one after the other | 153 min | 52, 55, 54 min |

The 23 December column is one pass, [published at the time](BENCHMARK_2026-12-23.md), on the same laptop with the same time limit.

## How we did it

- Commit `6afdcb0`, with the compiled search core built from the same sources.
- A laptop with an RTX 3070 Laptop GPU (8 GB), in WSL2. One board at a time, up to 300 s of search.
- The boards are real open-source KiCad designs. We keep the designer's placement, remove the unlocked tracks, and route again. So this
  measures routing. It says nothing about placement from a schematic.
- Each pass routes the nets in a different order, which shows how much luck is involved.
- "Connected" means that KiCad finds nothing unconnected. "No routing errors" means that its design rule check (DRC) blames nothing on our tracks
  or vias.

One board doesn't count as connected in any column. The router finished it, but KiCad's check didn't, so nobody has confirmed it.

## Is it only better on the boards we practise on?

We develop on some of these boards, and 35 of the 81 are held out: nobody has tuned anything on them. That makes them the fairer test.

| | Boards | Connected, 23 December | Connected now | Unrouted, 23 December | Unrouted now | Median time |
|---|---|---|---|---|---|---|
| Development boards | 46 | 29 | 33, 32, 31 | 219 | 99, 102, 97 | 85 s to about 20 s |
| Held-out boards | 35 | 26 | 28, 28, 28 | 68 | 55, 60, 57 | 34 s to about 13 s |

The held-out boards improved too, and none of them got worse. But the gain in unrouted connections is much smaller there: about 16%, against
about 55% on the boards we develop with. The speed-up holds on both.

This was the milestone run for these 35 boards. We've published their totals only, and the [rows](trials/bench_2026-12-31/rows.jsonl) give them numbers
instead of names.

## By size

| | Boards | Connected now | Median time |
|---|---|---|---|
| Fewer than 200 connections | 40 | 34, 33, 32 | 11 s |
| 200 to 399 connections | 41 | 27, 27, 27 | 28 s |
| 2 copper layers | 37 | 30, 30, 29 | 16 s |
| 4 or 6 copper layers | 44 | 31, 30, 30 | 16 s |

Nine out of ten boards take less than about 75 seconds. The slowest took about 6 minutes, although
the search itself needed less than one. The rest went mostly on the checks afterwards.

## How much is luck?

Very little, on boards of this size. Of the 81, 59 were complete in all three passes, 20 in none (that includes the unchecked one), and only 2 changed between passes. That's
different from the very dense boards, where [one run proves nothing](ROUTER_VARIATION.md).

## What's still wrong

**Twenty boards don't finish.** Nine of them miss 1 to 3 connections, six miss 4 to 10, and five miss more than ten (medians of the three passes).
In the first pass, 110 of the unrouted connections had no way past fixed things such as pads and locked tracks. The other 50 were blocked by
other nets.

**Routing errors haven't really improved.** Two held-out boards account for about two thirds of them, most of those solder mask bridges. Five or six
connected boards in each pass still have at least one error, so look at the DRC even when everything is connected.

**Two boards went backwards.** `anthracite-anthracite-top` and `balancing-cube-motherboard` were complete on 23 December. Now each ends with one open
connection in all three passes. The likely cause is the coarser grid we switched to on 24 December, which helped far more boards than it hurt
([issue 95](https://github.com/twigley/copperway/issues/95)).

## What this doesn't tell you

- We left out boards with 400 or more connections. The latest figures for those are from 23 December: 77 of all 135 boards complete.
- We only measured with an Nvidia card. On an ordinary processor the same router takes a lot longer.
- A connected board isn't necessarily a good one. This says nothing about noise, heat, or whether the circuit works.

To repeat it, use [`run.py`](trials/bench_2026-12-31/run.py).
