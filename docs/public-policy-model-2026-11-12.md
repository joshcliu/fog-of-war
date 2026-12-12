# Public private-policy comparison V1

Question: can a small policy learn useful action proposals from the qualified
top-five public players, and does stale observation memory improve those
proposals? This is imitation of chosen actions, not recovery of their mixed
strategies or search values. No playing-strength claim follows from prediction.

Use exactly the frozen public-policy foundation exports: 32,454 train, 5,380
validation and 6,922 test decisions in 228/50/54 game groups. Keep all outcomes
and all turns. The foundation's teacher/split assignment is immutable; Farsight
has no test examples. No private-value data or consumed private holdouts enter.
Weight each group equally, then each game, teacher perspective and turn equally
within that group. Teacher coverage remains unequal and is reported.

Three fixed arms, seeds 95110001 and 95110002:

- Linear: learned linear logits on 20 private action descriptors (moving piece,
  visible capture/promotion, castling/en-passant, canonical coordinates and
  displacement). No board CNN.
- Current: two 16-channel 3x3 convolutions and a 32-unit global summary, plus a
  shared 32-unit action scorer using origin/destination features, promotion
  embedding and the same descriptors. Inputs are the current private board,
  visibility, own rights, inferred en-passant, previous own move, clock and ply.
- Memory: the same model with 12 last-seen piece planes, a known-memory mask and
  clipped log age. Memory describes historical sightings, not current truth.

Inputs are canonicalized to the actor's color. No identity, outcome, referee
board, future observation, opponent move or search statistic is a model input.
Probabilities mix 90% masked softmax with 10% uniform legal support, including
during training and evaluation. No legal action is removed. Forty fixed epochs,
batch 256, AdamW lr .001, weight decay .01, gradient norm cap 1, deterministic
seeded shuffle. Preserve every checkpoint. Select each seed's epoch by minimum
hierarchically weighted validation NLL, earliest epoch breaking ties. No test
input or target is opened by a fitting worker.

Lock the network arm before any test inference: Memory only if both seeds'
selected validation NLL is at least 5% lower than Current; otherwise Current.
The other arm is diagnostic only, with no fallback selection from test results.
Evaluate all six selected checkpoints once on the fixed test groups. Preserve
per-action probabilities and selected checkpoint hashes. Use 10,000 paired
group bootstrap samples with seed 95120001. Require the locked network in both
seeds to satisfy all of:

- At least 5% relative group-mean NLL improvement over the corresponding Linear
  seed, paired 95% gain lower bound above zero, and at least 20% improvement over
  uniform-legal NLL.
- Top-three accuracy at least 60%, both overall and for ply >=24. The post-opening
  slice must also pass the 5% Linear NLL gain and positive paired interval.
- No NLL regression over Linear greater than .10 in a side, teacher or phase
  slice represented in at least 12 independent groups. Phases: ply <24, 24–79,
  >=80. Smaller slices are reported without a pass claim.
- CPU one-thread full input encoding plus inference: <=10ms p95 per real query
  and <=50ms p95 per batch of 32 queries. Choose the 32 test positions with most
  legal moves, ties by stable game/side/ply ID, without consulting targets.
  Warm up, then measure 320 single and 100 batch calls. GPU speed cannot satisfy
  this deployment gate.

Model contracts precede fits: legal masking/support, finite gradients, action
permutation equivariance, memory-off invariance of Current/Linear, color
canonicalization and CPU/CUDA output/gradient agreement on synthetic inputs.
Revalidate export hashes and feature boundaries before fitting. Validation and
test metrics are independently recomputed from saved per-row probabilities;
group/bootstrap/selection arithmetic is audited. Any integrity, clock, memory,
nonfinite result or provenance failure stops admissions; no seed reroll.

Run up to four independent lanes on available Sketch5 GPUs, two physical/four
logical CPUs per lane; at most 16GiB worker RSS, 16GiB GPU allocation per worker,
64GiB parent aggregate RSS and two-hour wall watchdog. Each fit/evaluation has
a 1,800-second watchdog. Use the qualified `.venv-attacker-v1/bin/python`, its
saved package inventory and repository uv cache. Source and compute ownership
cover all workers. Parallelism is an execution choice, not a strength claim.

Passing permits a separately preregistered search/playing integration test. It
does not change a default, launch games automatically or authorize an upload.
Failure preserves all models and consumes this test split; no tuning on it.
