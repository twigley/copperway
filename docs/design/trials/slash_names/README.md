# Trial: nets with a slash in their name

Status: passed, and in the router (2026-12-26). For developers.

**The fault.** KiCad writes a `/` inside a net name as `{slash}` in the board file, but as `/` in its reports. Two steps compared the names as they are:

- The report on open connections gave such a connection the label "settled", although the router had it open.
- The step that joins a cut pour again skipped such a net.

**The correction.** `chosen.by_plain` finds the board's net for a name in KiCad's report. Both steps use it. Two tests failed before and pass now.

**The arms.** "Old" is commit `5ffa110`. "New" is the same commit with the correction. 300 s, three orders, both arms on a laptop with a card of 8 GB.

**The rule, written before the first run:**

1. No board gets worse by more than the larger of 0.5 and the spread of the old version, in open connections or in routing errors.
2. No open connection of a net with a slash has the label "settled", if the router lists that net as open.

## Result: passed

| Board | Open, old | Open, new | Routing errors, old | Routing errors, new | Wrong labels, old | Wrong labels, new |
|---|---|---|---|---|---|---|
| `cm4-baseboard` | 49, 43, 51 | 47, 44, 42 | 0, 0, 0 | 0, 0, 0 | 5, 2, 4 | 0, 0, 0 |
| `librevna` | 0, 0, 0 | 0, 0, 0 | 0, 0, 0 | 0, 0, 0 | 0, 0, 0 | 0, 0, 0 |
| `ottercast-audio-v2` | 27, 30, 29 | 26, 30, 28 | 0, 0, 0 | 0, 0, 0 | 0, 0, 0 | 0, 0, 0 |
| `pocketmage-v36-keyboard` | 8, 8, 9 | 9, 9, 8 | 18, 18, 19 | 18, 18, 19 | 0, 0, 0 | 0, 0, 0 |
| `zynq-som-pinguz` | 45, 63, 66 | 45, 67, 66 | 0, 0, 0 | 0, 0, 0 | 0, 1, 1 | 0, 0, 0 |
| Together (mean) | 142.7 | 140.3 | 18.3 | 18.3 | | |

- The total of the open connections does not prove a gain: the difference is smaller than the normal spread.
- **What the trial does not show:** a cut pour of such a net that is joined again on a real board. Only the test shows that.

[`rows.jsonl`](rows.jsonl) has all 30 runs. It does not have the labels: they come from the `report.json` files.
