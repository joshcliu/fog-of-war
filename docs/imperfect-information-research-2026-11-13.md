# From imperfect-information research to a new Fogitos checkpoint

**Latest result:** [exact native history counting](history-count-development-2026-11-13.md) passed its acceleration gate:2.01×faster,28/120queries complete versus18/120expanded. It still lost to uniform57/120 and completed no late queries, so the inference gate failed. Independent audit passed; no playing checkpoint changed. The [research addendum](cross-game-actionable-addendum-2026-11-13.md) distinguishes the larger policy/belief/rollout design from narrower sampling experiments.

**Latest component result:** [learned short-window history scoring](history-surrogate-development-2026-11-13.md) is18–20×faster in the CPU batch check and reduces teacher prediction MSE56–60%, but both models missed the predeclared accuracy gate. No sampler test, games or checkpoint change. Independent closed audit passed; the next design tests richer spatial candidate/context interactions.

**November 13 follow-up:** the [fixed-lag smoothing experiment](history-bridge-development-2026-11-13.md) passed exact mechanics but failed its development gate: 16/120 complete queries under three seconds versus 60/120 for uniform control. All 120 cases were recovered and independently audited after a reporting-only runner failure, with no reruns. No playing checkpoint changed.


**Later qualification result:** the [frozen version-disjoint test](history-guidance-qualification-2026-11-13.md) completed 120 queries and failed both roles. Under three seconds no arm reconstructed a ply-48 position; priors completed fewer total queries than uniform. Longer fixed-work runs still exhausted in 30–32 of 40 late cases. Independent audits passed. The earlier development gain remains valid for those cases but does not qualify integration.

**November 13 follow-up:** the [learned history-guidance study](history-guidance-results-2026-11-13.md) is now implemented and complete. Both frozen model seeds passed the proposal and opponent-prior development gates; the modeled prior reduced hidden-square error by 27–39%. These are consumed development cases, not held-out qualification or playing strength. Independent audits passed; no submission change. Earlier descriptions of an unfinished prototype below are historical.

Research date: November 13, 2026. This extends the November 12
[continuation-value review](continuation-value-literature-2026-11-12.md), checked
against current primary papers, our closed experiments and implementation.
It is a design recommendation, not a launched protocol, model qualification or
claim that any proposed system reaches the top five. Strong empirical play is
distinct from mathematically solving an entire game.

The [implementation-oriented follow-up](cross-game-checkpoint-design-2026-11-13.md)
adds evidence from Reconnaissance Blind Chess, intermediate-start training and
trajectory rejuvenation. It separates learned proposal efficiency from changing
the assumed opponent, and specifies a path from those components to a bounded
private-rollout checkpoint. It registers no job or new strength claim.

**Implementation follow-up, November 13:** the history-sampling foundation is
now [implemented and audited](history-particles-foundation-2026-11-13.md).
The mechanics passed; uniform reconstruction remained too limited at later
queries. The broader learned architecture below is still a staged design.
Two [efficiency experiments](history-sampling-efficiency-2026-11-13.md) are now
also complete: deterministic caching was 1.58x faster but narrowly missed its
completion gate; exact transcript lookahead halved fixed-work exhaustion but
regressed under the three-second budget. Neither enters the bot. Batched native
rules are the next proposed component, before learned proposals and rollouts.
That [native follow-up is now qualified](history-native-results-2026-11-13.md):
5.04x speedup, exact Python/native agreement and 28/36 queries complete under
three seconds. True-board coverage did not improve. Learned proposals and
private rollouts remain separate research stages; no playing policy changed.

## Recommendation

The larger architectural opportunity is a coherent learned policy, belief and
rollout system whose components agree about what each player knows and which
continuation policy is being evaluated. The first concrete missing component is
**sampling compatible hidden histories**, rather than only predicting current
piece placements. It would provide both new belief support and valid private
memories for simulated opponents. Keep the validated Misty release as a teacher,
control and checkpoint while qualifying this separate architecture.

I would start with a bounded history-sampler experiment. I would not immediately
combine the failed neural models, replace every Stockfish leaf, or restart
large-scale PPO. Below, proposed adaptations are ours, not results from the papers.

## What transfers from other games

| Work and demonstrated domain | Primary-source finding | Proposed use and limitation for us |
| --- | --- | --- |
| [Ataraxos, 2026](https://arxiv.org/html/2511.07312v2), Stratego, Barrage Stratego, Hanabi and dou dizhu | Combines damped self-play, a policy/value network, a learned belief model and a local regularized policy update using simulated continuations. Its full Stratego evaluation reports 15 wins, one loss and four draws against Pim Niemeijer. Beliefs, rollouts and values refer to the trained self-play policy. | Best overall architectural template. Our adaptation needs private histories, a CPU deployment budget and coherent training distributions. The paper used 16 H100s for one week for full Stratego policy training, plus four H100s for four days for beliefs. Its reported 1.26-second search used an H100; that is not an arena CPU latency estimate. |
| [Learned Belief Search, 2021](https://arxiv.org/html/2106.09086v1), Hanabi | Autoregressive belief proposals replace enumeration; short rollouts end in a learned value. Public/private policy factorization reduces recurrent replay cost. The paper explicitly requires reconstructing histories when that factorization is unavailable, and warns that changing other players' policies invalidates learned beliefs. | Learn correlated worlds, but reconstruct both simulated players' observations. FoW has hidden moves and lacks Hanabi's convenient public-history shortcut. An opponent posterior learned from one policy is not automatically calibrated for every arena team. |
| [Test-time RL, August 2026 preprint](https://arxiv.org/html/2608.30635v1), Battleship, Goofspiel and poker benchmarks | Learns hidden action sequences rather than only endpoint states. It studies implicit resolving gadgets and regularization towards a fixed policy. Required sampling distributions differ between Bayesian and resolving search. Nested resolves require consistency with earlier strategy updates. | Most useful new implementation direction: generate and replay a hidden trajectory, checking observations along the way. Do not substitute proposal likelihoods for counterfactual reach. Its large-game tests use 10–30 seconds of test-time computation; we need a smaller CPU-feasible version. |
| [Student of Games, 2023](https://arxiv.org/html/2112.03178v2), poker and Scotland Yard, also chess/Go | Growing-tree CFR uses a counterfactual value/policy network. Training includes separately solved search queries as well as played trajectories. Scotland Yard includes partially observed actions. | Learn from hypothetical search positions, not just game outcomes. Our earlier reached-position win predictors are not the counterfactual leaf values required by this method. Public-state construction remains a scalability question. |
| [ReBeL, 2020](https://proceedings.neurips.cc/paper/2020/file/c61f571dbd2fb949d3fe5ae1608dd48b-Paper.pdf), heads-up poker and Liar's Dice | Learns and searches over public belief states. Its conclusion explicitly identifies the representation's scaling as intractable for games such as Recon Chess with little common knowledge. | Useful value semantics, unsuitable as a direct FoW port. A vector over one player's sampled boards is not a complete public belief state. |
| [SePoT, IJCAI 2024](https://ijcai.org/proceedings/2024/480), Leduc, Goofspiel and Battleship | Adds search to policy-gradient learning using a critic for several policy transformations; these values support depth-limited solving. | A possible later critic predicts outcomes against several explicit continuation policies. Our own actor must log behavior probabilities; public replays do not reveal those probabilities. No guarantee follows from averaging arbitrary value heads. |
| [DeepNash, 2022](https://arxiv.org/abs/2206.15378), Stratego | Search-free self-play with Regularized Nash Dynamics reached expert human performance and top-three Gravon rankings in its reported evaluation. | Stable game-theoretic learning is a serious alternative, but does not imply that ordinary PPO or our small neural pilot will work. Use an explicit regularization/update schedule and monitor cycling, entropy and population weaknesses. |
| [AlphaStar, 2019](https://www.nature.com/articles/s41586-019-1724-z), StarCraft II | Imitation and a diverse league of main agents and exploiters produced Grandmaster performance. The paper documents strongly nontransitive interactions. | Preserve our distinct old bots as training opponents and separately reserved evaluation opponents. Target weaknesses with exploiters, while checking for forgetting. Our old weak-neural-only mixture was not an equivalent league. |
| [Deep CFR, 2019](https://proceedings.mlr.press/v97/brown19b/brown19b.pdf), poker | Learns sampled counterfactual regrets and an average strategy; reservoir sampling preserves earlier iterations. The authors identify branching and variance as scaling problems. | A valid research alternative, but a whole-FoW Deep CFR rewrite is not the next bounded experiment. First demonstrate an equal-time advantage over the dense solver on appropriate small games. Our previous sampling prototypes did not pass that test. |
| [POMCP, 2010](https://proceedings.neurips.cc/paper_files/paper/2010/file/edfbe1afcf9246bb0d40eb4d8027d90f-Paper.pdf), Battleship and partially observable PacMan | Uses simulator-driven particles and a history-indexed search tree, avoiding explicit enumeration of the state space. | Useful computational pattern, not an adversarial equilibrium solver. Treating an adaptive enemy as a fixed transition model introduces a separate opponent-model assumption. More particles alone do not restore a missing history. |

These are selected strong results and relevant foundations, not a universal
ranking across games. The newest papers have different evaluation settings.
Their scores cannot be compared directly or translated to arena Elo.

[Obscuro](https://arxiv.org/html/2506.01242v2) remains the directly relevant FoW
reference: its knowledge-limited search avoids enumerating enormous
common-knowledge sets. That is why poker methods cannot simply replace our
solver. Its remaining implementation ideas are still useful, but our completed
continual-search and traversal experiments already test some of that territory.

## What our evidence changes

| Existing evidence | Consequence for the next design |
| --- | --- |
| [Neural policy: 0/24 versus historical Mac Misty](selfplay-historical-screen-2026-11-11.md), no forfeits; all terminal attackers hidden | Strong random/rules performance did not supply hidden-threat competence. Do not infer that another weak-opponent training run is close to a strong blueprint. |
| [CPU neural league](selfplay-cpu-league-result-2026-11-11.md) improved neural matchups but failed its regression gate | Population coverage must include strong search bots and tactical styles; monitor per-opponent regressions, not just mean self-play reward. |
| [Paired action-value study](paired-advantage-results-2026-11-12.md) failed both move-improvement gates | Better supervised loss alone is not enough. One override undid a useful final king guard; another missed trade changed later belief exhaustion. Preserve finalized-action context and evaluate consequences through complete private continuations. |
| Continual search: 5.5/24 versus release; [directed discovery](discovery-fullgame-results-2026-11-12.md): 10.5/24 | Reuse and extra dangerous roots are not sufficient. Some losses occurred with the real threat represented but poorly valued. |
| [Streaming recovery](recovery-confirmation-results-2026-11-13.md): 48.5/100, no forfeits; 37 of 41 losses had no emergency fallback | A replacement architecture must improve ordinary decisions as well as recovery. |
| [Broader root training](root-data-scale-development-2026-11-13.md): 7.16%/5.60% hidden-square improvement, but joint-probability gate failed | The data signal is useful. Per-square accuracy, whole-board probability and playing strength are separate requirements. Reweighting existing roots still cannot create missing support. |

## The proposed architecture

```text
Our private observations + our own actions
                  |
        compatible history proposals
                  |
   sampled complete states + two separate private memories
                  |
 candidate actions -> private-policy rollouts -> continuation values
                  |
     small, regularized change to a learned base policy
                  |
       legal action, charged to the real turn clock
```

The actor never receives the true hidden board. A simulator may internally use a
hypothesized complete state to apply rules, but each rollout policy receives only
its own generated observations and own past actions. For a fixed private history,
changing an unobserved piece must not change that actor's immediate logits.
Later actions may differ after observations genuinely diverge. This is essential
to avoid making hypothetical players clairvoyant.

Our belief item would therefore contain a replayable history or parent-pointer
path, current board with rights, both private-memory states, and provenance for
proposal/target weights. Two histories reaching the same board cannot be merged
for a recurrent policy unless their relevant private information is equivalent.
Sharing immutable prefixes can reduce memory without erasing this distinction.

This is materially different from the current placement decoder. Inspection of
`research/selfplay/joint_belief.py` confirms that it expressly does not certify
castling/en-passant histories or full transcript compatibility.
`benchmarks/continuation_value/actor.py` restores authentic reached histories;
it does not infer the opponent's history for a newly hypothesized board.
`research/selfplay/model.py` and `private.py` supply reusable private-input and
recurrent-policy interfaces, not a qualified strong rollout policy.

## First experiment: a replay-valid hidden-history proposal

**Question:** Can learned hidden-move proposals produce useful, historically
compatible hypotheses at a practical cost, particularly when retained boards
have lost support? This is one component experiment, with no RL policy change.

1. Start from the public initial position, or a checkpoint whose prefix is itself
   explicitly represented. Reapply recorded own actions. Propose hidden opponent
   actions and regenerate observations, rejecting mismatches at every observed
   ply. A checkpoint after a branch was discarded cannot resurrect that branch;
   recovery must branch before its loss or restart from move one.
2. Condition proposal generation on our available private transcript, including
   already-observed later evidence within that transcript. That is inference over
   the past, not access to future observations. Targets can be hidden moves from
   offline simulator records, but they never become actor inputs.
3. Compare a learned proposal with a matched legal-move proposal and the existing
   restart-replay method. Fix equal wall budgets, memory and attempted-proposal
   accounting. Record accepted histories per second, distinct endpoint support,
   duplicate rate, later-observation survival, effective sample size when weights
   have defined semantics, and actual hidden-placement coverage only after sealing
   predictions. Keep cases with no accepted history in the denominator.
4. Distinguish proposal density from posterior probability. Importance correction
   requires an explicitly defined target opponent policy and support; it cannot
   certify the real unknown opponent. An ordinary posterior also is not the
   opponent-unbiased reach distribution required by a resolving gadget.
5. Commit only complete current-endpoint histories. Preserve resumable work under
   the deadline, but never publish a stale endpoint as a current belief. Resume
   from an earlier certified prefix when the current population has no support.

Before fitting, register source versions, two training seeds, parent-family
splits and a fresh qualification set. Use consumed archives for development;
reserve new families and whole opponent versions for qualification. Initial
engineering work can use 16 CPU lanes; a small proposal-model pilot can use one
GPU with batched CPU replay. Measure simulator and inference throughput before
allocating more GPUs. A short pilot is not an estimate of full training cost.

The mechanics gate is exact: every accepted trajectory must replay legally,
match every supplied private observation and own action, preserve rights, and
reconstruct both hypothetical private streams. Redaction, prefix-causality,
deadline and default-off tests must pass with zero violations. The efficacy
protocol must predeclare an accepted-support improvement and latency requirement
from the development throughput pilot; do not choose them after qualification.
Failure leaves this component outside the bot. This document reserves no seeds
and dispatches no job.

## Second experiment, only after the history interface works

Train a compact private-history policy/value blueprint, initially using our
search bot's legal decisions as supervised teaching data. Public top-20 replays
can supplement imitation, but cannot provide unplayed-action returns or the
other bots' unknown sampling probabilities. A public imitation model is a warm
start, not an opponent posterior or an equilibrium strategy.

Then collect self-play and strong-population trajectories with actual behavior
probabilities, private histories, policy versions and terminal returns. Freeze
one blueprint; train its belief and continuation-value components on compatible
data from that policy regime. For an explicit opponent mixture, define and
record the mixture and train/evaluate the corresponding values. Do not silently
mix a self-play posterior with values against a different enemy population.

The first search comparison should hold the blueprint, sampled hypotheses and
total clock fixed: no search versus short private-information rollouts, using
the same sampled histories for candidate actions. Candidate selection includes
the finalized baseline action and privately visible captures; it must not undo
an established legal/terminal safeguard. Rollouts terminate at a learned
continuation value trained under the policies actually used in those rollouts.
The policy adjustment is local to this decision and bounded; its precise update
and regularization are preregistered. It is an empirical adaptation, not an
inherited Nash-safety guarantee.

Do not change belief proposals, policy training, value targets and search budget
simultaneously in that comparison. A new current-state win predictor cannot be
inserted as a counterfactual leaf evaluator without a separate interface study.
Stockfish remains a useful control; a neural replacement must earn its role.

## Third stage: train for population strength and qualify a checkpoint

Use frozen Misty release, original Misty, Adaptive, auxiliary recovery, aggressive
capture play and simple legal rules as distinct styles where compatible runtime
artifacts are available. Train against a documented subset plus self-play and
targeted exploiters. Reserve separate versions/strategies for evaluation; do not
train on every eventual test opponent. Examine the matchup matrix and worst
regressions rather than collapsing all outcomes into one number.

Initially perform parallel search/rollout data generation on available Sketch5
CPUs and batched learning on GPUs. The submission must still have a measured
CPU inference/search path: server GPUs do not imply arena GPUs. Trace CPU time,
wall time, inference batches, accepted histories, rollout count, incomplete
work, resident memory and emergency actions. Scale workers by measured aggregate
throughput, not by merely occupying every device.

After private-information, runtime and short-clock safety gates, compare the
new checkpoint with its frozen parent in a complete balanced 24-game screen.
Keep the standing 15/24 advancement and zero-forfeit rules, then fresh
confirmation, independent replication and population checks. Architecture and
prediction progress do not waive strength gates. The current selected submission
remains untouched until a candidate actually passes.

## What I would defer

- Whole-game Deep CFR: first establish affordable traversals and informative
  targets; our failed small-solver timing studies are relevant negative evidence.
- ReBeL transplanted directly: its public-state representation is the obstacle,
  not simply a missing neural network.
- Additional uncalibrated danger weighting or more roots: both can worsen
  decision values when correlations, opponent information or continuations are
  wrong. They are not substitutes for the interfaces above.
- A claim that history sampling solves exhaustion: it can propose outside a
  retained subset, but acceptance, coverage and cost remain empirical questions.

The immediate deliverable is a qualified history-sampling interface and evidence
that its extra support is worth its cost. The intended later checkpoint is a
coherent belief-and-rollout bot; its quality must be demonstrated in games.
