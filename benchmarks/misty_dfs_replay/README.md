# Isolated recovery experiments

These modules are research prototypes, not installed playing-bot features.
The full evidence and limitations are in
[the dated report](../../docs/dfs-recovery-local-research-2026-11-03.md).

- `cursor.rs`: strict depth-first replay with suspended move enumeration,
  deadline continuation and explicit capacity errors. Adds a separate native
  class without replacing the frozen bounded cursor.
- `checks.py`: small-state equality, sliced work, observation append and capacity
  regressions. V1 failed the zero-time no-op contract; V2 passed after repair.
- `recovery.py`: persistent checkpoint ladder for bounded and strict native arms.
- `portfolio.py`: separate fair-service checkpoint experiment, with extra bounded
  memory for suspended tasks. It does not merge checkpoint beliefs.
- `simulate.py` / `simulate_portfolio.py`: recorded private histories and clocks;
  fixed own actions, naturally evolving main tracker, charged search reserve.
- `run.py`: isolated native build or registered history study with source hashes,
  compute lock, low priority, process-tree memory monitoring and immutable output.

Completed protocols live in `benchmarks/plans/macos-misty-dfs-*.json`. Output
directories are exclusive and must not be overwritten or silently rerun. A new
experiment requires a new protocol, unused seeds and output directory. Run it
with `python3 benchmarks/misty_dfs_replay/run.py --plan <new-protocol.json>`.

The `dfs` arm in portfolio outputs specifically means fair-checkpoint DFS; it is
not the serial-DFS arm in the earlier batch. Both failed their diagnostic gates.
Recovered boards are certified witnesses from an approximate checkpoint subset,
not a full information set or a calibrated posterior. No game-strength result
can be inferred from these simulations.
