# Repair selection and five-opponent validation readiness

The active goal still requires one unchanged candidate to score at least 18/24
in fresh balanced-color games against **all five** stored opponents: Linux
Adaptive, auxiliary recovery, bounded opening Misty, resolving Misty v1 and Idle
Budget. The current two-arm repair screen is an exploratory comparison against
Idle Budget; it does not itself satisfy that goal or authorize promotion.

The prior five-opponent dispatch implementation was specific to the timing
cohort's three arms, 96 games and timing flags. Reusing its selection logic for
the repair study would be incorrect. A separate
[binding contract](../benchmarks/misty_seed_once/validation.py) now reconstructs
all 21 preflight attempts and 64 full safety/screen attempts for the repair
protocol. It requires both complete, clean screens and recomputes the existing
15-point selection rule, including the combined arm's declared tie-break. A
partial success or a failed safety attempt cannot select a candidate.

The subsequent binding preserves the selected adapter, native-manifest identity
and full flag list, plus every frozen opponent's identity and flags. It keeps
the common resources and clocks, requires disjoint random streams, and checks
the intended 20 safety plus 120 strength schedule. The goal stays at 18/24
against each opponent. Confirmation and default promotion remain separate.
The historical roster supplies opponent identities and resources; a future
protocol will bind this repair study as its selection source, rather than reuse
the roster's historical early-guard selection condition.

The [non-playing harness](../benchmarks/misty_seed_once/validation_harness.py)
passed its [registered checks](../results/macos-misty-seed-validation-contracts-2026-11-04-v1/gate.json):
five synthetic selection scenarios, ten rejected cohort corruptions and eleven
rejected candidate/opponent binding corruptions. The synthetic schedule has
140 entries and covers all five opponents. These are in-memory fixtures, not
allocated game seeds, played matches, candidate scores or strength evidence.

The separate [execution runner](../benchmarks/misty_seed_once/validation_study.py)
is now implemented. It checks terminal source-study evidence, selected native
identity, source and opponent hashes, private replay audits, whole-run and
per-game time limits, and the unchanged five-opponent schedule. It stops on a
failed attempt and preserves the failed replay. Even a qualifying final score
requires an independent terminal audit; it cannot automatically promote a bot.

Its [read-only runner checks](../results/macos-misty-seed-validation-runner-2026-11-04-v2/gate.json)
passed: 280 synthetic command cases cover both possible selected arms and both
colors; 20 terminal-evidence corruptions and two unregistered commands were
rejected. Four saved real startup replays passed persistence checks, and all 12
deliberately damaged copies were retained as failures. No bot or new game ran.
The first harness attempt is preserved as an infrastructure failure: the local
sandbox denied process-priority and memory-monitoring operations before checks
completed. V2 used the identical code with the required execution permission,
the compute lock, a fresh output directory and the original resource monitor.

No repair has been selected. No five-opponent strength protocol has been bound
or dispatched. The [repair-cohort reviewer](../benchmarks/misty_seed_once/cohort_review.py)
has now passed its [34-game closed-prefix audit](../results/macos-misty-seed-closed-review-2026-11-04-v4/audit.json):
all 21 preflight attempts, the complete seed-only arm (eight safety and 24
strength games), and the first two combined short-clock safety games, totaling
3,493 decisions. Seed-only finished at 14.5/24, below advancement. The combined
arm remains in progress. The reviewer recomputes game accounting,
checks private wire streams, clocks, commands, source identities and admission,
and describes incomplete enumeration and recovery activity. Prefix mode always
returns no selected arm. Terminal mode additionally requires the exact worker
absent after successful completion, all 64 game records, and the independent
selection contract; that mode has not yet run on the live cohort.

The full terminal replay/provenance audit and fresh seed registration remain
prerequisites. The live repair job and its pinned sources were not changed by
this local work.
