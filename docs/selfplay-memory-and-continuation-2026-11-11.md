# Private memory and continued self-play checks

The standalone recurrent policy remains the active research direction. No old
Misty/Obscuro candidate was modified. The registered GPU opponent-pool comparison
is queued because all GPUs are occupied; the following separate CPU diagnostics
used available Sketch5 resources with source/compute locks and frozen weights.

## Memory diagnostic

The original GPU probe never launched. Its CPU successor retained the exact
48 predetermined historical cases, two frozen pilot models, private histories,
context windows and 3e-4 numerical tolerance. Four remote contracts and all
718 decisions passed. Independent passive replay checked 46 pinned inputs,
every private-history digest, legal actions, probability distributions and
post-decision labels. Maximum discrepancy from recorded GPU behavior was
7.73e-7. No training or new games occurred.

Against the capture-rule opponent, replacing recurrent history with the latest
private event changed the preferred action in game-mean 2.30% and 1.06% of
positions for the two original models. Mean distribution total variation was
0.0268 and 0.0340. Four- and sixteen-event windows changed less. These are
off-distribution context interventions, not proof that memory is unnecessary:
the latest features still retain own castling rights, latest own move and the
privately derived legal-action set.

In all nine sampled terminal losses, the full-history preferred action was also
unsafe on the actual board. Seven selected that preferred action. Greedy choice
therefore would not save those final positions; this is not a full-game test of
a greedy policy. Referee danger labels were computed after fixed policy outputs
and never entered the actor. Unknown threats need not be inferable privately.

Evidence: [CPU protocol](../benchmarks/plans/sketch5-selfplay-memory-cpu-2026-11-11-v1.json),
[independent audit](../results/selfplay-memory-cpu-terminal-review-2026-11-11.json).

## Completed continuation checkpoint

The earlier V2 cohort failed its whole-study time budget, but its first
current-only control completed all 501,230 new learner decisions. The historical
opponent arm did not complete and is excluded. A separately preregistered CPU
diagnostic compared only the completed control and its original warm start on
fresh seeds. No weights or inference settings changed.

| Frozen model | Uniform legal | Visible-capture rules |
|---|---:|---:|
| Original first pilot final | 63/64 | 38/64 |
| Completed current-only continuation | 64/64 | 52/64 |

The continuation scored **87/128 (67.97%)** directly against the warm start:
38/64 as White and 49/64 as Black. Both the recorded 10,000-resample interval
and an independent exact empirical paired-resampling calculation give
**[60.16%, 75.78%]**. All 384 allocated games reached natural terminal results;
49 pinned inputs and 6,730 private decisions passed the independent audit.
The CPU diagnostic took 18.94 seconds. It has no game clocks and uses one
training seed; this establishes neither arena readiness nor historical-population
strength, and does not answer current-only versus historical-mixture training.

## Gameplay evidence

Against capture rules, the warm start had 26 losses, seven with a terminal
attack certified from its own visible information. The continuation had twelve
losses, one with such an attack. Their trajectories differ, so these counts
do not isolate a causal mechanism. The continuation also played longer games:
median 45.5 versus 34.5 plies against capture rules. Longer play alone is not
a strength metric.

Fresh game 79210101, continuation as Black, ended at 36 plies after `a8e8`,
selected with probability 0.721. The final attack was not certified by the
current private view, although several alternatives survive on the actual
board. The same seed as White lasted 81 plies and ended after `h4g5` with
probability 0.387; its remaining king and bishop still failed to handle a
hidden attack. These alternatives are post-decision observations, not claims
that the bot could know which move was safe across all hidden worlds.

Against the earlier neural model, fifteen of the continuation's 41 losses
ended with privately certifiable danger. Thus basic tactical errors remain
even though its overall score improved. The audit retains first-by-seed losses
and representative wins, private observations, chosen probabilities and actual
attack/escape labels for each comparison.

Evidence: [384-game protocol](../benchmarks/plans/sketch5-selfplay-control-check-2026-11-11-v1.json),
[independent audit and positions](../results/selfplay-control-check-terminal-review-2026-11-11.json).

## Next checks

The separate CPU qualification passed: eight complete games, 118 private
decisions, 59 input pins and zero forfeits/protocol/clock failures. The score was
7/8 against uniform legal moves, including one clean loss. Maximum charged
move time was 6.46ms and sampled process-tree RSS was 461,410,304 bytes. CPU
batch-versus-stream probability/value errors stayed below 9.03e-7/1.20e-7.
This qualifies the training runtime on CPU, not the arena dependency versions
or gVisor sandbox.
[Independent qualification audit](../results/selfplay-continued-wire-terminal-review-2026-11-11.json).

A fresh 24-game screen against the immutable Fogitos v5 release package is
registered with seeds 79510001–79510012 in both colors, 180+2 clocks, sequential
games, two pinned physical cores/four hardware threads and the established
host-pressure admission rule. All 1,096 package payload files are checked;
neither model nor opponent is modified. Advancement requires at least 15/24
points with zero failures on either side and clean audits. No automatic
confirmation or upload follows. Read coordinator and live status before dispatch:
[screen protocol](../benchmarks/plans/sketch5-selfplay-frozen-release-screen-2026-11-11-v2.json).

V1 preserved a preflight failure with zero games: its local-only release audit
was under a server-owned results path deliberately excluded from upload. V2
copies that byte-identical audit into the client-input namespace and changes
only protocol/output IDs and unused seed allocation. It passed the 1,096-file
package and runtime checks, then waited because Sketch5 CPU load rose sharply.
The registered bounded host-admission guard controls whether a game may start.
Neither source-staging failure nor resource waiting is a bot performance result.
[Failure review](../results/selfplay-frozen-release-screen-v1-failure-review-2026-11-11.json).

V2 subsequently exhausted its readiness wait and stopped **before any game**.
The last sample had load1 438.48 and CPU pressure 49.43%, with about 1–3% idle
time on assigned logical CPUs. All 66 local pins and saved protocol/runtime
evidence passed passive review; this review does not turn a failed admission
into a successful strength study. A future screen needs actual resource
availability and a fresh registered protocol, not a V1/V2 restart.
[Admission review](../results/selfplay-frozen-release-screen-v2-admission-review-2026-11-11.json).

Neither the diagnostic nor qualification promotes a default. The four-run V3 training
comparison keeps its original models, budgets, fresh seeds and selection rule.
The failed V2 historical arm and earlier Adaptive startup failure stay preserved.

One later architectural question is whether sharing the actor and critic's
recurrent representation impairs memory learning. Ni et al. found this design
choice mattered in their POMDP ablations; that is motivation for a separate
experiment, not evidence of the same cause here. No such change is combined
with the pending opponent-pool comparison.
[Primary paper](https://arxiv.org/html/2110.05038v3).
