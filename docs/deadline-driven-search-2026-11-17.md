# Deadline-driven search and retained decisions

The 608-pass target became a real stopping condition in the Wide Refinement
experiment. It was chosen to answer the earlier throughput question, not because
608 has a special algorithmic meaning. A separate opt-in prototype now spends
the search allowance until its deadline and saves a fully checked decision
before further refinement.

The frozen release and all scored experiment archives retain their original
bytes. This work is a scheduling diagnostic, not a claim of improved strength.

## Which limits belong in the design

A playing search should stop on its allotted time, with enough reserve to
publish a completed legal decision. Pass counts are telemetry or diagnostic
controls, not reasons to stop useful refinement. A time boundary should pause
work, preserving completed decisions, the private ledger and resumable cursors.
This does not require keeping every expanded object forever: equivalent states
can merge, and fully propagated bookkeeping can retire if its contributions
already live in successors. Pending alternatives must remain identifiable.

Memory limits remain necessary. Resource-aware admission can replace a fixed
board count, but finite memory cannot promise to materialize every possible
history. Any approximation must be explicit. A saved decision is valid only for
the private endpoint it was checked against; new observations require
conditioning/revalidation before reuse. Merely saving old regrets does not make
them correct in a different subgame.

The separate [endpoint-first history study](endpoint-first-history-results-2026-11-17.md)
now preserves pending mass and produces current support on 169/170 eligible
queries. Its 47 newly covered queries each had one board and were worse hidden
position forecasts than v5. This motivates continuing to complete alternative
paths throughout the budget, rather than stopping catch-up after the first one.
It is a failed inference qualification, not a change to the playing release.

## What the implementation preserves

- The complete private observation/action ledger already survives deadlines.
  Native belief enumeration retains its cursor and resumes unfinished updates.
- The prototype completes the ordinary move-selection and safety checks after
  the first complete solver iteration, saving a legal decision for the current
  private endpoint. Its cost comes out of the same turn clock.
- It then resumes the same native solve, retaining its tree and regret state.
  Completed material and catastrophe risk calculations are cached by move
  within that turn. Only finished risk calculations enter those caches.
- The solver uses the existing deadline and publication reserve rather than
  the 608 target, configured maximum iteration count, or stable-top-action stop.
  The final completed policy is independently copied at the normal cutoff.
- If later decision checking is interrupted, the already fully checked move
  survives. Its king-risk table and iteration count are stored separately from
  the newer unfinished decision. A new private endpoint invalidates this cache.

This is not general cross-turn tree continuation. The engine still rebuilds
its search at the next move; a partially evaluated expansion is not resumable
by this patch. Safe reuse across moves requires conditioning on the new private
observations and rebuilding the appropriate subgame regret state. Keeping the
whole private ledger supports replay, but does not recover every board removed
by a finite belief-cap prune. The tree and belief memory limits remain explicit.

The separate [persistent sampling component](persistent-frontier-bridge-results-2026-11-17.md)
now passes small-case checks across new observations and parent normalization.
It saves a selected hypothesis, partial move scan, random state and probability
scale; it extends stale unread results before allowing readout. This is belief
completion, not cross-turn search-tree/regret reuse, and it is not yet in a
playing bot. Its subsequent [real-history comparison](persistent-frontier-history-results-2026-11-18.md)
completed with clean operational checks but failed useful coverage and forecast
quality. Pending paths survived; a bank of completed sampled histories is still
not carried forward. The next design tests that explicit missing capability,
with correct probability accounting rather than treating stale boards as current.

## Development evidence

All 16 original private-history fixtures were reused as development cases, with
rotated parent / patched-disabled / patched-enabled ordering. Each used 128
requested roots, the same native extension and evaluator, the recorded clock
and two-second increment, and the same 8,192-node memory ceiling. These are not
new held-out cases or playing games.

The first prototype simply removed the iteration stop. On the first position it
completed 32,968 iterations in 4.825 seconds of a 4.845-second allowance, but
interrupted the final safety checks. The unchanged parent needed about 1.05
seconds for those checks, more than the nominal remaining reserve. Its failure
and source are preserved under `results/deadline-refinement-mac-2026-11-17-v1`.

The second implementation added the completed-decision checkpoint and risk
cache. Its initial startup correctly failed the shortcut compiler's pinned
engine hash. V3 explicitly binds that compiler to the newly generated source
manifest and keeps its AST checks. V2 produced no candidate decision.

V3 passed all 16 Mac decisions. On the 13 full-width cases the median rose from
608 to 27,904 iterations; decision time rose from 0.529 to 4.388 seconds. Every
decision stayed inside its allowance, used identical ordered roots and private
history, and had complete checks and no evaluator restart or hard kill. The
disabled variant matched the parent's full-width iterations, move and tree size.
All 320 injected pauses of unfinished belief work retained their native cursor
and ledger. Separate publication fault injection verified immutable policy
copies, preservation of a checked move after a later check fails, rejection of
a stale endpoint, and expiry of risk caches between turns.

None of the 16 selected moves changed. The extra work is repeated equilibrium
refinement on the retained search tree, not tens of thousands of new boards or
deeper tactical branches. The result supports the scheduling mechanics; it does
not show stronger play. A useful next architecture must allocate spare time
between improved coverage, new branches and refinement, while maintaining a
fully publishable decision throughout.

The identical source mechanism subsequently passed on the frozen Linux native
backend: all 16 positions, 48 total arm decisions, with zero move changes. The
13 full-width turns rose from a median 608 iterations / 1.224 seconds to 10,981
iterations / 4.429 seconds. Every published candidate decision completed its
checks, all 320 belief pauses retained state, and publication fault injection
passed. The default-off branch matched the parent on all 16 moves, iteration
counts, tree sizes, king-risk counts and action values. An independent artifact
audit verified all 111 available source, input and archive pins. The remote job
completed successfully; no strength games launched.

The Linux study used one pinned four-logical-CPU lane, an 8 GiB process limit,
the compute/source locks and process-local THP disabling. This small paired
latency diagnostic does not change the authorization for parallel games.

Two additional Mac tests injected failures into the actual private-history
controller. Interrupting the second material guard after 24,009 solver passes
returned the first fully checked decision. Expiring the whole turn immediately
after that first checked decision also returned it through `search_checkpoint`.
Both retained the privately legal move and produced the expected failure
telemetry without an evaluator restart or kill. These are artificial deadline
tests, not match results.

## Evidence and code

- `benchmarks/compiled_reach/deadline_refine.py`: opt-in deadline scheduling.
- `benchmarks/compiled_reach/standby_refine.py`: complete-decision preservation
  and per-turn risk caching.
- `benchmarks/compiled_reach/standby_contracts.py`: publication fault injection.
- `benchmarks/plans/deadline-refinement-mac-2026-11-17-v3.json`.
- `results/deadline-refinement-mac-2026-11-17-v3/review.json`.
- `results/deadline-refinement-mac-2026-11-17-v3/publication-contracts.json`.
- `benchmarks/plans/sketch5-deadline-refinement-2026-11-17-v1.json`.
- `results/sketch5-deadline-refinement-2026-11-17-v1/review.json`.
- `results/sketch5-deadline-refinement-2026-11-17-v1/independent-review.json`.
