# Replay-valid histories: foundation and cost pilot

November 13, 2026. This implements the first interface recommended by the
[cross-game research review](imperfect-information-research-2026-11-13.md).
It is a qualified research component, **not a qualified playing improvement**.
No neural proposal was trained, no strength games ran, and the selected bot is
unchanged.

**Subsequent work:** the cache and exact-lookahead experiments below have now
[completed with failed admission gates](history-sampling-efficiency-2026-11-13.md).
The next-step text at the end records the original foundation handoff; use the
newer report and coordinator for current status.

## Why histories, rather than only boards

Learned Belief Search points out that a simulated player's recurrent policy
depends on its action/observation history, not just the current physical state.
Hanabi admits a public/private shortcut that general Fog of War histories do not.
See [the primary paper, introduction](https://arxiv.org/html/2106.09086v1).
Our existing streaming witness retains only one path per endpoint board. The new
component retains different paths reaching the same board and reconstructs each
hypothetical player's separate observation and own-action stream.

This is one prerequisite for the proposed learned-belief/private-rollout
architecture. It does not establish a strong rollout policy or import a
game-theoretic safety guarantee.

## Implemented behavior

[`research/history_particles.py`](../research/history_particles.py) starts from
the public initial position and accepts only our side, every private observation,
our recorded actions and whether the queried endpoint is known to be live.
Arbitrary hidden starting boards are excluded from its production constructor.
Separate explicitly public starting positions are allowed for rules fixtures.

For each particle, the component enumerates legal next moves and rejects any
child that disagrees with the supplied observation. Own actions are fixed.
One compatible hidden opponent move is sampled. A proposal callback can later
bias this choice using the already-observed transcript and hypothesized prefix.
For now the real-data pilot uses a uniform proposal.

The declared target prior is uniform over all legal opponent moves. If there
are `L` legal moves and proposal probability `q(a)`, the incremental importance
factor is `1 / (L * q(a))`. For a uniform proposal over `K` compatible moves this
is `K / L`. The target is an explicit baseline model, **not the real opponent's
posterior or a resolving gadget's counterfactual reach distribution**.

Weights are normalized and systematically resampled after a complete ply.
Path likelihoods remain audit provenance; they are not reused as posterior
weights after resampling. Enumeration can pause inside a particle and resume
with the same cursor/RNG state. Only complete target-endpoint histories are
published. Exhaustion and incomplete work publish no stale belief. Game ending,
castling rights, en passant, promotion and repetition history are retained.

## Protocol, failure and corrected run

The [V1 protocol](../benchmarks/plans/sketch5-history-particles-foundation-2026-11-13-v1.json)
passed its mechanics contracts, then failed before any transcript case because
the runner had not created the parent `pilot/` directory. Its source, outputs
and seeds are preserved. This is a runner failure, not evidence against sampling.

[V2](../benchmarks/plans/sketch5-history-particles-foundation-2026-11-13-v2.json)
adds that directory, preserves the algorithm and thresholds, and uses fresh
contract/pilot seeds `2111139101` / `2111139201–2111139236`. It completed on
Sketch5 with sixteen separately pinned CPU workers, no GPU, source/compute
locks and an aggregate RSS watchdog. Worker affinity is assigned per process,
so a fast task cannot start a second job on another active worker's CPU.

The twelve private streams were previously consumed development data. Each was
queried at exactly 8, 16 and 24 plies with 64 particles and a three-second soft
budget. No cases were selected by outcome or rerolled. Actual referee histories
were read only by the parent audit after all private workers exited and proposal
files were sealed.

## Results

| Queried ply | Complete / 12 | Exhausted | Incomplete at deadline | Mean seconds across all cases | Actual endpoint retained |
| --- | ---: | ---: | ---: | ---: | ---: |
| 8 | 12 | 0 | 0 | 1.493 | 4 / 12 |
| 16 | 6 | 1 | 5 | 2.861 | 0 / 12 |
| 24 | 0 | 4 | 8 | 2.722 | 0 / 12 |

All 1,152 published histories passed legal replay, full observation/own-action
consistency, rights and both-private-stream checks. There were 563 distinct
paths versus 532 distinct endpoints, summed within completed cases. The rules,
interrupted/resumed equivalence and malformed-input contracts also passed. A
fixture explicitly retained two hidden histories with the same final board but
different opponent private memories.

In the proposal-weighting fixture, a deliberately favored move appeared in
31.64% of raw draws; importance correction assigned it 4.89% mass, versus its
exact 5% target. Total variation was 0.0486 before resampling and 0.0420 after,
below the predeclared 0.09/0.10 limits. This checks weighting semantics, not
calibration against a real opponent.

The longest requested 50ms slice took 50.337ms. Aggregate parent wall time was
40.08 seconds, including contracts and audits; peak aggregate RSS was about
400MiB. Trial throughput was approximately 5,303 child transitions/second per
second of accumulated case execution. This Python cost is not a native-engine
or arena performance estimate.

The remote job exited successfully and its exact supervisor was verified absent
at 21:05:52 UTC. The [closed-artifact review](../results/local-history-particles-review-2026-11-13-v1/review.json)
then replayed every published path, checked the sealed truth audits, all 36
case summaries, source/output hashes and timing checks. It passed.

## What this changes

The complete-history interface is usable for further research. Uniform sampling
from move one is not yet practical for later decisions: none of the 24-ply
queries completed, and repeated resampling can exhaust its represented support.
Low exact-board coverage is descriptive, not by itself proof of a miscalibrated
posterior; many full boards can remain observationally indistinguishable.

The next bounded engineering hypothesis is to cache deterministic one-step
transition/visibility calculations for repeated board endpoints **without
merging paths, private memories, weights or repetition histories**. The cache
must not cache a history-dependent proposal score. Fixed-work semantic parity
and equal-time completed-history comparisons should precede any use in learning.
No successor protocol or job has been launched.

After establishing affordable reconstruction, train a hidden-action proposal
conditioned on the available private transcript, including observations later
than the hypothesized action but already known at the query time. Its purpose
is to guide inference over the past; it is not access to future game evidence.
Compare it against the same sampler with uniform proposals, with whole-family
splits, fresh qualification and explicit support/latency gates. Only then test
private-policy rollouts and actual game strength. The prior failed neural models
are not silently promoted through this interface.

The original release, current submission, stopped studies and paused automations
remain unchanged. The top-five goal remains active and unachieved.
