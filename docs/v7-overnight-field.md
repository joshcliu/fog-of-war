# Testing where Fogitos v7 can spend spare time

The opponent-sighting score earned 111.5/200 against v7, while the faster filtered updater earned 50.5/100. On the 100 shared fixtures their difference was four points, with a paired interval spanning zero. The overnight queue gives those two frozen binaries a fresh test and compares three ways to spend up to 0.4 seconds on a turn. All matches use 180+2. There is no overall time cutoff. [Previous study](v7-reveal-and-sighting-games.md) · [Frozen protocol and openings](../benchmarks/plans/sketch5-v7-overnight-field-2026-11-24-v3.json)

| Stage | Games | Comparison |
| --- | ---: | --- |
| Playing checks | 24 | Ordinary extra search, independent verification and preparation. Four openings, both colors against v7. |
| Opponent runtime checks | 8 | Play complete ordinary-v7 games against the two independent opponent families. Both must start, play past the opening and finish cleanly. |
| Independent replication | 1,080 | Submitted v7, the filtered updater and the opponent-sighting score each play v7, v6 and Misty v4. |
| Spending the extra time | 1,360 | Filter alone, extra ordinary refinement, verify the final choice, or prepare the next decision. All four play the same 85 openings in both colors against v7 and v6. |
| Fresh confirmation | 1,280 if an arm is eligible | Lock one candidate and compare it with submitted v7 on 80 new openings in both colors against v7, v6, Misty v4 and a held-out greedy rules player. |

**Independent verification** asks whether the move we are about to commit survives a challenge on 16 distinct compatible boards outside the search roots. For each board it evaluates both moves and legal opponent replies. A simulated defender chooses one reply on boards sharing its current sighting and legal menu for that candidate move. This approximates the defender's history and assumes it can distinguish which candidate we played. Two separate eight-board panels must both favor the alternative. The bot keeps its original move when it runs out of time, boards or evidence.

**Preparation** commits to the current move first. It uses each simulated opponent's private search policy to generate possible replies. Where the best follow-up changes with what Fogitos would see next, it deepens the competing continuations in the carried tree. It records both the work it performed and how often those exact decision nodes survived to the next search. The ordinary-refinement control can spend the same time on the current move. The filter-only control can save the time on its clock. These budgets are ceilings, and actual spending can differ.

The runner locks the winner before opening confirmation. Its ranking accounts for the different openings using the paired control in each stage. All forfeits count in the scores. A candidate qualifies as a stronger research checkpoint only if it gains at least five points per 100 against the field, its paired 95% lower bound is positive, it clears the direct v7 comparison, its point estimate holds up against each other opponent and confirmation is forfeit-free. A measured reduction in latency or a higher rate of move changes is diagnostic. [Runner](../benchmarks/v7_overnight_field/study.py) · [Search implementation](../benchmarks/v7_overnight_field/search.inc)

To check live progress at any time from the repository, run the following command using the shared Sketch5 connection. The log records completed games every 32 finishes and each change of stage.

```sh
python3 scripts/remote_compute.py logs --id sketch5-v7-overnight-field-2026-11-24-v5
```

The first launcher stopped before scheduling any game when the Misty adapter installer called a Python 3.11 hashing API on Python 3.10. The replacement launcher verifies the same SHA-256 bytes with the portable repository helper and keeps the original fixture roster. [First launcher receipt](../results/remote-jobs/sketch5-v7-overnight-field-2026-11-24-v1/state.json)

The Linux replacement passed the native contracts, both color parity checks and isolation checks for 28 CPU lanes. The previous 300 games took 26.5 minutes on 40 lanes. Scaling that throughput to 28 lanes gives about 7.9 hours for the roughly 3,750 scheduled games. Additional search work, opponent speed, stage boundaries and the mix of game lengths can move the finish time in either direction. [Linux build](../results/sketch5-v7-overnight-field-2026-11-24-v2/build.json) · [CPU allocation](../results/sketch5-v7-overnight-field-2026-11-24-v2/allocation.json)

## Opponent runtime and preserved fixtures

All 24 new-arm playing checks finished without a forfeit. Preparation earned 6/8, ordinary extra refinement 3.5/8 and verification 3/8. The verifier switched ten moves; preparation reused 200 of its previously worked-on root node identities on the following turn, counted across the eight games. Four openings are too few to choose a winner. [Playing checks](../results/sketch5-v7-overnight-field-2026-11-24-v2/smoke-summary.json)

During the first field block Misty exited before playing because its frozen extension requires Linux CPython 3.14. The study supervisor stopped admitting games and let active games finish. The continuation uses the exact interpreter and process-local huge-page setting from the earlier 384-game field and verifies the interpreter before launch. It retains every valid v7/v6 fixture once and retires the affected opening panel for Misty. The Misty stratum uses 60 independently drawn new openings in both colors for all three focal bots. The fresh confirmation still matches all four opponents on the same openings. Runtime failures are recorded as operational losses and excluded from evidence about playing strength. [Drain evidence](../results/sketch5-v7-overnight-field-2026-11-24-v2/admission-drain.json) · [Continuation](../benchmarks/v7_overnight_field/continuation.py)

The drain preserved 29 played v7/v6 replication games and 14 zero-ply Misty exits. Their IDs are in the continuation protocol. Each of the 29 valid fixtures is read from its original audited replay. The 14 exits are retained separately in the operational record. The final planned total is 3,752 scored or qualification games including the runtime checks, plus the 14 archived initialization failures.

## Completed replication and screening interruption

The three focal bots each completed 120 games against each opponent. On the same field, ordinary submitted v7 earned 221.5/360, the filtered updater 208/360 and the sighting-score candidate 206.5/360. The sighting score earned 63/120 against v7, 56/120 against v6 and 87.5/120 against Misty. Its paired difference from ordinary v7 across the field was −4.17 points per 100 games (95% interval −9.86 to +1.39). One forfeit counted in the ordinary-v7 fixtures. [Paired field results](../results/sketch5-v7-overnight-field-2026-11-24-v3/replicate-combined-summary.json)

The next stage retained 719 of 1,360 completed games before Stockfish missed its startup readiness limit on one lane. Four of eight probes returned a handshake, all beyond the 1.5-second limit. The fixture has no player receipt or replay. The continuation preserves all completed outcomes, including a v7 startup forfeit in the verification arm. Its remaining 641 screening fixtures keep their original openings, seats, bots and clocks. The four-opponent confirmation remains conditional on selection after the complete screen. [Failed readiness probe](../results/sketch5-v7-overnight-field-2026-11-24-v3/screen/v6-4261800017-verify-black/readiness.json) · [Continuation protocol](../benchmarks/plans/sketch5-v7-overnight-field-2026-11-24-v4.json)

The second admission stop occurred after 767 of 1,360 screening games. That total includes all 719 inherited outcomes and 48 additional games. On the affected lane all eight Stockfish handshakes succeeded but took 2.12–3.68 seconds, above the 1.5-second limit. Neither actor started. Preparation had 105/186 points, extra refinement 103.5/195, verification 106.5/200 and the filter 100.5/186. The arms still have different fixture mixes. The next execution segment caps concurrency at 14 lanes and requires two timed UCI handshakes on each assigned CPU set before it can take a game. The 593 unplayed fixtures retain their original seeds, colors, clocks and per-game readiness checks. [Admission evidence](../results/sketch5-v7-overnight-field-2026-11-24-v4/result.json) · [Reduced-concurrency protocol](../benchmarks/plans/sketch5-v7-overnight-field-2026-11-24-v5.json) · [Dispatch state](../results/local-dispatch/sketch5-v7-overnight-field-2026-11-24-v5/state.json)

## Mixed-field confirmation retired

All 1,360 screening fixtures finished. Ordinary extra search was selected for confirmation. In the confirmation, Misty's launcher asserted that transparent huge pages were enabled on entry, even though the study's parent process had already disabled them. The archived opponent exited before move one in 58 fixtures. Every one of those forfeits has the same assertion in its private replay. They provide no evidence of playing strength against Misty.

The supervisor stopped admissions after 211 recorded fixtures. The eight in-flight games finished and each wrote its own audited row, for 219 audited fixtures in total. We preserved 161 on-board results and recorded the 58 operational losses separately. The aggregate confirmation is incomplete. The user then selected submitted v7 as the sole opponent for future tests. [Drain receipt](../results/sketch5-v7-overnight-field-2026-11-24-v5/admission-drain.json) · [Example replay](../results/sketch5-v7-overnight-field-2026-11-24-v5/confirm/misty-4262200056-v7-black/replay.json.gz) · [V7-only execution plan](../benchmarks/plans/sketch5-v8-v7-only-2026-11-24-v1.json)
