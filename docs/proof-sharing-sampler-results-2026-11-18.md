# Proof-sharing sampler: probability repair and qualification

The experimental sampler reuses exact proofs that a hidden history cannot match
the player's observations. Its intended benefit is to stop repeatedly exploring
the same impossible continuations. It never removes a board merely because it
has low model probability. No version is integrated into a playing bot, and
frozen Fogitos v5 remains the submission checkpoint.

## A passed test suite was not sufficient

Sketch5 V2 completed all 24 case/prior comparisons and 48 observation-extension
streams. The original audit checked 35,330 paths, 1,440 certificates, 16 source
removals and 352 default-off parity trials. Every registered gate passed, and
the independent artifact check verified 191 pins and 78 sealed files. The run
finished in 904 seconds without hitting its watchdog.

Nevertheless, code review found a counterexample to its probability accounting,
so V2 is rejected. With one valid source of mass 1 and one already certified
impossible source of mass 1, the sampler returned weight 2 if it selected the
valid source first. If it selected the impossible source, it removed it and
silently redrew, returning weight 1. The expected emitted weight was 1.5 instead
of the required 1. Per-path checks and conservative finite-sample bounds missed
this conditional selection error. The original passing report is preserved
alongside the explicit rejection receipt; it must not be used to justify
integration.

The corrected implementation emits the selected impossible source as a
zero-weight completed trial. It removes that source only after acknowledgment,
and only if the source index is still current. This keeps the failed draw in the
trial denominator. The immediate possible weights are then 0 and 2, whose
expectation is 1. A subsequent proposal can legitimately omit the zero-mass
source. New observations or exact-parent compaction cancel the old-index
deletion instead of applying it to a different collection.

## Separate local development result

The bounded Mac regression used 64 fresh seeds for each of two priors. The old
native source produced only weights 1 and 2, with means 1.547 and 1.469. The
corrected source produced only 0 and 2, with means 1.094 and 0.938, consistent
with the target mass of 1 under the registered bound. The exact outcome-set
requirement distinguishes the implementations; this small sample is not a
precise estimate of bias or playing strength.

Eight deferred-deletion cases also passed: append a new observation and finish
the exact parent while a known-zero result is awaiting acknowledgment. The
sampler rejects the stale publication, publishes the current zero trial, leaves
the new source index intact and returns a valid subsequent sample. Full service
and single-operation interruption produced identical outputs and RNG state.
Both local binaries, all 190 input/source pins and 11 sealed files were checked.
The complete test took 4.1 seconds under the local compute lock.

Two recorder failures remain preserved. Linux V1 attempted to serialize tuple
keys in parent snapshots; 22 case processes stopped while saving and two
completed. Local V1 attempted to create the same build receipt twice; its old
negative control completed but the corrected test had not started. Neither is
counted as a qualification pass. Repairs used new protocols and random seeds.

## Linux qualification passed

V3 runs the isolated implementation in `benchmarks/proof_sampler_repair`. Its
new contract uses 512 fresh conditional draws per prior for both corrected and
frozen V2 libraries, plus 16 deferred-deletion cases. These precede the original
24 case/prior comparisons and 48 observation-extension streams on fresh seeds.
All cases and the post-save independent audit passed. The corrected sampler's
two conditional means were 0.99609 and 0.95703, against the target of 1; the
frozen negative control produced 1.49805 and 1.47852 and failed. The corrected
outcomes were exactly 0 or 2, whereas the negative control returned 1 or 2.
All 16 deferred-deletion mutation cases passed.

The broader independent Python-rule audit checked 35,332 paths, 1,756
certificates, three source removals and 48 observation-extension streams.
Full service and single-operation interruption agreed across 1,263,274
boundaries; 352 default-off parity draws matched the frozen parent. The tests
exercised 49,636 certificate hits and 32 dependent certificates. Those are
mechanism counts on the registered fixtures, not a measured real-game speedup.
All 94 deliberate corruptions were rejected. The largest measured atomic
service call was 5.25 ms, below the registered 250 ms limit.

Supervisor 3814267 completed at 06:04:27 UTC, exit zero. It was verified absent
before fetching, and the source/compute ownership is released. The complete
run took 997.3 seconds under its 1,800-second watchdog. A separate read-only
local audit verified 200 source/input pins, 81 sealed files, the binary hash,
aggregate counts and source-contract arithmetic. No native code was rerun
locally. This qualifies mechanics on exact small cases; it does not establish
unbiased deadline-stopped estimates, real-history usefulness or playing strength.

The next useful experiment, conditional on qualification, is a separate
same-clock private-history comparison with completed-history retention held
fixed. It should measure current compatible trajectories, effective sample
size, unresolved mass, predictive accuracy and total charged cost before any
playing integration. Correct bookkeeping alone does not show that this method
can recover enough plausible boards in real games. The controlled comparison is
specified in `docs/proof-retention-history-design-2026-11-18.md` as a design;
its executable protocol, fresh roster and seeds are not yet registered.

Evidence:

- `results/local-proof-sampler-v2-rejection-2026-11-18.json`
- `results/sketch5-proof-sampler-mechanics-2026-11-18-v2/review.json`
- `results/macos-proof-source-accounting-2026-11-18-v2/review.json`
- `docs/proof-sampler-source-accounting-2026-11-18.md`
- `benchmarks/plans/sketch5-proof-sampler-mechanics-2026-11-18-v3.json`
- `results/sketch5-proof-sampler-mechanics-2026-11-18-v3/review.json`
- `results/local-proof-sampler-review-2026-11-18-v3.json`
- `results/local-proof-sampler-failure-2026-11-18-v1.json`
- `results/local-proof-source-recorder-failure-2026-11-18-v1.json`
