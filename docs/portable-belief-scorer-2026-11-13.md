# Portable private-history placement scoring

The current inventory-conditioned model experiment is evaluating its sealed
checkpoints. While it runs, a separate engineering study qualified a NumPy-only
execution path for its architecture. No trained weights or held-out data were
used here, and no playing bot, package or training-study input was changed.

The intended future interface scores placements **already retained by the
enumerator**, preserving each candidate's history-derived state and rights.
The implementation does not generate states, assign hidden castling rights,
choose roots, alter guard samples or certify a placement's history. It returns
conditional placement log likelihoods, not calibrated full-state probabilities.
Duplicate placements with different rights still need an explicit grouping and
weighting rule before integration. See
[the search-interface review](joint-belief-search-interface-2026-11-13.md).

## Implementation and qualification

`research/belief_runtime_v2.py` executes the frozen two-convolution encoder,
private sighting cache, recurrent history state and autoregressive square decoder.
It uses the independent NumPy inventory constraints in `belief_runtime.py`.
Incremental observations avoid re-encoding the full prefix on each turn. Scoring
accepts only candidate tokens and a private capture ledger at the same endpoint.
An observation commits only after completion; a scoring interruption returns no
partial vector and leaves the encoder state unchanged. Nonfinite intermediate
activations fail before history commit or score publication.

The preregistered local V2 qualification used new untrained weights and all 16
previously used training-fixture perspectives. It did not optimize or select a
model, or make predictions on the running study's validation/test set.

| Check | Result |
| --- | --- |
| Private observations compared with full-prefix Torch execution | 1,846 |
| Actual training-fixture decision scores and masks | 923; every mask identical |
| Maximum recurrent-state difference | 5.96e-8 |
| Maximum single-placement log-likelihood difference | 9.18e-6 |
| Maximum 256-placement batch difference | 3.22e-6 |
| Interrupted score/observation operations | 144; no partial state commit |
| Wrong endpoint / invalid candidate / nonfinite activation | Rejected |
| 256-placement scoring, local CPU p95 | 30.11 ms |
| Exported untrained weight archive | 523,304 bytes |

The timing includes private constraint construction and all 64 autoregressive
steps, but excludes a new private observation and enumerator candidate extraction.
It is a local CPU measurement, not Linux or arena validation. Real learned weights,
complete turn cost, checkpoint provenance and bot integration still need their
own checks after the model's prediction gate. Neither a fast score nor small
numerical differences demonstrate improved play.

## Preserved numerical investigation

V1 passed arithmetic and deadline comparisons but emitted floating-point warnings
from NumPy `matmul`. Rather than suppress them, a separate bounded matrix study
compared 360 products against direct float64 contractions with Torch absent.
All results were finite and differed by at most 3.61e-6. Their mathematical
absolute bounds were below 10,000, excluding genuine float32 overflow. The
`matmul` path emitted 360 warnings; `dot` and direct `einsum` emitted none.
This isolates a local numerical-library warning behavior; it does not identify
the underlying library implementation's exact cause or establish other-host
behavior.

V2 preserves V1, uses `dot` for floating-point matrix products and adds finite
intermediate checks. It passed the original contracts with fresh untrained
weights, identical old training fixtures and runtime warnings treated as errors.
An adversarial finite-weight overflow was also rejected before history commit.
No scored model experiment was repeated or altered.

Evidence:

- `benchmarks/plans/local-belief-runtime-2026-11-13-v1.json`
- `results/local-belief-runtime-2026-11-13-v1/review.json`
- `benchmarks/plans/local-belief-runtime-numerics-2026-11-13-v1.json`
- `results/local-belief-runtime-numerics-2026-11-13-v1/review.json`
- `benchmarks/plans/local-belief-runtime-2026-11-13-v2.json`
- `results/local-belief-runtime-2026-11-13-v2/review.json`

The V1 and V2 plans preserve 95 and 98 input hashes respectively, checked before
and after execution. All compute used the local compute lock. No remote source
was uploaded while the training supervisor owned its frozen inputs.
