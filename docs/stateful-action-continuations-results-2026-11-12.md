# Stateful action continuations: completed diagnostic

The registered study `sketch5-stateful-actions-2026-11-12-v1` completed all
128 continuations and passed the independent audit. This establishes a usable
source of state-consistent alternative-action outcomes. It does **not** establish
a stronger bot or admit a trained model.

The original action averaged only **0.78 percentage points** more score than its
alternative across eight parent positions. The descriptive parent-bootstrap
95% interval is **−15.63 to +16.41 points**. There are useful individual examples,
but no clear aggregate action-selection advantage.

## Results and controls

Twelve fresh self-play source episodes reached their preregistered targets or
official termination. Eleven were eligible; one ended before its target. The
first eight eligible indices were selected before continuation outcomes. Both
controllers were restored independently, including retained belief, private
history, RNG, bookkeeping, caches and completed Stockfish query history. All
22 checked follow-up decisions matched exactly across the eleven eligible
parents, including all 16 checks in the selected eight.

Each selected position compared the original action with the highest-ranked
legal alternative under eight paired future-search seeds. Scores below are
from the parent player's perspective, out of eight points for each action.

| Parent / ply | Original action | Points | Alternative | Points |
| --- | --- | ---: | --- | ---: |
| 0 / 16, White | e3d4 | 1.0 | d1d4 | 0.0 |
| 1 / 17, Black | c8f5 | 6.0 | e7e5 | 3.0 |
| 2 / 24, White | e2e4 | 5.5 | c3e4 | 4.5 |
| 3 / 25, Black | f6g4 | 0.5 | f6e4 | 0.0 |
| 4 / 32, White | b1c2 | 2.5 | c3c4 | 1.5 |
| 5 / 33, Black | f6e4 | 4.0 | d8e7 | 7.0 |
| 6 / 40, White | c4b5 | 5.5 | f3e5 | 8.0 |
| 7 / 41, Black | g8g7 | 0.0 | g8h7 | 0.5 |

All 128 continuations reached official terminal conditions: 109 king-capturable
results and 19 threefold repetitions. None was censored or failed execution.
Of 8,432 continuation decisions, 8,401 used search and 31 used the legal
emergency policy. Emergencies occurred in six continuations and remain counted.
This is fixed-work play without a competitive clock, so it does not qualify
arena timeout behavior or count as a 128-game strength screen.

The audit independently replayed legal actions, private observations and terminal
rules; checked every private RPC, restored checkpoint and branch RNG; decoded
native belief snapshots; and rechecked all score calculations. All 50 source
pins and 1,267 remote/runtime pins remained fixed; 1,148 available local pins
matched. The actual piece arrangement was retained in both players' snapshots
at all eleven eligible parents. That post-decision check is not a claim that
every subsequent belief retained the full true position or its metadata.

## Concrete gameplay findings

**Parent 6 is a useful tactical development case.** White assigned probability
1.0 to `c4b5`, with historical value 0.5973, and probability 0.0 to `f3e5`,
with historical value 0.4612. Those values are search readouts, not calibrated
win probabilities. Its belief contained 758 worlds; the opponent had 30,431.
Both included the actual arrangement.

After `f3e5`, all eight continuations began:

`f3e5 d7e5 d3d8 c8d8 d1d8 a8d8`

The knight move induced Black's visible d7 knight to capture on e5, opening
the d-file. From White's private perspective, d8 changed from unknown to a
visible rook after that reply. White then captured the rook, saw the queen
on c8, and completed the exchanges using subsequently observed pieces.
The sequence left White one material point ahead and won all eight continuations.
This is a reproducible tactic against this continuation policy, **not** proof
that Black must accept it or that the move is best across all compatible worlds.

In original-action repeat 6, White instead played `c4b5 a6b5`, later moved its
queen to d4, and lost it after `c3e4 f6e4 d4e4 b7e4`. The corresponding knight
branch won. Neither branch used an emergency decision. Original-action repeat 7
also lost after a different material deterioration; its paired knight branch
won. The point difference favors the alternative in both four-seed halves.
However, the original action still won five games and drew one; this was not an
immediate forced-loss decision.

**Parent 5 is less decisive about mechanism.** `d8e7` scored 7/8 versus 4/8
for `f6e4`, favoring the alternative in both halves. Their original policy
weights were already close, 0.3304 versus 0.3515. In repeat 3, the queen move
eventually enabled `f6e4 d4e4 e7e4`, winning an exchange; the original branch
lost much later. The outcomes support further investigation, not a claim that
one early move alone explains the later game or that a queen-move rule is useful.

**Parent 1 favors the original action**, 6/8 versus 3/8, despite the alternative
having a higher historical score. Five of its original-action continuations
later used emergency moves. This is another reason to preserve actual solved
policies separately from historical value tables and retain every fallback.

## Implication and next hypothesis

There is now direct evidence of missed multi-move opportunities with nonempty
belief, including a policy that had concentrated entirely on another move.
This supports investigating action-conditioned continuation values rather than
assuming belief exhaustion explains every weak decision. It does not justify
replacing the current policy with the best alternative from these eight examples.

The next bounded question is whether an action-conditioned model trained on
fresh, diverse private continuations can rank alternatives more accurately than
the existing policy and search-value features on held-out parent episodes.
These twelve episodes are consumed development data. A separate protocol must
fix grouped train/validation/test families, action proposals, paired seeds,
censoring handling, a search-feature baseline and an offline admission gate
before a larger corpus or model fit. Actual-world outcomes must not be presented
as exact belief-wide or minimax values. No next study is registered yet.

## Evidence and runtime

- Protocol: [stateful continuation design](stateful-action-continuations-2026-11-12.md).
- Plan: [preregistered JSON](../benchmarks/plans/sketch5-stateful-actions-2026-11-12-v1.json).
- Independent audit: [review output](../results/stateful-action-review-2026-11-12-v1.json).
- Evidence: [complete collection](../results/sketch5-stateful-actions-2026-11-12-v1/collection.json).
- Example: [original repeat 6](../results/sketch5-stateful-actions-2026-11-12-v1/rollout-06-6-0/result.json)
  and [alternative repeat 6](../results/sketch5-stateful-actions-2026-11-12-v1/rollout-06-6-1/result.json).

The job used 32 disjoint four-logical-CPU lanes and no GPU, completing in
437.85 seconds (7m18s). Peak individual worker RSS was 1.91 GiB; median
continuation-worker duration was 42.41 seconds. Supervisor 2212175 was verified
absent at 12:55:20 UTC. No public games were downloaded, no model trained,
and no default, frozen checkpoint or arena submission changed.
