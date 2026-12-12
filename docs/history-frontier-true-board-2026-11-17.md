# Were the losing bots ahead on the actual board?

In the 96 scored history-weighting and scheduling games on Sketch5, the designated candidate won 33, drew 20 and lost 43. At its last decision in the losses, it was ahead in material twice, level twice and behind 39 times. Its median material balance was −10. A retrospective orthodox Stockfish 18 search scored two positions at least +1.00 pawn and 40 at −1.00 or worse. In contrast, the candidate was ahead in material at its last decision in 30 of its 33 wins.

| Arm | Losses | Median material before losing move | Ahead in material then | Stockfish ≥ +1.00 then | Earlier or current ≥ +1.00 for three straight own turns |
| --- | ---: | ---: | ---: | ---: | ---: |
| Frozen v5 self-play seat | 13 | −8 | 1 | 0 | 4 |
| History weighting | 11 | −13 | 0 | 0 | 4 |
| Deep-first scheduling | 8 | −10.5 | 0 | 0 | 5 |
| Both changes | 11 | −8 | 1 | 2 | 5 |
| All arms | 43 | −10 | 2 | 2 | 18 |

Across the 43 losses, 27 reached +1.00 at some depth-12 decision. Rechecking each game's selected peak at depth 16 still put 26 above that threshold. Eighteen losses held +1.00 for three consecutive candidate decisions and four held +3.00 for three. Among the 18 sustained +1.00 losses, the median interval from the last +1.00 reading to the losing decision was 15.5 of the candidate's moves. A sustained material lead of at least three points occurred in only three losses. Across outcomes, a sustained +3.00 Stockfish lead preceded 28 wins, ten draws and four losses. These are descriptive frequencies from shared seeds and one opponent.

The replay's terminal material balance can jump on the losing move. Four losing candidates finished ahead on the displayed board. For example, frozen v5 as White in seed 782117109 was down one point and already orthodox-checkmated before Kxg2 captured a queen. The capture made it look eight points ahead, but a hidden bishop on e4 could take the king on g2. The referee ended the game immediately. [Replay](../results/sketch5-history-frontier-factorial-2026-11-17-v2/release/population-release-782117109-white/game/replay.json)

## Two combined-bot losses

![Paired trajectories for two combined-bot losses](../results/sketch5-history-frontier-factorial-2026-11-17-v2/true-board-stockfish18/examples.png)

- As Black in seed 782117101, Fogitos was up one point when an unseen white knight moved to c5 and attacked its king on a6. Just before move 57 Stockfish rated Black +3.74 at depth 20 with Kb6. Four king moves would have escaped the immediate attack. The history filter had emptied and only one of 32 search roots actually placed a knight on c5, even though the main belief held 53,857 current boards. Fogitos played its a-pawn to a2 and lost immediately. [Replay](../results/sketch5-history-frontier-factorial-2026-11-17-v2/both/population-both-782117101-black/game/replay.json) · [Candidate trace](../results/sketch5-history-frontier-factorial-2026-11-17-v2/both/population-both-782117101-black/game/candidate.jsonl)
- As White in seed 782117103, Fogitos was up six material points and +8.08 on move 21. On move 39 it was still up five and +5.35. Black had a pawn on a2. White could not see it, and none of the 32 sampled roots put a black pawn there. The private filter had zero surviving particles; the main belief had 78,789 current boards. Stockfish preferred Nc2, covering the promotion square a1. White played Kg2, after which Stockfish rated it −2.53. Black promoted and captured White's queen on the following move. White was down eight material points before its eventual losing move on move 52. All quoted evaluations in this example are depth 20. [Replay](../results/sketch5-history-frontier-factorial-2026-11-17-v2/both/population-both-782117103-white/game/replay.json) · [Candidate trace](../results/sketch5-history-frontier-factorial-2026-11-17-v2/both/population-both-782117103-white/game/candidate.jsonl)

## Measurement

The [reproducer](../benchmarks/history_frontier/board_evaluation.py) reconstructed every recorded move with the Fog of War referee and checked all 64 squares against each replay frame. The eight safety games were excluded. Material uses pawn 1, knight and bishop 3, rook 5 and queen 9. Stockfish 18 ran locally on all 8,626 nonterminal boards at depth 12, one thread per engine, fresh game/hash per query, with scores oriented to the designated candidate. All nonterminal snapshots passed the orthodox board-validity check. Orthodox repetition history was retained across standard-legal moves and restarted from the actual board after the three nonterminal Fog-only moves. The analysis uses orthodox mate as a separate score. Terminal king-exposure positions have a Fog result and no engine score.

Lead counts use the position immediately before the candidate's move. This prevents a capture awaiting an immediate recapture from counting as a stable lead. The final own move, four own moves earlier when available, and the depth-12 peak in every game were rechecked at depth 16. Sustained counts use the common depth-12 series. The [summary and deeper selected positions](../results/sketch5-history-frontier-factorial-2026-11-17-v2/true-board-stockfish18/summary.json) retain all per-game counts. Stockfish assumes both players see the entire board and must answer check. Its assessments measure full-information chess opportunity; they do not estimate Fog of War win probability.
