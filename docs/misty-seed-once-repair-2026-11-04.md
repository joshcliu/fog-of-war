# First-information-set initialization repair

The user requested correcting the confirmed solver mismatches as part of v2.
The existing release archive is frozen Idle Budget; the repair has separate
source copies, binaries, outputs and experimental flags.

## Bug and patch

`seed_expansion` previously assigned a fresh one-hot regret vector on every
expanded history. Several histories can belong to the same information set.
Expanding a later history could therefore overwrite learned regrets while
leaving predictive regrets, visit counts and value sums intact. Previous native
fixtures and instrumented private searches reproduced this state inconsistency.

Obscuro initializes the local regret minimizer only on the first expanded history
of an information set. See [section 3.8.6, printed page 51](https://csd.cmu.edu/sites/default/files/phd-thesis/CMU-CS-25-121.pdf#page=78).

The opt-in patch records whether an information set has been initialized. Every
new expansion still receives its own child leaf values. Later expansions preserve
the existing regret minimizer, including explicitly seeded state. A full tree
reset clears the marker; preserving information sets preserves their markers.
The feature defaults off and cannot be toggled on a live tree. The controller
experiment continues to use fresh trees, as the frozen checkpoint does.

## Registered comparison

Two independently built candidates share frozen Linux Idle Budget:

1. **Seed only:** the first-information-set initialization repair.
2. **Combined correctness:** that repair, the existing fixed-profile
   counterfactual opponent-reach correction, and private own-castling history in
   information-set keys.

The second arm includes only information known to the corresponding player in
the simulated world. Hidden opponent rights and pieces must remain merged when
private histories do not distinguish them. No new timing, root count, belief
capacity, guard thresholds, evaluator or sampling model is included.

Native state contracts cover both players and evaluation perspectives, shared
and distinct information sets, child values, expansion order, full/carryover
resets, empty/invalid expansions and explicit regret initialization. Default-off
native and full-controller fingerprints must match the frozen parent. The
combined arm additionally runs the independent 36-case counterfactual oracle and
14 private-partition controls. Two previously inspected private positions are
development regressions, not held-out performance evidence; their fresh seeds
must reproduce the old reset and eliminate resets in repaired searches within
the original deadline and evaluator contracts.

Only after all checks pass does each arm run four short-clock safety games, four
180+2 safety games, and 24 balanced-color games against frozen Idle Budget.
Both screens must finish before selecting at most one candidate. The selection
rule is at least 15 points, zero forfeits on either side and clean provenance and
clock audits; highest score wins, with the combined repair preferred on a tie.
Any failure stops for review. There is no automatic confirmation, default change,
or website upload.

## Execution evidence

V1 stopped at its initial provenance check before building or drawing any seeds:
the source uploader's allowlist omitted Rust `.inc` fragments, including
`method.rs.inc`. The old output and protocol are preserved. The transfer repair
adds `.inc` to the existing source-file allowlist. It changes no bot algorithm.

The [V2 protocol](../benchmarks/plans/sketch5-misty-seed-once-2026-11-04-v2.json)
uses new output/build directories and fresh seed ranges, with unchanged candidate
definitions and gates. V2 passed both builds, six native parity cases per build,
eight state contracts per arm, the 36-case/216-pass reach oracle, 14 private
partition controls, and both full-controller private comparisons. The old solver
overwrote visited state 21 and 4 times; seed-only preserved 27 and 8 visited
expansions, and the combined arm preserved 4 and 4, with zero overwrites in each.
Different call counts reflect different searched trees, not a common denominator.

The first short-clock safety attempt, 2393101 White, then forfeited during
initialization, with zero accepted moves. `argparse` prefix matching treated
the downstream `--seed` option as `--seed-once`; the final controller therefore
received no required seed. This is an adapter integration failure, not a lost
played position. It remains a failed attempt with score zero. The cohort stopped
before strength games. The independent
[closed-evidence audit](../results/misty-seed-launch-review-2026-11-04-v1/audit.json)
verified the native checks, identities, full-controller parity and failed replay.

The [V3 protocol](../benchmarks/plans/sketch5-misty-seed-once-2026-11-04-v3.json)
disables abbreviations in this wrapper, verifies candidate module paths on the
actual adapter route, and adds eight two-ply wire diagnostics covering both arms,
both colors and feature off/on. A local CLI regression reproduces the old defect
and checks separate and equals-sign seed syntax. V3 uses fresh source/build
directories and seeds; the bot algorithms, clock limits and strength gates are
unchanged. It is dispatched as `sketch5-misty-seed-once-v3` (PID 2857716).
Current state is recorded under `seedOnceCorrectnessStudy` in the coordinator.

V3's CLI regression, both builds and all eight wire diagnostics passed. A
separate local [read-only audit](../results/misty-seed-wire-audit-2026-11-04-v1/audit.json)
verified the exact launch commands and frozen flags, all 16 accepted moves,
both private streams and clock accounting. Sixteen command corruptions and
eight clock corruptions were rejected. These capped startup games are excluded
from playing-strength scores. The fresh native/private preflight continues before
full safety games; no V3 strength result is available yet.

The sealed V3 manifests also match V2's native binaries byte-for-byte, with all
54 copied source files matching in each arm. This separate
[version provenance check](../results/misty-seed-wire-audit-2026-11-04-v1/native-version-parity.json)
supports treating the CLI change as an integration repair. It does not waive
the fresh V3 gates or convert development diagnostics into strength evidence.

These development probes are mechanism evidence only. Seed-only selected the
same final moves as the control in both positions; the combined repair changed
the second decision, but no continuation outcome was evaluated. Correctly
preserving learned state is not yet evidence of stronger play or a cure for
belief exhaustion.

## November 5 00:44 UTC: seed-only screen complete

The isolated initialization repair finished **14.5/24 (11 wins, 7 draws,
6 losses)** against frozen Linux Idle Budget, with zero forfeits or other
technical failures. It falls below the preregistered 15-point advancement rule.
The combined repair is still running its independent safety stage; the complete
cohort remains required before selecting any candidate.

The [independent closed-prefix audit](../results/macos-misty-seed-closed-review-2026-11-04-v4/audit.json)
passed all 21 preflight processes and 34 closed games: the complete seed-only
arm's eight safety and 24 strength games, plus the first two combined short-clock
safety games. It checked 3,493 player decisions, commands, private observations,
clocks, host admission and available source identities. This is not a terminal
cohort audit and selects no candidate. Unavailable Linux binaries are covered by
the worker's provenance checks rather than rehashed on the Mac.

Across the 24 strength games, seed-only had 1,369 decisions, 18 emergencies and
217 incomplete optional tactical checks. The parent had 1,374 decisions,
8 emergencies and 198 incomplete checks. Candidate idle continuation recovered
support in 6 of 24 activations; the remaining 18 ended unfinished and empty.
These totals describe different trajectories and do not establish a causal
effect of the repair on belief exhaustion. Median decision times were 2.83s
for the candidate and 2.53s for the parent, within the same clock policy.

The [first-ten-pair postmortem](misty-seed-terminal-analysis-2026-11-04.md)
separates unfinished-empty emergency losses from searched losses. The sixth
loss, 2404112 Black, also ended with a searched move: 2,256 retained worlds,
completed tactical checks, and the chosen g5g4 tied for minimum estimated
one-move king risk (90/1,000). A simple minimum-risk override would not reject
that move. This is a reading of the logged sample, not a calibrated probability
or a demonstrated alternative game outcome.

The separate [objective trace and Maxmargin switch diagnostic](misty-objective-trace-2026-11-04.md)
passed read-only parity, but its proposed simplified switch failed applicability:
two of eleven additional private positions activated, with no changed final
moves. It was not added to either repair candidate or the checkpoint.

## November 5 03:46 UTC: host stop with six games unplayed

The worker ended with `HostNotReady` before launching
`combined-screen-2406110-white`. The pending game has no replay and no bot move.
The original CPU/memory-pressure admission limits were unchanged. This is one
infrastructure failure; it is not a candidate forfeit or a played loss.

Seed-only remains **14.5/24 (11W/7D/6L)**. Combined is **12/18 (12W/0D/6L)**;
six games remain unplayed. Both safety arms completed eight games each. No arm
is selected from this incomplete cohort, and no confirmation follows it.
The original no-retry stopping rule remains in force; no continuation or seed
replacement has been launched.

The independent [terminal-failure audit](../results/macos-misty-seed-host-stop-review-2026-11-05-v3/review/audit.json)
verified 58 played games, 5,896 decisions, all 21 diagnostic processes, clocks,
private-wire inputs, host-admission records and 110 locally available source
pins. It found zero played-game failures. Linux-only artifacts remain covered by
the recorded worker checks, not rehashed locally. The raw runner counts the
failed prelaunch as one combined-stage failure; the auditor preserves that raw
file and explicitly separates it from closed-game failures for the older audit
routine. `terminalFailureVerified=true` does not mean the cohort completed.

Two audit-tool attempts are preserved: V1 used a Python interpreter without the
referee dependency; V2 did not normalize JSON CPU identifiers before checking
admission records. V3 fixes only those audit plumbing issues. No game or admission
attempt was rerun, and no thresholds were changed.
