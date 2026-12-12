# Conditional five-opponent qualification

Update 19:22 UTC: live Sketch5 worker verified. All 20 short/normal safety games
completed with zero technical failures; the full 120-game strength cohort has
started. No strength games were closed at the 19:21:48 snapshot. Safety points
are diagnostic only; no promotion, changed flags or source upload.


Current status at 18:44 UTC: **dispatched and verified live** as
`sketch5-catastrophe-goal-roster-v1`. All ten short-clock and two normal-clock
safety games have completed without technical failures. The remaining normal
safety and 120 strength games are pending. Earlier preparation notes below
record the pre-dispatch state; they do not request another launch.

## Dispatch update, November 6 at 18:19 UTC

After the user reconnected, the missing temporary control-only SSH configuration
was restored and the existing authenticated socket verified. Remote status showed
no duplicate or other live worker. The exact registered job
`sketch5-catastrophe-goal-roster-v1` launched at 18:18:56 UTC (PID 476486).
All selection, source and frozen-opponent prerequisites passed; it is waiting
for host admission before the first safety game. No strength games are complete.
Twenty safety games precede the unchanged 120-game five-opponent screen.

## Selection update

The complete parent screen finished at **16.5/24 (15W/3D/6L)**, with zero
failures. The independent full-cohort review passed on Sketch5, verifying all
32 games, 14 controller processes and actual runtime hashes. Both selection
gates are now satisfied. The registered roster inputs have been transferred,
but the roster has **not** launched: SSH expired during the later result fetch.
After reconnection, check remote status before dispatching this exact candidate
once. No new opponent games, confirmation or promotion are claimed.

The full goal requires one unchanged bot to score at least 18/24 against each
of the frozen Linux Adaptive, auxiliary recovery, opening-only Misty,
all-game-resolving Misty and Misty Idle Budget opponents. A parent comparison,
weak-control wins or a successful mechanism diagnostic cannot establish this.

The [registered protocol](../benchmarks/plans/sketch5-catastrophe-goal-roster-2026-11-06-v1.json)
binds only the existing catastrophe-shortcut candidate. Dispatch requires the
entire ongoing 24-game parent screen to pass its unchanged 15-point/no-failure
gate, followed by the separately registered independent full-cohort audit. A
partial score cannot select it, and a failed screen cannot silently substitute
the parent or another candidate. The study has not been dispatched.

After verifying the exact remote artifacts, the runner plays two short-clock
and two normal-clock safety games against each opponent. All 20 must pass before
120 fresh strength games: 12 color pairs against each of the five opponents,
at 180+2 with the existing 1,000-ply limit. Opponent order rotates between pairs;
timed games remain sequential on the calibrated Sketch5 allocation. All groups
finish even if a score target becomes unreachable, except that an infrastructure,
forfeit, clock or integrity error stops the cohort with evidence preserved.

The candidate's source, native binary, flags, beliefs, search limits, evaluator
and timing are unchanged from its parent screen. Seed ranges start at 72100101
for short safety, 72110101 for normal safety and 72120101 for strength, with
separate 100-seed offsets per opponent. The ranges were checked against prior
protocol allocations before registration. Every result is reported separately,
with paired uncertainty; scores are not pooled. The goal-score gate is 18/24
against every opponent. Independent confirmation and replication remain separate
requirements before any default proposal.

## Historical opponent source isolation

Preparation found eight shared adapter files had changed since the November 3
roster was frozen. Seven had gained the Fog-of-War rule repair installer; the
deadline adapter also gained explicit invalid-search error containment. These
are intentional later repairs, but applying them to a historical opponent would
change its identity.

All 248 benchmark files in the original roster were recovered with exactly their
original hashes. The eight changed files came from preserved source snapshots;
the others still matched. They are archived in
`benchmarks/misty_goal_roster/historical-opponents.tar.gz`, with per-file origins
and hashes in the adjacent JSON. The three old Misty opponents run from an
isolated checkout with those original wrappers and the original Linux runtimes.
The native opponents retain their original binaries and flags. The candidate
continues to use its current repaired adapter. No shared working source or frozen
artifact was reverted or overwritten.

If an old opponent fails, that failure counts and stops the study. We will not
silently repair it, drop its game or count a forfeit as clean goal validation.

## Completed harness checks

The [local harness](../benchmarks/plans/macos-catastrophe-goal-roster-harness-2026-11-06-v1.json)
completed all 13 processes under the compute lock and six-GiB watchdog. It ran
no bots or new games. Checks covered exact commands and score accounting for all
five interfaces, ten rejected selection-gate mutations, isolated import of all
14 historical adapter modules, and ten saved both-color replay audits. Those
audits rejected 78 corrupted copies covering score, private observation, missing
metrics, clocks, accepted moves, failures and shortcut/partial-guard flags.

The synthetic selection fixtures exist only in memory and do not replace the
real, still-pending screen/audit gates. Local checks do not validate missing Linux
binaries: the remote runner must verify those before any safety game.

Evidence: `results/macos-catastrophe-goal-roster-harness-2026-11-06-v1/gate.json`.
No arena upload, promotion or new strength result follows from the harness.

## Current parent-screen evidence

At 03:46 UTC the existing Linux job was confirmed live, with 13 points from 18
games (12W/2D/4L) and no failures. The last fetched, closed 16-game prefix contains
four losses. Their private telemetry shows distinct cases:

| Candidate game | Emergency turns | Last decision evidence |
| --- | ---: | --- |
| 71470101 Black | 0 | 262,144 retained worlds, completed guards, sampled king danger 390/1,000 for the selected move; only the own king remained |
| 71470102 Black | 5 | Belief had recovered to 314 worlds; final optional guard incomplete, independent king scan complete with 14/314 sampled danger |
| 71470105 White | 0 | Two worlds and completed guards; selected move had king danger in both worlds, with enemy rook f2 and queen g2 visible |
| 71470108 Black | 5 | Last five decisions all had zero current-endpoint worlds and used emergency play; enumeration was incomplete and truncated |

These are descriptive different trajectories, not paired causal estimates.
The final position alone does not establish when a loss became avoidable or
unavoidable. They do show that guard completion, retained-support exhaustion
and earlier strategic decisions need to be distinguished. The current candidate
will not be changed in response to this partial evidence.
