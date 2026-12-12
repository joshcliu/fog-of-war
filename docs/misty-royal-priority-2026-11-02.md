# Targeted final king-safety experiment

The user authorized trying a targeted improvement. The experimental parent is
the frozen all-game-resolving Misty that completed 18.5/24 against Linux Adaptive.
The new candidate adds one final action-selection rule, disabled by default.
It does not combine the unconfirmed tree-refinement or soft-selection changes.

## Concrete motivation

In short-clock safety game 1501101 White, the move sequence was Black Rxf2,
White Qxf2, Black Qxf2, White Kxf2. The final capture exposed the white king to a
hidden rook on f8. The bot had 51 current compatible boards, with that actual
piece placement among its 32 search roots. Its independent table assigned Kxf2
immediate king-capture risk in 5/51 modeled boards. Kh2 and Kh1 had zero modeled
immediate risk, but their search values were much lower. The final guard only
allowed alternatives within a 0.2 value band, so it kept Kxf2.

The ordinary material guard also contains an existing 5% hard king-risk trigger,
but its alternative set requires material safety too. Both king escapes leave a
rook exposed. That is a plausible explanation of the earlier guard's behavior,
not a confirmed instrumented branch trace. The new intervention addresses the
observable final choice without relying on that attribution.

## Exact change and its limits

Run every existing search and material-guard stage unchanged. Then, if the final
choice has at least 5% immediate king risk in the complete independent sample,
choose the highest-valued privately legal alternative with zero immediate king
risk in all sampled worlds. Require full support and a finite search value for
both moves. Retain the original action if those conditions are absent.

This is the existing hard threshold, not a tuned percentage. No extra worlds,
native work, evaluator calls, or time are added. The rule also covers a completed
action retained when the search deadline expires. It refuses stale evidence and
cannot treat an incomplete scan as safe.

This may overdefend: uniform sample fractions are not calibrated probabilities,
and a zero count is not certain safety. Material sacrifice can still lose. It
cannot solve positions in which every modeled action risks immediate king loss.
Counterfactual changes on historical tables are not additional wins.

## Validation and server admission

Preflight protocol:
`benchmarks/plans/sketch5-misty-royal-priority-preflight-2026-11-02-v1.json`.
It covers 12 policy/retained-action fixtures, two fixed-work default-off pairs
plus enabled-search identity checks, all 845 saved parent decision tables, the
development failure, and 48 decisions per arm on four previously unused private
history prefixes (1402105 and 1402112, both colors). Runtime validation is remote.

The preflight separately measures shared-host responsiveness with 12 unchanged
incumbent starts and eight real two-color protocol turns. It preserves all real
timeouts and caps, requires initialization within two seconds, and stops at the
first failure without retry. Host pressure snapshots are evidence, not controls
over other users' jobs. These checks do not authorize games automatically.

The stopped soft-selection cohort remains 1/2 in short-clock safety, zero normal
games, after a bounded admission wait expired. Its 80% per-thread idle gate and
all results remain unchanged. Any subsequent king-priority cohort will need a
separate prospective admission policy. The proposed replacement keeps load,
CPU-pressure, memory-pressure, affinity, memory and clock constraints; it records
idle fractions but checks both actual bots' startup margins before each game.
It requires completed independent preflight review before registration. This
policy cannot guarantee the shared host stays responsive during a game; every
in-game failure is still counted and stops the cohort.

After a passed preflight: eight fresh 30+0.5 safety games, then a complete fresh
balanced-color 24-game 180+2 screen against the unchanged Linux incumbent. The
user's target is at least 20/24 with clean clocks and zero forfeits on either
side. Historical 15/24 advancement eligibility is a separate result. Neither
alone promotes a default; fresh confirmation and replication remain necessary.

## Completed preflight and dispatch

Preflight completed at 12:38 UTC and passed an independent saved-output audit.
All 12 fixtures and fixed-work comparisons passed. Twelve frozen-incumbent
starts and eight actual protocol turns passed; maximum initialization time was
0.999 seconds. Both versions completed 48 private decisions with zero emergencies
and zero internal overruns. The slowest wire decision used 4.853 seconds, charged
to its five-second budget.

The development regression changes Kxf2 to Kh2. However, the rule changes none
of the 845 saved parent decisions and triggered zero times in the fresh private
prefixes. This weakens the case for a large performance gain; it does not prove
the rule will never activate. The game study must report activation counts and
cannot credit an improvement in score to an inactive patch.

Fresh game protocol:
`benchmarks/plans/sketch5-misty-royal-priority-games-2026-11-02-v1.json`.
Job: `sketch5-misty-royal-priority-games-v1`. Safety seeds are 1521101–1521104,
both colors; screen seeds are 1522101–1522112, both colors. Independent review:
`results/misty-royal-priority-review-2026-11-02/preflight-v1.json`.
Check remote status for live progress; this document is a dated dispatch record.

## Launcher failure, repair, and V2

V1 stopped at 12:50 UTC before any moves. The actual match wrapper supplied
obsolete flags left by a faulty source replacement, although the preflight had
used the correct command. The candidate exited during argument parsing. Preserve
the zero-ply startup forfeit: one failed safety attempt, zero normal games. This
was our launcher error, not evidence about playing strength or server pressure.

The separate V2 wrapper uses a shared command builder for startup validation and
actual matches. Four fresh, four-ply diagnostic games exercised both colors and
both clock settings; all eight candidate decisions passed independent command,
private-input, timing, and policy audits. These truncated games are diagnostics,
not strength results. The original failed wrapper and results remain unchanged.

The fresh V2 study started at 13:01:48 UTC as
`sketch5-misty-royal-priority-games-v2`, PID 2271901. Its protocol is
`benchmarks/plans/sketch5-misty-royal-priority-games-2026-11-02-v2.json`.
Safety uses 1531101–1531104 and the screen uses 1532101–1532112, both colors.
The candidate algorithm, budgets, frozen opponent, and admission rules are
unchanged. The live process was verified at 13:06 UTC after its first safety win.

An immutable snapshot of that Black win passed saved-decision and private-input
checks: 30 decisions, six temporary emergencies, zero final-rule activations.
Every emergency had unfinished enumeration with pending worlds; search resumed.
This short-clock result does not establish strength or patch efficacy. Full-cohort
provenance and clock review remains due when the worker terminates. Evidence:
`results/misty-royal-priority-review-2026-11-02/safety-1531101-black-v2.json`.

## Completed result: 14.5/24, no advancement

V2 finished at 14:54:55 UTC; the worker was verified absent at 16:53 UTC.
An independent audit recomputed every game, clock, private input, candidate and
opponent command, source identity, host-admission record, and startup margin.
All checks passed. Safety scored 7/8. The normal screen scored 14.5/24
(13 wins, three draws, eight losses), with zero forfeits or timing failures.
The paired 95% interval was 43.75–77.08%. White scored 7.5/12, Black 7/12.
It misses both the 15-point advancement threshold and the 20-point user goal.
No confirmation, rerun of this policy, or default promotion follows.

The rule activated twice across the normal screen; safety had no activations.
At ply 101 of 1532103 Black, it replaced `Ka7` (111/1,000 modeled danger) with
`Qb5` (zero sampled danger), and the queen was captured by a pawn. Search values
were already poor. At ply 73 of 1532112 Black, it replaced `Bf7` (81/998) with
`b4` (zero), after which White captured a rook. Both games were later lost.
Without counterfactual continuations, this does not establish that the rule
caused either loss, or that retaining the original move would have won.

Two other White losses repeated the seven-ply opening trap without any new-rule
intervention. The 14.5 versus 18.5 scores use different seeds and do not isolate
the patch's effect. Together with its rarity, this result gives no basis for
continuing to tune this final override. The next bounded question is the existing
soft-selection/refinement candidate's normal-clock strength.

Completion evidence: `results/misty-royal-priority-review-2026-11-02/completed-cohort-v2.json`.
Intervention details: `results/misty-royal-priority-review-2026-11-02/interventions-v2.json`.
