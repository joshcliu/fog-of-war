# Resumable probability-carrying belief: mechanics qualification

The separate native prototype passed all **144 comparisons** on Sketch5. This
qualifies its probability bookkeeping on the registered small fixtures. It is
not integrated into a playing bot and does not establish stronger play or an
accurate opponent model.

The user requested that elapsed time, not an arbitrary solver count such as
608, govern computation, and that a deadline not erase useful work. The earlier
anytime search removes the count stop, and its publication-order repair retains
a completed policy before cancellable expansion. The present component applies
the same principle to weighted belief maintenance: keep incoming mass, the
currently propagated increment, later pending mass and a successor cursor.
When paused, each contribution resumes exactly where it stopped. When paths
merge, their mass is added without redistributing already processed mass.

## Registered check and result

Protocol: `benchmarks/plans/sketch5-weighted-belief-mechanics-2026-11-17-v1.json`.
Implementation: `benchmarks/weighted_belief/{kernel.cpp,native.py,reference.py,study.py,review.py}`.
Output: `results/sketch5-weighted-belief-mechanics-2026-11-17-v1`.

Three fresh six-ply generated games supplied both private perspectives. Six
explicit fixtures covered pawn transpositions, castling, en passant, promotion,
the halfmove draw boundary and repeated-position history. Each ran with a
uniform-legal opponent prior and a frozen private-view policy prior, under six
schedules: breadth first, depth first, mixed single-successor slices, asynchronous
new observations, completed-layer compaction and late-arriving probability.
The prior is normalized over the full legal opponent menu before conditioning
on the player's observations. Our recorded moves are fixed rather than modeled.

All schedules produced the same exact supported states and probability mass as
the independently implemented Python referee reference. The comparisons included
187,022 native successor transitions and 31,946 single-successor pause/resume
boundaries. Maximum normalized probability discrepancy was 8.33e-17, below the
registered 1e-10 tolerance. Zero-time service was inert, appending observations
removed stale published endpoints, and completed-layer compaction retained the
conditional weights and accumulated observation log likelihood. Explicit
capacity exhaustion refused further service rather than presenting silent
pruning as an exact posterior.

Four disjoint CPU lanes ran the fixtures in parallel; no GPU was useful for this
small exact enumeration check. Each child had an 8 GiB address-space limit.
The longest fixture/prior comparison, including all six schedules and the Python
reference, took 1.20 seconds; peak child RSS was 112.2 MiB. These are fixture
costs, not predicted full-game move times.

The artifact reader independently reconstructed every reference distribution
without loading the native library. Both remote and local reviews passed,
verifying 133 source/input pins and 198 archived artifacts. Local receipt:
`results/local-weighted-belief-mechanics-review-2026-11-17-v1.json`.
Native binary SHA-256:
`8a95f6636b6b15453cf93cfbcc65f11fe761ae9676fa2237b880d30a9e14ed1e`.
Supervisor 744846 completed at 21:17:23 UTC and was verified absent at 21:18:28 UTC.
The frozen v5 package hash was unchanged before and after execution.

## What is and is not preserved

The ordinary `advance(seconds=...)` API has no work-count target. Optional work
counts inject interruptions during qualification. Pending work survives ordinary
deadline returns in the same live process. Only states caught up to the latest
observation appear in the current snapshot. When work remains, that snapshot
is incomplete and must not be described as the normalized full posterior.

The prototype retains private events and rule history. Once every contribution
is processed, compaction removes old processed layers while preserving the
sufficient weighted states under the stated memoryless prior. A future
history-dependent opponent model needs its memory included in the merge key.
This is not arbitrary reuse of old solver regrets after the subgame changes.

The largest final fixture had only 209 states. Long histories, numerical
rescaling of unfinished work, finite-memory pressure and full-game recovery
remain unqualified. The 262,144-state refusal is a prototype resource safeguard,
not a playing policy or a promise of unbounded storage. No disk checkpoint or
process-crash recovery is implemented. Incomplete Stockfish calls and all
intervening solver passes are not preserved by this separate component.

Next: register fresh authentic private-history tests for time to current states,
support, memory use and prediction under the same resources. Only a passing
cost/inference gate permits a separately tested search integration. The current
opponent model's prior results do not automatically qualify this new posterior.
No successor seeds or job are registered; no strength games, promotion or arena
upload followed this mechanics result.
