# Continuation evidence in the retained belief

The frozen bounded Misty enumerator can retain a hypothetical board that the
local referee would already have ended. A two-world example reproduced this for
both colors. However, the separately registered historical diagnostic removed
**zero of 1,144 observation-compatible endpoints across 48 queries**. Its
mechanism gate failed. No bot integration, new games, or default change followed.

This investigation arose while separating three concepts in the user's proposed
danger-weighted sampling: observation compatibility, estimated likelihood, and
search priority. A poor Stockfish evaluation is not evidence that a world is
impossible or likely. Delivered continuation can supply deterministic evidence.

## Exact rule and reproduction

The local [referee](../vendor/mit-starter/referee.py) checks `outcome` before
sending the next observation. Its king condition tests the **previous mover's**
king: if it is missing or attacked by the side to move, the game ends. Therefore
a delivered next observation excludes such hypotheses. This does not prohibit
the current player's king being newly attacked, change pseudo-legal moves, or
apply orthodox check restrictions. This diagnostic does not infer repetition,
the 50-move rule, or no-move outcomes.

In the White fixture, we have Ka1; the hidden opponent has Kh8 and either Ra8
or Rb8. These boards give the same private observation. After our legal a1–b1,
the private board observation would still be identical in both. But in the Rb8
world the referee would end the game because our king is capturable. If the
next observation arrives, only Ra8 remains possible.

The unmodified native enumerator retained both endpoints. The isolated filter
retained only Ra8. The mirrored Black fixture behaved identically. Both tests
also preserved the legal, potentially losing action and allowed a newly attacked
current-player king before its move. This establishes a representational gap
relative to our local referee, not its frequency or cost in normal play.

## Registered historical test

- [Selection rule](../benchmarks/plans/macos-misty-continuation-selection-2026-11-03-v1.json)
- [Protocol](../benchmarks/plans/macos-misty-continuation-2026-11-03-v1.json)
- [Diagnostic implementation](../benchmarks/misty_continuation/probe.py)
- Evidence: `results/macos-misty-continuation-2026-11-03-v1/`

Sixteen unused numerical seed groups were taken from the completed
Resolve-throughout and Royal-priority cohorts. Both colors of groups used by
the earlier sampling studies were excluded. Colors alternated by seed. Up to
four evenly spaced eligible prior turns were selected using only complete,
reconstructible support of at most 256 worlds, between plies 10 and 120.
Thirteen groups supplied 48 queries; three had none and were not replaced.
All queries had a delivered own-post observation; none was censored.

The exporter supplied only stored roots, private observation histories and
recorded own moves. Separate inference processes had no replay path or actual
board. Python reconstruction matched frozen native supports before and after
each own move. Each process sealed its baseline, filtered and excluded FENs.
Only a subsequent audit opened referee frames, checking every exclusion and
whether actual boards already present remained. No actual board affected pruning.

| Measure | Result |
| --- | ---: |
| Registered processes completed | 19/19 |
| Source/input pins unchanged | 706/706 |
| Observed queries, White / Black | 21 / 27 |
| Observation-compatible endpoint occurrences | 1,144 |
| Excluded endpoints / affected queries | 0 / 0 |
| Actual full FEN present and retained | 48/48 |
| Empty filtered supports / integrity failures | 0 / 0 |

These endpoint counts are occurrences across queries, not independent games or
a census of all reachable states. The processes were brief; the periodic RSS
watchdog's recorded peak is not a useful estimate of their actual peak memory.
No Stockfish, training, or game search ran.

The gate required structural reproduction, at least four affected historical
queries spanning both colors, at least eight auditable actual-present queries,
and zero false exclusions. The historical activation requirements failed.
All results remain; no thresholds or cases were changed.

## Interpretation and next boundary

A post-result review explains the negative outcome: 47 of the 48 chosen moves
already had zero king risk across their recorded retained support. The remaining
move had one risky world among 25, but observation compatibility had already
removed that risk by the audited endpoint. The continuation filter therefore
added nothing at these particular own-move transitions.

This result does not test the opponent-transition case, large incomplete beliefs,
or a cumulative filter from the opening. Those would require a separate protocol
and fresh selection, not retries of this failed gate. A future opponent-likelihood
diagnostic must distinguish any deterministic continuation filtering from the
effect of likelihood weights. No such follow-up is dispatched here.

The existing Linux cohort remains unchanged. At 03:48:26 UTC November 4 its
worker/PID 1500034 was verified running. The fetched partial screens were early
4/8, shield 1.5/8, captor 3.5/6: 22/72 strength games, zero failures. All 24 safety
games had passed. These partial scores do not select a candidate or meet the goal.
