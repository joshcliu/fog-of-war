# Whole-board private context: development comparison

**Completed November 13 at 15:14 UTC.** All six fits/evaluations and the
independent reviews passed integrity; both spatial seeds failed the development
prediction gate. See [final results](spatial-belief-development-results-2026-11-13.md).
No integration, games, new submission, or rerun follows. The launch and live
observations below are historical records.

The budget-input model improved likelihood over inventory masking but failed
its development gate and remained worse than the raw decoder on sampled piece
locations. The next bounded hypothesis is that direct access to spatial evidence
across the observed board improves location predictions. This is a different
representation, not another parameter setting of the failed budget experiment.

`SpatialBelief` adds two 16-dimensional attention heads. Each square queries all
64 private spatial encodings and coordinates; a 16-channel residual enriches
its existing local context. Teacher labels and generated tokens enter only the
subsequent autoregressive decoder. Its untrained engineering qualification and
metadata erratum are recorded in `spatial-belief-qualification-2026-11-13.md`.

## Matched training pipeline

The separately registered local pipeline contract passed in 9.87 seconds on
four already-used training games. Cache versus uncached losses differed by at
most 1.19e-7 and parameter gradients by at most 2.05e-7. Three paired two-epoch
fixture fits, three evaluations and an independent likelihood/draw reviewer
all completed. Starting weights matched exactly, runtime attention/budget modes
were saved and checked on reload, and all constrained draws passed inventory
checks. These are engineering checks; fixture predictive scores are not evidence
for the hypothesis. The 140 input pins are preserved.

## Registered real development study

Protocol: `benchmarks/plans/sketch5-spatial-development-2026-11-13-v1.json`.
Job/output: `sketch5-spatial-development-2026-11-13-v1`.
Runner: `benchmarks/inventory_learning/spatial_study.py`.
Exact supervisor at launch: PID 1973705, November 13 at 14:43:23 UTC.

Three arms, each fitted from scratch with two new paired seeds:

- Raw physical constraints; budget projection and spatial attention disabled.
- Inventory constraints and explicit budget inputs; spatial attention disabled.
- The same inventory constraints and budget inputs, with spatial attention.

All arms contain the same parameters and begin from identical paired weights.
The frozen original-training split has 954 fit games / 392 families and 250
development games / 98 families. Prior validation/test files are not inputs.
This remains development-only evidence; it cannot establish fresh generalization.

Seeds are 2101131701 and 2101131702. Every fit uses eight fixed epochs,
Adam at 0.0003, four games per batch and gradient clipping at 1.0. All six final
epoch checkpoints seal before any development evaluation. No prior trained
weights, validation-based checkpoint selection or early stopping are used.

Each evaluation scores post-opening likelihood and 64 draws per preregistered
context, with independent observation/inventory and Brier audits. Both spatial
seeds must improve post-opening likelihood by at least 5% over the budget-only
control, have a paired family-bootstrap 95% gain interval above zero, and have
no worse overall or occupied-square Brier scores than either control. Full
private-prefix encoding plus 64 draws and audit must have CPU p95 at most
250 ms. Early/late decoder slices are diagnostic, not additional selection knobs.

## Compute and closure

Sketch5 owns source/compute locks and up to six disjoint four-logical-CPU lanes.
At dispatch all four GPUs were free. Each available device must pass loss and
gradient parity against CPU, exact repeatability, and fixture throughput checks.
GPU fitting is selected only if its projected six-fit makespan is at least 20%
shorter than six CPU lanes. All arms use the same selected backend. GPU workers
are one per device, at most four, with 12 GiB allocation caps. CPU inference
and independent evaluation remain on six CPU lanes. Per-worker RSS is bounded
at 16 GiB, aggregate RSS at 160 GiB, and total wall time at four hours. Failures
stop new admissions and remain recorded; no silent CPU retry after a GPU failure.

All 2,552 local and one remote input pins remain immutable while the job runs.
Use `scripts/remote_spatial_learning_status.py` to verify its exact supervisor;
the legacy status reader does not recognize this versioned worker. Never
launch a duplicate stage or fetch mutable study outputs as completed evidence.

After terminal status, verified supervisor absence and one-way result fetch,
run the independently registered archive reviewer:
`benchmarks/plans/local-spatial-development-review-2026-11-13-v1.json`.
It independently reconstructs the family split, backend selection, allocation,
fixed-epoch selection, scores, family bootstrap intervals and gates. Failed
prediction closes this version. A pass still needs fresh-family evaluation and
separately qualified playing integration. No games, package change, default
promotion, arena upload or automation change follows automatically.

## Verified live state, 14:46 UTC

Exact supervisor1973705 remained live at14:46:07UTC. CPU and all four GPU
qualification workers passed. The frozen backend rule selected six parallel
CPU fits: worst median fixture batch was0.30355seconds on CPU and0.16478seconds
on GPU; two GPU waves project0.32957seconds versus0.30355for one CPU wave.
This is a fixture throughput estimate, not full-training or arena equivalence.
All six fits started; no finished epoch was yet recorded. Zero failures.
The training receipt is `results/spatial-development-training-status-20261113-v1.json`.
