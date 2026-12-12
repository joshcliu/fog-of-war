# Where the constrained sampler's remaining errors occur

The training-only diagnostic found the preregistered late-decoding pattern in
both frozen model seeds. An independent reviewer reconstructed all 768 contexts
and 49,152 saved proposals, including their masks, private observations,
inventories and marginal-score arithmetic. This is development evidence, not
held-out accuracy, causation or chess strength.

Six model/decoder configurations used the same 128 private contexts from 16
training families. For each context, hidden squares were divided in decoder
order into an early half and a late half. The diagnostic recorded the canonical
sampler's conditional probabilities as well as its final draws. Averaging those
probabilities integrates over the final token draw, reducing that source of
Monte Carlo noise while retaining uncertainty from sampled earlier prefixes.

| Seed | Inventory-trained Brier excess versus raw control, early half | Excess, late half | Inventory-only forced choices, early / late |
| --- | ---: | ---: | ---: |
| 101170001 | −.00525 | +.01900 | .045% / 3.279% |
| 101170002 | −.00216 | +.03658 | .048% / 3.914% |

Negative excess is better. Thus the inventory-trained model is slightly better
early and worse later on these training contexts, even when the final draw is
integrated out. Inventory-only forced choices mean the stronger constraint
allows one token while the original constraint still allows several.

This does **not** mean all forced choices increase. In the late half, total
forced-choice rates are about 21–22% for the inventory-trained models, versus
24–26% for raw controls. The sampling distribution changes earlier in the
sequence, affecting both kinds of constraint. Board geometry also correlates
with decoding order: the network scans from our side toward the opponent's.
The measured pattern therefore suggests a mechanism to investigate; it does
not establish that forced choices cause the whole error deficit.

## Integrity and preserved failures

Instrumentation used only the private prefix and inventory. Hidden labels
entered after generation for scoring. Every instrumented batch matched the
unmodified sampler's tokens and likelihoods exactly under identical randomness:
49,152 primary proposals plus 49,152 parity proposals. No sampling rule, model
weight or prediction threshold changed. No held-out examples were opened.

Three failed harness versions are preserved:

- V1 attempted to attach a hook to an immutable constraint object; it stopped
  before its first sample. Its numeric seed also appeared in a historical game
  protocol; no scored result used it here.
- V2 used a wrapper attribute called `base`, hiding the actual inventory-count
  tensor. It completed only raw-control tracing before failing; no comparison
  was selected from it.
- V3 passed all three sampling-parity preflights, then failed because PyTorch's
  interop thread count was initialized twice.

V4 uses private wrapper fields and a one-time, verified Torch setup. It used a
new seed and training families disjoint from all three failed attempts. It
completed all six configurations in 44.9 seconds locally under the compute
lock. An independent review then checked every saved array and all comparisons
in 14.1 seconds. Both before/after provenance checks passed. These are local
diagnostic timings, not Linux or arena move-time estimates.

Records:

- `benchmarks/plans/local-inventory-sequence-diagnostic-2026-11-13-v4.json`.
- `results/local-inventory-sequence-diagnostic-2026-11-13-v4/review.json`.
- `results/local-inventory-sequence-review-2026-11-13-v1/review.json`.
- Frozen V1/V2/V3 protocols, sources, outputs and failures remain in place.

## Next bounded hypothesis

The decoder currently receives private-history features and the preceding
generated token. Exact remaining inventories are available to its hard mask,
but are not explicit inputs to its neural logits. The recurrent decoder must
learn to count earlier generated pieces and remember private captures while
also locating pieces.

Test **explicit remaining-inventory inputs to the decoder**. Feed only facts
already available to the mask: current piece deficits/headroom, remaining hidden
unit count and available/mandatory square capacities. Training features may use
earlier teacher-prefix tokens, never the current or later target. Sampling must
derive the same features from its own generated prefix. Both paths keep the
existing feasibility masks; this does not weaken physical rules or fabricate
historically certified worlds.

The first qualification should verify prefix causality, exact feature/count
agreement and unchanged zero-feature control behavior on private training
fixtures. A paired fit would compare the same expanded architecture with real
budget features versus zeros, identical initialization and data order, and retain
the raw-decoder reference. No feature dimensions, fit protocol or scoring gate
has been registered yet. Do not train or claim improvement from this design
alone. Any subsequent prediction claim needs grouped validation and fresh test
families; the failed study's holdouts remain consumed.

The current submission and the qualified but unintegrated Resolve-prior runtime
remain unchanged. See the [completed learning result](inventory-conditioned-learning-results-2026-11-13.md).
