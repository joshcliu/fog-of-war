# Compute placement

The user requested all builds, training, tests, and bot matches on Sketch5.
Keep editing, read-only analysis, result fetching and the replay viewer local.
Use `scripts/remote_compute.py` and `.remote-compute.json`; never silently fall
back to laptop compute when SSH is unavailable. Authentication is interactive
and user-owned; reuse the configured control socket without authentication retries.

Read `docs/sketch5-compute-2026-10-25.md` and check remote status before starting
work. Do not duplicate jobs, overwrite partial results, or change remote sources
while jobs run. All expensive work takes `benchmarks/compute_slot.py` (or an
existing runner that acquires it). The remote worker also locks sources and
limits CPU affinity. Timed matches remain serial except inside the user-authorized
Sketch5 concurrency calibration, whose parent owns the shared compute slot and
pins each worker to a disjoint physical-core group. Read its preregistered plan;
do not change the ongoing sequential depth screen or enable general parallel
execution before the calibration passes. After it passes, the same parent may
run the preregistered tree-reuse diagnostic on the admitted disjoint lanes;
the user explicitly requested one parallel experiment after calibration.

The timed calibration completed but failed work equivalence. Preserve that
result; timed matches are still not admitted for parallel execution. The
separate preregistered `sketch5-fixed-work-2026-10-25.json` study may calibrate
fixed serial-round tasks with fresh seeds, requiring exact non-timing output
parity. Only if that gate passes may it run the fixed-work tree diagnostic.
This permission is limited to that bounded study under the same parent lock.

Keep frozen Mac snapshots unchanged. Linux rebuilds and games have separate
hash manifests and results. Do not pool their scores with Mac games. The research
heartbeat is paused by the user's October26 request (configured interval30minutes); the separate
top-player scouting heartbeat remains paused. The128-world confirmation remains stopped. No arena
uploads, GitHub pushes or default bot changes without the required evidence.

The user subsequently authorized a larger bounded cohort. Its protocol is
`benchmarks/plans/sketch5-coverage-value-2026-10-25.json`: small-belief root
coverage, fixed0.5 nonterminal value shrinkage, and their combination. Four-lane
fixed-work development diagnostics are authorized under the parent lock;
all safety/screen/confirmation timed games remain sequential. Build all
candidates before matches. Complete all eligible screens, lock at most one
candidate, and use100 fresh confirmation games without parameter changes.
The maximum for this cohort is196 scored games. No automatic promotion.

# Continuing research loop

The user requested a30-minute progress update and an ongoing research loop:
analyze completed experiments and private-history replays, develop intuition,
suggest the next experiment, and run already-authorized bounded studies.
The existing `improve-fog-of-war-bot` heartbeat was updated and reactivated;
do not create a duplicate or resume scouting. Let the current cohort finish
unchanged. Subsequent hypotheses need written protocols, fresh seeds, resource
limits and stopping/selection rules before testing. Preserve all failures and
negative results. Use24-game screens, at least15points, zero forfeits and clean
clock/provenance audits; lock at most one candidate for100 fresh confirmation
games requiring at least60%points and paired95%lower bound above50%. Independent
replication and other-opponent checks are required before proposing promotion.
Keep the loop going after a successful result until the user pauses it; do not
silently retest failures or automatically change defaults. If SSH is unavailable,
report unverified status and ask for reconnection; never use laptop compute.

# Reliability repair requested October26

The user explicitly requested fixing reviewed controller/evaluator defects and
rerunning the experiment. Follow `benchmarks/plans/sketch5-reliability-2026-10-26.json`
and coordinator `reliabilityStudy`. The preceding exact40-game capture job must
finish unchanged before source upload; its mechanism gate precedes strength
games. Use `benchmarks/run_reliability_study.py --stage preflight`, then `--stage games`
only after successful preflight. Candidate fixes stay opt-in in an isolated
snapshot. Preserve all failed attempts, the original incumbent and all old
scores. Never duplicate either stage or reuse a partial game batch silently.

The completed40-game capture gate failed (5reproducible histories<12). V1
preflight passed but V1 strength games must remain unlaunched. The separate
`sketch5-reliability-repairs-2026-10-26.json` protocol implements the user's
requested correctness repairs at the original50ms retry ceiling, without the
unsupported500ms extension. Use `run_reliability_repair_study.py` and coordinator
`reliabilityRepairStudy`; it has independent preflight, safety and fresh seeds.
This does not change the failed extension gate. Preserve both studies.

Budget clarification: the50ms cap applies to the same-turn retry after
reduction. A queued failed observation resumes with the next turn's ordinary
35% belief allocation, potentially seconds; preserving this opportunity is
part of the repair hypothesis. Total lifetime compute per observation is not
held equal to the permanently depleted incumbent.

The user changed the research loop to30minutes and requested concrete support-loss
repairs. New isolated full-checkpoint recovery protocol:
`benchmarks/plans/sketch5-support-recovery-2026-10-26.json`. Preserve the running
V2screen unchanged. Full private-operation journal continues after invalid;
recovery must replay to its current endpoint before commit. No new sampler in
this candidate. Remote tests and its own mechanism gate precede safety/games.

The full-checkpoint recovery diagnostic failed and remains ineligible for games.
The user explicitly requested implementation and launch of incremental recovery.
Use `benchmarks/plans/sketch5-incremental-recovery-2026-10-26.json` and
`benchmarks/run_incremental_recovery_study.py --stage all`. Its single worker
performs preflight, four held-out paired diagnostics, then conditional safety,
screen and confirmation. Never launch a second games stage while that worker
is active. Preserve pending replay work without sampling; limit recovery to
eight calls per depletion episode and commit only a current private endpoint.

Incremental recovery completed13/24screen points, below15; no confirmation.
The next isolated candidate is capture-history fallback threat inference from
the frozen Linux incumbent. Use benchmarks/plans/sketch5-capture-history-2026-10-26.json,
benchmarks/run_capture_history_study.py --stage all and coordinator captureHistoryStudy.
One worker gates regressions/private-stream location audit before8safety/24screen
and conditional100confirmation. No inherited recovery experiment flags. Never
duplicate a running/completed stage; prior failed studies remain unchanged.

# Learned attacker pilot authorized October26

The user explicitly authorized trying a learned attacking policy with one GPU
and CPUs on Sketch5. The research/scouting automations remain paused. Follow
`benchmarks/plans/sketch5-attacker-2026-10-26.json`; launch once through
`scripts/remote_compute.py run --gpu-pilot --id sketch5-attacker-v1 -- python3 scripts/setup_attacker.py`.
This scoped resource profile permits one idle registered RTX6000 Ada GPU,
an8GiB CUDA allocator cap,32GiB aggregate RSS watchdog, eight physical CPU
cores in four disjoint lanes, and a six-hour total hard stop. Defaults for
other jobs retain their8GiB address-space cap and original CPU affinity.
Parallel games are only round-capped training simulations, with no strength
claim; this is new user-authorized training, not a passed timed calibration.
Normal-clock control/safety/screen games remain sequential. Inputs are private
observations and own history only; referee truth is isolated to game mechanics
and saved audit replays. Preserve grouped teacher splits and all failures.
No default promotion, source changes during a job, seed rerolls, or automatic
continuation after a failed gate. The capture-history cohort ended12.5/24 and
must not launch confirmation.

V1 attacker preflight/offline gate passed, but its first16training games stopped
before a PPO update: the exact CPU/GPU probability audit caught cuDNN TF32
rounding. The preserved audit reproduces all CPU probabilities exactly and
strict GPU float32 within1.7e-6. Current attempt is
`benchmarks/plans/sketch5-attacker-v2-2026-10-26.json`, runner
`benchmarks/run_attacker_v2.py`, setup `scripts/setup_attacker_v2.py`, job
`sketch5-attacker-v2`. It preserves all V1 sources/results, reuses its frozen
imitation model, disables TF32, and uses fresh71001training and72001/72101/72201
evaluation seeds. Budget cutoffs still count from the original pilot start.

The user then approved using the actual incumbent as the learned policy's base.
The standalone V2 trainer was intentionally stopped and its partial data/checkpoints
are preserved; do not resume it. The new bounded pilot is
`benchmarks/plans/sketch5-residual-attacker-2026-10-26.json`, runner
`benchmarks/run_residual_attacker.py`, job `sketch5-residual-attacker-v1`, output
`results/sketch5-residual-attacker-2026-10-26`. Launch through the same explicitly
authorized GPU resource profile with `.venv-attacker-v1/bin/python`.
It keeps a persistent native incumbent, learns among at most four root proposals,
and commits the actually executed action before belief/history updates. Overrides
reset only the old search blueprint. Disabled mode must pass exact fixed-work
parity; enabled untrained mode explicitly explores and is not the baseline.
Private input/integration/numerical gates precede training, held-out validation,
untrained controls, safety and the24-game normal-clock screen. No retries or
confirmation without review. Keep both automations paused and defaults unchanged.

The residual pilot completed normally:128training games/16updates; held-out
validation passed;8untrained controls scored3points;8safety games had zero
forfeits;24normal-clock screen games scored9.5points (9W/1D/14L), with zero
forfeits or clock anomalies. It failed the15-point advancement threshold.
No confirmation or promotion is eligible. Preserve all results and do not reroll.
`results/sketch5-residual-attacker-2026-10-26/completion-review.json` records that
the final logged policy remained near its initial80/20exploration prior.
Both automations remain paused; no successor job has been launched.

# Opponent-model follow-up requested October26

The user explicitly requested further work on the experimental opponent model.
Current bounded study: benchmarks/plans/sketch5-opponent-proposals-2026-10-26.json,
runner benchmarks/run_opponent_proposal_diagnostic.py, job
sketch5-opponent-proposals-v1. It is a24private-stream offline diagnostic on
the archived residual screen, not new strength games or a learned-model fit.
The new isolated sampler reserves half the distinct roots for uniform coverage,
then uses weighted sampling without replacement and uniform refill. Compare the
fixed opponent predictor with a uniform-action tracker on the same main support.
Truth joins only after inference. Preserve all failures; passing requires useful
actual-world inclusion as well as move prediction and integrity/runtime checks.
No automatic games: separate bot integration, parity, safety and fresh strength
protocol remain necessary. All work runs under Sketch5 source/compute locks;
defaults and both paused automations remain unchanged. Never duplicate this job.

The opponent proposal diagnostic completed24streams/646prediction moves:
12.6percent lower move NLL, but new sampler true-state inclusion23.93percent
versus21.17percent uniform and23.62percent uniform-tracker control; paired
intervals cross zero. Mechanism gate failed; no games or successor launched.
All regression/privacy checks passed. Preserve five invalid queries from two
streams. The modeled256particle tracker missed truth in61of106queries where
the broader pool retained it. See completion-review.json under its output.
The proposed next hypothesis is shared-support trajectory weighting; it needs
a separate fresh diagnostic protocol, not a reroll of these archived streams.

The user subsequently chose to design a larger separate modeled belief first.
The design is benchmarks/plans/sketch5-modeled-belief-budget-2026-10-26.json;
coordinator modeledBeliefBudgetStudy. The user subsequently said "go for it";
the isolated implementation was remotely built and validated. The job has
completed24prefixes and48private streams and failed its diagnostic gate;
no safety, screen or confirmation may launch from this protocol. Preflight passed native,
analytic, privacy/sampler and statistical-gate checks, seven official oracle
tests, eight default-off parity decisions and24clock cases. Runner:
`benchmarks/run_modeled_belief_budget_study.py --stage all`, intended unique
job `sketch5-modeled-belief-budget-v1` (worker389282), output
`results/sketch5-modeled-belief-budget-2026-10-26`. Check status before upload
or launch. The source-locked runner owns compute_slot, so use --managed-lock.
The exclusive data-claim file prevents reusing fresh seeds after any partial
data collection. Failed preflight attempts require new output/version and
preserved artifacts. Keep the design protocol immutable; execution status
lives in coordinator/progress. Do not duplicate the all-stage job. Successful
engineering preflight is not a passed coverage diagnostic or strength result.
L250 is the sole preselected candidate: 4096 particles, model update ceiling
min(250ms, 10% of the existing turn budget), inside the existing 35% belief
phase; search target256/one second stays fixed. Capacity/time and uniform-action
controls are diagnostic only. Fresh source-prefix, safety, screen and
confirmation seed ranges are80001/80101/80201/80301. Never reuse the failed
opponent-proposal cohort as fresh validation or automatically substitute a
control arm after results. Follow its staged gates and preserve paused
automations, defaults and all prior evidence. Likelihood ordering and
shared-support weighting remain separate future hypotheses.

Completed modeled-belief result:297queries,171informative, all12seed families.
Conditional true-state retention rose34.37% to60.19% (+25.82pp). Root inclusion
rose14.04% to14.58% versus S250, only+0.54pp with paired95%[-0.65,+1.75]pp.
L250 beat uniform roots by2.56pp and U250 by1.63pp, with positive intervals,
but its required capacity gain at search roots was not established. L250 p95
model work86.19ms, zero aborts/accounting errors. L35 aborted13.60% of attempted
updates and one35ms update took46.20ms, failing the cohort-wide timing gate.
Preserve completion-review.json, all failed gates and no-strength-game status.
Both automations remain paused. No successor is launched; root selection and
tight-cap cleanup are proposed directions requiring fresh protocols/data.

# Clock-scaled broad search authorized October27

The user explicitly requested testing the4096-particle model with up to4096
starting boards scaled to remaining time. This is a separate strength study,
not a rerun or reclassification of the failed modeled-belief diagnostic.
Protocol `benchmarks/plans/sketch5-clock-breadth-2026-10-27.json`, runner
`benchmarks/run_clock_breadth_study.py --stage all`, job `sketch5-clock-breadth-v1`,
output `results/sketch5-clock-breadth-2026-10-27`, coordinator `clockBreadthStudy`.
Keep existing clock/cost controller and one-second loop; raise --worlds ceiling
to4096 with --budget-model/4096particles/250msclippedcap. Telemetry exposes
requested target separately from actual roots and construction-cost estimate.
Native/model/privacy/oracle/default-off parity and32clock probes precede8safety,
24screen and conditional100confirmation (80401/80501/80601freshseed ranges).
No true-board-inclusion efficacy gate in this independently authorized protocol.
Require clean clocks/provenance/forfeits,15/24screen and established confirmation
criteria; no automatic promotion. All compute on Sketch5 under source/compute
locks, sequential matches. Never duplicate or overwrite stages; failed preflight
needs preserved artifacts and a new attempt version. Both automations stay paused.

Clock-breadth study completed:8safety games passed,24normal-clock screen
scored7.5points (7W/1D/16L), zero forfeits or clock anomalies. No confirmation.
Candidate used250fallbacks/977decisions versus incumbent67/972;248candidate
fallbacks had no valid main pool, only2were direct search deadlines.13games
suffered main depletion,12were losses;128main-depleted decisions still had
valid auxiliary model support, which this study intentionally never restores.
Actual root counts exceeded256on449decisions and reached4096on89. Preserve
completion-review.json and all failures. No successor or automation resumed.

# Checked auxiliary recovery authorized October27

User said go for it after discussion of failed main updates and surviving
auxiliary particles. New opt-in --aux-recovery transfers only a current complete
private posterior after main depletion, validates observation/legal-set/mass/
phase, then resets search. No invented boards. Transfer cap min100ms,5%turn
budget, remaining turn time minus50ms, within unchanged total turn ceiling.
Protocol benchmarks/plans/sketch5-aux-recovery-2026-10-27.json; runner
benchmarks/run_aux_recovery_study.py --stage all; job sketch5-aux-recovery-v1;
output results/sketch5-aux-recovery-2026-10-27; coordinator auxRecoveryStudy.
All13archived depletion prefixes are preregistered engineering fault-injection
cases, not fresh efficacy evidence. Atomicity/phase/continuation/private-support
checks, disabled parity and32clockprobes precede8safety/24screen/conditional100
confirmation with80701/80801/80901fresh seed ranges. Keep earlier failures and
all defaults; automations remain paused. Single source-locked worker acquires
compute_slot on Sketch5. Never duplicate, overwrite, or reroll a stage. Stop on
integrity/infrastructure failures; a repaired attempt gets a new version/output.

Auxiliary recovery completed24normal-clock games:13.5points(13W/1D/10L),
zero forfeits/clock anomalies; fails15points, no confirmation. Seven natural
recoveries in five games resumed search;22/969fallbacks. Two recovered games
later exhausted both trackers. Preserve completion-review.json and frozen
artifacts. Both automations remain paused; no successor launched. Proposed
recovery/model with256-root ceiling requires a separate fresh protocol.

# Explicit100-game extension requested October27

The user requested100games after the13.5/24recovery result. This explicitly
authorizes a separate100fresh-game evaluation despite the failed old screen;
do not relabel that screen as passed. Use the unchanged4096-particle/up-to4096
root recovery binary at results/sketch5-aux-recovery-2026-10-27/candidate.
Protocol benchmarks/plans/sketch5-aux-recovery-100-2026-10-27.json, runner
benchmarks/run_aux_recovery_extended.py, job sketch5-aux-recovery-100-v1,
output results/sketch5-aux-recovery-100-2026-10-27, coordinator
auxRecoveryExtendedStudy. No rebuild or old outcome pooling.50fresh81001–81050
seed pairs, both colors,180+2,sequential on Sketch5 under source/compute locks.
Reuse verified prior engineering/safety and verify artifact hashes before/after
every game. Stop for review on infrastructure/integrity/clock/forfeit failure;
preserve all games and partial artifacts, no rerolls. At least60points and
paired95percent lower above50percent justify independent replication and other
opponents, never automatic promotion. Both automations remain paused. The
proposed256-root variant is not part of this extension.

# Anytime deadline protection requested October27

User interrupted the prepared100-game dispatch, clarified anytime behavior,
and explicitly requested implementation. No100-game worker has launched;
auxRecoveryExtendedStudy is on hold. New isolated --anytime-search preserves
current-history completed root/CFR policies through deadlines. It does not
change the frozen incumbent or evaluator. Follow
benchmarks/plans/sketch5-anytime-search-2026-10-27.json and
benchmarks/run_anytime_search_validation.py, job sketch5-anytime-search-v1,
output results/sketch5-anytime-search-2026-10-27, coordinator anytimeSearchStudy.
Source/compute locks and server-only rules apply. Forced interruption tests,
default-off and enabled no-interruption parity,32clockprobes precede8short-clock
safety games with fresh81201–81204pairs. No strength claim or automatic100-game
dispatch. Preserve failed attempts; changed code needs new output/version.
Both automations remain paused.

Anytime validation completed on October27 at18:38:09Z, exit0. Forced deadline,
native and auxiliary regressions passed; eight default-off and eight enabled
uninterrupted decisions exactly matched the parent, and32clockprobes passed.
Eight short-clock safety games scored5points with zero forfeits/clock errors.
24natural deadlines retained full solver policies;23had another turn and all
23cleaned the unsafe tree and resumed search.24other fallback decisions had
neither valid main nor auxiliary support. No strength conclusion: root-bootstrap
rescue is fault-injection evidence only, and no normal-clock games were launched.
Keep this candidate frozen and disabled by default. The100-game extension stays
on hold. See results/sketch5-anytime-search-2026-10-27/completion-review.json.

User then requested24games of anytime search with the4096feature against the
frozen incumbent. New protocol benchmarks/plans/sketch5-anytime-screen-2026-10-27.json,
runner benchmarks/run_anytime_search_screen.py, job sketch5-anytime-screen-v1,
output results/sketch5-anytime-screen-2026-10-27, coordinator anytimeScreenStudy.
Reuse the exact validated anytime binary with4096particles/up-to4096roots and
checked auxiliary recovery. No rebuild. Verify frozen artifacts/engineering/
safety and runner/gate tests before24fresh81301–81312color-paired180+2games.
Source/compute locks, pinned CPUs,8GiB and sequential timed matches apply.
At least15points plus clean clocks/provenance and zero forfeits is eligibility
for a separate confirmation, never automatic dispatch or promotion. No rerolls,
overwrites or duplicate stages. Keep the old100-game extension on hold and both
automations paused.

# Local casual-play exception authorized October27

The user explicitly approved a separate Mac build and local bot execution for
their casual human game while the Sketch5 screen runs. This exception applies
only to casual-play setup/validation and the human session, not research jobs.
Source copied without edits from the validated anytime candidate into
results/casual-play-mac-2026-10-27; Mac binary/engine hashes are separate.
scripts/play.py serves127.0.0.1:7981, holds the laptop compute_slot, and uses
official referee rules/private observations. Practice leaves the human untimed;
180+2 mode times both players. Never pool human/Mac games with server results.
Do not upload while the Sketch5 source lock is held or stop either running game
just to deploy this UI. Both research automations remain paused.

# Adaptive upward search timing requested October27

The anytime screen completed13/24points(12W/2D/10L), zero forfeits/clock errors;
it failed15points. Preserve that result. The user requested upward adaptation
and suggested5seconds per turn at180remaining. New opt-in--adaptive-search-time
uses increment+remaining/60 with the existing bank reserve, then calculates the
loop duration after construction and reserves10percentfor settle plus a small
finish margin. Requires research+anytime; defaults, frozen artifacts and local
casual build stay unchanged. Protocol benchmarks/plans/sketch5-adaptive-search-time-2026-10-27.json,
runner benchmarks/run_adaptive_search_time_validation.py, coordinator adaptiveSearchTimeStudy,
job sketch5-adaptive-search-time-v1. Remote-only regressions, default-off/fixed-work
parity and32private clock probes precede8short-clock safety games on81401–81404.
This is engineering validation only: no automatic strength screen/confirmation.
Preserve failed attempts; no duplicate jobs or rerolls. Both automations stay paused.

Adaptive-time validation completed successfully:32clockprobes,8default-off and
8enabled fixed-work parity decisions, and8short-clock safety games with zero
forfeits/clock anomalies. Safety score8/8at5+.05is diagnostic only. Real180+2
private positions took4.92seconds total with3.34/4.43second loop targets.
Ten safety interruptions retained a policy; one pre-policy interruption fell
back. Candidate hash94d02c7e740b3cb7acd2e744409388fd47086061d6fb225ab48b08dfb38491d0.
No normal-clock strength test launched; any next study needs fresh protocol/seeds.
See results/sketch5-adaptive-search-time-2026-10-27/completion-review.json.

The user explicitly requested24normal-clock games of this validated timing
candidate. Protocol benchmarks/plans/sketch5-adaptive-time-screen-2026-10-27.json,
runner benchmarks/run_adaptive_time_screen.py, coordinator adaptiveTimeScreenStudy,
job sketch5-adaptive-time-screen-v1. Reuse the exact validated binary, flags and
engine without rebuilding.24fresh81501–81512color-paired180+2games, sequential
on Sketch5 under source/compute locks, pinned CPUs and8GiB. Verify hashes and
runner/gate tests before play, audit dynamic timing/private-policy integrity
after every game. Require15/24points and zero forfeits/clock/provenance issues;
no automatic confirmation/default promotion. No duplicate stages, seed rerolls
or pooling with previous13/24screen or8/8safety results. Keep the local casual
build unchanged, both automations paused and the old100-game extension on hold.

# Independent belief preservation requested October27

The user requested faithful, independent implementations of the literature ideas.
Use `benchmarks/plans/sketch5-belief-preservation-2026-10-27.json` and
`benchmarks/run_belief_preservation_study.py`. Two mutually exclusive opt-in
`--belief-storage exact|backlog` modes share only the frozen Linux incumbent
baseline and rules code. Exact stores complete support with resumable filtering;
backlog preserves parents and replays all private evidence to current descendants.
These adapt the published storage mechanisms to FoW and a charged total clock;
do not describe them as full Obscuro/StrangeFish reproductions. No4096-particle,
auxiliary recovery, adaptive-time, anytime or learned-model combination.

All builds/tests/games stay on Sketch5. Wait for the adaptive-time worker/source
lock before deployment. One worker owns compute_slot; native/default-off parity
and12independent Python private-history streams gate8safety and24screen games
per eligible arm. Fresh81601diagnostics,81701/81901safety,81801/82001screens.
No automatic confirmation: finish all eligible screens and lock at most one
candidate using15/24points and clean clocks/provenance/zero forfeits. Never
overwrite an attempt or reroll diagnostics; corrections need a preserved prior
failure and new output/job version. Both automations and all defaults stay unchanged.
