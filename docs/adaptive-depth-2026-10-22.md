# Adaptive Stockfish depth

The new experiment varies Stockfish's leaf-evaluation depth with the remaining
game clock. It keeps the outer Fog of War search setting at one second. The
previous adaptive outer-search-time experiment finished at 11/24 points and
did not advance; that result does not test deeper Stockfish evaluations.

The isolated candidate passed its preflight and all eight short-clock safety
games with no forfeits or clock anomalies. Its 24-game strength screen is
running. Live progress and completed games are in the local
[experiment ledger](http://127.0.0.1:7980/experiments).

## Locked policy

| Clock at the start of the move | Stockfish depth |
| --- | --- |
| At least 120 seconds | 4 |
| At least 40, below 120 seconds | 2 |
| Below 40 seconds | 1 |

Choose the depth once per turn and apply it to both evaluator workers. Keep the
existing per-evaluation timeout (at most 0.3 seconds), whole-move deadline,
fallback and belief-processing budget. The one-second outer search is a loop
budget: constructing roots and processing beliefs can make total move time
longer than one second.

Cache keys distinguish evaluations at different depths. Depth changes affect
new evaluations; already retained tree values are not recomputed. This first
experiment tests that particular incremental policy. It does not test a full
tree refresh or a learned rule for choosing depth.

Both sides use 256 target root worlds, capacity 1,000,000, retained belief limit
4,096 and no recovery checkpoints. The opponent is the frozen native Adaptive
from `results/arena-openings-v1`, with Stockfish depth 1. Neither the frozen
opponent nor the default playing source has changed.

## Calibration and validation

Before games, a latency-only calibration used 12 declared board snapshots at
depths 1, 2 and 4, rotating measurement order. With Stockfish 14, one thread,
16 MB hash and MultiPV 256, median evaluation times were approximately 1.2,
2.1 and 4.5 milliseconds. These are limited calibration measurements, not
worst-case timing bounds or evidence of better moves. Referee boards entered
only this offline cost measurement, never the playing bot.

Preflight passed the native structural suite, policy boundaries, invalid-input
checks, real-engine evaluations at all three depths, cache separation,
interrupted depth-4 UCI recovery and emergency fallback checks. With the new
feature disabled, eight fixed-work private-history decisions matched the
incumbent on every previously recorded non-timing metric.

The eight 5+.05 safety games exercise the low-clock depth-1 branch. They ended
4W/0D/4L, with no forfeits or clock discrepancies. Real-engine preflight checks
cover depths 2 and 4; their full-game reliability is also checked in the screen.

## Evaluation and decision rule

The strength screen uses 12 fresh seeds, 47101–47112, with both colors for
each seed, at 180+2. All matches run sequentially under the shared compute
lock. Candidate and opponent retain their normal private observations; no
referee truth is supplied to either bot.

Complete all 24 games before judging strength. At least 15/24 points, zero
candidate forfeits and clean clock audits are required to advance. Every
completed loss and failure is retained. A provenance error, partial pair or
large native/referee clock discrepancy stops the runner for review; it does
not trigger an automatic rerun. No thresholds change during the batch.

Report W/D/L by color, pair scores, requested depths, completed engine calls,
outer-search expansions, fallbacks and charged time. Inspect representative
losses from the candidate's private perspective. This screen is exploratory
selection: promotion still requires fresh confirmation, replication and tests
against other opponents. No confirmation is automatically launched.

## Evidence and operation

- Locked plan: `benchmarks/plans/adaptive-depth-2026-10-22.json`.
- Candidate snapshot, patch, tests and latency evidence:
  `results/adaptive-depth-2026-10-22/`.
- Candidate binary SHA256:
  `a3bfe47ab77a8d92b3f435c5da96bdd53b2fc45a09c9f68ff02b21a89c4712fd`.
- Runner: `benchmarks/run_depth_eval.py`.
- Progress: `results/adaptive-depth-2026-10-22/depth-eval-progress.json`.
- Run log: `results/adaptive-depth-2026-10-22/depth-eval-run.log`.

The runner rejects duplicate launches and changed locked artifacts. Resume
with `.venv/bin/python benchmarks/run_depth_eval.py --resume` only after
checking that no runner is live and any interrupted pair has been reviewed.
Both recurring automations remain paused. There is no arena upload or default
promotion in this experiment.
