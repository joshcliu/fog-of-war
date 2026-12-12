# Completed Linux cohort: exhaustion versus accepted king risk

The authenticated Sketch5 session was verified on November 7. The original
five-opponent cohort and its independent completion audit are closed. The
candidate scored 16/24 against Adaptive, 14.5/24 against auxiliary recovery,
13.5/24 against opening Misty, 12/24 against Resolve, and 14.5/24 against
Idle Budget. There were no technical failures. None reaches the five-opponent
goal; no confirmation or promotion follows.

This follow-up reconstructed all 120 games and examined all 5,830 candidate
decisions. Recorded private guard counts were extracted separately from
post-decision referee outcomes. The read-only job ran on Sketch5 under source
and compute locks, pinned CPU affinity and memory limits. Six contract checks
passed. It used 2.50 seconds and about 60 MB peak process-tree RSS, with no new
games or changes to any bot. A subsequent closed-artifact inspection verified
382 input hashes and the decision/outcome accounting.

## What the losses show

| Final-decision condition | Losses |
| --- | ---: |
| Nonempty belief and a completed, positive king-danger estimate | 32 |
| Empty belief and an emergency move | 6 |
| Completed estimate of zero immediate king danger | 0 |

Across all decisions, 5,259 chosen moves had a completed zero-danger estimate;
none immediately lost its king in this cohort. This does not establish that a
zero sample count is universally safe or that the belief contains every possible
world. Earlier cohorts did contain zero-estimate losses.

Of the 32 losing searched moves, 23 already minimized the recorded immediate
danger estimate, including ties. Nine had an alternative with a strictly lower
estimate; only one had an alternative estimated at zero. No counterfactual game
was played, so those alternatives are not recovered wins. In particular, the
older risk-table study found that minimizing estimated danger can both prevent
and introduce actual immediate losses.

There were 11 games with any emergency decision, nine of them losses. Thus 29
of the 38 losses never used an emergency decision, and three games recovered
from an earlier emergency before their final searched move. These counts
distinguish an empty belief at the ending from earlier depletion and from a
nonempty but misleading belief.

## A concrete accepted-risk example

Against Adaptive, seed 72120104 White, ply 46, the bot chose `Kg2xf3` to take a
visible rook. Its entire retained belief comprised 257 boards, with complete
enumeration and no prior pruning. The independent king scan found immediate
danger in 42/257 boards, about 16.3%. Other moves had zero immediate danger in
that support.

The search valued the capture at +0.563; the highest-valued zero-risk alternative
was `h2h4` at -0.506. The final guard only substitutes a zero-risk move within
0.2 of the best search value, so it deliberately retained the capture. The two
more expensive commit guards did not finish on that turn. Postgame truth showed
a second, hidden rook on f7 defending f3, causing the loss.

This example is a value/risk tradeoff, not proof of a missing-board failure or
an incorrect probability. It motivates checking the search's values and earlier
decisions. Removing the value tolerance would be a new policy hypothesis and
requires separate validation; it must not be labeled a proven bug fix.

## Separate negative tactical diagnostic

A preregistered exact-singleton query selected the first two losses and first
win against each opponent, then inspected the final eight own turns with complete
singleton support and no earlier pruning. Only three turns qualified, all in one
winning Resolve game. None of the chosen moves had a certified irreversible
opponent forcing reply. All three inferred piece placements matched postgame
truth. That check compares piece placement, not every historical board field.

This narrow negative result provides no basis for adding another tactical guard.
The filters were not widened or rerolled after observing it.

## Consequence for ongoing work

Keep the separate 24-game Mac seeded-transfer-order comparison unchanged until
completion and independent review. It tests a demonstrated enumeration-order
bias, with unchanged capacities, root count and time budget; its results must
remain separate from Linux scores. The present census supports inspecting
earlier transitions into states where every move has positive danger, alongside
the six empty-belief endings. It does not support attributing all losses to
fallbacks, uniformly increasing compute, or discarding all favorable worlds.

All frequencies here are descriptive for an adaptive, correlated cohort. Guard
fractions are not calibrated posterior probabilities. Independent root/referee
comparisons found no discrepancy in eligible final decisions where every unique
retained root was logged and scanned; they do not reconstruct larger unlogged
guard samples. Defaults, arena submission and frozen artifacts remain unchanged.

## Earlier material deterioration

A separate registered, read-only follow-up extracted private material estimates
and the beginning of the final uninterrupted run of turns where every supported
action had positive estimated king danger. Private trajectories were saved and
hashed before joining actual-board material for postgame accounting. All five
contracts passed; closed inspection verified 383 pinned inputs. No bot decisions
or new games were executed.

Of the 38 losses, 37 were materially behind at their final decision. Thirty-one
ended in an uninterrupted all-actions-positive-danger run; 30 were already behind
when that run began. At those onsets, average sampled material balance was -8.17
pawns versus -8.74 on the actual board (pawn 1, minor 3, rook 5, queen 9). Thus the
saved worlds usually already represented a substantial disadvantage. This does
not identify the first avoidable error or certify that the belief was complete.

A second inventory applies the earlier material-survey convention to all 120
games: at least 300 cp lost over our move and the opponent's reply, followed for
four plies. The 38 losses contained 145 such events; 44 had recovered by four
plies, while 74 still showed a drop of at least 300 cp. Of those 74, ten occurred
on emergency moves and 22 had an incomplete optional guard. The eventual attacker
appeared at its future origin in at least one saved search root in 49 events.
These categories overlap; attacker presence is neither a calibrated probability
nor proof of a legal attack in that world. Sixteen events involved an opponent
promotion. Winning games also contained 17 persistent drops, so a material drop
alone is not a blunder verdict.

This supports a bounded policy experiment alongside the unchanged belief-order
screen. The existing catastrophe guard relaxes its severity-weighted threshold
from 12 to 96 cp as reported belief size rises from 100 to 800 boards. Reported
size can be truncated and does not measure confidence. The isolated candidate
keeps the existing severity calculation and 12 cp base but caps this multiplier
at one. It is not a claim that 12 cp is optimal. A preregistered saved-root proxy
comparison must show changed choices with lower flagged material risk and no
increased immediate king risk before any separate full-controller safety work.
See [fixed material-budget protocol](fixed-material-budget-2026-11-07.md).

## Full-cohort guard-composition follow-up

An additional closed-log census compared every completed material and
catastrophe override with its input and the actually published move, using the
same completed independent king-risk table. All 388 source/input pins from the
preceding proxy protocol were checked. No engine or counterfactual was executed.

The material guard changed 504 decisions and increased measured immediate king
risk in 29; 11 increases remained after later stages. The catastrophe guard
changed 128 decisions and increased risk in 22; nine remained. Those 20 stage
records cover 18 distinct decisions. None began with zero measured king risk.
Only one was the final decision of a lost game: Idle Budget 72120503 Black,
ply 113, changed `g5e6` (116/1000) to `e5d7` (118/1000). Such a small sampled
difference does not establish that the original move would have saved the game.

This limits the priority of another guard-composition patch: the mechanism is
real, but it appears too rarely in this cohort to explain the general deficit.
The separate Mac cohort's zero-to-positive example remains valid evidence, but
must not be generalized to every loss. The next bounded hypothesis therefore
examines the [root search objective](dual-root-search-2026-11-07.md), preserving
the rejected material-threshold result and the unchanged belief-order screen.

Evidence:

- [Risk protocol](../benchmarks/plans/sketch5-king-risk-census-2026-11-07-v1.json)
- [Risk census](../results/sketch5-king-risk-census-2026-11-07-v1/audit.json)
- [Closed inspection](../results/coverage-followup-2026-11-07/king-risk-closed-review.json)
- [Terminal decision table](../results/coverage-followup-2026-11-07/king-risk-terminal-table.json)
- [Private forecasts](../results/sketch5-king-risk-census-2026-11-07-v1/analysis/private-forecasts.json)
- [Separate referee outcomes](../results/sketch5-king-risk-census-2026-11-07-v1/analysis/realized-outcomes.json)
- [Singleton diagnostic](../results/sketch5-sharp-belief-tactics-2026-11-07-v1/audit.json)
- [Earlier risk study](misty-risk-calibration-2026-11-04.md)
- [Onset protocol](../benchmarks/plans/sketch5-risk-onset-material-2026-11-07-v1.json)
- [Onset closed inspection](../results/coverage-followup-2026-11-07/risk-onset-closed-review.json)
- [Material-event inventory](../results/coverage-followup-2026-11-07/roster-material-events.json)
- [Full Linux risk-pipeline census](../results/coverage-followup-2026-11-07/linux-risk-pipeline-census.json)
