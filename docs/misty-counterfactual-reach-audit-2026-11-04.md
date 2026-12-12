# Native counterfactual reach: static review

Status: a source-level concern and a proposed diagnostic, **not an executed
experiment, validated repair or strength result**. Neither live cohort changes.

The frozen native `eq_traverse_merged` walks every child. Its regret update uses
the child's value minus the node's strategy-weighted value, multiplied by a
root gadget weight for the perspective player. That weight stays constant down
the subtree: it does not accumulate the other player's probabilities on the
path to the information set. The two-pass full-width path uses the same
convention; external sampling is a different path and should not be conflated
with it.

Standard CFR weights an information set's regret contributions by opponent and
chance reach, excluding the updating player's own reach. See equations 5–7 of
[Zinkevich et al. (2007)](https://proceedings.neurips.cc/paper_files/paper/2007/file/08d98638c6fcd194a4b1e6992063e944-Paper.pdf).
This makes the current native convention an approximation to that update.
It does not by itself establish poor chess performance or justify replacing it.

## A discriminating example

Consider two equally likely hidden worlds. The opponent knows which world it
is in. In A, the opponent always continues; in B, it always stops for payoff
zero. After continuation, our player cannot distinguish the worlds and chooses
L or R. The payoffs are (+1, −1) in A and (−1, +1) in B.

Starting from a uniform policy at the shared information set, the exact
counterfactual regret vector is (+0.5, −0.5): B contributes zero because the
opponent never continues there. Updating our regret from B anyway can reward R
using a history that has zero opponent reach under that iteration's strategy.
This example separates path weighting from world weighting, leaf quality,
search depth, time limits and repetition handling.

The first native diagnostic should construct this tiny tree through EqEngine's
existing registration API, seed the opponent strategies explicitly, and read
the actual regret vectors. It should include a zero-reach branch, nonzero
asymmetric reach, swapped world order, both player colors, and a single-world
control. An independent exact calculation should use a frozen strategy snapshot
and distinguish reach weighting from the engine's sequential per-history updates.
No chess continuation or numerical native result has been run for this review.

## What existing tests establish

- `test_cfr_pcfr_plus_kuhn.py` calls `fow_chess.cfr.tabular.solve_subgame`, an
  external-sampling Python implementation. It does not exercise native merged
  traversal.
- `test_merged_eq_equiv.py` compares native full-width merged and two-pass
  outputs on a chess context. Both inspected paths omit per-step reach, so
  agreement cannot independently validate that weighting.
- `test_gt_cfr_convergence.py` checks selected chess actions, tree growth,
  distribution normalization and value bounds. Those checks are useful but
  are not an exact imperfect-information equilibrium or regret oracle.

Keep the existing repetition diagnostic first in the local queue. A native
reach diagnostic needs its own locked protocol after that work is reviewed.
If the diagnostic confirms the discrepancy, isolate an opt-in correction and
measure its time cost, private-information integrity and fresh playing strength.
Do not infer a stronger bot from a mathematically cleaner update alone.

Source hashes and reviewed locations are in
[the static review record](../results/misty-capacity-early-review-2026-11-04-v1/counterfactual-reach-static.json).
