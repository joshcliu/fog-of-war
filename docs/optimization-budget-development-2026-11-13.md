# Does the simple belief decoder need more optimization?

The spatial attention study failed: both seeds worsened post-opening log loss
against the budget-only control. The recorded training losses for that simpler
control were still declining at epoch eight. The next bounded hypothesis is
that the fixed optimization budget limits this model. This does not assume
that longer training helps, or permit choosing whichever checkpoint looks best.

## Registered comparison

Protocol: `benchmarks/plans/sketch5-optimization-development-2026-11-13-v1.json`.
Runner: `benchmarks/inventory_learning/optimization_study.py`.
Job/output: `sketch5-optimization-development-2026-11-13-v1`.

Four models train from scratch: raw and budget-conditioned decoders, each with
fresh paired seeds 2101132001 and 2101132002. Spatial attention is explicitly
disabled in every arm. The architecture retains the unused parameters so it
matches the previous study's controls; they receive no gradients. Learning rate
0.0003, batch size four games, Adam, and gradient clipping at 1.0 are unchanged.

Every model runs 24 epochs. Its exact epoch-eight and epoch-24 checkpoints are
declared in advance and both are sealed after all four fits finish. Then all
eight snapshots are evaluated. The short and long versions are prefixes of the
same optimizer trajectory, not separately initialized models. There is no early
stopping, best-checkpoint selection, imported trained weights, or extra epoch
chosen after seeing scores.

The unchanged original-training split has 954 fit games / 392 families and
250 development games / 98 families. This is development-only evidence; the
earlier held-out files are not inputs. A pass would still need fresh-family
validation and separately qualified trained inference/search integration.

Both budget-model seeds must satisfy all of these unchanged kinds of criteria:

- At least 5% lower post-opening NLL at epoch 24 than epoch eight, with the
  paired family-bootstrap 95% gain interval entirely above zero.
- No worse overall or occupied-square Brier than budget-eight, raw-eight, and
  raw-24. The equally long-trained raw reference prevents a weak short baseline
  from making the treatment appear sufficient.
- All constrained draws inventory-valid, with CPU p95 at most 250 ms for full
  private-prefix encoding, 64 draws, and the independent audit.

Sampling seed base is 2101200000. Bootstrap uses 10,000 draws and seed
2101132021. Raw eight-to-24 improvement and early/late generation slices are
diagnostics only. Failure closes the cohort; no rerolls or weakened thresholds.

## Qualification and compute

The local pipeline contract passed in 12.86 seconds using four already-used
training fixtures. Two independent short fits exactly matched both earlier
epochs of the longer fixture fits, including every weight. All four snapshot
evaluations and their independent likelihood/draw review passed. Three invalid
snapshot declarations were rejected. All 146 input hashes were unchanged.
The fixture used two versus four epochs; its predictive scores are not evidence
for the real hypothesis. Receipt:
`results/local-optimization-pipeline-contract-2026-11-13-v1/result.json`.

Sketch5 owns source/compute locks, up to eight disjoint four-logical-CPU lanes,
16 GiB RSS per worker, 160 GiB aggregate, and a four-hour wall limit. Up to four
available GPUs can fit one model each, with a 12 GiB allocation cap, after the
existing CPU/GPU arithmetic and determinism contracts pass. Backend selection
uses the registered fixture throughput rule: at least 20% projected makespan
improvement over four parallel CPU fits. All fits use the same backend. All
eight evaluations and the independent reviewer use CPUs.

The preserved device contract also checks the unused spatial arm, but only raw
and budget timing measurements enter this study's backend rule. GPU failure
does not silently reroll the same fits on CPU. No other user's processes or
system configuration are changed.

## Dispatch and closure

The source-locked upload verified 153 files / 833,434 bytes. Exact supervisor
2033238 was verified live at 15:30:14 UTC; the CPU contract passed and GPU
qualification was underway. No failure was reported. Frozen inputs comprise
2,562 local hashes plus the remote Python interpreter hash.

Use `scripts/remote_optimization_learning_status.py` for exact process identity.
Do not duplicate stages, modify/upload frozen inputs, or fetch mutable outputs
as completed evidence. After a completed terminal receipt, exit zero, and
verified supervisor absence, save
`results/optimization-development-final-status-20261113-v1.json`, fetch once
through `scripts/remote_compute.py`, and run the registered independent review
`benchmarks/plans/local-optimization-development-review-2026-11-13-v1.json`.
That review reconstructs split, snapshot choices, backend/resource decisions,
artifact identities, scores, bootstrap intervals, and gates.

No game, default change, submission change, arena upload, or automation change
follows automatically. The selected release and every failed study are preserved.

## Verified training state, 15:31 UTC

Exact supervisor 2033238 remained live at 15:31:49 UTC. CPU and all four GPU
contracts passed, with zero failures. The declared backend rule selected four
parallel CUDA fits on the four previously idle RTX 6000 Ada GPUs. The worst
raw/budget median fixture batch was 0.24668 seconds on CPU and 0.16303 seconds
on GPU, approximately 34% lower. This is a fixture projection, not observed
whole-training speedup or arena equivalence. All four fit directories exist;
no completed epoch or development score was recorded at this observation.
Receipt: `results/optimization-development-training-status-20261113-v1.json`.

The provisional 45–60 minute end-to-end estimate uses the prior same-data fit,
evaluation and independent-review durations plus this fixture ratio. Replace
it with observed epoch timing when available. No checkpoint is selected from
partial training progress.

A second observation at 15:34:05 UTC verified the four actual fit processes
(2035817–2035820), each owning a separate GPU context. Their GPU memory use
was 1,582–1,804 MiB and resident host memory approximately 2.4 million KiB each,
below the declared limits. This establishes live execution rather than merely
queued output directories. The receipt is
`results/optimization-development-live-gpu-processes-20261113-v1.json`.

## Completed result, 16:17 UTC

The study completed all18workers in43.62minutes, with clean provenance and
independent archive review. Longer training improved log loss10.26%/11.14%,
but the second seed still failed all-hidden Brier against its equally trained
raw control. The required two-seed gate failed. No model selection, integration,
games or rerolls. See [the complete results](optimization-budget-development-results-2026-11-13.md).
