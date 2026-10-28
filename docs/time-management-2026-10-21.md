# Time management experiment

The adaptive-clock evaluation is complete: **10 wins, 2 draws and 12 losses**
in the 24-game 180+2 screen, with no forfeits or clock anomalies. Its 11 points
missed the predeclared 15-point advancement gate. The eight-game short-clock
safety gate passed. The one-game demonstration is excluded from selection.

The locked smoke-test binary, 256-world target and deadline controller were
unchanged throughout. The plan is
`benchmarks/plans/time-management-2026-10-21-clock-eval.json`; final execution
state is `results/time-management-2026-10-21/clock-eval-progress.json`.
The user stopped the separate root-budget confirmation after 60 games. No
match runner is active, no new confirmation is scheduled, and both automations
remain paused. Fixed2/fixed3 plans remain unscheduled history.

Formula/controller checks, the native structural suite and an eight-decision
fixed-mode compatibility check already passed in the smoke preflight. The
new runner also validates its clock audit against that sleep-affected game
and a clean pair before starting new games.

## Completed screen and game diagnosis

The locked 24-game screen finished with **10 wins, 2 draws and 12 losses**:
11/24 points (45.8%), below the predeclared 15-point advancement threshold.
There were no forfeits or clock anomalies. The descriptive paired bootstrap
95% interval is 31.25–60.42%; this screen does not establish that Clock is
weaker, but it supplies no evidence to promote it. No confirmation is scheduled.

| Measure | Adaptive Clock | Fixed 1 incumbent |
| --- | ---: | ---: |
| Mean charged time per decision | 2.899 s | 1.315 s |
| Median charged time per decision | 2.767 s | 1.172 s |
| Mean expansions on completed searches | 5,237 | 3,529 |
| Fallback decisions | 3 / 1,115 | 25 / 1,114 |
| Points as White | 8.5 / 12 | 9.5 / 12 |
| Points as Black | 2.5 / 12 | 3.5 / 12 |

Clock used about 2.2 times as much time per move. Work counts compare different
positions and exclude aborted searches, so they are descriptive rather than
matched-position efficiency measurements. Both bots did much better as White;
the balanced-color design prevents that from deciding the overall comparison.

All 12 Clock losses ended with a hidden attacker making its king capturable.
None was a fallback decision. Nine occurred with no belief approximation;
three followed reductions. The losing bot still had 106.985–175.449 seconds
left. Eleven final positions had at least one move avoiding immediate loss on
the true board. In the other, 45103 Black, every legal move lost immediately;
blaming only that last move would miss the earlier deterioration. These facts
rule out timeout and last-move fallback as the explanation for these losses.
Hidden attackers alone are not evidence of a search bug in a fog game.

### Four concrete positions

**The hidden queen pin, 45106 Black, ply 10.** The opening was
`d4 d5, c4 dxc4, Qa4 Nc6, e4 e5, d5 Nd4`. Moving the knight from c6 to d4
opened the a4–e8 diagonal, exposing Black's king to White's unseen queen.
Private-history reconstruction gives exactly 19 feasible boards, including
truth. Nd4 loses immediately in one; **34 other moves have no immediate king
exposure anywhere in that support**. The live log reported 19 roots, but did
not record distinct root boards. The fresh-tree diagnostic explicitly included
all 19. Every one of its 15 trials still chose Nd4. The threatening world had
positive solving weight (6.8–8.2% of the root mass), so these diagnostic
failures cannot be explained by omitting that board or failing to recognize
its immediate loss. Search nevertheless preferred the risky continuation.

[Replay before Nd4, Black view](http://127.0.0.1:7980/?game=results%2Ftime-management-2026-10-21%2Fclock-screen-45106%2F45106-black.json&ply=9&view=black)

**The hidden rook, 45104 Black, ply 76.** Kf7–e6 stepped onto the rank of
White's rook on b6. The exact 971-state support contains truth. Ke6 loses
immediately in 77/971 states; f5–f4 does not expose the king in any of them.
All 15 fresh-tree trials nevertheless chose Ke6. In the one-second trial with
seed 798001, the search valued Ke6 at about -0.912 and f4 at -0.983 on its
[-1, 1] scale. It was accepting immediate danger for what it judged a better
longer-term chance, not simply overlooking the rook. This points toward
continuation valuation and risk tradeoffs; f4's immediate safety does not
establish that it wins or is globally the better move.

[Replay before Ke6, Black view](http://127.0.0.1:7980/?game=results%2Ftime-management-2026-10-21%2Fclock-screen-45104%2F45104-black.json&ply=75&view=black)

**The promoted queen, 45101 White, ply 97.** Kg4–h4 lost to Black's queen on
h1, promoted earlier out of sight. Across the 34 exact feasible boards, every available move has a
nonzero immediate-loss fraction. Kh4's 2/34 fraction ties the
minimum; a blanket rule choosing the lowest fraction would not distinguish
it from several alternatives. All 15 fresh-tree trials instead chose Qf8–h8,
which survives on the actual board but has the same 2/34 support fraction.
The live search had 4,115 roots at the actual information set, all carried,
versus 34 feasible boards. Roots may encode distinct opponent histories;
this is not proof of an invalid duplicate or a missing true board. It makes
retained-tree weighting, prior values and fresh-root coverage a concrete next
diagnostic. A cold-tree survivor in this one position is not evidence that
resetting trees generally improves play.

[Replay before Kh4, White view](http://127.0.0.1:7980/?game=results%2Ftime-management-2026-10-21%2Fclock-screen-45101%2F45101-white.json&ply=96&view=white)

**The defended queen, 45110 Black, ply 76.** Black captured a visible queen
on f7 with its king and lost to an unseen rook on f2. The exact support has
119 states, including truth: Kxf7 loses immediately in 8/119, while Kh7 and
Kh8 each lose in 6/119 and survive on the actual board. All 15 fresh-tree
trials still chose Kxf7. No move is safe across the entire support, so the
comparison is a choice between uncertain outcomes, not an available guarantee.

[Replay before Kxf7, Black view](http://127.0.0.1:7980/?game=results%2Ftime-management-2026-10-21%2Fclock-screen-45110%2F45110-black.json&ply=75&view=black)

### Controlled search diagnostics

Four exact-belief positions were fixed before running 60 isolated searches:
five requested budgets (0.5, 1, 2, 3 and 4 seconds), three random seeds each.
Each run received only the player's observations and recorded own moves.
Referee truth scored its choice afterward. All runs used the same recorded
remaining clock and increment for that position; the existing controller
clipped the largest requested budgets to 3.02–3.52 seconds. The belief was
reconstructed before timing and the search tree was fresh, so these runs do
not recreate the live retained-tree state or measure full-turn throughput.

| Position | Exact states | Roots per diagnostic | Choice in all 15 trials | Immediate losses on true board |
| --- | ---: | ---: | --- | ---: |
| 45106 Black | 19 | 19 | Nc6–d4 | 15 / 15 |
| 45104 Black | 971 | 256 | Kf7–e6 | 15 / 15 |
| 45101 White | 34 | 34 | Qf8–h8 | 0 / 15 |
| 45110 Black | 119 | 119 | Kg8xf7 | 15 / 15 |

Longer search did not change the selected move within any of these four
fixtures. They were chosen to diagnose observed losses, not to estimate a
population improvement rate. Uniform feasible-state fractions are not
calibrated posterior probabilities, and subgame solving weights are not either.

Eight private-history belief audits also completed: the first six losses in
seed/color order, plus the shortest loss and the remaining exact loss with
fewest states. All contained truth in reconstruction. Six were exact and
matched the live support counts. The two approximate reconstructions used a
fixed capacity-based retention seed and do not establish truth coverage of
the live reduced pool.

The diagnostics support investigating **which uncertain continuations the
search values and how it reuses trees**, before increasing its time budget.
An unconditional safety override is not an established fix: the earlier
`--risk-guard 0.05` screen scored 1W/2D/5L and made only four overrides.
The next bounded study should compare retained and rebuilt trees on fixed
private histories, recording distinct root boards, threatening-state coverage,
solving weights and action values. Any resulting candidate needs fresh full
games; these selected positions cannot serve as a strength test.

Evidence is saved under `results/time-management-2026-10-21/analysis/`:
`forensics.json`, `belief-audits.json`, `cold-probes.json`, both selection
manifests, diagnostic sources and binaries, and `validation.json` with hashes.
All 24 replays reconstructed correctly with aligned metrics. All 60 cold
trials completed without error, and their full action-risk vectors matched
the independent exact-belief audits. Diagnostic builds and runs held the
shared compute lock. Frozen playing binaries and defaults remain unchanged;
both automations remain paused.

## Requested single-game result

The Clock bot won as White after 96 plies (48 moves each), with no bot forfeit,
protocol failure or crash. The terminal reason was `King capturable`: Black
played `f5h4` while White's rook on c6 attacked its king. The rook was hidden
in Black's preceding observation. This is an observed game outcome, not
evidence that the time policy caused the win.

| Metric | Clock as White | Fixed 1 as Black |
| --- | --- | --- |
| Mean referee-charged decision time | 2.881 s | 1.366 s |
| Median referee-charged decision time | 2.747 s | 1.241 s |
| Ending clock | 137.689 s | 210.427 s |
| Fallback decisions | 1 | 0 |

Requested search declined from 2.600 to 2.182 seconds as White spent its clock.
However, this was a **sleep-affected demonstration**. At White's 44th move,
`g2g4`, the native timer reported 110.699 seconds while the referee charged
2.581 seconds. The power log records clamshell sleep at 20:41:09 EDT and wake
at 20:42:59 on October 21, overlapping that decision. The engine hit its
final-policy deadline and used its legal fallback. Preserve the raw anomalous
metric; the native mean of 5.134 seconds must not be presented as mean active
thinking time. The game is retained and was not rerun.

The opt-in implementation, build hashes, eight-decision fixed-mode comparison,
formula/controller checks, structural checks, complete replay, timing summary,
power evidence and post-game forensics are in
`results/time-management-2026-10-21/clock-smoke-46501/`. All preflight checks
passed. This one game does not satisfy the full short-clock safety gate or any
screening/confirmation requirement. Defaults and the frozen champion remain
unchanged.

## Why this is worth testing

In a snapshot of the first 14 root-budget confirmation games, the candidate
made 629 decisions. Median decision time was 1.172 seconds and the mean was
1.354 seconds. It finished every game, including its eight losses, with more
than the starting 180 seconds; median ending clock was 210.774 seconds.
These timings motivate a test of unused clock, not a conclusion that longer
search will fix the mistakes.

The frozen controller already sets an overall turn allowance of approximately
`increment + remaining / 35`, subject to a reserve. It then limits the search
loop to `min(configured seconds, available / 2)`. The configured ceiling is
currently one second. Belief processing, construction and the final settling
phase add to that loop time. The implementation is in
`results/arena-openings-v1/native/adaptive.hpp`, lines 239–296, and
`native/search.hpp` in the same snapshot.

The main question is playing strength under **equal 180+2 clocks**. Equal
per-move CPU time is a different question, addressed only by the optional
mechanism study below.

## What stays fixed

Use frozen native Adaptive at `results/arena-openings-v1` as both the baseline
and the source of the fixed-time challengers. Keep a **256-world root target**
on both sides, capacity 1,000,000, retained worlds 4,096, the existing Stockfish
binary, default search policy, and the unmodified referee. Keep experimental
opening, threat, continuation and learned-value options disabled. This avoids
mixing time allocation with the ongoing 128-world experiment.

The incumbent executable SHA-256 is
`4eebfd996d3af286c1032b09d18f4b873ac59d626ed36da1f27e1a4c3f58d93d`.
The machine-readable manifest records the remaining source, engine and referee
hashes. All games run sequentially on the same Mac, under
`benchmarks/compute_slot.py` or `run_match_plan.py --compute-slot`. The two bots
within a game keep their normal internal search threads. No concurrent builds,
training, tests or other timed games are permitted.

Keep the original 180-second starting clock, 2-second increment and 1,000-ply
referee limit. Use paired seeds with the candidate playing both colors. Count
all wins, draws, losses and forfeits. Different search ceilings intentionally
change CPU consumption; the equal game clock is the tournament constraint.

## Candidate definitions

| Arm | Requested search loop | Purpose |
| --- | --- | --- |
| Fixed 1 | 1 second | Frozen incumbent |
| Clock | Formula below, at most 4 seconds | Spend banked time and back off as the clock falls |

The original Fixed 2 and Fixed 3 arms are not scheduled. Fixed 1's ceiling
is still reduced by the existing controller when necessary. Search-loop
ceilings are distinct from complete decision latency.

For the locked Clock arm, let `C` be the seconds remaining at the prompt
and `I` the increment. Set:

```text
requested_loop = min(4.0, max(0.1, 0.5 * I + max(0, C - 20.0) / 100.0))
effective_loop = min(requested_loop, 0.5 * available_after_belief_work)
```

The 20-second bank is a soft planning target, not a guaranteed reserve. The
100-move divisor amortizes excess clock conservatively; it is not a prediction
of the game's remaining length. The existing hard deadlines, emergency
fallback, construction estimate and root allocation remain unchanged. The
0.1-second requested minimum never overrides those deadlines.

| Clock at the prompt | Requested loop with a 2-second increment |
| --- | --- |
| 300 seconds | 3.8 seconds |
| 180 seconds | 2.6 seconds |
| 60 seconds | 1.4 seconds |
| 20 seconds | 1.0 second |
| 5 seconds | 1.0 second, further limited by available time |

The isolated smoke snapshot implements opt-in `--time-policy clock`, with
`fixed` as the default and `--seconds 4` as the Clock arm's maximum. It derives
from the frozen incumbent, without other experimental changes. Freeze the
formula and validate the remaining safety gate before any Clock strength games.
Changes to its constants create a new candidate and require fresh seeds.

Position difficulty is a separate future experiment. Stable mixed strategies
must not be treated as confusion. First establish that more search and
clock-based allocation help before introducing strategy-change or king-threat
triggers into the time controller.

## Active evaluation and advancement

First complete **eight safety games** at 5 seconds + 0.05 seconds, using four
paired seeds 46301–46304. Require zero candidate timeouts, protocol errors or
crashes. Wins in this stage do not count toward playing-strength evidence.

If the safety gate passes, run **24 fresh Clock-versus-Fixed-1 games** at
180+2, on seeds 45101–45112. Both colors use the same seed block. Finish the
whole screen; do not stop or change parameters because of intermediate scores.
Count all results, including forfeits. The demonstration on seed 46501 is
excluded. A complete, clean screen qualifies only with **at least 15/24 points
and zero candidate forfeits**. The runner then stops; it does not automatically
launch confirmation or change a default.

This is a test of strength under equal game clocks. Without a fixed-time
challenger or a matched-compute study, it cannot isolate adaptive allocation
from the benefit of simply doing more search.

The runner verifies the candidate, champion, engine and referee hashes before
and after each pair. Its study lock prevents duplicate drivers. A complete
pair can be reused with `--resume`; a partial pair requires documented recovery
of only the unfinished color.

Idle sleep is inhibited with `caffeinate -i` while the runner lives. Lid closure
and forced sleep can still interrupt it. After each pair, compare both bots'
native decision times against the referee's charged times. An absolute gap
above five seconds stops the new runner for review, preserving the pair and
all scored outcomes. It does not silently discard the game or rerun the seed.
A sleep-affected screen cannot establish advancement; review the interruption
and predeclare any replacement study on fresh seeds before continuing the
strength claim. This does not change the ongoing root-budget runner.

## Confirmation and promotion rules

Lock **at most one candidate** after selection, including executable, source,
engine, flags and policy constants. No adjustments, outcome-based early
stopping, or switching to the runner-up during confirmation.

| Stage | Games | Fresh paired seeds | Advancement rule |
| --- | --- | --- | --- |
| Confirmation | 100 | 46001–46050 | At least 60 points, paired 95% lower endpoint above 50%, zero candidate forfeits |
| Replication | 100 | 46101–46150 | Same candidate and same rule, assessed separately |
| Opponent pool | 144 | 46201–46236 | Rules below; 24 games per policy per opponent |

The replication and opponent pool are conditional later runs. They are not
required to finish the small pilot and are not automatically launched by it.
If confirmation fails, retain the incumbent. A revision requires a new recorded hypothesis and new holdout seeds; the failed
confirmation remains in the research record.

The opponent pool tests the locked candidate **and Fixed 1** against:

- Strict native Obscuro reference, frozen incumbent executable in reference
  mode, 256 worlds and a 1-second loop; seeds 46201–46212.
- Frozen hidden-threat search from `results/search-value-v1`, research mode,
  `--threat-search`, 256 worlds and a 1-second loop; seeds 46213–46224.
- The frozen course capture baseline; seeds 46225–46236.

Each policy gets the same opponent settings, both colors and matched seeds.
Alternate policy order within blocks. Freeze the opponent hashes before this
stage. Require zero candidate forfeits, at least the incumbent's total points
across the pool, and no deficit exceeding **2 points out of 24** against any
one opponent. Report opponent failures separately, including a sensitivity
summary of games without opponent failures; retain all games in the primary
score. Gains driven by reference timeouts are clock exploitation, not evidence
of better tactical search.

This small pool screens for conspicuous style regressions. It cannot establish
statistical noninferiority against every opponent or predict public arena Elo.
Promote only after confirmation, replication and the pool pass. Combining a
winning time policy with 128 worlds is a new interaction experiment with fresh
games, not an automatic consequence of either study succeeding.

## Analysis and uncertainty

Score a win as 1, a draw as 0.5 and a loss as 0. For each seed, average its two
color scores. Bootstrap those **paired means**, not individual moves or colors:
10,000 resamples using `random.Random(7980)`, with linearly interpolated 2.5%
and 97.5% quantiles. The confirmation rule uses the complete 50-pair sample.
Do not use the older helper's different bootstrap defaults silently.

Screening scores select candidates; their intervals are descriptive. The
fresh confirmation is evaluated once for the single locked candidate.
Replication is reported separately rather than rescuing a failed first test
by pooling it. For the opponent pool, report candidate-minus-incumbent score
differences using a paired-seed bootstrap stratified by opponent; these
intervals describe uncertainty and do not replace the stated pool gate.

For every arm, report:

- W/D/L, total points, score by color, paired interval and failure reasons.
- Actual decision time: median, 90th/99th percentile, maximum, and per-game mean.
- Requested and effective loop time; belief, construction, search and settling
  costs when instrumented; how often the clock limit binds.
- Minimum clock, ending clock, and clock trajectories by own move number.
- Expansions, regret iterations, root worlds, belief size, reductions,
  depletion, fallback and aborted-search events.
- Game length, repetition draws, and king-exposure losses.

Actual clock use and decision time matter more than the `--seconds` label.
Root-world counts can exceed the configured target because carried search
trees persist; preserve that behavior and record it.

## Inspecting why games are won or lost

Use the existing full-board forensic analysis only after a game finishes.
For each losing game, locate the first candidate move that leaves its king
capturable, whether the attacker was visible beforehand, available safe moves
on the actual board, and whether the bot had reduced or depleted its belief.
Inspect draws for repeated ineffective plans and conversion failures.

For a bounded diagnostic set, select the first six losing games in seed order
from the already completed development screens, taking the first losing
king-exposure decision in each. Add six nonterminal control positions from
the first six other games at the candidate's tenth decision, using its last
nonterminal decision if shorter. Record the file, side, ply and private history
before running diagnostics; use fewer fixtures if the deterministic rule
finds fewer eligible games.

Replay only that player's observations and recorded own actions to reconstruct
its belief. Compare 0.5-, 1-, 2-, 3- and 4-second search at the same position,
with 256 root worlds and random seeds 798001, 798002 and 798003 for each budget.
These diagnostic seeds are separate from full-game selection and holdout seeds.
Supply the position's recorded remaining clock and increment unchanged to
every policy, including Clock in the optional calibration below. Reconstruct
a fresh tree for each trial and label these as **cold-tree diagnostics**; they
do not reproduce the exact retained tree of the live game. Referee truth may
score the proposed move after search, but cannot select hypotheses, seed the
belief, reveal moves or guide the runtime search.

Ask whether extra time finds a different move, expands relevant responses,
avoids the recorded immediate king exposure, or simply searches an inadequate
belief longer. A move safe on the true board is not necessarily safe across
the player's possible worlds. These fixtures explain mechanisms; they cannot
substitute for fresh full games or tune a candidate on its confirmation set.

## Optional test of allocation efficiency

If Clock is selected and confirmed, a separate mechanism check can compare it
with one constant ceiling chosen using **timings only**. On the same 12
development fixtures, compare ceilings from 1 to 4 seconds in 0.25-second
steps, three repeats each. Choose the ceiling whose mean complete decision
time is closest to Clock's; ties choose the smaller ceiling. Freeze that
choice before 48 fresh direct games on seeds 46401–46424.

Call this approximately matched compute only if the measured live per-game
mean decision times differ by no more than 10%. Otherwise report it simply
as an equal-clock comparison. Even with matched mean time, differing game
trajectories limit causal attribution. This diagnostic is not a promotion
gate or a definitive superiority test; that claim would need its own locked
fresh confirmation.

## Execution and evidence

The [active evaluation plan](../benchmarks/plans/time-management-2026-10-21-clock-eval.json)
locks the binary/source hashes, eight safety games, 24 screen games, conditions,
clock-quality gate and reserved seeds. The
[study manifest](../benchmarks/plans/time-management-2026-10-21.json) retains
historical stages and the user's change in direction.

The existing harness applies `--seconds` to both bots. Each Clock job sets
`--seconds 4 --candidate-arg=--time-policy --candidate-arg=clock` and explicitly
appends `--opponent-arg=--seconds --opponent-arg=1`. Both sides retain 256 worlds,
capacity 1,000,000 and retained worlds 4,096.

```sh
.venv/bin/python -u benchmarks/run_clock_eval.py
```

After reviewing an interrupted run, `--resume` skips only complete, valid,
clock-clean pairs. It refuses changed plans, duplicate active drivers, partial
pairs and clock-flagged results. Preserve partial attempts and completed colors;
do not delete a result directory to obtain a new outcome.

The initial estimate was roughly 2–4 hours of awake local time, including queue
time and variable game lengths. The root-budget confirmation is now stopped;
adaptive timing runs sequentially with exclusive use of the compute slot.
Further confirmation and replication
are separate stages. Both automations remain paused, and no arena upload or
default change is authorized by this evaluation.

Save exact commands, effective settings, hashes, replays, both players' metrics,
partial attempts, audits, summaries and eventual selection records. Inspect
meaningful wins and losses using each player's actual private observation.
Record negative results and all timing anomalies.
