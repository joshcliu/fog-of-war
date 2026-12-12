# Proposed continuation after a pre-game admission stop

Status: approved by the user on November 2, 2026: “Amend protocol: retain 11 and
finish the original 100 (recommended)”. Implementation is in
`benchmarks/run_misty_confirmation_continuation.py`; dispatch still requires the
existing diagnostic to release its locks and the continuation's remote preflight.

The unchanged 18.5/24 candidate has completed 11 of its registered 100 normal
games: 9 wins, 2 losses, no forfeits. Eight preceding safety games also passed.
The worker stopped before launching game 12 (1592106 White), because it could
not collect three consecutive acceptable server-pressure samples in 15 minutes.
The stopped-cohort audit verified every played game and the absence of an
attempt at the pending game. This is a host-admission failure, not a game loss.

The original protocol's stopping clause says: “A corrected experiment requires
fresh protocol and seeds.” Consequently, continuing this cohort needs an explicit
amendment; a new worker must not silently restart the old runner or replace seeds.

## Approved amendment

Finish the original 100-game schedule without repeating any game or discarding
any outcome. Retain all 11 completed results and all eight safety results. Play
only the original 89 unattempted seed/color entries, starting at 1592106 White.
Keep the candidate, opponent, runtime, flags, process-local THP policy, CPUs,
memory limits, clocks and success criteria unchanged. Count the admission failure
in the infrastructure ledger and report the amendment alongside the final score.

Preserve all existing artifacts read-only. A new continuation directory contains
the amendment, original evidence hashes, a validated reference to each inherited
result, its own attempts and an aggregate ledger. Before any launch, remotely
verify frozen artifacts, the passed stopped-cohort audit's evidence hashes,
original schedule prefix, absence of any pending attempt, and exclusive ownership.
Never rerun a seed/color for which a match process was started, even if its result
is incomplete. Such an inconsistency stops the study for review.

Do not relax host eligibility: retain three consecutive 20-second samples,
load <= 0.75 per logical CPU, CPU PSI <= 10%, memory-full PSI <= 0.5%, and the
existing affinity and resource limits. Retain the 15-minute per-admission wait.
If it expires before a game starts, record an availability suspension and exit
without a game attempt. A future continuation may retry only admission to that
same unattempted game after an explicit live-status and ledger audit. No game is
started on an ineligible host. The original three-hour cumulative wait budget is
not reset silently; consuming it requires another review before further waiting.
Any actual startup, legality, clock, provenance, memory or game-process failure
still stops the cohort for review and remains counted.

The amendment is chosen without using confirmation moves to tune the bot and
applies to availability interruptions regardless of the running score. Complete
all 100 scheduled games; never select a favorable subset or stop for success.
Require >=60 points, paired 95% interval lower bound >50%, zero forfeits and clean
audits. This remains only confirmation: independent replication, other-opponent
checks and the separate fresh >=20/24 milestone remain required.

Remote preflight must reject mismatched hashes, duplicated or reordered seeds,
missing results, modified inherited files and evidence of an already-started
pending game. It must verify inherited plus remaining entries equal the exact
original 100-game schedule, and test accounting of an admission suspension
separately from a launched-game failure. No engines or games run in local checks.

## Alternative

Keep the old stopping clause: archive 9/11 as an incomplete cohort and register a
new 100-game confirmation with fresh seeds once host readiness is demonstrated.
Do not pool the 11 games into that new result. The same host eligibility, resource
and final success thresholds would apply. The original stopped evidence remains
visible. This costs 11 additional games and does not itself solve repeated
availability interruptions.

## Evidence

- Original protocol: `benchmarks/plans/sketch5-misty-resolve-confirmation-thp-2026-11-02-v1.json`
- Audit: `results/misty-resolve-confirmation-thp-review-2026-11-02/stopped-cohort-audit-v2.json`
- Original results: `results/sketch5-misty-resolve-confirmation-thp-2026-11-02-v1`
- Latest resource snapshot at review: `results/misty-resolve-confirmation-thp-review-2026-11-02/resource-after-stop.json`

The separate four-arm diagnostic may finish while this choice is pending. It
cannot change the confirmation candidate or authorize continuation by itself.
