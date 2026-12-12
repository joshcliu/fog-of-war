# What a recapture tells Fogitos about a move

November 15, 2026 UTC. Three offline experiments examined whether Fogitos can select moves more reliably using immediate exchanges or outcomes of previous continuations. Each missed its advancement rule.

## Attacks and exchanges

We played out the proposed attack, a possible enemy capture of the piece that moved, and our possible countercapture. If two hidden boards produce identical private observations, Fogitos has to choose one countercapture it can safely play across both. This matters when a knight can take back a piece on one board but doing so exposes its own king on another. We credited material in pawn units, including promotions, and kept the attack only when its expected uncompensated material loss across the retained boards was no greater than the frozen move's. A complete-board replay was opened only after recording the private choices. The audit checks exchanges on the actual position. Our wider simulated branches have no access to repetitions before their root. [Registered method](../benchmarks/plans/local-recapture-reply-2026-11-15-v1.json) · [Rules fixtures](../results/local-recapture-reply-2026-11-15-v1/regressions.json)

| Archived games | Proposed attacks | Kept | Kept with extra actual exchange loss | New forced wins retained |
|---|---:|---:|---:|---:|
| 168 development | 66 | 19 | 0 of 31 | 5 of 10 |
| 139 validation | 43 | 14 | 0 of 15 | 2 of 2 |
| 141 validation | 38 | 18 | 0 of 17 | 4 of 4 |

In 28 development positions with both moves already played out twice against two defenders, the filter chose the attack seven times. Against frozen Fogitos this scored 33/56 versus 32.5/56 for the original move. The paired 95% interval on the difference was −8.9 to +11.6 percentage points. Against Misty Resolve it scored 34.5/56 versus 36/56, with interval −10.7 to +5.4. The original attack policy took every attack and scored 28/56 and 27.5/56 respectively. The filter missed its requirement to equal or exceed original play against both opponents. It took a median 9.3 ms and p99 19.7 ms on the archived proposals locally. [Recorded outcomes and gates](../results/local-recapture-reply-2026-11-15-v1/summary.json)

Two positions illustrate the trade. Fogitos correctly kept Qf3–f7. It forced a win on the actual board and scored 4/4 across the two defenders, while the original move scored 0.5/4. The same filter rejected Rf8–f1 in another position because it estimated an average 2.66 pawns of uncompensated loss across 32 boards. That rook move won all four branches. The original scored 1/4. These four branches per move describe individual positions. [Qf3–f7 origin replay](../results/sketch5-king-escape-2026-11-14-rc1/population-release-114210002-black/game/replay.json) · [Rf8–f1 origin replay](../results/sketch5-verified-escape-2026-11-14-rc2/population-release-114250007-white/game/replay.json) · [All 28 comparisons](../results/local-recapture-reply-2026-11-15-v1/development-branches.json)

## Ordinary moves

A separate rule inspected ordinary frozen moves. It needed at least three expected pawns of uncompensated material loss to trigger, then considered up to four alternatives close to the frozen evaluation with comparable king safety. An alternative had to save at least two expected pawns. The code allowed at most one change per game and 100 ms per eligible decision. Its compiled prefilter matched the reference on 5,292 actions. [Protocol](../benchmarks/plans/local-normal-move-recaptures-2026-11-15-v1.json) · [Build and fixture receipt](../results/local-normal-move-recaptures-2026-11-15-v1/build.json)

Out of 20,846 decisions across 448 archived games, seven changes qualified. They occurred in 2/168, 4/139 and 1/141 games. The registered minimum was four families per group and 16 overall. On the actual board four changes improved the exchange, two tied and one worsened it. The four improvements came from games Fogitos originally lost. The replacements were evaluated on the board and have no full-game results. Across examined decisions the local p99 cost was 6.05 ms. [All seven decisions](../results/local-normal-move-recaptures-2026-11-15-v1/actual.json) · [Screen result](../results/local-normal-move-recaptures-2026-11-15-v1/summary.json)

At ply 39 as Black, Fogitos played its rook from h8 to h1, and White immediately captured it from g1. Stopping at h3 preserved all five pawn units in the exchange test. In the opposite direction, at ply 85 of another game the alternative f4–f1 increased the actual uncompensated loss from eight to nine pawns. [Rook example](../results/sketch5-verified-escape-2026-11-14-rc2/population-release-114250008-white/game/replay.json) · [Worse alternative](../results/sketch5-slider-rays-origins-2026-11-14-rc1/population-misty-resolve-114720104-black/game/replay.json)

## Can a continuation predict the better move?

Using existing Linux terminal branches, we simulated one decision rule offline. Try the frozen move and its challenger once each against defender A. Switch only if the challenger scores more. Score that choice on a separate repeat against defender B. Swap the defenders and repeats and average the four directions within each origin. We retained one move pair per originating seed, chosen by a fixed hash without scores. All originating moves matched the recorded frozen action. A separate eight-family test ranked the moves on a different hidden board that produced the same acting player's private history, then scored the choice on the factual board. Both arms shared the same seed in each comparison and each evaluation used a different seed from selection. [Registered method and 84 input hashes](../benchmarks/plans/local-continuation-transfer-2026-11-15-v1.json)

| Panel | Families | Always frozen move | Always challenger | Let the continuation choose |
|---|---:|---:|---:|---:|
| Same position, different opponent and repeat | 66 | 47.0% | 47.3% | 49.8% |
| Different hidden board, opponent and repeat | 8 | 40.6% | 54.7% | 45.3% |

On the larger panel the estimated gain over the frozen move was 2.8 percentage points, with paired 95% interval −0.6 to +7.0. All four contributing archives had positive point estimates. On the hidden-board panel the estimate versus always playing the challenger was −9.4 points (−23.4 to +4.7). These are conditional outcomes on archived disagreements, and the continuation used to make the choice ran all the way to game end. The test measured whether a ranking transfers, without making a playing-speed or tournament-strength claim. It missed the registered requirement to beat both fixed choices on both panels. [Results, origin weights and intervals](../results/local-continuation-transfer-2026-11-15-v1/report.json)

## Next positional question

The next candidate is a scouting move chosen for whether its next observation changes Fogitos's best reply. For instance, seeing the enemy queen on one diagonal can make blocking that file urgent, while ruling it out can free a rook to attack. An earlier experiment selected moves that distinguish enemy king locations and found positive but uncertain game-point differences. The proposed test compares the value of being able to act differently after the observation. On matched hidden boards and opponent replies, compare a policy allowed to condition on the new information with a common-reply policy limited to moves legal in every relevant view. Hold the first move, time cost and simulation seeds fixed. Compare the resulting scouting policy with both the frozen move and the simpler information-gain policy on fresh positions. [Earlier king-information study](king-information-checkpoint-2026-11-14.md)
