# Inventory-constrained generation works; prediction still needs improvement

The new decoder produced **64 valid placements in every one of 128 contexts**
for each frozen joint-model seed. All 16,384 constrained proposals passed both
inventory checks and the official current-observation check. Local full-prefix
CPU p95 was **43–44 ms**, below the declared 250 ms limit. It preserves a prior
completed result by refusing incomplete proposal batches on deadline.

This passes the engineering gate. It is **not ready for playing integration**:
the constrained proposals have worse marginal piece-location Brier scores on
these training examples. Consistent piece inventories do not ensure accurate
locations or complete private-history compatibility.

| Model seed | Sampler | Invalid / raw draws | Full batches / 128 | CPU p95 | Training Brier: all / occupied hidden squares |
|---|---|---:|---:|---:|---:|
| 101140001 | Original | 6,561 / 8,192 | 128* | 33 ms | .2775 / .8887 |
| 101140001 | Capped rejection | 25,647 / 29,824 | 30 | 70 ms | .3005 / .9244 |
| 101140001 | Constrained | 0 / 8,192 | 128 | 44 ms | .3072 / .9573 |
| 101140002 | Original | 6,411 / 8,192 | 128* | 31 ms | .2741 / .8671 |
| 101140002 | Capped rejection | 25,096 / 29,568 | 32 | 70 ms | .2959 / .8888 |
| 101140002 | Constrained | 0 / 8,192 | 128 | 43 ms | .3075 / .9415 |

*Original batches include impossible placements. Rejection retains the first 64
valid draws from at most four batches of 64; its seed-1 arm returned no valid
draw in one context, which has no Brier score. Scores are descriptive means over
training contexts, not held-out estimates or full-game results. Lower is better.
Constrained batches averaged 61.6 and 61.0 unique placements, respectively.

## How it works

The current visible enemy pieces and our capture ledger are counted before any
hidden square is generated. A proposed piece is allowed only if the remaining
hidden squares can complete a legal inventory under the declared necessary
constraints. These include native piece identities, bishop square colors,
available pawn identities, minimum promotion moves, pawn back ranks, the enemy
king, and hidden occupancy facts implied by our pawn visibility.

The completion calculation matches required pawns and the two bishop colors to
the remaining eligible squares. Other required pieces can use any enemy slot.
It also accounts for mandatory occupied squares, so filling an optional square
cannot leave too few pieces for squares known to be occupied. Seven subset
capacity comparisons implement this matching problem. Every completed batch is
checked again before return; no partial board escapes on interruption.

Each prefix renormalizes the network's choices over its feasible next tokens.
This changes the proposal distribution and is generally different from drawing
from the original model and rejecting globally impossible endpoints. Neither
approach automatically produces calibrated probabilities.

## Evidence and scope

The prerequisite contracts passed 2,048 independent matching-oracle cases,
1,368 exhaustive prefixes across 24 tiny boards, probability normalization,
sample-versus-teacher likelihood agreement and three deadline interruption
cases. No real replay or trained model was used in that qualification.

The separate preregistered comparison selected 16 training families by hash,
excluding all 48 families used by earlier joint-model development diagnostics.
It used both colors and four fixed post-opening contexts per perspective. All
**1,669 actual decision endpoints** were admitted by the new completion masks;
private captures were independently reconstructed. Hidden truth was used only
after private facts were exported, for soundness and descriptive score audits.

All **92,160 primary raw draws** were checked by two inventory formulations.
All model weights, sources and inputs remained pinned. Timing included full
private-prefix encoding, constraint construction, sampling and both inventory
and official observation checks. It used 32 longest prefixes, three fixed-seed
repetitions after warmup, with identical raw outputs verified. Offline teacher
likelihood replay is excluded from timing. The study took 63.4 seconds locally
under the compute lock; these numbers do not establish Sketch5/arena parity.

Artifacts:

- `benchmarks/plans/local-inventory-decoder-contracts-2026-11-13-v1.json`
- `results/local-inventory-decoder-contracts-2026-11-13-v1/review.json`
- `benchmarks/plans/local-inventory-decoder-proposals-2026-11-13-v1.json`
- `results/local-inventory-decoder-proposals-2026-11-13-v1/review.json`
- Implementation: `research/selfplay/inventory_decoder.py`

## Decision and next experiment

Keep this decoder experimental. The two frozen neural models still fail their
original prediction gate, and the new inventory masks alone worsen their sample
scores. The next bounded hypothesis is to train with the same inventory
constraints that will be applied at inference, rather than imposing them only
after training. This requires paired fresh fits and a new family-isolated
validation/test set; no consumed holdout is reused to claim improvement.

Collection `data/public-top20-2026-11-13-v2` is registered separately, at most
4,000 eligible games and 200 metadata pages, using cached replays first. Both
teams must be top 20 and use active versions in its new saved snapshot. Collection
does not launch fitting. The nonexecutable design is
`benchmarks/plans/inventory-conditioned-learning-design-2026-11-13-v1.json`.
No playing bot, checkpoint, default, automation or arena submission changed.
