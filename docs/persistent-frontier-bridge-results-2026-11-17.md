# Preserve hypothesis computation across turns

The standalone persistent sampler passed its mechanics qualification on Sketch5.
An active hypothesis now retains its copied board, repetition history, partial
move scan, weighted-reservoir choice, random state and probability scale when
the exact parent advances, normalizes, or receives new private observations.
A completed but unread old-turn hypothesis is extended before it can be returned.
This component is not imported by the playing bot, and no strength games ran.

## Completed evidence

- 24 case/prior comparisons, using three fresh six-ply histories in both
  perspectives plus six special-rule fixtures, under uniform and learned priors.
- 22,528 fixed-N draws from normalized frontiers, with exact Python-rule
  partition checks and preregistered mass-error tolerances.
- 288 cross-observation trials, each paired with identical random seeds under
  uninterrupted and single-service execution. All 10,968 injected interruption
  boundaries produced identical final paths, weights and sampler state.
- 96 trials interrupted indexing, 96 interrupted an active move scan, and 96
  held an unread result while further observations arrived. The latter 96
  revoked the stale publication and resumed it before readout.
- 352 old-API/default-off and unchanged-parent sampler draws matched the frozen
  parent exactly. Two fully contradictory frontiers refused sampling.
- Model/history-prefix mutation, changing the root prior during ownership and
  destroying a borrowed parent were refused. Independent audit rejected three
  deliberately corrupted output records.
- Remote independent Python-rule review passed. Local read-only verification
  checked all 175 source/input pins and 100 sealed artifacts, and recomputed
  global-weight arithmetic with maximum discrepancy below 9e-16.

Of the cross-observation trials, 173 yielded a compatible current endpoint;
115 correctly returned zero weight after their sampled branch contradicted
later evidence. These are rejected hypotheses, not process failures. They also
show why retaining a path does not guarantee that the path remains plausible.
The largest actually sampled support in the fixed-N checks was 857 states.
This counter uses observed samples only; the earlier study's reporting bug is
not repeated.

## Why probability scale matters

The parent periodically normalizes its completed belief. A saved task may have
started before that normalization. Its local weight cannot be compared directly
with a newly started task's weight. Each task therefore stores the source log
evidence and frontier mass; its global log weight is

`source_log_evidence + log(source_frontier_mass) + sum(log(accepted_fraction))`.

The independent reader reconstructs each accepted fraction with the official
Python rules and checks every private observation and own move. Source
partitions are independently compared with the whole-prefix exact distribution.
No referee board is supplied to a hypothesis decision.

## Limits and next step

These small fixtures qualify state preservation and probability accounting,
not full-game inference quality, turn latency or strength. They do not establish
unbiased self-normalized or deadline-stopped estimates. The native service uses
a deadline by default; fixed work counts here exist solely to exercise every
interruption boundary. Real-history evaluation must charge synchronization,
indexing, move preparation, sample collection and projection to the same clock,
and measure atomic-operation deadline overshoot.

The exact parent retains pending alternatives, while this sampler retains one
active copied completion per instance. A changed parent invalidates the derived
selection index, which can be rebuilt without discarding hypotheses. This is
not a promise to materialize every possible history in finite memory, nor a
general cross-turn search-tree or regret-reuse implementation. State is kept in
memory during the process; crash/restart serialization is not qualified here.

Next is a separately registered authentic-history comparison of exact
enumeration alone and persistent completion under the same total belief
allowance. Record missing forecasts and weight concentration as well as
hidden-piece, king and action-risk prediction. No subsequent protocol or job
has been registered, and no automatic game admission follows from these tests.

## Resources and artifacts

The study used 24 disjoint four-logical-CPU lanes, a 4 GiB per-child ceiling,
and the source/compute locks. Maximum child RSS was 112.5 MiB and the slowest
case/prior pair took 57.7 seconds. The final independent rule audit ran under
the same parent lock. Supervisor 1126808 completed at 23:56:31 UTC and was
verified absent at 23:57:37 UTC. No failures or rerolls occurred.

- Protocol: `benchmarks/plans/sketch5-persistent-bridge-mechanics-2026-11-17-v1.json`.
- Implementation, runner and readers: `benchmarks/persistent_bridge/`.
- Sealed result: `results/sketch5-persistent-bridge-mechanics-2026-11-17-v1/`.
- Local audit: `results/local-persistent-bridge-mechanics-review-2026-11-17-v1.json`.
- Qualification binary SHA-256:
  `7c1d7f0e7cebd620009ac68c0fd471f55961605907dc8d7c4cfc1bff3eebd80b`.

The selected v5 release and all prior protocols remain unchanged. Automations
remain paused; the top-five goal remains active and unachieved.
