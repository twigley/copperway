# Copperway 0.1.0: first public preview

Copperway places and routes KiCad 10 boards. Give it a board you've placed and it routes it, or give it a schematic and your floorplan and it does
both. KiCad's own design rule check (DRC) then checks the result. Everything runs on your computer and nothing gets uploaded.

This is an early version. **Always check the result in KiCad before you order a board.**

## Download

Get **`copperway.zip`** from the list of files. Don't take "Source code": it leaves out the part that makes Nvidia cards fast.

On Windows, extract it and double-click `Start-copperway`. You need KiCad 10. The
[quick start](https://github.com/twigley/copperway/blob/main/docs/release/QUICK_START.md) takes you to your first routed board in about 15 minutes. For WSL2,
Linux and Mac, see the [install guide](https://github.com/twigley/copperway/blob/main/docs/INSTALL.md).

## What works well

- **Small and mid-size boards.** We routed 81 real open-source boards with fewer than 400 connections, three times each. Between 59 and 61
  came out fully connected, typically in 16 seconds. That was with the parts already placed, on a laptop with an Nvidia RTX 3070
  ([benchmark](https://github.com/twigley/copperway/blob/main/docs/design/BENCHMARK_2026-12-31.md)).
- **Windows without extras.** You don't need git, WSL, Python or administrator rights.
- **No graphics card needed.** It's slower without one. On an Intel laptop, 125 connections took about 2 minutes.
- **Your own tracks stay.** Copperway keeps the tracks and vias already on the board, and you can choose which nets it routes.
- **Straight answers.** It lists every connection it couldn't make, and why. `BOARD CLEAN` means fully connected with no DRC errors.

## What doesn't work well yet

- **Big or dense boards often stay unfinished.** On 23 December, 11 of 36 boards with more than 500 connections came out fully connected. Expect to
  route a good deal by hand around large BGA chips, FPGAs and SoCs.
- **Placing parts from a schematic is weak.** About one run in four ended fully connected. Place the main chips and connectors yourself.
- **Leave RF, fast memory, high-speed serial links and high-current power stages to a person.**
- **Some systems are barely tested.** We've tried one AMD card, on Linux. Nobody has done a full run on a Mac.
- **Windows may warn you** when you start it, because the file isn't signed
  ([what to do](https://github.com/twigley/copperway/blob/main/docs/INSTALL.md#if-windows-shows-a-warning)).
- **No person outside the project has installed it yet**, although this ZIP does install and route the sample board on fresh Windows and Linux
  machines at GitHub. If you're the first, please
  [tell us how it went](https://github.com/twigley/copperway/blob/main/docs/release/FEEDBACK.md).

The [limitations](https://github.com/twigley/copperway/blob/main/docs/LIMITATIONS.md) page has the full list.

## Licence

The source is available under the [PolyForm Shield License 1.0.0](https://github.com/twigley/copperway/blob/main/LICENSE), which isn't an open source
licence. You can use Copperway for free, including at work, on boards you design and sell. You can't use it to offer a product or service that competes with it. Some
files come from other projects and have [their own licences](https://github.com/twigley/copperway/blob/main/THIRD_PARTY.md).
