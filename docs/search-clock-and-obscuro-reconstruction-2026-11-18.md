# Does more search win games, and how strong is our Obscuro reconstruction?

These are separate comparisons. Fogitos v5 is the frozen Linux package with SHA-256 beginning `55b47361933f`. Every scored pairing swaps colors and retains the engine seeds by role. Both players receive only their private referee observations.

| Comparison | Games | Clock | What the score measures |
|---|---:|---|---|
| Strict C++ Obscuro reconstruction against v5 | 24 | 180+2 | Whether the reconstructed engine can compete within a tournament clock, including the cost of maintaining its full belief |
| Four-second Fogitos search against v5 | 24 | 180+2 | How the complete search candidate fares under that same clock |
| Two seconds against one, then four against two | 1,024 each | 720+8 | What extending the refinement loop buys on an otherwise identical solver, with 32 sampled roots and time for both players to operate |

The Fogitos ladder uses the qualified Memory Growth RC4 engine, a common 32-root setting, and a time target checked between completed iterations. The two actors in each ladder pairing use the same build. Construction, belief updates and publication keep their own deadlines. Opening shortcuts and incomplete beliefs can yield turns with no refinement. The telemetry records how often each arm entered the loop, how many iterations finished and how many additional leaves expanded. A positive score without additional measured work would leave the timing explanation unresolved. At normal clocks the outer budget can shorten four-second searches. [Registered protocol](../benchmarks/plans/sketch5-search-clock-2026-11-18-rc2.json)

## What the paper does

Zhang and Sandholm carry the previous search forward. Their new subgame includes histories the player considers possible and histories an opponent could confuse with those. They replenish the player's root set to at least 256 histories when enough positions exist. Keeping several histories that look identical to the opponent lets the search model a single reply the opponent could actually choose from that view. The full belief used for filtering observations and the much smaller collection used for search have different jobs. [Appendix C and Figures 8–9](https://arxiv.org/html/2506.01242v2#A3)

The solver updates an imperfect-information strategy using predictive CFR+. Two workers expand promising continuations. One player explores on a given expansion and the other follows the current strategy. A depth-one MultiPV call to Stockfish 14 supplies child values at a newly expanded position. Additional time can replace those frontier estimates with actual replies and improve the strategy over the expanded tree. The authors measured 53.7% for two seconds against one and 52.3% for four against two, with 10,000 games in each comparison. Detecting a benefit of that size can take far more games than a checkpoint screen. [Search method and time-scaling experiment](https://arxiv.org/html/2506.01242v2)

## What changed in our reference

* Each expansion worker now alternates which side explores. The old implementation alternated across a shared global counter. Unequal worker speeds could leave one worker exploring the same side repeatedly. Per-worker attempts are logged on every move. [Figure 12](https://arxiv.org/html/2506.01242v2#A3)
* When reconstructing the subgame, the reference clears old opponent counterfactual action values before re-evaluating the previous strategy. A branch assigned zero reach by our current strategy contributes zero to those values. The prior implementation could leave an earlier value there and carry a spurious allowance for an opponent mistake into the new solve. The regression fixture covers both an untouched information set and a visited one. [Figures 10–11](https://arxiv.org/html/2506.01242v2#A3)

Both corrections are opt-in under `--mode reference --paper-v2`. The existing reference supplies opponent reach weights, the Resolve/Maxmargin choice, per-information-set gifts, retained subtrees, selective mixing, and the depth-one evaluator. The native build runs one solver plus two expansion workers. A mutex serializes tree reads and writes during a solve. Fresh roots have synthetic opponent histories and cannot restore repetitions before the root. This run permits four million distinct belief positions, fails explicitly on overflow, and charges full enumeration and root construction to the game clock. Those decisions affect speed and tournament strength. [Fidelity record](obscuro-fidelity.md)

Eight initial RC1 admission attempts stopped before either bot started because the harness omitted the startup slot files. RC2 creates those files before scheduling any player and uses fresh seeds. Native structural tests and checksums are stored with the build. Advance a tournament arm only after a complete score of at least 15/24 and zero forfeits; require independent confirmation before release.

## Sketch5 admission

RC2 passed all six Fogitos safety games. The reference passed its native tests and compiled to SHA-256 `93bde64f6c233656bbc5943441c6e1e94ef9347b73c16be78a87362422755137`. Both paper safety games ended in initialization. The referee received no moves. Private stderr reports `Stockfish deadline` on both colors. Frozen v5 disables transparent huge pages in its own launcher. The reconstructed native actor had been started directly and inherited the host default. An earlier controlled startup comparison on this machine supports testing this difference. [White receipt](../results/sketch5-obscuro-paper-v2-2026-11-18-rc2/safety/paper-v5-1746812100-white/replay.json.gz) · [Black receipt](../results/sketch5-obscuro-paper-v2-2026-11-18-rc2/safety/paper-v5-1746812100-black/replay.json.gz) · [Earlier paired startup study](incumbent-startup-repair-2026-11-02.md)

The fresh paper-only study launches the full referee process under the validated inherited memory setting, for both colors. It keeps the C++/Stockfish sources, the native ten-second handshake limit and the referee's fifteen-second initialization limit. It repeats the two 12-ply safety games on unused seeds before admitting the independent 24-game 180+2 comparison. The job queues behind the currently locked search-clock cohort. [Paper-only protocol](../benchmarks/plans/sketch5-obscuro-reference-thp-2026-11-18-v1.json)

## Measured time and additional search work

In the long-clock preflights, all 48 opening decisions entered refinement and produced legal moves. Mean measured refinement times were 1.004, 2.005 and 4.009 seconds for the one-, two- and four-second targets. The corresponding mean numbers of additional leaf expansions per decision were 252, 396 and 612 (12, 24 and 12 decisions). These are opening diagnostics on diverging games. They establish that the added budget reached expansion in these cases. The independent full-game scores determine whether the extra work helped. [Linux receipts](../results/sketch5-search-clock-2026-11-18-rc2/completed.jsonl)

## Complete tournament-clock search result

The four-second Fogitos candidate earned **14.5/24** against the frozen v5 release (13 wins, three draws, eight losses). It scored 9/12 as White and 5.5/12 as Black. Twenty-one games ended with a capturable king and three by repetition. All 24 referee audits passed, with zero forfeits. The bootstrap interval over the twelve color-swapped pairs was 45.8–75.0%. The score missed the registered 15-point advancement threshold by half a point. [Paired scorecard](../results/sketch5-search-clock-2026-11-18-rc2/clock-v5.json)

A separate pass through the saved decision streams matched all 2,367 moves to their referee frames. On a median turn the candidate built a tree of 15,050 nodes and completed about 546 solver iterations. V5 built 7,323 nodes and completed 1,216 iterations. Median total turn time was 3.68 seconds for the candidate and 3.55 for v5. Candidate refinement ran on 1,176 of 1,182 moves, for a median of 3.29 seconds on those moves. It took six emergency decisions against v5's eleven. This comparison changes the way compute is spent as well as the architecture. The adjacent-budget pairings hold the architecture fixed. [Per-game traces](../results/sketch5-search-clock-2026-11-18-rc2/match)

## Fresh 50-game replication and matched ablations

Sketch5 accepted a 50-game replication of the four-second candidate against frozen v5. The Linux package manifest matched the candidate in the original 24 games byte for byte. Its SHA-256 is `791bb6b6bf25493c8812d2b1fc6dd41c0830cef091ea27c0bb68da0c074fa8d7`. The replication has 25 fresh seeds with colors reversed. Results from the discovery screen stay separate.

| Configuration | Starting boards, up to | End of the search window | Scored games against v5 |
|---|---:|---|---:|
| Exact original four-second candidate | 32 | Continue solving and expanding | 50 |
| Wider search | 64 | Continue solving and expanding | 24 |
| Extra time on the existing tree | 32 | Spend the final 20% solving the tree already built | 24 |
| Both changes | 64 | Spend the final 20% solving the tree already built | 24 |

On 671 of the 1,182 candidate turns in the original screen, at least 64 boards had reached the latest observation, and exactly 32 entered search. Widening can affect those turns. The second change tests whether the larger trees in that screen benefited from more iterations before the decision. The cutoff accounts for time already spent on setup and the existing reserve for returning a move.

All three variants use the first twelve fresh pairs from the primary run. Frozen v5 plays the same role seed within each match across variants. Every full game uses 180+2. The preregistered comparison reports outcomes, forfeits, the actual number of roots searched and how often the solver used the final portion of the turn. The parent runner schedules up to 48 disjoint four-thread CPU lanes according to available memory. A variant needs 15/24, an improvement on the matched control, evidence of feature use, and clean games to qualify for a new test. [Protocol](../benchmarks/plans/sketch5-fogitos-four-second-50-2026-11-18-v1.json)

At the launch check the older adjacent-budget comparison held the compute slot. The earlier Obscuro job and this replication were both registered and waiting. The Obscuro job admits its 24 games after its two startup checks pass. [Launch receipt](../results/local-fogitos-fresh50-dispatch-2026-11-18.json)

## Timing study closed early on November 18

At the user's request, Sketch5 stopped admitting timing games. All 32 games in progress finished normally. The final record contains 1,206 games, zero forfeits and 842 unplayed games. The supervisor recorded exit code −2 for the deliberate interrupt. The Obscuro job then acquired the compute slot, with the separate Fogitos replication and ablations queued. [Stop receipt](../results/sketch5-search-clock-2026-11-18-rc2/user-stop-summary.json) · [Original results](../results/sketch5-search-clock-2026-11-18-rc2/completed.jsonl) · [Final 32 results](../results/sketch5-search-clock-2026-11-18-rc2/user-stop-drained.jsonl)

| Longer search vs shorter | Points in all finished games | Complete color-swapped pairs | Points share on those pairs | Paired 95% bootstrap interval |
|---|---:|---:|---:|---:|
| 2 seconds vs 1 | 312/594 (52.5%) | 163 | 54.4% | 49.5–59.5% |
| 4 seconds vs 2 | 318/612 (52.0%) | 182 | 52.2% | 47.7–56.9% |

The longer budget increased mean leaf expansions on turns that entered refinement, from 268 to 409 in the first comparison and from 411 to 601 in the second. Both point estimates favored longer search. Both paired intervals include 50%. These comparisons used 720+8 clocks, and the separate games against frozen v5 use 180+2.

## Reconstructed Obscuro against frozen v5

Both startup checks passed. The paper reconstruction won 18 of 24 full games at 180+2, with eight wins as White and ten as Black. It lost four games by king capture becoming available and two by forfeit. All 24 games passed the referee audit. The paired 95% interval over 12 color-swapped seeds was 58.3–91.7%. The two forfeits prevent advancement under the registered rule. [Scorecard](../results/sketch5-obscuro-paper-thp-2026-11-18-v1/paper-v5.json) · [Game results](../results/sketch5-obscuro-paper-thp-2026-11-18-v1/completed.jsonl)

Obscuro's stderr in both forfeits was `obscuro: Native belief: capacity`. The observation update exits when it generates more than four million distinct compatible positions. White exited at ply 28 with 142.8 seconds on its clock. Black exited at ply 91 with 148.6 seconds. [White replay](../results/sketch5-obscuro-paper-thp-2026-11-18-v1/match/paper-v5-1746894011-white/replay.json.gz) · [Black replay](../results/sketch5-obscuro-paper-thp-2026-11-18-v1/match/paper-v5-1746894002-black/replay.json.gz)

## Sample compatible successors at overflow

The follow-up changes how the reference handles its four-million-position limit. For an update that exceeds the limit, each distinct compatible successor gets a seeded pseudo-random priority. The bot retains the 262,144 lowest priorities across the complete update. Different move sequences reaching the same board share a priority. Keeping about one sixteenth of the cap gives the next turns room to expand while still leaving up to 1,024 candidate boards per search root. This count is an experimental choice. On every subsequent turn the bot logs whether its belief has ever been sampled. A later genuine empty belief or deadline can still end a game.

Both historical forfeits serve as development cases using the player's observations and recorded own moves. Once the native tests, both replay checks and two short safety games pass on Linux, the candidate plays 25 fresh color-swapped pairs against frozen v5 at 180+2. The four-million cap, 256 search roots and one-second search setting match the previous experiment. [Registered protocol](../benchmarks/plans/sketch5-obscuro-overflow-50-2026-11-18-v1.json)

The Linux sampler reproduced the strict exits at plies 28 and 91 and finished each of those observation updates with 262,144 compatible positions. The scored match finished **39.5/50 (79%) against frozen v5**, with 37 wins, five draws and eight losses. Obscuro scored 21.5/25 as White and 18/25 as Black. The registered paired 95% bootstrap interval was 66–90%. All 50 game audits passed. Two of the eight losses were Obscuro forfeits, so the candidate missed the registered reliability requirement. [Verified match review](../results/sketch5-obscuro-overflow-paper-50-2026-11-18-v1/verified-match-review.json) · [Linux build record](../results/sketch5-obscuro-overflow-paper-50-2026-11-18-v1/build.json)

Five games reached overflow, producing eight sampled updates and 53 subsequent decisions including the triggering turns. Obscuro scored 1.5/5 in those games and 38/45 in the others. Reaching overflow depends on the position and the opponent's play. These groups cannot isolate the effect of sampling. The 256-world setting is the target for replenishing search roots; carrying prior search forward can produce a larger tree at the root.

* As White on seed 1747051006, Obscuro played Rc1 at the first overflow on ply 20. The game crossed the cap again, narrowed to a single compatible board, and ended in an Obscuro win after 22 decisions using approximate beliefs. [Winning replay](../results/sketch5-obscuro-overflow-paper-50-2026-11-18-v1/match/paper-v5-1747051006-white/replay.json.gz)
* As Black on seed 1747051017, it survived 18 decisions after the first overflow. The last five decisions had 25,074, 2,564, 177, 177 and 28 boards. A subsequent observation eliminated the remaining support. At ply 55 the bot exited with `Native belief: empty` and 151.4 seconds left. [Empty-belief replay](../results/sketch5-obscuro-overflow-paper-50-2026-11-18-v1/match/paper-v5-1747051017-black/replay.json.gz)
* As Black on seed 1747051016, it sampled three times. Its belief update on ply 87 took 8.11 seconds. It began the final turn at ply 95 with 15.03 seconds of game time and ran out before returning a move. The unfinished turn has no per-phase timing record. [Clock-loss replay](../results/sketch5-obscuro-overflow-paper-50-2026-11-18-v1/match/paper-v5-1747051016-black/replay.json.gz)

Both failure cases are candidates for a private-history replay test of deadline-bounded recovery that saves a legal move before restarting enumeration. Further strength evaluation should use fresh seeds. The frozen v5 release was the sole opponent in these 50 games.
