# Action-conditioned private continuation learning

## Hypothesis and role

The stateful pilot found missed multi-move opportunities with healthy belief,
but no aggregate advantage for its original-versus-alternative rule. Test whether
private action representations predict continuation outcomes better than search
scores and simple action descriptors. A successful predictor could later rerank
two already searched legal moves. This is a new learned action-value role, not
an admission of the earlier public imitation model, which failed its own gate.

The collection uses the qualified unchanged stateful actors. No new playing
policy, public downloads, arena upload or default change is part of this study.
The twelve stateful-pilot episodes are consumed development data and excluded
from fitting and evaluation. Their private exports test feature contracts only.

## Fresh sources, selection and splits

Preregister 768 independent source self-play episodes. Target plies cycle through
24/25/32/33/40/41/48/49/56/57/64/65, with both colors balanced. Source seeds are
98310001+10i and 98310002+10i. Planned splits are indices 0–511 training,
512–639 validation, and 640–767 test. All eligibility decisions precede rollouts.

Use the pilot's eligibility: a searched move, a distinct scored legal alternative,
and two nonempty private beliefs at the target. Preserve terminal-before-target
and unavailable episodes; no replacements or extended windows. The original
move is compared with the highest solved-policy-probability alternative, then
historical value and lexical UCI for ties. Referee truth is never an input to
eligibility, action proposals, model features or search.

Group identical first-24-ply source trajectories into one family, before opening
any continuation outcomes. If intended splits conflict within a family, move the
entire family to training. All branches and future repeats of a source stay in
that family. Require at least 192 eligible training families, 48 validation and
48 test; otherwise stop without replacement or fitting. Retain all eligible
sources, not only those with favorable predictions or outcomes.

## Continuations and provenance

Each eligible source produces two actions times four paired future seeds,
at most 6,144 continuations. Seeds are 98350000+100i+10j (j=0..3), with side
offset 0/1. Both players restore their private checkpoints and completed UCI
query histories. Only the pending action and future Python search RNG are
intervened on, exactly as in the qualified pilot. Native belief RNG is retained.
All original/copy qualification comparisons must match; require at least six
total checked follow-up decisions. No retry or reroll after a failure.

Use 128 search iterations, 20-second diagnostic allowance, complete off-clock
private updates in 4,096-item chunks, unchanged book/emergency/king-guard behavior,
and equal bypass of optional material/catastrophe guards. These are diagnostic
continuation policies, not arena-clock behavior. Simulate official terminal
conditions or absolute ply 256. A cap is censored, never a draw or loss.
Execution, provenance or integrity failure stops new admission and fails the
collection while preserving all completed and in-flight evidence.

The collection does not fit models automatically. Full independent audits of
private RPC, rules, terminal results, grouping, feature privacy, checkpoint parity
and compression must pass first. Fitting also requires at most 2% censoring both
overall and in each split. Every censored outcome remains an interval [0,1]; it
is never replaced by a result or silently dropped from the dataset.

## Frozen model inputs and comparison

Both model arms share 32 private scalar/action features: the existing 20
canonical legal-action descriptors plus action value, solved probability,
square root of that probability, root value, maximum solved probability,
normalized entropy, log belief size, ply/256, root count/32, completeness,
truncation flag, and action-value minus root-value. Historical search readouts
are features, not asserted win probabilities. No action-index or indicator of
the original choice is supplied.

The Calibration arm is one shared linear logit for either action. Representation
adds a residual 100→32 ReLU→1 network. Its 100 inputs combine those 32 numbers
with 68 frozen public-policy representation features: 32 global features,
16 origin-square features, 16 destination-square features and four promotion
features. Use Current seed 95110001, epoch 36, chosen previously by validation,
SHA256 `9f8d82607d6be464f19a183c181adc70f5c3282a5aa1a501e61ed625c59f763b`.
Its entire encoder remains frozen. This reuse does not reverse the failed
imitation or exploration-prior strength results.

Inputs come from the mover's private observation stream and recorded own moves.
Private legal actions must match the recorded controller. The canonical Current
encoding uses known pieces, visibility, own castling/en-passant metadata,
last own move, placeholder clock and ply. Remembered planes are exported but
not consumed by this frozen Current encoder. Opponent moves, referee boards,
future observations, outcomes, source IDs, seeds, hashes and split identifiers
are forbidden inputs. Mutating referee/opponent information must leave exports
unchanged. Candidate order permutation must only permute predictions.

## Fixed fitting and offline gate

After collection admission, use two seeds, 98390001 and 98390002, for each arm:
four fits total. Train 100 epochs with AdamW lr 0.001, weight decay 0.01,
gradient norm cap 1, and batches of 64 parents. Equal weight each family,
then each parent, action and repeat. No sweep or seed selection. Preserve every
checkpoint. Select each fit's epoch using validation Brier upper bound only;
earliest epoch breaks ties. Save all choices before test inference.

For complete action targets, fit binary cross entropy to mean outcome score
(wins 1, draws 0.5, losses 0). For censored targets, the mean is an interval:
known sum/4 through (known sum+censored count)/4. Use interval cross entropy:
clamp the current detached sigmoid prediction into that interval as the target.
There is no arbitrary midpoint imputation. Report individual-return Brier bounds:
known outcomes contribute exact squared error; an unknown score contributes
minimum zero and maximum max(p²,(1−p)²).

Admission requires both Representation seeds to achieve all of:

- Test Brier upper bound at most 97% of matched Calibration lower bound, with a
  positive lower 95% bound on its group-bootstrap improvement.
- Choosing the higher predicted value among the two actions improves test
  score by at least 0.03 over always choosing the original, with group-bootstrap
  95% lower bound above zero, and does not score below the matched Calibration
  choice. Ties retain the original; use conservative outcome bounds for censoring.
- Finite outputs, unchanged frozen encoder, private-input integrity and CPU p95
  complete-query latency ≤10ms single, ≤50ms for a batch of 32 parents.

Use 10,000 group bootstrap replicates, seed 98399001. Report all arms and seeds,
including raw original and highest historical-value choices. These gates only
admit a separately qualified playing candidate. Fresh safety and strength games
remain necessary; no default or top-five claim follows from offline prediction.

## Compute and storage

Up to 64 disjoint four-logical-CPU lanes, two serialized actor startups, 8 GiB
per worker, 160 GiB aggregate RSS watchdog, no collection GPU. Reserve 32 GiB
host memory and 12 GiB free workspace disk; stop new admissions if disk reserve
is reached. Parent/rollout wall bounds are 1,800s; study wall bound is four hours.
Source and compute ownership remain exclusive at the parent level. Model fits
may later use up to two available GPUs under a separately recorded execution
manifest after the corpus audit.

Disk was measured at about 50 GiB free. Compress completed large JSON/JSONL
evidence losslessly at gzip level 1, verify decoded SHA256 against the original,
fsync an archive journal, then remove only the verified raw duplicate. Preserve
both hashes, lengths and all files needed for live checkpoint restoration.
No old experiment is deleted. Failed or partial workers are never compacted.
Independent audit must verify compression receipts before reading outcomes.

The fixed seed range, source/runtime/teacher hashes, grouping, resources,
model architecture and admission rules are saved before the first source game.
