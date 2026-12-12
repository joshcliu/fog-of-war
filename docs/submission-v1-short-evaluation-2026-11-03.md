# Shortened v1 evaluation — November 2 evening / November 3 UTC

The user explicitly asked to stop after approximately 20 games and test other
opponents before submitting v1. This supersedes the earlier request to finish
the original 100. No further confirmation games are authorized by that old plan.

The balanced first 20 scored **16/20 (15W, 2D, 3L)**. Game 21 was already running
when the stop was requested; its draw is preserved, giving **16.5/21** overall.
Both sides had zero forfeits; the candidate made zero emergency decisions.
Stopping after seeing partial results means this is descriptive evidence, not a
passed fixed-sample 100-game confirmation. The frozen research incumbent remains
unchanged. Raw historical protocols, failed audits, game outcomes and job status
are preserved; administrative SIGINT exit -2 is not counted as a game loss.

The [terminal audit](../results/misty-confirmation-continuation-review-2026-11-02/user-shortened-final-audit.json)
verified the schedule, all-attempt ledger, inactive stop boundary, inherited
artifacts and raw evidence. The original guard audit rejected one opening-book
move because it expected search telemetry. The pinned upstream engine explicitly
returns forced book moves before search. The replacement auditor verifies the
exact private-observation fingerprint and legal forced move against the two
entries in the unchanged archive; it retains every previous search guard check.
This fixes an evidence checker, not the policy or its score.

The [new protocol](../benchmarks/plans/sketch5-misty-v1-opponents-2026-11-03-v1.json)
keeps the exact 18.5/24 candidate and its runtime. It tests 20 games against each:

- Frozen native auxiliary recovery: the historical 58/100 candidate with 4096
  modeled particles and broader clock-scaled roots, including its recovery policy.
- Earlier bounded Misty: the same system-allocator runtime and controller, with
  resolving limited to the original opening window instead of the entire game.

Each pairing has ten fresh seeds with both colors. Opponent order alternates
between pairs. Four short smoke games precede the 40 strength games. All use
180+2 clocks, the unchanged two physical CPUs/four hardware threads, an 8 GiB
address-space ceiling, process-local THP disabling and host-pressure admission.
Timed games run sequentially; each frozen bot retains its own time-allocation
policy. No GPU, new model, bot build or policy patch is involved.

Remote checks first verify artifacts, previous stop, exact commands, schedules,
private observations, clocks and audit fault cases, including opening-book cases.
Every failure is preserved and stops the job for review. No failed seed is rerun.
All 20 games per opponent finish before comparing scores. At least 12/20 against
each with no forfeits and clean audits supports a provisional v1 recommendation;
this is not the formal research promotion standard. No automatic 100-game stage,
arena upload, default switch or automation restart follows this study.

Arena packaging and compatibility validation remain separate: official memory
limits, Python/native dependencies and launch behavior still need verification
before an upload-ready bundle exists.

**Completed results, verified November 3:** auxiliary recovery **10.5/20**
(10W/1D/9L), earlier Misty **12/20** (11W/2D/7L), zero forfeits on either side.
The [complete audit](../results/misty-v1-opponents-review-2026-11-03/terminal-cohort-audit-v1.json)
passed all 44 scheduled attempts, including the four smoke games, exact commands,
raw private inputs, both clocks, host-admission samples and provenance checks.
There were 81 candidate emergency decisions in 1,625 strength-game decisions:
49 against auxiliary recovery and 32 against earlier Misty. Opponent fallback
counts were independently checked against raw telemetry: 66 auxiliary fallbacks
and five earlier-Misty emergencies. These are distinct fallback implementations.

The registered paired bootstrap intervals are 37.5–67.5% against auxiliary and
40–80% against earlier Misty. Neither establishes a general-strength advantage.
The planned 12/20 against both opponents criterion failed, so the conditional
export is not eligible and no submission/default change follows. The retained
16/20 incumbent result is still descriptive evidence against that opponent;
the stopped 100-game evaluation will not resume. The two postgame diagnostics
below have also completed; neither launches a new strength stage.

The rules audit subsequently completed in about six seconds on Sketch5. All
6,478 delivered one-ply successor checks from the 44 recorded games and the four
positive/negative controls passed. The independent
[coverage review](../results/misty-v1-opponents-review-2026-11-03/rules-audit-coverage-review.json)
verified every expected observer/ply entry. Full referee states seed only this
postgame verifier; no decision or new game is produced. This rules out the tested
one-ply rejection errors, not long-horizon retention loss.

The conditional locator completed at 07:49 UTC with exit 0. Starting from the
public initial board and replaying only White's private observations and own
moves in parent 1643105 White, it found the actual position present through ply
18 and absent from ply 20 onward. Ply 20 is the first output truncation at the
262,144-board cap. The retained set later shrank to nine, four, two and zero
boards at plies 32, 34, 36 and 38 respectively. All 20 decision endpoints matched
the original counts, history digests and recorded roots, with complete updates
and no dropped continuations. Referee truth was used only after each update to
check membership; it never selected or repaired boards.

This confirms a concrete retention-loss mechanism in this selected development
example. It is not a strength result, a prevalence estimate or a demonstration
that a larger cap or recovery mechanism would save the game. The offline audit
allowed ten seconds per update to complete enumeration; those times are not
comparisons to the original one-second game allowance. The next research question
is preserving useful belief diversity under the existing resource budget, with
held-out diagnostic histories before any new strength evaluation. No new policy
or follow-up game batch has been launched. See the
[completion review](../results/misty-v1-opponents-review-2026-11-03/retention-locator-completion-review.json).

## Evidence review while the study runs

The entries below are historical partial snapshots; the completed results above
are authoritative.

Latest verified state, 03:40 UTC: **7.5/14 auxiliary**, **7/13 earlier Misty**,
zero forfeits; parent 1643107 White was live. All 27 closed games and 1,155
candidate decisions passed the independent audit. The latest parent loss had
no candidate emergency, reinforcing the limits of the earlier associations.

At 03:33 UTC, 25 of 40 games were complete: auxiliary **6.5/13** (6W/1D/6L),
earlier Misty **7/12** (6W/2D/4L), zero forfeits. Auxiliary 1642107 White was
verified live. Independent audits cover all 25 closed games, 1,065 candidate
decisions and 62 emergency choices. The full attempt-ledger audit remains pending.

At 03:26 UTC, 24 of 40 games were complete: auxiliary **6.5/12** (6W/1D/5L),
earlier Misty **7/12** (6W/2D/4L), zero forfeits. The next auxiliary game was
verified live. Independent audits through game 23 cover 1,007 candidate decisions
and 56 emergency choices. These partial results do not yet establish that the
candidate is stronger against either new opponent.

The [source/membership review](../results/misty-v1-opponents-review-2026-11-03/bounded-empty-source-and-membership.json)
establishes that a completed-empty bounded enumerator has no way to recreate
discarded boards. At ply 32 of parent 1643105 White, all nine retained roots were
used and none matched the actual piece placement. Thus increasing the number of
searched roots alone cannot address that turn. The first point of support loss
is still unknown, and this postgame check supplies no information to the bot.

Auxiliary 1642106 Black instead made 20 consecutive emergency choices while its
enumeration was unfinished. It spent one second per update, left 3.7–4 seconds
of its turn allowance unused and never produced a new current endpoint. See the
[private trace](../results/misty-v1-opponents-review-2026-11-03/private-pending-exhaustion-game23.json).
Pending work may itself contain only invalid histories; these observations do
not establish that a larger update allowance would rescue the position.

Before attributing these failures to pruning, a separate
[native rules diagnostic](../benchmarks/plans/sketch5-misty-belief-rules-audit-2026-11-03-v1.json)
is registered locally and unexecuted. After the unchanged cohort finishes, it
will check all delivered transitions from all 44 scheduled games, including
smoke. Each one-ply verifier is initialized from the previous referee state and
receives the existing private observation encoding. The actual successor must
survive without truncation or timeout. Full states are confined to this postgame
verifier; it performs no move selection, Stockfish evaluation, training or games.
Passing would rule out the tested one-ply discrepancies, not prove exhaustive
long-horizon support or recovery. Frozen artifacts and defaults remain unchanged.

The [outcome/private-position review through 23 games](../results/misty-v1-opponents-review-2026-11-03/private-outcome-review-through-23.json)
checks both wins and losses. All six wins against earlier Misty occurred without
opponent emergencies. All four losses against it included candidate emergencies;
across both opponents, seven games with candidate emergencies scored 1/7. These
are descriptive associations, not causal estimates or permission to exclude games.
The representative parent 1643106 Black win ends with the opponent making a
searched king move onto a file attacked by a hidden rook. Both bots searched
throughout; no emergency policy explains that result.

Auxiliary 1642101 White is a contrasting seven-ply loss with no fallback on
either side. At ply 6 the candidate had a complete, untruncated set of eight
boards and searched all eight. The actual hidden queen on a5 was represented.
Every legal action had positive immediate king-loss risk in that set; the chosen
`c1e3` tied the minimum count at 1/8. The real position was that losing case.
Thus this example is not missing support or insufficient root sampling. Those
counts are fractions of retained boards, not calibrated opponent probabilities.
No alternative move or weighting scheme has been run, and none is claimed to
save the game. Belief recovery and decision quality under a healthy belief need
separate evidence.

Further review of parent 1643105 White isolates output retention from deadline
handling: every update through ply 38 was complete with zero dropped pending
continuations, and the longest took 0.842 seconds. Initial output truncation
was at ply 20. See the
[completed-update window](../results/misty-v1-opponents-review-2026-11-03/completed-updates-retention-window.json).
The separate [retention locator](../benchmarks/plans/sketch5-misty-retention-locator-2026-11-03-v1.json)
is implemented and registered but unexecuted. After the cohort and successful
rules audit, it will replay the private history from the public initial board,
require the same completed counts/digests and all recorded roots, then compare
the full retained set with postgame truth. The offline completion allowance is
10 seconds per update within 300 seconds total; this is not a candidate budget
change or timing comparison. It reports the first lost actual state, whether or
not that agrees with the output-retention hypothesis. No retry or strength stage
follows automatically.

At 03:11 UTC, both opponents had ten completed games, with 5.5 points each and
zero forfeits. All 20 closed games and 877 candidate decisions passed the
[expanded audit](../results/misty-v1-opponents-review-2026-11-03/audit-coverage-through-20.json).
The newest loss contains 23 consecutive emergency decisions, bringing the total
to 36. Its [private trace](../results/misty-v1-opponents-review-2026-11-03/private-persistent-exhaustion-game20.json)
shows a completed-empty bounded belief from ply 38 onward, after earlier
truncation. Every subsequent decision returns in less than 1 ms with ample clock.
This establishes a persistent empty-set episode, not merely a one-second
enumeration deadline. It does not establish why the logically valid support was
lost or prove that a proposed recovery would win. The test remains unchanged.

As of 03:05 UTC November 3, 19 of the 40 strength games were complete: auxiliary
5.5/10 and earlier Misty 5.5/9. The worker was playing the tenth parent game.
The [expanded audit coverage](../results/misty-v1-opponents-review-2026-11-03/audit-coverage-through-19.json)
checks 835 candidate decisions and 13 emergencies. All repeated records agree
between windows. This still does not substitute for the terminal attempt ledger.

The [private emergency review](../results/misty-v1-opponents-review-2026-11-03/private-emergency-review-through-19.json)
records both a visible-threat failure and a recovery counterexample. At ply 96
of parent 1643104 White, a visible rook on h1 attacks the king on h2. The bot has
155 seconds on its clock and a 4.50-second total allowance, but its one-second
belief update produces no current board. It skips the belief-dependent search
and king guard, chooses the first legal UCI move (bishop g3b8), and loses as its
king becomes capturable. This emergency path is confirmed in the frozen
controller source. It is not a Stockfish evaluation of that bishop move.

In contrast, auxiliary 1642105 White has no current boards at ply 28, returns to
169 current boards and normal search at ply 30, and eventually wins. Across the
13 emergency choices, ten have unfinished enumeration and three have a completed
empty bounded enumeration; neither state establishes that the complete logical
set of compatible boards is empty. These observations motivate a later, separate
study of belief-independent visible-threat protection or bounded update
continuation. No changes are made during this evaluation, and no alternative
move or policy has been tested from these positions.

The first 12 closed strength games passed the independent private-input,
command, clock and telemetry audit: 504 candidate decisions, including 11
emergency choices. They remain partial results. The two overlapping audit
windows agree byte for byte on repeated records:
[first eight games](../results/misty-v1-opponents-review-2026-11-03/first-eight-screen-wire-audit.json)
and [window through game 12](../results/misty-v1-opponents-review-2026-11-03/screen-window-through-12-wire-audit.json).

The snapshot client now orders closed records by publication time of
`execution.json`. Previously, filename ordering could select one opponent's
older games before another opponent's new games. Existing snapshots and results
are preserved; this is an inspection fix, not a change to the bots or run.

The [terminal auditor](../scripts/audit_misty_opponent_cohort.py) is prepared to
check all 44 attempts (four smoke and 40 strength), the declared schedule, raw
game records, both clocks, saved host-admission samples and aggregate scores.
Its per-game routine reproduced the preserved eight-game audit. The complete
ledger audit has not run: it requires terminal remote status with an absent
worker and a complete canonical fetch. A passing partial window cannot satisfy
that prerequisite or authorize packaging.
