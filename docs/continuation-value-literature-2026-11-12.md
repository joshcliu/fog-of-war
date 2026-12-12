# What a learned continuation value would need to represent

These notes inform the next design. They do not change the registered32-rollout
pilot or authorize treating its eight parent positions as a training corpus.

ReBeL learns policy/value functions on public belief states and combines them
with equilibrium search. Its values describe information states under specified
beliefs, rather than a single scalar attached only to a visible board. This
distinction matters for our interface: an ordinary win predictor from one
private history cannot automatically replace every hypothetical frontier value.
[Primary paper](https://papers.nips.cc/paper_files/paper/2020/file/c61f571dbd2fb949d3fe5ae1608dd48b-Paper.pdf).

Student of Games trains from both played trajectories and search queries.
Search queries are themselves solved to obtain counterfactual-value targets;
game outcomes are not its only supervision. The policy/value representation
includes beliefs, and its guarantees require appropriate value accuracy and
re-solving conditions. Our inference is that a stronger value architecture
needs deliberate off-trajectory query coverage, beyond collecting final scores
for reached boards. [Primary paper](https://pmc.ncbi.nlm.nih.gov/articles/PMC10651118/).

SePoT provides another concrete route: a critic estimates continuation values
against multiple transformations of a learned policy, supporting depth-limited
search added at test time. The paper evaluates smaller benchmark games, not
Fog of War chess. It still requires reconstructing the relevant game segment,
and representation of several opponent continuations is central. Our proposed
extension would use a frozen opponent population as explicit value conditioning
before trying learned policy transformations. That is an adaptation to test,
not a reproduction or inherited safety guarantee.
[Primary paper](https://ijcai.org/proceedings/2024/480).

Obscuro explains why direct public-belief enumeration is difficult in Fog of
War: common-knowledge sets can be much larger than one player's information
set. Its knowledge-limited search addresses that scalability problem. Adding
a neural network does not make the missing common-knowledge structure free.
[Primary paper](https://arxiv.org/html/2506.01242v2).

Our intended staged architecture is therefore:

1. Authenticate reached private histories and collect controlled continuations.
   The current pilot checks this plumbing and cost only.
2. Collect a larger, pre-split corpus across parent families and frozen opponent
   policies. Predict policy-conditioned outcomes from private histories and
   belief summaries; compare against calibrated existing search values and
   observation-only baselines. Keep capped/failing trajectories explicitly
   censored or failed. One actual-world rollout is a noisy outcome sample, not
   a value label for every world in the belief.
3. Only if this prediction task passes held-out accuracy and CPU latency gates,
   build joint-history-consistent hypothetical search queries and train their
   appropriate continuation targets. Reached-root prediction and frontier
   counterfactual evaluation are separate interfaces.
4. Compare the integrated search/value system against its frozen search parent
   and the historical opponent population. Neural fitting gains alone never
   count as tournament gains.

The alternative of a standalone private-history policy trained through self-play
remains available. Earlier small neural successes failed against historical
search bots, so simply scaling the same weak opponent distribution is not the
next default. Search-generated supervision and an explicit opponent population
are the major architectural changes under consideration.

## Public imitation and search targets are different interfaces

A closer read of SePoT sections 4.1–4.3 identifies two requirements beyond
public replays: its off-policy update uses the probability of each sampled
action under the behavior policy, and its search construction reconstructs
compatible histories and relevant reach probabilities. It learns several
continuation-policy values, rather than using one game result as the value of
every hidden world. [Primary paper, full text](https://ijcai.org/proceedings/2024/480).

Our inference: the 1,910 public replays can supervise an action predictor, but
they do not supply those teams' behavior probabilities. Substituting an imitation
model's probabilities would be an additional approximation, not exact replay of
the paper's training procedure. For an RL continuation, our own instrumented
actor should record its actual sampling probabilities and private histories.
Using a learned policy to propose search actions is also distinct from assigning
it probability to full hidden trajectories. Each interface needs its own tests.

## Ataraxos: consistency across the learned components

The November 12 methods review identifies a further constraint. Ataraxos trains
its autoregressive belief model on its final self-play policy's trajectories.
Search samples states from that model, rolls out the same policy and averages
its continuation-value predictions. It then makes a tabular magnetic mirror
descent policy update. Those targets describe that self-play policy, rather
than claiming to model whichever opponent happens to be present.
[Methods: belief modelling and test-time search](https://arxiv.org/html/2511.07312v2).

Our inference is that combining independently useful predictors is insufficient
to reproduce this architecture. The current paired experiment tests a supervised
action-gap objective under preserved search-controller continuations. Its public
encoder came from other teams' actions; it is not an RL policy sharing a trained
posterior and continuation value. No update-equivalence guarantee is claimed.

The earlier hidden-square marginal models also cannot supply the required joint
states or histories. Their sighting ablation improved prediction, while the
separate sighting-input PPO pilot lost to its matched control. The current
checkpoint machinery restores both actors faithfully at reached positions;
it does not infer a recurrent opponent state for an arbitrary hypothetical board.
These interface distinctions must be resolved before a coherent neural-search
study. This review registers no successor or additional fit and leaves the
running paired-advantage protocol unchanged.
