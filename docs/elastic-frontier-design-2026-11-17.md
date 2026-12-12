# Memory-accounted weighted inference

The prior preserving-frontier study failed coverage despite clean clocks. It hit
262,144 live states in 18/24 streams; one subsequent update used only 12 ms of a
1.75-second allowance. Its work was retained but its next allocation was blocked.
This study isolates whether explicit memory-accounted growth can make that work
useful at the same clock, model and scheduling policy.

Both arms use the exact qualified frontier kernel. Only the allocation controller
differs. The control retains the 262,144-state limit. The candidate starts at that
same capacity; on a capacity pause it checks resident and virtual process bytes.
If there is headroom under a 2 GiB service ceiling, it grants more slots, reserving
twice observed process bytes per live state and granting at most 25% of the current
capacity in one increment. There is no separate target number of states or solver
passes. Measurements occur between 50 ms service slices, which are scheduling
quanta rather than total-work limits. Both arms use the same slicing/measurement.

The process has a hard 4 GiB address-space limit; the remaining 2 GiB is headroom
for projection, bookkeeping, serialization and allocator variation. The estimator
is not a proof of future allocation size. The study audits measured service
overshoot, process memory, all failures and clock costs. On denied admission the
pending contribution and successor cursor are unchanged. It never prunes,
restarts, inserts hypothetical boards or treats capacity as a contradiction.
The old qualified kernel and every submitted package remain byte-identical.

Fresh small-fixture preflights compare projections/metrics against independent
Python rules and repeatedly force capacity pauses, denied grants and resumed
grants to the same exact posterior. They also verify zero-time calls are inert.
No authentic-history filter is admitted before these checks pass.

The 48 filters use 24 frozen-v5 private streams selected solely by metadata: the
V2 protocol uses seed pairs 13–24 in the closed Wide Refinement confirmation cohort. They are
fresh to the weighted-inference studies and postdate model training, but prior
gameplay analysis makes them development data rather than untouched confirmation.
Both arms use 35% of each recorded complete-turn budget through ply 64. Forecasts
are sealed before truth scoring. Per-query evidence serialization is outside the
decision allowance on both arms; inference and projection are charged. Each
projection is released after serialization to avoid accumulating audit data in
the bot's memory across turns.

The candidate must have current support on at least 90% of native-live queries,
informative bounds on at least 75% (and 50% from ply 40 onward), and at least a
ten-percentage-point informative gain over the matched fixed-cap control. P95
charged time must fit within 1.1 times the allowance; sampled service memory may
exceed the 2 GiB ceiling by at most 256 MiB. At least four streams must actually
receive a grant. The previous hidden-piece, king and all-action exposure accuracy
gates remain, including hazardous actions and paired uncertainty. These bounds
are conditional on the frozen opponent model, with numerical tolerance rather
than interval certification. Passing would qualify a component, not a stronger
bot; playing integration and strength tests would still need separate protocols.

Use 24 disjoint four-logical-CPU lanes under the shared compute/source locks,
limited by available memory. No GPU is useful for this unchanged native inference
work. Each filter has a 240-second watchdog; the complete study has an 1,800-second
budget. An integrity/infrastructure failure stops new admissions and preserves
all started results. A failed gate admits no games and must not be rerolled.

V1 failed input verification before building or executing any case. Its historical
independent audit was local but incorrectly listed as a remote-owned artifact.
V2 uploads a byte-identical audit copy as an explicit local input, uses fresh
preflight seeds and the next 12 metadata-selected pairs, and preserves V1's log
and failure receipt. Controller/kernel code is unchanged. V2 is dispatched under
supervisor 911461; dispatch is not a passed qualification.
