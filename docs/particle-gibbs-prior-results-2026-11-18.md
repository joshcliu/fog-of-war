# Learned history priors did not improve the late-position cohort

All 192 Sketch5 runs and 16 independent paired audits completed. Both frozen
learned targets failed their registered development gates. No playing integration,
strength games, release change or arena upload follows. Frozen Fogitos v5 remains
the selected submission checkpoint.

The experiment used the same qualified full-suffix PGAS sampler for all three
arms. Each of 16 archived ply-48 queries had four three-second chains per arm,
starting from the same predeclared valid hidden history. Models and their 50/50
learned/uniform mixtures were unchanged from the earlier guidance study. The
cohort contains 12 game families, which receive equal weight in primary metrics.

| Measurement | Uniform target | Learned seed 1 | Learned seed 2 |
|---|---:|---:|---:|
| Completed sweeps / selected histories | 903 | 346 | 364 |
| Minimum sweeps in any chain | 7 | 1 | 1 |
| Mean distinct piece placements | 21.38 | 8.79 | 9.00 |
| Hidden-square Brier, lower is better | .26175 | .27372 | .27034 |
| Occupied-hidden-square Brier | .53015 | .51734 | .50439 |
| Empty-hidden-square Brier | .14193 | .16653 | .16482 |
| King-location Brier | .70990 | .69254 | .67275 |
| Exact actual-placement probability mass | .11386 | .11982 | .12248 |

Hidden-square error increased 4.58% and 3.28%, rather than falling by the required
5%. Both targets improved occupied squares and king location in this sample but
worsened empty-square prediction. Their complete outputs fell by 61.7% and 59.7%
under the same clock. Changing the probability target and paying for its scoring
both affect that count; this experiment cannot attribute the whole difference to
neural inference alone or claim the learned target would improve with more time.

On the seven White-to-act queries, the audit examined all 230 legal moves. There
was only **one** actually king-exposing action, and every arm gave it positive
probability. Immediate-risk Brier increased from .0000050 to .0001134/.0000283,
mainly through false alarms. Both candidates fail that registered criterion, but
one positive example is inadequate to establish general tactical calibration.
Black queries ended on White's turn and were excluded from this own-action risk
calculation explicitly, not treated as if Black could move immediately.

## Concrete private histories

* **`75kroaes`, White, ply 48:** Black's king was hidden on g8. Uniform assigned
  it 15.1% probability; the models assigned 55.2% and 48.5%. Their hidden-board
  error improved from .130 to .083/.086. This is a useful learned signal, despite
  each modeled chain completing only 6–9 sweeps versus 19–20 for uniform.
* **`rwfkmgjk`, Black, ply 48:** White's king was hidden on g1. Seed 2 assigned
  it 81.3% versus uniform's 27.2%, and hidden-board error fell from .215 to .103.
  Seed 1 assigned only 16.7% to g1. One successful seed/case does not qualify the
  required two-seed cohort.
* **`t0ezkf2d`, Black, ply 48:** White's king was hidden on g1. Uniform reached
  66.0% mass there. Learned seed 1 remained entirely on g2; seed 2 assigned 16.7%
  to g1. The modeled chains completed 3–5 sweeps versus 12–13 for uniform. This
  illustrates the unresolved distinction between a bad target and poor mixing
  from the shared approximate reference.
* **`j0po58et`, Black, ply 48:** White's actual king was g1. Uniform missed it;
  seed 1 found 8.3% mass there, but otherwise concentrated on f1. Seed 2 stayed
  entirely on f1. Finding one relevant history can coexist with worse overall
  forecasts: hidden error rose from .331 to .432/.476.

## Cost and next action

The modeled arms made 282,623/295,287 probability requests. The full-private-history
cache served 261,190/273,962 of them, leaving 21,433/21,325 network inferences.
On a miss, `research/history_expert_prior.py` reconstructs a `Stream` from the
initial observation, generating historical legal menus and memory features.
The frozen `Policy('current')` consumes only its first 20 feature planes, current
action descriptors and legal mask. It ignores the 14 long-term-memory planes.
Its existing cache key nevertheless distinguishes entire private histories.

A separately registered efficiency experiment should preserve the model target
exactly while computing only its sufficient private inputs and caching by those
inputs. Full path identity, repetitions and target mass must remain separate in
the sampler. Do not merge belief histories just because their next policy
probabilities are equal. Compare against the original encoder on all relevant
private inputs and at fixed sampler work before measuring any deadline benefit.
See the [next design](current-prior-sufficient-input-design-2026-11-18.md).
No implementation, protocol or successor job is created by this report.

## Verification and scope

Both models passed independent full-path probability/replay checks, disabled-mode
parity, and one-operation resumption. On four exact small chess posteriors, 4,096
samples per combination had total variation .020–.040, below .12. This qualifies
the adapter and small-target behavior, not convergence at ply 48. All 1,613
selected development histories passed independent Python replay and target audits.

The longest chain took 3.009 seconds; the largest atomic operation was 65.1 ms.
Peak worker RSS stayed below 450 MiB. Sixteen disjoint CPU lanes were used, no GPU.
The study took 152.6 seconds. Supervisor 4075648 completed at 07:15:24 UTC and was
verified absent before fetch. The local review checked 198 source/input pins,
388 sealed artifacts, 16 paired audits, lane assignments and family-balanced
summary arithmetic.

All positions are consumed development evidence, conditional on an existing
complete path. Twenty-four of the original 40 late queries lacked such a path
and remain excluded. Some initial paths were sampled by the old learned arms;
common warm starts do not remove finite-chain initialization bias. Construction
of those references and resident-model loading were outside the three-second
clock. This is not an online or zero-belief recovery result.

- [Frozen protocol](../benchmarks/plans/sketch5-particle-gibbs-prior-2026-11-18-v1.json)
- [Complete review and case metrics](../results/sketch5-particle-gibbs-prior-2026-11-18-v1/review.json)
- [Qualification](../results/sketch5-particle-gibbs-prior-2026-11-18-v1/qualification.json)
- [Local artifact review](../results/local-particle-gibbs-prior-review-2026-11-18-v1.json)
