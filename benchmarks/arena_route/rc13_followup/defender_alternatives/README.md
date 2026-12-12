# What if the opponent thinks we made a different hidden move?

Fresh RC13 search roots share our actual move history. When the opponent never saw one of those moves, it can reasonably believe that one of our pieces is somewhere else. We tested how often this matters for a direct attack on its king. The test covered own moves 11–60 across 800 archived games and 31,950 decisions.

For each decision we replayed the previous own move with one plausible alternative. We preserved the opponent's intervening move, its private observations and every legal action available to it. We looked for a plausible current move that attacks the king on the actual line, leaves it safe on the other line, and invites the same plausible reply in both. The frozen move table had to assign that reply at least 10%. The official referee independently verified all 82 qualifying combinations. An opportunity counted as missed only when the actual move at that turn did not also qualify. The referee board supplied the audit anchor. A live bot would have to discover the same opportunity from its own private evidence. [Protocol](protocol.json) · [Native enumeration](probe.cpp) · [Referee checks](study.py)

| Archived build and opponent | Games | Decisions | Decisions with an alternative hidden history | Draws and losses with a missed opportunity |
|---|---:|---:|---:|---:|
| A3 against v10 | 200 | 8,377 | 4,537 | 3 of 103 |
| A3 against v9 | 100 | 3,953 | 2,100 | 2 of 54 |
| A3 against v8 | 100 | 3,752 | 1,897 | 1 of 39 |
| RC12 against v10 | 200 | 8,417 | 4,596 | 2 of 123 |
| RC12 against v9 | 100 | 3,876 | 2,061 | 0 of 51 |
| RC12 against v8 | 100 | 3,575 | 1,830 | 1 of 25 |

In A3–v10 opening 002, Black actually played a8–b8, White replied f1–e2, and Black chose c5–c4. White could have seen the same sequence of private boards if Black's earlier move had been a5–b6. Playing b4–b3 at the final decision would then look the same to White on both lines. Its a2xb3 reply lost the king on the actual line and survived on the alternative. The private table assigned the reply 16.7%. This is a verified tactical possibility. Whether White would choose it in a played game remains unknown.

The A3 and RC12 opportunity counts missed the respective v10 gates of 20 and 15 nonwins. This rules out spending a field screen on this particular three-ply attack generator. The result leaves open longer hidden threats and material gains. Game outcomes in the table belong to archived replay files. The published A3 strength score uses the separate first-completion ledger. [Per-game witnesses and archive hashes](../../../../results/arena-route/rc13-defender-alternative-histories-20261130-v1/opportunities.json.gz)
