# Earlier decisions in the 18.5/24 cohort

This review reads all 845 archived decisions from the completed all-game-resolving
Misty screen. It runs no engine or counterfactual continuation and adds no wins.
Own inventory, visible enemies and original search/risk tables are private
information. Referee boards are used afterward only to audit root membership and
describe what actually happened. Root membership compares piece placement, not
hidden castling rights or other full game state.

All five losses ended on searched moves for which every legal action had some
modeled immediate king risk. That makes the final move alone a poor basis for
tuning a safety guard. Several earlier positions already had low search values
or substantial material losses. Conversely, one winning game also encountered
an early all-risky position: this condition does not prove the game was lost.

## A matched private history, with different outcomes

Games 1402108 White and 1402109 White both began `e4 d5 exd5 Qxd5 d4`.
After Black's next move they supplied identical private observations and own-move
histories. Both had the same exact eight-board belief, the same independent risk
counts, and chose `Be3`, which risked king capture in one of those eight boards.
No legal action had zero risk across all eight.

In referee truth Black had played `Qa5` in the loss and `Qd6` in the win. The bot
could not distinguish these from its observation. The second game survived and
eventually won. This is not a paired causal experiment, but it prevents us from
mistaking an outcome difference for a different decision or a missing board.

Before `d4`, the loss searched a complete singleton belief for 32,256 iterations
but only 2,042 tree nodes. The win reached 7,974 nodes and still selected `d4`.
Thus more expansion is a mechanism worth testing, not a demonstrated solution.
The earlier controlled soft-selection diagnostic restored stalled expansion and
changed this development decision; its full normal-clock strength remains unknown.

## Other losses: concrete earlier warning signs

| Game, White | Private decision evidence | Subsequent recorded outcome and limitation |
| --- | --- | --- |
| 1402101, ply 48 | Five current boards; actual piece placement among roots; selected value −0.687 after losing a knight | The first all-risky table came later, at ply 58. Final position had a lone king. Changing the last move does not establish a salvageable game. |
| 1402107, ply 12 | `Nxd4` with an exact 68-board belief; actual placement among roots; value −0.039 | A hidden knight recaptured. The next best value fell to −0.594. This knight-for-pawn exchange loses two material units, below the existing three-unit catastrophic-loss cutoff, but changing that threshold has not been tested. |
| 1402110, ply 48 | `Qxc3` took a visible knight, valued +0.517; partial 217-board belief, actual placement absent from the 32 roots | A hidden bishop captured the queen. The first emergency was at ply 50, after the queen loss, so that emergency did not cause the initial sacrifice. Missing root membership does not prove absence from the full retained belief. |
| 1402111, plies 62–68 | Search resumed after an earlier emergency; bishop and rook losses preceded a queen trade; values eventually fell near −0.905 | The queen capture at ply 66 was queen-for-queen, not an uncompensated queen blunder. By ply 68 White had only a king and five pawns. Its final all-risky phase began much later. |

## Implication for subsequent research

Keep the currently registered king-priority study frozen until its full outcome.
It addresses only risky choices with a fully supported zero-risk alternative.
The examples here instead motivate earlier search quality and better treatment of
future information. They do not justify fitting a new material threshold or an
opening book to these five losses.

If the active rule fails to reach the target, the already validated
soft-selection/refinement candidate is a more concrete next strength question
than another final-move guard: it changes many earlier choices and addresses a
reproduced search stall. Its previous cohort stopped before normal games because
host admission expired. Any new cohort requires fresh registration and seeds,
prospective admission rules, and the same full audit; the stopped cohort remains
preserved. This document does not dispatch or modify an experiment.

Reproducible extraction: `benchmarks/misty_resolve_throughout/review_trajectories.py`.
Machine-readable inputs, hashes and all-game decision summaries:
`results/misty-resolve-trajectories-review-2026-11-02/trajectories-v1.json`.
The exact private-history comparison is in `matched-opening-v1.json` beside it.
