# Learned history guidance: development result

**Later qualification result:** the [frozen version-disjoint test](history-guidance-qualification-2026-11-13.md) completed 120 queries and failed both roles. Under three seconds no arm reconstructed a ply-48 position; priors completed fewer total queries than uniform. Longer fixed-work runs still exhausted in 30–32 of 40 late cases. Independent audits passed. The earlier development gain remains valid for those cases but does not qualify integration.

November 13, 2026. Both preregistered development gates passed. This is a
reconstruction/prediction result on previously used positions, **not held-out
qualification or a stronger playing checkpoint**. No production policy, default,
model training, release package or arena submission changed.

## Question and implementation

The [cross-game research design](cross-game-checkpoint-design-2026-11-13.md)
suggested preserving complete hidden histories and the private memories those
histories imply. We implemented two distinct uses of a frozen private-action
predictor on the qualified native replay backend:

- **Proposal:** guide sampling toward plausible enemy actions, but correct with
  target/proposal importance ratios so the target remains uniform legal play.
- **Opponent prior:** explicitly assume a smoothed learned enemy policy and
  target its posterior over histories compatible with our observations.

Each role used both locked historical Current model seeds, alongside one native
uniform control. The earlier models' action-prediction admission remains failed;
this is a separately gated use, not retroactive promotion. Own recorded moves are
interventions. The model receives only the hypothetical enemy's private prefix,
its own actions and a declared fixed 180-second clock feature. No true hidden
board, real enemy clock or future observation enters sampling.

The 50% learned/50% uniform blend is applied at each hidden move. Current already
contains 10% uniform smoothing, making the effective blend 45% softmax/55%
uniform. This preserves nonzero mathematical support but does not reserve half
the finite population for uniformly drawn whole histories. Complete replay-valid
paths are required before publication. The new methods are isolated in
`research/history_expert_prior.py`; the playing bot does not import them.

## Registered experiment and result

[Protocol](../benchmarks/plans/sketch5-history-guidance-2026-11-13-v1.json),
[raw gate](../results/sketch5-history-guidance-2026-11-13-v1/gate.json),
[closed audit](../results/local-history-guidance-review-2026-11-13-v1/review.json).

Thirty-six queries: 12 previously consumed private streams at plies 8, 16 and 24.
These are correlated development cases, not 36 independent games. Each arm uses
64 particles, the same within-query seed and cyclically rotated execution order.
Fixed-work comparisons allow 200,000 work units; wall comparisons allow three
seconds in resumable 50ms slices. Model loading is outside the query budget;
private feature reconstruction and model inference are inside it. No training.

| Equal-clock arm | Complete / 36 | Exhausted | Hidden-square Brier ↓ | Relative reduction | Mean query seconds | Actual endpoint present / 36 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Uniform control | 27 | 9 | 0.4949 | — | 1.076 | 7 |
| Proposal, seed 1 | 29 | 7 | 0.4623 | 6.58% | 1.305 | 7 |
| Proposal, seed 2 | 29 | 7 | 0.4612 | 6.80% | 1.306 | 5 |
| Opponent prior, seed 1 | 34 | 2 | 0.3025 | 38.88% | 1.457 | 13 |
| Opponent prior, seed 2 | 32 | 4 | 0.3588 | 27.49% | 1.437 | 12 |

No query remained unfinished at the wall deadline. Fixed-work and equal-clock
semantic outputs match exactly within each arm. The largest query took 2.875s;
the largest wall slice took 94.1ms. Both meet the original explicit overshoot
limits. This is a component budget, not a three-second addition authorized for
every deployed move.

The gate required both seeds of each role to complete at least as many queries
as control, reduce mean hidden-square Brier by at least 5%, and worsen neither
occupied- nor empty-square Brier. All four arms passed. Empty outputs receive a
declared uniform seven-category prediction in the metric and remain in the
denominator; this is not the playing bot's fallback behavior.

At ply 24, complete queries improved from 5/12 to 6/12 with either proposal arm,
and to 10/12 and 9/12 with the opponent priors. This does not establish survival
at genuinely late-game plies: the deepest query is only move 12.

## What the gains mean, and what they do not

The proposal result is mainly an availability gain. On each arm's subset where
both it and control completed, seed 1's Brier was 3.0% worse and seed 2's 1.5%
better. Those post-outcome subsets are descriptive, not a substitute gate.
Distinct path count averaged only 16.8/18.3 versus control's 24.4, counting empty
outputs. Guided sampling plus correction can increase weight concentration.

The modeled prior has a stronger signal: on the same-complete subsets its Brier
was 22.2%/16.6% lower. Mean distinct paths were 25.1/24.8, but some individual
outputs collapsed to one path. Better prediction here may reflect a useful
opponent assumption; it does not certify that assumption for unfamiliar arena
styles, calibration generally, or the reach weights needed by a resolving gadget.

Three concrete post-seal inspections:

1. `population-auxiliary-101220003-black-ply24`: all four guided arms exhausted
   at ply 17, the observation after White's `Nc3xd5`, while uniform control
   completed with 46 distinct histories. Immediately preceding effective sample
   sizes could be large despite missing the support needed by the next
   observation. An ESS threshold alone would not certify coverage. We do not
   infer from this that the knight move's network score alone caused exhaustion.
2. `population-misty-resolve-101220103-white-ply24`: the first prior completed
   and represented the true endpoint after a forcing capture sequence; the
   control and both proposal arms exhausted at ply 16. However, the successful
   output contained just one distinct history, and the second prior exhausted
   at ply 18. This is a useful case, not robust proof from one seed.
3. `population-misty-idle-101220203-white-ply24`: every arm exhausted at ply 24,
   after `Qd7c7`. Guidance did not solve missing support in this sequence.

The full-board truth was used only after all workers exited and all private
exports were sealed. It was used for diagnostics, never for action proposals.

## Validation and provenance

The original Linux independent auditor reconstructed model features separately,
replayed both private streams, and recomputed each published path's target and
proposal probability. Forty regression combinations covered two models, both
targets, with/without resampling and five fixtures including castling and en
passant. Default-off intermediate parity, exact resumption, no-resampling
importance weights, hidden-input redaction and cache invariance all passed.

A separately registered local closed-artifact review checked 572 hashes,
replayed 19,328 published path records, and independently recomputed endpoint
metrics and gate arithmetic. It did not execute the Linux native library or
rerun neural inference on a different platform. All checks passed. Repeated
particle/path records are not independent samples or games.

Sketch5 used 16 pinned CPU workers on CPUs 48–63, one Torch/BLAS thread each,
no GPU, a 64GiB aggregate RSS ceiling, source/compute locks and a one-hour hard
watchdog. The entire study completed in 149.2s. Supervisor 2726457 is terminal
and verified absent; completion was at 22:12:32 UTC. There were no integrity,
infrastructure or elapsed failures, and zero playing games. Sources, model
weights, binary, inputs and all output records are pinned and preserved.

## Next decision

Freeze these components. Before playing integration, register a genuinely
untouched grouped qualification set spanning other opponent versions and later
plies; retain both model seeds and the uniform control. Include all empty outputs
and keep occupied/empty metrics separate. No new protocol or job is launched by
this report, and fresh RNG alone would not make these old streams held out.

If that succeeds, use the histories to initialize **private-policy rollouts**:
candidate moves are simulated while each hypothetical actor receives only its
own reconstructed information. Compare a frozen base policy with a bounded,
regularized rollout adjustment under the same turn clock. The critic must be
trained for those continuation policies. Qualify that interface before safety
games and a complete 24-game screen against the frozen checkpoint.

Suffix rejuvenation is a separate candidate for the observed diversity failures;
it must preserve the declared probability target and replay compatibility.
Do not add it untested to the successful prior arms or claim that this study
already supplies a new submission. The existing checkpoint remains unchanged.
