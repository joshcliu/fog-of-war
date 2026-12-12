# Explicit remaining-piece inputs

The new opt-in component passed execution qualification. It has not been trained
or added to a playing bot. The existing submission remains unchanged.

## Change and rationale

The preceding sequence diagnostic found worse late-decoding location scores
alongside more inventory-only forced choices. This was a training-data pattern,
not proof of causality; geometry also varies with decoding order.

`research/selfplay/budget_belief.py` exposes information that was already known
to the feasibility mask to the neural decoder. Before each square, it supplies
30 values: seven remaining minimum piece counts, seven remaining upper limits,
the remaining hidden unit count, seven capacities for restricted piece subsets,
seven mandatory capacities, and the number of mandatory squares. Piece counts
use pawn, knight, the two bishop colors, rook, queen and king categories.

All counts include private captures and currently visible pieces. Only earlier
generated hidden tokens update the prefix counts. Slot capacities include the
current square and use current private occupancy information. A visible piece
later in decoder order is already observed and is therefore permitted input;
an unobserved future target is not.

A bias-free 30-to-96 projection adds these features to the existing recurrent
decoder input. Encoder, decoder dimensions, feasibility masks and core weight
initialization are preserved. `use_budget` defaults to false. The disabled path
calls the original implementation. A zero projection also reproduces it exactly.
This remains a distribution over proposed placements, not a certificate of
compatibility with the full game history, rights or hidden opponent moves.

## Completed engineering qualification

Protocol: `benchmarks/plans/local-budget-belief-qualification-2026-11-13-v3.json`.
Runner: `benchmarks/inventory_learning/budget_qualification_v3.py`.
Output: `results/local-budget-belief-qualification-2026-11-13-v3`.

The local CPU run used fresh untrained weights and all 16 existing training
fixture streams. It performed no optimizer steps and opened no held-out data.

- 923 private decisions and 59,072 square prefixes matched a separate scalar
  reconstruction from private observations, captures and earlier tokens.
- Teacher and incremental features matched exactly. All 5,538 future-label
  interventions left earlier logits unchanged, with maximum difference zero.
- All 1,024 generated proposals satisfied the existing inventory constraints;
  generated features also matched the independent reconstruction.
- Disabled and zero-projection outputs, sampled tokens and likelihoods matched
  the original decoder exactly. The core initial weights matched exactly.
- Generated likelihoods matched teacher replay within 0.00000382. The four
  feasible endpoints of the tiny fixture had total probability one, within
  floating-point tolerance, for both feature settings.
- Gradients were finite, the new projection received a nonzero gradient, and a
  genuine change in private residual requirements changed logits.
- All 48 interrupted calls returned no partial or late proposal batch.
- All 102 input/source pins were unchanged before and after execution.

Execution took 7.77 seconds and peaked at 293,715,968 bytes RSS. Generation of
64 proposals had local CPU p95 18.36 ms and maximum 18.51 ms. These are untrained
engineering measurements, not Linux/arena estimates or predictive accuracy.

## Preserved failures

V1 stopped in the synthetic sensitivity test. Its fixture exposed all eight
pawns, so changing the move-count promotion allowance did not change the
remaining piece requirements. Identical features and logits were correct.

V2 corrected that fixture and completed five real streams, then caught a bug
in the independent scalar oracle. For Black's private ply 43 in `kas2lu7e`, the
oracle treated a hidden, blocked first pawn step as visible-empty and incorrectly
marked the two-step destination mandatory. The production feature calculation
correctly had only one mandatory square. V3 requires that the first step be
visible-empty, preserves both previous failures, and uses a new untrained seed.
The candidate model source did not change between these versions. The read-only
mismatch investigation also records its initial wrong-stream probe error.

## Proposed next study — not registered or launched

Before collecting or consuming more external holdouts, perform a development
comparison within the original 1,204-game training pool. Split its 490 families
once into development-fit and development-evaluation partitions by a frozen
hash; never split a family across them. Those examples were used by earlier
models, so label the entire exercise development evidence. Start every model
from fresh weights; do not reuse those earlier checkpoints.

Use two fixed paired seeds and three arms: raw training/raw decoding,
inventory-constrained training/decoding without budget features, and the same
inventory constraints with budget features. Keep core initialization, game order,
eight fixed epochs, optimizer, batch size and encoder identical. All arms have
the same additional projection; controls disable it. Use the final fixed epoch
for the comparison, with no development-based checkpoint selection.

Evaluate both likelihood and sampled location calibration, including late
decoder squares and post-opening game phases. A useful development gate would
retain the earlier standard: at least 5% relative post-opening likelihood gain
over the inventory control in both seeds, a positive paired family interval,
and no worse overall/occupied-square Brier than either control. Record valid
inventory rate, actual work and inference cost. Register exact families, seeds,
resources, metrics and stopping rules only after the new fit/evaluation pipeline
passes a small training-fixture contract.

A pass would justify a separate fresh-family validation/test study, not a new
playing policy. A failure should close this feature hypothesis without rerolling
splits or choosing a favorable seed. The earlier consumed holdouts cannot certify
another model. No training job, new games, default change or arena upload follows
from the present engineering result.
