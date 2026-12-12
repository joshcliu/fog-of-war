# Storage improved; current-belief coverage did not

All 48 registered private-history filters completed. Integrity, clocks, memory,
the retirement mechanism, representative hazards and conditional prediction
checks passed. Current/useful coverage and improvement over the control failed.
No playing integration or games follow. The frozen submission is unchanged.

| Measure | Old retirement barrier | Quiescent retirement |
| --- | ---: | ---: |
| Current support on native-live checkpoints | 141/175 | 140/175 |
| Informative posterior on native-live checkpoints | 119/175 | 118/175 |
| Complete queried endpoints | 115/176 | 115/176 |
| Informative late checkpoints | 42/80 | 42/80 |
| Median peak live states | 206,297 | 108,396 |
| Maximum peak live states | 1,090,555 | 512,230 |
| Maximum child peak RSS | 2,019 MiB | 1,385 MiB |
| Streams reaching the service memory ceiling | 4 | 0 |
| Total transitions | 54.29 million | 54.46 million |
| Total charged inference/readout seconds | 402.9 | 421.0 |
| P95 charged time / allowance | 0.927 | 0.919 |

Both arms had the same learned prior, scheduling policy, original move allowance
and measured-memory capacity controller. The candidate retired 10.90 million
objects versus 3.07 million and recorded fewer transposition merges. Recreating
consumed objects saves memory but can lose memoized transition preparation;
the observed trade did not improve timely inference. This does not undo the
mechanics result that probability contributions survive retirement and deadlines.

There were no gained informative checkpoints and one lost checkpoint: seed
659117135, Black, ply 33. The candidate had 717 current states versus 954; its
unfinished-mass bound was 0.151 versus 0.0186. By ply 35 both arms completed the
same 21,691-state endpoint. This is a deadline difference, not contradiction or
permanent information loss.

## A concrete backlog

In seed 659117128 White, both arms had tens of thousands of current states at
plies 14 and 16. At ply 24 neither had a current endpoint. At ply 64 the new
component still had none, despite 4.61 million cumulative transitions, no memory
stop and 268,996 pending nodes. Its last retirement boundary was at event 15.
That field is a diagnostic, not a complete pending-depth histogram. Together
with the source's absolute-mass priority it suggests that old high-mass prefixes
can dominate service while much lower-mass paths need to catch up through many
new observations. A schedule ablation is needed to establish that mechanism.

The memory hypothesis is closed: eliminating the old retention barrier alone
did not fix the backlog. Increasing memory again is not the indicated next step.
A bounded next hypothesis is to finish at least one compatible path to the
current endpoint before returning to mass-prioritized broad refinement, while
retaining every unfinished contribution and the existing fairness service.
Finding one path is not an informative posterior; the same uncertainty and
prediction checks must still apply.

## Forecast quality and limits

On the 118 informative/native-live comparisons, hidden-square Brier was 0.1503
versus 0.1970 for recorded v5 roots, king-location Brier 0.3037 versus 0.3984, and
all-action geometric exposure Brier 0.00357 versus 0.00417. The seed-paired 95%
interval for native-minus-candidate hidden error was [0.0402, 0.0593]. All 24
streams contributed, including 72 hazardous actions across 13 games. These are
conditional prediction results; missing forecasts remain failures. Geometric
exposure does not model terminal wins/draws and is not a tactical policy.

Eight fresh exact projection/metric checks and eight allocation-denial/resume
checks preceded the history runs. The local audit verified 245 source/input pins,
472 sealed files, three binary hashes, disjoint CPU lanes, capacity decisions,
coverage, charged costs, all-action score arithmetic and the paired interval.
Supervisor 958582 completed at 23:00:08 UTC and was verified absent at 23:00:53.
Twenty-four disjoint four-logical-CPU lanes ran the independent filters.

- Protocol: `benchmarks/plans/sketch5-quiescent-frontier-histories-2026-11-17-v1.json`
- Local audit: `results/local-quiescent-frontier-history-review-2026-11-17-v1.json`
- Paired trace analysis: `results/local-quiescent-frontier-stall-analysis-2026-11-17-v1.json`
- Sealed forecasts and post-seal audit: `results/sketch5-quiescent-frontier-histories-2026-11-17-v1/`
