# CPU training for the new self-play architecture

The GPUs were occupied by other work. A separately registered CPU probe showed
that the unchanged recurrent PPO learner can make useful progress without one.
This is a new architecture: neither the policy nor its value network uses the
old search engine, Stockfish, enumerated belief boards, or fallback rules.
Historical search bots remain frozen evaluation opponents.

## Completed feasibility probe

Protocol: `benchmarks/plans/sketch5-selfplay-cpu-training-probe-2026-11-11-v1.json`
(SHA256 `8dcdc16a11a95fca72fca5cc839d4c42a9058fae2dd0c8899672223a86a28de6`).
Output: `results/sketch5-selfplay-cpu-training-probe-2026-11-11-v1`.

| Training opponents | Complete games | Learner decisions | Updates | End-to-end decisions/sec |
| --- | ---: | ---: | ---: | ---: |
| Current policy | 256 | 5,253 | 4 | 108.35 |
| Current plus 25% earlier neural policies | 256 | 5,017 | 4 | 130.83 |

Both arms started from the same original frozen checkpoint with fresh Adam state.
The existing 12 learning and eight opponent-pool tests passed. All 512 games,
10,270 private decisions, eight updates, model-digest transitions and 50 input
pins passed the independent passive review. The frozen learner also checked
numerical behavior replay before every update. No playing checkpoint was
exported or selected. Peak parent RSS was 645,009,408 bytes; total probe wall
time including contracts was 103 seconds.

The preregistered usefulness threshold was 50 decisions/sec in each arm. Both
passed. This is a four-update estimate, not evidence that historical opponents
speed up training, CPU/GPU equivalence, or general playing strength. Episode
length, KL stopping, and host load can change sustained throughput.

[Independent review](../results/selfplay-cpu-training-probe-terminal-review-2026-11-11.json)
replays recorded private inputs/actions and checks optimization accounting; it
does not rerun the learned policy or optimization. Numeric episode archives are
preserved and hashed.

## Fresh CPU opponent-pool comparison

Protocol: `benchmarks/plans/sketch5-selfplay-league-cpu-2026-11-11-v1.json`
(SHA256 `447865fe4fe29cb8f309eab9df977b4bec06abcc3111fe5c9b870aa64adfd8e5`).
It explicitly supersedes the GPU V3 protocol that never ran. The failed GPU V2
cohort and its completed control checkpoint remain unchanged; no partial run is
resumed, no probe weights are used, and CPU/GPU training results are not pooled.

The hypothesis remains opponent diversity: train against a 25% uniform mixture
of earlier neural snapshots versus current-policy-only self-play. Two original
warm starts each receive both treatments. Every arm receives 500,000 new learner
decisions, with whole-batch overshoot recorded. Only the designated learner's
complete private histories train in either treatment. Architecture, rewards,
PPO objective, optimizer settings, and snapshot schedule remain unchanged.

The four independent stages run in the order current1, league1, league2,
current2. Each starts from its specified original checkpoint, releases the locks
on completion, and requires a checked predecessor and fresh resource admission.
Each stage has a 12,000-second run budget and 13,200-second outer limit. Any
incomplete/failed stage stops the cohort; no optimizer resume or partial winner
selection. Initial short-probe estimates are about 64–77 minutes per arm, not a
guarantee. The complete training budget is two million decisions plus overshoot.

All four fixed final models are required before 1,024 fresh diagnostic games
against rule policies, their warm starts, and the opposing training treatment.
The predeclared gate requires league to score at least 50% in each family and
55% averaged across families, with at most five percentage points of regression
against either rule policy. These are exploratory diagnostics, not a substitute
for clocked historical-opponent tests, replication, or arena qualification.

Resources are the existing two physical CPU cores/four SMT threads, one Torch
thread, eight GiB address-space limit, nice 10, and source/compute locks. CUDA
is disabled. No training algorithm was changed to fit the CPU experiment.
The first stage was dispatched as
`sketch5-selfplay-league-cpu-2026-11-11-v1-seed1-current`; consult coordinator
and live remote status for progress rather than treating dispatch as success.
At 05:29 UTC its process was verified live, all 11 stage audit contracts had
passed, and two updates/128 games/2,414 learner decisions were complete.
These are partial training counts, not evaluation results.

No default change, arena upload, or GitHub push is part of this study.

At the next independent progress review, 31 complete updates, 1,984 games and
41,442 private learner decisions passed audit. The study remains partial.
[Neural loss forensics](selfplay-hidden-losses-2026-11-11.md) on a different,
already completed cohort informs future hypotheses without modifying this one.

At 06:03 UTC the first stage was process-verified live. All 140 completed
updates, 8,960 games and 226,119 learner decisions passed the incremental
private-history audit, including all 53 frozen inputs. The scheduled checkpoints
at 100,838 and 201,058 decisions were fetched and their bytes verified. No
training or integrity failure was observed. At the cumulative rate of about
110 decisions/sec, roughly 42 minutes remained for this first 500k stage;
the other three stages and all evaluation games were still pending.

## Completion review before dispatching another stage

The local, read-only helper `benchmarks/selfplay_foundation/review_training_stage.py`
joins the completed private-batch audit with a fresh remote process status,
the fixed protocol, update-digest chain, scheduled checkpoint bytes, final
checkpoint, successful contracts and runtime identity. It requires the first
complete batch crossing the decision target, rejects a failed cohort and returns
only the next declared stage subject to fresh resource admission. It never
launches work, evaluates a policy or changes the running learner.

Seven local fault-injection contracts passed for terminal/live/failed process
states, stale status, wrong commands, incomplete audits, changed evidence or
checkpoints, broken digest chains and failed-cohort advancement. These tests use
synthetic metadata, not playing-strength evidence. The helper subsequently passed its first real completed-stage review; see the
terminal record below.

```sh
.venv/bin/python benchmarks/selfplay_foundation/review_training_stage.py \
  --plan benchmarks/plans/sketch5-selfplay-league-cpu-2026-11-11-v1.json \
  --run-id seed1-current --audit COMPLETE_PRIVATE_BATCH_AUDIT.json \
  --output NEW_COMPLETION_REVIEW.json
```

Fetch the final records and obtain fresh authoritative remote status first.
The helper verifies recorded model-digest provenance and checkpoint bytes; it
does not independently recompute tensors or infer strength from training wins.

## November 11, 06:46 UTC: first arm complete; second arm running

Current-only seed1 completed 325 updates, 20,800 games and 501,505 new learner
decisions in 4,201 seconds. This is the first whole batch crossing the 500k
target. All 53 pins, all recorded private batches, the update-digest chain,
five scheduled checkpoints, final bytes, runtime and terminal worker status
passed the [completion review](../results/selfplay-cpu-league-seed1-current-completion-review-2026-11-11.json).
No failed batches were recorded; this establishes training integrity, not strength.

Fresh status showed no duplicate active job; the next resource sample had load1
78.4 under the registered 192 limit. The unchanged declared seed1-league stage
was dispatched and process-verified live with the original affinity, memory
limit and locks. Its eleven preflight contracts passed; the first fetched snapshot
had four updates, 256 complete games and 5,051 learner decisions. This second
arm starts from the original warm start, not the completed current-only model.
No source was uploaded and no model or experimental gate changed.

The first arm took about 70 minutes. That is a useful scale for the remaining
training stages, not a guarantee for a different opponent mixture or host load.
All four final models remain required before the 1,024 diagnostic games.

## November 11, 09:46 UTC: third arm complete; fourth dispatch corrected

Seed2-league completed 500,793 new decisions in 22,400 games and 350 updates.
All 53 input pins, private batches, update-digest chain, five scheduled
checkpoints, final bytes, runtime and successful terminal process passed the
[completion review](../results/selfplay-cpu-league-seed2-league-completion-review-2026-11-11.json).
Its final checkpoint SHA256 is
`49d7d481d2cc1cdbb19f8c15f2ad6440423030d1b31d1d9959e3039d3d69a72d`.

The first fourth-arm launch incorrectly supplied `--managed-lock`. This runner
requires its parent launcher to hold both source and compute locks. It rejected
the missing compute lock before `begin_stage`, model imports, game collection or
optimization. The failed job/request/log remain under the original stage job ID;
no fourth-stage output existed and no training seeds were consumed.

The [dispatch correction](../results/selfplay-cpu-stage4-lock-dispatch-correction-2026-11-11.json)
records that evidence, unchanged source/protocol/command hashes and fresh host
admission. The corrected unique job is
`sketch5-selfplay-league-cpu-2026-11-11-v1-seed2-current-lock-v2`, launched without
`--managed-lock`. The compute lock was acquired and the process verified live.
This is an outer-launch correction for an unstarted study stage, not a resumed
optimizer or rerolled game. Completion review must reference this corrected job
and the preserved failure record rather than pretending the original job passed.

## November 11, 08:20 UTC: second arm audited; third dispatched

Seed1-league finished 500,945 decisions, 21,952 games and 343 updates in about
64 minutes. The [complete batch audit](../results/selfplay-cpu-league-seed1-league-terminal-batches-2026-11-11.json)
and [completion review](../results/selfplay-cpu-league-seed1-league-completion-review-2026-11-11.json)
passed: all 53 inputs, five scheduled checkpoints, final bytes, update chain,
runtime and successful terminal process were verified. No policy was selected
or evaluated on partial cohort evidence.

Fresh admission measured load1 31.4 under the unchanged 192 limit. The next
declared seed2-league stage was dispatched once, PID 2632086, without uploading
sources or changing the CPU/GPU assignment. The second family starts from its
original warm checkpoint; it does not continue either first-family model.
At the first two observed runtimes, the two remaining training arms are roughly
another two hours, followed by evaluation and audit; this is only a forecast.
