# Where the selected release loses

Two passive audits cover **all 72 games** of the completed submission population
check, including wins and draws. They run no actor, evaluator or new game and
make no policy change. Each is preregistered as a descriptive analysis, with all
291 source/input hashes checked before and after execution. The official referee
reconstructs moves and private observations; full boards and opponent moves are
used only afterward as diagnostic labels.

The separate inventory-conditioned model study continues unchanged on Sketch5.
These analyses do not select its data, checkpoints or thresholds.

## Final decisions: a missing safe action is not always missing belief

All legal actions were evaluated on every saved root of each final decision.
Immediate king danger was independently cross-checked by enumerating legal
opponent king captures. All saved roots matched the actor's private observation,
and their legal-action sets agreed. The table includes all 29 losses:

| Final-decision category | Losses |
| --- | ---: |
| No saved roots / emergency | 5 |
| Chosen move safe in all saved roots, fatal in reality | 3 |
| A zero-danger alternative in saved roots | 2 |
| A lower but still positive-danger alternative | 4 |
| Chosen move tied for minimum danger, all actions positive | 15 |

These are sample counts, not calibrated probabilities. The final position is
selected by the game's ending; this table does not measure how often a policy
faces these cases generally or prove another move would win.

The independently sampled king guard examines up to 1,000 worlds, compared with
at most 32 search roots. Both apparent zero-danger alternatives in the 32-root
table had positive danger in the larger guard sample:

- `population-auxiliary-101220009-white`, ply 112: `Kh5-h4` had 0/32 danger,
  but 53/1,000 in the guard sample. The chosen `Kh5-g4` had 1/32 and 120/1,000.
- `population-misty-idle-101220205-white`, ply 70: `Ke2-f3` had 0/32 danger,
  but 3/1,000 independently. The chosen `Ke2-d2` had 4/32 and 274/1,000.

Those examples motivate calibrated weighting and consistent evaluation over
common worlds; they do not justify treating a 32-root zero as a safety proof.
In two other losses, the action with lowest danger in 32 roots disagreed with
the minimum in the larger sample, which favored the actual selected move.

Only one final losing move had a zero-danger alternative in its completed
independent guard table: `population-misty-resolve-101220105-white`, ply 56.
`Kc1-c2` had 15/1,000 danger and `Nb5-f1` had zero. The latter's search value
was -0.7471, while the best legal value was -0.5254; the gap 0.2216 exceeded the
guard's fixed 0.2 band. Its value was within 0.0734 of the chosen king move, but
the implemented rule compares against the global best, not the chosen move.
This explains the unchanged guard decision; it does not establish a stronger
replacement rule. Prior risk-monotonic correction scored only 12.5/24, and the
separate recovery guard review found that a lower estimated danger could either
remove or introduce danger on the actual board.

## Earlier deterioration matters

The material audit uses the same descriptive definitions as the prior guard
review: a persistent deficit is at least three pawn units for three consecutive
own observations; a large swing is a net drop greater than three units across
one own move and the opponent's reply.

| Measurement | Wins (29) | Draws (14) | Losses (29) |
| --- | ---: | ---: | ---: |
| Ever persistently behind | 1 | 5 | 23 |
| At least five units behind before final own move | 0 | 3 | 26 |
| Games with a large swing | 20 | 12 | 26 |
| Large swings | 31 | 17 | 58 |
| Swings with saved roots | 31 | 16 | 54 |
| Actual reply legal in at least one saved root | 29 | 16 | 41 |
| Actual reply absent from all saved roots | 2 | 0 | 13 |

Of the 26 losing games with a large swing, 23 had their first swing before any
emergency decision, or never used an emergency. In 51 of the 58 losing-game
swings, the eventual opponent mover started on a privately hidden square.

An opponent reply being legal in a saved root does **not** mean the search
expanded or evaluated that reply. Nor is every material swing a blunder:
temporary exchanges appear frequently in wins. For example, in
`population-auxiliary-101220006-white`, the ply-22 bishop move permitted a queen
capture in all 14 roots, but the next own move recaptured that queen. Reporting
only the first two plies would mislabel an exchange as a nine-point gift.

The early persistent deficit in `population-misty-idle-101220210-black` begins
at ply 15 after `...Bd6xe5 Nf3xe5`; the knight was hidden from the actor before
the exchange. Later normal search continued, including a single-world position
with a 168-node tree and 165,568 logged solver iterations. These counters alone
do not establish useful search depth or convergence. The prior controlled-growth
and tactical-refresh screens already failed (9/24 and 10/24); this observation
does not authorize repeating those variants under a new name.

## Consequence for the next step

Belief exhaustion is one failure mode, but terminal fallback prevention cannot
explain or fix most of these losses. Root coverage, the relative weight of
compatible histories, and what opponent continuations are actually evaluated
must be distinguished. The current matched inventory-learning experiment tests
one prediction mechanism; passing it would still require checking its effect on
private-state decisions and full games. No blanket guard, new timing setting or
unqualified neural proposal is added to the release from this posthoc audit.

Evidence:

- `benchmarks/plans/local-submission-final-decisions-2026-11-13-v1.json`
- `results/local-submission-final-decisions-2026-11-13-v1/review.json`
- `benchmarks/plans/local-submission-material-history-2026-11-13-v1.json`
- `results/local-submission-material-history-2026-11-13-v1/review.json`
- `docs/recovery-guard-followup-2026-11-13.md`
- `docs/guard-monotonic-games-results-2026-11-12.md`
