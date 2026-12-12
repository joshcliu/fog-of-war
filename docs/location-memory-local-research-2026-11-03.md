# Exact location memory: correct facts, insufficient decision coverage

The separate location-memory prototype failed its usefulness gate. It repaired
the known divergent continuation but changed none of 356 historical emergency
decisions. It is not integrated into either strength candidate. The two earlier
shield/captor candidates now have a registered 64-game Linux selection schedule
and a passing local harness; no new Linux game has launched.

## Hypothesis and correction

A hidden captor's location need not be forgotten immediately. If a different
enemy is proven to have moved, the captor stayed put. The isolated ledger tracks
one location and a conservative set of possible types. It consumes every private
observation in order, retains facts through our own moves, refreshes directly
visible locations, and expires a hidden location on an ambiguous enemy move.
Timeout clears the fact before advancing the recorded observation endpoint.
It neither reconstructs the main belief nor invents a probability distribution.

V1 failed its concrete regression test before historical decision evaluation.
The earlier report misidentified e3-e2 as a pawn move; it is a **rook** move.
Excluding every rook as a potential castling mover consequently erased Qe5.
V2 admits a proven rook mover outside a1/h1/a8/h8, where castling is impossible
under this referee. Kings and corner rooks remain conservatively excluded.
The original corner-rook castling regression remains in the test suite. V1's
failure and source snapshot are preserved; V2 uses fresh generated seed 1791002.
This is a candidate correction, not a claim that V1 passed.

Protocol: `benchmarks/plans/macos-misty-location-memory-2026-11-03-v2.json`.
Output: `results/macos-misty-location-memory-2026-11-03-v2`.
Implementation: `benchmarks/misty_location_memory/`.

## Completed results

Generated checks covered 5,233 referee transitions, 1,531 fact assertions and
814 retained assertions. Every asserted location/type set contained the actual
enemy. Castling exclusion, default-off parity and interrupted-update clearing
passed. In the development continuation from 81025White, ply 80, the completed
parent chooses Kf2xe2 and permits Qe5xe2. The candidate chooses Kf2-f1, avoiding
that immediate capture using only private evidence of Re3-e2.

The separate historical audit checked all 208 streams and 356 emergencies.
Decisions were sealed before referee-truth analysis. All 1,020 recorded location
snapshots were correct. These snapshots include repeated certificates, not
1,020 independent deductions. Combined ledger-update and policy work took at
most 2.80 ms under the shared 20 ms allowance.

| Group | Histories | Emergencies | Changed decisions | Immediate exposures, parent → candidate |
| --- | ---: | ---: | ---: | ---: |
| Development | 108 | 132 | 0 | 6 → 6 |
| Historical validation | 100 | 224 | 0 | 10 → 10 |

The gate required two additional avoidances in two distinct validation histories
and no new exposures. It failed. No further integration or strength games follow
this prototype, and the threshold was not relaxed to accept the development fix.
These reused historical streams are not prospective tournament validation.

## Why more facts did not help

The decision reports distinguish information quantity from decision coverage:

- 277 turns had no certified retained location.
- 77 had a fresh or visible fact already handled by the parent.
- Only two had an older hidden fact applicable to the additional guard. The
  parent moves already avoided its possible attacks: 81007Black, ply 33, and
  81042White, ply 50.

Across all observations, 386 retentions were during our own move, 185 were direct
observations, and only 28 were certified by a different enemy mover. Thus a large
count of correct snapshots does not imply useful extra evidence at decision time.
The development branch is different from the original recorded trajectory; its
repair remains a concrete local mechanism result, not a substitute for the gate.

A separately registered post-decision audit examined all 16 remaining immediate
exposures of the unchanged parent. Every actual attacking source was currently
hidden. Thirteen cases had no vanished own piece; two had a hidden pawn victim
on the en-passant victim rank; one had a visible pawn capture. None supported
the narrow proposed extension of inferring hidden pawn captors outside that rank.
For example, 81012Black moves Kf8-e8 into a hidden pawn's promotion capture, and
81047Black moves Kd8-c8 into both a queen and bishop attack. Fresh-capture rules
alone cannot cover these examples.

Audit protocol: `benchmarks/plans/macos-misty-emergency-loss-audit-2026-11-03-v1.json`.
Sealed explanatory output: `results/macos-misty-emergency-loss-audit-2026-11-03-v1/gate.json`.
This audit produced no new policy choices and supplies no additional strength score.

## Prepared strength comparison

The independent Linux cohort compares the unchanged idle-budget parent plus
private emergency/king shield against the same candidate with one-turn hidden
captor knowledge. It does **not** include the failed location-memory extension.

Protocol: `benchmarks/plans/sketch5-misty-fallback-knowledge-screens-2026-11-03-v2.json`.
Runner: `benchmarks/misty_fallback_knowledge/study.py`.
Each arm has four short-clock and four normal-clock safety games followed by
24 balanced-color 180+2 games: 16 safety and 48 strength games in total. Arm order
rotates between paired seeds. Both eligible screens must finish before selecting
at most one candidate. Advancement requires 15/24, zero forfeits on either side
and clean provenance/clocks. A tie favors the simpler shield arm. No automatic
confirmation or default change follows. The broader goal still requires fresh
multi-opponent validation, not just this selection screen.

The unlaunched V1 protocol had a postgame-audit serialization mismatch: Python
tuple ranks were compared directly with JSON lists. V2 normalizes the recomputed
report through JSON; policies, schedule and all unplayed seeds are unchanged.
The old protocol is preserved and no V1 games were run.

The local harness passed all five processes, including four 12-ply wire checks
(48 ordinary decisions). It validated 64 unique balanced games, complete-screen
selection and failure rejection, recomputed 60 prior real emergency decisions,
and rejected 71 deliberate audit corruptions. This is harness evidence, not four
strength games or Linux validation.

Harness protocol: `benchmarks/plans/macos-misty-fallback-knowledge-harness-2026-11-03-v1.json`.
Gate: `results/macos-misty-fallback-knowledge-harness-2026-11-03-v1/gate.json`.
The separate Linux preflight remains a prerequisite. All locally available
registered candidate hashes match; Linux-only frozen artifacts still require
verification on Sketch5 and were not substituted with Mac binaries.

At 23:01 UTC Sketch5 had no live research jobs, but load1 was 351.48 and CPU
pressure avg10 was 24.28%, exceeding the 192/10% admission limits. SSH worked.
No source upload or remote job was started. Local jobs are terminal. Frozen
artifacts, defaults, paused automations and stopped user cohorts remain unchanged.

The next priority is prospective evaluation of the two already qualified local
policies when the registered Linux host conditions permit it. A broader uncertain
threat model would need its own hypothesis and validation, rather than interpreting
these sparse exact facts as a posterior or assuming hidden pieces stay still.
