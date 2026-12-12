# Should a hidden attack on our king reduce the leaf value?

RC13 pays an attacking bonus for placing the opponent's king under an exclusively hidden attack. We tested the symmetric proposal on actual incoming attacks by running RC13’s Stockfish evaluator on the move that produced each position. For the candidate, the proposed change takes 30% of the remaining distance to a loss. Only the hypothetical board and the defender's visibility on that board would be needed for a live leaf. The actual board was used here to grade past play.

| Archive | Incoming hidden attacks | Distinct games | Next move lost king | Original squared error | With penalty |
|---|---:|---:|---:|---:|---:|
| RC13 settings vs v10 | 78 | 54 | 7 | 0.1078 | 0.1451 |
| RC13 settings vs v9 | 42 | 29 | 10 | 0.1141 | 0.1151 |
| RC13 settings vs v8 | 37 | 26 | 1 | 0.0828 | 0.1254 |
| RC12 vs v10 | 98 | 55 | 6 | 0.0848 | 0.0959 |
| RC12 vs v9 | 46 | 30 | 8 | 0.0759 | 0.0993 |
| RC12 vs v8 | 38 | 20 | 4 | 0.0803 | 0.1454 |

On RC13–v10 the original values predicted 0.307 eventual points on average. The proposed values predicted 0.215. Those games earned 0.380. Positions within a game share its total weight. The paired 95% interval for the **increase** in squared error was +0.0152 to +0.0603. The preset penalty worsened the point estimate on every panel and failed the gate for a playing experiment. These estimates concern game outcomes given the position. They do not measure what would happen after a change in move selection.

[Protocol](protocol.json) · [Per-opponent error, calibration and paired intervals](../../../../results/arena-route/rc13-incoming-attack-20261130-v1/decision.json) · [All graded leaves](../../../../results/arena-route/rc13-incoming-attack-20261130-v1/positions.jsonl.gz)
