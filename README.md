# Copperway

Copperway routes KiCad boards. Give it a schematic and a board with your outline and key parts, and it places the rest, draws the
tracks, and has KiCad check the result. If your board is already placed, it can do just the routing.

It's meant for makers and designers of small and mid-size boards: microcontrollers, sensors, slow digital logic, modest power. You put
the connectors and the main chips where they need to go, and Copperway works around them. Sometimes a few connections are left for
you to finish by hand, and the report tells you which.

It isn't the right tool for RF, fast memory, high-speed serial links or high-current power stages. Have a look at the
[limitations](docs/LIMITATIONS.md) before you order anything.

New to PCB design? Start with the [user guide](docs/USER_GUIDE.md). Curious what happens under the bonnet? Read
[how it works](docs/HOW_IT_WORKS.md).

## Install

This is for Windows 10 or 11. You don't need WSL, git, a graphics card or administrator rights.

1. Install [KiCad 10 for Windows](https://www.kicad.org/download/windows/), in the folder the installer suggests.
2. Download [Copperway as a ZIP file](https://github.com/twigley/copperway/releases/latest/download/copperway.zip).
3. Right-click it, choose **Extract All**, and open folders until you see `Start-copperway`.
4. Double-click `Start-copperway`. If Windows warns you about it, read [why it does that](docs/INSTALL.md#if-windows-shows-a-warning).
5. Press Enter. It downloads about 0.4 GB, takes up about 2.6 GB, and needs 3 to 10 minutes depending on your connection.

Your browser then opens the Copperway page, and next time there's a **Copperway** icon on your Desktop.

On 2026-12-31 this ZIP file installed and routed the sample board on fresh Windows and Linux machines at GitHub. As far as we know, no person
has tried it on a clean PC yet. If you're the first, we'd love to hear how it went: there's a [feedback form](docs/release/FEEDBACK.md).

On WSL2, Linux or a Mac, or if you want to use a graphics card, see the [install guide](docs/INSTALL.md).

## What works, and what doesn't yet

<!-- BENCHMARK-START -->
This is an early version, so read this part before you trust a result.

**Small and mid-size boards work well.** On 2026-12-31 we routed 81 real open-source boards with fewer than 400 connections, three times each.
Between 59 and 61 of them came out fully connected, and 54 to 56 of those had no routing errors either. A typical board took 16 seconds. That
was with the designer's own placement, on a laptop with an Nvidia RTX 3070. The [benchmark](docs/design/BENCHMARK_2026-12-31.md) has the rest,
including where it still falls short.

**How does it compare with Freerouting?** In a [quick test on nine boards](docs/design/FREEROUTING_COMPARISON.md), Copperway fully connected 7 and Freerouting
2.6.0 fully connected 2, mostly because Freerouting's tracks cut up the ground pours. We develop on those boards, so take it as a rough guide.

**You don't need an Nvidia card, but it's slower without one.** On 2026-12-22, a laptop with an Intel Core Ultra 7 258V and no Nvidia card connected three
small boards completely: 8 connections in 10 s, 20 in 11 s, and 125 in 121 s. The very first run took 16 s longer while the router got
ready. We haven't timed a board of 400 connections that way. Time grows faster than the number of connections, so expect several minutes for a
big one. With an Nvidia card, use the ZIP file from the release. It includes
the compiled search core that gives you the full speed ([more about graphics cards](docs/INSTALL.md#gpu-support)).

**Big boards often stay unfinished.** On 2026-12-23, 77 of our 135 test boards of all sizes were fully connected, but only 11 of the 36 with more
than 500 connections. The router has improved since then, but we haven't measured the big ones again as a set. For large BGA chips, FPGAs and
SoCs, expect to route a good deal by hand.

**Placing parts from a bare schematic is the weak spot.** On 2026-12-21 and 2026-12-22, 8 of 28 runs and 7 of 28 runs that started from a
schematic ended fully connected. The more you place yourself, the better it goes. Start with the main chips, the connectors, and anything on the edge.

**Leave the hard stuff to a person:** RF, fast memory, high-speed serial buses and high-current power stages.

**KiCad 10 only.** Older boards are upgraded on a copy. We've done full runs in WSL2 and on native Windows on one laptop. An AMD card (Radeon RX
6700 XT) passed a short test on native Linux with small boards. Nobody has done a full run on a Mac.
<!-- BENCHMARK-END -->

### What the result words mean

| Word | Meaning |
|---|---|
| `BOARD CLEAN` | Everything is routed and KiCad's DRC found no errors. That doesn't make the board right: the DRC can't spot a wrong schematic, footprint or part |
| `ROUTER CLEAN (board DRC has errors)` | Everything is routed and the new tracks are clean. The errors KiCad still shows were on your board before we started |
| `RULES NOT MET` | Everything is routed, but the board misses something in the rules file you gave with `-c`. The message says which rule and by how much. KiCad's DRC doesn't check these |
| `INCOMPLETE` | Some connections are still open. The report lists them so you can finish them by hand |
| `NOT READY TO ORDER` | Don't order this board. Something is unrouted, breaks a rule, or is smaller than your fab can make. The message tells you what |
| `NOT CHECKED` | KiCad's DRC didn't finish, so nobody has checked this board. Open it in KiCad, press B to fill the pours, and run *Inspect > Design Rules Checker* yourself |

**Check the board yourself before you order it.** Copperway isn't certified for anything. Its fab check looks at track widths, via sizes,
annular rings, hole spacing, and the gaps between copper, pads and the board edge. It doesn't look at solder mask webs, silkscreen,
assembly access, or whether the circuit works. Open the board in KiCad, run the DRC, follow every power net and connector, and compare it
with your schematic. If you're not sure about something, ask somebody who builds boards.

## Quick start

1. In KiCad, assign footprints, run *Tools > Update PCB from Schematic*, and draw the board outline on `Edge.Cuts`.
2. Move your connectors and key chips inside the outline. Leave everything else in the pile outside it, and save.
3. On the Copperway page, press **Choose KiCad file**, pick your project, then press **Route my board**. The very first run takes a bit
   longer while the router gets itself ready.
4. When it's done, press **Open board in KiCad**. The result is in a new `copperway-out` folder inside your project folder. Your own files
   aren't touched.

Prefer a terminal? Open the extracted folder in File Explorer, click the address bar, type `powershell` and press Enter. Then:

```powershell
$py = "$env:USERPROFILE\copperway\mamba\envs\pcbroute\python.exe"
& $py -m copperway.cli auto "C:\Users\you\Documents\KiCad\board\board.kicad_sch" `
    --frame "C:\Users\you\Documents\KiCad\board\board.kicad_pcb" -o "$env:USERPROFILE\copperway-results\board"
& $py -m copperway.cli report "$env:USERPROFILE\copperway-results\board"        # the result in words
```

If the board is already placed, give it just the `.kicad_pcb` file. The [quick start](docs/release/QUICK_START.md) walks you through a
sample board and shows what you should see. For WSL2 and Linux, use the [install guide](docs/INSTALL.md#windows-with-wsl2).

## Main options

| Option | Meaning |
|---|---|
| `--frame F.kicad_pcb` | The board with your outline and the parts you've placed. Those stay put, and Copperway places whatever is still in the pile |
| `--hint` | Let unlocked parts move. The outline still doesn't change |
| `--allow-outline-growth` | With `auto --frame --hint`, let the placer try bigger rectangular boards. Check it still fits before you order |
| `--budget 30m` | Roughly how long to spend. Setup, placement and the final checks can run past it |
| `--layers N`, `--both-sides` | For a schematic without a frame: number of copper layers (default 2), and parts on the bottom side |
| `--fab jlcpcb\|pcbway\|none` | Which fab's minimum sizes to respect (default `jlcpcb`). Anything below them gives `NOT READY TO ORDER` |
| `--keep-tracks all\|locked` | For a placed board: keep all its tracks and vias (the default) or just the locked ones, and route around them |
| `--rip-existing` | For a placed board: throw away the existing tracks first, apart from locked ones |
| `--only-nets PATTERN`, `--skip-nets PATTERN` | For a placed board: route only these nets, or everything but these. The other nets keep their tracks and vias. See [Route only some nets](docs/USER_GUIDE.md#route-only-some-nets) |

There's also `copperway place` (placement only), `copperway verify` (KiCad's DRC plus the fab checks) and `copperway report` (a summary of
a run). `copperway auto` exits with 0 if the routing and fab checks pass, 2 if either fails or nothing was placed, and 3 if the nets you
chose are done but you left others out. Look at `board_clean` for errors elsewhere on the board. The
[reference](docs/REFERENCE.md) covers the output files, the fields of `report.json`, and what to do when something goes wrong.

For automated checks, use `copperway verify out/best/board.kicad_pcb --strict --fab jlcpcb`, with `--schematic board.kicad_sch` to compare
against the original schematic. It only passes if KiCad's DRC is clean for the whole board and the fab check passes too. See
[strict verification](docs/REFERENCE.md#strict-verification).

## More to read

- [User guide](docs/USER_GUIDE.md), step by step, for people new to PCB design
- [How it works](docs/HOW_IT_WORKS.md): the whole system, the techniques and the reasons behind them
- [Limitations](docs/LIMITATIONS.md)
- [Documentation index](docs/README.md) for everything else, including every experiment we've run

## Licence

Copperway is source-available under the [PolyForm Shield License 1.0.0](LICENSE). That isn't an open-source licence. In short (the licence
itself is what counts):

- You can use it for free, at work too, and sell the boards you design with it.
- You can change it for your own use.
- You can't offer a product or service that competes with it. That covers a hosted routing service, a paid copy, or a competing fork, even a
  free one.

Versions published before the licence changed are still under the GNU General Public License, version 3 or later. The code that came from
KiCad (a patch of the KiCad-based PCBWorld routing engine) was removed on 2026-12-22. Commit `938b28b` is the last one that has it, along
with the legacy router that used it. The licence itself didn't change.

Some files come from other projects and keep their own licences, listed in [THIRD_PARTY.md](THIRD_PARTY.md). Check it before you
redistribute the test boards or the benchmark results.
