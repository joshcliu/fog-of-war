# Paired-advantage fitting execution

This is prepared execution machinery for the frozen
[paired-advantage design](paired-advantage-design-2026-11-12.md), not a second
collection or a launched fitting job. Register only after the existing corpus
finishes successfully, its supervisor exits, and a lock-held inventory freezes
every closed artifact. No fitting or test-based decisions use partial outcomes.

The separate freeze tool is `scripts/remote_paired_advantage_freeze.py`;
registration is `benchmarks/paired_advantage/register_learning.py`. Upload the
new fitting plan's exact pins through `scripts/remote_compute.py` only when no
job owns the source lock, then dispatch using
`scripts/remote_paired_advantage_learning.py`. The versioned status reader is
`scripts/remote_paired_advantage_learning_status.py`.

The runner verifies the existing Linux learning environment and repeats the
synthetic full-fit qualification before auditing all 256 fresh source records
and every collected continuation under the producing interpreter. The strict
auditor differs from the qualified prior auditor only in replacing four with
the registered repeat count. Corpus inventory validates every worker and source
pin, including excluded and ineligible parents. Independent export reconstructs
old-family/query exclusions without calling the collection partition algorithm.
Any integrity failure stops before real-data fits, without dropping records or
rerunning games.

Training rows remain exactly the prior 454 parents/452 families. Fresh validation
and test use the sealed eligible nonexcluded families and all 16 repeats. Only
fresh metadata IDs receive an offset of 768 to avoid collisions with unchanged
old training IDs; these IDs are never model features. Family labels, features,
actions, outcomes and equal-family weights are unaffected. Excluded outcomes
remain separately archived and never enter fitting, epoch selection or scoring.
Censor admission checks overall fresh collection and each modeling split.

All four fits retain the design's architecture, teacher, seeds, 100 epochs,
optimizer and selection rules. No test data is opened by a fit. The evaluation
step seals all four validation-selected checkpoints before scoring test, then
an independent reviewer recomputes every validation metric/selection, test
choice, conservative interval and gate and replays each selected model's saved
weights. Preserve all four fits even if every gate fails.

Local engineering qualification in
`results/local-paired-fitting-2026-11-12-v1` passed 400 synthetic checkpoints,
all four selected-weight replays and a corrupted-selection rejection, with
audit-hook enforcement of no test access during training. Validation/test
fixtures use 16 repeats, training uses four, and censored synthetic outcomes
exercise interval handling. These models use synthetic labels and establish
neither useful prediction nor playing strength. The same workflow is rechecked
on Linux before real-data admission.

The parent retains compute/source ownership, up to 64 disjoint CPU audit lanes,
8 GiB per worker, 160 GiB aggregate RSS and a four-hour wall limit. At most two
free GPUs fit in parallel; the frozen CPU fallback is allowed if none is free.
No engine games run in this fitting execution. Offline gates remain the design's
gates for both seeds; success permits a separate playing qualification only.
No automatic strength matches, default changes or arena uploads follow.

An additional local full-export qualification is recorded in
`results/local-paired-export-2026-11-12-v2/result.json`. It exercised 256 synthetic
source records and the unchanged 454-row training shape: all outcomes and eight
excluded parents remained preserved, metadata IDs remained disjoint, excessive
censoring blocked training, and five integrity violations were rejected. V1
failed in fixture setup because eight excluded parents included two shared
prefix pairs, giving six families; its source and failure receipt are preserved.
V2 corrected that fixture assertion only. No production export, collector or
fitting code changed, and no fresh outcome was read.
