# Why the solver took the rook gamble

In case 333, White's 42.Rd8 attacks Black's king along the eighth rank. If Black has the unseen rook on c8, Black can answer …Rxd8 and White cannot immediately recapture. All 14 complete compatible FENs appeared in both the archived high-work RC18 trace and the new reconstruction; two contain the rook on c8. The original timed worker saved its move but no action ranking. The archived RC18 high-work trace saved board identities and weights, the played policy and available responses to Rd8. Its tree and per-action utility vector were not serialized. [Previous study](../rc18_quiet_frontier/postmortem/README.md)

The new read-only probe used the same private history, recorded own moves, bank, model, seed, and 5,200 final-turn expansion attempts. The ranking rule was sealed before reading fork outcomes. Pick the highest final own-infoset utility among alternatives to Rd8, with UCI lexical tie-breaking. The new RC18 run chose Rd8 and its highest-utility alternative was **42.Rg1 (g6g1)**. It used 3,860 expansions in 145 solver iterations, compared with 4,044 for archived RC18 and 5,151 for the historical RC12c move. The actual sampled identities remained the same 14 FENs, but their weights and carried trees changed. The fresh probe assigned all 14 a two-ply retained trail. Those three stored positions do not establish a Black private history from move one. [Sealed protocol](plan.json) · [Decision receipt](../../../results/arena-route/rc18-rd8-root-action-values-20261202-v1/decision.json)

| Quantity in the new probe | Rd8 | Rg1 |
| --- | ---: | ---: |
| Utility on the last own-player regret pass | 0.4540 | 0.5166 |
| Raw final strategy probability | 28.77% | 11.15% |
| Cumulative positive regret | 1.235 | 0.443 |
| Committed move probability | 100% | 0% |

The accumulated regret and predicted update put Rd8 first in the final strategy; purification committed to it. Rg1 ranked first over all moves by last-pass action utility. Stock's separately reconstructed preferred move Rf6 ranked third in the new probe. The measurements below use final policy-weighted subtree values after the opponent iteration. They can differ from the utility saved during the preceding own-player iteration. Values are bounded internal engine units from White’s perspective. They are not calibrated win probabilities.

| 14 new subtree values weighted by archived RC18 priors | Board count | Prior mass | Rd8 | Rg1 | Rd8 minus Rg1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Black rook on c8 | 2 | 13.38% | −0.782 | +0.573 | −1.355 |
| Other rook placements | 12 | 86.62% | +0.722 | +0.486 | +0.236 |
| All compatible boards | 14 | 100% | +0.521 | +0.498 | +0.023 |

The solver preferred Rd8 by backed value on 11 of the 12 boards without the c8 rook. On seven, each positive-probability Black response immediately exposed the king to capture. These seven account for 62.74% of archived prior mass conditional on the 12. Each had an expanded legal escape with zero policy probability: …Ke7 or …Kf7 from f8, or …Kh7 from h8. The solver modeled a real fog threat and assumed Black would miss it on all seven. Whether v10 actually overlooks it is a points-and-first-reply question for the paired continuation study. On the two c8 placements the model selected …Rxd8 with probability one.

Weighting matters on this decision. The archived *final reach* put 30.51% on c8, reversing the aggregate difference on the same new values to −0.016. The new reconstruction’s own prior put 12.62% on c8, and its reach put 25.23% there. Either set of weights is specific to its tree. Using the archived priors on new values is a sensitivity analysis. The independently sealed move choice used only the new solver's own final utility ranking. [All 14 boards, weights, trail and replies](../../../results/arena-route/rc18-rd8-root-action-values-20261202-v1/analysis.json) · [Raw action-by-board trace](../../../results/arena-route/rc18-rd8-root-action-values-20261202-v1/values.tsv)
