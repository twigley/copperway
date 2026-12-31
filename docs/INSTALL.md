# Install

Status: current, 2026-12-31.

| Your computer | Go to | How well tested it is |
|---|---|---|
| Windows 10 or 11 | [Windows](#windows) | Two runs on one Windows 11 laptop, from a board that was already placed. The run on the CPU was clean in 72.5 s. On 2026-12-22 a full install with the start file into an empty folder worked, and three boards routed on the CPU. Nobody outside the project has tried it on a clean PC |
| Windows with WSL2 (Linux inside Windows) | [WSL2](#windows-with-wsl2) | Where most of the development and testing happens |
| Mac | [macOS](#macos) | Tried on one Apple Silicon Mac, but never a full run from start to finish |
| Linux | [Linux](#native-linux) | On 2026-12-31 the setup worked on a fresh Ubuntu 24.04 machine without a graphics card, and the sample board came out clean. Nobody has tried it on a desktop PC |

Not sure? Start with the Windows section. The others are optional.

## Windows

You'll need 64-bit Windows 10 or 11, 4 GB of free disk space, and an internet connection the first time. You don't need WSL, git, Python, a
graphics card or administrator rights.

1. Install [KiCad 10 for Windows](https://www.kicad.org/download/windows/), in the folder the installer suggests.
2. Download [Copperway as a ZIP file](https://github.com/twigley/copperway/releases/latest/download/copperway.zip).
3. Right-click it and choose **Extract All**. Don't try to run Copperway from inside the ZIP.
4. Open folders until you see `Start-copperway`. Keep this folder, because Copperway runs from it.
5. Double-click `Start-copperway`. It looks for KiCad 10 and checks your disk space. If something's missing it stops and tells you what to do.
6. Press Enter. It downloads about 0.4 GB and uses about 2.6 GB in a folder called `copperway` in your user folder. On a fast connection
   that takes 3 to 4 minutes (168 s on 2026-12-22, with part of the download cached). You may see a warning about package scripts, which is
   normal.
7. Your browser opens the Copperway page. Leave the black window open while you use it. Closing it stops Copperway.

Next time, just double-click the **Copperway** icon on your Desktop.

If the setup stops halfway, perhaps because the connection dropped, double-click `Start-copperway` again. It carries on from where it got to,
and it can repair an install with bits missing.

### If Windows shows a warning

You might see "Windows protected your PC" or "Open File - Security Warning". That's because the file came from the internet and isn't
signed. Check that you downloaded it from the link above, then choose **More info** and **Run anyway**, or **Run**. We haven't been able to test
every version of this warning.

`Start-copperway` runs a PowerShell script. It allows scripts for that one run only and leaves your PC's settings alone. Some company PCs
block scripts altogether, in which case you'll need to ask your administrator.

### Update or remove Copperway

To update, download the new ZIP, extract it, and double-click `Start-copperway` in the new folder. It reuses the existing install and updates
the icon. You can then delete the old folder.

To remove it, delete the `copperway` folder in your user folder, the folder you extracted, and the Desktop icon.

### If you have the old version with the name pcbroute

Copperway was called `pcbroute` until 2026-12-25, and it doesn't use the old install.

1. Double-click `Start-copperway` to make a new one.
2. Delete the `pcbroute` folder in your user folder, the old extracted folder and the old Desktop icon.
3. If you set any variables starting with `PCBROUTE_`, change that part to `COPPERWAY_`.

You'll still see the old name in two places: the Python environment inside the install, and the compiled part `pcbroute_core`.

### The command line on Windows

Open the extracted folder in File Explorer, click the address bar, type `powershell` and press Enter. Then run:

```powershell
$py = "$env:USERPROFILE\copperway\mamba\envs\pcbroute\python.exe"
& $py -m copperway.cli auto "C:\Users\you\Documents\KiCad\board\board.kicad_sch" `
    --frame "C:\Users\you\Documents\KiCad\board\board.kicad_pcb" -o "$env:USERPROFILE\copperway-results\board"
& $py -m copperway.cli report "$env:USERPROFILE\copperway-results\board"
```

`Start-copperway` takes a few options, for example `.\Start-copperway.cmd -CheckOnly`:

| Option | What it does |
|---|---|
| `-CheckOnly` | Runs the checks and stops. Nothing changes |
| `-DryRun` | Runs the checks and prints the setup steps. Nothing changes |
| `-Gpu` | Installs GPU support. Read [GPU support](#gpu-support) first |
| `-NoShortcut` | Leaves out the Desktop icon |
| `-NoStart` | Sets everything up but doesn't open the page |

To install somewhere else, set `COPPERWAY_WORK` first with `setx COPPERWAY_WORK "D:\copperway"`, then open a new window. Developers can
call `scripts\setup_env.ps1` directly. See [Native Windows](platforms/NATIVE_WINDOWS.md).

## Check the install

The Copperway page has a **Setup check**. You can run the same thing in a terminal, from the Copperway folder:

| Platform | Command |
|---|---|
| Windows | `& $py -m copperway.ui.doctor` (with `$py` from the section above) |
| WSL2, Linux, macOS | `.work/mamba/envs/pcbroute/bin/python -m copperway.ui.doctor` |

It checks Python, your platform, the graphics card and `kicad-cli` (KiCad's command-line program), and says how to fix whatever it finds. A
`FAIL` line has to be fixed. A `WARN` line is just for your information.

There's a deeper test for developers, `copperway check-env`. It prints `overall: OK` if the platform and KiCad's design rule check (DRC) both
work. The askiff round-trip is only advisory, so a failure there shows up as `WARN`.

## Windows with WSL2

Use this if you already work in WSL2, or if you have an Nvidia card and want its full speed. You need Ubuntu 24.04 in WSL2, `curl`,
and KiCad 10 installed on Windows in its default folder.

1. Get the code and run the setup script in a WSL terminal. It doesn't need `sudo`, and you can run it again whenever you like.

   ```bash
   curl -fL https://github.com/twigley/copperway/releases/latest/download/copperway.zip -o copperway.zip
   python3 -m zipfile -e copperway.zip . && mv copperway-*/ ~/copperway
   cd ~/copperway
   bash scripts/setup_env.sh
   ```

   If you'd rather have the latest code, use `git clone https://github.com/twigley/copperway.git ~/copperway` instead of the first two lines.

2. Put an icon on the Windows Desktop, then double-click it:

   ```bash
   .work/mamba/envs/pcbroute/bin/copperway ui --make-shortcut
   ```

3. If you want to type `copperway` without the full path, add its folder to your `PATH`:

   ```bash
   export PATH="$PWD/.work/mamba/envs/pcbroute/bin:$PATH"
   ```

4. Got an Nvidia card? The ZIP file includes the fast search core, and the setup installs it. If you cloned the repository instead,
   [build the core](#build-the-search-core-for-an-nvidia-card) as well. It makes a big difference.

Copperway looks for `/mnt/c/Program Files/KiCad/*/bin/kicad-cli.exe`. If your KiCad lives somewhere else, set `COPPERWAY_KICAD_CLI` to the full
path of `kicad-cli`.

## macOS

We've tried this on one Apple Silicon Mac, without a full run from start to finish. The router uses the CPU.

1. Install KiCad 10 from the [KiCad macOS page](https://www.kicad.org/download/macos/), or run
   `brew install --cask kicad`.
2. Get the code and run `bash scripts/setup_env.sh`, as in step 1 for WSL2.
3. Run `.work/mamba/envs/pcbroute/bin/copperway ui --make-shortcut`. It puts `copperway.command` on the Desktop.

There's more in [macOS](platforms/MACOS.md).

## Native Linux

Nobody has done the full setup on a real Linux PC yet, so please tell us if you do. You need Ubuntu, Debian or Fedora with KiCad 10.

1. Get the code and run `bash scripts/setup_env.sh`, as in step 1 for WSL2.
2. Run `.work/mamba/envs/pcbroute/bin/copperway ui --make-shortcut`. It adds an entry to your application menu.

There's more in [Native Linux](platforms/NATIVE_LINUX.md).

## GPU support

You don't need a graphics card. On Windows the usual choice is the CPU with numba, a package that compiles the search code. On one Windows
laptop that routed the small board `si` in 3.1 s, while the same laptop's Intel graphics took 99 s
([CPU scans](platforms/CPU_SCAN.md), section 4c). The first run is slower because it has to compile: 21.7 s in that test.

Copperway picks a device in this order:

1. `cuda` (Nvidia), if PyTorch can use it. On Windows without WSL, only if the compiled search core starts.
2. `xpu` (Intel), but only if its fast Triton scans work or the CPU has no numba scans.
3. `cpu`.

To choose yourself, use `--device cuda|xpu|cpu` or set `COPPERWAY_DEVICE`.

| Hardware | Where it stands |
|---|---|
| CPU with numba | Works everywhere. The setup installs numba |
| Nvidia, in WSL2 with the Windows Nvidia driver | The fastest option we've tested, with the search core, which comes with the release. The setup installs PyTorch for CUDA and CuPy when `nvidia-smi` works. Without the core you get the slower Triton scans, or the CPU if there's no C compiler. Copperway tells you which one it's using |
| Nvidia, on Windows without WSL | New, and needs the search core too. It ran clean on one card (RTX 3070 Ti, 2026-12-23): the search was 1.1 to 4.3 times faster than on the CPU, and whole runs 0.98 to 2.3 times. The setup offers it when it sees a card, or run `.\Start-copperway.cmd -Gpu`. You need driver 595 or newer, 2.4 GB of download, and 5.4 GB of disk (10 GB free during the setup). On 2026-12-31 it also ran on an RTX 3070 Laptop, about as fast as in WSL2 on the one mid-size board we tried. If the core won't start, Copperway uses the CPU. See [Native Windows](platforms/NATIVE_WINDOWS.md#gpu-facts) |
| Intel graphics (PyTorch XPU), in WSL2 or Linux | Works. Tested on one Lunar Lake chip (Arc 140V). The Triton scans need `sudo apt install libze-dev` (Ubuntu). Use Intel compute runtime 26.40 or newer: older versions get four basic operations wrong. Copperway works around that, but runs about 20% slower. See [Intel XPU](platforms/INTEL_XPU.md) |
| Intel graphics, on Windows without WSL | Not worth it unless you set up a compiler by hand. See [Native Windows](platforms/NATIVE_WINDOWS.md) |
| Apple graphics (`--device mps`) | Only if you ask for it. It was no faster than the CPU in one test. See [Apple GPU](platforms/APPLE_MPS.md) |
| AMD (ROCm) | Works on Linux on the one card we've tried, a Radeon RX 6700 XT, with small boards. `scripts/setup_env.sh` installs the ROCm build for cards on AMD's list. For an RX 6600 to 6750, set `COPPERWAY_AMD_TRY=1` first. On Windows, Copperway uses the CPU. If you'd like to try your own card, there's an [AMD test](platforms/AMD_TEST.md), and the details are in the [AMD ROCm plan](platforms/AMD_ROCM_PLAN.md) |

On WSL2 and Linux, the setup installs the Intel build of PyTorch when it doesn't find an Nvidia card. That build runs on the CPU as well.

### Build the search core for an Nvidia card

The fast search is a small compiled package called `pcbroute_core`. The ZIP file of a release has it ready-made for Windows and Linux, so **you only
need this section if you cloned the repository** or downloaded the source code. Building it took about ten seconds on our laptop once Rust was
installed.

In WSL2 or Linux, in the Copperway folder, after the normal setup:

```bash
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh     # Rust, if you don't have it
. ~/.cargo/env
PY="$PWD/.work/mamba/envs/pcbroute/bin/python"
"$PY" -m pip install maturin
(cd rust/pcbroute-core && "$PY" -m maturin build --release --out ../../wheels)
bash scripts/setup_env.sh                                          # finds the file in wheels/ and installs it
```

Do this again whenever you update your clone. The setup only installs a core that was built from the same source code. If you skip the
rebuild, your old core keeps running but without the newer, faster steps.

On Windows without WSL you also need the Visual Studio C++ build tools. The steps are in
[Native Windows](platforms/NATIVE_WINDOWS.md#build-the-windows-wheel).

## The old routing engine

If you've read about a "legacy router" or a `--with-engine` option in older notes: both are gone. Copperway has one router, and the default
install contains everything `copperway auto` needs. Commit `938b28b` is the last version with the old one.

To see what the setup would do without doing it:

```bash
bash scripts/setup_env.sh --dry-run
```
