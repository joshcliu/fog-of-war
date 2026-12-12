# Planning Black’s second move through an exchange

The player is submitted Fogitos v7 on both sides. Black prepares a one-use follow-up when its ordinary search chooses to take a visible White knight, bishop, rook or queen with its own knight, bishop, rook or queen. The first capture stays fixed across three branches. All three continue to a terminal game outcome. The 48 origins comprise 24 natural starts and 24 fresh four-ply openings with the 180+2 clock. [Registered protocol](../benchmarks/plans/sketch5-v8-exchange-plan-2026-11-25-v1.json)

| Branch | What Black pays and plays |
|---|---|
| Ordinary | Plays v7 with its ordinary clock. |
| Paid control | Pays the measured planning time and plays ordinary v7 on its next turn. |
| Prepared | Pays the same cost. After White moves, Black can use the prepared reply if the exact two private observations and the legal menu agree. |

Black takes up to 32 weighted histories from its own completed tree. For each hypothetical White private history it uses the solver’s White strategy, mixed with 10% uniform legal play. For histories the solver hasn’t explored it uses a uniform legal distribution. It explicitly enumerates White’s possible replies, groups the resulting positions by both observations Black would receive, and allocates up to one extra second to pricing Black’s legal follow-ups. It prices the most likely recapture and nonrecapture groups first when both exist. A single Black response must work across the boards in each group. It uses the frozen depth-one evaluator and fog terminal values. A deadline keeps complete groups; it discards a partly priced group. The plan changes a decision only if its advantage over the fresh v7 move is at least 0.02 in the evaluator’s normalized game-value units. [Planner](../benchmarks/v8_exchange_plan/planner.hpp) · [Private lookup and build](../benchmarks/v8_exchange_plan/method.py)

The two paid branches share the first capture, White’s actual reply, its search, and Black’s ordinary search on its following turn. If the plan changes that move, we clone both players and run both actions from identical clocks, trees and future random streams. If the plan abstains or agrees, the identical path is scored once for both arms. The ordinary branch begins with the same states and seeds, pays no planning charge, and plays independently. A timed ordinary branch can choose a different White reply. [Runner](../benchmarks/v8_exchange_plan/study.py)

## What the responder can see

I replayed the original 192 v7 games, taking each color’s first qualifying exchange per game. White had a legal recapture in 129 out of 191 replies and took it in 111 (86%). It declined 18 available recaptures. In the other 62 cases it had no recapture. From all 80 nonrecaptures, 11 took something elsewhere and 69 were noncaptures. Black recaptured in 118 of 128 comparable opportunities when White initiated the exchange (92%). This is a descriptive comparison on the archived games. [Both sides’ private decision records](../results/local-v8-exchange-response-archive-2026-11-25.json)

In archived origin 4 Black played `23…Bxf3`. White could recapture on f3 with a rook, queen or pawn. White instead used its rook on d3 to capture the Black queen on d8. Its submitted search assigned probability one to `Rxd8`. In origin 88, White answered `15…Nxd3` with `Rxe8`, taking a rook and opening an immediate attack on the Black king. White could also have recaptured with its queen. These are observable tactical consequences and recorded search choices. Black’s planner only has its own forecast of White at decision time. [Archive analysis](../benchmarks/v8_exchange_plan/white_responses.py)

## Completed Sketch5 forks

All 48 starts finished. Forty-five reached the qualifying exchange. Every arm used frozen v7 as White. The audit reconstructed all 106 distinct terminal continuations, including three games that never enrolled. There were zero forfeits. The registered test required positive paired lower bounds both against ordinary play and against the time-matched control. [Terminal scores and intervals](../results/sketch5-v8-exchange-plan-2026-11-25-v1/result.json) · [Independent replay and White-response audit](../results/local-v8-exchange-plan-audit-2026-11-25.json)

| Black branch | Points on 45 enrolled games | Prepared branch’s paired advantage and 95% interval |
|---|---:|---|
| Ordinary v7 | 18.5 | +1.1 percentage points (−13.3 to +15.6) |
| V7 with the planning cost charged | 19 | 0.0 percentage points (−8.9 to +8.9) |
| V7 using the prepared move | 19 | Reference |

The median preparation charge was 0.282 seconds. Black matched the exact private observations on 34/45 decisions. In 16 it already wanted the prepared move, five had a margin too small to switch, and 13 changed. Relative to the time-matched control, three outcomes improved, three worsened and seven stayed the same among those 13 switches. The remaining 32 games each share the identical terminal continuation across the two paid arms.

White could recapture in 33/45 positions and did so in 29. It declined four available recaptures and had none available in 12. Across all 16 nonrecaptures White took another piece three times and made a noncapture 13 times. The model included White’s eventual move in 42/45 forecasts, which measures coverage and includes the uniform component. Its recapture probabilities summed to 24.1 expected recaptures versus 29 observed. Mean squared probability error (Brier score, lower is better) was 0.097 versus 0.233 for always using the historical rate of 111/191. Matching White’s exact move was unnecessary for stored-plan reuse if several moves gave Black the same private observation.

Origin 41 illustrates what Black can miss. After `17…Bxa3`, White could take back with its rook on a1. It played `18.Bxe8` instead and took a Black rook. White’s v7 search assigned the move probability one on its seven compatible boards. Black’s prior forecast assigned that move 0.11%, and the new Black view had no prepared continuation. Both paid branches lost. Origin 36 shows a different failure: Black gave the actual `Nxg3` recapture 77%, yet its prepared `…Bd7` lost where ordinary `…Qd6` won. In origin 31 Black forecast `Bxe5` with 90%, and its prepared `…Rfe8` turned a loss with `…Bc8` into a win. Single paired games illustrate mechanisms; the strength estimate uses all enrolled origins. [Origin 41](../results/sketch5-v8-exchange-plan-2026-11-25-v1/forks/41/receipt.json) · [Origin 36](../results/sketch5-v8-exchange-plan-2026-11-25-v1/forks/36/receipt.json) · [Origin 31](../results/sketch5-v8-exchange-plan-2026-11-25-v1/forks/31/receipt.json)

On actual White recaptures the prepared branch gained 1.5 points over its time-matched control from seven switches. On other replies it lost 1.5 from six. These are exploratory subgroups defined after White moved. Submitted v7 remains the playing checkpoint. A distinct next experiment could use the forecast before the first capture to compare the proposed trade with a quiet alternative when White can capture elsewhere. For the reply evaluation, include White’s highest-value practical countercapture in each of its own simulated private histories. Use separate seeds and measure whether *declining the initial trade* wins games. This experiment kept that first trade fixed.
