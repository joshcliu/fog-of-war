# Proposed amendment: finish six unplayed Linux games

**Awaiting explicit user approval; no remote continuation dispatched.**

The combined correctness arm has 12 wins and 6 losses against frozen Linux
Misty Idle Budget. Sketch5's host-pressure admission check stopped before game
19 launched. All 58 played games across the two arms and their safety stages
passed the independent terminal-failure audit, with zero played-game failures.
The failed admission attempt remains recorded separately.

The original protocol says: "Any build, regression, parity, host admission,
clock, protocol, memory or provenance failure stops the cohort for review;
preserve attempts. No retries or seed replacement." Continuing therefore needs
an explicit amendment rather than silently restarting the old runner.

## Exact change requested

Retain all 58 played games and finish only these six never-started games:

| Seed | Candidate colors |
| --- | --- |
| 2406110 | White and Black |
| 2406111 | White and Black |
| 2406112 | White and Black |

Reuse the original frozen Linux combined binary, parent binary, command flags,
180+2 clocks, 1,000-ply cap, CPU affinity and memory limits. No rebuild, changed
candidate, replayed game, replacement seed or Mac/Linux pooling is allowed.
Host-pressure thresholds and per-gate wait limit remain unchanged. The original
total admission allowance is carried forward conservatively: 7,878 seconds are
debited for prior gates, leaving 2,922 seconds, rather than resetting that budget.

The continuation writes a new output directory, preserving the failed worker,
original progress and all old logs. Any new infrastructure, clock, provenance,
resource or game failure stops it again. An independent amended-cohort audit is
required afterward before applying the original 15/24 advancement rule across
both complete screens. No confirmation, default promotion or upload is automatic.

[Prepared protocol](../benchmarks/plans/sketch5-misty-seed-once-finish-unplayed-2026-11-05-v1.json)
and [runner](../benchmarks/misty_seed_once/finish_unplayed.py). The runner requires
a separate approval record bound to the exact protocol hash; no such approval
record currently exists.
