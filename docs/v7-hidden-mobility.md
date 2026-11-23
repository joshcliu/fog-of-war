# Can Fogitos steer another search bot into an expensive belief?

## The two Greek Gift losses

At the November 23 01:53 UTC snapshot, Greek Gift v34 had completed 20 games with 17 wins, one draw and two losses. Both losses came against Cross-Registered Players, ranked 21st. The earlier authorization for Greek Gift scouting covers its top-30 opponents. The Fogitos material survey below retains its separate both-top-20 restriction. [Frozen game index and selected replays](../results/arena-greek-v34-mobility-2026-11-22/summary.json)

| Greek Gift | What happened | What the private view showed |
|---|---|---|
| [White, z8l6qdkr](https://www.mit.edu/~6.7980/fow/?tab=arena&game=z8l6qdkr) | Black played …Qa1. Kxa1 left White capturable by the h1 rook. On the true board every one of White’s 30 legal moves already lost on the next ply. | White had 13.20 seconds. It had last seen h1 empty at ply 84. |
| [Black, woicgenq](https://www.mit.edu/~6.7980/fow/?tab=arena&game=woicgenq) | White took a rook with Qxg8. …Kxg8 walked into the g1 rook. …Kh6 was the only one of 26 legal moves that survived one more ply. | Black had 12.75 seconds. It had last seen g1 at ply 62, occupied by the white king. |

The immediately preceding private boards showed no defender of either offered queen. Repeated moves also occurred in wins. The Black loss had three immediate reversals over the whole game, the same count as a comparable Black win. Public observations cannot identify the search code, board cap, fallback policy, or whether an action was random. [Reconstruction](../results/arena-greek-v34-mobility-2026-11-22/ending-audit.json)

Across 78 previously cached top-20 Fogitos v7 games, opponents faced 15 queen or rook offers adjacent to their king with exclusively unseen defenders. They accepted one, in a position without an immediate escape. Fogitos faced six, accepted two, and had an available one-ply escape in one of those two cases. This is a selected set of played moves and small counts. It gives little reason to offer a queen simply because its defender is hidden. [All offers and replies](../results/local-v7-major-offers-2026-11-22.json)

## Telemetry with known engines

In the frozen 200-game v7–v6 match, v7 recorded a cap overflow in 42 games and an empty belief in five. In 37 of the 42 overflow games it never logged an empty belief. Its supervisor reported 76 fallback moves across nine games. V6 recorded 47 overflow games, ten empty-belief games and 154 fallback moves across 23 games. The denominator is complete games. A clock fallback and an empty filter are distinct events. Time spent in a larger pool or losing a relevant hidden board can hurt before the filter empties. [Per-game audit](../results/local-v7-mobility-history-2026-11-22.json)

## Frozen first challenger

Hidden Mobility branches from the submitted Tactical32 archive. Its solver, 32-root tactical sampler, clock, active-board compression and reserve recovery come from v7. After ordinary search finishes, it uses the current weighted roots and both players’ simulated private observation histories already in the tree. It counts sibling moves an opponent would be unable to distinguish in each root. On our side it measures the entropy of our next private observation across the weighted roots. One bit can mean twice as many indistinguishable actions for the opponent or a two-way split of our own plausible positions. This score is a proxy for branching, and does not reveal the opponent's actual private pool.

A change requires at least one bit combined improvement, at most 0.04 native utility cost, and no increase in sampled immediate king danger. The code keeps native captures, promotions, terminal lines and moves giving immediate king threats. It abandons an incomplete comparison after eight milliseconds and keeps the native move. Delay for its own sake earns nothing. [Implementation](../benchmarks/v7_hidden_mobility/mobility.inc)

The frozen field compares the single candidate and ordinary v7 with both colors against submitted v7, submitted v6, Misty-based Fogitos v4 and the course greedy rules bot. Both arms play the same four-ply openings, seat seeds and 180+2 clock. Each player receives its prescribed own opening actions, observes its private boards normally, and pays for its opening work. Twelve fresh openings give 24 candidate games and 24 control games per opponent. Uncertainty resamples whole openings, keeping both colors and all opponents together. Offense against v7, transfer, clock cost and fallback rates are separate outcomes. The rule for advancing was saved before play. The first runner built the challenger but stopped setting up the rules opponent before any games. The second runner repaired the fixture and kept the same candidate and openings. [Frozen protocol](../benchmarks/plans/sketch5-v7-hidden-mobility-2026-11-22-v2.json)
