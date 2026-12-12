# Persistent evaluator lifecycle — November 1, 2026

## Evidence and hypothesis

V4 passed its commit-check diagnostics, but stopped after seven of eight safety
games at 0.5 points (zero forfeits, two internal deadline failures). Of its 75
emergency decisions, 58 reported Stockfish response deadlines. All outcomes are
preserved; no normal-clock strength games ran.

A separate frozen-V4 trace replayed 85 private decisions with fresh diagnostic
seeds. At 1161101 Black ply 33, an ordinary search deadline killed a warm
Stockfish process during a sub-millisecond request. At ply 35 its replacement
used the remaining allowance waiting for the UCI startup response. Construction
failed before installing the new handle, so the next turn tried again. The
large original late-game overruns did not reproduce; their cause remains open.

V5 changes only evaluator cancellation. It sends `stop` without blocking,
retains the pending response, and drains through `bestmove` before any later
options, position or search command. Partial scores are discarded. A deferred
drain retains state across turns; a genuinely stalled drain has a 50 ms cap and
still kills the process. This follows the official
[Stockfish UCI stop protocol](https://official-stockfish.github.io/docs/stockfish-wiki/UCI-Protocol-and-Stockfish-Commands.html#stop).
A stop request has a brief acknowledgement tail; this is not pondering.

Belief scheduling/caps, 32 search roots, depth-one production evaluation,
completed-policy checkpoints, commit guards and the whole-turn budget are
unchanged. The candidate remains opt-in. Its prior two late overruns are not
claimed fixed by this patch.

## Preregistered tests

The frozen V4 comparator and candidate replay the same seven private histories
with fresh diagnostic seeds. Three previously traced streams are development;
the four other completed V4 safety streams are validation. No full boards enter
decisions, and recorded moves/clocks are diagnostic inputs, not new game scores.

Fake UCI engines test cancellation, deferred drain, stale-score rejection and
hard timeout of an ignored stop. Eight real Stockfish stress cycles use depth 30
only to force cancellation, then depth one on the same process. At least four
must cancel and resume without restarting. Existing exact-support, fixed-work
parity, default-off, 32 startup and atomic guard regressions remain required.

The sequence comparison must reproduce at least one baseline evaluator emergency,
reduce those emergencies by at least half, and not increase total validation
emergencies. Timing requires p99 overrun at most 25 ms and maximum at most 100 ms;
memory and provenance checks remain unchanged. Diagnostics are not strength evidence.

If all gates pass: eight fresh safety games, then a 24-game balanced-color
180+2 screen against frozen Linux Adaptive. Advancement requires at least 15
points and clean clocks/provenance with zero forfeits. Conditional 100-game
confirmation requires at least 60 points and paired 95% interval lower bound
above 50%. Independent replication and other opponents are still required.

Protocol: `benchmarks/plans/sketch5-misty-uci-2026-11-01-v5.json`.
Runner: `benchmarks/run_misty_uci_study.py`.
Output: `results/sketch5-misty-uci-2026-11-01-v5`.
Diagnostic seed 1180101; safety pairs 1181101–1181104; screen 1181201–1181212;
confirmation 1181301–1181350. No old game seeds are rerolled.

Status: dispatched as `sketch5-misty-uci-v5` (PID 1742834). Remote build and
preregistered diagnostics precede any games. Both
automations remain paused. Frozen artifacts and the default bot are unchanged.

## Remote mechanism result

All 14 check groups passed. Across 201 matched private-history decisions,
evaluator-deadline emergencies fell from 15 to zero; total validation emergencies
fell from 33 to 18. All eight real stop/drain cycles reused the evaluator. The
maximum measured diagnostic overrun was 0.127 ms, with all 32 startup trials
passing. These are reliability diagnostics, not strength evidence.

The first four of eight fresh safety games scored 0/4, with zero emergencies,
forfeits, memory violations or clock anomalies. There were 89 incomplete guards
in 165 decisions. The normal-clock screen has not started at this snapshot.
No source or parameter is changed during the batch.

## First private-perspective loss review (safety only)

At decision ply 91 of 1181101 Black, the searched move was Kf8-g8. Current
support contained 215 boards and enumeration was complete without recorded
pruning. None of the 32 searched roots matched the actual placement; no root
placed the hidden white queen on its actual g3 square. Black's private view
did not show that queen. Both commit guards cancelled, retaining the searched
move. In the referee-only post-decision audit, the g3 queen attacks g8 along an
open file, and the game ended as king capturable.

This is neither an evaluator restart nor belief exhaustion. It motivates
examining terminal-threat coverage and the cost of defensive checks. It does
not establish that a different guard would choose a safe move or win. Exact
board counts, private observation, roots and guard records are saved in
`first-safety-loss-review.json`. No game truth enters candidate decisions.

Latest partial snapshot: six safety games, 1 point (1W/5L), zero emergency
decisions, forfeits, memory or clock violations. 135 of 233 decisions had an
incomplete guard; all 233 retained completed search policies. Safety scores
are not normal-clock strength estimates.

## Terminal safety result

The batch stopped after seven of eight safety games at 1 point (1W/6L), zero
forfeits. In 1181104 Black, ply 21 took 5.328 seconds against a 0.749-second
allowance. Belief work used 0.225 seconds; the first defensive guard immediately
cancelled on entry. Stockfish remained alive, with zero hard kills/restarts.
The eight subsequent emergencies had no current belief support despite pending
work. Total emergencies were nine; none were evaluator response failures.

No normal-clock screen or confirmation launched. The successful UCI diagnostics
remain valid within their scope; they did not prevent the separate late decision.
A new frozen-V5 diagnostic registers three private histories, broader native and
Python phase timers, and stack dumps when a turn exceeds its allowance by 100 ms.
It uses fresh diagnostic seeds 1190101–1190103, never revises old game outcomes,
and launches no strength games. See `completion-review.json` and protocol
`benchmarks/plans/sketch5-misty-latency-2026-11-01-v2.json`.

## Frozen-source timing diagnostic result

All 107 private decisions across the three registered traces completed without
an emergency or budget overrun. The largest measured native call was 2.05 ms
(`set_kluss_keep_from`); the largest expansion/evaluation boundary was 19.8 ms.
The original 5.33-second delay did not reproduce. Fresh roots and instrumentation
change work, so this does not invalidate the original failure or identify its
cause. No trace is rerolled and no candidate is promoted.

The next diagnostic question is whether a future live overrun spends its time
executing code or waiting to run. A separately preregistered instrumented live
diagnostic should capture process CPU time alongside wall time, phase calls and
late stacks. That study has not been implemented or dispatched at this snapshot.
Both completed jobs are terminal; the broader research goal remains active.

## Live latency diagnostic preregistered

Protocol `benchmarks/plans/sketch5-misty-live-latency-2026-11-01-v1.json`
adds read-only CPU/wall timers, scheduler counters, page-fault/context-switch
counters and late stacks around frozen V5. Two 32-root fixed-work parity cases
and known CPU/wait counter checks precede at most eight fresh 30+0.5 diagnostic
games (pairs 1201101–1201104). It stops after the first game with a measured
internal overrun, or after all eight without a reproduction. Other integrity or
forfeit failures also stop. These outcomes cannot advance a candidate; tracing
changes timed work. Candidate code, clocks and policy are unchanged.

## Live diagnostic outcome

All eight games completed: five wins, three losses, 214 decisions, no emergencies,
overruns or forfeits. These are instrumented, short-clock diagnostic outcomes;
they do not replace the failed safety result or qualify V5 for a strength screen.
Both fixed-work parity cases and CPU-versus-wait instrumentation checks passed.
The original 5.33-second delay remains unexplained. No extra games are added to
this protocol.

Median measured decision wall time was 0.706 seconds and median process CPU time
was 0.539 seconds. Maximum measured main-thread runqueue wait was 0.281 seconds.
The slowest native boundary took 16.0 ms wall time but only 44 microseconds of
process CPU time. Some scheduling delay is visible; these observations do not
explain the original multi-second event. No late stack dump fired. The latest
completion review is `results/sketch5-misty-live-latency-2026-11-01-v1/completion-review.json`.

Defensive checks were incomplete on 131 of 214 decisions. The two full guards
each sample up to 1000 worlds and perform recursive static exchange checks.
The first can consume the remaining commit allowance before the second begins.
This motivates a separate saved-position audit: identify whether immediate king
danger was present in the bot's own roots and whether a privately legal alternative
reduced it. Include all three live losses, the first winner of each color, and the
previously reviewed V5 first loss; inspect the last six decisions of each.
Referee truth is inspected only afterward. The audit does not run new games,
alter any past decision, or claim that a one-ply escape would win the game.
