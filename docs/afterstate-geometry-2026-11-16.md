# Can a private move model learn where the king will be unsafe?

We trained a player that evaluates every legal move on the partial board it would create. Moving a knight, for example, can open a line to its own king. The model sees the resulting known squares, blockers, fog and the age of the last sighting along each ray. Unknown pieces stay unknown. Two prediction tasks share this representation. One predicts the expert action. The other predicts whether the opponent could take the king immediately after each legal alternative. The latter uses hidden boards only to make training and offline scoring labels. At play time both tasks use only private information. [Protocol](../benchmarks/plans/private-afterstate-geometry-2026-11-16-v1.json) · [Player](../research/afterstate_geometry.py)

We used 512 training, 96 validation and 96 test opening families from the cached top-20 corpus. One game was selected per family. The fit used 11,115 private decisions with 346,023 legal alternatives. Checks included exact private legal menus and known consequences of promotion, en passant and castling for both colors. We froze two independent fit seeds and compared the projected player with a player trained on the same targets using the pre-move board, and with a projected player trained solely on imitation. [Data and integrity checks](../results/local-private-afterstate-geometry-2026-11-16-v1/data-review.json) · [Weights and held-out scores](../results/local-private-afterstate-geometry-2026-11-16-v1/offline-review.json)

| Across 2,088 held-out decisions | Original board, seed 1 | After move, seed 1 | Original board, seed 2 | After move, seed 2 |
|---|---:|---:|---:|---:|
| Expert move in top three | 42.24% | 44.44% | 42.05% | 44.11% |
| Chosen move leaves king exposed | 4.17% | 4.02% | 4.36% | 3.59% |
| King-exposure Brier error, lower is better | 0.049199 | 0.049720 | 0.0477383 | 0.0477389 |

The validation improvement in expert log loss was 0.0125 and 0.0183 nats across seeds, below the registered 0.020. King-exposure error also missed the gate. New full games for this player were conditional on passing. The exported checkpoints remain available for reproducing the comparison.

## Which decisions actually changed?

In the first seed, projecting the move changed the top choice 689 times. This avoided 21 immediate king exposures and introduced 18. In 75 of the projected player's 84 unsafe choices every attacker was hidden from the starting view. In game j0rsnbij, White's selected h4–h5 was safe at ply 102 while the alternative Ka4–a5 would allow the hidden attacker on e5 to take the king. White actually played h5 and eventually lost. In l2qak6km, the projected policy selected g4xh3 at ply 79, exposing Black's king to an unseen attacker on g2. The alternative Bf8–d6 was safe for this ply. Black actually played g4–g3. [Private inputs and counterfactual moves](../results/local-afterstate-archived-decisions-2026-11-16-v1/review.json)

We also froze each model's first-seed choices from private views before joining archived terminal game returns. At each position we allowed only the moves for which complete matched continuations exist. Fogitos continued after the one selected move. All 136 positions had opening families disjoint from model training. The 1,672 terminal continuations were already available and their original aggregate results were known. These are retrospective comparisons. [Design](../benchmarks/plans/afterstate-archived-decisions-2026-11-16-v1.json) · [Frozen choices](../results/local-afterstate-archived-decisions-2026-11-16-v1/sealed.json)

| Position set | Against Fogitos, projected / native | Against Misty Resolve, projected / native |
|---|---:|---:|
| 37 positions, 74 outcomes per policy and defender | 41 / 44 | 38 / 39.5 |
| 39 positions, 156 outcomes | 86 / 87.5 | 80.5 / 79 |
| 60 top-five-player positions, 120 outcomes | 66.5 / 64.5 | 54 / 64 |

On the last panel the difference against Resolve was −8.3 percentage points, with a paired opening-family 95% interval of −15.4 to −1.7. The projected policy's improved imitation was an unreliable guide to terminal points. These data motivate modeling hidden replies and evaluating complete strategies across varied defenders. [Archived scores and uncertainty](../results/local-afterstate-archived-decisions-2026-11-16-v1/review.json) · [Whole-policy experiment](../benchmarks/plans/sketch5-whole-policy-returns-2026-11-16-v1.json)
