# Recurrent self-play with historical opponents

The user redirected research toward a new architecture. This study develops the
independent private-history neural policy; it does not patch Misty or Adaptive.
The initial recurrent PPO pilot learned to beat simple rule opponents but lost
its one clean historical-bot game. The second screen attempt failed when frozen
Adaptive exited during Stockfish startup, before the neural process started.
Both attempts are preserved; there is no valid 24-game strength result.

Current status (November 11): V2 stopped at its run-time guard after the first
control completed and the first historical arm reached 471,443/500,000 decisions.
All 37,824 complete games passed independent audit. No final comparison ran.
The unchanged hypothesis now has a fresh, separately staged V3 protocol awaiting
idle compute. See [failure review and scheduling correction](selfplay-league-budget-review-2026-11-11.md).
The following sections preserve V1/V2 design and historical observations.

## Mechanism preflight

The separate collector keeps a recurrent memory for each player, updates it on
every private observation and records only the designated learner's decisions
for optimization. The opponent's identity and board truth never enter the
actor or critic. Frozen opponents receive their own private histories and have
independent action RNGs. Every allocated game must terminate before training;
cutoffs preserve evidence and fail the batch rather than inventing draws.

The registered preflight passed all eight contracts and 128 complete simulations.
Tests covered independent reconstruction of private histories and opponent
actions, frozen weights, learner-only updates, current-versus-identical-snapshot
equivalence, separate memories, allocation and cutoff behavior. A subsequent
passive audit verified all 2,338 learner decisions and their private history
hashes without invoking a model. Maximum CPU behavior log-probability mismatch
was 2.39e-6, below the registered 3e-4 limit.

The 64-game collections took 2.36 and 1.98 seconds. The diagnostic PPO update
took 1.40 seconds and applied 12 minibatches before its existing KL stop. This
is a data-path result and a short throughput measurement, not a demonstrated
strength gain or a reliable estimate for sustained training. No playing
checkpoint was exported by the preflight.

## Controlled training comparison

V1 stopped before its first optimizer update. All 64 collected games replayed
correctly after saving, but the passive audit compared a normalized list to
the referee's live tuple. JSON-only fixtures had hidden that representation
mistake. All 45 original source/plan inputs and the failed evidence are archived.
V2 accepts both representations, adds a live-tuple regression contract and
uses entirely fresh training/evaluation seeds. No model, collector, reward or
optimizer setting changed. V1 exported no playing checkpoint.

V2 launched once as PID 3268719 and passed all five audit contracts. At the
23:13 UTC snapshot, its first control had completed five updates, 320 games
and 6,641 learner decisions. Independent passive review verified all 45 pins
and every closed batch's private histories, seed allocation and model/update
ledger. The remaining training arms and held-out evaluations are pending.

The new hypothesis is that historical opponents reduce narrow coadaptation
relative to spending the same learner-decision budget on current-only self-play.
This is inspired by historical-opponent sampling in
[OpenAI Five Appendix N](https://arxiv.org/html/1912.06680v1), but does not claim
to reproduce its full league, adaptive sampling or training recipe.

| Setting | Current-only control | Historical-opponent candidate |
| --- | --- | --- |
| Warm starts | Both original final seeds | Same two final seeds |
| New learner decisions | 500,000 per run, full-batch overshoot reported | Same |
| Games per complete batch | 64 | 64 |
| Current opponent games | 64 | 48 |
| Historical opponent games | 0 | 16 |
| Model and PPO settings | Original recurrent model and recipe | Same |
| Optimizer | Adam reset; old optimizer state was not exported | Same |
| Trainable episodes | Designated learner only | Same |

Historical opponents are sampled uniformly from that seed's predetermined
25k/100k/250k checkpoints and new checkpoints added every 100k continuation
decisions. Both arms save the same scheduled checkpoints. Color assignment is
balanced by opponent; game seeds are unique within training and disjoint from
evaluation. Run order is control1, candidate1, candidate2, control2.

The four fixed final models receive 512 rule-opponent games, 256 direct
candidate-versus-control games and 256 comparisons against their own frozen
warm starts. This is 1,024 unclocked diagnostic games. Shared evaluation seeds
are deliberate matched comparisons; no held-out seed is used for training.
Intermediate checkpoints cannot be selected by evaluation score.

The exploratory signal gate requires at least 50% candidate points against
control in each training family, at least 55% across the two family rates,
and no rule-opponent regression larger than five percentage points in either
family. Report paired bootstrap intervals and each family separately; two
training seeds do not justify treating every game as an independent training
replication. Passing this gate only nominates the first family's fixed final
candidate for separately registered clocked qualification and historical
population tests. It does not authorize submission or a default change.

Resources are one registered GPU, eight physical CPU cores and their SMT
siblings, an 8 GiB framework GPU allocation cap, a 32 GiB process-tree RSS
watchdog and the existing source/compute/GPU locks. The outer limit is 24,000
seconds, with at most 90 minutes per training arm. A failed integrity/resource
gate stops the cohort without rerolls or selecting unequal-budget results.
These are batched unclocked simulations, not parallel timed strength games.

Evidence: [preflight protocol](../benchmarks/plans/sketch5-selfplay-league-preflight-2026-11-10-v1.json),
[independent preflight review](../results/selfplay-league-preflight-terminal-review-2026-11-10.json),
[corrected training/evaluation protocol](../benchmarks/plans/sketch5-selfplay-league-2026-11-10-v2.json),
[V1 failure review](../results/selfplay-league-v1-failure-review-2026-11-10.json),
[failed historical-screen review](../results/selfplay-adaptive-screen-terminal-review-2026-11-10.json).
