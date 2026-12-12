# Finite sampling does not explain the location-score deficit

A passive audit of the completed spatial study's raw and budget controls found
that the budget models' worse location scores persist after correcting for
finite-draw estimation bias. Increasing the number of draws would reduce Monte
Carlo error, but this calculation does not support it as the explanation for
the observed model deficit.

The audit reused all 505,600 saved draws from four fixed epoch-eight checkpoints:
two raw and two budget models. It checked 7,900 model/context combinations,
covering the existing 250 development games; 248 games in 98 families have
eligible scored contexts. No new inference, sampling, fitting, checkpoint
selection or held-out data access occurred. The active optimization study was
not inspected for predictive results or changed.

For a categorical probability estimate from n independent draws, the ordinary
Brier score includes sampling variance. With empirical probabilities p-hat, an
unbiased estimate of the underlying distribution's Brier score is:

    unbiased = ordinary - (1 - sum(p_hat**2)) / (n - 1)

An independent factorial-moment expression using counts of unequal draw pairs
agreed exactly up to floating-point tolerance. Exhaustive enumeration over
18 small categorical examples verified the expected value equals the exact
distribution score. The estimate can be negative for individual examples; it
is an estimator, not a newly valid probability vector.

| Budget minus raw Brier; positive is worse | Seed 1 ordinary | Seed 1 corrected | Seed 2 ordinary | Seed 2 corrected |
| --- | ---: | ---: | ---: | ---: |
| All hidden squares | .004106 | .003997 | .003648 | .003314 |
| Occupied hidden squares | .002013 | .001644 | .019351 | .018797 |

Both corrected all-hidden differences remain adverse with descriptive paired
family-bootstrap intervals excluding zero: budget improvements are
−.003997 [−.006337, −.001421] and −.003314 [−.005676, −.001066]. The occupied
difference is uncertain for seed 1 and clearly adverse for seed 2. These are
post-hoc development intervals, not fresh confirmatory evidence.

The audit reconstructed every saved histogram directly from its raw draws,
reproduced the original per-context, per-perspective and per-game scores, and
rehashed all 517 input artifacts. It completed in 2.71 seconds under the local
compute lock without a failure. The fixed bootstrap used seed 2101132301 and
10,000 family resamples. No original score or study report was overwritten.

The original gates remain unchanged: a bot using a finite proposal pool really
does incur its finite-sample error, so the corrected estimator is not a reason
to replace that metric after seeing results. This audit narrows the diagnosis:
the model's distribution still needs improvement. The ongoing fixed eight-
versus-24-epoch experiment tests whether more optimization helps; it retains
the same validity, likelihood, finite-draw Brier and latency requirements.

Protocol: `benchmarks/plans/local-finite-draw-review-2026-11-13-v1.json`.
Result: `results/local-finite-draw-review-2026-11-13-v1/review.json`.
The same output preserves every recomputed per-game score and the formula
preflight. No model entered the submission or a playing bot.
