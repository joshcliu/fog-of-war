# Joint-belief model V5: use the qualified interpreter throughout

The V3 model dispatch failed before worker creation. Launcher qualification V2
then passed under the historical CPU virtualenv and the learning virtualenv,
but its `python3` alias was not system Python. Supplementary qualification V3
used `/usr/bin/python3` explicitly and failed to resolve
`benchmarks.belief_value` while importing the new worker. Preserve both results
and their unchanged input hashes. V4 model fitting was never registered or
started. No model or held-out prediction exists for any of these attempts.

The repair is to use the already qualified learning virtualenv for the remote
supervisor as well as its training children. The new
`scripts/remote_learning_v3.py` invokes the absolute `plan['python']` path,
instead of the shell's ambiguous `python3`. Retain exact-file loading in
`scripts/learning/remote_worker_v2.py` and `model_study_v2.py`. System Python is
no longer in this model's execution path. Historical dispatchers are unchanged.

Before registration, require launcher qualification V4 using that exact lexical
learning-venv path. From outside the repository, it must load the client, worker
and model study, survive a forced `scripts` namespace collision, pass the live
thread-child/RSS test, and run the actual new worker CLI with `--help` in a fresh
subprocess. No fitting or data export occurs in this qualification. Retain the
60-second probe and 180-second outer limits, compute/source locks and no GPUs.

Retain the sealed input inventory and all four arms, features, optimizer,
grouped weights, 40 epochs, checkpoint selection, predictive/latency gates,
memory/resource limits and interpretation from
[V4](belief-value-model-protocol-2026-11-12-v4.md). This explicitly replaces its
system-interpreter qualification requirement with qualified-environment
execution and the actual CLI check. All 479 games and the 140/31/29 grouped
split remain unchanged; no data selection or prediction has informed a change.
Declare fresh fit seeds 94410001/94410002, bootstrap 94420001, contract 94430001.
Only one test evaluation follows the eight frozen fits. Preserve all failures.

This is still a reached-root outcome-prediction diagnostic. No automatic game
test, playing-policy change, promotion, arena submission or strength claim.
