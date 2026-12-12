# Weighted path completion passes its first mechanics qualification

The separate sampler completed 96 comparisons on Sketch5: 12 small private
trajectories, two priors, and four states of the exact frontier. The independent
Python-rule audit verified 94,208 trials, including 60,366 positive-weight
current endpoints. Exact partition expectations, every sampled path and its
importance correction passed. This qualifies a component, not playing strength
or real-history latency. Frozen v5 remains unchanged.

The sampler chooses among current contributions, unstarted pending increments
and active increments' unvisited move suffixes. It then repeatedly proposes a
legal move consistent with the next recorded private observation. Each
restriction contributes its probability normalizer to the weight, so rare
compatible paths are not automatically treated as equally plausible. It leaves
the exact frontier unchanged and preserves its own unfinished scan and random
state when time expires. [Design and derivation](frontier-bridge-design-2026-11-17.md)

The qualification exercised 30 active-suffix partitions and 12 with overlapping
active and pending increments. Sixteen same-seed trials per nonempty partition
matched uninterrupted execution at 66,076 one-service pause boundaries.
Zero-time calls were inert; stale parents were rejected; four complete
contradictions were refused. Both deliberately corrupted records were rejected
by the independent checker. The maximum fixed-N absolute mass error divided by
the frontier's total mass upper bound was 0.04342, within the preregistered
Hoeffding tolerance. This bound is not a posterior-accuracy guarantee.

The run used 24 disjoint four-logical-CPU lanes, with a 4 GiB child limit and
240-second per-case watchdog. Maximum observed RSS was 112.04 MiB and maximum
case time 23.52 seconds, including diagnostic readout and Python checks. Those
figures do not estimate live inference cost on large beliefs. No production
draw-count limit was added; 1,024 draws and fixed pause counts are qualification
controls. Native code services work until its caller's deadline.

Independent local review verified 167 source/input pins, 238 sealed files,
binary SHA256 `630851bfbf32b511f576552cf2ea1d92e6d65a1382e9c64dc0c43ef867d5d118`,
counts and importance-weight arithmetic. The separate Python-rule inference
audit ran on Sketch5 under the compute lock. Supervisor 1095792 completed at
23:38:49 UTC, exit zero, and was verified absent at 23:39:15 UTC.

## Reporting correction

Post-seal inspection found a bookkeeping error in the runner's `distinct`
field: looking up missing exact-target keys in a `defaultdict` inserted
zero-weight entries. Forty records overstate the number of sampled distinct
states. The corrected maximum is **870**, not the recorded 4,612. The local
audit's original `maxFinalSupport` field was derived from that same counter and
must not be read as sampled diversity. The original artifacts are preserved;
the linked correction recomputes diversity directly from positive-weight trial
records. Exact target expectations, trial weights, path validity, sample counts
and qualification gates did not depend on that field. A successor runner and
reader must use `.get(key, 0)` rather than mutate the map while checking error.

## Next step

The current sampler borrows an immutable frontier. It intentionally rejects
new observations or parent updates. Before live use, an in-flight sampled path
must survive those changes without losing progress, mixing probability scales,
or publishing an old endpoint. The next design is
[persistent path completion across observations](persistent-frontier-bridge-design-2026-11-17.md).
It is design-only: no successor implementation, protocol, seeds or job yet.
Real-history forecast/cost qualification and playing tests remain unperformed.

- [Frozen protocol](../benchmarks/plans/sketch5-frontier-bridge-mechanics-2026-11-17-v1.json)
- [Remote independent review](../results/sketch5-frontier-bridge-mechanics-2026-11-17-v1/review.json)
- [Local artifact review](../results/local-frontier-bridge-mechanics-review-2026-11-17-v1.json)
- [Reporting correction and per-record counts](../results/local-frontier-bridge-distinct-correction-2026-11-17-v1.json)
- [Native sampler](../benchmarks/frontier_bridge/kernel.cpp)
