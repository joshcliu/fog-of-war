# Action-value fitting execution

This execution implements the learning specification already frozen in
[corpus V2](action-value-corpus-v2-2026-11-12.md). It does not change its models,
features, fitting seeds, targets, splits, hyperparameters or success thresholds.
Register only after the complete V2 collector is terminal without a failure and
its supervisor has exited. Freeze the finished corpus, prerequisites and source
hashes before dispatch. Failed V1 data remains excluded.

The execution first verifies the existing Linux learning interpreter and package
inventory against the frozen public-policy training environment. It then reruns
the synthetic four-fit qualification on Linux: 400 checkpoints, validation-only
selection, sealed test evaluation, independent weight replay and negative access/
selection controls. These fixture weights are not candidates and their outcomes
do not alter the registered learning specification.

Next, independently audit every source and all eight continuations for every
eligible source. Verify raw private inputs, exact controller follow-ups, official
rules/outcomes, capacity-stop receipts, clocks/work budgets, compressed evidence,
all input hashes and family splits. Retain every censored result. Admission needs
the existing minimum family counts and at most 2% censoring overall and per split.
Audit or admission failure launches no real-data fits and changes no seeds.

Only an admitted full corpus runs the four prescribed fits: Calibration and
Representation, each at seeds 99490001 and 99490002, for 100 epochs. Use at most
two available GPUs, one per worker, with unchanged CPU fallback when no suitable
GPU is free. Select each epoch using validation Brier upper bound, breaking ties
by earliest epoch. Seal all four choices before opening held-out outcomes.
Replay saved predictions and selected weights in a separate independent review.
Both model seeds must satisfy every predictive and CPU-latency gate from corpus
V2. A failed seed or gate is retained; no retries or replacement fits.

The parent owns source/compute locks and disjoint CPU lanes. Up to 64 lanes may
audit independent parents; fitting uses at most two. Each worker is limited to
8 GiB RSS; the supervisor watches 160 GiB aggregate RSS and a four-hour wall
limit. Per-parent audits have 600 seconds; individual fits and final evaluation/
review have 1,800 seconds each. CPU inference timing includes feature encoding
and the frozen encoder. No game engines run during this execution.

An offline success permits designing a separate playing qualification with
fresh safety and strength games. It does not promote a bot, establish top-five
strength, change a default or authorize an arena upload. Keep collection,
synthetic tests, predictive evidence and playing strength distinct.

Prepared entry points (not a registered or launched job until a complete corpus
has been frozen): `benchmarks/action_value/learning_study_v2.py`,
`scripts/remote_action_value_learning.py`,
`scripts/remote_action_value_learning_status.py`.

After verified successful collection and supervisor exit, the read-only
`scripts/remote_action_value_freeze.py` creates a local receipt of every closed
remote artifact while holding shared source/compute locks. It refuses a live
supervisor and leaves no receipt on that refusal. Then
`benchmarks/action_value/register_learning.py` checks the receipt and creates the
unique `sketch5-action-value-learning-2026-11-12-v1` plan. Only then upload the
plan's pinned sources with `scripts/remote_compute.py upload --upload-plan ...`
and dispatch with the prepared learning entry point. Do not overwrite an existing
receipt, plan or job, or upload while the collector still owns the source lock.

Local launch checks passed seven invalid-receipt controls (live, failed, partial,
unlocked, missing collection, changed inputs and wrong protocol), plus imports
with an unrelated `scripts` package shadowing the repository namespace. Evidence:
`results/action-value-launch-contracts-2026-11-12-v1.json` and
`results/action-value-launch-imports-2026-11-12-v1.json`. No remote fitting
execution is registered or launched by those checks.

## Separate CPU deployment preparation

`benchmarks/action_value/cpu_inference.py` implements the same two model arms
with NumPy only, without Torch or referee access. It scores two supplied private
action candidates and does not select a move or modify a playing bot. The frozen
encoder's unused policy head is omitted from conversion; the forward function
still uses exactly the trained action-value weights and encodings.

The local synthetic qualification at
`results/local-action-value-cpu-2026-11-12-v2/result.json` passed four existing
synthetic checkpoints on 256 encoder fixtures covering both colors, castling and
all promotions. Maximum absolute probability discrepancy from Torch was
3.28e-7. It checked candidate-order equivariance, unused-memory independence,
malformed input/weight rejection, finite output, and import in a clean process
without Torch. Feature encoding plus inference took 0.244–0.245 ms p95 for the
Representation arm on this Mac; sequential batches of 32 took 7.57–7.66 ms.
These timings exclude observation-history maintenance and the game search.

The original matrix-multiplication version passed numerical parity but emitted
Mac NumPy arithmetic warnings. Its source and warning report remain in
`results/local-action-value-cpu-2026-11-12-v1`. The replacement uses direct NumPy
contractions, with RuntimeWarnings fatal; its captured stderr is empty. The
converted weights are identical across these engineering versions.

No fresh corpus, real-data fit, Linux inference qualification, playing
integration or strength result follows. This code is local and unpinned by the
live collector, and is not part of its or the prepared fitter's execution. If
the registered learner passes, qualify conversion of the actual selected weights
and CPU cost on Linux before a separately registered playing experiment.

## Private streaming inputs and deployment limits

The separate, unintegrated `private_inputs.py` builds the registered two-action
query from private observations, emitted own moves and current search summaries.
It accepts no referee board, opponent move, result, replay ID or seed. The
qualification in `results/local-action-value-private-inputs-2026-11-12-v1/result.json`
matches the existing offline extractor exactly on all 11 consumed development
parents, covering both colors and plies 16–56. It rejects 66 invalid or consumed
queries, isolates returned data from stream mutation, and records an emitted
alternative rather than the previous proposal. No bot or fresh corpus was used.

The model's clock input remains the collection's nominal 180 seconds. The frozen
public encoder does consume that channel; silently substituting the live clock
would introduce an untested feature change. Actual game budgeting must still use
the actual clock, with observation encoding and inference charged to the turn.

A future integration must explicitly address two other differences. The target
intervenes on one action and then returns to the frozen continuation controller;
reranking repeatedly is a new policy requiring full-game validation. Also,
`Controller.play` currently publishes `self.decision`, assigns `self.own`, and
applies its final king guard before returning. Replacing only its return value
would leave stale own-action bookkeeping and could undo that guard. The input
builder and NumPy scorer intentionally publish no decision or controller state.
Do not treat these interface checks as qualification of a playing controller.
