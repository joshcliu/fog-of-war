# Native reach diagnostic: confirmed discrepancy

The [registered diagnostic](../benchmarks/plans/macos-misty-counterfactual-reach-diagnostic-2026-11-04-v1.json)
completed all three processes with the frozen Mac native module. Six analytic
oracle contracts and all 16 native controls passed. The 40 native cases included
both player colors, merged and two-pass full-width traversal, two root weights,
three opponent continuation probabilities, deterministic sampling controls and
both orders of a two-world shared information set.

In all eight full-width zero-reach cases, the engine updated regret from a
branch the opponent never takes. With root weight one, the exact immediate
regret was `(0, 0)` but the measured update was `(1, -1)`. Weight one-half gave
`(0.5, -0.5)`, also nonzero. The external-sampling endpoint controls behaved as
expected. The half-root-weight cases confirm that root weighting is applied;
it is the intervening opponent path probability that is absent.

In the shared-world example, A is always entered and rewards L; B is never
entered and rewards R. After processing A, the strategy was `(1, 0)`. Processing
B then changed it to `(0.2, 0.8)` despite zero opponent reach. All eight
shared-world cases changed accumulated regret on that unreachable branch.
This is a numerical observation from the actual frozen engine, not a claim
about a chess continuation.

The [independent audit](../results/macos-misty-counterfactual-reach-diagnostic-2026-11-04-v1/audit/result.json)
checks a sealed probe result and records every comparison. Source/runtime pins
remained intact; there were no process failures, new native builds, Stockfish
processes, chess games or policy changes. The accompanying
[static review](misty-counterfactual-reach-audit-2026-11-04.md) explains the
connection to the standard CFR update and the limits of existing test coverage.

## Next bounded correction

Keep the frozen engine and all defaults unchanged. Add a separate opt-in native
pass that propagates both players' path probabilities, uses the other player's
reach for each regret contribution, and accumulates contributions at shared
information sets before applying the predictive regret update. Read strategies
from an immutable iteration snapshot. Retain the existing root-gadget weighting
convention explicitly; do not combine this with timing, larger trees, repetition
handling, a new evaluator or a new belief sampler.

Validation must distinguish three changes: per-step reach, aggregation across
histories, and fixed versus changing strategy snapshots within a pass. Use an
independent exact regret oracle and a small imperfect-information game with an
exact best-response/exploitability calculation, including the policy actually
returned by the candidate. Compare fresh fixed-work default-off cases with the
frozen native module, then measure full private-turn behavior and cost before
considering safety or strength games. A correct toy update is not evidence of
stronger chess play, and no corrected implementation has been tested yet.
