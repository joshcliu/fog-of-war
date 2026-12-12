# Bounded Misty scheduling revision — November 1, 2026

Status: completed diagnostic package; failed the preregistered development
coverage gate. No safety, strength or confirmation games launched. Defaults and
both paused automations are unchanged.

V1 produced a current compatible set on370/393 historical turns. All23 missing
turns occurred in97103Black. Its cursor was still running, so this was not proof
that every compatible trajectory had been ruled out. An old DFS branch could
hold the entire update allowance while recent endpoint boards waited in a queue
ordered by retention hash. This suggests a scheduling bottleneck, but does not
establish that scheduling alone can repair lost support.

A2 stores each position's next unexamined move as a resumable task. It advances
one move at a time, preserving the parent cursor and scheduling a compatible
child independently. Seven work steps choose the furthest history endpoint,
FIFO among ties; the eighth chooses the oldest waiting task. Retention remains
seeded board-priority sampling, independently of work scheduling. The bound is
262,144 pending continuations plus262,144 current outputs. Unlike V1's seed pool
and one DFS stack, this accounts for every suspended parent inside the pending
cap. It can still prune a useful branch, and its extra indices cost CPU time.

No evaluator,32-root setting, search algorithm, opening policy or recovery module
changes. The total budget still tops out at5 seconds; belief work gets at most
one second and30% of that allowance. Completed solver snapshots and commit
guards remain the V1 implementation. Old source/build/evidence stay intact.

The new protocol compares frozen V1 and A2 with the same fresh diagnostic seed
and one-second belief allowances. The12 old histories are development data.
Six1021201–1021203 private perspectives were reserved before execution as an
additional historical validation cohort. These are not independent strength
results. Input fixtures contain observations and own moves only.

Each cohort must reach95% current support. A2 must also reduce unavailable turns
in97103Black by at least one versus the fresh-seed V1 diagnostic and avoid an
aggregate regression. Tests check exact small supports, interrupted and queued
updates, cursor merging, old-task service, full-cap memory, stale publications,
fixed-work solver/default-off parity,32 startups, and deadline overshoot. Failed
gates stop the job. The seven-to-one schedule is one fixed hypothesis, not a
parameter sweep.

After those gates:8 safety games, then24 balanced-color180+2 games against frozen
Linux Adaptive. At least15points with zero forfeits and clean audits permits one
unchanged100-game confirmation;60points and a paired95% interval above50% are
required. Replication and other opponents would still precede any default change.

Protocol: `benchmarks/plans/sketch5-misty-scheduled-2026-11-01-v2.json`.
Runner: `benchmarks/run_misty_scheduled_study.py`.
Output: `results/sketch5-misty-scheduled-2026-11-01-v2`.
Job: `sketch5-misty-scheduled-v2`.

Both automations remain paused. No arena upload, GitHub push or promotion.


## Results and interpretation

The isolated build succeeded in 44 seconds. The complete remote job took about
7 minutes 50 seconds. All 186 exact small-support comparisons, scheduler cursor/
fairness checks, stale-publication checks, fixed-work solver parity, 32 startups,
and measured clock/memory gates passed. Solver parity covered one root and
128 iterations (931 tree nodes); it does not establish broad multi-root parity.
The full pending-index allocation used 1.51 GB of virtual address space; measured
probe-process-tree peak RSS was 648 MB. Maximum measured deadline overshoot was
19.0 ms, below the 100 ms gate; p99 was about 0.009 ms. These are sampled checks,
not a universal latency guarantee.

The comparison used fresh diagnostic seed 1140101 for both frozen V1 and A2.
It must not be conflated with V1's original 370/393 result under seed 1130101.

| Historical checkpoints | Frozen V1, fresh seed | Scheduled A2 |
| --- | ---: | ---: |
| Development set | 363/393 (92.4%) | 369/393 (93.9%) |
| Additional validation | 196/200 (98.0%) | 200/200 (100%) |
| Combined | 559/593 (94.3%) | 569/593 (96.0%) |
| Missing in 97103 Black | 30 | 20 |
| Missing in 97105 Black | 0 | 4 |

Six validation fixtures were preregistered. The 1021201 Black historical replay
had no playable checkpoints after its startup failure; thus the 200 checkpoints
come from five playable streams. No replacement fixture or rerun was added.
The development and validation groups each needed at least 95% availability.
The larger combined percentage cannot override the failed development gate.
These are private-history availability measurements, not game scores.

The failure is informative. In 97103 Black, A2 regained support at plies 43–49
and again from ply 77 while fresh-seed V1 remained unsupported from ply 33.
However, A2 had earlier misses at plies 29–41 too. It improved the total without
eliminating the interruption problem.

In the regression case 97105 Black, A2 had no current boards at plies 53, 55,
57 and 59. It had **never pruned**, still retained about 63,000–68,000 unfinished
continuations, and regained four current boards at ply 61. The private record
includes a changed visible pawn position at ply 53 and an unchanged opponent
observation at ply 57; the lack of current support persisted even without new
information on that latter step. This is unfinished replay work, not demonstrated
exhaustive contradiction or a retention-cap loss.

On matched checkpoints where both algorithms were unfinished, A2's median number
of examined transitions per one-second update was 50.7% of V1 in 97103 Black and
46.0% in 97105 Black. Traversal mix differs, so these numbers do not isolate queue
cost causally. Still, they fit the concern that per-successor indexing and repeated
partial replay can consume the gains from better scheduling.

A plausible next bounded hypothesis is to process a small fixed work quantum
before touching the scheduling indices again, while preserving the next-move
cursor, recent/oldest service, and time checks within the quantum. That needs a
separate protocol and fresh validation. It has not been implemented or launched;
we have not swept scheduling ratios or weakened the failed gate.

Saved evidence: `results/sketch5-misty-scheduled-2026-11-01-v2/completion-review.json`,
`mechanism/scheduling-comparison.json`, both private-history logs, the installation
manifest, and an immutable implementation snapshot. The frozen V1 and incumbent
remain intact.
