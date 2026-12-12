# Can Fogitos learn a plan it can actually execute?

The 376 Sketch5 continuations changed how we allocate search across possible boards. Holding the number of modeled replies constant, using four boards instead of one gained 9.5 points out of 74 against the release and cost half a point against Misty Resolve. Frozen native search outscored both approaches against both opponents. We tested two larger changes to how the player selects a sequence of moves. [Original matched returns](observation-planner-2026-11-15.md)

## A full-game player trained on four-move goals

We trained a private policy on both seats in 768 expert games, totaling 72,445 decisions. Each four-decision segment was labeled by its first observable achievement. The five labels cover sighting the enemy king, taking a non-pawn, advancing a pawn to at least the sixth rank, moving one's king and ordinary play. Two independently trained models estimated which goals experts realized, which moves achieved them, and how many terminal points the games yielded. A goal's association with winning in this archive is observational. During a game the bot sees its own history and updates its move choice after every new sighting. [Preregistered design](../benchmarks/plans/private-goal-policy-2026-11-16-v1.json) · [Playable model](../research/observable_goal_player.py)

Both models predicted four-move outcomes on 96 held-out expert games more often than guessing the most frequent event. Accuracy was 48.9% and 48.1% versus 31.2%. A frozen shared encoder had previously seen public data. The playing test used fresh games and independent training seeds. [Counts](../results/local-private-goal-policy-2026-11-16-v1/cohorts.json) · [Model hashes and validation](../results/local-private-goal-policy-2026-11-16-v1/fit.json)

| Playing policy | Against reward-trained defender, points / 96 | Against factored defender, points / 96 |
|---|---:|---:|
| Frozen move prior | 55.5 | 40 |
| Reconsider the mixture of goals every move | 56 | 46 |
| Sample one goal by frequency and keep it for four moves | 38 | 21.5 |
| Favor goals associated with winning and keep one for four moves | 41 | 25 |

All 768 full games finished at 180+2 with zero forfeits. The last policy lost 18.75 percentage points relative to reconsidering the mixture each move. The paired 95% interval across seeds, colors and defenders was −27.86 to −9.64 points. Both trained seeds lost ground against both defenders. Two representative trajectories reproduced move for move through the external competition protocol. All policies used the same 80/14/6 rank sampling probabilities. Sampling one objective and persisting with it vary together in the comparison. The two defenders were local learned players. [Complete game scores](../results/local-private-goal-policy-2026-11-16-v1/game-review.json)

We replayed all 192 games of the return-weighted player. On every actual decision a second copy using the mixture saw the identical private history and used the same action random stream. The first disagreement reproduced the independently played paired game in all 192 cases. Of those first disagreements, 50 happened on a new goal and 142 during an existing goal. Neither move in a first disagreement uniquely exposed the king to immediate capture. At the end of the 116 losses, the mixture offered an immediately surviving alternative in 46. In 45 of the 46 an attacking piece was hidden. The referee supplied those labels only after the moves were sealed. An immediately surviving move can still lose later. In pair 18 as Black against the reward-trained player, the bot promoted its c-pawn on ply 78 while an unseen attacker on b8 could take the king. The mixture would have played Kg8–h7 from the same private information. [Replay audit and examples](../results/local-private-goal-policy-2026-11-16-v1/play-review.json) · [All matched decisions](../results/local-private-goal-policy-2026-11-16-v1/matched-private-replays.json)

## A tree that branches on what the bot learns

The second implementation builds an eight-ply search tree over compatible boards. Each simulated player sees its own fogged board. At our future turns, compatible paths can share a decision or split after different private sightings. The opponent and leaf evaluator come from the same frozen private policy model in all three methods. The planning method is related to root sampling in partially observed Monte Carlo search. The simulated opponent starts with cold memory and its own castling rights, and repetition counts start at the sampled root. [Search implementation](../research/private_contingency_tree.py) · [Predeclared design and controls](../benchmarks/plans/private-contingency-tree-2026-11-16-v1.json) · [Silver and Veness](https://proceedings.neurips.cc/paper/2010/hash/edfbe1afcf9246bb0d40eb4d8027d90f-Abstract.html)

At each of 39 archived positions we held out half of the available sampled boards, after limiting the total to 32. We gave the three policies the same simulation counts and roots and allowed the same privately generated root moves. The controls either followed the frozen move policy throughout or shared search returns across paths with the same own actions and legal menus. All choices were sealed before joining to the 752 previously played native continuations. Each column has 156 attributable results from 39 positions and four repeats. Identical moves share results.

| Selected first move | Against frozen Fogitos, points / 156 | Against Misty Resolve, points / 156 |
|---|---:|---:|
| Native search | 87.5 | 79 |
| Flat rollout | 78.5 | 73.5 |
| Tree branching by legal menu | 78.5 | 80.5 |
| Tree branching by private sighting | 84 | 74.5 |

The observation tree changed 21 of 39 native moves. On the held-out worlds it found a previously evaluated action on 2,807 of 6,017 follow-ups, or 46.7%. The less specific legal-menu tree found one on 3,969 of 6,026, or 65.9%. Exact histories distinguish useful sightings but also divide the evidence. The extra discrimination gained 5.5 points against Fogitos and lost 6 against Resolve relative to the legal-menu tree. Both intervals include zero. The retrospective gate failed. These games tested one sealed move per historical position followed by native play. [Scores, intervals and usage](../results/local-private-contingency-tree-2026-11-16-v1/review.json) · [Choices and matched outcomes](../results/local-private-contingency-tree-2026-11-16-v1/paired.json)

## The next architecture bet

Train the private representation, move policy and search value together on complete games visited by the evolving player. Give search a representation of what each move would allow the opponent to do across plausible worlds. For example, two histories with different visible pawns may admit the same hidden rook threat and require the same reply. A useful representation can share experience between them. It must also distinguish two histories where a newly visible blocker makes the reply safe in only one. The search tree above offers a concrete fallback to compare against at both extremes of information sharing.

Start the acting player from native-backed play. Generate games against frozen Fogitos, Misty Resolve, older checkpoints and a pool of earlier versions of the learner. Store both seats' private histories separately. Use sampled-board search and actual terminal game points to train the policy and value, with offline referee access restricted to supervision and replay checks. A learned move scorer and outcome head inserted separately into existing native search already failed a 192-game factorial. The architectural bet is repeated improvement on positions reached by the combined player, with refreshed training data after each generation. [Previous factorial](private-action-returns-2026-11-16.md) · [Related work on learning in the loop with search](https://arxiv.org/abs/2007.13544)

The first decision is whether a teacher move's advantage survives when the learner itself has to follow up. A separately registered 304-branch Sketch5 job tests that question against two native defenders. Its result governs whether to use expert-assisted continuation labels. Evaluate subsequent generations as complete players against the frozen search baseline and a previously unseen opponent, with fresh paired openings, both colors and matched move clocks. Compare the same learner playing directly and with search so any gain from online planning is measurable. [Matched teacher study](joint-history-and-native-openings-2026-11-16.md#who-should-play-the-continuation-during-training)
