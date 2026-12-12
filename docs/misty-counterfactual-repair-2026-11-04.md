# Isolated native counterfactual-reach correction

This experiment starts from frozen Mac Misty Idle Budget. It adds a default-off
native full-width pass and a `FOW_EQ_CF_REACH=1` route in the isolated Python
source. It does not change timing, tree size, roots, beliefs, leaf evaluation,
guards or the returned last-iterate policy. The separate Linux timing cohort
continues unchanged.

The preceding native diagnostic found nonzero regret updates below opponent
branches with zero probability. The new pass carries both players' reach,
weights each action regret by the other player's reach, and sums all histories
and roots before applying the predictive regret update. Strategies remain fixed
throughout that pass. The existing Resolve root-weight convention is retained:
only the perspective player's regrets receive its world weight. PUCT statistics
remain unweighted. Inconsistent owners or action sets at a shared information
set reject the entire pass before any engine mutation.

The [local protocol](../benchmarks/plans/macos-misty-counterfactual-repair-2026-11-04-v1.json)
requires an independent terminal-history regret oracle, invalid-input atomicity,
unchanged default-off behavior, and exact best-response checks on Kuhn poker.
Four fixed 20,000-iteration runs cover both player colors and root orders.
The returned last policy must have NashConv at most 0.02; the diagnostic average
policy must have NashConv at most 0.01. Values must be within the corresponding
tolerance of the known value. Averaging is not added to the chess candidate.

Only after those checks pass may the registered controller parity and four
private-context cost checks run. They use existing development contexts, not
held-out strength evidence. Each native call must complete within 100 ms and
whole-turn overrun within 100 ms, with no failures, lost checkpoints, illegal
moves, changed tree cap or changed budget. A new wheel is extracted alongside
the old runtime; the installed native module is never replaced.

There are no chess games in this protocol. Passing would justify separately
registered wire safety and strength evaluations. Failing any gate preserves the
results and stops the pipeline; it does not justify relaxed thresholds or
rerunning those seeds. Neither a local correction nor a toy-game convergence
result establishes stronger Fog of War play.
