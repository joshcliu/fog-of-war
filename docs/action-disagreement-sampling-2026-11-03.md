# Action-disagreement sampling diagnostic

The [registered protocol](../benchmarks/plans/macos-misty-action-disagreement-2026-11-03-v1.json)
tests a separate question from static danger weighting: can worlds where plausible
moves have different consequences improve finite-budget move selection?
The [implementation](../benchmarks/misty_danger_sampling/action_disagreement.py)
does not modify any bot, belief pool or search objective.

## Method and provenance

Twelve numerical seed groups were selected from completed idle-budget screens,
three per opponent-family/color group. Both colors of every source seed used by
the two earlier sampling studies were excluded. Selection used only support size,
complete predecessor reconstruction and mixed legal-action exposure, not game
outcome or referee state. These are historical development histories, not untouched
strength-validation data.

Each retained set was reconstructed from logged predecessor roots, our own move
and our subsequent private observations. All legal-action sets and all recorded
king-risk counts matched. Across the cases there were 2,681 retained worlds and
95,246 move/world evaluations: 94,413 depth-1 Stockfish evaluations and 833
immediate own-king-loss values. No orthodox-invalid neutral branch, engine fallback
or restart occurred. Full referee boards and actual opponent moves were not used.

The offline oracle scores every legal move in every reconstructed world, with
enemy-king capture valued +1, immediate own-king exposure -1, otherwise frozen
depth-1 Stockfish on the [-1,1] scale. This is a **surrogate finite-support value**,
not the true game value or a full posterior. The oracle's best average move is
used only to measure sampling error afterward.

For each of 16 fixed random proposal pools per case:

1. Select up to 256 worlds uniformly without replacement.
2. Select eight pilot worlds uniformly; score every move only on those eight.
3. Pick the two best pilot-average moves, with a fixed lexical tie-break.
4. Score those two moves across the proposal pool. Divide worlds into four strata
   by the signed difference between their values.
5. Compare proportional allocation against allocation tilted toward unusually
   large deviations from the pilot-average difference. The latter retains a
   half-uniform component and a bounded 1–5 multiplier.
6. Draw 32 distinct roots, uniformly within strata. Use each stratum's population
   mass divided by its sample count as the scalar reference weight.

The control draws 32 distinct worlds uniformly from the full retained set. Every
method estimates the same uniform-reference action values. There are 32 sampling
repetitions per proposal pool, 512 per case. These repetitions are not games or
independent evidence of tournament strength. Conditional finite-population gap
variance is calculated analytically; its average over proposal pools and the
reported decision errors are Monte Carlo estimates.

## Completed result

All 13 locked local processes passed. The completion audit verifies all 108
source/input hashes and disjoint source seed groups. Peak process-tree RSS was
507 MB. Results are under `results/macos-misty-action-disagreement-2026-11-03-v1`.

| Sampling method | Mean surplus value of oracle-best move over selected move | Mean action-gap variance ratio to uniform |
| --- | ---: | ---: |
| Uniform distinct roots | 0.00283719 | 1.00000 |
| Plain action-gap stratification | 0.00126086 | 0.88023 |
| Extra disagreement weighting | 0.00136534 | 0.88201 |

Plain stratification's estimated decision error was 55.6% lower than uniform,
and extra weighting's was 51.9% lower. The absolute errors are small on the [-1,1]
surrogate scale. Extra weighting improved nine cases over uniform and was equal
in the other three, but its estimate was 8.3% worse than plain stratification.
Allocation differed in only 74 of 192 proposal pools. Different random samples
also produce different error estimates when allocations coincide; this does not
prove that extra weighting is intrinsically worse.

The **registered weighted mechanism gate failed** because it did not improve
plain stratification by at least 2%. No weighted sampler is integrated. The
median modeled proposal-scoring cost was 104 ms, excluding startup, reconstruction
and search; offline cache reuse can make this optimistic, and Mac timing does not
establish Linux cost.

Two examples clarify what changed:

- At 1653106 White, ply 50, the oracle preferred `d1d6` (0.019705) over `e2c4`
  (-0.038573). Eight-world pilots sometimes reversed those preferences or chose
  other alternatives. Uniform sampling's estimated loss was 0.01184; plain
  stratification's was 0.00493. These are hypothetical moves scored on private
  candidate worlds, not a claim that the oracle move wins the real game.
- At 1652103 Black, ply 21, `c6d4` had a clear surrogate lead. All three samplers
  had zero observed selection error across the registered repetitions. Such
  positions remain in the aggregate; they are not discarded to inflate a gain.

## Next bounded question

The evidence motivates a separately registered test of **plain equal-mass
action-gap strata**, not another weighting-coefficient sweep. Production currently
passes a list of distinct FENs into the multi-root solver; it does not attach this
diagnostic's per-root importance weights. Those cannot simply be ignored.

A clean candidate design can avoid that mismatch: for support size N >= 32,
draw a uniform proposal pool of size `M = 32 * floor(min(N,256)/32)`. If M = 32,
return the ordinary uniform sample without spending time on a pilot. Otherwise
divide the M worlds into four equally sized strata and sample eight per stratum.
Every retained world then has marginal final inclusion probability
`(M/N) * (8/(M/4)) = 32/N`. All 32 selected roots keep equal reference weight.
For N < 32, retain the existing full-set behavior. This preserves uniform
marginals and distinctness while changing which worlds are sampled together.

That argument establishes only a sampling property. It does not establish an
unbiased CFR strategy, calibrated hidden-state likelihood, runtime benefit or
stronger play. A future isolated implementation needs new source histories,
exact inclusion/expectation checks, deadline-safe completion or fallback to an
ordinary sample, independent guard randomness, default-off parity, and fresh
Linux validation. No such candidate or new strength cohort was launched here;
the current early-guard cohort remains frozen.
