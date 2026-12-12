# Trading a faster belief update for memory and search

The November 23 challenger pairs the faster exact updater with a guarded 16,000,000-board compression threshold and 1–2 seconds of refinement. The submitted v7 archive is the opponent. All challengers use the same carried search and a target of 32 matching roots before drawing fresh boards.

## What compressing the belief does

Submitted v7 tries to keep every distinct compatible board until the count exceeds four million. On overflow it visits the compatible successors, ranks their full states by a hash salted with the game seed and the overflow number, and retains the lowest ranks. The first 262,144 form the active set and the next 262,144 form a separate reserve. Duplicate histories leading to an identical board do not earn extra entries. This is a reproducible pseudorandom sample. A board's tactical danger or opponent likelihood does not affect its compression rank.

On eight archived slow updates the faster implementation took 66.58 seconds against 143.17 seconds for v7. Those runs used the same four-million threshold. Extra capacity can make subsequent turns more expensive because each retained parent may generate many replies. On Linux the new candidate measures its native resident memory every 65,536 distinct insertions, adds the cost of the contiguous commit array and 192 MiB of headroom, and switches to sampling when that estimate reaches 2,688 MiB. The study separately measures the whole seat, including child processes. These limits make sixteen million a ceiling.

At fewer than 32 available boards the search target is one second. At 32 or more it adds time in proportion to the bank left after the belief update. It targets one second at 30 seconds remaining, 1.5 at 60 and two at 90 or more. The original move deadline and low-bank guard still apply. The extra search spends accumulated clock as well as any time saved by the updater.

The study first reproduces four archived compression events and the following turn from private views. It compares all four combinations of 4M/16M and ordinary/banked refinement against submitted v7 on the same 25 color-swapped opening pairs per arm. The combined candidate was fixed before outcomes. [Playing protocol](../benchmarks/plans/sketch5-v7-cap16-search2-2026-11-23-v1.json) · [Source and package builder](../benchmarks/v7_capacity_search/candidate.py) · [Linux package smoke](../results/sketch5-v7-cap16-search2-2026-11-23-v1/package.json)

## A learned proposal for missing opponent moves

The separate model learned from 76,127 ambiguous decisions in 15,717 training games in the strict corpus. For each compatible move it scores the old model's prediction plus a learned correction. It uses the player's sightings at the origin and destination, the age of sightings, the proposed path and its relation to the player's king. It can use private observations from three or five plies after a past move, which are available when reconstructing that past move. The old and new models received the same candidate moves. Related openings and fork siblings were grouped before splitting. The two held-out teams were excluded from training. Eight epochs of AdamW ran on an RTX 6000 Ada. Epoch eight had the best grouped validation log loss.

| Sealed panel | Ambiguous examples | Opening families | Old top choice correct | New top choice correct | Old → new log loss |
| --- | ---: | ---: | ---: | ---: | ---: |
| Unseen openings | 19,066 | 1,099 | 34.2% | 41.7% | 2.004 → 1.760 |
| Unseen opponents, duck and TUM | 437 | 123 | 40.4% | 48.9% | 1.832 → 1.527 |

The 95% opening-paired intervals for the reduction in log loss were 0.219–0.268 and 0.221–0.394 respectively. Both sealed panels passed the registered gate. This test conditions on the correct preceding board. A second, separately registered test starts from the initial position, consumes own actions and six plies of private observations, and estimates the hidden position with up to 32 boards. Neither metric is a tournament score. [Training protocol](../benchmarks/plans/sketch5-v7-history-proposal-2026-11-23-v1.json) · [Validation results](../results/sketch5-v7-history-proposal-2026-11-23-v1/result.json) · [Locked weights](../results/sketch5-v7-history-proposal-2026-11-23-v1/proposal.pt) · [Reconstruction protocol](../benchmarks/plans/sketch5-v7-history-beam-2026-11-23-v1.json)

## Four cap crossings on Sketch5

The same white/black private transcript, own moves and sampling seed were replayed twice through the next decision. Each row is one archived position. Durations include the subsequent own move and observations before that next decision.

| Side and turn | Active at crossing, 4M → guarded 16M | Active next turn, 4M → guarded 16M | Next-turn work, 4M → guarded 16M | Peak wide updater RSS |
| --- | ---: | ---: | ---: | ---: |
| White 15, seed 3200500008 | 262,144 → 5,365,895 | 16,853 → 123,775 | 0.26 → 5.29 s | 1,270 MiB |
| White 15, seed 3200310005 | 262,144 → 262,144 | 262,144 → 5,994,834 | 5.09 → 7.09 s | 1,984 MiB |
| Black 19 | 262,144 → 8,430,787 | 262,144 → 5,607,533 | 4.88 → 19.24 s | 2,103 MiB |
| Black 13 | 262,144 → 7,235,210 | 262,144 → 262,144 | 5.28 → 25.51 s | 2,020 MiB |

The isolated native updater peaked at 2,103 MiB. A board in this representation occupies 96 bytes. Sixteen million packed boards require 1.43 GiB, before the previous belief, hash table, commit copy, search and child processes. The wide configuration reached 10,027,008 distinct insertions before compression in one replay. [Probe receipts and peak memory](../results/sketch5-v7-cap16-search2-2026-11-23-v1/capacity.json)


## Paired match against submitted v7

All 200 Linux games passed the replay and clock audit. Each row used the same 25 openings in both colors and the same faster updater. The two preliminary safety games ended 1–1 and are reported separately.

| Capacity | Refinement | Points against submitted v7 | W–D–L | Median solver iterations | Median final clock | Most active boards |
| --- | --- | ---: | --- | ---: | ---: | ---: |
| 4M | 1 s | 26/50 | 23–6–21 | 472 | 193 s | 3.96M |
| Guarded 16M | 1 s | 24/50 | 22–4–24 | 481 | 190 s | 9.36M |
| 4M | Up to 2 s | 24.5/50 | 23–3–24 | 548 | 149 s | 3.88M |
| Guarded 16M | Up to 2 s | 24/50 | 22–4–24 | 562 | 151 s | 9.21M |

Across all four arms neither player forfeited. The combined candidate scored 48% with a color-paired 95% interval of 38–58%. It gained points in 12 matched seats, lost points in 16 and tied in 22 relative to the fast 4M/1s control. The paired difference was −4 percentage points (95% interval −21 to +13). The registered transfer gate required more than 25/50. The combined candidate stays a research package. [Match results](../results/sketch5-v7-cap16-search2-2026-11-23-v1/duel-summary.json) · [Independent outcome and clock audit](../results/local-cap16-search2-audit-2026-11-23-v1.json)

The wider arms exceeded four million active boards on 22 decisions across 15 of their 100 games. On all 22, the bot searched with carried worlds and drew zero fresh boards. The current rule requests fresh worlds only when fewer than 32 carried paths match the player's private history. Those paths can repeat a board. The median number of matching search roots on the 22 decisions was 1,617.5. The larger set was available for subsequent filtering and recovery. Its newly retained boards had no direct route into a fresh search draw on these turns. The longest recorded belief update for the wider arms was 45.1 seconds. [All 22 turns and their chosen moves](../results/local-cap16-large-belief-search-2026-11-23.json) · [Native root construction](../results/sketch5-v7-cap16-search2-2026-11-23-v1/sources/search.hpp#L308)

In the Black game on opening seed 3470020010, 40 squares were visible on move 15. The combined candidate held 9.21M boards, spent 32.8 seconds updating and played Nc7–e6 with 1,189 matching carried paths and zero fresh worlds. It won, while the 4M/1s control lost. In Black's game on opening seed 3470020017, it held 5.70M boards at move 22 and played Nf6–e4 after a 21.8-second update. It lost, while the control won. Play had already diverged by ply 10 and ply 9 respectively, well before those cap crossings. These games cannot attribute either outcome to the extra boards. [Matched game receipts](../results/local-cap16-search2-audit-2026-11-23-v1.json)

## Can the memory actually hold 16 million boards?

A separate dense-index prototype held 16,000,000 synthetic parent states and 16,000,000 distinct successor states simultaneously under a 4 GiB address-space limit on Sketch5. It used the real 96-byte v7 state type, one 32-bit index per hash slot and a swap at commitment. Peak native RSS was 3,060 MiB (2.99 GiB), and indexing the successor population and rejecting 250,000 duplicates took 4.60 seconds. This measures storage and indexing only. Real legal reply generation, observation filtering, carried search and the other bot processes all add costs. The guarded playing archive uses the existing hash collector. [Measured footprint](../results/sketch5-v7-history-beam-2026-11-23-v1/synthetic-storage.json) · [Prototype](../benchmarks/v7_capacity_search/storage_probe.cpp)

## Reconstructing a hidden opening

For each of 200 games, the inference code started from the standard initial position and received six plies of one player's observations and their own three moves. It enumerated legal replies that matched the observation, merged equivalent full boards and retained up to 32 states after each ply. The true board was used for scoring after all three proposals had run. One game per opening family was selected independently of its outcome. These panels reuse the sealed groups from the one-move test, with no model changes.

| Sealed panel, 100 opening families each | Uniform proposals | Previous model | New model | Paired change vs previous |
| --- | ---: | ---: | ---: | ---: |
| Unseen openings | 47/100 | 67/100 | 87/100 | +20 points (95% +12 to +28) |
| Unseen opponents | 36/100 | 69/100 | 85/100 | +16 points (95% +8 to +25) |

The new model's beam went empty in 1 and 2 cases respectively; the old model had zero empty beams in both panels. The new model improved exact-board coverage at the cost of occasionally pruning every compatible continuation. A mixture with the existing proposal is a concrete candidate to test on later cap-crossing forks. The six-ply study measures reconstruction in openings and gives no late-game or match-strength estimate. [Per-opening results](../results/sketch5-v7-history-beam-2026-11-23-v1/result.json) · [Locked reconstruction code](../benchmarks/v7_capacity_search/reconstruction.py)
