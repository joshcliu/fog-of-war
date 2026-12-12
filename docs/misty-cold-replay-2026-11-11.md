# Direct cold replay: no usable board within eight seconds

The small development diagnostic passed its independent completion audit but
failed its usefulness gate. Neither of two known finished-empty private
histories produced a current compatible board, even with eight seconds of
replay. No recovery integration, held-out extension or games follow this version.

The motivation was Misty issue 10's proposal to rebuild from the observation
history with a new retention seed. Our November 3 checkpoint experiments
already included the initial position as a final option. This is a narrower
allocation test: skip the recent-checkpoint ladder, preload the complete
available private prefix immediately, and use the normal 262,144-state frontier
instead of the older recovery cursor's 8,192-state cap. It is not a new recovery
algorithm or a reproduction of an upstream engine with a 16-million-state cap.

The inputs are the first two finished-empty failures observed in the current
Linux cohort: A at ply 45 and A+B at ply 47, both Black in seed 82810001. These
are selected development cases. Only their delivered observations and recorded
own moves through those endpoints entered the Mac diagnostic. The private
event digests matched the original logs. Recorded hidden opponent moves, later
observations and referee boards were excluded from reconstruction.

| Case | Current boards at 2 seconds | At 8 seconds | Transitions at 8 seconds | Dropped continuations |
| --- | ---: | ---: | ---: | ---: |
| A, ply 45 | 0 | 0 | 20,176,846 | 3,933,456 |
| A+B, ply 47 | 0 | 0 | 48,899,111 | 890,277 |

Both still had unfinished work at the ceiling. Thus this does not prove there
is no compatible history; it shows the reconstruction failed to reach a usable
current witness within the declared budget. The known initial position is
correct, but replaying a long hidden trajectory still encounters a large search
space and a retention cap. More raw computation alone did not solve these two
cases. The second-second usefulness threshold was fixed before execution, and
the eight-second ceiling was diagnostic only.

Small independent Fog-rule enumeration checks, including en passant from both
perspectives and stale-endpoint rejection, passed. Each private case used exactly
one fresh seed. End-to-end replay included task creation and appending every
observation; measured ceilings were 8.000011 and 8.000011 seconds. No Stockfish
search, move selection, new native build or real game was run.

The first version stopped on a harness timing assertion after including a full
queue-index audit inside the replay milestone timer. Its contracts had passed;
no private result or usefulness score completed. It remains archived. V2 used
new seeds and moved that offline audit after replay, recording its roughly
89–92 ms cost separately. Time limits and selection thresholds were unchanged.
The independent review passed provenance, private-input projection, chronological
registration, resource limits, terminal state, and recomputed the failed gate.

This adds negative evidence to the earlier checkpoint/DFS work. A subsequent
recovery idea would need a different mechanism for constraining or proposing
histories, not an unrecorded larger time limit or favorable seed reroll. The
ongoing Linux A/B/AB strength cohort remains unchanged.

Evidence:

- [V2 protocol](../benchmarks/plans/local-misty-cold-replay-2026-11-11-v2.json), SHA256 `45c6c938f9c6fc17ba32f9c5ab318e0b75c6532b80506f8a6a75b16d6cf60237`.
- [Raw gate and per-case milestones](../results/local-misty-cold-replay-2026-11-11-v2/gate.json).
- [Independent review](../results/misty-cold-replay-terminal-review-2026-11-11.json).
- [Preserved V1 failure](../results/local-misty-cold-replay-2026-11-11-v1/progress.json).
- [Earlier checkpoint results](checkpoint-recovery-local-research-2026-11-03.md) and [current game analysis](misty-issue-cohort-live-review-2026-11-11.md).
