# Working rules

Read README.md, docs/development.md, docs/research-status.md and the relevant
preregistered protocol before changing a candidate or starting a job. Historical
instructions are preserved in docs/history/research-instructions-through-2026-10-27.md;
they are a record, not requests to restart old jobs.

## Compute and ownership

- The user now explicitly requested local execution as a supported alternative.
  Make defaults to COMPUTE=local; COMPUTE=sketch5 selects the shared server. Local
  setup, builds, tests and matches are authorized when deliberately selected.
  Existing preregistered server cohorts remain on Sketch5 with their locked
  resources; never silently move them to the laptop or mix local/server scores.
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
- Timed matches stay sequential: parallel timing calibration failed. At most four
  pinned lanes are allowed for previously validated fixed-work diagnostics under
  the parent lock. GPU training is restricted to its explicitly authorized bounded
  pilot protocol; it does not authorize arbitrary parallel strength games.
- Both research/scouting automations are paused. Keep the user-stopped root128
  confirmation stopped and the auxiliary-recovery 100-game extension on hold.
- No paid services, arena uploads, GitHub pushes, external publishing or changes
  to the default bot without explicit authorization. A passing screen alone is
  never sufficient to promote a default.

## Scientific controls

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

The adaptive-time screen finished at 12/24; no confirmation or promotion.
Independent belief preservation is running as sketch5-belief-preservation-v1,
coordinator key beliefPreservationStudy, output
results/sketch5-belief-preservation-2026-10-27. Read live status before acting.
Protocol: benchmarks/plans/sketch5-belief-preservation-2026-10-27.json.
Runner: benchmarks/run_belief_preservation_study.py.

Mutually exclusive --belief-storage exact|backlog modes share only the frozen
Linux incumbent. No other experiments are combined. Preflight, default-off parity
and 12 private-history oracle streams gate 8 safety and 24 normal-clock games per
arm. Both arms passed initial gates. Finish all eligible screens before selection;
there is no automatic confirmation. Preserve all earlier failed cohorts and
partial results. Do not restart historical --stage all runners during cleanup.

Update coordinator and dated reports when substantive evidence changes. Repository
archives are static snapshots: they must not overwrite newer results or imply that
missing runtime binaries/weights are present. The archive/restore tools only copy
and validate evidence; they never launch experiments.
