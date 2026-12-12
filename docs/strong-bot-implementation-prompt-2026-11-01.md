# Implementation prompt: bounded Misty foundation

Use this as the next coding task in this repository. It is an executable work
brief, not a claim that its candidate or protocol already exists.

---

Implement candidate A from `docs/strong-bot-blueprint-2026-11-01.md`: an isolated
Misty-based bot with bounded resumable belief maintenance and a common whole-turn
deadline. The objective is general tournament strength under 180+2, measured
against frozen Linux Adaptive. Keep Misty's existing GT-CFR/Resolve search,
Stockfish 18, 32 initial roots, opening policies and commit order initially.
Do not combine all previous features or start training a neural network.

Work in `/Users/joshua/Documents/Homework/Fall-2026/6.7980/fog-of-war`.
Read AGENTS.md, README.md, docs/development.md, docs/research-status.md, the
November 1 blueprint, and coordinator.json before changing code. Check active
jobs through scripts/remote_compute.py using the existing authenticated socket.
If disconnected, prepare local sources/protocols but do not guess remote status
or restart a possibly active job. Never retry credentials. Keep both automations
paused. No arena uploads, pushes, publishing, paid compute or default promotion.

Treat historical results as development evidence. The 58/100 auxiliary result
was inconclusive and the later auxiliary screen was 10/24. Misty scored 13.5/24
against incumbent but forfeited 9/48 total games. Neither is a proven champion.
Fixing a forfeit does not imply winning that game. Do not report conditional
non-forfeit scores as corrected playing strength.

First inspect the round-robin failure records and preselected private-history
review queue. Log startup stages separately: one auxiliary failure explicitly
reports a Stockfish deadline, while several other startup failures lack enough
telemetry to diagnose. Do not silently extend the referee startup timeout or
announce ready before required initialization. Do not rebuild history to match
referee-only information.

Create `benchmarks/misty_bounded/` and build from a verified copy of upstream
`5ba2c31e52868ba79e34e3eb2e042e14847ab4a9`. Preserve old sources, binaries,
protocols, scores and stopped experiments. Use explicit opt-in behavior and a
manifest of source, toolchain, binary, engine, protocol and input hashes.

Implement the foundation in reviewable steps:

1. Introduce an append-only private-history ledger and immutable belief/decision
   snapshots with endpoint, digest and generation identifiers. Separate current
   compatible worlds from coverage/exactness and from probability weights.
2. Add cooperative native observation-update cursors. Progress must survive
   deadlines inside expansion. Process a branch through all queued observations
   before publishing its current endpoint. Avoid materializing an enormous
   intermediate breadth-first frontier. A full output collector must not freeze
   the cursor. Never relabel an old snapshot as current.
3. Bound current/input pools to 262,144 worlds each and scratch batches to 4,096
   transitions, without temporary vectors scaling with the complete expansion.
   Bound tree/cache/telemetry allocations. Reproducible parent order and seeded
   retention must not be described as an exact posterior under interruption.
4. Apply the blueprint's whole-turn budget at the first clock prompt. Every
   belief, search, Stockfish, guard and output phase shares that deadline.
   Preserve a current legal emergency action, and publish completed current-turn
   search decisions atomically. No minimum search time may exceed remaining
   clock. Make extraction/cancellation bounded; don't just kill and restart the
   old monolithic computation every turn.
5. Keep solver semantics intact. On identical small supports/roots and fixed
   work, require parity with upstream. Log all guard/book changes to the solver
   pick. Freeze roots within a solve, avoid stale statistics after changing
   distributions, and never allow a policy to depend on hidden state inside an
   information set. No new risk veto, root widening or opponent model in A.

Before heavy work, save a separate A protocol. Specify exact development fixture
identities/hashes, synthetic edge cases, startup count, budget matrix, capacity
checks, stop rules, resource profile and unused validation/game seeds. Discover
seed collisions in existing plans/results before reserving ranges. Do not call
previously inspected histories blind held-out data. If a design change is needed,
revise the protocol before testing it and preserve any earlier failed attempt.

All builds/tests/bot executions for this candidate run on Sketch5 under its
source and compute locks, existing CPU affinity and 8 GiB address-space ceiling.
Do not upload while any source owner is active. Timed games are sequential;
prior fixed-work parallel calibration does not authorize parallel strength games.
The initial remote mechanism package is capped at 90 minutes. If unavailable,
finish a reviewable local implementation and report exactly what remains unrun.

Required tests include exhaustive small-state parity, default-off parity,
cancellation at each phase, full-collector progress, two queued observations,
new observations during deferred work, own-move FIFO ordering, EP/castling and
promotion, missing support, no legal action at a terminal state, stale snapshot
rejection, Stockfish stalls, bounded memory and complete telemetry. Exercise
long foggy histories and healthy cases. Candidate A need not retain the full
16-million-state support; it must admit when it truncated it.

Register numerical gates before running. Use the blueprint's initial proposed
gates unless static implementation evidence requires a documented revision:
zero invalid/stale publications, healthy fixed-work parity, no capacity stall,
bounded allocations, process VAS below 6 GiB, cancellation overshoot p99 <=25 ms
and maximum <=100 ms, zero startup failures in 32 launches, and no new permanent
emergency mode on healthy streams. Current legal emergency output by itself is
not a successful belief or search mechanism. Time/space savings at the expense
of unusable support fail the intended hypothesis.

If all gates pass, freeze the candidate. Run eight fresh short-clock safety
games, then a complete 24-game 180+2 screen against frozen Linux Adaptive with
balanced colors and no early selection on score. Count all failures. Advancement
requires at least 15/24 and zero forfeits on either side with clean audits.
Only an unchanged locked candidate can advance to 100 fresh games: require
60 points and paired 95% interval lower bound above 50%. Subsequent replication
and other opponents are required before proposing a default change. If any gate
fails, preserve the negative result, analyze the mechanism, and do not sweep
parameters or reroll seeds. Do not automatically implement phases B–E.

Deliver the concrete patch, tested invariants, source/binary hashes, measured
runtime/memory/support behavior, game results if eligible, and a candid account
of unresolved issues. Update coordinator, research status and the experiment
log. Separate engineering success, diagnostic evidence and strength evidence.
Do the implementation and bounded validation; do not stop at another high-level
plan or promise a winning bot without experiments.
