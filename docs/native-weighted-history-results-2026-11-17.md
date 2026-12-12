# Exact history weighting improves forecasts but fails the full-game cost gate

The 48 Sketch5 filters completed with intact provenance and passed their clock
gate. The study **failed admission**: both priors hit the state safeguard in
17/24 histories, and the learned prior worsened the registered played-action
danger score. No playing integration, new games, default change or upload follows.

## What was tested

The study selected all 24 frozen-v5 seats from the closed Native Policy V2
matchup by metadata before forecasting. These are archived development games,
already used for game/material analysis, not untouched final validation. They
postdate the frozen November 16 opponent-policy models. No new model was fitted.

Both filters began from the known starting board, fixed only our own recorded
moves and conditioned on every private observation. One used uniform legal
opponent moves; the other used the frozen private-view policy with a 5% uniform
support mixture. The qualified native kernel carried probability and exact rule
history, retained work across turns, and compacted completed layers. Each own
decision received 35% of the original turn allowance, with no work-count target.
The new readout summed mass over repetition histories sharing a current board.
Eight fresh projection checks passed before the authentic-history runs.

The run used 24 disjoint four-CPU lanes, 4 GiB address space per child and no
GPU. Forecast children received private data only. True boards and opposing
actions were opened by the referee auditor after every forecast was sealed.
Inputs ran through ply 64 or the game's earlier end. Queries occurred every
eight plies, beginning at ply 8 for White and 9 for Black. Every unavailable
query and state-capacity refusal was retained.

## Completed forecast accuracy

Both filters completed 83 common queried endpoints, spanning all 24 games and
12 balanced-color seed groups. On those endpoints:

| Forecast | Hidden-square multiclass Brier | Enemy king-location Brier | Played-action king-danger Brier |
|---|---:|---:|---:|
| Original v5 sampled boards | 0.196928 | 0.445193 | 0.00005883 |
| Exact uniform-action history | 0.193376 | 0.425541 | 0.00002118 |
| Exact learned-action history | 0.143778 | 0.270503 | 0.00005320 |

Lower is better. Relative to uniform-action histories, learned weights reduced
hidden-piece error by 25.6% and king-location error by 36.4%. The seed-paired
95% bootstrap interval for the hidden-square improvement was [0.01589, 0.05816]
in absolute Brier units. The actual placement was present in every completed
exact posterior. These forecasts do not establish an improvement in moves or wins.

The risk non-regression gate failed. All 83 common played actions—and all 177
native-live queried actions—were actually safe from immediate king exposure.
Consequently this sample measures false alarms only. Almost the entire risk
regression comes from one turn, where modeled danger rose from 4.19% to 6.65%
for a safe move. Preserve the failed gate; do not interpret it as proof that
learned weighting misses more real attacks. Future risk qualification must
include all legal actions and report actual positive hazards explicitly.

## Throughput and preserved failures

Across 178 queries per prior, current endpoints existed at 92 and the posterior
was complete at 83. Relative to the 177 native-live queries, those are 52.0% and
46.9%, below the required 90% and 75%. Only 27/82 queries at ply 40 or later
completed (32.9%, below 50%). Both priors reached the same 262,144-state safeguard
in 17 streams. The earliest refusal was ply 13. These are explicit inference
resource failures, not silent truncations, contradictions, crashed jobs or
successfully recovered beliefs. Later missing turns stay counted.

The p95 charged update-plus-readout time was 1.00694 times the allowance, below
the registered 1.1 threshold. Median peak child RSS was about 380 MiB. Clock
handling passed; the surviving frontier and its bookkeeping became too large.

For example, case 0 at ply 12 finished 29,168 states. At ply 14 it had 139,774
current states and 27,569 unfinished nodes, using 198,110 stored states total.
After the next observations, it hit the cap with 54,194 current states and
170,586 unfinished nodes. Case 7 grew from 56,418 complete states at ply 9 to
159,550 partial current states at ply 11, then hit capacity at ply 13. Preserving
unfinished work prevents restarting it but does not remove this branching cost.

## Concrete posterior differences

At White's ply 16 in `population-frozen-131721411-black`, both exact filters
retained 35,110 distinct current boards. The actual piece placement had mass
0.0022% under uniform legal moves and 16.15% under the learned prior; it was
absent from v5's recorded 32-root sample. The learned distribution assigned 90%
of its mass to 813 boards, versus 17,740 for uniform legal moves.

At Black's ply 17 in `population-frozen-131721407-white`, the filters retained
845 boards. The actual placement's mass rose from 0.126% to 29.69%; again the
recorded v5 sample missed it. Ninety percent of learned mass occupied 79 boards
versus 571 for uniform legal moves.

These are posthoc examples, selected to explain the aggregate improvement.
They do not show that likely states can be found quickly, justify deterministic
top-k pruning or certify the opponent model's probabilities. The completed
subset is easier than the missing late-game subset.

## Artifacts and next action

Protocol: `benchmarks/plans/sketch5-weighted-belief-histories-2026-11-17-v1.json`.
Canonical evidence: `results/sketch5-weighted-belief-histories-2026-11-17-v1`.
Independent local accounting audit:
`results/local-weighted-history-accounting-review-2026-11-17-v1.json`.
Posthoc concentration measurements:
`results/local-weighted-history-concentration-2026-11-17-v1.json`.
All 233 source/input pins and 120 sealed forecast/private files were verified.
The referee audit reconstructs forecasts without loading native code. The local
audit separately verifies accounting, paired arithmetic and all frozen hashes;
it does not repeat the full native inference. Supervisor 764544 completed at
21:31:38 UTC and was verified absent at 21:34:48 UTC. Source ownership is free.

The next architecture design is an [anytime posterior with an explicit bound on
unfinished probability](anytime-posterior-mass-design-2026-11-17.md), combined with
sharing transition work and safely retiring consumed bookkeeping. Its initial
mass-readout extension is unqualified and has not been built. No next protocol,
fresh seeds or job is registered. The prior failed cohort is closed; do not
reroll it or promote the current exact filter.
