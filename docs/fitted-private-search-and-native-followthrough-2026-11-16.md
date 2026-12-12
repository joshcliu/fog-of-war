# Learning the value of a move under a particular continuation policy

The 376 earlier Sketch5 continuations gave a useful scale for what more planning bought. Replacing one board with four gained 9.5 points out of 74 against frozen Fogitos and lost half a point out of 74 against Misty Resolve. The original native move scored higher against both. Those tests held the first move fixed and then handed play to a native engine. [Opening families, paired intervals and private replays](observation-planner-2026-11-15.md)

## Training from simulated alternatives

A new private player learned a value for every legal move. Across two generations and two independent training seeds it collected 768 complete games against a reward-trained player, a player prioritizing immediate king safety, and earlier versions of itself. In sampled positions the simulator tried up to six moves from the same history, let the opponent respond using its own private observations, then estimated remaining game points from the learner's next view. The move it actually played had to reproduce the recorded reply and views. The deployed test player ranked its whole legal menu from its own history. The matched control used the same architecture, observations, sampling and games, but learned from the final result of its played moves. [Design](../benchmarks/plans/private-fitted-search-player-2026-11-16-v1.json) · [Implementation](../research/fitted_private_search.py)

The two final fits used 12,237 and 11,342 simulated action targets. On held-out openings, their within-menu squared errors against the simulated targets were 0.00564 and 0.00532, versus 0.01539 and 0.01990 for the terminal-only fits. These targets include an estimated continuation value. The final-outcome prediction errors were mixed across fits. [Offline review and checkpoint hashes](../results/local-private-fitted-search-player-2026-11-16-v1/offline-review.json)

| Training signal | Points vs reward-trained player / 96 | Points vs immediate-safety player / 96 |
|---|---:|---:|
| Simulated alternatives | 62 | 41 |
| Terminal outcomes only | 57.5 | 41.5 |
| Frozen move prior | 56 | 43 |

Each cell includes the two independent fits. All 576 fresh local games finished with zero forfeits. The gain over terminal-only training was 2.08 percentage points, paired 95% interval −6.51 to +10.68. The candidate missed its gate for native matches. Both colors of one matchup also reproduced their complete sequences over the official external bot protocol. [Game results](../results/local-private-fitted-search-player-2026-11-16-v1/game-review.json)

A post-hoc replay isolated the first decision on which the two players disagreed in each of the 192 candidate games. Both branches then used the very same fitted player and opponent with cloned private histories and random states. The original branch exactly reproduced every recorded remaining move and outcome. Keeping the fitted player's choice scored 62 against the reward-trained opponent, versus 54.5 after substituting the control move. Against the immediate-safety opponent the figures were 41 and 45. In one Black game the fitted bishop move c8–d7 won while f8–c5 lost. In another the fitted bishop move f8–e7 lost while the knight move g8–e7 won. Each example uses a single paired continuation. These are interventions on existing games. [192 private decision records](../results/local-fitted-first-difference-2026-11-16-v1/cases.json) · [Matched summary](../results/local-fitted-first-difference-2026-11-16-v1/review.json)

## Who plays the rest of the game?

Sketch5 finished the second 304-branch panel using the same first decisions, defender seeds and 19 learner-visited positions from 14 seed families as the prior panel. This time frozen Fogitos took every subsequent decision. An independent audit reproduced all 18,101 plies, both players' restored private histories, clocks, terminal statuses and 608 successful process exits. The two panels ran in separate scheduling windows. [Study](../benchmarks/plans/sketch5-teacher-followthrough-2026-11-16-v1.json) · [Independent audit](../results/local-native-followthrough-review-2026-11-16-v1/review.json)

| Defender | Player after first move | Student first move / 76 | Teacher first move / 76 |
|---|---|---:|---:|
| Fogitos | Student | 2.5 | 10 |
| Fogitos | Fogitos | 19 | 17.5 |
| Misty Resolve | Student | 6 | 8 |
| Misty Resolve | Fogitos | 20 | 24 |

Against Fogitos, switching the continuation player changed the teacher move's relative gain by −11.84 percentage points (paired 95% interval −23.68 to −1.70). Against Resolve the change was +2.63 points (−11.18 to +15.63). The direction of an isolated correction depended on who could follow it up in these positions. After forcing the teacher choice, native play still lost with all immediate attackers hidden in 50 of 53 king-capturable losses against Fogitos and 42 of 47 against Resolve. A different legal move would have avoided immediate loss on the actual board in 40 and 37 cases respectively. The referee identified those alternatives after the game. The bot could see only its own history. [Crossed scores and intervals](../results/sketch5-teacher-followthrough-2026-11-16-v1/review.json) · [Branch-level records](../results/local-native-followthrough-review-2026-11-16-v1/branches.json)

## A player that selects a complete search policy

The next test changes the decision being learned. From an authentic private opening or early middlegame, the player chooses which of two frozen search engines will make all its remaining decisions. The training example is the measured difference in their terminal scores from that same position. The choice receives only our side's observation history. A policy chosen on a private history could be useful even when isolated move predictions fail to transfer.

The registered Sketch5 study has 384 terminal continuations against frozen Fogitos, with two paired seeds and both controllers on each of 96 distinct eight-ply opening families. It uses 64 families for fitting and 32 for untouched evaluation, balanced by color and decision time. Both constant engines are mandatory controls. The selector must outperform each with a positive paired 95% lower bound, before a separate full-game tournament with independent opponents and a measured handoff cost. This first panel uses private prefixes from native self-play and a single defender. Its scores cannot establish an arena ranking. [Protocol and launchable study](../benchmarks/plans/sketch5-whole-policy-returns-2026-11-16-v1.json)
