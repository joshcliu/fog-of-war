# Joint-belief model V7: equivalent pooling with deterministic CUDA gradients

The repository-cache preflight passed byte-for-byte dependency verification.
Model V6 was prepared but never registered or fitted. Pre-registration review
identified another execution defect: PyTorch 2.9 documents that CUDA backward
through AdaptiveAvgPool2d raises with deterministic algorithms enabled.
[Official documentation](https://docs.pytorch.org/docs/2.9/generated/torch.use_deterministic_algorithms.html).
All prior failed model launches remain preserved; none produced fitted weights
or held-out predictions.

For this fixed 8x8 input, replace adaptive pooling to4x4 with AvgPool2d(2).
Both compute the same sixteen nonoverlapping2x2 means per channel. There are no
new parameters, features, pooling regions or architecture choices. Preserve the
old model, fit and study modules; use `model_v2.py`, `fit_v2.py` and
`model_study_v3.py` for this implementation repair. The separate supervisor V3
allows this runner and its explicit GPU qualification, and honors the smaller
registered wall limit. Dispatch through `remote_learning_v5.py`, retaining the
qualified interpreter, exact-file imports and repository-owned uv cache.

Before model registration, require a synthetic GPU qualification on Sketch5.
Confirm the original adaptive-pooling deterministic-backward error. All four
arms must have equivalent CPU outputs (rtol1e-6,atol1e-7), CPU parameter gradients
(rtol1e-5,atol1e-7), and CPU/CUDA outputs and gradients (rtol1e-4,atol1e-5) with
identical weights and inputs. Include a256world sample and an empty sample,
and require finite gradients and all existing representation contracts. No game
labels, fitting or parameter updates are used. A failed test stops registration.
One currently unused GPU, at most8%of its memory, four assigned logical CPUs,
one Torch thread,120second child timeout and300second supervisor limit. Retain
source/compute ownership and the64GiB aggregate watchdog; do not alter other jobs.

Retain all data, grouping, training, selection, predictive/latency gates and
interpretation from [V6](belief-value-model-protocol-2026-11-12-v6.md). Keep the
same sealed479games and140/31/29 groups. Fresh declared fit seeds94610001/94610002,
bootstrap94620001 and contract94630001. Two available GPUs or two CPU lanes,
32GiB GPU/24GiB worker RSS,64GiB aggregate,1800seconds per fit and4hours per study.
Save320checkpoints and evaluate test once after all eight validation selections.
No prediction has informed these repairs. No automatic integration, games,
default change, arena upload or strength claim follows even a passing diagnostic.
