# Deadline-safe commit experiment (V4)

This isolated candidate keeps the V3 batched native belief cursor byte-for-byte.
It adds cooperative cancellation to the two expensive Python commit guards.
A completed guard publishes its result; an interrupted guard restores its input
move and entry RNG state. Partial risk estimates never change the move. The
existing legal mask and final publication checks still run. An incomplete guard
is explicitly logged and is not a safety certificate.

The guard deadline is 10ms before the existing hard deadline, within the existing
turn allowance. No root count, evaluator, retention cap or clock is increased.
`--bounded` is required; otherwise the adapter delegates to the original bridge.

Protocol: `benchmarks/plans/sketch5-misty-guarded-2026-11-01-v4.json`.
New source/build/output and fresh seeds preserve V3's failed safety game.
All builds, regression tests and timed decisions run on Sketch5 under the locks.
The runner gates eight safety games, 24 screening games and conditional 100-game
confirmation. Nothing promotes the candidate automatically.
