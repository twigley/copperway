# Measurement: does more time finish a dense board?

Status: **more time helps** (2026-12-27). With 1800 s in place of 300 s, six dense boards have 70 open connections in place of 165. One of the six is complete. For developers.

**The question.** Our trials give a board 300 s. A user gets 30 minutes by default. Does the router only need more time, or does it stop to make progress?

## Method

The [script](run.py) routes six dense boards with 300 s and with 1800 s, on one computer with a graphics card of 8 GB, with the code of `main` at `29b4dc5`. There is one run for each board and
limit, with one net order. So a small difference on one board means nothing. KiCad counts the open connections.

There was no pass rule before the runs, because this is a measurement and not a trial of a change.

## Result

| Board | Open, 300 s | Open, 1800 s | Rounds, 300 s | Rounds, 1800 s | Connections in one batch, 1800 s |
|---|---|---|---|---|---|
| `zynq-som-pinguz` | 45 | 17 | 40 | 401 | 1.54 |
| `cm4-baseboard` | 46 | 12 | 14 | 272 | 1.39 |
| `moteus-r5` | 14 | 13 | 329 | 1760 | 1.33 |
| `ottercast-audio-v2` | 37 | 23 | 65 | 456 | 1.64 |
| `twistedfields-rp2040-base` | 12 | 5 | 135 | 2000 | 1.62 |
| `machdyne-sechzig-mx2` | 11 | 0 | 126 | 1539 | 1.18 |
| **Total** | **165** | **70** | | | |

No run has a routing error in KiCad's check. The rows are in [rows.jsonl](rows.jsonl).

The 70 connections that stay open with 1800 s have these reasons:

| Reason | Connections |
|---|---|
| No room between other nets | 32 |
| No way past the fixed obstacles | 21 |
| Gave way to another net | 17 |

**What this means.**

- **Time is worth something.** The total falls by 58 %. That is far more than the noise: about 9 to 12 % for a small set with three net orders. With one order, as here, the noise is larger, but not that large.
- **Time is not enough for each board.** `moteus-r5` gains nothing from 5 times more rounds. More time cannot open the 21 connections with no way past the fixed obstacles.
- **A result with 300 s does not show what a user gets.** Say the time limit with each number of open connections.

## Where the time goes

A batch is a group of connections that the graphics card searches together. After the first round, a batch holds only connections with separate search windows. On these boards it holds 1.2 to 2.0
connections on average, the large first round included. So the card searches almost one connection at a time.

The search takes 59 to 84 % of the time that the router measures for costs, search and footprints. An [earlier test](../../DENSE_BOARD_SPEED.md#where-the-search-time-goes) found that a connection with a
small window takes about half the time in a batch of 8. Larger windows gain less. So fuller batches can make the negotiation at most about 1.4 to 1.7 times faster.

**Next:** [issue 56](https://github.com/twigley/copperway/issues/56), fuller batches.
