# Compact backup: what the losses show

The completed V3 screen scored **10/24 points (9W/2D/13L)** against frozen
Linux Adaptive, with zero forfeits or clock anomalies. It did not meet the
15-point gate. The backup produced evaluated actions for all 211 main-search
failures, but that engineering success did not establish stronger play.

This review covers all eight games in which the backup activated: two wins and
six losses. The other sixteen games scored 8/16 without using the backup.
These are selected subgroups, not an ablation: depletion occurs in different,
often difficult positions. Neither the 2/8 subgroup score nor the overall small
screen proves the backup causes worse play.

## Evidence and limits

- Original games and metrics: `results/sketch5-compact-belief-2026-10-28-v3`.
- [Frozen diagnostic protocol](../benchmarks/plans/sketch5-compact-forensics-2026-10-28.json).
- Diagnostic output: `results/sketch5-compact-forensics-2026-10-28`.
- Structured findings: `posthoc-review.json` in that output directory.
- Reproducible post-processing: `benchmarks/compact_belief/review.py`.

The bounded Sketch5 diagnostic replayed each of the eight private histories and
examined the first and last three backup decisions: 32 positions, 2,476 completed
scenario evaluations, no deadline interruptions. Only observations and the
player's own recorded moves entered the probe. The independent referee audit
used full boards afterward, checking domains, counts, visibility and legal actions.
All 32 true states remained within the checked abstraction constraints.

Production did not save the sampled boards or action scores. The diagnostic used
one preregistered new proposal seed per position; it does **not** reproduce the
original random samples or explain their exact rankings. Its choices differed
from the played move at four of the six final losing positions. That demonstrates
sensitivity to the sample realization, not a measured rescue probability or a
claim that those whole games would be won. The two winning private streams were
included under the same selection rule.

## 1. Retaining possibilities is not enough to retain useful information

At five of the six losing endpoints, most non-pawn enemy types were allowed on
roughly 50–55 squares. The tracker conservatively expands each type's may-move
set, but drops the correlation that only one opposing piece moved that turn.
It also drops identity and historical path correlations. The result includes
the actual board while admitting many unrelated hypothetical arrangements.

All six losing endpoints had **zero certified-safe actions** under this broad
map. Five nevertheless had immediate king-safe actions on the actual board.
That latter fact is hindsight, not information available to the bot. In game
84410 Black, no action avoided immediate king exposure at the final position;
the decisive problem occurred earlier.

Across all 211 backup decisions, 124 had at least one safety certificate. The
guard is useful sometimes; it loses discrimination as the domains spread.
Conservative promotion allowances also create hypothetical extra pieces in
some sampled boards. Those allowances are not observations or probabilities.

## 2. A concrete private-history deduction is missing

In **84404 White, ply 80**, White had just played `g4xh5`. On the next observation,
the white pawn disappeared from h5. En passant could not explain that loss, so
some enemy capturer had to occupy h5 immediately afterward.

The implementation only adds a required landing square when a **non-pawn** own
piece disappears. It skips every lost pawn to avoid mishandling en passant. That
throws away a valid deduction here: the diagnostic recorded no required square,
and only **2/80** generated boards occupied h5 at all; only **1/80** placed the
actual rook there. White played `Kg3-h4` and became capturable by that rook.

[Inspect White's private view before the move](http://127.0.0.1:7980/?game=results%2Fsketch5-compact-belief-2026-10-28-v3%2Fmatches%2Fscreen-84404%2Fgame%2F84404-white.json&ply=80&view=white).

This is an actionable omission in the knowledge update, not evidence that a
larger random sample solves the problem. The correct deduction is enemy
**occupancy**, not necessarily its piece type. White was already a bare king
against rook and knight; avoiding this immediate capture is not a claim of
winning the game.

## 3. The sampled worst-case term becomes constant

The score is `0.8 * ordinary_mean + 0.2 * sampled_minimum`. At every final losing
position in this diagnostic, **every legal action had sampled minimum -1**.
Once that happens the second term is identical for all moves, so it provides no
relative safety preference. Choice is determined entirely by the ordinary mean
among actions that passed the certificate filter, or all actions if none passed.

The inherited evaluator maps centipawn scores through `tanh(score / 600)` and
assigns actual immediate terminal losses -1. In already lost conventional-chess
positions, nonterminal evaluations can also be extremely close to -1. For
84404 White, several moves differed only around the ninth decimal place despite
different sampled immediate-loss counts. No numerical crash occurred; the
objective has very little separation between survival and a bad static score.

This is a limitation of our aggregation and leaf-value meaning. It does not
show that Stockfish calculated the complete hypothetical boards incorrectly.
Counting sampled immediate losses separately may help, but those sample counts
are also not calibrated probabilities and a blanket minimax rule would remain
overly conservative when the domains admit threats everywhere.

## Concrete losing endpoints

“Present in samples” counts the actual attacker type on its actual square in the
new diagnostic's 80 boards. This is post-hoc coverage, not the original game RNG.
Other hypothetical attackers can still make a move terminal in those boards.

| Game / side | Ply / played move | Hidden actual attacker | Present in samples | Immediate safe actions on actual board |
| --- | --- | --- | ---: | ---: |
| 84403 White | 118 / Kg2-f2 | Bishop c5 | 0/80 | 5 |
| 84404 White | 80 / Kg3-h4 | Rook h5 | 1/80 | 3 |
| 84406 White | 48 / Ke1xf2 | Rook f8 | 10/80 | 4 |
| 84406 Black | 131 / Kd6-d7 | Rook d4 | 2/80 | 6 |
| 84408 Black | 105 / Kf8-g7 | Pawn f6 | 5/80 | 8 |
| 84410 Black | 67 / f7-f6 | Knight g5 | 5/80 | 0 |

In **84406 White**, the bot had 215.5 seconds left and took a visible pawn with
its king, exposing it to a hidden rook on f8. `Qc2xf2` and three king moves avoid
immediate capture on the actual board. The diagnostic contained that rook in ten
boards and assigned terminal losses to the played action in 26/80 scenarios,
so this is not simply an inability to represent the threat. The regenerated
choice was `Ke1-d2`, but we cannot attribute the original choice without its
original samples. White still had a material advantage by conventional piece
values, making this case more informative than a bare-king endpoint.

[Inspect that private decision](http://127.0.0.1:7980/?game=results%2Fsketch5-compact-belief-2026-10-28-v3%2Fmatches%2Fscreen-84406%2Fgame%2F84406-white.json&ply=48&view=white).

In **84406 Black**, the diagnostic chose the same losing `Kd6-d7` as production.
The actual rook on d4 appeared in just two boards; other actually safe squares
looked worse under the generated scenarios. More cautious scoring alone does
not guarantee the right choice when the relative scenario weights are wrong.

## Compute was available

The median production backup took **0.041 seconds**, maximum **0.261 seconds**.
All 211 completed without interruption; the code stops after its fixed batch of
up to 64 ordinary and 16 stress boards. Final losing decisions had roughly
215–283 seconds still on the game clock. More available time would not make
this implementation sample beyond that batch. Increasing it could reduce
sampling noise, but cannot repair forgotten constraints or calibrate its weights.

## Recommended next step

First isolate the missing capture-occupancy inference: when a uniquely missing
own pawn cannot have been captured en passant, require a compatible capturer on
its square. Test both colors and the en-passant exception, then measure constraint
retention and threat coverage on new private traces. Do not infer the capturer's
type without additional evidence.

Separately, test retaining a small set of recent transition constraints or
weighted location beliefs to keep the abstract domains informative. Then compare
an explicit immediate-capture-risk term and sequential sampling within the
existing time budget. These are separate hypotheses; changing all three together
would obscure what worked. No new candidate, game batch, confirmation, default
change or automation restart was made during this analysis.
