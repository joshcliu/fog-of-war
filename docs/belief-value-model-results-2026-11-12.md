# Joint-belief prediction: completed negative result

All eight registered models completed on Sketch5, followed by one held-out
evaluation and independent server/fetched-artifact audits. The joint-board
representation failed every required predictive comparison. It is not integrated
into a bot; no strength games, default change or upload follow this study.

Job: `sketch5-belief-value-model-2026-11-12-v7`, completed at 08:26:27 UTC.
Study wall time was 850.07 seconds, with two parallel GPU fits and disjoint
four-logical-CPU lanes. Evidence:
`results/belief-value-model-review-2026-11-12-v7.json` and the job output folder.
The audit checked 8,962 local pins, 8,964 unchanged remote pins, all 320 saved
checkpoints and their validation-only selections, private wire reconstruction,
grouping, held-out predictions, bootstrap arithmetic and CPU latency records.

## Predictive results

Lower group-mean Brier error is better. Seeds are 94610001 and 94610002.

| Representation | Seed 1 | Seed 2 |
| --- | ---: | ---: |
| Calibrated search and private scalar features | 0.11046 | 0.11038 |
| Current observation and last-seen memory | 0.13113 | 0.13317 |
| History plus marginal board features | 0.16159 | 0.15428 |
| History plus joint board features | 0.15921 | 0.15285 |

Joint features have 44.1% and 38.5% higher error than calibration. Paired 95%
intervals for the absolute calibration-minus-joint improvement are
[-0.07288, -0.02803] and [-0.06691, -0.02156]: both favor calibration. Joint also
underperforms history in both seeds. It improves on marginal features by only
1.47% and 0.92%, below the declared 5% requirement, and both paired intervals
include zero. Several opponent, side and phase subgroups regress materially.

Both joint seeds pass end-to-end single-query CPU latency: 8.66 and 10.17 ms
p95, including encoding up to 256 sampled boards, below 50 ms. Cached batch-32
model-only p95 is 87.69 and 79.95 ms. These are different workloads; the single
query result does not qualify thousands of leaf queries or arena CPU parity.
Latency is not the failing gate.

## Data and interpretation

The sealed inventory contains 479 complete games: all 335 old corpus-V2
development games and 144 newly qualified IPC held-outs. The old five logging
violations remain failed engineering outcomes, and the entire earlier buffered
hold-out cohort with a missing actor stream stays excluded. Public arena games
are not part of this comparison.

Grouping leaves 140 training, 31 validation and 29 test families. The exports
contain 18,617 / 3,744 / 3,593 private decisions. Rows within a family are
correlated; 25,954 records do not mean that many independent games. Each family,
then game, perspective and turn receives equal weight at its respective level.

Joint and marginal models each have 37,801 parameters. Validation selected
epochs 2 and 3 for both. Joint validation errors subsequently rose from
0.1602 / 0.1671 at selection to 0.2633 / 0.2723 at epoch 40. History selected
epochs 5 and 4 and also deteriorated afterward. This is consistent with
overfitting; it does not isolate sample size, representation or target quality.
The compact calibrated baseline remains substantially stronger on this task.

This measures eventual points under recorded frozen policies at reached roots.
It does not measure move ranking, minimax value, counterfactual search leaves or
tournament strength. The opponent-policy ID is research conditioning metadata;
even a passing model would not directly qualify unknown arena opponents.
Do not tune these models on the now-consumed test families or relabel their
failure as evidence that learning can never help Fog of War.

## Next architectural decision

Do not spend on a playing integration of this outcome predictor. The earlier
private move predictor did show a held-out signal, but failed its 256-query
CPU latency gate. The newly collected public corpus offers a different target:
actions chosen by stronger players, rather than final outcomes of our existing
policies. Its coverage census found 44,756 decisions from the top five snapshot
teams, with substantial imbalance between teachers.

The next bounded question is whether a private-observation policy learned from
that stronger population supplies useful action proposals for search. Begin by
qualifying public private-history export, locally derived legal masks, grouping
and teacher weighting before any fit. An action proposal is not a calibrated
posterior over hidden boards or a counterfactual value. Keep a uniform-support
control, avoid inferring teacher distributions from one move, and separately
test eventual search integration against frozen v5 and the historical population.
This is the selected direction, not an implemented model or registered game run.

## Preserved execution failures

V3 failed imports before worker creation. V5 passed contracts but failed uv
inventory before export/fitting because its home cache was inaccessible. The
exact virtualenv interpreter and repository cache subsequently passed dedicated
qualification. A synthetic GPU study reproduced the deterministic CUDA
adaptive-pooling backward error and validated mathematically equivalent fixed
2x2 pooling for the fixed 8x8 input. No game labels or fits informed those repairs.
V7 was the first fitted attempt. Earlier plans, code and failures are preserved;
V4/V6 model fits never launched. No failed game or fit was silently rerolled.
