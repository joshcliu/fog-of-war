# Which games did the king-safety change save?

S1 passed the selected tactical fixtures by repairing seven immediate decisions while spoiling one. The separate, complete 144-game field screen missed its advancement rule. Each engine played the same 12 seeds in both colors against each submitted opponent. The table shows game points for each 24-game arm, with outright wins in parentheses. Intervals measure the paired change in points per game.

| Opponent | S1 | Matched RC13 | S1 minus RC13, 95% interval |
| --- | ---: | ---: | ---: |
| v10-RC19 | 11.5 (10) | 14 (11) | −10.4 pp [−35.4, +14.6] |
| v9-RC3 | 14.5 (13) | 16 (15) | −6.3 pp [−33.3, +22.9] |
| v8-RC2 | 16 (14) | 20 (19) | −16.7 pp [−39.6, +6.3] |

Both sides completed every game without forfeiting. S1 needed 16 points against v10 and a positive advantage there. The paired intervals remain wide. [Protocol](protocol.json) · [Original scores, full replays and traces](../../../../results/arena-route/rc14-self-risk-field-20261130-v2/completed-screen.tgz)

The replay audit reconstructed both views at every ply and aligned each player's own move and clock with its trace. Against v10, S1's new risk rule fired 51 times, including 18 times when the stock underestimate trigger was false. On six decisions its actual move avoided a king loss the pre-guard move would have allowed. On one it introduced an immediate loss. The six successful escapes came in **four games, all subsequently lost**. At the first escape in each game, S1 was down 17, 5, 5 or 10 material points and lost 7, 7, 3 or 5 plies later. Against v9, seven escapes occurred across three eventual losses. Against v8, one escape occurred in one loss. This grades only the immediate unplayed move on the actual board. The two full-game arms are the evidence for strength. [Every triggered move and private replay hashes](../../../../results/arena-route/rc14-self-risk-field-20261130-v2/trigger-audit.json) · [First rescues](../../../../results/arena-route/rc14-self-risk-field-20261130-v2/first-avoided-loss.json)

The four v10 losses first sustained a three-point deficit under different circumstances. One opponent promoted an unseen c-pawn on ply 85, one took our queen with a hidden knight on ply 92, one took our rook with its king on ply 135, and one took a knight with a queen on ply 31. A separate private exchange detector looked for a known even trade of one of our last two nonpawn pieces while already behind. Across all 144 games, zero first offers had a defender visible along a clear line. Six v10 nonwins included a nominal trade offer, but visible evidence could not identify the recapture. The threshold for testing a rule to avoid such trades failed. [Material sequences](../../../../results/arena-route/rc14-self-risk-field-20261130-v2/first-persistent-material-loss-v10.json) · [Exchange definition](exchange-protocol.json) · [Field counts](../../../../results/arena-route/rc14-self-risk-field-20261130-v2/early-trades.json)
