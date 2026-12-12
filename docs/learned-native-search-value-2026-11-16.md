# Learning what a position is worth inside Fogitos search

The archived 376 Sketch5 continuations compared two uses of the same four simulated opponent replies per candidate move. Spreading them across four compatible boards gained 9.5 points against Fogitos over 74 scored choices and lost 0.5 points against Misty Resolve. Native search scored 44 and 39.5 points respectively. The four-board planner scored 41 and 33. In the fresh 752 continuations the wider planner gained 4.5 and 6 points over the one-board planner, with both paired intervals including zero. Native still led against each defender. The experiment changed the first decision of a continuation. Some strategies proposed the same move and shared its actual result. [First sealed results](../results/sketch5-observation-planner-returns-2026-11-15-v1/review.json) · [Fresh comparisons](contingent-policy-and-crossed-game-returns-2026-11-16.md)

## Playing checkpoint

An additional 208 terminal continuations tested two moves on 13 pairs of different hidden histories that gave the player identical private inputs. The diagnostic selected a move using one seed and scored it on the other, then swapped seeds. Giving it separate estimates per hidden history yielded 27.25/52 against Fogitos and 29.25/52 against Resolve. Pooling the histories yielded 32/52 and 30/52. The paired difference was −5.29 percentage points (95% opening-family bootstrap interval −10.10 to −0.96). A chooser with one noisy replicate per action and hidden history can overfit. The experiment measures this particular estimator; a player that knew the exact values could always ignore the extra information. All 13,951 plies and 416 player exits passed independent replay audit. [Audit and paired scores](../results/sketch5-native-hidden-history-twins-2026-11-16-v1/independent-review.json)

Fogitos Learned Search Value RC1 preserves the frozen v5 private belief and native equilibrium search. At each ordinary Stockfish-scored child, a learned correction estimates how tactics, king mobility, piece placement, protection and control of squares relate to winning a Fog of War game. Training uses moves played and terminal game scores. During a match the model receives only the hypothetical complete board already being evaluated inside search. The solver combines those leaf scores over the player's information sets. Direct terminal scores, fog-only moves lacking a Stockfish score, root/gadget reference evaluation and the emergency policy follow the release paths. An empty belief therefore still needs its own solution.

The frozen model is an antisymmetric ridge regression. Each game has equal total training weight. The release score gets half the fitted correction, bounded to the native value range. A C++ implementation scores one batch of children per Python call. The package records the number of scored and changed leaves per turn. [Fit protocol](../benchmarks/leaf_learning/protocol.json) · [Value computation](../benchmarks/leaf_learning/world_value.cpp) · [Search integration](../benchmarks/leaf_learning/package.py)

## What is measured

The fit used 3,075 scored positions from 305 games. Two of the 307 training games ended without a qualifying sample. The held-out panel comprises 827 positions in 82 games from 65 openings. Seeds, opening sequences and replay hashes are disjoint between fit and evaluation. These are development games used for other questions earlier in the project.

| Prediction of final score | Held-out game-weighted Brier loss |
|---|---:|
| Frozen Stockfish leaf | 0.15285 |
| Stockfish with learned scalar recalibration | 0.14817 |
| Learned board-dependent correction | 0.14464 |

The improvement over scalar recalibration was 0.00354, with a 95% opening-family bootstrap interval of 0.00069 to 0.00651. This measures final outcome prediction for moves that were actually played. It cannot establish which alternative move would have won. [Held-out errors, exclusions and model hashes](../results/local-learned-search-value-2026-11-16-v1/review.json)

An integration probe exercised the changed evaluator from the assembled archive. It changed the top-scored immediate move at 22 of 82 real positions while preserving the scored move menu and cache behavior. Successor features matched independent board application on 124 moves, including castling, en passant and promotion; swapping colors reversed their sign. The probe used a native Mac build of the evaluator library. [Live module comparison](../results/local-learned-search-value-2026-11-16-v1/integration.json)

We also applied the sealed weights to 1,536 offline training draws from 24 previously constructed private positions. Each draw reproduced the player's observation and available moves. In 23 positions every draw supplied a common Stockfish-scored menu. On eight of those, the two evaluators preferred different moves after averaging over worlds. At ply 53 of origin 006, eight hidden configurations produced six different favorite moves under Stockfish. Averaging scores favored b6–c7, while the learned scores favored b6–d8. This is an illustration of how the model changes a decision. The native solver can still choose a different move after expansion. [Hidden-world comparison](../results/local-learned-search-value-2026-11-16-v1/hidden-worlds.json)

The playing test uses a frozen Linux release control in both colors against auxiliary recovery and Misty Opening. The preregistered 8 short-clock safety games precede 96 normal-clock games with 180+2 clocks. Each arm plays 24 against each opponent on matched seeds. To advance the challenger must score at least 15/24 against both opponents, exceed the release against both, and have clean execution. [Match protocol](../benchmarks/plans/sketch5-learned-search-value-2026-11-16-v1.json)

At 18:59 UTC all eight safety games had finished without failures. The challenger scored 1/2 against auxiliary recovery and 2/2 against Misty Opening. The release scored 2/2 and 0/2 respectively. Sketch5 then opened the 96-game normal-clock comparison. The safety scores are too small and the clocks too short to select a submission.

## Completed Sketch5 playing test

All eight short-clock safety games and all 96 normal-clock games completed. The startup and per-game checks cover 104 results and 208 player launches. All were clean. Each normal-clock cell below covers 12 seeds with both colors. The two Fogitos versions faced the same opponents on the same seeds.

| Opponent | Frozen Fogitos v5 | Learned Search Value RC1 | Paired difference in point rate, 95% interval |
|---|---:|---:|---|
| Auxiliary Recovery | 13/24 | 12.5/24 | −2.1 percentage points [−31.3, +25.0] |
| Misty Opening | 14.5/24 | 16/24 | +6.3 percentage points [−10.4, +20.8] |

RC1 scored 26 wins, five draws and 17 losses. The release scored 23 wins, nine draws and 16 losses. RC1 missed the preregistered requirement to score at least 15 against each opponent and improve on the release against each. The experimental checkpoint is archived. [Independent result and startup audit](../results/sketch5-learned-search-value-2026-11-16-v1/independent-review.json) · [Linux playing package](../results/sketch5-learned-search-value-2026-11-16-v1/fogitos-learned-search-value-rc1.zip)

Across 2,108 challenger decisions, zero used an emergency fallback or had an empty belief. The evaluator revised over ten million child scores. For matched opening histories through the first differing decision, the median per-game iteration-rate ratio versus the release was 1.11 against Auxiliary Recovery (18 comparable games) and 1.26 against Misty Opening (24). Tree shape also affects iteration cost. These are measurements of the common prefixes.

In 15 of the 17 losses, the bot's own sampled boards included a possible immediate king capture after its final move. In eight losses, every legal move at that point exposed the king on the actual board. Ten losses and one of the 26 wins included a material deficit of at least five pawns sustained for eight consecutive half-moves. Among those ten losses the median onset was ply 45.5. The same condition occurred in nine of 16 release losses. Material and danger are retrospective outcomes and do not identify the best alternative. [Material trajectories](../results/sketch5-learned-search-value-2026-11-16-v1/material-trajectories.json)

In game 249116001 as White, all five sampled boards on move 19 contained a black rook on d6. One also contained the actual second rook on a5. White played 19.Nd5 and Black used the a5 rook to capture the knight. On move 20 all six sampled boards had a black rook on d5 and disagreed on the second rook. White played 20.b4. After 20...Rd1 21.Rxd1 Rxd1, White had one board left and faced an immediate king capture after every legal move. This game gives us an earlier decision to evaluate while multiple defensive plans are still possible. [Private search roots](../results/sketch5-learned-search-value-2026-11-16-v1/learned/learned-population-auxiliary-249116001-white/game/candidate.jsonl) · [Replay](../results/sketch5-learned-search-value-2026-11-16-v1/learned/learned-population-auxiliary-249116001-white/game/replay.json)

An independent follow-up trained neural evaluators on alternative moves tried from the same positions. Its paired-outcome model also missed the offline move-selection gate. [Counterfactual training study](counterfactual-native-search-value-2026-11-16.md)
