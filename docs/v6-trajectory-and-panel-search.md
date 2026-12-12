# Improving the decisions submitted V6 makes on ordinary turns

We trained a position evaluator on 13,606 live positions from 142 complete games across 95 openings. Two models saw the same hypothetical board features and the changes in each player's view across one move. The control fitted the eventual game result directly. The temporal-difference model used that result at the end and learned from subsequent position predictions along the way. We excluded 256 training games sharing an evaluation opening and two duplicate game histories. The training and test games all finished without forfeits. The test used a separate 100-game opening study across 52 openings. Lower squared error is better. [Training design](../benchmarks/v6_trajectory_value/design.md) · [Inputs and hashes](../results/local-v6-trajectory-value-2026-11-21-v1/inputs.json)

| Method | Held-out position error | Changed choices in 30 forks | Points across 120 continuation games selected by the method |
|---|---:|---:|---:|
| Native V6 choice | — | 0 | 54 |
| Material | .18370 | 2 | 57 |
| Directly fitted value | .19029 | 12 | 59 |
| Temporal-difference value | .18448 | 4 | 56 |

Each fork recorded four terminal futures for each of two alternatives. The 240 recorded branches are shared by the four comparisons. On White's seventh move in one fork, choosing Bc4 over Ng5 earned 4/4 versus 2/4. In the largest forecasted gain, the temporal model preferred Black's 14…Bd5 over …Bc4 by 14.5 percentage points. White played a3 against either move on every future. Black actually earned 2/4 after …Bd5 and 4/4 after …Bc4. The average gain over native was 1.67 percentage points, with a 95% opening-bootstrap interval of −3.33 to +6.67. The model missed the material benchmark, six-opening switch minimum, direct-model comparison and three-point gain threshold. This version closed before an independent playing test. The direct control's result on these same known development forks is exploratory. [Sealed predictions](../results/local-v6-trajectory-value-2026-11-21-v1/sealed-choices.json) · [Archived branches and scoring](../results/local-v6-trajectory-value-2026-11-21-v1/summary.json)

## A player that compares two independent V6 searches

The next playing candidate keeps one belief filter and reserve, then runs two separate 128-root searches with their own hidden-board samples, Stockfish processes and carried search trees. An agreed move is played immediately after both results arrive. If the trees recommend different moves, the player considers the common legal menu and chooses the move with the smallest worst estimated loss relative to either tree's preferred action utility. The primary-only control runs the same pair and follows the first tree. Both update from the move actually played. This keeps the comparison active across the whole game. Doubling the number of trees can duplicate work, especially when the belief is small. The first result will be a fixed-work local comparison. [Design and qualification rules](../benchmarks/v6_panel_search/design.md) · [Native implementation](../benchmarks/v6_panel_search/panels.hpp)

### Whole-game results

Across four opening seeds with colors reversed, consensus scored **3/8** against V6, all three points as White. The equally expensive primary-only control scored **1/8**, its sole point as Black. All 16 games finished on the board. Consensus needed 5/8 to advance. We closed this version after the local fixed-work test. Wall time per move was short at this work setting, so the experiment gives limited information about a full tournament-clock solver. [Registered test](../benchmarks/v6_panel_search/design.md) · [Outcomes](../results/local-v6-panel-consensus-2026-11-21-v1/summary.json)

Across 364 consensus decisions the searches disagreed 101 times. Consensus chose the first proposal 37 times, the second 44 times, and a move neither proposed 20 times. On turns with more than 256 compatible positions, the median fraction of distinct boards shared by the two root samples was 2.8% of their union. The median was 100% on smaller turns. On the third move of one game the two searches recommended Nc3 and d4 even though only one board was possible. The compromise was Nf3, and both playing variants eventually lost. Distinct sampled boards can explain only some disagreements. Splitting the refinement budget also leaves each tree with less work.

In all eight matched pairs the moves first diverged on the experimental seat's turn. With seed 2144918004 as White, choosing e4 over d4 led to a winning continuation where primary-only lost. With seed 2144918002 as Black, choosing …c5 on move 16 led to a loss where primary-only won. Later decisions could also change, so the point difference belongs to the whole policy. The independent review verified all 43 pins, replay hashes and committed moves. [All eight first divergences](../results/local-v6-panel-consensus-2026-11-21-v1/review.json)

