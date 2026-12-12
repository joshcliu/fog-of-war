# Bounded Misty A: implementation and first remote validation

Candidate A is implemented and built on Sketch5. Its first mechanism package
**failed the current-support gate: 370/393 turns (94.15%) versus 95% required**.
No safety, strength or confirmation games ran. Nothing was promoted, uploaded to
the arena, or pushed; both automations remain paused. This result is diagnostic,
not a playing-strength score.

## Reproducible artifacts

- Protocol: `benchmarks/plans/sketch5-misty-bounded-2026-11-01-v1.json`.
- Implementation: `benchmarks/misty_bounded/`; orchestrator:
  `benchmarks/run_misty_bounded_study.py`.
- Remote job: `sketch5-misty-bounded-v1`, finished and no longer running.
- Evidence: `results/sketch5-misty-bounded-2026-11-01-v1`.
- Frozen tested source copy: `implementation-snapshot/` inside that evidence
  directory. The remote installation manifest also hashes every copied upstream
  source, the extension and Stockfish. The original upstream installation and
  frozen Linux Adaptive were verified before building and left unchanged.
- Native extension SHA-256:
  `36508104fc47b499604ab7db82b1afdd016d0f0a55ab1baf337db96e52b2c27a`.
- Native cursor source SHA-256:
  `379c65fc298d03357c7cccce9363da07d10ed0d8c1f9437f86cf42bf09dd40bf`.

The job used CPU affinity 126,127,254,255, zero GPUs, the existing 8 GiB
address-space limit, source ownership, and the parent compute lock. It finished
its build and mechanism checks in about three minutes, within the 90-minute cap.
The unused safety/screen/confirmation ranges stay recorded in the failed v1
protocol and must not be silently relaunched.

## What was implemented

The native cursor retains progress inside move expansion. Each accepted world
must reach the end of the append-only private observation/own-action ledger
before search can use it. A new observation transfers old outputs into pending
work incrementally, instead of relabelling them as current. Input and current
output pools are independently capped at 262,144 worlds; seeded priority
retention makes truncation explicit. A full collector keeps processing.

Snapshots include endpoint, history digest and native generation. Search freezes
its sampled roots for a solve. It retains Misty's existing v1.6 search, Stockfish
18, 32-root target, opening policies and commit-guard order. No backup bot,
opponent model, root widening, new risk veto or learned evaluator was added.

All phases share a whole-turn allowance capped at five seconds. The native
belief phase receives at most one second and 30% of that allowance, with unused
time returning to search. The solver saves completed readouts after the first
iteration and every 32 iterations; if subsequent work is interrupted, its last
complete readout proceeds through the existing commit guards. The final action
is published only after those guards. Tree, evaluator cache, history and UCI
buffer allocations have explicit bounds. Startup stages are separately logged.

## Measured results and limits

| Check | Result |
|---|---|
| Exact one-ply supports, both perspectives, six synthetic boards | 186 comparisons passed |
| Queued observations, interrupted transfer, own-action FIFO | Passed |
| Collector at capacity continues to completion | Passed; 18 accepted endpoints, 2 retained |
| Missing support, stale digest/endpoint, terminal empty action set | Passed |
| Default-off executable delegation | Passed |
| Fixed-work upstream/patched-off/bounded policy comparison | Identical 128-iteration result |
| Startup trials under unchanged referee initialization timeout | 32/32; about 0.95–0.98 s each |
| Full 262,144-world synthetic pool memory check | About 1.40 GiB process virtual memory |
| Decision matrix process virtual memory | About 1.55 GiB |
| Measured slice/decision/stalled-evaluator overshoot | p99 0 ms; maximum 4.32 ms |
| Current support across 12 historical streams | 370/393 turns; failed 95% gate |

The fixed-work test used a one-world support with 950 search nodes; it is not
yet a broad multi-root equivalence result. Historical checks sampled up to 32
published worlds per endpoint for private observation consistency. All histories
were explicitly development fixtures, including the three extracted from the
completed round robin. They contain no referee board or opponent chosen move.
Recorded own moves were replayed, so these are not games played by the candidate.

At clocks of 0.5, 2, 20, 60 and 180 seconds, the decision matrix returned completed
search decisions after approximately 0.409, 1.454, 1.654, 2.454 and 4.854 seconds.
Each retained a completed policy when subsequent work hit the search deadline.
At 0.01 and 0.1 seconds the candidate used explicitly logged emergency actions.
These measurements cover the registered fixtures, not worst-case guarantees for
every native call or operating-system scheduling delay.

## Why the gate failed

All 23 unavailable turns were in `97103-black`. At ply 27 the cursor had retained
262,144 current worlds and still had 232,106 pending inputs. Later observations
cut the current output sharply: 2 worlds at ply 29, 47 at ply 41, none at 43,
one at 45, six at 47, and none from 49 through 91.

The cursor did **not** declare exhaustive contradiction. At the last recorded
turn it still had 44,302 pending inputs and an unfinished ten-frame traversal.
Its transition count grew from about 22.9 million at ply 49 to 57.6 million at
ply 91 without producing another current endpoint. This is substantial ongoing
computation without a usable current belief.

The source exposes a scheduling weakness: an active depth-first branch runs
until it completes before another input starts. Input seeds are ordered by the
same hash priority used for retention. Neither rule guarantees that newly
advanced current-support seeds get timely service. A long old branch can
monopolize the next turn's allowance while more recent seeds wait. The traces
establish backlog and unavailable support; they do not prove that changing the
schedule alone will recover the missing possibilities. Pruning may also have
removed essential trajectories.

The next bounded hypothesis should separate **retention** from **work scheduling**:
represent pending continuations explicitly, including each parent's next-move
cursor, so newly extended endpoints can receive service without discarding the
older cursor. Compare a documented fair/current-endpoint schedule against this
v1 on development examples and fresh registered validation streams. Require
valid current support and useful search, not merely lower runtime or a nonempty
backlog. Do not add more compute, change the gate to 94%, add auxiliary recovery,
or rerun v1's failed diagnostic under the same identity.

This review completes the first bounded implementation experiment. The tested
failure remains preserved; another version needs its own protocol before tests
and must pass the mechanism gate before any games.
