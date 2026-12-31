# User guide: from schematic to routed board

Status: current, 2026-12-31.

This guide is for you if you're designing one of your first boards, on Windows, with KiCad 10. It shows the Windows steps first and the WSL2
commands after them. The commands were checked against `copperway --help` and the code. The KiCad menu names come from general knowledge
of KiCad 10, so if one isn't quite where we say, look nearby.

## What Copperway does

You hand it a schematic and a board file with the outline and the parts you've already placed. It places the other parts, draws the copper
tracks, adds a ground pour, and has KiCad run its design rule check (DRC) on the result.

It doesn't replace your judgement. You decide the shape of the board and where the connectors and important chips go, and you look over the
result before ordering.

It's good at small boards with microcontrollers, USB and slow digital signals. Don't use it for RF, fast memory or high-current power
stages. The [limitations](LIMITATIONS.md) go into more detail.

### Words you will see

| Word | Meaning |
|---|---|
| board | The printed circuit board (PCB): a flat card with copper tracks that connect the parts |
| part | One component on the board, for example a resistor or a chip. Its footprint is the shape of its pads |
| pad | The copper area where a lead of a part is soldered |
| net | A group of pads that must be connected, for example all pads on ground |
| track | A line of copper on one layer of the board |
| via | A plated hole that joins a track on one layer to a track on another layer |
| pour | A filled copper area, normally ground |
| clearance | The minimum gap between copper of different nets |
| outline | The edge of the board: a closed shape on the `Edge.Cuts` layer |
| frame | The board file you give to Copperway: the outline plus the parts you placed |
| pinned | A part you placed inside the outline. Copperway never moves it |
| pile | The place outside the outline where KiCad puts all parts after "Update PCB from Schematic" |
| ratsnest | A thin line that shows two pads that still need a track. KiCad also calls them unconnected items |
| DRC | Design rule check: KiCad's check of clearance, width, holes and connections |
| fab | The company that builds your board |

> **On something else?** Once Copperway is installed, the steps are the same everywhere. For Linux, see
> [Native Linux](platforms/NATIVE_LINUX.md), start the page with `copperway ui`, and swap the Windows paths below for your own. For a Mac, see
> [macOS](platforms/MACOS.md). There's more about Windows without WSL in [Native Windows](platforms/NATIVE_WINDOWS.md). We've done full
> runs on native Windows on one Windows 11 laptop, and none yet on native Linux or macOS.

## 1. Prepare the board in KiCad (about 15 minutes)

1. **Finish the schematic.** Every part needs a footprint (*Tools > Assign Footprints* in the schematic editor) and a reference such as `R1`
   (*Tools > Annotate Schematic*). Copperway can't place a symbol without a footprint. It lists it as `no_footprint` in `placement.json`, and
   `copperway auto` stops with "Missing footprints".

   There's one exception. If you use `--frame` and your board already has a part with the same reference inside the outline, such as a mounting
   hole you only drew on the board, an empty footprint field is fine. That part stays where you put it.
2. **Set the layers and rules** under *File > Board Setup* in the PCB editor.
   - Pick the number of copper layers. Two is cheapest, four is easier to route.
   - Under *Design Rules*, enter the minimum clearance, track width and via size your fab can make. You'll find them on the fab's
     capabilities page. Copperway reads them from the project's `.kicad_pro` file.
   - A net class sets the track width for a group of nets. Give anything carrying a lot of current a net class with a wide track.
3. **Bring the parts in.** Run *Tools > Update PCB from Schematic* (F8) and press *Update PCB*. All the parts turn up in a pile next to the
   board area.
4. **Draw the outline** as a closed shape on the `Edge.Cuts` layer. A rectangle will do, and you can add rounded corners or holes. If it isn't
   closed you'll get the error `no Edge.Cuts outline`. Make it about 20% bigger than you think you need. A roomy board is easier to route,
   and you can shrink it later.
5. **Place the parts that matter** inside the outline:
   - connectors, switches and LEDs, and anything else the enclosure fixes in place;
   - mounting holes (if a part isn't in the schematic, it stays put and keeps that area clear);
   - the main chips: the microcontroller, regulator, USB chip, or a sensor that has to be in a certain spot;
   - a crystal next to its chip, if you like.

   Leave the small stuff (resistors, capacitors, diodes) in the pile. Copperway puts decoupling capacitors beside the power pins they
   belong to, and pull-up resistors next to the pin they serve.

   **Warning:** a part counts as placed if any of its pads is inside the box around your outline. Keep the pile well clear, and don't
   leave a stray resistor on the board unless that's really where you want it.
6. **Save and close the PCB editor.** There's no need to draw any tracks. Starting from a schematic, the router replaces every track and via
   that isn't locked. To keep one you routed by hand, select it and press **L** to lock it.

The board can simply be the project's own `.kicad_pcb`. If it was saved by KiCad 9 or older, Copperway upgrades a copy to KiCad 10 and leaves
your file alone.

## 2. Run Copperway

### Option A: the web page and one icon

We've used the full install and the page on the developer's Windows 11 laptop, but not on a clean Windows PC.

1. Install Copperway once, following the [install guide](INSTALL.md). On native Windows, `Start-copperway` puts the icon on your Desktop. In
   WSL2, run this once in the WSL terminal:

   ```bash
   .work/mamba/envs/pcbroute/bin/copperway ui --make-shortcut
   ```

2. Double-click **Copperway** on the Desktop. A console window opens, and your browser shows the page. Closing the console window stops
   Copperway.

No icon? Double-click `Start-copperway` again, or in WSL2 run `bash scripts/copperway-ui.sh` or `copperway ui` (options: `--port N`,
`--no-browser`). `copperway ui --remove-shortcut` takes the icon away, and `--dest DIR` puts it in another folder. If something seems to be
missing, `python -m copperway.ui.doctor` will tell you what to fix.

### Option B: the command line

On native Windows, open the extracted folder in File Explorer, click the address bar, type `powershell` and press Enter. Then run:

```powershell
$py = "$env:USERPROFILE\copperway\mamba\envs\pcbroute\python.exe"
& $py -m copperway.cli auto "C:\Users\you\Documents\KiCad\board\board.kicad_sch" `
    --frame "C:\Users\you\Documents\KiCad\board\board.kicad_pcb" -o "$env:USERPROFILE\copperway-results\board"
```

Put quotes around any path with spaces in it. From here on, the guide shows the WSL2 version of each command.

In WSL2, open a WSL terminal. The Windows folder `C:\Users\you\Documents\KiCad\board` is
`/mnt/c/Users/you/Documents/KiCad/board` in WSL.

```bash
cd ~/copperway
export PATH="$PWD/.work/mamba/envs/pcbroute/bin:$PATH"
copperway auto "/mnt/c/Users/you/Documents/KiCad/board/board.kicad_sch" \
    --frame "/mnt/c/Users/you/Documents/KiCad/board/board.kicad_pcb" -o ~/out/board
```

Use a new `-o` folder each time, so your earlier results are still there to compare.

Here's what happens while it runs:

1. Copperway reads the schematic through `kicad-cli`, and stops if a part or a sheet is missing from what comes back. It then places the pile
   around your parts and prints `placed: <file> (W x H mm)`. If cut-outs divide the board into areas joined by narrow strips, it keeps each part
   in the area its connections are in, tells you so, and names any part that wouldn't fit there.
2. The router starts, on your graphics card if it can use it and otherwise on the CPU. It tells you what it's doing as it goes
   ([how to read the progress lines](#read-the-progress-lines)).
3. It stops when everything is routed, when it's no longer getting anywhere, or when it reaches the time limit (`--budget`, 30 minutes by
   default for the whole run). Easy boards finish much sooner. If something is still unrouted and there's time left, it tries those connections
   again in different orders and only swaps in the new version if it connects more. So a run like that takes longer, but still stays within
   the limit.

   Placement doesn't get all that time. Its optional improvement rounds stop after 40% of what's left, or 10 minutes at most. On a big board
   with a short budget, 5 minutes for example, the placement will be rougher so that the router gets its share.
4. KiCad's DRC checks the result, and the run ends with a line such as
   `BOARD CLEAN: <folder> (W x H mm, unrouted 0, DRV 0); report: <file>`.
5. If the first attempt isn't clean and there's time, Copperway places the parts again with more space between them, routes again, and keeps
   whichever attempt is best.

### Stop a run early

You can stop before the time limit and keep the tracks that are finished. Press **Stop** once on the web page, or **Ctrl+C** once on the
command line.

The router then takes up to about 30 seconds to settle the connections still competing for space and tidy up. After that it finishes as
usual: it writes the board, KiCad checks it (which can take a few minutes on a big board), and you get the report and the picture. The result
tells you that you stopped it, and how much is still open:

```
You stopped the run while it was resolving conflicts. 12 connection(s) are open.
```

To route the rest later, give Copperway the board from the `best` folder and keep all its tracks
([how to do that](#route-a-board-that-already-has-tracks)).

If it hasn't drawn any tracks yet, because it's still reading the board or placing parts, there's nothing to keep, and it says so. If an
earlier attempt in the same run did produce a routed board, you get that one.

If you want it to stop right now, press **End at once** on the page, or **Ctrl+C** a second time. You won't get a result. Either way, your
own files are never changed.

### Start from a board of another tool

`copperway auto` can also start from an Altium (`.PcbDoc`), Eagle (`.brd`), PADS (`.asc`), Allegro (`.brd`), EasyEDA (`.json` or `.zip`) or
gEDA (`.pcb`) board. It uses `kicad-cli pcb import` (KiCad 10 or newer) to convert it, saves the KiCad board in `<output folder>/import/`,
and carries on from there.

```bash
copperway auto board.PcbDoc -o out/
copperway import board.PcbDoc -o out/    # import and check only
```

Read the warnings it prints after the import before you trust the result.

- **Design rules** are the big one. KiCad usually brings over no net classes and no board minimums. If the imported board has tracks and vias,
  Copperway takes its track width, via size and clearance from those and prints a line saying so (see
  [where the design rules come from](#where-the-design-rules-come-from)). If there's no copper, it falls back on its own defaults (0.2 mm
  clearance, 0.25 mm track, 0.6 mm via with a 0.3 mm hole) and says that too. A board drawn at 0.127 mm then gets far too much clearance. To
  avoid that, put a `.kicad_pro` file with the right rules next to the imported board before you route.
- **Outline and nets:** you get a warning if there's no outline on `Edge.Cuts`, or no nets.
- **Layers:** you get a warning about anything on an undefined layer, because KiCad can't run its DRC on those.
- **Formats:** Allegro, EasyEDA and gEDA rely on KiCad detecting the format by itself, which its own help doesn't mention. Treat them as
  experimental. A ZIP with several EasyEDA Pro boards in it fails, so import one board at a time.

The full import report is in `<output folder>/import/import_report.json`. A successful import doesn't prove that every shape came across
correctly, so compare the board with the original in KiCad.

### Route a board that already has tracks

If you give Copperway a board you've placed yourself (`.kicad_pcb`), it only does the routing. Any tracks, arcs and vias already on it stay by
default. We call that "kept copper".

```bash
copperway auto "/mnt/c/Users/you/Documents/KiCad/board/board.kicad_pcb" -o ~/out/board
```

- Kept copper is never moved, cut or removed, and other nets keep their distance from it.
- Pads it already joins count as connected. The router only adds what's missing, starting from the pads or from the loose ends of your tracks.
- If a kept track is in the way of a connection, that connection stays open. Move or delete the track in KiCad and run again.
- If you've routed only one half of a differential pair (say `USB_D+`), the router runs the other half beside your tracks, on its own side, at
  the pair's gap. After that it connects the rest as usual.

To keep only some of the tracks, lock those in KiCad (select them and press **L**) and run with `--keep-tracks locked`. Everything else gets
replaced. `--rip-existing` does the same thing.

Teardrops, the little flares of copper where a track meets a pad or via, are handled for you. When a track goes, its teardrops go with it.
KiCad makes new ones when it checks the routed board, if your board settings ask for them. If that check couldn't run, the router says so,
and you can add them yourself with **Edit** > **Edit Teardrops...**.

```bash
copperway auto "/mnt/c/Users/you/Documents/KiCad/board/board.kicad_pcb" --keep-tracks locked -o ~/out/board
```

The [web page](#option-a-the-web-page-and-one-icon) offers the same choice. Pick a board that has tracks and you'll see "Tracks already on the
board", with **Keep all tracks** (the default) and **Keep locked tracks only**.

### Route only some nets

A common way to work is to route the fussy nets by hand (a crystal, a USB pair, a motor supply) and leave the rest to the router. Two options
let you choose the nets, on a board that's already placed:

- `--only-nets PATTERN` routes only the nets that match.
- `--skip-nets PATTERN` leaves out the nets that match, and routes everything else.

**Fussy nets by hand, then the rest.** Say those are the USB pair and the crystal:

1. Route the USB pair and the crystal in KiCad, and save the board.
2. Let the router do the others. It keeps your tracks and goes round them:

   ```bash
   copperway auto board.kicad_pcb --skip-nets "USB_D*" --skip-nets "XTAL*" -o ~/out/rest
   ```

3. Check the whole board. Step 2 didn't route everything, so it will never tell you the board is ready:

   ```bash
   copperway verify ~/out/rest/best/board.kicad_pcb --strict
   ```

If your own nets are completely finished, you can also leave out `--skip-nets`. The router finds nothing to add to them, and its verdict then
covers the whole board. Use `--skip-nets` when a net mustn't get any new tracks, perhaps because you want to finish it yourself.

**One group at a time.** Feed the result of each run into the next. The last run has no net options, so it checks the whole board:

```bash
copperway auto board.kicad_pcb --only-nets "SPI_*" --only-nets "class:Power" -o ~/out/one
copperway auto ~/out/one/best/board.kicad_pcb -o ~/out/two
```

Writing patterns:

- Use the net name as KiCad shows it, including the sheet path, such as `/usb/D+`. Capitals matter.
- `*` matches any text and `?` matches one character. Put the pattern in quotes.
- `class:NAME` picks every net in a net class.
- Repeat the option for each pattern. If a name starts with a minus sign, write `--only-nets=-5V`.
- If a pattern matches nothing, the run stops and suggests similar names.

What happens to the copper:

- **Nets you left out** keep all their tracks and vias, locked or not. The router goes round them.
- **Nets you chose** keep their tracks too, and get only what's missing. To route them from scratch, add `--keep-tracks locked`. That replaces the
  unlocked tracks and vias of the nets you chose, and nobody else's.
- **Pours of the other nets** keep their outline, and KiCad refills them around the new tracks. A new track can split such a pour in two. The
  router won't fix that, because it would mean adding copper to a net you left out. It tells you how many connections opened up that way, so
  you can route that net in a later run.
- **Differential pairs** are always routed together. If you choose one half, the other comes along, and a line tells you so. If you leave out just
  one half, the run stops: leave out both or neither.

The result covers the nets you chose first and then the whole board. See [open the result](#3-open-the-result).

### Where the design rules come from

The router uses the first of these that applies:

1. A rules file that you give with `-c`.
2. The project: the `.kicad_pro` file (net classes and board minimums) and the `.kicad_dru` file next to the board.
3. The tracks and vias that the board already has. This applies only if the board has no project rules: no
   `.kicad_pro`, or one that holds only KiCad's default values. The router takes the narrowest common track width, the
   via size and the smallest gap that the designer used, and prints one line that says so.
4. The router's own defaults: 0.2 mm clearance, 0.25 mm track, 0.6 mm via with a 0.3 mm hole.

Whatever it finds, nothing goes below the fab's minimums (`--fab`). To skip step 3, add `--rules-from-copper off`.

When step 3 is used, the rules are also written into the `.kicad_pro` next to the output board, so that KiCad's check and your own use the same
values. Your input file isn't changed. You'll find the values under `rules_from_copper` in `report.json`, and the details in
[rules from the existing copper](REFERENCE.md#rules-from-the-existing-copper).

### Give rules that KiCad does not hold (rules file)

Most rules belong in KiCad: net classes, board minimums and custom rules. Copperway reads all of those. A rules file is for the things
KiCad has no place for, such as a current, a voltage, an impedance, or a group of nets that should be the same length. Pass it with `-c`:

```bash
copperway auto board.kicad_pcb -c rules.yaml -o ~/out/board
```

Here is an example `rules.yaml`. Every key is optional, and patterns use `*` and `?` as in KiCad.

```yaml
fab: {profile: pcbway, outer_copper_mm: 0.035, dielectric_h_mm: 0.2, er: 4.5}
nets:
  "+12V": {current_a: 3}         # a width from IPC-2221: 1.37 mm on 35 um copper, 10 C rise
  "HV*": {voltage_v: 300}        # a clearance from IPC-2221B table B2
  "SENSE_A": {width_mm: 0.3}
diff_pairs:
  - {p: USB_D+, n: USB_D-, zdiff_ohm: 90, gap_mm: 0.2}
length_groups:
  - {name: SPI, nets: [SPI_SCK, SPI_MOSI, SPI_MISO], max_skew_mm: 1.0}
keepaway:
  - {a: SW_NODE, b: AUDIO_IN, min_mm: 2.0}
via_necks:
  - {net: M1_LS, min_mm: 1.4, across: y, weights: {F.Cu: 1.0, In4.Cu: 0.434}, window: [105.6, 107.3, 120.3, 109.8]}
```

What the router does with each key:

| Key | Effect |
|---|---|
| `nets.<pattern>.width_mm`, `current_a`, `z0_ohm` | The track width of the net. A wider KiCad net class wins. A current on a board with inner layers is sized for an inner layer. Set `fab.inner_copper_mm` for that |
| `nets.<pattern>.voltage_v` | The clearance of the net, from IPC-2221B table B2 or from `fab.voltage_clearance_table`. It also holds beside a pad with a smaller clearance of its own. KiCad's DRC does not check it there |
| `nets.<pattern>.role` | Recorded in the report only. It changes no routing |
| `diff_pairs` | The two nets route as a pair. `gap_mm` sets the gap, `zdiff_ohm` sets the width |
| `length_groups` | After routing, the shorter nets of the group get bumps until the group is within `max_skew_mm` |
| `keepaway` | The nets of `a` and the nets of `b` stay `min_mm` apart: tracks, vias and pads. Other nets are not affected |
| `fab` | `profile` selects the fab when you do not give `--fab`. The other values feed the widths and clearances above |
| `via_necks` | A via of another net may cut a hole in the net's pour (a bus) only where at least `min_mm` of copper stays across the bus. See [Via necks](#via-necks) |

If there's a mistake in the file, the run stops before routing and names each problem, for example
`rules.yaml: nets."+12V".widht_mm: unknown key` or `rules.yaml: net_pattern MOTR_*: matches no net`.

The rules also go into the output project: a net class `prt_*` for each set of values, and the keep-aways and length groups as custom rules in
the `.kicad_dru`. That way KiCad shows them and its DRC checks them. Your input files stay as they were, so when you copy the board back, copy
the `.kicad_pro` and `.kicad_dru` too. Otherwise KiCad carries on with the old rules. The report has the details under
`rule_audit.rules_file` and `rules_file`.

Even without `-c`, the router reads one thing from your net names: voltages above 30 V. A net called `+48V` gets the clearance that IPC-2221B
table B2 gives for 48 V (0.6 mm), if its KiCad net class asks for less. You'll see a line for each one, such as
`rule from the net name: +48V gets 0.6 mm clearance`, and the rule goes into the output project as above. `-c none` turns this off.

`copperway infer-constraints board.kicad_pcb` guesses a lot more from the names, such as power widths, pairs and keep-aways, and writes it to a
file. Read that file through before you pass it with `-c`. They're guesses.

#### Via necks

A bus is a wide pour that carries a lot of current, such as a motor supply. Every via from another net that goes through it punches a hole
in it, clearance included. Two of those side by side can leave a dangerously thin neck of copper. A `via_necks` entry says how much has
to be left.

| Field | Meaning |
|---|---|
| `net` | The net of the bus pour. The board must have a pour of this net. Required |
| `min_mm` | The copper that must stay across the bus at each via, in mm. Required |
| `across` | `y` (the default): the bus runs along x, and the router measures along y. `x`: the other way |
| `weights` | Copper layers and their weights, for example `{F.Cu: 1.0, In4.Cu: 0.434}` for thinner inner copper. The first layer sets where the bus is. Default: the first layer of the pour, weight 1 |
| `probe_mm` | The router also measures this far to each side of the via. Default 0.3 |
| `window` | `[x0, y0, x1, y1]` in mm: only the bus inside this box counts, and only vias inside it are checked |

The router stays away from places where a single via would already leave too little copper. After routing, it checks all the vias together. If
two of them leave too little between them, it routes one of those connections again, and leaves it open if it still breaks the rule.

It measures the filled pours on your input board, so press **B** in KiCad to fill them before you route. If a pour isn't filled, you get a
warning and the router measures its outline instead. KiCad has no rule like this, so its DRC won't check it. The result is under
`rules_file.checks.via_necks` in the report.

#### Guides

`--guides guides.yaml` lets you steer individual nets. `order` routes a net first, and `lock_on_success` also holds on to it once it's
routed. `corridors` (a polygon on one copper layer) and `via_regions` (a circle) make it cheaper for the net to stay inside them.

`mode_pref`, `anchors` and `weights` are refused. This router has no shove mode, and nothing ever used the other two.

#### Route again with `revise`

`copperway revise ~/out/board --guides guides.yaml` takes an earlier result and routes the guided nets again. Their tracks go, everybody else's
stay. Look for the result in `~/out/board/revise-<N>/best/`.

### Read the progress lines

Each line shows the time so far, the time limit, what's happening, and what comes next. The web page shows the same text. For example:

```
[2:10 of 10:00] Resolving conflicts: 112 of 125 connections settled, 13 still competing for space.
```

| Stage | What happens |
|---|---|
| Reading the board | Copperway loads the board and its design rules |
| Placing the parts | Only for a schematic: Copperway puts the parts on the board |
| Routing | The router finds a first path for each connection. Tracks of different nets can still overlap |
| Resolving conflicts | The router moves tracks that need the same space until no two nets overlap |
| Finishing | The router straightens tracks and removes vias that are not needed |
| Checking | KiCad runs its DRC on the new board |

A connection is **settled** once it has a path nobody else wants. Until then it's competing for space: it has a path, but another net is using
part of it. In the first pass, **tried** only means that a connection has had its turn.

The number of settled connections sometimes goes down. Moving one track can put it in somebody else's way, and then that one has to be sorted
out too. That's also why there's no percentage or time remaining: we'd be making it up.

`Still working` means that Copperway is busy but has no new count to show. Placement and the final checks can run past the time limit. Log files
get fewer lines than a terminal does.

The router counts the connections it planned. The final `unrouted` number comes from KiCad, which also counts connections made by pours, so the
two can differ.

Some useful options:

- `--layers 4` gives you four copper layers. Only use it for a schematic without `--frame`. With a frame, the frame decides.
- `--both-sides` allows parts on the bottom, on boards where Copperway chooses the outline.
- `--hint` treats your board as a starting point. Copperway places your passives and single-pin helpers again and may move any part that isn't
  locked, so lock your connectors and anything else that has to fit the enclosure. The outline doesn't change.
- `--allow-outline-growth` (together with `auto --frame --hint`) lets the board get bigger. Only use it if a larger rectangle would really fit,
  and check `outline_delta_mm` and the final Edge.Cuts shape in KiCad afterwards.
- `--fab jlcpcb|pcbway|none` says whose minimum sizes to respect (default `jlcpcb`).

## 3. Open the result

1. Open `~/out/board/best/board.kicad_pcb` in KiCad 10. In Windows Explorer, the Linux folder is
   `\\wsl.localhost\<distro>\home\<you>\out\board\best`.
2. If the pour looks empty, press **B** to refill it.
3. Have a good look, in the 2D editor and the 3D viewer (*View > 3D Viewer*). Are the parts, outline and silkscreen what you expected?
4. Read the report:

   ```bash
   copperway report ~/out/board
   ```

| Line | What it means for you |
|---|---|
| `BOARD CLEAN` | All connections are made and KiCad finds no DRC error. Look at the board anyway |
| `ROUTER CLEAN (board DRC has errors)` | All connections are made and the tracks are correct, but something else is wrong. Placement is often the cause: see section 4 |
| `CONNECTED, router DRC errors` | All connections are made, but some tracks break a rule. Open KiCad's DRC and fix them |
| `RULES NOT MET (no KiCad error, ...)` | All connections are made, but a rule of your rules file is not met. Each `rule: rule not met:` line names one and by how much. Fix it by hand, or change the rule |
| `CHOSEN NETS CONNECTED; WHOLE BOARD NOT CONNECTED (5 open in nets left out)` | You left nets out. The nets that you chose are connected, and 5 connections of the other nets are open. The board is not ready to order |
| `CHOSEN NETS CONNECTED; WHOLE BOARD CONNECTED (2 net(s) left out: run copperway verify)` | The nets that you left out are connected too, for example by hand. Check the whole board with `copperway verify --strict` |
| `CHOSEN NETS INCOMPLETE; ...` | Some connections of the nets that you chose are not made. See section 5 |
| `INCOMPLETE` | Some connections are not made. `unrouted` gives the count, and each `open:` line names one. See section 5 |

`out/report.json` has the same verdict as `connected`, `router_clean` and `board_clean`. `out/best/report.json` adds `skipped_rules`,
`quality` and `geometry`. The [reference](REFERENCE.md#reportjson) explains every field.

## 4. What the warnings mean

If you start from a schematic, KiCad checks the placed board before any routing happens. Open connections are normal at that point. A
short circuit isn't, but if moving a part would fix it (a capacitor sitting too close to a fixed connector, say), `auto` skips that
placement and can try another. It does the same when parts are unplaced or footprints are missing. If KiCad's check can't run or can't be read,
the attempt stops.

Some problems can't be fixed by moving things: two fixed parts in each other's way, an error inside one footprint, a footprint of the wrong
type, or a pad with too few links to its pour. Those go in the report, and routing carries on. Look at `kicad_check.blocking_error_counts` and
`kicad_check.nonblocking_error_counts` in `placement.json`, or under the attempt in `report.json`. The full list with the details is in
`kicad_check.errors`.

`place` exits with 2 if the placement was blocked and 1 if the check failed. Exit 0 can still leave errors on the board, so look at the final
DRC and run `copperway verify --strict` on the routed board before you have it made.

Clearances can surprise you here. Say `Default` asks for 0.2 mm and your Power class for 0.5 mm. A Power pad then needs at least 0.5 mm to
any pad on another net, while signal pads on the same part can still use their own spacing. If a net is in several classes, the one with
priority decides, as in KiCad. Keep the matching `.kicad_pro` next to the schematic.

- **`skipped_rules` isn't empty.** Your `.kicad_dru` or Board Setup asks for something the router can't do, such as a rule that only applies in
  one area. The list says which rules those are, and the DRC afterwards shows whether it mattered. There's more in the
  [DRU audit](design/DRU_AUDIT.md).
- **`skipped_rules` says "Write A.NetName in the rule".** KiCad 10 never finds `A.Net == 'name'` true, so its DRC quietly ignores that rule. The
  router does follow it. Change `A.Net` to `A.NetName` in the `.kicad_dru` and KiCad will test it too.
- **`kicad_cli.by_type` lists things like `silk_overlap`, `silk_over_copper` or `lib_footprint_issues`.** That list mixes warnings and errors.
  Only `errors` decides `board_clean`. Overlapping silkscreen is cosmetic, so move or hide a label. `lib_footprint_issues` only comes from
  `copperway verify`, and means that a footprint differs from the library copy or its library isn't in your table.
- **`courtyards_overlap` or `copper_edge_clearance`.** Two parts are too close together, or copper is too close to the edge. Move the part, or make
  the outline bigger, and run again.
- **`unplaced` isn't empty.** Those parts didn't fit, so that attempt wasn't routed. Make the outline bigger, move the large parts, or try
  `--hint`.
- **`netclass_wider` and `narrower_than_designer` in `quality`** show which nets came out at which width, compared with their net class or the board
  you supplied. Look at the power nets yourself. A thin track on a supply is a risk.
- **`note: ... via(s) are smaller than their net class asks`.** With the normal size, those connections would have stayed open. The smaller vias
  still respect your project's and your fab's minimums. If you don't want them, raise the minimum via size in
  *Board Setup > Design Rules > Constraints* and run again. See [smaller vias](REFERENCE.md#smaller-vias).
- **`must`, `cost` and `should` from `copperway verify`:**
  - `must`: your fab can't make this board (tracks or vias below its minimum).
  - `cost`: it can, but will charge extra (small vias).
  - `should`: layout advice, such as a decoupling capacitor that's a long way from its chip pin.

  Run it with your own fab: `copperway verify ~/out/board/best/board.kicad_pcb --fab jlcpcb` (or `pcbway`, `none`).

## 5. Finish a missing connection by hand

A crowded board often ends with a few connections missing. You can finish those in KiCad.

1. Run `copperway report ~/out/board`. Each `open:` line gives the net, its two ends and their positions in mm. The web page shows the same
   list. For example:

   ```
   why:     1 no room between other nets
   open:    VCC: D4 pad 1 at (107.95, 111.89) mm to D2 pad 1 at (107.95, 118.24) mm (other nets hold the room)
   ```

   The `why:` line counts the reasons, and [the table below](#what-to-do-for-each-reason) says what to do about each.

2. Open the board, run *Inspect > Design Rules Checker* and press *Run DRC*. Click an entry under **Unconnected items** to jump to it. A thin
   ratsnest line shows the two pads that need joining.
3. Pick the interactive router (*Route > Route Single Track*, key **X**), then click the first pad and the second. If a part or track is in the
   way, move it first, or press **V** while routing to drop a via and carry on on another layer.
4. Run the DRC again, until there are no errors and nothing unconnected.

### What to do for each reason

| Text in the report | What it means | What you can do |
|---|---|---|
| No way past the fixed obstacles | A pad is closed in by other pads, keep-outs, kept tracks or the board edge. More time does not help | Look at the pad in KiCad. Move the part that closes it, remove a keep-out, or unlock a track. If your fab allows it, set a smaller clearance, track width or via in the net class |
| No place for a via to the pour | A pad must reach a pour on another layer, but no via fits near it | Make room beside the pad, or draw a short track to a free place |
| No room between other nets | A way exists, but tracks of other nets fill it | Move the parts apart, make the outline larger, or use more copper layers. To close one connection by hand, move the tracks of the nets that the report names |
| Gave way to another net | It had a path, but the router used the room for another connection | As above. You can also route this net first, with `order` in a [guides file](#guides) |
| No way in the area searched | The only way is a long detour | Route it by hand along the detour, or remove the obstacle between the pads |
| Left out of this run | You left the net out with `--only-nets` or `--skip-nets` | Route it by hand, or in a later run |
| Not finished in the time limit | The router stopped before it finished this connection | Give more time with `--budget` |
| A way is left | A legal way exists, but the router did not find it | Route it by hand. This is normally quick |
| Removed for a rule | The path broke a `via_necks` rule | Change the rule, or move parts away from the bus |
| Joined by the router, open in KiCad | The router counts on a pour that does not reach the pad. Tracks often cut the pour into pieces | Refill the pours (press **B**), then add a via or a short track to the main part of the pour |

`open_reasons` in `report.json` goes further: where it is, what's in the way, and which rule would open up a closed pad. The
[reference](REFERENCE.md#reasons-for-open-connections) lists the fields.

If a lot of connections are open, don't fight the tracks. The placement is probably too tight. Make the outline bigger, move one or two of the
large parts, and run again into a new folder. A second run with `--hint` lets Copperway rearrange more of the parts for you.

## 6. Before you order

1. Run KiCad's DRC. There should be no errors and nothing unconnected.
2. Make sure the result doesn't say `NOT READY TO ORDER`. Run `copperway verify --fab <your fab>` and check that there are no `must` entries. The
   router keeps its own tracks and vias within the fab's minimum sizes (`jlcpcb` by default, or `pcbway` or `none`) and measures the finished
   board. Anything marked `input` comes from your footprints, pours or board rules. Copperway never edits those, so change them in KiCad.
3. Go through the 3D view and every layer. Do the connectors sit where the enclosure expects them, facing the right way?
4. Look at every track that carries real current. The router doesn't know what your currents are.
5. Make the manufacturing files in KiCad (*File > Fabrication Outputs*) and open the Gerbers in a viewer.

What you get from Copperway is a good first draft that has passed the DRC. Nobody has reviewed the design. If the board matters, ask an
experienced designer to look at it.

## If it did not work

Run these two checks first, then look through the [troubleshooting table](REFERENCE.md#troubleshooting):

```bash
copperway check-env                                 # kicad-cli and the torch device
cat ~/out/board/framed_s1/placed/placement.json    # what was placed, no_footprint, unplaced
```
