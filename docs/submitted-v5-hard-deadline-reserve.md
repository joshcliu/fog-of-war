# Submitted Fogitos v5 with a reply deadline and spare boards

The candidate keeps submitted v5’s 256 search roots, one-second refinement, search carryover and four-million-position threshold. Whenever the compatible set grows beyond that threshold, it puts the first 262,144 boards in the active set and saves the next 262,144 in reserve using the same seeded ordering. The reserve belongs to the most recent overflow. After a contradiction it follows those histories through the player’s private observations and actual moves. A recovered position must explain the entire intervening history to reenter search. [Implementation](../benchmarks/v5_deadline_reserve/brain.cpp) · [Recovery code](../benchmarks/v5_deep_reserve/reserve.hpp)

A separate process prepares the observation-based emergency move while the native worker is available for normal search. The supervisor releases its best completed move before the remaining bank falls below two seconds or one quarter of the starting bank for that turn, whichever is smaller. On a deadline it pauses the worker and its Stockfish children and resumes them on the player’s next clock. Queued work uses the action the supervisor actually played. Each response carries a turn number, so an old search result cannot replace a current move. The expensive active-set update for the chosen move is charged at the beginning of the next own turn. The referee freezes both bots’ entire process groups between turns. Scheduling and protocol delivery remain measurable sources of overhead. [Supervisor](../benchmarks/v5_deadline_reserve/player.py)

## Reliability checkpoint

[Fogitos Deadline + Reserve RC1 for Linux x86-64](../dist/fogitos-deadline-reserve-rc1.zip) contains the exact tested worker, its supervisor, Stockfish and corresponding sources. Build with `bash build.sh` and use `bash run.sh` with the course referee. SHA-256 `a105fa03ba34c20e0fd9fa4b7e10ed48fdc1fcd636730af2133b5fa4f1267dd8`.

The exact ZIP passed all 29 file checks on Sketch5 and played twelve plies as each color through its extracted launcher. All twelve RC1 moves were legal, logged search decisions. An earlier attempt to rebuild the ZIP on the server stopped before any game because an old Stockfish source-distribution path was missing; the direct artifact test used the original ZIP with the same digest. [Linux qualification](../results/sketch5-v5-reliability-checkpoint-2026-11-19-v2/verified.json)

## Results on Sketch5

Across the eleven archived losses the candidate won three, drew one and lost seven. Ordinary submitted v5 lost all eleven again, each for its original reason. The candidate had zero timeouts or process exits in the continuations and the 50 fresh games.

| Original failure | Positions | Candidate W–D–L | Replayed v5 W–D–L | Points gained |
| --- | ---: | ---: | ---: | ---: |
| Time forfeit | 7 | 1–1–5 | 0–0–7 | 1.5 |
| Empty belief | 4 | 2–0–2 | 0–0–4 | 2 |
| Total | 11 | 3–1–7 | 0–0–11 | 3.5 |

One of the three wins ended with an on-board king threat. In the other two, the opponent exited. The draw came by threefold repetition. All seven remaining losses ended on the board.

- In `1798511020`, White’s belief stayed empty. Its emergency move from d6 to f8 produced an on-board win two plies after the fork. In `1798511039`, Black had 6.93 seconds left at the fork, played 55 more moves (eight emergency replies at the deadline and 47 searches), and drew. [First replay](../results/sketch5-v5-hard-deadline-reserve-2026-11-19-v1/continuation/1798511020-white-candidate/replay.json.gz) · [Second replay](../results/sketch5-v5-hard-deadline-reserve-2026-11-19-v1/continuation/1798511039-black-candidate/replay.json.gz)
- The spare recovered three compatible boards in `1798531050`, the only successful recovery among the four historical contradictions. Black searched and played e8–e1, exhausted its belief again, and lost seven plies after the fork. Neither of the two wins from an empty belief had a logged recovery. [Recovery replay](../results/sketch5-v5-hard-deadline-reserve-2026-11-19-v1/continuation/1798531050-black-candidate/replay.json.gz)
- From the normal starting position, the candidate scored **27/50** against frozen v5 (23 wins, eight draws, 19 losses, 54%, paired 95% interval 40–68%). The candidate had zero forfeits. Frozen v5 lost once on time and once by exit. Twelve fresh games produced a logged reserve. It restored the belief in two games, one win and one loss. The candidate logged 2,291 searched moves, 23 deadline replies and 25 empty-belief replies. The study missed the 30-point advancement criterion and the interval includes parity. The combined build is preserved as a reliability checkpoint. Submitted v5 remains the arena benchmark. The [deadline-only ablation](../benchmarks/plans/sketch5-v5-deadline-only-2026-11-19-v1.json) isolates the cost and benefit of the spare boards.

The 23 deadline replies in the fresh head-to-head were concentrated in three games. RC1 lost all three on the board. The clocks before those turns ranged from 2.65 to 32.33 seconds. A deadline reply proves that RC1 returned a legal move while it still had time. It cannot establish whether ordinary v5 would have flagged or returned a better move in that same position. The eleven paired continuations above are where we directly measured points recovered from previously reproducible forfeits.

Excluding the two opponent forfeits descriptively, RC1 scored 25/48 in games decided on the board (21 wins, eight draws and 19 losses). Six of the 50 games contained an empty-belief or deadline reply by RC1. All six ended in on-board losses. These were already difficult positions, so the split alone cannot measure how playing an emergency move changed the result.

The final moves in the fresh set point to a second problem. Of RC1’s 19 losses, 13 ended immediately after an ordinary searched move, three after an empty-belief reply and two after a deadline reply. One final log line was unavailable. In every loss, the piece that could take the king had been hidden on its square from RC1 immediately before its move. Seventeen of the 19 final positions had an alternative that survived that turn on the true board. That is a hindsight count. The player could select such a move in advance only to the extent its observations or belief distinguished the danger. [Private-view final-move audit](../results/local-deadline-reserve-terminal-moves-2026-11-19.json)

We also reconstructed the entire private belief on all ten RC1 losses where the terminal move came from logged ordinary search and the belief had never overflowed. Every reconstructed turn’s board count matched its original trace. In three of those ten positions at least one legal move left the king safe for the next reply on **every** compatible board. RC1 chose a move that exposed the king on 56/202, 8/54 and 18/1,685 boards respectively. For example, in the 54-board position, c4–f4 was the only move safe against immediate capture everywhere. RC1 chose c6–a7 with probability one. The other seven positions had some immediate risk under every move. This diagnostic suggests testing a conditional preference for a provably safe alternative on independent complete games. It does not establish the downstream value of that preference. [All private move risks](../results/local-deadline-reserve-terminal-beliefs-2026-11-19.json)

The original runner stopped during postgame verification. In one control (`1798511078`), the referee accepted Black’s forced f6–h5, then White exited on the next turn. The referee froze Black before its post-move telemetry line was written. The independent recount checked the accepted move, both views, clocks, full focal prefix and all game endings directly from the saved replays. All 22 continuations and 50 fresh games counted, including this control. [Independent recount](../results/local-v5-hard-deadline-reserve-audit-2026-11-19-v1.json) · [Audit code](../benchmarks/v5_deadline_reserve/audit.py)

## Fresh deadline-only comparison

The deadline-only build differs from RC1 by one assignment. It stores zero spare boards. Both keep the same supervisor, legal standby, private-history updates, 256-root search and 180+2 clock. Four safety games and three-way fixed-work parity preceded 100 fresh games on 32 Sketch5 CPU lanes. The two opponents played the same 25 seeds in both colors. An independent recount checked every move, both observations, clocks, seeded commands, frozen binaries and result.

| Focal bot | Opponent | W–D–L | Points | Paired 95% score interval | Focal / opponent forfeits |
| --- | --- | ---: | ---: | ---: | ---: |
| Deadline + Reserve RC1 | Deadline only | 22–9–19 | 26.5/50 | 40–66% | 0 / 0 |
| Deadline only | Submitted v5 | 21–4–25 | 23/50 | 34–58% | 0 / 3 |

Against deadline-only, RC1 reached compression in 14 games and restored a belief once. The direct score favors retaining the reserve at this checkpoint, with considerable uncertainty about its effect on ordinary playing strength. In the other panel frozen v5 forfeited twice by exit and once on time. Deadline-only finished all 100 fresh games without a forfeit and scored below half against submitted v5. The new panels and the earlier 27/50 use different opponents or seeds and are reported separately. [Protocol](../benchmarks/plans/sketch5-v5-deadline-only-2026-11-19-v1.json) · [Independent game recount](../results/local-v5-deadline-only-audit-2026-11-19.json)

## Comparisons

The eleven archived positions consist of seven time forfeits and four exhausted beliefs. Each has a control and candidate continuation against v5. Before each continuation, the referee rebuilds the board, repetition history and both clocks. Each bot receives its private observations and commits its own recorded actions. Four deterministic solver rounds per prefix decision rebuild both search trees, because the original live timed trees were never serialized. Each prefix belief count and overflow count for the focal player must match the original. From the failed turn onward both players choose their moves normally with the recorded clock and two-second increment. The two continuations run on the same pinned lane in seeded order. A new loss-to-win counts as a paired rescue only when the new control also loses that position. Opponent forfeits and draws are reported separately.

The separate full-game study uses the frozen Linux v5 executable as the opponent for 25 fresh seeds with colors reversed. The criterion for advancing the candidate is at least 30 points from the 50 games, a 95% seed-paired interval above 50%, and zero forfeits by either bot. These are exploratory games. [Protocol](../benchmarks/plans/sketch5-v5-hard-deadline-reserve-2026-11-19-v1.json) · [Motivating eleven replays](submitted-v5-time-and-refill.md)

## Historical opponents

The population study compares this checkpoint and submitted v5 against former arena v4 (Misty), frozen Adaptive and the historical Auxiliary Recovery bot. Each entrant plays 24 games per opponent at 180+2. Both entrants receive the same seed, color and compute lane for every comparison. Full-game points and points in games decided on the board are recorded separately. [Population protocol](../benchmarks/plans/sketch5-rc1-historical-population-2026-11-19-v1.json)

All 144 full games and 12 safety games are complete. An independent recount verified the moves, private views, clocks, paired CPU lanes, frozen configurations and final results.

| Historical opponent | RC1 points | Submitted v5 points | RC1 forfeits | Submitted v5 forfeits |
| --- | ---: | ---: | ---: | ---: |
| Adaptive | 19.5/24 | 11.5/24 | 0 | 1 |
| Auxiliary Recovery | 14.5/24 | 14.5/24 | 0 | 2 |
| Arena v4 (Misty) | 20/24 | 17/24 | 0 | 2 |
| **Total** | **54/72** | **43/72** | **0** | **5** |

All three opponents finished every game. In games decided on the board RC1 scored 54/72, and submitted v5 scored 43/67. Across the 12 common seed families the difference in total score was +15.3 percentage points (paired bootstrap 95% interval +2.8 to +26.4). This clears the preregistered bar for independent replication. The gap exceeded the five v5 forfeits, but playing different continuations also changes the boards reached. These games cannot attribute the remaining six points to any one change.

A matched game-by-game comparison helps quantify the trade. RC1 scored better in 20 of 72 seed/color/opponent pairs, the same in 44 and worse in eight. Among the five pairs where submitted v5 forfeited, RC1 won three and lost two. Among the other 67, RC1 improved in 17 and fell behind in eight for a net gain of eight points. These pairs start at the initial position and can diverge before a forfeit would occur. The eleven replay forks above give the more direct estimate for an already failing position. [Verified game records](../results/local-rc1-historical-population-review-2026-11-19.json)

The moves themselves also diverged in 71 of the 72 pairs. Our entrant was the first to choose a different move 39 times and the common opponent was first 32 times. All 39 of our first differences occurred during ordinary search before a single compression. Timed search can vary even with identical seeds. This makes whole-game scores informative about the released combination, but individual move differences cannot be attributed to reserve recovery.

Both sides of the Auxiliary Recovery matchup illustrate what the clock fix leaves open. In seed 1798713011 Black, RC1 had 177 seconds, 2,668 compatible positions, 883 searched roots and no overflow. It played c5–c4 while an unseen White rook on g5 threatened its king on g8. Three king moves would have survived that turn on the true board. In seed 1798713001 Black, RC1 put its own rook on c1, outside White’s view. White played a4–a5 and left its king capturable. Across RC1’s 16 on-board losses the attacker was hidden before its final move every time. Fourteen final moves came from normal search, one from the deadline path and one lacked its final trace. These are retrospective observations; the players chose from private views. [Loss replay](../results/sketch5-rc1-historical-population-2026-11-19-v1/match/auxiliary-1798713011-black-reserve/replay.json.gz) · [Win replay](../results/sketch5-rc1-historical-population-2026-11-19-v1/match/auxiliary-1798713001-black-reserve/replay.json.gz) · [Independent recount](../results/local-rc1-historical-population-review-2026-11-19.json)

The [independent replication](../benchmarks/plans/sketch5-rc1-historical-replication-2026-11-19-v1.json) uses the identical checkpoint binaries, three opponents and advancement criterion on 12 new seed families. Its 144 game results are analyzed separately from the table above.

### Independent replication

On the next 12 seed families RC1 earned **51/72** and submitted v5 earned **51.5/72**. The paired difference was −0.7 percentage points, with a 95% interval from −17.4 to +14.6. Both completed every safety game. RC1 finished all 72 full games without forfeiting. V5 forfeited once against arena v4, and RC1 won the corresponding paired start. Across all 72 pairs, RC1 scored better in 21, worse in 21 and the same in 30. The independent recount verified all 156 replays, including both private observations, accepted moves, clocks, binaries and CPU lanes. [Replication recount](../results/local-rc1-historical-replication-review-2026-11-19.json)

| Historical opponent | RC1 | Submitted v5 |
| --- | ---: | ---: |
| Adaptive | 13.5/24 | 21.5/24 |
| Auxiliary Recovery | 18/24 | 11/24 |
| Arena v4 (Misty) | 19.5/24 | 19/24 |

In the replication's one paired start where submitted v5 forfeited, RC1 won. In the other 71 paired starts, RC1 earned 50 points and v5 earned 51.5. This is a direct reason to preserve RC1 for its demonstrated ability to finish games while continuing to use v5 as a strength benchmark. [Paired replication results](../results/local-rc1-historical-replication-review-2026-11-19.json)

The initial 11-point population lead did not replicate. The largest original advantage was against Adaptive, which reversed on fresh seeds. Keep the tested archive as a reliability checkpoint and keep submitted v5 as the playing-strength benchmark.
