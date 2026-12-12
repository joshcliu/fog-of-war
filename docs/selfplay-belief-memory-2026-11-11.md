# Private-history hidden-square prediction

This is a separate new-architecture experiment supporting eventual neural search.
It does not modify the playing policy, current Sketch5 training cohort, frozen
historical bots, or any submission. The user authorized local simulations while
Sketch5 is occupied; the present probe runs on local CPU under the compute lock.

## Question and motivation

Can learning a representation specifically for hidden information make useful
use of private history? The earlier danger head fit on frozen actor features
failed its predictive gate and remains excluded. This experiment changes the
question: train an independent spatial/recurrent model to predict hidden-square
occupancy, and compare it to the same model reset on every observation.

The completed danger probe's private-state analysis found 41 of 57 immediate
losses in its test data involved an attack already present but uncertified by the
current view. This is motivation, not evidence those attacks were recoverable
from history or that a new belief predictor will improve play.

Ataraxos learns hidden-information distributions from self-play and uses them
for decision-time simulations. Its belief model is an autoregressive transformer;
our small recurrent marginal predictor is a preliminary inference test, not a
reproduction or an operational substitute. Stratego often reveals where pieces
are while hiding types. Fog of War chess hides locations, moves, promotions and
opponent observations, so generating valid trajectories is a different problem.
[Primary methods](https://arxiv.org/html/2511.07312v2).

## Fixed experiment

Protocol: `benchmarks/plans/local-selfplay-belief-memory-2026-11-11-v1.json`
SHA256 `3ec4fd016c3bd3701520f0115865df6cd38674c79052ea3d7b3cf43497601035`.
Runner: `benchmarks/selfplay_foundation/belief_probe.py`.
Output: `results/local-selfplay-belief-memory-2026-11-11-v1`.

The existing completed neural continuation and original warm start generate
1,536 complete fresh games. Half of opponents use the frozen continuation and
half the earlier policy. Both colors are balanced. Whole games are disjoint:
1,024 train, 256 validation, 256 test, seeds 80800001 through 80801536.
No incomplete or current-cohort checkpoint is used. Actor weights never update.

The predictor receives exactly the actor's private features at every ply,
including own moves and privately tracked castling rights. Those retained
features are also present in the reset control, so it is not a history-free
player in every possible sense. Referee boards provide target labels only after
policy collection. Classes are empty plus six enemy piece types on each hidden
square. Visible squares never contribute to the objective. Promotions are
represented by actual resulting types, without supplying identity lineage.

A two-layer 16-channel CNN, 64-unit GRU and per-square decoder train for eight
fixed epochs with Adam at 0.0003, eight games per minibatch and gradient cap one.
Recurrent and reset models start from identical parameters and receive the same
game order. Loss is averaged across hidden squares, then decisions, then games.
Fully visible decisions contribute no target. The positional frequency comparator
uses training labels only with 0.001 pseudocount per square/class.

Both validation and test must show at least 5% lower hidden-square log loss than
reset and positional-prior comparators, at least 2% lower Brier score than reset,
and at least 2% lower log loss on recently hidden squares than reset. Each split
needs at least 100 occupied hidden targets and 100 recent hidden targets. Recent
means an enemy appeared on that square within four previous private events;
it does not mean the model knows the same piece's current identity or location.
All metrics are averaged per game. No validation checkpoint selection, retries,
hyperparameter changes or post-hoc gate relaxation are permitted.

## Implementation checks and limits

Ten local contracts passed before registration: causal prefix invariance,
reset-control isolation, separate game memory, padded-sequence behavior,
masking/weighting, fully visible decisions, analytic categorical metrics,
canonical target labels for both colors, and authentic complete-game replay and
gradient propagation. The study repeats these contracts before collecting data.
An early preparation check searched an unnecessarily broad seed interval and
found an unrelated historical seed; no protocol or job existed then. The exact
allocated game/RNG seed sets were subsequently checked and found unused before
registration. No study data or failed attempt was rerolled.

This is a single-initialization, same-policy-distribution prediction probe.
A pass would support further structured belief research, not stronger play.
Independent square marginals cannot directly generate legal joint boards: they
can violate piece counts, king uniqueness, movement, historical observations
and castling/en-passant constraints. A current board alone also cannot initialize
an opponent recurrent policy's hidden history. Those requirements remain before
an information-aware planner could be evaluated on fresh games.

The independent terminal reviewer will replay private behavior and targets,
recompute final predictions, categorical scores and the training-only prior,
and verify source/runtime/model hashes. It does not retrain the optimizer.
No learned component is connected to a playing bot by this experiment.

## Completed result: prediction gate failed

All 1,536 games completed. The models trained on 23,113 learner decisions;
validation/test contained 5,397/5,998 decisions. Each model has 99,799 parameters
and received 1,024 Adam updates. Total local wall time was 144.5 seconds and peak
parent RSS was 765,526,016 bytes. Ten preflight contracts passed. No protocol,
model settings or held-out seeds changed during execution.

| Held-out metric | Validation | Test | Required |
| --- | ---: | ---: | ---: |
| Relative NLL reduction vs reset | 4.71% | 4.51% | at least 5% |
| Relative NLL reduction vs position prior | 7.02% | 7.69% | at least 5% |
| Relative Brier reduction vs reset | 4.72% | 4.44% | at least 2% |
| Recent-hidden NLL reduction vs reset | -0.17% | 0.72% | at least 2% |

Both full gates failed. The recurrent model learned some predictive structure,
but the evidence does not establish useful tracking of recently hidden pieces.
Training loss was still declining at the fixed final epoch; this small experiment
does not establish an architectural ceiling. We did not extend epochs or retune
against these held-out games. The failed frozen-danger head and current failed
belief probe answer different hypotheses and remain separate negative results.

The [independent terminal review](../results/selfplay-belief-memory-terminal-review-2026-11-11.json)
passed: 25 source/input pins, all 1,536 complete private streams and behavior
probabilities, 1,086,125 hidden-square targets, both final models, all stored
predictions and independently recomputed losses/prior. Maximum prediction
reproduction error was zero. This audit does not retrain the optimizer or make
a failed scientific gate pass. The local supervisor exited zero and both recorded
process IDs were absent afterward; no job is being resumed.

### Where it failed

A [post-hoc diagnosis](../results/selfplay-belief-memory-failure-analysis-2026-11-11.json)
used stored probabilities only. In the test split the recurrent model's
class-conditional empty-square log loss was 0.265 versus reset's 0.298, while its
pawn log loss was worse (0.794 versus 0.775). Its queen and knight predictions
were somewhat better than reset but worse than the positional comparator. These
square-weighted diagnostic strata differ from the game-mean preregistered gate.

At 89 actual hidden fatal-attacker locations in test-game losses, the model
assigned a mean 1.42% probability to the actual piece type; reset gave 1.35% and
the positional prior 2.31%. This selected loss subset is not a calibration sample
or a claim that those locations were inferable from private information.

The first recently seen hidden-attacker test example is seed **80801284, Black,
ply 29**. A white queen was visible on b3 one ply before the decision and moved
unseen to e6, attacking Black's king on e8. Black played `g7c3`. The recurrent
predictor assigned queen-on-e6 probability **0.003763**, empty probability
**0.941755**, and ranked e6 24th among hidden squares for a queen. The association
of the earlier queen with the attacker uses referee truth only after the move;
the player did not see the hidden move. A queen move along that diagonal is a
plausible hypothesis, not proof it should receive high posterior probability.

No search, playing policy, default or submission uses these belief checkpoints.

The subsequent [explicit-sighting ablation](selfplay-sighting-belief-2026-11-11.md)
was registered and launched separately on fresh complete-game splits. Both arms
there retain recurrence; only the extra last-sighting inputs differ. It does not
extend training or retune these failed checkpoints.

## Next bounded hypothesis

The next design question is whether an explicit spatial record of each square's
last observed contents and observation age helps a learned predictor retain
recent sightings. Such records must be treated as stale evidence, never a board
known to be currently true. A matched ablation would add these private-derived
features versus zero-filled control channels, keep parameters/data/update counts
fixed, and use fresh whole-game splits. Movement-reach features and a joint
trajectory generator would be later separate additions; they are not silently
combined with that ablation. No successor is registered or launched yet.

The main Sketch5 self-play comparison proceeds unchanged. Its eventual historical
opponent evaluation, rather than these predictive probes, must establish whether
the new architecture improves actual playing strength.
