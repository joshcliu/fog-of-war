# Joint-belief model V4: repair the pre-training launcher

The V3 dispatch failed while importing `scripts.remote_worker`, before its
argument parser, worker creation, source lock, data export or model fitting.
The remote status inventory confirms no V3 job was created. Preserve the V3
plan, sealed input inventory and dispatch error under
`results/belief-value-model-dispatch-2026-11-12-v3-failure.json`.
No validation prediction, test prediction or fitted weight exists for V3.

Use exact repository file imports in a separately versioned launcher and study
runner. Do not depend on resolution of the generic `scripts` package name.
Before model registration/dispatch, run the registered launcher qualification
on Sketch5 under the compute/source locks, from outside the repository. Both
system Python and the qualified learning virtualenv must load the new worker,
client and model study, survive a deliberately shadowed `scripts` package, and
pass the live thread-created child/RSS contract. Use at most the four assigned
logical CPUs, no GPU, 60 seconds per probe and a 180-second outer timeout.
Preserve all failures; do not fit until every qualification passes.

Retain the already sealed V3 input inventory without regenerating or selecting
any game: all 335 development games and all 144 independently audited fresh IPC
held-outs. The exact outcome-blind grouping gives 140 training, 31 validation
and 29 test groups. These hold-outs remain unused by any model. Reusing them
here repairs an import failure; it does not tune on validation/test results.
Keep both historical failed collection gates failed and public data separate.

Retain [V3's](belief-value-model-protocol-2026-11-12-v3.md) four architectures,
private features, hierarchical weights, 40-epoch training, optimizer settings,
checkpoint selection, predictive and latency gates and independent reviews.
Declare fresh fit seeds 94310001/94310002, bootstrap 94320001 and contract
94330001 before any fit. Keep all 320 checkpoint hashes and perform the single
test evaluation only after all eight validation-selected checkpoints are saved.

Resource limits remain two available GPUs or two CPU lanes, one Torch thread per
worker, 32 GiB GPU memory and 24 GiB worker RSS, 64 GiB aggregate RSS, 1800 seconds
per fit and four hours for the study. Exact-file loading changes no watchdog,
source/compute ownership, input/model feature or playing policy. Dispatch with
`scripts/remote_learning_v2.py`; the study is `model_study_v2.py`.
Stop on integrity, allocation, nonfinite or execution failure. A prediction or
latency gate failure is a completed negative result. No automatic game tests,
integration, default promotion or arena submission follows even a pass.

This remains a recorded-policy reached-root outcome diagnostic. It does not
qualify counterfactual leaf values or establish better tournament play.
