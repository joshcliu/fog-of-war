# Portable scoring with private spatial attention

`research/belief_runtime_spatial.py` implements the qualified two-head private
spatial attention in NumPy. It scores existing candidate placements; it does
not sample search roots, invent hidden rights, recover histories, or change a
bot. Attention defaults off. Budget inputs are a separate explicit scoring
option. The enabled path computes private context once per scoring call and
passes an enriched temporary view to the unchanged budget scorer, leaving the
stored private endpoint untouched on success or interruption.

The registered local qualification used fresh untrained seed2101131901 and the
same16old-training fixture perspectives. No optimizer or trained checkpoint was
used, and no validation/test examples were opened. It passed in14.98seconds
under the compute lock with all104source/input pins unchanged.

| Check | Result |
| --- | --- |
| Private observations / decision scores | 1,846 / 923 |
| Maximum private memory / spatial encoding error | 4.47e-8 / 2.09e-7 |
| Maximum single / batched joint log-score error | 1.01e-5 / 3.34e-6 |
| Physical masks and7,864,320budget feature values | Exact |
| Attention disabled / zero-output controls | 16exact comparisons each against budget scorer |
| Candidate permutations and duplicates | Passed |
| Observation / scoring deadline interruptions | 144; no stored-state mutation or partial score returned |
| Invalid placements and stale endpoints | Rejected |
| Torch-free import / weight bytes | Passed /555,646 |
| Local CPU p95 for256placement scores | 32.33ms |

The latency measures scoring at an already encoded private endpoint, including
attention and inventory checks. It excludes encoding the whole game history.
All1846incremental encoder transitions were separately checked against Torch.
Mac inference timing is not an arena or Linux measurement. Untrained weights
and implementation parity are not prediction or playing-strength evidence.

Protocol: `benchmarks/plans/local-spatial-belief-runtime-2026-11-13-v1.json`.
Evidence: `results/local-spatial-belief-runtime-2026-11-13-v1/review.json`.

The conditional integration remains the explicit positive finite-root Resolve
prior in `learned-resolve-prior-design-2026-11-13.md`. It would score the same
existing roots, preserve their full states and exit/follow arithmetic, and
charge private encoding/scoring to the ordinary turn clock. No such integration
has been made. First finish the current six-model development comparison and,
if it passes, separately establish fresh-family prediction quality and trained
portable inference. The selected submission remains unchanged.
