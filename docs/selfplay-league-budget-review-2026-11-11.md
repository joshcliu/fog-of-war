# Opponent-pool continuation: incomplete budget, preserved evidence

The standalone private-history learner remains the research focus. The V2
comparison stopped cleanly at 01:26 UTC on November 11 when the first
historical-opponent arm crossed its run-time admission boundary. It did not
reach the fixed training budget. This is a resource failure, not evidence
for or against the historical-opponent hypothesis.

| Arm | Complete games | New learner decisions | Updates | Elapsed |
| --- | ---: | ---: | ---: | ---: |
| First current-only control | 20,096 | 501,230 | 314 | 48.5 min |
| First historical-opponent mixture, incomplete | 17,728 | 471,443 | 277 | 85.2 min |
| Second family's two arms | 0 | 0 | 0 | Not started |

All 591 closed batches passed independent private-history, seed, opponent,
behavior/update-chain and finite-metric audits. All 45 inputs and exported
checkpoint hashes match. There were no unfinished batches. The collector took
945.6 seconds for control and 2,425.7 seconds for the historical-opponent arm;
optimization took 1,451.0 and 2,177.8 seconds respectively. Variable host
contention, distinct opponent batching and changing games can contribute to
runtime; these records do not isolate their causal contributions.

The guard is `5400 - 300 = 5100` seconds, checked before allocating a new batch.
The last completed batch left the arm at 5,110.25 seconds. The remaining 28,557
learner decisions and both second-family runs were not attempted. No held-out
evaluation or strength screen ran. Do not compare these unequal-budget models
or resume the failed seed stream. The complete control is a preserved research
checkpoint, not a selected winner. The partial arm's latest exported checkpoint
is at 400,909 decisions; its subsequent training records remain preserved.

The first loss by seed in the last control batch (77120032 White) ignored an
unseen rook on e4 with Nh3-g5, chosen with probability about 0.699. The equivalent
predetermined historical-arm example (77217665 Black) selected f5-f4 with
probability about 0.746 while a visible white pawn on f7 threatened Ke8.
These are actual recorded failures, not proof that a memory reset or greedy
play would improve performance. Both hidden-threat mistakes and high-confidence
visible-threat mistakes remain. Referee escape alternatives are post-decision
evidence and need not be safe across the player's unknown worlds.

## Scheduling correction and next work

The old cohort's 24,000-second outer bound also exceeded the GPU supervisor's
21,600-second hard bound. That did not cause this stop, but would make a longer
combined run unreliable. V3 preserves the model, collector, optimizer, opponent
mixture, 500k-per-arm decision target and final evaluation rule. It allocates
entirely fresh seeds and separates the four independent training arms and final
evaluation into five ordered jobs. Each training job gets 12,000 run seconds,
12,600 stage seconds and a 13,200-second outer cap. It releases all compute
locks between stages. Failed stages cannot resume, predecessor budgets and
checkpoint hashes must pass, and all four finals are required for evaluation.
Six local metadata-only contracts passed under the compute lock; the full
11-contract remote audit suite still runs before training. No model/engine
compute occurred locally in this check.

The prepared read-only memory diagnostic is now registered: 48 predetermined
original diagnostic games, both original final models, full recurrent history
versus the last 1/4/16 observations. It records complete action distributions
and separates actual-board danger labels from all actor inputs. This measures
context dependence, not beneficial memory or game strength. No model changes
or new games are part of the diagnostic.

Both studies' inputs were staged under the idle source lock; 45 transferred
files were verified. Neither new study has been dispatched. At 04:17 UTC all four GPUs were occupied
and host one-minute load was about 259. Wait for the registered GPU to be idle;
V3 also requires load at most 128 at each stage's admission. No unrelated job
will be displaced. The existing Sketch5 connection is working.

Evidence: [terminal review](../results/selfplay-league-v2-terminal-review-2026-11-11.json),
[complete training audit](../results/selfplay-league-v2-terminal-training-audit-2026-11-11.json),
[frozen inputs](../results/selfplay-league-v2-frozen-inputs-2026-11-11/manifest.json),
[staged V3 protocol](../benchmarks/plans/sketch5-selfplay-league-2026-11-11-v3.json),
[memory diagnostic protocol](../benchmarks/plans/sketch5-selfplay-memory-diagnostic-2026-11-10-v1.json).
