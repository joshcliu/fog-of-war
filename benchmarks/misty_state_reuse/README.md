# Exact state reuse diagnostic

Completed isolated experiment: correctness and duplicate-work gates passed;
matched recovery efficacy **failed** (all three arms restored 1/24 empty-main
decisions). No production integration or strength claim. See the
[report](../../docs/state-reuse-recovery-local-research-2026-11-03.md).

- `cursor.rs`: generation-local exact full-state/endpoint cache; default off.
  Mode 1 observes duplicates; mode 2 skips repeated fresh frames. Eviction only
  forgets reuse. Appending private evidence invalidates the cache.
- `build.py`, `checks.py`: separate offline native build and exact-set,
  interruption, eviction, special-move and default-off regressions.
- `probe.py`: fixed-work duplicate measurement through checkpoint origins.
- `replay.py`: bounded vs strict-off vs strict-reuse comparison on sealed private
  histories, with the original time and capacity limits.

The lifecycle/lock/memory monitor is reused from `misty_reachability/local.py`.
The completed protocols are `macos-misty-state-reuse-*` under `../plans/`.
Never rerun their fixed outputs/seeds. Probe V1's JSON tuple failure and V2's
newest-checkpoint scope failure are preserved; V3 uses the full traversal.

Keys retain all FEN state, including counters. The cache operates only on fresh
frames, never mistakes a resumed continuation for a duplicate, and has no right
to discard an outstanding traversal obligation. This property relies on strict
DFS's retention guarantee; do not copy the cache into a pruning scheduler without
re-establishing that invariant. Outputs remain checkpoint-subset witnesses,
not a complete belief or calibrated posterior.
