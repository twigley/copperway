# Trial: fewer runs of each tile

Status: **not added** (2026-12-29). Two ideas make the search slower. For developers.

**The question.** In the [search in tiles](../tiles/README.md), each tile that the search reaches runs 5 to 9 times (250 batches of a real negotiation for each of four boards). Can it run less often?
([Issue 89](https://github.com/twigley/copperway/issues/89))

- **Wake only what can improve:** a tile runs again only if the change at its side makes one of its cells cheaper. Now each change at a side wakes the tile there.
- **Cheap tiles first:** a tile waits while its lowest new distance is more than a step above the lowest one of the whole search. The step is 0.5 to 4 times the least cost to cross a tile.

**The test.** A [patch](tile_order.patch) puts both behind a switch, and a [script](tile_order.py) timed the passes of 150 real batches of each board on a laptop card (8 GB). The rows with "cheap tiles first" also have the first idea. The lowest cost was the same in each search.

| Version | `ottercast-audio-v2` | `zynq-som-pinguz` |
|---|---|---|
| Now | 4.50 ms, 21.9 passes | 4.70 ms, 19.5 passes |
| Wake only what can improve | 5.32 ms, 21.9 passes | 5.59 ms, 19.5 passes |
| Cheap tiles first, step 0.5 | 20.20 ms, 131.1 passes | 16.60 ms, 79.3 passes |
| Step 1 | 15.84 ms, 99.6 passes | 11.95 ms, 53.7 passes |
| Step 2 | 13.00 ms, 78.5 passes | 9.02 ms, 38.0 passes |
| Step 4 | 11.18 ms, 64.7 passes | 7.28 ms, 29.1 passes |

**Both fail.** The first check takes more time than the runs that it saves. Tiles that wait make many more passes, and the card runs many tiles at the same time anyway. The result is so clear that we did not run the other two boards.
