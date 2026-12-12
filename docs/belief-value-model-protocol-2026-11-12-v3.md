# Joint-belief model V3: qualified IPC data, unchanged hypothesis

Model V2 was never registered, fitted or evaluated: its fresh held-out corpus
failed on missing private records. Preserve all prior failures. This protocol
inherits the four architectures, private input boundaries, grouping, weighting,
training and predictive/latency gates from [V2](belief-value-model-protocol-2026-11-12-v2.md)
and [V1](belief-value-model-protocol-2026-11-12-v1.md), changing only the declared
fresh data cohort and random seeds. No prediction informed this change.

Training/development remains ALL335integrity-audited old corpus V2 parents,
including its five logging-time violations. Their original engineering study
stays failed. New validation/test must come exclusively from all144fresh games
in [IPC holdout V2](belief-value-holdout-protocol-2026-11-12-v2.md), after its
complete independent pass. Exclude the entire failed144game buffered holdout
cohort, all prior smokes, V1 corpus, historical model holdouts and public games.
No missing stream or selected game is substituted.

Before fitting, freeze all479games, both audits and inputs. Union whole nominal
families sharing a full trajectory or first24physical moves across both sources;
cross-split unions move to training. Require80/24/24eligible independent groups.
Preserve instrumentation metadata and actual input clocks; the old synchronous
logger versus new parent-owned persistence is a reported collection difference,
not a model feature. No truth, chosen action or outcome enters model inputs.

Fit the unchanged calibration/history/marginal/joint arms with fresh seeds
94210001/94210002; bootstrap94220001; contract94230001. Forty epochs, fixed
optimizers and batch128; earliest best validation family Brier chooses each
checkpoint. Save all320checkpoint hashes. Evaluate test once after all eight
fits finish. Require both joint seeds>=5%relative Brier improvement over all
three controls, paired95%lower gain>0, no subgroup regression>.02, and CPU
end-to-end p95<=50ms under the inherited protocol. No tuning or seed selection.

The prepared model implementation uses the plan's contract seed and enforces
24GiB model-worker memory admission. The separate versioned learning supervisor
counts children of worker threads for RSS/cleanup and checks that with an actual
Linux contract before fitting. Up to two available GPUs or two CPU lanes, one
Torch thread per worker,32GiB GPU/24GiB worker RSS,64GiB aggregate RSS,1800second
fit and4hour study ceilings remain fixed. No old launcher is modified.

Stop on integrity/resource/nonfinite failures and preserve attempts. A failed
prediction or latency gate is a completed negative result. This remains a
recorded-policy reached-root value diagnostic, not counterfactual leaf values,
minimax strength or an arena-ready bot. Branch/frontier qualification and new
playing tests must follow even a pass. No automatic integration or submission.
