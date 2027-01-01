# Copperway and Freerouting on the same boards

Status: current, 2027-01-01. A quick comparison on a small sample, with one run per board. It's here to show where each router is stronger, and it's too
small to give a precise score.

[Freerouting](https://github.com/freerouting/freerouting) is the best-known free autorouter for KiCad. We compared version 2.6.0 with Copperway 0.1.0.

## The short answer

On nine ordinary boards, **Copperway left far less to fix in KiCad, and was quicker on an Nvidia card**. Freerouting is still a capable router: it
made every connection it was asked for on five of the nine. Most of what it loses comes from pours, and from board rules that don't reach it.

| Nine boards, 47 to 276 connections | Copperway | Freerouting |
|---|---|---|
| Fully connected, according to KiCad | 7 | 2 |
| Fully connected with no routing errors | 7 | 0 |
| The router made all the connections it knew about | 7 | 5 |
| Connections left open because a pour was cut up | 0 | 59 |
| Other open connections | 2 | 28 |
| Routing errors | 0 | 568 |
| Vias | 688 | 646 |
| Median time | 16 s, including KiCad's check | 201 s, routing only |

## Board by board

"Open" is the number of connections KiCad finds missing. The part in brackets is how many of those are pieces of a cut-up pour.

| Board | Connections | Layers | Copperway: open, errors, time | Freerouting: open, errors, time |
|---|---|---|---|---|
| `adeptble` | 47 | 2 | 0, 0, 12 s | 0, 3, 12 s |
| `machdyne-blaustahl` | 103 | 2 | 0, 0, 7 s | 19 (19), 2, 78 s |
| `clearbell-clearbell-v0-2-innen` | 115 | 4 | 0, 0, 11 s | 3 (3), 3, 68 s |
| `twistedfields-rp2040-debugger` | 153 | 4 | 1, 0, 21 s | 4 (3), 20, 304 s |
| `mm32-clion-project` | 164 | 4 | 0, 0, 16 s | 23 (3), 230, 305 s |
| `rpi-rp2350a-minimal` | 188 | 2 | 0, 0, 10 s | 4 (4), 3, 65 s |
| `composermidicv` | 226 | 2 | 1, 0, 31 s | 19 (15), 52, 303 s |
| `mushak-micromouse` | 262 | 2 | 0, 0, 20 s | 0, 240, 201 s |
| `tobycm-divine-light-divine-light` | 276 | 2 | 0, 0, 24 s | 15 (12), 15, 304 s |

A time of about 304 s means that Freerouting reached the 5-minute limit.

## Why Freerouting loses points

- **Pours.** It treats a pour as already connected, and then its own tracks cut the pour into pieces. You'd have to fix those by hand, usually with a
  few vias. Copperway checks its pours and repairs them.
- **Rules that get lost.** KiCad passes the board to Freerouting in the Specctra DSN format. The files we looked at had the track widths and clearances
  of the net classes, but not the board's minimum track width. That explains the worst row: on `mushak-micromouse` the net class asks for
  0.15 mm while the board's minimum is 0.2 mm, so nearly every track counts as an error. Freerouting had no way to know. It also ran too close to the
  board edge on three boards.
- **Time.** Freerouting uses the processor. Four of the nine boards reached the limit, and more time might have helped those.

## Where Freerouting has the edge

- It doesn't need a particular graphics card to run at full speed.
- It works with any design tool that can write a DSN file. Copperway is for KiCad.
- It's open source (GPL-3.0). Copperway's source is available, but [its licence](../../LICENSE) isn't an open source one.
- It has been around for much longer, and far more people have used it.

## How we did it

- **Boards.** We sorted the 46 development boards of the [December benchmark](BENCHMARK_2026-12-31.md) by size, and took every fourth one. That gave 12.
- **Same start.** The designer's placement, with the unlocked tracks and vias removed.
- **Freerouting.** Default settings, 5 minutes a board, with KiCad 10 doing the export and import.
- **Same judge.** KiCad's design rule check after refilling the pours, with the board's own rules, and the same code to decide which errors come from the
  routing. We ran it on three of our own finished boards first, and it gave the numbers we'd published.
- **Copperway.** The first pass of the December benchmark, on a laptop with an RTX 3070. Freerouting ran on the same laptop.

Three of the 12 boards aren't in the totals:

- On `sra-dev-board` and `blackmacro-hardware`, KiCad hung during the import or the export. `mikoto-nrf52840` hung as well, and we'd already replaced
  it with the next board on the list, `mm32-clion-project`. Copperway connected all three.
- On `espion`, Freerouting didn't place a single via and left 109 connections open. We couldn't explain that, so we don't trust it. Copperway left 28 open.

## What to keep in mind

- **We develop Copperway on these boards**, so the sample favours us. On boards we hadn't tuned for, [our own gains were smaller](BENCHMARK_2026-12-31.md).
- It's a small sample. The direction is clear, but the exact numbers would change with other boards.
- Copperway ran on a graphics card and Freerouting on a processor. We haven't timed Copperway on the processor for these boards, and it would be slower.
- We didn't compare the quality of the routes, or how they look.

The [rows](trials/freerouting_2026-12-31/rows.jsonl) and the [script](trials/freerouting_2026-12-31/run.py) are in the repository. An earlier test looked at
[KiCadRoutingTools](trials/krt/RESULTS.md).
