# Early-guard safety review and validation opponents

## First 13 closed strength games: audited, still partial

At 02:54:34 UTC November 4, worker PID 1500034 was verified live. The frozen
cohort had early-only 1.5/4 (1W/1D/2L), shield 1.5/4 (1W/1D/2L) and captor
3/5 (3W/0D/2L), with zero failures. Finish all registered screens; this subset
does not support selection or a strength conclusion.

Every one of those 13 closed games passed a separate read-only audit of both
private wire streams, startup, clocks, candidate guard/history metadata and
ending-board reconstruction: 1,275 decisions across 13 processes, 565 pinned
files. Protocol:
[closed-game review](../benchmarks/plans/macos-misty-early-guard-closed-review-2026-11-03-v1.json).
Evidence: `results/macos-misty-early-guard-closed-review-2026-11-03-v1/audit.json`.
Referee truth was used only after the recorded decisions to label endings.

All six losses ended on **searched moves**, not emergency choices. Each chosen
final move already minimized estimated immediate king risk in the independent
sample (sometimes tied). Five had no sampled zero-risk move; the sixth had a
zero-risk override that lost against the actual hidden position. Thus simply
forcing the minimum-risk action would not change these particular decisions.

| Loss, candidate perspective | Final move | Sampled immediate risk | Post-decision observation |
| --- | --- | ---: | --- |
| early 1853101 White | a4b5 | 77/1,000 | Hidden queen a1; actual g1h2 escaped the immediate attack |
| early 1853102 White | g2g3 | 30/243 | Hidden rook d3; several actual king escapes, but modeled risk favored g2g3/g2g1 |
| shield 1853201 White | g2h1 | 0/1,000 | Guard redirected here; hidden queen d1 still attacked h1 |
| shield 1853202 White | h4h5 | 7/38 | Hidden queen d1; actual d3c3 escaped immediately but had 16/38 modeled risk |
| captor 1853301 Black | a5a6 | 178/1,000 | Hidden queen h6; actual a5b5 escaped immediately but had 203/1,000 modeled risk |
| captor 1853302 Black | h6g7 | 116/1,000 | Hidden queen f7; no actual immediately safe legal move at that final decision |

The actual board placement was absent from the 32 search roots in five of the
six final decisions. That does **not** establish absence from the main belief:
its support ranged from 38 to 169,146 boards, with some enumeration incomplete.
In shield 1853202 the actual placement was present in the search roots, yet its
safe escape was rated much riskier across the retained support. This makes
coverage and the distribution over plausible boards a more relevant future
question than increasing a generic king-danger penalty. It is not proof that
Stockfish scores, the sampling distribution, or any one component caused these
losses; earlier decisions may have already created losing positions.

Only shield 1853202 Black exercised emergency decisions in this closed subset:
11, and it won. Captor had none. Those observations do not establish the benefit
of either emergency feature, since no matched counterfactual was run. The live
cohort and all thresholds remain unchanged.

This is a partial safety audit, not a strength result. The existing
`sketch5-misty-early-guard-screens-v1` job remains unchanged. At the November 4,
00:56 UTC status check, ten short-clock games had completed cleanly and no
normal-clock strength game had completed.

## Closed safety evidence

`results/misty-early-guard-review-2026-11-03/closed-safety-audit-010.json`
independently checks all ten fetched closed games: accepted moves, complete
decision/frame records, endpoint and digest consistency, deadlines, resource
limits, and the candidate's completed pre-search king-risk table. All passed;
neither side forfeited. The audit also preserves hashes of every replay,
summary and original remote audit. No engine was executed for this inspection.

| Arm | Short-clock games completed | Points | Candidate emergency turns |
| --- | ---: | ---: | ---: |
| Early scan only | 2/4 | 1.5 | 0 |
| Early scan + shield | 4/4 | 2.5 | 2 |
| Early scan + shield + captor | 4/4 | 1 | 36 |

These games use 20+0.2 clocks and an 80-ply cap. Draws at that cap, different
game seeds, and small samples make these unsuitable for ranking playing strength.
The full registered cohort must finish before selection.

Two new captor losses illustrate a limitation of the current intervention:

- **1851302 Black:** search last had 2,474 current worlds at ply 17. From ply 19
  through 51 it made 17 consecutive emergency decisions with zero current worlds
  and enumeration still unfinished. It recorded three shield overrides and one
  captor override. The last decision was Kg8–g7; the game ended king-capturable.
- **1851302 White:** search last had 13,897 current worlds at ply 22. From ply 24
  through 50 it made 14 consecutive emergency decisions under the same
  unfinished-empty condition. It recorded one shield and one captor override.
  The final private observation did not reveal the attacking piece; the last
  quiet pawn move b4–b5 did not open a new king ray under the shield feature.

Neither trace reports dropped continuations or a fully enumerated empty set.
The first emergency turns received roughly 0.33–0.34 seconds total, of which
0.10 seconds went to belief work. The inherited idle-budget policy reserves one
second for search, so it cannot borrow extra slices under these short-clock
budgets. This explains why correct emergency move selection does not itself
restore current belief support. It does **not** demonstrate that the same long
emergency sequences will occur at 180+2, or establish that more belief time would
rescue these histories. No coefficient, timing rule or candidate was changed.

For comparison, the earlier 1851301 Black safety draw had isolated emergency
turns at plies 17 and 67, followed by searched moves at 19 and 69. Empty current
support can therefore be transient or persistent within the same implementation.

## Prepared opponent roster

The [roster record](../benchmarks/plans/sketch5-misty-validation-roster-2026-11-03-v1.json)
pins five relevant stored opponents before any candidate is selected:

1. Frozen Linux Adaptive incumbent.
2. Frozen native auxiliary-recovery bot, historically 58/100.
3. Earlier bounded Misty with opening-only resolving.
4. All-game resolving Misty, the earlier 18.5/24 candidate.
5. Idle-budget Misty, the current cohort's parent.

This is preparation, **not a dispatchable experiment**. It copies exact historical
flags and artifact identities, with 248 local benchmark-source hashes checked.
The two Linux native executables are absent locally; their expected hashes are
recorded, and their remote binaries/assets must be rechecked before dispatch.
The current worker retains ownership of remote source and compute locks.

One future candidate may be bound only after every eligible current screen
finishes and the unchanged selection rule picks at most one arm. It then needs a
new protocol and fresh balanced-color seeds for every opponent, including the
parent used for selection. The full goal requires at least 18/24 against each
listed opponent; a 15/24 screening pass alone does not meet it. Confirmation,
replication and default promotion remain separate decisions.

The future harness must explicitly support both native interfaces: the existing
idle-budget matcher supports `native-adaptive`, while the previous opponent
matcher supports `native-auxiliary`. Silently aliasing these or substituting a
different bot would invalidate the comparison. No new job was launched.

## Unified harness checks completed

The new `benchmarks/misty_validation/` package supplies explicit commands for
both native kinds, a five-opponent schedule, strict result accounting, and the
existing private-policy audits composed according to each frozen flag list.
It does not yet launch the future cohort or bind a candidate.

The [local harness protocol](../benchmarks/plans/macos-misty-validation-harness-2026-11-03-v2.json)
completed all 13 sequential processes under the compute lock, nice 10 and a 6 GiB
process-tree limit. Peak observed RSS was 62.5 MB. Its completion audit verifies
585 source/input hashes, with no post-run source changes.

- Exact command checks cover all five frozen opponents, including the native
  incumbent's 256 roots and auxiliary bot's 4,096 roots and recovery flag.
- A synthetic, non-dispatched schedule contains 20 safety and 120 strength
  entries, with distinct seed/color pairs and 24 balanced games per opponent.
- Accounting rejects duplicate or unregistered games, scores inconsistent with
  outcome/color, either-side forfeits, failed audits, extra failed attempts and
  incomplete cohorts. A missing opponent or a 17.5/24 result cannot satisfy the
  five-opponent goal. No result automatically counts as confirmation or promotion.
- Twelve saved games cover both colors against native Adaptive, native auxiliary
  and earlier Misty, plus both colors of each early-guard arm. All 731 recorded
  decisions passed composed audits. Deliberate corruption of private inputs,
  other-player clocks, elapsed time, missing metrics and early risk-table
  provenance was rejected. These are replay regression checks, not new games.

The first harness attempt is preserved in
`results/macos-misty-validation-harness-2026-11-03-v1`: the sandbox denied process
priority/RSS inspection before the first check completed. V2 used unchanged
code and fixtures with the OS permission needed for those same controls. No bot
or timing policy was modified, and the failed attempt was not overwritten.

At 01:08:10 UTC November 4, the existing Linux cohort remained live with 16/24
clean safety games completed and zero strength games. The three-arm selection,
Linux runtime validation, fresh validation seeds and independent confirmation
remain outstanding. The active goal is not complete.
