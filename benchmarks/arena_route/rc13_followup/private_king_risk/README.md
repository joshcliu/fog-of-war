# Can a remembered sliding piece tell us when RC13 underestimated a king threat?

RC13 already recalculates each move's expected value by replacing the sampled immediate king-loss probability with the probability over the scanned belief. We tested whether the mover's private memory of a recently seen, now invisible queen, rook or bishop on a possible attacking line improves that probability. A baseline was given the native risk and whether the move was a king move. The expanded model also received the remembered-line indicator. Each model used identical moves. Later observations and the true board were unavailable to the predictors. The course referee supplied the terminal label after the move.

Of 800 archived games, 799 aligned with the saved private inputs, actions and clocks. A3-006-White versus v8 has an incomplete action trace. Training used both colors of 60 A3–v10 seed pairs. The remaining 40 A3–v10 pairs and all RC12 panels had disjoint seeds. Positive figures below mean that the extra feature improved log loss, expressed per 1,000 eligible decisions.

| Held-out panel | Decisions | Flagged moves | Immediate losses on flagged moves | Improvement per 1,000, paired 95% interval |
| --- | ---: | ---: | ---: | --- |
| RC13 settings vs v10 | 3,815 | 63 | 0 | +0.019 [−0.054, +0.112] |
| RC12 vs v10 | 9,486 | 124 | 4 | +0.068 [−0.183, +0.421] |
| RC12 vs v9 | 4,214 | 42 | 2 | −0.017 [−0.150, +0.098] |

The fitted feature missed both v10 uncertainty gates and the preregistered transfer gate. The visible geometry identified very few immediate losses. This supplies no basis to make RC13 avoid these moves. A separate prospective trial continues to play both the submitted decision and a lower-risk action from the same live state against frozen v10 and grade terminal points. The archive question asks only whether private memory improved prediction for the action actually played.

[Protocol](protocol.json) · [Private export](export.py) · [Scorer](grade.py) · [All panel results](../../../../results/arena-route/rc13-private-king-risk-20261130-v1/decision.json)
