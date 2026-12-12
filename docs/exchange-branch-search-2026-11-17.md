# Which hidden boards change a decision?

Frozen Fogitos v5 remains the playing checkpoint. Exchange-aware root selection and selective expansion changed six of 37 choices and missed the advancement requirement. The median root count stayed at 32. The candidate read only the mover’s private history and the same two candidate moves as its controls.

## The matched comparison

The prototype enumerates whether either move permits an immediate king capture or a materially profitable capture of a rook or queen, including the best safe recapture on that square. For more than 256 current boards, one random draw of 256 discovers scenarios and an independent draw of 256 estimates their frequencies. Each observed pair of outcomes gets a representative in the 32-board search, with its chance weight divided across its representatives. On smaller populations the class frequencies are exact. The optional expansion follows the opposing capture and expands the resulting position, so every legal response, including counterattacks elsewhere, is available to the native solver. All four arms share a 256-pass, 160-expansion work limit and use a single Stockfish thread. The private proposal and its extra work are outside any live game clock in this test. [Registered design](../benchmarks/exchange_branches/design.json) · [Native search implementation](../benchmarks/exchange_branches/search.py)

Local engineering tests distinguished a queen lost outright, a queen exchanged for a rook, and an equal rook trade. Native search expanded the recapture menu on both queen examples. On the ordinary anchor, decisions, per-world value checksum and tree size reproduced the unwrapped solver on Mac and independently on Linux. The first Linux registration mistakenly used a text description in the hardware resource field. It stopped before creating any case directory. The corrected manifest kept every seed, case, resource limit and decision rule. All 37 Linux cases completed. Two positions used the declared common abstention and kept the original move. [Examples](../benchmarks/exchange_branches/examples.py) · [Preflight failure](../results/sketch5-exchange-branches-2026-11-17-v1/failure.json) · [Runnable manifest](../benchmarks/plans/sketch5-exchange-branches-2026-11-17-v1-dispatch2.json)

All decisions were sealed before joining them to the two already-played first-move continuations. Each of 37 opening families had four matched seeds for each move against each opponent, giving 592 archived terminal games and 148 possible points per opponent. These positions had been used to test other hypotheses. This measures retrospective first-move selection.

| Move choice | Frozen v5 | Misty Resolve |
| --- | ---: | ---: |
| Original logged proposal | 71.5 | 69.5 |
| Uniform boards, ordinary search | 69.5 | 68.5 |
| Exchange-aware boards, ordinary search | 67.5 | 71 |
| Uniform boards, directed expansion | 69.5 | 68.5 |
| Exchange-aware boards, directed expansion | 67.5 | 71 |

On the same exchange-aware draws, directing the search increased completed expansions after the opposing capture from 46 to 144. That changed zero first-move choices. With uniform draws the increase was 45 to 123, also with zero choices changed. Choosing boards differently changed six decisions. These changes gained 2.5 points against Misty and cost 2 against v5. For example, choosing b7–b5 over Qd8–c8 in position 26 gained 1 point against v5 and 2.5 against Misty. In position 9, Ne7–f5 over Ne7–c6 cost 1.5 against v5 and broke even against Misty. Pooled against ordinary search the change was +0.17 percentage points, with an opening-paired 95% interval of −2.53 to +3.38. Against the original proposal it was −0.84 points in percentage terms, with interval −4.56 to +2.87. The combination failed the predeclared gate and earned no new full games. [All choices, game receipts and intervals](../results/sketch5-exchange-branches-2026-11-17-v1-dispatch2/terminal-audit.json)

## What the previous 100 full games say about sampling

A separate audit takes up to eight reached turns per player per game after ply 11 from the 100-game Wide Refinement versus v5 confirmation. A hash of game, seat and ply chooses turns without using outcome, move, or board. We reconstructed the referee board and checked what the actual logged roots would have warned about for the played move. The grade considers a safe opposing capture of a rook or queen with a net material gain through a possible same-square recapture. It prioritizes immediate king capture above material. Each seat's results describe its own reached positions. [1,593 sampled turns](../results/sketch5-wide-refine-confirm-2026-11-17-v1/material-witness-sample.json)

| Diagnostic on sampled turns | Wide (up to 128 roots) | Frozen v5 (up to 32) |
| --- | ---: | ---: |
| Actual heavy-piece opportunities | 18 / 797 | 12 / 796 |
| Such opportunities with at least one logged root | 15 | 12 |
| Root set contained the actual worst capture as its worst reply on some board | 12 / 15 | 11 / 12 |
| A private alternative improved the immediate tactical class on at least one root, worsening it on none | 8 / 15 | 10 / 12 |
| Fixed selection from that shortlist also cleared the actual opportunity | 7 / 15 | 10 / 12 |

Warning frequency alone gives a different picture. The wide bot had some material warning on 67 searched turns, and on 12 of those the referee board supported the opportunity. For v5, the corresponding counts were 57 and 11. The audit therefore supports both missing real dangers and reacting to dangers that exist only in hypothetical worlds. A shortlisted alternative surviving a short exchange does not establish higher winning probability. [Every private shortlist and referee check](../results/sketch5-wide-refine-confirm-2026-11-17-v1/material-witness-alternatives.json)

In game 659117112, all 66 of White's search boards warned about Bc1–f4 allowing a heavy-piece capture. Black played ...Bxa1, taking the rook. White answered Bxb8, taking a rook on the opposite side. After ...Nxf2 and Qxa1, White was two material units better off than before Bf4, although White eventually lost. Automatically saving the rook would skip that counterattack. Of 23 sampled opportunities where the opponent actually played the worst capture, three were followed by a capture somewhere else, and two had fully recovered their starting material after three plies. This is realized play. The unplayed choices still require matched games. [Replay at White's decision](http://127.0.0.1:7980/?game=results%2Fsketch5-wide-refine-confirm-2026-11-17-v1%2Fwide%2Fpopulation-659117112-white%2Fgame%2Freplay.json&ply=42&view=white) · [Actual continuations](../results/sketch5-wide-refine-confirm-2026-11-17-v1/material-witness-compensation.json)

The next experiment should generate an alternative from the entire private legal menu when it improves the immediate exchange on some boards and worsens it on none. Keep the original native move available. To distinguish a sound counterattack from a real hang, compare the two fog-aware plans through the next private observation, including replies away from the capture square, then rate the selected first move with fresh matched games to terminal. Select positions using only the private trigger, before seeing the game result, and include games where the opponent leaves the apparent opportunity alone. The earlier top-five-move material override already lost its independent continuation test. [Earlier selection rule and results](private-material-exchange-continuations-2026-11-16.md)
