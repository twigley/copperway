# Count: how full can a batch of searches be?

Status: **stopped** (2026-12-27). The other grouping gives at most 1.9 times as many connections in a batch, and the rule asks for 2 ([result](#result)). For developers.

**The question.** After the first round, one batch holds only connections with separate search windows. On dense boards that is one to three connections. Could connections share a batch if only their last
paths do not touch? ([Issue 56](https://github.com/twigley/copperway/issues/56))

## Method

The [script](count.py) routes a board for 300 s and does not change the routes. After every third round it groups the connections of the next round with the loop of `Router.route_batch`, in three ways:

- `window`: the windows are apart, as now.
- `flat`: the last paths are apart, seen from above.
- `layer`: the last paths are apart on each layer.

Two connections of one net never share a batch in `flat` and `layer`.

## The rule, written before the first run

Three boards. Stop if the new grouping does not at least double the connections in a batch.

## Result

Mean number of connections in a batch, without the first round:

| Board | `window` | `flat` | `layer` | `layer` against `window` | Used part of a `layer` batch |
|---|---|---|---|---|---|
| `machdyne-sechzig-mx2` | 1.74 | 2.88 | 3.34 | 1.92 | 48 % |
| `ottercast-audio-v2` | 1.69 | 2.01 | 2.01 | 1.19 | 64 % |
| `zynq-som-pinguz` | 2.47 | 4.46 | 4.58 | 1.85 | 46 % |

No board reaches 2, so the idea stops. The last column is one more reason: a fuller batch mixes small and large windows, and about half of it is empty cells that the card also has to search.

**The table shows the second count.** The first count was too strict: it kept paths up to twice as far apart as needed, and it gave connections without a path their whole window. It gave 1.81, 1.12 and 1.71.
Both counts are in [rows.jsonl](rows.jsonl).

**Also:** a batch gained most from the card's free time. The [change of the search threads](https://github.com/twigley/copperway/issues/76) uses that time inside one search.
