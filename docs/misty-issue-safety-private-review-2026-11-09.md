# Misty issue variants: private safety-game review

These are diagnostic observations from the separately registered safety games,
not a strength conclusion or an amendment to the running candidates. Every
completed game, including losses and emergency turns, remains in its ledger.
The current B/AB protocol is
`benchmarks/plans/sketch5-tactical-refresh-safety-2026-11-09-v2.json`.

The first eight games, all at 30+0.2, closed with B at 3/4 and A+B at 3/4,
zero forfeits. B's first 180+2 game was a loss. Its four-game normal-clock block
and the A+B block were incomplete at this inspection. Earlier A safety scored
3/4 short-clock and 0.5/4 normal-clock; those outcomes are separate.

## Empty-current-output losses

B White, short-clock seed 73630102, had 41 consecutive emergency decisions
from ply 46 through 126 without returning to search. Its six material-loss
windows of at least three points all occurred during emergency play. Its final
Kb1-a1 exposed the king to a hidden bishop on g7. Enumeration was unfinished;
later telemetry also recorded discarded continuations. That is not a completed
proof that no board matches the private history.

A+B White at the same short-clock seed had 12 consecutive emergency decisions
from ply 58 through 80. It entered that episode six material points ahead.
At ply 80 the new enemy queen on c1 was visible, the king was on f1, d1 was
unknown and e1 was visibly empty. It played Ra1-a2 and lost. The rook move did
not address the possible queen ray. The referee board, inspected afterward,
shows that the ray was actually clear. The private observation alone did not
certify the unknown d1 square was empty.

This second case had **no recorded truncation or dropped continuations**.
It had 158,640 input worlds, zero current worlds and unfinished enumeration.
Its clock still showed about 23.3 seconds. At this short clock the ordinary
allowance left approximately 128 ms of belief work on that turn. More tactical
leaf evaluation cannot operate without current roots.

The source chain is explicit: tactical-refresh and Idle Budget inherit
`benchmarks/misty_deadline_contract/adapter.py`. Its initial emergency choice is
`min(legal, key=lambda m: m.uci())`. The searched policy and independent king
guard replace that choice only if usable current support reaches the search
and commit path. These emergency rows have no king-guard table. The separate
visibility-only fallback in upstream `strategies.py` is not called by this
controller when its enumerator has no current output.

This is a known research direction, **not a newly discovered or untested fix**.
`docs/misty-resilience-repairs-2026-11-03.md` records our richer private emergency
policy, and `docs/misty-emergency-exposure-2026-11-04.md` records a later failed
activation gate. Broader emergency/guard combinations also had negative strength
results. The current cohort does not silently add one of them. Any fresh repair
must specify the incremental difference and include their counterexamples.

## First normal-clock B loss: a different mechanism

B White, seed 73630201, lost at ply 81 with one earlier emergency at ply 24;
search resumed at 26. The final move was a fully searched Ke2xe3, not an
emergency or a timeout. White was still ahead by two material points after it.
The newly occupied e3 square was attacked by a hidden rook on e4.

The final belief contained 186 retained current worlds and completed enumeration,
after previous truncation and 1,299,729 discarded continuations. None of the
32 logged roots matched the referee piece placement. This does **not** establish
that the true board was absent from all 186 worlds: the full support was not
logged. Matching piece placement also would not certify full-state equality.

The independent king guard checked all 186 current worlds. It recorded 33/186
immediate-loss cases for Ke2xe3 and several zero-count alternatives. The chosen
move's search value was +0.268; the best zero-count alternative was f5-f6 at
+0.010. The unchanged guard requires a zero-count alternative within 0.20 of
the best legal search value, so the approximately 0.258 gap prevented an
override. The later material/catastrophe stages were incomplete and correctly
kept their input move rather than publishing partially checked proposals.

The depth-4 intervention was active: it published refreshed policies on 39 of
41 decisions. On the final turn its complete batch covered Qd1xd5 and f5-f6,
then 5,983 additional solver iterations completed. It did not refresh Ke2xe3,
because selection occurs at the first completed iteration and requires a common
eligible unexpanded leaf. Activation and more iterations therefore do not prove
that the ultimately chosen move received a deeper value or became safer.

These observations distinguish missing current support, incomplete retained
support, early tactical-batch selection, and final risk/value arbitration.
They do not justify widening the guard after seeing one loss: the retrospective
minimum-risk counterexamples in `docs/misty-risk-calibration-2026-11-04.md`
remain relevant. Finish the unchanged A/B/A+B cohort before tuning or combining
another intervention.

## Evidence

The next closed game, A+B White at normal-clock seed 73630201, was a win after
100 plies with zero emergencies on either side. It published refreshed policies
on 48/50 decisions and finished five material points ahead. The parent lost its
queen after Qc6-e4, Re1xe4 at plies 34–35; the rook was hidden from the parent's
private observation. Its belief was complete and untruncated with 1,327 worlds,
while its material check ran out of its allocated time and retained Qc6-e4.
Thus an emergency policy does not explain this win either. The final parent
Kb7-a7 lost to the rook on a1; all its sampled king-risk alternatives were
positive. A+B's final belief had one exact current world.

The B and A+B White games share seeds but diverged at ply 5 (Nf3 versus d4).
They are different subsequent histories, not a controlled replay of the same
final position. One win against one loss cannot establish an interaction benefit.
At ten closed safety games the normal-clock partial scores are B 0/1 and A+B
1/1, with six registered normal-clock games remaining. The updated complete
closed-record analysis is `private-review-closed-10-games.json` in the same output.

- `results/sketch5-tactical-refresh-safety-2026-11-09-v2/private-review-closed-9-games.json`
  includes both players in every closed game, emergency episodes, material
  windows, final private observations and input hashes.
- `benchmarks/misty_tactical_refresh/private_safety_review.py` reads completed
  records only. It runs no bot, engine or counterfactual simulation. Full boards
  are used after decisions to describe consequences, never as policy inputs.
- Safety V1's pre-game fixture error remains a failed harness run. V2 changed
  fixture projection only; source, real-game endpoint checks, flags and bot
  artifacts are unchanged.

## First normal-clock pair closed for A+B

A+B also won Black at seed 73630201, after 71 plies. Its first normal-clock
pair is therefore 2/2, still safety evidence only. It made zero emergency
decisions and published refreshed policies on 34/35 turns. Its final support
had eight current worlds, completed enumeration and no recorded truncation.
The true piece placement was among its saved roots; Black finished eleven
material points ahead.

The parent's two emergency decisions at plies 54 and 56 were consequential:
a3-a4 allowed ...Rf6xf4 and a4-a5 allowed ...Rc6xc3, losing a bishop and queen.
These were not low-clock turns. Its clocks
were about 141 and 140 seconds, and Idle Budget spent 3.08 and 3.05 seconds
trying to obtain a current world. Both returned unfinished empty output,
with pruning recorded. Search resumed at ply 58 after 2.14 seconds of belief
work found one current world. Recovery came after the large material loss.

The last parent move g5xh6 was searched, not an emergency. Every legal move
had positive sampled king risk at that point; there was no sampled zero-risk
escape for the existing guard to choose. Thus the final king loss alone would
miss the earlier two-turn collapse. This supplies another concrete failure
history, not a demonstration that extra recovery time or a different emergency
policy would have won. Prior failed reserve/recovery studies remain preserved.

The eleven-game closed-record audit is
`results/sketch5-tactical-refresh-safety-2026-11-09-v2/private-review-closed-11-games.json`.
Five normal-clock safety games remain; B's Black game is running unchanged.

## B's first normal-clock pair closed at 0.5/2

B Black at seed 73630201 drew by threefold repetition after 103 plies, with
zero emergency decisions on either side. Black finished three material points
behind. Both sides still had multiple pieces; this is not the bare-king
conversion example from upstream issue #9. Calling the draw a failed winning
conversion would exceed the evidence.

B published 46 refreshed policies in 51 decisions; the other five turns had no
common eligible unexpanded leaf actions. Its final current support had 8,107
boards, unfinished enumeration and previous truncation. The parent had 213
current boards, completed enumeration and no truncation. Both searched through
the ending. The candidate repeated Ng7-f5-g7 while the parent shifted its king
and rook. Final saved roots did not match the referee piece placement on either
side; absence from that sample is not absence from the full retained support.

The complete twelve-game closed-record review is
`results/sketch5-tactical-refresh-safety-2026-11-09-v2/private-review-closed-12-games.json`.
Normal-clock partial scores are B 0.5/2 and A+B 2/2, with zero forfeits and four
registered safety games remaining. This does not select A+B or amend either arm.

## Passive refresh coverage and matched private prefixes

The engine-free twelve-game usage report counts 85 published refreshed policies
in B's 92 normal-clock decisions and 82 in A+B's 85. All published batches
changed at least one leaf. They contained the final action in 35 and 27 cases,
respectively, and a modeled capture candidate in 47 and 48. A batch can affect
the comparison even when it does not include the final move; inclusion also
does not prove that leaf remained unexpanded until final readout. These counts
are activation measurements, not benefits or corrected mistakes.

Median post-refresh iterations were 575 for B and 15,663 for A+B across these
different visited normal-clock positions. To avoid attributing that aggregate
difference entirely to the feature, a second passive review selected **every**
closed B/AB decision with matching stage/seed/color, identical private-history
digest and identical nonempty ordered roots. It selected ten comparisons,
including these five at normal clocks:

| Side, decision ply | Roots | B iterations / nodes | A+B iterations / nodes | Final move changed |
| --- | ---: | ---: | ---: | --- |
| Black, 1 | 20 | 352 / 7,677 | 23,328 / 2,569 | No |
| Black, 3 | 1 | 36,608 / 1,255 | 16,576 / 3,455 | Yes |
| White, 0 | 1 | 143,424 / 159 | 26,752 / 2,606 | No |
| White, 2 | 1 | 80,416 / 431 | 19,872 / 3,284 | No |
| White, 4 | 1 | 23,392 / 2,037 | 18,688 / 3,712 | Yes |

This shows both sides of the intended tradeoff. With 20 roots, the growth limit
left a much smaller tree and more solver passes. In several one-root positions,
soft selection grew a previously small tree and **reduced** the iteration count.
Thus A is not simply an iteration-speedup switch. More passes on an undersized
tree and more expansion without enough solving are different limitations.

These remain recorded contexts, not fresh counterfactual experiments. The
Black-ply-3 budget differed by about 58 ms; other shown budgets were equal to
within 10 microseconds. Host conditions, preceding Stockfish hash contents and
algorithm paths can differ even with equal private roots. No score or iteration
filter was used to choose the matched contexts, and no policy was changed.

Evidence: `refresh-usage-closed-12-games.json` and
`matched-prefix-closed-12-games.json` in the same output directory. Their helpers
read no referee boards and execute no engine. The short-clock usage counts are
kept separately: reserve refusals prevented most optional refreshes there.

## A+B's third normal-clock game was a loss without emergencies

A+B Black, seed 73630202, lost after 74 plies. Both players searched throughout;
A+B published refreshed policies on 33/37 decisions. Its last move Ka8xb7
captured a visible queen and exposed the king to the hidden rook on b3.
This final move is not an example of refusing an available safe escape: all
ten legal actions had positive sampled risk, and nine were capturable in every
one of the 1,000 sampled worlds. Capturing the queen was the sole modeled
chance, with 175/1,000 immediate losses. Its final current support was unfinished
and truncated; none of the 32 saved roots matched the referee piece placement.

The postgame position confirms the immediate trap. Qb7 attacks Ka8, a7 and b8;
the knight on c8 and the legal pawn moves cannot capture that queen or block
its adjacent diagonal to a8. Ka8xb7 loses along the rook's clear b-file. The
king-risk guard had no better actual final escape to select. Earlier material
losses and the opponent's promotion therefore matter more than blaming this
last king move or its interrupted optional material check.

One earlier exact-support loss window is also easily misread: Ke8-d8 at ply19
allowed Nc7xa8, but the knight on c7 was forking the king and rook. The window
alone does not establish that an alternative preserved both pieces. Other
overlapping exchange windows contain recaptures and are not counted as
independent blunders or causal feature failures.

At thirteen closed games, normal-clock partial scores are B 0.5/2 and A+B 2/3.
All games remain forfeit-free; three safety games remain. Evidence:
`private-review-closed-13-games.json` in the same output. No new tactical rule,
guard threshold, scoring weight or recovery feature was introduced.


## B's third normal-clock loss: final commit override, not an emergency

B Black at seed 73630202 lost after 62 plies, with no emergency decisions on
either side. It published refreshed policies on 29 of 31 turns. Normal-clock
partial scores are now B 0.5/3 and A+B 2/3; both short-clock blocks remain 3/4.
All fourteen closed games have zero forfeits. The final two White games have
not started: the same live worker is waiting under the original host-admission
limits, without a restart or source change.

At decision ply29, the complete, untruncated current belief had exactly one
world, and its piece placement matched the referee board. The solver proposed
Qd7-b5; the completed material check changed that to Nc4-a5. White replied
Bg5xd8, capturing a rook. The alternative queen move also leaves that diagonal
open, so the recorded window alone does not show that retaining the solver's
move would have saved the rook. The depth-4 batch covered a7-a5, a7-a6 and
Nc4xb2, not either final contender. There were 16,063 subsequent solver passes.
This is a concrete tactical loss despite correct piece-placement support, and
shows why refresh activation is not equivalent to refreshing the final decision.

At ply61 the solver proposed a7-a6, but the completed material check changed
it to Kb8-b7. The subsequent catastrophe check ran out of its allowance and
retained that move. The independent king guard completed and retained it too:
it recorded 32/1,000 immediate losses for Kb7 versus 65/1,000 for a6, with
values -0.771 and -0.777. Every legal move had positive sampled risk. These are
sample counts, not calibrated probabilities. The material guard uses its own
sample, so these independent counts do not identify its precise internal branch.

Post-decision truth shows a hidden white queen on e4, with d5/c6 empty. Kb7
walks into its diagonal; a7-a6 leaves Kb8 outside all current white attacks.
That establishes a one-ply safe alternative in this actual position, not a
forced win or proof that a different guard would generalize. The frozen source
contains both minimum-king-risk arbitration and hard/material vetoes inside
`_commit_material_check`; its name does not mean it only checks piece trades.

The final current belief had 3,418 boards, completed enumeration and no recorded
truncation. No saved root matched the actual piece placement, but the 32-root
sample is not the entire belief. Thus this is neither documented total belief
loss nor evidence that the sampler discarded the true board. The parent searched
throughout and finished five material points ahead. Evidence is preserved in
`private-review-closed-14-games.json` and the game's raw private telemetry.
No guard rule, refresh timing, candidate flag or experiment seed changed.


## Passive attribution of commit overrides across all fourteen games

An engine-free review of both players' private telemetry counted the action
entering the first saved commit guard and the final move. In normal-clock play,
B changed that action on 19/122 searched decisions; A+B changed it on 8/122.
Their material checks changed actions 17 and 4 times, respectively. Multiple
checks can change one turn, so per-check counts must not be summed as distinct
decisions. The parent also had overrides (11/123 and 16/121 in the corresponding
game groups). These different histories cannot establish which guard helps.

A+B's optional material/catastrophe checks were incomplete on 57/70 of 122
normal-clock decisions, versus B's 23/37 of 122. Incomplete checks preserved
their input; the final independent king guard completed. This is an observed
allocation tradeoff to investigate after the cohort, not grounds to change
live budgets or disable guards. Detailed checks and counts are in
`commit-overrides-closed-14-games.json`. No referee board was read by this helper.

The analysis initially rejected a short-clock parent promotion because there
was an intermediate bishop-to-queen change between saved stages. It now records
that one change explicitly as between-recorded-guards rather than crediting a
guard. One other short-clock parent decision lacks a saved first-guard chain
and is explicitly counted as missing. No outcome is omitted or imputed, and
this analysis-only correction changed no experiment artifact or playing code.


## A refreshed recapture still lost the ranking

Further review of B Black73630202 atply31 separates another mechanism. After
Bg5xd8 took the rook, Black had exactly one complete, untruncated current world;
its piece placement matched the referee position. The optional batch **did**
refresh both Kc8xd8 and Qd7xd8 at depth4, then completed17,151 further solver
iterations. Nevertheless it chose Bf8-d6, and both commit checks retained that
choice. White's bishop escaped fromd8toh4 on the next move.

The final recorded values were -0.666026 forBd6, -0.669633 forKxd8 and
-0.720175 forQxd8. All three had0/1 immediate king-capture counts. The deeper
queries had returned -0.677241 and-0.720171 for the two recaptures, respectively.
Thus the king recapture was very close in the final ranking; it was not omitted
from the refresh and there was no final guard override. This case cannot be
explained solely by missing belief support or an unrefreshed recapture.

Source inspection shows the one optional batch runs after the first equilibrium
pass **and its expansion**. An action expanded in any root is ineligible for the
rectangular refresh, so the highest eligible action need not be the overall
policy leader. The actual batch here selected two knight moves plus the two
recaptures. We did not save all initial probabilities or the final subtree
structure. Consequently mixed-horizon comparisons, subsequent expansion and
historical value averaging are plausible mechanisms to distinguish in a future
fixed-history diagnostic, not proven bugs or reasons to alter the live candidate.

The passive evidence record is
`recapture-ranking-case-73630202-black-ply31.json` in the V2 output. It hashes the
raw inputs, uses referee piece placement only afterward, and runs no engine.
