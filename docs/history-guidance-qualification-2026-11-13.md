# Frozen history-guidance qualification

**Final result, November 13, 22:32 UTC: completed; both qualification gates
failed.** Independent artifact review passed. No model is integrated, no
playing games launch, and the submission remains unchanged. The initial protocol
description below is retained; the closed results follow it.

Registered and launched November 13, 2026. This document describes the fixed
protocol; consult coordinator `historyGuidanceQualification20261113` and the
versioned status reader for live/terminal state. Results will be recorded below
only after the cohort closes and independent artifact review finishes.

The [development result](history-guidance-results-2026-11-13.md) justified a
new test of the unchanged five arms: uniform control, two learned proposal arms
with uniform target, and two explicitly modeled opponent priors. No model or
sampler changes. This does not turn the earlier failed imitation admission into
a passed policy model, and no playing integration follows automatically.

## Selection and generalization claim

Selection is frozen by
`benchmarks/plans/local-history-holdout-freeze-2026-11-13-v1.json` and audited in
`results/local-history-holdout-freeze-2026-11-13-v1/review.json`. It uses the
already audited public top-20 cache; no additional website request was made.
Both players qualify under that cache's saved leaderboard snapshot.

Both played bot versions must be absent from the entire original Current-model
foundation inventory, including its train, validation and test games. Exact
game/prefix-24 overlap and related 30-minute matchup families are excluded.
The selector ranks families by a preregistered SHA256 seed, takes one game per
family, at most two per versioned matchup, and requires at least 50 plies.
Outcomes, material, reconstruction quality and model scores do not influence
selection. The length criterion deliberately defines a surviving-game cohort;
it is not representative of very short games or early forfeits.

The resulting sample has 20 families and 15 versioned matchups. Both private
perspectives are queried at plies 16, 32 and 48: 120 correlated position queries.
Each family's six queries stay together in analysis and resampling. Some cache
games were used in unrelated earlier studies: the precise claim is held out
from these frozen Current models and this history-guidance pipeline, not that
nobody has ever inspected any selected replay. New versions may share code or
style with older versions; version separation is not wholly new algorithms.

## Resources and gates

[Protocol](../benchmarks/plans/sketch5-history-guidance-qualification-2026-11-13-v1.json).
32 pinned Sketch5 CPU workers, CPUs 32–63, one Torch/BLAS thread each, no GPU.
64GiB aggregate RSS cap, source/compute locks and a one-hour wall watchdog.
Models and the native library remain byte-identical to development. Each arm
has 64 particles, a cold per-query cache, a fixed-work comparison and a separate
three-second comparison in resumable 50ms slices. Model loading is outside the
query clock; private feature reconstruction and inference are inside it.
Only complete current endpoints may be published. All failures are retained.

Both model seeds of a role must satisfy every condition:

1. At least as many complete queries as the uniform control.
2. At least 5% lower mean hidden-square Brier, without worsening occupied- or
   empty-square Brier.
3. Positive lower endpoint of a paired 95% bootstrap interval for absolute
   Brier improvement, resampling 20 whole families 10,000 times.
4. At least 20 of the 40 ply-48 queries complete under the three-second budget.
5. Clean source, probability, private-information, clock and replay checks.

Empty and incomplete outputs receive the same declared uniform seven-category
prediction used in development; no missing case is dropped. This is a metric
convention, not an implemented emergency policy. Outcome truth and the withheld
next observation enter only after all private sampler outputs seal and workers
exit. Fixed-work outcomes, exact endpoint coverage and next-observation support
are diagnostics; they cannot override the equal-clock gate.

Stop for review on integrity/infrastructure errors and preserve the entire
attempt. No test-seed reroll, parameter change or selection of the better model
seed. A failed qualification does not launch playing games. A passed component
still requires a separately qualified private-rollout interface, actual safety
and strength games, and population checks before any release proposal.

## Execution evidence

Job `sketch5-history-guidance-qualification-2026-11-13-v1`, supervisor 2768397.
Exact process reader: `scripts/remote_history_guidance_qualification_status.py`.
The historical global status reader does not recognize this custom supervisor;
never infer termination or restart solely from that reader.

The previous goal turn made progress by implementing and auditing the development
cohort. This turn freezes a disjoint qualification and runs it. The overall
top-five objective remains active and unachieved; the selected playing ZIP and
all defaults remain unchanged.

## Closed results

All 120 position queries and five arms completed their declared comparisons.
The job finished in 282.6 seconds; supervisor 2768397 was verified absent at
22:28:33 UTC. No infrastructure, source, probability, private-information or
elapsed errors occurred. Forty regression fixture combinations passed.
This was reconstruction of archived histories, not a match or a win-rate test.

| Three-second arm | Complete / 120 | Exhausted | Deadline-incomplete | Hidden-square Brier ↓ | Relative improvement | Complete at ply 48 / 40 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Uniform | 56 | 50 | 14 | 0.6795 | — | 0 |
| Proposal seed 1 | 44 | 36 | 40 | 0.6964 | −2.49% | 0 |
| Proposal seed 2 | 41 | 38 | 41 | 0.7116 | −4.72% | 0 |
| Opponent prior seed 1 | 46 | 23 | 51 | 0.6434 | +5.32% | 0 |
| Opponent prior seed 2 | 43 | 27 | 50 | 0.6581 | +3.15% | 0 |

Both roles fail the frozen admission rule. Every candidate completed fewer
queries than control, and none met the late-history requirement. Prior seed 1
alone passed the prediction-size, occupied/empty, and positive-interval checks;
seed 2 did not. We do not select the successful subset of its checks or the
better seed. The family-bootstrap 95% absolute Brier-improvement intervals were
[-0.0412, 0.0094] / [-0.0572, -0.0049] for proposal seeds and
[0.0058, 0.0700] / [-0.0071, 0.0500] for prior seeds.

At ply 16, all 40 prior queries completed versus 39 for control. At ply 32,
only 6/3 prior queries completed inside the budget versus 17 for control.
Prediction improvement is therefore not practical late-game reconstruction.
The maximum wall slice was 89.2ms, within the registered 550ms ceiling; the
problem was not an unbounded individual call.

## Time cost and lost support are distinct

The fixed-work runs all reached a terminal sampler state before the 200,000-work
cap: none were left running. They show what extra wall time can and cannot buy:

| Fixed-work arm | Complete overall / 120 | Complete at ply 48 / 40 | Exhausted at ply 48 | Mean seconds across all queries |
| --- | ---: | ---: | ---: | ---: |
| Uniform | 57 | 1 | 39 | 1.867 |
| Proposal seed 1 | 65 | 6 | 34 | 2.628 |
| Proposal seed 2 | 62 | 4 | 36 | 2.597 |
| Opponent prior seed 1 | 74 | 8 | 32 | 3.065 |
| Opponent prior seed 2 | 75 | 10 | 30 | 3.038 |

Most prior successes at ply 48 required roughly 4–7 seconds for full replay.
But 30–32 of 40 still exhausted even with that longer allowance. Their median
exhaustion depth was ply 32.5–33. Faster inference alone cannot resurrect their
discarded support. Conversely, a better target/proposal is not free: under the
same clock its scoring and history reconstruction displaced useful replay work.
The experiment did not profile those two overhead sources separately.

Three concrete post-seal comparisons:

- `6be5h36l`, Next v4 versus Team 319 v1, White perspective: uniform exhausted
  at ply 44 after several generations with ESS near 64. Both priors reached ply
  48 with 25/26 distinct histories, but required 6.81/6.96 seconds and still did
  not contain the exact true board. Their hidden-square errors were nevertheless
  lower. Neither published a stale partial endpoint under the three-second cap.
- `7p087wn7`, Team 319 v1 versus Crimson Fog v4, White perspective: the uniform
  sampler and prior seed 1 exhausted at ply 40; prior seed 2 survived that
  observation with only 13 parents and exhausted at ply 42. Additional allotted
  time would not help these already-terminal runs without a different proposal
  or a new attempt. This is finite-support loss, not a process crash.
- `sc90x3ag`, Farsight v31 versus Team 319 v1, Black perspective: uniform
  exhausted at ply 45; the priors reached ply 48 in 6.96/7.14 seconds with 8/11
  distinct histories. They matched the private transcript but not the precise
  true board. Again, attractive fixed-work inference did not fit the turn budget.

These samples use referee truth only after sealing. We do not claim the real
opponent selected a move because of its network likelihood or infer a causal
playing improvement from the reconstructed histories.

## Audit and next hypothesis

The original Linux independent auditor checked model probabilities, legal replay
and both hypothetical players' private histories. The separately registered
[closed review](../results/local-history-guidance-qualification-review-2026-11-13-v1/review.json)
passed 1,736 artifact/source hashes, 36,032 structural path replays, independent
endpoint metrics, and family-bootstrap gate arithmetic. It made no new samples,
ran no neural inference on the Mac, and did not choose new parameters. Both the
earlier positive development result and this negative qualification are retained.

The next inference question is **using all available observations to reconsider
earlier hidden moves**, rather than asking a policy predictor what an opponent
was likely to do at that earlier moment. Our current predictor sees only the
hypothetical opponent's prefix; our sampler checks later private evidence only
through incremental compatibility and one-known-own-move lookahead. Paths can
therefore be discarded before a later observation establishes why they mattered.

A candidate could use a proposal conditioned on the already observed transcript,
or replay-valid retrospective resampling. Neither is implemented or registered
by this report. It must define its target/proposal correction, preserve both
private memories, and validate against exact small posteriors before a fresh
equal-clock test. Retaining incremental private feature state may reduce the
separate replay cost, but must not be claimed to solve missing support.

These 20 families are now consumed qualification evidence and cannot become a
fresh holdout after tuning. No unchanged retry or larger-budget reroll is
authorized by the result. The top-five goal remains active; the checkpoint has
not improved in playing strength during this study.
