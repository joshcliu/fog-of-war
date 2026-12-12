# Information acquisition: source review before another candidate

This records an existing literature lead and its subsequent passive diagnostic.
The initial source review changed no candidate. After the root-reuse screen and
last-root recovery diagnostic both failed, the separately registered observation
partition measurement below passed. No playing feature has been installed.

## Verified source and implementation scope

Zhang's thesis Section 3.8.1 describes an action penalty
`2^(-H(a)) * |I| / M`, using next-observation entropy over uniform search roots
and `M = 10^7`. It aims to limit exact-belief maintenance costs and is usually
small. The source also retains the exact compatible set separately from searched
particles. See [printed pages 47–48](https://csd.cmu.edu/sites/default/files/phd-thesis/CMU-CS-25-121.pdf#page=75).
This is a version-specific method description, not a verified ablation proving
that this penalty alone improves our bot.

The frozen Mac Idle Budget source has entropy reporting in `belief.py` and an
unrelated strategy summary in `strategies.py`. Inspection of the active
`engine_v2.py`/`cfr/gt_cfr.py` path and its leaf evaluator found no equivalent
root action penalty. That is a possible algorithmic extension, not a newly
confirmed correctness bug. The currently running native correctness repairs
and root-reuse screen remain unchanged.

## A mathematical distinction worth preserving

For N uniformly weighted roots, an action partitions the roots into observation
groups with counts n_o and probabilities p_o = n_o/N. Consequently:

```
H(a) = -sum_o p_o log2(p_o)
expected log2(surviving count) = log2(N) - H(a)
geometric mean surviving count = N * 2^(-H(a))
arithmetic mean surviving count = N * sum_o p_o^2
```

These identities follow directly from the partition; the entropy expression is
not generally the arithmetic expected memory requirement. They agree for equal
groups. For ten roots divided into groups of nine and one, the arithmetic mean
is 8.2; the entropy-derived geometric mean is about 7.22. Rare informative
observations can therefore make the two measures differ. Neither expression
includes the branching caused by a subsequent opponent move.

Our retained main belief is capped at 262,144 and can be unfinished or previously
truncated. Its current output count is not then the exact |I| in the thesis.
Using the paper's M with a capped output count silently understates an unknown
full-set size; replacing M by our capacity changes the strength of the penalty
and is a separate adaptation. A faithful first measurement should identify
exact/untruncated snapshots separately and report unavailable size estimates.

## What a later diagnostic would need to distinguish

It should measure observation partitions under the player's legal moves from
authentic saved roots, with no hidden actual state or actual opponent reply.
It should report entropy, arithmetic surviving count, current-belief exactness,
runtime and the original tactical/search quantities separately. It must not
claim that revealing more squares necessarily distinguishes more worlds, or
that reducing the represented set preserves the true state.

The resolving policy is not an argmax of the displayed unweighted visit values.
Consequently, subtracting a bonus from those logs and counting different moves
would not test the thesis's in-search objective. An eventual integration would
need a stated utility modification, correct counterfactual weighting, deadline
accounting, royal-terminal handling and default-off parity before new games.

The completed larger-belief, DFS, reachability, memoization and guard studies
provide reasons to investigate earlier information decisions; they do not
establish this extension. The current partial root-reuse losses likewise cannot
select its formula or hyperparameters. At this source-review stage no protocol,
candidate or score existed. The subsequent passive measurement below keeps the
original coefficient fixed and still supplies no playing-strength evidence.

## Historical size census and implementation boundary

A subsequent [read-only census](../results/misty-information-cost-sizing-2026-11-05-v1/census.json)
inspected all 48 historical Idle Budget candidate streams (2,208 decisions),
keeping the two opponent cohorts separate. It ran no chess simulation, evaluator,
search or new game, and did not compute observation partitions. All input metric
hashes match the already registered historical stream set.

With m uniformly sampled roots, entropy lies between zero and log2(m). The
largest possible difference between two action penalties is therefore at most
`N / M * (1 - 1/m)`. This bound alone gives the following payoff scales when the
tracker reported complete, untruncated support and a nonempty searched root set:

| Historical opponent cohort | Exact search decisions | Median upper bound on action-cost spread | Decisions where that bound reaches 0.001 / 0.01 |
| --- | --- | --- | --- |
| Frozen Linux Adaptive | 674 | 0.00002746 | 97 / 15 |
| Resolving Misty parent | 853 | 0.00001318 | 69 / 12 |

Another 280 and 349 searched decisions respectively had truncated or unfinished
support, so their current counts cannot be used as the paper's exact N. There
were also 12 and 39 empty decisions, and one exact decision without searched
roots. These are support/scale statistics, not pooled strength results. The
0.001 and 0.01 thresholds describe magnitude; they are not experiment gates.
Small bonuses could still break meaningful near-ties, and the bound is loose.
It cannot predict how often the resolving policy would change.

The active `_rust_expand_and_seed` boundary already receives both players'
post-action observation keys for every expanded child, as `_wk` and `_bk`, then
discards them. A passive root-only collector could reuse the appropriate player's
key instead of calling Stockfish again or enumerating new positions. At the
source-review stage this was an unmeasured opportunity. The separate diagnostic
below subsequently checked those modeled keys against MIT private-observation
semantics, action identities and complete sampled-root coverage.

## Completed passive diagnostic

The [preregistered measurement](../benchmarks/plans/macos-misty-information-cost-2026-11-05-v1.json)
and [isolated reader](../benchmarks/misty_information_cost/diagnostic.py) ran after
the previous local jobs released compute. All 50 child processes completed under
the compute lock, nice priority, 6 GiB RSS limit and 900-second overall limit.
No Stockfish query, CFR iteration, new game, source upload or candidate change
occurred. The [gate passed](../results/macos-misty-information-cost-2026-11-05-v1/gate.json).

From each of the 48 previously declared historical streams, the protocol chose
the searched decision with the largest reported exact, never-truncated support,
breaking ties by earliest ply. Every stream supplied a case. This deliberately
tests favorable conditions for the penalty's scale; it is **not** a representative
frequency estimate or a held-out strength evaluation. The probe receives only
the player's delivered current observation, sampled hypothetical roots and
support metadata. It never receives the actual hidden board, opponent reply or
game outcome.

| Measurement | Result |
| --- | ---: |
| Historical contexts / sampled roots / legal actions | 48 / 1,498 / 1,699 |
| Native hypothetical transitions checked against official rules | 52,948 |
| Contexts with original-coefficient action-cost spread at least 0.001 | 42; gate required 8 |
| Median / maximum action-cost spread | 0.006294 / 0.023930 |
| Median / maximum passive collector time | 0.604 / 1.004 ms |

The movement contracts covered both colors, castling, en passant and promotions.
Analytic checks distinguish equal observation groups from the nine-to-one skew
example above. For every historical root/action, native movement and XFEN agreed
with the official referee, as did the delivered observation. Full native keys
and official observations induced the same equivalence classes, not merely
matching entropies. Root states remained unchanged by collection.

For example, the selected context in 1652104 White, ply 66, reported 253,280
exact compatible boards and searched 32 roots. Nd5–f6 split those roots into
22 observation groups, producing a penalty about 0.001398. h2–h3 left all 32
indistinguishable, producing 0.025328. This establishes an information difference,
not a recommendation to play the knight move: tactical consequences and the
resolving objective were not evaluated by this diagnostic.

The measured collector consumes child tuples that native expansion has already
returned. Building those expansions and the independent referee reconstruction
are outside its timer. Consequently this is not measured end-to-end overhead
for a playing integration, full-turn parity, a policy change or Linux latency.
The coefficient remains the thesis's 10^7; no value was tuned to these cases.

Passing permits designing a separate in-search integration and held-out mechanism
test. That test must preserve the root cost as the tree grows, apply it consistently
to counterfactual values and gadget utilities, account for the full turn budget,
and verify exact default-off parity and terminal handling. No games follow
automatically, and the separate Linux correctness cohort remains unchanged.

Applying a cost only to leaf evaluations would be incorrect for a persistent
root-action cost: the cost could disappear when a leaf is expanded. Applying it
only to displayed action values would bypass the resolving objective. A future
playing implementation must specify where the cost enters root action utilities,
counterfactual updates and gadget values, with terminal-win handling and exact
default-off parity. No such implementation is in either running candidate.
