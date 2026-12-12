# Architecture questions while the discovery screen runs

These are research questions, not an additional dispatched candidate or a reason
to alter the running discovery protocol.

## What the completed experiments actually establish

The continual-search architecture qualified private-history transfer and native
resolving mechanics, but its complete screen scored 13.5/24 against its cold
control and 5.5/24 against frozen Fogitos v5. One numerical crash occurred in the
cold comparison. Persistence alone has not established a strength improvement.

Most losses against v5 did not involve exhaustion. Seventeen of eighteen losses
had no empty-belief decisions; one of those seventeen included a single emergency
decision. Large retained trees were often near the 32,768-node limit. A nonempty
belief and a substantial tree are not sufficient evidence of a good decision.

Decision-directed discovery now tests whether search can improve its own sampled
support. Its diagnostic repaired two immediate-danger decisions, but the exact
Kxe2 postmortem showed another decision already recognized the winning opponent
reply and still preferred the gamble under its modeled continuation values.

The first closed discovery safety loss, random-01-Black at ply 43, is similar:
the actual board is among the 40 published roots; 16 roots allow the hidden rook
on g3 to capture the king after Qa1. Those roots receive 25% of the effective
readout weight. Bg4 avoids immediate capture in every saved root but is valued
at -0.724, versus +0.059 for Qa1. This does not prove Bg4 wins or that the risk
tradeoff is wrong: a one-turn escape may only postpone defeat. It does establish
that this loss is not explained by a missing true board, exhausted belief or
unrepresented immediate threat. No adjustment is made during the frozen study.

Evidence: `results/continual-fullgame-review-2026-11-11-v3.json`,
`results/discovery-clock-review-2026-11-12-v1.json`, and
`results/discovery-fullgame-closed-analysis-2026-11-12-v1-a.json`.

## A concrete larger search question

Obscuro attributes sublinear CFR iteration cost to partial pruning. Misty's issue
6 explicitly corrects its earlier explanation that limiting knowledge scope
alone produces this saving. The primary pruning paper distinguishes skipping a
player's updates when the opponent cannot reach a branch from the stronger,
regret-based method that can temporarily skip negative-regret actions. These are
solver traversals, not permanent deletion of compatible belief boards.
[Obscuro, C.6](https://arxiv.org/html/2506.01242v2#A3.SS6),
[Misty correction](https://github.com/brianhliou/misty/issues/6#issuecomment-5902169895),
[Brown and Sandholm, 2015](https://www.cs.cmu.edu/~sandholm/www/regret-basedPruning.nips15.withAppendix.pdf).

Our code inspection identifies a real implementation obstacle: the current native
full-width pass updates both players and unweighted PUCT value/visit statistics
in the same traversal. A zero counterfactual contribution for one player does
not imply the entire subtree is irrelevant to the other player or to that
bookkeeping. Simply skipping the branch would change multiple semantics.

If full-game analysis supports a continuation-depth bottleneck, the next bounded
architecture study should separate regret traversal, published-value readout and
expansion guidance. First compare exact player-specific regret increments to a
dense reference on fixed graphs, including shared information sets and zero
reach. Then measure the fraction of traversals actually avoidable on frozen
private search graphs. Only a demonstrated useful saving should motivate a larger
tree or parallel expansion. Bigger caps without this measurement would repeat
the breadth-versus-depth problem.

This is a design direction, not a proven implementation, a performance estimate,
or an assertion that our predictive CFR bookkeeping inherits every pruning
theorem. Resolve/Maxmargin root weights also need to remain in the reach
calculation. Numerical failure, full-game score and resource provenance remain
separate gates. The live discovery study stays unchanged.

## Read-only sparsity census: simple shortcut deferred

The separately registered census inspected all eight saved private trees from
the earlier partial-refinement study, with no outcome filtering or bot execution.
It propagated exact positive-support indicators under the saved strategies,
starting both players with positive reach at every root. A separate ancestry
walk agreed for every node. Root gadget weights were deliberately not treated
as chance or as calibrated beliefs.

Of 40,668 nodes, 5,951 had zero own-path support for both players. The median
per-tree fraction was 13.93%, below the predeclared 25% criterion for pursuing
that specific shortcut. Only one expanded node across all eight trees had both
paths zero; almost all potentially skipped nodes were frontier leaves. Separate
player traversals still need to visit many nodes that are irrelevant to only one
player. These counts provide no measured speedup and do not include the costs of
root values, validation, exploration bookkeeping or Python calls.

This defers the simple zero-both branch skip on these small historical trees.
It does not disprove selective traversal on deeper trees or a properly redesigned
solver. It prevents treating the paper's larger-tree pruning result as a free
optimization in our much shallower implementation.

Protocol: `benchmarks/plans/analysis-solver-sparsity-2026-11-12-v1.json`.
Evidence: `results/solver-sparsity-analysis-2026-11-12-v1.json`.
