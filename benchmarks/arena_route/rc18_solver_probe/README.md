# Does a zero-regret reset cost RC12c games?

We found no decision in 768 stock RC12c games against frozen v10 that this final-move fix could save. The solver can return to a uniform strategy when all positive predictive regrets vanish. This occurs during search. The archived moves show why changing the final decision on that event has so little opportunity. [Protocol](protocol.json) · [Search instrumentation](instrument.py)

## Final moves in full-clock games

The exact stock RC12c ledger contains 45,230 decisions made by search. A reset on a menu of two or more moves makes each move's final strategy probability exactly `1 / menu_size`. Only eight decisions had even the weaker signature of a reciprocal probability. In six ordinary final decisions, the last and average strategy picked the same move on every one. The two other decisions used a different selection path. [Archive census](../../../results/arena-route/rc18-solver-zero-audit-20261201-v1/census.json)

We then reconstructed each of the eight positions with the independent course referee, checking its board and both private views against the stored replay before grading every legal move. Seven decisions were the final move of a loss. The legal menus contained 5, 38, 36, 31, 13, 13 and 5 moves respectively. **Every legal move in every one of those seven positions immediately lost the king.** The eighth game ended in a win. Its probability near 1/2 occurred on a menu of 33 actions. A release that changes only what we play at such final resets could have saved zero of the 768 games. [Per-position referee results](../../../results/arena-route/rc18-solver-zero-audit-20261201-v1/king-survival.json) · [Reproduction](grade_signatures.py)

## Earlier in the solver

A separate Linux worker recorded exactly where probability normalization reverted to uniform during regret updates. It used the RC12c castling-fixed source, one leased four-thread lane and 8 GiB address-space limit. The instrumented worker matched stock on all six fixed-work parity decisions. It replayed twelve own turns in each of twelve archived private histories. Recorded prefix turns used the usual four fixed rounds plus ten settlement passes, and the twelfth turn requested 96 fixed rounds plus settlement. Prefix moves were supplied exactly as played. The instrumentation changed no probabilities or action choices. These are fixed-work trajectories, so their update frequencies describe this diagnostic alone. [Solver results](../../../results/arena-route/rc18-solver-zero-audit-20261201-v1/completed.json) · [Stock parity](../../../results/arena-route/rc18-solver-zero-audit-20261201-v1/parity.json)

| Counter | Our current root | Interior information sets |
|---|---:|---:|
| Multi-action updates | 3,107 | 74,797 |
| Uniform resets | 69 | 2,126 |
| Resets with meaningful utility spread and prior concentration | 69 | 2,125 |
| Meaningful resets after ten prior updates to the same information set | 0 | 0 |

None of the 144 private decisions ended on a uniform root reset. Meaningful resets did occur in young information sets, where the previous strategy can be concentrated by initialization. A change to how young sets learn would need a separate experiment. The preregistered conditions for testing a final-root override failed. The terminal replays instead identify the preceding decision, when entering the opponent's forced king-capture sequence might still have been avoidable.
