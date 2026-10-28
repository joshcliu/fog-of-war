# Research after the Sketch5 migration

Priority is general tournament strength, using frozen native Adaptive as the
main opponent. Builds, tests, simulation and training run on Sketch5. The local
viewer reads fetched results. The research heartbeat is now active every15minutes;
the separate scouting heartbeat remains paused.

## Current status

Updated2026-10-26: the coverage/value cohort completed normally at01:14:32Z.
All three24-game screens failed advancement: coverage12points(12W/12L),
value-half9points(8W/2D/14L), combined11.5points(11W/1D/12L). No forfeits or
clock anomalies occurred in any of the96 safety/screen games. No candidate
was selected and no confirmation ran. The next preregistered study is the
belief-retry mechanism check described below. Earlier status paragraphs are
historical snapshots.

Detached job `sketch5-coverage-value-v1` launched2026-10-25T23:20:35Z
(worker414808, runner414826). The isolated candidate built successfully;
native, coverage, value-scale and integration tests passed. All8 fixed-work
default-off compatibility decisions matched the frozen Linux incumbent.
All48 development diagnostics finished, and short-clock safety games started.
The larger
cohort protocol and gates are recorded at the end of this document. Earlier
launch descriptions below are historical; the depth and calibration jobs have
completed. The user has since reactivated the research heartbeat as described
in the continuing-loop section below.

## Completed depth study

The server's adaptive Stockfish depth screen completed24/24 games:13W/3D/8L,
14.5points, zero forfeits and zero clock anomalies. It misses the prespecified
15-point gate by half a point; no confirmation or promotion follows. All1223
screen decisions selected depth4, so the screen did not exercise the lower
clock thresholds. The8-game short-clock safety test used depth1 and passed.

At2026-10-25T22:47Z, detached job `sketch5-parallel-tree-v1` launched on the
idle server. All four gate regression tests and the compiled tree probe's
private-history preflight passed. The1/2/4-worker calibration is running;
full-game checks and the tree study remain conditional on its gates.

## Next research questions

| Track | Concrete comparison | Why it is justified | First decision |
| --- | --- | --- | --- |
| Retained search trees | Reused tree versus reconstructed tree at identical private histories and equal budgets; log distinct boards, root weights and move values | One diagnosed loss had4115 carried roots but34 feasible boards; a fresh tree chose differently. This is a diagnostic lead, not proof of bad reuse. | Identify a specific value/weighting failure before implementing one opt-in refresh rule. |
| Fog-aware evaluation | Stockfish, calibrated Stockfish, ordinary-board features, and a belief/history-conditioned value model trained on uncertainty-preserving continuations | The first small model scored10/24 and did not establish an extra visibility benefit. Larger models need more appropriate targets. | Freeze dataset splits by parent game and an offline validity gate before fitting; screen only an eligible candidate. |
| Hidden-threat handling | Track threatening-world coverage and solving weight; compare a narrowly targeted expansion/weighting change with the incumbent | Some losses occurred with the true threatening world already represented. The first threat-expansion screen scored14/24, below advancement. | Distinguish omitted worlds from represented-but-undervalued threats using saved private-history fixtures. |
| Opponent robustness | Evaluate any successful candidate against the paper reference and other frozen styles, with balanced colors | Beating one version may exploit a specific weakness. | Run after a candidate passes its main screen and confirmation; use independent seeds. |

The first diagnostic batch should keep bot behavior unchanged and inspect the
four loss positions in `docs/time-management-2026-10-21.md` plus the hidden-check
fixture in `docs/arena-scout-2026-10-21.md`. These are development fixtures and
cannot serve as confirmation evidence. Better labels must keep continuation
agents restricted to their observations and histories, rather than revealing
the sampled full board to them.

## Work already completed

- 64 root worlds:9.5/24 points; no advancement.
- 128 root worlds:15/24 in screening, then23.5/60 in the user-stopped confirmation.
  Do not restart that confirmation without an explicit request.
- Extra hidden-threat expansion:14/24; no advancement.
- First learned evaluator:10/24; no advancement.
- Adaptive outer-search time:11/24; no advancement despite more compute.
- Public-opening tests did not establish an improvement; copying top-team move
  frequencies is lower priority than the value and belief diagnostics.

## Parallel scheduling

Sketch5 has128 physical CPU cores, but it is shared. Start by measuring1,2 and4
workers, each with two distinct physical cores and their SMT siblings. Four
matches would use8 physical cores/16 logical CPUs, not the whole server.

The existing launcher still serializes jobs; launching several copies today
would queue them on the same source and compute locks. Do not remove those
locks indiscriminately. Use one controlled dispatcher that owns the study lock
and allocates disjoint core groups to its children. It must check source hashes,
preserve every attempt, and keep builds/training outside the timed batch.

`benchmarks/plans/sketch5-parallel-2026-10-25.json` records the planned matched
decision calibration and conditional full-game reliability checks. The authenticated connection was verified and the prior worker was confirmed
completed before launching this study.

The user subsequently authorized calibration followed by one parallel
experiment. `benchmarks/sketch5_parallel.py --then-tree-study` implements that
chain. It first runs gate regression tests on Sketch5, then24 matched opening
blocks at1/2/4 workers, then the conditional full-game checks. Only a passing
worker count can launch `benchmarks/sketch5_tree_reuse.py`:12 paired comparisons
(24 target decisions) on the four selected private histories. Both arms use
the same fixed-work prefix; any prefix mismatch invalidates the pair and stops
the study. The protocol is `benchmarks/plans/sketch5-tree-reuse-2026-10-25.json`.
The runner is now active after engineering validation. No throughput result
is claimed until all24 blocks complete.

The following command has already launched the unique job. Do not repeat it:

```
python3 scripts/remote_compute.py run --id sketch5-parallel-tree-v1 --managed-lock -- .venv/bin/python -u benchmarks/sketch5_parallel.py --then-tree-study
```

If the calibration passes, use bounded parallel match lanes for later screens,
independent label-generation games, and validation suites. GPU training is a
separate resource decision after a dataset and model are specified and current
GPU availability is checked. Do not infer a GPU reservation from an earlier
idle snapshot.

## Timed calibration result and bounded follow-up

All24 blocks completed2026-10-25T22:51Z. Throughput was1.9988x for2 workers and
3.9962x for4, with no errors or fallbacks. Both preregistered gates failed:
2-worker grouped expansion/iteration ratios crossed the10% bounds;4-worker
expansion bootstrap interval was[0.9842,1.2687]. No full-game gate or original
timed tree study ran. General parallel timed matches remain unvalidated.

Source inspection shows asynchronous expansion threads racing with regret
iterations; work counts can change through scheduling and different search
paths. This is a hypothesis, not proof that contention is absent. An illustrative
matched Black task had40 expansions/82821 iterations in serial versus256/25083
at4 workers, both lasting about1.108seconds.

A separate protocol, `benchmarks/plans/sketch5-fixed-work-2026-10-25.json`, uses
fresh seeds and128 serial search rounds. It requires exact non-timing output
parity, latency bounds and speedup before running24 fixed-work tree decisions.
This narrower experiment cannot validate parallel time-budgeted games and does
not replace the failed calibration. The original timed protocol is preserved.

## Completed parallel fixed-work diagnostic

Job `sketch5-fixed-work-v1` completed2026-10-25T22:56:39Z, exit0. Four new gate
regression tests passed. Twelve fresh calibration blocks compared48 identical
lane/seed/private-history tasks under each worker count. All non-timing outputs
matched exactly, including moves, action values, root weights and warm prefixes.

| Workers | Median whole-batch speedup | Geometric mean target-search time ratio | P95 target-search time ratio | Gate |
| --- | --- | --- | --- | --- |
| 2 | 1.9959x | 1.0230 | 1.0508 | Pass |
| 4 | 3.9641x | 1.0813 | 1.0865 | Pass |

Batch throughput includes process launch, completion polling and diagnostics;
it is not an isolated engine-instruction throughput estimate. Four workers
were admitted only for the fixed128-round experiment. The earlier timed-game
calibration failure is unchanged; no timed full-game validation was run.

All12 research pairs/24 target decisions finished at4 workers. Each arm used
the same32-round synthetic warm prefix and128 serial target search rounds,
with256 world targets and Stockfish depth1. Prefixes matched in every pair;
source, binary, engine and input hashes were verified. Equal rounds do not
imply equal expansions or equal elapsed time between retain/rebuild arms.

| Selected position | Retain: immediate king exposures /3 | Rebuild: immediate king exposures /3 | Observation |
| --- | --- | --- | --- |
| 45106 Black | 3 | 3 | Both modes still opened the hidden queen diagonal. One changed knight destination did not help. |
| 45104 Black | 2 | 3 | Rebuilding changed one surviving Kg7 choice to exposed Ke6. |
| 45101 White | 1 | 0 | Rebuilding changed one exposed Kh4 choice to Qh8; the other two already chose Qh8. |
| 45110 Black | 3 | 3 | Both continued to choose exposed Kxf7. |

Totals are9 immediate exposures/12 in each arm;3 pairs changed moves. These are
selected-loss diagnostics, not win rates. A threatened king is scored from
referee truth only after the decision; this truth never enters the probe.

The informative45101/799002 pair retained38 root entries covering28 distinct
boards from the34-board feasible belief. Its Qh8 utility was-0.25548 and Kh4
utility-0.02976, with raw Kh4 probability0.70150. Rebuilding represented all34
boards and gave Qh8 utility0.88235 and probability1. Both candidate moves had
uniform feasible-state immediate-loss fractions2/34, so that statistic alone
cannot explain the difference. Root coverage, continuation values and inherited
regrets changed together; this experiment does not isolate which caused the
improvement. Conversely,45104/799003 shows that discarding the tree can remove
a useful surviving choice. Do not implement a universal tree reset from this.

A bounded next hypothesis is to preserve reusable continuations while checking
coverage of distinct current-belief boards and refreshing missing root support.
This needs its own implementation, preregistered decision rule and fresh
validation; nothing was promoted or launched beyond the requested experiment.

Evidence: `results/sketch5-fixed-work-2026-10-25/calibration-summary.json`,
`summary.json`, `provenance.json`, and each `research/*/comparison.json`.
All three Sketch5 jobs are complete. Both automations remain paused.

## Larger cohort authorized2026-10-25

The next bounded cohort compares three opt-in candidates against the unchanged
Linux incumbent: small-belief root coverage, nonterminal leaf shrinkage0.5, and
their prespecified combination. Only beliefs of at most min(effective target,256)
are repaired; every carried continuation survives. Only uncertain leaf values
are shrunk; native terminals and repetition draws remain exact.

Each candidate has8 short-clock safety games followed by24 fresh screening
games. Both colors and all failures count. Screens use180+2,1second outer search,
256worlds,4096retained,1million capacity, depth1 and no recovery. Variants are
interleaved by seed and their order rotates. Timed games remain sequential;
only the48 fixed-work development decisions use4 disjoint CPU lanes.

A complete15/24, zero forfeits on either side and a clean clock/provenance audit
is required to advance. At most one candidate is selected by points, then
fallback count, then fixed plan order. It receives100 fresh confirmation games,
requiring60points and a paired95% bootstrap lower bound strictly above50%, with
no forfeits or clock anomalies. Failed variants are not rerolled. Confirmation
success still requires later replication and other opponents before promotion.
Maximum workload is196 scored games including all safety games.

Fresh reached-state private histories are preserved for future root-value data;
no larger model is fit on the inadequate old table. The separate data design is
`docs/fog-evaluator-data-next-2026-10-25.md`. Train/validation/audit pair families
are fixed in the protocol, but a learned candidate will need an additional
independent holdout. Both automations remain paused.

### Initial engineering and development results

The remote preflight passed all native/helper/integration checks and8 default-off
fixed-work parity decisions. Candidate executable SHA256:
`039fe5e9893a83c58829fa845c3fdd6f76fd4d5b5d9c10f908b8388d989efcfa`.
The locked protocol SHA256 is
`30806250912d02c26a5d5b001d5fe2b337c8c5630ddf7c7d8c26ad463d10f704`.

All48 fixed-work target decisions completed. Across the same12 selected-loss
case/seed combinations, immediate king exposures were8 for flags-off,6 for
coverage,8 for value-half and5 for the combination. Coverage was eligible in9
target decisions per repair arm; every eligible target represented its entire
current Pool after construction. In45101 White, coverage selected surviving Qh8
for all3 seeds. In45104 Black, value-half selected surviving f4 for all3.
The45106 Black queen-diagonal failure persisted in every arm;45110 Black's
hidden-rook failure persisted except for one combined-arm seed selecting Kh7.

These are mechanism diagnostics on selected development positions, with flags
active throughout the replayed prefix. They do not isolate a target-only effect,
measure win rate, or qualify a candidate for advancement. Fresh screens must
finish under the unchanged protocol. The first safety pair completed with no
forfeits or clock discrepancies; its0/2 score is not a strength test at5+.05.
Evidence lives under `results/sketch5-coverage-value-2026-10-25/`, particularly
`preflight/summary.json`, `diagnostic-summary.json`, `locked-artifacts.json`,
`progress.json` and `matches/*/audit.json`.

## Continuing loop authorized2026-10-25

The user requested updates every15minutes and continuous research: inspect
results and replays, record lessons, suggest new experiments, and run the next
already-authorized bounded hypothesis. Existing heartbeat
`improve-fog-of-war-bot` is ACTIVE at15-minute intervals in this chat; no duplicate
was created. The separate public-scouting heartbeat remains PAUSED. Earlier
statements about both heartbeats being paused describe prior states.

The current cohort stays unchanged. Later experiments need protocols and fresh
seeds before testing, with the same screening/confirmation standards and
separate replication and opponent checks before proposing default changes.
Failures are preserved and analyzed. Successful candidates are versioned and
inform the next cycle; success does not automatically stop the follow-up.
All heavy compute remains on Sketch5, with the existing source/compute locks.
Local documentation updates made while the job runs are not uploaded over
its locked sources. An expired SSH session prevents verified updates or new
dispatches; report it and request reconnection without credential retries.

## Completed cohort: lessons and next mechanism test

The selected-loss diagnostics did not predict fresh strength: coverage and
combined arms reduced diagnostic king exposures but scored12/24 and11.5/24.
Uniformly shrinking nonterminal values scored9/24. None is advanced or retuned.

Candidate fallback decisions were221/879(coverage),136/885(value-half) and150/938
(combined). Every game entering fallback stayed there. Across72 candidate games,
22 first fallbacks followed a reduced-pool observation retry deadline, producing
374 of507 fallback decisions;20 of those22 games lost. The unchanged opponents
also had14 deadline-triggered tails (252 fallback decisions,13 losses). This is
an outcome association, not evidence that fixing retries will win those games.
Eleven additional candidate tails followed empty approximate beliefs, which
more retry time cannot necessarily repair.

At the22 deadline onsets the candidates still had183.13–195.54seconds on their
clocks, and4.16–5.96seconds remained in their original per-turn allowance.
The source reduces the Pool and gives the existing retry at most50ms, then
permanently marks it depleted on a second deadline. `fb_observe` commits its
states and protocol phase only on successful enumeration, so a longer retry
can use exactly the same reduced input without adding resampling or checkpoints.

Concrete replay checks:

- Coverage61001White lost after16 fallback moves. After unseen b2-b1=Q, its
  h1-g1 stayed on the queen's first-rank line. The queen was absent from White's
  private observation. This terminal move demonstrates fallback's limited
  information; it does not establish the best alternative or an earlier cause.
- Coverage61002White won despite31 fallback moves, ending when the opponent's
  f8-e8 stepped onto White's rook file. Permanent fallback is not invariably a
  loss, which is why strength validation is still necessary.
- Value-half61001White lost without any fallback or belief reduction: h4-g4
  exposed its king to a pawn on f5 that was hidden before the move. Its84403-board
  belief and solved256-world root show that avoiding depletion alone cannot
  address all hidden-threat failures.

Evidence: `results/sketch5-coverage-value-2026-10-25/postscreen-analysis.json`,
`screen-summary.json`, `selection.json`, and the corresponding `matches` replays.

The next single hypothesis is `--reserve-aware-belief-retry` on the original
Linux incumbent. After the unchanged reduction, give the same single retry
500ms only if at least1.5seconds remain to the original `turn_end`; otherwise
retain the exact50ms calculation. Clamp to the existing hard deadline. The
nominal remaining1second covers construction, clipped search and settling;
native4096-state deadline-check granularity still requires real clock audits.
No change to initial enumeration, retention, RNG, checkpoints, root search,
Stockfish or outer-search ceiling is included.

`benchmarks/plans/sketch5-belief-retry-2026-10-26.json` freezes all36 candidate
and incumbent deadline histories before new diagnostics. Sequential tracker
reconstruction uses only private observations, own recorded moves and clocks.
These are reconstructed sampled pools, not asserted copies of the historical
live pools. At the first reproduced legacy retry deadline, compare50ms/500ms
on identical input states/phase three times in alternating order, then require
successful outputs to equal an independent5second enumeration. Failed calls
must preserve input states/phase exactly. The gate requires at least12 histories
with all3 short retries timing out, with at least75% rescued in all3 long trials,
clean enumeration/transaction checks and long-call elapsed time at most750ms.
No fixtures are replaced if reproduction is insufficient.

This dispatch contains only the36-history diagnostic, capped at75minutes with
120seconds per fixture. Candidate integration, default-off parity and8 safety
games are required before the reserved24-game screen (fresh63101–63112 pairs).
The future screen and conditional100-game confirmation keep existing gates;
no scored games are launched by this mechanism job.

`sketch5-belief-retry-v1` launched01:27:38Z on2026-10-26 (worker2344145).
It re-audited all96 completed games, verified frozen/previous-cohort artifacts,
passed4 gate regression tests and compiled/passed the retry-budget boundary and
disabled-policy checks. At01:28:22Z,4/36 histories had finished; none of these4
reproduced a retry deadline. The full declared set will finish before deciding
whether the mechanism is reproducible enough for games. Do not interpret a
non-reproduction as a rescue or replace it with a more favorable fixture.

### Retry reconstruction completed; exact capture study preregistered

The36-history diagnostic completed at01:31:47Z on2026-10-26. Nineteen histories
produced a matched comparison;17 did not reproduce a retry deadline. Only8
histories timed out in all3 short trials, below the required12. All8 were rescued
in all3 long trials. All57 long trials completed with exact oracle agreement;
median elapsed63ms, maximum129ms. All transaction, timing and source audits
passed. This is encouraging mechanism evidence but a failed predeclared gate;
no candidate games are launched. Only10 of19 comparison decision indices matched
the historical failure, confirming that reconstructed sampled Pools cannot be
treated as exact copies of the live state.

The next bounded study improves measurement, preserving that failed result:
`benchmarks/plans/sketch5-belief-capture-2026-10-26.json`. It runs exactly40 planned
fresh incumbent-vs-incumbent diagnostic games, seeds64001–64020 in both colors,
180+2 with the original1second search and unchanged policy. An isolated opt-in
instrumented binary records the first actual reduced-Pool retry deadline per
player. Copying happens after the existing failure; serialization happens after
move selection and before move output, so its time is charged. Capture overhead
must stay below100ms. No background writer, extra live retry, opponent-overlapping
compute, or referee truth is used.

The snapshot preserves the ordered raw state vector, protocol phase and private
observation. Every captured input is compared at50/500ms three times in alternating
order, plus an independent5second enumeration. The same minimum12 reproducible
histories,75% all-three-trial rescues, exact-output and750ms timing checks apply;
eligibility also requires1.5seconds of original turn allowance remaining. All
40 games and all captures must complete, with clean provenance, zero forfeits
and clean clock audits. There is a120minute game collection cap and15minute
comparison cap; reaching either cap means incomplete/no pass, never extra seeds.
No outcome-based filtering or candidate strength claim is allowed. Even a positive
result needs separate candidate integration and fresh safety/strength validation.

SSH briefly expired after the completed diagnostic. The user reconnected; the
client was updated to the authenticated socket resolved by the existing config,
without credential retries. All prior jobs were verified complete and idle at
01:39:53Z. New instrumentation is prepared locally; builds/tests remain on Sketch5.

After read-only review, the capture job `sketch5-belief-capture-v1` was dispatched
on Sketch5 (worker2545766), with preflight required before games. Review caught
and fixed a duplicate-header include issue before dispatch; no local compilation
or tests were run. Status/results are under
`results/sketch5-belief-capture-2026-10-26/`. All preceding jobs were complete;
the source/compute locks and the original incumbent remain preserved.

At01:47:56Z the remote preflight had passed:4 gate tests, native tests, snapshot
state/order/phase/file tests, and8 fixed-work default-off parity decisions with
no non-timing differences. The first pair64001 was running,0 completed games in
the pair-level progress summary. Instrumented binary SHA256:
`e7ee2687c611a4a168437faf84dd4822614a84b53e93aa4798a76cfa82a58725`.
No candidate strength games or default changes are part of this dispatch.

### First live capture audited

At01:50:59Z,2/40 diagnostic games were complete and pair64002 was running.
The completed pair had zero forfeits or clock anomalies. One actual failure
snapshot was saved, and fetched snapshot/metadata/replay/metrics hashes matched
the capture inventory. Logging took6.28ms, below the100ms instrumentation limit.

In64001Black, the unchanged bot hit capacity and then its50ms retry deadline
on its13th decision. It still had184.09seconds on the game clock and5.67seconds
left in its original turn allowance. Its saved reduced Pool contains4096
positions. It used fallback for all21 remaining decisions and eventually lost.
At ply65, White's queen on g3 attacked Black's king on g8 along the open file;
g3 was hidden in Black's private view. Black played e6-e5 and left its king
capturable. This is a concrete live example of the failure path, not proof that
the proposed retry change would have saved the game. Longer retries on the exact
saved states are intentionally deferred until all40 games finish.

Evidence: `results/sketch5-belief-capture-2026-10-26/review-first-pair.json`,
`capture-inventory.json` and `matches/64001/game/64001-black.json`.
The first pair took176seconds; extrapolation suggests roughly an hour of
collection remaining, with substantial uncertainty from just one pair. There
are no new candidate strength scores; the prior12/24,9/24,11.5/24 screens remain
failed and frozen.

At02:05:58Z,12/40 diagnostic games had finished and pair64007 was running.
Nine exact live failure snapshots were audited, all with4.25–5.85seconds left
in the original turn allowance and183.30–192.56seconds on the game clock.
Capture overhead was5.47–10.04ms. All fetched snapshot, metadata, replay and
metrics hashes matched; completed pairs had zero forfeits or clock anomalies.
The50/500ms comparison has not begun: nine captures do not mean nine histories
have passed the reproducibility/rescue gate.

The captured players have descriptively won2 and lost7 games; these are correlated
trajectories, sometimes from both sides of one game, not a strength estimate.
In64003White, Black won despite19 final fallback decisions. Black's a2-a1=Q
created a first-rank threat against White's king on f1, while a1 remained hidden
in White's private observation. White was also depleted and played e2-d4,
leaving its king capturable. This limits any claim that a retry deadline alone
determines the outcome. Evidence is in `review-12-games.json` under the capture
study and `matches/64003/game/64003-white.json`.

Completed pairs average153seconds, projecting about36minutes more collection
from the12-game boundary, plus the bounded snapshot comparisons. Continue the
registered40 games unchanged; no additional candidate screen has started.

### Code review requested by the user

Read-only inspection confirms that retry timeout and actual empty support share
the persistent `depleted` state. The failed native update preserves its old Pool;
the controller subsequently skips pending own moves and private views, and clears
the observation queue. Thus merely clearing the flag later would use a stale
timeline. The `positions=0` metric also means disabled, not necessarily an empty
stored vector. The existing timeout test establishes transactional rollback and
explicit retry, but does not require controller recovery with ample time left.

A separate short-clock defect occurs after a search has selected its move:
`search.hpp:442` traverses the tree to compute `previous_value` using the same
deadline. If that deadline has expired, it throws and the controller discards
the selected move for visible-board fallback. This event appears in115 of766
unchanged-incumbent safety decisions, and0 of2700 normal-clock incumbent screen
decisions. It is therefore concrete evidence of a short-clock quality failure,
not an explanation for every normal-clock loss. A future fix should preserve a
valid policy from completed work and reserve finalization time; next-turn reuse
bookkeeping must not invalidate the current legal choice. If bookkeeping cannot
finish, reuse must be reset safely rather than retaining a partial value.

There is also a distinct approximation risk: failed observation enumeration
discards its partial valid successors, then reduction samples the old prior.
The retained sample can miss all predecessors compatible with a rare observation.
Longer retry time cannot recover support that was already discarded. This needs
a separate observation-aware retention study, not an unmeasured addition to the
current retry hypothesis.

Source hashes, exact evidence and proposed regression coverage are recorded in
`results/sketch5-belief-capture-2026-10-26/code-review.json`. No sources, binaries,
flags, running jobs or defaults changed during this review. Finish the registered
capture study before candidate integration; validate fixes independently on
Sketch5 with fresh protocols and seeds.

The evaluator review also identified a source-derived crash hypothesis needing
remote reproduction: a FoW-legal castling move omitted by orthodox Stockfish can
lead to orthodox checkmate, where the child has no PV. `runtime.hpp:248` throws
on the empty result and the protocol exits, even though FoW allows play to
continue until king capture. A concrete proposed FEN and move are saved in the
code-review report. This was not observed in the cohort; it is not counted as a
reproduced runtime failure or a cause of those losses. Validate the fixture only
after the running job releases the locks.

### User-authorized reliability repair and fresh rerun

The user requested fixing the reviewed defects and rerunning the experiment.
The new protocol is `benchmarks/plans/sketch5-reliability-2026-10-26.json`.
This is a separately identified reliability bundle, not an unannounced change
to the ongoing capture study or to its500ms-only hypothesis. Local source
preparation is under `benchmarks/reliability_fixes/`; all execution remains on
Sketch5 after the live capture job releases its source and compute locks.

The candidate retains a FIFO of uncommitted private observations and own moves.
A timed operation pops only after successful commit. Deadlines preserve the
front and remaining operations for the next turn, whereas genuinely empty
support remains invalid. Search requires a current, nonempty belief. Both
observation frames are preserved, fallback/history are updated once, own-move
catch-up is transactional and timed, and an observation is reduced at most once
across retries. The initial35% allocation and reserve-aware50/500ms policy remain
bounded; checkpoint recovery/opponent modeling combinations are rejected.

The same opt-in bundle preserves a legal root policy from fully completed search
work if later iteration/final-value bookkeeping expires, invalidating reuse and
resetting next turn. It also handles explicitly reported orthodox terminal
scores with no PV for FoW-only castling children as leaf approximations. The
native FoW terminal rules are unchanged. Real-engine reproduction of the old
castling failure and deterministic interrupted-controller regressions are
required before games. Default-off fixed-work parity remains required.

The fresh schedule is8 short-clock safety games (65001–65004, both colors),
24 normal180+2 screen games (65101–65112), then100 conditional confirmation
games (65201–65250). All use frozen Linux Adaptive as opponent,1second search,
256 worlds and the established15/24 then60/100 plus paired-interval gates.
The complete exact-capture mechanism gate must pass before strength games.
Every failure is retained and stops review; no automatic default promotion.
Results will evaluate the bundle, not attribute gains to individual repairs.


## October26: capture gate failed; separate repair-only follow-up

The complete40-game capture study produced19 exact snapshots, all with clean
clocks/provenance and no forfeits. Only5 had all three50ms retries fail; all5
were rescued by500ms. This misses the preregistered minimum12 and remains a
negative feasibility result. V1 repair code preflight passed (including actual
Stockfish castling-crash reproduction, FIFO recovery, saved-policy deadlines,
construction cleanup and8default-off fixed-work parity decisions). No V1
strength games were launched.

The user's requested bug-fix rerun is now a distinct repair-only hypothesis:
`sketch5-reliability-repairs-2026-10-26.json`. It removes the unsupported500ms
extension and retains the incumbent50ms retry ceiling. The FIFO and completed
policy fixes address deterministic state-loss bugs independently of whether
50ms failure is repeatable. It needs its own preflight and8safety games, then
24fresh screen games (65401–65412both colors) and conditional100confirmation
(65501–65550). No game outcomes have been observed for these seeds. All old
artifacts, code, failed gates and source hashes remain preserved; no default
change or attribution to individual repairs.

Budget clarification: the50ms cap applies to the same-turn retry after
reduction. A queued failed observation resumes with the next turn's ordinary
35% belief allocation, potentially seconds; preserving this opportunity is
part of the repair hypothesis. Total lifetime compute per observation is not
held equal to the permanently depleted incumbent.

Repair-only remote preflight passed: native/FIFO/search/evaluator regressions,
5study audit tests and8default-off parity decisions. Frozen candidate SHA256
`d1c6d6f66a1d49383310b36ab5ee05698766c36ec1cd941ffe030415b07682ac`. Fresh game job
`sketch5-reliability-repairs-games-v2` launched at2026-10-26T03:32:04.816497+00:00;
8safety first, then24screen and conditional100confirmation. No strength result
yet and no default change.

Repair-only safety completed8/8:5points(5W/3L),zero forfeits either side,
clean clock/policy/provenance checks.20of157decisions retained a completed
search policy across a deadline. No belief deferrals or resumptions occurred
in this short-clock sample; the FIFO recovery effect is untested in these games.
Two losses had genuinely incompatible retained belief support, producing all19
fallback decisions; earlier sampling is plausible but not proven as the cause.
Private-view cases65301White and65304White are recorded in
`results/sketch5-reliability-repairs-2026-10-26/safety-review.json`.
The unchanged normal-clock24-game screen has begun; safety wins are not strength
evidence and no candidate parameters changed.

Repair-only screen interim8/24:3points(3W/5L),zero forfeits/clock errors.
One deferred update recovered on the next turn in74ms(425current states), but
that game later lost after genuine support depletion.23of24fallback decisions
in these8games came from incompatible retained support; one was the temporary
deferral. No normal-clock final-policy rescues yet. A no-fallback loss and
no-fallback promotion win are inspected from private observations in
`results/sketch5-reliability-repairs-2026-10-26/screen-review-8-games.json`.
All24games continue unchanged; partial score is not a selection decision.


## October26: full repair screen failed; bounded full-history recovery patch

The repair-onlyV2screen finished24/24:7.5points(7W/1D/16L), zero forfeits
on either side, clean clocks/provenance,80fallback decisions/1106decisions.
No confirmation or promotion. All32safety+screen replays remain preserved.

The user changed the research heartbeat to30minutes and explicitly requested
concrete patches for remaining support loss. The next isolated candidate keeps
a complete private-operation journal after invalidation, saves earliest/latest
full pre-reduction Pools with committed cursors, and replays all predecessors
through private observations before accepting recovery. Unlike the older opt-in
recovery, it never samples4096prior worlds before checking evidence. No new
streaming sampler is bundled into this first test. Exact replay aborts on
capacity/deadline; only completed-empty can reject a checkpoint permanently.
Full recovery must reach the latest journal endpoint and current phase/view.
Copying gets50ms perturn; replay gets at most1second/20%turnbudget within clock.

Protocol: benchmarks/plans/sketch5-support-recovery-2026-10-26.json. Remote
regressions/default-off parity precede up to8preregistered authentic private
history diagnostics. Mocksearch replay changes the timed controller context,
so those are mechanism tests, not exact original-Pool reproduction or strength.
At least one natural depletion must recover with clean invariants before the
new8safety/24screen/conditional100confirmation schedule is eligible. No defaults
change; prior failed extension and strength gates stay failed.

Full-checkpoint recovery remote preflight passed: native, recovery-transaction,
search-policy/castling regressions and8default-off parity decisions. Candidate
SHA256 aaa52169336d7d01a50fd059b5cd1ef3b78262ee0af0d4cf8a296cba18cf4ef1.
The preregistered8private-history diagnostic FAILED:3histories depleted,
0recovered,17total attempts; the other5did not deplete in the altered nominal180
clock/mocksearch context. Attempts ended on deadline, max reported replay1.078s
within1.25s elapsed tolerance. No integrity failures, strength games or defaults
changed. Do not claim this reproduces original timed Pools or improves strength.

Next bounded hypothesis: preserve unfinished exact replay work across turn
deadlines, including progress inside a single large observation enumeration.
Preserving only completed operations would repeat the same expensive front
operation. Maintain an isolated trial/cursor and bounded successor set, commit
only a fully current private-history endpoint, and report capacity exhaustion.
This needs its own protocol and fresh held-out histories. The eight failed
traces are now development evidence; never reroll them as independent validation.


## October26: user-requested incremental recovery implementation and launch

The new candidate derives from the frozen full-checkpoint candidate and adds
an opt-in `--incremental-recovery` state machine. It retains cloning, operation,
input/child enumeration, successor materialization and current-view validation
progress across deadlines. The journal continues growing; its latest endpoint
must be reached before live belief/FIFO commit. A deadline yields; completed
empty/capacity abandons that checkpoint. Eight recovery calls per depletion
episode bound cumulative effort; no prior or successor sampling is introduced.

Protocol: `benchmarks/plans/sketch5-incremental-recovery-2026-10-26.json`.
Four unused private histories (65408Black,65409Black,65411White,65412White)
are each compared once under restart and incremental modes with matching
replay seeds, nominal clocks and alternating run order. These are diagnostic
comparisons, not reproductions of captured timed Pools or strength tests. Gate:
at least one recovery after an actual cross-call resume, more recovered cases
than restart, all state/deadline checks clean. Failure launches no games.

One detached `--stage all` job will run preflight (including16compatibility
decisions across default and inherited modes), then the diagnostic, then only
if eligible8short-clock safety games,24normal180+2screen and conditional100
fresh confirmation games. Seeds67901/68001/68101respectively. Existing selection
thresholds and replication requirements remain unchanged; defaults stay off.

Launched `sketch5-incremental-recovery-v1` on Sketch5 (PID1113071), with
source/compute locks and unchanged lane0 resource limits. The final review
added deadline-bounded cleanup of retired successor sets and audited integrity
failures. Cleanup-only calls after eight replay calls cannot resume or restart
replay. Remote preflight is the first stage; no strength result yet.

Remote preflight passed at05:27:01Z: native, incremental recovery, full replay,
search/evaluator and audit/gate tests; sixteen compatibility decisions had
zero mismatches across default-off and parent-mode checks. Frozen candidate
SHA256 `3f9ecc6198d7b1803ed9b58106699f8e87776d9715ee3e11cb9ae0196156d891`.
Four held-out paired diagnostics are now running. No strength result yet.

Incremental recovery completed its four-history diagnostic and PASSED the
predeclared mechanism gate: one history recovered after genuine cross-call
resumption versus zero with restart; all four paired cases passed integrity and
elapsed checks. Max incremental recovery call1.000070s. Recovery took eight
calls and seven fallback decisions in65408Black; the other three histories hit
the configured successor capacity. This validates a narrow recovery mechanism,
not strength. The same worker automatically started safety: fetched snapshot
shows2/8games,1point(1W/1L),zero forfeits/clock anomalies,8fallbacks/67decisions.
Keep the frozen study unchanged; capacity handling is a possible later
hypothesis. See results/sketch5-incremental-recovery-2026-10-26/analysis.json.

06:00Z partial incremental screen:18/24games,9points(8W/2D/8L),
no forfeits or clock anomalies. Safety finished7/8points with no forfeits.
Normal-clock recovery has0successes so far; see screen-analysis-0600.json
for capacity/no-checkpoint counts and private-perspective examples. In68005Black,
private evidence identified a rook moving from visible d1 onto the newly
captured bishop square d8, but the fallback ignored the hidden rook threat
and chose b3d4. This suggests a future isolated capture-history fallback guard;
it is a draft, not an adjustment or extra batch. Finish the current screen
unchanged and assess its complete result before selecting a next hypothesis.

Incremental screen COMPLETE:13/24points(12W/2D/10L),zero forfeits/clock
errors,88fallbacks/1051decisions,zero normal-clockrecoveries. No confirmation.
See complete-analysis.json. Review clarified68005Black may have no safe reply;
its inferredRd8 is evidence for a location rule, not a claimed tactical rescue.

Next isolated protocol: benchmarks/plans/sketch5-capture-history-2026-10-26.json.
Frozen Linux incumbent plus default-off --capture-history: one-opponent-turn
private capture inference for a hidden rook/queen, only in fallback king-danger
scoring. Preserve visible legal actions and existing search. Clear next move/view.
Preflight tests plus21private streams(20heldout,1development) require correct
location facts and preserved legality; separate synthetic fixture checks a real
escape. Fresh68301/68401/68501safety/screen/confirmation seeds. No compute yet.


Capture-history launch update (2026-10-26T17:44:04.110058+00:00): job sketch5-capture-history-v1 is running on Sketch5 under source/compute locks. Remote native and guard tests passed, as did all 8 default-off parity decisions. All 21 private streams completed: the 20 held-out histories yielded one correct inference, zero false inferences, zero legal-action differences, and zero missed available escapes. The held-out move did not change; this is mechanism evidence only. Safety games and then the normal-clock screen are owned by the same gated runner. See results/sketch5-capture-history-2026-10-26/launch-review.json.

Correction to the earlier static uncertainty about 68005Black: private ply51 has an empty h7, with its pawn on h6. The historical probe chooses Kh7, escaping the inferred Rd8 ray. This supports a tactical decision correction but does not establish a saved game or winning continuation. The preregistered development gate remained location-only.

Capture-history safety completed (2026-10-26T17:46:09.920394+00:00): 8 games, 3.5 points (3W/1D/4L), zero forfeits on either side, zero clock anomalies, all scope checks clean. The guard inferred/applied/changed zero decisions among 304 candidate decisions (125 fallback decisions), so these short-clock outcomes do not establish a benefit. The same worker entered the 24-game 180+2 screen unchanged; first pair 68401 is in progress. See results/sketch5-capture-history-2026-10-26/safety-review.json.

## Anytime search protection completed October27

The user requested a search that can return completed work when its deadline
arrives. The isolated `--anytime-search` candidate extends the checked auxiliary
recovery bot. It keeps a small owned policy for the current private history:
an aggregate leaf-value policy after each complete root expansion, then the
latest fully completed CFR policy. It publishes nothing from a partial root or
iteration. Checkpoints do not consume random numbers. Returning a saved policy
does not require traversing the interrupted tree; that tree is marked unsafe
and cleaned at the next funded decision. Optional reuse bookkeeping cannot
erase the chosen move. Non-deadline errors still propagate.

The root bootstrap averages values across completed compatible roots using
their existing weights. It is provisional, not a completed CFR solution or the
selection of whichever hidden board is most favorable. The patch leaves the
existing time allocation, root-target controller, evaluator and belief tracker
unchanged. It cannot rescue a decision before any usable policy exists or when
both belief trackers lack support.

Job `sketch5-anytime-search-v1` completed at18:38:09Z with exit0 under the source
and compute locks. Native and auxiliary regressions, forced construction/CFR/
finalization interruption tests, next-turn continuation, error propagation,
eight default-off parity decisions, eight enabled uninterrupted parity
decisions, and32clockprobes passed. Frozen manifest checks were repeated before
and after every safety game;301fetched files also matched locally.

Eight fresh5+.05safety games scored5points(5W/3L), with zero forfeits or clock
anomalies.24deadlines retained full solver policies:9during solving,3during
settling and12during reuse bookkeeping.23were followed by another turn, and
all23cleaned the unsafe tree and resumed search. The maximum deferred cleanup
was0.611ms. Example:81201Black's seventh decision retained61roots and2555whole
iterations, returnedNg8-f6, then cleaned the tree in0.284ms at the next decision.
The other24fallback decisions all had zero main boards and an invalid auxiliary
model. Natural games did not exercise the provisional root policy; its evidence
comes from the forced-interruption tests.

This establishes deadline protection and short-clock safety, not normal-clock
strength. Source: results/sketch5-anytime-search-2026-10-27/completion-review.json.
Keep the candidate frozen and default-off. The prepared100-game evaluation of
the earlier auxiliary-recovery binary remains on hold and was never launched.
Both automations stay paused.
