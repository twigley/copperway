# Quick start: your first board in 15 minutes

Status: draft for the first release, 2026-12-31. The commands were checked again on one Windows 11 laptop that day. Nobody has checked the
button steps on a clean PC.

This takes you from nothing to a routed sample board. The sample is a little test board we made ourselves, with 17 single-pad parts and 8
connections. It isn't a real product. It's just there so you can learn the steps before you try your own board.

**Before you order any board,** read [what works and what doesn't yet](../../README.md#what-works-and-what-doesnt-yet).

## What you need

- 64-bit Windows 10 or 11, with 4 GB of free disk space and an internet connection
- [KiCad 10 for Windows](https://www.kicad.org/download/windows/), in the folder that the installer suggests
- 10 minutes for the setup, and 2 minutes for the sample

You don't need git, Python, WSL, a graphics card or administrator rights.

## 1. Install (about 3 to 10 minutes)

1. Download the Copperway ZIP file. <!-- RELEASE: use the link of the tagged release, not main.zip -->
2. Right-click it and choose **Extract All**. Don't run Copperway from inside the ZIP.
3. Open folders until you see `Start-copperway`. Keep this folder, because Copperway runs from it.
4. Double-click `Start-copperway`. If Windows says "Windows protected your PC", choose **More info**, then **Run anyway**. It warns you because the
   file isn't signed. There's more about that in [the install guide](../INSTALL.md#if-windows-shows-a-warning).
5. The black window shows `[ok] KiCad 10.x` and how much disk space is free. Press Enter.
6. Wait while it downloads (about 0.4 GB) and installs (about 2.6 GB). It finishes with `Ready to route.` and opens the Copperway page in your
   browser.

**You should see** a page with **Choose KiCad file**, and a **Copperway** icon on your Desktop. Leave the black window open while you use the
page.

If a step fails, start `Start-copperway` again. It picks up where it left off.

## 2. Copy the sample board

You'll find the sample in `tests\fixtures\si` inside the extracted folder. Copy the whole `si` folder to `Documents\copperway-sample`. Working on
a copy is a good habit, because Copperway writes its results next to the board.

The folder contains `si.kicad_pcb` (the board) and `si.kicad_pro` (its rules).

## 3. Route it with the web page

1. On the Copperway page, press **Choose KiCad file** and select `si.kicad_pcb` in your copy.
2. Press **Route my board**.
3. Give it up to a minute. The first run is the slowest, because the router has to get itself ready.

**You should get:**

| Item | Value |
|---|---|
| Result word | `BOARD CLEAN` |
| Connections | 8 of 8 routed, 0 open |
| Vias | 2 |
| Time | 10 to 25 s, or 26 to 62 s for the first run, on a laptop with no Nvidia card |

4. Press **Open board in KiCad**. The result is in the `copperway-out` folder next to your copy. Your own files don't change.

KiCad shows the sample with tracks on it. Its Design Rules Checker should report 0 errors, 0 unconnected items and 35 warnings (17 missing
courtyards, 17 library notes, 1 isolated copper area). Those warnings are normal here: it's a made-up board, so its parts have no courtyards and
don't come from a library.

## 4. Route it from the command line (optional)

Open the extracted folder in File Explorer, click the address bar, type `powershell` and press Enter. Then run:

```powershell
$py = "$env:USERPROFILE\copperway\mamba\envs\pcbroute\python.exe"
& $py -m copperway.cli auto "$env:USERPROFILE\Documents\copperway-sample\si\si.kicad_pcb" -o "$env:USERPROFILE\copperway-results\si"
& $py -m copperway.cli report "$env:USERPROFILE\copperway-results\si"
```

**You should see** `BOARD CLEAN:` at the start of the last line, with exit code 0. The second command prints `BOARD CLEAN` again, with the number
of open connections (0) and where the files are.

## 5. Check the result with KiCad's own tool

```powershell
& $py -m copperway.cli verify "$env:USERPROFILE\copperway-results\si\best\si.kicad_pcb" --strict --fab jlcpcb
```

**You should see** `result: BOARD CLEAN`, `checks: kicad-cli passed, fab passed`, exit code 0.

## 6. Use your own board

1. In KiCad, assign footprints, run *Tools > Update PCB from Schematic*, and draw the board outline on `Edge.Cuts`.
2. Move your connectors and key chips inside the outline. Leave the small parts in the pile outside it, and save.
3. On the Copperway page, select your project and press **Route my board**.
4. Read the result word, open the board in KiCad, run the Design Rules Checker, and look at every power net.

The [user guide](../USER_GUIDE.md) explains each step properly. If the result wasn't what you hoped for, or you got stuck, please fill in the
[feedback form](FEEDBACK.md). It takes about 5 minutes, and you don't have to send us your board.

## If something goes wrong

| What you see | What to do |
|---|---|
| `KiCad 10 was not found` | Install KiCad 10 in its default folder. Start `Start-copperway` again |
| `Only x GB is free` | Free disk space, or install on another drive: `setx COPPERWAY_WORK "D:\copperway"` |
| The setup stops with a download error | Check your internet connection. Start `Start-copperway` again. A company network can block the download |
| The page does not open | Open `http://localhost:8765/` in your browser. The black window shows the real address |
| `INCOMPLETE` | Some connections stay open. The page lists them. Finish them by hand in KiCad |
| `NOT READY TO ORDER` | Do not order the board. Read the message: it names the open connection, the error or the fab limit |
| `NOT CHECKED` | KiCad's check did not finish. Run the Design Rules Checker in KiCad yourself |
