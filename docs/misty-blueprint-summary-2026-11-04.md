# Compact blueprint summary feasibility

The completed diagnostic **failed its availability gate**. Reading a compact
summary was cheap after an export optimization and did not change either tested
decision, but only one of eight private streams had a positive-weight summary
matching a next-turn search root. Nothing was integrated or promoted.

A subsequent audit distinguishes a more specific bottleneck: some compatible
forecast states survived both new private observations but were absent from the
next sampled roots. This supports investigating selective root reuse separately;
it does not reverse the failed cache-lookup experiment or prove stronger play.

## Source finding and hypothesis

Frozen Misty Idle Budget disables `structural_carry` and `carryover_subtree`.
In `engine_v2.py`, the calls populating position-specific blueprint values and
opponent-reach maps are inside the carryover branches. Ordinary solves rebuild
the tree and retain only the previous overall solve value used by C.1 fallback.
Obscuro carries its previous search profile forward; see
[Appendix C.1](https://arxiv.org/html/2506.01242v2#A3.SS1).

This is an upstream configuration choice, not evidence of a new correctness bug.
A compact forecast is also not a full reproduction: this diagnostic uses equal
mass over sampled prior roots, the solved opponent reply probabilities, and
current tree values conditional on a specified own action. It does not restore
the complete opponent information sets, counterfactual gifts or repetition
histories of the paper's continual resolving method.

The isolated [summary reader](../benchmarks/misty_blueprint_summary/summary.py)
exports expanded opponent-reply grandchildren from a completed search. Values
are read in our perspective and negated for the opponent. Equal serialized
positions receive a mass-weighted average rather than a last-write-wins value.
Rights, en-passant and counters remain in the key; no board is removed from the
belief. Zero model mass is not interpreted as impossibility.

## Protocols, failure and fresh validation

[V1](../benchmarks/plans/macos-misty-blueprint-summary-2026-11-04-v1.json)
stopped on its third summary because extraction exceeded the 25 ms limit.
The first two completed readouts took 11.4 and 13.6 ms. Their controls and
summaries matched, but both were off-policy and had no next-root overlap.
The failed process, partial outputs and source snapshot are preserved.

The exporter was repeatedly constructing `chess.Board` objects just to serialize
already serialized native child states. The optimization keeps complete native
FEN identities directly. Before fresh probes, exact identity and aggregation
parity passed on all 344 saved paths from the two completed V1 readouts.

[V2](../benchmarks/plans/macos-misty-blueprint-summary-2026-11-04-v2.json)
retained the 25 ms limit and all usefulness gates, with fresh seeds 2459101–08
and entirely different private histories: both players in the ninth balanced
pair of the conservative and moderate timing arms, four games/eight streams.
Each stream supplied its first adjacent pair of searched decisions at or after
ply 20 with 2–32 recorded roots. No outcome, value, threat or coverage filter was
used. The first solve's recorded own move was followed to the next private view,
even when it differed from the fresh solve's choice; such cases were explicitly
off-policy and could not pass the availability gate.

Each control and observed process made two 128-iteration solves from authentic
private histories and logged root subsets. All 16 processes and the contract
process passed. Both decisions matched exactly in policy, move, value/risk
tables, roots, iterations, nodes, commits, snapshot, RNG and previous solve value.
Readouts took **0.91–3.95 ms**, with completed guards and clean deadlines.

The gate required at least six eligible streams and two on-policy streams with
positive-mass exact next-root overlap. All eight were eligible; four were
on-policy, and **only one had overlap**. The
[gate failed](../results/macos-misty-blueprint-summary-2026-11-04-v2/gate.json).
No expanded cases, rerolls, cache injection or strength games follow this result.

## Why the overlap was low

A separately registered saved-data audit reconstructed every exported two-ply
path with official FoW movement rules and compared it with both delivered private
observations. No actual referee board or outcome was consulted, and no bot solve
was rerun.

The first audit used raw-FEN equality and stopped. The second preserved all 506
differences: they were exclusively en-passant serialization. Native movement
retains a target only when a pseudo-legal en-passant capture exists, while raw
FEN also records unusable targets. The third audit verified **all 5,639 paths**
using complete XFEN, identical legal moves and identical observations for both
colors. It passed with zero semantic mismatches. All earlier audit outputs
remain preserved; this correction does not change the summary algorithm, keys
or failed availability gate.

| Stream index | On-policy | Compatible positive-weight states | Also among next roots |
| --- | --- | ---: | ---: |
| 0 | Yes | 3 | 0 |
| 1 | Yes | 5 | 0 |
| 2 | Yes | 39 | 1 |
| 3 | No | 21 | 0 |
| 4 | Yes | 0 | 0 |
| 5 | No | 41 | 0 |
| 6 | No | 0 | 0 |
| 7 | No | 2 | 0 |

Across all paths, 3,596 contradicted the post-own-move observation and 1,279
contradicted the subsequent observation. Of the compatible paths, 652 had zero
model weight, 110 had positive weight but were missing from the next roots,
and two reached the single overlapping state. Path counts and distinct-state
counts are different denominators. The
[complete attribution](../results/macos-misty-blueprint-coverage-2026-11-04-v3/audit.json)
records every case and all serialization differences.

For three on-policy streams, a combined 47 distinct positive-weight forecast
states were still compatible, yet only one was sampled next. This establishes
a sample-reuse opportunity in these fixed-work contexts. It does **not** establish
that these states were missing from the full retained belief, correctly weighted,
or useful for winning. The fourth on-policy stream retained compatible paths
but assigned all of them zero modeled probability, warning against excluding
new possibilities merely because a prior approximate strategy ignored them.

## Next design constraint

A value lookup attached only to freshly sampled roots is too sparse in this
sample. A distinct hypothesis could preserve a bounded subset of compatible
searched continuations while keeping a fresh uniform component. That needs its
own fixed-input comparison, source/observation validation, fresh seeds and
strength protocol; none is launched by this diagnostic.

Deadline safety comes first. The production adapter clears prior tree references
after an interrupted solve. In the completed Linux seed-only screen, 1,348 of
1,369 candidate decisions and 1,366 of 1,374 parent decisions recorded a search
interruption. This includes capacity stops and is not a count of game-clock
forfeits. Reading a completed 128-iteration tree does not establish safe access
to those interrupted trees. Any retained forecast must be atomically published
from a valid checkpoint, remain bound to its private history and actual own
move, and expire when it cannot be validated. No partial tree may silently serve
as a completed blueprint.

All work here used the local compute lock, nice priority and 6 GiB memory monitor.
No native build, GPU, new game, live Sketch5 source change or default change was
made. The separate combined correctness cohort continues unchanged.
