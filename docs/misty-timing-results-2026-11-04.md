# Isolated Idle Budget timing results

All three Linux screens finished against frozen Misty Idle Budget. Only the
clock-dependent turn allowance changed; the evaluator, guards, one-second idle
reserve, 262,144-world belief, 32 search roots and 8,192-node limit stayed fixed.

| Policy ceiling | Points / 24 | W / D / L | Paired bootstrap 95% score interval | Mean actual decision time | Emergency decisions |
| --- | --- | --- | --- | --- | --- |
| Conservative, 2 seconds | 9.5 | 7 / 5 / 12 | 20.8–58.3% | 1.63 seconds | 27 |
| Moderate, 4 seconds | 13.5 | 12 / 3 / 9 | 43.8–68.8% | 2.59 seconds | 6 |
| Aggressive, 6 seconds | 13 | 11 / 4 / 9 | 33.3–75.0% | 3.02 seconds | 5 |

These are ceilings, not fixed per-move spending. At 180 seconds remaining and
increment 2, their allowances are 2/4/6 seconds, compared with the parent's 5.
At 60 seconds remaining they are 1.04/2.08/3.12 seconds, compared with 2.6.

No arm reached the preregistered 15-point advancement threshold. All 72 screen
games and 24 safety games had clean independent replay, identity, clock and
failure audits. The worker completed with exit code zero and was absent at the
terminal status check. No candidate was selected, no confirmation launched,
and no default changed. None of the intervals establishes superiority.

Extra time did change behavior: conservative/moderate/aggressive recorded
1/3/10 successful idle continuations and 515/363/154 incomplete optional guards.
The corresponding decision counts were 1,104/1,258/1,222. These descriptive counts
come from different game trajectories; they do not establish causal strength
effects or justify another parameter sweep. The conservative short-clock policy
also conflicts with the unchanged one-second reserve, documented in the earlier
mechanism review. Keep the existing Idle Budget policy pending a distinct,
evidence-based hypothesis.

Evidence:

- [Frozen protocol](../benchmarks/plans/sketch5-misty-time-allocation-2026-11-04-v2.json)
- [Completed cohort](../results/sketch5-misty-time-allocation-2026-11-04-v2/progress.json)
- [Independent terminal audit](../results/macos-misty-timing-terminal-review-2026-11-04-v1/audit.json)

The audit ran locally on sealed Linux records. This does not mix Mac strength
games into the Linux cohort.
