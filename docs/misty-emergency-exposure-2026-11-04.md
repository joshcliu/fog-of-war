# Emergency exposure diagnostic — November 4, 2026

The independent offline diagnostic failed its usefulness gate. No playing
controller, frozen candidate, default, or release package changed.

The motivating repair-study loss had two apparently safe king escapes. The
existing richer fallback chose `Kg8xf7`, capturing a visible queen but exposing
the king to a hidden rook. `Kg8-h8` avoided the immediate loss. The old quiet
king-shield rule explicitly excludes king moves and could not address this case.
This is one known development example, not evidence that a new rule wins games.

## Registered policy and controls

The separate policy intervenes only when the original raw emergency action
leaves the king certainly capturable by a visible attacker along a known clear
path. It preserves immediate king captures. Among legal evasions, it first
prefers those without possible visible attacks, then minimizes the number of
unseen squares that could geometrically hold an immediate attacker. Known
occupied squares block slider rays; knight origins are included. These counts
are warnings, not posterior probabilities or certified safety.

The comparison uses the same visible-safety tiers with a UCI tie-break, and
also the unchanged richer emergency policy. All choices use only recorded
private observations and own actions. A deadline retains the original action;
no partially ranked override is accepted. Each call gets at most 20 ms or 2%
of the recorded turn budget. No search, belief, timing, or live binary changes
were made.

The fixed sample is both players in the third and fourth balanced pairs of
each completed timing arm: 12 games, 24 private streams. Selection ignores
outcomes and is disjoint from the development case and preceding forcing-proof
diagnostic. These are historical research games, not globally unseen games.
Selections were sealed before the separate referee-board audit. The gate
required at least four activations, incremental avoidance of immediate loss
in at least two distinct games, and no introduced immediate loss against
either control on activated turns.

## Results and preserved failure

- 1,162 recorded decisions; 14 raw emergency decisions.
- Zero certain-visible-danger activations, against the required four.
- Zero incremental improvements; usefulness gate failed.
- The raw and exposure policies each left two immediately capturable kings.
  The richer control avoided both immediate losses. This does not establish
  saved games: subsequent play would differ.
- All ten development/contract groups passed, including default-off parity,
  cancellation, color reflection, unknown rays, en passant, castling and
  promotion. All private-history, legality and elapsed checks passed.
- Maximum measured policy time was approximately 0.040 ms on this Mac.
  No Linux overhead or whole-turn integration has been measured.

In parent White's conservative 2123103 Black game at ply 66, the raw move
`Ka1-a2` lost immediately while the richer control selected `Bf3-b7`. In
parent Black's conservative 2123104 White game at ply 85, raw `Kg8-f7` lost
while the richer control selected `Kg8-f8`. Neither observation exposed a
certain visible attacker, so the registered exposure rule retained the raw
move in both cases. This is evidence that its trigger did not cover these
losses, not evidence that the geometry ranking itself is beneficial or harmful.

V1 stopped at the first emergency while recording its result: the private
export omitted the reporting `gameId`. The failure, source snapshot and
development checks are preserved. V2 adds that metadata and validates every
case before policy execution. It uses the identical policy hash, cases,
budgets and thresholds; this deterministic runner repair is not independent
validation. No outcomes were audited in V1.

The failed gate means no integration, games, expanded traces or tuned weights
follow from this study. A broader emergency policy would need a new rationale
and fresh validation, particularly because older bundled emergency/guard
candidates failed their strength screens. The live seed-only/combined solver
repair cohort continues unchanged.

Evidence: [V2 protocol](../benchmarks/plans/macos-misty-emergency-exposure-2026-11-04-v2.json),
[audit and all decisions](../results/macos-misty-emergency-exposure-2026-11-04-v2/audit.json),
[sealed selections](../results/macos-misty-emergency-exposure-2026-11-04-v2/selections.json),
[V1 preserved failure](../results/macos-misty-emergency-exposure-2026-11-04-v1/progress.json).
