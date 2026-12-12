# Can our search predict the next capture we actually play?

Frozen Fogitos v5 remains the submission checkpoint. Four-ply private-policy simulations anticipated too many follow-up captures and scored below two-ply estimates when choosing between the same first moves. The earlier 128-root candidate already grows its tree to its deadline subject to a memory guard. It reached a median 20,023 nodes and 620 solver passes, tied v5 at 12/24 and scored 10.5/24 against its matched parent. [Memory growth matches](memory-growth-match-results-2026-11-18.md)

## Comparing the first moves

The experiment arose because the short-term exchange gains in 256 earlier continuations disappeared mainly through our later captures elsewhere. For each candidate move we now simulate an opponent reply, our response and their next reply. Each simulated actor gets its own private view and legal menu. The frozen policy can decline a capture, play a quiet move, or attack a target elsewhere. Both horizons start with exactly the same sampled worlds, root weights and opposing reply draws. The two competing actions receive the same random quantiles. A completed pass over every world and both moves produces a decision that can be retained when later work misses the 400 ms allowance. The research harness measured completion times, including hypothetical work after that cutoff. A live deadline adapter would still need separate verification. [Registered inputs and method](../benchmarks/plans/sketch5-private-followup-rollout-2026-11-18-v1.json) · [Implementation](../benchmarks/exchange_choice/followup_rollout.py)

| Archived first-move pairs | Original v5 | Two plies | Four plies | Four plies with all samples completed |
|---|---:|---:|---:|---:|
| Exchange positions vs v5, out of 64 | 21.5 | 24 | 21.5 | 23.5 |
| Exchange positions vs Memory Growth RC4, out of 64 | 22.5 | 23 | 21.5 | 22.5 |
| Full-menu positions vs v5, out of 20 | 11 | 11.5 | 10 | 10.5 |
| Full-menu positions vs Misty Resolve, out of 20 | 10.5 | 10 | 11.5 | 11 |

Actual games supply the points for each already-played first move. Across 42 distinct seed families the timed four-ply rule scored 64.5/168, the two-ply rule 68.5/168, and the native rule 65.5/168. The family-paired four-minus-two difference was −2.38 percentage points (95% interval −5.06 to −0.30). Completing every draw in both arms gave 67.5 and 68.5 respectively. The 32 exchange positions had already been studied and their historical zero-error gate had failed on one legal checkpoint returned late. The other ten positions were also previously inspected. These are descriptive first-move comparisons using 336 archived continuations. No new full games or submission qualified. [Previous cohort audit](learned-exchange-choices-2026-11-18.md) · [All scores, timings and choices](../results/local-private-followup-rollout-2026-11-18-v1-review.json)

On Sketch5, the two-ply rule finished all four draws within 400 ms on 34/42 positions and at least one on 40/42. The four-ply rule completed all four on 7/42 and at least one on 31/42. Median complete times were 0.275 s and 0.781 s. Both models were already loaded. The job used 24 CPU workers. [Resource receipt](../results/sketch5-private-followup-rollout-2026-11-18-v1/resources.json)

## Which moves did v5 really make?

We selected one searched turn per game from a separate Wide Refinement vs frozen v5 archive. Removing both colors of any seed sharing an origin or eight-ply opening with the first-move panels left 70 games and 35 families. From v5's actual first move and private sampled boards, the model forecast a 25.0% chance, on average, of making a capture other than an immediate recapture on its next turn. This happened 9/70 times (12.9%). Two games ended before the next v5 move. Predictions were saved before reading the subsequent actions. Mean squared probability error was 0.1195 versus 0.1149 using the other families' event rate. The paired 95% interval for improvement was −0.0413 to +0.0350. [Frozen Sketch5 forecasts](../results/sketch5-private-followup-rollout-2026-11-18-v1/forecasts.json)

A postgame check let the same model see the actual private position when v5 next moved. The mean predicted probability fell to 17.3% and error fell to 0.0818. The paired 95% interval for the error reduction was +0.0131 to +0.0621. The move was legally available on 59 turns and taken on nine. In game 659117113, White played b4–b5. From that point the rollout estimated a 52.9% chance of a later capture elsewhere. Black replied Nc6–d4. White then had no such capture and played a2–a3. The audit reconstructed the legal menus from each player's observations and reconstructed the event labels independently from piece changes. Five Mac reruns reproduced Linux forecast values to within 6 × 10⁻⁹. [Replay from White's seat](http://127.0.0.1:7980/?game=results%2Fsketch5-wide-refine-confirm-2026-11-17-v1%2Fwide%2Fpopulation-659117113-black%2Fgame%2Freplay.json&ply=56&view=white) · [Private-menu audit](../results/local-private-followup-rollout-2026-11-18-v1-attribution.json)

## How much did the hidden board and opponent reply each matter?

The second Sketch5 run enumerated every legal opposing reply on every logged search board for the same 70 positions. It independently replaced either the sampled starting board with the actual board or the predicted reply with the move the opponent actually made. For the latter, it kept every sampled board supporting that move, weighted by the frozen private policy's probability of playing it. Giving the model both inputs reproduced the probability computed from the genuine private history to within 3.4 × 10⁻⁸ on all 70 turns. One real reply was absent from every root. The comparison below uses the remaining 69 turns across 35 families. [Registered postgame diagnostic](../benchmarks/plans/sketch5-followup-oracle-2026-11-18-v1.json) · [Exact integration and probabilities](../results/sketch5-followup-oracle-2026-11-18-v1/conditions.json)

| Information supplied after the game | Error predicting our later capture | Paired 95% interval for error reduction from baseline |
|---|---:|---:|
| Sampled boards and modeled opposing replies | 0.1196 | — |
| Actual board and modeled opposing replies | 0.1107 | −0.0094 to +0.0310 |
| Sampled boards and the actual opposing reply | 0.0865 | +0.0087 to +0.0574 |
| Actual board and actual opposing reply | 0.0824 | +0.0122 to +0.0625 |

On these turns, the sampled worlds supported 69/70 replies actually played. Supplying the reply produced the larger measured reduction in forecast error. This comparison concerns a specific event on nonempty searched turns. It does not estimate the impact of belief exhaustion, identify the best legal play, or give Fogitos advance knowledge of a reply during a real game. [Paired analysis](../results/local-followup-oracle-2026-11-18-v1-review.json)

## Next playing hypothesis

Use the larger search to distinguish opposing replies that erase our planned attack from replies that leave it available. On each private root, group the opposing legal continuations by the pieces we could capture on our next turn, including the group where no capture survives. Estimate group probabilities from the actor's history using archived search policies and actual private replies as training signals. Include quiet replies. Select representatives within groups by their learned conditional probability and give each group its estimated mass in search. Against the frozen private reply model and a uniform draw, test whether this improves the probability assigned to the actual next tactical menu on new opening and opponent families. Keep root boards, wall clock and publication rules matched. Only a change that improves those forecasts and actually changes timely legal choices earns fresh balanced games against frozen v5 and the 128-root parent. The postgame oracle figures quantify the room available in the forecast; match points will determine whether any of it transfers to play.
