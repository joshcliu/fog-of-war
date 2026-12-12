# How far can Fogitos precompute its opening beliefs?

Fogitos can build an exact table for both colors offline. A decision key contains the seat, every private observation in order (including the view immediately after an own move), and the bot’s own moves. Each entry contains all compatible boards at that decision. Black gets one first-turn entry because all 20 legal White first moves produce the same observation for Black. The entry retains all 20 boards. Fogitos can choose its move with its usual live sampler and carried search after looking up the belief.

## Exhaustive shallow count

The local referee enumerated legal lines from the starting position, stopped at terminal positions, and grouped the remaining positions by the moving player’s complete private transcript. A ply is one move by one player. The two-move-per-color book needs 591 decision entries across these four levels.

| Next decision | Plies already played | Legal lines | Private entries | Boards in largest entry |
|---|---:|---:|---:|---:|
| White’s first | 0 | 1 | 1 | 1 |
| Black’s first | 1 | 20 | 1 | 20 |
| White’s second | 2 | 400 | 62 | 20 |
| Black’s second | 3 | 8,902 | 527 | 386 |

Board identity in this count preserves the pieces, promoted markers, castling rights, raw en passant square, side and move counters. Multiple hidden lines can produce the same board for one private history. [Referee enumeration and replay results](../results/local-v7-opening-belief-census-2026-11-22-v1.json)

## What is the work worth on v7?

The reference index used the focal Tactical 32 seat in 200 archived games against v6. We queried it on 144 different games by ordinary v7, with 48 each against v7, v4 and capture-first. Only exact, current, positive pools on completed searches qualified for reference hits. We used own moves and observations to construct the key. The private trace supplied the timing after matching. All 2,072 held-out decisions in the table had measured belief time. [Census code](../benchmarks/v7_opening_clocks/opening_belief_census.py) · [Color breakdown and cohort IDs](../results/local-v7-opening-belief-census-2026-11-22-v1.json)

| Own turns | Previously seen exact decisions | Recorded belief time in this band, averaged over all 144 games |
|---|---:|---:|
| 1–4 | 411/570 | 0.00048 s |
| 5–8 | 146/548 | 0.063 s |
| 9–12 | 20/508 | 1.83 s |
| 13–16 | 1/446 | 2.79 s |

A free lookup at **every** decision through own turn eight could save at most 0.064 seconds per game on these traces. Through turn 16 that ceiling rises to 4.68 seconds. A table limited to the exact histories in the 200 reference games could skip only 0.035 seconds per held-out game on average through turn 16, even with unlimited storage and free loading. The median saving was 0.00014 seconds, with a maximum of 4.10 seconds. These are recorded update costs. Native deserialization, memory use, search outcomes and leaderboard gains require separate measurements. An exhaustive opening table could cover histories absent from the reference games. [Machine-readable results](../results/local-v7-opening-belief-census-2026-11-22-v1.json)

## Next experiment after the opening-clock studies

1. On Linux, count complete levels breadth-first for both seats through each seat’s third decision first, then add one ply at a time. Record exact private keys, unique board states, total memberships, native build time, compressed bytes, expanded bytes, and peak memory at each depth. Cap the incremental compressed book at 32 MiB. The current archive leaves about 33.6 MiB under the repository’s saved 128 MiB compressed limit. Verify the whole package against all limits with the actual artifact. Stop adding complete levels when either the package budget or expanded allowance binds. Keep complete levels identified separately from selectively materialized entries. [v7 release](../submission/selected/current.json) · [Packaging limits](../vendor/mit-starter/README.md)
2. Use the same storage budget for a second table that reuses work across different private histories. For one full hypothesized board, group its possible opponent moves by the private observation they would produce for our seat. When a new private history contains that board, the filter can look up just its matching successors. Keep state once and compress successor lists. Choose entries from development logs by frequency times measured expansion cost per compressed byte. Report live work spent combining and deduplicating successors. Always run the native update on a miss.
3. Qualify each table against the frozen Linux build on independent complete, previously uninspected games against v7 and a second style. Replay every private event. Check the **ordered** main board vector, move counters and rights, native filter phase, recall and reserve state at every hit and first subsequent miss. Limit the first prototype to exact prefixes before sampling or reserve use. Live search, root weighting and RNG remain those of the current game. Recheck parity on misses and under a corrupt/mismatched table, using the native update for any rejected entry. A fixed-work search from a restored belief must reproduce the reference choice with the same RNG and live tree.
4. Compare identical Linux replay streams cold and warm, including startup, index lookup, decompression and misses. Report per-game net time through turn 16, by color and opponent, with p95/p99 turn times, entry counts and hit rates. Advance only with zero parity failures, at least 0.5 seconds net saved per game on average, positive mean savings on both opponents, and no higher p99 update time on the combined set. Only then test play at 180+2 on fresh, color-paired seeds and measure how much of the saved time the solver actually uses.

The local prototype materialized every private belief through both seats’ second decisions. Its four layers occupied 47,194 compressed bytes. The independent referee decoded and checked all 591 private keys and every membership, including 8,206 memberships at ply three. This measures storage and serialization. The next Linux census extends through both seats’ third decisions after the scheduled timing forks finish. [Physical table sizes](../results/local-v7-opening-tables-contract-2026-11-22-v1/result.json) · [Independent referee round trip](../results/local-v7-opening-tables-contract-2026-11-22-v1/referee-roundtrip.json)

## The Linux table through both players’ third decisions

After all 96 timing continuations finished, Sketch5 enumerated and serialized all six decision layers. Through White's third move the new layer alone contains 20,759 private keys and 183,589 board memberships. Through Black's third move the additional layer contains 230,624 private keys, 1,682,534 distinct full boards and 3,069,924 memberships. The largest single Black entry holds 5,025 compatible full boards. The six layers together use **12,029,409 bytes compressed** (11.47 MiB) and **96,062,167 bytes decoded**. Their 251,974 entries fit the allocated package budget. Sketch5 checked gzip integrity and byte counts on every layer. The independent course-referee membership check covers only the first four layers. [Linux census by layer](../results/sketch5-v7-opening-table-census-2026-11-22-v1/result.json) · [Release and build](../results/sketch5-v7-opening-table-census-2026-11-22-v1/manifest.json)

On 144 held-out Linux games, replacing all measured belief updates through the focal player's third turn with an instantaneous lookup could have saved **0.178 milliseconds per game on average**, with a median of 0.090 ms and a maximum of 2.96 ms. Startup, decoding and lookup would consume some of that saving. We have ample storage for this depth, but these turns already have cheap updates. Extending reuse to expensive middle-game parents or storing reusable search work would target a different cost. V7 has no live book from this measurement. [Independent totals and free-lookup ceiling](../results/local-v7-opening-table-completion-2026-11-22-v1.json)
