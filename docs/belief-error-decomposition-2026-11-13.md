# The remaining location error comes from empty squares and sampled prefixes

Two new closed diagnostics explain the longer-training study's residual error.
They do not change its failed two-seed gate or qualify a model for play.

The first reconstructed all 1,011,200 saved draws from all eight fixed models,
across 15,800 model/context combinations. Every histogram and original
all/occupied/early/late Brier score matched. Each score was split additively
using the original all-hidden denominator, then averaged by perspective and
game as before. This avoids confusing a conditional score on occupied squares
with its contribution to the overall error. All 780 input hashes passed; the
audit completed in 6.97 seconds. No model inference or new draw occurred.

## Exact decomposition at epoch 24

Signed gain means raw-control error minus budget-model error; positive is better.
The two contribution columns add exactly to the total.

| Seed | Empty-square contribution gain | Occupied-square contribution gain | Total gain |
| --- | ---: | ---: | ---: |
| 2101132001 | −.002753 | +.007249 | +.004495 |
| 2101132002 | −.002842 | +.000912 | −.001930 |

Thus both budget seeds worsen error on truly empty squares. Seed 2001's gain on
occupied squares outweighs that cost; seed 2002's does not. Descriptive paired
family-bootstrap intervals for the empty contributions are entirely adverse:
[−.003769, −.001701] and [−.003765, −.001837]. These are post-hoc development
intervals, not an extra selection gate or fresh confirmation.

The seven predicted-class squared-error components also sum to the total.
The largest adverse component in seed 2002 is the pawn component (−.004594),
offset partly by improved knight and rook components. Its budget model predicts
0.338 fewer hidden pawns than actually present on average, versus 0.107 fewer
for raw. It predicts 0.162 extra bishops and 0.084 extra queens; raw's biases
are +0.052 and −0.035. These are aggregate biases, not proof that each proposed
bishop or queen is wrong. Both models preserve the known total enemy-unit count.
Raw's many invalid type inventories still make it unsuitable for direct use.

## Concrete private-history cases

Before analysis, the protocol fixed three explanatory cases per paired seed:
largest context improvement, largest deterioration, and a stable-hash control.
All context scores are saved. These examples deliberately include extremes and
are not an unbiased estimate of gameplay performance. The models did not play
the recorded moves; these are historical public games.

- **l6hzmtjm, White, ply 46 (seed 2002 deterioration).** h7 contains a hidden
  pawn last seen privately at ply 33. Its frequency is 50/64 in raw samples and
  2/64 in budget samples. The budget model also assigns a bishop to now-empty
  c8 in 49/64 samples; c8 was last seen holding a bishop at ply 25. The recorded
  action is f2f5, not a recommendation from either model.
- **qrgnzag5, White, ply 24 (seed 2001 deterioration).** h8 is actually empty
  but empty in only 3/64 budget samples versus 42/64 raw samples. The budget
  h7 pawn frequency also falls to 19/64 versus 41/64. These squares had not
  previously been observed, unlike the h7 case above.
- **vw48ahjx, Black, ply 29 (seed 2001 improvement).** Correct hidden f1 bishop
  and h1 rook frequencies rise from 3/64 and 5/64 to 53/64 and 38/64.
- **vomalvh5, Black, ply 25 (seed 2002 improvement).** The hidden h1 rook rises
  from 4/64 to 36/64. The now-empty c3, last seen holding a knight at ply 20,
  is much better represented by the budget samples.
- **mxaapmsv, Black, ply 43 (hash control for both seeds).** Both budget models
  reduce stale pawn mass at now-empty g2, last observed with a pawn at ply 18,
  and improve the hidden bishop on e3. Both still assign substantial probability
  to wrong hidden contents elsewhere. The control improved; it is not a claim
  that every non-extreme context improves.

Full coordinates, private observations, public replay links, last-seen evidence,
and the eight largest square differences per case are saved in
`results/local-belief-error-decomposition-2026-11-13-v1/cases.json`.
Black coordinates were converted back from the canonical rank reflection;
the displayed truths were checked against the replay only after predictions.

## Fixed-prefix replay identifies hard exclusions

A second separately registered diagnostic replayed those six cases with both
paired epoch-24 models, using their original 64 sampled prefixes. It did not
draw new tokens or change weights. All conditional probabilities and masks were
saved before opening the scoring target arrays. The annotated case identities
were already known, so this is explicitly explanatory, not blind evaluation.

The full-sequence and one-square-at-a-time logit paths agreed within
0.000003934. Independently implemented NumPy and Torch masks agreed on all
49,152 square-prefix checks across 768 sampled prefixes. All 119 input hashes
passed; measured execution after imports was 0.48 seconds. No original
selection rule or score was replaced.

In l6hzmtjm, the true h7 pawn is excluded in **62/64 budget prefixes**. Every
one of these exclusions comes from the additional typed-inventory completion
constraints; the total-unit/king/visibility constraints alone admit the pawn.
On the two prefixes where it remains possible, its mean conditional probability
is **99.875%**. By comparison, the raw model excludes it on 1/64 prefixes and
assigns about 80% when admitted. The budget g7 pawn is also excluded by the
typed constraints on 45/64 prefixes.

This is a concrete mechanism: earlier sampled choices leave a feasible complete
board but prevent the correct later piece. It is not a numerical disagreement
between mask implementations, and the earlier choices need not match reality.
It does not establish how much of the full development deficit this mechanism
causes. Unmasked neural softmax values are not calibrated probabilities when
training excludes those choices; they should not be interpreted as an alternate
qualified prediction.

The same machinery can help. In vw48ahjx, raw's earlier choices exclude the
correct h1 rook on 59/64 prefixes, versus 26/64 for budget. In qrgnzag5, the
wrong h8 occupancy is forced by the total-unit completion requirement in 61/64
budget prefixes, rather than by an extra typed restriction. c8 in l6hzmtjm
shows a different failure: empty is permitted in every budget prefix, but its
mean conditional probability is only 18.9%. Therefore hard constraints are
neither the sole problem nor something to remove.

## Next bounded hypothesis

Investigate a decoder trained to use **both forward and reverse square order**,
with a declared mixture at inference, while preserving the same physical
coordinates, private features, inventory constraints and total proposal count.
This would test whether dependence on one generation direction creates avoidable
late-placement errors. It is not a claim that reversing order on existing
weights is valid or that constraints should be relaxed. Direction and geometry
remain related; improvements require a controlled fit and unseen-family tests.

First qualify order-aware constraints and teacher/sampling arithmetic against
the existing forward path, independent inventory checks and exhaustive small
fixtures. Any later study must fix training budget, inference mixture, paired
seeds, CPU budget and selection gates before fitting. Existing failing models,
consumed development families and submission stay unchanged. No new model fit,
game, default, upload or automation restart occurred in these diagnostics.

Protocols:

- `benchmarks/plans/local-belief-error-decomposition-2026-11-13-v1.json`.
- `benchmarks/plans/local-prefix-case-review-2026-11-13-v1.json`.

Each matching result directory retains the protocol, provenance, complete scores,
case arrays and review. The top-five objective remains unachieved.

## Subsequent engineering attempt

The first order-aware constraint prototype failed qualification before its
mechanical gate completed: `OrderedInventory.allowed` subtracts a boolean
Torch tensor, an unsupported operation. The V1 protocol and traceback remain
under `results/local-ordered-inventory-qualification-2026-11-13-v1`. No model was
trained, integrated or played. This failure does not change the two completed
diagnostics above. Any repair must use a separate qualification version; no
rerun or new learning study has been launched.
