# RC13 and the first material concession

Historical A3 replay audit. A concession is a move followed by an enemy capture of a nonpawn piece with at least three net material points still lost after our next actual move. The referee then checks every legal alternative against every immediate enemy capture or promotion and our best one-move response. A retrospective alternative can require knowledge a player lacked and can still lose the game.

| Historical opponent | Aligned games | Had a first concession | Original failed the exchange test and an alternative passed | Such games ending in a loss or draw | Actual capturer hidden in those nonwins |
|---|---:|---:|---:|---:|---:|
| Submitted v10 | 200 | 45 | 31 | 25 (23 losses, 2 draws) | 25 |
| Submitted v9 | 100 | 26 | 18 | 14 (all losses) | 14 |
| Submitted v8 | 99 | 26 | 15 | 8 (5 losses, 3 draws) | 8 |

One v8 replay failed alignment with the historical policy trace. The prospective rule checked the move RC13 played and the different move with highest average strategy share. It had zero first switches in all three panels. It failed qualification for terminal forks. The independent opportunity threshold for investigating hidden attackers passed.

For example, White played a3a8 on turn 54 of A3-004-white against v10. A rook on the hidden g8 square took it on a8, costing five net points. Moving the same rook to a7 instead passed the short exchange test on the true board. In A3-003-black the hidden attacker was White's king on h3, which took RC13's queen after d8h4. The independent copy-based referee implementation agreed on all 84 legal choices in those games and a third archived position. Twelve small fixtures cover visibility, recapture credit, immediate king loss, and repetition. [Census protocol](protocol.json) · [All per-move grades](../../../../results/arena-route/rc13-material-concession-20261130-v1/decisions.json.gz) · [Spot checks](../../../../results/arena-route/rc13-material-concession-20261130-v1/independent-checks.json)

## Would private board samples have signaled the danger?

For each selected concession, a separate process reconstructed the position using only the focal color's past views and moves. It drew 32 board samples by table-and-book weights, plus 32 uniformly from the same pool. The postprocessing grader tested the played move on each hypothesis. Controls matched opponent, focal color, outcome and exact move number. Both samplers assigned higher risk to the concession than its safe control in all 11 available pairs (4/4 against v10, 4/4 against v9, 3/3 against v8).

The registered twelfth pair required a v8 Black control at own turn 102 with the same result. None existed. The pilot therefore failed its completion gate. The nominal cases and controls were selected with hindsight, and the local world reconstruction omitted Stockfish reweighting and the carried search tree. These data show that some private samples already represented the danger. They do not measure how often an actionable alert would fire on ordinary moves, whether weighting beats uniform sampling, or points saved. The failed pilot did not advance to a live candidate. [Pilot design](hidden-world-pilot.json) · [Pair selection](../../../../results/arena-route/rc13-hidden-piece-risk-20261130-v1/selection.json) · [Results](../../../../results/arena-route/rc13-hidden-piece-risk-20261130-v1/decision.json)
