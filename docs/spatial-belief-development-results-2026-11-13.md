# Spatial attention did not improve the development model

The six-model study completed cleanly but failed its prediction gate for both
seeds. Adding whole-board private-context attention to the inventory-budget
decoder made post-opening log loss slightly worse. It did not remove the
sampled piece-location deficit. No model is admitted to search or the submission.

The exact Sketch5 supervisor 1973705 exited successfully at 15:14:15 UTC on
November 13. The closed receipt verified its absence at 15:15:16 UTC. Results
were fetched once, then independently audited locally. All 18 worker executions,
2,552 local input hashes, one remote input hash, and 208 closed artifact hashes
passed. The local review took 2.98 seconds under the compute lock. The complete
remote study took 1,850.71 seconds, about 30.8 minutes.

## Fixed comparison and results

The registered study compared raw, budget-only, and budget-plus-spatial arms
with two paired initializations. All six fixed epoch-eight checkpoints were
sealed before evaluation. Training used 954 games / 392 families; development
used 250 games / 98 families, all from the original training pool. These are
development results, not fresh held-out generalization evidence. Two games
have no eligible post-opening examples; the declared metric uses the other
248, without removing their records from the archive.

Lower scores are better in this table:

| Seed | Arm | Post-opening NLL | All-square Brier | Occupied-square Brier | CPU p95, seconds |
| --- | --- | ---: | ---: | ---: | ---: |
| 2101131701 | Raw | 0.501748 | 0.283289 | 0.877764 | 0.1828 |
| 2101131701 | Budget | 0.430471 | 0.287395 | 0.879777 | 0.2382 |
| 2101131701 | Spatial | 0.431866 | 0.287882 | 0.879190 | 0.2404 |
| 2101131702 | Raw | 0.502802 | 0.285260 | 0.874618 | 0.1824 |
| 2101131702 | Budget | 0.427859 | 0.288908 | 0.893969 | 0.2385 |
| 2101131702 | Spatial | 0.432892 | 0.294170 | 0.907746 | 0.2392 |

Relative NLL improvements against the paired budget control were **−0.324%**
and **−1.176%**, against the required improvement of at least 5%. Absolute
control-minus-candidate NLL gain intervals from the registered paired family
bootstrap were [−0.002198, −0.000597] and [−0.006262, −0.003898]. Both lie below
zero. Both seeds also failed the required Brier comparison; only latency passed.
One spatial seed slightly improved occupied-square Brier against budget, but
that isolated metric does not reverse the complete result.

Each arm generated 126,400 placements across 1,975 private contexts. Every
budget and spatial placement passed the private inventory audit. The raw arms
had 95,235 and 95,486 inventory violations. Their better marginal Brier scores
do not make them valid joint-board generators. CPU timing includes full private
prefix encoding, 64 draws, and the independent observation/inventory audit;
it is not just the neural forward pass or an arena benchmark.

All CPU and four GPU arithmetic contracts passed. The preregistered fixture
throughput rule selected six parallel CPU fits, each with one Torch thread and
a disjoint four-logical-CPU allocation. Per-worker and aggregate RSS limits
were respected. The study did not run games or change the release policy.

## What this says about the next experiment

This particular spatial residual did not solve the problem. It does not show
that spatial reasoning or learned beliefs cannot help. Its late decoder Brier
excess against raw remained 0.01413 and 0.02002. Decoder order and board geometry
remain confounded, so this is not proof of an exposure-bias mechanism.

The recorded training curves also do not establish convergence. Budget losses
fell from 0.42140 to 0.38760 and 0.42200 to 0.38706 between epochs five and eight;
spatial losses followed nearly the same curves. These mean training-batch losses
have a different aggregation from post-opening development NLL and must not be
subtracted to claim an overfitting gap.

Before adding another architectural component, the next bounded question should
be whether the simpler budget decoder is limited by the fixed optimization
budget. A separately registered fixed-training-budget comparison can answer
that on development families, with paired initialization, fixed final epochs,
the raw reference, unchanged predictive criteria, and no checkpoint selection.
No such protocol, new fit, or revised gate is registered or launched here.
Do not rerun this failed spatial cohort or use its consumed development set as
fresh confirmation. Fresh-family evaluation and playing tests remain necessary
for any later candidate.

## Evidence and release consequence

- Protocol: `benchmarks/plans/sketch5-spatial-development-2026-11-13-v1.json`
- Study: `results/sketch5-spatial-development-2026-11-13-v1`
- Closed receipt: `results/spatial-development-final-status-20261113-v1.json`
- Independent local review: `results/local-spatial-development-review-2026-11-13-v1/review.json`

The [selected submission](submission-composition-2026-11-13.md) remains the exact
previously validated local v5 / arena v4 archive. There is no new upload, default
change, model integration, or strength claim. Both automations remain paused;
the broader top-five goal remains active.
