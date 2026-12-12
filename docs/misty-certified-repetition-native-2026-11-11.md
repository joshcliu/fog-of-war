# Certified repetition inside native search

The isolated V2 build passed its registered native and expansion-seam tests.
This is a correctness mechanism qualification, not a playing-strength result.
At this native qualification, no playing controller enabled it, no new games
ran, and no default changed. A subsequent default-off
[controller integration](misty-certified-repetition-controller-2026-11-11.md)
passed its private lifecycle and real-evaluator checks; a separate targeted
reply-expansion experiment failed its gate. Neither has strength games.

The motivating B White 82810002 game ended in repetition while seven material
points ahead. Its late belief was an exact singleton, so its own private history
could certify the repeating position. A prior diagnostic found the draw, but
search still needed a way to value it correctly.

The new scoped hook checks newly expanded descendants against positions with
two independently witnessed prior occurrences. It requires a current exact,
complete, never-truncated singleton and a matching search root. It does not
infer an exact state from a retained singleton, read referee truth, change a
final move, or bypass the existing safety checks. The native transaction
validates every requested child before changing any of them, then makes each
certified draw a zero-value terminal. Later evaluator scores cannot overwrite
that value. King captures and capturable-king termination take precedence.

## Failure preserved and repaired

V1 built and passed default-off parity, seed preservation and the counterfactual
oracle. Its draw contract then failed: structural `expand_node` recomputed
termination from king presence and could expand a newly certified draw again.
The study stopped before its private replay stage and before any games.

V2 adds an explicit early return for `certified_draw`, uses a new build/output
and fresh diagnostic seeds, and repeats the full qualification. The failed V1
source, binary, logs and protocol remain preserved. This was a defect in the new
integration, not evidence that the current arena bot was reopening draw nodes.

## Results

- Exact default-off native parity against the frozen parent passed.
- Existing seed-preservation and counterfactual-payoff oracle regressions passed.
- Both perspectives matched an independent terminal-utility tree over eight
  solver passes; repeated seeding kept draw utilities at zero.
- Thirteen invalid/nonfresh transaction cases rejected without mutation,
  including stale FEN, duplicate IDs, seeded/expanded children, king terminals,
  and unsupported combinations with information-cost adjustments.
- The actual Python expansion/evaluation seam preserved the draw despite a
  deliberately favorable constant evaluator, for both colors. Context cleanup,
  wrong-engine/root/history rejection and deadline cancellation passed.
- All 30 preregistered private streams were replayed: 87 exact queries among
  1,344 decisions, two with repeated keys. Two-ply native expansion marked one
  draw node at the motivating ply 106 and no false certificates. The maximum
  query took 47.6 ms, including native expansion and the evaluator stub. This is
  not real Stockfish timing and is not comparable to the earlier index-only
  0.774 ms measurement.
- The independent terminal review verified 145 protocol pins, generated source
  and binary hashes, all completed stages, exact parity and the result claims.
  Only the native implementation and its Python expansion seam differ from the
  parent source.

The known rook-shuffle hit is development evidence. It does not demonstrate a
forced win from an alternative move or broad coverage of repetition draws.
Full fifty-move handling is outside this patch. The next required step is a
separately registered full-controller lifecycle test: private certificate
publication before search, committing only the actual chosen action, reset and
exception cleanup, fixed-work default-off parity, and real evaluator timing.
Linux qualification and fresh safety/strength games must follow before release.

Evidence: [V2 protocol](../benchmarks/plans/local-misty-certified-repetition-native-2026-11-11-v2.json),
[terminal review](../results/misty-certified-repetition-native-review-2026-11-11.json),
[V1 failure](../results/local-misty-certified-repetition-native-2026-11-11-v1/draw-contracts/failure.json).
