# Actionable transfers from imperfect-information games

Research follow-up, November 13, 2026. Read alongside the broader
[research review](imperfect-information-research-2026-11-13.md). These are
proposed adaptations, not qualifications or claims of solved Fog of War chess.

## Latest evidence and the next checkpoint path

The subsequent [authentic streaming rollout diagnostic](streaming-private-rollouts-2026-11-14.md)
is complete and independently audited. Retaining private histories improves
availability (36/72 queries versus 22/72 cold), but only 2/24 late streams survive,
failing the declared gate. Nonempty pools can also omit major hidden possibilities.
The core rollout interface works; its current input distribution is not adequate
for playing integration. No strength games, learned model or release change follows.

This increases the priority of a capable policy that acts directly from private
history, with belief-conditioned search as an optional improvement. Our small
public move-prediction models are not that policy: they were trained for proposals
and deliberately include 10% uniform legal mass. That support floor is not a
validated playing exploration rate. Strong search-policy teaching and matched
continuation targets should be explicit in the next training design.

The [private-rollout foundation](private-rollout-foundation-2026-11-13.md) now
passes its registered 24-case synthetic diagnostic and independent audit. Exact
private-policy values match the referee; 512 sampled rounds reduce RMSE from
0.111 to 0.026, with 2.72-second p95 cost on Sketch5. It preserves interrupted
work and both private contexts. V1's fixture-visibility failure is preserved;
V2 uses fresh cases. This qualifies a reusable simulation boundary only, not
a learned policy, authentic late-game beliefs, whole-game values or playing strength.

The [short-context factorial](short-context-policy-2026-11-13.md) is complete.
Eight fits tested a small CNN versus attention, with and without clock, while
retaining the last own move. Removing the clock passed noninferiority; increasing
capacity made held-out action prediction worse. Attention's post-opening
top-three agreement was 41–44%, below the declared 60% threshold. The independent
audit passed, but no model qualified and no playing games launched.

This does not test the full learned-policy-plus-search architecture. These
models only imitate individual recorded moves; they have not learned the
consequences of alternative actions under a consistent continuation policy.
The current experiment also does not show that attention or self-play cannot
work. It rejects this specified training regime, with all results preserved.

The next useful architectural milestone is a complete learned private-rollout decision
interface. It should answer a concrete question: **when a move's consequences
are measured by legal private-information continuations, does the search choose
better than the same frozen policy without those continuations?**

1. Qualify the simulator/search boundary on small, exactly enumerable fog cases
   (now passed for the specified synthetic diagnostic).
   Use explicit fixed analytic continuation policies initially, not failed
   neural weights relabeled as qualified. Enumerate hidden states, preserve both
   private observation/action contexts and repetition state, and calculate exact
   finite-horizon action values. A horizon-cutoff reward must be explicitly
   defined; it is not an estimate of the eventual full-game winner.
2. Compare sampled action estimates with those exact values and measured CPU cost
   (32/128/512-round synthetic diagnostic passed; authentic streaming availability
   subsequently failed despite acceptable rollout work on most available inputs).
   Use common sampled histories for candidate actions, record effective sample
   size and branch coverage, and test identical outputs for indistinguishable
   private inputs. Include cases where omniscient continuation would choose
   differently. This measures correctness and estimator quality, not bot strength.
3. Train a coherent policy/value pair with our own logged decisions and returns,
   using imitation as initialization and strong historical opponents during
   learning. Freeze policy versions before collecting continuation-value targets.
   Public replays remain useful teaching data, but one observed move is not a
   distribution over equally good moves or a counterfactual outcome label.
4. Replace the analytic continuation policy only after its learned replacement
   qualifies on fresh data. Then compare the frozen policy alone versus the same
   policy plus bounded rollout search, followed by full games against the release
   and distinct historical opponents. Preserve all failures and the release.

Stages 1–2 have the completed protocols linked above; the authentic-input gate
failed and does not authorize integration. The remaining stages are
designs for new registrations, not permission to bypass a failed gate. The native
rule/history backend, private rollout engine, no-clock input contract and export
audits are reusable components. Current learned weights stay outside the
submission. A direct whole-game Deep CFR rewrite and another larger imitation
network are lower priority than proving this end-to-end decision path.

## Keep search close to a reliable base policy

A particularly relevant Ataraxos ablation removes regularization towards its
move network: search then performs substantially worse than the network alone.
The authors attribute this to exploiting peculiarities of the simulated policy
that do not transfer to other opponents. This is measured evidence in Stratego,
not a diagnosis already established for Fogitos.
[Primary paper, search ablations](https://arxiv.org/html/2511.07312v2).

Our proposed checkpoint should therefore contain a dependable private policy
that can still act when no compatible rollout worlds finish. Search should have
to earn a change. A future registered adaptation could optimize expected sampled
value minus a KL penalty relative to that fixed base policy, with an explicit
legal-action support floor and a cap on the total policy change. This is our
design, not a claim to reproduce Ataraxos's exact update or Nash guarantees.
The current analytic diagnostic deliberately does not implement that choice rule.

The learning and comparison should be coherent:

- Freeze the rollout actor and opponent-population definition before collecting
  continuation targets. If an opponent type is chosen for an episode, retain it
  throughout that simulated episode instead of resampling its style every move.
- Train the critic to predict returns under those same continuations. An internal
  critic may consume a hypothesized complete state and both hypothetical private
  memories; that does not let either actor inspect it. Average its estimates over
  the declared belief. An observed-game winner label is not an alternative-move
  return, and neither is a generic Stockfish score.
- Compare the same frozen actor alone, actor plus unregularized rollouts, and
  actor plus bounded updates. Keep beliefs, opponent mixture and total move clock
  fixed. Use fresh opponent versions and intact whole-game families for tests.
- Record policy-change size, uncertainty in paired action advantages, root support,
  unfinished work and opponent-specific regressions. Gate on actual games after
  the interface checks; imitation accuracy alone cannot establish improvement.

The first candidate should use compact models and CPU-feasible inference, while
training and data generation use the GPUs/parallel CPUs. A CUDA simulator is a
possible later throughput project; it is not required to test this architecture.
No new training protocol, seeds or job is registered in this design section.

The next checkpoint experiment should separate three questions rather than
bundle them into one win rate: can a compact private-history actor retain useful
behavior from a frozen strong teacher; can population training improve that actor
without forgetting basic capture/king safety; and does bounded rollout search
improve the same frozen actor? Start with recorded legal teacher distributions
where available and finalized actions where safeguards alter the choice. Train
only from the student's private inputs, use whole-game/opponent-version splits,
and retain an untouched test population. Subsequent training should include
positions reached by the student, since replay imitation alone does not cover
the consequences of its own mistakes. Treat this as an experimental adaptation,
not a recipe demonstrated to succeed in our game.

The eventual controlled comparison is actor alone, actor plus unregularized
rollouts, and actor plus regularized rollouts, at the same total move allowance.
Report late-game strength and hidden-attacker losses as well as aggregate points.
Our established safety and balanced-game advancement requirements still apply.
Imitation accuracy helps diagnose learning but cannot substitute for these games.
Exact sample counts, resources and admission criteria must be preregistered before
collection; none are silently frozen or launched by this research recommendation.

## The architectural direction

Ataraxos combines a self-play policy/value model with a belief model and short
rollouts. Its belief, simulated actions and continuation values refer to the
same policy regime; search makes a regularized local update. The demonstrated
full-Stratego system used substantial GPU training and GPU inference, so its
latency cannot be copied to our CPU submission budget. This is the most useful
overall template for a separate Fogitos architecture.
[Primary paper, methods](https://arxiv.org/html/2511.07312v2).

For us, a candidate checkpoint would contain a compact private-history policy,
an explicitly defined distribution of compatible histories, and a continuation
value trained for the rollout policies. Start by distilling legal decisions from
our search bot, then train against a documented mixture of strong checkpoints.
Search compares actions on common sampled histories and makes a bounded change
to the base policy. Test each interface separately before the combined games.
This is a design; our current learned models have not qualified these roles.

Hanabi's Learned Belief Search makes the history requirement especially clear:
another player's recurrent policy depends on its action-observation history,
not just the physical board. Its efficient public/private factorization relies
on game structure that FoW does not generally share. Our hypothetical rollout
opponent must receive its own reconstructed observations, never the sampled
complete board or our private memory. [Primary paper, Section 4](https://arxiv.org/html/2106.09086v1).

The recent test-time RL work also treats sampling histories and choosing the
correct reach distribution as part of resolving. Bayesian posterior sampling
and the opponent-independent weighting used by a resolving gadget are different
interfaces. A good move predictor cannot silently supply both. Its theoretical
results do not certify arbitrary learned approximations in our bot.
[Primary paper, Sections 2–4](https://arxiv.org/html/2608.30635v1).

## A concrete sampling idea: focus on action disagreement

Value-directed POMDP sampling studies the number of particles needed to preserve
decision quality, including adaptive sample sizes. This is an older foundation,
not a new game-playing SOTA result. Its useful question is whether extra samples
change the preferred action, rather than whether they improve every part of the
belief estimate. [UAI 2001 paper](https://arxiv.org/pdf/1301.2305).

Our proposed experiment would fix a retained root pool, candidate actions and
the evaluator. Use a small pilot to estimate which worlds disagree about the
advantage of each candidate over the finalized baseline action. Then allocate
additional samples toward those worlds while retaining a uniform component.

For a finite pool with declared target weights p(i), one possible proposal is
q(i) = (1-alpha) p(i) + alpha p(i) s(i) / sum_j p(j)s(j), where s is positive
and measures action disagreement. Freeze that proposal after the pilot; use
p(i)/q(i) to correct evaluation estimates. This formula is our proposed design,
not the paper's algorithm. The initial experiment should compare estimator
error and ranking accuracy against exhaustive evaluation of that same pool,
including all pilot/weighting overhead in the budget.

This changes allocation, not which worlds exist. It cannot recover a missing
true board or prove that p is the real opponent posterior. We would first test
it in a bounded action evaluator, not inject posterior weights into Misty's
resolving gadget. Our previous directed-discovery and root-weighting failures
remain negative evidence; this proposal needs a distinct diagnostic advantage
before more playing games. Its selection criteria and seeds are not yet frozen.

## Why more search can be harmful

ISMCTS documents strategy fusion: evaluating hypothetical states as if the
actor could distinguish them when its observations cannot. It also discusses
incorrect assumptions about the opponent's knowledge. More computation can
make the resulting wrong decision model more decisive. This is a structural
reason to test observation-invariance of rollout policies, not a diagnosis of
every Fogitos loss. [Primary paper](https://eprints.whiterose.ac.uk/id/eprint/75048/1/CowlingPowleyWhitehouse2012.pdf).

POMCPOW shows a related failure in continuous-observation planning: progressive
widening alone can collapse search beliefs to a single particle, producing a
suboptimal policy even with more computation. Weighted particle methods address
that setting. FoW's exact discrete observations differ, so it would be wrong to
claim that this theorem directly diagnoses our exhaustion or that POMCPOW is an
adversarial equilibrium solver. [Primary paper](https://arxiv.org/abs/1709.06196).

Useful diagnostics for our rollout implementation are distinct histories and
endpoints per observation branch, effective weights before resampling, and the
fraction of branches represented by a single unique history. Equal weights on
64 copies of one history are not 64 independent explanations. A policy must
produce identical immediate action probabilities for identical private histories
even when the simulator's hidden board changes.

## A simpler rollout policy while history reconstruction remains expensive

The new [restricted private-policy comparison](restricted-rollout-policy-2026-11-13.md)
tests an alternative to reconstructing memory for every rollout actor: train
the actor specifically without previous-move, clock or recurrent inputs.
Current view, legal actions, known own rights, available en-passant and public
ply remain. This sacrifices information and needs evidence; it does not justify
blanking the memory of an already trained history-dependent policy.

Four matched GPU fits compare two new seeds per arm on grouped private-input
examples. Both relative noninferiority and the original absolute competence
gate are required. Even a pass only permits a separate rollout diagnostic;
the continuation value and belief semantics still need to match the simulated
policies. The experiment is now complete and independently audited: both
restricted seeds failed. Post-opening top-three agreement fell from47–49%
to44–45%; CPU p95batch32 was16.7ms. No rollout or playing integration. The
next design retains a short explicit action memory instead of discarding it.

## What is implemented now

The private-rollout engine and its successful exact diagnostic are described
above. It evaluates an explicit analytic policy, not a new trained checkpoint.

The completed [exact counting study](history-count-development-2026-11-13.md)
accelerates the already implemented short-window
history potential without a neural approximation: directly apply recorded own
moves and count legal hidden replies consistent with observed evidence. The
positive floor, likelihood denominator, repetition rules and corrected weights
remain unchanged. It is not a new opponent model, a longer-history predictor,
an action policy, or a submitted checkpoint.

Its acceleration gate passed, but its inference gate failed: 28/120 complete
queries versus 57/120 for uniform, with no late completions. It remains a
technical component outside the playing bot. The next larger question is whether private
rollouts improve action selection under the same clock. That needs a frozen
rollout policy, matched continuation targets and held-out games. Belief accuracy
and simulation speed alone cannot establish tournament strength.
