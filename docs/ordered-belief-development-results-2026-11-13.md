# Two-order hidden-board model: completed development result

The two-order model failed the preregistered two-seed development gate. All six
fits, six evaluations and independent reviews completed without execution or
provenance failures. One seed passed every prediction check; the other did not.
Neither is selected for integration or games, and no submission bytes changed.

The supervisor exited at 17:58:21 UTC after 3,908 seconds. Its exact process was
verified absent at 19:16:34, then the closed outputs were fetched once. The local
archive review passed at 19:17:10: 2,577 local input hashes, one remote input
hash, 400 closed artifact hashes, and all 18 worker execution records. It
independently reconstructed the grouped split, matched training counts, fixed
final checkpoints and bootstrap/gate arithmetic.

## Results

All models received 24 epochs on the same 954 fit games. Development comprised
250 games from 98 disjoint families within the original training pool; 248 games
contributed to the reported comparisons. This is development evidence, not a
fresh generalization test. Lower Brier and log loss are better.

| Seed | Arm | Hidden-square Brier | Occupied-square Brier | Post-opening log loss | CPU p95 seconds |
| --- | --- | ---: | ---: | ---: | ---: |
| 2101133101 | Raw | 0.27153 | 0.83220 | 0.46685 | 0.178 |
| 2101133101 | Forward | 0.27264 | 0.83571 | 0.39158 | 0.236 |
| 2101133101 | Two-order mixture | 0.26569 | 0.82301 | 0.38660 | 0.437 |
| 2101133102 | Raw | 0.26768 | 0.82354 | 0.46213 | 0.183 |
| 2101133102 | Forward | 0.26409 | 0.81550 | 0.38578 | 0.236 |
| 2101133102 | Two-order mixture | 0.26310 | 0.82394 | 0.38477 | 0.442 |

For seed 3101, the mixture improved hidden-square Brier by 2.55% relative to
Forward, exceeding the 2% gate. Its absolute paired gain was 0.00695, with a
family-bootstrap 95% interval of [0.00498, 0.00895]. Calibration, likelihood,
inventory and latency requirements also passed.

For seed 3102, the relative improvement was only 0.38%. Its absolute gain was
0.00100, with interval [-0.00169, 0.00353]. Occupied-square Brier worsened versus
both controls; versus Forward the paired gain was -0.00845, with interval
[-0.01372, -0.00284]. Likelihood, inventory and latency checks passed, but that
does not override the failed location/calibration checks.

Both constrained arms produced zero invalid-inventory proposals. Latency includes
full private-prefix encoding, 64 proposals, density scoring and independent
observation/inventory checks. It is not the cost of scoring an already encoded
root batch and should not be compared directly with portable-root timing.

## What changed in our understanding

The mixture improved predictions on the later half of hidden squares in the
forward enumeration for both seeds, while worsening the earlier half. These
are square-order partitions, not early/late stages of a game. Thus changing
generation order did address part of the observed order effect, but redistributed
error rather than reliably improving occupied-piece predictions overall. This
is a measured mechanism, not evidence that a particular game would be saved.

The next registered study uses the simpler, previously frozen raw models only
to weight roots already supplied by the exact-belief machinery. It does not ask
them to generate inventory-valid or history-consistent boards. That is the
separate [root-weighting qualification](root-weighting-qualification-2026-11-13.md),
registered before these results were opened. It retains a uniform component,
all supplied roots and separate structure-only controls. No failed generation
gate is waived, no passing seed is cherry-picked, and no new model is fitted.

## Evidence

- Protocol: `benchmarks/plans/sketch5-ordered-development-2026-11-13-v2.json`.
- Completed study: `results/sketch5-ordered-development-2026-11-13-v2`.
- Closure receipt: `results/ordered-development-final-status-20261113-v2.json`.
- Independent audit: `results/local-ordered-development-review-2026-11-13-v1/review.json`.
- The [design and preparation failures](ordered-belief-development-2026-11-13.md)
  remain preserved. No rerolls, default changes, arena uploads or automatic
  confirmation follow this result.
