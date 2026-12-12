# Testing whether generation order damages hidden-piece predictions

**Completed and independently audited:** the study failed its two-seed
development gate. One seed passed, the other failed location/calibration checks.
See [the full results](ordered-belief-development-results-2026-11-13.md).
Historical launch/progress observations below are retained as dated evidence;
the supervisor is now verified absent and the archive review has completed.

The completed saved-draw audit identified a specific mechanism in the failed
inventory model: an earlier generated placement can consume the inventory that
would permit a real piece on a later square. In one explanatory h7 example,
62 of 64 generated prefixes excluded the true pawn. This does not imply that
inventory constraints are wrong; the same constraints improved other examples.
See [the diagnostic](belief-error-decomposition-2026-11-13.md).

This study tests one change: train the same private-history placement decoder in
two square orders and sample an equal mixture. Physical square coordinates,
visibility, private capture facts, piece-count bounds and parameter count stay
fixed. It is a board-placement proposal model, not a certified reconstruction
of the complete observation history. It is not part of the submitted bot.

## Mechanical qualification

The first order-aware constraint prototype failed because Torch does not allow
subtracting a boolean tensor. Its source and traceback remain archived. V2 casts
the occupied/king indicators to integers, with no support or gate change.

V2 passed 96 synthetic boards in four orders, 5,472 exhaustive prefix checks,
1,512 feasible endpoints, 3,072 sampled placements, 480 causal boundary checks
and 48 deadline interruptions. Forward masks and budget features exactly matched
the original implementation. Neither generation order changes the board geometry.

The separate decoder qualification passed 152 decisions from four already-used
training streams, 19,456 independently reconstructed budget rows, 768 generated
placements and 28 interrupted operations. Forward logits, scores and seeded
samples matched the existing model. Sequential/teacher logit error was at most
3.58e-7 and generation/scoring log-probability error at most 5.73e-6. Exhaustive
small-position probabilities summed to one for each direction and their mixture.
The inference sampler never accepts hidden target labels; scoring does.

The small end-to-end pipeline then completed three two-epoch fixture fits and
all evaluations/reviews in 12.24 seconds. Cached training gradients matched
uncached private scoring to 3.28e-7, including both alternating training orders
and mixture evaluation. Those fixtures were already in the original training
pool; these are engineering checks, not predictive-quality evidence.

## Registered development comparison

Protocol: `benchmarks/plans/sketch5-ordered-development-2026-11-13-v2.json`.
Runner: `benchmarks/inventory_learning/ordered_study.py`.
Output: `results/sketch5-ordered-development-2026-11-13-v2`.

V1 did not transfer or start a remote job: its manifest accidentally included 16
unused local NPZ aliases that the uploader excludes. The actual fixtures live
in a separately pinned, server-owned archive. V2 removes only the unused aliases;
all real inputs, candidate code, settings and unconsumed seeds are unchanged.
The initial amendment preparation also used the wrong alias count and a premature
upload found no V2 file. Both client failures are recorded in
`results/ordered-development-dispatch-20261113-v1.json`; neither ran an experiment.

Six models use seeds 2101133101 and 2101133102 across three arms:

| Arm | Masks and decoder order |
| --- | --- |
| Raw | Existing unit-count, king and occupancy constraints; forward; no budget projection |
| Forward | Typed inventory constraints and explicit prefix budgets; forward |
| Mixture | Same typed inventory model; alternate forward/reverse by fixed game/epoch parity |

Each model starts from the same paired initialization and receives 24 epochs,
Adam learning rate 0.0003, four-game batches and gradient cap 1. Each game in the
mixture arm receives 12 forward and 12 reverse epochs. Target counts, game order
and optimizer steps match the controls; no extra training pass buys a hidden
compute advantage. All six final-epoch checkpoints seal before any development
scoring. No checkpoint is selected using partial results.

At inference each of 64 proposals independently draws a fair direction. We use
`logaddexp(forward_log_p, reverse_log_p) - log(2)` for the marginal probability,
not the average log probability and not the most favorable board. A proposal
batch and its density must finish before being returned.

The existing grouped original-training split supplies 954 fit games from 392
families and 250 development games from 98 families. These are consumed
development data, not new generalization evidence. Private inputs precede any
use of referee truth for scoring. Both model seeds must pass:

- At least 2% lower all-hidden-square Brier than Forward, with a positive paired
  family-bootstrap 95% lower bound.
- All-hidden and occupied-square Brier no worse than both Raw and Forward.
- Post-opening joint log loss no worse than Forward.
- Every constrained proposal has a valid private inventory.
- CPU p95 at most 0.5 seconds for complete private-prefix encoding, 64 proposals,
  mixture-density evaluation and independent observation/inventory checks.

Brier is primary here because the hypothesis targets the observed marginal
location error. This does not change the previous failed NLL-primary studies.
The new 0.5-second budget allows the two-direction density evaluation and equals
10% of the release's maximum five-second turn allowance; the earlier 0.25-second
results and gates remain unchanged.

Only the mixture role can advance, and only if both seeds pass. The lower seed
is fixed in advance for a later, separately registered fresh-family test; there
is no selection of whichever seed happens to win. No automatic bot integration,
games, default change or upload follows a development pass.

## Resources and ownership

Sketch5 provides up to eight disjoint four-logical-CPU lanes, one Torch thread
per worker, at most four available GPUs with 12 GiB allocations, 16 GiB worker
RSS limits and a 160 GiB aggregate watchdog. The parent owns compute and source
locks. CPU/GPU cache, gradient and deterministic-repeat checks precede fitting.
A GPU backend is selected only if the qualified fixture predicts at least 20%
lower makespan for all six fits; otherwise six CPU fits run in parallel. Every
arm uses the same backend. Six CPU evaluations follow, then independent review.
All sources remain pinned while a job owns the source lock.

Use `scripts/remote_ordered_learning_status.py --id
sketch5-ordered-development-2026-11-13-v2` to verify the exact supervisor and
process arguments. Do not infer termination from an SSH or observation timeout.
After terminal completion and verified process absence, fetch through
`scripts/remote_compute.py` and audit the closed archive. Preserve any failed
worker or diagnostic; do not reroll its seeds or overwrite its output.

Qualification evidence is under `results/local-ordered-inventory-qualification-2026-11-13-v2`,
`results/local-ordered-belief-qualification-2026-11-13-v1` and
`results/local-ordered-pipeline-contract-2026-11-13-v1`.
The submission ZIP and defaults remain unchanged. The top-five goal is unachieved.

## Verified launch

The exact supervisor 2144533 was live at 16:55:27 UTC. The CPU contract and all
four GPU contracts passed, with no failed attempts. The fixed throughput rule
selected **six parallel CPU fits**: maximum measured median batch times were
0.26382 seconds on CPU and 0.16906 on GPU. Two waves on four GPUs project
0.33812 seconds versus one six-worker CPU wave at 0.26382; this fixture does not
justify the GPU backend for this six-fit cohort.

At 16:55:54 UTC all six exact fit processes were verified live, with distinct
four-logical-CPU affinity sets. Their PIDs are 2146740 through 2146745. The receipt
is `results/ordered-development-live-fit-processes-20261113-v2.json`.
No model has completed an epoch in the last recorded snapshot. This is a
verified launch, not a prediction result or a new playing-strength claim.

## Current status and independent closure review

At 17:04:49 UTC the exact supervisor was still live and every fit had completed
3 of 24 epochs. No failed attempt, terminal result or prediction score was
available. The local receipt is
`results/ordered-development-observation-20261113T170449.json`. No stage was
restarted and no pinned source was modified or uploaded.

The independent archive reviewer is prepared under
`benchmarks/plans/local-ordered-development-review-2026-11-13-v1.json`. Its local
contract passed in 0.077 seconds, rejecting 12 live/unverified/failed closure
cases and eight incorrect advancement cases, and checking independent
bootstrap arithmetic. It opened no model or study data. After a clean terminal
result, exact supervisor absence and one closed fetch, it will check artifact
hashes, grouped splits, fixed checkpoints, matched training work, resources and
confidence intervals. The real archive review has not run.
