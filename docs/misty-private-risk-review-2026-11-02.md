# Private king-risk review — November 2

The allocator screen is still running. This review uses completed older games
only and does not change its candidate, thresholds or seeds.

## A threat can be represented and still be accepted

In diagnostic game **1271101 Black, ply 71**, Black played `f6e5`, capturing a
visible queen. The current private belief contained 124 compatible worlds. A
complete independent risk table reported immediate king-capture risk in 4/124
worlds for this capture, versus 0/124 for `g7g6`.

The solver valued the queen capture at +0.32419 and the king escape at -0.80927.
The existing guard only redirects to zero-risk alternatives within 0.2 of the
best search value, so it retained the capture. The material guard completed;
the later catastrophe guard ran out of its reserved time. The final independent
guard had a complete risk table and also retained the move because of the value
band. This was a searched decision, with 2,528 iterations and current support,
not a fallback or proven belief contradiction.

A world with a white rook on d7 already appears among the 32 search roots.
Consequently, this example does **not** establish that adding more roots would
fix the mistake. The post-decision referee board confirms a rook on d7 attacking
the black king on g7; the game ended after the queen capture. The private risk
table, not that referee board, identified the possible escape.

An unconditional zero-risk rule would select a different move here, but that
does not prove it would win the continuation. It may also over-defend in many
other positions. Uniform compatible-world counts are not calibrated probabilities
of a purposeful opponent's choices. The result motivates studying the interaction
between opponent likelihoods, terminal risk and search value, rather than simply
calling every accepted risk a correctness bug.

## Scope of the audit

The saved-record audit covers 24 historical games with decision telemetry from
six different safety/diagnostic versions. Their scores must not be pooled as a
strength result. Of seven played losses, the final candidate decisions were:

- One discarded searched policy despite support (the earlier V6 commit issue).
- Two emergency decisions with no current compatible support.
- Four searched decisions with current support and completed risk tables.

Only one of those four searched losses had a zero-risk alternative in its entire
recorded table: the example above. In two others the chosen move had more sampled
risk than the minimum, but every action had nonzero risk. In the fourth, the
chosen move already had minimum sampled risk. This is development evidence and
does not isolate any one causal mechanism across versions.

## Source finding: resolving is opening-only in the shipped profile

The pinned upstream `src/fow_chess/engine_profile.py` defines `FAITHFUL` with
`gadget_opening_plies=14`. The shipped `v1.6` profile inherits that field through
its version chain. In `engine_v2.py`, `_use_gadget` is false once observed plies
exceed that limit. The bounded controller still forwards both own and opponent
observations through the strategy, so its observation counter advances normally.
This is an upstream policy choice, not a newly discovered adapter bug.

Thus the ply-71 example is in the expected-value phase, with commit guards still
enabled. It should not be presented as evidence that a fully active Obscuro
resolving gadget failed to protect this position. Root coverage alone also does
not explain it: a rook-on-d7 world is already sampled.

A coherent possible follow-up is a single profile change to
`gadget_opening_plies=0`, whose upstream meaning is resolving throughout the
game. It would preserve the belief ledger, evaluator, root count, guard policy
and clock limits. The shipped profile disables structural subtree carryover;
changing the phase limit alone would not recreate all of Obscuro's continual
resolving machinery. The inherited profile enables the C.1 fallback. In
`src/fow_chess/cfr/blueprint.py`, an uncarried world's opponent alternate value is
`max(Stockfish(world, opponent), -previous_solve_value)`; without a previous value
it uses only the Stockfish value. These are alternate values for resolving, not
new opponent move probabilities. With no carried reach mass, enabling the phase
alone would not introduce a learned or trajectory-weighted posterior either.

This is a candidate hypothesis, not a selected or launched experiment. It could
increase defensive passivity or reduce useful search throughput. The completed
normal-clock allocator screen, source-level blueprint audit and matched private
decision evidence should determine whether it is worth preregistering. No risk
threshold, book entry or move-specific exception is proposed here.

The primary paper supports caution about interpreting a risky move as a bug.
[Appendix E.5](https://arxiv.org/html/2506.01242v2#A5.SS5) describes successful
king-hunting tactics that deliberately expose the attacker's own king.
[Appendices B.2 and C.1](https://arxiv.org/html/2506.01242v2#A2.SS2) distinguish
Resolve's aggregate negative-margin objective from Maxmargin's minimum margin,
and describe switching between them. Resolving is not equivalent to selecting
the safest board or minimizing immediate king-capture frequency. Formal safety
also relies on exact solves and appropriate blueprints; those assumptions do not
establish guarantees for our bounded approximate candidate.

Before a new strategic experiment, inspect the completed allocator screen's
normal-clock losses and representative wins using the same distinctions. A new
intervention must have its own frozen protocol and fresh validation seeds. Do
not adjust the active allocator candidate or treat this old example as a holdout.

Machine-readable records and source hashes:
`results/king-risk-record-audit-2026-11-02/audit.json`.

Replay:
`results/sketch5-misty-deadline-live-2026-11-02-v1/matches/1271101-black/game/1271101-black.json`.
