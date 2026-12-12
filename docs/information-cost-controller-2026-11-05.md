# Information cost: full-controller diagnostic

The isolated Mac controller now prices a root action by the thesis's fixed
`N * 2**(-H) / 10_000_000` cost. `N` is used only when the current private belief
is complete and has never been truncated. `H` is the private-observation entropy
over the searched roots. Unknown support sizes disable the feature. The separate
full belief and the 32-root search cap are unchanged.

This is based on the [information-acquisition objective, section 3.8.1](https://csd.cmu.edu/sites/default/files/phd-thesis/CMU-CS-25-121.pdf#page=75).
It is an experimental auxiliary objective, not a claim of a complete Obscuro
reproduction or a theoretical improvement in the physical game.

Root children are expanded once, their complete partitions are priced in one
transaction, and cached child tuples are then seeded. The native cost persists
through descendant expansion, terminal payoffs and regret/value calculations.
The inherited resolving outside options stay physical. Before exporting the
previous root's value into the next turn's blueprint, the controller adds back
the current policy's expected information cost. Tree/information-set carryover
is rejected because that accounting has not been defined for carried trees.

## Evidence

The [V3 protocol](../benchmarks/plans/macos-misty-information-cost-controller-2026-11-05-v3.json)
and [gate](../results/macos-misty-information-cost-controller-2026-11-05-v3/gate.json)
record 37 clean processes, including eight two-turn parent/off/on comparisons.
Inputs contain only the player's actual observations and recorded own moves.
They are the first qualifying exact-support positions in eight predeclared
streams; there was no outcome or entropy selection and no replacement stream.
The first stream was exposed during a runner repair, so the final collection is
integration validation rather than a wholly untouched prediction holdout.

- Exact two-turn feature-off decision fingerprints matched the parent.
- Fourteen of sixteen policy vectors changed; one final move changed.
- Root pricing took at most 2.66 ms, including expansion and assignment.
- Both-color zero-cost controls matched feature off.
- Cancellation after a completed iteration retained exactly its priced policy.
- Cancellation during root collection published no partial priced policy and
  used the parent's legal emergency behavior.
- Native value reads reached the resolving gadget; physical next-turn value
  export matched the explicit cost addback.

The separate [native tests](information-cost-native-2026-11-05.md) remain the
evidence for descendant, terminal, smart-initialization and transactional
semantics. This diagnostic used 16 iterations and separately completed private
belief reconstruction before each turn. It does **not** establish overhead or
availability under ordinary ongoing belief updates, much less playing strength.
Ordinary-history capped wire safety subsequently passed, as described below.
No scored games or default change follow automatically.

## Preserved runner failures

V1 generated a keyword argument before a positional argument. Python rejected
that overlay before any enabled-feature search. V2 corrected the argument order
and checked generated Python syntax; its first complete two-turn comparison
passed, then a loop variable shadowed the runner's parsed arguments. V3 changes
that runner variable only, with a new output and private seed. Candidate behavior,
the eight input streams, coefficient and gates were not tuned. All failed
attempts and their source snapshots remain preserved.

## Ordinary-history wire safety: launcher correction

The first safety launcher set feature flags before calling shared configuration,
which intentionally clears all `FOW_*` variables. Thus cost, seed-once and
counterfactual-reach flags were off despite the pre-configuration identity label.
Inspection found no cost context even on exact-support searched turns. The runner
was interrupted, preserving three completed capped games (two draws and one win)
and one interrupted fourth game. **None is a valid treatment comparison.**
[Failure review](../results/misty-information-cost-wire-launch-review-2026-11-05-v1/review.json).
No scored strength game ran, and no failed seed is reused.

The [V2 safety protocol](../benchmarks/plans/macos-misty-information-cost-wire-2026-11-05-v2.json)
sets opt-ins after shared configuration, records the actual environment afterward,
and asserts it at controller construction and every decision. Both-color four-ply
startup probes and a regression reproducing the reset passed before the fresh
eight safety games. Native/controller logic, coefficient and safety gates are
unchanged. The first short-clock game completed 80 plies with a draw at the cap,
36 priced turns and 26 turns with varying action costs; all private-root prices,
clocks and physical-value exports passed the audit. This is safety/mechanism
progress, not stronger-play evidence. All eight games subsequently completed;
their independent audit is recorded below.

## November 6: archived safety audited; current adapter qualification

The eight V2 capped games finished on November 5 at 04:32 UTC. The independent
[archived-source audit](../results/macos-information-cost-archived-safety-review-2026-11-06-v1/audit.json)
passed on November 6: all 560 decisions, referee/private-view checks, cost
partitions, physical next-turn values, clocks and resource limits were valid.
All ten deliberately corrupted records were rejected. The capped score was
4/8, not a strength result. The four normal-clock games had 114 priced decisions
and 69 decisions with varying action costs. Two short-clock games each contained
four ordinary empty-belief emergency decisions; none occurred at normal clocks.

Two shared adapters changed after those games: they now preserve fog-legal
en-passant in root FENs, and the deadline controller contains the known native
information-set consistency exception by discarding the invalid tree. The audit
verified the exact archived bytes of those two files and every other original
hash. It does not relabel the old games as validation of the later repairs.

The containment change exposed a secondary bug in the experimental cost logger.
After the parent clears `last_root_fens` and `last_solution`, the logger would
still call `list(last_root_fens)` if cost pricing had completed. That raises
`TypeError`, defeating the parent's legal emergency response. This was reproduced
by compiling the actual old logger class and invoking the real containment helper
on an injected invalid-tree result. It is **not** a reproduced cause of an arena
forfeit: this cost logger is not part of the uploaded bot.

The isolated V3 logger labels a discarded tree, omits its invalid cost policy,
and leaves the parent's chosen move and error intact. Healthy reports match the
old logger exactly, and unrelated exceptions still propagate. The
[repaired integration gate](../results/macos-information-cost-repaired-integration-2026-11-06-v1/gate.json)
passed all seven injected scenarios and six real controller processes on two
previously used private-history regression fixtures. Feature-off fingerprints
matched the parent over both turns; enabled reports, physical value accounting,
deadlines and fog-legal EP serialization passed. These are regression fixtures,
not new strength holdouts.

A [fresh safety protocol](../benchmarks/plans/macos-information-cost-repaired-wire-2026-11-06-v1.json)
completed under the local compute lock, with seeds 71510101 (startup),
71511101–102 (short clocks), and 71512101–102 (normal clocks), both colors.
It retains the original coefficient, roots, belief cap, timing and safety gates.
Both startup games and the configuration regression passed. All eight capped
safety games and their [independent current-source audit](../results/macos-information-cost-repaired-wire-review-2026-11-06-v1/audit.json)
passed on November 6 at 01:12 UTC. All 519 accepted decisions were checked;
the audit again rejected all ten corrupted records. There were zero forfeits.
The short-clock games contained 22 candidate and 21 parent emergency decisions;
both sides had zero emergencies in the four normal-clock capped games. Normal
games had 120 priced candidate decisions, 79 with varying costs, and maximum
pricing time 12.88 ms. The capped score was 4.5/8 and is not strength evidence.

The separately [registered full-game screen](../benchmarks/plans/macos-information-cost-repaired-screen-2026-11-06-v1.json)
launched at 01:12 UTC, after those gates were inspected and all 346 source/input
pins matched. Its scheduling and failure-accounting contracts passed before the
first game. It compares the cost candidate to the identical corrected Mac parent
on 12 fresh seeds (71600101–112), both colors, alternating first color by pair,
at 180+2 with the official 1,000-ply ceiling. Coefficient, runtime, belief/search
caps and timing remain frozen. It includes neither the catastrophe shortcut nor
the arena-terminal experiment. All 24 games must finish, with zero failures and
clean audits; 15 points permits separate Linux qualification. No confirmation,
default promotion or goal completion follows automatically. The goal remains
fresh Linux scores of at least 18/24 against each frozen validation opponent.


## November 6: interrupted first screen and durable launch

The first full-length screen lost its interactive supervisor after a tool-turn
interruption. Process inspection confirmed that neither supervisor nor game
remained alive. The child had saved its first game: a White win in82plies,
82decisions, zero emergencies, with a passed private/price/clock audit. The parent
never recorded its exit or peak RSS. This is an infrastructure failure, not a
completed screen or an established improvement. All23unplayed games remain
unplayed; the original progress snapshot and protocol are preserved.

The separate `macos-information-cost-interruption-review-2026-11-06-v2` review
rechecked that game and tested a detached launcher with actual successful and
failing subprocesses, verifying survival after launcher exit and duplicate
refusal. ReviewV1 stopped on a diagnostic-versus-strength metadata label mismatch;
V2 explicitly checks the correct screen label without relaxing gameplay checks.
Neither review runs bots or rerolls games.

A new screen, `macos-information-cost-repaired-screen-2026-11-06-v2`, launched
at01:23UTC with the same bot, clocks, thresholds and safety-qualified runtime,
12fresh seeds71610101–71610112 in both colors. Its persistent supervisor is
tracked under `results/local-jobs/`. Its own compute lock, RSS watchdog, source
pins and game audits remain in force. The interrupted win is not pooled into
this screen. No Linux qualification, confirmation or promotion is inferred.
# November 6, 02:03 UTC: full-screen audit prepared

The unchanged detached Mac screen is partial at 5.5/13 points with zero technical
failures. All 24 registered games still finish; this is not an advancement result.

The separately registered `macos-information-cost-screen-review-2026-11-06-v1`
audit is queued behind the compute lock. It checks all declared games, exact
commands and runtime identities, archived source hashes, supervised completion,
referee/private-view/clock consistency, independently reconstructed action costs
and physical blueprint values. Ten evidence-corruption and seven ledger-corruption
checks run on copies. No original evidence is modified and no bot is executed.

Its descriptive report includes both colors of every seed, price availability
and spread, pricing overhead, belief exhaustion, emergency streaks, and final
private decisions with post-decision material and sampled king risk. These
measurements help explain the complete cohort; they do not isolate causal effects
or authorize tuning on a subset. If the screen stops early, the audit records
non-admission and requires failure review instead of treating it as complete.

## November 6, 02:48 UTC: completed negative screen

All 24 V2 games finished at **10.5 points (7 wins, 7 draws, 10 losses)**,
with zero forfeits or technical failures. The independent completion audit
passed, including all 17 corruption controls, 350 source pins, five runtime
files, both players' private observations, clocks, commands and cost accounting.
The candidate failed its 15-point gate. No Linux games, confirmation or promotion
follow from this result; the interrupted V1 win remains separate.

The feature activated on 624 of 978 searched candidate turns; 466 had varying
action costs. Its signal was therefore exercised. It did not demonstrate better
belief availability: the candidate had 40 empty/emergency turns in 1,018
decisions, versus 24 in 1,017 for the parent. Four of the ten candidate losses
ended in emergencies; six ended with a nonempty searched belief. These are
descriptive differences between divergent games, not proof that the cost term
caused exhaustion. A simple information-cost penalty did not resolve the
observed weakness, and coefficient tuning on these same seeds is not justified.

Evidence: `results/macos-information-cost-repaired-screen-2026-11-06-v2/gate.json`
and `results/macos-information-cost-screen-review-2026-11-06-v1/audit.json`.

