# Next architecture direction: sampled regret solving

Status: the independent root-sampled foundation is implemented and completed.
Its mechanics passed, but its runtime gate failed:31%slower at matched node
work, despite similar or lower exact equilibrium gaps. See
[foundation protocol and results](sampled-solver-foundation-results-2026-11-12.md).
No playing candidate or controller integration follows. The separately registered
external-sampling variant has also completed and failed its equal-time gate;
see [external results](external-sampling-results-2026-11-12.md). Its correct
updates reduced error at equal work, but Python execution cost outweighed that
gain. A [fair native comparison](native-sampled-solver-direction-2026-11-12.md)
is the next design-only hypothesis, requiring a fresh protocol.

## Hypothesis

Replace the full-tree regret traversal with a sampled solver whose updates
correct for sampling probability. Keep the belief representation, private
information sets, legal actions and leaf evaluator explicit. The intended
benefit is more useful lookahead per second, not merely more reported iterations.
This is a solver architecture change rather than a final-move safety override.

Our existing pass traverses all retained roots, checks disjointness across the
whole tree, allocates information-set deltas, updates both players, and updates
PUCT statistics in the same pass. Published value readouts also require work.
Those responsibilities should be separated; sampling a regret traversal while
leaving full-tree validation/readout on every iteration would retain much of
the cost. Current logs do not establish the exact time split, so it must be
measured before projecting an end-to-end gain.

MCCFR gives unbiased counterfactual-regret estimates and can reduce the cost per
iteration, at the expense of sampling variance. Baselines can reduce that
variance. Those results motivate a design; they do not establish a speedup in
our game, compatibility with our predictive CFR+ implementation, or a strength
gain. [Lanctot et al., 2009](https://papers.neurips.cc/paper_files/paper/2009/hash/00411460f7c92d2124a67ea0f4cb5f85-Abstract.html),
[Schmid et al., 2019](https://ojs.aaai.org/index.php/AAAI/article/view/4048),
[Davis et al., 2020](https://proceedings.mlr.press/v119/davis20a.html).

## Bounded first implementation

Start with an independent finite-tree solver, using ordinary regret matching
and explicit average-strategy accumulation. Do not silently reuse the current
predictive/clipped update or PUCT visit counters with sampled deltas. Root-only
sampling is the first tractable step; opponent-action sampling and learned
baselines remain separate later changes.

At a fixed strategy, a root r has contribution d_r to an information-set regret
vector. Sampling it with probability q_r > 0 gives d_r/q_r. Enumerating every
possible sampled root and averaging by q_r must reproduce the dense update,
including chance factors, both players, shared information sets and zero-reach
branches. Unbiased raw updates do not imply that clipping/prediction has the same
expected trajectory. Strategy averaging needs its own reach/sampling correction.

Use a tiny imperfect-information game with a known equilibrium and an exact
best-response oracle first. Then use frozen private search graphs. Validate
perfect recall and action consistency before claiming an exploitability measure.
If a frozen graph fails these assumptions, report that failure rather than
silently treating it as an eligible game. A uniform chance-root surrogate is a
separate finite game; it does not qualify the existing Resolve/Maxmargin gadget.

The protocol should lock all graphs, seed replicates, work budgets and gates
before results are observed. Required evidence includes exact expected-update
parity, truthful node-visit accounting, finite normalized policies, convergence
under independent seeds, and decision quality versus a dense reference at equal
work and measured time. A fast iteration with a noisier, worse decision fails
the purpose. No full games follow from arithmetic parity alone.

## Before a playing candidate

Integrate root Resolve/Maxmargin as an explicit sampled game with independently
checked updates; stale cached group values are not automatically unbiased.
Separate expansion guidance from regret statistics and preserve a complete
published policy across deadlines. Profile native solver, leaf evaluation,
validation, readout and transfer separately. Test both a fixed tree and an
expanding tree, because learning on a stationary toy game does not qualify the
whole online controller.

Only a measured end-to-end gain should justify raising tree capacity or adding
more roots. Normal-clock private-history checks, startup/safety gates, then fresh
balanced-color screens against a matched dense solver and frozen v5 are required.
Old failures and strong checkpoints remain preserved. This direction does not
claim to solve inaccurate opponent beliefs or a poor frontier value model;
those remain separate possible bottlenecks.

## External-sampling design, now implemented and tested separately

External sampling draws chance and opponent actions while enumerating the
updating player's actions. It therefore avoids branches inside a root, not just
other roots. Use one sampled opponent action per information set per pass,
including when that set occurs at multiple histories. Alternate the updating
player and use a matched dense alternating reference. Keep ordinary regret
matching rather than silently adding prediction or clipping.

The first check should enumerate all pure sampled opponent policies in tiny
games, including an information set shared across hidden histories. Expected
raw updates must match the dense reference. Average-strategy accumulation needs
separate care: naively recording the updating player's policy only when an
opponent sampled it biases its weight by opponent reach. Derive and verify the
sampling correction or the corresponding non-updating-player accumulation
before convergence tests. No stale cached value may be treated as an unbiased
estimate without a correction.

Use fresh seeds and lock quality-at-equal-time criteria as well as node-work
curves before execution. Alternate paired execution order on the same pinned
lane so one arm is not always measured first. Include all eight existing graphs
as development checks; unchanged leaf values isolate solver quality. This does
not override the failed root-only gate or qualify any online gadget. Native
profiling and normal-clock search integration remain later requirements.
[External sampling, Section3](https://www.cs.cmu.edu/~kwaugh/publications/nips09b.pdf).
