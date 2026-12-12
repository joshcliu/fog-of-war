# Predicting which attacks survive an opponent's reply

Fogitos's new opponent model improved estimates of the pieces we would be able to capture on our next turn. The improvement replicated. It changed few first-move rankings when we supplied identical search boards and integrated every legal reply. Frozen Fogitos v5 remains the submission checkpoint. The arena lists that archive as version 4. At 13:15 UTC on November 18 it ranked 26th of 63 with a 1667 rating. Fifth place was 1971. [Official leaderboard](https://6s890.lids.mit.edu/api/leaderboard) · [Dated public response](../results/local-tactical-reply-arena-rank-2026-11-18-v1.json) · [Archive identity](submission-composition-2026-11-13.md)

## What was trained

Each possible opponent ranks legal replies from the board it can see. We added features measuring whether a move takes the king or a valuable piece out of a visible attack, how much material remains exposed, and whether the mover itself is left undefended. Unknown squares are treated as open and as blocked in two sets of features. We fitted ten coefficients on 4,817 searched decisions from 288 games, starting from the frozen legal-move probabilities. The resulting policy mixes the two distributions equally. It can favor a quiet defense. The training targets were the moves the native search actually played. [Features and reply selection](../benchmarks/exchange_choice/tactical_menus.py) · [Fitted model](../results/sketch5-tactical-reply-menus-2026-11-18-v1/model.json)

For each candidate hidden board we applied the focal player's first move and enumerated all legal enemy replies. The prediction target is the exact set of opposing pieces the focal player could capture next, identified by role and square. An empty menu and terminal wins, losses and draws are separate outcomes. The grading pass independently reconstructed these labels from the player's own observations and compared them with the referee. All decision inputs came from the focal player's previously sampled boards and the simulated responder's own observations. Lower Brier scores indicate more accurate probability forecasts.

| Reply calculation | 348 decisions, 63 seed families | 208 separate decisions, 38 seed families |
|---|---:|---:|
| Uniform legal replies, integrated | 0.7094 | — |
| Ordinary model, four replies per world | 0.6476 | — |
| Learned model, four replies grouped by resulting capture menu | 0.6356 | — |
| Ordinary model, every reply integrated | 0.6334 | 0.6930 |
| Learned model, every reply integrated | **0.6263** | **0.6839** |

In the first 126 games, the exact learned distribution improved over the ordinary one by 0.00718 (seed-paired 95% interval +0.00435 to +0.01027), with a positive point estimate for each of four opponents. Grouping four representative replies improved over the ordinary four-reply calculation on average but regressed against Misty Resolve. That playing proposal failed. In the 76-game replication the exact calculation improved by 0.00916 (+0.00503 to +0.01366). All four opponent groups improved, although the independent Resolve cell had only five qualifying turns. The model and weights were frozen throughout. Each Sketch5 job used 32 CPU workers. [First protocol and controls](../benchmarks/plans/sketch5-tactical-reply-menus-2026-11-18-v1.json) · [First grades and opponent breakdown](../results/local-tactical-reply-menus-2026-11-18-v1-review.json) · [Independent protocol](../benchmarks/plans/sketch5-exact-defensive-replies-2026-11-18-v1.json) · [Replication](../results/local-exact-defensive-replies-2026-11-18-v1-review.json)

## What happened when the model chose a move

We implemented two controllers with the same 400 ms extra allowance. Each compared v5's choice with its best eligible native alternative, using the same ordered draws of up to 32 boards. A published result requires complete estimates of both moves on the same prefix of at least eight roots, or all roots when fewer exist. Within a root we integrate every legal enemy reply. Both controllers value the resulting position with the same pair of frozen private value estimates. One uses ordinary reply probabilities, the other uses the new defense-aware probabilities. [Deadline-aware controller](../benchmarks/exchange_choice/exact_reply_player.py)

Across 175 eligible positions, the fitted controller published on time on 165, evaluated a median 12 roots and exceeded the 450 ms outer check zero times. The ordinary controller published on 172 and evaluated a median 13 roots. The controllers disagreed six times on the clock and once when both were allowed to finish all their boards. None of the six timed disagreements reproduced in the fully integrated comparison. The median full-work shift in the estimated difference between the first moves was 0.00063 expected points. In the sole full-work switch, the estimated advantage of Rf1–e1 over Bc1–d2 crossed the 0.03 decision threshold from 0.0299 to 0.0334. Both timed controllers kept Bc1–d2. The prespecified decision test failed. [White's actual private position](http://127.0.0.1:7980/?game=results%2Fsketch5-king-posterior-games-2026-11-17-rc1%2Frelease%2Frelease-population-misty-opening-461117310-white%2Fgame%2Freplay.json&ply=30&view=white) · [Every scored position and publication](../results/local-exact-defensive-replies-2026-11-18-v1-review.json)

## How much would a perfect reply forecast buy?

In 336 archived continuations, both first moves had already been played from each of 42 origins, twice against each of two opponents. I scored both moves using their observed opposing replies, then joined those scores to terminal returns. For 160 of the 168 matched pairs, both replies had support from the player's roots. In the others the comparison kept the unconditional modeled choice. These are retrospective, diagnostic points from changing the first move, with ordinary native v5 in control thereafter. One historical cohort had already failed its operational gate. The resulting scores cannot qualify a release.

| Inputs and decision rule | Points out of 168 |
|---|---:|
| Original v5 move | 65.5 |
| Fitted reply model averaged across all replies and sampled roots | 70.5 |
| True starting board, modeled replies | 69 |
| Sampled boards, actual opposing replies supplied | 65.5 |
| True starting board and actual opposing replies supplied | 64 |
| V5's actual subsequent private search value after the observed reply | 65.5 |

Supplying the actual replies changed 48 of 168 choices, with a paired difference from the ordinary fitted expectation of −2.98 percentage points (95% interval −7.74 to +1.49). It improved forecasts of what we would *see* in the previous study. Here the question was whether the scorer preferred the line we would *win*. The genuine ensuing v5 search supplied 322 native values and four observed terminal outcomes. Ten branches lacked a usable native value. Using the other seed's reached search as an independent estimate scored 67.5/168. The results give no reliable advantage to conditioning a short value comparison on a single future reply, even when that reply is known. [Related previous result](private-followup-rollouts-2026-11-18.md) · [Counterfactual forecasts and matched returns](../results/local-reply-value-oracle-2026-11-18-v1/review.json) · [Values from actual reached private searches](../results/local-reached-search-values-2026-11-18-v1/review.json)

## Using predicted moves to weight hidden boards

On 64 further archived games, we tested a different use for the same model. Starting from up to 128 recorded search boards, we applied Fogitos's played move and enumerated every legal opposing reply. We kept successors that reproduced both of our subsequent private observations. Each hypothetical defender saw only its own side of the board. Every method shared the same compatible successors. We sealed forecasts for every hidden square before scoring against the replay. This measures one belief update. The input roots omit the history of earlier repetitions. [Protocol](../benchmarks/plans/sketch5-defensive-belief-update-2026-11-18-v1.json) · [Sealed forecasts](../results/sketch5-defensive-belief-update-2026-11-18-v1/receipt.json)

Of 192 scheduled positions, 16 never reached the phase, ten ended before another decision and two lacked a usable search draw. Three of the 164 remaining positions had no compatible successor. Among the other 161, ten had a single distinct hidden placement. Across the 151 positions where weights could distinguish placements, mean hidden-square Brier error was 0.20585 for equal weight per distinct chess state, 0.20671 for equal weight per legal reply from each root, 0.20042 for the existing move model and 0.20034 with the defensive correction. The correction's gain over the existing model was 0.00008 (paired 95% interval −0.00012 to +0.00034). It missed the criterion for adding the correction to a persistent belief. The fitted weights did beat equal weight per state on this panel, by 0.00551 (interval +0.00150 to +0.00967). [Scoring and coverage](../results/local-defensive-belief-update-2026-11-18-v1-review.json)

To locate where candidates disappeared, a separate postgame audit took nested random prefixes of the same recorded boards in each position. It checked the true piece placement before our move, then checked if any compatible reply from any root could generate the true placement two plies later. The positions and actual first moves were fixed. An exact placement match still leaves room for different castling rights and en passant states. The full-draw results reproduced all 164 independent coverage labels.

| Maximum initial boards | Initial placement represented | Actual next placement reachable | Reached from another starting placement |
|---:|---:|---:|---:|
| 32 | 65/164 | 72/164 | 7 |
| 64 | 77/164 | 86/164 | 9 |
| 128 | 88/164 | 100/164 | 12 |

Across these positions, whenever the starting placement was represented, at least one continuation also represented the reached placement. In 61 cases we ended with a nonempty draw whose hidden placements all differed from reality. In 62 of the 64 total misses, Fogitos reported retaining more boards than the trace recorded. We cannot tell from those traces whether its larger collection included the truth. A partial match may still contain everything needed to choose a move. [Nested audit](../benchmarks/exchange_choice/grade_support_origin.py) · [Per-position counts](../results/local-defensive-belief-support-origin-2026-11-18-v1.json)

### Next experiment

On fresh paired private histories, instrument the same engine to record the full current belief once, before sampling any search roots. For each snapshot, separately grade the full collection, a uniform draw of 32, and a uniform draw of 128. Record true placement and whether the pool covers the opponent's actual immediate king-capture threats or recaptures after each legal candidate. Keep the referee side solely in the offline grader. This directly separates a belief-generation failure from a sampling failure and a harmless square mismatch. If the larger collection contains missing tactical outcomes, compare a 32-root sampler that preserves distinct threats with uniform 32 at the same clock. If the collection itself lacks those outcomes, direct the next experiment at rebuilding plausible histories upstream. Preserve the known mixed results from previously increasing root counts and the earlier study of support for the opponent's move. [128-root matches](memory-growth-match-results-2026-11-18.md) · [Opponent move support](defender-reply-support-2026-11-18.md)
