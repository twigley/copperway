# Limitations

Status: current, 2026-12-31.

These come from routing a lot of open-source KiCad boards, checking each one with KiCad's own design rule check (DRC), and comparing it with what
the original designer did on the same placement.

**Whatever Copperway tells you, run KiCad's DRC and look at the board before you order it.**

## What it's for

Small and mid-size boards with slow digital logic and microcontrollers. Leave RF, fast memory, high-speed serial buses and high-current
switching to a person. If your board has USB on it, check that part of the layout against your interface and device requirements separately.

**Placement from a bare schematic is the weaker half.** On our 14-board baseline of 2026-12-05, 11 of 56 runs placed from a schematic came out
fully connected. One board did better than the designer's own placement ([V5 decision](design/V5_DECISION.md)). The more parts you place
yourself, the better it goes, and you should still expect to
[finish a few connections by hand](USER_GUIDE.md#5-finish-a-missing-connection-by-hand).

**Dense boards take longer** (`--budget` sets the limit) and may not finish. We haven't qualified it for large FPGA, SoC and BGA boards.

## Electrical things it doesn't understand

**Currents.** The router doesn't know them. It spots supply nets by name (`3V3`, `+5V`, `VBUS`, `PWR3V3` and similar) and gives them twice the
track width (0.5 to 1 mm), or whatever their net class says. A net class width may narrow only within 1 mm of one of the net's pads (or one track
width, if that's more), where the track enters the pad. There it takes the widest track that fits between the neighbours. You get a warning for
each net where that happens, with the length and the narrowest width. It can't tell how much current each branch carries, so give high-current
nets a wide net class.

**Signal integrity.** It finds differential pairs by name (`_P`/`_N` and similar), runs them side by side and matches their length. It checks
impedance on outer layers only, and doesn't control crosstalk. Return paths get rough treatment: tracks cost more on an outer layer that has a
ground pour, and plane islands are reconnected after routing.

**Differential pair gaps.** A pair gets the width and gap of a net class you define, when those differ from the `Default` values. It won't hold a
gap smaller than the clearance, and beside pads the two nets can be closer or farther apart. `report.json` says how much of each pair is at its
gap (`quality.pair_gap`) and warns you when it isn't holding. KiCad's DRC doesn't check a class gap at all.

## Design rules

The router reads clearance, hole and edge rules from `.kicad_dru`, and prints every rule it skips at the start of a run. They're also listed
in `report.json` (`skipped_rules`), and the [DRU audit](design/DRU_AUDIT.md) has the details. Here's where it can differ from KiCad:

- Later global rules override earlier ones of the same type. It handles identical scopes and ignored rules, but it only scans conditions for names
  and item types. Rules whose scopes partly overlap can come out differently in KiCad.
- A clearance between two groups of nets (`A.NetClass == 'Bus' && B.NetClass == 'Logic'`, an isolation gap) applies between those groups only.
  It understands names combined with `&&`, `||`, `!`, `!=` and brackets. Any other test, such as a courtyard or an area, counts as true, so the
  router may keep that clearance in more places than KiCad would. That can close off the pads of an isolation part. If the condition names nets on
  one side only, the clearance holds against all nets.
- KiCad 10 never finds `A.Net == 'name'` true, so use `A.NetName`. The router follows such a rule anyway and warns you.
- It ignores creepage rules, which KiCad's DRC does check. Of the `physical_hole_clearance` rules it reads one form: the hole of a via against an
  SMD pad.
- A pad or footprint with its own clearance keeps it, as in KiCad. It replaces the net classes and custom rules, even when it's smaller. Only the
  board minimum, the hole clearances and a rules file (`-c`) still apply there.
- A net class can ask for less clearance than `Default`. A net in several classes takes each value from the class with priority. Check
  `rule_audit.custom_rules` for severity, order and approximation.
- If a net class sets a track width or via size that differs from `Default`, the router uses it. Only a connection that's still open after the
  search can get a [smaller via](REFERENCE.md#smaller-vias).
- `Default` is looser. The router can shrink a large `Default` via on tight boards. It treats a class value equal to `Default`'s the same way,
  because KiCad copies that value into every new class.

## Tracks and vias

**Through vias only.** An existing blind or buried via is treated as an obstacle on its own layers, and no new via goes near its hole. The router
also uses more vias than a designer would: 63 against 41 on machdyne-werkzeug, even after its via clean-up pass.

**Kept copper stays exactly where it is** (`--keep-tracks`), so a kept track that blocks a connection leaves it open. New tracks join kept copper
at a pad or at the free end of a track, never halfway along one. Pours don't count as connections, so two pads joined only by a pour still get a
track. The free half of a pair follows the kept half at the pair gap for as long as the kept tracks last. We've only tested this on two
small boards (ecc83 and pic_programmer), not on the benchmark set.

**Choosing nets.** `--only-nets` and `--skip-nets` pick nets, not an area of the board. A new track can cut the pour of a net you left out. The
router doesn't repair that, but it does report the connections it opened. It doesn't leave room for nets you'll route later either, so route
the difficult ones first. We've only tested these options on small boards.

**Copper drawn as shapes.** A track may cross or run beside a drawn copper shape only if both belong to the same net. All tracks keep away from
copper drawn inside a footprint, because KiCad gives it no net and reports a clearance error. A pad covered by such copper can stay open. Vias
keep clear of all drawn copper. The details are in
[reasons for open connections](design/OPEN_REASONS.md#which-drawn-copper-a-track-may-touch).

**Teardrops** come from KiCad, not from the router. KiCad makes the ones your board settings ask for when it checks the output. Without that
check, add them with **Edit** > **Edit Teardrops...**. We haven't tested boards written by KiCad 7.

## Rules files and guides

The router reads a rules file (`-c`) and guides (`--guides`), with some limits:

- A keep-away covers tracks, vias and pads on both sides. If two pads are already closer than the distance, KiCad reports them, because the router
  can't move pads.
- Length groups get bumps after routing: at most 32 per net, each sticking out at most 1 mm. A group that needs more than that, or has no straight
  stretch with room, stays outside its skew, and KiCad's DRC reports it. This happens after the search, even if the search used all the time (at
  most 30 seconds more). A group with an open connection gets no bumps.
- One width is used on all layers. On a board with inner layers, a current is sized for an inner layer, so outer tracks end up wider than they need
  to be.
- `lock_on_success` holds a net the way a differential pair is held: it's let go if another connection has no legal way through. Guides make places
  cheaper or dearer, and never forbid them outright.
- `mode_pref`, `anchors` and `weights` (guides) are refused.
- `via_necks` treats every via as a through via and measures the pour fills of the input board. If two vias only break the rule together, that's
  found after routing. One connection is then routed again, and stays open if it still breaks the rule.
- We've tested the rules file on the SI test board and the guides on one of its nets, both on the CPU only.

## Platforms

Linux and WSL2 are tested, although nobody has done the full setup on a native Linux PC. Native Windows has done full runs on one Windows 11
laptop. macOS hasn't had a full run yet. The schematic and the board have to be KiCad 10. Copperway upgrades an older board on a copy.

Known gaps and open work are in [GAPS](design/GAPS.md).
