# Memory-budgeted search and the next v5 experiments

The user authorized adding memory-budgeted, deadline-driven 128-root search and
examining other v5 restrictions. Frozen v5 and the existing Growth RC3 package
remain immutable. This is a research candidate, not a submitted replacement.

## What is implemented

`benchmarks/compiled_reach/memory_growth.py` patches a disposable copy of Growth
RC3. The candidate keeps its 128 roots, compiled solver, expanding search,
completed-pass publication, evaluator, private belief and final guards. The old
262,144-node growth ceiling no longer governs this candidate. It admits each
expansion using the process's current resident and virtual memory. The finite
native index range is only a representational limit, not a requested work count.

The registered research budget is 2 GiB resident memory with 256 MiB held back,
and 6 GiB virtual memory with 512 MiB held back. A headroom crossing freezes new
branches and retains the existing tree for further equilibrium refinement. A
critical reading or unavailable measurement stops refinement and publishes its
saved decision. Expansion checks again after a cancellable evaluator call and
before mutation. Complete child values are committed as one bounded native
operation. An evaluator deadline cannot publish half-initialized children.

These are measured whole-process admission limits: they include the belief and
solver workspace, not just the tree. They do not include the separate Stockfish
process. Sampled RSS is not an allocator reservation or a guaranteed instantaneous
peak bound. The research harness retains its OS address-space backstop and
whole-lane memory/watchdog controls. No claim of arena hardware equivalence or
unbounded retention follows. Search trees still restart after new observations;
the private ledger and resumable belief work remain separate.

Every decision logs sampled memory, measurement overhead, freeze/stop reason,
completed expansions, roots, nodes, solver passes and saved-decision use. Frozen
v5 stays at its original settings. The runtime feature defaults off; only the
explicit candidate package enables it.

## Qualification and failure history

V1 passed all eight tests on the first two private histories, then Stockfish's
initialization exceeded the existing 13-second allowance before the third enabled
search began. The run stopped and all outputs remain archived. This is an
infrastructure failure, not a strength result or a memory-control failure.

V2 added one shared construction slot, leaving search parallelism and all bot
deadlines unchanged. It stopped before constructing any bot because the profile
configuration clears `FOW_*` environment variables, including the harness slot
names. V3 uses `RESEARCH_*` harness names. It uses the unexercised V2 private
histories with new solver seeds, and requires an archive byte-identical to V1.
Neither failed registration is replaced or counted as a qualification pass.

V3 checks four authentic private histories, each with original/off/on fixed-work
parity, short-clock search, forced RSS pressure, virtual-memory pressure,
unavailable measurements, interrupted evaluation and critical-memory publication.
The 36 decisions and standalone wire must all pass before games. The pressure
tests must retain the complete tree and continue refinement when headroom alone
is exhausted; the critical test must return a legal current saved move.

After qualification, the intended fresh cohort is eight short-clock safety games
then 24 games against frozen v5 and 24 against Growth RC3, with balanced colors,
180+2 clocks, pinned parallel lanes and serialized construction. This separates
the full search change versus v5 from the narrower memory-control change versus
the existing growing-search parent. At least 15/24 in both cells and no technical
failures are required for further testing. It does not automatically promote or
upload anything. If the memory threshold never binds, a large strength improvement
over Growth is not the expected mechanism.

## Source audit: what deserves the next experiment

This audit read the frozen archive itself, rather than treating historical source
defaults or old documentation as the deployed settings.

| Component | Finding | Decision |
|---|---|---|
| Tree growth | v5 has 8,192 total nodes; prior Growth uses a 262,144-node proxy. | The current candidate replaces only the latter proxy with measured memory admission. |
| Solver stopping | v5 and the earlier Wide branch have count stops; Growth already uses deadlines and preserves completed passes. | Keep the qualified deadline behavior. Do not introduce 608 as a new playing requirement. |
| Expansion scheduling | The loop does a whole-tree equilibrium pass before at most one new leaf expansion. The compiled schedule is invalidated by tree changes. | Profile this coupling and test batched growth; more passes do not automatically add new tactical information. |
| Leaf values | Frozen Misty-based v5 uses depth-one Stockfish and `tanh(cp/500)`, with explicit terminal/king handling. Older C++ documentation mentions 600 and is not this package's configuration. | Audit saturation and depth-sensitive disagreements before changing the evaluator. |
| Decision extraction | Final material/catastrophe checks can replace the searched action. | Keep them for this cohort: direct-policy publication already scored 11/24 against v5 and 14/24 against Growth. |
| Belief | The ordinary controller has a separate 262,144-state bound; current compatible states are not a calibrated probability distribution. | Do not claim the search-memory patch repairs belief exhaustion or implausible weights. |
| King guard | Independently samples up to 1,000 worlds for a short scan; requires a complete table and a value-comparable zero-risk alternative. | Preserve it; distinguish sampled safety from certainty in analysis. |

## Proposed experiment A: decouple growth from whole-tree refinement

The hypothesis is that a growing tree repeatedly pays for a complete solver walk
after too little new information. This is distinct from adding iterations on a
fixed frontier, increasing roots under an unchanged node cap, or removing guards.

Start with a measurement-only wrapper around the unchanged candidate. On 24
outcome-blind private positions, record complete-pass time, expansion/evaluation
time, schedule rebuilds, successful versus empty leaf selections, per-root sizes,
readout time and action changes. Fixed-work fingerprints must reproduce the
unwrapped controller; the wrapper must add under 5% median overhead. A median
solver-plus-schedule share above 50% is the development trigger for implementing
the scheduler. If it is lower, record that result and do not run this hypothesis's
games. Counts and time attribution must be measured, not inferred from node totals.

The proposed scheduler alternates a completed solver pass with an expansion
microbatch whose time allowance is the measured preceding pass time, capped at
20 ms and the existing publication deadline. It uses the same root/leaf policy,
seeds every child completely, retains its previous decision throughout, then
recomputes the full information-set equilibrium before publishing a new policy.
The 20 ms bound is an interruption granularity, not a turn or node target. No
regret resets or cross-turn reuse are added. Test default-off parity, zero-time
inertness, deadline injection at each phase, current-policy publication and actual
throughput on fresh positions before fresh games. A live strength test compares
the scheduler with the memory-growth parent and frozen v5 under identical clocks.
No scheduler has been implemented or launched in this task yet.

## Proposed experiment B: distinguish value saturation from insufficient search

At a scale of 500 centipawns, a large advantage approaches the bounded value +1,
which can compress the distinction between converting and shedding material.
That is a hypothesis about calibration, not proof that any observed sacrifice is
wrong. King capture remains the terminal objective.

Use sealed private-only decisions on a fresh, outcome-blind 24-position panel.
Compare the current evaluator with one predeclared alternative scale, 1,000 cp,
applied consistently to Stockfish and material fallback values. Retain terminal
values, roots, budgets and all final guards. Log guard changes separately because
the existing 0.2 normalized-value band also changes its practical meaning.
First verify side-to-move signs, terminal dominance, finite values, cache
separation and fixed-work cost. Only a passed cost/integrity check permits matched
terminal continuations and fresh games. Do not select a scale by the observed
truth-board evaluation alone or sweep scales until one wins. No new seeds are
consumed or model trained by this design note.

## Ideas not silently recombined

Weighted-history inference, deep-first completion and learned priors remain
separate research tracks. The weighted frontier's informative predictions were
promising conditionally, but later full-cohort coverage/prediction tests failed;
more memory and quiescent retirement did not remove the late backlog. The compact
policy encoder sped up the same target, but its inferred probabilities still
failed admission. These are preserved mechanisms and negative results, not
qualified ingredients to stack into this candidate.

Relevant evidence: `docs/native-policy-games-results-2026-11-17.md`,
`docs/compute-scaling-interpretation-2026-11-18.md`,
`docs/quiescent-frontier-history-results-2026-11-17.md`,
`docs/persistent-frontier-history-results-2026-11-18.md`, and
`docs/current-prior-compact-results-2026-11-18.md`.
