# CFR workspace diagnostic, prepared November 11

**Outcome, November 11:** the native diagnostic passed at 1.70× synthetic
throughput with exact statistics. The subsequent full-controller diagnostic
passed integrity but failed usefulness: 1.044× native-pass speedup, 0.999×
median total-turn speedup, and unchanged moves/iterations/nodes in all eight
timed comparisons. No strength games or default integration. See
`docs/misty-cfr-workspace-2026-11-11.md`. The original design below is preserved
as historical rationale, not current execution status.

This is a new isolated implementation, not compiled, qualified or integrated.
No match or strength claim follows from its source preparation.

Misty issue #6 identifies equilibrium traversal throughput as a bottleneck. The
upstream follow-up points to partial pruning, but our repaired traversal also
updates unweighted expansion statistics for every visited history. Pruning those
histories would change more than regret calculation. This experiment leaves all
histories and every statistic intact and first tests a narrower cost reduction.

The current `eq_traverse_reach` allocates a strategy vector and a child-value
vector at every internal node on every iteration. The proposed opt-in native
method removes those two allocations:

- Read the already frozen per-iteration strategy from the information-set delta
  table at each child. Recursive work never changes `last_strategy` in that table.
- Store returned child values in one node-indexed scratch vector allocated per
  full pass. A child's utility depends on the frozen strategy and perspective,
  not the incoming path-reach factors. Every child is still visited in the same
  order, so shared descendants can be revisited with the correct reach.
- Preserve summation order, root weights, one final regret clipping operation,
  unweighted visit/value/squared-value moments and transactional error handling.

All existing native methods and Python routes remain byte-for-byte unchanged.
The new method is exposed under a separate API name and is not called by a bot.
The build helper copies the frozen Mac source to a new build directory before
adding the method. No frozen checkpoint or current screen source is modified.

Before running anything, finish and register a bounded diagnostic protocol with
fresh seeds, immutable inputs and the following gates:

1. Compile the isolated native module under the local compute lock after the
   current timed screen releases it. Do not build alongside timed games.
2. Compare the unchanged method with the frozen module, and compare the new
   method bit-for-bit against the old method for regrets, last regrets, strategies,
   visit counts, value sums and squared sums. Include shared information sets,
   asymmetric/zero root weights, unreachable branches, action reordering,
   repeated root IDs, shared child nodes, terminal and evaluated nonterminal
   leaves, both perspectives and successive tree growth.
3. Run the independent terminal-history regret oracle and invalid-input atomicity
   contracts. Check small-game convergence as a diagnostic, not a chess-strength
   guarantee.
4. Measure complete-pass time on predeclared representative tree sizes, alternating
   method order with identical initial states and iteration counts. Prespecify a
   useful speedup threshold before observing timings; report every case.

Only an exact and useful throughput gain permits a separately registered full
controller integration and deadline check. A faster fixed-work solver is not a
stronger bot by itself. Partial pruning, larger trees, root count changes and
learned priors are explicitly separate hypotheses.

The actual historical neural screen is currently failing to transfer to Misty;
its remaining games and the existing Sketch5 training cohort still finish under
their original protocols. This alternative does not reroll either study.
