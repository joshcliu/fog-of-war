# Testing a 32-board plan against 96 more worlds

Fogitos 32+96 Private Search RC1 keeps v5's native decision while it builds an alternative. V5 selects its original 32 boards and commits a move. On the first eligible turn in each ten-ply window between plies 16 and 95, the experimental player samples 96 more distinct boards from the same current private belief. It compares the native move with the highest-valued alternative that passed the original king-safety check. The first 32 boards produce a legal continuation for each pair of observations the player could receive. The next 96 check how those continuations perform against other compatible boards. The player retains each completed decision and allows 50 ms to return it. Its opponent model uses simulated private sightings. The referee’s board is available only in the subsequent audit. [Player entry point](../benchmarks/strategic_options/residual_player.py) · [Preregistered experiment](../benchmarks/strategic_options/residual_clock.json)

## What broadening the search changed

Sketch5 completed four safety games and 96 normal 180+2 games without a forfeit. The observation-collection build played v5's moves against v5 and Misty Resolve and logged 1,482 qualifying 128-board samples in the normal games. The independent timing test excluded short games and previously used openings or seeds, leaving 134 turns in 26 games. It used each turn's actual remaining allowance after the native move and delivery overhead. [Collection receipt](../results/sketch5-residual-clock-origins-2026-11-17-v1/review.json) · [Timing and selection](../results/sketch5-residual-clock-choices-2026-11-17-v1/review.json)

| Measured on Sketch5 | Result |
|---|---:|
| Median remaining allowance before the delivery reserve | 3.13 s |
| Median elapsed when the 32-board policy completed | 0.74 s |
| Median elapsed when the 128-board check completed | 1.21 s |
| Completed both stages | 125/134 turns |
| Retained the 32-board decision | 3/134 turns |
| Retained the original v5 move before either stage finished | 6/134 turns |
| Missed delivery reserve | 0/134 turns |

Across completed checks, a median 2.7% of the additional boards’ modeled nonterminal reply mass produced an observation pair absent from the original panel. For the remaining mass the player could reuse the continuation it had already worked out.

The wider check changed 15 decisions. Eleven changes restored v5’s original move. Four selected the alternative that the 32-board search had declined. For example, with Black at ply 17 against v5, the 32-board lookahead chose …b5. Checking the other worlds restored v5’s …O-O. Neither move immediately exposed the king on the actual board. The opponent’s played reply, d5, followed castling in the source game. Its alternative needs a separate continuation. [Sealed move choices](../results/sketch5-residual-clock-choices-2026-11-17-v1/selection.json)

Among the 125 completed broad checks, the half of turns closest to the 32-board switching threshold contained 11 reversals in 62 decisions. The other half contained four in 63. This is an exploratory split. The paired continuations test whether reversals won points before we spend effort predicting when to run the check.

After sealing the choices, we compared the samples with the referee's position. The true piece placement appeared on 13/134 original panels and 25/134 broad panels. Of 133 observed opponent replies, 125 were legal somewhere on the original panel and 132 on the broad panel. Both samples detected the one case in which a proposed first move would have allowed immediate king capture on the real board. These figures measure which positions and replies were represented in the samples. The probability of the reply and exact membership in the complete belief are separate questions. [Independent postgame audit](../results/local-residual-root-support-2026-11-17-v1/review.json)

## Paired continuations

Nine disagreements had distinct seeds and openings. Seven were White decisions and two were Black decisions. Each origin gets both first moves, both frozen opponents and two fresh paired seeds, for 72 terminal continuations. Both first moves pay the same measured time, and subsequent hero moves use v5. The preregistered three-per-color minimum already limits this comparison to descriptive evidence. [Continuation plan](../results/sketch5-residual-clock-choices-2026-11-17-v1/returns-plan.json)

All 72 continuations reached a terminal result, with 4,324 verified plies. Against v5, the deep move scored 12.5/18 and the wider choice scored 6/18. Against Misty Resolve they scored 7.5/18 and 10/18 respectively. Pooled over opponents, the wide-minus-deep difference was −11.1 percentage points, with a 95% interval of −29.2 to +5.6 resampling origins. In the Black castling example, both frozen-v5 opponents retreated their bishop from a4 to b3 after …b5, and Black castled on its next turn. Both of those continuations won for Black. Both immediate-castling continuations lost. The bishop on a4 had been hidden from Black. [Terminal receipt](../results/sketch5-residual-clock-returns-2026-11-17-v1/review.json) · [One paired …b5 continuation](../results/sketch5-residual-clock-returns-2026-11-17-v1/branch-0021/moves.jsonl) · [Immediate castling with the same seed](../results/sketch5-residual-clock-returns-2026-11-17-v1/branch-0016/moves.jsonl)

## When v5 ran out of boards

The observation build had zero current boards on 62 of 4,737 turns in 11 games. It scored 1.5/11 in those games and 49/85 in the others. The comparison conditions on a downstream event, so difficult positions could account for part of the association. Fifteen of 18 empty-board episodes eventually recovered. All three that persisted to the end were Black losses. In one, Black still had 164 seconds and a one-pawn material lead when the published pool went from ten to zero. Nine emergency moves later it was 12 points behind. [All episodes](../results/local-residual-root-support-2026-11-17-v1/depletions.json)

A separate local feasibility test tried to recover from an archived 128-board sample two to eight plies before each onset. It replayed only the bot’s observations and known own moves and allowed 500 ms per scheduling order. Four episodes lacked a recent qualifying sample. Of the 14 with a sample, neither depth-first nor breadth-first traversal found a surviving suffix. Depth-first exhausted all candidates on 13 and hit the deadline on one. Breadth-first exhausted 12 and timed out on two. This inspected cohort is development evidence. For the 13 exhausted depth-first trials, spending longer on the same roots and same suffix cannot add a compatible path. [Sealed paths and stopping reasons](../results/local-residual-depletion-witnesses-2026-11-17-v1/sealed.json)

A private-only replay audit traced the first impossible sighting in 13 of 14 supplied episodes. In 11, the closest successor differed from the observed view on just one square. In the game where Black still led by a pawn, the saved panel from ply 43 became impossible at ply 47, before v5 reported zero current boards at ply 49. At the failing observation, 60 surviving parents produced 2,951 candidate moves. None matched the sighting. The closest candidates agreed everywhere except e1, where Black saw a white rook. Some candidates put the white king on e1 and others left it empty. A recovery generator could use that specific new sighting to look for older legal enemy rook trajectories, then verify every intervening private observation before admitting a board. [Per-observation contradictions](../results/local-residual-depletion-witnesses-2026-11-17-v1/contradictions.json)

### Next recovery comparison

The next candidate should start from the most recent earlier checkpoint that still contains alternatives, and give priority to legal hidden-move sequences that could explain the first contradictory sighting. In the e1 example the rook's origin stays unknown. The generator must allow multiple origins and verify the entire private transcript from the checkpoint, including intervening sightings and our known moves. A candidate board needs an auditable legal path from a verified ancestor. The near match on e1 supplies a search target only.

Compare ordinary replay and sighting-guided replay from the **same earlier checkpoint**, with the same clock charge and fresh private histories. This separates the benefit of guiding the search from the benefit of rolling back farther. Measure time to the first verified board, whether its descendants stay compatible for two further turns, and what move each policy plays after paying for recovery. Use replay truth only after choices are sealed. The previous clock-banked replay already recovered 10/14 cases in a different cohort, so recovering something in isolation is an insufficient test. [Earlier clock-banked recovery experiment](banked-belief-recovery-2026-11-14.md)

## Running the player without PyTorch

The research archive embeds the learned opponent mover as a 1.29 MB NumPy model alongside v5’s Linux runtime. Across 128 private move menus the largest observed reply-probability difference from PyTorch was 0.00000051. All 16 completed search stages on eight previously exposed positions chose the same move. The first packaging attempt missed a private observation tracker dependency. The second archive bundles the two chess-rule functions needed by the tracker, and its archived code passed all eight move-delivery checks with the platform-local native library. [Portable model check](../results/local-portable-private-replies-2026-11-17-v1/review.json) · [Archive replay check](../results/local-residual-search-player-2026-11-17-v2/archive-replay-check.json)

A separate optimization batched eight opponent predictions on one CPU thread. Across 16 paired measurements on the same eight exposed positions, the decisions stayed identical and the median paired runtime fell by 12.7%. The protocol required 15% to proceed to Linux timing. [Batching experiment](../results/local-batched-private-replies-2026-11-17-v1/review.json)


Sketch5 reproduced all 50 uncompressed model arrays byte-for-byte. The first two Linux verification attempts stopped on a difference in NumPy ZIP headers. The final build matched the complete expected Linux manifest, all other package files, all 16 replay-stage choices, and the frozen/off/on opening wire. The Linux research artifact has SHA-256 `15fe74ce751a7fde5bd9d51ad9dafee973c55e3eebff01da669dca33af7621f5`. [Linux verification](../results/sketch5-residual-portable-player-2026-11-17-v3/review.json)

### Live games from the Linux ZIP

The standalone package played two 30+0.5 games and two 180+2 games against frozen v5. All ended on the board. At the short clock the candidate drew as White and lost as Black, using the native move on all 89 decisions. At the normal clock it won as White and lost as Black. Across those 122 decisions it completed eight wider checks before the deadline, changing the v5 move once as White and three times as Black. These four games exercise the package and its clock. [Original attempts](../results/sketch5-residual-live-contract-2026-11-17-v3/attempts.jsonl)

The original verifier rejected both normal-clock traces because it expected the native king guard's first choice to equal the final move. A separate postgame verifier checked the native choice, independently reconstructed the permitted alternative from the completed guard's risk counts and values, checked the solver threshold and deadline for each stage, and compared the actual final move with the referee wire and replay. Both games passed those checks on their original traces. The original audit failure is preserved. [Independent audit and game scores](../results/local-residual-live-stage-audit-2026-11-17-v1/review.json)
