# Trial: no limit of 2000 rounds

Status: **not added** (2026-12-28). Without the limit the router leaves more connections open on the one board we tested. For developers.

**The question.** A negotiation stops after 2000 rounds (`--iters`). The router is now faster, so a run can reach that limit before its time ends. Does the limit waste time?
([Issue 79](https://github.com/twigley/copperway/issues/79))

**The arms.** The same code, with `--iters` 2000 and 1 000 000. One board, `twistedfields-rp2040-base`, 1800 s, three orders, one laptop card (8 GB).

## The rule, written before the first run

1. At least two of the three runs without the limit go past 2000 rounds.
2. The mean of the open connections does not rise by more than the larger of 0.5 and the spread of the old arm.
3. The routing errors do not rise.

## Result

Point 1 passes. Point 2 is exactly on the line: the mean rises by 3.0, and the range of the old arm is 3. We did not count the routing errors, so point 3 has no answer.
We keep the limit, because each order has more open connections without it. This is a decision, not a clear result of the rule.

| Order | Open, limit 2000 | Open, no limit | Longest negotiation, no limit |
|---|---|---|---|
| 1 | 3 | 10 | 5351 rounds |
| 2 | 6 | 7 | 5259 rounds |
| 3 | 5 | 6 | 2696 rounds |
| Mean | 4.7 | 7.7 | |

- The rule did not say what "spread" means. The [trial tool](../grid_cells/trial.py) uses the range. With the standard deviation (1.5) point 2 fails.
- Three orders are few. Chance alone gives such a difference in 20 % of cases. The trial does not prove that the limit helps. It shows no reason to remove it.

## Why the limit seems to help

The first negotiation comes to a standstill, and the limit ends it. The router then makes the state legal and negotiates again from there. The second negotiation starts with fewer conflicts and goes lower.

| Order | Fewest conflicts in the first 2000 rounds | Round of that count | Fewest conflicts in the later negotiations |
|---|---|---|---|
| 1 | 15 | 1202 | 10 |
| 2 | 15 | 1313 | 6 |
| 3 | 20 | 898 | 4 |

Without the limit, orders 1 and 2 used all their time in the first negotiation. They got to 13 and 14 conflicts.

The router has a rule for a standstill: no new best for 100 rounds, or for twice the rounds that the best took, whichever is more. One small gain at round 1300 thus permits 2600 more rounds.
A shorter wait is the next idea ([the issue has the rule](https://github.com/twigley/copperway/issues/84)).
