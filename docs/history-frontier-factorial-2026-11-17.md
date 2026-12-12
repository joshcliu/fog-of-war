# History weighting and deep-first scheduling against frozen v5

The [registered four-arm experiment](../benchmarks/plans/sketch5-history-frontier-factorial-2026-11-17-v2.json) compares frozen v5 self-play, private-history weighting alone, deep-first scheduling alone and both changes. The opponent in every game is the identical frozen November 7 Linux v5 package. Every arm uses the same v5 clock policy, 180 seconds plus two seconds per move, up to 32 search roots and 8,192 tree nodes. Each arm first gets two safety games, then the same 12 fresh seeds once in each color. Safety games have separate scores. The opponent uses the same seed offset in all four arms. Wall-clock searches can vary with scheduling even for identical bots.

## What changes in each arm

The [weighting filter](../benchmarks/history_frontier/weighting.py) follows legal histories from the starting position, forces our actual moves and conditions on each private observation. It scores hypothetical opponent moves using the frozen private-view move model, with 5% probability reserved for a uniform legal move. After each completed observation update, it keeps up to 96 weighted particles. A completed filter distributes half the available prior to the closest represented enemy-piece layouts on the already selected roots. Ties share the mass. Unrepresented mass is uniform. An incomplete or empty filter uses the v5 prior. The filter gets up to 40 ms and 5% of the existing per-turn allowance, whichever is smaller. It supplies weights to the solver, and does not add missing boards to the main belief.

The [native scheduler](../benchmarks/history_frontier/scheduler.py) makes four old boards available first, then interleaves advancing selected lines to the newest observation with transferring further old boards. It widens once eight current boards are available and retains limited older lineages if truncated work runs dry. Only boards satisfying the complete private transcript can be published. The combined arm turns on both changes. This comparison estimates the effect of the scheduling package, including the saved lineages when exercised.

Linux qualification checks complete and interrupted public/private replay, the weighted transitions against a separately calculated distribution, and the same opening move and roots. The original November 17 v1 job compiled its native components but stopped before games because the ZIP writer mutated reader metadata when composing the second archive. V2 copies entry metadata, uses fresh seeds, and preserves the same playing implementations. All three repaired packages also passed a separate local ZIP/manifest round-trip with stand-ins for the Linux binaries.

## Results

All 104 games and 208 bot startups passed the independent replay, clock, and package checks on Sketch5. There were zero forfeits. The independent review checked 4,539 locally available pinned files, including each extracted playing package. The single-component and combined packages shared identical component files for each enabled feature. Safety games are excluded from the table.

| Candidate against frozen v5 | W–D–L | Points / 24 | Emergency moves / decisions | Losses with any main-belief exhaustion |
| --- | ---: | ---: | ---: | ---: |
| Frozen v5 control | 7–4–13 | 9 | 5 / 1,004 | 3 / 13 |
| History weighting | 11–2–11 | 12 | 15 / 953 | 2 / 11 |
| Deep-first scheduling | 8–8–8 | 12 | 5 / 1,222 | 2 / 8 |
| Both | 7–6–11 | 10 | 4 / 1,136 | 1 / 11 |

The designated self-play seat and opponent use different seeds, so a score of 12 in the control is not guaranteed. Against this measured control, weighting and scheduling each gained 12.5 percentage points; their paired 95% bootstrap intervals across 12 seed pairs were [−18.8, +41.7] and [−8.3, +31.3] percentage points respectively. The combined gain was +4.2 [−18.8, +27.1], and the interaction was −20.8 [−50.0, +12.5]. All intervals include zero. None qualified at 15/24.

History weights reached equilibrium updates in all 24 weighted games in both arms. They influenced 438/953 turns with weighting alone and 678/1,136 with both. In the combined arm they ran on 183/234 decisions before ply 20 and 495/902 later. On 380 later decisions the auxiliary particle filter had zero surviving histories. The scheduler interleaved in all 24 scheduling-only games and 23/24 combined games. It attempted an anchor rewind zero and one times respectively. These scores provide little evidence about recovery after actual exhaustion. Across the 80 baseline-versus-deep candidate decisions for which every preceding move matched, both arms had positive main beliefs; their longer complete games often reached different positions.

In ten of the eleven combined-arm losses the main belief stayed nonempty for the whole game. All ten searched final decisions had at least one root in which the played move exposed our king. In eight the chosen move tied for the lowest unweighted one-move risk among legal actions. This tally measures private root support after the fact; neither the exact attacking piece nor the learned probability of that attack necessarily matches the true board.

Two replays show different ways a positive belief can yield a losing move.

- With Black on seed 782117107, both modules were enabled. At ply 85 our main belief had 6,568 current boards. Kxf7 exposed our king on six of 32 roots; Kh6 was safe on all 32 and on the referee board. The secondary filter was empty, both final guards timed out, and the played king stepped onto a hidden rook's line from d7. The alternative avoids immediate loss; the bot was down 15 material points, so this is not a claim that it could have won. [Decision trace](../results/sketch5-history-frontier-factorial-2026-11-17-v2/both/population-both-782117107-black/game/candidate.jsonl) · [Replay](../results/sketch5-history-frontier-factorial-2026-11-17-v2/both/population-both-782117107-black/game/replay.json)
- In the combined bot's win as Black on seed 782117105, frozen v5 had 126 current boards. White had seen a black bishop on c5 three plies earlier. Its final guard switched the king move from g3 to g1. That exposed the king on 27/32 search roots; the least-exposed legal move was unsafe on nine. The bishop on c5 covered g1 in the actual position. This is also an example of a completed guard selecting a risky move. [Opponent decision trace](../results/sketch5-history-frontier-factorial-2026-11-17-v2/both/population-both-782117105-black/game/opponent.jsonl) · [Replay](../results/sketch5-history-frontier-factorial-2026-11-17-v2/both/population-both-782117105-black/game/replay.json)

Keep v5 as the checkpoint. A targeted next evaluation would replay the same difficult private histories with an equal compute budget, first measuring whether missing lines can be reconstructed and whether the search recognizes immediate danger among the represented lines. Reserve fresh games for a change that improves one of those measurements.

[Full independent review, seed-paired intervals, and private final positions](../results/sketch5-history-frontier-factorial-2026-11-17-v2/independent-review.json) · [Game-by-game scores](../results/sketch5-history-frontier-factorial-2026-11-17-v2/attempts.jsonl)

[Full-board material and Stockfish trajectories for these 96 games](history-frontier-true-board-2026-11-17.md)
