# Learning a prior for the opponent’s last hidden move

The exact-escape experiment changed 141 moves to avoid a possible immediate king capture. In nine cases the original move really allowed that capture. This raised a question about weighting hidden boards. Two histories can fit everything we saw, yet require opponent moves with very different likelihoods. [Escape experiment](rc1-exact-king-escape.md)

## Forecast on archived RC1 decisions

Starting from equally weighted, exactly compatible parent boards, we scored the opponent’s legal replies using a frozen model. For each possible parent the model saw the opponent’s private view and legal menu. Each resulting board received the sum of the probabilities of its compatible incoming moves. The model’s 5% uniform mixture gives every legal move some support. This changes one transition and leaves the preceding history equally weighted. The referee’s true board was used after predictions were sealed to label whether each action exposed the king. The held-out quantity was the exposure of a possible move to immediate capture. [Protocol](../benchmarks/plans/sketch5-rc1-last-hidden-reply-2026-11-19-v1.json) · [Independent referee and policy check](../results/local-rc1-last-hidden-reply-oracle-2026-11-19.json)

Two independent sets of 50 games provided 228 preselected turns before compression. On 139 turns at least one move had uncertain immediate danger. Forty of these turns had a truly exposed move among the uncertain options. The table gives mean squared probability error (Brier score) on uncertain options, with the original study’s weighting. Lower is better.

| Opponent in source games | Uniform distinct boards | Uniform legal replies | Learned legal replies |
| --- | ---: | ---: | ---: |
| Submitted v5 | 0.08398 | 0.08760 | 0.08005 |
| Deadline only | 0.08582 | 0.08658 | 0.08124 |

The pooled 95% interval for the reduction against uniform distinct boards was 0.00008 to 0.00846. The interval for improvement in predicting the identity of the actual hidden move included zero. The full weighting calculation took 1.57 ms at the median and 54.23 ms at the 95th percentile. These measurements cover the eligible small-to-medium exact pools. They exclude compressed and exhausted beliefs. [Full results](../results/sketch5-rc1-last-hidden-reply-2026-11-19-v1/summary.json)

For example, before Black’s turn at ply 43 in game 1798607000, 20,163 boards fit the observations. Equal board weights put the immediate danger of Kb8–a7 at 47.7% and of Kb8–c8 at 9.7%. Learned weights shifted those estimates to 51.3% and 7.7%. In the referee position only a7 lost immediately. Both methods ranked the moves in the same order. A better probability estimate can leave a decision unchanged. [Sealed forecasts](../results/sketch5-rc1-last-hidden-reply-2026-11-19-v1/deadline/reserve-1798607000-white/predictions.json) · [Referee labels](../results/sketch5-rc1-last-hidden-reply-2026-11-19-v1/deadline/reserve-1798607000-white/labels.json)

## Which forecasts could affect a decision?

A follow-up looked up the move RC1 actually played at each of the 228 archived turns. The compatible boards disagreed about immediate danger for 139 legal menus, but for the chosen move they disagreed on only 23 turns. One chosen move exposed the king on the referee board. The deadline-only panel’s error on the chosen moves rose from 0.00506 to 0.00528. Against submitted v5 it fell from 0.000145 to 0.000088. These estimates give equal weight to seed families. Comparing all truly safe moves to all truly exposed moves on the same board, the learned weights changed five pairwise orderings in the two panels combined. Two changes improved the ordering and three worsened it (ties receive half credit). Most of the earlier improvement changed the numerical risk without changing which move looked safer. The sample was fixed before these particular questions were asked. [Action-level audit and examples](../results/local-rc1-reply-actual-actions-2026-11-19.json)

## Playable experiment

The candidate draws exactly the same fresh roots as its RC1 parent for a given search state and random generator state. It assigns those fresh roots conditional probabilities from the latest hidden move. Mean fresh-root mass stays one so that a new set of draws does not dilute the previously carried roots by construction. The extra computation comes out of the one-second search budget. Incomplete weighting leaves all fresh roots at unit weight. The match protocol calls for four short safety games followed by 50 full games each against RC1 and submitted v5 on 25 fresh color-swapped seeds. [Playing protocol and selection criteria](../benchmarks/plans/sketch5-rc1-reply-weighted-search-2026-11-19-v1.json) · [Implementation](../benchmarks/rc1_reply_posterior/reply.hpp)

## Playing results

All four safety games passed. The candidate finished all 100 scored games on Sketch5 with zero forfeits. Each opponent faced the same 25 seeds with both colors. The independent recount verified the tested native binaries, per-seat commands, legal moves, both private views, clocks and final results. [Game summary](../results/sketch5-rc1-reply-weighted-search-2026-11-19-v1/summary.json) · [Independent audit and terminal positions](../results/local-rc1-reply-weighted-match-review-2026-11-19.json)

| Opponent | Wins–draws–losses | Points | Paired 95% interval | Games decided on board |
| --- | ---: | ---: | ---: | ---: |
| Deadline + Reserve RC1 | 23–6–21 | 26/50 | 39–64% | 26/50 |
| Submitted v5 | 24–5–21 | 26.5/50 | 39–67% | 23.5/47 |

The priors changed on 598 turns in 48 games against RC1 and 537 turns in all 50 games against v5. The median change in the probability distribution over fresh draws was 0.19 and 0.18, measured by total variation distance. Median weighting time was 1.5 and 1.3 ms respectively. The one attempt that exhausted its 100 ms budget returned ordinary weights after 100.009 ms. Submitted v5 exited in three games. Both direct scores and the parent confidence interval missed the preregistered requirements. We keep Deadline + Reserve RC1 as the reliability checkpoint.

Of the candidate's 42 losses, 41 ended with a threat from a square it had been unable to see before its final move. There was an alternative that survived one more move on the actual board in 37. On eight losing final moves the weighted search was active. In game 1798629002 as Black against submitted v5, Kg8–g7 walked into an attack from e5. Both Kh8 and Kf8 survived that turn on the actual board. In a win against RC1 on seed 1798629006, White played g3–h4 on a weighted turn, after which Black walked its king from e5 to d5 and exposed it to a hidden piece on c4. The hindsight alternatives illustrate the stakes of the hidden information. Neither replay isolates the effect of weighting on the game result. [Loss](../results/sketch5-rc1-reply-weighted-search-2026-11-19-v1/match/frozen-1798629002-black/replay.json.gz) · [Win](../results/sketch5-rc1-reply-weighted-search-2026-11-19-v1/match/reserve-1798629006-white/replay.json.gz)

We reconstructed the full private support and last-reply probabilities for all eight final losses where weighting had activated. In all eight, every possible incoming move retained positive support and the played move had nonzero forecast danger. Reweighting lowered that risk in six and raised it in two. Five positions offered a move that survived the next reply on every compatible board. In game 1798629002, for example, the chance of immediate loss after Kg7 moved from 13.3% under uniform boards to 10.4% under the one-reply model. RC1's search committed to Kg7 with probability one. This is an offline forecast over all 105 boards. The live solver combines fresh-root weights with carried history and continuation values. Its exact final board probabilities were not logged. A useful future decision test is whether taking this risk earns more eventual game points than playing the best available escape, using the same hidden position and opponent for both continuations. [All eight private forecasts and policies](../results/local-rc1-weighted-terminal-forecasts-2026-11-19.json)
