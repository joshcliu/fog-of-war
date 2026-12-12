# Bounded compatible-root reuse

## Completed full screen: November 5

The unchanged candidate finished its complete Mac screen at **9.5/24
(5 wins, 9 draws, 10 losses)** against frozen Mac Idle Budget, with zero forfeits
or technical failures. It fails the registered 15-point advancement rule; no
Linux test, confirmation or promotion follows.

The [independent terminal audit](../results/macos-misty-root-reuse-screen-review-2026-11-04-v1/audit.json)
passed all 24 game reconstructions, 139 source pins, native/Stockfish identities,
commands, clocks and private root ancestry. It rejected twelve deliberately
corrupted copies. The mechanism applied on 595 decisions, every one following
an interrupted search, with 5,658 carried-root occurrences and 5,410 occurrences
absent from the corresponding fresh sample. Those are repeated occurrences,
not unique positions or independent trials.

Across 1,287 candidate decisions and 1,283 parent decisions, the candidate had
23 emergencies versus four for the parent, and 83 incomplete optional checks
versus 59. The trajectories differ, so these counts do not isolate a causal
belief or timing regression. They do show that successful reuse and safe
checkpoint retention were insufficient for improved playing strength here.

The [separate last-root recovery diagnostic](last-search-root-recovery-2026-11-05.md)
then completed and failed its own availability gate. It does not reverse this
negative screen. Earlier partial descriptions below remain historical snapshots.

The fixed-work mechanism diagnostic passed on November 5 UTC (November 4 local):
eight fresh private-history cases, three next-turn applications, and one changed
final move. This is evidence that the mechanism operates, not that it wins more.
The frozen playing defaults and Linux repair cohort are unchanged.

## Why this experiment

The preceding [compact blueprint diagnostic](misty-blueprint-summary-2026-11-04.md)
failed its exact next-root-overlap gate. Its separate saved-data audit found 47
distinct positive-weight continuations compatible with both new observations
across three on-policy streams, but only one appeared in the next uniform sample.
That suggested testing continuity of search roots rather than injecting cached
values into mostly unrelated roots. The failed lookup gate remains failed.

## Isolated change

The base is the frozen Mac Idle Budget diagnostic runtime, without the newer
Linux solver repairs. Search still uses 32 roots and 8,192 tree nodes. The main
belief, guard sampling, Stockfish, solver arithmetic and clock formula are intact.

At completed iteration checkpoints 32, 64, 128 and subsequent powers of two, the
candidate can copy the expanded two-ply frontier under its highest-probability
own action. A copy contains full positions, proposed opponent replies and model
mass; it carries no tree nodes, regrets or blueprint values. Each export is
atomic, limited to 1,024 paths, and shares a 25 ms per-turn soft allowance with
the later filtering work. All work occurs inside the existing turn deadline.
An interrupted export retains the preceding completed copy.

The forecast expires after one own/opponent turn. Its private-history prefix,
actual own move, post-own-move observation and post-opponent-move observation
must all match. The selected roots must have the exact current legal action set.
A guard choosing a different own move discards the forecast.

The next search preserves the first 16 fresh uniform draws and samples at most
16 distinct compatible continuations, weighted by the previous model's reply
probabilities. Remaining slots are filled from the original fresh sample, with
no duplicates. Fewer than 32 fresh roots leaves the sample unchanged. Zero model
probability excludes a proposal from this mixture; it does not delete a world
from the independent main belief. These are model proposals, not calibrated
posterior probabilities, and this experiment does not repair belief exhaustion.

## Completed mechanism diagnostic

[Protocol](../benchmarks/plans/macos-misty-root-reuse-2026-11-04-v1.json),
[gate](../results/macos-misty-root-reuse-2026-11-04-v1/gate.json), and
[implementation](../benchmarks/misty_root_reuse/policy.py).

All eight registered streams were eligible. Each used the first adjacent pair
of searched 32-root decisions at or after ply 20 in the eleventh balanced pair
of the conservative and moderate timing arms. Cases were selected without
outcomes. Each mode used fresh diagnostic seeds, 128 fixed iterations, recorded
private observations/root subsets and clamped recorded own moves.

| Check | Result |
| --- | --- |
| Default-off and read-only parity with parent | Exact in all eight cases, both decisions |
| Candidate first-decision parity | Exact in all eight cases |
| Reuse applications | 3/8 cases; 7, 9 and 1 carried roots |
| Changed final moves | 1/8 cases |
| On-policy first moves | 5/8; the three off-policy histories correctly refused reuse |
| Capture plus filter overhead | About 4–16 ms per candidate turn |
| Synthetic contracts | Private lineage, stale/action/view rejection, legality, cancellation, mixture and uniqueness passed |
| Forced search interruption after checkpoint 64 | Parent and read-only observer retained identical decisions |
| New games / strength evidence | 0 / none |

Some later exports hit the 1,024-path limit; earlier completed snapshots remained
available. The forced-interruption case did **not** demonstrate successful root
reuse after cancellation: the older snapshot described a different action and
was correctly discarded. Actual timed usefulness remains a separate question.

## Whole-turn safety study

The separately preregistered [wire protocol](../benchmarks/plans/macos-misty-root-reuse-wire-2026-11-04-v1.json)
completed locally, with four 30+1 games capped at 80 plies and four 180+2 games
capped at 60 plies, balanced by color. Every game used an ordinary evolving
private history, with no artificial re-rooting. All games are sequential under
the compute lock and memory watchdog. Scores are descriptive safety results.

In addition to both-side clocks, startup, legality, endpoint and guard checks,
an independent replay audit reconstructs every reused root from its saved prior
root, actual own move and proposed opponent reply. It reads only that player's
observations and own moves, not referee boards or the actual hidden reply.

Admission requires all eight clean games, at least 40 normal-clock 32-root
candidate decisions, at least ten reuse applications across at least two normal
games, and completed snapshots on interrupted turns. Any technical failure stops
the study; a failed availability gate does not expand the sample. A pass permits
only a separately registered strength screen. No automatic promotion or Linux
score pooling is allowed.

All eight games passed, with zero forfeits or engine restarts. The separate
[terminal audit](../results/macos-misty-root-reuse-wire-review-2026-11-04-v1/audit.json)
also passed: 133 source pins, all 535 decisions and 11 deliberately corrupted
evidence variants. It independently checked 1,235 carried-root occurrences.

| Measure | Short clocks, four games | Normal clocks, four games |
| --- | --- | --- |
| Reuse decisions | 83 | 43 |
| Carried-root occurrences | 795 | 440 |
| Applications following an interrupted search | 83 | 43 |
| Decisions introducing roots absent from the fresh sample | 80 | 42 |
| Candidate / parent emergency decisions | 0 / 0 | 9 / 1 |
| Descriptive capped points | 2/4 | 1.5/4 |

Thus actual timed reuse survives search interruption; the interruption marker
includes capacity stops as well as deadlines. Maximum measured export/filter
overhead was 25.081 ms, within the registered allowance plus 10 ms audit
tolerance. These data do not establish a playing advantage. Seven capped games
drew; the remaining normal-clock game was lost. In that loss, the candidate's
last turn had an unfinished empty main belief, failed ordinary idle recovery,
and selected an emergency move. The feature intentionally does not search a
forecast when the main enumerator is empty. The emergency count difference is
descriptive because the players followed different trajectories.

## Registered full screen

After both safety gates passed and their processes exited cleanly, the
[24-game Mac screen](../benchmarks/plans/macos-misty-root-reuse-screen-2026-11-04-v1.json)
launched against frozen Mac Idle Budget. It uses the unchanged safety-tested
implementation, 180+2 clocks, the ordinary 1,000-ply cap and twelve fresh
balanced-color pairs starting at seed 2481101. Score/failure accounting
contracts run before the first game. Every game receives private lineage,
clock and legal-replay checks; terminal review remains required.

At least 15/24 with zero forfeits and clean evidence advances this *parent
screen*. The research goal still requires at least 18/24 against the Linux
incumbent and the other frozen opponents. No Mac result, partial score or
passing safety gate satisfies that goal. There is no automatic Linux dispatch,
confirmation, promotion or arena upload.

The first closed pair scored 1/2 (one win, one loss), with no technical failures.
This is a partial screen and selects nothing. In the White win, the candidate
had zero emergency decisions while the parent finished with four, starting at
ply 99. In the Black loss, the candidate had 21 emergency decisions starting at
ply 29; the parent had none. The candidate's last turns reported a completed
empty retained belief, not an unfinished update. This does not imply that the
full mathematically compatible set was empty. The surviving search-root cache
is currently not admitted as an emergency search input.

These are descriptive trajectory differences, not a causal attribution to
reuse. The [closed-pair trace summary](../results/misty-root-reuse-first-pair-2026-11-04-v1/observations.json)
records both endings without new searches, hidden-board input or parameter
changes. All remaining registered games continue unchanged. The preregistered
[terminal review](../benchmarks/plans/macos-misty-root-reuse-screen-review-2026-11-04-v1.json)
will additionally verify that every forecast's source board belonged to the
preceding search, and will verify the frozen Stockfish executable hash. It is
prepared but cannot run until all 24 games finish.

## First four complete pairs: descriptive trajectory review

The fixed first four balanced pairs contain eight games and 2/8 candidate points
(one win, two draws, five losses). Every game and both players are included in
the [saved trace review](../results/misty-root-reuse-first-four-pairs-2026-11-05-v1/trace-review.json).
This remains an incomplete strength screen and changes no selection rule.

One loss ended in the previously described empty-belief emergency. The other
four ended with 7,189, 2,647, 1,898 and 276 usable boards respectively. Their
independent risk scans completed, and every chosen losing move already had
minimum estimated king-capture risk: 99/1,000, 20/1,000, 180/1,000 and 40/276.
Every available action had some sampled danger. A stricter minimum-risk guard
would therefore keep these same final moves, except for possible tie-breaking
in the first case. That is not a counterfactual game outcome.

At each of these five losing endpoints the player's private view showed only
its king and pawns remaining. Postgame full-board inventories showed material
deficits of 6–26 conventional points. These are descriptive final conditions,
not evidence that every earlier sacrifice was mistaken. For example, White
2481103's Qd1xd3 at ply22 captured a visible enemy queen before being recaptured:
counting only the subsequent loss of our queen would falsely label an equal
queen exchange as a nine-point blunder. Both ordinary material guards completed
on that decision. No referee information enters a candidate.

The two draws were threefold repetitions. White 2481102 had an extra queen by
the final full-board inventory and a positive displayed value, but that alone
does not prove a privately identifiable winning continuation. The existing
known-repetition diagnostic and its conservative exact-history requirements
still apply; this observation does not justify banning draws.

The implication is limited: these early outcomes do not support adding another
end-of-turn risk override. Evaluate the complete root-reuse screen, inspect
earlier choices and preserve the separate empty-belief recovery question. Raw
piece counts and saved telemetry were read; no bot, counterfactual rollout or
new rule simulation was run during this review.