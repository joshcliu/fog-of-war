# Fogitos v7 material deficits in arena play

The arena listed 180 completed Fogitos v7 games at the November 22 snapshot. The saved leaderboard put Fogitos 20th. Its complete eligible subset was 78 games against 16 other top-20 teams. Rankings are those at collection and opponents keep the versions that actually played. Across those 78 games Fogitos won 25, drew eight and lost 45. Seventy finished by king exposure and eight by repetition. All 78 replays were reconstructed under the course referee. The accepted moves, board diagrams, final outcomes and reasons matched the public records. [Index and eligible IDs](../results/arena-v7-material-2026-11-22/roster.json) · [Leaderboard snapshot](../results/arena-v7-material-2026-11-22/leaderboard.json) · [Replay hashes](../results/arena-v7-material-2026-11-22/manifest.json)

## How often a game was lost

Material is measured from Fogitos's seat on the true board, with pawns worth 1, knights and bishops 3, rooks 5 and queens 9. A sustained deficit starts when the net balance falls to the threshold and stays at or below it on every ply through our next two completed moves. Recognition must occur while play is still live. Count each game once per threshold. A game ending before persistence can be observed does not qualify for that episode. The thresholds are nested. [Analysis](../benchmarks/arena_v7_material/analyze.py) · [All thresholds, outcomes and durations](../results/arena-v7-material-2026-11-22/summary.json)

| Condition | Games | Wins | Draws | Losses | Loss rate |
|---|---:|---:|---:|---:|---:|
| Down at least 3 at any live ply | 72 | 21 | 8 | 43 | 59.7% |
| Touched −3 but never sustained it | 31 | 18 | 7 | 6 | 19.4% |
| Sustained −3 or worse | 41 | 3 | 1 | 37 | 90.2% |
| Sustained −5 or worse | 34 | 2 | 0 | 32 | 94.1% |
| Sustained −9 or worse | 20 | 0 | 0 | 20 | 100% |
| Never sustained −3 | 37 | 22 | 7 | 8 | 21.6% |

A sustained three-point deficit appeared in 37 of the 45 losses (82.2%). Its median recognition point was 22 plies before the game ended. Even among the 33 threshold games that continued for at least ten further plies, 30 were losses. Six of the 41 reached material equality or better later, including four eventual losses. The observed rates describe this opponent field and may reflect other things that were already going wrong. The full board is an analysis tool; the live bot has private observations.

We also tagged non-pawn losses relative to the balance *before the exchange*. We grouped consecutive captures on the same square, required a net drop of at least three that included losing a non-pawn piece, and allowed two more Fogitos moves for compensation anywhere. For the games whose first such exchange left us level or ahead when confirmed, Fogitos won eight of ten. If its first such exchange left us down at least three, it lost 29 of 31 (one win, one draw). Four other games' first such exchanges left a gap of one or two. This definition approximates tactical exchange sequences and can split combinations involving intermediate captures elsewhere. [Per-game trajectories and exchanges](../results/arena-v7-material-2026-11-22/trajectories.json)

## Two replays

Against duck, Fogitos entered 33.Qf7 down a pawn. The sequence …Qxf7, Rxf7, …Kxf7 put it down six. It never reached equality again and lost 22 plies after the deficit was confirmed. Against In Pawn Sight, White's 24.Qxh6 drew …Bxh6. Moving the bishop off g7 opened the g-file from the white rook on g3 to the black king on g8. Fogitos won on that move with a twelve-point material deficit. It had sustained a four-point deficit earlier in the game. [duck replay](https://www.mit.edu/~6.7980/fow/?tab=arena&game=fcjs0bw8) · [In Pawn Sight replay](https://www.mit.edu/~6.7980/fow/?tab=arena&game=nuv7pdtu)


## What happened when v7 was ahead?

Applying the same two-own-move rule to leads, v7 finished 19W/2D/3L in the 24 games where it sustained a lead of at least three, 16W/1D/1L in the 18 where it sustained five, and 8W in eight where it sustained nine. Only one game reached both a sustained three-point lead and a sustained three-point deficit. Grouping by the first sustained imbalance, Fogitos went 19W/2D/3L after leading first, 3W/1D/36L after trailing first, and 3W/5D/6L without either event. These figures describe reached arena positions, including differences between opponents. A prospective search test would give extra expansion to plausible moves that can win a piece, verify the opponent's defenses and recaptures under fog, and measure whether that search improves terminal points on fresh games. [Counts](../results/arena-v7-material-2026-11-22/material-leads.json)
