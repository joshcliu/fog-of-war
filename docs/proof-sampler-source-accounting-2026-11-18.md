# A failed source draw must remain a trial

While V2's small-case qualification was running, review found an error in the
experimental source-selection loop. This is separate from V1's result-recorder
failure. Neither implementation is used by a playing bot.

Suppose the source mixture contains one valid part of mass 1 and one already
proved impossible part of mass 1. The desired unnormalized terminal mass is 1.
The old loop draws from mass 2. If it draws the valid part first (probability
one half), it emits weight 2. If it draws the impossible part first, it removes
that part, immediately draws again, and emits weight 1. The average emitted
weight is therefore 1.5, not 1. Rechecking each returned path and its local
factors is insufficient: the unreported failed draw changes the sampling law.

The repair keeps the selected impossible source as a zero-weight completed
trial. Only after that trial is acknowledged does it remove the source from
future proposals. On the first trial the two possible weights are 2 and 0,
whose expectation is 1. Later proposals may omit the certified zero-mass part
and return weight 1. If the exact parent changes before acknowledgment, the
stale index is rebuilt instead of removing an entry from the new index.

Before further qualification, add a dedicated two-source contract. It uses one
legal observed pawn move and an intentionally incompatible synthetic seed, not
referee truth in a playing decision. Stop the preparation as soon as the
incompatible seed has a valid certificate but before any source removal.
Across 512 fresh seeds, inspect the first subsequent trial. All corrected
weights must be either 0 or 2, both outcomes must occur, and their mean must lie
within the preregistered bounded-sample interval around 1. An unchanged V2 native
library is a negative control: it should produce weights 1 and 2 with mean near
1.5 and fail this contract. Audit every certificate and trajectory independently.

V2 remains invalid even if its original finite-sample checks pass. Those checks
use conservative absolute bounds based on total unresolved mass and need not
detect a small number of biased draws. Preserve the entire run and register a
new version with fresh random seeds. No strength games or integration follow
without this correction and the original qualification gates.
