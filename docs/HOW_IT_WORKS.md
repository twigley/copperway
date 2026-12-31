# How Copperway works

Status: current, 2026-12-31.

This is a tour of the whole system: what happens to your board from start to finish, which techniques we use at each step, and
why we picked them. You don't need it to use the tool (that's what the [user guide](USER_GUIDE.md) is for), but it helps if you
want to know what's going on, or if you plan to change something.

## The short version

You give Copperway a KiCad schematic and a board with your outline and the parts you care about. It places the rest, routes the
nets with its own router, then asks KiCad to check the result.

The routing works like a negotiation. Every net starts by taking the path it likes best, even if that means running straight
through another one. Then, round after round, crossing another net gets more expensive, and nets that have somewhere else to go
move out of the way. With luck, nobody is left overlapping. If somebody is, a stricter clean-up step sorts out the rest.

```mermaid
flowchart LR
  S[Schematic] --> P[Place the parts]
  F[Your outline and parts] --> P
  P --> R[Read the board and its rules]
  B[Board you placed yourself] --> R
  R --> G[Turn it into a grid]
  G --> N[Negotiate]
  N --> L[Legalise]
  L --> T[Tidy up, retry]
  T --> W[Write the board]
  W --> K[KiCad checks it]
  K --> O[Board and report]
```

Four choices shape everything else.

**KiCad has the final say.** A router that marks its own homework won't notice its own mistakes. So we run KiCad's design rule
check (DRC) on the finished board, using the same KiCad you'll open it in.

**You place the parts that matter.** Placement from a bare schematic is our weaker half
([why we settled on this](design/V5_DECISION.md)). You know where the USB socket has to go. We don't.

**Nets negotiate instead of queueing.** Many routers finish one net, then treat it as a wall for the next. That makes the result
depend heavily on who went first.

**The search runs on a graphics card.** Negotiating takes hundreds of rounds, so speed turns into finished boards. When we gave
six dense boards six times as long, they ended up with 58% fewer unrouted connections
([measurement](design/trials/more_time/README.md)).

## Some words we'll need

| Word | Meaning |
|---|---|
| Net | All the pads the schematic says are joined |
| Connection | One path between two pads of a net. A net with 5 pads needs 4 of them |
| Clearance | The smallest gap allowed between copper of two nets |
| Conflict | A spot two nets are both using during the negotiation |
| Open | A connection that still has no path when the run ends |

## 1. Placing the parts

KiCad exports the netlist, and the footprints come from your own libraries. From the netlist alone we work out what most parts
are for: this capacitor belongs beside that supply pin, the crystal goes next to the oscillator pins, connectors belong on the
edge.

Then comes the interesting bit. Wire length, overlapping parts and distance from the outline are rolled into one number, and an
optimiser nudges every part at once to bring it down. Chip designers place millions of cells this way (DREAMPlace and Cypress are
the best-known examples). We borrowed the idea for boards with a few dozen or a few hundred parts. Because everything moves
together, there's no "first part" that spoils it for the rest.

The result is a good arrangement that isn't quite legal, with parts still touching. So we spread out the areas where tracks will be
crowded, settle the big parts, fit the small ones around them, and finish with small moves and swaps. One run can differ from the next
by about 20%, so several compete and the shortest wiring wins.

Parts you've placed stay exactly where you put them unless you pass `--hint`. If routing then fails, `copperway auto` tries again with
more room and keeps the best attempt.

## 2. Reading the board and its rules

The router collects the pads, zones, keep-outs and any tracks you asked it to keep. It takes the rules from your project, your
custom rules file and, if you have one, a Copperway rules file. Anything below what your fab can make is raised to the fab's
minimum. If a board has no rules at all, we work them out from the copper that's already on it.

Some KiCad rules are beyond us. The report lists every one we couldn't follow, so you can check those yourself.

## 3. Turning the board into a grid

Each copper layer becomes a fine grid. Every cell answers one question: whose track may run through here? Anyone's, one particular
net's, or nobody's. The clearances are already baked in, so the search never has to measure a distance.

How fine is the grid? A cell is about a sixth of a track plus its clearance, so two parallel tracks fit in just under six cells
and waste almost nothing. Our earlier grid used eighths, which sounds finer but fitted tracks together badly. Changing it
cut unrouted connections by 36% over 26 boards ([trial](design/trials/grid_cells/README.md)).

A grid does have a blind spot. We keep about 0.01 mm in hand to cover the gap between a cell and the true position, and some pads
have less than that to spare. On one board, the gap between two solder balls is 0.350 mm and a track with its clearances needs
0.347 mm. It fits, but only dead centre, and no grid cell lands dead centre. For pads like that we work out a short track exactly,
off the grid, and let the normal search carry on from its far end. We do this for fine-pitch pins and for the balls under big
chips. For the balls it cut unrouted connections by 26% on the four boards that needed it
([trial](design/trials/ball_ways/README.md)).

## 4. Negotiating

This is an old and very good idea called PathFinder, from the people who route programmable chips.

In the first round every connection takes its cheapest path and ignores everyone else. After that, only the ones in conflict, and any
with no path at all, get another go. What each cell costs is the heart of it:

```text
price = (1 + history) x (1 + pressure x other nets here) x narrow or wide x layer
```

**Pressure** is the same everywhere and climbs by 1.6 times each round, up to 1000. Early on, crossing another net is a small
nuisance. Later it costs more than any detour.

**History** belongs to one cell and goes up by 0.4 every time that cell is fought over. It never fades, so a spot that's always
crowded slowly becomes a place to avoid, and the nets with an alternative take it.

A via costs about as much as eight via-widths of track, which stops the router hopping between layers for no reason. Tracks on a plane
layer cost double.

It ends when nobody overlaps, when it has clearly stopped getting anywhere, or when 60% of the time is gone. We used to allow 80%.
On `cm4-baseboard`, moving to 60% took the average from 8.4 unrouted connections to 1.6, because the later steps finally had time to
do their job. Two other dense boards got nothing from it ([trial](design/trials/time_share/README.md)).

## 5. Searching on a graphics card

Finding the cheapest path is a solved problem on a normal processor: work outwards from the start, always taking the
cheapest cell next. That's one cell at a time, though, and a graphics card is only fast when thousands of things happen at once.

So we turn it round. Every cell looks at its neighbours and takes the best price on offer, all of them together, over and over
until nothing changes. It does far more work, but in parallel, and you end up with the same cheapest path. We checked that on 1,896
connections from real boards, and the fast search gave exactly the path of a full search every time.

Most of the speed comes from keeping the card busy:

- Prices sweep along whole rows, columns and diagonals instead of creeping one cell at a time.
- The grid is cut into tiles of 32 x 32 cells, small enough for the card's fastest memory. Quiet tiles cost nothing. This about
  doubled the speed ([trial](design/trials/tiles/README.md)).
- Once we know a path to the target, cells that couldn't possibly beat it are skipped.
- Connections in different parts of the board are searched together.
- While the card works on one group, the processor gets the next one ready. Together with a better way of sweeping the tiles, that gave
  1.7 to 1.9 times as many rounds in the same time ([trial](design/trials/batch_calls/README.md)).

That inner loop runs many thousands of times per board, so it's written in Rust and CUDA. Everything around it (KiCad files, checks,
reports, the command line) is Python, because it runs rarely and changes often.

You can run Copperway without an Nvidia card too. The same search works on an ordinary processor, and on Intel and AMD cards, only
slower. See [GPU support](INSTALL.md#gpu-support).

## 6. Legalising

Negotiation often ends with a handful of nets still arguing. Now the rules change: every finished track is a solid wall, and the ones in
conflict are pulled up and routed again one at a time.

When one can't get through, it takes the path that disturbs the least and throws out whatever was there. The evicted connection
then gets its own turn. To stop this going round in circles, nobody can be evicted more than three times. If there's still no way,
the router looks at a wider area and allows vias closer to pads, and in the end inside them.

## 7. Tidying up and trying again

By this point the board is legal but ugly. A series of clean-up passes straightens tracks, removes bends and needless vias, brings
differential pairs together and matches their length, widens the supply tracks where there's room, and reconnects any ground plane that
got cut up. If a pass goes wrong, it's undone.

If some connections are still open and there's time left, the router goes back to the legal board and tries them in different orders,
letting them push others aside. It only swaps in the new version if it's better. As a last resort an open connection can use a smaller
via, provided your project and your fab both allow it.

## 8. Checking the result

We write a new board and leave yours alone. KiCad then fills the pours and runs its DRC on both of them. Comparing the two tells us which
errors are ours and which were there already.

Some problems can be fixed on the spot, such as a pad with too few links to its ground pour, or a pour that ended up in pieces. KiCad
checks every repair. After that come our own checks: what your fab can make, pair lengths, how full the planes are, and anything in your
rules file.

For each connection that's still open, the report tells you why: nothing fixed leaves room for it, other nets are in the way, or it
gave up its place to another net. The [README](../README.md#what-works-and-what-doesnt-yet) explains the result words, such as
`BOARD CLEAN` and `INCOMPLETE`.

## How we decide what goes in

Dense boards are fickle. Route the same one twice with its nets in a different order and you can easily get several more or fewer
unrouted connections ([how much it varies](design/ROUTER_VARIATION.md)). It's very easy to fool yourself with one lucky run.

So we write down what would count as a success before looking at the result, and test anything that changes the router's decisions
with five different orders. If a change is only meant to make something faster, it has to give identical answers. Ideas that fail get
written up as well, so that nobody spends a week on them twice. The [benchmark protocol](design/BENCHMARK_PROTOCOL.md) has the details.

Most of our testing has been on a small group of hard boards. Bear that in mind when you read the percentages on this page: they
describe those boards, and yours may gain more or less.

## Ideas that didn't make it

| Idea | What happened |
|---|---|
| [Lead tracks out of dense chips as a separate step](design/trials/escape/README.md) | No help in 32 runs |
| [Allow less margin at every pad](design/trials/pad_margin/README.md) | The pads opened up, but the boards got worse |
| [Legalise from the round with the fewest conflicts](design/trials/best_round/README.md) | No better a starting point than the last round |
| [Search only near the previous path](design/trials/near_paths/README.md) | 22 to 38% more rounds, no fewer unrouted connections |
| [Legalise from several rounds and keep the best](design/trials/other_starts/README.md) | 3.6% fewer unrouted, short of the 5% we'd asked for |
| [Search eight overlapping connections together](design/trials/groups_of_eight/README.md) | 1.3 times faster in a test, and we wanted 1.5 |
| [Search from both ends at once](design/trials/two_ends/README.md) | Slower |

The [documentation index](README.md) lists every trial.

## What it's bad at

Very dense boards are the main one. Around a big chip with hundreds of balls, dozens of tracks want the same few gaps, and extra time
doesn't create more gaps.

Placing a board from the schematic alone is another. We understand wire length and what parts are for, but not that you wanted the
buttons on the left.

Leave RF, fast memory and high-current boards to a person. The router knows widths, lengths and clearances. It doesn't model
fields, crosstalk or heat. It also only makes through vias, never blind or buried ones. The full list is in
[Limitations](LIMITATIONS.md).

## Finding your way around the code

| Part | Files |
|---|---|
| Command line and web page | `copperway/cli.py`, `copperway/ui/` |
| Placement | `copperway/place/run.py`, `placer.py`, `function.py` |
| Board and rules | `copperway/router/board.py`, `copperway/constraints/` |
| Grid and exact tracks at pads | `copperway/router/grid.py`, `escape.py` |
| Negotiating, legalising, tidying | `copperway/router/route.py` |
| Whole rounds in Rust | `copperway/router/rounds.py`, `rust/pcbroute-core/src/rounds.rs` |
| Code that runs on the card | `rust/pcbroute-core/src/kernels.cu` |
| Reasons for open connections | `copperway/router/why.py` |
| Checks | `copperway/verify/` |
| Trials and their results | `docs/design/trials/` |
