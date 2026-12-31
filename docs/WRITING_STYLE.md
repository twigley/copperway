# Writing style

Write the way you'd explain it to someone sitting next to you: plain British English, no jargon you haven't explained,
nothing dressed up. This applies to the README, the guides, command help, error messages, comments and commit messages.

Until 2026-12-31 this project used Simplified Technical English (ASD-STE100). It kept the text clear, but it also made it
stiff. Older design notes still read that way, and there's no need to rewrite them. Don't rewrite `docs/history/` either:
those are records, so fix only links and obvious mistakes.

## How it should read

- Say the useful thing first. Skip the run-up.
- Mix short and long sentences. A row of eight-word sentences is as tiring as one endless one.
- Use "you" for the reader, and contractions where you'd say them out loud.
- Give the reason along with the rule. People follow a step more reliably when they know what it's for.
- Prefer a real number or example to an adjective.
- Leave out marketing, padding, and closing lines that repeat the paragraph.
- Use a list when the items really are a list. Otherwise write a paragraph.

## What has to stay exact

- Commands, options, file names, numbers, dates and quoted messages.
- How sure we are. "We tested this on two boards" must not turn into "this works".
- Warnings. Put them before the step they're about, and make them easy to spot.
- The words in the table below. A guide that says "trace" in one place and "track" in another leaves a beginner wondering
  if they're different things.

## Who you're writing for

The user guide is for someone designing their first few boards, so explain each PCB term the first time it comes up. Spell out
an acronym on first use unless everybody knows it (USB and GPU are fine). The reference is for looking things up, so tables
and terse entries are right there. Try not to mix the two in one section.

Number the steps when order matters, and give a command the reader can paste. Link text should say where it goes ("the
[install guide](INSTALL.md)", never "click here"), and every image needs alt text. When you change the code, change the docs
in the same commit.

## Project terms

Use one word for each thing.

| Term | Meaning | Do not use |
|---|---|---|
| board | the PCB (printed circuit board) design or file | PCB, card, layout (for the file) |
| part | one component placed on the board | component, device, chip (unless it is an IC) |
| pad | the copper area of a part where a lead is soldered | land, terminal |
| net | the set of pads that must connect | signal, wire |
| track | a copper line on one layer | trace, wire, segment |
| via | a plated hole that joins a track on one layer to a track on another | plated through hole, PTH |
| pour | a filled copper area, normally ground | zone, plane, fill (use "zone" only for a KiCad menu name) |
| clearance | the minimum gap between copper of different nets | spacing, isolation |
| fab | the company that builds the board, and its minimum sizes | manufacturer, fab house |
| route | to draw the tracks and vias (verb) | wire up, autoroute |
| place | to put the parts on the board (verb) | arrange, lay out |
| frame | the board file with the outline and the parts you placed | template, skeleton |

## Before and after

Before: "Your input files are not changed. Open `best/board.kicad_pcb` in KiCad. If the pour looks empty, press **B** to refill
it."

After: "Open `best/board.kicad_pcb` in KiCad. If the pour looks empty, press **B** to refill it. Your original files haven't been
touched."

Before: "The router stops in one of three cases: all nets are routed, the result stops improving, or the time limit is reached. Easy
boards finish much sooner."

After: "The router stops when everything is routed, when it has stopped making progress, or when time runs out. On an easy board that
can be long before the limit."
