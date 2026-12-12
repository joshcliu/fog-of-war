# Submitted v11, refreshed search roots and opponent move weighting

The match panel and the opponent model are independent. All three match arms use the submitted v11 move probabilities. The trained model has its own offline evaluation.

## Root choice and subtree reuse

All three arms play frozen submitted v11 RC12c on Sketch5 at 180+2. For each arm, 100 policy-seed pairs play both colors from the initial board. Matching seeds makes the experiment reproducible, but the opening moves can differ once policies diverge.

- **Stock** plays the submitted package, including its hybrid of carried roots and boards drawn from the updated belief.
- **Refresh and reuse** replaces the current root list each searched turn. With enough weighted boards, it takes the 96 highest-weight boards plus 32 distinct boards sampled from the remainder. If a chosen board has a matching searched path, it keeps the subtree on that path.
- **Refresh and rebuild** uses the same root-selection and weighting code. It rebuilds those subtrees while preserving the private-history and repetition context. On identical inputs both challengers sample the same boards. The boards can differ after the games diverge.

The Linux fixture and six matched private decisions verified roster parity. All 24 short-clock safety games finished with zero forfeits. In 534 searched safety decisions, the warm arm kept 8,091 previously expanded subtrees. The cold arm encountered 5,721 expanded overlaps in 427 searched decisions and reused zero. The 600-game field controller records actual openings, per-arm scores, paired intervals, clock checks and forfeits. [Match plan](v11_posterior_roots/protocol.json)

## Opponent model

A small convolutional network makes bounded adjustments to frozen v11's probabilities for legal moves. It receives the hypothesized mover's current view, up to eight past views from our own decisions, and our last move. Each evaluation game and both of its seats stay in one split. Opening families are disjoint across training, validation and test. Training and validation exclude Knight Vision and duck from the new model.

| Held-out metric | Frozen v11 | New model |
| --- | ---: | ---: |
| Move log loss | 2.1383 | 2.0614 |
| Next private observation log loss | 1.0414 | 0.9880 |
| Most probable move was played | 38.71% | 39.16% |
| Move log loss, first 16 plies | 1.4536 | 1.4637 |
| Move log loss, later plies | 2.3015 | 2.2017 |

These results cover 35,653 decisions from 757 later games and 486 opening families. The family-bootstrap 95% interval for the change in move log loss was −0.0826 to −0.0714. The four predefined checks passed. This comparison supplies the real starting board for each decision. Translating the gain to uncertain board lists requires a separate test. [Trained checkpoint and test results](../../results/arena-route/v11-history-opponent-20261203-v1/output/result.json)

## Paired posterior replay

The follow-up freezes v11's starting belief at selected turns and changes the opponent probabilities on up to 64 refined parents for one update. Both resulting beliefs use the same root-draw seed. A separate oracle grades the already-saved root draws for true-board coverage, enemy king location and danger to our king. The stock belief advances to the next checkpoint. The protocol reports per-action false alarms and timings. [Replay plan](v11_posterior_replay/v3/protocol.json)

Of the requested eight matched pairs per opponent, eight qualified against v10 and six against v9 under the opening-family exclusions. The experiment uses all 28 selected games. A preflight on the sealed games identified a float32 normalization discrepancy of 0.000000241 when applying a zero neural correction. Anchoring the model's adjustment to v11's original probability preserved the stricter parity check. The corrected preflight reproduced native weights and sampled roots on all 65 tested parent calls.

From the arena-route checkout, `python3 -B benchmarks/arena_route/v11_posterior_fetch.py` reads Sketch5 progress and copies sealed results into `results/arena-route/`.

The posterior replay finished with 135 eligible updates from 27 games that reached the first checkpoint. One of the 28 games ended before turn 3. The trained model changed 85 draws. Both draws contained the exact true board 117 times and both missed 17 times. Stock alone contained it once, on Black's 24th turn against v10 with 91,561 parent boards. Across the 135 draws both arms covered the true enemy king square every time. They detected the same immediate king-loss risks at the registered threshold. The change in threat Brier score was −0.000053 (paired 95% interval −0.000321 to +0.000156). Median model round trip was 13.7 ms and the 95th percentile was 18.5 ms. This checkpoint failed its gate for a recursive replay. [Paired board-coverage results](../../results/arena-route/v11-posterior-replay-20261203-v3/output/result.json)
