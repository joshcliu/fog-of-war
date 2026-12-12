# Native complete-history sampling: qualified speedup

November 13, 2026. The native implementation passed its registered mechanics,
cost and completion gates, followed by an independent closed-artifact audit.
It is a **qualified research backend, not a stronger playing checkpoint**.
No learned model, policy, submission or default changed.

## Hypothesis and implementation

The [preceding lookahead experiment](history-sampling-efficiency-2026-11-13.md)
reduced particle exhaustion but was too slow in Python. This experiment moved
only deterministic rules calculations into C++: legal children, both private
observations, repetition-key fields, terminal conditions and an optional next
recorded own move. Paths, proposal/target weights, RNG, resampling and
path-dependent repetition checks remain in the original Python sampler.

The interface batches one parent's legal children, bounded at 512 records. It
does not merge hidden histories or cache across parents. An interrupted sampler
retains the exact cursor; it still publishes only complete current endpoints.
The native binary is isolated from all historical bots.

Sources are `research/history_particles_native.py` and
`benchmarks/history_particles/native_kernel_v2.cpp`; the latter includes the
unchanged original rules implementation and adds explicit referee-parity wrappers.
The frozen Python lookahead is the exact semantic reference. Ordinary Python
sampling is a separate cost/support control.

## Preserved preflight failure

[V1](../benchmarks/plans/sketch5-history-native-2026-11-13-v1.json) built, then
stopped before any paired query on a synthetic promoted-rook position with
explicit castling rights. The original native parser removed the promoted
rook's rights; the course referee retained them, including corresponding legal
moves and visibility. V2 repairs that boundary in isolated wrappers, preserving
the fixture and every gate. Its protocol and random seeds are new.

This fixture is not evidence that a promoted rook reacquires castling rights
during a normal game, nor an explanation of an arena loss. No historical native
source or binary was overwritten. All V1 failure artifacts remain available.

## Registered comparison

[V2 protocol](../benchmarks/plans/sketch5-history-native-2026-11-13-v2.json):
twelve already-consumed development streams, queried at 8, 16 and 24 plies;
64 particles; three arms with balanced execution order. Each query shares its
fresh seed across arms for semantic control. Fixed work permits 200,000 logical
operations with a 60-second protective cap; equal-time runs permit three seconds
in resumable 50ms slices. These are 36 correlated queries, not 36 games.

Before those comparisons, native facts matched the course referee across 251
fixed/random positions, 7,495 child transitions and 7,147 recorded-own-action
extensions. Tests include castling through attack, en passant, promotion,
terminal serialization and repetition. Samplers matched at every 103-operation
boundary in fixtures. Distinct private histories sharing one endpoint stayed
distinct. All 36 fixed-work native outputs then matched Python lookahead exactly,
including weights, action paths, private streams and generation ancestry.

## Complete results

| Arm | Fixed-work complete / exhausted | Three-second complete / exhausted / unfinished |
| --- | --- | --- |
| Ordinary Python sampling | 26 / 10 | 17 / 3 / 16 |
| Python exact lookahead | 28 / 8 | 10 / 0 / 26 |
| Native exact lookahead | 28 / 8 | 28 / 8 / 0 |

Median paired speedup over Python lookahead was **5.04x**, above the required
2x. Native completed 18 more equal-time queries than Python lookahead, above
the required four, and did not regress against ordinary Python. Every native
query reached either a complete endpoint or genuine sampled exhaustion; none
stopped at the three-second deadline. Native wall time averaged 1.036 seconds
across all queries, with a maximum of 2.065 seconds. This measures this small
history-reconstruction workload, not full bot decisions or arena hardware.

| Queried ply | Ordinary Python complete | Python lookahead complete | Native lookahead complete |
| --- | ---: | ---: | ---: |
| 8 | 12/12 | 10/12 | 12/12 |
| 16 | 5/12 | 0/12 | 11/12 |
| 24 | 0/12 | 0/12 | 5/12 |

The native and Python lookahead results agree at fixed work by construction and
audit. Speed does not repair their remaining sampling errors. Actual full-board
and placement coverage were **6/36 in every arm**, both fixed-work and wall-time.
No true-board coverage improvement or posterior calibration is established.

Relative to ordinary fixed-work sampling, three cases changed from exhausted
to complete and one changed the other way. Both auxiliary `101220003` colors at
ply 24 and Resolve `101220103` Black at ply 24 completed with lookahead;
auxiliary `101220002` Black at ply 24 exhausted instead. None of those changed
cases retained the actual endpoint. Finite particle resampling can lose useful
branches even when the proposal pruning preserves exact full-history support.

These fresh seeds showed two fewer fixed-work exhaustions, compared with six
in the previous development study. The earlier failed gate remains failed.
This study establishes acceleration of identical lookahead inference; it does
not independently establish a reliable support advantage of lookahead over an
equally fast native ordinary sampler.

## Execution and independent audit

Sketch5 used sixteen pinned worker CPUs, 48–63, verified in completed worker
records; no GPU. Source/compute locks, a 64GiB aggregate RSS watchdog and a
1,200-second supervisor limit remained in force. The batch took 70.24 seconds
including build, contracts, paired cases and audits. Peak aggregate RSS was
473,083,904 bytes. Compiler, source, input and binary hashes are preserved.

Supervisor 2603102 was verified absent at 21:45:28 UTC after clean completion.
One closed fetch preceded the
[independent local review](../results/local-history-native-review-2026-11-13-v1/review.json).
That review pinned 398 source/evidence files, replayed all 8,768 published
histories, verified both private streams and own actions, reproduced gate
arithmetic and checked fixed-work parity. It passed. Linux code was not executed
on the Mac; the local review used the independent Python referee.

All decisions used private transcripts only. Actual replay boards were inspected
after worker outputs were sealed, only to measure descriptive coverage. Earlier
failed protocols, seeds and artifacts are preserved.

## Implication for the next checkpoint

This removes an observed execution bottleneck in the proposed
[learned-history/private-rollout architecture](imperfect-information-research-2026-11-13.md).
It does not remove particle impoverishment, supply a calibrated opponent policy,
or make the uniform legal-move target a resolving-gadget reach distribution.

The next design should compare guidance on the **same native backend**, so that
proposal quality is not confused with Python-versus-C++ speed. Use retained
development histories to design a transcript-conditioned hidden-action proposal,
then qualify on separate game families. Preserve nonzero proposal support and
explicit target/proposal semantics; measure complete support, diversity,
effective sample size and future-observation survival under a fixed clock.
If an existing failed model is examined for this new proposal role, declare
that role and its new gate explicitly; do not silently promote its old weights.

Only qualified histories can feed simulated players' private memories in the
later rollout comparison. Native execution is ready for that research, but no
successor model protocol or playing job is registered yet. The selected release
and paused automations are unchanged; the top-five goal is active and unachieved.
