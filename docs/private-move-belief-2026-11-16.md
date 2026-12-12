# Learning from successive sightings in Fog of War

The recurrent player carries a probability distribution over the opponent's piece on each square. On an opponent turn it considers possible moves, weights them using learned move frequencies and compatibility with the new observation, then propagates the change to the affected squares. An own bishop disappearing can identify an occupied square even if that square is now hidden. The representation is inexpensive enough for every move. Updating square marginals discards some correlations between pieces, paths and opposing castling rights. [Tracker](../research/private_move_filter.py) · [Frozen model and sources](../results/local-private-move-filter-2026-11-16-v1/seal.json)

## What private memory bought

Training used 72,445 plies from 768 opening families in the existing arena archive. On 96 separate families the tracker reduced mean hidden-square log loss from 0.764 to 0.586. Its improvement in predicting the immediate loss of our king was much smaller. Brier error went from 0.03424 to 0.03382 and the paired interval included zero. In the earlier bishop example the estimated probability of a white pawn on g6 rose from 0.5% to 92.4%. The estimated danger of Black's Kg8–f7 rose from 10.1% to 94.3%. [Offline scores](../results/local-private-move-filter-2026-11-16-v1/review.json) · [Position and probabilities](../results/local-private-move-filter-2026-11-16-v1/divergences.json)

In 384 complete local games we held the move sampling probabilities fixed and let each belief model change which moves received them. The opponent called survival/value estimates the payoff of a move conditional on the king surviving. The imitation opponent uses its learned move distribution. Each cell is out of 64.

| Player | Imitation | Survival/value |
| --- | ---: | ---: |
| Starting player | 58 | 17.5 |
| Re-ranked from the current view | 57 | 18 |
| Re-ranked from successive views | 57 | 19 |

The pooled paired 95% interval for recurrent minus starting was −4.69 to +5.08 percentage points. Against survival/value, the first decision where the recurrent and starting players diverged prevented five immediate losses and introduced one. All five immediate saves still ended in losses. A 74-ply external-protocol replay reproduced every move. [Game scores](../results/local-private-move-filter-2026-11-16-v1/game-review.json) · [Matched games](../results/local-private-move-filter-2026-11-16-v1/divergences.json)

A separate convolutional player learned a policy over the full move list alongside targets for threats to either king. It trained on 3,112 decisions. In 302 decisions from 48 held-out families, adding the recurrent beliefs improved expert-move log loss from 2.96 to 2.90. Top-three agreement moved from 43.65% to 43.56%, below the registered criterion. This comparison ended before match play. [Architecture](../research/spatial_belief_player.py) · [Evaluation and intervals](../results/local-spatial-belief-player-2026-11-16-v1/review.json)

## How valuable would knowing immediate danger be?

In 512 separate simulator games an oracle could identify every legal move that allowed immediate king capture on the actual board. With that bit it could either rank those moves last or assign them zero probability whenever there was a safe move. All other decisions still came from the player. The oracle requires information unavailable during real play. Each cell is out of 64.

| Information and decision rule | Imitation | Survival/value |
| --- | ---: | ---: |
| Starting player | 49 | 28.5 |
| Private recurrent player | 49 | 29 |
| Oracle ranks unsafe moves last | 54 | 32 |
| Oracle excludes unsafe moves | 63 | 43 |

The oracle that excluded unsafe moves gained 14 points against each opponent over the private player. Its pooled paired 95% interval was +14.45 to +29.69 percentage points. Even with perfect immediate danger information, ten games against survival/value ended with an unavoidable immediate king loss and 22 ended by repetition. [Oracle implementation and terminal audits](../benchmarks/plan_returns/exposure_oracle.py) · [Results](../results/local-king-exposure-oracle-2026-11-16-v1/review.json)

## What transfers to native search?

In 48 archived native games, the engine played 2,268 decisions. Fourteen of its 16 immediate king losses had a safe legal alternative on the actual board. Fifteen of the 16 occurred during ordinary search where the engine itself assigned the chosen move positive risk. On native turns with risk estimates for comparison, the recurrent model flagged 247 played moves at 25% risk or more and 12 actually exposed the king. Native flagged seven and four exposed the king. Requiring agreement and a credible alternative changed zero moves. [Audit with private proposals frozen before scoring](../results/local-native-exposure-evidence-2026-11-16-v1/review.json)

We then compared the outcomes of alternatives on the *same* sampled boards in 96 other archived native games. Across 4,145 turns, five substitutions met the criterion of saving at least two sampled worlds, introducing no newly losing world, and remaining competitive in the native search. One averted immediate loss on the actual board, below the registered threshold of three with at least one per engine. In game 115720008 as Black against Auxiliary Recovery, Kf8 instead of Kf6 escaped six threats across the sampled worlds but walked into a different one. Which hidden histories are plausible and what the player can do after each reply matter directly to that choice. [Decision rule](../benchmarks/plans/paired-exposure-worlds-2026-11-16-v1.json) · [All results](../results/local-paired-exposure-worlds-2026-11-16-v1/review.json) · [Worked positions](../results/local-paired-exposure-worlds-2026-11-16-v1/examples.json)

## Next architecture

Train the player's representation of its private history, its move policy and its estimate of the outcome after each move together. Start from the expert-trained player, then generate paired continuations with historical native opponents that reply to the student's own moves. Give it credit for reaching a better terminal outcome, including escapes that win much later and information-gathering moves whose value depends on the next sighting. The actor receives only observations and its own actions. Sample alternative continuations during training to teach the value of the moves it could have played. Evaluate the combined player, the same player with either training signal removed, and frozen Fogitos under identical clocks on fresh full games. Treat each held-out native opponent separately. This direction tests which decisions improve when representation and outcome learning interact.
