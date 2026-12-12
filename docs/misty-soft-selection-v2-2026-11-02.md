# Fresh normal-clock test of soft selection and tree refinement

The final king-priority candidate completed 14.5/24 and did not advance. Its
rule activated only twice. This study instead tests the existing combined search
candidate whose normal-clock strength is still unmeasured. The earlier V1 cohort
stopped after two short-clock games because its host-admission wait expired;
preserve that result and do not restart its seeds or output directory.

The algorithm and source overlay are unchanged from the independently validated
soft-selection preflight V2. When the restricted knowledge-neighborhood walk
cannot find a leaf, the upstream soft option tries an unrestricted walk. At the
tree-size ceiling, refinement continues equilibrium iterations over the completed
tree without adding nodes. The two changes are tested together, so this comparison
does not estimate their separate contributions.

Fixed-work diagnostics restored expansion in three singleton opening contexts.
The subsequent default-off/deadline/guard checks and 96 private decisions per arm
passed with no emergencies or overruns. More expansion is not necessarily better:
the added work can amplify weak leaf values or leave fewer useful iterations.
No strength claim follows from these diagnostics.

## Resources, launch checks and gates

Run sequentially on the same Sketch5 lane, CPUs 126, 127, 254 and 255, nice 10,
eight-GiB address-space limit and measured virtual memory below six GiB. The
source and parent compute locks remain mandatory. No GPU, native rebuild,
royal-priority rule, extra root worlds, or extra turn allowance is added.
The candidate retains 32 roots, an 8,192-node ceiling, the capped five-second
clock formula, and the ordinary one-second/30% belief allowance. Frozen Linux
Adaptive remains the opponent; both use the same game clock.

A shared command builder now supplies startup probes and actual matches. Four
fresh four-ply launches covered both colors at 30+0.5 and 180+2. All eight
candidate decisions passed independent command, private-input, policy, memory and
clock checks. Their truncated outcomes are diagnostics, not scored evidence.
The candidate's adapter, source overlay and native binary did not change.

V2 prospectively uses the host-admission policy exercised by the completed
royal-priority V2 cohort: three consecutive twenty-second samples satisfying
the same load, CPU-pressure and memory-pressure thresholds. Per-thread idle is
recorded, with no 80% idle veto. Both actual bots must initialize within two
seconds before every game. Actual game and initialization timeouts are unchanged.
Waits remain bounded to 900 seconds per gate and 3,600 seconds total. Shared-host
conditions can still fail during play; every failure is counted and stops review.

## Registered cohort

- Job: `sketch5-misty-soft-selection-games-v2`.
- Protocol: `benchmarks/plans/sketch5-misty-soft-selection-games-2026-11-02-v2.json`.
- Runner: `benchmarks/run_misty_soft_selection_study_v2.py`.
- Output: `results/sketch5-misty-soft-selection-games-2026-11-02-v2`.
- Safety: 1541101–1541104, both colors, eight 30+0.5 games.
- Screen: 1542101–1542112, both colors, 24 games at 180+2.

Complete all eligible games without changing the candidate or selecting seeds
after outcomes. Stop on infrastructure, clock, private-input or provenance errors;
no retries or silent exclusions. At least 20/24 with clean independent completion
audit meets the numerical goal; at least 15/24 is only historical advancement.
Neither authorizes a default change. No automatic repeated cohort or confirmation
is scheduled. Broader validation remains required before general strength claims.

Launcher audit: `results/misty-soft-selection-review-2026-11-02/launcher-v1.json`.
Completion auditor: `benchmarks/misty_soft_selection/cohort_audit_v2.py`.

The worker was dispatched at 17:03:58 UTC as PID 4155727 and verified live after
passing prerequisite/source checks, while waiting for initial host readiness.
This is a dated dispatch record, not a live score or a completed result.

## V2 stopped before play; separately registered V3

V2 stopped at 17:06 UTC with zero game attempts. Both sixty-second pressure gates
passed, but the extra incumbent startup probe took 3.7477 seconds to return
`ready`, exceeding the additional two-second admission margin. It did not exceed
the referee's actual fifteen-second initialization limit. Preserve V2 as a failed
admission attempt; its evidence is not retrospectively passed.

The frozen referee starts both game clocks only after initialization. The four
saved launcher checks include successful starts of 5–8.8 seconds, followed by
full first-turn clocks and valid timed decisions. This motivates V3's prospective
removal of only the extra two-second veto and redundant prestart probes. The
actual referee and bot initialization deadlines, candidate, flags, turn budgets,
pressure thresholds, affinity and memory controls are unchanged. Every real
startup is now part of the recorded game attempt; any actual failure still counts
and stops the cohort. No warmup, retry or seed substitution is allowed.

- Job: `sketch5-misty-soft-selection-games-v3`.
- Protocol: `benchmarks/plans/sketch5-misty-soft-selection-games-2026-11-02-v3.json`.
- Runner: `benchmarks/run_misty_soft_selection_study_v3.py`.
- Output: `results/sketch5-misty-soft-selection-games-2026-11-02-v3`.
- Safety: 1551101–1551104, both colors, eight 30+0.5 games.
- Screen: 1552101–1552112, both colors, 24 games at 180+2.

Before games, the remote worker checked the initialization auditor against four
valid saved launcher traces and five deliberately invalid variants. The auditor
checks readiness, private-observation ordering, and the full starting clocks.
The worker was dispatched at 17:16:42 UTC as PID 29561 and verified live at
17:20:34 UTC, after its first completed safety game. This is a dated snapshot.

The first safety game, 1551101 Black, was a loss in 70 plies with clean recorded
clock, private-input and resource checks. Its first search reached 7,944 nodes,
confirming expansion in the actual game path. Ten consecutive emergency moves
began at ply 51: enumeration still had pending work but no current endpoint
boards, with no reported truncation or dropped continuations. Those decisions
used the ordinary 30% belief allowance and left 0.48–0.52 seconds unused.
Both own rooks were already absent before the first emergency, so this does not
establish that emergency handling caused the loss. The candidate stays locked
through the study. This short-clock result is not normal-clock strength evidence.

Evidence:

- `results/misty-soft-selection-review-2026-11-02/stopped-v2-startup.json`
- `results/misty-soft-selection-review-2026-11-02/safety-first-game-v3.json`
- Completion auditor: `benchmarks/misty_soft_selection/cohort_audit_v3.py`

## Emergency decisions in earlier completed cohorts

A separate read-only audit covered every normal-clock decision in the allocator,
all-game-resolving and royal-priority cohorts. Report the cohorts separately:

| Candidate | Points | Emergency decisions | Games affected | Episodes followed by resumed search |
| --- | ---: | ---: | ---: | ---: |
| System allocator | 11/24 | 27/977 | 6 | 4 of 7 |
| All-game resolving | 18.5/24 | 2/845 | 2 | 2 of 2 |
| Royal priority | 14.5/24 | 6/971 | 2 | 2 of 3 |

All 35 emergencies had unfinished enumeration, pending input worlds, and no
current-endpoint board. Each left 3.13–3.97 seconds of nominal turn budget unused.
This supports investigating whether otherwise unused search time could help
belief work catch up. It does not prove that additional work would find a board
in time or change the eventual outcome. In the strongest completed cohort,
search resumed on the very next own turn after both emergencies. Recovery is
therefore not a complete explanation for its five losses, and the current search
experiment remains the priority. No extra computation or parameter change was
made to the live study.

Evidence: `results/misty-belief-availability-review-2026-11-02/three-completed-cohorts-v1.json`.
