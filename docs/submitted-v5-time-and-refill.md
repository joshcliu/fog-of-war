# Finishing Fogitos v5’s move before the clock expires

Submitted Fogitos v5 can spend its bank enumerating boards consistent with a new sighting. Across 96 archived games, 214 of 216 completed turns lasting at least ten seconds spent their largest measured phase on belief updating. The median slow turn used 13.46 seconds on the belief, 1.94 seconds constructing search and 1.11 seconds refining it. Each figure is the median of its own phase. Seven further turns actually flagged. The saved private histories let us finish those interrupted belief updates offline and measure their cost directly. [Timing census](../results/local-v5-deep-reserve-timing-2026-11-19-v1.json)

The timing comparison moves the inexpensive visible-piece checks ahead of the king-survival check. Both executables still enumerate every child and perform the exact visibility test on surviving candidates. Each position gets both builds on the same Sketch5 CPU lane, in alternating order across games. The comparisons check generated children, prior board counts, overflows, final error and an ordered final-state digest. The recorded bank applies to the whole live turn. The benchmark times only the belief update. Concurrent host activity and one observation per build and position limit precision. [Protocol and pinned inputs](../benchmarks/plans/sketch5-v5-belief-replay-cost-2026-11-19-v1.json)

## Measuring the interrupted turn

All seven private histories matched on the number of boards, the number of generated children and the final ordered-state checksum. The median paired update used **5.0% less wall time**. Four final turns sped up and three slowed down. Six of seven original updates exceeded the recorded bank on replay. Five of seven optimized updates still exceeded it before any search or move output.

| Seed and side | Recorded bank | Original update | Cheap checks first | Children tested |
|---|---:|---:|---:|---:|
| 1798511008 Black | 9.99 s | 8.37 s | 8.74 s | 9,411,117 |
| 1798511018 Black | 41.07 s | 47.61 s | 48.34 s | 118,257,260 |
| 1798511019 White | 16.09 s | 29.71 s | 25.56 s | 59,082,709 |
| 1798511039 Black | 6.93 s | 8.97 s | 7.33 s | 17,985,790 |
| 1798511072 White | 6.92 s | 7.61 s | 6.25 s | 17,729,411 |
| 1798511076 White | 7.03 s | 8.15 s | 7.75 s | 9,764,316 |
| 1798511093 Black | 6.81 s | 8.16 s | 8.78 s | 11,131,007 |

Across the preceding turns on each forced history, the faster filter used 2.0–26.8 fewer seconds, with a median saving of 20.6 seconds. This is a second way optimization could help. In live play a larger remaining bank, different host contention and timed search can change the trajectory. Only replaying a full continuation can measure a saved game. The 118-million-child turn is a candidate for partitioning parents across cores and merging exact distinct-board sets or deterministic bottom-k samples. A speed comparison should verify the ordered result because the move search samples roots by index.

[Completed Sketch5 timings](../results/sketch5-v5-belief-replay-cost-2026-11-19-v1/summary.json) · [Recount and earlier-turn times](../results/local-v5-belief-replay-cost-audit-2026-11-19-v1.json)

## Recovering after a contradictory observation

The earlier small-checkpoint replay recovered 0/3 naturally empty beliefs. The later dormant reserve of 32,768 boards recovered 0/4 across three archived branches and one fresh game. For this diagnostic we kept the inputs to the last overflow, including its private observation, the update phase and the seeded ordering. On a true contradiction we regenerated ranks 1–524,288, checked that the first half reproduced the ordered original sample, then gave the **next** 262,144 boards to four independent depth-first workers. Each replayed only private observations and the bot’s actual moves. A small exact fixture required the same code to recover a known witness. [Earlier small-checkpoint test](obscuro-recovery-and-reply-verification-2026-11-18.md) · [Earlier 32,768-board reserve](submitted-v5-deep-reserve.md)

| Failed game and side | Bank | Regenerating the ranked sample | Checking its unused half | Distinct compatible endpoints found |
|---|---:|---:|---:|---:|
| 1798511020 White | 113.54 s | 37.02 s | 0.07 s | 0 |
| 1798511041 Black | 123.52 s | 9.07 s | 0.18 s | 0 |
| 1798511078 White | 15.19 s | 41.33 s | 1.00 s | 0 |
| 1798531050 Black | 133.66 s | 31.48 s | 0.37 s | 3 |

All four runs visited every one of the 262,144 new parents. In the three unsuccessful cases the traversal exhausted every continuation from those parents. The positive case reached the current turn after 21 private operations. Compatibility establishes that those three boards could explain everything the bot saw. Actual winning chances after recovery require playing continuations. At the 15-second bank the regeneration alone would have flagged. Storing that spare tranche during original compression would avoid regeneration when the active belief empties. It would add roughly 24 MiB of board payload at 96 bytes per board, plus selection overhead and CPU work on the overflow turn. An earlier compression could also have discarded the relevant ancestors.

## A move available before either failure

A separate post-hoc local diagnostic ran the existing fallback on the eleven terminal private histories. It received the observations, actual own moves and recorded bot seed. All eleven moves were legal under the independent MIT referee, and none exposed the king to capture on the next ply. Ten of these positions had no legal move that exposed the king immediately, so this verifies a practical emergency action without establishing strategic quality. The four contradiction cases and seven timeouts were selected retrospectively. There were no playing games in either diagnostic. [Per-position moves and alternatives](../results/local-v5-standby-on-failures-2026-11-19-v1.json)

The proposed playing change prepares a legal move immediately and lets a better move replace it whenever verified search finishes. A response deadline must include whole-belief bookkeeping after selection. The submitted program calls `record_move` before writing the move to stdout. Any deferred operations must be charged on subsequent own turns, replayed in their original order, and checked against new observations. Keep ordinary search on timely turns. Test the deadline on flagged and ordinary turns, count legal replies and subsequent wins, and charge overflow-time reserve work and peak memory to the candidate.
