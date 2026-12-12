# Does Obscuro benefit from more roots, carrying previous search, or both?

The opponent in all four arms is the frozen Misty-based Fogitos research v5 ZIP (`55b47361933f`), deployed historically as arena v4. The 256-roots/carry-on arm uses the playing configuration of the newly submitted Obscuro. All four arms use the same study binary built from the submission's hash-pinned C++ source plus an opt-in switch. The arena package remains a separate artifact.

Each arm plays the same 25 fresh seeds once as White and once as Black. The game clock is 180+2, with the same one-second refinement setting, four-million-board capacity, 262,144-board overflow sample and Stockfish 14 evaluator. A seed block contains all eight arm/color cells, with their dispatch order shuffled. Actual play can diverge after a different decision, and thread scheduling can alter wall-clock search.

With carry disabled, the bot discards the old search tree, regrets and previous search value when preparing the next decision. Its private observation and action history, compatible boards, overflow sampling state, random number stream and evaluator caches persist. With carry enabled, old histories that remain relevant can push actual roots above the configured replenishment target.

The fixed-work control checks the study binary against the original Linux binary. Six decisions from a common private history check equality of belief sizes across the four arms, root replenishment, and zero inherited roots when carry is disabled. Two short clocked games per arm must pass before the scored block. Completed full games include all bot forfeits. Paired uncertainty uses the seed as the sampling unit, preserving colors and all four treatments. Primary comparisons are the average root-width effect and average carry effect. Width-specific carry effects and the interaction show whether the effect depends on the other setting.

[Preregistered protocol](../benchmarks/plans/sketch5-obscuro-roots-carry-2026-11-18-v1.json) · [Study runner](../benchmarks/obscuro_factorial/study.py) · [Isolated native change](../benchmarks/obscuro_factorial/no-carry.patch)

## Completed Sketch5 comparison

All eight safety games passed. All 200 scored games finished on 48 CPU lanes, and a separate replay pass verified each private frame, legal move, clock update and score. The earlier 39.5/50 batch uses different seeds and is excluded from these estimates.

| Root target | Carry | Wins | Draws | Losses | Points | Forfeits included | Median actual roots on turns with at least 256 compatible boards |
|---:|---|---:|---:|---:|---:|---:|---:|
| 32 | Off | 23 | 2 | 25 | 24/50 | 1 | 32 |
| 256 | Off | 21 | 5 | 24 | 23.5/50 | 2 | 256 |
| 32 | On | 37 | 3 | 10 | 38.5/50 | 1 | 269 |
| 256 | On | 38 | 5 | 7 | 40.5/50 | 3 | 307 |

The mean improvement from carrying the prior search was 31.5 percentage points (paired 95% interval +19 to +44). At 32 roots it was +29 points (+12 to +46), and at 256 it was +34 (+17 to +51). Raising the target averaged +1.5 points (−8.5 to +11.5). Its effect with carry enabled was +4 (−11 to +18) and with carry disabled was −1 (−18 to +15). The estimated interaction was +5 (−19 to +29). These are point-share differences against the same Misty-based opponent.

On White seed 1753611000 the two 256-target configurations reached identical private observations after 1.d4 c6 2.e4 d5. Both searched nine roots consistent with White's private history. Carry-on also retained four opponent-indistinguishable histories and chose 3.e5; the fresh search chose 3.exd5. The first game ended in a win and the second in a loss. Subsequent play diverged, so this illustrates where the search decisions differed rather than establishing the value of 3.e5.

Across all arms seven games were forfeited by Obscuro. All seven had sampled after exceeding the belief cap. The three forfeits in the deployed configuration came from exhausted beliefs. The deployed configuration scored 20/25 as White and 20.5/25 as Black. None of the four arms played entirely forfeit-free.

[Scores and paired effects](../results/sketch5-obscuro-roots-carry-2026-11-18-v1/factorial.json) · [Independent replay audit and failure details](../results/sketch5-obscuro-roots-carry-2026-11-18-v1/independent-review.json) · [Raw games and move traces](../results/sketch5-obscuro-roots-carry-2026-11-18-v1/match)
