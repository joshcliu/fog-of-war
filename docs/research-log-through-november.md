**Current research mission** — Build a target-specific challenger aiming for 85% of game points against frozen, submitted Fogitos v7. The earlier 60% points target remains a historical milestone. Future evaluation games use v7 as the sole opponent. Compare candidates and controls on the same openings in both seats, then replicate the strongest result on fresh openings.

November 29 — In a separate experiment against submitted v10, a one-ply tactical extension scored 12.5/24 at matched compute and missed its 15-point gate. Frozen replays traced the Crimson Fog Kc4 loss to a post-search switch away from Kc5. [Decision audit and strength screen](../results/sketch5-v10-tactical-extension-2026-11-29-v1/README.md)

November 27 — The three-arm whole-game study finished all 600 games against submitted v7 with zero forfeits or worker errors. Ordinary v7 scored 97/200 (54 White, 43 Black), always switching scored 93/200 (55.5 White, 37.5 Black), and the frozen points model scored 92/200 (58.5 White, 33.5 Black). The model trailed ordinary by 2.5 percentage points, with a paired 95% interval from −12.5 to +7.5, and trailed always switching by 0.5 points per hundred, interval −9 to +7.5. It missed the replication gate. The separate hidden-threat study completed 96 starts with 95.5/172 for the challenger against 88.5/172 for native on the 86 changed decisions. Its gain across all scheduled starts was 3.65 percentage points, interval −5.73 to +13.02, below its gate. Fogitos has handed off NUMA node 0 to another agent. Queued fork experiments use node 1. [600-game comparison](../results/sketch5-v7-points-override-600-2026-11-27-v1/result.json) · [Hidden-threat forks](../results/sketch5-v7-alias-attack-forks-2026-11-27-v1/result.json) · [CPU handoff](../results/sketch5-cpu-sharing-2026-11-27/handoff.json)

November 27 — The three-way private-search fork study is queued for Sketch5 behind the archive-paired points study. It compares one ordinary v7 choice, a uniform top-four draw and a value-weighted draw on 200 matched decisions. The local fixed-work replay reproduced 12 reference decisions and verified the readout in both seats. At registration zero strength games had started. [Move rule and study design](v7-target-response.md#sampling-among-v7s-four-highest-valued-moves) · [Queue receipt](../results/local-dispatch/sketch5-v7-top-four-forks-2026-11-27-v1/state.json)

November 27 — The next Sketch5 job will fork 132 archived v7 decisions on four matched future seeds each, up to 1,056 terminal continuations. We verified the original actions, views and clocks for all 132. Both colors are balanced in the 88-game development and 44-game held-out panels. Training and grading run automatically in order. At registration no forks had started. [Protocol and comparison with the frozen points rule](v7-target-response.md#testing-whether-archived-forks-improve-move-selection) · [Queue status](../results/local-dispatch/sketch5-v7-archive-paired-points-2026-11-27-v1/state.json)

November 27 — The three-arm 600-game points experiment is registered and queued for Sketch5 behind the 96-origin hidden-threat job. At registration it had zero games played. All arms share 100 new openings in both colors against submitted v7 at 180+2. The separate archive-trained value estimate reduced development continuation points from 93/190 to 85/190 and missed its gate. [Whole-game design and archive test](v7-target-response.md#testing-the-points-rule-in-whole-games) · [Live dispatch receipt](../results/local-dispatch/sketch5-v7-points-override-600-2026-11-27-v1/state.json)

November 27 — Sketch5 closed all 128 move-choice starts, with 504 continuations and zero forfeits. On the 16 held-out opening families the win-trained rule gained seven outright wins and the point-trained rule earned 33/62 against native v7’s 24/62. Only the points rule passed its gate for fresh games. A separate development-only test of 80% agreement among fitted models scored four fewer points than the original points rule. The separate 96-start hidden-threat test passed Linux parity and started on 15 lanes. The local line-plan selection stopped at 124/144 completed games, with zero forfeits among them. At the check its recorded parent had exited and the compute lock was free. [Move-choice evidence](v7-target-response.md#scoring-the-first-experiment) · [Hidden-threat launch](../results/remote-jobs/sketch5-v7-alias-attack-forks-2026-11-27-v1/request.json)

November 27 — Two hidden rook moves forced incompatible defenses in one of 22 held-out decisions. The attacker already won that game. A broader review of 600 archived games found three new immediate wins and five immediate wins given up in the 244-game assessment group, holding the recorded reply fixed. Each of the three attackers already won. Both tactical ideas stopped at their replay gates. [Private tactics and the 600-game survey](v7-target-response.md#can-two-indistinguishable-rook-moves-demand-different-defenses)

November 27 — The exchange specialist's capture trigger occurred in 1,078/1,200 archived v7 seats. Reaching 85% through it alone would require gaining 420 of the 533 available points. All eight sealed alternatives changed the defender's view. The 32-continuation Linux fork runner is prepared and its private wire check passed. Native and independent opportunity qualification are pending. [Ceiling, private audit and fork design](v7-target-response.md#how-often-can-the-exchange-specialist-affect-a-game)

November 27 — The exchange search found the historical knight fork from the entire legal menu. On 16 independently selected frozen-v7 private decisions it proposed eight alternative moves, four per seat. Its material floor improved by one in six cases and tied in two on the actual boards. The two original losses with changed moves were both White. Native qualification is queued. [Selection, scores and next gate](v7-target-response.md#does-the-exchange-search-transfer-to-v7-decisions)

November 27 — Across 600 archived v7 self-play games, seats facing standby already won 75 of 86. Converting the other 11 would add 0.92 percentage points across all 1,200 seats on those paths. A separate older loss supplied a profitable knight fork on 38 of 43 boards reconstructed from White's history. Two independent enumerators agreed on every endpoint. The 68-game v7 census is queued. The parallel line-plan study reached 37/144 timed Mac games with zero forfeits in those receipts. [Standby census and tactical case](v7-target-response.md#is-there-enough-to-gain-after-v7-enters-standby)

November 27 — In 200 archived paired v7 starts only two of 250 two-move opening plans had enough comparisons at both decisions. Neither gained points. A separate four-arm opening study stopped at its private-menu check. A concealed positional setup and a qualifying next move appeared on 0/64 recorded White histories and 2/64 Black histories. It played zero strength games. The persistent line-plan study reached 24/144 local timed games with zero forfeits in those receipts. [Methods and results](v7-target-response.md#can-two-early-moves-earn-more-than-either-alone)

November 27 — The private-history reconstruction of the first White line-plan loss found a clean queen capture on 224 of White’s 1,661 compatible boards. After White committed, Black could establish a six-point capture on all 165 of its own boards. The reverse tactic occurred on five newly offered pieces in a separate 47-game Linux archive against frozen v7. The side benefiting already won all five. The deliberate-offer study missed its gate. The 144-game line-plan study continues on its original settings. [Both seats and archive results](v7-target-response.md#what-each-seat-knew-about-the-queen-exchange)

November 27 — Two playable line-pressure plans passed the geometry and default-off private protocol checks. The 144-game local selection experiment is running at 180+2 on two lanes. It tests whether planning against v7's actual private search favors a stronger multi-turn policy than planning against ordinary search's predicted replies. Each plan continues making moves after a threat is blocked. The conditional held-out match uses unrestricted v7 in every opposing seat. [Policies and experiment](v7-target-response.md#playing-the-plan-after-the-defender-answers)

November 27 — In the held-out timed v7 archive the reply repeated in 42/55 early pairs with the same defender sight and 3/44 with a changed sight. Among 476 hypothetical setups matching a second, actually observed sight, zero made the different recorded reply newly lose a king or clean piece while the old reply would defend. Two late-game diagnostics also closed below threshold. Targeted root weighting prevented two additional immediate losses in one of 13 families. Invisible material opportunities appeared in eleven of 40 games, ten already won. All are diagnostics. [Sources, limits and next design](v7-target-response.md#how-much-does-the-defender-react-to-what-it-sees)

November 27 — Replaying the release-source defender on plausible private histories changed two of 22 early decisions. Across 44 previously played Linux continuations, the choices earned 18 points versus 20 using the native opponent forecast and 22 for the original moves. An independent 100-position test of inferring hidden boards from v7's private move tendencies improved placement log loss by 0.031 nats against a per-ply frequency control; the paired 95% interval crossed zero, and immediate king-risk prediction deteriorated. Both diagnostics missed their gates. [Results and the two changed moves](v7-target-response.md#private-history-study-outcomes)

November 27 — The local king-offer specialist finished at 10/24 against submitted v7's release source, versus 11½/24 for ordinary play against the same defender. The paired difference was −6.25 percentage points (95% interval −27.08 to +10.42), with zero forfeits or errors. It missed the screen. V7 took seven unguarded offers with its king and took none of nine guarded offers with its king. Separate private replays are testing target behavior at early decisions and a root-weight intervention at 13 same-sight threats. A 40-family survey asks whether hidden setups can instead win material in games with points left to gain. [Match, clocks and decisive moves](v7-target-response.md#complete-king-offer-match) · [Mechanism test](../benchmarks/plans/local-v7-reply-danger-transfer-2026-11-27-v1.json) · [Material survey](../benchmarks/plans/local-v7-same-sight-material-2026-11-27-v1.json)

November 27 — In the first eight paired seed blocks of the local match the king-offer specialist scored 6/16 and ordinary play scored 9/16, with zero forfeits. The defender declined all four guarded king offers created by the specialist and took three unguarded rooks and a queen with its king. Our side could already establish from its own pieces that those four destinations had no guard. A separate registered diagnostic uses the defender's private move history to distinguish possible opening boards. [Decisions, points and private guard check](v7-target-response.md#can-our-side-tell-whether-an-offer-is-even-guarded) · [Opening diagnostic](../benchmarks/plans/local-v7-inverse-opening-2026-11-27-v1.json)

November 27 — On two short opening histories a board-constrained reconstruction matched all defender transcripts and conditional weights for 18/18 requested positions. A single 128-trajectory forward sample per opening contained 9/18. A separate queued test will compare v7's simulated reply to a replay of the release-source defender on a plausible private history at 22 archived early decisions. Its outcome is terminal points under two continuation streams. [Reconstruction, limits and paired test](v7-target-response.md#replaying-the-defenders-private-history-inside-search)

November 27 — Across 40 separate opening families, 44 hidden alternatives would immediately beat v7’s recorded next reply. The attacking seats already won 12 of the 13 affected games. Converting every one would add at most one point across this panel. The fresh placement scorer ran on zero of those turns. An independent full-plan selector earned 26½/64 against 25/64 for ordinary choices in archived continuations, below its gate. The …c6 opening screen finished at 16/40 versus 19½/40, with zero forfeits, and neither queen-block continuation qualified. [Frozen tests, individual cases and limits](v7-target-response.md#using-the-opponents-placement-prior)

November 27 — In 300 v7 games, 11 of 47 nonchecking offers led the defender to take with a pinned piece and expose its king. A further 68 games across different opening families supplied one such loss in six offers. This missed the threshold for a dedicated policy. In the timed …c6 opening test, a single White observation history elicited four distinct replies in eight substitutions. The partial sample earned 4/8 versus 5/8 for the matched Black controls. [Private replies, geometry and outcome records](v7-target-response.md#when-v7-takes-with-a-pinned-piece)

November 27 — Grouping moves the defender sees identically reduced the number of opponent simulations needed from 4,706 to 1,882 on reconstructed private histories. A separate bounded evaluator matched all 72 exhaustive choices on historical trees with 44% fewer reply-distribution queries. Its transfer study is waiting for the existing v7 private-tree diagnostic. Choosing moves using two privileged full-game simulations earned 22½/52 on different streams, versus 19½ and 20 for the two fixed moves. Neither that selector nor pooling two sampled replies cleared its gate. [Evidence and follow-up](v7-target-response.md#sharing-opponent-search-across-our-candidate-moves)

November 27 — A private rule favoring moves that cover more possible opposing king squares scored 48/96 against 48/96 for the original fork choices. Across 224 separate games, predicting a missed check from the checker's current and prior visibility failed to improve on a table of legal defenses. A hidden bishop and knight produced identical Black inputs with sharply different consequences in one position, but switching occupants after the same pawn-obstruction signal on 300 archived games yielded zero new immediate wins against the recorded replies. [Matched games, prediction and replay findings](v7-target-response.md#can-looking-for-the-enemy-king-create-a-better-move)

November 27 — On 424 losing search decisions with a legal one-turn escape, v7's final move distribution included an escape six times. Strengthening its own preference for the most probable move on three mixed decisions missed its offline gate on a separate assessment split within the same archive. The estimated gain was 0.68 percentage points. The structural challenger instead evaluates plans against the defender's published choices conditional on what it can see. [Escape census and offline comparison](v7-target-response.md#which-escapes-survive-the-final-move-selection)

November 27 — In seven of 300 v7 games, a different move one turn earlier could have secretly guarded an offered piece and beaten the recorded king capture immediately. The attacking seat already won all seven. The narrowly defined setup missed its gate. A separate, whole-tree best-response diagnostic is queued on 16 development openings with paired terminal outcomes. [Exchange costs and setup audit](v7-target-response.md#what-happens-when-the-king-declines) · [Contingent search design](v7-target-response.md#choosing-an-entire-continuation-against-v7)

November 27 — Across 300 ordinary v7 games, the king captured an offered piece 46/186 times with every protector hidden and 1/43 times with a protector visible. In 27 of the 46 losses a safe reply existed. A queued private-view test and a conditional 48-game Mac comparison price king captures, other captures and refusals. Two independent archive readers stopped before their first forecast on a seat label. Their repaired studies verify both command lines and use fresh opening panels. [Replay example, policies and protocols](v7-target-response.md#what-v7-does-when-offered-a-piece-next-to-its-king)

November 27 — Counting distinct carried boards admitted three additional boards at two of 20 historical defender decisions. The defender made the same choices at all 20 under matched solver work. The Black …c6 private rule has entered its separate 40-game screen against ordinary v7 with 40 matched controls. A White continuation after a blocked queen attack has a conditional 32-pair terminal test, with the same two-move queen opening in both arms. [Carry comparison](v7-target-response.md#evidence-for-the-goal) · [White continuation protocol](../benchmarks/plans/local-v7-queen-block-games-2026-11-27-v1.json)

November 27 — The hidden-queen prior experiment passed its diagnostic gate. With the same completed tree and 512 additional solver updates, ordinary and placebo weights each yielded 33/48 safe replies. Increasing prior weight on the queen group yielded 48/48. White's new continuation study handles the two distinguishable blocks and accounts for both boards consistent with each of its private histories. [Causal comparison and continuation protocol](v7-private-shadow-replies.md#which-hidden-positions-does-v7-discount)

November 27 — The White opening substitution scored 11/24 versus 12½/24 for ordinary v7 on the same Mac seeds. White earned 5/12 in each arm and every game finished without a forfeit. The separate Black …c6 rule qualified for a prospective full-game screen on a modest archival association. [Results, color splits and next test](v7-private-shadow-replies.md#full-game-opening-substitutions-against-submitted-v7)

November 27 — Across 600 archived Linux v7 self-play games, 219 ended when normal search moved an unattacked king into capture while an immediate escape existed. In 111, all the attackers were already stationed on their squares and hidden. Before the winning side’s last move a private visibility-and-motion filter still allowed a median of 25 opposing king locations across those 219 cases. These counts motivate targeting likely destinations through reconstructed defender histories. [King-move and visibility audits](v7-target-response.md#squares-v7-chooses-for-its-king)

November 27 — Frozen v7 forced its modal move in 84.8% of 52,756 Linux search decisions. A whole-game specialist now estimates the effect of that rule on each simulated defender history. Applying it only after pooling histories made predictions worse on 159 recorded replies. The new per-history estimator is queued for 48 private forecasts, with a conditional 48-game two-arm screen at 180+2. [Measurement, player and gates](v7-target-response.md#modeling-the-releases-final-reply)

November 27 — The two current opening rules reach seats worth at most 74.3% combined even under perfect conversion on 300 archived natural-start Linux games. Adding every later exact one-board decision yields at most 84.6% after allowing for missing last-move diagnostics. A local 20-origin study is queued to test whether counting carried paths instead of distinct boards helps explain replies that lose to hidden attacks. All 20 source positions passed the identical-view and legal-move checks. [Opportunity audit and mechanism test](v7-target-response.md#evidence-for-the-goal)

November 27 — The queen-prior intervention is registered for 48 fresh frozen-tree comparisons. Across all 119 boards compatible with the queen-trap input, neither common defense allows White a positive immediate capture after a legal recapture. A Black study now uses the exact board known after 1.d4 d5 2.c4 and the 19 replies indistinguishable to White after …e6. In a separate historical check, 39 naturally discordant matched Linux seed pairs scored 18½ points after e4 and 20½ after d4. [Experiments and evidence](v7-private-shadow-replies.md#how-much-does-a-represented-threats-weight-change-the-defense)

November 27 — In the timed queen diagnostic the five unsafe replies occupied the five lowest ranks by prior weight on the queen board among 23 natural …d5 openings. All 23 included the queen. A separate frozen White substitution table passed its first positional gate on 50 historical games, with all 31 interventions changing 1.d4 to 1.e4. Its 48-game local screen uses 180+2. A Black opening diagnostic is queued separately. [Evidence, limits and protocols](v7-private-shadow-replies.md#which-hidden-positions-does-v7-discount)

November 27 — The two-move White queen opening won 22/24 four-round games against release-source v7. With ordinary search time it produced four immediate wins in 24 fresh starts, versus zero for ordinary White, below the required twelve. All 24 openings activated after repairing the research harness. On a separate timed readout the queen board appeared in all 24 searches. Five times the defender selected a move whose terminal loss on that board was already represented. The three-arm concealed-sequence fork test earned 18/30 versus 21½/30 for ordinary play. [Timed opening and search evidence](v7-private-shadow-replies.md#a-queen-attack-from-the-natural-start) · [Continuation evidence](v7-observation-equivalent-attacks.md#finding-a-playable-hidden-attack)

November 27 — In 150 same-seed pairs of timed Linux self-play from the natural start, Black opened with d5 in 292/300 games. White repeated its first move in 73/150 pairs. The new local study searches up to eight attacking moves against v7's own private-view replies, then plays independent games with the resulting private-history table. It is queued under the shared compute lock. The separate White knight study selected 2.b4 after 1.Nc3 d5 and is playing its held-out games. [Evidence and new design](v7-private-shadow-replies.md#how-repeatable-is-a-reply-from-the-timed-release)

November 27 — The 108-game Black opening comparison closed with 21/36 for …d5, 19/36 for …c5 and 21/36 for …c5 plus the conditional knight move. No arm forfeited. The predictable change in White's reaction transferred to fresh games, but the gain in Black points did not. In a separate offline archive study, reusing replies from identical defending histories improved the top-choice count from 280 to 294 across 687 decisions. The 0.027-nat improvement missed the 0.08 gate. The White Nc3 study is playing locally. A registered retrospective search will check whether a second hidden move could convert additional v7 games beyond the previous one-move census. [Opening games and reply forecasts](v7-private-shadow-replies.md) · [Two-move census](v7-observation-equivalent-attacks.md)

November 27 — The planner that simulated two replies using copies of v7 tied ordinary play on its 24-origin test and trailed the solver-reply planner by 2½ points. All 31 distinct terminal continuations passed audit. Only four of the 24 sampled panels contained the real board with the defender's full observation history. Opening experiments now isolate two situations where the players' private information can be enumerated exactly. A three-arm Black study separates …c5 from the follow-up …Nc6. A White study tests all 22 second moves after 1.Nc3 d5, then compares the frozen choice against ordinary play and two knight-opening controls. [Results and study designs](v7-private-shadow-replies.md#searching-the-opponents-next-two-replies)

November 27 — The frozen opening challenger scored 30/48 versus 24/48 for ordinary v7 on the fixed-work Mac build. White earned 14/24 in both arms. Black earned 16/24 versus 10/24, turning eight losses into wins and two wins into losses. The paired 95% interval for the overall gain was 0 to 22.9 percentage points, missing the strictly positive lower-bound gate. All 224 training and assessment replays passed independent checks. White's e4 occurred in 21/24 of the Black assessment games, compared with 30/100 across two timed Linux archives. A registered three-arm diagnostic separates the pawn break from the conditional knight move across e4, d4 and c4. [Evidence and protocols](v7-private-shadow-replies.md#scoring-whole-opening-plans)

November 27 — In 159 archived Linux forecast positions, 18 offered a capture of a non-pawn piece with no direct recapture on its destination. After accounting for material won on the preceding move, three offered a two-ply swing of at least three points. Ordinary v7 took all three. In one knight exchange, v7 assigned 0.88% to the actual pawn recapture but 64.8% to replies reaching the recapture square. These are retrospective measurements of available tactics. [Individual positions and mechanism](v7-target-response.md#why-train-against-the-binary)

November 27 — Reconstructing the defender's private history and querying v7 improved reply prediction by 0.464 nats on 32 held-out decisions (paired 95% interval 0.137 to 0.797). The first move-selection study stopped after a feature-reader error. The repaired study completed 24 fresh starts with zero forfeits, changed two moves and scored 0/2 on their continuations versus 0.5/2 for the ordinary choices. It missed qualification. An independent natural-start probe found no defender prior-mass collapse in 29 eligible surprise-move pairs. A whole-game search for target-specific opening plans is registered separately. [Source, outcome tables and experiment records](v7-private-shadow-replies.md)

November 27 — The first playable hidden-attack rule changed four of 176 local private decisions. Ordinary v7 scored 3/4 on their terminal continuations and the altered action scored 1/4, with zero forfeits. Both reversals were overlapping starts from one game. In one position 24 of 27 legal replies lost to the hidden queen move, yet the release-source defender chose one of them only once in 16 fixed-work replays. The 96-start Linux comparison is registered and awaiting connection. The separately queued policy-gradient dispatcher stopped before launch when SSH disconnected. [Results, exact replies and protocol](v7-observation-equivalent-attacks.md#how-frozen-v7-actually-answered)

November 27 — A structural audit found 20 moves across eight of 24 archived v7 control games where a different move would have given the defender identical private input and immediately beaten its recorded reply. Two of the eight were original losses and two were draws. This is a referee-assisted hindsight opportunity count. [Move-by-move audit and playable hypothesis](v7-observation-equivalent-attacks.md)

November 27 — Queued a whole-game policy-gradient specialist behind the one-decision fork collector. The Linux study assigns 384 games to training against frozen v7 and 96 fresh games to each of three assessment arms. The local private-protocol fixture records two changed decisions in 16. [Design, qualification and dispatch](v7-target-response.md#first-whole-game-learning-experiment)

November 27 — On 2,888 held-out historical v7 moves, the compact reply model trained on v7 reduced log loss 0.62% against the same model trained on its opponents. The registered threshold was 3%. Both used 3,963 training labels. The exact-v7 terminal fork experiment continues independently. [Model and private-input audit](v7-target-response.md#first-archived-reply-model-result)

November 27 — The owner revised the specialist target to 85% of game points. The running collector preserves complete W/D/L, so a [separate points analysis](../benchmarks/plans/local-v7-target-response-points-2026-11-27-v1.json) can fit and score the new objective from the same decisions. Its original win-only protocol remains a historical comparison.

November 27 — Registered the first target-response training corpus. The two branches share private histories, clocks and v7 target state. Two independent future streams per intervention test repeatability of win labels, with held-out opening families for evaluating the fitted move rule. [Specialist roadmap](v7-target-response.md) · [Sealed pilot](../benchmarks/plans/sketch5-v7-target-response-forks-2026-11-27-v1.json)

November 27 — Completed all 160 prospective v7 reply-forecast starts on 32 Sketch5 lanes. We graded 127 Black decisions and 32 White decisions, with zero forfeits or worker errors. The two-view blend missed its Black qualification threshold and scored worse than smoothing over legal replies. Of 127 White replies, 27 were absent from every positive-weight forecast path and another 42 were legal on at least one such path but received at most 1%. Among the 27 missing replies the median was 4,161 belief boards, 32 actual-history roots and two positive-weight forecast paths. These are decision diagnostics. [Study, example and complete results](v8-live-reply-forecasts.md)

November 27 — Completed the archived private-reply study on Sketch5. Across 100 Black and 100 White starts, the rule changed one move per color. Both changed a win to a loss, with zero forfeits or worker errors. Black's forecast matched White's most likely reply to the actual reply in 1 of 14 priced cases. RC2 and RC3 used the same Black worker as v7, while RC4's changed Black search lost 16.5 points per 100 against its paired control. [Replay findings and study results](v8-archived-private-reply-forks.md)

November 27 — Packaged Private Reply RC5 from White Sighting RC2. When White compares two candidate moves, the comparison branch now uses a reply chosen from the defender’s modeled private view. Both implementations use the original one-second search. Black runs submitted v7. The Linux archive reproduced byte for byte, all 62 member hashes were checked, and four private decisions per seat passed fixed-work parity. RC5 earned 5/8 safety points with zero forfeits. The ten checked replies matched the parent choice, so the study stopped before strength games. [Verified package](../dist/research/fogitos-v8-private-reply-rc5.zip) · [Design and thresholds](v8-private-reply-rc5.md) · [Latest receipt](../results/local-dispatch/sketch5-v8-private-reply-rc5-2026-11-27-v1/verified-2026-11-27T075502Z.json)

November 27 — The completed leaf-depth study enrolled 94 of 96 scheduled decisions. Stockfish depth one scored 49.5/94 and depth four scored 41/94. The paired change per scheduled origin was −8.85 percentage points (95% interval −17.19 to −0.52). Depth four changed 41 actions, saved six losses as wins and changed 15 wins to losses. The two remaining games ended before the fork. Neither arm forfeited. [Final score](../results/sketch5-v7-frontier-leaf-depth-forks-2026-11-27-v1/result.json)

November 27, 07:37 UTC — The four-way reply-search comparison against frozen v7 completed all 96 paired decisions, producing 131 distinct terminal continuations with zero worker errors or forfeits. Ordinary search scored 49.5/96, disagreement priority 48/96, deeper follow-ups 49/96 and both changes 51/96. The two changes together altered 19 moves and improved three outcomes (two losses to wins and one loss to a draw), while one win became a loss. All three improvements came as White. Deeper follow-ups raised the median count of positions where our next moves were expanded from 39 to 74. The marginal depth effect was +1.30 percentage points (paired 97.5% interval −1.56 to +4.17); reply priority was +0.26 (−2.60 to +3.13). Neither met the replication rule. [Final result](../results/sketch5-v7-disagreement-reply-depth-forks-2026-11-27-v1/result.json) · [Closed ledger](../results/sketch5-v7-disagreement-reply-depth-forks-2026-11-27-v1/forks-closed.jsonl)

The separate Stockfish leaf-depth comparison passed its Linux preflight. At 07:37 UTC, 90/96 scheduled origins had closed on 32 lanes, including two games that ended before the fork. Depth 1 scored 45.5/88 and depth 4 scored 37.5/88, with no forfeits or worker errors. With an eight-point deficit and six origins outstanding, depth 4 can no longer finish ahead in this comparison. [Partial ledger summary](../results/local-dispatch/sketch5-v7-frontier-leaf-depth-forks-2026-11-27-v1/field-20261127-073722Z.json)

November 27 — The nine-turn root decay study finished all 600 games. Gradual decay scored 74.5/200, an immediate switch to 64 scored 92.5/200, and an immediate switch to 256 scored 95.5/200. All three used every available retained board through own move nine. There were zero forfeits. Gradual decay missed its replication gate. [Final comparison](../results/sketch5-v8-nine-turn-root-decay-2026-11-27-v1/result.json)

November 27 — Queued an independent test of evaluator depth behind the reply-expansion study. At each of 96 fresh v7 decisions, both branches rescore the same existing leaves from up to 32 parent positions. Stockfish searches to depth one or four. Neither clone expands the fog tree, and each gets 64 fog-strategy updates before selecting a move. Distinct chosen moves play to the end from the same clocks. In the local White fixture the scores of 288 leaves led to different moves (b4–b5 or e3–e4). Both evaluations chose c4–b3 in the Black fixture with 582 leaves. These are implementation checks. [Protocol](../benchmarks/plans/sketch5-v7-frontier-leaf-depth-forks-2026-11-27-v1.json) · [Local fixtures](../results/local-dispatch/sketch5-v7-frontier-leaf-depth-forks-2026-11-27-v1/local-mechanics.json) · [Dispatch receipt](../results/local-dispatch/sketch5-v7-frontier-leaf-depth-forks-2026-11-27-v1/state.json)

November 27 — Registered 96 fresh private decisions at own moves 10, 14, 18 and 22 against submitted v7. Four clones of each v7 decision compare its ordinary expansion order, exploration of replies where two plausible moves disagree across hidden boards, one additional ply of our responses to plausible opponent replies, and both treatments. Each gets the same 128 successful move-list expansions and 64 solver updates. Each distinct chosen move gets one shared-state terminal continuation from equal clocks. The intervention is off-clock and the test measures the value of its current move. Both local private replay checks passed. Sketch5 passed the two-color qualification and admitted 32 lanes. At 07:06 UTC the first three eligible positions gave each arm 2/3 points with zero forfeits. [Study protocol](../benchmarks/plans/sketch5-v7-disagreement-reply-depth-forks-2026-11-27-v1.json) · [Queue](../results/local-dispatch/sketch5-v7-disagreement-reply-depth-forks-2026-11-27-v1/state.json) · [Local replay checks](../results/local-dispatch/sketch5-v7-disagreement-reply-depth-forks-2026-11-27-v1/local-mechanics.json)

November 27 — The nine-turn opening search study launched on Sketch5. All three policies target every distinct retained board through their ninth decision. The challenger reduces its root target geometrically to 64 by move 30. The two controls switch immediately to 64 or 256 on move 10. All three keep eligible search branches and use the same refill sampler, clocks and openings against frozen submitted v7. Six safety games precede the 600-game field. [Protocol](../benchmarks/plans/sketch5-v8-nine-turn-root-decay-2026-11-27-v1.json) · [Live receipt](../results/local-dispatch/sketch5-v8-nine-turn-root-decay-2026-11-27-v1/state.json)

November 27 — The 256-root RC4 solver-only extension finished 400 games against frozen v7. Ordinary RC4 scored 104/200 and refined RC4 scored 80.5/200. Refined minus ordinary was −11.75 percentage points, with an opening-paired 95% interval from −20.5 to −3.0. All games finished with zero forfeits. Across 9,162 refined turns the median rose from 25,020.5 to 70,769.5 passes and the immediate move changed 270 times. The 120/200 qualification rule failed. Both arms used ordinary eligible-tree carry and 256-root refill throughout. The separate eight-own-move opening census was absent from both. [Result](../results/sketch5-v8-rc4-clock-refinement-2026-11-27-v1/result.json) · [Replay audit](../results/sketch5-v8-rc4-clock-refinement-2026-11-27-v1/terminal-score-audit.json)

November 27 — Launched a matched retest of Wide Sighting RC4 on Sketch5. In the archived qualification, the median RC4 search used 256 roots and completed 26,041 strategy updates in 2.091 seconds after construction. Submitted v7 used 32 roots and completed 60,972 in 1.100 seconds. The challenger adds up to four clock-charged seconds to refine the tree built during the ordinary RC4 turn, with identical root refill, expansion settings and White sighting. Eligibility requires a real choice and enough time remaining. It records the original and final actions using the same random draw. All four qualification games finished with 1/4 point and zero forfeits. Across 196 searched turns, median completed passes increased from 24,651 before the extension to 71,170.5 afterward. Seven moves changed under the coupled draw. Both colors activated. The strength panel admitted its first 56 games and schedules 200 per arm against v7, paired by opening seed and color. [Historical work counts](../results/local-dispatch/sketch5-v8-rc4-clock-refinement-2026-11-27-v1/historical-work.json) · [Registered comparison](../benchmarks/plans/sketch5-v8-rc4-clock-refinement-2026-11-27-v1.json) · [Dispatch](../results/local-dispatch/sketch5-v8-rc4-clock-refinement-2026-11-27-v1/state.json)

November 27 — The matched 32-versus-256 root comparison finished all 64 opening decisions on Sketch5. Each arm used 64 solver updates. Increasing the root target changed 22 moves. At identical continuation clocks, 256 roots scored 12/22 versus 14/22 for 32, with zero forfeits. Across the 64 scheduled opportunities the paired difference was −3.1 percentage points (95% interval −12.5 to +6.25). Neither direction qualified for replication. [Result](../results/sketch5-v8-matched-width-decisions-2026-11-27-v2/result.json) · [Protocol](../benchmarks/plans/sketch5-v8-matched-width-decisions-2026-11-27-v2.json)

November 27 — Wide Sighting RC4 completed its 400-game qualification panel. RC4 earned 91/200 against submitted v7 (49.5/100 as White, 41.5/100 as Black). On the same starts the designated v7 self-play seat earned 118.5/200 (60.5 White, 58 Black). RC4 scored 45.5%, opening-paired 95% interval 38.75–52.25%. RC4 minus the matched control was −13.75 percentage points (95% interval −22.5 to −4.75). The candidate earned 44.5/100 on natural starts and 46.5/100 after four prescribed plies. All 400 replays and seat assignments passed the score audit with zero forfeits. The 120/200 qualification gate failed and the independent repeat did not run. [Final scores](../results/sketch5-v8-wide-sighting-checkpoint-2026-11-27-v1/result.json) · [Terminal replay audit](../results/sketch5-v8-wide-sighting-checkpoint-2026-11-27-v1/terminal-score-audit.json)

November 27 — Packaged Wide Sighting RC4 for prospective evaluation against submitted v7. Both colors preserve compatible-board updates and carried search, refill toward 256 roots, and allow a second search window. White directs a portion of the original window toward replies that depend on what the opponent sees. Black uses ordinary expansion. White scored 122/200 in its earlier isolated test versus 110/200 for ordinary expansion (paired difference +6.0 percentage points, 95% interval −2.5 to +14.5). On separate matched Black starts, ordinary refill scored 99/200 and extra refill 94.5/200. The new archive was rebuilt locally with identical bytes and all 62 member hashes verified. Sketch5 reproduced the archive digest, matched the per-seat fixed-work outputs on eight private decisions, and passed all four safety games with zero forfeits. Both search extensions and White’s sighting expansions activated. The first 40 of 400 fresh 180+2 fixtures were admitted on 40 four-thread lanes, with 200 candidate games and 200 matched v7 controls scheduled. A qualifying package must repeat on disjoint starts. [Candidate archive](../dist/research/fogitos-v8-wide-sighting-rc4.zip) · [Sealed protocol](../benchmarks/plans/sketch5-v8-wide-sighting-checkpoint-2026-11-27-v1.json) · [Dispatch](../results/local-dispatch/sketch5-v8-wide-sighting-checkpoint-2026-11-27-v1/state.json)

November 27 — Audited 118 terminal games from 59 paired opening decisions against frozen submitted v7. Of 64 scheduled decisions, four missed enrollment and one exceeded the 24 GiB fork-family limit and remains unscored. Every recorded divergence began with Fogitos. The two copies shared 155 subsequent v7 replies until they diverged. Spending the same 128 expansions and 64 updates before the observed reply scored 33/59, versus 31/59 after. White scored 17/30 either way. Black scored 16/29 before and 14/29 after. Both arms had zero game forfeits. The opening-paired 95% interval for after minus before, allowing either outcome at the failed origin and expressed per scheduled decision, was −17.2 to +11.7 percentage points. The replication gate failed.

Waiting increased median expansions on the history that occurred from 48 to 126. It turned eight losses into wins and ten wins into losses. The immediate move changed in 11 pairs (+1 point for waiting), while later divergences accounted for −3 points across the other 48. In the 27 matched three-decision controls, 13 before/after pairs and eight identical-policy pairs chose different moves. Those controls show how much ordinary timed search can change subsequent play. [Combined results](../results/sketch5-v8-shared-replies-remainder-2026-11-27-v1/result.json) · [Independent replay audit and examples](../results/sketch5-v8-shared-replies-remainder-2026-11-27-v1/replay-audit.json)

November 27 — Registered 64 fresh opening pairs against submitted v7 to isolate changes initiated by the candidate. On identical moves, the two branches share the same v7 response and clock charge; at the first different candidate move, the live opponent state is cloned and both games continue independently. The research binary and off-clock grant of 128 expansions and 64 updates are pinned from the previous reveal study. Thirty-two origins also compare two identical copies of the early-search policy for up to three own decisions. [Protocol](../benchmarks/plans/sketch5-v8-shared-opponent-replies-2026-11-27-v1.json) · [Dispatch](../results/local-dispatch/sketch5-v8-shared-opponent-replies-2026-11-27-v1/state.json) · [Two unstarted openings and missing-outcome bounds](../benchmarks/plans/sketch5-v8-shared-replies-remainder-2026-11-27-v1.json)

November 27, 01:38 UTC — Completed all 32 opening pairs on 32 four-thread Sketch5 lanes against submitted v7, with 64 audited terminal continuations, zero exclusions, zero forfeits and zero worker errors. The same own move and v7 reply preceded both continuations from identical clocks. Both actors expanded 128 move lists and completed 64 strategy updates. Spending the grant before the reply earned 17.5/32 (White 10.5, Black 7); focusing it using the two newly available private views earned 20.5/32 (White 10.5, Black 10). The opening-paired difference was +9.4 percentage points, 95% interval −12.5 to +28.1. The registered replication criterion failed. Off-clock grants took a median 0.180 and 0.199 seconds, respectively, with maxima of 31.03 and 30.49 seconds.

Waiting concentrated a median 124.5 expansions on the realized private history versus 33 for early preparation. The immediate return move differed twice, both as White. In 30 pairs that played the same return move, v7 had the same next private observations and bank; it chose a different move immediately in eight. In 12 of 16 Black pairs, v7 was the first player to diverge. Thus the Black gain is a lead with substantial continuation noise. A future mechanism test could reuse one timed v7 response and its clock charge for as long as the preceding moves and private inputs still match, isolating differences generated by the candidate’s carried search. [Results](../results/sketch5-v8-reply-reveal-timing-2026-11-27-v2/result.json) · [Independent replay audit](../results/sketch5-v8-reply-reveal-timing-2026-11-27-v2/replay-audit.json)

November 27 — Registered 32 fresh paired opening decisions against submitted v7 to test when to spend a fixed grant on a committed move. One copy expands before v7 is asked to reply. A second copy uses the two private observations after that same reply to focus its expansions on compatible paths in the same retained tree. Both must open exactly 128 move lists and finish 64 solver updates. The two continuations then resume from identical clocks. The grant runs off-clock so that iteration count and early termination do not vary between schedules. We measure where the work lands and score both branches to terminal positions. The first Linux qualification stopped before field games when the historical move f6e5 immediately exposed Black’s king. The amended fixture checks that terminal exclusion explicitly and tests the two live branches from ply zero of the same transcript. The field and search code are identical. [Amended protocol](../benchmarks/plans/sketch5-v8-reply-reveal-timing-2026-11-27-v2.json) · [Original failure](../results/sketch5-v8-reply-reveal-timing-2026-11-27-v1/failure.json) · [Amended dispatch](../results/local-dispatch/sketch5-v8-reply-reveal-timing-2026-11-27-v2/state.json) [Protocol](../benchmarks/plans/sketch5-v8-reply-reveal-timing-2026-11-27-v1.json) · [Dispatch receipt](../results/local-dispatch/sketch5-v8-reply-reveal-timing-2026-11-27-v1/state.json)

November 27, 00:58 UTC — The fixed-work opening study finished all 32 origins on Sketch5. One had no eligible positive-weight frontier to expand. In the 31 enrolled forks, both branches received the same 128 new move lists and leaf scores and completed exactly 64 solver iterations. One saw everything before the first update, the other received eight successive batches. Both resumed from identical clocks against submitted v7. The median solve took 0.076 seconds each; the slowest took 16.61 seconds all-at-once and 16.47 seconds alternating. Median total node visits were 1.46M and 1.43M respectively.

Alternating scored 15.5/31 and all-at-once 14.5/31 with zero forfeits. The paired difference per scheduled decision was +3.1 percentage points (95% interval −17.2 to +25.0). On 30 first return turns, the actual opponent reply had a prepared follow-up 25 times with alternating and 26 with all-at-once. Restricting to the 21 identical own moves and opponent replies, both covered 19. The immediate move changed twice. In White fork 18, all-at-once chose d4 and won, and alternating chose Nf3 and lost. Both Black moves won in fork 7. The primary gate for replication failed. The frozen binary, tree and leaf-value fingerprints, 64-update receipts, fork clocks and all 62 terminal replays were verified. [Fixed-work protocol](../benchmarks/plans/sketch5-v8-matched-solver-order-2026-11-27-v1.json) · [Paired results](../results/sketch5-v8-matched-solver-order-2026-11-27-v1/result.json)

November 27, 00:45 UTC — The equal-clock three-way fork study completed 93 continuations from 31 of 32 fresh decisions, with zero forfeits. Alternating expansion and solving scored 15.5/31 against submitted v7, fixed wide-and-deep scored 17/31, and wide scored 11/31. Alternating and fixed deep both had a follow-up to 27/31 actual replies; wide had 21/31. Their median solver update counts were 1,257, 288 and 1,344 respectively. Alternating minus fixed deep was −4.7 percentage points per scheduled origin (paired 95% interval −25.0 to +15.6). Alternating minus wide was +14.1 points (−4.7 to +34.4). Neither the points gate nor the 90% coverage gate passed. This study tests whole schedules under the same clock. The separate fixed-work experiment isolates when the solver receives identical new nodes. [Results](../results/sketch5-v8-interleaved-opening-forks-2026-11-27-v1/result.json) · [Replay audit](../benchmarks/v8_interleaved_opening/audit.py)

November 27, 00:07 UTC — Completed the paired wide-and-deep opening pilot against submitted v7. Both branches inherited the same tree, private histories and clocks, spent one extra second on one of own moves four through seven, then played to the end. Of 32 scheduled decisions, 31 produced forks. One common opening search hit its deadline before the fork. Wide scored 15.5/31 and wide-and-deep 13/31, with zero forfeits in 62 continuations. Deeper search turned five losses into wins, six wins into losses, one win into a draw and two draws into losses. The paired change per scheduled decision was −7.8 percentage points (95% interval −21.9 to +6.3). The three immediate move changes all preserved their paired game outcome. White scored 11/16 wide and 7/16 deep. Black scored 4.5/15 wide and 6/15 deep. These color splits are exploratory.

On the first return turn, wide-and-deep already had a follow-up to the actual opponent reply in 28/31 cases and wide did in 22/31. Among 21 pairs that played the same move and received the same reply, the counts were 19 and 15. The deeper branch opened a median 561 sets of follow-up moves. Median complete strategy updates fell from 655 to 156. This allocation missed the gate for a larger match. A future fork could test whether reserving enough time to incorporate new leaves into the strategy preserves the preparation gain. [Fork protocol](../benchmarks/plans/sketch5-v8-wide-deep-opening-forks-2026-11-26-v1.json) · [Paired outcomes](../results/sketch5-v8-wide-deep-opening-forks-2026-11-26-v1/result.json) · [Reply audit](../benchmarks/v8_wide_deep_forks/audit_replies.py)

November 26, 23:38 UTC — The 64-lane opening timing comparison stopped after its first 64 games. All 29 White fixtures passed the postgame audit. All 35 Black fixtures failed the comparison between the decision trace and the referee move. On ply 2 the audit looked up Black decision 2, although Black had just made decision 1. Re-indexing the archived traces with `(ply + 1) // 2` matched all 1,731 logged Black moves and preserved all 1,470 White matches. A read-only repeat of the full move/clock/coverage audit passed all 64 saved fixtures with zero forfeits. Partial scores from those fixtures were 17.5/30 for the bank taper and 14.5/34 for the eight-turn policy. The accepted ledger is White-only, and the 64-fixture subset is incomplete across opening pairs. The 2,800-game cutoff study was already dispatched with the same index. Re-audit the original fixtures from their saved moves and clocks before interpreting either study or resuming unplayed fixtures. [Timing audit](../benchmarks/v8_opening_taper/study.py#L66) · [Cutoff audit](../benchmarks/v8_carry_cutoffs/study.py#L69)

November 26 — The 400-game opening timing comparison and 2,800-game time-by-root study are queued for up to 64 simultaneous games each. At 22:48 UTC the Sketch5 allocator found 64 disjoint four-thread groups across all 256 logical CPUs with 910 GiB available and its existing 48 GiB reserve. The 400-game seat-memory job had already allocated 40 groups and scored 102 games. The two original waiting studies had played zero games. Their replacement manifests preserve every fixture and candidate setting, including the conditional 400-game confirmation. [Opening timing execution manifest](../benchmarks/plans/sketch5-v8-opening-bank-taper-400-2026-11-26-v2.json) · [Time-by-root execution manifest](../benchmarks/plans/sketch5-v8-carry-cutoffs-2800-2026-11-26-v2.json)

November 26 — Queued a 2,800-game time-by-root experiment against submitted v7. Test 4 seconds, 16 seconds and the bank taper alone at 256, 4,096, 16,384 and unrestricted compatible roots. Existing carry is exempt from the admission limit. Two additional cells deliberately discard eligible subtrees after measuring them while preserving private history and the belief pool. All 14 configurations share 100 new two-color seed blocks at 180+2. On one private replay the 4s-only policy covered 17,122 boards out of 32,096; 4,096-root controls found 94 eligible paths and retained 94 versus zero. A single qualifying policy automatically faces 200 new games against v7 with 200 matched anchor games. [Study protocol](../benchmarks/plans/sketch5-v8-carry-cutoffs-2800-2026-11-26-v1.json) · [Native replay](../results/local-v8-carry-cutoffs/w.json) · [Dispatch](../results/local-dispatch/sketch5-v8-carry-cutoffs-2800-2026-11-26-v1/state.json)

November 26 — Queued the bank-dependent opening census behind the seat-memory comparison. The earlier full-search arm finished own move eight with a median 159.1 seconds and had already searched the actual next reply in depth in 125/200 games on that move. Across the study 23 games crossed below 10 seconds and earned 3.5 points. The new candidate broadens on any free turn for up to half the spendable bank scaled by the fraction of the initial clock remaining. A partially completed census proceeds to strategy refinement. In a local private replay it covered all 1,264 boards on move nine with a full bank, and on a different turn used 17,241 of 32,096 boards with a 40-second clock. Two hundred games per policy against submitted v7 compare taper versus the fixed eight-turn policy on the same starts. [Turn-by-turn audit](../results/local-v8-opening-taper/historical-review.json) · [Protocol](../benchmarks/plans/sketch5-v8-opening-bank-taper-400-2026-11-26-v1.json) · [Queue](../results/local-dispatch/sketch5-v8-opening-bank-taper-400-2026-11-26-v1/state.json)

November 26 — Froze a new candidate that models the opponent’s private opening history as White and uses reversible search-depth reduction in both colors. A fresh 400-game test is queued behind the active four-arm study. Each assignment plays submitted v7 on both sides of the same 100 seed blocks. The reverse assignment also measures both uniform parent policies. The parent results used to choose the rule are exploratory. [Protocol](../benchmarks/plans/sketch5-v8-seat-memory-400-2026-11-26-v1.json) · [Verified seat routing](../results/local-v8-seat-memory-qualification/private-parity.json) · [Dispatch](../results/local-dispatch/sketch5-v8-seat-memory-400-2026-11-26-v1/state.json)

November 26 — The eight-move census finished at 105.5/200 versus 101.5/200 for time-matched 256 roots. The actual next move was searched in depth on 1,145/1,400 returns versus 499/1,400. The paired score difference was +2.0 percentage points (95% interval −8.0 to +11.75), with zero forfeits. The before-commit fork diagnostic then stopped after 29 completed forks when another fork exceeded its 8 GiB process-tree limit. [Census result](../results/sketch5-v8-uncapped-opening-eight-2026-11-26-v1/result.json) · [Fork and ongoing architecture snapshot](../results/local-v8-seat-memory-qualification/field-status-2026-11-26T221452Z.json)

November 26 — Queued a separate 400-game opening architecture experiment against submitted v7 behind the before-commit decision forks. It tests private predecessor histories for fresh roots and reversible reduction of search depth on redundant continuations, separately and together on the same 50 two-color seed blocks. [Design and qualification](v8-opening-memory-and-depth.md).

November 26 — Queued a paired opening-decision diagnostic behind the eight-turn opening census. Across 32 fresh seed blocks in both seats against submitted v7, spend the same 0.60 seconds preparing after commitment or comparing two moves before commitment. Continue both policies from cloned private states and price changed moves separately on identical carried trees. On Mac, both opening fixtures completed all 32 paired draws; an archived Black decision switched from f6e5 to b8d7. Linux qualification and terminal outcomes are pending. A prelaunch receipt check corrected six-decimal replay clock comparison before any games. [Sealed fork protocol](../benchmarks/plans/sketch5-v8-before-commit-forks-2026-11-26-v2.json) and [dispatch receipt](../results/local-dispatch/sketch5-v8-before-commit-forks-2026-11-26-v2/state.json).

November 26 — Queued an eight-move opening study on Sketch5. The challenger tries to expand every distinct compatible board in its retained belief through its eighth own move, with no voluntary update deadline. In a local private replay it covered all 32,096 boards in 7.46 seconds of construction. The matched control targets the challenger's measured opening turn times with ordinary 256-root search. Each plays 200 fresh, color-balanced games against frozen submitted v7. The previous ten-move batch has its own record. [Protocol](../benchmarks/plans/sketch5-v8-uncapped-opening-eight-2026-11-26-v1.json) · [Local replay](../results/local-v8-opening-census-qualification/revised/prepared-timing.json) · [Dispatch status](../results/local-dispatch/sketch5-v8-uncapped-opening-eight-2026-11-26-v1/state.json)

November 26 — Sketch5 accepted the opening reply carry experiment. Prepared and ordinary 256-root search each play 200 games against submitted v7. Both have the same four-second opening target including construction, use the same bank guard, and return to ordinary 256-root, two-second search after own move ten. The comparison measures whether the previous search already evaluated a response to the next private sighting and whether that buys terminal points on paired openings. The first parity harness stopped before games. A private replay then exposed unused preparation time on small trees. The active build returns that time to the carried tree and both policies used 4.00 seconds in the two-turn Mac check. [Protocol](../benchmarks/plans/sketch5-v8-opening-reply-carry-2026-11-26-v3.json)

November 25 — The three forfeits in the stopped White sighting match all have private tracebacks for a full results disk while opening or flushing White's metrics. The independent 400-game rerun uses the exact same Linux actors, 200 fresh matched White starts, isolated live logs and verified per-game archival. Both seat preflights passed and the first eight archived fixtures passed a separate local hash audit on 19 Sketch5 lanes. The proposed second-second reply allocator has a tested reference calculation and is separate from this playing experiment. [Rerun protocol](../benchmarks/plans/sketch5-v8-wide-white-sighting-400-2026-11-25-v2.json) · [Opponent search, forecast audit and equal-clock design](v8-opponent-reply-second.md)

November 25 — The 600-game color-specific width test finished with zero forfeits. White scored 106/200 and Black 94.5/200 for 200.5/400 against submitted v7. At the same two-second window, ordinary refill as Black scored 99/200 on matched openings. The separate White sighting follow-up passed preflight and then stopped with a disk-full error. The closing ledger contains 80 scored fixtures, including three forfeits, and five error records. That partial panel is unsuitable for a strength conclusion. [Width results and Black private replay](v8-overnight-root-representation.md#prospective-test-of-the-color-rule) · [Stopped sighting study](../results/sketch5-v8-wide-white-sighting-400-2026-11-25-v1/result.json)

November 25 — The 256-root, two-second color-specific candidate now has a White opponent-sighting variant. Its original sighting probe uses part of the first second. Black runs the same wider-refill worker as the parent. Six Mac private-history replays returned legal moves, used the extended window on every decision, and directed 15 additional expansions on two decisions. The queued Linux test plays 100 natural and 100 fresh four-ply starts twice each as White against submitted v7, once with sighting and once with ordinary search. [Sealed protocol](../benchmarks/plans/sketch5-v8-wide-white-sighting-400-2026-11-25-v1.json) · [Mac diagnostic](../results/local-v8-wide-white-sighting-2026-11-25-v1.json) · [Queue state](../results/local-dispatch/sketch5-v8-wide-white-sighting-400-2026-11-25-v1/state.json)

November 25 — Sketch5 admitted the first 38 games of the color-specific 256-root, two-second test. The preflight matched direct and routed search for both seats. There are 400 fresh primary games against submitted v7 and 200 additional Black controls on the same openings. The 124/200 exploratory score that motivated the test is separate. [Design and qualifying score](v8-overnight-root-representation.md#prospective-test-of-the-color-rule)

November 25 — Both overnight studies finished. Ordinary 256 roots with a two-second window scored 114/200 (57%, opening-paired 95% interval 51.5–62.5%). Ordinary 256 also led the separate one-second representation panel at 161.5/300. All 2,300 games finished with zero forfeits. Neither confirmation launched. [Full scores, search work and color split](v8-overnight-root-representation.md#completed-overnight-results)

November 25 — Both overnight jobs are registered directly on Sketch5. The 800-game width study passed Linux preflight and began on 40 lanes. The next study adds 1,500 matched games against submitted v7. Five arms separate the effects of counting distinct carried boards, scouting a wider set, and selecting fresh boards for deeper search by differences in move values. Each qualifying study can earn a fresh 400-game confirmation. The previous White-only sighting candidate finished 100.5/200 with zero forfeits. [Overnight design and gate](v8-overnight-root-representation.md) · [Handoff state](../results/local-dispatch/sketch5-v8-overnight-root-representation-2026-11-25-v3/state.json)

November 25 — The first root-width preflight stopped on the high-bank expansion check before any scored games. The new preflight retains the original Linux binary and all 800 fixtures and logs grants and late publications on a playing lane. [Amendment](../benchmarks/plans/sketch5-v8-root-width-time-800-2026-11-25-v3.json) Four faster-engine candidates each play 200 games against submitted v7. The matched comparisons measure the effect of 128 additional fresh boards beyond a target of 256, the effect of up to one extra second of joint search, and whether the value of extra time changes with root coverage. [Design and historical expansion rates](v7-distinct-search-roots.md#november-25-comparison-of-wider-roots-and-search-time)

November 25 — The Black board-weight replication completed 384 starts. The alternative earned 98.5/241 across the paired decisions versus 101.5/241 for the original. The paired 95% difference interval was −8.5 to +6.0 percentage points, with zero forfeits. [Final result](../results/sketch5-v8-black-weight-replication-2026-11-25-v1/result.json)

November 25 — The both-color RC3 study uses the same frozen binary, flags and clock schedule for White and Black. Its first job stopped during Python imports before playing a game. A corrected manifest added the omitted dependencies. All 600 main-panel games subsequently finished. Refinement scored 97.5/200, sighting alone scored 100/200, and the matched focal v7 controls scored 94/200. All three arms were forfeit-free. All three arms play 100 games per seat in the main panel against submitted v7. [Dispatch amendment](../benchmarks/plans/sketch5-v8-sighting-both-seats-2026-11-25-v2.json) · [Design and earlier seat evidence](v8-sighting-refinement.md#does-the-same-search-help-black)

November 25 — RC3 keeps White’s original sighting search and spends up to another quarter-second solving the current tree when that search expands a new defensive continuation. The trigger occurred on 674 of 4,646 historical White decisions. Black uses submitted v7. The sealed Sketch5 study includes a direct comparison with the original White policy. [Evidence and qualification](v8-sighting-refinement.md)

November 25 — The Black two-turn exchange plan scored 19/45 against frozen v7. Its same-cost control scored 19/45 and ordinary play scored 18.5/45. All 48 origins finished and all 106 distinct terminal paths passed replay audit. The prepared move improved three outcomes and worsened three, with zero forfeits. White took 29 of 33 available recaptures. [Paired comparisons and White’s private decisions](v8-black-exchange-plan.md)

November 25 — Black's conservative weighting of hidden boards scored 15/31 versus 11.5/31 with ordinary v7 on the first qualifying decision, with a paired 95% difference from −8.1 to +30.6 percentage points. From the Queen's Gambit opening, 24 fresh matched starts produced 11 points for `…dxc4`, 10 for `…e6`, 9 for `…c6` and 8.5 for ordinary v7. All 72 opening continuations were verified. Both live studies had zero forfeits and missed their playing-test gates. Additional historical diagnostics point toward preparing contingent two-turn exchanges as Black. [Fork scores, material swings and next experiment](v8-black-middlegame-and-board-rules.md)

November 24 — Three of 192 fresh v7 games qualified for the Black quiet-defense fork. The alternative turned one draw into a win and saved neither loss, with zero forfeits in the pairs. The study required 16 pairs. On the separate 69-board pawn example, the median, worst-quarter mean, and board-level minimax regret all chose the safe king move, while the ordinary mean chose the exposed move. Both historical continuations lost. [Fork outcomes and fixed-board comparison](v8-quiet-defense-forks.md)

November 24 — Retain RC2 as a White-only research candidate. It gained five of its 5.5 matched White points on prescribed openings. Across 110 earlier matched openings, adding sighting to the faster updater gained 16 points as White and lost 5.5 as Black. Reconstruction of 13 tractable Black losses found five positions with a move that kept the king safe on every compatible board. On 64 fresh Black origins the defense probe changed 20 decisions, scoring 5/20 against 6/20 for the original decisions, with no forfeits. All 20 original moves kept the king safe on the real board for the immediate reply. [Color breakdown, private reconstructions and fork outcomes](v8-sighting-by-color.md)

November 24 — White Sighting RC2 finished with 110.5/200 against submitted v7. Matched ordinary v7 scored 106/200. White earned 60.5/100 versus 55/100 for the control. Black earned 50/100 versus 51/100. All games finished without forfeits. The candidate missed its 120-point gate. [Paired scores and intervals](../results/sketch5-v8-white-sighting-rc2-2026-11-24-v1/direct-summary.json)

November 24 — The Black defense study follows 64 fresh v7 self-play origins and forks the first qualifying Black decision in each. The probe compares the intended move with alternatives that protect against a hidden king capture and preserve their value on the other sampled boards. Both continuations inherit the same search trees and clocks. [Protocol](../benchmarks/plans/sketch5-v8-black-cover-forks-2026-11-24-v2.json) · [Sketch5 dispatch](../results/local-dispatch/sketch5-v8-black-cover-forks-2026-11-24-v2/state.json) V1 stopped in unscored qualification when its report reader required an optional field. V2 preserves that attempt, checks identical-action clones again, and reports the known knight-block example separately.

November 24 — White Sighting RC2 uses the original one-second sighting engine as White and the byte-identical submitted v7 engine as Black. On a prior 60-opening block against v7, those two seats separately earned 44.5/60 and 29.5/60. Their retrospective 74/120 motivated the experiment. The archived 200-game qualification uses fresh seeds, 100 games per color and 200 matched v7 self-play controls. An independent repeat uses its own seeds and prescribed openings if the initial candidate earns at least 120/200, its opening-paired 95% lower bound exceeds 50%, and all candidate and control games finish without forfeits. [Frozen research package](../dist/research/fogitos-v8-white-sighting-rc2.zip) · [Protocol](../benchmarks/plans/sketch5-v8-white-sighting-rc2-2026-11-24-v1.json) · [Sketch5 dispatch](../results/local-dispatch/sketch5-v8-white-sighting-rc2-2026-11-24-v1/state.json)

November 24 — The mixed-field confirmation stopped admitting games after archived Misty repeatedly exited before move one. The field process had already disabled transparent huge pages and Misty's launcher rejected the inherited setting. These are recorded operational forfeits. The replacement Sketch5 study tests RC1, search timing, solver policies and defender reply search exclusively against submitted v7. Sketch5 assigned 43 disjoint four-thread lanes (172 logical CPUs). [Actual allocation](../results/sketch5-v8-v7-only-2026-11-24-v1/allocation.json) [Execution protocol](../benchmarks/plans/sketch5-v8-v7-only-2026-11-24-v1.json)

November 24 — Giving distinct compatible boards a vote on the initial move at a new private position changed 10/24 decisions, including six as Black. It scored 0/2 in local playing checks versus 0.5/2 for the fast-updater control. Averaging the final solver passes changed 1/24 and missed its gate. A shared Sketch5 dispatcher will test eligible solver candidates alongside RC1 and its timing variants, using disjoint CPUs after the earlier field and defender studies finish. [Experiment and evidence](v8-private-policy-candidates.md)

November 24 — Packaged v8 Sighting and Preparation RC1 and queued independent Linux qualification against submitted v7. A second study compares three ways to spend up to one additional bank-dependent second on the same fast updater. Tuning, direct, field and repeat evidence use disjoint blocks. RC1 lost its two Mac operational games and both mechanisms activated. [Design, contracts and receipts](v8-sighting-preparation-rc1.md)

November 24 — The defender-memory and reply-depth comparison is queued behind the active field. On 24 private decisions, longer memory extended histories on 19 and changed the defensive recommendation or price on none. Deeper search completed new paired continuations on 15. The independent Linux diagnostic determines which arms proceed to full games. [Implementation and per-decision evidence](v7-defender-memory-depth.md)

November 24 — All 300 matched-depth sighting games finished cleanly. Revised scored 59.5/100 against original, 46/100 against submitted v7, and original scored 49.5/100 against v7. The paired change against v7 was −3.5 percentage points (95% interval −15.5 to +8.5). Keep submitted v7. The separate field screen retained 767 games after another pre-game lane-readiness stop. [Sighting results](v7-sighting-depth.md#completed-games) · [Field study](v7-overnight-field.md#completed-replication-and-screening-interruption)

November 24 — The sighting scorer sometimes compared defender replies at different depths. In a 12-decision private replay diagnostic, the correction changed 176 of 1,760 reply values and changed a defensive recommendation in one position. A 300-game comparison with the original score and submitted v7 is queued for Sketch5. [Diagnosis, replay and protocol](v7-sighting-depth.md)

November 24 — Both sighting-search timing arms finished with zero forfeits. One second earned 109.5/200 against submitted v7 and two seconds earned 100/200 on the same openings. The paired difference from the extra second was −4.75 percentage points (95% interval −13.50 to +4.25). Ordinary v7 led the completed three-opponent field with 221.5/360, followed by the faster filter at 208 and the filter plus sighting score at 206.5. The separate search-allocation screen resumed on Sketch5 after a pre-game readiness stop, retaining all 719 completed games. [Matched timing results](v7-reveal-and-sighting-games.md#results-of-the-matched-timing-experiment) · [Field results and continuation](v7-overnight-field.md#completed-replication-and-screening-interruption)

November 24 — The faster filtered updater scored 50.5/100 and the opponent-sighting search earned 111.5/200 against submitted v7. Across their 100 shared games the difference was +4 points (paired 95% interval −9 to +16.5). One v7 startup forfeit counted for the scoring arm. [Independent replay audit](v7-reveal-and-sighting-games.md#completed-games)

November 24 — The overnight Sketch5 field study compares both previous candidates on fresh openings, then tests extra ordinary refinement, verification on independent compatible boards and preparation conditioned on the next private sighting. The queue schedules up to 3,752 eligible games including runtime checks at 180+2 with fresh held-out confirmation. It keeps all 29 played field fixtures against v6/v7 and records 14 zero-ply failures from the incorrect Misty interpreter separately. [Design and live status command](v7-overnight-field.md)

November 24 — All 34 root and weight comparisons matched when we deferred one hidden opponent move on top of the faster updater. Keeping the move deferred through the next reveal added 9.0% time over the same reveal filter on ordinary boards. That filter alone saved 4.1% end to end across the 17 selected windows. On the opponent side, 19 hidden alternatives enlarged the defender’s belief, but one reconstructed fork showed why disclosure matters only when the defender can use the extra information. [Measurements, private fork and proposed move score](v7-deferral-and-concealment.md)

November 23 — In the 192-game v7 census, 85 of 91 slow belief updates followed an opponent move that left our view unchanged. A local prototype reused the previous view and preserved all 438 ordered active/reserve checks. The median slow case was 4.8% faster, and the pooled timing missed its 15% improvement requirement. One 79-second trial is retained in the result. The next design would defer creating distinct child boards through a quiet ply while preserving current search sampling. [Implementation, timing check and quiet stretches](v7-belief-update-tail.md#reusing-our-previous-view-when-a-new-observation-arrives)

November 23 — For all 26 decisions changed by directed search, four matched continuations per move yielded 43/104 points for the new move and 41.5/104 for the original. Twenty losses became wins and 16 wins became losses. The net gain was 1.4 percentage points (95% interval −13.0 to +13.8). All 208 branches finished without forfeits. Both arms started from identical reconstructed search states and paid the historical decision time. [Per-position results and replay audit](v7-earned-search-forks.md)

November 23 — Four ways of spending time saved by the faster belief updater completed 400 games against submitted v7. Directed reply search led with 54/100, compared with 44.5/100 for ordinary search on the same trigger and 50/100 for each of the other controls. The paired difference versus the same trigger was +9.5 percentage points (95% interval −4 to +22.5). All games finished without forfeits. V7 remains the checkpoint. [Experiment, private replay diagnostics and complete results](v7-earned-search.md)

November 23 — The clean repeat of the early-search experiment finished all 150 screen games with zero forfeits. Against submitted v7, ordering compatible boards by geometry scored 29.5/50, learned ordering 26/50 and uniform ordering 23.5/50. No variant reached the registered 30/50 threshold. A separate 400-game rematch registers the exact faster updater from the earlier 88.5/200, with identical binaries, the four-million-board cap, one-second refinement and 200 fresh openings in both colors. [Overnight scores](v7-group-scheduler-morning.md) · [400-game protocol](../benchmarks/plans/sketch5-v7-exact-belief-400-2026-11-23-v1.json)

November 23 — Three playable group-search packages passed Linux parity and both-color release checks. The first head-to-head screen had 102 zero-ply startup failures in 150 games, across both seats. None advanced. Streaming prioritization recovered the same eight real threats as uniform, with two more false positives. After a frozen-v7 startup failed even with serial starts, the final four-lane run verifies Stockfish readiness before each game. [Design, package and results](v7-group-scheduler-overnight.md)

November 23 — Two midgame belief-scheduling models completed on Sketch5. Expanding a learned quarter retained the true next-turn layout in the same 18/26 cases as uniform sampling (full expansion 23/26). On 24 further opening families, a same-position ranker increased useful expansions by 0.20 percentage points, paired 95% interval −0.19 to +0.74. Both missed their gates. Submitted v7 remains the incumbent. [Methods, timings and held-out results](v7-midgame-parent-priority.md)

November 23 — All 200 capacity/refinement games finished cleanly. The guarded 16M/2s challenger scored 24/50 vs submitted v7. All 22 wide-belief decisions used carried roots with zero fresh draws. The separate neural proposal retained the true board after three hidden opening moves in 87/100 and 85/100 families versus 67/100 and 69/100 for the previous model. A dense index held two 16M synthetic populations at once in 2.99 GiB. [Playing checkpoint, outcomes, resource measurements and model validation](v7-capacity-search-and-private-history.md)

November 23 — The exact belief updater scored 88.5/200 against submitted v7 (83W/11D/106L), with zero forfeits and a paired 95% score interval of 38.25–50.50%. It cut the number of >10-second updates from 183 to 78 while median solver iterations stayed at 501 versus 503. Keep submitted v7. [Head-to-head study](v7-belief-update-tail.md#200-games-against-submitted-v7)

November 23 — The version-qualified corpus contains 23,613 distinct full games and 2,226,369 plies. It includes 14,965 games between verified internal v4-or-later lineages and 8,648 games between top-30 arena teams each fielding its own v4 or later. Another 142,363 RL histories are available separately. [Data and loader](../data/quality-games-2026-11-23/README.md)

November 23 — The exact v7 belief challenger finished 120 Sketch5 replays with matching ordered active/reserve hashes throughout. The eight slow turns took 66.58 seconds versus 143.17 for frozen v7. The partitioned survivor collector supplied the main incremental gain beyond compiled filtering. [Five-way comparison](v7-belief-update-tail.md#exact-engine-test-on-sketch5)

November 23 — The Sketch5 game census indexed 165,901 unique complete move histories (8,582,891 plies) and recovered 1,354 missing games locally. The corpus includes 23,287 full referee replays with both private views and clocks. [Data inventory and training subsets](sketch5-game-data-inventory.md)

November 23 — In 192 frozen-v7 focal games, 91 updates longer than ten seconds consumed 53.6% of recorded belief time. A four-history native profile reproduced all 147 ordered updates and exposed repeated slider menus and survivor insertions. The proposed next architecture updates groups of compatible boards together and tests exact equivalence before live forks. [Tail census, profile and experiment design](v7-belief-update-tail.md)

November 23 — Both hidden-threat fields finished on Sketch5, 832 games with zero forfeits. Against v6/v7 the Obscuro-trained attacker earned 17½/48 versus 8½ for generic attacks, 18½ for Targeted Hidden Mobility and 20 for ordinary v7 on the same openings. The specialist scored 56/96 overall versus v7’s 58. Keep submitted v7. [Field results, tactical replays and paired uncertainty](v7-hidden-replies.md#the-obscuro-specialist-on-fresh-openings)

November 23 — Two frozen challengers played 384 matched Linux field games at 180+2 with zero forfeits. Unrestricted concealment scored 61½/96 versus 72½/96 for ordinary v7. Targeted concealment scored 70/96 versus 65/96, an opening-paired +5.2 percentage points (95% interval −3.6 to +13.5). Its direct score was 13½/24 against v7. Keep submitted v7 as incumbent. On four private cap crossings, grouping draw counters saved the complete belief in one and cut update time by 28%. [Findings and playable research archives](v7-hidden-mobility.md)


November 22 — The material-loss survey covered 78 eligible v7 arena games. A sustained three-point lead gave 19W/2D/3L. All 37 positions from sustained-deficit losses were forked on Sketch5. Changing 25 decisions to reduce short-term material risk converted two losses to wins and one to a draw, while one win and one draw became losses. The completed selector scored 4.5/37 versus 3.5/37 for the historical move under frozen v7 continuation. [Survey](v7-arena-material-2026-11-22.md) · [Forks and replay audit](v7-material-forks-2026-11-22.md)

November 22 — A retrospective comparison across 1,092 archived games found a six-point fog deficit over 48 validation games for the assigned v6 …c6/…d5 plan despite a zero median paired Stockfish difference after six moves. At two recurring Greek Gift private decisions the full-board information was worth 5 versus 28 centipawns at depth 13. A v7 opening study could test plans that keep our continuations robust across unseen boards while giving the opponent harder choices. [Opening families and proposed comparison](v7-fog-opening-families.md)

November 22 — The prepared opening scored 12½/24, its move-only control 14/24 and ordinary v7 16½/24. All 72 games were replay-audited with zero forfeits. At seven shared private decisions preparation changed one choice. On archived Greek Gift games, team identity added little to an opening forecast made from private sightings. An ensuing pilot uses a frozen reply forecast in live search. [Opening evidence](v7-greek-gift-opening-book.md#does-opponent-identity-help-predict-the-opening) · [Field experiment](v7-private-reply-expansion.md)

November 22 — The 28 Bf4 forks all reached the same third White private decision despite two different Black replies. Greek Gift’s 508-game archive shows a narrow opening that branches quickly across sightings. A new three-arm Sketch5 pilot prepares Fogitos’s own values for every legal move at 18 recurring private positions. [Repertoire measurements and registered match](v7-greek-gift-opening-book.md#how-many-openings-repeat-across-opponents)

November 22 — From all 28 archived first disagreements after 1.d4 d5, 2.Bf4 scored 14½/28 against 12/28 for 2.c4 with ordinary v7 continuing both sides. Eight paired outcomes improved and five worsened. The paired 95% interval for the gain spans −14.3 to +33.9 percentage points. All 56 games finished without forfeits. [Fork snapshots and results](v7-greek-gift-opening-book.md#forking-2bf4-and-2c4)

November 22 — The frozen 526-entry opening book scored 99/200 against submitted v7 on Sketch5, with a paired 95% interval of 42.75–56.0%. The expanded both-color book covers every history through own turn three and offers advice through turn twelve. It scored 8½/24 in its separate Mac screen. Both tests had zero forfeits. An additional 13,468 offline fourth-move entries cover every opponent reply along the modal opening lines. [Coverage and playing results](v7-greek-gift-opening-book.md#a-deeper-repertoire-for-both-colors)

November 22 — Forecast-driven caching finished all 72 Sketch5 positions. Estimated savings against the cold cache were 17 ms at one turn and 12 ms at two turns. Both missed the 50 ms minimum. [Final forecast study](v7-forecast-directed-preparation.md)

November 22 — Both Sketch5 panels finished. White history weighting scored 105/200 versus 109½/200 with the feature off. Across 72 matched forks, saving the search credit, preparing one turn and preparing two turns scored 50, 50 and 50½. All 616 replay outcomes were verified, with zero forfeits. Neither candidate qualified. [Scores, paired intervals and activation](v8-checkpoint-review-2026-11-22.md#results-from-the-white-comparison-and-preparation-forks)

November 22 — A two-color opening book built from 4,988 Greek Gift games contains 526 reachable private histories. Its local 180+2 pilot scored 10/12 against ordinary v7's 9½/12 in matched assignments. It won 4/4 against frozen v7, scored 2/4 against Adaptive and had zero forfeits. The half-point overall gain and Adaptive regression missed the advancement rule. [Repertoire, coverage and games](v7-greek-gift-opening-book.md)

November 22 — Exact opening preparation preserved fixed-work moves and policies on twelve archived openings. Two-turn forecasts produced 514 later cache hits and saved 0.20 ms of construction per opening at a cost of 7.15 ms. Reordering Stockfish requests changed 323 move scores on 97 of 250 boards, so this candidate precomputes legal moves, child positions and views. A separate 72-parent, five-arm Sketch5 qualification is registered behind the active White-only study. [Timing and experiment](v7-forecast-directed-preparation.md#the-first-implementation-and-what-it-saved) · [Dispatch receipt](../results/v8-forecast-cache-dispatch-2026-11-22-v1/state.json)

November 22 — An archived 139-game private forecast audit found 73.9% top-three coverage one own turn ahead, 49.8% two ahead and just 14.3% two ahead on unseen private histories. The six fixed-work Linux qualification forks retained 3 of 2,164 prepared second-turn move lists as positive-weight roots. A proposed follow-up measures actual avoided evaluator work against waiting. [Results and prospective test](v7-forecast-directed-preparation.md)

November 22 — The White-only history-weighting comparison started on Sketch5 with 200 fresh paired seeds against submitted v7, 400 games total. The preparation study passed its six snapshot checks and started 72 three-way forks against v7, Misty v4 and Auxiliary Recovery. The two panels use 19 and 13 disjoint CPU lanes. [Study designs and qualification](v8-checkpoint-review-2026-11-22.md#white-only-replication-and-live-preparation-forks)

November 22 — Both 200-game matches against submitted v7 finished. Opening history weights scored 101.5/200 and the reaction model 102/200, with zero forfeits. Both paired 95% intervals include 50%. An archived opening reached the same White decision through four distinct Black histories, giving a concrete case for the proposed two-turn preparation comparison. [Full result](../results/sketch5-v8-history-reaction-400-2026-11-22-v1/result.json) · [Opening and proposed experiment](v8-checkpoint-review-2026-11-22.md#what-to-prepare-after-2c4)

November 22 — The opponent-sighting test completed all 144 games without a forfeit. Enabled scored 48/72 vs 50.5/72 for matched control, gaining two against frozen v7, tying Auxiliary and giving up 4.5 against Misty v4. Nineteen matched outcomes improved and 21 worsened. The separate opening opponent prior remains the leading replication candidate. [V8 checkpoint review and proposed tests](v8-checkpoint-review-2026-11-22.md) · [Sighting field audit](v7-asymmetric-information.md#did-modeling-a-newly-visible-capture-improve-field-play)

November 22 — Across all nine boards in Black’s opening belief, moving the knight first made the next belief smaller in 34/36 comparisons but scored 18.5/36 against 23/36 for withdrawing the queen and 22.5/36 for ordinary v7. In one compatible world White’s knight took the exposed queen four times in four. A stricter prospective move-order rule found zero eligible changes on 24 other openings. [Games, private observations and scores](v7-asymmetric-information.md#was-the-knight-worth-moving-before-black-knew-the-board)

November 22 — On 508 archived Greek Gift v30 games, Greek Gift took the first newly visible favorable capture on 205/244 opportunities and opponents took it on 162/201. A v7 candidate uses both private sightings to model these replies. On the original queen position it examined five sampled danger lines from identical preceding search. All 12 Linux safety games finished without forfeits and the 144-game field opened. In a separate move-order study, playing the knight first gave Black a strictly narrower belief on 178 of 248 comparable lines from one opening, with 70 equal. Free continuations scored 4/6 versus 2/6 against v7 and 6/6 each against capture-first. [Move-order forks](v7-asymmetric-information.md#does-the-knight-first-move-order-survive-different-white-replies) [Public behavior, search replay and field design](v7-asymmetric-information.md#how-much-does-a-newly-visible-capture-matter-to-the-player-who-sees-it)

November 22 — In 96 Linux continuations from 24 identical live positions, two extra seconds on one move scored 15/24 against 11.5/24 with ordinary timing. The paired interval included zero for every time grant. The subsequent Linux opening census fit both colors’ first three decisions in 11.47 MiB. A perfect belief lookup there would save only 0.178 ms per game across 144 held-out games. A separate move-order experiment found one Black opening with 49 versus 95 compatible boards, the same final position and identical opposing views. [Timing forks](greek-gift-opening-clock-profile.md#extra-time-on-a-single-move-from-the-same-live-search) · [Opening table](v7-opening-belief-table.md#the-linux-table-through-both-players-third-decisions) · [Private move order](v7-asymmetric-information.md#can-fogitos-change-its-move-order-and-keep-the-same-chess-position)

November 22 — Choosing moves that gave v7 cheaper belief updates sped up every one of 24 matched next turns, with median update time falling from 230 ms to 18 ms. Those moves scored 2/12 against v7 versus 5/12 for ordinary play. Both scored 12/12 against capture-first. One queen move revealed its attacker too late, with a losing exchange already possible on 16.9% of the exact private boards. In a separate 102-game arena sample, Greek Gift took seven of eight newly visible pieces offered to a much cheaper capturer. [Continuation scores, exchange evidence and arena behavior](v7-asymmetric-information.md#did-the-saved-time-buy-points)

November 22 — A hidden queen defense scored 19.5/30 against 11.5/30 for a knight retreat across all 15 compatible boards in one opening. The defender was invisible in all 30 trials. Neither move revealed any new board distinction immediately, and the measured update saving was 0.014 milliseconds at the next White turn. A 56-game private-rollout pilot changed one of three independent opening decisions, gaining a single held-out point and missing the advancement threshold. The move-50 timing study completed all 192 matched games with zero forfeits and no qualifying schedule. [Private decisions and replays](v7-asymmetric-information.md#a-concealed-queen-defense-across-every-compatible-board) · [Timing results](greek-gift-opening-clock-profile.md#spending-through-own-move-50)

November 22 — Information-weighted search agreed with a longer v7 search on 102/166 private decisions, compared with 104/166 for ordinary v7. In an opening where Black's queen remained on d5, defending White's knight with a hidden queen earned 3/4 points versus 0.5/4 for retreating it. All 15 root boards contained Black's queen on d5, yet no tree reached White's winning recapture. Greek Gift accepted only 3/101 first qualifying hidden-defender offers in separate arena games. The search rule and the general trap hypothesis both missed their diagnostic thresholds. [Private search, terminal continuations and arena comparisons](v7-asymmetric-information.md#did-a-sighting-change-the-best-reply)

November 22 — Across 24 expensive private decisions, two Greek Gift choices concealed the distinction from the opponent and changed Fogitos's next update cost in opposite directions. An exact native prefilter saved 3.7% over the preceding compiled predicate on 12 decisions, below its 15% target. The scheduled-opening experiment finished at 96/200 against v7, with zero forfeits. One- and four-second grants scored 14/24 and 13.5/24. The separate move-50 study entered its safety phase. [Private decisions and filter timings](v7-asymmetric-information.md) · [Terminal games and clocks](greek-gift-opening-clock-profile.md#the-200-game-scheduled-opening-result)

November 22 — Current private belief size identified 94.7% of next-update time in 10.3% of held-out turns. In a recorded White opening, Nb3 and Qb3 looked identical to Black, yet Nb3 cut subsequent reply enumeration by 51%. A second costly opening reversed the private forecast. A separate two-turn sighting allocator agreed with longer v7 search on 85/135 decisions, versus 90/135 for the equal-budget control. Both move-selection experiments closed at diagnostics. [Exact-board comparisons, costs and search results](v7-asymmetric-information.md)

November 22 — Follow-up after the opening-clock studies: an exhaustive belief table needs 591 private entries through both players’ second decisions. In 144 archived v7 games, even a free lookup on every turn through own move eight could have saved only 0.064 seconds per game on average. The follow-up will compare exhaustive shallow beliefs with reusable per-board opponent updates at equal package size. [Census, Linux design and qualification criteria](v7-opening-belief-table.md)

November 22 — Sketch5 started the 200-game test of the original scheduled opening against frozen v7. A separate four-arm comparison will test spending down to a 30-second target by own move 50 and shortening search afterward. Of 105 historical games that reached move 51, 101 could pay their remaining recorded costs from a 30-second bank. In one exception, three individual late belief updates each exceeded 27 seconds. [Evidence and design](greek-gift-opening-clock-profile.md#how-much-time-does-fogitos-need-after-move-50)

November 22 — Initializing new v7 root strategies from the weighted mean across already-evaluated boards changed 22 final choices on 62 affected turns. Across all 216 decisions it agreed less often with two longer v7 searches (265 versus 277 agreements out of 432). The bounded variant closed at the diagnostic. [Design and result](greek-gift-opponent-model.md#which-board-initializes-a-new-search-decision)

November 22 — Carrying a single latent opponent repertoire across hidden moves failed on 72 independent openings. Relative to drawing a style afresh each turn, mean true-board log gains were +0.020 nats against Greek Gift, −0.014 against other arena opponents and −0.003 against the local field. All intervals crossed zero. [Results and identity audit](greek-gift-opponent-model.md#does-an-opponents-repertoire-persist-across-its-hidden-moves)

November 22 — Blending a learned opponent forecast into v7's existing opening board weights changed seven recommendations in 24 held-out games. The average true-board log gain was 0.001 nats, with gains as Black and losses as White. Four changes occurred on the same opening observation. Both arms scored 3/6 in the 12 short-clock safety games, with zero forfeits. The complete 288-game Linux field scored 97/144 with the forecast and 86.5/144 for its matched control. The gain was 7.3 percentage points, with a paired 95% interval of −2.8 to +17.7, below qualification. Both arms completed with zero forfeits. [Examples and audit](greek-gift-opponent-model.md#does-the-forecast-add-information-to-v7s-existing-board-weights) · [Match protocol](../benchmarks/plans/sketch5-v7-behavioral-entry-field-2026-11-22-v1.json)

November 22 — With 32 draws from larger beliefs, behavioral weights increased true-board inclusion from 70.0% to 99.0% on 11 new Greek Gift openings and from 60.7% to 86.3% on eight field openings. The field interval against the stronger uniform-legal trajectory baseline crossed zero, and only two field openings had a White observer. The version closed at the sampling diagnostic. [Coverage and decision](greek-gift-opponent-model.md#can-actual-opponent-behavior-identify-better-opening-boards)

November 22 — A frozen model of opponent moves improved true-board probability on 16 unseen Greek Gift v33 openings and 23 independent field openings. The geometric mean improvement over uniform placements was about 1.85× in both. Each exact set fitted within 32 roots. In a separate Linux test across six possible Farsight boards, the historical king escape scored 5/12 and v7's recapture scored 7/12, with zero forfeits. [Predictions and continuation results](greek-gift-opponent-model.md#can-actual-opponent-behavior-identify-better-opening-boards)

November 22 — The complete Linux observation-filter test scored 83.5/144 for the faster candidate and 97.5/144 for ordinary v7 on matched assignments, with zero forfeits. The 95th percentile update on moves 11–30 fell from 2.52 to 0.70 seconds. In one loss the bot took an offered pawn with 185.65 seconds left and 453/3,871 compatible boards exposing its king. Thirty other actions had zero immediate risk in the exact set. [Game, uncertainty and timing](greek-gift-opening-clock-profile.md#spending-extra-on-early-turns-when-belief-work-is-cheap)

November 22 — Greek Gift v30 switched back to a move over five seconds within three turns of its first fast opening reply in 132/166 qualifying games with at least 90 seconds still on its clock. In a separate test, using v7 to infer the hidden board from another team's piece offer correctly highlighted one Farsight trap but assigned worse log probabilities than equal weights in both independent panels (13 and nine openings). The opponent model missed its advancement criteria. The separate two-move playing comparison across the six compatible Farsight boards has a frozen Linux registration. [Clock follow-up](greek-gift-opening-clock-profile.md#how-the-clock-changes-through-the-whole-game) · [Held-out offers](greek-gift-opponent-model.md#can-an-opponents-choice-of-move-tell-us-which-hidden-board-is-real) · [Fork registration](../benchmarks/plans/sketch5-v7-six-world-teacher-2026-11-22-v1.json)

November 22 — On two historical decisions where v7 proposed a move that lost immediately, forcing the historical escape earned 2/4 at each position when frozen v7 continued both sides at 180+2. The Farsight escape was strictly safer across all six boards consistent with Black's entire history. Each board could be reached by two histories. In the Foggy Fischer position, each candidate lost on six of 1,584 boards, with different losing sets. The ongoing faster belief filter completed 137/288 Linux field games with zero forfeits. On the 33 identical assignments completed by both versions, the filter scored 21 and ordinary v7 scored 22. [Moves and full private reconstructions](greek-gift-opponent-model.md#which-king-escapes-could-fogitos-have-identified-in-time) · [Partial field comparison](../results/sketch5-v7-compiled-view-field-2026-11-22-v2/matched-at-137-a02abaf7.json)

November 22 — Preparing likely replies scored 15.5/24 versus 19/24 for ordinary v7 and 14.5/24 for saving the same opening allowance until the next turn. The next search directly reused only 0.051 seconds per game. Separately, a filter that preserves the ordered belief reduced total time on four expensive Sketch5 updates from 103.81 to 46.28 seconds. It passed all 12 safety games with zero forfeits and started 288 normal-clock games against three checkpoints. In the earlier ordinary-v7 field, 20 of the 25 losing moves came from completed searches and every decisive attacker was hidden. [Opening preparation](greek-gift-opening-clock-profile.md#full-games-and-prediction-guided-preparation) · [Linux timing](../results/sketch5-v7-compiled-view-field-2026-11-22-v2/diagnostic/result.json) · [Safety results](../results/sketch5-v7-compiled-view-field-2026-11-22-v2/safety-summary.json) · [Hidden attackers on matched histories](greek-gift-opponent-model.md#who-first-leaves-their-king-capturable-on-the-same-private-history)

November 22 — All six Sketch5 safety games for the Black opening table ended on the board. The table supplied zero recommendations across the three active games, so the registered study stopped before the field comparison. A separate candidate precomputes which squares our sliding pieces, knights and king can see once per observation. Its first test compares every ordered main and reserve update with submitted v7, including two private histories that exceed four million boards. [Black repertoire safety results](../results/sketch5-v7-black-repertoire-2026-11-22-v2/result.json) · [Exact-filter protocol](../benchmarks/v7_compiled_view/protocol.json)

November 22 — All 432 Linux opening-clock games finished cleanly. Ordinary v7 scored 115.5/144, scheduled spending 114.5/144 and spending deferred after slow belief updates 111.5/144. A concrete ordinary game used 32.21 seconds for the belief and 1.20 seconds on search on move 61. Greek Gift v30 spent over five seconds on all its first five White moves across 254 games. V33 still chose 1.d4 in all 51 White games and opened in a median 2.22 seconds. [Timing by version](greek-gift-opening-clock-profile.md#how-the-clock-changes-through-the-whole-game) · [Full Linux field comparison](greek-gift-opening-clock-profile.md#spending-extra-on-early-turns-when-belief-work-is-cheap)

November 22 — In 36 full Mac games, ordinary v7 scored 7.5/12, saving opening time until the reply scored 8.5/12, and broad preparation scored 8/12. Zero forfeits. The private-history forecaster subsequently predicted the exact pair of following private boards on 142/179 confident v4 and v7 decisions. Targeting preparation to predicted branches reused 0.100 of 0.184 seconds in six live prefixes. Broad preparation reused 1.471 of 5.595 seconds in another six. The 72-game playing comparison qualified and started. A separate change to fill 32 distinct carried boards missed its gate after five relevant turns exposed zero new true king locations or immediate threats. [Playing scores, forecast and live mechanism](greek-gift-opening-clock-profile.md#full-games-and-prediction-guided-preparation) · [Distinct root coverage](v7-distinct-search-roots.md)

November 22 — In 12 natural openings, v7 used nodes it had prepared on the prior turn on 39 of 45 opportunities. Directly reused nodes accounted for 1.78 of 8.78 seconds of preparation. A 36-game Mac comparison passed default-off parity and began playing both colors against submitted v7, original Adaptive and the course capture-first bot. It compares preparing now with spending the same allowance after seeing the reply. Separately, in the Linux opening-clock field test 227 of 432 games had verified results. Ordinary and scheduled search both scored 17.5 points on the 23 assignments common to all arms. Deferring extras after expensive updates scored 16. Zero forfeits. [Branch preparation and full-game design](greek-gift-opening-clock-profile.md#can-fogitos-use-opening-time-to-prepare-its-following-move) · [Matched Linux results](../results/sketch5-v7-opening-credit-field-2026-11-22-v1/matched-at-227-27f1c080.json)

November 22 — Greek Gift v30 spent over five seconds on at least five consecutive opening turns in 244 of 307 games reaching move 40. In 200 natural games of v7 against v6, belief work accounted for most of the time on 62 of 78 long, completed searches on moves 31–40. Separately, we captured the two actual losing search trees in four new Mac games. Both contained the king threat. Following one loss, both apparently safe pawn moves gave the opponent a privately identifiable forced win. In the other, moving the king to f1 survived the short forcing test, then lost in all four continued games. The opening-time study had 129 of 432 completed games and zero forfeits at the latest fetch. Only three opponent, color and seed assignments had results from all three policies. [Full-game clock profile](greek-gift-opening-clock-profile.md#how-the-clock-changes-through-the-whole-game) · [Live decisions and continuations](v7-fitted-clock-reserve.md#which-apparent-escapes-could-actually-save-the-game)

November 22 — The 288-game fitted-reserve test finished. Releasing a median 70.2 seconds for search scored 86.5/144 versus ordinary v7's 88.5/144, with zero forfeits. Hidden immediate king captures remained the common ending. The separate opening-only policy passed all twelve local qualification games. Its 18 Linux safety games gate 432 fresh normal-clock assignments. The quiet piece-activity preference scored 4.5 versus 6.5 in twelve matched evaluation continuations where it changed the move. [Complete clock comparison and a replay](v7-fitted-clock-reserve.md#what-happened-across-all-288-games) · [Opening policy qualification](greek-gift-opening-clock-profile.md#spending-extra-on-early-turns-when-belief-work-is-cheap) · [Matched piece activity](greek-gift-opponent-model.md#do-quiet-moves-give-strong-teams-more-active-pieces)

November 22 — A policy that spends up to 24 extra seconds on early search and defers spending during expensive belief updates cleared its 196-game replay test. It preserved more clock before a slow turn in 46 games. The new twelve-game live qualification runs separately from the 288-game Sketch5 test of releasing surplus clock throughout the game. At 226 verified games in the latter, surplus spending scored 50/89 on common assignments versus 55.5/89 for ordinary v7. [Opening credits and individual example](greek-gift-opening-clock-profile.md#spending-extra-on-early-turns-when-belief-work-is-cheap) · [Matched Sketch5 scores](../results/sketch5-v7-reserve-independent-2026-11-22-v1/matched-at-226-6c18674a.json)

November 22 — V7's slow moves cluster. After own move ten, the next turn cost over five seconds after 290/470 costly belief updates, compared with 183/6,891 ordinary ones. Current update duration improved a next-turn delay forecast beyond belief size and game phase. The fitted clock comparison has 189/288 verified results and zero forfeits. On 66 common assignments reserve scored 37.5 and ordinary v7 scored 40. Separately, Greek Gift accepted profitable captures on 186/212 opportunities versus v7's 180/212. That difference missed the threshold. [Consecutive turns and direct arena clocks](greek-gift-opening-clock-profile.md#when-fogitos-starts-spending-time-on-consecutive-belief-updates) · [Matched clock scores](../results/sketch5-v7-reserve-independent-2026-11-22-v1/matched-at-189-2628ec0f.json) · [Capture comparison](greek-gift-opponent-model.md#do-the-teams-differ-in-which-profitable-captures-they-take)

November 22 — A fresh check confirmed 16 opening replies and finished with the same move on all 16. It applied too rarely to qualify. On 14 changed decisions in archived v6 forks, choosing a more tractable next belief reduced board counts but scored 25/56 to 29/56. The same private signal improved next-turn clock forecasting, with expensive examples concentrated in four opening families. [Opening verification](greek-gift-opening-clock-profile.md#can-a-short-current-search-verify-the-previous-reply) · [Move choice and clock forecasts](greek-gift-opponent-model.md#do-strong-players-choose-moves-that-make-the-next-belief-cheaper)

November 22 — In 24 middlegame disagreements, six seconds of ordinary search increased median expansions from 2,605 to 7,291. Ranking the two measured moves yielded 30.5/48 continuation points, versus 32/48 and 29/48 on two one-second runs. The live clock comparison reached 125/288 games with zero forfeits and 15.5 versus 17.5 points on 28 common assignments. Separately, a bonus for hidden attacks on undefended pieces changed two of 78 decisions and scored 4/8 versus 7/8. [Search and full-game timing](v7-fitted-clock-reserve.md#does-extra-search-rank-two-known-moves-better) · [Hidden material targets](greek-gift-opponent-model.md#hidden-attacks-on-undefended-pieces)

November 22 — On 98 natural v7 games a field-model defensive suggestion changed 31 moves, saved zero immediate losses and introduced one. A private reconstruction found that the proposed Kg2 lost on one of nine compatible boards, the one with a hidden rook on a2. The fresh clock comparison passed all twelve safety games. Its first six matched starting decisions confirm that extra clock bought additional search. [Defensive proposals and exact beliefs](greek-gift-opponent-model.md#when-a-field-model-can-propose-its-own-escape) · [Clock and search receipts](v7-fitted-clock-reserve.md#fresh-comparison-with-verified-turn-isolation)

November 22 — Substituting Greek Gift’s move at a selected middlegame disagreement earned 28/48 against 29.5/48 for v7’s move in paired continuations. All 96 games passed an independent referee audit. Its conditional Black opening table had no entries after v7’s usual …d5. A table learned directly from strong teams’ …d5 games would change one distinct v7 decision, below its exposure threshold. The fresh multi-opponent clock test uses the same frozen spending rule as the interrupted run. [Expert decisions and opening coverage](greek-gift-opponent-model.md#does-a-greek-gift-decision-transfer-to-fogitos) · [Clock comparison](v7-fitted-clock-reserve.md)

November 22 — Frozen v7 already had a proposed continuation for 107 of 121 natural opening decisions in the local prepared-reply test. It chose the same move after fresh search on 63. The confidence rule agreed on 15/17 and missed both its coverage and agreement thresholds. The independent 288-game clock experiment stopped after 140 terminal scores and one referee isolation failure. The clock variant scored 26 points to ordinary v7’s 23 on the 38 common assignments. [Opening replay audit](greek-gift-opening-clock-profile.md#can-fogitos-use-a-reply-it-prepared-on-the-previous-turn) · [Interrupted timing test](v7-fitted-clock-reserve.md)

November 22 — On Black turns 6–10, Greek Gift v30 used under one second on 25/34 common branches and 1/34 rare branches starting from matched private histories. All 25 fast common replies followed unchanged vision and offered at least 25 legal moves. The archive had zero pairs that could isolate prior familiarity at the same bank, own line and unchanged view. The separate clock-reserve test reached 102/288 games, with 19 versus 14.5 points on 25 matched seats. [Opening cases and limits](greek-gift-opening-clock-profile.md#which-opening-branches-get-a-fast-reply) · [Matched points](v7-fitted-clock-reserve.md)


November 22 — Greek Gift kept the opposing board view unchanged on 745 of 1,193 quiet decisions versus 656 for v7 on the same histories. A private concealment tiebreak correctly predicted the visibility difference on 16 of 18 switches but earned 37.5 versus 37 points across 72 archived v6 futures. Opening-weighted gain missed its gate. A separate 24-origin, 96-branch v7 experiment is prepared to test the actual expert choices. The fitted-clock study passed all twelve safety games and started its 288-game strength comparison. [Style and terminal tests](greek-gift-opponent-model.md#what-the-opponent-learns-from-a-quiet-move) · [Clock experiment](v7-fitted-clock-reserve.md)

November 22 — Responsive opening refinement scored 58.5/97, scheduled 62.5/99 and ordinary v7 64.5/98 across v4 and v7. Four infrastructure failures produced no result and two games never started. Even the most favorable disposition of the unresolved seats leaves responsive three points below ordinary. In 33 of 37 responsive losses there was a hidden immediate king attack and a real escape, with a median terminal bank across all 37 losses of 162.55 seconds. [Scores and terminal review](greek-gift-opening-clock-profile.md#testing-extra-search-on-close-decisions)

November 22 — A clock reserve fitted on 100 native v7 games released a median 79–88 seconds of additional search in three separate replay panels. Three of 196 games would have interrupted a formerly completed decision. A fourth would have reached an existing deadline earlier. Local live moves verified that the reserve changes search time as intended. On Sketch5 all 24 lanes passed turn isolation and both color fixtures matched the release with the feature disabled. All 12 safety games started, with 288 natural games across v4, v6 and v7 conditional on safety. [Reserve calibration, limits and results](v7-fitted-clock-reserve.md)

November 22 — Below 16 seconds on moves 31+, Greek Gift v30 and v33 spent one sixth of the remaining bank to within 100 ms on 5,652 of 5,658 decisions. Other teams matched on 69 of 941 comparable decisions in those games. In long games against v6, Fogitos v7 still held a median 176.85 seconds on moves 51–60. Separately, in 14 eligible opening-study king losses the exact private belief contained the true placement and at least one board exposing the danger of the chosen move every time. Six of 14 matched earlier moves also carried some modeled risk and all survived. [Clock analysis](greek-gift-opening-clock-profile.md#what-sets-the-late-move-time) · [Exact ending audit](greek-gift-opening-clock-profile.md#which-hidden-losses-were-visible-to-the-belief)

November 22 — The 96 paired-fixture games finished without a forfeit. After a hidden reply to 1.d4, forcing Nc3 scored 33/48 across v4 and v7, versus 34/48 for native Fogitos. This ends the opening intervention. The new timing study uses natural openings and compares responsive, scheduled, and ordinary search in both colors against both opponents. The candidate spends up to six additional seconds on turns 6–20 and requires at least 60 seconds left after belief updating and tree construction to consider an extension. [Opening outcomes and game review](greek-gift-opening-clock-profile.md#how-often-a-knight-experiment-would-affect-a-real-decision) · [Timing study](../benchmarks/v7_opening_clocks/refinement_protocol.json)

November 22 — On matched private histories Greek Gift v30 spent a median 7.66 seconds on moves 11–20, dropping to 4.12 on moves 31–40. Fogitos v7 spent 1.53 and 1.28 seconds on those histories on Sketch5. In 200 games v7 played against v6, belief updating or recovery took a majority of move time on 384 of 585 completed searches longer than five seconds. Both Greek Gift v30 and v33 settled near the two-second increment in games reaching move 60. [Clock comparison and mechanism evidence](greek-gift-opening-clock-profile.md#how-the-clock-changes-through-the-whole-game)

November 22 — The 1.d4 timing experiment finished. Both schedules matched the release with the experiment disabled. Across 18 paired openings and four private views, spending five seconds before Black replied increased shallow carried search only on the unchanged view. Turn-two moves agreed in 17/18 pairs and in all twelve unseen-reply cases. The mechanism gate stopped the study before full games. Greek Gift usually plays Nc3 on that unchanged view, while both timing arms played c4. The next strength test compares that specific private decision with ordinary v7 at 180+2, across two opposing search architectures and eight possible hidden moves. [Opening timings and branch results](greek-gift-opening-clock-profile.md#spending-the-time-before-or-after-black-replies) · [Paired knight experiment](../benchmarks/greek_gift_model/d4_knight_protocol.json)

November 22 — The same-seat attack comparison finished all 80 histories and 3,900 decisions. At 150 matched middlegame positions, Greek Gift's move created a possible threat next turn against 21.8% of surviving replies versus 22.9% for v7. The paired interval on the difference spans −6.4 to +3.9 percentage points. This closes the proposed one-turn attack bonus. The separate clock experiment tests preparing a tree under 1.d4 online against using the extra time on turn two, with varied visible and unseen replies and a budget check before playing games. [Attack comparison and concrete positions](greek-gift-opponent-model.md#does-greek-gift-choose-moves-that-create-more-threats-than-v7) · [Opening search protocol](../benchmarks/greek_gift_model/d4_search_allocation.json)

November 22 — Greek Gift v30 more often had a safe move threatening the enemy king even when both players were within a pawn of equal material. Pairing both decisions of each full move, the gap was 10.1 percentage points across 2,226 pairs in 80 games (game-bootstrap 95% interval 4.2 to 16.2), then 8.5 points across 2,071 pairs in 80 additional games (0.4 to 16.1). The groups showed little difference on moves 1–6. The stricter comparison ending at the first material imbalance was positive in both groups, but the second interval included zero. The next Sketch5 comparison replays frozen v7 from Greek Gift's private seat and clock on all 3,900 decisions in the original panel. It tests whether their choices create different opportunities one move later. [Paired counts by phase](../results/greek-gift-opening-book-2026-11-21-v1/material-opportunities.json) · [Private decision comparison](../benchmarks/greek_gift_model/attack_choices_protocol.json)

November 22 — Use the 5,598-game archive to compare behavior where the players have comparable decisions. Start with clock allocation and how often players choose a forcing move when one is available. Match color, phase, private information and remaining bank. A candidate should earn more terminal points than frozen v7 across fresh games against opponents with different styles. Greek Gift contributes examples and one benchmark opponent. Its match score alone cannot qualify a checkpoint.

Greek Gift v30 chose 1.d4 in all 254 White games and spent a median 6.19 seconds. Across 28 other arena teams the median of team medians was 3.07 seconds. Submitted v7 on Sketch5 spent 1.10 seconds and chose 1.d4 in 19/40 identical starting positions. Greek Gift's longer clock use persists beyond move one in common private histories, though the sample narrows. The arena comparison establishes a real timing difference. The Sketch5 comparison also includes hardware effects. [Matched openings](../results/greek-gift-opening-book-2026-11-21-v1/matched-opening-style.json) · [Earlier time-budget experiment](v6-belief-and-opening-clocks.md#results-of-the-200-fresh-games)

The first mechanism worth isolating is whether early search buys *usable replies for the next turn*. Fix the opening move in both arms. Give each arm the same total search allowance, spend the extra chunk early in one and at the next decision in the other, then measure retained useful replies and full-game points across opponents. For aggression, replay v7 from Greek Gift's own decision histories and count threat-producing choices only on turns offering both a survivable forcing option and a survivable quiet option. Referee truth can label those moves after the decision. Neither opponent clock time nor move frequency alone identifies its algorithm.

In 80 development games, Greek Gift reached 1,641 such opportunities in 3,900 turns (42.1%). Its opponents reached 944 in 3,929 turns (24.0%). When offered the choice, Greek Gift selected the immediate threat 10.1% of the time and opponents did so 7.3% of the time. The game-bootstrap interval for the difference was −0.1 to +5.9 percentage points. On the exact same 944 opponent opportunities, frozen v7 chose the threat 9.7% of the time. The larger descriptive difference is how often attacks were *available*. An earlier material lead or safer king could explain it. Compare each side's first opportunity from roughly level material before testing a change that values future threats. [Decision audit](../results/greek-gift-opening-book-2026-11-21-v1/forcing-style.json)

November 21 — On 80 complete private histories against Greek Gift, v7 missed 25/48 available escapes after a hidden attack. The historical defenders missed 16/48 on the same boards. A risk-based choice among v7's final moves changed zero recommendations. In a separate audit of 200 v7–v6 games the selector changed five moves and saved zero positions. [Results and a hidden queen attack](greek-gift-opponent-model.md#testing-fogitos-in-the-defenders-seat)

November 21 — Across 80 previously unused real v30 games, other top-30 defenders missed 16/48 available escapes when Greek Gift created a king threat without changing their view, versus 6/101 when their view changed. The reverse comparison for Greek Gift was 2/10 versus 0/55, too few for the targeted-attacker gate. The next defensive test needs quiet comparison positions as well as threats. [Held-out-game analysis](greek-gift-opponent-model.md#who-creates-threats-the-defender-cannot-see)

November 21 — The first Greek Gift opening response finished all 96 normal-clock Sketch5 games. White's e4/d4 opening scored 30/48 and ordinary v7 scored 32.5/48. The historical opponent supplied only 28/240 Black decisions on turns 2–6 against the proposed opening. Keep submitted v7. The month-wide test will measure coverage on unseen real Greek Gift games. [Scores, exposure and an actual Farsight win](greek-gift-opponent-model.md#first-matched-response-and-the-next-use-of-the-archive)

November 21 — The [Greek Gift opponent model study](greek-gift-opponent-model.md) identified 5,598 games against current top-30 opponents over 30 days. In the 106-game v30 pilot, the Greek-specific predictor called 59.3% of Black's moves on turns 2–6, versus 28.4% for the field predictor. Middlegame imitation missed qualification. Monthly replay verification and the larger version-disjoint development test are tracked in the study.

November 21 — At the goal change, the complete arena matchup list had 49 Fogitos losses and one draw across 50 games. Submitted v6 lost all four of its meetings, two each against Greek Gift v30 and v33. Submitted v7 had zero completed meetings. Keep versions and colors explicit when reporting direct results. Use held-out Greek Gift private histories to qualify a local sparring partner, then compare fresh field results with v7. [Head-to-head baseline](../results/arena-greek-gift-head-to-head-2026-11-21/summary.json) · [Opening clock evidence](greek-gift-opening-clock-profile.md)

November 21 — [Greek Gift’s opening clock](greek-gift-opening-clock-profile.md) showed two repeatable search-time bands on Black’s fifth turn. A private support threshold predicted the band in all 33 distinct held-out opening histories. Greek Gift v30 also has a separate fast path.

November 21 — [Private histories and terminal points](v7-private-history-value.md) changed three of eleven reproducible v7 move choices. The paired terminal result failed the training gate across twelve fresh families.

November 21 — [Tactical 32 is active as arena v7](v6-tactical-sampler-32-2026-11-21.md#tactical-32-submission-package) as the owner-selected research incumbent. Its standalone Linux ZIP played two full games with 23 model-scored turns and zero forfeits.

November 21 — The [200-game tactical sampler test](v6-tactical-sampler-32-2026-11-21.md#fresh-200-game-test) finished at 113/200 against submitted v6, with zero forfeits (paired 95% interval 50.0%–63.25%). It fell seven points short of the 120-point gate. The owner selected Tactical 32 as the new research incumbent and requested a submission package.

November 21 — [Forecasting the opponent inside carried search](v6-opponent-policy-search.md#what-happened-in-games) scored 25.5/50 versus disabled control 22/50 against submitted v6, with zero forfeits. The candidate predicted 123/138 covered opening replies but earned 8/25 as White. [Private board inference](v6-opponent-policy-search.md#what-the-opening-model-inferred) raised the mean probability of the actual diagram from 6.2% to 38.2% on 61 ambiguous prospective opening decisions. Only two qualified for a high-confidence choice. [The material audit](v6-opponent-policy-search.md#can-we-acquire-useful-information-earlier) found a quiet way to see the eventual capturer one own turn earlier in 14 of 66 qualifying exchanges across two completed comparisons.

November 21 — [Opening search carry against a hidden reply](v6-cross-game-search-preparation.md#passing-a-searched-opening-through-a-real-hidden-reply). After `1.c4` on Sketch5, 17 indistinguishable Black replies had 648 expanded continuations from offline preparation versus 73 from ordinary search. The indexed handoff preserved every native counterfactual branch and worked on four of five private-wire trials. One missed the half-second engineering budget and played the ordinary move. The playing test stopped before games.

November 21 — The [prepared opening search](v6-cross-game-search-preparation.md#preparing-a-previous-search-for-fast-use-in-a-live-game) passed all five Sketch5 checks and all four local checks. Sketch5 loaded the largest 69,924-node reply branch in 69–89 ms. All fifty pairs finished. Prepared search scored 29.5/50 versus 27.5/50 from identical 1.c4 openings, live seats and clocks. All Black replies were …d5.

November 21 — [Fresh 50-game tactical sampler comparison](v6-tactical-sampler-32-2026-11-21.md#fresh-50-game-comparison). Tactical scored 30.5/50 and ordinary 27.5/50 against submitted v6 on the same 25 seeds in both colors. Zero forfeits, with a 95% interval from −11 to +24 percentage points for the paired difference.

November 21 — [Modeling which king threats v6 misses](v6-defender-visibility-and-two-turn-plans.md). In 40 held-out openings, adding private sightings worsened log loss from .1616 to .1766. A separate two-turn private defense planner detected the forced continuation after the knight block. In 216 earlier-game decisions, drawing directly from the reconstructed belief raised median distinct boards from ten to 64. Neither planner changed a move. All 864 archived pairs graded.

November 21 — [Paired continuations from four selected v6 losses](v6-risk-reconciliation.md#how-much-can-an-immediate-escape-be-worth) reproduced all 32 original losses. Private alternative moves scored 5.5/8, 0/8, 0/8 and 8/8. All 64 branches finished without forfeits. These outcomes measure the value of escaping in four known losses.

November 21 — [Repricing king risk at the move decision](v6-risk-reconciliation.md) proposed 42 switches across 17 of 24 normal-clock shadow games. It avoided zero true immediate losses and introduced eight. The diagnostic stopped the candidate. The separate [learned 256-root prior](v6-learned-placement-prior.md#completed-games-against-submitted-v6) finished with 25/50 versus control 24.5/50 in audited games against submitted v6.

November 21 — [Tactical selection of 32 search roots](v6-tactical-sampler-32-2026-11-21.md). At fixed belief weights, exact king-capture reply coverage after invisible moves rose from 94.09% to 97.40% and false alerts rose 0.05 percentage points. Tactical scored 14/24 versus ordinary 13.5/24 against submitted v6, with zero forfeits across 48 normal games. Tactical missed advancement.

November 21 — [Invisible-move forks versus ordinary self-play](v6-invisible-move-forks-2026-11-21.md). At equal simulator compute on Sketch5, fork training changed 32-root coverage by +0.32 percentage points for the hidden king and −0.36 for immediate king-capture replies after an invisible move. Both intervals included zero across 96 held-out games. The full candidate samples covered every real reply on the 62 threat-positive turns with more than 32 available boards.

November 21 — [What the missed queen threat cost v6](v6-forcing-frontier.md). In eight matched futures, both 54.Be3 and 54.Kg2 lost every game. From move 7 of that game the knight recapture scored 4/8 versus 2/8 with the queen. On a separate 100-game opening panel, two frozen private-board models improved queen-risk forecasts on 33 decisions, covering eight distinct private histories. The tactical leaf and expansion variants made zero material corrections in 24 safety games and stopped there.

November 21 — [Stalled expansion workers on submitted v6](v6-blocked-expansion-walks.md). Redirecting a worker expanded useful alternatives on one of eight stressed turns and achieved 65.2% of control's solver iterations at the median. Both thresholds failed. The two largest stalls had no surviving legal move on the true board. Zero strength games.

November 21 — [Open Misty issues tested on v6](v6-misty-issue-tests.md). Stable-policy early stopping scored 23.5/50 and selective depth-four recapture scoring scored 24.5/50 against frozen v6. Disabled control scored 27/50 on the same seeds. Zero forfeits in 150 normal games and 24 safety games. Both arms missed replication. Frozen v6 won all six qualifying bare-king endings in a separate 200-game audit.

November 21 — [Carried paths and missing threats](v6-carry-and-private-coverage.md). Frozen v6 kept up to 17,005 paths matching its current history. An unseen promotion was present on 6,926 compatible boards and absent from all 1,076 matching paths in a timed reconstruction. A selective refresh identified one qualified move among 12 held-out losses, below the required three. All 12 carried searches already represented some immediate king danger. Zero strength games.

November 21 — [Running the whole v6 solve during filtering](v6-first-compatible-board.md#running-the-full-solver-while-the-filter-finishes) saved a median 2.42 s on eight covered slow timed turns. The real preemption contract passed. In 50 normal-clock games against submitted v6, overlap scored 24.5 points and serial control scored 33.5 on matched fixtures. No forfeits. The candidate failed the advancement rule.

November 21 — [The first compatible board](v6-first-compatible-board.md) arrived in a median 0.53 ms across 94 slow turns, with 9.31 s of filtering left. Preparing legal moves and both views during that time saved 2.73% under normal timing and slowed fixed work by 1.15%. All 12 fixed-work pairs were exact. No full games qualified. On 79 historical slow turns v6 already had all required roots in its carried tree.

November 21 — [Stockfish scored carried roots while v6 filtered the belief](v6-carried-tree-overlap.md#ordinary-stockfish-scoring-during-the-belief-update). Eight out of eight fixed-work decisions preserved every audited search receipt. The normal-clock median turn saving was 0.15 seconds, with three of eight turns eligible. Neither timing panel reached 3%, so the experiment stopped before playing games.

November 21 — [Overlapping the carried-tree harvest with belief filtering](v6-carried-tree-overlap.md) preserved the selected move and its distribution on all 115 repaired replay pairs. Targeted turns were 0.03% slower at the median and 11 detailed root checksums differed. No playing games qualified. On eight ordinary wall-clock search reconstructions, expanding and evaluating selected roots took 76.7% of root-construction time at the median.

November 21 — [Overlapping belief filtering with fresh-root evaluation](v6-streamed-search.md) finished all 64 private replay trials. Two belief workers plus two scoring workers finished the same configured work 8.6% faster overall. Early scores entered the search on one of four slow positions, and the largest normalized score difference reached 0.354. Both configurations missed the playing gate. In 50 independent frozen v6 seats, 79 of 94 slow belief updates needed zero fresh roots.

November 21 — The [faster Stockfish scorer](v6-sibling-scores.md#completed-games-and-replay-audit) finished at 22/50 against submitted v6, compared with 31.5/50 for its matched control. All 108 normal and safety games finished without a forfeit. Separately, [optimizing the choice among all root moves](v6-root-commitment-transfer.md) improved modeled value on two of twelve independently sampled trees. Neither experiment qualified.

November 21 — The [two-core design](v6-two-core-live-fork.md#decision-to-test) now has a native handoff for the proposed early-send arm. It passed 64 local interprocess races. The three branches will distinguish gains from a searched standby move and gains from preserving bank. Separately, [scoring each sibling move once](v6-sibling-scores.md) saved 25.7% of evaluator time on the Sketch5 qualification panel. All eight safety games finished without forfeits. Their original collector stopped on a missing status field. A replay audit recovered all eight receipts.

November 21 — On 200 frozen V6 seats the [two-core helper’s low-bank trigger](v6-two-core-live-fork.md#which-games-would-the-helper-actually-enter) caught all nine observed first deadlines. The added cost forecast enrolled four more seats and caught no additional deadline. The nine affected games contained 90 deadline moves, including three that exposed the king when an escape existed on the actual board. Helper moves and terminal point gains still require the paired live test.

November 21 — The [combined leaf evaluator](v6-survival-and-material-forecasts.md) finished at 24.5/50 against submitted V6, alongside 25.5/50 for control, 26/50 for exchange and 19.5/50 for the king forecast. All 216 safety and normal games had zero forfeits. An independent piece-survival model improved six-ply material predictions across 120 paired continuations, but switched only five of 30 openings and earned 0.454 points per opening versus 0.450 for V6. Neither candidate advanced.

November 21 — The [two-core activation audit](v6-two-core-live-fork.md#a-deadline-can-arrive-with-a-minute-still-on-the-clock) caught five of six observed deadline games in another 100 frozen V6 seats. The sixth had 60.62 seconds and 3.64 million prior boards. A private cost forecast is registered for passive scoring on a fresh panel. Separately, the [four-way leaf evaluation](../benchmarks/v6_survival_exchange/design.md) passed all three disabled/single-feature parity checks and 16 short-clock games without forfeits. Its 200 normal games against submitted V6 started on 50 recorded Sketch5 lanes.

November 21 — On four selected deadline positions the [two-core helper](v6-two-core-live-fork.md#can-the-helper-read-the-checkpoint-while-the-full-update-runs) produced a legal searched reply in 0.635–0.699 seconds, finishing before the concurrent full belief update in three. All four ordered active and reserve endpoints matched the serial control. No terminal fork result yet. In a separate [opponent-memory replay](v6-opponent-counterfactual-search.md#did-remembering-an-earlier-sighting-change-the-move), an earlier sighting changed the chosen move in one of 13 same-view opening pairs and changed belief counts in all 13.

November 21 — The six-ply king evaluator scored 28/50 against submitted V6, with 24/50 for its matched control and zero forfeits. The paired interval for the gain was −7 to +24 percentage points. In a separate private test, adding geometry worsened early-game forecasts on 418 covered decisions despite its original full-board prediction gain. The [match and private replay audit](v6-six-ply-king-forecast.md) records both results. In two controlled opening turns on Sketch5 the [two-core supervisor](v6-two-core-live-fork.md#the-concurrent-supervisor-test) returned the helper core to ordinary search in 2.37–2.53 ms. Its four-position timing trial is still outstanding.

November 21 — The [opportunity-loss candidate](../benchmarks/v6_opportunity_spread/design.md) finished at 27/50 against submitted V6. The matched control scored 25/50. The paired 95% interval for the four-percentage-point gain ranged from −11 to +18 percentage points. Neither arm forfeited. The private move selector also missed its prospective gate on the control games. The [two-core supervisor design](v6-two-core-live-fork.md#the-concurrent-supervisor-test) now fixes 24 timing comparisons before the live outcome forks. [Match, replay and selector findings](v6-resolving-and-common-action-search.md#charging-for-opportunity-loss-across-boards)

November 21 — [All eight costly captures](v6-resolving-and-common-action-search.md#did-timed-search-see-the-capture) appeared in the reconstructed search and received explicit reply expansion. All 16 private replays matched the original belief count. Seven reproduced the original move. The [two-core test design](v6-two-core-live-fork.md#the-concurrent-supervisor-test) now specifies how to measure interference, failed activation and the cost of reclaiming the helper's core. The concurrent playing result is still open.

November 21 — The [two-core helper produced a current legal move on four of four deadline replays](v6-two-core-live-fork.md#first-usable-move-with-startup-and-checkpoint-storage-charged) with real Linux checkpoint transfer and startup charged. On 3,717,080 parent boards it took 1.076 seconds, including 0.431 seconds to export the checkpoint. The owner was idle during the handoff. A concurrent supervisor and paired terminal forks still need testing.

November 21 — The [two-core helper passed midgame checkpoint transfer on both colors](v6-two-core-live-fork.md#charging-the-cost-of-starting-from-a-real-checkpoint). The registered trigger would have enrolled 28 of 500 archived starts. Eight would exceed a 64 MiB file allowance. Separately, [paired board expansion](v6-resolving-and-common-action-search.md#whole-game-result-and-the-first-costly-exchange) finished at 21/50 against submitted V6, versus 23.5/50 for control. Both arms had zero forfeits.

November 21 — [Preserving prior weights during resolving](v6-resolving-and-common-action-search.md) closed at **23.5/50** for both treatment and control against submitted V6. All 108 replays passed a second referee audit including eight safety games. The independent candidate that searches the same action on another compatible board changed 51 of 144 fixed-work decisions. Eight Linux safety games completed with zero forfeits. The 50-game match and its matched control started.

November 21 — [Reserving half the prior group weight during resolving](../benchmarks/v6_entry_chance/design.md) passed disabled parity and changed three choices across ten fixed-work private turns on Linux. The Sketch5 protocol began eight safety games. It schedules 50 candidate games and 50 matched controls against submitted V6 upon qualification. [Private observations and choices](../results/sketch5-v6-entry-chance-2026-11-21-v1/qualification.json)

November 21 — The [two-core helper passed a Linux suspension test](v6-two-core-live-fork.md#does-the-helper-really-stop-using-the-core). In both colors all helper and Stockfish tasks stopped within 0.64 ms, used zero measured CPU during the pause, and then searched from the actual subsequent private history. The terminal fork study still needs the live checkpoint and handoff integrated.

November 21 — The [one-move preference study](v6-paired-terminal-move-preferences.md) closed on Sketch5. The selector switched 15 of 78 held-out positions and lost 0.018 points on average across opening families. All 1,488 terminal branch replays passed the independent clock and outcome audit. The selector missed the playing gate.

November 21 — Overlapping root preparation with the existing Stockfish evaluator [reduced total search time by 6.55%](v6-two-core-live-fork.md#can-the-second-core-speed-up-ordinary-search) on 144 local fixed-work decisions. All moves and policies matched. This fell short of the 8% playing gate. The first harness run dropped the experimental flag and was excluded. The corrected worker reported the active setting and root count on every turn.

November 21 — The [two-core helper](v6-two-core-live-fork.md#starting-the-helper-without-copying-millions-of-boards) can retain a completed belief while the primary advances the actual move, without first copying the board vector. In four local openings both primary and helper matched the copying implementation. Linux clock and live-game effects remain open. Separately, [deferring exact search histories](v6-deferred-search-histories.md) reproduced all 144 fixed-work decisions and reduced median search time by 6.82%, below the 8% qualification threshold.

November 21 — [Two independent carried searches](v6-trajectory-and-panel-search.md#whole-game-results) scored 3/8 against submitted V6 in a fixed-work local screen, versus 1/8 for the equal-compute primary-only control. All 16 games finished on the board. A temporal-difference value model earned 56/120 on previously archived fork continuations versus 54/120 for native choices. Neither qualified. [Opponent-memory comparisons](v6-opponent-counterfactual-search.md#how-much-does-a-last-sighting-memory-preserve) show that remembering the last sighting on every square distinguished 11 of 13 selected pairs where earlier fogged views differed.

November 21 — The [two-core live-fork specification](../benchmarks/v6_provisional_search/live_fork_design.json) fixes two physical cores, 200 screening starts and matched terminal scoring, including games where the helper slows the full worker. Separately, a fog-only rollout evaluator changed three of 30 development choices. Its choices earned 47.1% on archived paired continuations against V6, compared with 45.0% for the native moves. It missed both development thresholds. [Measurements](../benchmarks/v6_private_playouts/results.md)

November 21 — A [native V6 search with counterfactual private histories](v6-opponent-counterfactual-search.md) added 102 referee-verified alternatives to 13 of 15 eligible positions. Opponent policies actually joined across the hidden paths in four positions. Concealing the path changed one move versus the matched disclosure control, below the two-opening gate. On that turn the corrected policy chose ordinary V6's move. No strength games ran for this candidate. [Results](../results/local-v6-private-sibling-search-2026-11-21-v1/summary.json)

November 21 — In the [two-core pilot design](v6-two-core-live-fork.md#how-often-would-the-helper-matter), the fixed trigger caught the first deadline in nine of 14 affected frozen V6 seats across two further panels. Fourteen of the 300 archived seats enrolled. Even converting all their recorded standby opportunities into wins would add seven points with other outcomes fixed. One unenrolled final move lacked telemetry. The real paired helper games remain unplayed. [Per-game audit](../results/local-v6-two-core-enrollment-transfer-2026-11-21-v1.json)

November 21 — The [conditional selector match](../benchmarks/v6_paired_preference/match.md) now has a frozen playing protocol for 50 games per arm. Its [local preflight](../results/local-v6-paired-preference-match-preflight-2026-11-21-v1.json) checked 4,849 archived turns. In an earlier 30-position V6 panel, even an oracle that knew the native and alternate moves' expected returns had a conditional 95% upper bound of 76.6% under independent future streams. Whether a learned private selector earns enough points remains open. [Conditional opportunity analysis](../results/local-v6-paired-opportunity-2026-11-21-development-v1.json)

November 21 — Across 100 archived frozen V6 seats, 2,010 of 4,797 searched turns introduced roots with a synthetic opponent history, including 804 of 1,479 on turns 6–20. Carried branches can inherit those labels. Actual visibility errors and their point cost need a path-based comparison. [Source-checked coverage](../results/local-v6-opponent-fresh-history-coverage-2026-11-21-v1.json)

November 21 — The two native workers [passed eight referee decisions](../results/local-v6-native-two-core-handoff-2026-11-21-v2/summary.json). A controlled cutoff gave the helper two successive moves in each color. Twice it chose a different move from the primary. Both workers consumed the move actually played and the subsequent private views. The [two-core fork design](v6-two-core-live-fork.md) reserves 200 fresh screening games. The playing score remains unmeasured.

November 21 — The [native paired-move selector](../benchmarks/v6_paired_preference/playing_contract.md) matched 64 Python feature cases to within 4.3e−8, retained fixed-work parity on 18 native moves, and passed six playing-interface checks with synthetic weights. The prospective Linux study passed its four fixed-work checks and is collecting paired outcomes. [Local engineering evidence](../results/local-v6-paired-preference-playing-2026-11-21-v2/summary.json)

November 21 — The [two-core design and handoff](v6-two-core-live-fork.md) passed five controlled-clock and four OS-pipe checks locally. The remaining live test forks eligible games at a low-clock boundary and plays both branches to terminal. In a separate [opponent-view audit](../results/local-v6-unseen-attacks-2026-11-21-v1/unchanged-view-counterexample.json), all eight sampled worlds judged Bf4 and Nf3 indistinguishable to Black. An exact reconstruction found 13 worlds. The single world where Black’s sight **and** legal menu changed was the actual position.

November 21 — Three private-history diagnostics used 291 historical V6 seats and 50 separate control seats. The [defense test](../results/local-v6-private-defense-opportunities-2026-11-21-v1/summary.json) found two historical forced guesses in the same position and none among 97 eligible held-out decisions. The [unseen-attack review](../results/local-v6-unseen-attacks-2026-11-21-v1/summary.json) found a missed immediate win after an opponent's recorded reply in 19 held-out seats. Seventeen were wins already and two were draws, leaving one potential point on this route. The [lookup table](../results/local-v6-private-fork-table-2026-11-21-v1/summary.json) matched 16 held-out seats with one new full position. All three missed their diagnostic gates. The [prospective paired-move study](../benchmarks/v6_paired_preference/design.md) tests whether privately observable move differences predict terminal points when both players can respond freely.

November 21 — In the final [100 audited opening games](../results/local-v6-opening-rollout-audits-2026-11-21-v1/match-complete.json), the White 1.g3 intervention scored 22/50 overall and native control scored 23.5/50 against submitted V6, with zero forfeits. White scored 14/25 versus 12.5/25, and Black scored 8/25 versus 11/25 with the intervention disabled. The [200 second-move fixtures](../results/local-v6-opening-rollout-audits-2026-11-21-v1/second-complete.json) and [96 selection fixtures](../results/local-v6-opening-rollout-audits-2026-11-21-v1/selection-complete.json) are also audited. The earlier 12/16 White selection result did not yield a checkpoint.

November 21 — All 336 first-move discovery games finished at 180+2, with zero forfeits. White’s 1.g3 scored 7/8 against submitted V6 versus 5.5/8 for ordinary play. Black’s …b5 scored 5/8 versus 4/8 for ordinary play. Selecting on four streams and grading on their four complements gave a worse average than ordinary play in both colors. These overlapping splits warn about selecting a winner among 20 small samples. Five side logs lacked their final telemetry row; every terminal result and clock was checked against its replay. The predeclared second stage has 200 fixtures. [Independent opening audit](../results/local-v6-opening-rollout-audits-2026-11-21-v1/first-complete.json)

November 21 — Five controlled-clock tests passed for the [two-core decision handoff](v6-two-core-live-fork.md). The live game-points pilot remains a design. In separate opening diagnostics, private-history attack scripts added zero verified wins on 50 held-out seats, and mixing frozen V6 opponent queries into frequency estimates predicted 32/51 hidden moves versus 33/51 for frequencies alone. An early loss showed that 3.Nc3 could preserve a common king defense after every legal reply, while 3.d4 forced White to guess among indistinguishable queen moves. [Replay and diagnostic results](v6-opening-equilibrium.md#one-turn-before-the-hidden-queen-capture)

November 21 — In opening safety, all eight games finished without a forfeit, and each of the four intervention games changed the second move. A missing success flag stopped the results collector after safety. The continuation verified the completed games and retained their scores. Discovery compares all 20 legal first moves for each color and a native control, 336 games at 180+2. Earlier, a book learned from exact private-history matches changed the choice in 16 of 223 held-out games. Its estimated immediate gain of 0.79 percentage points fell below the five-point threshold. [Opening study](../benchmarks/v6_opening_rollouts/design.md) · [Continuation protocol](../benchmarks/plans/sketch5-v6-terminal-opening-search-2026-11-21-v2.json) · [Held-out tactical book](../results/local-v6-counteropening-2026-11-21-v1/summary.json)

November 21 — The model of the opponent's reply scored **23.5/50** against frozen V6. The matched disabled control scored **28.5/50**. All 100 normal games and eight safety games finished without a forfeit and passed replay and clock checks. The model changed the simulated reply distribution on 2,442 normal-clock turns. Across 50 matched starts the outcome improved 11 times, tied 22 and worsened 17. The estimated change was −10 percentage points with a paired 95% interval of −27 to +6. On half the starts the first different move came from the frozen opponent, so individual wins or losses cannot be attributed to the model from the final position alone. [Score](../results/sketch5-v6-opponent-response-2026-11-21-v1/match-summary.json) · [Independent replay audit](../results/sketch5-v6-opponent-response-2026-11-21-v1/independent-review.json) · [Two-core live-fork design](v6-two-core-live-fork.md)

November 21 — The [White-only opening replication](v6-opening-equilibrium.md) finished at 29.5/50 versus 24.5/50 for control. White scored 12.5/25 versus 10.5/25, with a paired interval crossing zero. Black contributed three of the five additional points with the feature disabled. A private opponent-history model had only 11 of its required 20 unfamiliar held-out decisions. The [two-core checkpoint refill](v6-belief-and-opening-clocks.md#checkpoint-refill-completed-on-sketch5) produced timely searched moves on 20/20 held-out deadline turns versus 9/20 without refill. All 11 extra moves came from one game. An enrollment audit caught all five deadline games in a separate 100-game panel by selecting eight games before the first deadline. Neither replay measured game points.

November 21 — A [second-core provisional search](v6-belief-and-opening-clocks.md#what-the-provisional-search-actually-did) answered all seven first deadlines in under 0.46 seconds, but two depleted samples left it with 22 timely policies on 43 affected turns. It avoided three immediate losses on recorded boards. A separate [opening model](v6-opening-equilibrium.md#what-can-we-infer-about-a-frozen-v6-opponent) scored 28.5/50 against submitted v6, with 19.5/25 as White, 9/25 as Black and zero forfeits. The 37.5/50 goal remains open. A fresh White-only comparison includes a matched control.

November 21 — [Two-thread belief updates](v6-belief-and-opening-clocks.md#results-of-the-two-thread-playing-test) scored 22.5/50 against submitted v6, versus 24/50 for the serial control. All 108 games including safety finished without a forfeit. The speedup on fixed private replays did not establish stronger play. Five two-thread losses ended on deadline standby. A separate [private-history study](v6-opening-equilibrium.md#looking-for-the-same-effect-on-actual-v6-decisions) found opponent-indistinguishable boards in 13/16 decisions. Only two of the 13 one-ply value gaps reached the threshold, short of the three required for games.

November 21 — The [200-game clock replication](v6-belief-and-opening-clocks.md#results-of-the-200-fresh-games) finished with zero forfeits. Control scored 25/50, capped belief 17/50, front-loaded refinement 25.5/50, and both 23.5/50. The two capped variants stayed above 20 seconds in every game and needed 237 standby moves for unfinished updates. No variant advanced.

November 20 — The [96-game belief and opening clock matrix](v6-belief-and-opening-clocks.md) finished with zero forfeits. Control and the resumable belief allowance each scored 9/24, the longer opening search scored 10/24, and the combination scored 9.5/24. The allowance kept all 48 capped games above 20 seconds. None qualified for confirmation.

November 20 — The [survival-filter replication](v6-misty-transfers-2026-11-20.md#why-reproduce-the-survival-filter-result) launched on Sketch5 with 64 independent game lanes across all 128 physical cores. It tests the 17/24 discovery with 50 fresh direct games and 96 opponent checks.

November 20 — On 11 of 12 archived v6 trees even the best mixture of legal moves could not reach the prescribed improvement against both opponent responses and root weightings. In the exception, the original timed bot already played the proposed leading move. The allocation study closed with 746/752 recorded continuations after a postgame runner timeout. Even assigning every missing result favorably leaves at most +0.61 percentage points over ordinary search, below the required +2. [Tree comparison, matched gameplay and exact bounds](v6-learned-search-allocation-2026-11-20.md#how-much-value-is-still-available-in-the-final-move-choice)

November 20 — The v6 search variant that compares replies after moves the opponent cannot distinguish scored 3/4 against submitted v6 and 2/4 against a visibility-blind control in fixed-work local games. All 12 games finished. The 120-game normal-clock Sketch5 comparison is queued for up to 64 parallel games. [Paired gameplay and Linux protocol](v6-learned-search-allocation-2026-11-20.md#testing-opponent-view-expansion-in-complete-games)

November 20 — Redirecting the final search work changed Fogitos’s **next move in 2/12** fresh positions when the played move, opponent reply, private observations and clocks were held fixed. All 12 ordinary duplicate searches agreed. In one game White retreated its attacked knight to a2 instead of b1. The separate full-game Linux study tests whether allocating the work earns points. [Experiment and paired traces](v6-learned-search-allocation-2026-11-20.md#does-a-search-decision-affect-what-fogitos-plays-one-turn-later)

November 20 — The new v6 worker recovered compatible boards in **8/13** known contradictions versus **4/13** for the previous experimental reserve. It retained all four existing recoveries. Two additional reconstructions lasted through both later decisions, and the two reserve buffers together stayed under the single-reserve byte budget. A prospective Sketch5 comparison is queued on disjoint openings. [Recovery results and example move](v6-compact-recovery-2026-11-20.md#keeping-both-reserves-within-the-existing-memory-allowance)

November 20 — In 16 local search replays, the solver kept a positive probability on its investigated alternative 12 times. The final safety rule removed that alternative in nine positions and the stability rule removed it in two. A separate Sketch5 study measures whether directing search consistently earns more terminal points across several continuations of each position. [Final move audit](v6-learned-search-allocation-2026-11-20.md#how-much-of-the-extra-search-reaches-the-played-move)

November 20 — When Fogitos explored other hidden moves from a saved board that already matched its observations, the true position appeared in 3/13 held-out cases versus 1/13 with ordinary recovery. Both recovered a compatible board in 4/13. Across two development positions played to completion, the new worker scored 1.5/2 against ordinary recovery’s 1/2. The 104-game Sketch5 comparison is queued. [Held-out results and paired games](v6-compact-recovery-2026-11-20.md#keeping-the-other-histories-of-a-saved-board)

November 20 — Sketch5’s [wider v6 reserve](v6-compact-recovery-2026-11-20.md#recovery-from-twelve-historical-contradictions) recovered compatible positions in 8/12 archived contradictions against 4/12 for submitted v6. The fresh 144-game Linux screen is queued after short-clock safety and earlier studies. In [four local reconstructions](v6-compact-recovery-2026-11-20.md#which-recovered-boards-matched-the-position), searching the other continuations of a productive saved board found the real position in one more case. The [search-allocation repeatability study](v6-learned-search-allocation-2026-11-20.md#completed-linux-allocation-pilot) is running on 48 Sketch5 workers. An independent [opponent-view search variant](v6-learned-search-allocation-2026-11-20.md#spending-expansion-work-on-both-sides-of-a-hidden-move) scored 2.5/4 in its first local clocked games against v6.

November 20 — The [search allocation pilot](v6-learned-search-allocation-2026-11-20.md#completed-linux-allocation-pilot) finished 64 Sketch5 games. Ordinary and leader-directed search scored 8.5/16 each, challenger-directed search 8/16 and a repeat of ordinary search 6/16. All three forfeits counted. Both targets activated at all 16 positions, qualifying the repeated-stream study. In a separate [private observation audit](v6-learned-search-allocation-2026-11-20.md#what-the-opponent-can-distinguish), v6’s sampled roots predicted whether two moves looked identical to the opponent in 54/61 positions. A repaired laboratory copy reproduced the opponent’s post-reply search in all three fixed-work cases and finished four clocked branches.

November 20 — The Sketch5 allocator feasibility run launched all 16 assigned positions in parallel on 32 physical cores. The queued [repeated allocation study](../benchmarks/plans/sketch5-v6-allocation-repeat-signal-2026-11-20-v1-cpu-amendment.json) can now use 48 workers and the [survival-filter replication](../benchmarks/plans/sketch5-v6-survival-replication-2026-11-20-v1-cpu-amendment.json) can use 64. Each worker gets two physical cores and both hardware threads per core. The original protocols and receipts are archived. At launch the scheduler sizes the pool using available RAM, with 48 GiB reserved. [Measured capacity and queue handoffs](../results/v6-cpu-allocation-2026-11-20)

November 20 — All 288 competitive games in the [Misty transfer study](v6-misty-transfers-2026-11-20.md#completed-sketch5-matches) finished. Frontier scored 8/24, Idle 9/24 and both 14/24 against submitted v6. Relaxing the survival filter scored 17/24 but changed only two of 48 audited moves. An identical-executable replication is queued. The [learned search allocation pilot](v6-learned-search-allocation-2026-11-20.md#measuring-an-extra-200-ms-in-a-complete-game) launched on Sketch5 and passed the four initial tree-copy controls.

November 20 — The [private search revision test](v6-learned-search-allocation-2026-11-20.md#is-the-position-uncertain-or-is-the-search-still-learning) passed on 32 openings. The eight positions with the most early revision averaged 0.133 later revision, against 0.068 for selecting by disagreement across boards. On 22 fresh openings the signal replicated within both timed searches and missed the stricter cross-replay comparison. The two measurements used by a live decision took a median 0.285 milliseconds. The [fixed-frequency sparring challenger](v6-sparring-response-2026-11-20.md#holding-the-frequency-of-tactical-deviations-fixed) scored 9/16, tied with its untrained control. Learned weights changed play in three paired games and changed zero outcomes.

November 20 — The [forced-move pilot](v6-looped-move-value-design-2026-11-20.md#completed-linux-pilot) finished 516 Linux continuations. The early-selected move gained 6.5 points on 122 fresh paired comparisons, all against v6 and zero net against v5. Four opening slots exhausted their predeclared prefixes, so the training gate closed. The [Tactical Frontier, Idle Budget and Live Belief experiments](v6-misty-transfers-2026-11-20.md) have since launched on Sketch5.

November 20 — A 1,633-parameter [neural search allocator](v6-learned-search-allocation-2026-11-20.md#a-trainable-neural-allocator-in-the-playing-bot) agreed with PyTorch on eight native decisions and took 2.38–3.05 microseconds over four clocked calls. Only synthetic treatment labels have been used for fitting. The separate [trained sparring bot](v6-sparring-response-2026-11-20.md#training-a-challenger-on-terminal-points) scored 2/4 in fixed-work local validation, tied with the native control. A constant change in exploration rate accounted for most of its learned behavior.

November 20 — The [opt-in playing allocator](v6-learned-search-allocation-2026-11-20.md#an-allocator-running-on-the-playing-clock) passed 33 default-off replay decisions and 26 scored decisions. A 48-origin, 768-continuation signal test is conditionally registered following the 16-origin Linux feasibility study. The [sparring-opponent audit](v6-sparring-response-2026-11-20.md) found hidden attackers in all 18 historical v6 losses and 47 of 48 wins. Eight of the losses created the attack with the losing move. A fitted threat-response model missed its held-out data and uncertainty thresholds.

November 20 — The [cold reserve comparison](v6-compact-recovery-2026-11-20.md) retained 87.5% more reserve boards with a 6.3% pooled increase in overflow-update time across four real positions. Shared parent references failed the cost gate. The opt-in packed v6 worker passed its ordered-board and integrated cursor tests. The 12-position Linux recovery comparison is queued.

November 20 — The [search-allocation fork](v6-learned-search-allocation-2026-11-20.md#november-20-implementation-and-qualification) passed four local native tree/policy controls and two five-ply referee controls. All three full continuations of one clocked opening played 5...exd5. Native and leader-directed search won; challenger-directed search lost. The pinned 16-origin Linux feasibility study is queued after the forced-move and Misty-transfer studies. No allocator has been trained.

November 20 — The [Linux observation filter](v6-checkpoint-priorities-2026-11-20.md#november-20-follow-through-on-sketch5) matched 985 private updates and reduced time on seven expensive streams by 5.89%. In 16 completed live-state forks ordinary search scored 9 and longer search scored 6. The auxiliary evaluation agreed with longer search on every move. The separate Linux filter replication started and 24 ordinary repeats were fetched before SSH disconnected. The [opening portfolio](v6-opening-equilibrium.md#fresh-opening-results) finished all 384 scored games. Neither opening policy passed validation.

November 20 — The [v6 research review](v6-checkpoint-priorities-2026-11-20.md) identifies an exact early rejection of impossible opponent moves. A local prototype matched all 505 private observation updates on 24 archived streams and skipped 30.6% of candidate board constructions. Opponent update time fell 9.8% over this bounded sample. The review prioritizes realistic state forks and learned continuation values for the next playing experiment.

November 20 — In the 96 fresh opening games, …c6/…d5 scored **18/48** and ordinary v6 scored **27/48** from matched Black starts. Both finished every game. The [opponent breakdown and replay audit](v6-endings-and-opening-plans.md#fresh-games-against-submitted-v5-and-v6) close that opening test. A separate [four-by-four opening comparison](v6-opening-equilibrium.md#learning-from-complete-games) launched on 32 Sketch5 CPU lanes.

November 19 — Submitted v6 is active. In 144 matched Black games its …c6/…d5 opening scored **29.5/48** against **25.5/48** for native v6 and **23/48** for …Nf6/…g6. The selected opening has started 96 fresh comparison games on Sketch5. [Scores by opponent and forfeit sensitivity](v6-endings-and-opening-plans.md#completed-opening-comparison) · [What each player saw](v6-opening-information-and-castling.md)

November 19 — Fogitos v6 (Deadline + Reserve RC1) is active. All 25 observed major-piece versus bare-king opportunities were already wins across 338 games. Six short opening-policy games passed on Sketch5. The new 144-game Black opening experiment selects by actual game points. [Results, qualifying example and protocol](v6-endings-and-opening-plans.md)

November 19 — A [restricted continuation search](rc1-reply-challenge.md) chose between a risky move and a verified king escape in 54 previously played pairs. Its choices earned **28/54** against the original choices’ **26.5/54**. It improved two outcomes, tied four other switched positions and missed its qualification threshold. It kept all nine losing moves in the selected arena examples. Across all 2,073 unpruned arena decisions, board counts predicted 14.3 immediate losses and 18 occurred; the opponent-cluster interval includes zero forecast bias.

November 19 — In [50 top-20 arena replays of submitted Fogitos v5](submitted-v5-arena-belief-2026-11-19.md), 18 of 21 losses on the board occurred before any belief pruning. Nine of those 18 had a move that protected the king for one reply across every compatible board. All three process exits had overflowed, and none of their three reconstruction seeds retained the exact real state. The deadline and reserve address a distinct source of lost points.

November 19 — [Giving each represented board some search weight](rc1-recapture-and-board-weights.md) scored **13.5/24 against submitted v5 and 10/24 against Deadline + Reserve RC1**. The candidate finished all 48 games. Submitted v5 forfeited four. Earlier replay analysis found that 14 of 19 actual recaptures still ended in a material gain for RC1. Preserve the packaged reliability checkpoint.

November 19 — A learned preference for exchanging pieces when ahead scored **17/24 against Deadline + Reserve RC1 and 8/24 against submitted v5**. Both candidate panels finished without forfeits. RC1 remains the reliability checkpoint. In earlier Linux games, 60 of 68 first-lead captures of pieces that had just moved in front of a hidden attacker were recaptures. [Full games, evidence and representative positions](rc1-exchanges-and-material-leads.md)

November 19 — In [54 matched king-risk forks](rc1-escape-action-forks.md#does-the-search-already-price-in-the-king-risk), replacing the search weight of exposed boards with their exact diagram fraction produced zero new recommendations to escape. The solver already assigned danger more weight than its diagram count in 46 positions.

November 19 — In 15/34 RC1 on-board losses the attacker was already in place, and in 14 of those RC1’s own move first exposed its king to that piece. A newly-created-risk escape scored 10 points to the native move’s 12 in 27 matched forks. Opponent-style adaptation improved hidden-move forecasts on arena games but regressed against historical bots. [Evidence and two-rook replay](rc1-hidden-reply-and-stationary-threats.md)

November 19 — On 52 fully paired continuations from top-team middlegame positions, RC1 earned 34.5 points by choosing its own first move and 28.5 after playing the leader’s move. One referee interruption and two unstarted continuations leave three unknown scores. Even the most favorable assignment leaves the expert moves behind in both defender panels. The second-move experiment enrolled eleven of the required twelve independent openings and closed before matches. [Paired games, concrete moves and referee repair](rc1-leader-action-continuations.md)

November 19 — Across 144 Linux games RC1 selected 11 of 16 available quiet moves that could force a three-point material swing. A private planner recovered one missed pawn promotion plan in a game RC1 went on to win. On a separate 60-position comparison, RC1 and the five leading teams found the same five of six secured captures. The private capture rule changed zero moves and closed before matches. [Tactical plans and replay](rc1-quiet-material-plans.md)

November 19 — On 111 held-out private observations across 48 games, the solver assigned zero probability four times to an outcome already represented among its search histories. Mixing in the original weights improved forecast error in all three panels. The confidence interval crossed zero, so the expansion experiment closed before matches. [Private-view forecasts and concrete positions](rc1-solver-transfer-and-throughput.md#what-the-next-private-observation-revealed)

November 19 — The [leader opening comparison](rc1-elite-pressure-and-repertoire.md#paired-linux-result) tied 25–25 across 48 paired Black starts against three opponents. [Visibility and material](rc1-hidden-exchanges-and-defense.md#do-defenders-leave-a-hidden-material-capture-available) improved public forecasts, with insufficient transfer to Linux. On 12 frozen trees the [best-response comparison](rc1-solver-transfer-and-throughput.md#is-the-final-move-easier-to-exploit-after-purification) found no decision meeting the mixed-policy criterion.

November 19 — [The faster RC1 solver](rc1-solver-transfer-and-throughput.md#full-games-on-linux) finished all 100 games with zero candidate forfeits. It completed more iterations and scored 28/50 against RC1 and 23/50 against submitted v5, missing advancement. [Private exchanges and missed king defenses](rc1-hidden-exchanges-and-defense.md) identified 32 sustained material losses to hidden attackers across 122 games. A defense predictor gained on public top-20 games but missed its independent Linux transfer gate. A [fresh 144-game replication](../benchmarks/plans/sketch5-rc1-historical-replication-2026-11-19-v1.json) repeats the original checkpoint comparison on different seeds.

November 19 — Deadline + Reserve RC1 scored 51/72 to submitted v5’s 51.5/72 in the independent three-opponent replication, with zero RC1 forfeits and one v5 forfeit. The earlier strength gain did not replicate. The [Black opening study](rc1-elite-pressure-and-repertoire.md) qualified a four-turn leader repertoire on held-out opponents.

November 19 — [Deadline + Reserve RC1](submitted-v5-hard-deadline-reserve.md#historical-opponents) scored **54/72**, against **43/72** for submitted v5 on the same three historical opponents. RC1 forfeited zero games and v5 forfeited five. The matched advantage of 15.3 percentage points cleared the replication gate. A [separate solver optimization](rc1-solver-transfer-and-throughput.md) reduced median time for the same 256 passes by 18.6% across twelve timed-tree snapshots with exact state and policy agreement.

November 19 — The [king-escape forks](rc1-escape-action-forks.md) finished. Changing just the first risky move scored 20/54, against 26.5/54 for the original action. The [paired-reply search](rc1-opponent-information-value.md) scored 29/50 against submitted v5 and 21.5/50 against RC1. It missed advancement. [Simulating what the defender saw from move one](rc1-opponent-beliefs.md) failed to improve its private threat forecasts consistently on two held-out panels. The [144-game historical comparison](submitted-v5-hard-deadline-reserve.md#historical-opponents) compares the existing RC1 checkpoint and submitted v5 against three independent playing styles.

November 19 — [Opponent information in ordinary timed search](rc1-opponent-information-value.md) changed the depth-one best reply enough to cross the diagnostic threshold in 8/24 positions. Only revealing the king square crossed it in zero. A playable counterpart-expansion candidate passed the native contract tests.

November 19 — [Uncertainty about our own hidden moves](rc1-hidden-own-history.md) changed 0/32 choices. Four-round reconstructions reproduced alternative histories in 4/32 positions where the original timed searches contained them. This limits inferences from reconstructed search trees.

November 19 — [One-move escape forks](rc1-escape-action-forks.md) started on Sketch5. We sealed both moves’ private risk in 54 positions before dispatch. Only six met the predefined 10% risk threshold, below the twelve needed to qualify a policy.

November 19 — [Topping up distinct search boards](rc1-distinct-carried-worlds.md) added 417 boards across 41 of 99 eligible reconstructed positions. It matched the uniform full belief more closely but exposed zero previously missed actual immediate threats and worsened true-board error in both panels. Its gate closed before strength games.

November 19 — [Learned last-reply board weights](rc1-last-hidden-reply.md) scored 26/50 against RC1 and 26.5/50 against submitted v5, with zero candidate forfeits. Weights changed in 98 of the 100 games. The bot missed advancement. A [separate coverage diagnostic](rc1-distinct-carried-worlds.md) measures whether multiple retained histories of the same board crowd out other compatible boards.

November 19 — Weighting compatible boards by the [latest hidden reply](rc1-last-hidden-reply.md) reduced immediate king-danger forecast error in both archived RC1 panels across 139 uncertain turns. A separate playable comparison tests 50 fresh games each against RC1 and submitted v5.

November 19 — An [exact one-reply king escape](rc1-exact-king-escape.md) scored 22.5/50 against Deadline + Reserve RC1 and 26/50 against submitted v5. Nine of 141 altered moves prevented an immediate loss on the actual board. The experiment missed both advancement scores. RC1 remains the reliability checkpoint.

November 19 — [Fogitos Deadline + Reserve RC1](../dist/fogitos-deadline-reserve-rc1.zip) is a playable reliability checkpoint. RC1 scored 26.5/50 against deadline-only with zero forfeits by either side. Deadline-only scored 23/50 against submitted v5, also with zero candidate forfeits. Both intervals include parity. [Independent audit](../results/local-v5-deadline-only-audit-2026-11-19.json)

November 19 — [Submitted v5 deadline and dormant 262k reserve](submitted-v5-hard-deadline-reserve.md) turned eleven reproduced forfeits into three wins, one draw and seven on-board losses. In 50 fresh games it scored 27 points (23–8–19) with zero candidate forfeits. The spare restored two fresh beliefs, one win and one loss. The candidate missed the advancement criterion.

November 19 — [Submitted v5 time forfeits and recovery at compression](submitted-v5-time-and-refill.md). On seven real clock losses, an equivalent filter tested the same children and took 5% less time on the median final update. Five updated beliefs still cost more than the bank. Replaying a disjoint second 262,144 boards recovered one of four previously empty beliefs. The private fallback supplied a legal move at all eleven failure positions. No strength games.

November 19 — [Deep-first reserve on submitted Fogitos v5](submitted-v5-deep-reserve.md) scored 9/24 against frozen v5. It exhausted every reserved parent on one fresh and three archived empty beliefs, yielding zero recovered boards. A separate clock warning marked all three time losses and four completed turns in the new games.

November 19 — [Deep-first clock-aware 524k](deep-first-clock-aware-524k.md) completed all 32 overflow forks. It scored 9/32 against the paired control’s 4.5/32 and reduced fallback from 23.8% to 9.4%. All nine improved results had diverged before recovery activated. Empty-belief forfeits rose from five to seven and the strength interval includes zero.

November 19 — [Clock-aware 524k](clock-aware-524-overflow.md) completed all 32 matched overflow continuations. It scored 8.5/32 to ordinary 524k’s 10.5/32. Its four avoided time forfeits all remained losses. Three empty-belief forfeits versus six and 120 fallback decisions in 520 successful postfork moves make verified current-board availability the next question. The confirmation criterion was missed.

November 19 — The [paired first-overflow study](submitted-v5-first-overflow.md) compares 262,144 and 524,288 boards from one shared native state against submitted Fogitos v5. Frozen-binary parity, equal-width and nested-sample controls passed. Sketch5 started 96 fresh games on 32 CPU lanes.

November 19 — The 72-game reconstructed Obscuro retention study finished. Retaining 524,288 scored 15.5/24, and 1,048,576 scored 14.5/24. Both recovered the same historical exhaustion and both forfeited twice in fresh play. Neither passed the advancement rule. [Full results and interpretation](obscuro-recovery-and-reply-verification-2026-11-18.md#completed-retention-comparison)

November 19 — On reconstructed Obscuro (arena v5), private replay recovered zero of three natural empty beliefs. In the queen-capture loss, Kxf2 exposed the king on 60/380 compatible boards and the actual escape Kh1 on 64/380. Both diagnostics closed before strength games. The next matched study isolates the number of boards kept at overflow, using the same frozen binary and 256-root search throughout. [Protocol, diagnostics and experiment links](obscuro-recovery-and-reply-verification-2026-11-18.md)

November 18 — The [checkpoint retrospective](checkpoint-retrospective-2026-11-18.md) compares the full-game challengers and reconciles 192 archived release games across four population panels. Frozen v5 lost 58 of its 74 losses with current worlds on every decision. The leaf-scale study closed at its diagnostic gate with zero strength games. The proposed next study tests whether a private-history continuation policy can outperform equal-compute native search across defenders.

November 18 — A private paired move scorer changed seven decisions and gained five points in 256 matched opportunities, with a confidence interval crossing zero. In 51 other games, adding learned probabilities of newly opened lines worsened native-world forecasts. Three of four actual captures through such lines were immediately traded back. The original higher search score led to more points in 12 of 31 fully replayed positions, fewer in 11 and a tie in eight. A Sketch5 comparison of first moves under different continuing bots stopped after eight completed pilots. A saved move returned legally before its clock deadline but failed the zero-internal-error rule. [Model, independent recount and game examples](paired-private-consequences-2026-11-18.md)

November 18 — Across 4,280 historical continuations and 215 openings, pooling both defenders’ move comparisons gained 2.78 points per hundred over a fair tie on independent repeats. An online opponent filter helped on 1,157 arena games and failed on Linux. A private move ranker trained on 29,013 future search targets switched 24 held-out choices and scored 1.60 percentage points below the original moves. Frozen v5 remains the checkpoint. [Experiments, audits and game examples](learning-common-move-value-2026-11-18.md)

November 18 — Frozen v5 played into a threefold draw where …h2 forced a win on every compatible board. All 56 terminal paths verified. A wider four-ply solver found one faster win in 148 other Linux games and no additional points in that game. [Private histories, proof and transfer results](private-draws-and-proved-wins-2026-11-18.md)

November 18 — After first falling ten material points behind, the trailing player scored 5.22% in 1,063 public cases and 10.78% in 51 Linux cases. An eight-half-move conversion model missed the held-out gate against a direct outcome predictor. [Replay and forecast audit](fog-conversion-value-2026-11-18.md)

November 18 — All 112 RC4 continuations passed the replay audit. Ka7 escaped the immediate rook attack but still lost all four branches. The conditional change was −3.13 percentage points against v5 and +3.13 against Resolve on transfer, with three contributing seed families. All 192 Sketch5 follow-throughs also finished. Substituting the top-five player’s second move gained 7.29 percentage points on 24 matched private histories (95% −4.69 to +20.31). [Results and experiments](displaced-moves-and-expert-followthrough-2026-11-18.md)

November 18 — Opponent memory improved reply prediction across 66 openings but missed the playing gate. On 49 matched private pools, up to 512 boards covered all actual events versus 47 for a fresh 32. A frozen-v5 replay found a real king reply present on 14 of 258 retained worlds and absent on all 32 search roots. [Opponent memory and missing replies](opponent-memory-and-reply-coverage-2026-11-18.md) · [What the 128-root bot searched per board](memory-growth-match-results-2026-11-18.md)

November 18 — At equal time, six-ply rollouts sampled roughly four times as many pairs on the hidden-board test and chose moves worth 1.08 percentage points less than v5 (uncertain). A private-view correction improved survival forecasts on 36 other positions. It missed the strength gate. All 288 archived continuations were replayed to termination. [Results and next memory experiment](rollout-budget-and-survival-2026-11-18.md)

November 18 — V5’s search roots contained a warning on 935 of 936 immediately fatal alternatives across 110 held-out games with usable beliefs. A new 24-worker Sketch5 fit improved risk prediction on one panel but missed its transfer gate. A separate test of 511 archived continuations found a single terminal rollout per action gave zero average advantage on a fresh repeat of the same hidden situation. See [the two experiments and examples](tactical-mass-and-rollout-repeats-2026-11-18.md).

November 18 — Memory Growth 128 RC4 tied frozen v5 at 12/24. The information-based opening stopped at 8.5/18 against v5 and 10/14 against Resolve after a historical opponent startup failure. Its best possible v5 result was already 14.5/24. A compact private-history tracker correctly cleared 46,167 moves of immediate king exposure on 48 held-out games. On 51 separate emergency decisions history and current sight both avoided every immediate loss. Only three independent openings qualified for a terminal comparison, below six required. See [opening audit](observable-openings-2026-11-18.md) and [private-history standby](symbolic-history-2026-11-18.md).

November 18 — The independent review of 511 matched continuations found the learned choice scored 1.37 percentage points below native. One original startup failed. The new information-seeking opening passed held-out private-position checks and entered matched games on Sketch5 against frozen v5 and Misty Resolve. See [terminal continuation results](twin-action-advantages-2026-11-18.md) and [opening experiment](observable-openings-2026-11-18.md).

November 18 — The packed Rust belief index checked all legal moves in a median 4.1 ms at 8k–64k boards on Mac. The preregistered exposure rule changed 0/56 v5 decisions. In twelve reviewed heavy-piece losses, nine had roots and all nine draws saw a capture on the target. Separately, the original twin run stopped at 69 complete/1 startup failure, with seven internal commit deadlines among completed branches. The separately registered 442-branch remainder has 227 completions and 0 failures at the latest fetch. Read [full-belief piece risk](full-belief-piece-risk-2026-11-18.md) and [twin continuations](twin-action-advantages-2026-11-18.md).

November 18 — A new 512-continuation Sketch5 experiment compares two Fogitos moves across different hidden histories that are indistinguishable to the acting player. A model fit on 2,424 older paired interventions from 462 private histories locked four changes across 32 held-out positions. Four on-clock pilots passed independent audit; the main batch is running on 32 disjoint CPU lanes. See [experiment and audit](twin-action-advantages-2026-11-18.md) and coordinator twinActionAdvantages20261118.

November 18 — On 58 v5 turns with matched private replays the full belief contained the real placement in 57 and the actual search draw in 26, but the live roots still covered 151/153 immediate king-loss actions. In 48 archived games v5 lost 16. The independent king guard flagged 13 fatal moves and the other three decisions had an empty belief. The new 32-root tactical sampler and separate eight-ply material target missed their criteria. Both jobs used 48 lanes against a registered ceiling of 32. The shared worker allocator has been corrected. See docs/full-belief-tactical-coverage-2026-11-18.md and coordinator fullBeliefTacticalCoverage20261118.

November 18 — A defensive opponent model improved capture forecasts on 348 positions and replicated on 208 more. It changed one of 175 choices at matched full work. In a separate 64-game panel the extra tactical weights gave no reliable hidden-square advantage over the existing move model. Wider draws increased exact next-placement coverage from 72/164 (up to 32 roots) to 100/164 (up to 128). In 62 of the 64 remaining misses the full belief was larger than the logged draw. The next diagnostic needs that full collection and decision-relevant threats. Three 32-worker Sketch5 jobs completed. See docs/defensive-reply-model-2026-11-18.md and coordinator tacticalReplyMenus20261118.

November 18 — Memory Growth 128 RC4 already runs to time or its memory guard and scored 12/24 against v5. The new private four-ply rollout scored 64.5/168 on archived first-move comparisons versus 68.5/168 at two plies and 65.5/168 native. On 70 separate v5 positions it forecast a 25.0% chance of a later non-recapture versus 9/70 actually played. On the 69 supported replies, the postgame exact-reply intervention reduced Brier error from 0.1196 to 0.0865; supplying the true starting board alone reached 0.1107. Both 24-worker Sketch5 diagnostics closed. Frozen v5 remains the submission checkpoint. See docs/private-followup-rollouts-2026-11-18.md and coordinator privateFollowupRollouts20261118.

November 18 — All 256 exchange continuations closed. All 17,793 plies and 512 exits verified. One preserved legal v5 search checkpoint exceeded its internal commitment budget by 7 ms, failing the official zero-error gate, with no forfeit. The learned selector scored 46.5/124 versus 42.5/124 for native from the same 31 origins, paired gain +3.23 percentage points (95% −2.42 to +9.68). The two-ply material gain reversed by six plies. A separate 80-position audit found 32 roots supported 79 actual v5 replies, the full draw 80. Models of defender visibility (219 test decisions) and moving-piece origin (195 test decisions, 24 Sketch5 CPU workers) both missed their forecast gates. No playing candidate advanced. See docs/learned-exchange-choices-2026-11-18.md, docs/defender-reply-support-2026-11-18.md and coordinator exchangeChoice20261118. Both remote studies are closed.

November 18 — Exchange-choice branches are running on Sketch5. The four pilots passed and 19/256 branches had closed at the last fetch. A separate transfer test across 200 private forecasts gave capture-probability Brier errors of 0.151 learned, 0.227 opponent base rate and 0.532 material-greedy. The new learned two-ply comparison sealed 10 switches across 31 held-out positions before nonpilot returns were opened. Check sketch5-exchange-choice-2026-11-18-v1 and coordinator exchangeChoice20261118, then run the registered terminal audits. The submission remains frozen v5. See docs/learned-exchange-choices-2026-11-18.md.

November 18 — The private-continuation study closed with 159 timely board pairs on six completed positions, 33 already-terminal histories and no changed moves. The other three positions failed a raw en-passant field comparison. A separate audit verified legal moves and both private views agreed in all ten mismatching endpoints. No strength games qualified. Read docs/private-survival-witness-2026-11-18.md and coordinator privateSurvivalWitness20261118.

November 18 — Early Solve 128 RC1 closed. All 56 games passed audit. At 180+2 it scored 14.5/24 against frozen v5 and 12/24 against matched RC4, below the 15-point thresholds. The eight-root solve prepared 1,807 checked policies in normal games and none was needed for publication. All 15 candidate emergencies had empty current beliefs. Keep frozen v5 as the submission checkpoint. See coordinator earlySolve20261118, docs/early-solve-128-2026-11-18.md and docs/frozen-v5-survival-value-2026-11-18.md.

November 18 — Selective Children RC1 closed on Sketch5. Its median child evaluation was 1.56× faster across 24 private families. It scored 1/4 against v5 and 0/4 against RC4 in short-clock safety, with zero forfeits and 16 candidate emergencies on nonempty beliefs. All 16 preceded the new descendant evaluator. No normal games qualified. The separate eight-root material preview also failed its development gate. Read docs/selective-child-evaluation-2026-11-18.md and coordinator selectiveChildEvaluation20261118. Frozen v5 is the submission checkpoint.

November 18 — Memory Growth 128 RC4 closed on Sketch5. All eight safety and 48 normal games passed audit. It scored 12/24 against frozen v5 and 10.5/24 against its matched 128-root parent with a node limit. Neither cell reached 15/24. The candidate peaked at 42,056 nodes and 248.1 MiB of sampled bot RSS, with zero memory freezes. The separate solver-cost diagnostic closed with 21/24 measured positions and three integrity-check failures. The measured median whole-tree equilibrium share was 15.8%, below the 50% development trigger even at the missing-data upper bound. Keep v5 as the submission checkpoint. See docs/memory-growth-match-results-2026-11-18.md and coordinator memoryGrowth20261118 and solverCostProfile20261118.

November 18: Memory Growth128RC4 fresh games DISPATCHED: sketch5-fast-material-games-2026-11-18-v1,
supervisor203955. Check this job and coordinator memoryGrowth20261118; never
duplicate or upload sources while it owns the lock. Exact material optimization
passed15,808native-child comparisons,80private decisions and standalone wire;
paired material path3.689x faster, independent177pins/248seals review passed.
Eight30+0.5safety gate24normal games versus frozenv5 and24versus the same repair
with a node limit. Up to48disjoint4CPU lanes; source and compute locks held.
No strength claim yet. Preserve all earlier failed safety cohorts; no default
or upload changes. Automations paused, goal active/unachieved.

November 18: Exact material seeding qualification is RUNNING on Sketch5, job
sketch5-fast-material-qualify-2026-11-18-v1, supervisor174911. Three of five
private-history groups passed; check the exact job before any action. No source
upload or duplicate launch while it owns the lock. Native-child equivalence
and speed gates passed; full review is still pending. Read docs/memory-growth-fast-seeding-2026-11-18.md.
RC3 eight safety games closed7/8points but failed9unchecked-emergency rows; no
normal games. Keep defaults/frozenv5 unchanged and automations paused. Goal
active/unachieved. Independent reviewer is benchmarks/compiled_reach/fast_material_review.py.

November 18: Memory Growth128RC3 safety CLOSED / FAILED:7/8points, zero actual
forfeits, but nine nonempty-belief unchecked emergency decisions in one game.
No normal games ran. The exact fast-material seeding optimization is registered
for remote qualification, not yet dispatched. Read docs/memory-growth-fast-seeding-2026-11-18.md
and coordinator memoryGrowth20261118. Preserve all failed cohorts and retired
normal seeds. Frozenv5 unchanged; automations paused; goal active/unachieved.

November 18: Memory Growth 128 RC3 is running in the fresh gated study
sketch5-bootstrap-complete-games-2026-11-18-v1 (supervisor 127435). Check remote
status and coordinator memoryGrowth20261118 before acting; never duplicate it.
Seventy diagnostic decisions plus standalone wire passed, followed by an
independent review of 164 pins and 217 seals. This adds measured-memory growth
and bounds both root and uncovered-world baseline initialization before the first
checked policy. The matched parent has the same initialization repair and keeps
its node limit. Eight safety games gate 24 normal games versus frozen v5 and 24
versus that parent. Up to 48 disjoint four-logical-CPU game lanes are permitted.
Both earlier safety cohorts remain failed (2/8 points each, no actual forfeits,
respectively two and one nonempty-belief unchecked emergencies). No normal games
ran in them. Read docs/memory-growth-complete-initialization-2026-11-18.md.
No default or upload change. Both automations stay paused. The user resumed goal
mode; the top-five objective is active and unachieved.

November 18: Memory Growth 128 RC1 closed after eight safety games: 2/8 points,
zero actual forfeits, but two nonempty-belief emergency decisions failed audit.
No normal games ran. Read docs/memory-growth-initialization-repair-2026-11-18.md.
The separate bounded-initialization repair keeps all 128 roots, limits optional
initial Stockfish work to half the remaining search time, and seeds unfinished
roots with existing material values. Memory Growth 128 RC2 and the matched
node-limited parent passed 48 qualification decisions plus the wire check and
an independent review of 154 pins and 151 seals. The fresh 56-game job is now
running: sketch5-bootstrap-growth-games-2026-11-18-v1. Check coordinator
memoryGrowth20261118 and remote status before acting. Eight safety games gate
48 normal games; no duplicate launch or resumption of the failed cohort.
Defaults, upload status and paused automations remain unchanged. Goal mode is
paused; this explicit foreground task is authorized.


November 18: User explicitly authorized measured-memory anytime128 and an audit of frozenv5. Read docs/memory-growth-and-v5-audit-2026-11-18.md and coordinator memoryGrowth20261118. QualificationV3 uses an unchanged GrowthRC3-derived candidate; V1 startup timeout and V2 harness environment failure remain preserved. No strength games until qualification passes. No default/upload. Goal mode was explicitly paused; this is the new foreground task, and automations stay paused.

November 18: User requested deeper review of the compute-scaling interpretation.
Completed passive archive comparison and aggregation of all200 Wide/v5 normal-game
player traces. See docs/compute-scaling-interpretation-2026-11-18.md and coordinator
computeScalingInterpretation20261118. Wide changes allocation under the same8192
node ceiling; full-width nodes/root237vs62, not an isolated more-compute test.
Controlled same-root deadline refinement already gave608to10981passes with0/16
move changes; growing-tree screens12.5/24vs v5 and13/24vs fixed are inconclusive,
not proven regressions. Compact encoder improved predictions vs its slower
identical target. Preserve failed admission decisions without overstating them.
No new job/implementation/default/upload. Previous goalturn and this audit made
progress; full top-five goal remains active/unachieved, automations paused.

November 18: Compact Current-policy encoder V1 is CLOSED. Exact computation
qualified:1.566x/1.608x median speedup, unchanged probabilities/trajectories.
All320 three-second chains completed;2,716 selected histories independently
replayed. Compact models completed558/560 sweeps vs originals352/359; hidden
Brier .28108/.26488 vs uniform .28080. Both regress empty-square prediction;
model1 also fails overall/risk gates. Inference cohort FAILED; no integration,
strength games or checkpoint promotion. Read docs/current-prior-compact-results-2026-11-18.md
and coordinator currentPriorCompact20261118. Local review passed206pins/677seals.
Supervisor4111288 completed07:32:43UTC and was verified absent before fetch;
source/compute ownership released. Preserve the qualified optimization and failed
cohort. Next is DESIGN ONLY: diagnose finite-chain mixing and initialization;
no successor protocol/job. Frozenv5 unchanged, automations paused, goal active
and unachieved. This turn made implementation/experiment/audit/history-analysis progress.

November 18: Compact Current-policy encoder V1 is DISPATCHED. Upload receipt
verified93 files before launch. Job sketch5-current-prior-compact-2026-11-18-v1;
read coordinator currentPriorCompact20261118 and its registered execution plan.
Remote worker owns pinned sources and compute. No duplicate launch or source
upload. Qualification and fixed-work parity precede conditional320 matched-clock
chains; all audits precede any inference claim. Frozenv5 unchanged; goal active.

November 18: Compact Current-policy encoder V1 is REGISTERED, not yet dispatched.
Read docs/current-prior-compact-execution-2026-11-18.md and coordinator
currentPriorCompact20261118. Exact feature/probability/trajectory parity precedes
fixed-work speed checks on16 late cases; conditional320 three-second chains
compare uniform,old and compact versions of two unchanged models. No histories
are merged. No new checkpoint,automatic games or promotion. Prior learned PGAS
failure preserved. Upload must complete before launch. Frozenv5 unchanged;
automations paused; goal active/unachieved.

November 18: Learned history targets with PGAS V1 are CLOSED; both models
failed development advancement. All 192 chains and 16 paired audits completed.
Hidden Brier uniform .26175 versus priors .27372/.27034; occupied and king
metrics improved but empty-square and immediate-risk error worsened. Learned
arms completed 346/364 sweeps versus 903, with identical three-second caps.
All 1,613 selected histories and 198 pinned inputs passed independent audit.
Read docs/particle-gibbs-prior-results-2026-11-18.md and coordinator
particleGibbsPrior20261118. Supervisor 4075648 completed at 07:15:24 UTC and
was verified absent before fetch; source/compute ownership released.
No retries, gate relaxation, integration or strength games. Next DESIGN ONLY:
compute the frozen Current predictor's sufficient private inputs without
replaying irrelevant historical menus/memory, with exact output/trajectory
parity required. See docs/current-prior-sufficient-input-design-2026-11-18.md.
No successor protocol/job. Frozen v5 and paused automations unchanged;
goal active/unachieved. This turn made implementation, experiment, independent
audit and concrete private-history analysis progress.

November 18: Learned history targets with PGAS V1 are DISPATCHED under supervisor
4075648; upload completed successfully. Read benchmarks/plans/sketch5-particle-gibbs-prior-2026-11-18-v1.json,
docs/particle-gibbs-prior-design-2026-11-18.md and coordinator particleGibbsPrior20261118.
The new isolated adapter keeps the qualified full-suffix kernel and compares
uniform versus both unchanged Current model priors on 16 consumed ply-48
positions with existing valid references. Exact small-posterior and independent
replay checks precede 192 matched-clock chains and post-seal king-risk audits.
Both learned seeds must pass; no retries, games or automatic promotion.
Remote worker owns source/compute; do not duplicate or change pins. Frozen v5 unchanged;
automations paused; goal active/unachieved.

November 18: Particle Gibbs trajectory rejuvenation V1 is CLOSED; mechanics
passed, development advancement failed. All 128 chains and 16 paired audits
completed. Exact full-suffix ancestor updates changed earlier histories and
reduced hidden-piece Brier by 2.7%, but distinct placements rose only 0.94%
versus the required 25%. All 8,950 selected outputs passed replay audit.
Read docs/particle-gibbs-results-2026-11-18.md and coordinator particleGibbs20261118.
Supervisor 4004391 completed at 06:56:55 UTC and was verified absent before fetch.
Ownership released; no reroll, gate relaxation, integration or strength games.
Concrete cases still miss castled kings despite many legal compatible paths.
Next DESIGN ONLY: review existing learned prior results and distinguish target
quality from finite-chain mixing. No successor protocol/job. Frozen v5 unchanged;
automations paused; goal active/unachieved. This turn made implementation,
experiment, independent audit and game-history analysis progress.

November 18: Particle Gibbs trajectory rejuvenation V1 is DISPATCHED under supervisor
4004391; upload completed successfully. Read benchmarks/plans/sketch5-particle-gibbs-2026-11-18-v1.json,
docs/particle-gibbs-development-2026-11-18.md and coordinator particleGibbs20261118.
The isolated component compares fixed-ancestor PG with full-suffix MH-PGAS.
Exact transition-matrix and chess contracts precede 128 matched-clock chains
on 16 consumed archived positions, then sealed independent audits. It requires
a valid reference history and is not an empty-belief recovery or strength test.
Remote worker owns pinned source and compute; no duplicate/reroll,
playing integration or automatic games. Frozen v5 and automations unchanged.

November 18: Proof sharing with retained histories V2 is CLOSED / FAILED
usefulness. All 88 filters and 44 paired audits completed; integrity, clock and
memory passed. Supported forecasts233to242/393; late95to99/219. Hidden-piece
Brier .23291to.23198 versus frozenv5 .22306; king prediction regressed against
retention alone. Local audit verified506pins/4516sealed artifacts. Read
`docs/proof-retention-history-results-2026-11-18.md` and coordinator
`proofRetention20261118`. Supervisor3927774 completed06:34:31UTC, verifiedabsent
beforefetch. Ownershipreleased; do not rerun/relaxgates or launchstrengthgames.
Three concrete histories show small-sample collapse despite many proofhits.
Next DESIGN ONLY: regenerate diverse compatible histories before collapse;
reviewpreviousreconstruction/rejuvenationwork. No successor protocol/job.
Frozenv5unchanged; automationspaused; goalactive/unachieved. This turn completed
implementation, experiment, audit andgame-historyanalysis, notstatus-onlywork.

November 18: Proof sharing with retained histories V2 is DISPATCHED under
supervisor 3927774, job sketch5-proof-retention-histories-2026-11-18-v2. Read
its registered protocol, docs/proof-retention-history-execution-2026-11-18.md
and coordinator proofRetention20261118. The upload completed and no live prior
worker was present before launch; the new worker acquired the compute slot.
Composition qualification precedes 88 matched filters over 44 archived private
histories, then 44 independent paired audits. Both arms retain histories; exact
contradiction sharing is the sole intervention. No automatic games or promotion.
V1 stopped before build on a missing local-only audit input; failure and source
archive are preserved. V2 supplies explicit audit aliases and fresh diagnostic
seeds. Remote worker owns pinned source/compute; do not upload changes, duplicate
stages or overwrite partial evidence. Frozen v5 unchanged; goal unachieved.

November 18: Proof-sampler mechanics V3 is CLOSED / PASSED. Supervisor 3814267
completed at 06:04:27 UTC and was verified absent before fetch. Read
`docs/proof-sharing-sampler-results-2026-11-18.md`, its V3 protocol and coordinator
`proofSampler20261118`. The isolated corrected kernel passed 24 case/prior
comparisons, 48 extension streams, 35,332 independent path checks and the new
1,024-draw source-accounting contract plus 16 deletion-mutation cases. Frozen V2
failed the negative control as intended. Local artifact review verified 200 pins
and 81 sealed files. All older failures/rejections remain preserved. Source and
compute ownership are released; do not rerun the completed qualification.
Next is DESIGN ONLY: same-clock real-history comparison, retention held fixed,
with proof sharing as the sole intervention. See
`docs/proof-retention-history-design-2026-11-18.md`. No successor protocol, roster,
seeds or job yet. No playing integration or automatic games. Frozen v5 unchanged;
goal active/unachieved, automations paused.

November 18 at05:34UTC: Proof sampler V2 remains RUNNING original audit under
supervisor3750146, but code review INVALIDATES it regardless of its finite-
sample gate. See docs/proof-sampler-source-accounting-2026-11-18.md: silently
skipping a sampled known-zero source biases emitted importance weights. With
equal live/zero mass1+1 it yields expected1.5rather than1. A correction must
emit that zero trial, then remove its source only after acknowledgment; index
changes invalidate the deferred deletion. No native repair applied yet.
benchmarks/proof_sampler/source_contract.py is newly authored, UNREGISTERED/
UNTESTED, outsideV2pins:512conditional draws/prior plus frozenV2negative control
are proposed forfreshV3. Do not launch yet. First wait forV2terminal, fetch and
preserve source/evidence; remote worker still owns pinned source. OriginalV1
recorder failure preserved. All24V2caseworkers closed, independent audit was
running atlastcheck. Frozen v5 unchanged; no newgames/default/arena upload.
This turn implemented/ran substantive mechanics, found recorder and probability
accounting flaws; goal remains active/unachieved, not blocked.

November 18: Proof-sharing sampler mechanics V2 is DISPATCHED, supervisor3750146.
Read benchmarks/plans/sketch5-proof-sampler-mechanics-2026-11-18-v2.json,
docs/proof-sharing-sampler-design-2026-11-18.md and coordinator proofSampler20261118.
V1failed result serialization after test assertions:22case logs failed on
tuple-key JSON snapshots,2closed; preserve sourcearchive/failure receipt. V2
repairs the recorder, adds a process-group watchdog, keeps native unchanged
and uses fresh random seeds.24case/prior pairs,48extension streams. No games.
Worker owns sources/compute; do not upload changed sources or duplicate.
Frozen v5 unchanged; goal active/unachieved.

November 18: Proof-sharing sampler mechanics V1 is DISPATCHED, supervisor
3526534, job sketch5-proof-sampler-mechanics-2026-11-18-v1. Read its protocol,
docs/proof-sharing-sampler-design-2026-11-18.md and coordinator proofSampler20261118.
Build passed and initial cases are closing.24case/prior pairs,48observation
extension streams; no automatic games/integration. The worker owns source and
compute; do not upload changed sources or duplicate. Frozen v5 unchanged;
128root/608confirmation44/100was not an upgrade. Goal active/unachieved.

November 18: Proof-sharing sampler mechanics V1 is REGISTERED; upload pending.
Read benchmarks/plans/sketch5-proof-sampler-mechanics-2026-11-18-v1.json,
docs/proof-sharing-sampler-design-2026-11-18.md and coordinator proofSampler20261118.
24case/prior pairs,48cross-observation streams; exact structural certificates,
source proposal renormalization and independent Python weights/path audits.
No playing integration or automatic games. Await terminal successful upload
before dispatch; never duplicate a running/completed job. Frozen v5 remains
selected; wider128/608 confirmation scored44/100and did not qualify.

## November 18 UTC — completed-hypothesis retention passes mechanics

## November 18 UTC — retention helps some forecasts but fails qualification

All48retained/rebuilt history filters completed with clean audits. Retained
hidden-piece error fell6.6%versusrebuilt but remained worse than frozenv5
overall; supportedcoveragefell122to107of199native-livequeries. Late forecasts
remained weak even when current boards existed. Three concrete histories show
useful carried support, collapse toone/zero hypotheses, and repeated inference
from already-disproved states. Next design will examine sharing exact negative
inference; no new job or playing integration.
[Results, cases and limitations](carried-history-comparison-results-2026-11-18.md).

## November 18 UTC — retained histories enter a same-clock comparison

The bank controller is now being compared with rebuilding completed samples
on24fresh archived private streams against Auxiliary Recovery,48filters total.
Both use the qualified native binary, frozen opponent model, exact update
schedule and original time allowances. Current-only readouts and full lineage
records distinguish useful retained support from stale backlog. Fresh controller
and allocation preflight passed; the remote supervisor is live. A launch-order
failure before any tests remains preserved under V1; V2 is the active study.
No playing integration or strength claim.
[Design and gates](carried-history-comparison-design-2026-11-18.md).

All24case/prior comparisons and96cross-observation streams passed independent
audit.9836carried paths and272743single-operation pause boundaries preserved
correct weights/continuation;352old-API parity draws matched.184pins/102sealed
artifacts verified. The component keeps completed trajectories, rejected-draw
denominators and partial scans. It still needs a fresh actual-clock history
comparison; no games/integration/default change. Same supervisor1314872closed
successfully, verified after SSH reconnection without restart.
[Results and limits](carried-history-bank-results-2026-11-18.md).

## November 18 UTC — completed-hypothesis retention implemented and dispatched

The new native bank carries completed weighted trajectories through new private
observations and preserves unfinished successor scans. Rejected trials remain
in its global normalizer; it does not combine approximate weights with exact
frontier mass. The registered Sketch5 mechanics study has completed all 24
case/prior workers and is undergoing independent post-seal replay audit under
supervisor 1314872. No real-history qualification, playing integration or games
follow automatically. [Design and accounting](carried-history-bank-design-2026-11-18.md).

## November 18 UTC — persistent completions improve support, fail late forecasts

All 48 filters completed with clean operational and independent archive audits.
Supported queries rose 113/216 to 134/216, but late support was only 54/120 and
all-query prediction failed. Even on 115 late queries with a current candidate,
hidden-square error was 0.19275 versus native v5's 0.14986. Five missing forecasts
remain in the primary score. Pending paths survived new observations in at least
21 streams, but completed sampled boards are not carried forward as a bank.
Next is a design for retaining and conditioning those completed histories, with
explicit weight accounting. No successor protocol/job or playing integration.
Frozen v5 and all negative results remain unchanged.
[Results and concrete backlog cases](persistent-frontier-history-results-2026-11-18.md).

## November 17 UTC — sampled hypotheses now survive advancing observations

The new standalone component passed 24 case/prior comparisons, 22,528 fixed-N
samples and 288 paired cross-observation trials on Sketch5. All 10,968 injected
pause boundaries preserved the same random stream, output and probability
weights. Ninety-six unread old-turn results were extended before readout.
The independent Python-rule audit and local 175-pin/100-artifact audit passed.
No playing integration or strength claim; the next gate is realistic private
histories under the same total time allowance.
[Results and precise retention limits](persistent-frontier-bridge-results-2026-11-17.md).

## November 17 UTC — weighted path completion passes small-case mechanics

A separate sampler completed96comparisons and94208trials on24Sketch5 lanes.
Python-rule checks verified exact partition expectations, every proposed path
and its importance weight;66076pause boundaries preserved identical random
streams. Local audit verified167pins/238artifacts. A reporting-only distinct
counter error is corrected in a separate receipt; original evidence is retained.
No live-history or strength claim. Next design preserves an in-flight completion
through new observations and parent normalization before actual clocked forecasts.
[Results, correction and next interface](frontier-bridge-results-2026-11-17.md).

## November 17 UTC — a current board is not yet a useful belief

The completed48-filter comparison raised current support from122/170to169/170
eligible queries, but informative support fell102to101. All47newly covered
queries had exactly one board and predicted hidden pieces worse than native v5.
Operational checks and independent259pin/462artifact audit passed; useful
coverage/gain failed. No playing integration, games, default change or upload.
The next design question is continuing to complete diverse valid paths across
the deadline, with probability accounting. No new protocol/job yet.
[Result and concrete traces](endpoint-first-history-results-2026-11-17.md).

## November 17 UTC — catch-up scheduler passes mechanics; history comparison dispatched

The new schedule passed192exact-distribution comparisons,24fixed-work parent
comparisons and714763independently checked interruption boundaries. A fresh
48-filter private-history comparison now measures useful current support at the
same clock and memory allowance, including all queue/index costs. No playing
integration or strength claim yet. [Mechanics and limits](endpoint-first-mechanics-2026-11-17.md).

## November 17 UTC — less memory does not resolve the current-history backlog

The48-filter study completed and passed operational audit, but failed coverage
and coverage-gain gates. New retirement reduced maximum RSS from2019to1385MiB
and removed memory-ceiling stops; informative current beliefs were118/175versus
119/175control. Both completed115queried endpoints. A late trace retained268996
pending nodes with no current support despite4.61million transitions. The next
design tests current-endpoint-first scheduling before broad mass refinement;
no successor implementation/job or games yet. Frozen v5 remains unchanged.
[Evidence and concrete paired traces](quiescent-frontier-history-results-2026-11-17.md).

## November 17 UTC — storage retirement enters real-history comparison

Forty-eight private-history filters are dispatched on Sketch5 after exact
mechanics qualification. Both arms have identical time, learned priors and
measured-memory limits; only completed-node retirement differs. We require
useful current inference and forecast quality before playing integration.
[Registered design](quiescent-frontier-history-design-2026-11-17.md).

## November 17 UTC — consumed-work retirement passes exact-reference qualification

The isolated kernel passed168comparisons and211072interruption boundaries,
including24cases that reconstruct a retired source when more probability
arrives later. Old contribution was neither lost nor counted again. Capacity
pause/resume passed;149source/input pins and223sealed files were verified.
The largest final fixture contained2708states. Real-history cost/coverage and
playing strength remain untested for this change; frozen v5 is unchanged.
[Result and limits](quiescent-frontier-results-2026-11-17.md).

## November 17 UTC — qualify lossless retirement of consumed intermediate work

The new isolated component is dispatched on Sketch5 for168exact-reference
comparisons. It retains all pending contributions and current endpoints, while
retiring an interior object once its probability has flowed onward. Delayed
arrivals must reconstruct that state without losing or duplicating probability.
This directly tests deadline-preserving work without retaining redundant copies.
No playing integration, strength claim or release change follows automatically.
[Design and limitations](quiescent-frontier-design-2026-11-17.md).

## November 17 UTC — more storage and work did not improve resolved coverage

Elastic frontier V2 closed with 48 filters and clean operational audits. It
processed 68.1 million transitions versus 25.3 million and grew to 1.31 million
states, but both arms produced informative posteriors at exactly the same 95/173
native-live queries. The gate failed. A median 64% of retained nodes at large
decisions were already-consumed historical copies. The next bounded hypothesis
is to retire those objects while preserving every pending contribution and
recreating a state if new mass arrives later. No games or release change.
[Result and concrete traces](elastic-frontier-results-2026-11-17.md).

## November 17 UTC — memory-accounted allocation enters qualification

The separate elastic-frontier study is dispatched on Sketch5. It keeps the
qualified inference kernel, model, schedule and turn clock unchanged, comparing
the fixed state limit with measured-memory allocation grants. Fresh projection
and repeated capacity-denial/resume checks precede 48 private-history filters.
All previous failed studies remain preserved; no games or release change follow
automatically. [Protocol rationale](elastic-frontier-design-2026-11-17.md).

## November 17 UTC — preserved inference still stalls at the state limit

The fresh 48-filter history study completed with clean integrity and clocks but
failed its usefulness gate. The preserving frontier supplied informative beliefs
on 80/174 native-live queries versus 78/174 for the old updater, with capacity
pauses in 18/24 histories. On that informative subset, hidden-piece prediction
error improved 24.5% versus recorded v5 roots, but only 27.5% of late queries were
informative. In one concrete trace, capacity caused 12 ms of work despite a
1.75-second allowance and left all retained states behind the current observation.
Next design: resource-accounted capacity at fixed time/model before separately
testing capacity-aware scheduling. No successor job, games or release change.
[Evidence, private-history examples and limits](weighted-frontier-history-results-2026-11-17.md).

## November 17 UTC — probability updates survive interruptions and capacity pauses

The separate weighted-frontier component passed 144 exact-reference comparisons
and 511,456 interruption boundaries, independently audited. It retains unfinished
probability contributions, merges histories without double counting, and releases
only bookkeeping whose contribution has already flowed onward. Two earlier
qualification harnesses timed out and remain failed; the successful V3 changed
the evidence/checking cost, not the inference kernel. These were small fixtures,
not playing-strength evidence. A fresh 48-filter authentic-history comparison is
registered to measure usefulness at the original move allowance and memory cap.
[Design, validation and limitations](anytime-posterior-mass-design-2026-11-17.md).

## November 17 UTC — exact history weights improve forecasts but run out of capacity

All 48 authentic-history filters finished and were audited. Learned trajectory
weights reduced hidden-piece error 25.6% and king-location error 36.4% on 83
common completed endpoints. But both priors reached capacity in 17/24 histories,
and complete inference covered only 46.9% of native-live queries. The played-action
danger gate also failed on false alarms; the queried actions contained no actual
immediate king exposures. No games or checkpoint change. Next design: represent
and bound unfinished probability while sharing and compacting history work.
[Evidence and limits](native-weighted-history-results-2026-11-17.md).

## November 17 UTC — paused probability updates reproduce uninterrupted work

The native weighted-belief component passed all 144 Sketch5 mechanics checks
and a separate local artifact review. It preserves pending mass and successor
cursors, including 31,946 single-successor interruptions, and sums converging
histories without double counting. Its ordinary service API uses a wall-clock
allowance; work counts are diagnostic pause controls. These were small generated
and explicit rule fixtures, with at most 209 final states. No playing bot or
submission changed. Authentic-history cost and probability quality still need
prospective qualification. [Implementation, evidence and limits](native-weighted-belief-mechanics-2026-11-17.md).

## November 17 UTC — direct anytime policy finishes below advancement

All 56 games passed independent audit with zero forfeits. Native Policy scored
14/24 against repaired Growth and 11/24 against frozen v5. Neither advances.
It searched 128 median roots and over 700 median passes; broader search and clean
deadline handling did not establish a stronger checkpoint. Six of 19 losses had
some empty belief, and 51 of 59 large material drops had the later losing reply in
at least one search root. Those are descriptive, not proof every drop was a mistake.
[Scores, replays and limitations](native-policy-games-results-2026-11-17.md).
The next proposed architecture carries probability mass in the actual main
belief, with correct transposition and interruption accounting; no new job is
registered. [Design](native-weighted-belief-design-2026-11-17.md).

## November 17 UTC — repaired variants enter fresh matches

The V2 study is running with eight fresh safety games, then 24 normal games each
against Growth RC3 and frozen v5. Native Policy RC2 and Growth RC3 both include
the qualified publication-order repair; their clock and 128 roots are matched.
The comparison tests optional final material overrides, retaining required king
checks in both arms. Both complete cells must earn 15 points with zero forfeits
and clean audits. No default or arena change. Protocol:
`benchmarks/plans/sketch5-native-policy-games-2026-11-17-v2.json`.

## November 17 UTC — completed-pass preservation passes its Linux checks

All 40 qualification decisions passed independent review. In four paired fault
tests, each original lost its completed solver pass when the next expansion was
interrupted; each repaired variant retained a legal, king-checked decision.
Default-off parity, enabled fixed-work search parity, eight short-clock decisions
and both standalone package checks passed. Growth RC3 and Native Policy RC2 are
frozen research artifacts, with zero new strength games or release changes.
[Results and remaining preservation limits](pre-expansion-publication-results-2026-11-17.md).

## November 17 UTC — save each checkpoint before cancellable expansion

Native Policy RC1's eight safety games finished without forfeits, but the parent
had one evaluator deadline before saving any policy. The safety gate stopped
before normal games. Code review found a vulnerable publication order: a
completed equilibrium pass was followed by cancellable expansion before its
checkpoint. A separate opt-in repair now moves that checkpoint earlier on both
research variants. Its 40-decision Linux qualification is running, with explicit
fault injection and fixed-work parity; no strength claim or release change.
[Failure evidence and exact scope](pre-expansion-publication-2026-11-17.md).

## November 17 UTC — testing whether the completed search should choose the move

Native Policy 128 RC1 passed 16 qualification decisions, three injected
interruptions, default-off parity and standalone launch checks. An independent
audit verified that the native solver/evaluator and fixed-work search remain
unchanged. Its fresh Sketch5 games stopped at the eight short-clock safety games;
the conditional 24-game screens did not run. The candidate retains the required
king-risk checks but bypasses optional final material/catastrophe substitutions.
This is a new test, not a stronger checkpoint yet; both complete cells must reach
15 points. [Rationale and protocol](native-policy-publication-2026-11-17.md).

## November 17 UTC — deadline-driven growing search closes without advancement

Anytime Growth 128 RC2 scored **12.5/24 against frozen v5** and **13/24 against
fixed-tree anytime**, with zero forfeits. All 56 games including eight inherited
safety games passed independent review. Growth preserved a checked decision on
702 of 2,301 normal turns and searched roughly three times as many tree nodes as
fixed-tree anytime, but neither strength cell reached 15 points. Fourteen of its
16 final losses had search roots representing the danger; two ended after belief
exhaustion. A concrete rook trap shows a later material heuristic overriding the
solver's safer proposed move. No successor job, default change or upload.
[Results, replay analysis and preservation limits](anytime-growing-search-2026-11-17.md).

## November 17 UTC — growing the tree within the deadline

The first scheduler failed short-clock safety because optional material checks exhausted the allowance before a checked decision was saved. The standby-first repair passed all 48 regression decisions and four forced interruptions. Its eight fresh safety games completed without forfeits and passed re-audit; one had triggered a stale 8,192-node audit limit despite the registered 262,144 growth limit. V4 preserves those eight games and continues only the original 48 unplayed normal games, against fixed-tree anytime and frozen v5. All failures remain recorded; no default change. [Design, failures and evidence](anytime-growing-search-2026-11-17.md)

## November 17 UTC — time-budgeted search keeps a completed decision

The opt-in prototype passed the same 16 private-position checks on Mac and Sketch5. Linux full-width refinement increased from 608 to a median 10,981 iterations in 4.429 seconds within the original allowance. It first saves a fully checked move and reuses complete risk calculations; actual-controller guard and whole-turn fault injections retained that decision. Native belief cursors survived 320 paused updates per platform. No selected moves changed. Both audits passed; zero playing games or promotion. [Implementation, preserved failures and limits](deadline-driven-search-2026-11-17.md)

## November 17 UTC — reconstructing lost beliefs from the whole private history

Fogitos Sighting Recovery RC1 completed 48 normal games and eight safety games on Sketch5 with zero forfeits. It scored 14.5/24 against frozen v5, 6.5/12 against Auxiliary Recovery and 5.5/12 against Misty Resolve, missing advancement. Five of seven exhausted beliefs recovered, enabling 40 searched moves. Independent replay found that all 20 first losses of the true board in a separate corpus followed an invisible opponent move. Delaying that prune improved development persistence from 7/19 to 10/19 but missed the Mac timing gate. [Protocol, failed first cohort, startup repair, final results and replays](sighting-guided-recovery-2026-11-17.md)

## November 17 UTC — checking a 32-board plan on another 96 worlds

The broad check completed on 125/134 fresh turns. Across 72 matched terminal continuations, the wider move earned 16/36 and the deep-panel move earned 20/36. An independent audit of all zero-board episodes found a single-square private contradiction on 11 archived panels. [Experiment, package and replay analysis](residual-clock-private-search-2026-11-17.md)

## November 17 UTC — deep search on 32 boards with a private policy check on 128

At 58 identical turns the 128-board forecast covered every real reply, versus 221/232 draws of 32. We implemented deep-first planning and evaluated its chosen follow-ups on 96 additional worlds. On eight disjoint Linux fixtures this took 1.23 s versus 3.07 s for full depth, with identical top moves given enough time. The 750 ms limit prevented all eight broad completions. Seven recorded source turns had enough nominal time left for the wider work. A separate selective-reply player lost its fresh 112-continuation test against v5 and Resolve. Frozen v5 remains the checkpoint. [Protocols, outcomes, timing and replays](wide-private-policy-and-reply-search-2026-11-17.md)

## November 17 UTC — a defender that searches from its own view

Both frozen Linux bots took the promoted queen in all four private trials. The two engines predicted each other's decisions 94/120 times, compared with 39/120 for the behavioral model. A cheap learned second reply raised two-slot coverage from 34/93 to 45/93 on separate openings. Extending the better shortlist changed none of our first moves relative to equally deep ordinary search. Both scored 46/86 against v5 and 38/86 against Resolve on matched archived continuations. Frozen v5 remains the checkpoint. [Moves, independent audits and measured costs](private-defender-refutations-2026-11-17.md)

## November 17 UTC — broad move proposals and a small complete plan

A second core raised on-time planning from 22/80 to 66/80 on fresh Sketch5 positions at the same 247 ms median. In 128 matched terminal continuations, the full planner’s first moves earned 15.5/32 against v5 and 17.5/32 against Misty Resolve, compared with 21.5 and 18.5 for the original. A separate exact implementation ran 36% faster on Mac and preserved all 7,683 conditional moves. The opponent model predicted a rook recapture but undervalued a subsequent capture of the promoted queen. A blanket bonus for profitable captures worsened probability forecasts on a separate 352 replies. Frozen v5 remains the checkpoint. [Clock study, game and private-history evidence](parallel-reserve-2026-11-17.md)

## November 17 UTC — using private history to choose a two-turn plan

The original two-turn planner finished 12/24 against v5, 10/24 against Auxiliary and 12/24 against Misty Opening. The immediate opposing reply took the moving piece on ten of 21 changed second moves. History Plans weights compatible boards by the opponent king's private movement history and values material after the defensive reply. It completed 19/26 Linux decisions. An exact optimization saved 25% in paired Linux tests but completed 23/34 fresh decisions, below the required 28. Neither version played strength games. On the 11 Linux deadlines a separate eight-board plan agreed with the unlimited decision ten times, versus eight for the ordinary fallback. The timed Mac prototype reached full width on all 34 cases with both schedules. Frozen v5 remains the checkpoint. [Games, replay evidence, speed and qualification](strategic-options-2026-11-17.md)

## November 17 UTC — more private observations per second

Fogitos searched twice as many possible next observations in 3.51 seconds per complete decision comparison on Mac, down from 5.84 seconds. The process-reset optimization reproduced all 96 independent conditional searches in its parity test. In 80 fresh Sketch5 continuations, the original and both new first-move selectors each earned 21.5/40 across two opponents. Only five of 40 paired results changed. Frozen v5 remains the playing checkpoint. [Games, measured limits and search implementation](full-menu-observation-search-2026-11-17.md)

## November 17 UTC — searching the actual exchange and recapture

Exchange-aware boards and directed search scored 67.5/148 against v5 and 71/148 against Misty on matched archived continuations, versus 69.5 and 68.5 for ordinary search. Directed expansion tripled coverage of the recapture position and never changed the selected move on identical boards. In a separate 100-game replay audit, the exact heavy-piece threat was already represented in 23 of 27 sampled exposures with live boards. [Experiments, replay and next design](exchange-branch-search-2026-11-17.md)

## November 17 UTC — broader hidden-board selection plays 152 games

King Support searched 32 representatives from up to 1,000 private worlds. It located the actual enemy king on 99.0% of hidden searched turns against v5, compared with 89.7% for reranking. It scored 11/24 against v5 and 13.5/24 against each historical opponent, with zero forfeits. In all ten direct losses it was already behind on material eight moves before its final decision. Two private-history reconstructions show how a hidden rook or queen could take our queen after an ordinary quiet move. A whole-board prediction model improved piece placement on two transfer sets and missed both material-planning gates. [Independent results, move sequences, qualification and next experiment](king-support-and-whole-board-weights-2026-11-17.md)

## November 17 UTC — frozen v5 holds in the 100-game wide-search confirmation

Wide Refinement 128 scored 44/100 (32 wins, 24 draws, 44 losses) against v5 at 180+2. It reached 608 passes on 2,926 of 2,927 full-width decisions. Of 37 avoidable final king exposures, eight followed exhaustion and 29 occurred with search boards and a detected threat. All clocks, replays and 208 launches passed audit. [Confirmation and examples from both sides](wide-refinement-screen-2026-11-17.md)

## November 17 UTC — sharing work across hidden boards

The native frontier-dominance prototype reached 128 roots and 608 updates on every eligible private turn. The median paired turn was 3% faster, below its 5% gate, and none of 16 moves changed. [Fixed-tree timing, whole-turn qualification and code](frozen-frontier-dominance-2026-11-17.md)

## November 17 UTC — opponent king-hunt forecasts and wide confirmation

On 1,777 replayed decisions, the adaptive opponent-intent model missed its calibration and false-alarm gates. The unchanged 128-root, 608-pass Wide Refinement challenger subsequently scored 44/100 in its paired confirmation against v5. [Game analysis, model and protocols](opponent-king-hunt-2026-11-17.md)

## November 17 UTC — tactical representation at 128 search roots

Clocked Stratified RC3 scored 11.5/24 against a matched uniform control at 180+2. Across five reconstructed loss positions its draw reduced error in nearby king-square attack frequencies from 2.48 to 0.90 percentage points. In one live loss the true board was sampled and the actual escape exposed the king on 86/284 retained boards. Wide Refinement remains the challenger to validate. [Protocols, earlier failures and paired games](stratified-roots-2026-11-17.md)

## November 17 UTC — wide refinement qualifies against frozen v5

Wide Refinement 128 RC1 scored 15/24 (12 wins, six draws, six losses) against frozen Fogitos v5 on Sketch5. The challenger completed at least 608 iterations on all 659 decisions with 128 available boards, in a median 1.75 seconds at full width. There were zero forfeits. Five of its six losses ended with 128 roots and an immediate escape on the referee board. The frozen challenger qualifies for independent confirmation. [Screen and replay analysis](wide-refinement-screen-2026-11-17.md)

## November 17 UTC — 128 search roots and 608 completed solver passes

An opt-in Compiled Reach variant achieved 128 distinct roots and 608 full iterations on all 13 eligible Mac replay positions, taking a median 0.536 seconds per decision. Five selected moves changed. A separate Rust optimization improved fixed-work throughput 15.2%. [Matched decisions and parity checks](wide-refinement-608-2026-11-17.md)

## November 17 UTC — history weighting and deep-first scheduling against frozen v5

All 104 Sketch5 games completed and passed audit at 32 roots and 180+2. In the 24-game cells, v5 self-play scored 9, history weighting 12, deep-first 12 and both together 10. None reached 15. Ten of the eleven combined losses had a positive main belief on every move. [Scores, implementation and replay findings](history-frontier-factorial-2026-11-17.md)

## November 17 UTC — a learned king-location checkpoint completes 128 games

King Posterior scored 12/24 against v5, 11.5/24 against Auxiliary Recovery and 8.5/24 against Misty Opening, with zero forfeits across the tournament. Weighting the existing draw improved king-location forecasts but missed the strength threshold. [Frozen checkpoint and results](conditional-king-checkpoint-2026-11-17.md)

## November 17 UTC — learned short stretches of hidden moves

The model passed held-out reconstruction prediction (614 ambiguous hidden moves, mean per-game NLL 2.342). Five of six upstream Misty safety games ended on time. On fresh seeds the bounded controller played 72 normal-clock games without forfeits. Reconstruction scored 13.5/24 against plain and 12/24 against reranking, missing the advancement gate. Its 315 searched turns with newly supplied roots included zero recoveries on 12 naturally empty decisions. [Evidence and experiments](short-stretch-reconstruction-2026-11-17.md)

A separate v5 research copy prepares a tactical emergency move directly from the player's private view before spending the turn on belief upkeep. On 123 archived emergency positions its choice left nine immediate losses, versus 14 for alphabetical and 16.01 expected for uniform legal. These are one-ply development checks. [Implementation, controls and limitations](private-emergency-standby-2026-11-17.md)


## November 17 UTC — does wider search find attacks that change the result?

A two-check defensive search changed one move on 37 separate openings and cost one point in 296 matched continuation points. An offensive search then examined 9,583 private turns from 216 archived Sketch5 games. It identified five real winning attacks among 12 changed decisions in development. All seven changes across four openings in the v5 transfer cohorts missed the enemy king entirely. At every one of those turns the bot had examined its full retained belief, which included the actual board. The nine missed short wins that v5 could have started occurred in four games it eventually won. V5 remains the submission choice. [Protocols, runs and replay examples](private-forcing-lines-2026-11-17.md)

A third private search chose a move distribution to minimize the worst regret across possible king squares. It mixed on 25/37 transfer openings. Compared with choosing by mean board value it gained 0.05 expected points across the same 296 terminal points. The original Fogitos move scored 141/296, versus 134.05/296 for the mixture. [Independent paired scoring](../results/sketch5-king-location-regret-2026-11-17-v1/paired-results.json)

## November 17 UTC — which hidden positions deserve search?

Giving both proposed moves an opponent reply on every sampled board increased coverage from 23% to 100%. The resulting decisions earned two extra points out of 256 over the original move on saved Linux continuations. One eight-loss knight capture exposed a hidden queen-and-rook line. The main belief contained the threat, but both 32-board draws missed the new private view. A second prototype sampled worlds by what each proposed move could reveal. It improved private-view coverage, then changed three moves in 37 independent openings and gained one point out of 296. Both decision tests missed their strength gates. Threat Reply RC1 remains available as a playable challenger and v5 is the submission choice. [Two experiments, replay evidence and the proposed next architecture](comparing-middlegame-replies-2026-11-17.md)

## November 17 UTC — choosing a search from the private position

Sketch5 completed 596 decisions on 149 saved middlegames with zero process failures. Live Belief and Tactical Frontier chose different moves in 39/295 same-seed search comparisons. On a second seed each changed its own choice about a third of the time. The first seed produced 13 development and seven held-out disagreements, one short of the required eight held-out positions, so zero continuation games ran. In a postgame audit both private samples flagged all 198 legal moves that would have exposed the king immediately. The study supports testing longer continuations and the causes of decision variability. V5 remains the submission choice. [Evidence, example game and next experiment](choosing-tactical-search-by-position-2026-11-17.md)

## November 17 UTC — two ways to combine checkpoint evidence

Across 28 held-out positions with tied immediate king danger, a larger scan and private lookahead each found one extra immediate survivor. The modeled survival interval against native search included zero. Two opening-based checkpoint selectors also missed their qualification rules. One picked Live Belief in all 48 games. The other chose Tactical Frontier in 10/24 openings against its weakest matchup and 9/24 against its strongest. [Results, replays and next comparison](tied-defenses-and-checkpoint-routing-2026-11-17.md)

## November 17 UTC — Threat Reply completes its five-opponent tournament

Threat Reply beat v5 head-to-head, 15.5/24, and scored 12.5/24 against Tactical Frontier, 13.5/24 against Live Belief, 9.5/24 against Auxiliary Recovery and 12.5/24 against Misty Opening. V5 scored 29/48 to its 22/48 on the two matched historical opponents. All 176 games passed audit. In 38 of its 45 losses the final private sample already warned about the move played. One decision earlier, 20 samples contained the exact check that followed, and the replayed native ranker offered it in 11. The private opponent model scored worse at selecting a single attack. [Checkpoint, matched results and losses](threat-reply-checkpoint-2026-11-16.md)

## November 16 UTC — Tactical Frontier wins its head-to-head screen

Tactical Frontier scored 17/24 directly against v5, 9.5/24 against Auxiliary Recovery and 13/24 against Misty Opening. On identical historical-opponent seeds, v5 scored 11.5 and 15.5. All 128 safety, candidate and control games passed audit. Tactical Frontier is frozen for cross-play. Its historical-opponent scores missed the submission threshold. [Playable package and match results](tactical-frontier-checkpoint-2026-11-16.md) · [Private material and full-belief audit](private-material-exchange-continuations-2026-11-16.md)

## November 16 UTC — Live Belief and Visible Defense playing checkpoints

On the separate Tactical Frontier seeds, the immediate Live Belief parent scored 13.5/24 against v5, 14/24 against Auxiliary Recovery and 14.5/24 against Misty Opening. All 72 matched controls passed audit. Each paired interval for the change in score includes zero. [Matched parent evidence](tactical-frontier-checkpoint-2026-11-16.md#what-the-new-search-contributed)

Live Belief finished all 128 games without a forfeit or a logged error. It scored 10.5/24 against v5 and 31.5/48 against the two historical opponents, where v5 scored 24.5/48. The Linux package is frozen as a research opponent. All 11 direct losses still had sampled boards warning of the losing move. Visible Defense stopped under its original audit at 7/13 directly. [Playing checkpoints, paired scores and replay evidence](visible-defense-and-live-belief-checkpoints-2026-11-16.md)

## November 16 UTC — a combined playing checkpoint

Fogitos Search and Value RC1 combines the tested opponent-slip solver and learned Fog of War evaluator in one Linux archive. All 176 games passed. RC1 scored 11/24 against the deployed release, 15/24 against Auxiliary Recovery and 14.5/24 against Misty Opening. Both component parents scored 11.5/24 directly against the release. Five of six direct draws repeated while every sampled board showed a large lead. RC1 is preserved for research; v5 remains the submission choice. [Package and match plan](search-and-value-checkpoint-2026-11-16.md)

## November 16 UTC — private middlegame exchange forecasts

Two move selectors now forecast an eight-ply exchange from the acting side’s search roots. A neural forward model improved played-move prediction in 96 development games, though both models assigned too much probability to immediate king losses. We sealed their decisions for 32 fresh middlegames before collecting outcomes. All 512 native continuations completed cleanly. The wide and neural private simulators scored 3.32 and 3.71 percentage points below the native move, respectively. [Methods, decisions and evidence](private-middlegame-exchange-2026-11-16.md)

## November 16 UTC — full games with the learned search evaluator

In the 104-game Sketch5 study, the learned evaluator scored 12.5/24 against Auxiliary Recovery and 16/24 against Misty Opening on normal clocks. The release scored 13 and 14.5. All games completed cleanly. No challenger turn exhausted the belief, and eight of its 17 losses were inescapable by the final decision. A separate neural evaluator trained using 1,920 alternative-move continuations missed its offline move-selection gate. [Playing results and private replay](learned-native-search-value-2026-11-16.md) · [Alternative-move training](counterfactual-native-search-value-2026-11-16.md)

## November 16 UTC — learning values inside the native search

The 208 hidden-history continuations completed with zero failures. Estimating a separate move for each hidden history using a single repeat scored 5.29 percentage points below sharing the evidence on held-out repeats. Fogitos Learned Search Value RC1 instead learns across complete games and uses the learned evaluation throughout native search. It reduced game-weighted Brier loss from 0.15285 to 0.14464 on 82 held-out games, beating scalar recalibration at 0.14817. The wall-clock Linux match study has launched with frozen release controls and two opponents. [Evidence and match protocol](learned-native-search-value-2026-11-16.md)

## November 16 UTC — training on multiple histories behind one private position

All 368 crossed continuations finished. The frozen learner gained half a point in 92 against each defender on the offered move pair. The five new moves it would actually propose on its own menu have no matched outcomes in that study. In a separate architecture test we qualified a simulator for offline self-play that revisits earlier hidden moves and jointly redraws the recent ones. At equal sample count its median rose from 5.5 distinct boards for the recent-window control to 9.5. Replay preserved our private inputs and reconstructed what the opponent would have seen and played. Training coverage improved. Playing strength remains unverified. A separate 208-continuation Sketch5 study is testing two strong engines on pairs of naturally occurring histories that look identical to one player. [Results, replay examples and training API](private-followup-advantage-2026-11-16.md)

## November 16 UTC — learning to act on a change in private observations

A return model trained on 305 games improved held-out game-score prediction when it could see the bot’s possible boards. A planner that used it to choose a different follow-up for each observation scored 73/156 against Fogitos and 76/156 against Resolve, compared with native’s 87.5 and 79. The candidate missed its playing gate. The next study crosses the same two moves with two distinct private observations in 23 opening families. Its 368 prospective continuations are registered on Sketch5. [Experiment, replay and next study](contingent-policy-and-crossed-game-returns-2026-11-16.md)

## November 16 UTC — opponent history, counterfactual moves and a live reply model

Across 48 games the private opponent model improved hidden-piece forecasts but missed its king-exposure calibration requirement. An audit of 9,087 alternative moves found that native worlds represented every one of 478 immediate exposures. In 18/20 examined losing decisions the independent guard saw a possible threat against every legal move. All 96 matched strength games finished without forfeits. The forward-only checkpoint earned 14.5/24 against Auxiliary Recovery and 14/24 against Misty Resolve. Frozen v5 earned 15 and 13. All 16 candidate losses ended with a live belief. A separate prototype grouped 1.16 million hypothetical paths by the private observations the player would actually see. It represented 148 of 151 observed continuations. [Architecture, decisions and scores](contextual-history-and-replies-2026-11-16.md)

## November 16 UTC — modeling the opponent inside native search

All 216 matched continuations finished. Combining independent native searches cost 4/54 points against Fogitos and gained 0.5/54 against Misty Resolve. A new whole-game checkpoint kept one opponent type per simulated line. It scored 9.5/24 against Auxiliary Recovery and 13/24 against Misty Resolve, with zero forfeits. In 20 of 21 losses the final decision still used search with compatible boards. A separate model trained on the simulated defender’s own fogged view predicted moves better against both external opponents. A single traversal carrying both types preserved the numerical results and increased median solver throughput by 24% on Mac and 17% on Linux; the Linux run missed its 20% target. [Full scores, annotated replays and checkpoint](persistent-opponents-and-hidden-moves-2026-11-16.md)

## November 16 UTC — comparing learned play to independent native searches

All 240 full games finished with zero forfeits. Retraining the private network improved expert move prediction, yet its four-board search scored 5/24 against Fogitos and 4.5/24 against Auxiliary Recovery. Frozen native Fogitos scored 16 and 13. The retrained player still held compatible boards on the last move of 34/35 losses and was already down at least three material points five own moves earlier in 33/35. Separately, three opponent-specific networks predicted replies better, but choosing moves with them failed against Resolve. A second native solve changed 23 decisions in development and independent searches favored those changes on average. A new 216-continuation experiment is playing on Sketch5, comparing both moves to game end across 27 new openings. [Full games and worked replays](on-policy-distillation-2026-11-16.md) · [Opponent models and prospective search test](population-and-native-ensemble-2026-11-16.md)

## November 16 UTC — a private-history player trained on its own search positions

All 192 matched continuations finished. Across 48 paired comparisons per opponent, the hybrid's first move gained half a point over the native proposal against Fogitos and drew even against Resolve. A new network learned from the full native search distribution at 1,898 turns the hybrid reached. On 2,435 decisions from 55 separate archived games, it raised first-choice agreement from 29.7% to 31.3%. Four new normal-clock pilots are playing on Sketch5, opening a 240-game test of both generations with and without online search against Fogitos and Auxiliary Recovery. [Scores, replay examples, checkpoints and match protocol](on-policy-distillation-2026-11-16.md)

## November 16 UTC — playing the learned policy with native board search

All 144 games finished with zero forfeits. The network with native search scored 6.5/24 against Fogitos and 1.5/24 against Misty Resolve. Native Fogitos scored 10 and 11.5 on the same schedule. The hybrid still had boards on the last move of 33 of its 37 losses. The private archive contains 1,971 hybrid decisions and 1,898 fresh native policy distributions. The next study branches one disagreement per game and measures terminal points when the same hybrid plays on under each first move. [Scores, replay analysis and follow-up protocol](apprentice-world-search-2026-11-16.md)

## November 16 UTC — two private-history players against frozen search

All 16 Sketch5 games finished with zero forfeits. Learning from 1,499 top-team games before training on native play raised held-out top-three agreement from 44.5% to 47.9%. The pretrained player scored 0.5/8 against frozen Fogitos and the native-only student scored 1/8. In 10 of their 14 losses a legal alternative could have kept the king safe for another turn. In separate archived native decisions the native sampled boards flagged 132 of the pretrained player's 133 exposed moves. The proposed player gives a learned policy and value access to simulated boards and trains them on search-guided play. [Checkpoints, scores, replay evidence and next architecture](private-search-apprentice-2026-11-16.md)

## November 16 UTC — testing whether entire policies work together

All 384 Sketch5 continuations finished. On 32 held-out openings, the private policy selector scored 28.5/64, the same as native Fogitos, while always playing Misty Resolve scored 33.5/64. We independently replayed 31,016 plies and verified all 768 engine exits. A separate search checkpoint scored every legal reply on every sampled board, totaling 205,442 replies. Better opponent prediction and lower terminal prediction error still gave inferior move choices against Fogitos on both panels. A third study found too few repeated private openings to train deployable specialists for two of the top three teams from the available eligible games. The next design trains a player on returns from its own search-guided follow-through against a population. [Experiment results and checkpoint design](search-policy-direction-2026-11-16.md) · [Opponent model and value studies](native-response-search-2026-11-16.md)

## November 16 UTC — what broader search bought in terminal game points

Across 76 archived private decisions we evaluated every retained board, 2,282 in total. Even with exhaustive coverage of these samples the shallow model selected moves scoring below native Fogitos against both defenders in both cohorts. In one replay it saw all four worlds containing the dangerous rook and still picked the losing pawn push. A separate learned player improved expert top-three agreement by about two percentage points and missed its king-risk and game-advancement criteria. The next proposed comparison trains the opponent model and continuation value with the strategy that plays subsequent moves. [Breadth, paired scores and worked replay](multifidelity-world-search-2026-11-16.md) · [Learned player and archived games](afterstate-geometry-2026-11-16.md)

## November 16 UTC — learning from whole-game follow-through

Across 576 complete local games a player trained on simulated alternatives gained 2.1 percentage points over terminal-only training (paired 95% interval −6.5 to +10.7). Both opponents saw different results. On Sketch5 all 304 matched continuations finished. Against frozen Fogitos a teacher correction earned 7.5 extra points when the student played on and cost 1.5 when native search played on, each out of 76. The next 384 continuations use distinct native openings and assign a complete search policy to the acting seat. [Results, private replays and registered next study](fitted-private-search-and-native-followthrough-2026-11-16.md)

## November 16 UTC — four-move goals and search over private sightings

Two fit seeds and 768 whole games tested a player trained on expert four-move achievements. Keeping a goal chosen for predicted wins scored 18.75 percentage points below reconsidering the goal mixture each turn. An independent recursive planner changed 21 of 39 native moves. Across archived terminal continuations those choices scored 84/156 against Fogitos and 74.5/156 against Misty Resolve, below the native move's 87.5 and 79. Both candidates missed their advancement criteria. [Matched results, replay examples and next architecture](observable-goals-and-search-2026-11-16.md)

## November 16 UTC — search teaching on learner-visited positions

The elite opening policy earned 16/24 against Auxiliary Recovery, 13.5/24 against the release and 12.5/24 against Misty Resolve. Only the first matchup improved on the paired native control. A learned private player trained on all legal moves' native values also missed its offline gate on 62 held-out games. Two independent searches agreed on 19 corrections to the reward-trained student's own decisions. In 304 completed continuations the corrections improved the learner from 2.5 to 10 points out of 76 against release Fogitos and from 6 to 8 out of 76 against Misty Resolve. Only the first interval excludes zero. The follow-up put native search in control of subsequent decisions in the same 304 branches. [Verified scores, examples and study records](joint-history-and-native-openings-2026-11-16.md#terminal-results-with-the-student-playing-on)

## November 16 UTC — testing learned policies against native search

A policy trained on its own game outcomes went 3W/1D/68L against three native defenders. A separate end-to-end private player trained on hidden positions, expert moves and terminal returns also scored below native search on 39 retrospective positions. The next learning experiment asks frozen search to teach from the positions the student actually reached. Thirty-six private inputs are sealed, covering both colors and 21 seed families. The independent opening-policy cohort passed six safety games and started its 144-game screen. [Model comparisons, full-game losses and next learning round](joint-history-and-native-openings-2026-11-16.md)

## November 16 UTC — changing the player's memory and training objective

A recurrent tracker learned from 72,445 plies and predicted hidden squares more accurately on 96 held-out games. In 384 whole games that bought 1.5/64 points against the stronger learned defender and cost 1/64 against imitation. A simulator with perfect knowledge of immediate king danger gained 14/64 against each, while two private attempts to transfer that advantage to native search changed only five decisions in 144 archived games. A separate convolutional move policy missed its offline criterion. [Experiments, worked positions and next architecture](private-move-belief-2026-11-16.md)

Sketch5 finished all 540 terminal continuations in the four-turn plan test. The full plan tied native at 19/24 against Fogitos and scored 20/24 against Resolve to native's 18.5. The held-out gain was uncertain in both matchups. The independent 144-game test of the previously reward-trained player started at 11:01 UTC. [Four-turn scores](search-supported-plans-2026-11-16.md) · [Whole-game benchmark](terminal-plan-selfplay-2026-11-16.md)

## November 16 UTC — a player trained on the outcome of its own plans

Two independently trained policies improved over imitation in 768 complete local games. In a further 768 games, keeping the old move rankings and using the trained sampling probabilities reproduced most of the gain. Learned rollouts still trailed native search on the matched continuation panel. Private-history review found a hidden enemy occupation that the last-seen encoder recorded as our own bishop. The first checkpoint and its imitation control are registered for a 144-game Sketch5 comparison against three search engines. [Checkpoints, scores and replay evidence](terminal-plan-selfplay-2026-11-16.md)

## November 16 UTC — training a player to follow through on its own plans

Sketch5 is running a matched terminal-return study using 96 training openings and 24 separate validation openings. The same selected private policy can direct four consecutive own moves after seeing the opponent's replies. The runner trains a selector on its gain over ordinary search, freezes the weights and then independently tests the first move and its follow-up. The first live execution changed two of four decisions. [Design and example](search-supported-plans-2026-11-16.md)

## November 16 UTC — all 192 whole games and four-turn plan learning

The combined ordering/value player scored 12.5/24 against Fogitos and 14/24 against Resolve. Frozen native scored 14 and 15.5. Every game passed its audit. There were 72 candidate losses by king exposure, including 66 with a live belief. A four-turn private plan model improved follow-up prediction on 180 held-out arena games from 42.73% to 43.54% top-three; its 0.0134-nat log-loss improvement fell short of the 0.020 target. The next design would train plans on matched terminal returns when they actually control subsequent decisions. [Scores, replays and architecture](private-action-returns-2026-11-16.md)

## November 16 UTC — private players and planning to the end of the game

On 60 positions the simulated player chose 15 different moves from Fogitos and tied or gained one point out of 120 against each of two strong defenders. Repeating the simulations on the actual hidden board changed 17 decisions and lowered both point totals. A stand-alone private player earned 43/48 against two cheaper opponents, compared with 44/48 for each control. Teaching a batched private opponent from every native move score improved log loss and missed the top-three agreement gate. The next design gives the learned plan control of multiple decisions before measuring its return. [Models, replays and results](private-action-returns-2026-11-16.md)

## November 16 UTC — learned move ordering and continuation values in native search

All six short-clock games passed on Sketch5. Combined scored 0/2, ordering 1/2 and value 2/2 on one seed. Sixteen normal-clock games started in parallel. The 192-game factorial compares both learned components alone and together over full games against Fogitos and Misty Resolve. The first ordinary protocol turn consumed 2,487 learned exploration draws and changed 7,946 leaf values. Playing strength is under evaluation. [Model, qualification and match design](full-menu-search-2026-11-16.md)

## November 16 UTC — search with a learned model of the opponent's reply

All 544 fresh Sketch5 continuations finished with zero failures. Frozen choices from a model searching private future views earned 63.5/120 against Fogitos and 61.5/120 against Misty Resolve. The same network choosing directly scored 63 and 55.5. Native search scored 64.5 and 64. A second training seed also missed the two-opponent criterion. The actual top-five moves earned 68 and 62 when Fogitos took over after one move. The next architecture should train a full-menu policy and continuation evaluator inside search and measure their interaction over complete games. [Training, playing results and a queen-trade example](private-dynamics-architecture-2026-11-16.md) · [Independent teacher comparison](elite-decisions-2026-11-16.md)

## November 16 UTC — a learned player that searches over private futures

The first stochastic private-history model trained on a mixture of arena trajectories and matched interventions. The underlying corpora contain 1,499 public training games and 1,128 terminal continuations. On the initial validation sample the developmental checkpoint identified 39.3% of changed square symbols, trailed copying the previous view on overall accuracy, and averaged 1.14 effective outcomes out of four. The proposed whole-player comparison uses the same network with and without lookahead, then tests each against independent opponents. [Architecture, limits and checkpoint](private-dynamics-architecture-2026-11-16.md)

## November 16 UTC — results across 1,128 terminal continuations

The 376-branch study and the 752-branch follow-up are complete and independently audited. Four-board planning gained 9.5/74 points over one board against Fogitos and lost 0.5/74 against Resolve in the first study. On fresh positions it gained 4.5/156 and 6/156. Native Fogitos had the highest point total in each of those four comparisons. The follow-up's two four-versus-one paired intervals include zero. An observation-dependent follow-up rule, learned attack-map weighting and a selector trained on terminal returns also missed their gates. The next comparison asks whether moves from the top five earn more points from matched private positions. [Fresh scores and worked examples](population-planner-returns-2026-11-16.md) · [Expert decision study](elite-decisions-2026-11-16.md)

## November 16 UTC — comparing plans across hidden boards

In the 376 completed continuations, four boards versus one gained 9.5/74 points against frozen Fogitos and lost 0.5/74 against Misty Resolve. Native search had the highest total against both. A follow-up planner evaluates observable follow-up moves on separate boards, with 12 proposed changes frozen for 39 fresh positions. [Scores, worked example and prospective test](private-policy-trees-2026-11-16.md)

## November 16 UTC — four-ply plans and ordinary positions

Across 24 complete games, Fogitos missed five verifiable four-ply wins but still won three of the four games involved. All five winning moves had support among the logged search boards. A solver requiring the same follow-up for identical private observations found no all-roots change in 1,102 qualified turns. The parallel 752-continuation study will also evaluate a frozen choice rule and a teacher using Fogitos's own private search eight plies into a rollout. [Implementations, games and scores](contingent-king-search-2026-11-16.md)

## November 16 UTC — repeatable gains from changing a move

A new model trained on 1,680 terminal games across two defenders kept the incumbent move at all 39 fresh positions. Even a teacher given half the historical rollouts failed to show a reliable gain on the remaining repeats. Ranking by a private material-and-visibility forecast eight plies into the game scored below native against both defenders. Sketch5 is collecting 752 independent continuations to check how well the underlying move preferences reproduce on fresh histories. [Results, replay examples and live status command](population-planner-returns-2026-11-16.md)

## November 16 UTC — choosing among planner moves

A ranker trained on 840 terminal continuations changed the native move at one of 39 fresh positions. Two neural networks trained on whole-game outcomes scored below a material-and-visibility baseline on 91 reserved games. A third model predicted the effects of individual moves more accurately on both reserved cohorts. Its selections scored 19.25/37 against Fogitos and 19.75/37 against Misty Resolve, compared with 22 and 19.75 for native moves on the same archived continuations. None qualified for new strength games. [Results, checkpoints and proposed search architecture](private-position-and-transition-values-2026-11-16.md)

## November 15 UTC — planning over different hidden boards

All 376 Sketch5 continuations finished cleanly. Spreading the same four modeled replies across four possible boards earned 41/74 against frozen Fogitos versus 31.5 for one board and 44 for the native move. Against Misty Resolve the scores were 33, 33.5 and 39.5. An independent audit verified all 27,115 plies and both seats' private histories and clocks. The shallow four-board planner missed its integration gate. [Outcomes, examples and next architecture](observation-planner-2026-11-15.md)

A two-sided solver mixed first moves in 10 of 22 private positions, but the native move scored higher on held-out boards. At ply 24/25, all logged search roots together missed the next observed sequence in 19 of 96 games. Picking boards by predicted observations improved forecast accuracy and reduced held-out move value. A separate evaluator trained on 1,152 completed native-engine continuations also missed its prospective action-ranking gate against both defenders. [Implementation, audits and model results](two-sided-private-planning-2026-11-15.md)

The standalone learned policies have finished all 216 games against the frozen population. The strongest of them earned 3/24 against frozen Fogitos, 1/24 against Misty Resolve and 2/24 against Auxiliary Recovery. All 216 replays and clocks passed the second audit. On 54 of that policy's 66 losses the eventual attacker was outside its view before the last decision. [Results by checkpoint and opponent](private-policy-iteration-2026-11-15.md)

## November 15 UTC — a whole-policy improvement experiment

The main track now trains a recurrent player on alternative moves from ordinary, prespecified positions in games it reaches. A simulator branches every legal action and plays both sides from their private histories. Two students share the same starting weights and training positions. One learns from one terminal continuation per action and the other from eight. The 768 fresh evaluation games are complete. Against the starting student, the one- and eight-continuation policies scored 69 and 54 points out of 128. Against the held-out RL policy they scored 68 and 56. The eight-continuation checkpoint failed to advance. All three frozen players now have a separate 216-game absolute benchmark against full search opponents. [Architecture, baselines and experiment](private-policy-iteration-2026-11-15.md)

The previous recovery study completed all 288 matched continuations. Spending up to one-third of the clock and its shorter variant earned identical totals against each defender. The fast emergency move alone earned three more points against the release and half a point fewer against Misty Resolve, each out of 48. A separate replay audit verified that survival of a turn carries information about hidden attacks. [Results and limitations](emergency-clock-and-survival-2026-11-15.md)

## November 15 UTC — scouting, capture choices and emergency play

An action-conditioned scouting policy changed five moves on replication. All five scored worse in the short tactical simulation. The simulation overestimated how often top teams take a highest-value visible victim (52.7% predicted versus 23.4% observed). An older 20 ms emergency policy avoided four of 12 immediate king losses across 113 traced Linux turns. From the first changed emergency across 16 independent seeds, 128 terminal continuations scored 16/32 versus 11.5/32 against frozen Fogitos and tied 10/32 against Misty Resolve. Both targets in all 19 available low-risk knight forks were hidden. [Methods, private replays and evidence](scouting-and-emergencies-2026-11-15.md)

## November 15 UTC — recaptures, positional sacrifices and rollout transfer

A three-ply exchange calculation rejected all 32 held-out attacks that increased immediate material loss and retained six forced wins. It still scored 34.5/56 versus 36/56 for ordinary play against Misty Resolve on archived development continuations. Looking for hanging pieces in ordinary play yielded seven changes across 448 games. A separate test used one matched pair of completed continuations to choose a move. Across 66 origins, it scored 49.8% against a different defender and repeat versus 47.0% for the original move. Across eight privately indistinguishable hidden-board pairs it scored 45.3%, below always choosing the alternative (54.7%). All three missed their advancement rules. [Experiments, replay examples and results](recapture-replies-2026-11-15.md)

## November 15 UTC — forcing attacks and early king traps

An early warning caught seven of nine held-out forced losses, versus three for the original warning at the same alert count. Widening the possible responses gained one point against frozen Fogitos and tied Misty Resolve in 112 terminal continuations. On offense, a private-board scan found ten new forced wins on 66 switches, including two games originally lost. In 224 matched continuations it scored 28 versus the original 32.5 points against frozen Fogitos, and 27.5 versus 36 against Misty Resolve, out of 56 per arm. A safe recapture helped explain which defenses opponents actually found. Neither playing policy advanced. [Design, replay examples and results](early-king-traps-2026-11-15.md)

## November 15 UTC — tactical escapes, terminal points and the draw clock

Sketch5 played 96 matched continuations from 12 privately selected dangerous positions. The frozen move scored 4.5/24 against each defender. An extra tactical search scored 5.5/24 against frozen Fogitos and 6/24 against Misty Resolve. Simply choosing the lower-risk move scored 5.5/24 against each. The tactical search failed its advancement rule. Three draws in one position explain most of the tangible benefit of escaping an immediate capture. A separate public-replay study found one game with a privately certifiable choice to reset the approaching 50-move draw in 1,896 distinct games, and none in our own 139-game archive. The next positional hypothesis is recognizing a loss of safe replies one turn earlier. [Experiments, examples and replay evidence](durable-defense-and-draw-clock-2026-11-15.md)

## November 15 UTC — defensive sampling and promotion timing

The frozen release already flagged all three verified immediate rescues from an extra uniform scan. A 96-game archive analysis found that a scan grouped by attacker direction prevented two immediate losses and introduced one. On separate positional probes, nine of ten proposed pawn pushes could force a safe next-turn promotion on their actual boards, but the original policy won all ten games. Only one of 192 games supplied a comparably safe defense that substantially restricted the opponent’s replies under the tested rule. All are replay or continuation diagnostics. [Methods, negative results and game examples](defensive-time-and-promotion-tempo-2026-11-15.md)

## November 15 UTC — opponent visibility and selective clock use

Hidden Attack RC1 finished 10/24 against the frozen submission and 13/24 against Misty Resolve with zero forfeits. It changed two moves in 2,226 normal-clock turns. One winning underpromotion missed a queen promotion that forced a win against all legal replies on the actual board. Hiding our own king created genuine positional ambiguity in 27/40 archived opportunities, but 128 paired terminal continuations scored the privacy-based policy 11.8 and 12.2 percentage points below native play at eligible positions against the two defenders. Both ideas remain research results. A private danger warning fired on 166/2,208 ordinary search turns, including all 17 normal-search terminal losses. Extra defensive computation on these turns is the next clock hypothesis. [Full methods, checkpoint, paired controls and examples](hidden-attacks-and-king-location-2026-11-15.md)

## November 14 — attacking through indistinguishable moves

Across two 72-game cohorts, 16 privately flagged attack pairs required different defenses on eight actual boards. The cohort split was one of eight and seven of eight. A 50 ms short-circuit detector reproduced all 16 positive selections on 137 timed local positions. All 208 registered matched continuations finished. Hidden-pair mixing gained 8.6 percentage points against frozen Fogitos (paired 95% interval +2.3 to +16.4) and 3.1 against Misty Resolve (−0.8 to +7.0). The predeclared deterministic member scored higher than mixing against both opponents. The separate king-mobility override lost 1.5 points against frozen Fogitos on 68 comparisons and tied Misty Resolve. A 50-move draw warning never fired in 11,628 release decisions. [Experiments and case examples](position-leverage-2026-11-14.md)

On 25 new empty-belief histories, 13 yielded a tactical move and only one agreement stop saved meaningful time. A once-per-game debit averaged 3.35 seconds over 244 games and avoided one immediate king loss in retrospective analysis. [All private paths, failure counts and clock audit](recovery-agreement-2026-11-14.md)

## November 14 — spending the clock to recover an empty belief

Replaying private history with up to one third of the remaining game clock restored boards in 10/14 genuine first exhaustion events, versus 6/14 at 750 ms. Descendants survived two more recorded own turns in 8/14 versus 3/14. All five added persistent recoveries came from the second seven-game subset, so the mechanism missed its replication requirement. The 442 seconds charged across 144 originating games average 3.07 seconds per game. An independent census of the submitted binary found five empty-belief terminal losses among 29 losses. [Cases, clocks and audits](banked-belief-recovery-2026-11-14.md)

The separate King Information RC1 passed both Linux protocol seats and committed both archived interventions correctly. Selecting the move that reveals more about the enemy king earned more points against both opponents on both world sets across 128 continuations. Both factual-world confidence intervals still included zero. [Checkpoint and paired outcomes](king-information-checkpoint-2026-11-14.md)

## November 14 — opponent-weighted search and 64 hidden-queen continuations

Fogitos Reply Reach RC1 built identically on Linux and used the fitted opponent probabilities in 12/12 held-out decisions. Only one final move changed; the two-change gate stopped full games. In 64 terminal branches from one repeatedly lost opening, Bd2 outscored Be3 against both opponents with equal weighting over the eight hidden queen positions; one observational weighting tied against Resolve. The public outcome-based opening table and the separate two-world training-supply check also missed their gates. The frozen release remains selected. [Checkpoint, replays and test results](opponent-reply-reach-2026-11-14.md)

## November 14 — two playable checkpoints and a repeated opening loss

Compiled Small Pool RC1 scored 7.5/24 against Auxiliary Recovery, including one opponent startup forfeit, and 15/24 against opening-only Misty. The new search widened on 74 turns. Three losses repeated the same eight-board opening decision. Second Opinion RC1 completed 31 second searches on 48 fresh private positions. The searches disagreed eight times and changed three moves, one below the registered requirement. All 32 terminal branches from a separate earlier cohort completed. Original and alternate moves tied 4/8 each against frozen Fogitos and scored 3/8 and 4/8 respectively against Misty Resolve. Both ZIPs are available for research. [Checkpoints, private traces and full results](second-opinion-checkpoint-2026-11-14.md)

## November 14 — opponent mistakes inside the solver

Two independent 32-board searches on the same validated private belief fit the original turn deadline in 10 of 16 fresh decisions. They considered a median 25 additional boards and disagreed on four moves. Zero moves passed the rule requiring an immediate king-risk improvement on both samples. Running one wider 64-board search previously cost a third of the completed iterations. [Private-position tests and next comparison](opponent-slip-search-2026-11-14.md)

Opponent Slip Search RC1 scored 15.5/24 against Auxiliary and 13/24 against opening-only Misty. Compiled Reach RC1 scored 14.5/24 and 15.5/24 respectively. The two screens comprised 104 games including safety, with zero forfeits. Compiled Reach RC2 fixes the packaged solver's recovery path for inconsistent information sets. It passed the full Linux suite and delivered a median 2.54× solver speedup at equal work. These results establish a faster research base. [Checkpoint, replays and Linux benchmark](opponent-slip-search-2026-11-14.md)

## November 14 — two frozen predictors and a new playing checkpoint

Forecasting sliding attacks from past sightings found one immediate rescue in 48 fresh tournament games. Native risk counts found the same one. The learned rule stopped before strength games. Complete Small Pool RC1 finished 15.5/24 against Auxiliary and 14.5/24 against opening-only Misty with zero forfeits. An independent 48-game hidden-promotion forecast replication also missed its threshold. [Checkpoint and evidence](small-pool-and-slider-checkpoints-2026-11-14.md)

## November 14 — king-balanced search checkpoint

The wider private sample found the real enemy king on 116 of 120 turns where normal search missed it. The new playing checkpoint used a more representative 32-board root sample on 1,212 decisions. It scored 13/24 against opening-only Misty and 14.5/24 against Auxiliary Recovery, below the 15-point requirement for both, with zero forfeits. In all 17 losses the native guard had already seen danger. [Playable checkpoint, scores and examples](private-king-balanced-roots-2026-11-14.md)

## November 14 — private-history danger and enemy-king tracking

The action-risk model trained on 336 games. Tests on 48 fresh games against two held-out opponents identified three immediate rescues and four new exposures across 38 suggested changes. All 52 games including safety finished without a forfeit. Tracking every reachable king square corrected real hidden-king errors but predicted the square less accurately than the native histogram. A missing-mass estimator also failed its separate evaluation. Keep the current release. [Models, archived and fresh comparisons, and replay evidence](private-history-action-danger-2026-11-14.md)

## November 14 — three playable checkpoints stress-tested in 184 games

King Escape RC1 scored 10.5/24 against the release and 11/24 against Auxiliary Recovery. Verified Escape RC2 scored 15.5/24 against the release, 14/24 against Auxiliary and 11.5/24 against Misty Resolve. Before Fog Opening RC1 scored 14.5/24 against Auxiliary and 11.5/24 against the release. All 168 tournament games and 16 short-clock games finished without forfeits. The population screens ruled out promoting any of the three. The opening intervention replaced 3.d4 eight times. In the broader RC2 test, 23 of 26 losses came from normal search that had already seen danger. The three frozen ZIPs and all replay audits are archived. [Checkpoint packages and evidence](king-escape-checkpoints-2026-11-14.md)

## November 14 — learning how to move when the same view hides two boards

## November 14 — three playable checkpoints and 184 full games

RC1 finished 72 normal-clock games with 14/24 against the frozen release, 12/24 against Auxiliary Recovery and 14.5/24 against Misty Resolve. It changed 347 moves across 65 games. A one-move replay comparison identified a switch that directly exposed the king. The second checkpoint, RC2, blocks such switches when sampled boards already show the exposure. RC2 scored 8/24 against the release and 12.5/24 against each other opponent. The standalone risk-ranking checkpoint scored 9/24 against the release. Its four verified immediate rescues all ended in losses 3–13 plies later. All 184 games finished without a forfeit. [Checkpoints, replays and outcomes](paired-rollout-checkpoint-rc1.md)

## November 14 — comparing the release move with the top-team model's alternative

The 78 fresh source games finished cleanly. The private two-move rule fired in 68/72 tournament games, in every one of 36 independent opponent/seed families. Sketch5 launched 1,088 continuations from those decisions. Separate historical stress tests gave both moves the same immediate survival outcome on all 645 compatible successors, making terminal results important for selecting a checkpoint. [Research, measurements and checkpoint criteria](paired-policy-design-2026-11-14.md)

## November 14 — terminal returns and a two-move checkpoint experiment

All 424 matched continuations finished. Always switching once to a lower-risk move lost 2.5 points against frozen Fogitos and four against Misty Resolve across 106 comparisons each. Six immediate rescues per opponent seldom converted. A different proposal, comparing release search with a trained top-team model on quiet turns, found 68 eligible choices in a 72-game archive. All 186 model predictions passed an independent numeric check. A new 78-game frozen-opponent collection checks that those opportunities recur on fresh seeds. [Research, replay examples, gates and scores](two-action-checkpoint-research-2026-11-14.md)

## November 14 — opening screen completed, hidden-information tests

The private opening scored 13.5/24 against the release and 15/24 against auxiliary recovery, with zero forfeits. Both needed 15. An offline simulator generated 1,099 legal alternate positions with identical private histories. On nine choices with a shared escape, search already represented the danger in all nine. A private collector isolated 53 risky decisions across 44 seed families. The safer alternative avoided six immediate losses and introduced one, leaving 97 live successors. The 424 matched terminal continuations launched on Sketch5. [Cross-game evidence, example and next checkpoint](hidden-information-checkpoint-research-2026-11-14.md) · [Opening scorecard](private-opening-policy-2026-11-14.md)

## November 14 — an opening policy learned from top teams

A 36-entry private opening table achieved 75.0% equal-team move agreement after the first turns on 1,162 held-out opportunities; a legal move-by-ply baseline scored 21.6%. A separate audit found 16/105 actual enemy threats absent from every sampled root, including four of 13 followed by an immediate loss. All 672 search-correction continuations reached a normal game ending. On the held-out repeats the proposed corrections lost seven points against the release and gained one against Misty Resolve across 84 comparisons per opponent, failing the fitting gate. The opening candidate passed Linux preflight and all eight safety audits (3/8, no forfeits), then began its 48 tournament-clock games against the release and native auxiliary recovery. [Experiments, two losses, and the Skat and Stratego research](private-opening-policy-2026-11-14.md)

## November 14 — what the defender can see

Across 256 games between top-20 teams, defenders missed 36/106 escapable threats after an unchanged observation and 13/322 after a changed observation in held-out matchups. Using this feature to choose between moves tied the released policy at 23/32 against frozen search. On a fresh 128-game sample, the existing opponent network failed its reply-prediction improvement threshold. In 72 release games, two losses followed a missed escapable threat with an unchanged view. Neither had an actual escape with lower danger on the bot's saved worlds. [Papers, replays and implications for the checkpoint](concealed-king-threats-2026-11-14.md)

## November 14 — what the extra search and visibility bought

The closed 48-family Sketch5 study found 22 proposed corrections. All 22 were also preferred by an ordinary-budget reconstruction, and 18 already had higher action value in the live release table. The historical Resolve parity check passed. The separate 672-continuation study is running to measure actual game points against two strong opponents. A Reconnaissance Blind Chess-inspired move-reveal rule lost 5.5 points on 32 archived repeat-games against frozen search. [Methods, games and checkpoint decision](private-search-corrections-2026-11-14.md)

## November 14 — alternate moves and conditional defenses

Two native reply-ordering panels finished with no matched gain over the release (12/43 and 8/33; search diagnostics). A Kriegspiel-inspired defense check distinguished none of 24 eligible release decisions. A bare-king specialist could have intervened only in two of 72 population games, both wins. A posthoc review found 31 material swings still down more than three units four plies later, but using this horizon to choose moves scored 21/32 repeat-points against 23/32 from keeping the release in sealed branch games. The next design tests deeper private search as an offline teacher and requires greater terminal returns for its corrections. [Research, data and checkpoint design](cross-game-checkpoint-followup-2026-11-14.md)

## November 14 — opponent simulation in ordinary middlegames

Sketch5 completed 192 paired continuations from 16 private positions. The two heuristic styles changed only two move choices and the held-out historical opponent gave every choice 32/32. Against frozen search, original, two-style and exploratory learned-opponent choices scored 23, 24 and 20.5 out of 32. On a later 2,449-turn arena sample, the history-free learned opponent predicted 22.0% of moves versus 16.1% for capture-first. The next candidate uses this model to order opposing replies for native search. [Research, results, concrete positions and proposed qualification](opponent-portfolio-results-2026-11-14.md)

## November 14 — private-policy handoff and decision value of visibility

All 78 Sketch5 continuations completed and passed replay audit. After completed belief exhaustion the submitted rule and capture rule scored 0/26 each; a frozen private student scored 3/26 from two parents, below its development threshold. A separate 16-position visibility diagnostic found useful observation-dependent replies for 1/32 candidate moves. The [cross-game research and checkpoint design](private-policy-and-continuation-research-2026-11-14.md) proposes testing different opponent continuations on ordinary search turns.

## November 14, 03:20 UTC — actual student games and matched critic updates

All 256 on-policy games and both model exports completed on Sketch5. The initial student scored 1/64 against frozen search and 37/64 against a capture heuristic. In 59 of its 63 losses to search, every final attacker was hidden before the decision. Adding privileged coarse board counts did not improve held-out return prediction. Neither export advances. [Cross-game research, replay findings and next checkpoint design](on-policy-critic-research-2026-11-14.md)

## November 14, 02:58 UTC — reveal prediction made late-game decisions less safe

All four Sketch5 fits closed, and private replay on all 64 validation families passed independent review. The two treatments reached 46.6% and 46.2% post-opening top-three agreement. They increased expected king exposures from 196.1 to 202.8 and from 195.8 to 207.6 per 2,951 late decisions. No fresh test or strength games qualified. The selected actor used its memory, yet its enemy-piece reveal predictions were weaker than a last-sighting table. The next comparison is outcome-based learning with a training-only critic. [Results, positions and next experiment](private-reveal-fit-2026-11-14.md)

## November 14, 02:37 UTC — teacher dataset complete and two private policies evaluated

All 512 games finished with zero forfeits and 38,146 eligible teaching moves. Independent audits reproduced the data and both trained actors. Held-out post-opening top-three agreement was 47.6% and 47.1%, below the 60% condition for games. The validation-selected actor put 4.04% of its move probability on immediate king losses on the teacher’s held-out positions, compared with the teacher’s 0.91% realized rate. A private-only safety mask reduced this to 3.62%. The estimates describe one-ply decisions on the same 4,622 positions. Sketch5 training exited and zero strength games were launched. The next comparison tests a training objective that predicts what our move reveals, with the existing match gate and a fresh safety evaluation. [Research and replay evidence](private-reveal-learning-2026-11-14.md) · [Full fit audit](private-teacher-fit-design-2026-11-14.md)

## November 14, 02:14 UTC — learning what our moves reveal

Sketch5 had completed 421 of 512 teaching games with zero failures. Three of four selected complete-exhaustion episodes could be reconstructed. In each, the bot's own move revealed a piece absent from every retained board. A training-only comparison on 32 games found that remembering the last sighting reduced newly revealed square log loss from 0.601 to 0.556. An optional auxiliary head passed a causal-input and gradient check on an authentic private prefix. The matched neural fit and playing comparison are proposed. [Evidence, papers and experiment design](private-reveal-learning-2026-11-14.md)

## November 14, 01:54 UTC — persistent exhaustion audited; fit review ready

The live collector has 244/512 completed games and zero failures; exact supervisor
3134988 was verified at 01:54:37 UTC. No source upload, duplicate or fit launch.
The [prepared fitting study](private-teacher-fit-design-2026-11-14.md) now includes
an independent auditor for all checkpoints, data splits, validation selection,
held-out predictions and raw CPU timings. Its mock tampering checks pass.

A training-only snapshot of 206 games has 90 emergency decisions in 23 episodes;
nine episodes resume search. All 90 have zero current worlds, with enumeration
complete over the retained pool for 41. Every emergency has at least 118 seconds
remaining. Independently audited game 0179 stays in emergency mode for 17 turns,
with its clock growing 168–200 seconds and no search iterations. This distinguishes
persistent retained-pool exhaustion from the earlier single-turn interruption.
It does not prove when the real hidden trajectory was lost or how well the
pending learned actor will handle it. Emergency moves remain history-only labels.

Evidence: results/private-teacher-training-diagnostics-2026-11-14-v1/analysis.json;
results/local-private-teacher-episode-review-2026-11-14-v1/review.json;
results/local-private-teacher-fit-review-contracts-2026-11-14-v1/contracts.json.
Complete dataset audit/gate still precedes fit registration; no model is trained,
no playing checkpoint changed. Goal active/unachieved. This turn made progress
through new audit code and concrete private-game evidence.

## November 14, 01:45 UTC — recurrent fit prepared; collection continues

The [teacher collection](private-teacher-data-2026-11-14.md) remains live on
32 parallel CPU lanes: 155/512 games, zero failures at 01:45:00 UTC. The first
68 closed games independently pass private-RPC, rules and clock audit, with
4,306 eligible targets and 2,218 at ply 40 or later. A later fetched snapshot
of 138 games contains 8,915 eligible targets, 4,573 late targets and 51 emergency
decisions. These are partial data counts, not playing-strength results.

[Recurrent fitting and CPU deployment](private-teacher-fit-design-2026-11-14.md)
are implemented locally and pass serialization, causal-input, sequential-parity
and gate-boundary contracts. No fit is registered, uploaded or launched while
the collector owns source. The complete 512-game audit and gate come first.
Then register available GPU resources, 32-epoch fits, validation-only selection
and sealed held-out tests. No automatic games, default or release change.

Private game 0016 demonstrates one empty current endpoint at ply 25 despite
about 173 seconds remaining, followed by normal search at 27. Emergency labels
are excluded, but executed moves stay in memory. This does not identify the
loss cause or qualify a student replacement. Supervisor 3134988 is verified live;
no duplicate was launched. The goal remains active and unachieved. This turn
made progress by auditing closed games and preparing the next qualified stage.

## November 14, 01:32 UTC — private teacher collection running

[The new teacher-data study](private-teacher-data-2026-11-14.md) is running on
Sketch5. Two native private-protocol qualification games passed, followed by an
independent replay/RPC audit. At 01:31:45 UTC, exact supervisor 3134988 was live;
24 of 512 data games had completed with zero failures. The runner uses 32 lanes
of four logical CPUs, with two simultaneous native startup slots. No GPUs yet.

The cohort has 384 teacher self-play games and 64 each against private capture
and uniform baselines. Whole-game train/validation/test splits were fixed before
play. Final guarded teacher moves provide targets. Emergency moves stay in the
history but are excluded from imitation; censored games have no outcome target.
The independent review is results/local-private-teacher-qualification-review-2026-11-14-v2/review.json.

V1 never ran: a color-seed overlap was caught before upload, and its original
changed sources and protocol are preserved. V2 uses fresh disjoint actor seeds.
Local recurrent training code is prepared and passes future-observation,
label-isolation, emergency-history, sequence and gradient checks. It has not
been registered or run; complete data audit/gate precede a separate fit protocol.
Source is owned remotely. No duplicate launch or changed-source upload. These
are teaching games, not candidate strength results. Release unchanged; automations
paused; top-five goal active/unachieved. This turn made concrete progress.

## November 14, 01:16 UTC — authentic streaming rollout diagnostic closed

[Streaming private histories](streaming-private-rollouts-2026-11-14.md) completed
all 24 fresh archived game streams and 72 queries. Streaming completes 36 queries
versus 22 cold reconstructions; 33/36 available streaming beliefs support at least
32 rollout rounds. However, only 2/24 late streams remain usable, below the
required 12, so the overall diagnostic gate fails. Zero playing games or training.

All mechanics, privacy, clock and provenance checks pass. Independent review
checked 74 source/input pins, 560 artifact hashes and 7,424 complete histories.
Post-seal examples show nonempty pools missing a castled king/rook or hidden
bishop. This is a sampler limitation, not a causal diagnosis of the archived
bots' choices or proof that every missing exact board changes the best action.
Streaming pays earlier maintenance costs; this is equal marginal query allowance,
not equal cumulative compute. The past-action prior is uniform, while the
diagnostic continuation policy is analytic; no learned-policy coherence claim.

Exact supervisor 3110881 completed cleanly and was verified absent at 01:15:50 UTC.
No source upload, playing integration, default change or release change follows.
The [research addendum](cross-game-actionable-addendum-2026-11-13.md) connects this
failure to a private-history policy that remains capable without completed roots,
then policy-matched value learning and bounded search. No successor registered.
Automations paused; top-five goal active/unachieved. Current turn made progress.

## November 14, 00:53 UTC — private rollout foundation passed and audited

[The private rollout component](private-rollout-foundation-2026-11-13.md) passed
24 synthetic exact-reference cases, with separate private memories and resumable
balanced action comparisons. At 512 rounds RMSE=.02563, mean exact regret=.00181,
p95 CPU cost 2.719s; all registered gates pass. V1's fixture visibility failure is
preserved; V2 corrected construction with fresh cases and unchanged rollout core.

Independent review passed 18 source pins, 80 artifact pins, 216 sample checkpoints and
10,329 separately enumerated oracle leaves. No runtime/provenance errors in V2.
Zero playing games or qualified neural policies. The component is outside the
submission; native timing is Sketch5 research evidence, not arena equivalence.
Supervisor 3086428 absent 00:51:06 UTC. Source free; selectedZIP unchanged.

The [actionable research plan](cross-game-actionable-addendum-2026-11-13.md)
now connects this component to coherent private policy/value learning and
regularized search. Next requires a new authentic-history diagnostic protocol;
no successor or games registered. Automations paused; top-five goal active/unachieved.

## November 14 — short-context architecture comparison closed

[Eight matched fits](short-context-policy-2026-11-13.md) completed on 480 fresh
families. Clock removal while retaining the last own move passed noninferiority.
Attention had 2.29% / 4.18% worse overall prediction loss than the small model;
post-opening top-three agreement was 44.41% / 41.46%, below the competence gate.
CPU latency passed (about 2.45 ms single / 39.22 ms batch32). No playing games.

The independent audit passed 3,806 source pins, 1,632 artifact pins, 46,810 rows,
320 checkpoint hashes and 128 prediction checks. Private examples in both
comparison directions are archived; imitation disagreements are not game outcomes.
All eight fits are preserved with no reruns. Exact supervisor 3018330 is absent;
source free, submission unchanged, automations paused, top-five goal still active.

The [research addendum](cross-game-actionable-addendum-2026-11-13.md) now prioritizes
an end-to-end private-rollout/value interface over another model-capacity sweep.
The next experiment must register fresh exact small cases and explicit continuation
policies; no successor protocol or job has launched.

## November 14, 00:15 UTC — restricted private rollout policy failed

[The compact-policy ablation](restricted-rollout-policy-2026-11-13.md) completed
four matched GPU fits on 192/32/32 train/validation/test families. Removing the
previous own move and clock reduced post-opening top-three expert agreement
from48.53/46.83% to45.49/44.23%. Both noninferiority and competence gates fail;
CPU p95single0.96–0.97ms andbatch32 16.7ms pass. No rollout or playing games.

Independent V2 review passed3798source/input pins,861artifact pins,25272rows,
160checkpoints and64forward checks. V1 upload rejected aZIP before transfer;
V1 reviewer hit a2.027e-6 cross-platform float32 difference above2e-6, withzero
argmax changes. V2 bounded numerical portability check passed; allscientific
gates/models/predictions unchanged. Failures preserved, no training rerolls.
Exactsupervisor2980687absent00:08:19UTC; sourcefree, releaseunchanged.

Next design only: retain a short last-action label on belief worlds, test clock
removal separately, and audit repetition metadata before any private rollouts.
Current compact policy still lacks qualified strength. No successorprotocol/job;
automationspaused; top-fivegoalactive/unachieved. The research report/addendum
links this measured failure to the broader policy/belief/continuation-value design.

## November 13, 23:51 UTC — exact counting faster; inference still fails

[Exact native counting](history-count-development-2026-11-13.md) completed all
120 consumed development queries. Median fixed-work speedup2.012x with exact
semantics; three-second completion28/120 versus18expanded and57uniform. All
arms remain0/40late completions. The acceleration gate passes; every inference
criterion fails. No runtime/provenance/elapsed error or playing checkpoint change.

Remote mechanics passed407three-way potential checks and7483native child checks.
Closed V2 review passed174pins/600exports/9280paths/435971weight entries, including
independent hidden-square error arithmetic. The V1 reviewer assumed an empty
exhausted generation had a weight field; its failure/source remain. No inference
was rerun. Supervisor2950877 absent; source free. The [research addendum](cross-game-actionable-addendum-2026-11-13.md)
connects these results to coherent private rollouts, value-directed sampling and
information-set correctness. No successor protocol/job; goal remains active.

## November13,23:34UTC — spatial history scoring failed; exact counting is next

The [spatial comparison](history-spatial-development-2026-11-13.md) completed
fourGPUfits and62,041teacher labels with clean execution. Spatial testMSE
1.346/1.593 was62%/99%worse than paired additive controls .829/.800; both also
missed the absolute-error gate. CPU batch speed remained6.02×/7.38×exact, but no
conditional inference queries, games or integration ran. The independent audit
passed3,780pins and62,041labelrecords; original727teacher checks passed. Exact
supervisor2932335 is absent. Training/validation curves show poor generalization;
do not extend or reroll the failed fits.

Code inspection found avoidable full-child/FEN/both-view work in the exact
likelihood path. The next bounded design is a direct native compatible-action
counter with identical terminal/repetition/observation semantics and denominator.
Its speedup is unmeasured; parity and equal-clock evidence must precede any bot
integration. No successor protocol/job. Source free; selectedZIP unchanged;
automations paused; top-five goal remains active and unachieved.

## November 13, 23:30 UTC — matched spatial potential study running

The [spatial comparison](history-spatial-development-2026-11-13.md) tests whether
joint piece/context interactions repair the additive scorer's accuracy deficit.
Both architectures retrain on the same new family-grouped data, with two seeds
and24epochs. Four GPUs run the fits concurrently after32-lane collection. The
initial input/cached-model checks passed; exact supervisor2932335 is verifiedlive.
No playing games or default changes. Both spatial models must pass unchanged
absolute accuracy/cost gates and beat their paired controls before the automatic
72-query inference comparison can run. The old studies remain closed/failed.

## November 13, 23:24 UTC — cheap history scoring is fast, but misses accuracy gate

The [surrogate study](history-surrogate-development-2026-11-13.md) completed
61,843 labels and two fixed GPU fits with clean V3 execution. Test prediction MSE
improved59.71%/55.92% over a constant and CPU batch scoring was18.68×/19.58×faster
than the exact teacher, including cold context. Both absolute-log-error gates
failed (.691/.704 versus≤.5), so no conditional inference queries or games ran.
The independent closed review passed3,770pins and61,843savedlabelrecords; the
original Linux teacher checks and CPU parity checks passed. Exact supervisor
2917327 is absent. Preserve both earlier setup failures and the negative result.

The next bounded hypothesis is a spatial candidate/context head instead of the
current eight-dimensional additive candidate summary, holding teacher horizon
and target fixed. That is a design, not a registered successor or proven fix.
No release/default change; source free; automations paused; goal still active.

## November 13, 23:19 UTC — learned short-window history scoring launched

The [surrogate study](history-surrogate-development-2026-11-13.md) isolates the
cost of the exact bridge potential: learn its existing finite-window score,
keep exact legality and corrected final-target weights, and charge context
preparation to the same three-second query budget. Two model seeds must pass
both prediction and CPU-cost checks before 72 separate inference queries run.
Collection uses 32 CPU lanes and training two GPUs, with separate phases.
Exact supervisor2917327 is live; no playing games or submission changes.

V1 failed before data collection on Python 3.10 timestamp parsing; V2 failed on
an incomplete remote replay inventory. Both failures remain archived. V3 has
fresh seeds/output and the complete 3,614-replay manifest. Locked local input
validation passed, selecting188whole families from1,464eligible families. No
scientific result existed in V1/V2. The original exact-bridge negative result
remains valid. The closed independent artifact reviewer is prepared but not run.

## November 13, 22:54 UTC — smoothing comparison closed; development gate failed

The [fixed-lag bridge comparison](history-bridge-development-2026-11-13.md)
completed all 120 consumed queries and 720 arm/budget executions. Exact mechanics
passed, but all primary development gates failed. At three seconds, complete
queries were 60 uniform / 17 proposal / 16 twisted; none completed a 48-ply query.
At twelve seconds, completion was 62 / 50 / 55. Extra resampling guidance helped
relative to proposal-only, but its cost outweighed any observed benefit.

The original parent supervisor failed when the create-only save helper tried
to update progress.json. Workers still closed all registered queries. Preserve
the failure and original outputs. A separately registered, locked, no-rerun
review recovered the tables and passed 1,136 hashes, 16,640 path replays and
502,604 weight entries, including independent endpoint/gate arithmetic. Original
Linux proposal audits passed. Exact supervisor2837789 absent at22:49:57UTC.

A concrete pawn-capture query survived only with twisting, but took9.6seconds
and collapsed to one distinct history copied64times, with the true board absent.
Next design: cheap transcript-aware inference, with explicit probability targets
and exact path legality. Separate a cost surrogate from a longer-history model;
no successor protocol or job is registered. No training, playing integration,
strength games or release change. Selected ZIP identity rechecked unchanged.
Goal active/unachieved; automations remain paused.

## November13,22:47UTC — fixed-lag smoothing development running

The [new bridge study](history-bridge-development-2026-11-13.md) adapts twisted
SMC: use later already-observed private evidence for both proposals and
intermediate resampling, correcting potential ratios so the final target stays
unchanged. Exact native/Python small-posterior, disabled parity, resumption and
probability checks passed.120consumed development queries compare three arms
under3sand12sbudgets on32pinned CPUs. Exact supervisor2837789 verified live;
use the dedicated status reader and preserve source ownership. No training,
integration or games. All prior qualification failures remain closed. The
selected submission/default is unchanged; goal active/unachieved.

## November 13, 22:32 UTC — history guidance fails disjoint late-history qualification

The [frozen qualification](history-guidance-qualification-2026-11-13.md) completed
120queries from20whole game families/15versioned matchups, bothsides at16/32/48plies.
Both played versions were absent from the frozen Current-model inventory;
selection excluded old game/prefix24 families and used no outcome scores.
32Sketch5CPUlanes completed in282.6s. Exact supervisor2768397 verified absent.

Both roles fail. Under3s: complete56/120control,44/41proposals,46/43priors.
Proposal prediction error worsened2.49%/4.72%; modeled priors improved5.32%/3.15%,
but only one seed had a positive paired-family interval. No arm completed any
ply48query. With the longer fixed-work allowance priors completed8/10of40late
queries, while32/30exhausted. Both cost and support loss matter; extra time alone
cannot solve it. The independent closed review passed1736pins/36032pathrecords,
including structural replay and independent metrics/bootstrap gate arithmetic.
No infrastructure or integrity errors. These are inference results, not games.

Preserve the positive development and negative qualification. No training,
selected seed, integration, strength games, release/default change or reroll.
The20families are consumed now. Next hypothesis is transcript-conditioned hidden
moves or replay-valid retrospective resampling, with exact small-posterior tests
before fresh equal-clock qualification. Incremental private feature state is a
separate cost improvement, not a coverage repair. No successorprotocol/job yet.
Read coordinator historyGuidanceQualification20261113. Top-five goal remains
active/unachieved; this turn produced decision-changing experimental evidence.

## November 13, 22:17 UTC — learned history guidance passes development gates

The [five-arm study](history-guidance-results-2026-11-13.md) completed all 36
consumed-development queries on 16 Sketch5 CPU lanes. Proposal guidance reduced
hidden-square Brier by 6.58%/6.80%; explicitly modeled opponent priors reduced it
by 38.88%/27.49%. Complete queries: uniform 27/36, proposals 29/36 each, priors
34/36 and 32/36. Both seeds of both roles pass the declared development gate.
No model training or playing integration. These are old correlated positions,
not held-out qualification or strength results; old model gates remain failed.

Original Linux audits independently recomputed path probabilities/private inputs.
Closed local review passed 572 hashes and 19,328 structural path replays, with
independent metric/gate arithmetic. All elapsed checks passed. Supervisor2726457
verified absent; zero failures and zero strength games. Sources/defaults/selected
ZIP unchanged. Mean component query time 1.08s control versus 1.44–1.46s priors.

Mechanism caveat: proposals' gains mostly avoid empty outputs; on shared complete
subsets their probability accuracy was mixed. Priors improved both availability
and conditional prediction, but all guided arms lost one capture sequence that
uniform sampling survived. Some successful outputs held only one distinct path.
Next: untouched grouped qualification with later plies/opponent versions, then
bounded private-policy rollouts. No successor registered or launched. Read
coordinator historyGuidanceStudy20261113. Top-five goal remains active/unachieved;
automations remain paused.

## November 13, 22:02 UTC — cross-game research translated into a checkpoint design

The [implementation design](cross-game-checkpoint-design-2026-11-13.md) extends
the literature review with Reconnaissance Blind Chess, intermediate-start
training and trajectory rejuvenation. It separates three next questions:
learned proposals with an unchanged target, an explicitly changed opponent
prior, and bounded private-policy rollouts. It records concrete interfaces,
controls, data requirements and the route to safety/strength qualification.
This is research/design, not a registered successor, new model result or launch.

The existing `research/history_expert_prior.py` is an unfinished, unqualified
prototype; it changes the target and must not be described as proposal-only
acceleration. Earlier model gates remain failed. No experimental weights enter
the selected release. Native V2 completion and supervisor absence were rechecked
on Sketch5 at21:59:04UTC;36/36queries are closed. Prior results and all default
artifacts remain unchanged. Automations remain paused; top-five goal active.

## November 13, 21:49 UTC — native history sampling qualified; inference quality still unresolved

The [native follow-up](history-native-results-2026-11-13.md) completed all36
paired development queries and passed its speed/parity gate: median5.04x faster
than Python lookahead, equal-time complete28/36 versus10/36 (ordinary Python17/36).
Eight queries exhausted, none hit the3s deadline. Fixed-work outputs matched
Python lookahead exactly. Actual full-board coverage remained6/36 in allarms;
this is a backend improvement, not stronger or calibrated inference.

V1 stopped before query comparisons on a synthetic promoted-rook castling-rights
mismatch. V2 repaired isolated native wrappers with fresh seeds and retained all
fixtures/gates. Referee parity passed251positions,7495children,7147ownextensions.
Sixteen pinned CPU lanes were verified; no GPU. Closed independent review pinned
398files and replayed8768histories with all private/history/provenance checks
passing. Supervisor2603102 verified absent at21:45:28UTC; no jobs from thisstudy
remain live. Both V1 failure and V2 outputs are preserved.

Next design: hidden-action proposal guidance on the same native backend, with
explicit target/proposal semantics, retained diversity and separate grouped
qualification. Do not quietly reuse failed model weights as a qualified policy.
No successor model protocol or playing job is registered. Read coordinator
historyNativeStudy20261113. Submission/default unchanged, automations paused,
top-five goal active/unachieved. This goal turn implemented, fixed, tested and
audited a concrete component; it is progress, not a blocker or goal completion.

## November 13, 21:35 UTC — history cache and exact lookahead closed; both admission gates failed

Two independent [history-sampling studies](history-sampling-efficiency-2026-11-13.md)
completed on sixteen pinned Sketch5 CPUs. Caching preserved exact fixed-work
semantics and achieved 1.58x median speedup; equal-time completion improved
19/36 to 24/36, below the required six extra queries. Exact private-transcript
lookahead reduced fixed-work exhaustion from 12 to 6 cases, but equal-time
completion regressed from 18/36 to 10/36. Its actual-endpoint coverage also
fell, 9/36 to 7/36 at fixed work. Neither candidate qualifies for integration.
These are consumed-development diagnostics, not independent games or strength.

Independent closed reviews passed all 6,336 cache and 5,248 lookahead histories.
Both supervisors are terminal/verified absent (2559710 at 21:17:46 and 2577129
at 21:27:29 UTC). No reroll, trained model, default change or strength games.
Next bounded hypothesis is native batched rules/visibility and exact lookahead,
with referee differential tests and identical path/weight/private-memory
semantics. No successor protocol or job is registered. See coordinator
historyCacheStudy20261113 and historyLookaheadStudy20261113. Submission unchanged,
automations paused, top-five goal active/unachieved. These completed experiments
are progress; their negative gates do not mean the broader goal is blocked.

## November 13, 21:09 UTC — replay-valid history interface qualified; uniform support remains weak

Implemented the [complete-history sampler](history-particles-foundation-2026-11-13.md)
recommended by the cross-game research review. It preserves distinct hidden paths,
reconstructs both private memories, records explicit target/proposal probabilities
and resumes enumeration without publishing incomplete endpoints. V1 passed
contracts but failed before the pilot due to a missing output directory; its
artifacts are preserved. V2 repaired only that runner error with fresh seeds.

All 36 consumed-development queries completed their bounded diagnostic: 18
produced complete histories, five exhausted, thirteen reached the deadline.
Every one of 1,152 published paths passed replay/private-stream integrity checks.
At 8/16/24 plies, complete-query counts were 12/6/0 of twelve each; exact actual
endpoint coverage was 4/0/0. No learned model, playing integration or strength
qualification follows. The closed-artifact review passed and exact remote
supervisor 2544821 is absent. No job remains active from this study.

Next bounded hypothesis: share deterministic transition/visibility work across
repeated endpoints without merging hidden histories or history-dependent policy
scores. Qualify fixed-work parity and equal-time reconstruction cost before
training a guided hidden-action proposal. No successor is registered or launched.
Release/default unchanged; automations paused; top-five goal active, unachieved.

## November 13, 20:47 UTC — broader data helps; original-runtime audit passed; architecture research

The [fixed-work data-scale study](root-data-scale-development-2026-11-13.md)
completed all four fits. Broad training improved hidden-square Brier by
7.16%/5.60% versus uniform and beat both matched narrow controls. The cohort
still failed: the second model regressed on represented-placement NLL versus
raw weighting. No seed selection or integration follows. The independent Linux
review reproduced all 9,616 scores exactly and reconstructed metrics and gates;
the separate Mac parity assertion failure is preserved as unqualified portability.
Both remote supervisors are stopped; the latest 20:41 status snapshot has no
live owned jobs. No strength games ran in this component study.

The user's new research request is addressed in
[the cross-game architecture report](imperfect-information-research-2026-11-13.md).
It compares Ataraxos, learned belief search, test-time RL, Student of Games,
ReBeL, SePoT, DeepNash, AlphaStar, Deep CFR and POMCP against our actual interfaces
and negative results. Recommended next component: replay-valid hidden-history
proposals, followed by coherent private-policy rollouts and population training.
This is a staged design, not an implemented sampler or dispatched successor.
The selected submission/default is unchanged; automations remain paused and
the top-five goal remains active and unachieved.

## November 13, 20:21 UTC — submission composition finalized

Reconciled the completed experiments and reverified both ZIP hashes. The
selected artifact remains local v5 / previously uploaded arena v4, with all-game
Resolve, Idle Budget, solver/rule repairs, catastrophe short-circuit and bounded
private diagnostics. The existing 78-game runtime/population review passed;
its results do not establish a stronger policy. Recovery confirmation and the
latest learned weighting studies failed their gates and remain excluded. See
[the submission handoff](submission-composition-2026-11-13.md). No new games,
default changes or uploads occurred.

The earlier archive inventory also completed successfully at 20:18 UTC:
623 archived games, 641,100 compatible roots checked and 8,889 original file
hashes verified. After excluding families overlapping consumed development,
463 fit games / 14,177 eligible contexts remain. This is consumed research data,
not fresh validation; all five historical timing failures remain recorded.
No new model fit is registered. Its review is
`results/local-root-archive-inventory-2026-11-13-v1/review.json`.

## November 13, 20:12 UTC — direct root marginal fits failed; audit complete

The [direct marginal-weighting study](root-marginal-development-results-2026-11-13.md)
completed both fixed 24-epoch fits in parallel on Sketch5. Independent review
reexecuted all 9,380 model/context scores and reproduced paired metrics and the
gate. Both fits failed: hidden-square error improved only 1.53%/0.04% versus
uniform on the separate development games, with intervals including zero and
worse empty-square predictions. Training-game gains were about 20%, suggesting
poor generalization from the small own-game training cohort. No seed selection,
new games, integration or release change follows.

V1/V2 foundation failures, the remote Python-hashing startup failure and the
first archive review's batch-shape discrepancy are preserved. V3 foundation,
independent cached-data qualification, Linux preflight and V2 archive review
passed; no threshold was relaxed. Exact supervisor 2430945 is verified absent.
Next inventory existing diverse private-history/root data and overlap before
another fit; do not parameter-sweep these consumed development games. No new
collector or fit is registered. Automations paused, top-five goal active and
unachieved. This goal turn completed an experiment and changed the next action.

## November 13, 19:56 UTC — submission handoff; marginal foundation failed export

The selected submission remains the combined Misty release documented in
[submission composition](submission-composition-2026-11-13.md). A fresh identity
check matches both ZIPs to the previously validated SHA-256. Its completed
population results and 78-game safety/provenance review are reused, not counted
as new games. No new strength claim, default change or upload follows.

The separately registered `local-root-marginal-foundation-2026-11-13-v1` passed
its synthetic gradient, permutation, padding and duplicate-mass mechanics checks,
then failed while exporting already-consumed development games: one game has
no eligible post-opening context. Its error and partial exports are preserved.
No production weights were trained; there is no qualified dataset or playing
integration. This is an exporter assumption failure, not a measured failure of
the marginal-scoring hypothesis. A future version must explicitly account for
zero-context games while retaining paired groups, and qualify a fresh output.
No rerun or fit was launched during this submission handoff.

Automations remain paused and the top-five goal remains active and unachieved.

## November 13, 19:47 UTC — root weighting failed; submission unchanged

The fresh [root-weighting qualification](root-weighting-results-2026-11-13.md)
completed cleanly at 19:41 UTC; exact supervisor 2344255 was verified absent.
All six safety and 72 normal games finished without failures. These were
unchanged-release collection games: 12/24 auxiliary, 10.5/24 Resolve, 15/24
Idle Budget. Both fixed models scored the same sealed 84,926 roots. One passed
all prediction checks; the other improved hidden Brier only 1.86% versus uniform,
with a paired interval including zero. The fixed two-model gate failed.

After one closed fetch, independent archive review passed all 78 replays,
private views, clocks, labels, input hashes, weights, metrics and gate arithmetic.
A separate registered descriptive analysis then explained a limitation: both
models improve occupied-square probabilities but worsen empty-square error.
Gains are much larger when the true placement is represented; when absent,
aggregate gains are negligible and empty-square errors rise. Private replay
examples show both useful castling inference and confident wrong placements.
These explanatory subgroups are not new selection rules or counterfactual wins.

Preserve both models and all failures; do not pick the passing seed, tune this
cohort or integrate the prior. The conditional integration design is dormant.
Next bounded question is whether training for marginal probability quality on
the enumerator's actual candidate sets addresses this role mismatch. Freeze a
new protocol, grouped splits, controls and fresh validation before any fit;
none is registered or running yet. Selected ZIP/default unchanged, no upload,
automations paused. Top-five goal remains active and unachieved. This turn made
completed experimental/audit/game-analysis progress; no external blocker.

## November 13, 19:34 UTC — fresh root collection continues; archive review ready

The exact root-weighting supervisor 2344255 is live. Six safety games and
62/72 normal games have completed without failures. The unchanged release has
11/23 points against auxiliary recovery, 10.5/20 against Resolve and 12/19
against Idle Budget. These partial outcomes are collection data, not results
for a learned playing policy. At 19:28, 24 actual game processes were verified
on 24 disjoint four-logical-CPU lanes (96 allocated logical CPUs).

The independent closed-archive auditor passed its contract: 12 rejected closure
cases, 20 gate counterexamples and 22 corrupted replay/array bindings across two
archived color fixtures. The final reviewer is registered but must wait for a
clean terminal, verified supervisor absence and one closed fetch. It reconstructs
all moves, observations, clocks, labels, root weights, metrics and the original
gate. It does not run inference or alter the live study. See
[root qualification](root-weighting-qualification-2026-11-13.md).

No pinned source was changed/uploaded, no duplicate stage launched, and no
new model was added to the selected submission. Both models must pass before
later integration design. Submission composition remains complete with the same
verified checkpoint; automations paused; top-five goal active and unachieved.
This turn made audit implementation/qualification progress; the live experiment
is a dependency, not a blocked goal.

## November 13, 19:20 UTC — ordered study failed; fresh root weighting live

The [two-order model study](ordered-belief-development-results-2026-11-13.md)
finished all six fits and evaluations with clean execution. The cohort failed:
seed 3101 passed with 2.55% hidden-square Brier improvement versus Forward;
seed 3102 improved only 0.38% and worsened occupied-square Brier. Both models
improved the later half of squares in the forward enumeration while worsening
the earlier half; these are square-order partitions, not game phases. Preserve
both seeds and the fixed gate. No model integration or games follows.

Exact supervisor 2144533 was verified absent at 19:16:34. After one closed fetch,
the registered local review passed at 19:17:10: all 18 workers, 2,577 local and
one remote input hash, 400 closed artifact hashes, fixed split/checkpoint/work
counts and independent confidence-interval arithmetic. No remaining owner in
that track. This completed result supersedes its older progress snapshots.

The separately registered [root-weighting V2 study](root-weighting-qualification-2026-11-13.md)
then uploaded 1,564 verified files and launched once. Exact supervisor 2344255
was verified live at 19:19:44 in fresh-games. Both frozen raw models passed Linux
reference/mask parity, deadline and endpoint checks: about 75–76 ms p95 for 256
roots at an encoded endpoint, 72 atomic interruption cases total. Two safety
games had completed with no failures. The same supervisor will complete six
safety and 72 fresh unchanged-release games, seal all roots and score both
models. This is prediction qualification, not a changed playing policy.

Follow the exact status reader; no duplicate collection/analysis stage, pinned
source changes or uploads while live. Require terminal and verified exit before
one closed fetch/audit. Both models must pass before later integration design.
Submission/defaults unchanged, automations paused, top-five goal unachieved.
Previous goal turn made registration progress; this turn closed/audited the
completed experiment and dispatched the next with verified live execution.

## November 13, 17:54 UTC — fresh root-weighting study registered

The [root-weighting qualification](root-weighting-qualification-2026-11-13.md)
V2 protocol is frozen but **not launched**. Its wrapper passed 28 rejected
admissions and two owned-child failure/cleanup checks. The upload-policy dry
check passed for 1,564 files. The two preparation failures are preserved;
neither consumed a model fit, game or validation seed. Two fixed raw models
will score retained roots after six safety and 72 fresh unchanged-release
games. This tests prediction, not a new playing policy. Both models must pass
the declared gate; no automatic integration, strength games or upload follows.

The existing ordered study owns remote sources. Supervisor 2144533 was verified
live at 17:52:39 UTC in independent review: all six 24-epoch fits and evaluations
finished, no execution failures, no final gate yet. A later read observed one
of six model-review receipts. Require terminal and exact supervisor absence,
then one closed fetch and the preregistered local archive audit. Only afterward
upload/dispatch root-weighting V2 once. No competing job was started.

The selected submission hash was reverified and remains the existing local v5
/ arena v4 package. No newer combination is proven stronger. Both automations
remain paused; the top-five goal remains active and unachieved.

## November 13, 17:30 UTC — submission composition reviewed and ready

The user requested the final composition again. The complete inclusion/exclusion
ledger remains in [the submission report](submission-composition-2026-11-13.md).
`dist/fogitos-selected-2026-11-13.zip` matches the validated local v5 / previously
uploaded arena v4 bytes. Identity and completed-review hashes were checked again;
no new match, rebuild, default change or upload was needed. Fresh population
validation remains 14/24 Resolve, 11/24 Idle Budget and 11/24 auxiliary, with no
forfeits across 78 games including safety. No new stronger combination is proven.

The portable raw scorer separately passed two-model reference parity at 17:23,
including original raw masks and 72 atomic interruptions. This and the positive
retained-root diagnostic remain research, not submission features. Fresh
root-weighting qualification is not registered or launched; the new runner is
scaffolding only. The exact ordered supervisor remains live, verified 17:29:14:
both raw fits 20/24 epochs, four other fits 19/24, no failures. Preserve source
ownership and complete its fixed evaluations before the closed archive audit.
Both automations remain paused; the top-five goal is active and unachieved.

## November 13, 17:19 UTC — retained-root weighting shows useful signal

The [fixed-model root diagnostic](root-likelihood-diagnostic-2026-11-13.md)
completed all72archived population games:3,267decisions/80,806roots. All four
closed24epoch models improved hidden-square Brier by3.3–4.3%versus uniform
weights, with positive descriptive paired intervals and improvements against
the placement-structure control. Independent arithmetic review passed. No
search or moves were changed; earlier model gates remain failed. Posthoc cases
show both improved inferred castling configurations and harmful concentration
when the actual placement is absent. This motivates fresh qualification for
scoring retained roots, not a claim of stronger play or support recovery.

The [portable ordered scorer](portable-ordered-belief-scorer-2026-11-13.md) also
passed reference parity and40atomic deadline interruptions, using untrained
weights on old fit fixtures. Its256-placement encoded-endpoint p95was65.24ms
on this Mac. It is not integrated or a trained accuracy result.

The existing ordered-development supervisor2144533 remains live, verified
17:18:46UTC:two raw fits13/24epochs, four forward/mixture fits12/24, zero
failures. Preserve its source/compute ownership and fixed gates. Finish all
fits/evaluations/review, then closed fetch and preregistered archive audit; no
duplicate stages or partial selection. Submission/defaults unchanged. Both
automations paused; top-five goal active and unachieved. This turn produced
completed implementation/qualification and new diagnostic evidence; no blocker.

## November 13, 17:04 UTC — submission unchanged; ordered study training

The selected [submission](submission-composition-2026-11-13.md) remains local v5
/ arena v4, already packaged and independently audited. No later experiment
has established a stronger replacement. Its fresh 72-game population screen
scored 14/24 against Resolve and 11/24 each against Idle Budget and auxiliary;
all 78 games including safety completed without forfeits. No new upload.

The exact ordered-development supervisor2144533 remains live; all six fixed
fits are at3/24epochs, zero failures. The independent closed-archive reviewer
passed its failure-handling contract and is preregistered for terminal use.
It has not opened live model outputs. Preserve source pins and ownership; do
not duplicate, prematurely fetch, or select partial models. See
[the study](ordered-belief-development-2026-11-13.md). Automations remain paused
and the broader top-five goal remains active and unachieved.

## November 13, 16:54 UTC — two-order decoder qualified; six-model study live

The [order-aware decoder and pipeline](ordered-belief-development-2026-11-13.md)
passed mechanical checks, including exhaustive small-position support,
independent private budget reconstruction, exact forward parity, normalized
mixture probabilities and cache/gradient equivalence. The first constraint
prototype's Torch boolean-subtraction failure is preserved; V2 fixed the dtype.
No trained model or game-strength improvement follows from these checks.

The separate development job `sketch5-ordered-development-2026-11-13-v2` is live,
exact supervisor 2144533 verified at 16:53:20 UTC, in host qualification. Six
fresh fixed 24-epoch fits compare Raw, Forward and Mixture at two seeds, using
identical target/optimizer budgets. A fixed alternating order supplies exactly
12 epochs per direction for each Mixture game. V1 upload-only failures are
preserved; no training seeds were consumed before the V2 manifest amendment.

CPU and all four GPU contracts subsequently passed. At 16:55:27 UTC the
supervisor was live in training; at 16:55:54 all six exact fit processes and
disjoint CPU affinities were verified. The declared makespan rule selected six
CPU fits (0.264s fixture wave versus 0.338s for two GPU waves). No failed worker
or model result yet. See the saved training/process receipts in the coordinator.

All six models seal before development scoring. Both mixture seeds must pass
location/likelihood/inventory/CPU gates. These are consumed original-training
families; a pass still needs fresh-family qualification before integration.
Preserve all pinned sources while the job owns its locks. Use the dedicated
exact-process status reader; no duplicate stages or premature fetch.
Submission/defaults unchanged; automations paused; top-five goal active.

## November 13, 16:38 UTC — submission handoff retained; research kept separate

The selected package remains byte-identical to the validated local v5 / arena
v4 checkpoint. Its composition, 78-game validation and limitations are in
[the submission report](submission-composition-2026-11-13.md). No newly stronger
combination has been established; no upload or default change occurred.

The [saved-draw and prefix diagnostics](belief-error-decomposition-2026-11-13.md)
completed: 1,011,200 archived proposals reconstructed, then 768 fixed sampled
prefixes checked with 49,152 independent mask comparisons. A concrete h7 example
shows earlier sampled placements excluding the true pawn in 62/64 prefixes.
This explains a mechanism in the failed model, not a playing-strength gain.

The separate order-aware inventory prototype failed its V1 engineering
qualification: Torch rejects boolean subtraction in `OrderedInventory.allowed`.
Its protocol, partial artifacts and traceback are retained under
`results/local-ordered-inventory-qualification-2026-11-13-v1`. No model was trained
or integrated and no rerun was launched. Any repair requires a separate version
and qualification. None of this experimental code enters the submission ZIP.
Automations remain paused and the top-five goal remains unachieved.

## November 13, 16:17 UTC — longer training helps, but the cohort fails

The [optimization-budget study](optimization-budget-development-results-2026-11-13.md)
completed all four fits, eight fixed snapshot evaluations and18workers without
execution failures. Budget-model log loss improved10.26%/11.14% at24versus8epochs.
One seed passed every development gate. The other still worsened all-hidden Brier
against raw24(.26798vs.26605), so the two-seed cohort failed. Both improved occupied
Brier and satisfied inventory/latency checks. The residual error is larger in
later decoded squares, a diagnostic confounded with board geometry.

Exact supervisor2033238 is absent, verified16:14:53UTC; full closed archive fetched
once. Independent local review passed2562local+1remote pins,320artifacts, all fixed
snapshots/resources/bootstrap/gates in3.63seconds. Study duration43.62minutes.
No model selection, integration, games or rerolls. Before a new hypothesis,
inspect saved empty/occupied and piece-type errors; no next fit is registered.
The finite-draw audit of older models is also closed and preserved. Submission
unchanged; no active job in this track; automations paused; top-five goal active.

## November 13, 16:06 UTC — finite-draw explanation ruled out

The [finite-draw audit](finite-draw-belief-audit-2026-11-13.md) reconstructed
505,600 archived proposals across 7,900 model contexts, checked every histogram
and original score, and independently verified an unbiased Brier estimator.
All 517 pins passed in 2.71 seconds. The earlier budget models remain worse on
all-hidden-square Brier in both seeds after correcting sampling variance, with
descriptive family intervals excluding zero. No new draws, model selection,
held-out access or gate change occurred. This rules out one explanation of the
prediction deficit; it is not strength evidence.

All four fixed optimization fits have now finished 24 epochs and all eight
snapshot evaluations completed without execution failures. The exact supervisor
remains live in independent review. Keep its frozen inputs and registered closure
sequence; no duplicate launch, model integration or submission change.
Automations remain paused and the top-five goal remains active.

## November 13, 15:53 UTC — belief threat diagnostic completed

The [training-only threat diagnostic](belief-threat-diagnostic-2026-11-13.md)
completed 128 private contexts from16fit families, four fixed old models and
32,768 proposals. All33,280proposal/target attack maps passed independent
geometry checks;198pins unchanged,15.97seconds, no failures. Budget conditioning
improved major-piece threat Brier in both seeds, but king-threat results were
mixed. Only five contexts had actual hidden king attacks; all four models
represented each threat at least once. All five private histories and recorded
moves were inspected post hoc. These public-game cases are not necessarily
Fogitos moves, and current-position attacks are not action-conditional values.
Small training samples cannot establish generalization or override failed gates.

The unchanged optimization supervisor2033238 is LIVE at15:52:25UTC. The four
GPU fits have completed17–19of24epochs, zero failures. Preserve inputs and follow
the same eight sealed evaluations/review; no duplicate runs or uploads. The
registered terminal fetch/local audit remains next. This turn produced new
mechanism evidence. Submission unchanged; automations paused; top-five goal active.

## November 13, 15:42 UTC — trained portable inference qualified

The [fixed trained-checkpoint numerical check](trained-portable-belief-scorer-2026-11-13.md)
passed 998 private observations and 499 decisions, exact inventory masks and
3,932,160 budget-feature comparisons, and 72 atomic deadline interruptions.
The original attention-disabled Torch model and explicitly reduced export
matched exactly. Portable scores differed by at most 0.00000611. Scoring 256
placements at an encoded endpoint took 32.53 ms local CPU p95. All 106 pins
passed in one 7.94-second run. Only eight perspectives from four old fit games
were used; no development/test data, live partial weights or engine integration.
This previously failed predictive checkpoint remains excluded from submission.

The same optimization supervisor 2033238 was verified live at 15:41:25 UTC;
all four parallel GPU fits have completed 7 of 24 epochs, zero failed workers.
Preserve its frozen sources and complete all fixed snapshots/evaluations before
interpreting outcomes. No duplicate stage or upload. The registered terminal
fetch/archive-review sequence is unchanged. This turn produced new engineering
evidence; submission and defaults are unchanged, automations paused, top-five
goal active.

## November 13, 15:34 UTC — fixed training-budget comparison running on four GPUs

The [new development study](optimization-budget-development-2026-11-13.md)
is live as `sketch5-optimization-development-2026-11-13-v1`, exact supervisor
2033238 verified at15:33:33UTC. All four actual fit PIDs and their separate GPU
contexts were verified at15:34:05UTC. CPU and all four GPU contracts passed; the
registered throughput rule selected four parallel CUDA fits, zero failures.
Four models train to24epochs with fixed8/24snapshots; all eight evaluations
wait until every fit finishes. Same954fit/250developmentgames, fresh seeds,
attention disabled, no imported weights or checkpoint selection. The local
pipeline and independent short-fit prefix parity passed in12.86seconds.

All2562local+1remote pins are frozen. Use the dedicated exact status reader;
do not upload source or duplicate any stage. After clean terminal and exact
supervisor absence, save the final receipt, fetch once, and run the registered
local archive review. A pass still needs fresh-family validation and qualified
playing integration. No automatic games, defaults, upload or submission change.
This turn implemented, qualified, preregistered and launched a bounded next
experiment. Automations remain paused; the top-five goal remains active.

## November 13, 15:18 UTC — spatial model failed; archive independently verified

The [spatial development study](spatial-belief-development-results-2026-11-13.md)
completed all six fixed fits/evaluations and18workers. Both seeds worsened NLL
against budget-only by0.32%/1.18%; both failed prediction and Brier gates, while
latency and inventory validity passed. Independent local review verified
2552local+1remote input pins,208closed artifact hashes, family splits, fixed
checkpoint selection and bootstrap/gate arithmetic. Supervisor1973705 is absent;
results fetched once. No active process remains in this track. No reroll,
integration, games or submission change follows from this result.

Before another architectural addition, the next bounded question is whether
the simpler budget decoder is limited by the fixed optimization budget; its
recorded training losses still descend at epoch8. This requires a separate
fixed-budget development protocol, not checkpoint selection or weakened gates.
No new protocol or fit is registered yet. The conditional Resolve-prior design
now includes the variant-allocation control and training-distribution limitation.
This turn made evidence-producing progress and closed the study. Both
automations stay paused; the top-five goal remains active.

## November 13, 14:56 UTC — actual-root prior interface audited

The [passive all-root audit](root-prior-interface-audit-2026-11-13.md) passed
all72population games/3267decisions/80806roots. Every root satisfied the
private inventory and decoder masks; no trained model was used.322decisions
had repeated placements, with uniform-entry versus uniform-placement allocation
TV as high as1/3. A future learned-prior test needs a structure-only control.
Exact actual placement appeared in1261of3223nonempty root samples; this is not
full-belief coverage, and reweighting cannot add absent support.44empty samples
were43emergencies and1bookmove. All355pins passed. No policy/default change.

The spatial model study remains active; latest exact observation14:57:37UTC
verified supervisor1973705 with all six fits at5–7of8epochs. No failures. Continue the same frozen run and registered closure review.
This turn made evidence-producing progress. Automations paused, goal active.

## November 13, 14:50 UTC — portable spatial scoring qualified

The [NumPy spatial scorer](portable-spatial-belief-scorer-2026-11-13.md) passed
923private decisions, all masks/budget features, exact attention-off/zero controls,
and144atomic deadline cases.256-placement scoring p95was32.33ms locally at an
already encoded endpoint. Old training fixtures and untrained weights only;
no prediction claim, model integration, game, default or submission change.
All104pins passed. This turn made engineering progress toward conditional
inference and verified the current training job; no new hypothesis was started.

Exact Sketch5 supervisor1973705 remained live at14:50:04UTC. All six models
completed at least1of8epochs (one raw control completed2), zero failures. Keep
following the same spatial-development runner through sealed evaluation and
independent review. No duplicate launches or edits/uploads to its2552local+1remote
pins. Automations remain paused and the top-five goal remains active.

## November 13, 14:45 UTC — spatial development study launched

The [whole-board private-context study](spatial-belief-development-2026-11-13.md)
is live on Sketch5 as `sketch5-spatial-development-2026-11-13-v1`, exact
supervisor1973705 verified at14:46:07UTC. CPU and all four GPU contracts
passed. The registered throughput rule selected six parallel CPU fits, which
are now running; zero failures and no model outcome yet. Six fixed paired fits compare
raw, budget-only and spatial-attention arms on954fit/250development games from
the original training pool. The local cache/gradient/end-to-end pipeline passed.
All2552local+1remote pins are frozen. Follow the exact status reader; after
terminal and verified exit, fetch once and run the registered archive review.
No games, submission change, default change or upload. Automations remain
paused; the top-five goal is active. This turn made concrete research progress.


## November 13, 14:34 UTC — spatial-context mechanics qualified

The [optional spatial-attention model](spatial-belief-qualification-2026-11-13.md)
passed923old-training decisions,5538future-target interventions and1024generated
placements. Disabled/zero-output controls matched exactly; independent per-head
float64 arithmetic and64deadline interruptions passed. No optimizer, held-out
data, playing integration or new fit. A sidecar erratum preserves and clarifies
three inherited descriptive protocol fields; source, gates and results unchanged.
Next qualify a matched training/evaluation path and register fresh model seeds.
The budget-development study remains failed/closed; no remote study is active
from this track. Defaults/submission unchanged; automations paused, goal active.

## November 13, 14:26 UTC — budget inputs help but fail the full gate

The [completed six-model study](budget-development-results-2026-11-13.md) and
independent archive review passed integrity, but both seeds failed prediction.
Log-loss improvements vsinventory-only were3.69%/4.39%(<5%); sampled locations
improved against that control but remained worse than raw, especially late in
board generation. All14workers,2534local+1remote pins and192closed artifacts
passed. Supervisor1920187is absent; do not restart or reroll any stage.
No integration, fresh-holdout collection, games or submission change follows.
Next separately qualify private spatial cross-attention as a different context
representation, with exact disabled/zero controls and causal contracts before
registration of any new fit. Both automations remain paused; goal active.

## November 13, 14:16 UTC — portable budget scoring qualified

The [NumPy budget scorer](portable-budget-belief-scorer-2026-11-13.md) passed
923private-decision comparisons,7,864,320exact feature comparisons and144atomic
deadline interruptions. Default-off/zero-projection controls matched the prior
runtime exactly. Local CPU256-placement scoring p95was32.95ms. These are old
training fixtures with untrained weights, not prediction or strength evidence.
All101pins passed, no failure, no bot integration or submission change.

The exact Sketch5 supervisor1920187 remained live at14:15:42UTC. All six fits
completed8epochs and final checkpoints sealed; development evaluation continues,
with9workers completed and zero failures. At14:17UTC all six evaluations
finished and the same supervisor entered independent review; at14:19UTC its
first of six per-model audit receipts existed. No final gate yet. Follow the existing all-stage job and
registered closed archive review. Do not upload/change its frozen inputs or
launch duplicate stages. Both automations remain paused; top-five goal active.

## November 13, 14:08 UTC — six fits advancing; closure audit ready

The same budget-development supervisor1920187 was verified live at14:05:50UTC;
all six models completed4of8epochs, with zero failed workers. No development
score has been inspected and no model is integrated. The independent local
archive review is now registered; its live-receipt rejection check passed. See
[study report](budget-development-study-2026-11-13.md) and coordinator
`budgetDevelopment20261113`. Follow the existing all-stage job without uploads,
source changes or duplicate dispatch. After terminal and exact supervisor exit,
save the final status, fetch once and run the registered archive review.
The selected submission hash is unchanged; automations paused, goal active.

## November 13, 13:57 UTC — six budget-feature models training

The [development comparison](budget-development-study-2026-11-13.md) is LIVE as
`sketch5-budget-development-2026-11-13-v2`, exact supervisor1920187verified.
Linux environment and cached/uncached gradient checks passed. Six independent
one-thread CPU fits run on disjoint allocations, with zero failed workers.
There are954fit games/392families and250development games/98families, all from
the earlier training pool. These are development results, not fresh holdouts.
All six final epoch8checkpoints seal before any evaluation; no result yet.

The local complete pipeline contract passed. V1's upload refused16unusedlocal
fixture pins before upload or any model; the dispatch-only V2 removes those
pins and preserves the scientific plan and unplayed seeds. Use
scripts/remote_budget_learning_status.py, never duplicate/restart a stage or
edit/upload the2534local+1remote pins while the source lock is owned. After
clean terminal and exact supervisor exit, fetch once and audit the archive.
No automatic games, integration, default or submission change. Both automations
stay paused and the top-five goal active.

## November 13, 13:43 UTC — explicit budget features qualified

The opt-in [remaining-inventory input](budget-conditioned-belief-2026-11-13.md)
passed local engineering qualification on923private decisions and1,024generated
proposals. All59,072prefix features matched an independent scalar reconstruction;
future-label interventions had zero effect on earlier logits. Default-off and
zero-projection behavior matched the original exactly, and48deadline tests
returned no partial output. All102pins remained unchanged. V1/V2fixture/oracle
errors are preserved; the candidate source did not change between versions.

These are untrained weights and old training fixtures, with no optimizer updates,
held-out data or playing integration. No process remains active. Next qualify a
paired training pipeline and register a development-only comparison within the
original training families, preserving consumed validation/test sets. No such
fit is registered or launched yet. The selected submission hash is unchanged;
automations remain paused and the top-five goal active.

## November 13, 13:24 UTC — learning failed; sequence diagnosis completed

The [inventory-conditioned learning study](inventory-conditioned-learning-results-2026-11-13.md)
is closed and independently audited. Both seeds failed their existing gate:
post-opening log-loss gains were 4.28% and 3.94% against the matched constrained
control, below 5%; both piece-location Brier metrics remained worse than raw
controls. All 76 workers and 8,104 fetched artifacts passed integrity checks.
Supervisor 1752523 is absent. No model integration, games or submission change.

A separate [training-only sequence diagnostic](inventory-sequence-diagnostic-2026-11-13.md)
completed all six configurations after three preserved harness failures. Its
repaired V4 tracer exactly matched 49,152 canonical draws and likelihoods.
Independent review reconstructed all 768 contexts and their private masks,
observations, inventories and Brier arithmetic. Both seeds were slightly better
than raw controls early in the hidden-square sequence, but worse late, where
inventory-only forcing concentrates. Total forcing is not higher, and geometry
confounds scan order, so this is a descriptive lead, not causal/strength proof.

Next: separately qualify explicit remaining-inventory features for neural
logits, which currently receive no direct budget input even though the mask
knows those counts. Preserve teacher-prefix causality and a zero-feature control.
No next fit is registered. Consumed validation/test families cannot certify a
successor. No study process remains active; defaults/submission unchanged,
both automations paused, top-five goal active.

## November 13, 13:00 UTC — Resolve-prior interface qualified

The separate [positive-prior compiler](learned-resolve-prior-design-2026-11-13.md)
passed its registered local finite-game contract against the exact packaged
Resolve gadget. Across24two-action/four-world games with20,000iterations each,
maximum gap to the exact optimum was0.00001815. Uniform/default gadget behavior,
duplicate-placement mass, root ordering, endpoint binding and atomic deadlines
also passed. It uses synthetic scores only; no model or bot is integrated and
no strength result is claimed. Protocol/results are
`local-resolve-prior-contract-2026-11-13-v1`; keep their source pins immutable.

The same Sketch5 learning supervisor1752523 and reviewer1827929 remain live.
Four of six model/decoder audits are now complete; there is no terminal or final
prediction gate. Preserve the study and follow its existing closure/fetch/local
review sequence. Both automations stay paused, submission unchanged, goal active.

## November 13, 12:53 UTC — all model evaluations finished; audit halfway

The same inventory-learning supervisor1752523 remains verified live. All six
sealed evaluations finished without worker failures. Independent reviewer1827929
has completed three of six model/decoder audits and continues computing. No
terminal or final prediction gate exists yet. Preserve the same job and inputs;
never relaunch completed stages. After terminal and exact supervisor exit, fetch
and run the registered local archive/bootstrap audit before using the result.

The exact submission sources were checked against Obscuro AppendixC.3. A
[conditional Resolve-prior design](learned-resolve-prior-design-2026-11-13.md)
would retain sampled roots and guard evidence, using a qualified model only for
the positive root prior while preserving the gadget's follow/exit optimization.
It explicitly handles duplicate placements, unmodeled rights and turn deadlines.
This is a design, not an implemented candidate or a changed model gate. The
submission remains byte-identical to localv5/arena v4. Both automations remain
paused and the top-five goal active.

## November 13, 12:31 UTC — sealed model evaluation; portable scorer qualified

The same inventory-learning supervisor1752523 remains verified live. All four
models completed all8epochs; validation selected epochs7/8/8/8 and sealed them
before the six evaluations. There are zero failed workers. No test result or
model qualified for playing yet. Never duplicate or alter the running study.

A separate [portable private-history scorer](portable-belief-scorer-2026-11-13.md)
passed local execution qualification on all16old training fixtures:1,846private
observations,923decision scores/masks and144atomic interruption checks. It scores
256placements in30.11ms local CPU p95 with523,304bytes of untrained weights.
V1 arithmetic passed with numerical-library warnings; a360-product independent
bounded-input audit isolated the warnings to local matmul. V2 uses dot and finite
intermediate checks and passed with runtime warnings treated as errors. Both
versions and all results are preserved. No trained weights, held-out data, bot
integration, remote upload or submission change. The top-five goal remains active.

## November 13, 12:18 UTC — training halfway; population diagnosis completed

The same inventory-learning supervisor1752523 is verified live. Every model has
completed4of8epochs, all64exports passed, and there are no failed workers.
No held-out prediction result yet; do not duplicate, alter or upload its pinned
sources. Both automations remain paused.

Two [passive audits of all72population games](submission-private-decision-audit-2026-11-13.md)
completed under local compute ownership. Among29losses,15final choices tied for
minimum positive danger in saved roots,5had no roots and3looked safe in all
saved roots despite actual danger. Apparent root-safe alternatives in two losses
were risky in the larger independent sample.26losses ended at least5material
units behind;23had persistent earlier deficits. Actual opponent replies were
legal in saved roots for41of54large losing-game swings with roots. These are
descriptive, correlated posthoc observations, not new policy/strength evidence;
temporary exchanges also occur in wins. No change to the submission.

## November 13, 12:08 UTC — inventory-conditioned study launched

The [inventory-conditioned learning comparison](inventory-conditioned-learning-2026-11-13.md)
is running on Sketch5 as `sketch5-inventory-learning-2026-11-13-v1`. The exact
supervisor 1752523 was verified live; environment and CPU objective checks
passed. Private export/rules/causality audits precede all four paired fits.
There are 1,204 unchanged training games, 655 fresh validation games in 281
families and 696 fresh test games in 318 families. Collection eligibility,
cache hashes and request cadence passed independent review. Selections are
sealed before the six test evaluations. No accuracy or strength result yet.

All 4,609 local and one remote input pins remain frozen. Never duplicate or
upload source while this job owns the locks. The existing release is unchanged,
no automatic games or upload follow, and both automations remain paused.

## November 13, 12:01 UTC — submission handoff finalized

The selected ZIP remains byte-identical to local v5 / arena v4. All 1,096
manifest files, ZIP CRC, safe paths, executable launcher and archive limits passed
a final integrity check. Completed population results remain 14/24 Resolve,
11/24 Idle Budget and 11/24 auxiliary, with zero forfeits; no new strength gain
is established. Streaming recovery remains excluded after 48.5/100. See
[the composition ledger](submission-composition-2026-11-13.md). No upload or
default change occurred.

The separate public V3 collector completed 3,614 replays (1,412 downloaded,
2,202 reused); PID47017 was verified absent. Collection audits and fresh-family
freezing remain pending. Inventory-conditioned learning engineering qualification
and the four-fit/six-evaluation end-to-end fixture both passed, using existing
training games only. These are not held-out model accuracy or strength results.
No real-data learning protocol or remote training job has launched. Both
automations remain paused and the top-five goal remains active.

# Research status — November 13, 2026

## November 13: recovery confirmation fails; submission checkpoint retained

The unchanged candidate completed all100fresh games at **48.5/100**
(38W/21D/41L), zero forfeits, with paired95%interval39–57.5%.
The [independent confirmation audit](recovery-confirmation-results-2026-11-13.md)
passed all moves, private inputs, clocks, identities and776witness trajectories.
Supervisor1572175 is absent and the full study is fetched. No replication,
promotion, new package or upload follows. Keep the earlier15.5/24screen separate.

Recovery supplied normal search on31turns, including the actual placement on
eight posthoc checks. It still did not establish stronger play;37of41losses had
no emergency turn. Detailed examples distinguish a useful reconstruction,
queen loss before exhaustion, and an early risk tradeoff in a complete belief.
The selected archive remains the existing localv5/arena v4 combination.

The public top20V3collector remains active as PID47017, output
`data/public-top20-2026-11-13-v3`. It has selected3,614eligible games with a frozen
both-top20snapshot, bounded timeout retries, cache reuse and<=1request/second.
No fitting is active. Completion needs eligibility/cache/request audit and fresh
family separation before the separately designed inventory-conditioned model
study. Prior failed collectors and model gates stay preserved. Both recurring
automations remain paused; the top-five goal is still active.

## Earlier November 13: recovery screen passes; confirmation launched

The [integrated recovery controller](recovery-controller-2026-11-13.md) finished
all8safety and24screen games with zero forfeits. It scored **15.5/24** against
frozen Fogitos v5 (15W/1D/8L); independent review passed758artifact pins,
136local source checks and1,247remote before/after identities. Its descriptive
paired95% interval is43.75–83.33%, so no confirmed improvement is claimed.

One of three natural empty-main turns restored normal search over32valid
witnesses; none matched the actual placement. Two attempts failed. Seven of
eight final losing decisions were ordinary searches with immediate danger in
their sampled roots. The mechanism does not explain the whole score difference.

The unchanged candidate is locked for the separate [100-game confirmation](recovery-confirmation-2026-11-13.md):
job sketch5-recovery-confirmation-2026-11-13-v1, supervisor1572175, up to24parallel
lanes. Source/compute ownership and all original outcomes must be preserved.
Read its dedicated status tool; never duplicate the batch. The old screen is
complete and fetched. No arena upload, package replacement or default change;
both automations remain paused. The top-five goal remains active.


## November13: streaming recovery qualification passed, no strength claim

The [streaming-witness qualification](streaming-witness-2026-11-13.md) completed
all12private histories and536paired decision contexts on Sketch5. Five histories
needed replay; four gained additional valid placements across successive turns.
All1,161published witnesses passed independent replay, with no added empty
endpoint and charged update time<=1.7501s. The mechanism gate passes.

Actual placement appeared on only2of39recovery calls. Eleven control empty
endpoints were absent on the candidate, but this was a main-queue scheduling
difference after replay stopped, not a direct recovery result. No new games,
playing integration, submission or default change. Supervisor1489355 is absent;
no job is active. Next qualify explicit empty-main-belief search integration
under a new protocol; do not treat biased proposals as calibrated root beliefs.
The top-five goal remains active; both automations remain paused.

## November 13: submission checkpoint closed; suffix-witness feasibility audited

The [submission composition](submission-composition-2026-11-13.md) is complete:
the existing combined release scored14/24Resolve,11/24Idle and11/24auxiliary in
fresh population validation, with zero forfeits across78games including safety.
The selected archive equals the already active arena v4 bytes; no new upload or
stronger-policy claim follows. Both automations remain paused.

The new [suffix-witness study](suffix-witness-feasibility-2026-11-13.md) tests an
earlier unexecuted architecture idea: traverse the full known private suffix
before retaining current boards, preserving intermediate trajectories across
deadlines. V1/V2 harness failures are preserved (native argument shape, then
inactive en-passant FEN representation). V3 completed all exact-support checks
and three development comparisons:7/32/1valid endpoints versus0/0/0from the
matched cold queue at its work ceiling. One case passes the registered mechanism
gate. Independent review verified all40suffix witnesses. The actual position is
present in one case, but the motivating hidden rook attack is still absent.
These are biased feasibility witnesses, not uniform beliefs or strength results.
Supervisor1455361 is absent; no job remains active. No games or integration
follow automatically. Defaults/checkpoints unchanged.

The earlier collector mentioned below is no longer active: its metadata request
timed out with zero new replay downloads. Neural fitting remains deferred.

## November 13 at 03:51 UTC: constrained proposal engineering passed

The decoder produced **64 valid proposals in all 128 contexts**, for both fixed
seeds, at **43–44 ms local CPU p95**. All 1,669 actual endpoints remain admitted.
Capped rejection filled only 30/32 contexts per seed. However, constrained sample
Brier scores worsened on these training examples, so this is an engineering pass,
not a prediction or strength improvement. Read the
[results](inventory-decoder-results-2026-11-13.md). No model was integrated.

A separate collection is live at `data/public-top20-2026-11-13-v2`, PID41093,
tool session24465. It reuses caches and selects at most4,000games/200pages, with
both teams top20and active versions under the saved03:48UTCsnapshot. Do not start
another collector. The next hypothesis trains with inventory constraints already
in the loss; the design is frozen, but implementation qualification, fresh family
isolation and executable registration must precede fitting. No training job is
running. The arena v4is rank21in the new snapshot, so the top-five goal is unmet.


## November 13: inventory diagnostic found a concrete proposal defect

All **32,768** saved proposals passed an independent classification audit.
**76.16% / 75.71%** of the two joint models' proposals violate piece inventories
implied by private captures; both controls show the same problem. All **1,464**
actual positions pass. This is a training-only mechanism result for an experimental
sampler, not an incumbent arena diagnosis or a strength improvement. See the
[inventory report](joint-belief-inventory-findings-2026-11-13.md).
The independently registered check used 16 families, unchanged models and fresh
sampling seeds. No job is active. Next qualify constrained construction versus
capped rejection on unused training families; no successor fitting or integration
is yet registered. Prior failed gates and all checkpoints remain preserved.


## November 13 at 03:23 UTC: joint placement study closed; neither seed advances

All four fits and independent audits completed cleanly. The joint models reduced
held-out log loss by **1.62% and 1.86%**, below the preregistered 5%; one also
worsened occupied-square probabilities. CPU p95 passed at **165–166 ms**. These
are prediction diagnostics, not strength results. See the
[completed report](joint-belief-learning-2026-11-13.md) and completion receipt.
All 7,439 files are fetched, supervisor 3182661 is absent, and no job is restarted.
Next: a separately registered training-only check of impossible piece inventories
in generated placements. Defaults, checkpoints and paused automations unchanged.


## November 13 at 03:11 UTC: all four fits and held-out evaluations completed

The same supervisor **3182661** is live in independent likelihood/statistical
review. All four eight-epoch fits and all held-out evaluation workers completed
without execution failure. The scientific gate is still pending. Read-only
observer **87351** closed normally at its observation limit; this is not a job
termination. No observer is currently active. Continue through the exact job's
status reader, then fetch/audit after terminal closure. No new candidate, source
change, strength game or promotion. The previous goal turn was a verified wait;
this turn completed the fixed fits and evaluations.

## November 13 at 02:44 UTC: joint placement study launched

Sketch5 reconnection is verified. The new study supervisor **3182661** is live,
has passed CPU preflight and all 2,340 private replay audits, and is running four
parallel CPU fits. All four GPUs are occupied; the registered CPU alternative is
in use. No worker failures so far. Read
[the protocol summary](joint-belief-learning-2026-11-13.md) and coordinator
`jointBeliefLearning20261113`. Its single runner owns all export, four fits,
sealed test evaluation and independent review; do not launch another copy.

Collection completed with **2,000 eligible games**, **1,208 new / 792 reused**,
zero failures and compliant request spacing. The isolated inventory has
**1,204 training / 582 validation / 554 test games**, in **490 / 261 / 245 groups**.
Two additional local engineering qualifications passed without fitting real-game
labels. No prediction or strength result is available yet. Source hashes and
frozen bot checkpoints remain unchanged; both automations stay paused.

## November 13: joint placement component qualified; fresh data collecting

The new history-conditioned joint decoder and matched prefix-independent control
passed all engineering gates. The 32-game private export audit covered 6,686
events and 3,343 decisions; all 1,024 sampled placements matched the official
current observation. Redacting hidden information leaves inputs unchanged.
The toy correlation test gives 99.970% coherent mass versus 49.999% control;
this is mechanics evidence, not realistic accuracy or playing strength.
Read [the foundation report](joint-belief-foundation-2026-11-13.md).

Collector PID37745/tool session90326 is gathering the existing fixed selection
in data/public-top20-2026-11-13-v1: 2,000 eligible games,1,208new IDs and792cache
hits expected. Check progress.json and the live process before any action; never
start another collector. Both teams pass the saved top20/current-version filter.
Real-data fitting is NOT launched. The grouping code is qualified, and the
frozen design specifies fresh family exclusions, two seeds and prediction/CPU
gates. Next finish/audit this collection, freeze groups, then prepare the pinned
remote executable protocol. No default, checkpoint or automation changed.
Sketch5's restored session works; the previous paired learner is closed/failed.
The latest public snapshot still has Fogitos v4rank22, so the goal remains active.

## November 12 at 22:04 UTC: paired learner closed; no model advances

All collection and learning audits passed. The four fits completed, their 400
checkpoint hashes were verified locally, and supervisor 496374 is absent. The
observer and fetch are closed. Both Paired seeds failed: **47.15% / 48.37%**
continuation points versus **48.53%** keeping Original, on 113 fresh held-out
families. These are fixed-work diagnostics, not full-game strength. No successor
job, strength games, promotion or upload is running or authorized by the result.

The [completed report](paired-advantage-results-2026-11-12.md) includes all four
models and the 96-continuation replay audit. Sixteen repeats reveal measurable
action differences, but the current learner does not rank them reliably. A
queen override undoes an existing full-belief safety correction. Another missed
rook trade scores 15/16 versus 3.5/16; Black exhausts belief in every bishop branch
and only one rook branch. Its 1,934-world starting population already excludes
the actual arrangement. Both are selected mechanisms, not prevalence estimates.

Next research direction: a separately qualified history-conditioned joint belief
model, compared with the previous factorized sighting model. Its data, model and
gates still need design before any new training; current-observation consistency
alone must never be called full-history compatibility. Keep all consumed holdouts
and failures. Evidence: coordinator`pairedAdvantageLearning20261112` and
`results/paired-advantage-learning-completion-2026-11-12-v1.json`.

## November 12 at 21:38 UTC: collection completed; audit and fitting launched

Reconnection confirmed the detached collector finished at 19:35 UTC. All **256
sources and 7,136 continuations** completed with **zero worker failures**, no
provenance change and supervisor 2829246 absent. Collection took 9,688 seconds.
The shared-lock inventory froze **174,148 files / 14.11 GB** and 2,685 input/runtime
hashes in `results/paired-advantage-corpus-closed-2026-11-12-v1.json`.

The separate job `sketch5-paired-advantage-learning-2026-11-12-v1` is verified
live, supervisor **496374**, with **65 local / 176,788 remote pins**. It passed
the environment and synthetic fitting checks and is independently auditing the
entire corpus before permitting the four registered real-data fits. Observer
**94949** is active; resume it before creating another monitor. No strength
games, model promotion or upload follows automatically. The prior access block
is resolved and its failure receipts remain preserved.

## Earlier access interruption — resolved

Latest check, **21:31 UTC**: remote status is **unverified** because the SSH
master and configured socket are absent. The last verified check at 19:15 UTC
had the same collector 2829246 live, **6,224/7,136 continuations**, zero failures.
Observer 69035 exited on its local request timeout; this is not a collector
failure or proof of termination. No observer is active and no job was restarted.
Reconnection is requested. Inspect the existing job after reconnecting; it may
already have completed. Fitting remains unregistered pending verified successful
closure. Evidence: `results/paired-advantage-observer-failure-20261112-v1.json`
and `results/paired-advantage-direct-check-20261112T212615.json`. The local
helper draft now records a timeout as unverified and saves its observations;
only syntax was checked, with no bot or experiment code changed.
The same access blocker persisted for three consecutive goal turns, and no
closed-corpus artifacts are present locally. The goal is blocked pending the
requested reconnection. This does not terminate detached work or imply that
the collector failed. Latest receipt:
`results/paired-advantage-observation-20261112T213127.json`.
The [Ataraxos methods review](continuation-value-literature-2026-11-12.md#ataraxos-consistency-across-the-learned-components)
records component-consistency constraints for future neural search; it does not
alter this experiment or launch a successor. This turn was a verified wait.

## November 12 at 19:01 UTC: collector remains live; arena target rechecked

The exact same supervisor **2829246** remains live with **5,509/7,136**
continuations, all 256 sources complete and **zero failures**. Read-only
observer 14817 closed normally after its bounded window; no observer is
currently active. Receipt:
`results/paired-advantage-observation-20261112T190124.json`. This is a verified
wait, with no new model fit, strength score or change to the running experiment.

The official public leaderboard at 18:59 UTC lists arena **Fogitos v4 at #22**,
rating **1679.09**, versus **2018.91** for fifth-place Strongly Invisible v41.
The top-five objective remains unachieved. This arena version is different from
the frozen Linux v5 used locally. Raw metadata and its hashed receipt are saved
under `results/arena-leaderboard-check-20261112T185957/`. The first metadata
inspection failed locally on an unrated row; the repeated read handles null
ratings and archives raw bytes before interpretation. No replay was downloaded.
The prior 1,910-game cache remains eligible under its original top20 snapshot;
any new collection must check both teams against a fresh selection snapshot.

## November 12 at 18:50 UTC: paired collection remains live

The existing supervisor **2829246** is verified live with **4,916/7,136**
continuations and **zero failures**. All 256 source episodes are complete.
Read-only observer 16283 closed normally; its receipt is
`results/paired-advantage-observation-20261112T185004.json`. No observer is
currently active. Its exit does not stop the collector. This goal turn was a
verified wait; it established no new prediction or playing-strength result.

The prepared four-fit comparison still awaits complete collection, supervisor
exit, the locked artifact inventory and independent corpus audit. No partial
outcomes were used for fitting or selection. No new study or public download
was launched; the audited 1,910-game cache retains the both-teams-top20 filter.

## November 12 at 18:04 UTC: final-guard replay explains part of the old model loss

The same paired-advantage collector remains live: supervisor **2829246**,
**2,781/7,136 continuations**, zero failures. All 93 local source pins remain
unchanged. No fresh outcomes were opened for fitting or this analysis.

A complete posthoc replay of the frozen final king guard on all 107 consumed
old test parents would change seven/eight of the Representation models' choices.
Their recorded continuation scores become **49.42–50.35% / 50.12–51.05%** versus
**50.47%** for retaining Original. The ranges preserve [0,1] outcomes for one
uncollected third action; they are not confidence intervals. Guard ordering
explains part of the raw loss but does not establish an improved model. All four
raw model scores exactly match the archived evaluation. See the
[complete saved-guard analysis](action-value-learning-results-2026-11-12.md#complete-consumed-test-replay-of-the-saved-final-guard).

The first local analysis invocation failed on Linux NumPy shadowing the Mac
environment, before data analysis; V2 repaired import precedence only. Both
sources/methods and the failure remain preserved. No games, fits, fresh corpus
cases, selection rules, defaults or uploads changed. Read-only observer 73457
closed normally at 18:08 UTC, with the collector verified live at 2,981/7,136
continuations and zero failures; its exit is not a collector exit. The next action remains
closed collection, independent audit and the already-designed four fits.

## November 12 at 17:17 UTC: collection continues; an old learned override is explained

The existing paired-advantage collector remains live, supervisor **2829246**,
with **664/7,136 continuations complete**, zero failures and 64 parallel lanes.
The outcome-blind source gate retained 107 validation and 113 test families;
three overlapping families are excluded from modeling but their continuations
are still collected. All 93 local pins remain unchanged. No fresh model fit,
strength screen, default change or upload has occurred.

The [closed-data review](action-value-learning-results-2026-11-12.md#closed-model-training-diagnosis-after-launch-of-the-next-study)
replayed the previous selected/final models. Action ranking was weak even on
training examples; the selected Representation policies scored 0.71/0.02 points
below retaining Original there. Their improvement mainly concerned position
value. This is descriptive evidence on consumed data, not a new model selection.

The [replay explanation](action-value-learning-results-2026-11-12.md#replay-explanation-of-the-adverse-override)
verified all sixteen continuations of two previously selected examples. In the
adverse case, `c3c2` lost immediately to the hidden rook's d1–d8 line in every
repeat. The existing 185-world guard had changed that move to the safe block
`c6d7`; its evidence was absent from the learner's inputs, and all 32 search
roots missed the threat. Any future learned proposal must precede final safety
checks and emitted-action bookkeeping. The frozen paired experiment remains
unchanged and may still fail; its result will be retained either way.

## November 12 at 17:06 UTC: paired-advantage collection advances to continuations

The [registered study](paired-advantage-design-2026-11-12.md) is running as
`sketch5-paired-advantage-corpus-2026-11-12-v1`, verified supervisor **2829246**.
All **256 source episodes** finished, the family-isolation gate passed, and
**103 continuations** completed with **zero worker failures**. The 64 disjoint
CPU lanes compare two actions with 16 paired repeats each. These are fixed-work
diagnostics, not strength games. Preserve all 93 local/1494 remote source pins
and every ineligible or excluded source; do not rerun or replace any case.

The [separate fitting workflow](paired-advantage-fitting-2026-11-12.md) is
prepared, not registered or launched. Local synthetic qualification passed
400 saved checkpoints, validation-only selection, four selected-weight replays,
an intentionally corrupted selection and ten invalid closed-receipt controls.
No fresh outcome was used for these tests. After the entire collection closes
successfully and its supervisor exits, freeze the evidence, register fitting,
and independently audit the complete corpus before the four real-data fits.
No automatic games or default changes follow. Reuse the 1,910 audited public
replays; both teams must be top20 for any additional download.

## November 12 after 16:39 UTC: action-value learner finished, neither seed advances

The completed V2 corpus and learning execution passed all provenance and
independent audits: 768 source episodes, 5,352 continuations, zero collection
failures/censoring, and four 100-epoch fits. Supervisor 2213740 was verified
absent at 16:39:02 UTC; the old monitor is closed. The two Representation seeds
scored **48.71% and 49.30%** continuation points versus **50.47%** retaining the
original move on 107 held-out parents. These are fixed-work diagnostic outcomes,
not deployed-bot match scores. Both offline gates failed; no strength games or
playing integration follow. CPU latency passed.

The [completed analysis](action-value-learning-results-2026-11-12.md) separates
better prediction of position value from worse within-position action contrast.
Four repeats also give noisy action rankings. In the complete saved-belief audit,
56/669 moving players omitted the actual arrangement despite nonempty belief;
coverage is post-decision evidence only and removes no training/evaluation data.
The next [bounded design](paired-advantage-design-2026-11-12.md) compares a direct
paired advantage objective with absolute outcome learning, using the unchanged
old training split and fresh 16-repeat evaluation families. No new code/job is
qualified, registered or launched yet. Preserve every failed fit and old holdout;
never reroll the closed collection. Public replay cache remains 1,910 games with
both teams top20; no additional downloads. The top-five goal remains unachieved.

## November 12 at 16:31 UTC: audit interpreter mismatch isolated and repaired

Learning V1 stopped before real-data training: 64 parent audits completed, eight
failed exact feature equality. Its Linux synthetic fitting qualification and
whole-corpus inventory checks passed, and all source/data hashes stayed intact.
The [outcome-blind diagnostic](../results/action-value-feature-differences-2026-11-12-v3.json)
recomputed the eight failures and one passing control. Producing Python 3.14
matched every saved field; learning Python 3.10 differed only in policy entropy
by 2.78e-17–1.11e-16. Two diagnostic invocation failures are retained separately.

The [separate V2 execution](action-value-audit-interpreter-repair-2026-11-12.md)
uses the producing interpreter for the unchanged strict parent auditor. It adds
no floating-point tolerance and preserves every saved feature, outcome, split,
unused fitting seed, model and success gate. No games were repeated. Supervisor
**2213740** was verified live at 16:30:34 UTC; full audit and fitting remain
pending. Keep failed V1 and its source pins intact. The current job is
`sketch5-action-value-learning-2026-11-12-v2`, with the matching V2 status reader
and coordinator `actionValueLearning20261112`. No new strength result.

## November 12 at 16:22 UTC: corpus completed; audit and learning dispatched

Corpus V2 completed **768 source episodes and 5,352 paired continuations**, with
zero worker failures and unchanged input provenance. Supervisor 3868739 exited;
the read-only monitor confirmed terminal success at 16:20:01 UTC. A lock-held
freeze hashed all **153,414 evidence files, 22,267,769,337 bytes**. Receipt:
`results/action-value-corpus-closed-2026-11-12-v2.json`. Collection is closed;
do not resume it or fit the earlier failed V1.

Registered and launched `sketch5-action-value-learning-2026-11-12-v1` with the
unchanged learning specification. Supervisor **2096328** was verified live at
16:21:57 UTC. Its 57 local and 155,270 remote pins include every closed corpus
artifact. It first qualifies the Linux fitting path, then independently audits
all private-state restorations, raw decisions, rules, outcomes, resource receipts,
compressed files and grouped splits. Only an admitted corpus runs the four
predeclared fits, validation selection, sealed test evaluation and independent
weight/prediction review. No real-data model, offline success or strength gain is
established yet. See [execution protocol](action-value-learning-2026-11-12.md) and
coordinator `actionValueLearning20261112` for the current job.

## November 12 at 16:01 UTC: private input adapter qualified; collection continues

Corpus V2 supervisor 3868739 was verified live at 16:00:48 UTC, with all 768
sources and **4,522/5,352 continuations complete, zero failures**. All 76 local
input pins still match. The existing read-only monitor remains active; its handle
and latest snapshot are recorded in the coordinator. Do not duplicate the job or
alter its inputs. Freeze, register and launch the prepared learning execution
only after successful collection and supervisor exit.

The unintegrated private streaming input builder matches the registered offline
extractor on all 11 consumed development parents and rejects 66 invalid/consumed
queries. It accepts only private observations, emitted own actions and search
summaries; no fresh corpus or engines were used. Evidence is in
`results/local-action-value-private-inputs-2026-11-12-v1/result.json`.
See the [deployment limits](action-value-learning-2026-11-12.md#private-streaming-inputs-and-deployment-limits):
the clock feature must retain the training convention; replacing a returned move
alone would leave stale controller state and could bypass its final king guard;
one-action continuation gains do not prove a repeatedly applied policy is better.
No real-data fitting, playing integration, default change or strength claim.

## November 12 at 15:27 UTC: collection passes halfway; support evidence clarified

Supervisor 3868739 was verified live at 15:27:14 UTC with **2,693/5,352
continuations complete, zero failures**. All 768 sources are closed and all 76
local source pins still match. The bounded read-only status monitor exited at
the halfway milestone. Collection, models and admission rules are unchanged.

The [historical support review](opponent-modeling-evidence-map-2026-11-12.md#support-loss-is-different-from-an-empty-belief)
separates empty belief, full-support loss, root omission and final decision
quality. One of 139 fully logged retained snapshots lacked the actual arrangement
without a fallback; 38 additional missing samples did not cover full support.
All 22 parent snapshots in the stateful tactic pilot retained the arrangement.
These closed records do not identify a general loss rate or causal explanation
for defeats. The current learner remains frozen; fresh outcomes were not opened
for this review. Full corpus audit and fitting remain pending.

## November 12 at 15:19 UTC: CPU scorer qualified on fixtures; collection continues

Corpus V2 supervisor 3868739 was verified live at 15:19:06 UTC, with all 768
sources and **2,259/5,352 continuations complete, zero failures**. A ten-minute
observation window completed normally; it did not change or restart the job.
All 76 local source pins still match. No fresh fitting or strength results yet.

An isolated NumPy action-value scorer now reproduces the four existing synthetic
checkpoints over 256 input fixtures. It needs no Torch runtime, preserves
candidate-order symmetry, rejects malformed inputs/weights, and leaves unused
memory planes irrelevant. Maximum probability error was 3.28e-7. Representation
feature encoding/inference took about 0.245 ms p95 on this Mac, excluding history
maintenance and search. The first matrix-multiplication version emitted arithmetic
warnings despite finite matching outputs; its evidence/source are preserved.
Direct NumPy contractions passed with RuntimeWarnings fatal and empty stderr.

See [deployment preparation](action-value-learning-2026-11-12.md#separate-cpu-deployment-preparation)
and `results/local-action-value-cpu-2026-11-12-v2/result.json`. This is local
engineering work using synthetic weights, not a trained candidate or Linux
qualification. It is not uploaded, integrated or pinned by the current job.
Finish and audit the registered collection before fitting; qualify actual weights
and Linux inference separately only if the learner's unchanged gates pass.

## November 12 at 14:59 UTC: collection healthy; historical inference roles separated

The live corpus V2 collector reached **1,178/5,352 continuations with zero
failures**, verified supervisor 3868739 at 14:59:04 UTC. No fitting or new strength
games have started. The completed-source grouping and every live input remain
unchanged. The observation window found sustained throughput near one completion
per second; this is an approximate ETA input, not an arena performance measurement.

A [retrospective evidence map](opponent-modeling-evidence-map-2026-11-12.md)
rechecked six closed reports. The older learned opponent predictor passed
prediction but failed batch latency before its observation-transfer test; the
untrained likelihood advisory changed decisions in only 1/91 contexts; persistent
heuristic weighting failed availability/efficacy; public action proposals failed
their complete game screens. These are distinct interventions, so their results
must not be pooled as a single verdict on learned belief weighting. This review
registers no new experiment and changes none of the running study's decisions.
All fresh held-out outcomes remain unopened for tuning.

## November 12 at 14:39 UTC: all sources complete; paired continuations running

Corpus V2 completed all **768 source episodes without an execution failure**.
Its outcome-blind grouping gate admitted 669 sources, grouped into 452 training,
108 validation and 107 test families (454/108/107 parents). The 99 ineligible
sources remain recorded: 74 terminated before the target and 25 had no searched
alternative or an empty private belief. No sources were replaced. The collector
reported 1,329 matching restored follow-ups; full independent audit is still
required. Closed admission metadata and hashes are in
`results/action-value-source-admission-2026-11-12-v2.json`.

The same live supervisor 3868739 automatically entered its declared paired
continuation stage. At 14:38:56 UTC, **79/5,352 continuations had completed with
zero failures**. Up to 64 disjoint lanes remain assigned. Disk headroom was
41.97 GiB at source admission, above the 12 GiB reserve. These are diagnostic
collection counts, not strength games or predictive results. Keep the prepared
learning execution unregistered/unlaunched until the complete collection and
supervisor are terminal; do not read held-out outcomes for model selection.

## November 12 at 14:34 UTC: Linux fitting dispatch prepared

Corpus V2 supervisor 3868739 remains live, verified at 14:33:26 UTC with
**667/768 source attempts complete and zero failures**. No continuation targets
or real-data fits yet; the current source and seed manifests remain unchanged.

The [separate fitting execution](action-value-learning-2026-11-12.md) now has a
prepared remote freeze/registration/dispatch/status path. Seven synthetic
invalid-receipt controls passed, and both orchestrator and supervisor import
successfully with a shadowing `scripts` package. It will check the Linux package
inventory, rerun the synthetic fitting qualification, and audit every closed
source/continuation before admitting the four unchanged real-data fits.
It is not registered, uploaded or launched while collection owns the source
lock. No model or strength claim follows from these engineering checks.

## November 12 at 14:26 UTC: fitting path qualified on synthetic data

The [synthetic fitting qualification](action-value-fitting-preflight-2026-11-12.md)
passed all four fits, 400 checkpoints, sealed validation selection and independent
prediction replay. It rejected premature test access and a corrupted selection
record. No fresh corpus was opened and these fixture weights are not playing
candidates. The only fitting change records CPU affinity portably on macOS;
Linux behavior, model specification and all live collection inputs are unchanged.

Sketch5 corpus V2 supervisor 3868739 was verified live at 14:24:57 UTC, with
**397/768 source attempts completed and zero failures**. These are partial
collection counts, not strength results. No continuation stage or real-data
fitting yet. Finish and independently audit the complete declared collection
before registering the separate learning execution. Public cache remains 1,910
qualifying games; no new downloads, uploads or default changes.

## November 12 at 14:14 UTC: fresh action-value collection V2 running

[Corpus V2](action-value-corpus-v2-2026-11-12.md) is running on Sketch5 as
`sketch5-action-value-corpus-2026-11-12-v2`, supervisor3868739 verified live at
14:13:52UTC. **69/768 source workers are complete with zero failures**. These
are partial diagnostic collection counts, not game-strength scores. No paired
continuation targets or models have been produced yet.

The bounded-work actor is unchanged from its completed qualification. New corpus
audits verify each decision's recorded stop reason and work receipt, in addition
to the existing private-input, official-referee, checkpoint and storage checks.
Local reader contracts passed424ordinary/development decisions,16restored
decisions, compressed readback, and two corrupt-receipt rejection controls.
The same remote contracts passed, along with private-feature/model contracts,
compression and grouped-split preflights. Evidence:
`results/local-action-value-capacity-audit-2026-11-12-v1/result.json` and the
remote study's closed preflight records.

The complete study registers768new sources and up to6,144paired continuations
on up to64CPU lanes. Source/continuation/fitting seed ranges are fresh. V1 remains
excluded. An outcome-blind V1 census found478eligible among561clean sources and
435distinct training prefixes; this supports the collection design but does not
admit that failed dataset or prove V2's eventual grouping gate.

The new fitting orchestrator is only prepared locally and syntax checked, not
registered, uploaded or run. It uses the versioned capacity-aware corpus audit
and loads its process utility by explicit path. Do not modify pinned live inputs
or train before complete independent admission. No new public downloads, default
change, arena upload or top-five claim.

## November 12 at 14:01 UTC: collector repair independently qualified

[Capacity qualification V2](action-value-capacity-findings-2026-11-12.md)
completed all17workers without a failure in107.1seconds. The independent audit
matched390ordinary decisions across eight fresh pairs. The consumed capacity
case matched31preceding decisions and two restored follow-ups. All source/
runtime pins and private/referee checks passed; supervisor3593752 is absent.

This fixes collection admission for an existing valid retained policy, not the
playing bot. Neither training nor strength games have started. Keep failed corpus
V1 and qualification V1 excluded/preserved. Next preregister a fresh corpus with
explicit up-to128iteration/8,192-node semantics and capacity-aware evidence audit.
No current job or new public download; reuse the1,910both-team-top20cached games.

## November 12 at 13:58 UTC: qualification progress writer repaired

Qualification V1 used a create-only artifact writer for mutable progress and
stopped on FileExistsError. Sixteen worker records are clean, one is unstarted;
the source hashes match. The batch remains failed. The known capacity endpoint
and two restored follow-ups passed worker checks, but do not alone admit training.

[V2](action-value-capacity-qualification-v2-2026-11-12.md) preserves those results
and uses eight fresh paired contexts, with unchanged actors and admission rules.
It uses the existing atomic progress writer. Supervisor3593752 was verified live
at13:58:19UTC, with5/17workers complete and no worker failures. No public downloads,
training, new corpus or default change. Finish and independently audit first.

## November 12 at 13:54 UTC: collector failure diagnosed; repair qualification live

The original action-value corpus stopped at **561 clean sources, one failed
attempt and 206 unstarted sources**. No continuations or models ran. Preserve
V1 as failed; it is not silently resumed or admitted to fitting.

Two exact private replays identified the failure: Black at ply31 returned legal
c8e6 from a completed96-iteration policy. Its7,958-node tree was about to exceed
the existing8,192-node bound. The collector required all128iterations and rejected
the legitimate retained policy. Belief remained nonempty (14,943worlds), the
decision took0.54seconds against20allowed, and evaluator queries were complete.
Both diagnostic audits matched all15previous Black decisions exactly. Evidence:
`results/action-value-failure-review-2026-11-12-v2.json`.

The [isolated collector qualification](action-value-capacity-qualification-2026-11-12.md)
is now live on Sketch5: supervisor3431611, checked13:53:29UTC. It records exact
stop reasons, accepts only verified completed capacity endpoints, and still
rejects deadlines and incomplete evaluator work. Seventeen workers cover the
consumed failure plus eight fresh frozen/repaired pairs and controller clones.
Local classification contracts passed12negative controls. This is pipeline
qualification, not a new bot or strength result. No default or public upload.

The user reaffirmed the both-team top20 download filter. Existing1,910audited
replays suffice for public-policy uses; no extra downloads were made.

## November 12 at 13:24 UTC: collection progressing; audit preparation checked

Sketch5 supervisor 2623668 was verified live at 13:21:51 UTC. The registered
source stage has completed **294/768** workers with zero execution failures;
64 disjoint CPU lanes remain assigned. Paired continuations and model fitting
have not begun. These counts are partial collection progress, not game scores.

Separate, unpinned local audit/metric code passed arithmetic tests for family
weighting and uncertain censored returns, three corrupt-archive rejection checks,
and four consumed development checkpoint/private-ledger checks. Evidence is in
`results/local-action-value-audit-contracts-2026-11-12-v1/result.json`. The fitting
implementation is prepared and syntax checked, but has not been executed. No
live study inputs were edited or uploaded, and no new actor or model ran locally.
The complete fresh corpus still requires an independent audit before fitting.

The 1,910 audited public replays already meet the user's both-teams-top-20 filter.
Reuse them; no additional downloads were needed. Public played moves do not
supply alternative-action outcomes or private controller/search state.

## November 12 at 13:12 UTC: action-value collection launched

The [registered action-value study](action-value-corpus-2026-11-12.md) is running
as `sketch5-action-value-corpus-2026-11-12-v1`, supervisor 2623668. It generates
768 fresh source episodes and up to 6,144 paired continuations, preserving both
private controllers. Shared source prefixes stay in one data split. Its aim is
to test action-conditioned outcome learning against a search-feature baseline.

The fixed model comparison has 33 trainable parameters for Calibration and 3,298
for Representation, which reuses a frozen public-policy encoder. All eight
private-feature checks, action-order/frozen-weight contracts, canonical encoding,
grouping and verified compression tests passed remotely. The first ten source
workers completed without failure; this is a partial collection, not training
or strength evidence. Sixty-four disjoint CPU lanes are active, with no GPU.

Disk was measured at about 50GiB free. Completed logs are compressed losslessly
with raw/stored hashes and verified readback; a 12GiB reserve stops new admission.
Old evidence stays intact. Check the exact versioned status reader and source
ownership before acting. All declared collection outcomes must finish and pass
an independent audit before fitting; model rules and gates are already fixed.
No public replay downloads, default change, arena upload or stronger-bot claim.

## November 12 at 12:55 UTC: stateful continuations completed and audited

The [completed stateful study](stateful-action-continuations-results-2026-11-12.md)
passed all 128 continuations and independent private-input/outcome/provenance
checks, with zero failures or censoring. Eleven of twelve source episodes were
eligible; the first eight were selected before outcomes. All 22 restoration
follow-ups matched, including 16 in selected parents. There were 31 emergency
moves among 8,432 continuation decisions. Supervisor 2212175 is absent.

The selected action's aggregate advantage was only 0.78 percentage points,
with a descriptive parent-bootstrap interval of −15.63 to +16.41. One informative
case gave a pawn capture all policy mass, yet a knight move won 8/8 continuations
versus 5.5/8 by opening a rook-file tactic. Both parents retained the actual
arrangement; those paired branches did not use fallback. This is a useful
search-quality example, not a stronger bot or a proven universal action ranking.

No model fitting, strength games, default change or upload followed. The next
question is a fresh grouped action-conditioned continuation-value study against
a search-feature baseline; these parents are development only. No next job is
registered. Public downloads still require both teams in the saved top 20;
this study required no new public data.

## November 12 at 12:53 UTC: stateful paired actions running

The [registered stateful continuation study](stateful-action-continuations-2026-11-12.md)
passed all 12 source workers and its exact two-player restoration gate. The paired
continuation stage has completed 127 workers without an execution failure;
32 disjoint four-logical-CPU lanes are allocated. Supervisor 2212175 remains
verified live. Both players restore private belief, controller state and completed
UCI histories before the planned action intervention and paired future seeds.
This is fixed-work diagnostic policy evidence, not timed strength or training.

Use `scripts/remote_stateful_actions_status.py` for the exact versioned job.
Finish all declared continuations before preferences are interpreted, then fetch
and independently audit outcomes, private RPC, checkpoints and provenance.
Do not modify/upload pinned inputs or launch another copy. Public downloads
remain restricted to both teams in the saved top 20; this study uses self-play.

## November 12 at 12:34 UTC: controller restoration qualified

The [completed V3 qualification](controller-checkpoint-results-2026-11-12.md)
passed six fresh observer comparisons and all nine usable follow-up decisions.
It restores retained belief, private history, RNG, blueprint/book/caches and
replays completed Stockfish queries. Cold evaluator controls changed values in
all five usable contexts and the actual move in one. This is a restricted
fixed-work continuation result, with optional raw guards isolated equally;
it is not a stronger bot, timed-game result or interrupted-UCI qualification.

All source/runtime pins and private-input audits passed. The study completed in
17.47 seconds on six parallel lanes; supervisor 1945933 is absent. Preserve V1's
opening-book assumption failure and V2's wall-slice counter mismatch. No training,
strength games, default change or uploads followed. The next proposal is on-policy
paired action continuations preserving both players' private states; no new job
registered or launched. The 1,910 cached public games remain limited to both teams
in the saved top-20 snapshot; no more public downloads were needed.

## November 12 at 12:12 UTC: checkpoint foundation passed independent audit

The [completed foundation](private-checkpoint-results-2026-11-12.md) passed all
six private-context parent/off/restored policy comparisons and 29,778 matched
interrupted-belief work items. A full 262,144-world checkpoint used15.2MB and
took0.195s to export/restore. Independent decoding verified private ledgers,
visible facts and actual solved policies; all source/runtime/build pins stayed
fixed. Supervisor1177190 is absent. No training or strength game was run.

This preserves belief only, not the entire controller. Before a fresh learning
corpus, qualify the complete continuation state or explicitly define a reset
continuation policy. Do not substitute cold reconstruction for recorded belief
or historical score tables for actual policy. No next job is registered.

## November 12 at 12:09 UTC: exact private-state qualification running

The [checkpoint foundation](private-checkpoint-foundation-2026-11-12.md) is
implemented and dispatched as `sketch5-private-checkpoint-2026-11-12-v1`;
supervisor 1177190 was verified live while building separate native libraries.
It preserves pending belief enumeration, retained worlds and private events,
then records the actual solved policy separately from historical values.
Six fresh private prefixes and production-cap/clone/corruption tests precede
an independent audit. This is a belief checkpoint, not a whole-controller clone.
No training, strength games or default change follows automatically.

## November 12 at 11:45 UTC: paired continuations completed and audited

The [complete action-ranking study](paired-action-continuations-results-2026-11-12.md)
passed all 15 qualifications and 240 continuations, with zero forfeits/censoring
and unchanged 76 source/input and 1,174 remote pins. Supervisor 507286 is absent.
Historical scores agreed with outcome order in 6 positions, reversed in 5 and
tied in 4. Their favored action had only a 1.25-point mean advantage (descriptive
family-bootstrap 95% interval −5.47 to +6.67 points). Five first/last-half rankings
flipped. No strength or learned-model claim follows.

The clearest score reversal was a king capture that lost immediately, although
the original solved policy had already avoided it. Six branches began with empty
cold-reconstructed belief; 504/13,058 subsequent decisions were emergencies.
All remain counted. The next design needs state-consistent policy/action-value
targets before scaling collection or fitting. No next job is registered. Public
replays remain restricted to both teams in the saved top 20; no new downloads.

## November 12 at 11:29 UTC: paired action continuations running

The [registered action-ranking diagnostic](paired-action-continuations-2026-11-12.md)
compares recorded moves with their highest-scored legal alternatives at 15 fixed
positions from eight completed match families. Eight paired seeds per action
produce 240 continuations under unchanged frozen v5. All 15 reconstruction
checks passed; 9 continuations finished without failure at the latest check.
Job `sketch5-paired-actions-2026-11-12-v1`, supervisor 507286, runs on 48 disjoint
CPU lanes with two serialized startup slots. Use `scripts/remote_paired_actions_status.py`.
No automatic fitting, strength games or promotion. Audit all outcomes before
interpreting action rankings; actual-world frozen-policy outcomes are not minimax
or full-belief values. The top-20-only public corpus remains unchanged.

## November 12: eight private response audits completed

The [readout/response diagnostic](readout-response-results-2026-11-12.md) passed
all eight fixed-work pairs, read-only fingerprints and independent current-value
checks. Uniform current-value and best-response top actions matched in8/8; the
median finite-tree gap was.0270. This does not establish a stronger bot or justify
a production response guard. All79source and1,177runtime/input pins stayed fixed.
Supervisor354693 is absent; no games launched. V1 startup failure remains archived.
Next proposed direction: paired private continuations to test out-of-tree action
ranking, rather than another within-tree score adjustment. No new study registered.

## November 12: readout/opponent-response diagnostic dispatched

The [V2 protocol](readout-response-repair-2026-11-12-v2.md) uses eight fresh
private public-game prefixes with frozen v5. It compares displayed historical
values, current values, and information-set best responses within saved trees.
No playing policy changes or automatic games. V1 passed toy contracts but failed
before bot construction because startup lock files were missing; preserve it.
V2 adds startup initialization/contracts. Supervisor354693; use
`scripts/remote_readout_status_v2.py`. Verify live status before any new action.

## November 12 at 10:58 UTC: guard correction failed the strength screen

The [complete V2 result](guard-monotonic-games-results-2026-11-12.md) is
12.5/24 against frozen Linux v5 (11W/3D/10L), below 15 points, with zero forfeits.
All eight safety games, four raw-parity contexts and 32 completed-game audits
passed. The paired descriptive interval is 33.3–68.8%; no strength gain is
established. All source/runtime pins stayed unchanged. The supervisor terminated;
no confirmation, default change or arena upload followed.

Only 3/1,112 candidate decisions had empty belief; eight of ten losses had none.
Nine losses ended at least five material points down. A private replay shows the
final king guard replacing search's knight move with a queen move vulnerable to
a bishop omitted from all 32 roots. Another loss had the true board and fatal
threat represented, but search favored the risky action. These are distinct
coverage/evaluation problems. The next question is consistent action evaluation
over broader shared worlds and continuations; no new batch is registered yet.
The 1,910 public games remain limited to both teams in the frozen top-20 snapshot.

## November 12 at 10:43 UTC: guard qualification passed; safety running

The first integration preflight stopped before games on a frozen-parent optional
material guard that correctly timed out. Three private contexts passed exact
full parent/off parity. Its failed gate and sources are preserved.

The [fresh V2 protocol](guard-monotonic-games-repair-2026-11-12-v2.md) separates
fixed-work raw-search parity from timed optional-guard behavior. It keeps the
production bot unchanged. Qualification passed; eight safety games are running,
all8passed at4points and0forfeits;24screen games running at10:44UTC. Job
`sketch5-guard-monotonic-games-2026-11-12-v2`, supervisor3449176. Use
scripts/remote_guard_games_status_v2.py; no duplicate or pinned source changes.

## November 12 at 10:37 UTC: isolated correction integration launched

The [registered integration/game study](guard-monotonic-games-2026-11-12.md)
is live as `sketch5-guard-monotonic-games-2026-11-12-v1`, supervisor3299290.
It uses the unchanged diagnostic patch on frozenv5. Four fresh private-prefix
comparisons and edge/auditor contracts precede8safety and24strength games. No
learned prior, search, timing or belief change; no automatic confirmation or
promotion. Check scripts/remote_guard_games_status.py before any action.

## November 12 at 10:34 UTC: prior failed strength; guard defect reproduced

The [public-prior game cohort](public-prior-games-results-2026-11-12.md) completed
all56games with clean independent audits:11.5/24versusUniform and13.5/24versusv5,
zero forfeits. Neither advances. A material-prune override sometimes replaced
search with a move that loses the king in every checked world.

The [isolated monotonic-risk correction](guard-monotonic-results-2026-11-12.md)
passed223private contexts and1028synthetic comparisons. All36adverse component
redirects were corrected, with exact default-off parity and atomic cancellation.
This is diagnostic evidence, not stronger play. A separate full-turn qualification
and fresh safety/screen study is being prepared; it is not yet launched.

## November 12 at 10:02 UTC: public-prior game test, audit-only repair

The [exploration foundation V2](public-prior-foundation-results-2026-11-12.md)
passed all39executions and independent review. All eight private histories worked;
Learned and Uniform changed analysis but chose identical final moves. No strength
gain was established.

The first on-policy safety batch finished all8games at3/8(3W/5L), zero forfeits.
Its post-game feature audit compared nine-decimal wire clocks to six-decimal
replay clocks and failed. A passive corrected re-audit passes every check in all8;
the original failed run and inputs remain preserved. No strength screen launched.

The [V2 audit repair](public-prior-games-repair-2026-11-12-v2.md) is dispatched as
`sketch5-public-prior-games-2026-11-12-v2`, supervisor1970736. Actors, model and
native artifact are unchanged. Fresh8safety precedes24vsUniform and24vsfrozenv5,
up to24parallel lanes, with all inference charged to clocks. Use
`scripts/remote_prior_games_status_v2.py` or the corrected
`scripts/remote_prior_games_status.py`; the original V1 reader checked the wrong
supervisor filename. No duplicate job, automatic confirmation or default change.

## November 12 at 09:46 UTC: exploration qualification compilation repair

V1 failed candidate compilation because the additive Rust method lacked its
closing delimiter; its parent build passed. No contracts, conversions, private
probes or games ran. The failed output and all 34 registered inputs are preserved
in `results/sketch5-public-prior-foundation-2026-11-12-v1/registered-sources.zip`.

The [V2 repair](public-prior-foundation-repair-2026-11-12-v2.md) is live on Sketch5,
verified supervisor 1633555. It changes only that delimiter, with a new output
and eight fresh outcome-blind private prefixes; the frozen model, gates and
budgets are unchanged. Use `scripts/remote_prior_status.py` for this exact job.
No strength evidence, automatic games, default change or arena upload.

## November 12 at 09:39 UTC: public-prior exploration qualification running

The separately registered [root-exploration qualification](public-prior-foundation-2026-11-12.md)
is live on Sketch5, supervisor 1414685. It uses the exact released v5 sources,
a new opt-in native selector and portable NumPy inference of the frozen first
Current model. A quarter of exploring-root walks use either learned proposals
or a matched uniform control, temporarily bypassing KLUSS for that walk. No
legal move is pruned and the equilibrium objective is unchanged.

Build/default-off parity, selection/RNG/scope contracts and weight conversion
precede eight private histories from groups excluded from all teacher fitting
and evaluation. There are no strength games or automatic promotion. Verify the
exact supervisor with scripts/remote_prior_status.py; do not duplicate or edit
its pinned sources. The earlier imitation coverage gate remains failed.

## November 12 at 09:11 UTC: public policy learns, but misses coverage gate

The [six-model comparison](public-policy-model-results-2026-11-12.md) is terminal
and independently audited: six fits, 240 checkpoints, 6,922 held-out decisions
in 54 groups, source/runtime hashes unchanged. Current was locked before test;
both seeds improved log loss by about17% versus Linear and12–13% after the
opening. Top-three coverage failed the60% requirement: about51% overall and45%
after the opening. CPU encoding/inference passed at about1ms single/19–22ms batch32.
Memory's validation gain was small and it was not selected. No playing integration.

Post-decision inspection of six high-confidence disagreements found competing
captures/promotions and quieter teacher choices, with no immediate king loss
in either action's branch. It does not prove the alternative moves inferior.
The next question is full-support learned exploration, with a separate fresh
diagnostic and a uniform exploration control. V1 remains failed; no threshold
change, held-out tuning, default change or automatic games follow.
Review: `results/public-policy-model-review-2026-11-12-v1.json`.

## November 12 at 09:06 UTC: public policy models training on two GPUs

The [registered comparison](public-policy-model-2026-11-12.md) is live as
`sketch5-public-policy-model-2026-11-12-v1`, verified supervisor 675736.
Synthetic CPU/CUDA output and gradient checks passed for all three arms, with
maximum gradient discrepancy 1.20e-7. Private color/weighting contracts and
the unchanged 32,454/5,380/6,922 train/validation/test exports also passed.

Linear, Current and Memory each receive two fixed seeds and 40 epochs. The
Current/Memory arm is selected before test inference using validation only.
Both selected seeds must beat the learned Linear baseline, including after
the opening, and pass real CPU encoding/inference limits before a separately
registered playing experiment. No model score or strength gain is available.
Two idle GPUs and disjoint CPU lanes are allocated; other GPU users are untouched.
Check `scripts/remote_public_status.py` and do not duplicate this running job.

## November 12 at 08:50 UTC: public teacher export qualified

The [public-policy foundation](public-policy-foundation-results-2026-11-12.md)
passed on eight Sketch5 CPU lanes in 16.25 seconds. Private legal sets matched
all 186,596 decisions across 1,910 top20-versus-top20 games. The independent
fetched review passed all 44,756 top-five teacher examples, 1,929 unchanged
input hashes, grouped splits, eight rules fixtures and 95 corruption controls.
There are 228 train / 50 validation / 54 test groups; Farsight has zero test
rows under the fixed split. No model was trained and no bot changed.

Job `sketch5-public-policy-foundation-2026-11-12-v1` is terminal completed.
Review: `results/public-policy-foundation-review-2026-11-12-v1.json`.
Next register a fixed private-policy learning comparison using these public
teacher targets, separated from the failed private-value corpus and held-outs.
Prediction, CPU latency and later search/playing utility are separate gates.
No known live job; check current ownership before dispatch. No promotion or
arena upload is authorized by this data qualification.

## November 12 at 08:27 UTC: joint-belief prediction failed; full audit passed

All eight fits and the one-time evaluation completed in 850.07 seconds on two
Sketch5 GPUs. Joint Brier error was .15921/.15285 against calibration
.11046/.11038, history .13113/.13317 and marginals .16159/.15428. Both joint
seeds failed every required predictive comparison. CPU single-query latency
passed at 8.66/10.17 ms p95. No integration or strength games follow.

The independent fetched review passed 8,962 local pins, 8,964 unchanged remote
pins, 320 checkpoint selections, 25,954 private records, grouped splits and all
saved-prediction/bootstrap/latency arithmetic. Model study V7 is terminal;
no research job is currently known live. Full evidence:
`results/belief-value-model-review-2026-11-12-v7.json` and
[results report](belief-value-model-results-2026-11-12.md).

An outcome-blind census of the already audited public corpus found 44,756
moves from top-five snapshot teachers, but uneven team coverage (Farsight only
14 games; Crimson Fog zero). There are 138 matchups and 1,835 components after
joining repeated complete/first-24-ply trajectories. These are data-availability
counts, not independent tests or model scores. Notes:
[public corpus](arena-learning-corpus-2026-11-12.md).

The next selected question is private action proposals from stronger public
players. First qualify export/legal masks and register teacher weighting,
grouping, predictive/latency gates and later search use. No public model or split
exists yet. Preserve all failed models and consumed held-outs without retuning.

## November 12 at 08:16 UTC: private corpus audited; eight model fits running

The fresh IPC held-out collection completed all 144 games with zero forfeits or
censoring. Its independent review passed all 8,194 private decisions, exact
persistence, rules, clocks and 85 local / 1,197 remote pins. Maximum logging was
11.493 ms. Review: `results/belief-value-holdout-review-2026-11-12-v2.json`.

[Model V7](belief-value-model-protocol-2026-11-12-v7.md) is verified live on
Sketch5, supervisor PID 3388717, at `training-eight-models`. Two available GPUs
and disjoint four-logical-CPU lanes run the four fixed arms with two seeds each.
Its independent data audit passed 25,954 rows from 479 sealed games, grouped
140 train / 31 validation / 29 test. No test prediction or strength conclusion
is available yet. This predicts recorded-policy outcomes at reached roots;
counterfactual search values would require a separate qualification.

Pretraining repairs preserved all failed attempts: V3 failed imports before
worker creation; V5 failed uv inventory on the home cache before data export.
The exact interpreter and repository cache subsequently passed qualification.
A separate synthetic GPU study reproduced the old deterministic adaptive-pool
backward failure and passed equivalent fixed-pool CPU/CUDA checks for all four
arms, with maximum gradient discrepancy 1.20e-7. It read no game labels or fit
weights. V4/V6 model studies were not fitted. Source/defaults are unchanged.

Monitor the current versioned supervisor with `scripts/remote_learning_status.py`;
the old status reader can misclassify it as stale. Fetch only this job through
remote_compute.py; do not duplicate a stage or upload while source is owned.
No automatic games, integration, promotion or submission follow this diagnostic.

## November 12 at07:33UTC: fresh collection74/144; first45 independently audited

The IPC held-out collection remains live on32parallel Sketch5 lanes. It has
74completed games and zero reported failures; process2262658 was verified at
07:32:45UTC. Independent review of the first45closed games passed2,104private
records, clocks/rules and85local/1,197remote pins, with maximum10.52ms logging.
Review: `results/belief-value-holdout-review-2026-11-12-v2-partial-1.json`.
This partial review does not admit training; require the full144game IPC review.
Model V3 remains prepared, unregistered and unfitted. Never duplicate collection.

An outcome-blind census of all335development games found18,144eligible records.
The logged sample has more boards than the searched-root count on12,690(69.94%)
records; it is independently sampled, not necessarily a superset. Only275(1.52%)
records had empty beliefs. These counts support testing decision quality with
nonempty beliefs as well as exhaustion, without establishing causality or model
usefulness. See [coverage notes](belief-value-development-coverage-2026-11-12.md).
No model design, gate, playing policy or active source pin changed.

## November 12 at07:23UTC: parent recorder qualified; fresh IPC held-outs live

IPC qualification completed all nine Linux transport contracts, eight fixed-work
comparisons and24short games. Independent review passed496private decisions,
78local/1,190remote pins, complete exact-byte persistence and zero forfeits;
maximum logging10.16ms. The first review tripped over the smoke-completed.json
marker while globbing directories; a separate corrected reviewer passed the
same immutable evidence. No game was repeated. Review:
`results/belief-value-ipc-review-2026-11-12-v2.json`.

Separately registered [fresh held-out V2](belief-value-holdout-protocol-2026-11-12-v2.md)
is live as`sketch5-belief-value-holdout-2026-11-12-v2`, PID2262658,
32parallel lanes, no GPU. At07:23UTC one of144games had completed, no failure.
It uses qualified IPC recording, unchanged frozen policies, fresh940seeds and
fixed94100001validation/test assignment. All previous failed held-out games
remain excluded from training/selection. Require full independent
`holdout_review_ipc.py`before model registration.

[Model V3](belief-value-model-protocol-2026-11-12-v3.md) preserves the four fixed
arms/gates and335development games, with the new qualified144held-outs and
fresh942seeds. Code for`freeze_reuse_v3.py`and`register_model_v3.py`is prepared
and statically parsed, not executed. No inventory, model plan, fit or prediction
exists yet. This remains data collection, not new-bot strength evidence.

## November 12 at07:15UTC: held-out log loss audited; parent recorder qualifying

The144game holdout cohort finished with zero forfeits/censoring but failed its
data gate. Game`holdout-v5-20-black`lost White's entire60record private stream;
the decision metrics retained587,133buffered bytes. Its cleanup consumed about
5.52seconds, consistent with the referee's5.5second hard-stop path. Persistence
was scheduled after engine cleanup. The precise blocking frame is unknown.
All9,121available private records, game rules/private views/clocks and
73local/1,185remote pins passed independent audit; maximum logging12.22ms.
The missing stream is not reconstructed, and the study/model-admission gates
remain failed. Review:`results/belief-value-holdout-review-2026-11-12-v1-failed.json`.
The prepared model V2 was never registered, fitted or evaluated.

The [new transport](belief-value-ipc-transport-protocol-2026-11-12-v1.md) sends
charged, serialized records to a parent-owned Unix-socket recorder. It no longer
depends on the bot's cleanup to persist completed records. Nine local and Linux
contracts passed, including exact60record survival after abrupt SIGKILL and
blocked cleanup, malformed/truncated record rejection, memory bounds and
stalled-reader timeout. The first local sandbox attempt could not bind a socket;
its failed log is preserved, and the authorized host test passed separately.

[Linux qualification](belief-value-ipc-qualification-2026-11-12-v1.md) is running
as`sketch5-belief-value-ipc-2026-11-12-v1`, PID2098164. It has31available lanes,
eight parallel fixed-work cases, then24short integrations if all pass; no GPU.
Fresh938seed ranges,78local pins, original50ms logging gate and all frozen
policies remain fixed. No full dataset, training or strength games auto-launch.
Require independent`ipc_review.py`before a new fresh-holdout/model protocol.

## November 12 at06:49UTC: held-out collection123/144; first105audited

The fresh held-out cohort has123completed games and zero reported failures on
30parallel lanes. Independent passive review of the first105closed games passed
rules, private inputs, clocks and73local/1,185remote pins:6,386logged decisions,
maximum11.34ms logging, zero forfeits/censored games. Review:
`results/belief-value-holdout-review-2026-11-12-v1-partial-1.json`.
The complete144game audit is still required before model registration.

Pre-registration review repaired three training-harness details: contracts now
use the declared V2seed; model-worker admission uses24GiB rather than the reused
game helper's12GiB; and a new versioned process-tree walker includes children
launched by worker threads in RSS accounting and cleanup. A real Linux
thread-child contract precedes fitting. Static parsing passed; remote contracts
are pending. These changes alter no model architecture, data-selection rule,
prediction gate, running collection source or frozen bot. Historical launchers
remain unchanged.

## November 12: public top-20 corpus complete and audited

Downloaded1,910eligible games,186,596plies,54.1MB of replay JSON. Both played
versions belong to teams in the frozen top20snapshot. Every replay passed
independent rules, private-view, clock, identity and version checks. All ended
naturally; no game was filtered by its outcome. Request spacing stayed above
1.05seconds. Four injected corruptions were rejected by the reviewer. The
[collection notes](arena-learning-corpus-2026-11-12.md) link its manifest and
audit. This dataset is separate from the ongoing private-belief diagnostic;
no public model has been trained or training split chosen.

## November 12: logger qualified; fresh held-out games running

Buffered logging V1 passed eight fixed-work comparisons but lost all32private
streams in24short games: referee SIGTERM bypassed Python finally/flush. V2's
wrapper-only graceful termination repair passed its real-process shutdown check,
storage contracts, eight fixed-work comparisons and24fresh integrations.
Independent review checked474private decisions, max9.04ms logging,
66local/1,178remote pins, complete persistence and no forfeits.
`results/belief-value-buffer-review-2026-11-12-v2.json` records the pass; V1's
failures remain preserved.

Job `sketch5-belief-value-holdout-2026-11-12-v1`, PID890052, now collects144fresh
validation/test games on30parallel Sketch5 lanes, no GPU. Its
[protocol](belief-value-holdout-protocol-2026-11-12-v1.md) requires the complete
collection and independent audit before model registration. The
[new model design](belief-value-model-protocol-2026-11-12-v2.md) reuses all335
integrity-audited old games as training/development only, including the five
timing violations, with entirely fresh held-out families. The failed engineering
study remains failed. No models have been fitted, and public games stay separate.

## November 12: private corpus timing failure; buffered logging qualification

V2 is terminal failed at335/384parents, with49never admitted. All335games ended
naturally, zero forfeits/censoring. Independent review passed rules, clocks,
private inputs and **50local/1,162remote pins** across19,524logged decisions
including24smokes. Five decisions violated the declared50ms logging limit;
median0.916ms, p99 10.412ms, maximum492.945ms. Four stalls occurred after capturing
0–49boards in under0.5ms. Synchronous disk I/O or scheduling are plausible causes,
not proven separately. The timing gate remains failed; model registration and
training have not run. Preserve all attempts and do not resume the49unplayed slots.
Review: `results/belief-value-corpus-review-2026-11-12-v2-failed-final.json`.

A separate [buffered-logging qualification](belief-value-buffer-protocol-2026-11-12-v1.md)
is dispatched as `sketch5-belief-value-buffer-2026-11-12-v1`, PID548536. It retains
private sampling and charged snapshot/serialization work, but holds exact bytes
in a bounded16MiB buffer and writes at controller close. Eight local storage
contracts passed. Linux repeats them, then eight fresh fixed-work parity checks
and24short integrations, with the original50ms logging gate. No full corpus,
model fit or strength games automatically follow this qualification.

The public collection continues independently. Its first653replays passed a
full referee reconstruction of63,658plies, both private views and game clocks,
as well as both-top20/current-version eligibility and request spacing.
Review: `results/public-top20-rules-review-2026-11-12-v1-partial-1.json`.

## November 12: public top-20 corpus collecting; private corpus audit expanded

The user authorized a broad public-game download, with both players in the
top20. A frozen leaderboard/version filter selected1,910games from10,000recent
completed-game metadata records. The local network-only collector is running;
the first155downloaded replays passed an independent identity/version/rank
check. All replay requests were within the approved selection, and the minimum
request spacing was1.050seconds. No private logs were requested. The snapshot
lists Fogitos at rank20, active arena version4; top-five strength is not achieved.
See [collection design](arena-learning-corpus-2026-11-12.md) and
`results/public-top20-collection-review-2026-11-12-v1-partial-1.json`.

The instrumented V2 corpus separately reported300/384games at05:58UTC, zero
failures. Its expanded independent audit passed222parent games plus24smokes,
12,672private decisions,50local/1,162remote pins, no censored outcomes and
maximum25.12ms logging. Local deterministic encoder/grouping checks and154
private-turn extraction checks on excluded V1 data also passed. These are
development checks; Torch/Linux model qualification and fitting remain pending.
The public collection is not added to the registered private-model splits.

## November 12: joint-belief value comparison prepared; corpus still running

At05:45UTC the V2 corpus runner reported203/384parent games and zero failures,
on29parallel lanes. These are frozen-policy training games, not a new candidate's
strength results. All50local active-source pins remain unchanged. The earlier
independent partial audit remains the last completed audit; final corpus review
is required before fitting.

The [fixed next diagnostic](belief-value-model-protocol-2026-11-12-v1.md) compares
calibrated search, private memory, marginal piece locations and a joint-world
encoder, each with two seeds. The marginal and joint arms have equal parameter
counts; only the order of nonlinear encoding and aggregation differs. Inputs
exclude referee state and chosen actions. Family/game/perspective weighting and
trajectory grouping prevent repeated views from inflating effective data size.

Feature/model code, sealed export, independent review, training, resource-aware
runner and completed-corpus registration are prepared. Static parsing passed;
no remote contracts, model fits or strength tests have run for this diagnostic.
The separate learning dispatch preserves the old pinned launchers and gives
CUDA an RSS watchdog instead of their8GiB virtual-address limit. It will only
be uploaded/dispatched after the current job releases source ownership.

Even a prediction pass would require a new branch/frontier qualification before
search integration. Predicting the frozen policy's outcome does not by itself
teach a winning continuation. No bot default, arena submission or automation changed.

## November 12: corpus startup omission repaired in a fresh V2

V1finished failed:23natural parent games, two native C++startup forfeits,
359unattempted. Independent audit passed43local/1155remote pins and1418logged
turns; no played-game integrity error. A missing process-local THP policy in
our new wrapper matches the earlier diagnosed native startup symptom.
[Failure and concrete drawn-endgame evidence](belief-value-corpus-v1-review-2026-11-12.md).

Fresh job `sketch5-belief-value-corpus-2026-11-12-v2` is dispatched with the
existing THP-off worker launcher, new seeds and24short integration games before
384parents. All8qualifications and24integrations passed;48smokeinitializations
took at most1.345s, zero failures. The collection is running29parallel lanes,
with3/384parent games closed at latest audit.50local/1162remote pins and
500private turns checked; max13.8ms logging. Partial review:
`results/belief-value-corpus-review-2026-11-12-v2-partial-2.json`.
It preserves both frozen policies and all prior failures; no model,
new playing bot, or strength gain is claimed. [V2 protocol](belief-value-corpus-protocol-2026-11-12-v2.md).
This supersedes the older active-V1 status below.

## November 12: fresh belief-conditioned corpus started

Job `sketch5-belief-value-corpus-2026-11-12-v1` is active on25parallel
Sketch5 lanes (50physical cores, noGPU). All eight fixed-work instrumentation
checks passed and were independently audited: unchanged raw policies, values,
roots and belief identities; all sampled boards compatible with private views.
Logging took0.49–1.47ms in these checks. All six32ply integration games also
passed independent audit:128logged turns, max11.4ms logging, no forfeits or
clock/protocol errors. The384fresh frozen-policy games against v5, Adaptive and
auxiliary recovery are now running. No new playing bot, fitting or strength claim.

[Protocol](belief-value-corpus-protocol-2026-11-12-v1.md); partial review:
`results/belief-value-corpus-review-2026-11-12-v1-partial-2.json`.
Preserve all previous failed-model results. Current job status supersedes older
“no live job” entries below.

## November 12: history-value models failed held-out prediction

V2 completed six fixed fits in32.18s using six parallel Sketch5 lanes. Both
history-model seeds failed: Brier .261/.209 versus calibration .158/.173 and
current-view .249/.223. CPU batch32p95 was1.57/1.65ms, passing latency only.
Independent fetched audit passed495local/496remote pins,240checkpoints and all
2259private records; splits23/8/12families,589testrows. No stronger bot or model
integration. V1's virtualenv-path failure before training remains preserved.

See [full result and limits](history-value-results-2026-11-12.md) and
`results/history-value-review-2026-11-12-v2.json`. No job is live. Next inspect
frozen-v5/population actors and raw private telemetry, then design a fresh
belief-conditioned branching corpus with predeclared groups and action-parity
checks. Do not retune the consumed historical test families or rerun these fits.

## November 12: continuation-value pilot completed and audited

All32 private-history continuations completed in428.81s on25Sketch5 lanes.
Independent audit passed28local/1126remote pins,96startups, private RPC isolation,
reconstructed rules and clocks. There were2066subsequent decisions, eight empty-
belief emergencies,492incomplete timed guards, zero forfeits and no censored
outcomes. No model, default change or strength gain is established.

The pipeline now produces reached-root features from private inputs only, with
all labels/provenance separate. Its32records comprise just four independent
parent-pair families.12of16parent-action branches had different outcomes across
the two seeds; a single continuation is a noisy target. V1's dependency failure
and V2's timed-guard qualification failure remain preserved. V3 qualified fixed-
work raw search separately from the unchanged timed playing policy.

See [results and paired game examples](continuation-value-results-2026-11-12.md),
`results/continuation-value-review-2026-11-12-v3.json`, and the
[literature/architecture notes](continuation-value-literature-2026-11-12.md).
Next: inventory development-eligible authentic private histories, then register
a larger grouped value/policy-conditioned study. No job is currently live.

## November 12: native solver comparison completed; sampling deferred

Both native solver builds passed oracle, explicit-trajectory, parser and poker
checks. The eight-lane study completed 154 finite-game training runs in 61.81
seconds. Independent audit passed 21 local pins, 23 remote source/compiler/
interpreter hashes and two unchanged binaries. No engine or full chess game ran.

The equal-time gap ratio was 2.835, failing <=0.80. At equal work the runtime
ratio was 2.469. All tolerance, worst-seed and checkpoint-overshoot checks passed,
but do not override the failed primary gate. A separate post-hoc policy audit
found identical top-one root actions in all 32 paired comparisons, with median
total variation 0.000212. See [native results](native-sampling-results-2026-11-12.md)
and `results/native-sampling-review-2026-11-12-v1.json`.

Further sampling optimization on these development graphs is deferred. Next is
an authentic [private-history continuation-value diagnostic](continuation-value-direction-2026-11-12.md),
before deciding whether to learn a value model. This is design only, with no
registered continuation job. Frozen bots, source snapshots, defaults, paused
automations and arena submission remain unchanged. No study is currently live.

## November 12: external sampling passed correctness, failed equal-time usefulness

The separate external-sampling architecture diagnostic completed all 133 training
runs on eight Sketch5 lanes. Independent audit passed 17 local pins and 18
unchanged remote hashes. Exact expected regret and average-strategy updates,
shared information-set sampling, perfect recall and poker convergence passed.
No engine or full chess game ran.

At equal node work, the median sampled/dense equilibrium-gap ratio was 0.640,
but its runtime ratio was 2.226. At equal time, the median paired gap ratio was
1.419, failing the required <=0.80. Six of eight cases met the non-regression
tolerance; all worst-seed and time-overshoot checks passed. No integration follows.
See [results](external-sampling-results-2026-11-12.md) and
`results/external-sampling-review-2026-11-12-v1.json`.

Next is a separate [native solver hypothesis](native-sampled-solver-direction-2026-11-12.md):
port both dense and sampled algorithms fairly and test whether the work advantage
survives implementation costs. This is design only, with no registered native
job. Preserve both failed Python efficiency gates; no default or arena change.

## November 12: root-sampled solver mechanics passed; efficiency failed

Implemented an isolated ordinary-CFR solver with root sampling, corrected regret
and strategy-average increments, and exact information-set best responses.
Sketch5 job `sketch5-sampled-solver-foundation-2026-11-12-v1` completed all45
finite-game training runs on eight parallel workers. Independent audit passed
14local pins and15unchanged remote hashes. No chess engines or strength games ran.

The analytic poker equilibrium and brute-force best responses agreed; all eight
private trees passed perfect recall and raw-update checks (max discrepancy
3.55e-15). Final poker gaps were<=0.0154. All eight tree comparisons met the
quality tolerance, but median sampled runtime was1.31times dense at matched node
work, failing the<=0.80gate. No integration follows. See
[protocol/results](sampled-solver-foundation-results-2026-11-12.md) and
`results/sampled-solver-foundation-review-2026-11-12-v1.json`.

Next is a separately designed external-sampling variant that samples opponent
actions inside roots, with a matched alternating dense reference and exact
strategy-average checks. It is not implemented or dispatched yet. Preserve
the root-only negative result; do not rerun or reinterpret its gate as passing.

## November 12: discovery full-game screens completed, neither advances

All 56 games finished; independent audit passed 236 local pins and 1,455 unchanged
remote hashes, with zero forfeits or clock/provenance failures. Both strength
screens scored **10.5/24**: 9W/3D/12L against random additions and 10W/1D/13L
against frozen v5. No confirmation or promotion follows. All 112 startups passed.
Elapsed time was 27m29.5s with up to 16 parallel games.

Only one of 1,784 screen decisions exhausted belief (a loss against random
additions); all 998 decisions against v5 had nonempty beliefs. Refinement changed
roughly one third of decisions without consistently reducing actual immediate
king exposure. Some losses knowingly accepted a bad represented world, while
some material sacrifices won. Avoid treating hindsight material loss as proof
of a bad private-information decision. See [complete findings](discovery-fullgame-results-2026-11-12.md)
and `results/discovery-fullgame-review-2026-11-12-v1.json`.

The read-only solver sparsity census failed its criterion (13.93% median
zero-both-reach nodes, almost all frontier leaves); the simple pruning shortcut
is deferred. The next [sampled solver direction](sampled-solver-direction-2026-11-12.md)
is a design only, not a launched study. Its first diagnostic must separate
unbiased regret updates, strategy averaging, convergence and actual work/time
before any new playing controller. No remote job remains live for this cohort.

## November 12: discovery full-game study is running

Independent clock audit passed all 16 decisions and 225 local/348 remote hashes.
All 16 decisions refined within budget; six added worlds. Actual allocation was
eight lanes, with zero emergency moves, evaluator restarts or hard kills. Seven
private prefixes were new and one was known, all with fresh seeds. Prior history
was prepared off-clock; this establishes feasibility, not strength.

The [full-game protocol](discovery-fullgame-2026-11-12.md) runs eight safety games,
then 24 games against random additions and 24 against frozen Fogitos v5, using up
to 16 simultaneous games. Job `sketch5-discovery-fullgame-2026-11-12-v1` is live,
PID 1812838. Remote native parity, atomic capacity refusal, retained initial
policy, startup admission and nine auditor negative controls have passed.
All eight safety games passed independent review: 3/4 against v5 and 2/4
against random additions, with 312 candidate decisions, zero emergency moves and
zero forfeits. Both 24-game strength screens are now running. These safety scores
are not confirmation evidence. In one loss the true board was among published
roots, and its only immediate escape had a lower continuation value.
See [architecture questions](architecture-next-questions-2026-11-12.md).

The sole change after clock qualification preserves the initial policy if new
roots cannot fit the tree. No cross-turn reuse, automatic confirmation, default
change or upload. Check live state before further action; do not launch a second
copy or change pinned sources during the study.

## November 12: clock qualification V1 failed; unchanged candidate in V2

V1 exact postmortems reproduced all three frozen decisions. The five dangerous
Kxe2 roots each assign probability1 to the knight's king capture and value-1.
Their effective readout weight is20.5%, yet modeled Kxe2 value remains.374 versus
.194 forKd1 and.148 forKf1. This is a weighted-value tradeoff, not an omitted
capture or wrong terminal score; its strategic merit needs actual games.

Twelve ordinary-budget decisions passed, but two contexts failed the prelude's
full-enumeration/nonempty assertion. Completion and size were not logged separately.
The runner also allocated11lanes instead ofthe declared8. V1 failed overall;
213local/336remote pins were verified. No games followed.

V2 (PID1210016) is running with the **same candidate and timing settings**. It
validates and logs the current prior ledger without artificially requiring it to
be fully enumerated, enforces8lanes, and still requires16complete legal timely
decisions with no emergency. Fixed context selection gives7new private prefixes
and1previously examined early terminal prefix; all seeds are fresh, no strength
claim. Completed postmortems are not repeated. See
[V1 review and V2 correction](discovery-clock-v1-review-and-v2-2026-11-12.md).

## November 12: discovery clock/value qualification dispatched

Job `sketch5-discovery-clock-2026-11-12-v1` (PID 737416) is running under parent
locks with up to eight lanes. Three explicit debugging postmortems must reproduce
the old decisions exactly and export published root weights, alternatives and
opponent reply policies. They are not new efficacy trials. Eight unexamined
private contexts compare random/directed additions with fresh seeds under the
ordinary turn allowance, charging the latest belief transition and all search.
The prior historical endpoint is prepared off-clock; this is not a full game.

The locked schedule spends 35% of remaining search time on the initial policy,
then at most 20% of what remains probing up to 4,096 worlds, followed by retained
structure refinement. Completed probes and the initial policy survive a phase
deadline. No final action guard or cross-turn tree reuse is added. All sixteen
new decisions must be legal, timely and fully explained by saved values, with
at least twelve refinements and one augmentation. No games follow automatically.
See [qualification protocol](discovery-clock-qualification-2026-11-12.md).

## November 12: decision-directed discovery passed its mechanism diagnostic

All eight historical private contexts / 24 decision arms completed in 93.49s on
eight Sketch5 lanes. Independent audit verified 190 local pins, 313 remote hashes,
legal policies, preserved analyzed structure and clean processes. Directed root
additions changed two dangerous decisions to choices with zero immediate king
capture in their full compatible sets; equal-size random additions changed
neither. One case gained previously absent support, while the other reweighted an
already represented threat. Five other cases remained immediately safe.

A third danger persisted: Kxe2 was chosen with all five dangerous worlds present
in the 40 roots, although Kd1/Kf1 were immediately safe in all 316 worlds. Final
entry weights/action values were not exported, so its cause remains unresolved.
This is a development mechanism pass, not a strength result. Directed decisions
took 1.858–4.505s excluding history reconstruction/startup, not a clock guarantee.
No job remains live; no games, default, or arena change. Next is fresh private
value/weight telemetry and normal-turn-budget qualification, without retuning
these completed contexts. See [findings](decision-directed-discovery-findings-2026-11-12.md).

## November 12: decision-directed root discovery dispatched

The new diagnostic keeps the first search tree, probes up to 4,096 compatible
worlds for immediate king-capture replies to its proposed move, adds at most
eight witnesses, and solves again with fresh regrets. No final-action override
is used. Three arms compare unchanged support, eight random additions, and
move-directed additions in the same eight previously examined private contexts,
with fresh seeds and 256 + 512 iterations. The addition arms have equal root
counts; measured CPU time may differ. Threat-selected roots are deliberately
biased support, not posterior samples.

Job `sketch5-continual-discovery-2026-11-12-v1` dispatched as PID 38556 under the
parent locks with eight parallel lanes and serialized startup. There are no
strength games or automatic follow-on games. The cold within-turn prototype does
not yet qualify cross-turn replenishment or fix the earlier exit-value crash.
See [registered design](decision-directed-world-discovery-2026-11-12.md).

## November 12: exploration diagnostic completed; missing root support identified

All eight paired private-context probes completed and passed independent review
(186 local pins, 309 unchanged remote hashes). Balancing exploration restored
both-player service in five even-root contexts but changed only one move; immediate
king-danger counts did not improve. Existing king-aware frontier scores were
correct throughout. This is a mechanics result, not a stronger bot.

Two fresh samples missed every dangerous world for the selected action: Nc3-b5
was fatal in 134/10,352 compatible worlds but none of its 32 roots; Ke1xe2 was
fatal in 5/316 worlds but none of its 32 roots. Both schedules chose those moves.
These are compatible-set counts, not calibrated opponent probabilities, and the
original timed roots were not logged. A separate 24-world context chose safely
when searched cold, despite its earlier continual loss; retention/model effects
remain to be isolated.

No job is live. Next is a bounded design/diagnostic for decision-directed root
discovery and support replenishment, with explicit weights and equal turn budgets.
The old strict exit-value crash still needs magnitude logging and a validated
numerical repair before another continual full game. No confirmation/default/
arena change. Detailed evidence and limitations:
[exploration findings](continual-exploration-findings-2026-11-12.md).

## November 12: balanced root/player exploration diagnostic dispatched

The isolated candidate changes only the deterministic root/exploring-player
schedule: alternate the player for each root on successive root sweeps. Eight
historical private contexts compare both schedules with identical exact beliefs,
32 sampled roots, search seeds, 512 iterations and the 32,768-node cap. Four
contexts are selected tactical losses; four are historical controls. Fresh seeds
and alternating arm order are registered. This cold, fixed-work test does not
reproduce the prior continual trees or original timed decisions.

Remote preflight checks default-off native-tree/policy parity, balanced services
on odd/even root counts and the already-enabled king-aware leaf behavior. Private
probes reconstruct only observations and own moves, then measure root/full-belief
king-danger support after choosing a move. All eight probes run in parallel with
serialized evaluator initialization, under source/compute ownership. A 120-second
search watchdog is diagnostic only; no strength claim or normal-clock equivalence.
No automatic games follow. The old numerical crash remains uncorrected; a strict
near-unit rejection check does not establish its missing offending value.

Job: `sketch5-continual-exploration-2026-11-12-v1`, dispatched PID 3616934.
Protocol: `benchmarks/plans/sketch5-continual-exploration-2026-11-12-v1.json`.

## November 12, 00:07 UTC: complete continual-search screen failed

The independent audit verified all 52 outcomes, 174 local pins and 1,393 unchanged
remote source/binary/package hashes. Safety scored 2/2 against each comparator;
keep those four games separate. The full screens scored **13.5/24 against matched
cold search** (13W/1D/10L) and **5.5/24 against frozen Fogitos v5** (5W/1D/18L).
The cold comparison includes one candidate forfeit at ply 90, from an invalid
exit value while constructing the next resolving gadget. No forfeits occurred
against frozen v5. Neither passes. No confirmation, promotion or upload occurred.

Startup admission worked on this cohort: all 104 constructors completed, at most
two concurrently, with unchanged startup deadlines. The longest pre-construction
queue was 81.35 seconds; waiting did not consume a game clock. This resolves the
observed research startup burst, not every possible arena startup environment.

Several tactical losses used complete policies and nonempty beliefs. Examples:
v5-03-White moved Nc3-b5 with its king exposed to a hidden rook on the d-file;
v5-06-Black played e4xf3, exposing its king on the e-file; v5-08-White played
Be2xg4, also opening the e-file. These are evidence to inspect, not proof that
any particular root sample contained the threat: roots were not recorded.

Code review found a deterministic exploration alias: selecting root i mod N and
exploring player i mod 2 gives every root only one exploring player when N is
even. The profile already enables king-aware material leaves; do not describe
that setting as missing. Native terminal markers still distinguish an actual
king capture from a capturable king; quantify effects rather than assume failure.
The exit-value crash could be roundoff near unit values, but its exact offending
value was not saved. The next bounded diagnostic will inspect root/player
coverage and tactical support before a fresh playing candidate is proposed.

Evidence: `results/continual-fullgame-review-2026-11-11-v3.json` and
`results/continual-startup-admission-review-2026-11-11-v3.json`.

## November 11, 23:39 UTC: preliminary reuse gain; fresh full-game V3 is running

V2 is terminal failed and independently audited. Four safety games completed
at 0/2 versus cold search and 1.5/2 versus frozen Fogitos v5. Its stopped screen
completed eight games per comparator: **7/8 versus matched cold search** and
**5/8 versus frozen Fogitos v5**, including two candidate startup forfeits.
The latter comprises four wins, two draws and two startup losses. All other
closed games passed passive private-input, move, clock and process-isolation
audits. Thirty-two planned screen games never started; do not resume V2 or pool
these partial results into a later screen. The study did not advance.

The independent review verified 171 local input pins, 1,390 unchanged remote
source/binary/package hashes, reconstructed every replay and checked score and
telemetry accounting. Across 608 candidate decisions (safety plus played screen
moves), there were zero emergency moves or empty beliefs. The screen reused
histories on 389/438 decisions and expanded analysis on 321. Both sides kept
nonempty beliefs in the longer matched-control wins. This supports testing the
architecture further; it is not yet a confirmed strength gain.

Private replay findings: the sole played screen loss to cold search ended with
our king and pawns versus rook/king/pawns, with internal value already near -0.93;
it was not a fallback loss. A win versus frozen v5 included five opponent
emergency moves, while another came with both beliefs intact. One screen draw
left our rook, bishop, knight and pawns against a bare king, so endgame conversion
is still a meaningful weakness. The other screen draw reached bare kings and is
not evidence of a missed win. Tree capacity remains a pressure point (249/438
screen decisions reached at least 32,000 nodes); causality is unestablished.

V3 changes **research startup admission only**: at most two bot constructors
at once, queued before process creation and the official initialization timer.
Up to 16 games still play concurrently. The candidate, cold control, frozen
package, 13/15-second startup limits and all move budgets are unchanged. All
safety/screen seeds are fresh. The remote eight-process admission test passed,
including slot release after an injected failure; six passive-auditor corruption
controls passed. All eight safety-game bots initialized successfully (the new
architecture took 2.85–7.42 seconds); four full-clock safety games are live.
The single runner conditionally continues to two full 24-game screens. No
separate screen job, automatic confirmation, promotion or upload is authorized
by its gates.

Evidence: `results/continual-fullgame-review-2026-11-11-v2.json`.
Current protocol: `benchmarks/plans/sketch5-continual-fullgame-2026-11-11-v3.json`.
Current job: `sketch5-continual-fullgame-2026-11-11-v3`, PID 2651796, verified live.
Next: monitor V3; do not change qualified sources or duplicate its stages. Finish
both screens and audit resource/startup intervals and all private game evidence
before selecting a candidate. Frozen artifacts and defaults remain unchanged.

## November 11, 23:29 UTC: full games started; screen draining after startup failures

The isolated protocol adapter and passive full-game audit are implemented. V1
failed synthetic preflight because the audit assumed replay frames had FENs;
no games started. V2 reconstructs positions from accepted moves, verifies both
private observations, and passed its fixture plus six corruption controls. The
candidate and both comparators are unchanged, with fresh V2 seeds.

All four full 180+2 safety games completed and passed clock, private-input,
policy, process-isolation and provenance checks. Continual search scored 0/2
against the matched cold-search control and 1.5/2 against frozen Fogitos v5.
These safety outcomes are not a strength screen. No candidate emergency moves
or empty beliefs occurred in the first three closed safety games; the fourth
is being analyzed.

The conditional screen started 16 games in parallel. Two candidate startups
exceeded the unchanged 13-second Stockfish initialization allowance, both while
waiting for `readyok` after `uciok` arrived around 10 seconds. Admissions stopped;
already-running games are draining. Preserve these forfeits and all played
outcomes. No candidate qualifies from this incomplete, failed cohort. Do not
restart it, widen its deadlines, or overwrite its evidence.

The first cold-control losses used complete policies and nonempty beliefs.
Retained structure frequently filled the 32,768-node capacity; one decision
retained 31,885 nodes and added just 28 expansions. This is a candidate mechanism,
not proof that retention caused the loss. One frozen-opponent safety game ended
in repetition despite positive internal values, another issue to inspect.

Protocol: `benchmarks/plans/sketch5-continual-fullgame-2026-11-11-v2.json`.
Job: `sketch5-continual-fullgame-2026-11-11-v2`; process was verified live.
Next: audit the terminal attempt, inspect the private histories, and register a
new resource/startup qualification before further full-game tests. Defaults,
paused automations and arena submissions are unchanged.

## November 11, 23:08 UTC: native private conditioning qualified

The new native filter passed **37 exact private-transition comparisons** against
the Python/referee reference, plus 30 rule-fixture comparisons covering both
colors, castling through attacked squares, en passant under check, promotions,
duplicate histories and empty support. Seventy invalid inputs were rejected
without mutation. Default-off parity and 576 mixed-resolver oracle updates
passed. Independent artifact review derived the new native source from the
original archive and patches, verified 159 input pins and terminal build hashes,
and checked all decision/attempt records and clocks.

Four parallel episodes completed **41 legal, within-budget decisions**. None used
an emergency move, restarted/killed its evaluator, or exceeded the turn budget.
Thirty-six decisions carried histories and 19 retained expanded analysis. One
transition had no compatible expanded history and cold-started explicitly; no
capacity restarts or zero-entrance readouts occurred. Both White episodes ended
in king captures by the candidate; the two Black episodes reached the declared
24-ply cutoff. These short capture-greedy episodes are mechanics evidence, not a
strength score or a controlled comparison with earlier trajectories.

Paired timings over the same frozen states measured **81.67× speedup for private
conditioning only**. During decisions, conditioning reached 0.00894 seconds and
total search transfer reached 0.09891 seconds. The earlier 1.95-second filtering
peak came from different trajectories and is not an end-to-end causal speedup.
All four startups were 4.23–9.83 seconds, within the original 13-second limit;
this does not erase the preserved startup failures in older studies.

Failed attempted decisions and private inputs are now logged before assertions;
post-build failures also save terminal source hashes. The previous native-boundary
study remains failed overall. No source/default promotion or upload occurred.

**Next:** isolate the protocol adapter and preregister normal-clock full-game
safety, matched cold-versus-continual and frozen-population comparisons. The
architecture's mechanics are ready for that test; its playing strength is unknown.
Evidence: `results/continual-native-condition-review-2026-11-11-v1.json`.
Protocol: `benchmarks/plans/sketch5-continual-native-condition-2026-11-11-v1.json`.
Job: `sketch5-continual-native-condition-2026-11-11-v1`, terminal completed.

## November 11, 22:55 UTC: native boundary is faster; overall study failed

The native cut/blueprint calculation matched the Python reference in all 31
paired audits (maximum difference 3.33e-16). Across three alternating timing
repetitions per boundary, summed median times improved by **97.54× for this
phase**, not for an entire move. Both native 24-ply episodes completed 12 clean
decisions; 18 decisions reused histories and 13 retained expanded analysis.
Default-off parity, 576 resolver oracle updates, six native fixtures and 14
transactional rejection checks passed. Independent source/terminal-hash review
verified 149 input pins and the derived native code.

**The overall gate failed.** The Python-reference Black episode could not finish
its third current policy. Its failed decision row was not saved before the
assertion, so the exact final phase is unavailable; preserve this limitation.
Two startups took 22.53 and 28.09 seconds, above the original 13-second limit
although within the diagnostic 45 seconds. The remote job is terminal failed;
its intermediate `progress.json` still says running and is not authoritative.

Native private conditioning now dominates transfer: up to 1.95 seconds, compared
with at most 0.039 seconds for the new boundary calculation. Next is moving that
private filter to native storage while comparing exact selected histories against
the reference, and saving failed decisions before validation. No games launched,
strength gain, default change or upload. Evidence:
`results/continual-native-transfer-failure-review-2026-11-11-v1.json`.

## November 11, 22:38 UTC: continual Resolve/Maxmargin mechanics qualified

The new mixed resolver passed 576 exact terminal-history oracle passes across
48 cases, including both colors, unequal group priors, shared information,
zero conditional chance, and both pure-regime endpoints. Maximum difference was
2.22e-16; six malformed inputs were rejected. A separate read-only audit checked
140 source/input pins, native identity, default-off parity, clocks and all records.
The frozen native build was reused unchanged.

All four parallel 24-ply private on-policy episodes completed: 48 legal current
policies, zero emergency moves, evaluator restarts/hard kills or budget failures.
The continual cases carried histories on 18/22 later decisions and retained
expanded analysis on 10 (six White, four Black). The new mixture had positive
global entrance mass throughout; zero current-infoset entrance readouts were
observed. This is a new-seed diagnostic, not a controlled strength comparison
with the earlier basic-Resolve result. Four startup times were 4.19–12.32 seconds,
within the original 13-second limit, despite the separate 45-second diagnostic
allowance. Three continual decisions cold-started for capacity (10,227, 16,358,
12,959 required initial-policy nodes versus 8,192 available); one had no expanded
compatible history. Maximum transfer time was 0.542 seconds.

The implementation follows the paper's effective entrance mixture and alternate
value offsets. Group weights are opponent choices; only within-group weights
are chance. It retains simultaneous fixed-profile updates rather than the paper's
alternating schedule, zero reach gifts, top-one commit and the capped belief.
Positive global entry does not guarantee positive entry at our current information
set in every possible game. No safety or convergence guarantee is claimed.

**No full-game strength result, default change or upload.** Next: profile and
reduce the native/Python state-transfer cost and capacity-driven cold restarts,
then run fresh safety/full-game comparisons against cold search and the frozen
population. Do not rerun the completed mixed diagnostic.

Evidence: `results/continual-mixed-review-2026-11-11-v1.json`.
Job: `sketch5-continual-mixed-2026-11-11-v1`, completed 22:37 UTC.

## November 11, 22:26 UTC: basic continual controller passed on-policy mechanics

The separately registered V2 controller completed four short private on-policy
episodes on four Sketch5 CPU lanes. All 36 decisions were legal, had a complete
current search policy, stayed within their turn budgets, and preserved the old
search unchanged. The independent artifact/clock review verified 133 pins,
unchanged native binaries, raw decision records and terminal job state.
The two cold controls made 14 decisions; the continual cases made 22.

Across the continual cases, 15 later decisions carried histories and five
retained expanded analysis (three White, two Black). Black explicitly restarted
five times because initializing the retained current worlds required
9,288–25,560 nodes, exceeding the 8,192-node cap. Transfer/conditioning reached
1.23 seconds on one turn. White also logged 1,236 zero-entrance readouts across
its searches. These are useful architecture measurements, not win-rate evidence.

V1's incomplete-root initialization and UCI startup failures remain preserved.
V2 reserves exact initial-policy capacity before admitting retained/new worlds.
Its diagnostic startup allowance was 45 seconds, separately reported from the
original 13-second limit; all four actual startups took 1.63–5.12 seconds. This
does not erase the earlier timeout or establish deployment reliability.

**No full-game strength score, promotion or upload.** Next is a correctly
accounted Resolve/Maxmargin mixture to address zero-entrance updates, followed
by native transfer/storage work and fresh cold-versus-continual full-game tests.
The current controller still uses basic Resolve, zero reach gifts and a top-one
policy commit. No historical guards were added to this new search.

Evidence: `results/continual-controller-review-2026-11-11-v2.json`.
Job `sketch5-continual-controller-2026-11-11-v2` is complete; do not rerun it.


## November 11, 22:10 UTC: repeated search entries and new worlds qualified

The separate entry-model qualification completed on Sketch5 at 22:06 UTC and
its artifact review passed at 22:10. Six repeated-cut cases, both-color native
insertion checks (12 transactional invalid-input rejections), default-off parity
and all eight saved-tree probability/value audits passed. The review checked
121 source/input hashes and independently derived both native source variants.
Identical boards with different opponent information remain distinct, while
new worlds share our current information only after private-view/legal checks.

The model now distinguishes cutting one search game from replacing its resolving
gadget: the new gadget replaces the previous entrance layer, avoiding accidental
multiplication of all past gadget probabilities. This is current-search metadata,
not a reconstructed posterior over physical game history. The same 39 unsupported
histories remain explicitly reported in one reused development context.

No new strength evidence. Next is the budgeted continual/cold playing controller
and an on-policy private-transition qualification. The completed job is
`sketch5-continual-entries-2026-11-11-v1`; do not rerun it.
Evidence: `results/continual-entries-review-2026-11-11-v1.json`.


## November 11, 21:52 UTC: grouped resolver arithmetic qualified

The isolated continual-search resolver completed on Sketch5 at 19:44 UTC;
the fetched-artifact review passed at 21:52. All 216 fixed-profile update passes
across 18 toy-game cases matched an independent terminal-history oracle, with
maximum error 2.22e-16. Tests covered both colors, unequal and zero chance,
zero/mixed/full opponent entrance, shared opponent information and transactional
rejection of ten invalid inputs. Default-off native parity passed. The audit
checked 117 source/input pins and independently derived the compiled native
source from the frozen archive and patches.

All eight frozen V8 tree audits also passed their conditional-value oracle.
Of 4,055 retained boundary histories, 39 had zero blueprint counterfactual mass,
all in case 3 (`2404102-black`). That context retrospectively follows `e7e6`
while the diagnostic search selected `e8c8`; it is not evidence that an on-policy
controller loses support at the same rate. The 39 unsupported histories include
39 of that case's 55 current roots. The resolver explicitly refuses such an
unsupported boundary; it does not remove those histories or fabricate values.

The new native API separates chance from opponent entrance: chance affects both
players' counterfactual regrets, whereas entrance affects only ours. The gadget
offers one follow/exit decision per opponent information set. This is a basic
Resolve construction with profile alternate values and zero reach gifts.
It has no Maxmargin switch or playing-controller integration yet.

**No strength result or new playing bot.** Saved-tree diagnostics explicitly use
uniform source chance, not the previous controller's gadget weights. Multi-turn
source chance/sequence reach, unsupported/new-root handling, a fully budgeted
controller and fresh games remain necessary. The next implementation must carry
that reach decomposition between searches, rather than reset it to one at each
new boundary. No arena/default/automation changed.

Evidence: `results/sketch5-continual-resolve-2026-11-11-v1/gate.json` and
`results/continual-resolve-review-2026-11-11-v1.json`.
Job `sketch5-continual-resolve-2026-11-11-v1` is terminal; do not rerun it.

## November 11, 19:30 UTC: native continual-search mechanics qualified

The isolated native continuation passed all eight private-transition cases on
Sketch5, with seven retaining expanded analysis. Across 41,224 source nodes,
9,415 nodes and 167 expanded positions survived; the dual-player information
graph retained 2,035 additional boundary roots compared with acting-player IDs
alone. Those additional branches are a structural finding, not a strength gain.

The candidate keeps native positions, both private-history identities and the
previous strategy, while zeroing regrets/visits/value moments. Six subsequent
CFR passes matched the independent Python oracle on every retained tree. Old
snapshots stayed unchanged; default-off parity and synthetic positive/negative
contracts passed. Artifact review verified 97 source/input pins, loaded binary
identities, graph closure, case counts and resource assignments.

The completed job is `sketch5-continual-native-2026-11-11-v8`: eight lanes,
16 physical cores / 32 logical CPUs, zero GPUs and zero failures. Startup took
1.15–6.56 seconds, under its unchanged 13-second allowance. After repeated UCI
startup timeouts on one heavily busy lane, V8 used one measured-availability
sample to choose disjoint NUMA-local lanes. It reused the exact V7 native build;
private searches remained parallel. Earlier build, transition-checker,
probability-order and startup failures remain preserved and are not counted as
passes. [Architecture and correction trail](continual-search-architecture-2026-11-11.md).

**This is not a playing bot or a strength result.** The eight reused development
contexts have fresh RNG seeds, not fresh held-out positions. Recorded own actions
may differ from the probe's choice. Uniform root weights serve only the CFR
oracle. Next: correctly grouped blueprint/alternate values, explicit chance and
opponent entrance reach, new-root handling, then a budgeted controller and fresh
cold-versus-continual games. No default, arena package or automation changed.

Evidence: `results/sketch5-continual-native-2026-11-11-v8/gate.json` and
`results/continual-native-terminal-review-2026-11-11-v8.json`. Do not rerun V8.

## November 11, 18:48 UTC: primary track changes to continual search

The user asked for a fundamental architectural change. The proposed exact-belief
king override is deferred before implementation. The new main track is a
persistent imperfect-information search engine: retain useful tree structure
and the previous strategy, condition on new private information, and initialize
fresh optimization state for a changed subgame. Blueprint counterfactual values,
resolving and native execution are still required; existing flags are not a
substitute. [Architecture and comparison plan](continual-search-architecture-2026-11-11.md).

The first implemented forest/rebase primitive passed eight private-tree audits
and 24 structural rebases on Sketch5, with eight CPU workers and no failures.
Four rebases retained additional knowledge-connected counterfactual roots;
old policies stayed separate from zero-initialized regrets. Artifact review
verified 25 source/input pins and all raw results. No within-search recall
collisions were found; pre-root histories remain unverified. This is a structural
diagnostic, not a playing bot or strength result. No new observation was processed.

The completed job is `sketch5-continual-search-foundation-2026-11-11-v1`.
Do not rerun it or launch games from this gate. Next: carry a native search through
actual consecutive private observations and compare with a cold solve under the
same total budget. Frozen opponents, defaults and paused automations are unchanged.

## November 11, 18:32 UTC: parallel cohort complete; no candidate advances

The user-authorized parallel runner finished all **34 remaining games in
10 minutes 21 seconds**, using 30 simultaneous two-physical-core lanes.
The full 72-game issue cohort scored **growth 9/24, tactical refresh 10/24,
combined 10/24** against its frozen Linux parent. No forfeits, no selected
candidate and no confirmation. Preserve the resource distinction between the
first 38 serial games and the 34 parallel games. Five games failed their strict
king-guard completion audits (six affected decisions); all outcomes remain in
the score. The independent descriptive replay/score audit passed while retaining
those failures. [Results and private-game analysis](misty-issue-parallel-results-2026-11-11.md).

Two material-leading losses had exact beliefs and a full risk census. The search
chose positive immediate king risk because zero-risk alternatives fell outside
the existing value band. This is not solely belief exhaustion. The earlier
royal-priority override already failed its strength gate; an exact-support-only
alternative remains a distinct, untested design, not a selected repair.

The separate persistent-history diagnostic completed 252 targets but supplied
only 177 forecasts (70.2%). Its cumulative likelihood improved log loss just
0.29% over one-step weighting, below the 5% gate; three 4096-world updates hit
one-second deadlines. Independent chronological/private-input audit passed;
there is no playing integration. The frozen learned move predictor also failed
its amended Linux CPU speed gate: 256-view batches at 164 and 140 ms p95 versus
50 ms required. Prediction gains remain evidence, not game strength.
[Prior-model results](private-move-prior-2026-11-11.md).

Live status verified both remote workers terminal and absent. AGENTS.md now
makes parallel games and broad available CPU/GPU capacity the standing policy;
old idle-host thresholds no longer block new throughput studies. Automations,
defaults and arena packages remain unchanged. Do not restart completed cohorts.

## November 11, 18:08 UTC: parallel Sketch5 research authorized

The user explicitly replaced the serial-only policy with throughput-oriented
parallel games and broad use of Sketch5 CPUs/GPUs. [AGENTS.md](../AGENTS.md) and
the [development guide](development.md) now make this the standing rule. The old
four-lane limit, pilot-only GPU permission and mandatory parallel timing
calibration are superseded. Record concurrency, resource usage, clocks, work and
failures; exact arena hardware parity is not a prerequisite. Host-load thresholds
must not indefinitely block new throughput studies.

This is a policy change, not a new job launch. Existing serial runners retain
their recorded behavior until amended. The 38 completed Linux issue-cohort games
remain preserved; prepare a parallel execution amendment for only the 34 unplayed
games. Keep resource segments identifiable and preserve source ownership and
artifact hashes. No bot default, arena submission or automation changed.

The separate persistent-history V1 synthetic test failed because its new kernel
used actual king capture as the ending rule. V2 correctly matches the qualified
referee's **King capturable** ending and passed its synthetic checks. This was a
mistake in the new kernel and our initial interpretation, not a newly established
bug in the old native filter. Six fresh unchanged-bot diagnostic games subsequently
completed with a passed collection gate and 248 target observations. Their
independent review and persistent-history forecasting test remain pending;
these are not playing-strength results.

## November 11, 17:43 UTC: likelihood weighting rarely changed actual search

All 364prepared Misty searches completed cleanly, and an independent audit passed.
The one-step untrained observation advisory changed moves in both sampling
replicates at only **1/91 positions**, below the required 10. It failed its
mechanism gate; no live integration or games follow. Only 9/182 individual
comparisons changed actions. Post-choice audits found no immediate king exposure
in either arm and no demonstrated tactical benefit.
[Evidence and next hypothesis](private-move-prior-2026-11-11.md).

A cumulative history-likelihood alternative is recorded as design only. It needs
fresh validation; it is not a rerun or threshold change. Sketch5 at 17:41 UTC had
load 417.72 on 256 logical CPUs and no live registered jobs. The existing Linux
cohort remains **A 3/13, B 6/13, A+B 5.5/12**, zero forfeits; its remaining 34 games
and the neural CPU timing study remain pending. Automations stay paused.


## November 11, 17:25 UTC: observation mixture diagnostic passed; no playing change

A separate **untrained** three-expert observation model completed all 197 private
queries (189 targets, eight censored). All delivered observations were represented;
independent mass/score/update audits passed. Its average log loss improved 6.55%
over uniform states, while the fixed native heuristic improved 8.65%. Forecast
plus update cost was 0.8566 seconds at p95. This is a six-game, three-group
fixed-work diagnostic, not evidence of stronger play.

Conditional-board weights usually changed little: median total variation from
uniform was 0.03668. The largest prediction gains mostly anticipated captures
without distinguishing remaining boards. Actual search impact needs testing
before live integration. Separately, the unchanged neural model's Mac portability
check failed the preregistered 1e-6 probability tolerance in one seed (1.1921e-6);
no dependent neural timing or forecast test launched. Both attempts are preserved.
[Full results and limitations](private-move-prior-2026-11-11.md).

Sketch5 remains reachable but overloaded (17:24 UTC load 432.94); no registered
jobs are live. The Linux Misty cohort remains at 38 completed games: A 3/13,
B 6/13, A+B 5.5/12, zero forfeits. The 34 unplayed games and Linux model timing
stay pending under their original protocols. Automations remain paused.


## November 11, 16:57 UTC: fresh collection completed; private export independently verified

The initial six-game diagnostic collection was clean but failed per-style
coverage because weak opponents lost before many scheduled samples. It remains
preserved. A separately registered cadence repair recorded every decision from
move one, with fresh seeds and the same bots/budgets/thresholds. Six new games
completed with zero forfeits or Misty emergencies: 197 belief snapshots and
189 next-observation targets, covering search, uniform and capture-first play.
All six parity processes and the independent private-export audit passed.

Postgame inspection found the real piece arrangement missing in 39 samples.
Thirty-eight sampled only part of the belief; one included the entire remaining
four-world belief after earlier caps/dropped continuations. Its terminal
position was also already lost on the true board, so that example does not
establish causation. No learned model controlled moves or received these targets.
[Detailed evidence and limits](private-move-prior-2026-11-11.md).

Sketch5 still failed timing admission at 16:57 UTC (load 430.4, CPU pressure
25.77%, full memory pressure 2.01%). The staged CPU latency test and the
34-game Linux continuation remain undispatched.

## November 11: observation forecast and adaptive-prior components qualified synthetically

The new private observation forecaster passed its synthetic contracts. It
propagates each model's action probabilities through the same hypothetical
worlds, preserves transposed paths, and reports missing support explicitly.
The initial 19 checks passed; final review then found a missing deadline check
after mass aggregation. A separately versioned publication guard reproduced
and corrected that gap, passed all 22 checks, and preserved normal-output parity.
No trained model or historical transcript was used in these tests.

A separate observation-updated mixture now has eleven passed contracts over
640 synthetic rounds. It adjusts trust among uniform states, uniform actions,
the native heuristic and one frozen learned prior from our later observations.
Its prediction loss matched the exact whole-sequence mixture identity at every
step; stale/duplicate/invalid updates and missing support were handled explicitly.
This bounds loss against a fixed forecasting expert, not gameplay loss, and
does not repair a missing true board or establish better decisions.

The Linux job status at 16:24 UTC showed no live registered workers. Sketch5 load
was 507.5 and CPU pressure 32.8%, so neither the 34 remaining issue-cohort games
nor the staged CPU latency check launched. Prior scores and the learned model's
audited held-out prediction gains are unchanged. Next: qualify fixed-checkpoint
CPU latency when the host permits, then preregister prospective observation
forecasting and measure the full component before any playing-bot integration.
[Implementation, evidence and limits](private-move-prior-2026-11-11.md).

## November 11, 16:22 UTC: CPU latency check prepared; host still overloaded

The frozen learned priors now have a registered 256-view CPU latency check:
four validation-only batches, four warmups and 40 measured batches per seed,
both required to achieve p95 <= 50 ms. It includes private encoding, packing,
CPU inference and probability validation; it does not claim to include candidate
board enumeration. Local input/evidence contracts passed, including six invalid
case rejections and rejection of a slow second seed. No model inference ran in
those contracts. [Plan and scope](private-move-prior-2026-11-11.md).

The latest Sketch5 sample at 16:16 UTC recorded load 442.9 and CPU pressure
29.76%, above the existing admission limits. No timed latency or remaining
strength games were launched into those conditions. The learned model is still
an offline component; the independently audited prediction gains are unchanged.
The next transfer question is whether its move probabilities improve complete
next-observation forecasts without disguising missing belief support.

## November 11, 16:12 UTC: both learned move priors pass prediction audit

Both fixed seeds passed the preregistered held-out prediction gate on 60 games
and 5,321 decisions: **14.84% and 14.80% lower log loss than the native prior**,
and 23.06% and 23.02% lower than uniform. Both paired group-bootstrap intervals
exclude zero improvement. Quiet moves, captures, both splits and all required
subsets passed. Exact move accuracy remains about 29.4%, so this is evidence for
soft weighting rather than confident board pruning. It is not playing strength.

The original fitting job failed its final audit watchdog after successful
training and held-out inference. Its reader repeatedly decompressed complete
arrays per decision. A separately registered cached reader preserved the same
metrics, checkpoints, predictions and 180-second limit; it completed the audit
in 8.06 seconds and rejected all five corruption controls. Keep the original
failed job and the successful separate audit distinct. Neither fitting nor
held-out inference was repeated. Next gates are CPU latency and observation
forecasting on untouched private histories before any Misty integration.
See [results and evidence](private-move-prior-2026-11-11.md).

The Mac threat sampler remains rejected at 8.5/24. The Linux issue cohort remains
at 38 completed games, with its continuation awaiting qualified host conditions.
No defaults, arena package or frozen checkpoints changed.

## November 11, 16:05 UTC: sampler rejected; historical move-prior fit completed

The Mac threat-stratified sampler completed **8.5/24** (5W/7D/12L), with zero
forfeits. An independent audit passed all 2,201 decisions and 197 pins. Ten
candidate emergency decisions occurred in two losses; the other ten losses
ended with search still active and positive king risk recorded. Only one of
those terminal decisions had a zero-risk alternative, outside the existing
0.2 value band. One private example has 47 fully enumerated worlds and a pawn
promotion valued above a zero-risk queen block. This separates belief failure
from value/risk tradeoffs; it does not prove a stricter override would be better.
The earlier surrogate risk-MSE gain did not produce stronger play. No sampler
confirmation or Linux games follow. [Results and replay evidence](misty-threat-strata-2026-11-11.md).

The private move-prior pipeline passed Linux synthetic fitting/reload tests and
a separate scorer that rejected five corrupted evidence sets. Its first Mac
historical export then exposed a real adapter bug: visible-only FEN construction
removed hidden pawn blockers and produced phantom legal pushes. V1 stopped
before its first game export and before model fitting. V2 preserves the explicit
private mask and legal moves while retaining the native scoring formula.
Six blocked-pawn parity cases and all 184 historical games/17,238 decisions
passed, along with an independent split/array audit. The failure remains intact.

A separately registered Linux study started at 16:00:31 UTC. It rebuilt and
audited the same private corpus on Linux. Both fixed training seeds have now
completed ten epochs; held-out evaluation is active, with no score or validity
pass yet. No search runs during fitting, and the learned model is not a playing
checkpoint. It must improve both uniform and fixed-native baselines, including
quiet/capture and held-out family subsets, before separately testing latency
and observation prediction. [Protocol and evidence](private-move-prior-2026-11-11.md).

The frozen Linux issue screens remain at 38 games: growth **3/13**, refresh
**6/13**, combination **5.5/12**. Their qualified 34-game continuation has not
launched. Sketch5's load was 374.9 at 15:53 UTC, above the registered 192 limit.
The one-thread learned-model job is fixed-work training under the source/compute
locks; it does not relax timed-game admission or justify pooling Mac/Linux scores.
All defaults, frozen checkpoints and arena submissions remain unchanged.

## November 11, 15:35 UTC: Linux admission stop reviewed; continuation ready

The Linux issue cohort stopped at 15:18 UTC **before game 39 launched**: its
bounded host-readiness wait expired. All 38 completed games are preserved:
controlled growth **3/13** (3W/10L), tactical leaf refresh **6/13** (4W/4D/5L),
and their combination **5.5/12** (4W/3D/5L). Zero game forfeits; this was an
infrastructure admission stop. A fresh independent reader passed all **3,699
decisions**, including 56 candidate and three parent emergency decisions.
These are partial screens; no selection or promotion is justified.

A separately versioned continuation runs only the 34 original unplayed games.
It preserves the original binaries, match plans, clocks, seeds, order, load
thresholds, cumulative host-wait allowance and absolute 22:57:54 UTC deadline.
The first no-game preflight failed because its upload manifest omitted an audit
module; preserve that failure. V2 added that dependency and passed twelve
rejection contracts, source/artifact validation and the full inherited-game audit.
**Games have not resumed.** At 15:34 UTC Sketch5 load was 313.3 versus the registered
192 limit, with CPU pressure also above its limit. Do not launch a known-failing
admission loop, relax the thresholds, reroll seeds or overwrite the first output.
See [the continuation record](misty-issue-cohort-preparation-2026-11-11.md).

An all-game descriptive guard review found optional guard incompletion on
368/549 (67.0%) growth search decisions and 376/586 (64.2%) combined decisions,
versus 181/569 (31.8%) and 153/591 (25.9%) for their parent opponents. The refresh
arm was closer: 156/662 (23.6%) versus 145/681 (21.3%). Successive overrides occurred
on only six candidate decisions; three preceded material losses, including one
eventual win. These observations motivate studying the search/commit allocation
and guard interactions, but do not identify a causal fix or justify blanket
material vetoes. [Private examples and limits](misty-issue-cohort-live-review-2026-11-11.md).

The separate Mac sampler screen was **6/19** (3W/6D/10L) at 15:34 UTC, with zero
failures. Its maximum possible score is 11/24, so it cannot advance; finish its
registered screen without changing the bot. Both private move-prior qualification
jobs remain queued behind it. No historical fitting or learned test predictions
have occurred. Mac/Linux evidence, frozen checkpoints and arena submissions stay
separate and unchanged.

## November 11, 15:09 UTC: learned component implemented; qualification queued

The running Linux Misty issue cohort was process-verified at 15:03 UTC. Its
latest fetched ledger has **37/72** completed games: controlled growth **3/13**,
tactical leaf refresh **6/12**, and their combination **5.5/12**, with zero
forfeits or failed attempts. Growth alone can no longer reach 15/24 even if it
wins every remaining game; all registered comparisons continue unchanged.
The independent aggregate review still covers 30 games, so the newer seven
have only the worker's individual audits so far.

The separate Mac threat-stratified sampler is **4.5/12** (2W/5D/5L), with zero
failures. This remains a partial score; do not pool it with the Linux cohort.
Its supervisor and runner were verified alive at 15:09 UTC.

The private opponent-move predictor now has an isolated encoder, small neural
action model, native reference prior, private export/referee audit, grouped
scorer, trainer and validation-only checkpoint selector. An immutable inventory
contains **184 completed Linux games, 17,238 decisions and 92 connected groups**.
Both colors, both roles, shared seeds and duplicate move transcripts remain
together. Splits are 104 training games, 20 validation, 20 grouped test, and
40 from a wholly held-out experiment family. Outcomes did not select games.
One metadata-only inventory attempt rejected the historical label “Move limit
reached”; that failure is preserved. The corrected inventory excludes those
artificially shortened games under the already-declared eligibility rule.

Two registered Mac checks are **queued, not passed**, behind the active screen:

- `local-private-move-prior-qualification-2026-11-11-v1`: privacy/legality
  contracts, all eligible private exports and an independent array/split audit.
- `local-private-move-prior-fit-contracts-2026-11-11-v1`: synthetic tests of
  equal-game weighting, grouped uncertainty, quiet-move regression rejection,
  held-out isolation and checkpoint selection.

There has been **no historical model fitting or learned test prediction**.
The training and scoring code has only received static syntax inspection so
far. A later, separately registered Linux fitting protocol must pass these
checks and runtime qualification first. Both fixed seeds must finish before
test evaluation; neither can be hidden by selecting the better seed. CPU
latency and independent prediction review remain additional gates before any
Misty integration. The live bots, frozen protocols and arena package are unchanged.

## November 11, 14:44 UTC: Misty remains the main track

Sketch5 was process-verified at 14:36 UTC with **A 2/11, B 6/12,
A+B 5.5/11**, all partial and without forfeits. The independent aggregate audit
still covers 30 of the 34 fetched games. The separate local threat-stratified
sampler screen has **2/5** points (1W/2D/2L), zero failures, and its recorded
supervisor/runner were verified alive. Both protocols continue unchanged.

A passive 40-game scan found one bare-king draw: the parent shuffled a rook
while keeping a nonempty retained belief, and all final guards kept its search
actions. That separates a search/endgame issue from belief exhaustion, without
proving that a different move would force a win.
[Evidence and limitations](misty-issue-cohort-live-review-2026-11-11.md).

A separate **design-only** private-move predictor would learn a small component
for Misty instead of restarting the unsuccessful end-to-end RL screen. The
proposed offline gate requires held-out gains on quiet moves as well as captures,
because the old fixed prior's aggregate gain hid a quiet-move regression.
The data manifest, implementation and executable protocol are not yet ready;
no training or integration has launched. This is a memoryless current-private-view
approximation, not a faithful posterior or an opponent recurrent policy.
Design: `benchmarks/plans/sketch5-private-move-prior-design-2026-11-11-v1.json`.
Current source/compute ownership, checkpoints, defaults and arena package remain
unchanged. No result yet establishes top-five strength.

## November 11, 14:28 UTC: sampler safety passed; 24-game screen started

The threat-stratified sampler completed its eight Mac safety games at **3/8**
points with zero forfeits. All ten games including startup and all 850 decisions
passed independent review; 284 sampler activations completed, maximum 4.066 ms.
This is an engineering pass, not evidence of superior strength. The unchanged
candidate has now started its separately registered, fresh 24-game 180+2 screen.
[Protocol, gates and replay findings](misty-threat-strata-2026-11-11.md).

Replay inspection separates material losses from errors: one queen exchange was
balanced, and another queen sacrifice actually won by exposing the enemy king.
A later rook sacrifice selected by the final king guard remains a useful
evaluation/guard-interaction case; no alternative-policy win is established.

Sketch5 was process-verified running at 14:22 UTC with **A 1/10, B 5.5/10,
A+B 5.5/11**, zero forfeits. The independent audit now covers the first 30 games;
the newest 31st game's additional review remains pending. All three Linux
screens continue unchanged. Mac and Linux evidence remain separate; no default
or arena submission changed.

## November 11, 14:13 UTC: sampler wire safety and 30 closed Linux games

The new threat-stratified sampler passed both startup games and six of eight
full Mac safety games so far, with no forfeits. The four short-clock games
scored 2/4; the first two normal-clock games were losses. One short-clock loss
included twelve temporary emergency decisions, so this sampler is not a belief
recovery feature. It remains default-off. A separate fresh 24-game Mac screen
is prepared as a draft and cannot launch before the full safety gate and
independent terminal review pass. These local results are not pooled with Linux.
[Sampler protocols and evidence](misty-threat-strata-2026-11-11.md).

Sketch5 was process-verified running at 14:10 UTC. Its partial scores are
**A 1/10, B 5.5/10, A+B 5/10**, with zero forfeits and 55 candidate emergency
decisions. The last completed independent audit still covers 25 games; the
next review is queued behind the local compute lock. No screen is complete or
candidate selected. Three newly inspected replays and a 28-game budget analysis
are recorded in the [live review](misty-issue-cohort-live-review-2026-11-11.md).
The larger-search arms spend nearly their full turn budgets and leave more
optional commit scans unfinished; differing trajectories prevent a causal claim.

## November 11: threat-stratified roots qualified locally; 25 games audited

A new default-off sampler preserves 32 equally weighted search roots while
stratifying a uniform proposal by private king-danger patterns. On twelve
development histories, all 768 samples completed, mean risk-MSE fell 59.85%, and
maximum elapsed time was 1.889 ms. Rare-threat misses were not uniformly reduced.
The separate real-controller study and independent review passed 22 stages,
default-off/opening parity, current-root integrity, completed-policy retention
and same-pool timeout fallback. This is a local surrogate/engineering result,
not a game-strength claim; no Linux deployment or games yet.
[Protocol and evidence](misty-threat-strata-2026-11-11.md).

Sketch5 was process-verified running at 13:37 UTC. All 25 closed games and 2,261 decisions
passed audit: **A 1/8, B 5/9, A+B 3.5/8**, zero forfeits, 55 candidate emergencies and
none for the parent. New analysis distinguishes an all-search material loss
from an even-material repetition; the refresh also omitted an eventual queen
capture from its four selected actions. Continue all frozen screens unchanged.
[Game review](misty-issue-cohort-live-review-2026-11-11.md).

## November 11: controller draw qualification, failed prefill, and 23 audited games

The passive certified-repetition controller passed sixteen stages, real
Stockfish private-prefix comparisons, default-off parity, interruption retention
and independent audit. It is an opt-in local checkpoint with no games or Linux
qualification. A separate targeted reply-expansion gate failed. Subsequent
unmodified traces and an independent information-set audit showed why its
required zero action value was unjustified: twelve hidden own moves share one
opponent response policy, and the draw branch had zero root probability.
Preserve the failure; do not clamp values or claim a win improvement.
[Details and evidence](misty-certified-repetition-controller-2026-11-11.md).

The last process-verified Sketch5 fetch (13:15 UTC) has **A 1/7, B 4.5/8,
A+B 3.5/8** points. All 23 closed games and 2,021 decisions passed audit, with
zero forfeits, 55 candidate emergencies and none for the parent. New private
analysis includes a temporary-belief-backlog material collapse and a king
capture retained despite 84/784 guard worlds showing immediate danger.
[Game review](misty-issue-cohort-live-review-2026-11-11.md).

Continue all frozen screens unchanged. The separate Linux observation-order
qualification remains prepared until remote source/compute ownership releases.
No default, arena upload or push occurred. RL checkpoints remain preserved;
current evidence continues to favor investigating Misty rather than scaling
the failed RL generalization pilot without a new hypothesis.

## November 11, 12:59 UTC: draw integration qualified; nineteen games audited

The new native draw mechanism now preserves certified repetition as a zero
terminal through expansion, evaluation and regret seeding. V1 exposed a new
integration defect that reopened draw nodes; its failure is preserved. A fresh
V2 fixed that defect and passed native default-off parity, both-color payoff
oracles, 13 transactional rejection cases and the recorded private-history
expansion check. Full-controller lifecycle and Linux qualification are still
required; there are no new games or default changes from this patch.
[Evidence](misty-certified-repetition-native-2026-11-11.md).

The frozen Sketch5 cohort remains running at **A 1/7, B 3.5/6, A+B 2.5/6**.
All 19 closed games and 1,707 decisions passed independent audit; zero forfeits,
40 candidate emergency decisions and none for the parent. New losses include
a queen exchange lost before any emergency and a later visible rook capture
allowed during temporary belief backlog. Complete all eligible screens before
selection. [Game analysis](misty-issue-cohort-live-review-2026-11-11.md).

## November 11, 12:42 UTC: indexed repetition gate passed; seventeen games audited

The indexed private-history repetition algorithm completed all **87/87**
applicable queries, with maximum elapsed time **0.774 ms** under the unchanged
50 ms cap. It found the declared opponent-forced draw with zero false draw
certificates. Inverse legal-move tests, 98 exhaustive reply comparisons, terminal
boundary/cancellation checks and the independent 67-pin review passed. This is
development feasibility, not a strength result; opt-in search integration is
still pending. [Evidence](misty-indexed-repetition-2026-11-11.md).

The live frozen Linux cohort is at **A1/6, B3.5/6, A+B2.5/5** points. All 17
closed games and 1,511 decisions passed their audit, with zero forfeits and
33 candidate emergency moves. New loss inspection includes a hidden-knight
queen capture after an incomplete material scan, followed by a bishop placed
under a visible bishop's attack despite a completed scan. Nonempty belief alone
does not prevent these losses. [Game review](misty-issue-cohort-live-review-2026-11-11.md).

The 72-game cohort continues unchanged; no selection, upload or default change.

## November 11, 12:29 UTC: fifteen games audited; pruning and repetition diagnostics

The process-verified Sketch5 cohort remains running with **A1/5, B2.5/5,
A+B2.5/5** points. All 15 closed games and 1,344 decisions passed the independent
audit: zero forfeits, 33 candidate emergency decisions, none for the parent.
Scores are partial; all three unchanged 24-game screens must finish before
selection. [Private-history analysis](misty-issue-cohort-live-review-2026-11-11.md).

The new shared opponent-move budget bound passed its finite correctness checks
but rejected only 38 of 485 roots that survived independent-piece reachability
(7.84%, below the registered 10%). No native implementation or games follow
this failed diagnostic. [Full negative result](misty-shared-move-budget-2026-11-11.md).

A B draw exposed a separate mechanism: the bot repeated while seven material
points ahead, with exact singleton beliefs and unchanged commit guards. The
new passive reply-bound prototype found the known opponent-forced repetition
using private history. All 88 published terminal certificates matched the
post-prediction audit, but only 46/74 applicable queries completed in 50 ms,
so its gate failed. General 50-move boundary handling is also absent from this
prototype. It remains unintegrated; a history-indexed implementation would need
a new qualification. [Evidence and limits](misty-repetition-reply-2026-11-11.md).

The separately prepared Linux exact-filter qualification remains undispatched
until the current worker releases source/compute ownership. RL checkpoints
remain preserved after their generalization failure; no release/default changed.

## November 11, 12:02 UTC: eleven live results; nine independently audited

The process-verified Linux cohort has A at **1/4**, B at **1/3**, and A+B at
**2.5/4**. All scores are partial; no candidate is selected. The latest fetched
independent audit covers nine games and 739 decisions, with zero forfeits,
33 candidate emergency decisions and none for the parent. The two newer live
results have not yet been fetched into that audit.

A newly reviewed loss occurred with a nonempty belief: the final recapture
exposed the king in 111/1,000 guard samples, but its higher estimated value kept
the move selected. This distinguishes risk/value calibration from outright
belief exhaustion. Across six audited B/A+B games, 99 of 244 published refreshes
included the final selected move. That coverage count is descriptive, not proof
of a defect or improvement. [Private-history analysis](misty-issue-cohort-live-review-2026-11-11.md).

The separate Linux exact-filter qualification now archives generated source and
has an independent reviewer with 17 passed corruption checks. Its 83 pins were
reverified. It remains prepared and undispatched while the current worker owns
remote source/compute; no current bot, gate or clock was changed.
[Prepared qualification](misty-observation-order-2026-11-11.md).

## November 11, 11:46 UTC: direct cold replay fails its development gate

Rebuilding directly from the initial position and the complete available private
history produced no current board in either of two selected finished-empty
cases, even at the eight-second diagnostic ceiling. Both remained unfinished
and had truncated their new frontier. The small Fog-rule/EP oracle tests and
independent completion audit passed; the two-second usefulness gate failed.
No recovery integration or games follow. The first version's timing-harness
failure is preserved separately. [Details and limits](misty-cold-replay-2026-11-11.md).

## November 11, 11:38 UTC: seven Misty games audited; partial-pruning gate failed

The unchanged Linux cohort has A at 1/2 points, B at 1/3, and A+B at 1/2.
These are partial scores, not selection evidence. All seven closed games and
584 decisions passed their independent audit, with zero forfeits. Candidate
emergencies total 33; the parent has none. Loss analysis distinguishes a
finished-empty retained belief, temporary absence of current boards despite
queued work, and a hidden queen/rook trap with search still functioning.
[Replay evidence](misty-issue-cohort-live-review-2026-11-11.md).

A separate local partial-pruning calculation passed analytic/native equality
and its independent audit but failed usefulness: median counted node-visit
reduction was 6.40%, with 0/8 contexts meeting the declared 25% threshold.
No native backend or games follow this variant. Counts are not measured speed.
[Full negative result](misty-partial-refinement-2026-11-11.md).

The small, separately registered cold-replay development diagnostic is testing
direct initial-position replay on two known finished-empty private prefixes.
This revisits the allocation of the earlier failed checkpoint approach, with
one fresh seed per case and no modifications to the running strength cohort.
The independent Linux exact-filter qualification remains prepared but undispatched
while the 72-game worker owns the source/compute locks.

## November 11, 11:12 UTC: first two Misty games audited; Linux filter qualification prepared

The expansion and tactical-refresh candidates each won their first white game.
These are **1/24 completed per arm**, with A+B still playing its first game;
no selection is permitted. The independent closed-game audit passed all 176
decisions with zero fallbacks or forfeits. Both games ended in queen-supported
king traps with the parent still searching, so these wins do not demonstrate
belief recovery. [Private-history review](misty-issue-cohort-live-review-2026-11-11.md).

A separate Linux port of the exact belief-filter ordering is prepared, with
fresh seeds, unchanged gates and no automatic games. Source-only patch and gate
checks passed; no build or remote dispatch has occurred. The 72-game worker
retains its frozen inputs and exclusive remote source/compute ownership.
[Filter qualification](misty-observation-order-2026-11-11.md).

## November 11, 10:58 UTC: league gate failed; Misty strength cohort dispatched

The complete 1,024-game RL diagnostic passed its evidence audit but failed the
generalization gate. League models scored 69.5/128 and 77/128 against their
current-only controls; one family's capture-greedy score fell from 56/64 to
41/64. Checkpoints remain archived, with no promotion or automatic RL screen.
[Full result and loss evidence](selfplay-cpu-league-result-2026-11-11.md).

The separate Misty A/B/AB cohort is registered and dispatched on Sketch5 as
`sketch5-misty-issue-cohort-2026-11-11-v1`: 24 games each for controlled growth,
tactical leaf refresh and their combination, against the unchanged frozen
Linux parent. Fresh balanced-color seeds begin at 82810001. All prior safety
checks were reverified; 282 pinned files were transferred after remote jobs
finished. This cohort uses the original qualified binaries and excludes the
new native efficiency patch. Complete all three screens before selecting.

## November 11, 10:54 UTC: controller speed gain survives; RL evaluation launched

The exact belief-filter ordering passed the full controller diagnostic and its
independent audit:34 processes, unchanged fixed-work policies, valid deadlines
and cancellations, and 1.0703× geometric belief-work rate on the four eligible
timed pairs. Current-world availability was unchanged and no timed probe used
emergency. This is a modest throughput result, not a strength result. No
release/default changed; separate Linux validation remains.

All four CPU training arms passed their completion audits:2,004,775 learner
decisions across 88,320 training games. The unchanged 1,024-game held-out evaluation
was launched on Sketch5 with fresh host admission, 4 logical CPUs, 8 GiB address
space and no GPU. Its result precedes the separately prepared Misty issue
cohort. [Filter study](misty-observation-order-2026-11-11.md).

## November 11, 10:51 UTC: exact belief-filter ordering passes native gate

Reordering the existing compatibility checks improved native belief work by
1.1354× across four development prefixes, with unchanged support and queue
statistics. All 276 structural cases and 2,924 interrupted boundaries passed;
the independent provenance/timing review passed. A separate full-controller
and deadline diagnostic is running locally. This is not yet full-turn or
playing-strength evidence. [Details](misty-observation-order-2026-11-11.md).

## November 11, 10:25 UTC: arena logs confirm emergency material and king losses

The current arena v4 (local v5 diagnostic package) snapshot is 22nd at 1712.64,
with 258 wins, 65 draws and 365 losses across 688 active-version games. A bounded 22-game
public audit passed 4,154 private-observation/rule checks. Four own private
stderr tails then confirmed six emergency choices in the two sampled losses,
with zero current worlds and unfinished belief enumeration. One ignores a
visible rook attacking our king; two others precede losing a queen and rook.
The two sampled wins retain search in their available tails. This selected
sample is not a frequency estimate.

An isolated emergency-only royal-capture/certain-loss filter passed six
contracts, then failed its fresh 12-history usefulness gate: 107 recorded decisions,
eight emergencies and zero changes, versus two useful games required. No false
certificates or deadline violations; no games, integration or defaults changed.
The original visible-rook defect is real, but the narrow trigger did not cover
the held-out failures. [Detailed evidence](arena-current-belief-failures-2026-11-11.md).

Sketch5's unchanged fourth neural arm was process-verified live at 10:24 UTC,
optimizing batch 228. The first three remain complete and audited. The prepared
Misty A/B/AB screens remain separate and undispatched pending the registered
learning cohort's completion; the failed emergency filter will not be added.

## November 11, 10:03 UTC: native speedup does not transfer to full search

The eight-history controller study completed and its independent audit passed.
Native-pass speedup was only **1.044×**, below the registered 1.15× threshold;
median total-turn speedup was **0.999×**. All eight timed comparisons chose the
same moves and completed the same iterations and nodes. Exact fixed-work,
default-off and cancellation checks passed. The usefulness gate failed, so this
version receives no games or integration into a release. The earlier 1.70×
synthetic result remains valid for those synthetic cases only.
[Full results](misty-cfr-workspace-2026-11-11.md).

The fourth unchanged CPU learning arm remains process-verified live on Sketch5;
the other three have passed terminal audits. In parallel, the next prepared
Misty comparison revisits the already safety-qualified controlled-growth and
tactical-refresh variants, separately and combined. Their small safety scores
were weak and are not selection evidence. Complete 24-game screens still need
fresh registration and idle remote ownership before launch. No defaults, arena
submission or automation changed.

## November 11, 09:52 UTC: exact Misty solver optimization advances to controller checks

An isolated allocation reduction passed native correctness and its preregistered
throughput gate: approximately **1.70×** geometric speedup over four synthetic
tree cases, with identical regret, policy and expansion statistics. The separate
terminal review passed. This is a Mac native microbenchmark, not a full-search
or playing-strength result. A new eight-private-history controller/deadline study
has been dispatched under the local compute lock; no games or default changes.
[Implementation, results and next checks](misty-cfr-workspace-2026-11-11.md).

Sketch5's third CPU training arm completed 500,793 learner decisions, 22,400 games
and 350 updates. Its full completion audit passed. The fourth stage's first
dispatch used the wrong lock mode and failed before stage creation, model import
or any seed consumption. The failed job remains archived. A separately recorded
dispatch correction uses a new job ID and the required parent-owned compute lock;
the process was verified running. No source, learning protocol, seed, model or
completed evidence changed. All four final models remain required before the
registered 1,024-game evaluation; training counts are not strength scores.

## November 11, 09:29 UTC: neural historical screen fails at 0/24

The complete certified-neural versus frozen Mac Misty screen finished **0/24**.
Both sides had zero forfeits. The independent review verified all 402 inputs,
reproduced all 498 neural decisions and passed both players' clocks, protocol,
source and process-isolation audits. Misty made 485 search decisions and one
book move, with no fallback. The candidate cannot advance. Its separately
preserved V1 loss/log-truncation stop is not pooled into the fresh screen.

All 24 terminal attackers were hidden at the actor's decision; none was covered
by the exact current-view certificate. The actor lost its queen in 15 games.
Two final positions had no safe legal action even on the actual board, so the
mistake necessarily predated the last choice. Earlier neural/rules-opponent
gains did not transfer to this historical search opponent.
[Full result and private evidence](selfplay-historical-screen-2026-11-11.md).

Near-term improvement work returns to Misty. An isolated CFR workspace overlay
is prepared but uncompiled: it targets repeated temporary allocations while
retaining full regret and expansion bookkeeping. Exact-statistics and throughput
gates must be registered and passed before integration. The unchanged four-arm
Sketch5 learning cohort still finishes; the third arm is live and audited through
412,063 decisions, with a later live snapshot at batch 342. No new RL scale-up,
default promotion or automatic old-checkpoint Linux screen is authorized by this
failed result. Both automations remain paused.

## November 11, 09:13 UTC: qualified neural adapter reaches the historical-bot test

The exact private tactical filter passed eight full Mac protocol games, scoring
7/8 against rules opponents with zero failures. An independent reconstruction
reproduced all 133 moves; the maximum charged time was 1.871 ms. These are safety
and deployment checks, not evidence of strength against Misty.

The first historical comparison stopped after one preserved neural loss because
the referee retained only the last 16 KiB of diagnostics. A separate reconstruction
reproduced all 47 neural moves and audited all 46 Misty search decisions, but did
not recover the missing original telemetry. A local capture-only repair passed
exact-retention and unchanged-limit contracts. A fresh 24-game screen is now
running against the frozen November 6 Mac combined-correctness Misty checkpoint,
with unchanged bots, 180+2 clocks and 402 source/input pins. At this update the
neural bot has **0/6 points**, partial, with zero bot forfeits and clean new-game
audits. The first four losses implicate hidden threats and material exchanges;
the exact visible-threat filter has limited coverage of those problems.
[Study, retained failure and private examples](selfplay-historical-screen-2026-11-11.md).

Sketch5's unchanged third CPU training arm remains process-verified live. Its
latest fetched private-batch audit covers 297,689 decisions in 14,144 games and
221 updates. The first two arms remain fully audited; the fourth and the fixed
1,024-game comparison are still required. No additional RL scale-up or promotion
is justified by partial historical scores. Misty issue variants remain an active
alternative, and no default, arena submission or automation changed.

## November 11, 08:47 UTC: exact private tactical filter passes an exploratory pilot

A new default-off filter removes moves that can be certified to lose the king
from the current private observation, preserving the frozen neural actor's
relative preferences over the remaining moves. All 768 local diagnostic games
completed. It scored **143/256 (55.86%)** against its unfiltered control; paired
95% interval **49.41–62.30%** includes 50%. It also scored 102/128 against the
earlier warm model, 62/64 against uniform rules and 51/64 against capture-first
rules. The preregistered exploratory gate passed; this is not confirmation or
arena evidence. [Full report and concrete games](selfplay-certified-policy-2026-11-11.md).

Independent review reproduced both players' choices in the original batches,
verified all 22 pinned inputs and found zero false tactical certificates. An
initial singleton-replay mismatch was traced to floating-point batching at one
sampling boundary; the original failed audit is preserved. Private-view analysis
shows that the filter eliminates its targeted visible-threat mistakes while
remaining vulnerable to hidden attackers. No default or submission changed.

The separate 24-game Linux screen of the original unfiltered neural checkpoint
against frozen Fogitos v5 is registered with fresh seeds 81710001–81710012,
but has not been uploaded or launched. It waits for the existing cohort and
source/compute locks. Sketch5's third declared training arm is live; a fetched
partial audit covers 141,329 decisions, 6,528 games and 102 updates. The first
two arms are fully audited, with one further arm still required before the
1,024-game fixed-final evaluation. These are training counts, not strength.

## November 11, 08:20 UTC: sighting policy fails; two CPU training arms audited

The local direct-sighting PPO pilot completed all 768 diagnostic games. The
candidate scored **113/256 (44.14%)** against its matched control, below the
55% advancement rule; paired 95% interval 37.70–50.59%. Both trained beyond
100k decisions only to complete their final batches. The independent integrity
review passed, reproducing both players' evaluation choices from private
histories. The successful hidden-square prediction probe therefore has no
demonstrated playing-policy gain. Preserve both models without rerolls or more
training under that protocol. [Complete result and losses](selfplay-sighting-policy-2026-11-11.md).

Sketch5's second arm completed 500,945 learner decisions in 21,952 games and
343 updates, about 64 minutes. Its complete private-batch, checkpoint and process
review passed. The first two arms total 1,002,450 new decisions. After a fresh
resource check (load1 31.4, below the registered 192 ceiling), the third declared
arm, seed2-league, was dispatched with unchanged sources and resource limits.
These are training counts, not evaluated strength. All four fixed final models
are still required before the 1,024-game diagnostic comparison.

The user explicitly permits returning to Misty issue variants. Their existing
V3 safety run is complete and audited: tactical refresh scored 0.5/4 at normal
clock, combined growth plus refresh 1/4, with zero forfeits. Those small safety
samples are weak evidence and have no completed strength screen. Do not duplicate
their implementation or claim a gain from passing safety. The next priority is
a qualified neural-versus-historical-bot comparison and a mechanism-led review
of these retained search variants. Defaults and arena uploads remain unchanged.

## November 11, 07:33 UTC: explicit sighting predictor passes; matched PPO pilot running

On 1,536 fresh games, last-sighting contents and age reduced held-out test log
loss by 8.94% overall and 12.98% on recently hidden squares versus a matched
recurrent control. Both full prediction gates and the independent audit passed,
including 4.5 million reconstructed cache entries. Hidden fatal attackers remain
poorly predicted; no tactical override or search is deployed.
[Complete predictive result and losses](selfplay-sighting-belief-2026-11-11.md).

A separate local [direct-policy pilot](selfplay-sighting-policy-2026-11-11.md)
passed six integration contracts and started with a fixed 100k-decision budget
per arm and 768 fresh final-model diagnostic games. The control completed 100,277
decisions; the candidate is live. The unchanged Sketch5 opponent-pool arm is
also process-verified live. No partial score selects a policy, and these local
results will not be pooled with Linux or arena evidence.

## November 11, 07:04 UTC: private-history belief probe failed its gate

A separate recurrent hidden-square predictor and matched current-observation
control trained on 1,024 fresh games and evaluated 256 validation plus 256 test
games. History reduced test log loss 4.51%, below the required 5%, and only 0.72%
on recently hidden squares, below 2%. Both full gates failed. The independent
audit replayed all private behavior, 1,086,125 hidden-square targets and final
predictions with zero reproduction error. A recently seen queen in one loss was
assigned only 0.38% probability at its actual hidden attack square. No playing
policy or search was changed. The unchanged Sketch5 opponent-pool comparison
continues; this local prediction result is not a strength result.
[Protocol, complete result, limitations and next hypothesis](selfplay-belief-memory-2026-11-11.md).

## November 11, 06:46 UTC: first CPU arm completed and audited; opponent-pool arm live

The first current-only arm finished 501,505 learner decisions in 20,800 complete
games and 325 updates, about 70 minutes. The complete private-batch and terminal
checkpoint review passed with all 53 input pins and no recorded failures. After
fresh process/resource checks, the declared seed1-league arm started unchanged;
its preflight passed and initial snapshot has 256 games/5,051 decisions. Training
counts are not strength evidence; all four arms precede diagnostic evaluation.
[Study and terminal review](selfplay-cpu-training-2026-11-11.md).

## November 11, 06:34 UTC: danger head fails at visible tactics; actor remains stronger there

The failed head assigned under 10% danger to 2,230 of 2,477 test actions with
currently provable king danger. Its within-position ranking AUC fell from 0.780
to 0.632 when restricting comparisons to the same moving-piece type. In 83
recorded positions with a visible existing attack and a truth-safe escape, the
actual actor lost immediately six times; a hypothetical minimum-head-score choice
would lose twenty times. These are post-hoc recorded-state diagnostics, not new
games or policy interventions. They argue against deploying the head as an
override and do not prove the shared actor representation is incapable of tactics.
The main CPU cohort remains unchanged, verified live past 469k decisions in its
first arm; 275 closed updates/17,600 games/421,774 decisions passed incremental
audit. [Full diagnosis and limitations](selfplay-danger-learning-foundation-2026-11-11.md).

## November 11, 06:23 UTC: fresh neural danger-head probe fails prediction gate

Implemented a separate optional auxiliary learner with exact disabled-PPO parity
and no inference guard. Eleven mechanism contracts passed. A registered local
probe then fit only the unused head on 256 fresh games, with the actor frozen,
and evaluated 128 validation plus 128 test games. Test ranking AUC was 0.780,
but log-loss improved only 2.92% versus the required 10%; Brier improvement was
1.24% versus 2%. Both held-out splits failed the full gate. The independent
review replayed all 512 games/11,717 decisions and reproduced every cached
feature, label and prediction with unchanged source/model hashes. No playing
policy changed or full-game auxiliary treatment launched. The main Sketch5
opponent-pool study remains unchanged and live; its fetched first arm had
386,201/500,000 decisions at 06:22 UTC.
[Implementation, complete negative result and limits](selfplay-danger-learning-foundation-2026-11-11.md).

## November 11, 06:03 UTC: first CPU arm reaches 226k decisions; completion checks prepared

The current-only arm is process-verified live. Its 140 closed updates, 8,960
games, 226,119 learner decisions and all 53 source/input pins passed independent
audit. Two scheduled checkpoint files were fetched and verified; neither is
selected for evaluation. The larger opponent-pool comparison is still partial,
with no new strength score. A local passive completion reviewer passed seven
fault-injection tests and will check terminal process, full batch and checkpoint
evidence before the next declared stage starts. The active learner and protocol
remain unchanged. [Study and completion procedure](selfplay-cpu-training-2026-11-11.md).

## November 11: auxiliary danger targets validated; live learner unchanged

A separate local passive probe validated 191,920 simulator-only action labels
across all 384 archived games/6,730 private decisions. It found 7,727 immediate
loss labels and 1,287 decisions with both losing and non-losing alternatives
in referee truth. All labels matched the course outcome rule, private legal
action sets matched, and eight primitive contracts passed. Generation cost was
0.82s total locally; this is not Sketch5 training overhead or a strength result.
No learned head, actor interface, current training run, or submission changed.
The first 86 CPU-cohort updates/5,504 games/132,753 decisions passed independent
audit. [Implementation, literature and limits](selfplay-danger-learning-foundation-2026-11-11.md).

## November 11: neural loss analysis separates visible tactics from hidden threats

A passive review of all 384 completed control-check games found 15/41 losses
against the earlier neural checkpoint with fatal danger certified by the current
private view, 12/41 involving previously seen hidden attackers (five last seen
one ply earlier), and 14/41 involving never-observed attackers. Against capture
rules, the continued policy lost 12 games: one currently certified threat, four
previously seen hidden threats and seven never-observed attackers. Piece lineage
uses referee truth only afterward; these are descriptive labels, not evidence
that memory alone would save the games. The live opponent-pool cohort remains
unchanged. Its first 31 closed updates/1,984 games/41,442 private decisions passed
independent review. [Full neural loss analysis](selfplay-hidden-losses-2026-11-11.md).

## November 11, 05:30 UTC: CPU self-play training is feasible; larger comparison dispatched

The unchanged recurrent PPO learner passed a separately registered CPU probe:
512 complete games, 10,270 private decisions, eight updates, 20 tests and an
independent audit. Rates were 108–131 learner decisions/sec with about 645 MB
peak parent RSS. This establishes short-run CPU feasibility, not playing strength.
A fresh four-arm, two-million-decision CPU opponent-pool comparison is dispatched
for its first stage. It supersedes unexecuted GPU V3 explicitly and preserves
failed V2; no partial model is resumed. All four final models are required before
1,024 fresh diagnostic evaluation games. GPU devices remain occupied by other
work. [Protocol, resource limits and evidence](selfplay-cpu-training-2026-11-11.md).

## November 11, 05:07 UTC: historical screen stopped at resource admission, zero games

The corrected frozen-release screen V2 verified its inputs, package and runtime,
then exhausted its bounded host-readiness wait before the first game. Load1
was 438 and CPU pressure 49% at the last admission sample; assigned logical CPUs
were only about 1–3% idle. It exited with all evidence preserved and zero games
or bot invocations. The passive review passed, but the study did not run and
has no score. Never resume or duplicate V1/V2. Wait for actual availability
before registering a fresh screen. The earlier 384-game diagnostic and eight-game
qualification remain complete and valid. [Admission review](../results/selfplay-frozen-release-screen-v2-admission-review-2026-11-11.json).

## November 11, 04:44 UTC: fresh neural diagnostics passed; continuation learned stronger play

The CPU memory probe completed four contracts and 48 fixed cases/718 decisions,
with independent private-history and probability checks. The original GPU probe
never ran and is superseded. Resetting history rarely changed the original
models' preferred move in these cases; greedy selection was also unsafe in all
nine sampled terminal losses. This is diagnostic sensitivity, not a causal
full-game policy comparison.

A separate fresh CPU check of the **completed** V2 current-only continuation
scored 87/128 against its warm start (paired 95% interval 60.16–75.78%). Against
capture rules it scored 52/64 versus the warm start's 38/64; against uniform
legal moves, 64/64 versus 63/64. All 384 games, 6,730 private decisions and 49
input pins passed independent audit. One training seed, unclocked inference:
no arena or historical-population strength claim. No incomplete league model
was tested, and V3's training hypothesis/selection remain unchanged.

The separate eight-game CPU qualification completed at 7/8 with zero failures;
all 118 private decisions and 59 pins passed independent review. Maximum
charged move time was 6.46ms. A new 24-game screen against the frozen Fogitos v5
package is registered as `sketch5-selfplay-frozen-release-screen-2026-11-11-v2`.
V1 failed before any game because a local-only release audit lived in the
server-owned results namespace excluded by upload. V2 stages its byte-identical
copy as an explicit client input and uses fresh seeds, with unchanged bots.
V2 passed package/runtime validation and entered host admission. At 04:59 UTC
load1 exceeded 428 and CPU pressure was about 35%; no game had started. Check
coordinator/live status before further action. V3 training still awaits its occupied GPU.
See [memory, continuation and gameplay evidence](selfplay-memory-and-continuation-2026-11-11.md).

## November 11, 04:17 UTC: neural continuation audited; next jobs await an idle GPU

The V2 opponent-pool comparison stopped at its predeclared run-time boundary:
control completed 501,230 new decisions in 20,096 games; the first league arm
reached 471,443 decisions in 17,728 games. All 37,824 games, 972,673 learner
decisions, 45 input pins and exported checkpoints passed independent audit.
No incomplete batch trained, no second-family arm ran and no held-out evaluation
ran. Preserve the resource failure; no unequal-budget winner or strength claim.

Implemented ordered stage dispatch for a fresh V3 comparison with the unchanged
learning hypothesis and larger per-run wall allowance. This also fixes the old
plan's outer-limit mismatch with the supervisor. Six local metadata contracts
passed; remote contracts/training are unexecuted. The separate 48-case memory
and action-distribution diagnostic is registered, also unexecuted.

Sketch5 is reachable, but every GPU is occupied. Both studies' inputs were staged under the idle source lock (45 transferred
files verified); neither was dispatched. Wait for fresh resource admission; no old seed stream resumes.
See [terminal analysis and next protocols](selfplay-league-budget-review-2026-11-11.md).


## November 10, 23:22 UTC: 3,776 continuation games audited; memory/sampling probe prepared

The V2 worker remains verified live. Its first control completed 59 updates,
3,776 games and 84,344 new learner decisions; all 45 source pins, private
histories, seeds and model/update ledgers passed the incremental passive audit.
No strength scores are available. All other training arms and held-out games
remain pending.

The first and latest ten batches do not show action-distribution collapse:
mean sampled-action probability was about 0.50 versus 0.48 and minibatch
entropy 1.17 versus 1.27. These are changing self-play distributions, not a
strength comparison. A predetermined loss in batch 21 selected Rg8-e8 with
probability about 0.027 while a visible pawn on d6 threatened its king on e7.
Earlier hidden-threat losses included very high-probability mistakes, so
sampling and state estimation both warrant diagnosis.

Prepared a separate read-only full-versus-1/4/16-observation recurrent-context
probe with four unexecuted contracts and 48 predetermined existing diagnostic
games. It saves full move distributions and keeps actual-board danger labels
separate from inference. No model update, new game, strength claim or playing
policy change is authorized by that probe. Its design is not uploaded or run;
the live cohort and all its pins are unchanged.

## November 10, 23:13 UTC: corrected opponent-pool cohort training cleanly

V2 is verified live on Sketch5 as PID 3268719. All five audit contracts passed,
including live-tuple versus saved-list equivalence. The first control completed
five updates, 320 games and 6,641 learner decisions. Independent passive review
verified all 45 input pins, fresh seed allocations, behavior/model digests,
private histories and update accounting. These are partial training records;
the other arms and all 1,024 fixed held-out diagnostic games are pending.
Do not change the live source inputs, resume V1 or treat self-play scores as
strength. [First-update audit](../results/selfplay-league-v2-first-updates-review-2026-11-10.json).

## November 10, 23:12 UTC: live-record audit repaired; fresh continuation V2 registered

The first continuation attempt passed four corruption contracts but stopped
before its first optimizer update. Its 64 complete games and 1,261 learner
decisions pass passive replay from JSON. The live audit wrongly compared a
list to the referee's tuple terminal result; saved JSON fixtures masked this
representation mismatch. Archived all original inputs and evidence. V2 only
normalizes that comparison, adds a live-tuple regression contract and allocates
fresh training/evaluation seeds. The learned policy and PPO recipe are unchanged.
The corrected cohort is `sketch5-selfplay-league-2026-11-10-v2`, with 45 pins.

## November 10, 23:08 UTC: opponent-pool preflight passed; controlled continuation registered

All eight new contracts and 128 complete simulations passed. An independent
passive review reconstructed all 2,338 learner private-decision hashes; trained
CPU/GPU behavior replay and frozen-opponent checks passed. Collection took
about two seconds per 64 games. The diagnostic update applied 12 minibatches
before the existing KL stop, so its short duration is not a sustained ETA.

Registered `sketch5-selfplay-league-2026-11-10-v1`: current-only control versus
25% historical-opponent mixture from both original warm starts, 500,000 new
learner decisions per arm and 1,024 fixed held-out diagnostic games. No model
architecture, reward or optimizer change is combined with opponent diversity.
Forty-four input pins, one GPU, existing locks and a 24,000-second outer bound;
no automatic historical strength screen, arena upload or default change.
See the [opponent-pool report](selfplay-opponent-pool-2026-11-10.md).

## November 10, 23:01 UTC: historical screen stopped; opponent-pool preflight registered

The neural screen played one clean 55-ply loss. Its second attempt ended before
the neural process started: frozen Adaptive exited during initialization with
`obscuro: Stockfish deadline`. The runner stopped correctly. Preserve the loss
and the opponent forfeit separately: 0/1 played, one forfeit award, no valid
24-game strength result and no advancement. All 36 source/evidence pins and the
first game's private inputs, decisions, clocks and isolation passed independent
review. The other 22 games will not launch from this failed protocol.

The first loss included a knight sacrifice and a high-probability queen capture
that a hidden king recaptured; its final move ignored a hidden queen threat.
This suggests a still-weak tactical policy, not a proved recurrent-memory bug.
The research priority remains the new learned architecture, not old-bot patches.

Registered `sketch5-selfplay-league-preflight-2026-11-10-v1`: eight data-path
contracts, then 64 current-only and 64 mixed-opponent unclocked simulations.
Both sides keep separate private memories; only designated learner episodes
train. Frozen opponents are the first pilot's predetermined 25k/100k/250k
checkpoints. A diagnostic PPO update must leave their weights unchanged.
The 25-minute outer limit uses the existing one-GPU profile. No playing model
is exported. A controlled larger training cohort needs a separate protocol
after integrity and throughput review.

## November 10, 22:48 UTC: neural CPU safety passed; Adaptive screen dispatched

The unchanged first checkpoint passed all eight CPU/protocol safety games and
an independent audit of 48 decisions and queued private input streams. It
scored 8/8 against uniform legal moves; median charged time per game was about
3 ms/move, maximum 5.52 ms. Trained CPU probabilities matched GPU records within
4.54e-7. These qualify this CPU runtime and process isolation, not gVisor or the
arena dependency versions.

Registered and dispatched `sketch5-selfplay-adaptive-screen-2026-11-10-v1`: 24
fresh balanced-color games against unchanged frozen Linux Adaptive at 180+2,
with sequential matches, ordinary CPU allocation, locks and host-admission gates.
The model is still the first-seed final checkpoint chosen before evaluation.
No automatic confirmation, default promotion or arena upload. Results pending.

## November 10, 22:43 UTC: both RL seeds learned; CPU qualification dispatched

The independent recurrent PPO pilot completed 502,840 decisions and 16,256
self-play games. All 512 held-out games and private-history hashes passed audit.
Final uniform/capture points were 64/64 and 42/64 for the preselected first seed,
63/64 and 47/64 for the second. Both passed the learning gate; these are
unclocked simple-opponent diagnostics, not arena or historical-bot strength.
See [results and concrete losses](selfplay-pilot-results-2026-11-10.md).

The separately registered encoder speed probe passed three contracts but failed
post-update policy agreement after 128 optimizer steps per arm. It stopped
without integration. Exact failed disagreement/timing values were not saved,
so no speedup is claimed. All negative evidence is preserved.

The unchanged first checkpoint's CPU qualification was dispatched once as
`sketch5-selfplay-cpu-wire-2026-11-10-v1`, PID 2790864: trained CPU/GPU transcript
parity, then eight sequential short/normal-clock subprocess games with turn
suspension. Results are pending. No default, arena or historical-bot changes.

## November 10, 22:16 UTC: first recurrent self-play seed completed

Seed 75010001 finished 250,403 decisions, 7,616 games and 119 updates in 15.8
minutes; its fixed checkpoint hashes match. Seed 75010002 is still live, with
94,545 decisions and 5,120 games in the fetched closed records. Passive replay
and update-ledger checks passed for all 12,736 games and all 23 source pins.
Held-out learning results are pending; no strength improvement is established.

A training-only encoder optimization and its three contracts now have a complete
36-input diagnostic plan, using scheduled training checkpoints/private histories
and paired timing orders. It remains unregistered/unexecuted until the current
pilot is terminal and reviewed. It cannot change the running learner or select
a playing checkpoint. See [training audit](selfplay-training-audit-2026-11-10.md).

## November 10, 22:06 UTC: early self-play audit and training bottleneck

The first seed reached 173,628 decisions, 5,760 games and 90 updates on the
verified live worker. Passive replay/log checks passed for every closed batch.
Privately certifiable last-move danger fell from 349/512 losses in the first
eight batches to 155/512 in the latest eight; this changing self-play
distribution is descriptive, not strength evidence. About 81% of recent
collection-plus-update time went into optimization. An isolated batched-history
encoder and three contracts are prepared but unexecuted; the live pilot and
its 23 pins remain unchanged. See [audit](selfplay-training-audit-2026-11-10.md).

## November 10, 21:55 UTC: recurrent policy is learning on Sketch5

All twelve training/data/wire contracts passed, including queued observations
and behavior-probability replay. The first seed has completed 256 self-play
games, 9,160 decisions and 4 full updates; the next batch was live. A
passive audit verified all closed batch seed allocations, terminal-game
accounting, consecutive behavior/model digests, finite update metrics and private
archives, with all 23 source pins unchanged. Held-out comparisons have not run.
The latest completed batch took about 1.8 seconds to collect and 7.7 seconds to
optimize; this is early throughput evidence, not a score improvement.

## November 10: new self-play foundation passed; learning pilot dispatched

Foundation V3 passed all 15 contracts, strict CPU/GPU probability/value/memory
checks and identical fixed-work traces across 1/2/4/8 simulation workers. It
finished in 33.2 seconds. Frozen-policy throughput was 397/1,174/1,267 decisions
per second at batches 1/16/64; simulation-only scaling reached about 7,100/sec
with eight workers. Initial CPU inference median was 0.534 ms (p95 0.560 ms).
These are diagnostic measurements, not learned strength or full-game latency.

Registered and dispatched `sketch5-selfplay-pilot-2026-11-10-v1`, PID 1966403.
Twelve new training-data/protocol contracts gate two independent outcome-only
recurrent PPO runs, up to 250,000 decisions or 55 minutes each. All complete
batches and fixed checkpoints are preserved. The same locked job then evaluates
every initial/final model in 512 balanced-color, unclocked rule-opponent games.
The full allocation and learning-signal thresholds were frozen before training;
no best-of-test checkpoint selection, arena upload or default change is allowed.
Outer wall cap is 2.5 hours. Training progress and held-out results are pending.

## November 10: self-play preflight launched; numerical contract repaired

The preceding safety batch completed all 16 games with zero forfeits. Its
independent terminal audit verified 541 source and four generated pins; the
private-history review covers every game. Normal-clock safety scores were B
0.5/4 and A+B 1/4; short-clock scores were 2/4 and 3/4. These are safety results,
not strength evidence, and no further old patch cohort will launch.

The independent self-play V2 preflight then ran on Sketch5. Fourteen of fifteen
contracts passed. The zero-return test rejected a floating-point residual of
2.78e-17 because its absolute tolerance was zero. Preserved all output and
exact source inputs. V3 changes only that numerical assertion (1e-7 absolute
tolerance), removes a scalar-conversion warning and allocates fresh diagnostic
seeds. It launched once as PID 1953613 under the same GPU/CPU/lock limits.
GPU parity and throughput still need a completed gate; no training has run.

## November 10: action-coordinate aliasing corrected before preflight

Source review found that the new recurrent policy scored actions from local
spatial features and global memory without explicit square identity. Visually
identical destinations could therefore share logits despite different remembered
threat locations. Added canonical origin/destination embeddings and a gradient
contract. The unexecuted V1 protocol is preserved and superseded by V2 with fresh
diagnostic seeds, 15 frozen inputs and 15 prepared foundation contracts. This is
a structural correction, not an observed playing-strength gain. No tests or
training have run; the live safety study and all 541 of its pins are unchanged.

## November 10: independent learning evaluation and queued-observation checks prepared

Added a held-out diagnostic evaluator that compares every fixed initial/final
self-play model against uniform and visible-capture policies, in both colors.
The opponent consumes only private observations and legal actions. Every allocated
game must finish; time/length guards preserve unfinished evidence rather than
assigning draws. These games have no clock and cannot establish arena strength.
The evaluation allocation must be frozen before training, with no selection by
test score. The learning suite now has twelve prepared contracts, including
immediate versus queued wire observations and complete evaluation accounting.
None has executed yet. Local AST checks passed; all existing frozen pins remain
unchanged.

At 21:33:59 UTC, Sketch5 verified the existing safety worker live in game 15/16.
Fourteen closed games have zero recorded failures: B 2.5/7 and A+B 3/7, including
the short-clock blocks. These remain safety results only. The new architecture's
foundation preflight is ready but cannot upload while that worker owns its source
lock. No old strength cohort will follow the safety batch.

## November 10: recurrent training-data path prepared while safety finishes

Added complete-batch self-play collection, private numeric history archives,
full-prefix recurrent PPO replay, a CPU protocol bot, and a pilot runner that
requires a new registered plan. Each batch uses unchanged behavior weights;
all initial games must finish. Cutoffs abort with evidence rather than assigning
draws. The learner checks every stored probability/value before updating and
reconstructs recurrent state after weight changes. Eight additional contracts
cover this path. These new files are not part of the 15-pin foundation preflight.

No runtime tests or training have launched. Local AST/source checks passed and
both the 541 safety pins and 15 foundation pins remain unchanged. At 21:19:59 UTC,
the existing Sketch5 safety worker was still verified live, running
`ab-screen-73640202-black`. Its source lock prevents the new source upload.
The next execution remains the prepared foundation preflight, followed by a
separately frozen two-seed learning pilot using measured throughput. No candidate
was selected, deployed or changed in the arena.

## November 10: self-play foundation implemented; remote preflight prepared

Added an independent private observation stream, two-player referee environment,
convolutional/GRU policy-value model, batched frozen-policy collector, per-player
GAE and PPO objective under `research/selfplay`. Fourteen prepared tests cover
privacy, action masks, fog special rules, recurrence, rollout boundaries,
zero-sum targets and update direction. Local AST checks pass; none of these
runtime tests has executed yet and no model has learned.

Registered `sketch5-selfplay-foundation-2026-11-10-v1` with 15 source pins,
fresh diagnostic seeds, strict CPU/GPU parity, fixed-work 1/2/4/8-worker probes,
batched untrained rollouts and CPU inference timing. It uses one idle registered
GPU, eight physical CPU cores, an 8 GiB framework GPU cap, 32 GiB process-tree
RSS watchdog and 30-minute wall bound. A failure stops this version without
reruns or training. Larger training allocations follow measured throughput.

The preceding V3 safety worker PID 1419725 was verified live at 21:04 UTC,
running `ab-screen-73640201-black`. Its 541 source pins remain unchanged.
Do not upload or launch the new preflight until that source lock is released
and the old run is terminal and reviewed. The new code is isolated, defaults
are unchanged, and further A/B/AB strength screens remain on hold.

## November 10: user redirects research toward a new architecture

The priority is now a new core, including RL self-play, Deep CFR and coherent
Obscuro architecture ideas. Additional old-bot postmortems and the prepared
A/B/AB strength screens are on hold. The existing safety worker may finish
unchanged; its result will be preserved rather than automatically launching
more patch screens. Historical bots remain frozen evaluation opponents.

The preferred first experiment is a compact private-history policy/value model
trained through synchronous self-play, with PPO as an explicit baseline. Learned
belief generation and policy-guided search follow as separate hypotheses. This
is not a claimed reproduction of Ataraxos, Deep CFR or R-NaD. First verify the
simulator, privacy and recurrent training interfaces and measure throughput;
then freeze training budgets, two training seeds and held-out evaluation.
No new learner has been implemented, trained or deployed yet.

The latest fetched safety snapshot at 20:51:59 UTC has eight closed short-clock
games: B 2/4 and A+B 3/4, zero recorded failures, with the first normal-clock
game running. These remain safety results only. See the
[architecture research](fogitos-new-architecture-2026-11-10.md) and
[design](../benchmarks/plans/fogitos-selfplay-architecture-design-2026-11-10.json).

## November 10: top-five goal active; V3 safety running

The accepted goal is to build a Fogitos bot that reaches the top five on the
arena leaderboard, with autonomous research guided by experiments and gameplay.
The older five-opponent >=18/24 goal was replaced. The long draft goal and its
proposed arena-duration criterion were not adopted; experimental integrity and
checkpoint preservation still apply. Both scheduled automations remain paused.

The user's authenticated SSH master was reused through its new socket. After
verifying all541 source pins, no competing research worker and low host pressure,
the existing registered V3 safety job launched once at20:36:57UTC, PID1419725.
Four short-clock games are closed: B0/2 and A+B1/2, zero forfeits on either side.
The transaction contracts accepted8 fixtures and five decision-path categories,
and rejected80+47 corruptions. These are partial safety results, not strength
evidence. Finish all16 and the independent reviews before any A/B/AB screen.

The public arena snapshot places active Fogitosv4 at rank22, rating1686.02,
with189W/48D/299L over536games; the fifth active rated entry is2056.56.
The latest100 endings contain92 king-capturable and8 repetition outcomes,
with no public technical ending. Internal failures cannot be excluded without
private telemetry. Four outcome-stratified replays are cached for descriptive
review, not an unbiased strength estimate.

The user authorized greater Sketch5 compute. A separate two/four-lane calibration
design, with a conditional eight-lane extension, is prepared. It has no registered
seeds or dispatch yet and does not change the live study. Earlier failed parallel
calibration remains negative evidence. See
[throughput design](../benchmarks/plans/sketch5-misty-throughput-design-2026-11-10.json),
[live launch evidence](../results/fogitos-goal-start-2026-11-10), and
[arena baseline](../results/arena-fogitos-baseline-2026-11-10).

## November 9, 06:25 UTC: goal blocked on shared-host availability

The same external host-pressure condition has now been revalidated across
three consecutive goal turns. Latest CPU PSI is53.52% (limit10%), load477.04
(limit192). Authenticated status confirms no research worker is live and V3 has
never launched. Its541pins remain unchanged; source preparation, upload and the
available private-game review are complete. The next required step is remote
validation under the registered resources, which cannot fairly run now.

The goal is being marked blocked, not achieved. Resume by checking current
status/resources and the existing V3plan before a single dispatch; do not
re-register or retry old games. Both automations stay paused. No default,
arena submission, source pin, clock, admission criterion or score changed.
All five fresh>=18/24opponent requirements remain outstanding.

## November 9, 06:23 UTC: exact-support ranking counterexample; host still busy

No new worker launched. V3 is frozen and uploaded, but the latest read-only
snapshot reports CPU PSI55.08% and load477.8, above unchanged limits10%/192.
The previous goal turn made progress through stop auditing and review repairs;
this turn added a concrete private-game mechanism finding. The full five-opponent
goal remains unmet and active.

At B Black73630202 ply31, both available bishop recaptures received completed
depth4 values and17,151 further solver iterations, yet Bf8-d6 ranked slightly
above Kc8xd8. The one-world belief matched the actual piece placement, all three
moves had zero immediate king risk, and no commit check changed the choice.
This rules out omitted refresh coverage or a final override for that decision;
unequal search horizons and final value aggregation remain hypotheses requiring
separate diagnostics. The candidate and541V3pins are unchanged. See the
[private review](misty-issue-safety-private-review-2026-11-09.md).

## November 9, 06:15 UTC: V2 safety stopped on host pressure; V3 prepared

V2 is terminal with14/16games and no candidate or opponent forfeits. It stopped
before game15 on the registered host-admission limit. Normal-clock partial
scores remain B0.5/3 and A+B2/3; each short-clock block is3/4. An independent
stopped-run audit verified every played game and that neither remaining game
started. This does not pass safety or permit a strength screen.

That audit identified an overly strict terminal-review assumption about two
handled deadlines and one tagged book move. Separate V3 decision-path contracts
and terminal review are prepared; the bots, game audit, clocks and quality
thresholds are unchanged. V3 preregisters16fresh safety games and preserves all
V2 evidence without pooling. Remote contracts have not run and the new worker
has not launched: the shared host remains overloaded. The A/B/AB screen is
still prepared but unregistered. See the [V3 record](misty-tactical-refresh-safety-v3-2026-11-09.md).

## November 9, 06:03 UTC: fourteen safety games; host admission waiting

B's third normal-clock game was a loss, making partial 180+2 scores B 0.5/3
and A+B 2/3. All fourteen completed games have zero forfeits. The next two
White games have not started; authenticated status at 05:59:59 UTC verified
the same live PID2424226 waiting for host readiness. Extreme shared-host load
and CPU pressure exceed the unchanged admission limits. No batch is restarted
or threshold relaxed. Safety and the strength prerequisite remain incomplete.

The latest private review found a completed material-check override from a7-a6
to Kb8-b7, followed by capture from a hidden queen. The independent guard sampled
less danger for Kb7, although a6 was actually safe for one ply. Earlier in the
same game a rook was lost with exact one-world piece-placement support. These
are evaluation/commit-layer cases, distinct from emergency-policy failures.
See the [private review](misty-issue-safety-private-review-2026-11-09.md).
All529 registered pins remain unchanged; the three24-game screen is prepared
but not registered or launched.

## November 9, 05:49 UTC: thirteen safety games closed; interpretation refined

A+B lost its third 180+2 game without an emergency on either side. Partial
normal-clock scores are **B 0.5/2, A+B 2/3**, with zero forfeits. The final
position was an immediate king trap: capturing the queen was the only modeled
chance, and all actual legal moves lost immediately. The loss cannot be repaired
merely by overriding the last king move. Three safety games remain on the same
verified live worker.

Passive twelve-game telemetry showed normal-clock refresh activation on 85/92
B decisions and 82/85 A+B decisions. A separate comparison used every matching
private-history digest and ordered-root batch, without filtering on outcomes.
With 20 roots, A+B had 23,328 iterations/2,569 nodes versus B's 352/7,677. In
several one-root opening positions, soft expansion instead built a larger tree
and reduced iterations. Controlled growth addresses two different failure modes;
the aggregate iteration increase is not a universal speedup or proof of strength.
Full evidence and the matched-context limitations are in the
[private review](misty-issue-safety-private-review-2026-11-09.md). The three
24-game comparisons remain prepared but unregistered until safety closes.

## November 9, 05:42 UTC: twelve safety games closed, four remaining

B's first 180+2 pair finished at **0.5/2**; A+B's first pair remains **2/2**.
Both short-clock blocks finished at 3/4, and all twelve games have zero forfeits.
The latest B draw was a repetition with Black three material points behind and
no emergencies on either side; it is not a bare-king conversion case. The
unchanged worker is moving through the final normal-clock pair. The twelve-game
private review preserves both perspectives and all outcomes.

The prepared `register_cohort.py` performs only local provenance/registration
work. It refuses a live remote worker, missing complete safety/private audits,
changed pins, an existing protocol/job/output or a previously allocated seed
neighbourhood. It copies local review inputs to uploadable benchmark paths and
retains the exact safety bot flags/builds. It has been syntax-reviewed only,
not executed. The 72-game screen is still unregistered and undispatched.

## November 9, 05:36 UTC: A+B first normal-clock safety pair is 2/2

Eleven of 16 B/AB safety games are closed, with zero forfeits. A+B won both
colors of its first 180+2 pair; B's normal-clock score is still 0/1 while Black
is running. Each arm's short-clock block remains 3/4. No arm has a completed
24-game strength result or is selected from these partial safety scores.

Private review of the A+B Black win found no candidate emergencies. The parent
had two consecutive empty-output turns with approximately 140 seconds remaining
and about three seconds of belief work each. It lost substantial material during
those turns, then regained current support. This is a concrete normal-clock
belief-maintenance failure, distinct from the searched king-risk/value loss in
B's White game. Both histories are preserved in the
[private review](misty-issue-safety-private-review-2026-11-09.md) and its eleven-game
evidence record. The same safety worker remains live; pinned sources and flags
are unchanged. The goal's five fresh opponent checks remain pending.

## November 9: B/AB short-clock safety closed; normal-clock games continuing

Update at 05:31 UTC: ten games are closed. A+B won its first normal-clock game
with zero emergencies on either side and 48/50 refreshed policies. Normal-clock
partial scores are B 0/1 and A+B 1/1; six games remain. The unchanged worker is
running A+B Black. Both White games diverged at ply5, so their opposite outcomes
do not isolate a causal interaction benefit. The ten-game private review is saved.

Nine of the 16 V2 safety games were cached at the 05:28 UTC live check. Both B
and A+B scored **3/4 at 30+0.2**, with zero forfeits. B lost its first 180+2
game; A+B's first normal-clock game was running. These are partial safety
outcomes, not a completed strength screen. The same PID 2424226 remains live;
no candidate, pinned source, threshold, seed or running-job setting changed.

Private review of all nine closed games found distinct mechanisms. B's
short-clock White loss had 41 consecutive emergencies; A+B's had 12 and ended
with an alphabetically selected rook move despite a visible potential queen
threat. The inherited controller skips search and its king guard when no current
belief is available. Existing richer emergency-policy experiments and their
negative results remain relevant; this is not a newly untested fix.

The first normal-clock B loss instead finished with a searched king capture.
The guard recorded danger in 33/186 retained worlds, but its zero-count
alternatives fell outside the unchanged 0.20 value band. Depth-4 refreshed
policies were published on 39/41 decisions, so activation alone did not prevent
this loss. The final batch covered two other actions, not the king capture.
See [the private review](misty-issue-safety-private-review-2026-11-09.md) for
observations, source paths and limitations.

A separate 72-game A/B/A+B screen runner, complete-cohort selection contracts
and independent terminal audit are **prepared source only**. They preserve the
already tested flags/builds and require all safety gates and their independent
reviews. No strength seeds, protocol, upload or dispatch have been registered.
The five-opponent goal remains unsatisfied; safety points do not count toward it.

## November 9: tactical integration passed; safety harness corrected before games

Independent inspection verified all **42 processes and 506 pins**. B (depth-4
leaf refresh) and A+B (refresh plus controlled growth) each completed changed
batches in three of four fixed-work cases and all four full-controller cases.
All four controller batches included captures and were followed by at least
32 new solver iterations. The real UCI/cancellation/cache, original/default-off,
original-A/common-A parity and interrupted-policy-retention checks passed.
Controller choices differed from the parent in two of four development positions;
this is mechanism evidence, not strength evidence.

Safety V1 stopped at its audit-contract process **before any game**. Its new
ordinary-game audit correctly required endpoint == game ply, but its fixtures
were explicitly re-rooted historical diagnostics: endpoint 0, historical plies
9/8/24/41. This was a harness fixture-domain error. Preserve V1 and its 523 pins,
failed process and unused seed allocation. The failure inspection is under
`results/sketch5-tactical-refresh-safety-2026-11-09-v1/failure-inspection.json`.

Separate **V2** preserves every candidate/native artifact, real-game audit,
clock and gate. Its contracts first verify the original diagnostic snapshot,
require the strict game audit to reject its historical-ply mismatch, then project
only that fixture label to its local endpoint for corruption checks. No engine
fixture is replayed and the real-game endpoint requirement is not relaxed.
Fresh seeds 73630101–73630102 and 73630201–73630202 give each passing arm four
short-clock and four 180+2 safety games, balanced by color and interleaved by arm.
The 529-pin protocol is `benchmarks/plans/sketch5-tactical-refresh-safety-2026-11-09-v2.json`.
V2 was dispatched once as PID 2424226 at 05:03:40 UTC. Its fixture contracts
passed: eight accepted projected rows and 80 rejected corruptions, with the real
game endpoint check unchanged. The first safety game was next in the schedule
at the last fetched snapshot. No strength screen or promotion follows
automatically. All candidate flags remain explicit and disabled by default. A's previous 0.5/4 normal-clock safety outcome
remains negative evidence; it is not replaced by this B/AB study.

## November 9: controlled-growth safety closed; tactical integration running

All eight safety games completed with zero forfeits. The independent closed
inspection verified 493 protocol pins, three generated route pins, all game
ledgers, and every recorded decision's source/clock/configuration checks.
Scores were **3/4 at 30+0.2** and **0.5/4 at 180+2**. The normal-clock result is
discouraging; it is not a completed strength screen or grounds for promotion.
The normal-clock candidate made one emergency decision across 196 decisions;
the parent made none across 195. Two normal-clock losses had no emergencies.

The normal Black loss at seed 73570103 also contains an earlier Qe7xe6 followed
by Re1xe6, with an exact 16-world current belief and the true piece placement
present in the saved search roots. Its completed material/king checks preferred
the queen capture to f7xe6 in their recorded values. This is evidence to separate
evaluation/weighting problems from missing support, not proof of an optimal
alternative. The second Black loss ended with a king move whose 13/122 sampled
capture risk was the lowest among available moves; no zero-risk escape was
ignored there. Final-position reasoning does not explain all prior material loss.

Evidence: `results/sketch5-controlled-growth-safety-2026-11-09-v1/closed-inspection.json`
and its adjacent private-review records. The unchanged safety worker exited 0
and was verified absent at 04:38:58 UTC.

The registered tactical-refresh integration was then uploaded and dispatched
once as `sketch5-tactical-refresh-integration-2026-11-09-v1`, PID 2176847,
started 04:40:14 UTC and verified live at 04:40:37 UTC. It owns the source and
compute locks. Its 42-process diagnostic preserves the 506 source/input pins
and tests B and A+B separately; no games or default changes are automatic.
Extra depth-4 requests share Stockfish's native transposition table, while
the Python depth-1 caches remain separate. The experiment measures that whole
intervention, not an isolated score change with identical native hash history.

## November 9: five safety games cached; tactical integration registered

Controlled growth has five completed safety games in the fetched ledger:
**3/4 points at 30+0.2**, followed by **0.5/1 at 180+2**. There are no
forfeits so far; three normal-clock games remain. The worker was verified live
at 04:23:42 UTC. This is partial safety evidence, not a strength screen.

Private replay inspection found nine consecutive unfinished-empty emergencies
in the short-clock Black loss, with neither recorded pruning nor a completed
contradiction. The last emergency moved Ke8-d7 into an unseen knight's attack.
The normal-clock draw instead had current searched policies throughout and
ended by repetition. These are distinct failure mechanisms. Evidence:
`results/sketch5-controlled-growth-safety-2026-11-09-v1/partial-private-review-5games.json`.

The separate 506-pin `sketch5-tactical-refresh-integration-2026-11-09-v1`
protocol is registered before testing. The prepared B/AB controller wiring
reuses the independently tested native transaction; it remains unvalidated and
unlaunched while the A safety worker owns the source and compute locks.
Its 42 sequential processes cover real depth-4 UCI exchange and cancellation,
original/default-off and original-A/common-A parity, post-commit policy retention,
and four private full-controller comparisons. Only a complete action-by-root
batch is committed, and at least 32 subsequent solver iterations are required
before publishing the new policy. Passing these checks would admit separate
safety testing, not games or promotion automatically.

## November 9: tactical primitive passed; controlled-growth safety running

The tactical transaction study completed all four processes. Independent
inspection verified all 493 input/source pins and the exact one-method compiled
source overlay. Ten helper contracts, ten native rejected-batch cases, and two
original/unused-API parity cases passed. Shared regrets and terminal values were
preserved; rejected batches caused no partial writes. This validates the
unwired primitive only. A real UCI helper has been prepared separately but has
not been run; controller integration is still pending.

The unchanged controlled-growth V2 artifact now has a separate eight-game safety
protocol, `sketch5-controlled-growth-safety-2026-11-09-v1`. Fresh paired seeds
73570101–73570104 cover four 30+0.2 games and four 180+2 games against the exact
frozen Fogitos v4 parent. It uses ordinary player-private histories, one lane,
unchanged clocks/capacity and automatic audits of every decision on both sides.
It stops on any forfeit/infrastructure/integrity failure, and cannot start a
24-game screen or confirmation automatically. Its scores will be reported as
safety outcomes, not strength evidence. No tactical-refresh native or Python
code enters these games. The job was dispatched once as PID 1807282
and verified live at 04:06:26 UTC; no game had completed at that check.

## November 9: controlled-growth V2 passed; tactical transaction validation launched

The fresh V2 study completed all 22 processes. Independent terminal inspection
verified all 488 source/input pins, original/default-off equality, the forced
checkpoint interruption and every whole-controller clock/guard check. All four
fixed-work candidate cases reached 100 expansions and completed 512 iterations,
including 384 iterations between the first and last checkpoints at the cap.
Parent expansion counts were 5, 10, 78 and 202. These are four correlated
development positions; this is a mechanism result, not a strength result.

Whole-controller parent/candidate iteration counts were 160/15,264, 192/5,216,
160/15,712 and 22,304/3,424. Candidate decision times were 4.980, 1.921, 4.981 and
1.857 seconds, within the unchanged clock-dependent allowances. More controlled
growth helps the first three fixtures spend otherwise unused solve time, but
costs substantial refinement throughput in the fourth. No games, selection or
default promotion followed automatically. Evidence:
`results/sketch5-controlled-growth-2026-11-09-v2/closed-inspection.json`.

The separate 493-pin tactical-refresh primitive study is registered and dispatched
as `sketch5-tactical-refresh-primitives-2026-11-09-v1`. It adds an **uncalled**
native atomic leaf-value replacement operation to an isolated frozen source copy.
It tests all-or-nothing validation, unchanged shared regret state, terminal and
expanded-node rejection, exact unused-API parity, and engine-independent
depth/cache/batching/deadline contracts. It does not wire a playing adapter,
validate real depth-4 UCI exchanges, or admit games. Those are distinct next
integration steps. A complete action-by-root batch and at least 32 subsequent
solver iterations are the proposed prerequisites for publishing a refreshed
policy; a failed/incomplete batch retains the previous completed policy.

## November 9: controlled-growth preflight failed; stop-cause diagnostic launched

Update: the four-call stop diagnostic completed cleanly. Both original/off pairs
hit the unchanged node allocation guard at 7,974 and 7,952 live nodes and retained
identical completed checkpoints at 416 and 448 iterations. The conservative
256-successor reservation explains why the stop occurs below 8,192. This
identifies a bad preflight assumption: the frozen parent need not reach all
512 iterations when its normal capacity protection activates. It does not pass
V1 retrospectively or establish that the candidate is stronger.

V2 registers fresh 73540101–73540104 fixed-work seeds and 73550101–73550104
controller seeds. The candidate, source overlay, flags, native engine, time and
node limits are unchanged. Only stop instrumentation and the diagnostic contract
change: original/off must match exactly, including any verified capacity stop;
every other interruption still fails, and the enabled arm must complete all
512 iterations. The 488-pin study uses the same 22-stage structure and launches
no games automatically. Protocol:
`benchmarks/plans/sketch5-controlled-growth-2026-11-09-v2.json`.

The explicit issue-5 controlled-growth adapter and 483-pin Linux preflight were
implemented and launched. Eleven processes completed, then the fourth
default-off fixed-work case failed the required 512-iteration completion
assertion. The original probe did not save its stop cause. V1 is failed, no
later stage or game launched, and its files/seeds remain preserved.

Three complete matched groups verified exact parent/default-off policy and
checkpoint parity. Enabled expansion counts were 100/100/100 versus the parent's
5/10/24; all three pairs completed 512 iterations. The first two selected the
same move; the third changed d2d4 to g1f3. The fourth enabled arm completed,
but its pair is incomplete. These are correlated development histories, not
strength results. See `results/sketch5-controlled-growth-2026-11-09-v1/failure-inspection.json`.

A separate four-call diagnostic, `sketch5-growth-stop-diagnostic-2026-11-09-v1`,
uses fresh matched seeds on the fourth private fixture and records actual native
stop reasons. Only original parent and patched-default-off run; no enabled
candidate or games. It preserves the old assertion failure as evidence, and
cannot turn the old preflight into a pass. Review its result before drafting
new validation requirements.

## November 9: all Misty issues reviewed; controlled-growth patch prepared

The [open-issue audit](misty-open-issues-audit-2026-11-09.md) maps all 16 current
issues and their available discussions to our source and prior evidence. Nine
are strength-related. Several themes were already explored, but the exact
100-expansion soft-selection proposal and depth-4 overlooked-capture refresh
remain distinct from those earlier tests. Issue #6's author corrected its initial
explanation: the paper names partial pruning, not a simple restriction of CFR
to the expansion scope. Our current corrected traversal still visits all children.

A separate, unregistered design compares parent, controlled growth, tactical
refresh, and their combination. The first default-off controlled-growth overlay
is prepared and syntax-inspected only; it is not wired to a playing adapter,
functionally tested, uploaded or launched. Tactical batch semantics, exact
budgets, source pins, fresh seeds and prospective gates must be frozen first.
No failed recovery, timing, root-reuse or likelihood variant is silently combined.

The preceding queue-admission engineering study stopped at its unchanged host
readiness limit before the unfilled and rejection timing profiles. All six
attempted processes passed, including 29,004 native queue comparisons and
80 private decisions per arm. Only the mixed timing profile completed, so the
engineering gate is **incomplete**, not passed. The worker exited 1 and was
verified absent at 03:15 UTC. Preserve the infrastructure failure without reroll;
no games or default change followed. Independent inspection verified all 472
source/input pins in `interrupted-inspection.json`.

## November 8–9: emergency-reserve diagnostic closed; queue optimization registered

The cached diagnostic completed all ten processes and four capped games cleanly:
2 wins and 2 move-limit draws (3/4 points). These are instrumented diagnostic
games, not a strength screen. Independent closed inspection checked 450 pins,
all games and 30 early/final matrix witnesses. Of 15 searched endpoints, 13 had
infeasible nonnegative targets within the fixed continuation model; two had
feasible targets and the current policy already met them. None reached the
predeclared 0.05 root-objective improvement flag. This closes that follow-up
route without loosening the gate. The other selected endpoint was an emergency.
Across all 214 decisions, two were emergencies, both unfinished-empty rather
than completed contradictions. The cached-reader engineering gate passed;
no playing-policy improvement follows from that success.

A distinct, default-off `--elastic-reserve` candidate leaves 350 ms of search
reserve instead of one second, only affecting the existing extension while
belief is empty and unfinished. The first current output still stops extension;
the total adaptive allowance, commit reserve, capacity, sampling, search roots
and solver are unchanged. This tests whether 650 ms currently unused on an
emergency can produce current support and a completed policy. It does not
reconstruct pruned support or relax finished-empty handling.

Protocol `benchmarks/plans/sketch5-elastic-reserve-2026-11-08-v1.json` registers
12 sanitized streams (all eight already selected arena games and all four new
diagnostic games), two arms with fresh matched seeds and at most 48 decisions
each. Contract and healthy-state fixed-work parity checks precede the runs.
The mechanism gate needs at least four additional searched endpoints across
two histories, no increase in total emergencies, and clean integrity, deadline
and provenance checks. Recorded own moves and clocks make this diagnostic only.
No strength games, arena change or default promotion are automatic.

The registered job completed on Sketch5 as
`sketch5-elastic-reserve-2026-11-08-v1`, PID 160233, with all 30 processes clean.
Independent closed inspection verified 468 source/input pins, all 12 paired
histories and **500 decisions per arm**. Both arms made **two emergencies**;
there were **zero rescued endpoints and zero regressions**. The candidate used
the additional time band at two endpoints, but both still returned emergencies.
Thus the original mechanism gate failed. No strength games or confirmation will
launch from this study; the conditional game harness remains unlaunched.

In Gravel Road game `5q5faexi`, both arms returned the same emergency at ply 33
and resumed searched play at ply 35. Candidate belief work took 3.893 versus
3.243 seconds on the emergency turn, then 2.372 versus 2.913 on the next.
The other added-band use was `objective-3` at ply 31: 4.435 seconds, also with
zero current worlds. Earlier timed-state divergence prevents a single-turn
causal claim. These are recorded-private-history diagnostics, not game scores.
See `results/sketch5-elastic-reserve-2026-11-08-v1/closed-inspection.json`.

An exact archive/manifest check of the frozen Rust cursor confirms that deadline
yields save the first unexamined move offset and that later observations retain
the pending queue. Capacity pruning independently drops entries; retained work
survives deadlines, but discarded paths are not recovered. Across the two turns
in the activated pair, parent/candidate performed about 18.76/19.44 million
transitions in 6.156/6.265 seconds of belief work, without changing the one
emergency count. These are attempted transitions, not unique possible boards,
and the timed states had already diverged. Evidence is in
`frozen-enumerator-review.json`; the previously failed own-event-fusion idea was
reviewed and excluded from duplicate implementation.

A post-hoc comparison aligned 58 retained arena decision records with the parent
replay's private-history digest and clock. Seven games had shared endpoints;
one arena tail begins after the probe's 48-decision limit. Per-game median arena
native-step rates were 56–77% of the Sketch5 replay rates. In Gravel Road, the
shared records have four arena emergencies versus one replay emergency. These
are attempted work units, not distinct boards. Different seeds, queue contents,
and logging prevent attributing the difference solely to CPU speed or treating
this as a calibrated slowdown. The evidence is `arena-work-comparison.json`,
produced by the engine-free `compare_recorded_work.py` helper.

Primary-literature review distinguishes valid-history generation from relaxed
search scenarios. The 2023 history-filtering paper's card-deal MCMC construction
does not directly solve chess history reconstruction. Parker et al.'s Kriegspiel
hybrid keeps relaxed search samples separate from its strict persistent pool.
Our earlier compact-backup failures remain relevant; neither citation validates
repeating that bot. Source links, limits and existing-study references are saved
in `results/research-round-2026-10-20/history-filtering-literature-2026-11-08.json`.

A separate default-off queue-admission patch and engineering study are now
registered in `benchmarks/plans/sketch5-queue-admission-2026-11-09-v1.json`.
When a full pending queue would immediately discard the incoming greatest key,
the candidate skips its three index insertions/removals while preserving the
duplicate branch, ticket consumption, drop count and exact retention/service
order. It neither reconstructs lost support nor changes the failed reserve policy.
Historical Mac instrumentation counted 48,619 immediate transfer rejections in
one stressed history and none in its moderate control; that motivates this test
but does not establish Linux speed or strength.

The new Linux study requires a complete-structure native queue oracle, then
original/default-off/enabled fixed-work agreement on two predeclared private
histories at capacities 1,024 and 262,144 (80 decisions per arm). After parity and
activation pass, three synthetic workloads each run two seeded ABBA blocks.
The gate requires at least 10% lower aggregate time in the mixed workload,
no material unsaturated slowdown, and a faster rejection positive control.
All kernel states and counters must match exactly. A pass only permits separate
authentic-history throughput and full-controller validation; it cannot admit
strength games or a default change. Build/test status is recorded in the
coordinator. Linux compilation, contracts and private parity subsequently
passed. The terminal host-admission stop is recorded in the November 9 entry
above; the full timing gate did not complete.

## November 8: cached diagnostic reader launched with fresh games

The separate cached-reader protocol preserves the full-controller scientific
question and every overhead/integrity threshold. It decodes each root's static
action mapping once per solve, while reading all child/node values and checking
the policy/value identity anew at every original checkpoint. It caches no
values, priors or previous-turn data. Synthetic stale-structure/value controls,
exact parent/observer fingerprints, and per-checkpoint agreement with the old
reader precede a balanced alternating-order throughput test. At least a 20%
aggregate cost reduction and no context regressing over 10% are required before
four fresh games, seeds 73130111/73130112. No strength or promotion gate is added.

`sketch5-live-objective-cached-2026-11-08-v2` was dispatched once, PID 2442519,
with 450 pinned files and the unchanged two-core/four-thread locked resources.
Its v1 registration was uploaded but never launched because a local audit input
was pinned under a server-owned output path excluded from uploads. V2 points to
an identical audit copy under an uploadable review-input path; both registrations
remain preserved. The original failed live-objective run is not resumed.

Preflight passed all five processes: arithmetic/cache controls, two exact
parent/observer pairs and eight checkpoint comparisons against the old reader.
For 1,024 repeated reads per implementation across two final trees, cached time
was 0.608 seconds versus 2.344 seconds, ratio 0.2594 (74% lower). Individual
context ratios were 0.2684 and 0.2466. Independent inspection rechecked all 450
pins, parent fingerprints and process outcomes. The four new diagnostic games
are admitted; no full-game result or strength improvement is established yet.

## November 8: arena private logs identify an emergency material collapse

The bounded public v4 snapshot contains 36 completed games: 15 wins, 17 losses
and 4 draws, with no nonresponse or clock forfeits. Eight replays were selected
before private-log inspection, covering wins/losses and both colors. Their
rolling stderr tails decoded into 72 decisions, all matched to the actual
private observation, move and clock: 68 search and 4 emergency decisions.
Earlier turns are unavailable; these counts are not whole-game rates.

In `5q5faexi` against Gravel Road, own turns 17–20 had zero current boards,
unfinished enumeration and 162,876–262,142 pending input states. Approximately
3.2 seconds per turn went into belief work, with zero search iterations. The
lexical emergency choices `a4b3`, `a8a1`, `d8a5`, `e4c3` lost a bishop, rook,
queen and knight respectively to the immediately following opponent replies.
Turn 21 recovered four current boards and resumed search. This confirms an
unfinished-belief emergency collapse, not a permanently exhausted tracker or
timeout. Seven other retained log tails contain only searched decisions, so
this mechanism does not explain every loss. Nonempty support still need not
contain reality. Evidence, hashes and scope limits are in
`results/arena-fogitos-v4-monitor-2026-11-08/private-review.json`.

The independent piece-placement audit of all 68 retained searched decisions
found the actual placement in 15 logged root samples. All roots were retained
in these particular log records. Absence from a small sample does not establish
absence from the full belief, nor does exact-board membership measure tactical
reply coverage. The final Knight Vision loss is a useful counterexample to an
exhaustion-only diagnosis: enumeration was complete and untruncated, the actual
placement was among the 32 search roots, and the chosen king move had modeled
capture exposure 46/1000 versus 16/1000 for another move. Every legal action had
positive modeled exposure and values were already poor. These are uncalibrated
sample counts, not a claim that the alternative saves the game. The root audit
is saved as `logged-root-placement-review.json` alongside the private review.

## November 8: full-controller objective diagnostic stopped on overhead

The diagnostic below passed arithmetic/default-off contracts and both exact
fixed-work observer-parity pairs. Its first game finished with a normal loss;
its second forfeited at own turn 32 when the diagnostic observer raised
`Diagnostic readout limit exceeded`. The assertion combines a 100 ms individual
readout ceiling and a 1 second cumulative ceiling; the saved exception does not
identify which was exceeded. This observer is not in the deployed bot.
All 442 pins still match. Both attempted games and the failure are preserved;
the remaining two games and matrix analysis did not run. No reroll, gate pass
or strength claim follows. See the output's `failure-inspection.json`.

`sketch5-live-objective-2026-11-08-v1` was launched once on idle Sketch5,
worker PID 1875683. The separately registered diagnostic retains actual
controller history and previous blueprint values across four fresh capped games,
both colors against frozen Adaptive and Misty Idle Budget. Read-only snapshots
at own turns 8, 16, 24 and 32 expose complete published search checkpoints.
Two fixed-work parity pairs and arithmetic contracts precede games. Offline
root-action primal/dual witnesses distinguish feasible from infeasible target
margins within the fixed continuation profile. They are not full-game safety
certificates and omit the solver's dynamic severity weighting. All observation
costs are charged, so game scores are diagnostic rather than strength evidence.
The failed mixing gate remains closed. No default or arena change is included.

The user-requested issue-10 audit also found that existing checkpoint recovery
uses a different seed from the main tracker, but repeats the same checkpoint's
seed on restart. It is not a complete test of independent freshly seeded replay
attempts. Deployed Idle Budget continues unfinished enumeration; it does not
reconstruct permanently pruned support. The deployed EP serialization repair
and detailed truncation/pending-work logs address separate failure mechanisms.

## November 8: margin-gated mixing audit completed without an eligible case

The frozen parent's [mixed-action availability audit](mixed-extraction-results-2026-11-08.md)
completed 40 clean processes over 19 predetermined private contexts. All
parent/observer fingerprints matched. Twelve policies had at least 5% mass on
alternatives and ten had a stable alternative, but none had all nonnegative
modeled margins or an all-exit root gadget. The declared gate failed; no mixed
candidate or new games followed. Independent closed inspection verified 399
pins and complete accounting. These are rerooted 64-iteration probes, not
full timed trajectories or strength evidence. Next work should distinguish
approximate blueprint targets from limited solve work while preserving the
controller's history, rather than relax this failed gate. Defaults and arena v4
remain unchanged; the broader goal is still unmet.

## November 8: diagnostic checkpoint active as arena v4

The user requested uploading the newest tested checkpoint with detailed logging.
`dist/fogitos-v5.zip` packages combined correctness, fog EP repair, Idle Budget
and the tested catastrophe shortcut. It does not include the unfinished
forced-event fusion work or failed newer experiments. Private stderr now carries
bounded, independently decodable per-turn diagnostics rather than leaving them
only in inaccessible temporary files. Logging contracts passed on all 5,830
saved decisions; 98.2% retained every search root, with explicit omissions in
the remainder. The 500-turn byte-cap, broken-pipe, rolling-tail and wrapper
contracts passed. Artifact inspection verified all 1,074 frozen engine/runtime/
source files unchanged and all 167 Linux protocol pins.

The exact archive passed Linux validation (all release gates, two policy-parity
comparisons and both 180+2 deployment games) and official arena validation.
After browser access was restored, it was uploaded and activated as **arena v4**
on November 8. `fogitos-v5.zip` remains its local filename; the accepted SHA-256
is `55b47361933f97323906b4242aed4f0ecff2d9b566791ee57a8a77670d2dc62d`.
The activation page showed Playing: v4 and zero v4 rated games. Previously
assigned v3 games may still finish. Defaults are unchanged and the broader
strength goal remains unmet. See [release details and log decoder](fogitos-v5-diagnostic-release-2026-11-07.md).

The prepared forced-event-fusion work was reviewed against the completed
November 4 own-event-fusion negative result and is substantially duplicative;
no renamed rerun was launched. The complete Linux post-search risk census was
also already done: only 18 of 5,830 decisions retained an increase, none from
zero to positive, and only one was a terminal loss. That census was not rerun.

The [capture-expansion diagnostic](capture-expansion-2026-11-08.md) has completed:
all 46 processes and native/default-off controls passed. In the 19 predetermined
private contexts it forced extra capture exploration in 17 and changed policy
probabilities in 15, but changed zero highest-probability or final actions.
Its applicability gate failed; no strength games follow. Closed inspection
verified all 396 input pins and complete-case accounting. The next distinct
question is whether one-action purification discards a useful solved mixture;
that extraction experiment is not yet registered or launched. Defaults and
the deployed diagnostic checkpoint remain unchanged.

## November 7, 08:10 UTC: support capture completed; early loss isolates empty-belief behavior

Sketch5 is connected and `sketch5-support-capture-v1` completed without a
restart. All four capped diagnostic games and all 16 predetermined full-support
snapshots passed. Independent accounting verified 171 source pins, private
observations, sealed moves, sample membership, clocks and 16 corruption controls.
See the [complete support-capture report](support-capture-results-2026-11-07.md).

Every captured endpoint contained the actual next reply in its search sample,
although only four of sixteen samples contained the actual piece placement.
The diagnostic therefore illustrates that reply coverage and exact-board
coverage differ; it did not detect a sample miss at those fixed endpoints.
It is too small, and too dominated by quiet replies, to exclude tactical misses.

The short loss against Idle Budget did have two empty-current-belief emergency
turns after capacity saturation. Enumeration was unfinished with pending work;
this was not an exhaustive contradiction. On the final turn the raw lexical
emergency moved a pawn despite a visible knight attacking the king. This is
an action-selection failure alongside the empty-belief failure, not a timeout.
The four scores are diagnostic only: 2W/1D/1L, zero technical failures.
No candidate advances, no failed prior gate is reopened, and the goal is unmet.

## November 7: complete sampling-order screen and legal-reply attribution

The Mac seeded-transfer screen finished **9.5/24 (6W/7D/11L)** with zero
technical failures or forfeits. Its independent terminal audit passed: all 24
games, 58,100 private roots, source/runtime identities, clocks and 20 corrupted
fixture controls were checked. The advancement gate failed. No Linux validation,
confirmation or default change follows. Complete accounting found 37 emergency
turns in three candidate games versus 25 in two parent games. The candidate's
median retained support on searched turns was 267 versus 148.5, while median
solver iterations were 608 versus 864. These are descriptions of different
trajectories, not a causal explanation of the score.

The separate Linux [material-reply analysis](material-reply-coverage-2026-11-07.md)
covered all 5,830 decisions in the completed 120-game cohort. The actual damaging
reply was represented in the saved search roots in 49/74 persistent material-loss
events in losing games; ten had no roots and fifteen missed that reply. A final
reporting exception was preserved and repaired in a separate deterministic
accounting output; the private forecasts were not rerun. A further 177 private
action comparisons completed cleanly. Lower immediate-material-loss alternatives
within the existing search-value band appeared in 19/35 first-loss positions,
but also 13/15 winning-game positions. This does not justify a blanket new veto.

Sketch5 is connected. The next registered diagnostic is
`sketch5-support-capture-v1`: native/default-off telemetry contracts followed by
four capped games, both colors against Adaptive and Idle Budget. It captures the
full current retained support and exact existing search/guard samples **after**
choosing a move at predetermined own turns. It makes no extra random draws or
belief advances. Copying is measured and charged to the game clock, so scores
are explicitly diagnostic rather than strength evidence. This separates retained
support loss from sampling misses without claiming to reconstruct unsaved old
beliefs. The goal remains unmet; defaults and frozen artifacts stay unchanged.

- [Terminal screen audit](../results/macos-seeded-transfer-screen-review-2026-11-07-v1/gate.json)
- [Full 24-game accounting](../results/coverage-followup-2026-11-07/seeded-transfer-full24-closed-accounting.json)
- [Support-capture protocol](../benchmarks/plans/sketch5-support-capture-2026-11-07-v1.json)

## November 7, 07:16 UTC: Sketch5 verified; dual-root diagnostic closed without advancement

The authenticated connection is live and the remote job has completed cleanly.
No job was restarted. The [learned dual-root diagnostic](dual-root-search-2026-11-07.md)
passed its analytic and integrity checks but failed applicability: 1/15 contexts
activated the blend, with zero changed policies or final moves against its
unboosted Resolve attribution control. Closed inspection verified all 392 pins
and 49 processes. No additional cases, games or default change follows.

The separate Mac transfer-order screen is still running at **6.5/17 points**,
with zero technical failures. All 24 remain required even though the maximum
possible final score is now below the 15-point advancement threshold. A sealed
accounting of the 17 closed games found 26 empty-belief emergency turns across
two candidate games versus 19 across one parent game. Median retained support
on searched turns was 319.5 versus 158 worlds, with 32 search roots for both;
median solver iterations were 544 versus 672. These are partial descriptions of
different trajectories, not controlled evidence that retaining more boards caused
either slower search or weaker play. Do not pool with Linux results or tune this
live candidate. Finish the full screen and its independent terminal audit.

The completed Linux census still separates the mechanisms: 29/38 losses never
used an emergency policy, and 32/38 ended with a completed positive king-risk
estimate. This leaves both missing coverage within nonempty beliefs and search
value/action-selection errors open. The next analysis should distinguish them
using private predictions sealed before a separate referee-truth audit.
The goal is unmet; frozen artifacts and defaults remain unchanged.

## November 7, 06:54 UTC: material-onset review complete; isolated threshold hypothesis rejected

The all-120-game review found 37 of 38 losses materially behind at the final
decision. Of 31 losses ending in a continuous run where every action had positive
estimated king danger, 30 were already behind when that run began. Saved worlds
usually represented that disadvantage. This is descriptive evidence about when
play deteriorates, not proof of the first avoidable error or complete belief
coverage. See the [updated census](king-risk-census-2026-11-07.md).

A separate, preregistered [fixed material-budget diagnostic](fixed-material-budget-2026-11-07.md)
completed 58 private contexts / 116 comparisons. Removing the support-size
relaxation changed four comparisons (two distinct positions), reducing flagged
material loss in all four but increasing king risk in two comparisons of one
position. **The safety gate failed. No games or further stages launch for that
variant.** Default-off and small-support parity passed; all 388 pins and the
private-input hash verified. The isolated guard test does not establish final
controller regressions because the later king guard was not run.

The separate Mac seeded-transfer screen remains live at **3.5/11 points**
(partial), zero technical failures. Finish all 24 unchanged, then independently
audit. Linux scores remain separate; the research goal and default promotion
requirements are not met.

## November 7, 06:34 UTC: full 120-game king-risk census completed

Sketch5's authenticated connection is verified; both read-only diagnostics have
finished and their artifacts are fetched. The complete Linux cohort had
**38 losses: 32 with a completed positive king-danger estimate and six with an
empty belief/emergency final move. No completed zero-risk estimate ended in an
immediate king loss.** Of the 32 searched endings, 23 already minimized recorded
immediate danger; nine had a lower-risk alternative and only one a zero-risk
alternative. These are descriptive estimates, not calibrated probabilities or
counterfactual saved games. The independent closed inspection verified 382 input
hashes and all 5,830 decision/outcome records. See the
[full report](king-risk-census-2026-11-07.md).

The separate exact-singleton tactical diagnostic found only three eligible turns
in its 15 selected games, all from one win, and no chosen certified forcing trap.
That negative finding does not admit another guard or a rerolled trace selection.

The unchanged Mac seeded-transfer screen is **1.5/7 points**
(partial), with 0 technical failures; all 24 remain required.
No Linux score is pooled, no candidate is promoted, and defaults stay unchanged.


## November 7, 06:13 UTC: transfer-order safety audited; full 24-game comparison running

All eight Mac safety games completed: **3.5/8 (1W/5D/2L)**, with zero technical
failures, clock violations, or emergency decisions on either side. The four
short-clock games were move-limit draws; normal-clock games scored 1.5/4.
These capped results establish safety only. Independent review reconstructed
all eight games, verified 12,504 sampled private boards and source/runtime
identities, and rejected 20 corrupted records. Both safety and audit gates passed.

The next **24 fresh, balanced-color, 180+2 full games** are running against the
unchanged combined correctness/catastrophe-shortcut/Idle Budget parent on Mac.
Only seeded transfer order differs. Belief capacity 262,144, search roots 32,
tree cap 8,192, flags and clock allocation remain fixed. Seeds 72620101–72620112
were reserved before launch. All 24 games and an independent closed audit are
required; at least 15 points and zero technical failures permit separate Linux
validation. The previous comparable full screen took about 82 minutes; this is
an approximate runtime reference, not a guarantee. No Linux score is pooled.

A preserved safety loss had no truncation or exhaustion: late support shrank
from 12 to 5 to 1 boards while search continued, ending in a king attack. At
ply30 the existing material guard changed c1f4 to f3g1. This is a lead for a
separate private-history review, not proof the guard caused the loss or that an
alternative wins. A representative win also used search throughout. Neither
trace was used to change the frozen candidate or choose its new strength seeds.

- [Safety audit](../results/macos-seeded-transfer-wire-review-2026-11-07-v1/gate.json)
- [Full-game protocol](../benchmarks/plans/macos-seeded-transfer-screen-2026-11-07-v1.json)
- [Live run record](../results/macos-seeded-transfer-screen-2026-11-07-v1/progress.json)
- [Descriptive loss note](../results/coverage-followup-2026-11-07/seeded-transfer-safety-loss-observation.json)
- [Descriptive win note](../results/coverage-followup-2026-11-07/seeded-transfer-safety-win-observation.json)

The Sketch5 cohort remains complete, with all five score gates below the goal.
Defaults, frozen artifacts, arena submission and paused automations are unchanged.


## November 7, 06:02 UTC: transfer-order controller audit passed; fresh safety running

The authenticated Sketch5 connection is verified. The five-opponent Linux cohort
and independent review are complete, with no live remote jobs; the final scores
below are unchanged. No experiment was restarted.

The isolated seeded-transfer controller passed all 21 processes: two exact
fixed-work disabled-feature parity comparisons and eight timed private-history
pairs. All eight enabled decisions produced searched policies, with unchanged
262,144-board capacity, 32 search roots, 8,192-node tree and clock formula.
In the selected development history at ply 25 with 20 seconds remaining, the
parent had no current boards and used an emergency move; the candidate retained
262,144 compatible boards and searched. The native trace confirms reordered
transfers in every enabled timed case. These reused-history diagnostics do not
establish stronger play or general recovery.

Independent review reconstructed the private observation digest, checked 552
search roots, clocks, exact disabled-feature parity and source/native identities,
and rejected eight deliberately corrupted records. It passed. The next separate
study has eight fresh capped safety games (four 15+0.5 and four 180+2, both
colors), running sequentially on Mac. It changes transfer order only. Its safety
outcomes will not be pooled with Linux scores or reported as strength.

- [Controller protocol](../benchmarks/plans/macos-seeded-transfer-controller-2026-11-07-v1.json)
- [Independent controller audit](../results/macos-seeded-transfer-controller-review-2026-11-07-v1/gate.json)
- [Safety protocol](../benchmarks/plans/macos-seeded-transfer-wire-safety-2026-11-07-v1.json)


## November 7, 05:50 UTC: Linux roster audited; transfer ordering improves one belief diagnostic

The original Sketch5 cohort completed all 20 safety and 120 strength games. Its
independent terminal review passed all 140 games, frozen identities, commands,
private wires, admission checks and clocks. There were zero technical failures.

| Frozen Linux opponent | Candidate points | W/D/L |
| --- | ---: | --- |
| Adaptive | 16/24 | 14/4/6 |
| Auxiliary recovery | 14.5/24 | 12/5/7 |
| Opening Misty | 13.5/24 | 10/7/7 |
| Misty Resolve | 12/24 | 10/4/10 |
| Misty Idle Budget | 14.5/24 | 13/3/8 |

The goal of at least 18/24 against each opponent is unmet. No confirmation or
promotion follows. A complete-cohort census found emergency decisions in 11/120
games and 9/38 losses; 29 losses had no emergency. All 59 emergencies had empty
current support. This does not exclude poor coverage within nonempty beliefs.
[Terminal audit](../results/sketch5-catastrophe-goal-roster-review-2026-11-06-v1/audit.json),
[descriptive census](../results/coverage-followup-2026-11-07/completed-roster-census.json).

The separate Mac recent-frontier reserve failed: 17 empty decisions remained 17
despite 452,874 redirected evictions. Follow-up private-only censuses identified
a concrete collapse: every one of 169,962 published boards assumed a white pawn
on h4, while our next observation after h7h5 showed h4 empty. At ply 17 only
20.1% of published boards made that assumption; by ply 19 all did, with a large
unfinished backlog. No claim is made that all pending alternatives were lost.

The next isolated patch interleaves output-to-pending transfers by existing seeded
hash rank instead of packed-board order. Its fresh fixed-work comparison reduced
development empty decisions **17 to 11**, kept the other four reused histories
at zero, and passed the throughput gate. Independent review verified all 199
decisions per arm, default-off parity, 121 completed-untruncated set comparisons,
native/source hashes and 12 corruption controls. This is diagnostic improvement,
not strength evidence. The failed reserve is excluded and all defaults remain off.

Next is a separate full-controller deadline test that actually exercises
observation transfer, then fresh safety and strength games only if its gates pass.
No such games have launched. Both hosts are idle after the completed studies;
Sketch5 access was verified, and no job was restarted or duplicated. Automations,
frozen bots and arena submission remain unchanged.
[Mechanism, limitations and next test](misty-belief-diagnostics-2026-11-03.md).


## November 7, 05:17 UTC: uniform-128 failed; queue diagnostic measures discarded recent transfers

The Mac uniform-128 screen completed **11.5/24 (9W/5D/10L)** with zero technical
failures. Its independent audit passed all 24 games and checked 122,876 sampled
private boards. No Linux advancement follows. Its private telemetry had 17
empty-belief emergencies; the parent had none. Median solver iterations were
192 versus 608 at a similar tree size. Different trajectories limit causal
interpretation. See the [complete root-breadth result](danger-weighted-sampling-2026-11-03.md).

The queued instrumentation preflight, independent V2 review and paired full-history
measurement all completed. Fixed-work results exactly matched the frozen parent.
In one development history, **201,265/631,301 transferred instances (31.88%)**
were discarded before first service; 17 subsequent decisions had unfinished
queues but no current boards. Most final pending work lagged 37–41 observation
events behind. The second history had no evictions or missing current boards.
The closed artifact inspection passed; neither result is a strength test or
proof of actual-state loss. A half-capacity reserve for recent validated
continuations is the next bounded hypothesis, still unimplemented and requiring
its own preregistered gates. [Details and evidence](misty-belief-diagnostics-2026-11-03.md).

Sketch5 worker 476486 remained live at 05:16 UTC with **115/120** strength games
and zero reported failures: Adaptive 15.5/22, auxiliary recovery 14.5/24,
opening-only Misty 13.5/24, resolving Misty 12/23 and Idle Budget 13.5/22.
The complete cohort and terminal audit remain required. The goal of 18/24 against
each opponent is unmet. No frozen bot, default, arena submission or automation
changed. Local compute is idle after the completed diagnostics.

## November 7, 04:11 UTC: connection verified; latest pair contains one persistent empty-belief loss

The original Sketch5 worker 476486 is still running. At 04:10 UTC its fixed
five-opponent cohort had **104/120** strength games, zero reported failures:
Adaptive 15.5/22, auxiliary recovery 14.5/22, opening-only Misty 11/20,
resolving Misty 11.5/20, and Idle Budget 12.5/20. These remain partial Linux
scores pending complete-cohort review. The separate Mac uniform-128 screen
was at **6/11 points**, zero technical failures, with its original processes
verified live. Neither experiment was restarted or changed.

An immutable snapshot of the latest two closed games, selected by completion
time without outcome filtering, verifies 18 file hashes. Both happened to be
losses against auxiliary recovery, seed 72120211. White hit the 262,144 output
cap at ply 16, recorded 37,520 dropped continuations by ply 18, and reached a
finished-empty retained set at ply 24 with 170.9 seconds left. All remaining
13 decisions were emergency moves. Black searched on all 31 decisions, with
no truncation, drops or emergency decisions, and also lost. Thus this pair
contains a clear persistent support-loss symptom but does not support treating
all losses as fallback failures. It does not locate the exact lost hidden state
or establish that another move would win.

This snapshot is descriptive integrity evidence, not a new strength estimate
or a source of feature tuning. The queued pending-retention instrumentation
still awaits the Mac screen and its independent terminal review. Frozen bots,
defaults and arena submission remain unchanged.

Evidence: [pair inspection](../results/coverage-followup-2026-11-07/remote-private-pair-72120211.json),
[prepared instrumentation](misty-belief-diagnostics-2026-11-03.md).

## November 7, 03:42 UTC: reconnected; both fixed cohorts continue

The authenticated Sketch5 master and original worker 476486 were verified.
The five-opponent cohort has **96/120** completed strength games and zero
reported failures: Adaptive 13.5/20, auxiliary recovery 14.5/20, opening-only
Misty 9/18, resolving Misty 10.5/18, and Idle Budget 12.5/20. These are partial
Linux scores. The local uniform-128 screen is separately at **2/4 points**,
with zero technical failures and its original supervisor/runner verified live.
Neither worker was restarted, duplicated or modified; both need their complete
registered cohorts and independent terminal reviews.

Rechecking [Obscuro Section 3 and Appendix D](https://arxiv.org/html/2506.01242v2)
confirmed the distinction already documented in the close read: it retains
the full compatible set and samples search roots from it; its AI comparison
search limits exclude enumeration. That is not a guarantee for our capped,
deadline-limited retained queue. The separate
[transfer-admission concern](misty-belief-diagnostics-2026-11-03.md) remains a
source-level hypothesis, not a measured cause or an implemented retention fix.
No new candidate or default change follows from this connection check.

## November 7, 03:33 UTC: uniform-128 safety passed; 24-game parent comparison running

All eight capped safety games passed with zero forfeits. The descriptive score
was 4/8: one win, six capped draws and one loss. Two short-clock games had 14
candidate empty-belief emergencies; all four normal-clock games had none.
No candidate emergency occurred with a nonempty current belief. The declared
activation gate passed in every normal-clock game.

Independent review reconstructed all games and clocks, checked frozen identities
and commands, rejected 20 corruption controls, and verified the private
observation compatibility of **33,433 sampled boards**. This does not prove
retention of the actual hidden state. The separately preregistered **24-game
Mac strength screen** has started against the exact unchanged combined-repair
parent, isolating 128 versus 32 search roots at the same 180+2 clock, belief
capacity and tree cap. The pregame harness passed. All games must finish and
receive terminal review; no local score or safety result promotes a default.

The existing Sketch5 five-opponent cohort remains live and unchanged at **94/120**
at 03:33 UTC, with zero reported failures: Adaptive 13.5/20, auxiliary recovery
13.5/18, opening-only Misty 9/18, resolving Misty 10.5/18, Idle Budget 12.5/20.
These are partial Linux scores, separate from the Mac root-breadth test.

Read-only analysis of the recent unfinished-empty loss found about 23 million
additional belief transitions over 12.86 seconds without a new completed
endpoint. Source inspection confirms that pending-work retention uses seeded
board rank, separately from service order, and that the legacy cursor-depth
metric is a constant zero. A separate future diagnostic should measure pending
age and drops by endpoint before changing retention. No native retention change
has been implemented or tested.

Evidence: [root-breadth report](danger-weighted-sampling-2026-11-03.md),
[belief inspection](misty-belief-diagnostics-2026-11-03.md),
[strength protocol](../benchmarks/plans/macos-uniform128-screen-2026-11-07-v1.json).

## November 7, 03:23 UTC: coverage diagnostic selects uniform 128; separate safety running

The local expansion-statistics screen finished **13/24 (11W/4D/9L)** with zero
technical failures. Its independent review passed all 24 raw replays, frozen
identities and 20 corruption controls. It failed advancement; no Linux test is
admitted by this screen. Retrospective private telemetry shows its candidate
used search on all 1,005 decisions despite nine losses. Search sampling and
belief exhaustion must therefore be diagnosed separately.

The next registered cheap-coverage diagnostic completed 11 archived private
pools, 64 samples per pool. Uniform 128 reduced mean scalar decision regret by
92.6% versus uniform 32 on the five larger pools. Structured 128 improved only
two of five cases, below its declared three-case gate, and is not selected.
These are reused development pools with a depth-one reference, not game results.
All contracts and the closed source/result review passed.

The selected uniform-128 setting passed a separate 21-process full-controller
diagnostic: default-off parity and eight timed pairs on four authentic private
contexts at two remaining clocks. All enabled decisions produced usable search
policies, with no emergencies or clock errors. Initializing 99 or 128 roots
reached a first checkpoint in 0.109–0.122 seconds in the two larger contexts.
The source-level concern about increased pre-checkpoint work remains relevant
outside these small development contexts.

Eight fresh, separately registered Mac safety games are running under exclusive
compute, using the unchanged combined-correctness plus catastrophe-shortcut
parent, 128 versus 32 search roots. The failed expansion-statistics change is
excluded. Belief capacity, clock policy, tree capacity, defaults and arena
submission are unchanged. At the 03:22 check, two capped short-clock games had
finished with zero failures; safety points are not strength evidence. Independent
terminal review is required before a separately registered full strength screen.

Sketch5 was reconnected without restarting its worker. At **03:22 UTC**, the
five-opponent cohort was live at **93/120**, with zero reported failures:
Adaptive 12.5/19, auxiliary recovery 13.5/18, opening-only Misty 9/18,
resolving Misty 10.5/18, Idle Budget 12.5/20. These remain partial Linux scores.
Two latest closed games fetched without score filtering showed distinct losses:
one ended with four unfinished-empty belief updates and emergency moves; the
other searched throughout and ended with all retained actions dangerous.
Neither observation identifies an earlier winning counterfactual.

Evidence and limitations: [coverage report](danger-weighted-sampling-2026-11-03.md),
[controller gate](../results/macos-uniform128-controller-2026-11-07-v1/gate.json),
[safety protocol](../benchmarks/plans/macos-uniform128-wire-safety-2026-11-07-v1.json).

## November 6, 23:42 UTC: connection verified; completed loss census shifts attention earlier

The authenticated Sketch5 connection and existing worker PID 476486 were
verified at 23:37 UTC. The five-opponent cohort has **49/120** strength games
recorded, with no reported failures: Adaptive 6/10, auxiliary recovery 6.5/10,
opening-only Misty 4/10, resolving Misty 6.5/9, and Idle Budget 6/10. These are
partial scores. No duplicate job, restart, or source upload was made.

The local expansion-statistics screen remains live at **5.5/9**, zero technical
failures, against its unchanged combined-correctness plus catastrophe-shortcut
parent. Both cohorts must finish unchanged and receive their registered terminal
reviews. Local and Linux results remain separate; neither has met the goal.

Read-only retrospective inspection of the closed native-exchange speedup screen
now covers **all 11 losses** and two wins. That candidate finished 10.5/24 with
a clean independent audit and did not advance. None of its losses used emergency
fallback; all final king scans found positive risk for every sampled action,
and 10/11 final moves minimized that sampled risk. In 10/11 cases the candidate
was already materially behind. The useful next diagnosis is therefore earlier
decision quality, rather than assuming the last fallback or safety check caused
these losses.

Two private-history examples contained advanced enemy pawns in sampled roots
before promotion or a king trap. Six private-only development contexts have
been exported with hashes; referee boards and opponent moves are excluded.
These are post-hoc examples from an older parent, not evidence that a different
move wins or that the current combined repair has the same defect. Any future
current-parent comparison needs a separately registered diagnostic after the
local timed cohort releases compute. No new simulations or tests ran during
this inspection.

Evidence: [loss inventory](../results/native-exchange-loss-inspection-2026-11-06/inventory.json),
[detailed examples and limitations](native-exchange-diagnostic-2026-11-06.md).



## November 6, 23:20 UTC: expansion-statistics safety passed; full parent comparison running

All eight capped safety games passed with zero forfeits or engine failures.
The diagnostic score was 4.5/8: one win and seven move-limit draws. A separate
review reconstructed all eight replays and private observations, verified clocks,
commands and frozen source/native identities, and rejected all 20 deliberately
corrupted records. The four normal-clock games used ordinary private histories;
these capped results do not establish playing strength.

The separately preregistered **24-game Mac strength screen** has started against
the exact combined-correctness plus catastrophe-shortcut parent. Both use the
same 180+2 clock, 32 root-board limit, 8,192-node limit and dynamic timing.
Only expansion-derived counts and uncertainty differ. Fresh seeds 72480101–
72480112 are played in both colors; opponent RNG seeds add 1,000,000. All 24
must finish unchanged, with at least 15 points and a clean independent audit
before considering a fresh Linux evaluation. The source, binaries and flags
are the same ones that passed safety. The pregame harness passed, including
20 controls for the independent terminal reviewer; the first game is active.

The existing Sketch5 cohort remains connected and unchanged at **46/120**
strength games, with zero reported failures. Partial points: Adaptive 6/10,
auxiliary recovery 6.5/10, opening-only Misty 3.5/8, resolving Misty 5.5/8,
Idle Budget 6/10. Mac and Linux results remain separate. No default, submission,
remote source, paused automation or stopped historical run changed.

Evidence: [safety audit](../results/macos-expansion-wire-review-2026-11-06-v1/gate.json),
[full screen protocol](../benchmarks/plans/macos-expansion-statistics-screen-2026-11-06-v1.json),
[registered terminal review](../benchmarks/plans/macos-expansion-statistics-screen-review-2026-11-06-v1.json).


## November 6, 23:10 UTC: expansion repair survives combined correctness and private controller checks

The isolated Mac port passed all prior correctness oracles with the feature on
and exact rebuilt-parent/default-off parity. Both colors correctly commit an
expansion through the seed-once early return without reseeding regrets; four
KLUSS exclusion cases discard pending paths. All18legacy and6corrected-reach
synthetic discovery cases passed. The release, running Linux worker and defaults
remain unchanged.

The full-controller applicability check then passed23child processes: two
fixed-work default-off comparisons, four paired32-iteration private positions,
and four paired ordinary-budget private positions. All four fixed-work contexts
changed expansion paths, and enabled contexts recorded actual committed
expansions. Legal moves, root inputs, independent king checks, clock budgets and
engine health passed. These reused development histories were re-rooted from
private retained samples; they are diagnostic evidence, not held-out games.

In one timed private position, the parent selected7distinct expandable leaves
and then repeatedly returned no expandable leaf:96,128of96,135selection calls.
It ended at341nodes. The repair selected176distinct leaves and ended at6,860nodes
within the same1.85-second budget, choosing a different move. This supports an
exploration mechanism; it does not establish which move is stronger.

A separately preregistered8-game Mac wire safety batch is running with ordinary
private observations, four short-clock and four180+2games, each capped80plies.
No automatic strength batch or promotion follows it. The independent Linux
roster is still running at45/120strength games, zero reported failures: Adaptive
6/10, auxiliary5.5/9, opening Misty3.5/8, resolving Misty5.5/8, Idle Budget6/10.
All scores remain partial.

Evidence: [combined port](../results/macos-expansion-combined-port-2026-11-06-v1/gate.json),
[private integration](../results/macos-expansion-private-integration-2026-11-06-v1/gate.json),
[safety protocol](../benchmarks/plans/macos-expansion-wire-safety-2026-11-06-v1.json).


## November 6, 22:54 UTC: separating expansion statistics passes synthetic stress checks

The count-only ablation passed engineering/default-off checks but failed its
behavioral gate: **12/18** cases found the underestimated continuation, versus
**0/18** for the parent. All six cases with 32 solver passes per expansion still
failed. That negative result is preserved; no games followed it.

A separately registered follow-up also separates the uncertainty samples from
solver passes, retaining the original Q estimator. On fresh matched seeds it
found the better continuation in **18/18** cases, versus **12/18** for the frozen
count-only control and **0/18** for the original. Default-off parity, independent
arithmetic, deadline-path accounting and reset contracts passed. Source/native
identity and all closed attempts were rechecked. These are synthetic mechanism
results, not playing strength or a passed Linux goal.

The next required step is isolated integration with the combined-correctness
release. Source review found its seed-once early return must still commit a
completed expansion; blindly applying the old-substrate patch would skip that
case. Its corrected reach-weighted solver API and KLUSS boundaries also need
explicit coverage before private-history applicability and safety checks.
No playing adapter, default, remote source or arena submission changed.

Sketch5 remains live at 41/120 strength games, with zero reported failures.
Partial points: Adaptive 4/8, auxiliary 4.5/8, opening Misty 3.5/8,
resolving Misty 5.5/8, Idle Budget 5/9. The roster continues unchanged.


## November 6, 22:50 UTC: native speedup rejected; expansion-count mechanism confirmed

The native-exchange screen finished **10.5/24 (8W/5D/11L)**, with zero
technical failures. The independent audit passed all24raw games, source/runtime
identity and24corrupted-record controls. No Linux portability or follow-on
strength work is admitted by this failed selection gate.

On different game trajectories, completed material checks totaled1428/1415
(candidate/parent), with15/23expired material checks and53/85expired catastrophe
checks. These descriptive improvements did not produce a winning screen; timing
and fewer cancellations alone are not a strength claim.

The registered frozen-native diagnostic confirmed the expansion-counter behavior
in all6cases: solving increments every action count without new expansion;
selection does not count its paths. All six underestimated-frontier examples
selected the initially favored branch32times and the other branch zero times.
This establishes a mechanism in the synthetic test, not a chess-loss diagnosis.

A separate default-off **count-only ablation** is now building under the local
compute lock. Its18fixed-work cases compare original/rebuilt-off/rebuilt-on,
including1/8/32solver passes per expansion. This deliberately leaves the existing
Q and uncertainty formulas unchanged to test whether counts alone are sufficient.
It has no automatic games. The Linux five-opponent roster continues unchanged.
[Source finding and diagnostic](expansion-counter-inspection-2026-11-06.md).


## November 6, 22:33 UTC: Sketch5 reconnected; expansion-counter diagnostic prepared

The existing Linux worker476486 was verified alive at22:28UTC, with37/120
strength games complete and zero reported failures. Partial points were
Adaptive4/8, auxiliary4/7, opening-only Misty2.5/6, resolving Misty5.5/8,
and Idle Budget5/8. All20safety games had passed. The unchanged cohort continues;
none of these partial scores selects or promotes a candidate.

The two most recent closed games were fetched without outcome filtering.
Metadata inspection verified18file hashes and58candidate decisions, with no
recorded errors, engine restarts, overruns or forfeits. This is an integrity
snapshot, not a full terminal referee audit or a tuning sample. The fetch helper
initially rejected differing job/protocol IDs; a separate read-only adapter now
checks both identities and the exact protocol hash. No remote source changed.

The local native-exchange screen is partial at10.5/20(8W/5D/7L), with zero
technical failures. Its maximum possible final score is14.5, below the unchanged
15-point selection gate. Complete all24and the independent audit; the conditional
Linux portability draft remains unlaunched.

A [source inspection](expansion-counter-inspection-2026-11-06.md) found that
expansion PUCT reads solver-pass visit counts; selection walks do not update
those counts. A six-case frozen-native synthetic diagnostic is registered to
isolate that behavior after the local screen and its review release compute.
It has not run, changes no playing policy, and admits no automatic games.

## November 6, 22:14 UTC: native screen continues; castling source review scoped

The local native-exchange screen is verified live at **8.5/17 (6W/5D/6L)**,
with zero technical failures. All 24 games and the independent terminal audit
remain required. Sketch5 remains unverified after authentication expired;
no remote job was duplicated. The conditional Linux portability runner is
still a draft, with additional runtime-provenance checks prepared but untested.

A [source and historical review](castling-guard-source-review-2026-11-06.md)
found that optional material guards use ordinary chess's castling eligibility
while the Fog rule interface and native king scan include castles through
attacked squares. Across all 24 completed Linux shortcut games and both players,
none of the 42 published castles had positive recorded independent king risk.
All five risky alternatives occurred in one candidate win and were not chosen.
This warrants a focused correctness test, but does not explain the screen's
losses or justify a new strength candidate. No active policy changed.

## November 6, 21:49 UTC: native screen at nine games; remote access expired

The local supervisor and runner are verified live. The exact native-exchange
screen is partial at **6/9 (4W/4D/1L)**, with zero technical failures, and will
complete all 24 games. Sketch5's last verified snapshot, at 20:59 UTC, had four
strength games per opponent: Adaptive 3/4, auxiliary 2.5/4, opening-only Misty
2/4, resolve-throughout 2.5/4 and Idle Budget 3/4, with zero failures. The later
SSH check failed; remote status is now unverified. Reconnection is requested;
the detached worker may still be running and no duplicate job was launched.

The [material survey](completed-material-survey-2026-11-06.md) now traces the
actual guard rules: the adaptive material threshold rises from 12cp to 96cp
as retained support grows. Completion does not guarantee that every represented
world avoids material loss. This is a source-level explanation, not evidence for
a replacement threshold; no running candidate or protocol changed.

## November 6, 19:53 UTC: both strength cohorts remain live

The authenticated Sketch5 worker is verified live. All 20 safety games passed;
the first balanced pair against Adaptive, auxiliary recovery and opening-only
Misty each split 1W/1L. The resolve-throughout pairing is active. These are
partial scores, with zero technical failures; all five 24-game groups remain
required. The separate Mac native-exchange screen is partial at **3/5
(2W/2D/1L)**, also with zero failures.

The [material survey](completed-material-survey-2026-11-06.md) now reconciles
its findings with the earlier danger-weighting and likelihood experiments.
Those results do not justify simply increasing weights on unfavorable boards.
A native deadline cancellation in one closed Mac game retained the completed
search policy and returned in 4.980 seconds within its five-second allowance.
No live candidate, threshold, source upload or default changed.

## November 6: completed material survey distinguishes exchanges from failures

The [all-game material survey](completed-material-survey-2026-11-06.md) covers
all 24 independently audited Linux shortcut screen games. Of 57 material drops
of at least300cp across a move/reply,37were recovered by the next move pair;
two others ended immediately in candidate wins through king capture. Six events
in lost games remained at least300cp down after the next pair: two followed
completed checks, three unfinished checks, one emergency play. This is diagnostic
accounting, not a blunder or causal count; promotions and later compensation
matter. No active candidate or threshold changed.


## November 6, 19:33 UTC: native safety audited; full Mac screen launched

All eight native-exchange safety games passed, with zero technical failures.
The independent audit reconstructed all raw games, checked source/runtime/library
identity and rejected 24 corrupted records. The separately preregistered
24-game Mac screen is live; accounting contracts passed, first game active.
It compares the unchanged exact native evaluator against frozen Mac Idle Budget,
with 180+2 clocks and paired fresh seeds. This is not yet a strength result or
Linux validation. [Details](native-exchange-diagnostic-2026-11-06.md).

The Linux five-opponent cohort remains unchanged and live. At 19:29:43 UTC it
had completed one strength game against Adaptive (a loss), with no technical
failures. All 20 safety games had passed. Complete groups and terminal audits
remain required; no defaults or submissions changed.


## November 6, 19:19 UTC: exact native exchange passed diagnostics; safety running

The isolated native port matched 308,952 scalar results, preserved all completed
private-guard decisions, and passed full-controller default-off/parity checks.
On 35 broader support cases (up to 1,000 worlds), it used 35.9% of the parent
check time, with six additional deadline completions and zero reverse cases.
All 15 controller processes passed without native errors or Stockfish failures.

Eight preregistered ordinary-history capped Mac safety games are running. This
is a new mechanism test, not a strength result; existing heuristic thresholds
and promotion accounting remain unchanged. The separate material-shortcut
screen remains rejected at 9/24. See [native exchange](native-exchange-diagnostic-2026-11-06.md).

Sketch5 was verified live with 19/20 safety games complete and zero failures;
the last normal-clock safety game was active. The unchanged five-opponent
candidate has not yet produced strength results in this cohort.


## November 6, 19:02 UTC: material screen rejected; independent audit passed

The Mac material-shortcut screen completed **9/24 (7W/4D/13L)**, with zero
forfeits or technical failures. The separate terminal reviewer passed all 24
games, 1,070 source pins, private observations, clocks, commands, runtime hashes
and 20 corrupted-record controls. It does not advance or justify Linux integration.

Across different trajectories, candidate/parent material-check time totaled
110/331 seconds, but incomplete optional checks numbered 95/49. Emergency
decisions were 1/5. These descriptive totals do not isolate causality and show
why speed or fewer empty-belief moves alone is an inadequate strength claim.

The preregistered exact native-exchange diagnostic has now dispatched locally;
its isolated build passed and scalar parity contracts are running. No playing
launcher or running Linux candidate changed. The Linux five-opponent study
continues through its remaining safety games.

## November 6, 18:44 UTC: safety progressing; material shortcut cannot advance

Sketch5's unchanged catastrophe-shortcut candidate has completed ten short-clock
and two normal-clock safety games, with zero technical failures. Normal-clock
safety continues before the 120-game five-opponent strength cohort. These safety
scores are diagnostic, not evidence of meeting the goal.

The separate Mac material shortcut is partial at **6.5/18**, zero failures.
Even six further wins cannot reach its registered 15/24 advancement threshold.
All 24 games and the independent terminal review will still finish; no Linux
integration follows from this failed selection gate.

A [native static-exchange diagnostic](native-exchange-diagnostic-2026-11-06.md)
is implemented and preregistered but has not been built or executed. It tests an
exact port of the existing recurrence, with unchanged samples and thresholds,
against scalar, complete-guard and deadline-completion controls. It waits for
the Mac screen and independent review to release compute. The motivating
queen-for-rook loss had retained worlds and an incomplete material guard;
that is not proof a faster completed check would have saved the game.


## November 6, 18:19 UTC: five-opponent cohort launched

The authenticated connection is restored; the temporary control-only config was
missing and was recreated without retrying credentials. The unchanged selected
catastrophe-shortcut candidate is dispatched as
`sketch5-catastrophe-goal-roster-v1`. Source/runtime/opponent prerequisites passed,
and the verified live worker is waiting for host readiness before safety games.
All 20 safety games precede 24 fresh strength games against each of five opponents.
The independent Mac material-shortcut screen is partial at **4/10 (3W/2D/5L)**,
zero failures. No score-based stopping, combination or promotion is authorized
by either partial result.

## November 6: Linux shortcut screen and independent audit completed

The catastrophe shortcut finished **16.5/24 (15W/3D/6L)** against the frozen
EP-repaired combined parent, with zero failures. Its separately registered
Sketch5 review passed all 14 controller processes and 32 games (eight safety,
24 screen), including actual runtime hashes, private observations, clocks,
commands, resource limits and corruption controls. This qualifies the unchanged
candidate for the registered five-opponent test; it does not satisfy that goal.

In the strength games, candidate versus parent recorded 106 versus 246 incomplete
optional checks, and ten emergency decisions each. Different game trajectories
prevent attributing the score to those totals alone. The independent evidence is
`results/sketch5-catastrophe-shortcut-cohort-review-2026-11-06-v1/audit.json`.

The next cohort's pinned inputs are uploaded, but **the cohort is not dispatched**.
SSH expired during the subsequent fetch, after the completed review transferred.
Reconnection and a fresh job-status check precede dispatch. No credentials were
retried and no games were duplicated. The separate Mac material-shortcut screen
continues; its partial result is not a Linux strength result or a selection.

## November 6, 04:19 UTC: material safety complete; full Mac screen launched

All eight capped material-shortcut safety games passed, with ordinary private
histories, zero failures and unchanged source pins. Its registered 24-game
Mac comparison against unchanged Idle Budget is dispatched separately; no
Linux or general-strength result follows from safety scores. The existing
Linux catastrophe-only study was verified live at **16.5/23**, zero failures,
with its final game active. Full completion and audit still precede the roster.

The [arena survey](arena-v3-survey-2026-11-05.md) now distinguishes transient
exchange gains from sustained leads:20normal losses briefly reached +5, but
only4held +5 across3consecutive own decisions;2of those4ended in11move emergency
signatures. None ended +5. This is retrospective diagnostic evidence.

## November 6, 04:05 UTC: material shortcut mechanism and controller checks passed

The separate [material-guard shortcut](material-shortcircuit-2026-11-06.md)
preserved all 35 completed decisions, used 44.2% as many exchange evaluations
and 48.6% as much aggregate guard time on historical private fixtures. Seven
additional deadline checks completed, with zero reverse cases. All 15 full
controller processes passed. Eight fresh capped ordinary-history safety games
are dispatched locally; none of these diagnostics establishes playing strength.

The unchanged Linux catastrophe-only screen was verified live at **14.5/21
(13W/3D/5L)**, zero failures, at 04:03 UTC. Its complete cohort and independent
review still gate the prepared five-opponent evaluation. The independent roster
review's accounting contracts passed and its full review is registered. No
remote source upload, default change or arena submission occurred.

## November 6, 03:46 UTC: full-roster qualification prepared and checked

The [conditional five-opponent protocol](catastrophe-goal-roster-2026-11-06.md)
is registered for 20 safety and 120 fresh strength games. It cannot dispatch
until the unchanged shortcut completes its parent screen and independent audit.
All 13 non-playing local harness processes passed, including historical-source
isolation, selection/accounting checks and ten saved-game corruption audits.
Eight shared adapters had changed since the old roster; their original hashes
were recovered into a separate checkout so opponents are not silently upgraded.

The current Linux parent screen was confirmed live at **13/18 points
(12W/2D/4L)**, zero failures. Six games remain. Inspected losses include both
retained-belief exhaustion and losses with completed guards/nonempty support;
no single mechanism explains them all. No candidate or default changed.

## November 6, 03:29 UTC: guard compute diagnostic complete

The [guard CPU-stress follow-up](catastrophe-cpu-stress-2026-11-06.md) completed
all 39 processes, six fixed-work parity pairs and 12 timed comparisons. Its
mechanism gate and metadata review passed: two additional defensive checks
completed, zero reverse cases and zero changed final moves. Both improvements
occurred in the largest retained belief under reduced scheduling. This is
development-position evidence about completion, not a strength result or a
reproduction of arena execution. The earlier stopped diagnostic remains failed
under its original gate; its two unattempted decisions stay stopped.

The unchanged Linux shortcut screen was verified running at **11/15 points
(10W/2D/3L)** with zero failures. Nine games and the independent full-cohort
review remain. Defaults, frozen artifacts and the arena submission are unchanged.

## November 6: controlled scheduling diagnostic stopped with useful evidence

The [CPU replay diagnostic](arena-cpu-replay-2026-11-06.md) passed deterministic
CPU calibration and both fixed-work controller parity pairs. It reconstructed
all three declared private contexts. Slower scheduling reduced solver iterations
in the small endgame belief, but both seeds still avoided the arena's Rxa5
blunder. Opening decisions completed identical trees at both speeds.

In the 31,214-world context, both speeds completed the same tree and chose Re1,
but the slowed decision timed out in its final material/catastrophe checks and
returned the saved legal move. The runner stopped on that recorded deadline as
registered: nine target decisions passed, one failed the error-field gate, and
two remain unattempted. No bot crash, evaluator restart or illegal action was
observed. This demonstrates compute-sensitive guard completion, not a proven
cause of arena losses. No failed trace or seed was rerun.

The unchanged Linux guard-shortcut study was verified live with **8/12 points
(7W/2D/3L)** and zero failures in its partial screen. It must finish all 24 and
pass its separate audit before any advancement decision.

## November 6, 03:02 UTC: weak-control pilot complete

The [local rules/performance pilot](arena-compute-and-rules-baselines-2026-11-06.md)
finished **8/8 against random legal play and 8/8 against capture-first**, with
zero forfeits and all 16 saved game audits passing. Of 243 decisions, 242 used
search and one used the existing book; no emergency decisions occurred. Search
stopped at tree capacity 132 times and at its deadline 110 times. This is a
Mac weak-control result, not verification of the deployed Linux artifact or
qualification against the goal roster.

Foggy Fischer v4's three White games share the same first five moves, and its
six per-game median move times are approximately three seconds. Its actual
policy is unverified. Existing losses include a rook placed under attack by an
already visible pawn; reproducing those exact private histories under controlled
compute is more informative than treating the weak-control score as an answer.

The independent Linux guard-shortcut screen is partial at **6/10 (5W/2D/3L)**,
zero failures, and was waiting for host readiness at the latest remote check.
No candidate, default or arena package changed.

## November 6, 02:51 UTC: completed screens and compute evidence

The Mac information-cost screen finished **10.5/24 (7W/7D/10L)** with zero
forfeits/technical failures. Its independent audit passed all 17 corruption
controls and verified source/runtime, private frames, clocks and price accounting.
It does not advance. The candidate had 40 emergency turns versus 24 for its
parent; six of ten losses still occurred with a nonempty searched belief.
See [the completed report](information-cost-controller-2026-11-05.md).

The root-knowledge probe completed all six contexts and nine controls with no
private-memory or opponent-root merge in 260 roots/196,513 bounded nodes. No
root-identity patch is justified. The guard-shortcut reviewer's fixture contracts
passed; its full Linux cohort remains in progress and is not yet audited.

The [CPU/rules pilot](arena-compute-and-rules-baselines-2026-11-06.md) passed its
telemetry contracts, random-policy tests, two parity pairs and four startup
games. Full games are running. The first random-legal color pair scored 2/2,
with clean audits; this is a partial weak-control result, not general strength.

Saved arena and Linux parent openings have identical private observations and
clocks. Black's median charged time is 1.365 seconds in 75 arena games versus
0.457 seconds in 12 Linux-parent games. Seeds differ and arena work counters are
missing, so this supports environment investigation without proving CPU
starvation. The local pilot explicitly distinguishes deadline from tree-capacity
stops and includes process-group suspension. Defaults and arena uploads remain
unchanged; the full five-opponent goal remains unmet.


## November 6, 02:30 UTC: CPU/environment hypothesis and local rules controls

The user requested a direct weak-opponent check and investigation of arena versus
research-host compute. The [registered local pilot](arena-compute-and-rules-baselines-2026-11-06.md)
queues eight normal-clock games each against random legal play and the official
capture-first starter, after passive telemetry parity and startup checks. It
uses the qualified combined/EP parent, suspends both process groups between
turns and records CPU/work/stop causes. It is queued, not yet tested or scored.
This reproduces local turn isolation, not gVisor or an arena CPU quota.

The existing Linux guard shortcut passed all14controller preflights and8safety
games without forfeits; its normal screen is partial at1.5/4. The independent
Mac information-cost screen is partial at7.5/18 with no technical failures and
can no longer reach the15/24gate. Both complete their registered sets unchanged.
A guard-shortcut reviewer is implemented and its22corruption-contract checks
are queued. The earlier full Mac audit and root-knowledgeV3probe remain queued.
No default, frozen artifact or arena submission changed.


## November 6, 01:53 UTC: Linux preflight passed; private-knowledge audit queued

The authenticated Sketch5 connection is working. All 14 guard-shortcut
controller processes completed successfully and its saved preflight passed;
the first of eight safety games is running. No strength game has completed.
The separate Mac information-cost V2 screen is partial at **3.5/9 (3W/1D/5L)**,
with zero technical failures. Both candidates and their gates remain unchanged.

A [root-knowledge diagnostic](misty-root-knowledge-2026-11-06.md) is queued behind
the local compute lock. It checks whether the native search actually merges
opponent distinctions that Obscuro explicitly preserves at fresh roots. This is
not a confirmed bug: later private observations may already distinguish them.
V1's pre-compute Python module-name collision is preserved; V2 corrects only the
launcher location and uses fresh diagnostic seeds. No new playing candidate,
default change or arena upload follows from this inspection.

## November 6, 01:36 UTC: terminal-rule screen complete; next Linux study launched

The isolated arena-terminal correction finished **10.5/24(9W/3D/12L)** with zero
forfeits and failed advancement. Independent Linux audit verified all32safety
and strength games, runtime hashes, clocks and admission checks. Full gameplay
review found3candidate emergency moves in1,110decisions; most losses occurred
with search functioning. One loss retained a17.4%-risk move because zero-risk
alternatives were outside the existing value band. See the
[completed report](fogitos-v4-arena-terminal-2026-11-05.md).

The separate catastrophe-shortcut study has now launched on Sketch5 with its
registered parity/safety gates before24strength games. Its frozen parent and
risk thresholds are unchanged; the failed terminal feature is excluded. The
fresh detached Mac information-costV2screen continues independently; its01:37UTC
partial score is2/5(2W/3L), with zero technical failures. Interrupted
V1and all prior failures remain preserved; there is no promotion or upload.

## November 6, 01:24 UTC: first screen interrupted; fresh detached study running

The Mac information-cost screenV1 lost its interactive supervisor after one
closed win. Its82decisions/private histories/prices/clocks were audited, but
resource supervision did not complete. The interruption is preserved as a
technical failure;23games were never started. A tested persistent supervisor now
runs separately registered V2 on24fresh games with unchanged candidate settings.
No score is pooled or claimed as advancement. See the
[information-cost report](information-cost-controller-2026-11-05.md).

Linux arena-terminal remains live at10/23points(9W/2D/12L), zero forfeits, with
its last game active. It cannot reach15points. Full completion and independent
Linux runtime/replay audit still precede the separately registered guard shortcut.
Both automations stay paused; default bot and arena submission are unchanged.

**November 6 01:12 UTC: repaired information-cost safety passed; full 24-game screen launched.**
All eight capped games passed, independently checking 519 decisions and rejecting
ten corrupted records. Both sides had zero emergencies in the four normal-clock
games; pricing was active on all 120 candidate decisions and took at most 12.88 ms.
The capped 4.5/8 score is not strength evidence. A fresh 24-game Mac comparison
against the identical corrected parent is now running at 180+2, with unchanged
coefficient/budgets and no other feature combined. Its accounting contracts passed.
The unchanged Linux rule-repair screen was live at 9.5/20 with zero failures:
even four remaining wins cannot reach 15/24, so it will not advance, but all 24
still finish. The full Linux cohort reviewer passed two saved-game checks and
18 corruption rejections; actual runtime/hash and whole-cohort review follows
completion. The guard shortcut remains registered, unuploaded and unlaunched.
[Cost study evidence](information-cost-controller-2026-11-05.md#november-6-archived-safety-audited-current-adapter-qualification).

**November 6 00:58 UTC: information-cost audit and repaired-runtime regressions passed.**
The older eight-game safety cohort is independently valid for its archived source:
560 decisions checked and all ten corrupted-record tests rejected. Later shared
adapters added fog-legal EP and invalid-tree containment. A new regression
reproduced a secondary crash in the experimental cost logger after containment
cleared the search results. The isolated logger repair preserves decisions and
passed seven injected scenarios plus six full-controller processes, including
exact two-turn feature-off parity. Both fresh startup games passed; the first
of eight new capped safety games completed cleanly and the second is running.
These are safety results, not strength. The unchanged Linux arena-terminal
screen was verified live at **9.5/17** (9W/1D/7L), zero failures, at 00:56 UTC.
Its source lock remains owned; the separately registered guard shortcut is not
uploaded or launched. [Evidence and limits](information-cost-controller-2026-11-05.md#november-6-archived-safety-audited-current-adapter-qualification).

**November 6 00:43 UTC: shortcut safety passed; Linux release study registered.**
All eight capped Mac games passed their safety/activation gates (seven capped
draws, one loss). The loss contained eight belief-exhaustion emergencies; none
occurred in the four normal-clock capped games. This is not stronger-play
evidence. The independent first-six-pair Linux review found zero emergencies
on either side and substantial material deficits before the six candidate
losses, despite completed final king scans. The ongoing rule-repair screen is
now 8.5/15 (8W/1D/6L), zero technical failures, and remains unchanged.
The separate shortcut Linux study is registered but not uploaded or dispatched
while that job owns the source lock. [Evidence and next gates](misty-guard-attribution-2026-11-05.md).

**November 6 00:30 UTC: broader guard parity and full-controller gates passed.**
The unchanged catastrophe shortcut passed all 54 comparisons, including 24 actual
redirects and four 1,000-world private pools. Fifteen local controller processes
also passed default-off, completed-policy and deadline contracts. Eight fresh
capped Mac wire-safety games are running sequentially; no strength evidence or
Linux combined-release validation is claimed. The independent arena-terminal
Linux screen was verified live at 6/12 points (6W/6L), zero failures, at 00:27 UTC.
Its remaining 12 games continue unchanged. No default or arena upload changed.
[Evidence and limits](misty-guard-attribution-2026-11-05.md).

**November 6 00:17 UTC: guard attribution audited; one cost idea rejected, one passed a microbenchmark.**
All 18 completed combined-repair games were checked. The candidate made 917
searched decisions, with 215 incomplete defensive checks. Three final guard
changes reversed an earlier guard, including one that avoided certain modeled
king loss; blind reordering is not justified. Per-turn SEE caching failed its
cost gate. A separate exact-policy catastrophe short-circuit passed 17 private
subset comparisons: 4.48% of baseline guard time and 50 additional deadline
completions, without changed completed choices. Broader/unsafe inputs and
full-controller checks remain required; no new playing candidate is enabled.
The live Linux arena-terminal screen is still partial at 4/10 (4W/6L), zero
failures, after 2/8 short-clock safety. Its cohort continues unchanged.
[Attribution and diagnostic evidence](misty-guard-attribution-2026-11-05.md).

**November 5: isolated arena-terminal repair launched for v4 development.**
The first Linux preflight passed 1,164 native/referee cases, 4,774 terminal-child
checks, exact disabled native parity and the solver arithmetic regressions.
Its first controller probe stopped on a frozen-control extraction timestamp
error before any decision or game. V2 preserves ZIP timestamps, keeps the
failure and uses fresh seeds. At 22:59 UTC, V2 passed all preflight checks,
including both exact disabled controller comparisons. The two enabled controller
cases also produced unchanged fingerprints, so they show no decision benefit.
The first of eight safety games is awaiting host admission; zero games are
complete. The 24-game comparison remains gated. No strength result or new arena
version is claimed. The six-game Foggy Fischer review also shows material deterioration
without long fallback-ending signatures in any of the five losses.
[Patch, protocol and evidence](fogitos-v4-arena-terminal-2026-11-05.md).

**November 5: 150 rated v3 games audited; EP repair packaged, not uploaded.**
The fixed survey scored 79.5/150 (74W/11D/65L). All private views and normal
endings match the local referee. Only one loss is a process exit. Thirteen
losses have long emergency-action signatures; six visible-threat losses had
true-safe alternatives. A separate exact opening audit found an eight-world
information trap. Native search terminal flags also differ from the arena,
although the leaf shim scores exposed kings correctly. These are diagnostic
findings, not measured gains. [Full survey](arena-v3-survey-2026-11-05.md).
The [EP repair](fogitos-v4-ep-repair-2026-11-05.md) passed local/Linux checks and
two deployment games; v4 remains unuploaded and v3 remains active.

**November 5 04:19 UTC: information-cost wire launcher repaired; fresh safety running.**
Shared configuration cleared the experimental flags in the first wire launcher.
That invalid attempt was stopped after three capped games and an interrupted
fourth; none counts as a valid feature comparison. The repaired launcher asserts
and records actual flags after setup and on every decision. Its reset regression,
both-color startup probes and first fresh capped safety game passed. The first
game had 36 priced turns, including 26 with varying action costs. The remaining
seven safety games continue sequentially; no strength result is implied.
[Evidence and preserved failure](information-cost-controller-2026-11-05.md#ordinary-history-wire-safety-launcher-correction).

**November 5 04:07 UTC: information-cost controller integration passes; Linux cohort stopped.**
The isolated controller passed all eight two-turn private-history comparisons,
including exact feature-off parity, zero-cost parity, interruption recovery and
physical next-turn value accounting. Fourteen of sixteen policy vectors changed;
one final move changed. Maximum root-pricing time was 2.66 ms. Belief preparation
was outside these diagnostic turn budgets, so ordinary-history wire safety still
precedes games used to measure strength. [Details](information-cost-controller-2026-11-05.md).

The Linux worker stopped on its bounded host-readiness limit **before** game 19.
Combined remains **12/18 points (12W/6L)** with six unplayed games; seed-only is
**14.5/24**. A separate audit verified all 58 played safety/screen games and 5,896
decisions, with zero played-game failures and one prelaunch infrastructure failure.
No candidate is selected, no confirmation launched, and no failed batch restarted.
[Stopped-cohort evidence](misty-seed-once-repair-2026-11-04.md#november-5-0346-utc-host-stop-with-six-games-unplayed).

**November 5 03:42 UTC: persistent information-cost native checks pass.**
An isolated Mac native primitive now preserves a once-paid root-action cost
through deeper expansion, terminal values, smart initialization and regret/value
reads. Exact default-off parity passed, as did 36 existing counterfactual oracle
scenarios, four explicit-payoff comparisons, ten growing-tree fixtures (988
nodes) and sixteen transactional rejection checks. No playing controller was
changed and no new games ran. Full-turn interruption behavior and resolving/
blueprint accounting are the next required integration checks.
[Implementation, evidence and limits](information-cost-native-2026-11-05.md).

The unchanged Linux combined correctness arm is **12/18 points (12W/6L)**,
zero failures, with six screen games left. Its process is live and waiting for
host readiness; no admission limit or seed was changed. Seed-only remains
14.5/24. These partial results do not select a candidate.


**November 5: passive information-cost measurement passes its development gate.**
A separate registered diagnostic selected each of 48 historical streams' largest
exact, never-truncated support context. Native and official private-observation
partitions agreed across 52,948 hypothetical transitions. With the thesis's fixed
10^7 coefficient, 42 contexts exceeded the declared 0.001 action-cost spread;
eight were required. Collection of already returned child keys took at most
1.004 ms. This is a deliberately favorable applicability sample, not a typical
activation rate, full-turn overhead, policy improvement or strength result.
No bot feature or games were installed. A separate in-search integration and
held-out validation remain necessary. [Methods and limits](information-acquisition-source-review-2026-11-05.md).

The separate Linux combined-repair screen was verified live at 03:22 UTC with
**11/17 points (11W/6L), zero failures**. Its declared full cohort and independent
terminal audit still precede selection.

## November 5: root reuse finishes below advancement; one-turn recovery also fails

The complete Mac root-reuse screen scored **9.5/24 (5W/9D/10L)** against its frozen
Idle Budget parent, with zero failures. The independent terminal audit passed
all games, 139 source pins, private root ancestry and twelve corruption checks.
Reuse applied 595 times, but did not produce a stronger bot.
[Full screen evidence](misty-root-reuse-2026-11-04.md).

The queued last-search-root diagnostic then inspected all 48 registered old
streams and their four eligible depletion transitions. It restored 18 witnesses
in one history, below the two-history gate. In all three failures, every saved
root contradicted the post-own-move observation; the complete traversals took
under 4 ms, so extra retry time is not the missing ingredient for those roots.
No new games or feature installation follow either negative result.
[Diagnostic evidence and limits](last-search-root-recovery-2026-11-05.md).

The independent Linux combined solver-correction screen remains running. It is
not changed by these local findings, and its full cohort and terminal audit
still precede any five-opponent validation or candidate selection.

**November 5: combined repair's first five pairs reviewed.**
All ten outcomes and both private telemetry streams were inspected. The candidate
had zero emergencies across 516 decisions; the parent had five across 518, all
in one game. All three candidate losses ended in searched moves with completed
guards and minimum recorded king risk. One loss retained four boards with
complete, never-truncated enumeration: the uncertainty over a hidden rook made
every legal action risky in at least one retained world. This distinguishes
hidden-information risk from belief exhaustion. Six of the seven wins occurred
against a parent that never fell back. These are descriptive findings from a
7/10 prefix, not selection or a completed independent audit.
[Detailed review and limitations](misty-combined-prefix-review-2026-11-05.md).

**November 5 02:27 UTC: one-turn recovery diagnostic prepared; both screens remain active.**
The latest verified snapshots show the combined Linux correctness arm at
**7/10 points (7W/3L)** and the Mac root-reuse arm at **5.5/12 (4W/3D/5L)**,
both partial and without technical failures. The completed Linux seed-only arm
remains at 14.5/24; no selection or default change has occurred.

The first four complete root-reuse pairs were inspected across both players and
all outcomes. Four of five candidate losses ended in searched moves with completed
risk scans; each already selected a minimum estimated-risk move. This does not
support another last-move safety override. Earlier material and information choices
need investigation; these eight partial games do not identify a causal effect of
root reuse. [Trace review](misty-root-reuse-2026-11-04.md).
The [information-acquisition source review](information-acquisition-source-review-2026-11-05.md)
clarifies a thesis objective absent from the frozen path; it is a research lead,
not an implemented correction or evidence of stronger play.

Reviewing the primary papers and the failed checkpoint/DFS/state-reuse studies
motivated a narrower [last-search-root availability diagnostic](last-search-root-recovery-2026-11-05.md).
It will enumerate one own move plus every legal opponent reply from saved prior
search roots at naturally empty decisions across all 48 old Idle Budget streams.
Its code and protocol are prepared but **not executed or tested yet**. It waits
for the local screen and terminal audit to release compute. No playing feature
is added, and passing this development diagnostic would not authorize games.
The [dated snapshot](../results/misty-recovery-literature-review-2026-11-05-v1/review.json)
records live ownership, partial counts and the precise next step.

**November 5 01:45 UTC: root-reuse safety and independent audit pass; full screen starts.**
All eight fresh capped Mac games finished without forfeits. The audit verified
535 decisions, 1,235 carried-root occurrences and eleven corrupted-evidence
rejections. The four normal-clock games had 43 reuse decisions, all following
interrupted searches; 42 introduced positions absent from the fresh sample.
Their capped score was 1.5/4, with nine candidate emergency decisions versus
one for the parent. These are mechanism/safety observations, not stronger-play
evidence. The unchanged candidate is now in its preregistered 24-game Mac
Idle Budget screen. [Details and limitations](misty-root-reuse-2026-11-04.md).

The separate Linux combined repair comparison was verified live at 01:42 UTC
with 2/4 points (2W/2L), zero failures. No candidate is selected from that
incomplete cohort; the completed seed-only arm remains at 14.5/24.

**November 5 01:29 UTC: bounded root reuse passes its first mechanism gate.**
The separate Mac diagnostic completed eight fresh private-history cases with
exact default-off/read-only parity. Reuse applied in three cases (7, 9 and 1
carried roots), changing one final move. Forced interruption preserved the
parent's completed decision, although the old forecast in that case was
correctly discarded after an action mismatch. No strength improvement is claimed.
Eight fresh capped local safety games are now running sequentially; the first
finished at the 80-ply cap with clean clocks and independently verified private
lineage. [Protocol, implementation and evidence](misty-root-reuse-2026-11-04.md).

The Linux combined correctness arm has played one clean screen loss and is
waiting for host readiness, with its process verified live at 01:24 UTC. Its
remaining 23 games are unchanged; the seed-only arm remains at 14.5/24.

**November 5 01:12 UTC: compact blueprint diagnostic fails availability.**
Eight fresh two-turn private streams passed read-only decision parity and
0.91–3.95 ms summary extraction after preserving a V1 readout-budget failure.
Only one stream met the on-policy next-root-overlap condition; two were required.
No feature or games follow that failed gate. A saved-data audit of 5,639 paths
then found 47 distinct compatible positive-weight states across three on-policy
streams, with only one in the next sampled roots. This motivates investigating
bounded reuse of compatible search roots, not claiming a strength improvement.
The audit corrected an overstrict raw-en-passant-FEN comparison; all paths match
official FoW legal moves, both players' observations and XFEN. Earlier failed
audits remain preserved. [Full evidence](misty-blueprint-summary-2026-11-04.md).

The combined Linux repair has completed all eight safety games with zero
technical failures and is entering its declared 24-game screen. The process was
verified live; no combined strength result is available at this snapshot.

**November 5 00:44 UTC: seed-only repair finishes below advancement.**
The initialization repair scored **14.5/24 (11W/7D/6L)** against frozen Linux
Idle Budget, with zero technical failures. The combined correctness arm remains
running; no candidate is selected. An independent audit passed all 21 preflight
processes and 34 closed games (3,493 decisions), including the entire seed-only
arm and the first two combined safety games. This is a prefix audit, not final
cohort validation. [Repair results](misty-seed-once-repair-2026-11-04.md).

A separate [read-only objective trace](misty-objective-trace-2026-11-04.md)
passed exact decision parity in four development positions and found one with
zero Resolve world weights. The simplified upstream Maxmargin switch restored
weight there but did not change its final move. A registered follow-up on eleven
additional eligible private histories had two activations and **zero changed
final moves**, failing its applicability rule. No further cases or games are
admitted by that protocol. The live cohort, checkpoint and defaults are unchanged.

**November 5 00:30 UTC: first-ten-pair postmortem completed.**
The [bounded replay analysis](misty-seed-terminal-analysis-2026-11-04.md)
passed for both players in all first 20 seed-only screen games. Two candidate
losses ended in unfinished-empty emergency play; three ended in searched moves
with completed king-risk scans. Every loss had an actual one-ply escape, but in
two searched losses those escapes had higher recorded risk than the selected
move. This does not justify a stronger minimum-risk override. The third
searched loss exposes a policy/value interpretation question: displayed values
and the resolving strategy use different weighting, and original gadget weights
were not logged. No new guard was added. The separately verified live worker
has now completed 22 screen games for **14 points, zero failures**; both full
arms still precede selection.

**November 5 00:20 UTC (November 4 local): repair screen partial; emergency diagnostic negative.**
The seed-only solver repair has **13.5/21 points (11W/5D/5L), zero failures**
in the fetched closed records. Its eight safety games are complete. Worker
2857716 was independently verified live; the combined arm remains pending.
Both full screens must finish before any selection, and no five-opponent
follow-up is bound or dispatched. A separate offline
[emergency exposure diagnostic](misty-emergency-exposure-2026-11-04.md) passed
integrity checks but failed usefulness: 1,162 decisions, 14 emergencies,
zero activations of its certain-visible-danger trigger. Both observed immediate
emergency losses involved hidden danger. A reporting-metadata failure in V1
is preserved; V2 changes only that export, with identical policy and cases.
No exposure feature, forcing-proof feature, or failed timing feature has been
added to the playing candidates or checkpoint.

**November 4: user-requested v2 checkpoint preparation.**
Misty v2 RC1 packages the exact frozen Idle Budget combination (19/24 versus
Linux Adaptive, 15/24 versus resolving Misty v1). Its archive export, 12 bootstrap
checks, isolated imports, both full baseline games, and independent exact
source/package parity all passed. The archive remains the unchanged checkpoint.
The user additionally requested correcting confirmed solver issues before the
submission choice. A separate two-arm repair study is implemented and registered:
first-information-set regret initialization alone, and that repair combined with
the existing opponent-reach/private-castling corrections. Remote regression,
default-off parity, eight safety games and 24 screen games per arm are gated in
that order. V1 stopped at initial provenance because the uploader omitted Rust
`.inc` fragments. The omission is repaired, failed evidence preserved, and V2
dispatched with fresh outputs and seeds. V2 passed both builds and all native,
private-history and default-off checks. The old solver reset visited state
21 and 4 times in the two development positions; both repairs had zero resets.
Its first short-clock attempt forfeited before any move: the wrapper mistakenly
consumed `--seed` as an abbreviation of `--seed-once`. That loss remains recorded.
The wrapper now disables abbreviations; the regression reproduces the old defect
and verifies downstream arguments are preserved. The
[V3 protocol](../benchmarks/plans/sketch5-misty-seed-once-2026-11-04-v3.json)
uses fresh builds/seeds and adds eight real two-ply startup checks before full
safety/strength games. Both fresh builds and all eight wire diagnostics passed;
the independent wire audit also passed (16 accepted moves and 24 rejected
command/clock corruptions). Fresh native/private preflight passed all 21 attempts
as `sketch5-misty-seed-once-v3`. At 22:22 UTC, seed-only safety was complete
(2.5/4 short-clock, 2/4 normal-clock, zero failures). Its first strength game
was a clean win and the return game was running; the combined arm remained
pending. These partial scores cannot select a candidate. In the fresh
private traces the old solver reset visited state 21 times in the first case
and zero times in the second; both enabled repairs preserved visited state in
both cases. Default-off fingerprints matched the parent. These checks carry no
strength score. A separate five-opponent runner passed read-only command and
replay-persistence checks; no candidate has been selected for that follow-up.
No failed timing, sampling or recovery feature is silently included. No arena upload or
research-default change is authorized by this step. The research goal is active;
both automations remain paused. See the [experiment overview](experiment-overview-2026-11-04.md)
and [tracked-state appendix](experiment-state-appendix-2026-11-04.md).

**November 4 17:40 UTC: both cohorts completed and independently audited.**
The isolated Linux timing policies scored **9.5/24 (2s ceiling), 13.5/24 (4s),
and 13/24 (6s)** against frozen Idle Budget, all with zero technical failures.
All72screen and24safety records passed the independent terminal audit; no arm
advanced and no confirmation launched. Mean actual decision times were
1.63/2.59/3.02 seconds. More time completed more guards/continuations, but this
did not establish stronger play. [Full timing results](misty-timing-results-2026-11-04.md).

The separate Mac solver repair finished **11.5/24 (8W/7D/9L)** with a clean
independent terminal audit, below advancement. The registered six-world probes
rule out stale averages as the observed queen-loss explanation: direct tree
values still prefer the bishop capture and change sign with the hidden king's
location. A separate native diagnostic and read-only real-search trace reproduced
two regret resets on already visited information sets, with exact control/trace
decision parity. This motivates an isolated initialization patch; no new candidate
or game has launched. [Results and limitations](misty-private-castling-screen-results-2026-11-04.md).

**November 4 17:12 UTC: expansion-state diagnostic prepared; no candidate change.**
Native `seed_expansion` writes a new 0/1 regret initialization even when its
information set already has learned state, while leaving previous-regret,
visit and value statistics intact. The reach/castling repair preserves that
upstream method. A separate [two-process diagnostic](../benchmarks/plans/macos-misty-seed-state-diagnostic-2026-11-04-v1.json)
is implemented and registered, **not executed or tested**. Synthetic native
fixtures compare shared versus distinct information sets, both players, and
reversed initialization order on both frozen modules. It waits for the current
screen, terminal audit and six-world diagnostic. Reproducing a state reset
would establish the mechanism only; occurrence during real searches and any
benefit from changing initialization would still need evidence. No default,
live candidate, timing arm, or previous protocol changed.

**November 4 17:04 UTC: the queen-loss follow-up isolates a move-value question.**
At candidate Black 2323104 ply 23, all three exact private worlds place White's
king on c1. The material guard redirects `Bc8e6` (leaving `Bc3` exposed to the
b2 pawn) to `Bc3xb2`; White then captures that bishop with its king. The guard
uses a 300cp net-loss threshold, while bishop-for-pawn is 230cp under its piece
values. More significantly, the recorded accumulated search value for `Bxb2`
is higher than immediately recapturing the rook with `c7xd6`. This is a second
decision with complete support, completed guards and zero emergencies. It
motivates checking move values before tightening vetoes; it does not prove an
alternative wins. [Private support and continuation](../results/misty-private-castling-analysis-2026-11-04/three-world-followup-choice.json).
The already registered six-world diagnostic remains unchanged and pending;
this follow-up is a subsequent mechanism cross-check, not another tuning sample.

**November 4 16:55 UTC: queen-exchange guard scope checked; both cohorts unchanged.**
The six-world case is not explained by a guard that ignores stationary pieces:
both enabled guards scan capture targets across the board and credit captures
and recaptures. The observed queen-for-rook exchange followed a knight capture;
a blanket queen-veto would ignore that compensation and the different hidden
king locations. This is source analysis, not a measured guard replay or proof
that the sacrifice was good. The bounded six-world probe remains pending behind
the current screen and terminal audit.
[Source-hashed analysis](../results/misty-private-castling-analysis-2026-11-04/queen-exchange-guard-scope.json).

The Mac screen reached **7.5/14 (5W/5D/4L)** with zero technical failures.
The verified 16:53 UTC Linux snapshot has **8.5/22 conservative,
13.5/22 moderate and 11/22 aggressive**, zero failures. No arm was selected,
changed, or promoted. Timing still uses frozen Idle Budget independently.

A separate closed loss, candidate Black 2323105, illustrates finished-empty
support. Truncation first appeared at ply 21. By ply 37 only one retained world
remained, privately compatible but with a hidden knight on b1 rather than c3.
`Qg5xe3` revealed `Nc3`, contradicting that last world in the bot's own observation.
The next 11 decisions had an empty, finished queue and used emergency moves;
there was no pending work for extra idle time to resume. This is distinct from
unfinished enumeration and from the six-world valuation case. The earlier point
where the actual history left support and any recoverable alternative remain
unverified. [Private contradiction and timeline](../results/misty-private-castling-analysis-2026-11-04/single-wrong-world-exhaustion.json).

**November 4 16:46 UTC: six-world queen-loss diagnostic prepared.**
Candidate Black 2323104 chose `Bg7xc3` while its queen on d6 was exposed to a
visible white rook on d5. All six compatible worlds entered search, including
the actual piece placement; three had White's king on c1 and three on e1.
There was no pruning or emergency decision. Both optional guards completed,
and the bishop capture had the highest recorded accumulated search value.
White then took the queen. This case cannot be explained by a missing search
root or an expired guard, but it does not yet establish an evaluator error:
the different hidden king locations change the move's consequences.
[Recorded private evidence](../results/misty-private-castling-analysis-2026-11-04/six-world-queen-loss.json).

A [bounded diagnostic](../benchmarks/plans/macos-misty-six-worlds-diagnostic-2026-11-04-v1.json)
is implemented and registered, **not executed or tested yet**. Four fixed-work
probes compare the frozen parent and repaired solver; a fifth records the
frozen evaluator's per-action values on every private world. Post-decision tree
readouts distinguish current-profile values from accumulated search values.
The runner refuses to start until the local screen and its terminal audit finish.
It cannot launch games or select a candidate from this post-result case.

The latest local score is **5.5/11 (4W/3D/4L)**, with zero failures.
The Linux snapshot at 16:43 UTC has **8/21 conservative, 13.5/22 moderate,
11/22 aggressive**, zero failures. Completed remote records were fetched at
16:44 UTC. Both cohorts continue unchanged and no default changed.

**November 4 16:33 UTC: a reviewed loss occurred without pruning or exhaustion.**
In Mac game 2323103 White, the losing parent's 33 decisions recorded no truncation,
no dropped continuations and no emergencies. Its final enumeration finished
with 22,123 worlds. The material guard changed its bishop move to `Kg6-h7`, the
lowest-risk move in the separate 1000-world table (87 immediate king losses).
It nevertheless lost to a hidden queen on g8, represented at that square in
only 1 of 32 search roots. Native source inspection confirms the truncation flag is
sticky across observations. Capacity pruning is therefore not the recorded
mechanism in this game. Direct full-support membership and counterfactual
survival remain unverified. [Private evidence and limits](../results/misty-private-castling-analysis-2026-11-04/untruncated-parent-loss.json).

Both workers were confirmed live. The partial Mac score is 4/7 (3W/2D/2L).
Linux timing scores are 7.5/20 conservative, 13.5/22 moderate, 11/21 aggressive;
all failures remain zero. Only moderate can still reach the 15-point screen
threshold, but every eligible registered game will finish. No candidate has
been selected or changed.

**November 4 16:26 UTC: timing remains isolated; support-attribution review recorded.**
The latest verified Linux snapshot (16:24 UTC) has **7.5/20 conservative,
13.5/22 moderate and 11/20 aggressive**, with zero failures. The worker remains
live; ten games remain before cohort selection. All timing arms still use frozen
Idle Budget with only their registered allocation profile changed.

The separate Mac solver screen has **3.5/5 (3W/1D/1L)**, zero failures, and its
sixth game running. These partial scores do not establish an improvement.
A [source and replay review](misty-support-attribution-2026-11-04.md) identifies
the current evidence limit: traces save search roots and support counts, but
not the complete retained support or exact guard samples. The first pair's
missing tactical replies therefore cannot be attributed specifically to pruning.
Earlier weighted/stratified sampling gates remain failed. A passive support
snapshot diagnostic is proposed, not registered or launched; both cohorts and
their source ownership remain unchanged.

**November 4 16:17 UTC: solver screen first pair split; both jobs verified live.**
The corrected-regret/private-castling Mac screen is **1/2 (1W/1L)**, with zero
failures; its third game is running. Neither first-pair game used emergencies.
In the win, the parent traded its queen for a knight after a hidden queen
recapture appeared in1of32logged roots. In the loss, the candidate's quiet rook
move allowed a hidden rook recapture absent from its32logged roots. The latter
move passed both optional guards; its final losing king move later had the
lowest sampled danger and highest sampled value among all legal moves.
These are specific sampled-support limitations, not proof that either complete
retained belief omitted the actual position or that another move would win.
[First game](../results/misty-private-castling-analysis-2026-11-04/first-closed-game.json),
[opposite-color loss](../results/misty-private-castling-analysis-2026-11-04/first-pair-loss.json).
The candidate remains unchanged through all24 games; its terminal audit is
preregistered and will wait for completion and the local compute slot.

The independent Linux timing cohort is **7.5/20 conservative,12.5/20 moderate,
11/20 aggressive**, all with zero failures. PID1805844 was present and running
at16:17UTC. Twelve registered games remain; no arm is selected. A read-only
source comparison found all54manifested native/Python source files match the
frozen Mac source, but no Linux repair build or timing validation is inferred
from source equality. No server upload or default change occurred.


**November 4 16:04 UTC: private-castling safety passed; fresh Mac screen launched.**
All eight capped safety games and the independent replay/identity audit passed.
The candidate had zero emergencies or forfeits, and its longest native solver
call was 1.52 ms. The parent had ten emergencies. The 6/8 capped score is safety
evidence only. Six corrupted identity/routing copies were rejected by the audit.
The unchanged candidate is now in a separate 24-game, full-length 180+2 Mac screen
against frozen Idle Budget, using fresh paired seeds2323101–2323112. Advancement
requires all24 games, at least15points and clean audits; no Linux strength or
promotion is established. [Safety report and screen](misty-private-castling-safety-2026-11-04.md).

The Linux timing cohort is still isolated on frozen Idle Budget; its last live
snapshot at15:59UTC showed conservative7.5/20, moderate12/19, aggressive10/18,
zero failures and the twentieth moderate game running. All72 remain required.


**November 4 15:45 UTC: private castling-history refinement passed preflight.**
All 29 sequential local processes passed: fourteen partition controls,
216 exact regret comparisons, six transactional rejections, default-off parity,
four Kuhn checks, four private-turn checks and four exact 98-world private-history
reconstructions. No hidden opponent rights or pieces enter the acting player's
information-set key. A separate eight-game safety study is running at 30+1 and
180+2 with fresh seeds; there is no strength result or Linux validation yet.
Both preceding failed wire studies remain preserved.
[Preflight evidence and limits](misty-private-castling-results-2026-11-04.md).

The unchanged Linux timing study was live at 15:48 UTC, waiting for host readiness:
conservative **7.5/20**, moderate **11/18**, aggressive **10/18**, zero reported
failures. In those 56 closed games, mean actual decision time was 1.61/2.65/3.02
seconds; successful extra belief recovery occurred on 1/2/7 turns, respectively.
These unequal, different game histories do not establish a causal timing benefit.
[Partial descriptive record](../results/misty-time-partial-review-2026-11-04/prefix-56-games.json).
All three screens continue unchanged; no candidate is selected.


**November 4 15:35 UTC: reach correction passed toy checks; wire failure identified an abstraction bug.**
The isolated native correction completed 24 processes, with 216 independent
regret comparisons, six transactional rejection cases, default-off native and
controller parity, four Kuhn convergence checks and four private-turn cost checks.
No playing-strength improvement is established. The first 15+0.1 stress game
failed the mandatory king-scan audit on both sides; that clock left only eight
milliseconds for a check requiring twelve. The subsequent fresh 30+1 study
retained the strict audit but forfeited its first candidate game at ply 38 when
the solver rejected unequal action sets within one information set. Both failed
studies stopped and remain preserved.

A bounded structural diagnostic found no conflicts in four earlier sample
contexts. Four separately registered queries at the failed private endpoint
then captured one conflict: identical modeled pieces/private observations,
different Black castling rights, and `e8g8` available in only one board. Independent
referee action sets agreed. The next bounded correction is to include the acting
player's own castling rights in the information-set key; it is not implemented yet.
No replacement strength games or default changes were made. The Linux timing
cohort continues independently on unchanged Idle Budget.
[Correction checks and first stress failure](misty-counterfactual-repair-results-2026-11-04.md),
[castling diagnosis and next design](misty-infoset-castling-2026-11-04.md).

**November 4 14:57 UTC: larger search failed its local screen; native reach discrepancy confirmed.**
The larger/deeper-search composition finished **14.5/24 (14W/1D/9L)** against
its early-scan-only Mac control, with zero technical failures or forfeits. It
missed the 15-point advancement threshold. The independent audit passed all
24 raw games and 1,567 input hashes; 12 corrupted-copy contracts were rejected.
All 1,261 candidate searched moves completed the early king scan. Optional
checks expired on 737 candidate turns versus 77 control turns. These different
trajectories do not identify the causal effect of those expirations.

The subsequent private repetition diagnostic passed 19 contracts and 1,089
queries across 20 development streams: 88 exact witnesses, the one declared
draw identified, and zero false predictions in the postgame audit. No policy
integration or strength claim follows. A separate 40-case native diagnostic
then confirmed that full-width regret updates include zero-opponent-reach
branches, with all 16 native controls passing. This supplies a concrete next
solver correction to isolate and validate; neither a corrected bot nor a new
playing-strength improvement is established. Linux timing remains a separate
running cohort. [Native evidence and next correction](misty-counterfactual-reach-results-2026-11-04.md).

**November 4 12:50 UTC: guard screen failed strength; search diagnostic passed; next local screen launched.**
The material-work optimization finished 11.5/24 (9W/5D/10L), below advancement,
with zero technical failures, forfeits or candidate emergency decisions. Its
1,225 candidate decisions and all 24 raw games passed the terminal review.
All ten losses ended with available belief and a completed risk table containing
no zero-risk action; this does not prove the positions were unsavable.

The separate 13-process cancellation diagnostic reproduced tree-capacity stops
in the earlier private-root context (0.17–0.19 seconds), and time-deadline stops
in the later context (4.86 seconds). Fixed-work parity passed. These were
re-rooted development tests, not exact historical replay or strength evidence.
The combined terminal audit retained 2,240 input hashes.

The registered independent Mac 24-game larger/deeper-search screen is now live,
using the already safety-tested composition versus the early-scan-only control.
Eleven existing schedule/scoring rejection checks and seven new reporting cases
passed before game one. No timing or material optimization is combined with it.
Linux timing continues separately: conservative 4/12, moderate 7/11, aggressive
6.5/12, all partial and without technical failures at this snapshot. No candidate
has met the multi-opponent Linux goal or been promoted.
[Guard result](misty-material-guard-scheduling-2026-11-04.md),
[cancellation evidence](misty-search-stop-2026-11-04.md),
[new screen](capacity-early-safety-2026-11-04.md).

**November 4: unchanged material-guard optimization entered a separate Mac screen.**
Its fixed-input, full-turn and eight-game wire safety gates already passed.
The new cohort runs 24 fresh balanced-color games against frozen Mac Idle Budget
at 180+2, with the normal 1,000-ply cap. The accounting gate passed 11 invalid-case
checks and the first game is live. Source/runtime pins, compute ownership and
six-GiB RSS supervision are active; no other local timed work may run alongside
it. This is local exploratory strength evidence, never pooled with Linux or
counted as meeting the Linux goal. Complete all 24 before deciding whether it
merits independent Linux validation. No combination with the failed belief
experiments or the live remote timing profiles.
[Local screen protocol and controls](misty-material-guard-scheduling-2026-11-04.md#independent-mac-full-length-screen).

**November 4 11:21 UTC: deterministic own-event fusion failed its local gate.**
The isolated optimization passed 1,414 small-support comparisons per arm,
129 interrupted cases per arm and 912 private replay endpoints, with zero
technical failures. It reduced dropped continuations but caused one additional
empty current endpoint in both repeats of a held-out history; none improved.
At that point it used 3.39 seconds versus the parent's one second. A sealed
postgame audit also found that the parent's one available board was not the
actual hidden placement, reinforcing that availability alone is not coverage.
No games or trace rerolls follow this failure. The Linux timing cohort remains
unchanged; its latest verified scores are partial at 2.5/6, 3/6 and 3.5/6 for
conservative, moderate and aggressive, respectively, with zero failures.
[Implementation, gate and replay limitations](misty-own-event-fusion-2026-11-04.md).

**November 4 11:03 UTC: larger retained belief failed its local usefulness gate.**
An isolated fourfold capacity increase passed 28 processes, six fixed-work
parity probes and 604 private replay endpoints, with zero technical failures.
It improved none of four held-out histories; both versions were already usable
at every endpoint there. On the development loss, the larger queue had 11 empty
turns in both repeats, versus 9 and 0 for the parent. The larger version kept
unfinished work alive but failed to produce current outputs, using about 50
seconds of total update work versus 14–15. This is diagnostic evidence of a
backlog cost, not a strength result. No games or rerolls follow this failed gate.
The running Linux timing cohort is unchanged.
[Protocol, results and limits](misty-belief-capacity-2026-11-04.md).

**November 4 10:40 UTC: material-guard local wire safety passed all eight games.**
All 540 decisions passed, with 953 immutable pins, zero technical failures and
a 1,000-world guard sample reached in every candidate game. Short-clock results
were 2.5/4 and capped normal-clock results 1.5/4; six of eight games drew at their
ply cap. These scores are not strength evidence and are not pooled with Linux.
The normal-clock loss had eight emergency moves after a previously truncated
belief finished empty, despite over 160 seconds remaining. It had accumulated
about 1.93 million continuation drops. This distinguishes retained-support loss
from deadline interruptions and confirms the optimization does not fix belief
exhaustion. The opt-in patch remains experimental; Linux validation and fresh
strength games have not launched. [Full wire evidence and remaining limitations](misty-material-guard-scheduling-2026-11-04.md).

**November 4: independent material-guard optimization passed local diagnostics.**
Deferring exchange evaluations during king-only ranking reduced SEE calls by
77.3% and aggregate guard time by 67.9% in 16 held-out fixed-input contexts.
All 18 completed decisions matched the frozen guard, and 11/48 short-deadline
pairs completed an extra check with no reverse case. The two development trades
did not improve. A separate 15-process full-turn integration passed two fresh
default-off/on parity seeds and four private development contexts; three whole
turns became faster with identical fingerprints, while the fourth did not.
These are mechanism/contract results, not stronger-play evidence. The flag is
off by default, no class or installed source was patched, and no games or server
uploads were launched. Preserve the V1 sandbox launch failure. Full-wire safety
and strength remain pending, behind current server ownership.
[Implementation, gates and limitations](misty-material-guard-scheduling-2026-11-04.md).

At 10:19 UTC the unchanged timing worker was live in moderate's second pair.
Full-game scores remained partial: conservative 0/2, moderate 1/2, aggressive
1/2, with zero technical failures. Complete every registered screen before
selecting a profile; the independent optimization is not combined with them.

**November 4 10:04 UTC: timing screens remain partial; first pair reviewed.**
Five full games have finished: conservative 0/2, moderate 1/2 and aggressive
0/1, with no technical failures in the worker audits. All 24 capped safety games
passed earlier. The unchanged worker is waiting for host admission before
aggressive's White game; all three complete 24-game screens remain required.
No profile has been selected.

The first conservative pair's sealed review covered 127 decisions and 3,365
logged root visits, following a 26-game/1,653-decision prefix audit. Black lost
after unfinished-empty belief updates and emergency moves. White never used an
emergency: its queen capture could be recaptured in 29/32 sampled boards, but the
optional material check expired. The following rook exchange had recapture in
all four current worlds and a completed guard. Missing information therefore
does not explain both losses. Neither recapturability nor this tiny sample proves
a better move or timing profile. Source inspection also identified potentially
wasted exchange calculations in the guard's preliminary king-only ranking;
separating that work is a documented future hypothesis, not a tested change.
[Pair analysis, source evidence and limitations](misty-time-allocation-2026-11-04.md).

**November 4: timing safety passed; full strength games are running.**
All 24 safety games passed independent review (1,526 decisions, 906 pins).
At 180+2, median candidate move times were 1.97/3.53/4.01 seconds for
conservative/moderate/aggressive, with no emergency decisions in those capped
games. The first full conservative game then lost, bringing it to 0/1; this is
far too early to rank profiles. Its final two turns had unfinished empty belief
outputs despite over 180 seconds on the clock. The two-second allowance allowed
0.85 seconds of recovery per turn, which produced no board; the inherited
emergency selector ignored a visible rook. This specific recovery/selection
failure is distinct from the short-clock inability to run extra recovery at all.
All 72 registered strength games continue unchanged; no candidate selected.
[Complete safety and first-loss evidence](misty-time-allocation-2026-11-04.md).

**November 4 08:57 UTC: all timing short-clock safety games passed.**
The independent closing audit passed 12 games/806 decisions with 735 pins and
zero technical failures. Conservative finished 1/4 with 26 unfinished-empty
emergencies; moderate 2.5/4 and aggressive 2/4 had none. These capped scores do
not enter strength selection. The first 180+2 safety game also passed with zero
candidate emergencies; the worker is live and continuing the registered
schedule. All full strength comparisons remain pending.
[Timing evidence](misty-time-allocation-2026-11-04.md).

**November 4: full historical risk review completed.**
All 72 games in the finished early/shield/captor cohort were reviewed, covering
6,821 decisions and 6,684 completed risk tables. Private tables were sealed
before postgame labeling. Three of 6,177 selected zero-estimate moves lost
immediately; 49 of 52 searched terminal exposures already had nonzero estimated
danger. A fixed minimum-risk/highest-value rule would avoid 13 immediate
exposures and introduce five, without simulating subsequent play. No stronger
policy is established. This supports retaining the risk signal and investigating
earlier search decisions, rather than treating final minimum risk as a solution.
The timing cohort remains unchanged. [Full evidence and limitations](misty-risk-calibration-2026-11-04.md).

**November 4: short-clock timing traces expose a reserve interaction.**
A read-only review passed all five fetched safety games and 353 private-wire
decisions. Conservative had 17 unfinished-empty emergencies across its two
losses. Every one had a turn allowance too small for the unchanged one-second
search reserve to permit any extra belief continuation. This explains why the
extension did not run, not whether more work would recover or win. Moderate's
two games and aggressive's first game drew at the 80-ply cap without emergencies;
these are different histories and not strength comparisons. Keep the registered
cohort unchanged and track this mechanism in the normal-clock games.
[Source-backed allocation analysis](misty-time-allocation-2026-11-04.md).

**November 4 08:35 UTC: timing diagnostics passed; safety is running.**
All 21 Linux processes passed; an independent read-only audit verified the
records against 715 pinned inputs, including all 561 cohort source/input hashes.
Three private contexts used identical work under different allowances; the
fourth used different durations but unchanged moves, with nonmonotonic iteration
throughput. These are mechanism checks, not strength evidence. Initial 30+1
capped safety scores are conservative 0/2 and moderate 0.5/1, zero failures;
aggressive has not started. No full strength games yet. The unchanged worker
continues through 24 safety games, then the three 24-game screens.
[Timing evidence](misty-time-allocation-2026-11-04.md).

**November 4 08:25 UTC: isolated Idle Budget timing cohort launched.**
At the user's request, compare conservative/moderate/aggressive clock policies
with 2/4/6-second ceilings against frozen Idle Budget's existing five-second
policy. All other bot settings stay fixed. The local V2 pilot passed 21 processes,
210 arithmetic cases and two default-off parity pairs. Three retained-private
contexts used the same subsecond work under every allowance; one used more
iterations with more time but chose the same move. No strength conclusion.
V1's roundoff-sensitive test failure is preserved; production policy did not
change. The separate Linux plan has 21 diagnostics, 24 safety games and 72 full
strength games. Job `sketch5-misty-time-allocation-v2`, PID1805844, was launched
after the predecessor's final96-game/7,710-decision audit passed and no running
or duplicate worker remained. Predecessor final scores were13.5/24 early,
10.5/24 shield and10.5/24 captor, zero forfeits; no arm advances.
The deeper-search preflight remains pending; these features are not combined.
[Protocol, timing table and evidence](misty-time-allocation-2026-11-04.md).

**November 4 08:05 UTC: cohort cannot advance; finish the registered schedule.**
The live worker reports early 12.5/22, shield 9.5/22 and captor 10.5/23,
67/72 strength games complete with zero failures. None can reach 15/24.
An independent ledger audit passed all 90 fetched games (24 safety, 66 strength),
including 7,309 private-wire decisions, commands, clocks and host admission.
The next deeper/32K-search composition has a conditional 24-game parent screen
registered and a passing scoring harness, but its Linux preflight remains
unlaunched while the cohort owns the source lock. Preserve the failed V1 harness
startup (wrong Python environment); V2 uses the pinned interpreter, with no bot
change or game reroll. [Evidence and next gates](capacity-early-safety-2026-11-04.md).

**November 4 UTC: early scan/larger-search composition passed local safety.**
All 21 processes passed; independent review verified 846 pins and 47 overlay
files. Four private contexts repaired missing scans, and all 123 searched moves
in four fresh 32-ply wire games had complete early tables. Zero forfeits; five
unfinished-empty emergencies remain. Normal-clock candidate median time was
4.568 seconds versus 1.721 for the early-only control. Later optional checks
still expired on some moves. A separate 31-process Linux preflight is prepared,
not uploaded or launched. [Full report](capacity-early-safety-2026-11-04.md).
The additional 48-game audit passed 4,692 decisions; across all 61 fetched games,
24/25 losses ended on searched moves, one on an emergency. This shifts attention
from emergency selection alone toward decisions with available current belief states.
Live status at 07:43:03 UTC: early 12.5/20, shield 9.5/22, captor 10.5/21;
63/72 complete, zero failures. The existing cohort remains unchanged and live.

**November 4 UTC: larger-tree mechanism passed; wire safety failed.**
Eighty-nine locked local processes on all 28 saved private contexts passed with
833 pins: the 32K composition used 4.09 times as many nodes as the 8K composition
at the same five-second cap. Ten moves changed, but no quality improvement was
established. A separate fresh four-game safety protocol stopped after its first
32-ply draw: zero forfeits, but mandatory king scans missing on 16/16 candidate
and 15/16 parent decisions. At a 180 ms allowance, search leaves only 8 ms while
the scan requires more than 12 ms to start. The failure is preserved; no other
games launched. Next is a separate early-scan/deeper-search composition, without
relaxing the failed gate. [Report](tree-capacity-2026-11-04.md).
Live Linux status at 04:54:11 UTC: early 7/11, shield 2.5/10, captor 6/12;
33/72 strength games reported complete, zero failures, no selection.

**November 4 UTC: deeper search/refinement implemented; no games admitted.**
Sixteen locked local processes with 775 pins verified the composition's depth
and refinement behavior, but its gate failed because standalone refinement did
not activate in a below-cap control. The original gate stays failed. Eight fresh
deadline-only processes passed with 777 pins: the combination used 4.98 seconds
and about 37,000 updates versus the parent's 0.42 seconds and 320–384 updates.
Moves remained identical. The final king scan completed, but the later
catastrophe pass expired unchanged, exposing a budget-allocation tradeoff.
No Linux validation or game-strength claim follows. [Report](deep-refinement-2026-11-04.md).
Fetched cohort progress at 04:30:43 UTC: early 6/10, shield 2.5/10, captor 5/10;
30/72 strength games complete, zero failures. All candidates remain unselected.

**November 4 UTC: fresh likelihood advisory passed its availability pilot.**
Sixteen locked local processes and 771 pins passed. Two fresh 64-ply fixed-work
games produced 28 valid nonuniform private posteriors, with zero forfeits or
emergency moves. The true board was represented in only 20/28 sampled forecasts;
immediate king-risk Brier improved 0.27%, a descriptive result from one seed pair.
No model influenced play and no strength claim follows. All prediction/posterior
seals and parent/off/on decision fingerprints passed. [Report](likelihood-shadow-2026-11-04.md).
Fetched Linux progress at 04:20:26 UTC: early 4/8, shield 2.5/10, captor 5/10;
28/72 strength games complete, zero failures, waiting for host readiness.

**Completed: fixed opponent prior improved prediction but failed coverage.**
All 44 local processes and 767 source pins passed integrity. Across 120 scored
private-history queries from 19 seed groups, the unchanged visible-board model
reduced observation log loss 16.2% versus uniform states and 16.6% versus uniform
moves. Both opponent families and Brier scores improved; paired bootstrap lower
bounds were positive. One query exhausted all support after our own move and
observation, so the no-empty-forecast gate failed. Its all-OTHER output is an
unsupported forecast, not evidence of certainty. No integration or games follow.
These historical development predictions do not establish strength or posterior
calibration. [Report and concrete examples](observation-prior-2026-11-03.md).
At 04:02:35 UTC November 4 the unchanged Linux worker/PID 1500034 was live:
early 4/8, shield 1.5/8, captor 5/8, zero failures, 24/72 strength games complete.

**Completed: continuation-evidence diagnostic failed historical activation.**
A two-world fixture reproduced, for both colors, that the bounded Misty
enumerator can retain hypotheses where the local referee would already have
ended the game. But filtering after our own moves removed zero of 1,144 endpoints
in 48 historical queries. Every actual board was present and retained. All 19
processes and 706 source pins passed integrity; no integration or games followed.
Forty-seven chosen moves already had zero risk in their recorded support; private
observation filtering removed the remaining case's risk. This does not test
opponent-transition or cumulative filtering. [Report](continuation-evidence-2026-11-03.md).
At 03:48:26 UTC November 4 the unchanged Linux worker/PID 1500034 was live:
early 4/8, shield 1.5/8, captor 3.5/6, zero failures, 22/72 strength games complete.
All partial results remain unselected.

**Completed: corrected sampler failed its fresh utility gate.** Nine local
processes passed integrity on eight unused source seed groups, 1,435 private
worlds, 50,842 move/world values and 256 actual timed samples. Mean scalar
selection error fell 29.9%, but only three cases improved; five tied at zero
error. The required five improvements were not met. Both 256-world proposals
timed out on all 32 repeats; the six smaller pools always completed. About 42.7%
of the observed error reduction came from a never-applied case and is sampling
variation, not a stratification effect. No gated wire or strength games launched;
no thresholds changed or failed cases rerolled. The next bounded question is
whether a fixed private-observation opponent model predicts the next observation
better than uniform successor states; it needs its own protocol before testing.
[Full result and limitations](balanced-root-sampling-2026-11-03.md).
At 03:29:46 UTC November 4, the existing Linux job/PID 1500034 was verified live:
early 3/7, shield 1.5/6, captor 3.5/6, zero failures, 19/72 strength games complete.
The worker was waiting for host readiness before its next game. Its source
ownership and fixed cohort remain unchanged.

**Correction: V1 sampler's unlaunched Linux preflight withdrawn; V2 correctness passed.**
The previous uniform-inclusion claim did not cover content-dependent scoring
deadlines: completed pools supplied stratified roots, while failed pools supplied
an independent uniform sample. Exact enumeration showed 37.5% inclusion for one
board instead of the intended 25%. The separate V2 draws both successful and
timeout roots from the same uniform proposal pool and fixes that branch before
independent final randomness. All seven local checks passed, including real-score
interruptions, complete-scoring cancellation and default-off parity. This proves
the tested sampling correction, not useful overhead or stronger play. Fresh
private-history utility/cost and wire gates precede any new Linux protocol.
All prior results remain; no candidate defaults or remote sources changed.
[Evidence and corrected scope](balanced-root-sampling-2026-11-03.md).
At 03:10:42 UTC November 4, the existing worker was still live: early 2/6,
shield 1.5/4, captor 3.5/6, zero failures; all 24 safety games remain clean.
Those 16 of 72 strength games are partial and do not authorize selection.

The entries below are dated historical results. In particular, V1 safety passing
does not establish unbiased deadline-conditioned root sampling.

**Completed: sampler deadline/wire safety; Linux preflight prepared.** Six local
processes passed real partial-score cancellation and four capped wire games
(129 plies), with no forfeits or clock/protocol errors. The original uniform
roots survived both interruptions. Two proposals applied; five eligible normal
White turns hit the scoring deadline and retained uniform roots. This exposes a
cost limitation absent from the small-support diagnostic; settings stayed fixed.
Five additional harness processes rejected corrupted gate/telemetry evidence.
The separate 19-process Linux preflight is registered but has not been uploaded
or launched while the current cohort owns source/compute.
[Details and limits](balanced-root-sampling-2026-11-03.md).

**Partial Linux strength results, with all 13 closed games independently audited.**
At 02:54:34 UTC November 4, the same worker was live: early-only 1.5/4,
shield 1.5/4, captor 3/5, zero failures; all 24 prior safety games passed.
The separate audit covered 1,275 decisions. All six losses ended on searched
moves already minimizing sampled immediate king risk. One zero-risk override
still lost against a hidden queen. These endings motivate studying belief
coverage/weighting, not simply a stronger minimum-risk rule. No selection,
threshold change or causal strength claim from this partial cohort.
[Private-history ending review](early-guard-safety-review-2026-11-03.md).

**Completed: equal-size action-gap sampler passed its local gate.** Thirteen
processes passed on eight previously unused source seed groups, 1,359 private
worlds and 35,755 move/world scores. Estimated scalar decision error fell 39.6%
(0.002718 to 0.001641), improving seven of eight cases. All 32 actual sampler
calls completed in 33–129 ms; default-off and injected-abort controller parity
passed. This is diagnostic evidence, not game strength. The default-off feature
keeps uniform marginal inclusion, 32 roots and an atomic uniform fallback; it
never prunes persistent belief. [Implementation, evidence and limits](balanced-root-sampling-2026-11-03.md).
At 01:29:34 UTC November 4, the existing Linux worker was live with all 24 safety
games clean, early-only at 1/1 strength points, shield/captor at zero completed
strength games, and zero failures. No sampler upload or new remote job; that
cohort still owns the source lock.

**Completed: action-gap sampling diagnostic; extra weighting failed its gate.**
All 13 local processes passed integrity checks on 12 different source games,
2,681 private retained worlds and 95,246 move/world evaluations. Estimated
surrogate decision error fell from 0.002837 for uniform roots to 0.001261 for
plain action-gap stratification; extra weighting gave 0.001365 and missed its
required gain over plain stratification. Neither was integrated. The next bounded
question is equal-mass stratification with uniform marginal inclusion, on new
histories and under the actual turn deadline. [Method, limits and examples](action-disagreement-sampling-2026-11-03.md).
At 01:17:52 UTC November 4, the same Linux job was live with 23/24 clean safety
games, zero failures and zero strength games; its remaining safety game was
waiting for host admission. The current candidates stay frozen.

**Completed: unified opponent-interface and scoring harness.** All 13 local
processes passed, covering five exact frozen commands, balanced schedules,
failure/18-point accounting and 731 decisions from 12 saved games. Corrupted
private inputs, clocks and early-risk metadata were rejected. This is tooling
validation, not strength evidence. The sandbox-blocked first attempt is preserved;
the unchanged V2 ran with the required priority/memory-monitor permissions.
At 01:08:10 UTC November 4, the existing Linux job was live with 16/24 clean
safety games and zero strength games. No new cohort or candidate was bound.
[Report and limitations](early-guard-safety-review-2026-11-03.md).

**Running: all 12 short-clock safety games passed; normal-clock safety started.**
At 01:01:57 UTC November 4, the same Sketch5 job/PID 1500034 was verified live:
13/24 safety games completed, zero failures, zero strength games. Short-clock
scores were early 2.5/4, shield 2.5/4 and captor 1/4; these are not strength
estimates. Ten fetched closed games passed an independent audit. Two captor losses
had 14 and 17 consecutive unfinished-empty emergency turns despite correct
fallback execution. The cohort stays unchanged. A five-opponent validation roster
is prepared with exact flags and 248 local source hashes checked; it cannot launch
or select a candidate. [Safety review and roster](early-guard-safety-review-2026-11-03.md).

**Completed: distinct-root danger sampling also missed its mechanism gate.**
The structurally corrected sampler passed its contracts and 12 separate historical
positions (1,890 worlds). It reduced scalar exposure-estimation variance by 5.84%
versus uniform distinct roots, but by only 0.068% versus plain stratification;
7/12 cases improved. No danger sampler was integrated or tuned. These are local
diagnostics, not strength scores. [Report](danger-weighted-sampling-2026-11-03.md).
At 00:52:39 UTC November 4, the existing Linux cohort was verified live with six
clean safety games reported and zero strength games. Five closed games were
independently audited. The captor arm exercised two emergencies and one shield
override in its first game; search resumed on the following turns. No win-rate
claim follows from these short-clock checks.


**Completed: static danger-weighted sampling diagnostic.** Twelve historical private
positions reproduced894 retained worlds and all their legal-action risk counts.
Stockfish-weighted sampling with replacement reduced exact exposure-estimation
variance by2.25% on average, improving6/12 cases; its10% and8/12 gate failed.
Duplicate draws also lost substantial efficiency against32 distinct roots. This
is mechanism evidence, not strength. No sampler was integrated. The next
structural design preserves distinct roots with explicit stratum weights and
requires separate histories and solver integration checks. [Report](danger-weighted-sampling-2026-11-03.md).
At00:45:23 UTC November4, the existing Linux early-guard cohort was verified live:
three clean short-clock safety games reported, zero strength games.


**Stopped: Linux shield/captor cohort failed its first safety audit.** All 10
preflight processes passed. The first short-clock game (shield Black, 1771101)
drew at the 80-ply cap with no forfeits or clock anomalies. At ply 53 its mandatory
independent king-risk scan was incomplete, so the unchanged audit rejected the
game and the runner stopped: **1 attempted safety game, 0 clean safety games,
0 strength games**. Job `sketch5-misty-fallback-knowledge-screens-v2` is terminal.
Do not resume it or reuse its seeds. An isolated default-off repair will test
computing the same risk table before search, charging it to the same turn budget.
[Evidence and protocol](fallback-live-local-diagnostic-2026-11-03.md).

**Running: new three-arm cohort after passed early-scan preflight.** All nine remote
processes passed independent auditing. The 41 candidate searched decisions had
complete risk tables; 17 other decisions were unfinished-empty emergencies.
The scheduling repair does not recover belief support. Both fallback compositions
passed 15 local checks; the three-arm, 96-game schedule harness passed.
`sketch5-misty-early-guard-screens-v1` is registered for 15 Linux composition checks,
24 safety games and then 72 strength games (24 each for early-only, shield and
captor against frozen idle-budget Misty). PID 1500034 was verified live with its compute
lock and host admission active. The15 Linux composition checks subsequently
passed, and the first safety game is awaiting admission; zero strength games. Historical
durations suggest roughly 7–8 hours plus extra host waiting. No strength scores
or default changes. See the linked report above.

**Completed: four local normal-clock diagnostics, no emergency activations.**
Shield scored 1/2; hidden-captor scored 0.5/2 against their searching parent.
All four clocks/protocol audits passed; neither emergency feature activated.
These games therefore do not establish emergency efficacy or arm strength.
An independent reconstruction of the shield loss matched all 781 states and risk
counts, with the actual state retained: promotion looked safer across modeled
states, while only g7–g6 escaped the real queen attack. This motivates a separate
opponent-likelihood investigation; no candidate changed. See the
[report](fallback-live-local-diagnostic-2026-11-03.md).
At 23:30 UTC Sketch5 load/CPU pressure were within snapshot limits and no research
job was live. The separate registered Linux preflight awaits transfer/admission;
new Linux safety and strength games remain 0/16 and 0/48. Defaults unchanged.
Update at23:40 UTC: preflight job845528 is live; its first4 checks completed and
it is admitting the parent-parity check. No cohort game job has launched. A local
opponent-information probe passed15118 transition checks with91 exact deductions
but did not change the selected loss's modeled risk ordering; it stays unintegrated.

**Completed: location memory failed usefulness; match harness passed.** The
[report](location-memory-local-research-2026-11-03.md) records a corrected rook
inference, 5,233 generated transitions and 1,020 correct historical fact snapshots.
Only two of 356 emergency turns had an applicable retained hidden fact; neither
changed the parent's safe move. No memory integration follows. A separate audit
explains all 16 remaining immediate exposures. The two earlier shield/captor
candidates remain frozen, with a registered 64-game Linux schedule and five passed
local harness processes (four short wire checks, 48 decisions, 60 prior emergency
decisions audited). New Linux strength games: **0/48**. The Linux preflight is
unlaunched. At 23:01 UTC Sketch5 had zero live research jobs but load 351.48 and
CPU pressure 24.28%, above 192/10%. All local jobs completed; defaults unchanged.

**Completed: hidden-captor locations passed the next local gate.** The
[report](hidden-captor-local-research-2026-11-03.md) records 421 correct historical
location/type-set deductions and three additional immediate-capture avoidances
in three validation histories, with zero new exposures. All 24 controller checks
passed. Branches showed two kings surviving to the cap instead of immediate loss,
but three losses were only delayed. A bad synthetic EP fixture is preserved and
was corrected with a fresh seed; the candidate never changed. No strength claim.
A separate Linux preflight is registered and unlaunched. At 22:45 UTC load 355.69
and CPU pressure 17.05% remained above 192/10%. All local jobs completed.
Next bounded question: retain a hidden captor's exact location when a different
visible enemy mover proves it stayed put; do not assume stationary hidden pieces.
Defaults, frozen bots and paused automations remain unchanged.

**Completed: quiet king shields passed local mechanism and integration gates.**
The [new report](king-shield-local-research-2026-11-03.md) covers all 356 emergency
decisions from 208 histories. Preserving king blockers avoided two additional
immediate captures in two separate validation histories, with zero new exposures;
three correlated development errors were also corrected. All 16 final controller
checks passed, including unchanged healthy searches, both deadline paths and
official wire checks. Two harness failures are preserved with fresh-seed repairs;
the candidate did not change. Branching continuations showed one tactical save,
two merely delayed losses and one slower attack. This is not strength evidence.
Next: separately design one-turn knowledge of a hidden captor's location/type
possibilities; the continuation exposed a discarded occupancy fact after capture.
Linux validation still needs its own protocol and available capacity. At 22:30 UTC
Sketch5 had no live research jobs but load 549.11 and CPU pressure 44.46%, above
the 192/10% limits. All local jobs finished; defaults and automations are unchanged.

**Completed: capture facts were correct but did not change emergency decisions.**
The 108-history diagnostic checked 49 inferences and 143 added square facts with
zero false facts, but changed none of 132 emergency choices; usefulness failed.
The [follow-up audit](capture-facts-emergency-review-2026-11-03.md) found a concrete
regression in the existing private emergency heuristic: Ne8-d6 exposes Kg8 to a
hidden queen in three recorded turns from one game. The visible-information
heuristic misses the knight's role as a shield against unknown sliding attacks.
Next: a separately specified king-ray exposure feature, tested independently of
the failed fact extension. No candidate integration or new strength games.
All local jobs completed. At 22:06 UTC Sketch5 had no live research jobs; load
623.50 and CPU pressure 31.55% still exceeded 192/10% limits. Goal remains active.

**Completed: exact state reuse did not improve recovery.** Full-set and
interruption checks passed. After preserving a reader failure and an incorrectly
scoped newest-checkpoint probe, the corrected traversal measured 49–70% repeated
lookups in four of five histories. The matched test still restored only 1/24
empty-main decisions in every arm. Bounded recovery's earlier 7/24 did not
replicate with fresh recovery seeds on the same inputs. No integration or strength
games. See the [report](state-reuse-recovery-local-research-2026-11-03.md).
All jobs finished. At 21:55 UTC Sketch5 had no live research worker; load 518.65
and CPU pressure 45.01% remained above 192/10%. Next: review emergency decisions
and the older approximate backup mechanisms before investing in another full
history reconstruction speedup. The goal remains active and unverified.

**Completed: frozen failure fixtures and reachability pruning.** Fifteen private
histories produced five natural depletion episodes and 24 empty-main decisions.
On identical sealed inputs, the new reachability filter recovered 1/24 decisions,
unchanged from strict DFS; existing bounded recovery restored 7/24. Correctness,
provenance and timing checks passed, but the efficacy gate failed. Millions of
impossible nodes were pruned without reaching an older viable checkpoint in time.
The [report](reachability-recovery-local-research-2026-11-03.md) preserves all
results and the post-decision coverage audit. No default or strength claim changed.
Next: measure repeated reconstruction subproblems before testing safe state reuse.
All local jobs completed. At 21:32 UTC Sketch5 had no live research jobs; load
613.72 and CPU pressure 53.68% still exceeded 192/10% admission limits. The goal
is active after resumed local research, but fresh Linux strength evidence remains
missing. Both automations remain paused.

**Completed: strict replay, fair checkpoint scheduling and tactical validation.**
The isolated Rust replay cursor passed its repaired V2 preflight. In eight local
private histories, strict serial replay recovered 2 empty-main decisions versus
32 for bounded recovery; its evaluation gate failed. A separate fresh-seed
development batch with fair checkpoint service recovered 3 versus 4 (evaluation
portion 0 versus 1), also failing. Source histories were reused for that new
structural hypothesis; the batches are not independent strength evidence.
The conservative guard changed 1 of 647 eligible saved decisions from 48 other
games and avoided no additional immediate king losses. All integrity checks
passed; no candidate was installed and no strength games launched. Full results,
failed preflight evidence and the checkpoint-starvation explanation are in the
[new report](dfs-recovery-local-research-2026-11-03.md).
Next: freeze exact private failure/checkpoint fixtures before comparing further
reconstruction methods. All local jobs from these protocols have finished.
The last remote status check at 20:16 UTC found no live research workers;
remote host pressure was not resampled and the older capacity numbers below
are historical, not a current admission decision. Both automations remain paused.

**New local mechanism work completed after the capacity block.** The user
authorized local simulations while Sketch5 is occupied. Persistent checkpoint
replay restored support for 18 of 32 empty-main decisions across eight recorded
private histories, versus 11 for restarting. Its evaluation-only gate failed:
one recovered history where two were required. Three selected one-second Misty
searches completed, but one exposed an overly restrictive confidence guard.
A conservative small-subset tactical rule repairs that known example in an
offline table replay; it has no independent validation and is not installed.
No strength games or remote jobs launched; remote capacity was not rechecked.
See the [full report](checkpoint-recovery-local-research-2026-11-03.md).

**Goal blocked on shared Sketch5 capacity (18:54 UTC).** The same admission
blocker was verified across three goal turns. Earlier turns completed local
repair and harness work; that preparation is now finished. Latest load is 653.1
against 192, CPU pressure 44.87% against 10%, and no research worker is live.
The [blocked audit](../results/misty-resilience-review-2026-11-03/capacity-blocked-audit-v1.json)
records all three checks and the actual goal status was set to blocked. No Linux
strength games ran, and the >=18/24 multi-opponent objective remains unproven.
After capacity changes, resume from the corrected resilience preflight V2;
keep its limits, frozen artifacts, failed shadow gate and stopped original100.

**Completed: repair match harness and six local wire games.** All 72 accepted
moves passed startup, both-clock, legal-action, private emergency and guard
contract checks. Each 20+0.2 game stopped at 12 plies; these are integration checks,
not strength results. The [registered selection cohort](../benchmarks/plans/sketch5-misty-resilience-screens-2026-11-03-v2.json)
contains three independent arms, each with eight safety games and 24 full games
against the frozen idle-budget parent. No early selection or automatic promotion.

The unexecuted Linux preflight V1 had an invalid dependency on a failed unrelated
depth study. V2 verifies that study's reviewed terminal failure and absent process;
it does not require its success or relax host gates. The amendment checks passed
without replaying the six completed wire games. See the [repair report](misty-resilience-repairs-2026-11-03.md).
At 18:51 UTC no research job was live; load 537.3 and CPU pressure 36.21% still
exceeded 192/10%. Neither Linux preflight nor strength games has launched.

**Implemented and locally checked: private emergency scoring and evidence-gated
commit guards.** The [repair report](misty-resilience-repairs-2026-11-03.md)
records ten passing regressions, six full-controller probes and all 81 historical
emergency turns (maximum 0.824 ms scoring locally). Disabled behavior matches the
parent exactly, and interrupted search retains its completed iteration-64 policy.
The first development version missed final guard-output telemetry; V2 corrects it
and passes the existing decision audit. This is mechanism evidence, not strength.

The independent 4,096-board backup failed both preregistered historical targets
and is excluded, with no seed reroll. Linux preflight is prepared but not launched:
at 18:29 UTC Sketch5 had no research jobs live, load 595.8 and CPU pressure 54.04%,
above unchanged 192/10% admission limits. No new games, uploads or default changes.
The revised goal requires fresh >=18/24 results against the incumbent and other
strong stored opponents; the stopped original 100-game run stays stopped.

**Completed: requested 60-game gameplay review (17:36 UTC).** The
[new report](misty-v1-sixty-game-review-2026-11-03.md) inventories all 2,284 saved
candidate decisions, every loss/draw ending and all emergency episodes across
the 20+20+20 evaluation. It distinguishes this coverage from the previous
selected-case deep dives and from unperformed counterfactual game analysis.
The emergency policy ignores visible threats by selecting the alphabetically
first legal move. Separately, 11 guard changes increased risk on the completed
independent table; six were corrected and five survived. A concrete loss replaced
queen promotion with a king move having both greater sampled risk and worse
recorded value. The recommended next experiments are isolated private-information
emergency selection and final guard arbitration. No candidate was changed and
no games launched; the descendant-search hypothesis remains separate.

**Goal blocked on Sketch5 capacity (16:55 UTC).** Three consecutive goal turns
verified the same external capacity blocker after completing the local mechanism
and interruption diagnostics. No research job is live. The latest sample reports
load 556.5 against 192 and CPU pressure 47.42% against 10%. The
[blocked audit](../results/misty-v1-opponents-review-2026-11-03/descendant-capacity-blocked-turn3-after-interruption.json)
preserves all three checks. Resume with a fresh Linux validation protocol and
unused seeds after capacity returns; retain the failed V1 and unchanged limits.
The original 100-game run remains stopped, and nothing has been submitted.

**Completed: separate Mac interruption diagnostic passed (16:46 UTC).** All eight
fresh probes retained a completed, legal policy at the existing 8192-node limit
or an injected search deadline. All guards completed, and the independent
[completion audit](../results/misty-v1-opponents-review-2026-11-03/macos-descendant-interruption-completion-v2.json)
passed. The enabled deeper search reached the node cap after 256 completed
iterations in both capacity cases; its parent completed 352 and 384. This exposes
a depth-versus-solving-work tradeoff, not a strength improvement. Every probe
still selected `d7d5` in the single tested private-history position.

The first interruption attempt is preserved as an infrastructure failure: the
sandbox denied the process-memory monitor before any comparison completed.
Version 2 used fresh seeds and the permitted execution context, retaining the
same monitor, candidate and gates. No games ran. Injecting the search deadline
left the final five-second commit deadline intact, so these results do not
validate a real exhausted turn with only 150 ms left. Linux controller and
strength validation remain pending. See the [interruption study](misty-descendant-search-2026-11-03.md#local-interruption-diagnostic).
At 16:51 UTC a fresh read-only Sketch5 check found no live jobs, load 593.7
against the 192 limit, and CPU pressure 43.06% against 10%. No retry was launched;
the [resource snapshot](../results/misty-v1-opponents-review-2026-11-03/descendant-host-after-macos-interruption-v2.json)
is retained with the completed local audit.

**Completed: separate Mac mechanism diagnostic passed (16:33 UTC).** All 13 setup
and diagnostic processes exited 0, including six configuration tests and six
fixed-work solver probes. With identical 302-world private inputs and the same
32 sampled roots, the disabled feature matched its parent exactly. The enabled
feature expanded at depths 4 and 6 versus the parent's depth 3; failed leaf
selections fell from 5 and 4 to zero. Both versions still chose `d7d5` in both
cases, so this demonstrates the mechanism, not better play.

The [independent output/provenance review](../results/misty-v1-opponents-review-2026-11-03/macos-descendant-completion-review-v1.json)
passed all 164 source hashes, binary hashes, input/root identity, visible-square
compatibility, legal normalized policies and the attempt ledger. No games ran;
Linux controller, safety and strength validation remain required. The local
worker exited and released its lock. See the [local diagnostic scope](misty-descendant-search-2026-11-03.md#separate-local-correctness-diagnostic).
Sketch5 was rechecked afterward at 16:37 UTC: load 471.2 and CPU pressure 28.06%
still exceed the unchanged 192/10% limits. No Linux retry was launched.

**Compute unavailable; no research jobs running (13:16 UTC).** Three consecutive
goal turns verified the same capacity blocker. The latest read-only sample shows
load 424.5 versus the 192 limit and CPU pressure 32.49% versus 10%. The candidate
and diagnostic are ready, but runtime validation requires external host capacity.
The [blocked audit](../results/misty-v1-opponents-review-2026-11-03/descendant-compute-blocked-audit-v1.json)
records the evidence and restart requirements. Preserve the failed version and
use a fresh protocol and seeds after availability returns; keep all limits.

**Stopped before comparisons: descendant-search host admission expired.**
At 13:10 UTC the worker exited 1 after 44 ineligible host samples; the independent
[stop review](../results/misty-v1-opponents-review-2026-11-03/descendant-preflight-host-stop-review-v1.json)
verified the terminal process, sole completed attempt, raw admission calculations
and unchanged local pins. Six entrypoint/configuration tests passed, but zero
controller comparisons, solver comparisons or games ran. This is an infrastructure
stop, with the candidate mechanism still unvalidated. Preserve the attempt; a
fresh version with fresh seeds requires observed host availability and unchanged
resource, admission and mechanism criteria. No new run has been launched.

The opt-in candidate changes
only `kluss_k` from 2 to `None` on the completed idle-budget parent. It keeps the
native runtime, belief and root limits, clocks, evaluator and guards. Eleven
sequential remote processes check the entrypoint, default-off parity and deeper
expansion on identical private input and sampled roots. That full preflight is
still incomplete; no strength games are authorized by this diagnostic. See the
[protocol and design](misty-descendant-search-2026-11-03.md).

**Completed: idle belief budget scored 19/24 against the frozen Linux incumbent
and 15/24 against its Misty parent.** Both exploratory screen thresholds passed;
the separate 20/24 goal was missed. The paired 95% intervals were 66.7–91.7%
and 43.8–79.2%, respectively. The parent interval includes 50%, so a reproducible
improvement over that parent remains unproved.

All 56 attempts (eight safety, 48 strength) passed independent replay and terminal
ledger audits, with zero forfeits. The worker exited 0 and was verified absent.
Across 2,208 strength decisions, 26 extension calls recovered current support
seven times; 51 emergency decisions remained. All 19 incumbent points came from
games without extension activation, so that score cannot be credited to the
feature alone. The original 100-game run stays stopped. No default or submission
changed. See the [completed study and replay findings](misty-idle-budget-results-2026-11-03.md).

**Completed: the search-depth diagnostic reproduced the suspected restriction.**
After the timed cohort released the locks, the registered diagnostic ran once on
the frozen runtime. Four abstract fixtures and a 157-node native tree passed.
The current filter excludes tested descendants from depth four onward; clearing
it restores deep-leaf selection. This is a semantic result, not playing-strength
evidence. The next bounded hypothesis is a controlled descendant-search
comparison with unchanged roots, clock and node limits. It needs its own
preregistered validation; no strength run follows automatically. See the
[semantic study](misty-kluss-semantics-2026-11-02.md).

**Incumbent evaluation stopped at the user’s request: 16/20 points.**
The balanced first20 games were15W/2D/3L. One game was already underway;
its draw is retained, making the complete retained total16.5/21 (15W/3D/3L).
There were zero forfeits and zero emergency decisions. The worker stopped at an
inactive game boundary; exit-2 is the requested SIGINT, not a bot failure.
The old100-game protocol remains incomplete and will not resume automatically.
The independent final ledger audit passed, including unchanged inherited evidence
and all seven new games. One pre-search opening-book move required a book-aware
auditor; its exact frozen entry was verified using only the private observation.
The original failed audit remains preserved. No bot change was made.
See [the shortened evaluation and opponent plan](submission-v1-short-evaluation-2026-11-03.md).

**Completed: 10.5/20 against auxiliary recovery and 12/20 against earlier Misty.**
The unchanged candidate scored 10W/1D/9L against auxiliary recovery and 11W/2D/7L
against earlier Misty, with zero forfeits. All four preceding smoke games passed.
The remote worker completed with exit 0 and was verified absent on November 3.
The independent [terminal audit](../results/misty-v1-opponents-review-2026-11-03/terminal-cohort-audit-v1.json)
passed all 44 attempts: exact schedule, commands, raw private inputs, both clocks,
host admission, provenance and score accounting. It counted 1,625 candidate
decisions and 81 emergencies in the 40 strength games. The auxiliary opponent
used 66 fallback decisions; earlier Misty made five emergencies. These are
different policies and their counts are not directly comparable quality metrics.

The planned provisional-v1 criterion was at least 12/20 against each opponent;
the auxiliary pairing missed it. There is no export, upload or default promotion.
The stopped incumbent result remains 16/20, with the extra underway draw retained
separately. It does not establish superiority against the stronger opponent pool.
The postgame native rules audit completed successfully: 6,478 actual-successor
checks across all 44 recorded games, zero mismatches, plus four controls.
Independent result-coverage review passed. This checks one-ply compatibility,
not survival of the actual history in a capped belief. The conditional retention
locator also completed successfully. In the selected development game, the actual
position survived through ply 18, disappeared at the first 262,144-board output
truncation at ply 20, and never returned before the set emptied at ply 38.
All 20 replayed decision endpoints matched the original counts, history digests
and recorded roots, with complete enumeration and no dropped continuations.
This isolates retention loss in this example; it does not establish how often it
happens or show that a different retention policy would win. Neither diagnostic
changes the candidate or runs more strength games. See the
[retention completion review](../results/misty-v1-opponents-review-2026-11-03/retention-locator-completion-review.json)
and the
[rules audit](../results/sketch5-misty-belief-rules-audit-2026-11-03-v1/summary.json).

Across the completed 40 games, the 11 games containing candidate emergencies
scored 1/11; the other 29 scored 21.5/29. These are descriptive, confounded
associations, not an estimate of gains from fixing fallback. All outcomes remain
in the official scores. See the
[completed outcome analysis](../results/misty-v1-opponents-review-2026-11-03/completed-outcome-summary.json).

The private replay review of the first 19 games found an emergency choice that ignored a visible rook
attacking the king (parent 1643104 White, ply 96). All 13 emergencies had zero
current worlds: ten had unfinished enumeration, while three had completed an
empty bounded enumeration. Another game recovered from zero worlds on its next
turn and won, so these are not uniformly permanent failures. The
[recorded review](../results/misty-v1-opponents-review-2026-11-03/private-emergency-review-through-19.json)
is diagnostic evidence only. It does not change the candidate, justify tuning on
the partial scores, or prove that an alternative move would win.

The twentieth game (parent 1643105 White) adds a distinct persistent failure:
23 consecutive emergency choices after the bounded belief becomes empty at ply
38. Enumeration is complete throughout, each decision takes less than 1 ms,
and 150–194 seconds remain on the clock. The set had previously been truncated;
more time for unfinished updates alone cannot repair this completed-empty episode.
See the [private trace review](../results/misty-v1-opponents-review-2026-11-03/private-persistent-exhaustion-game20.json).
This motivates a later support-recovery diagnostic, not a change to the live bot.

Source inspection confirms that a completed-empty bounded belief cannot recover
without a new seed source: later observations add constraints, but create no
work. In that loss, all nine retained boards at ply 32 were searched; none matched
the actual piece placement. Those differences were confined to hidden squares.
This rules out insufficient root sampling at that turn, but does not identify
the earlier cause of support loss. See the
[source and postgame membership audit](../results/misty-v1-opponents-review-2026-11-03/bounded-empty-source-and-membership.json).

A different loss, auxiliary 1642106 Black, has 20 consecutive emergencies with
unfinished enumeration and queued work. It uses one second per turn, leaves
3.7–4 seconds of the allocated budget unused, and finds no current endpoint
through the remaining game. Its clock rises from 166.6 to 185.6 seconds.
The [trace](../results/misty-v1-opponents-review-2026-11-03/private-pending-exhaustion-game23.json)
does not prove extra time would recover a board. The subsequently completed
[one-ply rules audit](../benchmarks/plans/sketch5-misty-belief-rules-audit-2026-11-03-v1.json)
found no rejected actual successor across the recorded transitions. It uses
referee truth only inside a postgame verifier, never a decision.
It waits for all opponent games and the source/compute locks; no game is rerun.

The [win/loss review through 23 games](../results/misty-v1-opponents-review-2026-11-03/private-outcome-review-through-23.json)
also confirms that all six wins against earlier Misty occurred without opponent
emergencies. A separate seven-ply loss against auxiliary recovery used a complete
untruncated eight-board belief, including the actual hidden queen, and searched
all eight. The chosen move tied the smallest immediate-loss count, 1/8; no legal
move had zero counted risk. This loss cannot be explained by empty support or
too few searched roots. The partial outcome associations are not causal evidence
and do not change the current candidate or scoring.

The completed-empty case has a particularly useful control: all 20 updates
through ply 38 finished, no pending continuation was dropped, and the longest
update took 0.842 seconds. The first output-cap truncation occurred at ply 20.
A [registered locator](../benchmarks/plans/sketch5-misty-retention-locator-2026-11-03-v1.json)
subsequently replayed only the private history and located actual-state loss at
ply 20 by complete post-update membership checks. Its offline completion allowance
was ten seconds, so its elapsed times are not a game-budget comparison. It changes
no bot budget or policy. A later parent loss, 1643107 Black, had no candidate emergency; the earlier
outcome associations should not be generalized to every loss.

A separate export-only protocol is prepared locally, with public dependency
metadata/licenses and Stockfish source hashes. It has not been uploaded or run;
packaging waits for the completed opponent evaluation and ledger review.
Nothing has been uploaded to the arena, and the research default is unchanged.

Earlier entries below are historical snapshots and do not describe active jobs.

**Confirmation is live at 13.5/16 points: 13W/1D/2L, partial.**
At 00:44 UTC November 3 (November 2 evening locally), the authenticated connection
and worker `sketch5-misty-confirmation-segment2-v1` were verified live. All 16
normal-clock games have zero forfeits and zero emergency choices. Game 17,
1592109 Black, was awaiting the unchanged host-readiness checks. Independent
raw-input/clock/telemetry audit of games 15–16 passed for all 80 candidate
decisions. This is an integrity check of closed records, not a completed
confirmation result. The worker preserves the original schedule, frozen bots
and cumulative admission budget; 84 games remain. See the
[closed-game audit](../results/misty-confirmation-continuation-review-2026-11-02/segment2-games15-16.json).

This segment inherited 14 normal games and all eight safety games after the
previous segment stopped before game 15 on host memory pressure. The terminal
ledger audit passed, and 4,481 seconds of prior waiting were charged against the
unchanged 10,800-second total cap. No game was retried. See the
[terminal audit](../results/misty-confirmation-continuation-review-2026-11-02/terminal-audit-v1.json).

**Provisional submission v1 selected; packaging is pending.** The user selected
this exact all-game resolving Misty candidate following its 18.5/24 screen and
promising partial confirmation. This does not change the research incumbent or
satisfy the 20/24, full confirmation, replication or other-opponent requirements.
A hash-pinned package inventory is prepared. Arena compatibility still needs
checks: 4 GiB total memory versus the research address-space limit, NumPy
2.3.5 versus the tested 2.4.6 pin, native ABI/CPU dependencies and the process-local
THP operation. No bundle, arena upload or activation has occurred. See the
[submission readiness plan](submission-v1-2026-11-02.md).

**Continuation: 11/13 points, partial; new closed-game audit passed.** At 22:09
UTC the worker was live, waiting for host admission before 1592107 White. The
two new completed games were wins. An independent outcome-blind snapshot audit
verified both commands, process-local THP launchers, private wire observations,
raw telemetry from both bots and clock accounting. All 48 candidate decisions
were searched, with zero emergency choices. The snapshot is separate from
canonical results and cannot establish completeness of the attempt ledger or
pass confirmation. See the [closed-game audit](../results/misty-confirmation-continuation-review-2026-11-02/closed-games-12-13.json).

**Continuation is playing again: 10/12 points, partial.** At 22:04 UTC the
approved worker was live with game 13 (1592107 Black) underway. Game 12 was a
clean win, bringing confirmation to 10W/2L with zero forfeits or normal-clock
emergency decisions. All original games remain preserved; no result was rerun.
The separate knowledge-scope diagnostic is registered locally but unexecuted;
it waits for the confirmation lock and cannot advance to games automatically.

**Approved 100-game continuation dispatched at 21:49 UTC.**
`sketch5-misty-confirmation-continuation-v1` (PID 2560144) passed remote artifact,
archive-corruption, schedule/accounting and frozen-bot checks. It retained the
11 clean original normal games (9W/2L) and eight safety games. At verification it
was waiting to admit the original game 12, 1592106 White; there was no new game
attempt. Memory-full pressure remained above the unchanged 0.5% limit. The worker
will run only the original 89 unattempted games; a pre-game admission timeout
suspends without a game attempt or a reset of accumulated waiting.

**Four-arm search diagnostic finished; no strength games advance.** All 380
private decisions and 34 processes completed. S and RS each made one emergency
choice at the same historical ply, versus zero for B and R, failing the registered
gate. Both had exhausted the one-second belief allowance with enumeration still
unfinished; current worlds returned the next turn. Clock, memory and guard checks
passed. This is diagnostic evidence, not a game result or proof that S caused
belief depletion. See the [completed audit and analysis](misty-search-factorial-2026-11-02.md).
The approved original 100-game continuation is described above. Its remote
preflight also rehashed the diagnostic's registered artifacts and both manifests;
that provenance check does not reverse the failed emergency-count gate.

**Confirmation stopped at 9/11 after a host-readiness wait; no game failure.**
Verified terminal at 21:08 UTC. All 11 normal-clock games were clean (9W/2L),
with zero emergency decisions across 355 candidate decisions. The 12th game,
1592106 White, was never launched. Forty-four admission samples did not produce
three consecutive passes within the registered 15-minute window. The independent
[stopped-cohort audit](../results/misty-resolve-confirmation-thp-review-2026-11-02/stopped-cohort-audit-v2.json)
verified all 19 played games, including safety, raw telemetry, both clocks,
commands, THP launchers and every admission sample. Confirmation remains incomplete;
the partial 9/11 is not an advancement result. At 21:10 UTC a fresh resource
snapshot still showed memory-full pressure 5.89%, above the 0.5% match threshold.
No gate has been relaxed, game repeated, or confirmation outcome used for tuning.
The user subsequently approved an explicit amendment: retain these 11 games and
finish only the original 89 unattempted entries. The continuation is implemented
locally; it preserves host eligibility and carries forward prior waiting. It will
be dispatched after the current diagnostic releases its locks and will require
its own remote accounting/provenance preflight. See the
[approved amendment](misty-confirmation-admission-amendment-2026-11-02.md).
The separate four-arm diagnostic V2 was dispatched at 21:18 UTC after a prelaunch
fixture correction. At 21:19 it was verified live after provenance, disabled-command,
mechanism and forced-deadline checks, finishing production-command validation.
Private-history checks remain outstanding; no strength games are authorized by
this diagnostic and no candidate default changed.

**Replacement safety/100-game pipeline dispatched with a verified startup repair.**
Job `sketch5-misty-resolve-confirmation-thp-v1` reuses both frozen binaries and
policies, disabling transparent huge pages only for our owned match processes.
A paired startup diagnostic passed: default handling failed 4/8 starts; the
process-local setting passed 8/8 with median 0.390 seconds and maximum 0.460.
Eight fresh safety games precede 100 fresh normal-clock games automatically.
No prior failed seed is retried, no global setting changed, and no scores pooled.
See the [startup evidence](incumbent-startup-repair-2026-11-02.md) and
[feature-combination design](research-next-cycle-2026-11-02.md).

At 18:38 UTC safety was complete at 4.5/8 (4W/1D/3L), zero failures.
An independent closed-record audit verified all eight commands, private inputs,
282 candidate decisions and both clocks. All 16 bot initializations took
0.264–1.264 seconds; every candidate decision finished within its allowance.
The 17 emergency decisions remain recorded as short-clock behavior.
Normal-clock confirmation was live at **2/3 points (2W/1L), zero failures**;
this is partial evidence, not a strength conclusion. See the
[safety audit](../results/misty-resolve-confirmation-thp-review-2026-11-02/safety-audit-wire-clocks.json).
The separate four-arm
[search diagnostic](misty-search-factorial-2026-11-02.md) is registered locally
and unexecuted; no upload or competing compute was launched.

**100-game confirmation stopped at its first startup attempt.**
The unchanged 18.5/24 candidate was dispatched as
`sketch5-misty-resolve-confirmation-v1`. Frozen provenance and result-accounting
checks passed, as did all three host-readiness samples. The incumbent then exited
with `Stockfish deadline` after 10.03 seconds, before any move. Preserve the one
incumbent forfeit and zero played games; this is not strength evidence. No retry
or replacement seed was launched within that failed cohort. The separate UCI
startup trace and paired THP intervention completed, leading to the new
environment-repair cohort above. The feature-combination plan and active goal are in the
[next-cycle design](research-next-cycle-2026-11-02.md).

**Completed: final king-safety rule scored 14.5/24 and did not advance.**
The independent audit passed 24 games (13W/3D/8L), with zero forfeits or timing
and provenance failures. Safety scored 7/8. The rule activated only twice, both
in later losses, and cannot explain all the difference from the parent’s 18.5/24
on other seeds. It misses both the 15-point advancement bar and the 20-point goal.
No confirmation, identical-policy rerun, or default promotion follows. The earlier
V1 launcher failure remains preserved. The existing soft-selection/refinement
candidate passed four shared-launcher checks and independent review. V2 stopped
before any game: a successful incumbent startup took 3.7477 seconds and failed
the extra two-second admission margin. The unchanged referee allows fifteen
seconds outside the game clock. A separately registered V3 removes only that
extra margin and redundant probes, preserving all actual deadlines and pressure
checks. V3 stopped at 17:29 UTC during safety: six recorded attempts, including
five played games (3W/2L) and one frozen-incumbent startup forfeit. The six-attempt
ledger is 4/6; the forfeit remains counted and invalidates the cohort. The native
incumbent Stockfish handshake expired after 10.024 seconds, before any move.
There were zero normal-clock games. All seven host-readiness gates had passed,
so those gates do not guarantee startup reliability. Remote status at 17:38 UTC
confirmed no active jobs at that time. Subsequent startup studies and the new
confirmation are described above. See the
[stopped-cohort audit](../results/misty-soft-selection-review-2026-11-02/stopped-v3-startup.json),
the [new cohort](misty-soft-selection-v2-2026-11-02.md), and the
[targeted experiment and launcher repair](misty-royal-priority-2026-11-02.md).

**New mechanism result: soft neighborhood selection restores stalled expansion.**
A production-scoped diagnostic reproduced long leaf-selection stalls in three
one-board opening contexts below the tree cap. A separate controlled intervention
enabled the existing upstream soft-neighborhood option: when restricted selection
returns no leaf, try one unrestricted walk. All three contexts gained expansions;
the initial tree grew from 129 to 7,938 nodes under the same 8,192-node ceiling.
Default-off identity and matched private inputs passed. An eight-board context
did not gain expansions. These are fixed-work development diagnostics, not
strength results; no games or default changes followed. The first diagnostic's
missing production-scope argument is preserved and excluded from attribution.
The opt-in adapter passed default-off, forced-deadline and real-protocol checks.
V1 then stopped on an overstrong optional-guard-completion assertion in the
control; that failed result is preserved. A separately registered V2 tests the
existing atomic cancellation contract and 96 decisions per arm on four unused
histories. V2 completed and passed independent audit, with zero emergencies in either
arm and all 96 decisions per arm valid. The game cohort
`sketch5-misty-soft-selection-games-v1` stopped after two safety games (one win,
one loss) when its bounded host-admission wait expired. It played zero normal-clock
games and remains stopped. See the
[selection-stall review](misty-selection-stalls-review-2026-11-02.md).

**Completed: allocator candidate scored 11/24 and did not advance.**
All 24 normal-clock games finished: 11W/13L, zero forfeits or clock/provenance
failures, paired 95% interval 33.3–58.3%. The eight safety games were 2W/6L.
No confirmation or promotion. The screen had 950 searched moves and 27
emergencies; every emergency had unfinished enumeration and pending input worlds,
not an exhaustively empty compatible set. Ten of the thirteen losses ended on
searched decisions. A concrete queen capture accepted known finite-belief risk;
another loss had zero sampled risk but missed a hidden promoted rook. See the
[completed game review](misty-system-allocator-review-2026-11-02.md).

**Completed: all-game resolving scored 18.5/24 (18W/1D/5L).**
The independent audit passed all 24 normal-clock games and eight safety games:
zero forfeits, clock violations or provenance failures. Safety scored 6/8.
The screen had two temporary emergency decisions, followed by resumed search.
Black scored 12/12 and White 6.5/12; paired 95% interval 62.5–89.6%.
This clears the historical screening bar but misses the separate 20/24 goal.
No confirmation, replication or default promotion. See the
[completed review](misty-resolve-throughout-review-2026-11-02.md).

**Tree refinement: diagnostic passed; game study stopped at safety.**
Both fixed capacity cases improved from 224 to 1,024 iterations without further
tree growth; forced deadlines retained completed policies. All 96 recorded private
decisions per arm passed with zero emergencies or timing overruns. These are
mechanism results, not strength evidence.

The candidate won two short-clock safety games cleanly. The third attempt ended
before play because the frozen Linux incumbent exited during Stockfish startup.
That forfeit is retained but is not evidence of candidate strength. The 24-game
screen never launched. A separate unchanged-incumbent startup diagnostic reproduced
the failure in 1/12 launches; successful starts ranged from 0.23 to 7.26 seconds.
High system-wide CPU and memory pressure was observed, without causal attribution.
A separate fresh cohort stopped before any startups or games: none of 44 samples
passed the preregistered host-readiness rule during its bounded fifteen-minute
wait. The allocated CPUs failed the idle criterion in every sample. The worker
was verified absent at 10:42 UTC; all raw measurements were fetched and
independently recomputed. No candidate, binary, deadline or default changed.
Another cohort needs a recorded change in host availability and fresh registration;
the stopped stage will not be automatically rerun. No new strength score exists.
See the [full targeted-change review](misty-tree-refinement-review-2026-11-02.md).

**Mechanism passed: supervised publication of completed moves.**
The next bounded diagnostic uses an isolated supervisor around the unchanged V8
worker. It publishes complete current-turn policies, pauses the worker and its
Stockfish child before returning a move, and resumes only on the next own turn.
The actual played move is supplied back to the private-history worker. This tests
whether completed work can survive an uninterruptible native call; it does not
repair missing belief support or establish playing strength. Controlled native
stall fixtures, two fixed-work parity pairs and 50 saved private decisions
passed: nine controlled fault checks, two exact fixed-work comparisons, and all
50 private decisions, with zero emergencies, overruns or off-turn CPU. The saved
histories did not naturally trigger a supervisor rescue. This remains diagnostic
evidence. A separately registered study now adds a forced stall inside real Misty,
then eight safety games, 24 normal-clock games and conditional 100-game confirmation.
The real-worker forced stall passed (one saved policy, four stale packets rejected,
zero emergencies in 19 decisions). The first safety game then forfeited at ply 19:
the supervisor could not verify SIGSTOP within its suspension reserve. Nine prior
decisions had clean clocks, with one emergency. The study stopped at 0/1, with no
screen or confirmation. The bounded three-history trace completed 60 private
decisions and 63 suspension checks without reproducing the failure (maximum stop
time 5.7 ms). All those turns completed normally before suspension, so the result
does not validate interruption during the problematic native/kernel call. That supervisor job is terminal. Any future supervisor version needs per-thread suspension verification
and persistent failure telemetry before another live test; no reserve change or
strength claim is justified by these clean diagnostic replays.
Protocol: [supervised deadline diagnostic](../benchmarks/plans/sketch5-misty-supervised-2026-11-02-v1.json).
Games: [fresh supervised evaluation](../benchmarks/plans/sketch5-misty-supervised-games-2026-11-02-v1.json).

The phase-timing V3 diagnostic did not reproduce an overrun. The CPU sampler's
second unsampled baseline failed Stockfish initialization, so no sampled games
ran. Process-only hugepage disabling was inconclusive: three valid paired private
histories had no control overrun; the fourth history lacked clock fields and is
excluded from timing evidence. All failures and negative results are retained.

**Next targeted optimization: coalesced knowledge-neighborhood scans (V8).**
The native-timer diagnostic passed fixed-work identity and completed 67 private
and 147 live decisions (four diagnostic games, 2W/2L). It captured a different
long native call: `set_kluss_keep_from` took 1.746 s / 1.715 CPU seconds, yielding
a 2.137 s turn against a 0.761 s allowance. The stop detector watched only three
other native entry points and missed this new location; all outcomes are retained,
with no safety or strength claim. Five emergencies had no current belief support.
V8 is an isolated exact optimization of repeated observation-bucket scans,
Its mechanism gates passed: the 4,096-node dense fixture fell from 103 ms to
0.71 ms (diagnostic timing only); 384 native growth checks and two full-controller
fixed-work comparisons matched exactly. Safety stopped after the first game: one win, zero forfeits, but four internal
turn overruns. A nominal 5 ms belief slice took 1.175 seconds. No normal-clock
screen or confirmation launched. The exact graph optimization did not solve
the general timing failures.
Earlier native stalls remain unresolved; defaults and frozen artifacts stay intact.


**Live V7 diagnostic captured a CPU-bound native stall.**
The diagnostic stopped after six games (4W/1D/1L; no forfeits), as required when
an internal overrun was observed. One native expansion took 1.189 seconds with
1.188 seconds of process CPU, making the whole turn 1.748 seconds against a
0.766-second budget. Two other native belief slices took 462/307 ms, also almost
entirely CPU. These samples rule out scheduler waiting as their main explanation;
Python GC pauses were small. Low-level allocation, bindings and native work still
need separation. These are diagnostic games, not a passed safety or strength
screen. The own-process profiler was unavailable (perf is absent), so it launched no
replay. An isolated V7 build with default-off internal phase timers is prepared
to separate Rust body work from binding overhead; frozen sources and defaults
remain unchanged.

**V7 deadline contract: safety stopped after two games (1W/1L).**
All pre-game gates passed, and the repaired bot retained its completed searched
move on a real late commit. However, White ply 92 took 0.860 seconds against a
0.643-second allowance, exceeding the 100 ms tolerance. A 5 ms belief slice took
249 ms and guard preparation took 280 ms; the logs lack CPU/scheduling detail to
explain these delays. Neither game was a forfeit. One later emergency had no
current belief support. No 24-game screen or confirmation launched. V7 is terminal
and preserved. The frozen private-history diagnostic completed 83 decisions with
no overrun and one missing-support emergency; it did not reproduce or explain the
original stall. No strength games are running. The subsequent live trace is reported above.

**Independent king-risk guard (V6): safety completed at 6/8, failed startup gate.**
All eight short-clock games finished: six wins, one played loss and one startup
forfeit. There were zero clock-audit anomalies, internal turn overruns or memory
violations. The new guard completed 163 checks and changed three moves; two
other decisions discarded searched moves on a commit deadline and used emergency
moves despite available beliefs. The final game failed while awaiting Stockfish's
`uciok` under an internal four-second handshake limit. Both default-off parity
checks passed. No 24-game screen or confirmation launched, and this safety score
is not strength evidence. Sketch5 access is restored and the job is confirmed
terminal. A bounded 64-start frozen-source trace is prepared to inspect the
startup failure; no threshold changes or V6 reruns are authorized by that trace.
See [mechanism evidence and protocol](misty-guard-evidence-2026-11-01.md).

**Persistent evaluator repair (V5): diagnostics passed, safety failed.**
Evaluator emergencies fell from 15 to zero over 201 matched private decisions;
all 14 mechanism groups passed. Safety stopped at 1/7 points (1W/6L), zero
forfeits, after a separate decision took 5.328 seconds against a 0.749-second
internal allowance. There were nine emergencies: eight missing-current-support,
one late commit; none from the evaluator. No normal-clock screen launched.
A separate frozen-source timing/stack diagnostic completed 107 private decisions
without reproducing the delay. A subsequent instrumented live diagnostic completed
8 short-clock games and 214 decisions with zero emergencies, overruns or forfeits;
it also did not reproduce the delay. Its 5/8 points are diagnostic, not a strength
result or a replacement for failed safety. Defensive checks were incomplete on
131 decisions. The completed saved-position audit found no strictly safer move
over the same search roots in 36 reviewed decisions. Missing sampled threats and
conflicting worlds explain why a simple king-safety override is insufficient.
The next design tests broader independent belief support before changing play.
See [the defensive audit and next hypothesis](misty-guard-evidence-2026-11-01.md).
That V5 job is terminal; V6 is tracked above.
See the
[V5 result and private loss analysis](misty-uci-lifecycle-2026-11-01.md).

**Batched scheduler coverage passed; safety failed:** V3 had current support on
781/792 historical checkpoints, but its first safety game had 13 internal budget
violations and 17 emergency decisions. The [V4 commit-check repair](misty-commit-deadlines-2026-11-01.md)
passed diagnostics (0 emergencies versus 8 in 18 matched decisions), then stopped
after 7/8 safety games at 0.5 points, with zero forfeits but two internal deadline
violations. Neither study launched normal-clock strength games. All failures
remain recorded.

**Scheduling revision tested; no games:** A2 improved the fresh-seed matched
diagnostic from 559/593 to 569/593 current checkpoints, including ten fewer misses
in 97103 Black. It introduced four misses in an unpruned but unfinished history,
leaving development coverage at 369/393 (93.9%, below its 95% gate). Additional
historical validation was 200/200; it cannot override the failed development gate.
Exact-support, scheduler, startup, timing and memory checks passed. The job stopped
before safety or strength games. See the [results and throughput analysis](misty-scheduling-2026-11-01.md).
No new quantum-batching variant has launched; defaults and paused automations stay
unchanged.

**Candidate A implemented and remotely tested:** the isolated bounded Misty
foundation built successfully and passed 186 exact small-support comparisons,
the registered 128-iteration solver parity case, all 32 startups, and measured
timing/memory checks. Its historical usability gate failed at **370/393 current
endpoints (94.15%, below 95%)**, with all 23 unavailable turns in 97103 Black.
Pending work remained, so this was not proven exhaustive contradiction. No games
launched and no default changed. Job `sketch5-misty-bounded-v1` is finished.
See the [implementation and failure analysis](misty-bounded-foundation-2026-11-01.md).
The next design question is fair service of newer endpoints while preserving
older cursor progress. Both automations remain paused.

**Next design prepared:** the user requested a coherent stronger bot informed by
the accumulated evidence. The [new blueprint](strong-bot-blueprint-2026-11-01.md)
selects pinned Misty as an unpromoted engineering base, with a bounded resumable
belief manager and a common whole-turn deadline as the first candidate. Solver,
Stockfish 18, 32 roots and current commit/book policies initially stay fixed.
Adaptive widening, checkpoint trajectory recovery, opponent models and learned
values are distinct later hypotheses. The [implementation prompt](strong-bot-implementation-prompt-2026-11-01.md)
specifies isolated code, preregistration, mechanism gates and conditional games.
That design review preceded the candidate-A implementation reported above;
no automation resumed. Historical games are development evidence.
Source-hashed timing/failure summary:
`results/architecture-review-2026-11-01/evidence.json`.

**Three-bot comparison completed:** all 72 outcomes are saved, including the
original crash once and 71 new games. Sketch5 finished at 01:49 Eastern on
October 31, with no active continuation process. Misty scored 11/24 against
auxiliary recovery (9W/4D/11L) and 13.5/24 against the frozen incumbent
(13W/1D/10L); auxiliary scored 10/24 against the incumbent (9W/2D/13L).
Misty forfeited 9 of its 48 games: five move timeouts, three startup timeouts,
and one process exit. Auxiliary forfeited twice at startup; incumbent forfeited
zero. All 72 saved clock/integrity audits are clean, but startup root causes
remain unreviewed. All paired 95% score intervals include 50%; no clean
advancement or default change is justified. Misty's 13.5/19 against incumbent
in non-forfeit games is a conditional diagnostic, not a corrected strength score.
The unchanged settings include the 8 GiB address-space cap. See the
[completion report](three-bot-continuation-2026-10-30.md) and
`results/sketch5-three-bot-continuation-2026-10-30/completion-review-2026-10-31.json`.
The old stopped record is preserved. Both automations remain paused and no new
job has been started.

**Misty fidelity audit completed:** all 160 tracked archive files match upstream
`5ba2c31`; the remote audit verified 174 hash entries and passed direct-versus-
production-factory/transcript parity on four private histories, including complete
belief sets and fixed-work decisions. This supports core fidelity, not production
service equivalence. Our 8 GiB address-space ceiling was poorly matched to the
upstream 16-million-state profile, whose deployment notes report 8.9 GB peak RSS.
The 72-game comparison had one crash and 71 unplayed games, not 72 failures.
Production deadline checks, upstream self-play clock accounting and optional
capture metadata also differ. See the [deep audit](misty-fidelity-audit-2026-10-29.md).
The audit itself launched no strength games or automations; the separately
authorized continuation above subsequently resumed the schedule.

**New user-requested comparison:** a fresh round robin of frozen Misty, frozen
Linux Adaptive, and the unchanged auxiliary-recovery bot that scored 58/100 is
dispatched as `sketch5-three-bot-comparison-v1` at 00:53 Eastern on October 29.
All 11 remote harness regressions and six short games passed. The job stopped
at 01:01 Eastern after its first strength game: auxiliary recovery beat Misty
(Black, seed 1021101) by process-exit forfeit after 83 accepted plies. Misty's
stderr reports a failed 896 MiB allocation under the 8 GiB address-space cap;
it still had 52.374 seconds at its last clock prompt. Its main belief had grown
to 15,956,987 states, then the failed turn's own-move update retained 13,870,660;
the opponent update never logged completion. The auxiliary bot used zero fallback
or recovery decisions. Clock/accepted-telemetry audits were clean. This is one
crash loss, not a completed comparison or a recovery benefit. At that original
stop no jobs remained active and neither other matchup had started. See the saved
`results/sketch5-three-bot-comparison-2026-10-29/memory-failure-review.json`.
Protocol: `benchmarks/plans/sketch5-three-bot-comparison-2026-10-29.json`.
Six short harness checks precede 24 normal-clock games per matchup (72 total).
Read `results/sketch5-three-bot-comparison-2026-10-29/progress.json` for actual
dispatch/progress; preparation is not execution. See the
[component comparison and hybrid design](three-bot-comparison-2026-10-29.md).
This new descriptive cohort counts ordinary timeouts as losses without censoring
the schedule, but any forfeit disqualifies clean advancement. Other failures
stop for review. No hybrid implementation, promotion, or automation restart is
implied; the abandoned recovery supervisor remains stopped.

**Current direction:** the user stopped further work on the Misty recovery hybrid
and requested a coherent bot design informed by the existing experiments. Both
automations remain paused. Do not repair or relaunch this hybrid as the next step.
Job `sketch5-misty-recovery-v1` stopped at its historical mechanism gate, before
any safety or strength games. Regression checks passed and two natural transfers
recovered a usable belief, but only 245/277 historical turns had a current belief
(88.45%, below the preregistered 95% gate). In 97103 Black, a transfer at ply 23
was followed by both pools exhausting at ply 29, leaving 32 later turns without
current support. These are diagnostic results, not a strength score. Preserve
the implementation and failed evidence in
`results/sketch5-misty-recovery-2026-10-29`; no default changed.

**Incumbent: frozen native Adaptive. No recent Linux candidate has been promoted.**
Latest strength batch: **auxiliary-recovery 100-game evaluation, completed
2026-10-28 23:45 UTC: 58/100 points (53W/10D/37L).**
Use `make remote-status` and `make remote-fetch` for current evidence.

**New opponent comparison:** the user requested testing public Misty. Its local
checkout is pinned at `5ba2c31`; the MIT adapter passed 6,016 observation/rules
checks and eight-ply smoke games in both colors. These are mechanics checks,
not strength scores. The dispatcher stopped when the preceding risk-guard audit
failed. Review isolated that failure to the experimental auxiliary-model allowance,
which neither side of the Misty comparison uses. The unchanged registered job
`sketch5-misty-incumbent-v1` passed Linux compatibility checks and both short
protocol games. The screen stopped October 28 at 10:37 p.m. Eastern after
**11/24 games: 7 points (6W/2D/3L), including one Misty time forfeit**.
In seed 97106 Black, Misty began ply 93 with 49.866 seconds left. Applying its
own preceding move took 13.231 seconds and left 4,519,493 possible boards;
the opponent update did not return before the referee clock expired. Its
5-second search target does not bound eager belief maintenance. The incomplete
study is preserved without rerolls, continuation or promotion.

The user requested separate Misty-versus-Misty tests for checked backup recovery
and an initial search-root cap of 256. Their draft protocol is
`benchmarks/plans/sketch5-misty-variants-draft-2026-10-29.json`; the baseline timing
choice remains pending. A 32/256-root fixed-work diagnostic is implemented under
`benchmarks/plans/sketch5-misty-root-diagnostic-2026-10-29.json`, with two pinned
lanes (four physical cores, eight hardware threads), no GPUs, and no strength
claim. Job `sketch5-misty-root-diagnostic-v1` completed at 03:50:43 UTC on
October 29: all 32 checks passed, including fixed-work policy/tree/value parity
between solo and two-lane runs. The two strength comparisons have not launched.
Fixed-work diagnostics do not approve parallel timed matches.

The [timeout and historical-run review](../benchmarks/misty_bridge/README.md#october-29-timeout-and-historical-run-review)
traced the loss to unbounded nonempty belief expansion. The pinned upstream
production worker acknowledges this issue and has a projected-cost refusal;
our core-strategy adapter does not include that wrapper. Its refusal would still
lose the game, so the recommendation is bounded, interruptible updates and a
current-compatible backup under one whole-turn deadline. The earlier exact and
backlog studies caution against preserving work without producing a usable
current belief. A separate seven-ply loss with only eight worlds also needs
king-risk/guard analysis; raising the root cap alone would not add worlds there.

See the [integration notes](../benchmarks/misty_bridge/README.md) and
[protocol](../benchmarks/plans/sketch5-misty-incumbent-2026-10-29.json).
The original stopped queue is preserved in
`results/misty-dispatch-2026-10-29/state.json`; first dispatch after review is
recorded separately in `manual-dispatch.json`. Both Misty jobs are now stopped
or completed; no Misty match was running at the October 29 03:56 UTC check.

**Completed:** the explicitly renewed 100-game auxiliary-recovery evaluation,
job `sketch5-aux-recovery-100-v2`, ran October 28 from 19:53 to 23:45 UTC.
It finished at **58/100 points (53W/10D/37L)** with zero forfeits or clock
anomalies. The paired 95% bootstrap interval is **49%–67%**. It therefore
fails both the 60-point target and the requirement that the interval's lower
bound exceed 50%. All 100 unique games and 50 color pairs reconcile with their
audits; the process completed its final provenance checks and exited normally.
It reused the frozen 13.5/24 candidate
against Linux Adaptive with 50 fresh color pairs at 180+2. See the
[dated protocol](../benchmarks/plans/sketch5-aux-recovery-100-v2-2026-10-28.json)
and `results/sketch5-aux-recovery-100-2026-10-28/progress.json` after fetching.

The [gameplay tuning review](4096-experiment-inventory-2026-10-28.md#gameplay-review-and-tuning-priorities-october-28)
audits all 100 games and seven exact private-history endings. It recommends a
single-parameter `--risk-guard 0.05` comparison against this frozen candidate,
then separately a 2,048-root cap. Four of seven exact cases trigger the risk
criterion; this is diagnostic evidence, not counterfactual wins. A larger
auxiliary model needs an accompanying transfer-limit repair before testing.
The user accepted the risk-guard test. Job `sketch5-aux-risk-guard-v1` was launched
October 29 at approximately 01:00 UTC (October 28 evening locally). It compares
the identical frozen auxiliary-recovery parent with `--risk-guard 0.05` versus
guard off. Remote guard/regression checks passed; all eight short-clock safety games
finished (5W/3L, zero forfeits or clock anomalies). The 24-game 180+2 screen
stopped after **12 games at 5 points (4W/2D/6L)**, with no forfeits or referee-clock
anomalies. The guard-off opponent's auxiliary update exceeded its 250 ms allowance
by 7.125 ms, above the registered 5 ms tolerance. Its whole decision took 3.159 s
with 168.877 s on the game clock. This internal allowance violation leaves the
study stopped; no remaining games, threshold relaxation or rerolls were launched.
The cause of that overrun has not yet been established. Safety exercised
142 guard audits, one override and no audit aborts;
its score is not strength evidence. Seeds are 95001–95004 and 95101–95112 respectively.
No automatic confirmation or promotion. See the
[protocol](../benchmarks/plans/sketch5-aux-risk-guard-2026-10-28.json) and
`results/sketch5-aux-risk-guard-2026-10-28/progress.json` after fetching.

The [paper close reading](obscuro-belief-exhaustion-close-read-2026-10-28.md)
distinguishes loss of searched particles from loss of the underlying compatible
set, and records which resource compromises in our controller can cause fallback.
The [October 28 literature update](fow-literature-update-2026-10-28.md) adds a
thesis-only information-seeking penalty, newer solver/abstraction papers and public
engine comparisons. These are research leads; no new experiment was launched.

## Current compact-belief experiment

The user authorized an independent compact partial-knowledge backup and a
24-game test. Job `sketch5-compact-belief-v3` passed its native, parity, engine and fresh private-history checks,
then all eight safety games with zero forfeits or clock anomalies. The fresh
24-game screen completed at 04:11 UTC on October 28: **10/24 points
(9 wins, 2 draws, 13 losses)**, below the 15-point advancement threshold. All
12 color-pair audits completed, with zero forfeits or clock anomalies. Every one
of the 211 main-search failures received an evaluated abstract-board action;
none used the knowledge-only fallback. The backup ran in eight games (2 wins,
6 losses); this subgroup is selected by depletion and is not a causal ablation.
The mechanism functions, but the screen does not establish a strength gain.
No confirmation or default change was made. Protocol: [compact backup v3](../benchmarks/plans/sketch5-compact-belief-v3-2026-10-28.json).
Output: `results/sketch5-compact-belief-2026-10-28-v3`.

The opt-in candidate keeps square/type possibilities from private history,
generates current-compatible approximate boards on the incumbent's fallback path,
and scores all root actions using 80% mean and 20% worst completed scenario.
It keeps completed evaluations through deadlines and respects conservative king
escape certificates. These synthetic boards are not claimed to satisfy the full
history and never replace exact belief. This first subset uses one-ply search;
the deeper information-set solver remains a separate future experiment.

V1 stopped in a native unit test before any private diagnostic or game because
legal action orders differed. V2 fixed canonical action ordering and passed
18,815 exhaustive transitions, eight default-off parity decisions, 16 private
streams and eight safety games. Its strength screen stopped at **0/2 points**,
with one ordinary loss and one candidate forfeit. These results remain recorded.

The forfeit was reproduced: after observing b2-b4, a synthetic completion put
another white piece on hidden b2. Stockfish discarded the inconsistent en-passant
field and omitted a4xb3, causing the evaluator to exit. V3 forbids occupancy on
the just-vacated pawn origin whenever en passant is observable. It adds two-color
unit coverage, independent completion audits and a real-engine development
regression on the failed private history. Validation and game seeds are fresh.
V3 checked 949 observations and 3,469 generated completions, with completed
evaluations on all 48 sampled decisions. The engine regression evaluated 4,160
scenarios without error in 4.5 seconds. Its batch-based stop overshot the declared
4,096-scenario cap by 64; that development-only count deviation is recorded in
`local-preflight-review.json`, and no strength score includes it. V3 safety scored
5/8, a diagnostic result only. The complete normal-clock result above did not
advance. See `local-completion-review.json` in the output directory.

The completed [private-history loss review](compact-belief-loss-analysis-2026-10-28.md)
found a missing pawn-capture occupancy deduction, diffuse piece-location domains,
and a worst-scenario penalty that was identical for every action at all six
reviewed losing endpoints. A 32-position diagnostic finished on Sketch5 without
changing the candidate or running games. Its newly generated scenarios are
diagnostic evidence, not recovered production samples or strength results.
The [historical 4,096-board inventory](4096-experiment-inventory-2026-10-28.md)
also distinguishes the unlaunched October 27 plan from the completed renewed
October 28 evaluation described above.

## Completed belief-preservation cohort

Both storage arms passed native regressions, eight default-off fixed-work parity
decisions, 12 private-history oracle streams, and eight safety games per arm.

| Arm | Completed normal-clock games | Points | W / D / L | Status |
| --- | ---: | ---: | --- | --- |
| Exact support, resumable enumeration | 24 / 24 | 10.5 | 10 / 1 / 13 | Below advancement gate |
| Saved-backlog private-history replay | 24 / 24 | 12 | 11 / 2 / 11 | Below advancement gate |

Neither arm had forfeits or clock anomalies. Safety scores (3/8 exact and 5/8
backlog) are reliability checks. No confirmation or default promotion launched.

The [game analysis](belief-preservation-game-analysis-2026-10-27.md) finds that
13/24 exact games entered a permanent capacity stall, while backlog sometimes
spent many turns replaying stored histories without producing a usable current
board. Other losses occurred with search functioning; those need root/action-value
diagnostics before attributing them to the evaluator.

- [Protocol](../benchmarks/plans/sketch5-belief-preservation-2026-10-27.json)
- [Implementation and adaptation limits](belief-preservation-implementation-2026-10-27.md)
- Evidence after restore: `results/sketch5-belief-preservation-2026-10-27/`
- Candidate binary SHA256: `43436714e81aca9a10a6534448b34e20a1b71b0bd30682252fc7998715013aa4`

All frozen incumbent artifacts remain unchanged; both automations remain paused.

## Completed Linux strength screens

Each row below is a separate 24-game, balanced-color, 180+2 cohort against the
frozen Linux incumbent. All listed rows finished below the 15-point advancement
threshold and had zero recorded forfeits/clock anomalies. Small differences
between rows with different seeds do not establish that one candidate is stronger
than another. No row justifies a default change.

| Candidate | Points / 24 | W / D / L | Evidence directory under `results/` |
| --- | ---: | --- | --- |
| Adaptive Stockfish depth | 14.5 | 13 / 3 / 8 | `sketch5-2026-10-25` |
| Reliability repairs V2 | 7.5 | 7 / 1 / 16 | `sketch5-reliability-repairs-2026-10-26` |
| Incremental recovery | 13 | 12 / 2 / 10 | `sketch5-incremental-recovery-2026-10-26` |
| Capture-history fallback guard | 12.5 | 12 / 1 / 11 | `sketch5-capture-history-2026-10-26` |
| Learned residual attacker | 9.5 | 9 / 1 / 14 | `sketch5-residual-attacker-2026-10-26` |
| 4,096 model particles / clock-scaled roots | 7.5 | 7 / 1 / 16 | `sketch5-clock-breadth-2026-10-27` |
| Checked auxiliary recovery on that broad model | 13.5 | 13 / 1 / 10 | `sketch5-aux-recovery-2026-10-27` |
| Anytime policy retention + 4,096 settings | 13 | 12 / 2 / 10 | `sketch5-anytime-screen-2026-10-27` |
| Upward adaptive timing + anytime + 4,096 settings | 12 | 12 / 0 / 12 | `sketch5-adaptive-time-screen-2026-10-27` |
| Compact partial-knowledge backup | 10 | 9 / 2 / 13 | `sketch5-compact-belief-2026-10-28-v3` |

Read each directory's screen summary, progress and/or completion review. Exact
flags and gates are in [plans](../benchmarks/plans). The sharded [evidence archive](artifacts.md)
contains the fetched records and replay files. Earlier Mac studies are covered by
[dated reports](README.md); their results are never pooled with this table.

## What the diagnostics taught us

- **More modeled boards can retain reality without improving the search roots.**
  The modeled-belief diagnostic increased conditional true-state retention from
  34.37% to 60.19%, but the root inclusion gain versus its capacity control was only
  0.54 percentage points with an interval crossing zero. A tight-cap timing gate
  also failed. That diagnostic did not authorize strength games.
- **Better move prediction is insufficient on its own.** The opponent model
  reduced move negative log-likelihood by 12.6%, but its root-inclusion comparison
  with a uniform tracker was inconclusive. No strength games followed that gate.
- **Belief loss and search interruption are different failures.** The broad-search
  screen had 250 fallback decisions; 248 were associated with no valid main pool.
  Anytime search cannot publish a belief-grounded policy when support is absent.
- **Recovery mechanisms can work without demonstrating stronger play.** Checked
  auxiliary recovery resumed search seven times, but scored 13.5/24. Incremental
  recovery had no normal-clock recoveries in its 13/24 screen. Preserve both facts.
- **Longer computation is not automatically useful computation.** The upward
  timing candidate used a median 3.85 seconds in search on its screen decisions,
  yet finished 12/24. This is evidence about that candidate and budget, not proof
  that more compute or deeper Stockfish is universally harmful.
- **The learned attacker pilot did not learn a decisive improvement.** After 128
  training games and 16 updates, its logged policy stayed near the initial 80/20
  exploration prior; the full-budget screen scored 9.5/24. Training scores and
  short-clock safety wins must not be reported as tournament gains.

Coverage/value and retry-extension studies also failed their prescribed gates.
Restart-based recovery failed its mechanism diagnostic. Their negative records
remain archived, including the exact-capture study with only five reproducible
50 ms failures where twelve were required. Do not reinterpret these as passed
studies or silently rerun their seeds.

## Holds and next decisions

- Research and scouting automations are paused.
- The user-stopped 128-root confirmation remains incomplete and stopped.
- The user renewed the auxiliary-recovery 100-game request on October 28.
  [Its dated protocol](../benchmarks/plans/sketch5-aux-recovery-100-v2-2026-10-28.json)
  completed at 58/100, below the declared criterion, with no default promotion.
  The preceding 13.5/24 screen remains a failed screen and is not pooled with
  the 100 fresh games. This uses the frozen auxiliary-recovery version, before
  anytime or upward adaptive-timing changes.
- The standalone attacker V2 was intentionally stopped when work switched to an
  incumbent-based residual attacker. Preserve its partial training artifacts.
- Current user-requested priority: analyze and tune the frozen 58/100 recovery
  candidate. The immediate-risk tolerance is the first recommended isolated
  comparison. The compact-backup capture-occupancy repair remains an independent
  future idea. No new strength candidate was launched during either review.
  Any future qualifying arm still needs a
  separate fresh confirmation protocol, replication and other opponents.

The [architecture guide](architecture.md) explains the unchanged incumbent.
The [benchmark guide](../benchmarks/README.md) defines the advancement standard.

### November 2: expanded native timing diagnostic completed

V3 finished four short-clock diagnostic games at 2/4 points (2W/2L), with 173 live decisions, zero forfeits, emergencies or internal overruns. The saved private history added 19 diagnostic decisions. The maximum instrumented native body was 5.03 ms; the maximum allocator call was 3.45 ms. This did **not** reproduce or explain the previous V8 stalls. Instrumentation changes timed work and allocation cadence; these outcomes are not a passed safety or strength screen. No extension or confirmation launched. See `results/sketch5-misty-native-timing-2026-11-02-v3/completion-review.json`.

The next bounded diagnostic samples native instruction addresses in the unchanged V8 binary, without native-method wrappers or allocator instrumentation. It has independent signal/CPU fixtures and fixed-work parity, then at most four fresh short-clock games, stopping after a captured internal overrun. No strength screen follows this diagnostic. Protocol: `benchmarks/plans/sketch5-misty-pc-profile-2026-11-02-v1.json`.

CPU sampling V1 stopped before games: native busy/idle/signal restoration fixtures passed, as did the first sampled-vs-frozen fixed-work comparison (1330101). The second **unsampled frozen** baseline (1330102) timed out waiting for Stockfish readyok under the existing 13-second initialization allowance. No reroll or game launched. Runtime metadata confirms JIT disabled. This is an initialization failure, not evidence that sampling changed decisions or that V8 improved. See `results/sketch5-misty-pc-profile-2026-11-02-v1/completion-review.json`.

### November 2: host memory evidence and process-only THP hypothesis

Two read-only snapshots showed 2,451 global compaction stalls (2,395 failures) in ten seconds and about 5% full memory pressure, despite approximately 400 GB available and ample free memory on both NUMA nodes. This suggests a possible allocation-latency mechanism, not attribution to our bot. Linux documents synchronous compaction for advised huge pages and supports a process-only THP disable inherited across exec/fork. The new bounded diagnostic compares frozen V8 with default THP policy versus opt-in `PR_SET_THP_DISABLE=1`, using fixed-work parity and four paired private-history replays. No global setting changes or games. [Kernel reference](https://www.kernel.org/doc/html/latest/admin-guide/mm/transhuge.html#process-thp-controls); protocol `benchmarks/plans/sketch5-misty-thp-diagnostic-2026-11-02-v1.json`.

The process-only THP diagnostic completed but **did not pass its diagnostic gate**. Both exact fixed-work comparisons and inheritance checks passed. Three valid history pairs produced 86 decisions per arm, with zero startup failures, internal overruns or emergencies in either mode. Observed opt-in process/engine snapshots had THP disabled and no anonymous huge pages. One control history reached 375 ms kernel CPU in a turn versus 25 ms with THP off; this is suggestive, not causal or strength evidence. The fourth selected history lacked clock fields and yielded only initialization checks, a protocol input-validation error recorded separately. No game, extension, default change or promotion follows. See `results/sketch5-misty-thp-diagnostic-2026-11-02-v1/completion-review.json`. Future replay protocols must validate every case before any dispatch.

V1 dispatch failed before any bot tests: its client-generated completion audit was
under an excluded server-owned output path. V2 keeps the audit byte-identical in
a separate analysis-input folder, with fresh seeds and a new output directory.
The candidate and validation gates are unchanged.

## November 13 — submission assembly requested

The user redirected work to a submission checkpoint. The strongest supported
combined policy remains the frozen local Fogitos v5 archive, deployed as arena
v4; later experimental additions have not established a stronger replacement.
The exact checkpoint is packaged at `dist/fogitos-selected-2026-11-13.zip`.
Fresh validation completed:14/24vsResolve,11/24vsIdle Budget,11/24vsauxiliary,
plus six safety games; zero forfeits and independent replay/provenance audit
passed. None reached15points, so no new stronger-policy/default/upload claim.
The same ZIP is already active as arena v4. Read
[the composition and result ledger](submission-composition-2026-11-13.md).
The public-data collector's metadata timeout and zero replay downloads remain
preserved; model work is deferred and no experiment is running. See coordinator
`submissionComposition20261113`.
