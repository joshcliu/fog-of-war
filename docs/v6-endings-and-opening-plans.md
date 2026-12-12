# Where Fogitos can still gain points

On November 19 the arena activated Deadline + Reserve RC1 as Fogitos v6. At the first research check after activation, Fogitos ranked 20th with 1768.4 team Elo. Fifth place had 2011.9. Fogitos carries its earlier team rating across versions. [Release receipt](../results/arena-fogitos-v6-submission-2026-11-19/release.json) · [Leaderboard snapshot](../results/local-v5-private-endings-2026-11-19-v1/standings.json)

## Endgame conversion

Across 338 games we checked all 14,490 accepted Fogitos turns. A player knows how many enemy pieces remain by counting its own captures, including en passant. We checked that inference against the referee board on every turn. A game qualifies on the first own move with a rook or queen against a lone king. The final two columns widen that condition to a king with one or two additional pieces. A game can qualify for both conditions at different times. [Plan](../benchmarks/plans/local-v5-private-endings-2026-11-19.json) · [Audited turns by game](../results/local-v5-private-endings-2026-11-19-v1/games.json)

| Focal population | Games | Lone king | Points | Two or three enemy pieces | Points |
|---|---:|---:|---:|---:|---:|
| Arena v5 against eligible top-20 opponents | 50 | 4 | 4 | 8 | 7 |
| Submitted v5, first Linux panel | 72 | 6 | 6 | 10 | 10 |
| V6, first Linux panel | 72 | 6 | 6 | 11 | 11 |
| Submitted v5, independent replication | 72 | 4 | 4 | 5 | 5 |
| V6, independent replication | 72 | 5 | 5 | 12 | 12 |

All 25 attacking lone-king games were already wins. Even a perfect conversion policy for the wider trigger could have recovered at most one observed point across these samples if it changed only play after that trigger. The historical cohorts have matched starts. This count is descriptive and future opponents may produce other endings. From the weaker side, Fogitos played as a bare king in seven Linux games, with one draw and six losses. These results close the registered specialist gate. [Counts and outcomes](../results/local-v5-private-endings-2026-11-19-v1/summary.json)

In the one arena loss after the wider trigger, White v5 still had a rook, bishop and two pawns against Black’s rook and bishop. At ply 104 it could see the bishop on g7. Black’s rook on e8 was hidden. White played Rd8, Black took the rook from e8, and the game ended eleven plies after that position. This example concerns a hidden defender while both sides have pieces. [Arena replay](https://www.mit.edu/~6.7980/fow/?tab=arena&game=zc9lcvrk)

White's private transcript implied exactly 99 boards. The unseen rook stood on e8 in five. Rd8 attacked the opponent king on 66 boards and immediately exposed White's own king on twelve. On 31 of the remaining boards Black could take the rook while keeping its own king safe. The actual loss was one of several credible continuations of a move that often created a threat. These are counts of compatible boards, without opponent-likelihood weighting. [Private reconstruction](../results/local-v5-private-endings-2026-11-19-v1/rook-case/report.json)

## Learning an opening plan from complete games

The earlier experiment that sampled moves at the leader's frequencies tied native v6 at 25/48 as Black. The new experiment allows two coherent two-move plans to compete for one place in a playing policy. Greek Gift v30 followed …c6 with …d5 in all 41 relevant archived games. After …Nf6 it played …g6 in 18 of 31. These observations supplied candidate plans. Game returns under Fogitos's own subsequent search determine selection. [Historical repertoire experiment](rc1-elite-pressure-and-repertoire.md)

The plans run ordinary v6 first. They retain any capture it selects, require private legality, and follow the second move only when the first actually reached the board. On all later turns v6 plays normally. A referee enumeration checked 19,095 legal second-turn native alternatives, including 117 capture cases. [Runtime policy](../benchmarks/v6_opening_plans/policy.py) · [Qualification](../results/local-v6-opening-plans-2026-11-19-v1/contract.json)

Six short safety games precede 144 full games at 180+2. Both plans and native v6 play the same 16 seeds as Black against each of submitted v5, Adaptive and Auxiliary Recovery. Selection requires at least four more points than native in 48 games, gains in both seed halves, consistency across opponents and zero candidate forfeits. A qualifying plan gets 96 fresh comparison games, including v6 as a previously unseen opponent. Only a gain there can qualify it for independent balanced-color testing. [Frozen plan](../benchmarks/plans/sketch5-v6-opening-plans-2026-11-19-v1.json)


Six safety games passed on Sketch5. In the first completed full game, Black played 1…c6 and 2…d5. White's pawn on c4 took on d5. Black's native search chose 3…cxd5, clearing the a4–e8 diagonal. White's queen was on a4. Reconstructing Black's private history found 17 compatible boards and this recapture exposed the king on exactly one. Taking the same pawn with …Qxd5 kept it safe on all 17 for that reply. Whether the queen would survive later or win the game remains unknown. The native control also lost this seed, after 48 plies. [Private choices](../results/local-v6-opening-plans-2026-11-19-v1/first-finish/private.json) · [Six-ply replay](../results/sketch5-v6-opening-plans-2026-11-19-v1/train/frozen-1807062008-black-caro/replay.json.gz)

In the separate historical sample we found 1,339 captures where Fogitos could take the same visible victim with a different piece. Exactly one chosen capture immediately lost the king. In arena game 5uftyh6m, White's bishop took a pawn on a6. Its a5 rook could have taken the same pawn and kept its king safe for one reply. Zero such terminal mistakes occurred in the 288 Linux games. The four-game threshold for a dedicated same-target move rule failed. [Selection and outcome rules](../benchmarks/plans/local-v6-same-target-captures-2026-11-19.json) · [Audited counts](../results/local-v6-same-target-captures-2026-11-19-v1/summary.json) · [Arena game](https://www.mit.edu/~6.7980/fow/?tab=arena&game=5uftyh6m)
## Completed opening comparison

All 144 Black games finished. Each column used the same 16 starts per opponent. The …c6/…d5 plan gained four points overall and gained points in both seed halves (+3.5 and +0.5). Its paired 95% interval for the difference in score rate ran from −7.3 to +25.0 percentage points. It qualified for the 96 fresh games against submitted v5 and v6, which started on Sketch5. [Independent recount and binary checks](../results/local-v6-opening-plans-2026-11-19-v1/selection-review.json)

| White opponent | Native v6 | …c6/…d5 | …Nf6/…g6 |
|---|---:|---:|---:|
| Submitted v5 | 7.5 | 7.5 | 7 |
| Adaptive | 8 | 11 | 9.5 |
| Auxiliary Recovery | 10 | 11 | 6.5 |
| Total out of 48 | 25.5 | 29.5 | 23 |

All three Black variants finished every game. Submitted v5 forfeited four times against …c6/…d5 and once against native v6. Keeping only the 43 matched starts where both games ended on the board gave …c6/…d5 25.5 points and native v6 23. The registered selection counts every game.

When normal search took over on Black’s third turn, the median number of compatible states was **1** after …c6/…d5, **17** for native v6 and **1,842** after …Nf6/…g6. The corresponding median solver iteration counts were 1,909.5, 516.5 and 349.5. In 30 of the 48 …c6/…d5 games Black could reconstruct the exact position. White also often learned the position. The experiments measured that trade directly. [Private reconstruction](../results/local-v6-opening-plans-2026-11-19-v1/handoff.json) · [Castling and move-order studies](v6-opening-information-and-castling.md)

The 48 Linux …c6/…d5 games covered 63.6% of the observed White three-move replies in 349 held-out field games, weighting the 19 White teams equally. Same-size samples from other public matchups covered a median 57.5%. The …Nf6/…g6 field comparison had only twelve games on each side of the split. Neither result qualified a new sparring bot. [Field coverage](../results/local-v6-opening-field-coverage-2026-11-19-v1/summary.json)

## Fresh games against submitted v5 and v6

The November 20 recount verified all 96 games. Each Black policy played the same 24 seeds against each White opponent at 180+2. The four-point training gain reversed on fresh starts. The selected opening missed the advancement rule. [Registered result](../results/sketch5-v6-opening-plans-2026-11-19-v1/holdout.json) · [Independent replay audit](../results/local-v6-opening-plans-2026-11-19-v1/holdout-review.json)

| White opponent | …c6/…d5 as Black | Ordinary v6 as Black |
|---|---:|---:|
| Submitted v5 | 11.5/24 | 13.5/24 |
| Submitted v6 | 6.5/24 | 13.5/24 |
| Total | 18/48 | 27/48 |

Both Black policies finished every game. White v5 forfeited twice against the opening and once against ordinary v6. Across the 45 matched starts where both games finished on the board, the opening scored 15/45 and ordinary v6 scored 25/45. The registered paired 95% interval for the overall difference ran from −38.5 to +2.1 percentage points.

Against submitted v6, …c6/…d5 left Black with a median of one compatible board on its third decision, compared with 18 for ordinary v6. That extra early information coincided with the largest points deficit. For example, from seed 1807063004 both games began with White’s d4. The …c6/…d5 game ended on ply 34 when Black exposed its king to an unseen queen. Ordinary v6 opened with …d5, followed by …c6, and won on ply 107. [Paired replay and private threat audit](../results/local-v6-opening-plans-2026-11-19-v1/holdout-review.json)
