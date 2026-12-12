# Self-play foundation

Current status, November 11: both recurrent PPO seeds completed, and all 512
held-out diagnostic games passed the learning gate and independent private-history
audit. Final uniform/capture scores are 64/64 and 42/64 for seed one, 63/64 and
47/64 for seed two. The preselected first final checkpoint passed
CPU/protocol clock safety. Its historical screen stopped after one clean loss
and an Adaptive startup failure before the second game. A controlled four-run
current-only versus historical-opponent continuation hit its run-time limit
after 972,673 decisions. Its unequal budgets yielded no strength result. Fresh
staged V3 awaits an idle GPU. The separately registered CPU memory diagnostic
passed 48 cases/718 decisions. A fresh 384-game check found the fully completed
current-only continuation stronger than its warm start (87/128 head-to-head),
and its separate eight-game CPU wire qualification passed with zero failures.
A new 24-game frozen-release screen stopped at resource admission with zero
games after host CPU contention rose sharply. Never restart its V1/V2 IDs.
Consult coordinator and live status. These results do not validate the incomplete opponent-mixture
comparison or establish arena strength. A separate encoder speed probe failed its
post-update numerical gate and was not integrated. Arena sandbox/version
qualification and historical-opponent strength remain outstanding. See
[`docs/research-status.md`](../../docs/research-status.md) for dated evidence.
The preparation/dispatch notes below document the original sequence, not requests
to rerun completed work.

`monitor_league.py` passively checks closed continuation batches, reconstructs
private histories, verifies update/seed/model ledgers and records first-by-seed
win/loss examples. It invokes no policy or engine. An optional prior audit can
reuse checked batches only after their evidence hashes and auditor hash match.
Use new output paths; never overwrite earlier reports.

`private_policy_probe.py` implements the full-versus-short recurrent-context
diagnostic. The original GPU `memory_study.py` protocol never ran and is
superseded by the separately registered CPU `memory_cpu_study.py` protocol.
Four contracts, 48 cases and 718 decisions passed; `audit_memory.py` independently
verified the saved outputs without model calls. It never changes a model or
playing policy and cannot substitute for fresh full-game strength evaluation.

`control_checkpoint_study.py` evaluated the completed V2 control final and its
original warm start in 384 fresh unclocked CPU games. The continuation scored
87/128 head-to-head and 52/64 against capture rules versus 38/64 for the warm
start. `audit_control_checkpoint.py` passively verified all games and 6,730
private decisions; it uses an exact empirical paired-resampling distribution
to cross-check the recorded bootstrap interval without invoking models.
`checkpoint_wire_study.py` is a separate fresh CPU streaming/clock qualification
for that completed final; it does not select any partial league checkpoint or
change V3's training comparison. See the dated research status before dispatch.

This is a new private-history learning core. It does not modify any existing
Misty/Obscuro bot or reuse its board samples, guard logic or training weights.

`research/selfplay/private.py` consumes exactly the observation stream and our
own moves. Each player has a separate stream and recurrent state. The spatial
features are current visible pieces, visibility, the latest own move, own
castling rights and protocol phase. Unknown squares remain unknown. The actor
receives no full position, opponent action, outcome or opponent hidden state.

`environment.py` uses the pinned course referee as the initial simulation oracle.
Its audit method exposes truth only to the harness after decisions. Random
trajectory checks compare the wrapper against an independently driven referee
instance; this validates the wrapper, not an independent rules implementation.
Optimizing/replacing the simulator later requires separate parity checks.

`model.py` implements a small convolutional encoder and GRU memory updated on
every observation, with a legal-candidate policy head and private-history value.
`collect.py` batches a frozen policy across both sides of several games and
preserves games/memory across rollout chunks. It is a diagnostic collector, not
yet the on-policy training/data pipeline. `returns.py` computes GAE between one
player's own successive decisions; terminal rewards have that player's sign.
`optimization.py` contains a separately checked PPO objective.

The registered foundation preflight runs contracts, strict CPU/GPU probability
parity, identical fixed-work simulator streams at 1/2/4/8 worker counts, batched
untrained-policy rollouts and an initial CPU inference latency probe. A passing
result establishes correctness of these checks and throughput evidence only.
It does not establish learning, full-game deployment latency or playing strength.

Run only after the existing timed safety study is terminal and reviewed, under
the source/compute/GPU locks and exact resource protocol:

```sh
python3 scripts/remote_compute.py upload --upload-plan benchmarks/plans/sketch5-selfplay-foundation-2026-11-10-v3.json
python3 scripts/remote_compute.py run --id sketch5-selfplay-foundation-2026-11-10-v3 --gpu-pilot -- timeout --signal=TERM --kill-after=10s 1800s .venv-attacker-v1/bin/python -u benchmarks/selfplay_foundation/preflight.py --plan benchmarks/plans/sketch5-selfplay-foundation-2026-11-10-v3.json
```

These are recorded dispatch instructions, not permission to rerun a completed,
failed or partially executed job. No old training runner is invoked. An occupied
GPU, dependency drift or integrity failure stops this version without fallback.
The existing GPU profile supplies eight physical CPU cores, their SMT siblings,
one GPU with an 8 GiB framework allocator cap, and a 32 GiB process-tree RSS
watchdog. The new protocol limits useful preflight execution to 30 minutes.

After this preflight, register the actual two-seed self-play training pilot using
measured rollout capacity. That pilot needs full private sequence replay,
behavior-policy probability checks, recurrent optimization, fixed checkpoints,
held-out games and a CPU arena-protocol wrapper. None is implied by this preflight.

## Training pipeline preparation

The additional files below are prepared but not included in the 15-pin foundation
preflight. They require a separate frozen training protocol and runtime validation.

- `episodes.py` collects complete batches under unchanged weights, preserving each
  player's full private stream. It waits for every initial game, records both
  perspectives, and raises with partial audit evidence on resource/length limits.
  A numeric archive contains private training data; referee outcomes/move histories
  remain in a separate post-decision audit record.
- `learner.py` verifies every recorded behavior log probability and value before
  optimizing. Every minibatch replays the complete private history from zero under
  the current weights. It uses full recurrent backpropagation, terminal outcome
  rewards, per-player GAE, clipped PPO and an explicit KL stopping condition.
- `bot.py` loads a frozen model on CPU and implements the arena stdin/stdout
  protocol, with bounded per-decision telemetry on stderr. It is not yet wire-tested
  or a submission-ready package.
- `train_pilot.py` requires a separately registered plan, a passed hash-linked
  foundation gate, source/runtime/resource checks, and the training contract suite.
  It archives every complete batch and fixed-step checkpoint. It does not choose
  models by their evaluation scores or make an arena upload. Budgets, two training
  seeds and held-out evaluation will be frozen after throughput is measured.

Twelve new training contracts cover behavior replay, stale/corrupt data rejection,
passive observation gradients, complete-batch collection, cutoff handling,
checkpoint roundtrips, padding, queued protocol observations and held-out rule
opponents. As of preparation, they have not run.

`evaluation.py` and `evaluate_pilot.py` compare every predetermined initial/final
model with uniform and visible-capture opponents. Both actors receive private
events, all allocated seed/color pairs must finish, and a cutoff remains an
unfinished failure. These batched games have no clock and measure learning signal
only. The seed allocation and comparison rule must be frozen inside the training
protocol before training; the evaluator resolves models from that pilot's exact
checkpoint records. It does not choose a checkpoint or promote a bot.

The checked-in course runtime documentation supplies CPU PyTorch and ONNX Runtime,
so a compact recurrent model has a plausible deployment path without shipping a
GPU runtime. Actual runtime-version and sandbox tests remain required: the existing
training environment is PyTorch 2.9.1, while that runtime document lists 2.10.0+cpu.
The prepared immediate/queued observation wire comparison checks event order; it
does not reproduce the arena's process freezer or establish clock equivalence.

The unexecuted V1 preflight is preserved but superseded by V2. Source review
identified that equal local visual features could alias different destinations.
V2 adds canonical origin/destination embeddings and a gradient contract, with
fresh diagnostic seeds. This is an architecture correction, not a measured gain.

V2 ran remotely and passed 14/15 contracts. Its zero-return assertion used no
absolute tolerance and rejected a 2.78e-17 floating-point residual. V3 changes
that test to 1e-7 absolute tolerance and uses fresh diagnostic seeds; the model
and return estimator are unchanged. V2 output and exact source inputs remain
archived. V3 was dispatched once; completion must be checked in its gate.

## Staged continuation

`league_staged_study.py` runs one independent training arm or the final evaluation
under a shared immutable protocol. `league_stages.py` refuses duplicate,
interrupted, failed, reordered or changed stages and verifies every predecessor's
complete budget and final checkpoint. It does not resume optimizers. Use only
the unique job commands in the registered V3 protocol, one at a time, after
resource admission and predecessor review. All four finals are required before
any fixed final-model evaluation. Metadata contracts passed locally; remote
runtime contracts and the new training cohort remain unexecuted.

The CPU training probe and fresh staged opponent-pool cohort are documented in
[CPU self-play training](../../docs/selfplay-cpu-training-2026-11-11.md).
The probe passed without exporting a playing checkpoint. GPU V3 is superseded
without execution; read coordinator state before dispatching any stage.
