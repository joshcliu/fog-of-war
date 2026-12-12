# Material guard work scheduling — November 4, 2026

## Status and scope

An independent, default-off Idle Budget descendant now defers static-exchange
evaluation (SEE) during the material guard's preliminary king-only ranking.
The guard still uses its frozen sample, thresholds, value bands, veto logic and
atomic cancellation wrapper. Search, belief storage, time allocation, the
catastrophe guard and the mandatory king scan are unchanged. This is an
implementation optimization, not a new risk policy.

The active Linux timing cohort is untouched. The separate full-length Mac screen
finished **11.5/24 (9W/5D/10L)**, with zero technical failures or forfeits. It failed
the 15-point advancement threshold; no Linux screen or promotion follows from
this result. The independently registered larger/deeper-search work remains a
separate hypothesis.

The [terminal review](../results/misty-lazy-material-terminal-review-2026-11-04-v1/review.json)
re-read all 24 games, both private decision streams, clock/guard contracts,
commands, source snapshots and native hashes under the compute lock. It also
reviewed the 13-process cancellation diagnostic, recording 2,240 input hashes
across both studies. The candidate made 1,225 decisions with zero emergencies.
All ten losses ended with searched moves and completed king scans, with no
zero-risk action in the recorded table. This is a statement about retained-world
estimates, not a proof of forced loss or of which earlier move could save a game.
The measured fixed-input computational savings remain valid, but this full-game
screen does not establish stronger play.

## Evidence motivating the change

The [first timing pair review](misty-time-allocation-2026-11-04.md) found a queen
recapture threat already represented in the sampled private belief, with the
optional material check expiring before completion. Source inspection then found
that `_risk(m)[0]` computed expensive exchange outcomes even when its caller
used only king risk. This is a potential source of wasted work; it does not prove
the expiry caused that loss or that a completed check would choose differently.

The new [callable](../benchmarks/misty_lazy_material/patch.py) requires frozen
engine SHA-256 `d1fc263384ea996d0290ae8ec610562439c0a6eb817a812bf60bdbe3d75068b7`.
It changes only that king-ranking call to request king-only work, with a separate
cache key. The subsequent material veto computes full risk when needed. If a
position needs full material analysis on every candidate, the separate pass can
cost more; it is not a universal speedup. No installed source or engine class is
modified. The [controller](../benchmarks/misty_lazy_material/policy.py) binds the
experimental callable to one opt-in engine instance. Without `--lazy-material`,
the [adapter](../benchmarks/misty_lazy_material/adapter.py) directly executes the
unchanged Idle Budget adapter.

## Fixed-input diagnostic

[V2 protocol](../benchmarks/plans/macos-misty-lazy-material-2026-11-04-v2.json)
and [gate](../results/macos-misty-lazy-material-2026-11-04-v2/gate.json).
Two inspected conservative decisions were development examples. Sixteen held-out
contexts were selected by fixed, spaced indices from both players of the first
moderate pair, without outcome or tactical filtering. Delivered private
observations, recorded roots and canonical action values were sealed before
execution. The tests supplied no referee positions to the guard.

These are **fixed recorded-root guard inputs**, generally at most 32 boards,
not the original up-to-1,000-world guard sample or an exact original invocation.
They cannot establish how the original game would have continued.

The two-process local run held the compute lock, used nice 10 and a 6 GiB RSS
watchdog, checked 946 pinned inputs and peaked at about 77 MiB RSS. It passed:

- All 18 completed parent/candidate decisions matched, with identical samples
  and RNG state. Calls were measured in parent/candidate/candidate/parent order.
- Across the 16 held-out contexts, SEE calls fell from **5,828 to 1,322**
  (77.3% fewer). Aggregate median guard duration was **32.1% of the parent**.
- At fixed 5/20/100 ms deadlines, the candidate completed **11 additional checks
  out of 48 held-out pairs**, with zero reverse cases in this run. Every result
  respected the registered elapsed limit. These are machine-specific diagnostics,
  with one parent-then-candidate deadline sweep per context, not replicated
  timing estimates. The completed-call durations above used ABBA order.
- All 16 injected cancellations retained the input move and restored RNG state;
  both king-only branch cases matched and made no SEE calls.

The two development cases did **not** improve: both completed methods retained
`Qe2xe8` at ply 68 and selected `Re1xe8` at ply 70. Their SEE counts were identical,
and the latter became slightly slower. This optimization is therefore not a
demonstrated fix for that queen/rook loss. Other contexts account for the savings.

Private input SHA-256:
`53348488d8c63d12e91fd6e070d6effb4794a92d5f9077e3e80d5cda30954421`.

V1 is preserved as a failed launch: the local sandbox denied priority/process-tree
inspection, and export never completed. No guard comparisons ran. V2 used the
normal authorized execution context while retaining its resource controls;
its 16 validation positions use distinct offset-one indices. No failed game
seeds or computed diagnostic outcomes were rerolled.

## Full-turn integration

[Protocol](../benchmarks/plans/macos-misty-lazy-material-integration-2026-11-04-v1.json)
and [gate](../results/macos-misty-lazy-material-integration-2026-11-04-v1/gate.json).
All **15 processes passed**, with 950 pinned inputs and peak RSS about 478 MiB:
one adapter-contract check, six fixed-work runs at two fresh seeds, and eight
full-turn runs on four previously used private development contexts.

Parent, flag-off and flag-on outputs matched exactly at eight search iterations:
root policy, values, move, RNG, belief snapshot, tree size and independent king
risk table. Default-off delegation and instance-only binding passed. All full
turns returned a privately legal move, a complete mandatory king table and a
current normalized search policy within the unchanged clock budget. No
Stockfish fallback, restart or hard kill occurred. All optional checks completed.

| Private context | Parent material check | New material check | Parent whole turn | New whole turn |
| --- | ---: | ---: | ---: | ---: |
| Black idle 009 | 61.3 ms | 15.8 ms | 349.6 ms | 304.1 ms |
| Black opening 008 | 9.9 ms | 2.9 ms | 211.8 ms | 201.5 ms |
| White idle 024 | 216.4 ms | 42.1 ms | 657.4 ms | 486.9 ms |
| White opening 041 | 0.1 ms | 0.1 ms | 1,851.5 ms | 1,851.5 ms |

All four moves matched. The first three also had identical complete recorded
search fingerprints. The fourth reached the same clock deadline and move but
completed different iteration counts (166,912 versus 167,872), with corresponding
RNG/value differences; that is not evidence of faster search. No search code
changed. These contexts were explicitly re-rooted from authentic retained private
pools inside the diagnostic; actual wire games must retain their full histories.

The result supports advancing to separately registered wire/runtime validation
when server ownership permits. It does not establish a stronger bot, solve belief
exhaustion, or authorize combining this patch with the active timing profiles.

## Eight genuine local wire games completed

[Safety protocol](../benchmarks/plans/macos-misty-lazy-material-wire-2026-11-04-v1.json),
[gate](../results/macos-misty-lazy-material-wire-2026-11-04-v1/gate.json) and
[completion review](../results/macos-misty-lazy-material-wire-2026-11-04-v1/completion-review.json).
All eight declared games completed and passed, covering **540 decisions** and
953 pinned source/input files. The local runner held the compute lock, used
nice 10 and a 6 GiB process-tree RSS watchdog; measured peak RSS was about
1.36 GiB. The eight processes took about 717 seconds in total. Both controllers
received only the ordinary wire observations and actual own moves. There was no
re-rooting, reset, injected exhaustion or altered clock formula.

The Mac launcher uses the existing telemetry shim for unavailable Linux
`/proc/self/statm`; its zero VM field is not a memory measurement. Actual process
tree RSS was monitored externally. This is separate Mac evidence, not validation
of Linux memory/startup behavior or part of any Linux strength score.

| Capped safety group | Games / decisions | Candidate score | Candidate / parent emergencies | Candidate material checks completed / expired |
| --- | ---: | ---: | ---: | ---: |
| 30+1, at most 80 plies | 4 / 302 | 2.5/4: one win, three draws | 0 / 5 | 147 / 3 |
| 180+2, at most 60 plies | 4 / 238 | 1.5/4: one loss, three draws | 8 / 0 | 109 / 1 |

Both players passed the startup, private-wire, current-endpoint, legality,
mandatory king-scan, atomic optional-guard and clock checks. There were no
forfeits, restarts, hard kills or source changes. Every candidate game reached
a 1,000-world independent guard sample and completed material checks, exercising
larger live beliefs than the initial recorded-root proxy. Six draws were capped;
the combined 4/8 score is descriptive safety evidence, not a strength estimate.

The candidate still had 42 short-clock turns with an incomplete catastrophe
check; three of those also had incomplete material checks. The parent had 48
catastrophe and 15 material expirations. Different histories prevent causal
completion-rate comparisons. Source inspection shows the catastrophe stage
still evaluates material risk on all action-value candidates before deciding
whether to redirect. This suggests a possible subsequent short-circuit when
the current move is already material-safe and below the king-risk floor, but
that is **not implemented or tested** and would need separate semantic/RNG and
deadline checks. No extra optimization was inserted mid-cohort.

### The normal-clock loss was retained-belief exhaustion

Candidate Black in `normal-2142201-black` lost at 58 plies after eight emergency
moves. At ply 21 the retained enumeration was already truncated. By ply 41 it
reported 1,934,996 cumulative pending-continuation drops, 110,682 pending inputs
and 16 current worlds, still unfinished. These drop counts are not counts of
distinct real boards or a direct measure of posterior error.

At ply 43, with 167.58 seconds remaining, enumeration finished with **zero pending
inputs and zero current worlds**, after 0.228 seconds. The truncation marker was
still set. Subsequent turns remained finished-empty, so ordinary Idle Budget
correctly found no unfinished task to continue. By the final ply 57 the bot had
181.35 seconds left and returned its emergency move in 0.00017 seconds. This is
different from a deadline stopping an unfinished enumeration. No amount of
additional work on that already-empty retained structure would restore the
discarded paths; a separate support-maintenance or reconstruction method is
required. It is not proof that the full game history had no compatible state.

[Replay](../results/macos-misty-lazy-material-wire-2026-11-04-v1/normal-2142201-black/replay.json)
and [candidate trace](../results/macos-misty-lazy-material-wire-2026-11-04-v1/normal-2142201-black/candidate.jsonl).
This account uses recorded private decision telemetry; no counterfactual win is
claimed. Faster material checks do not solve this failure.

The source currently caps both pending continuations and current outputs at
262,144, and the native constructor rejects larger capacities. A separately
bounded larger-capacity diagnostic at unchanged update/turn budgets and 32 search
roots could distinguish memory-driven support loss from limited processing
throughput. The completed run's memory peak motivates measuring this, but does
not establish that a larger setting fits or helps. A subsequent independent
[capacity diagnostic](misty-belief-capacity-2026-11-04.md) failed its usefulness
gate; its change was not combined with this candidate. The active Linux timing
cohort and the previously queued deeper-search preflight remain unchanged.

## Independent Mac full-length screen

On November 4, after the completed eight-game safety gate and its closing audit,
the unchanged lazy-material candidate entered a separate local 24-game screen
against frozen Misty Idle Budget. Protocol:
`benchmarks/plans/macos-misty-lazy-material-screen-2026-11-04-v1.json`;
runner: `benchmarks/misty_lazy_material/local_screen.py`;
output: `results/macos-misty-lazy-material-screen-2026-11-04-v1`.

This is a deliberately local research cohort under the current goal and local
compute authorization. It does not extend the old capped safety study, substitute
for Linux preflight, or alter the live Linux time-allocation experiment. Mac and
Linux scores remain separate. No capacity, own-event fusion, timing-profile or
deeper-search change is combined with this patch.

Twelve fresh paired seeds, 2173101–2173112, play both colors at 180+2, up to the
normal 1,000-ply referee cap. Color order alternates across pairs. Both bots use
the frozen Mac native library, Stockfish, 262,144-state belief, 32 search roots,
8,192-node tree and original five-second clock policy. The installed artifacts
and 957 source/input pins are frozen. Games are sequential under the local
compute lock, nice 10 and a six-GiB process-tree RSS watchdog; no GPU is used.
The Mac VM telemetry shim remains explicitly unavailable/zero, with real RSS
measured externally. Host load is recorded, but Mac affinity and independent
timing calibration are not claimed.

The runner's contract gate passed before the first game, including 11 rejected
invalid schedules or result cases, balanced-color accounting, score/result
consistency, failure retention and rejection of promotion from partial results.
Every real game retains full wire events, both private decision logs, clocks and
both-side audits. Any technical, clock, integrity or provenance failure stops the
cohort for review; scores do not trigger early stopping. No silent resume or
rerolls are allowed.

At least 15/24 points with zero failures would prioritize independent Linux
preflight and a fresh Linux screen. This local result cannot meet the Linux
goal, authorize promotion, or trigger automatic confirmation. Complete all 24
before choosing the next candidate. The original safety and diagnostic evidence
above remains unchanged.


## First full-length local loss: attack represented before a forced-risk endpoint

The first five screen games scored 3/5 (2W/2D/1L), with no technical failures.
This is a partial Mac-only screen. The first loss, White 2173103, ended after
73 plies with no emergency decisions by either player. All 37 candidate material
checks completed. Faster completion therefore does not resolve every weakness.

At ply 70, the candidate had 231 current retained worlds. Its 32 logged roots
all placed a hidden enemy bishop on h3, and 12 placed the enemy queen on d5.
Neither piece was visible in White's delivered observation. The completed
material guard changed Be3-a7 to Be3-f4. The final immediate-risk scan assigned
the selected move zero danger across all 231 worlds. Black then played Qd5-g2.
That recorded opponent move is postgame evidence, never an input to our policy.

At ply 72 the queen on g2 became visible. All 26 legal actions had immediate
king danger in every one of the 52 current worlds, and every recorded search
value was -1. The completed final scan consequently had no zero-risk escape
to select. This is distinct from fallback, an expired material check or missing
the queen-and-bishop combination from every search root.

The preceding turn used only 0.485 seconds of its five-second allowance. Its saved
solution had 7,855 nodes and 224 iterations with `searchInterrupted=true`. The
telemetry reports the saved solution, not necessarily the live tree at interruption,
and omits the caught interruption reason. A capacity stop is plausible but is
not established by those counters. More wall time alone need not change such
a decision. No alternate move, root continuation or full game was simulated,
so neither a savable earlier position nor a causal guard error is established.

Keep this screen unchanged. The separately prepared larger/deeper search with
early risk scanning addresses an earlier-decision hypothesis and remains queued
for independent Linux preflight; this loss does not authorize a silent combination
or select that untested candidate.

[Private-view and root-count record](../results/misty-belief-flow-review-2026-11-04/lazy-material-first-loss.json).
[Replay](../results/macos-misty-lazy-material-screen-2026-11-04-v1/screen-2173103-white/replay.json).

Follow-up: a separate [search cancellation diagnostic](misty-search-stop-2026-11-04.md)
is queued after this complete screen. It observes existing exception reasons,
without changing the playing policy; no mechanism result is available yet.

## Chronological 12-game review, still partial

The first 12 normal-clock local games scored 6.5 points (5W/3D/4L), with clean
game audits and zero candidate emergency decisions. This is a Mac-only prefix
of the unchanged 24-game screen, not a selection result.

All four losses ended with a completed independent king-risk scan and no action
with zero estimated immediate danger. In two losses, every legal action was
dangerous in every sampled world. These are retained-world estimates, not proof
of forced loss. They direct attention to earlier decisions rather than an absent
final scan or fallback in these particular games. No counterfactual continuation
has been evaluated, so we cannot claim an earlier move would save them.

The review includes every game in the prefix, including wins and draws. It does
not change the current cohort, select new diagnostic cases, or combine this
optimization with the separate Linux timing experiment. The queued cancellation
diagnostic will observe why search stops; its contracts and probes remain pending.

[Corrected twelve-game record and input hashes](../results/misty-belief-flow-review-2026-11-04/lazy-material-first-12-v2.json).

Reporting correction: the original read-only prefix report indexed per-game
audit arrays by playing color. Those arrays are ordered candidate/parent. This
overstated candidate move counts by one in four Black games; direct counts from
the unchanged candidate traces correct them to 602 decisions across the prefix.
Scores, zero candidate emergencies, and the four loss/risk conclusions are
unchanged. The original report remains preserved and the corrected version
records its hash and every changed field. Neither the experiment nor its worker
audits were changed.
