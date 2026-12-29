# Trial: search from both ends

Status: **not added** (2026-12-29). A test on real searches is slower on all four boards. For developers.

**The question.** One search goes from the start and one from the target, and they meet. Each side needs to go only to half of the cost of the path. Does the [search in tiles](../tiles/README.md) then need fewer passes and less time?

**The test.** We did not build the whole idea. A [script](two_ends.py) took 250 batches from a real negotiation of each board, and timed only the passes of the search, on a laptop card (8 GB). It used a test version of the core, in which a search can stop at a given cost.

- **Limit of now:** each side stops at half of the cost of the path that the connection has now. The router knows this cost.
- **Best case:** each side stops at half of the cost of the best path. The router cannot know this before the search.

We asked for at least 1.3 times faster.

| Board | One end | Both ends, limit of now | Both ends, best case | Faster, limit of now | Faster, best case |
|---|---|---|---|---|---|
| `ottercast-audio-v2` | 4.75 ms, 22.1 passes | 5.13 ms, 22.9 passes | 4.77 ms, 22.2 passes | 0.93 | 1.00 |
| `pocketmage-v36-keyboard` | 3.40 ms, 15.2 passes | 4.18 ms, 18.2 passes | 4.08 ms, 18.1 passes | 0.81 | 0.83 |
| `zynq-som-pinguz` | 5.45 ms, 20.3 passes | 6.16 ms, 20.9 passes | 5.54 ms, 19.7 passes | 0.88 | 0.98 |
| `cm4-baseboard` | 9.47 ms, 24.2 passes | 11.39 ms, 20.8 passes | 6.43 ms, 15.8 passes | 0.83 | 1.47 |

**It fails.** Half of the way does not need half of the passes, and each pass has more to do.

**The test is kind to the idea.** It does not count the time to find the meeting point and to walk back two times. It also stops each side one step too early, so that many of the searches do not quite meet. A real version must go a little farther.
