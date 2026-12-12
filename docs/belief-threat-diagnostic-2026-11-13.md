# What the belief proposals say about hidden attacks

The training-only diagnostic found mixed king-threat results and better
major-piece threat scores for the inventory-budget models. It does not justify
adding either model to the bot. Whole-board likelihood and chess-relevant attack
probabilities measure different properties, and these data do not identify a
consistent king-safety advantage.

The frozen raw and budget controls from the completed spatial study were used
at their fixed epoch eight, with both original paired seeds. No active training
checkpoint was opened. Sixteen fit families were selected by a registered hash
ordering, one game per family. Up to four private own-turn contexts per side
were selected by time quantiles after ply 24, without reading outcomes or labels.
All 128 contexts completed; each model generated 64 proposals per context.

Predictions received only private features, private capture inventories and
recorded own-action history. Full positions were opened after the four proposal
pools existed, for supervision and audit. The measured events were attacks on
the **current** king and on current rooks/queens. A hidden attack requires an
attacker outside the current visible region. These are not evaluations of
alternative moves or estimates of eventual game wins.

| Binary Brier, lower is better | Raw seed 1 | Budget seed 1 | Raw seed 2 | Budget seed 2 |
| --- | ---: | ---: | ---: | ---: |
| King attacked | .03546 | .03521 | .03305 | .03464 |
| King attacked by a hidden piece | .03583 | .03538 | .03320 | .03474 |
| Rook/queen attacked | .01692 | .01303 | .01407 | .01316 |
| Rook/queen attacked by a hidden piece | .01692 | .01304 | .01407 | .01317 |

Scores average within each family and then equally across families. There were
only ten king-attack contexts, **five with hidden attackers**, and four positive
hidden-major-piece targets. These are small, correlated training samples;
the differences are descriptive, not a new accuracy gate or evidence of
generalization. Time-quantile sampling includes the final own decision, so the
event frequencies are not representative of all live decisions.

All four models sampled at least one dangerous world in all five actual hidden
king-attack cases. The budget models assigned those cases mean sampled threat
probabilities of 10.9% and 13.8%, versus 14.7% and 15.6% for raw. This is not
enough to conclude miscalibration: each observed event is one realization of an
uncertain position. It does show that preserving some dangerous support and
assigning it useful probability mass are distinct questions. Absence of complete
belief exhaustion does not settle either one.

Raw proposals violated private piece inventories in 6,155/8,192 and 6,207/8,192
draws (about 75%). Budget proposals had zero such violations. The raw comparator
therefore remains unsuitable as a direct whole-board generator despite some
better king scores. No invalid proposals were silently removed or regenerated.

## Concrete private-history examples

All five positive cases are preserved in `case-review.json`; none was selected
to alter a model or threshold. The attacker locations below come from a
post-prediction referee audit.

- `1l4hlkkm`, Black, ply 51: the king on d8 was attacked by a hidden knight on
  e6. The models assigned 1–4 of their 64 draws to a hidden king attack. The
  recorded a5-a4 left the king attacked. This is a public game's historical
  move, not a new policy rollout or necessarily a Fogitos move.
- `vs41jv8y`, White, ply 78: a hidden queen on c1 attacked the king on e1.
  The four estimates ranged from 1/64 to 3/64. The recorded Nf3-h4 did not
  resolve the threat.
- `48gg12xo`, White, ply 66: a hidden rook on h8 attacked the king on h1.
  Raw assigned 23/64 and 26/64; budget assigned 13/64 and 21/64. The recorded
  Bg6-e4 left the king attacked. The sample demonstrates represented danger,
  not an empty pool or an inference timeout.

## Audit and implications

All 32,768 generated placements and 512 repeated target placements were checked
with two independent attack implementations: chess attack bitboards and separate
pawn/knight/king/ray arithmetic. They agreed on every target and hidden-attacker
flag. The reviewer reopened saved arrays, recomputed every metric and verified
actual own/enemy placements against the original replay, including Black's
canonical orientation. A 512-position synthetic geometry preflight also passed.
All 198 input hashes matched; the one execution took 15.97 seconds under the
local compute lock. The raw draws and failures are preserved; no failures occurred.

This result leaves all failed prediction/strength gates and the submission
unchanged. It also does not revive threat stratification: that earlier sampler
improved a risk-estimation surrogate but scored only 8.5/24 in its full screen.
Nor does it establish that the earlier failed frozen danger head should return.

The immediate next action is to finish the fixed 8-versus-24-epoch study with
its existing gates. If that model passes, fresh-family validation and playing
integration remain necessary. Future evaluations can separately preregister
action-conditional threat quality; this current-position diagnostic cannot
replace those experiments or retrospectively relax the active gates.

Protocol: `benchmarks/plans/local-belief-threat-diagnostic-2026-11-13-v1.json`.
Result: `results/local-belief-threat-diagnostic-2026-11-13-v1/review.json`.
Raw evidence: `contexts.json` and `draws.npz` in that output directory.
Post-hoc examples: `case-review.json` in the same directory.
