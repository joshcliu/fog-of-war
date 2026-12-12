# Failure-inclusive three-bot continuation — October 30, 2026

The user explicitly requested completing the comparison despite bot failures,
with detailed failure analysis deferred. This is an amendment after observing
the first game, not a claim that this stopping rule was chosen beforehand.

The original schedule has 72 full games, 24 per matchup: Misty versus auxiliary
recovery, Misty versus frozen Adaptive, and auxiliary recovery versus Adaptive.
The first game, Misty Black at seed 1021101, remains a scored crash loss. Its
replay, telemetry and original audit are copied with hashes into the continuation
output and counted exactly once. The old output and protocol remain immutable.
Only the remaining **71 unplayed games** will execute, in the original order.
The earlier 11-game Misty screen is a separate cohort and is not pooled here.

No bot source, binary, adapter, flags, clock, seed, CPU lane or memory limit is
changed. The comparison remains sequential on Sketch5 at 180+2, two physical CPU
cores/four hardware threads and an 8 GiB per-process address-space ceiling.
This estimates actual performance in that resource envelope, including Misty's
known memory constraint; it is not unconstrained strength or a reproduction of
the production service's resources. Adjusting resources later requires a separate
experiment rather than mixing differently provisioned games into this score.

The primary score includes every referee-attributed bot failure. Process exits
(including allocation aborts), timeouts, illegal/malformed moves, initialization
timeouts and recognized protocol failures count as losses for the offending
side. The next scheduled game starts with fresh bot processes. No failed seed
is replayed, discarded, substituted or repaired during the batch. Reports show
failure categories separately, plus performance conditional on normally completed
games; that conditional statistic is diagnostic, not the main performance score.

The failing side, result, phase and referee failure report must agree. Missing
executables or unclassified launch errors, referee/infrastructure failures,
artifact drift, invalid clock accounting, missing accepted-move telemetry and
invalid recovery transfers still stop because those do not establish a valid
comparison. The original 12-hour batch wall limit and per-game limit remain.

Remote preflight verifies frozen artifacts and the imported game, then runs old
and new harness regressions. New cases include actual referee process-exit and
timeout tests, failure accounting for either side, inconsistent-report rejection,
preserved original stopping behavior, unchanged resources and duplicate prevention.
The six previous smoke games passed and are inherited; none is replayed.

- Protocol: `benchmarks/plans/sketch5-three-bot-continuation-2026-10-30.json`.
- Runner: `benchmarks/run_three_bot_continuation.py`.
- Job: `sketch5-three-bot-continuation-v1`.
- Output: `results/sketch5-three-bot-continuation-2026-10-30`.
- Live progress: output `progress.json`; cumulative scores: `screen-summary.json`.

The continuation started on Sketch5 at 21:34 Eastern on October 30. Frozen
artifact/import checks and all 19 remote harness tests passed. The fetched
progress records the first unplayed game running: Misty White versus auxiliary
recovery, seed 1021101. At that snapshot the original crash is the only completed
game (1/72); consult the job and output files for subsequent progress.
Both automations remain paused.
There is no automatic promotion. Existing clean-advancement requirements remain
separate from this failure-inclusive descriptive comparison.

## Completion review — October 31

The continuation finished successfully at 01:49 Eastern after about 4 hours
16 minutes. All 72 unique scheduled outcomes are present: the original loss and
71 new games, with 24 games and 12 balanced-color pairs per matchup. All saved
clock/integrity audit records are clean. The remote runner verified its artifact
lock through completion. No job or automation was restarted during this review.

| First bot vs opponent | First bot points | W/D/L | First/opponent forfeits | Paired 95% interval |
| --- | --- | --- | --- | --- |
| Misty vs auxiliary recovery | 11/24 | 9/4/11 | 4/1 | 31.3–58.3% |
| Misty vs frozen incumbent | 13.5/24 | 13/1/10 | 5/0 | 37.5–75.0% |
| Auxiliary recovery vs frozen incumbent | 10/24 | 9/2/13 | 1/0 | 20.8–62.5% |

Misty's nine forfeits comprise five move timeouts, three startup timeouts and
the imported process exit. Auxiliary has one startup timeout and one startup
process exit; the incumbent has no forfeits. Startup causes remain to be
diagnosed: the failure labels alone do not establish an intrinsic strategy bug
or rule out shared initialization issues.

Conditional on games without either player's forfeit, Misty scored 10/19 against
auxiliary and 13.5/19 against incumbent; auxiliary scored 10/23 against incumbent.
These subsets are selected by successful completion and cannot establish what
the failing games would have scored after a repair. Overall scores include all
11 forfeits. All paired confidence intervals include 50%, and no arm meets clean
advancement. The prior auxiliary 58/100 cohort remains separate; this new 10/24
result is a reason to retain uncertainty about its advantage.

The next useful review is the saved representative private-history wins/losses
and startup failure logs before choosing a new bounded experiment. Full gameplay
analysis is still pending. Evidence is in `screen-summary.json`,
`screen-evidence.json` and `completion-review-2026-10-31.json` in the output folder.
