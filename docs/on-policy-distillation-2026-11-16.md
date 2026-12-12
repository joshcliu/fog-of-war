# Training the player on positions it actually reaches

The earlier four-board search player changed moves throughout a game, yet it scored just 6.5/24 against Fogitos and 1.5/24 against Misty Resolve. It still had compatible boards on its final decision in 33 of 37 losses. Searching more boards can cover a missed threat, while a policy that repeatedly chooses poor moves from a nonempty belief can still lose badly. [Full games and private replay audit](apprentice-world-search-2026-11-16.md) · [Earlier one-board versus four-board experiments](population-planner-returns-2026-11-16.md)

## Teaching from native search on the learner's own trajectories

The native search supplied a full distribution over legal moves at 1,898 decisions in 48 games the hybrid played. On 527 of those turns, the hybrid picked a move to which the native solver assigned less than one hundred-millionth probability. The network can learn from the difference on positions it will actually encounter. Both candidates updated all layers of the same private-history network on identical batches. One learned the native first choice. The other split the teaching weight equally between that choice and the full distribution. Both retained earlier native training examples and the same king-exposure and final-score objectives. The learner receives only its own view and past moves at play time. A separate search component can consult sampled compatible boards. [Training protocol](../benchmarks/plans/on-policy-search-distillation-2026-11-16-v1.json) · [Frozen candidate identities](../results/local-on-policy-search-distillation-2026-11-16-v1/frozen.json)

All 48 development games link through shared seeds or identical first-eight-ply openings. For the offline test we used a separate archive, excluding opening and seed overlap with training. The test contained 2,435 eligible decisions in 55 games across 28 connected families. We scored each game and gave equal weight to each of the three opponents. Lower log loss means assigning more probability to the historical expert move. [Held-out evaluation](../results/local-on-policy-search-distillation-2026-11-16-v1/review.json)

| Held-out measure | Original | First-choice training | Distribution plus first-choice training |
|---|---:|---:|---:|
| Expert move ranked first | 29.72% | 30.91% | 31.29% |
| Expert move log loss | 2.782 | 2.666 | 2.644 |
| Moves allowing immediate king capture on the recorded board | 59 | 57 | 57 |

The distribution-trained network lowered log loss against all three opponents. Its paired 95% interval for the change was −0.192 to −0.095 versus the original and −0.030 to −0.014 versus first-choice training. These observations came from games played by native search. Only a full game can tell us whether the new learner handles the positions its own choices produce. The first review encountered an extra final referee frame after a player's last decision. We corrected the scorer to verify exactly the observations delivered up to every requested move, then ran it on the already frozen weights. The two standalone players subsequently completed two short-clock interface tests with colors reversed, and all eight private search subprocess decisions agreed with direct replay. [Review code](../benchmarks/plan_returns/on_policy_distillation.py) · [Interface results](../results/local-on-policy-distilled-wire-2026-11-16-v1/review.json)

## What changing one decision bought

We branched once at a private disagreement from each of the 48 original hybrid games. We played both candidate moves twice against the original opponent with paired randomness. The same hybrid took over afterwards on every branch. All 192 continuations completed without forfeits. The audit reconstructed 9,630 plies, 384 clean engine exits and the private histories actually used by 4,699 subsequent hybrid decisions. The reported scores are points out of 48 per initial-move policy and opponent. [Game results](../results/sketch5-hybrid-interventions-2026-11-16-v1/review.json) · [Independent replay audit](../results/local-hybrid-return-review-2026-11-16-v1/review.json)

| First-move rule | Against Fogitos | Against Misty Resolve |
|---|---:|---:|
| Play the native proposal | 11.5 | 8 |
| Play the original hybrid proposal | 12 | 8 |
| Choose the move that scored better on the other repeat, using native on a tie | 10.5 | 9 |

In one Fogitos position, White could castle or capture the visible e5 pawn with its knight. The teacher assigned nearly equal probability to both moves and neither exposed the king immediately on the sampled boards. Castling earned a win and a draw. The two capture branches lost 11 and 37 plies later, to different attackers outside White's final view. Against Resolve there was also a position where the hybrid's e3–f3 won one repeat and lost the other, while native's d4–d5 lost both. Two repeats show how different games can develop. All origins belong to one connected seed/opening family, so we kept these labels out of the model fit and the independent strength test. [Private positions and terminal sequences](../results/local-hybrid-return-review-2026-11-16-v1/positions.json)

## Whole-game comparison

The new protocol crosses two network versions with two ways to play, either directly from the private history or with the same online four-board planner. Frozen native Fogitos is a fifth control. All five play both colors on 12 fresh seeds against Fogitos and against historical Auxiliary Recovery, giving 240 games at 180+2. Auxiliary supplied no teaching actions for the new 48-game set. The design measures how training and search interact when the candidate also has to play every follow-up. Only the new network with search can advance. It must score at least 15/24 and exceed both native and the old hybrid against each opponent, with clean game and clock audits. [Frozen match protocol](../benchmarks/plans/sketch5-on-policy-distilled-games-2026-11-16-v1.json)

### Completed whole games

All 240 games finished, with 208 capturable-king endings, 32 repetition draws and zero forfeits. Independent reconstruction verified 17,424 plies, both clocks, the acting bot's actual private inputs and outputs, and every terminal score. Each table entry is points out of 24 at 180+2. [Sketch5 scores and paired intervals](../results/sketch5-on-policy-distilled-games-2026-11-16-v1/review.json) · [Independent replay audit](../results/local-distilled-whole-game-review-2026-11-16-v1/review.json)

| Player from the opening | Against Fogitos | Against Auxiliary Recovery |
|---|---:|---:|
| Original private network | 4.5 | 2 |
| Retrained private network | 3.5 | 2.5 |
| Original network with four-board search | 6 | 12 |
| Retrained network with the same search | 5 | 4.5 |
| Frozen native Fogitos | 16 | 13 |

The retrained hybrid missed the 15/24 target against both opponents. Against Auxiliary the new weights with search lost 31.25 percentage points versus the old weights with search (paired seed-group 95% interval −56.25 to −6.25). The difference against Fogitos was −4.17 points (−25.0 to +14.58). Frozen Fogitos scored 16/24 playing a separately seeded copy of itself, which illustrates the variation in these 12 seed pairs. A better held-out fit to expert moves was insufficient for advancing the new player.

The retrained hybrid finished 6W/7D/35L across its 48 games. It retained compatible boards on its last turn in 34 of the 35 losses. In all 34 the risk sample contained a world where the chosen move exposed its king. On the actual board, a legal move would have survived at least one more turn in 17 losses. The native proposal on that same final turn also exposed the king in all 35. The hybrid changed 831 earlier and final proposals across the 48 games, introducing zero immediate king losses relative to the native proposal and avoiding one. This one-ply comparison leaves the consequences of those earlier choices unmeasured. Two-seat terminal returns are the relevant test.

Five own moves before the end the retrained player was already behind by at least three material points in 33/35 losses. Its median deficit was 11 then and 16 at the final decision, using pawn 1, knight/bishop 3, rook 5, queen 9 on the referee board. Those values are available only in retrospective analysis. In game 207116509 as White there were 1,071 compatible boards before 41.Rb6. The king guard found danger on 10/1,000 sampled worlds. The unseen black queen on g6 could take the king. On the actual board Kh1 would have survived this turn, yet the guard assigned it a higher immediate loss frequency, 14/1,000. The native proposal Re6 would also have lost immediately. [Loss replay](../results/sketch5-on-policy-distilled-games-2026-11-16-v1/mixed-search-vs-release-207116509-white/game/replay.json) · [Per-game classification](../results/local-distilled-whole-game-review-2026-11-16-v1/games.json)

In a win over Auxiliary, Black moved its queen from d7 to a7, captured on f7 with its king, and took a rook with 31...Qxe3. White played 32.gxh5, leaving its king capturable. Black retained only one compatible board on two of its last three decisions. Small belief size alone would have misclassified this win. [Winning replay](../results/sketch5-on-policy-distilled-games-2026-11-16-v1/mixed-search-vs-auxiliary-207116501-black/game/replay.json)

The next [search architecture](population-and-native-ensemble-2026-11-16.md) asks whether two independently sampled native solves can select moves with better terminal outcomes. It retains native follow-up play and makes the extra work measurable.
