# Fogitos Private Reply RC5

RC5 is a playable research candidate derived from the White Sighting RC2 archive. RC2 scored 110.5/200 against submitted v7, with 60.5/100 as White. Its matched v7 control scored 106/200. The original White-only refinement RC3 scored 100.5/200 overall. In that panel its White seat earned 58/100 and unchanged RC2 White earned 56.5/100. Neither qualified at the 120/200 target. [RC2 qualification](../results/sketch5-v8-white-sighting-rc2-2026-11-24-v1/direct-summary.json) · [RC3 qualification](../results/sketch5-v8-sighting-refinement-rc3-2026-11-25-v1/direct-summary.json)

## What White does differently

When two candidate moves are close, RC2 sometimes spends part of its existing search window examining what the defender learns from each. On the move that revealed a useful sighting it explores the defender’s reply under that observation. On the comparison move it picks the defender’s highest-valued reply separately on each sampled board. Two boards that look identical to the defender can therefore send the comparison down different branches.

RC5 chooses the comparison reply across all sampled paths with the same retained defender history, legal moves and current view. For example, suppose two indistinguishable boards give the defender opposite best replies and have weights 80% and 20%. A reply that wins only on the first board beats an equally valuable reply that wins only on the second. RC5 explores the first reply on both boards. A new sighting can distinguish the boards and justify a different response. A history truncated by the carried tree provides only the available prefix. The sample may contain just one compatible example.

This change directs one branch of White’s existing search. The solver still chooses the final move. RC5 uses RC2’s faster updater, tactical root sampling, ordinary one-second search and depth-one Stockfish scores. Black runs the frozen submitted v7 executable. The separate combined reply-ordering fork gained 1.5 points across 96 decisions, an uncertain effect. Raising the cutoff evaluator to depth four lost 8.5 points across 94 eligible decisions. Those results motivate testing how the defender chooses a branch on a common clock. [Branch comparison](../results/sketch5-v7-disagreement-reply-depth-forks-2026-11-27-v1/result.json) · [Leaf comparison](../results/sketch5-v7-frontier-leaf-depth-forks-2026-11-27-v1/result.json)

## How it qualifies

Eight smoke games test the archive and must contain a newly expanded reply where the private-information choice differs from RC2’s per-board choice. The direct panel then plays 200 RC5 games, 200 matched v7 controls and 100 RC2 White controls. The opponent in every game is frozen submitted v7 at 180+2. The 100 opening blocks are evenly divided between naturally played and prescribed openings. RC2 and RC5 share the v7 Black executable.

Qualification requires at least 120/200, an opening-paired 95% lower bound above 50%, positive paired gains over the designated v7 seat overall and RC2 as White, activation, and zero forfeits. An independent panel repeats those requirements with the same artifact before a submission recommendation. [Protocol](../benchmarks/plans/sketch5-v8-private-reply-rc5-2026-11-27-v1.json) · [Dispatch receipt](../results/local-dispatch/sketch5-v8-private-reply-rc5-2026-11-27-v1/state.json)

## Sketch5 result

RC5 scored 5/8 in safety, winning four of four as White and one of four as Black. All eight replay scores agree with the ledger and all games finished without forfeit. Across 177 White search decisions the sighting worker ran 146 times and directed 17 expansions. It reached the comparison reply ten times. The private-view and single-board rules selected the same reply all ten times. The activation gate stopped the study before its strength panel. The safety wins provide no evidence for the new rule. [Linux safety result](../results/sketch5-v8-private-reply-rc5-2026-11-27-v1/result.json) · [Replay and trace audit](../results/sketch5-v8-private-reply-rc5-2026-11-27-v1/local-replay-audit.json)
