# External-sampling results

**Correctness passed; equal-time usefulness failed.** The new solver remains an
isolated diagnostic and is not part of any playing bot or arena submission.

Sketch5 job `sketch5-external-sampling-2026-11-12-v1`, PID 287035, completed in
58.93 seconds inside the runner. All 133 finite-game training runs finished:
five poker convergence checks and 128 private-tree comparisons. Eight graph
workers ran on separate physical cores, one thread each, with a 1 GiB per-worker
address-space limit. No GPU or chess engine was used.

The independent artifact review passed all 17 local pins and 18 unchanged remote
hashes, including the interpreter. All processes exited cleanly, the final
progress record is terminal, and the largest measured checkpoint overshoot was
0.0135 seconds. No failed seeds were rerun or graphs excluded.

## What changed

The new solver samples a chance root and opponent actions within that root,
while enumerating the updating player's actions. Both arms use alternating
ordinary regret matching with separately checked average-strategy accumulation.
This is external-sampling CFR, not a final-move guard or a change to the belief
set. The comparison uses fixed leaf evaluations and uniform chance over the
saved roots; it does not qualify the live Resolve/Maxmargin gadget.

Exhaustive enumeration of sampled opponent policies and roots matched an
independent terminal-path oracle for regret and average increments. The maximum
error in those small-game checks was 4.16e-16. Checks included unequal chance,
unequal sampling probabilities, zero-probability actions, and a shared opponent
information set appearing more than once within a sampled root. Perfect recall
and legal-action consistency passed on all eight private trees. The largest
final Kuhn poker gap was 0.00706, below the preregistered 0.04 limit.

## Equal-time result

Each graph used four paired seeds, with order alternated across pairs and
graphs. The table shows the final four-second solver budget. Exact best-response
audits and policy export were timed separately. Gap is the sum of the two
players' best-response gains in this fixed surrogate game; smaller is better.

| Tree | Dense median gap | Sampled median gap | Median paired gap ratio |
|---:|---:|---:|---:|
| 0 | 0.001646 | 0.002221 | 1.36 |
| 1 | 0.000914 | 0.001925 | 2.07 |
| 2 | 0.001306 | 0.001195 | 0.94 |
| 3 | 0.003649 | 0.005341 | 1.48 |
| 4 | 0.000863 | 0.001390 | 1.54 |
| 5 | 0.001991 | 0.002206 | 1.08 |
| 6 | 0.000678 | 0.000766 | 1.19 |
| 7 | 0.003183 | 0.005053 | 1.59 |

Six of eight graphs met the non-regression tolerance, all worst-seed checks
passed, but the median paired gap ratio across graphs was **1.419**, failing the
required <=0.80. Seven graphs had a worse sampled median gap at equal time.
These are solver errors, not win rates, Elo estimates or evidence of arena play.

## What the work curves suggest

At approximately equal node work, the median paired gap ratio was **0.640**,
while the median runtime ratio was **2.226**. The sampled estimator obtained
more useful learning per visited node, but this Python implementation spent more
time per visit. For example, tree 0 needed about 11,596 sampled rounds versus
100 dense rounds at its final work checkpoint; each sampled round visited about
90 nodes versus 10,484 for dense traversal.

Repeated strategy reconstruction, dictionary creation, sampling and committing
small update batches are plausible costs. They have not been separately profiled;
the data do not establish that a native implementation will win. A native
comparison must port **both** algorithms fairly, preserve the equations and
average strategies, and use fresh seeds and a new protocol. It must not reuse
the failed Python threshold as a passed result or silently tune to these trees.

The next bounded hypothesis is that a compact native implementation can retain
the observed work efficiency without the Python per-pass overhead. It is a
separate diagnostic, not an authorized strength claim or automatic integration.
See [native direction](native-sampled-solver-direction-2026-11-12.md).

Evidence:

- [Frozen protocol](external-sampling-protocol-2026-11-12.md).
- `results/sketch5-external-sampling-2026-11-12-v1/gate.json`.
- `results/external-sampling-review-2026-11-12-v1.json`.
- `benchmarks/sampled_solver/external_review.py` independently checked saved
  policies, final values/gaps, execution order, work accounting and provenance.

The prior root-only study and failed discovery full-game screens remain
unchanged. No default, automation, arena submission or historical checkpoint
was changed.
