# Return to the qualified Misty issue variants

The certified neural checkpoint finished its Mac historical-Misty comparison at
0/24, while the CFR workspace optimization failed its full-controller usefulness
gate. Neither result rules out RL or solver optimization generally. They do make
the already implemented Misty action-exploration and leaf-evaluation candidates
the next bounded strength experiment. The registered four-arm CPU learning
cohort will finish unchanged before remote compute is reassigned.

These three candidates already passed their separate implementation, privacy,
default-off and safety checks:

| Candidate | Change from its frozen parent | Normal-clock safety points |
| --- | --- | ---: |
| A: controlled growth | Cap successful expansions at 100 including root bootstrap; use soft selection only when restricted selection is empty; continue solving the completed tree after the expansion cap | 0.5/4 |
| B: tactical refresh | At the first policy checkpoint, revisit up to four eligible actions with depth-4 Stockfish on the same private root batch; commit only a completed batch and a subsequently resolved policy | 0.5/4 |
| A+B | The unchanged combination of those two changes | 1/4 |

Each also completed four short-clock safety games. No side forfeited. The safety
scores are weak, and no strength benefit is claimed. No parameters are adjusted
using these scores. The planned full cohort gives each unchanged candidate 24
fresh balanced-color games against the exact frozen combined-correctness,
Idle-Budget, fog-en-passant-repaired Linux parent from the safety studies. It
does not compare directly with the latest arena release or establish top-five
strength.

All three screens finish before selecting at most one candidate: at least
15/24 points, zero forfeits on either side and clean clocks/provenance. Highest
points wins, with A, B, A+B as the predetermined tie order. A separately
registered confirmation and historical-opponent checks follow only a qualifying
screen. No automatic promotion or arena upload.

## Preparation completed

The unregistered cohort helper still referred to pre-V3 safety report filenames.
It now uses the completed V3 audit and private-history report. Its qualification
step also cross-checks the gate against the completed ledger, unique game IDs,
outcomes and pinned replay/source bytes. It does not substitute an old report
when the intended one is absent.

Five local qualification tests passed under the compute lock, including 14
corrupt or stale evidence cases. Eleven existing selection-rejection contracts
also passed. A passive review of all 2,284 saved safety decisions passed the
same decision/transaction checks intended for the strength cohort. All 545
source inputs remained unchanged. No bot ran during this preparation audit.
[Preparation evidence](../results/misty-cohort-preparation-review-2026-11-11.json).

The 72-game cohort is **prepared, not registered or running**. Fresh seed
allocation, registration, source upload and dispatch require a fresh idle
Sketch5 status after the current learning work. The registration tool refuses
existing IDs/outputs and seed neighborhoods already used by another protocol.
Timed games stay sequential with the existing host-pressure checks, affinity,
memory limits and source/compute locks. At the observed normal safety-game
durations, roughly eight hours including minimum host-admission waits is a
planning estimate; the registered wall budget will cap execution at twelve
hours. Host contention or an integrity failure can stop it sooner.

The separate native allocation optimization is excluded: it failed its gate.
All previous failures, stopped runs and frozen checkpoints remain preserved.

## Registered and running

After all four CPU learner stages and their full 1,024-game evaluation completed
and passed independent evidence audits, the prepared cohort was registered as
`sketch5-misty-issue-cohort-2026-11-11-v1`. The learning gate itself failed; its
negative result remains separate. The new cohort freezes 564 input pins, fresh
seeds 82810001–82810012, and the unchanged safety-qualified artifacts.

The pinned upload verified 282 files. The remote worker (PID 797412) was verified
live at 10:59:22 UTC on November 11, after host admission, running
`a-screen-82810001-white`. No games had completed at that check. The runner owns
its compute lock and the worker retains the source lock. No current source
uploads, duplicate runner or automatic default promotion are permitted.

Protocol: `benchmarks/plans/sketch5-misty-issue-cohort-2026-11-11-v1.json`.
Output: `results/sketch5-misty-issue-cohort-2026-11-11-v1`.
# November 11 continuation after a pre-game host admission stop

The original worker terminated at 15:18:27 UTC after 38 clean games, before
`ab-screen-82810007-white`. Its next-game attempt does not exist. The failure was
the bounded host-readiness wait, with sustained load above 192 on the 256 logical
CPU host. The prescribed stop-for-review was honored. This is not a game reroll
or an opportunity to change candidate parameters.

`benchmarks/plans/sketch5-misty-issue-cohort-remainder-2026-11-11-v2.json` records
the exact original suffix of 34 games. It uses the existing original child match
plans directly, and checks the full original source/binary/generated-manifest
pins plus 1,327 explicit input/evidence pins. Both the original and continuation
outputs are immutable once their worker ends. The former is never overwritten.
The unchanged 24-per-arm selection rule is applied only to the full 72 games.

The original 12-hour deadline remains **22:57:54.940452 UTC**. Prior host waiting
is conservatively charged as 4,059 seconds (each recorded final gate elapsed time
rounded up, plus one sampling interval), against the original 10,800-second
total. The original 900-second per-gate maximum, all admission thresholds,
affinity, clocks, memory limits and sequential execution remain unchanged.
A new failure stops again for review; there is no automatic retry.

The first preflight job, ending `preflight-2026-11-11-v1`, failed at import because
the pinned upload manifest omitted `closed_review.py`. No game or bot ran. Its
job record and V1 protocol are preserved. V2 changes only the explicit dependency
manifest/output version. It passed on Sketch5: twelve unsafe-continuation cases
rejected, all inherited games/3,699 decisions audited, and source/artifact checks
before and after. Gate:
`results/sketch5-misty-issue-cohort-remainder-2026-11-11-v2-preflight/gate.json`.

At 15:34 UTC the host remained over both the load and CPU-pressure thresholds.
The games stage is **not launched**. First check live jobs and host availability;
only after availability improves, and before the original deadline, use:

```sh
python3 scripts/remote_compute.py run \
  --id sketch5-misty-issue-cohort-remainder-games-2026-11-11-v2 --managed-lock -- \
  .venv/bin/python -u benchmarks/misty_issue_combination/remainder.py \
  --plan benchmarks/plans/sketch5-misty-issue-cohort-remainder-2026-11-11-v2.json \
  --stage games
```

The runner still performs full registered admission before each game. The
one-off resource snapshot is not an admission pass. No confirmation, default
change, arena upload or fresh seed substitution follows from this continuation.

