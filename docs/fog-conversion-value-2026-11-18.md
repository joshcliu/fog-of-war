# What is surviving a ten-point deficit worth?

We replayed 1,800 archived games from matches between top-20 teams and 96 Linux benchmark games. We counted the first nonterminal position where a side fell at least ten material points behind, using the referee board after play. A side could contribute once per game. In these samples the trailing side always had the next move. [Protocol](../benchmarks/leaf_learning/conversion_design.json) · [Counts and intervals](../results/local-fog-conversion-hazard-2026-11-18-v1/review.json)

| Games | Player-games reaching deficit | W–D–L for trailing side | Game points per opportunity | Mean material score rescaled to points |
|---|---:|---:|---:|---:|
| Public top-20 matchups | 1,063 | 40–31–992 | 5.22% | 1.16% |
| Linux benchmark | 51 | 2–7–42 | 10.78% | 1.16% |

Falling behind for a single half-move can describe a pending recapture. For example, in Linux game 131820405 Black, White took on c2, putting Black ten points down. Black immediately recaptured on c2, leaving just a one-point deficit, and ultimately won. Across the public sample, the trailing side scored only 4.5 points in the 464 cases where the deficit persisted for four more half-moves. That distinction uses future information and cannot serve as a live decision rule. The material-only mapping is on the same numerical scale as terminal value, but carries no empirical calibration guarantee. These games quantify the outcomes of the moves actually played. [Example replay](../results/sketch5-fast-material-games-2026-11-18-v1/memory/population-parent-131820405-black/game/replay.json)

We also fitted a model of whether a win, loss or draw occurs in the next eight half-moves, with a separate estimate of the eventual score if play continues. A direct outcome predictor used the same board features and depth-one Stockfish input. We trained on 1,377 public games with eligible frames. Entire openings were held out. Ten public games shared a Linux opening and were excluded from modeling. Fifteen positions fell outside the ordinary Stockfish child-evaluation path. Every input game passed replay checks. An independent pass verified all 20,624 forecast labels and recomputed every first crossing from the 182,969 nonterminal frames. [Collection and training code](../benchmarks/leaf_learning/conversion_fit.py) · [Independent audit](../results/local-fog-conversion-hazard-2026-11-18-v1/independent-audit.json)

| Held-out panel | Games with scored frames | Raw Stockfish squared error | Direct model | Two-stage model |
|---|---:|---:|---:|---:|
| Public validation | 215 | 0.15337 | 0.14507 | 0.14513 |
| Public test | 187 | 0.13881 | 0.13761 | 0.13705 |
| Linux transfer | 94 | 0.16056 | 0.14997 | 0.14996 |

The two-stage model missed its gate. It trailed the direct model on validation and both paired test intervals for the change in error included zero. On Linux, the difference was −0.000016 with a 95% opening-and-seed clustered interval from −0.001014 to +0.001076. This version stops at offline evaluation. The larger unresolved question is whether playing for a surviving position improves the choice between two legal moves on the same private history. [Frozen weights and results](../results/local-fog-conversion-hazard-2026-11-18-v1/review.json)
