# More private-history data at fixed training work

The previous marginal weighting models reduced training error by about 20%,
but improved separate development error by only 1.53% and 0.04%. Both failed.
This experiment asks whether broader authentic search-root data generalizes
better, with architecture and optimizer work held fixed.

## Data and qualification

The archive census verified 623 consumed games and 641,100 saved roots against
the actor's private observation. Both colors of each seed/opponent family stay
together. Exact trajectory and 24-ply opening overlaps connect whole families;
any fit family connected to development is excluded. This removes 84 archived
games and four recent fit games. Duplicate private trajectories are also
excluded deterministically, without looking at outcomes or model predictions.

- Narrow fit: 68 games, 34 families, 2,212 eligible positions.
- Broad fit: those 68 plus 395 archived games, 232 families, 14,177 positions.
- Development: 72 games, 35 connected families, 2,404 positions. Two nominal
  pairs share an opening, so they form one uncertainty cluster here.

The development games have already been inspected and scored in earlier
studies. This is a development comparison, not a new held-out test. Old timing
failures remain in the evidence ledger; their private traces are development
data and are not relabeled passing matches.

The new cache retains actual searched roots, not the separate sample of 256
belief boards. Inputs contain frozen causal private-history activations, root
enemy placements, duplicate multiplicities and private hidden-square masks.
Referee-derived target placements enter only after input hashes are sealed.
No outcome is a model input. No extra raw density evaluation is performed on
additional fit games; raw-control weights remain available on development.

The export passed 395 redaction checks and 790 temporal-prefix checks. An
independent review reconstructed all 445,720 eligible roots, targets and masks,
and reexecuted 1,070 frozen encoder sequences with zero discrepancy. Sampling,
gradient/checkpoint round-trip and rejection checks also passed. Evidence:
`results/local-root-scale-review-2026-11-13-v1/review.json`.

## Matched study

Protocol: `benchmarks/plans/sketch5-root-scale-development-2026-11-13-v2.json`.
The V1 upload dry-check rejected an unnecessary inherited raw-score cache. V1
never uploaded or trained. V2 pins only runtime source, qualified input caches
and their reviews; model, seeds, data, budgets and gates are unchanged.

Four fits compare Narrow and Broad for each of two fixed seeds, 2101137101 and
2101137102. Each seed has an unchanged frozen raw encoder (2001 or 2002), and
both dataset arms start from identical head weights. The head has 38,529
parameters and retains half-uniform probability mass on every search root.

Every fit takes exactly 4,096 AdamW updates of 16 positions, learning rate
0.001, weight decay 0.0001 and gradient cap 1. Sampling is uniform by eligible
connected family, then game, then position, with replacement. Thus larger data
does not buy more optimizer updates. Four parallel one-thread CPU lanes on
Sketch5, CPUs 48–51, share the parent compute/source locks and 64 GiB aggregate
RSS watchdog. The hard wall budget is 30 minutes. GPUs are unnecessary for
this small cached-input head.

All four final checkpoints seal before any development scoring. No intermediate
checkpoint or seed selection is permitted. Both Broad fits must satisfy the
previous prediction gate: at least 2% hidden-square Brier improvement versus
uniform and placement-structure controls with positive paired 95% intervals,
and no mean regression in hidden/occupied/empty Brier or represented-placement
NLL versus uniform, structure or raw density weighting. In addition, Broad must
improve hidden Brier over its matched Narrow fit with a positive paired 95%
interval and avoid regression on the other three metrics. Bootstrap seed is
2101137301 with 10,000 resamples of the connected development families.

Any execution or provenance failure stops the study and preserves every output.
A failed cohort does not authorize retuning these games. A passing development
cohort still requires an independent score audit and separately registered fresh
prediction validation before any playing integration. No automatic strength
games, submission/default change or upload follows.

## Closed result and independent audit

All four fits completed on Sketch5 at 20:33 UTC. Each used exactly 65,536
position draws and 4,096 optimizer steps; paired initial weights matched.
The parent job took 59.27 seconds and peaked at 3.12 GiB aggregate RSS.
These are cached-feature head fits, not end-to-end encoder training.

| Seed | Narrow hidden-square Brier | Broad hidden-square Brier | Broad gain over uniform | Broad prediction gate |
| --- | ---: | ---: | ---: | --- |
| 2101137101 | 0.205156 | 0.191848 | 7.16% | Pass |
| 2101137102 | 0.208840 | 0.195078 | 5.60% | Fail: represented-placement NLL versus raw |

Uniform Brier is 0.206649. Broad beats Narrow for both seeds, with positive
family-paired 95% intervals for the hidden-square improvement. Both also improve
occupied-square, empty-square and represented-placement NLL relative to Narrow.
However, seed 7102's represented-placement NLL is 2.441924 versus 2.400524
for its raw-density control. Lower is better. The required two-seed cohort gate
therefore **failed**. Do not select the passing seed or waive this requirement.

The first independent Mac score replay failed the existing 2e-6 parity
assertion. Its failure remains preserved; this does not qualify cross-platform
numerical portability. The unchanged reviewer then ran on the original Linux
runtime under a separate protocol. It passed all 9,616 model/context score
reexecutions with zero discrepancy, verified equal work and all input hashes,
and independently reconstructed the metrics, bootstrap and failed gate. This
establishes original-runtime reproducibility; the Mac mismatch remains a
separate portability limitation.

Review job `sketch5-root-scale-review-2026-11-13-v1` completed at 20:38 UTC,
exit code zero; exact supervisor 2472598 was verified absent at 20:41 UTC
before one closed fetch. See
`results/sketch5-root-scale-review-2026-11-13-v1/review.json` and
`results/root-scale-closed-audit-status-20261113.json`.

Broader authentic data helps this predictive component. It does not establish
stronger moves, fix missing belief support or qualify any model for submission.
These development games are consumed. No new games, seed selection, integration,
default change or upload follows. The separate
[cross-game research review](imperfect-information-research-2026-11-13.md)
sets out architectural alternatives rather than retuning this failed cohort.
