# Hidden recaptures and search weights in Fogitos

Fogitos Deadline + Reserve RC1 sometimes captures a less valuable piece while a hidden defender can take back. We tested two explanations. First, can we predict the defender’s reply better where our search has no reply strategy? Second, does our own search give too little weight to some of the boards it already represents?

## What the defender can see

A defender can see the piece that just captured its own material. We trained a small logistic model to predict a recapture when one is legal. Each example uses the defender’s observation after the capture. The simple model sees the value of the offered piece, the cheapest recapturer and the number of recapturers. The richer model also examines up to four captures on the same square using visible pieces and considers an alternative capture elsewhere. On held-out public games, its Brier score improved from 0.2018 to 0.1973, where lower is better. Training covered 2,123 opportunities in 788 games. Testing covered 701 in 259 games, with openings kept separate. [Design](../benchmarks/plans/local-rc1-recapture-2026-11-19-v1.json) · [Held-out public scores](../results/local-rc1-recapture-2026-11-19-v1/public-holdout.json)

We then rebuilt 70 actual RC1 capture decisions from 48 private game histories, with the model fixed before grading. Each capture offered a piece worth at least two points more than the victim. The reconstruction matched the compatible-board count on every turn and reproduced the historical choice on 57 of 70 selected turns. We evaluated the move that RC1 actually played in all 70. When the search supplied a defending strategy, we used it. Where it lacked one, we compared a uniformly random legal reply with the learned prediction. Each game has equal weight within its panel. [Frozen inputs and protocol](../benchmarks/plans/sketch5-rc1-recapture-2026-11-19-v1.json) · [Sealed forecasts](../results/local-rc1-recapture-2026-11-19-v1/sealed-predictions.json)

| Opponent | Captures reviewed | Actual recaptures | Brier with uniform reply | Brier with learned reply | Paired 95% interval for difference |
| --- | ---: | ---: | ---: | ---: | ---: |
| Submitted v5 | 34 | 9 | 0.1431 | 0.1039 | −0.1286 to +0.0027 |
| Historical opponents | 36 | 10 | 0.1299 | 0.1318 | −0.0123 to +0.0180 |

The learned reply missed the criterion on both panels. Its improvement against submitted v5 was uncertain and it slightly worsened the historical score. [Independent forecast review](../results/local-rc1-recapture-2026-11-19-v1/summary.json)

## What happened in play

In all 19 actual recaptures, RC1 had been unable to see the taker on its square before committing. Some compatible boards and some search histories permitted a recapture in all 19. Eighteen had positive final search weight on that possibility. Among the 19, the portion of probability contributed by known opponent policies alone exceeded 50% eight times. The reconstructed search can represent the right tactical possibility even when it assigns little weight to it.

Fourteen of the 19 recaptured pieces led to a material gain for RC1 once play stopped exchanging pieces on that square. Five left RC1 behind relative to before the first capture, four by two points and one by three. These are capture decisions, including overlapping sequences from the same game. For example, Black’s rook capture on e4 in game 1798595018 drew d3xe4, but Black’s knight then took on e4 and Black emerged a pawn ahead. [All actual exchange sequences](../results/local-rc1-recapture-2026-11-19-v1/consequences.json)

In game 1798733007 against Adaptive, Black played 18…Rxe2 and White’s previously hidden king took the rook from e3. The exchange cost Black two material points and Black later lost. An independent Python rules implementation replayed Black’s private history from the opening and verified that **34 of 40 compatible boards** allowed a recapture. The rebuilt search also chose …Rxe2. Its 50 current root histories included 34 distinct defending views where a recapture was possible. Every one received exactly zero final weight, while other roots had positive weight. The original timed search used 68 roots. The zero weights are from the reconstruction, so they do not establish the cause of the original decision. [Original replay](../results/sketch5-rc1-historical-replication-2026-11-19-v1/match/adaptive-1798733007-black-reserve/replay.json.gz) · [Rebuilt search](../results/sketch5-rc1-recapture-2026-11-19-v1/decisions/adaptive-1798733007-black-reserve/sealed.json) · [Independent board counts](../results/local-rc1-recapture-2026-11-19-v1/independent-prefixes.json)

## Pricing represented boards in full games

The candidate assigns 75% of the current information set’s weight according to RC1’s solver and distributes 25% equally over distinct represented boards. Histories reaching the same board share that board’s allocation. This applies during our player’s regret updates. The total weight of the information set and weights on other branches are preserved. The method cannot recover a board absent from the search. In particular it cannot repair belief exhaustion. The mixture was fixed before any of the new games. [Playing implementation](../benchmarks/rc1_board_mass/weights.inc) · [Match protocol](../benchmarks/plans/sketch5-rc1-board-mass-2026-11-19-v1.json)

On Sketch5 the native arithmetic checks, fixed-work parity with the feature off, interruption and resumption checks, and four short safety games passed. The full test uses 24 games against submitted v5 and 24 against Deadline + Reserve RC1 at 180+2 on fresh, color-swapped seeds. Advancement requires 15 points in each panel and zero forfeits by either player. [Qualification](../results/sketch5-rc1-board-mass-2026-11-19-v1/qualification.json)

### Full-game result

| Opponent | W–D–L | Points | Points in games decided on the board | Candidate / opponent forfeits | Paired 95% score interval |
| --- | ---: | ---: | ---: | ---: | ---: |
| Submitted Fogitos v5 | 13–1–10 | 13.5/24 | 9.5/20 | 0 / 4 | 37.5–75.0% |
| Deadline + Reserve RC1 | 9–2–13 | 10/24 | 10/24 | 0 / 0 | 25.0–58.3% |

The candidate assigned positive final weight to previously zero-weight histories on 2,180 of 2,331 searched turns. It moved an average of 18.8% of the total current weight per turn. Submitted v5 exhausted its belief twice and flagged twice. RC1 and the candidate finished every game in their direct comparison. The candidate missed the 15/24 requirement in both panels. Deadline + Reserve RC1 remains the reliability checkpoint. [Independent 52-game audit](../results/local-rc1-board-mass-review-2026-11-19-v1/summary.json) · [Full game records](../results/local-rc1-board-mass-review-2026-11-19-v1/games.json)

In the RC1 matchup, the candidate made 27 early captures with a substantially more valuable piece. Four were immediately recaptured and three ended in a net material loss at that square. RC1 made 35 such captures, was recaptured 11 times and lost material six times. Those rates come from the positions each side reached in play. In one loss the candidate still played 20…Rxc6 to take a pawn and lost its rook to the unseen White rook on c1. In a win, RC1 gave up six points of material across four captures on d6. A fixed 25% allocation touched almost every search and yielded no measured gain against the direct parent. [Recorded exchanges](../results/local-rc1-board-mass-review-2026-11-19-v1/exchanges.json) · [Candidate loss](../results/sketch5-rc1-board-mass-2026-11-19-v1/match/reserve-1867314206-black/replay.json.gz) · [Candidate win](../results/sketch5-rc1-board-mass-2026-11-19-v1/match/reserve-1867314211-black/replay.json.gz)
