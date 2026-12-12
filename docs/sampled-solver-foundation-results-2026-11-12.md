# Root-sampled solver foundation results

**Completed: mechanics passed; efficiency/usefulness gate failed.** Do not rerun
this study or integrate the root-only candidate on the strength of its mechanics.
Independent audit: `results/sampled-solver-foundation-review-2026-11-12-v1.json`.

[Frozen protocol](sampled-solver-foundation-2026-11-12.md).

## Completed results

Job PID3584400 finished on Sketch5 in14.63seconds, including poker checks and
eight parallel tree comparisons. All14local source/input pins and15remote hashes
were unchanged. The independent audit verified all45training runs' final policy
evidence: five poker runs and40saved-tree runs. No engine, full chess game,
Stockfish instance, GPU, default change, or arena upload was involved.

All raw-update checks passed, with maximum private-tree discrepancy3.55e-15.
All eight private graphs passed action consistency and perfect recall. Exact best
responses agreed with brute-force responding strategies on the poker fixtures;
the specified analytic equilibrium had value-1/18 and zero gap. The largest final
poker gap among all five runs was0.01538, below the0.04gate.

| Tree | Dense gap | Sampled median gap | Sampled / dense time |
|---:|---:|---:|---:|
| 0 | 0.005396 | 0.003928 | 1.20 |
| 1 | 0.003512 | 0.004075 | 1.33 |
| 2 | 0.004684 | 0.003262 | 1.48 |
| 3 | 0.007501 | 0.007361 | 1.29 |
| 4 | 0.004362 | 0.003895 | 1.61 |
| 5 | 0.004627 | 0.004348 | 1.21 |
| 6 | 0.002337 | 0.001203 | 1.40 |
| 7 | 0.008299 | 0.008162 | 1.29 |

At the final matched-node-work checkpoint, all eight cases met the quality
tolerance and seven had a lower sampled median gap. The median time ratio was
1.3103, failing the<=0.80requirement. Sampling one root alone did not make this
Python implementation faster at equal work. It required about6,400small passes
versus200dense passes; repeated per-pass setup/commit overhead is a plausible
mechanism, not a separately profiled causal finding.

This is a negative result for the specified root-only efficiency hypothesis,
not a refutation of all MCCFR variants or native implementations. The frozen
gates are not relaxed. A separate follow-up could sample opponent actions inside
each root (external sampling), which is a different way of reducing traversal
work. It needs its own estimator/averaging checks, fresh seeds, and predeclared
quality-per-work and quality-per-time comparisons. No such job is launched yet.

The post-run report is separate from the frozen protocol. A temporary local
results annotation was removed from that protocol and its exact registered hash
restored; no study input, seed, gate, or remote execution was changed.
