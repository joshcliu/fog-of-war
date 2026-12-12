# Predicting which opponent replies to explore

Greek Gift’s third opening decision often repeats across teams. By move eight, most complete private histories have no counterpart against a different team. A predictor that reads what the moving player can see can still suggest which replies deserve a closer look. For Fogitos, this gives us an experiment in where to spend finite search time.

## Does the forecast transfer?

The predictor was fitted on 346 local games in an earlier study. We froze its source-to-destination move odds and its 1,620 weights for the visible squares surrounding those two locations. For the new diagnostic it receives the acting player's view and legal moves. The comparison gives both policies four moves. The control blends historical source-to-destination odds with a preference for legal captures. There was no fitting on the archived Greek Gift games. [Frozen weights](../results/local-private-context-opponent-2026-11-16-v1/head.json) · [Sampling protocol](../benchmarks/greek_gift_model/private_expansion_protocol.json)

| Player whose reply we predicted | Assigned games | Forecast in top four | Capture-biased control |
|---|---:|---:|---:|
| Greek Gift v30 | 48 | 51.6% | 41.7% |
| Seven other ranked teams | 56 | 48.8% | 39.1% |
| Frozen v7 | 48 | 59.1% | 49.2% |
| Misty v4 | 48 | 54.8% | 44.7% |
| Auxiliary | 48 | 63.5% | 56.8% |

Rates average within games, and within teams before combining the seven-team group. Eligible cases are own moves five through twenty-four with at least five legal moves. A game that ended earlier still counts in the assigned column. On moves eleven through twenty-four alone the predictor covered 45.3% for Greek Gift and 43.7% for the other ranked teams. The five panels passed their prediction threshold. [All results by phase](../results/local-v7-private-expansion-transfer-2026-11-22-v1/result.json)

## Does reading the opponent's view improve play?

At the first opponent decision on every second opponent-directed expansion walk, the candidate samples one of the model's four leading replies in proportion to their forecast probabilities. It only intervenes during the same turns and legal menu sizes used above. The model sees the simulated opponent’s observation in that search world. Other walks retain v7’s existing exploration. Both players’ move values and final choices still come from the ordinary v7 solver. This design tests whether investing search in plausible replies helps sufficiently to pay its actual clock cost. It also makes misses measurable, since an unlikely reply can still be decisive.

Sketch5 pits ordinary v7, capture-biased expansion and learned expansion against frozen v7, Misty v4 and Auxiliary at 180+2. Each of the three arms plays eight fresh seeds in each color against each opponent, for 144 games total. The learned arm must gain at least five percentage points on average over ordinary v7, improve against v7, hold even or better against each other opponent, and outscore the capture control overall. Replication also requires clean terminal records and actual guided expansions in both seats against each opponent. The interval resamples complete two-color seed pairs within opponent. Only independent replication can support a checkpoint. [Field protocol](../benchmarks/plans/sketch5-v7-private-reply-expansion-2026-11-22-v1.json)

The Mac native scorer matched an independent probability implementation on 30 private menus, including underpromotion, en passant and two indistinguishable hidden replies. Its largest probability discrepancy was 2.3 × 10⁻¹⁶. With the feature off, two five-decision histories reproduced the frozen native moves, policies, belief sizes, roots, solver iterations and expansions. Both enabled modes produced guided expansions in each seat. The Linux runner repeats these contracts before timed play. [Cross-check implementation](../benchmarks/greek_gift_model/private_reply_contract.py)

Sketch5 reproduced the 30 scorer checks and fixed-work parity in both colors. All 32 CPU lanes passed process isolation. The 144-game field started with 32 assigned games. [Linux contracts](../results/sketch5-v7-private-reply-expansion-2026-11-22-v1/qualification.json) · [Match roster](../results/sketch5-v7-private-reply-expansion-2026-11-22-v1/match-roster.json)
