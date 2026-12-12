# Paired advantage: completed, neither seed advances

The closed study tested whether learning the return difference between two
moves improves action choices over learning their absolute returns. It did not.
All collection, training and independent audits passed; both scientific gates
failed. No model enters a playing bot, no strength games are admitted, and no
default or arena submission changes.

## Execution and held-out scores

All 256 sources and 7,136 continuations completed on Sketch5, with zero worker
failures and unchanged provenance. There were 223 eligible positions; 33
ineligible sources and three excluded families remain archived. Two validation
continuations reached the move limit and retain [0,1] outcomes. Test had no
censoring. The unchanged training set contains 454 parents/452 families; fresh
validation/test contain 107/113 families with 16 repeats of each action.

The collector finished at 19:35 UTC. Reconnection verified its exit and froze
174,148 files (14.11 GB). Fitting finished at 21:41 UTC, exit code zero, after
162 seconds including full audit and independent review. One available GPU
ran four 100-epoch fits; other users' GPUs were left alone. All 400 checkpoints,
validation selections and four selected-weight replays passed review.

These are points in controlled continuations from held-out positions, **not
win rates in full games played by the learned bots**.

| Choice rule | Continuation points | Action-gap MSE |
| --- | ---: | ---: |
| Keep Original | 48.53% | — |
| Absolute, seed 100390001 | 47.65% | 0.05150 |
| Paired, seed 100390001 | 47.15% | 0.04901 |
| Absolute, seed 100390002 | 48.29% | 0.04921 |
| Paired, seed 100390002 | 48.37% | 0.04646 |

Paired gains over Original were −1.38 percentage points (family-paired 95%
interval −3.98 to +0.64) and −0.17 points (−2.41 to +1.47). Neither meets
the registered +3-point improvement. Gap MSE improved 4.82%/5.58% relative to
Absolute, but both improvement intervals include zero. Predicting **zero action
difference** has MSE 0.04096, lower than every learned model here. CPU latency
passed: single-query p95 1.57/1.52 ms; batch-32 p95 16.69/20.54 ms.

Paired training does not identify calibrated absolute win probabilities: its
objective constrains differences. Its worse absolute Brier score is therefore
not by itself the failure. The failure is the absence of improved move choices
and reliable held-out gap prediction under the predeclared rule.

## What the closed-data diagnosis shows

With sixteen repeats, action differences are more repeatable than in the old
four-repeat test. Of 65 test positions with a nonzero difference in both halves,
44 favor the same action. Half-gap correlation is 0.483. The estimated noise
variance of the sixteen-repeat mean is 0.01623, versus observed squared gap
0.04096. The cross-half squared-effect estimate is 0.02641, with a descriptive
bootstrap interval [0.00919, 0.04981]. This supports a measurable continuation
signal; it does not make future outcomes available to an acting bot.

The selected Paired models have test gap correlations −0.138 and 0.047. Even
on training examples, their choices score 0.71/0.16 points below Original.
Training still has only four repeats per action. These results implicate the
current inputs/data/model combination; they do not isolate a single cause or
establish that simply training longer would fix it. Both selected and final
weights were replayed, without new fits or changed epoch selections.

The first passive analysis failed its strict decomposition assertion because
it mixed float32 probabilities and float64 outcomes. V2 converts probabilities
to float64 before that identity check; the method, data, models, bootstrap seed
and example-selection rule stayed unchanged. Both the failed script and its
failure receipt remain preserved. This did not rerun collection or fitting.

## Three replay explanations

The examples were deliberately selected from the closed test: the largest
adverse common override, largest beneficial common override, and largest missed
opportunity where both Paired seeds retain Original. All 96 continuations were
replayed with the official referee, verifying both private observations at
every frame and matching archived outcomes. They explain mechanisms, not their
population frequency or a new strength claim.

**Source 137, Black, ply 41:** Original `f8f7` wins 16/16; both learners prefer
`e4f4`, which loses immediately in all sixteen. The latter captures a visible
bishop but leaves the king on f8 exposed to a hidden rook on d8. None of the
32 searched roots represents the immediate loss. The separate guard checks all
120 retained worlds and finds five losing scenarios for the queen capture,
zero for the king move; it had already corrected the decision. Both complete
beliefs still contain the actual arrangement. The learner cannot see the guard
counts or why the original move was chosen. Replacing the finalized move undoes
useful analysis. The existing integration contract therefore remains essential.

**Source 180, White, ply 24:** `c1e3` scores 9/16 versus 3.5/16 for `c1d2`.
Neither action has immediate danger in the sampled roots or the 1,000-world
guard. Median continuations last 69/72 further plies. White never uses emergency
play; Black has seventeen emergency decisions in four alternative branches.
This is a long-term, opponent-dependent outcome difference, not an identified
forced tactical win.

**Source 191, Black, ply 65:** `c8c2` scores 15/16 versus 3.5/16 for `f5g4`.
All sixteen rook branches begin `...Rc2 Rxc2 Bxc2`, trading the opposing rook
away while preserving Black's material advantage. The bishop branches usually
exchange bishops instead and leave the enemy rook active. Black subsequently
exhausts belief in **every** bishop branch (193 emergency decisions), versus
one rook branch (eight emergency decisions). At the source, Black's nonempty
1,934-world population already omits the actual arrangement; White's 71,431
worlds include it. The policies' future information/recovery state can matter
greatly to returns despite similarly favorable static scores. The comparison
does not prove the trade's entire gain is caused by avoiding exhaustion.

## Consequence for the next research cycle

Close this paired-objective hypothesis without retuning or stronger-bot claims.
Do not deploy its better seed or retrofit a guard to declare the old gate passed.
The evidence favors investigating a history-conditioned **joint belief model**
as a separate architectural component: the actor needs possible hidden boards
and their correlations, not only a scalar move score. A useful generative model
could eventually propose new worlds outside a depleted retained population.
That role is unimplemented and must first earn an offline validity result;
neither current-observation compatibility nor better per-square prediction
establishes compatibility with the full private history. The previous sighting
model and failed belief/value experiments are required baselines and evidence,
not permission to repeat their tests with different thresholds.

Before new training, fix a separate data/split, joint-model comparison, sample
validity/latency measures and admission rule. Preserve the current bots and all
consumed holdouts. No new collection, training, match or upload has been launched
by this result report.

Evidence: [evaluation](../results/sketch5-paired-advantage-learning-2026-11-12-v1/evaluation.json),
[independent review](../results/sketch5-paired-advantage-learning-2026-11-12-v1/prediction-review.json),
[closed-data diagnosis](../results/paired-advantage-closed-review-2026-11-12-v2.json),
[replay audit](../results/paired-advantage-gameplay-review-2026-11-12-v1.json),
[belief and fallback findings](../results/paired-advantage-replay-findings-2026-11-12-v1.json).
