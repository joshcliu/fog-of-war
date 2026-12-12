# Explicit inventory inputs: completed development result

The Sketch5 study completed at14:24:09UTC in27.14minutes. All14workers passed;
the exact supervisor1920187was verified absent. All2534local and1remote input
pins matched. The independent local closure review checked192closed artifacts,
reconstructed the grouped split, fixed checkpoint selection and bootstrap/gate
arithmetic. **Both seeds failed the registered development gate.** No models
enter the bot and no games, fresh-holdout collection or confirmation follow.

The954fit/250development games were grouped from an already-used1204game
training pool.248development games/98families have the post-opening metrics;
two short games remain recorded but have no such score. These are development
results, not fresh generalization or playing-strength evidence.

| Seed ending | Arm | Post-opening log loss | Overall sampled Brier | Occupied-square Brier |
| --- | --- | ---: | ---: | ---: |
| 1101 | Raw | 0.505214 | 0.283978 | 0.879987 |
| 1101 | Inventory | 0.458491 | 0.299763 | 0.915212 |
| 1101 | Budget inputs | 0.441563 | 0.291060 | 0.896364 |
| 1102 | Raw | 0.505004 | 0.284856 | 0.866251 |
| 1102 | Inventory | 0.454937 | 0.298784 | 0.914487 |
| 1102 | Budget inputs | 0.434965 | 0.290740 | 0.894433 |

Lower is better for every metric. Versus the matched inventory control, budget
inputs reduce log loss by3.69%/4.39%, below the5%gate. Absolute paired-family
95%gain intervals are[0.01513,0.01880]and[0.01829,0.02177], so the improvement
is consistent in this development sample. Both sampled Brier metrics improve
against inventory-only but remain worse than raw. Occupied-square disadvantages
against raw are0.01638/0.02818, with both paired intervals entirely adverse.
The failure is not only missing an arbitrary likelihood threshold.

Early-half sampled Brier is better than raw by0.00395/0.00475; late-half is worse
by0.01774/0.01612. These slices were diagnostic, not selection criteria. They
suggest that explicit counts relieve part of the problem but do not resolve
late placement quality. Geometry correlates with generation order, so this
pattern alone does not prove a causal decoder failure.

All constrained proposals pass inventory checks; raw violates them in95895and
96007of126400proposals per seed. This does not make raw a valid joint-board
replacement, despite its better marginal scores. Each arm produced1975contexts
of64proposals. Budget full-prefix encoding/generation/audit CPU p95was236.84and
234.98ms on Sketch5, below250ms. These latency measurements differ from the
separate incremental NumPy scorer qualification and must not be pooled.

## Next bounded architectural question

The current decoder receives a square's16channel local encoding, an8channel
coordinate embedding and a64value compressed history. Its two3x3convolutions
have a5x5local receptive field. There is no direct decoder attention over other
board squares. This is a code observation, not proof that larger context helps.

Next qualify an optional cross-attention context over all64private spatial
encodings, retaining the same history encoder, inventory constraints and prefix
budget features. Queries use current private context; keys/values contain only
private spatial encodings and coordinates. Hidden target labels must never
enter attention. Preserve exact disabled and zero-output parity, causal-prefix
behavior, sampling/teacher likelihood identity and deadline atomicity before
any fit. A future matched development comparison needs separate registration,
fresh model seeds and unchanged complete-arm selection; failed weights will
not be retrained or selected. This is a different representational hypothesis,
not a threshold relaxation or a promised stronger bot.

Ataraxos provides architectural motivation: its belief decoder attends to a
transformer-encoded information state. Its belief, rollout and value models also
share a self-play-policy interpretation. Our mixed public-policy data and Misty
search do not reproduce that relationship, so its search guarantee cannot be
claimed for this hybrid. These are design constraints, not evidence that the
new attention layer will improve chess. [Primary methods](https://arxiv.org/html/2511.07312v2).

Records: `results/sketch5-budget-development-2026-11-13-v2`,
`results/budget-development-final-status-20261113-v2.json`, and
`results/local-budget-development-review-2026-11-13-v1/review.json`.
The original upload-only V1 failure remains preserved; no scored run was rerolled.
The submitted/default checkpoint and paused automations are unchanged.
