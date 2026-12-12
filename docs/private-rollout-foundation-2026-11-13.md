# Private rollout search: first exact diagnostic

Completed November 14, 2026, 00:50 UTC. Independent review completed 00:53 UTC.
**The component gate passed. This is not a playing-strength result or a release change.**

The cross-game research recommends evaluating actions with simulated players
that see only their own observations. The new component implements that boundary,
including separate private contexts and exact repetition history. A complete
hypothetical board belongs to the rules simulator, not to either actor.

## What is implemented

`research/private_rollouts.py` carries a physical state, both players' private
observations and previous own moves, known own castling rights, and repetition
keys. It restores this state from the existing replay-valid history interface.
Policy calls accept only the explicit private-input type. Transition caching
shares physical rules work, never policies or private memories across worlds.

Each sampled round compares all candidate moves on the same sampled world and
random tape. Estimates publish only complete comparison rounds. An interrupted
call retains its partial trajectory and resumes it; it does not discard completed
work or expose unbalanced action estimates. Deadline checks occur between bounded
steps, so this is not a hard real-time guarantee for an individual native call.

The diagnostic continuation policy is deliberately explicit: a 3:1 mixture of its
two highest privately scored moves, using visible captures, promotions and an
immediate-reversal penalty. It is not a qualified playing policy. The objective
is terminal reward within four or six plies, with exactly zero reward at a live
cutoff. It does not approximate eventual full-game value.

## Registered experiment and results

Protocol: `benchmarks/plans/sketch5-private-rollouts-2026-11-13-v2.json`.
Output: `results/sketch5-private-rollouts-2026-11-13-v2`.

There were 24 synthetic cases, balanced by color, with eight explicitly weighted
worlds and up to four candidate actions per case. These are small constructed
distributions, not reconstructions of actual opponent beliefs. Three independent
sampling seeds per case used nested 32/128/512-round prefixes. Exact enumeration
and an independent Python-referee recursion supplied the reference values.

| Balanced rounds | Value RMSE | Mean exact action regret | Worst exact action regret | Cumulative p95 seconds |
| --- | ---: | ---: | ---: | ---: |
| 32 | 0.11132 | 0.01992 | 0.29530 | 0.238 |
| 128 | 0.05745 | 0.01011 | 0.19973 | 0.769 |
| 512 | 0.02563 | 0.00181 | 0.03429 | 2.719 |

Values use the -1/0/+1 terminal scale. Regret is the exact value difference
between the best candidate and the sampled estimator's selected candidate under
this declared policy and horizon; it is not tournament regret or lost win rate.
Twenty-three cases had a value range of at least 0.1. All eight predeclared
accuracy, nontriviality and cost checks passed. Exact native/reference values
agreed within 1e-12. There were no V2 runtime, legal-action or provenance failures.

Six rule fixtures, 160 random transitions, hidden-input rejection, same-private-
input invariance, zero-deadline behavior, and 221 interruption slices passed.
Sixty-four uninterrupted rounds matched sliced execution exactly. A deliberately
clairvoyant max/min control differed from the private-policy calculation; because
it also changes the continuation policy, this is not a pure information ablation.

The 16 pinned CPU workers used Sketch5 cores 32–47, no GPU, under the parent
compute/source locks and a 64 GiB aggregate watchdog. The study took 19.42 seconds.
Per-case latency is measured under that concurrency, with cold transition caches
per sampling seed. It is not an arena CPU estimate. Nested prefixes share samples;
the 216 saved checkpoints are not 216 independent strength observations.

## Preserved V1 failure

V1 passed its contracts but stopped during case construction: an enemy placed on
a formerly empty pawn-capture diagonal made that square visible. The resulting
worlds did not all share the same root observation, and the assertion rejected
them. No games ran. V2 rechecks the actual observation after placement, adds a
direct pawn-diagonal regression, and uses fresh case/contract/sampling seeds.
The rollout core and scientific gates are unchanged. V1 source, protocol and
partial artifacts remain at `results/sketch5-private-rollouts-2026-11-13-v1`.

## Independent audit

`benchmarks/private_rollouts/review.py` does not load the rollout implementation
or Linux native library. Its separately written recursion uses the course referee
and the explicit private continuation formula. It checked all 24 exact problems,
10,329 terminal/cutoff leaves, 216 sampled checkpoints, seeded world-selection
counts, sums, action choices, metric/gate arithmetic, 18 source pins and 80 result
artifact hashes. It passed under local compute/source locks in 1.88 seconds.
This is a correctness review, not a mixed-platform strength comparison.

Audit: `results/local-private-rollouts-review-2026-11-13-v1/review.json`.
Exact remote supervisor 3086428 was absent at 00:51:06 UTC after clean completion.
Selected submission SHA256 remains
`55b47361933f97323906b4242aed4f0ecff2d9b566791ee57a8a77670d2dc62d`.

## What this permits next

Only a separately registered authentic-history rollout diagnostic. It does not
admit the failed neural models, certify our belief distribution, or launch games.
The broader checkpoint still needs a useful private policy, enough historically
compatible worlds, and a continuation value trained for the policies being
simulated. Longer/full-board positions and interruption overhead remain unmeasured.

The next design should include both policies' private memories, all failed history
reconstructions in its denominator, and the cost of preparing roots. A sampled
board must never become an actor's observation. Once those interfaces qualify,
compare a frozen policy with and without bounded search against historical bots.
The [actionable research plan](cross-game-actionable-addendum-2026-11-13.md)
explains the regularized policy update and training direction. No next job or
new strength claim is registered here. Automations remain paused; the top-five
goal remains active and unachieved.
