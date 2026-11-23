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

## Does the visibility measure predict actual work?

In the same 200 archived games I replayed each real board and enumerated legal alternatives to the played move that would have produced exactly the same next private observation for the receiver. This is an audit using the referee board. The live challenger can average the analogous count only over its own search roots. I compared the measurement with the receiver's subsequent update while both adjacent turn logs still reported exact, nonempty pools.

| Receiver's pool on its previous turn | Move had only one compatible explanation, median update | Move had at least eight compatible explanations, median update |
|---|---:|---:|
| Under 1,000 boards | 0.13 ms across 4,146 turns | 0.57 ms across 4,195 turns |
| 1,000 to 99,999 boards | 14.1 ms across 2,087 turns | 76.2 ms across 2,478 turns |
| At least 100,000 boards | 0.93 s across 495 turns | 4.36 s across 583 turns |

In the largest bucket the median pool changed by a factor of 0.19 after uniquely identifiable moves and 2.66 after moves with eight or more explanations. These figures include the receiver's intervening own move and its observations. The groups contain different positions and broad ranges of starting sizes. The field measures whether a player can profit by deliberately choosing a less identifiable move. [Native replay and measurements](../results/local-v7-hidden-branching-audit.json)

Among the 42 v7 games with recorded overflow, 34 recorded the first overflow by v7's 30th decision. The median was turn 17.5. All five observed first empty pools occurred on turns 23–37. Extending the ending alone looks like a poor targeting rule in this cohort. [Per-game event turns](../results/local-v7-mobility-history-2026-11-22.json)

In those same v7–v6 games, one-sided problems were associated with large score differences. When only v6 overflowed, v7 scored 21/25. When only v7 overflowed, it scored 6.5/20. V7 scored 21/21 when only v6 used a fallback and 1/7 when only v7 did. A difficult board can cause both the computational problem and the eventual loss. The question for the challenger is whether its moves can *cause* enough extra difficulty for the other side while keeping its own game playable. [Paired game records](../results/local-v7-mobility-history-2026-11-22.json)

## Checking one opponent reply deeper

I also tested a second selector on 186 older private decision packets. It asks how many of the opponent's replies would still look identical to us on the following turn and subtracts that burden from the information score. The two alternatives, their weighted boards and their native utilities came from the player's private search. All proposals were saved before grading four paired terminal continuations per move. This historical archive has been used for other questions. [Sealed rule](../benchmarks/v7_hidden_mobility/reply-pressure-protocol.json)

On the 78-position evaluation partition it switched 19 moves across 13 opening families. The original moves scored 41.5 points in their 76 continuations and the alternatives scored 40.5. Including abstentions, the mean difference across opening families was −2.1 percentage points (paired 95% interval −9.1 to +5.8). The earlier 108 positions also showed a small negative difference. This variant missed its criterion for a live match. [All paired outcomes](../results/local-v7-relative-hidden-branching-2026-11-22-v1/result.json)

## First complete field

Hidden Mobility scored 61½/96 across the four opponents. Ordinary v7 scored 72½/96 on the same openings in the same seats. The paired field difference was −11.5 percentage points (95% interval −27.1 to +3.1). All 192 games passed the clock and replay checks and both arms had zero forfeits. Each opponent entry covers 24 games per arm. [Field result](../results/sketch5-v7-hidden-mobility-2026-11-22-v2/result.json)

| Opponent | Hidden Mobility | Ordinary v7 | Paired difference, percentage points (95% interval) |
|---|---:|---:|---:|
| Frozen v7 | 11½ | 15½ | −16.7 (−39.6 to +6.3) |
| Reconstructed Obscuro v6 | 10 | 14½ | −18.8 (−45.8 to +8.3) |
| Misty-based v4 | 16 | 19½ | −14.6 (−47.9 to +18.8) |
| Course greedy rules bot | 24 | 23 | +4.2 (0 to +12.5) |

Against v7 the games lasted 100 plies on average, versus 81 for the ordinary-v7 seat. The opposing v7 crossed its cap in six games versus three and took 22 fallback moves versus 11. The challenger also overflowed in five games versus three and took 14 fallback moves versus five. Against v6, the change raised the opponent's fallback moves from 16 to 45 and the focal bot's own from nine to 45. These are totals over the 24 games per arm, and games differ in duration. A policy can measurably inconvenience its opponent and still lose the exchange. Against the greedy bot, which maintains no enumerated belief, the field is near its scoring ceiling in both arms. [Private decisions, lengths and clocks](../results/local-v7-hidden-mobility-field-review.json)

## Targeting the opponent's expensive turns

A ridge logistic model forecasts whether the opponent's last decision used an exact pool of at least 100,000 boards. It uses our own current pool, our view and its recent changes, and which of our pieces a visible enemy piece can demonstrably see. I fitted it to 18,874 decisions in 200 old games and froze its coefficients and training threshold before scoring 4,518 decisions in 48 games from different seeds. The target occurred on 7.0% of held-out turns. The model flagged 8.6%, with 35.7% precision and 43.5% recall. The richer private features reduced log loss to 0.191 from 0.217 using only phase and own pool, with a paired 95% interval of 0.018 to 0.031 for the reduction. Each decision label came from earlier enemy telemetry, unavailable to the acting bot. [Protocol](../benchmarks/v7_hidden_mobility/pressure-forecast-protocol.json) · [Held-out evaluation](../results/local-v7-pressure-forecast-2026-11-22-v1/result.json)

The targeted challenger enables the same move comparison only when that fixed forecast crosses its training threshold. The native predictor reproduced the Python model to within 1e−11 on private histories of both colors from six archived training games. The fresh field uses 12 new opening blocks, two seats and the same four opponents. The study includes a separate safety opening, default-off behavior checks, replay audits and hashes of the shipped brain and model coefficients. [Field protocol](../benchmarks/plans/sketch5-v7-pressure-gate-2026-11-22-v1.json)

## Did the opponent actually have to consider more boards?

For each of the 24 direct games, I took the first free-play move where the challenger overruled native search. I rebuilt both players’ prior private beliefs and compared their exact next updates under the two moves from the same realized position. The referee board supplied only the observation each player would receive on each branch. In every case the prior pool was exact and each update completed below the cap. The opponent's pool grew relative to the native alternative in 15 cases, tied in eight and shrank in one. The median ratio was 10.91. The mover’s own pool shrank ten times, grew eleven and tied three, for a median ratio of 1.00. These are one-move counterfactuals. The full field above measures how much the new policy actually scored.

The first intervention often happened while the opponent's pool was still small (median 172 preceding worlds). In the Black game on seed 3198010001, playing …Nf6 left White with 4,199 compatible boards. Native …e6 would have left 12. Black's own corresponding pools contained 12 and 22 boards. The challenger subsequently lost that game. This illustrates both that ambiguity is controllable and that extra boards can be affordable for the other side. [Paired private updates for every enrolled game](../results/local-v7-hidden-mobility-paired-views.json)

## Reducing the cost of our own cap crossing

A separate engineering candidate preserves the active and reserve sets exactly. At overflow it uses a bulk selection pass on the original set of distinct boards, then continues the native seeded sampling. Across four historical full-cap private updates, each run twice per arm in counterbalanced order, all 2,097,152 ranked active and spare boards compared identically. The total update time fell 12.0%, with changes ranging from 8.8% to 17.4%. This missed the predeclared 15% aggregate speedup. It did not enter the playing field. [Measurements](../results/local-v7-bulk-overflow-2026-11-22-v1/result.json)

## How many worlds share a board?

At four first overflows I counted all 4,000,001 distinct native states immediately before compression. Keeping every field except the 50-move draw counter in the group key yielded 2,782,053, 2,292,368, 2,518,735, 2,462,698 different board arrangements. Across cases the object count fell 37.2% without discarding a single draw-counter value. Castling, en passant, promotions and side to move remained part of the key. Two indistinguishable-looking boards with different draw counters still have different terminal outcomes: the representation stores both bits. This is a census of the first four million inserted states, so it does not determine the size of the entire compatible set. [Full histograms](../results/local-v7-clock-world-census-2026-11-22-v1/result.json)

The experimental native filter generates moves once per group of identical boards and propagates the complete set of draw counters. It drops individual 100-ply draws, resets every surviving counter on a capture or pawn move, and falls back to the normal seeded active/spare sample above four million geometries or six million full states. It reproduced 50 ordinary and special-rule comparisons, including 20 compressed comparisons. Full outputs matched the applicable independent native reference at all four real cap crossings. In one position the filter retained all 4,019,522 worlds instead of reducing to 262,144 active plus 262,144 spare. In the other three the enlarged pool still had to sample. It ran the four first-overflow updates 28.4% faster in aggregate, with peak RSS between 0.98× and 1.20× control. One saved crossing fell short of the preregistered requirement of two. The expanded-cap prototype did not enter a match. [Full private replay results](../results/local-v7-grouped-filter-2026-11-22-v1/result.json) · [Prospective engineering criteria](../benchmarks/v7_clock_groups/prototype.json)

I separated the compute result from the representation result. Another implementation keeps the original cap and native insertion order and memoizes only which opponent moves satisfy the current observation for boards that differ in their draw counters. It applies draws to each board separately and clears the cache on each private observation. Its engineering qualification uses six different first-overflow games, three per color. [Qualification rule](../benchmarks/v7_geometry_cache/qualification.json)

In the six separate equal-cap cases, every per-operation ordered pool signature, reserve signature and generated child count matched v7. Total prefix computation fell 15.8%. The overflow step itself fell 13.1%, short of its 15% minimum. There were no slower whole prefixes. These are Mac engineering measurements. Neither engineering variant has a field strength score. [All six private histories](../results/local-v7-geometry-cache-2026-11-22-v1/result.json)

Ordinary v7 lost its king 21 times in the first field. In all 21 games the eventual attacking piece was hidden before the last move. In 19 there was a legal move that survived one more ply on the true board. Fourteen final decisions came from a still-exact belief and normal search. Among the ungated challenger's 33 king losses, 22 final decisions came from an exact belief and 32 had a hidden final attacker. The challenger’s move selector changed none of those 33 final decisions. This distinguishes a promising offensive target from the question of how often a bot runs out of worlds. The counts select on already-lost games and the availability of a one-ply escape does not establish an eventual draw or win. [Private views, legal escapes and terminal actions](../results/local-v7-hidden-mobility-terminals.json)
