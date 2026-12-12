# Sampled solver foundation V1

This is a separate registered diagnostic, not a playing bot or a modification to
Misty, Fogitos v5, or the completed discovery candidate. Hypothesis: root-sampled
ordinary CFR can reduce solver time while preserving useful finite-game solving
accuracy. A positive result only justifies native/integration investigation.

## Fixed algorithms

The independent dense reference updates both players simultaneously under a fixed
profile, using ordinary cumulative regrets and regret matching. It accumulates
own-reach-weighted average strategies. It does not use predictive CFR+, cumulative
regret clipping, the current root gadget, PUCT, or learned values.

The candidate samples one root uniformly per iteration, traverses that root's
entire subtree, and corrects both counterfactual-regret and average-strategy
contributions by the inverse sampling probability. Other information sets retain
their accumulated state. Root chance and sampling probability remain separate.
Lazy strategy lookup avoids scanning all information sets per sampled iteration.
This is chance-root sampling, not outcome or opponent-action sampling.

## Correctness and convergence gates

Before the tree comparisons:

1. Kuhn poker's specified analytic equilibrium must have value -1/18 and exact
   Nash gap below 1e-12. Best-response values must agree with enumerating all pure
   responding policies, for both players and two fixed profiles.
2. Dense regret and strategy-average increments must agree with independent
   terminal-path enumeration. Enumerating all possible sampled roots and their
   probabilities must reproduce the dense raw increments within 1e-9. Test
   uniform, deterministic and random profiles, unequal chance, and unequal
   sampling probabilities. This does not assert equality after nonlinear regret
   matching or equality of stochastic training trajectories.
3. An intentionally invalid perfect-recall partition must be rejected.
4. Dense training and four independently seeded sampled runs each receive
   10,000 full-tree equivalents of node work on Kuhn. Every final average strategy
   must have exact Nash gap <=0.04 and value within0.03 of -1/18. Failure stops
   the study before saved-tree comparisons. These tolerances are frozen before
   execution, not tuned to observed convergence.

## Eight private-tree comparisons

Use all eight trees from the completed local partial-refinement study. They were
previously inspected in the sparsity census; this is development evidence, not
held-out game strength. Their saved leaf values and information sets are fixed.
Use uniform chance over roots to define an explicit finite surrogate game;
the original Resolve/Maxmargin weights are not claimed to be chance probabilities.

Validate disjoint histories, legal-action consistency and perfect recall first.
Do not drop an incompatible tree. Each tree also repeats the exact raw-update
oracle checks, adding its saved strategy profile. Run one deterministic dense
reference and four sampled seeds, at50and200 full-tree equivalents. A sampled
pass may overshoot a node-work checkpoint by less than one root's node count;
record its actual work. Save final average profiles, exact best-response gaps,
values, iterations, node visits, solver time and separate audit time.

The usefulness gate requires the median sampled final gap to be no more than
0.01 worse than dense in at least6/8trees, and the median across trees of sampled
median solver time / dense solver time to be <=0.80. These are Python prototype
comparisons at approximately equal node work. They do not establish native
speedup, a benefit in an expanding tree, or game strength. There is no automatic
controller integration or game launch, even if the gate passes.

## Execution and stopping

Sketch5 only, parent source/compute ownership, up to eight parallel workers.
Each worker uses one disjoint physical core with its SMT siblings, one Python
thread, and a1GiBaddress-space limit; keep16GiBavailable as reserve. GPUs provide
no useful acceleration for this Python graph prototype. Placement uses a short
CPU availability sample; host-load thresholds do not block useful work.

Per-child timeout300seconds. Contracts run first; then exactly one child per
tree runs its five arms sequentially on the same assigned lane. Preserve every
failure, trace and partial result. No seed reroll, output overwrite, silent graph
exclusion or resumed failed attempt. Source and interpreter hashes are recorded
before and after execution. The runner never launches a chess engine.

Protocol: `benchmarks/plans/sketch5-sampled-solver-foundation-2026-11-12-v1.json`.
Runner: `benchmarks/sampled_solver/study.py`.
Output: `results/sketch5-sampled-solver-foundation-2026-11-12-v1`.
The broader motivation and literature are in
[sampled solver direction](sampled-solver-direction-2026-11-12.md).
