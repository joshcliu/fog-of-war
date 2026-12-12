# Retained support, search samples, and the early empty-belief loss

The four registered Sketch5 diagnostic games finished with no technical
failures. All 16 predetermined snapshots passed both the original collector
checks and an independent accounting audit. Every snapshot included the actual
opponent reply in the saved search roots. This small diagnostic did not find a
retained-versus-sampled reply miss; it cannot establish that such misses are rare.

The most informative failure happened between snapshots: Black's belief reached
its 262,144-board capacity, later supplied no current worlds on two turns, and
the raw emergency policy ignored a visible knight attack on its king.

## What was run and checked

Job `sketch5-support-capture-v1` completed at 08:08:31 UTC on November 7, exit 0.
The candidate was the unchanged combined correctness/EP/Idle Budget parent with
the previously tested catastrophe shortcut. The only addition was opt-in
telemetry. Both colors played frozen Adaptive and Idle Budget, with 180+2 clocks
and a 128-ply cap. No game was replaced or restarted.

At own turns 8, 16, 24, and so on through 64, the collector recorded every current
retained board and the exact existing search/guard sample calls. The move was
already chosen and sealed. Collection made no new random draw or belief advance;
native state and search RNG were checked unchanged. All copying was charged to
the clock. Across 16 captures, copying took 1.065 seconds total, a median 2.08 ms
and maximum 579 ms. These games are diagnostic, not a timing-matched strength test.

| Opponent | Candidate color | Result | Plies | Candidate emergency decisions |
| --- | --- | --- | ---: | ---: |
| Adaptive | White | Win | 66 | 0 |
| Adaptive | Black | Win | 73 | 0 |
| Idle Budget | White | Draw, repetition | 113 | 0 |
| Idle Budget | Black | Loss, king capturable | 28 | 2 |

The independent standard-library review checked all 171 original source pins,
archived benchmark sources, 140 candidate decisions, every reached capture turn,
raw replay moves and private observations, decision/file seals, support counts,
sample membership, charged clock bounds and attribution arithmetic. It rejected
16 deliberately corrupted records. Rule-level attribution is the frozen remote
referee analysis; the accounting review is not a second chess-rule oracle or a
native replay.

## Exact boards and relevant replies are different coverage measurements

Retained support ranged from 11 to 262,144 boards. All 16 snapshots contained a
board matching the actual piece placement and side to move. Only four search
samples contained that matching placement, but **all 16 search samples contained
at least one board permitting the actual next reply by the actual piece type**.
The placement comparison deliberately ignores castling rights, en passant and
repetition history. It is not full-history identity.

For example, before Black's eighth move against Idle Budget, the current retained
set contained 262,144 worlds. None of the 32 search worlds matched the real piece
placement. Nevertheless, White's next move `Bf4-d2` was represented in 20,643
retained worlds, three search worlds, and 75–90 worlds in each 1,000-world guard
sample. Missing the exact board did not mean missing that reply. These counts are
properties of the retained set and samples, not calibrated probabilities of what
the opponent will do.

Most sampled replies were quiet; only one captured endpoint lost net material
over the following two plies, a pawn. This fixed schedule therefore supplies
limited evidence about rare tactical losses. It neither rules out sampling
failures elsewhere nor proves that included threats were expanded or valued
correctly. See the separate [all-cohort material analysis](material-reply-coverage-2026-11-07.md).

## The short loss: capacity, unfinished work, then an arbitrary move

In `game-3`, the retained set grew from one world at ply 5, through 48,513 at
ply 13, to the 262,144 limit at ply 15. The complete snapshot at ply 15 still
contained the actual piece placement. Later turns reported truncation and
increasing dropped-continuation counts.

At ply 25, after White played `Nc3xd5`, the candidate had zero current worlds,
262,144 pending inputs, and unfinished enumeration. It spent 3.747 seconds on
belief work, including 549 extra slices, and still produced no current endpoint.
It played the raw emergency `a6-a5`. At ply 27, after `Nd5xf6`, another 3.712
seconds of belief work left zero current worlds and 255,445 pending inputs.
It played `a5-a4`; its king on g8 was capturable by the knight on f6.

The knight was visible in Black's private observation. The inherited emergency
choice is the first legal UCI move in lexical order; it is not a tactical safety
policy. Thus this ending has both an empty-current-belief failure and an
independent, concrete failure of the emergency action. The latter does not
require knowing the hidden board to recognize. The game ended normally under
the king-capture rule, not through a crash or clock forfeit.

Do not call this an exhaustive contradiction. Work remained pending on both
empty turns. Nor do the logs prove which retained branch was lost or whether
more servicing would recover a compatible endpoint. The last complete snapshot
was at own turn 8; the game ended before the next scheduled snapshot at turn 16.
Current-world telemetry covers the two empty turns, but no pending-state dump
exists for them. Dropped-continuation counters are cumulative work counts, not a
count of distinct true boards discarded.

## Research implication

The evidence supports distinguishing three measurements: retained compatible
support, decision-relevant coverage within sampled support, and the quality of
the selected action. A small ratio of search worlds to retained worlds alone is
not a failure metric. Conversely, a large nonempty set earlier in a game does
not guarantee a usable current endpoint after a revealing capture.

The next retention question is whether pruning removes entire tactically distinct
families, or whether a useful surviving family is stranded in pending work.
Any new diversity-preserving retention hypothesis should test those separately,
using private histories and explicit witness checks, before another strength
screen. Merely changing transfer order already failed its complete screen at
9.5/24. The older visible-emergency exposure selector also failed its registered
activation/usefulness gate; this new example does not retrospectively pass it
or authorize rerolling that cohort.

No sampler, emergency policy, default, frozen artifact or submitted bot changed.
There is no advancement or strength claim from these four games. The larger
research goal remains unmet.

## Evidence

- [Original protocol](../benchmarks/plans/sketch5-support-capture-2026-11-07-v1.json)
- [Completed collector gate](../results/sketch5-support-capture-2026-11-07-v1/gate.json)
- [All 16 full-support classifications](../results/sketch5-support-capture-2026-11-07-v1/attribute/attribution.json)
- [Independent review protocol](../benchmarks/plans/support-capture-accounting-review-2026-11-07-v1.json)
- [Independent closed review](../results/support-capture-accounting-review-2026-11-07-v1/review.json)
- [Short loss replay](../results/sketch5-support-capture-2026-11-07-v1/game-3/replay.json)
- [Short loss candidate trace](../results/sketch5-support-capture-2026-11-07-v1/game-3/candidate.jsonl)
- [Previous emergency exposure result](misty-emergency-exposure-2026-11-04.md)
