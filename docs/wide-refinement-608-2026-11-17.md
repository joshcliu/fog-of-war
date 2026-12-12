# 128 search roots and 608 full solver passes

On 13 reconstructed private turns with at least 128 compatible boards, the opt-in Compiled Reach variant used 128 distinct roots and completed 608 full-width equilibrium updates on every turn. Median decision time was 0.536 seconds against a median 4.897-second allowance. All three arms saw the same ordered roots, private ledger, legal moves and clock at each position. Each of the other three histories had fewer than 128 compatible boards. They remained in the operational checks. [Protocol](../benchmarks/plans/wide-refine-608-mac-v1.json) · [Results](../results/wide-refine-608-mac-v1/summary.json)

| Mac arm on 13 full-width positions | Median reported iterations | Positions reaching 608 | Median decision time |
| --- | ---: | ---: | ---: |
| Compiled Reach RC2 at 128 | 64 | 0/13 | 0.462 s |
| Same solver, continue on the full tree | 608 | 13/13 | 0.598 s |
| Same continuation, optimized native traversal | 608 | 13/13 | 0.536 s |

When the existing 8,192-node ceiling prevents another expansion, the baseline unwinds to its last saved policy. The continuation keeps the completed tree, runs the normal solver and stops refinement at 608 passes or 400 ms before the search deadline. Both refinement arms reached the same final node count and selected the same move on all 16 histories. The baseline sometimes returned an earlier checkpoint, so a change of move can reflect both the more complete tree and the additional passes. Five of the 13 full-width positions changed move. All 48 decisions were legal, finished within allowance, completed their final guards and had zero Stockfish restarts or hard kills. The paired median extra decision time from the baseline to optimized refinement was 74 ms. [Implementation](../benchmarks/compiled_reach/wide_refine.py) · [Decision runner](../benchmarks/compiled_reach/wide_probe.py)

The Rust change precomputes the internal edges that need reach probabilities propagated and reuses the action buffer when computing each information set's strategy. Every value and regret calculation still includes the same actions. Across eight saved game trees it improved median fixed-work throughput by 15.2% over Compiled Reach RC2. Four alternating-order repetitions per build timed passes 65 through 608. Snapshot hashes matched at 1, 8, 64 and 608 passes on every graph. Both builds also passed the 216 reference checks and matched on 14 tree-mutation snapshots. Across full decisions the paired median time saved by the Rust change over refinement alone was just 2.7 ms. [Parity and timings](../results/wide-refine-608-mac-v1/parity.json) · [Binary and source hashes](../results/wide-refine-608-mac-v1/build.json)

The earlier 24-game Mac comparison recorded 608 median iterations for the 32-root parent and 192 for the up-to-128 candidate across searched turns. Counting only the candidate's 651 decisions that actually sampled 128 boards gives a median of 96, with 38 reaching 608. That candidate scored 11.5/24. The new probes reused 16 development histories with separate cold-start private-history reconstruction before the decision timer. They measure the cost of making a decision on a reconstructed current belief and do not measure whole-game performance. Production still needs to carry belief state forward under its live clock. A strength comparison would use fresh paired games, verify the same budgets and measure both head-to-head points and work on all turns. [Earlier full games](danger-weighted-sampling-2026-11-03.md)

The build preflight caught Cargo reusing the same extension for two source directories. Separate target directories produced distinct native hashes before measurement. The first Mac controller probe completed its decision but failed in Linux-only virtual-memory reporting. The harness marks that field unavailable on macOS. The failed log is retained and no decision score was recorded from it. [Preflight log](../results/wide-refine-608-mac-v1/macos-statm-preflight-error.log)

The following commands reproduce the study from a fresh local output directory with the project Mac runtime, cached Cargo dependencies, frozen archive and private fixtures present. Each command takes the local compute lock.

```sh
.build/misty-macos-descendant-diagnostic-v1/venv/bin/python -B benchmarks/compiled_reach/wide_build.py
.build/misty-macos-descendant-diagnostic-v1/venv/bin/python -B benchmarks/compiled_reach/wide_study.py
```
