# Preserve a sampled completion while the private history advances

Status: implemented as a separate opt-in component; fresh mechanics protocol
`benchmarks/plans/sketch5-persistent-bridge-mechanics-2026-11-17-v1.json`
completed successfully on Sketch5. See
[persistent-frontier-bridge-results-2026-11-17.md](persistent-frontier-bridge-results-2026-11-17.md).
No playing integration or games.
The immutable-parent sampler passed mechanics; its reporting correction must
be carried forward. This extension is required before treating it as a live
belief service. Frozen v5 and all completed protocols remain unchanged.

The sampler's selected prefix and partial move scan already live in private
storage. A change to the exact enumerator need not invalidate that copied path.
The proposed extension separates the derived index used to choose a new prefix
from the active completion task. The index may be rebuilt when the parent
changes; the exact parent retains all pending contributions. Rebuilding this
index does not remove hypotheses. An active task retains its board, repetition
context, source probability, random state, partial likelihood, move cursor and
weighted-reservoir selection.

Appending an observation extends the target for the active task. It must finish
the intervening private events and match every appended observation before its
endpoint is usable. A path waiting to publish at the old endpoint resumes
extension instead. A zero-weight contradiction remains rejected. Previously
published samples remain records of their old endpoint; they cannot silently
be presented as current. An unread completed result needs explicit acknowledgement
or extension, rather than being overwritten at a deadline.

## Keep probability scales comparable

The exact enumerator occasionally normalizes a fully resolved layer and stores
the cumulative log evidence. A sample started before such a normalization and
one started after it use different local mass scales. At prefix selection, save
the source log evidence L and local frontier total S. A completed path's global
unnormalized log weight is L + log(S) + sum(log(z)). New samples from a more
recent frontier should then target the same full-history likelihood as a
preserved older completion. This is a mathematical design claim requiring
independent exact-reference tests, not yet a validated implementation.

For each fixed independent draw from an unchanged source decomposition, the
usual importance cancellation holds even if more observations are appended
before completion. Adaptive source selection and wall-clock-dependent sample
counts need separate care; do not claim an unbiased self-normalized posterior
or treat effective sample size as a truth guarantee. The model identity and
observation-prefix identity must remain fixed. Changing either should refuse
reuse rather than mix incompatible targets.

## Qualification before forecasts or games

Use fresh small cases with interleaved parent enumeration, partial move scans,
new observations, completed-layer compaction and late probability arrivals.
Verify each emitted path and global weight with Python rules against the whole
private transcript. Compare identical random streams with and without pauses;
require zero-time invariance, no stale endpoints, no double-counting and explicit
refusal when the model/history prefix changes. Independently check partitions
on both sides of a compaction. Fix the reporting-only `defaultdict` issue in
new runner/reader files while preserving the prior sealed study.

If those checks pass, a separate authentic-history protocol should compare
the exact controller and the persistent completion service at the same total
belief allowance, with new inference-development streams. Charge index rebuilds,
native work, sample collection and projection. Measure all query coverage,
zero-weight trials, importance concentration, hidden-piece and king prediction,
action-risk errors and resource use. Preserve missing forecasts and failures.
Only an explicit pass can justify a subsequent playing integration; the prior
exact-posterior gate remains failed and cannot be retroactively relaxed.
