# How should v8 choose a move when hidden boards disagree?

The first candidate changes how the solver starts exploring a new private position. The second changes how it chooses a move after exploration. Both use the faster exact belief update, the tactical 32-root sampler, the carried search tree and the ordinary one-second search target. Each plays against submitted v7. A fast-updater-only player faces v7 on the same openings so that any advantage from changing the solver can be measured separately.

## Two changes to the solver

| Candidate | What changes | What could go wrong |
| --- | --- | --- |
| Shared starting policy | V7 initially favors the highest-valued legal move on the first hypothetical board that reaches a new information set. Until the first regret update, let each distinct board that reaches it vote for its own best move. The initial probability of each move is its share of the votes. | A rarely plausible board gets the same vote as a likely one. The order in which boards arrive can still matter if the solver updates before they arrive. |
| Average the final strategies | Once expansion has stopped, average the strategies from completed passes on that fixed tree. Keep moves the final pass still supports, then apply v7's usual rule to select a move. | If the solver is still improving, the average can favor a move that later passes have correctly downgraded. |

The first change applies at positions deeper in the search as well as at its root. Once the solver has updated an information set, subsequent boards cannot overwrite its strategy. The second change leaves the search tree untouched, which lets us compare the last pass and the average on the same tree with the same random draw. [Implementation](../benchmarks/v8_policy_alternatives/build.py) · [Native contracts](../benchmarks/v8_policy_alternatives/contract.cpp)

## What changed in private replays

We selected 12 White and 12 Black decisions by fixture order, without using the game outcome. Each bot received its own observation history and recorded prior moves. The target decision used identical seeds, 48 search passes and 10 final passes per arm. The referee checked legality after each choice. The resulting move counts tell us whether the experiments can influence decisions. They provide no estimate of playing strength.

| Candidate | Selected move differed from fast-updater control | Other evidence | Mac gate |
| --- | ---: | --- | --- |
| Shared starting policy | 10/24 | Boards disagreed on at least one starting policy in 23/24 decisions. Four changed moves were White's and six were Black's. | Passed |
| Average the final strategies | 1/24 | One switch on the same tree and random draw. Two were required. | Failed |
| Both changes | 10/24 | Averaging added zero switches on the shared-policy tree. | Failed the requirement for both individual changes to qualify |

For instance, at Black's eighth turn of `matched-v7-429120016-black`, the fast control moved its knight from f6 to e4. The shared starting policy castled kingside. Both saw the same private history. In two of the three cases with a single search root, the move changed too. Even a known starting board can lead to several future boards that look identical to the player. The historical game cannot tell us which move would have won from there. [24 decisions and individual moves](../results/local-v8-policy-alternatives-2026-11-24-v1/result.json) · [Preregistered diagnostic](../benchmarks/plans/local-v8-policy-alternatives-2026-11-24-v1.json)

## Four local playing checks

Each player faced v7 in both seats from the starting position on one seed pair at 180+2. The shared starting policy lost as White in 101 plies and as Black in 124. The faster updater alone drew as White by repetition and lost as Black in 86 plies. All four games finished with zero forfeits. At least one private position in the tree received conflicting votes on each of the candidate's 113 searched turns. The candidate finished both games with over three minutes on its clock. It can influence a full game at this budget, and the small playing sample favors the control. The Mac run rebuilt the workers from source and used a native Stockfish binary. These results are recorded separately from Linux qualification. [Game records](../results/local-v8-policy-games-2026-11-24-v1/result.json)

## Linux qualification against submitted v7

Sketch5 repeats the mechanism tests, checks native parity with the flags off and runs packaged safety games. Arms that pass each play 80 games against v7 at 180+2 on the same 40 color-swapped opening/seed pairs as the fast-updater control. Half start from the initial position and half from distinct four-ply prefixes. To advance, a candidate needs zero forfeits on both sides, at least 44/80 and at least two points more than control. We lock at most one candidate before looking at fresh results.

The locked player needs at least 120/200 against submitted v7 with the lower bound of the paired 95% interval above 50% and zero forfeits. An independent 200-game repeat against v7 uses the same archive and threshold. On November 24 the user selected v7 as the sole opponent, retiring the earlier mixed-field stage before any policy matches. [Amended Linux protocol](../benchmarks/plans/sketch5-v7-only-policies-2026-11-24-v1.json)

RC1, its timing variants, these solver candidates and the defender study share one dispatcher. They receive disjoint CPUs and share one startup permit. Once the old field study releases its lock, the dispatcher sizes the group using a fresh CPU sample, available physical core pairs, 12 GiB per game and a 48 GiB memory reserve. [Parallel execution plan](../benchmarks/plans/sketch5-v8-v7-only-2026-11-24-v1.json)
