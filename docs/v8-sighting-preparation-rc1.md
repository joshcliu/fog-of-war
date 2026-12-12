# Fogitos v8 candidate and clock qualification

On November 24 we froze a playable Linux research candidate based on submitted Fogitos v7. The strength target is at least 120 points in 200 fresh games against v7 at 180+2, followed by independent replication against v7. A draw earns half a point. The full paired 95% interval will show which underlying scores remain plausible.

## What the player does

1. The fast belief updater rejects impossible successor moves earlier. It preserves the reference compatibility test and uses the same board limits. V7's tactical 32-root sampler and its carried tree still supply the search.
2. During the ordinary one-second search window, an expansion worker compares defensive replies when the opponent can and cannot distinguish candidate lines. It deepens replies whose ranking depends on that sighting. The equilibrium solver chooses the move.
3. Once that choice is final, a sufficiently healthy clock permits up to 0.4 seconds on the opponent's possible replies. The worker expands continuations where our own next observation could change our best response. When our turn comes, surviving nodes can contribute immediately. Wrong predictions spend time without buying reusable work.

The original sighting treatment scored 111.5/200 and 109.5/200 against v7. In the second matched panel, raising the whole search target to two seconds earned 100/200. The replication against a mixed field also tempers those results. Ordinary v7 earned 221.5/360, compared with 206.5/360 for sighting. Increasing fresh roots to 128 scored 204/400 in a separate confirmation. These effects cannot be added to forecast an outcome for the combined bot. [Sighting](v7-reveal-and-sighting-games.md) · [Field replication](v7-overnight-field.md) · [Fresh roots](v7-distinct-search-roots.md)

The archived Linux package has SHA-256 `a0ff02f958c30b33066c5f88ee9889b705e9a861210cceaad42306033acc6603`. The parent submitted v7 archive has SHA-256 `c809cc4d1d8b590748d4b4a15fa48589d204548cc072c1c54e20ae8d818a9258`. Package manifests cover both models, Stockfish, the worker, their sources and the launch configuration. [Package](../dist/research/fogitos-v8-sighting-preparation-rc1.zip) · [Deterministic builder](../benchmarks/v8_sighting_preparation/package.py)

## First comparison

Two Linux operational games must show both sight-directed expansions and actual reuse of prepared nodes. The primary match has 100 fresh seat-swapped seed blocks. Fifty begin in the natural initial position and fifty use distinct four-ply starts. Natural games use both archived arena entry points. Prescribed starts use the same packaged worker and launcher with its laboratory prefix switch. The two start types have separate reported scores. On another 20 openings we compare the updater alone, sighting, preparation and their combination against v7, both colors. These 160 component games also run if the primary strength gate fails.

At 120/200 or better, with a seed-block 95% lower bound above even and zero forfeits on either side, RC1 advances to an independent 200 games against v7. That repeat must meet the same threshold. Both stages use the same frozen package. The owner retired the previously planned mixed-field stage before it started. [Current protocol](../benchmarks/plans/sketch5-v7-only-candidate-2026-11-24-v1.json)

## Spend time where it can change a decision

A separate study holds belief filtering, root selection, evaluation and preparation fixed. Three challengers each have the same additional wall-time allowance. It is zero at or below 45 seconds remaining after the belief update, about 0.43 seconds at 90, and up to one second at 150 or more. The existing hard deadline can reduce it further.

| Clock rule | Where the extra allowance goes |
| --- | --- |
| Current choice | More solver and expansion time, including strategy refinement before committing. |
| Next turn | More preparation of likely continuations after sealing this move. |
| Adaptive | Split the allowance using the fraction of previously prepared nodes that matched our new observation. With no prepared nodes the split is half and half. One prior hit and one prior miss damp noisy estimates. |

We compare the three rules with RC1 at its ordinary budget, playing the same 40 opening/seed blocks as both colors against v7. Selection requires at least 44/80, at least two points above RC1 and zero forfeits for both the rule and control. At most one rule advances. We archive its exact Linux package before exposing it to a fresh 200-game match against v7 and a final fresh 200-game repeat. Tuning games never count toward the 60% target. We record offered time, actual search time, prepared and reused nodes, clock failures and points for each color. [Timing protocol](../benchmarks/plans/sketch5-v7-only-clocks-2026-11-24-v1.json) · [Clock implementation](../benchmarks/v8_timing_allocation/allocation.hpp) · [Queue state](../results/local-dispatch/sketch5-v8-v7-only-2026-11-24-v1/state.json)

## Qualification evidence

The first Mac smoke attempt stopped before either player made a move. The shared v7 Linux launcher queries transparent huge pages through `prctl`, which macOS lacks. For the separate Mac source diagnostic, both players received the same host-only startup adaptation and native Mac executables. Before dispatch we preserved the first draft of the protocol, corrected the release label in its metadata and updated the local smoke harness hash. The Linux playing archives, treatment, seeds and decision thresholds were identical throughout.

Both full Mac diagnostic games finished by king capture becoming available. RC1 lost as White in 101 plies and as Black in 82. It completed ordinary searches on all 92 decisions. The traces recorded 118 sight-directed expansions and 81 prepared-node reuses. Two games establish that the two mechanisms can operate together. The Linux trials determine playing strength. [Original startup evidence](../results/local-v8-sighting-preparation-smoke-2026-11-24-v1/white-replay.json.gz) · [Completed local diagnostics](../results/local-v8-sighting-preparation-smoke-2026-11-24-v2/result.json)

The separate timing build passed its compiled clock contracts and an 18-decision Mac private-observation probe across both colors and all three rules. Each decision returned a legal move. On the tested high-, medium- and low-clock cases the total extra allowances were respectively 1.00, about 0.43 and 0.00 seconds. These are allocations. Preparation can finish early. [Per-turn observations and budgets](../results/local-v8-timing-allocation-2026-11-24-v1.json) · [Probe](../benchmarks/local_v8_timing_probe.py)

The v7-only execution group runs RC1, timing, solver alternatives and the defender experiment in parallel on disjoint CPUs. [Dispatcher state](../results/local-dispatch/sketch5-v8-v7-only-2026-11-24-v1/state.json) · [Other solver candidates](v8-private-policy-candidates.md)
