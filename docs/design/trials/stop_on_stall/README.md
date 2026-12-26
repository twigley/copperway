# Trial: stop the negotiation when it stalls

Status: **failed, and not in the router** (2026-12-26). At most 5 of the 9 pairs could have fewer open connections, and the rule asks for 7
([result](#result-step-1-failed)). The code is in [a patch](stop_on_stall.patch). For developers.

**The question.** The negotiation moves tracks until no two connections are in conflict. It ends at 80 % of the time, or after 100 rounds
without a new best. A large board never makes 100 rounds. Is it better to stop early, and to give the time to the steps after it?

**The change.** The negotiation stops when the best count of conflicts did not fall by 5 % in 10 rounds. With 8 conflicts or fewer, the
old rule stays, because small counts are known to fall late.

**The arms.** "Old" is commit `5ffa110`. "New" is the same commit with the change. 300 s, three orders, both arms on one graphics card.

**A difference from the plan.** The plan was to save the state at the stall and to continue it in two ways. The arms here are two complete
runs with the same order. The change does nothing before the stall, so the runs differ there only by chance.

## What saved runs show

We applied the rule to the saved round counts of earlier runs, before the trial. This shows when it stops, not what the later steps then do.

| Board | Stops at | Conflicts then | Conflicts at the end today |
|---|---|---|---|
| `zynq-som-pinguz`, three runs | 202 to 234 s | 202 to 231 | 188 to 220, at 240 s |
| `ottercast-audio-v2` | 119 s | 147 | 140, at 240 s |
| `controlpanelv3s` | 89 s | 123 | 100, at 240 s |
| `moteus-r5`, two runs | 38 and 45 s | 63 and 50 | 35 and 24, at 240 s |
| `twistedfields-rp2040-debugger`, new arm | 63 to 75 s | 14 | 1, at 146 to 166 s |

So the rule frees little time on `zynq-som-pinguz`. On smaller boards the conflicts can still fall by half after the stop. Step 2 must
therefore include such boards.

## The rule, written before the first run

1. **Step 1:** `zynq-som-pinguz`, `ottercast-audio-v2` and `cynthion`. Go on only if the new arm has fewer open connections (KiCad's count)
   in 7 or more of the 9 pairs. A tie is not a gain.
2. **Step 2:** eight other large boards, and `moteus-r5`, `controlpanelv3s` and `twistedfields-rp2040-debugger`. Keep the change only if all of these hold:
   - The open connections in total fall by 15 % or by two standard errors, whichever is more.
   - They still fall by 10 % without the board that gains most.
   - No board gets worse by more than the larger of 0.5 and the spread of the old arm, in open connections and in routing errors.

## Result: step 1 failed

We stopped the trial after 12 of the 18 runs. Four of the first 6 pairs had no gain, so 7 of 9 was no longer possible. The third order has no
results. The rows are in [rows.jsonl](rows.jsonl).

| Board | Order | Open connections, old | Open connections, new | Gain |
|---|---|---|---|---|
| `zynq-som-pinguz` | 1 | 45 | 77 | no |
| `zynq-som-pinguz` | 2 | 63 | 107 | no |
| `ottercast-audio-v2` | 1 | 26 | 30 | no |
| `ottercast-audio-v2` | 2 | 35 | 29 | yes |
| `cynthion` | 1 | 14 | 14 | no (a tie) |
| `cynthion` | 2 | 15 | 14 | yes |

- The routing errors are the same in both arms.
- `zynq-som-pinguz` got much worse in both orders. The time after the stop did not make up for it.
- `cynthion` had almost the same result, and its search ended 47 to 134 s earlier. That is a gain in time only. The rule did not ask for it,
  and one board does not show that it is safe.

**What this means.** The later steps do not use the time better than the negotiation does. Do not try another value of the two limits
without new evidence.
