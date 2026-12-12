# Action-value learning: clean execution, failed improvement gate

The four registered fits completed, but neither learned Representation seed
improved action choices over retaining the original move. No model enters a
playing bot and no strength games are admitted. Sketch5 supervisor 2213740 was
verified absent at 16:39:02 UTC; the terminal receipt records unchanged source
and data provenance. This supersedes the earlier running status.

## Completed data and fitting

Corpus V2 produced 768 source episodes, 669 eligible parents and 5,352
continuations: two actions and four paired future seeds per eligible parent.
All 99 ineligible sources remain recorded. Independent audit passed every
source and continuation, including 1,329 exact restored follow-ups. There were
zero worker failures or censored outcomes. Of 289,915 continuation decisions,
287,347 used search and 2,568 used emergency play. Eleven search decisions
retained a valid policy at the tree-capacity stop; the other 287,336 completed
128 iterations.

The fixed-work collector took 129 minutes on up to 64 CPU lanes. These are
controlled continuations with placeholder clocks, not arena-strength matches.
The subsequent learning execution took 170 seconds, with four 100-epoch fits
on two GPUs. The split contained 452/108/107 independent training/validation/test
families. All four validation-selected weights were sealed before test and
independently replayed. CPU inference passed its latency gate.

Learning execution V1 remains a preserved engineering failure before real-data
fitting. V2 changed only the passive auditor's interpreter to the producer's
Python version; exact feature equality and all learning specifications stayed
unchanged. See the [repair protocol](action-value-audit-interpreter-repair-2026-11-12.md).

## Held-out outcome

The following scores are mean points in the 856 continuations from 107 held-out
positions, not full-game win rates for deployed models.

| Selection rule | Mean continuation points | Brier error |
| --- | ---: | ---: |
| Keep original move | 50.47% | — |
| Calibration, seed 99490001 | 48.25% | 0.16311 |
| Representation, seed 99490001 | 48.71% | 0.15886 |
| Calibration, seed 99490002 | 48.48% | 0.16692 |
| Representation, seed 99490002 | 49.30% | 0.15919 |

Representation gains over Original were −1.75 percentage points (paired family
95% interval −4.91 to +1.05) and −1.17 points (−3.97 to +1.29). Brier error fell
by 2.60% and 4.63% relative to Calibration, but both improvement intervals
included zero. Neither seed passed the frozen prediction-and-choice gate.
Single-query CPU p95 was 1.01/1.88 ms; batch-32 p95 was 22.33/17.88 ms.

## What the posthoc analysis adds

An exact squared-error decomposition separates predicting whether a position
is favorable from predicting which action is better within that position.
Both Representation seeds reduced the former error, while their action-contrast
error was **5.5% and 7.8% higher** than Calibration. Predicted action gaps had
only 0.040/0.028 correlation with observed action gaps. Thus the modest overall
prediction improvement did not supply a useful action-ranking signal here.
This is a descriptive diagnosis, not proof that changing the loss will fix it.

The action targets themselves are noisy. Splitting the four paired repeats into
two halves gives nonzero action differences in both halves for 44 test parents;
only 17 agree on direction. The estimated noise variance of a four-repeat action
gap is 0.0740, compared with an observed mean squared gap of 0.0705. The
cross-half estimate of squared true effect has a 95% interval −0.0438 to +0.0204.
It cannot establish that actions are equivalent; it shows that this small
repeat count gives an unstable ranking target on these held-out positions.

Two deliberately posthoc examples illustrate both directions. At parent 643,
Black's ply 49, both models prefer c3c2 over c6d7 by about 1–1.4 predicted points.
The former scored 0/4, the latter 2.5/4. At parent 640, White's ply 40, both
prefer e1e2 over b3d4; these scored 2.5/4 versus 1/4. Both players' full saved
beliefs retained the actual piece arrangement in both examples. Four repeats
and outcome-selected examples do not establish tactical causation or general
strength. Private observations and all outcomes are retained in the review.

The full-support audit is also informative: in 85/669 eligible parents, at least
one player's nonempty population omitted the actual arrangement. The moving
player omitted it in 56/669 (8.37%). These are complete saved-population checks,
not missing truth in a partial sample. Conversely, inclusion does not establish
correct probabilities or inclusion in the searched roots. No referee-derived
coverage field was a model input, and this posthoc audit removes no data.

## Next bounded question

Test whether directly learning the **relative benefit of two moves** improves
ranking compared with the same representation trained on absolute outcomes.
Keep the existing training partition, use fresh validation/test families with
16 paired repeats, and compare both objectives with unchanged inputs and
continuation controllers. The separate
[paired-advantage design](paired-advantage-design-2026-11-12.md) fixes that next
question; it is not a launched job or an admission of the failed models.

Separating state value and action advantage has a precedent in
[Wang et al., ICML 2016](https://proceedings.mlr.press/v48/wangf16.html).
Our proposed paired continuation objective is a different experiment; the paper
does not establish that it will work in Fog of War.

Evidence: [evaluation](../results/sketch5-action-value-learning-2026-11-12-v2/evaluation.json),
[independent prediction review](../results/sketch5-action-value-learning-2026-11-12-v2/prediction-review.json),
[decomposition](../results/action-value-error-decomposition-2026-11-12-v1.json),
[repeat signal](../results/action-value-outcome-signal-2026-11-12-v1.json), and
[private/support review](../results/action-value-private-review-2026-11-12-v1.json).
All old protocols, weights, failed executions and frozen bots remain unchanged.

## Closed-model training diagnosis, after launch of the next study

A passive review replayed all four selected and final checkpoints on their old
training, validation and already-consumed test splits. It made no fits or new
selections and did not read the fresh paired-advantage corpus. Replayed selected
predictions matched the archived outputs within 2.98e-7; all input hashes stayed
unchanged. The exact Brier decomposition was checked for every model/split.

The Representation models' action-gap correlations were only **0.168/0.186 on
training data**, falling to 0.040/0.028 on the old test. Their training action-gap
MSEs were 0.07858/0.07781, versus 0.08302 for predicting no difference. More
directly, their selected actions scored **0.71 and 0.02 percentage points below
retaining Original even on the training examples**. Final-epoch checkpoints
also failed to improve these training choices. Meanwhile, their training
position-center MSEs improved substantially over the corresponding calibrated
baselines: 0.03438/0.03432 versus 0.04065/0.04477.

Thus weak unseen action ranking is not solely an apparent gap between excellent
training choices and poor generalization: action discrimination is weak even
in-sample. This is consistent with inadequate action signal or an objective that
mostly rewards position-value prediction; it does not identify which cause is
dominant or prove that direct paired training will work. The already-running
paired-advantage protocol, training rows and gates remain unchanged.

Evidence: [fixed posthoc method](../results/action-value-training-gap-method-2026-11-12-v1.json)
and [complete replay/decomposition](../results/action-value-training-gap-review-2026-11-12-v1.json).
These are descriptive prediction measurements, not new playing-strength games.

## Replay explanation of the adverse override

A deeper [official-referee replay audit](../results/action-value-gameplay-review-2026-11-12-v1.json)
checked all sixteen continuations for the two already-selected examples, with
both private observations verified at every frame. The 50 copied source files
matched the closed corpus's hashes. No new game or fresh evaluation outcome was
used. These remain deliberately posthoc examples, not an unbiased prevalence
estimate.

At parent 643, Black's king was on d8 and a hidden White rook was on d1. The
learned preference for `c3c2` was an **immediate loss in all four repeats**:
after that move the referee found the king capturable along the d-file. There
was no later search failure or fallback in those branches. The original `c6d7`
blocked that file and scored 2.5/4 in continued play.

The 32 saved search roots omitted both the actual arrangement and every
immediate losing scenario for `c3c2`. However, the completed independent king
guard checked all 185 retained worlds and reported five such scenarios for
`c3c2`, zero for `c6d7`. It changed the raw commit from the former to the latter.
Thus the deployed controller had already handled this threat using additional
belief information. Both learned scorers proposed undoing that correction.
Their inputs contain scalar search scores and probabilities, but not guard
counts or the reason for the original action. The frozen `current` encoder also
uses only planes 0–19, not the separately stored remembered-board planes.
Black's private input remembered a rook on d1 from three plies earlier; the
current observation did not reveal it. That memory is evidence of possibility,
not certainty about the rook's current location.

Parent 640 is a contrasting case: neither action had immediate danger in the
32 roots or the completed 678-world guard, and no guard changed the original.
The alternative rook move scored 2.5/4 versus 1/4 for the knight move, after much
longer continuations. Four repeats and posthoc selection do not identify the
cause of that difference.

Deployment implication: a learned action scorer must be integrated before the
controller's final safety/commit bookkeeping, with all final guards evaluated
for the proposed move. Replacing the already-returned move can undo a useful
private-belief check as well as corrupt emitted-action history. This is a
constraint for a future qualified integration, not a new guard-only candidate
or a change to the current paired-objective experiment. That experiment retains
its frozen inputs, raw comparison, data and gate even if this limitation hurts
its score. A future belief-aware learner would require a separately registered
representation and fresh evaluation rather than retrofitting these outcomes.

## Complete consumed-test replay of the saved final guard

After the concrete parent-643 finding, a fixed posthoc method replayed the
existing final king guard on **all 107 consumed test parents** and all four
already-selected models. No parent was selected by outcome or removed. The
remote read returned only saved private guard tables, legal actions and their
closed-parent hashes. The exact frozen runtime function was used locally; its
hash matches the runtime used to collect the original corpus. This is a replay
of that final table lookup, not a full controller replay or new playing test.

All 107 tables were complete, and the original action remained unchanged in
every case. Ten alternatives would be redirected. The two Representation
models actually selected seven/eight of those alternatives. One redirect is
to a third action whose continuations were never collected; its outcome remains
bounded by [0,1] in every aggregate rather than being omitted or imputed.

| Frozen model | Raw continuation points | With saved final guard, bounds | Changed proposals |
| --- | ---: | ---: | ---: |
| Calibration 99490001 | 48.25% | 48.60–49.53% | 5 |
| Calibration 99490002 | 48.48% | 48.60–49.53% | 7 |
| Representation 99490001 | 48.71% | 49.42–50.35% | 7 |
| Representation 99490002 | 49.30% | 50.12–51.05% | 8 |
| Retain Original | 50.47% | 50.47% | 0 |

Thus proper guard ordering would recover part of the raw models' loss on this
consumed dataset, but it does not rescue the failed learning claim. The first
Representation seed remains below Original even at the optimistic bound; the
second bound straddles Original. These are outcome bounds for one uncollected
action, not statistical confidence intervals. No parameter, model selection,
primary gate, live paired study, or default changed.

V1 of this passive local analysis failed before opening its data because the
Linux archived site-packages shadowed the Mac NumPy extension. V2 appends that
dependency fallback after the native environment. The original source, method
and failure receipt remain preserved; the old tables were fetched once and no
games or fits were rerun.

Evidence: `results/action-value-final-guard-method-2026-11-12-v2.json`,
`results/action-value-final-guard-snapshot-2026-11-12-v1.json`, and
`results/action-value-final-guard-review-2026-11-12-v2.json`.
The [integration contract](action-value-integration-contract-2026-11-12.md)
records the guarded-baseline feature requirement and final-action bookkeeping.

## Input distinctness on the consumed corpus

A label-free replay of the frozen encoder checked every paired input in the
old 454/108/107 train/validation/test parents. No pair had identical full action
inputs, identical learned origin/target/promotion embeddings, or identical raw
move descriptors. This rules out exact within-pair input aliasing as the reason
for weak action ranking. It does not establish useful tactical representation,
learning capacity, calibrated beliefs, or stronger play. No model was fitted or
changed, and the live corpus was not opened. Input hashes and counts are in
`results/action-value-input-distinctness-2026-11-12-v1.json`.
