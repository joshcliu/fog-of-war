# Private-history value diagnostic: no predictive improvement

The corrected V2 study completed all six fixed fits and its single held-out
evaluation on Sketch5 in 32.18 seconds of study wall time, using six disjoint
two-core CPU lanes. Both history-model seeds failed the prediction gate. No
model enters a playing bot and no strength games or default changes follow.

Independent server and fetched-artifact reviews passed 495 local input pins,
496 unchanged remote hashes, all 240 checkpoint hashes/selections, private
prefix reconstruction, labels, data splits and saved prediction statistics.
Evidence: `results/history-value-review-2026-11-12-v2.json` and
`results/sketch5-history-value-2026-11-12-v2`.

## Results

Lower group-mean Brier loss is better. Each cell is a separately initialized,
validation-selected model evaluated on the same 12 held-out families.

| Model | Seed 89910001 | Seed 89910002 |
| --- | ---: | ---: |
| Calibrated search/private scalar features | 0.15839 | 0.17327 |
| Current-view neural model | 0.24894 | 0.22347 |
| Private last-seen-memory neural model | 0.26068 | 0.20916 |

History versus calibration has **64.6% and 20.7% higher error**. History versus
current view has 4.7% higher error in the first seed and 6.4% lower error in the
second, but the latter's paired 95% lower gain is negative. Several side/policy
subgroups also fail the .02 absolute-regression limit. Neither seed passes the
predeclared requirement to beat both comparators with positive paired evidence.

Model-only inference is practical: batches of 32 positions took 1.57 and 1.65ms
at p95 on one CPU tensor thread, below the 20ms gate. This excludes feature
construction and does not establish performance on arena CPUs. GPUs were not
needed for these 37,617-parameter models and this small fixed dataset.

## What was actually learned from

The two audited Linux screens contained 96 games. One crashed game's strategic
labels and five duplicate complete trajectories were excluded and recorded.
Both colors, repeated trajectories and shared first-24-ply histories were joined
into 43 families. The four already examined continuation-pilot families remain
training-only. Fixed hash ordering gave 23/8/12 train/validation/test families;
no outcomes determined assignment.

There were 2,259 eligible candidate decisions at plies 24 through 120: 1,317
training, 353 validation and 589 test rows. Ninety games were inventoried, with
short games contributing no eligible rows. Each family, then each game, then
each turn had equal weight at its respective level. Data came only from reached
private protocol prefixes and that player's metrics. All full-board truth,
opponent messages and future observations stayed outside features.

This was a small **historical development holdout**, not fresh competitive
validation. The network represents current vision and stale last-seen memory,
plus action/search/clock/policy features. It does not encode the whole posterior
over boards, correlations between hidden pieces, or both players' possible
private histories. Its target is eventual points under recorded policies. It
is neither a counterfactual frontier value nor a learned equilibrium solver.

## Interpretation and next architectural decision

The calibrated baseline contains useful predictive information; these neural
models fail to improve it. That is evidence against integrating these particular
checkpoints, not proof that learned fog-aware evaluation cannot work. There are
only 23 training families, despite 1,317 correlated decision rows. Validation
selected history epochs 7 and 5; by epoch 40 their validation Brier losses had
deteriorated from .152/.161 to .281/.320. This is consistent with overfitting,
but does not isolate data size from representation or target quality.

Do not tune on these test families or rerun the same study with altered widths,
epochs or splits. They are consumed development evidence. Before another value
fit, design a fresh corpus around frozen v5 and the historical opponent
population, with explicit private belief summaries and branching continuations.
Record the raw private search score/policy as a baseline, not just last-seen
piece locations. First inspect existing frozen launchers and telemetry to reuse
qualified actors and determine what instrumentation is missing. Any added
logging must pass private-input and fixed-work action parity before collection.

Fresh family splits and prospective prediction/decision gates must be fixed
before collecting labels. Keep own and opponent continuation policies explicit;
do not label a hypothetical leaf from one actual world's result. If reached-root
prediction still provides no gain, reconsider the target/model before spending
on a full-game integration. The current study alone supplies no justification
for retraining longer or adding a value-model guard to v5.

## Preserved engineering failure

V1 passed all private-data contracts and reconstructed the same 2,259 records,
then stopped before fitting because its launcher resolved the virtualenv Python
symlink and asked system Python for the dependency fingerprint. Its 11.68s
attempt remains in a separate output with unchanged provenance and zero fitted
models. V2 retained the lexical virtualenv executable path, used fresh 899 seeds
and the unchanged dataset/models/gates. V1 was not relabeled as a successful run.
The initial local audit attempts also lacked NumPy; the final passive review
used an existing Python environment with NumPy and changed no dependencies.
