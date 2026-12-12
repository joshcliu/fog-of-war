# Teaching a four-turn player from its own game outcomes

We trained two playable Fog of War policies. Each policy chooses one of eight plans, then makes four of its own moves under that plan, observing each opponent reply. All other legal moves remain available when a privately certain king loss cannot be avoided. When a safe alternative is available according to the certain-attack test, the actor excludes certainly losing moves. Both the learned actor and its imitation control use this rule. This player runs through the ordinary MIT bot protocol. [Move selection](../research/terminal_plan_player.py) · [Protocol entry point](../benchmarks/plan_returns/terminal_player.py)

Both training runs started from the same imitation checkpoint. The training signal was the difference between the terminal points of two games played from the same opening, color and defender. It updates the plan distribution, the move scores under each plan and their shared hidden layer. The private encoder stays frozen. Each seed played 576 games, facing a mixture of the imitation player, an earlier self and a greedy policy. Three quarters of training pairs restored an authentic private opening history. The opening selection excluded eight-ply families shared with the native plan study and with the teacher validation or test splits. [Training protocol](../benchmarks/plans/terminal-plan-selfplay-2026-11-16-v1.json) · [Weights of the preselected seed](../results/local-terminal-plan-selfplay-2026-11-16-v1/170075311/player.json)

## Complete local games

Each cell contains 128 fresh full games from the initial position with 64 reversed-color seed pairs. Both training seeds were specified before scoring. The opponent labeled survival/value scores each move using the probability of immediate king loss and the estimated payoff conditional on surviving.

| Player | Against imitation | Against survival/value |
|---|---:|---:|
| Starting imitation policy | 55 | 10.5 |
| Reward-trained seed 170075311 | 106 | 44 |
| Reward-trained seed 170075443 | 94 | 23 |

All 768 games passed the replay and clock audit. A 63-ply game run through the external bot protocol reproduced every move. Mean gain over the starting policy was 35.2 percentage points against imitation and 18.0 against survival/value. A paired interval pooled across the two opponent panels was +20.7 to +32.3 percentage points. This estimates variability across evaluation games, with only two fitted models. Both models still scored below 50% against survival/value. [Scores and audit](../results/local-terminal-plan-selfplay-2026-11-16-v1/review.json)

## How much came from preferring different moves?

In a fresh 768-game factorial, the first model supplies a ranking over plans and moves. The second model supplies sorted probabilities assigned to that ranking. This preserves one model's entire vector of sampling probabilities at each decision. Both levels of the policy change together. Each cell scores 96 games. [Experiment](../benchmarks/plans/terminal-plan-rank-mass-2026-11-16-v1.json)

| Rank source | Probability source | Against imitation | Against survival/value |
|---|---|---:|---:|
| Starting model | Starting model | 42 | 8 |
| Trained model | Starting model | 52 | 7 |
| Starting model | Trained model | 73.5 | 32 |
| Trained model | Trained model | 76 | 32 |

Keeping the original rankings and transferring the trained probabilities reproduced most of the gain. Once the probabilities were transferred, introducing new rankings added 2.5/96 and 0/96 points. Both paired intervals include zero. At the first divergent moves where the sampled plan still agreed, the mean probability of the top move increased from 30.5% to 48.1% (180 positions). These selected positions describe how play diverged. They do not establish that a fixed temperature would work equally well. [Factorial scores](../results/local-terminal-plan-rank-mass-2026-11-16-v1/review.json) · [Common-prefix comparisons](../results/local-terminal-plan-rank-mass-2026-11-16-v1/reviewed-replays.json)

## Search and native opponents

Using each learned policy to simulate continuations on up to eight compatible boards produced 2,504 hypothetical games over 60 authentic private decisions. The candidate picked a different first move from Fogitos 17 times. On the previously collected matched outcomes, its choices earned 64/120 against release Fogitos and 62/120 against Misty Resolve. Native choices earned 64.5 and 64. Nine simulated games reached the horizon and received half credit. This retrospective comparison failed its criterion. [Search results and intervals](../results/local-terminal-plan-search-2026-11-16-v1/review.json)

A separate 144-game Sketch5 benchmark evaluates the unassisted trained policy and its starting policy against three native search engines, 24 games per cell at 180+2 with reversed colors. The first training seed was locked before the evaluation. The gate requires at least 15/24 and a gain over the starting model against each of Fogitos, Resolve and Auxiliary Recovery, with zero failures. The one-shot dispatcher waits for the preceding native research run to finish and release its source lock. [Frozen native protocol](../benchmarks/plans/sketch5-terminal-plan-anchors-2026-11-16-v1.json) · [Dispatch record](../results/local-terminal-plan-selfplay-2026-11-16-v1/anchor-dispatch.jsonl)

## What a stronger player needs to represent

Against survival/value, the first trained model lost its king 80 times. In 79 of those decisions all actual attackers were hidden beforehand. A legal move that kept the king safe on the true board existed in 74 cases. The player could not know the true board. In the median reviewed hidden-attacker loss, Black saw its bishop on g6 and a white pawn on h5 before White moved. Both squares were hidden afterward. Black could deduce with certainty that an enemy now occupied g6 because its bishop had just disappeared. The last-seen encoder still held the black bishop there. Black played Kg8–f7 and exposed the king to the white pawn on g6. The capture alone establishes occupancy. Identifying the pawn requires an additional inference. [Reviewed losses and example](../results/local-terminal-plan-rank-mass-2026-11-16-v1/reviewed-replays.json) · [Exact moves, pair 60 as Black](../results/local-terminal-plan-selfplay-2026-11-16-v1/eval-170075311-factored.jsonl)

We sealed the same occupancy deduction from both seats' private streams and then audited it against the referee. Every eligible native-teacher validation opening family was included after excluding families shared with other splits or the native plan study. Six independent families remained. In 434 decisions there were 46 hidden capture squares we could identify and all 46 contained an opponent piece. The test abstains on a just-double-pushed pawn because of en passant. This establishes a source of labels and hard constraints. Changing playing strength requires a new policy test. Earlier work fed more specific capture deductions into emergency scoring and changed zero moves in 108 historical games. [Private claims and independent check](../results/local-terminal-plan-transition-audit-2026-11-16-v1/review.json) · [Earlier emergency-only study](capture-facts-emergency-review-2026-11-03.md)

The next architecture I would test is a recurrent player trained to infer the hidden position and choose a plan from the full sequence of sightings and own actions. Known facts can constrain its predictions, while uncertain piece identities and opponent replies remain distributions. During training the simulator can score those predictions against withheld board labels. At decision time the model gets only its private transcript. Compare against the present player at matched action concentration and turn budget. Measure accuracy on hidden squares, observed king-capture losses and fresh whole-game points against frozen native opponents. This tests whether better memory actually changes which moves deserve the highest probability.

The preceding plan study completed. Sketch5 verified the independent 144-game job running at 11:01 UTC. Each of three native opponents plays both training conditions at both colors. The new recurrent belief experiment and its simulator comparison are separate experiments. [Dispatch receipt](../results/local-terminal-plan-selfplay-2026-11-16-v1/anchor-dispatch.jsonl) · [Private belief results](private-move-belief-2026-11-16.md)

## Final native benchmark

All 144 normal-clock games finished with zero forfeits. The reward-trained player scored 1.5/24 against release Fogitos, 2/24 against Misty Resolve and 0/24 against Auxiliary Recovery. Imitation scored 0, 1 and 0. All 68 of the trained player’s losses involved a hidden attacker. A legal move survived on the actual board in 63. The most likely move under the chosen plan would have survived only 17. [Scores, terminal decisions and worked examples](joint-history-and-native-openings-2026-11-16.md)
