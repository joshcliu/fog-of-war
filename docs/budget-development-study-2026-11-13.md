# Development test of explicit remaining-piece inputs

The six-model study is running on Sketch5 as
`sketch5-budget-development-2026-11-13-v2`. The exact supervisor was verified
live after its Linux environment and CPU gradient contracts passed. No result
or stronger bot is established yet; the existing submission is unchanged.

## Frozen comparison

The complete earlier training pool has 1,204 games in 490 families. A single
hash-based split assigns 954 games / 392 families to fitting and 250 games /
98 families to development evaluation. Every family stays in one partition.
The consumed validation/test sets from previous studies are not opened.
Because the original training pool helped inform this architecture, this is
explicitly a development study, not fresh generalization evidence.

Two fixed paired seeds, 2101131101 and 2101131102, each train three arms:

| Arm | Training and sampling | Explicit budget inputs |
| --- | --- | --- |
| Raw | Original physical observation/unit masks | Disabled |
| Inventory | Stronger historical inventory masks | Disabled |
| Budget | Identical historical inventory masks | Enabled |

All arms start from the same weights for a given seed, with the same additional
projection in their architecture. Controls bypass it. They use the same game
order, Adam learning rate 0.0003, four-game batches, gradient cap 1 and eight
fixed epochs. The final epoch is predetermined. No development scores select
checkpoints, stop training early or change the hyperparameters. All six fits
must finish and be sealed before any development evaluation starts.

The new fit adapter caches the exact private-prefix features as float16 binary
fractions, which round-trip to the original float32 values exactly. This avoids
rebuilding inventory constraints inside every optimization step. It does not
change what information reaches the decoder. Generation still uses the qualified
incremental private-only path, without cached teacher labels.

## Gates and resource use

Both budget seeds must improve post-opening likelihood by at least 5% relative
to their inventory control, with a paired family-bootstrap 95% lower bound above
zero. Overall and occupied-square sampled Brier must be no worse than both
controls. Full private-prefix encoding, 64 proposals and the observation/
inventory audit must have CPU p95 at most 250 ms. Early/late decoder-slice
metrics are diagnostic; they cannot choose a favorable configuration.

The independent reviewer reconstructs likelihoods using uncached private
constraints, checks every saved proposal against official observations and an
independent inventory calculation, reproduces Brier arithmetic, verifies paired
initialization and checks the fixed final-epoch selections. Provenance, worker
or execution errors stop new admissions without retries.

Six one-thread CPU fits run concurrently on disjoint four-logical-CPU allocations.
Each worker has a 16 GiB RSS limit; the parent has a 160 GiB aggregate watchdog
and four-hour wall limit. The initial resource check found all four GPUs holding
about 45 GB of existing allocations. No other processes or system settings were
changed. CPU affinity and actual work are recorded. No games are part of this
study, and no Mac/Linux scores are pooled.

A pass permits designing fresh-family validation/test, followed by separately
gated playing integration. A failure closes this feature hypothesis without
rerolling the split, selecting a favorable seed or relaxing the threshold. There
is no automatic upload, default promotion or new game cohort.

## Qualification and preserved dispatch failure

The local pipeline contract completed in 9.77 seconds on four previously used
training games. It ran three small two-epoch fits, three evaluations and an
independent review. Cached and uncached gradients differed by at most
0.000000254; all checks passed. Tiny-fixture predictive scores are ignored.

The first real-study upload was refused locally because its inherited manifest
included 16 unused local NPZ fixtures outside the upload allowlist. No archive
was uploaded and no remote job or model was started by that attempt. V2 removes
only those unused pins. The actual fixture index points to already-existing,
hash-pinned Sketch5 exports. The scientific data, source, settings and planned
unplayed seeds are unchanged. The V1 protocol and dispatch failure are retained.

Records:

- `benchmarks/plans/local-budget-pipeline-contract-2026-11-13-v1.json`.
- `results/local-budget-pipeline-contract-2026-11-13-v1/result.json`.
- `results/budget-development-dispatch-v1-failure-20261113.json`.
- `benchmarks/plans/sketch5-budget-development-2026-11-13-v2.json`.
- `benchmarks/plans/sketch5-budget-development-2026-11-13-v1-data.json`:
  unchanged frozen split used by V2.
- `scripts/remote_budget_learning_status.py`: exact supervisor status reader.

The study pins 2,534 local source/data artifacts and the remote Python binary.
Do not edit or upload those pinned files while the worker owns the source lock.

## Progress and prepared archive review, 14:08 UTC

The exact supervisor was verified live at14:05:50UTC. All six models have
completed4of8epochs; zero worker failures and no final result. This is actual
training progress, not a prediction or strength claim. The local closed-archive
review is registered as`local-budget-development-review-2026-11-13-v1`. It
checks the original-training family split, fixed final checkpoints, worker
resources, fetched hashes and independent bootstrap/gate arithmetic. A live
study receipt was rejected before archive reads, as required.

Run that review only after the same supervisor exits cleanly, its final receipt
is saved and completed outputs are fetched. Its source is separate from the
live study's frozen inputs. No remote uploads or candidate changes were made.
The submission ZIP was rehashed and remains unchanged.

At14:17UTC all six evaluations completed; the same supervisor entered independent
review with13successful workers and no failures. A read-only check at14:19UTC
verified its exact process again and found the first of six per-model audit
receipts. No final prediction gate or terminal yet. Do not fetch mutable study
outputs, select partial scores or start integration. The separate NumPy budget
scorer qualification passed on old training fixtures and untrained weights;
see`portable-budget-belief-scorer-2026-11-13.md`.
