# Working rules

## Current research mission

Build a playable specialist aiming for 85% of game points against frozen, submitted Fogitos v7. Win, draw and loss score 1, ½ and 0. Report outright wins and draws separately. On November 24 the user selected submitted v7 as the sole opponent for future evaluation games, including pending candidate studies. Give candidate and control the same v7 opponent, openings and seats. Report color-balanced points, paired uncertainty and forfeits. Use fresh openings for confirmation and independent replication. Preserve earlier mixed-field evidence separately. Inspect Greek Gift replays as evidence about visible play. Claims about its private belief state require separate evidence. Record research builds separately from stronger release checkpoints.

Read README.md, docs/development.md, docs/research-status.md and the relevant
preregistered protocol before changing a candidate or starting a job. Historical
instructions are preserved in docs/history/research-instructions-through-2026-10-27.md;
they are a record, not requests to restart old jobs.

## Compute and ownership

- **November 27 CPU sharing.** While Joshua is sharing Sketch5 with another
  agent, run Fogitos on NUMA node 1, logical CPUs `64-127,192-255`. Node 0,
  CPUs `0-63,128-191`, belongs to the other workload. This takes precedence
  over the older all-CPU throughput request. Keep both SMT siblings together.
  The Fogitos four-thread lane allocator supports at most 32 concurrent lanes
  on this partition. Pass the [CPU resource plan](../../benchmarks/plans/sketch5-fogitos-half-cpu-2026-11-27-v1.json)
  to the fresh-grid dispatcher with `--resource-plan`. For other runners, verify their worker affinity fits
  the same partition. Keep existing project locks and separate workspaces for
  independent jobs.
- **User override, November 11, 2026: prioritize Sketch5 throughput.** Use as
  much available Sketch5 CPU/GPU capacity as benefits the research, including
  parallel timed games, simulations, builds and training. Parallel games are the
  default for independent matches. There is no standing four-lane limit or
  restriction to the earlier single-GPU pilot. Select worker counts, threads,
  memory budgets and GPUs from the actual workload and available resources;
  scale to useful capacity without oversubscribing our own workers or exhausting
  memory. Do not stop or alter other users' processes.
- This explicitly supersedes the old sequential-only timing policy, four-lane
  diagnostic limit and pilot-only GPU permission. Exact arena hardware parity
  and a passing parallel timing calibration are not prerequisites for research
  games. Historical host-load/pressure thresholds are measurements, not blanket
  admission blockers for new throughput-oriented studies. Record load,
  concurrency, CPU/GPU allocation, clocks, completed search work and failures so
  resource effects remain visible; reduce concurrency for actual resource
  failures or falling aggregate throughput, rather than waiting indefinitely
  for an idle shared server. Parallel results are useful research evidence;
  slower arena CPUs do not by themselves establish hardware equivalence.
- For an existing frozen serial protocol, record a dated resource/concurrency
  amendment and a new execution manifest before continuing only its unplayed
  games. The user has authorized these compute amendments; no further approval
  is needed for this purpose. Preserve original protocols, results, seeds and
  artifact hashes. Identify execution segments when resources differ instead
  of presenting them as one unchanged environment.
- The user now explicitly requested local execution as a supported alternative.
  Make defaults to COMPUTE=local; COMPUTE=sketch5 selects the shared server. Local
  setup, builds, tests and matches are authorized when deliberately selected.
  Existing preregistered server cohorts remain on Sketch5; resource changes
  follow the amendment rule above. Never silently move them to the laptop or
  mix local/server scores.
- Remote actions use scripts/remote_compute.py and an already authenticated SSH
  control socket. Never retry credentials. If unavailable, report remote status as
  unverified; detached jobs may still be running. Local development, evidence
  archival and the viewer do not require SSH. Keep casual human games separate.
- Check remote status and completed-pair summaries first. Never duplicate a running
  or completed batch, overwrite partial evidence, or reuse failed diagnostic seeds.
- The remote worker owns source and compute locks, affinity and memory controls.
  Do not upload changed source while any job holds its source lock. Respect worker
  ownership and frozen source/binary/model manifests. Use --managed-lock only when
  the reviewed runner acquires benchmarks/compute_slot.py itself.
  Coordinate concurrent workers under a parent compute lock/resource scheduler;
  give each worker separate outputs, assigned seeds and explicit resource limits.
  The lock prevents conflicting ownership, not parallelism inside an authorized
  batch. Check the runner's actual concurrency before claiming games run in
  parallel; changing this document alone does not change a serial runner.
- Both research/scouting automations are paused. Keep the user-stopped root128
  confirmation stopped. On October 28 the user explicitly renewed the separate
  auxiliary-recovery 100-game evaluation; check coordinator
  `auxRecoveryExtendedStudy` before dispatching or checking that run.
- No paid services, arena uploads, GitHub pushes, external publishing or changes
  to the default bot without explicit authorization. A passing screen alone is
  never sufficient to promote a default.

## Submitted checkpoint names and default opponent

November 21 — The user selected **Fogitos Tactical 32** as the research incumbent and authorized its submission. Arena v7 is active with the verified archive. Use the frozen release identified in `submission/selected/current.json` as the default comparator for new unregistered work. Submitted arena v6 remains the named opponent of existing v6 protocols. Use an arena version number as a deployed version only after an official submission receipt.

Use arena submission numbers for Fogitos. On November 19 the user selected submitted **Fogitos v5**, the reconstructed Obscuro package, as the default opponent for new playing tests. Freeze its artifact and identify challengers by feature name. Historical research “v5” referred to the Misty-based submission (arena v4). Preserve original artifact paths and qualify the old name when citing those studies.

## Scientific controls

- For research that asks why a search change works, vary one factor at a time. Prefer fixed-work forks that complete without a wall-clock cutoff on the intervention. When testing solver scheduling, match the private start, expanded nodes, leaf scores and number of completed updates. Record elapsed time and actual node visits. Treat equal-clock playing tests as a separate question about performance under the arena clock.

- **User direction, November 17: use deadlines, preserve completed work.**
  Solver-pass counts such as 608 are measurements or explicit diagnostic
  controls, not targets for new playing search. Search should use the allocated
  wall-clock allowance, retaining time to publish a legal current decision.
  A deadline must not itself erase completed results, private observations or
  resumable progress. Keep pending work distinct from a contradictory/empty
  completed belief. Revalidate carried search against new observations; do not
  blindly reuse regrets from a different subgame. Finite-memory safeguards and
  approximation remain explicit, measured limitations: never claim all possible
  worlds or every partial evaluator operation are retained. Frozen experiments
  and submission artifacts remain immutable; apply changes to opt-in candidates.

- Public arena replay downloads are authorized only when **both playing teams
  are in the top 20** of a saved official leaderboard snapshot. Record played
  bot versions and the eligibility snapshot; do not download a replay when
  either side fails the filter. Reuse the audited cache before fetching more.
  Public observations/actions may train prediction models, but cannot supply
  another bot's unexposed search scores or alternative-action outcomes.

The latest user instruction shortened the selected v1 candidate's evaluation to
20 games, followed by other-opponent checks. This overrides the original
100-game confirmation request and any stale goal text for that run. Its first
20 games and both 20-game opponent checks are complete; retain the already-started
21st game's draw separately. Do not resume the stopped 100 or launch another
confirmation from the old plan. See docs/submission-v1-short-evaluation-2026-11-03.md.
This amendment does not promote a default or authorize an arena upload.

Keep the frozen Mac baseline results/arena-openings-v1 and the Linux rebuild
results/sketch5-2026-10-25/incumbent immutable. Never pool Mac/Linux scores.
Experimental flags remain disabled by default. Every new hypothesis needs its
rationale, exact flags, resources, fresh seeds, diagnostic/safety gates, selection
rule and stopping rule saved before testing. Count failures and negative results.
Stop for review on integrity, infrastructure, clock or provenance errors; a repair
uses a new version/output and fresh validation, never a silent reroll.

Complete all eligible 24-game balanced-color screens in a cohort before selecting
at most one candidate. Advancement requires at least 15 points, zero forfeits on
either side and clean clocks/provenance. Confirmation uses 100 fresh games with
unchanged binary/flags/model, at least 60% points and paired 95% interval lower
bound above 50%. Changes require fresh confirmation seeds. Separate independent
replication and other-opponent checks precede a default proposal.

Analyze meaningful losses and representative wins from each player's private
observation history. Referee truth is for post-decision audit only. Learned models
need authentic private-history data, grouped train/validation/test splits and a
predeclared offline gate. Prediction gains, safety scores and partial game scores
are not proof of general strength.

## Current work at the repository handoff

November 18 — The first-move/continuation crossover on Sketch5 is closed. All
eight pilots ended legally. The integrity check assumed the release manifest and
launch log used the same display label. The hash-pinned v5 launcher explains the
difference. Threat Reply also hit one internal commitment deadline and submitted
a legal saved move. The zero-internal-error pilot gate failed independently.
Retain all eight results and 248 unplayed branches. See
docs/paired-private-consequences-2026-11-18.md and the coordinator entry
continuationCrossover20261118. The retrospective one-ply comparison of leaf
scales on 22 supported RC4 final turns changed only the known Kxc7/Ka7 example.
See docs/memory-growth-match-results-2026-11-18.md. Frozen v5 remains selected.

November 18 — All 256 exchange continuations closed. All 17,793 plies and 512 exits verified. One preserved legal v5 search checkpoint exceeded its internal commitment budget by 7 ms, failing the official zero-error gate, with no forfeit. The learned selector scored 46.5/124 versus 42.5/124 for native from the same 31 origins, paired gain +3.23 percentage points (95% −2.42 to +9.68). The two-ply material gain reversed by six plies. A separate 80-position audit found 32 roots supported 79 actual v5 replies, the full draw 80. Models of defender visibility (219 test decisions) and moving-piece origin (195 test decisions, 24 Sketch5 CPU workers) both missed their forecast gates. No playing candidate advanced. See docs/learned-exchange-choices-2026-11-18.md, docs/defender-reply-support-2026-11-18.md and coordinator exchangeChoice20261118. Both remote studies are closed.

November 18 — Exchange-choice branches are running on Sketch5. The four pilots passed and 19/256 branches had closed at the last fetch. A separate transfer test across 200 private forecasts gave capture-probability Brier errors of 0.151 learned, 0.227 opponent base rate and 0.532 material-greedy. The new learned two-ply comparison sealed 10 switches across 31 held-out positions before nonpilot returns were opened. Check sketch5-exchange-choice-2026-11-18-v1 and coordinator exchangeChoice20261118, then run the registered terminal audits. The submission remains frozen v5. See docs/learned-exchange-choices-2026-11-18.md.

November 18 — The private-continuation study closed with 159 timely board pairs on six completed positions, 33 already-terminal histories and no changed moves. The other three positions failed a raw en-passant field comparison. A separate audit verified legal moves and both private views agreed in all ten mismatching endpoints. No strength games qualified. Read docs/private-survival-witness-2026-11-18.md and coordinator privateSurvivalWitness20261118.

November 18 — Early Solve 128 RC1 closed. All 56 games passed audit. At 180+2 it scored 14.5/24 against frozen v5 and 12/24 against matched RC4, below the 15-point thresholds. The eight-root solve prepared 1,807 checked policies in normal games and none was needed for publication. All 15 candidate emergencies had empty current beliefs. Keep frozen v5 as the submission checkpoint. See coordinator earlySolve20261118, docs/early-solve-128-2026-11-18.md and docs/frozen-v5-survival-value-2026-11-18.md.


November 18 — Selective Children RC1 closed on Sketch5. Its median child evaluation was 1.56× faster across 24 private families. It scored 1/4 against v5 and 0/4 against RC4 in short-clock safety, with zero forfeits and 16 candidate emergencies on nonempty beliefs. All 16 preceded the new descendant evaluator. No normal games qualified. The separate eight-root material preview also failed its development gate. Read docs/selective-child-evaluation-2026-11-18.md and coordinator selectiveChildEvaluation20261118. Frozen v5 is the submission checkpoint.

November 18 — Memory Growth 128 RC4 closed on Sketch5. All eight safety and 48 normal games passed audit. It scored 12/24 against frozen v5 and 10.5/24 against its matched 128-root parent with a node limit. Neither cell reached 15/24. The candidate peaked at 42,056 nodes and 248.1 MiB of sampled bot RSS, with zero memory freezes. The separate solver-cost diagnostic closed with 21/24 measured positions and three integrity-check failures. The measured median whole-tree equilibrium share was 15.8%, below the 50% development trigger even at the missing-data upper bound. Keep v5 as the submission checkpoint. See docs/memory-growth-match-results-2026-11-18.md and coordinator memoryGrowth20261118 and solverCostProfile20261118.

November 18: Memory Growth128RC4 fresh games DISPATCHED: sketch5-fast-material-games-2026-11-18-v1,
supervisor203955. Check this job and coordinator memoryGrowth20261118; never
duplicate or upload sources while it owns the lock. Exact material optimization
passed15,808native-child comparisons,80private decisions and standalone wire;
paired material path3.689x faster, independent177pins/248seals review passed.
Eight30+0.5safety gate24normal games versus frozenv5 and24versus the same repair
with a node limit. Up to48disjoint4CPU lanes; source and compute locks held.
No strength claim yet. Preserve all earlier failed safety cohorts; no default
or upload changes. Automations paused, goal active/unachieved.

November 18: Exact material seeding qualification is RUNNING on Sketch5, job
sketch5-fast-material-qualify-2026-11-18-v1, supervisor174911. Three of five
private-history groups passed; check the exact job before any action. No source
upload or duplicate launch while it owns the lock. Native-child equivalence
and speed gates passed; full review is still pending. Read docs/memory-growth-fast-seeding-2026-11-18.md.
RC3 eight safety games closed7/8points but failed9unchecked-emergency rows; no
normal games. Keep defaults/frozenv5 unchanged and automations paused. Goal
active/unachieved. Independent reviewer is benchmarks/compiled_reach/fast_material_review.py.

November 18: Memory Growth128RC3 safety CLOSED / FAILED:7/8points, zero actual
forfeits, but nine nonempty-belief unchecked emergency decisions in one game.
No normal games ran. The exact fast-material seeding optimization is registered
for remote qualification, not yet dispatched. Read docs/memory-growth-fast-seeding-2026-11-18.md
and coordinator memoryGrowth20261118. Preserve all failed cohorts and retired
normal seeds. Frozenv5 unchanged; automations paused; goal active/unachieved.

November 18: Memory Growth 128 RC3 is running in the fresh gated study
sketch5-bootstrap-complete-games-2026-11-18-v1 (supervisor 127435). Check remote
status and coordinator memoryGrowth20261118 before acting; never duplicate it.
Seventy diagnostic decisions plus standalone wire passed, followed by an
independent review of 164 pins and 217 seals. This adds measured-memory growth
and bounds both root and uncovered-world baseline initialization before the first
checked policy. The matched parent has the same initialization repair and keeps
its node limit. Eight safety games gate 24 normal games versus frozen v5 and 24
versus that parent. Up to 48 disjoint four-logical-CPU game lanes are permitted.
Both earlier safety cohorts remain failed (2/8 points each, no actual forfeits,
respectively two and one nonempty-belief unchecked emergencies). No normal games
ran in them. Read docs/memory-growth-complete-initialization-2026-11-18.md.
No default or upload change. Both automations stay paused. The user resumed goal
mode; the top-five objective is active and unachieved.

November 18: Memory Growth 128 RC1 closed after eight safety games: 2/8 points,
zero actual forfeits, but two nonempty-belief emergency decisions failed audit.
No normal games ran. Read docs/memory-growth-initialization-repair-2026-11-18.md.
The separate bounded-initialization repair keeps all 128 roots, limits optional
initial Stockfish work to half the remaining search time, and seeds unfinished
roots with existing material values. Memory Growth 128 RC2 and the matched
node-limited parent passed 48 qualification decisions plus the wire check and
an independent review of 154 pins and 151 seals. The fresh 56-game job is now
running: sketch5-bootstrap-growth-games-2026-11-18-v1. Check coordinator
memoryGrowth20261118 and remote status before acting. Eight safety games gate
48 normal games; no duplicate launch or resumption of the failed cohort.
Defaults, upload status and paused automations remain unchanged. Goal mode is
paused; this explicit foreground task is authorized.

November 18: User explicitly authorized measured-memory anytime128 and an audit of frozenv5. Read docs/memory-growth-and-v5-audit-2026-11-18.md and coordinator memoryGrowth20261118. QualificationV3 uses an unchanged GrowthRC3-derived candidate; V1 startup timeout and V2 harness environment failure remain preserved. No strength games until qualification passes. No default/upload. Goal mode was explicitly paused; this is the new foreground task, and automations stay paused.

November 18: User requested deeper review of the compute-scaling interpretation.
Completed passive archive comparison and aggregation of all200 Wide/v5 normal-game
player traces. See docs/compute-scaling-interpretation-2026-11-18.md and coordinator
computeScalingInterpretation20261118. Wide changes allocation under the same8192
node ceiling; full-width nodes/root237vs62, not an isolated more-compute test.
Controlled same-root deadline refinement already gave608to10981passes with0/16
move changes; growing-tree screens12.5/24vs v5 and13/24vs fixed are inconclusive,
not proven regressions. Compact encoder improved predictions vs its slower
identical target. Preserve failed admission decisions without overstating them.
No new job/implementation/default/upload. Previous goalturn and this audit made
progress; full top-five goal remains active/unachieved, automations paused.

November 18: Compact Current-policy encoder V1 is CLOSED. Exact computation
qualified:1.566x/1.608x median speedup, unchanged probabilities/trajectories.
All320 three-second chains completed;2,716 selected histories independently
replayed. Compact models completed558/560 sweeps vs originals352/359; hidden
Brier .28108/.26488 vs uniform .28080. Both regress empty-square prediction;
model1 also fails overall/risk gates. Inference cohort FAILED; no integration,
strength games or checkpoint promotion. Read docs/current-prior-compact-results-2026-11-18.md
and coordinator currentPriorCompact20261118. Local review passed206pins/677seals.
Supervisor4111288 completed07:32:43UTC and was verified absent before fetch;
source/compute ownership released. Preserve the qualified optimization and failed
cohort. Next is DESIGN ONLY: diagnose finite-chain mixing and initialization;
no successor protocol/job. Frozenv5 unchanged, automations paused, goal active
and unachieved. This turn made implementation/experiment/audit/history-analysis progress.

November 18: Compact Current-policy encoder V1 is DISPATCHED. Upload receipt
verified93 files before launch. Job sketch5-current-prior-compact-2026-11-18-v1;
read coordinator currentPriorCompact20261118 and its registered execution plan.
Remote worker owns pinned sources and compute. No duplicate launch or source
upload. Qualification and fixed-work parity precede conditional320 matched-clock
chains; all audits precede any inference claim. Frozenv5 unchanged; goal active.

November 18: Compact Current-policy encoder V1 is REGISTERED, not yet dispatched.
Read docs/current-prior-compact-execution-2026-11-18.md and coordinator
currentPriorCompact20261118. Exact feature/probability/trajectory parity precedes
fixed-work speed checks on16 late cases; conditional320 three-second chains
compare uniform,old and compact versions of two unchanged models. No histories
are merged. No new checkpoint,automatic games or promotion. Prior learned PGAS
failure preserved. Upload must complete before launch. Frozenv5 unchanged;
automations paused; goal active/unachieved.

November 18: Learned history targets with PGAS V1 are CLOSED; both models
failed development advancement. All 192 chains and 16 paired audits completed.
Hidden Brier uniform .26175 versus priors .27372/.27034; occupied and king
metrics improved but empty-square and immediate-risk error worsened. Learned
arms completed 346/364 sweeps versus 903, with identical three-second caps.
All 1,613 selected histories and 198 pinned inputs passed independent audit.
Read docs/particle-gibbs-prior-results-2026-11-18.md and coordinator
particleGibbsPrior20261118. Supervisor 4075648 completed at 07:15:24 UTC and
was verified absent before fetch; source/compute ownership released.
No retries, gate relaxation, integration or strength games. Next DESIGN ONLY:
compute the frozen Current predictor's sufficient private inputs without
replaying irrelevant historical menus/memory, with exact output/trajectory
parity required. See docs/current-prior-sufficient-input-design-2026-11-18.md.
No successor protocol/job. Frozen v5 and paused automations unchanged;
goal active/unachieved. This turn made implementation, experiment, independent
audit and concrete private-history analysis progress.

November 18: Learned history targets with PGAS V1 are DISPATCHED under supervisor
4075648; upload completed successfully. Read benchmarks/plans/sketch5-particle-gibbs-prior-2026-11-18-v1.json,
docs/particle-gibbs-prior-design-2026-11-18.md and coordinator particleGibbsPrior20261118.
The new isolated adapter keeps the qualified full-suffix kernel and compares
uniform versus both unchanged Current model priors on 16 consumed ply-48
positions with existing valid references. Exact small-posterior and independent
replay checks precede 192 matched-clock chains and post-seal king-risk audits.
Both learned seeds must pass; no retries, games or automatic promotion.
Remote worker owns source/compute; do not duplicate or change pins. Frozen v5 unchanged;
automations paused; goal active/unachieved.

November 18: Particle Gibbs trajectory rejuvenation V1 is CLOSED; mechanics
passed, development advancement failed. All 128 chains and 16 paired audits
completed. Exact full-suffix ancestor updates changed earlier histories and
reduced hidden-piece Brier by 2.7%, but distinct placements rose only 0.94%
versus the required 25%. All 8,950 selected outputs passed replay audit.
Read docs/particle-gibbs-results-2026-11-18.md and coordinator particleGibbs20261118.
Supervisor 4004391 completed at 06:56:55 UTC and was verified absent before fetch.
Ownership released; no reroll, gate relaxation, integration or strength games.
Concrete cases still miss castled kings despite many legal compatible paths.
Next DESIGN ONLY: review existing learned prior results and distinguish target
quality from finite-chain mixing. No successor protocol/job. Frozen v5 unchanged;
automations paused; goal active/unachieved. This turn made implementation,
experiment, independent audit and game-history analysis progress.

November 18: Particle Gibbs trajectory rejuvenation V1 is DISPATCHED under supervisor
4004391; upload completed successfully. Read benchmarks/plans/sketch5-particle-gibbs-2026-11-18-v1.json,
docs/particle-gibbs-development-2026-11-18.md and coordinator particleGibbs20261118.
The isolated component compares fixed-ancestor PG with full-suffix MH-PGAS.
Exact transition-matrix and chess contracts precede 128 matched-clock chains
on 16 consumed archived positions, then sealed independent audits. It requires
a valid reference history and is not an empty-belief recovery or strength test.
Remote worker owns pinned source and compute; no duplicate/reroll,
playing integration or automatic games. Frozen v5 and automations unchanged.

November 18: Proof sharing with retained histories V2 is CLOSED / FAILED
usefulness. All 88 filters and 44 paired audits completed; integrity, clock and
memory passed. Supported forecasts233to242/393; late95to99/219. Hidden-piece
Brier .23291to.23198 versus frozenv5 .22306; king prediction regressed against
retention alone. Local audit verified506pins/4516sealed artifacts. Read
`docs/proof-retention-history-results-2026-11-18.md` and coordinator
`proofRetention20261118`. Supervisor3927774 completed06:34:31UTC, verifiedabsent
beforefetch. Ownershipreleased; do not rerun/relaxgates or launchstrengthgames.
Three concrete histories show small-sample collapse despite many proofhits.
Next DESIGN ONLY: regenerate diverse compatible histories before collapse;
reviewpreviousreconstruction/rejuvenationwork. No successor protocol/job.
Frozenv5unchanged; automationspaused; goalactive/unachieved. This turn completed
implementation, experiment, audit andgame-historyanalysis, notstatus-onlywork.

November 18: Proof sharing with retained histories V2 is DISPATCHED under
supervisor 3927774, job sketch5-proof-retention-histories-2026-11-18-v2. Read
its registered protocol, docs/proof-retention-history-execution-2026-11-18.md
and coordinator proofRetention20261118. The upload completed and no live prior
worker was present before launch; the new worker acquired the compute slot.
Composition qualification precedes 88 matched filters over 44 archived private
histories, then 44 independent paired audits. Both arms retain histories; exact
contradiction sharing is the sole intervention. No automatic games or promotion.
V1 stopped before build on a missing local-only audit input; failure and source
archive are preserved. V2 supplies explicit audit aliases and fresh diagnostic
seeds. Remote worker owns pinned source/compute; do not upload changes, duplicate
stages or overwrite partial evidence. Frozen v5 unchanged; goal unachieved.

November 18: Proof-sampler mechanics V3 is CLOSED / PASSED. Supervisor 3814267
completed at 06:04:27 UTC and was verified absent before fetch. Read
`docs/proof-sharing-sampler-results-2026-11-18.md`, its V3 protocol and coordinator
`proofSampler20261118`. The isolated corrected kernel passed 24 case/prior
comparisons, 48 extension streams, 35,332 independent path checks and the new
1,024-draw source-accounting contract plus 16 deletion-mutation cases. Frozen V2
failed the negative control as intended. Local artifact review verified 200 pins
and 81 sealed files. All older failures/rejections remain preserved. Source and
compute ownership are released; do not rerun the completed qualification.
Next is DESIGN ONLY: same-clock real-history comparison, retention held fixed,
with proof sharing as the sole intervention. See
`docs/proof-retention-history-design-2026-11-18.md`. No successor protocol, roster,
seeds or job yet. No playing integration or automatic games. Frozen v5 unchanged;
goal active/unachieved, automations paused.

November 18 at05:34UTC: Proof sampler V2 remains RUNNING original audit under
supervisor3750146, but code review INVALIDATES it regardless of its finite-
sample gate. See docs/proof-sampler-source-accounting-2026-11-18.md: silently
skipping a sampled known-zero source biases emitted importance weights. With
equal live/zero mass1+1 it yields expected1.5rather than1. A correction must
emit that zero trial, then remove its source only after acknowledgment; index
changes invalidate the deferred deletion. No native repair applied yet.
benchmarks/proof_sampler/source_contract.py is newly authored, UNREGISTERED/
UNTESTED, outsideV2pins:512conditional draws/prior plus frozenV2negative control
are proposed forfreshV3. Do not launch yet. First wait forV2terminal, fetch and
preserve source/evidence; remote worker still owns pinned source. OriginalV1
recorder failure preserved. All24V2caseworkers closed, independent audit was
running atlastcheck. Frozen v5 unchanged; no newgames/default/arena upload.
This turn implemented/ran substantive mechanics, found recorder and probability
accounting flaws; goal remains active/unachieved, not blocked.

November 18: Proof-sharing sampler mechanics V2 is DISPATCHED, supervisor3750146.
Read benchmarks/plans/sketch5-proof-sampler-mechanics-2026-11-18-v2.json,
docs/proof-sharing-sampler-design-2026-11-18.md and coordinator proofSampler20261118.
V1failed result serialization after test assertions:22case logs failed on
tuple-key JSON snapshots,2closed; preserve sourcearchive/failure receipt. V2
repairs the recorder, adds a process-group watchdog, keeps native unchanged
and uses fresh random seeds.24case/prior pairs,48extension streams. No games.
Worker owns sources/compute; do not upload changed sources or duplicate.
Frozen v5 unchanged; goal active/unachieved.

November 18: Proof-sharing sampler mechanics V1 is DISPATCHED, supervisor
3526534, job sketch5-proof-sampler-mechanics-2026-11-18-v1. Read its protocol,
docs/proof-sharing-sampler-design-2026-11-18.md and coordinator proofSampler20261118.
Build passed and initial cases are closing.24case/prior pairs,48observation
extension streams; no automatic games/integration. The worker owns source and
compute; do not upload changed sources or duplicate. Frozen v5 unchanged;
128root/608confirmation44/100was not an upgrade. Goal active/unachieved.

November 18: Proof-sharing sampler mechanics V1 is REGISTERED; upload pending.
Read benchmarks/plans/sketch5-proof-sampler-mechanics-2026-11-18-v1.json,
docs/proof-sharing-sampler-design-2026-11-18.md and coordinator proofSampler20261118.
24case/prior pairs,48cross-observation streams; exact structural certificates,
source proposal renormalization and independent Python weights/path audits.
No playing integration or automatic games. Await terminal successful upload
before dispatch; never duplicate a running/completed job. Frozen v5 remains
selected; wider128/608 confirmation scored44/100and did not qualify.

November 18 at05:03UTC: Carried-history comparison V2 is CLOSED / FAILED
coverage and prediction; all48filters completed and independent audit passed.
Read docs/carried-history-comparison-results-2026-11-18.md, same-name protocol
and coordinator carriedHistoryComparison20261118. Current193/199vs192/199;
supported107vs122; late46/104vs44/104. HiddenBrier retained.26077vsrebuilt.27923
andnative.23173; conditional late-current remains worse than native. No games.
386pins/2254sealed files verified. Supervisor2083185completed04:55:55UTC,
absentverified before fetch; sourceownerreleased. V1launch-orderfailure before
runner import preserved. Three inspected histories show retention benefit but
collapse toone/zero hypothesis;35–72percent of full-menu rejection records
repeat previously disproved state/depth/repetition contexts. Next DESIGN ONLY:
share exact impossibility proofs across proposals, preserving target/proposal
weights and suffix semantics; do not prune low-probability states. Prior rules
cache/lookahead already tested; inspect reports toavoidduplication. No successor
protocol/seeds/implementation/job. Frozenv5unchanged, automationspaused,
goalactive/unachieved. This goalturn made implementation/experiment/analysis progress.

November 18 at04:54UTC: Carried-history comparison V2 is RUNNING, supervisor
2083185, job sketch5-carried-history-comparison-2026-11-18-v2. Read same-name
protocol, docs/carried-history-comparison-design-2026-11-18.md and coordinator
carriedHistoryComparison20261118. Fresh24release-versus-Auxiliary private
histories,48retained/rebuilt filters, same qualified bankbinary/model/clock.
Preflight passed;10filters closed at latest live check. Source/compute owner
is remote worker; do not upload/change owned source or duplicate. V1 exited2
before runner import because dispatch preceded upload completion; preserve
results/local-carried-history-dispatch-failure-2026-11-18-v1.json. V2 candidate
unchanged, roster unplayed, fresh diagnostic/sampling seeds, successful terminal
upload receipt verified before launch. No games/default/upload changes.
Goal active/unachieved; prior goalturn was status-only, this turn implemented
and dispatched substantive inference comparison. Frozenv5 retained.

November 18 at04:38UTC: Carried-history bank V1 is CLOSED / PASSED mechanics.
Read docs/carried-history-bank-results-2026-11-18.md, same-name protocol and
coordinator carriedHistoryBank20261118.24case/prior comparisons,96cross-
observation streams,9836independent carried-path checks,272743single-operation
interruption boundaries and352old-API parity draws passed.184pins/102sealed
artifacts verified. Supervisor1314872completed00:39:31UTC, absentverified
04:37:30UTC after user reconnected; no restart. Source/compute owner released.
Next: design/register fresh same-clock retained-bank versus rebuilt-sample
history comparison; prior24completionstreams are consumed. No successor
protocol/seeds/job, real-history qualification, games or playing integration.
Frozen v5 remains submission;128root/608package scored44/100and is not an
upgrade. Goal active/unachieved, automations paused. This goal turn implemented
and completed a substantive retention component with independent validation.

November 18: Carried-history bank V1 is DISPATCHED under supervisor1314872,
job sketch5-carried-history-bank-2026-11-18-v1. Read same-name protocol,
coordinator carriedHistoryBank20261118 and docs/carried-history-bank-design-2026-11-18.md.
It retains completed empirical importance trajectories and partial successor
scans across new observations. Unequal cohorts share global weight scale; zero
trials remain in the denominator.24case/prior pairs and96cross-observation
streams qualify mechanics only. No fresh histories or games automatically.
Do not upload/change owned source, duplicate or reroll. Frozen v5 unchanged.
The user asked about128roots/608: the packaged Wide Refinement scored15/24then
44/100, zero forfeits; it is not a stronger submission. Deadline-driven variant
has16private-position checks, no strength matches. Continue active goal research.

November 18 at 00:22 UTC: Persistent bridge real-history V2 is CLOSED / FAILED
coverage and prediction. All48filters completed;370pins/776sealed files passed
independent audit. Read docs/persistent-frontier-history-results-2026-11-18.md
and coordinator persistentBridgeHistory20261118. Supported forecasts113/216to
134/216, late54/120; current211/216. Five missing forecasts retained in primary
loss. Late-current prediction also regressed, so this is not merely a penalty
artifact. No games/integration. Retention audit finds99archived query draws from
older endpoints across21streams; old extensions counter's4is not all resumption.
Supervisor1178581completed00:16:06UTC, absentverified00:22:14UTC. No duplicate,
reroll or new job. Next DESIGN ONLY: carry completed weighted sample histories
forward with correct cross-batch accounting; currently only exact pending work
and one in-flight sample persist. No successor protocol/seeds/implementation.
Frozen release unchanged, automations paused, goal active/unachieved. This turn
completed real-history analysis and documented the next architectural question.

2026-11-18T00:14:11.091400+00:00: Persistent bridge history V2 is DISPATCHED under
supervisor1178581, job `sketch5-persistent-bridge-histories-2026-11-18-v2`.
Read same-name protocol/coordinator persistentBridgeHistory20261118. V1 failed
input checking before any preflight/filter because a historical audit was
local-only. V2 supplies byte-identical audit as local input, preserves unchanged
controller/binary and original unplayed roster, uses fresh diagnostic seeds.
Failure receipt results/local-persistent-history-dispatch-failure-2026-11-18-v1.json.
48matched filters, no automatic games/integration; do not duplicate, reroll or
upload/change owned source. Frozen release unchanged, automations paused.


2026-11-18T00:11:52.952322+00:00: Persistent bridge real-history V1 is DISPATCHED under
supervisor1168363, job `sketch5-persistent-bridge-histories-2026-11-18-v1`.
Read same-name protocol and coordinator persistentBridgeHistory20261118.
48filters compare exact enumeration versus half-exact/half-completion within
the same total allowance, through80plies on24new-to-series archived frozen-v5
streams. Qualified native binary unchanged. Child inputs exclude native roots
and referee truth; all query samples are archived before scoring. Do not upload
or change owned source, duplicate or reroll. No automatic games/integration.
Frozen release unchanged, automations paused, top-five goal active/unachieved.


2026-11-17T23:59:37.561542+00:00: Persistent bridge mechanics V1 is CLOSED / PASSED.
Read docs/persistent-frontier-bridge-results-2026-11-17.md and coordinator
persistentBridge20261117.24case/prior pairs,22528fixed-N draws,288paired
cross-observation trials,10968single-service boundaries and352legacy/static
parity draws passed.96stale unread publications were extended before readout.
Independent Python rules verified paths/global weights; local archive audit
verified175pins/100sealed files. Supervisor1126808completed23:56:31UTC and
was absent23:57:37UTC; source/compute free. No current jobs, games or actor
integration. Next: fresh real-history cost/prediction gate at identical total
belief allowance. No successor protocol/seeds/job yet. Frozen v5 unchanged,
automations paused, top-five goal active/unachieved. This turn made concrete
implementation/completed-experiment progress.


2026-11-17T23:52:45.574511+00:00: Persistent bridge mechanics V1 is DISPATCHED under
supervisor1126808, job `sketch5-persistent-bridge-mechanics-2026-11-17-v1`.
Read same-name protocol and coordinator `persistentBridge20261117`. The opt-in
component retains sampled hypothesis progress across observation appends and
exact-parent compaction, with global log-likelihood accounting.24case/prior
pairs,288paired cross-observation trials and static fixed-N/parity checks.
Do not upload/change owned source, duplicate or reroll. No automatic history
forecasts/games/integration. Frozen release unchanged; automations paused.


November 17 at 23:43 UTC: Frontier-bridge mechanics V1 is CLOSED / PASSED WITH
A REPORTING CORRECTION. Read docs/frontier-bridge-results-2026-11-17.md and
coordinator frontierBridge20261117.96comparisons,94208weighted trials and66076
interruption boundaries passed independent Python-rule audit.167pins/238sealed
artifacts verified. The recorded distinct field includes inserted zero-weight
reference keys; corrected maximum sampled support870, not4612. The correction
is explicit and does not affect probability/path/gate results. Preserve all
originals; successor runner/reviewer must use sums.get(key,0). Supervisor1095792
completed23:38:49UTC, absentverified23:39:15UTC; source/compute free. No actual
history qualification, games or playing integration. Next is DESIGN ONLY in
docs/persistent-frontier-bridge-design-2026-11-17.md: retain sampled paths across
new observations and parent normalizations with correct global probability
scales. No successor implementation/protocol/seeds/job. Frozen v5 unchanged,
automations paused, top-five goal active/unachieved. This turn made concrete
implementation and completed-experiment progress.

November 17 at 23:27 UTC: Endpoint-first history V1 is CLOSED / FAILED
USEFUL-COVERAGE AND GAIN. All48filters finished; independent local audit verified
259pins/462sealed artifacts. Read docs/endpoint-first-history-results-2026-11-17.md
and coordinator endpointFirstHistory20261117. Current support122/170to169/170,
but informative support102to101; all47new current queries contain one projected
board and have worse hidden-square/king forecasts than native v5. No memory
stops, resource/provenance errors or games. Supervisor1055839completed23:18:48UTC,
absentverified23:23:10UTC. Source/compute free. Next question: continue completing
alternative current paths throughout the deadline, with probability accounting;
no successor implementation, protocol or job yet. Do not rerun failed histories
or treat nonempty support as a passed gate. Frozen release unchanged, automations
paused, top-five goal active/unachieved. Deadline-driven search and retention
limits are documented in docs/deadline-driven-search-2026-11-17.md.

2026-11-17T23:16:50.215167+00:00: Endpoint-first history V1 is DISPATCHED under supervisor
1055839, job `sketch5-endpoint-first-histories-2026-11-17-v1`; same-name
protocol, runner `benchmarks/endpoint_first/histories.py`, coordinator
`endpointFirstHistory20261117`. Compare mass-priority vs catchup schedule at
identical model/retirement/clock/memory on24fresh private streams (48filters).
Record pending depths and first observed current-support latency; charge extra
index/readout cost. Endpoint-first mechanics passed192comparisons,24default-off
parent pairs and714763boundaries; report `docs/endpoint-first-mechanics-2026-11-17.md`.
Do not upload, duplicate or change owned source while active. No automatic games
or integration. Frozen v5 unchanged; automations paused; goal active/unachieved.

2026-11-17T23:10:24.974646+00:00: Endpoint-first mechanics V1 is DISPATCHED under supervisor
1041838, job `sketch5-endpoint-first-mechanics-2026-11-17-v1`. Same-name
protocol; runner `benchmarks/endpoint_first/study.py`; coordinator
`endpointFirst20261117`. New schedule5selects deepest/highest-mass pending work
only while current support is empty, then returns to mass priority; existing
oldest-service fairness unchanged.192fresh exact-reference comparisons plus24
paired default-off checks against frozen parent; phase audit on every boundary.
Do not upload, duplicate or modify owned source. No automatic histories/games.
Frozen v5 unchanged, prior failed histories retained, automations paused.

November 17 at 23:05 UTC: Quiescent-frontier history V1 is CLOSED / FAILED
COVERAGE. All48filters completed;245source pins/472sealed files independently
audited. Read `docs/quiescent-frontier-history-results-2026-11-17.md`. Current
informative beliefs118/175versus119/175control; memory stops4to0and peakRSS
2019to1385MiB. Operational/predictive gates pass, coverage/gain fail. Supervisor
958582completed23:00:08UTC, absentverified23:00:53UTC; source/compute free.
Next bounded hypothesis is DESIGN ONLY in
`docs/current-endpoint-first-design-2026-11-17.md`: catch up one compatible
current endpoint before returning to global mass priority, preserving all pending
work and existing fairness. No implementation/protocol/seeds/job yet. Require
fresh mechanics and private-history gates before integration; do not rerun failed
traces or relabel conditional forecasts as strength. Frozen v5 and all failed
studies retained, automations paused, top-five goal active/unachieved. This turn
made progress through completed experiments, audit and concrete backlog analysis.

November 17 at 22:58 UTC: Quiescent-frontier history V1 is DISPATCHED under
supervisor958582, job `sketch5-quiescent-frontier-histories-2026-11-17-v1`.
Read same-name protocol, coordinator `quiescentFrontierHistory20261117` and
`docs/quiescent-frontier-history-design-2026-11-17.md`. Forty-eight filters on24
fresh private streams compare old barrier vs qualified quiescent retirement;
both use the same measured-memory controller, prior and clock. Eight projection
and eight capacity-denial checks precede forecasts. No automatic games/integration.
Do not upload or modify owned source, duplicate or reroll. Frozen v5 unchanged;
automations paused, top-five goal active/unachieved.

November 17 at 22:54 UTC: Quiescent-frontier mechanics V1 is CLOSED / PASSED.
All168comparisons,211072service boundaries and24delayed-recreation cases passed
the independent Python-rule audit. Local receipt verifies149pins/223artifacts;
read `docs/quiescent-frontier-results-2026-11-17.md`. Supervisor943079completed
22:52:56UTC and was absent22:53:07UTC; source/compute ownership is free. Largest
final fixture support2708states; no real-history cost or strength claim. Next:
register fresh authentic-history comparison at matched model/time/memory. No
successor protocol/job, actor integration, game or upload is yet authorized by
this mechanics gate alone. Frozen release remains unchanged; automations paused.
Current goal remains active/unachieved. This turn completed experimental progress.

November 17 at 22:53 UTC: Quiescent-frontier mechanics V1 is DISPATCHED under
supervisor943079, job `sketch5-quiescent-frontier-mechanics-2026-11-17-v1`.
Read same-name protocol and `docs/quiescent-frontier-design-2026-11-17.md`.
Separate kernel reclaims only fully propagated interior objects; later arrivals
recreate them with new mass only. All168fresh exact-reference comparisons must
pass, including24delayed-recreation cases. No history cohort/games automatically.
Do not upload, duplicate or change owned source while active. Elastic-frontierV2
is CLOSED/FAILED coverage despite48clean filters; independent audit/report are
linked in coordinator. It resolved the same95/173queries as fixed capacity and
exposed64%quiescent historical storage. All failures and frozen release retained.
Automations paused; active top-five goal remains unachieved.

November 17 at 22:38 UTC: Elastic-frontier history V2 is DISPATCHED under
supervisor 911461, job `sketch5-elastic-frontier-histories-2026-11-17-v2`.
V1 failed source-input checking before any build/preflight/filter: a historical
audit existed locally, not on Sketch5. The byte-identical audit is now an explicit
local upload input; same controller/kernel, fresh seeds and private streams.
Failure receipt `results/local-elastic-frontier-dispatch-failure-2026-11-17-v1.json`.
Read V2 protocol/coordinator; do not upload, duplicate or reroll while active.
No playing integration or automatic games; frozen release remains unchanged.

November 17 at 22:35 UTC: Elastic-frontier history V1 is DISPATCHED under
supervisor 906555, job `sketch5-elastic-frontier-histories-2026-11-17-v1`.
Read same-name protocol, `docs/elastic-frontier-design-2026-11-17.md` and
coordinator `elasticFrontier20261117`. The qualified kernel is unchanged.
Controller compares fixed262144states versus measured-memory grants under
2GiBservice/4GiBprocess limits, same model/schedule/clock. Fresh projection and
forced-capacity preflights precede48filters on24 archived frozen-v5 streams.
Do not upload, duplicate or reroll while source is owned. No automatic games.
Previous48filterstudy remains FAILED coverage. Frozen release unchanged,
automations paused, top-five goal active/unachieved.

November 17 at 22:28 UTC: Weighted-frontier history V1 is CLOSED / FAILED
ADMISSION. Read `docs/weighted-frontier-history-results-2026-11-17.md` and
coordinator `weightedFrontierHistory20261117`. All 48 filters completed; 231 pins,
120 sealed files and arithmetic passed local audit. Informative coverage is
80/174 versus 78/174 control; 18/24 histories hit capacity. Prediction passes
on the informative subset, coverage/gain gates fail. No games or promotion.
Supervisor 881841 completed22:24:36UTC; absent verified22:24:52UTC. Source free.
Next hypothesis is DESIGN ONLY: explicit memory-accounted growth rather than a
fixed state count, with model/time/scheduling fixed. No new protocol/seeds/job.
Preserve all failed evidence; do not rerun these traces as validation. Frozen v5
unchanged, automations paused, top-five goal active/unachieved. This turn made
progress through completed experiments, independent audit and concrete stall analysis.

November 17 at 22:21 UTC: Weighted-frontier mechanics V3 is CLOSED / PASSED.
All 144 comparisons and 511,456 interruption boundaries passed the independent
Python-rule audit; local receipt is
`results/local-weighted-frontier-mechanics-review-2026-11-17-v3.json`.
V1/V2 checker timeouts remain failed qualifications; the kernel was unchanged
across all three. Capacity pause/resume preserves pending contributions/cursors.
Fixtures have at most 255 final states, so this does not qualify full-game scale.
Fresh history protocol `sketch5-weighted-frontier-histories-2026-11-17-v1`
is DISPATCHED under supervisor 881841. Runner `benchmarks/weighted_frontier/histories.py`
compares the old weighted DAG with the qualified preserving frontier on 24
archived frozen-v5 private streams (48 filters), with identical model, capacity
and original belief allowance. No playing integration or games are automatic.
Check coordinator and remote status before acting; do not upload while the
history worker owns source, duplicate its stage or reroll traces. Frozen v5 remains
selected, automations paused, goal active/unachieved.

2026-11-17T21:57:30.314973+00:00: Weighted-frontier mechanics V2 is RUNNING under supervisor
825103, job `sketch5-weighted-frontier-mechanics-2026-11-17-v2`. Same-name
protocol; runner `benchmarks/weighted_frontier/study_v2.py`. V1 FAILED after
60 complete comparisons and two 240-second checker timeouts; archive and receipt
`results/local-weighted-frontier-failure-review-2026-11-17-v1.json` preserved.
V2 keeps the kernel unchanged and losslessly delta-encodes evidence; every
service boundary is still checked. All fresh seeds/rule paths, eight pinned
lanes, 600-second diagnostic subprocess limit. No actor or history admission.
Do not upload source, duplicate or reroll. Frozen release unchanged; automations
paused. Top-five goal remains active and unachieved.


November 17 at 21:50 UTC: Fresh weighted-frontier mechanics V1 is RUNNING under
supervisor806851, job `sketch5-weighted-frontier-mechanics-2026-11-17-v1`.
Read same-name protocol, `benchmarks/weighted_frontier/`, and coordinator
`anytimePosteriorMass20261117`. Separate component: mass-prioritized successor
service, preserved increments/cursors, incremental completed-layer retirement,
capacity backpressure, and model-conditional unfinished-mass bounds. Ten fresh
fixtures x two priors x six schedules, four pinned lanes; independent Python
reference audits every service boundary. No actor integration, history cohort
or games. Do not upload sources, duplicate or reroll. The selected release and
prior failed exact-history study remain unchanged. Automations paused.


November 17 at 21:37 UTC: Weighted-history development V1 is CLOSED / FAILED
ADMISSION. Read `docs/native-weighted-history-results-2026-11-17.md`, same-name
protocol `sketch5-weighted-belief-histories-2026-11-17-v1` and coordinator
`nativeWeightedHistory20261117`. All48 filters finished;233pins/120sealedfiles
audited. Learned weights reduce hidden-piece Brier25.6%, king-location36.4% on
83 common complete queries. Both priors hit262144states in17/24streams; only
83/177native-live queries complete. Clock passes. Played-action risk gate fails
on false alarms; all queried played actions were actually safe, so detection of
positive hazards remains untested. Do not integrate/promote or reroll traces.
Supervisor764544 completed21:31:38UTC, absent verified21:34:48UTC. Source free.
Next design: `docs/anytime-posterior-mass-design-2026-11-17.md`; unqualified
read-only export `benchmarks/weighted_belief/mass_bounds.cpp` has NOT been built.
It needs a fresh registered exact-reference bound qualification before use;
no successor protocol/seeds/job. Bounds are model-conditional, not guarantees
about the true opponent, and floating-point tolerances need explicit treatment.
Frozen v5 remains selected. No games/default/upload changes; automations paused.
Top-five goal active/unachieved; this turn made implementation/experimental progress.

November 17 at 21:19 UTC: Native weighted-belief mechanics V1 is CLOSED / PASSED.
Read `docs/native-weighted-belief-mechanics-2026-11-17.md` and coordinator
`nativeWeightedBelief20261117`. All 144 comparisons (12 small fixtures, two
priors, six schedules) passed independent Python-rule reconstruction, including
31,946 one-successor pause boundaries. Independent local receipt verified 133
source/input pins and 198 artifacts. Supervisor 744846 completed 21:17:23 UTC
and was verified absent 21:18:28 UTC. Source/compute free; no duplicate/reroll.
The separate component preserves pending probability increments and cursors;
no main bot imports it. Maximum final fixture support was 209 states, so this
does not establish real-game cost, good opponent probabilities, recovery or
strength. Next: prospectively register authentic private-history cost/support/
prediction qualification before integration; no successor protocol/seeds/job.
Frozen v5 remains selected; no default change, games, promotion or upload.
Automations paused; top-five goal active/unachieved. This turn made progress.

November 17 at 20:58 UTC: Native Policy games V2 is CLOSED / FAILED ADVANCEMENT.
Supervisor 653171 completed 20:55:46 UTC and was verified absent 20:55:51 UTC.
All 56 games passed independent audit (975 pins, 112 startups), zero forfeits.
Normal scores 14/24 versus repaired Growth RC3 and 11/24 versus frozen v5; neither
reaches 15. No confirmation, promotion or upload. Read
`docs/native-policy-games-results-2026-11-17.md`, independent receipt
`results/local-native-policy-v2-final-review-2026-11-17.json` and material receipt
`results/local-native-policy-v2-material-review-2026-11-17.json`.
Both frozen repair packages remain valid research artifacts. Source/compute free.
The next architecture DESIGN ONLY is `docs/native-weighted-belief-design-2026-11-17.md`,
coordinator nativeWeightedBelief20261117: propagate mass on actual compatible
states with explicit pending contributions, preserving transpositions and pauses;
the prior 96-particle projection failed and must not be rerun/relabelled.
No implementation/protocol/fresh cases/seeds/job yet. Register before testing.
Automations remain paused. Top-five goal active/unachieved. This turn made
progress through completed experiments, audits and replay findings.


November 17 at 20:40 UTC: Native Policy games V2 is RUNNING under supervisor
653171, job `sketch5-native-policy-games-2026-11-17-v2`. Read its same-name
protocol and coordinator `preExpansionStudy20261117`. It compares qualified
Native Policy RC2 against qualified Growth RC3 and frozen v5, with the same
publication-order repair on both research arms. Eight fresh safety games use
131721301–302; 48 conditional normal games use 131721401–412, both colors.
Two complete 24-game cells must each reach 15 points with clean audits and zero
forfeits. Up to 24 pinned four-CPU lanes, four startup slots, 8 GiB per worker,
100 GiB aggregate. Do not upload, alter packages, duplicate or reroll while the
worker owns source/compute. Independent reviewer:
`benchmarks/compiled_reach/review_native_policy_matches_v2.py`.
V1's eight failed-cohort safety games stay preserved; none was replayed.
No automatic promotion, confirmation or upload. Goal active/unachieved;
automations remain paused.

November 17 at 20:35 UTC: Pre-expansion qualification is CLOSED / PASSED.
Read `docs/pre-expansion-publication-results-2026-11-17.md` and coordinator
`preExpansionStudy20261117`. All 40 diagnostic decisions, four paired forced
expansion interruptions and two standalone wires passed independent audit.
Original/default-off and enabled fixed-work search parity passed; the repaired
versions preserve a first completed pass that the originals lose on interruption.
Supervisor 635431 completed 20:33:26 UTC and is verified absent; source is free.
Frozen research archives are Growth 128 RC3 and Native Policy 128 RC2 under
`results/sketch5-pre-expansion-qualify-2026-11-17-v1/{growth,native}/`.
Receipt: `results/local-pre-expansion-qualification-review-2026-11-17-v1.json`.
No strength games, promotion or upload. Native Policy games V1 remain FAILED
after eight safety games; zero forfeits, one parent evaluator deadline, zero
normal games. Next authorized work: fresh safety and 24-game cells using BOTH
repaired packages and frozen v5. No successor protocol/job/seeds registered yet;
do not rerun old safety or qualified development cases. Automations remain paused,
the top-five goal remains active/unachieved, and this turn made experimental progress.

November 17 at 20:32 UTC: Native Policy games V1 stopped after all eight safety
games: 2.5/4 versus Growth RC2, 1.5/4 versus frozen v5, zero forfeits. One parent
decision reached its evaluator deadline with 860 current worlds and no saved
policy; safety correctly failed and no normal games launched. Supervisor 608975
exited at 20:22:40 UTC and was verified absent. Preserve every game and the failure
receipt `results/local-native-policy-safety-failure-2026-11-17-v1.json`.
The isolated publication-order repair is now in qualification under job
`sketch5-pre-expansion-qualify-2026-11-17-v1`, supervisor 635431. Read its protocol,
`docs/pre-expansion-publication-2026-11-17.md`, and coordinator
`preExpansionStudy20261117`. It moves existing completed-pass checkpoints before
cancellable expansion, on separate Growth RC3 and Native Policy RC2 packages.
Forty diagnostic decisions include original/default-off/fixed-work parity,
short-clock checks and four paired first-postpass expansion interruptions.
Both package wires must pass. No games are automatic. Do not upload while the
worker owns source/compute or reroll diagnostics. No release/default changes;
automations paused and goal active/unachieved. The earlier RUNNING entry is history.

November 17 at 20:21 UTC: Native Policy 128 RC1 is RUNNING under job
`sketch5-native-policy-games-2026-11-17-v1`, supervisor 608975, verified live
20:20:59 UTC. Read `docs/native-policy-publication-2026-11-17.md`, its same-name
game protocol, and coordinator `nativePolicyStudy20261117`. The opt-in package
retains Growth RC2's 128 roots, clock, required king checks and saved decisions,
but bypasses optional final material/catastrophe substitutions. Source defaults
remain off. Qualification passed 16 decisions, three controller interruptions,
default-off parity, unchanged fixed-work search and standalone package checks;
independent receipt is `results/local-native-policy-qualification-review-2026-11-17-v1.json`.
The runner owns source/compute locks. Do not upload or duplicate. Eight new safety
games precede two complete 24-game screens versus Growth RC2 and frozen v5;
both need at least 15 points and clean audits. No automatic promotion/upload.
The read-only reviewer is `benchmarks/compiled_reach/review_native_policy_matches.py`.
Automations remain paused and the top-five goal remains active/unachieved.

November 17 at 20:02 UTC: Anytime Growth RC2 V4 is CLOSED. All 48 normal games
and eight inherited safety games passed audit, with zero forfeits. Scores:
12.5/24 versus frozen v5 and 13/24 versus fixed-tree anytime; both miss 15 points.
Independent review verified 112 launches / 1,129 available pins. Candidate retained 702
checked decisions over 2,301 normal turns; 27 empty-belief emergencies. Fourteen of 16
losses ended with sampled danger; two ended empty. See updated
`docs/anytime-growing-search-2026-11-17.md` and coordinator anytimeGrowth20261117.
Supervisor 521766 completed 20:01:51 UTC and was verified absent 20:02:14 UTC. Do not
restart any stage, advance confirmation or upload/promote RC2. Source is free.
One posthoc rook trap shows the material heuristic overriding Qh5xd1 with
Nf5xg3; the actual board was present. The terminal-aware witness is archived,
not strength evidence. Next design only: evaluate completed solver policy
versus shallow material overrides with required king checks retained. No new
protocol, seeds or successor job registered. Automations remain paused;
active top-five goal is unachieved. This turn completed new experimental work.


November 17 anytime-search handoff: read docs/anytime-growing-search-2026-11-17.md
and coordinator anytimeGrowth20261117. Mac/Linux development diagnostics passed.
Publication qualification V3 passed its injected faults and package wire checks.
Games V1 failed on a missing input before games; V2 completed eight safety games,
all failing required king-check audit (zero forfeits), and launched no normal
games. Optional material checking consumed the first checkpoint's clock.
Quick-standby qualification V2 passed48 decisions/four faults and froze RC2.
Games V3 completed8 safety games without forfeits;7passed and1was rejected by a
stale8192-node assertion despite the preregistered262144 growth ceiling. Narrow
re-audit passed all8; no bot change or game replay. The V4 continuation protocol
benchmarks/plans/sketch5-anytime-growth-games-2026-11-17-v4.json imports the exact8
safety records and plays only the original48 unplayed normal games. Check its
same-name remote job and coordinator before acting; never duplicate. Required
king checks stay enforced; records distinguish king-checked policy from full
material/catastrophe commit. No default change or arena upload.
Do not launch obsolete protocols or rerun completed development diagnostics.

Use the newest dated entry in docs/research-status.md and the coordinator, then
verify live processes. Historical handoffs are not instructions to restart jobs.
November 14 handoff. The teacher collection, baseline fit and four-model reveal study are closed and independently audited. Both reveal candidates missed their registered development gate. See docs/private-reveal-fit-2026-11-14.md for the gameplay diagnosis and next learning hypothesis.

Latest handoff, November 14 at 01:16 UTC: streamingRolloutsStudy20261114 CLOSED /
FAILED diagnostic gate. Read docs/streaming-private-rollouts-2026-11-14.md and
the cross-game actionable addendum. All 24 authentic streams / 72 queries closed:
streaming completes 36 versus 22 cold, but only 2/24 late versus required 12.
33/36 available beliefs reach 32 rollout rounds. Independent review passed
74 source/input pins, 560 artifact hashes and 7,424 complete history replays.
No runtime, provenance or elapsed failure; missing support can occur even when
the sampled belief remains nonempty. Uniform past-action prior and analytic
continuation are diagnostic choices, not a coherent learned opponent model.
Exact supervisor 3110881 absent 01:15:50 UTC; no duplicate or successor launch.
Zero playing games, training, integration or release change. Next design is a
capable private-history policy with strong-policy teaching, matched continuation
values and optional bounded search. No next protocol or seeds registered.
Automations paused; top-five goal active/unachieved. This turn made progress by
completing and auditing a new experiment; it is not blocked.
Latest handoff, November 14 at 00:53 UTC: privateRolloutsStudy20261113 CLOSED / PASSED
synthetic component gate. Read docs/private-rollout-foundation-2026-11-13.md and
cross-game actionable addendum. V1 fixture visibility assertion failure preserved;
V2 uses fresh cases and filters actual root observations after placement. 24 cases,
72 sample seeds, 216 checkpoints; exact/private/reference parity, RMSE at 512 rounds=.02563,
p95 CPU at 512 rounds=2.719s. Independent review passed 18 source pins/80 artifact pins and 10,329
separately enumerated leaves. Zero training/playing games or release change.
Supervisor 3086428 absent 00:51:06 UTC;sourcefree. No failed neural model admitted.
Only permits separately registered authentic-history rollout diagnostic, not games.
Core private-policy rollout module is resumable and preserves both private contexts;
analytic continuation and zero cutoff reward are diagnostic, not whole-game values.
No successor job registered. Automations paused; top-five goal active/unachieved.
Latest handoff, November 14: shortContextPolicyStudy20261113 CLOSED / FAILED.
Read docs/short-context-policy-2026-11-13.md and the cross-game actionable addendum.
Eight fits completed; source/input/privacy contracts and independent audit pass.
480 fresh families, 46,810 private rows, 320 checkpoints. Clock removal passes
noninferiority; attention fails architecture and competence (post-opening top3
41–44%, loss 3–4% worse than small). CPU latency passes. Zero playing games,
no rollout/integration/default/release change. Supervisor 3018330 verified absent
at 00:28:49 UTC. Source is free; do not rerun these models or qualification cases.
Review: results/local-short-context-policy-review-2026-11-13-v1/review.json.
Next design only: exact small private-rollout action-value boundary before more
capacity changes; coherent policy/value learning remains the larger direction.
No successor protocol or job registered. Automations paused; goal active/unachieved.
Latest handoff, November14 at00:15UTC: restrictedRolloutPolicyStudy20261113 CLOSED.
Read docs/restricted-rollout-policy-2026-11-13.md. V2 fourmatchedGPUfits on256
newfamilygroups completed/audited; restricted lastmove+clock removal fails both
noninferiority and competence. Postopeningtop3 44–45%vs47–49%current; CPUcostpasses.
Zero rollout/playinggames; no modelselected/integrated. ClosedV2reviewpassed3798
sourcepins/861artifactpins/25272rows/160checkpoints/64forwardchecks. PreserveV1
ZIP-upload refusal andreviewer float32tolerancefailure; nofitsrerolled. Scientific
gatesunchanged. Exactsupervisor2980687absent00:08:19UTC. Sourcefree;releaseunchanged.
Nextdesignonly: retain explicit recent-action metadata instead of fullhistory;
isolateclockablation andpreserve history distinctions/repetitionruleinfo. No new
protocol/job/seeds. Do not reroll closed holdout. Goalactive/unachieved.
Latest handoff, November 13 at 23:51 UTC: historyCountStudy20261113 CLOSED.
Read docs/history-count-development-2026-11-13.md and the actionable cross-game
research addendum. Exact scalar counting passed acceleration: 2.012x fixed-work
speedup, exact semantics, 28/120 complete vs 18 expanded. Inference gate failed:
uniform 57/120, no late completions in any arm. All 120 cases/600 exports closed;
independent V2 review passed 174 pins, 9,280 paths and 435,971 weight entries.
V1 reviewer-only empty-generation KeyError preserved; no sampler rerun. Exact
supervisor 2950877 absent at 23:46:45 UTC; source free. No playing integration,
default or release change. Automations paused; top-five goal active/unachieved.
Technical counter is reusable in future registered studies, but guided short-window
reconstruction remains inadequate. Next designs require a new protocol: coherent
private rollouts with policy-matched values or decision-directed sampling. No new
job, seeds or successor registered; do not rerun closed cases as qualification.
Latest handoff, November13 at23:34UTC: historySpatialStudy20261113 CLOSED/FAILED
bothspatialofflinegates. Read docs/history-spatial-development-2026-11-13.md.
FourGPUfits/62041labels complete; testMSEadditive.829/.800 vs spatial1.346/1.593,
spatialMAE.888/.970>.5, CPUbatch6.02/7.38xfast but accuracyregressed62/99%.
Independentclosedreviewpassed3780pins/62041labels; original727teacherchecks.
Exact supervisor2932335 absent23:32:07UTC; no inference/game/integration/default.
Nextdesign: direct exactnative likelihood-count interface, avoiding all-child/FEN/
both-view materialization for a scalar potential. Preserve exactrules/repetitions/
denominator; require Python/nativeexpanded parity and equalclocktest. Unmeasured
speedup; no newprotocol/job. Do not reroll or extend failedmodel fits. Sourcefree,
release unchanged, automationspaused, topfivegoal active/unachieved. This turn
completed a new controlledexperiment and audit; progress, not blocker.
Latest handoff, November13 at23:30UTC: historySpatialStudy20261113 RUNNING.
Read docs/history-spatial-development-2026-11-13.md and protocol
benchmarks/plans/sketch5-history-spatial-2026-11-13-v1.json. Exact supervisor
2932335 verified live. FourmatchedGPUfits: additive/spatial eachtwofreshseeds,
same exact short-windowteacher/data24epochs; spatial usescandidate/contextdilated
convolutions. 188newfamilies exclude208previously selected; localinput/full-cached
paritypassed.32CPUlanescollection/cost/sampling,all4GPUs separatefitphase.
Use scripts/remote_history_spatial_status.py, neverduplicate oruploadwhilelive.
Conditional72querysix-arm inference only ifbothspatialseeds pass oldabsolute
accuracy/costgates plus10%MSEimprovement overpairedadditive. No games/default.
Closedreviewer prepared notexecuted. Priorstudies preserved; releaseunchanged;
automationspaused; goalactive/unachieved. No separateconditionaldispatch.
Latest handoff, November13 at23:24UTC: historySurrogateStudy20261113 CLOSED/FAILED
offline accuracy gate. Read docs/history-surrogate-development-2026-11-13.md.
V3 completed176collectiongames/61843labels and twoGPU24epochfits. TestMSE improves
59.71/55.92%, CPUbatch18.68/19.58xfaster, but logMAE.691/.704 >required.5.
No conditional sampler/integration/playinggames. Independent closed review passed
3770pins/61843labelrecords; original722exactteacher checks. Exact supervisor2917327
absent23:21:00UTC. V1timestamp/V2missing-input failures preserved, no rerolls.
Next design only: joint spatial candidate/context scoring vsadditive compression,
same teacher/target/horizon, new grouped data/twoseedcontrol. No successorprotocol
or job. Release unchanged; automations paused; goal active/unachieved. Sourcefree.
Latest handoff, November 13 at23:19UTC: historySurrogateStudy20261113 V3 RUNNING.
Read docs/history-surrogate-development-2026-11-13.md. Exact supervisor2917327
verified live; protocol/job sketch5-history-surrogate-2026-11-13-v3. Use dedicated
scripts/remote_history_surrogate_status.py; never duplicate or upload while live.
32CPU lanes32-63 collect176games, then two GPU fits0/1, then CPU cost checks and
conditional72inference queries.188whole families from complete both-top20 cache;
128train24validation24test12inference. Same short-window exact likelihood target,
learned positive potentials with corrected weights; no longer-horizon/model-policy
claim. Both independent seeds must pass offline gates before conditional sampling.
No playinggames/default/upload. V1 timestamp and V2 missing-input setup failures
preserved; neither collected data or trained. Local input-only V3 preflight passed.
Closed reviewer prepared at benchmarks/history_particles/surrogate_artifact_review.py,
not registered/executed. Goal active/unachieved; release unchanged; automations paused.
Latest handoff, November13 at22:54UTC: historyBridgeStudy20261113 CLOSED/FAILED
all development gates. Read docs/history-bridge-development-2026-11-13.md.
Original supervisor2837789 exited1 from immutable progress-file overwrite, but
all120queries/720executions and independent worker audits closed. Preserve that
failure. Separate no-rerun local closed review passed1136hashes,16640paths and
502604weight entries. Results under local-history-bridge-closed-review-2026-11-13-v1.
At3s complete60uniform/17proposal/16twisted; all0of40late. At12s62/50/55complete.
Example0qmw2ug6Black32: twisted survives capture but9.6s,one distinct history,
truthabsent. No training/integration/games/default changes; ZIP unchanged.
Next design: cheap/amortized transcript inference with exact legality and explicit
potential correction; separate cost surrogate from longer-horizon modeling.
No successorprotocol/job. Exact supervisor absence22:49:57UTC, source free.
Goal active/unachieved; automations paused. Earlier running entries historical.
Latest handoff, November13 at22:47UTC: historyBridgeStudy20261113 RUNNING.
Read docs/history-bridge-development-2026-11-13.md and registered protocol
benchmarks/plans/sketch5-history-bridge-2026-11-13-v1.json. Exact supervisor2837789
verified live22:46UTC; mechanics passed,1/120queries closed.32CPUlanes32–63.
Use scripts/remote_history_bridge_status.py, never duplicate or upload while live.
Three arms: uniform control, finite-window proposal, proposal+twisted resampling.
The positive-floor potential uses one hidden action and adjacent already-known
own moves; endpoint potential1 preserves final uniform-history target. New
seeds2111146101contracts,2111146201–6320queries.120previously consumed queries,
3sprimary/12sdiagnostic; no model training/integration/playing games. Local closed
artifact reviewer prepared, not executed. Goal active; defaults unchanged.
Latest handoff, November 13 at22:32UTC: historyGuidanceQualification20261113 is
COMPLETE/FAILED gates. Read docs/history-guidance-qualification-2026-11-13.md.
120queries closed, exact supervisor2768397 absent22:28:33UTC. Both roles fail:
wall complete56control,44/41proposals,46/43priors; allarms0/40 atply48.
Longer fixed-work priors reach8/10 of40latequeries; remaining32/30exhaust.
Independent audit passed1736pins/36032pathrecords; zero infrastructure errors.
No training/integration/games/default changes. These20families now consumed.
Next: transcript-conditioned proposals or retrospective path resampling, exact
small-posterior tests then fresh qualification; design only, no successorjob.
Incremental feature reuse may help cost but cannot restore discarded support.
Top-five goal active/unachieved; automations paused. Earlier running handoff is historical.
Latest handoff, November 13 at22:25UTC: historyGuidanceQualification20261113 is
RUNNING. Protocol benchmarks/plans/sketch5-history-guidance-qualification-2026-11-13-v1.json;
job same basename, exact supervisor2768397 verified live22:25:22UTC,10/120queries.
Use scripts/remote_history_guidance_qualification_status.py; never duplicate.
32CPUlanes32-63,20version-disjoint families/15matchups, bothsides at16/32/48plies.
Frozen five arms/models/backend; no training/games. All sourcepins owned by
remote job; do not upload changed source while live. Both seeds must pass
prediction/paired-familyCI gates and >=20/40 complete atply48. Artifact audit
code prepared locally, not run or uploaded. Read docs/history-guidance-qualification-2026-11-13.md.
Submission/default unchanged; top-five goal active.
Latest handoff, November 13 at22:17UTC: historyGuidanceStudy20261113 is COMPLETE.
Read docs/history-guidance-results-2026-11-13.md. Both proposal and modeled-prior
roles pass both-seed DEVELOPMENT gates on36oldqueries: complete27control,
29/29proposals,34/32priors; hidden Brier gains6.58/6.80% and38.88/27.49%.
Independent closed review passed572pins/19328histories. Exact supervisor2726457
absent. No held-out qualification, games, training, selected model or integration.
The previously unfinished research/history_expert_prior.py is now implemented
and frozen; older handoff below is historical. Retain capture-sequence failure
and diversity caveats. Next: fresh grouped later-ply qualification, then private
rollouts; no successor protocol/job yet. Release/default unchanged; goal active.
Latest handoff, November 13 at22:02UTC: read
docs/cross-game-checkpoint-design-2026-11-13.md for the actionable cross-game
research follow-up. No successor protocol/job or new playing checkpoint.
research/history_expert_prior.py is unfinished/unqualified and changes the
opponent target, not only proposal efficiency. Keep failed model gates intact.
NativeV2 remains closed; exact supervisor absence rechecked21:59:04UTC.
Submission/default unchanged; automations paused; top-five goal active.
Latest handoff, November 13 at 21:49 UTC: historyNativeStudy20261113 is
COMPLETE/COMPONENT QUALIFIED. Read docs/history-native-results-2026-11-13.md.
V1 failed a synthetic promoted-rook rights fixture before paired queries; V2
preserved the fixture and fixed isolated native wrappers with fresh seeds.
Native lookahead5.04x faster with exact fixed-work semantic parity;28/36complete
under3s versus Python lookahead10/36 and ordinary17/36. Eight exhausted; true
endpoint coverage6/36 unchanged. Independent audit passed8768histories/398pins.
Supervisor2603102 verified absent21:45:28UTC. No integration or playing games.
Next design: private-transcript hidden-action guidance on the same native backend;
explicit p/q, diversity, grouped qualification. No successor protocol/job yet.
Submission/default unchanged, automations paused, top-five goal active/unachieved.

Latest handoff, November 13 at 21:35 UTC: historyCacheStudy20261113 and
historyLookaheadStudy20261113 are COMPLETE, both component gates FAILED.
Read docs/history-sampling-efficiency-2026-11-13.md. Cache median speedup1.58x,
equal-time complete19/36 to24/36 (required six extra, observed five). Exact
lookahead fixed-work exhaustion12 to6, but equal-time complete18/36 to10/36;
actual endpoint coverage fixed-work9/36 to7/36. Both independent closed audits
passed, supervisors2559710/2577129 verified absent. No games/integration/reroll.
Next design: batched native rules/visibility/lookahead preserving full paths,
weights and private memories. Require exact referee/semantic parity and fresh
preregistered equal-clock qualification; no successor protocol/job yet.
Submission/default unchanged, automations paused, top-five goal active/unachieved.

Latest handoff, November 13 at 21:09 UTC: historyParticlesFoundation20261113 is
COMPLETE. V1 contracts passed but pilot failed from missing output directory;
preserve it. V2 used fresh seeds and completed 36 consumed-development queries:
18 complete, 5 exhausted, 13 deadline-incomplete; all 1,152 published histories
passed replay and both-private-stream audits. Closed local artifact review
passed. Exact remote supervisor 2544821 absent at 21:05:52. No trained model,
integration or strength games. Read docs/history-particles-foundation-2026-11-13.md
and results/local-history-particles-review-2026-11-13-v1/review.json. Uniform
sampling completed 12/6/0 queries at 8/16/24 plies; actual endpoint coverage 4/0/0.
Next bounded hypothesis: cache deterministic transition/visibility work while
preserving distinct paths, weights, repetition histories and private memories;
never cache history-dependent proposal scores by board alone. Register fixed-work
parity/equal-time cost comparison before testing. No successor protocol/job yet.
Release unchanged, automations paused, top-five goal active/unachieved.

Latest handoff, November 13 at 20:47 UTC: rootDataScaleDevelopment20261113 is
COMPLETE. Four matched CPU fits finished; broader data improved hidden Brier
7.16%/5.60%, but the two-model gate failed on seed 7102's represented-placement
NLL versus raw. Original-runtime independent audit passed all 9,616 scores with
zero discrepancy; preserve the separate Mac parity failure. Read
 docs/root-data-scale-development-2026-11-13.md and
 results/root-scale-closed-audit-status-20261113.json. Both supervisors are stopped;
no live owned jobs in the 20:41 snapshot. No reruns, passing-seed selection,
integration or strength games. Current user asked for actionable cross-game
research; see docs/imperfect-information-research-2026-11-13.md. Recommended
next component is replay-valid hidden-history proposals, before learned private
rollouts and population training. This is design only: no successor protocol,
implementation or dispatch. Submission/default unchanged, automations paused,
top-five goal active and unachieved. Verify current processes before any new job.

Latest handoff, November 13 at 20:12 UTC: rootMarginalDevelopment20261113 is
COMPLETE and both development gates failed. Read
 docs/root-marginal-development-results-2026-11-13.md. Two fixed parallel CPU fits
completed 24 epochs; independent review passed 9,380 score reexecutions and all
metrics/gates. Hidden Brier improved only 1.53%/0.04%; empty squares worsened.
Exact supervisor 2430945 verified absent. Preserve all foundation/startup/review
failures. No integration, seed selection, strength games or reroll. Next inventory
diverse archived private-history/root data before another hypothesis; no new
collector/fit registered. Submission/default unchanged; automations paused;
top-five goal active and unachieved. This turn completed a new experiment/audit.
Latest handoff, November 13 at 19:56 UTC: selected submission ZIP identity was
rechecked, unchanged from local v5 / previously uploaded arena v4. Composition
is complete; see submission/selected and docs/submission-composition-2026-11-13.md.
The separate local-root-marginal-foundation-2026-11-13-v1 passed synthetic
mechanics but failed data export because a development game has no eligible
context. Preserve V1 and partial exports; no production fit or integration.
A future version must account for zero-context games and preserve paired splits.
Do not rerun V1. Defaults unchanged; no upload; automations paused; top-five
goal active and unachieved. See coordinator rootMarginalFoundation20261113.
Latest handoff, November 13 at 19:47 UTC: rootWeightingQualification20261113
is COMPLETE, exact supervisor 2344255 verified absent. All 78 games and closed
prediction scoring passed execution/integrity audits, but the two-model gate
FAILED: seed 2002 improved hidden Brier only 1.86% and its interval includes zero.
Read docs/root-weighting-results-2026-11-13.md. Independent closed archive and
registered descriptive error analysis passed. No passing-seed selection,
integration, reroll or strength job. The conditional integration design is
dormant. Next design question: candidate-set marginal scoring trained on our
own private-history/root data, with new grouped splits and fresh validation.
No protocol/fit is registered for that question. Submission/default unchanged;
automations paused, top-five goal active/unachieved. This turn completed and
audited the study and analyzed private replay cases; no blocker.

Latest handoff, November 13 at 19:34 UTC: rootWeightingQualification20261113
is LIVE, exact supervisor 2344255 verified; 62/72 normal collection games and
all six safety games complete, zero failures. Actual 24-way game concurrency
was verified on 96 disjoint logical CPUs. The independent archive reviewer
contract passed and final review protocol is registered; require clean terminal,
verified supervisor absence and one closed fetch before running it. Read
 docs/root-weighting-qualification-2026-11-13.md. No uploads/source changes,
duplicate stages or partial model selection. Both raw models must pass the
unchanged gate before integration design. Submission/default unchanged;
automations paused, top-five goal active and unachieved. Audit qualification
and verified live work are progress, not a blocker.

Latest handoff, November 13 at 19:20 UTC: the ordered-development study is closed
and failed its two-seed prediction gate. Supervisor 2144533 is verified absent;
one closed fetch and independent local audit passed all 18 workers, 2,577 local
plus one remote input hash and 400 closed artifacts. Read
docs/ordered-belief-development-results-2026-11-13.md. No passing-seed selection,
integration, reroll or game launch from that failed cohort.
Root-weighting qualification V2 is LIVE as exact supervisor 2344255, verified
19:19:44 UTC in fresh-games. Read docs/root-weighting-qualification-2026-11-13.md
and coordinator rootWeightingQualification20261113. Linux portable scoring passed
for both fixed raw models; two safety games had completed without failures.
The same all-stage supervisor owns six safety and 72 fresh unchanged-release
games, sealed root scoring and independent review. These are prediction data,
not learned-policy strength games. Do not launch duplicate stages, select
partial results or upload/change pinned sources while it owns the source lock.
Require terminal and exact supervisor absence before one closed fetch/audit.
Both models must pass the fixed gate before later integration design.
Submission/default unchanged; automations paused; top-five goal active and
unachieved. This turn closed/audited one experiment and launched the next.

Latest handoff, November 13 at 17:19 UTC: orderedDevelopment20261113 is LIVE,
exact supervisor2144533 verified17:18:46UTC. Raw fits13/24epochs; forward and
mixture12/24; zero failures. Preserve pinned sources and all fixed gates.
The portable ordered scorer is qualified on untrained fixtures. A separate
closed-model root-ranking diagnostic completed and improved Brier3.3–4.3%
for all four models on72archived games; independent review passed. Read
docs/root-likelihood-diagnostic-2026-11-13.md and current research-status.
This is descriptive, no new search, no model-gate waiver or candidate selection.
After current cohort closes/audits, consider separately registered fresh
root-weighting qualification. No new playing job is registered. Submission
unchanged, automations paused, top-five goal active. This turn made concrete
implementation and diagnostic progress; no blocker.

Latest handoff, November 13 at 17:04 UTC: submission composition remains complete
with the same local v5 / arena v4 package; no new strength or upload claim.
orderedDevelopment20261113 is LIVE, exact supervisor2144533 verified17:04:49UTC;
all six fits3/24epochs, zero failures. The archive reviewer contract passed;
benchmarks/plans/local-ordered-development-review-2026-11-13-v1.json is registered
but not executed. Require clean terminal, verified absence and one closed fetch.
Preserve2577local+1remote pins; no uploads/duplicates/partial selection. Read the
latest research-status entry and ordered-belief report. Automations paused;
top-five goal active and unachieved. No blocker.

Latest handoff, November 13 at 16:56 UTC: orderedDevelopment20261113 remains
LIVE in training, exact supervisor2144533 verified16:55:27UTC; all six fit PIDs
2146740–2146745 verified16:55:54UTC on distinct CPU lanes. CPU and all four GPU
contracts passed; frozen makespan rule selected six parallel CPU fits. Zero
failures, no prediction results yet. Read docs/ordered-belief-development-2026-11-13.md
and use scripts/remote_ordered_learning_status.py. Preserve2577local+1remote
pins and source/compute ownership; do not duplicate or change a live stage.
All six final24epoch fits seal before scoring and independent review. After
terminal/verifiedabsence, fetch once and audit archive before interpreting gates.
Submission unchanged, automations paused, top-five goal active. This turn made
implementation/qualification/verified-dispatch progress; no blocker.

Latest handoff, November 13 at 16:54 UTC: orderedDevelopment20261113 is LIVE,
job sketch5-ordered-development-2026-11-13-v2, exact supervisor2144533 verified
16:53:20UTC in host qualification. Read docs/ordered-belief-development-2026-11-13.md.
Order constraints V2, decoder and full fixture pipeline passed; V1 dtype and
upload-only failures preserved. Six24epoch models, two seeds, three fixed arms;
all seal before evaluation. No source changes/uploads while worker owns locks.
Use scripts/remote_ordered_learning_status.py; no duplicate launches. After
terminal/verified absence, fetch once and audit closed outputs. No integration,
games/default/upload from development alone. Submission unchanged, automations
paused, top-five goal active. This turn made implementation, qualification and
verified dispatch progress; no blocker.

Latest handoff, November 13 at 16:38 UTC: the submission handoff is complete;
read docs/submission-composition-2026-11-13.md. Same verified local v5 / arena v4
ZIP, no newly stronger policy or upload. Error decomposition and fixed-prefix
replay completed; read docs/belief-error-decomposition-2026-11-13.md. Both are
explanatory only. orderedInventoryQualification20261113 FAILED on unsupported
Torch boolean subtraction in OrderedInventory.allowed; preserve V1 failure and
partial outputs. It is not qualified, trained or integrated. Do not restart V1.
A separate repair/qualification is future research. No new model fit or game is
registered. Defaults/checkpoints unchanged; automations paused; top-five goal
active and unachieved.

Latest handoff, November 13 at 16:17 UTC: optimizationDevelopment20261113 is
COMPLETE and failed its two-seed development gate. Exact supervisor2033238 absent,
verified16:14:53UTC; all18workers clean, closed archive fetched once. Local review
passed2562local+1remote pins and320artifacts. Read
 docs/optimization-budget-development-results-2026-11-13.md.
Longer training improved NLL10.26%/11.14%; one seed passed all gates, second still
worsened all-hidden Brier vsraw24(.26798vs.26605). Preserve both; do not select the
passing seed, reroll, integrate or launch games. Next inspect residual archived
errors by empty/occupied square and piece type before another model hypothesis;
no new protocol or fit registered. No active process in this track. Submission
unchanged; automations paused; top-five goal active. This turn closed/audited a
complete study and ruled out finite-draw bias for the previous models.

Latest handoff, November 13 at 16:06 UTC: optimization supervisor2033238 is
LIVE in independent review; all4fits completed24epochs, all8evaluations finished,
zero execution failures. Verify exact status before the registered terminal
receipt/fetch/archive audit; no duplicate jobs or pinned-source changes.
The separate finiteDrawBeliefAudit20261113 is complete:517pins/505600archived
draws, no new inference. Corrected Brier still worsens for budget in both seeds;
sampling variance is not the explanation. Read docs/finite-draw-belief-audit-2026-11-13.md.
No gates/models/submission changed. Automations paused; top-five goal active.

Latest handoff, November13at15:53UTC: optimization supervisor2033238 remains
LIVE, verified15:52:25UTC, four GPU fits at17–19of24epochs, no failures. Preserve
frozen source/compute ownership; same eight sealed evaluations and review follow.
The separate beliefThreatDiagnostic20261113 is COMPLETE. Read
docs/belief-threat-diagnostic-2026-11-13.md:128fit contexts/32768proposals,
independent attack maps all agree. Major-piece threat scores improved in both
budget seeds; king-threat evidence is mixed with only5positive hidden cases.
No model selected or gate relaxed. No integration, games or submission change.
This turn produced mechanism evidence; automations paused; top-five goal active.

Latest handoff, November 13 at 15:42 UTC: the same optimization supervisor
2033238 is LIVE, verified15:41:25UTC; all four GPU fits completed7of24epochs,
zero failures. No duplicate stages or pinned-source uploads. Follow the fixed
8/24 snapshot study and registered terminal fetch/archive review. The separate
trainedPortableBudgetScorer20261113 numerical qualification passed; read
docs/trained-portable-belief-scorer-2026-11-13.md. It used only old fit fixtures
and a fixed closed checkpoint, not partial live weights. It does not reverse
that checkpoint's failed prediction gate or authorize integration/games.
This turn made engineering progress. Submission unchanged; automations paused;
top-five goal remains active.

Latest handoff, November13at15:34UTC: optimizationDevelopment20261113 is LIVE,
jobsketch5-optimization-development-2026-11-13-v1, exact supervisor2033238verified
at15:33:33UTC; all4fitPIDs and4distinctGPUcontexts verified15:34:05UTC.
Read docs/optimization-budget-development-2026-11-13.md. CPU and
all4GPUcontracts passed;4parallelCUDAfits selected by frozen throughput rule.
All2562local+1remote pins immutable. Four24epochfits each supply fixed8/24
snapshots; only after allfits seal do8evaluations and independent review run.
Use scripts/remote_optimization_learning_status.py. No duplicate jobs/uploads.
After clean terminal and verified supervisor absence, fetch once and run the
registered local archive reviewer. Development-only data; no automatic model
integration, games, default or upload. Spatial study remains closed/failed.
Submission unchanged, automations paused, top-five goal active. This turn made
implementation, qualification and verified dispatch progress.

Latest handoff, November 13 at 15:18 UTC: spatialDevelopment20261113 is COMPLETE
and failed its development prediction gate. Supervisor1973705 is verified absent;
all18workers,2552local+1remote pins and208closed artifacts passed independent
review after one fetch. Read docs/spatial-belief-development-results-2026-11-13.md.
Spatial attention worsened NLL by0.32%/1.18% against budget; no integration/games
or rerolls. No process remains active in this track. Before another architectural
addition, separately preregister an optimization-budget comparison of the simpler
budget decoder: existing training curves are still descending. No new protocol
or fit is registered. The Resolve-prior design now records structure-only variant
allocation controls and the public-opponent distribution limitation. Selected
submission unchanged; automations paused, top-five goal active. This turn closed
and audited a complete experiment and recorded a bounded next research question.

Latest handoff, November13at14:58UTC: spatialDevelopment20261113 remains LIVE,
exact supervisor1973705 verified14:57:37UTC. Six fits are at5–7of8epochs, zero
failures. Preserve frozen sources, no uploads/duplicates; same runner seals
all six then evaluates and reviews. After clean terminal and verified absence,
fetch once and execute registered local archive review. The separate all-root
interface audit passed: docs/root-prior-interface-audit-2026-11-13.md. All80806
saved roots are inventory-compatible;322decisions have placement duplicates,
so any later learned-prior study needs a structure-only allocation control.
No trained model used, no integration/default/upload; automations paused,
top-five goal active.

Latest handoff, November13at14:50UTC: spatialDevelopment20261113 remains LIVE,
exact supervisor1973705verified. All six fits completed1of8epochs, one raw arm2;
zero failures. Follow the same frozen study, no uploads or duplicate stages.
The separate portableSpatialScorer20261113 qualification passed on old training
fixtures/untrained weights; read docs/portable-spatial-belief-scorer-2026-11-13.md.
It is not trained inference or integration. After terminal/verifiedexit/fetch,
run the registered local archive review. Submission unchanged, automations
paused, top-five goal active.

Latest handoff, November13at14:45UTC: spatialDevelopment20261113 is LIVE as
sketch5-spatial-development-2026-11-13-v1, exact supervisor1973705 verified.
Read docs/spatial-belief-development-2026-11-13.md and the protocol. CPU and
all four GPU contracts passed; six parallel CPU fits are active after the
registered throughput comparison. Last exact live check14:46:07UTC, no failures. Preserve
all2552local+1remote pins, no source uploads or duplicate stages. The same runner
handles backend selection, six fixed fits, sealed evaluation and review.
After terminal and exact supervisor absence, fetch once and run registered
local archive review. Development-only data; no automatic games/default/upload.
Submission unchanged, automations paused, top-five goal active.

Latest handoff, November13at14:34UTC: spatialBeliefQualification20261113is
COMPLETE. Read docs/spatial-belief-qualification-2026-11-13.md and its metadata
erratum; actual mechanics passed, untrained old-training fixtures only. No fit
registered. Next qualify matched cache/fit/evaluation pipeline before freezing
new development seeds/resources/gates. The budget development study is closed
and failed; no rerolls/integration. No remote process from this track remains.
Submission unchanged, automations paused, top-five goal active.

Latest handoff, November13at14:26UTC: budgetDevelopment20261113is COMPLETE,
cleanly executed but failed its development gate. Exact supervisor1920187absent;
all outputs fetched and independently reviewed. Read docs/budget-development-results-2026-11-13.md.
No integration/games or rerolls. Next separately qualify private spatial
cross-attention before a fresh registered development comparison; no fit yet.
The portable budget scorer qualification remains engineering only. Submission
unchanged, automations paused, top-five goal active.

Latest handoff, November13at14:16UTC: the same supervisor1920187is LIVE in
budget-development evaluation, verified14:15:42UTC. All six fits completed8epochs;
At14:17UTC all six evaluations finished;13workers passed. At14:19UTC exact
supervisor still live in independent review, with1of6model audits complete.
No final gate yet. The separate NumPy budget
scorer passed engineering qualification on old training fixtures and untrained
weights; read docs/portable-budget-belief-scorer-2026-11-13.md. No integration.
Preserve all study pins, use exact status reader, then registered archive audit
after clean terminal/exit/fetch. Submission unchanged, automations paused,
top-five goal active. Do not duplicate stages or select partial results.

Latest handoff, November13at14:08UTC: the same budget-development supervisor
1920187 is LIVE, verified14:05:50UTC. All six fits completed4of8epochs, no
worker failures. The local closed archive review is registered as
benchmarks/plans/local-budget-development-review-2026-11-13-v1.json; its live
receipt rejection check passed. Do not run it before exact supervisor exit,
completed terminal receipt and fetch. Study inputs and submission unchanged.
Read the latest study report and coordinator; no uploads or duplicate stages.
Automations paused, top-five goal active.

Latest handoff, November13at13:57UTC: budgetDevelopment20261113 is LIVE as
sketch5-budget-development-2026-11-13-v2, exact supervisor1920187verified.
Read docs/budget-development-study-2026-11-13.md and its registered plan.
Linux environment and CPU cache/gradient contracts passed; six parallel CPU
fits have started, zero failures.954fit/250development games are grouped from
the original training pool, so this is development evidence only. All six
fixed final-epoch8models seal before evaluation and independent review.
Use scripts/remote_budget_learning_status.py; never duplicate stages or alter
2534local+1remote pins. V1upload-only failure is preserved; no seeds were used
before the V2dispatch amendment. After terminal and exact supervisor exit,
fetch once and independently audit outputs. No automatic games/default/upload.
Current submission unchanged, automations paused, top-five goal active.

Latest handoff, November13at13:43UTC: budgetBeliefQualification20261113 is
COMPLETE. Read docs/budget-conditioned-belief-2026-11-13.md. The opt-in explicit
remaining-inventory model passed all923old-training decisions,1024generated
proposals, prefix-causality/default-off/zero-projection checks and48deadlines.
V1/V2test-fixture and independent-oracle failures are preserved; candidate
research/selfplay/budget_belief.py remained unchanged. All102pins passed.
No model was trained, no held-out data opened, and no process remains active.
Next qualify a paired development training pipeline, then freeze exact grouped
original-training split, seeds/resources/gates before fitting. No fit registered.
The previous inventory-learning prediction gate remains failed; consumed
holdouts are not fresh. Submission/defaults unchanged, automations paused,
top-five goal active. Do not restart completed studies.

Latest handoff, November 13 at 13:24 UTC: inventoryConditionedLearning20261113
is COMPLETE and FAILED its prediction gate. Exact supervisor1752523 is absent;
all results fetched and independently reviewed (8,104artifacts,4,609local+1remote
pins,76workers). Read docs/inventory-conditioned-learning-results-2026-11-13.md.
No model integration/games. The separate training-only sequence diagnostic V4
also completed and passed independent replay/arithmetic review; V1/V2/V3 harness
failures remain preserved. Read docs/inventory-sequence-diagnostic-2026-11-13.md
and coordinator inventorySequenceDiagnostic20261113. Both seeds show late
inventory-only forcing/error concentration, but total forcing is lower and
geometry confounds order: no causal/strength claim. No process remains active.
Next separately qualify explicit remaining-inventory inputs to decoder logits,
with prefix-causality and zero-feature control checks; no new fit is registered.
Do not reuse consumed holdouts to certify another model or integrate the failed
models. Defaults/submission unchanged, automations paused, top-five goal active.

Latest handoff, November13at13:00UTC: same inventory-learning supervisor1752523
and reviewer1827929 verified live, four of six independent model/decoder audits
complete. No terminal or final prediction gate yet; no duplicate launch/fetch
of mutable outputs. Follow the registered closure and local archive-review path.
The separate positive Resolve-prior compiler passed its finite-game contract:
research/resolve_prior.py; docs/learned-resolve-prior-design-2026-11-13.md;
coordinator resolvePriorContract20261113. Frozen synthetic qualification only,
not trained inference or bot integration. Keep all defaults/submission unchanged,
automations paused, top-five goal active.

Latest handoff, November13at12:53UTC: inventoryConditionedLearning20261113 is
LIVE, exact supervisor1752523 verified. All six evaluations are complete with
zero failed workers; independent reviewer1827929 has completed three of six
model/decoder audits. No final prediction gate yet. Check the same exact status
reader, never restart completed stages or upload pinned sources. After clean
terminal and exact supervisor exit, save the final status, fetch the study and
run the registered local archive/bootstrap review. The conditional learned
Resolve-prior design is in docs/learned-resolve-prior-design-2026-11-13.md; no
model is integrated and no new games/default/upload are admitted. Submission
unchanged, automations paused, top-five goal active.

Latest handoff, November13at12:31UTC: inventoryConditionedLearning20261113 is
LIVE, exact supervisor1752523 verified. All four fits completed8epochs and their
validation-selected checkpoints are sealed; six test evaluations run in the same
orchestrator, followed by independent review. Zero failed workers. Keep all4,609
local pins unchanged; no uploads or duplicate stages. The separate local portable
scorer V2 passed engineering parity, inventory masks, deadlines and latency on
old training fixtures with untrained weights. Read docs/portable-belief-scorer-2026-11-13.md
and coordinator portableBeliefScorer20261113. It is not a bot integration, model
accuracy result or new submission. V1 and its numerical investigation are
preserved. Both automations stay paused; the top-five goal remains active.

Latest handoff, November 13 at 12:18 UTC: inventoryConditionedLearning20261113
is LIVE as sketch5-inventory-learning-2026-11-13-v1, supervisor1752523 verified
present. All64export shards passed; four parallel CPU models each completed
4of8epochs, with zero failed workers. No held-out result yet. The separate passive
all72game root-danger/material audits completed; see
docs/submission-private-decision-audit-2026-11-13.md. They change no policy. Read docs/inventory-conditioned-learning-2026-11-13.md and the matching
preregistered plan. Use scripts/remote_inventory_learning_status.py for exact
process identity; the legacy status reader does not recognize this supervisor.
CPU preflight passed; 64 private-export lanes precede four fixed paired fits,
six sealed evaluations and independent review in the same orchestrator. All
4,609 local and one remote pins are frozen; do not edit/upload those sources or
duplicate any stage. GPUs were occupied at dispatch; four CPU fits are allowed
if none are available when fitting begins. Collection V3 is closed/audited:
1,204 unchanged training games, 655 fresh validation/281families,696 test/318families.
No automatic games, promotion, default change or upload. The submission package
remains unchanged. Both automations are paused and the top-five goal active.

Latest handoff, November 13 at 12:01 UTC: user-requested submission composition
is complete. The final ZIP/1,096-file integrity recheck passed; archive and policy
are unchanged, with no upload or default promotion. Read submission/selected
and docs/submission-composition-2026-11-13.md. Public collector V3 is now complete:
3,614 replays (1, 412 downloaded, 2,202 reused); PID47017 was verified absent.
Do not duplicate it. The local inventory-learning qualification and end-to-end
pipeline contracts both passed; pipeline process is absent. These are engineering
checks on training fixtures, not held-out prediction or strength evidence.
No executable real-learning protocol has been registered or dispatched. Before
further fitting, audit the closed collection, freeze fresh families against all
old data and register the new protocol. Preserve all existing results and model
checkpoints. Both automations remain paused; the top-five goal is still active.

Latest handoff, November13: recoveryConfirmation20261113 is COMPLETE and FAILED
its strength gate. All100original180+2games finished48.5points(38W/21D/41L),
zero forfeits; paired95interval39–57.5%. Supervisor1572175 was verified absent,
results fetched and independent review passed1,716artifact/145local/1,256remote
pins plus all776published witness trajectories. Read
docs/recovery-confirmation-results-2026-11-13.md. Recovery restored search on
31of59empty-main turns;8contained the actual placement posthoc. Only4of41losses
had any emergency turn. Do not rerun, pool the selected15.5/24screen, launch
replication or promote this candidate. Preserve its manifest. The existing
selected ZIP remains byte-identical to localv5/arena v4; no upload/default change.

The separate public-data collector is LIVE as PID47017 under
data/public-top20-2026-11-13-v3; check its progress/manifest and exact process
before acting, never duplicate. Script benchmarks/public_policy/collect_v2.py
has qualified bounded timeout retries, a global collection lock and the frozen
both-top20/active-version filter; minimum1.05seconds between request starts.
It selected3,614games from up to200metadata pages, reuses cache, and fits no
model. Preserve prior V2 timeout failure. After completion audit eligibility,
hashes and request cadence, then freeze fresh families against all old data
before a new inventory-conditioned learning protocol. The existing design is
nonexecutable; no new training job is active. Both automations stay paused and
the top-five goal remains active. Check live state rather than stale handoffs.

Completed recovery screen: supervisor1523114 is absent. All contracts,
24qualification turns,8safety games and24screen games passed execution/audits.
Read docs/recovery-controller-2026-11-13.md for private-perspective losses and
independent review. Do not rerun or pool its selected score into confirmation.

Latest handoff, November13at10:32UTC: streamingWitness20261113 is COMPLETE,
independently reviewed and its mechanism gate PASSED. Read
docs/streaming-witness-2026-11-13.md. Supervisor1489355 is absent; no job active.
Twelve private streams/536paired contexts:5eligible,4with persistent additional
placements,zero additional empty endpoints,1,161independently replayed witnesses.
Full checkpoint capture costs were charged (max102.4ms); updates<=1.7501seconds.
Exact actual placement appears on2of39recovery calls. The11-versus0empty count
comes from different main-queue schedules after replay stopped, NOT11rescues.
Some32outputs share only1–3ancestors; no posterior or strength claim. No bot
integration/games/package/default/upload changes. Next separately qualify an
explicit empty-main-belief search adapter; preserve nonempty ordinary roots,
handle128-event/512-lane capacity without forfeits, charge all work and use fresh
on-policy cases. Do not relaunch completed diagnostics. Goal active, automations
paused. All previous checkpoints and failures remain immutable.

Latest handoff, November 13 at10:11UTC: suffix-witness V3 is COMPLETE and
independently reviewed. Read docs/suffix-witness-feasibility-2026-11-13.md and
coordinator suffixWitnessFeasibility20261113. Supervisor1455361 is absent;
no job is active. V1/V2 harness failures remain preserved. The unchanged native
prototype passed32exact-support contract cases and produced7/32/1valid endpoints
in3development comparisons versus0/0/0from a matched cold queue at its work
ceiling;40suffix witnesses independently replayed. One mechanism gate passes,
but the motivating hidden rook attack remains absent. Actual position included
in one case, missing in two. Original live beliefs had8/266/7worlds: do not call
the cold queue counts original exhaustion or claim posterior/strength gains.
No controller integration, automatic games or package/default changes. A new
registered qualification must account for initialization, biased samples and
survival after another observation before strength testing. Goal remains active;
both automations stay paused.

Earlier handoff, November 13: submission assembly is COMPLETE.
Read docs/submission-composition-2026-11-13.md and coordinator
submissionComposition20261113. The exact existing combined release was copied
to dist/fogitos-selected-2026-11-13.zip; it is byte-identical to local v5 / arena
v4, not a new stronger policy. Six safety plus72fresh population games completed
on Sketch5:14/24Resolve,11/24Idle Budget,11/24auxiliary; zero forfeits, all three
15point thresholds failed. Independent replay/source audit passed1478source and
2803runtime pins.43/3267population decisions used emergency fallback;24/29losses
had no empty-belief decision. Meaningful private-perspective examples are saved.
The supervisor1349866 is absent; no game/training/collector job is active.
Do not rerun these games, auto-promote, upload identical bytes or silently add
failed experiments. Future work needs a new justified protocol. The neural
collector timeout/failed prediction gates remain preserved and deferred.
Defaults, frozen artifacts and paused automations remain unchanged.

Earlier handoff, November 13: jointBeliefInventoryDiagnostic20261113 COMPLETED
with independent review of all32768saved draws. Joint seeds had76.16%/75.71%
impossible historical inventories; all1464actual positions passed. This is a
training-only mechanism result for an unintegrated model, not strength or an
arena-incumbent defect. Read docs/joint-belief-inventory-findings-2026-11-13.md.
No job/observer active. Next separately qualify inventory-constrained decoding
versus capped rejection on unused training families; no successor registered.
The parent joint prediction study stays FAILED. Preserve all39diagnostic and
118review pins, failed gates, defaults/checkpoints and paused automations.

Earlier handoff, November 13 at 03:23 UTC: the joint-belief study is COMPLETE,
fetched and audited; supervisor3182661 is absent. Both scientific gates FAILED
(1.62%/1.86% likelihood gain below5%; one seed worsens occupied-square Brier).
Latency/integrity passed. No active observer or job. Preserve all3193inputs,
4680streams and7439fetched files in the completion receipt. Next is a separate
training-only inventory-feasibility diagnostic, not integration or retuning on
consumed holdouts. Coordinator jointBeliefLearning20261113/report are current.
Defaults/checkpoints/paused automations unchanged; goal active.

Earlier handoff, November 13 at 03:11 UTC: the same joint-belief supervisor3182661
is LIVE in independent-likelihood-and-statistical-review. All four eight-epoch
fits and all held-out evaluation workers completed without execution failures.
No scientific gate result yet. Observer87351 closed normally at its observation
limit; no observer is active. Check scripts/remote_joint_belief_status.py for the
same job, never restart from the observer exit. Fetch after terminal/supervisor
exit and audit before selecting any integration. Coordinator jointBeliefLearning20261113
and results/joint-belief-evaluation-observation-20261113T031142.json are current.
All3193local/1remote inputs remain frozen; no default/games/upload. Goal active.

Earlier handoff, November 13 at 02:44 UTC: jointBeliefLearning20261113 is LIVE as
sketch5-joint-belief-learning-2026-11-13-v1, supervisor3182661. CPU preflight and
all2340private replay audits passed; four fixed fits run on separate CPU lanes
because all four GPUs are occupied. No worker failures. Use
scripts/remote_joint_belief_status.py and docs/joint-belief-learning-2026-11-13.md.
The collector is COMPLETE:2000games,1208new/792reused,zero failures. Grouping is
frozen at1204train/582validation/554test games,490/261/245groups; exclusions retained.
Never duplicate collection, fitting or evaluation, and do not change/upload any
of the3193local/1remote pinned inputs while this study owns source/compute locks.
All stages and conditional offline gates belong to the same runner. No automatic
playing integration/games/promotion/upload. Samples remain placements, not full
history certificates. Defaults/checkpoints/paused automations unchanged; goal active.

Earlier handoff, November 13: jointBeliefFoundation20261113 implemented and passed
three preregistered local engineering studies. See docs/joint-belief-foundation-2026-11-13.md.
No real-game model fitting, playing integration or strength games launched.
The fresh public collector is live: PID37745, tool session90326, path
data/public-top20-2026-11-13-v1. It selected2000eligible games,1208new IDs and792
cache overlaps; preserve its files and never duplicate it. Check progress and
process/manifest before acting. Next audit completed collection, freeze isolated
families with benchmarks/joint_belief/freeze.py seed101140000, then register the
executable remote study following benchmarks/plans/joint-belief-data-and-learning-design-2026-11-13-v1.json.
Engineering qualification is not realistic model accuracy or strength. Samples
are placements with current-observation/inventory constraints, NOT certified
full-history states or hidden castling/EP rights. The previous paired learner is
complete/failed. SSH was restored and checked; no remote research job launched.
All defaults/checkpoints/paused automations remain unchanged; goal active.

Latest handoff, November 12 at 22:04 UTC: paired collection AND fitting are
closed successfully; BOTH learned Paired seeds FAILED the scientific gate.
Supervisor496374 is absent, observer94949 is closed, fetch60901 is closed.
All256source audits/7136continuations and400checkpoint hashes passed. Scores
47.15%/48.37% versus48.53%Original are continuation diagnostics, not match scores.
Read docs/paired-advantage-results-2026-11-12.md and coordinator
pairedAdvantageLearning20261112. No strength games/default/upload are admitted.
All96continuations of three fixed posthoc examples passed referee/private-view
replay: one learned override undoes a useful existing king guard; one missed
rook trade avoids the belief exhaustion seen in every bishop branch.
Preserve the failed analysis V1 precision check and successful float64 V2 repair.
Next: design a separate history-conditioned joint-belief foundation against the
old factorized sighting predictor, with fresh grouped evaluation and explicit
history/validity/latency gates. This is a direction only: no successor model,
protocol, collector or training job is registered or running. Goal remains active.

Latest handoff, November 12 at 21:38 UTC: SSH is restored and the goal is active.
The paired corpus COMPLETED all256sources/7136continuations with zero worker
failures and unchanged provenance; supervisor2829246 is absent. Closed receipt
results/paired-advantage-corpus-closed-2026-11-12-v1.json freezes174148files,
14.11GB and2685runtime/input pins under shared locks. Do not rerun collection.
The separately registered fitting job sketch5-paired-advantage-learning-2026-11-12-v1
is verified LIVE, supervisor496374, after passing environment/synthetic checks.
It is auditing all256sources and7136continuations before real fits. Resume
observer94949 (/private/tmp/fow-paired-fit-observe-20261112.py); use coordinator
pairedAdvantageLearning20261112 and the versioned learning status reader.
Plan has65local/176788remote pins. Never duplicate fitting or upload changed
sources while it owns the locks. Four fits and independent evaluation are gated
inside this job. Offline success is not playing strength or upload permission.
Prior SSH/observer failure evidence is retained; the access block is resolved.

Latest handoff, November 12 at 21:26 UTC: remote status is UNVERIFIED. Observer
69035 exited on a local status-request timeout after the last verified 19:15 UTC
check (collector 2829246 live, 6224/7136 continuations, zero failures). The
configured socket and SSH master are now absent. The detached collector may
have completed; never restart it on this evidence. Reconnection was requested
using the existing jump-host/no-limit socket command. Once available, inspect
the same job and follow the existing complete/closed freeze-and-fit workflow.
Failure record: results/paired-advantage-observer-failure-20261112-v1.json;
direct check: results/paired-advantage-direct-check-20261112T212615.json.
No observer is active. The unrun local helper V2 at
/private/tmp/fow-paired-observe-20261112-v2.py catches timeout and writes an
explicitly unverified receipt; its AST check passed, no runtime claim is made.
No bot, collector, model or experiment source changed; no credentials retried.
At 21:31 UTC the same absent-session condition was verified for the third
consecutive goal turn, with no local closed-corpus artifacts. The goal is blocked
on user reconnection; this does not stop or restart the detached collector.
Receipt: results/paired-advantage-observation-20261112T213127.json. On resume,
first inspect the existing remote job; retain all prior inputs and outputs.

Latest handoff, November 12 at 19:11 UTC: collector supervisor 2829246 remains
verified live, 6027/7136 continuations, zero failures. Observer 45222 closed
normally; receipt results/paired-advantage-observation-20261112T191116.json.
No observer is currently active. Fitting remains unregistered; preserve the
running job and wait for successful closure/supervisor exit before freezing.
A metadata-only leaderboard check at 18:59 UTC found arena Fogitos v4 rank22;
it is distinct from the frozen local/Linux v5. The old 1910-game top20 cache
remains valid under its saved snapshot. New downloads require a fresh eligible
snapshot for both teams; no new replays were downloaded. See coordinator
arenaGoalCheck20261112T185957. No scientific result or promotion this turn.
Read-only architecture review is appended to
docs/continuation-value-literature-2026-11-12.md: a coherent neural-search system
needs aligned belief, rollout-policy and value semantics. No successor study is
registered, no live pinned input changed, and this turn was a verified wait.

Latest handoff, November 12 at 18:50 UTC: the same paired-advantage collector
supervisor 2829246 is verified live, 4916/7136 continuations, zero failures.
Observer 16283 closed normally; no observer is currently active. Its immutable
receipt is results/paired-advantage-observation-20261112T185004.json. This was
a verified wait, not a strength result. Keep the collector and all pins unchanged;
fitting remains unregistered until complete successful collection and supervisor
exit. Resume checks with the existing read-only status reader/helper, not another
collector. No source, model, protocol, default or external submission changed.

Latest handoff, November 12 at 17:56 UTC: the same paired-advantage collector
supervisor 2829246 remains verified live, 2451/7136 continuations complete,
zero failures. Read-only observer 95806 closed normally at its observation
limit; receipt results/paired-advantage-observation-20261112T175652.json.
Do not confuse observer exit with collector exit. Use the existing status reader;
fitting remains unregistered. The source-audit contract in
docs/action-value-integration-contract-2026-11-12.md explains why a future
learned proposal must retain the guarded training baseline, recheck the proposed
move, and record only the emitted action. No live source/model/default changed.

Latest handoff, November 12 at 17:37 UTC: the same paired-advantage collector
supervisor 2829246 was verified live with 1629/7136 continuations complete and
zero failures. The read-only observer session 11640 has exited normally; its
receipt is results/paired-advantage-observation-20261112T173811.json. It did not
change the job. Fitting remains unregistered, and all live inputs stay frozen.
Use the existing status reader/coordinator; do not restart collection or train
on partial outcomes. This goal turn was a verified wait, not a scientific result.

Latest handoff, November 12 at 17:17 UTC: paired-advantage collector supervisor
2829246 remains verified live, 664/7136 continuations complete, zero failures,
64 CPU lanes. Its 256 sources yielded 107 validation/113 test families and three
excluded families; all 223 eligible sources are retained. No fitting yet.
The closed-model/posthoc review in docs/action-value-learning-results-2026-11-12.md
found weak action discrimination even in training and explained parent 643:
the learned pawn override loses immediately to Rd1xd8 in all four repeats;
the existing 185-world king guard had chosen a blocking bishop move. The 32
search roots missed that threat, and guard counts were absent from model inputs.
All 16 continuations in two consumed examples were independently replayed.
This is an integration constraint, not a new gate or a reason to change the
running objective/data. Preserve all 93 live source pins and existing launch.
Fitting remains prepared/unregistered; follow the completion/freeze instructions
below. Latest status and evidence paths are in coordinator pairedAdvantage20261112.

Latest handoff, November 12 at 17:06 UTC: the fresh paired-advantage corpus is
LIVE as sketch5-paired-advantage-corpus-2026-11-12-v1, supervisor 2829246.
All 256 source episodes finished; 103 paired continuations completed, zero
worker failures. The family-isolation gate passed and 64 disjoint CPU lanes
continue the declared 16 repeats per action. Use coordinator pairedAdvantage20261112
and scripts/remote_paired_advantage_status.py; never duplicate or alter its
93 local/1494 remote pins. The separate fitting execution is prepared but NOT
registered or launched. Its 400 synthetic checkpoints, four selected-weight
replays and ten invalid-receipt controls passed; these are engineering checks,
not model or playing-strength results. Read docs/paired-advantage-fitting-2026-11-12.md.
Only after successful collection and supervisor exit may the closed corpus be
frozen and the separate audit/fitting job registered. Public cache remains
1,910 eligible games; both teams must be top20 for any new replay download.
No automatic strength games, default change or upload. Goal remains unachieved.

Latest handoff, November 12 after 16:39 UTC: learning V2 COMPLETED with clean
provenance, all 768 source/5,352 continuation audits and four real-data fits.
Supervisor 2213740 is absent; monitor 95726 is closed. Both model seeds FAILED
the offline choice/prediction gate: 48.71%/49.30% continuation points versus
50.47% retaining Original on 107 held-out parents. No integration or strength
games. Read docs/action-value-learning-results-2026-11-12.md and coordinator
actionValueLearning20261112. The posthoc decomposition improved position value
but worsened action contrast; four-repeat action targets are noisy. Preserve all
weights/data and failed V1. The next bounded question is recorded in
docs/paired-advantage-design-2026-11-12.md: same architecture, direct paired
objective versus absolute outcome objective, old training only and fresh
16-repeat validation/test. It is NOT implemented, registered or dispatched yet.
Qualify and pin new code before any launch; verify ownership, never restart the
completed corpus/learner or retune on consumed holdouts. Defaults unchanged.

Latest handoff, November 12 at 16:31 UTC: learning V1 failed BEFORE real-data
fits (64 parent audits, eight exact-entropy comparisons); all provenance passed.
The outcome-blind two-interpreter diagnosis found only 2.78e-17–1.11e-16 entropy
rounding differences, and producing Python 3.14 matched every saved feature.
Keep V1 and both diagnostic invocation failures. V2 changes only passive parent
audit execution to the producing interpreter; no tolerance or game/model change.
Job sketch5-action-value-learning-2026-11-12-v2 is live, verified supervisor
2213740 at 16:30:34 UTC. Use scripts/remote_action_value_learning_status_v2.py,
coordinator actionValueLearning20261112 and its existing monitor handle.
Read docs/action-value-audit-interpreter-repair-2026-11-12.md. Full 768-record
audit still gates all four unused original fits. Preserve its 60 local/155,277
remote pins and the immutable completed corpus; do not duplicate or reroll.

Latest handoff, November 12 at 16:22 UTC: corpus V2 COMPLETED all 768 sources
and 5,352 continuations with zero worker failures and unchanged provenance;
supervisor 3868739 exited. The closed receipt hashes 153, 414 files/22.27GB:
results/action-value-corpus-closed-2026-11-12-v2.json. The separate registered
job sketch5-action-value-learning-2026-11-12-v1 is now live, verified supervisor
2096328 at 16:21:57 UTC. Use scripts/remote_action_value_learning_status.py and
coordinator actionValueLearning20261112. Read docs/action-value-learning-2026-11-12.md.
It verifies Linux fitting contracts and independently audits the entire corpus
before allowing the four unchanged fits; no real model has trained yet. Do not
upload or alter its 57 source/155,270 remote pins, duplicate the job or resume
collection. The old collector monitor is closed. Private streaming inputs passed
11 consumed development contexts/66 negative controls but remain unintegrated;
see results/local-action-value-private-inputs-2026-11-12-v1/result.json.
No automatic strength games, default change or arena upload. Goal unachieved.

Latest handoff, November 12 at 15:19 UTC: corpus V2 supervisor 3868739 verified
live at 15:19:06, 2,259/5,352 continuations complete, zero failures. All 768
sources are closed; no fits or new strength games. The local ten-minute status
monitor exited normally; it is not a second collector. Continue using the
versioned reader and instructions below. Isolated NumPy inference passed four
synthetic checkpoints/256 fixtures in results/local-action-value-cpu-2026-11-12-v2;
V1 arithmetic warnings and source remain preserved. cpu_inference.py and
cpu_contracts.py are unpinned local preparation, not integrated or uploaded.
No Linux inference or real-data model qualification follows. Read
docs/action-value-learning-2026-11-12.md before the later fitting dispatch.

Latest handoff, November 12 at 14:39 UTC: corpus V2 completed all 768 source
episodes cleanly, admitted 669 sources (452/108/107 train/validation/test families)
and started its 5,352 paired continuations. Supervisor 3868739 was verified live
at 14:38:56 UTC; 79 continuations complete, zero failures. See coordinator
 actionValueCorpus20261112 and results/action-value-source-admission-2026-11-12-v2.json.
The 99 ineligible sources are retained, never replaced; full independent audit
is pending. Do not train on partial outcomes or alter/upload pinned inputs.
Read docs/action-value-learning-2026-11-12.md for the prepared unregistered launch.
After full successful collection and supervisor exit, freeze with
scripts/remote_action_value_freeze.py, register with
benchmarks/action_value/register_learning.py, upload only the new plan's pinned
inputs, then use scripts/remote_action_value_learning.py. Its runner verifies
Linux environment, reruns synthetic contracts and audits the entire corpus before
fits. Keep current corpus status reader/job/protocol from the next entry.
Synthetic checks are engineering evidence only; no strength gain or default change.

Latest handoff, November 12 at 14:14 UTC: fresh corpus V2 is live as
sketch5-action-value-corpus-2026-11-12-v2, supervisor 3868739 verified live at
14:13:52 UTC. 69/768 source workers completed, zero failures. Read coordinator
actionValueCorpus20261112 and docs/action-value-corpus-v2-2026-11-12.md; use
scripts/remote_action_value_status_v2.py. The qualified capacity actor and strict
per-decision receipt audit are frozen; ordinary searches still require 128
iterations and only verified capacity stops may retain fewer. Remote capacity,
private-feature/model, grouping and compression preflights passed. Up to 64 CPU
lanes; no collection GPU. All sources and continuation/fitting seeds are fresh.
Do not alter/upload pinned files, duplicate jobs, resume V1 or train on partial
data. Finish and independently audit every parent/continuation before fitting.
Prepared learning_study_v2.py is local/unpinned, not registered or uploaded;
it uses audit_case_v2/audit_v2 and explicit process utility loading. No training
or strength result. Public cache unchanged (1,910 eligible both-team-top20 games).

Latest handoff, November 12 at 14:01 UTC: capacity qualification V2 completed
and independent audit passed; supervisor 3593752 absent. All 17 workers clean,
390 ordinary decisions matched across eight fresh pairs; the consumed capacity
case matched 31 preceding decisions and both restored follow-ups. Read
docs/action-value-capacity-findings-2026-11-12.md and coordinator
actionValueCapacityQualification20261112. No new corpus/model/strength games.
Next preregister a fresh bounded-work action-value corpus, using the qualified
capacity actor; adapt/version the passive corpus audit to verify its work receipts.
Do not resume/fill/fit failed V1 or rerun the completed qualification. Preserve the
failed progress-writer V1 and both exact failure diagnostics. No job known live;
verify source/compute ownership before dispatch. Public cache remains 1,910 games,
both teams top20; no additional downloads needed. Goal remains unachieved.

Latest handoff, November 12 at 13:58 UTC: capacity qualification V1 failed on
the immutable helper used for mutable progress, after 16 clean workers; one
unstarted. Original and partial evidence are preserved. V2 changes the progress
writer and passive zero-play-file handling only, with eight fresh paired seed
contexts and the explicitly consumed development replay. Job
sketch5-action-value-capacity-2026-11-12-v2, supervisor 3593752 verified live;
5/17 workers complete, no worker failures. Read its protocol and use
scripts/remote_action_value_capacity_status_v2.py. Actors unchanged; no training,
fresh corpus, default change or upload yet. Preserve all pinned inputs while live.

Latest handoff, November 12 at 13:54 UTC: corpus V1 failed after 561 clean source
workers and one collector rejection; 206 sources unstarted, no continuations or
training. Exact private replay proved a valid 96-iteration retained policy hit
the existing 8,192-node guard at 7,958 nodes; no timeout, belief or UCI failure.
Do not resume or fit V1. The isolated collector qualification is running as
sketch5-action-value-capacity-2026-11-12-v1, supervisor 3431611 verified live.
Read docs/action-value-capacity-qualification-2026-11-12.md and coordinator
actionValueCapacityQualification20261112; use scripts/remote_action_value_capacity_status.py.
It tests one consumed capacity-stop checkpoint and eight fresh paired contexts
(17 workers, up to 16 CPU lanes), exact private parity and restored follow-ups.
No bot policy/default changes, automatic fresh corpus, training or strength games.
Preserve pinned sources while live; all failures remain visible. Both teams must
be top 20 for public downloads; reuse the 1,910 audited cached games.

Latest handoff, November 12 at 13:24 UTC: action-value corpus remains live,
verified at 13:21:51 UTC with 294/768 completed source workers and zero failures.
Same job, plan, supervisor and locks as below. Unpinned local audit/metric
preparation passed results/local-action-value-audit-contracts-2026-11-12-v1/result.json
(four consumed development checkpoints and three archive negative controls).
Fitting code is only prepared/syntax checked, not executed or uploaded. Do not
mistake these checks for admission of the fresh corpus, training or strength.
No additional public downloads: reuse the 1,910 audited both-team-top-20 games.

Latest handoff, November 12 at 13:12 UTC: action-value corpus is running as
sketch5-action-value-corpus-2026-11-12-v1, verified supervisor 2623668. Read
coordinator actionValueCorpus20261112 and docs/action-value-corpus-2026-11-12.md;
use scripts/remote_action_value_status.py. All private-feature/model/storage/
grouping preflights passed; first 10 source workers completed without failure.
768 fresh source episodes, up to 6,144 paired continuations, 64 disjoint CPU
lanes, 160GiB aggregate and 8GiB worker RSS bounds. Completed large JSON evidence
is losslessly compressed with hash-verified readback; read .json.gz/.jsonl.gz
where originals were archived. Preserve receipts, checkpoints and failed work.
No new public data, automatic fitting, strength games, default change or upload.
Architecture, fitting seeds/hyperparameters and held-out gates are preregistered.
Finish collection and audit it independently before a separate fitting execution
plan. Do not duplicate or edit/upload pinned inputs while this worker owns them.

Latest handoff, November 12 at 12:55 UTC: stateful continuations completed and
passed independent audit; supervisor 2212175 absent. See coordinator
statefulActionContinuations20261112 and docs/stateful-action-continuations-results-2026-11-12.md.
All 128 continuations terminated, no failures/censoring; 31 emergency decisions
among 8,432. All 22 restored follow-ups matched (16 in selected eight parents).
Original-minus-alternative score was +0.78 percentage points, descriptive parent
95% interval −15.63 to +16.41; no aggregate superiority. A knight-file tactic is
useful development evidence, not a strength result. No model or default change.
Next design fresh grouped action-conditioned outcome learning against search
features; existing parents are consumed development data. No next job registered
or known live. Verify ownership before any dispatch, never rerun this batch.

Latest handoff, November 12 at 12:53 UTC: stateful paired action continuations
are running as sketch5-stateful-actions-2026-11-12-v1, supervisor 2212175.
All 12 source workers passed; 127 paired continuations completed without an
execution failure. Read coordinator statefulActionContinuations20261112 and
docs/stateful-action-continuations-2026-11-12.md; use the exact versioned reader
scripts/remote_stateful_actions_status.py. Both private controllers and completed
UCI histories are restored. This is a fixed-work diagnostic, not strength or
training. Finish all declared outcomes and independently audit before interpreting
rankings. No duplicate launch or source upload while pinned inputs are owned.
No new public downloads; both-team top-20 eligibility remains required.

Latest handoff, November 12 at 12:34 UTC: controller checkpoint V3 completed and
passed independent audit; supervisor 1945933 absent. See coordinator
controllerCheckpoint20261112 and docs/controller-checkpoint-results-2026-11-12.md.
Six private contexts passed observer parity; all 9 usable follow-ups matched live
original after restoring belief/Python state and replaying completed UCI queries.
Cold evaluator controls changed values in 5/5 and a move in 1/5. Preserve failed V1
(unclassified opening book) and V2 (wall-slice counters). V3 uses fixed-work,
off-clock updates; not an arena-strength result or interrupted-UCI qualification.
No games/training/default change. Next register on-policy paired continuations
with both players' private states; no next job registered. Public downloads still
require both teams in the saved top-20 snapshot; reuse the 1,910 audited cached games.

Latest handoff, November 12 at 12:12 UTC: checkpoint foundation completed and
independently audited; supervisor 1177190 absent. See coordinator
privateCheckpoint20261112 and docs/private-checkpoint-results-2026-11-12.md.
All six private contexts passed exact parent/off/restored policy parity and
29,778 matched interrupted-belief work items. Full 262,144-world checkpoint
export/restore took 0.195s and 15.2MB. This API restores belief only, not full
controller/blueprint/RNG/evaluator state. No training, strength games or default
change. Next define and qualify the complete policy-relevant continuation state
before collecting fresh state-consistent outcomes. No next job registered;
verify current processes/locks before dispatch. Do not rerun this completed study.

Latest handoff, November 12 at 12:09 UTC: exact private-belief checkpoint
qualification is running as sketch5-private-checkpoint-2026-11-12-v1, verified
supervisor 1177190. Read coordinator privateCheckpoint20261112 and
docs/private-checkpoint-foundation-2026-11-12.md. It adds an opt-in serialized
belief API and records actual solved policies, without claiming a restorable
whole controller. Separate native parent/candidate builds, production-cap and
interrupted-queue contracts, then six fresh private-prefix parity cases on six
lanes. Use scripts/remote_private_checkpoint_status.py. No automatic training,
games, default change or upload. Do not modify/upload pinned inputs while active.

Latest handoff, November 12 at 11:45 UTC: paired action continuations completed,
supervisor 507286 absent. All 15 qualifications and 240 continuations passed
independent audit, zero forfeits/censoring. Read coordinator
pairedActionContinuations20261112 and docs/paired-action-continuations-results-2026-11-12.md.
Historical score rankings agreed in 6 cases, reversed in 5 and tied in 4; eight
families give no clear aggregate advantage. The strongest reversal was a king
trap already avoided by the original solved policy. Six branches started from
empty cold-reconstructed belief; all are retained. No model or strength candidate
follows. Next design state-consistent targets with actual private belief/search
state and distinguish solved policy from historical readouts. No new job is
registered or known live; verify source/compute ownership before any dispatch.

Latest handoff, November 12 at 11:29 UTC: paired action-ranking diagnostic is
running as sketch5-paired-actions-2026-11-12-v1, supervisor 507286. Read
coordinator pairedActionContinuations20261112, docs/paired-action-continuations-2026-11-12.md
and its plan. All 15 private-prefix qualifications passed; 9/240 continuations
finished without failure at the check. Eight paired seeds per action/parent,
48 disjoint CPU lanes, two startup slots. Use scripts/remote_paired_actions_status.py.
Keep qualified continuation actors and all pinned inputs unchanged. No automatic
training, strength screen or default change; this is development action-ranking
evidence from eight families. Verify terminal status, fetch and independently audit
all outcomes before interpreting rankings. No new public games are needed.

Latest handoff, November 12: readout/response V2 completed with all eight
private pairs and independent current-value audit passed; supervisor354693 absent.
Read docs/readout-response-results-2026-11-12.md and coordinator readoutResponse20261112.
No strength games/candidate change. Uniform current/response best action matched
in8/8; median finite-tree gap.0270. Last-pass weighted surrogate differed in4/8,
but is not the full Resolve game or posterior probability. Preserve V1 startup
failure. Next proposal is paired out-of-tree action ranking using authentic
private continuations; no new study registered or known running. Verify ownership.

Latest handoff, November 12: readout/response V2 dispatched, supervisor354693.
Use scripts/remote_readout_status_v2.py with sketch5-readout-response-2026-11-12-v2.
Read docs/readout-response-repair-2026-11-12-v2.md and its plan. Eight fresh paired
private positions,128fixed iterations,20s diagnostic allowance; passive saved-tree
current-value/opponent-response analysis. No candidate or automatic games. V1
failed before bot construction on missing startup lock files; toy checks passed.
Preserve all V1 artifacts. V2 initializes/checks startup slots, actors unchanged.
Do not modify or upload pinned files while active; verify terminal evidence.

Latest handoff, November 12 at 10:58 UTC: monotonic-guard V2 completed all
8 safety games (4 points) and 24 screen games (12.5 points, 11W/3D/10L), zero
forfeits. It fails the 15-point advancement gate. Independent review passed all
32 games, 84 source pins and 1,182 runtime/input pins. Supervisor 3449176 was
absent at 10:51:39 UTC. No confirmation, promotion or upload. Read
docs/guard-monotonic-games-results-2026-11-12.md and the coordinator. Candidate
belief was empty on only 3/1,112 screen decisions; nine losses already had large
material deficits. Preserve the opt-in correction, all negative results and
the V1 preflight failure. The next question is consistent broader-world action
evaluation and opponent continuations, not another unvalidated guard stack.
No next experiment is registered or known running; check ownership first.

Latest handoff, November12 at10:43UTC: guard integration V1 failed before games
because a frozen-parent optional material guard hit its deadline. Three contexts
passed full parent/off parity; preserve V1 sources and missing failed-row evidence.
Fresh audit-method V2 is running safety, verified supervisor3449176. Plan
benchmarks/plans/sketch5-guard-monotonic-games-2026-11-12-v2.json; protocol
docs/guard-monotonic-games-repair-2026-11-12-v2.md. Actor/patch unchanged. Raw
fixed-work parity bypasses optional material guards in all arms; full production
guards remain enabled in8safety and24screen games. Qualification passed;2safety
finished1point/0forfeits at10:42UTC. Use scripts/remote_guard_games_status_v2.py.
Do not duplicate or edit/upload pinned sources. No automatic promotion/upload.

Latest handoff, November12 at10:37UTC: the separate integration/game study
sketch5-guard-monotonic-games-2026-11-12-v1 is live, verified supervisor3299290.
Read benchmarks/plans/sketch5-guard-monotonic-games-2026-11-12-v1.json and
docs/guard-monotonic-games-2026-11-12.md. Unchanged diagnostic patch on frozenv5,
no learnedprior/search/timing/belief changes. Four fresh private-prefix parent/off/on
comparisons and edge contracts precede8short-clock safety and24normal-clock games.
Up to24parallel lanes,2startup slots,64GiBaggregate. Use
scripts/remote_guard_games_status.py. Do not duplicate, modify or upload pinned
sources while active. No automatic confirmation, default change or arena upload.

Latest handoff, November12 at10:34UTC: public-prior V2 completed cleanly at
11.5/24 versus Uniform and13.5/24 versus frozenv5; neither advances. See
results/public-prior-games-review-2026-11-12-v2.json. Its gameplay review exposed
a material-prune bug that can redirect to certain sampled king loss. The separate
sketch5-guard-monotonic-2026-11-12-v1 diagnostic completed and passed independent
review:223private contexts,446comparisons,all36adverse redirects corrected,
1028synthetic comparisons,57source/1155runtime pins unchanged. No games or default
changes. See docs/guard-monotonic-results-2026-11-12.md. Next separately qualify
full turns and terminal/unsupported-action contracts before fresh gated games.
No known live job; verify status before dispatch. Preserve all prior negatives.

Latest handoff, November12 at10:02UTC: public-prior foundation V2 completed and
passed independent review (8/8private histories); learned/uniform final moves
matched in all8, so no strength claim. First games V1 finished8short games,
3/8points, zero forfeits, but the private-feature audit compared wire clocks
(9decimals) to replay clocks(6decimals). Passive corrected audit passes all8;
V1 remains failed and archived. New audit-only V2 is dispatched as
sketch5-public-prior-games-2026-11-12-v2, supervisor1970736. Read
benchmarks/plans/sketch5-public-prior-games-2026-11-12-v2.json and
docs/public-prior-games-repair-2026-11-12-v2.md. Same actors/model/native,
fresh954seed ranges,8safety then24vsUniform+24vsfrozenv5, up to24parallel lanes.
Use scripts/remote_prior_games_status_v2.py (or corrected non-versioned reader);
the original V1 status reader checked the wrong worker basename. Do not duplicate
or upload pinned sources while active. No automatic confirmation/default/upload.

Latest handoff, November 12 at 09:46 UTC: V1 public-prior qualification failed
candidate compilation (missing closing Rust delimiter), before any diagnostic
cases. Its original sources are preserved in the output registered-sources.zip.
V2 repairs only the delimiter, uses eight fresh private prefixes, and is live
as sketch5-public-prior-foundation-2026-11-12-v2, verified supervisor 1633555.
Read docs/public-prior-foundation-repair-2026-11-12-v2.md and its plan; inspect
scripts/remote_prior_status.py before acting. Do not duplicate or upload pinned
changes while it runs. Same model/gates/budgets, no automatic strength games.

Latest handoff, November 12 at 09:39 UTC: public-prior foundation V1 is live,
verified supervisor 1414685. Plan benchmarks/plans/sketch5-public-prior-foundation-2026-11-12-v1.json;
runner benchmarks/public_prior/study.py. It builds exact released-v5 parent and
opt-in native selector, qualifies portable frozen Current inference, then runs
eight private-prefix comparisons against Uniform and default-off controls.
This is a new full-support exploration role, not a retrospective pass of the
failed imitation top-three gate. No strength games or automatic integration.
Use scripts/remote_prior_status.py; source/compute locks are owned by
scripts/learning/prior_worker.py. Do not duplicate or upload pinned changes
while it runs. Inspect the protocol and terminal evidence before next action.

Latest handoff, November 12 at 09:11 UTC: public-policy model V1 is terminal
completed (230.24s), with independent server weight replay and fetched audits
passed. All six fits/240 checkpoints preserved. Current was locked from validation;
its test log loss improved17.06%/17.31% over Linear, but top-three coverage was
50.90%/51.04% overall and44.55%/45.17% after the opening, failing the declared60%
gate. CPU latency passed1.01/1.04ms single and19.03/21.74ms batch32. Do not rerun,
tune on consumed splits, promote Memory after test, integrate or launch games
from this failed admission gate. Results: docs/public-policy-model-results-2026-11-12.md;
review: results/public-policy-model-review-2026-11-12-v1.json. All source/runtime
pins unchanged, no failure/forfeit claim hidden by the aggregate.
The next selected question is a separately declared, full-support exploration
prior with fresh private histories and a uniform exploration control. Inspect
the frozen Linux search implementation before registering exact semantics;
no such integration or diagnostic is registered yet. No known live research
job; verify current processes/locks before dispatch. Defaults remain unchanged.

Latest handoff, November 12 at 09:06 UTC: the separately registered public-policy
model comparison is live as `sketch5-public-policy-model-2026-11-12-v1`, supervisor
675736, two GPUs and two disjoint four-logical-CPU lanes. All synthetic CPU/CUDA,
private encoding and data split contracts passed before training. Six fixed fits
(Linear/Current/Memory, two seeds, 40 epochs) precede a validation-only arm lock
and one held-out evaluation. No prediction or strength result is available yet.
Protocol: benchmarks/plans/sketch5-public-policy-model-2026-11-12-v1.json.
Use scripts/remote_public_status.py for this exact versioned supervisor; ordinary
remote_compute status can misclassify it. Dispatch is remote_public_learning.py;
do not dispatch another copy or change/upload pinned sources while it owns them.
Require independent saved-probability/weight audit and both prediction/CPU latency
gates before proposing separate playing integration. No automatic games/default.

Latest handoff, November 12 at 08:50 UTC: public-policy foundation V1 completed
and passed independent review. All 1,910 top20-versus-top20 source games and
186,596 private legal decisions passed; 44,756 top-five teacher decisions were
exported and independently rechecked. Groups are frozen at 228 train / 50
validation / 54 test; Farsight has no test rows, so do not claim coverage or
reroll the split. Review: results/public-policy-foundation-review-2026-11-12-v1.json.
Findings: docs/public-policy-foundation-results-2026-11-12.md. No public model
has been fitted or registered, and no playing integration follows. Next register
a bounded private action-prior comparison, with grouped/phase-specific prediction
and CPU latency gates, before any fit. No known live research job; verify status
before dispatch. Keep all public data separate from consumed private-model sets.

Latest handoff, November 12 at 08:27 UTC: the private-belief model comparison
`sketch5-belief-value-model-2026-11-12-v7` is terminal COMPLETED with a failed
prediction gate. All eight fits, 320 checkpoints and the one-time held-out
evaluation passed independent integrity/provenance review. Joint Brier errors
.15921/.15285 are worse than calibration .11046/.11038; both joint seeds fail.
CPU latency passed (8.66/10.17 ms p95). No strength games or integration follow.
Review: `results/belief-value-model-review-2026-11-12-v7.json` (8,962 local /
8,964 remote pins); findings: `docs/belief-value-model-results-2026-11-12.md`.
The supervisor exited at 08:26:27 UTC. No currently known live research job;
verify processes/locks before dispatch. Never rerun the completed comparison or
tune on its consumed held-outs. All previous execution failures remain preserved.

The next selected direction is learning private action proposals from stronger
public teachers, then testing their contribution to search. First qualify the
private-history exporter/legal masks and freeze teacher selection, weighting,
family splits and diagnostic gates before fitting. No public model or training
split has been registered. The passive public census is complete:
`results/public-top20-coverage-2026-11-12-v1.json`; 1,910 games, 44,756 top-five
teacher decisions, 138 matchups and 1,835 full/prefix trajectory components.
Coverage is uneven: rank two has 14 games, rank six none, and Fogitos v4 is
included. See `docs/arena-learning-corpus-2026-11-12.md`. Do not equate this
corpus or imitation accuracy with a top-five bot. Keep its data separate from
all consumed private-model families and the paused scouting automation.

Use `python3 scripts/remote_learning_status.py --id JOB` to verify this learning
supervisor. The historical remote_compute status reader recognizes only the old
remote_worker.py and can incorrectly report the versioned learning supervisor as
stale. Continue using remote_compute.py for selective fetch/upload. The new
status tool checks the exact live script and job arguments; do not restart from
an old reader's stale classification. Dispatch is remote_learning_v5.py, with
the qualified lexical `.venv-attacker-v1/bin/python` and repository UV_CACHE_DIR.

The full IPC collection review is
`results/belief-value-holdout-review-2026-11-12-v2.json`: 144 games, zero forfeits
or censoring, 8,194 private decisions, maximum 11.493 ms logging, 85 local and
1,197 remote pins unchanged. The sealed model inventory is
`results/belief-value-model-inputs-2026-11-12-v3.json`: all 335 old development
parents plus these 144 fresh games. The independent model data review passed
25,954 rows, grouped 140 train / 31 validation / 29 test. Test rows were kept
separate and evaluated once after all eight validation selections.

Completed model V7 used four arms (calibration, private history, belief marginals,
joint sampled worlds), two fixed seeds, 40 epochs, predictive and CPU latency
gates. It predicts recorded-policy outcomes at reached roots; it is not a
counterfactual leaf evaluator or a playing bot. No strength game, integration,
default promotion or arena upload follows automatically, even on a pass.
Source/binary/model pins, all 320 checkpoints and failures must be preserved.

The earlier corpus V2 engineering failure remains failed (335 played,
49 unadmitted, five logging-time violations). Its complete integrity-audited
335 games are development-only under the new protocol. The entire failed
144-game buffered holdout V1 is excluded: one 60-record actor stream was lost
at shutdown. Qualified parent-owned IPC recording prevents reliance on actor
teardown; snapshot/serialization/send still count on turn. Its transport,
fixed-work parity and short-game qualification passed independently.

Prior model execution failures remain preserved: V3 failed imports before a
worker existed; V5 passed contracts but failed package inventory because the
home uv cache was unavailable, before export or fitting. Launcher V3's explicit
system interpreter qualification failed; V4 passed the exact learning
interpreter. Repository-cache environment preflight passed byte-for-byte.
Separate GPU qualification reproduced the deterministic CUDA adaptive-pooling
backward error and verified equivalent fixed 2x2 pooling, all four arms and
empty/256-world samples. V7 is the first fitted attempt; these pretraining
repairs used no held-out predictions. V4/V6 models were never fitted. Preserve
all historical plans, modules and failed outputs.

The user-authorized public collection is COMPLETED and independently audited:
1,910games/186,596plies under data/public-top20-2026-11-12-v1. Both teams are
top20and both played versions active in its frozen snapshot. Review
results/public-top20-rules-review-2026-11-12-v1-final.json. No private endpoints
or token, no public training split/model. Do not restart collection. Keep it
separate from private-belief experiments and the paused scouting automation.
The newest history-value V2 study is completed and independently audited. Six
models on43archival families passed data/provenance/latency checks but both
history seeds failed held-out prediction. History Brier .261/.209 versus
calibration .158/.173; no integration. V1 stopped before training on a virtualenv
path error; preserve it. See docs/history-value-results-2026-11-12.md and
results/history-value-review-2026-11-12-v2.json (495local/496remote pins,
240checkpoints). The fresh corpus job above supersedes this next-step note.
Previously: inspect qualified frozen-v5/population
launchers and raw private telemetry, then design a fresh belief-conditioned
branching corpus with grouped splits and logging/action parity. Do not retune
these consumed holdouts, rerun completed studies or auto-launch games.
The latest user steering prioritizes fundamental architecture over further small
guards. The main track is continual imperfect-information search; see
docs/continual-search-architecture-2026-11-11.md and coordinator
`continualSearchArchitecture`. Its eight-tree foundation and the V8 native
continuation qualification passed on Sketch5. V8 processes actual consecutive
private observations and retains both players' within-search histories, with
seven of eight contexts retaining expanded analysis. The separate V1 grouped
Resolve diagnostic passed 216 exact oracle passes and eight saved-tree audits;
39 retained histories in one retrospective context had unsupported blueprint
mass and were reported explicitly. The explicit current-search entry/new-root qualification, V2 basic controller and
V1 mixed Resolve/Maxmargin controller mechanics have passed. The mixed diagnostic
passed 576 oracle updates and 48 short on-policy decisions with zero emergency or
zero-entrance readouts.18 decisions carried histories, 10 retained expanded analysis;
three cold restarts hit the 8192-node capacity and transfer reached 0.542s.
The native-boundary V1 study failed overall on a Python-reference policy deadline;
two startups exceeded13s. Preserve its failure and missing attempted-row evidence.
Its31 paired boundary audits matched (max3.33e-16),97.54x phase speedup.
The subsequent native-private-conditioning V1 qualification PASSED:37 exact
private-transition audits,30 rule-fixture comparisons,70 invalid-input rejections,
576 resolver updates and41 legal within-budget decisions across4parallel episodes.
36 decisions carried histories;19 retained expanded analysis. Zero emergency,
evaluator restart/hardkill,overshoot,capacity restart or zero-entrance readout.
Conditioning phase81.67x faster in paired comparisons; total observed transfer
max0.09891s. All startups4.23-9.83s passed13s on this run. Independent review:
results/continual-native-condition-review-2026-11-11-v1.json (159pins).
The isolated full-game V1 failed auditor preflight before games; V2 completed
four safety and16screen games, then stopped for two13second Stockfish startup
forfeits. Independent review passed: screen7/8 versus matched cold,5/8 versus
frozen Fogitos v5 including both forfeits;32games never started. Do not resume,
rerun or treat this failed partial cohort as advancement. Review:
results/continual-fullgame-review-2026-11-11-v2.json (171local/1390remote pins).
Full-game V3 is now terminal FAILED and independently audited: all four safety
and 48 screen games completed. Screen 13.5/24 versus cold (13W/1D/10L,
including one candidate invalid-exit-value crash) and 5.5/24 versus frozen v5
(5W/1D/18L, zero forfeits). Neither advances. All 104 initializations completed
under admission limit two; source/binary hashes unchanged. Reviews:
results/continual-fullgame-review-2026-11-11-v3.json and
results/continual-startup-admission-review-2026-11-11-v3.json.
The separate exploration diagnostic sketch5-continual-exploration-2026-11-12-v1
is completed and independently audited. All8 paired private contexts passed;
balanced root/player scheduling restored both roles in5even-root cases, changed
only1move and did not improve immediate king-danger counts. Exposed frontier
values were correct. Two sampled root sets omitted all dangerous worlds for the
chosen move (134/10352 and5/316 in full compatible sets,0/32 sampled). These are
diagnostic counts, not calibrated opponent probabilities or original timed roots.
See docs/continual-exploration-findings-2026-11-12.md and
results/continual-exploration-review-2026-11-12-v1.json (186local/309remote pins).
The decision-directed discovery diagnostic sketch5-continual-discovery-2026-11-12-v1
has completed and passed independent review (190 local/313 remote pins). All8
historical contexts/24decision arms completed. Directed additions changed2moves
versus equal-size random additions, lowering immediate king-danger counts in both;
only1gained previously absent threat support, the other reweighted existing danger.
A third Kxe2 remained selected with all five dangerous roots represented. Its
exact postmortem reproduced the choice: opponent king capture has probability 1
and value -1 in those roots, but weighted Kxe2 remains above the alternatives.
See docs/discovery-clock-v1-review-and-v2-2026-11-12.md.
Clock V1 failed two prior-ledger setup assertions and exceeded declared lanes.
Clock V2 passed independent review: 16 legal, timely decisions, 16 refinements,
six augmentations, eight lanes, 225 local/348 remote pins, no emergency moves or
evaluator restarts. Historical prefix preparation was off-clock; this is not
strength evidence.
Job sketch5-discovery-fullgame-2026-11-12-v1 is terminal and independently audited:
all eight safety and 48 screen games completed, with up to 16 concurrent games.
Its only postqualification repair was an atomic
capacity precheck that retains the completed initial policy. Remote native
parity, atomic refusal, controller publication and nine passive-auditor negative
controls passed. All eight safety games passed independent review: 3/4 against
v5, 2/4 against random, 312 candidate decisions and no emergencies or forfeits.
Both 24-game screens scored10.5points:9W/3D/12L versus random additions,
10W/1D/13L versus frozenv5. Neither advances. Zero forfeits/clock/provenance errors;
236local pins and1455remote hashes unchanged. All112startups passed. Only1/1784
screen decisions exhausted belief, versus random; none of998v5 decisions did.
Review: results/discovery-fullgame-review-2026-11-12-v1.json; findings:
docs/discovery-fullgame-results-2026-11-12.md. Do not restart/reroll this cohort.
The simple zero-both-reach pruning census failed its25%criterion (13.93%median,
almost all frontier leaves). Preserve the negative result. The next sampled
regret solver foundation is now implemented and terminal: job
sketch5-sampled-solver-foundation-2026-11-12-v1 completed45finite-game runs.
Mechanics passed (poker equilibrium, exactrawupdates,8privategraphperfectrecall),
but runtime was1.31xdense at matched work, failing the<=.80efficiencygate.
Independent review: results/sampled-solver-foundation-review-2026-11-12-v1.json
(14local/15remote hashes). No chess engines, strength games or integration.
Preserve this negative result. The separate external-sampling V1 diagnostic is
also completed and independently audited: 133 finite-game runs, eight lanes,
17 local/18 remote pins, all mechanics passed. Its equal-time usefulness gate
failed (median gap ratio 1.419 >0.80), despite a 0.640 gap ratio at equal node
work; runtime at equal work was 2.226 times dense. No engines or full games ran.
See docs/external-sampling-results-2026-11-12.md and
results/external-sampling-review-2026-11-12-v1.json. Do not rerun either study.
The native dense/external-sampling V1 comparison is also completed and audited:
154 finite-game runs, eight lanes, 21 local/23 remote pins and two unchanged
binaries. Both release and UBSan/bounds/assertion builds passed raw-delta,
explicit-trajectory, graph-rejection and poker checks. The equal-time gap ratio
was 2.835, failing <=0.80. All 32 paired root policies had the same top action.
See docs/native-sampling-results-2026-11-12.md and
results/native-sampling-review-2026-11-12-v1.json. Do not rerun or integrate it.
Sampling optimization on these development graphs is deferred. The next bounded
direction is authentic private-history continuation values. V1 failed before
actors on a referee dependency import; V2 passed7/8qualifications but stopped
on a timed material-guard incompleteness. Preserve both. V3 separates fixed-work
raw-search reproducibility from timed guards, uses fresh895seeds, and passed
all8qualifications/32private-history reconstructions. All32normal-clock
paired continuations completed on25Sketch5 lanes in428.81s; independent audit
passed28local/1126remote pins,96startups,2066decisions and all rules/clocks.
Zero forfeits/censoring; eight emergencies,492incomplete timed guards retained.
12of16branches varied outcome across two seeds. Only four development families:
no model accuracy or strength claim. Review results/continuation-value-review-2026-11-12-v3.json;
report docs/continuation-value-results-2026-11-12.md. Do not rerun the completed
job sketch5-continuation-value-2026-11-12-v3. No current live job. Next inventory
authentic development-eligible private histories before registering a larger
grouped value/policy-conditioned dataset; exclude reserved confirmation data.
Plan benchmarks/plans/sketch5-continuation-value-2026-11-12-v3.json; runner
benchmarks/continuation_value/study_v3.py. No learned model or playing integration.
No automatic
confirmation, default change or upload.
Cross-turn tree reuse remains disabled. The post-decision analysis tool is
benchmarks/continual_search/analyze_discovery_games.py. Future architecture
questions are in docs/architecture-next-questions-2026-11-12.md; they are not a
second registered study or instructions to alter the active one.
The old exit-value crash remains unconfirmed roundoff: log exact offending values
and qualify a numerical repair before another continual full game. Preserve all
prior results and do not rerun either completed screen or this diagnostic.
Do not rerun completed mechanics studies. Frozen files must remain unchanged.
Keep V1 controller/root-initialization and startup failures. The mixed controller
still uses simultaneous updates, zero gifts, top-one commit and capped beliefs.
Do not rerun completed mixed V1, controller V2,
entries, resolver, V8 or foundation jobs, or automatically launch strength games
from these mechanics gates. Preserve
V1-V7 failures; V8's placement selects disjoint NUMA-local lanes by a short
availability sample while keeping private searches parallel. The proposed
exact-belief king override is deferred before implementation.

As of November 11, the 72-game Misty issue cohort is complete: growth 9/24,
tactical refresh 10/24, combined 10/24. Its final 34 games ran with 30 parallel
workers under the user compute amendment. No arm advances; preserve the five
games with incomplete-guard audit failures as well as all legal outcomes.
See docs/misty-issue-parallel-results-2026-11-11.md. Do not launch either the old
serial remainder or another copy of the completed parallel job.

The persistent-history likelihood diagnostic failed availability and efficacy;
the frozen learned move prior passed prediction but failed Linux CPU latency.
Neither is integrated into a playing bot. Preserve failed gates and checkpoints,
and register a genuinely new hypothesis before new validation. Defaults and
paused automations remain unchanged.

Update coordinator and dated reports when substantive evidence changes. Repository
archives are static snapshots: they must not overwrite newer results or imply that
missing runtime binaries/weights are present. The archive/restore tools only copy
and validate evidence; they never launch experiments.
