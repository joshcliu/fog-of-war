# Reusing a root evaluation in the RC13 solver

One RC13 strategy update visits the search tree for our player, computes the expected value of each starting board, and then visits the tree for the opponent. The opponent traversal already returns each board's expected value under the same strategy. Its regret updates happen only after it has visited every root. The candidate reuses the return values and keeps the original order of the weighted sums. The experiment asks whether this buys more complete updates per second with identical fixed-work decisions. The castling-fixed submission ZIP uses the stock solver. [Native change](install.py) · [Registered methodology and gates](protocol.json)

The Sketch5 diagnostic accepted the twelve selected private game histories and entered the single-lane queue. Each comparison starts from four copies of the same tree. Flags select the original or the fused traversal in counterbalanced order. All four copies must agree on the full strategy fingerprint before and after 44 updates. Speed is measured over the last 40. The solver must save at least 8% user CPU with a positive lower bound over seed pairs before a game comparison can be proposed. [Dispatch inputs](../../../../results/arena-route/rc13-solver-pass-20261130-v1/sketch5-inputs.tgz)

## Does the average strategy avoid immediate king losses?

The archived traces also record the preferred move under the final strategy and under the average strategy. We compared ordinary decisions where the final preference was actually played, the king override was inactive and the alternative was legal. Each qualifying position was reconstructed with the course referee and both private views were checked. The evaluation asks whether the opponent could immediately capture our king after each choice. A saved position could still become a loss later. [Census implementation](audit_choices.py) · [Position-level evidence](../../../../results/arena-route/rc13-solver-pass-20261130-v1/average-choice-audit.json.gz)

| Opponent | Matched games | Disagreements | Immediate losses removed by using the average | Immediate losses introduced |
| --- | ---: | ---: | ---: | ---: |
| Submitted v10 | 200 | 1,342 | 4 | 3 |
| Submitted v9 | 100 | 581 | 2 | 4 |
| Submitted v8 | 99 | 505 | 1 | 2 |

One v8 game had a mismatch between the trace and replay and was excluded in full. The average failed its registered tactical gate of at least three net improvements against v10 and a positive count against v9. This rules out advancing a universal switch on this evidence. It leaves open whether additional solver iterations improve either strategy or change longer-term outcomes.

A separate Apple Silicon interface test exposed a portability issue in the proposed optimization. Starting from one four-round opening tree, both replicas of each branch reproduced their own fingerprints and agreed across branches after four warmups, but the two branches diverged by the end of the forty measured updates. The stock path omits zero-probability edges during valuation and the opponent pass uses an inner product for some nodes. The local test has not established which numerical operation first diverged. The candidate cannot claim portable fixed-work equivalence. The registered Linux experiment retains its exact gate and the release ZIP contains neither the candidate nor its diagnostic interface.

On Sketch5 the production binary passed the six fixed-work private decisions in both modes. All twelve real Linux trees passed the three fingerprint checks across all four cloned replicas. Aggregate solver user CPU fell from 5.45 s to 4.89 s (10.28% saving, seed-paired 95% interval 5.90–15.30%). This isolates the strategy update on a fixed tree. The Linux field test compares the two modes of the exact same binary with ordinary timed expansion enabled. Eight 45+1 safety games precede 24 games per mode against each of submitted v10 and v9 at 180+2. This comparison measures whether the saved work becomes better moves or additional wins. [Linux measurements and fingerprints](../../../../results/arena-route/rc13-solver-pass-20261130-v1/linux-terminal.tgz) · [Field protocol](field/protocol.json)
