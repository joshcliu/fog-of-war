# Inventory-conditioned learning

The previous neural sampler often proposed impossible captured-piece inventories.
Constraining its output fixed that validity defect, but worsened its predictive
Brier scores. This study tests whether the model needs to learn with those same
constraints, rather than first encountering them during sampling.

This is a prediction experiment, not a submitted bot or a strength claim. The
verified Fogitos submission, historical opponents and failed models stay frozen.

## Evidence and qualified implementation

The new implementation is in `benchmarks/inventory_learning/`. Its private-data
export keeps a typed capture ledger, including bishop square color, and creates
teacher-prefix masks using only facts available at that decision. Training and
sampling share the inventory constraint calculation. Both paired models retain
the same recurrent architecture and autoregressive placement decoder.

The first engineering qualification audited eight previously used training
families, sixteen perspectives and 923 actual decision endpoints. All targets
were admitted; 11,707 impossible teacher-token choices were removed. Private
redaction, prefix invariance, independent capture accounting and direct versus
batched conditional likelihood checks passed. Both toy optimization paths had
finite gradients and decreased their own loss. Losses with different masks have
different normalizers, so their raw levels are not comparative accuracy evidence.

A separate end-to-end fixture passed four one-epoch fits, selection of all four
models before evaluation, six evaluations and independent likelihood/sample
review. It used only existing training games, with artificial fixture split
labels. Its scores are not held-out prediction or playing-strength results.

## Frozen data

The V3 public collection completed 3,614 eligible replays: 1,412 downloaded and
2,202 reused. Independent collection checks verified both participants against
the saved top-20/active-version snapshot, every replay/cache hash, metadata
selection and request cadence. There were 17 transient request errors handled
by the collector's predeclared retry policy; minimum request-start spacing was
1.050035 seconds. No private endpoint was accessed.

The entire old and new game universe was regrouped by identical transcript,
shared first 24 plies and adjacent same-team/version pairings within 30 minutes.
Families connected to any previously used game cannot enter fresh evaluation.
Training retains exactly the original 1,204 games. Hash splitting with the
predeclared seed produced:

| Split | Games | Independent families |
| --- | ---: | ---: |
| Training | 1,204 | 490 |
| Fresh validation | 655 | 281 |
| Fresh test | 696 | 318 |

All 281 validation and 318 test families have post-opening hidden information.
The minimum is 50 per split. The inventory also preserves 1,914 previously used
nontraining games and 61 new games connected to old families as excluded rows.
Selection used no outcomes or model scores. Full rules/private-stream audits
still run on Sketch5 before fitting; collection integrity alone does not replace
them. The design's failed V2 collection is preserved; the executable protocol
records using V3 with unchanged training IDs, seeds, grouping and statistical
gates.

The first registration command used the system Python without NumPy and stopped
before creating a protocol or starting a study. Registration then succeeded
using the qualified interpreter. No scored experiment or seed was rerun.

## Comparison and stopping rules

Protocol: `benchmarks/plans/sketch5-inventory-learning-2026-11-13-v1.json`.
It pins 4,609 local input files and the remote Python executable. Four fits use
seeds 101170001 and 101170002, eight fixed epochs, learning rate 0.0003, gradient
cap 1 and batches of four games. Within each seed, initialization and game order
are identical. The only treatment is the training-time mask:

- `raw_train`: original constraints during training.
- `inventory_train`: private historical inventory constraints during training.

Both select the earliest epoch with lowest validation post-opening NLL under
the **same inventory decoder**. All four selections are sealed before test
evaluation. Six evaluation configurations include both arms with that decoder
and a separate raw-decoder reference for each control seed.

Both seeds must achieve at least 5% lower post-opening test NLL than the matched
inventory-decoded control, with a paired family-bootstrap 95% gain interval
above zero. Sampled all-square and occupied-square Brier scores must not worsen
relative to either control decoder. Inventory validity and private-observation
checks must pass, and 64 proposals from a complete private prefix must have CPU
p95 at most 0.25 seconds, including constraint and audit costs.

The supervisor owns source and compute locks, can use 64 disjoint CPU export
lanes and up to four available GPUs for fitting, or four CPU fits when GPUs are
occupied. Worker RSS is capped at 16 GiB, aggregate RSS at 160 GiB, and supervisor
wall time at four hours. Six evaluation workers follow, then independent review.
Failures stop admission and preserve evidence; no changed thresholds, extra
epochs or seed rerolls follow test results. No automatic games or upload follows.

Inventory-feasible placements are still not certified full-history states and
do not reconstruct hidden castling or en-passant rights. A passing prediction
study would need a separately qualified integration and full-game comparison.

## Records

- Engineering: `results/local-inventory-learning-qualification-2026-11-13-v1`.
- Pipeline fixture: `results/local-inventory-learning-pipeline-2026-11-13-v1`.
- Collection audit and frozen split:
  `results/local-inventory-learning-data-freeze-2026-11-13-v1`.
- Real learning study: `results/sketch5-inventory-learning-2026-11-13-v1`.
- Exact live status: `scripts/remote_inventory_learning_status.py --id sketch5-inventory-learning-2026-11-13-v1`.
