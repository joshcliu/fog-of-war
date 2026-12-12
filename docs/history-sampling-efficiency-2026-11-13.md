# Complete-history sampling: cache and exact lookahead results

November 13, 2026. Two separate component studies followed the
[history-sampler foundation](history-particles-foundation-2026-11-13.md).
Both passed their mechanics and independent artifact audits. **Neither passed
its complete admission gate.** Neither changes the playing bot or qualifies a
stronger checkpoint.

**Subsequent result:** the [native implementation](history-native-results-2026-11-13.md)
passed its separate speed/parity gate. The next-step section below records this
study's original handoff; consult the newer report for current status.

These are development diagnostics on twelve already-consumed private streams,
each queried at 8, 16 and 24 plies. They are not 36 independent games or fresh
generalization tests. Each query used 64 particles. Both studies compared fixed
work (200,000 logical units, 60-second protective limit) and three-second wall
budgets with resumable 50ms slices. Each had fresh registered seeds. Within each
query, arms deliberately shared a seed for comparison; the two studies used
different seeds and must not be compared as one common control cohort.

## Deterministic cache: faster, but below the declared completion gain

The [cache protocol](../benchmarks/plans/sketch5-history-cache-2026-11-13-v1.json)
tested bounded caches of 4,096 position records and 16,384 transitions. A cache
is cold at the beginning of each query. It shares legal moves, visibility and
other deterministic rules work, while preserving separate paths, private
memories, weights, RNG evolution and path-dependent repetition counts.

Fixed-work semantic parity passed. Median speedup was **1.58x**; aggregate
speedup was 1.59x. Under three seconds, complete queries rose from **19/36 to
24/36**. The registered gate required at least 1.5x median speedup and six more
complete queries. The observed gain was five, so the component failed admission.
The threshold was not changed after seeing the result.

| Queried ply | Control complete | Cache complete | Control exhausted | Cache exhausted |
| --- | ---: | ---: | ---: | ---: |
| 8 | 12/12 | 12/12 | 0 | 0 |
| 16 | 7/12 | 10/12 | 0 | 0 |
| 24 | 0/12 | 2/12 | 4 | 7 |

More exhausted cases under the clock do not imply that caching changed the
inference: it sometimes reached the same empty population sooner. Incomplete
cases count in the denominator. Both arms retained the actual full endpoint in
five queries, all at ply 8. This post-seal measurement does not establish
calibration or strength.

The [independent closed review](../results/local-history-cache-review-2026-11-13-v1/review.json)
replayed all 6,336 published histories and passed. The source, inputs, outputs,
gate and runtime records remain under
`results/sketch5-history-cache-2026-11-13-v1/`.

## Exact lookahead: fewer dead ends, too expensive in Python

The [lookahead protocol](../benchmarks/plans/sketch5-history-lookahead-2026-11-13-v1.json)
tested a different hypothesis, without the cache. During reconstruction of a
past hidden move, the sampler can already know our subsequent recorded move and
observation. It now checks that deterministic extension before sampling and
resampling a particle. It never consults an observation beyond the query time.
Only branches incompatible with the complete supplied transcript are rejected.

For example, in a rules fixture Black's recorded `Nb8-c6` reveals a white pawn
on d4. Several earlier white moves fit Black's first observation, but only
`d2-d4` explains the subsequent observation. With one particle, ordinary
sampling completed 2/16 trials; lookahead completed 16/16. This is inference
using evidence already observed, not prediction of an opponent's future move.

An exhaustive 44-history fixture preserved every valid complete history and its
unnormalized target mass. Proposal probabilities changed and were audited
separately; weighted total variation over 1,024 draws was 0.0789, below the
registered 0.20 bound. Interrupted/resumed and prefix-only checks passed.

| Comparison | Control complete / exhausted / unfinished | Lookahead complete / exhausted / unfinished |
| --- | --- | --- |
| Fixed work | 24 / 12 / 0 | 30 / 6 / 0 |
| Three-second budget | 18 / 6 / 12 | 10 / 0 / 26 |

The six fewer fixed-work exhaustions passed the support threshold of four.
But the equal-time completion regression failed the cost gate. Zero wall-budget
exhaustions cannot be called success when 26 queries simply did not finish.

Seven fixed-work cases changed from exhausted to complete, while one changed
the other way. For example, both colors of auxiliary game `101220003` at ply 24
became complete; Resolve game `101220103`, Black at ply 24, became exhausted.
Lookahead preserves the full mathematical support, but finite resampling can
still lose useful branches. It does not monotonically improve every sample.

Actual full-endpoint retention also did **not** improve: fixed-work coverage
changed from 9/36 to 7/36, and equal-time coverage from 9/36 to 6/36. Complete
compatible histories and retention of the true history are different metrics.
Neither is by itself a playing-strength result. These outcomes rule out claiming
that this diagnostic demonstrated better real-board coverage.

The [independent closed review](../results/local-history-lookahead-review-2026-11-13-v1/review.json)
replayed all 5,248 published histories and reconstructed the metrics and failed
gate. All private-observation, own-action and rights checks passed. Results are
under `results/sketch5-history-lookahead-2026-11-13-v1/`.

## Execution and provenance

Both studies ran on Sketch5 using sixteen pinned CPU workers (48–63), no GPU,
source/compute locks, a 64GiB aggregate RSS watchdog and a 1,200-second hard
supervisor limit. Parent elapsed times were about 38 and 53 seconds; peak
aggregate RSS was approximately 548 and 405MiB respectively. These are batch
costs, not per-move or arena latency claims. Every worker received only its
private transcript. Referee histories were opened only after workers exited
and outputs were sealed, for retrospective audit.

The cache supervisor 2559710 was verified absent at 21:17:46 UTC and lookahead
supervisor 2577129 at 21:27:29 UTC. Both terminal records are clean. Artifacts
were fetched after closure and independently audited locally under the compute
lock. Prior failures and frozen artifacts remain intact.

## Next bounded hypothesis

The [cross-game architecture](imperfect-information-research-2026-11-13.md)
still needs affordable complete histories before learned private-policy
rollouts. The next proposed engineering experiment is to move deterministic
rules, visibility and the known-own-move check into a batched native kernel.
Existing `native/belief.cpp` supplies a starting point, not an already-qualified
implementation of this interface.

Keep histories, proposal/target weights, private memories and RNG semantics
unchanged. Differentially check the native rules against the course referee,
including castling, en passant, promotion and terminal handling. Keep repetition
history outside board-only caches. Then require exact fixed-work parity and an
equal-clock throughput improvement with fresh seeds and a protocol saved before
execution. No successor protocol or job is registered yet.

This targets the observed cost rather than quietly accepting either failed
candidate. A faster sampler would still require coverage qualification and a
separate playing experiment. The current uniform opponent target is not a
calibrated real-opponent posterior or a resolving gadget's reach distribution.
Learned proposals, continuation values and population training remain separate
future stages. Submission/default unchanged; automations paused; the top-five
goal remains active and unachieved.
