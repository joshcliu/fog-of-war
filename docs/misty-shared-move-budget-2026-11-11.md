# Shared move-budget bound: correct prerequisite, insufficient extra pruning

The isolated analytical diagnostic passed its correctness and independent
completion audits, but failed its preregistered usefulness gate. It rejected
38 additional sampled roots among 485 surviving the earlier independent-piece
reachability test: **7.84%, below the required 10%**. Four source games benefited;
that separate three-game requirement passed. No native implementation, recovery
integration, extra traces or strength games follow this version.

## What changed from the earlier failed reachability idea

The November 3 filter asks whether each later-observed enemy piece has any
ancestor that could reach its square within four enemy moves. It permits every
piece to spend the entire move allowance independently. The new bound asks
whether their minimum movement costs fit within the **same** allowance.
For example, knights on b8 and g8 can individually reach a6 and h6 in one move,
but both destinations cannot become occupied after just one opponent turn.

For each known later private observation, the prototype sums the cheapest
relaxed movement cost to every visible enemy piece. It ignores blockers and
allows several targets to reuse the same hypothetical ancestor. Those relaxations
can underestimate required work; they cannot make a valid trajectory more
expensive than its actual per-piece movement count. Promotions change the role
along the movement graph. A castle moves two pieces in one action, so the bound
allows one additional piece move whenever the ancestor still has opponent
castling rights. Each later observation has its own move budget; costs from
different observation times are never summed together.

This uses later observations **already delivered** at the time of retrospective
recovery. It is not a look into future live observations. It neither assigns
probabilities nor removes merely unlikely positions.

## Checks and data boundary

The local, compute-locked diagnostic used a fresh correctness seed and two
sequential processes, with a five-minute whole-job limit and a 6 GiB RSS
watchdog. It completed in approximately 1.3 seconds, including supervision;
peak observed child RSS was about 34 MB. It executed no Stockfish, native build,
playing bot, training, or new game.

The official Fog referee supplied 158 one-move transitions, including four
castles, sixteen promotions and two en-passant captures. All 3,456 valid
trajectory-window tests survived the bound. Twelve exhaustive small-history
comparisons produced the same final sets with and without the filter, totaling
314 output worlds. The synthetic two-knight example was rejected only by the
new shared-budget test. These finite checks support the relaxation argument;
they do not replace native cursor, cancellation or full recovery tests.

Selection included all nine games in immutable closed-game audit `-6`, both
players, with the first available searched decision at or after plies 20 and
40 that had eight further observed plies. There were 35 contexts and 882 saved
root occurrences. Inputs were sealed before evaluation and contained only
hypothetical search roots, the player's own moves, and that player's observed
history through the reconstruction endpoint. No actual opponent moves or
referee board labels entered the probe. The independent reviewer reconstructed
this selection and verified all 46 pinned inputs and the gate arithmetic.

These are already-reviewed development games. Saved search roots are a small
sample of the replay frontier, and rejection fractions are neither a runtime
speedup nor recovered witnesses. The strongest single change removed fifteen
of sixteen independently reachable roots in one A+B context, but selecting
only that example would conceal the failed aggregate gate. The full negative
result stays recorded.

## Evidence

- [Registered protocol](../benchmarks/plans/local-misty-shared-move-budget-2026-11-11-v1.json)
- [Prototype](../benchmarks/misty_shared_move_budget/probe.py)
- [Gate](../results/local-misty-shared-move-budget-2026-11-11-v1/gate.json)
- [Correctness records](../results/local-misty-shared-move-budget-2026-11-11-v1/contracts/result.json)
- [All private-root classifications](../results/local-misty-shared-move-budget-2026-11-11-v1/private/result.json)
- [Independent completion review](../results/misty-shared-move-budget-terminal-review-2026-11-11.json)
- [Earlier independent-piece reachability result](reachability-recovery-local-research-2026-11-03.md)
