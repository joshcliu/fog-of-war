# Joint-belief model V6: inherit the qualified repository cache

V5 passed all process-tree, private-data, grouping and model-representation
contracts, but failed before data export or fitting. Its package inventory
command tried to access the unavailable home-directory uv cache. The established
remote dispatcher already supplies `UV_CACHE_DIR=ROOT/.cache/uv`; the separate
learning dispatcher omitted this environment setting. Preserve V5's terminal
failure, contracts and complete before/after hashes. No fit, validation prediction
or test prediction exists, so the sealed held-outs remain unused.

The new `scripts/remote_learning_v4.py` supplies that same repository-owned cache
to the qualified-interpreter supervisor. The worker and model study are unchanged.
No home-directory permissions, credentials, dependencies or host configuration
are changed. Before registration, require the registered environment preflight
to compare the actual `uv pip freeze` output byte for byte with the qualified
environment file, using the exact learning interpreter and cache. The preflight
owns source/compute locks, uses no GPU, has a 30-second command timeout and
60-second outer timeout, and fits no model.

Retain the passed exact-interpreter CLI qualification and all data, architectures,
private features, grouping, training, selection, prediction/latency gates,
resource ceilings and interpretation from [V5](belief-value-model-protocol-2026-11-12-v5.md).
The same sealed 479 games still give 140/31/29 training/validation/test groups.
Use fresh declared fit seeds 94510001/94510002, bootstrap 94520001, contract
94530001. Preserve all eight fits and 320 checkpoints; one held-out test pass
after all validation selections. No prediction has informed any repair.

Keep the four-hour/64-GiB aggregate watchdog, per-worker limits, available-device
selection and source ownership. Do not relaunch failed IDs or overwrite evidence.
Stop on integrity, resource or execution errors. No automatic integration,
strength games, default change or arena upload. This remains a recorded-policy
root-value diagnostic, not evidence of stronger play or counterfactual values.
