# Comparing plans across hidden boards

The original 376 terminal continuations gave the four-board planner better moves than the one-board planner against frozen Fogitos. The gain disappeared against Misty Resolve. Of the 33 positions where the four-board and native moves differed, the four-board move earned more points against both defenders in five positions and fewer against both in eight. Each defender played two matched repeats per move. White's Bc4 at ply 20 of game 114170002 earned 4/4 across the two defenders. Native Re1 earned 2/4 and the single-board Bf5 earned 1/4. These results make a case for retaining the alternative moves and improving how we choose between them. [First study](observation-planner-2026-11-15.md) · [Terminal results by position](../results/sketch5-observation-planner-returns-2026-11-15-v1/outcome-breakdown.json)

The new planner asks what we could actually do next if we played each candidate move. It compares the frozen native choice and the four-board proposal on up to 16 other compatible boards. Each modeled defender sees its own observation. For each candidate, the planner learns a follow-up rule using half of its boards and scores it on the other half, then exchanges halves. The rule can condition on one observable square after our move or the opponent's reply. All controls share the same simulated replies and depth-three Stockfish leaf values. Fog of War terminal results take precedence. [Protocol](../benchmarks/plans/local-private-policy-trees-2026-11-16-v1.json) · [Decision code](../research/private_policy_tree.py)

For example, after White's d4–d5 in game 114170005, one fitted rule examined c6 after Black's reply. If White saw a black pawn there, it chose Qd4. Otherwise it chose Qd5, subject to legality. The other half of the boards produced a different rule. This example shows how a follow-up can work on a previously unseen board. The historical terminal branches executed only the initial move before ordinary search resumed, so outcomes measure the first choice and cannot establish that this particular queen maneuver wins. [Frozen choices and per-fold rules](../results/local-private-policy-trees-2026-11-16-v1/choices.json)

| Historical points out of 74 | Native | Always choose four-board move | One fixed follow-up | Observation rule | Exact observation lookup |
|---|---:|---:|---:|---:|---:|
| Frozen Fogitos | 44 | 41 | 44 | 45 | 43.5 |
| Misty Resolve | 39.5 | 33 | 34 | 34 | 34.5 |

Relative to native, the observation rule gained 1.4 percentage points against Fogitos (paired 95% interval −5.0 to +7.9) and lost 7.4 against Resolve (−16.0 to 0.0). These are descriptive scores on the original study. On 39 fresh positions the same rule selected 12 alternatives before any fresh outcomes were scored. Median comparison time on the Mac was 0.374 seconds. This timing excludes acquisition of belief boards, native search and generation of the four-board proposal. [Historical scores](../results/local-private-policy-trees-2026-11-16-v1/historical-score.json) · [Frozen counts](../results/local-private-policy-trees-2026-11-16-v1/freeze.json)

Across the independently verified 752 continuations, the observation rule changed 12/39 decisions and scored 84.5/156 against Fogitos and 73.5/156 against Resolve. Native earned 87.5 and 79. Direct observation lookup earned 86.5 and 77.5. One fixed follow-up earned 88.5 and 79. The rule failed its advancement criterion against both opponents. [Fresh locked choices and paired scores](../results/local-private-policy-trees-2026-11-16-v1/fresh-score.json) · [Parent study](population-planner-returns-2026-11-16.md)

```sh
.build/misty-macos-descendant-diagnostic-v1/venv/bin/python -B benchmarks/branch_iteration/private_policy_tree_study.py benchmarks/plans/local-private-policy-trees-2026-11-16-v1.json fresh
```
