# Synthetic action-value fitting qualification

The local end-to-end fitting check passed in 7.37 seconds under the local compute
lock. It used 72 synthetic training rows, 32 validation rows and 32 test rows,
with disjoint families, paired action targets and one censored repeat per split.
It read the already frozen public-policy encoder; it did not open the fresh
Sketch5 corpus or produce a model eligible for play.

The check exercised both registered architectures at two fixture seeds, each
for 100 epochs. All 400 checkpoints and validation probability arrays were saved.
The real selection/evaluation path sealed all four validation choices before
opening test data. The independent reviewer reconstructed every validation
metric, the selected epochs, held-out metrics and grouped confidence intervals,
then reloaded all four selected weights and reproduced their predictions.
The frozen encoder remained unchanged. Fixture performance is deliberately
synthetic and says nothing about chess prediction or game strength.

An instrumented access check recorded zero test reads by all four fitting
processes. It rejected an attempt to read unsealed test data. A second negative
control changed a selection record only in memory; the independent reviewer
rejected it without altering canonical fixture evidence. The actual training
job still requires complete independent corpus admission and a new execution
manifest before it can run.

The check exposed a portability assumption by inspection: fitting's environment
receipt called Linux-only `os.sched_getaffinity`. The unpinned fitting script now
records affinity when available, otherwise `null`, plus CPU count. Linux affinity
reporting is unchanged. No live collection inputs, bot policies, model architecture,
hyperparameters or source files on Sketch5 were changed or uploaded.

Evidence and implementation:

- `results/local-action-value-fitting-2026-11-12-v1/result.json`
- `results/local-action-value-fitting-2026-11-12-v1/prediction-review.json`
- `results/local-action-value-fitting-2026-11-12-v1/access-probe/access-control.json`
- `results/local-action-value-fitting-2026-11-12-v1/selection-negative-control.json`
- `benchmarks/action_value/learning_contracts.py`

Do not treat the synthetic checkpoints as new research candidates. The registered
Sketch5 collection continues with its original hashes, seeds and admission rules.
