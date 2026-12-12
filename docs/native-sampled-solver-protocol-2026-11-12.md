# Native dense versus external-sampling CFR, V1

This separate diagnostic tests whether compact native storage preserves external
sampling's observed work efficiency at equal wall time. Both Python efficiency
gates remain failed. No playing bot, default, belief rule or arena submission is
changed. The native comparator is native dense CFR, not the slower Python arm.

## Fixed implementation

Both arms use the same C++17 graph representation, indexed information sets and
actions, double-precision regrets, lazy per-pass strategy computation, scratch
arrays and average-strategy accumulation. No per-node container allocation is
needed during a traversal. Each round updates White then Black under profiles
frozen within each pass. Ordinary cumulative regret matching is unchanged:
no CFR+ clipping, prediction, action pruning, PUCT, gadget or learned value.

The sampled arm draws a root according to chance and caches one sampled opponent
action per information set per pass. Updater actions are fully enumerated. The
root correction is target chance / draw probability. Average strategy is recorded
for the non-updating player, as derived and independently checked in the prior
[external-sampling protocol](external-sampling-protocol-2026-11-12.md).

Use the same release compiler flags for both arms: C++17, -O3, -DNDEBUG, -Wall,
-Wextra and -Werror, without fast-math or host-specific instruction tuning.
A separate build uses -O1, debug symbols, undefined-behavior/bounds sanitizers,
nonrecovering sanitizer failures and libstdc++ assertions. AddressSanitizer is
not used because its virtual shadow conflicts with the existing address-space
limits. Undefined-behavior checks do not prove absence of all memory errors.

## Qualification gate

Run both sanitized and release contracts before any comparison:

- Native dense raw deltas must match independent terminal-path enumeration.
- Native sampled raw deltas and node counts must match the Python sampled
  reference for explicit roots/pure opponent policies. Exhaustive enumeration
  of all possible policies and nonuniform root draws on small games must match
  the independent oracle in expectation. Raw tolerances: 1e-9.
- Cover uniform, deterministic and random policies; equal/unequal Kuhn chance;
  and a hidden-action fixture whose opponent information set repeats inside
  a root. Verify whole 32-round training trajectories against explicit Python
  schedules, including regrets, averages, normalized policies and visit counts
  after every pass. Trajectory tolerance: 1e-8. Matching RNG seed names across
  different RNG implementations is not treated as trajectory parity.
- Native graph validation rejects cycles, inconsistent action counts and a
  deliberately imperfect-recall partition. No failed graph is silently dropped.
- Kuhn's analytic equilibrium must have value -1/18 and gap below 1e-12.
  One dense plus four sampled native runs each use 20,000 full-tree equivalents
  of node work. Every final average policy must have gap <=0.04 and value within
  0.03 of -1/18. Both builds run these same correctness checks; they are not
  independent strength replicates.

The eight existing private graphs each receive additional dense path-oracle and
explicit sampled-update checks under their uniform, deterministic, random and
saved profiles. Validate perfect recall, disjoint histories and action consistency
in Python and the native input loader. Preserve derived graph files and mappings.

## Paired measurement

All eight previously inspected graphs are development fixtures. Their frontier
values remain fixed and root chance is uniform. This does not qualify the live
Resolve/Maxmargin gadget or an expanding tree.

Each graph has four fresh paired seeds. Run both native arms under two separate
budgets: 1,000 and 10,000 full-tree equivalents of visited nodes; and 1 and 4
seconds of measured solver wall time. Alternate arm order by graph/pair and
work/time mode order by graph. Use one lane per graph. Time checkpoints occur
after a complete batch of 16 two-player rounds in both arms; report actual work
and overshoot. Policy export and exact best-response auditing are outside the
solver timer and separately reported. This is a solver comparison, not a total
turn-time or arena-performance claim.

Primary usefulness gate at the final four-second checkpoint:

1. At least six of eight graphs have sampled median gap <=1.10 times dense
   median gap +0.0001.
2. Median across graphs of median paired sampled/dense gap ratios <=0.80.
3. Every seed has sampled gap <=2 times its paired dense gap +0.001.
4. All correctness, provenance and resource checks pass; maximum time checkpoint
   overshoot <=0.25 seconds.

Ratios use a 1e-9 denominator floor. Work curves are explanatory evidence, not a
second route to pass. Gates are fixed before execution and will not be relaxed.

Two extra instrumented runs per graph, at 1,000 tree-equivalents and a separate
seed, report policy construction, traversal excluding policy construction,
regret/average commit and readout costs. Instrumented runs are excluded from
the usefulness gate; their timing overhead is not treated as release throughput.

## Resources, provenance and stopping

Sketch5 only, parent source and compute ownership. Compile serially on one
assigned lane. Run eight graph workers in parallel on disjoint physical cores,
including each core's SMT siblings, with one thread and 1 GiB address-space limit
per worker. Preserve 16 GiB available-memory reserve. GPUs add no useful work to
this finite-graph test. Record hardware placement, load, memory, compiler version,
compiler/interpreter/source/input hashes and both generated binary hashes.

Build timeout 180 seconds; each contract/graph process timeout 300 seconds.
Stop on a compiler, contract, integrity, provenance or infrastructure failure.
Preserve all attempted artifacts; no output overwrite, seed reroll, graph
exclusion or retry after a failed gate. No automatic chess games follow a pass.

Plan: `benchmarks/plans/sketch5-native-sampling-2026-11-12-v1.json`.
Runner: `benchmarks/sampled_solver/native_study.py`.
Output: `results/sketch5-native-sampling-2026-11-12-v1`.
Seeds: contract 88900001, poker 88900011–14; graph i uses 88910001+10*i through
88910004+10*i; instrument seed 88920001+i.

If the gate passes, the next qualification must use new private graphs from
fixed prefixes of closed games, with selection frozen before extraction and
no referee information supplied to decisions. Both the old development cohort
and the new cohort must be reported separately. Only then consider a separate
sampled root-gadget and expanding-tree controller, followed by fresh safety and
full games against matched dense search and frozen Fogitos v5. No top-five
strength claim follows from this finite-game diagnostic.
