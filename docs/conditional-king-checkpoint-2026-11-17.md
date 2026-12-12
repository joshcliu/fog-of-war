# Fogitos King Posterior RC1

This playable Linux checkpoint starts from frozen Fogitos v5. When multiple hidden king locations survive in the search roots, it estimates their probability from the player's private observation history. It divides each location's probability evenly among the sampled boards that place the king there. A rare plausible castled position can therefore get more influence than a dozen nearly identical uncastled positions. The solver multiplies its existing perspective-regret weights by these mean-one world weights. The experiment retains the original root sample, action set, final king-safety check and game clock.

## What was learned

The softmax model fitted 9,141 ambiguous supported decisions from 265 historical games. The training and test sets use different opponent implementations. Twenty-two training games with overlapping game families were excluded. The test spans 72 games against Adaptive, Misty Idle and Tactical Frontier, grouped into 34 families for uncertainty estimates. The bot had search roots on 3,039 of 3,090 decisions. The true square lay outside the sampled roots on 317 eligible turns. Every one counts in the scores. A posterior over existing roots can only redistribute their mass.

| Hidden king location estimator | Mean per-game Brier, lower is better |
|---|---:|
| Board frequencies | 0.5728 |
| Earlier 64-square movement tracker | 0.6155 |
| Earlier tracker restricted to sampled squares | 0.5861 |
| Equal geometric blend of tracker and frequencies | 0.5625 |
| Learned posterior | **0.4609** |

The paired reduction versus board frequencies was 0.1119, with a 95% family bootstrap interval of 0.0767 to 0.1484. The gains by opponent were 0.1582 against Adaptive, 0.0953 against Misty Idle and 0.0822 against Tactical Frontier. On the 575 positions where the bot had all retained boards and multiple possible king locations, Brier fell from 0.5050 to 0.3462. For adjacency threats to our king the raw score was 0.00128 and the learned score was 0.00144. The existing danger guard therefore continues to see the original boards and weights. The full 64-square tracker had the best log loss, consistent with its ability to put mass outside the sampled squares.

In one held-out game White castled on ply 13. The sampled boards put 4.2% on the actual square g1, and the posterior put 72.4% there. Fogitos eventually lost this game as Black. In a different game at ply 49 the actual king was on f2. The posterior cut its probability from 75% to 18.6% and put 81.4% on g1. That game ended in a draw. These are archived examples of changes in location estimates. Their results precede the new playing policy. [Correct castling inference](../results/sketch5-threat-reply-2026-11-16-rc1/threat/threat-population-frontier-389712107-black/game/replay.json) · [Incorrect castling inference](../results/sketch5-threat-reply-2026-11-16-rc1/threat/threat-population-frontier-389712111-black/game/replay.json)

A separate check fed the production adapter all 72 private transcripts, matched its aggregated root weights against all 3,039 sealed predictions and independently rescored them against the referee replay. It applied nonuniform weights at 2,556 decisions. This exercise checked both a plain solver pass and repeated multiplication by the same safety-gadget weights. [Predictive study](../results/sketch5-conditional-king-2026-11-17-v1/review.json) · [Frozen model](../results/sketch5-conditional-king-2026-11-17-v1/model.json)

The benefit was concentrated on positions where the enemy king occupied a castling destination (1,095 turns, mean Brier improvement 0.332). In the 317 decisions where its actual square was absent, sharpening the forecast made Brier worse by 0.126. Sixteen of these turns covered the entire retained set, so the retained belief was definitely missing the true king square. The other 301 used a subset, which leaves both ordinary sampling error and earlier loss of the true board possible. Of the 51 decisions without search roots, 49 used an emergency move with an empty current belief and two used the opening book with a positive belief. [Breakdown by phase, location and support](../results/sketch5-conditional-king-2026-11-17-v1/secondary-localization-strata.json)

One draw shows the practical limit. White's king stayed on h4 while all 13 consecutive Black search samples from plies 155 through 179 missed that square. At ply 179 the bot retained 262,144 boards and searched 32. No reweighting of those 32 could put probability on h4. The referee position was used only to diagnose the miss afterward. [Misty Idle replay and private observations](../results/sketch5-public-shortlist-origins-2026-11-14-v1/population-misty-idle-2199132201-black/game/replay.json)

An exploratory check projected the historical move on each sampled board and scored the forecast against the actual position after the move. For attacking the enemy king, mean Brier improved from 0.02146 to 0.01760 (paired 95% interval for the reduction 0.00191–0.00597). For exposing our own king, Brier was 0.01338 with raw counts and 0.01343 with the posterior. Attacking a king on the next board does not establish a forced capture. [Action-level forecast scores](../results/sketch5-conditional-king-2026-11-17-v1/secondary-tactical-forecast.json)

## Playing checkpoint

The standalone archive is [Fogitos King Posterior RC1](../dist/fogitos-king-posterior-rc1.zip), SHA-256 `b672c9df6c5ec319dc3a3f408de5b11b777879b032dedc321451bdaa1945f21d`. Its [128-game protocol](../benchmarks/plans/sketch5-king-posterior-games-2026-11-17-rc1.json) includes eight short-clock safety games, then 24 games each against v5, Auxiliary Recovery and Misty Opening. Another 48 games give v5 the same two historical opponents on the same seeds and colors. All normal games use 180+2. The host can run up to 32 four-logical-CPU lanes.

The checkpoint qualifies for fresh confirmation with clean audits, verified nonuniform solver use in at least four normal games, 15/24 against v5, 12/24 against each historical opponent and aggregate historical-opponent points at least level with v5. Future promotion also requires independent evidence. The ZIP is a research checkpoint.

The 128-game comparison finished with zero forfeits. King Posterior scored **12/24 against v5**, 11.5/24 against Auxiliary Recovery and 8.5/24 against Misty Opening. On matched historical opponents, v5 scored 11/24 and 12/24. The solver used the learned weights in 69 of the 72 normal candidate games. The checkpoint missed its strength gate. A successor changes which physical worlds reach the solver. [Independent game review](../results/sketch5-king-posterior-games-2026-11-17-rc1/independent-game-review.json) · [King Support experiment](king-support-and-whole-board-weights-2026-11-17.md)

## Choosing the 32 boards from a wider pool

The earlier King Balanced Roots checkpoint had access to a broader native census. I used the two archived census cohorts to test the combination. Six games shared an opening family with the posterior's training set and were excluded. The comparison covered 2,858 private decisions from 66 games and 32 independent seed/opening groups. Fourteen decisions lacked an eligible census or root sample. The broad census had been recorded after the move, so this experiment isolates the information available. Live selection would need to pay for the lookup before search.

The proposed sampler uses the frozen probabilities from up to 1,000 retained boards. If all represented king squares fit in 32 slots, each gets at least one actual board. Remaining slots are divided in proportion to the model, up to the number of available boards in each group. When more than 32 locations are possible, systematic random sampling can include any of them. Each selected group gets its share of the broad posterior divided across its actual representatives. Reapplying the model to frequencies after sampling would count the sampling preference twice.

| Using the same 32 search slots | Probability of including the true king square | King-location Brier |
|---|---:|---:|
| Logged search boards, current posterior | 91.16% | 0.4744 |
| Broader census, earlier count-based stratification | 92.94% | 0.5727 |
| Broader census, posterior-guided representatives | **98.36%** | **0.4325** |
| All available census locations, diagnostic upper bound on coverage | 98.45% | 0.4325 |

These are per-game means, integrating every sampling offset. Among the 245 turns where the logged roots missed the real king square, the expected recovery rate was 85.9%. Brier improved over the current posterior by 0.0418 (paired 95% interval 0.0243–0.0626). Both archival cohorts improved. The old study data had already been inspected, so a separate Linux test measures pre-search cost and integrity on new histories. One Mac engineering fixture rebuilt 859 boards with 12 king locations. Three samples preserved distinct indices, deterministic replay and the group probabilities. [Study design](../benchmarks/king_support/design.json) · [Sealed forecasts and cohort scores](../results/local-king-support-proposal-2026-11-17-v1/review.json) · [Linux qualification protocol](../benchmarks/plans/sketch5-king-support-presearch-2026-11-17-v1.json)
