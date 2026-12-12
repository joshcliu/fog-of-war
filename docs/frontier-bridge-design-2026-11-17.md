# Keep completing weighted paths from unfinished belief work

The endpoint-first comparison produced 47 extra current forecasts, each with
one board. Returning to global prefix priority after that first board did not
build a representative current belief. This new component repeatedly samples
complete, observation-compatible paths from a frozen snapshot of unfinished
work. It does not alter or prune the exact frontier.

The proposal uses observation-conditioned sequential importance sampling:
restrict the next move to compatible children, then retain the probability
normalizer in the sample's weight. This follows the importance-weight accounting
described by [Doucet and Johansen](https://www.stats.ox.ac.uk/~doucet/doucet_johansen_tutorialPF2011.pdf),
sections 3.3 and 4.2. Conditional proposals can still have poor effective sample
size; their correctness alone does not establish efficient inference.

## Probability accounting

A frozen frontier decomposes into disjoint contributions: current endpoints,
unstarted pending increments, and the unvisited suffix of an active increment.
Old propagated mass is already represented in descendants and must not be
counted again. Let these contribution masses be w_j, summing to S=C+U.

Draw contribution j with probability w_j/S. For an active suffix, normalize
its remaining move probabilities by their suffix sum; a pending increment uses
the full transition law. At each remaining event, enumerate legal children,
apply the recorded own move or frozen private opponent policy, and retain only
children matching the private observation and continuation semantics. If their
probability sum is z, draw among them proportional to probability and multiply
the importance weight by z. A rejected path has weight zero. A successful
endpoint receives W=S times the product of all z factors. A contribution already
at the current endpoint has W=S.

For fixed independent draws, the expectation of W times an endpoint indicator
is its unnormalized target mass: the contribution-selection probability and
each conditional proposal denominator cancel. The full distribution therefore
has support from both resolved and unresolved work, without pretending the
first completed board represents all of it. Self-normalized finite-sample
estimates are biased. Stopping after a wall-clock-dependent number of paths
also does not inherit a fixed-N unbiasedness claim.

## Deadline and ownership behavior

Index construction, move enumeration, evidence filtering and path completion
advance in resumable units. A deadline retains the index cursor, selected
prefix, random state, unfinished move scan, partial likelihood and completed
output. An unread result is never overwritten. Ordinary service is deadline
driven; fixed draw/service counts are qualification controls only.

The sampler borrows an immutable parent and does not copy the entire belief.
It refuses work or publication if that parent changes. This first component
does not transfer a partially sampled query across a new observation; such
transfer requires a separate design. The underlying exact ledger and frontier
remain intact. Finite-memory admission, indexing cost, weight degeneracy and
real-history latency remain to be measured; nothing is integrated into v5.

## Qualification and subsequent decision

Protocol `sketch5-frontier-bridge-mechanics-2026-11-17-v1` tests 12 small
trajectories, two priors, and fresh/partial/overlapping-increment/complete
frontiers. The Python referee independently reconstructs the exact expectation
of every frontier partition and verifies every sampled move and weight.
Identical random seeds must produce identical trials with uninterrupted versus
one-service execution. Zero-time calls are inert, parent state unchanged,
stale endpoints rejected, and mutation controls must fail.

The 1,024-draw estimator check is fixed-N diagnostic evidence only; its explicit
Hoeffding tolerance is on unnormalized mass, not a posterior-quality guarantee.
No games follow automatically. If mechanics pass, register a fresh authentic
history comparison at matched total budgets. It must assess all queried
forecasts, failed/zero-weight proposals, effective sample size, hidden-piece and
king prediction, action risk, memory, and time before playing integration.
The previous exact-frontier qualification remains failed; this is a new
approximate inference role, not a relaxed claim about its unresolved-mass bound.
