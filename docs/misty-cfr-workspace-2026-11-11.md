# Fewer allocations in the corrected Misty solver

The complete 24-game Mac comparison scored the current neural candidate **0/24**
against a frozen historical Misty checkpoint, with zero forfeits. The next
near-term search experiment therefore follows the Misty throughput issue. It
does not modify the ongoing four-arm learning cohort or establish that RL cannot
work with a different algorithm, data or scale.

## Native diagnostic completed

Protocol: `benchmarks/plans/local-misty-cfr-workspace-2026-11-11-v1.json`.
Output: `results/local-misty-cfr-workspace-2026-11-11-v1`.

The corrected full-width counterfactual pass previously allocated two temporary
vectors at every internal node: frozen action probabilities and child values.
The new opt-in native method reads the already frozen information-set strategy
and uses one node-indexed child-value workspace per pass. It visits every history
in the same order, preserves all reach weights and all expansion statistics, and
clips accumulated regret once after the complete pass. No pruning, new evaluator,
root sampler or search-budget change is included.

The isolated build changed one Rust file by adding a function and API method.
All old native and Python source bytes remain intact. Parent and rebuilt
default-off outputs match. The new method passed 1,200 exact-statistic passes,
216 independent terminal-history oracle passes, six transactional rejection
checks and four 20,000-iteration Kuhn convergence checks. Tests include shared
information sets, repeated roots, shared descendants, asymmetric and zero reach,
both perspectives and tree growth.

| Synthetic case | Median old/new time ratio |
| --- | ---: |
| Broad, shallow | 1.25× |
| Medium depth | 1.66× |
| Deeper | 2.02× |
| Near the node cap | 1.95× |

The geometric ratio over 32 paired timing blocks was **1.70×**. The registered
usefulness gate passed. These were short, millisecond-scale blocks on one Mac;
the bootstrap interval describes those blocks and is not a cross-machine or
full-search speed guarantee. No game was played by this native diagnostic.

The [separate terminal review](../results/misty-cfr-workspace-terminal-review-2026-11-11.json)
verified 73 registered inputs, 60 generated files, loaded native identities,
unchanged old source, complete stages, exactness reports and timing arithmetic.
It is a passive review of the recorded evidence, not an additional engine run.

## Full-controller test completed: usefulness failed

Protocol: `benchmarks/plans/local-misty-cfr-workspace-controller-2026-11-11-v1.json`.
This uses eight sealed historical private histories, both colors. No true board
is supplied. All eight contexts are retained without replacement or outcome
selection. The exact belief is reconstructed outside the decision timer, under a
separate ten-second ceiling, and checked against its historical size.

At 16 iterations, the old native, rebuilt default-off and explicitly enabled
routes must produce identical moves, policies, action values, roots, RNG state,
king-risk results and continuation values across two forced recorded turns.
Both-color cancellation tests check that a completed one-iteration policy
survives a deadline and that an earlier cancellation remains explicitly labeled
as an emergency. Native calls still pass through the original deadline proxy.

Eight paired timed queries then retain the existing 180+2 clock inputs,
five-second turn ceiling, 32 roots, 8,192 nodes and unchanged Stockfish behavior.
They measure bottlenecks and iteration counts; a different move is not a win.
The gate requires full integrity, a geometric native-pass speed ratio of at
least 1.15 and a median total-turn ratio of at least 0.95. A pass only permits
separate protocol safety games. No default, Linux binary or arena package changes.

The completed study passed correctness, default-off parity and deadline recovery.
Its 46 child processes recorded 70 decisions, including 16 two-turn fixed-work
comparisons and two cancellation contexts. All eight timed pairs selected the
same moves and completed the same iterations and node counts.

The geometric native-pass speedup was **1.043896×**, below the required 1.15×.
Median total-turn speedup was **0.998865×**: effectively no turn-level saving.
The [independent terminal review](../results/misty-cfr-workspace-controller-terminal-review-2026-11-11.json)
verified all 128 pinned inputs, process completion, runtime identities, private
histories, cancellation records and timing arithmetic. The usefulness gate
failed; no protocol games, Linux integration or release changes follow.

The full controller spends little of these turns in the measured native pass.
This rules out the synthetic speedup as a sufficient reason to advance this
optimization. It does not prove which other component limits strength; the
queries did not record a precise search-stop reason. Next experiments should
test the quality of explored actions and leaf values, with unchanged playing
budgets, rather than infer stronger play from this microbenchmark.
