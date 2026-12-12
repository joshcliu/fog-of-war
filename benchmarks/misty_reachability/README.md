# Frozen recovery fixtures and necessary reachability pruning

An isolated local mechanism study. **Completed: correctness passed, recovery
efficacy failed.** It is not a production bot or a strength result. See
[the report](../../docs/reachability-recovery-local-research-2026-11-03.md).

- `capture.py` records naturally depleted private histories and checkpoint sets.
- `reach.rs` implements an optimistic four-opponent-move reachability bound.
- `cursor.rs` adds the opt-in bound to strict DFS; the constructor defaults off.
- `checks.py` compares exhaustive outputs and official move reachability.
- `build.py` builds a separate offline native module and runs the regressions.
- `replay.py` compares bounded recovery and DFS with filtering disabled/enabled
  on identical sealed private inputs.
- `local.py` handles the compute lock, immutable output creation, provenance,
  subprocess time limits, low priority and tree-memory monitoring.

The completed protocols are `macos-misty-failure-fixtures-2026-11-03-v1.json`,
`macos-misty-reachability-preflight-2026-11-03-v1.json` and
`macos-misty-reachability-replay-2026-11-03-v1.json` under `../plans/`.
Do not rerun those fixed outputs or seeds. Any extension needs a new protocol
and output, preserving the failures and production/frozen artifacts.

Fixtures intentionally omit referee truth. The driver passes only the currently
delivered private prefix to recovery. Outputs are possible checkpoint-subset
witnesses; they are not the full compatible belief or a probability distribution.
Recorded moves/clocks are held fixed, and search is budget-reserved rather than
executed, so results do not establish full-controller timing or game performance.
