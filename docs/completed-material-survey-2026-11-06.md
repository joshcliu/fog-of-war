# Material events in the completed Linux shortcut screen

This retrospective survey uses **all 24** games of the independently audited
Linux catastrophe-shortcut screen, whose original score remains **16.5/24**.
It changes no candidate, game, score or threshold. The running Linux roster and
Mac native-exchange screen remain frozen.

## Selection and accounting

For every candidate decision with a recorded opponent reply, compare material
balance before the candidate's move and after that reply. List every change of
at most -300 centipawns, using pawn100, knight320, bishop330, rook500, queen900,
king0. Also record the balance after the following move pair when available.
The king's zero bookkeeping value does not mean king safety is unimportant:
the actual objective is king capture, not material maximization.

The inventory includes private observations, guard outcomes, current-world
counts and the identities present in saved search roots. Full boards are used
only for retrospective material accounting. The existing independent review
already reconstructed the complete games and private views. No new chess
engine, decision or statistical strength test ran in this survey.

| Recorded event | Count |
| --- | ---: |
| At least 300cp lost over the first move pair | 57 |
| Material balance recovered to at least its prior level after the next pair | 37 |
| Still at least 300cp below that level after the next pair | 10 |
| Smaller residual deficit after the next pair | 8 |
| Game ended before another complete move pair | 2 |

The two short endings are **candidate wins**. In 71470107 White, endpoint88,
`Qf2-f5` was followed by `Qg7xf8`, taking White's other queen. Black's king then became
capturable and the game ended. In 71470109 White, endpoint70, `Qg3xg7` was
answered by `Kh8xg7`; Black again exposed its king and lost immediately. A
rule that rejects all queen losses would need to preserve such winning tactics.
The saved search values were approximately 0.902 and 1.0, respectively, but
these logs do not reconstruct the solver's entire contingent policy.

Four-ply balance is still not an exchange verdict: an unrelated promotion or
capture can change it. For example, 71470101 White endpoint52 contains a bishop
capture and rook recapture, followed by the opponent's promotion. Its negative
four-ply balance must not be interpreted as an unrecovered bishop sacrifice.

## What the checks were doing

Across all 57 events, 48 occurred after completed optional checks, eight after
at least one unfinished check, and one during emergency play. These counts do
not label the decisions as mistakes; most initial material drops were recovered.
Among the six candidate losses, six events remained at least 300cp down after
the next move pair: two with completed checks, three with unfinished checks,
and one emergency decision. They require different explanations.

| Game / private endpoint | Concrete evidence | What follows |
| --- | --- | --- |
| 71470101 Black / 83 | `Qa1-c1 Qf4xc1`; both guards completed and kept the move; 1,430 current worlds, hidden queen f4 present in 1/32 saved roots; chosen action had the highest saved search value, about -0.596 | Neither a missing belief nor a deadline explains this choice. The sampled evaluation and risk policy accepted it. The original material sample is unavailable, so its estimated loss probability cannot be reconstructed from 1/32 roots. |
| 71470101 Black / 87 | `Nh5-f4 Rd4xf4`; optional check unfinished; 1,360 current worlds | Potential deadline contribution, not proof the completed check would redirect it. |
| 71470102 Black / 45 | `Qa7-a1 Qd1xa1`; emergency move, zero current worlds, unfinished and truncated enumeration | Belief availability and emergency selection are relevant; faster material checks alone cannot evaluate absent worlds. |
| 71470105 White / 38 | `Qe2xf2 Rf8xf2`; loses400cp immediately; 760 current worlds, material check expired | The known motivation for native exchange. The hidden rook appeared in 2/32 saved roots, but no counterfactual rescue is established. |
| 71470112 Black / 35 | `Qf5-g4 Qd1xg4`, then `h5xg4 Re1xe4`; optional checks unfinished | The queen is recaptured, so this is not a simple hanging-queen event; another piece is lost in the continuation. |
| 71470112 Black / 103 | Guard redirected `Kb7-b6` to `g4-g3`; hidden `Kg2xf3` takes a rook. Both checks completed. Independent king sample had14/380 danger for the original king move and0/380 for the pawn move | The guard actively prioritized the sampled king-safety alternative. This is not an interrupted-check failure. The hidden king was present at g2 in1/32 saved roots; that fraction is not a calibrated posterior. |

Two other losses have no persistent event meeting this particular material
filter. Game71470108Black ended after five consecutive emergency decisions;
game71470110Black ended with a complete independent king scan but positive
sampled danger for every available move. This filter is therefore not a complete
loss explanation, nor does the final position identify the first avoidable error.

## Consequences for the current research

The native exchange hypothesis addresses a measured execution cost while
preserving the existing thresholds and evaluation semantics. This survey
supports testing that hypothesis, but also limits its scope. Completed checks
can still accept a bad realized outcome under uncertain beliefs; more compute
does not by itself calibrate those beliefs or improve the value function.

Do not tune thresholds, ordering or reserve time on the running cohorts. After
their complete results, use matched private-context comparisons to distinguish
missing support, misweighted support, guard policy and insufficient check time.
Any new hypothesis needs fresh registered tests and must retain winning king
attacks that concede material. Repeated small wins or raw capture counts are
not selection evidence.

## Reconciliation with the earlier weighting experiments

Presence of a hidden attacker in 1/32 saved roots does not identify which part
of the decision was wrong. The separate guard sample is unavailable, its weights
need not equal root frequencies, and a realized loss does not itself establish
that the chosen risk was unreasonable. Before changing weights, distinguish
world coverage, the probability of an opponent action within a world, and how
the controller trades material against winning the king.

The [static-danger sampling studies](danger-weighted-sampling-2026-11-03.md)
already tested giving Stockfish-unfavorable worlds extra sampling attention.
Both failed their mechanism gates. Distinct stratified sampling reduced the
measured king-exposure estimator variance by 5.84%, but danger-based allocation
added only 0.068% over the stratified control. This was a king-risk diagnostic,
not a test of material-loss prevention, so it neither validates nor rules out
an action-specific material signal. The frozen Misty v1.6 profile also already
inherits Resolve severity weighting; adding another priority is not starting
from an unweighted solver.

The [opponent prior](observation-prior-2026-11-03.md) improved observation
prediction by about 16% but failed its coverage gate. Its later
[advisory pilot](likelihood-shadow-2026-11-04.md) preserved the information
boundary and produced weights, yet omitted the actual board from eight of 28
sampled forecasts and showed no playing-strength result. A uniform floor over
represented boards cannot restore a missing board. These findings argue for
separate coverage and prediction checks, not stronger coefficients on the same
historical examples.

The current native-exchange screen should finish unchanged. Its question is
whether faster execution of the existing checks helps. After complete results,
a follow-up decision diagnostic could record the same move's sampled material
losses, captures gained, promotion gains and king-winning continuations before
any threshold or weighting change. It must compare completed checks on identical
private inputs and then validate new decisions in fresh continuations. No such
new experiment is registered or launched by this review.

## What a completed material check actually guarantees

A November 6 source inspection traced the frozen v1.6 profile into both guard
methods. Completion means the sampled calculation finished; it does not mean
every retained world is material-safe. The first check flags a net static-exchange
loss of at least 300cp in at least 12% of its legal sampled worlds. A material-only
redirect also requires an acceptable alternative within its configured value gap
of 0.3. King-risk handling has separate conditions.

The later adaptive catastrophe check uses a different rule. Its inherited
v1.6 settings are tau=12cp, reference support=100 and maximum multiplier=8.
The expected flagged material loss must reach

`12 * min(max(current_worlds / 100, 1), 8)` centipawns.

At 800 or more current worlds, that threshold is 96cp. As a purely arithmetic
example, assume zero king risk, no capture credit or promotion, and a completed
sample in which a move loses a queen (900cp) in 10% of worlds and loses nothing
in the remainder. The first check is below its 12% frequency threshold; the
later check sees 90cp expected loss, below 96cp. Both can finish and leave the
move unchanged. This is an illustration of the implemented rule, not a measured
probability or reconstruction of a particular loss. On a sharp belief of at
most 100 worlds the later threshold is instead 12cp.

The guard therefore deliberately relaxes its material veto as the retained
support grows. Whether support size is a useful measure for this relaxation is
an empirical question: it is not opponent-action likelihood, and the stored
set may have been truncated. The native port preserves this rule exactly.
Before changing it, a separate diagnostic would need the actual guard samples,
loss distribution, available alternatives and winning king continuations; the
saved 32 search roots cannot reconstruct those inputs. No thresholds were tuned
and neither running cohort changed.

Source inspected: frozen `fow_chess/engine_v2.py` lines 688–1018, SHA-256
`d1fc263384ea996d0290ae8ec610562439c0a6eb817a812bf60bdbe3d75068b7`;
`fow_chess/engine_profile.py` v1.1→v1.6 inheritance, SHA-256
`0fed2b2c246ff9e34059f80fd73a0305e158f7ee2c7d20a9eb3e703f93b9761f`.
The controller selects `PROFILES['v1.6']`; the launcher clears inherited
`FOW_` overrides before configuring that runtime. This was a source review and
arithmetic explanation, not a new engine execution or strength test.

Reproducible inventory source:
`benchmarks/misty_catastrophe_shortcircuit/material_survey.py`.
Immutable output with input hashes:
`results/sketch5-catastrophe-shortcircuit-2026-11-06-v1/completed-material-event-survey-2026-11-06.json`.
Completed game audit:
`results/sketch5-catastrophe-shortcut-cohort-review-2026-11-06-v1/audit.json`.
