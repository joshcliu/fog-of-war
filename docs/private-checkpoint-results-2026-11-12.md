# Exact private-belief checkpoints qualified

The [registered foundation](private-checkpoint-foundation-2026-11-12.md)
completed on Sketch5 in 111.55 seconds. All gates and the independent fetched
audit passed. Supervisor 1177190 was confirmed absent at 12:11:56 UTC.
This is research infrastructure for consistent search/learning targets; no
strength games, training, default change or arena upload occurred.

The new opt-in API transports the entire native belief state: retained worlds,
private event ledger, pending event/position pairs, successor cursors, scheduler
tickets, transfer phase, retention seed, truncation flags and counters. It
reconstructs redundant queue indexes and validates them. The frozen release and
ordinary code path are unchanged. No observation replay or new sampling occurs
when a checkpoint is restored.

## Results

| Private context | Retained worlds | Checkpoint bytes | Matched resumed work items |
|---|---:|---:|---:|
| White, ply 24 | 34,588 | 2,008,898 | 2,614 |
| Black, ply 25 | 5,436 | 318,192 | 3,066 |
| White, ply 40 | 44 | 7,106 | 4,838 |
| Black, ply 41 | 4,227 | 249,830 | 4,618 |
| White, ply 60 | 190 | 17,774 | 6,968 |
| Black, ply 61 | 562 | 39,460 | 7,674 |

All six freshly selected contexts were usable. Each private event stream also
ran a deliberately interrupted replay at capacities 32 and 262,144. Original
and restored states were byte-identical through **29,778 matched work items**;
502 checkpoint points covered transfers and unfinished successor enumeration.
Advancing a restored copy left its source unchanged.

The production-cap synthetic checkpoint contained 262,144 retained worlds in
15,204,506 bytes. Export took 0.04636 seconds and restoration 0.14819 seconds.
This qualifies offline use under the declared five-second limit, not a new
per-move budget claim. The largest observed private-context export/restore was
0.01861 seconds. Empty, singleton, 32-world and truncated states also passed.
The truncated fixture retained raw castling rights, en-passant d6, halfmove 17
and fullmove 22. All ten malformed/corrupt checkpoint cases were rejected.

Frozen-release, rebuilt-parent and API-off solver fingerprints matched. At each
private context, parent, API-off and checkpoint/observer arms produced identical
fixed-work roots, solved policy, historical values, RNG state and committed move.
The recorder's policy matched the native root probabilities and did not alter
the search fingerprint. Historical values, current child values, last-pass root
weights and committed action are separately labeled in the records.

The independent Python decoder inspected 29 archived binary checkpoints. It
verified private-event digests and every retained world's agreement with visible
cells, then matched recorded policy against the saved search tree. All 1,163
remote input/runtime pins and 118 generated-source/library pins stayed fixed;
1,162 input/runtime pins were also available and verified locally. Peak child
process-tree RSS was 0.696 GiB. There were no failed children or missing cases.

## Limits and next step

This API restores **belief state only**. It does not restore the controller's
blueprint, equilibrium solver, random generator or Stockfish process/cache.
The six contexts prepare a new private decision from a replay prefix, rather
than claiming to recover the original historical actor. Optional timed material
and catastrophe guards were bypassed equally in all parity arms; ordinary king
guard behavior remained. No strength conclusion follows from these checks.

For a future continuation-learning experiment, first specify the full
policy-relevant continuation state. Either preserve and qualify that state or
define an explicit reset continuation policy, then label its outcomes honestly.
Both players must begin with the exact recorded private belief; cold replay must
not silently substitute another one. Actual solved-policy targets and historical
score readouts must remain distinct. A separately registered fresh experiment
is required before collecting or fitting these targets.

Evidence: `results/sketch5-private-checkpoint-2026-11-12-v1/`,
`results/private-checkpoint-review-2026-11-12-v1.json`.

One passive-review orientation correction was recorded before any dispatch:
official observation strings and packed positions both use a1..h8. The initial
registration and amendment are archived in
`results/private-checkpoint-registration-amendment-2026-11-12.json`.
No post-execution source or gate changes were made.
