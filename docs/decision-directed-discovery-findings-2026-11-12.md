# Decision-directed discovery: mechanism passed, strength untested

The registered Sketch5 diagnostic completed in 93.49 seconds, including its
serialized evaluator starts. All eight private contexts and three arms per
context completed. Independent review verified 190 local source/input pins and
313 unchanged remote hashes, complete legal policies, exact same initial search
assertions, retained tree structure, no evaluator restarts/hard kills, and all
fixed iteration counts. The official referee independently enumerated immediate
king-capture replies when checking the saved hypothetical worlds.

All nine processes (one contract process and eight context workers) exited cleanly;
peak observed process-tree RSS was 0.440 GiB. Eight disjoint lanes used 16 physical
cores / 32 logical CPUs; no GPU was used. The directed arm's initial search plus
probe plus refinement took 1.858–4.505 seconds, median 3.105 seconds. These exclude
private-history reconstruction and startup, and are not normal-clock game tests.

## What changed

Every arm starts with the same 256-iteration search. Two arms add eight new roots,
either uniformly or directed by the proposed action's immediate king-capture
counterexamples. Both retain the analyzed tree, reset optimizers, and run another
512 iterations. There is no final-move override.

| Historical private context | Random addition | Directed addition | Compatible worlds with an immediate king-capture reply |
| --- | --- | --- | --- |
| v5-03 White, ply 30 | Nc3-b5 | Kd1-c1 | 134/10,352 → 0/10,352 |
| v5-06 Black, ply 13 | e4xf3 | Bf8-c5 | 106/774 → 0/774 |
| v5-09 White, ply 38 | Ke1xe2 | Ke1xe2 | 5/316 → 5/316 |
| Other five contexts | Same final action in both arms | Same | Zero in both |

The preregistered applicability gate passed: at least one absent threat became
represented, two moves changed, two danger counts decreased, none increased,
and no safe random-arm choice became immediately dangerous. These are previously
examined historical development contexts, not new games or held-out performance.
Compatible-set fractions are not calibrated probabilities of an opponent's play.
Avoiding an immediate capture does not prove that the replacement wins the game.

The two improvements have different mechanisms. In v5-03, none of the original
32 roots exposed Nc3-b5 to the rook; eight discovered worlds supplied missing
support. In v5-06, four original roots already represented the danger. Eight
more witnesses increased that danger's representation. That is deliberate
reweighting as well as support discovery. It could lead to excessive defense.

The first case's directed probe took 0.877 seconds, versus 1.610 for its unchanged
arm, which ran first. This difference is not an algorithmic speedup: the arms run
in different orders and wall time varies. Matched iteration counts and final root
counts do not imply equal CPU work. All timings remain in the review artifacts.

## What remains wrong or unknown

The third case still commits all current-policy mass to Ke1xe2. Its final 40-root
search contains all five dangerous compatible worlds; the problem is no longer
omitted support. The official referee confirms that Ke1-d1 and Ke1-f1 have zero
immediate king-capture replies in all 316 compatible worlds. This does not prove
their long-term values exceed Kxe2. The diagnostic did not export the final
per-group entry weights or per-action counterfactual values, so it cannot yet
attribute the choice to convergence, the root objective, or downstream values.
The measured reported value falls from 0.576 with random additions to 0.374 with
directed additions, without a move change.

This prototype operates on a cold current subgame. It has not qualified continual
retained-history replenishment, the suspected history-count/physical-world
crowding, or the earlier strict exit-value numerical crash. No changes were made
to those frozen implementations. There is no full-game strength evidence or new
submission/default.

## Next bounded work

Before a playing candidate, export group weights and action values, and audit
the unresolved dangerous-choice mechanism on fresh, preselected private contexts.
Qualify a single deadline-aware schedule on unexamined contexts with full belief
update, probing, refinement and publication charged to the same turn budget.
Retain the first complete policy if discovery/refinement expires. Run fresh
balanced-color games only after those checks, against both a matched control and
frozen v5. Do not retune the witness allowance on these eight outcomes or use
this pass as a promotion decision.

Evidence:

- `results/sketch5-continual-discovery-2026-11-12-v1/gate.json`
- `results/continual-discovery-review-2026-11-12-v1.json`
- `results/continual-discovery-process-review-2026-11-12-v1.json`
- `results/continual-discovery-case3-audit-2026-11-12-v1.json`
- [Original frozen design](decision-directed-world-discovery-2026-11-12.md)
