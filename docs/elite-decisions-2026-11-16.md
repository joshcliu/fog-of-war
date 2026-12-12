# What can Fogitos learn from the top five?

We reserved 60 distinct games and opening families from the November 13 leaderboard snapshot. Each of the five teams contributed two positions for each combination of color and game phase. The positions were chosen by hash before looking at the move or game result. Both bots in every replay were in the snapshot's top 20. We excluded opening families used by the older public teacher model from the test. The available data includes each player's observations, public actions and clocks. The teams' search evaluations are unknown. [Selection and snapshot](../results/local-elite-precedents-2026-11-16-v1/selection.json) · [Collection protocol](../data/public-top20-2026-11-13-v3/plan.json)

## Retrieving an expert precedent

A searchable checkpoint contains 14,550 actual top-five moves from 1,478 other games across 1,310 opening families. For a new turn it finds the 64 closest independent families that played a currently legal move. The distance counts differences in our pieces, visible enemy pieces, field of view, recent enemy sightings and game phase. A control retrieves by phase alone. Our previously frozen neural imitation policy supplies a third comparison. [Protocol](../benchmarks/plans/local-elite-precedents-2026-11-16-v1.json) · [Checkpoint](../results/local-elite-precedents-2026-11-16-v1/library.npz)

| Public move prediction on 60 positions | Exact | Top three | Mean log loss, lower is better |
|---|---:|---:|---:|
| Private-history retrieval | 14 | 17 | 4.183 |
| Phase alone | 4 | 13 | 4.585 |
| Neural imitation | 17 | 26 | 2.682 |

Retrieval matched 9/20 early moves, 4/20 middle moves and 1/20 late moves. Its log-loss improvement over phase alone was 0.402, with a paired 95% interval of −0.110 to +0.916. Three switches relative to native on the original 376 continuations earned 42 versus 44 points against frozen Fogitos and 38.5 versus 39.5 against Misty Resolve, each out of 74. Only two of 39 fresh positions switched, below the registered minimum of four. This selector failed its gate. [Held-out results](../results/local-elite-precedents-2026-11-16-v1/public-review.json) · [Historical terminal comparisons](../results/local-elite-precedents-2026-11-16-v1/historical-terminal.json)

## Playing the moves on the actual boards

Separately, we audited all 2,785 post-opening decisions made by the selected team in the same 60 games. For each turn, the neural clone received the actor's private input. After freezing its move, the referee tried every legal action on the actual board with the full repetition history. Across 85,547 actions the native tactical classifier and the independent referee agreed on every immediate loss and victory forced by the end of the opponent's reply. The model figures below are individual substitutions on the expert's actual trajectory. [Audit design](../benchmarks/plans/local-elite-conversion-audit-2026-11-16-v1.json) · [Counts](../results/local-elite-conversion-audit-2026-11-16-v1/review.json)

| Tactical opportunity | Recorded expert move | Frozen neural move | Uniform legal expectation |
|---|---:|---:|---:|
| Immediate king losses across 2,785 turns | 15 | 71 | 157.7 |
| Forced wins found in 19 opportunities | 13 | 2 | 1.0 |

At least one legal move exposed the king in 1,076 positions. Only one position made an immediate loss unavoidable. In all 15 actual losses, every immediate attacker was hidden before the expert moved. Nine of the clone's 71 losing moves exposed the king to an already visible piece. The clone proposed at least one immediately losing move in 31 of the 60 games. [Per-game physical evidence](../results/local-elite-conversion-audit-2026-11-16-v1/games.json)

Against duck, Greek Gift faced a concrete example on ply 98. The neural move Kd2 walked into a black pawn on e3, hidden from White. Greek Gift played Kd1 and survived. On ply 130 Greek Gift played Qxc2 and could force a win against every reply. The neural move Ra6 missed that win. These are postdecision facts about the game and do not establish what Greek Gift inferred. [Public replay](../data/public-top20-2026-11-13-v3/replays/6sedu7zg.json)

## Can the bot predict danger after any legal move?

We fitted a private attack map on 800 other top-team positions and tested it on 240 independent opening families. From the player's current view, the model applies a proposed own move and estimates which pieces might attack each square. It learns directional attack frequencies on hidden squares, using the last visible occupant and how recently it was seen. A matched model has only the current geometry. This works even when the bot has exhausted its list of full boards. The test covered 15,360 square labels and own-king risk for 8,158 legal moves. Castling, en passant and promotion were checked in both orientations. [Design](../benchmarks/plans/local-private-attack-map-2026-11-16-v1.json) · [Portable checkpoint](../results/local-private-attack-map-2026-11-16-v1/checkpoint.json)

Memory improved mean whole-map Brier loss from 0.1529 to 0.1404, with a paired 95% interval for the improvement of 0.0107 to 0.0143. On candidate moves, mean predicted king exposure was 7.4% against an observed 4.0%. The memory model's king-specific Brier loss of 0.0303 beat geometry's 0.0327 and trailed the visible-only heuristic's 0.0255. Scoring every legal move for king safety took a median of 0.32 ms on the Mac, excluding neural policy inference. [Held-out scores and timing](../results/local-private-attack-map-2026-11-16-v1/review.json)

Multiplying the neural move probabilities by predicted survival changed two moves. All seven immediate king losses persisted, and all seven had a legal escape on the actual board. In six cases the estimated risk of the fatal move was below 18%. This checkpoint predicts aspects of hidden square control. Its move selector failed the registered playing criterion. [Review of all seven losses](../results/local-private-attack-map-2026-11-16-v1/loss-review.json)

## Terminal comparison from expert positions

We also used the attack map to weight whole compatible boards consistently across two candidate moves. On the 33 fresh positions evaluated for physical coverage, the median effective sample size was 13.5 worlds. The whole-board forecast missed the uniform baseline on mean Brier loss (0.07924 versus 0.07891). Across all 39 fresh positions, weighting produced zero new alternative moves that uniform weighting would have rejected. The rule allowing only those overrides tied native on all branches. Directly selecting the memory-weighted search move earned 86 and 81 points out of 156 against Fogitos and Resolve, respectively, versus native's 87.5 and 79. Separately, expert-move retrieval earned 87 and 79. Neither qualified. [Physical audit](../results/local-attack-map-worlds-2026-11-16-v1/fresh-physical.json) · [Board-weighted scores](../results/local-attack-map-worlds-2026-11-16-v1/fresh-terminal.json) · [Retrieval scores](../results/local-elite-precedents-2026-11-16-v1/fresh-terminal.json)

A separate study compares the actual top-five move, frozen neural suggestion and ordinary Linux Fogitos suggestion at the same 60 private positions. The first of two prespecified native search seeds always supplies the control choice. The second measures ordinary variation in search. Each distinct move will receive two independent repeats against each of frozen Fogitos and Misty Resolve. The same recorded clock charge is applied to every first move. Both actors then resume private search under 180+2. This estimates how each chosen first move works when our bot takes over. [Frozen Linux protocol](../benchmarks/plans/sketch5-elite-action-reference-2026-11-16-v1.json)

The independent audit passed all 120 native search decisions and process exits. The two native seeds agreed at 49/60 positions. The first native move matched the expert at 24, the neural policy matched at 17, and neither proposed the expert move at 33. Exact agreement measures imitation. The 544 distinct matched continuations launched on Sketch5 to measure game points. [Query audit](../results/sketch5-elite-action-reference-2026-11-16-v1/independent-query-audit.json) · [Frozen continuation protocol](../benchmarks/plans/sketch5-elite-action-returns-2026-11-16-v1.json)

All 544 continuations finished. Independently replaying both players' private messages, legal moves and clocks verified 36,355 plies and 1,088 clean bot exits. There were 440 king-capturable finishes and 104 repetition draws. Each row below uses the same 60 positions and two repeats per defender. Identical candidate moves share the same continuation. After the first decision Fogitos plays all subsequent turns for that seat. [Wire audit](../results/sketch5-elite-action-returns-2026-11-16-v1/wire-review.json) · [Detailed points and outcomes](../results/sketch5-elite-action-returns-2026-11-16-v1/role-review.json)

| First move supplied by | Against frozen Fogitos, out of 120 | Against Misty Resolve, out of 120 |
|---|---:|---:|
| Frozen Fogitos | 64.5 | 64 |
| Recorded top-five player | 68 | 62 |
| Frozen neural imitation | 66 | 54.5 |

The recorded move's paired advantage over native was +2.9 percentage points against Fogitos (95% interval −4.2 to +10.0) and −1.7 against Resolve (−10.4 to +7.5). Both the expert-teacher and neural-teacher criteria failed. These results measure how well each first move works with our continuation. A strategy followed by its original creator over many turns remains an open comparison. The same interventions also score a prospective model-based planner. [Planner and follow-up decisions](private-dynamics-architecture-2026-11-16.md)

```sh
python3 scripts/remote_compute.py upload --upload-plan benchmarks/plans/sketch5-elite-action-reference-2026-11-16-v1.json
python3 scripts/remote_compute.py run --id sketch5-elite-action-reference-2026-11-16-v1 --managed-lock -- .venv-attacker-v1/bin/python -B benchmarks/branch_iteration/elite_reference.py query
python3 scripts/remote_compute.py fetch --fetch-study sketch5-elite-action-reference-2026-11-16-v1
.build/misty-macos-descendant-diagnostic-v1/venv/bin/python -B benchmarks/branch_iteration/elite_reference.py audit
python3 scripts/remote_compute.py upload --upload-plan benchmarks/plans/sketch5-elite-action-returns-2026-11-16-v1.json
python3 scripts/remote_planner_returns.py --plan benchmarks/plans/sketch5-elite-action-returns-2026-11-16-v1.json
```
