# Learned likelihoods can help rank retained worlds

Portable implementation follow-up, 17:23 UTC: a dedicated raw-model scorer
passed parity against both frozen PyTorch models on 304 observations and
152 decisions per model. It preserves the raw model's original constraints;
using the inventory-model scorer would change its likelihood normalization.
All 72 interrupted-score checks retained atomic results. Encoded-endpoint
256-root scoring p95 was about 20.5–20.7 ms on this Mac. These are engineering
checks on old fit fixtures, not fresh prediction or strength evidence. See
`results/local-raw-root-scorer-2026-11-13-v1/review.json`. No bot integration.

The fixed completed models improved piece-location probabilities when used to
weight the release's existing roots. This is a new diagnostic finding, not a
passed board-generation gate or a playing-strength result. It suggests a useful
distinction: producing plausible complete boards and assigning relative weight
to already retained compatible boards are different tasks.

No model was fitted or selected for this analysis. We used both raw and budget
models, both fixed seeds 2101132001/2101132002, at the predeclared final epoch 24
from the closed optimization study. That study's failed two-seed gate remains
failed. No partial checkpoint from the running ordered study was opened.

## Fixed diagnostic

All 72 archived submission-population games were included: 3,267 decisions and
80,806 root entries. The models received only the candidate's private history,
capture inventory and supplied root placements. Full states supplied labels
after each game's private predictions were fixed. Redacting opponent inputs,
referee boards, results and clocks left private exports unchanged.

We kept every root and its complete state. Each learned distribution was an
equal mixture of uniform root-entry mass and normalized learned placement mass;
placement mass was split over represented state variants. Controls were original
uniform root weights and the same mixture with uniform distinct-placement mass.
There was no search, guard change, pruning, new world or move selection.

Primary descriptive rows use ply 24 onward, with hidden information and at least
two distinct placements: 2,286 decisions. We average within games, then within
the 36 opponent/seed color pairs, then give pairs equal weight. Lower is better.

| Weights | Hidden-square Brier | Occupied hidden-square Brier | Actual-placement NLL when represented |
| --- | ---: | ---: | ---: |
| Uniform roots | .20259 | .60916 | 2.53450 |
| Structure-only control | .20251 | .60873 | 2.53456 |
| Raw seed 1 | .19416 | .57587 | 2.17700 |
| Raw seed 2 | .19585 | .57814 | 2.18220 |
| Budget seed 1 | .19597 | .57934 | 2.22809 |
| Budget seed 2 | .19386 | .57413 | 2.18084 |

All four hidden-square gains versus uniform have positive descriptive paired
95% intervals; absolute gains range .00663–.00874, or about 3.3–4.3%. Occupied
gains range .02982–.03502. Gains also persist against the structure-only control,
so duplicate-placement allocation alone does not explain them. No winner is
selected among these models. The intervals are descriptive, correlated across
models, and are not confirmatory after accumulated research on these games.

The NLL column covers only 828 eligible decisions whose actual placement was
already represented. Its apparent improvement of 12.1–14.1% is conditional on
that selection; it does not measure an unconditional posterior. Across all
nonempty samples only 1,261/3,223 contained the actual placement. Reweighting
cannot restore missing support, and improved average Brier does not guarantee
better king-risk estimates, solver decisions or wins.

## Concrete successes and regressions

These post-hoc extrema use the fixed lower raw seed for explanation, not model
selection. The recorded moves were not replayed with the new weights.

- Against Idle Budget, White at ply 24 of `population-misty-idle-101220203-white`,
  the actual placement's mass rose from 3.125% to 22.40%. Probability of the
  hidden king on g8 rose from 21.875% to 60.77%, along with its nearby pieces.
  The historical game was a loss; this does not show that weighting would save it.
- Against auxiliary recovery, Black at ply 29 of
  `population-auxiliary-101220003-black`, the actual whole placement was absent.
  Nevertheless the inferred king-on-g1 probability improved from 12.5% to 54.84%
  and knight-on-f3 from 21.875% to 59.35%. Marginal information can improve without
  recovering the exact board. The historical game drew.
- Against Idle Budget, Black at ply 35 of `population-misty-idle-101220208-black`,
  the actual placement was absent and weighting made several locations worse:
  queen-on-e3 fell from 50% to 25.23%, king-on-c1 from 28.125% to 15.85%.
  The full belief logged exact coverage with 18,885 worlds; these 32 sampled
  roots still omitted the actual placement. The historical game was a win.
- Black at ply 47 of `population-misty-idle-101220210-black` similarly lost
  probability on the real rook at h3 and king at d1. The actual placement was
  absent from 32 roots sampled from an exact 83,159-world set. The game was lost.

These are examples of useful signal and harmful concentration, not causal
comparisons of resulting play. Predicted distributions remain opponent-dependent:
the training source is public top-team play, whereas these games involve our
historical opponent population.

## Integrity and next action

The diagnostic completed in 104.99 seconds under the local compute lock, with
410 unchanged pins. An independent 13.68-second review checked 416 pins and
reconstructed every root weight, marginal, metric and paired interval, using
category-wise weighted counts and count-matrix bootstrap arithmetic. It did not
rerun the neural networks. All 3,223 nonempty decisions and 80,806 roots passed.
Every raw prediction, including unfavorable cases, is preserved.

This motivates a separately registered **root-weighting qualification**, with
fresh games, frozen models, unchanged roots/rights, structure-only controls,
private-endpoint and deadline checks, and eventual full-game comparisons. The
raw model's invalid generated boards would not be inserted in this role: it
would only score states already provided by the enumerator. That is a distinct
target, not a retrospective waiver of its failed board-generation experiment.
Current model gates remain unchanged; no playing candidate or coefficient is
selected here. First finish the live ordered study and assess the complete
evidence before freezing the next protocol. No upload, default or release change.

Protocol: `benchmarks/plans/local-submission-root-likelihood-2026-11-13-v1.json`.
Results and cases: `results/local-submission-root-likelihood-2026-11-13-v1/`.
Independent review: `results/local-submission-root-likelihood-review-2026-11-13-v1/review.json`.
