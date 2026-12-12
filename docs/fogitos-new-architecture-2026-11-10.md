# A new learning architecture for Fogitos

**Current direction, November 11:** the historical sections below record the
initial RL design and its successive pilots. The completed Mac historical-Misty
test scored **0/24**, and the CPU opponent-pool study failed its generalization
gate. These results do not rule out RL, but targeted Misty variants are now the
main track under the user's renewed authorization. The 72-game Linux issue
cohort stopped at host admission after 38 clean games; its qualified continuation
awaits acceptable load. The Mac sampler finished at 8.5/24 and did not advance. No new
end-to-end RL training is being launched. See [current status](research-status.md).

A learned-component design is recorded separately in
`benchmarks/plans/sketch5-private-move-prior-design-2026-11-11-v1.json`.
Its isolated model/exporter/trainer/scorer are implemented, with a frozen
184-game inventory. Both fixed seeds completed fitting and passed independently
audited held-out prediction: about 15% lower log loss than the native heuristic.
CPU latency remains unqualified. An isolated observation forecaster and an
observation-updated mixture passed synthetic checks; neither has historical
transfer or playing-strength evidence. See [the current learned-component report](private-move-prior-2026-11-11.md).
The aim is to learn a current-private-view opponent action
distribution, test both quiet and capture prediction, then separately qualify
any use inside Misty. It does not create an opponent recurrent state from a
sampled board or replace the search policy. Historical models remain preserved.

The user redirected work on November10 toward a different core architecture,
including Misty's missing ideas, Deep CFR and RL self-play. Further arena
postmortems and new patch-only screens are no longer the priority. The already
running V3 safety job may finish unchanged; no A/B/AB strength cohort will
automatically follow it. Frozen historical bots remain evaluation checkpoints.

The preferred first experiment is a standalone private-history policy/value
learner trained by self-play. A learned belief generator and decision-time
search are later, separately measured additions. This is a research choice,
not evidence that the architecture will reach the leaderboard target.

The first pilot completed both seeds and passed its held-out learning gate.
After 502,840 total decisions, the final policies scored 64/64 and 63/64 against
uniform legal moves, and 42/64 and 47/64 against the visible-capture rule bot.
All 512 evaluation games and 16,256 training games passed independent replay
audits. These are unclocked diagnostic results, not historical-bot or arena
strength. The preselected first checkpoint passed CPU/protocol safety
qualification. Its historical Adaptive screen stopped after one clean neural
loss and a frozen-opponent startup failure; no valid 24-game result exists.
The controlled [opponent-pool continuation](selfplay-opponent-pool-2026-11-10.md)
stopped at its wall guard after 972,673 new learner decisions; all complete games passed audit, but the comparison is incomplete. A fresh staged comparison awaits an idle GPU. Separate CPU diagnostics have now passed: the 48-case memory probe and a fresh 384-game check of the completed current-only continuation. That checkpoint scored 87/128 against its warm start and 52/64 against capture rules, versus 38/64 for the warm start. These remain one-seed, unclocked diagnostics. See [new evidence](selfplay-memory-and-continuation-2026-11-11.md), [budget review](selfplay-league-budget-review-2026-11-11.md) and [initial results](selfplay-pilot-results-2026-11-10.md).

## Evidence informing the choice

Ataraxos combines self-play policy/value learning, a separately trained belief
model and a regularized decision-time update using simulated continuations.
Its published Stratego training required16 H100s for a week plus4 H100s for
four days of belief training. We can borrow the design, but cannot infer that
a short Sketch5 run reproduces that strength. Its public code uses a specialized
CUDA Stratego simulator, which cannot directly simulate Fog of War chess.
[Paper, methods and supplement](https://arxiv.org/html/2511.07312v2),
[author repository](https://github.com/AtaraxosAI/stratego).

Deep CFR learns regret and average-policy approximations. Its original external
sampling traversal enumerates every action at the traversing player's decisions.
That is expensive across long chess games. Truncating those traversals needs a
justified continuation-value scheme; it is not automatically faithful Deep CFR.
Keep it as a later algorithm comparison after a fast, verified simulator and
small-game regret-learning checks exist.
[Deep CFR, Algorithms1–2](https://proceedings.mlr.press/v97/brown19b.html).

A large2026 comparison found generic policy-gradient methods competitive with
specialized approaches on its tested imperfect-information games. This supports
measuring a PPO baseline; it neither proves PPO convergence in our implementation
nor predicts Fog of War strength.
[Rudolph et al.](https://arxiv.org/abs/2502.08938).

ReBeL's public-belief formulation is also not an immediate substitute: Fog of War
has enormous common-knowledge sets. Obscuro instead uses knowledge-limited search.
Its coherent tree retention, blueprint values and reach gifts are a substantial
alternative architecture track, not independent flags that can safely be enabled
together. An eventual integration must preserve information-set identity and
opponent private histories.
[ReBeL](https://papers.neurips.cc/paper_files/paper/2020/hash/c61f571dbd2fb949d3fe5ae1608dd48b-Abstract.html),
[Obscuro](https://arxiv.org/html/2506.01242v2),
[Misty issue11](https://github.com/brianhliou/misty/issues/11).

## First implementation

1. A clean batched simulator exposes only each player's observation sequence,
   own moves and privately derivable legal actions to the actor. It reproduces
   the arena's king-capturable terminal rule, castling, fog en passant, promotion,
   repetition and fifty-move rules. First validate against the official referee;
   then optimize the measured bottleneck in native code if needed.
2. A small spatial encoder plus recurrent memory produces a masked move policy
   and a value from that player's history. Updating memory after both players'
   moves must reveal no opponent action beyond its observed consequences.
   A nonrecurrent last-sighting model is a later equal-budget ablation, not an
   assumption that recurrence must help.
3. Begin with synchronous on-policy self-play, both colors, no Stockfish and no
   incumbent opponent in the training loop. Keep reward tied to the game's
   outcome rather than incentivizing speculative attacks or raw material.
   Preserve the behavior policy, log probabilities and recurrent prefixes for
   every update. Do not treat artificial episode truncation as a game draw.
4. Use PPO with controlled update size and measured entropy as the transparent
   first baseline. It is not called R-NaD, MMD or Deep CFR. A faithful damped/MMD
   objective is the next learning-algorithm comparison, not a collection of
   loosely related regularizers labeled as a reproduction.
5. Freeze checkpoints on a fixed environment-step schedule. Test against held-out
   random/capture-rule styles and previous self-play snapshots, then against the
   historical bot population. Report individual matchups; self-play win rate
   against itself is uninformative. No model selection on the final test games.

There is no enumerated main belief in this first actor, so it cannot hit our
current controller's empty-board-list branch. It can still forget history,
misjudge hidden threats or fail to learn. Those are measurable model limitations.

## Belief and search phase

After the policy has demonstrated useful learning, train a separate conditional
generator on authentic private histories from complete self-play games. Use
grouped train/validation/test splits and evaluate likelihood, calibration,
diversity and compatibility with current observations and historical constraints.
Never label generated boards as the exact posterior just because they match the
latest observation.

The difficult Fog of War-specific requirement is **both players' private history**.
A sampled current board alone cannot initialize an opponent recurrent policy
consistently. Either generate compatible trajectories with both observation
histories, or explicitly test a sufficient-state approximation and disclose it.
Do not reset the opponent memory or give it the searching player's information.

Only after those gates, compare the frozen actor alone with policy-guided rollouts
and a regularized policy update under the same arena CPU/time limits. GPU training
is useful even though the submission must run on CPUs. A single own-history value
is not automatically a valid counterfactual blueprint for a KLUSS safety gadget.
[Update-equivalence framework](https://arxiv.org/abs/2304.13138).

## Compute and decision points

At20:36UTC Sketch5 had one idle RTX6000 Ada48GB; the other GPUs were occupied.
This is an availability snapshot, not a reservation. Begin the new feasibility
run on an available GPU with batched inference and CPU simulation workers;
measure8/16/32-worker scaling before choosing the allocation. Do not run it
alongside the current timed safety job or displace unrelated workloads.

First freeze simulator/privacy tests and measure transitions/sec and CPU-only
deployment latency. Then register a bounded training pilot with two independent
training seeds, explicit step/time budgets, fixed checkpoints, fresh evaluation
seeds and no retry-on-failure. Report learning curves and completed-game counts.
Scale training only when the pilot demonstrates signal and the system can
actually generate enough experience. No top-five promise from a few hours.

The previous attack learner is only historical evidence: its recorded training
used a fixed stronger opponent, not this self-play setup. Do not restart it or
reuse its stopped seed stream. Its losses do not settle the new hypothesis.

Status: the private stream, official-referee environment wrapper, recurrent
policy/value model, collector, per-player return computation and PPO objective
are implemented. Fifteen foundation contracts and twelve learning contracts
passed remotely. The two-seed pilot completed, and the separately registered
four-run opponent-pool V3 comparison is staged but awaiting a free GPU; no learned model is deployed.
See
[foundation implementation](../benchmarks/selfplay_foundation/README.md) and
[passed preflight](../benchmarks/plans/sketch5-selfplay-foundation-2026-11-10-v3.json).

The first preflight reuses the existing locked GPU worker profile, with eight
physical CPU cores and a single GPU. It measures 1/2/4/8 simulator workers;
larger 16/32-worker allocations remain future resource configurations requiring
their own implementation and measurement. There is no claim that all available
GPUs will help this initial CPU-simulator bottleneck.

## First execution

The corrected foundation V3 passed on Sketch5: 15 contracts, strict CPU/GPU
agreement, fixed-work simulator reproducibility and measured throughput. The
separate [two-seed pilot](../benchmarks/plans/sketch5-selfplay-pilot-2026-11-10-v1.json)
was frozen and dispatched, with training-data/wire contracts first, up to
250,000 moves per seed and 512 fixed initial/final rule-opponent games. These
are unclocked learning diagnostics. Both learning gates passed, but no historical
population or arena strength improvement is established.

## A possible next learning comparison

The current learner sees only its current behavior policy as an opponent. If
its apparent self-play progress transfers poorly, a bounded next comparison
could mix current opponents with frozen earlier neural checkpoints. This is a
testable inference about our setup, not an observed forgetting diagnosis.
The [Minimax Exploiter paper](https://aamas.csc.liv.ac.uk/Proceedings/aamas2024/pdfs/p114.pdf)
describes competitive pools of main, historical and specialist agents and tests
an exploiter reward based on the opponent's estimates. We are considering the
opponent-pool mechanism only; its value-based reward requires assumptions we
have not validated for distinct private recurrent histories.

Any comparison must keep starting weights, learner-decision allocation, model,
reward and update settings fixed, log total simulation/optimizer cost, and train
only the current policy's trajectories when the opponent is a frozen snapshot.
Opponent memory must follow its own complete private observations. New held-out
seeds and the unchanged historical checkpoint population would test transfer.
The pool collector subsequently passed eight contracts and 128 simulation games.
The equal-decision two-warm-start comparison is now running under its separate
V2 protocol. Its predecessor failed before optimization on a passive tuple/list
audit mismatch; that failure and all inputs are preserved. The corrected study
passed five audit contracts, and its first control is training. See the
[study record](selfplay-opponent-pool-2026-11-10.md).

## Diagnosing recurrent memory and action sampling

A separate read-only probe is prepared, not executed. It compares each original
final policy on 48 predetermined existing private-history games using full
recurrent context or the last 1/4/16 observations. Legal actions and the current
privately derived features remain identical. These are context ablations, not
agents that know nothing from history: castling rights and the latest own move
remain encoded.

The probe saves full move distributions, checks that full-context output matches
the recorded policy, and computes actual-board king-danger labels only after
inference. This will separate history-sensitive choices, high-probability
errors and dangerous low-probability action samples. It cannot establish that
memory is useful, that greedy deployment is stronger, or that the actual board
represents the bot's posterior. The running training protocol is unchanged.
