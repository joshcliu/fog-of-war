# Two tests of fog-aware evaluation

## Playing the four leaf evaluators against V6

All four arms completed the same 25 seeds in both colors at 180+2 against submitted V6. The 16 safety games and 200 normal games had zero forfeits. One final telemetry row was absent in safety and one in the normal games. Both have recorded outcomes. The independent audit verified the frozen Linux evaluator against the identical bytes in the submitted release zip, along with the candidate, sources, model hashes, clock receipts and replay outcomes. [Protocol](../benchmarks/v6_survival_exchange/design.md) · [Match summary](../results/sketch5-v6-survival-exchange-2026-11-21-v1/match-summary.json) · [Independent audit](../results/sketch5-v6-survival-exchange-2026-11-21-v1/independent-review.json)

| Leaf evaluation | W–D–L | Points out of 50 | Paired 95% score interval |
| --- | ---: | ---: | ---: |
| V6 control | 25–1–24 | 25.5 | 38–64% |
| Six-ply king forecast | 16–7–27 | 19.5 | 26–52% |
| Material exchange adjustment | 22–8–20 | 26 | 39–65% |
| Both, selected in advance | 21–7–22 | 24.5 | 38–61% |

The combined evaluator earned one fewer point than the matched control. Its paired difference was −2 percentage points with a 95% interval from −18 to +15. It missed the 37.5/50 checkpoint criterion. Its median searched move completed 385 iterations versus 368.5 for control. In 21 of its 22 king losses every immediate capturing piece was hidden just before the final move. The control had the same pattern in 23 of 24 losses. [Search and ending evidence](../results/sketch5-v6-survival-exchange-2026-11-21-v1/independent-review.json)

In seed 2211752003 as White, ordinary V6 opened d4 and won. The combined model opened e4 and eventually lost after Kd1 allowed a hidden capture from d4, with 52.6 seconds remaining. In seed 2211752007 as Black, the combined variant opened …d5 and won, while the control opened …Nf6 and lost with 172.8 seconds. The arms had already chosen different moves on their very first decision. A final-board explanation can identify the threat, while attributing the entire swing to the opening choice would require a paired intervention at that move. [White loss](../results/sketch5-v6-survival-exchange-2026-11-21-v1/match/combined-2211752003-white) · [Black win](../results/sketch5-v6-survival-exchange-2026-11-21-v1/match/combined-2211752007-black)

## Predicting which pieces survive six plies

We trained a small model to predict the chance that an individual piece is captured over the next six plies under fog. The question for move choice is whether the material we expect to keep helps select the higher-scoring continuation. The fit tracks each piece through moves, castling, promotion and en passant. It uses both armies and drops positions without six observed future plies. Entire games sharing reserved seeds or openings were excluded from training. [Design](../benchmarks/v6_piece_survival/design.md) · [Data inventory](../results/local-v6-piece-survival-2026-11-21-v1/inventory.json)

The fit used 420,351 labeled pieces in 255 games. On 173,920 held-out pieces from 100 games and 50 opening groups, the capture-probability Brier score was 0.0622, compared with 0.0727 using piece, phase and turn alone. The mean squared error for the future material balance was 4.19 squared pawns, compared with 5.06 when carrying today's material balance forward. On this predictive task, knowing attackers, defenders and visibility helped. [Model and predictive results](../results/local-v6-piece-survival-2026-11-21-v1/summary.json)

For move choice we scored V6's move and one alternative using twelve weighted quantiles of its private search roots, sealed the choices, and then opened four paired terminal repetitions per start. Across 30 starts the model switched five. It earned 0.454 points per start, existing V6 earned 0.450 and choosing by ordinary material earned 0.475. The paired interval for its gain over V6 was −0.054 to +0.063. It missed the switching and point-gain gates. This candidate ends at the replay stage. [Sealed decisions](../results/local-v6-piece-survival-2026-11-21-v1/sealed-choices.json) · [Evaluation](../results/local-v6-piece-survival-2026-11-21-v1/summary.json)

All 120 paired repetitions had six recorded plies after both alternative moves. On those actual branches, predicting the difference in material between the alternatives had mean squared error 3.19 from V6's private boards, versus 5.56 from the immediate material difference. Postgame access to the actual board lowered the error further to 2.50. The player only used its private roots. [Branch audit](../results/local-v6-piece-survival-2026-11-21-v1/branch-material-audit.json)

| Opening | Change chosen by forecast | Alternative minus V6 material six plies later | Terminal points, alternative vs V6 |
| --- | --- | ---: | ---: |
| pilot-02, White | Bc4 in place of Ng5 | +2.00 | 4 vs 2 out of 4 |
| pilot-38, Black | …e4 in place of castling | 0.00 | 0 vs 1.5 out of 4 |
| pilot-48, Black | …Bd5 in place of …Bc4 | −2.75 | 2 vs 4 out of 4 |

At pilot-38 the model valued pushing the pawn 0.74 pawns above castling. It gained zero material on average at the horizon and lost all four games. At pilot-48 the model's difference was +0.80 from the sampled boards and −0.11 when graded on the actual board. These examples isolate two possible errors: the roots can misrepresent the immediate exchange, and winning material over a short horizon can be a poor objective for a decision involving king safety. The selected pairs are too few to measure how often either error occurs in tournament play. [Per-move forecasts and outcomes](../results/local-v6-piece-survival-2026-11-21-v1/branch-material-audit.json)
