# Portable scoring with explicit remaining-piece features

The opt-in NumPy scorer in `research/belief_runtime_budget.py` reproduces the
explicit-budget model architecture without importing Torch. It scores existing
candidate placements, preserving the distinction between placement likelihood
and a complete history-compatible chess state. It creates no worlds, selects
no roots, and has no playing-bot hook. Budget inputs are disabled by default.

A separate registered local qualification used new untrained weights and the
same sixteen old training-fixture perspectives. No optimizer, trained model,
validation/test stream or partial Sketch5 evaluation result was used.

| Check | Result |
| --- | --- |
| Incremental private observations | 1,846 |
| Actual decision scores and masks | 923; masks identical |
| Budget feature values compared with Torch | 7,864,320; exactly identical |
| Largest single-placement score difference | 0.00001056 |
| Largest 256-placement batch difference | 0.00000364 |
| Default-off / zero-projection controls | 16 each; exactly match previous runtime |
| Deadline interruptions | 144; no partial state commit |
| 256-placement scoring CPU p95 | 32.95 ms locally |
| Untrained exported weights | 535,104 bytes |

Candidate permutations, duplicate scoring, malformed placements, endpoint
mismatches, Torch-free loading and strict runtime warnings also passed.
The qualification finished in14.83seconds under the local compute lock; all
101input hashes matched before and after. There were no failed attempts.

The new projection uses only private capacities and counts from candidate
squares strictly before the current square. The existing private encoder and
independent inventory masks are unchanged. Scoring commits a complete finite
vector or raises; interruption does not modify the stored private history.

This qualifies execution on old fixtures with untrained weights. It is not
model accuracy, Linux/arena performance, full-history reachability or playing
strength evidence. A trained checkpoint still needs the frozen development
study, fresh-family validation and separately gated integration. No submission,
default, remote study input or arena upload changed.

Protocol: `benchmarks/plans/local-budget-belief-runtime-2026-11-13-v1.json`.
Results: `results/local-budget-belief-runtime-2026-11-13-v1/review.json`.
The six-model Sketch5 development study remains separate and owns its frozen
source/compute locks. Its completed scores must not be used to tune this study.
