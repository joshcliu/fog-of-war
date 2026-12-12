# Cross-game research: what to build into the next checkpoint

**Latest result:** [exact native history counting](history-count-development-2026-11-13.md) passed its acceleration gate:2.01×faster,28/120queries complete versus18/120expanded. It still lost to uniform57/120 and completed no late queries, so the inference gate failed. Independent audit passed; no playing checkpoint changed. The [research addendum](cross-game-actionable-addendum-2026-11-13.md) distinguishes the larger policy/belief/rollout design from narrower sampling experiments.

**Latest component result:** [learned short-window history scoring](history-surrogate-development-2026-11-13.md) is18–20×faster in the CPU batch check and reduces teacher prediction MSE56–60%, but both models missed the predeclared accuracy gate. No sampler test, games or checkpoint change. Independent closed audit passed; the next design tests richer spatial candidate/context interactions.

**November 13 follow-up:** the [fixed-lag smoothing experiment](history-bridge-development-2026-11-13.md) passed exact mechanics but failed its development gate: 16/120 complete queries under three seconds versus 60/120 for uniform control. All 120 cases were recovered and independently audited after a reporting-only runner failure, with no reruns. No playing checkpoint changed.


**Later qualification result:** the [frozen version-disjoint test](history-guidance-qualification-2026-11-13.md) completed 120 queries and failed both roles. Under three seconds no arm reconstructed a ply-48 position; priors completed fewer total queries than uniform. Longer fixed-work runs still exhausted in 30–32 of 40 late cases. Independent audits passed. The earlier development gain remains valid for those cases but does not qualify integration.

**November 13 follow-up:** the [learned history-guidance study](history-guidance-results-2026-11-13.md) is now implemented and complete. Both frozen model seeds passed the proposal and opponent-prior development gates; the modeled prior reduced hidden-square error by 27–39%. These are consumed development cases, not held-out qualification or playing strength. Independent audits passed; no submission change. Earlier descriptions of an unfinished prototype below are historical.

November 13, 2026. Follow-up to the [broader literature review](imperfect-information-research-2026-11-13.md), checked against primary sources and our latest results. This is an implementation design, not a registered experiment or a new playing checkpoint. No existing experiment, source pin, model, release or default is changed by this document.

## Recommendation and what changed

Build toward a private-history policy with bounded simulation-based improvement. The next component should distinguish **better sampling of a fixed belief** from **assuming a different opponent**. Those are different hypotheses, even when they use the same network. The later playing experiment should test whether simulation improves a frozen policy, rather than combining several separately trained predictors and hoping their values agree.

The native history study is now complete: its exact backend is 5.04x faster than Python lookahead, but actual endpoint coverage remains 6/36 and eight queries still exhaust. These are correlated, already-consumed development queries. Speed is qualified; inference quality and playing strength are not. The exact remote supervisor was verified absent again at 21:59 UTC. See the [complete report](history-native-results-2026-11-13.md).

Belief recovery alone is also insufficient: the [100-game streaming recovery study](recovery-confirmation-results-2026-11-13.md) scored 48.5 points, and 37 of its 41 losses contained no emergency fallback. A good next checkpoint must improve ordinary decisions as well as surviving depletion.

## Primary-source findings with concrete consequences

| Work | What the source establishes | Consequence for Fogitos; proposed adaptation, not a paper result |
| --- | --- | --- |
| [Ataraxos, 2026, methods and search ablations](https://arxiv.org/html/2511.07312v2) | Strong Stratego play combines self-play policy/value learning, learned beliefs and local search. Removing the search penalty towards the learned policy caused a large regression. Belief samples, rollouts and values refer to the same self-play policy. | A simulated improvement can exploit errors in its own model. Freeze a coherent policy/value pair and test a bounded local update; measure search versus that same policy. Do not mistake an expert imitation model plus an unrelated win predictor for this system. |
| [Learned Belief Search, Hanabi](https://arxiv.org/html/2106.09086v1) | Other players' action-observation histories matter to rollouts. Its public/private factorization avoids replay only where public history plus current private features is sufficient. Beliefs can become inaccurate when the other policies change. | Preserve both hypothetical players' memories. In FoW, two paths reaching the same board can imply different knowledge. Use immutable shared prefixes for efficiency, not board-only merging of policy state. |
| [Test-time RL, 2026 preprint, section 4](https://arxiv.org/html/2608.30635v1) | Generates hidden action sequences; Bayesian search and resolving search require different sampling targets. Repeated policy updates can invalidate an unchanged belief model. Its large-game results test improvement over a blueprint, not superiority to all prior systems. | Add an explicit target identifier to every history sample. A model of likely enemy moves is an opponent-model assumption, not the reach distribution a safety gadget requires. Keep local policy updates isolated until their persistence has its own test. |
| [Deep Synoptic Monte Carlo Planning, Reconnaissance Blind Chess](https://arxiv.org/html/2110.01810) | Penumbra evaluates summaries of sets of possible boards and models the opponent's information. Search outperformed its network-only ablation. More accurate opponent imitation did not always produce stronger play. RBC has different sensing rules; reported error games were replayed. | A compact belief-set encoder is a useful alternative to independent board evaluation. Compare decision quality as well as imitation accuracy. Preserve our all-failure accounting rather than copying that evaluation convention. |
| [Data-Augmented Game Starts, 2026 preprint](https://arxiv.org/html/2605.14379) | Intermediate-state resets help exploration in extended Kuhn/Goofspiel benchmarks, but can bias equilibria. A task flag distinguishing reset episodes from ordinary episodes mitigates that problem. This is not a demonstrated large FoW result. | Use archived middlegames to teach late-game survival and conversion sooner. Restore genuine private prefixes and distinguish reset training from full games. Keep ordinary-start training and evaluate ordinary-start games. |
| [Particle Gibbs with ancestor sampling](https://jmlr.org/papers/v15/lindsten14a.html) | Conditional particle methods can improve trajectory mixing by revisiting ancestry, rather than only copying survivors. | Investigate replay-valid suffix replacement when diversity collapses. This is an inference foundation, not a game champion or a drop-in fix: deterministic chess transitions can make ancestor reconnections impossible. |
| [Global PSRO, ICML 2026](https://proceedings.mlr.press/v306/zhang26ho.html) | Evaluates candidate population expansions by their contribution to population quality, instead of only a response to one current mixture. | Select training opponents for distinct weaknesses. Keep our historical bots, but avoid treating twenty near-identical variants as twenty independent styles. Held-out opponents remain outside training. |

DeepNash remains evidence that search-free, regularized self-play can succeed in a huge hidden-information game; it does not establish that our earlier PPO setup will do so. [Primary paper](https://arxiv.org/abs/2206.15378). Deep CFR is a principled neural regret approach with strong poker results, but first needs affordable traversals and useful targets in our game. [Primary paper](https://proceedings.mlr.press/v97/brown19b.html). ReBeL's public-belief formulation is another important reference; our small private sample is not that representation. [Primary paper](https://papers.nips.cc/paper_files/paper/2020/hash/c61f571dbd2fb949d3fe5ae1608dd48b-Abstract.html).

These results span different games, budgets and evaluation conventions. They support design choices, not a cross-game Elo ranking or a promise of top-five arena performance.

## Experiment A: separate proposal quality from opponent assumptions

Existing interfaces:

- `research/history_particles.py`: complete paths, both private streams, resumable work and resampling provenance.
- `research/history_particles_native.py`: qualified native rules and transcript lookahead.
- `research/history_expert_prior.py`: an unfinished, unqualified prototype that changes the target to a smoothed expert policy. It has no registered study or result. It is not merely proposal acceleration.
- `benchmarks/public_policy/private_stream.py`: reconstructs legal private features from observations and own actions.

For a complete hidden history H and our observed transcript I, define a model target explicitly:

    p_pi(H | I, our actions) proportional to
        compatible(H, I) * product of pi(enemy action | enemy private prefix)

Our recorded actions are interventions here. This formula specifies a posterior under the chosen opponent model, not the real opponent's unknown policy. The deterministic rules supply state transitions. Proposal q may condition on all evidence already present in I, including observations later than the hidden action being reconstructed. That is inference over the past, not future leakage.

Use three comparisons, in order, on the same native backend:

| Arm | Target p | Proposal q | Question |
| --- | --- | --- | --- |
| A0 | Uniform legal opponent policy | Existing compatibility/lookahead proposal | Frozen control |
| A1 | Same uniform target | Smoothed learned proposal, with explicit p/q correction | Does guidance make inference more efficient without changing its objective? |
| A2 | Smoothed expert opponent policy | Corresponding compatible proposal, with p/q correction | Does a different assumed opponent model yield better predictions? |

A1 is not guaranteed to improve: the current uniform-compatible proposal is already locally well matched to the uniform target. Useful guidance may need the remaining observed transcript, not just a prediction of the next move. A2 can be useful but answers a different question. In particular, a 50% uniform component at every move does not reserve half of the population for uniformly sampled complete histories; a path's probability is a product. Full mathematical support is not a guarantee of finite-sample coverage.

Initially retain the current two frozen model seeds as separate arms if they are used at all. Their earlier prediction admission failed; this new role needs its own gate and cannot retroactively pass the old study. Declare the clock input: the prototype uses fixed 180 seconds for hypothetical opponent inference, which is an assumption and could distort predictions. Do not pass the real hidden opponent clock or a referee board into the feature constructor.

Development can use the existing 36 queries to debug semantics. Qualification must use untouched game families and opponent versions, including later-game queries; sampling fresh RNG seeds on the same old twelve streams is not a generalization test. Freeze game selection, query plies, two model seeds, N, wall budget, metrics and numerical gates before executing. The initial engineering comparison can retain N=64 and the established three-second component budget; that is not permission to add three seconds to every arena move.

Required measurements: replay/private-history validity, completion and exhaustion including empty outputs, accepted distinct paths per second, ancestor diversity, pre-resampling ESS, hidden-square calibration, and predictive survival against a withheld next observation. Seal samples before inspecting truth. Exact-board coverage is descriptive, not the sole pass criterion: a huge space can have useful calibrated marginals without sampling the precise real board. Report occupied and empty squares separately, and report all cases rather than only those where truth was represented.

Only A1 evidence can support the narrow claim that guidance improved inference for the same target. A2 evidence supports a modeled-opponent prediction claim. Neither gives permission to feed those weights unchanged into Misty's resolving gadget.

## Experiment B: a private rollout policy that can become a playing checkpoint

This is the larger architectural step, conditional on a practical history interface and a competent frozen policy/value pair. Do not require every earlier speculative model to pass before considering it; reject or replace failed components rather than stacking them.

The proposed runtime boundary is:

    private transcript -> weighted complete histories
                       -> candidate actions
                       -> each actor's private-policy continuation
                       -> policy-conditioned return estimates
                       -> bounded current-decision policy update

The rules simulator sees a sampled full board. Each actor sees only its generated private observations and own past actions. A central value estimator may use a hypothesized full state if that is its declared training interface; it must never receive the actual hidden arena board. Its target must describe the same continuation policies used by the rollout. This is different from allowing an actor to condition its action on hidden pieces.

Reuse `research/selfplay/private.py` and `model.py` for private-input plumbing, not as evidence that their old weights are strong. `benchmarks/continuation_value/actor.py` can restore reached-policy contexts; it does not by itself initialize a hypothetical opponent from an arbitrary board. The complete-history path is the missing bridge.

Train a small policy by imitation as a warm start, then improve it against a declared population with our own logged behavior probabilities and outcomes. Freeze its version before training or calibrating the continuation value and belief components for that regime. Public top-20 replay data can teach actions; it cannot supply the probability with which an unpublished bot selected them, or outcomes of moves it never tried.

The first action study should hold histories, candidate actions, rollout policies and total clock fixed. Compare the frozen policy alone with a bounded rollout adjustment. Include the policy's baseline action in every candidate set, preserve terminal/legal safeguards, and use shared sampled histories across candidate moves to reduce comparison noise. Do not choose an adjustment coefficient on the eventual game screen.

Before adding a complicated critic, qualify short continuations on replayable small positions where full returns can be computed. Then separately measure the critic's error on hypothetical continuation queries, including actions the base policy rarely chooses. Our previous reached-position win models do not automatically qualify at this boundary. An information-gathering move can be rewarded by its resulting continuation value; avoid adding an uncalibrated visibility bonus at the same time.

Stop on any hidden-input leak, illegal action, stale policy state or deadline corruption. If the pipeline passes, run short-clock safety games and the complete balanced 24-game screen against the frozen release. The existing 15/24 and zero-forfeit advancement rules still apply, followed by fresh confirmation and population checks. It becomes a checkpoint candidate only after those playing tests, not after a better supervised loss.

## Experiment C: learn the middlegames we actually lose

After the private rollout interface is qualified, test a curriculum as one independent change to training. Use a fixed mixture of ordinary starts and archived intermediate starts. The reset record must include the board, rights, repetition state, clocks and both genuine private prefixes; replay prefixes to initialize recurrent memories without training on the burn-in actions. Never initialize both policies with the true board or silently erase their memories.

Use a reset-task indicator during training and the ordinary-game indicator for deployment. Freeze a separate holdout of full game families and opponent versions before selecting training positions. Sample broad middlegame/endgame strata, not only spectacular losses discovered in the evaluation set. The matched control receives the same environment-step/compute budget from ordinary starts. Assess learning curves and ordinary-start performance; success only on reset positions does not qualify the playing policy.

This is a practical way to use our archive and parallel CPU workers. GPUs train batched networks; they do not substitute for adequate simulator throughput. Benchmark rollout generation, model batches and CPU submission inference before scaling. Hardware allocation and seeds belong in the eventual protocol, not an invented runtime estimate in this design.

## What to defer, and what remains exact

Ancestry rejuvenation is a useful follow-up if guidance still collapses. A suffix-change proposal must branch before the lost support, replay every affected move and check the full transcript. Keeping a fixed earlier sampled checkpoint cannot resurrect branches already absent there. MCMC acceptance must use the declared target and forward/reverse proposal probabilities; an arbitrary legal-looking board edit is not rejuvenation. A conditional particle method also needs a valid retained path, so it cannot simply be invoked after all complete paths are gone. First test exact small enumerated posteriors before claiming a valid sampler.

Do not make the next study simultaneously change recovery, target policy, root count, value function and time allocation. Conversely, do not confuse a string of small component gains with a stronger checkpoint. The staged endpoint is a different decision architecture, with each interface qualified and then assessed through games.

Rules, legality, observation generation and transcript consistency should remain exact code. Networks can supply action priors, continuation values and hidden-action proposals; search remains an algorithm consuming those outputs. The current selected ZIP remains the stable checkpoint until a candidate earns replacement.

This review launches no job and reserves no seeds. The next concrete registration should be A's proposal-versus-target comparison, followed by a bounded private-rollout interface study. Rejuvenation and reset training are separate follow-ups, not extra flags to turn on in the same candidate.
