# Comparing a risky move with a king escape

In 54 positions where we had already played out both choices against RC1, a separate continuation search selected moves that had earned **28 points**. The original choices earned **26.5**, and taking the escape every time earned **20**. The comparison switched six moves in six seed families. One loss became a win, one draw became a win and the other four results were ties between the alternatives. The seed-paired 95% interval on the score change ran from zero to +7.3 percentage points. The experiment required a three-point gain, changes in ten families and a positive lower bound to qualify for new full games. Deadline + Reserve RC1 remains the engineering checkpoint. [Protocol](../benchmarks/plans/local-rc1-reply-challenge-2026-11-19-v1.json) · [Audited results](../results/local-rc1-reply-challenge-review-2026-11-19-v1/summary.json)

## What the comparison searches

For each decision, the probe rebuilt the full unpruned belief from the player's observations and actual moves. It drew up to sixteen compatible boards where the original move immediately exposed the king and sixteen where it survived. Each group retained its original fraction of the belief. Both moves faced the same boards. For an opponent with the same view across two continuations, the solver assigned one common reply policy. It evaluated every legal opponent reply using the released Stockfish evaluator, kept the two most promising for each shared view, and evaluated every next legal move for the original player after those replies. Our own subsequent decisions were also shared across identical private views. The probe compared the two first moves after solving this restricted game with an equal mixture at the root. A switch required the escape to win by more than 0.03 payoff units plus the solver error bound in *both* board samples. Utility ranges from −1 to +1. [Private search](../benchmarks/rc1_reply_challenge/probe.cpp) · [Solver](../benchmarks/rc1_reply_challenge/solve.py)

| Decision rule | Changes in 54 positions | Eventual points from the recorded continuations |
| --- | ---: | ---: |
| Original RC1 action | 0 | 26.5 |
| One Stockfish comparison on the two moves | 10 | 27 |
| Include the opponent's first reply | 8 | 27.5 |
| Include our own next decision under fog | 6 | 28 |
| Always take the verified escape | 54 | 20 |

The gap between the exact linear-program value and the estimated reduced-game value stayed inside the best-response bound for all 126 solves. The median bound was 0.001 payoff units across the paired-fork replicates. A separate solve that let the opponent know our deterministic opening choice changed seven decisions and earned the same 28 points. This bounds error inside the restricted game. Its assumptions about hidden histories, reply screening, prior board probabilities, the depth-one value and earlier repetition can still be wrong. Native table construction took a median 0.21 seconds across both draws at a position. The offline worker also spent time replaying private history and solving the tables in Python. The comparison has not been benchmarked as a replacement within the live one-second search budget. [Independent linear programs and replay audit](../benchmarks/rc1_reply_challenge/review.py)

In the largest improvement, White could play Kg1 or Qe8. Kg1 left its king exposed on 240 of the 2,143 compatible boards. Both sampled comparisons preferred Qe8. From that same position and clock, White lost the king-move continuation 59 plies later and won the queen-move continuation 132 plies later. In the other improvement the switch from e3 to Nc3 converted a repetition draw to a win. These are eventual outcomes from one continuation per action. [King-move replay](../results/sketch5-rc1-escape-action-forks-2026-11-19-v1/pairs/frozen-1798613013-white/risk/replay.json.gz) · [Queen-move replay](../results/sketch5-rc1-escape-action-forks-2026-11-19-v1/pairs/frozen-1798613013-white/escape/replay.json.gz)

## What it missed in the arena

The same rule kept the move that lost in **all nine** selected arena endings where an unpruned belief admitted an alternative safe everywhere for one reply. These nine were chosen *because* we knew the outcome and a safe alternative existed. They are mechanism checks and do not count toward the 54-game comparison. Against Greek Gift the actual d7 lost immediately. Qe3 survived on all 399 compatible boards and threatened the opposing king on 43. The original move lost immediately on 24 possible boards, and both restricted searches still assigned it a higher average return. The disagreement persisted even though the sampler explicitly included dangerous boards. The next question is whether equal diagram weights systematically undercount actual king losses across *ordinary* moves, or whether these nine endings are part of the normal cost of taking risks. [Individual forecasts](../results/local-rc1-reply-challenge-review-2026-11-19-v1/cases.json) · [Greek Gift game](https://www.mit.edu/~6.7980/fow/?tab=arena&game=7fdo59pu)

## Were possible boards understating danger in actual games?

A second Sketch5 study replayed all 2,527 moves Fogitos v5 actually played in the 50 eligible arena games. At each decision it calculated the fraction of its compatible boards on which the played move left its king capturable. It also separated an attack that was already present from one the move created. It tested other legal moves for zero immediate risk whenever the played move had positive risk. Every forecast was sealed before the independent audit joined it to the actual position and action outcome. [Protocol](../benchmarks/plans/local-submitted-v5-field-hazard-2026-11-19-v1.json) · [Native study](../results/sketch5-submitted-v5-field-hazard-2026-11-19-v1/summary.json) · [Independent per-move audit](../results/local-submitted-v5-field-hazard-review-2026-11-19-v1/summary.json)

| Fraction of unpruned boards exposing our king | Played moves | Expected immediate losses | Observed immediate losses |
| --- | ---: | ---: | ---: |
| Zero | 1,883 | 0 | 0 |
| Above zero through 1% | 45 | 0.20 | 0 |
| Above 1% through 5% | 66 | 1.84 | 3 |
| Above 5% through 20% | 63 | 6.51 | 10 |
| Above 20% | 16 | 5.74 | 5 |
| **All unpruned decisions** | **2,073** | **14.29** | **18** |

The difference was +1.79 actual losses per thousand decisions, with a 95% opponent-cluster interval from −1.97 to +5.27 across thirteen opposing teams. Ten of the eighteen losses occurred in the 5–20% risk band, but the higher-risk band also contained moves worth playing. Eleven losses followed newly created attacks (10.02 expected), and seven allowed existing attacks to persist (4.27 expected). The evidence is insufficient for scaling up every board’s king-risk penalty.

Of the 190 exact decisions with any immediate danger, 85 had a legal alternative safe on every board. The original move lost the king nine times and survived the next reply 76 times. Survival says nothing about what the alternative would have earned in those 76 games or positions. The thirteen-team panel covers both wins and losses. It is still a sample of v5’s chosen actions, which cannot establish the value of unplayed moves. [Counts and safe witnesses by turn](../results/local-submitted-v5-field-hazard-review-2026-11-19-v1/cases.json)

After compression the primary replay seed supplied a nonempty sample for 364 additional moves, with 1.10 losses expected and three observed. Its sample was empty on 90 played moves, none immediately losing. The original server used a private seed; replay emptiness does not prove it used a fallback in the live game. Across all represented turns the score was 15.39 expected losses against 21 observed. These measurements are useful benchmarks for a history-weighted forecast on a fresh field cohort. They do not change the checkpoint decision.

An exploratory split gives a more specific hypothesis. In the 85 exact decisions where v5 accepted some risk *and* had an entirely safe alternative, uniform counting predicted 3.44 losses and nine occurred. In the other 105 risky decisions it predicted 10.85 losses and nine occurred. We noticed the split after seeing this cohort. In the separate 54 historical Linux fork positions with a safe alternative, only one original move immediately lost, against 2.02 predicted. These opponents and positions differed. We registered a check on the next 100 eligible v5 arena games with outcome-independent enrollment. The fork and arena samples stay separate. [Exploratory comparison](../results/local-submitted-v5-field-hazard-review-2026-11-19-v1/avoidable-risk-and-linux-forks.json) · [Prospective protocol](../benchmarks/plans/prospective-submitted-v5-avoidable-risk-2026-11-19.json)
