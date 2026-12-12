# Native solver comparison results

**Correctness passed; external sampling failed the equal-time usefulness gate.**
This closes the native finite-graph comparison without integrating a new solver
into the playing bot. No full chess games or arena submissions were run.

Sketch5 job `sketch5-native-sampling-2026-11-12-v1`, PID 1047138, completed in
61.81 seconds inside its runner. It compiled both release and instrumented
sanitizer builds, passed their contracts, and completed eight parallel graph
comparisons. There were 154 finite-game training runs: ten poker checks, 128
paired comparison runs and 16 separate profiling runs.

The independent audit passed 21 local input/source pins, 23 unchanged remote
input/compiler/interpreter hashes and two unchanged generated binaries. All
processes exited cleanly. No source, seed, criterion or result was overwritten.

## Correctness evidence

Both builds passed independent path-oracle comparisons, exhaustive sampled-update
expectations on small games, explicit-schedule trajectory parity, perfect-recall
checks and poker convergence. Maximum raw-update error was 3.55e-15; maximum
trajectory error was 5.33e-15. The largest final poker gap was 0.00724, below 0.04.
Native parser tests rejected cycles, inconsistent action counts and forgotten
own-action histories, with the expected distinct error reasons. Undefined-
behavior/bounds sanitizers and standard-library assertions reported no issues;
this does not prove absence of every possible memory error.

## Equal-time comparison

Both algorithms use the same native array representation and compiler flags.
The final checkpoint is four seconds of solver work on each fixed private graph.
Policy export and exact best-response audits are outside that timer.

| Tree | Dense median gap | Sampled median gap | Median paired gap ratio |
|---:|---:|---:|---:|
| 0 | 0.00002769 | 0.00004447 | 1.62 |
| 1 | 0.00001396 | 0.00003941 | 2.88 |
| 2 | 0.00002294 | 0.00003594 | 1.55 |
| 3 | 0.00005039 | 0.00014101 | 2.81 |
| 4 | 0.00001476 | 0.00004339 | 2.86 |
| 5 | 0.00003124 | 0.00013190 | 4.10 |
| 6 | 0.00001072 | 0.00005189 | 4.62 |
| 7 | 0.00004793 | 0.00008627 | 1.81 |

The median paired gap ratio across trees was **2.835**, failing the <=0.80 gate.
All eight graphs met the separate absolute non-regression tolerance and every
worst-seed check passed, but those do not override the failed primary ratio.
The largest time-checkpoint overshoot was 9.17 ms, below the 250 ms limit.

At equal node work, the median paired gap ratio was 0.920 and the runtime ratio
was 2.469. This work checkpoint was 10,000 tree equivalents; the earlier Python
experiment used 200, so their work-quality ratios are not directly comparable.
The native experiment does establish that removing Python dictionaries alone
did not make this external-sampling implementation preferable on these graphs.

## Profiling and actual root policies

Separate instrumented runs reported median phase shares of approximately:

| Arm | Policy construction | Traversal excluding policy construction | Commit |
|---|---:|---:|---:|
| Dense | 14% | 81% | 4% |
| Sampled | 22% | 64% | 8% |

These shares include profiling overhead and are not release-throughput estimates.
They do not isolate all causes of the gap. A typical four-second run completed
about 33,128 dense rounds or 1.58 million sampled rounds; a sampled round sees far
less of the tree and is not comparable to a dense round as a unit of useful work.

A post-hoc audit of saved average policies found the **same top-probability root
action in all 32 paired comparisons**. Median total variation of the root policy
was 0.000212, maximum 0.0190. Thus the higher relative equilibrium error did not
change top-one extraction on this sample. This is not a replay of actual bot
decisions: uniform root chance, fixed leaves and the absence of the live root
gadget make these surrogate games different from the original live search.

## Research decision

Defer further sampling optimization on these small development graphs. Neither
Python nor native external sampling earned integration. The checked native dense
solver remains a diagnostic reference, not a new submitted checkpoint.

The next architecture question is continuation-value quality. Earlier full-game
losses often had nonempty beliefs and represented the bad outcome, yet preferred
it under aggregate continuation values. That does not prove a value bug or that
another action would win. It motivates measuring actual private-history
continuations before proposing a learned information-state value model.
See [continuation-value direction](continuation-value-direction-2026-11-12.md).

Evidence: [frozen protocol](native-sampled-solver-protocol-2026-11-12.md),
`results/native-sampling-review-2026-11-12-v1.json`,
`results/native-sampling-root-policies-2026-11-12-v1.json` and
`results/sketch5-native-sampling-2026-11-12-v1/gate.json`.
All prior failures and strong historical opponents remain preserved.
