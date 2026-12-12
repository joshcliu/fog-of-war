# More compute, more search and stronger play are different claims

The user challenged the inference that more resources with the same architecture
should fail to improve play. The challenge is justified: the previous summary
mixed changes in search allocation, an exactly equivalent speed optimization,
and failure to cross a promotion threshold. This passive audit separates them.
No bot code changed and no experiment was rerun.

## What the existing evidence establishes

| Comparison | What was held fixed or changed | Observed result |
|---|---|---|
| Original versus compact Current-model encoder | Same frozen model, probability target and sampler. Exact semantic parity; faster encoding and an extra bounded cache. | 1.566x/1.608x fixed-work speedup. Timed chains completed 58.5%/56.0% more sweeps and reduced prediction error 3.12%/5.73% versus their original encoders. Not a playing result. |
| 608 versus deadline-driven refinement | Same 128 ordered roots, tree ceiling, evaluator, native engine and private histories in 16 controlled Linux positions. | Median 608 to 10,981 passes on the 13 full-width cases; none of the 16 final moves changed. More compute produced equal decisions. |
| Anytime tree growth versus fixed-tree anytime | Same 128-root framework and clock; new branches allowed. | Growth scored 13/24; 12.5/24 versus frozen v5. Positive but inconclusive screens, below the 15-point advancement rule. |
| Wide Refinement versus v5 | 32 to 128 roots, faster native solve, continuation after tree capacity, and a 608 diagnostic stop. | 44/100, paired 95% interval 36–52%. Not a clean isolated compute increase, nor conclusive evidence of a strength decrease. |

The faster encoder remains a qualified research component even though its
associated modeled-belief cohort failed quality admission. The same-model
comparison did improve. Neither model consistently met all forecast requirements
against the distinct uniform target. No playing improvement was demonstrated.

## New audit of all 100 Wide Refinement games

Source inspection of the two actual ZIPs found eight changed entries. The
controller changes the requested roots from 32 to 128 and enables continued
refinement when expansion hits the same 8,192-node capacity. The Rust traversal
was accelerated and previously passed fixed-work arithmetic parity. The main
engine, evaluator and final guard code were otherwise unchanged. Continued
refinement stops at 608 iterations or 400ms before the search deadline after
the tree freezes. Thus it is a width/allocation package, not simply the incumbent
running longer on a superset of its existing search.

A new aggregate over all 200 normal-game player logs records:

| Full-width searched turns, different reached positions | v5, 32 roots | Wide, 128 roots |
|---|---:|---:|
| Turns | 3,454 | 2,927 |
| Median stored tree nodes | 7,592.5 | 7,952 |
| Median stored nodes per root | 237.27 | 62.13 |
| Median solver passes | 320 | 608 |
| Median complete decision seconds | 1.945 | 1.874 |
| Median turn allowance seconds | 4.777 | 4.889 |

These are descriptive on-policy medians, not paired timing or causal depth
measurements. In 2,835 of 2,927 full-width Wide turns, the tree froze. Its median
last saved checkpoint before freezing was 96 passes, while the final count was
608. That checkpoint is recorded every 32 passes; it is not the exact freeze
iteration. Most additional refinement after freezing cannot create new branches
or change fixed frontier evaluations. A larger iteration count is therefore not
an equivalent measure of tactical lookahead.

Wide used a median 40.1% of its allowance over searched turns and returned at
exactly 608 passes on 3,475 of 4,931 searched decisions. One concrete losing turn,
White ply 116 in seed 659117127, used only 0.577s of 5.0s. The later deadline-driven
prototype already removes that artificial stop; it must not be rediscovered or
silently applied to the frozen scored archive.

Wide made 104 emergency decisions versus 46 for v5. These came from different
trajectories; this comparison alone cannot establish that extra search caused
belief exhaustion. All 100 games had zero forfeits and clean operational audits.

## Why more accurate optimization can still miss the real move

Search optimizes values under its sampled/weighted histories and approximate
leaf evaluations. More solver work can improve that internal solution without
fixing incorrect probability mass, omitted histories, unresolved tactical leaves,
or a later guard's independent choice. It can also leave the leading move
unchanged. There is no per-position monotonic playing-strength certificate.

The ply 116 example had all 47 current worlds in search, including the actual
piece placement. White was nine material points ahead. Rf5-f1 exposed its king
on two of 47 modeled boards; each of four real-board king escapes had exposure
counts 4, 7, 10 or 14. The guard's preference follows those empirical frequencies,
although the actual board was one of the two losing cases. Searching more roots
from that same 47-board collection cannot repair the probability assignment.
This example does not prove the alternative king move wins against every reply.

The growing-tree experiments also found conflicts between search and later
material substitutions. Bypassing those substitutions was already tested in
Native Policy RC2: 14/24 against its Growth parent and 11/24 against v5, both
inconclusive. It is not an untested guaranteed fix.

## Implication for the next study

The appropriate research question remains whether additional resources improve
expected playing strength, not whether every individual move must improve.
An ideal decision maker can ignore extra resources and retain its old action;
our approximate algorithm cannot know which newly preferred action is truly
better merely because it spent longer evaluating it.

A clean scaling study must keep the same checkpoint and private endpoint, retain
its completed baseline decision, control root support/weights and evaluator,
and separate time spent on new tactical branches from equilibrium updates.
If width changes, measure the resulting branch coverage and memory allocation
explicitly. Save the pre-guard and final decisions at each budget checkpoint.
Use full games for strength after controlled decision diagnostics; quantify
uncertainty and distinguish non-promotion from demonstrated regression. A single
true-board move label cannot decide policy quality under imperfect information.

Do not repeat completed deadline/growth/guard ablations. The completed record
points toward better belief probabilities and useful branch expansion together,
with the existing anytime/checkpoint mechanics retained. No successor protocol,
seed roster or job is registered by this report. Frozen v5 remains selected.

- [New whole-game compute aggregate](../results/local-wide-compute-audit-2026-11-18-v1.json)
- [Archive comparison and pinned evidence](../results/local-compute-scaling-source-audit-2026-11-18-v1.json)
- [Wide confirmation and concrete endings](wide-refinement-screen-2026-11-17.md)
- [Controlled deadline refinement](deadline-driven-search-2026-11-17.md)
- [Growing-tree matches](anytime-growing-search-2026-11-17.md)
- [Direct policy publication](native-policy-games-results-2026-11-17.md)
- [Equivalent encoder results](current-prior-compact-results-2026-11-18.md)
