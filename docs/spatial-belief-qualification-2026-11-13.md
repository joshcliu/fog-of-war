# Whole-board private context: engineering qualification

`research/selfplay/spatial_belief.py` adds optional cross-attention to the
qualified budget-conditioned placement model. Each prediction can retrieve
encoded private evidence from all64squares. Queries contain compressed private
history, the local spatial encoding and its coordinate; keys/values contain
private spatial encodings and coordinates. Two heads of width16 produce a
16channel residual added to local spatial context. No teacher/candidate tokens
enter attention; the unchanged autoregressive decoder and inventory machinery
consume those afterward. The constructor flag defaults off.

This is a bounded representational hypothesis following the failed budget-input
development study, not a trained predictor, full transformer reproduction or
playing policy. It does not certify sampled placements against full histories.

The registered local engineering test used fresh untrained seed2101131401 and
all16old training-fixture perspectives. It passed in3.24seconds under the compute
lock with peak RSS292MB; all104input pins remained unchanged.

| Check | Result |
| --- | --- |
| Actual decisions and unchanged inventory masks | 923 |
| Future-target interventions | 5,538; earlier-logit difference exactly0 |
| Independent float64 per-head attention oracle | Maximum difference2.96e-8 |
| Disabled / zero-output teacher and sampling controls | Exact parity |
| Generated placements | 1,024; valid inventories |
| Sample versus teacher likelihood | Maximum difference3.81e-6 |
| Deadline interruptions | 64; no partial proposal returned |
| Tiny feasible endpoint probability sums | 1within tolerance |
| Finite gradients, batch independence, nonlocal private response | Passed |

An intervention in a remote encoded private square changed another square's
context only with attention enabled. This confirms the new path is active; it
is an artificial representation-level test, not improved inference on games.
64-proposal generation p95was20.04ms locally, excluding history encoding and
reported as informational. No optimizer ran and no held-out data were used.

The frozen protocol inherited three stale descriptive fields from the previous
budget qualification. Its runner, hashes, explicit architecture and gates were
already correct. A linked metadata erratum clarifies candidate/control/history;
no frozen protocol, test, seed, source or result was rewritten or rerun. This is
a documentation defect, not a failed model experiment.

Records:
- `benchmarks/plans/local-spatial-belief-qualification-2026-11-13-v1.json`.
- Its adjacent `-metadata-erratum.json`.
- `results/local-spatial-belief-qualification-2026-11-13-v1/review.json`.

Next qualify the matched cache/fit/evaluation path, then register a separate
fixed development comparison with new model seeds. Keep budget features and
physical constraints identical between the spatial candidate and budget control,
and retain the raw reference. The existing split remains development-only and
must not be relabeled fresh generalization. No fit is currently registered or
launched; no bot, package, default, arena upload or automation changed.
