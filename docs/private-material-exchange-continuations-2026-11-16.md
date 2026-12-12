# Can Live Belief save material early enough to win?

In nine losses to deployed Fogitos, Live Belief fell behind by the value of a rook or more and stayed there. The question is whether a move it could actually choose before that loss earns extra game points. The candidate starts from the frozen Linux Live Belief RC1 and its native search. It prices a candidate move, an opposing capture or promotion anywhere on the board, and a possible recapture. Each player must use the same response whenever its simulated private observations are identical. A player can also decline further exchanges at the current material value. This three-ply approximation omits quiet threats. [Selector](../research/private_material_exchange.py) · [Design recorded before screening](../benchmarks/plans/private-material-exchange-2026-11-16-v1.json)

The alternative must be among five moves supported by native search, cost at most 0.25 of the native action value, have no greater immediate sampled king danger, and gain at least one pawn on average over the sampled boards. The comparison keeps the actual multiplicity of each sampled board. It uses only the bot's private information and its prior search. The true board is available to the referee and to later analysis of the finished game.

## What was visible before the material loss

The selector changed one of the nine known losing decisions. In six of nine, at least one of the sampled boards permitted the actual reply with the same pieces on the capture squares. Only twice could the bot see the attacking piece on its square after it made its move. These cases were selected from losses. Their frequencies do not describe all games. [Nine private decisions and referee reconstructions](../results/local-private-material-exchange-2026-11-16-v1/development-swing-audit.json)

* When White played `b3b5`, the pawn on a6 took the rook on b5. One of 32 sampled boards contained that exact capture. On the true board the short exchange calculation priced a five-point improvement from a different move. Across White's actual sample, the most attractive alternative gained less than half a pawn over the original move.
* After Black moved `e5h5`, White's queen on f4 captured Black's queen on d6. Black could see the white queen on f4 after playing its move. None of the 32 original search boards represented that exact capture. The new line of sight arose too late to change Black's move.
* When White played `h2g3`, all 32 roots contained Black's capture `h4g3`. The selector switched to `h2b8` with a private estimated advantage of 2.5 pawns over the played move. This known loss was reserved as a development example.

Six of the nine recorded turns had a fully enumerated belief with no earlier truncation. For each, we started at an earlier complete private sample, replayed our own actions and observations, and reproduced the final number of distinct full FENs, including their move counters. The recorded search roots were all members. A separate referee check found the actual position in all six. The three other turns had truncated histories, so we only report their recorded search roots. [Full-set audit and counts](../results/local-private-material-exchange-2026-11-16-v1/full-belief-swing-audit.json)

| Move | Played reply | Full boards permitting the reply after a live first move | Played search roots permitting the recorded capture |
|---|---|---:|---:|
| b4a5 | g2g1q | 1 / 2 | 1 / 2 |
| h2g3 | h4g3 | 37,226 / 38,064 | 32 / 32 |
| c6e4 | e1e4 | 32 / 461 | 0 / 32 |
| g4g5 | c2b1q | 624 / 6,984 | 1 / 32 |
| c3b3 | a4b3 | 24,074 / 30,551 | 22 / 32 |
| d6f4 | f3f4 | 12 / 161 | 2 / 32 |

On `c6e4`, a genuinely represented threat disappeared between enumeration and search. The true-board three-ply exchange calculation also priced the best legal first move equal to the played move there. Including the reply would give the solver better information. Whether it could exploit that information requires looking further ahead. On `h2g3`, sampling more worlds could add little to evidence the search already had. Fractions in the table describe uniformly counted engine worlds and do not estimate how likely an opponent is to choose the move.

## Matched experiment

Separately, the selector examined games against Auxiliary Recovery and Misty Opening without seeing outcomes. It found an alternative in 43 of 48 games. The frozen test used the first qualifying decisions from 12 distinct opening and seed families, balanced by color. It also included the one qualifying development case and kept its results separate. Selection took about 40 ms at the median and 76 ms at the 95th percentile on the local machine. [Supply and timing](../results/local-private-material-exchange-2026-11-16-v1/supply.json) · [Every frozen first move, origin, seed and Linux package](../benchmarks/plans/sketch5-private-material-exchange-2026-11-16-v1.json)

From each position the referee restores both private histories, clocks and prior repetitions. It forces either the original or proposed move and gives both moves the same clock charge. After that, the focal player runs the unchanged Live Belief package until a referee result. Each action faces both deployed v5 and Live Belief, twice with paired random seeds. This yields 96 independent-test continuations nested within 12 positions, plus eight continuations of the known loss. A full-game playing candidate also has to pay for running the selector on every eligible turn. [Match runner and independence checks](../benchmarks/material_exchange/study.py)

## What happened in the 104 continuations

All 104 reached a referee terminal. Independent replay verified 5,730 plies and 208 player exits. In the 12 held-out positions the original move scored 16/24 against v5 and 15.5/24 against Live Belief. The proposed move scored 12/24 and 11/24 respectively. The paired difference was −17.7 percentage points (95% opening-family interval −22.9 to −12.5). Eleven positions lost points and one tied. The eight runs of the previously identified loss all ended in losses for White, including all four after the proposed change. [Independent replay](../results/sketch5-private-material-exchange-2026-11-16-v1/independent-review.json) · [Points by opponent](../results/sketch5-private-material-exchange-2026-11-16-v1/review.json)

The rule bought an average 0.71 pawns of material after two plies across all 48 held-out pairs. By six plies the difference was −0.02. At 12 plies it was −0.64 among the 45 pairs with both games still live. For example, in origin 010 Black could see a white pawn on c5. Its search favored the quiet bishop move d6–e5, and its immediate king-risk count was zero for both choices across 317 boards. The exchange rule chose to capture on c5. The quiet move won all four continuations. The capture earned 2.5/4. In a paired v5 game after the quiet move, White's rook took the bishop on e5 and Black's knight recaptured the rook. These continuations show how the two plausible moves played out under this particular population. [Paired material and position outcomes](../results/sketch5-private-material-exchange-2026-11-16-v1/material-outcomes.json) · [That game](../results/sketch5-private-material-exchange-2026-11-16-v1/branch-0060/moves.jsonl)

The material override failed the registered gate against both defenders. The tested research checkpoint remains [Live Belief RC1](../dist/fogitos-live-belief-rc1.zip). A distinct next use of this evidence is to extend native search through the reply to a tempting capture and let its equilibrium solver value the resulting line.
