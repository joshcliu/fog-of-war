# Exact belief-filter ordering — November 11

The current arena failures include incomplete belief enumeration, rather than
proof that every possible board has been contradicted. The native opponent
transition filter computes full visibility before several cheaper checks that
can already reject the transition. This experiment performs those same checks
first. It changes no compatibility predicate, sampling, cap, queue scheduling,
work-unit accounting, search or clock setting.

The isolated overlay adds `consistent_with_setup_cheap_first` and a default-off
`BoundedBelief.enable_cheap_first()` switch. Own-transition logic and the original
function remain unchanged. It is separate from the unsuccessful own-event
fusion and CFR-workspace experiments.

## Completed native diagnostic

Protocol: `benchmarks/plans/local-misty-observation-order-2026-11-11-v3.json`.
Output: `results/local-misty-observation-order-2026-11-11-v3`.
Independent review: `results/misty-observation-order-terminal-review-2026-11-11.json`.

- Frozen original and rebuilt default-off fingerprints match.
- 276 structural cases, including castling, captures, promotion and en passant,
  match the official Python piece-placement support oracle.
- Enabled and original methods match at 2,924 interrupted cursor boundaries,
  including zero-time calls.
- All 32 paired fixed-work timings produce identical support hashes, queue and
  work statistics. Geometric speedup is **1.1354×**, with a within-case paired
  bootstrap interval of **[1.1300, 1.1406]**. The four case medians are 1.027×,
  1.161×, 1.261× and 1.114×.
- The registered native gate passed. The passive review verified 78 input pins
  and 60 generated source/native pins.

These are short native timings on four already-analyzed private prefixes, not
independent evidence of general speed or stronger play. Most reconstructed
prefixes were still incomplete. No Stockfish calls, games, Linux validation or
default changes occurred.

Two preceding harness failures are preserved: V1 imported the referee before
setting the source path; V2 lacked permission for its process-tree RSS monitor.
Neither reached build/tests/timing. V3 used the unchanged V2 implementation with
the authorized monitoring permissions and fresh diagnostic seeds. See
`results/misty-observation-order-launch-failure-2026-11-11.json` and
`results/misty-observation-order-process-monitor-failure-2026-11-11.json`.

## Separate controller check

`benchmarks/plans/local-misty-observation-order-controller-2026-11-11-v1.json`
was registered and dispatched after the native review passed. It compares four
historical exact-belief contexts at fixed iterations and checks cancellation
before and after a completed policy. Eight timed queries use four different
arena histories: the first two white and first two black entries in the previous
twelve-game survey, selected without outcomes.

Each timed pair starts from identical private history and 64 fixed-work belief
quanta. Preparation is outside the decision timer; this is an engineering stress
input, not a reproduction of lifetime compute in the original games. The actual
controller then uses its unchanged 180+2 timing, 32 roots and 8,192-node limits.
The gate requires valid clocks/provenance, exact fixed-work outputs, at least four
substantial-work pairs, at least 1.05× geometric work-rate gain, and no paired
loss of current-endpoint availability. Passing only permits separate Linux
safety validation. It does not establish playing strength.

## Controller result

The study completed all 34 child processes, and the independent terminal review
verified 210 pinned inputs. Four fixed-work parent/default-off/enabled policies
matched exactly; both cancellation pairs preserved the expected contract.
All16 timed decisions were legal, within budget and free of evaluator restarts.

Four of the eight pairs required substantial remaining belief work. Their
geometric work-rate ratio was **1.0703×**, passing the registered 1.05× threshold.
The other four had already finished the belief update and did no timed native
work; they were excluded by the predeclared eligibility rule. Every pair had
the same current-world count with and without the optimization (12,6,198,48 by
history), and neither side fell back. Thus this provides a modest throughput
gain, **not evidence of better availability or stronger play**. Some finishing
updates saved about1–25 ms; the others used the same one-second allowance.

Review: `results/misty-observation-order-controller-terminal-review-2026-11-11.json`.
This candidate remains an isolated Mac diagnostic. The already-qualified Linux
A/B/AB cohort must retain its frozen binaries; this optimization is not bundled
into those arms. Separate Linux validation remains outstanding.

## Linux qualification prepared, not launched

`benchmarks/plans/sketch5-misty-observation-order-2026-11-11-v1.json`
specifies a separate build from the frozen Linux release archive, native
parity/oracle/cursor checks, fixed-work timings, and the 34 controller probes.
The shared filter function and bounded enumerator match the Mac parent exactly;
the surrounding Linux library excludes the unrelated information-cost API used
in the Mac diagnostic build. The patch changes only the same two Rust files.
Local source-only checks verified the preserved conjunction and default path,
and nine qualification-gate contracts passed. No Linux executable was run.

The prepared study reserves fresh 8291xxxx native and 8292xxxx controller seeds.
Native timing must pass the original 10% gain and interval checks before any
controller tests. The latter require at least four substantial-work pairs,
at least 5% geometric work-rate gain, no lost current endpoint, and every
fixed-work/deadline contract. It uses the established two-core/four-thread lane,
source/compute locks, process memory limits and host-admission checks, with a
90-minute wall ceiling and no automatic games. Reusing these private contexts
tests platform portability; it supplies no new generalization claim.

The current 72-game cohort owns remote source and compute. Nothing from this
preparation has been uploaded or added to its frozen bots. After it completes,
a fresh status and registration check is required before dispatch. A successful
qualification still needs an independent terminal audit and separately
registered wire safety. Preparation evidence:
`results/misty-observation-order-linux-preparation-2026-11-11.json`.

## Independent Linux completion review prepared

The undispatched plan now includes an independent reviewer, with 17 corruption
checks covering missing trials, wrong seeds, invalid timing, incorrect intervals,
changed support/policies, incomplete checkpoints, cancellation, deadlines and UCI
failures. These checks use archived measurements and do not execute engines.
The runner also archives the two generated Rust files alongside the hash receipts,
so the actual patch can be inspected after fetching results. Native Linux binaries
remain covered by the remote pre/post hash receipts; they are not described as
locally rehashed artifacts.

The prepared protocol hash is
`e564494b88bce4c8fae04408cb5524305cd34e602a81c33ae516ac7a24bd9182`
with 83 input pins. The previous prepared protocol is preserved under
`benchmarks/plans/archive/sketch5-misty-observation-order-2026-11-11-prepared-1110.json`.
No algorithm, seeds, cases, budgets, thresholds or resources changed. Registration
and Linux execution are still pending the active cohort's release of its locks.

Evidence: `results/misty-observation-order-linux-review-checks-2026-11-11.json`.
