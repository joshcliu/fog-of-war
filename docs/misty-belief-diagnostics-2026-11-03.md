# Belief diagnostics after the shortened v1 evaluation

## November 7, 05:49 UTC: seeded transfer order passes its mechanism gate and independent review

The isolated default-off patch completed its original/off/on comparison on all
five registered private histories and four tiny-capacity prefix cases. The
problem history improved from **17 to 11 empty decisions** (35.3% fewer), with
the other four histories remaining at zero. Native advance time across the five
histories was approximately 7.17 seconds versus 7.48 seconds for the parent;
these are sequential fixed-work diagnostic measurements, not a speed guarantee
or matched full games. The same per-decision work ceiling and memory capacity
were used. No score-based pruning or extra search roots were introduced.

The independent review verified all 199 decisions per arm, original/default-off
identity, 121 completed-untruncated set comparisons, source/native provenance,
process limits and the declared usefulness rule. All 12 corruption controls were
rejected. The native ordering fixture verified that both orders preserve the
same 64 full states and keep the existing indexes synchronized. Source review
caught an unsupported Debug-formatting assertion before registration/build; it
was corrected before any frozen protocol or execution, with no failed attempt
or altered result.

This is a diagnostic improvement on reused histories. Eleven empty decisions
remain, and no real-clock or strength improvement has been established. A separate
controller test must exercise actual observation transfer under turn deadlines;
merely re-rooting search on archived current boards would bypass the changed
code and is insufficient. It should use the same combined-correctness/shortcut/
Idle Budget parent, 32 search roots and existing clock formula, then independently
audited short- and normal-clock safety games before a fresh 24-game parent
comparison. None of those later stages has launched. Sketch5 and local compute
are idle after the completed studies; no defaults or submission changed.

Evidence: [mechanism gate](../results/macos-seeded-transfer-preflight-2026-11-07-v1/gate.json),
[independent review](../results/macos-seeded-transfer-review-2026-11-07-v1/gate.json),
[patch](../benchmarks/misty_transfer_order/patch.py),
[frozen protocol](../benchmarks/plans/macos-seeded-transfer-preflight-2026-11-07-v1.json).

## November 7, 05:47 UTC: a universal hidden-pawn assumption explains the contradiction

The complete observation census found exactly one mismatch in all 169,962
original roots: each put a white pawn on **h4**, predicting h4 would remain
invisible after black's **h7h5**. The received private observation instead showed
**h4 empty**. The independent referee correctly rejected every root. This is a
missing-support example, not evidence that filtering should accept incompatible
boards or that all future legal play is impossible.

The subsequent exact-prefix census shows how published diversity changed:

| Ply | Published boards | White pawn on h4 | Pending work | Truncated? |
| --- | ---: | ---: | ---: | --- |
| 15 | 32,019 | 5,339 (16.7%) | 0 | no |
| 17 | 261,756 | 52,691 (20.1%) | 2,841 | no |
| 19 | 103,799 | 103,799 (100%) | 239,544 | yes |
| 21 | 12,143 | 12,143 (100%) | 230,361 | yes |
| 23 | 169,962 | 169,962 (100%) | 214,904 | yes |

At ply 19 there had been only 2,454 pending evictions; by ply 21 there were
83,654. Output truncation and pending evictions are separate. These counts do
not establish that every alternative was evicted: the uninspected backlog
may contain alternatives that simply have not reached the current endpoint.
The opponent pawn layouts still varied, illustrating why board count alone can
conceal a universal, vulnerable assumption about one square.

Source inspection supplies a bounded next hypothesis. Published outputs are
transferred in `PackedPos` order before pending service, which is mostly FIFO
at the furthest endpoint. Piece placement is part of that sort key. A partial
traversal can therefore cover clusters of similar positions unevenly. The new
default-off seeded-transfer candidate uses the existing seeded hash-rank index
to interleave transfers, with no extra boards, score weighting, new RNG draws,
retention policy, service policy, search or clock changes. It does not hard-code
h4 or any other chess feature.

Its [registered preflight](../benchmarks/plans/macos-seeded-transfer-preflight-2026-11-07-v1.json)
is running with a fresh fixed diagnostic seed across all five reused histories,
including tiny-capacity controls and original/off/on arms. Native ordering,
default-off identity, completed untruncated set equality, private compatibility,
usefulness and throughput must all pass before a separate review and real-clock
safety test. The failed frontier-reserve patch is excluded. No games follow
automatically.

The complete, independently audited Linux roster provides a limit on this focus:
11/120 games had emergency moves; 9/38 losses had any emergency and **29/38
losses had none**. All 59 emergency decisions had empty current support. These
are descriptive associations. A nonempty belief can still have poor coverage,
and an emergency can occur after a game was already lost. Exhaustion is a real
weakness, but it is not an explanation for every loss.

Evidence: [observation census](../results/macos-frontier-observation-census-2026-11-07-v1/census/result.json),
[prefix census](../results/macos-frontier-diversity-prefix-2026-11-07-v1/prefix/result.json),
[complete Linux roster census](../results/coverage-followup-2026-11-07/completed-roster-census.json).

## November 7, 05:38 UTC: protecting recent work failed; published support itself is missing an extension

The recent-frontier reserve is now implemented and tested in an isolated copied
native build. It reserves half of pending capacity for branches at or beyond
the latest published endpoint, while retaining the original service order,
output capacity and fixed work. The reserve does not guarantee a minimum for
old branches; either group may use otherwise unused capacity. It remains off
by default and is not wired into the submission.

All native oracle checks, default-off parity, pre-truncation parity and private
compatibility checks passed across five reused histories. The reserve redirected
452,874 evictions in the development history but still produced **17 empty
decisions versus 17 for the parent**. No other history regressed. Native advance
work became about 21% slower overall, below the predeclared twofold ceiling.
The required 25% empty-turn reduction failed, so no games are admitted and no
quota sweep or replacement seed follows.

A separately registered diagnostic reproduced both exact prefixes and enumerated
all published boards at ply 23 with the official referee. The parent's 169,962
boards and reserve's 151,667 boards **all contradicted the private observation
immediately after our recorded h7h5 move at ply 24**. No hypothetical opponent
move needed to be examined. Thus at this point neither published pool contained
a compatible next-step continuation. Merely servicing those same roots faster
would not recover one. Older pending branches may still contain one; this does
not prove the entire retained history is exhausted or locate the actual path's
loss.

Both inspections finished within their declared limits. The single-root native
witness check was conditional on finding a witness and did not run; the gate's
`nativeRuleAgreement` field is vacuously true, not an executed rule-equivalence
test. Closed-artifact inspections verified source/runtime pins, process exits
and resources. These reused fixed histories are diagnostic evidence, not a
strength result or a real-clock reproduction.

A new one-query private-observation census is running to identify which square
or visibility fact rejects the original pool. It uses only the recorded own move
and observations through ply 24, with no hidden truth or actual opponent action.
It cannot reopen the failed reserve gate or admit games.

Evidence: [reserve gate](../results/macos-frontier-reserve-preflight-2026-11-07-v1/gate.json),
[original extension inspection](../results/macos-frontier-extension-diagnostic-2026-11-07-v1/original/result.json),
[reserve extension inspection](../results/macos-frontier-extension-diagnostic-2026-11-07-v1/on/result.json),
[census protocol](../benchmarks/plans/macos-frontier-observation-census-2026-11-07-v1.json).

## November 7: queue measurement completed; recent transfers are being discarded

The isolated telemetry preflight and independent V2 artifact review both passed.
Original, telemetry-off and telemetry-on native builds produced identical
fixed-work outputs in all six cases per arm. The reviewer reconstructed 141
observation snapshots and rejected all 11 corruption controls. The superseded V1
reviewer and measurement were never executed; their schema mismatch was caught
in static review before dispatch.

The separately registered V2 measurement then completed all 60 paired decisions
across two fixed private histories. A closed-artifact inspection verified all
1,282 pinned inputs, runtime hashes, paired output fingerprints, exact work
counts, queue-flow conservation and transfer-tag lifecycle.

| Private history | Transfer instances | Rejected immediately | Evicted after admission, before first service | Empty decisions |
| --- | ---: | ---: | ---: | ---: |
| Development 2142201 Black | 631,301 | 48,619 | 152,646 | 17/29 |
| Moderate 2123202 White | 53,858 | 0 | 0 | 0/31 |

In the development history, 201,265 transfers (31.88%) were removed before their
first service. From ply 25 through ply 57, no current boards were available,
although enumeration remained unfinished. At the last decision most pending
work lagged 37–41 observation events behind. The moderate history never
truncated and all transferred work received service. These are transfer
instances, not distinct true positions, and the count includes different turns.

This establishes that the proposed eviction mechanism occurs in this fixed-work
replay. It does not prove the actual hidden state was discarded, that every later
empty decision was caused by this eviction, or that the same frequency occurs
under a real turn clock. No referee state or opponent actions entered replay.
The instrumentation added measurable overhead and is not a playing candidate.

The next bounded hypothesis is to reserve part of the existing pending capacity
for continuations that have reached the latest published observation endpoint.
A possible implementation protects a half-capacity minimum for that group, lets
both groups borrow unused space, and otherwise preserves seeded-rank retention.
Old work retains capacity; no incompatible board is admitted. The service order,
output cap, search roots, clock policy and evaluator remain unchanged. This
policy is not implemented or selected yet: it needs a new frozen protocol,
queue/default-off checks, private-history usefulness checks and fresh safety and
strength tests. This measurement does not automatically admit games.

Evidence: [paired measurement](../results/macos-pending-retention-measurement-2026-11-07-v2/measurement.json),
[closed artifact inspection](../results/macos-pending-retention-measurement-2026-11-07-v2/closed-artifact-inspection.json),
[independent instrumentation review](../results/macos-pending-telemetry-review-2026-11-07-v2/gate.json).


## November 7: instrumentation preparation record (before execution)

The current telemetry cannot tell whether dropped continuations were old work
or recently validated boards being moved back into the pending queue. An
isolated copied-source patch now records counts by event endpoint: proposals,
duplicate merges, service, eviction, and output-to-input transfer admission.
It also tags an admitted transfer until its first service or eviction. The tag
does not follow descendants; this distinction prevents attributing all future
work on that branch to the original transfer.

The patch changes no ranking, cursor, service order, board, or RNG decision.
Counters are disabled unless explicitly enabled before replaying a history.
The frozen source and playing candidates remain untouched. Instrumentation can
still change wall-clock throughput, so identical fixed-work outputs must be
verified before using it for diagnosis; no timing equivalence is assumed.

[The registered preflight](../benchmarks/plans/macos-pending-telemetry-preflight-2026-11-07-v1.json)
compares frozen original, instrumented-off and instrumented-on outputs on two
archived private prefixes, both colors, at capacities 4, 64 and 262,144. Tiny
capacities exercise overflow; they are not proposed bot settings. Complete
output hashes, native counters and queue service counts must agree. Native
fixtures check immediate transfer rejection, admission followed by eviction,
duplicate admission, tagged service and cursor merging. Endpoint totals and
tag lifecycle counts must reconcile exactly.

These are reused correctness inputs, not held-out strength evidence. Only
static Python syntax and source review have been completed. No build, test,
native execution or full-history measurement has run. Dispatch is gated on
completion and independent review of the active uniform-128 strength screen.
Passing this preflight would permit a separately registered measurement study,
not a retention repair, new games, or a claim that the Linux loss reproduced.

A separate [closed-artifact review](../benchmarks/plans/macos-pending-telemetry-review-2026-11-07-v2.json)
is now implemented and registered, also unexecuted. It independently checks
queue flow conservation at every observation, cumulative counters, transfer-tag
lifecycle, the exact copied-source transformation, commands and native hashes.
Eleven corruption controls include changing all three arms' reported service or
eviction totals identically, which equality between arms alone would miss.
This reviewer runs only after the preflight closes; it creates no new games
and does not select a retention policy.

Static review caught a schema mismatch before execution: the original reviewer
expected positional rows, but the producer writes named records. The original
review and dependent measurement protocols are preserved as unexecuted,
superseded versions. Reviewer V2 validates the named schema; measurement V2
changes only that dependency. No input history, work budget, seed, gate or bot
was changed, and neither V1 job was ever dispatched.

The [subsequent paired measurement](../benchmarks/plans/macos-pending-retention-measurement-2026-11-07-v2.json)
is also implemented and preregistered, but remains unexecuted and conditional
on both instrumentation gates. It replays all 60 decisions across the same two
fixed private histories with the original and instrumented native modules.
Intermediate observations are appended without work; each decision receives
at most 1,048,576 native work units at capacity 262,144. Complete output hashes,
queue statistics and private-history digests must match between arms.

This measures transfer rejection, later eviction before first service, and
current backlog by event lag. It records finished-empty and unfinished-empty
decisions separately. Fixed work isolates instrumentation effects; it does not
reproduce the real clock, validate alternative decisions, or measure actual
hidden-state retention. All inspection cost is recorded separately. Both
histories and inactive outcomes must be reported, with no replacement cases or
activation threshold used to manufacture a positive finding. No retention
candidate or strength games are admitted automatically.

## November 7: unfinished-empty loss and a pending-retention question

The latest-two-completions snapshot from the live Linux five-opponent cohort
includes `72120510-black` against Idle Budget. Selection was by completion
time, without filtering on score. At ply 75 the candidate published 48,309
current boards from an unfinished update. Plies 77, 79, 81 and 83 each had
zero current boards and an unfinished queue, and used emergency decisions.
Across those four turns it spent about 12.86 seconds in belief work; cumulative
transition attempts rose from 46,162,287 to 69,501,518, while cumulative
completed endpoints stayed at 7,174,065. Remaining clock was still about
146–150 seconds. This is not evidence that extra search roots alone would
have repaired that loss, nor proof that no compatible board remained.

Read-only inspection of the frozen combined parent's
`fow_rust/src/bounded.rs` finds two separate policies: seven of eight queue
services prefer the furthest event endpoint, but overflow retention removes
the largest `(seeded_board_hash, endpoint, board)` key. A continuation close
to the current observation is therefore not protected from eviction merely
because it is more current. The hash priority is an allocation choice, not
an opponent-likelihood or tactical score. This is a possible retention
bottleneck, not a demonstrated code defect or explanation for this game's
missing support.

The transfer path makes this question more specific: after observations are
appended, `step()` removes each previously published output board and inserts
it into that same capped pending queue at its previous output endpoint. The
insert can immediately evict this recently validated board when its hash rank
is larger than the retained older work. For example, a full two-slot queue
with rank keys 1 and 2 rejects an incoming rank-3 continuation even when its
event endpoint is newer. This demonstrates the retention rule, not that the
actual losing trace suffered that particular eviction. A diagnostic should
therefore distinguish transfer proposals, immediate transfer evictions, later
evictions by endpoint, and service counts. A backlog age histogram alone would
miss the transfer admission issue. No protected-current reserve or other new
retention rule has been selected or implemented.

The same source's `stats()` returns a literal zero for the legacy cursor-depth
field. The logged `cursorDepth=0` must not be interpreted as an actual queue
age measurement. The useful next belief diagnostic would expose pending-work
counts and drops by event endpoint, using private history only, and distinguish
lost support from work that remains too far behind. That instrumented study
is not implemented or dispatched here. It must use its own frozen build,
protocol and untouched validation inputs; no change to the running roster or
uniform-128 safety candidate is implied.

Evidence: `results/coverage-followup-2026-11-07/remote-private-tail-review.json`
and the referenced immutable live snapshot. The separate uniform-128 study
tests search coverage while keeping this belief updater unchanged.

The other-opponent study finished at 10.5/20 against auxiliary recovery and
12/20 against earlier Misty. Both pairings had zero forfeits. It missed the
registered provisional-v1 criterion; the original 100-game test stays stopped.

The one-ply rules audit passed 6,478 actual-successor checks. A private-history
replay then isolated actual-state loss in parent 1643105 White: the actual board
survived through ply 18, disappeared at the first output truncation at ply 20,
and the retained set eventually emptied at ply 38. Completed counts, digests and
all recorded roots matched. This was a selected development example, not a
measurement of failure prevalence or of an alternative policy's strength.

## Counter variants: real duplication, insufficient general evidence

`PackedPos` distinguishes halfmove and fullmove counters as well as pieces,
castling rights, en passant and side to move. The referee applies a 50-move draw
rule, so merging these counters would change the represented game state.

The registered five-history diagnostic measured the first completed full-cap
output in each history, using only private observations and own move outputs.
It changed no native code, made no decisions and used no referee board. The
development case contained 262,144 full states but only 151,880 distinct first
four FEN fields: 110,264 slots (42.06%) were counter variants. The full support
hash independently matched the preceding retention locator.

None of the four additional fixed histories reached the cap within its declared
window. Their largest outputs were 127,615, 271, 115,620 and 5,915 boards. Thus
the requirement for at least 20% counter variants in two additional capped
histories was not met. The diagnostic completed cleanly; the hypothesis gate
did not pass. No representation rewrite, replacement cases or strength games
follow this result. A future compact representation would need to preserve draw
semantics and root weighting, not merely discard counter fields.

Evidence: [completion review](../results/misty-v1-opponents-review-2026-11-03/counter-redundancy-completion-review.json),
[protocol](../benchmarks/plans/sketch5-misty-counter-redundancy-2026-11-03-v1.json).

## Unfinished and completed-empty states need different remedies

The complete 40-game telemetry audit classifies all 81 candidate emergencies:

| State of enumeration | Decisions | Median unused turn allowance |
| --- | ---: | ---: |
| Unfinished, no current board | 55 | 3.75 seconds |
| Finished, empty | 26 | 4.78 seconds |

The unfinished cases occur in ten histories. All had already truncated support.
Continuing work could still fail because retained paths may all be incompatible.
The finished-empty cases cannot acquire boards by spending more time on that
same finished enumerator. These are descriptive counts, not predicted wins; all
emergency games remain included in the official scores.

The next bounded hypothesis is to continue the existing unfinished cursor only
when no current board exists, stopping at the first current board or at the
existing search deadline minus a one-second search reserve. The overall turn
budget remains unchanged. An offline probe will use the first recorded unfinished
emergency in each of the ten affected histories, preserve every reproduction
failure, and compare the exact diagnostic state immediately before and after
the additional work. It will not claim to restore the original timed process
bit for bit or to test playing strength. Finished-empty recovery is a separate
problem.

Evidence: [all emergency mechanisms](../results/misty-v1-opponents-review-2026-11-03/all-emergency-mechanisms.json).

The ten-history probe completed in about 109 seconds on Sketch5. Nine targets
reproduced an unfinished empty set; five of those gained current compatible
boards from continuation. The other target already had current support and was
retained as a non-reproduction. Three unresolved targets exhausted the extra
allowance; one completed enumeration with an empty result. The predefined gate
(at least four reproductions, at least two rescues and at least half rescued)
passed. The independent audit verified 219 replayed decision endpoints, all
input hashes, unchanged history identity during continuation and the timing
bounds. This does not prove the actual position was recovered or establish any
new playing-strength result.

An opt-in implementation is now in `benchmarks/misty_idle_budget/`. With
`--idle-belief-budget`, it continues the same frozen native ledger in five-ms
slices only while there is no current output and unfinished work remains. It
stops at the first current output, completion, or the ordinary turn budget minus
the existing commit reserve and one second for search. It changes no cap,
sampler, opponent model, evaluator or search policy. Without the flag, its
launcher delegates directly to the frozen resolve-throughout adapter.

The implementation passed twelve remote preflight checks: healthy support,
finished-empty support, insufficient headroom, first-output stopping, deadline
stopping, completion to an empty set, error propagation, search/commit reserves,
deadline cleanup on exceptions, flag-off delegation and two real native one-ply
fixtures. Source and runtime provenance checks passed before and after execution.
These checks cover the timing hook and native ledger integration. The subsequent
full controller parity study also passed: two fresh seeds, each with isolated
parent, flag-off and enabled processes, using eight fixed search iterations and
32 sampled roots. All three fingerprints matched for both seeds, including the
move, policy, roots, RNG, tree size and king-risk guard. Both enabled runs used
zero extra belief slices on the healthy 302-board support. The independent audit
verified all six executions, exact commands, host admission and source hashes.
This establishes the intended healthy-state parity on these cases, not strength.

The next registered study is
`benchmarks/plans/sketch5-misty-idle-budget-games-2026-11-03-v1.json`.
It runs eight safety games, then 24 fresh balanced-color games each against the
unchanged all-game-resolving parent and frozen Linux incumbent. The same
candidate, clock policy, evaluator and resource limits are locked throughout.
The two opponent scores remain separate. Advancement requires at least 15/24
against each with clean clocks, provenance and no forfeits. The larger research
target of 20/24 against the incumbent is tracked separately. Both screens finish
before selection; a safety or infrastructure failure stops the study for review.
There is no automatic 100-game stage, arena upload or default change. The user's
shortened incumbent study stays stopped.

Evidence: [probe completion review](../results/misty-v1-opponents-review-2026-11-03/idle-budget-probe-completion-review.json),
[probe protocol](../benchmarks/plans/sketch5-misty-idle-budget-probe-2026-11-03-v1.json).
Implementation checks: [preflight review](../results/misty-v1-opponents-review-2026-11-03/idle-budget-preflight-completion-review.json).
Full controller checks: [parity review](../results/misty-v1-opponents-review-2026-11-03/idle-budget-parity-completion-review.json).

Dispatch was verified on November 3 at 08:37 UTC as
`sketch5-misty-idle-budget-games-v1` (PID 758933). It was the only live worker,
and had passed its provenance and harness checks before waiting for host
admission for the first short-clock safety game. No strength score is available
at this checkpoint.

All four short-clock safety games completed cleanly and passed the independent
closed-evidence audit. They contained five candidate emergencies and zero extra
belief-budget activations: the subsecond turn allowances leave no room beyond
the fixed one-second search reserve. This verifies that the feature stays
inactive under that constraint; it does not test successful recovery or normal-
clock strength. The four normal-clock safety games and both strength screens
remain separate.

The complete eight-game safety stage subsequently passed its independent audit:
93 candidate decisions, zero forfeits, five short-clock emergencies and zero
normal-clock emergencies. All sixteen bot startup handshakes met the existing
contract. Neither safety stage activated the extension; recovery efficacy and
strength therefore remain unproven. The full 24-game screens are proceeding,
with no changes to the candidate. See the
[safety completion review](../results/misty-v1-opponents-review-2026-11-03/idle-budget-safety-stage-review.json).

## First full-game observation (partial screen, not a feature win)

The candidate won the first Black game against its frozen parent (1652101),
but its extra-budget rule never activated. It made 41 searched/book decisions
and no emergency decisions. The parent made 19 consecutive emergency decisions
from ply 46 through 82. Its pending queue stayed near the 262,144-item cap, yet
53,422,137 further tested transitions produced no new completed current endpoint.
Those pending items are unfinished historical continuations, not usable current
boards. No actual-position membership audit was performed.

The source confirms that retention orders pending items by a seeded position
hash across endpoints; service order separately favors later endpoints. Whether
earlier endpoints dominate this failed queue is an unmeasured hypothesis, not a
conclusion. If relevant after the unchanged cohort finishes, a bounded diagnostic
should inspect endpoint/rank distributions before choosing a retention change.
This game cannot establish that the new time rule helped: it was never invoked.
See the [private-history mechanism record](../results/misty-v1-opponents-review-2026-11-03/idle-budget-first-screen-mechanism.json).

The first balanced parent pair scored 2/2, followed by a Black win against the
frozen incumbent. These are three games of an unfinished screen, all audited
cleanly, with zero extension invocations across 124 candidate decisions. No
recovery benefit has therefore been observed in full play yet. In the incumbent
endgame, its last move g2g3 exposed Kh2 to an unseen rook on d2. This is a postgame
board explanation; the private view only showed Pg2 and Kh2, and the incumbent
was already heavily outnumbered. Its belief was nonempty and it was not using
fallback, so this is distinct from the earlier parent exhaustion.
See the [three-game mechanism record](../results/misty-v1-opponents-review-2026-11-03/idle-budget-three-games-mechanism.json).

The fourth screen game was another clean win (White versus incumbent, 16 plies),
again without extension. Qd1-e2 created a direct threat along the cleared e-file
to Ke8. The queen was hidden in Black’s private view; Black played c5xd4,
capturing a knight and leaving the king capturable. This is a concrete hidden
line-attack win by the underlying Misty controller, not a recovery event. The
incumbent’s sampled roots were not logged, so why it missed the threat is not
established. Both initial color pairs stand at 2/2, with 22 games remaining per
opponent and no strength conclusion yet.
See the [private opening review](../results/misty-v1-opponents-review-2026-11-03/idle-budget-opening-win-private-review.json).

After six audited screen games, the parent pairing is 2/2 and the incumbent
pairing is 3.5/4 (three wins and one draw). Across 210 candidate decisions, the
extra-budget rule has still never activated. The draw was threefold repetition
in a rook endgame where the candidate had three pawns against five by the
postgame board. Its last six belief updates were complete with no truncation
flag, and the king guard accepted the selected rook moves without overrides.
This is distinct from fallback and is not evidence that a repetition-avoidance
patch would improve play; no alternative continuation was evaluated. The
registered screens continue unchanged. See the
[draw review](../results/misty-v1-opponents-review-2026-11-03/idle-budget-first-draw-private-review.json).

At the 09:22 UTC check, the same worker was live and seven strength games had
closed: 3/3 against the parent and 3.5/4 against the incumbent. All 15 closed
attempts, including safety, passed the independent prefix audit. Across the
281 candidate strength decisions there were still zero extension invocations
and zero emergencies. Thus the favorable partial scores do not demonstrate
a benefit from the new feature. The original 100-game confirmation remains
stopped, and neither upload nor a default change is authorized by these results.
See the [seven-game audit](../results/misty-v1-opponents-review-2026-11-03/idle-budget-seven-games-review.json).

The third parent win (1652102 Black) also had no emergencies on either side.
At the final White decision the parent had 642 complete, untruncated boards,
but none of its 32 search roots placed the hidden queen on its actual b1 square.
The independent guard scanned 642 boards: promotion had immediate king danger
in six, and every legal action had positive danger. The pinned guard only
overrides to a value-comparable zero-risk action, so it kept a7a8q. Black’s
hidden queen then had a clear line to Kb6. This illustrates a healthy-belief
decision problem separate from exhaustion; it does not show that more roots or
likelihood weighting would improve the choice. No counterfactual search was run.
See the [private promotion review](../results/misty-v1-opponents-review-2026-11-03/idle-budget-parent-promotion-private-review.json).

Eight completed strength games now pass the independent prefix audit: 4/4
against the parent and 3.5/4 against the incumbent, zero candidate emergencies
or extension invocations over 343 decisions. In the last parent game, the
candidate’s single final root matched the actual piece placement after the
decision; the opponent had 2,205 possibilities and could not see Qg8 attacking
Kg6. A source comparison found the same flags, native ledger cap, evaluator,
search settings and parent-controlled turn budget on the healthy path. Extra
clock/statistics reads can still affect finite-time trajectories; the existing
fixed-work parity controls do not prove timed trajectory identity. No causal
benefit from the inactive extension is established.
See the [eight-game source/private review](../results/misty-v1-opponents-review-2026-11-03/idle-budget-eight-game-source-review.json).

## First candidate loss: nonempty support and reply likelihoods

The tenth strength game (parent 1652103 White) lost, bringing partial scores to
5/6 against the parent and 3.5/4 against the incumbent. All 18 closed attempts,
including safety, passed the independent audit. The loss had no candidate
emergency or extension activation. Its late belief updates were nonempty,
incomplete and previously truncated.

After Qg5-f4 was captured, all 32 logged roots placed the enemy queen on f4;
the bot correctly escaped Kh2-h1. On the following turn, 15/32 search roots kept
the queen on f4 and two placed it on f1, representing a first-rank king threat.
The independent guard reported 111/1,000 immediate-loss states for the selected
Nf6-h5, versus 327/1,000 for Kh1-h2. No zero-risk alternative existed in that
table, so the guard left the search choice unchanged.

The opponent had played Qf4-c1. Postgame inspection shows Kh1-h2 would have
survived that immediate attack; no winning continuation is claimed. The exact
Qc1 placement was absent from the 32 roots, but equivalent threats were present,
so this is not simply failure to sample any dangerous reply. Opponent-aware
likelihoods and support composition are questions for a later bounded study.
This game does not establish a successful weighting method or justify changing
the active experiment. See the [first-loss review](../results/misty-v1-opponents-review-2026-11-03/idle-budget-first-loss-private-review.json).

At the first quarter of the strength schedule, all 12 games passed the
independent audit: 5/6 against the parent and 5.5/6 against the incumbent.
Across 522 candidate decisions, there were no emergencies or extension calls,
but 25 updates were incomplete with nonempty current output. The extension
correctly remains inactive in that case. Mean decision time was 2.9115 seconds,
including 0.0840 seconds for belief processing; median current support was
319 boards. Two parent games had emergencies, whereas none of the six native
incumbent games used fallback. These descriptive partial results do not
establish a recovery benefit or justify tuning the ongoing study. See the
[quarter-screen mechanism audit](../results/misty-v1-opponents-review-2026-11-03/idle-budget-quarter-screen-mechanisms.json).

## Prior opponent-model evidence and current weighting paths

The archived native opponent-proposal diagnostic improved move NLL by 12.6%,
but its weighted sampler gained only 0.31 percentage points over its matched
uniform-tracker control (paired interval -5.70 to +5.41 points). Its coverage
gate failed. At 61 of 106 queries where the shared pool retained the true state,
the small weighted tracker gave it zero mass. Reusing that tracker unchanged
would repeat a known support limitation.

The pinned Misty source separates three concepts: the compatible-state set,
uniform sampling of search roots, and strategic opponent choices within a solve.
Its inherited gadget-alpha flag is on, but v1.6 disables subtree and structural
carryover. The carried-reach map is consequently empty; the alpha helper returns
None and the resolving path uses uniform root weights. Resolving throughout the
game changes the phase limit, not this persistent-history model.

One distinct design question is whether completed opponent-reply probabilities
can be copied as immutable next-turn metadata without reusing tree nodes or
regrets. The upstream comments report a historical regret-reuse problem; simply
turning carryover back on would not isolate weighting. An eventual diagnostic
would first need to establish completed-snapshot integrity, enough coverage of
the played move and observed reply, correct merged-history mass, and affordable
latency. No such experiment is registered or launched. The current two strength
screens continue unchanged. See the [source and historical review](../results/misty-v1-opponents-review-2026-11-03/opponent-likelihood-source-review.json).

## Second candidate loss: represented danger, no sampled safe action

The fifteenth strength game (parent 1652104 Black) lost, bringing the partial
scores to 5/7 against the parent and 7.5/8 against the incumbent. All 23 closed
attempts, including safety, passed the independent audit. The 643 candidate
strength decisions still contain no emergency or extension invocation.

At the last decision, Black had 5,045 current boards, complete enumeration of
retained work, historical truncation and 150.5 seconds left. Four of 32 search
roots placed the opposing queen on d8. The independent guard found immediate
king danger in 254 of 1,000 boards for h6-h5, and positive danger for every legal
move. Its zero-risk substitution rule therefore did not apply. Postgame truth
shows Qd8 attacking Kf8; Kg7 and Kf7 would have survived that immediate attack,
but no saving continuation is established. Black already had only four pawns
against a queen, bishop and five pawns.

Earlier, the guard twice redirected Rxe3 to Rd8 to block possible eighth-rank
attacks. Qa8 really threatened Kf8 in those positions, so leaving Rxe3 unchanged
would not demonstrate a fix. The later rook and knight losses, followed by the
hidden queen attack, illustrate decision-making with uncertain threats rather
than exhaustion or a timeout. The new idle-budget feature never activated;
the current screens continue unchanged. See the
[second-loss private review](../results/misty-v1-opponents-review-2026-11-03/idle-budget-second-loss-private-review.json).

## First live continuation: current boards recovered, game still lost

The sixteenth strength game (parent 1652104 White) contains the first normal-clock
extension. At ply 90 the ordinary belief allowance ended with no current boards
and unfinished work. Twenty-six additional slices took 0.1302 seconds and
produced 1,163 current boards. Normal search selected Nd4-f3; the whole decision
used 3.0939 seconds within its 3.9890-second budget. The remaining five candidate
decisions also used nonempty support and normal search. All 24 closed attempts,
including safety, passed the independent audit. Across 694 strength decisions
there is now one extension, one nonempty-output recovery and zero emergencies.

The game still lost. Postgame inspection shows White already had only a knight
and three pawns against a queen, rook, knight and four pawns at recovery. The
final hidden Re3-e1 attack, with Qf4 covering Kh2, left no immediate king-saving
legal move. This demonstrates the intended unfinished-empty continuation in
live play, not restoration of the true board or a causal playing-strength gain.
Partial scores are 5/8 against the parent and 7.5/8 against the incumbent; both
24-game screens continue unchanged. See the
[first live recovery review](../results/misty-v1-opponents-review-2026-11-03/idle-budget-first-live-recovery-review.json)
and [sixteen-game audit](../results/misty-v1-opponents-review-2026-11-03/idle-budget-sixteen-games-review.json).

## Hidden promotion: support, sampling and likelihood remain separate questions

The seventeenth strength game (parent 1652105 Black) lost a promotion race,
bringing the partial parent score to 5/9; the incumbent pairing remains 7.5/8.
All 25 closed attempts passed the independent audit. This game had no emergency
or extension. In the last eight inspected decisions, the actual piece placement
matched a logged root through ply 131, including the single-root position at
ply 127. We therefore cannot assume the true position had already disappeared
throughout the late sequence.

White then promoted f7-f8q outside Black's view. At ply 133, the bot sampled 32
of 63 current boards: none contained a white queen. At ply 135, its 32 roots
contained 20 pawn-only positions, three queens, four rooks, four knights and
one bishop, in addition to the white king. Full current output and pending paths
were not logged, so this does not separate retention, enumeration order, root
sampling and opponent-move likelihood. Enumeration was incomplete throughout.

Black chose c2-c1q with a positive search value. The guard scanned all 189 current
boards and found immediate king danger in three; every action had positive risk,
so no zero-risk override applied. Postgame truth shows the hidden Qf8-e8 move
attacking Ka4. Kb4 and Ka3 survive that immediate attack, with no winning
continuation established. This is an optimistic promotion-race loss, distinct
from the already hopeless ending in the first recovery game. Any follow-up must
isolate support coverage and sampling before claiming an opponent-model fix.
The active cohort remains unchanged. See the
[hidden-promotion review](../results/misty-v1-opponents-review-2026-11-03/idle-budget-hidden-promotion-loss-review.json)
and [seventeen-game audit](../results/misty-v1-opponents-review-2026-11-03/idle-budget-seventeen-games-review.json).

At the first ten games per opponent, the partial scores are 6/10 against the
parent and 9.5/10 against the incumbent. All 28 closed attempts, including eight
safety games, passed the independent audit. There has been one extension and
one recovered current output in 895 candidate strength decisions, with zero
candidate emergencies. The parent made 25 emergency decisions; the native
incumbent made 33 fallback decisions. These policy-specific counts should not
be treated as directly comparable quality scores.

The incumbent fallbacks occurred in two White-candidate wins, starting at plies
19 and 35. Each trace reported a capacity event followed by belief-deadline
depletion, then zero current positions for the rest of the game, despite about
185 seconds on the clock. Neither win activated the new extension. The other
eight incumbent games scored 7.5 points; this partition is descriptive and does
not replace the official 9.5/10. The 28 remaining games are expected to take
roughly two to three hours at the observed mean game time and admission waits,
conditional on similar host availability. See the
[balanced partial telemetry](../results/misty-v1-opponents-review-2026-11-03/idle-budget-twenty-game-mechanisms.json),
[twenty-game audit](../results/misty-v1-opponents-review-2026-11-03/idle-budget-twenty-games-review.json)
and [incumbent depletion review](../results/misty-v1-opponents-review-2026-11-03/idle-budget-incumbent-depletion-review.json).

## First persistent candidate emergency episode

Incumbent 1653106 Black lost after 12 consecutive emergency decisions, starting
at ply 45. Each turn began with no current board and unfinished enumeration.
The extension spent 23.7805 additional seconds over the episode, within 35.7807
seconds of total belief processing. The cursor performed 80,660,863 additional
transitions after the last successful search, reported no new completed endpoint,
and dropped 7,575,391 more continuations. This is an unsuccessful unfinished
recovery episode, not a stopped process or a completed proof of contradiction.
Substantial material remained on both sides at its start.

Source review confirms the inherited emergency choice is the lexicographically
first private-legal move. It has no visible-threat filter. At the final turn,
Black saw White Pf7 attacking its own Kg8 but chose Ra8xa4. The private geometry
allowed Qf8xf7 to remove that pawn; postgame inspection confirms it removes the
immediate king attack. No alternative continuation or winning result is claimed.
This is a specific degraded-play safety weakness, separate from reconstructing
a fully compatible belief, and any intervention needs its own registered study.

The White return game won cleanly. At 22 completed strength games, scores are
6/10 against the parent and 10.5/12 against the incumbent; all 30 closed attempts
including safety pass the independent audit. Thirteen extension invocations
span only two games: one transient rescue and this persistent episode. They
must not be analyzed as thirteen independent trials. The frozen study continues
unchanged. See the [episode and source review](../results/misty-v1-opponents-review-2026-11-03/idle-budget-persistent-emergency-review.json)
and [twenty-two-game audit](../results/misty-v1-opponents-review-2026-11-03/idle-budget-twenty-two-games-review.json).

At 23 strength games, the next parent Black game lost a searched rook ending,
bringing the parent score to 6/11; the incumbent score remains 10.5/12. All 31
closed attempts pass the audit. A classification of all six current losses
shows that all five parent losses ended with nonempty current support and a
completed king guard, with no sampled zero-risk alternative. Only the incumbent
loss ended in emergency play. Thus a visible-threat emergency repair addresses
a concrete flaw but is not an explanation for most losses.

In the new rook ending, the guard estimated immediate danger in three of 36
boards for Kf7-g7. Postgame truth shows Rb7 attacking along that rank, while Kg8
would survive immediately. This is not evidence that a different uncertainty
rule would win: evaluating only losing final positions would bias such a claim.
The active cohort continues without changes. See the
[all-loss classification](../results/misty-v1-opponents-review-2026-11-03/idle-budget-loss-mechanisms-through23.json)
and [twenty-three-game audit](../results/misty-v1-opponents-review-2026-11-03/idle-budget-twenty-three-games-review.json).

## A recovery win: nonempty output and accurate coverage are different milestones

Parent 1652106 White won, taking the partial parent score to 7/12. The incumbent
score remains 10.5/12. All 32 closed attempts (eight safety and 24 strength)
passed the independent audit. This game contains five extension calls: three
returned current boards, while two consecutive calls still ended in emergency
moves. All 34 candidate decision endpoints were reviewed, and every logged root
agreed with every currently observed square.

At ply 24, extra work returned 199 current boards, but none of the 32 searched
roots had the actual piece placement or the actual enemy king square. At ply 42,
all 17 current boards were searched and still missed the actual placement and
king square. Neither observation rules out the actual position in unfinished
pending work; the first also cannot rule it out among unsearched current boards.

After emergencies at plies 46 and 48, the ply-50 extension returned one board.
It located the enemy king correctly but put a hidden rook on a8 instead of f8.
At ply 54, one of six searched boards matched the actual piece placement, and a
matching placement remained in every later logged search. This compares piece
placement only, not histories, counters or castling/en-passant rights. It does
not identify which retained predecessor produced the later matching position.

The opponent made 18 consecutive emergency choices from ply 33 through 67.
This win therefore does not isolate the extension's effect on playing strength.
It does show that unfinished zero-current support can be temporary, and that
getting the first board back is different from restoring accurate coverage.
The candidate and both complete-screen requirements remain unchanged. See the
[recovery-win support review](../results/misty-v1-opponents-review-2026-11-03/idle-budget-recovery-win-support-review.json)
and [24-game prefix audit](../results/misty-v1-opponents-review-2026-11-03/idle-budget-twenty-four-games-review.json).

## A subsequent draw isolates completed exhaustion from unfinished recovery

Parent 1652107 Black drew by repetition, bringing the partial parent score to
7.5/13 while the incumbent pairing stays 10.5/12. All 33 closed attempts pass
the independent audit. The candidate recovered one current board after 1.702
extra seconds at ply 29, but this did not prevent a later completed-empty belief.

At ply 47, exactly 11 current boards remained, enumeration was complete and no
pending work existed. All 11 were searched. The recorded Qc6xe4 then revealed
White Re1. Applying that same ordinary queen capture to each recorded root
shows that all 11 predict either an empty e1 or White's king there. Each therefore
contradicts the newly delivered private observation. No referee truth is needed
to establish this rejection; no alternative move or game was simulated.

At the next decision there were zero current boards and zero pending work.
The remaining 28 choices were emergencies, with the prompt clock rising from
143.54 to 197.52 seconds. The opponent searched throughout. Earlier truncation
and dropped continuations are recorded, but locating the initial loss of the
actual position would require a separate diagnostic. This review establishes
the immediate rejection of the final retained set, not its original cause.

This is a distinct limit of the active feature: additional time can advance an
unfinished cursor but cannot reconstruct lost support once that cursor is empty.
The draw remains scored, all live sources stay frozen, and no follow-up test has
launched. See the [private-transition review](../results/misty-v1-opponents-review-2026-11-03/idle-budget-completed-empty-draw-review.json)
and [25-game prefix audit](../results/misty-v1-opponents-review-2026-11-03/idle-budget-twenty-five-games-review.json).

## Recovery designs must distinguish ancestor loss from service order

The retired process-supervised Misty backup transferred 772 boards in one
historical case, then both pools lacked current support for 32 later turns. Its
two natural transfers and 88.45% current-endpoint rate failed the 95% diagnostic
gate; it ran no strength games and remains stopped at the user's request.
Copying a current backup is not a source of possibilities after both pools empty.

The selected completed-empty cases have their last complete, untruncated sets
20, 32 and 64 plies earlier, with 48,487, 122,550 and 77,898 states respectively.
Replaying ten to 32 unknown opponent moves may be exponentially expensive.
The active cursor already resumes work, but its global hash retention can drop
intermediate ancestors; changing service order alone does not restore them.
See the [historical comparison and horizon inventory](../results/misty-v1-opponents-review-2026-11-03/recovery-history-and-horizon-review.json).

A read-only design review proposes a development feasibility comparison: full
ancestral checkpoints, both arms given the complete known observation suffix,
and direct bounded trajectory traversal versus the current intermediate-retention
queue. This would test whether later observations can reject branches before
capacity pruning. It has not been implemented, registered or run. The two
inspected examples cannot serve as fresh validation; no games follow from this
design. See the [review and proposed bounds](../results/misty-v1-opponents-review-2026-11-03/suffix-witness-design-review.json).

## A repeated opening loss with complete support

At 29 completed strength games, the partial scores are 8.5/14 against the parent
and 12.5/15 against the incumbent, with all 37 attempts including safety audited
cleanly. Incumbent 1653107 White repeated auxiliary 1642101 White's exact sequence:
e4 d5 exd5 Qxd5 d4 Qa5 Be3. The seven private observations, complete eight-board
root set and immediate king-risk counts agree across those two games.

All five actions minimizing the count of immediate losses (one of eight worlds)
lose specifically to Qa5. Every legal action has positive risk somewhere.
Thus more storage, more roots or a tie break among those five cannot repair this
decision endpoint. Other actions defend Qa5 at the cost of different risks;
these counts are not calibrated opponent probabilities.

The upstream default purifies to one action, but the saved logs do not contain
the raw pre-purification policy. We cannot attribute this loss to purification
instead of the solve, root weighting or the earlier d4 opening choice. An exact
fixed-input policy/commit diagnostic would be needed before changing how actions
are selected. No arbitrary mixture or forced opening is introduced. See the
[eight-world comparison and attack matrix](../results/misty-v1-opponents-review-2026-11-03/repeated-eight-world-opening-review.json)
and [29-game prefix audit](../results/misty-v1-opponents-review-2026-11-03/idle-budget-status37-prefix-review.json).


## Two further losses with complete belief support

The closed-game audit through 31 strength games adds incumbent game1653108White
and parent game1652108Black. Both lost with ordinary search on every decision
(51 and37 decisions respectively). Every recorded belief update was complete,
with no truncation, emergency decision or idle-budget activation. These games
therefore do not provide a direct comparison of the experimental intervention.

In the parent loss, the position at ply35 had exactly two current boards, both
searched: White's queen was either on g3 or d1. The actual placement, Qd1, was
included. The chosen f5-f4 left Rd4 capturable by the visible Be3 in both worlds,
but also attacked White's queen in the Qg3 world. The observed rook loss therefore
has an information-dependent tradeoff; it is not evidence that the bot simply
ignored a certain tactical loss. Subsequent queen/rook exchanges used exact
single-board roots, by which time Black was already substantially behind.

The incumbent loss included Qe3xe5, Re8xe5, Re1xe5 and an eventual hidden
promotion. The actual piece placement was absent from the32 search roots before
the queen exchange and present among all27 roots afterward. This distinguishes
sample coverage from belief exhaustion; it does not establish that the complete
belief excluded the real position.

Both final king-risk scans completed. The existing guard only redirects to a
zero-count alternative within its value band; it deliberately leaves the search
choice intact when all alternatives have positive counts. Minimizing those
uncalibrated fractions is a separate hypothesis, not a correctness fix.

Keep this cohort unchanged. The preregistered knowledge-scope diagnostic remains
the next small semantic check after the worker releases compute. Any later
solver/commit comparison should hold roots, private history, RNG, blueprint and
evaluation caches fixed before attributing a change to search or purification.
See [the source-linked private replay review](../results/misty-v1-opponents-review-2026-11-03/idle-budget-two-normal-search-losses-review.json).


## Complete-prefix timing and outcome review

Across the first32 audited strength games, the candidate logged1,377 decisions.
The two instrumented, sequential material/catastrophe guards used1,665.48 of
3,906.46 decision seconds (42.63%). This is measured wall time, not isolated CPU
cost. The share is substantial in both wins and losses. Guard completion and
redirection counts are preserved; removing them is not supported by this timing.
All six parent losses in that prefix had no emergency choices, and eight of the
nine total losses had none. Nonempty support can still be incomplete or poorly
weighted, so this does not establish accurate beliefs or absolve the search.
See the [complete-prefix component review](../results/misty-v1-opponents-review-2026-11-03/idle-budget-32-game-decision-components.json).

The next audited game,1652109Black, was a clean win against the parent with no
emergencies on either side and no extension activation. The candidate's final
Qe1-h1 used one complete, untruncated board matching the actual piece placement,
even though the opponent king was not currently visible. The parent still had
4,413 current boards and selected g3-g4. Kh3-g4 would survive the immediate
attack in the actual position, so the win is not classified as a forced terminal
sequence. See the [private-history win review](../results/misty-v1-opponents-review-2026-11-03/idle-budget-1652109-black-win-review.json).


## Attacking conversion against the incumbent

Game1653109Black finished as a clean125-ply win with no candidate emergencies,
no incumbent fallbacks and no extension activation. The final Qg1-a1 offer was
protected by Ra5, hidden from White. The incumbent took the visible queen with
Kb2xa1 and exposed its king to that rook. Kb2-b3 was an immediate safe alternative;
no counterfactual continuation or forced-win claim follows.

Before the queen move Black could not see White's king. Of32 sampled roots,21
placed it on b2 and11 on b3. Qg1-a1 had the largest logged action value and was
retained by the completed guards. This is a concrete successful offensive
sequence from normal search, without assuming the engine deliberately modeled
the eventual trap. The incumbent's728current boards and256search worlds were
not dumped, so their inclusion of Ra5 is unknown. See the
[private replay and geometry review](../results/misty-v1-opponents-review-2026-11-03/idle-budget-hidden-rook-queen-offer-review.json).

## Opponent fallback accounting through 37 games

The independent audit now covers all eight safety games and 37 strength games.
Partial strength scores are 11.5/18 against the parent and 15.5/19 against the
incumbent, with zero forfeits. Across 1,615 candidate decisions there were 19
extensions, five recoveries and 42 emergency decisions. The latest incumbent
win, 1653110 Black, had 48 ordinary candidate decisions, no extension activation
and no fallback by either side.

The parent used 53 emergency decisions across five games; the incumbent used
51 fallback decisions across six games. The candidate scored 5/5 and 5/6 in
those games, versus 6.5/13 and 10.5/13 where the respective opponent had no
fallback. These postgame subsets are confounded by the trajectory and must not
replace the registered scores or be read as causal feature effects. They reinforce
the need for the unchanged-parent comparison before attributing the incumbent
advantage to extra belief work. All games remain included and both screens
continue unchanged. See the
[37-game prefix audit](../results/misty-v1-opponents-review-2026-11-03/idle-budget-status49-prefix-review.json)
and [opponent fallback review](../results/misty-v1-opponents-review-2026-11-03/idle-budget-37-game-opponent-fallback-review.json).

## Rook loss before a terminal king trap

Incumbent game 1653110 White lost after 125 plies, using normal search for all
63 candidate decisions. Neither side used fallback, and the experimental extra
belief work never activated. The independent audit now covers 38 strength games:
15.5/20 against the incumbent and 11.5/18 against the parent, with no forfeits.
The incumbent pairing can finish at most 19.5/24, so this cohort cannot satisfy
the 20-point milestone. Finish the registered screens without changes or rerolls.

At ply 114 the material guard changed Kh4-g5 to Ra7xa6. In the actual position,
Kh4-g5 would lose the king immediately to hidden Kf6. The replacement avoided
that immediate loss but allowed hidden Re6xa6 to capture the rook. The actual
placement was absent from the 32 logged search roots; Kf6 appeared once with a
different rook location. Five roots allowed capture of Ra6. The complete
772-board belief was not dumped, so this is not evidence that it excluded the
real position, nor that removing the guard would improve the outcome.

After the rook capture, the actual placement appeared among all 24 searched
roots at plies 116, 118 and 120. At ply 116 both players had four pawns and Black
also had a rook. By ply 124 visible Rh3 attacked Kh4, with hidden Kf5 covering
g5. All 19 current roots were searched and included the actual placement. Every
available move left the king immediately capturable in the actual position;
the chosen Kg5 had the lowest logged risk count but was already losing.

All logged roots at the eight inspected endpoints agree with White's visible
squares. Referee positions were used afterward only for placement and immediate
attack checks. No alternate continuation was simulated. This gives another
normal-search loss to investigate with fixed inputs; it does not motivate a
new fallback patch. The already registered knowledge-scope diagnostic remains
the next compute action after the active cohort releases its locks. See the
[private observations, roots and attack audit](../results/misty-v1-opponents-review-2026-11-03/idle-budget-rook-loss-and-king-net-review.json).

## Guard cost is not duplicate Stockfish work

Source inspection explains the large measured guard-time share. Both guards
copy boards, check immediate king attacks and perform Python static exchange
evaluation; these functions do not directly call Stockfish. They use different
fixed sampling seeds and different minimum target values (300 and 500 centipawns
by default). The maximum-gain helper filters targets by that value, so blindly
sharing the final risk numbers would change semantics. Each guard already has
a local move cache.

A future native optimization would need to preserve both ordered world samples,
capture credits, cutoff-specific exchange results, RNG and cancellation behavior.
It would first establish speed and policy parity, without assuming that reduced
post-search cost automatically buys extra search in the same turn. No such
candidate or test was created; the knowledge-scope diagnostic retains priority.
See the [pinned source excerpts](../results/misty-v1-opponents-review-2026-11-03/commit-guard-computation-source-review.json).

The 39th strength game, 1652110 Black against the parent, won after 125 plies.
Neither side used an emergency move and the extension was inactive throughout
the candidate's 62 decisions. Partial scores are 12.5/19 parent and 15.5/20
incumbent. All 47 closed attempts, including eight safety games, passed the
[independent audit](../results/misty-v1-opponents-review-2026-11-03/idle-budget-status54-prefix-review.json).

## A concrete disagreement between king-risk guards

The next parent game, 1652110 White, lost after 99 plies. All 50 candidate updates
were complete and untruncated, with no emergency choice or extension. The parent
had three emergencies earlier but recovered and made an ordinary final move.
Both pairings now have 20 balanced-color games: 12.5 points against the parent
and 15.5 against the incumbent. All 48 closed attempts, including safety, passed
the independent audit; the remaining eight strength games continue unchanged.

At ply 98 the ordinary policy and material guard retained Kd2-e1, but the
catastrophe guard changed it to Kd2-e2. White had only its king and three pawns,
so neither king move could incur a non-king material loss above either guard's
cutoff. The redirection therefore came from the catastrophe guard's king-risk
step. That guard uses its own fixed-seed sample; its per-action risk table was
not recorded.

The independent final scan gave Ke1 a count of 163/1000 and search value 0.2641,
versus Ke2 at 166/1000 and 0.1288. These small count differences are not calibrated
probabilities or significant differences. No action had zero counted risk, so
the last guard did not override. In the actual position, hidden Rh2 captured
Ke2; Ke1 and four other king moves survived the immediate attack. No alternate
continuation was played, and saving that turn is not a proven win.

All 32 final search roots match the private observation. The actual placement
is absent from that sample; the full 2,044-board set is not dumped. The example
supports a future fixed-input comparison of guard samples and paired per-world
risk disagreements. Sharing a risk sample or requiring stronger evidence before
redirecting would be a distinct policy experiment, not an identity-preserving
speed optimization. No new diagnostic or candidate is registered from this case;
the existing knowledge-scope diagnostic remains next after the active cohort.
See the [source-grounded private replay review](../results/misty-v1-opponents-review-2026-11-03/idle-budget-disagreeing-king-guards-review.json).

The follow-up audit includes all 1,790 candidate decisions from the 40-game
prefix. Of 1,441 completed catastrophe guards, 32 redirected the input move.
All 32 have a comparable independent final risk table; 18 outputs are no better
on either that table's king-risk count or the search value, and worse on at least
one. Material safety can justify such tradeoffs, so these are not 18 proven
mistakes. Only one redirection was a king move in a king-and-pawns-only position:
the Ke1-to-Ke2 example above. It remains a single isolated example of that
mechanism. No guard change follows from this retrospective count. See the
[complete-prefix disagreement audit](../results/misty-v1-opponents-review-2026-11-03/idle-budget-40-game-guard-disagreement-audit.json).

## Recovered current support can still disappear at the next transfer

Parent game 1652111 Black lost after 112 plies. Extra belief work recovered two
current boards at ply 39 after 25 ms and 45 at ply 91 after 75 ms. There were
seven extension calls totaling 8.25 extra seconds and nine consecutive emergency
choices from ply 95 onward. Five unsuccessful extensions eventually exhausted
the pending queue at ply 103; subsequent updates were immediately complete-empty.
The parent made no emergency choices. This remains a loss in the registered score.

At ply 93 the four logged current boards include a placement match to the actual
position. Applying the recorded own move Rg6-g1 and, afterward for audit only,
the actual Qc7-a7 gives legal successors matching both Black private observations
exactly under the replay referee. Thus at least one logged frontier board has a
compatible continuation. The opponent action is only an existence witness;
it must not become input to a recovery policy.

The frozen cursor source gives a specific possible failure point. `step` moves
each published output through `add_input` into the existing pending queue.
`Work::insert` enforces capacity by deleting the greatest hash-ranked key.
The endpoint affects service order but does not take precedence over hash rank
in retention. Consequently a newly transferred current state can be discarded
before its next event is serviced. The source hash matches the frozen candidate.
The logs do not identify individual queue evictions, so this does not yet prove
where this game's witness was lost.

A subsequent native private-history locator should distinguish transfer eviction,
later descendant eviction and observation filtering before changing policy.
Protecting recent compatible frontiers within the same capacity is a concrete
development lead, separate from adding time, rebuilding from referee truth or
changing fallback evaluation. No new protocol or implementation was launched;
the registered semantic diagnostic remains ahead of it. See the
[private witness, telemetry and source review](../results/misty-v1-opponents-review-2026-11-03/idle-budget-recovered-frontier-loss-review.json).

The matching White game drew by threefold repetition after 133 plies with no
emergencies on either side and no extension activation. The independent audit
now covers 50 closed attempts (eight safety and 42 strength). Partial scores are
13/22 parent and 15.5/20 incumbent; six registered strength games remain.
