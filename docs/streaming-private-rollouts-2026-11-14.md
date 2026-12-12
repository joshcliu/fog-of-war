# Authentic private rollouts: streaming histories are insufficient

Completed November 14, 2026, 01:08 UTC; independently audited 01:10 UTC.
**The diagnostic gate failed. No playing bot, learned model or submission changed.**

The previous synthetic rollout experiment established mechanics and estimator
accuracy for explicit small distributions. This experiment connects that engine
to authentic archived private transcripts. Its bounded hypothesis was that keeping
compatible histories between turns would make rollout inputs substantially more
available than reconstructing each query from the initial position.

## Implementation and controls

`research/streaming_private_belief.py` extends the existing native history sampler
with append-only private observations and recorded own actions. It retains
particles, weights, random state and unfinished enumeration between decisions.
It never revives an exhausted population or publishes a stale endpoint. Both
controls condition on all received prefixes being live and use the same uniform
legal-hidden-action prior, particle count and random seed. Their fully completed
states must agree exactly; no learned proposal or new opponent model is involved.

An adapter prepares the two private contexts from certified histories without
replaying every path from move one before each rollout. Full independent replay
still audits every published path. Preparation is included in the search allowance.
The analytic six-ply continuation and zero live-cutoff reward remain diagnostic
choices, not a whole-game value or a qualified playing policy. Its continuation
behavior differs explicitly from the uniform past-action prior; this is not a
claim that a learned belief/policy/value system is already coherent.

Protocol: `benchmarks/plans/sketch5-streaming-rollouts-2026-11-14-v1.json`.
Output: `results/sketch5-streaming-rollouts-2026-11-14-v1`.

Twenty-four fresh game families were selected from the audited both-top-20 cache,
excluding earlier history/policy families. Selection used a saved seed, family
grouping, a minimum length of 50 plies and a matchup cap, never outcomes or search
performance. Twelve streams used each color. These are selected long-game
diagnostics, not a representative arena win-rate sample.

At every own decision through ply 48/49, the streaming arm received one second to
maintain 128 histories. At ply 8/9, 24/25, 48/49, a cold control received one second
to reconstruct the same prefix. Available beliefs then received one second,
including preparation, for up to 128 balanced four-action rollout rounds.
Streaming therefore pays maintenance cost on earlier turns; this is equal
marginal query budget, not equal cumulative compute. All earlier costs are saved.

## Results

| Position stratum | Streaming complete | Cold complete | Streaming contains actual placement | Streaming reaches 32 rollout rounds |
| --- | ---: | ---: | ---: | ---: |
| Ply 8/9 | 22/24 | 22/24 | 8/24 | 22/24 |
| Ply 24/25 | 12/24 | 0/24 | 1/24 | 9/24 |
| Ply 48/49 | 2/24 | 0/24 | 0/24 | 2/24 |
| Total | 36/72 | 22/72 | 9/72 | 33/72 |

Streaming had 36 exhausted queries and no unfinished query. Cold reconstruction
had 6 exhausted and 44 unfinished queries. The extra 14 completions passed its criterion,
and 33/36 available streaming beliefs reached 32 rounds, passing the 90% criterion.
Actual-placement coverage did not regress (9 versus 8 queries), but only 2 late
streams survived, below the required 12. The complete gate therefore failed.

An absent exact placement does not by itself prove a bad move: different boards
can support the same useful action. However, nonempty support is not evidence
that major hidden possibilities are represented. A post-seal audit found:

- [as6dcunh](https://www.mit.edu/~6.7980/fow/?tab=arena&game=as6dcunh), White
  at ply 24: 128 histories and 43 distinct endpoints, but zero represented the actual
  black king on g8 or rook on f8. Search completed 36 rounds on that distribution.
- [wklf98cb](https://www.mit.edu/~6.7980/fow/?tab=arena&game=wklf98cb), Black
  at ply 25: 22 distinct endpoints, but none represented the actual white king on g1
  or rook on f1. The analytic search completed 51 rounds.
- [83hrvyjz](https://www.mit.edu/~6.7980/fow/?tab=arena&game=83hrvyjz), White
  at ply 24: the actual hidden bishop on e7 was absent from every sampled world.

These reference-board facts were checked only after outputs were sealed. They
demonstrate missing support in this specified sampler, not a causal explanation
of the archived bots' choices or a diagnosis of the submitted Fogitos policy.
The sampler assumes uniform hidden moves; model mismatch and finite sampling
both matter. The study does not isolate their individual contributions.

## Verification and compute

All mechanics, append-only, interruption, endpoint-adapter and default isolation
checks passed. There were no runtime/provenance/deadline failures. The independent
closed audit checked 74 source/input pins, 560 result artifact hashes, 72 queries and
7,424complete exported histories from the public initial board. It independently
recomputed eligibility of private fields, legal actions, both private streams,
uniform target weights, support coverage and every gate count.

Audit: `results/local-streaming-rollouts-review-2026-11-14-v1/review.json`.
Private/reference examples: `results/streaming-rollouts-support-analysis-20261114-v1.json`.

Sketch5 used 16 pinned CPU workers 32–47, no GPUs, under source/compute locks.
The study took 24.38 seconds; supervisor peak aggregate RSS was 756,944,896 bytes.
Median non-exhausted update time was 0.226 seconds and median root preparation
was 0.075 seconds. These measurements are under this research concurrency;
they do not establish arena hardware equivalence. Supervisor 3110881 was verified
absent at 01:15:50 UTC after clean completion.

The selected package SHA256 remains
`55b47361933f97323906b4242aed4f0ecff2d9b566791ee57a8a77670d2dc62d`.
All results are preserved; no rerun, games, default change or upload follows.

## Architectural consequence

Streaming avoids repeated computation, but it does not reconstruct discarded
support. Continuing to search the surviving histories can make a decision more
precise under an inadequate model. This failure shifts priority toward a capable
private-history base policy that remains usable without completed belief roots,
with search adding measured improvements when its inputs are adequate.

The next design should use coherent strong-policy teaching and continuation
targets, rather than treating public move-proposal networks as ready actors.
The recent proposal models intentionally add 10% uniform mass for likelihood
support; that design choice is not a tested exploration rate for a playing bot.
A fresh policy-training protocol must distinguish those roles, include strong
historical opponents and evaluate actual games. The failed sampler and failed
learned models remain outside the submission. No successor is registered here.
Automations remain paused; the top-five goal is active and unachieved.
