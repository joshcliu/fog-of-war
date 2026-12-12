# What can a defender actually see on its second move?

In the 200 archived RC13-settings games against v10, 39 of 51 final king losses admitted a move that survived another exchange on the true board. That earlier calculation gave the defender the identity of the opponent's reply. Only 14 of the 39 still had a guaranteed escape when the defender had to act on its private observations and could also be unsure about the opponent’s previous move. The independent RC12–v10 result was 20 of 51. These are upper bounds on guaranteed two-turn survival under our chosen information advantage. A player willing to guess can still win a position without a guarantee.

| Archive | King losses | Escape with full information | Exact starting board, reply in fog | Last enemy move hidden, reply revealed before responding | Last enemy move and reply both in fog |
|---|---:|---:|---:|---:|---:|
| RC13 settings vs v10 | 51 | 39 | 28 | 29 | 14 |
| RC13 settings vs v9 | 32 | 24 | 16 | 15 | 7 |
| RC13 settings vs v8 | 20 | 16 | 9 | 9 | 4 |
| RC12 vs v10 | 60 | 51 | 31 | 27 | 20 |
| RC12 vs v9 | 30 | 25 | 19 | 16 | 9 |
| RC12 vs v8 | 14 | 12 | 7 | 6 | 2 |

In the fourth column from the left, the starting board is the position immediately before the defender's first choice. In the final two columns, the player instead learns the exact board one opposing move earlier. We enumerated every possible intervening legal move consistent with its sight and continued play. A private response has to agree whenever **both** its post-move view and the view on its next turn agree. The same first move has to work across all compatible worlds. Draws and wins at intermediate steps count as survival.

In A3–v10 pair 017, White could consider f3–f4 on move 66. Two Black moves from f2 would look identical to White. After f2–f3, only h3–h2 saved the king. After f2–g1, only f4–f5 or f4xg5 did. White could be told the whole starting board and still need to guess on its next turn. A separate implementation with the course referee verified these disjoint sets, plus two other examples. Across all 207 terminal positions the native grader exactly reproduced the original referee’s full-information action sets. The all-world private guarantee missed its preregistered threshold on both v10 panels.

[Protocol](protocol.json) · [Action sets for all six panels](../../../../results/arena-route/rc13-private-escape-20261130-v1/decision.json.gz) · [Independent referee witnesses](../../../../results/arena-route/rc13-private-escape-20261130-v1/independent-witnesses.json)

## The first live forks with different scores

At 34 of 80 prospective starts, nine first eligible choices had been played to completion both ways against submitted v10. The safer alternative gained in zero, cost points in three, and tied in six, for a net loss of two points. The trial is still running. Two complete paired replays were fetched and every move, board, private view, initial branch signature, clock at the fork and final result was checked.

In pair 002, White's 34.Nd4 attacked a bishop visible on b3. White later promoted its b-pawn and won. Switching to Kd2 cut the private estimate of immediate king risk from 27.9% to 6.7%. The move survived. In that continuation White lost its rook several moves later and eventually lost the game. In pair 015, 51.a7 drew and 51.Rh5 lost. Both continuations survived the first move. These particular positions show the cost of applying the safer choice unconditionally. A single continuation per action cannot establish its average value.

[Paired transcripts and continuations](../../../../results/arena-route/rc13-clock-risk-live-forks-20261130-v1/first-changed-games.tgz) · [Referee review](../../../../results/arena-route/rc13-clock-risk-live-forks-20261130-v1/early-branch-review.json) · [Live study receipts](../../../../results/arena-route/rc13-private-escape-20261130-v1/live-at-review.json)
