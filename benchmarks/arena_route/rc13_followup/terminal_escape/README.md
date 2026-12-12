# How many last-turn king losses were already forced?

We replayed every last-turn king loss in the A3 and RC12 field archives. Using the course referee, we enumerated every legal alternative to the played move. For each immediately safe alternative we asked whether every opponent move allowed at least one own response that avoided immediate defeat. Both sides had full board information for this post-game test. All game-specific repetition counts and draw rules remained in force. [Protocol](protocol.json) · [Grader](audit.py)

| Archive and opponent | King losses | With an immediate escape | Forced despite an immediate escape | Exactly one move survives the next exchange | Several moves survive |
|---|---:|---:|---:|---:|---:|
| A3 vs v10 | 51 | 42 | 3 | 1 | 38 |
| A3 vs v9 | 32 | 28 | 4 | 2 | 22 |
| A3 vs v8 | 20 | 17 | 1 | 2 | 14 |
| RC12 vs v10 | 60 | 52 | 1 | 7 | 44 |
| RC12 vs v9 | 30 | 26 | 1 | 3 | 22 |
| RC12 vs v8 | 14 | 12 | 0 | 2 | 10 |

In 39 of 42 immediately escapable A3 losses against v10, a move could keep the game alive through the next exchange even against a fully informed opponent. On RC12 it was 51 of 52. The actual defender must choose from its private information, and survival only buys the next decision. In the separate prospective private king-risk study, the first three interventions lost on both continuations. These measurements answer different questions. The prospective test uses its own fresh positions and continues to terminal results. A3 game counts above follow the archived replay files. Its published strength score follows first completions. [Per-move proving replies and defenses](../../../../results/arena-route/rc13-terminal-escape-horizon-20261130-v1/referee-witnesses.json.gz)

A3-000-White shows why the distinction matters. On White move 54, Kh2–g3 walked onto the Black rook's third rank. Every other legal choice, 18 of 19 in total, had a defense against every next Black move on the true board. White had 68.66 s and 185 compatible boards. Its full private scan estimated a 7.26% immediate king loss on Kg3 and zero on at least one other legal option. Seeing other legal choices survive in hindsight does not identify which one would earn more game points. Across A3's 42 immediately escapable v10 cases, the median number of moves that survived the next exchange was four. In 24 of the 42 at least half the legal menu survived. [Private decision and group measurements](../../../../results/arena-route/rc13-terminal-escape-horizon-20261130-v1/private-example.json)
