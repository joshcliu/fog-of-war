# Recurrent teacher distillation

The independent 512-game data review passed. Both registered 32-epoch fits launched on Sketch5 at 02:28 UTC, one RTX 6000 Ada and four pinned logical CPUs per seed. The deployed Python 3.10 environment required replacing `hashlib.file_digest` in the fit path with the repository’s streaming SHA-256 function before registration. [Registered protocol](../benchmarks/plans/sketch5-private-teacher-fit-2026-11-14-v1.json) · [Compatibility check](../results/private-teacher-fit-python310-2026-11-14.json)

## Completed result

The November 14 fit finished, and the independent replay audit passed all 1,566 source and data pins. Both seeds missed the 60% requirement for the teacher’s move to appear in their top three after ply 24. Held-out probabilities, private legal actions and latency passed every other requirement. Validation selected seed 2111310002, epoch 30, before test access. [Independent model audit](../results/local-private-teacher-fit-review-2026-11-14-v1/review.json)

| Seed | Held-out move log loss | Post-opening top three | CPU p99 |
| --- | ---: | ---: | ---: |
| 2111310001 | 2.375 | 47.60% | 1.50 ms |
| 2111310002 | 2.365 | 47.10% | 1.61 ms |

The held-out set contains 4,549 eligible moves, including 3,244 after the opening. Uniform legal move log loss was 3.317. Zero student strength games were admitted. The following sections describe the design and earlier collection snapshots.

The cross-game research points toward a coherent private policy, belief model
and policy-matched rollout value. Our immediate missing component is a capable
policy that can act without waiting for a nonempty enumerated belief. A GRU can
retain information from past private observations and own actions; this does
not make its memory an exact belief or guarantee sound uncertainty estimates.
The frozen search bot supplies initialization targets. Copying it alone is not
a mechanism for exceeding its strength.

## Prepared implementation

- `benchmarks/private_teacher/fit.py`: existing 23-plane private-event CNN,
  128-unit GRU, cross-entropy on final eligible teacher actions. Entire private
  sequences are replayed. Emergency moves still update memory. No hidden board,
  opponent action or eventual outcome enters the policy's input.
- `fit_study.py`: two independent GPU fits, 32 epochs, four private streams per
  batch, AdamW learning rate .0003 and weight decay .0001. Each model's checkpoint
  minimizes validation NLL; the candidate seed is also selected by validation.
  Both selections are saved before either held-out test is opened.
- `heldout.py`: replay each held-out private stream through CPU deployment,
  compare against batched training inference, measure prediction and cumulative
  per-decision observation/inference cost. It reads no referee positions.
- `register_fit.py`: refuses registration until the completed collection and
  independent review pass. It seals source/data hashes, resources and seeds.
  New remote helpers retain source ownership and aggregate resource cleanup.

The proposed offline requirements are the same for both seeds: NLL at most
80% of uniform-legal NLL, at least 500 post-opening targets, post-opening top-three
accuracy at least 60%, CPU p99 at most .1 seconds, maximum at most .5 seconds,
and exact legal masks with sequential/training probability parity. “Post-opening”
means ply 24 onward here; collection's separate late-data count starts at ply 40.
These are admission criteria for a game study, not a strength estimate.

Each fit uses one GPU with a 24-GiB allocation ceiling and four pinned logical
CPUs, with one Torch CPU thread. Two fits run concurrently. The plan allows
5,400 seconds per fit and a 7,200-second study watchdog. GPU indices and CPU
lanes are frozen from actual availability when registration becomes possible.
All 32 epochs and failed results remain available; there is no retry or extension
based on held-out performance.

The value head is initialized from terminal teacher-game outcomes with loss
weight .25. Censored games have no value target. This head is **not qualified
for student rollouts**. After a usable student exists, continuation values must
be collected under the policy that actually plays the simulated continuations.

Deployment samples the learned softmax, without the old proposal model's 10%
uniform-action mixture. There is no tactical guard or search override in this
initial policy. Qualifying imitation, serialization and latency still does not
establish competence in a game: mistakes change the future observations, unlike
teacher-forced replay. Fresh games against the teacher and simple opponents are
the next separately registered check, followed by population training or bounded
search only if the evidence supports those roles.

## Checks completed while collection runs

The first 68 closed teaching games passed an independent referee/private-RPC
audit: 4,306 eligible labels, including 2,218 at ply 40 or later. This partial
audit does not satisfy the complete 512-game data gate.

Local deployment contracts passed model serialization, incremental versus
batched probabilities, eligibility-label isolation and gate boundary checks.
They used only a mocked private fixture and an untrained network: no real
training/test family was consumed and no model was fitted. Earlier contracts
also passed future-observation invariance and finite-gradient checks.

Evidence:

- `results/local-private-teacher-partial-review-2026-11-14-v1/review.json`
- `results/local-private-teacher-fit-contracts-2026-11-14-v1/contracts.json`
- `results/local-private-teacher-deployment-contracts-2026-11-14-v1/contracts.json`

No current submission, default, arena bot or frozen collection source was changed.

## A concrete limitation visible in the teaching games

The later fetched snapshot has 138 closed games, including 98 self-play games
(median 86 plies), 20 capture-baseline games and 20 uniform-baseline games.
It contains 8,915 eligible labels, 4,573 late labels and 51 emergency decisions;
these are partial collection counts, not the completed independent audit.

In `game-0016`, Black searches at plies 21 and 23 with 298 and 9,942 current
boards, respectively. At ply 25 it has about 173 seconds on its clock but spends
3.71 seconds on belief work, publishes no current endpoint, performs zero search
iterations and chooses emergency `a7a5`. At ply 27 it searches again with 47
boards. This is an interrupted availability failure, not evidence that its
compatible set was proved empty forever. The game ends at ply 110; the log alone
does not establish that the emergency choice caused that loss.

That action is excluded from imitation targets but remains in recurrent history.
This also limits what the teacher can teach: withholding a weak emergency label
does not supply a strong replacement label. A distilled policy's behavior at
such histories requires closed-loop evaluation and eventually policy-matched
continuations or on-policy improvement. It cannot be inferred from held-out
agreement on the teacher's successful search turns.

## Training-only availability audit

A later snapshot contains 206 closed training games and 354 teacher-player
streams, with 14,094 teacher decisions. There are 90 emergencies in 23 episodes
across 22 streams. Nine episodes are followed by another search decision; seven
episodes last only one decision, and the longest lasts 17. These are completed
game counts, subject to arrival bias; validation and test families were excluded.

All 90 emergencies have zero current worlds. Enumeration is complete for 41,
while 49 have unfinished enumeration. The smallest clock after an emergency is
118.19 seconds. A complete enumeration here means completion over the retained
pool, not over every history consistent with the real game.

In independently audited game 0179, Black goes from 38 retained worlds at ply 55
to zero at ply 57. It then makes 17 emergency decisions through ply 89. Its clock
grows from 168 to 200 seconds, with no search iterations and no new transitions
in the sampled trace endpoints. The exhausted pool follows prior truncation;
the audit does not identify exactly when the actual hidden trajectory was lost.
Its emergency moves include repeated `a2a1`/`a1a2` and `a6b5`/`b5a6` movements.
This is a concrete persistent failure of the search fallback, distinct from the
single-turn availability failure in game 0016.

The architectural implication is to qualify a policy that can play throughout
the game and let compatible-history search improve it when available. It is not
evidence that the pending distilled model already repairs the problem. Because
emergency actions are excluded as labels, this study does not directly teach
their replacements. Closed-loop games and subsequent policy-matched training
remain necessary.

Evidence:

- `results/private-teacher-training-diagnostics-2026-11-14-v1/analysis.json`
- `results/local-private-teacher-episode-review-2026-11-14-v1/review.json`

The separate model auditor is prepared at `benchmarks/private_teacher/fit_review.py`.
It verifies every checkpoint hash, validation-only selection, whole-game split,
all held-out sequential probabilities, and CPU quantiles from raw measurements.
Mock-fixture checks reject altered labels, probabilities, eligibility and missing
decisions. No model was trained or tested on real held-out games by those checks.
