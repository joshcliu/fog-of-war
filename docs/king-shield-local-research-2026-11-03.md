# Quiet king shields: local mechanism and controller validation

The opt-in quiet king-shield rule passed its registered historical mechanism
gate and local controller checks. It prevented two additional immediate king
captures in two separate validation histories, with no newly exposed kings.
Short branching continuations showed both a useful tactical save and substantial
limitations. This is not evidence of higher full-game strength or restored belief.
The frozen incumbent, native runtime, defaults and prepared Linux cohorts are unchanged.

## Rule and scope

The existing private emergency heuristic sometimes moves a piece for a small
development bonus even though that piece blocks a possible hidden sliding attack
on its king. The development example is Ne8-d6 with Kg8 and fog beyond d8.
The heuristic sees no visible attacker. A post-decision audit reveals Qb8.

The new rule first runs the unchanged private scorer. For quiet non-king moves,
it projects current known pieces and squares, then traces each direction from the
own king. A ray reaching fog without a known blocker represents a **possible**
hidden sliding attack, not an inferred attacker or calibrated probability.
If the selected quiet move opens a new such ray, the rule picks the parent-ranked
quiet alternative opening no new rays and with no worse visible-danger tiers.
If none exists, it retains the parent. Captures, promotions, king moves, castling
and visible king captures retain the original decision. Expiry retains the completed
parent choice. No numerical penalty was fitted.

Only emergency selection changes. No complete world is fabricated, no false
certainty is injected into the native belief, and legal actions and history remain
unchanged. This does not combine the failed capture-fact, shadow-belief or strict
reconstruction experiments.

Implementation: `benchmarks/misty_king_shield/policy.py`, `controller.py`, `adapter.py`.
The independent adapter requires `--king-shield` plus the frozen idle-budget flags.
Without it, the adapter delegates to the existing resilience adapter. The enabled
controller copies the parent's turn path with only the emergency selector changed;
a structural check detects any additional drift. No frozen parent source changed.

## Registered historical diagnostic

Protocol: `benchmarks/plans/macos-misty-king-shield-2026-11-03-v1.json`.
Output: `results/macos-misty-king-shield-2026-11-03-v1`.

All 208 histories and 356 emergency decisions were included. The policy received
only delivered private observations and own recorded moves. Both arms' decisions
were sealed before a separate process used referee boards to audit one-ply king
captures. The 100-game validation source is a different, older auxiliary-recovery
cohort, but these are historical games previously inspected for other questions;
it is not prospective strength validation.

| Historical group | Decisions | Changed moves | Immediate exposures, off → on | Additional avoidances | New exposures |
| --- | ---: | ---: | ---: | ---: | ---: |
| 108 development histories | 132 | 16 | 10 → 7 | 3, all in one game | 0 |
| 100 validation histories | 224 | 8 | 15 → 13 | 2, in two games | 0 |

The three development corrections are correlated turns 61, 63 and 65 of
1652107Black, not three independent wins. The two validation examples:

- **81007Black, ply 57:** b7-b5 removes a pawn shielding Kf7 from the west.
  Private information identifies the newly open ray toward unknown a7. Keeping
  the pawn with g5-g4 avoids the actual hidden Ra7-f7 king capture.
- **81016Black, ply 85:** f7-f5 opens Kg8's southwest diagonal toward unknown e6.
  Choosing a4-a3 keeps the shield. The audit reveals Bd5-g8 as the immediate threat.

Six other validation changes avoided no immediate actual attack. This can be a
cost of conservatism, not an extra benefit. The earlier recorded bot actions are
descriptive references; the controlled comparison is the same private scorer
with the shield rule off/on.

Regression checks covered 128 generated private decisions, exact default-off
parity, king-capture priority, castling/promotion/en-passant scope, second blockers,
fully known rays, and deadline retention. All 712 off/on policy evaluations
completed; the maximum measured time was 2.82 ms under a shared 20 ms allowance.
All 322 registered file hashes were reverified after completion.

## Controller integration and preserved harness failures

Final protocol: `benchmarks/plans/macos-misty-king-shield-integration-2026-11-03-v3.json`.
Final output: `results/macos-misty-king-shield-integration-2026-11-03-v3`.

V1 stopped because the test required `source=search_checkpoint` after expiry of
the search budget. The frozen solver can instead return its saved 64-iteration
solution and finish normal commit within the final deadline. V2 corrected that
assertion and added a separate final-commit expiry test. That test successfully
retained a legal completed move, but the report writer expected a risk table that
had not yet been computed. V3 permits absent risk-table telemetry only in that
early-commit-expiry case and asserts the selected move equals the last published
commit. Both failed versions, logs and source snapshots remain preserved.
Each harness revision used fresh generated seeds. The candidate was unchanged.

All 16 V3 subprocess attempts passed:

- Structural isolation and default-off delegation.
- Exact healthy-search fingerprints across parent, disabled and enabled paths:
  selected move, roots, policy, iterations, nodes, RNG and completed risk table.
- Search-budget expiry preserves the completed 64-iteration solution.
- Final-commit expiry returns the published legal move, with its current snapshot.
- Eight branching continuations from four historical private-history anchors.
- Two official-referee wire checks, one per color, 12 plies each at 20+0.2.

The continuations deliberately inject an empty native support once at the anchor,
then use the real controller to process subsequent divergent observations and own
moves. The opponent receives its own private observations and uses the frozen
emergency heuristic with seeded tie breaking. These are engineering simulations,
not naturally observed recovery rates or complete tournament games.

| Anchor | Parent continuation | Shield continuation | Interpretation |
| --- | --- | --- | --- |
| 1652107Black, ply 61 | King captured after 2 plies | King captured after 4 plies | Shield delays loss; captor later replaces the shield |
| 81007Black, ply 57 | King captured after 2 plies | Captures opponent king after 5 plies | A concrete tactical save under this diagnostic opponent |
| 81016Black, ply 85 | King captured after 2 plies | King captured after 4 plies | The safe quiet alternative disappears next turn |
| 81050White, ply 56 | Captures opponent king after 5 plies | Both kings alive at 12-ply cap; promotes a pawn | Conservatism can delay an attack; not scored as a draw |

There were 19 emergency decisions across these branches; maximum controller
decision time was 1.20 ms. The two wire checks added 24 ordinary decisions.
All processes used the compute lock, nice 10 and a 6 GiB process-tree watchdog;
the largest observed process tree was approximately 1.06 GB. Native and Stockfish
hashes and all 53 integration file hashes passed the completion audit. Local
Stockfish/macOS results are not Linux strength evidence.

## What the continuations teach us

In the first line, Qb8 captures Ne8 after we preserve it. Our next observation
shows that our knight vanished, but the captor is still hidden. The current
heuristic then plays h5-h4 and loses to Qe8-g8. We have useful private information:
after a normal capture of a non-pawn, **an enemy piece must occupy the disappeared
piece's square**, even when its type is unknown. The present scorer discards that
occupancy fact. A separately registered follow-up could represent the possible
captor types and their attacks for one turn, without claiming a known queen or
inventing a full posterior. En passant and promotions need explicit treatment.
This is a design hypothesis, not an implemented fix or a passed gate.

In the second delayed loss, a4-a3 is captured and the quiet alternative disappears.
The guard then falls back to f7-f5 because its scope excludes king relocation.
A broader defensive policy would need to evaluate king escapes or information
gathering, while the slower attacking line warns against indiscriminate safety
penalties. Neither extension should be silently bundled with this validated rule.

## Status

The rule is ready for separate Linux integration/safety validation when capacity
permits. No strength screen was launched or existing cohort changed. At 22:30 UTC,
Sketch5's SSH session worked and no research worker was live, but load1 was 549.11
and CPU pressure avg10 was 44.46%, exceeding the registered 192/10% limits.
All local jobs finished. Both automations remain paused.

Audit record: `results/misty-king-shield-review-2026-11-03/completion.json`.
The overall ≥18/24 opponent-suite goal remains active and unverified.
