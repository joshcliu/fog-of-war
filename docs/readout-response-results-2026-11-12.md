# Current-value and opponent-response findings

The eight-position Linux diagnostic passed its mechanics gate and independent
closed-record audit. It does **not** establish a new playing candidate. No games,
default changes, promotion or upload followed.

The main finding is negative: under uniform weights, computing a best response
within the final sampled tree changed the best-ranked action in **zero of eight
positions**. Historical versus current value averaging changed that top action
in only one. These cases provide little support for adding an expensive new
best-response check to the current commit layer.

## What was measured

See the [initial protocol](readout-response-diagnostic-2026-11-12.md),
[startup-only repair](readout-response-repair-2026-11-12-v2.md), and
[independent review](../results/readout-response-review-2026-11-12-v2.json).
V1 passed the arithmetic contracts but failed before any bot was constructed:
the runner omitted the startup-slot files. All eight errors and private exports
remain preserved. V2 creates the files and checks concurrency/failure release;
its eight fresh families exclude V1 and all earlier qualification/teacher groups.

Both parent and observer restored full private histories, then solved exactly
128 iterations. Every pair matched in roots, policy, values, move, iterations,
node count, belief digest and RNG. Native state fingerprints stayed unchanged.
The independent scalar tree traversal matched native current values within
2.23e-16. All 79 source pins and 1,177 runtime/input pins matched before and after;
1,176 runtime/input files were also available for local hash verification, with
the server Python interpreter checked only remotely. Best-response arithmetic
passed Kuhn and brute-force toy checks, plus a hidden-world example that rejects
per-world omniscient responses. The independent closed-record review rechecked
current values; it did not independently recompute every best-response witness.

The job completed in48.83 seconds on eight disjoint four-logical-CPU lanes, with
two startup slots and no GPU. Solves took0.146–0.346 seconds; this is a fixed-work
diagnostic with a20-second allowance, **not production move timing**. Post-decision
Python tree/response analysis took0.265–0.701 seconds and was outside the actor's
clock. It cannot be added to production without a separate budgeted implementation.

## Results

All values use the existing leaf utility scale. They are not calibrated win
probabilities. The gap is the sum of both players' improvements within a frozen
finite tree, without the Resolve exit gadget.

| Private case | Belief worlds | Search roots | Uniform finite gap | Best current / best response action |
|---|---:|---:|---:|---|
| l1qmv1sf White, ply24 | 1,585 | 32 | .0293 | a2a4 / a2a4 |
| 95gf1c7m Black, ply25 | 2,743 | 32 | .0422 | c6f3 / c6f3 |
| tltkwvsw White, ply40 | 7,591 | 32 | .0307 | d3b5 / d3b5 |
| wrslh208 Black, ply41 | 2,882 | 32 | .0165 | d6e7 / d6e7 |
| hu16fsav White, ply60 | 138,934 | 32 | .0199 | b2f2 / b2f2 |
| milyhqfo Black, ply61 | 10,857 | 32 | .0192 | e5e3 / e5e3 |
| 4tmuu07j White, ply80 | 262,144 | 32 | .0246 | e1e2 / e1e2 |
| 79bkatni Black, ply81 | 8 | 8 | .0453 | h8b8 / h8b8 |

Median uniform finite gap was.0270. The largest per-action decrease against an
opponent response was.0580. The final policy's top action was at most.0368 below
the best pure action against an opponent response under uniform weights. This is
not an argument for purification: a mixed root policy can outperform any fixed
pure move against a responding opponent.

All eight last-pass Resolve weight vectors had positive total mass. After
normalizing those weights, current-value and best-response top actions differed
in four cases (3,5,6,7). The largest response regret of the policy-top action was
.0509. These are small within-model distinctions, not proof that a guard should
replace the solved policy. Last-pass weights are adaptive solver quantities,
not a posterior over real boards or a reconstruction of the full Resolve game.

The independent king guard changed two final moves while the optional Python
material guards were bypassed equally for the diagnostic. In case0 it changed
a2a4 to d1e1 on1/1,000 sampled immediate king-risk worlds; in case5 it changed
e5e3 to e5e7 on69/1,000. The replacements have lower values in the32-root search
model, but the guard checked a broader sample. This alone cannot label either
intervention harmful. No actual counterfactual outcome was measured.

## Implication for the next architecture experiment

This diagnostic weakens the hypothesis that simply solving the **existing**
small trees more carefully will be a large improvement. It does not exclude
problems in larger production trees or prove that the leaf values, information
model, world weights or omitted continuations are correct.

The next useful target is **out-of-tree action ranking**: whether root values
predict which of two actions actually performs better in paired continuations,
with each actor receiving only its own private history. Earlier learned models
predicted reached-position outcomes; that target is different from ranking
counterfactual actions. Before training another model, qualify a paired-action
continuation dataset and test whether there is a stable ranking signal beyond
current search values, using separate trajectory families. This is a proposed
next study, not a registered job. It should reuse the already qualified
private-history continuation machinery and preserve all previous failed model
gates; no tuning or rerolling consumed held-out sets.

The public corpus remains1,910 games with **both teams in the frozen top20
snapshot**. This diagnostic reused cached eligible games and downloaded none.
