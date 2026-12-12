# Capture facts and emergency-policy regressions — November 3, 2026

The new capture-fact candidate made correct deductions but **failed its usefulness
gate**: it changed zero emergency actions in 108 historical games. A separate
audit exposed a concrete weakness in the existing private emergency policy:
moving a shielding knight for a small development bonus can uncover a hidden
queen's attack on the king. Neither candidate has new strength evidence.

## What the older methods actually contributed

The auxiliary-recovery bot's 58/100 result was inconclusive (paired interval
49–67%). It transfers a completely updated, validated **modeled pool** into the
main tracker; it does not reconstruct a belief from an arbitrary partial board.
The [100-game review](4096-experiment-inventory-2026-10-28.md) recorded 24 transfers
and 224 fallback decisions. That mechanism still depends on a surviving model.

The compact scenario-search bot scored 10/24, failing its screen. Its
[forensics](compact-belief-loss-analysis-2026-10-28.md) found broad piece domains,
lost transition correlations, missed pawn-capture occupancy deductions, and
saturated worst-case leaf values. Representing more possibilities did not make
their relative weights informative. The older rook/queen-only capture-history
guard scored 12.5/24 and also failed its strength gate. Those results remain
separate and unchanged.

This study tests a smaller deduction on Misty's existing private emergency
policy, without adding sampled boards or any of the failed reconstruction methods.

## Exact one-transition facts

If exactly one own non-king piece disappears during an opponent turn and a
previously visible enemy piece's origin is now visibly empty, that identified
piece must have made the capture. The candidate checks movement geometry, known
blockers, consistency of common known squares, and the hidden landing. En passant
uses the recorded own double push to distinguish the landing from the victim's
square. Hidden promotion with unknown promoted type is refused.

Once the move is uniquely determined, all previously known squares unaffected
by that move remain known for this decision, even if they leave the current
visibility mask. The candidate enriches only the emergency scorer's knowledge
view. It keeps the actual observation, legal list, main belief and history intact.
Every inference expires before the next move; no probabilities or complete
compatible-board claim are attached to these facts.

An official-rule synthetic example has an enemy knight moving d4xf3 while our
bishop on e3 continues to see d4 become empty. The captured rook on f3 disappears;
the knight is now hidden and attacks our king on h2. The base emergency heuristic
chooses Be3-d4 for development, leaving the king capturable. The fact-enriched
policy chooses Kh2-h1 and avoids that immediate capture. This is a correctness
example, not a natural-game strength result.

The regression sweep checked 4,605 official one-ply transitions, producing 34
inferences and validating 271 added square facts. Color symmetry, en passant,
ambiguous promotion refusal, default-off parity, expired-deadline parity and
nonmutation of actual history passed.

## Complete historical diagnostic

The source cohorts were the previously reviewed 60-game v1 evaluation and the
separate 48-game idle-budget cohort. The latter is historical validation for this
mechanism, not untouched prospective data or a strength evaluation. All cases
and all recorded emergencies were included, without replacement.

Decisions were generated from delivered private observations and own moves, then
sealed. Only a separate audit process read referee boards and opponent moves.
The referee audit checked every added fact, authoritative legal actions and
whether each selected move would permit an immediate king capture.

| Measure | Development: 60 games | Separate historical validation: 48 games |
| --- | ---: | ---: |
| Exact capture inferences | 25 in 19 histories | 24 in 20 histories |
| Recorded emergency decisions | 81 | 51 |
| Emergency decisions with new facts | 5 | 2 |
| Changes versus private emergency policy alone | 0 | 0 |
| Additional immediate captures avoided | 0 | 0 |
| Newly exposed moves versus private policy alone | 0 | 0 |

All **49 inferences and 143 added squares** were correct in the post-decision
audit. Legal-action lists were unchanged. Maximum measured policy call was
0.756 ms, within the 20 ms scoring allowance and 50 ms diagnostic limit.

The gate required inferences in at least two validation histories, at least one
additional immediate king-loss avoidance, zero newly exposed moves and clean
integrity/resource checks. It failed the usefulness condition. Do not integrate
this candidate merely because its deductions are correct. No threshold or seed
was changed, and no second capture-fact batch was run.

## The more important finding: an unmodeled shield

An additional preregistered post-processing audit examined **every exposure-status
change across all 132 sealed emergency decisions**, comparing the existing private
policy with the recorded alphabetical fallback. The new capture-fact policy made
the same decisions as that private policy throughout.

| Group | Recorded move permits immediate capture | Private policy permits immediate capture |
| --- | ---: | ---: |
| Development, 81 decisions | 7 | 6 |
| Separate cohort, 51 decisions | 2 | 4 |

These counts are correlated historical decisions, not counterfactual game losses.
The separate-cohort change consists of one avoidance and three new exposures in
one other game. The three exposures would not all occur in a single counterfactual
game if the first were punished.

The two improvements use visible information correctly:

- **1642109 White, ply 30:** Qd1xe1 captures a visible rook attacking Kg1; the
  recorded a3-a4 leaves the king capturable. This is the earlier development case.
- **1653106 Black, ply 67:** Qf8xf7 removes a visible pawn attacking Kg8; the
  recorded Ra8xa4 ignores it. This avoids one immediate capture, not a proven win.

All three regressions occur in **1652107 Black, plies 61, 63 and 65**. The
recorded rook moves a4-a5 or a5-a4 leave Ne8 shielding Kg8. The private policy
chooses Ne8-d6 for a **0.26 development score**, uncovering the hidden queen on
b8 along b8–c8–d8–e8–f8–g8. Both moves have zero visible-attack penalties, so
the positional score decides. The actual queen's presence is hindsight, but the
private observation already shows the knight as a blocker on a king ray leading
into unknown squares.

[Inspect the private view at ply 61](http://127.0.0.1:7980/?game=results%2Fsketch5-misty-idle-budget-games-2026-11-03-v1%2Fmatches%2Fscreen-parent-1652107-black%2Fgame%2F1652107-black.json&ply=61&view=black).

This is a missing feature of the emergency heuristic, not a failed deduction
about the queen and not evidence that alphabetical play is generally stronger.
The inference extension could not help: no uniquely identified capture occurred
on those turns. The prepared Linux emergency/guard study remains unlaunched and
now has this additional review item; it must not be represented as a validated
improvement.

## Next bounded hypothesis

Measure king-ray exposure using current private facts: when a quiet move removes
the last known blocker between our king and an unknown region, it creates a new
possible hidden sliding attack. That feature can be computed without naming an
unseen attacker, sampling full boards or claiming an attack is certain.

A separate opt-in emergency-policy candidate should compare that exposure
before and after a move, preserve immediate royal captures and responses to
visible attacks, and test whether avoiding unnecessary unshielding improves
choices. Do not add the failed capture-fact feature to that candidate. Freeze
the exact decision rule before testing; avoid fitting a penalty to the observed
0.26 score. Use these three repeated positions only as development cases, then
validate on a different historical cohort and eventually fresh games. No such
candidate or evaluation has launched in this study.

## Provenance and status

Both studies completed locally under the compute lock, nice 10, sequentially,
with a 6 GiB process-tree watchdog. The correctness/private/audit processes took
1.74 seconds combined; the subsequent exposure audit took 0.22 seconds. Peak
observed RSS was 54 MB. All source/input hashes and recorded native hashes matched.
All handles terminated. No production default, frozen artifact, remote job,
automation or published repository changed.

At 22:06 UTC Sketch5 had no live research jobs, load 623.50 and CPU pressure
31.55%, still above unchanged 192/10% admission limits. No Linux strength games
ran. The >=18/24 multi-opponent goal remains active and unfulfilled.

## Evidence

- [Isolated implementation](../benchmarks/misty_capture_facts/README.md).
- [Registered diagnostic](../benchmarks/plans/macos-misty-capture-facts-2026-11-03-v1.json)
  and [failed usefulness gate](../results/macos-misty-capture-facts-2026-11-03-v1/gate.json).
- [Exposure audit protocol](../benchmarks/plans/macos-misty-emergency-exposure-audit-2026-11-03-v1.json)
  and [all five changed-exposure records](../results/macos-misty-emergency-exposure-audit-2026-11-03-v1/audit/audit.json).
- [Completion and provenance audit](../results/misty-capture-facts-review-2026-11-03/completion.json).
