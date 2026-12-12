# Indexed repetition certificates

The changed algorithm passed its registered development gate and independent
review. Across all 1,344 decisions from the first 15 closed cohort games, 87
had a certified exact singleton. All 87 completed under the unchanged 50 ms
allowance; the slowest took **0.774 ms**. It certified the known draw at B White
82810002, ply 106, with zero false certificates in the post-prediction audit.
There are no new games or changes to a playing bot yet.

This is not a rerun of the failed full-enumeration version with a larger budget.
That version's 28 cancellations remain preserved. The new algorithm indexes
past positions with two independently witnessed occurrences and proposes only
legal moves that can return to those positions. If no position has occurred
twice, it performs zero board transitions. An inverse-move proposal uses changed
piece-square masks, then verifies full Fog position-key equality. An opponent
move returning to an earlier position cannot capture a piece, since total piece
count cannot increase; indexing by our fixed piece placement reduces work further.

The output is deliberately a **draw upper bound**, not a claim that the bot
will win by choosing another move. Royal termination takes precedence. If an
unknown earlier repetition or the 50-move rule ends the hypothetical line first,
the draw bound still holds. Unlike the earlier prototype, this algorithm never
claims a later forced loss after such an earlier draw. It returns no partial
certificate on deadline cancellation and changes neither the ledger nor a policy.

## Qualification

- All 19 prior exact-history contracts passed.
- Inverse proposal sets matched exhaustive legal enumeration on 158 official
  Fog transitions, including four castles, sixteen promotions and two EP captures.
- Ninety-eight full reply-enumeration comparisons passed, including fresh seeded
  reversible histories for both colors.
- Cancellation at intermediate checks preserved atomicity and history counts.
- Halfmove counts 98, 99 and 100 tested the earlier-draw bound; Fog royal priority
  and repetition identity remain intact.
- All 15 games, both players and all decisions were included, with no replacement
  or score filtering. The predictor read only sealed private certificates,
  private observations and own moves. Referee history entered only afterward.
- The independent reviewer verified all 67 pins, selection, process completion,
  prediction seal and gate arithmetic.

The motivating draw is development evidence, not a held-out finding. Only one
certificate activated. This establishes feasibility and correctness on the
declared cases, not improved tournament strength or broad coverage of draws.

## Integration direction

Prefer feeding certified repetition into the search's terminal values over
overriding a final move after safety checks. Source inspection located the seam:
`_rust_expand_and_seed` receives fresh native child nodes before evaluation and
regret seeding. A separately built native primitive could atomically mark
unexpanded matching descendants as exact zero-value terminals, leaving existing
royal terminals intact. The current root itself must not be counted as a fresh
third occurrence; only descendants are newly visited.

This requires its own frozen opt-in implementation and preregistered tests:
default-off parity, certificate endpoint/digest validation, full initial-support
provenance, no use of retained/partial singletons, no stale history after reset,
terminal priority, leaf seeding and CFR payoff-oracle agreement, cancellation,
and full-controller private-history replay. Once integrated, neither Stockfish
evaluation nor later expansion may overwrite an exact draw value. Existing
guard stages should receive the corrected search rather than be bypassed.

The current 72-game Sketch5 cohort retains its existing source and flags.
No native integration, safety games or default promotion follows automatically
from this passive gate.

## Evidence

- [Registered protocol](../benchmarks/plans/local-misty-indexed-repetition-2026-11-11-v1.json)
- [Indexed implementation](../benchmarks/misty_repetition/indexed_reply.py)
- [Gate](../results/local-misty-indexed-repetition-2026-11-11-v1/gate.json)
- [Mechanism contracts](../results/local-misty-indexed-repetition-2026-11-11-v1/contracts/result.json)
- [Post-prediction referee audit](../results/local-misty-indexed-repetition-2026-11-11-v1/audit/result.json)
- [Independent completion review](../results/misty-indexed-repetition-terminal-review-2026-11-11.json)
- [Preserved failed full-enumeration version](misty-repetition-reply-2026-11-11.md)
