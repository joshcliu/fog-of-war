# Retain completed weighted histories between turns

The persistent completion study improved supported queries but failed late
prediction. Its controller kept the exact pending frontier and one unfinished
sample, but rebuilt its completed sample collection each turn. The next
component carries those completed histories through new private observations.
It keeps the exact recovery frontier separate and unchanged.

Each live sample retains its board, repetition context, current evidence depth,
identity and global unnormalized log importance weight. To advance a sample,
enumerate its legal next moves, assign the frozen opponent prior before seeing
the resulting observation, then retain only compatible successors. Let their
total prior probability be z. Sample a successor in proportion to its prior and
multiply the trajectory weight by z. Own actions are the recorded action with
probability one. Repeat until the current observation endpoint is reached.
At a deadline the legal-move scan, partial reservoir selection, random state
and factors survive. A later observation extends that same task.

This does not retain every possible hidden history. It retains each completed
importance trajectory in this empirical cloud until evidence gives it zero
weight. Zero-weight draws remain in the total trial count; their board storage
can be released because future observations cannot undo a past contradiction.
No resampling or likelihood pruning is implemented in this component.

## Weight accounting

The existing frontier sampler emits a global weight for the full unnormalized
history distribution at its endpoint. Continuing it with the compatible-move
proposal preserves that target after multiplying by each z. A new cohort of
samples at a later endpoint targets the same global measure. Thus at a common
endpoint t the estimator is sum(w_i f(x_i)) / N, where N includes every original
trial, including rejected ones. Cohort sizes may differ: each individual trial
has coefficient 1/N. We do not normalize each cohort separately or add this
estimate to the exact frontier mass. Normalized posterior estimates divide by
sum(w_i), and are finite-sample approximations.

For fixed, prospectively chosen cohort sizes, the mechanics check compares this
unnormalized estimator against an independently enumerated target. A deadline
can make the number of finished draws depend on their cost, so we do not claim
the same unbiasedness theorem for wall-clock collection. Actual-clock usefulness
must be tested on fresh real histories afterward.

Pending particles are never labelled current. Their retained old weights are
upper bounds on their own possible future contribution because z is at most
one. These bounds describe the empirical cloud only; they are not bounds on
distance to the true posterior. Current-only readout is explicitly incomplete
while particles lag. Stale publications are refused after new evidence while
the committed particles remain available to advance.

## Resource behavior and qualification

The API is deadline-driven. Work counts exist only for interruption tests.
There is no playing target such as 608 iterations or a fixed number of new
draws. Resource admission can refuse another positive particle without changing
the bank or consuming the caller's result. Capacity grants can increase the
admitted storage; a smaller grant is refused. The eventual controller must
measure memory and charge servicing, admission and readout to the turn clock.
This isolated API is not an unlimited-memory promise or a deployable controller.

Before real histories, compare 24 case/prior pairs using three unequal fresh
sample cohorts at successive observation endpoints. All native trajectories
are replayed with the independent Python rules and frozen prior. Compare final
clouds against the exact target and check single-step versus uninterrupted
service equality, including random streams. Separate streams append new
observations during a partial scan or before an old completion is acknowledged.
Model/history mutation, early owner destruction, stale input, storage refusal,
duplicate board draws, zero weights and independent audit corruptions are tested.
Both uniform and frozen learned priors are included, with castling, en passant,
promotion and draw-history fixtures. Existing native APIs must match the frozen
parent library when the bank is unused.

All builds and checks run on Sketch5 under source/compute ownership and up to
24 disjoint CPU lanes. A failed correctness or infrastructure check closes the
study; preserve evidence and use a separately registered repair, not a reroll.
A pass permits a fresh real-history time/coverage/prediction study, not games
or a submission change. Frozen v5 and all previous negative results remain.
