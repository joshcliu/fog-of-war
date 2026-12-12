# Bounded Misty candidate A

This is an opt-in experiment, not the default bot or a proven improvement.
Start with the [blueprint](../../docs/strong-bot-blueprint-2026-11-01.md) and
the versioned protocol in `../plans/sketch5-misty-bounded-2026-11-01-v1.json`.
Current evidence belongs in `results/sketch5-misty-bounded-2026-11-01-v1`.

## What changes

`build.py` verifies the pinned upstream archive, extracts a new isolated copy,
and applies checked source transformations. It never edits the upstream checkout,
old virtual environment, frozen evaluator, or incumbent. The source and compiled
extension hashes are recorded in the installation manifest.

`cursor.rs` uses upstream's move generator and observation consistency rules.
It stores input seeds, a depth-first expansion cursor, and compatible outputs.
Every leaf passes through **all** observations before entering the current set.
Each native slice performs at most 4,096 small steps and checks its deadline
between steps. New observations transfer old outputs into pending input in
bounded steps, while retaining unfinished DFS frames. A full output set keeps
processing; seeded priority retention limits each input/output pool to 262,144.
This is an approximation when pruned or unfinished, not an exact posterior.

`adapter.py` keeps the private observation/own-action ledger, hashes each event,
and publishes snapshots identified by endpoint, digest, and native generation.
Search samples 32 roots from one published endpoint. A stale snapshot is rejected.
If no current support is available, the move is explicitly logged as an emergency;
no fabricated board or previous-turn policy is substituted.

`runtime.py` supplies the shared whole-turn deadline, bounded UCI reads, a tree
capacity guard, and completed solver snapshots. The checked build transformation
reuses upstream's own solution-readout code after iteration 1 and every 32
iterations. An interrupted later iteration returns the last completed readout
to the original commit guards. The final action is published only after those
guards finish. Cancellation before any completed solve, or during commit, uses
the current legal emergency action. Native tree calls are bounded by an 8,192
node cap; their residual cancellation latency must pass measurement.

The whole-turn allowance is `min(available, min(5, .8*increment +
max(0, clock-10)/50))`, with `available=max(0,clock-min(.25,.10*clock))`.
Belief work gets at most `min(1,.30*allowance)` seconds. Search can use the
unspent belief allowance, leaving a small reserve for commit and output.
Startup logs separately identify imports, Rust health, strategy construction,
Stockfish spawn/UCI readiness, reset, and protocol readiness.

## Validation and execution

This study is server-only. The remote worker owns the source lock; the study
runner owns `compute_slot`. Builds and games use the existing pinned CPU lane
and 8 GiB address-space limit. Do not upload while any source owner is active.

The registered command is:

```sh
python3 scripts/remote_compute.py run --id sketch5-misty-bounded-v1 --managed-lock -- \
  python3 benchmarks/run_misty_bounded_study.py \
  --plan benchmarks/plans/sketch5-misty-bounded-2026-11-01-v1.json
```

**Do not rerun that command if its job or output already exists.** Read progress
and logs first. Each attempt is immutable; a repair needs another protocol/output.

`preflight.py` checks synthetic exact-support parity, queued observations,
interruption/resumption, capacity progress, stale snapshots, explicit missing
support, evaluator stalls, fixed-work solver parity, startup reliability, and
private-history usability. Historical traces are development evidence. Eight
short-clock games and a 24-game screen can run only after the mechanism gate;
100 fresh confirmation games require a clean score of at least 15/24. There is
no automatic default promotion, arena upload, or automation restart.

Without `--bounded`, the executable delegates to the original bridge. The
original Misty install should be used for control runs. This implementation
adds neither auxiliary recovery nor an opponent model nor search-root widening.
