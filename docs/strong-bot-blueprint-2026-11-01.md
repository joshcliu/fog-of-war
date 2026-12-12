# A coherent next bot — November 1, 2026

## Decision

Build an isolated Misty-based research candidate with a single private-history
ledger, bounded resumable belief updates, and one deadline covering the entire
decision. Keep Misty's information-set solver, Stockfish 18 evaluator and current
move-selection policies initially unchanged. Choose it as an engineering base,
not as a statistically established champion. The frozen native Adaptive remains
the promotion benchmark.

The research thesis is that useful, current uncertainty and completed search are
more valuable than an enormous belief or tree that cannot finish on time. The
first version tests whether we can retain Misty's useful search while controlling
resource failures. Later versions test stronger decision-making. Avoid making
another combined variant whose benefit cannot be explained.

This document is a design, not a registered game experiment or a report of a
new implementation. No new job, training run, default change or automation was
launched. An [implementation prompt](strong-bot-implementation-prompt-2026-11-01.md)
provides a concrete next execution task.

## What the evidence supports

| Evidence | Implication for this design | What it does not establish |
| --- | --- | --- |
| Latest complete round robin: Misty 13.5/24 vs incumbent, 11/24 vs auxiliary; auxiliary 10/24 vs incumbent | No established overall winner. Retain all three as opponents | Misty or auxiliary is proven stronger |
| Misty forfeited 9/48; auxiliary 2/48; incumbent 0/48 | Reliability is a first-order part of tournament performance | The failed games would become wins after repairs |
| Misty's 1,794 completed decisions: median 4.30 s, p95 9.11 s; one belief update took 35.77 s | Search-only time limits do not bound whole turns | All overruns have the same cause, or host load is irrelevant |
| Auxiliary 58/100, paired interval 49–67%, 24 successful recovery transfers | Current-compatible backup support can be useful; keep its invariants | Recovery caused the observed advantage |
| In its 100-game review, 22/37 losses followed completed search, not fallback | Support repair alone cannot solve playing strength | Those 22 losses were necessarily avoidable |
| Broadest auxiliary decisions: median at most two expansions beyond fresh roots; mean root construction 2.118 s | Separate stored belief size from deep-search root count | A particular smaller count is optimal |
| Clock breadth 7.5/24, recovery 13.5/24, anytime 13/24, upward adaptive time 12/24, on separate seeds | Each feature needs new evidence; do not add their nominal benefits | These small separate cohorts rank the components causally |
| Capped exact tracker stalled permanently in 13/24 games | Cursor progress, bounded memory and reaching the current endpoint are requirements | Exact compatible-set reasoning is intrinsically weak |
| Compact backup 10/24; broad location domains and saturated minimum scores | Preserve trajectory correlations and distinguish uncertainty from probability | An unconstrained partial board is a sufficient playing belief |
| Opponent model reduced move NLL about 12.6%; distinct-root coverage gain vs uniform tracker was only 0.0031, interval crossing zero | Better prediction must improve a downstream decision mechanism | Prediction gains imply stronger play |

The new read-only timing/failure audit is
`results/architecture-review-2026-11-01/evidence.json`, including source hashes.
It excludes unfinished turns from completed-decision timing statistics. Startup
failures occurred in both Misty and auxiliary; one auxiliary stderr reports
`Stockfish deadline`. Their root causes are unresolved. Add initialization-stage
timing before attributing them all to belief/search algorithms.

Older evidence: [4096 inventory and gameplay review](4096-experiment-inventory-2026-10-28.md),
[storage failures](belief-preservation-game-analysis-2026-10-27.md),
[compact backup analysis](compact-belief-loss-analysis-2026-10-28.md),
[Misty fidelity](misty-fidelity-audit-2026-10-29.md), and
[completed round robin](three-bot-continuation-2026-10-30.md).

## The architecture

```text
private observation + recorded own move + clock
                    |
             private-history ledger
                    |
       bounded, resumable belief work
                    |
       immutable current belief snapshot
                    |
       Misty information-set search
                    |
     completed policy and bounded commit
                    |
                  move
```

A turn controller owns the time and memory budgets of every box. It always
retains a legal emergency action computed from the current private observation.
That is a last resort, not a claim to have searched when support is empty. Count
its use and consecutive emergency turns. A current completed search policy
replaces that action only after its solve/commit snapshot is complete.

### 1. One private history and explicit belief semantics

Store every observation, own action, castling/EP deduction and turn index in an
append-only ledger. Own-move and opponent-move observations must retain their
correct order. Do not add hidden capture metadata absent from the wire.

Use the following interfaces rather than transferring arbitrary board vectors
between otherwise independent bots:

```text
BeliefSnapshot:
    endpoint, history_digest, generation_id
    complete_current_worlds, lineage/provenance
    coverage = exhaustive | retained_subset | partial_enumeration
    weights = none | explicitly_model_weighted

AdvanceResult:
    pending cursor, completed_current_snapshot?, work counters,
    stop_reason = complete | deadline | capacity | no_survivor | error

DecisionSnapshot:
    belief_generation, root_list_digest, completed_iterations,
    root_policy, action_values, raw_pick, final_pick, commit_reason
```

Every published world has a valid transition chain through all observations up
to the snapshot endpoint. A set can contain only valid worlds while omitting
the true world; label that loss of coverage honestly. Exactness is not recovered
merely because a previously truncated pool becomes small. A partially generated
stream is not an exact posterior or a uniform sample of the full compatible set.

Piece-location memory may generate necessary constraints, but independently
combining possible squares can create impossible joint boards. Candidate worlds
must come from legal trajectories. A hidden capturer's occupancy can be deduced
when a lost own piece has a unique non-EP landing square; its type is not known
without additional evidence. Such inference changes are a separate later test.

### 2. Bounded work that produces current endpoints early

Replace eager whole-pool update calls with a native cursor that can stop inside
parent expansion. On a turn with two queued observations, carry a branch through
both events before publishing it. Do not require materializing every intermediate
successor before any current endpoint becomes usable.

Randomize parent traversal reproducibly. Stream distinct valid endpoints into a
bounded collector; preserve parent/child cursors rather than restarting the same
prefix after every deadline. A full collector must continue processing input
using its retention rule, not repeatedly stop on the same unconsumed child.
Appending a new observation extends the pending work; it never makes an old
snapshot current by relabeling it.

Initial design values, chosen for bounded implementation rather than fitted wins:

- Current-world ceiling: **262,144** packed worlds; at most one same-sized input
  pool and one output collector per advance operation.
- Scratch batches: at most **4,096** transitions; check cancellation within
  expansion, not just once per whole parent pool. Bound queues, tree nodes,
  evaluator caches and retained telemetry too.
- Deep-search roots: **32**, preserving Misty's initial setting. No 4096-root
  search and no tree reuse change in the first candidate.
- An optional later history reservoir: two checkpoints of at most **8,192**
  witnessed states each, with event indices and resumable suffix replay. This
  reservoir is **not enabled in the first candidate**.

Use a preallocated bounded retention structure, with seeded priorities and
full-key deduplication. Do not allocate a vector proportional to all generated
successors to find the retention threshold. Memory must be bounded during
compaction as well as after it. The upstream hash order should not be assumed
to prove statistical uniformity of a partial stream.

The lower ceiling can lose important worlds. That is a real tradeoff, not a
correctness repair guaranteed to help strength. Measure coverage, survival across
turns, output bias and search time on matched histories before games. If this
specific design fails its mechanism gate, stop it; do not sweep caps until one
wins a small screen.

### 3. An end-to-end clock contract

Preserve 180+2 and the existing two-core/four-thread Sketch5 lane and 8 GiB
per-process address-space limit. Build within that envelope rather than quietly
giving the candidate more resources. Memory profile changes require a separate
protocol applied comparably to both sides.

For remaining clock C and increment I (seconds), propose:

```text
margin(C) = min(0.25, 0.10 * C)
available = max(0, C - margin(C))
target = min(5.0, 0.8 * I + max(0, C - 10) / 50)
turn_budget = min(available, target)
```

At C=180,60,20 and I=2, the whole-turn targets are 5.0,2.6,1.8 seconds.
There is no minimum search floor that can exceed the clock. These are initial
engineering targets, not optimal-time-allocation claims. A deadline is a measured
contract with scheduler/IO tolerance, not a guarantee against arbitrary OS pauses.

Reserve `min(0.15, 0.10 * turn_budget)` for bounded extraction, legal checking,
serialization and output. Initially give belief work at most
`min(1.0, 0.30 * turn_budget)`; unused time returns to search. Search, evaluator
calls, guards and book-policy finalization use the remaining common deadline.
There is no free work on the opponent's clock. No unfinished phase may extend
its budget by starting a fresh relative timer.

Bootstrap a current legal action before expensive work. When support exists,
publish the first complete solve and refine it in bounded chunks. Current
generation and legality are rechecked before emitting. Partial expansions do not
replace completed policies; last turn's policy is not an answer for this turn.
If a UCI call cannot honor a timeout, its bounded cancel/cleanup behavior must be
measured and accounted for. Do not spawn unbounded replacement processes.

Instrument startup separately: imports, Rust health, strategy construction,
Stockfish launch/UCI handshake, reset, and ready. Keep the referee's startup
deadline. Do not print ready before required initialization or silently lengthen
the deadline to hide the observed failures.

### 4. Keep one imperfect-information solver

Keep Misty v1.6's GT-CFR/Resolve machinery, Stockfish 18, current leaf semantics,
book and commit order in candidate A. The opt-in infrastructure wraps these
components with bounded work; it does not replace the game with independent
perfect-information best moves averaged afterward.

For small beliefs, exhaustive compatibility reasoning remains useful. For large
beliefs, belief storage and root selection are separate budgets. On healthy
small histories, compare complete support sets; with identical roots and fixed
iterations, require solver outputs to match the pinned baseline. Wall-time
cutoffs and truncated beliefs are allowed to differ and must be logged.

Track solver pick versus each subsequent guard/book replacement. Record terminal
capture counts separately from saturated centipawn-derived values. Do not add
another overriding king-safety rule in A: existing guards can already change
each other's decisions, and avoiding every imaginable risk can sacrifice winning
play. An observed threat is not automatically a calibrated loss probability.

## Research sequence after the foundation

### A — Reliable, bounded Misty

Implement only the current-history cursor, bounded storage, common deadline and
completion snapshots above. Treat this as one foundational system hypothesis;
use component diagnostics to explain its cost, and whole-game scores to assess
its actual value. It is not a proof that every engineering change improves play.

### B — Spend search on decisions that are unstable

Only after A is a usable measured base, test one widening rule. Proposed first
rule: start at 32 roots, use a separate at-most-128-world private-belief sample
for cheap immediate-capture checks, and allow one widening to 64 uniform distinct
roots if the current chosen action encounters a previously unrepresented threat
and the time budget can complete another solve. Compare against A and a fixed-64
control with the same whole-turn budget. Save all samples and policies.

The threat sample diagnoses uncertainty; it must not silently become a weighted
posterior or a hard veto. New solve roots are uniform from the same snapshot,
not hand-picked threatening states represented as if equally likely. Freeze the
roots for each solve; on widening, reset regret/value state unless an explicitly
tested reweighting derivation justifies reuse. If ordinary widening explains any
gain, do not credit the trigger. Exact thresholds and stopping rules need their
own protocol before evaluating this proposal.

### C — Recover lost possibilities through trajectories

Test checkpoint suffix replay within the same ledger and snapshot contract.
Spend bounded work re-exploring alternate legal hidden-move sequences from
archived checkpoints, conditioned on every subsequent private observation.
Preserve cursor progress. Only complete current endpoints may enter search.
Compare the identical A base with reservoir off versus on; keep root count fixed.

This differs from importing an unrelated backup bot, randomizing pieces onto a
partial board, or repeatedly retrying a depleted sample. It can regenerate a
discarded continuation only if an ancestor remains represented. It cannot
guarantee recovery, and replay cost can grow exponentially. Measure the fraction
of later turns returning to useful search, not just how often a nonempty vector
is produced. The prior incremental-recovery failure remains negative evidence;
this direction requires demonstrating genuinely additional supported branches.

### D — Use an opponent model only where it earns its cost

First use predictions to prioritize trajectory exploration with a uniform
exploration reserve, and test better current support/decision quality at the
same work budget. Do not automatically multiply heuristic probabilities into
Resolve root values. The earlier better-NLL model did not beat a uniform tracker
on root coverage.

If later testing trajectory weights, define the hypothetical opponent's private
history for each trajectory, the proposal correction, and how merged histories'
weights add. A score from the omniscient hypothetical board is not the opponent's
information. Loss of probability mass under truncation must be explicit. This
requires a separate objective and validation, not one more coefficient in A.

### E — Learned values and opening policy later

Keep Stockfish 18 until private-history analysis identifies a repeatable value
error after support/search/commit issues are separated. A learned evaluator needs
authentic history-conditioned continuations, grouped data splits and an offline
gate before games. A larger neural network or aggressive reward is not the
default next action; the residual attacker screen was only 9.5/24.

Keep existing openings initially. Scholar's-mate-style attacks, hidden Qa4/Qa5
rays, king recaptures, pawn-loss/EP ambiguity and late king hunts form a tactical
stress suite. Surviving those scripts is a diagnostic, not general strength.

## First execution package and selection rules

Before executing A, save a separate protocol and source/input hashes. Historical
games already inspected are development data, never a fresh blind holdout. Do
not tune against this document's example outcomes.

1. **Read-only audit and instrumentation.** Reconcile all 11 round-robin forfeits,
   record startup-stage timing in the new candidate, inspect the preselected
   private-history loss/win queue, and distinguish support, sampling, search,
   commit and resource failures. An attack's actual location may be used only
   by a separate post-decision auditor, never by the playing process.
2. **Remote mechanism package, at most 90 minutes.** Under both locks, compile
   the isolated candidate, test small-state parity, cancellation at each phase,
   cursor progress at capacity, two queued observations, illegal/stale snapshot
   rejection, no-child and sample-depletion behavior, bounded caches and memory.
   Run a fixed count of startup trials and fixed-work private-history comparisons.
   Check healthy cases as well as historical failures. No parameter sweep or
   historical reroll counts as new strength evidence.
3. **Protocol must specify numerical gates before running.** Suggested A gates:
   zero invalid/stale worlds or actions; exact healthy-case parity; no absorbing
   capacity stall; bounded stored object counts; peak process VAS below 6 GiB
   inside the unchanged 8 GiB limit; cancellation overshoot p99 <=25 ms and max
   <=100 ms on pinned diagnostic work; zero candidate startup failures in 32
   launches; and no new permanent emergency mode on healthy development streams.
   If no complete current world can be produced, record that explicitly. A
   legal emergency move alone is not a passed belief-mechanism gate. Save exact
   test manifests, budget matrix and applicability rules in the protocol.
4. **Eight fresh short-clock safety games**, then **24 fresh 180+2 games against
   frozen Linux Adaptive**. Use original whole-game failure accounting; never
   discard a forfeit. Keep timed matches sequential. Candidate failures count
   against eligibility; infrastructure/provenance failures require review.
5. **At least 15/24 points and no forfeits on either side** qualifies for a locked
   100-game confirmation. Require >=60 points and paired 95% lower bound >50%.
   Any change after locking requires new confirmation seeds. A foundation can be
   retained as an explicitly unpromoted research base if it fails strength, but
   report the failure; no endless tweaks to the same confirmation.
6. **Independent replication and other opponents before promotion.** Use frozen
   auxiliary and a clearly specified Misty comparison, count their failures,
   and distinguish failure-inclusive performance from conditional completed-game
   diagnostics. Frozen Misty's known failures cannot satisfy a clean gate; any
   resource-corrected Misty control is a separately versioned, parity-tested
   opponent in a newly registered cohort. Do not repair it midway through games.

Report matched mechanism improvements before causal claims. A completed 24-game
screen is a coarse filter; it has low power for small gains. Repeated screens
are exploratory. Independent confirmation and replication protect against
selecting a lucky winner. No automatic promotion, arena upload or publishing.

## Code map and prior work to reuse

- Frozen upstream: Misty `5ba2c31e52868ba79e34e3eb2e042e14847ab4a9`.
  `fow_rust/src/lib.rs`: packed states, eager updates, bottom-K compaction.
- `src/fow_chess/p_enum/enumerator.py`: resident-state belief API.
- `src/fow_chess/engine_v2.py`: solver, purification, guards, post policies.
- `src/fow_chess/cfr/time_manager.py`: existing search-only budget and floor.
- Our `benchmarks/misty_bridge/adapter.py`: queues both private observations and
  charges them before search; this is the first whole-turn boundary to replace.
- Our isolated anytime/incremental/auxiliary implementations: references for
  completed-policy retention, endpoint validation and cursor integrity, not
  evidence that their entire strategies should be copied.
- Proposed new implementation folder: `benchmarks/misty_bounded/`. Build a copy
  of the pinned upstream sources; never mutate frozen artifacts or the reference
  checkout to make historical hashes pass.

## Literature and limits of transfer

[Obscuro](https://arxiv.org/html/2506.01242v2) motivates preserving
imperfect-information subgame search. Its future-work discussion separates
state generation and evaluation challenges; our bounded tracker is a new
engineering hypothesis, not a faithful implementation of its complete belief.
Its game-theoretic root weighting is not interchangeable with arbitrary opponent
likelihoods. This is why we retain the solver initially.

[Silver and Veness, POMCP](https://proceedings.neurips.cc/paper/2010/file/edfbe1afcf9246bb0d40eb4d8027d90f-Paper.pdf)
provides a precedent for particle beliefs, online planning and reinvigoration.
It does not prove an adversarial Fog of War bot will be stronger: a POMDP assumes
a specified environment model. Here trajectory generation must honor chess
rules and all private observations, and the opponent is strategic. We borrow
the recovery idea, not a convergence claim for this proposed bot.
