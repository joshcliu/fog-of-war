# Choosing a move across many boards under a deadline

The 128-root bot reached 608 solver iterations on 2,926 of 2,927 full-width decisions and scored 44/100 against frozen Fogitos v5. The new experiment tests a different use of compute. A second core takes eight boards that represent different possible enemy king locations and tries to finish a two-turn plan while the first core works through all the available search roots. Both solvers condition their next move on what Fogitos would actually see. Frozen v5 remains the playing checkpoint. At 14:01 UTC on November 17, the arena listed Fogitos as team version 4 at rank 26 of 63 (1655.65). Fifth was Crimson Fog at 1966.24. [Wide-search games](wide-refinement-screen-2026-11-17.md) · [Standings snapshot](../results/local-parallel-reserve-2026-11-17-v1/leaderboard.json)

## Can a spare core deliver a plan in time?

We selected 80 private positions from 68 v5 games, including both colors and four historical studies. Every position had enough compatible boards and a choice between competing plans. The previous timing panels and king-model fit openings and seeds were excluded. Both programs used the same legal actions, history-based weights, full-board king-safety check and 250 ms clock for the planner. Sixteen Sketch5 workers ran the comparisons with reversed arm order on alternating cases. The fuller calculation takes precedence if it finishes in time. [Protocol and selection](../benchmarks/strategic_options/parallel-reserve-design.json) · [Linux comparison](../results/sketch5-parallel-reserve-2026-11-17-v1/review.json)

| Measured on Sketch5 | One core, full plan | Two cores, small and full plans |
|---|---:|---:|
| Complete plan returned by deadline | 22/80 | 66/80 |
| First move agrees with the full reference | 59/80 | 66/80 |
| Matches the full plan when it changes v5’s move | 11/32 | 18/32 |
| Median wall time | 247 ms | 247 ms |
| Mean CPU time consumed | 220 ms | 322 ms |

The helper supplied 45 of the returned plans. It recovered seven correct choices on the 58 positions where the single-core planner expired. Neither arm exceeded the 260 ms outer tolerance. The qualification required 72 complete policies, 72 correct choices and 24 matches on reference changes. The candidate missed all three. [Scheduling implementation](../benchmarks/strategic_options/parallel_reserve.py)

## Which moves did eight boards overlook?

On the same closed positions we separated proposing a move from valuing it. We held the eight boards and their weights fixed. The full solver can skim its larger sample to propose a short list of moves, which the smaller solver then examines in depth. With its own shortlist the small solver matched 62/80 reference moves, including 17/32 desired changes. With the shared shortlist it matched 70/80 and 27/32 respectively. Of the 15 desired changes originally missed, eight positions never triggered a comparison and three omitted the desired move from the shortlist. In the remaining four the small solver considered the move and preferred something else. The shared shortlist fell two short of the 72/80 qualification target. Its 33 ms median on Mac covers only the small evaluation after the shortlist is available. [All 80 comparisons](../results/local-full-menu-small-roots-2026-11-17-v1/cases.json) · [Selection rule and result](../results/local-full-menu-small-roots-2026-11-17-v1/review.json)

## Does changing the first move earn points?

The independent intervention uses 16 distinct openings where the full planner chose a different first move. For both starting moves we charge identical time and continue with frozen v5 from that point. Each is played against v5 and Misty Resolve with two matched fresh seeds. The 128 terminal continuations test the recommendation from those positions. A position used for one opponent, action or repeat is still the same starting position. The paired interval therefore samples the 16 opening families. [Registered games](../benchmarks/plans/sketch5-history-plan-choices-2026-11-17-v1.json)

All 128 finished, with 100 king-capturable endings, 28 repetition draws and zero forfeits. The independent audit replayed all 8,208 plies, including 26 emergency moves. The 32 parallel CPU lanes used frozen release actors and recorded private wire traffic, starting clocks, move charges and clean exits. [Game and wire audit](../results/sketch5-history-plan-choices-2026-11-17-v1/challenger-review.json) · [Hardware](../results/sketch5-history-plan-choices-2026-11-17-v1/hardware.json)

| Opponent | Original v5 first move | Full planner first move |
|---|---:|---:|
| Frozen v5 | 21.5/32 | 15.5/32 |
| Misty Resolve | 18.5/32 | 17.5/32 |

The paired change was −10.9 percentage points, with a 95% opening-cluster interval from −27.3 to +6.3. The alternative drew an immediate capture or promotion in 28/64 continuations compared with 19/64 for the original move. Among the 56 pairs where both games continued for 12 half-moves, the alternative was down an additional 2.21 material points on average. Selection used positions where the policies disagreed, so these scores describe disputed moves. [Scores by opponent and uncertainty](../results/sketch5-history-plan-choices-2026-11-17-v1/review.json)

The opponent model’s most likely reply was played 33/128 times, compared with 10/128 for uniform fog-legal replies averaged across the same roots. Average log loss improved from 4.80 to 4.00. Both distributions covered the actual move in 117/128 cases. We saved all probabilities before inspecting any continuation lines. On the 124 branches that reached our next decision, a plan using all available roots contained the two private observations that actually arrived on 112 branches. The eight-board version covered 96. V5 chose the full planner’s prescribed follow-up on only 35 of those 112 covered branches. [Reply predictions versus play](../results/local-history-plan-reply-forecast-2026-11-17-v1/scores.json) · [Reached observation histories](../results/local-history-plan-reached-views-2026-11-17-v1/review.json)

### A rook sacrifice with a planned promotion

In position 9, v5’s **…Ra8** backed a pawn on a2 and earned 3/4. The planner chose **…Re1+**, forecasting a 78% chance of **Rxe1** across its private boards. All four defenders played exactly that. The planner had already stored **…a1=Q** for the observation that arrived. V5 took over, moved its king to g7 in all four continuations and lost all four. We independently checked the unplayed promotion on the referee board. White could see the new queen and take it immediately with **Rxa1**, leaving a live game. The frozen opponent model, conditioned on that actual board and White’s private view, gave that capture only 17%. The four losses measure the king-move line. The legal recapture shows why promoting would still need to be tested. [Move-by-move evidence](../results/local-history-plan-reached-views-2026-11-17-v1/rook-promotion.json)

In position 11, the opposite intervention worked. Black’s **…Rxa3** scored 4/4 against 1.5/4 for **…Kh5**. On all four resulting histories v5’s normal king-safety guard vetoed the full planner’s second move. On one true position that recommendation would have immediately exposed Black’s king. A change can help on the first move and still need a fresh safety check on the next. [Matched branches and opening lines](../results/sketch5-history-plan-choices-2026-11-17-v1/challenger-review.json)

Across the 64 alternative first-move branches, 33 had a distinct follow-up that was both privately predicted and allowed by v5’s live guard. These came from six Black families and three White families. The separately specified follow-through diagnostic required at least four families per color. It stopped before launching games. [Selection procedure](../benchmarks/strategic_options/plan-follow-through.json) · [Supply and stop](../results/local-history-plan-follow-through-2026-11-17-v1/supply.json)

## Sharing all boards between two workers

An exact alternative splits the calculation by what Fogitos might see on its next move. When two possible boards would give Fogitos the same private observations, both belong to the same group and must share a follow-up move. Different groups can run on different cores. Assigning the largest groups first lets the two cores work independently while preserving every input board, its weight, the legal actions and the order in which values are added. [Implementation](../benchmarks/strategic_options/observation_workers.hpp)

On the first 32 positions in the closed panel, two workers reproduced all 7,683 conditional move entries, all candidate values, and all first moves exactly. The median paired time fell 36%, with median decision times of 114 ms and 71 ms. This Mac test includes scheduling, thread creation and merging after the history weights are available. It passed the prespecified 20% engineering threshold. No playing strength is inferred from identical decisions at fixed work. [Benchmark and design](../benchmarks/strategic_options/observation-workers.json) · [Position-by-position timings](../results/local-private-observation-workers-2026-11-17-v1/review.json)

## Should a defender always give a major capture more weight?

We tested a single mixture. Where the defender could see an immediate exchange worth at least three pawns, half its reply mass went to the highest-valued visible exchange, accounting for a visible immediate recapture. The other half used its frozen model. The original and revised policies kept identical private boards and supported moves. We scored 352 actual replies from 27 other starting positions across two archived studies. Fifteen origins lacked a verified acting root draw and were excluded before scoring. The highest-ranked reply improved from 51 to 59 correct, but average log loss worsened from 4.548 to 4.610, with worse losses against both opponents. Some obvious captures warranted extra attention while the fixed bonus overstated how often defenders would choose them. [Protocol and implementation](../benchmarks/strategic_options/exchange-reply-forecast.json) · [Held-apart transfer scores](../results/local-visible-exchange-reply-2026-11-17-v1/review.json)

The next architecture worth testing would use a private-view defender to search for a concrete reply that refutes a proposed plan. An actual opponent can choose **Rxa1** in the rook line even when it is a minority of the model’s mass. A refutation can trigger deeper evaluation of that proposed move while preserving its original estimated probability. Test the defender first on fresh held-out decisions where a profitable-looking plan allows a forcing reply, then compare complete players from the initial position.
