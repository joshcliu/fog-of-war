# Deterministic own-event fusion — November 4, 2026

This independent, default-off experiment keeps Misty Idle Budget's 262,144-state
capacity and original clock policy. It tries to reduce queue work while bringing
an old hypothetical state up to the current private observation. The running
Linux timing cohort and all frozen artifacts remain unchanged.

**Completed result: correctness checks passed; usefulness and availability
non-regression gates failed.** No games or rerolls are admitted by this protocol.

## Why this follows the larger-belief result

The [larger retained-belief diagnostic](misty-belief-capacity-2026-11-04.md)
showed that more pending continuations can remain unusable for many turns.
The current scheduler normally inserts a compatible successor into three queue
indices, then retrieves it later to process the next recorded event. When that
event is our own already-played move, there is only one possible action to try.

The candidate applies that known own action immediately when native quantum and
deadline space remain. It checks the same move-generation rules and private
observation consistency before inserting the result. If the quantum or deadline
is exhausted, it retains the ordinary intermediate state instead. It never
guesses an opponent action, skips an observation, or consults a future event that
has not already arrived in the private ledger.

This eliminates an intermediate queue insertion and can reject an incompatible
branch earlier. The rank retention rule is unchanged, but the set of intermediate
items presented to a bounded queue changes. Thus exact completed-support parity
is required only before truncation; no claim of preserving an exhaustive set is
made after pruning. Both transitions count toward the existing 32-unit quantum.

## Registered checks

- Selection: `benchmarks/plans/macos-misty-own-fusion-selection-2026-11-04-v1.json`.
- Protocol: `benchmarks/plans/macos-misty-own-fusion-2026-11-04-v1.json`.
- Runner: `benchmarks/misty_own_fusion/study.py`.
- Output: `results/macos-misty-own-fusion-2026-11-04-v1`.

An isolated Rust build changes only `bounded.rs`, adds an optional constructor
argument that defaults to false, and records fusion attempts/rejections. The
installed module is not replaced. Three structural processes test the frozen
library, rebuilt feature-off library and feature-on library. All 1,414 two-ply
support cases and 129 one-unit interrupted cases matched, including castling,
promotion and en passant. A contradictory own command was rejected. Feature-on
made 12,792 fused attempts, of which 2,188 were rejected; these are synthetic
work counts, not frequencies in games. Two additional private prefixes passed
three-way fixed-work parity.

The historical probe uses one explicitly labeled development stream and four
held-out frozen-parent streams. Selection was registered before reading the
eligibility counts: numerical seed order, one stream per seed, at least four
incomplete truncated decisions through ply 100, no outcome filtering. It selected
1853201 White, 1853202 White, 1853203 Black and 1853204 Black from the completed
early/shield/captor cohort. Descriptive audits had seen these games before; their
private trajectories were not used to implement this feature.

Private observations, recorded own moves and received clocks are sealed before
probing. Full boards and opponent moves are absent from probe inputs. Histories
start at the ordinary initial position and are never re-rooted. Each matched
pair is repeated with reversed execution order and the same fresh enumerator
seed. The development history is excluded from selection.

Usefulness requires fusion activation in every held-out run, fewer empty current
endpoints in both repetitions of at least two held-out streams, and no aggregate
empty/finished-empty regression in either repetition. Integrity, deadline,
queue-capacity and six-GiB RSS checks must pass. Failure preserves the evidence
and admits no games or rerolls. Passing only permits a separate full-controller
safety study. There are no strength games in this protocol.

## Limits

Forced historical moves and recorded clocks do not simulate the different moves
this feature might cause a playing bot to choose. Availability is not posterior
coverage or win rate. Search, Stockfish and strategic risk guards are not run in
these probes; they must be tested in the integrated controller. Local Mac
results cannot substitute for Linux validation.

## Completed historical results

All 31 child processes completed without technical failures. The closing review
verified 985 source/input pins, 912 historical decision endpoints, 18 small-prefix
parity endpoints, the private-output seals and the unchanged installed native
module. Maximum sampled process-tree RSS was 0.552 GiB; maximum slice overrun
was 4.13 ms. Search and Stockfish were not executed.

| Stream | Parent empty turns, repeat 1 / 2 | Fusion empty turns, repeat 1 / 2 |
| --- | ---: | ---: |
| Development Black 2142201 | 8 / 9 | 9 / 8 |
| Held-out parent White 1853201 | 0 / 0 | 0 / 0 |
| Held-out parent White 1853202 | 0 / 0 | 0 / 0 |
| Held-out parent Black 1853203 | 0 / 0 | 0 / 0 |
| Held-out parent Black 1853204 | 0 / 0 | 1 / 1 |

Fusion activated in all held-out runs and reduced dropped continuation counts
in all four streams, but this did not improve current-output availability.
For Black 1853204, ply 37 produced no current board in both repetitions after
3.394 seconds of updates, including idle recovery. The parent produced one board
in its ordinary one-second update. Fusion retained 117,121 and 143,132 pending
items there, compared with approximately 262,144 for the parent. Fewer pending
items and fewer drops therefore do not establish a better usable belief.

The counterexample also limits the availability metric itself. After sealing all
private outputs, the closing audit consulted the replay's referee board: the
parent's single retained board at ply 37 had the wrong hidden piece placement
in both repeats. This does not rescue the fusion gate or establish that its
empty output was strategically safer. It shows why a nonempty pool alone is an
incomplete proxy for playing quality. Actual-board information did not enter
either replay policy or its selection gate.

The two selected White streams originally had 29 and five empty turns on Linux
through this prefix; their fresh-seed Mac parent replays had none. The host,
cutoff behavior and retention seed differ, so this run cannot identify which
factor caused that discrepancy. These histories are controlled comparisons
between two local variants, not exact reproductions of the historical Linux
beliefs. The failed gate is preserved rather than selecting different streams
or relaxing the criterion after observing results.

Primary evidence is in `gate.json`, `completion-review.json`, `comparisons.json`
and all per-stream `rows.json` files beneath the output directory. The patch
remains default-off. The current timing cohort continues, and the independently
passing material-guard work remains separate from both rejected belief changes.
