# Recurrent self-play: training audits

## First seed complete; second seed still training

At the 22:16 UTC fetch, the first seed completed 250,403 decisions across
7,616 games and 119 updates in 948.8 seconds. Its initial, scheduled and final
checkpoint file hashes match their recorded manifests. The second seed had
completed 94,545 decisions, 5,120 games and 80 updates. Passive referee replay
and ledger checks passed for all 12,736 closed games, with no policy/engine
calls and all 23 live source pins unchanged.

In the first seed's final eight batches, 98/512 games ended with the privately
certifiable danger label below, versus 349/512 in its first eight. For the second
seed, the corresponding partial-training comparison is 177/512 versus 341/512.
These are changing self-play distributions, not fixed-opponent strength scores.
The first seed's final eight batches averaged 40.30 plies and minibatch entropy
1.20; the second seed's latest eight averaged 34.99 plies and entropy 1.24.
Neither shorter games nor concentrated policies are independently success criteria.

Evidence: [119/80-update audit](../results/selfplay-training-private-audit-2026-11-10-first119-and80.json)
and [checkpoint manifest](../results/selfplay-pilot-checkpoints-2026-11-10-first-seed-complete.json).
The worker must finish the second seed and all 512 preregistered held-out
diagnostic games unchanged before a learning conclusion or new training launch.

The isolated sequence-encoder throughput probe is now fully prepared with 36
input hashes. It uses the first seed's initial, scheduled 25k and scheduled
100k checkpoints with their immediately following complete private batches,
chosen by schedule rather than outcomes. Output/gradient/full-update parity and
both baseline-first and candidate-first timing orders must pass. Its
[prepared protocol](../benchmarks/plans/sketch5-selfplay-sequence-throughput-2026-11-10-v1.json)
is not registered, uploaded or executed; terminal pilot review precedes dispatch.
The diagnostic discards all updated weights and cannot establish strength.

## Earlier 90-update snapshot

This is a passive replay and log audit of 5,760 completed training games and
173,628 decisions from the first seed. It makes no policy or engine calls and
uses no held-out evaluation results. All 23 live source pins are unchanged.
Batch seeds are unique; behavior/model digests form a continuous chain; recorded
moves, terminal outcomes and final positions match the course referee; update
metrics are finite. The frozen pilot remains running unchanged.

| Training window | Games | Mean plies | Losses with privately certifiable danger | Such losses with a truth-only escape |
| --- | ---: | ---: | ---: | ---: |
| Updates 1–8 | 512 | 32.09 | 349 | 349 |
| Updates 24–31 | 512 | 19.12 | 352 | 352 |
| Updates 83–90 | 512 | 39.87 | 155 | 155 |

“Privately certifiable danger” means that after the recorded own move, the
actual attacker was already visible before the decision, and a sliding attack's
intervening squares were all known clear after accounting for that own move.
Unknown squares never become clear from referee truth in this label. Leaping
attacks need no intervening-square information. This is a last-decision label,
not the cause of the entire loss. A truth-only escape is not claimed safe across
all possible hidden boards or identifiable from the player's history.

For example, training game 75200000 ended after White's f2-f3 at ply 26 while
an observed attacker on e4 attacked the king. Referee replay finds king-safe
alternatives d2-e3, d2-e1, d2-d1 and d3xe4. These alternatives are post-decision
audit evidence; none is inserted into training or supplied to the actor.

The later drop in this error label is encouraging but does not establish
strength: both self-play opponents and their position distribution change.
Games first shortened and then lengthened, illustrating why length alone is
not a progress metric. The fixed initial/final rule-opponent comparisons remain
the preregistered learning test. No intermediate model is selected by these data.

In the latest eight audited updates, optimization consumed 80.7% of collection
plus update wall time. A separate, unexecuted training-only candidate batches
the spatial encoder across time while retaining the exact ordered GRUCell.
Output/gradient/full-update equivalence and paired throughput checks are required
before it can be used in a future training protocol. The live pilot is unchanged.

Evidence: [full audit](../results/selfplay-training-private-audit-2026-11-10-first90.json),
[passive audit source](../benchmarks/selfplay_foundation/audit_training.py),
[throughput design](../benchmarks/plans/sketch5-selfplay-sequence-throughput-design-2026-11-10.json).
