# An anytime posterior with explicit unfinished probability

The separate frontier implementation is now registered and undergoing remote
mechanics qualification. V1 failed its validation-harness wall limit; V2 uses
fresh cases and lossless delta-encoded boundary evidence.
Preserve the failed exact-history study; none of its 24 streams is rerolled.
No playing-bot integration or strength admission follows this mechanics study.

## Evidence that motivates the next architecture

The exact history filter finished only 83/178 queried private endpoints and
reached its state safeguard in 17/24 streams. Yet on the 83 common completed
endpoints, learned trajectory probabilities improved hidden-piece forecasts
about 26% and king-location forecasts about 36% relative to uniform legal moves.
The overall admission gate failed. All queried played moves were actually safe,
so the small worsening in played-action danger Brier measures false alarms,
not detection of actual exposures. A subsequent risk test must include all
available actions and explicitly report positive hazards; it cannot relabel
this failed gate as passed.

The completed distributions also concentrate unevenly. At one 35,110-board
endpoint, the learned model assigns 90% of its probability to 813 boards versus
17,740 under uniform legal moves. At another 845-board endpoint it takes 79
versus 571 boards. These are posthoc concentration measurements, not evidence
that those boards can be found quickly or that top-k pruning is safe.

The next design should preserve unprocessed uncertainty rather than treat
the boards reached before a deadline as the whole posterior. It should share
transition computation across equivalent boards, retire completed bookkeeping
when future arrivals are impossible, and allocate work toward useful probability
mass while retaining a starvation-prevention path. The hard question is whether
this produces a useful partial posterior within the real move allowance.

## A measurable boundary for partial inference

Fix the private transcript endpoint and the assumed opponent policy. Let C be
the total unnormalized mass that has reached this endpoint. Let U be the sum of
all outstanding probability contributions on the unfinished frontier. For a
pending node include its pending increment; for an in-flight increment include
only its unvisited action-probability suffix. Do not count processed incoming
mass again. Merge contributions from different paths using the already qualified
increment/cursor semantics.

In exact arithmetic, each outstanding contribution can only lose mass when
conditioned on later observations. Therefore the final observation likelihood Z
satisfies C <= Z <= C+U. When C>0, let Q be the normalized distribution of
completed mass. The final posterior has the form (C Q + S R)/(C+S), where
0<=S<=U and R is the as-yet-unresolved distribution. Its total-variation distance
from Q is at most U/(C+U). For a fixed continuation value in [0,1], its expected
value error is bounded by the same quantity. This does not directly bound CFR
exploitability or errors in a learned value function.

This is our proposed application of a general anytime inference idea. Work on
[anytime weighted model counting](https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.CP.2024.10)
maintains probability bounds during interrupted search and prioritizes likely
models. We are not implementing its SAT solver or claiming its empirical results
transfer to chess. The derivation above concerns this particular private-history
frontier. All bounds are conditional on the chosen opponent model; a bad model
can remain confidently wrong about the actual opponent.

An initial read-only export is in `benchmarks/weighted_belief/mass_bounds.cpp`.
It includes the frozen kernel without changing its queue or probabilities and
computes C/U by scanning stored nodes. It is not built or qualified. Floating
point probabilities require tolerance analysis or interval arithmetic before
claiming numerically certified bounds. C=U=0 denotes contradiction, not a valid
zero-error posterior. C=0,U>0 is an unfinished filter with no current forecast.

## Next implementation and experiment

First preregister synthetic exact-reference comparisons for every interruption
boundary, delayed mass arrivals, observation appends and compaction. Verify the
likelihood envelope and posterior-distance inequality, and that bounds tighten
for an unchanged endpoint. Use fresh generated cases and freeze all source hashes
before compiling. Track numerical tolerance explicitly.

Then use fresh authentic private histories to measure whether the bound becomes
informative within the ordinary time allowance. Compare the existing deep-first
queue against a mass-prioritized schedule with the same clock. A loose bound near
one is a negative result, even if some plausible boards are produced. Do not
relax the former failed gates retrospectively. Measure all-action king-danger
forecasts, including actual hazards, alongside hidden-piece calibration.

Memory work must preserve a sufficient representation, not store every consumed
object forever. In particular, a layer strictly before the earliest unfinished
layer can be retired once its mass has all flowed onward; the private transcript
remains. Shared board transitions and compact repetition contexts are separate
implementation questions. Their correctness and cost need their own comparisons.

Only after informative bounds and fresh cost/risk qualification should the player
sample search roots from the resulting posterior, applying their probability
once. The ordinary main belief remains a preserved control. No default change,
playing integration or arena submission follows this design document.

## Implemented qualification candidate

`benchmarks/weighted_frontier/kernel.cpp` is a separate fork; the previously
qualified kernel, frozen bot archives and selected release remain unchanged.
It preserves active probability batches, pending later arrivals and the exact
successor cursor across calls. Menus are ordered by probability without deleting
or renormalizing any action. The queue prioritizes the next contribution, with
one oldest-layer service in eight to prevent a layer being ignored indefinitely.
This is a scheduling hypothesis, not a claim that likely histories are always
easy to find or that the assumed opponent model is correct.

Completed objects are retired incrementally only from event layers strictly
earlier than every unfinished operation. Their probability has already reached
later nodes; the complete private event ledger remains. Recycled slots count
against the same explicit memory safeguard. When another successor would exceed
that safeguard, the component returns a capacity pause without advancing its
cursor or losing the contribution. An explicit capacity increase may resume it;
there is no automatic memory increase or silent approximation. Persistent live
support can still exhaust available memory.

The fresh qualification compares ten generated/rule fixtures, two frozen priors
and six service schedules against the independent Python referee, inspecting
every single-service pause. It checks probability envelopes, partial-posterior
distance, monotonicity at fixed endpoints, late arrivals, observation appends,
compaction, zero-time calls and capacity pause/resume. Floating comparisons use
1e-10 tolerance; they do not constitute interval-arithmetic certification.

The clock is checked between atomic preparation, successor and retirement
operations. It cannot interrupt inside one operation, restore a killed process,
or preserve all work performed by an external evaluator. The count argument is
used only to inject diagnostic pauses. Ordinary service has no work-count target.

## Qualification harness failure and repair

V1 completed 60 of 120 planned comparisons with 83,468 checked boundary records,
then stopped for two 240-second subprocess timeouts. The same two cases had
already completed breadth-first propagation to 2,228 states, with 11,238 boundary
records each; writing full posterior snapshots produced 90.99 and 146.75 MB of
compressed evidence. Partial subsequent traces are preserved, including their
incomplete gzip endings. No posterior assertion was observed, but the final
capacity and independent qualification were never reached: V1 FAILED. See
`results/local-weighted-frontier-failure-review-2026-11-17-v1.json`.

V2 keeps the kernel hash unchanged, checks every boundary and records only
changed/deleted endpoint entries. The independent reader reconstructs the full
posterior before applying its Python-rule checks. It uses fresh generated seeds
131726001–002 and new rule paths, eight pinned lanes and a 600-second diagnostic
subprocess allowance. These are harness resource changes, not additional bot
turn time. No failed trace is replayed or counted as a pass.

V2 also FAILED: 108 comparisons completed before a 600-second checker timeout.
Delta logging reduced evidence size but whole-vector serialization and checking
at every boundary still caused quadratic diagnostic cost. V3 uses a diagnostic
native delta reader and an incremental independent Python oracle. Every boundary
checks new contributions against the exact target and the likelihood envelope;
full native readout and explicit total-variation comparisons additionally occur
on every reset/completion and every 256 records. Two mutated-evidence controls
were rejected. The inference kernel stayed byte-identical across V1/V2/V3.

V3 PASSED all 144 comparisons and 511,456 interruption boundaries. The local
audit verified 145 source/input pins and 199 artifacts, including the capacity
pause/resume test. At most 255 final states were present in these fixtures.
Floating comparisons use 1e-10 tolerance, not certified interval arithmetic.
The receipt is `results/local-weighted-frontier-mechanics-review-2026-11-17-v3.json`.
No actor, submission or default changed.

## Fresh authentic-history qualification

Protocol `benchmarks/plans/sketch5-weighted-frontier-histories-2026-11-17-v1.json`
compares the old weighted DAG against the preserving frontier on all 24 frozen-v5
seats of the archived Growth V4 cohort. These streams were not used in the prior
history inference study, but were previously examined for gameplay: they are
development data, not untouched confirmation. Both arms use the same frozen
private-opponent model, 262,144-state safeguard and 35% of the original complete
turn allowance. Ordinary inference has no service-count stopping rule. Readout
is charged to that allowance; no capacity increase or restart is permitted.

The predeclared gates require useful partial posteriors on at least 75% of
native-live queries and half of late queries, a ten-percentage-point gain over
the control, clean clocks and accurate hidden-piece/king/action-exposure forecasts.
All legal actions are scored after forecasts are sealed, so positive danger cases
are included. Geometric king exposure is a diagnostic, not win probability; it
does not account for terminal wins/draws. Referee truth is never used by inference.
Only a passing gate permits separately registered playing integration; no games
or promotion follow automatically.
